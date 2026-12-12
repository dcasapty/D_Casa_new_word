"""El envío no cuenta para la comisión del programa de vendedores desde la fecha que fija Gerencia (decisión del
dueño, 2026-12-12; de fábrica 2027-01-01). Con las reglas de PRUEBA de ``VENDEDORES_DE_PRUEBA`` (4 puntos por dólar
neto): una cama de 400 con 20 de envío da 1,680 puntos si se pagó antes de la fecha (base 420) y 1,600 desde ella
(base 400). Lo que ya está en el libro no se toca y una devolución sigue la regla de la venta que corrige.

Las cifras reales las decide Gerencia en Ajustes del programa de vendedores: aquí no se afirma ninguna."""
import itertools
from datetime import date

from odoo import Command
from odoo.tests import tagged

from .test_vendedores import VendedoresCommon

ANTES, DESDE, DESPUES = date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 5)
_clientes = itertools.count(1)


@tagged('post_install', '-at_install')
class TestVendedoresSinEnvio(VendedoresCommon):

    def setUp(self):
        super().setUp()
        # Sin el techo de costo por venta (otra regla): aquí se mira solo la base de la comisión.
        self.reglas['vendedores']['techos']['totalPorVentaPorcentajeDelNeto'] = 100
        self.flete = self.env.ref('dcasa_invoice.product_flete')
        self.Regla = self.env['dcasa.envio.regla']

    def con_envio(self, vendedor, cama, envio, fecha):
        """Factura (sin ITBMS) de una cama y un envío, con el código del vendedor, pagada el día ``fecha`` por un
        cliente nuevo."""
        numero = next(_clientes)
        cliente = self.env['res.partner'].create({
            'name': f'Cliente sin envío {numero}', 'phone': f'6300-{numero:04d}',
            'email': f'sin.envio.{numero}@example.com'})
        lineas = [Command.create({'product_id': self.producto.id, 'quantity': 1, 'price_unit': cama,
                                  'tax_ids': [Command.clear()]})]
        if envio:
            lineas.append(Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': envio,
                                          'tax_ids': [Command.clear()]}))
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cliente.id, 'invoice_date': fecha,
            'dcasa_vendedor_id': vendedor.id, 'invoice_line_ids': lineas})
        factura.action_post()
        self.pagar(factura)
        return factura

    def nota(self, factura, cama=None, envio=None, fecha=DESPUES):
        nota = factura._reverse_moves([{'invoice_date': fecha, 'date': fecha}])
        for linea in nota.invoice_line_ids:
            monto = envio if linea.product_id == self.flete else cama
            if monto is None:
                linea.unlink()
            else:
                linea.price_unit = monto
        nota.action_post()
        return nota

    def comision(self, factura, tipo='directa'):
        return factura.dcasa_vend_comision_ids.filtered(lambda c: c.tipo == tipo)

    def saldo(self, vendedor):
        vendedor.invalidate_recordset()
        return vendedor.dcasa_vend_saldo

    # --- Con la fecha de fábrica ---------------------------------------------------------------------------

    def test_antes_de_la_fecha_la_base_es_420_y_da_1680_puntos(self):
        factura = self.con_envio(self.ana, 400, 20, ANTES)
        comision = self.comision(factura)
        self.assertEqual((comision.neto_centavos, comision.envio_fuera_centavos, comision.puntos), (42000, 0, 1680))
        self.assertEqual(self.saldo(self.ana), 1680)

    def test_desde_la_fecha_la_base_es_400_y_da_1600_puntos(self):
        factura = self.con_envio(self.ana, 400, 20, DESDE)
        comision = self.comision(factura)
        self.assertEqual((comision.neto_centavos, comision.envio_fuera_centavos, comision.puntos), (40000, 2000, 1600))
        self.assertEqual(comision.resultado, 'pagada')
        self.assertEqual(self.saldo(self.ana), 1600)

    def test_el_patrocinio_tambien_se_calcula_sobre_la_base_sin_envio(self):
        factura = self.con_envio(self.juan, 400, 20, DESDE)
        self.assertEqual(self.comision(factura).puntos, 1600)
        patrocinio = self.comision(factura, 'patrocinio')
        self.assertEqual((patrocinio.neto_centavos, patrocinio.puntos), (40000, 160), '0.4 puntos por dólar de 400')
        antes = self.con_envio(self.juan, 400, 20, ANTES)
        self.assertEqual(self.comision(antes, 'patrocinio').puntos, 168, 'antes de la fecha: 0.4 por dólar de 420')

    def test_una_venta_sin_envio_no_cambia(self):
        factura = self.con_envio(self.ana, 400, 0, DESDE)
        comision = self.comision(factura)
        self.assertEqual((comision.neto_centavos, comision.envio_fuera_centavos, comision.puntos), (40000, 0, 1600))

    def test_una_factura_que_solo_cobra_envio_no_da_comision_desde_la_fecha(self):
        numero = next(_clientes)
        cliente = self.env['res.partner'].create({'name': f'Solo envío {numero}', 'phone': f'6310-{numero:04d}',
                                                  'email': f'solo.envio.{numero}@example.com'})
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cliente.id, 'invoice_date': DESDE,
            'dcasa_vendedor_id': self.ana.id, 'invoice_line_ids': [
                Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': 50.0,
                                'tax_ids': [Command.clear()]})]})
        factura.action_post()
        self.pagar(factura)
        self.assertFalse(factura.dcasa_vend_comision_ids)
        self.assertEqual(self.saldo(self.ana), 0)

    # --- Devoluciones --------------------------------------------------------------------------------------

    def test_devolver_un_mueble_despues_de_la_fecha_resta_en_proporcion_a_la_base_sin_envio(self):
        factura = self.con_envio(self.ana, 400, 20, DESDE)
        self.nota(factura, cama=100)                                  # devuelve 100 de 400
        self.assertEqual(self.saldo(self.ana), 1600 - 400)
        ajuste = self.env['dcasa.vend.movimiento'].search([('partner_id', '=', self.ana.id), ('tipo', '=', 'ajuste')])
        self.assertEqual(ajuste.puntos, -400)

    def test_devolver_solo_el_envio_no_baja_los_puntos_de_una_venta_que_no_lo_conto(self):
        factura = self.con_envio(self.ana, 400, 20, DESDE)
        self.nota(factura, envio=20)
        self.assertEqual(self.saldo(self.ana), 1600)
        self.assertFalse(self.env['dcasa.vend.movimiento'].search([
            ('partner_id', '=', self.ana.id), ('tipo', '=', 'ajuste')]))

    def test_devolver_todo_anula_la_comision_y_devuelve_los_puntos(self):
        factura = self.con_envio(self.ana, 400, 20, DESDE)
        self.nota(factura, cama=400, envio=20)
        self.assertTrue(all(c.anulada_en for c in factura.dcasa_vend_comision_ids))
        self.assertEqual(self.saldo(self.ana), 0)

    def test_una_venta_de_antes_de_la_fecha_devuelta_despues_resta_con_la_regla_de_antes(self):
        factura = self.con_envio(self.ana, 400, 20, ANTES)
        self.nota(factura, envio=20, fecha=DESPUES)                   # el envío SÍ contó: 20 de 420
        self.assertEqual(self.saldo(self.ana), 1680 - 80)

    # --- Lo acreditado no se recalcula y el interruptor ----------------------------------------------------

    def test_apagar_la_regla_despues_no_toca_lo_que_ya_esta_en_el_libro(self):
        factura = self.con_envio(self.ana, 400, 20, DESDE)
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2027, 1, 3), 'fecha_desde': False,
                           'motivo': 'prueba: se apaga el interruptor'})
        comision = self.comision(factura)
        self.assertEqual((comision.puntos, comision.neto_centavos, self.saldo(self.ana)), (1600, 40000, 1600))
        self.env['dcasa.vend.comision']._registrar_desde_factura(factura)
        self.assertEqual(self.saldo(self.ana), 1600, 'volver a mirar la factura no cambia nada')
        # Lo que se paga después de apagarla sí cuenta con envío, como hoy.
        posterior = self.con_envio(self.ana, 400, 20, DESPUES)
        self.assertEqual((self.comision(posterior).neto_centavos, self.comision(posterior).puntos), (42000, 1680))

    def test_con_la_fecha_vacia_el_envio_sigue_contando_como_siempre(self):
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2026, 12, 1), 'fecha_desde': False,
                           'motivo': 'prueba: apagado'})
        factura = self.con_envio(self.ana, 400, 20, DESPUES)
        self.assertEqual((self.comision(factura).neto_centavos, self.comision(factura).puntos), (42000, 1680))

    def test_nada_cambia_hoy_con_la_fecha_de_fabrica(self):
        """Hoy (diciembre de 2026) la regla de fábrica no está en vigor: todo da lo de siempre."""
        factura = self.factura(self.cliente, 400, vendedor=self.ana)          # pagada hoy, sin envío
        self.assertEqual(self.comision(factura).puntos, 1600)
        self.assertEqual(self.comision(factura).envio_fuera_centavos, 0)
