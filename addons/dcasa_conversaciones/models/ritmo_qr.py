"""El ritmo del WhatsApp de seguimiento (QR): reglas puras, sin base de datos (2026-12-14, docs/SEGUIMIENTO_QR.md).

WhatsApp ya bloqueó una vez el número del QR por mandar muchos mensajes juntos, y el «Lote de hoy» de la Zona trae
cientos de clientes. El ritmo frena TODO lo que Odoo manda por ese número: un tope por hora (los últimos 60 minutos), un
tope por día (día de Panamá) con un calentamiento que sube poco a poco, y una espera al azar entre un mensaje y el
siguiente.

Aquí solo están las cuentas (se prueban sin Odoo). Dónde se aplican: ``mensaje_ritmo.py``. Toda cifra viene de los
Ajustes de Juan; 0 = «sin ese límite». Con el interruptor apagado nada de esto se usa.
"""
import math
from datetime import timedelta

UNA_HORA = timedelta(hours=1)
# Un chat «vivo»: el cliente escribió por ese chat en estas últimas horas (su factura, su pago o su cotización no se
# frenan: un freno nunca rompe una venta).
HORAS_CHAT_VIVO = 24
# Más allá de esto el calentamiento ya no importa (y la potencia no se desborda).
MAX_DIAS_DE_CALENTAMIENTO = 3650

# El material que un cliente pidió (factura, pago, comprobante, cotización) se marca con esta llave del contexto al
# crear el mensaje. El valor tiene que ser ESTE objeto: por RPC solo llegan textos y números, así que nadie se salta
# el freno mandando la llave desde afuera.
CLAVE_MATERIAL = 'dcasa_ritmo_material'


class _Material:
    __slots__ = ()

    def __repr__(self):
        return 'MATERIAL'


MATERIAL = _Material()


def con_material(contexto=None):
    """El contexto que marca como material lo que se cree con él."""
    return {**(contexto or {}), CLAVE_MATERIAL: MATERIAL}


def es_material(contexto):
    return (contexto or {}).get(CLAVE_MATERIAL) is MATERIAL


def _redondear(valor):
    """Redondeo de toda la vida (0,5 sube), no el «del banquero» de ``round``."""
    return int(math.floor(valor + 0.5))


def cupo_del_dia(hoy, tope_dia=0, calentar_desde=None, inicio=0, subida_pct=0, maximo=0):
    """Cuántos mensajes pueden salir el día ``hoy`` (``date`` de Panamá), o ``None`` si no hay límite.

    ``min(tope_dia, maximo, round(inicio * (1 + subida_pct/100) ** dias))``, donde ``dias`` son los días desde
    ``calentar_desde`` (0 el mismo día; antes de esa fecha cuenta como el primero). Cada cifra en 0 (o el calentamiento
    sin fecha o sin ``inicio``) es «sin ese límite»."""
    limites = []
    if tope_dia and tope_dia > 0:
        limites.append(int(tope_dia))
    if calentar_desde and inicio and inicio > 0:
        dias = min(max((hoy - calentar_desde).days, 0), MAX_DIAS_DE_CALENTAMIENTO)
        try:
            valor = inicio * (1 + max(subida_pct or 0, 0) / 100.0) ** dias
        except OverflowError:
            valor = math.inf
        if math.isfinite(valor):
            limites.append(max(_redondear(valor), 1))
        if maximo and maximo > 0:
            limites.append(int(maximo))
    return min(limites) if limites else None


def espera_segundos(pausa_min, pausa_max, azar):
    """Los segundos de espera hasta el siguiente mensaje: entre ``pausa_min`` y ``pausa_max`` según ``azar`` (un
    número de 0 a 1 que da quien llama: así se prueba). Sin pausa máxima, la mínima."""
    pausa_min = max(int(pausa_min or 0), 0)
    pausa_max = max(int(pausa_max or 0), pausa_min)
    azar = min(max(float(azar), 0.0), 1.0)
    return pausa_min + (pausa_max - pausa_min) * azar


def siguiente_salida(ultima_salida, pausa_min, pausa_max, azar):
    """Cuándo puede salir el siguiente mensaje si el último salió a ``ultima_salida``."""
    return ultima_salida + timedelta(seconds=espera_segundos(pausa_min, pausa_max, azar))


def cuentas(ahora, salidas, inicio_del_dia):
    """``(salidas de la última hora, ordenadas; cuántas van hoy)``. Una salida de hace justo una hora ya no cuenta."""
    en_hora = sorted(s for s in salidas if s > ahora - UNA_HORA)
    en_dia = sum(1 for s in salidas if s >= inicio_del_dia)
    return en_hora, en_dia


def cuando_sale(ahora, en_hora, en_dia, tope_hora, cupo_dia, proxima, manana):
    """``None`` si un mensaje puede salir ahora; si no, la hora (UTC) desde la que cabe.

    ``en_hora``: las salidas de los últimos 60 minutos (ordenadas); ``en_dia``: cuántas van hoy; ``tope_hora`` (0 = sin
    tope) y ``cupo_dia`` (``None`` = sin tope); ``proxima``: lo más pronto que sale el siguiente por la espera entre
    mensajes (o ``None``); ``manana``: el comienzo del día siguiente de Panamá (UTC)."""
    candidatos = [ahora]
    if proxima and proxima > ahora:
        candidatos.append(proxima)
    if tope_hora and tope_hora > 0 and len(en_hora) >= tope_hora:
        # El lugar se libera cuando la más vieja de las que sobran cumple una hora.
        candidatos.append(en_hora[len(en_hora) - tope_hora] + UNA_HORA + timedelta(seconds=1))
    if cupo_dia is not None and en_dia >= cupo_dia:
        candidatos.append(manana)
    cuando = max(candidatos)
    return None if cuando <= ahora else cuando
