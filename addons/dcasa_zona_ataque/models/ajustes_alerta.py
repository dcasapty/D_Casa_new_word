"""El ajuste de la alerta de «caso sin atender» (ver ``caso_alerta.py``).

Va en su propio archivo para no tocar ``ajustes.py``. Es el único ajuste de la Zona con una cifra de fábrica distinta de
vacío: 24 horas (pedido de la dueña, 2026-12-11). 0 = apagado.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

HORAS_DE_FABRICA_SIN_ATENDER = 24.0
# Caso CALIENTE (el cliente preguntó y no cerró): se avisa antes. 3 horas, decisión del dueño (2026-12-19).
HORAS_DE_FABRICA_CALIENTE = 3.0
MAX_HORAS_SIN_ATENDER = 24.0 * 30


class ZaAjustesAlerta(models.Model):
    _inherit = 'dcasa.za.ajustes'

    horas_alerta_sin_atender = fields.Float(
        'Avisar si un caso lleva sin atender (horas)', default=HORAS_DE_FABRICA_SIN_ATENDER, tracking=True,
        help='Si un caso asignado a una persona de la Zona lleva más de estas horas sin que la persona (o su agente de '
             'IA) haga nada con él, la Zona le avisa UNA sola vez por caso: una tarea en Odoo y un mensaje de '
             'Telegram si tiene su Telegram vinculado. 24 horas de fábrica. 0 = no avisa.')

    horas_alerta_caliente = fields.Float(
        'Avisar si un caso CALIENTE lleva sin atender (horas)', default=HORAS_DE_FABRICA_CALIENTE, tracking=True,
        help='Lo mismo, pero para los casos calientes (el cliente preguntó y no cerró): se avisa antes porque un '
             'cliente caliente se enfría. 3 horas de fábrica. 0 = los calientes usan las horas de arriba.')

    @api.constrains('horas_alerta_sin_atender', 'horas_alerta_caliente')
    def _check_horas_alerta_sin_atender(self):
        for ajustes in self:
            for horas in (ajustes.horas_alerta_sin_atender, ajustes.horas_alerta_caliente):
                if not 0 <= horas <= MAX_HORAS_SIN_ATENDER:
                    raise ValidationError(self.env._(
                        'Las horas para avisar de un caso sin atender van de 0 (apagado) a %s.',
                        int(MAX_HORAS_SIN_ATENDER)))
