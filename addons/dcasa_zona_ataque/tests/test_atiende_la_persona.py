"""En la Zona la atención es de una persona y a mano (decisión de la dueña, 2026-12-18): cuando un agente de IA
(Stacy, Grok…) le escribe al cliente, el chat queda a nombre de la persona de la Zona del caso (le aparece en «Mis
conversaciones») y Juan NO vuelve solo tras un tiempo: solo con «Devolver al asistente» o con «Juan contesta las
respuestas a las plantillas» encendido. Lo mismo cuando escribe una persona (queda a su nombre, sin tiempo). Fuera de la
Zona todo sigue igual."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .comun_agentes_za import RESPUESTA, AgenteZaCase

DESPUES = '2026-12-07 15:31:00'   # más de los 30 minutos de «Minutos para que vuelva Juan»


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAtiendeLaPersona(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.za.write({'minutos_vuelta_juan': 30, 'juan_contesta_plantillas': False})
        self.partner, self.oficial, self.lead, self.caso, self.chat = self.caso_con_chat()

    def responder(self, usuario, conversacion, texto=RESPUESTA):
        return self.bien(usuario, 'responder_conversacion', {'conversacion_id': conversacion.id, 'texto': texto})

    def juan_no_vuelve(self, conv):
        with freeze_time(DESPUES):
            conv._normalizar_pausa()
            self.assertEqual(conv.estado, 'humano', 'Juan no vuelve solo')
            self.assertFalse(conv._controla_bot())
            self.assertFalse(conv._estado_para_worker()['bot_activo'])

    def test_el_agente_escribe_por_el_qr_y_el_chat_queda_con_la_persona(self):
        self.assertEqual(self.chat.estado, 'bot')
        datos = self.responder(self.agente_zona, self.chat)
        self.assertTrue(datos['enviado'], datos)
        self.assertEqual(self.caso.persona_id, self.persona)
        self.assertEqual((self.chat.estado, self.chat.asignada_a, self.chat.pausada_hasta),
                         ('humano', self.persona, False))
        # El que escribió (y tiene el turno) sigue siendo el agente: los frenos de siempre no cambian.
        self.assertEqual((self.caso.atiende, self.caso.reclamado_por), ('agente', self.agente_zona))
        self.assertEqual(self.env['dcasa.mensaje'].browse(datos['mensaje_id']).usuario_id, self.agente_zona)
        # Le aparece en «Mis conversaciones» a la persona.
        self.assertIn(self.chat, self.Conversacion.sudo().search([('asignada_a', '=', self.persona.id)]))
        self.juan_no_vuelve(self.chat)
        # Un segundo mensaje del agente no se lo quita.
        self.responder(self.agente_zona, self.chat, 'Te cuento que la tengo en gris')
        self.assertEqual((self.chat.asignada_a, self.chat.pausada_hasta), (self.persona, False))

    def test_el_turno_del_agente_tampoco_deja_tiempo_para_juan(self):
        self.bien(self.agente_zona, 'atender', {'caso_id': self.caso.id})
        self.assertTrue(self.chat.pausada_hasta, 'tomar el turno sí tiene su tiempo')
        self.responder(self.agente_zona, self.chat)
        self.assertEqual((self.chat.asignada_a, self.chat.pausada_hasta), (self.persona, False))
        self.juan_no_vuelve(self.chat)

    def test_el_agente_escribe_por_el_oficial_con_la_ventana_abierta(self):
        self.del_cliente(self.oficial, 'Hola de nuevo por aquí', minutos=3)
        datos = self.responder(self.agente_zona, self.oficial)
        self.assertEqual(datos['conversacion_id'], self.oficial.id)
        self.assertEqual((self.oficial.estado, self.oficial.asignada_a, self.oficial.pausada_hasta),
                         ('humano', self.persona, False))
        self.juan_no_vuelve(self.oficial)

    def test_la_persona_escribe_y_queda_a_su_nombre_sin_tiempo(self):
        self.Caso.with_user(self.persona2).za_enviar(self.caso.id, 'Hola, te escribe Pilar de la Zona')
        self.assertEqual((self.chat.estado, self.chat.asignada_a, self.chat.pausada_hasta),
                         ('humano', self.persona2, False))
        self.assertEqual(self.caso.atiende, 'persona')
        self.juan_no_vuelve(self.chat)

    def test_devolver_al_asistente_sigue_trayendo_a_juan(self):
        self.responder(self.agente_zona, self.chat)
        # El candado de turno sigue como siempre: mientras dura el turno del agente, es suyo.
        with self.assertRaisesRegex(UserError, 'Lo atiende Hark Zona'):
            self.Caso.with_user(self.persona).za_devolver_al_asistente(self.caso.id)
        with freeze_time(fields.Datetime.now() + timedelta(minutes=(self.za.minutos_turno or 0) + 1)):
            self.Caso.with_user(self.persona).za_devolver_al_asistente(self.caso.id)
            self.assertEqual((self.chat.estado, self.caso.atiende), ('bot', 'juan'))

    def test_con_juan_contesta_las_plantillas_encendido_vuelve_como_antes(self):
        self.za.juan_contesta_plantillas = True
        self.responder(self.agente_zona, self.chat)
        self.assertEqual(self.chat.asignada_a, self.persona, 'el chat igual queda con la persona')
        self.assertEqual(self.chat.pausada_hasta, fields.Datetime.now() + timedelta(minutes=30))
        with freeze_time(DESPUES):
            self.chat._normalizar_pausa()
            self.assertEqual(self.chat.estado, 'bot')

    def test_sin_ninguna_persona_de_la_zona_queda_con_el_agente(self):
        Caso = type(self.env['dcasa.za.caso'])
        with patch.object(Caso, '_za_persona_para_tareas', lambda caso: caso.env['res.users']):
            self.responder(self.agente_zona, self.chat)
        self.assertEqual(self.chat.asignada_a, self.agente_zona)

    def test_fuera_de_la_zona_nada_cambia(self):
        self.ajustes.pausa_por_defecto_minutos = 90
        ajena = self.registrar('Buenas', canal='whatsapp_qr', id_externo='50761008702', nombre='Luis Ajeno')[0]
        ajena.sudo()._crear_mensaje_de_odoo('Hola Luis, ¿te ayudo?', usuario=self.vendedora)
        self.assertEqual((ajena.estado, ajena.asignada_a, ajena.pausada_hasta),
                         ('humano', self.vendedora, fields.Datetime.now() + timedelta(minutes=90)))
