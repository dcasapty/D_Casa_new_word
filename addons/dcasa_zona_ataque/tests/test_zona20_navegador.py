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
import base64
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

from .test_pantalla_comun import PERSONA, PantallaCase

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


class Zona20Case(PantallaCase):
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
        self.assertTrue(base64)
