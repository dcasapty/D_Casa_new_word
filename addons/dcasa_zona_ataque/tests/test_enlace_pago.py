"""El enlace de pago de la Zona (pedido del dueño, 2026-12-19): solo con los datos completos del cliente (nombre y
apellidos, cédula, correo, dirección exacta y celular), el cliente paga el TOTAL sin iniciar sesión ni firmar, y quien
no es de la Zona no lo saca."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from ..models.enlace_pago import cedula_valida
from .common import AHORA
from .test_cierre_comun import CierreCase
from .test_pantalla_funciones_navegador import FuncionesCase


@tagged('post_install', '-at_install')
class TestCedula(CierreCase):

    def test_cedulas_y_ruc_de_panama(self):
        for buena in ('8-123-456', '8 123 456', 'PE-12-345', 'E-8-123456', 'N-19-1234', '155779346-2-2026',
                      '155779346-2-2026 DV7', '1AV-12-345'):
            self.assertTrue(cedula_valida(buena), buena)
        for mala in ('', None, 'N/A', '0', '8123456', 'no tengo', '61234567', '8-123'):
            self.assertFalse(cedula_valida(mala), mala)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnlaceDePago(CierreCase):

    def preparar(self, completo=True, **cambios):
        partner, _conv, _lead, caso = self.caso_de_persona()
        if completo:
            self.completar_datos(partner, **cambios)
        orden = self.cotizada(caso)
        # Sin método de entrega: con todos los módulos instalados la cotización puede nacer con «Retira en la tienda»
        # (y entonces la dirección no se exige). Cada prueba que necesite retiro lo pone ella misma.
        orden.sudo().carrier_id = False
        return partner, caso, orden

    def a_domicilio_sin_exigir_entrega(self, orden):
        """Solo los datos del cliente: a domicilio (sin el retiro que pone ``cotizada`` si hay Bodega) y sin el envío o
        retiro obligatorio (que se prueba en ``test_envio_ubicacion``)."""
        orden.sudo().carrier_id = False
        self.env['dcasa.za.ajustes'].obtener().envio_obligatorio_zona = False

    def enlace(self, caso, orden, usuario=None):
        Caso = self.Caso.with_user(usuario) if usuario else self.za
        return Caso.za_enlace_de_pago(caso.id, orden.id)

    def test_sin_cada_dato_dice_cual_falta_y_no_toca_la_venta(self):
        casos = [
            ({'name': 'Marta'}, 'Falta el nombre y apellidos del cliente'),
            ({'name': '🙂🙂'}, 'Falta el nombre y apellidos del cliente'),
            ({'name': 'Marta 6123'}, 'Falta el nombre y apellidos del cliente'),
            ({'vat': False}, 'Falta la cédula del cliente.'),
            ({'vat': 'N/A'}, 'La cédula del cliente está mal escrita'),
            ({'vat': '8123456'}, 'La cédula del cliente está mal escrita'),
            ({'email': False}, 'Falta el correo electrónico del cliente.'),
            ({'email': 'marta@gmial.com'}, '¿quisiste decir marta@gmail.com?'),
            ({'email': 'notiene@gmail.com'}, 'El correo del cliente no sirve'),
            ({'phone': False}, 'Falta el número de celular del cliente.'),
            ({'phone': '123'}, 'El celular del cliente no es válido'),
            ({'street': False}, 'Falta la dirección exacta: la calle o la barriada.'),
            ({'city': False}, 'Falta la ciudad o el distrito de la dirección.'),
            ({'street2': False}, 'Falta el número de casa o cómo llegar'),
        ]
        partner, caso, orden = self.preparar()
        self.a_domicilio_sin_exigir_entrega(orden)
        antes = (orden.require_payment, orden.require_signature, orden.prepayment_percent, orden.access_token)
        completos = {campo: partner[campo] for campo in ('name', 'vat', 'email', 'phone', 'street', 'city', 'street2')}
        for cambio, esperado in casos:
            with self.subTest(cambio=cambio):
                partner.sudo().write({**completos, **cambio})
                resultado = self.enlace(caso, orden)
                self.assertFalse(resultado['listo'])
                self.assertIsNone(resultado['enlace'])
                self.assertEqual(len(resultado['faltan']), 1, resultado['faltan'])
                self.assertIn(esperado, resultado['faltan'][0])
                orden.invalidate_recordset()
                self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent,
                                  orden.access_token), antes, 'con datos incompletos la venta no se toca')

    def test_sin_ningun_dato_los_dice_todos_en_palabras_sencillas(self):
        partner, caso, orden = self.preparar(completo=False)
        partner.sudo().write({'name': 'Marta', 'email': False, 'phone': False})
        self.a_domicilio_sin_exigir_entrega(orden)
        faltan = self.enlace(caso, orden)['faltan']
        self.assertEqual(len(faltan), 7, faltan)   # nombre, cédula, correo, celular y las tres partes de la dirección
        self.assertFalse(any('Traceback' in f or 'Error' in f for f in faltan))

    def test_con_todo_da_el_enlace_para_pagar_el_total_sin_firma_ni_sesion(self):
        _partner, caso, orden = self.preparar()
        resultado = self.enlace(caso, orden)
        self.assertTrue(resultado['listo'])
        self.assertEqual(resultado['faltan'], [])
        orden.invalidate_recordset()
        enlace = resultado['enlace']
        self.assertIn(f'/my/orders/{orden.id}?access_token={orden.access_token}', enlace)
        self.assertTrue(orden.access_token)
        self.assertIn('allow_payment=yes', enlace, 'abre directo la ventana de pago')
        self.assertTrue(enlace.startswith(orden.get_base_url()))
        self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent), (True, False, 1.0))
        self.assertTrue(orden._has_to_be_paid())
        self.assertFalse(orden._has_to_be_signed())
        self.assertEqual(orden._get_prepayment_required_amount(), orden.amount_total, 'paga el TOTAL')
        self.assertEqual(resultado['total'], round(orden.amount_total, 2))
        self.assertEqual(orden.dcasa_za_caso_id, caso, 'el pago queda como pago de la Zona')
        nota = self.eventos(caso, 'nota').filtered(lambda e: 'enlace de pago' in (e.detalle or ''))
        self.assertEqual(nota.datos, {'orden_id': orden.id})

    def test_si_retira_en_la_tienda_no_hace_falta_la_direccion(self):
        _partner, caso, orden = self.preparar(street=False, city=False, street2=False)
        self.a_domicilio_sin_exigir_entrega(orden)
        self.assertEqual(len(self.enlace(caso, orden)['faltan']), 3)
        with patch.object(type(self.Caso), '_za_es_retiro', return_value=True):
            resultado = self.enlace(caso, orden)
        self.assertTrue(resultado['listo'], resultado['faltan'])

    def test_la_direccion_es_la_de_la_entrega(self):
        partner, caso, orden = self.preparar(street=False, city=False, street2=False)
        entrega = self.env['res.partner'].create({
            'name': 'Casa de la mamá', 'type': 'delivery', 'parent_id': partner.id, 'street': 'Barriada Costa Verde',
            'city': 'La Chorrera', 'street2': 'Casa 40, frente al parque'})
        orden.sudo().partner_shipping_id = entrega
        self.assertTrue(self.enlace(caso, orden)['listo'])

    def test_una_venta_confirmada_sin_pago_cobra_su_total_con_el_enlace(self):
        _partner, caso, orden = self.preparar()
        self.confirmada(orden)
        enlace = self.enlace(caso, orden)['enlace']
        self.assertIn(f'payment_amount={orden.amount_total:.2f}', enlace)

    def test_pagada_cancelada_o_vencida_no_da_enlace(self):
        _partner, caso, orden = self.preparar()
        with patch.object(type(self.Caso), '_za_pago_confirmado', return_value=True):
            with self.assertRaisesRegex(UserError, 'ya'):
                self.enlace(caso, orden)
        orden.sudo().validity_date = fields.Date.today() - timedelta(days=1)
        with self.assertRaisesRegex(UserError, 'ya venció'):
            self.enlace(caso, orden)
        orden.sudo().validity_date = fields.Date.today() + timedelta(days=5)
        orden.sudo()._action_cancel()
        with self.assertRaises(UserError):
            self.enlace(caso, orden)

    def test_ya_pagada_por_caja_no_da_otro_enlace(self):
        _partner, caso, orden = self.preparar()
        self.confirmada(orden)
        factura = self.facturada(orden)
        self.cobra_caja_sin_que_la_zona_lo_vea(factura)
        # Con el pago de Caja la venta se cierra sola y el caso también: tampoco hay enlace.
        with self.assertRaisesRegex(UserError, 'pago registrado|cerrado'):
            self.enlace(caso, orden)

    def test_solo_la_zona_y_gerencia_lo_sacan(self):
        _partner, caso, orden = self.preparar()
        for usuario in (self.vendedora, self.caja, self.interno, self.portal):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.enlace(caso, orden, usuario)
        with self.assertRaisesRegex(AccessError, 'solo escribe en la Zona por el MCP'):
            self.enlace(caso, orden, self.agente)
        self.assertTrue(self.enlace(caso, orden, self.gerencia)['listo'])

    def test_el_sitio_y_la_tarjeta_mandan_el_mismo_enlace_validado(self):
        partner, caso, orden = self.preparar(completo=False)
        with self.assertRaisesRegex(UserError, 'faltan datos del cliente'):
            self.za.za_enviar_pago(caso.id, orden.id, 'web')
        proveedor = self.env['payment.provider'].search([], limit=1)
        with patch.object(type(self.Caso), '_za_proveedor_en_linea', return_value=proveedor), \
                self.assertRaisesRegex(UserError, 'Falta la cédula del cliente'):
            self.za.za_enviar_pago(caso.id, orden.id, 'tarjeta')
        self.assertFalse(self.envios(), 'con datos incompletos no sale nada')
        self.completar_datos(partner)
        self.za.za_enviar_pago(caso.id, orden.id, 'web')
        texto = self.envios()[-1]['texto']
        self.assertIn('allow_payment=yes', texto)
        self.assertIn('sin crear cuenta', texto)
        orden.invalidate_recordset()
        self.assertTrue(orden._has_to_be_paid())


@tagged('post_install', '-at_install')
class TestEnlaceSinSesion(HttpCase):
    """Un visitante SIN sesión abre el enlace y ve la ventana para pagar el total (no lo manda a iniciar sesión)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Rosa Enlace Prueba', 'vat': '8-765-4321', 'email': 'rosa.enlace@example.com',
            'phone': '+507 6555-0101', 'street': 'Calle 3, Barriada Guadalupe', 'street2': 'Casa 7, portón verde',
            'city': 'La Chorrera'})
        producto = cls.env['product.product'].create({
            'name': 'ZAPATERA ENLACE DE PRUEBA', 'type': 'consu', 'list_price': 120.0, 'sale_ok': True})
        cls.orden = cls.env['sale.order'].create({
            'partner_id': cls.cliente.id, 'require_payment': False, 'require_signature': True,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1})]})
        # Envío o retiro obligatorio (2026-12-19): sin decir cómo se entrega no sale el enlace; aquí retira.
        retiro = cls.env['dcasa.za.caso']._za_metodo_retiro()
        if retiro:
            cls.orden.carrier_id = retiro
        # Al menos una forma de pago en línea encendida y publicada (en producción: Tilopay y, si está, Yappy).
        cls.formas = cls.env['payment.provider'].sudo().search(
            [('state', 'in', ('enabled', 'test')), ('is_published', '=', True)])

    def test_el_enlace_abre_la_ventana_de_pago_sin_iniciar_sesion(self):
        Caso = self.env['dcasa.za.caso']
        self.assertEqual(Caso._za_datos_que_faltan(self.orden), [])
        enlace = Caso._za_url_de_pago(self.orden)
        ruta = enlace[len(self.orden.get_base_url()):]
        self.assertTrue(ruta.startswith(f'/my/orders/{self.orden.id}?access_token='))
        respuesta = self.url_open(ruta, allow_redirects=False)
        self.assertEqual(respuesta.status_code, 200, 'sin sesión no lo manda a /web/login')
        html = respuesta.text
        self.assertIn('o_sale_portal_paynow', html, 'el botón para pagar')
        self.assertIn('sale_order_modal_validate', html, 'la ventana de pago (no la de firma)')
        self.assertNotIn('Sign &amp; Pay', html)
        self.assertIn('Pagar tu pedido', html)
        if self.formas:
            self.assertIn('o_payment_radio', html, 'las formas de pago que se ofrecen al público')

    def test_sin_el_token_no_entra(self):
        self.env['dcasa.za.caso']._za_url_de_pago(self.orden)
        respuesta = self.url_open(f'/my/orders/{self.orden.id}', allow_redirects=False)
        self.assertIn(respuesta.status_code, (302, 303))
        self.assertNotIn(self.cliente.name, respuesta.text)


@tagged('post_install', '-at_install')
class TestEnlaceEnElNavegador(FuncionesCase):
    """El botón «Enlace de pago» de «Cerrar venta»: dice qué falta o da el enlace para copiar o mandar."""

    def test_sin_datos_completos_dice_que_falta(self):
        caso = self.caso_con_chat('Rosa Enlace')
        self.cotizada(caso).sudo().carrier_id = False   # a domicilio: también pide la dirección
        self.js("""
            await abrirCierre('Rosa Enlace');
            await clic('.o_za_cv_enlace_boton');
            const faltan = await esperar(() => document.querySelector('.o_za_cv_enlace_faltan'), 'lo que falta');
            for (const frase of ['Falta la cédula del cliente', 'Falta la dirección exacta']) {
                if (!texto(faltan).includes(frase)) {
                    throw new Error('Falta decir: ' + frase + ' · ' + texto(faltan));
                }
            }
            if (!faltan.querySelector('.o_za_cv_enlace_completar')) { throw new Error('Falta «Completar los datos»'); }
            if (document.querySelector('.o_za_cv_enlace_url')) { throw new Error('Sin datos no hay enlace'); }
            sinErrores();
        """)

    def test_con_datos_completos_da_el_enlace_y_lo_manda(self):
        caso = self.caso_con_chat('Rosa Completa')
        caso.partner_id.sudo().write({'vat': '8-321-654', 'street': 'Calle 3, Barriada Guadalupe',
                                      'street2': 'Casa 7, portón verde', 'city': 'La Chorrera'})
        orden = self.cotizada(caso)
        retiro = self.Caso._za_metodo_retiro()   # envío o retiro obligatorio (2026-12-19)
        if retiro:
            orden.sudo().carrier_id = retiro
        self.js("""
            await abrirCierre('Rosa Completa');
            await clic('.o_za_cv_enlace_boton');
            const url = await esperar(() => document.querySelector('.o_za_cv_enlace_url'), 'el enlace');
            if (!url.value.includes('access_token=') || !url.value.includes('allow_payment=yes')) {
                throw new Error('Enlace: ' + url.value);
            }
            if (!texto(document.querySelector('.o_za_cv_enlace_listo')).includes('sin iniciar sesión')) {
                throw new Error('Falta decir que paga sin iniciar sesión');
            }
            await clic('.o_za_cv_enlace_enviar');
            await esperar(() => texto(document.querySelector('.o_za_cv')).includes('Enlace de pago mandado al cliente'),
                'el aviso de enviado');
            sinErrores();
        """)
        orden.invalidate_recordset()
        self.assertTrue(orden._has_to_be_paid())
        self.assertTrue(any('allow_payment=yes' in (envio or {}).get('texto', '') for envio in self.envios_al_worker()))
