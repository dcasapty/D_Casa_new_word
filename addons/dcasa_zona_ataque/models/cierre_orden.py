"""La venta que la Zona cerró y devolvió al panel de ventas: cuándo.

Dos marcas, las dos las escribe SOLO el servidor (``dcasa.za.caso._al_cerrarse_la_venta``; ver ``cierre_dinero.py``):

* ``dcasa_za_pago_visto_en``: cuándo la Zona vio el primer pago real de la venta y anotó lo suyo (la etapa del caso, el
  libro y la ruta del cliente). Se escribe una vez: un reintento de la entrega no repite nada de eso.
* ``dcasa_za_cerrada_en``: cuándo la venta quedó devuelta al panel de ventas CON su vendedora de la entrega. Si la
  entrega falla o no hay a quién dársela, queda vacía y un cron la reintenta; así un segundo pago de la misma venta no
  la devuelve dos veces ni avisa dos veces a la vendedora.
"""
from odoo import fields, models

from .reglas import GRUPOS_DE_LA_ZONA


class SaleOrderCierre(models.Model):
    _inherit = 'sale.order'

    dcasa_za_pago_visto_en = fields.Datetime(
        'Pago visto por la Zona', readonly=True, copy=False, groups=GRUPOS_DE_LA_ZONA,
        help='Cuándo la Zona vio el primer pago real de esta venta y anotó lo suyo. La marca el sistema, nunca a mano.')
    dcasa_za_cerrada_en = fields.Datetime(
        'Devuelta al panel de ventas', readonly=True, copy=False, groups=GRUPOS_DE_LA_ZONA,
        help='Cuándo la Zona cerró esta venta (Caja ya confirmó el pago) y la devolvió al panel de ventas para la '
             'entrega, con su vendedora. La marca el sistema, nunca a mano.')
