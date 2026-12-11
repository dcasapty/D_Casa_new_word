"""Las reglas de «Mis entregas» (la pantalla de los choferes), en Python puro y sin base de datos.

* Los estados de una entrega del chofer y a cuáles se puede pasar desde cada uno (``TRANSICIONES``): el modelo no
  deja hacer otro cambio, ni por RPC ni desde la pantalla.
* Las tres maneras de cerrar un viaje y qué nota pide cada una. Pedido de la dueña (2026-12-10): al entregar, nota y
  foto opcionales; si el cliente no estuvo o se devolvió el pedido, la nota dice qué pasó (Gerencia decide el viaje
  fallido caso por caso y Bodega corrige a mano lo devuelto: necesitan saber por qué).
* **Lo que ve un chofer** (``CLAVES_DISPONIBLE``, ``CLAVES_TOMADA``, ``CLAVES_HISTORIAL``): una lista blanca de claves.
  Lo que no está aquí nunca sale hacia el chofer: ni precios, ni facturas, ni el número de la venta, ni la vendedora, ni
  chats, ni su saldo. :func:`recortar` la aplica de última, aunque quien armó el dato se haya pasado.
"""
import math
import re
import unicodedata
from datetime import timedelta

# --- Estados ------------------------------------------------------------------------------------------------------
ESTADOS = [
    ('pendiente', 'Esperando'),          # a domicilio, pero la salida no está lista o el pedido no está pagado completo
    ('disponible', 'Disponible'),       # lista para que un chofer la tome (o Gerencia / la Zona se la asignen)
    ('tomada', 'Tomada'),               # un chofer la tiene
    ('entregada', 'Entregada'),
    ('no_estuvo', 'No estuvo en casa'),
    ('devuelta', 'Se devolvió'),
    ('cancelada', 'Ya no hace falta'),  # Bodega la despachó sin chofer, o se canceló la salida
]
NOMBRES = dict(ESTADOS)
FINALES = ('entregada', 'no_estuvo', 'devuelta', 'cancelada')
# Los que cuentan como «lo que el chofer ya cerró» (su historial corto); «ya no hace falta» también, para que sepa
# por qué se le fue un pedido que llevaba.
CERRADOS_POR_EL_CHOFER = ('entregada', 'no_estuvo', 'devuelta', 'cancelada')
# De cuál a cuál se puede pasar (nada más). ``tomada → tomada`` es cambiar de chofer (Gerencia o la Zona).
TRANSICIONES = frozenset({
    ('pendiente', 'disponible'), ('pendiente', 'cancelada'),
    ('disponible', 'pendiente'), ('disponible', 'tomada'), ('disponible', 'cancelada'),
    ('tomada', 'tomada'), ('tomada', 'disponible'), ('tomada', 'cancelada'),
    ('tomada', 'entregada'), ('tomada', 'no_estuvo'), ('tomada', 'devuelta'),
    ('no_estuvo', 'disponible'),
})

# --- Cómo salió el viaje ---------------------------------------------------------------------------------------------
RESULTADOS = {
    'entregada': {'texto': 'Entregado', 'nota_obligatoria': False,
                  'ayuda': 'Si quieres, deja una nota o una foto de cómo quedó.'},
    'no_estuvo': {'texto': 'No estuvo en casa', 'nota_obligatoria': True,
                  'ayuda': 'Cuéntanos qué pasó: ¿llamaste?, ¿tocaste?, ¿cuánto esperaste?'},
    'devuelta': {'texto': 'Se devolvió', 'nota_obligatoria': True,
                 'ayuda': 'Cuéntanos por qué se devolvió. Avisamos a Bodega y a Gerencia; tú no tienes que hacer más.'},
}
MIN_NOTA = 3
MAX_NOTA = 500
MENSAJE_NOTA = 'Cuéntanos en una frase qué pasó (por ejemplo: «no contestaron el teléfono»).'
# Lo que el chofer cerró se le ve (sin dirección ni teléfono) unos días, para que lo recuerde.
DIAS_HISTORIAL = 3

# --- El aviso a Bodega «pedido sin tomar» ----------------------------------------------------------------------------
# Cuántos minutos puede estar un pedido disponible sin que nadie lo tome antes de avisar a Bodega (una sola vez por
# oferta: al soltarla o volverla a ofrecer, el contador empieza de nuevo). De fábrica 20; Gerencia lo cambia en
# Envíos › Ajustes de los choferes y **0 lo apaga**. Bodega siempre puede despachar sin chofer.
MINUTOS_SIN_TOMAR_DE_FABRICA = 20
MAX_MINUTOS_SIN_TOMAR = 24 * 60

# --- Cuántos pedidos a la vez ---------------------------------------------------------------------------------------
# El tope de pedidos que un chofer puede llevar a la vez (los que tiene «tomados»). Lo pone Gerencia en Envíos ›
# Ajustes de los choferes. **0 = sin tope** y es lo de fábrica: la dueña no ha dado una cifra, así que no hay una de
# fábrica. El máximo solo es una guarda para que no se escriba un número absurdo.
TOPE_PEDIDOS_DE_FABRICA = 0
MAX_TOPE_PEDIDOS = 50

# --- «Dejar» un pedido ----------------------------------------------------------------------------------------------
# El chofer devuelve a «disponible» un pedido que había tomado, con un motivo corto (queda en el libro de la entrega).
MIN_MOTIVO = 3
MAX_MOTIVO = 200
MENSAJE_MOTIVO = 'Cuéntanos en pocas palabras por qué lo dejas (por ejemplo: «se me dañó el carro»).'

# --- Lo que ve el chofer ---------------------------------------------------------------------------------------------
CLAVES_DISPONIBLE = ('codigo', 'numero', 'zona', 'km', 'productos', 'fecha')
CLAVES_TOMADA = CLAVES_DISPONIBLE + (
    'cliente', 'direccion', 'referencia', 'recibe', 'nota_venta', 'telefono', 'telefono_tel', 'avisar_llegue',
    'respaldo', 'respaldo_tel', 'respaldo_whatsapp', 'waze', 'google', 'tiene_punto', 'confiable', 'origen_punto',
    'foto_casa', 'sin_punto', 'tomada_el')
CLAVES_HISTORIAL = ('codigo', 'numero', 'zona', 'estado', 'estado_texto', 'cuando')


def recortar(datos, claves):
    """Solo las ``claves`` permitidas de ``datos`` (lo demás no sale)."""
    return {clave: datos[clave] for clave in claves if clave in datos}


def puede_pasar(de, a):
    return (de, a) in TRANSICIONES


# --- El aviso a Bodega ----------------------------------------------------------------------------
def minutos_sin_tomar_validos(minutos):
    """¿Sirve ese número de minutos como ajuste? Un entero de 0 (apagado) a un día (``MAX_MINUTOS_SIN_TOMAR``)."""
    return (isinstance(minutos, int) and not isinstance(minutos, bool)
            and 0 <= minutos <= MAX_MINUTOS_SIN_TOMAR)


def toca_avisar_sin_tomar(minutos, disponible_desde, ahora, ya_avisada=False):
    """¿Ya toca avisar a Bodega que nadie toma este pedido? Solo si el aviso está encendido (``minutos`` mayor que
    0), no se avisó antes en esta oferta (``ya_avisada``), se sabe desde cuándo está disponible y ya pasaron ``minutos``
    (justo a los ``minutos`` ya toca). Un ajuste que no sirve (texto, negativo…) cuenta como apagado: nunca avisa por
    error."""
    if ya_avisada or not disponible_desde or not minutos_sin_tomar_validos(minutos) or minutos <= 0:
        return False
    return ahora - disponible_desde >= timedelta(minutes=minutos)


# --- La nota --------------------------------------------------------------------------------------
def nota_limpia(texto):
    """La nota en una sola línea y de a lo sumo ``MAX_NOTA`` letras («» si no es un texto)."""
    if not isinstance(texto, str):
        return ''
    texto = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', ' ', texto)    # sin caracteres de control
    return ' '.join(texto.split())[:MAX_NOTA]


def problema_de_nota(resultado, nota):
    """Por qué esa nota no sirve para cerrar el viaje así (``None`` si sirve). La entrega no pide nota."""
    if resultado not in RESULTADOS:
        return 'No sabemos qué quieres marcar. Toca uno de los botones.'
    if RESULTADOS[resultado]['nota_obligatoria'] and len(nota_limpia(nota)) < MIN_NOTA:
        return MENSAJE_NOTA
    return None


def motivo_limpio(texto):
    """El motivo de dejar un pedido en una sola línea y de a lo sumo ``MAX_MOTIVO`` letras («» si no es un texto)."""
    return nota_limpia(texto)[:MAX_MOTIVO].strip()


def problema_de_motivo(texto):
    """Por qué ese motivo no sirve para dejar un pedido (``None`` si sirve): hace falta decir por qué."""
    if len(motivo_limpio(texto)) < MIN_MOTIVO:
        return MENSAJE_MOTIVO
    return None


# --- El tope de pedidos a la vez ------------------------------------------------------------------
def tope_valido(tope):
    """¿Sirve ese número como tope? Un entero de 0 (sin tope) a ``MAX_TOPE_PEDIDOS``."""
    return isinstance(tope, int) and not isinstance(tope, bool) and 0 <= tope <= MAX_TOPE_PEDIDOS


def hay_tope(tope):
    """¿Hay un tope puesto? Un ajuste que no sirve (texto, negativo…) cuenta como «sin tope»: nunca frena por error."""
    return tope_valido(tope) and tope > 0


def cabe(tope, lleva, quiere=1):
    """¿Puede un chofer que ya lleva ``lleva`` pedidos tomar ``quiere`` más? Sin tope (0) siempre."""
    return not hay_tope(tope) or lleva + quiere <= tope


def _pedidos(cuantos):
    return f'{cuantos} pedido' if cuantos == 1 else f'{cuantos} pedidos'


def mensaje_tope(tope, lleva, quiere=1):
    """Lo que se le dice al chofer cuando tomar ``quiere`` pedidos más pasa del tope (en palabras sencillas)."""
    if lleva >= tope:
        return (f'Ya llevas {_pedidos(lleva)} y lo más que se puede llevar a la vez son {tope}. '
                'Entrega o deja uno para poder tomar otro.')
    libres = tope - lleva
    return (f'Marcaste {_pedidos(quiere)}, pero solo puedes tomar {_pedidos(libres)} más: llevas {lleva} de '
            f'{tope} a la vez. Marca menos pedidos o deja uno de los que llevas.')


# --- El orden de la lista -------------------------------------------------------------------------
def _sin_acentos(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto) if not unicodedata.combining(c))


def clave_de_cercania(km, zona, desempate=0):
    """La llave para ordenar los pedidos de la lista del chofer **por cercanía y zona**: primero los más cerca de la
    tienda (los kilómetros que ya trae cada zona), con los de la misma zona juntos (los kilómetros son los de la zona;
    si dos zonas empatan, por su nombre sin acentos ni mayúsculas) y, al final, los que no tienen kilómetros (por zona
    y luego por ``desempate``, el orden de llegada). No agrega ningún dato: usa solo la zona y los km que ya ve el
    chofer."""
    con_km = (isinstance(km, (int, float)) and not isinstance(km, bool) and math.isfinite(km) and km > 0)
    nombre = _sin_acentos(zona).casefold().strip() if isinstance(zona, str) else ''
    return (0 if con_km else 1, round(float(km), 1) if con_km else 0.0, nombre, desempate)


# --- Textos ---------------------------------------------------------------------------------------
def km_txt(km):
    """«12 km» o «12,5 km» (vacío si no hay un número mayor que cero)."""
    if isinstance(km, bool) or not isinstance(km, (int, float)) or not math.isfinite(km) or km <= 0:
        return ''
    redondeado = round(float(km), 1)
    texto = f'{redondeado:.1f}'.rstrip('0').rstrip('.').replace('.', ',')
    return f'{texto} km'
