"""«Enviar por WhatsApp» (el asistente de la factura, ``dcasa_conversaciones/wizard/whatsapp_envio.py``) a un cliente de
la Zona: el texto lo ve, lo cambia y lo manda una persona, así que la guardia le avisa y no le quita oraciones, igual
que en la caja de la Zona (``ESCRITO_A_MANO``, 2026-12-22). Fuera de la Zona la llave no hace nada; un agente de IA
sigue con la guardia estricta (``_za_a_mano_de_persona``)."""
from odoo import models

from .conversacion import CLAVE_A_MANO, ESCRITO_A_MANO


class WhatsappEnvio(models.TransientModel):
    _inherit = 'dcasa.whatsapp.envio'

    def action_enviar(self):
        return super(WhatsappEnvio, self.with_context(**{CLAVE_A_MANO: ESCRITO_A_MANO})).action_enviar()
