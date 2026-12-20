"""Lo común de las pruebas de la pantalla de la Zona en el navegador: personas, el QR conectado, un Worker de Juan FALSO
(nada sale a internet), clientes con su caso y las ayudas de JavaScript.

A diferencia de ``ZaCase`` (que es un ``TransactionCase`` con el reloj congelado), aquí se usa ``HttpCase`` con el reloj
real: Chromium y el servidor viven al mismo tiempo. Solo se simula lo que no existe en las pruebas: el Worker.
"""
import itertools
import os
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.tests.common import TOKEN_ODOO, TOKEN_WORKER, URL_WORKER, respuesta_http
from odoo.addons.dcasa_sofia.tests.test_sofia_qr import DIAS, SALUD_QR
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.tests import HttpCase, new_test_user

_ids = itertools.count(1)
_celulares = itertools.count(1)
URL = '/odoo/zona-de-ataque'
PERSONA, PERSONA2, GERENTE, VENDEDORA = 'za_ui_persona', 'za_ui_persona2', 'za_ui_gerente', 'za_ui_vendedora'
TEXTO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cotización de la cama?"
# Lo que contesta el Worker de Juan de mentira cuando le piden tres versiones del mensaje (``/odoo/sugerir``).
VERSIONES = [
    {'tono': 'suave', 'texto': 'Hola, ¿cómo vas? Te escribo por si te quedó alguna duda; sin apuro.'},
    {'tono': 'medio', 'texto': "Hola, soy Hillary de D'CASA. ¿Pudiste ver la cotización? Con gusto te ayudo a cerrarla."},
    {'tono': 'directo', 'texto': '¿Te la separo hoy? Dime y te mando cómo pagar.'},
]
CUERPO_SUGERIR = {'ok': True, 'modelo': 'prueba', 'avisos': [], 'versiones': VERSIONES}

# Ayudas para el código que corre en el navegador (mismo patrón que las pruebas de Sofía y de Conversaciones).
ESPERAR = """
const esperar = async (fn, que, ms = 20000) => {
    const inicio = Date.now();
    while (Date.now() - inicio < ms) {
        const r = fn();
        if (r) { return r; }
        await new Promise((ok) => setTimeout(ok, 100));
    }
    throw new Error('Zona: no apareció ' + que);
};
const pausa = (ms = 80) => new Promise((ok) => setTimeout(ok, ms));
const aqui = (selector, texto) => [...document.querySelectorAll(selector)].find((e) => !texto || e.textContent.includes(texto));
const visible = (el) => {
    if (!el) { return false; }
    const r = el.getBoundingClientRect();
    const e = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && e.visibility !== 'hidden' && e.display !== 'none';
};
const texto = (el) => (el ? el.textContent.replace(/\\s+/g, ' ').trim() : '');
const escribir = async (el, valor) => {
    el.focus();
    el.value = valor;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    await pausa(60);
};
const sinErrores = () => {
    const error = document.querySelector('.o_error_dialog, .o_dialog .modal-body .alert-danger');
    if (error) { throw new Error('Salió un error: ' + error.textContent.trim().slice(0, 300)); }
};
const tarjetas = () => [...document.querySelectorAll('.o_za_tarjeta')];
const de = (nombre) => tarjetas().find((t) => texto(t.querySelector('.o_za_cliente')).includes(nombre));
const abrir = async (nombre) => {
    const tarjeta = await esperar(() => de(nombre), 'la tarjeta de ' + nombre);
    tarjeta.click();
    await esperar(() => texto(document.querySelector('.o_za_detalle h2')).includes(nombre)
        && document.querySelector('.o_za_chat') && !document.querySelector('.o_za_detalle .o_za_esqueleto'),
        'el detalle de ' + nombre);
    await pausa(150);
};
const modulo = (nombre) => odoo.loader.modules.get('@dcasa_zona_ataque/pantalla/js/' + nombre);
const za = () => modulo('store').ZaStore.actual;
// «Nuevo cliente» y «Ráfaga» salieron de la pantalla (pedido del dueño, 2026-12-20; ``oculta`` en ``funciones.js``): sus
// componentes y sus métodos siguen, y estas pruebas los siguen cuidando: ``atajo`` las vuelve a mostrar SOLO en la prueba.
const mostrarOculta = async (id) => {
    await esperar(() => za() && !za().cargando, 'la pantalla lista');
    const conocida = modulo('funciones').FUNCIONES_CONOCIDAS.find((f) => f.id === id);
    if (conocida && conocida.oculta) {
        conocida.oculta = false;
        za().estado = { ...za().estado };
    }
};
const atajo = async (id) => {
    const sel = '.o_za_atajo[data-funcion=' + id + ']';
    if (document.querySelector(sel)) { return document.querySelector(sel); }
    await mostrarOculta(id);
    return esperar(() => document.querySelector(sel), 'el botón ' + id);
};
const abrirMasFiltros = async () => {
    const mas = await esperar(() => document.querySelector('.o_za_chip_mas'), '«Más» de los filtros');
    if (mas.getAttribute('aria-expanded') !== 'true') { mas.click(); }
    await esperar(() => document.querySelector('.o_za_menu_filtros'), 'el menú de filtros');
};
const filtro = async (clave) => {
    const sel = '.o_za_chip[data-filtro=' + clave + ']';
    if (!document.querySelector(sel)) { await abrirMasFiltros(); }
    return esperar(() => document.querySelector(sel), 'el filtro ' + clave);
};
// La pantalla abre en «Míos» (pedido del dueño, 2026-12-19); Gerencia, que no tiene casos suyos, toca «Míos» para ver a todos.
const verTodos = async () => {
    const mios = await esperar(() => document.querySelector('.o_za_chips .o_za_chip[data-filtro=mios]'), 'el filtro «Míos»');
    if (mios.getAttribute('aria-pressed') === 'true') { mios.click(); }
    await esperar(() => !document.querySelector('.o_za_chip.o_activa'), 'sin filtros');
};
const sinScrollDeLado = (donde) => {
    if (document.documentElement.scrollWidth > window.innerWidth + 1 || document.body.scrollWidth > window.innerWidth + 1) {
        throw new Error('Hay scroll de lado en ' + donde + ': ' + document.documentElement.scrollWidth + ' > ' + window.innerWidth);
    }
};
"""

# El contraste de lo que se lee (WCAG): luz de un color, el fondo que de verdad tiene un elemento y la razón entre los dos.
CONTRASTE = """
const luz = (cadena) => {
    const p = (cadena.match(/rgba?\\(([^)]+)\\)/) || ['', '0,0,0'])[1].split(/[,\\s/]+/).filter(Boolean).map(Number);
    const c = p.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const fondoDe = (el) => {
    for (let p = el; p; p = p.parentElement) {
        const c = getComputedStyle(p).backgroundColor;
        const alfa = (c.match(/rgba\\([^)]*,\\s*([\\d.]+)\\)/) || [])[1];
        if (c && c !== 'transparent' && (alfa === undefined || Number(alfa) > 0.5)) { return c; }
    }
    return 'rgb(255, 255, 255)';
};
const contraste = (el) => {
    const a = luz(getComputedStyle(el).color), b = luz(fondoDe(el));
    return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
};
// Cada texto de estos, mientras se ve, tiene que leerse (AA: 4.5 para lo normal y 3 para lo grande).
const leible = (selectores) => {
    const malos = [];
    let vistos = 0;
    for (const [selector, minimo] of selectores) {
        for (const el of document.querySelectorAll(selector)) {
            if (!visible(el) || !el.textContent.trim()) { continue; }
            vistos++;
            const razon = contraste(el);
            if (razon < minimo) { malos.push(selector + ' «' + texto(el).slice(0, 30) + '» ' + razon.toFixed(2) + ' (' + getComputedStyle(el).color + ' sobre ' + fondoDe(el) + ')'); }
        }
    }
    if (malos.length) { throw new Error('Se lee mal: ' + malos.join(' | ')); }
    return vistos;
};
"""


class PantallaCase(HttpCase):
    """Personas, vendedora, el QR conectado, un Worker falso y clientes de la Zona."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ajustes = cls.env['dcasa.juan.ajustes'].obtener()
        # Todo el día, todos los días: lo que se prueba aquí no depende de la hora (el horario se prueba aparte).
        cls.ajustes.write({'horario_inicio': 0.0, 'horario_fin': 23.99, 'qr_seguimiento_activo': True,
                           'qr_minutos_entre_primeros': 0, 'qr_primeros_por_dia': 0, 'qr_dias_sin_repetir': 30,
                           'reparto_activa_minutos': 0, 'reparto_nadie_de_noche': False, **dict.fromkeys(DIAS, True)})
        if 'horario_fin_domingo' in cls.ajustes._fields:
            cls.ajustes.horario_fin_domingo = 0.0
        cls.persona = new_test_user(cls.env, login=PERSONA, name='Pamela Zona',
                                    groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.persona2 = new_test_user(cls.env, login=PERSONA2, name='Pilar Zona',
                                     groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.gerente = new_test_user(cls.env, login=GERENTE, name='Gema Gerente',
                                    groups='base.group_user,sales_team.group_sale_manager')
        cls.vendedora = new_test_user(cls.env, login=VENDEDORA, name='Hillary Gómez',
                                      groups='base.group_user,sales_team.group_sale_salesman')
        cls.producto = cls.env['product.product'].create({'name': 'Cama de prueba de la pantalla', 'list_price': 300.0})
        cls.Caso = cls.env['dcasa.za.caso']
        cls.Conversacion = cls.env['dcasa.conversacion']
        cls.Mensaje = cls.env['dcasa.mensaje']

    def setUp(self):
        super().setUp()
        entorno = patch.dict(os.environ, {'JUAN_URL': URL_WORKER, 'JUAN_WORKER_TOKEN': TOKEN_WORKER,
                                          'JUAN_ODOO_TOKEN': TOKEN_ODOO, 'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.llamadas = []
        self.cuerpo_sugerir = CUERPO_SUGERIR   # cada prueba lo cambia para simular que Juan no contesta
        parche = patch('requests.request', side_effect=self._worker)
        parche.start()
        self.addCleanup(parche.stop)
        # La firma de estas pruebas es la de antes (la vendedora de origen: «Escribes como Hillary»), como en ``ZaCase``
        # (``FIRMA_POR_USUARIO``); la regla por usuario se prueba en ``test_firma_por_usuario``.
        self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).write({'firma_por_usuario': False})
        # La ráfaga se ofrece solo con «Clientes por hora» (2026-12-19): estas pruebas la tienen encendida; cada prueba
        # de la ráfaga pone su propio tope.
        if not self.env['dcasa.za.ajustes'].obtener().rafaga_por_hora:
            self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).rafaga_por_hora = 20
        # La espera de 48 y 72 horas entre un seguimiento y el siguiente queda apagada, como en ``ZaCase``: estas
        # pruebas de pantalla mandan varios mensajes seguidos a un mismo cliente y no tratan de la espera.
        for nombre in ('HORAS_DEL_PRIMER_SEGUIMIENTO', 'HORAS_DEL_SEGUNDO_SEGUIMIENTO'):
            espera = patch.object(R, nombre, 0)
            espera.start()
            self.addCleanup(espera.stop)

    def _worker(self, metodo, url, **kw):
        """El Worker de Juan de mentira: el QR conectado, la guardia de salida que deja pasar y envíos que salen bien."""
        ruta = url.removeprefix(URL_WORKER)
        self.llamadas.append((metodo, ruta, kw.get('json')))
        if ruta == '/odoo/salud':
            return respuesta_http(SALUD_QR)
        if ruta == '/odoo/enviar':
            return respuesta_http({'ok': True, 'id_mensaje': f'wamid.pantalla.{next(_ids)}'})
        if ruta == '/odoo/revisar':
            texto = (kw.get('json') or {}).get('texto', '')
            return respuesta_http({'ok': True, 'texto': texto, 'quitado': [], 'avisos': []})
        if ruta == '/odoo/sugerir':
            return respuesta_http(self.cuerpo_sugerir() if callable(self.cuerpo_sugerir) else self.cuerpo_sugerir)
        return respuesta_http({'ok': True})

    def envios_al_worker(self):
        return [j for m, r, j in self.llamadas if r == '/odoo/enviar']

    # ------------------------------------------------------------------
    # Datos
    # ------------------------------------------------------------------

    def cliente(self, nombre, temperatura=CRM.CALIENTE, horas=30, cotizar=False, motivo='caliente', persona=False,
                con_oficial=True, no_contactar=False):
        """Un cliente del WhatsApp oficial ya pasado a la Zona; devuelve su caso (``persona``: a quién le tocó; sin
        ella, no es de nadie: queda «libre»)."""
        celular = f'6{next(_celulares):07d}'
        ahora = fields.Datetime.now()
        partner = self.env['res.partner'].create({
            'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}', 'email': f'{celular}@example.com',
            'dcasa_no_contactar': no_contactar})
        ultimo = ahora - timedelta(hours=horas)
        conv = self.Conversacion.create({
            'canal': 'whatsapp_cloud', 'id_externo': f'507{celular}', 'partner_id': partner.id, 'estado': 'bot',
            'ultimo_mensaje_cliente': ultimo, 'ultimo_mensaje_autor': 'bot', 'ultima_actividad': ultimo})
        lead = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': 'WhatsApp (API oficial): cama queen', 'type': 'opportunity', 'partner_id': partner.id,
            'user_id': self.vendedora.id, 'dcasa_temperatura': temperatura})
        conv.oportunidad_id = lead
        conv.seguimiento_proximo = False
        if con_oficial:
            for i, (autor, texto) in enumerate((('cliente', 'Buenas, ¿cuánto cuesta la cama queen?'),
                                                ('bot', 'Hola, con gusto. Te armo una cotización.'),
                                                ('cliente', 'Sí por favor, y si hacen entrega'))):
                self.Conversacion._registrar_mensaje(self.datos(texto, 'whatsapp_cloud', conv.id_externo, autor,
                                                                ultimo - timedelta(minutes=10 - i)))
        if cotizar:
            self.env['sale.order'].create({
                'partner_id': partner.id, 'opportunity_id': lead.id, 'user_id': self.vendedora.id,
                'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})]})
        return self.Caso._abrir(partner, motivo, lead=lead, oficial=conv, texto='Preguntó y no cerró.',
                                persona=persona or self.env['res.users'])

    def datos(self, texto, canal, id_externo, autor, ts):
        return {'canal': canal, 'id_externo': id_externo, 'id_mensaje': f'wamid.pantalla.{next(_ids)}',
                'direccion': 'entrante' if autor == 'cliente' else 'saliente', 'autor': autor, 'texto': texto,
                'ts': ts.replace(microsecond=0), 'nombre': None, 'celular': None, 'adjuntos': []}

    def la_zona_escribe(self, caso, texto=TEXTO, usuario=None):
        """La persona le escribe primero por el QR (por la API de verdad): crea el chat del QR del caso."""
        return self.Caso.with_user(usuario or self.persona).za_enviar(caso.id, texto)

    def el_cliente_contesta(self, caso, texto='Hola, sí me interesa', minutos=0):
        """El cliente contesta por el QR: el caso pasa a «Respondió» y sube al tope de la cola."""
        chat = caso.sudo().conversacion_id
        ts = fields.Datetime.now() - timedelta(minutes=minutos)
        self.Conversacion._registrar_mensaje(self.datos(texto, 'whatsapp_qr', chat.id_externo, 'cliente', ts))
        chat.sudo().write({'ultimo_mensaje_cliente': ts, 'ultimo_mensaje_autor': 'cliente', 'ultima_actividad': ts})

    def soltar(self, caso):
        """Nadie tiene el caso (ni el candado de turno)."""
        caso.sudo().write({'reclamado_por': False, 'reclamado_hasta': False, 'atiende': 'espera'})

    # ------------------------------------------------------------------
    # El navegador
    # ------------------------------------------------------------------

    def navegador(self, codigo, login=PERSONA, url=URL, timeout=150, cookies=None):
        """Corre ``codigo`` (JavaScript) con la pantalla abierta; cualquier error o ``console.error`` hace fallar la prueba."""
        self.env.cr.flush()
        envoltura = ('(async () => {\n' + codigo + '\nconsole.log("test successful");\n})()'
                     '.catch((e) => console.error(e.stack || e.message || e));')
        self.browser_js(url, ESPERAR + CONTRASTE + envoltura, ready='odoo.isReady', login=login, timeout=timeout,
                        cookies=cookies)
