"""Regla del 2026-12-12: una venta solo es de la Zona si la Zona le escribió al cliente ANTES del pago.

Al actualizar el módulo se revisan YA las ventas que se atribuyeron con la regla de antes (las que solo tenían al
cliente
en la zona roja): las que no cumplen dejan de contar, con asientos contrarios y motivo si ya tenían comisión (el
libro nunca
se borra). Es el mismo paso que corre el mantenimiento cada media hora; aquí se hace al instante para que Resultados
y los
avisos de Telegram no esperen. Idempotente, y NUNCA hace fallar la actualización: si algo sale mal, lo registra y el
mantenimiento lo reintenta."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            dejaron = env['dcasa.za.atribucion']._poner_al_dia_la_regla_del_mensaje()
            _logger.info('Zona de Ataque: %s venta(s) atribuida(s) dejaron de contar (la Zona no les '
                         'había escrito antes '
                         'del pago).', dejaron)
    except Exception:   # noqa: BLE001 — una actualización nunca se cae por esto: el cron lo reintenta
        _logger.exception('Zona de Ataque: no se pudo revisar la regla del mensaje al actualizar; lo hará el cron.')
