# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""«Mis pedidos» en Chromium de verdad: los cuadros, las dos pestañas, el problema primero y en rojo, un solo botón, el
buscador, «Ver días anteriores», tocar el cuadro (la Zona o Conversaciones) y el celular. Datos inventados."""
import os
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import TOKEN_ODOO, TOKEN_WORKER, URL_WORKER, respuesta_http
from odoo.addons.dcasa_zona_ataque.tests.test_pantalla_comun import CONTRASTE, ESPERAR
from odoo.tests import HttpCase, tagged

from .test_mis_pedidos import MisPedidosComun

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
