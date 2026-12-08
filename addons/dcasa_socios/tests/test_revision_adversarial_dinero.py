"""Revisión adversarial del 2026-12-04 sobre el dinero del programa de puntos: cada hallazgo con su prueba.

* Las llaves de contexto con efecto en dinero (``dcasa_aplicando_premio``, ``dcasa_puntos_los_deshace_la_nota``) ya no
  se abren con el ``True`` que cualquiera manda por RPC: el servidor usa un objeto que el JSON no puede traer.
* Una nota de crédito publicada ANTES del pago descuenta lo devuelto de los puntos; republicar una nota no descuenta
  dos veces.
* Un premio web que ya no vale sale del carrito (y del último paso antes de cobrar); borrar el producto del premio no
  frena ninguna venta; un padrino en cero no tumba el pago; la línea del premio en la factura no se toca.
* Entregar y cancelar un canje se piden en el servidor como los muestra la pantalla; un socio no canjea premios de
  vendedores; un descuento sin valor no se puede crear y su costo es lo que descuenta.
"""
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.service.model import call_kw
from odoo.tests import new_test_user, tagged

from ..models import reglas as R
from ..models.seguridad_dinero import APLICANDO_PREMIO, DEVOLVIENDO_FACTURA, con_permiso
from .test_auditoria_dinero import AuditoriaCommon


def por_rpc(modelo, usuario, metodo, args, **contexto):
    """Lo que hace ``/web/dataset/call_kw``: el contexto que manda quien llama es JSON (``True``, nunca un objeto)."""
    return call_kw(modelo.with_user(usuario), metodo, args, {'context': contexto})


@tagged('post_install', '-at_install')
class TestLlavesDeContextoPorRpc(AuditoriaCommon):
    """Hallazgos 1 y 2: la llave simple de contexto abría la puerta del sistema a cualquiera."""

    def setUp(self):
        super().setUp()
        self.dar(self.padrino, 2000)
        self.canje = self.Canje._pedir(self.padrino, self.diez)
        self.orden = self.venta_con_premio(self.padrino, self.canje)       # $107 - $10
        self.linea = self.orden.order_line.filtered('dcasa_canje_id')
        self.assertAlmostEqual(self.orden.amount_total, 97.0)

    def test_la_llave_en_true_no_cambia_lo_que_descuenta_el_premio(self):
        Linea = self.env['sale.order.line']
        for valores in ({'price_unit': -5000.0}, {'product_uom_qty': 20}, {'discount': 50.0},
                        {'dcasa_canje_id': False}, {'tax_ids': [Command.clear()]}):
            with self.subTest(valores=valores), self.assertRaises(UserError):
                por_rpc(Linea, self.vendedora, 'write', [self.linea.ids, valores], dcasa_aplicando_premio=True)
        self.linea.invalidate_recordset()
        self.assertAlmostEqual(self.linea.price_unit, -9.35)
        self.assertEqual(self.linea.dcasa_canje_id, self.canje)
        self.assertAlmostEqual(self.orden.amount_total, 97.0)

    def test_la_llave_en_true_no_exime_una_linea_del_tope_de_descuento(self):
        """Etiquetar una línea con CUALQUIER canje la exentaba del tope y dejaba el pedido en cero."""
        orden = self.env['sale.order'].with_user(self.vendedora).create({'partner_id': self.padrino.id})
        otro = self.Canje._pedir(self.padrino, self.cinco)
        datos = {'order_id': orden.id, 'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 100.0,
                 'discount': 100.0}
        Linea = self.env['sale.order.line']
        with self.assertRaises(ValidationError):                       # el tope de siempre
            por_rpc(Linea, self.vendedora, 'create', [datos])
        with self.assertRaises(AccessError):
            por_rpc(Linea, self.vendedora, 'create', [dict(datos, dcasa_canje_id=otro.id)],
                    dcasa_aplicando_premio=True)
        with self.assertRaises(AccessError):                           # ni anidada en la venta
            por_rpc(self.env['sale.order'], self.vendedora, 'write',
                    [orden.ids, {'order_line': [Command.create(dict(datos, dcasa_canje_id=otro.id))]}],
                    dcasa_aplicando_premio=True)
        self.assertFalse(orden.order_line)
        self.assertEqual(otro.estado, 'solicitado')

    def test_la_llave_en_true_no_cambia_el_premio_de_un_pedido_confirmado(self):
        self.orden.with_user(self.vendedora).action_confirm()
        self.assertEqual(self.canje.estado, 'entregado')
        with self.assertRaises(UserError):
            por_rpc(self.env['sale.order.line'], self.vendedora, 'write',
                    [self.linea.ids, {'price_unit': -5000.0}], dcasa_aplicando_premio=True)
        factura = self.orden.sudo()._create_invoices()
        self.assertAlmostEqual(factura.amount_total, 97.0, msg='La factura sale con el premio de $10, no con -5,243')

    def test_el_sistema_si_puede_con_su_llave_y_el_camino_de_siempre_sigue_andando(self):
        # El servidor se da permiso con un objeto: ahí la línea sí se escribe (así la pone «Cobrar premio»).
        sistema = con_permiso(self.linea.with_user(self.vendedora), APLICANDO_PREMIO)
        sistema.write({'price_unit': -9.0})
        self.assertAlmostEqual(self.linea.price_unit, -9.0)
        sistema.write({'price_unit': -9.35})
        # «Cobrar premio» (ya hecho en setUp), confirmar y facturar.
        self.orden.with_user(self.vendedora).action_confirm()
        self.assertEqual((self.orden.state, self.canje.estado), ('sale', 'entregado'))

    def test_la_llave_de_soltar_el_canje_tampoco_viaja_por_rpc(self):
        """Al quitar la línea del premio de un carrito web, el canje se cancela; mandar la llave en ``False`` no lo
        impide."""
        carrito = CarritoWeb.armar(self)
        canje, linea = carrito['canje'], carrito['linea']
        por_rpc(self.env['sale.order.line'], self.gerente, 'unlink', [linea.ids], dcasa_soltar_canje=False,
                dcasa_premio_a_cargo_de_quien_llama=True)
        self.assertEqual(canje.estado, 'cancelado')
        self.assertEqual(self.saldo(carrito['socia']), 1500)

    def test_quitar_el_pago_con_la_llave_en_true_quita_los_puntos(self):
        caja = new_test_user(self.env, login='rev_caja_a', name='Caja revisión',
                             groups='base.group_user,dcasa_base.group_caja')
        factura = self.factura(precio=1000.0)
        self.assertEqual(self.saldo(self.cliente), 1070)
        parciales = factura.line_ids.matched_debit_ids | factura.line_ids.matched_credit_ids
        self.assertTrue(parciales)
        por_rpc(self.env['account.partial.reconcile'].sudo(), caja, 'unlink', [parciales.ids],
                dcasa_puntos_los_deshace_la_nota=True)
        factura.invalidate_recordset()
        self.assertIn(factura.payment_state, ('not_paid', 'partial'))
        self.assertEqual(self.saldo(self.cliente), 0, 'La factura ya no está pagada: los puntos se van')
        self.assertEqual(factura.dcasa_compra_ids.estado, 'anulada')

    def test_revertir_y_crear_otra_sigue_dejando_que_la_nota_deshaga_los_puntos(self):
        factura = self.factura(precio=1000.0)
        notas = factura._reverse_moves([{'ref': 'Devolución'}], cancel=True)
        self.assertNotIn(DEVOLVIENDO_FACTURA, notas.env.context, 'Quien llamó no hereda la llave del servidor')
        self.assertEqual(self.saldo(self.cliente), 0)
        compra = factura.dcasa_compra_ids
        self.assertEqual(compra.estado, 'anulada')
        self.assertIn('Nota de crédito', compra.anulada_motivo)


class CarritoWeb:
    """Un carrito web de una socia con cuenta de la tienda y un premio de $10 puesto (se arma desde una prueba de
    ``AuditoriaCommon``: usa su ``dar``, su ``producto`` y su premio ``diez``)."""

    @staticmethod
    def armar(prueba):
        usuaria = new_test_user(prueba.env, login='rev_web_socia', password='socia-web-2026', name='Socia Web Rev',
                                groups='base.group_portal')
        socia = usuaria.partner_id
        socia.write({'phone': '6000-0077', 'email': 'rev.web@example.com'})
        socia._dcasa_asegurar_ficha()
        socia._dcasa_guardar_pin('482915')
        prueba.dar(socia, 1500)
        website = prueba.env.ref('website.default_website')
        prueba.producto.product_tmpl_id.write({'is_published': True, 'website_id': False})
        orden = prueba.env['sale.order'].sudo().create({
            'partner_id': socia.id, 'website_id': website.id,
            'order_line': [Command.create({'product_id': prueba.producto.id, 'product_uom_qty': 2})]})
        canje = orden._dcasa_usar_puntos_web(premio=prueba.diez)
        return {'orden': orden, 'canje': canje, 'socia': socia, 'linea': orden.order_line.filtered('dcasa_canje_id')}


@tagged('post_install', '-at_install')
class TestNotasDeCreditoYPuntos(AuditoriaCommon):
    """Hallazgos 3 y 9."""

    def test_una_nota_publicada_antes_del_pago_descuenta_lo_devuelto(self):
        factura = self.factura(precio=1000.0, pagar=False)             # $1,070
        nota = self.nota_de_credito(factura, precio=900.0)             # se devuelven $963
        pendientes = (factura.line_ids + nota.line_ids).filtered(
            lambda linea: linea.account_id.account_type == 'asset_receivable' and not linea.reconciled)
        pendientes.reconcile()
        factura.invalidate_recordset()
        self.assertAlmostEqual(factura.amount_residual, 107.0)
        self.pagar(factura)                                            # el cliente paga $107
        compra = factura.dcasa_compra_ids
        self.assertEqual((compra.monto_centavos, compra.puntos), (10700, 107), 'Puntos por lo que pagó, no por 1,070')
        self.assertEqual(self.saldo(self.cliente), 107)
        # Lo que se devuelve DESPUÉS sigue descontando de lo que de verdad pagó, y todo junto anula la compra.
        self.nota_de_credito(factura, precio=50.0)                     # $53.50
        self.assertEqual(compra.estado, 'activa', 'Falta devolver $53.50: no es una devolución entera')
        self.assertEqual(self.saldo(self.cliente), 107 - 53)
        self.nota_de_credito(factura, precio=50.0)                     # otros $53.50: ya son los $1,070
        self.assertEqual(compra.estado, 'anulada')
        self.assertEqual(self.saldo(self.cliente), 0)

    def test_una_nota_que_devuelve_todo_antes_del_pago_no_da_puntos(self):
        factura = self.factura(precio=1000.0, pagar=False)
        self.nota_de_credito(factura)                                  # se devuelve todo
        self.env['dcasa.compra']._registrar_desde_factura(factura)
        self.assertFalse(factura.dcasa_compra_ids)
        self.assertEqual(self.saldo(self.cliente), 0)

    def test_republicar_una_nota_parcial_no_descuenta_dos_veces(self):
        factura = self.factura(precio=1000.0)                          # 1,070 puntos
        nota = self.nota_de_credito(factura, precio=900.0)             # $963 devueltos
        self.assertEqual(self.saldo(self.cliente), 107)
        for _vuelta in range(2):
            nota.button_draft()
            nota.action_post()
            self.assertEqual(self.saldo(self.cliente), 107, 'La misma nota se descuenta una sola vez')
        ajustes = self.movimientos(self.cliente, 'ajuste')
        self.assertEqual(len(ajustes), 1)
        # Otra nota distinta sí descuenta lo suyo.
        self.nota_de_credito(factura, precio=50.0)                     # $53.50 más
        self.assertEqual(self.saldo(self.cliente), 107 - 53)


@tagged('post_install', '-at_install')
class TestReferidoEnCero(AuditoriaCommon):
    """Hallazgo 10: una cifra en 0 para el padrino es válida y nunca tumba el pago de una factura."""

    def pagar_con(self, **cambios):
        reglas = R.cargar_reglas()
        reglas['referido'].update(cambios)
        with patch('odoo.addons.dcasa_socios.models.reglas.cargar_reglas', return_value=reglas):
            return self.factura(precio=100.0), reglas

    def test_padrino_en_cero_no_tumba_el_pago(self):
        self.cliente._dcasa_asignar_padrino(self.padrino)
        factura, reglas = self.pagar_con(puntosAlPadrino=0)
        self.assertEqual(factura.payment_state, 'paid')
        self.assertEqual(factura.dcasa_compra_ids.referido, 'pagado')
        self.assertEqual(self.saldo(self.padrino), 0, 'Sin asiento de cero puntos')
        self.assertEqual(self.saldo(self.cliente), 107 + reglas['referido']['puntosAlAhijado'])

    def test_los_dos_en_cero_tampoco(self):
        self.cliente._dcasa_asignar_padrino(self.padrino)
        factura, _reglas = self.pagar_con(puntosAlPadrino=0, puntosAlAhijado=0)
        self.assertEqual(factura.payment_state, 'paid')
        self.assertEqual((self.saldo(self.padrino), self.saldo(self.cliente)), (0, 107))


@tagged('post_install', '-at_install')
class TestPremioWebQueYaNoVale(AuditoriaCommon):
    """Hallazgo 5: el carrito no cobra con un descuento que ya no vale."""

    def setUp(self):
        super().setUp()
        self.web = CarritoWeb.armar(self)
        self.orden, self.canje, self.socia = self.web['orden'], self.web['canje'], self.web['socia']
        self.assertEqual(self.saldo(self.socia), 500, 'Los puntos del premio están reservados')
        self.assertAlmostEqual(self.orden.amount_total, 204.0)

    def test_el_codigo_vencido_sale_del_carrito_y_la_venta_se_confirma(self):
        self.env.cr.execute("UPDATE dcasa_canje SET expira_en = now() - interval '1 hour' WHERE id = %s",
                            [self.canje.id])
        self.canje.invalidate_recordset()
        self.Canje._vencer_codigos()
        self.assertEqual(self.canje.estado, 'vencido')
        self.assertFalse(self.orden.order_line.filtered('dcasa_canje_id'), 'El premio vencido ya no está en el carrito')
        self.assertAlmostEqual(self.orden.amount_total, 214.0)
        self.assertEqual(self.saldo(self.socia), 1500)
        self.orden.with_context(send_email=False).action_confirm()     # lo que corre tras el pago
        self.assertEqual(self.orden.state, 'sale')

    def test_si_anulan_la_compra_que_respaldaba_el_premio_sale_del_carrito(self):
        factura = self.factura(partner=self.socia, precio=1000.0)      # +1,070 puntos
        self.dar(self.socia, -1500)                                    # y se gastaron los otros 1,500
        factura.dcasa_compra_ids._anular('prueba', 'gerente-prueba')   # ya no alcanzan los puntos del premio
        self.canje.invalidate_recordset()
        self.assertEqual(self.canje.estado, 'cancelado')
        self.assertFalse(self.orden.order_line.filtered('dcasa_canje_id'))
        self.orden.with_context(send_email=False).action_confirm()
        self.assertEqual(self.orden.state, 'sale')

    def test_el_ultimo_paso_antes_de_cobrar_quita_el_premio_que_se_quedo(self):
        # Una línea que se quedó con su canje ya cerrado (de antes de este arreglo): se quita ANTES de cobrar.
        self.canje.sudo().write({'estado': 'vencido'})
        self.assertTrue(self.orden.order_line.filtered('dcasa_canje_id'))
        base = 'odoo.addons.website_sale.models.sale_order.SaleOrder._check_cart_is_ready_to_be_paid'
        with patch(base):                  # la parte de Odoo (envío, dirección) no es lo que se prueba
            self.orden._check_cart_is_ready_to_be_paid()
        self.assertFalse(self.orden.order_line.filtered('dcasa_canje_id'))
        self.assertAlmostEqual(self.orden.amount_total, 214.0)

    def test_quitar_la_linea_o_el_premio_por_los_caminos_de_siempre_sigue_igual(self):
        linea = self.web['linea']
        linea.unlink()
        self.assertEqual(self.canje.estado, 'cancelado')
        self.assertEqual(self.saldo(self.socia), 1500, 'Los puntos volvieron una sola vez')
        self.assertEqual(len(self.movimientos(self.socia, 'reverso')), 1)


@tagged('post_install', '-at_install')
class TestSinElProductoDelPremio(AuditoriaCommon):
    """Hallazgo 8: borrar el producto del premio no puede frenar todas las ventas."""

    def test_una_venta_sin_premio_confirma_aunque_borren_el_producto_del_premio(self):
        producto = self.env.ref('dcasa_socios.product_premio_canje')
        producto.product_tmpl_id.unlink()
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')

    def test_una_venta_con_premio_sigue_revisando_su_linea(self):
        self.dar(self.padrino, 2000)
        canje = self.Canje._pedir(self.padrino, self.diez)
        orden = self.venta_con_premio(self.padrino, canje)
        orden.order_line.filtered('dcasa_canje_id').sudo().write({'price_unit': -9.0})
        with self.assertRaisesRegex(UserError, 'Cobrar premio'):
            orden.with_user(self.vendedora).action_confirm()


@tagged('post_install', '-at_install')
class TestLineaDelPremioEnLaFactura(AuditoriaCommon):
    """Hallazgo 11: Caja no cambia lo que descuenta un premio en la factura borrador."""

    def test_caja_no_cambia_el_premio_pero_si_las_demas_lineas(self):
        caja = new_test_user(self.env, login='rev_caja_b', name='Caja revisión B',
                             groups='base.group_user,dcasa_base.group_caja')
        self.dar(self.padrino, 2000)
        canje = self.Canje._pedir(self.padrino, self.diez)
        orden = self.venta_con_premio(self.padrino, canje)
        orden.with_user(self.vendedora).action_confirm()
        factura = orden.sudo()._create_invoices()
        self.assertEqual((factura.state, factura.amount_total), ('draft', 97.0))
        premio = factura.invoice_line_ids.filtered(lambda linea: linea.sale_line_ids.dcasa_canje_id)
        producto = factura.invoice_line_ids - premio
        self.assertEqual((len(premio), len(producto)), (1, 1))
        for valores in ({'price_unit': -150.0}, {'quantity': 5.0}, {'discount': 50.0}, {'tax_ids': [Command.clear()]}):
            with self.subTest(valores=valores), self.assertRaises(UserError):
                premio.with_user(caja).write(valores)
        factura.invalidate_recordset()
        self.assertEqual(factura.amount_total, 97.0)
        # Escribir lo mismo (lo hace la pantalla al guardar) y lo que no es dinero, sí.
        premio.with_user(caja).write({'price_unit': premio.price_unit, 'name': 'Premio Socios (nota de Caja)'})
        # Las demás líneas de la factura se corrigen como siempre.
        producto.with_user(caja).write({'price_unit': 95.0})
        factura.invalidate_recordset()
        self.assertAlmostEqual(factura.amount_total, 91.65, places=2)
        # Y el camino de siempre: se publica y se cobra.
        factura.action_post()
        self.pagar(factura)
        self.assertEqual(factura.payment_state, 'paid')


@tagged('post_install', '-at_install')
class TestEntregarYCancelarCanjes(AuditoriaCommon):
    """Hallazgo C3: el servidor exige lo que la pantalla muestra."""

    def setUp(self):
        super().setUp()
        self.dar(self.padrino, 5000)
        self.cojin = self.env['dcasa.premio'].create({'name': 'Cojín', 'tipo': 'producto', 'puntos': 600})

    def test_un_descuento_pendiente_no_se_entrega_a_mano(self):
        canje = self.Canje._pedir(self.padrino, self.diez)
        with self.assertRaisesRegex(UserError, 'no se entrega aquí'):
            por_rpc(self.Canje, self.vendedora, 'action_entregar', [canje.ids])
        self.assertEqual(canje.estado, 'solicitado')
        self.assertEqual(self.saldo(self.padrino), 4000)

    def test_el_descuento_de_un_carrito_web_tampoco(self):
        web = CarritoWeb.armar(self)
        with self.assertRaisesRegex(UserError, 'no se entrega aquí'):
            por_rpc(self.Canje, self.vendedora, 'action_entregar', [web['canje'].ids])
        self.assertEqual(web['canje'].estado, 'solicitado')
        self.assertTrue(web['orden'].order_line.filtered('dcasa_canje_id'))

    def test_un_producto_si_se_entrega_en_el_mostrador(self):
        canje = self.Canje._pedir(self.padrino, self.cojin)
        self.assertTrue(por_rpc(self.Canje, self.vendedora, 'action_entregar', [canje.ids]))
        self.assertEqual((canje.estado, canje.entregado_por), ('entregado', self.vendedora.login))

    def test_el_descuento_se_sella_al_confirmar_la_venta_como_siempre(self):
        canje = self.Canje._pedir(self.padrino, self.diez)
        orden = self.venta_con_premio(self.padrino, canje)
        orden.with_user(self.vendedora).action_confirm()
        self.assertEqual((canje.estado, canje.sale_order_id), ('entregado', orden))

    def test_cancelar_es_de_gerencia(self):
        canje = self.Canje._pedir(self.padrino, self.diez)
        with self.assertRaises(AccessError):
            por_rpc(self.Canje, self.vendedora, 'action_cancelar', [canje.ids])
        self.assertEqual((canje.estado, self.saldo(self.padrino)), ('solicitado', 4000))
        por_rpc(self.Canje, self.gerente, 'action_cancelar', [canje.ids])
        self.assertEqual((canje.estado, self.saldo(self.padrino)), ('cancelado', 5000))

    def test_vencer_y_cancelar_por_el_socio_siguen_sin_pedir_permiso(self):
        canje = self.Canje._pedir(self.padrino, self.diez)
        self.env.cr.execute("UPDATE dcasa_canje SET expira_en = now() - interval '1 hour' WHERE id = %s", [canje.id])
        canje.invalidate_recordset()
        self.Canje._vencer_codigos()
        self.assertEqual(canje.estado, 'vencido')
        otro = self.Canje._pedir(self.padrino, self.cinco)
        otro._cancelar_por_socio()
        self.assertEqual(otro.estado, 'cancelado')


@tagged('post_install', '-at_install')
class TestPremiosQueUnSocioNoPuedePedir(AuditoriaCommon):
    """Hallazgo C1/A7: el modelo rechaza lo que no es del catálogo de socios, venga del controlador que venga."""

    def test_un_socio_no_canjea_un_premio_de_vendedores(self):
        premio = self.env['dcasa.premio'].create({
            'name': 'Premio solo vendedores', 'tipo': 'producto', 'puntos': 1500, 'valor': 50, 'costo': 10,
            'para_vendedores': True})
        self.dar(self.padrino, 3000)
        with self.assertRaisesRegex(UserError, 'catálogo de socios'):
            self.Canje._pedir(self.padrino, premio)
        self.assertEqual(self.saldo(self.padrino), 3000, 'No se movió ni un punto')
        self.assertFalse(self.Canje.search([('premio_id', '=', premio.id)]))

    def test_un_premio_del_catalogo_y_el_canje_libre_siguen_pidiendose(self):
        self.dar(self.padrino, 3000)
        self.assertEqual(self.Canje._pedir(self.padrino, self.diez).estado, 'solicitado')
        libre = self.env.ref('dcasa_socios.premio_libre_web')
        canje = self.Canje._pedir(self.padrino, libre, puntos=500, origen='web')
        self.assertEqual(canje.estado, 'solicitado')


@tagged('post_install', '-at_install')
class TestDescuentoSinValor(AuditoriaCommon):
    """Hallazgo C4: un descuento dice cuánto descuenta, y eso es lo que le cuesta a D'CASA."""

    def test_un_descuento_sin_valor_no_se_crea(self):
        Premio = self.env['dcasa.premio']
        with self.assertRaises(ValidationError) as error:
            Premio.create({'name': 'Regalo', 'tipo': 'descuento', 'puntos': 500})
        self.assertIn('cuánto descuenta', str(error.exception))
        with self.assertRaises(ValidationError):
            self.diez.write({'valor': 0})
        # Lo que ya existe y lo que no es un descuento de la tienda, queda como está.
        self.assertEqual(self.diez.valor, 10)
        libre = self.env.ref('dcasa_socios.premio_libre_web')
        libre.write({'valor': 0, 'name': 'Puntos en la tienda web'})
        Premio.create({'name': 'Llavero', 'tipo': 'producto', 'puntos': 100})

    def test_el_costo_de_un_descuento_es_lo_que_descuenta(self):
        premio = self.env['dcasa.premio'].create({'name': 'Mucho por poco', 'tipo': 'descuento', 'puntos': 500,
                                                  'valor': 100.0})         # el costo de la ficha queda en 0
        self.assertEqual(premio._costo_efectivo(), 100.0)
        self.assertIn('$100.00', premio.aviso_costo, 'Avisa: 500 puntos valen $5 y el descuento cuesta $100')
        self.dar(self.padrino, 1000)
        canje = self.Canje._pedir(self.padrino, premio)
        self.assertEqual(canje.costo, 100.0, 'El programa cuenta lo que de verdad regala')
        # Un producto sigue costando lo que dice su ficha; un descuento con costo mayor guarda el mayor.
        producto = self.env['dcasa.premio'].create({'name': 'Cojín', 'tipo': 'producto', 'puntos': 600, 'costo': 12.0,
                                                    'valor': 30.0})
        self.assertEqual(producto._costo_efectivo(), 12.0)
        caro = self.env['dcasa.premio'].create({'name': 'Caro', 'tipo': 'descuento', 'puntos': 500, 'valor': 5.0,
                                                'costo': 8.0})
        self.assertEqual(caro._costo_efectivo(), 8.0)
