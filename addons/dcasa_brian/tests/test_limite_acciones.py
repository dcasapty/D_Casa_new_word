"""El freno de «acciones por minuto» de Brian (pedido de Grok, 2026-12-11: «Vamos muy rápido: ya van 61 acciones en el
último minuto»): de fábrica 60 por usuario (decisión del dueño, 2026-12-12; antes 30), ajustable en Ajustes › Brian con
un tope duro de 120.
Cuenta todo lo que se le pide en el último minuto (lecturas y escrituras, también lo rechazado). Nada de esto toca las
demás protecciones: un agente de IA sigue sin ganar ninguna herramienta ni permiso."""
from odoo.addons.dcasa_brian.controllers import mcp
from odoo.addons.dcasa_brian.models.politica import LIMITE_POR_MINUTO, LIMITE_POR_MINUTO_MAXIMO
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import BrianCase

PARAMETRO = 'dcasa_brian.acciones_por_minuto'


@tagged('post_install', '-at_install')
class TestLimiteDeAccionesPorMinuto(BrianCase):

    def setUp(self):
        super().setUp()
        self.parametros = self.env['ir.config_parameter'].sudo()

    def pedir(self, veces, usuario=None, herramienta='prueba_leer'):
        """Pide ``veces`` acciones de lectura seguidas; devuelve las respuestas."""
        herramientas = self.herramientas(usuario)
        return [herramientas.ejecutar(herramienta, {'texto': str(i)}) for i in range(veces)]

    def guardar_en_ajustes(self, valor):
        """Lo que hace la pantalla Ajustes › Brian al guardar (como administradora)."""
        ajustes = self.env['res.config.settings'].with_user(self.jefe).create({
            'dcasa_brian_acciones_por_minuto': valor})
        ajustes.set_values()
        return ajustes

    # ------------------------------------------------------------------
    # De fábrica todo sigue igual
    # ------------------------------------------------------------------

    def test_de_fabrica_son_60_por_minuto(self):
        self.assertEqual(LIMITE_POR_MINUTO, 60)
        self.assertEqual(self.parametros.get_param(PARAMETRO), '60', 'el parámetro de fábrica de una base nueva')
        self.assertEqual(self.env['brian.politica']._limite(), 60)
        respuestas = self.pedir(61)
        self.assertTrue(all(r['ok'] for r in respuestas[:60]), 'las primeras 60 pasan')
        self.assertFalse(respuestas[60]['ok'])
        self.assertIn('Vamos muy rápido: ya van 61 acciones en el último minuto', respuestas[60]['error'])

    def test_sin_el_parametro_tambien_son_60(self):
        self.parametros.search([('key', '=', PARAMETRO)]).unlink()
        self.assertEqual(self.env['brian.politica']._limite(), 60)
        self.parametros.set_param(PARAMETRO, 'no es un número')
        self.assertEqual(self.env['brian.politica']._limite(), 60)

    def test_las_lecturas_y_lo_rechazado_cuentan_como_hasta_hoy(self):
        """Hoy cuenta TODO lo que se pide, también lo que ya se rechazó: insistir después del aviso hace subir el número
        (así llegó a 61 el mensaje de Grok). Esta prueba fija esa regla para que un cambio sea a propósito."""
        self.parametros.set_param(PARAMETRO, '5')
        respuestas = self.pedir(8)
        self.assertEqual([r['ok'] for r in respuestas], [True] * 5 + [False] * 3)
        self.assertIn('ya van 8 acciones', respuestas[-1]['error'])

    def test_cada_usuario_cuenta_aparte(self):
        self.parametros.set_param(PARAMETRO, '3')
        self.assertFalse(self.pedir(4)[-1]['ok'])
        self.assertTrue(self.pedir(3, usuario=self.otro)[-1]['ok'], 'otra persona no se frena por esta')

    # ------------------------------------------------------------------
    # Ajustes › Brian
    # ------------------------------------------------------------------

    def test_la_pantalla_muestra_60_y_guardar_otro_valor_lo_cambia(self):
        ajustes = self.env['res.config.settings'].with_user(self.jefe).create({})
        self.assertEqual(ajustes.dcasa_brian_acciones_por_minuto, 60)
        vista = self.env.ref('dcasa_brian.res_config_settings_view_form_brian')
        self.assertIn('dcasa_brian_acciones_por_minuto', vista.arch)
        self.guardar_en_ajustes(80)
        self.assertEqual(self.parametros.get_param(PARAMETRO), '80')
        self.assertEqual(self.env['brian.politica']._limite(), 80)
        respuestas = self.pedir(81)
        self.assertTrue(all(r['ok'] for r in respuestas[:80]))
        self.assertFalse(respuestas[80]['ok'])
        self.assertIn('ya van 81 acciones', respuestas[80]['error'])

    def test_dejarlo_en_cero_vuelve_al_de_fabrica(self):
        self.guardar_en_ajustes(90)
        self.assertEqual(self.env['brian.politica']._limite(), 90)
        self.guardar_en_ajustes(0)
        self.assertEqual(self.env['brian.politica']._limite(), 60)

    def test_la_pantalla_no_deja_guardar_fuera_de_rango(self):
        for malo in (121, 500, -1):
            with self.subTest(malo), self.assertRaisesRegex(ValidationError, '1 a 120'):
                with self.env.cr.savepoint():
                    self.guardar_en_ajustes(malo)
        self.assertEqual(self.env['brian.politica']._limite(), 60, 'no se guardó nada')
        self.guardar_en_ajustes(LIMITE_POR_MINUTO_MAXIMO)
        self.assertEqual(self.env['brian.politica']._limite(), 120)

    def test_una_cifra_vieja_fuera_de_rango_no_impide_guardar_otras_pantallas_de_ajustes(self):
        """``res.config.settings`` es el mismo modelo de todas las pantallas de Ajustes: si el parámetro quedó con una
        cifra vieja fuera de rango, guardar OTRA cosa no debe fallar (solo se revisa cuando la cifra cambia). El tope
        duro igual manda al contar."""
        self.parametros.set_param(PARAMETRO, '500')
        ajustes = self.env['res.config.settings'].with_user(self.jefe).create({})
        self.assertEqual(ajustes.dcasa_brian_acciones_por_minuto, 500)
        ajustes.set_values()   # no levanta nada
        self.assertEqual(self.env['brian.politica']._limite(), LIMITE_POR_MINUTO_MAXIMO)
        with self.assertRaisesRegex(ValidationError, '1 a 120'):
            self.guardar_en_ajustes(501)   # una cifra nueva fuera de rango sí se rechaza

    def test_solo_un_administrador_abre_la_pantalla_de_ajustes_de_brian(self):
        vista = self.env.ref('dcasa_brian.res_config_settings_view_form_brian')
        self.assertIn('groups="base.group_system"', vista.arch)

    # ------------------------------------------------------------------
    # El tope duro y lo que no cambia
    # ------------------------------------------------------------------

    def test_el_tope_duro_manda_aunque_el_parametro_diga_mas(self):
        for valor in ('121', '1000', '99999999'):
            self.parametros.set_param(PARAMETRO, valor)
            self.assertEqual(self.env['brian.politica']._limite(), LIMITE_POR_MINUTO_MAXIMO, valor)
        self.parametros.set_param(PARAMETRO, '0')
        self.assertEqual(self.env['brian.politica']._limite(), 1, 'como siempre: el mínimo es 1')
        self.parametros.set_param(PARAMETRO, '-7')
        self.assertEqual(self.env['brian.politica']._limite(), 1)

    def test_el_tope_duro_no_pasa_de_lo_que_deja_pasar_el_conector(self):
        self.assertLessEqual(LIMITE_POR_MINUTO_MAXIMO, mcp.MAX_PETICIONES_MINUTO)

    def test_subir_el_limite_no_le_abre_nada_a_un_agente_de_ia(self):
        """El freno solo cuenta; los permisos de un agente (lista permitida, lo bloqueado siempre, la pausa) son otros
        y no se tocan: con el límite en el máximo, una herramienta que no está abierta a agentes sigue cerrada."""
        self.parametros.set_param(PARAMETRO, str(LIMITE_POR_MINUTO_MAXIMO))
        agente = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Agente Limite', 'login': 'agente_limite',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('dcasa_brian.group_agente_ia').id])]})
        respuesta = self.herramientas(agente).ejecutar('prueba_crear_contacto', {'nombre': 'No Debe Crearse'})
        self.assertFalse(respuesta['ok'], respuesta)
        self.assertNotIn('muy rápido', respuesta['error'])
        self.assertFalse(self.env['res.partner'].search([('name', '=', 'No Debe Crearse')]))
