"""Ajustes › «Google Analytics»: dónde la dueña pega el ID de medición (docs/ANALITICA.md).

El valor vive en el campo nativo de Odoo, ``website.google_analytics_key``: aquí solo hay una pantalla donde ella sí
lo alcanza y puede guardarlo. La de Odoo (Ajustes › Sitio web) es del grupo «Editor y diseñador», que en D'CASA nadie
tiene, y escribir en el sitio también es de ese grupo (``access_website_designer``): por eso el campo de esta pantalla
no es el «related» de Odoo, que se escribiría como la usuaria y le diría «No tienes permiso para modificar registros
"Sitio web"». Se escribe con sudo, solo desde Ajustes (grupo «Administración/Ajustes» en la vista y en el menú), y
pasa por la misma validación del sitio (``website._dcasa_revisar_id_analitica``).
"""
from odoo import api, fields, models

from .analitica import RE_ID_MEDICION, es_produccion, normalizar_id


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_analitica_id = fields.Char(
        'ID de medición de Google Analytics', compute='_compute_dcasa_analitica_id',
        inverse='_inverse_dcasa_analitica_id', readonly=False,
        help='Empieza por G- (por ejemplo G-ABC123XYZ4). Lo ves en Google Analytics › Administrar › Flujos de datos '
             '› tu sitio web. Vacío = no se mide nada.')
    dcasa_analitica_estado = fields.Char('Estado', compute='_compute_dcasa_analitica_estado')

    @api.depends('website_id')
    def _compute_dcasa_analitica_id(self):
        for ajustes in self:
            ajustes.dcasa_analitica_id = ajustes.website_id.google_analytics_key or ''

    def _inverse_dcasa_analitica_id(self):
        for ajustes in self:
            sitio = ajustes.website_id.sudo()
            if sitio:
                sitio._dcasa_analitica_guardar(ajustes.dcasa_analitica_id)

    @api.depends('dcasa_analitica_id', 'website_id')
    def _compute_dcasa_analitica_estado(self):
        for ajustes in self:
            clave = normalizar_id(ajustes.dcasa_analitica_id)
            if not clave:
                texto = self.env._('Apagado: no se mide nada. Pega el ID de medición y guarda para encenderlo.')
            elif not RE_ID_MEDICION.match(clave):
                texto = self.env._('Ese ID no tiene la forma G-… : al guardar te avisamos y no se guarda.')
            else:
                texto = self.env._(
                    'Listo: la etiqueta de Google se descarga solo después de que cada visitante acepta las cookies '
                    '(al guardar se enciende el aviso de cookies). El personal con sesión no se mide.')
            if not es_produccion():
                texto += ' ' + self.env._('Este servidor no es el de producción: aquí no se carga nada.')
            ajustes.dcasa_analitica_estado = texto
