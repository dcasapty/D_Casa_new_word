"""Google Analytics en Chrome de verdad: los tres casos (docs/ANALITICA.md). Ninguna petición sale a Google: las de
fuera del sitio pasan por ``fetch_proxy`` y aquí se anotan (y se contestan con un ``gtag.js`` de mentira).

1. Sin ID: no carga nada, ni un solo error en la consola.
2. Con ID pero sin aceptar las cookies (o con «Solo las necesarias»): no se pide nada a Google ni existe ``gtag``.
3. Con ID y las cookies aceptadas: ``gtag.js`` se pide UNA sola vez (aunque se acepte dos veces o Odoo ya hubiera puesto
   la suya) y ``gtag`` lleva el consentimiento, ``js`` y ``config`` sin ningún dato de la persona.
"""
import contextlib
import json
import os
from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tests.common import HOST, ChromeBrowser

ID = 'G-ABC123XYZ4'
ACEPTADAS = json.dumps({'required': True, 'optional': True}, separators=(',', ':'))
SOLO_NECESARIAS = json.dumps({'required': True, 'optional': False}, separators=(',', ':'))
# Datos de una persona inventada: ningún evento de Google puede llevar nada de esto, ni como valor ni como nombre del
# parámetro (``ad_user_data`` es un consentimiento, no un dato de la persona: por eso se comparan nombres completos).
VALORES_PERSONALES = ('6000-1234', '60001234', 'ana@example.com', 'Ana Prueba')
PARAMETROS_PERSONALES = {'user_id', 'user_data', 'email', 'phone', 'phone_number', 'first_name', 'last_name', 'name',
                         'address', 'em', 'ph'}

# Anota los errores de la página para comprobarlos al final (sessionStorage sobrevive a la navegación).
VIGILAR_ERRORES = """
(() => {
    const anotar = (texto) => {
        try {
            const lista = JSON.parse(sessionStorage.getItem('dcasaErrores') || '[]');
            lista.push(String(texto));
            sessionStorage.setItem('dcasaErrores', JSON.stringify(lista));
        } catch (e) { /* about:blank */ }
    };
    window.addEventListener('error', (ev) => anotar(ev.message));
    window.addEventListener('unhandledrejection', (ev) => anotar(ev.reason));
    const error = console.error;
    console.error = function () { anotar(Array.from(arguments).join(' ')); return error.apply(console, arguments); };
})();
"""
ESPERAR_LISTA = """
    const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
    for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
    await esperar(400);
    const llamadas = () => (window.dataLayer || []).map((x) => JSON.parse(JSON.stringify(Array.from(x))));
    const scriptsDeGoogle = () => [...document.scripts].filter(
        (s) => (s.src || '').includes('googletagmanager')).length;
"""


@tagged('post_install', '-at_install')
class TestAnaliticaNavegador(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')

    def setUp(self):
        super().setUp()
        parche = patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion'})
        parche.start()
        self.addCleanup(parche.stop)
        self.externas = []
        self.website.google_analytics_key = False
        self.website.cookies_bar = True

    def encender(self):
        self.website._dcasa_analitica_guardar(ID)

    def fetch_proxy(self, url):
        self.externas.append(url)
        if 'googletagmanager.com' in url:
            return self.make_fetch_proxy_response('/* gtag.js de prueba: no hace nada */')
        return super().fetch_proxy(url)

    def pedidas_a_google(self):
        return [u for u in self.externas if 'google' in u and 'fonts.googleapis' not in u]

    @contextlib.contextmanager
    def _chrome(self, cookie=None):
        browser = ChromeBrowser(self, headless=True)
        with self.allow_requests(browser=browser), contextlib.ExitStack() as atexit:
            atexit.callback(self._wait_remaining_requests)
            atexit.enter_context(browser.cleanup)
            if 'bus.bus' in self.env.registry:
                from odoo.addons.bus.websocket import CloseCode, WebsocketConnectionHandler, _kick_all  # noqa: PLC0415
                atexit.callback(_kick_all, CloseCode.KILL_NOW)
                atexit.enter_context(patch.object(
                    WebsocketConnectionHandler, 'websocket_allowed', return_value=True))
            self.authenticate(None, None, browser=browser)
            self.cr.flush()
            self.cr.clear()
            browser._websocket_request('Page.addScriptToEvaluateOnNewDocument', params={'source': VIGILAR_ERRORES})
            if cookie:
                browser.set_cookie('website_cookies_bar', cookie, '/', HOST)
            yield browser

    def _abrir(self, browser, ruta):
        browser.navigate_to(self.base_url() + ruta, wait_stop=True)
        self.assertTrue(browser._wait_ready(), f'{ruta} no terminó de cargar')

    def _evaluar(self, browser, expresion, timeout=90):
        res = browser._websocket_request('Runtime.evaluate', params={
            'expression': expresion, 'awaitPromise': True, 'returnByValue': True}, timeout=timeout)
        resultado = res['result']
        self.assertNotEqual(resultado.get('subtype'), 'error', f'JavaScript falló: {res}')
        return resultado.get('value')

    def _errores(self, browser):
        return self._evaluar(browser, "JSON.parse(sessionStorage.getItem('dcasaErrores') || '[]')")

    def assertSinDatosPersonales(self, llamadas):
        texto = json.dumps(llamadas, ensure_ascii=False).lower()
        for dato in VALORES_PERSONALES:
            self.assertNotIn(dato.lower(), texto, f'Un dato personal viajó a Google: {dato}')

        def nombres(valor):
            if isinstance(valor, dict):
                for clave, hijo in valor.items():
                    yield clave
                    yield from nombres(hijo)
            elif isinstance(valor, list):
                for hijo in valor:
                    yield from nombres(hijo)

        self.assertFalse(PARAMETROS_PERSONALES & set(nombres(llamadas)), f'Un parámetro personal viajó: {llamadas}')

    # ------------------------------------------------------------------ 1. sin ID

    def test_1_sin_id_no_carga_nada_y_no_hay_errores_en_la_consola(self):
        with self._chrome() as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                const aviso = document.querySelector('#cookies-consent-all');
                if (aviso) { aviso.click(); await esperar(400); }
                return {
                    atributo: document.querySelector('[data-dcasa-ga]') !== null,
                    gtag: typeof window.gtag, dataLayer: typeof window.dataLayer,
                    scripts: scriptsDeGoogle(), propio: document.getElementById('dcasa_gtag') !== null,
                };
            })()""")
            self.assertEqual(self._errores(browser), [], 'La consola no tiene errores')
        self.assertEqual(r, {'atributo': False, 'gtag': 'undefined', 'dataLayer': 'undefined', 'scripts': 0,
                             'propio': False})
        self.assertEqual(self.pedidas_a_google(), [], 'Nadie le pidió nada a Google')

    # ------------------------------------------------------------------ 2. con ID, sin consentimiento

    def test_2_con_id_sin_aceptar_no_carga_y_con_solo_las_necesarias_tampoco(self):
        self.encender()
        with self._chrome() as browser:
            self._abrir(browser, '/')
            antes = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                return {
                    id: document.querySelector('[data-dcasa-ga]')?.getAttribute('data-dcasa-ga'),
                    hayAviso: document.querySelector('#cookies-consent-all') !== null,
                    gtag: typeof window.gtag, dataLayer: typeof window.dataLayer, scripts: scriptsDeGoogle(),
                };
            })()""")
            self.assertEqual(self._errores(browser), [])
            despues = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                document.querySelector('#cookies-consent-essential').click();
                await esperar(500);
                document.querySelector('a[href*="api.whatsapp.com/send"], a[href^="/whatsapp"]')?.addEventListener(
                    'click', (ev) => ev.preventDefault(), { once: true });
                document.querySelector('a[href*="api.whatsapp.com/send"], a[href^="/whatsapp"]')?.click();
                await esperar(200);
                return { gtag: typeof window.gtag, dataLayer: typeof window.dataLayer, scripts: scriptsDeGoogle() };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(
            antes, {'id': ID, 'hayAviso': True, 'gtag': 'undefined', 'dataLayer': 'undefined', 'scripts': 0},
            'Con el ID pero sin aceptar: la página lleva el ID y nada más')
        self.assertEqual(despues, {'gtag': 'undefined', 'dataLayer': 'undefined', 'scripts': 0},
                         '«Solo las necesarias»: Google no carga nunca')
        self.assertEqual(self.pedidas_a_google(), [], 'Nadie le pidió nada a Google')

    def test_2b_quien_ya_habia_elegido_solo_las_necesarias_no_carga_nada(self):
        self.encender()
        with self._chrome(cookie=SOLO_NECESARIAS) as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                return { gtag: typeof window.gtag, scripts: scriptsDeGoogle() };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(r, {'gtag': 'undefined', 'scripts': 0})
        self.assertEqual(self.pedidas_a_google(), [])

    # ------------------------------------------------------------------ 3. con ID y consentimiento

    def test_3_al_aceptar_carga_gtag_una_sola_vez_sin_datos_personales(self):
        self.encender()
        with self._chrome() as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                const antes = { gtag: typeof window.gtag, scripts: scriptsDeGoogle() };
                document.querySelector('#cookies-consent-all').click();
                await esperar(500);
                // Aceptar otra vez (otro evento de Odoo) no duplica nada.
                document.dispatchEvent(new Event('optionalCookiesAccepted'));
                await esperar(300);
                return { antes, gtag: typeof window.gtag, scripts: scriptsDeGoogle(), llamadas: llamadas(),
                         propios: document.querySelectorAll('script#dcasa_gtag').length,
                         src: document.getElementById('dcasa_gtag')?.getAttribute('src') };
            })()""")
            self.assertEqual(self._errores(browser), [], 'La consola no tiene errores')
        self.assertEqual(r['antes'], {'gtag': 'undefined', 'scripts': 0}, 'Antes de aceptar no había nada')
        self.assertEqual(r['gtag'], 'function')
        self.assertEqual(r['scripts'], 1, 'gtag.js una sola vez')
        self.assertEqual(r['propios'], 1)
        self.assertEqual(r['src'], f'https://www.googletagmanager.com/gtag/js?id={ID}')
        self.assertEqual(self.pedidas_a_google(), [f'https://www.googletagmanager.com/gtag/js?id={ID}'])
        llamadas = r['llamadas']
        self.assertEqual([c[0] for c in llamadas], ['consent', 'js', 'config'])
        self.assertEqual(llamadas[0][1], 'default')
        self.assertEqual(llamadas[0][2], {'ad_storage': 'denied', 'ad_user_data': 'denied',
                                          'ad_personalization': 'denied', 'analytics_storage': 'granted'})
        self.assertEqual(llamadas[2][1], ID)
        self.assertEqual(llamadas[2][2], {'allow_google_signals': False, 'allow_ad_personalization_signals': False})
        self.assertSinDatosPersonales(llamadas)

    def test_3b_con_las_cookies_ya_aceptadas_carga_al_abrir_la_pagina_una_vez(self):
        self.encender()
        with self._chrome(cookie=ACEPTADAS) as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                return { gtag: typeof window.gtag, scripts: scriptsDeGoogle(), llamadas: llamadas() };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(r['gtag'], 'function')
        self.assertEqual(r['scripts'], 1)
        self.assertEqual(self.pedidas_a_google(), [f'https://www.googletagmanager.com/gtag/js?id={ID}'])
        self.assertEqual([c[0] for c in r['llamadas']], ['consent', 'js', 'config'])

    def test_3c_si_ya_hay_una_etiqueta_de_google_no_se_duplica(self):
        """Si Odoo (o quien sea) ya puso su ``gtag.js``, aceptar no descarga una segunda ni repite el ``config``."""
        self.encender()
        with self._chrome() as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                const nativa = document.createElement('script');
                nativa.id = 'tracking_code';
                nativa.async = true;
                const id = document.querySelector('[data-dcasa-ga]').getAttribute('data-dcasa-ga');
                nativa.setAttribute('src', 'https://www.googletagmanager.com/gtag/js?id=' + id);
                document.head.appendChild(nativa);
                document.querySelector('#cookies-consent-all').click();
                await esperar(600);
                return { scripts: scriptsDeGoogle(), propios: document.querySelectorAll('script#dcasa_gtag').length,
                         llamadas: llamadas() };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(r['scripts'], 1, 'Solo la que ya estaba')
        self.assertEqual(r['propios'], 0)
        self.assertEqual(r['llamadas'], [], 'Ni un segundo config')
        self.assertEqual(len(self.pedidas_a_google()), 1)

    def test_3d_toque_al_boton_de_whatsapp_es_un_evento_sin_datos_y_solo_con_la_medicion_activa(self):
        self.encender()
        with self._chrome(cookie=ACEPTADAS) as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                document.addEventListener('click', (ev) => { if (ev.target.closest('a')) { ev.preventDefault(); } });
                const enlace = document.querySelector(
                    'a[href*="api.whatsapp.com/send"], a[href^="/whatsapp"], a[href*="wa.me/"]');
                if (!enlace) { return { sinEnlace: true }; }
                enlace.click();
                await esperar(200);
                return { llamadas: llamadas() };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertFalse(r.get('sinEnlace'), 'La portada no trae el botón de WhatsApp')
        eventos = [c for c in r['llamadas'] if c[0] == 'event']
        self.assertEqual(eventos, [['event', 'whatsapp_click', {'transport_type': 'beacon'}]])
        self.assertSinDatosPersonales(r['llamadas'])

    def test_3e_arrepentirse_frena_la_medicion_y_borra_las_cookies_de_google(self):
        self.encender()
        with self._chrome(cookie=ACEPTADAS) as browser:
            self._abrir(browser, '/')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                document.cookie = '_ga=GA1.1.111.222; path=/';
                document.cookie = '_ga_ABC123XYZ4=GS2.1.s1; path=/';
                const antes = document.cookie.includes('_ga=');
                document.dispatchEvent(new Event('optionalCookiesDenied'));
                await esperar(200);
                const ultima = llamadas().at(-1);
                return { antes, despues: document.cookie.includes('_ga'), ultima,
                         apagado: window['ga-disable-G-ABC123XYZ4'] };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertTrue(r['antes'])
        self.assertFalse(r['despues'], 'Las cookies _ga se borraron')
        self.assertTrue(r['apagado'], 'La medición quedó apagada para esta página')
        self.assertEqual(r['ultima'], ['consent', 'update', {'analytics_storage': 'denied'}])

    def test_4_pagina_con_datos_de_la_persona_no_mide_aunque_haya_aceptado(self):
        self.encender()
        with self._chrome(cookie=ACEPTADAS) as browser:
            self._abrir(browser, '/shop?search=6000-1234')
            r = self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + """
                return { atributo: document.querySelector('[data-dcasa-ga]') !== null, gtag: typeof window.gtag,
                         scripts: scriptsDeGoogle() };
            })()""")
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(r, {'atributo': False, 'gtag': 'undefined', 'scripts': 0})
        self.assertEqual(self.pedidas_a_google(), [])
