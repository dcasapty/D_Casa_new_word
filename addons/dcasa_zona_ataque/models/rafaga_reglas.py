"""Reglas PURAS de la ráfaga y del envío masivo (sin base de datos, sin reloj propio): la hora de Panamá y el reparto de
los envíos por hora.

La dueña decidió un límite POR HORA para la ráfaga y para el envío masivo (``dcasa.za.ajustes.rafaga_por_hora``,
vacío de fábrica). Aquí no hay cifras de negocio: el límite llega de los Ajustes. «20 clientes seguidos» es la medida
de una tanda de la ráfaga (decisión de la dueña, docs/ZONA_DE_ATAQUE.md).

La hora es la del reloj de Panamá (de 10:00 a 10:59, de 11:00 a 11:59…): el límite se cuenta por cada una. Dentro de la
hora los mensajes se reparten parejo (con un límite de 20 por hora, uno cada 3 minutos) y no todos a la vez.
"""
import math
from datetime import timedelta

from odoo.addons.dcasa_conversaciones.models import horario as H

CLIENTES_POR_TANDA = 20
TONO_SUAVE, TONO_MEDIO, TONO_DIRECTO, TONO_PROPIO = 'suave', 'medio', 'directo', 'propio'
TONOS = (TONO_SUAVE, TONO_MEDIO, TONO_DIRECTO)
# «propio»: la persona escribió o editó el texto ella misma.
TONOS_VALIDOS = (*TONOS, TONO_PROPIO)
# El servidor (``enviar_respuesta``) pide que lo programado sea al menos 1 minuto en el futuro y como mucho 30 días.
MARGEN = timedelta(minutes=2)
MAX_DIAS_ADELANTE = 29
MAX_HORAS_ADELANTE = MAX_DIAS_ADELANTE * 24


def inicio_de_la_hora(utc, horario):
    """El comienzo (UTC) de la hora del reloj de Panamá en la que cae ``utc``: las 10:37 de Panamá → las 10:00."""
    local = H.a_local(utc, horario)
    return H.a_utc(local.replace(minute=0, second=0, microsecond=0))


def _minuto(posicion, limite):
    """El minuto de la hora (0 a 59) en que sale el mensaje número ``posicion`` (desde 0) de ``limite`` por hora."""
    return min(59, math.ceil(posicion * 60 / limite))


def _hacia_arriba_al_minuto(momento):
    if momento.second or momento.microsecond:
        return momento.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return momento


def plan_de_salidas(cantidad, ahora, limite, usados, horario, solo_horario_laboral=True):
    """Cuándo sale cada uno de ``cantidad`` mensajes, respetando ``limite`` por hora de Panamá.

    ``usados``: ``{inicio_de_la_hora_utc: cuántos ya salieron o están reservados en esa hora}`` (los de la ráfaga y
    los de otros envíos masivos). Devuelve ``[(inicio_de_la_hora_utc, cuándo)]`` con TANTOS como quepan (puede ser
    menos que ``cantidad``): ``cuándo`` es ``None`` para el que sale ahora mismo (solo el primero y solo si su lugar
    de esta hora ya llegó) y, para los demás, la hora (UTC) a la que queda programado. Con ``solo_horario_laboral``
    (lo que usa el envío masivo) las horas fuera del horario laboral no se usan: el resto sale cuando abre.
    """
    salidas = []
    if cantidad <= 0 or limite <= 0:
        return salidas
    hora_actual = inicio_de_la_hora(ahora, horario)
    hora = hora_actual
    for _ in range(MAX_HORAS_ADELANTE):
        if len(salidas) >= cantidad:
            break
        siguiente = hora + timedelta(hours=1)
        if solo_horario_laboral and not H.dentro_de_horario(max(hora, ahora), horario):
            hora = siguiente
            continue
        for posicion in range(usados.get(hora, 0), limite):
            if len(salidas) >= cantidad:
                break
            momento = hora + timedelta(minutes=_minuto(posicion, limite))
            if momento + timedelta(minutes=1) <= ahora:
                continue   # ese lugar de la hora ya pasó
            if hora == hora_actual and not salidas and momento <= ahora:
                salidas.append((hora, None))   # el primero sale ya (si le toca su lugar de la hora; si no, a su minuto)
                continue
            cuando = _hacia_arriba_al_minuto(max(momento, ahora + MARGEN))
            if cuando >= siguiente:
                break      # no cabe más en esta hora
            salidas.append((hora, cuando))
        hora = siguiente
    return salidas


def cuando_abre(ahora, horario, limite, usados):
    """Cuándo vuelve a haber lugar (UTC): el comienzo de la próxima hora con lugar; ``None`` si ya hay lugar ahora."""
    hora = inicio_de_la_hora(ahora, horario)
    if usados.get(hora, 0) < limite:
        return None
    for _ in range(MAX_HORAS_ADELANTE):
        hora += timedelta(hours=1)
        if usados.get(hora, 0) < limite:
            return hora
    return None
