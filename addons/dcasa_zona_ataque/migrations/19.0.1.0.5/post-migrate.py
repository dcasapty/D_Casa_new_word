"""El desenlace de los casos (decisión del dueño, 2026-12-19; caso real 2698): una sola vez, al actualizar, los casos
ABIERTOS cuyo cliente ya compró después de entrar a la Zona (venta confirmada con pago recibido) se cierran con
«✅ Compró» y sus cotizaciones viejas sin pagar que la compra reemplazó se cancelan con su nota (ver
``models/desenlace.py``). Lo mismo hace después, cada 30 minutos, el mantenimiento.

En tandas de 200 casos (una búsqueda de ventas por tanda, nada caso por caso) y cada caso en su savepoint: un caso raro
no frena a los demás ni la actualización. Deja las cuentas en el registro. No toca la atribución ni las comisiones."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

TANDA = 200


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Caso = env['dcasa.za.caso']
    totales = {'revisados': 0, 'cerrados': 0, 'cotizaciones_canceladas': 0, 'errores': 0}
    try:
        ids = Caso.search([('abierto', '=', True)], order='id').ids
        for inicio in range(0, len(ids), TANDA):
            cuentas = Caso._za_cerrar_por_compras(Caso.browse(ids[inicio:inicio + TANDA]))
            for clave in totales:
                totales[clave] += cuentas.get(clave, 0)
            env.invalidate_all()
    except Exception:   # noqa: BLE001 — la actualización del módulo nunca falla por esto: el mantenimiento lo repite
        _logger.exception('Zona de Ataque: no pude poner al día el desenlace de los casos al actualizar.')
    _logger.info('Zona de Ataque: desenlace al actualizar: %(revisados)s casos abiertos revisados, %(cerrados)s '
                 'cerrados «Compró», %(cotizaciones_canceladas)s cotizaciones reemplazadas canceladas, %(errores)s '
                 'con error.', totales)
