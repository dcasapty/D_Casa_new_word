"""Segunda revisión de los envíos por pagar (b8367c4): las devoluciones siguen a su factura, «Duplicar» no copia la
deuda con el chofer y Telegram dice que otra persona lo está pagando.

Las pruebas c1 y c2 son las de la revisión, tal cual (cada una afirma lo CORRECTO). Datos inventados (los precios de
juguete del fixture).
"""
from unittest.mock import patch

from psycopg2 import errors as errores_pg

from odoo import Command
from odoo.tests import tagged

from .test_por_pagar import PorPagarComun


@tagged('post_install', '-at_install')
class TestDevolucionesEnviosPorPagar(PorPagarComun):

    def envio_de(self, factura):
        return factura.invoice_line_ids.filtered(lambda ln: ln.sale_line_ids._dcasa_es_envio())

    def renglon_de_envio(self, orden):
        return orden.order_line.filtered(lambda ln: ln._dcasa_es_envio())

    def nota_desde_la_venta(self, orden, factura):
        """Una nota de crédito del envío hecha desde la venta, sin enlace con la factura (sin «Revertir»)."""
        renglon = self.renglon_de_envio(orden)
        # El enlace con la venta lo pone el sistema al facturar: la prueba usa su llave (como Odoo al hacer la nota).
        return self.env['account.move.line']._dcasa_con_enlace_de_pedido().env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': orden.partner_id.id, 'invoice_date': factura.invoice_date,
            'invoice_line_ids': [Command.create({
                'product_id': renglon.product_id.id, 'quantity': 1, 'price_unit': renglon.price_unit,
                'sale_line_ids': [Command.set(renglon.ids)]})]})

    def otra_cuenta(self):
        return self.env['account.account'].create({
            'code': 'ZZ2197', 'name': 'Envíos por pagar nueva (prueba)', 'account_type': 'liability_current'})

    # -- las de la revisión, tal cual ----------------------------------------------------------------------------

    def test_c1_nota_de_una_factura_de_antes_no_debita_el_pasivo(self):
        """Factura de ANTES de poner la cuenta (envío en ventas). Ya con la cuenta puesta, su nota de crédito en
        borrador pasa por «Actualizar impuestos y cuentas»: la nota debe devolver el envío por ventas (donde fue), no
        debitar la cuenta de los envíos por pagar (quedaría en negativo sin que nadie le deba nada al chofer)."""
        orden, factura = self.venta_facturada()
        self.assertEqual(self.envio_de(factura).account_id.account_type, 'income')
        self.poner_ajustes()
        nota = factura._reverse_moves([{'invoice_date': factura.invoice_date, 'ref': 'Devolución de prueba'}])
        nota.action_update_fpos_values()
        nota.action_post()
        self.assertEqual(self.envio_de(nota).account_id.account_type, 'income', 'la nota sigue a su factura')
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0, 'nadie le debe nada al chofer por esta venta')

    def test_c2_duplicar_una_factura_no_deja_pasivo_sin_envio_por_pagar(self):
        """«Duplicar» una factura publicada con envío al pasivo: la copia pierde el enlace con la venta pero conserva la
        cuenta y la marca. Publicada, acredita $45 más a la cuenta de los envíos y ninguna venta lo ve."""
        self.poner_ajustes()
        orden, factura = self.venta_facturada(cobrar=False)
        copia = factura.copy()
        copia.action_post()
        self.despachar(orden)
        self.assertEqual(-self.saldo_de_la_cuenta(), self.por_pagar(orden).monto,
                         'lo que dice la cuenta es lo que la lista dice que se debe')

    # -- los arreglos ----------------------------------------------------------------------------------------------

    def test_la_copia_vuelve_a_ventas_sin_marca_y_revertir_sigue_marcado(self):
        self.poner_ajustes()
        _orden, factura = self.venta_facturada(cobrar=False)
        original = factura.invoice_line_ids.filtered('dcasa_envio_por_pagar')
        self.assertEqual(original.account_id, self.cuenta)
        copia = factura.copy()
        linea = copia.invoice_line_ids.filtered(lambda ln: ln.product_id == original.product_id)
        self.assertEqual((linea.account_id.account_type, linea.dcasa_envio_por_pagar), ('income', False))
        nota = factura._reverse_moves([{'invoice_date': factura.invoice_date}])
        self.assertEqual((self.envio_de(nota).account_id, self.envio_de(nota).dcasa_envio_por_pagar),
                         (self.cuenta, True), '«Revertir» sí sigue a su factura')

    def test_la_nota_revertida_sigue_a_su_factura_aunque_la_cuenta_cambie_o_se_vacie(self):
        """Envío al pasivo; después la cuenta se cambia o se vacía y la nota pasa por «Actualizar impuestos y
        cuentas»: devuelve el envío a la cuenta donde quedó, marcado."""
        self.poner_ajustes()
        orden, factura = self.venta_facturada()
        for cuenta_nueva in (self.otra_cuenta(), self.env['account.account']):
            self.env.company._dcasa_envio_por_pagar_poner(cuenta_nueva, self.chofer, self.diario)
            nota = factura._reverse_moves([{'invoice_date': factura.invoice_date}])
            nota.action_update_fpos_values()
            self.assertEqual((self.envio_de(nota).account_id, self.envio_de(nota).dcasa_envio_por_pagar),
                             (self.cuenta, True))
            nota.button_cancel()
        nota = self.nota_de_credito(factura)
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0)
        self.despachar(orden)
        self.assertFalse(self.por_pagar(orden), 'devuelto todo, no se le debe nada al chofer')
        self.assertEqual(nota.state, 'posted')

    def test_la_nota_desde_la_venta_sin_enlace_sigue_a_lo_ya_facturado(self):
        """Una devolución hecha desde la venta (sin «Revertir»): la de una factura de antes de la cuenta vuelve por
        ventas; la de una factura con el envío al pasivo vuelve al pasivo aunque la cuenta ya esté vacía. Igual la
        línea que la venta prepara con cantidad negativa."""
        orden, factura = self.venta_facturada()
        self.poner_ajustes()
        renglon = self.renglon_de_envio(orden)
        valores = renglon._prepare_invoice_line(quantity=-1)
        self.assertNotEqual(valores.get('account_id'), self.cuenta.id)
        self.assertFalse(valores.get('dcasa_envio_por_pagar'))
        nota = self.nota_desde_la_venta(orden, factura)
        nota.action_update_fpos_values()
        self.assertEqual((nota.invoice_line_ids.account_id.account_type, nota.invoice_line_ids.dcasa_envio_por_pagar),
                         ('income', False))
        self.assertEqual(renglon._prepare_invoice_line(quantity=1).get('account_id'), self.cuenta.id,
                         'lo que se factura nuevo sí va a la cuenta')

        orden2, factura2 = self.venta_facturada()
        self.poner_ajustes(cuenta=False)
        renglon2 = self.renglon_de_envio(orden2)
        valores = renglon2._prepare_invoice_line(quantity=-1)
        self.assertEqual((valores.get('account_id'), valores.get('dcasa_envio_por_pagar')), (self.cuenta.id, True))
        nota2 = self.nota_desde_la_venta(orden2, factura2)
        nota2.action_update_fpos_values()
        self.assertEqual((nota2.invoice_line_ids.account_id, nota2.invoice_line_ids.dcasa_envio_por_pagar),
                         (self.cuenta, True))
        nota2.action_post()
        self.assertEqual(self.saldo_de_la_cuenta(), 0.0, 'lo que entró a la cuenta es lo que salió')

    def test_en_telegram_si_otra_persona_lo_esta_pagando_lo_dice(self):
        """«Permitir» en la tarjeta mientras otra persona tiene la fila bloqueada: no paga y dice por qué (antes
        contestaba «Listo, hecho.»)."""
        self.poner_ajustes()
        self.vincular(self.contadora, '5554001')
        orden, _factura = self.venta_facturada()
        self.despachar(orden)
        registro = self.por_pagar(orden)
        accion = self.env['brian.accion'].search([('herramienta', '=', 'pagar_envio_al_chofer')])
        cursor = self.env.cr
        original = cursor.execute

        def execute(consulta, *args, **kwargs):
            if 'NOWAIT' in str(consulta):
                raise errores_pg.LockNotAvailable('could not obtain lock on row in relation "dcasa_envio_por_pagar"')
            return original(consulta, *args, **kwargs)
        self.entregar_avisos()
        with patch.object(cursor, 'execute', execute):
            self.pulsar(f'brian:c:{accion.id}', '5554001')
        respuesta = self.avisos_a('5554001')[-1].args[1]
        self.assertIn('lo está pagando otra persona', respuesta)
        self.assertNotIn('Listo, hecho', respuesta)
        self.assertEqual(registro.estado, 'por_pagar')
        self.assertFalse(self.facturas_de(self.chofer), 'no se hizo otro pago')
