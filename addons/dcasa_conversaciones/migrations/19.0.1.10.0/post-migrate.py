"""«En qué quedó» de las conversaciones (2026-12-19): una sola vez, al actualizar, las conversaciones de los clientes
que pagaron una venta en los últimos 120 días (y le escribieron por ahí en los 30 días antes de comprar) quedan
«✅ Compró» (ver ``models/desenlace.py``). Después lo hacen el cobro y el cron de cada hora. En lote (una búsqueda de
ventas y una de conversaciones); nunca hace fallar la actualización. Deja la cuenta en el registro."""
import logging
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields

_logger = logging.getLogger(__name__)

DIAS_HACIA_ATRAS = 120


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    marcadas = 0
    try:
        with cr.savepoint():
            marcadas = env['dcasa.conversacion']._desenlace_por_compras(
                desde=fields.Datetime.now() - timedelta(days=DIAS_HACIA_ATRAS))
    except Exception:   # noqa: BLE001 — la actualización nunca falla por esto: el cron lo repite cada hora
        _logger.exception('Conversaciones: no pude marcar «Compró» al actualizar.')
    _logger.info('Conversaciones: %s conversaciones marcadas «Compró» al actualizar.', marcadas)
