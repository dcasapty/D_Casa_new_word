"""La etiqueta de venta con la escalera del envío (2026-12-20): «Espera envío» mientras el pedido a domicilio no
llega y, cuando el chofer marca «Entregado», «Ya tiene su pedido» (o «Completado» si está pagado completo) al instante,
en el chat y en su caso de la Zona. Todo inventado (CLIENTE DE PRUEBA…)."""
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.tests import tagged

from .common import ChoferesComun


@tagged('post_install', '-at_install')
class TestEtiquetaConLaEntrega(ChoferesComun):

    def setUp(self):
        super().setUp()
        self.ajustes.modo_ofrecer = 'zona'
        self.Conv = self.env['dcasa.conversacion']

    def despachar(self, salida):
        for movimiento in salida.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
        salida.move_ids.picked = True
        salida.with_context(skip_backorder=True).button_validate()

    def test_espera_envio_hasta_que_el_chofer_entrega(self):
        pedido = self.pedido_envio
        conv = self.Conv.create({'canal': 'whatsapp_cloud', 'id_externo': '50760009998',
                                 'partner_id': pedido.partner_id.id, 'estado': 'humano'})
        conv.sudo().write({'desenlace': 'compro', 'desenlace_auto': True, 'desenlace_orden_id': pedido.id})
        self.assertEqual((conv.etapa_venta, conv.etapa_venta_auto), (EV.ESPERA_ENVIO, True))
        # Validar la salida es «Listo en bodega», no entregado: sigue esperando su envío.
        self.despachar(self.entrega_envio)
        self.sincronizar()
        self.assertEqual(self.Conv._etapa_venta_de_la_venta(pedido), EV.ESPERA_ENVIO)
        self.mario.write({'estado': 'suspendido'})
        self.Entrega.with_user(self.zona)._mandar_orden(pedido)
        entrega = self.Entrega.search([('order_id', '=', pedido.id)])
        entrega._salir(self.luis)
        self.assertEqual(conv.etapa_venta, EV.ESPERA_ENVIO)
        entrega._marcar(self.luis, 'entregada')
        esperado = EV.COMPLETADO if self.Conv._etapa_venta_pagado_completo(pedido) else EV.YA_TIENE
        self.assertEqual(conv.etapa_venta, esperado, 'al instante, sin esperar el cron')

    def test_sin_envio_que_contar_es_la_regla_de_conversaciones(self):
        self.assertIsNone(self.pedido_envio.copy()._dcasa_logistica())   # un borrador: nada que contar
        self.assertIn(self.Conv._etapa_venta_de_la_venta(self.pedido_envio.copy()),
                      (EV.COMPRO, EV.ESPERA_ENVIO, EV.COMPLETADO, EV.YA_TIENE))
