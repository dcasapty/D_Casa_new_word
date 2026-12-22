# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""«🚚 Envío», «¿Cómo se entrega?» y la tarjeta de la ubicación en Chromium de verdad, en Conversaciones y en la Zona
(2026-12-22).

``TestCapturasDelEnvio*``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node; dejan
``envio_chat_*.png`` (Conversaciones) y ``envio_zona_*.png`` (la Zona), de día, de noche y en el celular, a escala 2."""
import json
import os
import shutil
import subprocess
import unittest

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.test_panel_interfaz import ACCION, VENDEDORA, PanelUiCase
from odoo.addons.dcasa_envios.tests.common import importar
from odoo.tests import new_test_user, tagged

from .test_enlace_pago_vendedoras import DATOS_COMPLETOS
from .test_envio_ubicacion_navegador import CERCA, EnvioUbicacionNavegadorCase
from .test_pantalla_comun import PERSONA

COMPARTIDA = '(el cliente compartió su ubicación de entrega)'

CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, ruta, salida, tema, ancho, pasos] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    const w = Number(ancho);
    const ctx = await navegador.newContext({ viewport: { width: w, height: w < 600 ? 844 : w < 1000 ? 512 : 900 }, deviceScaleFactor: 2 });
    await ctx.addCookies([{ name: 'session_id', value: sid, url: base }, { name: 'color_scheme', value: tema, url: base }]);
    const pagina = await ctx.newPage();
    await pagina.goto(base + ruta, { waitUntil: 'domcontentloaded', timeout: 120000 });
    // Cada paso: [selector, texto o null] que se toca, o ['ver', selector] que se espera.
    for (const [selector, texto] of JSON.parse(pasos)) {
        if (selector === 'ver') {
            await pagina.waitForSelector(texto, { timeout: 60000 });
            continue;
        }
        const blanco = texto ? pagina.locator(selector, { hasText: texto }).first() : pagina.locator(selector).first();
        await blanco.waitFor({ state: 'attached', timeout: 60000 });
        await blanco.evaluate((el) => el.click());
        await pagina.waitForTimeout(500);
    }
    await pagina.mouse.move(w - 6, 440);
    await pagina.waitForTimeout(1200);
    const lado = await pagina.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (lado > 1) { throw new Error('scroll de lado: ' + lado); }
    await pagina.screenshot({ path: salida });
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class CapturasMixin:

    def capturar(self, login, ruta, nombre, tema, ancho, pasos):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        script = os.path.join(salida, '_capturas_envio.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(login, login)
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            r = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, ruta,
                 os.path.join(salida, nombre), tema, str(ancho), json.dumps(pasos)],
                env={**os.environ, 'PW_MODULO': os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')},
                capture_output=True, text=True, timeout=600, check=False)
        os.remove(script)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class EnvioPanelCase(PanelUiCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        gerencia = new_test_user(cls.env, login='ep_envio_ger', name='Gerencia Envíos',
                                 groups='base.group_user,dcasa_base.group_gerencia')
        importar(cls.env, gerencia)
        cls.env['dcasa.envio.tarifa'].search([], limit=1).with_user(gerencia).action_aprobar()
        cls.env['delivery.carrier']._dcasa_uno_express_crear()
        cls.producto = cls.env['product.product'].create({'name': 'ZZ Cama Queen de muestra', 'list_price': 349.99,
                                                          'type': 'consu', 'sale_ok': True})

    def cotizacion(self, conv):
        return self.env['sale.order'].sudo().create({
            'partner_id': conv.partner_id.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 349.99})]})

    def sembrar(self, nombre='Rosa Muestra', celular='50761000088', ubicacion=True):
        conv = self.registrar('Hola, quiero la cama queen. ¿La llevan a La Chorrera?', celular, minutos=12, nombre=nombre)
        conv.partner_id.sudo().write({**DATOS_COMPLETOS, 'name': nombre, 'phone': False, 'vat': False, 'email': False})
        conv._poner_en_humano(usuario=self.vendedora)
        self.registrar('Claro que sí. Mándame tu ubicación y te digo cuánto es el envío.', celular, autor='vendedora', minutos=9)
        if ubicacion:
            self.registrar(COMPARTIDA, celular, minutos=6)
            conv.partner_id.sudo()._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
            conv.sudo()._dcasa_ubic_avisar_al_equipo(conv.partner_id.sudo())
        return conv, self.cotizacion(conv)

    def encender(self, valor=True):
        self.env['dcasa.za.ajustes'].obtener().sudo().envio_vendedoras = valor


@tagged('post_install', '-at_install')
class TestElEnvioEnConversaciones(EnvioPanelCase):

    def test_apagado_la_vendedora_no_ve_nada_nuevo(self):
        self.encender(False)
        self.sembrar()
        self.navegador("""
(async () => {
    await abrirConversacion("Rosa");
    await esperar(() => aqui(".o_dcj_herramienta", "Cotización"), "la caja con sus herramientas");
    await pausa(1500);
    for (const s of [".o_dce", ".o_dcu", ".o_dcj_herramienta_envio"]) {
        if (document.querySelector(s)) { throw new Error("apagado no debe verse " + s); }
    }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""")

    def test_un_toque_sumar_la_ubicacion_y_el_panel(self):
        self.encender()
        _conv, orden = self.sembrar()
        self.navegador("""
(async () => {
    const texto = (s) => (document.querySelector(s)?.textContent || "").replace(/\\s+/g, " ").trim();
    await abrirConversacion("Rosa");
    await esperar(() => document.querySelector(".o_dce.o_sin_decir"), "«¿Cómo se entrega?» sin decidir");
    document.querySelector(".o_dce_cambiar").click();
    await esperar(() => document.querySelector(".o_dce_opcion"), "las opciones");
    const claves = [...document.querySelectorAll(".o_dce_opcion")].map((b) => b.dataset.opcion);
    for (const c of ["domicilio", "ferguson", "uno_express"]) { if (!claves.includes(c)) { throw new Error("falta " + c + ": " + claves); } }
    if (document.body.textContent.includes("$0.00")) { throw new Error("algo dice $0.00"); }
    const tarjeta = await esperar(() => document.querySelector(".o_dcu"), "la tarjeta de la ubicación");
    if (!/La Chorrera/.test(tarjeta.textContent) || !/Envío/.test(tarjeta.textContent)) { throw new Error("tarjeta: " + tarjeta.textContent); }
    if (/8\\.90|79\\.80/.test(document.querySelector(".o_dcj_hilo").textContent)) { throw new Error("salieron coordenadas"); }
    document.querySelector(".o_dce_opcion[data-opcion=uno_express]").click();
    await esperar(() => /Falta la tarifa/.test(texto(".o_dce_cambiar")), "Uno Express: tarifa por confirmar");
    if (document.body.textContent.includes("$0.00")) { throw new Error("Uno Express dice $0.00"); }
    (await esperar(() => document.querySelector(".o_dcu_sumar:not([disabled])"), "«Sumar a la cotización»")).click();
    await esperar(() => /Ya está en/.test(texto(".o_dcu")), "ya está en la cotización");
    await esperar(() => document.querySelector(".o_dce[data-opcion=domicilio] .o_dce_cambiar:not(.o_falta)"), "a domicilio con su zona");
    // El panel: escribir el lugar y dejar el precio escrito en la caja.
    document.querySelector(".o_dcj_herramienta_envio").click();
    await esperar(() => document.querySelector(".o_dcj_envio_hoja .o_za_envio_ubic.o_recibida"), "el panel con su ubicación");
    await escribir(document.querySelector("#o_za_envio_q"), "Villa Prueba II");
    (await esperar(() => document.querySelector(".o_dcj_envio_hoja .o_za_lugar"), "el lugar")).click();
    (await esperar(() => document.querySelector(".o_za_mandar_envio"), "el precio")).click();
    await esperar(() => /El envío a/.test(document.querySelector("#o_dcj_texto").value), "el precio escrito en la caja");
    if (document.querySelector(".o_dcj_envio_hoja")) { throw new Error("el panel se cierra"); }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""")
        self.assertTrue(orden.order_line.filtered('dcasa_envio_lugar_id'))
        self.assertFalse([ll for ll in self.llamadas if ll[1] == '/odoo/enviar'], 'nada le salió al cliente')

    def test_pedir_la_ubicacion_para_la_cotizacion(self):
        self.encender()
        _conv, orden = self.sembrar(ubicacion=False)
        self.navegador("""
(async () => {
    await abrirConversacion("Rosa");
    (await esperar(() => document.querySelector(".o_dce_cambiar"), "«¿Cómo se entrega?»")).click();
    (await esperar(() => document.querySelector(".o_dce_opcion[data-opcion=domicilio]"), "A domicilio")).click();
    (await esperar(() => document.querySelector(".o_dce_abrir_envio"), "«Sumar el envío»")).click();
    (await esperar(() => document.querySelector(".o_dcj_envio_hoja .o_za_envio_pedir_ubicacion"), "pedir ubicación")).click();
    await esperar(() => /Esperando su ubicación/.test(document.querySelector(".o_dcj_envio_hoja .o_za_envio_ubic")?.textContent || ""), "esperando en el panel");
    document.querySelector(".o_dcj_envio_hoja .o_za_icono_boton").click();
    await esperar(() => document.querySelector(".o_dcu[data-estado=esperando]"), "la tarjeta debajo del enlace");
    await esperar(() => /Esperando ubicación/.test(document.querySelector(".o_dce_cambiar")?.textContent || ""), "esperando arriba");
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""")
        tarjeta = self.env['dcasa.envio.tarjeta'].sudo().search([('orden_id', '=', orden.id)])
        self.assertEqual(len(tarjeta), 1)
        self.assertEqual(len([ll for ll in self.llamadas if ll[1] == '/odoo/enviar']), 1)


@tagged('post_install', '-at_install')
class TestLaEntregaEnLaZona(EnvioUbicacionNavegadorCase):

    def test_la_barra_y_la_tarjeta_en_la_zona(self):
        self.env['delivery.carrier']._dcasa_uno_express_crear()
        caso = self.caso_con_cotizacion('Nayeli Entrega')
        orden = self.env['sale.order'].search([('dcasa_za_caso_id', '=', caso.id)])
        self.Caso.with_user(self.persona).za_pedir_ubicacion(caso.id, orden.id)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Nayeli Entrega');
            await esperar(() => document.querySelector('.o_za_detalle .o_dce.o_sin_decir'), '«¿Cómo se entrega?»');
            await esperar(() => document.querySelector('.o_dcu[data-estado=esperando]'), 'esperando, debajo del enlace');
            document.querySelector('.o_dce_cambiar').click();
            (await esperar(() => document.querySelector('.o_dce_opcion[data-opcion=uno_express]'), 'Uno Express')).click();
            await esperar(() => document.querySelector('.o_dce_monto input'), 'Uno Express, sin precio');
            await escribir(document.querySelector('.o_dce_monto input'), '15');
            document.querySelector('.o_dce_poner_monto').click();
            await esperar(() => !document.querySelector('.o_dce_panel') && !document.querySelector('.o_dce_cambiar.o_falta'), 'con precio, se cierra sola');
            document.querySelector('.o_dce_cambiar').click();
            await esperar(() => /[$]1[56]/.test(texto(document.querySelector('.o_dce_opcion[data-opcion=uno_express]'))), 'el precio que puso la persona');
            document.querySelector('.o_dce_opcion[data-opcion=domicilio]').click();
            await esperar(() => /Esperando ubicación|Falta el envío/.test(texto(document.querySelector('.o_dce_cambiar.o_falta'))), 'falta el envío');
            sinScrollDeLado('la Zona con la barra');
            sinErrores();
        """)
        tarjeta = self.env['dcasa.envio.tarjeta'].sudo().search([('orden_id', '=', orden.id)])
        tarjeta.enlace_id._confirmar(*CERCA, 'pin', referencia='Casa 12')
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Nayeli Entrega');
            await esperar(() => /sumado a/.test(texto(document.querySelector('.o_dcu[data-estado=recibida]'))), 'se sumó sola');
            await esperar(() => document.querySelector('.o_dce[data-opcion=domicilio] .o_dce_cambiar:not(.o_falta)'), 'a domicilio con su zona');
            sinErrores();
        """)


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDelEnvioEnConversaciones(CapturasMixin, EnvioPanelCase):

    def test_capturas(self):
        self.encender()
        self.sembrar()
        abrir = [['.o_dcj_fila', 'Rosa'], ['ver', '.o_dce'], ['ver', '.o_dcu']]
        for tema, nombre in (('light', 'claro'), ('dark', 'oscuro')):
            self.capturar(VENDEDORA, ACCION, f'envio_chat_{nombre}.png', tema, 1440, abrir)
        self.capturar(VENDEDORA, ACCION, 'envio_chat_telefono.png', 'light', 390, abrir)
        panel = [*abrir, ['.o_dcj_herramienta_envio', None], ['ver', '.o_za_envio_ubic'],
                 ['.o_za_envio_con_ubicacion', None], ['ver', '.o_za_envio_total']]
        for tema, nombre in (('light', 'claro'), ('dark', 'oscuro')):
            self.capturar(VENDEDORA, ACCION, f'envio_chat_panel_{nombre}.png', tema, 1440, panel)
        self.capturar(VENDEDORA, ACCION, 'envio_chat_panel_telefono.png', 'light', 390, panel)
        conv, orden = self.sembrar('Omar Muestra', '50761000099', ubicacion=False)
        self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'uno_express')
        uno = [['.o_dcj_fila', 'Omar'], ['.o_dce_cambiar', None], ['ver', '.o_dce_uno']]
        self.capturar(VENDEDORA, ACCION, 'envio_chat_uno_express.png', 'light', 1440, uno)
        # Compró antes con su casa en el mapa: «¿A la misma casa?».
        conv.partner_id.sudo()._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Casa 12, portón negro', confirmada=True)
        anterior = self.cotizacion(conv)
        self.env['dcasa.envio.reglas'].sudo()._decidir(anterior, 'domicilio', ficha=conv.partner_id.sudo())
        anterior.action_confirm()
        conv.partner_id.sudo().dcasa_ubic_fecha = fields.Datetime.subtract(fields.Datetime.now(), days=40)
        self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'domicilio')
        self.capturar(VENDEDORA, ACCION, 'envio_chat_misma_casa.png', 'light', 1440,
                      [['.o_dcj_fila', 'Omar'], ['.o_dce_cambiar', None], ['ver', '.o_dce_casa']])


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDelEnvioEnLaZona(CapturasMixin, EnvioUbicacionNavegadorCase):

    def test_capturas(self):
        self.env['delivery.carrier']._dcasa_uno_express_crear()
        ruta = '/odoo/zona-de-ataque'
        espera = self.caso_con_cotizacion('Nayeli Muestra')
        orden = self.env['sale.order'].search([('dcasa_za_caso_id', '=', espera.id)])
        orden.action_quotation_sent()
        self.Caso.with_user(self.persona).za_pedir_ubicacion(espera.id, orden.id)
        abrir = [['.o_za_tarjeta', 'Nayeli'], ['ver', '.o_dce'], ['ver', '.o_dcu']]
        self.capturar(PERSONA, ruta, 'envio_zona_esperando.png', 'light', 1440, abrir)
        self.capturar(PERSONA, ruta, 'envio_zona_laptop_con_zoom.png', 'light', 911, [['.o_za_tarjeta', None], ['ver', '.o_dce']])
        self.env['dcasa.envio.tarjeta'].sudo().search([('orden_id', '=', orden.id)]).enlace_id._confirmar(
            *CERCA, 'pin', referencia='Casa 12, portón negro')
        self.el_cliente_contesta(espera, 'Listo, ya marqué mi casa')
        for tema, nombre in (('light', 'claro'), ('dark', 'oscuro')):
            self.capturar(PERSONA, ruta, f'envio_zona_{nombre}.png', tema, 1440, abrir)
        self.capturar(PERSONA, ruta, 'envio_zona_telefono.png', 'light', 390, abrir)
