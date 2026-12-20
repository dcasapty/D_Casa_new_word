"""La etiqueta de venta (2026-12-20): las conversaciones con un desenlace reciben la suya (Compró, Perdió interés o
Seguimiento). Idempotente; nunca hace fallar la actualización. Ver ``models/etapa_venta.py``."""
import logging

from odoo import SUPERUSER_ID, api
from odoo.addons.dcasa_conversaciones.models.etapa_venta import migrar_desenlaces

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            _logger.info('Etiqueta de venta: %s conversaciones la recibieron de su desenlace.', migrar_desenlaces(env))
    except Exception:   # noqa: BLE001 — una etiqueta nunca tumba la actualización
        _logger.exception('Etiqueta de venta: no pude pasar los desenlaces viejos.')
