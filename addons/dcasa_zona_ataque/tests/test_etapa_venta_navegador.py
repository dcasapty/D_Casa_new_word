"""La etiqueta de venta en la pantalla de la Zona, en un navegador de verdad (2026-12-20): la etiqueta de la cabecera del chat la pone con un toque, la
tarjeta la muestra de color («A punto de pagar» con su distintivo) y «Más filtros» filtra por ella. Con la captura de
las dos pantallas para Gerencia (a mano: ``DCASA_CAPTURAS_DIR=… TEST_TAGS=/dcasa_zona_ataque:TestCapturasEtiquetas``).
"""
import os
import shutil
import subprocess
import unittest

from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.tests import tagged

from .test_pantalla_comun import PERSONA, PantallaCase


class EtiquetaNavegadorCase(PantallaCase):

    def setUp(self):
        super().setUp()
        self.caso = self.cliente('Rosa Etiqueta', persona=self.persona, cotizar=True)
        self.otro = self.cliente('Tomás Pensativo', persona=self.persona)
        self.otro.sudo()._za_etapa_venta_poner(EV.PENSATIVO, usuario=self.persona)


@tagged('post_install', '-at_install')
class TestEtiquetaEnLaZona(EtiquetaNavegadorCase):

    def test_el_menu_la_tarjeta_y_el_filtro(self):
        self.navegador("""
            await esperar(() => tarjetas().length === 2, 'las dos tarjetas');
            if (!de('Tomás Pensativo').querySelector('.o_dcev_chip[data-etapa=pensativo]')) { throw new Error('falta la etiqueta en la tarjeta'); }
            await abrir('Rosa Etiqueta');
            // La etiqueta vive en la cabecera del chat (2026-12-20): un toque abre sus opciones y otro la pone.
            document.querySelector('.o_za_etiqueta_boton').click();
            const opcion = await esperar(() => document.querySelector('.o_za_etiqueta_menu .o_dcev_opcion[data-etapa=a_punto_de_pagar]'), 'las etiquetas de la cabecera');
            opcion.click();
            await esperar(() => texto(document.querySelector('.o_za_etiqueta_boton')).includes('A punto de pagar'), 'la etiqueta en la cabecera');
            await esperar(() => de('Rosa Etiqueta') && de('Rosa Etiqueta').querySelector('.o_dcev_chip.o_dcev_prioridad'), 'el distintivo de «A punto de pagar» en la tarjeta', 30000);
            await abrirMasFiltros();
            const chip = await esperar(() => document.querySelector('.o_za_chip_etapa[data-etapa=pensativo]'), 'el filtro de etiquetas');
            chip.click();
            await esperar(() => tarjetas().length === 1 && de('Tomás Pensativo'), 'solo el pensativo');
            await esperar(() => document.querySelector('.o_za_chip_etapa[data-etapa=pensativo]'), 'el menú abierto');
            document.querySelector('.o_za_chip_etapa[data-etapa=pensativo]').click();
            await esperar(() => tarjetas().length === 2, 'los dos otra vez');
            sinErrores();
        """)
        self.caso.invalidate_recordset()
        self.assertEqual(self.caso.etapa_venta, EV.A_PUNTO_DE_PAGAR)
        self.assertEqual(self.caso.sudo().conversacion_oficial_id.etapa_venta, EV.A_PUNTO_DE_PAGAR)


CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, sidVendedora, salida] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    for (const [nombre, ancho, alto, movil] of [['escritorio', 1440, 900, false], ['telefono', 390, 844, true]]) {
        // La Zona: la cola con sus etiquetas, «⋯» con el menú y «Más filtros».
        let ctx = await navegador.newContext({ viewport: { width: ancho, height: alto }, deviceScaleFactor: 2, isMobile: movil, hasTouch: movil });
        await ctx.addCookies([{ name: 'session_id', value: sid, url: base }]);
        let pagina = await ctx.newPage();
        await pagina.goto(base + '/odoo/zona-de-ataque', { waitUntil: 'domcontentloaded', timeout: 120000 });
        await pagina.waitForSelector('.o_za_tarjeta .o_dcev_chip', { timeout: 60000 });
        await pagina.mouse.move(ancho - 40, alto / 2);
        await pagina.waitForTimeout(1200);
        await pagina.screenshot({ path: `${salida}/etiquetas_venta_zona_cola_${nombre}.png` });
        await pagina.locator('.o_za_chip_mas').evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_chip_etapa', { timeout: 30000 });
        await pagina.waitForTimeout(400);
        await pagina.screenshot({ path: `${salida}/etiquetas_venta_zona_filtros_${nombre}.png` });
        await pagina.locator('.o_za_chip_mas').evaluate((el) => el.click());
        await pagina.locator('.o_za_tarjeta', { hasText: 'Rosa Etiqueta' }).first().evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_detalle .o_za_etiqueta_boton', { timeout: 60000 });
        await pagina.waitForTimeout(800);
        await pagina.locator('.o_za_etiqueta_boton').evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_etiqueta_menu .o_dcev_opcion', { timeout: 30000 });
        await pagina.waitForTimeout(400);
        await pagina.screenshot({ path: `${salida}/etiquetas_venta_zona_menu_${nombre}.png` });
        await ctx.close();
        // Conversaciones (la vendedora): la fila con su etiqueta y «En la Zona · persona», el filtro y la ficha.
        ctx = await navegador.newContext({ viewport: { width: ancho, height: alto }, deviceScaleFactor: 2, isMobile: movil, hasTouch: movil });
        await ctx.addCookies([{ name: 'session_id', value: sidVendedora, url: base }]);
        pagina = await ctx.newPage();
        await pagina.goto(base + '/odoo/action-dcasa_conversaciones.accion_conversaciones', { waitUntil: 'domcontentloaded', timeout: 120000 });
        await pagina.waitForSelector('.o_dcj_fila .o_dcev_chip', { timeout: 60000 });
        await pagina.mouse.move(ancho - 40, alto / 2);
        await pagina.waitForTimeout(1200);
        await pagina.locator('.o_dcj_chip', { hasText: 'Más filtros' }).first().evaluate((el) => el.click());
        await pagina.waitForSelector('.o_dcev_filtro', { timeout: 30000 });
        await pagina.waitForTimeout(400);
        await pagina.screenshot({ path: `${salida}/etiquetas_venta_conversaciones_lista_${nombre}.png` });
        await pagina.locator('.o_dcj_fila', { hasText: 'Libre Etiqueta' }).first().evaluate((el) => el.click());
        await pagina.waitForTimeout(1200);
        const boton = pagina.locator('.o_dcj_boton_ficha');
        if (await boton.count()) {
            if ((await boton.first().getAttribute('aria-expanded')) !== 'true') { await boton.first().evaluate((el) => el.click()); }
        }
        await pagina.waitForSelector('.o_dcj_ficha .o_dcev_opcion', { timeout: 30000 });
        await pagina.locator('.o_dcj_ficha .o_dcj_ficha_etapa').first().evaluate((el) => el.scrollIntoView({ block: 'center' }));
        await pagina.waitForTimeout(600);
        await pagina.screenshot({ path: `${salida}/etiquetas_venta_conversaciones_ficha_${nombre}.png` });
        await ctx.close();
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@tagged('post_install', '-at_install')
class TestCapturasEtiquetas(EtiquetaNavegadorCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        # La vendedora ve el oficial de Rosa (en la Zona) y un cliente libre suyo, con etiquetas.
        self.caso.sudo()._za_etapa_venta_poner(EV.A_PUNTO_DE_PAGAR, usuario=self.persona)
        libre = self.Conversacion.create({'canal': 'whatsapp_cloud', 'id_externo': '50769990001', 'estado': 'humano',
                                          'partner_id': self.env['res.partner'].create({'name': 'Libre Etiqueta'}).id})
        self.Conversacion._registrar_mensaje(self.datos('Hola, ¿tienen el sofá gris?', 'whatsapp_cloud', libre.id_externo,
                                                        'cliente', libre.create_date))
        libre.sudo().write({'asignada_a': self.vendedora.id})
        libre.sudo()._etapa_venta_poner(EV.ESPERA_ENVIO, auto=True)
        self.env['ir.config_parameter'].sudo().set_param('dcasa_conversaciones.abrir_en_mias', 'no')
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        script = os.path.join(salida, '_capturas_etiquetas.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(PERSONA, PERSONA)
        sid = self.session.sid
        self.session = None   # sin borrar la sesión de la persona: el navegador usa las dos
        self.authenticate(self.vendedora.login, self.vendedora.login)
        sid_vendedora = self.session.sid
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            resultado = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), sid, sid_vendedora, salida],
                env={**os.environ, 'PW_MODULO': modulo}, capture_output=True, text=True, timeout=900, check=False)
        os.remove(script)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
