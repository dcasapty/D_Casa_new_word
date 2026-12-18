"""La ficha dice por dónde sale «Enviar» (2026-12-18, la captura de la dueña: el oficial escondido y «Todavía no le
has escrito por el QR» cuando en verdad el mensaje salía por el oficial): ``escribe_por`` es ``'oficial'`` mientras la
ventana de 24 horas está abierta y el cliente escribió ahí después del pase, y ``'qr'`` en cualquier otro caso.
Es lo mismo que decide ``_za_enviar``."""
from datetime import timedelta

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.tests import tagged

from .common import AHORA
from .comun_agentes_za import AgenteZaCase
from .test_conversaciones_zona import SALUDO, ZonaEnElQr


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPorDondeSaleEnviar(ZonaEnElQr):

    def tarjeta(self, caso):
        return self.Caso.with_user(self.persona).za_tarjeta(caso.id)

    def test_sin_volver_por_el_oficial_sale_por_el_qr(self):
        _p, _conv, _l, caso, _chat, _res = self.zona_escribe()
        tarjeta = self.tarjeta(caso)
        self.assertEqual((tarjeta['escribe_por'], tarjeta['oficial_ventana_hasta']), ('qr', None))

    def test_lo_que_escribio_por_el_oficial_antes_del_pase_no_abre_el_oficial(self):
        _p, _conv, _l, caso = self.cliente_de_la_zona('Antes Del Pase', '61009102', horas=2)
        self.assertEqual(self.tarjeta(caso)['escribe_por'], 'qr', 'la ventana está abierta, pero de antes del pase')

    def test_con_la_ventana_abierta_tras_el_pase_sale_por_el_oficial_y_se_ve_ahi(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Volvio Al Oficial', '61009101')
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        tarjeta = self.tarjeta(caso)
        self.assertEqual(tarjeta['escribe_por'], 'oficial')
        hasta = conv.sudo().ultimo_mensaje_cliente + timedelta(hours=24)
        self.assertEqual(tarjeta['oficial_ventana_hasta'], H.a_iso(hasta))
        # «Enviar» sale por ahí, y lo enviado aparece en el chat oficial que carga la pantalla.
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertEqual(res['conversacion_id'], conv.id)
        self.assertEqual(self.tarjeta(caso)['escribe_por'], 'oficial', 'sigue por el oficial después de contestar')
        oficial = self.Caso.with_user(self.persona).za_mensajes(caso.id)['oficial']
        self.assertEqual(oficial['conversacion_id'], conv.id)
        self.assertIn(res['mensaje']['id'], [m['id'] for m in oficial['mensajes']])
        # Pasaron las 24 horas: otra vez por el QR.
        with freeze_time('2026-12-08 16:00:00'):
            tarjeta = self.tarjeta(caso)
            self.assertEqual((tarjeta['escribe_por'], tarjeta['oficial_ventana_hasta']), ('qr', None))

    def test_si_despues_contesto_por_el_qr_sigue_por_el_qr(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Hola por el oficial', minutos=5)
        self.assertEqual(self.tarjeta(caso)['escribe_por'], 'oficial')
        self.del_cliente(chat, 'Y ahora por aquí', minutos=10)
        self.assertEqual(self.tarjeta(caso)['escribe_por'], 'qr')

    def test_no_se_puede_escribir_desde_fuera(self):
        """Es un dato de la ficha, no un campo: no se escribe por RPC."""
        self.assertNotIn('escribe_por', self.Caso._fields)
        self.assertNotIn('oficial_ventana_hasta', self.Caso._fields)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaNotaDeLaVentanaConLaZonaEnElOficial(ZonaEnElQr):
    """2026-12-18: «Contesta Juan; la Zona espera.» quedó viejo desde que la Zona contesta por el oficial."""

    def nota(self, caso):
        return self.Caso.with_user(self.persona).za_tarjeta(caso.id)['ventana_24h']['nota']

    def test_si_la_zona_puede_contestar_por_el_oficial_lo_dice(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        self.assertTrue(caso._za_oficial_para_escribir())
        self.assertEqual(self.nota(caso), 'Puedes contestar por el WhatsApp oficial.',
                         'Juan no contesta las respuestas (ajuste apagado) y el caso lo tiene la persona')
        texto = self.Caso.with_user(self.persona).za_tarjeta(caso.id)['ventana_24h']['texto']
        self.assertTrue(texto.endswith('Puedes contestar por el WhatsApp oficial.'), texto)
        self.assertNotIn('la Zona espera', texto)

    def test_contesta_juan_solo_si_de_verdad_contesta(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).juan_contesta_plantillas = True
        self.assertEqual(self.nota(caso), 'Contesta Juan; puedes contestar por el WhatsApp oficial.')

    def test_con_el_caso_en_manos_de_juan_tambien_lo_dice(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Con Juan', '61009111')
        caso.sudo().atiende = 'juan'
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        self.assertEqual(conv.sudo().estado, 'bot')
        self.assertEqual(self.nota(caso), 'Contesta Juan; puedes contestar por el WhatsApp oficial.')

    def test_lo_de_antes_del_pase_sigue_como_antes(self):
        _p, _conv, _l, caso = self.cliente_de_la_zona('Antes Del Pase Nota', '61009112', horas=2)
        self.assertEqual(self.nota(caso), 'Contesta Juan; la Zona espera.')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestTomarTambienTomaElOficial(ZonaEnElQr):
    """2026-12-18: «Tomar» (y escribir) deja el WhatsApp oficial del caso con esa persona: sale en sus «Mis
    conversaciones» de Conversaciones."""

    def mias(self, usuario):
        Conversacion = self.Conversacion.with_user(usuario)
        return Conversacion.sudo().search(Conversacion._dominio_panel({'asignada_a_mi': True}))

    def test_tomar_un_caso_sin_qr_asigna_el_oficial(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Sin Qr Tomar', '61009121')
        self.assertFalse(caso.conversacion_id, 'muchos casos no tienen chat del QR')
        self.assertNotIn(conv, self.mias(self.persona))
        self.Caso.with_user(self.persona).za_tomar(caso.id)
        oficial = conv.sudo()
        self.assertEqual((oficial.estado, oficial.asignada_a), ('humano', self.persona), 'Juan calla y es suyo')
        self.assertIn(oficial, self.mias(self.persona))
        self.assertNotIn(oficial, self.mias(self.persona2))

    def test_tomar_con_qr_asigna_los_dos_chats(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        self.Caso.with_user(self.persona).za_tomar(caso.id)
        self.assertEqual(chat.sudo().asignada_a, self.persona)
        self.assertEqual(conv.sudo().asignada_a, self.persona)
        self.assertIn(conv.sudo(), self.mias(self.persona))

    def test_devolver_al_asistente_le_devuelve_el_oficial_a_juan(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Devolver Oficial', '61009122')
        self.Caso.with_user(self.persona).za_tomar(caso.id)
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        self.assertEqual(conv.sudo().estado, 'bot')

    def test_un_oficial_cerrado_no_se_toca(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Oficial Cerrado', '61009123')
        conv.sudo().estado = 'cerrada'
        antes = conv.sudo().asignada_a
        self.Caso.with_user(self.persona).za_tomar(caso.id)
        self.assertEqual((conv.sudo().estado, conv.sudo().asignada_a), ('cerrada', antes))
        self.assertNotEqual(antes, self.persona)

    def test_escribir_por_el_oficial_tambien_lo_asigna(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Escribe Oficial', '61009124')
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertEqual(res['conversacion_id'], conv.id)
        self.assertEqual(conv.sudo().asignada_a, self.persona)
        self.assertIn(conv.sudo(), self.mias(self.persona))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElAgentePasaElOficialALaPersona(AgenteZaCase):
    """2026-12-18: el agente de IA (p. ej. Stacy) le pasa el caso a la persona y el WhatsApp oficial queda con ella, sin
    reloj de vuelta a Juan: sale en sus «Mis conversaciones» y ella decide si se lo devuelve al asistente."""

    def test_pasar_a_persona_con_solo_el_oficial(self):
        partner, oficial, lead = self.cliente('Solo Oficial Pasar', '61009131', horas=1)
        caso = self.pasar(partner, oficial, lead, persona=self.persona)
        self.assertFalse(caso.conversacion_id)
        self.bien(self.agente_zona, 'pasar_a_persona', {'caso_id': caso.id, 'nota': 'Contestó la plantilla'})
        chat = oficial.sudo()
        self.assertEqual((chat.estado, chat.asignada_a, chat.pausada_hasta), ('humano', self.persona, False))
        Conversacion = self.Conversacion.with_user(self.persona)
        self.assertIn(chat, Conversacion.sudo().search(Conversacion._dominio_panel({'asignada_a_mi': True})))
