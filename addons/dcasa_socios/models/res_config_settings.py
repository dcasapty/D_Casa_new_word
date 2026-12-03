from odoo import fields, models

from .atencion import PARAM_SOLO_GERENCIA
from .sale_order import PARAM_PUNTOS_EN_CARRITO


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_puntos_en_carrito = fields.Selection(
        [('premios', 'Solo los premios del catálogo'),
         ('todo', 'Premios del catálogo y puntos sueltos contra cualquier producto')],
        string='Puntos en el carrito web', default='premios',
        config_parameter=PARAM_PUNTOS_EN_CARRITO,
        help='Cómo usa sus puntos un socio en la tienda web. Con «puntos sueltos», el descuento sale de '
             'canje.puntosPorDolar en puntos.json. Las dos opciones están probadas.')
    dcasa_acceso_solo_gerencia = fields.Boolean(
        string='Solo Gerencia da acceso a la cuenta de un socio', config_parameter=PARAM_SOLO_GERENCIA,
        help='Apagado (como viene): en «Atender a un socio», cualquiera de Ventas le da al cliente el enlace o el '
             'código para elegir su PIN y desbloquea su cuenta; queda anotado en la ficha con su nombre. Encendido: '
             'esas dos cosas las hace solo Gerencia.')
