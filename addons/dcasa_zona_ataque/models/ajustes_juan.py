"""Quién da el seguimiento: la Zona de Ataque o Juan (decisión de la dueña, 2026-12-11).

Los Ajustes de Juan tienen el interruptor «Seguimientos automáticos de Juan». Apagado, Juan ya no pide el seguimiento
n.º 1 (a las 5 horas) ni el n.º 2 (a los 5 días): los da la Zona. Pero un interruptor apagado nunca puede dejar a un
cliente sin nadie que lo siga, así que Juan sigue como antes MIENTRAS la Zona no pueda atender. Aquí se responde esa
pregunta, solo con lo que Odoo ya sabe (sin llamar al puente en cada conversación):

* el WhatsApp de seguimiento (el QR) está apagado: la Zona no puede escribirle a nadie;
* el QR es «Solo interno» (docs/WHATSAPP_INTERNO.md): por ahí ya no se le escribe a ningún cliente;
* el botón rojo está puesto (la Zona está en pausa, a mano o porque WhatsApp bloqueó el número);
* WhatsApp bloqueó o limitó el número (``bloqueo_desde``);
* el QR lleva desconectado (``qr_caido_desde``: lo anota el vigilante de la conexión, cada minuto);
* no hay ninguna persona ni agente de IA que trabaje la Zona.
"""
from odoo import api, models


class JuanAjustesZona(models.Model):
    _inherit = 'dcasa.juan.ajustes'

    @api.private
    def _zona_atiende_los_seguimientos(self):
        """¿La Zona puede dar seguimiento ahora? Si no, Juan lo sigue dando (ver el módulo)."""
        self.ensure_one()
        if not self.qr_seguimiento_activo or self.qr_caido_desde or self.sudo().qr_solo_interno:
            return False
        za = self.env['dcasa.za.ajustes'].obtener()
        if za.pausada or za.bloqueo_desde:
            return False
        usuarios = self.env['res.users']
        return bool(usuarios._za_personas() or usuarios._za_agentes())
