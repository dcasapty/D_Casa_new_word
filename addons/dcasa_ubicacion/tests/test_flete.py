"""Las dos entregas de la tienda web y el flete hasta Ferguson (models/flete.py, docs/ENVIOS.md › 2026-12-15).

Lo que pasó (S03468): una compra a San Francisco (Ciudad de Panamá) pagó solo el «flete» de $5: sin precio de la tabla
para la dirección, la única entrega a domicilio se volvió el flete sin que la clienta pudiera escoger. Regla del dueño:
el cliente escoge entre A «Te lo llevamos a tu casa» (la tabla, con la casa marcada en el mapa; sin precio no se paga)
y B «Lo retiras en una sucursal de Ferguson» ($5 del ajuste, la casilla obligatoria, sin colchones). Darién: ninguna.
«Retiro en tienda», sin cambios."""
from datetime import datetime
from unittest.mock import patch

from odoo import Command
from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from ..controllers.publico import vista_previa
from ..models import flete
from .common import CERCA, UbicacionCase


@tagged('post_install', '-at_install')
class TestFleteWeb(UbicacionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.ferguson = Carrier._dcasa_ferguson_crear()
        cls.retiro = Carrier.search([('dcasa_por_cotizar', '=', False), ('dcasa_ferguson', '=', False),
                                     ('is_published', '=', True), ('delivery_type', '=', 'fixed')], limit=1)
        cls.sitio = cls.env['website'].get_current_website()
        cls.producto = cls.env['product.product'].create(
            {'name': 'Escritorio de prueba flete', 'type': 'consu', 'list_price': 300})
        cls.colchon = cls.env['product.product'].create(
            {'name': 'Colchón Ortopédico de prueba flete', 'type': 'consu', 'list_price': 400})
        cls.colchon.product_tmpl_id.dcasa_tipo_combo = 'colchon'
        diario = cls.env['account.journal'].search([('type', '=', 'bank')], limit=1)
        cls.proveedor = cls.env['payment.provider'].create(
            {'name': 'Pasarela de prueba flete', 'code': 'none', 'journal_id': diario.id})
        cls.metodo = cls.env.ref('payment.payment_method_card')

    def setUp(self):
        super().setUp()
        self.sitio.write({'dcasa_flete_transporte': flete.FLETE_DE_FABRICA, 'dcasa_ferguson_sin_colchon': True})

    # ------------------------------------------------------------------ ayudas
    def _cliente(self, **valores):
        self.__class__._numero = getattr(self.__class__, '_numero', 100) + 1
        datos = {'name': 'Cliente flete', 'phone': f'+507 6555-{self._numero:04d}',
                 'email': f'cliente.flete{self._numero}@example.com'}
        return self.env['res.partner'].create(dict(datos, **valores))

    def _con_casa(self, **valores):
        cliente = self._cliente(**valores)
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        return cliente

    def _carrito(self, carrier=None, cliente=None, web=True, aceptado=True, producto=None):
        orden = self.env['sale.order'].create({
            'partner_id': (cliente or self._cliente()).id,
            'website_id': self.sitio.id if web else False,
            'order_line': [Command.create({'product_id': (producto or self.producto).id, 'product_uom_qty': 1})],
        })
        orden._set_delivery_method(carrier or self.ferguson)
        if aceptado:
            orden._dcasa_flete_aceptar(True)            # la casilla del paso de entrega (ver test_la_casilla_...)
        return orden

    def _envio(self, orden):
        return orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)

    def _transaccion(self, orden):
        return self.env['payment.transaction'].create({
            'provider_id': self.proveedor.id, 'payment_method_id': self.metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(orden.ids)]})

    def _no_se_paga(self, orden, motivo):
        self.assertEqual(orden._dcasa_flete_bloqueo(), motivo)
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()     # /shop/payment/transaction (Tilopay incluido)
        with self.assertRaises(ValidationError):
            self._transaccion(orden)                    # enlace de pago, Mi cuenta, portal

    def _sin_precio_de_la_tabla(self, cliente):
        """El punto confirmado cae lejos de todo lugar de la tabla (más de 3 km): sin precio."""
        cliente.sudo().dcasa_ubic_lugar_id = False
        return cliente

    # ------------------------------------------------------------------ los ajustes y el método
    def test_los_ajustes_de_fabrica_y_el_metodo_de_ferguson(self):
        nuevo = self.env['website'].create({'name': 'Sitio nuevo flete'})
        self.assertEqual(nuevo.dcasa_flete_transporte, 5.0, 'la cifra del dueño (2026-12-14)')
        self.assertEqual(nuevo.dcasa_flete_texto_que, 'lo llevamos de la tienda a Ferguson.')
        self.assertEqual(nuevo.dcasa_flete_texto_casilla, 'Entiendo que Ferguson NO lo lleva a mi casa: lo retiro en '
                                                          'su sucursal y le pago a Ferguson su envío al retirar.')
        for campo in ('dcasa_flete_texto_que', 'dcasa_flete_texto_transporte', 'dcasa_flete_texto_resumen',
                      'dcasa_flete_texto_casilla'):
            self.assertNotIn('$15', nuevo[campo], 'sin la cifra que se leyó como el precio del envío (S03468)')
        self.assertTrue(nuevo.dcasa_ferguson_sin_colchon)
        self.assertEqual(nuevo.dcasa_ferguson_categ_excluidas_ids,
                         self.env.ref('website_dcasa.public_category_colchones'))
        ajustes = self.env['res.config.settings'].create({'dcasa_flete_transporte': 7.5})
        ajustes.execute()
        self.assertEqual(self.sitio.dcasa_flete_transporte, 7.5)
        # El método: publicado, después de la entrega a domicilio y de despacho para Bodega (no es un retiro en tienda).
        self.assertEqual(self.ferguson.name, flete.FERGUSON_NOMBRE)
        self.assertTrue(self.ferguson.is_published)
        self.assertFalse(self.ferguson.dcasa_por_cotizar)
        self.assertFalse(self.ferguson._dcasa_es_domicilio(), 'no lo lleva a la casa')
        self.assertFalse(self.ferguson.name.lower().startswith('retiro'), 'Bodega: «Para despachar»')
        if 'dcasa_es_retiro' in self.ferguson._fields:
            self.assertFalse(self.ferguson.dcasa_es_retiro)
        self.assertEqual(self.env['delivery.carrier']._dcasa_ferguson_crear(), self.ferguson, 'una sola vez')

    def test_al_actualizar_cambian_los_textos_viejos_y_se_respetan_los_de_gerencia(self):
        self.sitio.write({'dcasa_flete_texto_transporte': 'La transportista te cobra aparte el tramo a tu ciudad: '
                                                          'aprox. $5 a $15.',
                          'dcasa_flete_texto_casilla': 'Una casilla que escribió Gerencia.'})
        self.assertEqual(self.env['website']._dcasa_ferguson_preparar(), self.ferguson)
        self.assertEqual(self.sitio.dcasa_flete_texto_transporte, flete.TRANSPORTE_DE_FABRICA)
        self.assertEqual(self.sitio.dcasa_flete_texto_casilla, 'Una casilla que escribió Gerencia.')
        # El sitio que ya existía recibe las categorías de fábrica (los colchones) una sola vez.
        colchones = self.env.ref('website_dcasa.public_category_colchones')
        self.assertEqual(self.sitio.dcasa_ferguson_categ_excluidas_ids, colchones)
        self.sitio.dcasa_ferguson_categ_excluidas_ids = [Command.clear()]       # Gerencia las quita
        self.env['website']._dcasa_ferguson_preparar()
        self.assertFalse(self.sitio.dcasa_ferguson_categ_excluidas_ids, 'se respeta')

    # ------------------------------------------------------------------ A: te lo llevamos a tu casa
    def test_s03468_sin_precio_de_la_tabla_a_domicilio_nunca_se_vuelve_flete(self):
        """El punto confirmado (San Francisco) sin precio de la tabla: antes pagaba $5 de flete creyendo que era la
        entrega a su casa. Ahora «Te lo llevamos a tu casa» no se puede pagar y el flete no aparece solo."""
        cliente = self._sin_precio_de_la_tabla(self._con_casa(city='San Francisco'))
        orden = self._carrito(self.domicilio, cliente=cliente)
        self.assertEqual(orden._dcasa_flete_estado(), 'sin_precio')
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'), 'ni flete')
        self.assertFalse(orden.amount_delivery, 'nunca $5 en lugar de la entrega a domicilio')
        self._no_se_paga(orden, 'sin_precio')
        metodos = orden._get_delivery_methods()
        self.assertNotIn(self.domicilio, metodos, 'no sale en la lista')
        self.assertIn(self.ferguson, metodos)
        self.assertIn(self.retiro, metodos)
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), 'sin_precio')
        mensaje = orden._dcasa_flete_mensaje('sin_precio')
        self.assertIn(flete.FERGUSON_NOMBRE, mensaje)
        self.assertIn('Retiro en tienda', mensaje)
        self.assertIn('WhatsApp', mensaje)
        # Si Odoo tiene que cambiar el método, nunca escoge Ferguson solo: «Retiro en tienda».
        self.assertEqual(orden._get_preferred_delivery_method(metodos), self.retiro)
        # Con un lugar sin revisar a menos de 3 km (la tabla tampoco da precio), lo mismo.
        con_lugar = self._con_casa()
        self.env.cr.execute('UPDATE dcasa_envio_lugar SET revisado = FALSE WHERE id = %s', [self.villa.id])
        self.villa.invalidate_recordset(['revisado'])
        self.assertEqual(self._carrito(self.domicilio, cliente=con_lugar)._dcasa_flete_estado(), 'sin_precio')

    # --- «A dónde no vamos» (Envíos; la persona dueña, 2026-12-30)
    def _vetar(self, alcance='lugar'):
        return self.env['dcasa.envio.no.vamos'].with_user(self.gerencia_envios).create(
            {'lugar_id': self.villa.id, 'alcance': alcance})

    def test_no_vamos_no_se_paga_a_domicilio_y_al_quitarlo_si(self):
        cliente = self._con_casa()
        orden = self._carrito(self.domicilio, cliente=cliente)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        regla = self._vetar('corregimiento')
        otra = self._carrito(self.domicilio, cliente=cliente)
        self.assertEqual(otra._dcasa_flete_estado(), 'sin_precio')
        self._no_se_paga(otra, 'sin_precio')
        # El carrito que ya tenía el envío con su precio tampoco se paga.
        self._no_se_paga(orden, 'sin_precio')
        self.assertIn('No llegamos a domicilio hasta tu casa', orden._dcasa_flete_mensaje('sin_precio'))
        regla.active = False
        self.assertEqual(self._carrito(self.domicilio, cliente=cliente)._dcasa_flete_estado(), '')

    def test_no_vamos_la_pagina_del_enlace_y_su_respuesta(self):
        self.assertFalse(vista_previa(self.env, *CERCA)['no_vamos'])
        self._vetar()
        datos = vista_previa(self.env, *CERCA)
        self.assertTrue(datos['no_vamos'])
        self.assertIsNone(datos['precio'])
        self.assertEqual(self.env['dcasa.ubicacion']._precio(self.villa), {'con_precio': False, 'motivo': 'no_vamos'})

    def test_a_domicilio_la_direccion_escrita_no_basta_en_ninguna_provincia(self):
        """Odoo no trae las provincias de Panamá: la dirección escrita no tiene provincia (la otra causa del S03468)."""
        for ciudad in ('San Francisco', 'Chitré', ''):
            cliente = self._cliente(city=ciudad)
            cliente._dcasa_poner_escrita(referencia='Casa 3')
            orden = self._carrito(self.domicilio, cliente=cliente)
            self.assertEqual(orden._dcasa_flete_estado(), 'marcar_casa', ciudad)
            self.assertIn(self.domicilio, orden._get_delivery_methods(), 'sale, con «Marca tu casa»')
            self.assertFalse(orden.order_line.filtered('dcasa_flete_web'))
            self._no_se_paga(orden, 'marcar_casa')
        self.assertIn('Sí, aceptar', orden._dcasa_flete_mensaje('marcar_casa'))
        # Un punto sin confirmar tampoco basta.
        cliente = self._con_casa()
        cliente.sudo().dcasa_ubic_confirmada = False
        self.assertEqual(self._carrito(self.domicilio, cliente=cliente)._dcasa_flete_estado(), 'marcar_casa')

    def test_a_domicilio_con_la_casa_marcada_va_la_tarifa_de_la_tabla(self):
        orden = self._carrito(self.domicilio, cliente=self._con_casa())
        envio = self._envio(orden)
        precio = self.env['dcasa.ubicacion']._precio(self.villa)
        self.assertTrue(precio['con_precio'])
        self.assertEqual(envio.price_unit, precio['total'])
        self.assertFalse(envio.dcasa_flete_web)
        self.assertEqual(envio.dcasa_envio_lugar_id, self.villa)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '', 'a domicilio no se habla de Ferguson')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)

    def test_a_domicilio_y_ferguson_piden_celular_y_correo(self):
        casos = ((self.domicilio, self._con_casa(email=False)), (self.ferguson, self._cliente(phone=False)))
        for carrier, cliente in casos:
            orden = self._carrito(carrier, cliente=cliente)
            self._no_se_paga(orden, 'sin_contacto')
            self.assertIn('celular y tu correo', orden._dcasa_flete_mensaje('sin_contacto'))
        self._transaccion(self._carrito(self.retiro, cliente=self._cliente(email=False)))   # retiro: como siempre

    def test_marcar_la_casa_cambia_a_domicilio_desde_el_retiro_pero_no_desde_ferguson(self):
        cliente = self._cliente()
        retiro = self._carrito(self.retiro, cliente=cliente)
        cliente._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        self.assertTrue(retiro._dcasa_ubic_elegir_domicilio())
        self.assertEqual(retiro.carrier_id, self.domicilio)
        ferguson = self._carrito(cliente=cliente)
        self.assertFalse(ferguson._dcasa_ubic_elegir_domicilio(), 'Ferguson lo escogió el cliente')
        self.assertEqual(ferguson.carrier_id, self.ferguson)
        # Sin precio de la tabla para el punto, tampoco se pasa sola a domicilio.
        otro = self._cliente()
        lejos = self._carrito(self.retiro, cliente=otro)
        otro._dcasa_poner_ubicacion(*CERCA, 'gps', precision=8, referencia='Casa 3', confirmada=True)
        otro.sudo().dcasa_ubic_lugar_id = False
        self.assertFalse(lejos._dcasa_ubic_elegir_domicilio())

    def test_un_envio_que_puso_una_persona_se_respeta(self):
        orden = self._carrito(self.domicilio)
        self._envio(orden).with_user(self.gerencia_envios).write({'price_unit': 40})   # una persona cotizó el traslado
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_el_envio_que_ya_calculo_juan_o_andres_se_respeta(self):
        """«Flete solo si no se calcula el envío» (el dueño, 2026-12-14): el envío que Juan/Andrés/la Zona sumaron con
        el lugar de la tabla ya es un envío calculado; el checkout y /shop/payment no lo cambian."""
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        orden = self._carrito(self.domicilio)
        self.assertTrue(orden.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.assertEqual(orden._dcasa_flete_envio_calculado().dcasa_envio_lugar_id, self.villa)
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(self.domicilio.rate_shipment(orden)['price'], 25.0, 'el checkout no ve otro monto')
        orden._set_delivery_method(self.domicilio)                 # el checkout al elegir la entrega
        orden._recompute_cart()                                    # lo primero que hace /shop/payment
        envio = self._envio(orden)
        self.assertEqual((envio.price_unit, envio.dcasa_envio_lugar_id), (25.0, self.villa))
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'), 'ni flete')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)
        # Si ya no valen las reglas con que se sumó (Juan sin cotizar envíos), sin la casa marcada no se paga: nunca
        # el flete en su lugar.
        otra = self._carrito(self.domicilio)
        self.assertTrue(otra.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = False
        self.assertFalse(otra._dcasa_flete_envio_calculado())
        otra._recompute_cart()
        self.assertFalse(otra.order_line.filtered('dcasa_flete_web'))
        self.assertEqual(otra._dcasa_flete_bloqueo(), 'marcar_casa')

    def test_el_envio_calculado_a_un_lugar_de_darien_igual_se_bloquea(self):
        self.env['dcasa.juan.ajustes'].sudo().obtener().cotizar_envios = True
        orden = self._carrito(self.domicilio)
        self.assertTrue(orden.sudo()._dcasa_envio_poner(self.villa, 25.0)['puesto'])
        self.villa.sudo().write({'dist': 'Pinogana', 'prov': 'Darién'})
        self.assertTrue(orden._dcasa_destino_darien())
        self.assertFalse(orden._dcasa_flete_conservar_envio(self.domicilio))
        self._no_se_paga(orden, 'darien')

    # ------------------------------------------------------------------ B: Ferguson
    def test_ferguson_cobra_el_flete_del_ajuste(self):
        orden = self._carrito(cliente=self._cliente(city='Chitré'))
        envio = self._envio(orden)
        self.assertEqual(envio.price_unit, 5.0)
        self.assertTrue(envio.dcasa_flete_web)
        self.assertEqual(envio.name, flete.FERGUSON_LINEA)
        self.assertEqual(orden.amount_delivery, 5.0)
        self.assertEqual(orden._dcasa_flete_estado(), 'flete')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertIn(self.ferguson, orden._get_delivery_methods())
        self.assertIn(self.domicilio, orden._get_delivery_methods(), 'las dos opciones, para escoger')
        orden._check_cart_is_ready_to_be_paid()
        self._transaccion(orden)
        # Con la casa marcada en Panamá, también puede escoger Ferguson (las dos opciones).
        cerca = self._carrito(cliente=self._con_casa())
        self.assertEqual(cerca._dcasa_flete_estado(), 'flete')
        self.assertEqual((self.domicilio | self.ferguson) - cerca._get_delivery_methods(), self.env['delivery.carrier'])

    def test_ferguson_no_lleva_colchones_ni_combos_con_colchon(self):
        orden = self._carrito(producto=self.colchon)
        self.assertEqual(orden._dcasa_flete_estado(self.ferguson), 'colchon')
        self.assertNotIn(self.ferguson, orden._get_delivery_methods())
        self._no_se_paga(orden, 'colchon')
        self.assertIn('no lleva colchones', orden._dcasa_flete_mensaje('colchon'))
        combo = self.env['product.product'].create({'name': 'COMBO CAMA PRUEBA + COLCHÓN', 'type': 'consu',
                                                    'list_price': 900})
        self.assertEqual(self._carrito(producto=combo)._dcasa_flete_estado(), 'colchon', 'un combo con colchón')
        # Con el colchón y sin precio de la tabla para la casa: solo «Retiro en tienda» o WhatsApp.
        cliente = self._sin_precio_de_la_tabla(self._con_casa())
        lejos = self._carrito(self.retiro, cliente=cliente, producto=self.colchon)
        self.assertEqual(lejos._get_delivery_methods() & (self.domicilio | self.ferguson), self.env['delivery.carrier'])
        self.assertEqual(lejos._dcasa_flete_bloqueo_de_la_tienda(), 'sin_precio')
        mensaje = lejos._dcasa_flete_mensaje('sin_precio')
        self.assertNotIn('Ferguson', mensaje)
        self.assertIn('Retiro en tienda', mensaje)
        # Se apaga en Ajustes › Sitio web (cuando entre Servientrega): sale otra vez.
        self.sitio.write({'dcasa_ferguson_sin_colchon': False, 'dcasa_ferguson_categ_excluidas_ids': [Command.clear()]})
        self.assertEqual(orden._dcasa_flete_estado(self.ferguson), 'flete')

    def test_ferguson_no_lleva_las_categorias_del_ajuste_ni_sus_subcategorias(self):
        Categoria = self.env['product.public.category']
        padre = Categoria.create({'name': 'Bultos de prueba'})
        hija = Categoria.create({'name': 'Bultos grandes de prueba', 'parent_id': padre.id})
        bulto = self.env['product.product'].create({'name': 'Sofá de prueba', 'type': 'consu', 'list_price': 500,
                                                    'public_categ_ids': [Command.set(hija.ids)]})
        orden = self._carrito(self.retiro, producto=bulto)
        self.assertEqual(orden._dcasa_flete_estado(self.ferguson), 'flete')
        self.sitio.dcasa_ferguson_categ_excluidas_ids = [Command.link(padre.id)]
        self.assertEqual(orden._dcasa_flete_estado(self.ferguson), 'colchon')
        self.assertNotIn(self.ferguson, orden._get_delivery_methods())
        colchones = self.env.ref('website_dcasa.public_category_colchones')
        suelto = self.env['product.product'].create({'name': 'Base de prueba', 'type': 'consu', 'list_price': 50,
                                                     'public_categ_ids': [Command.set(colchones.ids)]})
        self.assertEqual(self._carrito(producto=suelto)._dcasa_flete_estado(), 'colchon', 'la categoría de fábrica')

    def test_ferguson_en_cero_no_sale(self):
        orden = self._carrito()
        self.sitio.dcasa_flete_transporte = 0
        self._no_se_paga(orden, 'sin_flete')
        self.assertNotIn(self.ferguson, orden._get_delivery_methods(), 'la opción no sale en el checkout')
        self.assertIn(self.retiro, orden._get_delivery_methods(), '«Retiro en tienda» sigue')
        orden._set_delivery_method(self.retiro)
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self._transaccion(orden)

    def test_un_carrito_viejo_con_el_flete_a_domicilio_no_se_paga(self):
        """Un carrito o un enlace de pago de ayer (a domicilio con el flete): no se abre un pago nuevo."""
        orden = self._carrito()
        orden.sudo().carrier_id = self.domicilio                   # como quedaron los del 2026-12-14
        self.assertTrue(orden._dcasa_flete_linea())
        self._no_se_paga(orden, 'marcar_casa')
        viejo = self._carrito()
        self._envio(viejo).sudo().write({'price_unit': 0})        # Ferguson sin el flete
        self._no_se_paga(viejo, 'falta_flete')
        viejo._set_delivery_method(self.ferguson)                  # lo que hace /shop/payment al rehacer el carrito
        self.assertEqual(viejo.amount_delivery, 5.0)
        self._transaccion(viejo)

    def test_ferguson_nunca_se_escoge_solo(self):
        orden = self._carrito(self.retiro)
        self.assertEqual(orden._get_preferred_delivery_method(self.ferguson | self.domicilio), self.domicilio)
        self.assertEqual(orden._get_preferred_delivery_method(self.ferguson), self.ferguson, 'si es la única')
        escogida = self._carrito()
        self.assertEqual(escogida._get_preferred_delivery_method(self.retiro | self.ferguson), self.ferguson,
                         'la que ya escogió se queda')

    # ------------------------------------------------------------------ pagos en curso
    def test_no_tumba_un_pago_en_curso(self):
        orden = self._carrito()
        tx = self._transaccion(orden)
        tx._set_pending()
        self.sitio.dcasa_flete_transporte = 0                      # Gerencia lo cambia con el pago abierto
        orden._dcasa_flete_aceptar(False)
        self.assertEqual(self._envio(orden).price_unit, 5.0, 'con un pago en curso el total no cambia')
        tx._set_done()
        self.assertEqual(tx.state, 'done')
        self.assertEqual(tx.amount, orden.amount_total)

    # ------------------------------------------------------------------ Darién
    def test_a_darien_no_se_envia_ni_por_ferguson(self):
        cliente = self._cliente(dcasa_provincia='Darién', city='Metetí')
        orden = self._carrito(self.retiro, cliente=cliente)
        metodos = orden._get_delivery_methods()
        self.assertNotIn(self.domicilio, metodos)
        self.assertNotIn(self.ferguson, metodos)
        self.assertIn(self.retiro, metodos)
        self.assertEqual(orden._dcasa_flete_bloqueo_de_la_tienda(), 'darien')
        self.assertIn('Darién', orden._dcasa_flete_mensaje('darien'))
        self.assertFalse(orden._dcasa_ubic_elegir_domicilio(), 'marcar la casa no la pasa a domicilio')
        self._transaccion(orden)                                   # con retiro sí se paga
        for carrier in (self.domicilio, self.ferguson):            # quien la fuerce (un carrito viejo)
            forzada = self._carrito(carrier, cliente=cliente)
            self.assertFalse(forzada.order_line.filtered('dcasa_flete_web'), 'ni flete')
            self._no_se_paga(forzada, 'darien')

    def test_darien_por_el_lugar_de_la_tabla_y_la_comarca(self):
        self.assertTrue(flete.es_darien('DARIEN'))
        self.assertTrue(flete.es_darien('', 'Comarca Emberá-Wounaan'))
        self.assertTrue(flete.es_darien('Chepigana'))
        self.assertFalse(flete.es_darien('Panamá Oeste', 'La Chorrera', 'Colón'))
        self.assertFalse(flete.es_darien('Guna Yala'), 'el dueño solo dijo Darién')
        self.villa.sudo().write({'dist': 'Pinogana', 'prov': 'Darién'})
        cliente = self._cliente()
        cliente.sudo().dcasa_ubic_lugar_id = self.villa
        orden = self._carrito(self.retiro, cliente=cliente)
        self.assertTrue(orden._dcasa_destino_darien())

    # ------------------------------------------------------------------ Retiro en tienda y el panel
    def test_con_retiro_en_tienda_nada_cambia(self):
        orden = self._carrito(self.retiro, aceptado=False)
        self.assertFalse(orden.amount_delivery)
        self.assertFalse(orden.order_line.filtered('dcasa_flete_web'))
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        self.assertEqual(orden._dcasa_flete_despacho_texto(), '')
        self.assertEqual(orden._dcasa_flete_texto_compra(), '')
        self.assertEqual(orden.dcasa_entrega_opcion, 'Retiro en tienda')
        self._transaccion(orden)

    def test_una_cotizacion_que_no_es_de_la_web_no_cambia(self):
        orden = self._carrito(self.domicilio, web=False)
        self.assertFalse(orden.amount_delivery, 'las cotizaciones del panel siguen «por cotizar» como hoy')
        self.assertEqual(orden._dcasa_flete_estado(), '')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')

    # ------------------------------------------------------------------ la casilla obligatoria
    def test_la_casilla_es_obligatoria_en_el_servidor(self):
        orden = self._carrito(aceptado=False)
        self.assertFalse(orden.dcasa_flete_aceptado)
        self._no_se_paga(orden, 'sin_aceptar')
        self.assertIn('Entiendo que Ferguson NO lo lleva a mi casa', orden._dcasa_flete_mensaje('sin_aceptar'))
        orden._dcasa_flete_aceptar(True)
        self.assertTrue(orden.dcasa_flete_aceptado, 'queda con fecha y hora en la orden')
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        tx = self._transaccion(orden)
        orden._dcasa_flete_aceptar(False)                        # la desmarca con el pago ya abierto
        tx._set_pending()
        tx._set_done()
        self.assertEqual(tx.state, 'done', 'un pago en curso no se toca')
        # A domicilio (con la casa) no hace falta.
        self._transaccion(self._carrito(self.domicilio, cliente=self._con_casa(), aceptado=False))
        confirmada = self._carrito(aceptado=False)
        confirmada.action_confirm()
        self.assertEqual(confirmada._dcasa_flete_bloqueo(), '', 'confirmada, no se le pide nada')

    def test_la_casilla_no_cambia_una_venta_confirmada_y_el_equipo_ve_la_opcion(self):
        orden = self._carrito(aceptado=False)
        orden._dcasa_flete_aceptar(True)
        self.assertTrue(orden.dcasa_flete_aceptado)
        orden._dcasa_flete_aceptar(False)
        self.assertFalse(orden.dcasa_flete_aceptado)
        orden.action_confirm()
        orden._dcasa_flete_aceptar(True)
        self.assertFalse(orden.dcasa_flete_aceptado, 'una venta confirmada no se cambia')
        vista = self.env.ref('dcasa_ubicacion.view_order_form_flete')
        self.assertIn('dcasa_flete_aceptado', vista.arch_db)
        self.assertIn('dcasa_entrega_opcion', vista.arch_db, 'el equipo ve la opción en la orden')
        self.assertEqual(orden.dcasa_entrega_opcion, 'Retiro en sucursal de Ferguson')
        self.assertEqual(self._carrito(self.domicilio, cliente=self._con_casa()).dcasa_entrega_opcion, 'A domicilio')

    # ------------------------------------------------------------------ los textos cortos (hora de Panamá)
    def test_los_textos_de_ferguson_con_la_hora_de_panama(self):
        orden = self._carrito()
        # 16:30 UTC = 11:30 a. m. en Panamá; 17:30 UTC = 12:30 p. m. (en UTC las dos serían «después de las 12»).
        antes, despues = datetime(2026, 12, 14, 16, 30), datetime(2026, 12, 14, 17, 30)
        self.assertEqual(orden._dcasa_flete_despacho_texto(antes), 'Antes de las 12 m.: sale hoy (lo más probable).')
        self.assertEqual(orden._dcasa_flete_despacho_texto(despues),
                         'Después de las 12 m.: sale mañana (lo más probable).')
        textos = orden._dcasa_flete_textos(antes)
        self.assertEqual(str(textos['que']), '<strong>$5</strong>: lo llevamos de la tienda a Ferguson.')
        self.assertEqual(str(textos['transporte']), 'Ferguson <strong>NO</strong> lo lleva a tu casa: lo retiras en '
                                                    'su sucursal y le pagas su envío al retirar.')
        self.sitio.dcasa_flete_texto_antes = ''                    # vacío = no sale
        self.assertEqual(orden._dcasa_flete_despacho_texto(antes), '')
        self.sitio.dcasa_flete_texto_casilla = ''                  # la casilla nunca queda sin texto
        self.assertEqual(orden._dcasa_flete_textos(antes)['casilla'], flete.CASILLA_DE_FABRICA)
        self.assertEqual(self._carrito(self.domicilio, cliente=self._con_casa())._dcasa_flete_textos(), {})
        # A dice la misma hora de corte (el dueño: después de las 12 m. no sale ese día hacia la ciudad).
        self.sitio.dcasa_flete_texto_antes = flete.ANTES_DE_FABRICA
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes), 'Antes de las 12 m.: sale hoy (lo más probable).')
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(despues),
                         'Después de las 12 m.: sale mañana (lo más probable).')
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes, carrier=self.ferguson), '', 'solo bajo A')
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(antes, carrier=self.retiro), '')
        self.assertEqual(self._carrito(self.domicilio, web=False)._dcasa_domicilio_despacho_texto(antes), '',
                         'una venta de mostrador no lo dice')
        casa.action_confirm()
        self.assertEqual(casa._dcasa_domicilio_despacho_texto(despues), '', 'ya comprada, la hora no se repite')
        orden.action_confirm()
        self.assertEqual(orden._dcasa_flete_despacho_texto(despues), '', 'ya comprada, la hora no se repite')
        # Pago, confirmación y correo: la opción, el flete y que Ferguson no lo lleva a la casa.
        self.assertEqual(str(orden._dcasa_flete_texto_compra()),
                         'Entrega: Retiro en sucursal de Ferguson.<br/>Flete <strong>$5</strong>: lo llevamos de la '
                         'tienda a Ferguson.<br/>Ferguson <strong>NO</strong> lo lleva a tu casa: lo retiras en su '
                         'sucursal y le pagas su envío al retirar.')
        self.assertTrue(str(orden._dcasa_flete_texto_compra(con_titulo=False)).startswith('Flete'))
        self.assertEqual(orden._dcasa_flete_titulo_compra(), 'Retiro en sucursal de Ferguson')
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        self.assertEqual(str(casa._dcasa_flete_texto_compra()), 'Entrega: A domicilio (te lo llevamos a tu casa).')
        self.assertEqual(casa._dcasa_flete_titulo_compra(), 'A domicilio')

    def test_con_ferguson_no_sale_la_frase_generica_del_plazo(self):
        self.sitio.dcasa_plazo_entrega = 'Tu pedido sale en máximo 1 o 2 días, según la demanda.'
        self.assertEqual(self._carrito()._dcasa_plazo_entrega_texto(), '', 'con Ferguson es redundante')
        calculado = self._carrito(self.domicilio, cliente=self._con_casa())
        self.assertIn('máximo 1 o 2 días', calculado._dcasa_plazo_entrega_texto(), 'a domicilio, igual')

    def test_el_correo_de_confirmacion_dice_la_opcion(self):
        plantilla = self.env.ref('sale.mail_template_sale_confirmation')
        self.assertIn('_dcasa_flete_texto_compra', plantilla.body_html)
        self.assertFalse(flete.flete_en_correo(self.env), 'repetirlo no cambia nada')
        orden = self._carrito()
        orden.action_confirm()
        cuerpo = plantilla._render_field('body_html', orden.ids)[orden.id]
        self.assertIn('Retiro en sucursal de Ferguson', cuerpo)
        self.assertIn('lo retiras en su sucursal', cuerpo)
        self.assertNotIn('lo más probable', cuerpo, 'corto: sin la hora')
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        casa.action_confirm()
        self.assertIn('Entrega: A domicilio', plantilla._render_field('body_html', casa.ids)[casa.id])
        retiro = self._carrito(self.retiro)
        retiro.action_confirm()
        cuerpo = plantilla._render_field('body_html', retiro.ids)[retiro.id]
        self.assertNotIn('Ferguson', cuerpo)
        self.assertNotIn('Entrega: A domicilio', cuerpo)

    def test_el_texto_nunca_lanza_un_error(self):
        orden = self._carrito()
        with patch.object(type(orden), '_dcasa_flete_cobra', side_effect=ValueError('prueba')), \
                self.assertLogs('odoo.addons.dcasa_ubicacion.models.flete', level='WARNING'):
            self.assertEqual(orden._dcasa_flete_despacho_texto(), '')
            self.assertEqual(orden._dcasa_flete_textos(), {})
        with patch.object(type(orden), '_dcasa_entrega_opcion', side_effect=ValueError('prueba')), \
                self.assertLogs('odoo.addons.dcasa_ubicacion.models.flete', level='WARNING'):
            self.assertEqual(orden._dcasa_flete_texto_compra(), '')

    # ------------------------------------------------------------------ el paso de entrega
    def _entregas(self, orden):
        return str(self.env['ir.ui.view']._render_template('website_sale.delivery_form', {
            'delivery_methods': orden._get_delivery_methods(), 'selected_dm_id': orden.carrier_id.id,
            'order': orden, 'website_sale_order': orden, 'website': self.sitio}))

    def _opcion(self, html, nombre):
        return html.split(nombre)[1].split('</li>', maxsplit=1)[0]

    def test_el_checkout_muestra_las_dos_opciones_separadas(self):
        orden = self._carrito(self.domicilio, cliente=self._con_casa(), aceptado=False)
        html = self._entregas(orden)
        self.assertIn('Te lo llevamos a tu casa', html)
        self.assertIn('Lo retiras en una sucursal de Ferguson', html)
        self.assertNotIn('Envío a provincia', html)
        self.assertNotIn('$15', html, 'sin la cifra que confundió a la clienta del S03468')
        ferguson = self._opcion(html, 'Lo retiras en una sucursal de Ferguson')
        self.assertEqual(ferguson.count('o_dcasa_flete_linea'), 3, 'máximo 3 líneas cortas')
        self.assertIn('<strong>$5</strong>: lo llevamos de la tienda a Ferguson.', ferguson)
        self.assertIn('Ferguson <strong>NO</strong> lo lleva a tu casa', ferguson)
        self.assertIn('name="o_dcasa_flete_casilla"', ferguson)
        self.assertNotIn('checked', ferguson.split('name="o_dcasa_flete_casilla"')[1].split('>')[0])
        casa = self._opcion(html, 'Te lo llevamos a tu casa')
        self.assertIn('Hasta Villa Prueba II', casa)
        self.assertIn('o_dcasa_domicilio_despacho', casa, 'A lleva la hora de corte, como Ferguson')
        self.assertTrue('sale hoy' in casa or 'sale mañana' in casa, casa)
        self.assertNotIn('o_dcasa_plazo_linea', casa, 'sin la frase general «máximo 1 o 2 días», que la contradecía')
        self.assertNotIn('o_dcasa_marcar_casa', casa, 'con la casa marcada se puede pagar')
        self.assertNotIn('o_dcasa_flete_casilla', casa)
        self.assertNotIn('o_dcasa_por_cotizar', casa)
        orden._dcasa_flete_aceptar(True)
        marcada = self._entregas(orden).split('name="o_dcasa_flete_casilla"')[1].split('>')[0]
        self.assertIn('checked', marcada, 'vuelve marcada si ya la marcó')

    def test_el_checkout_sin_la_casa_marcada_y_sin_precio(self):
        sin_casa = self._carrito(self.retiro, cliente=self._cliente(city='Chitré'))
        casa = self._opcion(self._entregas(sin_casa), 'Te lo llevamos a tu casa')
        self.assertIn('o_dcasa_falta_casa', casa)
        self.assertIn('marca tu casa en el mapa', casa)
        self.assertIn('Marcar mi casa en el mapa', casa)
        self.assertIn('o_dcasa_domicilio_despacho', casa)
        self.assertLess(casa.index('o_dcasa_marcar_casa'), casa.index('o_dcasa_domicilio_despacho'),
                        'primero lo que falta, luego la hora')
        cliente = self._sin_precio_de_la_tabla(self._con_casa())
        lejos = self._carrito(self.retiro, cliente=cliente)
        html = self._entregas(lejos)
        self.assertNotIn('Te lo llevamos a tu casa', html, 'sin precio no sale')
        self.assertIn('o_dcasa_flete_aviso', html)
        self.assertIn('No llegamos a domicilio hasta tu casa', html)
        self.assertIn('Corregir mi casa', html)
        self.assertIn('api.whatsapp.com', html)
        self.assertIn('Lo retiras en una sucursal de Ferguson', html)

    def test_el_formulario_pide_aceptar_la_direccion(self):
        arch = self.env.ref('dcasa_ubicacion.checkout_ubicacion').arch_db
        self.assertIn('¿Esta es tu dirección?', arch)
        self.assertIn('Sí, aceptar', arch)

    # ------------------------------------------------------------------ comisiones y envíos por pagar
    def test_el_flete_cuenta_como_envio_en_comisiones_y_envios_por_pagar(self):
        orden = self._carrito()
        linea = self._envio(orden)
        self.assertTrue(linea._dcasa_es_envio())
        self.assertFalse(linea._dcasa_es_retiro())
        self.assertFalse(linea._dcasa_envio_ajeno())
        from odoo.addons.dcasa_invoice.models.lineas import productos_de_flete
        self.assertTrue(productos_de_flete(linea.product_id), 'factura y comisiones lo leen como flete y envío')
        cuenta = self.env['account.account'].create(
            {'name': 'Envíos por pagar (prueba flete)', 'code': 'EPPFL1', 'account_type': 'liability_current'})
        self.env.company.sudo().dcasa_envio_cuenta_pasivo_id = cuenta
        self.assertEqual(linea._dcasa_cuenta_de_envio_por_pagar(), cuenta, 'se le paga al chofer que lo lleva')
        orden.action_confirm()
        factura = orden._create_invoices()
        de_envio = self.env['account.move']._dcasa_lineas_de_envio(factura.line_ids)
        self.assertEqual(de_envio.sale_line_ids, linea, 'para la comisión y la meta, el flete es envío, no venta')
        self.assertTrue(de_envio.dcasa_envio_por_pagar)


@tagged('post_install', '-at_install')
class TestFleteCasillaHttp(HttpCase):
    """La casilla de Ferguson se guarda en el carrito de la sesión (/dcasa/flete/aceptar)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        cls.ferguson = cls.env['delivery.carrier'].sudo()._dcasa_ferguson_crear()
        cls.producto = cls.env['product.product'].create({'name': 'Mesa casilla flete', 'list_price': 90,
                                                          'type': 'consu', 'sale_ok': True, 'is_published': True})

    def test_la_casilla_se_guarda_en_el_carrito_de_la_sesion(self):
        self.authenticate(None, None)
        self.assertEqual(self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': True}), {'ok': False},
                         'sin carrito no hay nada que guardar')
        self.make_jsonrpc_request('/shop/cart/add', {'product_template_id': self.producto.product_tmpl_id.id,
                                                     'product_id': self.producto.id, 'quantity': 1})
        orden = self.env['sale.order'].search([('order_line.product_id', '=', self.producto.id)], limit=1)
        orden.partner_id.sudo().write({'phone': '+507 6555-0001', 'email': 'casilla@example.com'})
        orden.sudo()._set_delivery_method(self.ferguson)
        self.assertEqual(orden._dcasa_flete_bloqueo(), 'sin_aceptar')
        r = self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': True})
        self.assertEqual(r, {'ok': True, 'aceptado': True})
        self.assertTrue(orden.dcasa_flete_aceptado)
        self.assertEqual(orden._dcasa_flete_bloqueo(), '')
        r = self.make_jsonrpc_request('/dcasa/flete/aceptar', {'aceptado': 'true'})
        self.assertEqual(r, {'ok': True, 'aceptado': False}, 'solo un sí de verdad (booleano)')


BOTON_CONFIRMAR = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 100 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        await esperar(800);
        const boton = () => Array.from(document.getElementsByName('website_sale_main_button'))
            .find((b) => b.offsetParent !== null);
        const apagado = () => boton().classList.contains('disabled');
        const radio = (texto) => Array.from(document.querySelectorAll('input[name="o_delivery_radio"]'))
            .find((r) => r.closest('li').textContent.includes(texto));
        const escoger = async (texto) => { radio(texto).click(); await esperar(1500); };
        const r = {elegida: document.querySelector('input[name="o_delivery_radio"]:checked')
            ?.closest('li').textContent.includes('Te lo llevamos a tu casa')};
        r.casa_sin_marcar = apagado();
        await escoger('Ferguson');
        r.ferguson_sin_casilla = apagado();
        radio('Ferguson').closest('li').querySelector('input[name="o_dcasa_flete_casilla"]').click();
        await esperar(1500);
        r.ferguson_con_casilla = apagado();
        await escoger('Retiro en tienda');
        r.retiro = apagado();
        await escoger('Te lo llevamos a tu casa');
        r.casa_otra_vez = apagado();
        return r;
    })()
"""
AGREGAR_Y_ENTREGA = """
    (async () => {
        const llamar = (url, params) => fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({jsonrpc: '2.0', method: 'call', id: 1, params})}).then((r) => r.json());
        const a = await llamar('/shop/cart/add', {product_template_id: %(plantilla)d, product_id: %(producto)d,
                                                 quantity: 1});
        await fetch('/shop/checkout');
        const b = await llamar('/shop/set_delivery_method', {dm_id: %(entrega)d});
        return (a.error || b.error) ? 'error' : 'ok';
    })()
"""


@tagged('post_install', '-at_install')
class TestBotonConfirmarEnElNavegador(ChromeMovilCase):
    """En el teléfono: «Confirmar» se apaga con «Te lo llevamos a tu casa» sin la casa marcada (como con Ferguson sin la
    casilla) y se enciende con otra opción que se pueda pagar (static/src/interactions/flete_casilla.js)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.ferguson = Carrier._dcasa_ferguson_crear()
        cls.producto = cls.env['product.product'].create({'name': 'Mesa del botón', 'list_price': 90, 'type': 'consu',
                                                          'sale_ok': True, 'is_published': True})
        cls.usuario = new_test_user(cls.env, login='boton_flete', password='boton_flete-Clave-2026',
                                    groups='base.group_portal', name='Dani Botón')
        # Dirección escrita en la ciudad de Panamá, sin el punto en el mapa: como el S03468.
        cls.usuario.partner_id.write({'street': 'Calle 50, San Francisco', 'city': 'Panamá',
                                      'country_id': cls.env.ref('base.pa').id, 'phone': '+507 6555-0909',
                                      'email': 'boton.flete@example.com'})

    def test_confirmar_se_apaga_sin_la_casa_marcada_y_sin_la_casilla(self):
        ids = {'plantilla': self.producto.product_tmpl_id.id, 'producto': self.producto.id,
               'entrega': self.domicilio.id}
        with self._chrome_movil(390) as browser:
            self.authenticate('boton_flete', 'boton_flete-Clave-2026', browser=browser)
            browser.navigate_to(self.base_url() + '/shop', wait_stop=True)
            self.assertTrue(browser._wait_ready())
            self.assertEqual(self._evaluar(browser, AGREGAR_Y_ENTREGA % ids), 'ok')
            browser.navigate_to(self.base_url() + '/shop/checkout', wait_stop=True)
            self.assertTrue(browser._wait_ready())
            r = self._evaluar(browser, BOTON_CONFIRMAR)
        self.assertEqual(r, {'elegida': True, 'casa_sin_marcar': True, 'ferguson_sin_casilla': True,
                             'ferguson_con_casilla': False, 'retiro': False, 'casa_otra_vez': True}, r)


@tagged('post_install', '-at_install')
class TestCoordinarYFactura(TestFleteWeb):
    """Después de pagar: «Coordinar mi entrega por WhatsApp» (website_dcasa/models/coordinar_entrega.py), el
    comprobante (el PDF del pedido) y Mi cuenta dicen la opción escogida (el dueño, 2026-12-15)."""

    def _pagar(self, orden):
        tx = self._transaccion(orden)
        tx._set_done()
        # Lo que hace el cierre del pago con el pedido (sin crear el cobro contable: la pasarela de prueba no tiene
        # diario; eso lo prueban dcasa_pago_tilopay y dcasa_pago_yappy).
        orden.with_context(send_email=False).action_confirm()
        self.assertEqual(orden.state, 'sale')
        return tx

    def test_con_ferguson_el_boton_y_el_comprobante_dicen_ferguson(self):
        orden = self._carrito(cliente=self._cliente(city='Chitré'))
        self.assertEqual(orden._dcasa_coordinar_entrega(), {}, 'sin pagar, no')
        self.assertEqual(orden._dcasa_comprobante_url(), '')
        tx = self._pagar(orden)
        coordinar = orden._dcasa_coordinar_entrega()
        self.assertEqual(coordinar['boton'], 'Coordinar mi entrega por WhatsApp')
        self.assertEqual(coordinar['mensaje'], f"Hola D'CASA, compré por la web el pedido {orden.name} y ya pagué. "
                                               "Escogí retirarlo en una sucursal de Ferguson en Chitré: quiero "
                                               "coordinar el envío.")
        self.assertTrue(coordinar['url'])
        url = orden._dcasa_comprobante_url()
        self.assertIn(f'/my/orders/{orden.id}', url)
        self.assertIn('report_type=pdf', url)
        self.assertIn('access_token', url)
        datos = dict(orden._dcasa_datos())
        self.assertEqual(datos['Entrega'], 'Retiro en sucursal de Ferguson')
        flete_linea = orden._dcasa_flete_linea()
        self.assertEqual(datos['Pagado'], f'{flete.dinero_corto(tx.amount)} (incluye el flete de '
                                          f'{flete.dinero_corto(flete_linea.price_total)})')
        self.assertEqual(tx.amount, orden.amount_total, 'el total pagado incluye el flete')
        html = self.env['ir.actions.report']._render_qweb_html('sale.action_report_saleorder', orden.ids)[0].decode()
        self.assertIn('incluye el flete de', html)
        self.assertIn('Retiro en sucursal de Ferguson', html, 'la opción sale en el comprobante')
        self.assertIn('Flete de la tienda a Ferguson', html, 'el flete sale en el comprobante')
        self.assertFalse(orden.invoice_ids, 'nada de factura automática')

    def test_a_domicilio_el_boton_y_el_comprobante_dicen_a_domicilio(self):
        orden = self._carrito(self.domicilio, cliente=self._con_casa(city='La Chorrera'))
        self._pagar(orden)
        mensaje = orden._dcasa_coordinar_entrega()['mensaje']
        self.assertIn('Quiero coordinar la entrega a domicilio en La Chorrera', mensaje)
        self.assertNotIn('Ferguson', mensaje)
        self.assertEqual(dict(orden._dcasa_datos())['Entrega'], 'A domicilio')

    def test_con_retiro_el_boton_coordina_el_retiro(self):
        orden = self._carrito(self.retiro)
        self._pagar(orden)
        coordinar = orden._dcasa_coordinar_entrega()
        self.assertEqual(coordinar['boton'], 'Coordinar mi retiro por WhatsApp')
        self.assertTrue(coordinar['mensaje'].endswith('Quiero coordinar el retiro en la tienda.'))
        self.assertEqual(dict(orden._dcasa_datos())['Entrega'], 'Retiro en tienda')

    def test_una_cotizacion_que_no_es_de_la_web_no_lleva_boton(self):
        orden = self._carrito(self.domicilio, web=False)
        orden.action_confirm()
        self.assertEqual(orden._dcasa_coordinar_entrega(), {})
        self.assertNotIn('Entrega', dict(orden._dcasa_datos()))

    def test_mi_cuenta_dice_la_opcion_y_trae_el_boton(self):
        if 'dcasa.mi.cuenta' not in self.env:
            self.skipTest('dcasa_mi_cuenta no está instalado')
        orden = self._carrito(cliente=self._cliente(city='Chitré'))
        self._pagar(orden)
        resumen = self.env['dcasa.mi.cuenta']._mc_resumen_pedido(orden, self.sitio, tienda=True)
        self.assertEqual(resumen['entrega']['como'], 'Retiro en sucursal de Ferguson')
        self.assertEqual(resumen['coordinar']['boton'], 'Coordinar mi entrega por WhatsApp')
        self.assertTrue(resumen['pdf'], 'el comprobante se descarga desde Mi cuenta')
        self.assertEqual(resumen['plazo_entrega'], '', 'con Ferguson, sin la frase genérica del plazo')
        casa = self._carrito(self.domicilio, cliente=self._con_casa())
        self._pagar(casa)
        resumen = self.env['dcasa.mi.cuenta']._mc_resumen_pedido(casa, self.sitio, tienda=True)
        self.assertEqual(resumen['entrega']['como'], 'A domicilio')
