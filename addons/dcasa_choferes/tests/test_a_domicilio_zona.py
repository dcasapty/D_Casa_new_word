"""«Se le lleva a domicilio» desde la Zona cuenta como envío en Bodega (pedido del dueño, 2026-12-20).

El enlace de pago de la Zona deja la venta «a domicilio» sin método de entrega ni envío cobrado
(``sale.order.dcasa_za_a_domicilio``). Bodega decidía «sin definir» y, al validar la salida, la entrega no llegaba a
los choferes. Ahora es un envío: se ofrece sola, como las que llevan su línea de envío.
"""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestADomicilioDeLaZonaEsUnEnvio(TransactionCase):

    def test_a_domicilio_sin_metodo_es_un_envio_y_sin_marca_sigue_sin_definir(self):
        cliente = self.env['res.partner'].create({'name': 'Cliente Domicilio Zona'})
        producto = self.env['product.product'].create({'name': 'Cama de prueba', 'list_price': 100})
        orden = self.env['sale.order'].create({
            'partner_id': cliente.id, 'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1})]})
        Bodega = self.env['dcasa.bodega'].sudo()
        flete = Bodega._productos_flete(orden.order_line.product_id)
        salida = self.env['stock.picking'].browse()
        self.assertEqual(Bodega._como(salida, orden, flete), 'sin_definir', 'nunca se adivina')
        orden.dcasa_za_a_domicilio = True
        self.assertEqual(Bodega._como(salida, orden, flete), 'envio')
