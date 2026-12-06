"""«Quedan 2»: Juan, en modo Zona, solo puede crear urgencia con lo que de verdad hay.

El Worker de Juan (contrato C1: ``estado['zona']['urgencia_solo_con_stock']``) solo deja decir «quedan N» si una
herramienta de Juan en Odoo devolvió el ENTERO de existencias en una de estas llaves: ``unidades_reales``,
``existencias``, ``stock``, ``qty_available``, ``free_qty``, ``cantidad_disponible`` o ``unidades_disponibles``. Hasta
hoy las herramientas solo daban una etiqueta (``disponible`` / ``pocas`` / ``agotado``). Aquí se les agrega
``unidades_reales`` (ver el punto de extensión ``_j_unidades_reales`` en ``dcasa_conversaciones``), SOLO cuando la
conversación en la que se usa la herramienta es el chat del QR de un cliente con un caso ABIERTO de la Zona (la misma
condición con la que ``_estado_para_worker`` le manda a Juan la llave ``zona``). Para cualquier otro cliente, nunca:
el número de existencias no sale de la tienda.
"""
from odoo import api, models

from .cotizacion_stock import unidades_libres


class BrianHerramientasZonaStock(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _j_unidades_reales(self, plantilla, variante=None):
        conversacion_id = self.env.context.get('juan_conversacion_id')
        if not conversacion_id or isinstance(conversacion_id, bool) or not isinstance(conversacion_id, int):
            return super()._j_unidades_reales(plantilla, variante)
        conv = self.env['dcasa.conversacion'].sudo().browse(conversacion_id).exists()
        if not conv or not conv._za_chat_qr():
            return super()._j_unidades_reales(plantilla, variante)
        return unidades_libres(plantilla, variante)
