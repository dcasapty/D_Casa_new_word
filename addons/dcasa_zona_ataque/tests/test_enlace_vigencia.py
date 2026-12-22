"""El enlace de pago vence y no cobra lo agotado (pedido del dueño, 2026-12-22).

El caso que lo pidió: una clienta cotizó una cama cuando había, le sacaron el enlace de pago, la última cama se vendió
en tienda a las 4:41 p. m. y ella pagó a la medianoche con el enlace todavía abierto. Ahora el enlace dura las horas de
Ajustes (8 de fábrica), la página dice cuánto le queda o que venció, y no se abre el pago de lo que ya no está."""
import contextlib
import json
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models.enlace_pago_vigencia import cuanto_falta, dia_y_hora, hora_bonita

AHORA = '2026-12-21 21:00:00'   # 4:00 p. m. en Panamá


class EnlaceVigenciaComun:

    @classmethod
    def preparar(cls):
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Mara Vigencia Prueba', 'vat': '8-765-4322', 'email': 'mara.vigencia@example.com',
            'phone': '+507 6555-0102', 'street': 'Calle 3, Barriada Guadalupe', 'street2': 'Casa 9, portón azul',
            'city': 'La Chorrera'})
        cls.cama = cls.env['product.product'].create({
            'name': 'CAMA KING VIGENCIA DE PRUEBA', 'type': 'consu', 'is_storable': True, 'list_price': 89.99,
            'sale_ok': True, 'allow_out_of_stock_order': True})
        cls.bodega = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.orden = cls.env['sale.order'].create({
            'partner_id': cls.cliente.id, 'require_payment': False, 'require_signature': True,
            'order_line': [(0, 0, {'product_id': cls.cama.id, 'product_uom_qty': 1})]})
        retiro = cls.env['dcasa.za.caso']._za_metodo_retiro()
        if retiro:
            cls.orden.carrier_id = retiro
        cls.ajustes = cls.env['dcasa.za.ajustes'].obtener()

    def poner_existencias(self, cantidad):
        Quant = self.env['stock.quant']
        ubicacion = self.bodega.lot_stock_id
        diferencia = cantidad - Quant._get_available_quantity(self.cama, ubicacion)
        if diferencia:
            Quant._update_available_quantity(self.cama, ubicacion, diferencia)
        self.cama.invalidate_recordset(['free_qty', 'qty_available'])

    def sacar_enlace(self):
        return self.env['dcasa.enlace.pago']._url_de_pago(self.orden)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEnlaceVence(EnlaceVigenciaComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def test_las_horas_en_palabras_de_panama(self):
        momento = fields.Datetime.to_datetime('2026-12-22 04:15:00')   # 11:15 p. m. del 21 en Panamá
        self.assertEqual(hora_bonita(momento), '11:15 p. m.')
        self.assertEqual(dia_y_hora(momento), 'hoy a las 11:15 p. m.')
        self.assertEqual(dia_y_hora(fields.Datetime.to_datetime('2026-12-22 14:00:00')), 'mañana a las 9:00 a. m.')
        self.assertEqual(cuanto_falta(8 * 3600 - 60), '7 h 59 min')
        self.assertEqual(cuanto_falta(25 * 60 + 30), '25 min')
        self.assertEqual(cuanto_falta(20), 'menos de 1 min')

    def test_sacar_el_enlace_arranca_el_reloj_de_8_horas(self):
        self.assertEqual(self.ajustes.enlace_pago_horas, 8, 'de fábrica, lo que dijo el dueño')
        self.assertFalse(self.orden.dcasa_enlace_vence)
        self.sacar_enlace()
        self.assertEqual(self.orden.dcasa_enlace_vence, fields.Datetime.now() + timedelta(hours=8))
        self.assertTrue(self.orden._has_to_be_paid())
        reloj = self.orden._dcasa_enlace_reloj()
        self.assertFalse(reloj['vencido'])
        self.assertEqual(reloj['falta'], '8 h 0 min')
        self.assertEqual(reloj['vence'], 'mañana a las 12:00 a. m.')

    def test_las_horas_se_cambian_en_ajustes(self):
        self.ajustes.enlace_pago_horas = 3
        self.sacar_enlace()
        self.assertEqual(self.orden.dcasa_enlace_vence, fields.Datetime.now() + timedelta(hours=3))
        for malas in (0, -1, 73):
            with self.subTest(horas=malas), self.assertRaises(ValidationError):
                self.ajustes.enlace_pago_horas = malas

    def test_pasada_la_hora_ya_no_se_paga_y_otro_enlace_da_horas_nuevas(self):
        self.sacar_enlace()
        with freeze_time('2026-12-22 05:00:01'):   # medianoche y un segundo en Panamá: 8 h después
            self.assertTrue(self.orden._dcasa_enlace_vencido())
            self.assertFalse(self.orden._has_to_be_paid(), 'la página ya no ofrece pagar')
            self.assertTrue(self.orden._dcasa_enlace_reloj()['vencido'])
            self.assertIn('Pídele a tu vendedora que te mande uno nuevo', self.orden._dcasa_enlace_puede_abrir_pago())
            self.sacar_enlace()
            self.assertFalse(self.orden._dcasa_enlace_vencido())
            self.assertTrue(self.orden._has_to_be_paid())

    def test_una_venta_sin_enlace_no_vence(self):
        self.orden.write({'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0})
        with freeze_time('2027-01-05 12:00:00'):
            self.assertFalse(self.orden._dcasa_enlace_vencido())
            self.assertIsNone(self.orden._dcasa_enlace_reloj())
            self.assertIsNone(self.orden._dcasa_enlace_puede_abrir_pago())

    def test_el_enlace_de_ventas_de_odoo_tambien_arranca_el_reloj(self):
        asistente = self.env['payment.link.wizard'].with_context(
            active_model='sale.order', active_id=self.orden.id).create({})
        self.assertEqual(self.orden.dcasa_enlace_vence, fields.Datetime.now() + timedelta(hours=8))
        self.assertIn('Este enlace vale hasta mañana a las 12:00 a. m.', asistente.dcasa_vence_texto)

    def test_quien_no_puede_editar_la_venta_no_le_alarga_el_enlace(self):
        jefa = self.env['res.users'].create({
            'name': 'Jefa Vigencia Prueba', 'login': 'jefa.vigencia.prueba',
            'group_ids': [(6, 0, [self.env.ref('sales_team.group_sale_salesman').id])]})
        otra = self.env['res.users'].create({
            'name': 'Otra Vigencia Prueba', 'login': 'otra.vigencia.prueba',
            'group_ids': [(6, 0, [self.env.ref('sales_team.group_sale_salesman').id])]})
        self.orden.user_id = jefa
        with contextlib.suppress(AccessError):
            self.env['payment.link.wizard'].with_user(otra).with_context(
                active_model='sale.order', active_id=self.orden.id).default_get(['res_id'])
        self.assertFalse(self.orden.dcasa_enlace_vence)

    def test_la_marca_no_se_copia(self):
        self.sacar_enlace()
        self.assertFalse(self.orden.copy().dcasa_enlace_vence)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestNoSeCobraLoAgotado(EnlaceVigenciaComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def setUp(self):
        super().setUp()
        # El aviso de «se agotó» va con su propia conexión (el intento de pago se deshace, el aviso no): en la prueba,
        # esa conexión es la de la prueba.
        self.registry_enter_test_mode()
        self.vendedora = self.env['res.users'].create({
            'name': 'Vera Vendedora Vigencia', 'login': 'vera.vigencia@example.com',
            'group_ids': [(6, 0, [self.env.ref('sales_team.group_sale_salesman').id])]})
        self.orden.user_id = self.vendedora
        self.sacar_enlace()

    def actividades(self):
        return self.env['mail.activity'].search([('res_model', '=', 'sale.order'), ('res_id', '=', self.orden.id)])

    def test_con_existencias_se_abre_el_pago(self):
        self.poner_existencias(2)
        self.assertIsNone(self.orden._dcasa_enlace_puede_abrir_pago())
        self.assertFalse(self.actividades())

    def test_si_se_vendio_la_ultima_no_se_cobra_y_se_avisa_a_la_vendedora(self):
        self.poner_existencias(0)
        mensaje = self.orden._dcasa_enlace_puede_abrir_pago()
        self.assertIn('CAMA KING VIGENCIA DE PRUEBA se agotó', mensaje)
        self.assertIn('Tu vendedora ya está avisada', mensaje)
        self.orden.invalidate_recordset()
        actividad = self.actividades()
        self.assertEqual(len(actividad), 1)
        self.assertEqual(actividad.user_id, self.vendedora)
        self.assertIn('quiso pagar', self.orden.message_ids[0].body)
        # Reintentar no llena a la vendedora de avisos: uno cada rato.
        self.assertTrue(self.orden._dcasa_enlace_puede_abrir_pago())
        self.assertEqual(len(self.actividades()), 1)

    def test_dos_lineas_del_mismo_producto_se_suman(self):
        self.orden.write({'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        self.poner_existencias(1)
        self.assertTrue(self.orden._dcasa_enlace_puede_abrir_pago(), 'pide 2 y queda 1')
        self.poner_existencias(2)
        self.assertIsNone(self.orden._dcasa_enlace_puede_abrir_pago())

    def test_se_apaga_en_ajustes(self):
        self.poner_existencias(0)
        self.env['dcasa.za.ajustes'].obtener().enlace_pago_frenar_agotados = False
        self.assertIsNone(self.orden._dcasa_enlace_puede_abrir_pago())

    def test_sin_enlace_no_se_revisa(self):
        self.poner_existencias(0)
        self.orden.dcasa_enlace_vence = False
        self.assertIsNone(self.orden._dcasa_enlace_puede_abrir_pago())

    def test_una_venta_confirmada_no_se_revisa(self):
        self.poner_existencias(1)
        self.orden.action_confirm()
        self.poner_existencias(0)
        self.assertEqual(self.orden._dcasa_enlace_agotados(), [])


@tagged('post_install', '-at_install')
class TestLaPaginaDelEnlace(EnlaceVigenciaComun, HttpCase):
    """Lo que ve el cliente sin sesión al abrir el enlace."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def ruta(self):
        enlace = self.sacar_enlace()
        return enlace[len(self.orden.get_base_url()):]

    def pagar(self):
        """Lo que hace el botón «Pagar» al abrir el pago (``/my/orders/<id>/transaction``)."""
        proveedor = self.env['payment.provider'].sudo().search([('code', '=', 'none')], limit=1)
        respuesta = self.url_open(
            f'/my/orders/{self.orden.id}/transaction',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {
                'access_token': self.orden.access_token, 'provider_id': proveedor.id, 'payment_method_id': 0,
                'token_id': None, 'amount': self.orden.amount_total, 'flow': 'redirect',
                'tokenization_requested': False, 'landing_route': self.orden.get_portal_url()}}),
            headers={'Content-Type': 'application/json'})
        return respuesta.json()

    def test_dentro_del_tiempo_dice_cuanto_le_queda(self):
        self.poner_existencias(3)
        html = self.url_open(self.ruta()).text
        self.assertIn('o_dcasa_enlace_reloj', html)
        self.assertIn('para pagar con este', html)
        self.assertIn('pedirle uno nuevo a tu vendedora', html)
        self.assertIn('o_sale_portal_paynow', html)

    def test_vencido_dice_que_pida_otro_y_no_deja_pagar(self):
        self.poner_existencias(3)
        ruta = self.ruta()
        self.orden.dcasa_enlace_vence = fields.Datetime.now() - timedelta(minutes=1)
        html = self.url_open(ruta).text
        self.assertIn('Este enlace de pago venció', html)
        self.assertIn('Pídele a tu vendedora que te mande uno nuevo', html)
        self.assertNotIn('o_sale_portal_paynow', html)
        error = self.pagar().get('error', {})
        self.assertIn('Este enlace de pago venció', json.dumps(error, ensure_ascii=False))

    def test_vencida_una_venta_confirmada_tampoco_ofrece_pagar(self):
        self.poner_existencias(3)
        self.orden.action_confirm()
        ruta = self.ruta()
        self.assertIn('payment_amount=', ruta)
        self.assertIn('o_sale_portal_paynow', self.url_open(ruta).text)
        self.orden.dcasa_enlace_vence = fields.Datetime.now() - timedelta(minutes=1)
        self.assertNotIn('o_sale_portal_paynow', self.url_open(ruta).text)

    def test_agotado_no_abre_el_pago(self):
        self.ruta()
        self.poner_existencias(0)
        error = self.pagar().get('error', {})
        self.assertIn('se agotó', json.dumps(error, ensure_ascii=False))
