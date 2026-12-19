"""La alerta de «caso sin atender» (pedido de la dueña, 2026-12-11): si un caso asignado a una persona lleva más de N
horas (Ajustes de la Zona, 24 de fábrica, 0 = apagado) sin que ella haga nada, se le avisa UNA sola vez por caso: una
tarea en Odoo y un Telegram. Sin ruido: no avisa lo que ya estaba atrasado, tiene tope por corrida y un solo Telegram
por persona."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from ..models import caso_alerta as CA
from .common import AHORA
from .comun_agentes_za import AgenteZaCase

CASO_ALERTA = 'odoo.addons.dcasa_zona_ataque.models.caso_alerta'


class AlertaCase(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso = self.caso_de('Marta Zona', '61009701')
        # Estas pruebas miden las horas generales; el caso de prueba es CALIENTE, que tiene sus propias horas (abajo).
        self.za.horas_alerta_caliente = 0
        # La alerta ya estaba encendida desde hace días (lo que ya estaba atrasado al encenderla no avisa).
        self.encender_la_alerta()

    def encender_la_alerta(self, desde=None):
        desde = desde or fields.Datetime.now() - timedelta(days=10)
        self.env['ir.config_parameter'].sudo().set_param(CA.PARAMETRO_DESDE, fields.Datetime.to_string(desde))

    def pasan(self, horas):
        """Corre la alerta como si hubieran pasado ``horas`` desde ahora. Devuelve cuántos casos avisó."""
        ahora = fields.Datetime.now() + timedelta(hours=horas)
        with freeze_time(ahora):
            return self.Caso._za_alertar_sin_atender(ahora)

    def actividades(self, caso=None):
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'dcasa.za.caso'), ('res_id', '=', (caso or self.caso).id)])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaAlertaDeCasoSinAtender(AlertaCase):

    def test_de_fabrica_son_24_horas_y_se_puede_apagar_con_cero(self):
        self.assertEqual(self.env['dcasa.za.ajustes'].obtener().horas_alerta_sin_atender, 24.0)
        self.za.horas_alerta_sin_atender = 0
        self.assertEqual(self.pasan(100), 0)
        self.assertFalse(self.actividades())
        for malo in (-1, 24.0 * 30 + 1):
            with self.assertRaises(ValidationError):
                self.za.horas_alerta_sin_atender = malo

    def test_avisa_una_sola_vez_con_una_tarea_y_con_telegram(self):
        enviados = self.telegram(self.persona)
        correos = self.env['mail.mail'].sudo().search_count([])
        self.assertEqual(self.pasan(25), 1)
        # La tarea para la persona, con el nombre del cliente y sin correo.
        actividad = self.actividades()
        self.assertEqual(actividad.user_id, self.persona)
        self.assertIn('Marta Zona', actividad.summary)
        self.assertIn('24 h sin atender', actividad.summary)
        self.assertEqual(self.env['mail.mail'].sudo().search_count([]), correos)
        # Un solo Telegram, para ella, con el nombre y sin el celular.
        self.assertEqual(len(enviados), 1)
        self.assertIn('Marta Zona', enviados[0][1])
        self.assertNotIn('61009701', enviados[0][1])
        # La marca y el asiento del libro.
        self.assertTrue(self.caso.sudo().alerta_sin_atender_en)
        notas = self.libro(self.caso, 'nota')
        self.assertEqual(len(notas), 1)
        self.assertIn('sin atender', notas.detalle)
        self.assertEqual(notas.canal, 'sistema')
        # Una sola vez por caso: ni en la corrida siguiente ni más tarde.
        self.assertEqual(self.pasan(26), 0)
        self.assertEqual(self.pasan(40), 0)
        self.assertEqual(len(self.actividades()), 1)
        self.assertEqual(len(enviados), 1)

    def test_no_avisa_antes_de_las_horas(self):
        self.assertEqual(self.pasan(23), 0)
        self.assertFalse(self.actividades())
        self.assertFalse(self.caso.sudo().alerta_sin_atender_en)

    def test_las_horas_son_las_de_los_ajustes(self):
        self.za.horas_alerta_sin_atender = 4
        self.assertEqual(self.pasan(3), 0)
        self.assertEqual(self.pasan(5), 1)
        self.assertIn('4 h sin atender', self.actividades().summary)

    def test_si_la_persona_hace_algo_la_cuenta_empieza_de_nuevo(self):
        with freeze_time(fields.Datetime.now() + timedelta(hours=10)):
            self.Caso.with_user(self.persona).za_tomar(self.caso.id)
        self.assertEqual(self.pasan(25), 0, 'solo van 15 horas desde que lo tomó')
        self.assertEqual(self.pasan(35), 1)

    def test_lo_que_hace_su_agente_de_ia_tambien_cuenta(self):
        with freeze_time(fields.Datetime.now() + timedelta(hours=10)):
            self.Evento._anotar(self.caso, 'nota', 'mcp', 'El agente lo revisó.', self.agente_zona)
        self.assertEqual(self.pasan(25), 0)
        self.assertEqual(self.pasan(35), 1)

    def test_un_mensaje_de_la_persona_por_el_chat_del_qr_cuenta_pero_el_de_juan_y_el_del_cliente_no(self):
        chat = self.Conversacion._dcasa_conversacion_qr(self.partner, crear=True)
        self.assertEqual(self.caso.sudo().conversacion_id, chat)
        self.escribio_la_vendedora(chat, horas=0, autor='bot')   # Juan solo
        self.del_cliente(chat, 'Hola, ¿sigue la cama?', minutos=0)
        self.assertEqual(self.pasan(25), 1, 'lo de Juan y lo del cliente no es «atender»')

    def test_un_mensaje_de_una_persona_por_el_chat_del_qr_si_cuenta(self):
        chat = self.Conversacion._dcasa_conversacion_qr(self.partner, crear=True)
        with freeze_time(fields.Datetime.now() + timedelta(hours=10)):
            self.Mensaje.create({
                'conversacion_id': chat.id, 'id_mensaje': 'za.alerta.persona', 'direccion': 'saliente',
                'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Hola, soy Hillary', 'estado_envio': 'enviado',
                'ts': fields.Datetime.now(), 'usuario_id': self.persona.id})
        self.assertEqual(self.pasan(25), 0)
        self.assertEqual(self.pasan(35), 1)

    def test_dice_si_el_cliente_contesto_y_espera(self):
        chat = self.Conversacion._dcasa_conversacion_qr(self.partner, crear=True)
        self.del_cliente(chat, 'Hola, ¿sigue la cama?', minutos=0)
        self.assertEqual(self.pasan(25), 1)
        self.assertIn('El cliente contestó y espera', self.actividades().note or '')

    def test_solo_avisa_de_casos_abiertos_y_asignados(self):
        _p, _c, _l, sin_persona = self.caso_de('Pedro Libre', '61009702')
        sin_persona.sudo().persona_id = False
        _p, _c, _l, cerrado = self.caso_de('Rosa Cerrada', '61009703')
        cerrado.sudo()._terminar('perdido', motivo='otro')
        self.assertEqual(self.pasan(25), 1)
        self.assertTrue(self.actividades())
        self.assertFalse(self.actividades(sin_persona))
        self.assertFalse(self.actividades(cerrado))

    def test_con_la_zona_pausada_no_avisa(self):
        self.za.sudo()._pausar(self.gerente)
        self.assertEqual(self.pasan(25), 0)
        self.assertFalse(self.caso.sudo().alerta_sin_atender_en, 'sin marca: avisa si al reanudar sigue a tiempo')

    def test_si_la_persona_del_caso_ya_no_es_una_persona_real_avisa_a_la_primera_que_haya(self):
        self.caso.sudo().persona_id = self.agente_zona   # un agente de IA no lee avisos
        self.assertEqual(self.pasan(25), 1)
        self.assertIn(self.actividades().user_id, self.env['res.users']._za_personas())

    def test_sin_ninguna_persona_real_no_marca_el_caso(self):
        self.caso.sudo().persona_id = self.agente_zona
        with patch.object(type(self.env['res.users']), '_za_personas', lambda s: s.browse()):
            self.assertEqual(self.pasan(25), 0)
        self.assertFalse(self.caso.sudo().alerta_sin_atender_en)

    def test_un_fallo_al_avisar_no_repite_el_aviso_ni_frena_a_los_demas(self):
        _p, _c, _l, otro = self.caso_de('Luis Otro', '61009704')
        with patch.object(type(self.Caso), '_za_actividad', side_effect=[RuntimeError('se rompió'), None]):
            self.assertEqual(self.pasan(25), 1)
        self.assertTrue(self.caso.sudo().alerta_sin_atender_en and otro.sudo().alerta_sin_atender_en,
                        'los dos quedaron marcados: el que falló no se reintenta cada media hora')
        self.assertEqual(self.pasan(26), 0)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaAlertaNoHaceRuido(AlertaCase):

    def test_no_avisa_lo_que_ya_estaba_atrasado_cuando_se_enciende(self):
        self.env['ir.config_parameter'].sudo().set_param(CA.PARAMETRO_DESDE, '')
        self.assertEqual(self.pasan(25), 0, 'la primera corrida solo anota desde cuándo vale')
        self.assertTrue(self.env['ir.config_parameter'].sudo().get_param(CA.PARAMETRO_DESDE))
        self.assertEqual(self.pasan(26), 0, 'cumplió las 24 horas ANTES de que se encendiera')
        self.assertFalse(self.actividades())

    def test_un_caso_que_cumple_las_horas_despues_de_encenderse_si_avisa(self):
        self.encender_la_alerta(desde=fields.Datetime.now() + timedelta(hours=10))
        self.assertEqual(self.pasan(25), 1, 'cumplió a las 24 horas, después de la hora de encendido')

    def test_no_avisa_de_golpe_lo_de_hace_mas_de_la_ventana(self):
        self.assertEqual(self.pasan(24 + CA.VENTANA_HORAS + 1), 0)
        self.assertEqual(self.pasan(24 + CA.VENTANA_HORAS - 1), 1)

    def test_tope_por_corrida_y_un_solo_telegram_por_persona(self):
        casos = [self.caso] + [self.caso_de(f'Cliente {n:02d}', f'6110{n:04d}')[3]
                               for n in range(CA.MAX_AVISOS_POR_CORRIDA + 1)]
        self.assertEqual(len(casos), CA.MAX_AVISOS_POR_CORRIDA + 2)
        enviados = self.telegram(self.persona)
        self.assertEqual(self.pasan(25), CA.MAX_AVISOS_POR_CORRIDA)
        self.assertEqual(len(enviados), 1, 'un Telegram por persona y por corrida, no uno por caso')
        self.assertIn(f'{CA.MAX_AVISOS_POR_CORRIDA} casos', enviados[0][1])
        self.assertIn(f'y {CA.MAX_AVISOS_POR_CORRIDA - CA.MAX_NOMBRES_EN_TELEGRAM} más', enviados[0][1])
        self.assertEqual(self.env['mail.activity'].sudo().search_count([
            ('res_model', '=', 'dcasa.za.caso'), ('res_id', 'in', [c.id for c in casos])]),
            CA.MAX_AVISOS_POR_CORRIDA)
        # Los que quedaron avisan en la corrida siguiente, cada uno una sola vez.
        self.assertEqual(self.pasan(26), 2)
        self.assertEqual(len(enviados), 2)
        self.assertEqual(self.pasan(27), 0)
        self.assertEqual(self.env['mail.activity'].sudo().search_count([
            ('res_model', '=', 'dcasa.za.caso'), ('res_id', 'in', [c.id for c in casos])]), len(casos))

    def test_cada_persona_recibe_el_suyo(self):
        _p, _c, _l, de_pilar = self.caso_de('Caso de Pilar', '61009705', persona=self.persona2)
        enviados = self.telegram(self.persona, self.persona2)
        self.assertEqual(self.pasan(25), 2)
        self.assertEqual(len(enviados), 2)
        self.assertEqual(self.actividades().user_id, self.persona)
        self.assertEqual(self.actividades(de_pilar).user_id, self.persona2)

    def test_sin_telegram_vinculado_igual_deja_la_tarea(self):
        self.assertEqual(self.pasan(25), 1)
        self.assertEqual(len(self.actividades()), 1)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElCronDeLaAlerta(AlertaCase):

    def test_el_cron_esta_dado_de_alta_cada_30_minutos(self):
        cron = self.env.ref('dcasa_zona_ataque.ir_cron_za_alerta_sin_atender')
        self.assertTrue(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (30, 'minutes'))
        self.assertIn('_cron_alerta_sin_atender', cron.code)

    def test_corre_dentro_del_horario_laboral_y_no_fuera(self):
        with freeze_time(fields.Datetime.now() + timedelta(hours=25)):
            with patch(f'{CASO_ALERTA}.H.dentro_de_horario', return_value=False):
                self.assertEqual(self.Caso._cron_alerta_sin_atender(), 0)
            self.assertFalse(self.actividades())
            with patch(f'{CASO_ALERTA}.H.dentro_de_horario', return_value=True):
                self.assertEqual(self.Caso._cron_alerta_sin_atender(), 1)
            self.assertEqual(len(self.actividades()), 1)

    def test_el_cron_nunca_falla(self):
        with patch(f'{CASO_ALERTA}.H.dentro_de_horario', return_value=True), \
                patch.object(type(self.Caso), '_za_alertar_sin_atender', side_effect=RuntimeError('se rompió')):
            self.assertEqual(self.Caso._cron_alerta_sin_atender(), 0)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnCasoCalienteAvisaAntes(AlertaCase):
    """Decisión del dueño (2026-12-19): un caso caliente (el cliente preguntó y no cerró) avisa a las 3 horas."""

    def setUp(self):
        super().setUp()
        self.za.horas_alerta_caliente = 3

    def test_de_fabrica_son_3_horas(self):
        self.assertEqual(self.za.default_get(['horas_alerta_caliente'])['horas_alerta_caliente'], 3.0)
        for malo in (-1, 24.0 * 30 + 1):
            with self.assertRaises(ValidationError):
                self.za.horas_alerta_caliente = malo

    def test_el_caliente_avisa_a_las_3_horas_y_una_sola_vez(self):
        enviados = self.telegram(self.persona)
        self.assertEqual(self.lead.dcasa_temperatura, CRM.CALIENTE)
        self.assertEqual(self.pasan(2), 0)
        self.assertEqual(self.pasan(4), 1)
        self.assertIn('3 h sin atender', self.actividades().summary)
        self.assertEqual(len(enviados), 1)
        self.assertIn('3 h', enviados[0][1])
        self.assertEqual(self.pasan(30), 0, 'no vuelve a avisar a las 24 horas')

    def test_un_caso_que_no_es_caliente_sigue_con_las_horas_generales(self):
        self.lead.sudo().dcasa_temperatura = CRM.TIBIO
        self.assertEqual(self.pasan(4), 0)
        self.assertEqual(self.pasan(25), 1)
        self.assertIn('24 h sin atender', self.actividades().summary)

    def test_con_las_generales_apagadas_el_caliente_igual_avisa(self):
        self.za.horas_alerta_sin_atender = 0
        self.assertEqual(self.pasan(4), 1)
