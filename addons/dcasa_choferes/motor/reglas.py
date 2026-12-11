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
# por qué
# se le fue un pedido que llevaba.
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


# --- Textos ---------------------------------------------------------------------------------------
def km_txt(km):
    """«12 km» o «12,5 km» (vacío si no hay un número mayor que cero)."""
    if isinstance(km, bool) or not isinstance(km, (int, float)) or not math.isfinite(km) or km <= 0:
        return ''
    redondeado = round(float(km), 1)
    texto = f'{redondeado:.1f}'.rstrip('0').rstrip('.').replace('.', ',')
    return f'{texto} km'
