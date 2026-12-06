"""La venta atribuida a la Zona de Ataque (la medición, después, lee de aquí)."""
from odoo import fields, models

from .crm_lead import GRUPOS_DE_LA_ZONA


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups=GRUPOS_DE_LA_ZONA,
        help='La venta que la Zona de Ataque cerró o en la que intervino. Lo marca el sistema, nunca se escribe a mano.')
