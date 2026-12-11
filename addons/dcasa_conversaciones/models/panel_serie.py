"""La serie del Resumen de Juan: lo mismo que el Resumen, pero día por día (o mes por mes cuando el periodo es largo),
para el gráfico de barras y la tabla de «Resumen» (pedido de la dueña, 2026-12-11).

No se inventa ni se cambia ninguna cuenta: cada casillero usa la definición que ya tiene el Resumen.

* **Mensajes**: recibidos (los que escribió el cliente) y enviados (el asistente y las personas), de verdad (no las
  notas ni los avisos del sistema). Los de la Zona de Ataque que se esconden al equipo de ventas tampoco cuentan aquí.
* **Clientes únicos**: los que escribieron ese día. Quien escribe dos días sale en los dos, así que el total del
  periodo NO es la suma de los días: es el del Resumen (cada cliente una sola vez).
* **Resueltas sin una persona**: las conversaciones donde ese día escribió el cliente, contestó el asistente y ninguna
  persona escribió (y que no están en manos de una persona ahora). Igual que el Resumen, el total del periodo se cuenta
  una vez por conversación: no es la suma de los días.
* **Facturado por el asistente**: las facturas PAGADAS atribuidas al asistente (``_ventas_atribuidas``: él habló con el
  cliente en los 30 días antes de la factura, o la cotización la armó él), sin ITBMS, el día de la factura.
* **Total facturado**: todas las facturas pagadas del mismo conjunto (hable o no el asistente), sin ITBMS, el día de la
  factura. Quien ve solo lo suyo ve solo lo suyo, como en el Resumen.
* **Facturado por la Zona** (solo Gerencia y administradores, como su pantalla de Resultados): lo cobrado de lo que la
  Zona de Ataque atribuye, sin ITBMS y con las devoluciones restadas, el día en que se terminó de pagar
  (``dcasa_zona_ataque``, ``_facturado_de_la_zona``). Una misma venta puede ser del asistente y de la Zona: no se suman.

Una sola consulta agregada por cifra (nunca registro por registro): un año entero responde igual de rápido. Los días
son de Panamá (la zona de los ajustes de Juan), no de UTC. Los días sin nada salen en cero.
"""
from datetime import timedelta

from odoo import api, models

from . import horario as H
from . import panel_calculos as C

DIAS_CORTOS = ('dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb')
# Lo que se puede graficar, en este orden. ``tipo``: cantidad o dinero (sin ITBMS).
METRICAS = (
    ('mensajes', 'Mensajes', 'cantidad',
     'Los que escribieron los clientes más los que contestaron el asistente y las personas.'),
    ('clientes_unicos', 'Clientes únicos', 'cantidad',
     'Clientes que escribieron ese día. Si uno escribe dos días sale en los dos; el total los cuenta una vez.'),
    ('resueltas_sin_humano', 'Resueltas sin una persona', 'cantidad',
     'Conversaciones donde escribió el cliente, contestó el asistente y ninguna persona escribió.'),
    ('facturado_asistente', 'Facturado por el asistente', 'dinero',
     'Facturas pagadas de clientes que hablaron con el asistente (o de una cotización que armó él), sin ITBMS, el día '
     'de la factura.'),
    ('facturado_zona', 'Facturado por la Zona', 'dinero',
     'Lo cobrado de lo que la Zona de Ataque atribuye, sin ITBMS y con las devoluciones restadas, el día en que se '
     'terminó de pagar. Una venta puede ser a la vez del asistente y de la Zona.'),
    ('facturado_total', 'Total facturado', 'dinero',
     'Todas las facturas pagadas, sin ITBMS, el día de la factura (hable o no el asistente con el cliente).'),
)
# Las cifras que SÍ son la suma de sus días (las otras se cuentan una sola vez en todo el periodo).
SUMAN_POR_DIA = ('mensajes_recibidos', 'mensajes_enviados', 'mensajes', 'facturado_asistente', 'facturado_zona',
                 'facturado_total')


def _etiquetas(casilla, por_mes, con_anio):
    """El texto corto, el largo y el de la tabla de un casillero: «vie 9», «viernes 9 de octubre de 2026» y «vie 9 oct»
    (con el año si el periodo cruza de año). Por mes: «oct 2026», «octubre de 2026» y el mismo largo."""
    dia = casilla['clave']
    if por_mes:
        corta = f'{H.MESES[dia.month - 1][:3]} {dia.year}'
        larga = f'{H.MESES[dia.month - 1]} de {dia.year}'
        if casilla['desde'] != dia or casilla['hasta'] != dia.replace(day=C.dias_del_mes(dia)):
            larga += f' (del {casilla["desde"].day} al {casilla["hasta"].day})'
        return corta, larga, larga
    nombre, corto = H.NOMBRES_DIA[H.dia_js(dia)], DIAS_CORTOS[H.dia_js(dia)]
    mes = H.MESES[dia.month - 1]
    return (f'{corto} {dia.day}', f'{nombre} {dia.day} de {mes} de {dia.year}',
            f'{corto} {dia.day} {mes[:3]}' + (f' {dia.year}' if con_anio else ''))


class DcasaJuanPanelSerie(models.AbstractModel):
    _inherit = 'dcasa.juan.panel'

    @api.model
    def serie_por_dia(self, periodo='30_dias', desde=None, hasta=None, mes=None):
        """El Resumen día por día (o mes por mes si el periodo pasa de ``C.DIAS_EN_BARRAS`` días). Mismos permisos que
        ``resumen`` (el equipo de ventas); la Zona solo para Gerencia. Devuelve::

            {periodo, periodo_nombre, desde_dia, hasta_dia, dias, agrupado: 'dia'|'mes', moneda,
             metricas[{clave, nombre, tipo, ayuda}],
             filas[{fecha, etiqueta, nombre, etiqueta_tabla, parcial, mensajes_recibidos, mensajes_enviados, mensajes,
                    clientes_unicos, resueltas_sin_humano, facturado_asistente, facturado_zona, facturado_total}],
             totales{… lo mismo, del periodo entero …}, suman_por_dia[…], zona_visible}

        ``facturado_zona`` es ``None`` (y no hay métrica de la Zona) para quien no es de Gerencia."""
        self.env['dcasa.conversacion']._exigir_vendedora()
        rango = self._rango_pedido(periodo, desde, hasta, mes)
        d0, d1, inicio, fin = rango['desde'], rango['hasta'], rango['inicio'], rango['fin']
        por_mes = rango['dias'] > C.DIAS_EN_BARRAS
        parametros = {'i': inicio, 'f': fin, 'zona': self._horario().zona}
        casilla_sql = self._casilla_sql('ts', por_mes)
        extra = self._mensajes_que_no_cuentan()
        extra_m = self._mensajes_que_no_cuentan('m')
        cr = self.env.cr

        # Una consulta agregada por cifra, agrupada por día (o mes) de Panamá.
        cr.execute(f"""
            SELECT {casilla_sql}, direccion, autor, COUNT(*)
              FROM dcasa_mensaje
             WHERE tipo = 'mensaje' AND ts >= %(i)s AND ts < %(f)s{extra}
          GROUP BY 1, 2, 3""", parametros)
        recibidos, enviados = {}, {}
        for casilla, direccion, autor, n in cr.fetchall():
            if (direccion, autor) == ('entrante', 'cliente'):
                recibidos[casilla] = recibidos.get(casilla, 0) + n
            elif (direccion, autor) in (('saliente', 'bot'), ('saliente', 'vendedora')):
                enviados[casilla] = enviados.get(casilla, 0) + n

        cr.execute(f"""
            SELECT {casilla_sql},
                   COUNT(DISTINCT COALESCE(partner_id::text, 'c' || conversacion_id::text))
              FROM dcasa_mensaje
             WHERE tipo = 'mensaje' AND autor = 'cliente' AND ts >= %(i)s AND ts < %(f)s{extra}
          GROUP BY 1""", parametros)
        clientes = dict(cr.fetchall())

        # Como ``_resueltas_sin_humano``, pero con el día de cada mensaje: por conversación y día, ¿escribió el cliente,
        # contestó el asistente y no escribió ninguna persona? (Los mensajes escondidos de la Zona no cuentan como del
        # cliente ni del asistente, pero sí como «una persona»: igual que en el Resumen.)
        cr.execute(f"""
            WITH d AS (
                SELECT m.conversacion_id, {self._casilla_sql('m.ts', por_mes)} AS casilla,
                       BOOL_OR(m.autor = 'cliente'{extra_m}) AS cliente,
                       BOOL_OR(m.autor = 'bot'{extra_m}) AS asistente,
                       BOOL_OR(m.autor = 'vendedora') AS persona
                  FROM dcasa_mensaje m
                 WHERE m.tipo = 'mensaje' AND m.ts >= %(i)s AND m.ts < %(f)s
              GROUP BY 1, 2)
            SELECT d.casilla, COUNT(*)
              FROM d JOIN dcasa_conversacion c ON c.id = d.conversacion_id
             WHERE c.estado <> 'humano' AND d.cliente AND d.asistente AND NOT d.persona
          GROUP BY 1""", parametros)
        resueltas = dict(cr.fetchall())

        # Lo facturado: la misma consulta del Resumen (``_ventas_atribuidas``), agrupada por el día de la factura.
        asistente, total = {}, {}
        for casilla, juan, _persona, _de_juan, _facturas, monto in self._facturas_pagadas(
                d0, d1 + timedelta(days=1), 'mes' if por_mes else 'dia'):
            total[casilla] = total.get(casilla, 0.0) + float(monto)
            if juan:
                asistente[casilla] = asistente.get(casilla, 0.0) + float(monto)
        zona = self._facturado_de_la_zona(d0, d1, por_mes)

        filas = []
        for casillero in C.casilleros(d0, d1, por_mes):
            clave = casillero['clave']
            corta, larga, de_tabla = _etiquetas(casillero, por_mes, d0.year != d1.year)
            r, e = recibidos.get(clave, 0), enviados.get(clave, 0)
            filas.append({
                'fecha': clave.isoformat(), 'etiqueta': corta, 'nombre': larga, 'etiqueta_tabla': de_tabla,
                'parcial': por_mes and (casillero['desde'] != clave
                                        or casillero['hasta'] != clave.replace(day=C.dias_del_mes(clave))),
                'mensajes_recibidos': r, 'mensajes_enviados': e, 'mensajes': r + e,
                'clientes_unicos': clientes.get(clave, 0), 'resueltas_sin_humano': resueltas.get(clave, 0),
                'facturado_asistente': round(asistente.get(clave, 0.0), 2),
                'facturado_zona': None if zona is None else round(zona.get(clave, 0.0), 2),
                'facturado_total': round(total.get(clave, 0.0), 2),
            })

        # Los totales: lo aditivo es la suma de las filas; los clientes y las resueltas se cuentan una vez en todo el
        # periodo, con las mismas consultas del Resumen.
        clientes_unicos, _conversaciones = self._clientes_y_conversaciones(inicio, fin)
        totales = {clave: sum(f[clave] for f in filas)
                   for clave in ('mensajes_recibidos', 'mensajes_enviados', 'mensajes')}
        totales.update(
            clientes_unicos=clientes_unicos, resueltas_sin_humano=self._resueltas_sin_humano(inicio, fin),
            facturado_asistente=round(sum(asistente.values()), 2), facturado_total=round(sum(total.values()), 2),
            facturado_zona=None if zona is None else round(sum(zona.values()), 2))
        con_zona = zona is not None
        return {
            'periodo': periodo, 'periodo_nombre': rango['nombre'], 'desde_dia': d0.isoformat(),
            'hasta_dia': d1.isoformat(), 'dias': rango['dias'], 'agrupado': 'mes' if por_mes else 'dia',
            'moneda': self.env.company.currency_id.symbol,
            'metricas': [{'clave': clave, 'nombre': nombre, 'tipo': tipo, 'ayuda': ayuda}
                         for clave, nombre, tipo, ayuda in METRICAS if clave != 'facturado_zona' or con_zona],
            'filas': filas, 'totales': totales, 'suman_por_dia': list(SUMAN_POR_DIA), 'zona_visible': con_zona,
            'zona': self._horario().zona, 'ventana_dias': C.VENTANA_DE_ATRIBUCION_DIAS,
            'dias_en_barras': C.DIAS_EN_BARRAS,
        }

    @api.model
    def _casilla_sql(self, columna, por_mes):
        """El SQL del día (o del primer día del mes) de Panamá de una columna de fecha y hora en UTC. Texto fijo: la
        zona va como parámetro ``%(zona)s``."""
        local = f"(({columna} AT TIME ZONE 'UTC') AT TIME ZONE %(zona)s)"
        return f"date_trunc('month', {local})::date" if por_mes else f'{local}::date'

    @api.model
    def _facturado_de_la_zona(self, desde, hasta, por_mes):
        """``{día o primer día del mes: monto}`` de lo que la Zona de Ataque atribuye en esos días, o ``None`` si la
        Zona no está instalada o quien pregunta no es de Gerencia (los resultados de la Zona no se abren a más gente).
        La Zona de Ataque lo define (``dcasa_zona_ataque``)."""
        return None
