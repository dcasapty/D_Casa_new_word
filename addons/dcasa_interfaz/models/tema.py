"""El tema del panel (claro u oscuro) por horario: las horas y la cuenta de «¿ahora toca noche?».

Decisión del dueño (2026-12-12): «Que el tema dependa del horario: en horas de la noche, oscuro; en horas del día,
claro. Que sea una opción habilitable pero automática por defecto.» Solo el panel del equipo (el que se abre en
``/odoo``): el sitio público, Mi cuenta, /choferes y los correos son siempre claros (no pasan por aquí).

Dos piezas:

* **Las horas de la tienda** (este modelo, una sola fila): de fábrica, oscuro de 6 p. m. a 6 a. m. **hora de Panamá**
  (``America/Panama``, sin horario de verano), sin importar la zona horaria de cada persona. Gerencia y los
  administradores las cambian (Ventas › Configuración › Tema del panel). Un interruptor general apaga el cambio por
  horario para toda la tienda (todos los que estén en «Automático» ven claro).
* **La elección de cada persona** (``res.users.settings.dcasa_tema``, en ``res_users_settings.py``): Automático (de
  fábrica), Claro u Oscuro. La decisión de cada pantalla la toma ``ir.http`` (``ir_http.py``) con estas funciones.

Las funciones de abajo no tocan la base ni el reloj: reciben la hora, así las pruebas simulan el día y la noche sin
depender del reloj de la máquina.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from odoo import api, fields, models
from odoo.exceptions import ValidationError


def _cargar_zona():
    """Panamá (UTC−5, sin horario de verano). Si el sistema no trae la base de zonas horarias (la imagen de producción
    es mínima), un desfase fijo de −5 h: igual que ``dcasa_conversaciones/models/horario.py``. Jamás debe fallar al
    importar: sin este módulo no arranca el panel."""
    try:
        return ZoneInfo('America/Panama')
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return timezone(timedelta(hours=-5), 'America/Panama')


#: Panamá no tiene horario de verano: el cambio cae siempre a la misma hora.
ZONA = _cargar_zona()
DESDE_DE_FABRICA = 18.0   # 6 p. m.
HASTA_DE_FABRICA = 6.0    # 6 a. m.
TEMAS = [
    ('auto', 'Automático (claro de día, oscuro de noche)'),
    ('claro', 'Claro'),
    ('oscuro', 'Oscuro'),
]


def hora_decimal(momento):
    """La hora del día como número (18.5 = 6:30 p. m.)."""
    return momento.hour + momento.minute / 60 + momento.second / 3600 + momento.microsecond / 3_600_000_000


def toca_oscuro(momento, desde, hasta):
    """¿A esta hora (``momento``, en Panamá) el panel es oscuro? ``desde`` es la hora en que empieza la noche y
    ``hasta`` la hora en que termina; si ``desde`` es mayor, la noche cruza la medianoche (18:00 a 06:00). Dos horas
    iguales no son una noche: nunca es oscuro."""
    if desde == hasta:
        return False
    ahora = hora_decimal(momento)
    if desde < hasta:
        return desde <= ahora < hasta
    return ahora >= desde or ahora < hasta


def segundos_para_el_cambio(momento, desde, hasta):
    """Segundos que faltan para la próxima hora de cambio (la de ``desde`` o la de ``hasta``, la que llegue primero).
    Siempre mayor que cero."""
    proximos = []
    for hora in (desde, hasta):
        minutos = round(hora * 60)
        cambio = momento.replace(hour=minutos // 60 % 24, minute=minutos % 60, second=0, microsecond=0)
        if cambio <= momento:
            cambio += timedelta(days=1)
        proximos.append(cambio)
    return max(1, int((min(proximos) - momento).total_seconds()))


def hora_en_letras(hora):
    """18.0 → «6:00 p. m.»; 6.5 → «6:30 a. m.» (para los avisos y la documentación)."""
    minutos = round(hora * 60)
    horas, resto = minutos // 60 % 24, minutos % 60
    sufijo = 'a. m.' if horas < 12 else 'p. m.'
    return f'{horas % 12 or 12}:{resto:02d} {sufijo}'


class DcasaTemaAjuste(models.Model):
    _name = 'dcasa.tema.ajuste'
    _description = 'Tema del panel por horario'

    name = fields.Char(default='Tema del panel', required=True, readonly=True)
    horario_activo = fields.Boolean(
        string='Cambiar el tema por horario',
        help='Encendido: quien tiene su tema en «Automático» ve el panel oscuro entre las horas de abajo y claro el '
             'resto del día. Apagado: todos los que están en «Automático» ven el panel claro (quien escogió Claro u '
             'Oscuro lo conserva). El sitio de la tienda, Mi cuenta y los correos son siempre claros.')
    desde = fields.Float(
        string='El panel se pone oscuro a las', default=DESDE_DE_FABRICA, required=True,
        help='Hora de Panamá en que empieza la noche (de fábrica, 6:00 p. m.).')
    hasta = fields.Float(
        string='y vuelve a claro a las', default=HASTA_DE_FABRICA, required=True,
        help='Hora de Panamá en que termina la noche (de fábrica, 6:00 a. m.).')

    _horas_dentro_del_dia = models.Constraint(
        'CHECK(desde >= 0 AND desde < 24 AND hasta >= 0 AND hasta < 24)',
        'Las horas van entre las 0:00 y las 23:59.')

    @api.constrains('desde', 'hasta')
    def _check_horas_distintas(self):
        for fila in self:
            if round(fila.desde * 60) == round(fila.hasta * 60):
                raise ValidationError(self.env._(
                    'La hora en que el panel se pone oscuro y la hora en que vuelve a claro no pueden ser la misma.'))

    @api.model
    def _dcasa_vigente(self):
        """``(activo, desde, hasta)`` de la tienda. Sin la fila (la borraron) vale lo de fábrica, apagado."""
        fila = self.sudo().search([], limit=1)
        if not fila:
            return False, DESDE_DE_FABRICA, HASTA_DE_FABRICA
        return fila.horario_activo, fila.desde, fila.hasta

    @api.model
    def _dcasa_ahora(self):
        """La hora de Panamá en este instante (un solo lugar para el reloj; las pruebas lo cambian aquí)."""
        return datetime.now(ZONA)
