"""Cómo se cuenta, para la gente del panel, dónde va la entrega a domicilio del último pedido de un cliente: Python
puro, sin base de datos (pedido de la dueña, 2026-12-11: «mostrar la entrega del chofer en el caso de la Zona y en la
venta»).

Es la MISMA redacción que ve el cliente en «Mi cuenta» (``dcasa_mi_cuenta/motor/envio.py``): las cuatro palabras
«Preparando tu pedido», «En camino», «Entregada» y «No pudimos entregarla», con las mismas frases y las mismas reglas
para juntar varias entregas de una venta. Se copian aquí porque este módulo no puede depender de Mi cuenta (que es del
sitio web y, a su vez, no depende de los choferes); una prueba (``tests/test_entrega_visible.py``) compara las palabras
con las de Mi cuenta y falla si alguien cambia una sola de las dos sin la otra.

* ``pendiente`` y ``disponible`` → «Preparando tu pedido»; ``tomada`` → «En camino»; ``entregada`` → «Entregada»;
  ``no_estuvo`` y ``devuelta`` → «No pudimos entregarla»; ``cancelada`` («ya no hace falta») no cuenta.

**Solo lectura y sin datos del chofer**: ni su nombre, ni su teléfono, ni su foto, ni las notas del libro, ni el número
o el código de la entrega. :func:`resumir` solo recibe el estado, el intento y la fecha de cierre de cada entrega, y
:func:`recortar` deja pasar únicamente las claves de ``CLAVES`` y ``CLAVES_PARTE`` (lista blanca): lo que no esté ahí no
sale aunque alguien lo agregue por descuido. Lo único que se añade a las palabras de Mi cuenta es ``como_salio``, que es
el NOMBRE DEL ESTADO («No estuvo en casa» o «Se devolvió»), nunca la nota que escribió el chofer.
"""

MESES = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')

PREPARANDO = 'preparando'
EN_CAMINO = 'en_camino'
ENTREGADA = 'entregada'
NO_PUDIMOS = 'no_pudimos'

# El estado de la entrega del chofer → lo que se cuenta. Uno que no esté aquí (``cancelada``, o uno nuevo que alguien
# agregue sin decidir qué dice) NO cuenta: no se inventa nada.
DEL_CHOFER = {
    'pendiente': PREPARANDO,
    'disponible': PREPARANDO,
    'tomada': EN_CAMINO,
    'entregada': ENTREGADA,
    'no_estuvo': NO_PUDIMOS,
    'devuelta': NO_PUDIMOS,
}
# Los estados de ``dcasa.chofer.entrega`` que sí se miran.
ESTADOS_QUE_CUENTAN = tuple(DEL_CHOFER)

TITULOS = {
    PREPARANDO: 'Preparando tu pedido',
    EN_CAMINO: 'En camino',
    ENTREGADA: 'Entregada',
    NO_PUDIMOS: 'No pudimos entregarla',
}

TEXTOS = {
    PREPARANDO: 'Estamos alistando tu pedido para llevártelo. Cuando salga de la tienda, aquí mismo lo vas a ver '
                '«En camino».',
    EN_CAMINO: 'Tu pedido ya va hacia tu casa. Deja tu celular a la mano por si hace falta ubicarte.',
    ENTREGADA: 'Tu pedido ya llegó a tu casa. ¡Que lo disfrutes!',
    NO_PUDIMOS: 'No pudimos entregar tu pedido esta vez. No te preocupes: escríbenos por WhatsApp y lo resolvemos '
                'juntos.',
}
TEXTO_OTRA_VEZ = 'Vamos a intentar llevarte tu pedido otra vez.'
TEXTO_VARIAS = 'Tu compra sale en más de una entrega: abajo ves cómo va cada una.'

# Lo único que sale hacia la gente del panel (Zona y venta). Todo lo demás se descarta en ``recortar``.
CLAVES = ('estado', 'titulo', 'texto', 'fecha', 'partes', 'como_salio', 'hay_que_escribir')
CLAVES_PARTE = ('nombre', 'estado', 'titulo')
# El nombre del ESTADO (no la nota del chofer) de lo que no se pudo entregar, para quien atiende al cliente.
COMO_SALIO = {'no_estuvo': 'No estuvo en casa', 'devuelta': 'Se devolvió'}


def fecha_corta(dia):
    """«10 dic 2026» (como en Mi cuenta) a partir de un ``date``; vacío si no hay día."""
    return f'{dia.day} {MESES[dia.month - 1]} {dia.year}' if dia else ''


def recortar(datos, claves):
    """Solo las ``claves`` permitidas de ``datos`` (lo demás no sale)."""
    return {clave: datos[clave] for clave in claves if clave in datos}


def del_chofer(estado_del_chofer):
    """Lo que cuenta un estado de ``dcasa.chofer.entrega`` (``None`` si ese estado no cuenta)."""
    return DEL_CHOFER.get(estado_del_chofer)


def titulo_de(estado, fecha=''):
    """«Entregada el 10 dic 2026» si se sabe el día; si no, el título de siempre."""
    titulo = TITULOS[estado]
    return f'{titulo} el {fecha}' if estado == ENTREGADA and fecha else titulo


def resumir(partes, fecha_fmt=str):
    """El estado del último pedido a partir de sus entregas a domicilio, o ``None`` si ninguna cuenta.

    ``partes``: una por entrega (una venta con dos salidas tiene dos), cada una con ``estado`` (el de los choferes),
    ``intento`` (cuántas veces se ofreció) y ``cerrada_el`` (cuándo se cerró, o ``None``). ``fecha_fmt`` pone el día de
    una fecha como texto (por omisión, ``str``; en el panel, «10 dic 2026» como en Mi cuenta).

    Las reglas son las de Mi cuenta: con una sola entrega, es lo suyo. Con varias manda lo más importante: si ya
    llegaron todas, «Entregada»; si alguna no se pudo, «No pudimos entregarla»; si alguna va en camino, «En camino»;
    si no, «Preparando tu pedido». Con más de una, además sale cómo va cada una."""
    cuentan = [parte for parte in partes if del_chofer(parte.get('estado'))]
    if not cuentan:
        return None
    estados = [del_chofer(parte['estado']) for parte in cuentan]
    if all(estado == ENTREGADA for estado in estados):
        estado = ENTREGADA
    elif NO_PUDIMOS in estados:
        estado = NO_PUDIMOS
    elif EN_CAMINO in estados:
        estado = EN_CAMINO
    else:
        estado = PREPARANDO
    pares = list(zip(cuentan, estados, strict=True))
    cierres = [parte['cerrada_el'] for parte, e in pares if e == ENTREGADA and parte.get('cerrada_el')]
    fecha = fecha_fmt(max(cierres)) if cierres and estado == ENTREGADA else ''
    texto = TEXTOS[estado]
    if estado == PREPARANDO and any(e == PREPARANDO and (parte.get('intento') or 1) > 1 for parte, e in pares):
        texto = TEXTO_OTRA_VEZ
    detalle = []
    if len(cuentan) > 1:
        texto = f'{texto} {TEXTO_VARIAS}'
        for numero, (parte, e) in enumerate(pares, start=1):
            dia = fecha_fmt(parte['cerrada_el']) if e == ENTREGADA and parte.get('cerrada_el') else ''
            detalle.append(recortar({'nombre': f'Entrega {numero} de {len(cuentan)}', 'estado': e,
                                     'titulo': titulo_de(e, dia)}, CLAVES_PARTE))
    como_salio = ''
    if estado == NO_PUDIMOS:
        como_salio = ' · '.join(dict.fromkeys(
            COMO_SALIO[parte['estado']] for parte, e in pares if e == NO_PUDIMOS and parte['estado'] in COMO_SALIO))
    return recortar({
        'estado': estado,
        'titulo': titulo_de(estado, fecha),
        'texto': texto,
        'fecha': fecha,
        'partes': detalle,
        'como_salio': como_salio,
        # Lo que se le pide al cliente cuando no se pudo: escribirnos.
        'hay_que_escribir': estado == NO_PUDIMOS,
    }, CLAVES)
