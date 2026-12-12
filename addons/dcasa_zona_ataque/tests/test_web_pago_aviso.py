"""«Web: pago pendiente» y la Zona (pedido de la dueña, 2026-12-11; caso S02866): cuando la tienda confirma sola
una compra web sin pago, el aviso llega también a la gente de la Zona de Ataque (no a los agentes de IA), y un
comprobante por validar de la Zona frena el vencimiento y cuenta como pista de «posible pago»."""
from odoo import Command
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.addons.website_dcasa.models.pago_web import PARAMETRO_HORAS, RESUMEN_DEL_AVISO
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestAvisoDeLaCompraWebSinPago(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.cliente = cls.env['res.partner'].create({'name': 'Cliente web zona', 'phone': '+507 6000-0003'})
        cls.producto = cls.env['product.product'].create({
            'name': 'Cama web zona', 'type': 'consu', 'list_price': 120.0, 'taxes_id': [Command.clear()]})
        cls.caja = new_test_user(cls.env, login='caja_web_zona', groups='base.group_user,dcasa_base.group_caja')
        cls.persona = new_test_user(cls.env, login='persona_web_zona',
                                    groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.agente = new_test_user(cls.env, login='agente_web_zona',
                                   groups='base.group_user,dcasa_zona_ataque.group_za_agente')

    def pedido_web(self):
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        orden.action_confirm()
        return orden

    def test_el_aviso_llega_a_caja_y_a_la_persona_de_la_zona_pero_no_al_agente(self):
        self.assertTrue(self.agente._brian_es_agente())
        orden = self.pedido_web()
        avisados = orden.activity_ids.filtered(lambda a: a.summary == RESUMEN_DEL_AVISO).user_id
        self.assertIn(self.caja, avisados)
        self.assertIn(self.persona, avisados, 'la Zona le escribe al cliente para que pague')
        self.assertNotIn(self.agente, avisados, 'un agente de IA no recibe tareas')

    def test_un_comprobante_por_validar_frena_la_cancelacion_y_es_pista_de_pago(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_HORAS, '1')
        orden = self.pedido_web()
        caso = self.env['dcasa.za.caso'].sudo().create({
            'partner_id': self.cliente.id, 'motivo_ingreso': R.MOTIVOS_DE_INGRESO[0][0]})
        self.env['dcasa.za.comprobante'].sudo().create({
            'caso_id': caso.id, 'orden_id': orden.id, 'monto_esperado': orden.amount_total, 'forma': 'yappy'})
        self.assertIn('Comprobante por validar en Caja', orden.with_user(self.caja).dcasa_web_posible_pago)
        orden.date_order = orden.date_order.replace(year=2026, month=1, day=1)
        self.assertEqual(self.env['sale.order']._dcasa_cron_cancelar_web_sin_pago(), 0)
        self.assertEqual(orden.state, 'sale')
