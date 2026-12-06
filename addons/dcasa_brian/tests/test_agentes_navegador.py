"""La pantalla «Agentes de IA» en un Chromium de verdad, en la computadora y en el celular.

Se mira lo que la persona ve: las tarjetas de los agentes con sus botones, el estado de la pausa, las instrucciones con
su botón de copiar, crear un agente de punta a punta (la llave sale UNA vez, con su aviso y su botón de copiar, y al
cerrar no queda en la pantalla), y que nada se salga del ancho (360, 390 y 1366 px). Con
``DCASA_CAPTURAS_AGENTES=<carpeta>`` deja las capturas (datos de prueba, ninguna llave de verdad).
"""
import base64
import contextlib
import json
import os
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from odoo.addons.dcasa_brian.models.herramientas_comun import hoy_en_panama
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import ChromeBrowser

GERENTE = 'nav_agentes_gerente'
VAR_CAPTURAS = 'DCASA_CAPTURAS_AGENTES'
ACCION = '/odoo/action-dcasa_brian.accion_agentes_ia'

AYUDAS = """
const espera = (ms) => new Promise((ok) => setTimeout(ok, ms));
const esperar = async (fn, que, ms = 40000) => {
    const inicio = Date.now();
    while (Date.now() - inicio < ms) {
        const r = fn();
        if (r) { return r; }
        await espera(100);
    }
    throw new Error("Agentes de IA: no apareció " + que);
};
const falla = (texto) => { throw new Error("Agentes de IA: " + texto); };
const botonDe = (raiz, texto) => [...raiz.querySelectorAll("button")].find((b) => b.textContent.trim().includes(texto));
const pulsar = async (raiz, texto) => {
    const b = await esperar(() => botonDe(raiz, texto), "el botón «" + texto + "»");
    b.click();
};
const medirAncho = () => {
    const sobran = [...document.querySelectorAll(".o_dcasa_agentes *")].filter((e) => {
        const r = e.getBoundingClientRect();
        return r.width > 0 && r.right > innerWidth + 1;
    });
    return { pagina: document.documentElement.scrollWidth, pantalla: innerWidth, sobran: sobran.length,
             primero: sobran[0] && (sobran[0].className || sobran[0].tagName) };
};
const abierta = () => esperar(() => document.querySelectorAll(".o_dcasa_agentes_kanban .o_kanban_record").length >= 2,
                              "las tarjetas de los agentes");
"""

REVISAR = """
(async () => {
""" + AYUDAS + """
await abierta();
const tarjetas = [...document.querySelectorAll(".o_dcasa_agentes_kanban .o_kanban_record")];
const activas = tarjetas.filter((t) => botonDe(t, "Renovar llave"));
if (activas.length < 2) { falla("cada agente activo trae sus botones: " + activas.length); }
for (const t of activas) {
    for (const texto of ["Renovar llave", "Quitar llave", "Desactivar"]) {
        if (!botonDe(t, texto)) { falla("falta el botón «" + texto + "» en " + t.textContent.slice(0, 60)); }
    }
    const caja = t.getBoundingClientRect();
    if (caja.right > innerWidth + 1) { falla("la tarjeta se sale: " + caja.right + " de " + innerWidth); }
}
const texto = document.querySelector(".o_dcasa_agentes").textContent;
for (const frase of ["Los agentes están trabajando", "Cómo conectar un agente", "Una llave global NO sirve",
                     "esperan permiso", "acciones hoy", "Desactivados", "Últimos movimientos", "Con llave"]) {
    if (!texto.includes(frase)) { falla("falta «" + frase + "» en la pantalla"); }
}
for (const b of ["Crear agente", "Pausar agentes"]) {
    if (![...document.querySelectorAll("button")].some((x) => x.textContent.trim().includes(b))) {
        falla("falta el botón «" + b + "»");
    }
}
const copiar = document.querySelector(".o_dcasa_copiar");
if (!copiar.textContent.includes("/brian/mcp")) { falla("la dirección del MCP no se ve: " + copiar.textContent); }
if (!copiar.querySelector("button")) { falla("la dirección del MCP trae su botón de copiar"); }
const a = medirAncho();
if (a.pagina > a.pantalla + 1 || a.sobran) { falla("algo se sale del ancho: " + JSON.stringify(a)); }
return true;
})()
"""

FICHA = """
(async () => {
""" + AYUDAS + """
await abierta();
const tarjeta = [...document.querySelectorAll(".o_dcasa_agentes_kanban .o_kanban_record")]
    .find((t) => t.textContent.includes("Grok Bot"));
tarjeta.querySelector(".o_dcasa_agente_nombre").click();
const modal = await esperar(() => document.querySelector(".modal .o_form_view"), "la ficha del agente");
await esperar(() => modal.textContent.includes("Movimientos de este agente"), "los movimientos de la ficha");
for (const frase of ["Grok Bot", "agente-grok-bot@agentes.invalid", "Acciones de hoy", "Esperan permiso",
                     "Agente creado"]) {
    if (!modal.textContent.includes(frase)) { falla("la ficha no dice «" + frase + "»"); }
}
const dialogo = document.querySelector(".modal");
if (dialogo.getBoundingClientRect().right > innerWidth + 1) { falla("la ficha se sale del ancho"); }
return true;
})()
"""

CREAR = """
(async () => {
""" + AYUDAS + """
await abierta();
await pulsar(document, "Crear agente");
const dialogo = await esperar(() => document.querySelector(".modal .o_form_view"), "el asistente");
const nombre = await esperar(() => dialogo.querySelector("div[name='nombre'] input"), "el nombre");
nombre.value = "Hark de Prueba";
nombre.dispatchEvent(new Event("input", { bubbles: true }));
nombre.dispatchEvent(new Event("change", { bubbles: true }));
await espera(300);
for (const frase of ["Agente de la Zona de Ataque", "Agente de gerencia o administración"]) {
    if (!document.querySelector(".modal").textContent.includes(frase)) { falla("el tipo «" + frase + "» no se ve"); }
}
await pulsar(document.querySelector(".modal-footer"), "Crear agente y su llave");
const llave = await esperar(() => document.querySelector(".modal .o_dcasa_llave"), "la ventana de la llave");
const valor = llave.textContent.trim();
if (!/^[0-9a-f]{40}$/.test(valor)) { falla("la llave no se ve completa: «" + valor + "»"); }
const modal = document.querySelector(".modal");
if (!modal.textContent.includes("no se vuelve a mostrar")) { falla("falta el aviso de que no se vuelve a mostrar"); }
if (!botonDe(modal, "Copiar la llave")) { falla("falta el botón de copiar la llave"); }
if (!modal.textContent.includes("/brian/mcp")) { falla("la ventana de la llave trae la dirección del MCP"); }
if (llave.getBoundingClientRect().right > innerWidth + 1) { falla("la llave se sale del ancho"); }
return valor;
})()
"""

CERRAR = """
(async () => {
""" + AYUDAS + """
await pulsar(document.querySelector(".modal-footer"), "Ya la guardé");
await esperar(() => !document.querySelector(".modal"), "que se cierre la ventana");
await espera(500);
if (document.body.innerHTML.includes(__LLAVE__)) { falla("la llave sigue en la pantalla después de cerrar"); }
return true;
})()
"""

DESPUES_DE_RECARGAR = """
(async () => {
""" + AYUDAS + """
await abierta();
const html = document.body.innerHTML;
if (html.includes(__LLAVE__) || /\\b[0-9a-f]{40}\\b/.test(html)) { falla("hay una llave en la pantalla recargada"); }
if (!html.includes("Hark de Prueba")) { falla("el agente nuevo no aparece en la lista"); }
return true;
})()
"""

PAUSAR = """
(async () => {
""" + AYUDAS + """
await abierta();
await pulsar(document, "Pausar agentes");
await esperar(() => document.querySelector(".o_dcasa_estado.alert-danger"), "el aviso de pausa");
if (!document.querySelector(".o_dcasa_estado").textContent.includes("pausados")) { falla("el aviso no dice pausados"); }
if (botonDe(document, "Pausar agentes")) { falla("pausados: el botón de pausar se quita"); }
await pulsar(document, "Reanudar agentes");
const confirmar = await esperar(() => document.querySelector(".modal-footer .btn-primary"), "la confirmación");
confirmar.click();
await esperar(() => document.querySelector(".o_dcasa_estado_ok"), "el aviso de que ya trabajan");
return true;
})()
"""


@tagged('post_install', '-at_install')
class TestAgentesEnElNavegador(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        new_test_user(cls.env, login=GERENTE, name='Ana de Gerencia',
                      groups='base.group_user,sales_team.group_sale_manager', password=GERENTE)
        cls.gerente = cls.env['res.users'].search([('login', '=', GERENTE)])
        if not cls.env.ref('dcasa_zona_ataque.group_za_agente', raise_if_not_found=False):
            grupo = cls.env['res.groups'].create({'name': 'Agente de Zona de Ataque (prueba)',
                                                  'implied_ids': [(4, cls.env.ref('base.group_user').id)]})
            cls.env['ir.model.data'].create({'module': 'dcasa_zona_ataque', 'name': 'group_za_agente',
                                             'model': 'res.groups', 'res_id': grupo.id})
        vence = hoy_en_panama() + timedelta(days=30)
        Crear = cls.env['brian.agente.ia.crear'].with_user(cls.gerente)
        Crear.create({'nombre': 'Grok Bot', 'tipo': 'zona', 'vence': vence}).action_crear()
        Crear.create({'nombre': 'Claude de Gerencia', 'tipo': 'gerencia',
                      'vence': hoy_en_panama() + timedelta(days=200)}).action_crear()
        Crear.create({'nombre': 'Hark Anterior', 'tipo': 'zona', 'vence': vence}).action_crear()
        cls.env['brian.agente.ia'].with_user(cls.gerente).search([('name', '=', 'Hark Anterior')]).action_desactivar()
        # Un poco de vida: acciones del agente de la Zona, una esperando permiso.
        spec = cls.env['brian.herramientas']._todas()['estado_de_agentes']
        grok = cls.env['res.users'].search([('login', '=', 'agente-grok-bot@agentes.invalid')])
        for estado in ('hecha', 'hecha', 'por_confirmar'):
            cls.env['brian.accion'].with_user(grok).registrar(spec, {}, canal='mcp').marcar(estado)

    @contextlib.contextmanager
    def _chrome(self, ancho, alto, movil=False, escala=1):
        """Chrome como en ``browser_js`` pero devolviendo el navegador, para el celular y las capturas."""
        self.browser_size = f'{ancho}x{alto}'
        self.touch_enabled = movil
        browser = ChromeBrowser(self, headless=True)
        with self.allow_requests(browser=browser), contextlib.ExitStack() as atexit:
            atexit.callback(self._wait_remaining_requests)
            atexit.enter_context(browser.cleanup)
            if 'bus.bus' in self.env.registry:
                from odoo.addons.bus.websocket import CloseCode, WebsocketConnectionHandler, _kick_all  # noqa: PLC0415
                atexit.callback(_kick_all, CloseCode.KILL_NOW)
                atexit.enter_context(patch.object(WebsocketConnectionHandler, 'websocket_allowed', return_value=True))
            self.authenticate(GERENTE, GERENTE, browser=browser)
            self.cr.flush()
            self.cr.clear()
            if movil:
                browser._websocket_request('Emulation.setTouchEmulationEnabled',
                                           params={'enabled': True, 'maxTouchPoints': 5})
            browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                'mobile': movil, 'width': ancho, 'height': alto, 'deviceScaleFactor': escala})
            yield browser

    def _js(self, browser, codigo, timeout=90, **valores):
        """Corre el programa del navegador (una promesa) y devuelve lo que contesta; si falla, la prueba falla."""
        for nombre, valor in valores.items():
            codigo = codigo.replace(f'__{nombre}__', json.dumps(valor))
        res = browser._websocket_request('Runtime.evaluate', params={
            'expression': codigo, 'awaitPromise': True, 'returnByValue': True}, timeout=timeout)
        if res.get('exceptionDetails'):
            self.fail(res['exceptionDetails'].get('exception', {}).get('description')
                      or json.dumps(res['exceptionDetails'], default=str)[:600])
        return res['result'].get('value')

    def _capturar(self, browser, nombre, ancho=None, alto=None, movil=False):
        """Con DCASA_CAPTURAS_AGENTES=<carpeta> guarda la captura (con la pantalla tan alta como haga falta)."""
        carpeta = os.environ.get(VAR_CAPTURAS)
        if not carpeta:
            return
        Path(carpeta).mkdir(parents=True, exist_ok=True)
        if alto:
            browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                'mobile': movil, 'width': ancho, 'height': alto, 'deviceScaleFactor': 1})
            self._js(browser, '(async () => { await new Promise((ok) => setTimeout(ok, 600)); return true; })()')
        datos = browser._websocket_request('Page.captureScreenshot', params={'format': 'png'}, timeout=30)['data']
        (Path(carpeta) / nombre).write_bytes(base64.b64decode(datos))

    def _abrir(self, browser):
        browser.navigate_to(self.base_url() + ACCION, wait_stop=True)
        self.assertTrue(browser._wait_ready('odoo.isReady'), 'Agentes de IA no terminó de cargar')

    def test_en_la_computadora(self):
        with self._chrome(1366, 800) as browser:
            self._abrir(browser)
            self._js(browser, REVISAR)
            self._capturar(browser, 'agentes_computadora.png', ancho=1366, alto=1900)
        with self._chrome(1366, 800) as browser:
            self._abrir(browser)
            self._js(browser, FICHA)
            self._capturar(browser, 'ficha_computadora.png')
        with self._chrome(1366, 800) as browser:
            self._abrir(browser)
            self._js(browser, PAUSAR)

    def test_en_el_celular(self):
        for ancho, alto in ((360, 740), (390, 844)):
            with self.subTest(ancho=ancho), self._chrome(ancho, alto, movil=True, escala=2) as browser:
                self._abrir(browser)
                self._js(browser, REVISAR)
                self._capturar(browser, f'agentes_celular_{ancho}.png', ancho=ancho, alto=3600, movil=True)
            if ancho == 390:
                with self._chrome(ancho, alto, movil=True, escala=2) as browser:
                    self._abrir(browser)
                    self._js(browser, FICHA)
                    self._capturar(browser, 'ficha_celular.png')

    def test_crear_un_agente_de_punta_a_punta_y_la_llave_se_ve_una_vez(self):
        for ancho, alto, movil in ((1366, 800, False), (390, 844, True)):
            with self.subTest(ancho=ancho):
                with self._chrome(ancho, alto, movil=movil) as browser:
                    self._abrir(browser)
                    llave = self._js(browser, CREAR)
                    self.assertRegex(llave, r'^[0-9a-f]{40}$')
                    self._capturar(browser, f'llave_{ancho}.png')
                    self.assertTrue(self._js(browser, CERRAR, LLAVE=llave))
                    self._abrir(browser)      # recargar: la llave no vuelve
                    self.assertTrue(self._js(browser, DESPUES_DE_RECARGAR, LLAVE=llave))
                # Con el navegador cerrado (el servidor y la prueba comparten la conexión): la llave sirve (alcance
                # «brian») y no quedó escrita en el libro.
                ficha = self.env['brian.agente.ia'].sudo().search([('name', '=', 'Hark de Prueba')],
                                                                   order='id desc', limit=1)
                self.assertEqual(self.env['res.users.apikeys']._check_credentials(scope='brian', key=llave),
                                 ficha.user_id.id)
                self.env.cr.execute('SELECT count(*) FROM brian_agente_ia_evento WHERE detalle LIKE %s',
                                    [f'%{llave}%'])
                self.assertEqual(self.env.cr.fetchone()[0], 0)
                ficha.with_user(self.gerente).action_desactivar()    # así se puede repetir el nombre
