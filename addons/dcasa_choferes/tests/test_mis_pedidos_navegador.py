# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""«Mis pedidos» en Chromium de verdad: los cuadros, las dos pestañas, el problema primero y en rojo, un solo botón, el
buscador, «Ver días anteriores», tocar el cuadro (la Zona o Conversaciones) y el celular. Datos inventados.

``TestCapturasDeMisPedidos``: solo con ``DCASA_CAPTURAS_DIR`` y Playwright de Node; deja ``mis_pedidos_mandar_a_caja.png``."""
import base64
import io
import itertools
import os
import unittest
from datetime import timedelta
from unittest.mock import patch

from PIL import Image, ImageDraw

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import TOKEN_ODOO, TOKEN_WORKER, URL_WORKER, respuesta_http
from odoo.addons.dcasa_zona_ataque.tests.test_linea_del_pedido_navegador import CapturasMixin, recibo
from odoo.addons.dcasa_zona_ataque.tests.test_pantalla_comun import CONTRASTE, ESPERAR
from odoo.tests import HttpCase, tagged

from .test_mis_pedidos import MisPedidosComun

_celulares = itertools.count(1)
AYUDAS = """
const cuadros = (dentro = '.o_mp') => [...document.querySelectorAll(dentro + ' .o_mp_cuadro')];
const cuadro = (nombre) => cuadros().find((c) => texto(c).includes(nombre));
const falla = (que) => { throw new Error(que); };
const lista = () => esperar(() => cuadros().length && !document.querySelector('.o_mp .fa-spin'), 'los cuadros');
"""


@tagged('post_install', '-at_install')
class TestMisPedidosNavegador(MisPedidosComun, HttpCase):

    def setUp(self):
        super().setUp()
        entorno = patch.dict(os.environ, {'JUAN_URL': URL_WORKER, 'JUAN_WORKER_TOKEN': TOKEN_WORKER,
                                          'JUAN_ODOO_TOKEN': TOKEN_ODOO})
        entorno.start()
        self.addCleanup(entorno.stop)
        worker = patch('requests.request', side_effect=lambda *a, **k: respuesta_http({'ok': True}))
        worker.start()
        self.addCleanup(worker.stop)
        self.de_la_zona(self.pedido_envio)                              # le toca: mandar al chofer
        self.de_la_zona(self.pedido_sin)                                # le toca: elegir entrega
        self.vendio(self.pedido_retiro, self.zona)                      # en manos de otros, sin caso
        self.mensaje_con_foto(self.cliente_retiro)
        self.malo = self.de_la_zona(self.cotizacion(self.cliente_flete))  # el problema
        self.comprobante(self.malo, 'rechazado')
        for cliente, dias in (('Marta Entregada', 0), ('Nora Antigua', 40)):
            pedido, salida = self.venta(self.cliente(cliente), [(self.mesa, 1)], self.metodo_retiro)
            self.vendio(pedido, self.zona)
            self.validar(salida)
            salida.date_done = fields.Datetime.now() - timedelta(days=dias)

    def navegar(self, codigo, login='zona_choferes', url='/odoo/mis-pedidos', cookies=None):
        self.env.cr.flush()
        self.browser_js(url, ESPERAR + CONTRASTE + AYUDAS + '(async () => {\n' + codigo
                        + '\nsinErrores();\nconsole.log("test successful");\n})().catch((e) => console.error(e.stack || e));',
                        ready='odoo.isReady', login=login, timeout=180, cookies=cookies)

    LEER = """leible([['.o_mp h1', 3], ['.o_mp h2', 4.5], ['.o_mp_cliente', 4.5], ['.o_mp_linea', 4.5], ['.o_mp_motivo', 4.5],
                       ['.o_mp_boton', 4.5], ['.o_mp_estado', 4.5], ['.o_mp_pestanas button', 4.5], ['.o_mp_cuantos', 4.5]]);"""

    def test_la_pagina_en_la_computadora(self):
        self.browser_size = '1440x900'
        self.navegar("""
            await lista();
            const pestanas = [...document.querySelectorAll('.o_mp_pestanas button')].map(texto);
            if (pestanas.join('|') !== 'Activos 4|Entregados hoy 1') { falla('Las pestañas: ' + pestanas.join('|')); }
            const secciones = [...document.querySelectorAll('.o_mp_seccion h2')].map(texto);
            if (secciones.join('|') !== 'Te toca a ti 3|En manos de otros 1') { falla('Las secciones: ' + secciones.join('|')); }
            // El problema primero, en rojo, con su motivo y su botón.
            const primero = cuadros()[0];
            if (!primero.classList.contains('o_mp_problema') || !texto(primero).includes('Caja lo rechazó: no se lee')
                || texto(primero.querySelector('.o_mp_boton')) !== 'Pedir otra foto') { falla('El primero: ' + texto(primero)); }
            for (const c of cuadros()) {
                // Abajo, UNA sola cosa; y nada de número de pedido.
                if (c.querySelectorAll('.o_mp_boton, .o_mp_estado').length !== 1) { falla('Más de una cosa abajo: ' + texto(c)); }
                if (/S\\d{4,}/.test(texto(c))) { falla('Sale el número: ' + texto(c)); }
            }
            const envio = cuadro('PRUEBA ENVIO');
            if (!texto(envio).includes('La Chorrera') || !texto(envio).includes('$')) { falla('Falta el destino o el monto: ' + texto(envio)); }
            """ + self.LEER + """
            sinScrollDeLado('Mis pedidos');
            // Entregados hoy, días anteriores.
            document.querySelector('[data-pestana=hoy]').click();
            await esperar(() => cuadro('Marta Entregada'), 'la de hoy');
            if (!/Entregado, \\d{1,2}:\\d\\d [AP]M/.test(texto(cuadro('Marta Entregada')))) { falla('La hora: ' + texto(cuadro('Marta Entregada'))); }
            if (cuadro('Nora Antigua')) { falla('Lo viejo no sale hasta pedirlo'); }
            document.querySelector('.o_mp_anteriores').click();
            await esperar(() => document.querySelector('[data-dia] .o_mp_cuadro') && cuadro('Nora Antigua'), 'los días anteriores');
            """ + self.LEER + """
            // El buscador encuentra lo viejo.
            await escribir(document.querySelector('.o_mp_buscar input'), 'nora');
            await esperar(() => document.querySelector('.o_mp_encontrados') && cuadros().length === 1 && cuadro('Nora Antigua'), 'el encontrado');
            await escribir(document.querySelector('.o_mp_buscar input'), 'nadie se llama así');
            await esperar(() => document.querySelector('.o_mp_encontrados .o_mp_vacio'), 'sin resultados');
            await escribir(document.querySelector('.o_mp_buscar input'), '');
            await esperar(() => document.querySelector('.o_mp_pestanas'), 'de vuelta en las pestañas');
        """)

    def test_los_botones(self):
        self.mario.estado = 'suspendido'
        self.browser_size = '1440x900'
        self.navegar("""
            await lista();
            cuadro('PRUEBA ENVIO').querySelector('.o_mp_boton').click();
            await esperar(() => texto(document.querySelector('.o_mp_exito')).includes('quedó con Luis'), 'que se mandó');
            const aviso = document.querySelector('.o_mp_avisar');
            if (!aviso || !aviso.href.startsWith('https://api.whatsapp.com/')) { falla('Falta el enlace para avisarle al chofer'); }
            await esperar(() => texto(cuadro('PRUEBA ENVIO')).includes('Con el chofer') && !cuadro('PRUEBA ENVIO').querySelector('.o_mp_boton'), 'que pasó a otros');
            // Elegir entrega: retira en la tienda.
            cuadro('SIN METODO').querySelector('.o_mp_boton').click();
            (await esperar(() => document.querySelector('.o_mp_opcion[data-entrega=retiro]'), 'la ventana de la entrega')).click();
            await esperar(() => !document.querySelector('.o_mp_opcion') && texto(cuadro('SIN METODO')).includes('Retiro en tienda'), 'que retira');
            // Pedir otra foto: el mensaje ya escrito, y se puede cancelar sin mandar nada.
            document.querySelector('.o_mp_problema .o_mp_boton').click();
            const caja = await esperar(() => document.querySelector('.o_mp_texto'), 'el mensaje');
            if (!caja.value.includes('otra foto')) { falla('El mensaje: ' + caja.value); }
            leible([['.o_mp_ventana .o_mp_motivo', 4.5], ['.o_mp_confirmar', 4.5]]);
            document.querySelector('.modal .btn-close').click();
            await esperar(() => !document.querySelector('.o_mp_texto'), 'que se cerró');
        """)

    def test_mandar_a_caja_escoge_la_foto_del_chat(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente('Rosa Comprobante')))
        mensaje = self.mensaje_con_foto(orden.partner_id, ts=fields.Datetime.now() + timedelta(seconds=30))
        orden.sudo().dcasa_za_caso_id.conversacion_oficial_id = mensaje.conversacion_id
        self.navegar("""
            await lista();
            cuadro('Rosa Comprobante').querySelector('.o_mp_boton').click();
            await esperar(() => document.querySelector('.o_mp_foto_chat[aria-checked=true] img'), 'la foto escogida');
            [...document.querySelectorAll('.o_mp_formas button')].find((b) => texto(b) === 'Yappy').click();
            await pausa();
            document.querySelector('.o_mp_confirmar').click();
            await esperar(() => texto(cuadro('Rosa Comprobante')).includes('Caja revisa el pago'), 'que está en Caja');
        """)
        comprobante = self.env['dcasa.za.comprobante'].search([('orden_id', '=', orden.id)])
        self.assertEqual((comprobante.mensaje_id, comprobante.forma, comprobante.enviado_por),
                         (mensaje, 'yappy', self.zona))

    def test_tocar_el_cuadro_abre_la_zona(self):
        self.navegar("""
            await lista();
            cuadro('PRUEBA ENVIO').querySelector('.o_mp_cliente').click();
            await esperar(() => texto(document.querySelector('.o_za_detalle h2')).includes('PRUEBA ENVIO'), 'el cliente en la Zona');
        """)

    def test_tocar_el_cuadro_con_el_caso_cerrado_abre_conversaciones(self):
        """El cliente ya compró y su caso se cerró: en la Zona no se le puede escribir; se abre su chat."""
        self.mensaje_con_foto(self.cliente_envio)
        self.pedido_envio.sudo().dcasa_za_caso_id.write({'etapa': 'cerrado', 'cerrado_en': fields.Datetime.now()})
        self.navegar("""
            await lista();
            cuadro('PRUEBA ENVIO').querySelector('.o_mp_cliente').click();
            await esperar(() => !document.querySelector('.o_mp') && !document.querySelector('.o_za_detalle')
                && document.body.textContent.includes('CLIENTE DE PRUEBA ENVIO') && document.body.textContent.includes('Listo, ya pagué'), 'la conversación del cliente');
        """)

    FICHAS = """
            const fichas = () => [...document.querySelectorAll('.o_mp_ficha')];
            const ficha = (nombre) => fichas().find((f) => texto(f).startsWith(nombre));
            const apretadas = () => fichas().filter((f) => f.getAttribute('aria-pressed') === 'true').map(texto).join('|');
    """

    def test_las_fichas_filtran_por_lo_que_toca_hacer(self):
        self.browser_size = '1440x900'
        self.navegar(self.FICHAS + """
            await lista();
            const todas = 'Todos 4|Caja lo rechazó 1|Elegir entrega 1|Mandar al chofer 1|Listo para retirar en la tienda 1';
            if (fichas().map(texto).join('|') !== todas) { falla('Las fichas: ' + fichas().map(texto).join('|')); }
            if (apretadas() !== 'Todos 4') { falla('Al entrar se ven todos: ' + apretadas()); }
            // Tocar una ficha filtra.
            ficha('Mandar al chofer').click();
            await esperar(() => cuadros().length === 1 && cuadro('PRUEBA ENVIO') && apretadas() === 'Mandar al chofer 1', 'solo lo que va al chofer');
            if (texto(document.querySelector('.o_mp_pestanas button')) !== 'Activos 4') { falla('La pestaña sigue contando todo'); }
            leible([['.o_mp_ficha', 4.5], ['.o_mp_ficha.o_activa', 4.5]]);
            sinScrollDeLado('Mis pedidos con las fichas');
            // Otra ficha: cambia el filtro (una sola a la vez).
            ficha('Elegir entrega').click();
            await esperar(() => cuadros().length === 1 && cuadro('SIN METODO') && apretadas() === 'Elegir entrega 1', 'solo lo que falta elegir');
            // Se recuerda al cambiar de pestaña…
            document.querySelector('[data-pestana=hoy]').click();
            await esperar(() => cuadro('Marta Entregada') && !fichas().length, 'entregados hoy, sin fichas');
            document.querySelector('[data-pestana=activos]').click();
            await esperar(() => cuadros().length === 1 && apretadas() === 'Elegir entrega 1', 'el filtro sigue');
            if (window.sessionStorage.getItem('dcasa_choferes.mis_pedidos.filtro') !== 'hacer_entrega') { falla('No se guardó en la sesión'); }
            // …y tocarla otra vez lo quita.
            ficha('Elegir entrega').click();
            await esperar(() => cuadros().length === 4 && apretadas() === 'Todos 4', 'todos otra vez');
            if (window.sessionStorage.getItem('dcasa_choferes.mis_pedidos.filtro') !== null) { falla('El filtro quitado no se recuerda'); }
            // «Todos» también lo quita.
            ficha('Caja lo rechazó').click();
            await esperar(() => cuadros().length === 1 && cuadros()[0].classList.contains('o_mp_problema'), 'solo el problema');
            ficha('Todos').click();
            await esperar(() => cuadros().length === 4, 'todos con «Todos»');
            // Hecho lo último de una ficha, la ficha se va y se ven todos (no una página vacía).
            ficha('Mandar al chofer').click();
            await esperar(() => cuadros().length === 1, 'solo lo que va al chofer');
            cuadro('PRUEBA ENVIO').querySelector('.o_mp_boton').click();
            await esperar(() => !ficha('Mandar al chofer') && cuadros().length === 4 && apretadas() === 'Todos 4', 'que la ficha se fue');
        """)

    def test_las_fichas_se_recuerdan_al_volver_a_entrar(self):
        """El filtro escogido sigue en la sesión del navegador: se entra ya filtrado."""
        self.navegar(self.FICHAS + """
            await lista();
            // Un filtro que ya no existe no esconde nada.
            window.sessionStorage.setItem('dcasa_choferes.mis_pedidos.filtro', 'no_existe');
            const accion = odoo.__WOWL_DEBUG__.root.env.services.action;
            await accion.doAction('dcasa_choferes.accion_mis_pedidos', { clearBreadcrumbs: true });
            await esperar(() => cuadros().length === 4 && apretadas() === 'Todos 4', 'un filtro que no existe: todos');
            window.sessionStorage.setItem('dcasa_choferes.mis_pedidos.filtro', 'hacer_entrega');
            await accion.doAction('dcasa_choferes.accion_mis_pedidos', { clearBreadcrumbs: true });
            await esperar(() => cuadros().length === 1 && cuadro('SIN METODO') && apretadas() === 'Elegir entrega 1', 'entra filtrado');
        """)

    def test_las_fichas_de_noche_y_en_el_celular(self):
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.navegar(self.FICHAS + """
            await lista();
            ficha('Elegir entrega').click();
            await esperar(() => cuadros().length === 1, 'filtrado');
            leible([['.o_mp_ficha', 4.5], ['.o_mp_ficha.o_activa', 4.5]]);
            sinScrollDeLado('Las fichas en el celular');
            for (const f of fichas()) {
                if (f.getBoundingClientRect().height < 44) { falla('Una ficha chica para el dedo: ' + texto(f)); }
            }
            const tops = new Set(fichas().map((f) => Math.round(f.getBoundingClientRect().top)));
            if (tops.size !== 1) { falla('En el celular las fichas van en un solo renglón que se corre'); }
            // La escogida queda a la vista aunque esté al final del renglón.
            ficha('Listo para retirar').click();
            await esperar(() => { const r = ficha('Listo para retirar').getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth; }, 'la ficha escogida a la vista');
            sinScrollDeLado('Las fichas corridas');
            ficha('Elegir entrega').click();
            await esperar(() => { const r = ficha('Elegir entrega').getBoundingClientRect(); return r.left >= 0 && r.right <= window.innerWidth; }, 'la ficha escogida a la vista');
            const fondo = getComputedStyle(ficha('Elegir entrega')).backgroundColor;
            if (fondo !== 'rgb(52, 60, 75)') { falla('De noche la ficha escogida va en gris, no ' + fondo); }
        """, cookies={'color_scheme': 'dark'})

    def test_tocar_el_cuadro_sin_caso_abre_conversaciones(self):
        self.navegar("""
            await lista();
            const r = cuadro('PRUEBA RETIRO').getBoundingClientRect();
            // Cualquier parte del cuadro, no solo el nombre.
            document.elementFromPoint(r.left + r.width / 2, r.bottom - 12).click();
            await esperar(() => !document.querySelector('.o_mp')
                && document.body.textContent.includes('CLIENTE DE PRUEBA RETIRO') && document.body.textContent.includes('Listo, ya pagué'), 'la conversación del cliente');
        """)

    def test_gerencia_escoge_a_la_persona(self):
        self.de_la_zona(self.venta(self.cliente('Otra Clienta'), [(self.mesa, 1)], self.metodo_envio)[0], self.otra)
        self.navegar(f"""
            await lista();
            const selector = await esperar(() => document.querySelector('.o_mp_persona'), 'el selector');
            await esperar(() => cuadros().length === 5, 'los de todas');
            selector.value = '{self.otra.id}';
            selector.dispatchEvent(new Event('change', {{ bubbles: true }}));
            await esperar(() => cuadros().length === 1, 'solo los de la otra persona');
            leible([['.o_mp_persona', 4.5]]);
            selector.value = '0';
            selector.dispatchEvent(new Event('change', {{ bubbles: true }}));
            await esperar(() => cuadros().length === 5, 'otra vez los de todas');
        """, login='ger_choferes')

    def test_de_noche_se_lee(self):
        self.navegar("""
            await lista();
            const fondo = getComputedStyle(document.querySelector('.o_mp')).backgroundColor;
            if (fondo !== 'rgb(31, 34, 38)') { falla('De noche el fondo es el gris de Odoo, no ' + fondo); }
            """ + self.LEER, cookies={'color_scheme': 'dark'})

    def test_en_el_celular(self):
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.navegar("""
            await lista();
            sinScrollDeLado('Mis pedidos en el celular');
            const izquierdas = new Set(cuadros().map((c) => Math.round(c.getBoundingClientRect().left)));
            if (izquierdas.size !== 1) { falla('En el celular va un cuadro por renglón'); }
            for (const b of document.querySelectorAll('.o_mp_boton, .o_mp_pestanas button, .o_mp_lupa')) {
                if (visible(b) && b.getBoundingClientRect().height < 44) { falla('Un botón chico para el dedo: ' + texto(b)); }
            }
            if (visible(document.querySelector('.o_mp_buscar'))) { falla('El buscador se abre con la lupa'); }
            document.querySelector('.o_mp_lupa').click();
            await esperar(() => visible(document.querySelector('.o_mp_buscar')) && document.activeElement.matches('.o_mp_buscar input'), 'el buscador');
            await escribir(document.querySelector('.o_mp_buscar input'), 'marta');
            await esperar(() => document.querySelector('.o_mp_encontrados') && cuadros().length === 1, 'el encontrado');
            document.querySelector('.o_mp_lupa').click();
            await esperar(() => document.querySelector('.o_mp_pestanas') && !visible(document.querySelector('.o_mp_buscar')), 'la página otra vez');
            """ + self.LEER)

    def test_desde_la_zona_en_el_celular(self):
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.navegar("""
            const boton = await esperar(() => document.querySelector('.o_za_nav_inferior [data-nav=mis_pedidos]'), 'el atajo en la barra de abajo');
            if (texto(boton) !== 'Mis pedidos') { falla('Dice: ' + texto(boton)); }
            boton.click();
            await lista();
        """, url='/odoo/zona-de-ataque')


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDeMisPedidos(CapturasMixin, MisPedidosComun, HttpCase):

    def dibujo(self, *piezas):
        lienzo, salida = Image.new('RGB', (400, 400), (234, 239, 248)), io.BytesIO()
        for pieza in piezas:
            ImageDraw.Draw(lienzo).rectangle(pieza, fill=(10, 28, 80))
        lienzo.save(salida, 'PNG')
        return salida.getvalue()

    def mueble(self, nombre, precio, *piezas):
        """Un producto con su dibujo plano (``piezas``: rectángulos), sin la foto de nadie."""
        producto = self.producto(nombre, nombre, barcode=nombre, unidades=5)
        producto.write({'name': nombre, 'list_price': precio, 'image_1920': base64.b64encode(self.dibujo(*piezas))})
        return producto

    def pedido(self, cliente, distrito, mueble, metodo=False, confirmar=True):
        ficha = self.cliente(cliente, telefono=f'6000-01{next(_celulares):02d}', calle='Calle inventada')
        ficha.write({'partner_latitude': 8.9, 'partner_longitude': -79.8, 'dcasa_ubic_origen': 'pin',
                     'dcasa_ubic_confirmada': True, 'dcasa_distrito': distrito, 'dcasa_barriada': 'Barrio Inventado',
                     'dcasa_ubic_lugar_id': self.lugar.id})
        orden = self.env['sale.order'].create({
            'partner_id': ficha.id, 'carrier_id': metodo and metodo.id,
            'order_line': [(0, 0, {'product_id': mueble.id, 'product_uom_qty': 1, 'price_unit': mueble.list_price})]})
        if not confirmar:      # con su envío cobrado: ya dice cómo se entrega
            orden.sudo().set_delivery_line(self.env['sale.order'].sudo()._dcasa_envio_transportista(), 25.0)
            orden.sudo().order_line.filtered('is_delivery').dcasa_envio_lugar_id = self.lugar
        else:
            orden.action_confirm()
            self.cobrar(orden)
        return self.de_la_zona(orden)

    def test_mandar_a_caja(self):
        cama = self.mueble('CAMA QUEEN', 368.69, (80, 110, 110, 300), (80, 200, 320, 260), (300, 260, 320, 300))
        colchon = self.mueble('COLCHÓN FULL', 200.0, (60, 170, 340, 250))
        mesa = self.mueble('COMEDOR', 304.67, (60, 130, 340, 150), (90, 150, 110, 290), (290, 150, 310, 290))
        dora = self.pedido('Dora Díaz', 'Arraiján', colchon, self.metodo_envio, confirmar=False)
        self.comprobante(dora, 'rechazado')
        self.pedido('Ana Solís', 'Arraiján', colchon, self.metodo_envio)
        self.comprobante(self.pedido('Beto Castro', 'La Chorrera', mesa, self.metodo_envio, confirmar=False))
        rosa = self.pedido('Rosa Méndez', 'La Chorrera', cama, self.metodo_envio, confirmar=False)
        for minutos, clase, imagen in ((1, False, self.dibujo((60, 60, 340, 80), (60, 80, 80, 340), (320, 80, 340, 340))),
                                       (2, 'comprobante', recibo('$394.50'))):
            foto = self.mensaje_con_foto(rosa.partner_id, ts=fields.Datetime.now() + timedelta(minutes=minutos),
                                         sensible=bool(clase), clase=clase)
            foto.adjunto_ids.write({'raw': imagen, 'mimetype': 'image/png'})
            rosa.sudo().dcasa_za_caso_id.conversacion_oficial_id = foto.conversacion_id
        self.assertEqual(self.Mis._pasos(rosa)[rosa.id]['paso'], 'comprobante')
        self.capturar('/odoo/mis-pedidos', 'mis_pedidos_mandar_a_caja', (1440, 810, False), 'light',
                      [['ver', '.o_mp_cuadro'], ['.o_mp_boton', 'Mandar a Caja'], ['ver', '.o_mp_foto_chat img']],
                      'zona_choferes')

    def test_las_fichas(self):
        """Las fichas de «lo que toca hacer», sin filtro y con «Mandar al chofer» escogida: de día y de noche, en la
        computadora (1366) y en el celular (390). Deja ``mis_pedidos_fichas_*.png``."""
        cama = self.mueble('CAMA QUEEN', 368.69, (80, 110, 110, 300), (80, 200, 320, 260), (300, 260, 320, 300))
        colchon = self.mueble('COLCHÓN FULL', 200.0, (60, 170, 340, 250))
        mesa = self.mueble('COMEDOR', 304.67, (60, 130, 340, 150), (90, 150, 110, 290), (290, 150, 310, 290))
        self.comprobante(self.pedido('Dora Díaz', 'Arraiján', colchon, self.metodo_envio, confirmar=False), 'rechazado')
        self.pedido('Ana Solís', 'Arraiján', colchon, self.metodo_envio)
        self.pedido('Luis Vega', 'La Chorrera', cama, self.metodo_envio)
        self.de_la_zona(self.pedido_sin).partner_id.name = 'Eva Ríos'     # nadie ha dicho cómo se entrega
        self.comprobante(self.pedido('Beto Castro', 'La Chorrera', mesa, self.metodo_envio, confirmar=False))
        rosa = self.pedido('Rosa Méndez', 'La Chorrera', cama, self.metodo_envio, confirmar=False)
        self.mensaje_con_foto(rosa.partner_id, ts=fields.Datetime.now() + timedelta(minutes=1), clase='comprobante')
        self.pedido('Nico Paz', 'Capira', colchon, self.metodo_retiro)
        fichas = [(f['nombre'], f['cuantos']) for f in self.panel()['filtros']]
        self.assertEqual(fichas, [('Caja lo rechazó', 1), ('Mandar a Caja', 1), ('Elegir entrega', 1),
                                  ('Mandar al chofer', 2), ('Caja revisa el pago', 1),
                                  ('Listo para retirar en la tienda', 1)])
        for tema, nombre_tema in (('light', 'claro'), ('dark', 'oscuro')):
            for vista, nombre_vista in (((1366, 768, False), 'escritorio'), ((390, 844, True), 'celular')):
                for pasos, que in (([], 'todos'), ([['.o_mp_ficha', 'Mandar al chofer']], 'filtrado')):
                    self.capturar('/odoo/mis-pedidos', f'mis_pedidos_fichas_{que}_{nombre_tema}_{nombre_vista}', vista,
                                  tema, [['ver', '.o_mp_cuadro'], ['ver', '.o_mp_ficha'], *pasos], 'zona_choferes')
