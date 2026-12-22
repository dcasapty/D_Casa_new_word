"""«Cédula / Pasaporte / RUC» en la ficha del cliente, y el correo con un dominio poco común (2026-12-22).

El número sigue en ``vat`` (de ahí lo leen la factura, la factura electrónica y «un dato, una persona»): el tipo solo
dice qué documento es. Vacío (todas las fichas de antes): se deduce de su forma. El pasaporte también va en ``vat``: es
donde ``dcasa_fe_pa`` busca la «identificación extranjera»; para que salga como receptor extranjero, la ficha lleva su
país (o el tipo de receptor), como siempre. Un pasaporte nunca lleva DV, así que no pasa por contribuyente.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_socios.models import bien_escrito as B

from . import identificacion as I


class ResPartner(models.Model):
    _inherit = 'res.partner'

    dcasa_tipo_id = fields.Selection(
        I.TIPOS, 'Documento', copy=False,
        help='Qué documento es el número de al lado. Vacío: se deduce de su forma. Un pasaporte se escribe con sus '
             'letras y números, sin guiones; si el cliente es extranjero, pon también su país.')
    dcasa_correo_revisado = fields.Boolean(
        'El correo está bien escrito así', copy=False,
        help='El correo tiene un dominio parecido a uno conocido (gmail, hotmail…) y se confirmó que es así. Si el '
             'correo cambia, se borra solo.')
    dcasa_correo_raro = fields.Boolean(compute='_compute_dcasa_correo_raro')

    @api.model
    def _commercial_fields(self):
        return super()._commercial_fields() + ['dcasa_tipo_id']

    @api.depends('email')
    def _compute_dcasa_correo_raro(self):
        for partner in self:
            partner.dcasa_correo_raro = B.problema_del_correo(partner.email)[0] == 'dedo'

    def _dcasa_problema_del_correo(self, texto=None):
        """``bien_escrito.problema_del_correo`` del correo de la ficha (o de ``texto``), sin repetir «¿Quisiste
        decir…?» si ya se confirmó que está bien así."""
        self.ensure_one()
        texto = self.email if texto is None else texto
        codigo, sugerencia = B.problema_del_correo(texto)
        if codigo == 'dedo' and self.dcasa_correo_revisado \
                and (texto or '').strip().lower() == (self.email or '').strip().lower():
            return None, None
        return codigo, sugerencia

    def write(self, vals):
        if 'email' in vals and 'dcasa_correo_revisado' not in vals and any(
                (p.email or '').strip().lower() != (vals['email'] or '').strip().lower()
                for p in self.filtered('dcasa_correo_revisado')):
            vals = {**vals, 'dcasa_correo_revisado': False}
        return super().write(vals)

    @api.onchange('vat', 'dcasa_tipo_id')
    def _onchange_dcasa_identificacion(self):
        """Al escribir la cédula: mayúsculas y guiones en su sitio, y un aviso si no se entiende o es poco común. No
        bloquea: la ficha se guarda igual."""
        if not self.vat or not self.env.user.has_group('base.group_user') or (
                self.country_id and self.country_id.code != 'PA' and not self.dcasa_tipo_id):
            return None
        datos = I.revisar(self.vat, self.dcasa_tipo_id)
        titulo = self.env._('Revisa el documento')
        if not datos['ok']:
            return {'warning': {'title': titulo, 'message': I.mensaje(self.env, datos['codigo'], self.dcasa_tipo_id)}}
        if datos['valor'] != self.vat:
            self.vat = datos['valor']
        if datos['dv'] and not self.l10n_pa_dv:
            self.l10n_pa_dv = datos['dv']
        if self.dcasa_tipo_id and datos['tipo'] != self.dcasa_tipo_id:
            self.dcasa_tipo_id = datos['tipo']
        if datos['aviso']:
            return {'warning': {'title': titulo, 'message': self.env._(
                '%s no es una forma común de cédula o RUC. Si así sale en el documento, déjalo.', datos['valor'])}}
        return None
