"""``ventas_de_la_zona_sin_contar`` (Brian, solo lectura, 2026-12-22): las ventas que la persona de la Zona cotizó o
vendió y que se pagaron ANTES de que contaran sin mensaje (``atribucion_propia.py``), con sus totales, para que la dueña
decida. No acredita nada ni toca el libro. Solo Gerencia y administración, y sus asistentes de IA con Gerencia."""
from odoo import models
from odoo.addons.dcasa_brian.models.agentes import GERENCIA_O_ADMIN
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.exceptions import AccessError, UserError

from .resultados import fecha_de

MAX_FILAS = 100


class BrianHerramientasZaVentasPropias(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre='ventas_de_la_zona_sin_contar',
        descripcion='Ventas ya pagadas que la persona de la Zona cotizó o vendió y que NO dieron comisión porque se '
                    'pagaron antes de la regla nueva: lista, total vendido y comisión que sería. Solo lectura.',
        parametros={
            'desde': {'type': 'string', 'description': 'Primer día de pago, AAAA-MM-DD. Sin él: desde que empezó la '
                                                      'Zona.'},
            'hasta': {'type': 'string', 'description': 'Último día de pago, AAAA-MM-DD. Sin él: hoy.'},
        },
        nivel='lectura', categoria='ventas', grupos=(GERENCIA_O_ADMIN,), agentes=True,
        ejemplos=['¿qué ventas de Hillary no contaron? → sin parámetros'],
    )
    def _h_ventas_de_la_zona_sin_contar(self, desde=None, hasta=None):
        Caso = self.env['dcasa.za.caso']
        Atribucion = self.env['dcasa.za.atribucion']
        try:
            Caso._za_quien(solo_gerencia=True)
            hasta = fecha_de(hasta, 'hasta') or Caso._res_hoy()
            inicio = Atribucion._dia_local(self.env['dcasa.za.ajustes'].obtener()._inicio_efectivo())
            desde = fecha_de(desde, 'desde') or inicio or hasta
            if desde > hasta:
                raise UserError(self.env._('«Desde» no puede ser después de «hasta».'))
        except (AccessError, UserError) as error:
            raise BrianError(str(error.args[0] if error.args else error)) from None
        filas = Atribucion._ventas_propias_sin_contar(desde, hasta)
        personas = {}
        for fila in filas:
            suma = personas.setdefault(fila['persona'], {'persona': fila['persona'], 'ventas': 0, 'vendido': 0.0,
                                                         'comision': 0.0})
            suma['ventas'] += 1
            suma['vendido'] = round(suma['vendido'] + fila['venta'], 2)
            suma['comision'] = round(suma['comision'] + fila['comision'], 2)
        rige = Atribucion._venta_propia_desde()
        return {
            'desde': str(desde), 'hasta': str(hasta), 'rige_desde': str(Atribucion._dia_local(rige)) if rige else None,
            'total': {'ventas': len(filas), 'vendido': round(sum(f['venta'] for f in filas), 2),
                      'comision': round(sum(f['comision'] for f in filas), 2)},
            'por_persona': list(personas.values()), 'ventas': filas[:MAX_FILAS], 'hay_mas': len(filas) > MAX_FILAS,
            'nota': 'Montos sin ITBMS y con las devoluciones restadas; la comisión, con las cifras de hoy. No se '
                    'acreditó nada: si decides pagarlas, se anota un ajuste con su motivo.'}
