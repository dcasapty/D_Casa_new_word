"""El WhatsApp interno (docs/WHATSAPP_INTERNO.md): el directorio, lo que entra, lo que sale y «Solo interno». Los
números son inventados (6000-00xx)."""
import itertools
import json
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time
from psycopg2.errors import UniqueViolation

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

from ..models.wa_interno import MAX_AYUDAS_POR_HORA
from .common import TOKEN_ODOO, JuanCase, respuesta_http

AHORA = '2026-12-07 15:00:00'   # lunes, 10:00 a. m. en Panamá
DE_NOCHE = '2026-12-08 03:00:00'
NUMERO, NUMERO_2, DE_AFUERA = '50760000001', '50760000002', '50760000099'
_numero = itertools.count(1)
CONECTADO = {'consultado': True, 'conectado': True, 'bloqueado': False, 'detalle': ''}


class InternoCase(JuanCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerencia = new_test_user(cls.env, login='wa_gerencia', name='Gerencia Interna',
                                     groups='base.group_user,dcasa_base.group_gerencia')
        cls.Interno = cls.env['dcasa.wa.interno']
        cls.Cola = cls.env['dcasa.wa.interno.mensaje']
        cls.fila = cls.Interno.create({'usuario_id': cls.gerencia.id, 'celular': '6000-0001'})

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()
        self.qr = dict(CONECTADO)
        parche = patch.object(type(self.Conversacion), '_dcasa_qr_estado', lambda _s, timeout=None: dict(self.qr))
        parche.start()
        self.addCleanup(parche.stop)

    def encender(self, solo=False):
        self.ajustes.write({'qr_interno_activo': True, 'qr_solo_interno': solo})

    def llega(self, texto='hola', numero=NUMERO, **extra):
        datos = {'id_externo': numero, 'id_mensaje': f'wa.{next(_numero)}', 'texto': texto,
                 'tipo': 'texto', 'propio': False, 'reenviado': False, 'ts': fields.Datetime.now(), **extra}
        return self.Interno._recibir(datos)

    def salieron(self, ruta='/odoo/enviar'):
        """Los cuerpos que recibió el Worker en esa ruta."""
        return [c.kwargs['json'] for c in self.worker.call_args_list if c.args[1].endswith(ruta)]


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestDirectorio(InternoCase):

    def test_solo_gerencia_y_administradores_lo_ven_y_lo_cambian(self):
        admin = new_test_user(self.env, login='wa_admin', groups='base.group_user,base.group_system')
        for usuario in (self.gerencia, admin):
            self.fila.with_user(usuario).write({'orden': 5})
        agente = new_test_user(self.env, login='wa_agente', groups='base.group_user,dcasa_base.group_gerencia,'
                                                                  'dcasa_brian.group_agente_ia')
        for usuario in (self.vendedora, self.interno, self.gerente, agente):
            with self.assertRaises(AccessError, msg=usuario.login):
                self.fila.with_user(usuario).write({'celular': '6000-0009'})
            with self.assertRaises(AccessError, msg=usuario.login):
                self.Interno.with_user(usuario).create({'usuario_id': usuario.id, 'celular': '6000-0008'})
        for usuario in (self.vendedora, self.gerente):
            with self.assertRaises(AccessError):
                self.fila.with_user(usuario).read(['celular'])
            with self.assertRaises(AccessError):
                self.ajustes.with_user(usuario).write({'qr_interno_activo': True})
        with self.assertRaises(AccessError):
            self.ajustes.with_user(agente).write({'qr_interno_activo': True})

    def test_numero_valido_y_de_una_sola_persona(self):
        for malo in ('123', 'hola', '', '2222'):
            with self.assertRaises(ValidationError, msg=malo):
                self.Interno.create({'usuario_id': self.vendedora.id, 'celular': malo})
        with self.assertRaises(ValidationError):
            self.Interno.create({'usuario_id': self.portal.id, 'celular': '6000-0007'})
        with self.assertRaises(UniqueViolation), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.Interno.create({'usuario_id': self.vendedora.id, 'celular': '+507 6000 0001'})

    def test_el_numero_se_compara_completo(self):
        self.assertEqual(self.Interno._de_numero(NUMERO), self.fila)
        for otro in ('60000001', '150760000001', '15076000001', f'{NUMERO}@lid', f'{NUMERO}@s.whatsapp.net',
                     f'{NUMERO}-1@g.us', f'00{NUMERO}', f'+{NUMERO}', '5076000000', '', None, 50760000001,
                     '13060000001', '50660000001'):
            self.assertFalse(self.Interno._de_numero(otro), repr(otro))

    def test_un_usuario_archivado_deja_de_estar(self):
        self.gerencia.active = False
        self.assertFalse(self.Interno._de_numero(NUMERO))
        self.assertFalse(self.Interno._de_usuario(self.gerencia))
        self.assertEqual(self.Interno._numeros(), [])

    def test_apagado_de_fabrica_y_la_configuracion_de_juan_no_cambia(self):
        self.assertFalse(self.ajustes.qr_interno_activo or self.ajustes.qr_solo_interno)
        self.assertNotIn('qr_interno', self.ajustes.como_json())
        self.encender()
        self.assertEqual(self.ajustes.como_json()['qr_interno'],
                         {'activo': True, 'solo_interno': False, 'numeros': [NUMERO]})

    def test_solo_interno_necesita_el_whatsapp_interno(self):
        with self.assertRaises(ValidationError):
            self.ajustes.write({'qr_solo_interno': True})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEntra(InternoCase):

    def test_apagado_o_de_otro_numero_sigue_el_camino_de_siempre(self):
        self.assertEqual(self.llega(), {'interno': False})
        self.encender()
        self.assertEqual(self.llega(numero=DE_AFUERA), {'interno': False})
        self.assertFalse(self.Cola.search([]))

    def test_se_atiende_sin_chat_ni_oportunidad(self):
        self.encender()
        antes = (self.Conversacion.search_count([]), self.env['crm.lead'].search_count([]))
        self.assertEqual(self.llega('¿qué hay?'), {'interno': True, 'accion': 'ayuda'})
        self.assertEqual((self.Conversacion.search_count([]), self.env['crm.lead'].search_count([])), antes)
        self.Cola._cron_enviar()
        self.assertEqual([s['id_externo'] for s in self.salieron()], [NUMERO])

    def test_repetido_y_lo_que_escribe_el_propio_telefono_no_hacen_nada(self):
        self.encender()
        self.llega(id_mensaje='wa.uno')
        self.assertEqual(self.llega(id_mensaje='wa.uno')['accion'], 'duplicado')
        self.assertEqual(self.llega(propio=True)['accion'], 'propio')
        self.assertEqual(self.Cola.search_count([('direccion', '=', 'entrante')]), 1)

    def test_la_ayuda_tiene_tope_por_hora(self):
        """Dos teléfonos con respuesta automática no se contestan para siempre."""
        self.encender()
        for _ in range(MAX_AYUDAS_POR_HORA + 5):
            self.llega('Mensaje automático: ahora no puedo contestar')
        self.assertEqual(self.Cola.search_count([('clase', '=', 'ayuda')]), MAX_AYUDAS_POR_HORA)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSale(InternoCase):

    def test_solo_a_quien_esta_en_el_directorio(self):
        self.assertFalse(self.Cola._poner(self.gerencia, 'Hola'), 'apagado')
        self.encender()
        self.assertFalse(self.Cola._poner(self.vendedora, 'Hola'), 'no está en el directorio')
        mensaje = self.Cola._poner(self.gerencia, 'Hola')
        self.assertEqual((mensaje.celular, mensaje.estado), (NUMERO, 'pendiente'))
        self.assertFalse(self.worker.called, 'nada sale dentro de la operación que avisa')
        self.Cola._cron_enviar()
        self.assertEqual(mensaje.estado, 'enviado')
        cuerpo = self.salieron()[0]
        self.assertEqual((cuerpo['canal'], cuerpo['interno'], cuerpo['id_envio']),
                         ('whatsapp_qr', True, mensaje.id_mensaje))

    def test_si_cambia_de_numero_antes_de_salir_no_sale_al_viejo(self):
        self.encender()
        mensaje = self.Cola._poner(self.gerencia, 'Hola')
        self.fila.celular = '6000-0005'
        self.Cola._cron_enviar()
        self.assertEqual(mensaje.estado, 'cancelado')
        self.assertFalse(self.salieron())

    def test_el_candado_no_deja_salir_un_interno_a_otro_numero(self):
        self.encender()
        resultado = self.env['dcasa.juan.cliente'].enviar('whatsapp_qr', DE_AFUERA, texto='x', interno=True)
        self.assertEqual((resultado['ok'], resultado['estado_http']), (False, 422))
        self.assertFalse(self.worker.called)

    def test_con_el_qr_caido_queda_pendiente_y_sale_al_volver(self):
        self.encender()
        mensaje = self.Cola._poner(self.gerencia, 'Hola')
        for caido in ({'conectado': False}, {'conectado': False, 'bloqueado': True}):
            self.qr.update(caido)
            self.assertEqual(self.Cola._cron_enviar(), 0)
            self.assertEqual(mensaje.estado, 'pendiente')
        self.qr = dict(CONECTADO)
        self.Cola._cron_enviar()
        self.assertEqual(mensaje.estado, 'enviado')

    def test_el_worker_no_contesta_reintenta_con_la_misma_llave_y_en_orden(self):
        self.encender()
        uno, dos = self.Cola._poner(self.gerencia, 'Uno'), self.Cola._poner(self.gerencia, 'Dos')
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'caído'}, 502)
        with mute_logger('odoo.addons.dcasa_conversaciones.models.cliente_worker'):
            self.Cola._cron_enviar()
        self.assertEqual((uno.estado, uno.intentos, dos.estado, dos.intentos), ('pendiente', 1, 'pendiente', 0))
        self.assertTrue(uno._pudo_salir(), 'no se sabe si llegó')
        self.worker.return_value = respuesta_http({'ok': True, 'id_mensaje': 'x'})
        with freeze_time(fields.Datetime.to_datetime(AHORA) + timedelta(minutes=3)):
            self.Cola._cron_enviar()
        self.assertEqual((uno.estado, dos.estado), ('enviado', 'enviado'))
        self.assertEqual([s['texto'] for s in self.salieron()], ['Uno', 'Uno', 'Dos'])
        self.assertEqual(len({s['id_envio'] for s in self.salieron()}), 2)

    def test_un_aviso_espera_el_horario_y_una_respuesta_no(self):
        self.encender()
        with freeze_time(DE_NOCHE):
            aviso = self.Cola._poner(self.gerencia, 'Aviso')
            respuesta = self.Cola._poner(self.gerencia, 'Respuesta', clase='respuesta')
            self.Cola._cron_enviar()
            self.assertEqual((aviso.estado, respuesta.estado), ('pendiente', 'enviado'))

    def test_usa_el_ritmo_del_qr_y_cuenta_en_sus_topes(self):
        self.encender()
        self.ajustes.write({'qr_ritmo_activo': True, 'qr_tope_hora': 1})
        uno, dos = self.Cola._poner(self.gerencia, 'Uno'), self.Cola._poner(self.gerencia, 'Dos')
        respuesta = self.Cola._poner(self.gerencia, 'Tres', clase='respuesta')
        self.Cola._cron_enviar()
        self.assertEqual((uno.estado, dos.estado, respuesta.estado), ('enviado', 'pendiente', 'enviado'))
        self.assertEqual(len(self.Mensaje._ritmo_estado()['en_hora']), 2, 'lo de los clientes también espera por estos')

    def test_apagar_cancela_lo_pendiente(self):
        self.encender()
        mensaje = self.Cola._poner(self.gerencia, 'Hola')
        self.ajustes.qr_interno_activo = False
        self.Cola._cron_enviar()
        self.assertEqual(mensaje.estado, 'cancelado')
        self.assertFalse(self.salieron())


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSoloInterno(InternoCase):

    def chat(self, numero=DE_AFUERA):
        return self.conversacion('Hola', id_externo=numero, ts=fields.Datetime.now())

    def test_apagado_todo_sale_como_siempre(self):
        conv = self.chat()
        self.encender()
        self.assertEqual(conv._dcasa_qr_vedado(), '')
        self.assertTrue(self.ajustes.canal_activo('whatsapp_qr'))
        resultado = self.Conversacion.with_user(self.vendedora).enviar_respuesta(conv.id, 'Hola, sí hay')
        self.assertTrue(resultado['enviado'])
        self.assertNotIn('interno', self.salieron()[0])
        self.assertFalse(self.Cola.search([('clase', '=', 'oficial')]))

    def test_el_candado_cierra_cada_ruta_del_worker(self):
        self.encender(solo=True)
        Cliente = self.env['dcasa.juan.cliente']
        for resultado in (Cliente.enviar('whatsapp_qr', DE_AFUERA, texto='x'),
                          Cliente.enviar_plantilla('whatsapp_qr', DE_AFUERA, 'p', 'es', []),
                          Cliente.pedir_seguimiento(1, 'whatsapp_qr', DE_AFUERA, 1),
                          Cliente.with_context(dcasa_qr_permiso_oficial=True).enviar('whatsapp_qr', DE_AFUERA,
                                                                                     texto='x')):
            self.assertEqual((resultado['ok'], resultado['estado_http']), (False, 422))
            self.assertIn('WhatsApp oficial', resultado['error'])
        self.assertFalse(self.worker.called)
        self.assertTrue(Cliente.enviar('whatsapp_qr', NUMERO, texto='x')['ok'], 'a un trabajador sí')
        self.assertTrue(Cliente.enviar('whatsapp_cloud', DE_AFUERA, texto='x')['ok'], 'el oficial no cambia')

    def test_conversaciones_lo_dice_al_escribir_y_al_programar(self):
        conv = self.chat()
        self.encender(solo=True)
        Conv = self.Conversacion.with_user(self.vendedora)
        for kw in ({}, {'programar_para': '2026-12-07T20:00:00Z'}):
            with self.assertRaisesRegex(UserError, 'WhatsApp oficial'):
                Conv.enviar_respuesta(conv.id, 'Hola', **kw)
        self.assertEqual(self.Conversacion._dcasa_qr_disponible()[0], False)
        with self.assertRaisesRegex(UserError, 'WhatsApp oficial'):
            self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(conv.partner_id, 'Hola', 'manual')
        self.assertFalse(self.salieron())

    def test_lo_que_ya_estaba_en_camino_no_sale(self):
        conv = self.chat()
        por_enviar = conv._crear_mensaje_de_odoo('Pendiente', usuario=self.vendedora)
        programado = conv._crear_mensaje_de_odoo('Programado', usuario=self.vendedora,
                                                 programado_para=fields.Datetime.now() + timedelta(minutes=5))
        en_fila = conv._crear_mensaje_de_odoo('En fila', usuario=self.vendedora)
        en_fila._ritmo_dejar_en_fila(fields.Datetime.now())
        self.encender(solo=True)
        with freeze_time(fields.Datetime.now() + timedelta(minutes=10)):
            self.Mensaje._cron_reintentar_envios()
            self.Mensaje._cron_enviar_programados()
            self.Mensaje._cron_ritmo_qr()
        self.assertEqual(por_enviar.estado_envio, 'fallido')
        self.assertIn('WhatsApp oficial', por_enviar.error_envio)
        self.assertEqual((programado.tipo, en_fila.tipo), ('nota', 'nota'), 'quedan dichos en el chat, sin salir')
        self.assertFalse(self.salieron())
        por_enviar.with_user(self.vendedora).action_reintentar()
        self.assertFalse(self.salieron())

    def test_juan_no_contesta_ni_da_seguimiento(self):
        conv = self.chat()
        self.encender(solo=True)
        self.assertFalse(conv._estado_para_worker()['bot_activo'])
        self.assertFalse(self.Conversacion._estado_sin_conversacion('whatsapp_qr')['bot_activo'])
        self.assertTrue(conv._motivo_sin_seguimiento())
        self.assertTrue(self.ajustes.como_json()['canales_activos']['whatsapp_qr'], 'el canal sigue recibiendo')

    def test_un_cliente_recibe_el_enlace_una_vez_al_dia_y_el_equipo_lo_ve(self):
        self.env['website'].search([], order='sequence, id', limit=1).dcasa_whatsapp_number = '6000-0077'
        self.encender(solo=True)
        conv = self.chat()
        self.conversacion('¿Hay alguien?', id_externo=DE_AFUERA, ts=fields.Datetime.now())
        self.Cola._cron_enviar()
        salidas = self.salieron()
        self.assertEqual([(s['id_externo'], s['autor']) for s in salidas], [(DE_AFUERA, 'bot')])
        self.assertIn('phone=50760000077', salidas[0]['texto'])
        self.assertNotIn('interno', salidas[0])
        self.assertEqual(self.Mensaje.search_count([('conversacion_id', '=', conv.id), ('autor', '=', 'cliente')]), 2)
        self.assertTrue(conv.traspaso_sin_atender_desde, 'espera a una persona, no a Juan')
        with freeze_time('2026-12-08 15:00:00'):
            self.conversacion('Buenas', id_externo=DE_AFUERA, ts=fields.Datetime.now())
        self.assertEqual(self.Cola.search_count([('clase', '=', 'oficial')]), 2)

    def test_a_quien_pidio_que_no_le_escriban_no_se_le_manda(self):
        self.chat().partner_id.dcasa_no_contactar = True
        self.encender(solo=True)
        self.chat()
        self.assertFalse(self.Cola.search([('clase', '=', 'oficial')]))


@tagged('post_install', '-at_install')
class TestApiInterno(HttpCase, InternoCase):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('dcasa_conversaciones.juan_odoo_token', TOKEN_ODOO)

    def pedir(self, ruta, cuerpo=None, token=TOKEN_ODOO):
        respuesta = self.url_open(f'/dcasa/juan/v1/{ruta}', data=json.dumps(cuerpo) if cuerpo else None, headers={
            'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
        return respuesta.status_code, respuesta.json()

    def cuerpo(self, **extra):
        return {'id_externo': NUMERO, 'id_mensaje': 'wa.api.1', 'tipo': 'texto', 'texto': '1', 'propio': False,
                'reenviado': False, 'ts': fields.Datetime.now().isoformat() + 'Z', **extra}

    def test_la_ruta_exige_el_token_y_valida(self):
        self.encender()
        self.assertEqual(self.pedir('interno', self.cuerpo(), token='x' * 40)[0], 401)
        for malo in ({'id_mensaje': ''}, {'tipo': 'otro'}, {'propio': 'no'}, {'ts': 'ayer'}, {'ts': None},
                     {'id_externo': f'{NUMERO}@lid'}, {'id_externo': '123-456@g.us'}):
            self.assertEqual(self.pedir('interno', self.cuerpo(**malo))[0], 400, malo)
        self.assertEqual(self.pedir('interno', self.cuerpo())[1], {'ok': True, 'interno': True, 'accion': 'ayuda'})
        self.assertEqual(self.pedir('interno', self.cuerpo())[1]['accion'], 'duplicado')
        self.assertEqual(self.pedir('interno', self.cuerpo(id_externo=DE_AFUERA))[1], {'ok': True, 'interno': False})

    def test_si_juan_todavia_no_lo_sabe_tampoco_abre_un_chat(self):
        """Juan guarda su configuración un minuto: un número recién agregado le puede llegar a él."""
        self.encender()
        mensaje = {'canal': 'whatsapp_qr', 'id_externo': NUMERO, 'id_mensaje': 'wa.api.2', 'direccion': 'entrante',
                   'autor': 'cliente', 'texto': 'hola'}
        estado, datos = self.pedir('mensaje', mensaje)
        self.assertEqual((estado, datos['conversacion_id'], datos['bot_activo'], datos['estado']),
                         (200, None, False, 'humano'))
        self.assertFalse(self.pedir(f'estado?canal=whatsapp_qr&id_externo={NUMERO}')[1]['bot_activo'])
        self.assertFalse(self.Conversacion.search([('id_externo', '=', NUMERO)]))
