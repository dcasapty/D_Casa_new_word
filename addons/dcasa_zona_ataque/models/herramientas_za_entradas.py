"""``zona_entradas_por_mes`` (Brian, solo lectura): la misma tabla «Entradas por mes» de Resultados (pedido del dueño,
2026-12-20: «¿cuántos clientes NUEVOS entran a la Zona de Ataque cada mes?»). La regla está en
``resultados_entradas.py``.

* Solo Gerencia y administración, y sus asistentes de IA (un usuario agente con Gerencia: ``agentes=True``). El agente
  de la Zona no la ve (su lista es la de la Zona y no tiene Gerencia) y Juan tampoco.
* No escribe nada ni devuelve nombres ni celulares: solo cuentas y montos por mes.
"""
from odoo import models
from odoo.addons.dcasa_brian.models.agentes import GERENCIA_O_ADMIN
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.exceptions import AccessError, UserError

NOMBRE = 'zona_entradas_por_mes'


class BrianHerramientasZaEntradas(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre=NOMBRE,
        descripcion='Por mes (hora de Panamá): cuántos clientes entraron a la Zona por primera vez (nuevos), cuántos '
                    'del acumulado viejo y cuántos volvieron; de cada grupo, cuántos contactó la Zona y cuánto se les '
                    'vendió. Solo lectura.',
        parametros={
            'desde_mes': {'type': 'string', 'description': 'Primer mes, AAAA-MM (2026-12). Sin él: desde que empezó '
                                                          'la Zona.'},
            'hasta_mes': {'type': 'string', 'description': 'Último mes, AAAA-MM. Sin él: el mes de hoy.'},
        },
        nivel='lectura', categoria='ventas', grupos=(GERENCIA_O_ADMIN,), agentes=True,
        ejemplos=['¿cuántos clientes nuevos entraron a la Zona este mes? → desde_mes=2026-12',
                  'nuevos contra acumulado desde el inicio → sin parámetros'],
    )
    def _h_zona_entradas_por_mes(self, desde_mes=None, hasta_mes=None):
        Caso = self.env['dcasa.za.caso']
        try:
            Caso._za_quien(solo_gerencia=True)
            return Caso._za_entradas_por_mes(desde_mes, hasta_mes)
        except (AccessError, UserError) as error:
            raise BrianError(str(error.args[0] if error.args else error)) from None
