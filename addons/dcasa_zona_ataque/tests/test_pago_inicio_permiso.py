"""«Sí entró» de «Pagos por validar» cuando «Lo apartado no se vende» frena la venta (docs/VENTAS_POR_PERMITIR.md).

Pedido del dueño (2026-12-27): quien valida los pagos desde el Inicio no tiene que ir al pedido. El aviso le trae el
botón ahí mismo: «Pedir permiso a Gerencia» o, si es de Gerencia, «Decidir ahora» (la ficha «¿Vendemos lo apartado?»).
El botón solo sale si la pantalla lo pide (``dcasa_ofrece_permiso`` en el contexto): por WhatsApp, Juan o el MCP el
aviso sigue siendo el texto de siempre. Y un pago nunca queda a medias: si el freno para la confirmación, no hay pago
ni comprobante marcado.
"""
from freezegun import freeze_time

from odoo.exceptions import RedirectWarning, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import ComprobanteCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSiEntroConLoApartado(ComprobanteCase):

    def setUp(self):
        super().setUp()
        if 'dcasa.permiso.venta' not in self.env:
            self.skipTest('dcasa_existencias no está instalado')
        self.Permiso = self.env['dcasa.permiso.venta']
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id})
        # Los 2 colchones que hay quedan apartados para otra salida.
        almacen = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        clientes = self.env.ref('stock.stock_location_customers')
        self.otra_salida = self.env['stock.picking'].create({
            'picking_type_id': almacen.out_type_id.id, 'location_id': almacen.lot_stock_id.id,
            'location_dest_id': clientes.id,
            'move_ids': [(0, 0, {'product_id': self.colchon.id, 'product_uom_qty': 2,
                                 'location_id': almacen.lot_stock_id.id, 'location_dest_id': clientes.id})]})
        self.otra_salida.action_confirm()
        self.otra_salida.action_assign()
        _p, _c, _l, self.caso = self.caso_de_persona()
        self.orden = self.cotizada(self.caso, self.colchon)
        self.za.za_enviar(self.caso.id, 'Hola, ¿pudiste ver el colchón?')
        self.comprobante = self.a_caja(self.caso, self.del_cliente_con_comprobante(self.caso), self.orden, 'yappy')
        self.total = self.orden.amount_total

    def si_entro(self, usuario, con_boton=True):
        Comprobante = self.Comprobante.with_user(usuario)
        if con_boton:
            Comprobante = Comprobante.with_context(dcasa_ofrece_permiso=True)
        return Comprobante.inicio_si_entro(self.comprobante.id, self.total)

    def el_boton(self, usuario, aviso):
        """Tocar el botón del aviso, como lo hace el panel: la acción del aviso con su contexto, sin recargar."""
        _texto, accion, _boton, contexto = aviso.args
        return self.env['ir.actions.server'].browse(accion).with_user(usuario).with_context(
            **contexto, dcasa_permiso_sin_recarga=True).run()

    def assertNadaRegistrado(self):
        self.env.invalidate_all()
        self.assertEqual((self.comprobante.estado, bool(self.comprobante.pago_id)), ('pendiente', False))
        self.assertIn(self.orden.state, ('draft', 'sent'), 'la venta no se confirmó')
        self.assertFalse(self.orden.invoice_ids, 'ni se facturó')

    def test_sin_que_la_pantalla_lo_pida_sale_el_aviso_de_siempre(self):
        """WhatsApp, Juan, el MCP y cualquiera que atrape ``UserError``: el texto, sin botón."""
        for usuario in (self.caja, self.gerencia):
            with self.assertRaises(UserError) as error:
                self.si_entro(usuario, con_boton=False)
            self.assertIn('apartados', str(error.exception))
            with self.assertRaises(UserError):
                self.comprobante.with_user(usuario)._cobrar_completo(self.total, 'whatsapp')
        self.assertNadaRegistrado()
        self.assertFalse(self.Permiso.search([('order_id', '=', self.orden.id)]))

    def test_a_caja_el_aviso_le_trae_pedir_permiso_y_no_queda_nada_a_medias(self):
        with self.assertRaises(RedirectWarning) as aviso:
            self.si_entro(self.caja)
        texto, accion, boton, contexto = aviso.exception.args
        self.assertEqual(boton, 'Pedir permiso a Gerencia')
        self.assertEqual(accion, self.env.ref('dcasa_existencias.accion_permiso_desde_pedido').id)
        self.assertEqual((contexto['active_model'], contexto['active_id']), ('sale.order', self.orden.id))
        self.assertIn('COLCHON CIERRE DE PRUEBA', texto)
        self.assertNadaRegistrado()
        resultado = self.el_boton(self.caja, aviso.exception)
        self.assertEqual(resultado['tag'], 'display_notification')
        self.assertEqual(resultado['params']['next'], {'type': 'ir.actions.act_window_close'},
                         'el Inicio no se recarga: la persona sigue con sus pagos')
        permiso = self.Permiso.search([('order_id', '=', self.orden.id)])
        self.assertEqual((permiso.estado, permiso.solicitante_id), ('esperando', self.caja))
        # Mientras Gerencia no conteste, «Sí entró» dice que falta su respuesta (y sigue sin registrar nada).
        with self.assertRaises(UserError) as error:
            self.si_entro(self.caja)
        self.assertIn('Ya se pidió permiso a Gerencia', str(error.exception))
        self.assertNadaRegistrado()
        # Gerencia dice que sí desde su Inicio: la venta se confirma y ahora «Sí entró» registra el pago.
        self.Permiso.with_user(self.gerencia).inicio_permitir(permiso.id)
        self.assertEqual(self.orden.state, 'sale')
        self.si_entro(self.caja)
        self.assertEqual((self.comprobante.estado, self.comprobante.pago_id.amount, self.comprobante.resuelto_por),
                         ('validado', self.total, self.caja))

    def test_a_gerencia_le_sale_la_ficha_y_con_el_si_el_pago_se_valida(self):
        with self.assertRaises(RedirectWarning) as aviso:
            self.si_entro(self.gerencia)
        self.assertEqual(aviso.exception.args[2], 'Decidir ahora')
        self.assertNadaRegistrado()
        accion = self.el_boton(self.gerencia, aviso.exception)
        self.assertEqual((accion['res_model'], accion['target']), ('dcasa.permiso.venta', 'new'))
        self.assertTrue(accion['context']['dcasa_permiso_sin_recarga'])
        ficha = self.Permiso.with_user(self.gerencia).with_context(**accion['context']).browse(accion['res_id'])
        self.assertIn('COLCHON CIERRE DE PRUEBA', ficha.resumen)
        self.assertIn(self.otra_salida.name, ficha.resumen, 'dice para qué salida está apartado')
        resultado = ficha.action_permitir()
        self.assertEqual(resultado['params']['next'], {'type': 'ir.actions.act_window_close'})
        self.assertEqual((self.orden.state, ficha.estado, self.comprobante.estado), ('sale', 'permitido', 'pendiente'),
                         'la ficha permite la venta; el pago lo registra «Sí entró»')
        # Lo que hace el panel al cerrarse la ficha: repetir «Sí entró» con el mismo monto.
        datos = self.si_entro(self.gerencia)
        self.assertEqual(datos['cantidad'], 0)
        self.assertEqual((self.comprobante.estado, self.comprobante.pago_id.amount, self.comprobante.resuelto_por),
                         ('validado', self.total, self.gerencia))

    def test_si_gerencia_dice_que_no_o_cierra_la_ficha_el_pago_no_se_registra(self):
        with self.assertRaises(RedirectWarning) as aviso:
            self.si_entro(self.gerencia)
        accion = self.el_boton(self.gerencia, aviso.exception)
        # Cerró la ficha sin contestar: al repetir, el freno sigue y le vuelve a ofrecer decidir.
        with self.assertRaises(RedirectWarning) as otra_vez:
            self.si_entro(self.gerencia)
        self.assertEqual(otra_vez.exception.args[2], 'Decidir ahora')
        self.assertEqual(self.Permiso.search_count([('order_id', '=', self.orden.id)]), 1, 'la misma ficha')
        ficha = self.Permiso.with_user(self.gerencia).with_context(**accion['context']).browse(accion['res_id'])
        self.assertEqual(ficha.action_negar()['params']['next'], {'type': 'ir.actions.act_window_close'})
        with self.assertRaises(RedirectWarning):
            self.si_entro(self.gerencia)
        self.assertNadaRegistrado()

    def test_desde_el_pedido_la_ficha_sigue_recargando_lo_de_detras(self):
        accion = self.orden.with_user(self.gerencia).action_dcasa_permiso_apartado()
        self.assertFalse(accion['context']['dcasa_permiso_sin_recarga'])
        ficha = self.Permiso.with_user(self.gerencia).with_context(**accion['context']).browse(accion['res_id'])
        self.assertEqual(ficha.action_negar()['params']['next']['tag'], 'soft_reload')
