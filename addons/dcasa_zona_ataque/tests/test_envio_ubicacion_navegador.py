"""«🚚 Envío» con la ubicación exacta, en Chromium de verdad (2026-12-19).

* Sin su punto: «Sin su ubicación exacta» y «Pedir ubicación al cliente» manda el enlace del mapa por el chat; queda
  «Esperando su ubicación».
* Cuando el cliente marca su casa: «📍 Ubicación recibida», con Google Maps y Waze, y «Calcular con su ubicación» da el
  precio del motor para su punto; «Agregar a la cotización» lo suma.
* Pegar un enlace de Google Maps también la guarda.

``test_capturas``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node: deja
``za_envio_ubicacion_*.png`` (1440 y 390 de ancho, escala 2) para la dueña (no corre en el CI)."""
import os
import shutil
import subprocess
import unittest

from odoo.addons.dcasa_envios.tests.common import importar
from odoo.tests import new_test_user, tagged

from .test_pantalla_comun import PERSONA, PantallaCase

# Junto a «Villa Prueba II» del fixture de envíos (La Chorrera).
CERCA = (8.9012, -79.8013)

CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida, casoNombre, paso, anchoTexto] = process.argv.slice(2);
const ancho = Number(anchoTexto);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    const ctx = await navegador.newContext({ viewport: { width: ancho, height: ancho < 600 ? 844 : 900 }, deviceScaleFactor: 2 });
    await ctx.addCookies([{ name: 'session_id', value: sid, url: base }]);
    const pagina = await ctx.newPage();
    await pagina.goto(base + '/odoo/zona-de-ataque', { waitUntil: 'domcontentloaded', timeout: 120000 });
    await pagina.waitForSelector('.o_za_tarjeta', { timeout: 60000 });
    await pagina.waitForTimeout(1200);
    await pagina.locator('.o_za_tarjeta', { hasText: casoNombre }).first().evaluate((el) => el.click());
    await pagina.waitForSelector('.o_za_detalle .o_za_ch_envio', { timeout: 60000 });
    await pagina.mouse.move(ancho - 20, 450);
    await pagina.locator('.o_za_ch_envio').evaluate((el) => el.click());
    await pagina.waitForSelector('.o_za_panel_envio .o_za_envio_ubic', { timeout: 30000 });
    if (paso === 'calculado') {
        await pagina.locator('.o_za_envio_con_ubicacion').evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_envio_total', { timeout: 30000 });
    }
    if (paso === 'pegar') {
        await pagina.locator('.o_za_envio_pegar').evaluate((el) => el.click());
        await pagina.locator('#o_za_envio_pegado').fill('https://maps.app.goo.gl/AbCdEf123');
    }
    await pagina.waitForTimeout(700);
    const panel = pagina.locator('.o_za_panel_envio');
    await panel.evaluate((el) => el.scrollIntoView({ block: 'start' }));
    await pagina.waitForTimeout(300);
    await pagina.screenshot({ path: `${salida}/za_envio_ubicacion_${paso}_${ancho}.png` });
    await ctx.close();
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class EnvioUbicacionNavegadorCase(PantallaCase):

    def setUp(self):
        super().setUp()
        gerencia = new_test_user(self.env, login='za_ui_envio_ubic', name='Gerencia Ubicación',
                                 groups='base.group_user,dcasa_base.group_gerencia')
        importar(self.env, gerencia)
        self.env['dcasa.envio.tarifa'].search([], limit=1).with_user(gerencia).action_aprobar()

    def caso_con_cotizacion(self, nombre):
        """Un cliente de la Zona al que ya se le escribió, con su cotización de la Zona armada (sin envío)."""
        caso = self.cliente(nombre, persona=self.persona)
        self.la_zona_escribe(caso)
        self.el_cliente_contesta(caso, 'Es a domicilio, en La Chorrera. ¿Cuánto es el envío?', minutos=2)
        self.env['sale.order'].create({
            'partner_id': caso.partner_id.id, 'dcasa_za_caso_id': caso.id, 'dcasa_za_armada': True,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})]})
        return caso


@tagged('post_install', '-at_install')
class TestElEnvioConLaUbicacionEnElNavegador(EnvioUbicacionNavegadorCase):

    def test_pedir_recibir_y_calcular_con_su_ubicacion(self):
        caso = self.caso_con_cotizacion('Nayeli Navegador')
        antes = len(self.envios_al_worker())
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Nayeli Navegador');
            (await esperar(() => document.querySelector('.o_za_ch_envio'), 'el botón Envío')).click();
            const ubic = await esperar(() => document.querySelector('.o_za_panel_envio .o_za_envio_ubic'), 'la ubicación');
            if (!texto(ubic).includes('Sin su ubicación exacta')) { throw new Error('Sin punto: ' + texto(ubic)); }
            document.querySelector('.o_za_envio_pedir_ubicacion').click();
            await esperar(() => texto(document.querySelector('.o_za_envio_ubic')).includes('Esperando su ubicación'), 'esperando');
            await esperar(() => aqui('.o_za_msg_nuestro', 'Para llevártelo exacto'), 'el enlace en el chat');
            sinScrollDeLado('el panel con la ubicación pedida');
            sinErrores();
        """)
        enviados = self.envios_al_worker()[antes:]
        self.assertEqual(len(enviados), 1)
        self.assertIn('/u/', enviados[0].get('texto') or '')
        # El cliente marca su casa en la página del enlace.
        enlace = self.env['dcasa.ubicacion.enlace'].sudo().search([('dcasa_za_caso_id', '=', caso.id)])
        enlace._confirmar(*CERCA, 'pin', referencia='Casa 12, portón negro')
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Nayeli Navegador');
            (await esperar(() => document.querySelector('.o_za_ch_envio .o_za_ch_ubic_recibida'), 'el 📍 del chip')).closest('button').click();
            const ubic = await esperar(() => document.querySelector('.o_za_envio_ubic.o_recibida'), 'la ubicación recibida');
            if (!texto(ubic).includes('Ubicación recibida') || !texto(ubic).includes('Casa 12')) { throw new Error('Recibida: ' + texto(ubic)); }
            if (!ubic.querySelector('a[href*="google.com/maps"]') || !ubic.querySelector('a[href*="waze.com"]')) { throw new Error('Faltan Google Maps y Waze'); }
            document.querySelector('.o_za_envio_con_ubicacion').click();
            const total = await esperar(() => document.querySelector('.o_za_envio_total'), 'el precio con su ubicación');
            if (!/[$][0-9]/.test(texto(total))) { throw new Error('El precio: ' + texto(total)); }
            if (!texto(document.querySelector('.o_za_envio_con_su_punto')).includes('Con su ubicación exacta')) { throw new Error('Falta «Con su ubicación exacta»'); }
            document.querySelector('.o_za_agregar_envio').click();
            await esperar(() => texto(document.querySelector('.o_za_panel_envio')).includes('Envío sumado a la cotización'), 'sumado');
            sinScrollDeLado('el panel con la ubicación recibida');
            sinErrores();
        """)
        orden = self.env['sale.order'].search([('dcasa_za_caso_id', '=', caso.id)], limit=1)
        lugar = caso.partner_id.dcasa_ubic_lugar_id
        self.assertTrue(orden.order_line.filtered(lambda ln: ln.dcasa_envio_lugar_id == lugar))
        self.assertEqual(orden.partner_shipping_id, caso.partner_id)
        self.assertFalse(self.Caso._za_falta_como_se_entrega(orden))

    def test_pegar_el_enlace_de_google_maps(self):
        caso = self.caso_con_cotizacion('Nayeli Pega Enlace')
        self.navegador(f"""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Nayeli Pega Enlace');
            (await esperar(() => document.querySelector('.o_za_ch_envio'), 'el botón Envío')).click();
            (await esperar(() => document.querySelector('.o_za_envio_pegar'), '¿Te la mandó por otro lado?')).click();
            const campo = await esperar(() => document.querySelector('#o_za_envio_pegado'), 'el campo');
            await escribir(campo, 'https://www.google.com/maps/@{CERCA[0]},{CERCA[1]},17z');
            document.querySelector('.o_za_envio_guardar_pegado').click();
            await esperar(() => document.querySelector('.o_za_envio_ubic.o_recibida'), 'la ubicación guardada');
            sinErrores();
        """)
        self.assertEqual(caso.partner_id.dcasa_ubic_origen, 'enlace')


@tagged('post_install', '-at_install')
class TestCapturasDelEnvioConUbicacion(EnvioUbicacionNavegadorCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        script = os.path.join(salida, '_capturas_envio_ubicacion.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        sin = self.caso_con_cotizacion('Nayeli Sin Punto')
        pedida = self.caso_con_cotizacion('Nayeli Esperando')
        recibida = self.caso_con_cotizacion('Nayeli Con Punto')
        self.assertTrue(sin)
        self.Caso.with_user(self.persona).za_pedir_ubicacion(pedida.id)
        self.Caso.with_user(self.persona).za_pedir_ubicacion(recibida.id)
        enlace = self.env['dcasa.ubicacion.enlace'].sudo().search([('dcasa_za_caso_id', '=', recibida.id)])
        enlace._confirmar(*CERCA, 'pin', referencia='Casa 12, portón negro', recibe='Su mamá, Rosa')
        self.authenticate(PERSONA, PERSONA)
        self.env.cr.flush()
        pasos = [('Nayeli Sin Punto', 'sin_punto'), ('Nayeli Sin Punto', 'pegar'), ('Nayeli Esperando', 'pedida'),
                 ('Nayeli Con Punto', 'recibida'), ('Nayeli Con Punto', 'calculado')]
        for ancho in (1440, 390):
            for nombre, paso in pasos:
                with self.allow_requests(all_requests=True):
                    resultado = subprocess.run(
                        [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, salida, nombre,
                         paso, str(ancho)],
                        env={**os.environ, 'PW_MODULO': modulo}, capture_output=True, text=True, timeout=600,
                        check=False)
                self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
