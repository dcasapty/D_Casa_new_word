"""El bot de Telegram de la Zona (2026-12-18, ``models/telegram_bot_zona.py``): a dónde van los avisos (bot de la Zona
o, de respaldo, el de Brian sin botones), vincular, conectar (solo Gerencia, a propósito), el webhook con su secreto y
que cada botón pase por los mismos frenos de la pantalla. Nada sale a internet: la API de Telegram va simulada."""
import itertools
import json
import os
import re
from datetime import timedelta
from unittest.mock import MagicMock, patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.website_dcasa.models.pago_web import SaleOrderPagoWeb
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import AHORA
from .comun_agentes_za import AgenteZaCase

MODULO = 'odoo.addons.dcasa_zona_ataque.models.telegram_bot_zona'
TOKEN_DE_PRUEBA = '123456:token-de-prueba'
CONTADOR = itertools.count(1)
CALLBACK_SOLO_IDS = re.compile(r'za:[a-z]:\d+')


class TelegramFalso:
    """La API de bots simulada: anota cada llamada ``(método, datos)`` y contesta ``ok``."""

    def __init__(self):
        self.llamadas = []

    def __call__(self, url, json=None, timeout=None):   # noqa: A002 — la firma de requests.post
        metodo = url.rsplit('/', 1)[-1]
        self.llamadas.append((metodo, json or {}))
        respuesta = MagicMock(status_code=200)
        resultado = {'username': 'ZonaPruebaBot'} if metodo == 'getMe' else {'message_id': len(self.llamadas)}
        respuesta.json.return_value = {'ok': True, 'result': resultado}
        return respuesta

    def de(self, metodo):
        return [datos for m, datos in self.llamadas if m == metodo]

    def textos(self, chat_id=None):
        return [d['text'] for d in self.de('sendMessage') if chat_id is None or d['chat_id'] == chat_id]


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestBotDeLaZona(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.tg = TelegramFalso()
        self.startPatcher(patch(f'{MODULO}.requests.post', self.tg))
        self.brian = self.telegram(self.persona, self.persona2)   # el bot de Brian, también simulado
        self.partner, self.oficial, self.lead, self.caso, self.chat = self.caso_con_chat('Marta Zona', '61008001')
        self.caso.sudo().aviso_contesto_en = False
        self.brian.clear()
        self.Bot = self.env['dcasa.za.telegram.enlace']

    # -- ayudas ---------------------------------------------------------------------------------------------------

    def con_token(self):
        self.startPatcher(patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN_ZONA': TOKEN_DE_PRUEBA}))

    def vincular(self, usuario, chat_id='9001'):
        return self.Bot.sudo().create({'user_id': usuario.id, 'chat_id': chat_id, 'nombre': usuario.name})

    def nuestro(self, conv, minutos):
        return self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': f'bot.{conv.id}.{next(CONTADOR)}', 'direccion': 'saliente',
            'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Hola, ¿seguimos?', 'estado_envio': 'enviado',
            'ts': (fields.Datetime.now() + timedelta(minutes=minutos)).replace(microsecond=0)})

    def contesta(self):
        self.nuestro(self.chat, 5)
        self.del_cliente(self.chat, 'Sí, la quiero en gris', minutos=6)

    def boton(self, data, chat_id='9001'):
        return self.Bot._procesar_update({'update_id': next(CONTADOR), 'callback_query': {
            'id': f'cb{next(CONTADOR)}', 'data': data, 'from': {'id': int(chat_id)},
            'message': {'message_id': 7, 'chat': {'id': int(chat_id), 'type': 'private'}}}})

    def escribe(self, texto, chat_id='9001'):
        return self.Bot._procesar_update({'update_id': next(CONTADOR), 'message': {
            'message_id': next(CONTADOR), 'text': texto, 'from': {'id': int(chat_id), 'first_name': 'Pamela'},
            'chat': {'id': int(chat_id), 'type': 'private'}}})

    def al_cliente(self, texto):
        return self.mensajes_de(self.chat).filtered(lambda m: m.direccion == 'saliente' and texto in (m.texto or ''))

    # -- a dónde va el aviso -----------------------------------------------------------------------------------------

    def test_sin_token_va_por_brian_sin_botones(self):
        self.vincular(self.persona)
        self.contesta()
        self.assertEqual(len([t for _c, t in self.brian if 'Contestó' in t]), 1)
        self.assertFalse(self.tg.llamadas, 'sin el token nada sale por el bot de la Zona')

    def test_con_token_va_por_el_bot_de_la_zona_con_botones(self):
        self.con_token()
        self.vincular(self.persona)
        self.contesta()
        self.assertFalse([t for _c, t in self.brian if 'Contestó' in t], 'no le llega dos veces')
        envio = [d for d in self.tg.de('sendMessage') if 'Contestó' in d['text']]
        self.assertEqual(len(envio), 1)
        self.assertEqual(envio[0]['chat_id'], '9001')
        self.assertNotIn('Ábrelo en CRM', envio[0]['text'])
        botones = [b for fila in envio[0]['reply_markup']['inline_keyboard'] for b in fila]
        datos = [b['callback_data'] for b in botones if 'callback_data' in b]
        self.assertEqual(datos, [f'za:r:{self.caso.id}', f'za:s:{self.caso.id}', f'za:d:{self.caso.id}'])
        self.assertTrue(all(CALLBACK_SOLO_IDS.fullmatch(d) for d in datos), 'los botones solo llevan ids')
        self.assertIn(f'/odoo/zona-de-ataque-casos/{self.caso.id}', [b.get('url') for b in botones][-1])

    def test_con_token_quien_no_lo_vinculo_sigue_por_brian(self):
        self.con_token()
        self.contesta()
        self.assertEqual(len([t for _c, t in self.brian if 'Contestó' in t]), 1)
        self.assertFalse(self.tg.de('sendMessage'))

    def test_venta_web_con_ver_pedido(self):
        orden = self.env['sale.order'].create({'partner_id': self.partner.id})
        despues = []
        self.startPatcher(patch.object(type(self.Bot), '_mandar_despues',
                                       lambda _s, chats, texto, botones=None: despues.append((chats, texto, botones))))
        por_brian = []
        self.startPatcher(patch.object(SaleOrderPagoWeb, '_dcasa_telegram_despues',
                                       lambda _o, usuarios, texto: por_brian.append(usuarios) or len(usuarios)))
        # Sin token: por Brian, a toda la Zona.
        self.env['sale.order']._za_mandar_a_la_zona('🛒 Venta web nueva', orden)
        self.assertFalse(despues)
        self.assertIn(self.persona, por_brian[-1])
        # Con token: quien lo vinculó, por la Zona con «Ver pedido»; quien no, por Brian.
        self.con_token()
        self.vincular(self.persona)
        por_brian.clear()
        self.env['sale.order']._za_mandar_a_la_zona('💰 Entró un pago', orden)
        self.assertEqual(despues[0][0], ['9001'])
        self.assertEqual(despues[0][2][0][0]['text'], '👀 Ver pedido')
        self.assertTrue(despues[0][2][0][0]['url'].endswith(f'/odoo/sale.order/{orden.id}'))
        self.assertNotIn(self.persona, por_brian[-1])
        self.assertIn(self.persona2, por_brian[-1])

    # -- vincular y conectar ---------------------------------------------------------------------------------------

    def test_vincular_con_start(self):
        self.con_token()
        accion = self.env['res.users'].with_user(self.persona).browse(self.persona.id)\
            .action_dcasa_za_vincular_telegram()
        codigo = re.search(r'/start (\d{6})', accion['params']['message']).group(1)
        self.escribe(f'/start {codigo}', chat_id='9100')
        enlace = self.Bot.sudo().search([('chat_id', '=', '9100')])
        self.assertEqual(enlace.user_id, self.persona)
        self.assertIn('quedó vinculado', self.tg.textos('9100')[-1])
        # Un código vale una vez.
        self.escribe(f'/start {codigo}', chat_id='9200')
        self.assertFalse(self.Bot.sudo().search([('chat_id', '=', '9200')]))

    def test_vincular_solo_la_zona_y_gerencia(self):
        with self.assertRaises(AccessError):
            self.env['res.users'].with_user(self.vendedora2).browse(self.vendedora2.id)\
                .action_dcasa_za_vincular_telegram()
        with self.assertRaises(UserError):
            self.env['res.users'].with_user(self.persona).browse(self.persona2.id).action_dcasa_za_vincular_telegram()

    def test_conectar_solo_gerencia_y_a_proposito(self):
        with self.assertRaises(AccessError):
            self.za.with_user(self.persona).action_conectar_bot_zona()
        with self.assertRaises(UserError):   # sin token
            self.za.with_user(self.admin).action_conectar_bot_zona()
        self.con_token()
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://dcasa.example')
        self.assertFalse(self.tg.de('setWebhook'), 'nada registra el webhook solo')
        self.za.with_user(self.admin).action_conectar_bot_zona()
        registro = self.tg.de('setWebhook')
        self.assertEqual(len(registro), 1)
        secreto = self.Bot._secreto()
        self.assertTrue(secreto)
        self.assertEqual(registro[0]['url'], f'https://dcasa.example/zona/telegram/{secreto}')
        self.assertEqual(registro[0]['secret_token'], secreto)
        self.assertEqual(self.Bot._nombre_bot(), '@ZonaPruebaBot')

    # -- los botones -----------------------------------------------------------------------------------------------

    def test_responder_manda_por_el_mismo_camino_de_la_pantalla(self):
        self.con_token()
        self.vincular(self.persona)
        self.boton(f'za:r:{self.caso.id}')
        self.assertIn('Escribe ahora', self.tg.textos('9001')[-1])
        self.assertTrue(self.tg.de('answerCallbackQuery'))
        self.escribe('Claro, te la aparto hoy mismo.')
        self.assertEqual(len(self.al_cliente('te la aparto hoy mismo')), 1)
        self.assertEqual(self.al_cliente('te la aparto')[0].usuario_id, self.persona, 'sale como la persona')
        self.assertEqual(self.tg.textos('9001')[-1], 'Enviado ✅')
        self.assertTrue(self.guardia.called, 'pasó por la guardia de salida')
        # Lo siguiente ya no va al cliente: hay que volver a tocar «Responder».
        self.escribe('Esto es para mí')
        self.assertFalse(self.al_cliente('Esto es para mí'))

    def test_responder_respeta_no_contactar(self):
        self.con_token()
        self.vincular(self.persona)
        self.boton(f'za:r:{self.caso.id}')
        self.partner.sudo().dcasa_no_contactar = True
        self.escribe('Hola de nuevo')
        self.assertFalse(self.al_cliente('Hola de nuevo'))
        self.assertTrue(self.tg.textos('9001')[-1].startswith('No se mandó'))

    def test_responder_respeta_el_boton_rojo(self):
        self.con_token()
        self.vincular(self.persona)
        self.boton(f'za:r:{self.caso.id}')
        self.za.sudo()._pausar(self.admin, aviso=False)
        self.escribe('Hola de nuevo')
        self.assertFalse(self.al_cliente('Hola de nuevo'))
        self.assertTrue(self.tg.textos('9001')[-1].startswith('No se mandó'))

    def test_sugerencia_enviar_asi_y_no(self):
        self.con_token()
        self.vincular(self.persona)
        versiones = {'ok': True, 'versiones': [{'tono': 'suave', 'texto': 'Hola Marta, ¿cómo vas?'},
                                               {'tono': 'medio', 'texto': 'Hola Marta, ¿seguimos con la cama?'}],
                     'avisos': [], 'modelo': '', 'causa': None}
        self.startPatcher(patch.object(type(self.Caso), '_za_versiones', return_value=versiones))
        self.boton(f'za:s:{self.caso.id}')
        ultimo = self.tg.de('sendMessage')[-1]
        self.assertIn('¿seguimos con la cama?', ultimo['text'], 'la versión «medio»')
        datos = [b['callback_data'] for b in ultimo['reply_markup']['inline_keyboard'][0]]
        self.assertEqual(datos, [f'za:e:{self.caso.id}', f'za:n:{self.caso.id}'])
        self.boton(f'za:n:{self.caso.id}')
        self.assertFalse(self.al_cliente('seguimos con la cama'))
        self.boton(f'za:e:{self.caso.id}')   # ya se resolvió con «No»: no manda nada
        self.assertFalse(self.al_cliente('seguimos con la cama'))
        self.boton(f'za:s:{self.caso.id}')
        self.boton(f'za:e:{self.caso.id}')
        self.assertEqual(len(self.al_cliente('seguimos con la cama')), 1)
        self.assertEqual(self.tg.textos('9001')[-1], 'Enviado ✅')

    def test_sugerencia_respeta_no_contactar(self):
        self.con_token()
        self.vincular(self.persona)
        versiones = {'ok': True, 'versiones': [{'tono': 'medio', 'texto': 'Hola Marta, ¿seguimos?'}],
                     'avisos': [], 'modelo': '', 'causa': None}
        self.startPatcher(patch.object(type(self.Caso), '_za_versiones', return_value=versiones))
        self.boton(f'za:s:{self.caso.id}')
        self.partner.sudo().dcasa_no_contactar = True
        self.boton(f'za:e:{self.caso.id}')
        self.assertFalse(self.al_cliente('¿seguimos?'))
        self.assertTrue(self.tg.textos('9001')[-1].startswith('No se mandó'))

    def test_devolver_a_juan(self):
        self.con_token()
        self.vincular(self.persona)
        self.Caso.with_user(self.persona).za_tomar(self.caso.id)
        self.assertEqual(self.caso.reclamado_por, self.persona)
        self.boton(f'za:d:{self.caso.id}')
        self.caso.invalidate_recordset()
        self.assertFalse(self.caso.reclamado_por)
        self.assertEqual(self.caso.atiende, 'juan')
        self.assertIn('Juan vuelve', self.tg.textos('9001')[-1])

    def test_devolver_respeta_el_turno_de_otra_persona(self):
        self.con_token()
        self.vincular(self.persona)
        self.Caso.with_user(self.persona2).za_tomar(self.caso.id)
        self.boton(f'za:d:{self.caso.id}')
        self.assertEqual(self.caso.reclamado_por, self.persona2)
        self.assertIn('Lo atiende', self.tg.textos('9001')[-1])

    def test_un_chat_que_no_conocemos_se_ignora(self):
        self.con_token()
        self.boton(f'za:r:{self.caso.id}', chat_id='5555')
        self.escribe('Hola', chat_id='5555')
        self.boton(f'za:d:{self.caso.id}', chat_id='5555')
        self.assertFalse(self.tg.de('sendMessage'), 'ni una palabra a un chat desconocido')
        self.assertEqual(len(self.tg.de('answerCallbackQuery')), 2, 'el botón se contesta igual')
        self.assertFalse(self.caso.reclamado_por)

    def test_quien_ya_no_es_de_la_zona_queda_fuera(self):
        self.con_token()
        enlace = self.vincular(self.vendedora2, chat_id='9300')   # (vinculado a mano: una vendedora no podría)
        self.boton(f'za:r:{self.caso.id}', chat_id='9300')
        self.escribe('Hola', chat_id='9300')
        self.assertFalse(self.tg.de('sendMessage'))
        self.assertFalse(enlace.activo, 'el enlace se apaga')
        self.assertFalse(self.al_cliente('Hola'))

    def test_un_boton_desde_otro_remitente_se_ignora(self):
        self.con_token()
        self.vincular(self.persona)
        self.Bot._procesar_update({'update_id': next(CONTADOR), 'callback_query': {
            'id': 'cb-ajeno', 'data': f'za:d:{self.caso.id}', 'from': {'id': 1234},
            'message': {'message_id': 7, 'chat': {'id': 9001, 'type': 'private'}}}})
        self.assertFalse(self.tg.de('sendMessage'))


@tagged('post_install', '-at_install')
class TestWebhookDeLaZona(HttpCase):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.telegram_secreto', 'secreto-zona-prueba')
        self.procesados = []
        Enlace = type(self.env['dcasa.za.telegram.enlace'])
        self.startPatcher(patch.object(Enlace, '_procesar_update',
                                       lambda _s, update: self.procesados.append(update) or True))

    def post(self, secreto, encabezado):
        cabeceras = {'Content-Type': 'application/json'}
        if encabezado is not None:
            cabeceras['X-Telegram-Bot-Api-Secret-Token'] = encabezado
        return self.url_open(f'/zona/telegram/{secreto}', data=json.dumps({'update_id': 1}), headers=cabeceras)

    def test_el_secreto_se_compara_en_la_ruta_y_en_el_encabezado(self):
        self.assertEqual(self.post('otro', 'secreto-zona-prueba').status_code, 404)
        self.assertEqual(self.post('secreto-zona-prueba', 'otro').status_code, 404)
        self.assertEqual(self.post('secreto-zona-prueba', None).status_code, 404)
        self.assertFalse(self.procesados)
        respuesta = self.post('secreto-zona-prueba', 'secreto-zona-prueba')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.procesados, [{'update_id': 1}])

    def test_sin_secreto_no_hay_ruta(self):
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.telegram_secreto', '')
        with patch.dict(os.environ, {'ZONA_TELEGRAM_SECRETO': ''}):
            self.assertEqual(self.post('x', 'x').status_code, 404)
        self.assertFalse(self.procesados)


@tagged('post_install', '-at_install')
class TestBotDeLaZonaSinRuido(AgenteZaCase):
    """Un aviso que falla en el bot de la Zona nunca frena la llegada del mensaje del cliente."""

    @freeze_time(AHORA)
    def test_un_error_del_bot_no_frena_el_mensaje(self):
        self.startPatcher(patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN_ZONA': TOKEN_DE_PRUEBA}))
        self.telegram(self.persona)
        _p, _o, _l, caso, chat = self.caso_con_chat('Lucía Zona', '61008002')
        caso.sudo().aviso_contesto_en = False
        self.env['dcasa.za.telegram.enlace'].sudo().create({'user_id': self.persona.id, 'chat_id': '9400'})
        self.Mensaje.create({
            'conversacion_id': chat.id, 'id_mensaje': f'ruido.{next(CONTADOR)}', 'direccion': 'saliente',
            'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Hola', 'estado_envio': 'enviado',
            'ts': (fields.Datetime.now() + timedelta(minutes=5)).replace(microsecond=0)})
        with patch(f'{MODULO}.requests.post', side_effect=ValueError('prueba')), \
                mute_logger(MODULO, 'odoo.addons.dcasa_zona_ataque.models.avisos_al_instante'):
            _conv, mensaje, creado = self.del_cliente(chat, 'Hola', minutos=6)
        self.assertTrue(creado and mensaje.exists())
