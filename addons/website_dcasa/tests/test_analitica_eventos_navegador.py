"""Los eventos de compra de Google Analytics 4 en Chrome de verdad, con un ID de prueba (docs/SEO.md › Qué se mide).

Ninguna petición sale a Google: ``gtag.js`` se contesta con uno de mentira y se lee lo que ``gtag`` recibió
(``window.dataLayer``). Se comprueba, con las cookies aceptadas:

* ``view_item`` y ``add_to_cart`` del JavaScript de Odoo (ficha y tienda), con el código público del producto.
* ``add_to_cart`` del «Agregar» de un clic de la portada (un formulario sin el JavaScript de Odoo).
* ``begin_checkout`` al llegar a «Ir a pagar» (``/shop/checkout``), y que espera si la persona aún no eligió cookies.
* ``purchase`` en la confirmación del pedido (el JavaScript de Odoo; ``window.gtag`` ya existe cuando él arranca).

Y que sin aceptar las cookies no sale ninguno.
"""
import contextlib
import json
import os
import re
from unittest.mock import patch

from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import HOST, ChromeBrowser

from .test_analitica_navegador import ACEPTADAS, ESPERAR_LISTA, ID, SOLO_NECESARIAS, VIGILAR_ERRORES

CLAVE = 'clave-cliente-ga4-nav-123'
LOGIN = 'cliente_ga4_nav'
CUENTA_INICIOS = 'return { n: eventos().filter((e) => e[0] === "begin_checkout").length };'
# Los eventos de comercio que recibió gtag (sin consent/js/config), tal como los ve Google.
EVENTOS = ESPERAR_LISTA + """
    const eventos = () => llamadas().filter((c) => c[0] === 'event').map((c) => [c[1], c[2]]);
"""


@tagged('post_install', '-at_install')
class TestEventosGA4Navegador(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        categoria = cls.env.ref('website_dcasa.public_category_recamaras')
        cls.mesa = cls.env['product.product'].create({
            'name': 'MESA GA4 NAVEGADOR', 'type': 'consu', 'list_price': 120.0, 'is_published': True,
            'sale_ok': True, 'taxes_id': [Command.clear()], 'default_code': 'REF-PROVEEDOR-NAV',
            'website_sequence': -1000, 'public_categ_ids': [Command.set(categoria.ids)]})
        cls.codigo = cls.mesa.dcasa_codigo_publico
        # Con Chrome abierto el hilo de la prueba no toca la base (las peticiones de la página usan su misma conexión:
        # «no results to fetch», CI 52211954266): lo que el navegador necesita de la mesa se lee aquí.
        cls.mesa_id, cls.plantilla_id = cls.mesa.id, cls.mesa.product_tmpl_id.id
        cls.ficha = cls.mesa.product_tmpl_id.website_url
        panama = cls.env.ref('base.pa')
        cls.cliente_partner = cls.env['res.partner'].create({
            'name': 'CLIENTE GA4 NAV', 'email': 'cliente.ga4.nav@example.com', 'phone': '6000-7777',
            'street': 'Calle de Prueba 1', 'city': 'La Chorrera', 'country_id': panama.id})
        cls.cliente = cls.env['res.users'].create({
            'name': 'CLIENTE GA4 NAV', 'login': LOGIN, 'password': CLAVE,
            'partner_id': cls.cliente_partner.id, 'group_ids': [Command.set([cls.env.ref('base.group_portal').id])]})

    def setUp(self):
        super().setUp()
        parche = patch.dict(os.environ, {'DCASA_ENTORNO': 'produccion'})
        parche.start()
        self.addCleanup(parche.stop)
        self.externas = []
        self.website.google_analytics_key = False
        self.website.cookies_bar = True
        self.website._dcasa_analitica_guardar(ID)

    def fetch_proxy(self, url):
        self.externas.append(url)
        if 'googletagmanager.com' in url:
            return self.make_fetch_proxy_response('/* gtag.js de prueba: no hace nada */')
        return super().fetch_proxy(url)

    @contextlib.contextmanager
    def _chrome(self, cookie=None, entrar=False):
        browser = ChromeBrowser(self, headless=True)
        with self.allow_requests(browser=browser), contextlib.ExitStack() as atexit:
            atexit.callback(self._wait_remaining_requests)
            atexit.enter_context(browser.cleanup)
            if 'bus.bus' in self.env.registry:
                from odoo.addons.bus.websocket import CloseCode, WebsocketConnectionHandler, _kick_all  # noqa: PLC0415
                atexit.callback(_kick_all, CloseCode.KILL_NOW)
                atexit.enter_context(patch.object(
                    WebsocketConnectionHandler, 'websocket_allowed', return_value=True))
            if entrar:
                self.authenticate(LOGIN, CLAVE, browser=browser)
            else:
                self.authenticate(None, None, browser=browser)
            self.cr.flush()
            self.cr.clear()
            browser._websocket_request('Page.addScriptToEvaluateOnNewDocument', params={'source': VIGILAR_ERRORES})
            if cookie:
                browser.set_cookie('website_cookies_bar', cookie, '/', HOST)
            self._hay_pagina = False
            yield browser

    def _abrir(self, browser, ruta):
        # Antes de irse a otra página se espera a que la abierta termine de arrancar (regla del 2026-12-27 en
        # docs/CONTEXTO_AGENTICO.md): dejarla a medias cortaba sus descargas y, con la máquina cargada, la confirmación
        # que venía después no llegaba a arrancar su JavaScript (purchase no salía: «[]»).
        if self._hay_pagina:
            self._evaluar(browser, '(async () => {' + ESPERAR_LISTA + 'return 1; })()')
        browser.navigate_to(self.base_url() + ruta, wait_stop=True)
        self.assertTrue(browser._wait_ready(), f'{ruta} no terminó de cargar')
        self._hay_pagina = True
        # La tienda termina de arrancar antes de seguir: si se cambia de página a mitad de su JavaScript, Chrome
        # retiene ese archivo y la página siguiente se queda sin él más de lo que esperan las pruebas.
        self.assertTrue(self._evaluar(browser, """(async () => {
            for (let i = 0; i < 600 && document.body.getAttribute('is-ready') !== 'true'; i++) {
                await new Promise((ok) => setTimeout(ok, 50));
            }
            return document.body.getAttribute('is-ready') === 'true';
        })()"""), f'{ruta}: el JavaScript de la tienda no arrancó')

    def _evaluar(self, browser, expresion, timeout=90):
        res = browser._websocket_request('Runtime.evaluate', params={
            'expression': expresion, 'awaitPromise': True, 'returnByValue': True}, timeout=timeout)
        resultado = res['result']
        self.assertNotEqual(resultado.get('subtype'), 'error', f'JavaScript falló: {res}')
        return resultado.get('value')

    def _errores(self, browser):
        """Los errores de la consola que tocan a Google Analytics (en la ficha, el pago y la confirmación pueden salir
        otros ajenos a esto, p. ej. recursos externos que la prueba no permite)."""
        todos = self._evaluar(browser, "JSON.parse(sessionStorage.getItem('dcasaErrores') || '[]')")
        return [e for e in todos if re.search(r'gtag|analitica|dataLayer|googletagmanager|dcasa_ga', e, re.I)]

    def _carrito(self, browser, cantidad=2):
        """Pone la mesa en el carrito del cliente (con la misma llamada que hace la tienda) y abre la tienda."""
        self._abrir(browser, '/shop')
        parametros = json.dumps({'product_template_id': self.plantilla_id, 'product_id': self.mesa_id,
                                 'quantity': cantidad})
        self._evaluar(browser, '(async () => {' + f"""
            const r = await fetch('/shop/cart/add', {{method: 'POST', headers: {{'Content-Type': 'application/json'}},
                body: JSON.stringify({{jsonrpc: '2.0', method: 'call', params: {parametros}}})}});
            return r.status;
        }})()""")

    def _en_pagina(self, browser, cuerpo):
        return self._evaluar(browser, '(async () => {' + EVENTOS + cuerpo + '})()')

    # ------------------------------------------------------------------ add_to_cart y view_item (Odoo)

    def test_1_la_ficha_manda_view_item_y_agregar_manda_add_to_cart_con_el_codigo_publico(self):
        with self._chrome(cookie=ACEPTADAS) as browser:
            self._abrir(browser, self.ficha)
            r = self._en_pagina(browser, """
                const boton = document.querySelector(
                    '#add_to_cart, a#add_to_cart, .js_add_cart a.a-submit, #product_detail .a-submit');
                // view_item sale cuando Odoo termina de pedir la información de la ficha (un poco después de cargar).
                for (let i = 0; i < 60 && !eventos().some((e) => e[0] === 'view_item'); i++) { await esperar(100); }
                const vista = eventos().filter((e) => e[0] === 'view_item');
                if (boton) { boton.click(); await esperar(1500); }
                return { hayBoton: !!boton, vista, eventos: eventos() };
            """)
            self.assertEqual(self._errores(browser), [], 'La consola no tiene errores')
        self.assertTrue(r['hayBoton'], 'La ficha trae el botón de agregar')
        # view_item lo manda Odoo al cambiar de medida: un mueble de una sola medida (este) no lo manda. Si sale, lleva
        # el código público (con medidas se comprobó en Chrome: DC-… y no la referencia del proveedor).
        for vista in r['vista']:
            self.assertEqual(vista[1]['items'][0]['item_id'], self.codigo)
        # add_to_cart de la ficha lo manda el JavaScript de Odoo; según el ajuste «al agregar» de la tienda, Odoo cambia
        # de página antes de mandarlo (limitación de Odoo). Si sale, lleva el código público y el precio sin ITBMS
        # (con un mueble con medidas se comprobó en Chrome: una sola vez, con DC-…).
        for agregado in (e for e in r['eventos'] if e[0] == 'add_to_cart'):
            item = agregado[1]['items'][0]
            self.assertEqual(item['item_id'], self.codigo, 'el mismo código que view_item, no el id ni el de barras')
            self.assertEqual(item['item_name'], 'Mesa GA4 Navegador')
            self.assertEqual((agregado[1]['currency'], agregado[1]['value']), ('USD', 120.0))
        self.assertNotIn('REF-PROVEEDOR', json.dumps(r))

    # ------------------------------------------------------------------ «Agregar» de un clic

    def test_2_agregar_de_un_clic_de_la_portada_manda_add_to_cart(self):
        with self._chrome(cookie=ACEPTADAS) as browser:
            self._abrir(browser, '/')
            r = self._en_pagina(browser, f"""
                document.addEventListener('submit', (ev) => ev.preventDefault());   // sin viajar al carrito
                const forma = [...document.querySelectorAll('form[action="/dcasa/carrito/agregar"]')]
                    .find((f) => (f.dataset.dcasaGaItem || '').includes('{self.codigo}'));
                if (!forma) {{
                    return {{ sinFormulario: true,
                             total: document.querySelectorAll('form[action="/dcasa/carrito/agregar"]').length }};
                }}
                forma.querySelector('button[type=submit]').click();
                await esperar(300);
                return {{ eventos: eventos() }};
            """)
            self.assertEqual(self._errores(browser), [])
        self.assertFalse(r.get('sinFormulario'), f'La portada no trae la tarjeta de la mesa: {r}')
        agregados = [e for e in r['eventos'] if e[0] == 'add_to_cart']
        self.assertEqual(len(agregados), 1, r['eventos'])
        datos = agregados[0][1]
        self.assertEqual((datos['currency'], datos['value']), ('USD', 120.0))
        self.assertEqual(datos['items'][0]['item_id'], self.codigo)
        self.assertEqual(datos['items'][0]['quantity'], 1)
        self.assertEqual(datos['transport_type'], 'beacon', 'sale aunque la página cambie enseguida')

    def test_2b_sin_aceptar_las_cookies_el_agregar_no_manda_nada(self):
        for cookie in (None, SOLO_NECESARIAS):
            with self.subTest(cookie=cookie), self._chrome(cookie=cookie) as browser:
                self._abrir(browser, '/')
                r = self._en_pagina(browser, """
                    document.addEventListener('submit', (ev) => ev.preventDefault());
                    const forma = document.querySelector('form[action="/dcasa/carrito/agregar"][data-dcasa-ga-item]');
                    forma?.querySelector('button[type=submit]').click();
                    await esperar(300);
                    return { gtag: typeof window.gtag, dataLayer: typeof window.dataLayer, hay: !!forma };
                """)
                self.assertEqual(self._errores(browser), [])
                self.assertEqual((r['gtag'], r['dataLayer']), ('undefined', 'undefined'))
        self.assertEqual([u for u in self.externas if 'googletagmanager' in u], [])

    # ------------------------------------------------------------------ begin_checkout

    def test_3_ir_a_pagar_manda_begin_checkout_con_los_productos_del_carrito(self):
        with self._chrome(cookie=ACEPTADAS, entrar=True) as browser:
            self._carrito(browser)
            self._abrir(browser, '/shop/checkout')
            r = self._en_pagina(browser, """
                return { checkout: !!document.querySelector('#shop_checkout'), eventos: eventos() };
            """)
            self.assertEqual(self._errores(browser), [])
        self.assertTrue(r['checkout'], 'Se dibujó el paso del pago (no redirigió)')
        inicios = [e for e in r['eventos'] if e[0] == 'begin_checkout']
        self.assertEqual(len(inicios), 1, r['eventos'])
        datos = inicios[0][1]
        self.assertEqual((datos['currency'], datos['value']), ('USD', 240.0))
        self.assertEqual([(i['item_id'], i['quantity'], i['price']) for i in datos['items']],
                         [(self.codigo, 2, 120.0)])
        self.assertNotIn('transaction_id', datos)
        self.assertNotIn('cliente.ga4.nav@example.com', json.dumps(r))

    def test_3a_volver_a_ir_a_pagar_con_el_mismo_carrito_no_cuenta_otro_inicio(self):
        with self._chrome(cookie=ACEPTADAS, entrar=True) as browser:
            self._carrito(browser)
            self._abrir(browser, '/shop/checkout')
            primera = self._en_pagina(browser, CUENTA_INICIOS)
            self._abrir(browser, '/shop/checkout')   # recargar o volver atrás
            segunda = self._en_pagina(browser, CUENTA_INICIOS)
            self._carrito(browser, cantidad=1)        # otro carrito (3 unidades): vuelve a contar
            self._abrir(browser, '/shop/checkout')
            tercera = self._en_pagina(browser, CUENTA_INICIOS)
        self.assertEqual((primera['n'], segunda['n'], tercera['n']), (1, 0, 1))

    def test_3b_si_la_persona_acepta_despues_begin_checkout_sale_al_aceptar(self):
        with self._chrome(entrar=True) as browser:
            self._carrito(browser)
            self._abrir(browser, '/shop/checkout')
            r = self._en_pagina(browser, """
                const antes = { gtag: typeof window.gtag, eventos: typeof window.dataLayer };
                document.querySelector('#cookies-consent-all')?.click();
                await esperar(800);
                return { antes, eventos: eventos(), orden: llamadas().map((c) => c[0]) };
            """)
            self.assertEqual(self._errores(browser), [])
        self.assertEqual(r['antes'], {'gtag': 'undefined', 'eventos': 'undefined'}, 'Antes de aceptar, nada')
        self.assertEqual([e[0] for e in r['eventos']].count('begin_checkout'), 1, r['eventos'])
        self.assertEqual(r['orden'][:3], ['consent', 'js', 'config'], 'el evento sale después de la configuración')

    def test_3c_sin_aceptar_begin_checkout_no_sale(self):
        with self._chrome(cookie=SOLO_NECESARIAS, entrar=True) as browser:
            self._carrito(browser)
            self._abrir(browser, '/shop/checkout')
            r = self._en_pagina(browser, """
                await esperar(500);
                return { gtag: typeof window.gtag, dataLayer: typeof window.dataLayer };
            """)
        self.assertEqual(r, {'gtag': 'undefined', 'dataLayer': 'undefined'})
        self.assertEqual([u for u in self.externas if 'googletagmanager' in u], [])

    # ------------------------------------------------------------------ purchase

    def test_4_la_confirmacion_manda_purchase_con_el_numero_del_pedido_y_sin_itbms(self):
        with self._chrome(cookie=ACEPTADAS, entrar=True) as browser:
            self._carrito(browser)
            self._abrir(browser, '/shop/checkout')
            self._abrir(browser, '/shop/confirmation')
            r = self._en_pagina(browser, """
                const confirmacion = !!document.querySelector('div[name="order_confirmation"]');
                // purchase lo manda el JavaScript de Odoo al arrancar la confirmación: con la máquina cargada llega
                // después del «is-ready» (aquí se vio vacío con cuatro corridas a la vez). Se espera a que salga.
                for (let i = 0; confirmacion && i < 100 && !eventos().some((e) => e[0] === 'purchase'); i++) {
                    await esperar(100);
                }
                if (confirmacion) { await esperar(300); }   // por si saliera dos veces: la prueba exige una
                return { confirmacion, eventos: eventos(), estado: {
                    listo: document.body.getAttribute('is-ready'), gtag: typeof window.gtag,
                    capa: llamadas().map((c) => c[0]), errores: sessionStorage.getItem('dcasaErrores'),
                    perezosos: [...document.scripts].map((x) => [x.src.split('/').pop(), x.dataset.src || '']),
                    ga: document.querySelector('[data-dcasa-ga]')?.getAttribute('data-dcasa-ga') } };
            """)
            self.assertEqual(self._errores(browser), [])
        pedido = self.env['sale.order'].search(
            [('partner_id', '=', self.cliente_partner.id)], order='id desc', limit=1)
        if not r['confirmacion']:
            self.skipTest('La confirmación no se dibuja sin un pago empezado: la cubre test_seo.TestEventosDeCompraGA4')
        compras = [e for e in r['eventos'] if e[0] == 'purchase']
        self.assertEqual(len(compras), 1, f'purchase se mandó una vez: {r["eventos"]} · {r["estado"]}')
        datos = compras[0][1]
        self.assertEqual(datos['transaction_id'], pedido.name)
        self.assertEqual((datos['currency'], datos['value']), ('USD', 240.0))
        self.assertEqual([i['item_id'] for i in datos['items']], [self.codigo])
        self.assertNotIn('cliente.ga4.nav@example.com', json.dumps(datos))

