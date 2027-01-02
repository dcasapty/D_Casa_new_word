"""«Apartado» y «Libre para vender» en la lista de Productos y en el acordeón de variantes (models/product.py).

Pedido del dueño (2026-12-18): «cuando hay un pago parcial, ¿se aparta esa mercancía?… quisiera ver si un producto
tiene apartados: lo que está libre para la venta y lo que está apartado». Un pedido confirmado (con abono o sin él)
reserva lo que hay en bodega; aquí se prueba que la lista lo dice por producto y por variante, que al anular el pedido
vuelve a quedar libre, que lo confirmado sin existencias no se inventa como apartado y que al cliente nunca le llega.
"""
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


class DatosApartado:
    """Una cama con Queen (5 en bodega) y Twin (0), una mesa (3) y un cliente."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tamano = cls.env['product.attribute'].create({'name': 'Zztamaño apartado', 'create_variant': 'always'})
        Valor = cls.env['product.attribute.value']
        cls.queen = Valor.create({'name': 'Zzqueen ap', 'attribute_id': tamano.id, 'sequence': 30})
        cls.twin = Valor.create({'name': 'Zztwin ap', 'attribute_id': tamano.id, 'sequence': 10})
        cls.cama = cls.env['product.template'].create({
            'name': 'ZZCAMA APARTADA', 'type': 'consu', 'is_storable': True, 'sale_ok': True, 'list_price': 100.0,
            'attribute_line_ids': [Command.create({
                'attribute_id': tamano.id, 'value_ids': [Command.set((cls.queen | cls.twin).ids)]})]})
        cls.v = {v.product_template_attribute_value_ids.name: v for v in cls.cama.product_variant_ids}
        cls.mesa = cls.env['product.template'].create({
            'name': 'ZZMESA APARTADA', 'type': 'consu', 'is_storable': True, 'sale_ok': True, 'list_price': 50.0})
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(cls.v['Zzqueen ap'], ubicacion, 5)
        Quant._update_available_quantity(cls.mesa.product_variant_id, ubicacion, 3)
        cls.cliente = cls.env['res.partner'].create({'name': 'ZZ CLIENTE APARTADO'})

    def pedido(self, *lineas):
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': cantidad})
                           for producto, cantidad in lineas]})
        orden.action_confirm()
        return orden

    def cifras(self, plantilla):
        plantilla.invalidate_recordset(['dcasa_apartado', 'dcasa_libre', 'dcasa_existencias_variantes'])
        return plantilla.dcasa_stock, plantilla.dcasa_apartado, plantilla.dcasa_libre


@tagged('post_install', '-at_install')
class TestApartadoYLibre(DatosApartado, TransactionCase):

    def test_sin_pedidos_todo_esta_libre(self):
        self.assertEqual(self.cifras(self.cama), (5, 0, 5))
        self.assertEqual(self.cifras(self.mesa), (3, 0, 3))

    def test_un_pedido_confirmado_aparta_y_el_resto_queda_libre(self):
        self.pedido((self.v['Zzqueen ap'], 2), (self.mesa.product_variant_id, 1))
        self.assertEqual(self.cifras(self.cama), (5, 2, 3), 'el stock no baja hasta entregar; lo apartado, sí')
        self.assertEqual(self.cifras(self.mesa), (3, 1, 2))

    def test_el_acordeon_dice_apartado_y_libre_de_cada_variante(self):
        self.pedido((self.v['Zzqueen ap'], 2))
        self.cifras(self.cama)
        filas = {f['nombre']: f for f in self.cama.dcasa_existencias_variantes}
        self.assertEqual((filas['Zzqueen ap']['stock'], filas['Zzqueen ap']['apartado'], filas['Zzqueen ap']['libre']),
                         (5, 2, 3))
        self.assertEqual((filas['Zztwin ap']['apartado'], filas['Zztwin ap']['libre']), (0, 0))
        self.assertEqual(sum(f['apartado'] for f in filas.values()), self.cama.dcasa_apartado)

    def test_al_anular_el_pedido_vuelve_a_quedar_libre(self):
        orden = self.pedido((self.v['Zzqueen ap'], 2))
        self.assertEqual(self.cifras(self.cama)[1], 2)
        orden._action_cancel()
        self.assertEqual(self.cifras(self.cama), (5, 0, 5))

    def test_lo_confirmado_sin_existencias_no_se_inventa_como_apartado(self):
        """No hay Twin en bodega: lo que se vende con permiso no puede reservar nada. No sale como apartado (lo dice
        «Previsto»)."""
        with patch.object(type(self.env['sale.order']), '_dcasa_apartado_permitido', return_value=True):
            self.pedido((self.v['Zztwin ap'], 1))
        self.assertEqual(self.cifras(self.cama), (5, 0, 5))
        self.assertEqual(self.v['Zztwin ap'].virtual_available, -1, '«Previsto» sí lo cuenta')

    def test_la_vendedora_lo_ve_y_el_cliente_nunca(self):
        self.pedido((self.v['Zzqueen ap'], 2))
        vendedora = new_test_user(self.env, login='vende_apartado',
                                  groups='base.group_user,sales_team.group_sale_salesman')
        fila = self.cama.with_user(vendedora).read(['dcasa_apartado', 'dcasa_libre'])[0]
        self.assertEqual((fila['dcasa_apartado'], fila['dcasa_libre']), (2, 3))
        self.cama.is_published = True
        cliente = new_test_user(self.env, login='cliente_apartado', groups='base.group_portal')
        campos = self.cama.with_user(cliente).fields_get()
        self.assertNotIn('dcasa_apartado', campos)
        self.assertNotIn('dcasa_libre', campos)
        with self.assertRaises(AccessError):
            self.cama.with_user(cliente).read(['dcasa_libre'])

    def test_toda_la_pagina_con_las_mismas_consultas_que_un_solo_producto(self):
        muchos = self.env['product.template'].create([{
            'type': 'consu', 'is_storable': True, 'name': f'ZZLOTE APARTADO {i:02d}'} for i in range(12)])

        def consultas(plantillas):
            self.env.invalidate_all()
            antes = self.env.cr.sql_log_count
            plantillas.read(['dcasa_apartado', 'dcasa_libre'])
            return self.env.cr.sql_log_count - antes

        pocos, todos = consultas(muchos[:2]), consultas(muchos)
        self.assertLessEqual(todos, pocos, f'12 productos: {todos} consultas; 2 productos: {pocos}')


@tagged('post_install', '-at_install')
class TestNoSeVendeLoApartado(DatosApartado, TransactionCase):
    """Pedido del dueño (2026-12-18): «si alguien apartó, el sistema no debería poder vender… debería salir algún tipo
    de aviso: productos no disponibles por estar apartados»."""

    def borrador(self, *lineas, **valores):
        return self.env['sale.order'].create({
            'partner_id': self.cliente.id, **valores,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': cantidad})
                           for producto, cantidad in lineas]})

    def test_no_se_confirma_mas_de_lo_libre_y_dice_por_que(self):
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 3))
        otra = self.borrador((queen, 3))
        with self.assertRaisesRegex(UserError, 'no disponibles por estar apartados') as error:
            otra.action_confirm()
        self.assertIn('pides 3, quedan 2 libres (3 apartadas', str(error.exception))
        self.assertEqual(otra.state, 'draft')
        otra.order_line.product_uom_qty = 2
        otra.action_confirm()
        self.assertEqual(otra.state, 'sale', 'lo libre sí se vende')
        self.assertEqual(self.cifras(self.cama), (5, 5, 0))

    def test_dos_lineas_del_mismo_producto_se_suman(self):
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 4))
        with self.assertRaises(UserError):
            self.borrador((queen, 1), (queen, 1)).action_confirm()

    def test_al_anular_el_apartado_se_puede_vender(self):
        queen = self.v['Zzqueen ap']
        apartado = self.pedido((queen, 5))
        otra = self.borrador((queen, 1))
        with self.assertRaises(UserError):
            otra.action_confirm()
        apartado._action_cancel()
        otra.action_confirm()
        self.assertEqual(otra.state, 'sale')

    def test_la_vendedora_confirma_y_tambien_la_frena(self):
        """La vendedora no ve los pagos del pedido: la revisión no puede fallar por permisos (la atrapó el CI)."""
        vendedora = new_test_user(self.env, login='vende_confirma_ap',
                                  groups='sales_team.group_sale_salesman_all_leads,stock.group_stock_user')
        # Una vendedora solo confirma a un cliente con celular y correo (dcasa_contactos).
        self.cliente.write({'phone': '6000-7781', 'email': 'zz.cliente.apartado@example.com'})
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 4))
        bien = self.borrador((queen, 1), user_id=vendedora.id).with_user(vendedora)
        bien.action_confirm()
        self.assertEqual(bien.state, 'sale')
        with self.assertRaisesRegex(UserError, 'no disponibles por estar apartados'):
            self.borrador((queen, 1), user_id=vendedora.id).with_user(vendedora).action_confirm()

    def test_lo_que_esta_en_cero_no_se_vende_aunque_nadie_lo_aparto(self):
        """Dueño, 2027-01-02: se estaba facturando lo que estaba en cero y las existencias quedaban en negativo."""
        orden = self.borrador((self.v['Zztwin ap'], 2))
        with self.assertRaisesRegex(UserError, 'sin existencias suficientes') as error:
            orden.action_confirm()
        self.assertIn('pides 2, quedan 0.', str(error.exception))
        self.assertNotIn('apartad', str(error.exception), 'nadie lo apartó: no se dice que sí')
        self.assertEqual(orden.state, 'draft')

    def test_no_se_vende_mas_de_lo_que_hay_y_lo_que_hay_si(self):
        with self.assertRaisesRegex(UserError, 'pides 6, quedan 5'):
            self.borrador((self.v['Zzqueen ap'], 6)).action_confirm()
        justo = self.borrador((self.v['Zzqueen ap'], 5))
        justo.action_confirm()
        self.assertEqual(justo.state, 'sale', 'vender la última está bien')

    def test_un_producto_que_no_controla_inventario_se_vende_siempre(self):
        servicio = self.env['product.product'].create({'name': 'ZZENTREGA', 'type': 'service', 'list_price': 5.0})
        orden = self.borrador((servicio, 1))
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')

    def test_apartado_y_en_cero_en_el_mismo_pedido_se_dicen_por_separado(self):
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 5))
        with self.assertRaises(UserError) as error:
            self.borrador((queen, 1), (self.v['Zztwin ap'], 1)).action_confirm()
        self.assertIn('no disponibles por estar apartados', str(error.exception))
        self.assertIn('sin existencias suficientes', str(error.exception))

    def test_una_factura_historica_no_se_frena(self):
        """Las del sistema anterior son mercancía que ya salió: la carga del historial no se rompe por esto."""
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'dcasa_historica': True,
            'invoice_line_ids': [Command.create({'product_id': self.v['Zztwin ap'].id, 'quantity': 1,
                                                 'price_unit': 100.0})]})
        factura.action_post()
        self.assertEqual(factura.state, 'posted')

    def test_el_cliente_que_acepta_en_el_portal_no_lee_las_cuentas_de_bodega(self):
        orden = self.borrador((self.v['Zztwin ap'], 2))
        publico = self.env.ref('base.public_user')
        with self.assertRaises(UserError) as error:
            orden.with_user(publico).sudo().action_confirm()
        self.assertIn('no está disponible por ahora', str(error.exception))
        for interno in ('quedan', 'apartad', 'pides'):
            self.assertNotIn(interno, str(error.exception))

    def test_la_factura_suelta_de_algo_en_cero_tampoco_se_publica(self):
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id,
            'invoice_line_ids': [Command.create({'product_id': self.v['Zztwin ap'].id, 'quantity': 1,
                                                 'price_unit': 100.0})]})
        with self.assertRaisesRegex(UserError, 'sin existencias suficientes'):
            factura.action_post()
        with self.assertRaisesRegex(UserError, 'sin existencias suficientes'):   # «Confirmar» desde la lista
            factura._post()
        self.assertEqual(factura.state, 'draft')

    def test_lo_que_confirma_un_pago_nunca_falla(self):
        """La pasarela confirma después de cobrar: eso no se bloquea (un pago nunca falla)."""
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 5))
        orden = self.borrador((queen, 1))
        proveedor = self.env['payment.provider'].search([], limit=1)
        metodo = self.env['payment.method'].search([], limit=1)
        if not (proveedor and metodo):
            self.skipTest('sin pasarela en la base de pruebas')
        self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': self.cliente.id, 'reference': 'ZZ-APARTADO-PAGO',
            'state': 'done', 'sale_order_ids': [Command.set(orden.ids)]})
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')

    def test_al_cotizar_sale_el_aviso_sin_bloquear(self):
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 4))
        orden = self.borrador((queen, 3))
        aviso = orden.order_line._dcasa_onchange_apartado()
        self.assertEqual(aviso['warning']['title'], 'Producto apartado')
        self.assertIn('quedan 1 libres', aviso['warning']['message'])
        orden.order_line.product_uom_qty = 1
        self.assertFalse(orden.order_line._dcasa_onchange_apartado())

    def test_la_factura_suelta_no_se_publica_con_lo_apartado(self):
        queen = self.v['Zzqueen ap']
        self.pedido((queen, 5))
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id,
            'invoice_line_ids': [Command.create({'product_id': queen.id, 'quantity': 1, 'price_unit': 100.0})]})
        with self.assertRaisesRegex(UserError, 'no disponibles por estar apartados'):
            factura.action_post()
        self.assertEqual(factura.state, 'draft')

    def test_la_factura_de_un_pedido_confirmado_si_se_publica(self):
        queen = self.v['Zzqueen ap']
        orden = self.pedido((queen, 5))
        factura = orden._create_invoices()
        factura.action_post()
        self.assertEqual(factura.state, 'posted', 'ese pedido ya tenía lo suyo reservado')

    # ------------------------------------------------------------------ la tienda web

    def test_en_la_tienda_sale_agotado_lo_que_no_queda_libre(self):
        queen, twin = self.v['Zzqueen ap'], self.v['Zztwin ap']
        self.cama.allow_out_of_stock_order = True
        self.assertFalse(queen._is_sold_out())
        self.assertTrue(twin._is_sold_out(), 'en cero: «Agotado», aunque diga «Vender sin existencias»')
        self.assertFalse(self.cama._is_sold_out(), 'la Queen sigue a la venta')
        self.pedido((queen, 5))
        self.assertTrue(queen._is_sold_out(), 'todo apartado: «Agotado»')
        self.assertTrue(self.cama._is_sold_out(), 'ninguna medida queda')

    def test_el_carrito_no_agrega_lo_que_esta_en_cero_ni_mas_de_lo_que_hay(self):
        self.cama.allow_out_of_stock_order = True
        carrito, linea = self.borrador(), self.env['sale.order.line']
        twin, queen = self.v['Zztwin ap'], self.v['Zzqueen ap']
        cantidad, aviso = carrito._verify_updated_quantity(linea, twin.id, 1, twin.uom_id.id)
        self.assertEqual(cantidad, 0)
        self.assertIn('agotado', aviso)
        cantidad, aviso = carrito._verify_updated_quantity(linea, queen.id, 9, queen.uom_id.id)
        self.assertEqual(cantidad, 5)
        self.assertIn('te dejamos las que hay', aviso)
        self.assertNotIn('5', aviso, 'el cliente no lee cuántas quedan')

    def test_un_carrito_viejo_no_se_paga_si_algo_se_agoto(self):
        carrito = self.borrador((self.v['Zztwin ap'], 1))
        with self.assertRaisesRegex(ValidationError, 'se agotó'):
            carrito._check_cart_is_ready_to_be_paid()

    def test_el_carrito_no_agrega_mas_de_lo_libre(self):
        queen = self.v['Zzqueen ap']
        self.cama.allow_out_of_stock_order = True
        self.pedido((queen, 3))
        carrito = self.borrador()
        cantidad, aviso = carrito._verify_updated_quantity(
            self.env['sale.order.line'], queen.id, 5, queen.uom_id.id)
        self.assertEqual(cantidad, 2)
        self.assertIn('te dejamos las que hay', aviso)
        self.pedido((queen, 2))
        cantidad, aviso = carrito._verify_updated_quantity(
            self.env['sale.order.line'], queen.id, 1, queen.uom_id.id)
        self.assertEqual(cantidad, 0)
        self.assertIn('agotado', aviso)

    def test_antes_de_pagar_se_revisa_otra_vez(self):
        queen = self.v['Zzqueen ap']
        carrito = self.borrador((queen, 2))
        self.pedido((queen, 4))   # alguien apartó mientras el carrito esperaba
        with self.assertRaisesRegex(ValidationError, 'se agotó'):
            carrito._check_cart_is_ready_to_be_paid()
