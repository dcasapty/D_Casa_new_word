# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""«🔗 Enlace de pago» para las vendedoras de tienda en Conversaciones (decisión de la dueña, 2026-12-21).

* Apagado de fábrica: el servidor rechaza la llamada y la pantalla no muestra el botón.
* Encendido: la vendedora saca el enlace de la cotización de SU chat; cobra el total, con las MISMAS reglas que la Zona
  (``dcasa.enlace.pago``), y lo que falta sale en palabras sencillas.
* Ni otro cliente, ni la venta de otra vendedora, ni el cliente que atiende otra sin confirmarlo.
* «Enviar al cliente» sale por el canal del chat (``enviar_respuesta``) y queda en el libro de la Zona; no toca la
  atribución (la venta sigue siendo de la vendedora, no de la Zona).
* Solo Gerencia y los administradores cambian el interruptor.

``TestCapturasEnlacePagoVendedoras``: solo con ``DCASA_CAPTURAS_DIR`` (una carpeta) y Playwright de Node: deja
``conversaciones_enlace_pago_claro.png`` y ``conversaciones_enlace_pago_oscuro.png`` (1440 × 900, escala 2)."""
import os
import shutil
import subprocess
import unittest
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_conversaciones.models.reparto import ClienteDeOtraVendedora
from odoo.addons.dcasa_conversaciones.tests.common import JuanCase
from odoo.addons.dcasa_conversaciones.tests.test_panel_interfaz import VENDEDORA, PanelUiCase
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

DATOS_COMPLETOS = {'name': 'Rosa María Enlace', 'vat': '8-123-456', 'email': 'rosa.enlace@gmail.com',
                   'phone': '6123-4567', 'street': 'Calle 5, Barriada El Prado', 'street2': 'Casa 12, portón negro',
                   'city': 'La Chorrera'}


class EnlaceVendedorasCase(JuanCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.otra = new_test_user(cls.env, login='ep_otra_vendedora', name='Otra Vendedora',
                                 groups='base.group_user,sales_team.group_sale_salesman')
        cls.persona_za = new_test_user(
            cls.env, login='ep_persona_za', name='Persona Zona',
            groups='base.group_user,sales_team.group_sale_salesman,dcasa_zona_ataque.group_za_persona')
        cls.admin = new_test_user(cls.env, login='ep_admin', name='Admin Enlace',
                                  groups='base.group_user,base.group_system,sales_team.group_sale_manager')
        cls.producto = cls.env['product.product'].create({
            'name': 'ZZ Cama Enlace', 'list_price': 300.0, 'type': 'consu', 'sale_ok': True})
        cls.za_ajustes = cls.env['dcasa.za.ajustes'].obtener()
        # «Cada vendedora ve solo sus documentos» (de fábrica): la venta de otra no se ve.
        cls.env['res.users']._dcasa_poner_restriccion(True)

    def setUp(self):
        super().setUp()
        self.conv = self.conversacion('Hola, quiero la cama', id_externo='50761230001')
        if not self.conv.partner_id:
            self.conv.sudo().partner_id = self.Partner.create({'name': 'Cliente Chat'})
        self.cliente = self.conv.partner_id
        self.cliente.sudo().write(DATOS_COMPLETOS)
        self.conv._poner_en_humano(usuario=self.vendedora)
        self.orden = self.cotizacion(self.cliente, self.vendedora)

    def cotizacion(self, cliente, vendedora):
        return self.env['sale.order'].sudo().create({
            'partner_id': cliente.id, 'user_id': vendedora.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 300.0})]})

    def encender(self, valor=True):
        self.za_ajustes.sudo().enlace_pago_vendedoras = valor

    def panel(self, usuario=None):
        return self.Conversacion.with_user(usuario or self.vendedora)

    def eventos(self):
        return self.env['dcasa.za.evento'].sudo().search([('partner_id', '=', self.cliente.id)])


@tagged('post_install', '-at_install')
class TestEnlacePagoVendedoras(EnlaceVendedorasCase):

    def test_apagado_de_fabrica_el_servidor_lo_rechaza_y_la_pantalla_no_lo_muestra(self):
        self.assertFalse(self.env['dcasa.za.ajustes'].obtener().enlace_pago_vendedoras, 'apagado de fábrica')
        with self.assertRaisesRegex(AccessError, 'está apagado'):
            self.panel().enlace_de_pago(self.conv.id, self.orden.id, entrega='domicilio')
        self.assertFalse(self.panel().iniciar_panel()['enlace_pago'])
        self.assertEqual(self.panel().ficha(self.conv.id)['enlace_pago'], {'activo': False, 'ordenes': []},
                         'sin ventas para el botón: no se pinta')
        self.assertFalse(self.orden.require_payment, 'no se tocó el cobro de la venta')
        self.assertFalse(self.eventos())

    def test_encendido_la_vendedora_saca_el_enlace_de_su_chat_y_cobra_el_total(self):
        self.encender()
        self.assertTrue(self.panel().iniciar_panel()['enlace_pago'])
        ficha = self.panel().ficha(self.conv.id)['enlace_pago']
        self.assertTrue(ficha['activo'])
        self.assertEqual([o['id'] for o in ficha['ordenes']], [self.orden.id])
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, entrega='domicilio')
        self.assertTrue(r['listo'], r)
        self.assertEqual(r['faltan'], [])
        self.assertEqual(r['cobra'], 'total')
        self.assertEqual(r['total'], round(self.orden.amount_total, 2))
        self.assertIn('access_token=', r['enlace'])
        self.assertIn('allow_payment=yes', r['enlace'])
        self.assertEqual((self.orden.require_payment, self.orden.require_signature, self.orden.prepayment_percent),
                         (True, False, 1.0))
        self.assertEqual(self.orden._get_prepayment_required_amount(), self.orden.amount_total, 'cobra el TOTAL')
        # Ni comisión ni atribución: la venta sigue siendo de la vendedora, no de la Zona.
        self.assertEqual(self.orden.user_id, self.vendedora)
        self.assertFalse(self.orden.dcasa_za_caso_id)
        # Auditado en el libro de la Zona, como allá.
        evento = self.eventos()
        self.assertEqual(len(evento), 1)
        self.assertEqual((evento.usuario_id, evento.canal, evento.datos['orden_id'], evento.datos['conversacion_id']),
                         (self.vendedora, 'pantalla', self.orden.id, self.conv.id))
        self.assertIn('desde Conversaciones', evento.detalle)

    def test_lo_que_falta_se_dice_y_no_sale_nada(self):
        self.encender()
        self.cliente.sudo().write({'vat': False, 'email': False, 'street': False})
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, entrega='domicilio')
        self.assertFalse(r['listo'])
        self.assertIsNone(r['enlace'])
        for falta in ('Falta la cédula del cliente.', 'Falta el correo electrónico del cliente.',
                      'Falta la dirección exacta: la calle o la barriada.'):
            self.assertIn(falta, r['faltan'])
        self.assertFalse(self.orden.require_payment, 'sin los datos no se toca el cobro de la venta')
        self.assertFalse(self.eventos())
        # Las mismas reglas que la Zona: una sola lista.
        self.assertEqual(r['faltan'], self.env['dcasa.za.caso']._za_datos_que_faltan(self.orden))

    def test_ni_otro_cliente_ni_la_venta_de_otra_vendedora_ni_su_chat(self):
        self.encender()
        ajeno = self.Partner.create({**DATOS_COMPLETOS, 'name': 'Pedro Pablo Ajeno', 'phone': '6123-9999',
                                     'vat': '8-765-432', 'email': 'pedro.ajeno@gmail.com'})
        de_otro_cliente = self.cotizacion(ajeno, self.vendedora)
        with self.assertRaisesRegex(UserError, 'no es del cliente de esta conversación'):
            self.panel().enlace_de_pago(self.conv.id, de_otro_cliente.id)
        de_la_otra = self.cotizacion(self.cliente, self.otra)
        with self.assertRaisesRegex(AccessError, 'es de otra vendedora'):
            self.panel().enlace_de_pago(self.conv.id, de_la_otra.id)
        self.assertNotIn(de_la_otra.id, [o['id'] for o in self.panel().ficha(self.conv.id)['enlace_pago']['ordenes']])
        # El chat que atiende otra vendedora (que está trabajando): no se toca sin confirmarlo, como al escribirle.
        self.otra.sudo().dcasa_disponible = True
        self.env['mail.presence'].sudo().create({
            'user_id': self.otra.id, 'last_presence': fields.Datetime.now() - timedelta(minutes=1), 'status': 'online'})
        self.conv._poner_en_humano(usuario=self.otra)
        with self.assertRaises(ClienteDeOtraVendedora):
            self.panel().enlace_de_pago(self.conv.id, self.orden.id, entrega='domicilio')
        self.assertFalse(self.orden.require_payment)
        # Confirmado contra ella, sí (lo mismo que «¿Lo tomas tú?» al escribir).
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, entrega='domicilio', tomar_de=self.otra.id)
        self.assertTrue(r['listo'])

    def test_enviar_sale_por_el_canal_del_chat_y_no_se_repite(self):
        self.encender()
        worker = self.configurar_worker()
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, entrega='domicilio', enviar=True)
        self.assertTrue(r['listo'])
        self.assertTrue(r['enviado'], r)
        self.assertTrue(worker.called, 'salió por el canal del chat (el Worker)')
        mensaje = self.Mensaje.browse(r['mensaje']['id'])
        self.assertEqual((mensaje.conversacion_id, mensaje.direccion, mensaje.usuario_id),
                         (self.conv, 'saliente', self.vendedora))
        self.assertIn(r['enlace'], mensaje.texto)
        self.assertIn(self.orden.name, mensaje.texto)
        self.assertNotIn('abono', mensaje.texto.lower())
        self.assertIn('Le mandó el enlace de pago', self.eventos().detalle)
        otra_vez = self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True)
        self.assertTrue(otra_vez['ya_estaba'])
        self.assertEqual(self.Mensaje.search_count([('conversacion_id', '=', self.conv.id),
                                                    ('texto', '=', mensaje.texto)]), 1, 'no sale dos veces')

    def test_la_zona_sigue_igual(self):
        """Las reglas de la Zona ahora viven en ``dcasa.enlace.pago``: los nombres de siempre devuelven lo mismo."""
        Caso = self.env['dcasa.za.caso']
        Reglas = self.env['dcasa.enlace.pago']
        self.assertEqual(Caso._za_datos_que_faltan(self.orden), Reglas._datos_que_faltan(self.orden))
        self.assertEqual(Caso._za_entrega_del_enlace(self.orden), Reglas._entrega(self.orden))
        self.assertEqual(Caso._za_avisos_del_enlace(self.orden), Reglas._avisos(self.orden))
        self.assertEqual(Caso._za_url_de_pago(self.orden), Reglas._url_de_pago(self.orden))
        # Con Bodega y Choferes instalados hay «Retira en la tienda» y el enlace pide decir cómo se entrega.
        self.orden.sudo().dcasa_za_a_domicilio = True
        self.assertEqual(Caso._za_enlace_listo(self.orden), Reglas._enlace_listo(self.orden))

    def test_solo_gerencia_y_los_administradores_cambian_el_interruptor(self):
        for quien in (self.vendedora, self.persona_za):
            with self.subTest(quien=quien.login), self.assertRaises(AccessError):
                self.za_ajustes.with_user(quien).write({'enlace_pago_vendedoras': True})
        self.assertFalse(self.za_ajustes.enlace_pago_vendedoras)
        self.za_ajustes.with_user(self.gerente).write({'enlace_pago_vendedoras': True})
        self.assertTrue(self.za_ajustes.enlace_pago_vendedoras)
        self.za_ajustes.with_user(self.admin).write({'enlace_pago_vendedoras': False})
        self.assertFalse(self.za_ajustes.enlace_pago_vendedoras)


# --- En el navegador: el botón se ve solo encendido, y la ventana es la de la Zona -----------------------------------

CAPTURAS_JS = r"""
const { chromium } = require(process.env.PW_MODULO);
const [base, sid, salida] = process.argv.slice(2);
(async () => {
    const navegador = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
    for (const [tema, nombre] of [['light', 'claro'], ['dark', 'oscuro']]) {
        const ctx = await navegador.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
        await ctx.addCookies([{ name: 'session_id', value: sid, url: base }, { name: 'color_scheme', value: tema, url: base }]);
        const pagina = await ctx.newPage();
        await pagina.goto(base + '/odoo/action-dcasa_conversaciones.accion_conversaciones', { waitUntil: 'domcontentloaded', timeout: 120000 });
        await pagina.waitForSelector('.o_dcj_fila', { timeout: 60000 });
        await pagina.locator('.o_dcj_fila', { hasText: 'Rosa' }).first().click();
        await pagina.waitForSelector('.o_dcj_herramienta_pago', { timeout: 60000 });
        await pagina.locator('.o_dcj_herramienta_pago').click();
        await pagina.waitForSelector('.o_za_pago_faltan, .o_za_pago_listo', { timeout: 60000 });
        await pagina.mouse.move(5, 5);
        await pagina.waitForTimeout(800);
        await pagina.screenshot({ path: `${salida}/conversaciones_enlace_pago_${nombre}.png` });
        await ctx.close();
    }
    await navegador.close();
})().catch((e) => { console.error(e); process.exit(1); });
"""


class EnlacePagoPanelCase(PanelUiCase):

    def sembrar(self, completo=False):
        conv = self.registrar('Hola, quiero la cama queen', '50761000077', minutos=5, nombre='Rosa Enlace')
        datos = {**DATOS_COMPLETOS, 'name': 'Rosa Enlace Pérez'}
        if not completo:
            datos.update({'vat': False, 'email': False})
        conv.partner_id.sudo().write(datos)
        conv._poner_en_humano(usuario=self.vendedora)
        producto = self.env['product.product'].create({'name': 'ZZ Cama Enlace', 'list_price': 349.99,
                                                       'type': 'consu', 'sale_ok': True})
        self.orden = self.env['sale.order'].sudo().create({
            'partner_id': conv.partner_id.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1, 'price_unit': 349.99})]})
        return conv


@tagged('post_install', '-at_install')
class TestEnlacePagoEnElPanel(EnlacePagoPanelCase):

    def test_apagado_el_boton_no_se_ve_y_encendido_abre_la_ventana(self):
        self.sembrar()
        self.navegador("""
(async () => {
    await abrirConversacion("Rosa");
    await esperar(() => aqui(".o_dcj_herramienta", "Cotización"), "la caja con sus herramientas");
    await esperar(() => document.querySelector(".o_dcj_ficha_cuerpo, .o_dcj_cliente") || true, "la ficha");
    await pausa(1500);
    if (document.querySelector(".o_dcj_herramienta_pago")) { throw new Error("apagado no debe verse «Enlace de pago»"); }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""")
        self.env['dcasa.za.ajustes'].obtener().enlace_pago_vendedoras = True
        self.navegador("""
(async () => {
    await abrirConversacion("Rosa");
    const boton = await esperar(() => document.querySelector(".o_dcj_herramienta_pago"), "el botón «Enlace de pago»");
    boton.click();
    await esperar(() => aqui(".o_za_pago_faltan", "Falta la cédula del cliente."), "lo que falta, en palabras sencillas");
    if (!aqui(".o_za_pago_faltan", "Falta el correo electrónico del cliente.")) { throw new Error("falta el correo"); }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""")
        self.assertFalse(self.orden.require_payment, 'con datos que faltan no se toca la venta')


@tagged('post_install', '-at_install')
class TestCapturasEnlacePagoVendedoras(EnlacePagoPanelCase):

    @unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
    def test_capturas(self):
        salida = os.environ['DCASA_CAPTURAS_DIR']
        os.makedirs(salida, exist_ok=True)
        self.sembrar()
        self.env['dcasa.za.ajustes'].obtener().enlace_pago_vendedoras = True
        modulo = os.environ.get('PW_MODULO', '/opt/node-tools/node_modules/playwright')
        script = os.path.join(salida, '_capturas_enlace_pago.js')
        with open(script, 'w', encoding='utf-8') as archivo:
            archivo.write(CAPTURAS_JS)
        self.authenticate(VENDEDORA, VENDEDORA)
        self.env.cr.flush()
        with self.allow_requests(all_requests=True):
            resultado = subprocess.run(
                [shutil.which('node') or 'node', script, self.base_url(), self.session.sid, salida],
                env={**os.environ, 'PW_MODULO': modulo}, capture_output=True, text=True, timeout=600, check=False)
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)
