# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""La lista y la ficha aprobadas el 2026-12-22, en un navegador de verdad: el último mensaje de quien sea, la negrita y el
número de lo no leído (que se van al abrirlo), quién atiende, y la ficha en tarjetas con lo demás dentro de «Historial».
Con las capturas (a mano: ``DCASA_CAPTURAS_DIR=… TEST_TAGS=/dcasa_zona_ataque:TestCapturasListaYFicha``)."""
import os
import shutil
import subprocess
import unittest

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.tests import tagged

from .test_pantalla_comun import PERSONA, PantallaCase


class ListaYFichaCase(PantallaCase):

    def sembrar(self):
        self.persona.name = 'Hillary Muestra'
        self.beto = self.cliente('Beto Castro', cotizar=True, persona=self.persona)
        self.la_zona_escribe(self.beto)
        self.el_cliente_contesta(self.beto, 'Hola, me interesa la cama queen', minutos=4)
        self.el_cliente_contesta(self.beto, '¿Entregan en Chorrera?', minutos=2)
        self.rosa = self.cliente('Rosa Méndez', cotizar=True, persona=self.persona)
        self.la_zona_escribe(self.rosa)
        self.el_cliente_contesta(self.rosa, 'Sí, quiero verla', minutos=20)
        self.la_zona_escribe(self.rosa, 'Claro, te la aparto con el abono')
        self.rosa.sudo()._za_etapa_venta_poner(EV.A_PUNTO_DE_PAGAR, usuario=self.persona)
        self.ana = self.cliente('Ana Solís', temperatura=CRM.TIBIO, horas=30)
        self.Conversacion._registrar_mensaje(self.datos(
            'La cama queen viene con base', 'whatsapp_cloud', self.ana.sudo().conversacion_oficial_id.id_externo, 'bot',
            self.ana.sudo().conversacion_oficial_id.ultimo_mensaje_cliente))


@tagged('post_install', '-at_install')
class TestLaListaYLaFichaEnElNavegador(ListaYFichaCase):

    def test_la_lista_dice_el_ultimo_mensaje_lo_no_leido_y_quien_atiende(self):
        self.sembrar()
        self.navegador("""
            await esperar(() => tarjetas().length === 3 && !document.querySelector('.o_za_chip.o_activa'), 'los tres, sin filtros');
            const ultimo = (t) => texto(t.querySelector('.o_za_ultimo'));
            const quien = (t) => texto(t.querySelector('.o_za_atiende_nombre'));
            const peso = (t) => Number(getComputedStyle(t.querySelector('.o_za_ultimo')).fontWeight);
            const beto = de('Beto Castro');
            if (ultimo(beto) !== '¿Entregan en Chorrera?' || peso(beto) < 700) { throw new Error('Beto: ' + ultimo(beto) + ' ' + peso(beto)); }
            if (texto(beto.querySelector('.o_za_sin_leer [aria-hidden]')) !== '2') { throw new Error('Beto tiene 2 sin leer'); }
            if (quien(beto) !== 'Hillary Muestra' || !beto.querySelector('.o_za_atiende.o_persona')) { throw new Error('Atiende a Beto: ' + quien(beto)); }
            const rosa = de('Rosa Méndez');
            if (ultimo(rosa) !== 'Tú: Claro, te la aparto con el abono' || peso(rosa) >= 700 || rosa.querySelector('.o_za_sin_leer')) { throw new Error('Rosa: ' + ultimo(rosa)); }
            if (!rosa.querySelector('.o_dcev_chip.o_dcev_prioridad')) { throw new Error('Falta «A punto de pagar»'); }
            const ana = de('Ana Solís');
            if (ultimo(ana) !== 'Asistente: La cama queen viene con base' || quien(ana) !== 'Asistente' || !ana.querySelector('.o_za_atiende.o_asistente')) { throw new Error('Ana: ' + ultimo(ana) + ' / ' + quien(ana)); }
            // Ningún renglón se sale de la tarjeta
            for (const t of tarjetas()) { if (t.scrollWidth > t.clientWidth + 1) { throw new Error('Se sale: ' + texto(t)); } }
            // Al abrirlo queda leído: se van la negrita y el número, pero sigue arriba esperando respuesta
            await abrir('Beto Castro');
            await esperar(() => !de('Beto Castro').querySelector('.o_za_sin_leer') && peso(de('Beto Castro')) < 700, 'que quede leído');
            await za().refrescar();
            await pausa(400);
            if (de('Beto Castro').querySelector('.o_za_sin_leer') || !de('Beto Castro').classList.contains('o_contesto')) { throw new Error('Leído y todavía esperando'); }
            // Lo que se escribe pasa a ser el último mensaje de la tarjeta, sin esperar al reloj
            await escribir(document.querySelector('#o_za_texto'), 'Sí, entregamos en La Chorrera.');
            document.querySelector('.o_za_enviar').click();
            await esperar(() => ultimo(de('Beto Castro')) === 'Tú: Sí, entregamos en La Chorrera.', '«Tú: …» en la tarjeta');
            sinErrores();
        """)

    def test_la_ficha_en_tarjetas_con_lo_demas_dentro_de_historial(self):
        self.sembrar()
        self.navegador("""
            await abrir('Rosa Méndez');
            document.querySelector('.o_za_ficha_datos').click();
            const ficha = await esperar(() => document.querySelector('.o_za_lado_ficha'), 'la ficha');
            const vistas = [...ficha.querySelectorAll(':scope > [data-vista]')].map((v) => v.dataset.vista).join();
            if (vistas !== 'contacto,atiende,etiqueta,cotizaciones,historial') { throw new Error('Las tarjetas: ' + vistas); }
            const de_ = (v) => ficha.querySelector('[data-vista=' + v + ']');
            if (!texto(de_('contacto')).includes('Rosa Méndez') || !texto(de_('contacto')).includes('+507') || !visible(ficha.querySelector('.o_za_abrir_contacto'))) { throw new Error('Contacto: ' + texto(de_('contacto'))); }
            // «Historial» nace cerrado: nada de adentro a la vista, y adentro está TODO lo de antes
            const historial = de_('historial');
            const seVe = (sel) => ficha.querySelector(sel).checkVisibility();   // (lo de un <details> cerrado mide, pero no se pinta)
            if (historial.open || seVe('.o_za_datos')) { throw new Error('«Historial» debía nacer cerrado'); }
            historial.querySelector('summary').click();
            await esperar(() => seVe('.o_za_datos'), 'que se abra «Historial»');
            for (const dato of ['Por qué cayó aquí', 'Cotizado', 'Temperatura', 'Firma', 'Turno', 'Por el QR', 'Cómo llegó', 'Vendedora de origen', 'Puntuación en la cola', 'Descuento que puedes ofrecer', 'Su recorrido', 'Cómo va', 'Lo que ha pasado']) {
                if (!texto(historial).includes(dato)) { throw new Error('En «Historial» falta «' + dato + '»: ' + texto(historial)); }
            }
            // La etiqueta se cambia aquí mismo
            if (!texto(de_('etiqueta')).includes('A punto de pagar')) { throw new Error('Etiqueta: ' + texto(de_('etiqueta'))); }
            ficha.querySelector('.o_za_cambiar_etiqueta').click();
            (await esperar(() => ficha.querySelector('.o_dcev_opcion[data-etapa=pensativo]'), 'las etiquetas')).click();
            await esperar(() => texto(de_('etiqueta')).includes('Pensativo') && !ficha.querySelector('.o_dcev_opcion'), 'la etiqueta nueva');
            // «Atiende»: elegir el asistente pide la nota de siempre; después dice «Asistente» y se puede volver a tomar
            const elegir = () => ficha.querySelector('#o_za_atiende');
            const cambiar = (v) => { elegir().value = v; elegir().dispatchEvent(new Event('change', { bubbles: true })); };
            if (elegir().selectedOptions[0].textContent !== 'Hillary Muestra') { throw new Error('Atiende: ' + elegir().selectedOptions[0].textContent); }
            cambiar('asistente');
            (await esperar(() => document.querySelector('.o_za_confirmar_devolver'), 'la nota para el asistente')).click();
            await esperar(() => elegir().selectedOptions[0].textContent === 'Asistente' && !elegir().disabled, 'que atienda el asistente');
            await esperar(() => texto(de('Rosa Méndez').querySelector('.o_za_atiende_nombre')) === 'Asistente', 'la tarjeta también');
            cambiar('yo');
            await esperar(() => elegir().selectedOptions[0].textContent === 'Hillary Muestra', 'que atienda Hillary');
            // «Cerrar venta» y «⋯» siguen
            if (!visible(document.querySelector('[data-funcion=cerrar_venta]')) || !visible(document.querySelector('.o_za_mas_acciones'))) { throw new Error('Faltan «Cerrar venta» o «⋯»'); }
            ficha.querySelector('.o_za_abrir_contacto').click();
            await esperar(() => document.querySelector('.o_form_view') && document.body.textContent.includes('Rosa Méndez'), 'la ficha del contacto');
            sinErrores();
        """)


CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    for (const [nombre, ancho, alto, movil, oscuro] of [['escritorio_claro', 1440, 900, false, false], ['escritorio_oscuro', 1440, 900, false, true], ['telefono', 390, 844, true, false], ['telefono_oscuro', 390, 844, true, true]]) {
        const ctx = await navegador.newContext({ viewport: { width: ancho, height: alto }, deviceScaleFactor: 2, isMobile: movil, hasTouch: movil });
        await ctx.addCookies([{ name: 'session_id', value: sid, url: base }, ...(oscuro ? [{ name: 'color_scheme', value: 'dark', url: base }] : [])]);
        const pagina = await ctx.newPage();
        await pagina.goto(base + '/odoo/zona-de-ataque', { waitUntil: 'domcontentloaded', timeout: 120000 });
        await pagina.waitForSelector('.o_za_tarjeta .o_za_atiende', { timeout: 60000 });
        await pagina.mouse.move(ancho - 40, alto / 2);
        await pagina.waitForTimeout(1200);
        if (movil) { await pagina.screenshot({ path: `${salida}/zona_lista_ficha_lista_${nombre}.png` }); }
        await pagina.locator('.o_za_tarjeta', { hasText: 'Rosa Méndez' }).first().evaluate((el) => el.click());
        await pagina.waitForSelector('.o_za_detalle .o_za_ficha_datos', { timeout: 60000 });
        await pagina.waitForTimeout(800);
        await pagina.locator('.o_za_ficha_datos').evaluate((el) => el.getAttribute('aria-expanded') === 'true' || el.click());
        await pagina.waitForSelector('.o_za_lado_ficha', { timeout: 30000 });
        if (!movil && await pagina.locator('.o_lista_compacta .o_za_lista_alternar').count()) { await pagina.locator('.o_za_lista_alternar').evaluate((el) => el.click()); }
        await pagina.waitForTimeout(700);
        await pagina.screenshot({ path: `${salida}/zona_lista_ficha_${movil ? 'ficha_' : ''}${nombre}.png` });
        await pagina.locator('.o_za_ficha_historial > summary').evaluate((el) => { el.click(); el.style.scrollMarginTop = '70px'; el.scrollIntoView({ block: 'start' }); });
        await pagina.waitForTimeout(500);
        await pagina.screenshot({ path: `${salida}/zona_lista_ficha_historial_${nombre}.png` });
        await ctx.close();
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


@tagged('post_install', '-at_install')
class TestCapturasListaYFicha(ListaYFichaCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        self.sembrar()
        script = os.path.join(salida, '_capturas_lista_ficha.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(PERSONA, PERSONA)
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            resultado = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, salida],
                env={**os.environ, 'PW_MODULO': os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')},
                capture_output=True, text=True, timeout=900, check=False)
        os.remove(script)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
