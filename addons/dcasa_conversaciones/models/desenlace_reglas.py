"""El desenlace de un cliente: en qué quedó (decisión del dueño, 2026-12-19). Funciones PURAS: sin base de datos.

El mismo vocabulario en la Zona de Ataque (``dcasa.za.caso``) y en Conversaciones (``dcasa.conversacion``):

* **✅ Compró**: lo pone el sistema solo cuando el cliente tiene una venta confirmada con pago recibido (la misma
  definición de «pago recibido» de la tienda: ``website_dcasa/models/pago_web.py``); una persona puede marcarlo a mano
  con una nota (cuando ya pagó y el sistema todavía no lo ve). Un agente de IA nunca lo marca a mano.
* **🚚 En entrega** / **📦 Entregado**: no se marcan; salen de las salidas de bodega de la venta con que compró.
* **❌ Perdido**: con su motivo (no le interesa · compró en otro lado · número equivocado · duplicado · otro).
* **⏰ Volver a escribir el…**: se esconde de la lista de siempre hasta ese día; vuelve solo ese día o antes, si el
  cliente escribe.

La línea de ayuda de cada caso y conversación: «¿Ya compró? No hagas nada, se cierra solo · ¿No quiere? Toca ⋯ ›
Perdido».
"""
from datetime import datetime, time, timedelta

import pytz

COMPRO, PERDIDO, VOLVER = 'compro', 'perdido', 'volver'
EN_ENTREGA, ENTREGADO = 'en_entrega', 'entregado'
DESENLACES = [(COMPRO, 'Compró'), (PERDIDO, 'Perdió interés'), (VOLVER, 'Volver a escribir')]
# Los motivos de «Perdido» (los mismos de «Descartar» de la Zona, que los toma de aquí).
MOTIVOS_DE_PERDIDA = [
    ('no_le_interesa', 'No le interesa'), ('compro_en_otro_lado', 'Compró en otro lado'),
    ('numero_equivocado', 'Número equivocado'), ('duplicado', 'Duplicado'), ('otro', 'Otro'),
]
# Quién vendió, cuando compró: la Zona (la venta la cerró la Zona), una vendedora (la de la venta) o la tienda web.
VENDIO_POR = [('zona', 'La Zona'), ('vendedora', 'Una vendedora'), ('web', 'La tienda web')]
ICONOS = {COMPRO: '✅', PERDIDO: '❌', VOLVER: '⏰', EN_ENTREGA: '🚚', ENTREGADO: '📦'}
NOMBRES = {COMPRO: 'Compró', PERDIDO: 'Perdió interés', VOLVER: 'Volver a escribir', EN_ENTREGA: 'En entrega',
           ENTREGADO: 'Entregado'}
AYUDA = '¿Ya compró? No hagas nada, se cierra solo · ¿No quiere? Toca ⋯ › Perdió interés'
# Hasta cuándo se puede dejar «Volver a escribir» (un año): una fecha más lejana es un error de dedo.
DIAS_MAXIMOS_PARA_VOLVER = 366
# La hora del día (Panamá) a la que vuelve un cliente que se dejó «para el día tal»: el comienzo de la mañana.
HORA_DE_VOLVER = time(8, 0)
# Una compra es del «episodio» de una conversación si el cliente le escribió en los 30 días antes de comprar (los
# mismos 30 días de la regla con que la Zona mide sus ventas, docs/ZONA_DE_ATAQUE.md).
DIAS_DEL_EPISODIO = 30
ESTADOS_DE_SALIDA_TERMINADOS = ('done', 'cancel')
ZONA_PANAMA = pytz.timezone('America/Panama')


def estado_de_entrega(estados):
    """De los estados de las salidas de bodega de una venta: ``entregado`` si todas las que no se cancelaron se
    validaron, ``en_entrega`` si alguna falta, ``None`` si no tiene salidas (o todas se cancelaron)."""
    vivos = [estado for estado in estados if estado != 'cancel']
    if not vivos:
        return None
    return ENTREGADO if all(estado == 'done' for estado in vivos) else EN_ENTREGA


def quien_vendio(es_web, la_cerro_la_zona):
    """``web`` · ``zona`` · ``vendedora``: de dónde salió la venta con que compró (solo para mostrarlo; la atribución
    y las comisiones tienen sus propias reglas y esto no las toca)."""
    if es_web:
        return 'web'
    return 'zona' if la_cerro_la_zona else 'vendedora'


def leer_fecha_de_volver(valor, ahora):
    """``'AAAA-MM-DD'`` o ``'AAAA-MM-DDTHH:MM'`` (hora de Panamá) → el momento en UTC sin zona (como guarda Odoo).

    Un día solo vuelve a las 8:00 a. m. de Panamá. Tiene que ser después de ``ahora`` y no más de un año adelante.
    Devuelve ``(momento, error)``: uno de los dos vacío."""
    texto = str(valor or '').strip()
    if not texto:
        return None, 'Dime el día en que hay que volver a escribirle.'
    try:
        if len(texto) <= 10:
            local = datetime.combine(datetime.strptime(texto, '%Y-%m-%d').date(), HORA_DE_VOLVER)
        else:
            local = datetime.strptime(texto[:16].replace(' ', 'T'), '%Y-%m-%dT%H:%M')
    except ValueError:
        return None, 'Esa fecha no se entiende: usa AAAA-MM-DD (por ejemplo 2027-01-15).'
    momento = ZONA_PANAMA.localize(local).astimezone(pytz.utc).replace(tzinfo=None)
    if momento <= ahora:
        return None, 'Esa fecha ya pasó: elige un día que venga.'
    if momento > ahora + timedelta(days=DIAS_MAXIMOS_PARA_VOLVER):
        return None, 'Elige una fecha dentro del próximo año.'
    return momento, None


def texto_de_fecha(momento):
    """«15/01/2027» (el día de Panamá) de un momento en UTC sin zona."""
    if not momento:
        return ''
    return pytz.utc.localize(momento).astimezone(ZONA_PANAMA).strftime('%d/%m/%Y')


def etiqueta(desenlace, entrega=None, volver_el=None, ahora=None):
    """El texto corto con su ícono: «✅ Compró», «🚚 En entrega», «📦 Entregado», «❌ Perdido», «⏰ Volver a escribir
    el 15/01/2027» o, si ese día ya llegó, «⏰ Toca escribirle». Vacío sin desenlace."""
    if desenlace == COMPRO and entrega in (EN_ENTREGA, ENTREGADO):
        return f'{ICONOS[entrega]} {NOMBRES[entrega]}'
    if desenlace == VOLVER:
        if volver_el and ahora and volver_el <= ahora:
            return f'{ICONOS[VOLVER]} Toca escribirle'
        return f'{ICONOS[VOLVER]} Volver a escribir el {texto_de_fecha(volver_el)}'.rstrip()
    if desenlace in NOMBRES:
        return f'{ICONOS[desenlace]} {NOMBRES[desenlace]}'
    return ''


def dormido(desenlace, volver_el, ahora):
    """¿Se esconde de la lista de siempre? Solo «Volver a escribir» con su día todavía por llegar."""
    return desenlace == VOLVER and bool(volver_el) and volver_el > ahora
