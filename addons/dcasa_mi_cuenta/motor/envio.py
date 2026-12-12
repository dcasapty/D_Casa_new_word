"""Cómo le cuenta «Mi cuenta» al cliente dónde va su pedido a domicilio, en Python puro y sin base de datos.

Los estados salen de la pantalla de los choferes (``dcasa_choferes``, docs/CHOFERES.md «Estados»). Aquí NO se importa
nada de ese módulo (puede no estar instalado): solo se traducen sus palabras a las del cliente.

* ``pendiente`` y ``disponible`` → «Preparando tu pedido» (todavía no sale de la tienda).
* ``tomada`` → «En camino» (un chofer ya lo lleva).
* ``entregada`` → «Entregada».
* ``no_estuvo`` y ``devuelta`` → «No pudimos entregarla» (con una frase amable y qué hacer: escribirnos).
* ``cancelada`` («ya no hace falta»: Bodega lo despachó sin chofer o se canceló) no cuenta: la compra se cuenta con lo
  de siempre (la salida de bodega).

**Lo que el cliente nunca ve**: ni el nombre, ni el teléfono, ni la foto del chofer; ni las notas del libro; ni el
número interno de la entrega ni su código. Las funciones de aquí solo reciben el estado, el intento y la fecha de
cierre de cada entrega, y :func:`recortar` deja pasar únicamente las claves de ``CLAVES_ENVIO`` y ``CLAVES_PARTE`` (una
lista blanca, como la de los choferes): lo que no está ahí no sale hacia el cliente aunque alguien lo agregue por
descuido.
"""

PREPARANDO = 'preparando'
EN_CAMINO = 'en_camino'
ENTREGADA = 'entregada'
NO_PUDIMOS = 'no_pudimos'

# El estado de la entrega del chofer → lo que entiende el cliente. Un estado que no está aquí (como ``cancelada``, o uno
# nuevo que alguien agregue a los choferes sin decidir qué le dice al cliente) NO cuenta: no se inventa nada.
DEL_CHOFER = {
    'pendiente': PREPARANDO,
    'disponible': PREPARANDO,
    'tomada': EN_CAMINO,
    'entregada': ENTREGADA,
    'no_estuvo': NO_PUDIMOS,
    'devuelta': NO_PUDIMOS,
}
# Los estados de ``dcasa_choferes`` que sí se miran (los que cuentan para el cliente).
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
# Se le ofreció otra vez después de un viaje que no salió (``intento`` mayor que 1): se le dice, sin prometer fecha.
TEXTO_OTRA_VEZ = 'Vamos a intentar llevarte tu pedido otra vez.'
TEXTO_VARIAS = 'Tu compra sale en más de una entrega: abajo ves cómo va cada una.'

# Lo único que sale hacia la plantilla (el cliente). Todo lo demás se descarta en ``recortar``.
CLAVES_ENVIO = ('estado', 'titulo', 'texto', 'fecha', 'partes', 'hay_que_escribir')
CLAVES_PARTE = ('nombre', 'estado', 'titulo')


def recortar(datos, claves):
    """Solo las ``claves`` permitidas de ``datos`` (lo demás no sale)."""
    return {clave: datos[clave] for clave in claves if clave in datos}


def del_cliente(estado_del_chofer):
    """Lo que entiende el cliente de un estado de ``dcasa_choferes`` (``None`` si ese estado no cuenta)."""
    return DEL_CHOFER.get(estado_del_chofer)


def titulo_de(estado, fecha=''):
    """«Entregada el 10 dic 2026» si se sabe el día; si no, el título de siempre."""
    titulo = TITULOS[estado]
    return f'{titulo} el {fecha}' if estado == ENTREGADA and fecha else titulo


def resumir(partes, fecha_fmt=str):
    """El estado de la compra a partir de sus entregas a domicilio, o ``None`` si ninguna cuenta.

    ``partes``: una por entrega (una venta con dos salidas tiene dos), cada una con ``estado`` (el de los choferes),
    ``intento`` (cuántas veces se ofreció) y ``cerrada_el`` (cuándo se cerró, o ``None``). ``fecha_fmt`` pone el día de
    una fecha en palabras del cliente («10 dic 2026»).

    Con una sola entrega, es lo suyo. Con varias manda lo que el cliente debe saber primero: si ya llegaron todas,
    «Entregada»; si alguna no se pudo, «No pudimos entregarla»; si alguna va en camino, «En camino»; si no,
    «Preparando tu pedido». Con más de una, además sale cómo va cada una.
    """
    cuentan = [parte for parte in partes if del_cliente(parte.get('estado'))]
    if not cuentan:
        return None
    estados = [del_cliente(parte['estado']) for parte in cuentan]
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
    return recortar({
        'estado': estado,
        'titulo': titulo_de(estado, fecha),
        'texto': texto,
        'fecha': fecha,
        'partes': detalle,
        # Lo que se le pide al cliente cuando no se pudo: escribirnos.
        'hay_que_escribir': estado == NO_PUDIMOS,
    }, CLAVES_ENVIO)
