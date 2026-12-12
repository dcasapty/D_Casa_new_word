"""Tanda 5 (2026-12-11): el plazo de la entrega a domicilio en la compra web (models/plazo_entrega.py).

* Los sitios que ya existían reciben el texto de fábrica (la frase de la dueña) en ``dcasa_plazo_entrega``: el campo es
  nuevo y nadie pudo vaciarlo todavía, así que NULL aquí quiere decir «aún sin estrenar». Después de esto, un texto
  vacío es una decisión (no se muestra) y se respeta.
* El correo de confirmación del pedido (plantilla de Odoo) recibe el bloque con el plazo (``plazo_en_correo``).

Se puede volver a correr: no pisa un texto ya escrito ni agrega el bloque dos veces.
"""
import logging

from odoo import SUPERUSER_ID, api
from odoo.addons.website_dcasa.models.plazo_entrega import PLAZO_DE_FABRICA

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute('UPDATE website SET dcasa_plazo_entrega = %s WHERE dcasa_plazo_entrega IS NULL', [PLAZO_DE_FABRICA])
    sitios = cr.rowcount
    env = api.Environment(cr, SUPERUSER_ID, {})
    plantilla = env['website']._dcasa_plazo_en_correo()
    _logger.info("D'CASA plazo de entrega: %s sitio(s) con el texto de fábrica; correo de confirmación %s.",
                 sitios, 'actualizado' if plantilla else 'sin cambios')
