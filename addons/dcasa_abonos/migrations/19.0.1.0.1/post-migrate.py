"""Decisión de la dueña (2026-12-09): lo que está en oferta, en promoción o con descuento también se puede abonar.

La hoja «Condiciones de abono» deja de decir «No podrá abonarse mercancía en ofertas, promociones o con descuentos.».
El texto inicial ya no la trae (models/condiciones.py); aquí se quita del texto guardado en cada empresa (Ajustes ›
Empresas › «Documentos D'CASA»), solo esa frase: las demás condiciones, su orden y lo que alguien haya cambiado se
quedan igual. Si ya no estaba, no se toca nada. Se puede volver a correr.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    cambiadas = env['res.company']._dcasa_abonos_quitar_condiciones_retiradas()
    _logger.info("D'CASA condiciones de abono (2026-12-09): se quitó la de ofertas en %s empresa(s).", cambiadas)
