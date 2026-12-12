"""«Seguimientos automáticos de Juan» apagado (decisión de la dueña, 2026-12-11): el seguimiento lo hace la Zona de
Ataque, no Juan. Juan sigue como antes MIENTRAS la Zona no pueda atender (botón rojo, QR caído o bloqueado, WhatsApp de
seguimiento apagado, nadie que la trabaje): nadie se queda sin seguimiento. El seguimiento de los casos de la Zona
(el chat del QR) no lo toca este interruptor."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from .common import AHORA
from .test_conversaciones_zona import ZonaEnElQr

APAGADO = 'Juan ya no hace seguimientos: los hace la Zona de Ataque'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSeguimientoDeJuanYLaZona(ZonaEnElQr):

    def setUp(self):
        super().setUp()
        self.ajustes.write({'seguimiento_juan_activo': False, 'seguimiento_maximo': 2, 'canal_whatsapp_cloud': True})
        # Un cliente del WhatsApp oficial que Juan atendió (no es un caso de la Zona): lo que el interruptor gobierna.
        self.partner, self.conv, self.lead = self.cliente('Sigue Juan', '61009501')
        self.conv.write({'ultimo_mensaje_autor': 'bot'})

    def motivo(self):
        return self.conv._motivo_sin_seguimiento()

    def activo_para_el_worker(self):
        return self.ajustes.como_json()['seguimiento']['activo']

    def quitar_a_todos_de_la_zona(self):
        for grupo in ('dcasa_zona_ataque.group_za_persona', 'dcasa_zona_ataque.group_za_agente'):
            self.env['res.users'].search([('all_group_ids', 'in', self.env.ref(grupo).ids)]).write(
                {'group_ids': [(3, self.env.ref(grupo).id)]})

    # --- Con la Zona atendiendo: Juan no sigue -------------------------------------------------------

    def test_la_zona_atiende_en_el_caso_normal(self):
        self.assertTrue(self.ajustes._zona_atiende_los_seguimientos())

    def test_apagado_y_la_zona_atendiendo_juan_no_hace_el_seguimiento(self):
        self.assertEqual(self.motivo(), APAGADO)
        self.assertFalse(self.activo_para_el_worker())

    def test_encendido_juan_sigue_como_hoy_aunque_la_zona_atienda(self):
        self.ajustes.seguimiento_juan_activo = True
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())

    def test_con_solo_un_agente_de_ia_la_zona_tambien_atiende(self):
        self.persona.write({'group_ids': [(3, self.env.ref('dcasa_zona_ataque.group_za_persona').id)]})
        self.persona2.write({'group_ids': [(3, self.env.ref('dcasa_zona_ataque.group_za_persona').id)]})
        self.assertTrue(self.ajustes._zona_atiende_los_seguimientos())
        self.assertEqual(self.motivo(), APAGADO)

    # --- Con la Zona sin poder atender: Juan sigue ---------------------------------------------------

    def test_con_el_boton_rojo_puesto_juan_sigue_siguiendo(self):
        self.za._pausar(self.persona)
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())

    def test_al_reanudar_la_zona_juan_deja_de_seguir(self):
        self.za._pausar(self.persona)
        self.assertIsNone(self.motivo())
        self.za._reanudar(self.gerente)
        self.assertEqual(self.motivo(), APAGADO)

    def test_con_el_qr_sin_conexion_juan_sigue_siguiendo(self):
        self.ajustes.qr_caido_desde = fields.Datetime.now()
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())

    def test_con_el_aviso_de_caida_en_cero_juan_igual_retoma_el_seguimiento_si_el_qr_se_cae(self):
        """«Avisar si se cae: 0 minutos» no avisa, pero el vigilante sigue anotando la caída: sin esa marca la Zona
        parecía atender con el QR caído y nadie hacía el seguimiento."""
        self.ajustes.qr_aviso_caida_minutos = 0
        estado = {'consultado': True, 'conectado': False, 'bloqueado': False, 'detalle': 'necesita_qr'}
        self.ajustes._vigilar_conexion_qr(estado=estado, ahora=fields.Datetime.now())
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())
        self.ajustes._vigilar_conexion_qr(estado=dict(estado, conectado=True), ahora=fields.Datetime.now())
        self.assertEqual(self.motivo(), APAGADO)

    def test_si_whatsapp_bloqueo_el_numero_juan_sigue_siguiendo(self):
        self.za.sudo().write({'bloqueo_desde': fields.Datetime.now(), 'bloqueo_detalle': 'limitado'})
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())

    def test_con_el_whatsapp_de_seguimiento_apagado_juan_sigue_siguiendo(self):
        self.ajustes.qr_seguimiento_activo = False
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())

    def test_si_nadie_trabaja_la_zona_juan_sigue_siguiendo(self):
        self.quitar_a_todos_de_la_zona()
        self.assertFalse(self.ajustes._zona_atiende_los_seguimientos())
        self.assertIsNone(self.motivo())
        self.assertTrue(self.activo_para_el_worker())

    def test_la_persona_de_la_zona_desactivada_deja_a_juan_siguiendo(self):
        self.persona.active = False
        self.persona2.active = False
        self.agente.active = False
        self.assertIsNone(self.motivo())

    # --- Lo que el interruptor no toca ---------------------------------------------------------------

    def test_quien_ya_compro_no_recibe_seguimiento_con_el_interruptor_encendido_ni_apagado(self):
        self.za._pausar(self.persona)   # así, apagado, Juan seguiría: lo único que frena es la compra
        for encendido in (True, False):
            with self.subTest(encendido=encendido):
                self.ajustes.seguimiento_juan_activo = encendido
                self.assertIsNone(self.motivo())
                with patch.object(type(self.partner), '_dcasa_conv_ya_compro', return_value=True):
                    self.assertEqual(self.motivo(), 'ya es cliente: ya compró')

    def test_el_seguimiento_de_un_caso_de_la_zona_no_depende_del_interruptor(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe(nombre='Caso Zona', celular='61009502')
        chat.write({'estado': 'bot', 'pausada_hasta': False})
        self.assertIsNone(chat._motivo_sin_seguimiento(), 'sigue su propio camino (Ajustes de la Zona)')
        self.ajustes.seguimiento_juan_activo = True
        self.assertIsNone(chat._motivo_sin_seguimiento())

    def test_el_de_un_caso_de_la_zona_sigue_frenado_por_el_boton_rojo_y_por_quien_ya_compro(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe(nombre='Caso Zona2', celular='61009503')
        chat.write({'estado': 'bot', 'pausada_hasta': False})
        with patch.object(type(caso.partner_id), '_dcasa_conv_ya_compro', return_value=True):
            self.assertEqual(chat._motivo_sin_seguimiento(), 'ya es cliente: ya compró')
        self.za._pausar(self.persona)
        self.assertEqual(chat._motivo_sin_seguimiento(), 'la Zona de Ataque está pausada')

    def test_el_interruptor_se_guarda_y_queda_en_la_historia_de_los_ajustes(self):
        self.ajustes.seguimiento_juan_activo = True
        self.assertTrue(self.env['dcasa.juan.ajustes'].obtener().seguimiento_juan_activo)
        self.assertIn('seguimiento_juan_activo', self.ajustes._fields)
        self.assertTrue(self.ajustes._fields['seguimiento_juan_activo'].tracking)
