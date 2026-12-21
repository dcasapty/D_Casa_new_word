"""«Entradas por mes» (2026-12-20): los casos que ya existían reciben su marca nuevo / del acumulado con la MISMA regla
que se aplica al abrir un caso (``models/resultados_entradas.py``, ``_za_marcar_ingreso``): los de «Asignar en bloque
(acumulados)», los clientes que llevaban más de 7 días quietos al entrar (la carga del arranque del 2026-12-07) y el
resto nuevos. Solo los que no la tienen; idempotente; nunca hace fallar la actualización."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            marcados = env['dcasa.za.caso'].browse()._za_marcar_ingreso()
            _logger.info('Zona de Ataque: %s casos recibieron su marca nuevo / del acumulado.', marcados)
    except Exception:   # noqa: BLE001 — una marca de reporte nunca tumba la actualización
        _logger.exception('Zona de Ataque: no pude marcar nuevo / del acumulado en los casos viejos.')
