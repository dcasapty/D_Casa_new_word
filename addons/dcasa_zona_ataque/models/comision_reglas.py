"""Reglas PURAS de la comisión de la Zona de Ataque (sin base de datos).

Todo en CENTAVOS enteros, redondeando siempre igual (mitad hacia arriba). Las cifras NO están aquí ni en ningún archivo
de fábrica: las pone Gerencia en Ajustes (``dcasa.za.comision.reglas``, versión y vigencia hacia adelante) y vienen
VACÍAS. Lo que decidió la dueña (docs/ZONA_DE_ATAQUE.md, «El pago a la Zona»):

* venta cerrada DIRECTO por la Zona = la misma comisión que una vendedora (``comision_pct``);
* cliente que pasó por la Zona y compra en tienda, o venta cerrada por la Zona y entregada por una vendedora = SE DIVIDE
  esa comisión entre la vendedora y la Zona con un % que fija Gerencia (``reparto_pct``, el que va a la Zona);
* bono por meta de la Zona (``bono_pct``): sin techo y sin umbral (no tiene salario);
* ventas del sitio web: la comisión web NO se toca ni se divide; la Zona queda solo como un dato, sin comisión ni bono.

La parte de la vendedora en una venta dividida es un CÁLCULO REGISTRADO: no mueve ningún libro de la vendedora (ver
``comision_calculo.py``).
"""
from decimal import ROUND_HALF_UP, Decimal

# Un % se guarda con dos decimales como mucho: 2.5 % = 250 centésimas de punto (puntos base).
PUNTOS_BASE = Decimal(10000)
LLAVES_DE_REGLAS = ('comision_pct', 'reparto_pct', 'bono_pct', 'dividir_entrega')


def a_puntos_base(pct):
    """2.5 → 250 (nunca negativo). Un % vacío (``None``, ``False``, 0) es 0: no se calcula nada con él."""
    try:
        valor = Decimal(str(pct or 0))
    except Exception:   # noqa: BLE001 — un valor raro no es una cifra
        return 0
    return max(0, int((valor * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)))


def parte(centavos, pct):
    """``pct`` % de ``centavos``, redondeado a centavo. 0 si el % está vacío o no hay monto."""
    bp = a_puntos_base(pct)
    if bp <= 0 or centavos <= 0:
        return 0
    return int((Decimal(centavos) * bp / PUNTOS_BASE).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def hay_cifras(reglas):
    """¿Gerencia puso algo? Con todo vacío no se calcula nada (y nada falla)."""
    return bool(reglas) and any(a_puntos_base(reglas.get(k)) for k in ('comision_pct', 'reparto_pct', 'bono_pct'))


def se_divide(canal, hay_vendedora, reglas):
    """¿Esta venta se divide con una vendedora? En tienda, si una vendedora atendió; en el chat, si una vendedora la
    entregó (y Gerencia no apagó «dividir la entrega»). La web nunca."""
    if canal == 'web' or not hay_vendedora:
        return False
    if canal == 'chat':
        return bool(reglas.get('dividir_entrega', True))
    return True


def calcular(neto_centavos, canal, hay_vendedora, reglas):
    """Lo que le toca a la Zona de una venta pagada (``neto_centavos``: sin ITBMS y con las devoluciones ya restadas).

    Devuelve ``{resultado, dividida, comision_total, zona, vendedora, bono}`` (centavos):

    * ``web``: la Zona queda como dato; todo en cero.
    * ``sin-reglas``: Gerencia no puso ninguna cifra todavía; todo en cero y nada falla.
    * ``sin-reparto``: la venta se divide pero falta el % de reparto: no se calcula la parte de la Zona (el bono, si hay,
      sí).
    * ``calculada``: ``comision_total`` es lo que ganaría una vendedora por esa venta; ``zona`` es lo que se anota a la
      Zona (todo si es directa; su % si se divide); ``vendedora`` es lo que se queda la vendedora (cálculo registrado).
    """
    cero = {'resultado': 'calculada', 'dividida': False, 'comision_total': 0, 'zona': 0, 'vendedora': 0, 'bono': 0}
    if canal == 'web':
        return {**cero, 'resultado': 'web'}
    if not hay_cifras(reglas):
        return {**cero, 'resultado': 'sin-reglas'}
    total = parte(neto_centavos, reglas.get('comision_pct'))
    bono = parte(neto_centavos, reglas.get('bono_pct'))
    dividida = se_divide(canal, hay_vendedora, reglas)
    resultado = {**cero, 'bono': bono, 'comision_total': total, 'dividida': dividida}
    if not dividida:
        resultado['zona'] = total
        return resultado
    reparto = a_puntos_base(reglas.get('reparto_pct'))
    if total <= 0:   # no hay comisión que dividir (solo bono, o una venta muy chica)
        return resultado
    if not reparto:
        # Sin el % de reparto no se sabe cuánto le toca a cada una: no se inventa. (La comisión de la vendedora sigue
        # siendo suya como siempre; Gerencia ve la venta marcada para ponerlo.)
        return {**resultado, 'resultado': 'sin-reparto', 'zona': 0, 'vendedora': 0}
    zona = parte(total, reglas.get('reparto_pct'))
    return {**resultado, 'zona': zona, 'vendedora': total - zona}
