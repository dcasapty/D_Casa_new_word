"""Revisión adversarial del combo de la campaña en la tienda en línea (2026-12-10): las pruebas del revisor que
encontraron algo (un pago en curso que el cron cambiaba, «Actualizar precios» que mezclaba precios, el carrito de un
empleado sin partir, la cama que cambia de precio de campaña con el carrito abierto, el combo que se armaba dos veces)
y las que cuidan lo que ya estaba bien.

Datos inventados (los de test_combo_web): cama king 400 → 385 en campaña, combo de 600 con el colchón de 280 suelto.
"""
from unittest.mock import patch

from odoo import Command
from odoo.tests import new_test_user, tagged

from .test_combo_de_campana import CAMPANA_CAMA, TOTAL
from .test_combo_web import SUELTO, ComboWebCommon


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebRevision(ComboWebCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Plantilla = cls.env['product.template']
        base = {'type': 'consu', 'is_storable': True, 'invoice_policy': 'order',
                'taxes_id': [Command.set(cls.itbms.ids)], 'website_published': True, 'sale_ok': True}
        # Cama king de colores: el blanco cuesta 50 más (price_extra); la campaña rebaja 15 a las dos.
        color = cls.env['product.attribute'].create({'name': 'Color revision', 'create_variant': 'always',
                                                     'value_ids': [Command.create({'name': 'Negro'}),
                                                                   Command.create({'name': 'Blanco'})]})
        cls.cama_colores = Plantilla.create({
            **base, 'name': 'CAMA DE PRUEBA KING COLORES', 'list_price': 400.0,
            'attribute_line_ids': [Command.create({'attribute_id': color.id,
                                                   'value_ids': [Command.set(color.value_ids.ids)]})]})
        cls.cama_colores.attribute_line_ids.product_template_value_ids.filtered(
            lambda v: v.name == 'Blanco').price_extra = 50.0
        cls.negro, cls.blanco = cls._por_medida(cls.cama_colores, 'Negro', 'Blanco')
        cls.cama_colores.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': CAMPANA_CAMA})
        cls.cama_colores.with_user(cls.gerencia).write({
            'dcasa_campana_combo_precio': TOTAL, 'dcasa_campana_combo_colchon_ids': [Command.set(cls.colchon_sin.ids)]})
        # Otra cama king con su propio combo de la campaña, con el MISMO colchón en su lista.
        cls.cama_dos = Plantilla.create({**base, 'name': 'CAMA DE PRUEBA KING DOS', 'list_price': 500.0})
        cls.cama_dos.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 480.0})
        cls.cama_dos.with_user(cls.gerencia).write({
            'dcasa_campana_combo_precio': 700.0, 'dcasa_campana_combo_colchon_ids': [Command.set(cls.colchon_sin.ids)]})
        for variante in (cls.negro, cls.blanco, cls.cama_dos.product_variant_id):
            cls._stock(variante, 5)

    def pago(self, orden, referencia):
        """Un pago abierto en una pasarela de prueba (en borrador, como Tilopay con el cliente en su página)."""
        proveedor = self.env['payment.provider'].create({'name': f'Proveedor {referencia}', 'code': 'none',
                                                         'state': 'test'})
        return self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': self.env.ref('payment.payment_method_unknown').id,
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id,
            'reference': referencia, 'sale_order_ids': [Command.set(orden.ids)]})

    # --- Lo que encontró la revisión -------------------------------------------------------------------------------

    def test_el_cron_no_cambia_un_carrito_con_un_pago_pendiente(self):
        """Odoo deja el pedido en borrador hasta procesar el pago: el cron de la campaña no lo vuelve a precio (si el
        total cambia, el pago ya no confirma la venta)."""
        orden = self.carrito(self.cama_king, self.colchon_sin)
        tx = self.pago(orden, 'REV-COMBO-1')
        tx._set_pending()
        self.assertEqual(orden.state, 'draft', 'sin procesar el pago el pedido sigue en borrador')
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.terminar_la_campana()
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.assertFalse(orden.currency_id.compare_amounts(tx.amount, orden.amount_total),
                         f'el cron cambió un pedido con pago pendiente: tx {tx.amount} vs pedido {orden.amount_total}')

    def test_el_cron_no_cambia_un_carrito_con_el_cliente_en_la_pagina_de_la_pasarela(self):
        """Gerencia baja el total del combo con el cliente en la página de Tilopay (pago en borrador, recién abierto):
        el cron no lo toca. Al volver a pagar, el checkout lo pone al día y el pago nuevo lleva el total nuevo."""
        orden = self.carrito(self.cama_king, self.colchon_sin)
        tx = self.pago(orden, 'REV-COMBO-2')
        self.assertEqual(tx.state, 'draft')
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.plantilla_cama.with_user(self.gerencia).write({'dcasa_campana_combo_precio': 590.0})
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.assertFalse(orden.currency_id.compare_amounts(tx.amount, orden.amount_total),
                         f'pago en curso: tx {tx.amount} vs pedido {orden.amount_total}')
        self.assertEqual(orden.amount_untaxed, TOTAL)
        orden._dcasa_campana_al_dia_si_hay()   # el checkout del pago siguiente
        self.assertEqual(orden.amount_untaxed, 590.0, 'al volver a pagar, el combo de hoy')

    def test_un_pago_viejo_en_borrador_no_detiene_el_cron(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        tx = self.pago(orden, 'REV-COMBO-3')
        self.env.cr.execute("UPDATE payment_transaction SET create_date = now() at time zone 'UTC' "
                            "- interval '3 hours' WHERE id = %s", (tx.id,))
        tx.invalidate_recordset(['create_date'])
        self.assertFalse(orden._dcasa_pago_en_curso())
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.plantilla_cama.with_user(self.gerencia).write({'dcasa_campana_combo_precio': 590.0})
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.assertEqual(orden.amount_untaxed, 590.0)

    def test_actualizar_precios_en_un_pedido_web_enviado_deja_el_combo_como_lo_acepto_el_cliente(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.assertEqual(orden.amount_untaxed, TOTAL)
        orden.state = 'sent'
        self.terminar_la_campana()
        orden._recompute_prices()   # «Actualizar precios» de la vendedora
        self.assertEqual(orden.amount_untaxed, TOTAL, f'nunca una mezcla (400 + 215): {self.precios(orden)}')

    def test_el_carrito_de_un_empleado_tambien_se_parte(self):
        """Un usuario interno con un carrito de la tienda: una cama y dos colchones en una línea van uno en combo y el
        otro a su precio, como el de un visitante."""
        empleado = new_test_user(self.env, login='rev_combo_empleado', groups='base.group_user')
        orden = self.env['sale.order'].with_user(empleado).sudo().create({
            'partner_id': empleado.partner_id.id, 'website_id': self.sitio.id, 'pricelist_id': self.tarifa.id})
        orden._cart_add(product_id=self.cama_king.id, quantity=1)
        orden._cart_add(product_id=self.colchon_sin.id, quantity=2)
        self.assertEqual(orden.amount_untaxed, TOTAL + SUELTO, self.precios(orden))

    def test_si_gerencia_cambia_el_precio_de_campana_de_la_cama_el_par_suma_el_total(self):
        """Con la cama ya en el carrito, Gerencia baja su precio de campaña (385 → 375) y el cliente agrega el colchón
        antes del cron: el colchón se calcula contra lo que se cobra por la cama y el par suma el total del combo."""
        orden = self.carrito(self.cama_king)
        self.plantilla_cama.write({'dcasa_campana_precio': 375.0})
        orden._cart_add(product_id=self.colchon_sin.id, quantity=1)
        self.assertEqual(orden.amount_untaxed, TOTAL, self.precios(orden))
        orden._dcasa_campana_al_dia_si_hay()   # el checkout: la cama a su precio de hoy y el colchón con ella
        self.assertEqual(self.precios(orden)[self.cama_king], [(1, 375.0)])
        self.assertEqual(orden.amount_untaxed, TOTAL, self.precios(orden))

    def test_los_combos_se_arman_una_vez_por_cambio_de_lineas(self):
        orden = self.carrito(self.cama_king, self.colchon_sin, self.mesa)
        Orden = type(orden)
        original = Orden._dcasa_recalcular_combos
        llamadas = []

        def contado(registros, *args, **kwargs):
            llamadas.append(registros.ids)
            return original(registros, *args, **kwargs)
        with patch.object(Orden, '_dcasa_recalcular_combos', contado):
            orden._cart_update_line_quantity(line_id=self.linea(orden, self.mesa).id, quantity=2)
        self.assertEqual(len(llamadas), 1, llamadas)
        self.assertEqual(orden.amount_untaxed, TOTAL + 2 * self.linea(orden, self.mesa).price_unit)

    # --- Lo que ya estaba bien ----------------------------------------------------------------------------------------

    def test_dos_camas_de_distinto_color_y_dos_colchones_en_una_linea(self):
        orden = self.carrito(self.negro, self.blanco)
        orden._cart_add(product_id=self.colchon_sin.id, quantity=2)
        # Negro 385 + Blanco 435 + 2 colchones: cada par suma el total del combo (600).
        self.assertEqual(orden.amount_untaxed, 2 * TOTAL, self.precios(orden))

    def test_un_colchon_en_la_lista_de_dos_camas(self):
        orden = self.carrito(self.cama_king, self.cama_dos.product_variant_id)
        orden._cart_add(product_id=self.colchon_sin.id, quantity=2)
        self.assertEqual(orden.amount_untaxed, TOTAL + 700.0, self.precios(orden))

    def test_itbms_del_combo(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.assertEqual(orden.amount_untaxed, TOTAL)
        self.assertAlmostEqual(orden.amount_tax, round(TOTAL * 0.07, 2), places=2)

    def test_la_variante_que_cuesta_mas_paga_el_mismo_total(self):
        orden = self.carrito(self.blanco, self.colchon_sin)
        self.assertEqual(orden.amount_untaxed, TOTAL, self.precios(orden))
        self.assertGreater(self.linea(orden, self.colchon_sin).price_unit, 0)

    def test_una_variante_que_llega_al_total_no_da_colchon_negativo(self):
        self.cama_colores.attribute_line_ids.product_template_value_ids.filtered(
            lambda v: v.name == 'Blanco').price_extra = 300.0   # blanco en campaña: 685 > 600
        self.blanco.invalidate_recordset()
        orden = self.carrito(self.blanco, self.colchon_sin)
        self.assertEqual(self.linea(orden, self.colchon_sin).price_unit, SUELTO, self.precios(orden))

    def test_dos_camas_dos_colchones_en_dos_lineas(self):
        orden = self.carrito(self.cama_king, self.cama_king, self.colchon_sin)
        orden._cart_add(product_id=self.colchon_sin.id, quantity=1)
        self.assertEqual(orden.amount_untaxed, 2 * TOTAL, self.precios(orden))

    def test_bajar_y_quitar_la_cama_de_dos_con_dos_colchones(self):
        orden = self.carrito(self.cama_king, self.colchon_sin, self.colchon_sin)
        orden._cart_update_line_quantity(line_id=self.linea(orden, self.cama_king).id, quantity=2)
        self.assertEqual(orden.amount_untaxed, 2 * TOTAL, self.precios(orden))
        orden._cart_update_line_quantity(line_id=self.linea(orden, self.cama_king).id, quantity=1)
        self.assertEqual(orden.amount_untaxed, TOTAL + SUELTO, self.precios(orden))
        orden._cart_update_line_quantity(line_id=self.linea(orden, self.cama_king).id, quantity=0)
        self.assertEqual(orden.amount_untaxed, 2 * SUELTO, self.precios(orden))
