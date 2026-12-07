"""El catálogo para el agente de la Zona: solo la ETIQUETA de existencia.

``buscar_productos`` y ``ver_producto`` (de ``dcasa_brian``) devuelven las existencias como número, y además fallaban
para el usuario del agente de la Zona (sin permiso sobre ``stock.move``). Para ese perfil corren con ``sudo`` acotado
(``HERRAMIENTAS_CON_SUDO_ACOTADO`` en ``herramientas_za.py``: el usuario sigue siendo el agente) y aquí se les quita
todo número: queda la etiqueta de siempre (disponible, pocas, agotado; la que ve el cliente en la tienda y la que
define el diseño de la Zona), en la fila, en la ficha y en cada variante; nada de «existencias por almacén». Gerencia
y el agente de gerencia siguen con sus números.
"""
from odoo import api, models
from odoo.addons.dcasa_brian.models import herramientas_comun as c

from .agentes_za import es_agente_de_la_zona

CLAVES_CON_NUMEROS = ('existencias', 'existencias_total', 'existencias_por_almacen')


class BrianHerramientasZonaCatalogo(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _b_fila_producto(self, plantilla):
        fila = super()._b_fila_producto(plantilla)
        if es_agente_de_la_zona(self.env.user):
            fila.pop('existencias', None)
            fila['disponibilidad'] = self._j_existencias(plantilla)
        return fila

    @api.model
    def _b_ficha_producto(self, plantilla):
        ficha = super()._b_ficha_producto(plantilla)
        if es_agente_de_la_zona(self.env.user):
            for clave in CLAVES_CON_NUMEROS:
                ficha.pop(clave, None)
            ficha['disponibilidad'] = self._j_existencias(plantilla)
            for fila, variante in zip(ficha.get('variantes') or [], plantilla.product_variant_ids[:c.MAX_FILAS],
                                      strict=False):
                fila.pop('existencias', None)
                fila['disponibilidad'] = self._j_existencias(plantilla, variante)
        return ficha
