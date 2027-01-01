"""Comprar sin cuenta con el celular (o el correo) de un cliente que ya existe (pedido del dueño, 2026-12-19).

Antes el checkout decía «Ese celular ya está registrado…» y la persona no podía comprar (una clienta de WhatsApp perdió
así una zapatera). Ahora la compra sigue, lo escrito queda en un contacto de compra sin cuenta dentro de la ficha y el
visitante no ve nada de esa ficha (dcasa_contactos, compra_sin_cuenta.py; test_privacidad_checkout.py)."""
import os
import re
from unittest.mock import patch

from odoo import Command
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.website_dcasa.controllers.main import DcasaCheckout
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger

CALLE = 'Calle Privada 55'
PLAYA = 'Casa de Playa 9'
CORREO = 'clienta.whatsapp@correo.com'
CEDULA = '8-888-8888'
PRIVADOS = (CALLE, PLAYA, CORREO, CEDULA, 'CLIENTA DE WHATSAPP', 'Su casa de playa', '6777-0404')
ESCRITO = {'name': 'Mariela Compra Web', 'email': 'mariela.web@correo.com', 'phone': '6777-0202',
           'street': 'Calle Escrita 12', 'street2': 'Casa verde, frente a la escuela', 'city': 'La Chorrera'}


@tagged('post_install', '-at_install')
class TestCompraSinCuenta(HttpCase):

    def setUp(self):
        super().setUp()
        self.website = self.env.ref('website.default_website')
        self.panama = self.env.ref('base.pa')
        self.producto = self.env['product.product'].create({
            'name': 'ZAPATERA DE PRUEBA', 'type': 'consu', 'list_price': 80.0, 'is_published': True,
            'sale_ok': True})
        # La ficha que Juan creó por WhatsApp: el mismo celular que la compradora va a escribir.
        self.ficha = self.env['res.partner'].create({
            'name': 'CLIENTA DE WHATSAPP', 'phone': '+507 6777-0202', 'email': CORREO, 'vat': CEDULA,
            'street': CALLE, 'city': 'Arraiján', 'country_id': self.panama.id})
        self.ficha._dcasa_asegurar_ficha()
        self.playa = self.env['res.partner'].create({
            'name': 'Su casa de playa', 'parent_id': self.ficha.id, 'type': 'delivery', 'street': PLAYA,
            'city': 'Coronado', 'country_id': self.panama.id, 'phone': '6777-0404'})
        self.antes = self.ficha.read(['name', 'phone', 'email', 'vat', 'street', 'city', 'dcasa_saldo'])[0]
        self.authenticate(None, None)

    def _csrf(self):
        return re.search(r'csrf_token: "([^"]+)"', self.url_open('/socios/terminos').text).group(1)

    def _carrito(self):
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.producto.product_tmpl_id.id, 'product_id': self.producto.id, 'quantity': 1})
        return self.env['sale.order'].search([('website_id', '=', self.website.id)], order='id desc', limit=1)

    def _escribir_direccion(self, **cambios):
        datos = dict(ESCRITO, **cambios)
        return self.url_open('/shop/address/submit', data={
            'csrf_token': self._csrf(), 'address_type': 'delivery', 'use_delivery_as_billing': 'true',
            'country_id': self.panama.id, **datos})

    def _comprar(self, **cambios):
        orden = self._carrito()
        respuesta = self._escribir_direccion(**cambios)
        orden.invalidate_recordset()
        return orden, respuesta

    # --- La compra sigue --------------------------------------------------------------------------------------------

    def test_con_el_celular_de_una_ficha_la_compra_sigue_hasta_el_checkout(self):
        orden, respuesta = self._comprar()
        self.assertEqual(respuesta.status_code, 200)
        datos = respuesta.json()
        self.assertFalse(datos.get('invalid_fields'), datos)
        self.assertIn('/shop/checkout', datos.get('redirectUrl', ''))
        contacto = orden.partner_id
        self.assertTrue(contacto.dcasa_compra_sin_cuenta)
        self.assertEqual(contacto.parent_id, self.ficha, 'Un celular, una persona: cuelga de su ficha')
        self.assertEqual(contacto.commercial_partner_id, contacto, 'Su propia ficha comercial')
        self.assertEqual(orden.partner_invoice_id, contacto)
        self.assertEqual(orden.partner_shipping_id, contacto)
        pagina = self.url_open('/shop/checkout')
        self.assertEqual(pagina.status_code, 200)
        self.assertIn('¿Ya compraste con nosotros?', pagina.text)
        self.assertIn('Seguir con mi compra', pagina.text)
        self.assertIn('Calle Escrita 12', pagina.text)

    def test_la_factura_y_el_pedido_usan_lo_que_escribio(self):
        orden, _respuesta = self._comprar()
        contacto = orden.partner_id
        for campo in ('name', 'email', 'street', 'street2', 'city'):
            self.assertEqual(contacto[campo], ESCRITO[campo], campo)
        self.assertEqual(contacto.dcasa_telefono_llave, self.ficha.dcasa_telefono_llave)
        self.assertEqual(contacto.display_name, ESCRITO['name'], 'Sin «Ficha, …» delante del nombre')
        self.assertFalse(contacto.vat, 'La cédula de la ficha no se le copia')
        factura_valores = orden._prepare_invoice()
        self.assertEqual(factura_valores['partner_id'], contacto.id)
        self.assertNotEqual(orden.partner_invoice_id.commercial_partner_id, self.ficha)

    def test_la_ficha_no_cambia_y_no_se_le_cuelga_otra_cosa(self):
        self._comprar()
        self.ficha.invalidate_recordset()
        self.assertEqual(self.ficha.read(list(self.antes))[0], self.antes)
        self.assertEqual((self.ficha.child_ids - self.playa).mapped('dcasa_compra_sin_cuenta'), [True])
        # Cambiar después la cédula de la ficha no se la baja al contacto de la compra.
        self.ficha.write({'vat': '8-999-9999'})
        self.assertFalse((self.ficha.child_ids - self.playa).vat)

    def test_nada_de_la_ficha_sale_en_ninguna_pagina_del_visitante(self):
        orden, respuesta = self._comprar()
        textos = [respuesta.text]
        for ruta in ('/shop/checkout', '/shop/address', '/shop/address?address_type=delivery',
                     f'/shop/address?partner_id={orden.partner_id.id}', '/shop/cart', '/shop/payment',
                     f'/shop/address?partner_id={self.playa.id}', f'/shop/address?partner_id={self.ficha.id}'):
            textos.append(self.url_open(ruta).text)
        for texto in textos:
            for privado in PRIVADOS:
                self.assertNotIn(privado, texto)

    def test_no_puede_usar_ni_editar_lo_de_la_ficha(self):
        orden, _respuesta = self._comprar()
        for partner in (self.playa, self.ficha):
            with self.subTest(partner=partner.name):
                self.url_open('/shop/address/submit', data={
                    'csrf_token': self._csrf(), 'partner_id': partner.id, 'address_type': 'delivery',
                    'name': 'Cambiado', 'email': 'cambio@correo.com', 'phone': '6777-0909', 'street': 'Otra 2',
                    'city': 'Capira', 'country_id': self.panama.id})
                try:
                    self.make_jsonrpc_request('/shop/update_address', {
                        'partner_id': partner.id, 'address_type': 'delivery'})
                except Exception:  # noqa: BLE001 — rechazado (Forbidden): es lo esperado
                    pass
        (self.playa | self.ficha).invalidate_recordset()
        orden.invalidate_recordset()
        self.assertEqual(self.playa.street, PLAYA)
        self.assertEqual(self.ficha.street, CALLE)
        self.assertNotIn(orden.partner_shipping_id, self.playa | self.ficha)

    def test_el_visitante_nunca_ve_ni_usa_los_puntos_de_la_ficha(self):
        self.startPatcher(patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'}))
        self.ficha._dcasa_guardar_pin('482915')
        self.env['dcasa.movimiento']._asentar(self.ficha, 'ajuste', 1500, 'test', motivo='Saldo de prueba')
        orden, _respuesta = self._comprar()
        publico = self.website.user_id
        self.assertFalse(orden.with_user(publico)._dcasa_socio_del_carrito())
        self.assertFalse(orden._dcasa_socio_del_carrito(), 'Su ficha comercial no es socia')
        self.url_open('/socios/carrito/usar', data={
            'csrf_token': self._csrf(), 'premio_id': self.env.ref('dcasa_socios.premio_desc_10').id})
        orden.invalidate_recordset()
        self.assertFalse(orden.order_line.dcasa_canje_id, 'No se canjeó nada')
        self.assertNotIn('1,500', self.url_open('/shop/cart').text)
        self.assertEqual(self.ficha.dcasa_saldo, 1500)

    def test_queda_una_nota_para_el_equipo_que_el_cliente_no_ve(self):
        orden, _respuesta = self._comprar()
        notas = orden.message_ids.filtered(lambda m: 'Compra web sin cuenta' in (m.body or ''))
        self.assertTrue(notas)
        self.assertTrue(all(nota.subtype_id == self.env.ref('mail.mt_note') for nota in notas), 'Nota interna')
        self.assertTrue(self.ficha.message_ids.filtered(lambda m: 'Compra web sin cuenta' in (m.body or '')))

    # --- Celular y correo de personas distintas ---------------------------------------------------------------------

    def test_si_el_celular_es_de_una_y_el_correo_de_otra_gana_la_del_celular(self):
        otra = self.env['res.partner'].create({'name': 'DUEÑA DEL CORREO', 'phone': '6777-0606',
                                               'email': ESCRITO['email']})
        orden, respuesta = self._comprar()
        self.assertFalse(respuesta.json().get('invalid_fields'))
        self.assertEqual(orden.partner_id.parent_id, self.ficha)
        otra.invalidate_recordset()
        self.assertFalse(otra.child_ids, 'A la del correo no se le toca nada')
        self.assertEqual(otra.email, ESCRITO['email'])

    def test_solo_con_el_correo_de_una_ficha_tambien_sigue(self):
        orden, respuesta = self._comprar(phone='6777-0707', email=CORREO)
        self.assertFalse(respuesta.json().get('invalid_fields'))
        self.assertEqual(orden.partner_id.parent_id, self.ficha)
        self.assertTrue(orden.partner_id.dcasa_compra_sin_cuenta)

    def test_con_el_celular_de_quien_ya_tiene_cuenta_tambien_sigue(self):
        usuaria = new_test_user(self.env, login='ya_tiene_cuenta', groups='base.group_portal', name='CON CUENTA')
        usuaria.partner_id.write({'phone': '6777-0808'})
        orden, respuesta = self._comprar(phone='6777-0808')
        self.assertFalse(respuesta.json().get('invalid_fields'))
        self.assertEqual(orden.partner_id.parent_id, usuaria.partner_id)
        self.assertNotIn('CON CUENTA', self.url_open('/shop/checkout').text)

    def test_con_datos_de_nadie_es_una_ficha_nueva_como_siempre(self):
        orden, _respuesta = self._comprar(phone='6777-0909', email='nadie.mas@correo.com')
        self.assertFalse(orden.partner_id.parent_id)
        self.assertFalse(orden.partner_id.dcasa_compra_sin_cuenta)
        self.assertNotIn('¿Ya compraste con nosotros?', self.url_open('/shop/checkout').text)

    def test_el_celular_del_equipo_no_cuelga_la_compra_de_un_empleado(self):
        equipo = new_test_user(self.env, login='vendedora_x', groups='base.group_user', name='VENDEDORA X')
        equipo.partner_id.write({'phone': '6777-0505'})
        orden, _respuesta = self._comprar(phone='6777-0505', email='otra.mas@correo.com')
        self.assertNotEqual(orden.partner_id.parent_id, equipo.partner_id)

    # --- La clienta, con su cuenta ----------------------------------------------------------------------------------

    def test_con_su_cuenta_la_clienta_no_ve_ni_edita_la_compra_sin_cuenta(self):
        """Puede que no sea ella (un celular mal escrito): hasta que el equipo confirme, lo escrito no le sale."""
        orden, _respuesta = self._comprar()
        contacto = orden.partner_id
        usuaria = self.env['res.users'].create({
            'name': 'CLIENTA DE WHATSAPP', 'login': 'clienta_wa', 'password': 'clave-clienta-123',
            'partner_id': self.ficha.id, 'group_ids': [Command.set(self.env.ref('base.group_portal').ids)]})
        self.authenticate(usuaria.login, 'clave-clienta-123')
        self._carrito()
        pagina = self.url_open('/shop/checkout').text
        self.assertIn(PLAYA, pagina, 'Lo suyo sí')
        self.assertNotIn('Calle Escrita 12', pagina)
        self.assertNotIn('Calle Escrita 12', self.url_open('/my/addresses').text)
        self.assertFalse(contacto.with_user(usuaria).sudo()._can_be_edited_by_current_customer())
        self.assertNotIn('¿Ya compraste con nosotros?', pagina, 'La nota es solo para quien no entró')

    def test_con_su_cuenta_no_abre_el_pedido_ni_la_factura_de_la_compra_sin_cuenta(self):
        """Lo mismo, por las páginas de los documentos y por «lo que falta por opinar»."""
        orden, _respuesta = self._comprar()
        orden.action_confirm()
        factura = orden._create_invoices()
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({})._create_payments()
        self.env['res.users'].create({
            'name': 'CLIENTA DE WHATSAPP', 'login': 'clienta_wa2', 'password': 'clave-clienta-123',
            'partner_id': self.ficha.id, 'group_ids': [Command.set(self.env.ref('base.group_portal').ids)]})
        self.authenticate('clienta_wa2', 'clave-clienta-123')
        for ruta in ('/my', '/my/orders', '/my/invoices', f'/my/orders/{orden.id}', f'/my/invoices/{factura.id}'):
            pagina = self.url_open(ruta).text
            for ajeno in (orden.name, factura.name, 'Calle Escrita 12', 'Mariela Compra Web'):
                self.assertNotIn(ajeno, pagina, ruta)
        # Tampoco poniéndola en su propio carrito con el número del contacto (Odoo ahí busca con sudo).
        entrega = self.env['res.partner'].create({
            'name': 'Mariela entrega', 'parent_id': orden.partner_id.id, 'type': 'delivery',
            'street': 'Calle Escrita 12'})
        carrito = self._carrito()
        self.assertEqual(carrito.partner_id, self.ficha)
        for contacto in (orden.partner_id, entrega):
            for tipo in ('delivery', 'billing'):
                with self.assertRaises(JsonRpcException, msg=f'{contacto.name} {tipo}'), mute_logger('odoo.http'):
                    self.make_jsonrpc_request('/shop/update_address', {'partner_id': contacto.id, 'address_type': tipo})
        self.make_jsonrpc_request('/shop/update_address', {'partner_id': self.playa.id, 'address_type': 'delivery'})
        carrito.invalidate_recordset()
        self.assertEqual((carrito.partner_shipping_id, carrito.partner_invoice_id), (self.playa, self.ficha))
        Resena = self.env['dcasa.resena']
        self.assertNotIn(factura, Resena._dcasa_facturas_pagadas(self.ficha))
        self.assertIn(factura, Resena._dcasa_facturas_pagadas(orden.partner_id), 'Quien compró sí puede opinar')

    def test_el_pago_expres_no_reusa_el_contacto_de_la_compra_sin_cuenta(self):
        orden, _respuesta = self._comprar()
        ajeno = orden.partner_id
        campos = ('street', 'city', 'country_id')

        def buscar(duena, direccion):
            datos = {c: direccion[c].id if c == 'country_id' else direccion[c] for c in campos}
            with MockRequest(self.env, website=self.website):
                return DcasaCheckout()._find_child_partner(duena.id, datos)
        self.assertFalse(buscar(self.ficha, ajeno))
        self.assertEqual(buscar(self.ficha, self.playa), self.playa.id, 'Lo suyo sí')
        self.assertEqual(buscar(ajeno, ajeno), ajeno.id, 'Y quien compró sin cuenta, lo de ella')

    def test_el_visitante_llega_a_pagar_y_abre_su_pedido_y_su_factura_con_el_enlace(self):
        """Las reglas que tapan la compra de otra persona (dcasa_contactos, portal_compra_sin_cuenta.xml) valen también
        para el visitante, y su compra es justo de un contacto sin cuenta: no le pueden cerrar la suya."""
        proveedor = self.env['payment.provider'].sudo().search([('code', '=', 'custom')], limit=1)
        if proveedor:
            proveedor.write({'state': 'enabled', 'is_published': True})
        orden, _respuesta = self._comprar()
        self.assertTrue(orden.partner_id.dcasa_compra_sin_cuenta)
        for ruta in ('/shop/cart', '/shop/checkout', '/shop/payment'):
            pagina = self.url_open(ruta)
            self.assertEqual(pagina.status_code, 200, ruta)
            self.assertTrue(pagina.url.split('?')[0].endswith(ruta), f'{ruta} lo mandó a {pagina.url}')
        self.assertIn('zapatera de prueba', self.url_open('/shop/cart').text.lower())
        orden.action_confirm()
        factura = orden._create_invoices()
        factura.action_post()
        self.authenticate(None, None)                       # otro teléfono: solo tiene el enlace
        for documento in (orden, factura):
            enlace = documento.get_portal_url()
            pagina = self.url_open(enlace)
            self.assertEqual(pagina.status_code, 200)
            self.assertIn(documento.name, pagina.text, documento._name)
            reporte = self.url_open(f'{enlace}&report_type=html').text.lower()
            self.assertIn('zapatera de prueba', reporte, documento._name)
            self.assertNotIn(documento.name, self.url_open(enlace.split('?')[0]).text, 'Sin el enlace, nada')
