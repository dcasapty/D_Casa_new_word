"""Revisión de «el envío no es venta» (09e0cbb): lo que encontró la revisión independiente y su arreglo.

Las pruebas b1 a b7 son las de la revisión, tal cual (cada una afirma lo CORRECTO). Las demás cubren el resto de los
arreglos: la línea marcada (cambiar o vaciar la cuenta no deja nada varado, la nota de crédito lleva la marca), el
envío por pagar que aparece sin chofer ni diario y al publicar la factura, Telegram después del commit, el Inicio sin la
línea «Productos · Envíos», la venta por su número de registro, el chofer de la empresa del envío, las cuentas que no
sirven y dos personas que pagan a la vez. Datos inventados (los precios de juguete del fixture).
"""
from pathlib import Path
from unittest.mock import patch

from psycopg2 import errors as errores_pg

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.modules.module import get_module_path
from odoo.tests import tagged

from .test_por_pagar import PorPagarComun


@tagged('post_install', '-at_install')
class TestRevisionEnviosPorPagar(PorPagarComun):

    def confirmada_con_envio(self, producto):
        orden = self.orden((producto, 1))
        self.poner(orden, 'Costa Inventada')
        orden.action_confirm()
        return orden

    def otra_cuenta(self, codigo):
        return self.env['account.account'].create({
            'code': codigo, 'name': 'Envíos por pagar nueva (prueba)', 'account_type': 'liability_current'})

    def saldo_de(self, cuenta):
        lineas = self.env['account.move.line'].search([('account_id', '=', cuenta.id), ('parent_state', '=', 'posted')])
        return round(sum(lineas.mapped('balance')), 2)

    def envio_de(self, factura):
        return factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())

    # -- b1 a b7: las de la revisión ----------------------------------------------------------------------------

    def test_b1_factura_de_dos_ventas_no_paga_el_envio_dos_veces(self):
        """Caja selecciona dos ventas del mismo cliente y «Crear factura» (consolidada, la de fábrica): UNA factura
        con los dos envíos ($45 + $45). Cada venta debe quedar con SU envío ($45), no con los $90 de la factura."""
        self.poner_ajustes()
        orden1 = self.confirmada_con_envio(self.sofa)
        orden2 = self.confirmada_con_envio(self.mesa)
        factura = (orden1 | orden2)._create_invoices()
        self.assertEqual(len(factura), 1, 'una factura consolidada')
        factura.action_post()
        self.assertEqual(self.saldo_de_la_cuenta(), -90.0, 'se le deben $90 en total')
        self.despachar(orden1)
        self.despachar(orden2)
        r1, r2 = self.por_pagar(orden1), self.por_pagar(orden2)
        self.pagar_en_pantalla(r1, self.contadora)
        self.pagar_en_pantalla(r2, self.contadora)
        pagado = sum(self.facturas_de(self.chofer).mapped('amount_total'))
        self.assertEqual((r1.monto, r2.monto, pagado, self.saldo_de_la_cuenta()), (45.0, 45.0, 90.0, 0.0),
                         'cada venta paga solo su envío')

    def test_b2_cambiar_la_cuenta_no_deja_varado_lo_ya_despachado(self):
        """La contadora cambia la cuenta (de ZZ2198 a otra) con un envío ya despachado y sin pagar: los $45 ya están
        en la cuenta vieja; pagarlos debe poder hacerse (y saldar la cuenta vieja)."""
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        nueva = self.otra_cuenta('ZZ2196')
        self.env.company._dcasa_envio_por_pagar_poner(nueva, self.chofer, self.diario)
        self.pagar_en_pantalla(registro, self.contadora)
        self.assertEqual((registro.estado, self.saldo_de_la_cuenta()), ('pagado', 0.0))
        self.assertEqual(registro.factura_id.invoice_line_ids.account_id, self.cuenta, 'contra la cuenta vieja')
        self.assertEqual(self.saldo_de(nueva), 0.0, 'la nueva no se toca')

    def test_b3_cambiar_la_cuenta_no_abre_una_diferencia_en_el_inicio(self):
        dia = fields.Date.context_today(self.env.user)

        def diferencia():
            tarjeta = self.env['dcasa.tablero'].with_user(self.gerencia).ventas_del_periodo('rango', str(dia),
                                                                                             str(dia))
            return (tarjeta['cuadre'] or {}).get('diferencia', 0.0)
        antes = diferencia()
        self.poner_ajustes()
        self.venta_facturada()
        self.assertEqual(diferencia(), antes)
        nueva = self.otra_cuenta('ZZ2195')
        self.env.company._dcasa_envio_por_pagar_poner(nueva, self.chofer, self.diario)
        self.assertEqual(diferencia(), antes, 'la factura de hoy no cambió: el cuadre tampoco')
        self.poner_ajustes(cuenta=False)
        self.assertEqual(diferencia(), antes, 'ni al vaciar la cuenta')

    def test_b4_lo_despachado_con_los_ajustes_a_medias_aparece_al_completarlos(self):
        """Con la cuenta puesta pero sin chofer ni diario, el envío ya va al pasivo. Al completar los ajustes, la lista
        «Envíos por pagar» debe mostrar lo que se le debe (la cuenta tiene $45)."""
        self.env.company._dcasa_envio_por_pagar_poner(self.cuenta, self.env['res.partner'],
                                                      self.env['account.journal'])
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        self.poner_ajustes()
        self.assertEqual(self.saldo_de_la_cuenta(), -45.0)
        self.assertEqual(self.por_pagar(orden).monto, 45.0, 'lo que dice el balance sale en la lista')

    def test_b5_anticipo_antes_y_factura_final_despues_del_despacho(self):
        """Anticipo de Odoo (50 %) publicado, Bodega despacha, luego la factura final (que descuenta el anticipo). El
        pasivo queda en $45 (ni doble ni negativo) y la lista debe mostrar lo que se le debe al chofer."""
        self.poner_ajustes()
        orden = self.confirmada_con_envio(self.sofa)
        anticipo = self.env['sale.advance.payment.inv'].with_context(
            active_model='sale.order', active_ids=orden.ids).create({
                'advance_payment_method': 'percentage', 'amount': 50})._create_invoices(orden)
        anticipo.action_post()
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0, 'el anticipo no toca la cuenta de los envíos')
        self.despachar(orden)
        final = orden._create_invoices(final=True)
        final.action_post()
        self.assertEqual(self.saldo_de_la_cuenta(), -45.0, 'la final lleva el envío una sola vez')
        self.assertEqual(self.por_pagar(orden).monto, 45.0, 'lo que dice el balance sale en la lista')

    def test_b7_actualizar_impuestos_y_cuentas_en_el_borrador_no_devuelve_el_envio_a_ventas(self):
        self.poner_ajustes()
        orden = self.confirmada_con_envio(self.sofa)
        factura = orden._create_invoices()
        envio = factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())
        self.assertEqual(envio.account_id, self.cuenta)
        factura.action_update_fpos_values()   # el botón «Actualizar impuestos y cuentas» del borrador
        self.assertEqual(envio.account_id, self.cuenta, 'el envío sigue en el pasivo')

    def test_b6_factura_de_dos_ventas_donde_solo_una_lleva_envio(self):
        """Factura consolidada de una venta con envío ($45) y otra sin envío: la venta SIN envío no debe quedar con
        nada por pagar."""
        self.poner_ajustes()
        con_envio = self.confirmada_con_envio(self.sofa)
        sin_envio = self.orden((self.mesa, 1))
        sin_envio.action_confirm()
        factura = (con_envio | sin_envio)._create_invoices()
        self.assertEqual(len(factura), 1)
        factura.action_post()
        self.despachar(sin_envio)
        self.assertFalse(self.por_pagar(sin_envio), 'la venta sin envío no le debe nada al chofer')

    # -- La línea marcada ---------------------------------------------------------------------------------------

    def test_la_linea_queda_marcada_y_la_nota_de_credito_lleva_la_marca_y_la_cuenta_vieja(self):
        self.poner_ajustes()
        _orden, factura = self.venta_facturada()
        envio = self.envio_de(factura)
        self.assertTrue(envio.dcasa_envio_por_pagar)
        self.assertFalse((factura.invoice_line_ids - envio).filtered('dcasa_envio_por_pagar'), 'el sofá no')
        self.env.company._dcasa_envio_por_pagar_poner(self.otra_cuenta('ZZ2194'), self.chofer, self.diario)
        nota = self.nota_de_credito(factura)   # «Revertir»
        envio_nota = self.envio_de(nota)
        self.assertEqual((envio_nota.account_id, envio_nota.dcasa_envio_por_pagar), (self.cuenta, True))
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0, 'la nota devuelve el envío por la misma cuenta')

    def test_vaciar_la_cuenta_no_deja_varado_lo_ya_facturado(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.poner_ajustes(cuenta=False)
        self.despachar(orden)
        registro = self.por_pagar(orden)
        self.assertEqual(registro.monto, 45.0, 'se le sigue debiendo al chofer')
        self.pagar_en_pantalla(registro, self.contadora)
        self.assertEqual((registro.estado, self.saldo_de_la_cuenta()), ('pagado', 0.0))

    def test_en_el_borrador_la_marca_sigue_a_la_cuenta(self):
        """Otro producto en el borrador (o el mismo, que vuelve a calcular la cuenta) no saca el envío del pasivo;
        con la cuenta vaciada, «Actualizar impuestos y cuentas» lo devuelve a ventas y le quita la marca."""
        self.poner_ajustes()
        orden = self.confirmada_con_envio(self.sofa)
        factura = orden._create_invoices()
        envio = self.envio_de(factura)
        factura.write({'invoice_line_ids': [Command.update(envio.id, {'product_id': envio.product_id.id})]})
        self.assertEqual((envio.account_id, envio.dcasa_envio_por_pagar), (self.cuenta, True))
        self.poner_ajustes(cuenta=False)
        factura.action_update_fpos_values()
        self.assertEqual(envio.account_id.account_type, 'income')
        self.assertFalse(envio.dcasa_envio_por_pagar, 'la marca sigue a la cuenta')
        factura.action_post()
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden))

    # -- Cuándo aparece el envío por pagar ----------------------------------------------------------------------

    def test_sin_chofer_ni_diario_aparece_y_pagar_dice_que_falta(self):
        self.vincular(self.contadora, '5554201')
        self.env.company._dcasa_envio_por_pagar_poner(self.cuenta, self.env['res.partner'],
                                                      self.env['account.journal'])
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        self.assertEqual((registro.estado, registro.monto), ('por_pagar', 45.0))
        self.assertFalse(self.avisos_a('5554201'), 'sin chofer ni diario no hay tarjeta que permitir')
        respuesta = self.env['brian.herramientas'].with_user(self.contadora).ejecutar(
            'pagar_envio_al_chofer', {'entrega': orden.name}, canal='mcp')
        self.assertFalse(respuesta.get('requiere_confirmacion'), respuesta)
        self.assertIn('Para pagarle al chofer falta: el chofer de siempre', respuesta['error'])
        self.assertIn('el diario con que se le paga', respuesta['error'])
        ventana = self.env['dcasa.envio.por.pagar.pago'].with_user(self.contadora).create({
            'registro_id': registro.id, 'chofer_id': self.chofer.id})
        with self.assertRaisesRegex(UserError, 'falta: el diario con que se le paga'):
            ventana.action_pagar()
        self.assertFalse(self.facturas_de(self.chofer))
        vistos = self.env['brian.herramientas'].with_user(self.contadora).ejecutar(
            'ver_ajustes_de_envios_por_pagar')['datos']
        self.assertIn('se prepara igual', vistos['pago_al_despachar'])

    def test_al_publicar_la_factura_despues_del_despacho_aparece_y_avisa(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554211')
        orden = self.confirmada_con_envio(self.sofa)
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden), 'sin factura no hay nada que pagar')
        factura = orden._create_invoices()
        factura.action_post()
        self.assertEqual(self.por_pagar(orden).monto, 45.0)
        self.assertEqual(len(self.avisos_a('5554211')), 1)

    def test_un_error_al_prepararlo_nunca_tumba_la_factura(self):
        self.poner_ajustes()
        orden = self.confirmada_con_envio(self.sofa)
        self.despachar(orden)
        factura = orden._create_invoices()
        with patch.object(type(self.env['dcasa.envio.por.pagar']), '_preparar_de_la_venta',
                          side_effect=RuntimeError('falla de prueba')):
            factura.action_post()
        self.assertEqual(factura.state, 'posted')
        self.assertFalse(self.por_pagar(orden))

    # -- Telegram después del commit ----------------------------------------------------------------------------

    def test_el_aviso_de_telegram_sale_despues_del_commit(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554221')
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        self.assertFalse(self.enviar.called, 'nada sale a Telegram dentro de la validación de la entrega')
        accion = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        self.assertEqual(accion.estado, 'por_confirmar', 'la tarjeta ya está lista')
        self.entregar_avisos()
        (aviso,) = self.avisos_a('5554221')
        self.assertEqual(aviso.kwargs['botones'], self.Enlace._botones(accion.id))

    # -- El Inicio --------------------------------------------------------------------------------------------

    def test_el_inicio_ya_no_muestra_productos_y_envios(self):
        """«Preferiblemente no en el dashboard» (la dueña): la línea se quitó; Brian sí los dice (reporte_del_dia)."""
        raiz = Path(get_module_path('dcasa_interfaz')) / 'static' / 'src'
        for archivo in ('xml/inicio.xml', 'scss/interfaz.scss'):
            self.assertNotIn('o_dcasa_productos_envios', (raiz / archivo).read_text(encoding='utf-8'), archivo)

    # -- Detalles --------------------------------------------------------------------------------------------

    def test_brian_busca_la_venta_por_su_numero_de_registro_y_en_sus_empresas(self):
        self.poner_ajustes()
        self.vincular(self.contadora, '5554231')
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        accion = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        self.assertIn(f'#{orden.id}', accion.argumentos, 'el aviso nombra la venta por su número de registro')
        otra = self.env['res.company'].create({'name': 'Otra Empresa Inventada'})
        ajena = self.env['sale.order'].create({'partner_id': self.cliente.id, 'company_id': otra.id})
        Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
        respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': f'#{ajena.id}'}, canal='mcp')
        self.assertIn('No encontré', respuesta['error'], 'una venta de otra empresa no se encuentra')
        respuesta = Herramientas.ejecutar('pagar_envio_al_chofer', {'entrega': f'#{orden.id}'}, canal='mcp')
        self.assertTrue(respuesta['requiere_confirmacion'], respuesta)
        self.assertIn(f'el envío de {orden.name}', respuesta['resumen'])
        self.assertIn('contra la cuenta ZZ2198', respuesta['resumen'])

    def test_el_chofer_de_siempre_sale_de_la_empresa_del_envio(self):
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        otra = self.env['res.company'].create({'name': 'Otra Empresa Inventada'})
        self.contadora.write({'company_ids': [Command.link(otra.id)], 'company_id': otra.id})
        self.assertEqual(self.contadora.company_id, otra, 'la contadora está en la otra empresa')
        self.pagar_en_pantalla(registro, self.contadora)   # revisa que sale el chofer de siempre de D'CASA
        self.assertEqual((registro.estado, registro.chofer_id), ('pagado', self.chofer))

    def test_la_cuenta_no_puede_ser_la_de_un_impuesto_ni_la_de_anticipos(self):
        de_impuesto = self.otra_cuenta('ZZ2193')
        reparto = [Command.create({'repartition_type': 'base'}),
                   Command.create({'repartition_type': 'tax', 'account_id': de_impuesto.id})]
        self.env['account.tax'].create({
            'name': 'Impuesto inventado de prueba', 'amount': 1.0, 'type_tax_use': 'sale',
            'invoice_repartition_line_ids': reparto, 'refund_repartition_line_ids': reparto})
        # assertRaises (no assertRaisesRegex) deshace lo escrito: la empresa se queda sin la cuenta.
        with self.assertRaises(ValidationError) as error:
            self.env.company._dcasa_envio_por_pagar_poner(de_impuesto, self.chofer, self.diario)
        self.assertIn('la de un impuesto', str(error.exception))
        de_anticipos = self.otra_cuenta('ZZ2192')
        self.env.company.downpayment_account_id = de_anticipos
        with self.assertRaises(ValidationError) as error:
            self.env.company._dcasa_envio_por_pagar_poner(de_anticipos, self.chofer, self.diario)
        self.assertIn('anticipos de clientes', str(error.exception))
        Herramientas = self.env['brian.herramientas'].with_user(self.contadora)
        for cuenta, error in ((de_impuesto, 'la de un impuesto'), (de_anticipos, 'anticipos de clientes')):
            respuesta = Herramientas.ejecutar('cambiar_ajustes_de_envios_por_pagar', {'cuenta': cuenta.code},
                                              canal='mcp')
            self.assertFalse(respuesta.get('requiere_confirmacion'), respuesta)
            self.assertIn(error, respuesta['error'])
        self.assertFalse(self.env.company.dcasa_envio_cuenta_pasivo_id)

    def test_si_dos_pagan_a_la_vez_a_la_segunda_le_dice_que_ya_se_pago(self):
        """La primera persona tiene la fila bloqueada (o ya la pagó después de que empezó esta transacción): a la
        segunda, «ya se pagó», no «Ocurrió un error inesperado», y no se hace otro pago."""
        self.poner_ajustes()
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        cursor = self.env.cr
        original = cursor.execute

        def execute(consulta, *args, **kwargs):
            if 'NOWAIT' in str(consulta):
                raise errores_pg.LockNotAvailable('could not obtain lock on row in relation "dcasa_envio_por_pagar"')
            return original(consulta, *args, **kwargs)
        with patch.object(cursor, 'execute', execute):
            accion = self.pagar_en_pantalla(registro, self.contadora)
        self.assertEqual(accion['params']['type'], 'warning')
        self.assertIn('ya se pagó o lo está pagando otra persona', accion['params']['message'])
        self.assertEqual(registro.estado, 'por_pagar')
        self.assertFalse(self.facturas_de(self.chofer), 'no se hizo otro pago')
