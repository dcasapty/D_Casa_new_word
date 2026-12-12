"""Decisión del dueño (2026-12-12): la lista del chofer va «Por zona; dentro de cada zona, el más antiguo primero».

Ese es ahora el valor de fábrica de «Orden de la lista del chofer» (Envíos › Ajustes de los choferes; antes: «Por
cercanía»). Una base que ya estaba instalada trae guardado el de antes, y como la ficha de ajustes es un dato que no se
vuelve a cargar al actualizar, aquí se le cambia **solo si todavía vale la fábrica de antes y nadie la había cambiado**
(sin rastro de cambio en la ficha): quien escogió otro orden, o escogió «Por cercanía» a propósito, se queda como está.
Las otras opciones siguen existiendo. Se puede volver a correr (no repite nada) y NUNCA hace fallar la actualización.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            cambiadas = env['dcasa.chofer.ajustes']._pasar_el_orden_a_la_fabrica_nueva()
        _logger.info("D'CASA choferes (2026-12-12): el orden de la lista pasó a «por zona, el más antiguo primero» "
                     'en %s ficha(s) de ajustes.', cambiadas)
    except Exception:   # noqa: BLE001 — una actualización nunca se cae por esto: el orden de antes sigue sirviendo
        _logger.exception("D'CASA choferes: no se pudo pasar el orden de la lista a la fábrica nueva; sigue igual.")
