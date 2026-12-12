"""Avisar al equipo cuando el WhatsApp de seguimiento (el QR) se cae y cuando vuelve (2026-12-11).

Con reloj falso: ninguna prueba espera de verdad, ni habla con Telegram ni con el Worker ni le escribe a un cliente.
"""
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from ..models import seguimiento_qr_caida as C
from .common import JuanCase
from .test_seguir_qr import SALUD_QR, SALUD_QR_CAIDO

AHORA = datetime(2026, 12, 11, 15, 0, 0)
CAIDO = {'consultado': True, 'conectado': False, 'bloqueado': False,
         'detalle': 'desconectado hace 4 min (se reintenta solo)'}
CONECTADO = {'consultado': True, 'conectado': True, 'bloqueado': False, 'detalle': ''}
SIN_WORKER = {'consultado': False, 'conectado': False, 'bloqueado': False, 'detalle': ''}
BLOQUEADO = {'consultado': True, 'conectado': False, 'bloqueado': True,
             'detalle': 'bloqueado: WhatsApp restringió o cerró la sesión'}


def minutos(n, segundos=0):
    return AHORA + timedelta(minutes=n, seconds=segundos)


class CaidaDelQrCase(JuanCase):

    def setUp(self):
        super().setUp()
        self.Ajustes = self.env['dcasa.juan.ajustes']
        self.ajustes.write({'qr_seguimiento_activo': True, 'qr_aviso_caida_minutos': 2})
        self.Enlace = self.env['brian.telegram.enlace'].sudo()
        # Gerencia y la persona de la Zona: unas con Telegram y otra sin él (le toca la tarea de Odoo).
        self.gerente2 = new_test_user(self.env, login='juan_gerente2', name='Gerente Sin Telegram',
                                      groups='base.group_user,sales_team.group_sale_manager')
        self.Enlace.create({'user_id': self.gerente.id, 'chat_id': '7770001'})
        self.enviar = MagicMock(return_value={'ok': True})
        parche = patch.object(type(self.Enlace), '_enviar', self.enviar)
        parche.start()
        self.addCleanup(parche.stop)

    def vigilar(self, estado, cuando):
        return self.ajustes._vigilar_conexion_qr(estado=estado, ahora=cuando)

    def textos(self):
        return [llamada.args[1] for llamada in self.enviar.call_args_list]

    def chats(self):
        return [llamada.args[0] for llamada in self.enviar.call_args_list]

    def tareas(self, usuario):
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'dcasa.juan.ajustes'), ('res_id', '=', self.ajustes.id), ('user_id', '=', usuario.id),
            ('summary', '=', C.RESUMEN_DE_LA_TAREA)])

    def qr_por_enviar(self, texto='Hola, soy Ana de D\'CASA'):
        """Un mensaje nuestro por el QR que espera al puente (como los que dejó el Worker caído)."""
        conv = self.conversacion('Hola', canal='whatsapp_qr', id_externo='50761110001', nombre='Zzcliente Qr')
        return conv._crear_mensaje_de_odoo(texto, usuario=self.vendedora)


@tagged('post_install', '-at_install')
class TestAvisoDeCaidaDelQr(CaidaDelQrCase):

    def test_una_caida_corta_no_avisa_ni_al_caerse_ni_al_volver(self):
        self.assertIsNone(self.vigilar(CAIDO, AHORA))
        self.assertIsNone(self.vigilar(CAIDO, minutos(1)))
        self.assertEqual(self.vigilar(CONECTADO, minutos(1, 30)), 'breve')
        self.assertFalse(self.enviar.called)
        self.assertFalse(self.ajustes.qr_caido_desde, 'la caída corta no deja nada anotado')

    def test_pasado_el_umbral_avisa_una_sola_vez_por_telegram_y_tarea_al_que_no_lo_tiene(self):
        self.assertIsNone(self.vigilar(CAIDO, AHORA))
        self.assertIsNone(self.vigilar(CAIDO, minutos(1)))
        self.assertFalse(self.enviar.called, 'a 1 minuto todavía no')
        self.assertEqual(self.vigilar(CAIDO, minutos(2)), 'avisada')
        self.assertIn('7770001', self.chats(), 'Gerencia con Telegram recibe el aviso')
        texto = self.textos()[0]
        self.assertTrue(texto.startswith('🔌 El WhatsApp de seguimiento se desconectó\n'), texto)
        self.assertIn('Lleva 2 minutos sin conexión', texto)
        self.assertIn('desconectado hace 4 min (se reintenta solo)', texto)
        self.assertIn('CRM › Conexiones', texto)
        self.assertTrue(self.tareas(self.gerente2), 'quien no tiene Telegram recibe una tarea en Odoo')
        self.assertFalse(self.tareas(self.gerente), 'quien ya lo recibió por Telegram no necesita la tarea')
        notas = self.ajustes.message_ids.filtered(lambda m: 'se desconectó' in (m.body or ''))
        self.assertEqual(len(notas), 1, 'y una nota en los Ajustes de Juan')
        self.assertEqual(self.ajustes.qr_caida_avisada_en, minutos(2))

    def test_no_repite_el_aviso_cada_minuto_mientras_siga_caido(self):
        for n in range(0, 31):
            self.vigilar(CAIDO, minutos(n))
        enviados = [c for c in self.chats() if c == '7770001']
        self.assertEqual(len(enviados), 1, 'UN aviso por caída, no uno por minuto')
        self.assertEqual(len(self.tareas(self.gerente2)), 1)

    def test_al_volver_avisa_una_vez_cierra_las_tareas_y_limpia(self):
        for n in (0, 1, 2, 3):
            self.vigilar(CAIDO, minutos(n))
        self.enviar.reset_mock()
        self.assertEqual(self.vigilar(CONECTADO, minutos(12)), 'recuperada')
        (texto,) = [t for t, c in zip(self.textos(), self.chats(), strict=True) if c == '7770001']
        self.assertTrue(texto.startswith('✅ El WhatsApp de seguimiento volvió a conectarse\n'), texto)
        self.assertIn('Estuvo 12 minutos sin conexión', texto)
        self.assertFalse(self.tareas(self.gerente2), 'la tarea de «se desconectó» ya se dio por hecha')
        for campo in C.CAMPOS_DE_LA_CAIDA:
            self.assertFalse(self.ajustes[campo], campo)
        self.enviar.reset_mock()
        self.assertIsNone(self.vigilar(CONECTADO, minutos(13)), 'y conectado no vuelve a avisar nada')
        self.assertFalse(self.enviar.called)

    def test_una_caida_nueva_avisa_otra_vez(self):
        for n in (0, 2):
            self.vigilar(CAIDO, minutos(n))
        self.vigilar(CONECTADO, minutos(10))
        self.enviar.reset_mock()
        self.vigilar(CAIDO, minutos(50))
        self.assertEqual(self.vigilar(CAIDO, minutos(52)), 'avisada')
        self.assertEqual([c for c in self.chats() if c == '7770001'], ['7770001'])

    def test_los_minutos_son_un_ajuste(self):
        self.ajustes.qr_aviso_caida_minutos = 5
        self.vigilar(CAIDO, AHORA)
        self.assertIsNone(self.vigilar(CAIDO, minutos(4, 59)))
        self.assertEqual(self.vigilar(CAIDO, minutos(5)), 'avisada')
        self.assertIn('Lleva 5 minutos', self.textos()[0])

    def test_con_cero_minutos_no_avisa_nunca_pero_si_anota_la_caida(self):
        """«0 = no avisar» apaga el aviso, no la marca de la caída: con los seguimientos de Juan apagados, Juan
        retoma el seguimiento mientras el QR está caído y solo lo sabe por ``qr_caido_desde``."""
        self.ajustes.qr_aviso_caida_minutos = 0
        self.vigilar(CAIDO, AHORA)
        self.assertIsNone(self.vigilar(CAIDO, minutos(60)))
        self.assertFalse(self.enviar.called)
        self.assertEqual(self.ajustes.qr_caido_desde, AHORA)
        self.assertFalse(self.ajustes.qr_caida_avisada_en)
        self.assertEqual(self.vigilar(CONECTADO, minutos(61)), 'breve', 'al volver no hay nada que avisar')
        self.assertFalse(self.enviar.called)
        self.assertFalse(self.ajustes.qr_caido_desde, 'y la marca se limpia')

    def test_con_el_whatsapp_de_seguimiento_apagado_no_hay_nada_que_vigilar(self):
        self.vigilar(CAIDO, AHORA)
        self.ajustes.qr_seguimiento_activo = False
        self.assertIsNone(self.vigilar(CAIDO, minutos(30)))
        self.assertFalse(self.enviar.called)
        self.assertFalse(self.ajustes.qr_caido_desde, 'una caída vieja no dice nada: si lo encienden, es otra')

    def test_un_worker_que_no_contesta_tambien_es_no_salen_mensajes(self):
        self.vigilar(SIN_WORKER, AHORA)
        self.assertEqual(self.vigilar(SIN_WORKER, minutos(2)), 'avisada')
        self.assertIn('el Worker de Juan no contesta', self.textos()[0])

    def test_si_el_worker_no_esta_configurado_en_odoo_no_se_mira_nada(self):
        with patch.dict('os.environ', {'JUAN_URL': '', 'JUAN_WORKER_TOKEN': ''}):
            self.assertIsNone(self.ajustes._estado_del_qr_para_vigilar())
            self.assertIsNone(self.ajustes._vigilar_conexion_qr(ahora=AHORA))
        self.assertFalse(self.ajustes.qr_caido_desde)

    def test_un_bloqueo_de_whatsapp_se_dice_distinto_y_no_pide_reiniciar(self):
        self.vigilar(BLOQUEADO, AHORA)
        self.vigilar(BLOQUEADO, minutos(2))
        texto = self.textos()[0]
        self.assertIn('no lo reinicies', texto)
        self.assertNotIn('reconecta el número', texto)

    def test_dice_cuantos_mensajes_esperan_y_que_pasa_si_la_caida_se_alarga(self):
        self.qr_por_enviar()
        self.vigilar(CAIDO, AHORA)
        self.vigilar(CAIDO, minutos(2))
        texto = self.textos()[0]
        self.assertIn('Hay 1 mensajes por enviar: se reintentan solos cada 5 minutos', texto)
        self.assertIn('pasados unos 60 minutos sin conexión, quedan como «No se pudo enviar»', texto)

    def test_al_volver_dice_que_paso_con_los_mensajes_que_esperaban(self):
        mensaje = self.qr_por_enviar()
        self.vigilar(CAIDO, AHORA)
        self.vigilar(CAIDO, minutos(2))
        self.enviar.reset_mock()
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().write({
            'estado_envio': 'fallido', 'ultimo_intento': fields.Datetime.now() + timedelta(minutes=1)})
        self.vigilar(CONECTADO, minutos(70))
        texto = [t for t, c in zip(self.textos(), self.chats(), strict=True) if c == '7770001'][0]
        self.assertIn('1 mensajes quedaron sin salir mientras estuvo caído', texto)
        self.assertIn('Reintentar', texto)

    def test_si_telegram_falla_la_tarea_y_la_nota_igual_quedan_y_se_avisa_una_vez(self):
        self.enviar.side_effect = RuntimeError('Telegram caído')
        self.vigilar(CAIDO, AHORA)
        with mute_logger(C.__name__):
            self.assertEqual(self.vigilar(CAIDO, minutos(2)), 'avisada')
        self.assertTrue(self.tareas(self.gerente), 'sin Telegram que funcione, a Gerencia le toca la tarea')
        self.assertTrue(self.tareas(self.gerente2))
        self.assertIsNone(self.vigilar(CAIDO, minutos(3)))

    def test_la_persona_de_la_zona_tambien_recibe_el_aviso(self):
        grupo = self.env.ref(C.GRUPO_PERSONA_DE_LA_ZONA, raise_if_not_found=False)
        if not grupo:
            self.skipTest('dcasa_zona_ataque no está instalado en esta base')
        persona = new_test_user(self.env, login='juan_persona_zona', name='Persona Zona',
                                groups=f'base.group_user,{C.GRUPO_PERSONA_DE_LA_ZONA}')
        self.Enlace.create({'user_id': persona.id, 'chat_id': '7770002'})
        self.vigilar(CAIDO, AHORA)
        self.vigilar(CAIDO, minutos(2))
        self.assertIn('7770002', self.chats())
        self.assertIn('7770001', self.chats())

    def test_el_cron_con_reloj_falso_sigue_el_mismo_camino(self):
        self.configurar_worker()
        with patch.object(type(self.env['dcasa.juan.cliente']), 'salud', return_value=SALUD_QR_CAIDO) as salud, \
                freeze_time(AHORA):
            self.ajustes.invalidate_recordset()
            self.Ajustes._cron_vigilar_conexion_qr()
            self.assertFalse(self.enviar.called)
            with freeze_time(minutos(3)):
                self.Ajustes._cron_vigilar_conexion_qr()
            self.assertTrue(self.enviar.called)
            self.enviar.reset_mock()
            salud.return_value = SALUD_QR
            with freeze_time(minutos(6)):
                self.Ajustes._cron_vigilar_conexion_qr()
            self.assertIn('volvió a conectarse', self.textos()[0])

    def test_el_cron_nunca_falla_aunque_el_vigilante_se_rompa(self):
        with patch.object(type(self.ajustes), '_vigilar_conexion_qr', side_effect=RuntimeError('boom')), \
                mute_logger(C.__name__):
            self.assertIsNone(self.Ajustes._cron_vigilar_conexion_qr())

    def test_no_le_escribe_nada_a_ningun_cliente(self):
        worker = self.configurar_worker()
        self.vigilar(CAIDO, AHORA)
        self.vigilar(CAIDO, minutos(5))
        self.vigilar(CONECTADO, minutos(9))
        enviados = [c for c in worker.call_args_list if c.args[1].endswith('/odoo/enviar')]
        self.assertFalse(enviados, 'el aviso es para el equipo: jamás sale un mensaje por el QR')

    def test_los_minutos_tienen_limites(self):
        for malo in (-1, C.MAX_MINUTOS_PARA_AVISAR + 1):
            with self.subTest(minutos=malo), self.assertRaises(ValidationError):
                self.ajustes.qr_aviso_caida_minutos = malo
        self.ajustes.qr_aviso_caida_minutos = 0
        self.ajustes.qr_aviso_caida_minutos = C.MAX_MINUTOS_PARA_AVISAR

    def test_los_campos_tecnicos_no_son_del_formulario_editable(self):
        for campo in C.CAMPOS_DE_LA_CAIDA:
            self.assertTrue(self.ajustes._fields[campo].readonly, campo)
        vista = self.env.ref('dcasa_conversaciones.dcasa_juan_ajustes_form_qr_caida')
        self.assertIn('qr_aviso_caida_minutos', vista.arch_db)

    def test_si_hace_falta_escanear_el_qr_lo_dice_en_palabras_sencillas(self):
        self.vigilar({**CAIDO, 'detalle': 'necesita_qr'}, AHORA)
        self.vigilar({**CAIDO, 'detalle': 'necesita_qr'}, minutos(2))
        self.assertIn('hay que escanear el código QR otra vez', self.textos()[0])

    def test_lo_que_dice_el_puente_no_se_cuela_como_html_en_la_nota(self):
        malo = {**CAIDO, 'detalle': '<script>alert(1)</script> hola'}
        self.vigilar(malo, AHORA)
        self.vigilar(malo, minutos(2))
        nota = self.ajustes.message_ids.filtered(lambda m: 'se desconectó' in (m.body or ''))[:1]
        self.assertNotIn('<script', nota.body)
