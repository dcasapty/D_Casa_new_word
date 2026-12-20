"""La etiqueta de venta de los casos (2026-12-20, «Super CRM de ventas»): los que ya existían reciben la suya
(``models/etapa_venta.py``, ``migrar_casos``). Idempotente; nunca hace fallar la actualización."""
import logging

from odoo import SUPERUSER_ID, api
from odoo.addons.dcasa_zona_ataque.models.etapa_venta import migrar_casos

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            _logger.info('Zona de Ataque: %s casos recibieron su etiqueta de venta.', migrar_casos(env))
    except Exception:   # noqa: BLE001 — una etiqueta nunca tumba la actualización
        _logger.exception('Zona de Ataque: no pude poner la etiqueta de venta a los casos viejos.')
