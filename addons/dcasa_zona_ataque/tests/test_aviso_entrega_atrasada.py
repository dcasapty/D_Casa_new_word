"""El recordatorio de una compra web pagada que no sale (decisión del dueño, 2026-12-19): pasadas las horas de los
Ajustes (48 de fábrica), a la gente de la Zona le llega por Telegram la lista, cada compra a lo sumo una vez al día y
solo mientras no salga. Sin datos de contacto del cliente."""
import itertools
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.dcasa_zona_ataque.models.avisos_al_instante import SaleOrderAvisosAlInstante
from odoo.addons.website_dcasa.models.pago_web import SaleOrderPagoWeb
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from .common import AHORA

CONTADOR = itertools.count(1)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCompraWebQueNoSale(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.cliente = cls.env['res.partner'].create({'name': 'Rosa Atrasada Pérez', 'phone': '+507 6000-4848',
                                                     'email': 'rosa.atrasada@example.com'})
        cls.cama = cls.env['product.product'].create({
            'name': 'Cama Atrasada', 'type': 'consu', 'list_price': 300.0, 'invoice_policy': 'order',
            'taxes_id': [Command.clear()]})
        cls.za = cls.env['dcasa.za.ajustes'].obtener()
        cls.proveedor = cls.env.ref('payment.payment_provider_transfer', raise_if_not_found=False) \
            or cls.env['payment.provider'].search([('code', '=', 'custom'), ('custom_mode', '=', 'wire_transfer')],
                                                  limit=1)

    def setUp(self):
        super().setUp()
        self.mandados = []
        parche = patch.object(SaleOrderAvisosAlInstante, '_za_mandar_a_la_zona',
                              lambda _orden, texto, orden=None: self.mandados.append(texto) or 1)
        parche.start()
        self.addCleanup(parche.stop)
        # Los avisos al instante de la venta y del pago no son lo que se prueba aquí.
        parche_web = patch.object(SaleOrderPagoWeb, '_dcasa_telegram_despues', lambda *_a, **_k: 0)
        parche_web.start()
        self.addCleanup(parche_web.stop)

    def compra(self, horas_atras=50, pagada=True, web=True):
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': self.website.id if web else False,
            'order_line': [Command.create({'product_id': self.cama.id, 'product_uom_qty': 1})]})
        orden.action_confirm()
        if pagada:
            metodo = self.proveedor.payment_method_ids[:1] or self.env['payment.method'].search([], limit=1)
            tx = self.env['payment.transaction'].create({
                'provider_id': self.proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
                'currency_id': orden.currency_id.id, 'partner_id': self.cliente.id,
                'reference': f'PRUEBA-ATRASO-{orden.id}-{next(CONTADOR)}', 'sale_order_ids': [Command.set(orden.ids)]})
            tx._set_done()
        orden.sudo().date_order = fields.Datetime.now() - timedelta(hours=horas_atras)
        self.mandados.clear()   # los avisos al instante de la venta y del pago no son lo que se prueba aquí
        return orden

    def recordar(self, horas_despues=0):
        ahora = fields.Datetime.now() + timedelta(hours=horas_despues)
        with freeze_time(ahora):
            return self.env['sale.order']._za_recordar_entregas_web(ahora)

    def test_de_fabrica_48_horas_y_encendido(self):
        self.assertTrue(self.za.aviso_entrega_atrasada)
        self.assertEqual(self.za.horas_entrega_atrasada, 48.0)
        for malo in (0, 24.0 * 30 + 1):
            with self.assertRaises(ValidationError):
                self.za.horas_entrega_atrasada = malo

    def test_recuerda_la_compra_pagada_que_no_sale_sin_datos_de_contacto(self):
        orden = self.compra(horas_atras=50)
        self.assertEqual(self.recordar(), 1)
        self.assertEqual(len(self.mandados), 1)
        texto = self.mandados[0]
        self.assertIn('48 h sin salir', texto)
        self.assertIn(orden.name, texto)
        self.assertIn('Rosa', texto)
        for privado in ('6000-4848', '60004848', 'example.com', 'Pérez'):
            self.assertNotIn(privado, texto)

    def test_antes_de_las_horas_no_recuerda(self):
        self.compra(horas_atras=30)
        self.assertEqual(self.recordar(), 0)
        self.assertFalse(self.mandados)

    def test_una_vez_al_dia_y_al_otro_dia_otra_vez(self):
        self.compra(horas_atras=50)
        self.assertEqual(self.recordar(), 1)
        self.assertEqual(self.recordar(horas_despues=1), 0, 'el mismo día no se repite')
        self.assertEqual(self.recordar(horas_despues=25), 1, 'al día siguiente, si sigue sin salir, otra vez')

    def test_sin_pago_o_fuera_de_la_web_no_cuenta(self):
        self.compra(pagada=False)
        self.compra(web=False)
        self.assertEqual(self.recordar(), 0)

    def test_si_ya_salio_no_se_recuerda(self):
        orden = self.compra(horas_atras=50)
        for salida in orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing'):
            salida.action_cancel()
        self.assertEqual(self.recordar(), 0)

    def test_apagado_no_recuerda(self):
        self.compra(horas_atras=50)
        self.za.aviso_entrega_atrasada = False
        self.assertEqual(self.recordar(), 0)

    def test_las_horas_son_las_de_los_ajustes(self):
        self.za.horas_entrega_atrasada = 24
        self.compra(horas_atras=30)
        self.assertEqual(self.recordar(), 1)
        self.assertIn('24 h sin salir', self.mandados[0])
