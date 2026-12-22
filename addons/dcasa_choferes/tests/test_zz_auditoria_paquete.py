"""Auditoría del paquete (2026-12-22): «Elegir entrega» de «Mis pedidos» se salta el freno del envío."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_mis_pedidos import MisPedidosComun


@tagged('post_install', '-at_install')
class TestAuditoriaMisPedidos(MisPedidosComun):

    def test_d1_elegir_entrega_con_un_pago_en_linea_en_curso(self):
        """Va a domicilio con su envío cobrado y le falta el punto; el cliente está pagando en línea. «Elegir entrega»
        no puede quitarle el envío: ese pago ya no confirmaría la venta («¿Cómo se entrega?» sí lo frena)."""
        cliente = self.pedido_envio.partner_id.create({'name': 'Aud Cliente', 'phone': '6000-0931'})
        orden = self.de_la_zona(self.cotizacion(cliente, metodo=False))
        orden.sudo().set_delivery_line(self.env['sale.order'].sudo()._dcasa_envio_transportista(), 25.0)
        orden.sudo().dcasa_za_a_domicilio = True
        self.mensaje_con_foto(cliente, ts=fields.Datetime.now() + timedelta(minutes=1))
        proveedor = self.env['payment.provider'].sudo().with_context(active_test=False).search([], limit=1)
        metodo = self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1)
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': cliente.id, 'reference': 'AUD-MP',
            'state': 'pending', 'sale_order_ids': [(6, 0, orden.ids)]})
        antes = orden.amount_total
        with self.assertRaises(UserError):
            self.env['dcasa.envio.reglas']._tocable(orden)
        try:
            self.Mis.with_user(self.zona).accion(orden.id, 'entrega')
        except UserError:
            pass      # lo correcto: que lo frene
        orden.invalidate_recordset()
        self.assertEqual(orden.amount_total, antes)
