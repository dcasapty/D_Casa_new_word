"""Ajustes › «Google Analytics»: Search Console y las existencias para Google (docs/SEO.md).

Misma razón y mismas reglas que el ID de medición (models/analitica_ajustes.py): la sección «Sitio web» de Ajustes es
del grupo «Editor y diseñador», que en D'CASA nadie tiene, y escribir en el sitio también lo exige. Estos campos no son
«related»: se escriben con sudo, solo desde Ajustes (grupo «Administración/Ajustes» en la vista y en el menú), y pasan
por la misma validación del sitio.
"""
from odoo import api, fields, models

from .seo import RE_ARCHIVO_SEARCH_CONSOLE, normalizar_search_console


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_search_console = fields.Char(
        'Archivo de verificación de Search Console', compute='_compute_dcasa_search_console',
        inverse='_inverse_dcasa_search_console', readonly=False,
        help='El nombre del archivo que te da Search Console al verificar con «Archivo HTML», por ejemplo '
             'google1234567890abcdef.html. Vacío = sin verificación por archivo.')
    dcasa_search_console_estado = fields.Char(
        'Estado de Search Console', compute='_compute_dcasa_search_console_estado')
    dcasa_seo_disponibilidad = fields.Boolean(
        'Decirle a Google si hay existencias', compute='_compute_dcasa_seo_disponibilidad',
        inverse='_inverse_dcasa_seo_disponibilidad', readonly=False,
        help='Encendido: la ficha de cada mueble le dice a Google lo mismo que le dice al cliente (disponible, quedan '
             'pocas o agotado), nunca el número. Apagado: Google no recibe nada de existencias.')

    @api.depends('website_id')
    def _compute_dcasa_search_console(self):
        for ajustes in self:
            ajustes.dcasa_search_console = ajustes.website_id.google_search_console or ''

    def _inverse_dcasa_search_console(self):
        for ajustes in self:
            sitio = ajustes.website_id.sudo()
            if sitio:
                sitio._dcasa_search_console_guardar(ajustes.dcasa_search_console)

    @api.depends('dcasa_search_console', 'website_id')
    def _compute_dcasa_search_console_estado(self):
        for ajustes in self:
            archivo = normalizar_search_console(ajustes.dcasa_search_console)
            if not archivo:
                texto = self.env._(
                    'Sin verificación por archivo. Si ya verificaste dcasapty.com en Search Console con el registro '
                    'del dominio (DNS), no hace falta pegar nada aquí.')
            elif not RE_ARCHIVO_SEARCH_CONSOLE.match(archivo):
                texto = self.env._(
                    'Ese nombre no tiene la forma google1234567890abcdef.html: al guardar te avisamos y no se guarda.')
            else:
                texto = self.env._(
                    'Listo: el sitio responde en /%s con lo que Search Console espera. Ya puedes tocar «Verificar» '
                    'en Search Console.', archivo)
            ajustes.dcasa_search_console_estado = texto

    @api.depends('website_id')
    def _compute_dcasa_seo_disponibilidad(self):
        for ajustes in self:
            ajustes.dcasa_seo_disponibilidad = ajustes.website_id.dcasa_seo_disponibilidad

    def _inverse_dcasa_seo_disponibilidad(self):
        for ajustes in self:
            sitio = ajustes.website_id.sudo()
            if sitio and sitio.dcasa_seo_disponibilidad != ajustes.dcasa_seo_disponibilidad:
                sitio.dcasa_seo_disponibilidad = ajustes.dcasa_seo_disponibilidad
                if 'dcasa.tienda.pendiente' in self.env:
                    # Las fichas guardadas en el borde llevan la disponibilidad en su JSON-LD.
                    self.env['dcasa.tienda.pendiente']._dcasa_marcar([0], 'existencias para Google')
