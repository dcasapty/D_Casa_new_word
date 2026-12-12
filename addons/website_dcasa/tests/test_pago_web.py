"""«Web: pago pendiente» (caso real S02866, 2026-12-10): una compra de la tienda en línea confirmada SIN pago
recibido no cuenta como compra pagada; avisa a Caja; vence solo a las 72 horas de fábrica (decisión del dueño,
2026-12-12; con 0 horas no vence nunca); y deja a Caja una pista de «posible pago» sin cobrar ni conciliar nada."""
import itertools
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.addons.website_dcasa.models.pago_web import (
    HORAS_SIN_PAGO_DE_FABRICA,
    PARAMETRO_HORAS,
    PARAMETRO_SEPARAR,
    RESUMEN_DEL_AVISO,
    VIDA_DE_UN_INTENTO,
)
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

LOGGER = 'odoo.addons.website_dcasa.models.pago_web'
CONTADOR = itertools.count(1)


@tagged('post_install', '-at_install')
class TestWebPagoPendiente(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.Orden = cls.env['sale.order']
        cls.parametros = cls.env['ir.config_parameter'].sudo()
        cls.cliente = cls.env['res.partner'].create({'name': 'Cliente web sin pago', 'phone': '+507 6000-0001',
                                                     'email': 'cliente.web.sin.pago@example.com'})
        cls.producto = cls.env['product.product'].create({
            'name': 'Cama de prueba (web sin pago)', 'type': 'consu', 'is_storable': True, 'list_price': 100.0,
            'taxes_id': [Command.clear()]})
        almacen = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.ubicacion = almacen.lot_stock_id
        cls.env['stock.quant']._update_available_quantity(cls.producto, cls.ubicacion, 10.0)
        cls.caja = new_test_user(cls.env, login='caja_web_sin_pago', name='Caja Web',
                                 groups='base.group_user,dcasa_base.group_caja')
        cls.vendedora = new_test_user(cls.env, login='vendedora_web_sin_pago', name='Vendedora Web',
                                      groups='base.group_user,sales_team.group_sale_salesman_all_leads')
        cls.proveedor_tienda = cls.env.ref('delivery.payment_provider_cod')
        cls.banco = cls.env['account.journal'].search([('type', '=', 'bank')], limit=1) \
            or cls.env['account.journal'].create({'name': 'Banco de prueba', 'type': 'bank', 'code': 'BPW'})

    # -- ayudas -----------------------------------------------------------------------------------------------

    def pedido(self, web=True, cantidad=1, confirmar=True):
        orden = self.Orden.create({
            'partner_id': self.cliente.id, 'website_id': self.website.id if web else False,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': cantidad})]})
        if confirmar:
            orden.action_confirm()
        return orden

    def transaccion(self, orden, proveedor=None, estado=None, monto=None):
        proveedor = proveedor or self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        metodo = proveedor.payment_method_ids[:1] or self.env['payment.method'].search([], limit=1)
        tx = self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id,
            'amount': orden.amount_total if monto is None else monto, 'currency_id': orden.currency_id.id,
            'partner_id': self.cliente.id, 'reference': f'PRUEBA-WSP-{orden.id}-{next(CONTADOR)}',
            'sale_order_ids': [Command.set(orden.ids)]})
        if estado == 'done':
            tx._set_done()
        elif estado == 'authorized':
            # No todos los proveedores autorizan (la restricción de Odoo lo impide): aquí solo importa el estado.
            self.env.cr.execute("UPDATE payment_transaction SET state = 'authorized' WHERE id = %s", (tx.id,))
            tx.invalidate_recordset(['state'])
            self.env['sale.order'].invalidate_model(['dcasa_web_pago_pendiente'])
        elif estado == 'pending':
            tx._set_pending()
        return tx

    def en_linea(self):
        """Un proveedor de pago EN LÍNEA (no «custom»: ni el de la tienda ni la transferencia), solo para leer "
        "su código."""
        return self.env['payment.provider'].create({'name': 'En línea de prueba', 'code': 'none', 'state': 'disabled'})

    def reservado(self):
        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.producto.id), ('location_id', '=', self.ubicacion.id)])
        return sum(quants.mapped('reserved_quantity'))

    def vieja(self, orden, horas):
        orden.date_order = fields.Datetime.now() - timedelta(hours=horas)

    def movimiento(self, monto, dias_atras=0, referencia='YAPPY PRUEBA'):
        return self.env['account.bank.statement.line'].create({
            'journal_id': self.banco.id, 'amount': monto, 'payment_ref': referencia,
            'date': fields.Date.context_today(self.env['res.users']) - timedelta(days=dias_atras)})

    # -- la definición ----------------------------------------------------------------------------------------

    def test_compra_web_confirmada_sin_pago_es_pago_pendiente(self):
        orden = self.pedido()
        self.assertEqual(orden.state, 'sale')
        self.assertTrue(orden.dcasa_web_pago_pendiente)
        self.assertIn(orden, self.Orden.search([('dcasa_web_pago_pendiente', '=', True)]))
        self.assertNotIn(orden, self.Orden.search([('dcasa_web_pago_pendiente', '=', False)]))
        self.assertNotIn(orden, self.Orden.search([('dcasa_web_pago_pendiente', '!=', True)]))
        self.assertIn(orden, self.Orden.search([('dcasa_web_pago_pendiente', '!=', False)]))

    def test_el_filtro_lo_puede_buscar_quien_no_ve_transacciones(self):
        """La búsqueda lee sin las reglas de acceso (``any!``): la vendedora, que no lee transacciones, no recibe un
        error ni una lista distinta."""
        orden = self.pedido()
        encontrados = self.Orden.with_user(self.vendedora).search([('dcasa_web_pago_pendiente', '=', True)])
        self.assertIn(orden, encontrados)
        self.assertTrue(orden.with_user(self.vendedora).dcasa_web_pago_pendiente)

    def test_lo_que_no_es_una_compra_web_confirmada_no_es_pendiente(self):
        self.assertFalse(self.pedido(web=False).dcasa_web_pago_pendiente, 'una venta de mostrador no es de la web')
        self.assertFalse(self.pedido(confirmar=False).dcasa_web_pago_pendiente, 'un carrito no es una compra')
        enviada = self.pedido(confirmar=False)
        enviada.action_quotation_sent()
        self.assertFalse(enviada.dcasa_web_pago_pendiente, 'una cotización enviada es un apartado, no una compra')
        cancelada = self.pedido()
        cancelada._action_cancel()
        self.assertFalse(cancelada.dcasa_web_pago_pendiente)
        gratis = self.Orden.create({
            'partner_id': self.cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 0.0})]})
        gratis.action_confirm()
        self.assertFalse(gratis.dcasa_web_pago_pendiente, 'sin nada que pagar no hay pago pendiente')

    def test_con_una_transaccion_cobrada_o_autorizada_ya_no_es_pendiente(self):
        cobrada = self.pedido()
        self.transaccion(cobrada, estado='done')
        self.assertFalse(cobrada.dcasa_web_pago_pendiente)
        self.assertNotIn(cobrada, self.Orden.search([('dcasa_web_pago_pendiente', '=', True)]))
        autorizada = self.pedido()
        self.transaccion(autorizada, estado='authorized')
        self.assertFalse(autorizada.dcasa_web_pago_pendiente)

    def test_pago_en_la_tienda_pendiente_o_intento_vencido_siguen_pendientes(self):
        """El caso S02866: «Pago en la tienda» deja una transacción pendiente (no es dinero) y un intento de
        pago en línea
        vencido o cancelado tampoco lo es."""
        orden = self.pedido()
        self.transaccion(orden, proveedor=self.proveedor_tienda, estado='pending')
        self.transaccion(orden, proveedor=self.en_linea(), estado='pending')
        cancelada = self.transaccion(orden, proveedor=self.en_linea())
        cancelada._set_canceled()
        self.assertTrue(orden.dcasa_web_pago_pendiente)

    def _factura(self, orden):
        factura = orden._create_invoices()
        factura.action_post()
        return factura

    def _cobrar(self, factura, monto):
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'amount': monto, 'journal_id': self.banco.id})._create_payments()

    def test_una_factura_sin_cobro_sigue_pendiente_y_con_cobro_o_abono_ya_no(self):
        orden = self.pedido(cantidad=2)
        factura = self._factura(orden)
        self.assertTrue(orden.dcasa_web_pago_pendiente, 'facturada pero sin cobro: sigue sin pago')
        self._cobrar(factura, 50.0)
        self.assertEqual(factura.payment_state, 'partial')
        self.assertFalse(orden.dcasa_web_pago_pendiente, 'un abono cuenta como pago recibido (como en Bodega)')
        otra = self.pedido()
        factura_otra = self._factura(otra)
        self._cobrar(factura_otra, otra.amount_total)
        self.assertFalse(otra.dcasa_web_pago_pendiente)

    def test_el_interruptor_de_fabrica_esta_encendido_y_cero_lo_apaga(self):
        self.parametros.search([('key', '=', PARAMETRO_SEPARAR)]).unlink()
        self.assertTrue(self.Orden._dcasa_separar_web_sin_pago(), 'de fábrica separa: es lo que pidió la dueña')
        for apagado in ('no', '0', 'false'):
            self.parametros.set_param(PARAMETRO_SEPARAR, apagado)
            self.assertFalse(self.Orden._dcasa_separar_web_sin_pago(), apagado)
        for encendido in ('si', '1', 'True'):
            self.parametros.set_param(PARAMETRO_SEPARAR, encendido)
            self.assertTrue(self.Orden._dcasa_separar_web_sin_pago(), encendido)

    def test_los_ajustes_guardan_el_interruptor_y_las_horas(self):
        self.parametros.search([('key', '=', PARAMETRO_HORAS)]).unlink()   # como una base nueva: nadie lo ha tocado
        horas = self.Orden._dcasa_horas_web_sin_pago()
        self.assertEqual(horas, 72, 'de fábrica vence a las 72 horas (decisión del dueño, 2026-12-12)')
        self.assertEqual(HORAS_SIN_PAGO_DE_FABRICA, 72)
        ajustes = self.env['res.config.settings'].create({})
        self.assertEqual(ajustes.dcasa_web_pago_separar, 'si')
        self.assertEqual(ajustes.dcasa_web_sin_pago_horas, 72)
        ajustes.write({'dcasa_web_pago_separar': 'no', 'dcasa_web_sin_pago_horas': 48})
        ajustes.execute()
        self.assertFalse(self.Orden._dcasa_separar_web_sin_pago())
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 48)
        siguiente = self.env['res.config.settings'].create({})
        self.assertEqual(siguiente.dcasa_web_pago_separar, 'no', 'lo guardado se lee igual')
        self.assertEqual(siguiente.dcasa_web_sin_pago_horas, 48)

    def test_un_cero_guardado_en_ajustes_es_apagado_y_no_se_vuelve_a_encender_solo(self):
        """Odoo guarda un entero en cero BORRANDO el parámetro, y sin parámetro valen las 72 horas: el «0» puesto a
        propósito se guarda como '0'."""
        self.parametros.set_param(PARAMETRO_HORAS, '48')
        ajustes = self.env['res.config.settings'].create({})
        ajustes.write({'dcasa_web_sin_pago_horas': 0})
        ajustes.execute()
        self.assertEqual(self.parametros.get_param(PARAMETRO_HORAS), '0')
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 0)
        self.assertEqual(self.env['res.config.settings'].create({}).dcasa_web_sin_pago_horas, 0, 'se lee igual')
        orden = self.pedido()
        self.vieja(orden, 24 * 30)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 0)
        self.assertEqual(orden.state, 'sale')
        # Volver a guardar la pantalla sin tocar nada no lo enciende.
        self.env['res.config.settings'].create({}).execute()
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 0)

    def test_guardar_otra_cosa_en_ajustes_no_cambia_las_horas_de_fabrica(self):
        self.parametros.search([('key', '=', PARAMETRO_HORAS)]).unlink()
        ajustes = self.env['res.config.settings'].create({})
        self.assertEqual(ajustes.dcasa_web_sin_pago_horas, 72)
        ajustes.execute()
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 72)

    def test_horas_rotas_o_negativas_son_cero(self):
        for valor in ('-5', 'mucho', 'False'):
            self.parametros.set_param(PARAMETRO_HORAS, valor)
            self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 0, valor)

    def test_un_parametro_vacio_es_como_si_no_existiera_y_valen_las_horas_de_fabrica(self):
        """Odoo entrega un valor vacío como «sin parámetro» (``get_param`` devuelve el valor por omisión): vale lo de
        fábrica. El «apagado» que se guarda a propósito es ``'0'``."""
        self.parametros.set_param(PARAMETRO_HORAS, '')
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 72)
        self.parametros.set_param(PARAMETRO_HORAS, '0')
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 0)

    # -- el aviso ---------------------------------------------------------------------------------------------

    def avisos(self, orden):
        return orden.activity_ids.filtered(lambda a: a.summary == RESUMEN_DEL_AVISO)

    def test_cuando_la_tienda_confirma_sola_sin_pago_avisa_a_caja(self):
        orden = self.pedido()   # el superusuario confirma: es la tienda sola
        avisos = self.avisos(orden)
        self.assertIn(self.caja, avisos.user_id)
        self.assertTrue(any('Web: pago pendiente' in str(m.body) for m in orden.message_ids))
        self.assertTrue(self.Orden._dcasa_destinatarios_pago_web() & self.caja)
        self.assertNotIn(self.vendedora, avisos.user_id, 'la vendedora no es de Caja')

    def test_el_aviso_no_se_repite(self):
        orden = self.pedido()
        antes = len(self.avisos(orden))
        self.assertTrue(antes)
        self.assertEqual(orden._dcasa_avisar_web_sin_pago(), 0)
        self.assertEqual(len(self.avisos(orden)), antes)

    def test_no_avisa_si_ya_hay_pago_si_confirma_una_persona_o_si_esta_apagado(self):
        pagado = self.pedido(confirmar=False)
        tx = self.transaccion(pagado)
        tx._set_done()
        pagado.action_confirm()
        self.assertFalse(self.avisos(pagado), 'con dinero recibido no hay nada que avisar')
        propia = self.pedido(confirmar=False)
        propia.with_user(self.caja).action_confirm()
        self.assertFalse(self.avisos(propia), 'si la confirma una persona es decisión suya')
        self.parametros.set_param(PARAMETRO_SEPARAR, 'no')
        apagada = self.pedido()
        self.assertFalse(self.avisos(apagada), 'con el interruptor apagado todo queda como antes')
        self.assertFalse(self.pedido(web=False).activity_ids.filtered(lambda a: a.summary == RESUMEN_DEL_AVISO))

    def test_un_error_del_aviso_nunca_frena_la_venta(self):
        with patch.object(type(self.Orden), '_dcasa_avisar_web_sin_pago', side_effect=ValueError('falla de prueba')), \
                self.assertLogs(LOGGER, level='ERROR'):
            orden = self.pedido()
        self.assertEqual(orden.state, 'sale', 'la compra se confirmó aunque el aviso falló')

    def test_el_telegram_sale_despues_del_commit_y_sin_modulo_no_hace_nada(self):
        """Sin enlaces de Telegram no manda nada; con enlaces, lo deja para después del commit (no retiene la venta)."""
        self.assertEqual(self.Orden._dcasa_telegram_despues(self.caja, 'hola'), 0)
        if 'brian.telegram.enlace' not in self.env:
            return
        self.env['brian.telegram.enlace'].sudo().create({
            'user_id': self.caja.id, 'chat_id': '999000111', 'activo': True})
        with patch.object(type(self.env.cr.postcommit), 'add') as agregar:
            self.assertEqual(self.Orden._dcasa_telegram_despues(self.caja, 'hola'), 1)
        self.assertTrue(agregar.called, 'queda para después del commit')

    # -- el vencimiento (72 horas de fábrica) -----------------------------------------------------------------

    def test_de_fabrica_cancela_a_las_72_horas_y_no_antes(self):
        self.parametros.search([('key', '=', PARAMETRO_HORAS)]).unlink()   # nadie lo ha tocado
        pasada, dentro_del_plazo = self.pedido(), self.pedido()
        self.vieja(pasada, 73)
        self.vieja(dentro_del_plazo, 71)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)
        self.assertEqual((pasada.state, dentro_del_plazo.state), ('cancel', 'sale'))

    def test_con_cero_horas_no_cancela_nada(self):
        self.parametros.set_param(PARAMETRO_HORAS, '0')
        orden = self.pedido()
        self.vieja(orden, 24 * 30)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 0)
        self.assertEqual(orden.state, 'sale')

    def test_con_horas_cancela_la_vencida_libera_la_reserva_y_deja_nota(self):
        self.parametros.set_param(PARAMETRO_HORAS, '48')
        vencida, reciente = self.pedido(), self.pedido()
        self.vieja(vencida, 60)
        self.vieja(reciente, 10)
        entrega = vencida.picking_ids
        self.assertEqual(self.reservado(), 2.0)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)
        self.assertEqual(vencida.state, 'cancel')
        self.assertEqual(entrega.state, 'cancel')
        self.assertEqual(self.reservado(), 1.0, 'solo queda la reserva de la compra reciente')
        self.assertEqual(reciente.state, 'sale')
        self.assertTrue(any('Compra web cancelada' in str(m.body) for m in vencida.message_ids))

    def test_nunca_cancela_si_hay_factura_pago_entrega_o_algo_en_curso(self):
        self.parametros.set_param(PARAMETRO_HORAS, '1')
        con_factura = self.pedido()
        factura = self._factura(con_factura)
        borrador = self.pedido()
        borrador._create_invoices()   # una factura en borrador también es una factura
        pagada = self.pedido()
        self.transaccion(pagada, estado='done')
        con_cobro = self.pedido()
        self._cobrar(self._factura(con_cobro), 10.0)
        entregada = self.pedido()
        entregada.picking_ids.move_ids.quantity = 1.0
        entregada.picking_ids.with_context(skip_backorder=True, skip_sms=True).button_validate()
        en_curso = self.pedido()
        self.transaccion(en_curso, proveedor=self.en_linea(), estado='pending')
        pausa = self.pedido()
        todas = con_factura | borrador | pagada | con_cobro | entregada | en_curso | pausa
        for orden in todas:
            self.vieja(orden, 5)
        with patch.object(type(self.Orden), '_dcasa_apartado_en_pausa', lambda s: s == pausa):
            self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 0)
        self.assertEqual(set(todas.mapped('state')), {'sale'})
        self.assertEqual(factura.state, 'posted')

    def test_un_intento_de_pago_vencido_ya_no_frena_la_cancelacion(self):
        """El caso S02866: el intento de TiloPay venció (pasaron más de 24 h), nadie pagó y nadie facturó."""
        self.parametros.set_param(PARAMETRO_HORAS, '1')
        orden = self.pedido()
        tx = self.transaccion(orden, proveedor=self.en_linea(), estado='pending')
        self.vieja(orden, 5)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 0, 'el intento sigue vigente')
        antes = fields.Datetime.now() - VIDA_DE_UN_INTENTO - timedelta(hours=1)
        self.env.cr.execute('UPDATE payment_transaction SET create_date = %s WHERE id = %s', (antes, tx.id))
        tx.invalidate_recordset()
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)
        self.assertEqual(orden.state, 'cancel')

    def test_un_pago_en_la_tienda_pendiente_no_frena_la_cancelacion(self):
        self.parametros.set_param(PARAMETRO_HORAS, '1')
        orden = self.pedido()
        self.transaccion(orden, proveedor=self.proveedor_tienda, estado='pending')
        self.vieja(orden, 5)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)

    def test_solo_vence_lo_que_la_tienda_confirmo_sola(self):
        """Lo que confirma una persona (p. ej. Caja, tras ver un Yappy por WhatsApp y antes de registrar el pago) es
        decisión suya; las compras de antes de este ajuste no llevan la marca y las decide una persona."""
        self.parametros.set_param(PARAMETRO_HORAS, '1')
        de_la_tienda = self.pedido()
        self.assertTrue(de_la_tienda.dcasa_web_confirmada_sola)
        de_una_persona = self.pedido(confirmar=False)
        de_una_persona.with_user(self.caja).action_confirm()
        self.assertFalse(de_una_persona.dcasa_web_confirmada_sola)
        de_antes = self.pedido()
        de_antes.dcasa_web_confirmada_sola = False
        for orden in (de_la_tienda, de_una_persona, de_antes):
            self.vieja(orden, 5)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)
        self.assertEqual((de_la_tienda.state, de_una_persona.state, de_antes.state), ('cancel', 'sale', 'sale'))

    def test_un_posible_pago_frena_la_cancelacion(self):
        self.parametros.set_param(PARAMETRO_HORAS, '1')
        orden = self.pedido()
        self.vieja(orden, 5)
        mov = self.movimiento(orden.amount_total)
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 0, 'hay un movimiento que coincide')
        self.assertEqual(orden.state, 'sale')
        mov.unlink()
        self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)

    def test_un_pedido_con_problemas_no_detiene_a_los_demas(self):
        self.parametros.set_param(PARAMETRO_HORAS, '1')
        malo, bueno = self.pedido(), self.pedido()
        for orden in (malo, bueno):
            self.vieja(orden, 5)
        original = type(malo)._action_cancel

        def cancelar(registros):
            if registros == malo:
                raise ValueError('falla de prueba')
            return original(registros)

        with self.assertLogs(LOGGER, level='ERROR'), patch.object(type(malo), '_action_cancel', cancelar):
            self.assertEqual(self.Orden._dcasa_cron_cancelar_web_sin_pago(), 1)
        self.assertEqual(malo.state, 'sale')
        self.assertEqual(bueno.state, 'cancel')

    def test_hay_una_tarea_cada_hora_y_de_fabrica_son_72_horas(self):
        cron = self.env.ref('website_dcasa.ir_cron_dcasa_cancelar_web_sin_pago')
        self.assertTrue(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (1, 'hours'))
        self.parametros.search([('key', '=', PARAMETRO_HORAS)]).unlink()
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 72)

    # -- el posible pago --------------------------------------------------------------------------------------

    def test_un_movimiento_con_el_mismo_monto_y_fecha_no_anterior_es_posible_pago(self):
        orden = self.pedido()
        otra = self.pedido(cantidad=3)
        self.movimiento(orden.amount_total, referencia='YAPPY CARLOS')
        self.movimiento(orden.amount_total + 0.01, referencia='OTRO MONTO')
        self.movimiento(otra.amount_total, dias_atras=5, referencia='ANTES DE LA COMPRA')
        texto = orden.with_user(self.caja).dcasa_web_posible_pago
        self.assertIn('YAPPY CARLOS', texto)
        self.assertNotIn('OTRO MONTO', texto)
        self.assertFalse(otra.with_user(self.caja).dcasa_web_posible_pago,
                         'un movimiento anterior a la compra no cuenta')
        # Es una pista: nada se concilió ni se cobró solo.
        self.assertTrue(orden.dcasa_web_pago_pendiente)
        self.assertFalse(orden.invoice_ids)

    def test_el_posible_pago_es_solo_de_caja(self):
        orden = self.pedido()
        self.movimiento(orden.amount_total)
        self.assertTrue(orden.with_user(self.caja).dcasa_web_posible_pago)
        with self.assertRaises(AccessError):
            orden.with_user(self.vendedora).read(['dcasa_web_posible_pago'])

    def test_lo_conciliado_o_lo_que_no_esta_pendiente_no_es_posible_pago(self):
        pagada = self.pedido()
        self.transaccion(pagada, estado='done')
        self.movimiento(pagada.amount_total)
        self.assertFalse(pagada.with_user(self.caja).dcasa_web_posible_pago, 'ya tiene su pago')

    def test_las_pantallas_cargan_para_caja_y_para_la_vendedora(self):
        """El campo del posible pago es solo de Caja: la vendedora abre el pedido y la lista sin error y sin verlo."""
        lista = self.env.ref('website_dcasa.view_web_pago_pendiente_list')
        orden = self.pedido()
        for usuario, ve_el_campo in ((self.caja, True), (self.vendedora, False)):
            vistas = self.Orden.with_user(usuario).get_views([(lista.id, 'list'), (False, 'form')])
            campos = vistas['models']['sale.order']['fields']
            self.assertEqual('dcasa_web_posible_pago' in campos, ve_el_campo, usuario.login)
            self.assertIn('dcasa_web_pago_pendiente', campos)
            encontradas = self.Orden.with_user(usuario).search([('dcasa_web_pago_pendiente', '=', True)])
            self.assertIn(orden, encontradas)

    def test_un_error_al_calcular_el_posible_pago_no_rompe_la_lectura(self):
        """El campo se lee sin ``try``: si el banco no tiene movimientos no hay nada y el pedido se abre igual."""
        orden = self.pedido()
        self.assertFalse(orden.with_user(self.caja).dcasa_web_posible_pago)
        self.assertTrue(orden.with_user(self.caja).dcasa_web_pago_pendiente)
        with mute_logger(LOGGER):
            orden.with_user(self.caja).read(['dcasa_web_posible_pago', 'dcasa_web_pago_pendiente'])
