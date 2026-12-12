"""El tema del panel por horario (decisión del dueño, 2026-12-12): oscuro de 6 p. m. a 6 a. m. (hora de Panamá), claro
el resto del día, «Automático» de fábrica; cada persona puede dejarlo fijo en Claro u Oscuro; el sitio, Mi cuenta,
/choferes y los correos son siempre claros.

Ninguna prueba de aquí depende del reloj de la máquina: la hora de Panamá se simula con ``reloj()`` (la hora sale de un
solo lugar, ``dcasa.tema.ajuste._dcasa_ahora``). Lo que se prueba:

* **La cuenta** (sin base de datos): qué hora es noche, cuánto falta para el cambio, las horas raras.
* **La decisión del servidor**: Automático de día = claro, de noche = oscuro; la elección de la persona manda; el
  interruptor general apagado = claro; la galleta puesta a mano; la zona horaria de la persona no cuenta.
* **La pantalla de verdad** (HTTP): qué hoja de estilos enlaza ``/odoo`` y qué galletas deja; la mañana siguiente vuelve
  a claro; el sitio público, el login y /choferes no cambian ni un byte.
* **El menú y el aviso del navegador**: los tres temas, la palomita, el guardado y el aviso «Cambiar ahora».
"""
import html
import importlib.util
import json
import os
import re
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import file_path, mute_logger

from ..models.tema import ZONA, _cargar_zona, hora_en_letras, segundos_para_el_cambio, toca_oscuro
from .test_inicio_por_rol import ESPERAR_JS
from .test_modo_oscuro import COLORES_JS

CLAVE = 'tema_clave_123'
INICIO = '/odoo/action-dcasa_interfaz.action_dcasa_inicio'
DE_DIA = '2026-12-12 10:00'
DE_NOCHE = '2026-12-12 21:30'


def panama(texto):
    """Una hora de Panamá a partir de «AAAA-MM-DD HH:MM[:SS]»."""
    formato = '%Y-%m-%d %H:%M:%S' if texto.count(':') == 2 else '%Y-%m-%d %H:%M'
    return datetime.strptime(texto, formato).replace(tzinfo=ZONA)


def reloj(env, texto):
    """El reloj del tema marca esta hora de Panamá (también para el servidor de las pruebas de navegador, que es el
    mismo proceso). Úsalo con ``with``."""
    ahora = panama(texto)
    return patch.object(type(env['dcasa.tema.ajuste']), '_dcasa_ahora', lambda self: ahora)


def horario(env, activo=True, desde=18.0, hasta=6.0):
    env['dcasa.tema.ajuste'].sudo().search([]).write({'horario_activo': activo, 'desde': desde, 'hasta': hasta})


def elegir(env, usuario, tema):
    env['res.users.settings']._find_or_create_for_user(usuario).dcasa_tema = tema


@tagged('post_install', '-at_install')
class TestTemaCuenta(TransactionCase):
    """La cuenta de «¿ahora toca noche?», sin base de datos ni reloj."""

    def test_de_fabrica_la_noche_va_de_6_pm_a_6_am(self):
        for hora, oscuro in (('2026-12-12 17:59:59', False), ('2026-12-12 18:00', True), ('2026-12-12 23:59:59', True),
                             ('2026-12-13 00:00', True), ('2026-12-13 03:15', True), ('2026-12-13 05:59:59', True),
                             ('2026-12-13 06:00', False), ('2026-12-13 12:00', False)):
            self.assertEqual(toca_oscuro(panama(hora), 18.0, 6.0), oscuro, hora)

    def test_una_noche_que_no_cruza_la_medianoche(self):
        for hora, oscuro in (('2026-12-12 19:59', False), ('2026-12-12 20:00', True), ('2026-12-12 22:59', True),
                             ('2026-12-12 23:00', False)):
            self.assertEqual(toca_oscuro(panama(hora), 20.0, 23.0), oscuro, hora)

    def test_dos_horas_iguales_no_son_una_noche(self):
        for hora in ('2026-12-12 00:00', '2026-12-12 06:00', '2026-12-12 18:00'):
            self.assertFalse(toca_oscuro(panama(hora), 6.0, 6.0), hora)

    def test_media_hora_cuenta(self):
        self.assertTrue(toca_oscuro(panama('2026-12-12 18:30'), 18.5, 6.0))
        self.assertFalse(toca_oscuro(panama('2026-12-12 18:29'), 18.5, 6.0))

    def test_cuanto_falta_para_el_cambio(self):
        # (hora, segundos que faltan): la próxima hora de cambio, sea la de 6 p. m. o la de 6 a. m.
        for hora, segundos in (('2026-12-12 17:00', 3600), ('2026-12-12 17:59:59', 1), ('2026-12-12 10:00', 8 * 3600),
                               ('2026-12-12 21:30', 8 * 3600 + 1800), ('2026-12-13 05:00', 3600),
                               ('2026-12-13 00:00', 6 * 3600)):
            self.assertEqual(segundos_para_el_cambio(panama(hora), 18.0, 6.0), segundos, hora)

    def test_justo_a_la_hora_del_cambio_falta_para_el_siguiente_no_cero(self):
        self.assertEqual(segundos_para_el_cambio(panama('2026-12-12 18:00'), 18.0, 6.0), 12 * 3600)
        self.assertEqual(segundos_para_el_cambio(panama('2026-12-13 06:00'), 18.0, 6.0), 12 * 3600)

    def test_la_hora_en_letras(self):
        self.assertEqual(hora_en_letras(18.0), '6:00 p. m.')
        self.assertEqual(hora_en_letras(6.0), '6:00 a. m.')
        self.assertEqual(hora_en_letras(6.5), '6:30 a. m.')
        self.assertEqual(hora_en_letras(0.0), '12:00 a. m.')
        self.assertEqual(hora_en_letras(12.0), '12:00 p. m.')

    def test_sin_base_de_zonas_horarias_panama_es_menos_5_horas(self):
        """La imagen de producción es mínima: si no trae la base de zonas horarias el módulo NO puede fallar al cargar
        (sin él no arranca el panel); usa el desfase fijo de Panamá."""
        with patch('odoo.addons.dcasa_interfaz.models.tema.ZoneInfo', side_effect=ZoneInfoNotFoundError('sin tzdata')):
            zona = _cargar_zona()
        self.assertEqual(zona.utcoffset(None), timedelta(hours=-5))
        self.assertEqual(str(zona), 'America/Panama')

    def test_la_hora_la_pone_panama_no_la_maquina(self):
        """«Ahora» es la hora de Panamá (UTC-5, sin horario de verano): a las 00:30 UTC del 13 son las 7:30 p. m. del
        12."""
        with freeze_time('2026-12-13 00:30:00'):
            ahora = self.env['dcasa.tema.ajuste']._dcasa_ahora()
        self.assertEqual(ahora.utcoffset(), timedelta(hours=-5))
        self.assertEqual((ahora.day, ahora.hour, ahora.minute), (12, 19, 30))
        self.assertTrue(toca_oscuro(ahora, 18.0, 6.0))
        with freeze_time('2026-07-01 15:00:00'):   # en pleno verano de otros países: 10 a. m. en Panamá
            ahora = self.env['dcasa.tema.ajuste']._dcasa_ahora()
        self.assertEqual(ahora.hour, 10)
        self.assertFalse(toca_oscuro(ahora, 18.0, 6.0))


@tagged('post_install', '-at_install')
class TestTemaAjustes(TransactionCase):
    """La fila de ajustes de la tienda."""

    def test_de_fabrica_6_pm_a_6_am_y_el_cambio_apagado_en_una_base_nueva(self):
        """El valor del campo es lo de fábrica; la migración lo enciende en la tienda que ya existe (decisión del
        dueño: automático de fábrica). Una base nueva y las pruebas nacen con el cambio apagado para no depender de la
        hora de la máquina."""
        valores = self.env['dcasa.tema.ajuste'].default_get(['desde', 'hasta', 'horario_activo'])
        self.assertEqual((valores.get('desde'), valores.get('hasta'), valores.get('horario_activo', False)),
                         (18.0, 6.0, False))
        self.assertTrue(self.env.ref('dcasa_interfaz.tema_ajuste_principal'))

    def test_el_tema_de_cada_persona_nace_automatico(self):
        persona = new_test_user(self.env, login='tema_nueva', groups='base.group_user')
        self.assertEqual(self.env['res.users.settings']._find_or_create_for_user(persona).dcasa_tema, 'auto')

    @mute_logger('odoo.sql_db')
    def test_las_horas_deben_ser_distintas_y_del_dia(self):
        ajuste = self.env.ref('dcasa_interfaz.tema_ajuste_principal')
        with self.assertRaises(ValidationError):
            ajuste.write({'desde': 6.0, 'hasta': 6.0})
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            ajuste.write({'desde': 24.0})
            ajuste.flush_recordset()
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            ajuste.write({'hasta': -1.0})
            ajuste.flush_recordset()
        ajuste.write({'desde': 19.5, 'hasta': 5.25})
        self.assertEqual((ajuste.desde, ajuste.hasta), (19.5, 5.25))

    def test_gerencia_cambia_las_horas_y_la_vendedora_no(self):
        gerente = new_test_user(self.env, login='tema_gerente', groups='dcasa_base.group_gerencia')
        vendedora = new_test_user(self.env, login='tema_vendedora', groups='dcasa_base.group_vendedora')
        ajuste = self.env.ref('dcasa_interfaz.tema_ajuste_principal')
        ajuste.with_user(gerente).write({'desde': 19.0, 'hasta': 5.0, 'horario_activo': True})
        self.assertEqual((ajuste.desde, ajuste.hasta, ajuste.horario_activo), (19.0, 5.0, True))
        self.assertTrue(ajuste.with_user(vendedora).read(['desde']))   # lo puede ver
        with self.assertRaises(AccessError):
            ajuste.with_user(vendedora).write({'desde': 20.0})
        with self.assertRaises(AccessError):
            self.env['dcasa.tema.ajuste'].with_user(gerente).create({'desde': 20.0, 'hasta': 6.0})
        with self.assertRaises(AccessError):
            ajuste.with_user(gerente).unlink()

    def test_gerencia_encuentra_el_tema_en_ventas_configuracion(self):
        menu = self.env.ref('dcasa_interfaz.menu_dcasa_tema_ajuste')
        self.assertEqual(menu.parent_id, self.env.ref('sale.menu_sale_config'))
        gerencia = self.env.ref('dcasa_base.group_gerencia')
        self.assertIn(gerencia, menu.group_ids)
        self.assertEqual(menu.action.res_id, self.env.ref('dcasa_interfaz.tema_ajuste_principal').id)

    def test_la_migracion_enciende_el_cambio_una_vez(self):
        ruta = file_path('dcasa_interfaz/migrations/19.0.1.4.0/post-migrate.py')
        especificacion = importlib.util.spec_from_file_location('dcasa_interfaz_migracion_tema', ruta)
        migracion = importlib.util.module_from_spec(especificacion)
        especificacion.loader.exec_module(migracion)
        ajuste = self.env.ref('dcasa_interfaz.tema_ajuste_principal')
        ajuste.horario_activo = False
        migracion.migrate(self.cr, '19.0.1.3.0')
        self.assertTrue(ajuste.horario_activo, 'la migración enciende el cambio por horario')
        migracion.migrate(self.cr, '19.0.1.3.0')
        self.assertTrue(ajuste.horario_activo, 'repetirla no lo apaga')


@tagged('post_install', '-at_install')
class TestTemaDecision(TransactionCase):
    """Lo que decide el servidor para cada persona, a cada hora (``ir.http._dcasa_tema_decidir``)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = new_test_user(cls.env, login='tema_ana', groups='base.group_user')

    def decidir(self, hora, pref='auto', galletas=None, activo=True, persona=None):
        persona = persona or self.ana
        horario(self.env, activo=activo)
        elegir(self.env, persona, pref)
        with reloj(self.env, hora):
            return self.env['ir.http']._dcasa_tema_decidir(persona, galletas or {})

    def test_automatico_de_dia_es_claro(self):
        for hora in ('2026-12-12 06:00', '2026-12-12 10:00', '2026-12-12 17:59:59'):
            self.assertEqual(self.decidir(hora)['esquema'], 'light', hora)

    def test_automatico_de_noche_es_oscuro(self):
        for hora in ('2026-12-12 18:00', '2026-12-12 21:30', '2026-12-13 00:00', '2026-12-13 05:59:59'):
            self.assertEqual(self.decidir(hora)['esquema'], 'dark', hora)

    def test_la_zona_horaria_de_la_persona_no_cuenta(self):
        """Las horas son de Panamá para todos: alguien con la zona de Tokio ve claro a las 10 a. m. de Panamá."""
        self.ana.tz = 'Asia/Tokyo'
        self.assertEqual(self.decidir('2026-12-12 10:00')['esquema'], 'light')
        self.assertEqual(self.decidir('2026-12-12 21:30')['esquema'], 'dark')

    def test_dice_cuanto_falta_y_a_que_hora_es_el_cambio(self):
        tema = self.decidir('2026-12-12 10:00')
        self.assertEqual((tema['cambia_en_s'], tema['cambia_a']), (8 * 3600, '6:00 p. m.'))
        tema = self.decidir('2026-12-12 21:30')
        self.assertEqual((tema['cambia_en_s'], tema['cambia_a']), (8 * 3600 + 1800, '6:00 a. m.'))

    def test_claro_manda_aunque_sea_de_noche(self):
        tema = self.decidir('2026-12-12 23:00', pref='claro')
        self.assertEqual(tema['esquema'], 'light')
        self.assertEqual(tema['cambia_en_s'], 0, 'quien lo fijó no necesita aviso de cambio')

    def test_oscuro_manda_aunque_sea_de_dia(self):
        tema = self.decidir('2026-12-12 10:00', pref='oscuro')
        self.assertEqual(tema['esquema'], 'dark')
        self.assertEqual(tema['cambia_en_s'], 0)

    def test_con_el_cambio_apagado_automatico_es_claro_a_toda_hora(self):
        for hora in ('2026-12-12 10:00', '2026-12-12 23:00'):
            tema = self.decidir(hora, activo=False)
            self.assertEqual((tema['esquema'], tema['cambia_en_s']), ('light', 0), hora)

    def test_con_el_cambio_apagado_claro_y_oscuro_siguen_valiendo(self):
        self.assertEqual(self.decidir('2026-12-12 10:00', pref='oscuro', activo=False)['esquema'], 'dark')
        self.assertEqual(self.decidir('2026-12-12 23:00', pref='claro', activo=False)['esquema'], 'light')

    def test_las_horas_de_gerencia_mandan(self):
        horario(self.env, desde=20.0, hasta=4.0)
        elegir(self.env, self.ana, 'auto')
        with reloj(self.env, '2026-12-12 19:00'):
            self.assertEqual(self.env['ir.http']._dcasa_tema_decidir(self.ana, {})['esquema'], 'light')
        with reloj(self.env, '2026-12-12 20:00'):
            self.assertEqual(self.env['ir.http']._dcasa_tema_decidir(self.ana, {})['esquema'], 'dark')
        with reloj(self.env, '2026-12-13 04:00'):
            self.assertEqual(self.env['ir.http']._dcasa_tema_decidir(self.ana, {})['esquema'], 'light')

    def test_con_el_cambio_apagado_una_galleta_oscura_puesta_a_mano_manda(self):
        """El interruptor de antes dejaba ``color_scheme=dark`` en el navegador: con el cambio por horario apagado sigue
        valiendo como antes. (Es también como las pruebas de otros módulos piden la noche.)"""
        tema = self.decidir('2026-12-12 10:00', galletas={'color_scheme': 'dark'}, activo=False)
        self.assertEqual((tema['esquema'], tema['manual']), ('dark', True))

    def test_con_el_cambio_encendido_la_galleta_vieja_ya_no_manda(self):
        """Con el cambio por horario encendido (la tienda real), la galleta del interruptor de antes no deja a nadie en
        oscuro de día sin saber por qué: «Automático» sigue la hora y quien quiere oscuro fijo lo escoge en el menú."""
        tema = self.decidir('2026-12-12 10:00', galletas={'color_scheme': 'dark'})
        self.assertEqual((tema['esquema'], tema['manual']), ('light', False))
        tema = self.decidir('2026-12-12 21:30', galletas={'color_scheme': 'dark'})
        self.assertEqual((tema['esquema'], tema['manual']), ('dark', False))

    def test_la_galleta_que_dejo_el_servidor_no_es_una_orden(self):
        """La mañana siguiente la galleta aún dice «dark» (la dejó el servidor de noche), pero junto a su copia: es el
        espejo, no una elección. Toca claro."""
        tema = self.decidir('2026-12-13 10:00', galletas={'color_scheme': 'dark', 'dcasa_tema_espejo': 'dark'})
        self.assertEqual((tema['esquema'], tema['manual']), ('light', False))

    def test_la_galleta_clara_o_rara_no_obliga_a_nada(self):
        for valor in ('light', 'oscuro', 'DARK', 'dark2', '1', ''):
            tema = self.decidir('2026-12-12 21:30', galletas={'color_scheme': valor})
            self.assertEqual((tema['esquema'], tema['manual']), ('dark', False), valor)
            tema = self.decidir('2026-12-12 10:00', galletas={'color_scheme': valor})
            self.assertEqual((tema['esquema'], tema['manual']), ('light', False), valor)

    def test_la_eleccion_guardada_gana_a_la_galleta(self):
        self.assertEqual(self.decidir('2026-12-12 10:00', pref='claro', galletas={'color_scheme': 'dark'})['esquema'],
                         'light')

    def test_con_el_cambio_apagado_la_copia_del_servidor_tampoco_es_una_orden(self):
        """Gerencia apaga el cambio: las galletas que el servidor dejó de noche (dark/dark) no dejan a nadie en
        oscuro."""
        tema = self.decidir('2026-12-13 10:00', galletas={'color_scheme': 'dark', 'dcasa_tema_espejo': 'dark'},
                            activo=False)
        self.assertEqual((tema['esquema'], tema['manual']), ('light', False))

    def test_fuera_de_una_peticion_el_esquema_es_claro(self):
        horario(self.env)
        with reloj(self.env, DE_NOCHE):
            self.assertEqual(self.env['ir.http'].color_scheme(), 'light')


@tagged('post_install', '-at_install')
class TestTemaEnElServidor(HttpCase):
    """La pantalla de verdad: qué hoja enlaza ``/odoo``, qué galletas deja y que lo público no se entera."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = new_test_user(cls.env, login='tema_web', groups='base.group_user', password=CLAVE)

    def setUp(self):
        super().setUp()
        horario(self.env)
        elegir(self.env, self.ana, 'auto')

    def entrar(self):
        self.authenticate('tema_web', CLAVE)

    def hojas(self, respuesta):
        return sorted(set(re.findall(r'href="([^"]*/web/assets/[^"]*\.css)"', respuesta.text)))

    def esquema(self, respuesta):
        enlaces = self.hojas(respuesta)
        oscuras = [e for e in enlaces if 'assets_web_dark' in e]
        claras = [e for e in enlaces if 'web.assets_web.min.css' in e]
        self.assertEqual(len(oscuras) + len(claras), 1, f'una sola hoja del panel: {enlaces}')
        return 'dark' if oscuras else 'light'

    def sesion(self, respuesta):
        texto = html.unescape(respuesta.text)
        inicio = texto.index('odoo.__session_info__ = ') + len('odoo.__session_info__ = ')
        return json.JSONDecoder().raw_decode(texto[inicio:])[0]

    def abrir(self, hora, **kw):
        with reloj(self.env, hora):
            return self.url_open('/odoo', **kw)

    def test_de_noche_en_automatico_llega_oscuro_y_con_sus_galletas(self):
        self.entrar()
        respuesta = self.abrir(DE_NOCHE)
        self.assertEqual(self.esquema(respuesta), 'dark')
        self.assertEqual(respuesta.cookies.get('color_scheme'), 'dark', 'el panel de Odoo lee esta galleta')
        self.assertEqual(respuesta.cookies.get('dcasa_tema_espejo'), 'dark')
        self.assertIn('no-store', respuesta.headers.get('Cache-Control', ''))
        tema = self.sesion(respuesta)['dcasa_tema']
        self.assertEqual((tema['esquema'], tema['pref'], tema['manual']), ('dark', 'auto', False))
        self.assertEqual((tema['cambia_en_s'], tema['cambia_a']), (8 * 3600 + 1800, '6:00 a. m.'))

    def test_de_dia_en_automatico_llega_claro(self):
        self.entrar()
        respuesta = self.abrir(DE_DIA)
        self.assertEqual(self.esquema(respuesta), 'light')
        self.assertEqual(respuesta.cookies.get('color_scheme'), 'light')
        tema = self.sesion(respuesta)['dcasa_tema']
        self.assertEqual((tema['esquema'], tema['cambia_en_s'], tema['cambia_a']), ('light', 8 * 3600, '6:00 p. m.'))

    def test_la_manana_siguiente_vuelve_a_claro_sin_que_nadie_haga_nada(self):
        """El navegador se queda con las galletas de la noche; la mañana siguiente el servidor decide otra vez."""
        self.entrar()
        self.assertEqual(self.esquema(self.abrir('2026-12-12 23:00')), 'dark')
        self.assertEqual(self.opener.cookies.get('color_scheme'), 'dark')
        manana = self.abrir('2026-12-13 07:00')
        self.assertEqual(self.esquema(manana), 'light')
        self.assertEqual(self.opener.cookies.get('color_scheme'), 'light')
        self.assertEqual(self.esquema(self.abrir('2026-12-13 18:05')), 'dark')

    def test_la_hora_de_corte_exacta(self):
        self.entrar()
        self.assertEqual(self.esquema(self.abrir('2026-12-12 17:59:59')), 'light')
        self.assertEqual(self.esquema(self.abrir('2026-12-12 18:00:00')), 'dark')
        self.assertEqual(self.esquema(self.abrir('2026-12-13 05:59:59')), 'dark')
        self.assertEqual(self.esquema(self.abrir('2026-12-13 06:00:00')), 'light')

    def test_la_eleccion_de_la_persona_gana_a_la_hora(self):
        self.entrar()
        elegir(self.env, self.ana, 'claro')
        self.assertEqual(self.esquema(self.abrir(DE_NOCHE)), 'light')
        elegir(self.env, self.ana, 'oscuro')
        respuesta = self.abrir(DE_DIA)
        self.assertEqual(self.esquema(respuesta), 'dark')
        self.assertEqual(self.sesion(respuesta)['dcasa_tema']['cambia_en_s'], 0)

    def test_con_el_cambio_apagado_siempre_claro(self):
        horario(self.env, activo=False)
        self.entrar()
        self.assertEqual(self.esquema(self.abrir(DE_NOCHE)), 'light')

    def test_con_el_cambio_apagado_la_galleta_puesta_a_mano_manda_y_no_se_pisa(self):
        horario(self.env, activo=False)
        self.entrar()
        respuesta = self.abrir(DE_DIA, cookies={'color_scheme': 'dark'})
        self.assertEqual(self.esquema(respuesta), 'dark')
        self.assertIsNone(respuesta.cookies.get('color_scheme'), 'el servidor no pisa lo que la persona puso a mano')
        self.assertTrue(self.sesion(respuesta)['dcasa_tema']['manual'])

    def test_con_el_cambio_encendido_la_galleta_vieja_se_reescribe(self):
        """La tienda real: quien tenía el «Modo oscuro» de antes en su navegador ve claro de día y el servidor
        corrige la galleta; nadie se queda en oscuro sin saber por qué."""
        self.entrar()
        respuesta = self.abrir(DE_DIA, cookies={'color_scheme': 'dark'})
        self.assertEqual(self.esquema(respuesta), 'light')
        self.assertEqual(respuesta.cookies.get('color_scheme'), 'light')
        self.assertFalse(self.sesion(respuesta)['dcasa_tema']['manual'])

    def test_la_hoja_oscura_y_la_clara_son_las_de_siempre(self):
        """Nada nuevo en las hojas: es la misma ``web.assets_web`` / ``web.assets_web_dark`` de antes."""
        self.entrar()
        self.assertIn('web.assets_web_dark.min.css', ''.join(self.hojas(self.abrir(DE_NOCHE))))
        self.assertIn('web.assets_web.min.css', ''.join(self.hojas(self.abrir(DE_DIA))))

    def test_el_sitio_publico_el_login_y_choferes_no_cambian_con_la_hora(self):
        """Lo público es siempre claro: a las 9:30 p. m., con el panel oscuro y hasta con la galleta oscura puesta, ni
        una de estas páginas cambia de hojas de estilo, ni lleva la hoja oscura, ni deja galletas del tema."""
        rutas = ('/', '/shop', '/web/login', '/choferes', '/mi-cuenta')

        def foto(cookies=None):
            vistas = {}
            for ruta in rutas:
                respuesta = self.url_open(ruta, cookies=cookies, allow_redirects=False)
                self.assertNotIn(respuesta.status_code, (500, 502, 503), f'{ruta}: {respuesta.status_code}')
                self.assertNotIn('assets_web_dark', respuesta.text, ruta)
                self.assertNotIn('color_scheme', respuesta.headers.get('Set-Cookie', ''), ruta)
                self.assertNotIn('dcasa_tema_espejo', respuesta.headers.get('Set-Cookie', ''), ruta)
                vistas[ruta] = (respuesta.status_code, self.hojas(respuesta))
            return vistas

        # Visitante sin cuenta.
        with reloj(self.env, DE_DIA):
            de_dia = foto()
        with reloj(self.env, DE_NOCHE):
            de_noche = foto()
            de_noche_con_galleta = foto({'color_scheme': 'dark'})
        self.assertEqual(de_dia, de_noche)
        self.assertEqual(de_dia, de_noche_con_galleta)
        self.assertTrue(any(hojas for _estado, hojas in de_dia.values()), 'el sitio trae sus hojas de estilo')
        # Alguien del equipo con la sesión abierta y su panel en oscuro, mirando el sitio.
        self.entrar()
        with reloj(self.env, DE_NOCHE):
            self.assertEqual(self.esquema(self.url_open('/odoo')), 'dark')
            del_equipo = foto({'color_scheme': 'dark'})
        for ruta in rutas:
            if ruta in ('/', '/shop'):
                self.assertEqual(del_equipo[ruta][1], de_dia[ruta][1], f'{ruta} es el mismo con el panel en oscuro')

    def test_el_sitio_publico_no_lleva_nada_del_modo_oscuro(self):
        """La hoja del sitio se arma con ``web.assets_frontend``: ni un archivo de ``oscuro/`` entra (también lo vigila
        test_modo_oscuro) y su CSS compilado no trae los nombres que solo existen de noche."""
        paquete = self.env['ir.qweb']._get_asset_bundle('web.assets_frontend', css=True, js=False)
        css = paquete.css().raw.decode()
        self.assertIn('o_', css, 'la hoja del sitio compila')
        self.assertNotIn('--dc-relleno', css)
        self.assertNotIn('--dc-en-relleno', css)
        self.assertNotIn('--dc-cabeza', css)

    def test_quien_no_es_del_equipo_no_recibe_tema(self):
        """Un cliente con cuenta (portal) no entra al panel: ni hoja oscura ni galletas del tema."""
        new_test_user(self.env, login='tema_portal', groups='base.group_portal', password=CLAVE)
        self.authenticate('tema_portal', CLAVE)
        respuesta = self.abrir(DE_NOCHE, allow_redirects=False)
        self.assertNotIn('assets_web_dark', respuesta.text)
        self.assertNotIn('color_scheme', respuesta.headers.get('Set-Cookie', ''))
        self.assertNotIn('dcasa_tema_espejo', respuesta.headers.get('Set-Cookie', ''))


@tagged('post_install', '-at_install')
class TestTemaEnElNavegador(HttpCase):
    """Lo que se ve y se toca: oscuro de noche sin tocar nada, claro de día, el menú y el aviso del cambio."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = new_test_user(cls.env, login='tema_nav', groups='base.group_user,sales_team.group_sale_salesman',
                                password=CLAVE)

    def setUp(self):
        super().setUp()
        if os.environ.get('DCASA_SIN_NAVEGADOR'):
            self.skipTest('sin navegador')
        horario(self.env)
        elegir(self.env, self.ana, 'auto')

    def correr(self, cuerpo, hora=DE_DIA, ruta=INICIO):
        codigo = '(async () => {' + COLORES_JS + cuerpo + "console.log('test successful'); })();"
        with reloj(self.env, hora):
            self.browser_js(ruta, codigo, login='tema_nav')

    PINTA = """
        await esperar(() => document.querySelector('.o_dcasa_inicio .o_dcasa_atajo'), 'el Inicio');
        pide('body', OSCURO, 'el fondo del panel');
        pide('.o_main_navbar', OSCURO, 'la barra de arriba');
        pide('.o_dcasa_inicio', OSCURO, 'el Inicio');
        const oscuras = hojas().filter((h) => h.includes('assets_web_dark')).length;
        if (OSCURO ? oscuras !== 1 : oscuras !== 0) { throw new Error('hojas enlazadas: ' + JSON.stringify(hojas())); }
        const galleta = (document.cookie.split('; ').find((c) => c.startsWith('color_scheme=')) || '').split('=')[1];
        if (galleta !== (OSCURO ? 'dark' : 'light')) { throw new Error('la galleta dice ' + galleta); }
    """

    def test_de_noche_sin_tocar_nada_el_panel_sale_oscuro(self):
        self.correr('const OSCURO = true;' + self.PINTA, hora=DE_NOCHE)

    def test_de_dia_sin_tocar_nada_el_panel_sale_claro(self):
        self.correr('const OSCURO = false;' + self.PINTA, hora=DE_DIA)

    def test_la_eleccion_fija_el_tema_a_cualquier_hora(self):
        elegir(self.env, self.ana, 'oscuro')
        self.correr('const OSCURO = true;' + self.PINTA, hora=DE_DIA)
        elegir(self.env, self.ana, 'claro')
        self.correr('const OSCURO = false;' + self.PINTA, hora=DE_NOCHE)

    def test_el_menu_del_usuario_trae_los_tres_temas_y_guarda_la_eleccion(self):
        """Menú de usuario: «Tema automático», «Tema claro» y «Tema oscuro», con palomita en el elegido; al tocar uno se
        guarda en los ajustes de la persona, se borra la galleta puesta a mano y se recarga (aquí la recarga se cambia
        por una marca para que la prueba no se pierda)."""
        self.correr(r"""
            const { tema } = odoo.loader.modules.get('@dcasa_interfaz/js/tema');
            let recargas = 0;
            tema.recargar = () => { recargas += 1; };
            const FILA = (clave) => `.dropdown-item[data-menu="dcasa_tema_${clave}"]`;
            const abrir = async () => {
                (await esperar(() => document.querySelector('.o_user_menu button'), 'el menú de usuario')).click();
                return esperar(() => document.querySelector(FILA('auto')), 'los temas del menú');
            };
            await abrir();
            igual(['auto', 'claro', 'oscuro'].map((c) => document.querySelector(FILA(c)).textContent.trim()),
                ['Tema automático', 'Tema claro', 'Tema oscuro'], 'los tres temas');
            igual(['auto', 'claro', 'oscuro'].map((c) => !!document.querySelector(FILA(c) + ' .fa-check')),
                [true, false, false], 'la palomita está en «automático»');
            document.querySelector('.o_user_menu button').click();
            // Una galleta puesta a mano de antes se borra al escoger.
            document.cookie = 'color_scheme=dark; path=/';
            await esperar(() => !document.querySelector(FILA('auto')), 'que cierre el menú');
            await abrir();
            document.querySelector(FILA('oscuro')).click();
            await esperar(() => recargas >= 1, 'la recarga tras escoger');
            igual(tema.actual(), 'oscuro', 'lo que quedó marcado');
            igual(document.cookie.includes('color_scheme=dark'), false, 'la galleta puesta a mano se borró');
        """, ruta=INICIO)
        self.env['res.users.settings'].invalidate_model()
        self.assertEqual(self.env['res.users.settings']._find_or_create_for_user(self.ana).dcasa_tema, 'oscuro')

    def test_volver_a_automatico_borra_la_galleta_de_antes(self):
        """Quien había encendido el modo oscuro en este navegador (galleta puesta a mano) lo ve marcado como «oscuro» y,
        al escoger «automático», queda en el horario."""
        elegir(self.env, self.ana, 'auto')
        horario(self.env, activo=False)   # (con el cambio encendido esa galleta vieja ya no manda)
        codigo = '(async () => {' + ESPERAR_JS + r"""
            const { tema } = odoo.loader.modules.get('@dcasa_interfaz/js/tema');
            let recargas = 0;
            tema.recargar = () => { recargas += 1; };
            igual(tema.info().manual, true, 'la pantalla llegó oscura por la galleta puesta a mano');
            igual(tema.actual(), 'oscuro', 'se marca «oscuro»');
            await tema.poner('auto');
            await esperar(() => recargas >= 1, 'la recarga');
            igual(document.cookie.includes('color_scheme=dark'), false, 'la galleta de antes se borró');
            console.log('test successful');
        })();"""
        with reloj(self.env, DE_DIA):
            self.browser_js(INICIO, codigo, login='tema_nav', cookies={'color_scheme': 'dark'})
        self.env['res.users.settings'].invalidate_model()
        self.assertEqual(self.env['res.users.settings']._find_or_create_for_user(self.ana).dcasa_tema, 'auto')

    def test_el_aviso_del_cambio_de_hora_ofrece_cambiar_ahora_y_no_recarga_solo(self):
        self.correr(r"""
            const { tema, temaService } = odoo.loader.modules.get('@dcasa_interfaz/js/tema');
            const { browser } = odoo.loader.modules.get('@web/core/browser/browser');
            const avisos = [];
            const notification = { add: (mensaje, opciones) => avisos.push({ mensaje, opciones }) };
            let recargas = 0;
            tema.recargar = () => { recargas += 1; };
            // La pantalla llegó de día (cambia en 8 horas): el servicio programa UN aviso para esa hora, sin recargar.
            const esperas = [];
            const antes = browser.setTimeout;
            browser.setTimeout = (fn, ms) => { esperas.push({ fn, ms }); return 1; };
            try { temaService.start({}, { notification }); } finally { browser.setTimeout = antes; }
            igual(esperas.length, 1, 'un solo aviso programado');
            igual(esperas[0].ms, 8 * 3600 * 1000, 'a las 8 horas, que es lo que falta para las 6 p. m.');
            igual(avisos.length, 0, 'todavía no avisa');
            esperas[0].fn();
            igual(avisos.length, 1, 'avisa al llegar la hora');
            igual(recargas, 0, 'avisar no recarga la pantalla de quien está escribiendo');
            if (!avisos[0].mensaje.includes('Ya son las 6:00 p. m.') || !avisos[0].mensaje.includes('oscuro')) {
                throw new Error('el aviso dice: ' + avisos[0].mensaje);
            }
            igual(avisos[0].opciones.buttons.map((b) => b.name), ['Cambiar ahora'], 'el botón');
            avisos[0].opciones.buttons[0].onClick();
            igual(recargas, 1, '«Cambiar ahora» sí recarga');
        """, hora=DE_DIA)

    def test_el_aviso_llega_solo_a_la_hora_sin_recargar_ni_cambiar_la_pantalla(self):
        """De punta a punta con el reloj de verdad del navegador: la pantalla llega a las 5:59:55 p. m. (claro); cinco
        segundos después sale el aviso «Cambiar ahora». La pantalla no se recarga ni cambia de hoja de estilos sola
        (quien escribe en un formulario no puede perder lo suyo)."""
        self.correr(r"""
            window.__sin_recargar = true;
            pide('body', false, 'el fondo del panel al llegar');
            const aviso = await esperar(() => document.querySelector('.o_notification'), 'el aviso del cambio de hora');
            const texto = aviso.textContent.replace(/\s+/g, ' ');
            if (!texto.includes('Ya son las 6:00 p. m.') || !texto.includes('Cambiar ahora')) {
                throw new Error('el aviso dice: ' + texto);
            }
            if (window.__sin_recargar !== true) { throw new Error('la pantalla se recargó sola'); }
            pide('body', false, 'el fondo del panel después del aviso (sigue claro hasta que se recargue)');
            if (hojas().some((h) => h.includes('assets_web_dark'))) { throw new Error('cambió de hoja sola'); }
        """, hora='2026-12-12 17:59:55')

    def test_sin_cambio_por_horario_no_hay_aviso(self):
        horario(self.env, activo=False)
        self.correr(r"""
            const { tema, temaService } = odoo.loader.modules.get('@dcasa_interfaz/js/tema');
            const { browser } = odoo.loader.modules.get('@web/core/browser/browser');
            igual(tema.info().cambia_en_s, 0, 'el servidor no manda hora de cambio');
            const esperas = [];
            const antes = browser.setTimeout;
            browser.setTimeout = (fn, ms) => { esperas.push(ms); return 1; };
            try { temaService.start({}, { notification: { add() {} } }); } finally { browser.setTimeout = antes; }
            igual(esperas.length, 0, 'ni un aviso programado');
        """, hora=DE_NOCHE)

    def test_el_codigo_del_tema(self):
        """Sin navegador: lo que dice el código (los tres renglones en el menú de la persona, su ajuste del servidor y
        el servicio del aviso)."""
        with open(file_path('dcasa_interfaz/static/src/js/tema.js'), encoding='utf-8') as archivo:
            js = archivo.read()
        self.assertIn('registry.category("user_menuitems").add(`dcasa_tema_${clave}`', js)
        self.assertIn('registry.category("services").add("dcasa_tema", temaService)', js)
        self.assertIn('user.setUserSettings(AJUSTE, valor)', js)
        self.assertIn('export const AJUSTE = "dcasa_tema";', js)
        self.assertNotIn('location.reload()', js.split('recargar() {')[0], 'solo recargar() recarga la pantalla')
