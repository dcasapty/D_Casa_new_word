"""El aviso de «caso caliente sin atender» por Telegram (pedido del dueño, 2026-12-15; interruptor en
``ajustes_avisos.py``).

La alerta de «caso sin atender» (``caso_alerta.py``) avisa a las 24 horas y una sola vez por caso; un cliente CALIENTE
(la temperatura de su oportunidad) no puede esperar tanto. Este aviso mira lo mismo («nadie hizo nada con el caso»,
``_za_desde_cuando_sin_atender``) con menos horas (``horas_caliente_sin_atender``, 3 de fábrica como propuesta) y solo
para los calientes:

* a la persona del caso (o, si no es una persona de verdad, a la primera de la Zona), solo por Telegram;
* una vez por cada rato sin atender: si la persona hace algo y después lo vuelve a dejar quieto, puede volver a avisar;
  si no hace nada, no se repite;
* no avisa lo que ya estaba atrasado cuando se encendió (``PARAMETRO_DESDE``) ni lo de más de ``VENTANA_HORAS``;
* solo en el horario laboral de Juan y con la Zona sin pausar; un solo mensaje por persona y por corrida;
* nunca le escribe a un cliente y nunca hace fallar el cron.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models.crm_reglas import CALIENTE

from .mcp_za import nombre_sin_celular

_logger = logging.getLogger(__name__)

PARAMETRO_DESDE = 'dcasa_zona_ataque.aviso_caliente_desde'
VENTANA_HORAS = 48
MAX_CASOS_A_REVISAR = 1000
MAX_EN_LA_LISTA = 8


class ZaCasoCaliente(models.Model):
    _inherit = 'dcasa.za.caso'

    alerta_caliente_en = fields.Datetime(
        'Aviso de «caliente sin atender» el', readonly=True, copy=False,
        help='Cuándo se le avisó por Telegram a la persona de que este caso caliente llevaba demasiado sin atender. '
             'No se repite mientras la persona no vuelva a hacer algo con el caso.')

    @api.model
    def _cron_alerta_caliente(self):
        """Cada 15 minutos, solo en el horario laboral de Juan. Nunca falla. Devuelve cuántos casos avisó."""
        try:
            with self.env.cr.savepoint():
                ahora = fields.Datetime.now()
                if not H.dentro_de_horario(ahora, self.env['dcasa.juan.ajustes'].obtener().horario()):
                    return 0
                return self._za_alertar_calientes(ahora)
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo revisar el aviso de casos calientes.', exc_info=True)
            return 0

    @api.private
    @api.model
    def _za_alertar_calientes(self, ahora=None):
        """Avisa por Telegram a la persona de cada caso caliente que ya cumplió las horas de los Ajustes sin que nadie
        hiciera nada. Devuelve cuántos casos avisó."""
        za = self.env['dcasa.za.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        Parametro = self.env['ir.config_parameter'].sudo()
        if not za.aviso_caliente or za.pausada:
            # Apagado o en pausa: el reloj se corre a ahora (al volver no llega de golpe lo de antes).
            Parametro.set_param(PARAMETRO_DESDE, fields.Datetime.to_string(ahora))
            return 0
        valor = Parametro.get_param(PARAMETRO_DESDE)
        desde = fields.Datetime.to_datetime(valor) if valor else None
        if not desde:
            Parametro.set_param(PARAMETRO_DESDE, fields.Datetime.to_string(ahora))
            desde = ahora
        desde = max(desde, ahora - timedelta(hours=VENTANA_HORAS))
        horas = za.horas_caliente_sin_atender
        umbral = ahora - timedelta(hours=horas)
        candidatos = self.sudo().search([
            ('abierto', '=', True), ('persona_id', '!=', False), ('lead_id.dcasa_temperatura', '=', CALIENTE),
            ('pasado_en', '<=', umbral)], limit=MAX_CASOS_A_REVISAR)
        referencias = candidatos._za_desde_cuando_sin_atender()
        listos = sorted(
            (caso for caso in candidatos
             if referencias[caso.id] <= umbral and referencias[caso.id] + timedelta(hours=horas) >= desde
             and (not caso.alerta_caliente_en or caso.alerta_caliente_en < referencias[caso.id])),
            key=lambda caso: (referencias[caso.id], caso.id))
        por_persona = {}
        for caso in listos:
            persona = caso._za_persona_para_tareas()
            if persona:
                por_persona.setdefault(persona, []).append(caso)
        avisados = 0
        for persona, casos in por_persona.items():
            # Primero se marca: una vez por rato sin atender aunque Telegram falle.
            self.browse([caso.id for caso in casos]).sudo().write({'alerta_caliente_en': ahora})
            try:
                with self.env.cr.savepoint():
                    self._za_avisar_a(persona, self._za_texto_caliente(casos, horas, referencias, ahora))
            except Exception:   # noqa: BLE001
                _logger.warning('Zona de Ataque: no se pudo avisar de casos calientes.', exc_info=True)
            avisados += len(casos)
        return avisados

    @api.private
    @api.model
    def _za_texto_caliente(self, casos, horas, referencias, ahora):
        """Un mensaje con los clientes calientes de una persona: nombre (sin celular), cuánto lleva y si espera."""
        if len(casos) == 1:
            encabezado = self.env._('🔥 Un cliente caliente de la Zona lleva más de %s h sin que nadie lo atienda:',
                                    f'{horas:g}')
        else:
            encabezado = self.env._('🔥 %(n)s clientes calientes de la Zona llevan más de %(horas)s h sin que nadie '
                                    'los atienda:', n=len(casos), horas=f'{horas:g}')
        lineas = []
        for caso in casos[:MAX_EN_LA_LISTA]:
            espera = int((ahora - referencias[caso.id]).total_seconds() // 3600)
            linea = self.env._('• %(cliente)s · %(horas)s h sin atender', cliente=nombre_sin_celular(
                caso.partner_id.sudo().display_name), horas=espera)
            if caso.espera_respuesta:
                linea += self.env._(' · te contestó y espera')
            lineas.append(linea)
        if len(casos) > MAX_EN_LA_LISTA:
            lineas.append(self.env._('… y %s más.', len(casos) - MAX_EN_LA_LISTA))
        enlace = f"{self.env['ir.config_parameter'].sudo().get_param('web.base.url', '')}/odoo/zona-de-ataque"
        return '\n'.join([
            encabezado, *lineas,
            self.env._('Qué hacer: escríbele o llámalo hoy, antes de que se enfríe.'),
            self.env._('Ábrelos: %s', enlace)])
