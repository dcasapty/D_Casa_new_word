"""Brian en plena oferta (diagnóstico de Reyes, 2026-12-09): dice el precio que se cobra hoy, el combo de la campaña,
lo pone (Gerencia) y le pone los precios de hoy a una cotización de antes. Datos inventados."""
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestBrianComboDeCampana(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ir.config_parameter'].sudo().set_param('dcasa.descuento_max_vendedora', '10')
        cls.env.ref('base.group_user').write({
            'implied_ids': [Command.link(cls.env.ref('product.group_product_pricelist').id)]})
        Campana = cls.env['dcasa.campana']
        Campana._dcasa_tarifa_del_sitio()
        sitio = cls.env.ref('website.default_website')
        cls.tarifa = cls.env['product.template']._dcasa_campana_tarifas(sitio)[:1]
        cls.campana = Campana.search([('website_id', '=', sitio.id)]) or Campana.create({'website_id': sitio.id})
        hoy = fields.Date.context_today(cls.campana)
        cls.campana.write({'name': 'Oferta de Prueba', 'fecha_inicio': hoy - timedelta(days=1),
                           'fecha_fin': hoy + timedelta(days=1), 'dcasa_rebaja_combos': False})
        impuesto = cls.env['brian.herramientas']._b_itbms_venta()
        base = {'type': 'consu', 'is_storable': True, 'taxes_id': [Command.set(impuesto.ids)]}
        cls.cama = cls.env['product.product'].create({
            **base, 'name': 'BRIANREYES CAMA KING', 'default_code': 'BRR-CAMA-K', 'list_price': 400.0})
        cls.colchon = cls.env['product.product'].create({
            **base, 'name': 'BRIANREYES COLCHON KING', 'default_code': 'BRR-COL-K', 'list_price': 280.0})
        cls.cama.product_tmpl_id.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 385.0})
        cls.vendedora = new_test_user(cls.env, login='brian_reyes_vendedora', groups='dcasa_base.group_vendedora')
        cls.gerencia = new_test_user(cls.env, login='brian_reyes_gerencia', groups='dcasa_base.group_gerencia')
        cls.cliente = cls.env['res.partner'].create({
            'name': 'BRIANREYES CLIENTE DE PRUEBA', 'phone': '6123-4511',
            'property_product_pricelist': cls.tarifa.id})

    def ejecutar(self, usuario, nombre, argumentos):
        return self.env['brian.herramientas'].with_user(usuario).ejecutar(nombre, argumentos)

    def poner_combo(self):
        respuesta = self.ejecutar(self.gerencia, 'poner_combo_de_campana', {
            'cama': 'BRR-CAMA-K', 'precio': 600, 'colchones': ['BRR-COL-K']})
        self.assertTrue(respuesta['ok'], respuesta)
        return respuesta['datos']

    def test_ver_producto_dice_el_precio_de_la_campana(self):
        respuesta = self.ejecutar(self.vendedora, 'ver_producto', {'producto': 'BRR-CAMA-K'})
        self.assertTrue(respuesta['ok'], respuesta)
        datos = respuesta['datos']
        self.assertEqual(datos['precio_sin_itbms'], '$385.00', 'el que se cobra hoy, no el de lista')
        self.assertEqual(datos['precio_normal']['precio_sin_itbms'], '$400.00')
        self.assertEqual(datos['campana'], 'Oferta de Prueba')
        buscar = self.ejecutar(self.vendedora, 'buscar_productos', {'texto': 'BRIANREYES CAMA'})['datos']
        self.assertEqual(buscar['productos'][0]['precio'], '$385.00')

    def test_gerencia_pone_el_combo_y_todos_lo_ven(self):
        datos = self.poner_combo()
        self.assertTrue(datos['rige_ahora'])
        self.assertEqual(datos['combo_de_campana']['total_sin_itbms'], '$600.00')
        ficha = self.ejecutar(self.vendedora, 'ver_producto', {'producto': 'BRR-CAMA-K'})['datos']
        self.assertEqual(ficha['combo_de_campana']['colchones'][0]['codigo'], 'BRR-COL-K')
        colchones = self.ejecutar(self.vendedora, 'colchones_para_cama', {'cama': 'BRR-CAMA-K'})['datos']
        self.assertEqual(colchones['precio_cama'], '$385.00')
        self.assertEqual(colchones['combo_de_campana']['total_sin_itbms'], '$600.00')

    def test_la_vendedora_no_pone_el_combo(self):
        respuesta = self.ejecutar(self.vendedora, 'poner_combo_de_campana', {
            'cama': 'BRR-CAMA-K', 'precio': 600, 'colchones': ['BRR-COL-K']})
        self.assertFalse(respuesta['ok'])
        self.assertFalse(self.cama.product_tmpl_id.dcasa_campana_combo_precio)

    def test_quitar_el_combo(self):
        self.poner_combo()
        respuesta = self.ejecutar(self.gerencia, 'poner_combo_de_campana', {'cama': 'BRR-CAMA-K', 'precio': 0})
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertFalse(self.cama.product_tmpl_id.dcasa_campana_combo_colchon_ids)

    def test_poner_precios_de_hoy_a_una_cotizacion_de_antes(self):
        self.poner_combo()
        orden = self.env['sale.order'].with_user(self.vendedora).create({
            'partner_id': self.cliente.id,
            'order_line': [Command.create({'product_id': self.cama.id}),
                           Command.create({'product_id': self.colchon.id})]})
        orden.order_line.sudo().write({'dcasa_fecha_precio': fields.Datetime.now() - timedelta(days=5)})
        orden.order_line._dcasa_reponer_precio()
        orden._dcasa_recalcular_combos()
        self.assertEqual(orden.amount_untaxed, 680.0, 'cotizada antes de la oferta: 400 + 280')
        respuesta = self.ejecutar(self.vendedora, 'poner_precios_de_hoy', {'venta': orden.name})
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertEqual(orden.amount_untaxed, 600.0, 'hoy: el combo de la oferta')
        self.assertIn('precios de hoy puestos', respuesta['datos']['mensaje'])
        otra_vez = self.ejecutar(self.vendedora, 'poner_precios_de_hoy', {'venta': orden.name})
        self.assertIn('ya tiene los precios de hoy', otra_vez['datos']['mensaje'])

    def test_avisa_si_el_combo_de_siempre_ya_sale_mas_barato(self):
        """Como la Queen con el Dulces Sueños: con «La campaña también rebaja los combos», cama 385 + colchón en combo
        200 = 585, menos que un combo de la campaña de 600. Gerencia lo sabe al ponerlo."""
        self.campana.dcasa_rebaja_combos = True
        self.colchon.dcasa_precio_combo = 200.0
        datos = self.poner_combo()
        self.assertEqual(len(datos['avisos']), 1)
        self.assertIn('$585.00', datos['avisos'][0])
        self.colchon.dcasa_precio_combo = 250.0
        self.assertNotIn('avisos', self.poner_combo())
