# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""La comodidad del chat de la Zona (pedido del dueño, 2026-12-20): el centro y la derecha como en Conversaciones.

* Las fotos se abren en el MISMO visor de Conversaciones (no se descargan ni abren otra pestaña).
* El chat está siempre abierto: lo del WhatsApp oficial ya no es una barra que lo pliega.
* El panel de la derecha (la ficha del cliente y las herramientas) tiene su borde que se arrastra, recuerda el ancho y
  se cierra: entonces el chat ocupa todo el ancho.
* Arriba ya no están «Nuevo cliente», «Ráfaga», «Pausar la Zona» ni los contadores repetidos con los filtros.
* «Enlace de pago» es un botón propio entre las herramientas del chat.

``test_en_vivo``: solo con ``ZONA20_VIVO`` (una carpeta) y Playwright de Node. Deja el servidor de la prueba encendido y
corre los guiones que se le dejen en ``<carpeta>/pedido.json`` (``{"plan": "/ruta/al/plan.js"}``) hasta que exista
``<carpeta>/fin``: sirve para sacar las capturas de la dueña sin reinstalar la base cada vez (no corre en el CI).
"""
import io
import json
import os
import shutil
import subprocess
import time
import unittest
from datetime import timedelta

from PIL import Image, ImageDraw

from odoo import fields
from odoo.tests import tagged

from .test_pantalla_comun import PERSONA
from .test_pantalla_funciones_navegador import FuncionesCase

CORREDOR_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida, archivoDelPlan] = process.argv.slice(2);
(async () => {
    const plan = require(archivoDelPlan);
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    for (const vista of plan.vistas) {
        const ctx = await navegador.newContext({
            viewport: vista.viewport, deviceScaleFactor: vista.dsf || 2, hasTouch: !!vista.tactil, isMobile: !!vista.tactil,
            colorScheme: vista.noche ? 'dark' : 'light',
        });
        const galletas = [{ name: 'session_id', value: sid, url: base }];
        if (vista.noche) { galletas.push({ name: 'color_scheme', value: 'dark', url: base }); }
        await ctx.addCookies(galletas);
        const pagina = await ctx.newPage();
        const errores = [];
        pagina.on('pageerror', (e) => errores.push(String(e)));
        pagina.on('console', (m) => { if (m.type() === 'error') { errores.push(m.text()); } });
        await pagina.goto(base + (vista.url || '/odoo/zona-de-ataque'), { waitUntil: 'domcontentloaded', timeout: 180000 });
        try {
            await plan.correr(pagina, { vista, salida, foto: (nombre) => pagina.screenshot({ path: `${salida}/${nombre}.png` }) });
        } catch (e) {
            await pagina.screenshot({ path: `${salida}/_error_${vista.nombre}.png` });
            console.error('FALLO en ' + vista.nombre + ': ' + (e.stack || e));
        }
        if (errores.length) { console.error('ERRORES de la página (' + vista.nombre + '): ' + errores.slice(0, 5).join(' | ')); }
        await ctx.close();
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


def foto_de_prueba(texto='Cama queen', color=(19, 64, 177)):
    """Una foto de mentira (un rectángulo con un rótulo), como la que manda un cliente."""
    imagen = Image.new('RGB', (900, 1200), (236, 232, 224))
    dibujo = ImageDraw.Draw(imagen)
    dibujo.rectangle([120, 420, 780, 900], fill=color)
    dibujo.rectangle([120, 300, 780, 430], fill=(90, 70, 50))
    dibujo.text((140, 960), texto, fill=(30, 30, 30))
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=85)
    return salida.getvalue()


class Zona20Case(FuncionesCase):
    """Un cliente con cotización, chat por el QR y una foto suya; otro con la ventana del oficial abierta."""

    def del_cliente_con_archivo(self, caso, nombre, crudo, mime, texto='', minutos=1, chat=None):
        chat = chat or caso.sudo().conversacion_id
        adjunto = self.env['ir.attachment'].create({'name': nombre, 'raw': crudo, 'mimetype': mime})
        mensaje = self.Mensaje.create({
            'conversacion_id': chat.id, 'id_mensaje': f'wamid.zona20.{adjunto.id}', 'direccion': 'entrante',
            'autor': 'cliente', 'tipo': 'mensaje', 'texto': texto, 'estado_envio': 'recibido',
            'ts': fields.Datetime.now() - timedelta(minutes=minutos), 'adjunto_ids': [(6, 0, adjunto.ids)]})
        adjunto.write({'res_model': 'dcasa.mensaje', 'res_id': mensaje.id})
        return mensaje

    def sembrar(self):
        self.rosa = self.cliente('Rosa Méndez', cotizar=True, persona=self.persona)
        self.la_zona_escribe(self.rosa)
        self.el_cliente_contesta(self.rosa, 'Hola, sí la vi. ¿Es esta la cama?', minutos=6)
        self.del_cliente_con_archivo(self.rosa, 'cama.jpg', foto_de_prueba(), 'image/jpeg', texto='Esta es la que quiero', minutos=5)
        self.del_cliente_con_archivo(self.rosa, 'medidas.pdf', b'%PDF-1.4\n%%EOF', 'application/pdf', minutos=4)
        self.el_cliente_contesta(self.rosa, '¿Me la pueden llevar a Arraiján?', minutos=2)
        self.olga = self.cliente('Olga Ventana', persona=self.persona)
        self.olga.sudo().pasado_en = fields.Datetime.now() - timedelta(minutes=30)
        oficial = self.olga.sudo().conversacion_oficial_id
        ts = fields.Datetime.now() - timedelta(minutes=3)
        self.Conversacion._registrar_mensaje(self.datos('Hola, ¿siguen teniendo la cama?', 'whatsapp_cloud',
                                                        oficial.id_externo, 'cliente', ts))
        oficial.write({'ultimo_mensaje_cliente': ts, 'ultimo_mensaje_autor': 'cliente', 'ultima_actividad': ts})
        for nombre in ('Ana Sofá', 'Berta Comedor', 'Carla Colchón'):
            self.cliente(nombre, persona=self.persona)


@tagged('post_install', '-at_install')
class TestZona20EnVivo(Zona20Case):

    @unittest.skipUnless(os.environ.get('ZONA20_VIVO'), 'solo para sacar capturas a mano')
    def test_en_vivo(self):
        carpeta = os.environ['ZONA20_VIVO']
        os.makedirs(carpeta, exist_ok=True)
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        corredor = os.path.join(carpeta, '_corredor.js')
        with open(corredor, 'w', encoding='utf-8') as archivo:
            archivo.write(CORREDOR_JS)
        self.sembrar()
        self.authenticate(PERSONA, PERSONA)
        self.env.cr.flush()
        pedido, fin = os.path.join(carpeta, 'pedido.json'), os.path.join(carpeta, 'fin')
        with open(os.path.join(carpeta, 'listo'), 'w', encoding='utf-8') as archivo:
            archivo.write(json.dumps({'base': self.base_url(), 'sid': self.session.sid}))
        limite = time.time() + float(os.environ.get('ZONA20_MINUTOS', '110')) * 60
        while time.time() < limite and not os.path.exists(fin):
            if not os.path.exists(pedido):
                time.sleep(0.5)
                continue
            with open(pedido, encoding='utf-8') as archivo:
                datos = json.load(archivo)
            os.remove(pedido)
            # Los archivos de la pantalla cambiaron: se tiran los paquetes ya armados para que se vuelvan a armar.
            self.env['ir.attachment'].sudo().search([('url', '=like', '/web/assets/%')]).unlink()
            self.env.registry.clear_cache('assets')
            self.env.registry.clear_cache()
            self.env.cr.flush()
            salida = datos.get('salida') or carpeta
            os.makedirs(salida, exist_ok=True)
            with self.allow_requests(all_requests=True):
                resultado = subprocess.run(
                    [shutil.which('node') or 'node', corredor, self.base_url(), self.session.sid, salida, datos['plan']],
                    env={**os.environ, 'PW_MODULO': modulo, **(datos.get('entorno') or {})}, capture_output=True, text=True, timeout=900, check=False)
            with open(os.path.join(carpeta, 'resultado.txt'), 'w', encoding='utf-8') as archivo:
                archivo.write(f'rc={resultado.returncode}\n{resultado.stdout}\n{resultado.stderr}')


# Ayudas del navegador de estas pruebas (se suman a las de ``test_pantalla_comun`` y a ``FUNCIONES``).
MEDIR = """
const alto = (sel) => { const e = document.querySelector(sel); return e ? Math.round(e.getBoundingClientRect().height) : 0; };
const ancho = (sel) => { const e = document.querySelector(sel); return e ? Math.round(e.getBoundingClientRect().width) : 0; };
const dentroDeLaPantalla = (sel, que) => {
    const r = document.querySelector(sel).getBoundingClientRect();
    if (r.top < 0 || r.bottom > window.innerHeight + 1) { throw new Error(que + ': la caja de texto queda fuera de la pantalla (' + Math.round(r.top) + '…' + Math.round(r.bottom) + ' de ' + window.innerHeight + ')'); }
};
"""


@tagged('post_install', '-at_install')
class TestLaComodidadDelChat(Zona20Case):
    """Lo que pidió el dueño el 2026-12-20, punto por punto, en Chromium de verdad."""

    def js20(self, codigo, **kw):
        self.js(MEDIR + codigo, **kw)

    def test_la_foto_se_abre_en_el_visor_de_conversaciones_y_no_se_descarga(self):
        self.sembrar()
        self.js20(r"""
            await abrir('Rosa Méndez');
            const foto = await esperar(() => document.querySelector('.o_za_chat .o_za_msg_foto'), 'la foto del cliente');
            // Es un botón (no un enlace a «…?download=true» que el navegador baja o abre en otra pestaña).
            if (foto.tagName !== 'BUTTON' || foto.hasAttribute('href') || document.querySelector('a.o_za_msg_foto')) { throw new Error('La foto no debe ser un enlace: ' + foto.outerHTML.slice(0, 160)); }
            let abiertas = 0;
            const abrirOriginal = window.open;
            window.open = () => { abiertas++; return null; };
            foto.click();
            const visor = await esperar(() => document.querySelector('.o_dcj_visor'), 'el visor de Conversaciones');
            const imagen = await esperar(() => visor.querySelector('.o_dcj_visor_cuerpo img'), 'la foto ampliada');
            if (!/\/web\/content\/\d+/.test(imagen.getAttribute('src'))) { throw new Error('La foto ampliada: ' + imagen.getAttribute('src')); }
            if (visor.getAttribute('role') !== 'dialog' || !texto(visor).includes('cama.jpg')) { throw new Error('El visor: ' + texto(visor)); }
            const r = visor.getBoundingClientRect();
            if (r.width < window.innerWidth - 2 || r.height < window.innerHeight - 2) { throw new Error('El visor ocupa toda la pantalla: ' + r.width + '×' + r.height); }
            if (abiertas) { throw new Error('No debe abrir otra pestaña'); }
            // Se cierra con su × (o con Esc) y se vuelve al chat.
            visor.querySelector('button[aria-label^=Cerrar]').click();
            await esperar(() => !document.querySelector('.o_dcj_visor'), 'que se cierre el visor');
            window.open = abrirOriginal;
            // El PDF se abre a la vista (sin «download=true»), con su ícono; el chat sigue ahí.
            const pdf = aqui('.o_za_chat .o_za_msg_archivo', 'medidas.pdf');
            if (!pdf || /download=true/.test(pdf.getAttribute('href')) || !/\/web\/content\/\d+$/.test(pdf.getAttribute('href'))) { throw new Error('El PDF: ' + (pdf && pdf.outerHTML.slice(0, 200))); }
            sinErrores();
        """)

    def test_el_chat_siempre_esta_abierto_no_hay_barra_que_lo_pliegue(self):
        self.sembrar()
        self.js20("""
            await esperar(() => tarjetas().length >= 2, 'las tarjetas');
            // 1) Con la ventana del oficial abierta, ese es el chat de trabajo.
            de('Olga Ventana').click();
            const oficial = await esperar(() => document.querySelector('.o_za_detalle .o_za_oficial.o_activo'), 'el chat del oficial');
            await esperar(() => oficial.querySelectorAll('.o_za_msg').length >= 4, 'sus mensajes');
            if (document.querySelector('.o_za_detalle details.o_za_oficial, .o_za_detalle .o_za_oficial summary')) { throw new Error('Lo del oficial ya no es un <details> que se pliega'); }
            const rotulo = oficial.querySelector('.o_za_oficial_rotulo');
            rotulo.click();
            await pausa(250);
            if (![...oficial.querySelectorAll('.o_za_msg')].every(visible)) { throw new Error('Tocar el rótulo no debe esconder el chat'); }
            // La ventana se dice UNA vez (arriba, en chico) y no en el rótulo del chat ni en una fila aparte.
            const arriba = texto(document.querySelector('.o_za_ficha_cabeza .o_za_hechos'));
            if (!arriba.includes('Sale por el oficial') || !/Ventana abierta/.test(arriba)) { throw new Error('La cabecera: ' + arriba); }
            if (/ventana/i.test(texto(rotulo).replace(texto(rotulo.querySelector('.visually-hidden')), ''))) { throw new Error('El rótulo no repite la ventana: ' + texto(rotulo)); }
            if (!document.querySelector('.o_za_sale_por').classList.contains('visually-hidden')) { throw new Error('«Sale por…» no se repite a la vista sobre la caja'); }
            // 2) Escribiendo por el QR, lo del oficial queda arriba, en gris y también abierto.
            de('Rosa Méndez').click();
            await esperar(() => texto(document.querySelector('.o_za_detalle h2')).includes('Rosa') && document.querySelector('.o_za_oficial.o_gris .o_za_msg'), 'el contexto del oficial');
            document.querySelector('.o_za_oficial_rotulo').click();
            await pausa(250);
            if (![...document.querySelectorAll('.o_za_oficial .o_za_msg, .o_za_chat .o_za_msg')].every(visible)) { throw new Error('El chat se plegó'); }
            const cabeza = texto(document.querySelector('.o_za_ficha_cabeza .o_za_hechos li:not(.visually-hidden)'));
            if (cabeza !== 'Sale por el QR') { throw new Error('Por dónde sale: ' + cabeza); }
            sinErrores();
        """)

    def test_arriba_ya_no_estan_nuevo_cliente_rafaga_pausar_ni_los_contadores(self):
        self.sembrar()
        self.browser_size = '1440x900'
        self.assertIn('za_rafaga_siguiente', self.Caso.with_user(self.persona).za_estado()['funciones'])
        self.js20("""
            await esperar(() => tarjetas().length >= 2, 'las tarjetas');
            for (const sel of ['.o_za_encabezado', '.o_za_boton_rojo', '.o_za_cifras', '.o_za_lema', '[data-funcion=nuevo_cliente]',
                               '[data-funcion=rafaga]', '.o_za_barra_mas']) {
                if (document.querySelector(sel)) { throw new Error('Sigue en la pantalla: ' + sel); }
            }
            const cuerpo = texto(document.querySelector('.o_za'));
            for (const frase of ['Nuevo cliente', 'Ráfaga', 'Pausar', 'esperan respuesta', 'ventanas cierran hoy', 'cotizado hoy']) {
                if (cuerpo.includes(frase)) { throw new Error('Sigue diciendo «' + frase + '»'); }
            }
            // «Clientes · Resultados» UNA sola vez, sobre la lista.
            const pestanas = [...document.querySelectorAll('.o_za_pestana')].map(texto);
            // «Mis pedidos» (de los choferes) es una página propia: en la computadora no es una pestaña de la Zona.
            if (pestanas.join('|') !== 'Clientes|Resultados') { throw new Error('Las pestañas: ' + pestanas.join('|')); }
            if (document.querySelectorAll('.o_za_barra').length !== 1 || !document.querySelector('.o_za_col_cola > .o_za_barra')) { throw new Error('La fila de pestañas va una vez, sobre la lista'); }
            const veces = (palabra) => [...document.querySelectorAll('.o_za button, .o_za a')].filter((b) => visible(b) && texto(b) === palabra).length;
            if (veces('Clientes') !== 1 || veces('Resultados') !== 1 || document.querySelector('.o_za_nav_inferior')) { throw new Error('Una sola vez en la computadora: Clientes ' + veces('Clientes') + ', Resultados ' + veces('Resultados')); }
            // La conversación llega hasta arriba: nada entre la barra de Odoo y la cabecera del cliente.
            await abrir('Rosa Méndez');
            const tope = document.querySelector('.o_za').getBoundingClientRect().top;
            const cabeza = document.querySelector('.o_za_detalle_cabeza').getBoundingClientRect().top;
            if (Math.abs(cabeza - tope) > 2) { throw new Error('La cabecera del cliente empieza ' + (cabeza - tope) + ' px más abajo'); }
            // «Resultados» trae las cifras que salieron de arriba y deja volver a «Clientes».
            aqui('.o_za_pestana', 'Resultados').click();
            await esperar(() => document.querySelector('.o_za_cuerpo_pestana .o_za_cifra_cotizado'), 'cotizado hoy en Resultados');
            if (document.querySelectorAll('.o_za_barra').length !== 1) { throw new Error('En «Resultados», la fila de pestañas una vez'); }
            aqui('.o_za_pestana', 'Clientes').click();
            await esperar(() => tarjetas().length >= 2, 'de vuelta en la lista');
            sinErrores();
        """)
        # «Pausar la Zona» vive en Ajustes de la Zona (y el servidor sigue teniendo el método).
        vista = self.env.ref('dcasa_zona_ataque.vista_za_ajustes_form', raise_if_not_found=False)
        arch = (vista or self.env['ir.ui.view'].search([('model', '=', 'dcasa.za.ajustes'), ('type', '=', 'form'),
                                                        ('inherit_id', '=', False)], limit=1)).arch_db
        self.assertIn('action_pausar', arch)
        self.assertIn('za_pausar', self.Caso.with_user(self.persona).za_estado()['funciones'])

    def test_el_panel_de_la_derecha_se_arrastra_se_recuerda_y_al_cerrarlo_el_chat_ocupa_todo(self):
        self.sembrar()
        self.browser_size = '1440x900'
        self.js20("""
            await abrir('Rosa Méndez');
            const chat = () => ancho('.o_za_detalle_principal');
            const columna = () => ancho('.o_za_col_detalle');
            if (document.querySelector('.o_za_lado')) { throw new Error('La ficha nace cerrada en esta pantalla'); }
            if (Math.abs(chat() - columna()) > 1) { throw new Error('Sin panel, el chat ocupa todo: ' + chat() + ' de ' + columna()); }
            const todo = chat();
            // La lista se recoge y se vuelve a abrir en el repintado SIGUIENTE al del panel (``ladoAbierto`` llega a la pantalla
            // por un efecto): medir justo al abrir o al cerrar daba una medida de en medio. Se espera la medida, no un tiempo.
            const mide = (fn, esperado, que, margen = 0) => esperar(() => Math.abs(fn() - esperado) <= margen, que + ' (' + esperado + ')');
            // UN solo botón para los datos: el 👤. Ni «Ver más» ni «Datos del cliente» en «⋯».
            if (document.querySelectorAll('.o_za_ficha_datos').length !== 1 || document.querySelector('.o_za_vermas, .o_za_menu_datos, .o_za_vermas_enlace')) { throw new Error('Los datos van solo en el 👤'); }
            document.querySelector('.o_za_ficha_datos').click();
            const ficha = await esperar(() => document.querySelector('.o_za_lado.o_za_lado_ficha'), 'la ficha del cliente');
            for (const vista of ['contacto', 'atiende', 'etiqueta', 'cotizaciones', 'historial', 'datos']) {
                if (!ficha.querySelector('[data-vista=' + vista + ']')) { throw new Error('En la ficha falta ' + vista); }
            }
            if (!texto(ficha).includes('Escribes como') || !texto(ficha).includes('Preguntó y no cerró') || !ficha.querySelector('.o_za_cotizacion')) { throw new Error('La ficha: ' + texto(ficha).slice(0, 300)); }
            await mide(() => ancho('.o_za_lado'), 380, 'el panel de 380 px de entrada');
            await mide(() => chat() + 380, ancho('.o_za_detalle'), 'el chat junto al panel', 12);
            const sep = document.querySelector('.o_za_separador_lado');
            if (!sep || sep.getAttribute('role') !== 'separator' || sep.tabIndex !== 0) { throw new Error('Falta el borde que se arrastra'); }
            // Arrastrar hacia la izquierda ensancha el panel; queda recordado para la persona.
            const x = sep.getBoundingClientRect().left;
            sep.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, clientX: x, clientY: 300, pointerId: 1 }));
            document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: x - 80, clientY: 300, pointerId: 1 }));
            document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, clientX: x - 80, clientY: 300, pointerId: 1 }));
            await mide(() => ancho('.o_za_lado'), 460, 'el borde arrastrado', 3);
            const clave = Object.keys(localStorage).find((k) => k.includes('za_ancho_lado'));
            if (!clave || Math.abs(Number(localStorage.getItem(clave)) - 460) > 3) { throw new Error('No quedó recordado: ' + clave); }
            // Con el teclado y doble clic.
            sep.focus();
            sep.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
            await mide(() => ancho('.o_za_lado'), 440, 'la flecha derecha lo angosta 20 px', 3);
            sep.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
            await mide(() => ancho('.o_za_lado'), 380, 'doble clic: el ancho de siempre');
            // Cerrar la ficha: el chat vuelve a ocupar todo el ancho, y queda recordado que está cerrada.
            document.querySelector('.o_za_ficha_cerrar').click();
            await esperar(() => !document.querySelector('.o_za_lado'), 'que se cierre la ficha');
            await mide(chat, todo, 'el chat de vuelta a todo el ancho al cerrar la ficha');
            const abierta = Object.keys(localStorage).find((k) => k.includes('za_ficha_abierta'));
            if (localStorage.getItem(abierta) !== '0') { throw new Error('No se recordó que la ficha quedó cerrada'); }
            // «🚚 Envío» usa el MISMO panel (con su borde) y, al cerrarlo, el chat vuelve a todo.
            document.querySelector('.o_za_ch_envio').click();
            await esperar(() => document.querySelector('.o_za_lado .o_za_panel_envio') && document.querySelector('.o_za_separador_lado'), 'el envío en el panel');
            if (document.querySelectorAll('.o_za_detalle > .o_za_lado').length !== 1) { throw new Error('Un solo panel a la vez'); }
            document.querySelector('.o_za_panel_envio .o_za_icono_boton').click();
            await esperar(() => !document.querySelector('.o_za_lado'), 'que se cierre el envío');
            await mide(chat, todo, 'el chat de vuelta a todo el ancho al cerrar el envío');
            sinScrollDeLado('la pantalla');
            sinErrores();
        """)

    def test_la_etiqueta_de_venta_se_ve_en_la_cabecera_y_se_cambia_con_un_toque(self):
        self.sembrar()
        self.js20("""
            await abrir('Rosa Méndez');
            const chip = await esperar(() => document.querySelector('.o_za_ficha_cabeza .o_za_etiqueta_boton'), 'la etiqueta en la cabecera');
            if (!visible(chip) || document.querySelector('.o_za_menu_acciones .o_za_etapa_venta')) { throw new Error('La etiqueta va en la cabecera, no dentro de «⋯»'); }
            chip.click();
            const menu = await esperar(() => document.querySelector('.o_za_etiqueta_menu'), 'las etiquetas');
            const r = menu.getBoundingClientRect();
            if (r.bottom > window.innerHeight || r.top < 0) { throw new Error('El menú de etiquetas cabe en la pantalla: ' + r.top + '…' + r.bottom); }
            menu.querySelector('.o_dcev_opcion[data-etapa=pensativo]').click();
            await esperar(() => texto(document.querySelector('.o_za_etiqueta_boton')).includes('Pensativo'), 'la etiqueta puesta');
            await esperar(() => !document.querySelector('.o_za_etiqueta_menu'), 'que el menú se cierre solo');
            await esperar(() => de('Rosa Méndez').querySelector('.o_dcev_chip[data-etapa=pensativo]'), 'la etiqueta en la tarjeta de la lista');
            sinErrores();
        """)
        self.env.invalidate_all()
        self.assertEqual(self.Caso.with_user(self.persona).za_tarjeta(self.rosa.id)['etapa_venta']['clave'], 'pensativo')

    def test_sin_tarifa_no_se_ve_un_enlace_vacio_hasta_confirmarlo(self):
        caso = self.caso_con_chat('Lola Lejana')
        self.completar(caso)
        orden = self.cotizada(caso).sudo()
        orden.carrier_id = False
        self.env['dcasa.envio.reglas'].sudo()._queda_aparte(orden, 'Zona Lejana')
        self.assertTrue(orden._dcasa_aparte_por_confirmar())
        self.js20("""
            await abrir('Lola Lejana');
            await clic('.o_za_caja .o_za_ch_pago');
            const aviso = await esperar(() => document.querySelector('.o_za_pago_sin_enlace'), 'por qué no hay enlace');
            if (!/Zona Lejana/.test(texto(aviso))) { throw new Error('El aviso: ' + texto(aviso)); }
            const sinCaja = () => { if (document.querySelector('.o_za_pago_url, .o_za_pago_copiar')) { throw new Error('Todavía no hay enlace que copiar'); } };
            sinCaja();
            await clic('.o_za_pago_enviar');
            await esperar(() => document.querySelector('.o_za_pago_confirmar'), 'que pida confirmarlo');
            sinCaja();
            if (document.querySelectorAll('.o_za_pago_faltan').length !== 1) { throw new Error('El aviso sale una sola vez'); }
            await clic('.o_za_pago_enviar');
            await esperar(() => !document.querySelector('.o_za_pago_hoja') && aqui('.o_za_msg_nuestro', 'allow_payment=yes'), 'confirmado, sale');
            sinErrores();
        """)
        orden.invalidate_recordset()
        self.assertTrue(orden.dcasa_envio_aparte_visto)

    def test_enlace_de_pago_es_un_boton_propio_de_la_caja(self):
        sin = self.caso_con_chat('Sara Sin Cotizar')
        falta = self.caso_con_chat('Rosa Enlace')
        self.cotizada(falta).sudo().write({'carrier_id': False, 'dcasa_za_a_domicilio': True})   # a domicilio: pide la dirección
        completa = self.caso_con_chat('Rosa Completa')
        self.completar(completa)
        orden = self.cotizada(completa)
        self.assertTrue(sin)
        self.js20("""
            // Sin cotización: el botón está, apagado, y dice por qué.
            await abrir('Sara Sin Cotizar');
            let boton = await esperar(() => document.querySelector('.o_za_caja .o_za_ch_pago'), 'el botón «Enlace de pago»');
            if (!texto(boton).includes('Enlace de pago') || !boton.disabled || !/cotizaci/.test(boton.title)) { throw new Error('Sin cotización va apagado: ' + boton.outerHTML.slice(0, 300)); }
            // Con cotización y datos incompletos: dice qué falta, en palabras sencillas, y ofrece completarlos.
            await abrir('Rosa Enlace');
            await clic('.o_za_caja .o_za_ch_pago');
            const faltan = await esperar(() => document.querySelector('.o_za_pago_hoja .o_za_pago_faltan'), 'lo que falta');
            for (const frase of ['Falta la cédula del cliente', 'Falta la dirección exacta']) {
                if (!texto(faltan).includes(frase)) { throw new Error('Falta decir: ' + frase + ' · ' + texto(faltan)); }
            }
            if (!document.querySelector('.o_za_pago_completar') || document.querySelector('.o_za_pago_url')) { throw new Error('Sin datos: «Completar los datos» y ningún enlace'); }
            if (document.querySelector('.o_za_lado')) { throw new Error('El enlace de pago no abre «Cerrar venta» ni el envío'); }
            await clic('.o_za_pago_cerrar');
            await esperar(() => !document.querySelector('.o_za_pago_hoja'), 'que se cierre');
            // Con todo: el enlace, «Copiar» y «Enviar al cliente».
            await abrir('Rosa Completa');
            await clic('.o_za_caja .o_za_ch_pago');
            const url = await esperar(() => document.querySelector('.o_za_pago_hoja .o_za_pago_url'), 'el enlace');
            if (!url.value.includes('access_token=') || !url.value.includes('allow_payment=yes')) { throw new Error('Enlace: ' + url.value); }
            if (!document.querySelector('.o_za_pago_copiar')) { throw new Error('Falta «Copiar»'); }
            await clic('.o_za_pago_enviar');
            await esperar(() => !document.querySelector('.o_za_pago_hoja') && aqui('.o_za_msg_nuestro', 'allow_payment=yes'), 'el enlace en el chat');
            // En «Cerrar venta» ya no hay otro botón de enlace (nada repetido).
            await clic('.o_za_funcion_caso[data-funcion=cerrar_venta]');
            await esperar(() => document.querySelector('.o_za_cv'), 'cerrar venta');
            if (document.querySelector('.o_za_cv .o_za_cv_enlace_boton') || aqui('.o_za_cv button', 'Enlace de pago')) { throw new Error('El enlace de pago no se repite en «Cerrar venta»'); }
            sinErrores();
        """, timeout=240)
        orden.invalidate_recordset()
        self.assertTrue(orden._has_to_be_paid())
        self.assertTrue(any('allow_payment=yes' in (envio or {}).get('texto', '') for envio in self.envios_al_worker()))

    def completar(self, caso):
        caso.partner_id.sudo().write({'vat': f'8-321-{caso.partner_id.id}', 'street': 'Calle 3, Barriada Guadalupe',
                                      'street2': 'Casa 7, portón verde', 'city': 'La Chorrera'})

    def test_la_cotizacion_se_arma_y_se_manda_en_la_ventana_de_conversaciones(self):
        caso = self.caso_con_chat('Camila Cotiza')
        self.js20("""
            await abrir('Camila Cotiza');
            await clic('.o_za_caja .o_za_ch_cotizacion');
            // La ventana de Conversaciones (una hoja encima), no una columna a la derecha.
            const hoja = await esperar(() => document.querySelector('.o_dcj_capa .o_dcj_hoja.o_za_cot_hoja'), 'la ventana «Cotización en PDF»');
            if (document.querySelector('.o_za_lado')) { throw new Error('La cotización ya no se arma en el panel de la derecha'); }
            // Sin cotizaciones: directo a armar una nueva con productos del catálogo.
            const buscar = await esperar(() => hoja.querySelector('.o_za_cot_buscar'), 'el buscador de productos');
            await poner(buscar, 'cama');
            (await esperar(() => hoja.querySelector('.o_za_cot_agregar'), 'un producto')).click();
            await esperar(() => hoja.querySelector('.o_dcj_linea') && !hoja.querySelector('.o_za_cot_crear').disabled, 'la línea');
            await clic('.o_za_cot_crear');
            // Queda elegida, con su total y el mensaje; «Enviar el PDF» la manda por el chat.
            const opcion = await esperar(() => hoja.querySelector('.o_za_cot_opcion.o_activa'), 'la cotización nueva elegida');
            if (!/con ITBMS/.test(texto(opcion))) { throw new Error('La cotización: ' + texto(opcion)); }
            await clic('.o_za_cot_mandar');
            await esperar(() => !document.querySelector('.o_za_cot_hoja') && aqui('.o_za_msg_nuestro', 'Aquí tienes tu cotización'), 'la cotización en el chat');
            // Otra vez: ahora ofrece elegir la ya enviada o «Crear otra».
            await clic('.o_za_caja .o_za_ch_cotizacion');
            const otra = await esperar(() => document.querySelector('.o_za_cot_hoja .o_za_cot_opcion'), 'la ya enviada');
            if (!texto(otra).includes('Enviada')) { throw new Error('La ya enviada: ' + texto(otra)); }
            if (!document.querySelector('.o_za_cot_nueva') || !document.querySelector('.o_za_cot_cambiar')) { throw new Error('Faltan «Crear otra» y «Cambiar»'); }
            document.querySelector('.o_za_cot_cerrar').click();
            await esperar(() => !document.querySelector('.o_za_cot_hoja'), 'que se cierre');
            sinErrores();
        """, timeout=240)
        orden = self.orden_de(caso)
        self.assertEqual(orden.state, 'sent')
        self.assertEqual(len(orden.order_line.filtered(lambda ln: not ln.display_type)), 1)

    def test_un_dia_repetido_en_el_chat_no_rompe_la_ficha(self):
        """Un mensaje que entra tarde con la hora de otro día repetía el separador de día y su clave: OWL fallaba y el
        cliente se quedaba en «Cargando…» (compartido con Conversaciones: ``utilidades.elementosDelHilo``)."""
        caso = self.caso_con_chat('Dora Días')
        chat = caso.sudo().conversacion_id
        ayer = fields.Datetime.now() - timedelta(days=1)
        self.el_cliente_contesta(caso, 'Hola de hoy', minutos=3)
        self.Conversacion._registrar_mensaje(self.datos('Este llegó tarde, de ayer', 'whatsapp_qr', chat.id_externo, 'cliente', ayer))
        self.el_cliente_contesta(caso, 'Otro de hoy', minutos=1)
        self.js20("""
            const u = odoo.loader.modules.get('@dcasa_conversaciones/js/utilidades');
            const claves = u.elementosDelHilo([{ id: 1, ts: '2026-12-20 15:00:00' }, { id: 2, ts: '2026-12-19 15:00:00' }, { id: 3, ts: '2026-12-20 15:05:00' }]).map((e) => e.clave);
            if (new Set(claves).size !== claves.length) { throw new Error('Claves repetidas: ' + claves.join(', ')); }
            await abrir('Dora Días');
            await esperar(() => aqui('.o_za_chat .o_za_msg', 'Este llegó tarde') && aqui('.o_za_chat .o_za_msg', 'Otro de hoy'), 'los tres mensajes');
            if (document.querySelectorAll('.o_za_chat .o_za_dia').length < 3) { throw new Error('Cada cambio de día lleva su separador'); }
            sinErrores();
        """)


@tagged('post_install', '-at_install')
class TestElChatOcupaLaPantalla(Zona20Case):
    """Las medidas de las auditorías (escritorio y celular): la lista de mensajes es lo que más espacio tiene."""

    def sembrar_largo(self):
        self.sembrar()
        for i in range(14):
            self.el_cliente_contesta(self.rosa, f'Mensaje número {i} para que el chat tenga de dónde desplazarse', minutos=1)

    def medir(self, tamano, minimo_pct=None, minimo_px=None, tactil=False, extra=''):
        self.browser_size = tamano
        self.touch_enabled = tactil
        self.js(MEDIR + """
            await abrir('Rosa Méndez');
            await pausa(400);
            const util = alto('.o_za');
            const mensajes = alto('.o_za_detalle_cuerpo');
            const caja = alto('.o_za_caja');
            const pct = Math.round(100 * mensajes / util);
            if (__PCT__ && pct < __PCT__) { throw new Error('La lista de mensajes mide ' + mensajes + ' px = ' + pct + ' % de ' + util + ' (mínimo __PCT__ %)'); }
            if (__PX__ && mensajes < __PX__) { throw new Error('La lista de mensajes mide ' + mensajes + ' px (mínimo __PX__)'); }
            if (caja > 130) { throw new Error('La caja vacía mide ' + caja + ' px (máximo 130)'); }
            dentroDeLaPantalla('#o_za_texto', 'El chat');
            sinScrollDeLado('el chat a __TAM__');
        """.replace('__PCT__', str(minimo_pct or 0)).replace('__PX__', str(minimo_px or 0)).replace('__TAM__', tamano)
            + extra + 'sinErrores();')

    def test_escritorio_1440(self):
        self.sembrar_largo()
        self.medir('1440x900', minimo_pct=55)

    def test_laptop_1366(self):
        self.sembrar_largo()
        self.medir('1366x768', minimo_pct=55)

    def test_laptop_con_zoom_125_sigue_en_dos_columnas(self):
        self.sembrar_largo()
        self.medir('1093x614', minimo_pct=55, extra="""
            // 1366 px con zoom 125 % ya no cae en «modo celular»: la lista sigue a la vista, reducida a una tira.
            if (!document.querySelector('.o_za.o_ancha.o_lista_compacta') || ancho('.o_za_col_cola') !== 72) { throw new Error('La lista va reducida a 72 px: ' + ancho('.o_za_col_cola')); }
            if (!visible(document.querySelector('.o_za_tarjeta.o_abierta .o_za_tarjeta_avatar'))) { throw new Error('La tira muestra las iniciales'); }
            document.querySelector('.o_za_lista_alternar').click();
            await esperar(() => ancho('.o_za_col_cola') >= 300 && visible(document.querySelector('.o_za_buscador')), 'la lista entera otra vez');
            document.querySelector('.o_za_lista_alternar').click();
            await esperar(() => ancho('.o_za_col_cola') === 72, 'la tira otra vez');
        """)

    def test_laptop_con_zoom_150(self):
        self.sembrar_largo()
        self.medir('911x512', minimo_pct=55, extra="""
            if (!document.querySelector('.o_za.o_ancha.o_lista_compacta')) { throw new Error('A 911 px sigue en dos columnas'); }
            // Con la ficha abierta el chat sigue usable (la cabecera y las herramientas se compactan a sus íconos).
            document.querySelector('.o_za_ficha_datos').click();
            await esperar(() => document.querySelector('.o_za_lado_ficha'), 'la ficha');
            await pausa(300);
            if (ancho('.o_za_detalle_principal') < 400 || alto('.o_za_detalle_cuerpo') < 0.5 * alto('.o_za')) { throw new Error('Con la ficha, el chat: ' + ancho('.o_za_detalle_principal') + '×' + alto('.o_za_detalle_cuerpo')); }
            sinScrollDeLado('la ficha a 911');
        """)

    def test_celular_390(self):
        self.sembrar_largo()
        self.medir('390x844', minimo_px=540, tactil=True, extra="""
            if (!document.querySelector('.o_za.o_estrecha')) { throw new Error('A 390 px es el celular'); }
            // Las herramientas viven en la hoja del «+» (no en una fila que se desliza): con su nombre y todas a un toque.
            if (visible(document.querySelector('.o_za_ch_chips'))) { throw new Error('La fila de herramientas no va a la vista en el celular'); }
            document.querySelector('.o_za_caja_mas_boton').click();
            const hoja = await esperar(() => { const h = document.querySelector('.o_za_ch_chips.o_cajon_abierto'); return visible(h) && h; }, 'la hoja de herramientas');
            for (const nombre of ['Rápidas', 'Sugerir', 'Cotización', 'Foto', 'Envío', 'Enlace de pago', 'Adjuntar', 'Nota interna', 'Programar']) {
                if (!texto(hoja).includes(nombre)) { throw new Error('En la hoja falta «' + nombre + '»: ' + texto(hoja)); }
            }
            for (const b of hoja.querySelectorAll('button')) {
                const r = b.getBoundingClientRect();
                if (r.height < 44 || r.width < 44) { throw new Error('Un botón de la hoja mide menos de 44 px: ' + texto(b)); }
            }
            dentroDeLaPantalla('#o_za_texto', 'Con la hoja abierta');
            // «Rápidas» flota sobre la caja: no saca la caja de la pantalla.
            hoja.querySelector('.o_za_ch_rapidas').click();
            await esperar(() => document.querySelector('.o_za_ch_lista_rapidas'), 'las rápidas');
            if (visible(document.querySelector('.o_za_ch_chips'))) { throw new Error('Al elegir una herramienta la hoja se cierra'); }
            dentroDeLaPantalla('#o_za_texto', 'Con «Rápidas»');
            if (alto('.o_za_detalle_cuerpo') < 540) { throw new Error('«Rápidas» no le quita alto al chat: ' + alto('.o_za_detalle_cuerpo')); }
            document.querySelector('.o_za_caja_mas_boton').click();
            (await esperar(() => document.querySelector('.o_za_ch_chips.o_cajon_abierto .o_za_funcion_caja_boton[data-funcion=tres_versiones]'), 'Sugerir en la hoja')).click();
            await esperar(() => document.querySelector('.o_za_versiones'), '«Sugerir»');
            dentroDeLaPantalla('#o_za_texto', 'Con «Sugerir»');
            document.querySelector('.o_za_funcion_caja_boton[data-funcion=tres_versiones]').click();
            // El 👤 se ve en el celular y abre la ficha a pantalla completa, con ← para volver al chat.
            const persona = document.querySelector('.o_za_ficha_datos');
            if (!visible(persona)) { throw new Error('El 👤 no se ve en el celular'); }
            persona.click();
            const ficha = await esperar(() => document.querySelector('.o_za_lado_ficha'), 'la ficha');
            const rf = ficha.getBoundingClientRect();
            if (rf.width < window.innerWidth - 1 || rf.height < window.innerHeight - 1) { throw new Error('La ficha ocupa toda la pantalla: ' + rf.width + '×' + rf.height); }
            // «Atrás» del teléfono cierra SOLO la ficha (antes se llevaba también el chat).
            await pausa(300);
            history.back();
            await esperar(() => !document.querySelector('.o_za_lado_ficha'), 'que «atrás» cierre la ficha');
            await pausa(300);
            if (!document.querySelector('.o_za_detalle') || !texto(document.querySelector('.o_za_detalle h2')).includes('Rosa')) { throw new Error('«Atrás» se llevó también el chat'); }
            // «⋯» y la etiqueta de venta son hojas que caben en la pantalla.
            document.querySelector('.o_za_mas_acciones').click();
            const menu = await esperar(() => { const m = document.querySelector('.o_za_menu_acciones'); return visible(m) && m; }, 'el menú ⋯');
            await pausa(350);   // la hoja sube con una animación corta
            if (menu.getBoundingClientRect().bottom > window.innerHeight + 1 || menu.getBoundingClientRect().top < 0) { throw new Error('«⋯» no cabe en la pantalla'); }
            document.querySelector('.o_za_mas_acciones').click();
            document.querySelector('.o_za_etiqueta_boton').click();
            const etiquetas = await esperar(() => document.querySelector('.o_za_etiqueta_menu'), 'las etiquetas');
            await pausa(350);
            const re = etiquetas.getBoundingClientRect();
            if (re.bottom > window.innerHeight + 1 || re.top < 0) { throw new Error('Las etiquetas no caben en la pantalla'); }
            document.querySelector('.o_za_etiqueta_boton').click();
            // La barra de abajo: Lista y Resultados (sin Ráfaga ni Nuevo).
            document.querySelector('.o_za_volver').click();
            const nav = await esperar(() => document.querySelector('.o_za_nav_inferior'), 'la barra de abajo');
            const items = [...nav.querySelectorAll('.o_za_nav_item')].map(texto).join('|');
            // («Lote» sale solo con el envío masivo encendido, como en estas pruebas.)
            if (items.replace('|Mis pedidos', '') !== 'Clientes|Resultados') { throw new Error('La barra de abajo: ' + items); }
            // «Clientes · Resultados» UNA sola vez en el celular: solo la barra de abajo (sin pestañas arriba).
            if (document.querySelector('.o_za_barra, .o_za_pestana')) { throw new Error('En el celular no hay pestañas arriba'); }
            const veces = (palabra) => [...document.querySelectorAll('.o_za button, .o_za a')].filter((b) => visible(b) && texto(b) === palabra).length;
            if (veces('Clientes') !== 1 || veces('Resultados') !== 1) { throw new Error('Una sola vez: Clientes ' + veces('Clientes') + ', Resultados ' + veces('Resultados')); }
        """)

    def test_celular_360(self):
        self.sembrar_largo()
        self.medir('360x740', minimo_px=440, tactil=True)

    def test_celular_con_el_teclado_abierto(self):
        self.sembrar_largo()
        self.medir('390x508', minimo_px=200, tactil=True)
