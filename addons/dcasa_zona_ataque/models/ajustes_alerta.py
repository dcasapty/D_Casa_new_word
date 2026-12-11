"""El ajuste de la alerta de «caso sin atender» (ver ``caso_alerta.py``).

Va en su propio archivo para no tocar ``ajustes.py``. Es el único ajuste de la Zona con una cifra de fábrica distinta de
vacío: 24 horas (pedido de la dueña, 2026-12-11). 0 = apagado.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

HORAS_DE_FABRICA_SIN_ATENDER = 24.0
MAX_HORAS_SIN_ATENDER = 24.0 * 30


class ZaAjustesAlerta(models.Model):
    _inherit = 'dcasa.za.ajustes'

    horas_alerta_sin_atender = fields.Float(
        'Avisar si un caso lleva sin atender (horas)', default=HORAS_DE_FABRICA_SIN_ATENDER, tracking=True,
        help='Si un caso asignado a una persona de la Zona lleva más de estas horas sin que la persona (o su agente de '
             'IA) haga nada con él, la Zona le avisa UNA sola vez por caso: una tarea en Odoo y un mensaje de '
             'Telegram si tiene su Telegram vinculado. 24 horas de fábrica. 0 = no avisa.')

    @api.constrains('horas_alerta_sin_atender')
    def _check_horas_alerta_sin_atender(self):
        for ajustes in self:
            if not 0 <= ajustes.horas_alerta_sin_atender <= MAX_HORAS_SIN_ATENDER:
                raise ValidationError(self.env._(
                    'Las horas para avisar de un caso sin atender van de 0 (apagado) a %s.',
                    int(MAX_HORAS_SIN_ATENDER)))
