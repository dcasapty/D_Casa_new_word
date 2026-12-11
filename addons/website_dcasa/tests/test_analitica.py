"""Google Analytics tras el aviso de cookies (docs/ANALITICA.md): lo que dibuja el servidor y la pantalla de Ajustes.

El navegador de verdad (sin ID, con ID sin aceptar y con ID aceptado) está en ``test_analitica_navegador.py``.
Ninguna prueba llama a Google.
"""
import os
from unittest.mock import patch

from werkzeug.test import EnvironBuilder

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from ..models.analitica import RE_ID_MEDICION, es_produccion, normalizar_id, pagina_sin_analitica
from .ajustes_navegador import GuardarAjustesComoElNavegador, sitio_por_codigo

ID = 'G-ABC123XYZ4'
CLAVE_STAFF = 'clave-staff-analitica-123'


def peticion(ruta):
    """Una petición de werkzeug como la que ve ``request.httprequest`` (``ruta`` puede traer ``?consulta``)."""
    return EnvironBuilder(path=ruta.split('?')[0], query_string=ruta.partition('?')[2]).get_request()


@tagged('post_install', '-at_install')
class TestIdDeMedicion(TransactionCase):
    """El ID es el campo nativo de Odoo (``website.google_analytics_key``); aquí solo se valida y se normaliza."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')

    def test_de_fabrica_no_hay_id_ni_aviso_de_cookies(self):
        sitio = self.env['website'].create({'name': 'Sitio sin Google Analytics'})
        self.assertFalse(sitio.google_analytics_key)
        self.assertFalse(sitio.cookies_bar)
        self.assertIsNone(sitio._dcasa_analitica_clave())

    def test_formas_validas_y_no_validas(self):
        for bueno in (ID, 'G-ABCD', 'G-XXXXXXXXXXX', 'G-0123456789'):
            with self.subTest(bueno=bueno):
                self.assertTrue(RE_ID_MEDICION.match(bueno))
        for malo in ('', 'GTM-ABC1234', 'UA-1234567-1', 'AW-123456789', 'G-', 'G-abc', 'G-ABC DEF', 'ABC123XYZ4',
                     'G-ABC123XYZ4;alert(1)', 'G-<script>', "G-A'B", 'G-' + 'A' * 21):
            with self.subTest(malo=malo):
                self.assertFalse(RE_ID_MEDICION.match(malo))

    def test_se_normaliza_lo_que_se_copia_con_espacios_o_en_minusculas(self):
        self.assertEqual(normalizar_id('  g-abc123xyz4 \n'), ID)
        self.assertEqual(normalizar_id(ID), ID)
        self.assertEqual(normalizar_id('gtm-abc123'), 'gtm-abc123', 'Lo demás: tal cual')
        self.assertEqual(normalizar_id(False), '')
        self.website._dcasa_analitica_guardar('  g-abc123xyz4 ')
        self.assertEqual(self.website.google_analytics_key, ID)

    def test_un_id_que_no_es_de_ga4_se_rechaza_con_un_mensaje_claro(self):
        for malo in ('GTM-ABC1234', 'UA-1234567-1', 'abc', 'G-abc def'):
            with self.subTest(malo=malo), mute_logger('odoo.sql_db'), self.assertRaisesRegex(
                    ValidationError, 'empieza por «G-»'), self.env.cr.savepoint():
                self.website.google_analytics_key = malo
        self.assertFalse(self.website.google_analytics_key)

    def test_con_un_id_se_enciende_el_aviso_de_cookies_y_se_marcan_las_paginas_del_borde(self):
        """Sin el aviso nadie puede aceptar y la etiqueta nunca cargaría: pegar el ID lo enciende. Las páginas
        guardadas en el borde llevan el ID, así que se vuelven a armar."""
        self.assertFalse(self.website.cookies_bar)
        self.env.cr.precommit.data.pop('dcasa_tienda_borde.pendientes', None)
        self.website._dcasa_analitica_guardar(ID)
        self.assertEqual(self.website.google_analytics_key, ID)
        self.assertTrue(self.website.cookies_bar)
        if 'dcasa.tienda.pendiente' in self.env:
            self.assertIn(0, self.env.cr.precommit.data.get('dcasa_tienda_borde.pendientes', {}))

    def test_quitar_el_id_no_apaga_el_aviso_de_cookies_pero_deja_sin_medicion(self):
        self.website._dcasa_analitica_guardar(ID)
        self.website._dcasa_analitica_guardar('')
        self.assertFalse(self.website.google_analytics_key)
        self.assertIsNone(self.website._dcasa_analitica_clave())
        self.assertTrue(self.website.cookies_bar, 'El aviso lo pueden estar usando Meta o el mapa: no se apaga')

    def test_la_misma_clave_otra_vez_no_vuelve_a_marcar_nada(self):
        self.website._dcasa_analitica_guardar(ID)
        self.env.cr.precommit.data.pop('dcasa_tienda_borde.pendientes', None)
        self.website._dcasa_analitica_guardar(ID)
        self.assertNotIn(0, self.env.cr.precommit.data.get('dcasa_tienda_borde.pendientes', {}))

    def test_solo_el_entorno_de_produccion_es_produccion(self):
        for valor, esperado in (('produccion', True), (' Produccion ', True), ('staging', False), ('', False)):
            with self.subTest(valor=valor), patch.dict(os.environ, {'DCASA_ENTORNO': valor}):
                self.assertEqual(es_produccion(), esperado)
        with patch.dict(os.environ):
            os.environ.pop('DCASA_ENTORNO', None)
            self.assertFalse(es_produccion())


@tagged('post_install', '-at_install')
class TestPaginasSinAnalitica(TransactionCase):
    """Lo mismo que el píxel de Meta: nada de Google en las páginas con datos de la persona en la dirección."""

    def test_paginas_con_datos_de_la_persona(self):
        for ruta in ('/my', '/my/orders/12?access_token=abc', '/en/my/home', '/mi-cuenta', '/socios',
                     '/socios/terminos', '/web/login', '/odoo/action-1', '/payment/status', '/brian', '/contactus',
                     '/shop/address',
                     '/previsualiza-tu-cuarto', '/shop?search=6000-1234', '/shop?search=ana@example.com',
                     '/shop?search=60001234', '/shop/cart?x_token=1', '/shop?access_token=1'):
            with self.subTest(ruta=ruta):
                self.assertTrue(pagina_sin_analitica(peticion(ruta)))

    def test_paginas_que_si_se_miden(self):
        for ruta in ('/', '/shop', '/shop?search=cama+king', '/shop/cama-king-12', '/privacidad', '/visitanos',
                     '/shop/checkout', '/shop/confirmation', '/black-weekend',
                     '/?utm_source=facebook&utm_medium=cpc&utm_campaign=cama-king&fbclid=IwAR0123456789',
                     '/?gclid=Cj0KCQiA1234567890', '/shop?search=6000'):
            with self.subTest(ruta=ruta):
                self.assertFalse(pagina_sin_analitica(peticion(ruta)))


@tagged('post_install', '-at_install')
class TestRenderAnalitica(HttpCase):
    """Lo que el servidor dibuja: sin ID nada; con ID, solo el atributo (nunca el <script> de Google)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.staff = new_test_user(cls.env, login='ga_staff', password=CLAVE_STAFF, groups='base.group_user')

    def setUp(self):
        super().setUp()
        parche = patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion'})
        parche.start()
        self.addCleanup(parche.stop)
        self.website.cookies_bar = False
        self.website.google_analytics_key = False

    def encender(self, clave=ID):
        self.website._dcasa_analitica_guardar(clave)   # también enciende el aviso de cookies
        self.assertTrue(self.website.cookies_bar)

    def pagina(self, ruta='/'):
        self.authenticate(None, None)
        respuesta = self.url_open(ruta)
        self.assertEqual(respuesta.status_code, 200, ruta)
        return respuesta.text

    def assertSinGoogle(self, html):
        """Ni la etiqueta ni nada nuestro. (El vigilante de terceros de Odoo, con el aviso de cookies encendido,
        nombra ``googletagmanager.com`` en su lista de dominios bloqueados: eso no es una etiqueta.)"""
        minusculas = html.lower()
        for prohibido in ('gtag/js', 'gtag(', 'datalayer', 'tracking_code', 'dcasa_gtag', 'data-dcasa-ga',
                          '<script src="https://www.google'):
            self.assertNotIn(prohibido, minusculas)

    def test_sin_id_ninguna_pagina_lleva_nada_de_google(self):
        for ruta in ('/', '/shop', '/privacidad', '/visitanos'):
            with self.subTest(ruta=ruta):
                self.assertSinGoogle(self.pagina(ruta))

    def test_con_id_solo_el_atributo_y_nunca_el_script_de_google(self):
        """La plantilla nativa de Odoo (``#tracking_code``) descargaba gtag.js antes del aviso: ya no sale."""
        self.encender()
        for ruta in ('/', '/shop', '/privacidad'):
            with self.subTest(ruta=ruta):
                html = self.pagina(ruta)
                self.assertIn(f'data-dcasa-ga="{ID}"', html)
                self.assertEqual(html.count('data-dcasa-ga='), 1)
                for prohibido in ('gtag/js', 'gtag(', 'dataLayer', 'tracking_code', 'dcasa_gtag'):
                    self.assertNotIn(prohibido, html)
                self.assertNotRegex(html, r'<script[^>]*src="[^"]*(googletagmanager|google-analytics)')

    def test_con_id_pero_sin_aviso_de_cookies_no_se_dibuja_nada_de_google_ni_lo_nativo(self):
        self.encender()
        self.website.cookies_bar = False
        self.assertSinGoogle(self.pagina('/'))

    def test_el_atributo_va_en_el_contenedor_de_toda_la_pagina(self):
        self.encender()
        self.assertRegex(self.pagina('/'), r'<div[^>]*id="wrapwrap"[^>]*data-dcasa-ga="G-ABC123XYZ4"|'
                                           r'<div[^>]*data-dcasa-ga="G-ABC123XYZ4"[^>]*id="wrapwrap"')

    def test_un_valor_raro_guardado_a_la_fuerza_no_se_dibuja(self):
        """Aunque alguien dejara en el sitio un valor que no es un ID de medición (por SQL, o con un ``write`` hecho
        antes de la validación), el servidor no lo copia a la página."""
        for malo in ('G-ABC"><script>alert(1)</script>', 'GTM-ABC1234', 'UA-1234567-1', '<b>', 'g-abc123xyz4',
                     'G-ABC123XYZ4;'):
            with self.subTest(malo=malo):
                sitio = self.env['website'].new({'google_analytics_key': malo, 'cookies_bar': True})
                self.assertIsNone(sitio._dcasa_analitica_clave())
                self.assertIsNone(sitio._dcasa_analitica_del_sitio())
                self.assertIsNone(sitio._dcasa_analitica_html())
        bueno = self.env['website'].new({'google_analytics_key': f' {ID} ', 'cookies_bar': True})
        self.assertEqual(bueno._dcasa_analitica_del_sitio(), ID)

    def test_fuera_de_produccion_no_hay_medicion(self):
        self.encender()
        for entorno in ('staging', ''):
            with self.subTest(entorno=entorno), patch.dict(os.environ, {'DCASA_ENTORNO': entorno}):
                html = self.pagina('/')
                self.assertSinGoogle(html)
                self.assertIn('Solo las necesarias', html, 'El aviso de cookies sigue')

    def test_el_personal_con_sesion_no_se_mide(self):
        self.encender()
        self.authenticate(self.staff.login, CLAVE_STAFF)
        self.assertSinGoogle(self.url_open('/').text)

    def test_paginas_con_datos_de_la_persona_sin_medicion_y_con_referrer_corto(self):
        self.encender()
        for ruta in ('/shop?search=6000-1234', '/shop?search=ana@example.com', '/shop?x_token=1'):
            with self.subTest(ruta=ruta):
                html = self.pagina(ruta)
                self.assertNotIn('data-dcasa-ga', html)
                self.assertIn('<meta name="referrer" content="origin"/>', html)
        # La campaña sí se mide, y la página normal no necesita el referrer corto.
        html = self.pagina('/?utm_source=facebook&utm_campaign=cama-king&fbclid=IwAR0123456789')
        self.assertIn(f'data-dcasa-ga="{ID}"', html)
        self.assertNotIn('content="origin"', html)

    def test_sin_id_las_paginas_con_datos_no_llevan_el_referrer_corto_de_google(self):
        html = self.pagina('/shop?search=6000-1234')
        self.assertNotIn('content="origin"', html)

    def test_el_aviso_de_cookies_dice_lo_de_google_solo_con_el_id_puesto(self):
        self.website.cookies_bar = True
        self.assertNotIn('Google Analytics', self.pagina('/'))
        self.encender()
        html = ' '.join(self.pagina('/').split())
        self.assertIn('o_dcasa_aviso_analitica', html)
        self.assertIn('Si aceptas, también medimos las visitas con Google Analytics, sin tu nombre, correo ni celular.',
                      html)
        self.assertIn('id="cookies-consent-all"', html)

    def test_con_meta_y_google_a_la_vez_el_aviso_dice_las_dos_cosas_y_cada_uno_lleva_su_atributo(self):
        """El aviso de cookies de Meta (``dcasa_meta_eventos``) reemplaza el primer texto del aviso: el de Google va
        aparte y se conserva. Solo corre con ese módulo instalado (en el CI están todos)."""
        if 'dcasa.meta.evento' not in self.env:
            self.skipTest('dcasa_meta_eventos no está instalado')
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('dcasa_meta.pixel_id', '123456789012345')
        ICP.set_param('dcasa_meta.pixel_activo', 'True')
        self.encender()
        html = ' '.join(self.pagina('/').split())
        self.assertIn('data-dcasa-meta-pixel="123456789012345"', html)
        self.assertIn(f'data-dcasa-ga="{ID}"', html)
        self.assertIn('Usamos cookies propias para que la tienda funcione.', html)
        self.assertIn('también usamos las de Meta (Facebook e Instagram)', html)
        self.assertIn('Si aceptas, también medimos las visitas con Google Analytics', html)
        self.assertLess(html.index('las de Meta (Facebook e Instagram)'), html.index('con Google Analytics'))
        self.assertEqual(html.count('id="cookies-consent-all"'), 1)

    def test_la_politica_de_privacidad_dice_lo_de_google_solo_con_el_id_puesto(self):
        self.assertNotIn('privacidad-analitica', self.pagina('/privacidad'))
        self.encender()
        html = ' '.join(self.pagina('/privacidad').split())
        self.assertIn('id="privacidad-analitica"', html)
        self.assertIn('Medición de visitas con Google Analytics', html)
        self.assertIn('Nunca le mandamos a Google tu nombre, tu correo ni tu celular', html)
        self.assertIn('Tu consentimiento: sin aceptar el aviso de cookies, la etiqueta de Google ni se descarga', html)
        self.assertIn('También usamos las de Google Analytics para contar las visitas', html)
        self.assertIn('id="privacidad-meta"', html, 'Lo de Meta sigue donde estaba')

    def test_el_cuerpo_de_la_politica_se_dibuja_solo_sin_el_sitio(self):
        """La compuerta de Meta dibuja ``privacidad_cuerpo`` sin petición (no hay ``website``): no se cae. (Con el
        aviso de cookies encendido Odoo no dibuja nada sin petición: así lo prueba también la de Meta.)"""
        self.encender()
        self.website.cookies_bar = False
        qweb = self.env['ir.qweb'].with_context(website_id=self.website.id)
        html = str(qweb._render('website_dcasa.privacidad_cuerpo', {}))
        self.assertIn('id="privacidad-meta"', html)
        self.assertNotIn('privacidad-analitica', html)


@tagged('post_install', '-at_install')
class TestAjustesAnalitica(TransactionCase):
    """Ajustes › Google Analytics: donde la dueña (administradora sin «Editor y diseñador») pega el ID."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sitio_por_codigo(cls.env)   # como en producción: nadie es «Editor y diseñador»
        cls.website = cls.env.ref('website.default_website')
        cls.duena = new_test_user(cls.env, login='ga_duena', groups='base.group_user,base.group_system')
        cls.gerencia = new_test_user(cls.env, login='ga_gerencia', groups='base.group_user,dcasa_base.group_gerencia')

    def ajustes(self, **valores):
        return self.env['res.config.settings'].with_user(self.duena).create(valores)

    def test_la_pantalla_la_ve_un_administrador_y_no_gerencia(self):
        vista = self.env['res.config.settings'].with_user(self.duena).get_views([(False, 'form')])['views']['form']
        self.assertIn('name="dcasa_analitica_id"', vista['arch'])
        menu = self.env.ref('website_dcasa.menu_dcasa_analitica_ajustes')
        self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(self.duena)._visible_menu_ids())
        self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(self.gerencia)._visible_menu_ids())
        with self.assertRaises(AccessError, msg='Ajustes es solo de administradores'):
            self.env['res.config.settings'].with_user(self.gerencia).get_views([(False, 'form')])
        self.assertIn("'module': 'website_dcasa'", menu.action.context)

    def test_la_duena_sin_disenador_pega_el_id_y_queda_en_el_campo_nativo(self):
        """Escribir en el sitio es del grupo «Editor y diseñador» (nadie lo tiene): la pantalla escribe con sudo."""
        for xmlid in ('website.group_website_designer', 'website.group_website_restricted_editor'):
            self.assertFalse(self.duena.has_group(xmlid), xmlid)
        with self.assertRaises(AccessError):
            self.website.with_user(self.duena).write({'google_analytics_key': ID})   # lo nativo no le sirve
        self.assertFalse(self.website.google_analytics_key)
        ajustes = self.ajustes()
        self.assertFalse(ajustes.dcasa_analitica_id)
        self.assertIn('Apagado', ajustes.dcasa_analitica_estado)
        self.ajustes(dcasa_analitica_id=' g-abc123xyz4 ').execute()
        self.assertEqual(self.website.google_analytics_key, ID, 'Es el campo nativo de Odoo')
        self.assertTrue(self.website.cookies_bar, 'Al guardar se enciende el aviso de cookies')
        otra_vez = self.ajustes()
        self.assertEqual(otra_vez.dcasa_analitica_id, ID)
        self.assertIn('Listo', otra_vez.dcasa_analitica_estado)

    def test_un_id_malo_no_se_guarda_y_dice_por_que(self):
        for malo in ('GTM-ABC1234', 'UA-1234567-1', 'hola'):
            with self.subTest(malo=malo), mute_logger('odoo.sql_db'), self.assertRaisesRegex(
                    ValidationError, 'empieza por «G-»'), self.env.cr.savepoint():
                self.ajustes(dcasa_analitica_id=malo).execute()
        self.assertFalse(self.website.google_analytics_key)
        sin_guardar = self.env['res.config.settings'].with_user(self.duena).new({'dcasa_analitica_id': 'hola'})
        self.assertIn('no tiene la forma G-', sin_guardar.dcasa_analitica_estado)

    def test_vaciar_el_campo_apaga_la_medicion(self):
        self.ajustes(dcasa_analitica_id=ID).execute()
        self.ajustes(dcasa_analitica_id='').execute()
        self.assertFalse(self.website.google_analytics_key)

    def test_guardar_otros_ajustes_no_toca_el_id(self):
        self.website.google_analytics_key = ID
        self.ajustes(dcasa_apartado_dias=9).execute()   # otro ajuste del mismo formulario (campos fuera de pantalla)
        self.assertEqual(self.website.google_analytics_key, ID)

    def test_el_estado_avisa_cuando_el_servidor_no_es_el_de_produccion(self):
        with patch.dict(os.environ, {'DCASA_ENTORNO': 'staging'}):
            self.assertIn('no es el de producción', self.ajustes(dcasa_analitica_id=ID).dcasa_analitica_estado)
        with patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion'}):
            self.assertNotIn('no es el de producción', self.ajustes(dcasa_analitica_id=ID).dcasa_analitica_estado)


@tagged('post_install', '-at_install')
class TestAjustesAnaliticaComoElNavegador(GuardarAjustesComoElNavegador):
    """Lo mismo, con las llamadas que hace el navegador al abrir Ajustes y pulsar «Guardar» (la dueña es
    administradora sin «Editor y diseñador»)."""

    def sitio(self):
        sitio = self.env.ref('website.default_website')
        sitio.invalidate_recordset()
        return sitio

    def test_pegar_el_id_y_guardar_desde_la_pantalla(self):
        sitio = self.sitio()
        self.assertFalse(sitio.google_analytics_key)
        self.guardar_ajustes('ajustes_duena', {'dcasa_analitica_id': ' g-abc123xyz4 '})
        self.assertEqual(self.sitio().google_analytics_key, ID)
        self.assertTrue(self.sitio().cookies_bar)
        # Guardar otra pantalla sin tocar el campo no borra ni cambia el ID (el campo viaja con su valor actual).
        self.guardar_ajustes('ajustes_duena')
        self.assertEqual(self.sitio().google_analytics_key, ID)

    def test_un_id_que_no_es_g_no_se_guarda_y_la_pantalla_dice_por_que(self):
        with self.assertRaisesRegex(AssertionError, 'empieza por «G-»'):
            self.guardar_ajustes('ajustes_duena', {'dcasa_analitica_id': 'GTM-ABC1234'})
        self.assertFalse(self.sitio().google_analytics_key)

    def test_vaciar_el_campo_y_guardar_apaga_la_medicion(self):
        self.guardar_ajustes('ajustes_duena', {'dcasa_analitica_id': ID})
        self.guardar_ajustes('ajustes_duena', {'dcasa_analitica_id': ''})
        self.assertFalse(self.sitio().google_analytics_key)
