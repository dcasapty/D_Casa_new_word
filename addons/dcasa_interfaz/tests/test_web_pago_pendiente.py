"""«Web: pago pendiente» en el Inicio y en las estadísticas (pedido de la dueña, 2026-12-11; caso S02866): una
compra de la tienda en línea confirmada SIN pago recibido no cuenta como compra en «Compraron en la web y aún no se
entregan» ni en «Vendido» por pedidos confirmados: sale aparte. La definición vive en ``website_dcasa``
(``dcasa_web_pago_pendiente``)."""
from datetime import timedelta

from odoo import Command, fields
from odoo.addons.website_dcasa.models.pago_web import PARAMETRO_SEPARAR
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWebPagoPendienteEnElInicio(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.Orden = cls.env['sale.order']
        cls.cliente = cls.env['res.partner'].create({'name': 'Cliente web inicio', 'phone': '+507 6000-0002'})
        cls.producto = cls.env['product.product'].create({
            'name': 'Mesa web inicio', 'type': 'consu', 'list_price': 80.0, 'taxes_id': [Command.clear()]})

    def pedido_web(self):
        orden = self.Orden.create({
            'partner_id': self.cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        orden.action_confirm()
        return orden

    def pagar(self, orden):
        proveedor = self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        tx = self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': self.cliente.id,
            'reference': f'PRUEBA-INICIO-{orden.id}', 'sale_order_ids': [Command.set(orden.ids)]})
        tx._set_done()

    def cifras(self):
        datos = self.env['dcasa.tablero'].obtener_datos()
        return {c['clave']: c for c in datos['cifras']}

    def abre(self, cifra):
        return self.Orden.search(cifra['accion']['domain'])

    def test_la_compra_sin_pago_sale_aparte_y_la_pagada_sigue_en_compraron(self):
        sin_pago, pagada = self.pedido_web(), self.pedido_web()
        self.pagar(pagada)
        cifras = self.cifras()
        compraron, pendiente = cifras['web'], cifras['web_pago_pendiente']
        self.assertEqual(compraron['titulo'], 'Compraron en la web y aún no se entregan')
        self.assertEqual(pendiente['titulo'], 'Web: pago pendiente')
        self.assertIn(pagada, self.abre(compraron))
        self.assertNotIn(sin_pago, self.abre(compraron), 'sin dinero recibido no es una compra')
        self.assertIn(sin_pago, self.abre(pendiente))
        self.assertNotIn(pagada, self.abre(pendiente))
        self.assertEqual(compraron['valor'], len(self.abre(compraron)))
        self.assertEqual(pendiente['valor'], len(self.abre(pendiente)))
        self.assertEqual(pendiente['accion']['res_model'], 'sale.order')

    def test_cada_pedido_esta_en_una_sola_de_las_dos(self):
        self.pedido_web()
        pagada = self.pedido_web()
        self.pagar(pagada)
        cifras = self.cifras()
        self.assertFalse(self.abre(cifras['web']) & self.abre(cifras['web_pago_pendiente']))

    def test_con_el_interruptor_apagado_todo_queda_como_antes(self):
        sin_pago = self.pedido_web()
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_SEPARAR, 'no')
        cifras = self.cifras()
        self.assertNotIn('web_pago_pendiente', cifras)
        self.assertIn(sin_pago, self.abre(cifras['web']), 'como hoy: la cuenta como compra')
        self.assertEqual(cifras['web']['detalle'], 'Pedidos confirmados de la tienda en línea')

    def test_vendido_por_pedidos_confirmados_no_cuenta_la_compra_sin_pago(self):
        sin_pago, pagada = self.pedido_web(), self.pedido_web()
        self.pagar(pagada)
        hoy = fields.Date.context_today(self.env['res.users'])
        Tablero = self.env['dcasa.tablero']
        contados = Tablero._pedidos_confirmados(hoy - timedelta(days=1), hoy + timedelta(days=1))
        self.assertIn(pagada, contados)
        self.assertNotIn(sin_pago, contados)
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_SEPARAR, 'no')
        contados = Tablero._pedidos_confirmados(hoy - timedelta(days=1), hoy + timedelta(days=1))
        self.assertIn(sin_pago, contados, 'apagado: como antes')
