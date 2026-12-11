"""El botón rojo corta «al instante»: con la Zona pausada NADA sale. Ni lo programado, ni lo que espera en cola
(«por enviar»), ni lo que se pida de nuevo; sea porque lo pausó una persona o porque se pausó sola (WhatsApp bloqueó el
número).

Cada pieza ya tenía su prueba suelta (``test_frenos_envio``, ``test_conversaciones_zona``, ``test_api``,
``test_permisos_de_envio``, ``test_rafaga``, ``test_lote``); aquí están TODAS juntas en un mismo escenario, incluido el
primer mensaje a una persona nueva que quedó programado, que no tenía su prueba.
"""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .test_bloqueo_whatsapp import SALUD_BLOQUEADA
from .test_frenos_envio import FrenosCase

LUEGO = 'Te escribo en un rato, ¿sigues interesada en la cama?'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaPausaCortaAlInstante(FrenosCase):

    def escenario(self):
        """Tres cosas a punto de salir y una persona nueva sin ningún mensaje."""
        # A: un chat abierto con un mensaje programado para dentro de dos horas
        _p, _c, _l, programado, _chat = self.contactado('Programado Pausa', '61014001')
        self.programar(programado)
        # B: un mensaje que no alcanzó a salir y espera en la cola de reintentos («por enviar»)
        _p, _c, _l, en_cola, _chat = self.conversando('En Cola Pausa', '61014002')
        bueno = self.worker.side_effect
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': False, 'error': 'caído'}, 502)
        res = self.Caso.with_user(self.persona).za_enviar(en_cola.id, 'Mensaje que quedó esperando en la cola')
        self.worker.side_effect = bueno
        self.assertFalse(res['enviado'])
        mensaje = self.Mensaje.sudo().browse(res['mensaje']['id'])
        self.assertEqual(mensaje.estado_envio, 'por_enviar')
        # C: el PRIMER mensaje a una persona nueva, programado
        _p, _c, _l, nuevo_programado = self.cliente_de_la_zona('Primero Programado', '61014003')
        cuando = self.dentro_de(2)
        res = self.Caso.with_user(self.persona).za_enviar(nuevo_programado.id, 'Primer mensaje que quedó programado.',
                                                          programar_para=cuando)
        self.assertTrue(res['programado'])
        # D: una persona nueva a la que todavía nadie le escribe
        _p, _c, _l, nuevo = self.cliente_de_la_zona('Persona Nueva', '61014004')
        return programado, mensaje, nuevo_programado, nuevo

    def dentro_de(self, horas):
        return (fields.Datetime.now() + timedelta(hours=horas)).isoformat()

    def comprobar_que_nada_sale(self, pausar):
        programado, mensaje, nuevo_programado, nuevo = self.escenario()
        antes = len(self.envios())
        pausar()
        self.assertTrue(self.za.pausada)

        # 1) Lo programado no sale a su hora (el de un chat abierto ni el primero a una persona nueva)
        self.assertEqual(self.despachar_programados(), 0)
        self.assertFalse(self.salieron('Te escribo en un rato'))
        self.assertFalse(self.salieron('Primer mensaje que quedó programado'))
        self.assertTrue(self.notas(programado.conversacion_id, 'pausada'), 'queda como nota, con el porqué')
        self.assertTrue(self.notas(nuevo_programado.conversacion_id, 'pausada'))
        # 2) Lo que esperaba en la cola de reintentos no sale
        with freeze_time('2026-12-07 15:30:00'), self.peticion_real():
            self.Mensaje._cron_reintentar_envios()
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertIn('pausada', mensaje.error_envio)
        # 3) Lo nuevo se rechaza con el mensaje de la pausa: la persona, Gerencia, un primer mensaje, un texto libre,
        #    uno programado y la factura
        for usuario in (self.persona, self.gerente):
            for caso in (nuevo, programado):
                with self.subTest(usuario=usuario.name, caso=caso.partner_id.name):
                    with self.assertRaisesRegex(UserError, 'pausada'):
                        self.Caso.with_user(usuario).za_enviar(caso.id, 'Un mensaje nuevo que no debe salir')
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.Caso.with_user(self.persona).za_enviar(nuevo.id, LUEGO, programar_para=self.dentro_de(3))
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.Conversacion.with_user(self.persona)._dcasa_iniciar_en_qr(
                nuevo.partner_id, 'Te comparto tu factura.', 'factura', origen=nuevo.conversacion_oficial_id)
        # 4) Juan en modo Zona tampoco habla ni hace seguimientos
        chat = programado.conversacion_id
        self.assertFalse(chat._controla_bot())
        self.assertEqual(chat._motivo_sin_seguimiento(), 'la Zona de Ataque está pausada')
        # Nada salió desde que se pausó
        self.assertEqual(len(self.envios()), antes)

    def test_con_el_boton_rojo(self):
        self.comprobar_que_nada_sale(lambda: self.Caso.with_user(self.persona).za_pausar())

    def test_con_la_pausa_automatica_porque_whatsapp_bloqueo_el_numero(self):
        def whatsapp_bloquea():
            self.salud.return_value = SALUD_BLOQUEADA
            self.assertEqual(self.za._vigilar_bloqueo(), 'pausada')
        self.comprobar_que_nada_sale(whatsapp_bloquea)
