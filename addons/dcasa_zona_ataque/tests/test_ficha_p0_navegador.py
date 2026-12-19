"""La ficha y la caja del boceto de Hillary (2026-12-19), en el navegador.

* Escritorio: «Tomar» y «Cerrar venta» al frente; «⋯» con Devolver al asistente y Descartar; «Ver más: Datos ·
  Cotizaciones (S… · $… + ITBMS) · Historial»; la caja en una fila de chips con «+» y el botón «Enviar por el QR».
* «Cotización PDF» abre el selector: se elige cuál, se cambia el texto y sale esa; «+ Armar una nueva» abre «Cerrar
  venta» con una cotización en blanco y la que el cliente ya tenía no cambia.
* Palomitas y «Reintentar» en un mensaje que no salió; la persona guarda una respuesta rápida; «✨ Resumen ▾».
* Celular (390 px): «Tomar» y «Cerrar venta» a la vista (nada escondido en «Más»), el chat con alto de verdad, el botón
  redondo ➤ y nada de scroll de lado.

Capturas para Gerencia (a mano): ``DCASA_CAPTURAS_DIR=… TEST_TAGS=/dcasa_zona_ataque:TestCapturasDeLaFicha``.
"""
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.tests import tagged

from .test_pantalla_comun import PERSONA, URL_WORKER, PantallaCase
from .test_pantalla_funciones_navegador import PDF, RENDER

RESUMEN = 'Pidió precio de la cama queen y se le mandó la cotización. Preguntó si hacen entrega.'


class FichaNavegadorCase(PantallaCase):

    def setUp(self):
        super().setUp()
        self.fallas_del_envio = 0   # cuántos envíos seguidos no salen (el Worker «caído»)
        parche = patch(RENDER, return_value=PDF)   # el PDF de la cotización (no hace falta wkhtmltopdf)
        parche.start()
        self.addCleanup(parche.stop)
        self.caso = self.cliente('Augusto Ficha', persona=self.persona, cotizar=True)
        primero = self.la_zona_escribe(self.caso)
        # WhatsApp ya avisó que lo leyó: lleva las palomitas azules.
        self.Mensaje.sudo().browse(primero['mensaje']['id']).write(
            {'estado_canal': 'leido', 'canal_leido_en': fields.Datetime.now()})
        self.el_cliente_contesta(self.caso, 'Ok, ¿cómo pago?', minutos=2)

    def _worker(self, metodo, url, **kw):
        ruta = url.removeprefix(URL_WORKER)
        if ruta == '/odoo/enviar' and self.fallas_del_envio:
            self.fallas_del_envio -= 1
            return respuesta_http({'ok': False, 'error': 'caído'}, 502)
        if ruta == '/odoo/resumir':
            self.llamadas.append((metodo, ruta, kw.get('json')))
            return respuesta_http({'ok': True, 'texto': RESUMEN, 'avisos': []})
        return super()._worker(metodo, url, **kw)

    def orden_de_la_vendedora(self):
        return self.env['sale.order'].search([('partner_id', '=', self.caso.partner_id.id)], order='id', limit=1)


@tagged('post_install', '-at_install')
class TestLaFichaEnLaComputadora(FichaNavegadorCase):

    def test_la_cabeza_ver_mas_y_la_caja_del_boceto(self):
        orden = self.orden_de_la_vendedora()
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Augusto Ficha');
            // Al frente: «Cerrar venta» (azul) y lo demás en «⋯» (siempre en la página, oculto hasta abrirlo).
            const cerrar = document.querySelector('.o_za_ficha_acciones .o_za_funcion_caso[data-funcion=cerrar_venta]');
            if (!visible(cerrar) || !cerrar.classList.contains('o_za_primario')) { throw new Error('Falta «Cerrar venta» al frente'); }
            if (visible(document.querySelector('.o_za_menu_acciones'))) { throw new Error('«⋯» debía empezar cerrado'); }
            document.querySelector('.o_za_mas_acciones').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_acciones')), 'el menú «⋯»');
            const menu = texto(document.querySelector('.o_za_menu_acciones'));
            for (const nombre of ['Devolver al asistente', 'Descartar']) { if (!menu.includes(nombre)) { throw new Error('Falta «' + nombre + '» en «⋯»: ' + menu); } }
            document.querySelector('.o_za_menu_velo').click();
            await esperar(() => !visible(document.querySelector('.o_za_menu_acciones')), 'que se cierre «⋯»');
            // «Ver más: Datos · Cotizaciones (S… · $… + ITBMS) · Historial»
            const vermas = texto(document.querySelector('.o_za_vermas'));
            if (!vermas.includes('Datos') || !vermas.includes('Historial') || !/Cotizaciones \\(S\\d+ · [$][0-9.,]+ \\+ ITBMS\\)/.test(vermas)) { throw new Error('Ver más: ' + vermas); }
            document.querySelector('.o_za_vermas_enlace[data-vista=cotizaciones]').click();
            const vista = await esperar(() => document.querySelector('.o_za_vista[data-vista=cotizaciones]'), 'las cotizaciones');
            if (!texto(vista).includes('__ORDEN__') || !texto(vista).toUpperCase().includes('CAMA DE PRUEBA DE LA PANTALLA')) { throw new Error('Cotizaciones: ' + texto(vista)); }
            document.querySelector('.o_za_vermas_enlace[data-vista=datos]').click();
            await esperar(() => document.querySelector('.o_za_vista[data-vista=datos] .o_za_datos'), 'los datos');
            document.querySelector('.o_za_vista_cerrar').click();
            await esperar(() => !document.querySelector('.o_za_vista'), 'que se cierre');
            // La caja: una fila de chips y el botón que dice por dónde sale.
            const chips = texto(document.querySelector('.o_za_ch_chips'));
            for (const nombre of ['Rápidas', 'Sugerir', 'Cotización PDF', 'Foto', 'Envío']) { if (!chips.includes(nombre)) { throw new Error('Falta «' + nombre + '»: ' + chips); } }
            const tops = new Set([...document.querySelectorAll('.o_za_ch_chips > .o_za_ch_boton')].map((b) => Math.round(b.getBoundingClientRect().top)));
            if (tops.size !== 1) { throw new Error('Los chips no están en una fila'); }
            if (!texto(document.querySelector('.o_za_enviar')).startsWith('Enviar por el QR')) { throw new Error('El botón: ' + texto(document.querySelector('.o_za_enviar'))); }
            // Las palomitas de lo que ya leyó el cliente (como en Conversaciones).
            const leido = document.querySelector('.o_za_chat .o_za_palomitas.o_leido');
            if (!leido || !texto(leido).includes('leído')) { throw new Error('Faltan las palomitas de «leído»'); }
            if (document.querySelector('.o_za_tonos') && visible(document.querySelector('.o_za_tonos'))) { throw new Error('Los tonos viven dentro de «Sugerir»'); }
            // «+»: Adjuntar · Nota interna · Programar
            document.querySelector('.o_za_caja_mas_boton').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_mas_caja')), 'el menú «+»');
            const mas = texto(document.querySelector('.o_za_menu_mas_caja'));
            for (const nombre of ['Adjuntar', 'Nota interna', 'Programar']) { if (!mas.includes(nombre)) { throw new Error('Falta «' + nombre + '» en «+»: ' + mas); } }
            document.querySelector('.o_za_menu_mas_caja .o_za_ch_pestana[data-modo=nota]').click();
            await esperar(() => document.querySelector('.o_za_nota_pastilla') && texto(document.querySelector('.o_za_enviar')).includes('Guardar nota'), 'el modo nota');
            document.querySelector('.o_za_volver_respuesta').click();
            await esperar(() => texto(document.querySelector('.o_za_enviar')).includes('Enviar por el QR'), 'de vuelta a la respuesta');
            // Programar trae los atajos de Conversaciones.
            document.querySelector('.o_za_programar_boton').click();
            await esperar(() => document.querySelector('.o_za_en_una_hora'), 'los atajos');
            document.querySelector('.o_za_manana_8').click();
            await esperar(() => document.querySelector('#o_za_cuando').value.endsWith('T08:00'), 'mañana a las 8');
            sinScrollDeLado('la ficha');
            sinErrores();
        """.replace('__ORDEN__', orden.name))

    def test_cotizacion_pdf_elige_cual_y_armar_una_nueva_no_toca_la_otra(self):
        orden = self.orden_de_la_vendedora()
        antes = len(self.envios_al_worker())
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Augusto Ficha');
            document.querySelector('.o_za_ch_cotizacion').click();
            const panel = await esperar(() => document.querySelector('.o_za_panel_cotizacion .o_za_cot_opcion'), 'el selector');
            if (!texto(panel).includes('__ORDEN__')) { throw new Error('El selector: ' + texto(panel)); }
            const caja = document.querySelector('.o_za_cot_texto');
            if (!caja.value.includes('Aquí tienes tu cotización __ORDEN__')) { throw new Error('El texto de siempre: ' + caja.value); }
            await escribir(caja, 'Te paso otra vez la cotización de la cama.');
            document.querySelector('.o_za_cot_mandar').click();
            await esperar(() => aqui('.o_za_msg_nuestro', 'Te paso otra vez la cotización'), 'la cotización en el chat');
            await esperar(() => !document.querySelector('.o_za_panel_cotizacion'), 'que se cierre el selector');
            // «+ Armar una nueva» abre «Cerrar venta» en blanco.
            document.querySelector('.o_za_ch_cotizacion').click();
            (await esperar(() => document.querySelector('.o_za_cot_nueva'), '«Armar una nueva»')).click();
            await esperar(() => document.querySelector('.o_za_cv .o_za_cv_es_nueva'), 'la cotización nueva');
            const p = await (async () => { const b = document.querySelector('.o_za_cv_busqueda_texto'); await escribir(b, 'cama de prueba'); return esperar(() => document.querySelector('.o_za_cv_producto'), 'el producto'); })();
            p.querySelector('.o_za_cv_agregar_boton').click();
            await esperar(() => document.querySelector('.o_za_cv_linea') && !document.querySelector('.o_za_cv_es_nueva'), 'la nueva con su producto');
            if (!texto(document.querySelector('.o_za_cv_exito')).includes('no cambió')) { throw new Error('Debía decir que la otra no cambió'); }
            if (!document.querySelector('.o_za_cv_elegir_orden')) { throw new Error('Falta el selector de cotización en Cerrar venta'); }
            sinErrores();
        """.replace('__ORDEN__', orden.name), timeout=240)
        enviados = self.envios_al_worker()[antes:]
        self.assertEqual(len(enviados), 1)
        self.assertIn('Te paso otra vez la cotización de la cama.', enviados[0]['texto'])
        self.env.invalidate_all()
        self.assertEqual(orden.state, 'sent')
        self.assertEqual(len(orden.order_line), 1, 'la que el cliente ya tenía no cambió')
        nueva = self.env['sale.order'].search([('dcasa_za_caso_id', '=', self.caso.id), ('id', '!=', orden.id)])
        self.assertEqual((len(nueva), nueva.dcasa_za_armada, nueva.state), (1, True, 'draft'))

    def test_reintentar_lo_que_no_salio_y_guardar_una_rapida(self):
        self.fallas_del_envio = 1
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Augusto Ficha');
            await escribir(document.querySelector('#o_za_texto'), 'Este no sale a la primera.');
            document.querySelector('.o_za_enviar').click();
            const boton = await esperar(() => document.querySelector('.o_za_chat .o_za_reintentar'), '«Reintentar»');
            boton.click();
            await esperar(() => texto(document.querySelector('.o_za_exito')).includes('salió') && !document.querySelector('.o_za_chat .o_za_reintentar'), 'que salga al reintentar');
            // La persona guarda lo escrito como respuesta rápida (los mismos poderes que Gerencia).
            await escribir(document.querySelector('#o_za_texto'), 'Puedes pagar por Yappy a @DCASAPTY.');
            document.querySelector('.o_za_ch_rapidas').click();
            (await esperar(() => document.querySelector('.o_za_ch_guardar .o_za_ch_enlace'), '«Guardar lo escrito»')).click();
            await escribir(await esperar(() => document.querySelector('#o_za_ch_atajo'), 'el campo del atajo'), '/yappy');
            document.querySelector('.o_za_ch_guardar_form button[type=submit]').click();
            await esperar(() => !document.querySelector('.o_za_ch_guardar_form'), 'que se guarde');
            sinErrores();
        """)
        self.assertTrue(self.env['dcasa.respuesta.rapida'].sudo().search([('atajo', '=', '/yappy')]))

    def test_el_resumen_se_despliega_y_se_actualiza(self):
        self.ajustes.resumen_ia_activo = True
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Augusto Ficha');
            const boton = await esperar(() => document.querySelector('.o_za_resumen_boton'), '«Resumen»');
            boton.click();
            const caja = await esperar(() => document.querySelector('.o_za_resumen_texto'), 'el resumen');
            if (!texto(caja).includes('Pidió precio de la cama queen')) { throw new Error('El resumen: ' + texto(caja)); }
            if (!texto(document.querySelector('.o_za_resumen_caja')).includes('Resumen de la conversación')) { throw new Error('Falta el título'); }
            document.querySelector('.o_za_resumen_actualizar').click();
            await esperar(() => !document.querySelector('.o_za_resumen_caja .fa-spin'), 'que termine de actualizar');
            sinErrores();
        """)
        self.assertEqual(len([r for _m, r, _j in self.llamadas if r == '/odoo/resumir']), 2, 'abrir y «Actualizar»')

    def test_sin_el_resumen_encendido_no_sale_el_boton(self):
        self.ajustes.resumen_ia_activo = False
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Augusto Ficha');
            await pausa(400);
            if (document.querySelector('.o_za_resumen_boton')) { throw new Error('Con el resumen apagado no va el botón'); }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestLaFichaEnElCelular(FichaNavegadorCase):

    def setUp(self):
        super().setUp()
        self.browser_size = '390x844'
        self.touch_enabled = True

    def test_tomar_y_cerrar_venta_a_la_vista_y_el_chat_con_alto(self):
        self.soltar(self.caso)
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Augusto Ficha');
            for (const sel of ['.o_za_tomar', '.o_za_ficha_acciones .o_za_funcion_caso[data-funcion=cerrar_venta]', '.o_za_mas_acciones']) {
                const b = document.querySelector(sel);
                if (!visible(b)) { throw new Error('No se ve ' + sel); }
                const r = b.getBoundingClientRect();
                if (r.height < 43.5 || r.right > window.innerWidth + 1 || r.bottom > window.innerHeight) { throw new Error('Tocable chico o fuera: ' + sel + ' ' + JSON.stringify([r.top, r.bottom, r.height, r.right, window.innerHeight])); }
            }
            if (document.querySelector('.o_za_mas_boton')) { throw new Error('Ya no hay hoja de «Más»'); }
            const chat = document.querySelector('.o_za_detalle_cuerpo').getBoundingClientRect().height;
            if (chat < 300) { throw new Error('El chat quedó chico: ' + chat + ' px'); }
            const enviar = document.querySelector('.o_za_enviar').getBoundingClientRect();
            if (enviar.width > 60 || enviar.bottom > window.innerHeight + 1) { throw new Error('El botón ➤ es redondo y se ve'); }
            if (texto(document.querySelector('.o_za_sale_por')) !== 'Sale por el QR') { throw new Error('Falta «Sale por…»'); }
            sinScrollDeLado('la ficha en el celular');
            // «Tomar» desde arriba, en un toque.
            document.querySelector('.o_za_tomar').click();
            await esperar(() => texto(document.querySelector('.o_za_turno_texto')).includes('Lo tienes tú'), 'que sea suyo');
            // «⋯» y «+» caben en la pantalla.
            document.querySelector('.o_za_mas_acciones').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_acciones')), '«⋯»');
            const m = document.querySelector('.o_za_menu_acciones').getBoundingClientRect();
            if (m.left < 0 || m.right > window.innerWidth + 1) { throw new Error('«⋯» se sale'); }
            document.querySelector('.o_za_menu_velo').click();
            document.querySelector('.o_za_caja_mas_boton').click();
            await esperar(() => visible(document.querySelector('.o_za_menu_mas_caja')), '«+»');
            const c = document.querySelector('.o_za_menu_mas_caja').getBoundingClientRect();
            if (c.left < 0 || c.right > window.innerWidth + 1 || c.top < 0) { throw new Error('«+» se sale'); }
            sinScrollDeLado('los menús');
            sinErrores();
        """)


CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    for (const [nombre, ancho, alto, movil] of [['escritorio', 1440, 900, false], ['telefono', 390, 844, true]]) {
        const ctx = await navegador.newContext({ viewport: { width: ancho, height: alto }, deviceScaleFactor: 2, isMobile: movil, hasTouch: movil });
        await ctx.addCookies([{ name: 'session_id', value: sid, url: base }]);
        const pagina = await ctx.newPage();
        await pagina.goto(base + '/odoo/zona-de-ataque', { waitUntil: 'domcontentloaded', timeout: 120000 });
        await pagina.waitForSelector('.o_za_tarjeta', { timeout: 60000 });
        await pagina.waitForTimeout(1500);
        await pagina.locator('.o_za_tarjeta', { hasText: 'Augusto Ficha' }).first().evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_detalle .o_za_ch_chips', { timeout: 60000 });
        await pagina.mouse.move(ancho - 40, alto / 2);
        await pagina.waitForTimeout(900);
        await pagina.screenshot({ path: `${salida}/zona_p0_detalle_${nombre}.png` });
        await pagina.locator('.o_za_resumen_boton').evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_resumen_texto', { timeout: 30000 });
        await pagina.waitForTimeout(500);
        await pagina.screenshot({ path: `${salida}/zona_p0_detalle_${nombre}_resumen.png` });
        await pagina.locator('.o_za_resumen_boton').evaluate((el) => el.click());
        await pagina.locator('.o_za_mas_acciones').evaluate((el) => el.click());
        await pagina.waitForTimeout(400);
        await pagina.screenshot({ path: `${salida}/zona_p0_detalle_${nombre}_menu.png` });
        await pagina.locator('.o_za_mas_acciones').evaluate((el) => el.click());
        await pagina.locator('.o_za_ch_cotizacion').evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_panel_cotizacion .o_za_cot_opcion', { timeout: 30000 });
        await pagina.waitForTimeout(500);
        await pagina.screenshot({ path: `${salida}/zona_p0_detalle_${nombre}_cotizacion.png` });
        await ctx.close();
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@tagged('post_install', '-at_install')
class TestCapturasDeLaFicha(FichaNavegadorCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        self.ajustes.resumen_ia_activo = True
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        script = os.path.join(salida, '_capturas_ficha.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(PERSONA, PERSONA)
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            resultado = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, salida],
                env={**os.environ, 'PW_MODULO': modulo}, capture_output=True, text=True, timeout=600, check=False)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
