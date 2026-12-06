"""La venta que la Zona cerró y devolvió al panel de ventas: cuándo.

Se escribe UNA sola vez, por el servidor (``dcasa.za.caso._al_cerrarse_la_venta``), y así un segundo pago de la misma
venta no la devuelve dos veces ni avisa dos veces a la vendedora de la entrega.
"""
from odoo import fields, models

from .reglas import GRUPOS_DE_LA_ZONA


class SaleOrderCierre(models.Model):
    _inherit = 'sale.order'

    dcasa_za_cerrada_en = fields.Datetime(
        'Devuelta al panel de ventas', readonly=True, copy=False, groups=GRUPOS_DE_LA_ZONA,
        help='Cuándo la Zona cerró esta venta (Caja ya confirmó el pago) y la devolvió al panel de ventas para la '
             'entrega. La marca el sistema, nunca a mano.')
