# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""La línea del pedido (Pago → Bodega → Chofer y cómo se entrega) y «Mandar a Caja», en Chromium de verdad, en la Zona y en
Conversaciones (2026-12-22, diseños 1, 2, 5 y 7). Datos inventados.

``TestCapturasDeLaLinea``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node; deja ``linea_pedido_*.png`` a
escala 2: con la ficha abierta, de día, de noche, en el celular y en una laptop al 150 %."""
import io
import json
import os
import shutil
import subprocess
import unittest
from datetime import timedelta

from PIL import Image, ImageDraw, ImageFont

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.test_panel_interfaz import ACCION
from odoo.tests import tagged

from .test_enlace_pago_vendedoras import DATOS_COMPLETOS
from .test_envio_ubicacion_navegador import CERCA, EnvioUbicacionNavegadorCase
from .test_pantalla_comun import PERSONA, URL

VISTAS = {'escritorio': (1440, 900, False), 'telefono': (390, 844, True), 'laptop_150': (911, 512, False)}
CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, ruta, salida, tema, w, h, tactil, pasos, elemento] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    const ctx = await navegador.newContext({ viewport: { width: +w, height: +h }, deviceScaleFactor: 2, hasTouch: tactil === '1', isMobile: tactil === '1' });
    await ctx.addCookies([{ name: 'session_id', value: sid, url: base }, { name: 'color_scheme', value: tema, url: base }]);
    const pagina = await ctx.newPage();
    await pagina.goto(base + ruta, { waitUntil: 'domcontentloaded', timeout: 120000 });
    for (const [selector, texto] of JSON.parse(pasos)) {
        if (selector === 'ver') { await pagina.waitForSelector(texto, { timeout: 60000 }); continue; }
        if (selector === 'bajar') { await pagina.locator(texto).last().scrollIntoViewIfNeeded(); await pagina.waitForTimeout(400); continue; }
        const blanco = texto ? pagina.locator(selector, { hasText: texto }).first() : pagina.locator(selector).first();
        await blanco.waitFor({ state: 'attached', timeout: 60000 });
        await blanco.evaluate((el) => el.click());
        await pagina.waitForTimeout(700);
    }
    if (tactil !== '1') {       // el menú lateral se abre si el ratón está en el borde: se saca de ahí
        await pagina.mouse.move(10, 300);
        await pagina.mouse.move(+w / 2, +h / 2, { steps: 5 });
    }
    await pagina.waitForTimeout(1500);
    const lado = await pagina.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (lado > 1) { throw new Error('scroll de lado: ' + lado); }
    if (elemento) { await pagina.locator(elemento).first().screenshot({ path: salida }); } else { await pagina.screenshot({ path: salida }); }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


def recibo(monto='$336.00', color=(230, 244, 234)):
    """Un comprobante inventado: ni marca, ni nombre, ni número de verdad."""
    lienzo = Image.new('RGB', (520, 320), color)
    dibujo = ImageDraw.Draw(lienzo)
    try:
        grande, chica = ImageFont.load_default(58), ImageFont.load_default(30)
    except TypeError:       # un Pillow viejo no deja escoger el tamaño
        grande = chica = ImageFont.load_default()
    dibujo.text((150, 70), 'Pago enviado', fill=(15, 107, 60), font=chica)
    dibujo.text((130, 130), monto, fill=(14, 26, 51), font=grande)
    dibujo.text((150, 230), 'Muestra', fill=(90, 100, 120), font=chica)
    salida = io.BytesIO()
    lienzo.save(salida, 'PNG')
    return salida.getvalue()


class CapturasMixin:
    """Capturas a escala 2 con Playwright de Node, en la carpeta de ``DCASA_CAPTURAS_DIR``. ``vista``: una de ``VISTAS`` o
    ``(ancho, alto, celular)``; ``elemento``: solo esa parte de la pantalla."""
    PREFIJO = ''

    def capturar(self, ruta, nombre, vista, tema, pasos, login=PERSONA, elemento=''):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        script = os.path.join(salida, f'_capturas_{os.getpid()}.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        ancho, alto, tactil = VISTAS.get(vista, vista)
        self.authenticate(login, login.ljust(8, 'x'))       # la contraseña que pone ``new_test_user``
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            r = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, ruta,
                 os.path.join(salida, f'{self.PREFIJO}{nombre}.png'), tema, str(ancho), str(alto), '1' if tactil else '0',
                 json.dumps(pasos), elemento],
                env={**os.environ, 'PW_MODULO': os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')},
                capture_output=True, text=True, timeout=600, check=False)
        os.remove(script)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class LineaDelPedidoCase(EnvioUbicacionNavegadorCase):

    def setUp(self):
        super().setUp()
        self.env['delivery.carrier']._dcasa_uno_express_crear()
        self.env['ir.config_parameter'].sudo().set_param('dcasa_conversaciones.abrir_en_mias', 'no')

    def encender_caja(self, valor=True):
        self.env['dcasa.za.ajustes'].obtener().sudo().caja_conversaciones = valor

    def con_foto(self, chat, clase='comprobante', nombre='pago.png', texto='Listo, ya pagué. Te mando el comprobante'):
        """El cliente manda una foto; ``clase``: lo que vio Juan al llegar."""
        mensaje = self.Conversacion._registrar_mensaje(self.datos(
            texto, chat.canal, chat.id_externo, 'cliente', fields.Datetime.now()))[1].sudo()
        sensible = clase in ('comprobante', 'identidad')
        mensaje.adjunto_ids = self.env['ir.attachment'].sudo().create({
            'name': nombre, 'raw': recibo(), 'mimetype': 'image/png', 'res_model': 'dcasa.mensaje', 'res_id': mensaje.id,
            'dcasa_sensible': sensible, 'dcasa_clase': clase if sensible else False})
        mensaje.with_context(dcasa_mensaje_sistema=True).tiene_sensible = sensible
        return mensaje

    def de_la_zona(self, nombre='Rosa Méndez', entrega=True):
        """``(caso, orden)``: un cliente de la Zona con su cotización a domicilio, con su casa en el mapa."""
        caso = self.caso_con_cotizacion(nombre)
        orden = self.env['sale.order'].search([('dcasa_za_caso_id', '=', caso.id)])
        if entrega:
            caso.partner_id._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Casa 12', confirmada=True)
            self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'domicilio', ficha=caso.partner_id, forzar=True)
        return caso, orden

    def de_conversaciones(self, nombre='Rosa Méndez', celular='50760000001', entrega=True):
        """``(chat, orden)``: un cliente que escribió por Conversaciones y no tiene caso en la Zona."""
        def dice(texto, autor, minutos):
            return self.Conversacion._registrar_mensaje({
                **self.datos(texto, 'whatsapp_cloud', celular, autor, fields.Datetime.now() - timedelta(minutes=minutos)),
                'nombre': nombre})[0]
        chat = dice('Hola, quiero la cama queen. ¿La llevan a La Chorrera?', 'cliente', 22)
        chat.partner_id.sudo().write({**DATOS_COMPLETOS, 'name': nombre, 'phone': False, 'vat': False, 'email': False})
        chat._poner_en_humano(usuario=self.persona)
        dice('Sí, claro. Márcame tu casa y te sumo el envío.', 'vendedora', 20)
        orden = self.env['sale.order'].sudo().create({
            'partner_id': chat.partner_id.id, 'user_id': self.persona.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})]})
        if entrega:
            chat.partner_id.sudo()._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Casa 12', confirmada=True)
            self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'domicilio', ficha=chat.partner_id.sudo(), forzar=True)
        return chat, orden

    CHAT = """
        const abrirChat = async (nombre) => {
            (await esperar(() => aqui('.o_dcj_fila', nombre), 'la fila de ' + nombre)).click();
            await esperar(() => document.querySelector('.o_dcj_hilo_cuerpo .o_dcj_burbuja'), 'el chat');
        };
        const paso = (cual) => document.querySelector('.o_dce_paso[data-clave=' + cual + ']');
        // Las tiras que hay entre la cabecera y los mensajes: tiene que ser una sola.
        const unaSola = () => {
            const n = document.querySelectorAll('.o_dce').length;
            if (n !== 1) { throw new Error('tiras del pedido: ' + n); }
        };
    """


@tagged('post_install', '-at_install')
class TestLaLineaEnLaZona(LineaDelPedidoCase):

    def test_una_sola_linea_y_mandar_a_caja(self):
        caso, orden = self.de_la_zona()
        self.con_foto(caso.conversacion_id)
        self.navegador(self.CHAT + """
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Rosa Méndez');
            await esperar(() => document.querySelector('.o_dce'), 'la línea del pedido');
            unaSola();
            if (!texto(document.querySelector('.o_dce_pedido')).includes('__NUMERO__')) { throw new Error('el número'); }
            if (paso('pago').dataset.estado !== 'ahora' || paso('bodega').dataset.estado !== 'espera') { throw new Error('el pago va primero'); }
            if (!/Villa Prueba/.test(texto(document.querySelector('.o_dce_entrega')))) { throw new Error('la entrega: ' + texto(document.querySelector('.o_dce_entrega'))); }
            // Al tocarla se abre encima del chat, sin quitarle alto; tocar afuera la cierra.
            const alto = document.querySelector('.o_za_detalle_cuerpo').offsetHeight;
            document.querySelector('.o_dce_cambiar').click();
            await esperar(() => document.querySelectorAll('.o_dce_opcion').length === 4, 'las cuatro formas');
            if (document.querySelector('.o_za_detalle_cuerpo').offsetHeight !== alto) { throw new Error('le quitó alto al chat'); }
            document.querySelector('.o_za_detalle_cuerpo').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
            await esperar(() => !document.querySelector('.o_dce_panel'), 'que se cierre');
            // El detalle de los tres pasos.
            document.querySelector('.o_dce_pasos').click();
            await esperar(() => document.querySelector('.o_dce_panel .o_za_franja .o_za_paso_pago'), 'el detalle');
            document.querySelector('.o_dce_pasos').click();
            (await esperar(() => document.querySelector('.o_za_mandar_comprobante.o_za_primario'), '«Mandar a Caja»')).click();
            await esperar(() => document.querySelector('.o_dcf'), 'el recuadro');
            document.querySelector('.o_dcf_forma[data-forma=yappy]').click();
            document.querySelector('.o_za_comprobante_mandar').click();
            await esperar(() => /Caja lo está revisando/.test(texto(paso('pago'))), 'la línea al día');
            if (document.querySelector('.o_za_mandar_comprobante')) { throw new Error('no se manda dos veces'); }
            sinScrollDeLado('la Zona');
            sinErrores();
        """.replace('__NUMERO__', orden.name))
        comprobante = self.env['dcasa.za.comprobante'].sudo().search([('orden_id', '=', orden.id)])
        self.assertEqual((comprobante.desde, comprobante.caso_id, comprobante.forma), ('zona', caso, 'yappy'))

    def test_una_cedula_no_se_manda_a_caja(self):
        caso, _orden = self.de_la_zona()
        self.con_foto(caso.conversacion_id, 'identidad', texto='Mi cédula')
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Rosa Méndez');
            const link = await esperar(() => aqui('.o_za_si_es', 'Sí es un comprobante'), 'el enlace para corregir');
            if (document.querySelector('.o_za_mandar_comprobante')) { throw new Error('una cédula no va a Caja'); }
            link.click();
            await esperar(() => document.querySelector('.o_za_mandar_comprobante.o_za_primario'), 'ahora sí');
            aqui('.o_za_si_es', 'No es un comprobante').click();
            await esperar(() => !document.querySelector('.o_za_mandar_comprobante'), 'otra vez no');
            sinErrores();
        """)

    def test_con_la_ficha_abierta_nada_se_corta_ni_queda_debajo_de_brian(self):
        caso, _orden = self.de_la_zona()
        self.con_foto(caso.conversacion_id)
        self.browser_size = '1280x800'
        self.navegador("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Rosa Méndez');
            const col = document.querySelector('.o_za_col_cola').getBoundingClientRect();
            const campo = document.querySelector('.o_za_buscador_campo').getBoundingClientRect();
            if (campo.left - col.left < 6 || col.right - campo.right < 6) { throw new Error('el buscador toca los bordes'); }
            if (!document.querySelector('.o_za_lado_ficha')) { document.querySelector('.o_za_ficha_datos').click(); }
            await esperar(() => document.querySelector('.o_za_lado_ficha'), 'la ficha');
            await esperar(() => document.querySelector('.o_za_detalle.o_chat_a'), 'la columna compacta');
            await pausa(300);
            const cortado = (el) => el.scrollWidth > el.clientWidth + 1;
            for (const b of document.querySelectorAll('.o_za_ch_chips .o_za_ch_boton')) {
                if (visible(b) && cortado(b)) { throw new Error('se corta «' + texto(b) + '»'); }
            }
            const cerrar = document.querySelector('.o_za_accion_grande.o_za_funcion_caso .o_za_accion_texto');
            if (cerrar.getBoundingClientRect().width < 40) { throw new Error('«Cerrar venta» perdió su texto'); }
            const turno = document.querySelector('.o_za_turno_chip');
            if (cortado(turno)) { throw new Error('se corta «' + texto(turno) + '»'); }
            if (visible(document.querySelector('.o_za_etiqueta_caja'))) { throw new Error('la etiqueta ya está en la ficha'); }
            const brian = document.querySelector('.o_brian_lanzador')?.getBoundingClientRect();
            for (const s of ['.o_za_lado_ficha', '.o_za_enviar']) {
                const r = document.querySelector(s).getBoundingClientRect();
                if (brian && r.right > brian.left && r.bottom > brian.top) { throw new Error('Brian tapa ' + s); }
            }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestLaLineaEnConversaciones(LineaDelPedidoCase):

    def test_apagado_se_ve_la_linea_pero_no_mandar_a_caja(self):
        chat, _orden = self.de_conversaciones()
        self.con_foto(chat)
        self.navegador(self.CHAT + """
            await abrirChat('Rosa Méndez');
            await esperar(() => document.querySelector('.o_dce'), 'la línea del pedido');
            unaSola();
            await pausa(600);
            if (document.querySelector('.o_dcf_chat')) { throw new Error('apagado no se ve «Mandar a Caja»'); }
            sinErrores();
        """, url=ACCION)

    def test_mandar_a_caja_sin_caso(self):
        self.encender_caja()
        chat, orden = self.de_conversaciones()
        self.con_foto(chat, 'identidad', 'cedula.png', 'Mi cédula')
        mensaje = self.con_foto(chat)
        self.navegador(self.CHAT + """
            await abrirChat('Rosa Méndez');
            const botones = await esperar(() => { const b = document.querySelectorAll('.o_dcf_abrir'); return b.length && b; }, '«Mandar a Caja»');
            if (botones.length !== 1) { throw new Error('la cédula no lleva el botón: ' + botones.length); }
            if (!aqui('.o_dcf_si_es', 'Sí es un comprobante')) { throw new Error('falta poder corregirla'); }
            if (getComputedStyle(botones[0]).color !== 'rgb(255, 255, 255)') { throw new Error('el texto va blanco sobre el azul: ' + getComputedStyle(botones[0]).color); }
            botones[0].click();
            await esperar(() => document.querySelector('.o_dcf_forma[data-forma=yappy]'), 'el recuadro');
            document.querySelector('.o_dcf_forma[data-forma=yappy]').click();
            document.querySelector('.o_za_comprobante_mandar').click();
            await esperar(() => /Caja lo está revisando/.test(texto(paso('pago'))), 'la línea al día');
            await esperar(() => /En Caja/.test(texto(document.querySelector('.o_dcf_estado'))), 'el estado en la foto');
            if (document.querySelector('.o_dcf_abrir')) { throw new Error('no se manda dos veces'); }
            sinErrores();
        """, url=ACCION)
        comprobante = self.env['dcasa.za.comprobante'].sudo().search([('orden_id', '=', orden.id)])
        self.assertEqual((comprobante.desde, comprobante.caso_id.id, comprobante.mensaje_id, comprobante.partner_id),
                         ('conversaciones', False, mensaje, chat.partner_id))


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDeLaLinea(CapturasMixin, LineaDelPedidoCase):

    PREFIJO = 'linea_pedido_'

    def cuatro_vistas(self, ruta, nombre, abrir, ficha):
        """De día y de noche, el celular y la laptop con zoom. La ficha va abierta donde cabe al lado."""
        self.capturar(ruta, f'{nombre}_claro', 'escritorio', 'light', [*abrir, *ficha])
        self.capturar(ruta, f'{nombre}_oscuro', 'escritorio', 'dark', [*abrir, *ficha])
        self.capturar(ruta, f'{nombre}_telefono', 'telefono', 'light', abrir)
        self.capturar(ruta, f'{nombre}_laptop_150', 'laptop_150', 'light', [*abrir, *ficha])

    def test_la_zona(self):
        self.persona.name = 'Hillary Muestra'
        for otro in ('Beto Castro', 'Omar Vega'):
            self.caso_con_cotizacion(otro)
        caso, orden = self.de_la_zona()
        self.con_foto(caso.conversacion_id)
        abrir = [['.o_za_tarjeta', 'Rosa'], ['ver', '.o_dce'], ['ver', '.o_za_mandar_comprobante'], ['bajar', '.o_za_msg']]
        self.cuatro_vistas(URL, 'zona', abrir, [['.o_za_ficha_datos', None], ['ver', '.o_za_lado_ficha']])
        self.capturar(URL, 'zona_entrega', 'escritorio', 'light', [*abrir, ['.o_dce_cambiar', None]])
        self.capturar(URL, 'zona_mandar_a_caja', 'escritorio', 'light',
                      [*abrir, ['.o_za_mandar_comprobante', None], ['.o_dcf_forma', 'Yappy'], ['bajar', '.o_za_comprobante_mandar']])
        self.capturar(URL, 'zona_detalle', 'escritorio', 'light', [*abrir, ['.o_dce_pasos', None], ['ver', '.o_za_franja']])

    def test_conversaciones(self):
        self.persona.name = 'Hillary Muestra'
        self.encender_caja()
        chat, orden = self.de_conversaciones()
        mensaje = self.con_foto(chat)
        abrir = [['.o_dcj_fila', 'Rosa'], ['ver', '.o_dce'], ['ver', '.o_dcf_abrir'], ['bajar', '.o_dcj_burbuja']]
        self.cuatro_vistas(ACCION, 'conversaciones', abrir, [['.o_dcj_boton_ficha', None]])
        for vista, nombre in (('escritorio', 'claro'), ('telefono', 'telefono')):
            self.capturar(ACCION, f'conversaciones_mandar_a_caja_{nombre}', vista, 'light',
                          [*abrir, ['.o_dcf_abrir', None], ['.o_dcf_forma', 'Yappy'], ['bajar', '.o_za_comprobante_mandar']])
        self.Conversacion.with_user(self.persona).mandar_a_caja(chat.id, mensaje.id, orden.id, 'yappy')
        rechazado = self.env['dcasa.za.comprobante'].sudo().search([('orden_id', '=', orden.id)])
        rechazado._rechazar('No se lee')
        self.capturar(ACCION, 'conversaciones_rechazado', 'escritorio', 'light',
                      [['.o_dcj_fila', 'Rosa'], ['ver', '.o_dce'], ['bajar', '.o_dcj_burbuja']])
