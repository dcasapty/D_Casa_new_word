"""Si WhatsApp bloquea o limita el número, la Zona se pausa SOLA (la misma pausa del botón rojo) y se avisa UNA vez.

El puente (``puente-wa``) se queda quieto en «bloqueado» cuando WhatsApp cierra con 402/403/cuenta cerrada y no
reintenta solo; el Worker lo dice en el detalle de su salud (``bloqueado: …``). El vigilante
(``dcasa.za.ajustes._vigilar_bloqueo``, cada 5 minutos) lo lee y:

* pausa toda la Zona con el motivo «WhatsApp bloqueó o limitó el número» (nada programado ni nuevo sale);
* avisa a Gerencia y a la persona de la Zona: por Telegram a quien tiene el enlace; a quien no, con una actividad;
* avisa UNA sola vez por bloqueo, aunque el puente lo siga diciendo;
* se reanuda con el botón de siempre; con el puente todavía bloqueado el mensaje lo dice claro y no se vuelve a
  pausar sola por lo mismo.
"""
import os
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_conversaciones_zona import ZonaEnElQr

DETALLE = 'bloqueado: WhatsApp restringió o cerró la sesión; el puente no reintenta solo (ver docs/JUAN_PUENTE.md)'
SALUD_BLOQUEADA = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': False,
                                                            'detalle': DETALLE}}}
SALUD_SANA = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': True}}}
MOTIVO = 'WhatsApp bloqueó o limitó el número'


class BloqueoCase(ZonaEnElQr):

    def actividades(self, usuario):
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'dcasa.za.ajustes'), ('res_id', '=', self.za.id), ('user_id', '=', usuario.id)])

    def eventos(self, tipo):
        return self.Evento.search([('tipo', '=', tipo)], order='id')

    def programar_para_luego(self, caso):
        cuando = fields.Datetime.now() + timedelta(hours=2)
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, 'Te escribo en un rato, ¿sigues interesada?',
                                                          programar_para=cuando.isoformat())
        self.assertTrue(res['programado'])
        return res

    def bloquear(self):
        self.salud.return_value = SALUD_BLOQUEADA

    def sanar(self):
        self.salud.return_value = SALUD_SANA


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaZonaSePausaSola(BloqueoCase):

    def test_el_vigilante_pausa_la_zona_con_su_motivo_y_la_anota_en_el_libro(self):
        self.assertFalse(self.za.pausada)
        self.bloquear()
        self.assertEqual(self.za._vigilar_bloqueo(), 'pausada')
        self.assertTrue(self.za.pausada)
        self.assertEqual(self.za.pausada_motivo, MOTIVO)
        self.assertFalse(self.za.pausada_por, 'la pausó el sistema, no una persona')
        self.assertTrue(self.za.pausada_en and self.za.bloqueo_desde)
        self.assertEqual(self.za.bloqueo_detalle, DETALLE)
        pausa = self.eventos('pausa')
        self.assertEqual((len(pausa), pausa.canal, pausa.detalle), (1, 'sistema', MOTIVO))
        self.assertFalse(pausa.usuario_id)
        bloqueo = self.eventos('bloqueo')
        self.assertEqual((len(bloqueo), bloqueo.canal), (1, 'sistema'))
        self.assertIn('bloqueado', bloqueo.detalle)

    def test_es_la_misma_pausa_del_boton_rojo_la_pantalla_y_el_mcp_la_ven_con_su_motivo(self):
        self.bloquear()
        self.za._vigilar_bloqueo()
        estado = self.Caso.with_user(self.persona).za_estado()
        self.assertTrue(estado['pausada'])
        self.assertEqual((estado['pausada_motivo'], estado['pausada_por'], estado['whatsapp_bloqueado']),
                         (MOTIVO, '', True))
        self.assertFalse(estado['puede_reanudar'], 'la persona no la reanuda: solo Gerencia, como siempre')
        self.assertIn('bloqueó o limitó', estado['qr_por_que_no'])
        self.assertEqual(self.Caso.with_user(self.persona).za_cola()['estado']['pausada_motivo'], MOTIVO)

    def test_pausada_sola_nada_sale_ni_se_acepta(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        self.programar_para_luego(caso)
        antes = len(self.envios())
        self.bloquear()
        self.za._vigilar_bloqueo()
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Otro mensaje que no debe salir')
        with freeze_time('2026-12-07 17:30:00'):
            self.assertEqual(self.Mensaje._cron_enviar_programados(), 0)
        self.assertEqual(len(self.envios()), antes)

    def test_avisa_a_gerencia_y_a_la_persona_por_telegram_o_con_una_actividad(self):
        enviados = self.telegram(self.gerente)   # solo Gerencia tiene Telegram; la persona no
        self.bloquear()
        self.za._vigilar_bloqueo()
        # Gerencia, por Telegram (y sin actividad)
        self.assertEqual([chat for chat, _t in enviados], ['111'])
        texto = enviados[0][1]
        for frase in ('WhatsApp bloqueó o limitó el número', 'quedó en pausa', 'Conexiones', 'Gerencia reanuda',
                      'el puente no reintenta solo', DETALLE):
            self.assertIn(frase, texto)
        self.assertFalse(self.actividades(self.gerente))
        # La persona de la Zona no tiene Telegram: una actividad en Odoo
        actividad = self.actividades(self.persona)
        self.assertEqual(len(actividad), 1)
        self.assertIn('bloqueó o limitó', actividad.summary)
        self.assertIn('quedó en pausa', actividad.note)
        # Y la nota en la ficha de Ajustes queda para todos
        self.assertTrue(self.za.message_ids.filtered(lambda m: 'bloqueó o limitó' in (m.body or '')))

    def test_con_telegram_en_los_dos_no_hay_actividades(self):
        enviados = self.telegram(self.gerente, self.persona)
        self.bloquear()
        self.za._vigilar_bloqueo()
        self.assertEqual(sorted(chat for chat, _t in enviados), ['111', '222'])
        self.assertFalse(self.actividades(self.gerente) | self.actividades(self.persona))

    def test_si_telegram_falla_queda_la_actividad_y_nada_se_rompe(self):
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for usuario in (self.gerente, self.persona):
            Enlace.create({'user_id': usuario.id, 'chat_id': str(usuario.id)})
        with patch.object(type(Enlace), '_enviar', side_effect=RuntimeError('Telegram caído')):
            self.bloquear()
            self.assertEqual(self.za._vigilar_bloqueo(), 'pausada')
        self.assertTrue(self.za.pausada)
        self.assertTrue(self.actividades(self.gerente) and self.actividades(self.persona))

    def test_una_sola_vez_por_bloqueo_aunque_el_puente_lo_siga_diciendo(self):
        enviados = self.telegram(self.gerente)
        self.bloquear()
        self.assertEqual(self.za._vigilar_bloqueo(), 'pausada')
        antes = (len(enviados), len(self.eventos('pausa')), len(self.eventos('bloqueo')),
                 len(self.actividades(self.persona)), len(self.za.message_ids))
        for _vez in range(3):
            self.assertIsNone(self.za._vigilar_bloqueo())
            self.assertIsNone(self.env['dcasa.za.ajustes']._cron_vigilar_bloqueo())
        self.assertEqual((len(enviados), len(self.eventos('pausa')), len(self.eventos('bloqueo')),
                          len(self.actividades(self.persona)), len(self.za.message_ids)), antes, 'nada se repite')

    def test_con_la_zona_ya_pausada_a_mano_solo_avisa_y_no_cambia_quien_la_pauso(self):
        enviados = self.telegram(self.gerente)
        self.za._pausar(self.persona)
        enviados.clear()
        self.bloquear()
        self.assertEqual(self.za._vigilar_bloqueo(), 'avisada')
        self.assertEqual((self.za.pausada_por, self.za.pausada_motivo), (self.persona, False))
        self.assertEqual(len(self.eventos('pausa')), 1, 'no se vuelve a pausar')
        self.assertIn('ya estaba en pausa', enviados[0][1])

    def test_cron_y_vigilante_sin_el_puente_no_inventan_nada(self):
        for nombre, respuesta in (('el Worker no contesta', {'ok': False, 'estado_http': 502}),
                                  ('sin canal', {'ok': True, 'canales': {}}),
                                  ('puente caído, no bloqueado', {'ok': True, 'canales': {'whatsapp_qr': {
                                      'configurado': True, 'conectado': False,
                                      'detalle': 'desconectado hace 4 min (se reintenta solo)'}}})):
            with self.subTest(nombre):
                self.salud.return_value = respuesta
                self.assertIsNone(self.za._vigilar_bloqueo())
                self.assertFalse(self.za.pausada)
        self.salud.side_effect = RuntimeError('el Worker se cayó')
        self.assertIsNone(self.env['dcasa.za.ajustes']._cron_vigilar_bloqueo(), 'el cron nunca falla')
        self.assertFalse(self.za.pausada)

    def test_con_el_whatsapp_de_seguimiento_apagado_no_se_le_pregunta_a_nadie(self):
        self.ajustes.qr_seguimiento_activo = False
        self.bloquear()
        self.salud.reset_mock()
        self.assertIsNone(self.za._vigilar_bloqueo())
        self.assertFalse(self.za.pausada)
        self.salud.assert_not_called()

    def test_si_apagan_el_whatsapp_de_seguimiento_el_bloqueo_viejo_se_borra_y_uno_nuevo_avisa_otra_vez(self):
        self.bloquear()
        self.assertEqual(self.za._vigilar_bloqueo(), 'pausada')
        self.ajustes.qr_seguimiento_activo = False
        self.assertIsNone(self.za._vigilar_bloqueo())
        self.assertFalse(self.za.bloqueo_desde, 'ya no hay nada que avisar mientras esté apagado')
        self.assertFalse(self.Caso.with_user(self.persona).za_estado()['whatsapp_bloqueado'])
        self.ajustes.qr_seguimiento_activo = True
        self.assertEqual(self.za._vigilar_bloqueo(), 'avisada', 'sigue bloqueado: aviso nuevo (ya estaba en pausa)')

    def test_el_cron_esta_puesto_cada_cinco_minutos(self):
        cron = self.env.ref('dcasa_zona_ataque.ir_cron_za_vigilar_bloqueo')
        self.assertTrue(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (5, 'minutes'))
        self.assertIn('_cron_vigilar_bloqueo', cron.code)
        self.bloquear()
        self.assertEqual(self.env['dcasa.za.ajustes']._cron_vigilar_bloqueo(), 'pausada')

    def test_el_bloqueo_no_se_escribe_a_mano(self):
        for valores in ({'bloqueo_desde': '2026-12-07 15:00:00'}, {'pausada_motivo': 'x'}, {'bloqueo_detalle': 'x'}):
            with self.assertRaises(AccessError, msg=str(valores)):
                self.za.with_user(self.gerente).write(valores)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestReanudarConElPuenteBloqueado(BloqueoCase):

    def pausada_sola(self):
        enviados = self.telegram(self.gerente)
        self.bloquear()
        self.za._vigilar_bloqueo()
        enviados.clear()
        return enviados

    def test_reanuda_con_el_boton_de_siempre_dice_que_sigue_bloqueado_y_no_se_vuelve_a_pausar(self):
        enviados = self.pausada_sola()
        estado = self.Caso.with_user(self.gerente).za_reanudar()
        self.assertFalse(estado['pausada'], 'se puede reanudar con el botón de siempre')
        self.assertTrue(estado['whatsapp_bloqueado'])
        self.assertEqual(estado['pausada_motivo'], '')
        texto = enviados[-1][1]
        self.assertIn('reanudó', texto)
        self.assertIn('WhatsApp sigue bloqueando el número', texto)
        self.assertIn('nada sale hasta que el puente se reconecte', texto)
        # El vigilante no la vuelve a pausar ni a avisar por el mismo bloqueo
        enviados.clear()
        self.assertIsNone(self.za._vigilar_bloqueo())
        self.assertFalse(self.za.pausada)
        self.assertEqual(enviados, [])
        self.assertEqual(len(self.eventos('pausa')), 1)

    def test_aunque_la_zona_este_reanudada_con_el_puente_bloqueado_no_sale_nada(self):
        _p, _c, _l, caso, _chat, _res = self.zona_escribe()
        self.pausada_sola()
        self.Caso.with_user(self.gerente).za_reanudar()
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'bloqueó o limitó'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Mensaje que no puede salir todavía')
        self.assertEqual(len(self.envios()), antes)
        self.assertIn('bloqueó o limitó', self.Caso.with_user(self.persona).za_estado()['qr_por_que_no'])

    def test_si_el_puente_ya_esta_sano_al_reanudar_no_dice_nada_de_bloqueo(self):
        enviados = self.pausada_sola()
        self.sanar()
        estado = self.Caso.with_user(self.gerente).za_reanudar()
        self.assertEqual((estado['pausada'], estado['whatsapp_bloqueado']), (False, False))
        self.assertNotIn('sigue bloqueando', enviados[-1][1])
        self.assertFalse(self.za.bloqueo_desde, 'el bloqueo se da por terminado')

    def test_reanudar_con_el_puente_bloqueado_antes_de_que_el_vigilante_lo_viera_tampoco_la_vuelve_a_pausar(self):
        """La persona pausó a mano y WhatsApp bloqueó después, antes de que corriera el cron: Gerencia reanuda sabiendo
        que está bloqueado (se lo dice el mensaje) y el vigilante no se lo discute."""
        self.za._pausar(self.persona)
        self.bloquear()
        enviados = self.telegram(self.gerente)
        estado = self.Caso.with_user(self.gerente).za_reanudar()
        self.assertTrue(estado['whatsapp_bloqueado'])
        self.assertIn('WhatsApp sigue bloqueando el número', enviados[-1][1])
        self.assertIsNone(self.za._vigilar_bloqueo())
        self.assertFalse(self.za.pausada)

    def test_cuando_el_puente_se_recupera_el_bloqueo_termina_y_uno_nuevo_vuelve_a_pausar(self):
        self.pausada_sola()
        self.Caso.with_user(self.gerente).za_reanudar()
        self.sanar()
        self.assertIsNone(self.za._vigilar_bloqueo())
        self.assertFalse(self.za.bloqueo_desde)
        self.assertEqual(self.Caso.with_user(self.persona).za_estado()['whatsapp_bloqueado'], False)
        self.bloquear()
        self.assertEqual(self.za._vigilar_bloqueo(), 'pausada', 'otro bloqueo es otro evento')
        self.assertEqual(len(self.eventos('pausa')), 2)

    def test_si_no_se_puede_preguntar_al_reanudar_vale_lo_ultimo_que_se_vio(self):
        self.pausada_sola()
        self.salud.return_value = {'ok': False, 'estado_http': 502}
        estado = self.Caso.with_user(self.gerente).za_reanudar()
        self.assertTrue(estado['whatsapp_bloqueado'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaPantallaDiceElMotivo(BloqueoCase):

    def test_el_aviso_de_pausa_de_la_pantalla_trae_el_texto_y_el_aviso_de_bloqueo(self):
        """La plantilla del aviso de arriba usa estas llaves de ``za_estado``; si cambian de nombre se rompe."""
        base = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'src', 'pantalla', 'xml',
                            'pantalla.xml')
        with open(base, encoding='utf-8') as archivo:
            plantilla = archivo.read()
        self.bloquear()
        self.za._vigilar_bloqueo()
        estado = self.Caso.with_user(self.gerente).za_estado()
        for llave in ('pausada_motivo', 'whatsapp_bloqueado'):
            self.assertIn(llave, estado)
            self.assertIn(f'za.estado.{llave}', plantilla, f'la pantalla no usa «{llave}»')
        self.assertIn('dcasa_zona_ataque.AvisoDeBloqueo', plantilla)

    def test_la_herramienta_de_agentes_dice_por_que_esta_pausada(self):
        self.bloquear()
        self.za._vigilar_bloqueo()
        datos = self.env['brian.herramientas'].sudo()._za_estado_de_la_zona()
        self.assertEqual((datos['zona_pausada'], datos['pausada_motivo']), (True, MOTIVO))
        self.assertIsNone(datos['pausada_por'])
