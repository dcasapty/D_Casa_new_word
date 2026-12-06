"""Desde cuándo cuenta la Zona de Ataque: la fecha de inicio que separa «antes de la Zona» de «con la Zona».

Se llena SOLA la primera vez que un cliente pasa a la Zona (ver ``resultados_caso.py``). No es una cifra de negocio: es la
raya que usa la pantalla de resultados para comparar. Gerencia puede corregirla si hace falta (por ejemplo, si el primer caso
fue una prueba). No hay grupo de control: la Zona actúa sobre todos desde el inicio.
"""
from odoo import api, fields, models


class ZaAjustesMedicion(models.Model):
    _inherit = 'dcasa.za.ajustes'

    inicio_en = fields.Datetime(
        'La Zona empezó', tracking=True,
        help='Desde aquí se mide «con la Zona»; lo anterior es «antes de la Zona». Se llena sola cuando el primer cliente '
             'pasa a la Zona; Gerencia puede corregirla.')

    @api.private
    def _inicio_efectivo(self):
        """Cuándo empezó la Zona (UTC): la fecha de los ajustes o, si todavía no se llenó, el pase más viejo; ``False``
        si todavía no pasó nadie."""
        self.ensure_one()
        if self.inicio_en:
            return self.inicio_en
        caso = self.env['dcasa.za.caso'].sudo().search([], order='pasado_en, id', limit=1)
        return caso.pasado_en or False
