"""Reglas PURAS de la atribución de ventas a la Zona de Ataque (sin base de datos, sin reloj).

Lo que decidió la dueña (docs/ZONA_DE_ATAQUE.md, «Cómo se mide»): una venta es de la Zona si se PAGÓ (completa: los
abonos cuentan al completar el pago) hasta 30 DÍAS después del último mensaje de la Zona.

REGLA DEL DUEÑO (2026-12-12): **la Zona tiene que haberle escrito al cliente ANTES del pago.** Sin un mensaje de la
Zona antes del pago no hay venta de la Zona: el pase a la zona roja y el cierre ya NO son ancla de nada (antes
bastaba con que el cliente cayera en la zona roja para que sus compras se le atribuyeran a la Zona aunque nadie le
hubiera escrito: «es inflar ventas que no se hicieron»). Las devoluciones y cancelaciones se restan siempre. Los días
son de Panamá.

Aquí solo viven las cuentas de fechas, el canal de compra y la forma de llegar; quien las usa (``atribucion.py``)
busca los datos en Odoo y las trae como fechas."""
from datetime import timedelta

# La regla de la dueña (2026-12-06): «hasta 30 días después del último mensaje de la Zona».
DIAS_DE_VENTANA = 30

CANALES_DE_COMPRA = [('chat', 'Por el chat'), ('tienda', 'En la tienda'), ('web', 'Por el sitio web')]
NOMBRE_DEL_CANAL = dict(CANALES_DE_COMPRA)

# Cómo supimos que la venta es de este caso.
VIAS = [
    ('cierre', 'La cerró la Zona'),
    ('codigo', 'Enlace con código de la Zona'),
    ('cliente', 'La misma ficha del cliente'),
    ('celular', 'El mismo celular'),
]
PRIORIDAD_DE_LA_VIA = {'cierre': 0, 'codigo': 1, 'cliente': 2, 'celular': 3}

# Por qué cuenta la venta (2026-12-22, ``atribucion_propia.py``).
MOTIVOS = [
    ('mensaje', 'Le escribió antes del pago'),
    ('cotizacion', 'Armó la cotización'),
    ('vendedora', 'Es la vendedora de la venta'),
]
NOMBRE_DEL_MOTIVO = dict(MOTIVOS)

# Por qué la comisión de una venta salió así. Lo que no es «calculada» queda escrito y no se vuelve a calcular: las
# cifras solo rigen hacia adelante.
ESTADOS_DE_COMISION = [
    ('pendiente', 'Por calcular'),
    ('calculada', 'Calculada'),
    ('web', 'Venta del sitio web: la Zona queda como dato, sin comisión'),
    ('sin-reglas', 'Todavía no hay cifras de comisión de la Zona'),
    ('sin-reparto', 'Falta el % de reparto con la vendedora'),
    ('sin-persona', 'No hay persona de la Zona a quien acreditarla'),
    ('descartado', 'El caso estaba descartado: la venta cuenta como dato, sin comisión'),
    ('anulada', 'Anulada'),
    ('sin-mensaje', 'La Zona no le escribió antes del pago: no cuenta ni tiene comisión'),
]

# Qué es de una atribución: ``activa`` cuenta en todo; ``anulada`` se deshizo (devolución, pago revertido);
# ``sin_mensaje``
# es una compra del cliente que la Zona NO provocó (no le había escrito antes del pago): no cuenta en nada, solo
# informa.
ESTADOS = [('activa', 'Activa'), ('anulada', 'Anulada'), ('sin_mensaje', 'Sin mensaje de la Zona (no cuenta)')]

FORMAS = [('recorrido', 'Hizo todo el recorrido'), ('por_su_cuenta', 'La Zona lo consiguió por su cuenta')]


def forma_de_llegar(origen):
    """``por_su_cuenta`` si el cliente lo consiguió la propia Zona (le escribió directo, sin pasar por Juan ni por las
    vendedoras); si no, ``recorrido`` (Juan → vendedora → ventana perdida → zona roja)."""
    return 'por_su_cuenta' if origen == 'propio' else 'recorrido'


# ¿Solo renuevan los 30 días los mensajes que dependieron de una respuesta del cliente? (revisión de dinero,
# 2026-12-07). La regla que decidió la dueña es la de siempre: renueva el último mensaje de la Zona, lo haya contestado
# o no el cliente (``False``). La otra regla (``True``) cierra un abuso posible —escribirle a todos cada 29 días para
# quedarse con sus ventas—, pero cambia lo que ella decidió: se enciende SOLO con su «sí».
SOLO_RENUEVA_LO_QUE_TUVO_RESPUESTA = False


def evento_que_renueva(eventos, solo_con_respuesta=None):
    """El EVENTO completo del último mensaje de la Zona que RENUEVA los 30 días (la misma regla de
    ``ultimo_que_renueva``, que devuelve solo el momento). ``eventos``: ``[(momento, quien, ...)]`` en orden
    (``quien``: ``'cliente'`` o ``'zona'``; lo que venga después, por ejemplo quién lo escribió, se devuelve tal
    cual). ``None`` si ninguno cuenta."""
    if solo_con_respuesta is None:
        solo_con_respuesta = SOLO_RENUEVA_LO_QUE_TUVO_RESPUESTA
    ultimo = None
    for i, evento in enumerate(eventos):
        if evento[1] != 'zona':
            continue
        if not solo_con_respuesta:
            ultimo = evento
            continue
        antes = eventos[i - 1][1] if i > 0 else None
        despues = eventos[i + 1][1] if i + 1 < len(eventos) else None
        if antes == 'cliente' or despues == 'cliente':
            ultimo = evento
    return ultimo


def ultimo_que_renueva(eventos, solo_con_respuesta=None):
    """El momento del último mensaje de la Zona que RENUEVA los 30 días. ``eventos``: ``[(momento, quien)]`` en orden
    (``quien``: ``'cliente'`` o ``'zona'``). Un mensaje de la Zona cuenta si DEPENDIÓ de una respuesta del cliente:
    él escribió justo antes (la Zona le contestó) o él contestó justo después (el mensaje obtuvo respuesta). Los
    mensajes seguidos que nadie contestó (los envíos masivos, los recordatorios sin respuesta) no renuevan nada: si
    no, bastaría escribirle a todos cada 29 días para quedarse con sus ventas para siempre. ``None`` si ninguno
    cuenta."""
    evento = evento_que_renueva(eventos, solo_con_respuesta)
    return evento[0] if evento else None


def ancla(dia_del_pase, dia_ultimo_mensaje=None, dia_del_cierre=None):
    """El día desde el que se cuentan los 30 de la REGLA VIEJA (hasta el 2026-12-11): el más reciente entre el pase a la
    zona roja, el último mensaje de la Zona y el cierre de la venta. Ya NO decide ninguna venta; solo sirve para
    saber qué habría atribuido esa regla (``ventana_sin_mensaje``: el número informativo «compraron sin que la Zona
    les escribiera»)."""
    return max(d for d in (dia_del_pase, dia_ultimo_mensaje, dia_del_cierre) if d)


def ventana(dia_de_pago, dia_del_pase, dia_ultimo_mensaje=None, dias=DIAS_DE_VENTANA):
    """``(vale, ancla, hasta)``: ¿la venta pagada ``dia_de_pago`` es de este caso? **Solo si la Zona le escribió
    antes del pago** (``dia_ultimo_mensaje``: el día del último mensaje que renueva; ``None`` = nunca le escribió =
    no vale). Vale desde el día del pase y hasta ``dias`` días después de ESE mensaje, ese último día INCLUIDO (30
    días exactos todavía cuentan; 31, no). ``hasta`` es el último día que vale; sin mensaje no hay ancla ni
    «hasta»."""
    if dia_ultimo_mensaje is None:
        return False, None, None
    hasta = dia_ultimo_mensaje + timedelta(days=dias)
    return dia_del_pase <= dia_ultimo_mensaje <= dia_de_pago <= hasta, dia_ultimo_mensaje, hasta


def ventana_sin_mensaje(dia_de_pago, dia_del_pase, dia_del_cierre=None, dias=DIAS_DE_VENTANA):
    """``(vale, ancla, hasta)`` de la REGLA VIEJA para un cliente al que la Zona NO le había escrito: los 30 días
    desde el pase (o desde el cierre de la venta, el que fuera más reciente). Ya no atribuye nada: solo dice si esta
    compra, sin mensaje de la Zona, habría caído en la regla vieja (para el número informativo «compraron sin que la
    Zona les escribiera»)."""
    punto = ancla(dia_del_pase, None, dia_del_cierre)
    hasta = punto + timedelta(days=dias)
    return dia_del_pase <= dia_de_pago <= hasta, punto, hasta


def canal_de_compra(*, es_web, cerrada_por_la_zona):
    """Cómo compró: ``web`` (la compra online sin vendedora: la comisión del sitio sigue siendo de quien la tiene),
    ``chat`` (la cerró la Zona en el chat) o ``tienda`` (todo lo demás: lo que una vendedora atendió)."""
    if es_web:
        return 'web'
    return 'chat' if cerrada_por_la_zona else 'tienda'


def elegir(candidatos):
    """El caso al que se le atribuye la venta entre los que valen: ``candidatos`` = ``[(caso_id, via, pasado_en)]``.
    Gana la vía más fuerte (la cerró la Zona, el código, la ficha, el celular) y, a igual vía, el pase más reciente."""
    if not candidatos:
        return None
    return sorted(candidatos, key=lambda c: (PRIORIDAD_DE_LA_VIA[c[1]], -c[2].timestamp(), c[0]))[0]
