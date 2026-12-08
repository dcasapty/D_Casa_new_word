"""La persona de la Zona de Ataque no entra al reparto de las vendedoras."""
from odoo import api, models


class DcasaReparto(models.Model):
    _inherit = 'dcasa.reparto'

    @api.model
    def _vendedoras(self):
        """Quienes reciben lo que reparte Juan y las ventas que vuelven al panel: sin las personas de la Zona (a ellas
        les
        toca por turno lo de la Zona) ni los agentes de IA."""
        return super()._vendedoras() - self.env['res.users']._za_personas() - self.env['res.users']._za_agentes()
