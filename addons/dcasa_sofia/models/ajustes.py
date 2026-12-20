"""Los ajustes de Sofía viven en Ajustes de Juan (Conversaciones › Configuración), en su propio grupo."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import str2bool

PARAM_BLOQUE_IA = 'dcasa_sofia.bloque_ia_gerencia'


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

    # Vive en un parámetro del sistema (``PARAM_BLOQUE_IA``; sin valor = encendido): lo lee Brian en cada lista de
    # herramientas de un asistente, y ``get_param`` va con caché.
    sofia_bloque_ia = fields.Boolean(
        'Los asistentes de IA de Gerencia pueden aplicar la asignación en bloque',
        compute='_compute_sofia_bloque_ia', inverse='_inverse_sofia_bloque_ia',
        help='Encendido (decisión del dueño, 2026-12-20): un asistente de IA que tenga Gerencia de ventas (Duet) ve '
             '«asignar_vendedora_en_bloque» y puede aplicarla; cada vez queda en la bitácora de Brian y deja su '
             'resumen en el chat interno con su nombre. Apagado: ni la ve; la aplica una persona de Gerencia. '
             'Juan, el asistente de los clientes, nunca.')

    def _compute_sofia_bloque_ia(self):
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAM_BLOQUE_IA)
        for ajustes in self:
            ajustes.sofia_bloque_ia = str2bool(valor or 'True', default=True)

    def _inverse_sofia_bloque_ia(self):
        Parametros = self.env['ir.config_parameter'].sudo()
        for ajustes in self:
            antes = str2bool(Parametros.get_param(PARAM_BLOQUE_IA) or 'True', default=True)
            if antes == bool(ajustes.sofia_bloque_ia):
                continue
            Parametros.set_param(PARAM_BLOQUE_IA, 'True' if ajustes.sofia_bloque_ia else 'False')
            ajustes.message_post(body=self.env._(
                '«Los asistentes de IA de Gerencia pueden aplicar la asignación en bloque»: %s.',
                self.env._('encendido') if ajustes.sofia_bloque_ia else self.env._('apagado')))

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
