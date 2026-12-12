"""Cifra de fábrica nueva (decisión del dueño, 2026-12-12): una compra web sin pago se cancela sola a las 72 horas
(antes el ajuste «Horas para cancelar una compra web sin pago» venía en 0 = apagado).

La base que ya existe la recibe SOLO si el ajuste todavía está como venía de fábrica (sin parámetro o en 0): si alguien
ya puso otro número de horas a mano, se respeta. Desde esta versión un «0» guardado desde Ajustes es «apagado» a
propósito (ver ``ResConfigSettings.set_values``) y no se vuelve a tocar. Idempotente y nunca hace fallar la
actualización. Una base nueva no pasa por aquí: sin parámetro valen las 72 horas. Solo vencen las compras que la tienda
confirmó sola, sin pago, sin factura, sin comprobante, sin intento de pago vigente y sin entrega (ver
docs/WEB_PAGO_PENDIENTE.md)."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

PARAMETRO = 'website_dcasa.web_sin_pago_horas'
AHORA = '72'


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    try:
        with cr.savepoint():
            parametros = env['ir.config_parameter'].sudo()
            actual = parametros.get_param(PARAMETRO)
            if actual in (False, None) or str(actual).strip() in ('', '0'):
                parametros.set_param(PARAMETRO, AHORA)
                _logger.info('Compras web sin pago: se cancelan a las %s horas (estaba sin tocar: %r).', AHORA, actual)
    except Exception:   # noqa: BLE001 — una actualización nunca se cae por una cifra de fábrica
        _logger.exception('Compras web sin pago: no se pudo poner la cifra de fábrica nueva de horas.')
