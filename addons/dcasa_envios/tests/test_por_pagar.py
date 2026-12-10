"""El envío no es venta y se le paga al chofer por entrega (la dueña, 2026-12-10).

Lo que se prueba: con la cuenta de los envíos por pagar vacía todo sigue como antes (el envío es venta); con ella
puesta, el envío de la factura va a esa cuenta de pasivo (el ITBMS, si lo lleva, a su cuenta), el estado de resultados
no lo cuenta como venta y el balance lo muestra en el pasivo; el «Retiro en tienda» y el envío gratis por promoción no
dejan nada por pagar; al validar la salida queda el envío por pagar y le llega a contabilidad por Telegram con
«Permitir» (canal «sistema»); pagar hace la factura del proveedor al chofer (el de siempre o el que se escoja) y su
pago, como la persona y una sola vez; si la factura cambió después del despacho no se paga nada; los ajustes solo los
cambian Gerencia y contabilidad (pantalla y MCP); un agente de IA nunca paga; un error nunca tumba la entrega. Datos
inventados (precios de juguete del fixture).
"""
import re
from datetime import date
from itertools import count
from pathlib import Path
from unittest.mock import MagicMock, patch

from odoo import Command, fields
from odoo.addons.dcasa_brian.models import telegram as brian_telegram
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from ..models import herramientas_por_pagar as H
from ..models import por_pagar as M
from .test_promocion import PromocionComun

_updates = count(9300)
_mensajes = count(930)
HERRAMIENTAS = ('envios_por_pagar', 'pagar_envio_al_chofer', 'ver_ajustes_de_envios_por_pagar',
                'cambiar_ajustes_de_envios_por_pagar')


class PorPagarComun(PromocionComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.contadora = new_test_user(cls.env, login='cont_por_pagar', name='Contadora Envíos',
                                      groups='base.group_user,account.group_account_user')
        cls.bodega = new_test_user(cls.env, login='bod_por_pagar', name='Bodega Envíos',
                                   groups='base.group_user,stock.group_stock_user')
        cls.caja = new_test_user(cls.env, login='caja_por_pagar', name='Caja Envíos',
                                 groups='base.group_user,dcasa_base.group_caja')
        cls.cuenta = cls.env['account.account'].create({
            'code': 'ZZ2198', 'name': 'Envíos por pagar al chofer (prueba)', 'account_type': 'liability_current'})
        cls.ingresos = cls.env['account.account'].search([('account_type', '=', 'income')], limit=1)
        cls.chofer = cls.env['res.partner'].create({'name': 'Chofer Inventado'})
        cls.otro_chofer = cls.env['res.partner'].create({'name': 'Otro Chofer Inventado'})
        cls.diario = cls.env['account.journal'].search(
            [('type', '=', 'cash'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.cliente.write({'phone': '+507 6000-0000', 'email': 'cliente.envio@example.com'})

    def setUp(self):
        super().setUp()
        self.hoy = date(2026, 12, 1)   # sin la promoción de noviembre: el envío cuesta lo normal
        brian_telegram._mensajes.clear()
        self.Enlace = self.env['brian.telegram.enlace'].sudo()
        self.enviar = MagicMock(side_effect=lambda *a, **k: {'message_id': next(_mensajes)})
        for nombre, simulado in (('_enviar', self.enviar), ('_api', MagicMock(return_value=True))):
            parche = patch.object(type(self.Enlace), nombre, simulado)
            parche.start()
            self.addCleanup(parche.stop)

    # -- armar el caso -----------------------------------------------------------------------------------------

    def poner_ajustes(self, cuenta=True):
        self.env.company._dcasa_envio_por_pagar_poner(self.cuenta if cuenta else self.env['account.account'],
                                                      self.chofer, self.diario)

    def venta_facturada(self, envio='Costa Inventada', productos=None, cobrar=True):
        """Sofá ($150 + ITBMS) y el envío ($45): confirmada, facturada desde la venta y (si se pide) cobrada.
        ``cobrar``: True (todo), un monto (un abono) o False."""
        orden = self.orden(*(productos or ((self.sofa, 1),)))
        if envio:
            self.poner(orden, envio)
        orden.action_confirm()
        factura = orden._create_invoices()
        factura.action_post()
        if cobrar:
            valores = {} if cobrar is True else {'amount': cobrar}
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids).create(valores)._create_payments()
        return orden, factura

    def despachar(self, orden, usuario=None):
        """Bodega valida la salida (como lo hace su panel: toda la cantidad, sin entrega pendiente)."""
        entrega = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing').with_user(
            usuario or self.bodega)
        entrega.action_assign()
        for movimiento in entrega.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
        entrega.move_ids.picked = True
        entrega.with_context(skip_backorder=True).button_validate()
        self.assertEqual(entrega.state, 'done')
        return entrega.with_user(self.env.user)

    def por_pagar(self, orden):
        return self.env['dcasa.envio.por.pagar'].search([('orden_id', '=', orden.id)])

    def vincular(self, usuario, chat_id):
        return self.Enlace.create({'user_id': usuario.id, 'chat_id': chat_id})

    def entregar_avisos(self):
        """Los avisos de Telegram salen DESPUÉS del commit; en una prueba el commit no existe y se corren a mano. Solo
        los de los envíos por pagar: lo demás que quede en la cola puede ser de otra parte."""
        cola = self.env.cr.postcommit._funcs
        for funcion in [f for f in list(cola) if '_mandar_avisos_despues' in getattr(f, '__qualname__', '')]:
            cola.remove(funcion)
            funcion()

    def avisos_a(self, chat_id):
        self.entregar_avisos()
        return [c for c in self.enviar.call_args_list if str(c.args[0]) == chat_id]

    def pulsar(self, dato, chat_id):
        self.entregar_avisos()   # la tarjeta llegó (después del commit) antes de que alguien la toque
        return self.Enlace._procesar_update({'update_id': next(_updates), 'callback_query': {
            'id': 'cb-por-pagar', 'data': dato, 'from': {'id': int(chat_id)},
            'message': {'message_id': 77, 'chat': {'id': int(chat_id), 'type': 'private'},
                        'reply_markup': {'inline_keyboard': []}}}})

    def pagar_en_pantalla(self, registro, usuario, chofer=None):
        """«Pagar al chofer» en la lista: abre la ventana (sale el chofer de siempre), se escoge y se paga."""
        accion = registro.with_user(usuario).action_abrir_pago()
        self.assertEqual((accion['res_model'], accion['target']), ('dcasa.envio.por.pagar.pago', 'new'))
        ventana = self.env['dcasa.envio.por.pagar.pago'].with_user(usuario).with_context(
            **accion['context']).create({})
        self.assertEqual(ventana.chofer_id, self.chofer, 'sale el chofer de siempre')
        if chofer:
            ventana.chofer_id = chofer
        return ventana.action_pagar()

    def ventas_del_periodo(self):
        hoy = fields.Date.context_today(self.env.user)
        return self.env['dcasa.reporte.contable'].estado_resultados(str(hoy.replace(day=1)), str(hoy))['secciones']

    def total_de_ventas(self):
        return next(s['total'] for s in self.ventas_del_periodo() if s['clave'] == 'ventas')

    def en_el_balance(self):
        """La fila de la cuenta de los envíos en el balance general de hoy: ``(sección, monto)`` o ``None``."""
        balance = self.env['dcasa.reporte.contable'].balance_general(str(fields.Date.context_today(self.env.user)))
        for seccion in balance['secciones']:
            for fila in seccion['filas']:
                if fila['id'] == self.cuenta.id:
                    return seccion['clave'], fila['monto']
        return None

    def saldo_de_la_cuenta(self):
        lineas = self.env['account.move.line'].search([('account_id', '=', self.cuenta.id),
                                                       ('parent_state', '=', 'posted')])
        return round(sum(lineas.mapped('balance')), 2)

    def facturas_de(self, chofer):
        return self.env['account.move'].search([('move_type', '=', 'in_invoice'), ('partner_id', '=', chofer.id)])

    def nota_de_credito(self, factura):
        """Una nota de crédito por toda la factura («Revertir»), publicada."""
        nota = factura._reverse_moves([{'invoice_date': factura.invoice_date, 'ref': 'Devolución de prueba'}])
        nota.action_post()
        return nota


@tagged('post_install', '-at_install')
class TestElEnvioNoEsVenta(PorPagarComun):

    def test_de_fabrica_los_ajustes_estan_vacios_y_el_envio_se_factura_como_venta(self):
        empresa = self.env.company
        self.assertFalse(empresa.dcasa_envio_cuenta_pasivo_id, 'el número lo escoge la contadora: PENDIENTE')
        self.assertFalse(empresa.dcasa_envio_chofer_id)
        self.assertFalse(empresa.dcasa_envio_diario_id)
        antes = self.total_de_ventas()
        orden, factura = self.venta_facturada()
        envio = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())
        self.assertAlmostEqual(sum(envio.mapped('price_subtotal')), 45.0, places=2, msg='el envío va en la factura')
        self.assertEqual(envio.account_id.account_type, 'income', 'sin la cuenta, el envío es venta como siempre')
        self.assertAlmostEqual(self.total_de_ventas() - antes, 195.0, places=2, msg='sofá ($150) y envío ($45)')
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden), 'sin ajustes no se prepara nada')

    def test_con_la_cuenta_el_envio_va_al_pasivo_y_el_balance_lo_muestra(self):
        self.poner_ajustes()
        antes = self.total_de_ventas()
        _orden, factura = self.venta_facturada()
        self.assertAlmostEqual(factura.amount_untaxed, 195.0, places=2, msg='el cliente paga productos y envío')
        envio = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())
        self.assertEqual(envio.account_id, self.cuenta)
        productos = factura.invoice_line_ids - envio
        self.assertEqual(productos.account_id.account_type, 'income', 'los productos siguen siendo venta')
        self.assertAlmostEqual(self.total_de_ventas() - antes, 150.0, places=2, msg='solo el sofá es venta')
        self.assertEqual(self.saldo_de_la_cuenta(), -45.0, 'se le debe al chofer')
        self.assertEqual(self.en_el_balance(), ('pasivo_corriente', 45.0), 'su propia fila del pasivo corriente')

    def test_el_itbms_del_envio_sigue_yendo_a_su_cuenta(self):
        """Hoy el producto del envío (DCASA-ENTREGA) no lleva ITBMS. Si la contadora se lo pone, el ITBMS va a su
        cuenta de impuesto y al pasivo va el envío sin ITBMS; al chofer se le paga eso, sin impuesto."""
        self.poner_ajustes()
        impuesto = self.env.company.account_sale_tax_id
        self.assertTrue(impuesto.amount, 'el ITBMS de la empresa de prueba')
        self.transportista.product_id.taxes_id = [Command.set(impuesto.ids)]
        orden, factura = self.venta_facturada()
        envio = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())
        self.assertEqual((envio.account_id, envio.tax_ids), (self.cuenta, impuesto))
        self.assertEqual(self.saldo_de_la_cuenta(), -45.0, 'al pasivo, sin ITBMS')
        itbms = factura.line_ids.filtered(lambda ln: ln.display_type == 'tax')
        self.assertAlmostEqual(-sum(itbms.mapped('balance')), round(195.0 * impuesto.amount / 100, 2), places=2,
                               msg='el ITBMS del sofá y del envío, en su cuenta')
        self.assertNotIn(self.cuenta, itbms.account_id)
        self.despachar(orden)
        registro = self.por_pagar(orden)
        self.assertEqual(registro.monto, 45.0)
        self.pagar_en_pantalla(registro, self.contadora)
        self.assertEqual((registro.factura_id.amount_total, registro.factura_id.amount_tax), (45.0, 0.0))
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0)

    def test_el_retiro_en_tienda_no_es_un_envio_por_pagar(self):
        self.poner_ajustes()
        retiro = self.env['delivery.carrier'].search([('name', '=', 'Retiro en tienda (La Chorrera)')])
        self.assertTrue(retiro, 'el método de entrega «Retiro en tienda» de la tienda')
        orden = self.orden((self.sofa, 1))
        orden.set_delivery_line(retiro, 0.0)
        linea = orden.order_line.filtered('is_delivery')
        self.assertTrue(linea._dcasa_es_retiro())
        orden.action_confirm()
        factura = orden._create_invoices()
        factura.action_post()
        de_retiro = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids == linea)
        self.assertEqual(de_retiro.account_id.account_type, 'income', 'en $0, se queda como estaba')
        self.assertFalse(self.env['account.move.line'].search([('account_id', '=', self.cuenta.id)]))
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden), 'nada que pagarle a nadie')

    def test_el_envio_gratis_por_promocion_no_deja_nada_por_pagar(self):
        """Al chofer se le paga lo que pagó el cliente por el envío (aquí, $0), como en el mecanismo de origen.
        PREGUNTA ABIERTA para la dueña: si el chofer igual cobra su viaje, es un gasto de D'CASA y no sale de aquí."""
        self.poner_ajustes()
        self.hoy = date(2026, 11, 12)
        orden, factura = self.venta_facturada(productos=((self.sofa, 1), (self.mesa, 1)))
        self.assertTrue(orden.order_line.filtered('dcasa_promocion_envio_id'), 'la promoción de noviembre: gratis')
        lineas = factura.line_ids.filtered(lambda ln: ln.account_id == self.cuenta)
        self.assertEqual(sorted(lineas.mapped('balance')), [-45.0, 45.0], 'el envío y la promoción, a la cuenta')
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0)
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden))

    def test_con_abono_de_la_promocion_se_paga_lo_que_pago_el_cliente(self):
        self.poner_ajustes()
        self.hoy = date(2026, 11, 12)
        orden, _factura = self.venta_facturada(envio='Barrio Simulado', productos=((self.sofa, 2),))
        self.assertEqual(self.saldo_de_la_cuenta(), -85.0, 'envío $105 menos el abono de $20 de la promoción')
        self.despachar(orden)
        self.assertEqual(self.por_pagar(orden).monto, 85.0)

    def test_la_cuenta_tiene_que_ser_de_pasivo_y_el_diario_de_banco_o_efectivo(self):
        with self.assertRaises(ValidationError):
            self.env.company.dcasa_envio_cuenta_pasivo_id = self.ingresos
        por_pagar = self.env['account.account'].search([('account_type', '=', 'liability_payable')], limit=1)
        with self.assertRaises(ValidationError, msg='«por pagar» es la del saldo de proveedores, no esta'):
            self.env.company.dcasa_envio_cuenta_pasivo_id = por_pagar
        ventas = self.env['account.journal'].search([('type', '=', 'sale')], limit=1)
        with self.assertRaises(ValidationError):
            self.env.company.dcasa_envio_diario_id = ventas

    def test_la_cuenta_y_el_diario_tienen_que_ser_de_la_empresa(self):
        otra = self.env['res.company'].create({'name': 'Otra Empresa Inventada'})
        cuenta_ajena = self.env['account.account'].create({
            'code': 'ZZ2199', 'name': 'Pasivo de otra empresa (prueba)', 'account_type': 'liability_current',
            'company_ids': [Command.set(otra.ids)]})
        caja_ajena = self.env['account.account'].create({
            'code': 'ZZ1099', 'name': 'Caja de otra empresa (prueba)', 'account_type': 'asset_cash',
            'company_ids': [Command.set(otra.ids)]})
        diario_ajeno = self.env['account.journal'].create({
            'name': 'Caja de otra empresa (prueba)', 'code': 'ZZCJ', 'type': 'cash', 'company_id': otra.id,
            'default_account_id': caja_ajena.id})
        with self.assertRaises(ValidationError):
            self.env.company.dcasa_envio_cuenta_pasivo_id = cuenta_ajena
        with self.assertRaises(ValidationError):
            self.env.company.dcasa_envio_diario_id = diario_ajeno
        self.poner_ajustes()
        self.assertEqual(self.env.company.dcasa_envio_cuenta_pasivo_id, self.cuenta, 'la de la empresa, sí')

    def test_una_linea_que_no_es_envio_nunca_va_a_la_cuenta(self):
        """Sanidad del override: con la cuenta puesta, los productos siguen yendo a ventas."""
        self.poner_ajustes()
        orden = self.orden((self.sofa, 1), (self.mesa, 2))
        orden.action_confirm()
        valores = [linea._prepare_invoice_line() for linea in orden.order_line]
        self.assertFalse([v for v in valores if v.get('account_id') == self.cuenta.id])


@tagged('post_install', '-at_install')
class TestPagarAlChofer(PorPagarComun):

    def test_al_despachar_queda_por_pagar_y_le_llega_a_contabilidad_por_telegram(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554001')
        self.vincular(self.caja, '5554002')
        orden, _factura = self.venta_facturada()
        self.assertFalse(self.por_pagar(orden), 'nada antes de despachar')
        entrega = self.despachar(orden)
        registro = self.por_pagar(orden)
        self.assertEqual((registro.estado, registro.entrega_id, registro.monto), ('por_pagar', entrega, 45.0))
        (aviso,) = self.avisos_a('5554001')
        self.assertIn(f'Bodega despachó {entrega.name}', aviso.args[1])
        self.assertIn('Factura del proveedor a Chofer Inventado por $45.00', aviso.args[1])
        self.assertIn('Si lo llevó otro chofer', aviso.args[1])
        self.assertNotIn('motorizado', aviso.args[1].lower(), 'en D\'CASA se dice chofer')
        accion = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        self.assertEqual((accion.estado, accion.canal, accion.create_uid), ('por_confirmar', 'sistema',
                                                                            self.contadora))
        self.assertEqual(aviso.kwargs['botones'], self.Enlace._botones(accion.id))
        self.assertFalse(self.avisos_a('5554002'), 'Caja no paga: no le llega')
        self.assertFalse(self.facturas_de(self.chofer), 'nada se paga sin que una persona lo permita')
        # «Permitir» en Telegram: la acción del canal «sistema» se corre (antes solo las del MCP).
        self.pulsar(f'brian:c:{accion.id}', '5554001')
        self.assertIn('Listo, hecho', self.avisos_a('5554001')[-1].args[1])
        self.assertEqual((registro.estado, registro.pagado_por, registro.chofer_id),
                         ('pagado', self.contadora, self.chofer))
        factura = registro.factura_id
        self.assertEqual((factura.move_type, factura.state, factura.partner_id), ('in_invoice', 'posted',
                                                                                  self.chofer))
        self.assertEqual(factura.create_uid, self.contadora, 'la hace la persona, sin sudo')
        self.assertEqual(factura.invoice_line_ids.account_id, self.cuenta)
        self.assertAlmostEqual(factura.amount_total, 45.0, places=2)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual(registro.pago_id.journal_id, self.diario)
        # El asiento del pago: cuentas por pagar del chofer al debe; al haber, la cuenta de salida del diario
        # (la de pagos pendientes, si el método de pago no tiene otra), que se cruza con la caja o el banco.
        pago = registro.pago_id
        debe = pago.move_id.line_ids.filtered('debit')
        haber = pago.move_id.line_ids.filtered('credit')
        self.assertEqual((debe.account_id, debe.partner_id), (self.chofer.property_account_payable_id, self.chofer))
        self.assertEqual(haber.account_id, pago.outstanding_account_id)
        self.assertAlmostEqual(debe.debit, 45.0, places=2)
        self.assertAlmostEqual(haber.credit, 45.0, places=2)
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0, 'la cuenta de los envíos, en cero')
        self.assertIsNone(self.en_el_balance(), 'en cero no sale en el balance')
        self.assertIn('Envío pagado al chofer (Chofer Inventado)', orden.message_ids[:1].body)

    def test_rechazar_en_telegram_no_paga_nada(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554011')
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        accion = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        self.pulsar(f'brian:r:{accion.id}', '5554011')
        self.assertEqual(accion.estado, 'rechazada')
        self.assertEqual(self.por_pagar(orden).estado, 'por_pagar', 'se queda para pagarlo desde la pantalla')
        self.assertFalse(self.facturas_de(self.chofer))

    def test_desde_la_pantalla_se_escoge_el_chofer_que_lo_llevo(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        self.pagar_en_pantalla(registro, self.contadora, chofer=self.otro_chofer)
        self.assertEqual((registro.estado, registro.chofer_id), ('pagado', self.otro_chofer))
        self.assertEqual(registro.factura_id.partner_id, self.otro_chofer)
        self.assertFalse(self.facturas_de(self.chofer), 'al de siempre no se le paga este')
        accion = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        self.assertEqual((accion.estado, accion.canal), ('hecha', 'chat'), 'queda en la bitácora de Brian')
        self.assertEqual(accion.create_uid, self.contadora)

    def test_cada_venta_se_paga_una_sola_vez(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554021')
        orden, _factura = self.venta_facturada()
        entrega = self.despachar(orden)
        registro = self.por_pagar(orden)
        tarjeta = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        # Gerencia paga desde la pantalla.
        self.pagar_en_pantalla(registro, self.gerencia)
        self.assertEqual((registro.estado, registro.pagado_por), ('pagado', self.gerencia))
        self.assertEqual(tarjeta.estado, 'rechazada', 'la tarjeta de Telegram de la contadora queda cerrada')
        # Otra vez por la pantalla, por Brian, por la tarjeta vieja y al volver a validar: nada se duplica.
        ventana = self.env['dcasa.envio.por.pagar.pago'].with_user(self.gerencia).create({
            'registro_id': registro.id, 'chofer_id': self.chofer.id})
        with self.assertRaisesRegex(UserError, 'ya se le pagó'):
            ventana.action_pagar()
        otra = self.env['brian.herramientas'].with_user(self.contadora).ejecutar(
            'pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
        self.assertFalse(otra.get('requiere_confirmacion'), otra)
        self.assertIn('ya se le pagó', otra['error'])
        self.pulsar(f'brian:c:{tarjeta.id}', '5554021')
        self.env['dcasa.envio.por.pagar']._preparar_de_la_entrega(entrega)
        self.assertEqual(len(self.por_pagar(orden)), 1)
        self.assertEqual(len(self.facturas_de(self.chofer)), 1)
        self.assertEqual(len(registro.factura_id.matched_payment_ids), 1, 'un solo pago')
        # Y si dos toques llegan a la vez, el segundo ve la fila ya pagada (la bloquea antes) y no repite.
        self.assertTrue(registro.with_user(self.gerencia)._pagar()['repetido'])

    def test_una_entrega_en_dos_partes_deja_un_solo_envio_por_pagar(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada(productos=((self.sofa, 1), (self.mesa, 1)))
        entrega = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing').with_user(self.bodega)
        entrega.action_assign()
        for movimiento in entrega.move_ids:
            movimiento.quantity = movimiento.product_uom_qty if movimiento.product_id == self.sofa else 0
        entrega.move_ids.filtered(lambda m: m.product_id == self.sofa).picked = True
        entrega.with_context(skip_backorder=True).button_validate()   # sin lista: la mesa queda para después
        self.assertEqual(entrega.state, 'done')
        registro = self.por_pagar(orden)
        self.assertEqual(registro.monto, 45.0)
        resto = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'done')
        self.assertTrue(resto, 'queda la segunda parte')
        resto = resto.with_user(self.bodega)
        resto.action_assign()
        for movimiento in resto.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
        resto.move_ids.picked = True
        resto.with_context(skip_backorder=True).button_validate()
        self.assertEqual(resto.state, 'done')
        self.assertEqual(self.por_pagar(orden), registro, 'el envío es uno por venta')

    def test_con_abono_tambien_se_le_paga_al_chofer_al_despachar(self):
        """En D'CASA se despacha con un abono (la factura publicada, no pagada del todo): lo que se le debe al chofer
        es lo que la factura llevó a la cuenta, no lo cobrado."""
        self.poner_ajustes()
        orden, factura = self.venta_facturada(cobrar=110.0)
        self.assertEqual(factura.payment_state, 'partial')
        self.despachar(orden)
        registro = self.por_pagar(orden)
        self.assertEqual(registro.monto, 45.0)
        self.pagar_en_pantalla(registro, self.contadora)
        self.assertEqual(registro.estado, 'pagado')
        self.assertEqual(factura.payment_state, 'partial', 'pagarle al chofer no toca lo que debe el cliente')

    def test_por_brian_y_el_mcp(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
        lista = Herramientas.ejecutar('envios_por_pagar')
        self.assertTrue(lista['ok'], lista)
        self.assertEqual(lista['datos']['por_pagar'], 1)
        self.assertEqual(lista['datos']['envios'][0]['venta'], orden.name)
        self.assertEqual(lista['datos']['envios'][0]['monto'], '$45.00')
        respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': orden.name,
                                                                    'chofer': 'Otro Chofer Inventado'}, canal='mcp')
        self.assertTrue(respuesta['requiere_confirmacion'], respuesta)
        self.assertIn('Factura del proveedor a Otro Chofer Inventado por $45.00', respuesta['resumen'])
        self.assertIn('Pago de $45.00 por', respuesta['resumen'])
        self.assertFalse(self.facturas_de(self.otro_chofer), 'nada antes de confirmar')
        hecho = Herramientas.confirmar(respuesta['accion_id'])
        self.assertTrue(hecho['ok'], hecho)
        self.assertEqual((self.por_pagar(orden).estado, self.por_pagar(orden).chofer_id),
                         ('pagado', self.otro_chofer))
        todos = Herramientas.ejecutar('envios_por_pagar', {'todos': True})['datos']
        self.assertEqual((todos['por_pagar'], todos['envios'][0]['estado'], todos['envios'][0]['chofer']),
                         (0, 'Pagado', 'Otro Chofer Inventado'))

    def test_un_chofer_que_no_existe_lo_dice_antes_de_la_tarjeta(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        respuesta = self.env['brian.herramientas'].with_user(self.contadora).ejecutar(
            'pagar_envio_al_chofer', {'entrega': orden.name, 'chofer': 'Nadie Con Este Nombre'}, canal='mcp')
        self.assertFalse(respuesta.get('requiere_confirmacion'), respuesta)
        self.assertIn('No encontré ningún chofer', respuesta['error'])

    def test_si_falto_prepararlo_al_despachar_brian_lo_prepara_al_pagar(self):
        """Los ajustes se pusieron después de despachar: se paga igual por Brian (la factura ya llevaba el envío)."""
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        with patch.object(type(self.env['dcasa.envio.por.pagar']), '_preparar_de_la_entrega',
                          return_value=self.env['dcasa.envio.por.pagar']):
            self.despachar(orden)
        self.assertFalse(self.por_pagar(orden))
        Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
        respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
        self.assertTrue(Herramientas.confirmar(respuesta['accion_id'])['ok'])
        self.assertEqual(self.por_pagar(orden).estado, 'pagado')

    def test_si_al_confirmar_no_se_puede_preparar_lo_dice_y_no_paga_nada(self):
        """Entre la tarjeta y el «Permitir» algo cambió y ya no se pudo preparar: un error claro, sin pago a medias."""
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        PorPagar = type(self.env['dcasa.envio.por.pagar'])
        with patch.object(PorPagar, '_preparar_de_la_entrega', return_value=self.env['dcasa.envio.por.pagar']):
            self.despachar(orden)
            Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
            respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
            self.assertTrue(respuesta['requiere_confirmacion'], respuesta)
            hecho = Herramientas.confirmar(respuesta['accion_id'])
        self.assertFalse(hecho['ok'], hecho)
        self.assertIn('No pude preparar el envío por pagar', hecho['error'])
        self.assertFalse(self.por_pagar(orden))
        self.assertFalse(self.facturas_de(self.chofer))

    def test_lo_que_no_se_puede_pagar_lo_dice_antes_de_la_tarjeta(self):
        Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
        orden, _factura = self.venta_facturada()
        casos = ((orden.name, 'todavía no sale de bodega'), ('S99999', 'No encontré'))
        for entrega, error in casos:
            with self.subTest(entrega=entrega):
                respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': entrega}, canal='mcp')
                self.assertFalse(respuesta.get('requiere_confirmacion'), respuesta)
                self.assertIn(error, respuesta['error'])
        self.despachar(orden)
        # Facturada sin la cuenta: su envío quedó como venta, no hay nada que pagar por aquí (tampoco al ponerla).
        respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
        self.assertIn('no llevó envío a la cuenta', respuesta['error'])
        self.poner_ajustes()
        respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
        self.assertIn('no llevó envío a la cuenta', respuesta['error'])

    def test_una_venta_sin_envio_no_deja_nada_por_pagar(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada(envio=None)
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden))

    def test_lo_facturado_antes_de_poner_la_cuenta_sigue_en_ventas_y_no_se_paga(self):
        """La factura de antes no cambia (su envío quedó en ventas): al despacharla después no queda nada por pagar,
        porque de esa cuenta no hay nada que sacar."""
        orden, factura = self.venta_facturada()
        self.poner_ajustes()
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden))
        envio = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())
        self.assertEqual(envio.account_id.account_type, 'income')
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0)

    def test_un_error_del_pago_nunca_tumba_la_entrega(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        with patch.object(type(self.env['dcasa.envio.por.pagar']), '_monto_de_la_venta',
                          side_effect=RuntimeError('falla de prueba')):
            entrega = self.despachar(orden)
        self.assertEqual(entrega.state, 'done')
        self.assertFalse(self.por_pagar(orden))


@tagged('post_install', '-at_install')
class TestNotasDeCredito(PorPagarComun):
    """Una nota de crédito de la venta: lo que hace hoy el sistema, sin inventar una regla (la decide la dueña con la
    contadora)."""

    def test_si_la_factura_cambio_antes_de_pagar_no_se_paga_nada(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554031')
        orden, factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        tarjeta = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        self.nota_de_credito(factura)
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0, 'la nota devolvió el envío a la cuenta')
        with self.assertRaisesRegex(UserError, 'cambió después del despacho'):
            self.pagar_en_pantalla(registro, self.contadora)
        self.pulsar(f'brian:c:{tarjeta.id}', '5554031')
        self.assertIn('cambió después del despacho', self.avisos_a('5554031')[-1].args[1])
        respuesta = self.env['brian.herramientas'].with_user(self.contadora).ejecutar(
            'pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
        self.assertIn('cambió después del despacho', respuesta['error'])
        self.assertEqual((registro.estado, registro.monto), ('por_pagar', 45.0))
        self.assertFalse(self.facturas_de(self.chofer))

    def test_una_nota_de_credito_despues_de_pagar_deja_la_cuenta_en_debe(self):
        """Hoy: al chofer ya se le pagó y la nota le devuelve al cliente el envío; la cuenta queda con saldo deudor
        (como si el chofer le debiera a D'CASA). Qué hacer (cobrárselo, absorberlo) es una pregunta abierta."""
        self.poner_ajustes()
        orden, factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        self.pagar_en_pantalla(registro, self.contadora)
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0)
        nota = self.nota_de_credito(factura)
        envio = nota.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())
        self.assertEqual(envio.account_id, self.cuenta, 'la nota devuelve el envío por la misma cuenta')
        self.assertEqual(self.saldo_de_la_cuenta(), 45.0, 'saldo deudor: nadie lo corrige solo')
        self.assertEqual(self.en_el_balance(), ('pasivo_corriente', -45.0))
        self.assertEqual((registro.estado, len(self.facturas_de(self.chofer))), ('pagado', 1), 'nada se deshace')


@tagged('post_install', '-at_install')
class TestPermisosDeEnviosPorPagar(PorPagarComun):

    def test_solo_gerencia_y_contabilidad(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        for usuario in (self.caja, self.vendedora, self.bodega):
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(AccessError):
                    registro.with_user(usuario).read(['monto'])
                with self.assertRaises(AccessError):
                    registro.with_user(usuario).action_abrir_pago()
                with self.assertRaises(AccessError):
                    self.env['dcasa.envio.por.pagar.pago'].with_user(usuario).create({
                        'registro_id': registro.id, 'chofer_id': self.chofer.id}).action_pagar()
                with self.assertRaises(AccessError):
                    self.env['dcasa.envio.por.pagar.ajustes'].with_user(usuario).create({}).action_guardar()
                catalogo = {h['name'] for h in self.env['brian.herramientas'].with_user(usuario).catalogo()}
                self.assertFalse(set(HERRAMIENTAS) & catalogo)
        self.assertEqual(registro.estado, 'por_pagar')
        for usuario in (self.contadora, self.gerencia):
            catalogo = {h['name'] for h in self.env['brian.herramientas'].with_user(usuario).catalogo()}
            self.assertTrue(set(HERRAMIENTAS) <= catalogo, usuario.login)
            self.assertEqual(registro.with_user(usuario).monto, 45.0)
        with self.assertRaises(AccessError, msg='el registro lo escribe solo el sistema'):
            registro.with_user(self.gerencia).write({'estado': 'pagado'})

    def test_las_herramientas_sensibles_y_cortas(self):
        especificaciones = self.env['brian.herramientas']._todas()
        niveles = {nombre: especificaciones[nombre]['nivel'] for nombre in HERRAMIENTAS}
        self.assertEqual(niveles, {'envios_por_pagar': 'lectura', 'pagar_envio_al_chofer': 'sensible',
                                   'ver_ajustes_de_envios_por_pagar': 'lectura',
                                   'cambiar_ajustes_de_envios_por_pagar': 'sensible'})
        for nombre in HERRAMIENTAS:
            self.assertLess(len(especificaciones[nombre]['descripcion']), 260, nombre)
            self.assertEqual(especificaciones[nombre]['grupos'], ('account.group_account_user',), nombre)
            self.assertFalse(especificaciones[nombre]['agentes'], nombre)
        politica = self.env['brian.politica']
        for nombre in ('pagar_envio_al_chofer', 'cambiar_ajustes_de_envios_por_pagar'):
            self.assertTrue(hasattr(politica, f'_verificar_{nombre}'), nombre)
            self.assertTrue(hasattr(politica, f'_resumir_{nombre}'), nombre)

    def test_un_agente_de_ia_nunca_paga_ni_cambia_la_cuenta(self):
        Agentes = self.env['brian.agentes']
        especificaciones = self.env['brian.herramientas']._todas()
        for nombre in ('pagar_envio_al_chofer', 'cambiar_ajustes_de_envios_por_pagar'):
            self.assertEqual(Agentes.motivo_bloqueo(especificaciones[nombre]), H.MENSAJE_AGENTES, nombre)
        for nombre in ('envios_por_pagar', 'ver_ajustes_de_envios_por_pagar'):
            self.assertFalse(Agentes.motivo_bloqueo(especificaciones[nombre]), nombre)

    def test_sin_sudo_sobre_la_contabilidad(self):
        """La factura y el pago al chofer los hace la persona: ni un ``sudo()`` sobre asientos ni pagos."""
        carpeta = Path(M.__file__).resolve().parent
        for archivo in ('por_pagar.py', 'herramientas_por_pagar.py'):
            texto = (carpeta / archivo).read_text(encoding='utf-8')
            self.assertFalse(re.search(r"env\[['\"]account\.(move|move\.line|payment)['\"]\]\s*\.sudo\(\)", texto),
                             archivo)

    def test_en_dcasa_se_dice_chofer(self):
        """D'CASA no trabaja con motorizados (docs/UBICACION.md): ningún texto de esta parte dice «motorizado»."""
        raiz = Path(M.__file__).resolve().parents[1]
        for archivo in ('models/por_pagar.py', 'models/herramientas_por_pagar.py', 'views/por_pagar_views.xml'):
            self.assertNotIn('motorizado', (raiz / archivo).read_text(encoding='utf-8').lower(), archivo)


@tagged('post_install', '-at_install')
class TestAjustesDeEnviosPorPagar(PorPagarComun):

    def test_la_pantalla_guarda_y_deja_quien_lo_cambio(self):
        asistente = self.env['dcasa.envio.por.pagar.ajustes'].with_user(self.contadora).create({
            'cuenta_id': self.cuenta.id, 'chofer_id': self.chofer.id, 'diario_id': self.diario.id})
        asistente.action_guardar()
        empresa = self.env.company
        self.assertEqual((empresa.dcasa_envio_cuenta_pasivo_id, empresa.dcasa_envio_chofer_id,
                          empresa.dcasa_envio_diario_id), (self.cuenta, self.chofer, self.diario))
        self.assertIn('Ajustes de envíos por pagar cambiados por Contadora Envíos',
                      empresa.partner_id.message_ids[0].body)
        de_nuevo = self.env['dcasa.envio.por.pagar.ajustes'].with_user(self.gerencia).create({})
        self.assertEqual(de_nuevo.cuenta_id, self.cuenta, 'la pantalla abre con lo guardado')
        de_nuevo.write({'cuenta_id': False})
        de_nuevo.action_guardar()
        self.assertFalse(empresa.dcasa_envio_cuenta_pasivo_id, 'vacía: el envío vuelve a ser venta')

    def test_por_el_mcp_cambiarlos_es_sensible(self):
        Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
        respuesta = Herramientas.ejecutar('cambiar_ajustes_de_envios_por_pagar', {
            'cuenta': 'ZZ2198', 'chofer': 'Chofer Inventado', 'diario': self.diario.code}, canal='mcp')
        self.assertTrue(respuesta['requiere_confirmacion'], respuesta)
        self.assertIn('Ahora: cuenta: ZZ2198', respuesta['resumen'])
        self.assertFalse(self.env.company.dcasa_envio_cuenta_pasivo_id, 'nada antes de confirmar')
        self.assertTrue(Herramientas.confirmar(respuesta['accion_id'])['ok'])
        self.assertEqual(self.env.company.dcasa_envio_cuenta_pasivo_id, self.cuenta)
        self.assertEqual(self.env.company.dcasa_envio_chofer_id, self.chofer)
        vistos = Herramientas.ejecutar('ver_ajustes_de_envios_por_pagar')['datos']
        self.assertIn('ZZ2198', vistos['cuenta'])
        self.assertIn('no es venta', vistos['envio_en_la_factura'])
        mala = Herramientas.ejecutar('cambiar_ajustes_de_envios_por_pagar', {'cuenta': self.ingresos.code},
                                     canal='mcp')
        self.assertIn('no es una cuenta de pasivo', mala['error'])
        vaciar = Herramientas.ejecutar('cambiar_ajustes_de_envios_por_pagar', {'vaciar': True}, canal='mcp')
        self.assertIn('vuelve a facturarse como venta', vaciar['resumen'])
        self.assertTrue(Herramientas.confirmar(vaciar['accion_id'])['ok'])
        self.assertFalse(self.env.company.dcasa_envio_cuenta_pasivo_id)
        self.assertIn('vacía', Herramientas.ejecutar('ver_ajustes_de_envios_por_pagar')['datos']['cuenta'])


@tagged('post_install', '-at_install')
class TestProductosYEnviosAparte(PorPagarComun):
    """Los datos de las ventas y Brian (``reporte_del_dia``, también por el MCP) traen los productos y los envíos por
    separado (el Inicio no los muestra), y con la cuenta de los envíos puesta el Inicio sigue cuadrando con
    Contabilidad."""

    def tarjeta(self, dia):
        return self.env['dcasa.tablero'].with_user(self.gerencia).ventas_del_periodo('rango', str(dia), str(dia))

    def vender(self, con_cuenta):
        if con_cuenta:
            self.poner_ajustes()
        dia = fields.Date.context_today(self.env.user)
        antes = self.tarjeta(dia)
        _orden, factura = self.venta_facturada()
        self.assertEqual(factura.date, dia)
        return antes, self.tarjeta(dia)

    def assertSeparado(self, antes, despues):
        def cuanto(clave):
            return round(despues['actual'][clave] - antes['actual'][clave], 2)
        self.assertEqual((cuanto('sin_itbms'), cuanto('productos'), cuanto('envios')), (195.0, 150.0, 45.0),
                         'lo facturado es todo; lo vendido, el sofá; el envío, aparte')

        def diferencia(tarjeta):
            return (tarjeta['cuadre'] or {}).get('diferencia', 0.0)
        self.assertEqual(diferencia(despues), diferencia(antes), 'el envío no abre una diferencia con Contabilidad')

    def test_sin_la_cuenta_el_inicio_ya_separa_el_envio(self):
        self.assertSeparado(*self.vender(con_cuenta=False))

    def test_con_la_cuenta_separa_y_sigue_cuadrando_con_contabilidad(self):
        self.assertSeparado(*self.vender(con_cuenta=True))

    def test_brian_y_el_mcp_dicen_productos_y_envios(self):
        self.poner_ajustes()
        self.venta_facturada()
        respuesta = self.env['brian.herramientas'].with_user(self.gerencia).ejecutar('reporte_del_dia')
        self.assertTrue(respuesta['ok'], respuesta)
        hoy = respuesta['datos']['ventas_de_hoy']
        self.assertIn('45.00', hoy['envios_sin_itbms'])
        self.assertIn('150.00', hoy['productos_sin_itbms'])

    def test_una_venta_sin_envio_no_suma_envios(self):
        dia = fields.Date.context_today(self.env.user)
        antes = self.tarjeta(dia)
        self.venta_facturada(envio=None)
        despues = self.tarjeta(dia)
        self.assertEqual(round(despues['actual']['envios'] - antes['actual']['envios'], 2), 0.0)
        self.assertEqual(round(despues['actual']['productos'] - antes['actual']['productos'], 2), 150.0)

    def test_el_envio_gratis_no_suma_envios(self):
        self.poner_ajustes()
        self.hoy = date(2026, 11, 12)
        dia = fields.Date.context_today(self.env.user)
        antes = self.tarjeta(dia)
        self.venta_facturada(productos=((self.sofa, 1), (self.mesa, 1)))
        despues = self.tarjeta(dia)
        self.assertEqual(round(despues['actual']['envios'] - antes['actual']['envios'], 2), 0.0)
        self.assertEqual(round(despues['actual']['productos'] - antes['actual']['productos'], 2), 210.0)
