"""La cama sola o con colchón en la ficha, en un navegador de verdad (Chrome headless), en teléfono (390 y 360 px de
ancho, con toque) y en computadora (1366 px):

* un solo botón de comprar: con «Solo la cama» agrega la cama (el JavaScript de Odoo) y con «Cama + colchón» envía el
  formulario del combo con la cama y el colchón escogidos (nada más), y su texto dice qué agrega;
* la caja de cantidad no promete nada con el combo (se esconde);
* el selector se ve sin bajar en el teléfono y la barra fija mide lo que debe;
* objetivos táctiles de 44 px o más, borde sin marcar con contraste de 3 a 1 o más, foco de teclado visible y flechas;
* sin JavaScript, el botón del formulario del combo es la compra.
"""
import contextlib
from unittest.mock import patch

from odoo.addons.website_dcasa.tests.chrome_movil import ALTO, ChromeMovilCase
from odoo.tests import tagged
from odoo.tests.common import ChromeBrowser

from .test_combo_web_selector import ComboWebColoresCommon

RECORRIDO = r"""
(async () => {
    const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
    for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
    await esperar(800);
    const q = (s) => document.querySelector(s);
    const todos = (s) => [...document.querySelectorAll(s)];
    const visible = (e) => !!(e && e.offsetParent !== null);
    const caja = (e) => {
        const r = e.getBoundingClientRect();
        return { y: r.top, alto: r.height, ancho: r.width, abajo: r.bottom };
    };
    const luz = (c) => {
        const lineal = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
        const [r, g, b] = c.match(/\d+/g).slice(0, 3).map(Number).map(lineal);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const contraste = (a, b) => (Math.max(luz(a), luz(b)) + 0.05) / (Math.min(luz(a), luz(b)) + 0.05);
    const estado = () => ({
        boton: q('#add_to_cart').innerText.trim().replace(/\s+/g, ' '),
        cantidad: visible(q('.css_quantity')),
        marcado: q('.o_dcasa_combo_modo_radio:checked').value,
        opcionCombo: q('.o_dcasa_combo_modo:has(input[value=combo]) .o_dcasa_combo_modo_precio').textContent,
        lleva: todos('.o_dcasa_lleva_sola, .o_dcasa_lleva_combo').filter(visible)
            .map((e) => e.textContent.replace(/\s+/g, ' ').trim()),
        teAhorras: todos('.o_dcasa_combo_ahorro').filter(visible).length,
        aviso: (document.getElementById('o_dcasa_estado_carrito') || {}).textContent,
    });
    const res = { inicial: estado() };

    // Medidas de la primera pantalla (sin bajar) y de los controles.
    const barra = q('#o_wsale_cta_wrapper');
    res.ventana = [innerWidth, innerHeight];
    const modos = q('.o_dcasa_combo_modos');
    res.selector = { ...caja(modos), posicion: getComputedStyle(modos).position };
    res.barra = { ...caja(barra), posicion: getComputedStyle(barra).position };
    res.boton = caja(q('#add_to_cart'));
    res.opciones = todos('.o_dcasa_combo_modo').map(caja);
    res.sinScrollDeLado = document.documentElement.scrollWidth <= innerWidth;
    const sinMarcar = todos('.o_dcasa_combo_modo').find((e) => !e.querySelector('input').checked);
    res.contrasteBorde = contraste(getComputedStyle(sinMarcar).borderTopColor, 'rgb(255, 255, 255)');
    res.grupo = { rol: q('.o_dcasa_combo_modos').getAttribute('role'), nombre: q('.o_dcasa_combo_legenda').textContent,
                  mismoNombre: new Set(todos('.o_dcasa_combo_modo_radio').map((r) => r.name)).size === 1 };
    res.region = { rol: (q('#o_dcasa_estado_carrito') || {}).getAttribute?.('role'),
                   vivo: (q('#o_dcasa_estado_carrito') || {}).getAttribute?.('aria-live') };

    // Los envíos del formulario del combo se cuentan y se frenan (aquí no se sale de la página).
    const envios = [];
    document.addEventListener('submit', (ev) => {
        if (ev.target.matches('form[action="/dcasa/carrito/combo"]')) {
            envios.push([...new FormData(ev.target).entries()].map(([k, v]) => `${k}=${v}`).sort());
            ev.preventDefault();
        }
    }, true);

    // 1. «Solo la cama»: el botón agrega la cama con el JavaScript de Odoo y NO manda el formulario del combo.
    q('#add_to_cart').click();
    await esperar(1500);
    for (let i = 0; i < 100 && q('#add_to_cart').dataset.dcasaOcupado; i++) { await esperar(100); }
    const peticiones = performance.getEntriesByType('resource').filter((r) => r.name.includes('/shop/cart/add'));
    res.sola = { ...estado(), peticionesCarrito: peticiones.length, enviosDelCombo: envios.length };

    // 2. «Cama + colchón»: el texto dice qué agrega, la cantidad se esconde y «Llevas:» muestra las dos piezas.
    q('label.o_dcasa_combo_modo:has(input[value=combo])').click();
    await esperar(200);
    res.combo = estado();
    res.combo.miniaturas = todos('.o_dcasa_lleva_combo:not(.d-none) img').filter(visible).length;
    res.combo.frase = (q('.o_dcasa_lleva_cantidad') || {}).textContent;

    // 3. Cambiar de colchón: «Otro colchón» no ahorra nada y el botón dice su total.
    const resumen = q('summary.o_dcasa_cambiar_resumen');
    res.resumen = resumen ? caja(resumen) : null;
    if (resumen) { resumen.click(); await esperar(200); }
    const lista = q('select[name=otro_id]');
    res.lista = lista ? caja(lista) : null;
    res.tarjetaColchon = todos('.o_dcasa_colchon').filter(visible).map(caja);
    const otro = q('.o_dcasa_colchon:has(input[value=otro])');
    if (otro) {
        otro.click();
        await esperar(200);
        res.otro = estado();
        res.otro.opcionesDeLaLista = todos('select[name=otro_id] option').map((o) => o.textContent);
        q('.o_dcasa_colchon_radio:not([value=otro])').click();
        await esperar(200);
        res.devuelto = estado();
    }

    // 4. «Cama + colchón» marcado: el mismo botón envía el combo, con la cama y el colchón escogidos.
    q('#add_to_cart').click();
    await esperar(400);
    res.envios = envios;
    res.alEnviar = { ocupado: !!q('#add_to_cart').dataset.dcasaOcupado,
                     aviso: (q('#o_dcasa_estado_carrito') || {}).textContent };
    return res;
})()
"""

# Las flechas se prueban cuando el JavaScript de la ficha ya arrancó: ``DcasaComboWeb.start()`` termina creando la
# región de avisos (``o_dcasa_estado_carrito``). ``_wait_ready`` solo espera a que cargue el documento: con las flechas
# apretadas antes de eso el radio cambia solo (lo hace el navegador) pero el botón no, porque la escucha aún no existía.
LISTO = r"""
(async () => {
    for (let i = 0; i < 200 && !document.getElementById('o_dcasa_estado_carrito'); i++) {
        await new Promise((ok) => setTimeout(ok, 50));
    }
    return !!document.getElementById('o_dcasa_estado_carrito');
})()
"""

TECLADO = r"""
(() => {
    const q = (s) => document.querySelector(s);
    const r = q('.o_dcasa_combo_modo_radio[value=sola]');
    r.focus();
    return { enfocado: document.activeElement === r };
})()
"""

DESPUES_DE_LA_FLECHA = r"""
(() => {
    const q = (s) => document.querySelector(s);
    const marcado = q('.o_dcasa_combo_modo_radio:checked');
    const etiqueta = marcado.closest('label');
    const estilo = getComputedStyle(etiqueta);
    return { marcado: marcado.value, enfocado: document.activeElement === marcado,
             boton: q('#add_to_cart').innerText.trim().replace(/\s+/g, ' '),
             anillo: estilo.outlineStyle, anilloAncho: estilo.outlineWidth,
             aviso: (document.getElementById('o_dcasa_estado_carrito') || {}).textContent };
})()
"""

CAMBIAR_DE_COLOR = r"""
(async () => {
    const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
    for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
    await esperar(800);
    const q = (s) => document.querySelector(s);
    const todos = (s) => [...document.querySelectorAll(s)];
    const visible = (e) => !!(e && e.offsetParent !== null);
    const estado = () => ({
        boton: q('#add_to_cart').innerText.trim().replace(/\s+/g, ' '),
        bloques: todos('.o_dcasa_combo_web').filter((e) => !e.classList.contains('d-none'))
            .map((e) => e.dataset.dcasaComboVariante),
        marcado: (q('.o_dcasa_combo_web:not(.d-none) .o_dcasa_combo_modo_radio:checked') || {}).value,
        cantidad: visible(q('.css_quantity')),
    });
    const res = { inicial: estado(), colchonesMarcados: todos('.o_dcasa_colchon_radio:checked').length };
    q('.o_dcasa_combo_web:not(.d-none) label.o_dcasa_combo_modo:has(input[value=combo])').click();
    await esperar(200);
    res.combo = estado();
    // Otro color: Odoo avisa y se ve el bloque de esa variante, otra vez con «Solo la cama» y su precio.
    todos('.js_variant_change').find((i) => !i.checked).click();
    for (let i = 0; i < 60 && estado().bloques[0] === res.inicial.bloques[0]; i++) { await esperar(100); }
    await esperar(300);
    res.otroColor = estado();
    // Más de una cama: el botón dice cuántas, sin inventar un monto.
    const cantidad = q('input[name=add_qty]');
    cantidad.value = '3';
    cantidad.dispatchEvent(new Event('change', { bubbles: true }));
    await esperar(1200);
    res.tres = estado();
    return res;
})()
"""

SIN_JS = r"""
(() => {
    const q = (s) => document.querySelector(s);
    const visible = (e) => !!(e && e.offsetParent !== null);
    const boton = q('.o_dcasa_combo_sin_js');
    return { boton: visible(boton), forma: boton && boton.getAttribute('form'),
             existeLaForma: !!document.getElementById(boton.getAttribute('form')),
             selector: visible(q('.o_dcasa_combo_modos')),
             textoDelBoton: q('#add_to_cart').innerText.trim().replace(/\s+/g, ' ') };
})()
"""


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebEnElNavegador(ComboWebColoresCommon, ChromeMovilCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sitio.add_to_cart_action = 'stay'   # agregar la cama deja a la persona en la ficha (como el sitio de hoy)
        # Se lee antes de abrir Chrome: con él abierto la prueba no toca la base (dcasa_base/tests/navegador.py).
        cls.ficha_cama, cls.ficha_colores = cls.plantilla_cama.website_url, cls.cama_colores.website_url

    @contextlib.contextmanager
    def _chrome_escritorio(self, ancho=1366, alto=900, sin_javascript=False):
        """Chrome headless como una computadora (sin toque)."""
        self.browser_size = f'{ancho}x{alto}'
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
            browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                'width': ancho, 'height': alto, 'deviceScaleFactor': 1, 'mobile': False})
            if sin_javascript:
                browser._websocket_request('Emulation.setScriptExecutionDisabled', params={'value': True})
            yield browser

    def _recorrido(self, browser):
        browser.navigate_to(self.base_url() + self.ficha_cama, wait_stop=True)
        self.assertTrue(browser._wait_ready(), 'la ficha no terminó de cargar')
        return self._evaluar(browser, RECORRIDO, timeout=120)

    def _comprobar_recorrido(self, r, telefono):
        colchon = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)['colchones'][0]
        # Al abrir: «Solo la cama» marcada y el botón dice qué agrega (la cama y su precio).
        self.assertEqual(r['inicial']['marcado'], 'sola')
        self.assertTrue(r['inicial']['boton'].lower().startswith('agregar la cama · '), r['inicial']['boton'])
        self.assertTrue(r['inicial']['cantidad'], 'con la cama sola la caja de cantidad sigue')
        self.assertEqual(len(r['inicial']['lleva']), 1)
        self.assertIn('Sin colchón', r['inicial']['lleva'][0])
        # «Solo la cama»: agrega la cama con el JavaScript de Odoo y no manda el combo.
        self.assertEqual(r['sola']['peticionesCarrito'], 1, 'agregó la cama (el carrito de Odoo)')
        self.assertEqual(r['sola']['enviosDelCombo'], 0, 'y no mandó el formulario del combo')
        # «Cama + colchón»: el botón dice qué agrega y cuánto, sin caja de cantidad, con las dos miniaturas y el ahorro.
        self.assertEqual(r['combo']['marcado'], 'combo')
        self.assertEqual(r['combo']['boton'].lower(), colchon['boton_texto'].replace('\xa0', ' ').lower())
        self.assertFalse(r['combo']['cantidad'], 'el combo es 1 y 1: la caja de cantidad no promete nada')
        self.assertIn('1 cama y 1 colchón', r['combo']['frase'])
        self.assertEqual(r['combo']['miniaturas'], 2, 'la cama y el colchón')
        self.assertEqual(r['combo']['teAhorras'], 1, 'ahorra: se dice')
        self.assertEqual(r['combo']['aviso'], colchon['boton_texto'], 'quien escucha oye lo que agrega')
        self.assertEqual(r['combo']['opcionCombo'].replace('\xa0', ' '), colchon['total_texto'].replace('\xa0', ' '))
        # «Otro colchón»: cada pieza a su precio, sin «Te ahorras», y el botón dice su total.
        self.assertEqual(r['otro']['teAhorras'], 0, 'con otro colchón no hay ahorro que decir')
        self.assertIn('agregar cama + colchón · ', r['otro']['boton'].lower())
        self.assertNotEqual(r['otro']['boton'].lower(), r['combo']['boton'].lower())
        self.assertTrue(r['otro']['opcionesDeLaLista'][0].startswith('$'), 'el precio primero: no se corta')
        self.assertEqual(r['devuelto']['boton'].lower(), r['combo']['boton'].lower(), 'volver al colchón del combo')
        # Envía EXACTAMENTE lo seleccionado: la cama y el colchón del combo (1 y 1: ninguna cantidad viaja).
        self.assertEqual(len(r['envios']), 1)
        envio = r['envios'][0]
        self.assertIn(f'cama_id={self.cama_king.id}', envio)
        self.assertIn(f'colchon_id={self.colchon_sin.id}', envio)
        self.assertFalse([c for c in envio if c.startswith(('add_qty', 'quantity'))], envio)
        self.assertTrue(r['alEnviar']['ocupado'], 'el botón de comprar gira mientras se envía')
        self.assertEqual(r['alEnviar']['aviso'], 'Agregando el combo al carrito…')
        self._comprobar_medidas(r, telefono)

    def _comprobar_medidas(self, r, telefono):
        # Accesibilidad.
        self.assertEqual(r['grupo']['rol'], 'radiogroup')
        self.assertEqual(r['grupo']['nombre'], '¿Cómo la quieres?')
        self.assertTrue(r['grupo']['mismoNombre'], 'un grupo de radios: las flechas pasan de una opción a otra')
        self.assertEqual((r['region']['rol'], r['region']['vivo']), ('status', 'polite'))
        self.assertGreaterEqual(r['contrasteBorde'], 3.0, 'el borde sin marcar se ve (antes 1,3 a 1)')
        for opcion in r['opciones']:
            self.assertGreaterEqual(opcion['alto'], 44)
        self.assertGreaterEqual(r['boton']['alto'], 44)
        self.assertGreaterEqual(r['resumen']['alto'], 44, '«Cambiar colchón»')
        self.assertGreaterEqual(r['lista']['alto'], 44, 'la lista desplegable medía 38 px')
        for tarjeta in r['tarjetaColchon']:
            self.assertGreaterEqual(tarjeta['alto'], 44)
        self.assertTrue(r['sinScrollDeLado'])
        # El selector se ve sin bajar y el botón también.
        self.assertGreaterEqual(r['selector']['y'], 0)
        self.assertLessEqual(r['selector']['abajo'], r['ventana'][1], 'el selector se ve sin bajar')
        if telefono:
            self.assertEqual(r['selector']['posicion'], 'fixed', 'en el teléfono el selector va pegado abajo')
            self.assertEqual(r['barra']['posicion'], 'fixed')
            self.assertGreaterEqual(r['selector']['y'], r['barra']['y'] - 2, 'el selector está dentro de la barra')
            self.assertLessEqual(r['selector']['abajo'], r['boton']['y'] + 2, 'y arriba del botón de comprar')
            self.assertLessEqual(r['barra']['alto'], 0.30 * r['ventana'][1], 'la barra de abajo no se come la pantalla')
            self.assertLessEqual(r['boton']['abajo'], r['ventana'][1])
        else:
            # En la computadora el selector va en el flujo de la página, sin pegarse a la pantalla. Su posición
            # calculada es «relative» y no «static»: el bloque es una <section> y el CSS del sitio de Odoo (website)
            # le pone ``position: relative`` a todo hijo directo de una <section>. Sin desplazamientos es igual que
            # «static» (no cambia lo que se ve); lo que esta prueba cuida es que NO quede fixed, sticky ni absolute.
            self.assertIn(r['selector']['posicion'], ('static', 'relative'))
            self.assertLessEqual(r['selector']['abajo'], 0.75 * r['ventana'][1])

    def test_en_el_telefono_390(self):
        # Se comprueba con Chrome ya cerrado: ``_comprobar_recorrido`` lee la base (el combo de la cama), y con la
        # página abierta sus peticiones usan la misma conexión que la prueba (``dcasa_base/tests/navegador.py``).
        with self._chrome_movil(390) as browser:
            r = self._recorrido(browser)
        self._comprobar_recorrido(r, telefono=True)

    def test_en_el_telefono_angosto_360(self):
        with self._chrome_movil(360) as browser:
            r = self._recorrido(browser)
        self._comprobar_recorrido(r, telefono=True)
        self.assertLessEqual(r['barra']['alto'], 0.30 * ALTO, 'una sola fila: cantidad y botón')

    def test_en_la_computadora_1366(self):
        with self._chrome_escritorio(1366, 900) as browser:
            r = self._recorrido(browser)
        self._comprobar_recorrido(r, telefono=False)

    def test_con_dos_colores_cada_variante_trae_su_combo_y_el_boton_cambia_con_la_cantidad(self):
        with self._chrome_movil(390) as browser:
            browser.navigate_to(self.base_url() + self.ficha_colores, wait_stop=True)
            self.assertTrue(browser._wait_ready(), 'la ficha no terminó de cargar')
            r = self._evaluar(browser, CAMBIAR_DE_COLOR, timeout=120)
        combos = {c['cama'].id: c for c in self.cama_colores._dcasa_combo_web_variantes(self.sitio, self.tarifa)}
        primero, segundo = r['inicial']['bloques'][0], None
        self.assertEqual(r['colchonesMarcados'], 2, 'cada bloque trae su colchón marcado (uno por variante)')
        self.assertIn(primero, [str(i) for i in combos])
        self.assertEqual(r['combo']['marcado'], 'combo')
        self.assertFalse(r['combo']['cantidad'])
        segundo = r['otroColor']['bloques']
        self.assertEqual(len(segundo), 1)
        self.assertNotEqual(segundo[0], primero, 'otro color: el bloque de esa variante')
        self.assertEqual(r['otroColor']['marcado'], 'sola', 'otra variante: otra vez «Solo la cama»')
        self.assertTrue(r['otroColor']['cantidad'])
        nuevo = combos[int(segundo[0])]
        self.assertEqual(r['otroColor']['boton'].lower(), nuevo['boton_cama'].replace('\xa0', ' ').lower())
        self.assertEqual(r['tres']['boton'].lower(), 'agregar 3 camas', 'con más de una, el botón dice cuántas')

    def test_las_flechas_del_teclado_cambian_de_opcion_y_se_ve_el_foco(self):
        with self._chrome_escritorio(1366, 900) as browser:
            browser.navigate_to(self.base_url() + self.ficha_cama, wait_stop=True)
            self.assertTrue(browser._wait_ready(), 'la ficha no terminó de cargar')
            self.assertTrue(self._evaluar(browser, LISTO), 'el JavaScript de la ficha arrancó')
            self.assertTrue(self._evaluar(browser, TECLADO)['enfocado'])
            for tipo in ('rawKeyDown', 'keyUp'):
                browser._websocket_request('Input.dispatchKeyEvent', params={
                    'type': tipo, 'key': 'ArrowRight', 'code': 'ArrowRight', 'windowsVirtualKeyCode': 39,
                    'nativeVirtualKeyCode': 39})
            r = self._evaluar(browser, DESPUES_DE_LA_FLECHA)
        colchon = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)['colchones'][0]
        self.assertEqual(r['marcado'], 'combo', 'la flecha derecha pasa a «Cama + colchón»')
        self.assertTrue(r['enfocado'])
        self.assertEqual(r['boton'].lower(), colchon['boton_texto'].replace('\xa0', ' ').lower())
        self.assertEqual((r['anillo'], r['anilloAncho']), ('solid', '3px'), 'el foco de teclado se ve')
        self.assertEqual(r['aviso'], colchon['boton_texto'])

    def test_sin_javascript_el_formulario_del_combo_es_la_compra(self):
        with self._chrome_escritorio(1366, 900, sin_javascript=True) as browser:
            browser.navigate_to(self.base_url() + self.ficha_cama, wait_stop=True)
            r = self._evaluar(browser, SIN_JS)
        self.assertTrue(r['boton'], 'sin JavaScript se ve el botón que envía el formulario del combo')
        self.assertTrue(r['existeLaForma'])
        self.assertTrue(r['selector'], 'y el selector (radios de verdad) se ve')
        self.assertTrue(r['textoDelBoton'].lower().startswith('agregar la cama · '),
                        'el botón de Odoo ya viene con su texto escrito por el servidor')
