"""Tema del panel por horario (2026-12-12): el dueño decidió «automático por defecto». La fila de ajustes nace apagada
(una base nueva y las pruebas no cambian de tema según la hora de la máquina); en la tienda que ya existe se enciende
aquí, una sola vez. Si Gerencia ya lo apagó o lo cambió después, esta migración no vuelve a correr. Es segura de
repetir."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    ajuste = env.ref('dcasa_interfaz.tema_ajuste_principal', raise_if_not_found=False)
    if ajuste and not ajuste.horario_activo:
        ajuste.horario_activo = True
        _logger.info('Tema del panel: el cambio por horario queda encendido (6 p. m. a 6 a. m., hora de Panamá).')
