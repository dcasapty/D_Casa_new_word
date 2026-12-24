"""La alerta de «caso sin atender» (pedido de la dueña, 2026-12-11).

Cuando un caso que le tocó a una persona de la Zona lleva más de N horas sin que la persona (o su agente de IA) haga
nada con él, la Zona le avisa UNA sola vez por caso, como los demás avisos de la Zona: una tarea en Odoo («Mis
actividades») y, si tiene su Telegram vinculado, un mensaje. N sale de los Ajustes de la Zona
(``horas_alerta_sin_atender``: 24 de fábrica, 0 = apagado). Un caso CALIENTE avisa antes, con
``horas_alerta_caliente`` (3 de fábrica, decisión del dueño del 2026-12-19; 0 = usa las generales).

Qué cuenta como «hacer algo»: cualquier asiento del libro que salga de la pantalla o del MCP (tomar, escribir,
programar, pasar, descartar, anotar un resultado…) y cualquier mensaje que salga de una persona (o del equipo desde el
teléfono) por el chat del QR. Lo que hace Juan solo, lo que anota el sistema y lo que dice el cliente NO cuentan: es lo
que la persona todavía no ha visto.

Para que no sea ruido:

* una sola vez por caso (``alerta_sin_atender_en``): si la persona hace algo después, no se vuelve a avisar;
* no avisa lo que ya estaba atrasado cuando se encendió (``PARAMETRO_DESDE``: solo cuentan los casos que cumplen las N
  horas DESPUÉS de la primera corrida) ni lo que lleva más de ``VENTANA_HORAS`` de pasado sus N horas (si el cron estuvo
  parado, no se avisa de golpe lo de hace días);
* solo en el horario laboral de Juan y con la Zona sin pausar;
* hasta ``MAX_AVISOS_POR_CORRIDA`` casos por corrida y UN solo Telegram por persona y por corrida (con los nombres);
* nunca le escribe a un cliente y nunca hace fallar el cron.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import horario as H

from .mcp_za import nombre_sin_celular

_logger = logging.getLogger(__name__)

PARAMETRO_DESDE = 'dcasa_zona_ataque.alerta_sin_atender_desde'
VENTANA_HORAS = 48
MAX_AVISOS_POR_CORRIDA = 15
MAX_NOMBRES_EN_TELEGRAM = 8
# De a cuántos casos se calcula «desde cuándo espera» (2026-12-21: es el tamaño de cada tanda, no un tope; antes solo
# se miraban los 3,000 más nuevos y los casos viejos nunca avisaban).
MAX_CASOS_A_REVISAR = 3000
# Lo que sale de la pantalla o del MCP cuenta como «la persona hizo algo»; la entrada y la asignación son el punto de
# partida, no una acción.
CANALES_QUE_CUENTAN = ('pantalla', 'mcp')
TIPOS_DE_PARTIDA = ('ingreso', 'asignacion')


class ZaCasoAlerta(models.Model):
    _inherit = 'dcasa.za.caso'

    alerta_sin_atender_en = fields.Datetime(
        'Aviso de «sin atender» el', readonly=True, copy=False,
        help='Cuándo se le avisó a la persona de que este caso llevaba demasiado sin atender. Se avisa una sola vez '
             'por caso: con esta marca no se repite.')

    # ------------------------------------------------------------------
    # Desde cuándo espera
    # ------------------------------------------------------------------

    @api.private
    def _za_desde_cuando_sin_atender(self):
        """``{caso.id: momento}``: el último momento en que alguien hizo algo con el caso (o, si nadie, cuando le tocó a
        la persona). Una sola búsqueda por tipo de dato para todos los casos de ``self``."""
        if not self:
            return {}
        Evento = self.env['dcasa.za.evento'].sudo()
        Mensaje = self.env['dcasa.mensaje'].sudo()
        referencias = {caso.id: caso.pasado_en for caso in self}

        def subir(caso_id, momento):
            if momento and (not referencias.get(caso_id) or momento > referencias[caso_id]):
                referencias[caso_id] = momento

        for caso, momento in Evento._read_group(
                [('caso_id', 'in', self.ids), ('tipo', '=', 'asignacion')], ['caso_id'], ['cuando:max']):
            subir(caso.id, momento)
        for caso, momento in Evento._read_group(
                [('caso_id', 'in', self.ids), ('canal', 'in', CANALES_QUE_CUENTAN),
                 ('tipo', 'not in', TIPOS_DE_PARTIDA)], ['caso_id'], ['cuando:max']):
            subir(caso.id, momento)
        chats = self.conversacion_id
        if chats:
            por_chat = {chat.id: momento for chat, momento in Mensaje._read_group(
                [('conversacion_id', 'in', chats.ids), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente'),
                 ('autor', '=', 'vendedora'), ('estado_envio', '!=', 'fallido')], ['conversacion_id'], ['ts:max'])}
            for caso in self:
                subir(caso.id, por_chat.get(caso.conversacion_id.id))
        return referencias

    @api.private
    @api.model
    def _za_alerta_desde(self, ahora):
        """Desde cuándo vale la alerta: la hora de la primera corrida (se guarda). Lo que ya estaba atrasado antes no
        avisa: sería un aluvión de casos viejos."""
        Parametro = self.env['ir.config_parameter'].sudo()
        valor = Parametro.get_param(PARAMETRO_DESDE)
        if valor:
            try:
                return fields.Datetime.to_datetime(valor)
            except (ValueError, TypeError):
                pass
        Parametro.set_param(PARAMETRO_DESDE, fields.Datetime.to_string(ahora))
        return ahora

    # ------------------------------------------------------------------
    # La corrida
    # ------------------------------------------------------------------

    @api.model
    def _cron_alerta_sin_atender(self):
        """Cada 30 minutos: solo dentro del horario laboral de Juan. Nunca falla. Devuelve cuántos casos avisó."""
        try:
            with self.env.cr.savepoint():
                ahora = fields.Datetime.now()
                horario = self.env['dcasa.juan.ajustes'].obtener().horario()
                if not H.dentro_de_horario(ahora, horario):
                    return 0
                return self._za_alertar_sin_atender(ahora)
        except Exception:   # noqa: BLE001 — la alerta es un extra
            _logger.warning('Zona de Ataque: no se pudo revisar la alerta de casos sin atender.', exc_info=True)
            return 0

    @api.private
    @api.model
    def _za_alertar_sin_atender(self, ahora=None):
        """Avisa a la persona de cada caso que ya cumplió las horas de los Ajustes sin que haga nada (una sola vez por
        caso, hasta ``MAX_AVISOS_POR_CORRIDA`` por corrida). Devuelve cuántos avisó."""
        za = self.env['dcasa.za.ajustes'].obtener()
        general = za.horas_alerta_sin_atender if za.horas_alerta_sin_atender and za.horas_alerta_sin_atender > 0 else 0
        caliente = za.horas_alerta_caliente if za.horas_alerta_caliente and za.horas_alerta_caliente > 0 else 0
        if za.pausada or not (general or caliente):
            return 0
        ahora = ahora or fields.Datetime.now()
        desde = max(self._za_alerta_desde(ahora), ahora - timedelta(hours=VENTANA_HORAS))
        menor = min(h for h in (general, caliente) if h)
        # TODOS los candidatos (el filtro va en la base), de a ``MAX_CASOS_A_REVISAR`` para calcular desde cuándo
        # espera cada uno.
        candidatos = self.sudo().search([
            ('abierto', '=', True), ('persona_id', '!=', False), ('alerta_sin_atender_en', '=', False),
            ('pasado_en', '<=', ahora - timedelta(hours=menor))], order='id')

        def horas_del(caso):
            """Un caso caliente avisa con sus horas (si están puestas); los demás, con las generales (0 = no)."""
            return caliente if caliente and caso.temperatura == CRM.CALIENTE else general

        referencias = {}
        for inicio in range(0, len(candidatos), MAX_CASOS_A_REVISAR):
            referencias.update(candidatos[inicio:inicio + MAX_CASOS_A_REVISAR]._za_desde_cuando_sin_atender())
        # Cumplió sus horas, y las cumplió después de que se encendió la alerta (y no hace más de la ventana).
        listos = sorted((caso for caso in candidatos if horas_del(caso)
                         and referencias[caso.id] <= ahora - timedelta(hours=horas_del(caso))
                         and referencias[caso.id] + timedelta(hours=horas_del(caso)) >= desde),
                        key=lambda caso: (referencias[caso.id], caso.id))
        avisados = {}
        for caso in listos[:MAX_AVISOS_POR_CORRIDA]:
            persona = caso._za_persona_para_tareas()
            if not persona:
                continue   # nadie a quien avisarle: sin marca, para cuando haya alguien
            horas = horas_del(caso)
            # Primero se marca: se avisa una sola vez aunque algo de lo que sigue falle.
            caso.write({'alerta_sin_atender_en': ahora})
            try:
                with self.env.cr.savepoint():
                    caso._za_avisar_que_esta_sin_atender(persona, horas, ahora)
                avisados.setdefault((persona, horas), []).append(caso)
            except Exception:   # noqa: BLE001 — un caso raro no deja a los demás sin avisar
                _logger.warning('Zona de Ataque: no se pudo avisar del caso %s sin atender.', caso.id, exc_info=True)
        for (persona, horas), casos in avisados.items():
            self._za_telegram_sin_atender(persona, casos, horas)
        return sum(len(casos) for casos in avisados.values())

    @api.private
    def _za_avisar_que_esta_sin_atender(self, persona, horas, ahora):
        """La tarea en «Mis actividades» de la persona y la nota en el libro."""
        self.ensure_one()
        cliente = nombre_sin_celular(self.partner_id.sudo().display_name)
        espera = self.env._(' El cliente contestó y espera.') if self.espera_respuesta else ''
        self._za_actividad(
            'mail.mail_activity_data_todo', persona,
            self.env._('Atender a %(cliente)s: lleva más de %(horas)s h sin atender', cliente=cliente,
                       horas=f'{horas:g}'),
            self.env._('Nadie ha hecho nada con este caso en más de %(horas)s horas.%(espera)s Ábrelo en CRM › Zona de '
                       'Ataque.', horas=f'{horas:g}', espera=espera),
            ahora.date())
        self.env['dcasa.za.evento']._anotar(
            self, 'nota', 'sistema',
            self.env._('Aviso a %(persona)s: el caso lleva más de %(horas)s h sin atender.', persona=persona.name,
                       horas=f'{horas:g}'),
            self.env['res.users'], datos={'alerta': 'sin_atender', 'persona': persona.id})

    @api.private
    @api.model
    def _za_telegram_sin_atender(self, persona, casos, horas):
        """UN solo mensaje por persona y por corrida, con los nombres. Es un extra: nunca hace fallar la alerta."""
        nombres = [nombre_sin_celular(caso.partner_id.sudo().display_name) for caso in casos]
        if len(nombres) == 1:
            encabezado = self.env._('⏰ Un caso de la Zona lleva más de %s h sin atender:', f'{horas:g}')
        else:
            encabezado = self.env._('⏰ %(n)s casos de la Zona llevan más de %(horas)s h sin atender:', n=len(nombres),
                                    horas=f'{horas:g}')
        lineas = [f'• {nombre}' for nombre in nombres[:MAX_NOMBRES_EN_TELEGRAM]]
        if len(nombres) > MAX_NOMBRES_EN_TELEGRAM:
            lineas.append(self.env._('… y %s más.', len(nombres) - MAX_NOMBRES_EN_TELEGRAM))
        texto = '\n'.join([encabezado, *lineas, self.env._('Ábrelos en CRM › Zona de Ataque.')])
        try:
            with self.env.cr.savepoint():
                return self.env['dcasa.conversacion']._avisar_por_telegram(texto, usuarios=persona)
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo mandar el Telegram de casos sin atender.', exc_info=True)
            return 0
