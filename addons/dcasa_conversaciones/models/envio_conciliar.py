"""Poner al día un primer mensaje que «no se sabe si salió» cuando el cliente lo contesta (2026-12-11).

Un mensaje por el QR queda «por enviar» (o, tras agotar los intentos, «no se pudo enviar») con la marca
``envio_incierto`` cuando el Worker no contestó bien: el puente pudo haberlo mandado antes de que la respuesta llegara.
Lo normal es que el reintento (con la misma llave de envío) lo aclare, pero si pasó la hora de reintentos, o si el
cliente contesta antes, la pantalla seguía diciendo «error» sobre un mensaje que sí llegó.

Si el cliente contesta POR PRIMERA VEZ una conversación que empezamos nosotros (el número QR no le había escrito nunca),
lo que le mandamos primero sí le llegó: el mensaje queda «enviado». Solo esos (los del libro de primeros mensajes y
marcados como dudosos); un mensaje cualquiera de una conversación ya viva no se toca, porque que el cliente conteste no
prueba que ESE mensaje haya llegado.
"""
from odoo import models

from .mensaje import CLAVE_SISTEMA
from .seguimiento_qr import CANAL_QR


class DcasaConversacionConciliar(models.Model):
    _inherit = 'dcasa.conversacion'

    def _despues_de_mensaje(self, mensaje):
        primera_respuesta = mensaje.autor == 'cliente' and not self.ultimo_mensaje_cliente
        super()._despues_de_mensaje(mensaje)
        if primera_respuesta and self.canal == CANAL_QR and self.dcasa_iniciada_por == 'equipo':
            self._conciliar_primer_mensaje_contestado(mensaje)

    def _conciliar_dudosos(self, mensaje):
        """Los primeros mensajes nuestros de esta conversación que no se sabía si habían salido y son anteriores a
        ``mensaje`` (la respuesta del cliente)."""
        return self.env['dcasa.mensaje'].sudo().search([
            ('conversacion_id', '=', self.id), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente'),
            ('envio_incierto', '=', True), ('estado_envio', 'in', ('por_enviar', 'fallido')),
            ('dcasa_primer_contacto_id', '!=', False), ('ts', '<', mensaje.ts)])

    def _conciliar_primer_mensaje_contestado(self, mensaje):
        """Marca «enviado» el primer mensaje dudoso: el cliente lo contestó. Nunca hace fallar al mensaje que llegó."""
        self.ensure_one()
        dudosos = self._conciliar_dudosos(mensaje)
        if not dudosos:
            return self.env['dcasa.mensaje']
        dudosos.with_context(**{CLAVE_SISTEMA: True}).write({
            'estado_envio': 'enviado', 'error_envio': False, 'envio_incierto': False})
        self._aviso(self.env._('El cliente contestó: el primer mensaje que no se sabía si había salido, sí le llegó.'))
        return dudosos
