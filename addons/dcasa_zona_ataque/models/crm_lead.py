"""La oportunidad sabe de qué caso de la Zona es (solo lo ven la Zona y Gerencia: la vendedora no se entera)."""
from odoo import fields, models

from .reglas import GRUPOS_DE_LA_ZONA



class CrmLead(models.Model):
    _inherit = 'crm.lead'

    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups=GRUPOS_DE_LA_ZONA)
