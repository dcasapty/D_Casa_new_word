"""Lo común de las pruebas de las herramientas del CIERRE para los agentes de IA de la Zona: los perfiles de agente de
``AgenteZaCase`` con los productos, el tope, el envío, el PDF y los pasos de la venta de ``CierreCase``.

Ojo: aquí ``self.za`` es la API de la PERSONA (como en ``CierreCase``); los ajustes de la Zona son ``self.ajustes``.
"""
from odoo import fields

from .comun_agentes_za import TEXTO, AgenteZaCase
from .test_cierre_comun import CierreCase
from .test_cierre_pagos import foto_de_prueba
from .test_comprobante import TEXTO_PRIVADO, jpeg_de_prueba


class AgenteCierreCase(AgenteZaCase, CierreCase):

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.Comprobante = self.env['dcasa.za.comprobante']
        # Un cliente de la cola, de la persona, con su celular.
        self.partner, self.oficial, self.lead, self.caso = self.caso_de_persona('Marta Cierre', '61010001')

    def ultimo_envio(self):
        return self.envios()[-1]

    def con_foto(self):
        """La cama con su foto principal (y publicada, como la deja ``CierreCase``)."""
        self.cama.product_tmpl_id.image_1920 = foto_de_prueba()
        return self.cama.product_tmpl_id

    def cotizada_por_la_persona(self, caso=None, *productos):
        """Una cotización de borrador armada por la persona; deja libre el turno (para que actúe un agente)."""
        caso = caso or self.caso
        orden = self.cotizada(caso, *productos)
        self.soltar(caso)
        return orden

    def comprobante_pendiente(self):
        """El cliente manda su comprobante por el chat del QR y la persona lo manda a Caja: ``(orden, factura, mensaje,
        comprobante)``. Al final la persona devuelve el caso al asistente (queda libre para un agente)."""
        orden = self.confirmada(self.cotizada(self.caso))
        factura = self.facturada(orden)
        self.za.za_enviar(self.caso.id, TEXTO)
        adjunto = self.env['ir.attachment'].create({
            'name': 'comprobante.jpg', 'raw': jpeg_de_prueba(), 'mimetype': 'image/jpeg'})
        mensaje = self.Mensaje.create({
            'conversacion_id': self.caso.conversacion_id.id, 'id_mensaje': f'wamid.cmp.{adjunto.id}',
            'direccion': 'entrante', 'autor': 'cliente', 'tipo': 'mensaje', 'texto': TEXTO_PRIVADO,
            'estado_envio': 'recibido', 'ts': fields.Datetime.now(), 'adjunto_ids': [(6, 0, adjunto.ids)]})
        datos = self.za.za_enviar_comprobante_a_caja(self.caso.id, mensaje.id, orden.id, 'yappy')
        self.za.za_devolver_al_asistente(self.caso.id)   # la persona suelta el chat: Juan (o un agente) lo sigue
        return orden, factura, mensaje, self.Comprobante.browse(datos['comprobante']['id'])
