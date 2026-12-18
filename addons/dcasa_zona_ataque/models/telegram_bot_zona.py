"""El bot de Telegram de la Zona de Ataque (docs/ZONA_DE_ATAQUE.md › «Bot de la Zona», 2026-12-18).

Es un SEGUNDO bot, aparte del de Brian: el que usaba Stacy (``TELEGRAM_BOT_TOKEN_ZONA``, secreto de Cloudflare). Con
el token puesto, los avisos al instante de la Zona (venta web nueva, entró un pago, contestó un cliente) salen por este
bot a las personas de la Zona que lo vincularon, y el de «contestó» trae botones para trabajar el caso sin abrir Odoo:

* «✍️ Responder»: lo siguiente que la persona escriba en ese chat le llega al cliente por el MISMO camino de la
  pantalla de la Zona (``za_enviar`` como esa persona): la guardia de salida, el botón rojo, «No contactar», la ventana
  de 24 horas o el QR, el candado de turno y el doble envío.
* «💡 Sugerencia»: la versión «medio» de las sugerencias de la Zona (``za_sugerencias``), con «Enviar así» y «No».
* «🤖 Devolver a Juan»: ``za_devolver_al_asistente``.
* «👀 Ver chat»: un enlace al caso en Odoo. La venta web y el pago traen solo «👀 Ver pedido».

Sin el token todo sigue como antes: los avisos van por el bot de Brian y sin botones. Con el token, quien todavía no
vinculó el bot de la Zona los sigue recibiendo por el de Brian (nadie se queda sin aviso mientras se vinculan).

Seguridad:

* Vincular: la persona (o Gerencia) pide un código en su perfil («Vincular Telegram de la Zona») y se lo manda al bot
  con ``/start 123456`` (o ``/vincular 123456``). Vence en 10 minutos, sirve una vez y se guarda con hash. Es un vínculo
  aparte del de Brian: una persona puede tener los dos bots.
* Solo chats privados. Un chat que no está vinculado no recibe NADA (ni instrucciones): solo se le acepta el código.
* Cada botón vuelve a mirar que el chat esté vinculado a una persona activa de la Zona (o Gerencia), que no sea un
  agente de IA, y corre COMO ESA PERSONA: la API de la Zona vuelve a exigir el rol y el caso. Los botones llevan ids,
  nunca datos del cliente.
* El webhook (``/zona/telegram/<secreto>``) compara el secreto en tiempo constante, en la ruta y en el encabezado.
* NADA registra el webhook solo: quitarle el bot a Stacy lo decide una persona de Gerencia con «Conectar el bot de la
  Zona» (Ajustes de la Zona).
* El token solo se lee del entorno y nunca se escribe en el registro.
"""
import hashlib
import logging
import os
import re
import secrets
import threading
from collections import defaultdict, deque
from datetime import timedelta

import requests

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.dcasa_brian.models.telegram import (
    API_TELEGRAM,
    MAX_INTENTOS,
    MAX_MENSAJES_MINUTO,
    TIMEOUT,
    VIGENCIA_CODIGO,
    _limitar,
    partir_texto,
)
from odoo.addons.dcasa_conversaciones.models.ordenes_internas import parece_orden_interna
from odoo.exceptions import AccessError, UserError

from . import rafaga_reglas as RR
from .ajustes import es_gerencia, es_persona

_logger = logging.getLogger(__name__)

VARIABLE_TOKEN = 'TELEGRAM_BOT_TOKEN_ZONA'
VARIABLE_SECRETO = 'ZONA_TELEGRAM_SECRETO'
PARAMETRO_SECRETO = 'dcasa_zona_ataque.telegram_secreto'
PARAMETRO_BOT = 'dcasa_zona_ataque.telegram_bot'
RUTA_WEBHOOK = '/zona/telegram'
VIGENCIA_RESPONDER = timedelta(minutes=15)
MAX_CHATS_POR_AVISO = 10
_CALLBACK = re.compile(r'za:([rsden]):(\d+)')

# Propios de este bot (el mismo chat puede ser de los dos bots: sus contadores no se mezclan con los de Brian).
_candado = threading.Lock()
_intentos = defaultdict(deque)
_mensajes = defaultdict(deque)

AYUDA = ('Soy el bot de la Zona de Ataque de D\'CASA. Te aviso al instante de las ventas web, los pagos y los clientes '
         'de la Zona que te contestan.\n\n'
         'En el aviso de un cliente que contestó tienes botones: ✍️ Responder, 💡 Sugerencia, 🤖 Devolver a Juan y '
         '👀 Ver chat.\n\n'
         '/cancelar — no mandar lo que ibas a responder\n'
         '/desvincular — desconectar este chat de tu usuario')


class ZaTelegramCodigo(models.Model):
    _name = 'dcasa.za.telegram.codigo'
    _description = 'Código para vincular el bot de Telegram de la Zona'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', string='Usuario', required=True, ondelete='cascade', index=True)
    codigo_hash = fields.Char(required=True, index=True)
    vence = fields.Datetime(required=True)
    usado = fields.Boolean(default=False)

    @api.model
    def _hash(self, codigo):
        sal = self.env['ir.config_parameter'].sudo().get_param('database.secret', '')
        return hashlib.sha256(f'zona:{sal}:{codigo}'.encode()).hexdigest()


class ZaTelegramEnlace(models.Model):
    _name = 'dcasa.za.telegram.enlace'
    _description = 'Chat de Telegram vinculado al bot de la Zona'
    _order = 'fecha desc, id desc'
    _rec_name = 'nombre'

    user_id = fields.Many2one('res.users', string='Usuario', required=True, ondelete='cascade', index=True)
    chat_id = fields.Char(string='Chat de Telegram', required=True, readonly=True, index=True)
    nombre = fields.Char(string='Nombre en Telegram', readonly=True)
    activo = fields.Boolean(default=True)
    fecha = fields.Datetime(string='Vinculado el', default=fields.Datetime.now, readonly=True)
    ultimo_update = fields.Integer(readonly=True)
    # «✍️ Responder»: el caso al que va lo próximo que escriba la persona, y hasta cuándo.
    responder_caso_id = fields.Many2one('dcasa.za.caso', 'Responder a', ondelete='set null', readonly=True)
    responder_hasta = fields.Datetime(readonly=True)
    # «💡 Sugerencia»: el texto que se mostró, esperando «Enviar así» o «No».
    sugerencia_caso_id = fields.Many2one('dcasa.za.caso', 'Sugerencia para', ondelete='set null', readonly=True)
    sugerencia_texto = fields.Text(readonly=True)

    _chat_unico = models.Constraint('unique(chat_id)', 'Ese chat de Telegram ya está vinculado al bot de la Zona.')

    # ------------------------------------------------------------------
    # Configuración y API de Telegram
    # ------------------------------------------------------------------

    @api.model
    def _token(self):
        return (os.environ.get(VARIABLE_TOKEN) or '').strip()

    @api.model
    def _hay_bot(self):
        return bool(self._token())

    @api.model
    def _secreto(self):
        return (os.environ.get(VARIABLE_SECRETO) or '').strip() or \
            self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_SECRETO) or ''

    @api.model
    def _nombre_bot(self):
        bot = self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_BOT) or ''
        return f'@{bot}' if bot else self.env._('el bot de la Zona')

    @api.model
    def _api(self, metodo, datos=None):
        """Llama a la API de bots con el token de la Zona. Devuelve ``result`` o ``None``; nunca registra el token."""
        token = self._token()
        if not token:
            _logger.warning('Zona/Telegram: falta %s; no se envía %s.', VARIABLE_TOKEN, metodo)
            return None
        try:
            respuesta = requests.post(f'{API_TELEGRAM}/bot{token}/{metodo}', json=datos or {}, timeout=TIMEOUT)
            cuerpo = respuesta.json()
        except (requests.RequestException, ValueError) as error:
            _logger.warning('Zona/Telegram: fallo al llamar %s (%s).', metodo, type(error).__name__)
            return None
        if not cuerpo.get('ok'):
            _logger.warning('Zona/Telegram: %s respondió %s: %s', metodo, respuesta.status_code,
                            cuerpo.get('description'))
            return None
        return cuerpo.get('result')

    @api.model
    def _enviar(self, chat_id, texto, botones=None):
        """Texto plano partido en trozos de 4096; los botones van en el último."""
        trozos = partir_texto(texto)
        resultado = None
        for i, trozo in enumerate(trozos):
            datos = {'chat_id': chat_id, 'text': trozo, 'disable_web_page_preview': True}
            if botones and i == len(trozos) - 1:
                datos['reply_markup'] = {'inline_keyboard': botones}
            resultado = self._api('sendMessage', datos)
        return resultado

    # ------------------------------------------------------------------
    # Los avisos
    # ------------------------------------------------------------------

    @api.model
    def _url(self, ruta):
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        return f'{base}{ruta}' if base.startswith(('https://', 'http://')) else ''

    @api.model
    def _botones_caso(self, caso):
        """Los del aviso «contestó un cliente»: solo ids en los datos del botón."""
        filas = [[{'text': '✍️ Responder', 'callback_data': f'za:r:{caso.id}'},
                  {'text': '💡 Sugerencia', 'callback_data': f'za:s:{caso.id}'}],
                 [{'text': '🤖 Devolver a Juan', 'callback_data': f'za:d:{caso.id}'}]]
        url = self._url(f'/odoo/zona-de-ataque-casos/{caso.id}')
        if url:
            filas[1].append({'text': '👀 Ver chat', 'url': url})
        return filas

    @api.model
    def _botones_pedido(self, orden):
        url = self._url(f'/odoo/sale.order/{orden.id}') if orden else ''
        return [[{'text': '👀 Ver pedido', 'url': url}]] if url else None

    @api.model
    def _chats_de(self, usuarios):
        """Los chats vinculados al bot de la Zona de esas personas (activas)."""
        return self.sudo().search([('activo', '=', True), ('user_id', 'in', usuarios.ids),
                                   ('user_id.active', '=', True)], limit=MAX_CHATS_POR_AVISO)

    @api.model
    def _avisar(self, usuarios, texto, botones=None, despues=False):
        """Manda el aviso por el bot de la Zona a quienes lo vincularon. Devuelve ``(enviados, resto)``: ``resto`` son
        las personas que no lo recibieron por aquí (sin token: todas; con token: las que no vincularon este bot), para
        que les llegue por el bot de Brian como antes. ``despues``: después del commit (Telegram puede tardar y no debe
        retener una venta ni un pago). Nunca falla."""
        if not usuarios or not self._hay_bot():
            return 0, usuarios
        enlaces = self._chats_de(usuarios)
        resto = usuarios - enlaces.user_id
        if not enlaces:
            return 0, resto
        chats = enlaces.mapped('chat_id')
        if despues:
            self._mandar_despues(chats, texto, botones)
            return len(chats), resto
        enviados = 0
        for chat_id in chats:
            try:
                self._enviar(chat_id, texto, botones=botones)
                enviados += 1
            except Exception:   # noqa: BLE001 — un aviso es un extra
                _logger.warning('Zona/Telegram: no se pudo mandar un aviso.', exc_info=True)
        return enviados, resto

    @api.model
    def _mandar_despues(self, chats, texto, botones=None):
        """Lo manda después del commit, con su propia conexión (como ``_dcasa_telegram_despues`` de la tienda)."""
        registro = self.env.registry

        def mandar():
            try:
                with registro.cursor() as cr:
                    Enlace = api.Environment(cr, SUPERUSER_ID, {})['dcasa.za.telegram.enlace']
                    for chat_id in chats:
                        try:
                            Enlace._enviar(chat_id, texto, botones=botones)
                        except Exception:   # noqa: BLE001
                            _logger.warning('Zona/Telegram: no se pudo mandar un aviso.', exc_info=True)
            except Exception:   # noqa: BLE001
                _logger.warning('Zona/Telegram: no se pudieron mandar los avisos.', exc_info=True)
        self.env.cr.postcommit.add(mandar)

    # ------------------------------------------------------------------
    # Vincular (panel)
    # ------------------------------------------------------------------

    @api.model
    def _puede_usarlo(self, usuario):
        """Una persona activa de la Zona (o Gerencia), interna, y que no sea un agente de IA."""
        return bool(usuario) and usuario.active and usuario._is_internal() and not usuario._is_superuser() \
            and (es_persona(usuario) or es_gerencia(usuario)) and not usuario._brian_es_agente()

    @api.model
    def _generar_codigo(self, usuario):
        if not self._puede_usarlo(usuario):
            raise AccessError(self.env._('El bot de la Zona es solo para la gente de la Zona de Ataque y Gerencia.'))
        Codigo = self.env['dcasa.za.telegram.codigo'].sudo()
        Codigo.search([('user_id', '=', usuario.id), ('usado', '=', False)]).write({'usado': True})
        codigo = f'{secrets.randbelow(10 ** 6):06d}'
        Codigo.create({'user_id': usuario.id, 'codigo_hash': Codigo._hash(codigo),
                       'vence': fields.Datetime.now() + VIGENCIA_CODIGO})
        return codigo

    # ------------------------------------------------------------------
    # Webhook
    # ------------------------------------------------------------------

    @api.model
    def _procesar_update(self, update):
        """Punto de entrada del webhook (con superusuario; cada acción baja a la persona del chat)."""
        if update.get('callback_query'):
            return self._procesar_callback(update['callback_query'])
        mensaje = update.get('message')
        if not isinstance(mensaje, dict):
            return False
        chat = mensaje.get('chat') or {}
        if chat.get('type') != 'private' or not chat.get('id'):
            return False
        chat_id = str(chat['id'])
        texto = (mensaje.get('text') or '').strip()
        comando, _, resto = texto.partition(' ')
        comando = comando.split('@')[0].lower() if texto.startswith('/') else ''
        if comando in ('/start', '/vincular') and resto.strip():
            return self._vincular(chat_id, resto.strip(), mensaje.get('from') or {})
        enlace = self._enlace_vigente(chat_id)
        if not enlace:
            return False   # un chat que no conocemos: ni una palabra
        if update.get('update_id') and update['update_id'] <= enlace.ultimo_update:
            return False   # reintento de Telegram: ya procesado
        enlace.ultimo_update = update.get('update_id') or enlace.ultimo_update
        if _limitar(_mensajes, chat_id, MAX_MENSAJES_MINUTO, 60):
            return enlace._enviar(chat_id, 'Vas muy rápido. Espera un minuto.')
        if comando in ('/start', '/ayuda', '/help'):
            return enlace._enviar(chat_id, f'Hola, {enlace.user_id.name}. {AYUDA}')
        if comando == '/cancelar':
            enlace._limpiar()
            return enlace._enviar(chat_id, 'Listo, no se manda nada.')
        if comando == '/desvincular':
            enlace.write({'activo': False})
            enlace._limpiar()
            return enlace._enviar(chat_id, 'Este chat quedó desvinculado del bot de la Zona.')
        return enlace._responder_texto(texto, mensaje)

    def _vincular(self, chat_id, codigo, remitente):
        if _limitar(_intentos, chat_id, MAX_INTENTOS, VIGENCIA_CODIGO.total_seconds()):
            return False
        if not re.fullmatch(r'\d{6}', codigo or ''):
            return False
        Codigo = self.env['dcasa.za.telegram.codigo'].sudo()
        registro = Codigo.search([('codigo_hash', '=', Codigo._hash(codigo)), ('usado', '=', False)], limit=1)
        if not registro or registro.vence < fields.Datetime.now():
            return self._enviar(chat_id, 'Ese código no es válido o ya venció. Pide uno nuevo en tu perfil de Odoo '
                                         '(«Vincular Telegram de la Zona»).')
        registro.usado = True
        usuario = registro.user_id
        if not self._puede_usarlo(usuario):
            return self._enviar(chat_id, 'Ese usuario no puede usar el bot de la Zona.')
        nombre = ' '.join(filter(None, [remitente.get('first_name'), remitente.get('last_name')]))
        if remitente.get('username'):
            nombre = f'{nombre} (@{remitente["username"]})'.strip()
        valores = {'user_id': usuario.id, 'nombre': nombre or chat_id, 'activo': True, 'fecha': fields.Datetime.now(),
                   'responder_caso_id': False, 'responder_hasta': False, 'sugerencia_caso_id': False,
                   'sugerencia_texto': False}
        enlace = self.sudo().search([('chat_id', '=', chat_id)], limit=1)
        if enlace:
            enlace.write(valores)
        else:
            self.sudo().create(dict(valores, chat_id=chat_id))
        with _candado:
            _intentos.pop(chat_id, None)
        return self._enviar(chat_id, f'Listo, {usuario.name}: este chat quedó vinculado al bot de la Zona. {AYUDA}')

    def _enlace_vigente(self, chat_id):
        """El enlace activo del chat, o vacío. Si la persona ya no puede usar el bot (archivada, salió de la Zona, es
        un agente de IA) el enlace se apaga aquí mismo."""
        enlace = self.sudo().search([('chat_id', '=', chat_id), ('activo', '=', True)], limit=1)
        if enlace and not self._puede_usarlo(enlace.user_id):
            enlace.write({'activo': False})
            enlace._limpiar()
            return self.browse()
        return enlace

    def _limpiar(self):
        self.sudo().write({'responder_caso_id': False, 'responder_hasta': False, 'sugerencia_caso_id': False,
                           'sugerencia_texto': False})

    def _casos_como_persona(self):
        usuario = self.user_id
        return self.env['dcasa.za.caso'].with_user(usuario).with_context(lang=usuario.lang, tz=usuario.tz)

    def _procesar_callback(self, callback):
        mensaje = callback.get('message') or {}
        chat = mensaje.get('chat') or {}
        chat_id = str(chat.get('id') or '')
        self._api('answerCallbackQuery', {'callback_query_id': callback.get('id')})
        if chat.get('type') != 'private' or str((callback.get('from') or {}).get('id')) != chat_id:
            return False
        coincide = _CALLBACK.fullmatch(str(callback.get('data') or ''))
        if not coincide:
            return False
        enlace = self._enlace_vigente(chat_id)
        if not enlace:
            return False   # un chat que no conocemos: ni una palabra
        accion, caso_id = coincide.group(1), int(coincide.group(2))
        if accion in ('e', 'n') and mensaje.get('message_id'):
            # La sugerencia se resuelve una sola vez: sus botones se quitan al tocarlos.
            self._api('editMessageReplyMarkup', {'chat_id': chat_id, 'message_id': mensaje['message_id'],
                                                 'reply_markup': {'inline_keyboard': []}})
        if accion == 'r':
            return enlace._empezar_respuesta(caso_id)
        if accion == 's':
            return enlace._mostrar_sugerencia(caso_id)
        if accion == 'd':
            return enlace._devolver_a_juan(caso_id)
        return enlace._resolver_sugerencia(caso_id, enviar=accion == 'e')

    # ------------------------------------------------------------------
    # Los botones
    # ------------------------------------------------------------------

    def _caso_visible(self, caso_id):
        """El caso, si la persona del chat puede trabajarlo (la misma comprobación que la pantalla). Si no, el error."""
        Caso = self._casos_como_persona()
        Caso._za_quien(escribe=True)
        return Caso._za_caso_para(caso_id)

    def _empezar_respuesta(self, caso_id):
        self.ensure_one()
        try:
            caso = self._caso_visible(caso_id)
        except (UserError, AccessError) as error:
            return self._enviar(self.chat_id, str(error))
        self.sudo().write({'responder_caso_id': caso.id, 'responder_hasta': fields.Datetime.now() + VIGENCIA_RESPONDER,
                           'sugerencia_caso_id': False, 'sugerencia_texto': False})
        return self._enviar(self.chat_id, f'✍️ Escribe ahora lo que le quieres decir a {caso.partner_id.display_name} '
                                          f'(caso {caso.id}). Lo siguiente que mandes aquí le llega al cliente. '
                                          'Para no mandar nada: /cancelar.')

    def _responder_texto(self, texto, mensaje):
        self.ensure_one()
        caso = self.responder_caso_id
        if not caso or not self.responder_hasta or self.responder_hasta < fields.Datetime.now():
            self._limpiar()
            return self._enviar(self.chat_id, 'Para contestarle a un cliente, toca «✍️ Responder» en su aviso.')
        if not texto or mensaje.get('photo') or mensaje.get('document'):
            return self._enviar(self.chat_id, 'Por aquí solo le mando texto al cliente. Escríbelo o toca /cancelar.')
        caso_id = caso.id
        nombres = f'{caso.sudo().partner_id.name or ""}'
        self._limpiar()   # una sola vez: un reintento no lo manda dos veces
        if parece_orden_interna(texto, nombres):
            return self._enviar(self.chat_id, 'Eso parece una orden o una nota para el equipo, no un mensaje para el '
                                              'cliente, y no se lo mandé. Toca «✍️ Responder» otra vez si era para él.')
        return self._mandar_al_cliente(caso_id, texto)

    def _mandar_al_cliente(self, caso_id, texto):
        """Por el MISMO camino de la pantalla de la Zona, como la persona del chat. Sin savepoint: enviar confirma la
        transacción (COMMIT) y un COMMIT destruye los savepoints abiertos (ver el webhook de Brian)."""
        try:
            resultado = self._casos_como_persona().za_enviar(caso_id, texto)
        except (UserError, AccessError) as error:
            return self._enviar(self.chat_id, f'No se mandó: {error}')
        if resultado.get('ya_estaba'):
            respuesta = 'Ese mensaje ya había salido hace un momento: no lo mandé otra vez.'
        elif resultado.get('enviado'):
            respuesta = 'Enviado ✅'
        else:
            respuesta = 'Quedó guardado, pero el canal todavía no lo entrega. Míralo en CRM › Zona de Ataque.'
        if resultado.get('aviso_guardia'):
            respuesta += f'\n{resultado["aviso_guardia"]}'
        return self._enviar(self.chat_id, respuesta)

    def _mostrar_sugerencia(self, caso_id):
        self.ensure_one()
        try:
            # (``za_sugerencias`` exige el rol y el caso de la cola, como en la pantalla; no envía nada)
            sugerencia = self._casos_como_persona().za_sugerencias(caso_id, tono=RR.TONO_MEDIO)
        except (UserError, AccessError) as error:
            return self._enviar(self.chat_id, str(error))
        versiones = sugerencia.get('versiones') or []
        if not sugerencia.get('ok') or not versiones:
            return self._enviar(self.chat_id, sugerencia.get('aviso') or 'Juan no pudo sugerir nada ahora.')
        texto = versiones[0]['texto']
        self.sudo().write({'sugerencia_caso_id': caso_id, 'sugerencia_texto': texto, 'responder_caso_id': False,
                           'responder_hasta': False})
        return self._enviar(self.chat_id, f'💡 Sugerencia:\n\n{texto}',
                            botones=[[{'text': '✅ Enviar así', 'callback_data': f'za:e:{caso_id}'},
                                      {'text': 'No', 'callback_data': f'za:n:{caso_id}'}]])

    def _resolver_sugerencia(self, caso_id, enviar):
        self.ensure_one()
        texto = self.sugerencia_texto
        if self.sugerencia_caso_id.id != caso_id or not texto:
            return self._enviar(self.chat_id, 'Esa sugerencia ya no está pendiente. Toca «💡 Sugerencia» otra vez.')
        self._limpiar()
        if not enviar:
            return self._enviar(self.chat_id, 'Listo, no se mandó.')
        return self._mandar_al_cliente(caso_id, texto)

    def _devolver_a_juan(self, caso_id):
        self.ensure_one()
        try:
            self._casos_como_persona().za_devolver_al_asistente(caso_id)
        except (UserError, AccessError) as error:
            return self._enviar(self.chat_id, str(error))
        if caso_id in (self.responder_caso_id.id, self.sugerencia_caso_id.id):
            self._limpiar()
        return self._enviar(self.chat_id, '🤖 Listo: Juan vuelve a contestarle a este cliente.')


class ResUsersBotZona(models.Model):
    _inherit = 'res.users'

    def action_dcasa_za_vincular_telegram(self):
        """«Vincular Telegram de la Zona» (perfil): un código para mandárselo al bot de la Zona. Solo el propio usuario,
        y solo si es de la Zona o de Gerencia."""
        if self and self != self.env.user:
            raise UserError(self.env._('Solo puedes vincular tu propio Telegram: hazlo desde tu perfil.'))
        Enlace = self.env['dcasa.za.telegram.enlace']
        codigo = Enlace._generar_codigo(self.env.user)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('Vincular Telegram de la Zona'),
                'message': self.env._('Envía «/start %(codigo)s» a %(bot)s en Telegram. El código vence en 10 minutos '
                                      'y sirve una sola vez.', codigo=codigo, bot=Enlace._nombre_bot()),
                'sticky': True,
                'type': 'info',
            },
        }


class ZaAjustesBotZona(models.Model):
    _inherit = 'dcasa.za.ajustes'

    def action_conectar_bot_zona(self):
        """«Conectar el bot de la Zona» (solo Gerencia): registra el webhook del bot de la Zona en Odoo. Le quita el bot
        a Stacy: por eso solo lo hace una persona, a propósito; nada lo llama solo."""
        if not (self.env.su or es_gerencia(self.env.user)):
            raise AccessError(self.env._('Solo Gerencia conecta el bot de la Zona.'))
        Enlace = self.env['dcasa.za.telegram.enlace']
        if not Enlace._hay_bot():
            raise UserError(self.env._('Falta el token del bot de la Zona (%s, secreto de Cloudflare).',
                                       VARIABLE_TOKEN))
        Parametros = self.env['ir.config_parameter'].sudo()
        secreto = Enlace._secreto()
        if not secreto:
            secreto = secrets.token_urlsafe(32)
            Parametros.set_param(PARAMETRO_SECRETO, secreto)
        base = (Parametros.get_param('web.base.url') or '').rstrip('/')
        if not base.startswith('https://'):
            raise UserError(self.env._('Telegram exige HTTPS: revisa el parámetro web.base.url (%s).', base))
        resultado = Enlace._api('setWebhook', {
            'url': f'{base}{RUTA_WEBHOOK}/{secreto}',
            'secret_token': secreto,
            'allowed_updates': ['message', 'callback_query'],
        })
        if resultado is None:
            raise UserError(self.env._('Telegram no aceptó el webhook; revisa el token y el registro del servidor.'))
        yo = Enlace._api('getMe') or {}
        if yo.get('username'):
            Parametros.set_param(PARAMETRO_BOT, yo['username'])
        _logger.info('Zona/Telegram: %s conectó el bot de la Zona.', self.env.user.login)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': 'Telegram', 'type': 'success', 'sticky': True,
                       'message': self.env._(
                           'Listo: %(bot)s ya es el bot de la Zona. Desde ahora Stacy ya no recibe sus mensajes. Cada '
                           'persona lo vincula en su perfil con «Vincular Telegram de la Zona».',
                           bot=Enlace._nombre_bot())},
        }
