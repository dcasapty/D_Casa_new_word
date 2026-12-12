"""Los eventos de compra de Google Analytics 4 con los mismos productos de punta a punta (docs/SEO.md › Qué se mide).

El navegador de verdad está en test_analitica_eventos_navegador.py; aquí, lo que el servidor escribe en las páginas.
Ninguna prueba llama a Google.
"""
import html as html_lib
import json
import os
import re
from unittest.mock import patch

from odoo import Command
from odoo.tests import new_test_user, tagged

from .http_flush import HttpConFlush

ID_GA = 'G-ABC123XYZ4'


@tagged('post_install', '-at_install')
class TestEventosDeCompraGA4(HttpConFlush):
    """Los eventos de compra con los nombres estándar de GA4 y los mismos productos de punta a punta."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.mesa = cls.env['product.product'].create({
            'name': 'MESA GA4 PRUEBA', 'type': 'consu', 'list_price': 120.0, 'is_published': True, 'sale_ok': True,
            'taxes_id': [Command.clear()], 'default_code': 'REF-PROVEEDOR-XYZ',
            # La portada muestra los 8 primeros de su categoría por orden: con el catálogo real cargado, uno nuevo no
            # entraría.
            'website_sequence': -1000,
            'public_categ_ids': [Command.set(cls.env.ref('website_dcasa.public_category_recamaras').ids)]})
        panama = cls.env.ref('base.pa')
        cls.cliente_partner = cls.env['res.partner'].create({
            'name': 'CLIENTE GA4 PRUEBA', 'email': 'cliente.ga4@example.com', 'phone': '6000-7777',
            'street': 'Calle de Prueba 1', 'city': 'La Chorrera', 'country_id': panama.id})
        cls.cliente = cls.env['res.users'].create({
            'name': 'CLIENTE GA4 PRUEBA', 'login': 'cliente_ga4', 'password': 'clave-cliente-ga4-123',
            'partner_id': cls.cliente_partner.id, 'group_ids': [Command.set([cls.env.ref('base.group_portal').id])]})

    def setUp(self):
        super().setUp()
        parche = patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion'})
        parche.start()
        self.addCleanup(parche.stop)
        self.website.google_analytics_key = False
        self.website.cookies_bar = False

    def encender(self):
        self.website._dcasa_analitica_guardar(ID_GA)

    def carrito(self, cantidad=2):
        self.authenticate(self.cliente.login, 'clave-cliente-ga4-123')
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.mesa.product_tmpl_id.id, 'product_id': self.mesa.id, 'quantity': cantidad})
        return self.env['sale.order'].search([('partner_id', '=', self.cliente_partner.id),
                                              ('website_id', '=', self.website.id)], order='id desc', limit=1)

    def test_item_de_analytics_con_el_codigo_publico_y_el_nombre_del_cliente(self):
        from ..models.analitica_eventos import item_de_linea  # noqa: PLC0415
        pedido = self.carrito()
        item = item_de_linea(pedido.order_line[0])
        self.assertEqual(item['item_id'], self.mesa.dcasa_codigo_publico)
        self.assertRegex(item['item_id'], r'^DC-')
        self.assertNotIn('REF-PROVEEDOR', json.dumps(item), 'la referencia del proveedor no sale a Google')
        self.assertEqual(item['item_name'], 'Mesa GA4 Prueba')
        self.assertEqual((item['price'], item['quantity'], item['currency']), (120.0, 2, 'USD'))

    def test_el_checkout_lleva_begin_checkout_solo_con_la_medicion_encendida(self):
        self.carrito()
        sin = self.url_open('/shop/checkout').text
        self.assertIn('id="shop_checkout"', sin)
        self.assertNotIn('dcasa-ga-datos', sin)
        self.encender()
        con = self.url_open('/shop/checkout').text
        crudo = re.search(r'<script type="application/json" id="dcasa-ga-datos">(.*?)</script>', con, re.S)
        self.assertTrue(crudo, 'el checkout lleva los productos para begin_checkout')
        dato = json.loads(crudo.group(1))
        self.assertEqual(dato['evento'], 'begin_checkout')
        self.assertEqual(dato['datos']['currency'], 'USD')
        self.assertEqual(dato['datos']['value'], 240.0, 'sin ITBMS y sin envío')
        self.assertEqual([i['item_id'] for i in dato['datos']['items']], [self.mesa.dcasa_codigo_publico])
        self.assertNotIn('transaction_id', dato['datos'], 'todavía no es una compra')
        self.assertNotIn('cliente.ga4@example.com', con.split('dcasa-ga-datos')[1].split('</script>')[0])

    def test_purchase_lleva_el_numero_del_pedido_y_las_ventas_sin_itbms_ni_envio(self):
        from ..controllers.analitica import AnaliticaCompra  # noqa: PLC0415
        pedido = self.carrito().sudo()
        dato = AnaliticaCompra().order_2_return_dict(pedido)
        self.assertEqual(dato['transaction_id'], pedido.name)
        self.assertEqual(dato['currency'], 'USD')
        self.assertEqual(dato['value'], 240.0)
        self.assertEqual(dato['tax'], pedido.amount_tax)
        self.assertEqual(dato['affiliation'], pedido.company_id.name)
        self.assertEqual([i['item_id'] for i in dato['items']], [self.mesa.dcasa_codigo_publico])
        self.assertEqual(dato['items'][0]['quantity'], 2)
        self.assertNotIn('shipping', dato, 'sin envío en el pedido')

    def test_purchase_separa_el_envio_y_no_lo_cuenta_como_producto(self):
        from ..controllers.analitica import AnaliticaCompra  # noqa: PLC0415
        pedido = self.carrito().sudo()
        envio = self.env['product.product'].create({'name': 'ENVÍO GA4', 'type': 'service', 'list_price': 15.0})
        self.env['sale.order.line'].create({'order_id': pedido.id, 'product_id': envio.id, 'price_unit': 15.0,
                                            'product_uom_qty': 1, 'is_delivery': True})
        dato = AnaliticaCompra().order_2_return_dict(pedido)
        self.assertEqual(dato['value'], 240.0, 'las ventas sin el envío')
        self.assertEqual(dato['shipping'], 15.0)
        self.assertEqual(len(dato['items']), 1)

    def test_la_confirmacion_lleva_el_purchase_para_el_javascript_de_odoo(self):
        pedido = self.carrito()
        self.url_open('/shop/checkout')
        html = self.url_open('/shop/confirmation').text
        crudo = re.search(r'data-order-tracking-info="([^"]*)"', html)
        if not crudo:
            self.skipTest('La confirmación no se dibuja sin un pago empezado (la cubre el navegador)')
        dato = json.loads(html_lib.unescape(crudo.group(1)))
        self.assertEqual(dato['transaction_id'], pedido.name)

    def test_view_item_usa_el_mismo_codigo_en_la_ficha(self):
        self.encender()
        self.authenticate(None, None)
        info = self.make_jsonrpc_request('/website_sale/get_combination_info', {
            'product_template_id': self.mesa.product_tmpl_id.id, 'product_id': self.mesa.id,
            'combination': [], 'add_qty': 1})
        dato = info['product_tracking_info']
        self.assertEqual(dato['item_id'], self.mesa.dcasa_codigo_publico)
        self.assertEqual(dato['item_name'], 'Mesa GA4 Prueba')

    def test_las_tarjetas_de_un_clic_llevan_el_producto_solo_con_la_medicion_encendida(self):
        self.authenticate(None, None)
        sin = self.url_open('/').text
        self.assertNotIn('data-dcasa-ga-item', sin)
        self.encender()
        con = self.url_open('/').text
        formas = re.findall(r'<form[^>]*action="/dcasa/carrito/agregar"[^>]*>', con)
        self.assertTrue(formas)
        hallada = next((f for f in formas if self.mesa.dcasa_codigo_publico in html_lib.unescape(f)), None)
        self.assertTrue(hallada, 'la tarjeta de la mesa lleva su item para add_to_cart')
        item = json.loads(html_lib.unescape(re.search(r'data-dcasa-ga-item="([^"]*)"', hallada).group(1)))
        self.assertEqual(item['item_id'], self.mesa.dcasa_codigo_publico)
        self.assertEqual((item['price'], item['quantity'], item['currency']), (120.0, 1, 'USD'))
        self.assertNotIn('REF-PROVEEDOR', hallada)

    def test_el_personal_con_sesion_no_lleva_nada_de_esto(self):
        self.encender()
        new_test_user(self.env, login='ga4_staff', password='clave-ga4-staff-123', groups='base.group_user')
        self.authenticate('ga4_staff', 'clave-ga4-staff-123')
        self.assertNotIn('data-dcasa-ga-item', self.url_open('/').text)
