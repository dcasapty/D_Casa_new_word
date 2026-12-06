"""La oportunidad sabe de qué caso de la Zona es (solo lo ven la Zona y Gerencia: la vendedora no se entera)."""
from odoo import fields, models

GRUPOS_DE_LA_ZONA = ('dcasa_zona_ataque.group_za_persona,dcasa_zona_ataque.group_za_agente,'
                     'sales_team.group_sale_manager,base.group_system')


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups=GRUPOS_DE_LA_ZONA)
