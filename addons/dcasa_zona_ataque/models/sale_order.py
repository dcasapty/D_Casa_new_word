"""La venta atribuida a la Zona de Ataque (la medición, después, lee de aquí) y el origen «Zona de Ataque» de las
cotizaciones que arma su agente."""
from odoo import api, fields, models

from .reglas import GRUPOS_DE_LA_ZONA

# El texto que ``cotizar`` pone en «Documento de origen» al armar la cotización (antes de que existiera la marca).
ORIGEN_DE_LA_COTIZACION = 'Zona de Ataque'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups=GRUPOS_DE_LA_ZONA,
        help='La venta que la Zona de Ataque cerró o en la que intervino. Lo marca el sistema, nunca a mano.')
    # Aparte del caso, porque el caso también se anota en pedidos que ya existían (la tienda los armó y la Zona los
    # cerró): esos conservan su origen. Esta marca la pone solo ``cotizar`` al CREAR la cotización.
    dcasa_za_armada = fields.Boolean(
        'La armó la Zona de Ataque', readonly=True, copy=False, index='btree_not_null',
        help='La cotización la armó el agente de la Zona de Ataque con «cotizar». Por eso su origen es «Zona de '
             'Ataque» y no sale en las cotizaciones de la tienda. Lo marca el sistema, nunca a mano. Duplicarla no '
             'copia la marca.')

    @api.depends('dcasa_za_armada')
    def _compute_dcasa_origen(self):
        """«Zona de Ataque» para lo que armó su agente, salvo que sea del chatbot o de la web (esos orígenes mandan).
        Quien la cotiza sigue siendo la vendedora de la Zona (``user_id``): solo cambia de dónde salió."""
        super()._compute_dcasa_origen()
        for orden in self:
            if orden.dcasa_origen == 'vendedora' and orden.dcasa_za_armada:
                orden.dcasa_origen = 'zona'

    @api.model
    def _dcasa_marcar_origen_zona(self):
        """Al instalar o actualizar: las cotizaciones que la Zona armó antes de que existiera este origen (salían con
        «Vendedora» y caían en el panel de la tienda) pasan a «Zona de Ataque», y sus facturas con ellas.

        Se reconocen por el caso de la Zona y por el texto que ``cotizar`` les puso en «Documento de origen». Un pedido
        de la tienda que la Zona solo cerró lleva el caso pero otro origen: no se toca."""
        ordenes = self.sudo().with_context(active_test=False).search([
            ('dcasa_za_caso_id', '!=', False), ('origin', '=', ORIGEN_DE_LA_COTIZACION),
            ('dcasa_za_armada', '=', False)])
        if ordenes:
            # El origen y el de sus facturas se recalculan solos al cambiar la marca.
            ordenes.write({'dcasa_za_armada': True})
