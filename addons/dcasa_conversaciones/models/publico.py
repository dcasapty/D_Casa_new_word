"""La «vista pública» del catálogo para el asistente: funciones PURAS.

Lo que un cliente puede saber de un producto es lo mismo que ve en la tienda: nombre, código,
precio «+ ITBMS», medidas, combo, foto y una etiqueta de existencias (``disponible``, ``pocas`` o
``agotado``). **Nunca** el número de existencias, costos ni nada de inventario interno.

La búsqueda es por palabras, sin importar mayúsculas, acentos ni plural («colchón queen» encuentra
«COLCHON First Class» en tamaño Queen; «camas» encuentra «CAMA Queen Grey»), porque así escribe la gente
en WhatsApp. Los colores valen en español o en inglés (``COLORES``): los nombres del catálogo los traen en inglés
(«CAMA FULL DARK GREY 6220») y el cliente escribe «cama full gris oscuro». Y un precio que dice el cliente («la de 79»,
«la de $74.99») se lee con ``precio_en_texto`` y se compara con ``mismo_precio`` (a un dólar o menos).
"""
import re
import unicodedata

from odoo.addons.dcasa_base.disponibilidad import (  # noqa: F401 (la regla vive en dcasa_base; aquí, por compatibilidad)
    AGOTADO,
    DISPONIBLE,
    ETIQUETAS_EXISTENCIAS,
    POCAS,
    etiqueta_existencias,
)
from odoo.addons.dcasa_base.models.codigo_publico import es_codigo_publico, normalizar_codigo_publico

LIMITE_POR_DEFECTO = 5
LIMITE_MAXIMO = 8


def normalizar(texto):
    """Minúsculas y sin acentos: «Colchón» → «colchon»."""
    texto = unicodedata.normalize('NFKD', str(texto or '').lower())
    return ''.join(c for c in texto if not unicodedata.combining(c))


def raiz(palabra):
    """Singular sencillo: «colchones» → «colchon», «camas» → «cama», «sofás» → «sofa»."""
    if len(palabra) > 5 and palabra.endswith('ones'):
        return palabra[:-2]
    if len(palabra) > 3 and palabra.endswith('s'):
        return palabra[:-1]
    return palabra


def palabras(consulta):
    return [raiz(p) for p in re.findall(r'[a-z0-9]+', normalizar(consulta)) if len(p) > 1 or p.isdigit()]


# Colores en español y en inglés: los nombres del catálogo vienen en inglés («CAMA FULL DARK GREY 6220», «Cama Full
# Black UP004») y el cliente escribe en español, o al revés. Cada grupo es UN color; cualquiera de sus palabras vale por
# las otras. «Oscuro» y «claro» van aparte para que «gris oscuro» sea «dark grey» y «gris claro» sea «light grey» (y
# «ligth», como quedó escrito en algunas fichas viejas). Una tabla corta y a la vista: lo que no está aquí se busca tal
# cual. Las palabras van sin acentos (como las deja ``normalizar``).
COLORES = (
    ('gris', 'grey', 'gray'),
    ('oscuro', 'oscura', 'dark'),
    ('claro', 'clara', 'light', 'ligth'),
    ('negro', 'negra', 'black'),
    ('blanco', 'blanca', 'white'),
    ('rosado', 'rosada', 'rosa', 'pink'),
    ('verde', 'green'),
    ('beige', 'beis'),
    ('azul', 'blue'),
    ('marron', 'cafe', 'brown'),
    ('arena', 'sand'),
)
_COLOR = {palabra: grupo for grupo in COLORES for palabra in grupo}


def _color_de(palabra):
    """El grupo de colores de ``palabra`` (ya normalizada), también en plural («grises», «azules», «negras»), o None."""
    candidatas = [palabra, raiz(palabra)]
    if palabra.endswith('es'):
        candidatas.append(palabra[:-2])
    return next((_COLOR[c] for c in candidatas if c in _COLOR), None)


def terminos(consulta):
    """Lo que tiene que aparecer, palabra por palabra. Cada término es la tupla de lo que vale por él: ``(texto,
    entera)``. La palabra que escribió el cliente vale como siempre (también dentro de otra: «cama» en «camarote»); si
    es un color, también cualquiera de su grupo en ``COLORES``, pero solo como palabra entera (con su plural), para que
    «black» no se cuele en «blackout» ni «rosa» en «rosado» cuando el cliente escribió «negra» o «rosa»."""
    salida = []
    for cruda in re.findall(r'[a-z0-9]+', normalizar(consulta)):
        if len(cruda) < 2 and not cruda.isdigit():
            continue
        propia = ((raiz(cruda), False),)
        grupo = _color_de(cruda)
        salida.append(propia + tuple((color, True) for color in grupo) if grupo else propia)
    return salida


# Un precio escrito: «$79», «$ 74.99», «74,99», «1,299.50» o «79». Sin letras pegadas («UP004» es un código) ni más
# cifras detrás («6220» no es «62»).
_PRECIO = re.compile(r'(?<![\w.,$])(\$\s*)?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{1,6}(?:[.,]\d{1,2})?)(?![\w]|[.,]\d)')
# Lo que rodea un precio y no dice qué producto es: «la de 79», «la que cuesta $74.99», «79 dólares más ITBMS».
RELLENO_DE_PRECIO = frozenset({
    'la', 'el', 'lo', 'las', 'los', 'de', 'del', 'que', 'en', 'un', 'una', 'uno', 'esa', 'ese', 'eso', 'esta', 'este',
    'cuesta', 'cuestan', 'vale', 'valen', 'sale', 'salen', 'precio', 'precios', 'dolar', 'dolares', 'usd', 'mas',
    'itbms', 'por'})
# A cuánto del precio que dice el cliente puede estar el de la tienda (en dólares): «la de 79» es la de $79.99.
MARGEN_DE_PRECIO = 1.0


def _a_numero(texto):
    """«1,299.50» → 1299.5; «74,99» → 74.99; «79» → 79.0."""
    if re.fullmatch(r'\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?', texto):
        texto = texto.replace(',', '')
    return float(texto.replace(',', '.'))


def sin_relleno_de_precio(texto):
    """Las palabras de ``texto`` sin el relleno que rodea un precio (``RELLENO_DE_PRECIO``), normalizadas."""
    return ' '.join(p for p in re.findall(r'[a-z0-9]+', normalizar(texto)) if p not in RELLENO_DE_PRECIO)


def precio_en_texto(texto, solo_con_signo=False):
    """``(precio, resto)``: el ÚLTIMO precio escrito en ``texto`` y el resto de las palabras, sin ese precio ni el
    relleno de alrededor («la de 79» → ``(79.0, '')``; «cama full $74.99» → ``(74.99, 'cama full')``; «la 6220 de 79»
    → ``(79.0, '6220')``). ``solo_con_signo``: solo cuenta un precio con «$» delante. ``(None, texto)`` si no hay."""
    texto = str(texto or '')
    hallados = [m for m in _PRECIO.finditer(texto) if m.group(1) or not solo_con_signo]
    if not hallados:
        return None, texto
    ultimo = hallados[-1]
    resto = (texto[:ultimo.start()] + ' ' + texto[ultimo.end():]).replace('$', ' ')
    return _a_numero(ultimo.group(2)), sin_relleno_de_precio(resto)


def mismo_precio(precio, *precios):
    """¿Alguno de ``precios`` (el de ahora, el normal…) está a ``MARGEN_DE_PRECIO`` o menos de ``precio``?"""
    return any(p is not None and round(abs(float(p) - precio), 2) <= MARGEN_DE_PRECIO for p in precios)


def puntuar(consulta, nombre, codigo, extra=''):
    """0 si no coincide; mayor es mejor. TODAS las palabras de la consulta deben aparecer (un color, en español o en
    inglés: ``COLORES``).

    ``nombre``: nombre del producto; ``codigo``: referencias (puede traer varias, separadas por
    espacio); ``extra``: categorías, tamaños y colores. El código exacto gana a todo.
    """
    buscadas = terminos(consulta)
    if not buscadas:
        return 0
    n_nombre, n_codigo, n_extra = normalizar(nombre), normalizar(codigo), normalizar(extra)
    codigos = n_codigo.split()
    publico = normalizar_codigo_publico(consulta)   # «dck7m4px» es «DC-K7M4PX»
    if (normalizar(consulta).strip() in codigos and n_codigo.strip()) or (publico and publico.lower() in codigos):
        return 1000
    # El código público (DC-K7M4PX) es al azar: solo cuenta entero. Un pedazo suyo («zz», «tv») no significa nada
    # y se colaría en cualquier búsqueda corta.
    n_parcial = ' '.join(c for c in codigos if not es_codigo_publico(c.upper()))
    puntos = 0
    for opciones in buscadas:
        mejor = max(_puntos_de(palabra, entera, n_nombre, n_parcial, n_extra) for palabra, entera in opciones)
        if not mejor:
            return 0
        puntos += mejor
    return puntos


def _puntos_de(palabra, entera, n_nombre, n_parcial, n_extra):
    """Lo que vale una palabra según dónde aparece: en el nombre (más si empieza una palabra), en una referencia o en
    las categorías, tamaños y colores; 0 si no aparece. ``entera``: solo cuenta como palabra entera (o su plural)."""
    if entera:
        patron = re.compile(rf'\b{re.escape(palabra)}(?:e?s)?\b')
        aparece = patron.search
    else:
        def aparece(texto):
            return palabra in texto
    if aparece(n_nombre):
        return 10 + (5 if entera or re.search(rf'\b{re.escape(palabra)}', n_nombre) else 0)
    if aparece(n_parcial):
        return 8
    if aparece(n_extra):
        return 4
    return 0


def limite_seguro(valor, defecto=LIMITE_POR_DEFECTO, maximo=LIMITE_MAXIMO):
    try:
        valor = int(valor)
    except (TypeError, ValueError):
        return defecto
    return min(max(valor, 1), maximo)


def precio_texto(precio, mas_itbms=True):
    """349.99 → «$349.99 + ITBMS» (el precio de D'CASA es sin ITBMS: el 7 % se suma en el carrito)."""
    base = f'${float(precio or 0):,.2f}'
    return f'{base} + ITBMS' if mas_itbms else base


def recortar(texto, largo=600):
    texto = re.sub(r'\s+', ' ', str(texto or '')).strip()
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + '…'
