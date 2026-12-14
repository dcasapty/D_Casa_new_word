"""El flete hasta la empresa de transporte en la compra web (models/flete.py, docs/ENVIOS.md › 2026-12-14).

Lo que pasó: una compra web lejos de las zonas que calcula la tabla se pagó con la entrega a domicilio en $0 «por
cotizar». Regla del dueño: sin precio de la tabla se suma el flete (de fábrica $5.00); con «Retiro en tienda», nada;
en 0, no se puede pagar a domicilio; a Darién no se envía."""
from datetime import datetime
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from ..models import flete
from .common import CERCA, UbicacionCase


@tagged('post_install', '-at_install')
class TestFleteWeb(UbicacionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.retiro = Carrier.search([('dcasa_por_cotizar', '=', False), ('is_published', '=', True),
                                     ('delivery_type', '=', 'fixed')], limit=1)
        cls.sitio = cls.env['website'].get_current_website()
        cls.producto = cls.env['product.product'].create(
            {'name': 'Cama de prueba flete', 'type': 'consu', 'list_price': 300})
        cls.proveedor = cls.env['payment.provider'].create({'name': 'Pasarela de prueba flete', 'code': 'none'})
        cls.metodo = cls.env.ref('payment.payment_method_card')

    def setUp(self):
        super().setUp()
        self.sitio.dcasa_flete_transporte = flete.FLETE_DE_FABRICA

    # ------------------------------------------------------------------ ayudas
    def _cliente(self, **valores):
        self.__class__._numero = getattr(self.__class__, '_numero', 100) + 1
        telefono = f'+507 6555-{self._numero:04d}'
        return self.env['res.partner'].create(dict({'name': 'Cliente flete', 'phone': telefono}, **valores))

    def _carrito(self, carrier=None, cliente=None, web=True):
        orden = self.env['sale.order'].create({
            'partner_id': (cliente or self._cliente()).id,
            'website_id': self.sitio.id if web else False,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})],
        })
        orden._set_delivery_method(carrier or self.domicilio)
        return orden

    def _envio(self, orden):
        return orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)

    def _transaccion(self, orden):
        return self.env['payment.transaction'].create({
            'provider_id': self.proveedor.id, 'payment_method_id': self.metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(orden.ids)]})

    # ------------------------------------------------------------------ el ajuste
    def test_el_ajuste_viene_en_cinco_dolares_y_con_la_frase_del_transporte(self):
        nuevo = self.env['website'].create({'name': 'Sitio nuevo flete'})
        self.assertEqual(nuevo.dcasa_flete_transporte, 5.0, 'la cifra del dueño (2026-12-14)')
        self.assertIn('entre $5 y $15 aproximadamente', nuevo.dcasa_flete_texto_transporte)
        self.assertIn('aparte', nuevo.dcasa_flete_texto_transporte)
        ajustes = self.env['res.config.settings'].create({'dcasa_flete_transporte': 7.5})
        ajustes.execute()
        self.assertEqual(self.sitio.dcasa_flete_transporte, 7.5)

    # ------------------------------------------------------------------ cuándo se cobra
    def test_sin_precio_de_la_tabla_se_cobra_el_flete(self):
        orden = self._carrito()
        envio = self._envio(orden)
        self.assertEqual(envio.price_unit, 5.0)
        self.assertTrue(envio.dcasa_flete_web)
        self.assertIn('Flete hasta la empresa de transporte', envio.name)
        self.assertEqual(orden.amount_delivery, 5.0)
        self.assertEqual(orden._dcasa_flete_estado(), 'flete')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertIn(self.domicilio, orden._get_delivery_methods())
        orden._check_cart_is_ready_to_be_paid()     # se puede pagar

    def test_con_precio_de_la_tabla_va_el_envio_calculado(self):
        cliente = self._cliente()
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        orden = self._carrito(cliente=cliente)
        envio = self._envio(orden)
        precio = self.env['dcasa.ubicacion']._precio(self.villa)
        self.assertTrue(precio['con_precio'])
        self.assertEqual(envio.price_unit, precio['total'])
        self.assertFalse(envio.dcasa_flete_web)
        self.assertEqual(envio.dcasa_envio_lugar_id, self.villa)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '', 'sin flete no se habla de la empresa de transporte')

    def test_con_retiro_en_tienda_no_hay_flete(self):
        orden = self._carrito(self.retiro)
        self.assertFalse(orden.amount_delivery)
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'))
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '')
        self._transaccion(orden)                    # se paga sin problema

    def test_una_cotizacion_que_no_es_de_la_web_no_cambia(self):
        orden = self._carrito(web=False)
        self.assertFalse(orden.amount_delivery, 'las cotizaciones del panel siguen «por cotizar» como hoy')
        self.assertEqual(orden._dcasa_flete_estado(), '')

    # ------------------------------------------------------------------ flete en 0: no se paga
    def test_con_el_flete_en_cero_no_se_puede_pagar_a_domicilio(self):
        orden = self._carrito()
        self.sitio.dcasa_flete_transporte = 0
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_flete')
        self.assertNotIn(self.domicilio, orden._get_delivery_methods(), 'la opción no sale en el checkout')
        self.assertIn(self.retiro, orden._get_delivery_methods(), '«Retiro en tienda» sigue')
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), 'sin_flete')
        self.assertIn('Retiro en tienda', orden._dcasa_flete_mensaje('sin_flete'))
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()     # /shop/payment/transaction (Tilopay incluido)
        with self.assertRaises(ValidationError):
            self._transaccion(orden)                    # enlace de pago, Mi cuenta, portal
        orden._set_delivery_method(self.retiro)
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_un_carrito_viejo_sin_el_flete_no_se_paga_hasta_sumarlo(self):
        orden = self._carrito()
        self._envio(orden).sudo().write({'price_unit': 0})       # un enlace de pago de antes de hoy
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'falta_flete')
        with self.assertRaises(ValidationError):
            self._transaccion(orden)
        orden._set_delivery_method(self.domicilio)               # lo que hace /shop/payment al rehacer el carrito
        self.assertEqual(orden.amount_delivery, 5.0)
        self._transaccion(orden)

    def test_un_envio_que_puso_una_persona_se_respeta(self):
        orden = self._carrito()
        self._envio(orden).with_user(self.gerencia_envios).write({'price_unit': 40})   # una persona cotizó el traslado
        self.assertFalse(self._envio(orden).dcasa_flete_web, 'deja de ser el flete del sistema')
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.sitio.dcasa_flete_transporte = 0
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    # ------------------------------------------------------------------ pagos en curso
    def test_no_tumba_un_pago_en_curso(self):
        orden = self._carrito()
        tx = self._transaccion(orden)
        tx._set_pending()
        self.sitio.dcasa_flete_transporte = 0                      # Gerencia lo cambia con el pago abierto
        cliente = orden.partner_shipping_id
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        self.assertEqual(self._envio(orden).price_unit, 5.0, 'con un pago en curso el total no cambia')
        self.assertEqual(orden._dcasa_ubic_no_recalcular(), 'pago')
        tx._set_done()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(tx.amount, orden.amount_total)

    # ------------------------------------------------------------------ cambio de punto
    def test_marcar_el_punto_cambia_el_flete_por_el_envio_y_al_reves(self):
        cliente = self._cliente()
        orden = self._carrito(cliente=cliente)
        self.assertTrue(self._envio(orden).dcasa_flete_web)
        self.assertEqual(orden._dcasa_ubic_no_recalcular(), '', 'el flete del sistema no es «de una persona»')
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        orden._set_delivery_method(orden.carrier_id)               # lo que hace el checkout al confirmar el punto
        envio = self._envio(orden)
        self.assertFalse(envio.dcasa_flete_web)
        self.assertEqual(envio.dcasa_envio_lugar_id, self.villa)
        self.assertEqual(envio.price_unit, self.env['dcasa.ubicacion']._precio(self.villa)['total'])
        # Se muda a un lugar que la tabla no calcula (punto no confirmado): vuelve el flete.
        cliente.sudo().dcasa_ubic_confirmada = False
        orden._set_delivery_method(orden.carrier_id)
        self.assertTrue(self._envio(orden).dcasa_flete_web)
        self.assertEqual(self._envio(orden).price_unit, 5.0)

    def test_el_flete_no_frena_el_envio_que_suma_juan_o_andres(self):
        orden = self._carrito()
        puesto = orden.sudo()._dcasa_envio_poner(self.villa, 25.0)
        self.assertTrue(puesto['puesto'], puesto)
        envio = self._envio(orden)
        self.assertEqual((envio.price_unit, envio.dcasa_envio_lugar_id, envio.dcasa_flete_web),
                         (25.0, self.villa, False))

    def test_el_envio_que_ya_calculo_juan_o_andres_se_respeta_y_no_lleva_flete(self):
        """«Flete solo si no se calcula el envío» (el dueño, 2026-12-14): el envío que Juan/Andrés/la Zona sumaron con
        el lugar de la tabla ya es un envío calculado; el checkout y /shop/payment no lo cambian por el flete."""
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        orden = self._carrito()
        self.assertTrue(orden.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.assertEqual(orden._dcasa_flete_envio_calculado().dcasa_envio_lugar_id, self.villa)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(self.domicilio.rate_shipment(orden)['price'], 25.0, 'el checkout no ve otro monto')
        orden._set_delivery_method(self.domicilio)                 # el checkout al elegir la entrega
        orden._recompute_cart()                                    # lo primero que hace /shop/payment
        envio = self._envio(orden)
        self.assertEqual((envio.price_unit, envio.dcasa_envio_lugar_id), (25.0, self.villa))
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'), 'ni flete')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)                                   # se paga con su envío calculado
        # Si ya no valen las reglas con que se sumó (Juan sin cotizar envíos), vuelve el flete.
        otra = self._carrito()
        self.assertTrue(otra.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = False
        self.assertFalse(otra._dcasa_flete_envio_calculado())
        otra._recompute_cart()
        self.assertEqual(self._envio(otra).mapped('price_unit'), [5.0])
        self.assertTrue(self._envio(otra).dcasa_flete_web)

    def test_el_envio_calculado_a_un_lugar_de_darien_igual_se_bloquea(self):
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        orden = self._carrito()
        self.assertTrue(orden.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.villa.sudo().write({'dist': 'Pinogana', 'prov': 'Darién'})
        self.assertTrue(orden._dcasa_destino_darien())
        self.assertFalse(orden._dcasa_flete_conservar_envio(self.domicilio))
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'darien')
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()
        with self.assertRaises(ValidationError):
            self._transaccion(orden)

    # ------------------------------------------------------------------ Darién
    def test_a_darien_no_se_envia(self):
        cliente = self._cliente(dcasa_provincia='Darién', city='Metetí')
        orden = self._carrito(self.retiro, cliente=cliente)
        self.assertNotIn(self.domicilio, orden._get_delivery_methods())
        self.assertIn(self.retiro, orden._get_delivery_methods())
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), 'darien')
        self.assertIn('Darién', orden._dcasa_flete_mensaje('darien'))
        self.assertFalse(orden._dcasa_ubic_elegir_domicilio(), 'marcar la casa no la pasa a domicilio')
        self.assertEqual(orden.carrier_id, self.retiro)
        self._transaccion(orden)                                   # con retiro sí se paga
        a_domicilio = self._carrito(cliente=cliente)               # quien la fuerce (un carrito viejo)
        self.assertEqual(a_domicilio._dcasa_flete_bloqueo(), 'darien')
        self.assertFalse(a_domicilio.order_line.filtered('dcasa_flete_web'), 'ni flete')
        with self.assertRaises(ValidationError):
            a_domicilio._check_cart_is_ready_to_be_paid()
        with self.assertRaises(ValidationError):
            self._transaccion(a_domicilio)

    def test_darien_por_el_lugar_de_la_tabla_y_la_comarca(self):
        self.assertTrue(flete.es_darien('DARIEN'))
        self.assertTrue(flete.es_darien('', 'Comarca Emberá-Wounaan'))
        self.assertTrue(flete.es_darien('Chepigana'))
        self.assertFalse(flete.es_darien('Panamá Oeste', 'La Chorrera', 'Colón'))
        self.assertFalse(flete.es_darien('Guna Yala'), 'el dueño solo dijo Darién')
        self.villa.sudo().write({'dist': 'Pinogana', 'prov': 'Darién'})
        cliente = self._cliente()
        cliente.sudo().dcasa_ubic_lugar_id = self.villa
        orden = self._carrito(self.retiro, cliente=cliente)
        self.assertTrue(orden._dcasa_destino_darien())

    # ------------------------------------------------------------------ el texto del despacho (hora de Panamá)
    def test_el_texto_de_despacho_va_con_la_hora_de_panama(self):
        orden = self._carrito()
        # 16:30 UTC = 11:30 a. m. en Panamá; 17:30 UTC = 12:30 p. m. (en UTC las dos serían «después de las 12»).
        antes, despues = datetime(2026, 12, 14, 16, 30), datetime(2026, 12, 14, 17, 30)
        self.assertIn('antes de las 12 del mediodía', orden._dcasa_flete_despacho_texto(antes))
        self.assertIn('hoy mismo', orden._dcasa_flete_despacho_texto(antes))
        self.assertIn('mañana', orden._dcasa_flete_despacho_texto(despues))
        self.assertIn('lo más probable', orden._dcasa_flete_despacho_texto(despues))
        orden.action_confirm()
        orden.date_order = antes
        self.assertEqual(orden._dcasa_flete_despacho_texto(datetime(2026, 12, 14, 20, 0)),
                         'Compraste antes de las 12 del mediodía: lo más probable es que tu pedido salga hoy mismo '
                         'hacia la empresa de transporte.')
        orden.date_order = despues
        self.assertEqual(orden._dcasa_flete_despacho_texto(datetime(2026, 12, 14, 20, 0)),
                         'Compraste después de las 12 del mediodía: lo más probable es que tu pedido salga mañana '
                         'hacia la empresa de transporte.')
        self.assertIn('al día siguiente de tu compra',
                      orden._dcasa_flete_despacho_texto(datetime(2026, 12, 17, 20, 0)), 'leído días después')
        # Pago, confirmación y correo: su propio bloque (el plazo de website_dcasa no cambia).
        compra = orden._dcasa_flete_texto_compra()
        self.assertIn('empresa de transporte', compra)
        self.assertIn('entre $5 y $15 aproximadamente', compra)
        self.assertNotIn('empresa de transporte', orden._dcasa_plazo_entrega_texto())

    def test_el_correo_de_confirmacion_lleva_el_flete(self):
        plantilla = self.env.ref('sale.mail_template_sale_confirmation')
        self.assertIn('_dcasa_flete_texto_compra', plantilla.body_html)
        self.assertFalse(flete.flete_en_correo(self.env), 'repetirlo no cambia nada')
        orden = self._carrito()
        orden.action_confirm()
        cuerpo = plantilla._render_field('body_html', orden.ids)[orden.id]
        self.assertIn('Flete hasta la empresa de transporte', cuerpo)
        self.assertIn('lo más probable', cuerpo)
        retiro = self._carrito(self.retiro)
        retiro.action_confirm()
        self.assertNotIn('Flete hasta la empresa de transporte',
                         plantilla._render_field('body_html', retiro.ids)[retiro.id])

    def test_el_texto_nunca_lanza_un_error(self):
        orden = self._carrito()
        with patch.object(type(orden), '_dcasa_flete_cobra', side_effect=ValueError('prueba')), \
                self.assertLogs('odoo.addons.dcasa_ubicacion.models.flete', level='WARNING'):
            self.assertEqual(orden._dcasa_flete_despacho_texto(), '')

    def test_el_checkout_muestra_el_flete_y_no_por_cotizar(self):
        orden = self._carrito()
        html = str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': orden._get_delivery_methods(), 'selected_dm_id': orden.carrier_id.id,
            'order': orden, 'website_sale_order': orden, 'website': self.sitio}))
        self.assertIn('flete hasta la empresa de transporte', html)
        self.assertIn('El flete cubre llevar tu pedido desde la tienda hasta la empresa de transporte', html)
        self.assertIn('entre $5 y $15 aproximadamente', html)
        self.assertIn('o_dcasa_flete_despacho', html)
        opcion = html.split('flete hasta la empresa de transporte')[1].split('</li>', maxsplit=1)[0]
        self.assertNotIn('o_dcasa_por_cotizar', opcion)
        # Con «Retiro en tienda» elegido, la opción de domicilio ya dice el flete (antes de elegirla).
        orden._set_delivery_method(self.retiro)
        html_retiro = str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': orden._get_delivery_methods(), 'selected_dm_id': orden.carrier_id.id,
            'order': orden, 'website_sale_order': orden, 'website': self.sitio}))
        self.assertIn('flete hasta la empresa de transporte', html_retiro)
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '', 'con retiro, el pedido no habla de flete')
        orden._set_delivery_method(self.domicilio)
        self.sitio.dcasa_flete_transporte = 0
        html = str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': orden._get_delivery_methods(), 'selected_dm_id': orden.carrier_id.id,
            'order': orden, 'website_sale_order': orden, 'website': self.sitio}))
        self.assertIn('o_dcasa_flete_aviso', html)
        self.assertIn('Retiro en tienda', html)

    # ------------------------------------------------------------------ comisiones y envíos por pagar
    def test_el_flete_cuenta_como_envio_en_comisiones_y_envios_por_pagar(self):
        orden = self._carrito()
        linea = self._envio(orden)
        self.assertTrue(linea._dcasa_es_envio())
        self.assertFalse(linea._dcasa_es_retiro())
        self.assertFalse(linea._dcasa_envio_ajeno())
        from odoo.addons.dcasa_invoice.models.lineas import productos_de_flete
        self.assertTrue(productos_de_flete(linea.product_id), 'factura y comisiones lo leen como flete y envío')
        cuenta = self.env['account.account'].create(
            {'name': 'Envíos por pagar (prueba flete)', 'code': 'EPPFL1', 'account_type': 'liability_current'})
        self.env.company.sudo().dcasa_envio_cuenta_pasivo_id = cuenta
        self.assertEqual(linea._dcasa_cuenta_de_envio_por_pagar(), cuenta, 'se le paga al chofer que lo lleva')
        orden.action_confirm()
        factura = orden._create_invoices()
        de_envio = self.env['account.move']._dcasa_lineas_de_envio(factura.line_ids)
        self.assertEqual(de_envio.sale_line_ids, linea, 'para la comisión y la meta, el flete es envío, no venta')
        self.assertTrue(de_envio.dcasa_envio_por_pagar)
