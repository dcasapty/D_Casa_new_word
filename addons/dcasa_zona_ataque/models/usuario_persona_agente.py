"""El aviso de «Persona» y «Agente» a la vez (decisión del dueño, 2026-12-19).

Un usuario con el grupo «Agente de Zona de Ataque» se trata como un agente de IA (``_brian_es_agente``): sin el botón
de la Zona en el Inicio, sin los avisos al instante y sin poder vincular el Telegram de la Zona. Si además tiene
«Persona de la Zona de Ataque», una persona de verdad queda tratada como robot (le pasó a Hillary el 2026-12-18) o un
agente puede aprobar lo que él mismo propone. Lo correcto: la persona, solo «Persona»; su agente, solo «Agente».

No se bloquea (Gerencia puede tener un caso raro): al marcar los dos en la ficha del usuario sale un aviso que explica
qué quitar.
"""
from odoo import api, models

GRUPO_PERSONA = 'dcasa_zona_ataque.group_za_persona'
GRUPO_AGENTE = 'dcasa_zona_ataque.group_za_agente'


class ResUsersPersonaAgente(models.Model):
    _inherit = 'res.users'

    @api.private
    def _za_es_persona_y_agente(self):
        """¿Tiene los dos grupos de la Zona (directos o heredados)? Mira lo que hay en la ficha, guardado o no."""
        self.ensure_one()
        persona = self.env.ref(GRUPO_PERSONA, raise_if_not_found=False)
        agente = self.env.ref(GRUPO_AGENTE, raise_if_not_found=False)
        if not persona or not agente:
            return False
        grupos = self.group_ids
        todos = grupos | grupos.mapped('all_implied_ids')
        return persona in todos and agente in todos

    @api.onchange('group_ids')
    def _onchange_za_persona_y_agente(self):
        if self._za_es_persona_y_agente():
            return {'warning': {
                'title': self.env._('Persona y Agente de la Zona a la vez'),
                'message': self.env._(
                    'Este usuario quedó como «Persona de la Zona de Ataque» y como «Agente de Zona de Ataque». Con '
                    '«Agente» el sistema lo trata como una inteligencia artificial: no ve el botón de la Zona en el '
                    'Inicio, no le llegan los avisos al instante y no puede vincular el Telegram de la Zona.\n\n'
                    'Si es una persona, deja solo «Persona». Si es su agente de IA, deja solo «Agente».'),
            }}
        return None
