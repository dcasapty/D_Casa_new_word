"""El ajuste del escalón «la cotización vence hoy o mañana» en el orden de la cola (ver ``reglas.puntuaciones``).

Va en su propio archivo para no tocar ``ajustes.py``. De fábrica vale 1.0 (la misma escala de los pesos del valor y del
interés, que valen 1.0 y 1.0): un escalón claro, pero que no pasa por encima de quien acaba de contestar ni de lo que
ya manda la cola (primero los que contestaron, al final los que ya tienen su mensaje y esperan). 0 = apagado.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from . import reglas as R


class ZaAjustesCola(models.Model):
    _inherit = 'dcasa.za.ajustes'

    peso_vence_pronto = fields.Float(
        'Peso de «la cotización vence hoy o mañana»', default=R.PESO_VENCE_PRONTO_DE_FABRICA, tracking=True,
        help='Cuánto sube en la cola un cliente cuya cotización vence hoy o mañana (el día de «Válida hasta» de la '
             'cotización, hora de Panamá). Se suma a los otros dos pesos del orden de la cola: 1.0 de fábrica, la '
             'misma escala. Nunca pasa por encima de quien acaba de contestar, y a quien ya se le escribió y espera su '
             'respuesta sigue yendo al final. 0 = no cuenta.')

    @api.constrains('peso_vence_pronto')
    def _check_peso_vence_pronto(self):
        for ajustes in self:
            if not 0 <= ajustes.peso_vence_pronto <= R.MAX_PESO_VENCE_PRONTO:
                raise ValidationError(self.env._(
                    'El peso de «la cotización vence hoy o mañana» va de 0 (apagado) a %s.',
                    int(R.MAX_PESO_VENCE_PRONTO)))
