# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""La página donde el cliente completa su compra, y «Copiar datos», en un navegador de verdad (2026-12-22).

``TestCapturasDeLaCompra``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node: cada paso en el celular
(390 × 844, escala 2) y las pantallas del equipo de día y de noche."""
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

from odoo.addons.dcasa_conversaciones.tests.test_panel_interfaz import ACCION, VENDEDORA
from odoo.addons.dcasa_envios.controllers.choferes import reiniciar_limite
from odoo.tests import tagged

from .test_envio_entrega_navegador import CapturasMixin, EnvioPanelCase
from .test_envio_ubicacion_navegador import CERCA, EnvioUbicacionNavegadorCase
from .test_pantalla_comun import PERSONA

AYUDAS_JS = """
const q = (s) => document.querySelector(s);
const visto = (s) => { const e = q(s); return e && e.offsetParent !== null ? e : null; };
const texto = (s) => (q(s)?.textContent || "").replace(/\\s+/g, " ").trim();
const esperar = async (f, que) => { for (let i = 0; i < 100; i++) { const r = f(); if (r) return r; await new Promise((l) => setTimeout(l, 100)); }
    throw new Error("no llegó: " + que + " · " + document.body.innerText.slice(0, 400)); };
const poner = (s, v) => { q(s).value = v; q(s).dispatchEvent(new Event("input", { bubbles: true })); };
"""

CLIENTE_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, ruta, salida, pasos] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    const ctx = await navegador.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
    const pagina = await ctx.newPage();
    pagina.on('pageerror', (e) => { throw e; });
    await pagina.goto(base + ruta, { waitUntil: 'domcontentloaded', timeout: 120000 });
    for (const [que, a, b] of JSON.parse(pasos)) {
        if (que === 'ver') { await pagina.waitForSelector(a, { state: 'visible', timeout: 30000 }); }
        else if (que === 'escribir') { await pagina.fill(a, b); }
        else if (que === 'tocar') { await pagina.locator(a, b ? { hasText: b } : {}).first().click(); await pagina.waitForTimeout(500); }
        else if (que === 'foto') {
            await pagina.waitForTimeout(400);
            const lado = await pagina.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
            if (lado > 1) { throw new Error('scroll de lado en ' + a + ': ' + lado); }
            await pagina.screenshot({ path: `${salida}/${a}.png`, fullPage: true });
        }
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class CompraNavegadorCase(EnvioPanelCase):

    def setUp(self):
        super().setUp()
        reiniciar_limite()
        self.addCleanup(reiniciar_limite)
        mapa = patch.dict(os.environ, {'GOOGLE_MAPS_API_KEY': '', 'GOOGLE_MAPS_BROWSER_KEY': ''})
        mapa.start()
        self.addCleanup(mapa.stop)
        self.env['dcasa.za.ajustes'].obtener().sudo().write({
            'enlace_pago_vendedoras': True, 'cliente_completa_datos': True})
        self.retiro = self.env['dcasa.za.caso']._za_metodo_retiro() or self.env['delivery.carrier'].sudo().create({
            'name': 'Retiro en tienda (prueba)', 'delivery_type': 'fixed', 'fixed_price': 0,
            'product_id': self.env['product.product'].create({
                'name': 'Retiro de prueba', 'type': 'service', 'list_price': 0}).id})
        parche = patch.object(type(self.env['dcasa.za.caso']), '_za_metodo_retiro', return_value=self.retiro)
        parche.start()
        self.addCleanup(parche.stop)

    def sembrar_vacia(self, nombre='Rosa', celular='50761000088', **datos):
        conv, orden = self.sembrar(nombre, celular, ubicacion=False)
        conv.partner_id.sudo().write({'phone': f'+507 {celular[3:7]}-{celular[7:]}', 'street': False, 'street2': False, 'city': False, **datos})
        return conv, orden

    def ruta_de(self, conv, orden):
        r = self.env['dcasa.conversacion'].with_user(self.vendedora).enlace_de_pago(conv.id, orden.id)
        self.assertTrue(r.get('completa_cliente'), r)
        self.env.flush_all()
        return r['enlace'][len(orden.get_base_url()):]


@tagged('post_install', '-at_install')
class TestLaPaginaDeLaCompra(CompraNavegadorCase):

    def test_el_cliente_completa_corrige_y_ve_el_total(self):
        conv, orden = self.sembrar_vacia()
        self.browser_js(self.ruta_de(conv, orden), '(async () => {' + AYUDAS_JS + """
    await esperar(() => visto("#o_paso_datos"), "tus datos");
    if (q("#o_correo").inputMode !== "email" || q("#o_nombre").autocomplete !== "name") { throw new Error("teclados"); }
    poner("#o_nombre", "Rosa"); poner("#o_cedula", "8123456"); poner("#o_correo", "rosa@gmial.com");
    q("#o_seguir").click();
    await esperar(() => visto("#o_e_cedula"), "el error de la cédula al lado del campo");
    if (!/guiones/.test(texto("#o_e_cedula"))) { throw new Error(texto("#o_e_cedula")); }
    if (!visto("#o_e_nombre") || !visto("#o_sugerido")) { throw new Error("faltan errores"); }
    poner("#o_nombre", "Rosa María Muestra"); poner("#o_cedula", "e 8 123456");
    q("#o_sugerido").click();
    await esperar(() => visto("#o_paso_entrega"), "tu entrega");
    q(".elige[data-opcion=retiro]").click();
    await esperar(() => visto("#o_paso_pago"), "revisa y paga");
    const datos = texto("#o_r_datos");
    for (const t of ["Rosa María Muestra", "e 8 123456", "rosa@gmail.com", "••••-0088"]) { if (!datos.includes(t)) { throw new Error("falta " + t + " en " + datos); } }
    if (!/Total con ITBMS ?\\$/.test(texto("#o_r_pedido"))) { throw new Error(texto("#o_r_pedido")); }
    if (!visto("#o_pagar") || !/^Pagar \\$/.test(texto("#o_pagar"))) { throw new Error("pagar"); }
    sessionStorage.clear(); location.reload();
    console.log("test successful");
})().catch((e) => console.error(e.message || e));""", login=None)
        self.env.invalidate_all()
        self.assertEqual((conv.partner_id.name, conv.partner_id.vat, conv.partner_id.email),
                         ('Rosa María Muestra', 'E-8-123456', 'rosa@gmail.com'))

    def test_copiar_datos_y_dejarlos_en_la_caja(self):
        self.sembrar_vacia()
        self.navegador("""
(async () => {
    await abrirConversacion("Rosa");
    (await esperar(() => document.querySelector(".o_dcj_herramienta_pago"), "el botón")).click();
    await esperar(() => document.querySelector(".o_za_pago_completa .o_za_pago_url"), "el enlace aunque falten datos");
    if (!/\\/mi-compra\\//.test(document.querySelector(".o_za_pago_url").value)) { throw new Error("no es el enlace"); }
    // Sin portapapeles ni «copiar» de respaldo: el texto queda a la vista.
    navigator.clipboard.writeText = () => Promise.reject(new Error("no"));
    const antes = document.execCommand; document.execCommand = () => false;
    document.querySelector(".o_dcj_hoja .o_za_copiar_datos_boton").click();
    const area = await esperar(() => document.querySelector(".o_za_copiar_datos_a_mano textarea"), "el texto a mano");
    if (!/confírmame estos datos/.test(area.value) || !/Cédula: falta/.test(area.value)) { throw new Error(area.value); }
    document.execCommand = antes;
    document.querySelector(".o_dcj_hoja .o_za_mandar_datos").click();
    await esperar(() => /¿Está todo bien\\?$/.test(document.querySelector("#o_dcj_texto").value), "el texto en la caja");
    if (document.querySelector(".o_za_pago_hoja")) { throw new Error("la ventana se cierra"); }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""")
        self.assertFalse([ll for ll in self.llamadas if ll[1] == '/odoo/enviar'], 'nada salió solo')


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDeLaCompra(CapturasMixin, CompraNavegadorCase):

    def fotos(self, ruta, pasos):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        script = os.path.join(salida, '_compra.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CLIENTE_JS)
        self.env.flush_all()
        with self.allow_requests(all_requests=True):
            r = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), ruta, salida, json.dumps(pasos)],
                env={**os.environ, 'PW_MODULO': os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')},
                capture_output=True, text=True, timeout=600, check=False)
        os.remove(script)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.env.invalidate_all()

    def test_cliente(self):
        conv, orden = self.sembrar_vacia()
        ruta = self.ruta_de(conv, orden)
        self.fotos(ruta, [
            ['ver', '#o_paso_datos'], ['foto', '01_cliente_tus_datos'],
            ['escribir', '#o_nombre', 'Rosa'], ['escribir', '#o_cedula', '8123456'],
            ['escribir', '#o_correo', 'rosa.muestra@gmial.com'], ['tocar', '#o_seguir'], ['ver', '#o_e_cedula'],
            ['foto', '02_cliente_errores'],
            ['tocar', '.tipos button', 'Pasaporte'], ['foto', '03_cliente_pasaporte'], ['tocar', '.tipos button', 'Cédula'],
            ['escribir', '#o_nombre', 'Rosa María Muestra'], ['escribir', '#o_cedula', '8-765-1234'],
            ['tocar', '#o_sugerido'], ['ver', '#o_paso_entrega'], ['foto', '04_cliente_tu_entrega'],
            ['tocar', '.elige', 'retiro'], ['ver', '#o_paso_pago'], ['foto', '05_cliente_revisa_y_paga_retiro']])
        compra = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', orden.id)])
        ir = compra._poner_entrega({'version': compra.version, 'opcion': 'mapa'})['ir']
        self.fotos(ir, [['ver', '#o_dcasa_formulario'], ['foto', '06_cliente_mapa_de_juan']])
        self.env['dcasa.ubicacion.enlace']._del_secreto(ir.rsplit('/', 1)[1])._confirmar(
            *CERCA, 'pin', referencia='Casa 24, portón negro')
        self.fotos(ruta, [['ver', '#o_paso_pago'], ['foto', '07_cliente_revisa_con_envio_y_tapado']])
        tx = self.env['payment.transaction'].sudo().create({
            'provider_id': self.env['payment.provider'].sudo().search([], limit=1).id, 'amount': orden.amount_total,
            'payment_method_id': self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1).id,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'reference': 'CAPTURA',
            'state': 'draft', 'sale_order_ids': [(6, 0, orden.ids)]})
        self.fotos(ruta, [['ver', '#o_paso_pago'], ['foto', '08_cliente_pago_en_curso']])
        tx.state = 'cancel'
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        self.env.cr.execute('UPDATE dcasa_envio_lugar SET revisado = FALSE WHERE id = %s', [lugar.id])
        lugar.invalidate_recordset()
        orden.order_line.filtered(lambda ln: ln._dcasa_es_envio()).unlink()
        self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'domicilio', ficha=orden.partner_shipping_id, forzar=True)
        self.fotos(ruta, [['ver', '#o_paso_pago'], ['foto', '09_cliente_zona_sin_tarifa']])
        compra.vence = '2020-01-01 00:00:00'
        self.fotos(ruta, [['ver', '#o_compra_fin'], ['foto', '11_cliente_enlace_que_no_sirve']])

    def test_cliente_con_datos_guardados(self):
        conv, orden = self.sembrar_vacia('Marta Zona Prueba', '50761000089', vat='8-234-567',
                                         street='Calle 5, Barriada El Prado', street2='Casa 12', city='La Chorrera')
        self.fotos(self.ruta_de(conv, orden), [
            ['ver', '#o_paso_datos'], ['tocar', '.suelto', 'Está mal'], ['foto', '10_cliente_datos_guardados_tapados']])

    def test_equipo(self):
        self.sembrar_vacia()
        conv, orden = self.sembrar_vacia('Marta Zona Prueba', '50761000089', vat='8-234-567', email='marta.prueba@gmail.com',
                                         street='Calle 5, Barriada El Prado', street2='Casa 12, portón negro',
                                         city='La Chorrera')
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'domicilio', lugar_id=lugar.id)
        for tema, nombre in (('light', 'claro'), ('dark', 'oscuro')):
            falta = [['.o_dcj_fila', 'Rosa'], ['.o_dcj_herramienta_pago', None], ['ver', '.o_za_pago_completa']]
            self.capturar(VENDEDORA, ACCION, f'20_ventana_faltan_datos_{nombre}.png', tema, 1440, falta)
            listo = [['.o_dcj_fila', 'Marta'], ['.o_dcj_herramienta_pago', None], ['ver', '.o_za_pago_listo']]
            self.capturar(VENDEDORA, ACCION, f'21_ventana_completa_{nombre}.png', tema, 1440, listo)
            self.capturar(VENDEDORA, ACCION, f'22_texto_en_la_caja_{nombre}.png', tema, 1440, [
                *listo, ['.o_dcj_hoja .o_za_mandar_datos', None], ['ver', '#o_dcj_texto']])
        self.capturar(VENDEDORA, ACCION, '22_texto_ya_enviado.png', 'light', 1440, [
            *listo, ['.o_dcj_hoja .o_za_mandar_datos', None], ['.o_dcj_enviar', None], ['ver', '.o_dcj_burbuja >> text=Está todo bien']])
        self.capturar(VENDEDORA, ACCION, '23_ventana_telefono.png', 'light', 390, falta)
        self.capturar(VENDEDORA, f'/odoo/res.partner/{conv.partner_id.id}', '26_ficha_documento.png', 'light', 1440, [
            ['ver', '[name=dcasa_tipo_id]']])


@tagged('post_install', '-at_install')
class TestCopiarDatosEnLaZona(CapturasMixin, EnvioUbicacionNavegadorCase):

    def preparar(self):
        self.env['dcasa.za.ajustes'].obtener().sudo().cliente_completa_datos = True
        caso = self.caso_con_cotizacion('Nayeli Zona Prueba')
        caso.partner_id.sudo().write({'vat': '8-321-654', 'email': 'nayeli.prueba@gmail.com'})
        return caso

    def test_en_la_ficha_y_a_la_caja(self):
        self.preparar()
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Nayeli Zona Prueba');
            if (!document.querySelector('.o_za_lado_ficha')) { (await esperar(() => document.querySelector('[aria-controls=o_za_ficha]'), 'el botón de la ficha')).click(); }
            (await esperar(() => document.querySelector('.o_za_lado_ficha .o_za_mandar_datos'), '«Mandar al cliente»')).click();
            await esperar(() => [...document.querySelectorAll('.o_za_detalle textarea')].some((t) => /^Nayeli, confírmame/.test(t.value)), 'el texto en la caja');
            sinErrores();
        """)

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        caso = self.preparar()
        self.env.flush_all()
        for tema, nombre in (('light', 'claro'), ('dark', 'oscuro')):
            self.capturar(PERSONA, '/odoo/zona-de-ataque', f'24_zona_ficha_{nombre}.png', tema, 1440, [
                ['.o_za_tarjeta', 'Nayeli'], ['ver', '.o_za_detalle'], ['[aria-controls=o_za_ficha]', None],
                ['ver', '.o_za_copiar_datos']])
            self.capturar(PERSONA, '/odoo/zona-de-ataque', f'25_zona_ventana_{nombre}.png', tema, 1440, [
                ['.o_za_tarjeta', 'Nayeli'], ['ver', '.o_za_ch_pago:not([disabled])'], ['.o_za_ch_pago', None],
                ['ver', '.o_za_pago_faltan, .o_za_pago_listo']])
        self.assertTrue(caso)
