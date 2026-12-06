"""Quién trabaja la Zona de Ataque."""
from odoo import api, models

from .ajustes import GRUPO_AGENTE, GRUPO_PERSONA


class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.private
    @api.model
    def _za_personas(self):
        """Las personas de la Zona (usuarios internos activos con el rol «Zona de Ataque»)."""
        grupo = self.env.ref(GRUPO_PERSONA, raise_if_not_found=False)
        if not grupo:
            return self.browse()
        return self.sudo().search([('all_group_ids', 'in', grupo.ids), ('share', '=', False)])

    @api.private
    @api.model
    def _za_agentes(self):
        """Los usuarios de los agentes de IA de la Zona (rol «Agente de Zona de Ataque»)."""
        grupo = self.env.ref(GRUPO_AGENTE, raise_if_not_found=False)
        if not grupo:
            return self.browse()
        return self.sudo().search([('all_group_ids', 'in', grupo.ids), ('share', '=', False)])
