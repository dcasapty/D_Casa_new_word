"""El texto de un **correo libre** de Camila (funciones puras, sin base de datos: se prueban sin Odoo).

Pedido de la dueña (2026-12-03): correos «súper libres», con una imagen y un texto, con la marca de D'CASA, y un
recordatorio de «tus puntos». La persona escribe **texto sencillo**; aquí vive todo lo que lo vuelve seguro:

* **Nada de HTML**: el texto se guarda tal cual y al dibujar el correo cada letra se escapa. Solo existen tres cosas
  más que letras: una línea en blanco separa párrafos, ``**así**`` es negrita y un enlace (``[texto](dirección)`` o la
  dirección suelta) solo si va a la web de D'CASA (lo decide quien llama con ``enlace``). Una etiqueta ``<…>`` no se
  quita en silencio: el texto no se guarda y se le dice a la persona.
* **Los datos de cada persona** (``CAMPOS``): ``{nombre}``, ``{puntos}``, ``{equivale}`` y
  ``{puntos_que_puedes_usar}``. Cualquier otra llave no se guarda (un dato que no existe saldría escrito tal cual en el
  correo del cliente, y Resend lee ``{{{…}}}`` como un dato del contacto).
* **La revisión de marca del texto libre** (``problemas``): es de una persona que anuncia SU oferta, así que las cifras,
  los descuentos y las fechas se permiten (no como en lo que escribe la IA, ``reglas.problemas``). Lo que no se rompe
  nunca (CLAUDE.md): sin «remate», sin «¡¡» ni gritos en mayúsculas, de tú, sin testimonios que nadie dio y solo letras
  del español.
* **Las cifras** (``cifras``): lo que el texto promete en números. No se bloquean: se le muestran a quien aprueba para
  que las mire una por una antes de enviar (y Brian solo acepta las que la persona escribió).
"""
import re
import unicodedata

from markupsafe import Markup, escape

from . import reglas as R

MAX_PREENCABEZADO = 110
MAX_TITULO = 60
MAX_TEXTO = 3000
MAX_BOTON = 34
MAX_ALT = 120
MAX_SI_FALTA = 20
MAX_URL = 300
MAX_CIFRAS = 20

# Los datos de cada persona que el texto puede llevar: clave, cómo se le explica al equipo y el ejemplo de la vista
# previa. Los de puntos salen del libro de Socios al momento de enviar (nunca de una columna guardada).
CAMPOS = [
    ('nombre', 'Su nombre de pila'),
    ('puntos', 'Cuántos puntos tiene'),
    ('equivale', 'Cuánto valen sus puntos en dólares'),
    ('puntos_que_puedes_usar', 'Cuántos puntos puede usar hoy'),
]
CLAVES = tuple(clave for clave, _nombre in CAMPOS)
CAMPOS_DE_PUNTOS = frozenset({'puntos', 'equivale', 'puntos_que_puedes_usar'})

_CAMPO = re.compile(r'\{([a-z_]{1,40})\}')
_ENLACE = re.compile(r'\[([^\[\]\n]{1,80})\]\(([^()\s]{1,' + str(MAX_URL) + r'})\)')
_URL = re.compile(r'(?i:https?)://[^\s<>()\[\]{}"\']+')
_NEGRITA = re.compile(r'\*\*(?=\S)(.+?)(?<=\S)\*\*')
# Todo lo que no es letra suelta, en el orden en que se busca (la negrita puede llevar adentro lo demás).
_PIEZA = re.compile(
    r'\*\*(?=\S)(?P<negrita>.+?)(?<=\S)\*\*'
    r'|\[(?P<etiqueta>[^\[\]\n]{1,80})\]\((?P<destino>[^()\s]{1,' + str(MAX_URL) + r'})\)'
    r'|(?P<suelta>(?i:https?)://[^\s<>()\[\]{}"\']+)'
    r'|\{(?P<campo>[a-z_]{1,40})\}')
_PARRAFOS = re.compile(r'\n[ \t]*\n+')
# Tuteo: aquí solo lo que es de usted sin duda («su casa» puede ser la de la mamá de alguien; «ustedes» es el plural
# de siempre en Panamá).
_USTED = re.compile(r'\b(usted|visitenos|escribanos|contactenos|llamenos|le (esperamos|invitamos|ofrecemos|'
                    r'traemos|recomendamos)|(los|las|lo|la) esperamos)\b')
# Testimonios que nadie dio (regla de marca: no inventar testimonios). «Deja tu reseña» sí se puede decir.
_TESTIMONIOS = re.compile(r'\b((nuestros|todos los|miles de|muchos) clientes (dicen|opinan|aman|prefieren|'
                          r'recomiendan|aseguran|confirman)|clientes (dicen|opinan|aseguran|confirman)|'
                          r'testimonios?)\b')
_SIGLAS = ("D'CASA", 'D’CASA', 'ITBMS')
_COLA = '.,;:!?'
_CIFRA = re.compile(r'(?:\$|B/\.)\s?\d[\d.,]*\d|(?:\$|B/\.)\s?\d|\d[\d.,]*\d\s?%|\d\s?%|\d[\d.,:/-]*\d|\d')


def limpiar(texto, maximo=None):
    """El texto libre de varias líneas, limpio: NFKC, sin caracteres invisibles ni de control (el ancho cero no vuelve
    «re mate» a «remate»), con los saltos de línea de siempre, sin espacios al final de cada línea y con una sola línea
    en blanco entre párrafos. Las llaves y las etiquetas NO se tocan: las revisa ``problemas`` y se lo dice a la
    persona."""
    texto = unicodedata.normalize('NFKC', str(texto or '')).replace('\r\n', '\n').replace('\r', '\n')
    limpio = []
    for c in texto:
        if c == '\n':
            limpio.append(c)
        elif c.isspace():
            limpio.append(' ')
        elif not unicodedata.category(c).startswith('C'):
            limpio.append(c)
    lineas = [' '.join(linea.split()) for linea in ''.join(limpio).split('\n')]
    texto = re.sub(r'\n{3,}', '\n\n', '\n'.join(lineas)).strip('\n')
    return texto[:maximo].rstrip() if maximo else texto


def limpiar_linea(texto, maximo=None):
    """Un texto de UNA línea (asunto, título, el texto del botón, la descripción de la imagen)."""
    return limpiar(str(texto or '').replace('\n', ' '), maximo)


def campos_usados(texto):
    """Los datos de la persona que el texto lleva, en el orden de ``CAMPOS``."""
    usados = set(_CAMPO.findall(str(texto or '')))
    return [clave for clave in CLAVES if clave in usados]


def campos_desconocidos(texto):
    """Lo que está entre llaves y no es un dato que exista, y cualquier llave suelta."""
    texto = str(texto or '')
    malos = [f'{{{clave}}}' for clave in dict.fromkeys(_CAMPO.findall(texto)) if clave not in CLAVES]
    resto = _CAMPO.sub('', texto)
    if '{' in resto or '}' in resto:
        malos.append('una llave suelta')
    return malos


def enlaces(texto):
    """Las direcciones que el texto enlaza (las de ``[texto](dirección)`` y las sueltas), sin repetir."""
    texto = str(texto or '')
    destinos = [destino for _etiqueta, destino in _ENLACE.findall(texto)]
    destinos += [suelta.rstrip(_COLA) for suelta in _URL.findall(_ENLACE.sub(' ', texto))]
    return list(dict.fromkeys(destinos))


def _sin_piezas(texto):
    """El texto sin enlaces ni datos de la persona (para revisar solo lo que escribió la persona)."""
    return _CAMPO.sub(' ', _URL.sub(' ', _ENLACE.sub(lambda m: m.group(1), texto)))


def cifras(texto):
    """Las cifras que el texto promete («20%», «$150», «15/12»), sin repetir y en su orden. No bloquean: quien aprueba
    las mira una por una. Los datos de la persona (``{puntos}``) y las direcciones no cuentan."""
    encontradas = dict.fromkeys(m.group(0).strip() for m in _CIFRA.finditer(_sin_piezas(str(texto or ''))))
    return list(encontradas)[:MAX_CIFRAS]


def _problemas_de_forma(texto, con_campos, enlace):
    """Lo que no es texto sencillo: etiquetas, llaves que no son un dato de la persona y enlaces a otra página."""
    salida = []
    if '<' in texto or '>' in texto:
        salida.append('Sin etiquetas < >: es texto sencillo (para negrita, **así**).')
    if con_campos:
        malos = campos_desconocidos(texto)
        if malos:
            los_que_hay = ', '.join(f'{{{clave}}}' for clave in CLAVES)
            salida.append(f"Ese dato no existe: {', '.join(malos)}. Los que hay: {los_que_hay}.")
    elif '{' in texto or '}' in texto:
        salida.append('Sin llaves { }: los datos de la persona solo van en el texto del correo.')
    destinos = enlaces(texto)
    if destinos and enlace is None:
        salida.append('Sin direcciones web aquí: los enlaces van en el texto o en el botón.')
    elif any(not enlace(destino) for destino in destinos):
        salida.append("Los enlaces solo pueden ir a la página de D'CASA.")
    return salida


def _problemas_de_marca(texto):
    """Las reglas de marca que no se rompen nunca (CLAUDE.md), sobre lo que escribió la persona."""
    salida = []
    propio = _sin_piezas(texto)
    simple = R.normal(propio)
    if R._REMATE.search(simple):
        salida.append('Sin «remate».')
    if _USTED.search(simple):
        salida.append('De tú, no de usted.')
    if _TESTIMONIOS.search(simple):
        salida.append('Sin testimonios ni «nuestros clientes dicen»: no se inventan.')
    if any(R._letra_no_latina(c) for c in propio):
        salida.append('Solo letras del español: hay letras de otro alfabeto.')
    if R._EXCLAMACIONES.search(texto):
        salida.append('Sin «¡¡» ni signos repetidos.')
    sin_siglas = propio
    for sigla in _SIGLAS:
        sin_siglas = sin_siglas.replace(sigla, '')
    if R._GRITO.search(sin_siglas):
        salida.append('Sin palabras en mayúsculas (se lee como un grito).')
    return salida


def problemas(texto, maximo=None, con_campos=False, enlace=None, vacio=False):
    """Lo que no deja guardar un texto libre, en palabras sencillas (lista vacía si está bien).

    ``con_campos``: si ahí se pueden poner datos de la persona (solo en el texto del correo). ``enlace``: la función que
    dice si una dirección es de la web de D'CASA (``None``: ahí no van enlaces). ``vacio``: si puede ir vacío."""
    texto = unicodedata.normalize('NFKC', str(texto or ''))
    if not texto.strip():
        return [] if vacio else ['Está vacío.']
    salida = _problemas_de_forma(texto, con_campos, enlace) + _problemas_de_marca(texto)
    if maximo and len(texto) > maximo:
        salida.append(f'Muy largo: máximo {maximo} letras.')
    return salida


def _en_linea(texto, enlace, valor, estilo_enlace):
    """Una línea a HTML seguro: cada letra escapada; negrita, enlaces de la web y datos de la persona, lo único más."""
    salida, posicion = [], 0
    for pieza in _PIEZA.finditer(texto):
        salida.append(escape(texto[posicion:pieza.start()]))
        posicion = pieza.end()
        if pieza.group('negrita') is not None:
            salida.append(Markup('<strong>%s</strong>') % _en_linea(pieza.group('negrita'), enlace, valor,
                                                                    estilo_enlace))
        elif pieza.group('campo') is not None:
            puesto = valor(pieza.group('campo')) if valor else None
            salida.append(escape(pieza.group(0)) if puesto is None else puesto)
        else:
            # El punto o la coma que cierra la frase no es parte de una dirección suelta.
            destino = pieza.group('destino') or pieza.group('suelta').rstrip(_COLA)
            cola = '' if pieza.group('destino') else pieza.group('suelta')[len(destino):]
            listo = enlace(destino) if enlace else None
            if not listo:
                salida.append(escape(pieza.group(0)))   # no es de la web de D'CASA: queda como texto, sin enlace
                continue
            etiqueta = pieza.group('etiqueta') or destino
            salida.append(Markup('<a href="%s" target="_blank" style="%s">%s</a>') % (listo, estilo_enlace, etiqueta))
            salida.append(escape(cola))
    salida.append(escape(texto[posicion:]))
    return Markup('').join(salida)


def a_html(texto, enlace=None, valor=None, estilo_enlace='color:#1340B1;text-decoration:underline;'):
    """Los párrafos del texto, cada uno como HTML seguro (``Markup``): una línea en blanco separa párrafos y un salto
    de línea es un ``<br/>``.

    ``enlace(dirección)`` devuelve la dirección lista (absoluta, de la web de D'CASA) o ``None``. ``valor(campo)``
    devuelve lo que va en lugar de ``{campo}`` (un texto se escapa; un ``Markup`` va tal cual) o ``None`` si ese dato
    no existe (queda escrito, escapado)."""
    def poner(campo):
        puesto = valor(campo) if valor and campo in CLAVES else None
        return None if puesto is None else (puesto if isinstance(puesto, Markup) else escape(puesto))

    parrafos = []
    for parrafo in _PARRAFOS.split(limpiar(texto)):
        lineas = [_en_linea(linea, enlace, poner, estilo_enlace) for linea in parrafo.split('\n') if linea.strip()]
        if lineas:
            parrafos.append(Markup('<br/>').join(lineas))
    return parrafos


def a_texto(texto, valor=None):
    """El texto con los datos de la persona puestos, sin marcas de negrita ni de enlace (para que Brian lo lea)."""
    def poner(encontrado):
        puesto = valor(encontrado.group(1)) if valor and encontrado.group(1) in CLAVES else None
        return encontrado.group(0) if puesto is None else str(puesto)

    plano = _ENLACE.sub(lambda m: m.group(1), limpiar(texto))
    return _CAMPO.sub(poner, _NEGRITA.sub(lambda m: m.group(1), plano))
