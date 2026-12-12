"""La pantalla de resultados de Gerencia en el navegador, como la ve Gerencia (computadora y celular).

* Los tres números estrella arriba, la tienda antes y con la Zona, el embudo (gráfico y tabla), las ventas con su ruta
  y el filtro Juan / vendedoras / Zona, el esfuerzo y la comisión; todo con datos de prueba y sin errores.
* El periodo se elige con un toque (o con dos días), los filtros cambian la tabla, la ruta se abre y se anota un pago.
* La persona de la Zona abre la misma dirección y solo ve el aviso de que es de Gerencia (ni una cifra).
* En el celular no hay scroll de lado.

Con ``ZA_CAPTURAS_DIR`` (una carpeta) deja capturas PNG de la pantalla (escritorio y celular, de día y de noche) con
estos datos de prueba; sin esa variable no escribe nada."""
import base64
import os
from datetime import timedelta
from unittest.mock import patch

import requests

from odoo import fields
from odoo.addons.dcasa_contactos.tests.test_fijo_y_copiar_navegador import COMUN
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import ChromeBrowser

from .common_medicion import MedicionCase

RUTA = '/odoo/zona-de-ataque-resultados'
# Las pruebas de Juan cambian ``requests`` para que nada salga a internet; el navegador de las pruebas habla con
# Chrome por ahí.
REQUESTS_DE_VERDAD = {nombre: getattr(requests, nombre) for nombre in ('get', 'post', 'request')}


def con_pantalla(nombre, ancho, alto, movil=False):
    """Le pone al navegador de la prueba el tamaño de una pantalla (computadora o celular) y, si ``ZA_CAPTURAS_DIR``
    está puesta, deja una captura PNG cuando el guion termina. Devuelve el parche (un administrador de contexto)."""
    carpeta = os.environ.get('ZA_CAPTURAS_DIR') if nombre else None
    original = ChromeBrowser._wait_code_ok

    def esperar_y_capturar(self, code, timeout, error_checker=None):
        self._websocket_request('Emulation.setDeviceMetricsOverride', params={
            'width': ancho, 'height': alto, 'deviceScaleFactor': 2 if movil else 1, 'mobile': movil})
        original(self, code, timeout, error_checker=error_checker)
        if carpeta:
            futuro = self._websocket_send('Page.captureScreenshot', with_future=True)
            datos = futuro.result(timeout=30)['data']
            os.makedirs(carpeta, exist_ok=True)
            with open(os.path.join(carpeta, f'{nombre}.png'), 'wb') as archivo:
                archivo.write(base64.b64decode(datos))
    return patch.object(ChromeBrowser, '_wait_code_ok', esperar_y_capturar)


@tagged('post_install', '-at_install')
class TestResultadosEnElNavegador(HttpCase, MedicionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jefa = new_test_user(cls.env, login='za_res_jefa', password='za_res_jefa', name='Gerencia Resultados',
                                 groups='base.group_user,sales_team.group_sale_manager')
        cls.zona = new_test_user(cls.env, login='za_res_zona', password='za_res_zona', name='Persona Resultados',
                                 groups='base.group_user,dcasa_zona_ataque.group_za_persona')

    def setUp(self):
        super().setUp()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        self.hoy = H.a_local(fields.Datetime.now(), horario).date()
        hoy = self.hoy
        self.env['dcasa.za.ajustes'].obtener().sudo().inicio_en = fields.Datetime.now() - timedelta(days=7)
        self.cifras(comision=5.0, tienda=3.0, bono=1.0)
        # La tienda antes de la Zona (días 8 a 15 antes de hoy)
        antes = self.Partner.create({'name': 'Cliente de Antes', 'phone': '+507 6990-0001',
                                     'email': 'antes@example.com'})
        for atras, precio in ((9, 120.0), (11, 80.0), (14, 150.0)):
            self.factura(antes, precio, cobro=hoy - timedelta(days=atras), vendedora=self.vendedora)
        # Cuatro clientes que entran a la Zona; los dos de Pamela compran y la de Pilar solo contesta
        self.a, _c, _l, self.caso_a = self.caso_nuevo('Marta Medina', '69900010', persona=self.persona)
        self.b, _c, _l, self.caso_b = self.caso_nuevo('Beatriz Cotizó', '69900011', persona=self.persona,
                                                      motivo='cotizacion')
        self.c, _c, _l, self.caso_c = self.caso_nuevo('Carlos Sin Respuesta', '69900012', persona=self.persona2)
        self.d, _c, _l, self.caso_d = self.caso_nuevo('Diana Contestó', '69900013', persona=self.persona2)
        ahora = fields.Datetime.now()
        for caso in (self.caso_a, self.caso_b, self.caso_d):
            self.zona_escribe_el(caso, (ahora - timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S'))
        self.del_cliente(self.caso_d.conversacion_id, 'Sí, me interesa', minutos=0)
        for caso in (self.caso_a, self.caso_b, self.caso_c, self.caso_d):
            caso.sudo().pasado_en = ahora - timedelta(days=6)   # entraron hace seis días: ya compraron
        self.factura(self.a, 100.0, cobro=hoy - timedelta(days=2), vendedora=self.vendedora2)
        orden = self.pedido(self.b, 200.0)
        orden.sudo().write({'dcasa_za_caso_id': self.caso_b.id})
        self.factura(self.b, 200.0, cobro=hoy - timedelta(days=1), orden=orden)
        # La tienda con la Zona: lo de un vendedor, lo de Juan y una venta web de un cliente de la Zona (por su celular)
        otro = self.Partner.create({'name': 'Cliente de Vendedora', 'phone': '+507 6990-0002',
                                    'email': 'v@example.com'})
        self.factura(otro, 90.0, cobro=hoy - timedelta(days=3), vendedora=self.vendedora)
        orden_juan = self.env['sale.order'].with_user(self.juan).sudo().create({
            'partner_id': otro.id, 'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1,
                                                          'price_unit': 70.0})]})
        self.factura(otro, 70.0, cobro=hoy - timedelta(days=1), orden=orden_juan)
        # El esfuerzo
        Sesion = self.env['dcasa.za.sesion'].sudo()

        def sesion(persona, dia, mensajes, segundos):
            fila = Sesion.search([('usuario_id', '=', persona.id), ('dia', '=', dia)])
            valores = {'mensajes': mensajes, 'segundos_conectada': segundos}
            return fila.write(valores) if fila else Sesion.create({'usuario_id': persona.id, 'dia': dia, **valores})
        for atras, mensajes, segundos in ((0, 12, 5400), (1, 40, 14400), (2, 55, 21600), (3, 31, 10800)):
            sesion(self.persona, hoy - timedelta(days=atras), mensajes, segundos)
        sesion(self.persona2, hoy - timedelta(days=1), 18, 7200)
        self.Caso.with_user(self.gerente).za_registrar_pago(self.persona.id, 1.0, 'Adelanto de prueba')

    # ------------------------------------------------------------------

    def navegar(self, *args, **kwargs):
        """``browser_js`` con ``requests`` de verdad solo mientras corre el navegador (nada de lo que hace la pantalla
        sale a internet: habla con el servidor de la prueba)."""
        with patch('requests.get', REQUESTS_DE_VERDAD['get']), patch('requests.post', REQUESTS_DE_VERDAD['post']), \
                patch('requests.request', REQUESTS_DE_VERDAD['request']):
            return self.browser_js(*args, **kwargs)

    def test_gerencia_ve_los_tres_numeros_el_antes_y_el_embudo(self):
        codigo = '(async () => {' + COMUN +"""
            const cifra = async (estrella) => (await esperar(
                () => document.querySelector(`.o_zr_estrella[data-estrella="${estrella}"] .o_zr_cifra`), 'la estrella '
                + estrella)).textContent.trim();
            await esperar(() => document.querySelector('.o_zr_estrella'), 'los números estrella');
            sinErrores();
            if (await cifra('vendido') !== '$300.00') { throw new Error('Vendido: ' + await cifra('vendido')); }
            if (await cifra('recuperado') !== '$200.00') {
                throw new Error('Recuperado: ' + await cifra('recuperado'));
            }
            const tasa = (clave) => document.querySelector(`[data-tasa="${clave}"]`).textContent.trim();
            if (tasa('pasados') !== '50 %' || tasa('contactados') !== '66.7 %') {
                throw new Error('Tasas: ' + tasa('pasados') + ' / ' + tasa('contactados'));
            }
            const pasos = [...document.querySelectorAll('.o_zr_embudo li')].map((li) => li.dataset.paso);
            if (pasos.join() !== 'llegaron,escribio,respondio,compro') { throw new Error('Embudo: ' + pasos.join()); }
            const antes = document.querySelector('[data-seccion="antes_vs_con"]');
            if (!antes.textContent.includes('Antes de la Zona') || !antes.textContent.includes('Con la Zona')) {
                throw new Error('Falta antes contra con');
            }
            if (!document.querySelector('[data-seccion="comision"]').textContent.includes('cerradas por el chat 5 %')) {
                throw new Error('Falta lo que rige de la comisión');
            }
            const mala = document.body.textContent.match(/remate|CORRE|undefined|NaN/);
            if (mala) { throw new Error('Texto que sobra: ' + mala[0]); }
            sinScrollDeLado();
            console.log('test successful');
        })();"""
        with con_pantalla('resultados2_escritorio', 1440, 3100):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120)

    def test_gerencia_ve_aparte_lo_que_se_compro_sin_que_la_zona_les_escribiera(self):
        """Regla del 2026-12-12: un cliente que cayó a la zona roja y compró solo NO suma a lo vendido; sale aparte,
        como un número informativo, y el antes y con la Zona dice que compara semanas completas."""
        solo, _c, _l, caso = self.caso_nuevo('Compro Solo', '69900020')
        caso.sudo().pasado_en = fields.Datetime.now() - timedelta(days=6)
        self.factura(solo, 55.0, cobro=self.hoy - timedelta(days=1), escribio=False)
        codigo = '(async () => {' + COMUN + """
            await esperar(() => document.querySelector('.o_zr_estrella'), 'los números estrella');
            const caja = await esperar(() => document.querySelector('[data-seccion="sin_mensaje"]'),
                                       'el número aparte de los que compraron sin que la Zona les escribiera');
            if (!caja.textContent.includes('Compraron sin que la Zona les escribiera')) {
                throw new Error('Falta el título: ' + caja.textContent);
            }
            const clientes = caja.querySelector('.o_zr_sin_mensaje_clientes').textContent.trim();
            const monto = caja.querySelector('.o_zr_sin_mensaje_monto').textContent.trim();
            if (clientes !== '1' || monto !== '$55.00') { throw new Error('Cifras: ' + clientes + ' / ' + monto); }
            const vendido = document.querySelector('.o_zr_estrella[data-estrella="vendido"] .o_zr_cifra');
            if (vendido.textContent.trim() !== '$300.00') {
                throw new Error('No suma a lo vendido: ' + vendido.textContent);
            }
            const antes = document.querySelector('[data-seccion="antes_vs_con"]').textContent;
            if (!antes.includes('semanas completas') && !antes.includes('semana completa')) {
                throw new Error('El antes y con la Zona no dice que compara semanas completas: ' + antes);
            }
            sinErrores();
            sinScrollDeLado();
            console.log('test successful');
        })();"""
        with con_pantalla('resultados_sin_mensaje', 1440, 3300):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120)

    def test_el_periodo_y_el_filtro_cambian_lo_que_se_ve_y_la_ruta_se_abre(self):
        codigo = '(async () => {' + COMUN +"""
            await esperar(() => document.querySelector('.o_zr_estrella'), 'los números estrella');
            const cifra = () => document.querySelector(
                '.o_zr_estrella[data-estrella="vendido"] .o_zr_cifra').textContent.trim();
            const filas = () => [...document.querySelectorAll('.o_zr_venta')];
            await esperar(() => filas().length === 2, 'las dos ventas de la Zona');
            // El filtro de Juan muestra la venta que armó el chatbot
            document.querySelector('[data-filtro="juan"]').click();
            await esperar(() => filas().length === 1 && filas()[0].textContent.includes('Cliente de Vendedora'),
                          'la venta de Juan');
            // Las vendedoras: la de ella y la de tienda de Marta (doble atribución)
            document.querySelector('[data-filtro="vendedoras"]').click();
            await esperar(() => filas().length >= 2 && filas().some((f) => f.textContent.includes('Marta Medina')),
                          'las ventas de las vendedoras');
            document.querySelector('[data-filtro="zona"]').click();
            await esperar(() => filas().length === 2, 'otra vez las de la Zona');
            // La ruta completa de Marta
            const marta = filas().find((f) => f.textContent.includes('Marta Medina'));
            marta.querySelector('.o_zr_ver_ruta').click();
            const hitos = await esperar(() => {
                const li = [...document.querySelectorAll('.o_zr_ruta li')];
                return li.length >= 5 ? li : null;
            }, 'la ruta del cliente');
            const texto = hitos.map((h) => h.textContent).join(' | ');
            const pasos = ['Llegó por Juan', 'Pasó a una vendedora', 'Venció la ventana', 'Entró a la Zona', 'Compró'];
            for (const paso of pasos) {
                if (!texto.includes(paso)) { throw new Error('La ruta no dice «' + paso + '»: ' + texto); }
            }
            // «Hoy»: no hubo ventas hoy
            document.querySelector('[data-periodo="hoy"]').click();
            await esperar(() => cifra() === '$0.00', 'las cifras de hoy');
            // Elegir días: el rango de los últimos 30 días otra vez
            document.querySelector('[data-periodo="rango"]').click();
            const desde = await esperar(() => document.querySelector('.o_zr_desde'), 'el campo «Desde»');
            desde.value = DESDE;
            desde.dispatchEvent(new Event('change', { bubbles: true }));
            const hasta = document.querySelector('.o_zr_hasta');
            hasta.value = HASTA;
            hasta.dispatchEvent(new Event('change', { bubbles: true }));
            document.querySelector('.o_zr_ver').click();
            await esperar(() => cifra() === '$300.00', 'las cifras del rango');
            sinErrores();
            console.log('test successful');
        })();""".replace('DESDE', repr(str(self.hoy - timedelta(days=10)))).replace('HASTA', repr(str(self.hoy)))
        self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120)

    def test_gerencia_anota_un_pago_y_lo_que_se_le_debe_baja(self):
        pendiente_antes = self.Caso.with_user(self.gerente).za_resultados()['comision']['pendiente']
        codigo = '(async () => {' + COMUN +"""
            const fila = await esperar(
                () => document.querySelector('[data-seccion="comision"] tr[data-persona="PERSONA"]'),
                'la fila de Pamela');
            fila.querySelector('.o_zr_pagar').click();
            const monto = await esperar(() => document.querySelector('.o_zr_pago_monto'), 'el campo del monto');
            // Sin monto y sin nota no deja y dice por qué
            document.querySelector('.o_zr_pago button[type="submit"]').click();
            await esperar(() => document.querySelector('.o_zr_pago .o_zr_error'), 'el aviso de que falta el monto');
            monto.value = '2.50';
            monto.dispatchEvent(new Event('input', { bubbles: true }));
            const nota = document.querySelector('.o_zr_pago_nota');
            nota.value = 'Pago de prueba';
            nota.dispatchEvent(new Event('input', { bubbles: true }));
            document.querySelector('.o_zr_pago button[type="submit"]').click();
            await esperar(() => !document.querySelector('.o_zr_pago'), 'que se cierre el formulario del pago');
            sinErrores();
            console.log('test successful');
        })();""".replace('PERSONA', str(self.persona.id))
        self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120)
        pendiente = self.Caso.with_user(self.gerente).za_resultados()['comision']['pendiente']
        self.assertEqual(round(pendiente_antes - pendiente, 2), 2.5)
        self.assertEqual(self.env['dcasa.za.comision.movimiento'].sudo().search(
            [('tipo', '=', 'pago'), ('motivo', '=', 'Pago de prueba')]).centavos, -250)

    def test_la_persona_de_la_zona_no_ve_cifras_en_esta_pantalla(self):
        codigo = '(async () => {' + COMUN +"""
            const error = await esperar(() => document.querySelector('.o_zr_error'), 'el aviso de que es de Gerencia');
            if (!error.textContent.includes('Gerencia')) {
                throw new Error('El aviso no lo explica: ' + error.textContent);
            }
            if (document.querySelector('.o_zr_estrella')) { throw new Error('La persona ve los números de Gerencia'); }
            console.log('test successful');
        })();"""
        self.navegar(RUTA, codigo, login='za_res_zona', timeout=120,
                        error_checker=lambda mensaje: 'Eso lo hace solo Gerencia' not in mensaje)

    def test_en_el_celular_no_hay_scroll_de_lado_y_cada_fila_es_una_tarjeta(self):
        codigo = '(async () => {' + COMUN +"""
            await esperar(() => document.querySelector('.o_zr_estrella')
                              && document.querySelectorAll('.o_zr_venta').length, 'las cifras y las ventas');
            sinErrores();
            sinScrollDeLado();
            const fila = document.querySelector('.o_zr_venta');
            if (getComputedStyle(fila).display !== 'block') {
                throw new Error('En el celular cada venta es una tarjeta');
            }
            for (const boton of document.querySelectorAll('.o_zr_chip')) {
                if (boton.getBoundingClientRect().height < 40) { throw new Error('Un botón mide menos de 40 px'); }
            }
            // El encabezado es claro y compacto: nada de franja azul (su fondo es transparente) ni más de 260 px
            const cabeza = document.querySelector('.o_zr_cabeza');
            if (getComputedStyle(cabeza).backgroundColor !== 'rgba(0, 0, 0, 0)') {
                throw new Error('El encabezado no es claro: ' + getComputedStyle(cabeza).backgroundColor);
            }
            if (cabeza.getBoundingClientRect().height > 260) {
                throw new Error('El encabezado ocupa mucho: ' + cabeza.getBoundingClientRect().height);
            }
            // Ninguna tabla se esconde detrás de un scroll de lado: en el celular son tarjetas
            for (const caja of document.querySelectorAll('.o_zr_tabla_caja')) {
                if (caja.scrollWidth > caja.clientWidth + 1) { throw new Error('Una tabla desborda en el celular'); }
            }
            console.log('test successful');
        })();"""
        with con_pantalla('resultados2_celular', 390, 5200, movil=True):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120)

    def test_de_noche_se_lee(self):
        codigo = '(async () => {' + COMUN +"""
            await esperar(() => document.querySelector('.o_zr_estrella'), 'los números estrella');
            sinErrores();
            // La hoja de noche entró: el fondo es el azul medianoche (#131A2A) y las tarjetas un tono más claro
            const fondo = getComputedStyle(document.querySelector('.o_zr')).backgroundColor;
            if (fondo !== 'rgb(19, 26, 42)') { throw new Error('El fondo de noche no es el medianoche: ' + fondo); }
            const tarjeta = getComputedStyle(document.querySelector('[data-seccion="embudo"]')).backgroundColor;
            if (tarjeta !== 'rgb(27, 35, 54)') { throw new Error('La tarjeta de noche no es la esperada: ' + tarjeta); }
            console.log('test successful');
        })();"""
        with con_pantalla('resultados2_noche_escritorio', 1440, 3100):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120, cookies={'color_scheme': 'dark'})

    def test_de_noche_en_el_celular_tambien_se_lee(self):
        codigo = '(async () => {' + COMUN + """
            await esperar(() => document.querySelector('.o_zr_estrella')
                              && document.querySelectorAll('.o_zr_venta').length, 'las cifras y las ventas');
            sinErrores();
            sinScrollDeLado();
            console.log('test successful');
        })();"""
        with con_pantalla('resultados2_noche_celular', 390, 5200, movil=True):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120, cookies={'color_scheme': 'dark'})

    def test_a_360_px_no_hay_scroll_de_lado_ni_de_dia_ni_de_noche(self):
        codigo = '(async () => {' + COMUN + """
            await esperar(() => document.querySelector('.o_zr_estrella')
                              && document.querySelectorAll('.o_zr_venta').length, 'las cifras y las ventas');
            document.querySelector('.o_zr_ver_ruta').click();
            await esperar(() => document.querySelector('.o_zr_ruta li'), 'la ruta abierta');
            sinErrores();
            sinScrollDeLado();
            for (const caja of document.querySelectorAll('.o_zr_tabla_caja')) {
                if (caja.scrollWidth > caja.clientWidth + 1) { throw new Error('Una tabla desborda a 360 px'); }
            }
            for (const chip of document.querySelectorAll('.o_zr_chip, .o_zr_actualizar')) {
                const caja = chip.getBoundingClientRect();
                if (caja.right > window.innerWidth + 1 || caja.left < -1) {
                    throw new Error('Un botón se sale de la pantalla');
                }
            }
            console.log('test successful');
        })();"""
        with con_pantalla(None, 360, 5200, movil=True):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120)
        with con_pantalla(None, 360, 5200, movil=True):
            self.navegar(RUTA, codigo, login='za_res_jefa', timeout=120, cookies={'color_scheme': 'dark'})
