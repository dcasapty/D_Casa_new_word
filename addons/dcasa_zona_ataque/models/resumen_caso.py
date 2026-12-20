"""«✨ Resumen ▾» de la ficha del cliente (boceto de Hillary, nota 8; 2026-12-19): unas líneas de lo que pasó en la
conversación, con «Actualizar».

No se inventa nada nuevo: es el MISMO resumen con IA de Conversaciones (``dcasa.conversacion.resumir_conversacion``),
con su interruptor (Ajustes de Juan › «Resumen con IA») y su regla de lo escondido (``visibilidad_rpc.py``,
``_resumen_ia_compartido``): si el chat tiene mensajes que la vendedora no ve, lo que resume la persona de la Zona no se
guarda en el chat (lo leería la vendedora) y se pide de nuevo cada vez.

CONTRATO PARA LA PANTALLA
-------------------------
* ``za_resumen(caso_id, regenerar=False)`` → ``{texto, generado_en, desde_cache, chat}``. ``chat`` dice de qué chat es:
  ``'qr'`` (el del seguimiento) u ``'oficial'`` (el WhatsApp oficial): el que tuvo lo último que escribió el cliente.
  Cuesta un poco de IA: solo se pide al tocar «Resumen» (y «Actualizar» con ``regenerar=True``). Solo la persona de
  la Zona y Gerencia; un agente de IA lee el chat con sus herramientas, no gasta un resumen.
"""
from odoo import api, models
from odoo.exceptions import UserError


class ZaCasoResumen(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def za_resumen(self, caso_id, regenerar=False):
        """El resumen con IA de la conversación del caso (ver el contrato arriba)."""
        self._za_quien(permitir_agente=False)
        if not isinstance(regenerar, bool):
            raise UserError(self.env._('Regenerar es sí o no.'))
        caso = self._za_caso_para(caso_id, abierto=False).sudo()
        chat = self._za_chat_para_resumir(caso)
        if not chat:
            raise UserError(self.env._('Todavía no hay conversación que resumir.'))
        # Con ``sudo``: el chat del oficial de un cliente de la Zona queda congelado para ventas y la persona no lo lee
        # por la puerta de Conversaciones. La regla de lo escondido se cumple igual (``ve_todo_el_chat``).
        datos = self.env['dcasa.conversacion'].sudo().resumir_conversacion(chat.id, regenerar=regenerar)
        return {'texto': datos.get('texto') or '', 'generado_en': datos.get('generado_en'),
                'desde_cache': bool(datos.get('desde_cache')),
                'chat': 'qr' if chat == caso.conversacion_id else 'oficial'}

    @api.model
    def _za_chat_para_resumir(self, caso):
        """El chat donde el cliente escribió por última vez (el del QR o el oficial); sin mensajes del cliente en
        ninguno, el que exista."""
        chats = (caso.conversacion_id | caso.conversacion_oficial_id).sudo()
        con_cliente = chats.filtered('ultimo_mensaje_cliente')
        if con_cliente:
            return con_cliente.sorted('ultimo_mensaje_cliente', reverse=True)[:1]
        return caso.conversacion_id.sudo() or caso.conversacion_oficial_id.sudo()
