"""Avisar al equipo cuando el WhatsApp de seguimiento (el QR) se cae, y otra vez cuando vuelve (2026-12-11).

Hoy se cayó dos veces (9:09 y 9:58, hora de Panamá) y nadie se enteró hasta que lo vio un agente de ventas. El puente
(``puente-wa``) y el Worker de Juan ya avisan a la dueña por su Telegram (a los 10 minutos y cada hora), pero eso no le
llega al equipo de la Zona ni a Gerencia dentro de Odoo, y el bloqueo de WhatsApp (``_vigilar_bloqueo`` de la Zona) solo
avisa cuando WhatsApp RESTRINGE el número, no cuando el puente simplemente se desconecta.

Un vigilante (cron de 1 minuto) mira lo que dice el puente (``dcasa.conversacion._dcasa_qr_estado``, la misma lectura de
todo el sistema, con su guardado de un minuto):

* si el QR lleva desconectado más de ``qr_aviso_caida_minutos`` (2 de fábrica; 0 = no avisar), UN solo aviso por caída:
  por Telegram a Gerencia y a las personas de la Zona que tienen su Telegram vinculado con Brian (los mismos
  destinatarios y el mismo bot que el aviso de bloqueo), con una tarea en Odoo para quien no lo tiene, y una nota en
  los Ajustes de Juan. Dice cuántos mensajes están por enviar y qué les pasa si la caída se alarga;
* cuando vuelve, UN aviso de recuperación (solo si se había avisado la caída), que cierra las tareas;
* una caída más corta que el umbral no avisa nada, ni al caerse ni al volver.

Sin conexión con el Worker (no contesta) también cuenta como «no salen mensajes». Si el Worker no está configurado en
Odoo, o el WhatsApp de seguimiento está apagado, no hay nada que vigilar. Nunca hace fallar al cron ni envía nada a un
cliente.
"""
import logging
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .avisos_texto import armar
from .cliente_worker import TIMEOUT_VIGILANTE
from .mensaje import MAX_INTENTOS
from .seguimiento_qr import CANAL_QR

_logger = logging.getLogger(__name__)

MINUTOS_PARA_AVISAR = 2
MAX_MINUTOS_PARA_AVISAR = 120
GRUPO_PERSONA_DE_LA_ZONA = 'dcasa_zona_ataque.group_za_persona'
# Cada cuánto reintenta el cron de envíos lo que está «por enviar» (``dcasa_conversaciones.ir_cron_mantenimiento``).
MINUTOS_ENTRE_REINTENTOS = 5
MAX_AVISOS_POR_TELEGRAM = 30
# El título de la tarea (sin traducir: con él se encuentran las tareas para cerrarlas cuando vuelve la conexión).
RESUMEN_DE_LA_TAREA = 'WhatsApp de seguimiento: se desconectó'
CAMPOS_DE_LA_CAIDA = ('qr_caido_desde', 'qr_caida_avisada_en', 'qr_caida_detalle')


class DcasaJuanAjustesCaidaQr(models.Model):
    # Los mismos Ajustes de Juan, más las tareas de Odoo (el aviso les llega en la campana a quien no tiene Telegram).
    _name = 'dcasa.juan.ajustes'
    _inherit = ['dcasa.juan.ajustes', 'mail.activity.mixin']

    qr_aviso_caida_minutos = fields.Integer(
        'Avisar si el WhatsApp de seguimiento se cae (minutos)', default=MINUTOS_PARA_AVISAR, tracking=True,
        help='Si el número del QR lleva desconectado más de estos minutos, se avisa UNA vez a Gerencia y a la '
             'persona de la Zona (Telegram, o una tarea en Odoo si no tienen Telegram), y otra vez cuando vuelve. '
             '0 = no avisar. Solo avisa con el WhatsApp de seguimiento encendido.')
    qr_caido_desde = fields.Datetime('QR sin conexión desde', readonly=True, copy=False)
    qr_caida_avisada_en = fields.Datetime('Caída del QR avisada el', readonly=True, copy=False)
    qr_caida_detalle = fields.Char('Lo que dijo el puente al caerse', readonly=True, copy=False)

    @api.constrains('qr_aviso_caida_minutos')
    def _check_qr_aviso_caida(self):
        for registro in self:
            if not 0 <= registro.qr_aviso_caida_minutos <= MAX_MINUTOS_PARA_AVISAR:
                raise ValidationError(self.env._(
                    'Los minutos para avisar de una caída del WhatsApp de seguimiento van de 0 a %s (0 = no avisar).',
                    MAX_MINUTOS_PARA_AVISAR))

    # ------------------------------------------------------------------
    # El vigilante
    # ------------------------------------------------------------------

    @api.model
    def _cron_vigilar_conexion_qr(self):
        """Cada minuto (ver el cron). Nunca falla: un error aquí no puede dejar al cron en rojo cada minuto ni dejar la
        transacción rota para los demás crons (por eso va en su propio punto de guardado). El Worker se le pregunta
        con un tiempo máximo corto (``TIMEOUT_VIGILANTE``): este cron corre en el único hilo de crons."""
        try:
            with self.env.cr.savepoint():
                return self.obtener()._vigilar_conexion_qr()
        except Exception:   # noqa: BLE001
            _logger.exception('Juan: falló la vigilancia de la conexión del WhatsApp de seguimiento.')
            return None

    @api.private
    def _estado_del_qr_para_vigilar(self):
        """Lo que dice el puente ahora, o ``None`` si no hay nada que mirar (el Worker no está configurado en Odoo).
        Si el Worker no contesta, ``consultado`` queda en falso: para el aviso eso es «no salen mensajes»."""
        if not self.env['dcasa.juan.cliente'].configurado():
            return None
        return self.env['dcasa.conversacion']._dcasa_qr_estado(timeout=TIMEOUT_VIGILANTE)

    @api.private
    def _vigilar_conexion_qr(self, estado=None, ahora=None):
        """Mira el QR y avisa. Devuelve ``'avisada'`` (se avisó la caída), ``'recuperada'`` (se avisó que volvió),
        ``'breve'`` (volvió antes de avisar: no se avisó nada) o ``None`` (nada que hacer). ``estado`` y ``ahora`` solo
        los cambian las pruebas (reloj falso: nada de esperar de verdad)."""
        self.ensure_one()
        ahora = ahora or fields.Datetime.now()
        if not self.qr_seguimiento_activo:
            # Apagado: no hay nada que vigilar; una caída vieja no dice nada (si lo encienden y sigue caído, es nueva).
            self._olvidar_la_caida()
            return None
        # Con ``qr_aviso_caida_minutos`` en 0 («no avisar») se sigue ANOTANDO la caída (``qr_caido_desde``) aunque no
        # se avise: con los seguimientos de Juan apagados, Juan retoma el seguimiento mientras el QR esté caído y eso
        # solo lo sabe por esa marca (``dcasa.juan.ajustes._zona_atiende_los_seguimientos``). Apagar el aviso no puede
        # dejar sin seguimiento a nadie.
        estado = estado if estado is not None else self._estado_del_qr_para_vigilar()
        if estado is None:
            return None
        if not estado['conectado']:
            return self._seguir_la_caida(estado, ahora)
        return self._cerrar_la_caida(ahora)

    @api.private
    def _seguir_la_caida(self, estado, ahora):
        detalle = (estado.get('detalle') or '').strip()
        if not estado.get('consultado') and not detalle:
            detalle = self.env._('el Worker de Juan no contesta')
        if not self.qr_caido_desde:
            self._guardar_la_caida({'qr_caido_desde': ahora, 'qr_caida_avisada_en': False,
                                    'qr_caida_detalle': detalle[:200] or False})
            return None
        if self.qr_caida_avisada_en or self.qr_aviso_caida_minutos <= 0:
            return None   # UN aviso por caída: no se repite cada minuto (y con 0 minutos no se avisa nunca)
        if ahora - self.qr_caido_desde < timedelta(minutes=self.qr_aviso_caida_minutos):
            return None
        if self._avisar_la_caida(ahora - self.qr_caido_desde, detalle, estado) is not None:
            self._guardar_la_caida({'qr_caida_avisada_en': ahora})
            return 'avisada'
        return None   # no se pudo ni dejar el aviso en Odoo: se intenta otra vez en el próximo minuto

    @api.private
    def _cerrar_la_caida(self, ahora):
        if not self.qr_caido_desde:
            return None
        desde, avisada = self.qr_caido_desde, self.qr_caida_avisada_en
        self._olvidar_la_caida()
        if not avisada:
            return 'breve'
        self._avisar_la_recuperacion(ahora - desde, desde)
        return 'recuperada'

    @api.private
    def _guardar_la_caida(self, valores):
        self.sudo().with_context(tracking_disable=True, mail_notrack=True).write(valores)

    @api.private
    def _olvidar_la_caida(self):
        if any(self[campo] for campo in CAMPOS_DE_LA_CAIDA):
            self._guardar_la_caida({campo: False for campo in CAMPOS_DE_LA_CAIDA})

    # ------------------------------------------------------------------
    # Los textos
    # ------------------------------------------------------------------

    @api.private
    def _mensajes_del_qr_sin_salir(self, desde=None):
        """``(por enviar, sin enviar desde ``desde``)``: lo que está esperando al puente y lo que ya se rindió."""
        Mensaje = self.env['dcasa.mensaje'].sudo()
        base = [('canal', '=', CANAL_QR), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente')]
        por_enviar = Mensaje.search_count(base + [('estado_envio', '=', 'por_enviar')])
        sin_salir = Mensaje.search_count(base + [('estado_envio', '=', 'fallido'), ('ultimo_intento', '>=', desde)]) \
            if desde else 0
        return por_enviar, sin_salir

    @api.private
    def _texto_de_la_caida(self, duracion, detalle, bloqueado=False):
        minutos = int(duracion.total_seconds() // 60)
        cuanto = self.env['dcasa.conversacion']._cuanto_tiempo(minutos)
        por_enviar, _sin_salir = self._mensajes_del_qr_sin_salir()
        pendientes = ''
        if por_enviar:
            pendientes = self.env._(
                'Hay %(n)s mensajes por enviar: se reintentan solos cada %(cada)s minutos y, pasados unos %(tope)s '
                'minutos sin conexión, quedan como «No se pudo enviar» (se reintentan a mano desde la conversación).',
                n=por_enviar, cada=MINUTOS_ENTRE_REINTENTOS, tope=MAX_INTENTOS * MINUTOS_ENTRE_REINTENTOS)
        return armar(
            self.env._('🔌 El WhatsApp de seguimiento se desconectó'),
            self.env._('Lleva %(cuanto)s sin conexión: ahora no sale ningún mensaje por ese número (ni los de la Zona '
                       'de Ataque, ni los programados).', cuanto=cuanto),
            self.env._('Lo que dice el puente: %s.', detalle) if detalle else '',
            pendientes,
            self._que_hacer_con_el_qr(detalle, bloqueado))

    @api.private
    def _que_hacer_con_el_qr(self, detalle, bloqueado):
        if bloqueado:
            return self.env._('WhatsApp parece haber restringido el número: no lo reinicies ni lo vuelvas a vincular '
                              'varias veces; primero mira el teléfono de ese número.')
        if 'necesita_qr' in (detalle or '').lower():
            return self.env._('Qué hacer: hay que escanear el código QR otra vez desde el teléfono del negocio (CRM › '
                              'Conexiones).')
        return self.env._('Qué hacer: reconecta el número (CRM › Conexiones). Si se cae seguido, avisa a quien lleva '
                          'el sistema.')

    @api.private
    def _texto_de_la_recuperacion(self, duracion, desde):
        minutos = int(duracion.total_seconds() // 60)
        cuanto = self.env['dcasa.conversacion']._cuanto_tiempo(minutos)
        por_enviar, sin_salir = self._mensajes_del_qr_sin_salir(desde)
        pendientes = []
        if por_enviar:
            pendientes.append(self.env._('%s mensajes por enviar salen solos en unos minutos.', por_enviar))
        if sin_salir:
            pendientes.append(self.env._(
                '%s mensajes quedaron sin salir mientras estuvo caído: revísalos en Conversaciones y toca '
                '«Reintentar» (antes mira si el cliente ya lo recibió).', sin_salir))
        return armar(
            self.env._('✅ El WhatsApp de seguimiento volvió a conectarse'),
            self.env._('Estuvo %s sin conexión. Ya puede salir lo que se escriba por ahí.', cuanto),
            ' '.join(pendientes))

    # ------------------------------------------------------------------
    # A quién y por dónde
    # ------------------------------------------------------------------

    @api.private
    def _destinatarios_del_aviso_del_qr(self):
        """Gerencia de ventas y las personas de la Zona de Ataque: los mismos que reciben el aviso de bloqueo."""
        gerencia = self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
        grupo = self.env.ref(GRUPO_PERSONA_DE_LA_ZONA, raise_if_not_found=False)
        personas = self.env['res.users'].sudo().search(
            [('all_group_ids', 'in', grupo.ids), ('share', '=', False)]) if grupo else self.env['res.users']
        return gerencia | personas

    @api.private
    def _avisar_la_caida(self, duracion, detalle, estado):
        texto = self._texto_de_la_caida(duracion, detalle, bloqueado=bool(estado.get('bloqueado')))
        return self._avisar_al_equipo(texto, RESUMEN_DE_LA_TAREA, tarea=True)

    @api.private
    def _avisar_la_recuperacion(self, duracion, desde):
        texto = self._texto_de_la_recuperacion(duracion, desde)
        self._cerrar_las_tareas_de_la_caida()
        return self._avisar_al_equipo(texto, '', tarea=False)

    @api.private
    def _avisar_al_equipo(self, texto, resumen, tarea):
        """Telegram a quien lo tiene vinculado; una tarea en Odoo (``tarea``) a quien no; y una nota en los Ajustes de
        Juan para todos. Un Telegram que falla no frena a los demás. Devuelve a cuántas personas les llegó algo (0 si
        solo quedó la nota) o ``None`` si ni la nota se pudo dejar."""
        try:
            with self.env.cr.savepoint():
                destinatarios = self._destinatarios_del_aviso_del_qr()
                con_telegram = self.env['res.users']
                Enlace = self.env['brian.telegram.enlace'].sudo()
                for enlace in Enlace.search([('activo', '=', True), ('user_id', 'in', destinatarios.ids)],
                                            limit=MAX_AVISOS_POR_TELEGRAM):
                    try:
                        with self.env.cr.savepoint():
                            if Enlace._enviar(enlace.chat_id, texto):
                                con_telegram |= enlace.user_id
                    except Exception:   # noqa: BLE001 — si Telegram falla, le toca la tarea
                        _logger.warning('Juan: no se pudo avisar de la conexión del QR por Telegram.', exc_info=True)
                html = Markup('<br/>').join(escape(linea) for linea in texto.split('\n'))
                self.sudo().message_post(body=html, subtype_xmlid='mail.mt_note')
                if tarea:
                    for usuario in destinatarios - con_telegram:
                        self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                            'mail.mail_activity_data_todo', summary=resumen, note=html, user_id=usuario.id)
                return len(con_telegram) + (len(destinatarios - con_telegram) if tarea else 0)
        except Exception:   # noqa: BLE001 — el aviso es un extra: nunca tumba al vigilante
            _logger.exception('Juan: no se pudo avisar de la conexión del WhatsApp de seguimiento.')
            return None

    @api.private
    def _cerrar_las_tareas_de_la_caida(self):
        """Al volver, las tareas de «se desconectó» ya no hacen falta: se dan por hechas (nunca falla)."""
        try:
            with self.env.cr.savepoint():
                abiertas = self.sudo().activity_ids.filtered(lambda tarea: tarea.summary == RESUMEN_DE_LA_TAREA)
                if abiertas:
                    abiertas._action_done(feedback=self.env._('Volvió la conexión.'))
        except Exception:   # noqa: BLE001
            _logger.warning('Juan: no se pudieron cerrar las tareas de la caída del QR.', exc_info=True)
