"""Reglas PURAS de la comisión de la Zona de Ataque (sin base de datos).

Todo en CENTAVOS enteros, redondeando siempre igual (mitad hacia arriba). Las cifras NO están aquí ni en ningún
archivo de fábrica: las pone Gerencia en Ajustes (``dcasa.za.comision.reglas``, versión y vigencia hacia adelante) y
vienen VACÍAS.

DECISIÓN DEL DUEÑO (2026-12-12; reemplaza el reparto de la dueña del 2026-12-06): la comisión de la Zona es ADITIVA y
la paga la empresa; NO se le quita a ninguna vendedora (su comisión, su bono por meta y sus puntos no cambian). Dos
porcentajes DIRECTOS de la venta neta (sin ITBMS, con las devoluciones ya restadas y, hasta la fecha que fija
Gerencia, con el flete: el dueño decidió el 2026-12-12 que desde esa fecha el envío NO cuenta, ver
``dcasa_invoice.models.envio_comision``; este módulo recibe la base ya armada):

* ``comision_pct``: la venta que la Zona CERRÓ por el chat y cuyo pago se validó en la Zona (canal ``chat``);
* ``tienda_pct``: la venta en TIENDA de un cliente al que la Zona le escribió ANTES de pagar (canal ``tienda``; la
  vendedora que la atendió gana lo suyo como siempre: «ambos trabajaron ese cliente»);
* ``bono_pct``: el bono por meta de la Zona (sin techo ni umbral: no tiene salario), en ambos canales;
* ventas del sitio web: NUNCA pagan a la Zona (la comisión web de siempre no se toca); la Zona queda solo como un dato.

``reparto_pct`` y ``dividir_entrega`` (el reparto con la vendedora) ya NO se usan: quedan en la base sin leerse."""
from decimal import ROUND_HALF_UP, Decimal

# Un % se guarda con dos decimales como mucho: 2.5 % = 250 centésimas de punto (puntos base).
PUNTOS_BASE = Decimal(10000)
LLAVES_DE_REGLAS = ('comision_pct', 'tienda_pct', 'bono_pct')
CIFRAS = ('comision_pct', 'tienda_pct', 'bono_pct')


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
    return bool(reglas) and any(a_puntos_base(reglas.get(k)) for k in CIFRAS)


def calcular(neto_centavos, canal, reglas):
    """Lo que le toca a la Zona de una venta pagada (``neto_centavos``: sin ITBMS y con las devoluciones ya restadas).

    Devuelve ``{resultado, comision_total, zona, bono}`` (centavos):

    * ``web``: la Zona queda como dato; todo en cero (aunque haya cifras, aunque el cliente haya llegado por el enlace).
    * ``sin-reglas``: Gerencia no puso ninguna cifra todavía; todo en cero y nada falla.
    * ``calculada``: ``zona`` es la comisión de la Zona (``comision_pct`` si la cerró por el chat, ``tienda_pct`` si el
      cliente compró en tienda) y ``bono`` el bono por meta. Si el % de ese canal está vacío, ``zona`` es 0 (no se
      inventa). ``comision_total`` es lo mismo que ``zona`` (queda por compatibilidad con lo ya guardado).
    """
    cero = {'resultado': 'calculada', 'comision_total': 0, 'zona': 0, 'bono': 0}
    if canal == 'web':
        return {**cero, 'resultado': 'web'}
    if not hay_cifras(reglas):
        return {**cero, 'resultado': 'sin-reglas'}
    zona = parte(neto_centavos, reglas.get('comision_pct' if canal == 'chat' else 'tienda_pct'))
    return {**cero, 'comision_total': zona, 'zona': zona, 'bono': parte(neto_centavos, reglas.get('bono_pct'))}
