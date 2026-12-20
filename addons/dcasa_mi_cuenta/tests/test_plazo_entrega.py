"""Mi cuenta: el plazo de la entrega a domicilio de una compra de la tienda web (tanda 5, 2026-12-11).

La frase es el ajuste «Plazo de entrega a domicilio» del sitio (website_dcasa; vacío = no se muestra). En el detalle de
la compra se lee en la sección «Entrega» mientras la entrega no ha salido, y solo si la compra es de la web y va a
domicilio. Nunca con «Retiro en tienda», ni con saldo por pagar, ni con «En camino», «Entregada» o «No pudimos
entregarla».
"""
from odoo.addons.website_dcasa.models.plazo_entrega import PLAZO_DE_FABRICA
from odoo.addons.website_dcasa.tests.test_plazo_entrega import sin_flete
from odoo.tests import HttpCase, TransactionCase, tagged

from .common import MiCuentaComun

FRASE_MAXIMO = 'máximo 1 o 2 días, según la demanda'


@tagged('post_install', '-at_install')
class TestPlazoEnMiCuenta(MiCuentaComun, HttpCase):

    def setUp(self):
        super().setUp()
        sin_flete(self)     # aquí se prueba el plazo solo (con flete no sale la frase genérica)
        self.preparar()
        self.authenticate(None, None)
        self.env['website']._dcasa_entregas()
        carriers = self.env['delivery.carrier'].sudo()
        self.domicilio = carriers.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        self.retiro = carriers.search([('dcasa_por_cotizar', '=', False), ('is_published', '=', True),
                                       ('delivery_type', '=', 'fixed')], limit=1)
        self.entrar()

    def compra(self, carrier, web=True, pagar=True):
        """Una compra confirmada de la socia, con su entrega y (por omisión) pagada completa."""
        pedido = self._pedido(self.socia, [(self.cojin, 2)], **({'website_id': self.website.id} if web else {}))
        if carrier:
            pedido._set_delivery_method(carrier)
        pedido.action_confirm()
        if pagar:
            factura = pedido._create_invoices()
            factura.action_post()
            self._pagar(factura, factura.amount_residual, self.inicio_abono)
        return pedido

    def detalle(self, pedido):
        html = self.url_open(f'/mi-cuenta/compras/{pedido.id}').text
        return html.split('o_dcasa_mc_cuerpo', 1)[-1].split('<footer', 1)[0]

    def resumen(self, pedido):
        return self.env['dcasa.mi.cuenta']._mc_resumen_pedido(pedido, self.website)

    def test_con_domicilio_el_detalle_dice_el_plazo_en_la_entrega(self):
        pedido = self.compra(self.domicilio)
        detalle = self.detalle(pedido)
        self.assertIn(FRASE_MAXIMO, detalle)
        self.assertIn('Nuestro equipo de ventas te contactará para coordinar la entrega.', detalle)
        self.assertLess(detalle.index('id="mc_entrega"'), detalle.index(FRASE_MAXIMO), 'va en la sección «Entrega»')
        self.assertEqual(self.resumen(pedido)['plazo_entrega'], PLAZO_DE_FABRICA)

    def test_con_retiro_en_tienda_no_lo_dice(self):
        pedido = self.compra(self.retiro)
        self.assertNotIn('máximo 1 o 2', self.detalle(pedido))
        self.assertEqual(self.resumen(pedido)['plazo_entrega'], '')

    def test_sin_metodo_de_entrega_no_lo_dice(self):
        pedido = self.compra(None)
        self.assertNotIn('máximo 1 o 2', self.detalle(pedido))

    def test_una_venta_de_mostrador_con_domicilio_no_lo_dice(self):
        """Las vendedoras coordinan por llamada: el plazo es de la compra web."""
        pedido = self.compra(self.domicilio, web=False)
        self.assertNotIn('máximo 1 o 2', self.detalle(pedido))
        self.assertEqual(self.resumen(pedido)['plazo_entrega'], '')

    def test_con_el_ajuste_vacio_no_lo_dice_y_con_otro_texto_dice_ese(self):
        pedido = self.compra(self.domicilio)
        self.website.sudo().dcasa_plazo_entrega = ''
        self.assertNotIn('máximo 1 o 2', self.detalle(pedido))
        self.website.sudo().dcasa_plazo_entrega = 'Te lo llevamos esta semana.'
        detalle = self.detalle(pedido)
        self.assertIn('Te lo llevamos esta semana.', detalle)
        self.assertNotIn('máximo 1 o 2', detalle)

    def test_con_saldo_por_pagar_manda_el_texto_de_pagar_primero(self):
        pedido = self.compra(self.domicilio, pagar=False)
        factura = pedido._create_invoices()
        factura.action_post()
        self._pagar(factura, 10.0, self.inicio_abono)
        detalle = self.detalle(pedido)
        self.assertNotIn('máximo 1 o 2', detalle)
        self.assertIn('Cuando termines de pagar', detalle)

    def test_ya_entregada_no_lo_dice(self):
        pedido = self.compra(self.domicilio)
        for salida in pedido.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing'):
            for movimiento in salida.move_ids:
                movimiento.quantity = movimiento.product_uom_qty
                movimiento.picked = True
            salida.button_validate()
        # Con dcasa_choferes («Listo en bodega», 19 dic 2026) la salida validada de un pedido a domicilio es «Lista en
        # bodega» y no «Entregado»; en los dos casos ya no se promete plazo.
        self.assertIn(self.resumen(pedido)['entrega']['estado'], ('entregado', 'listo_bodega'))
        self.assertNotIn('máximo 1 o 2', self.detalle(pedido))
        self.assertEqual(self.resumen(pedido)['plazo_entrega'], '')

    def test_un_pedido_ajeno_sigue_dando_404(self):
        self.assertEqual(self.url_open(f'/mi-cuenta/compras/{self.ajeno.id}').status_code, 404)


@tagged('post_install', '-at_install')
class TestPlazoSegunLaEntrega(TransactionCase):
    """Las reglas por estado de la entrega (sin navegador): solo mientras no ha salido."""

    def setUp(self):
        super().setUp()
        sin_flete(self)

    def test_solo_sin_salir(self):
        mc = self.env['dcasa.mi.cuenta']
        website = self.env.ref('website.default_website')
        self.env['website']._dcasa_entregas()
        domicilio = self.env['delivery.carrier'].sudo().search([('dcasa_por_cotizar', '=', True)], limit=1)
        producto = self.env['product.product'].create({'name': 'MUEBLE PLAZO MC', 'type': 'consu', 'list_price': 10})
        pedido = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'CLIENTE PLAZO MC'}).id,
            'website_id': website.id,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1})]})
        pedido._set_delivery_method(domicilio)
        pedido.action_confirm()
        for estado, esperado in (
                (None, True), ('preparando', True), ('listo', True), ('al_pagar', False),
                ('en_camino', False), ('entregado', False), ('no_pudimos', False)):
            with self.subTest(estado=estado):
                texto = mc._mc_plazo_entrega(pedido, {'estado': estado})
                self.assertEqual(texto, PLAZO_DE_FABRICA if esperado else '')
        self.assertEqual(mc._mc_plazo_entrega(pedido, {'estado': 'preparando'}, por_pagar=True), '')
        pedido._action_cancel()
        self.assertEqual(mc._mc_plazo_entrega(pedido, {'estado': None}), '', 'una compra cancelada no lo dice')
