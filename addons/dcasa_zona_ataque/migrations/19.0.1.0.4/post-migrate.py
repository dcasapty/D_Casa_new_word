"""Cifra de fábrica nueva (decisión del dueño, 2026-12-12): las cotizaciones que arma el agente de la Zona de Ataque
duran 15 días (antes el ajuste venía vacío, 0 = los días de la empresa).

La base que ya existe recibe la cifra SOLO si el ajuste todavía está como venía de fábrica (0): si alguien ya puso otro
número a mano, se respeta. Idempotente (corrida otra vez no cambia nada) y nunca hace fallar la actualización. Una base
nueva no pasa por aquí: el campo ya nace con 15. Las cotizaciones que ya existen conservan su fecha."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

ANTES = 0
AHORA = 15


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            sin_tocar = env['dcasa.za.ajustes'].search([('dias_vigencia_cotizacion', '=', ANTES)])
            for ajustes in sin_tocar:
                ajustes.write({'dias_vigencia_cotizacion': AHORA})
                ajustes.message_post(
                    body=f'Cifra de fábrica nueva (decisión del dueño, 12 dic 2026): las cotizaciones de la Zona '
                         f'duran {AHORA} días. Estaba sin tocar ({ANTES}); si quieres otra cifra, cámbiala aquí.',
                    subtype_xmlid='mail.mt_note')
            _logger.info('Zona de Ataque: vigencia de las cotizaciones a %s días en %s ajuste(s) sin tocar.', AHORA,
                         len(sin_tocar))
    except Exception:   # noqa: BLE001 — una actualización nunca se cae por una cifra de fábrica
        _logger.exception('Zona de Ataque: no se pudo poner la vigencia de fábrica nueva; se puede poner a mano.')
