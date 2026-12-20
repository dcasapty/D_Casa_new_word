"""La caja de escribir de la Zona con las herramientas de Conversaciones y «🚚 Envío», en Chromium de verdad (2026-12-18).

* «/» en la caja abre las respuestas rápidas (las mismas de Conversaciones) y elegir una la pone en la caja.
* «Citar» un mensaje del cliente lo deja arriba de la caja y sale con el mensaje.
* Soltar un archivo sobre el chat lo adjunta y sale con «Enviar».
* «Nota interna» no sale al cliente.
* «🚚 Envío» abre la calculadora al lado; el precio lo da el servidor y «Mandar el precio al cliente» lo manda.

``test_capturas``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node: deja
``zona_caja_herramientas.png`` y ``zona_caja_envio.png`` (1440 × 900, escala 2) para la dueña (no corre en el CI)."""
import os
import shutil
import subprocess
import unittest

from odoo.addons.dcasa_envios.tests.common import importar
from odoo.tests import new_test_user, tagged

from .test_pantalla_comun import PERSONA, PantallaCase

CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida, casoNombre] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    const ctx = await navegador.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
    await ctx.addCookies([{ name: 'session_id', value: sid, url: base }]);
    const pagina = await ctx.newPage();
    await pagina.goto(base + '/odoo/zona-de-ataque', { waitUntil: 'domcontentloaded', timeout: 120000 });
    await pagina.waitForSelector('.o_za_tarjeta', { timeout: 60000 });
    await pagina.waitForTimeout(1200);
    await pagina.locator('.o_za_tarjeta', { hasText: casoNombre }).first().evaluate((el) => el.click());
    await pagina.waitForSelector('.o_za_detalle .o_za_ch_barra', { timeout: 60000 });
    await pagina.mouse.move(1400, 450);
    // La caja: un mensaje del cliente citado y la lista de respuestas rápidas con «/».
    await pagina.locator('.o_za_citar').last().evaluate((el) => el.click());
    await pagina.locator('#o_za_texto').fill('/');
    await pagina.waitForSelector('.o_za_ch_lista_rapidas .o_za_ch_opcion', { timeout: 30000 });
    await pagina.waitForTimeout(600);
    await pagina.screenshot({ path: `${salida}/zona_caja_herramientas.png` });
    await pagina.locator('#o_za_texto').fill('');
    // «🚚 Envío»: buscar el lugar y ver el precio con el texto para el cliente.
    await pagina.locator('.o_za_ch_envio').evaluate((el) => el.click());
    await pagina.waitForSelector('.o_za_panel_envio .o_za_envio_q', { timeout: 30000 });
    await pagina.locator('.o_za_envio_q').fill('costa inventada');
    await pagina.waitForSelector('.o_za_lugar', { timeout: 30000 });
    await pagina.locator('.o_za_lugar').first().evaluate((el) => el.click());
    await pagina.waitForSelector('.o_za_envio_total', { timeout: 30000 });
    await pagina.waitForTimeout(600);
    await pagina.screenshot({ path: `${salida}/zona_caja_envio.png` });
    await ctx.close();
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class CajaNavegadorCase(PantallaCase):

    def setUp(self):
        super().setUp()
        gerencia = new_test_user(self.env, login='za_ui_envios', name='Gerencia Envíos',
                                 groups='base.group_user,dcasa_base.group_gerencia')
        importar(self.env, gerencia)
        self.env['dcasa.envio.tarifa'].search([], limit=1).with_user(gerencia).action_aprobar()
        self.caso = self.cliente('Lucía Caja', persona=self.persona, cotizar=True)
        self.la_zona_escribe(self.caso)
        self.el_cliente_contesta(self.caso, '¿Me la mandan a Costa Inventada?', minutos=2)
        self.chat = self.caso.sudo().conversacion_id


@tagged('post_install', '-at_install')
class TestLaCajaEnElNavegador(CajaNavegadorCase):

    def test_rapidas_citar_adjuntar_nota_y_envio(self):
        antes = len(self.envios_al_worker())
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Lucía Caja');
            const barra = await esperar(() => document.querySelector('.o_za_ch_barra'), 'la barra de herramientas');
            for (const nombre of ['Rápidas', 'Foto', 'Cotización PDF', 'Envío']) {
                if (!texto(barra).includes(nombre)) { throw new Error('Falta «' + nombre + '» en la caja: ' + texto(barra)); }
            }
            // «Adjuntar» vive en el «+» de la caja (boceto de Hillary, 2026-12-19).
            if (!texto(document.querySelector('.o_za_menu_mas_caja .o_za_ch_adjuntar')).includes('Adjuntar')) { throw new Error('Falta «Adjuntar» en «+»'); }
            const caja = document.querySelector('#o_za_texto');
            // «/» abre las respuestas rápidas (las de Conversaciones) y elegir una la pone en la caja.
            await escribir(caja, '/hor');
            const horario = await esperar(() => document.querySelector('.o_za_ch_opcion[data-atajo="/horario"]'), 'la rápida /horario');
            horario.click();
            await esperar(() => caja.value && !caja.value.startsWith('/'), 'el texto de la rápida en la caja');
            if (document.querySelector('.o_za_ch_lista_rapidas')) { throw new Error('La lista debía cerrarse'); }
            await escribir(caja, '');
            // «Citar» el mensaje del cliente y responder.
            document.querySelector('.o_za_chat .o_za_citar').click();
            await esperar(() => document.querySelector('.o_za_ch_cita'), 'la cita arriba de la caja');
            await escribir(caja, 'Sí, te la llevamos. Ya te digo cuánto sale.');
            document.querySelector('.o_za_enviar').click();
            await esperar(() => !document.querySelector('.o_za_ch_cita') && caja.value === '', 'que salga con la cita');
            // Soltar un archivo sobre el chat lo adjunta.
            const datos = new DataTransfer();
            datos.items.add(new File([new Uint8Array([37, 80, 68, 70, 45, 49, 46, 52, 10, 37, 37, 69, 79, 70])], 'medidas.pdf', { type: 'application/pdf' }));
            const zona = document.querySelector('.o_za_detalle_principal');
            zona.dispatchEvent(new DragEvent('dragover', { dataTransfer: datos, bubbles: true, cancelable: true }));
            zona.dispatchEvent(new DragEvent('drop', { dataTransfer: datos, bubbles: true, cancelable: true }));
            await esperar(() => document.querySelector('.o_za_ch_adjunto.o_listo'), 'el archivo subido');
            await escribir(caja, 'Te mando las medidas.');
            document.querySelector('.o_za_enviar').click();
            await esperar(() => !document.querySelector('.o_za_ch_adjunto') && caja.value === '', 'que salga el archivo');
            // Nota interna: el cliente no la ve.
            document.querySelector('.o_za_ch_pestana[data-modo=nota]').click();
            await esperar(() => texto(document.querySelector('.o_za_enviar')).includes('Guardar nota'), '«Guardar nota»');
            if (document.querySelector('.o_za_ch_barra')) { throw new Error('En una nota no van las herramientas para el cliente'); }
            await escribir(caja, 'Prefiere que la llamen en la tarde.');
            document.querySelector('.o_za_enviar').click();
            await esperar(() => aqui('.o_za_msg_nota', 'Prefiere que la llamen'), 'la nota en el chat');
            document.querySelector('.o_za_ch_pestana[data-modo=respuesta]').click();
            // «🚚 Envío»: la calculadora al lado, el precio del servidor y «Mandar el precio al cliente».
            (await esperar(() => document.querySelector('.o_za_ch_envio'), 'el botón Envío')).click();
            const q = await esperar(() => document.querySelector('.o_za_panel_envio .o_za_envio_q'), 'el buscador de lugares');
            await escribir(q, 'costa inventada');
            (await esperar(() => document.querySelector('.o_za_lugar'), 'el lugar')).click();
            const total = await esperar(() => document.querySelector('.o_za_envio_total'), 'el precio');
            if (!/[$][0-9]/.test(texto(total))) { throw new Error('El precio: ' + texto(total)); }
            const lleva = texto(document.querySelector('.o_za_envio_texto'));
            if (!lleva.startsWith('El envío a Costa Inventada')) { throw new Error('El texto para el cliente: ' + lleva); }
            document.querySelector('.o_za_mandar_envio').click();
            await esperar(() => aqui('.o_za_msg_nuestro', 'El envío a Costa Inventada'), 'el precio en el chat');
            sinScrollDeLado('la caja con el envío');
            sinErrores();
        """)
        mensajes = self.Mensaje.sudo().search([('conversacion_id', '=', self.chat.id)], order='id')
        citado = mensajes.filtered(lambda m: m.texto and m.texto.startswith('Sí, te la llevamos'))
        self.assertEqual(citado.cita_id.texto, '¿Me la mandan a Costa Inventada?')
        con_archivo = mensajes.filtered(lambda m: m.adjunto_ids)
        self.assertEqual(con_archivo.adjunto_ids.mapped('name'), ['medidas.pdf'])
        nota = mensajes.filtered(lambda m: m.tipo == 'nota')
        self.assertEqual(nota.texto, 'Prefiere que la llamen en la tarde.')
        enviados = self.envios_al_worker()[antes:]
        self.assertEqual(len(enviados), 3, 'la cita, el archivo y el envío; la nota no sale')
        self.assertFalse(any('Prefiere que la llamen' in (e.get('texto') or '') for e in enviados))


@tagged('post_install', '-at_install')
class TestCapturasDeLaCaja(CajaNavegadorCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        script = os.path.join(salida, '_capturas_caja.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(PERSONA, PERSONA)
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            resultado = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, salida, 'Lucía Caja'],
                env={**os.environ, 'PW_MODULO': modulo}, capture_output=True, text=True, timeout=600, check=False)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
