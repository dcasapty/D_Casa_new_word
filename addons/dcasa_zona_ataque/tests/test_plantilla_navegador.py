"""El botón «Plantilla» en la pantalla de la Zona (Chromium de verdad; 2026-12-14): aparece solo con chat del WhatsApp
oficial, más de 24 horas desde lo último que escribió el cliente y el piloto encendido con una plantilla aprobada; abre
la lista chica con el texto de muestra (firma de quien escribe y el producto del caso) y «Mandar plantilla».

``test_capturas``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node: deja las capturas del detalle
antes/después en computadora y celular para que el dueño las vea (no corre en el CI)."""
import json
import os
import shutil
import subprocess
import unittest

from odoo.tests import tagged

from .test_pantalla_comun import PERSONA
from .test_ventana_navegador import LA_INSIGNIA, VentanaNavegadorCase

EL_BOTON = """
    const boton = () => document.querySelector('.o_za_detalle .o_za_plantilla_boton');
"""

CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida, casoNombre, etapa] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    for (const [nombre, ancho, alto, movil] of [['computadora', 1440, 900, false], ['celular', 390, 844, true]]) {
        const ctx = await navegador.newContext({ viewport: { width: ancho, height: alto }, deviceScaleFactor: 2,
                                                 isMobile: movil, hasTouch: movil });
        await ctx.addCookies([{ name: 'session_id', value: sid, url: base }]);
        const pagina = await ctx.newPage();
        await pagina.goto(base + '/odoo/zona-de-ataque', { waitUntil: 'domcontentloaded', timeout: 120000 });
        await pagina.waitForSelector('.o_za_tarjeta', { timeout: 60000 }).catch(async (e) => {
            await pagina.screenshot({ path: `${salida}/_error_${etapa}_${nombre}.png` });
            throw new Error(e.message + ' en ' + pagina.url());
        });
        await pagina.waitForTimeout(1500);
        await pagina.locator('.o_za_tarjeta', { hasText: casoNombre }).first().evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_detalle .o_za_chat', { timeout: 60000 }).catch(async (e) => {
            await pagina.screenshot({ path: `${salida}/_error_detalle_${etapa}_${nombre}.png` });
            throw e;
        });
        await pagina.mouse.move(ancho - 40, alto / 2);   // fuera de la barra lateral (se abre al pasar el ratón)
        await pagina.waitForTimeout(800);
        await pagina.screenshot({ path: `${salida}/${etapa}_${nombre}.png` });
        if (etapa === 'despues') {
            if (movil) {
                await pagina.locator('.o_za_mas_boton').first().evaluate((el) => el.click());
                await pagina.waitForTimeout(400);
                await pagina.screenshot({ path: `${salida}/${etapa}_${nombre}_mas_abierto.png` });
            }
            await pagina.locator('.o_za_plantilla_boton').first().evaluate((el) => el.click());
            await pagina.waitForSelector('.o_za_plantilla_muestra', { timeout: 30000 });
            await pagina.waitForTimeout(500);
            await pagina.screenshot({ path: `${salida}/${etapa}_${nombre}_lista_abierta.png` });
        }
        await ctx.close();
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class PlantillaNavegadorCase(VentanaNavegadorCase):

    def setUp(self):
        super().setUp()
        self.cotizado = self.cliente('Marta Plantilla', horas=30, persona=self.persona, cotizar=True)


@tagged('post_install', '-at_install')
class TestElBotonPlantillaEnLaPantalla(PlantillaNavegadorCase):

    def test_aparece_solo_con_la_ventana_cerrada_y_abre_la_lista(self):
        self.encender_las_plantillas()
        self.navegador(LA_INSIGNIA + EL_BOTON + """
            await esperarTarjetas(4);
            await abrir('Ventana Abierta');
            if (boton()) { throw new Error('Con la ventana abierta no va el botón «Plantilla»'); }
            await abrir('Sin Chat Oficial');
            if (boton()) { throw new Error('Sin chat oficial no va el botón «Plantilla»'); }
            await abrir('Marta Plantilla');
            const b = await esperar(() => boton(), 'el botón «Plantilla»');
            if (getComputedStyle(b).backgroundColor === 'rgb(254, 208, 15)') { throw new Error('El botón no usa el amarillo'); }
            b.click();
            const muestra = await esperar(() => document.querySelector('.o_za_plantilla_muestra'), 'la muestra');
            const t = texto(muestra);
            if (!t.includes('Pamela') || !t.toLowerCase().includes('cama de prueba de la pantalla')) { throw new Error('La muestra dice: ' + t); }
            if (t.includes('[')) { throw new Error('A la muestra le falta una variable: ' + t); }
            if (!aqui('.o_za_mandar_plantilla')) { throw new Error('Falta «Mandar plantilla»'); }
            if (leible([['.o_za_plantilla_muestra', 4.5], ['.o_za_plantilla_opcion', 4.5]]) < 2) { throw new Error('No se vio la lista'); }
            sinScrollDeLado('la computadora');
            sinErrores();
        """)

    def test_con_el_piloto_apagado_no_aparece(self):
        self.navegador(LA_INSIGNIA + EL_BOTON + """
            await esperarTarjetas(4);
            await abrir('Marta Plantilla');
            await pausa(300);
            if (boton()) { throw new Error('Con el piloto apagado no va el botón «Plantilla»'); }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestElBotonPlantillaEnElCelular(PlantillaNavegadorCase):

    def setUp(self):
        super().setUp()
        self.browser_size = '390x844'
        self.touch_enabled = True

    def test_cabe_en_390_px(self):
        self.encender_las_plantillas()
        self.navegador(LA_INSIGNIA + EL_BOTON + """
            await esperarTarjetas(4);
            await abrir('Marta Plantilla');
            // en el celular va en «Más» (como «Sugerir»): la fila de la caja no da para cuatro botones
            if ([...document.querySelectorAll('.o_za_caja_botones .o_za_plantilla_boton')].length) { throw new Error('En el celular «Plantilla» va en «Más»'); }
            document.querySelector('.o_za_mas_boton').click();
            const b = await esperar(() => { const x = boton(); return x && visible(x) ? x : null; }, 'el botón «Plantilla» en «Más»');
            b.click();
            await esperar(() => document.querySelector('.o_za_plantilla_muestra'), 'la muestra');
            sinScrollDeLado('la lista de plantillas');
            const mandar = document.querySelector('.o_za_mandar_plantilla').getBoundingClientRect();
            if (mandar.bottom > window.innerHeight + 1) { throw new Error('«Mandar plantilla» queda fuera de la pantalla'); }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestCapturasDelBotonPlantilla(PlantillaNavegadorCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        script = os.path.join(salida, '_capturas.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(PERSONA, PERSONA)
        sid = self.session.sid
        self.env.cr.flush()

        def correr(etapa):
            self.env.cr.flush()
            # Las peticiones de un navegador de afuera solo se atienden dentro de ``allow_requests`` (Odoo 19).
            with self.allow_requests(all_requests=True):
                resultado = subprocess.run(
                    [shutil.which('node') or 'node', script, self.base_url(), sid, salida, 'Marta Plantilla', etapa],
                    env={**os.environ, 'PW_MODULO': modulo}, capture_output=True, text=True, timeout=600, check=False)
            self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)

        # «antes»: corre sobre el código de antes del botón (otra copia del repositorio) con el piloto encendido;
        # «despues» (por omisión): este código, con la lista abierta.
        self.encender_las_plantillas()
        self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes').write({
            'descripcion': 'Le interesó un producto'})
        correr(os.environ.get('DCASA_CAPTURAS_ETAPA', 'despues'))
        with open(os.path.join(salida, '_listo.json'), 'w', encoding='utf-8') as archivo:
            json.dump({'ok': True}, archivo)
