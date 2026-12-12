"""Cifra de fábrica nueva (decisión del dueño, 2026-12-12): Brian deja hacer 60 acciones por minuto a cada persona o
agente de IA (antes 30; el máximo sigue en 120).

La base que ya existe la recibe SOLO si el parámetro del sistema ``dcasa_brian.acciones_por_minuto`` todavía vale los
30 de antes: si alguien ya puso otro número a mano, se respeta (y sin parámetro vale la de fábrica, que ya es la nueva).
Idempotente y nunca hace fallar la actualización. Una base nueva no pasa por aquí: su dato ya nace con 60."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

PARAMETRO = 'dcasa_brian.acciones_por_minuto'
ANTES = '30'
AHORA = '60'


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            parametros = env['ir.config_parameter'].sudo()
            actual = parametros.get_param(PARAMETRO)
            if actual and str(actual).strip() == ANTES:
                parametros.set_param(PARAMETRO, AHORA)
                _logger.info('Brian: acciones por minuto de %s a %s.', ANTES, AHORA)
    except Exception:   # noqa: BLE001 — una actualización nunca se cae por una cifra de fábrica
        _logger.exception('Brian: no se pudo poner la cifra de fábrica nueva de acciones por minuto.')
