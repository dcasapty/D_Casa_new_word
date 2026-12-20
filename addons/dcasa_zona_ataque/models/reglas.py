"""Reglas FIJAS de la Zona de Ataque: funciones PURAS (sin base de datos, sin reloj, sin IA).

Todo lo que decide Sofía (a quién pasar, a quién descartar), el orden de la cola y la firma de los mensajes sale de aquí
y de hechos que Odoo ya sabe. Se prueba entero y se puede explicar a la dueña. Ver ``docs/ZONA_DE_ATAQUE.md``.

NINGUNA CIFRA DE NEGOCIO ESTÁ AQUÍ. Los pesos del orden de la cola valen 1.0 y 1.0 de fábrica (constantes del algoritmo)
y la dueña los cambia en Ajustes; las palabras de «intención de compra» iniciales viven en ``data/za.json``.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D

# Quién puede leer los campos de la Zona que cuelgan de modelos de ventas (oportunidad, venta, chat, mensaje): la
# vendedora no.
GRUPOS_DE_LA_ZONA = ('dcasa_zona_ataque.group_za_persona,dcasa_zona_ataque.group_za_agente,'
                     'sales_team.group_sale_manager,base.group_system')
ZA_JSON = Path(__file__).resolve().parent.parent / 'data' / 'za.json'

ETAPAS = [
    ('nuevo', 'Nuevo'), ('contactado', 'Contactado'), ('respondio', 'Respondió'), ('cotizado', 'Cotizado'),
    ('cerrado', 'Cerrado'), ('perdido', 'Perdido'),
]
ETAPAS_ABIERTAS = ('nuevo', 'contactado', 'respondio', 'cotizado')
ETAPAS_FINALES = ('cerrado', 'perdido')
ORDEN_DE_ETAPA = {clave: i for i, (clave, _nombre) in enumerate(ETAPAS)}

MOTIVOS_DE_INGRESO = [
    ('cotizacion', 'Cotización sin pagar'),
    ('caliente', 'Preguntó y no cerró'),
    ('apartado', 'Apartado o carrito sin completar'),
    ('sin_seguimiento', 'Nadie le dio seguimiento'),
    ('intencion', 'Mostró intención de compra'),
    ('propio', 'Cliente propio de la Zona'),
]
# Los motivos de «Perdido» son los mismos en la Zona y en Conversaciones (el desenlace, 2026-12-19): viven en
# ``dcasa_conversaciones/models/desenlace_reglas.py``.
MOTIVOS_DE_PERDIDA = D.MOTIVOS_DE_PERDIDA
INGRESO_POR = [('sofia', 'Sofía'), ('gerencia', 'Gerencia'), ('persona', 'La persona de la Zona')]
ORIGENES = [('sofia', 'Lo pasó Sofía'), ('propio', 'Lo consiguió la Zona por su cuenta')]
# Quién tiene el chat ahora. «espera» = nadie lo ha tomado o espera a una persona (Juan en modo Zona contesta solo).
ATIENDE = [('espera', 'Espera'), ('agente', 'Agente de IA'), ('persona', 'Persona'), ('juan', 'El asistente (Juan)')]
# Los motivos con que un agente de IA descarta a un cliente SIN pedir permiso (la dueña, 2026-12-10: «para descartar
# me pide el permiso de una persona cada vez y no puedo limpiar la cola»): los que el cliente mismo dice. Hace falta
# además una nota con lo que dijo, y no más de MAX_DESCARTES_SOLOS_POR_HORA por agente: un cliente que escribe algo
# raro no puede vaciar la cola. Los demás motivos (duplicado, número equivocado, otro) los sigue confirmando una
# persona.
MOTIVOS_CLAROS_PARA_DESCARTAR = ('no_le_interesa', 'compro_en_otro_lado')
MAX_DESCARTES_SOLOS_POR_HORA = 10
FILTROS_DE_LA_COLA = ('mios', 'por_escribir', 'todos', 'respondieron', 'ya_escritos', 'cotizacion', 'calientes',
                      'apartados', 'sin_seguimiento', 'esperan_persona', 'libres', 'ventana_abierta', 'ventana_cerrada')
# Cuántas horas se espera la respuesta de un cliente al que ya se le escribió por el QR antes de poder hacerle el primer
# seguimiento (y de volver a ponerlo entre «Por escribir»). La dueña (2026-12-10): «esperar 30 días es mucho para
# vender»; el primer seguimiento a los 2 días y el segundo a los 3 días del primero. Los Ajustes de la Zona (horas de
# los seguimientos) mandan si tienen un número.
HORAS_DEL_PRIMER_SEGUIMIENTO = 48
HORAS_DEL_SEGUNDO_SEGUIMIENTO = 72
HORAS_ESPERANDO_RESPUESTA = HORAS_DEL_PRIMER_SEGUIMIENTO

EVENTOS = [
    ('ingreso', 'Entró a la Zona'), ('descarte', 'Se descartó'), ('primer_mensaje', 'Primer mensaje'),
    ('mensaje', 'Mensaje enviado'), ('programado', 'Mensaje programado'), ('respuesta', 'El cliente contestó'),
    ('tomar', 'Tomó el chat'), ('devolver', 'Devolvió el chat'), ('traspaso', 'Pasó a una persona'),
    ('volvio_oficial', 'Volvió por el WhatsApp oficial'), ('etapa', 'Cambió de etapa'),
    ('pausa', 'Se pausó la Zona'), ('reanuda', 'Se reanudó la Zona'), ('bloqueo', 'Un freno no dejó enviar'),
    ('venta', 'Venta'), ('resultado', 'Resultado'), ('asignacion', 'Se asignó a una persona'),
    ('cierre', 'Se cerró el caso'), ('nota', 'Nota'),
    ('rafaga', 'Mensaje de la ráfaga'), ('masivo', 'Envío masivo'),
]
CANALES_DE_EVENTO = [('mcp', 'MCP (agente)'), ('pantalla', 'Pantalla'), ('sofia', 'Sofía'), ('sistema', 'Sistema'),
                     ('juan', 'Juan')]
HITOS = [
    ('llego_juan', 'Llegó por Juan'), ('paso_vendedora', 'Pasó a una vendedora'),
    ('vencio_ventana', 'Venció la ventana de 24 horas'), ('entro_zona', 'Entró a la Zona'),
    ('zona_escribio', 'La Zona le escribió'), ('compro', 'Compró'),
    ('consiguio_propio', 'La Zona lo consiguió por su cuenta'),
]

# Constantes del ALGORITMO (no son cifras de negocio).
INTERES_POR_TEMPERATURA = {'1': 1 / 3, '2': 2 / 3, '3': 1.0}
MAX_SALTO_DE_LATIDO = 120      # segundos entre dos latidos seguidos de la pantalla; más que eso no cuenta
DIAS_DE_MENSAJES_PARA_INTENCION = 30
MAX_MENSAJES_PARA_INTENCION = 60
VENTANA_DE_META_HORAS = 24

_ANUNCIO = re.compile(r'anunci|\bads?\b|\bpaid\b|\bcpc\b|publicidad|campa[nñ]a', re.IGNORECASE)


@lru_cache(maxsize=1)
def cargar_za():
    """``data/za.json`` (versionado en git: las palabras iniciales y los motivos; nunca cifras de negocio)."""
    with open(ZA_JSON, encoding='utf-8') as archivo:
        return json.load(archivo)


def normalizar(texto):
    """Minúsculas, sin tildes y con los espacios en uno: así «¿Cuánto CUESTA?» encuentra «cuanto cuesta»."""
    texto = unicodedata.normalize('NFKD', str(texto or '').casefold())
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r'[^\w$]+', ' ', texto)
    return ' '.join(texto.split())


def _como_palabra(frase):
    return re.compile(r'(?<!\w)' + r'\s+'.join(re.escape(p) for p in normalizar(frase).split()) + r'(?!\w)')


def senales_de_intencion(extra=''):
    """``[(clave, titulo, [regex…])]``: las de ``za.json`` y, además, las que la dueña agregó en Ajustes (una por línea,
    van en una señal aparte llamada «otras»)."""
    senales = []
    for senal in cargar_za()['senales_de_intencion']:
        patrones = [_como_palabra(p) for p in senal.get('palabras', ()) if normalizar(p)]
        for expresion in senal.get('expresiones', ()):
            try:
                patrones.append(re.compile(expresion))
            except re.error:   # una expresión mal escrita no tumba la revisión
                continue
        senales.append((senal['clave'], senal['titulo'], patrones))
    propias = [_como_palabra(linea) for linea in (extra or '').splitlines() if normalizar(linea)]
    if propias:
        senales.append(('otras', 'Dijo algo que Gerencia marcó como intención de compra', propias))
    return senales


def senales_en(textos, extra=''):
    """Las señales de intención de compra que aparecen en los ``textos`` del cliente: ``[(clave, titulo)]`` sin repetir,
    en el orden de ``za.json``. Solo mira lo que escribió el cliente (nunca lo que le escribimos)."""
    unido = ' \n '.join(normalizar(t) for t in textos if t)
    if not unido.strip():
        return []
    # la normalización quita la puntuación; las expresiones con números y letras siguen funcionando igual
    return [(clave, titulo) for clave, titulo, patrones in senales_de_intencion(extra)
            if any(p.search(unido) for p in patrones)]


def es_de_anuncios(*nombres):
    """¿Vino de un anuncio? Por el nombre de su campaña, fuente o medio (lo que Odoo guarda en la oportunidad)."""
    return any(_ANUNCIO.search(str(n or '')) for n in nombres)


def primer_nombre(nombre):
    """«Hillary Gómez» → «Hillary» (vacío si no hay nombre)."""
    palabras = str(nombre or '').split()
    return palabras[0] if palabras else ''


_PARTES_DE_UN_NOMBRE = re.compile(r'[\s(),.;:/\\]+')
# El usuario de un agente de IA se llama «<Nombre>-<Agente>» («Hillary-Hark»): lo de antes del guion es el nombre de
# pila.
_PARTES_DE_UN_AGENTE = re.compile(r'[\s(),.;:/\\_-]+')


def nombre_de_pila(nombre, es_agente=False):
    """El nombre de pila con el que firma un usuario de la Zona: «Pamela Zona» → «Pamela»; «hillary medina (Avalon)» →
    «Hillary» (si viene todo en minúscula o en mayúscula se escribe bien; uno mixto, como «McDonald», se respeta).
    ``es_agente``: el usuario de un agente de IA, «Hillary-Hark» → «Hillary». Una persona con nombre compuesto con guion
    («Ana-María») lo conserva. Vacío si no hay ni una letra."""
    partes = (_PARTES_DE_UN_AGENTE if es_agente else _PARTES_DE_UN_NOMBRE).split(str(nombre or '').strip())
    primera = next((parte for parte in partes if any(letra.isalpha() for letra in parte)), '')
    return primera.capitalize() if primera.islower() or primera.isupper() else primera


def es_firma_de_asistente(nombre, firmas):
    """¿Este nombre es de uno de los asistentes de IA del chat interno («Claude», «Grok», «Claude Duet», «Stacy»…)?
    Sin mayúsculas ni tildes («CLAUDE», «Cláude»). Esos asistentes firman SOLO el chat interno: ante el cliente la
    Zona nunca firma con su nombre (decisión de la dueña, 2026-12-11). ``firmas``: las del chat interno
    (``brian.herramientas._firmas_del_chat_interno``). Sin nombre, no."""
    buscado = normalizar(nombre)
    return bool(buscado) and any(buscado == normalizar(firma) for firma in firmas or ())


def firma(nombre_de_la_vendedora, por_defecto):
    """Con quién firma la Zona: el primer nombre de la vendedora original; sin ella, «el equipo de D'CASA»."""
    return primer_nombre(nombre_de_la_vendedora) or por_defecto


def mascara_de_celular(celular):
    """Para quien no necesita el número completo (un agente): «+507 6026-1919» → «+507 ••••-1919»."""
    texto = str(celular or '')
    digitos = re.sub(r'\D', '', texto)
    if len(digitos) < 4:
        return '••••' if digitos else ''
    return f'••••{digitos[-4:]}'


# ---------------------------------------------------------------------------
# A quién pasa Sofía
# ---------------------------------------------------------------------------

PASAR, DESCARTAR, ESPERAR = 'pasar', 'descartar', 'esperar'


def decidir_pase(*, ventana_abierta, tiene_apartado, tiene_cotizacion, temperatura, de_anuncios, senales,
                 vendedora_atiende, dias_sin_escribir_la_vendedora, dias_para_pasar):
    """``(decisión, motivo_de_ingreso, por_qué)``: qué hace Sofía con un cliente del WhatsApp oficial.

    * ``ESPERAR``: todavía no (la ventana de 24 horas sigue abierta, o una vendedora lo atiende). No queda nada escrito.
    * ``DESCARTAR``: frío o de anuncios sin intención de compra: no pasa; queda en el historial de Sofía.
    * ``PASAR``: pasa a la Zona, con su motivo (apartado, cotización, preguntó y no cerró, intención).

    ``vendedora_atiende``: una vendedora tiene el chat. Solo deja de contar si ``dias_para_pasar`` (ajuste, vacío =
    nunca)
    y ``dias_sin_escribir_la_vendedora`` (cuántos días lleva sin escribirle; ``None`` = nunca le escribió) llegan a ese
    número."""
    if ventana_abierta:
        return ESPERAR, '', 'Todavía se le puede contestar por el WhatsApp oficial (no pasaron 24 horas).'
    if vendedora_atiende:
        suelta = bool(dias_para_pasar) and (dias_sin_escribir_la_vendedora is None
                                            or dias_sin_escribir_la_vendedora >= dias_para_pasar)
        if not suelta:
            return ESPERAR, '', 'Una vendedora lo atiende.'
    if tiene_apartado:
        return PASAR, 'apartado', 'Tiene un apartado o carrito sin completar.'
    if tiene_cotizacion:
        return PASAR, 'cotizacion', 'Tiene una cotización sin pagar.'
    frio = temperatura in (None, False, '', '1')
    if frio or de_anuncios:
        if senales:
            return PASAR, 'intencion', 'Mostró intención de compra: ' + ', '.join(t.lower() for _c, t in senales) + '.'
        return DESCARTAR, '', ('Es un cliente frío o de anuncios y no mostró intención de compra '
                               '(no pidió precio, envío, medidas, fotos ni dijo cuándo compra).')
    return PASAR, 'caliente', 'Preguntó y no cerró.'


# ---------------------------------------------------------------------------
# El orden de la cola
# ---------------------------------------------------------------------------

def interes_de(temperatura):
    """Qué tan interesado está, de 0 a 1, por la temperatura del CRM (frío 1/3, tibio 2/3, caliente 1)."""
    return INTERES_POR_TEMPERATURA.get(temperatura or '1', INTERES_POR_TEMPERATURA['1'])


# La cotización que vence hoy o mañana es una señal explícita de orden (pedido de la dueña, 2026-12-11): quien la
# tiene no puede esperar a que se le acabe el tiempo. Un día y no más: «hoy» y «mañana».
DIAS_POR_VENCER = 1
VENCE_HOY, VENCE_MANANA = 'hoy', 'manana'
# De cuánto es el escalón de fábrica (Ajustes de la Zona › peso_vence_pronto): la misma escala de los otros dos pesos
# (1.0). Es un peso relativo del algoritmo, no una cifra de negocio; la dueña lo cambia (0 = apagado).
PESO_VENCE_PRONTO_DE_FABRICA = 1.0
MAX_PESO_VENCE_PRONTO = 10.0


def vence_pronto(validez, hoy):
    """``'hoy'``, ``'manana'`` o ``''``: cuándo vence una cotización con fecha ``validez`` (``date``) mirada el día
    ``hoy`` (``date``, de Panamá). Sin fecha de validez, o ya vencida, o que vence más tarde que mañana: ``''``."""
    if not validez or not hoy:
        return ''
    dias = (validez - hoy).days
    if dias == 0:
        return VENCE_HOY
    if 0 < dias <= DIAS_POR_VENCER:
        return VENCE_MANANA
    return ''


def puntuaciones(filas, peso_valor=1.0, peso_interes=1.0, peso_vence_pronto=0.0):
    """La puntuación de cada caso: ``{id: puntos}``. Mezcla (1) cuánto vale lo cotizado o el carrito y cuántas piezas
    son, (2) el interés y (3) si la cotización vence hoy o mañana. Lo cotizado y lo pedido se miden contra lo más
    alto de la misma lista (0 a 1), así que los pesos son relativos y la puntuación no depende de cifras de negocio.

    ``filas``: ``[{'id', 'valor', 'cantidad', 'temperatura', 'vence_pronto'}]`` (``valor`` en dólares, ``cantidad`` en
    piezas, ``vence_pronto`` verdadero si la cotización vence hoy o mañana: ver :func:`vence_pronto`). Con
    ``peso_vence_pronto`` en cero (el valor por omisión de esta función) esa señal no cuenta.

    El escalón de «vence pronto» solo reordena DENTRO de lo que ya manda la cola: quien acaba de contestar va primero y
    a quien ya se le escribió y espera, al final, pase lo que pase con la puntuación (``caso_api.za_cola``)."""
    valor_max = max((f.get('valor') or 0.0 for f in filas), default=0.0)
    cantidad_max = max((f.get('cantidad') or 0.0 for f in filas), default=0.0)
    salida = {}
    for fila in filas:
        partes = []
        if valor_max > 0:
            partes.append((fila.get('valor') or 0.0) / valor_max)
        if cantidad_max > 0:
            partes.append((fila.get('cantidad') or 0.0) / cantidad_max)
        valor = sum(partes) / len(partes) if partes else 0.0
        escalon = peso_vence_pronto if fila.get('vence_pronto') else 0.0
        salida[fila['id']] = round(peso_valor * valor + peso_interes * interes_de(fila.get('temperatura')) + escalon, 4)
    return salida


def pesos_validos(peso_valor, peso_interes):
    """Los pesos son números de cero para arriba y no pueden ser los dos cero (la cola quedaría sin orden)."""
    return peso_valor >= 0 and peso_interes >= 0 and (peso_valor > 0 or peso_interes > 0)


# Los marcadores que el modo Zona de ``/odoo/sugerir`` deja donde Juan no sabe un dato («[CONFIRMAR: precio]»): un texto
# que todavía los trae NO es un mensaje, es un borrador a medias. Igual «[número]» y «[correo]»: son los datos que se le
# tapan al agente cuando LEE un chat; si los copia en lo que escribe, el cliente recibiría un enlace o un dato roto
# («cama-full-beige-[número]», 2026-12-10).
_MARCADOR_SIN_COMPLETAR = re.compile(r'\[\s*confirmar[^\]\n]{0,80}\]?|\[\s*(?:n[úu]mero|correo)\s*\]', re.IGNORECASE)


def marcadores_sin_completar(texto):
    """Los marcadores ``[CONFIRMAR…]`` que quedan en un texto (sin repetir, en orden); vacío si no hay ninguno."""
    vistos = []
    for encontrado in _MARCADOR_SIN_COMPLETAR.findall(texto or ''):
        marcador = ' '.join(encontrado.split())
        if marcador not in vistos:
            vistos.append(marcador)
    return vistos
