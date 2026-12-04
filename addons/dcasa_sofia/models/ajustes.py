"""Los ajustes de Sofía viven en Ajustes de Juan (Conversaciones › Configuración), en su propio grupo."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class JuanAjustesSofia(models.Model):
    _inherit = 'dcasa.juan.ajustes'

    sofia_manana = fields.Boolean(
        'Sofía revisa el CRM cada mañana', default=True, tracking=True,
        help='Media hora después de abrir, Sofía revisa el CRM y deja sus propuestas para el día. Con el botón se '
             'puede pedir cuando quieras.')
    sofia_telegram = fields.Boolean(
        'Resumen de la mañana por Telegram', default=True, tracking=True,
        help='Cada vendedora recibe lo suyo y Gerencia el resumen de todo (solo quien tiene Telegram vinculado).')
    sofia_dias_sin_repetir = fields.Integer(
        'Lo descartado no vuelve en (días)', default=7, tracking=True,
        help='Si alguien descarta una propuesta, Sofía no la vuelve a proponer en estos días.')
    sofia_dias_datos = fields.Integer(
        'No volver a pedir sus datos en (días)', default=30, tracking=True,
        help='A quien ya se le pidió su nombre o su correo no se le vuelve a pedir en estos días.')

    sofia_minutos_sin_revisar = fields.Integer(
        'Avisar a Gerencia si Sofía no revisó (minutos después de abrir)', default=90, tracking=True,
        help='Si pasan estos minutos desde que abrimos y la revisión de la mañana no corrió (o falló), Gerencia recibe '
             'un aviso por Telegram, una sola vez al día. La revisión corre entre 30 y 60 minutos después de abrir. '
             'Con 0 no se avisa.')

    @api.constrains('sofia_minutos_sin_revisar')
    def _check_sofia_minutos_sin_revisar(self):
        for ajustes in self:
            if ajustes.sofia_minutos_sin_revisar and not 90 <= ajustes.sofia_minutos_sin_revisar <= 600:
                raise ValidationError(self.env._(
                    '«Avisar a Gerencia si Sofía no revisó» va de 90 a 600 minutos (la revisión corre hasta una hora '
                    'después de abrir), o 0 para no avisar.'))

    @api.constrains('sofia_dias_sin_repetir', 'sofia_dias_datos')
    def _check_sofia_dias(self):
        for ajustes in self:
            if not 1 <= ajustes.sofia_dias_sin_repetir <= 60:
                raise ValidationError(self.env._('«Lo descartado no vuelve en» va de 1 a 60 días.'))
            if not 7 <= ajustes.sofia_dias_datos <= 365:
                raise ValidationError(self.env._('«No volver a pedir sus datos en» va de 7 a 365 días.'))
