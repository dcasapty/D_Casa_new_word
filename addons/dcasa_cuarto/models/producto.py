from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    dcasa_cuarto_apto = fields.Boolean(
        'Se puede previsualizar en el cuarto del cliente', default=False, copy=False,
        help='Si está marcado, está publicado y su categoría está habilitada en Sitio web › Previsualiza tu cuarto, '
             'el cliente puede ver esta cama en su cuarto. Solo camas en la primera versión.')
