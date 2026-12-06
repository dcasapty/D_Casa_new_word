"""Lo que escribe o recibe la Zona queda ESCONDIDO a la vendedora que tenía al cliente.

Cada mensaje nuevo de un chat de la Zona (el del QR, o el oficial de donde venía, desde el día del pase) nace con
``dcasa_za_oculto``. Una regla de registro (``security/za_security.xml``) le quita esos mensajes al equipo de ventas: la
vendedora ve su chat tal como estaba el día del pase y nada de lo posterior (ni lo de la Zona ni lo del cliente).
Gerencia,
la persona de la Zona y los agentes lo ven todo. Tampoco se copian a la ficha del cliente (el chatter lo leería).
"""
from odoo import api, fields, models

from .reglas import GRUPOS_DE_LA_ZONA


class DcasaMensaje(models.Model):
    _inherit = 'dcasa.mensaje'

    dcasa_za_oculto = fields.Boolean(
        'Escondido a las vendedoras', readonly=True, copy=False, index='btree_not_null', groups=GRUPOS_DE_LA_ZONA,
        help='Lo escribió la Zona, o el cliente después del pase: la vendedora que tenía al cliente no lo ve.')

    @api.model
    def _crear_si_no_existe(self, valores):
        conv = self.env['dcasa.conversacion'].sudo().browse(valores.get('conversacion_id'))
        caso = conv.dcasa_za_caso_id
        if caso and caso.abierto:
            ts = valores.get('ts') or fields.Datetime.now()
            if conv.dcasa_za_oculta or (conv.dcasa_za_corte and ts >= conv.dcasa_za_corte):
                valores = dict(valores, dcasa_za_oculto=True)
        mensaje, creado = super()._crear_si_no_existe(valores)
        if creado and mensaje.dcasa_za_oculto and not conv.dcasa_za_hay_ocultos:
            conv.write({'dcasa_za_hay_ocultos': True})
        return mensaje, creado

    def _publicar_en_chatter(self):
        """Lo escondido no se copia a la ficha del cliente: ahí lo leería quien no debe."""
        if self.sudo().dcasa_za_oculto:
            return
        return super()._publicar_en_chatter()

    def _enviar(self):
        """Después de enviar lo que escribió una persona de la Zona por el QR, Juan calla el tiempo PROPIO de la
        Zona: el Worker pausa a Juan los minutos de Ajustes de Juan en cada envío de vendedora (120), así que Odoo le
        dice enseguida el estado y hasta cuándo (``POST /odoo/estado``, ``pausada_hasta``). Nunca hace fallar el
        envío."""
        salieron = super()._enviar()
        chats = self.exists().sudo().filtered(
            lambda m: m.autor == 'vendedora' and m.tipo == 'mensaje' and m.estado_envio == 'enviado').conversacion_id
        for chat in chats:
            if chat._za_chat_qr():
                chat._za_seguro('avisarle al Worker hasta cuándo calla Juan', chat._avisar_estado_al_worker)
        return salieron
