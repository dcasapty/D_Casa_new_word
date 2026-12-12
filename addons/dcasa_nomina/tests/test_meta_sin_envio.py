"""El envío no cuenta para la meta (decisión del dueño, 2026-12-12), con las cifras de fábrica del bono: meta de 30,000
al mes (sin ITBMS) y 1 % de todo lo cobrado. La fecha de fábrica es 2027-01-01: lo que se pagó antes cuenta COMO SIEMPRE
(con el envío) y lo que se paga desde esa fecha cuenta sin él. Una venta de 29,990 con 20 de envío llega a la meta
antes de la fecha (30,010) y no llega desde ella (29,990).

Las fechas de las ventas son días de diciembre de 2026 y de enero de 2027: la meta de fábrica rige desde octubre de
2026."""
from datetime import date

from odoo import Command
from odoo.tests import new_test_user, tagged

from .common import NominaCommon

DICIEMBRE, ENERO, FEBRERO = date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)


@tagged('post_install', '-at_install')
class TestMetaSinEnvio(NominaCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ventas = cls.env['hr.department'].create({
            'name': 'Ventas prueba sin envío', 'dcasa_meta_ventas': True, 'company_id': cls.company.id})
        cls.u_vera = new_test_user(cls.env, login='meta_envio_vera', name='Vera Meta Envío',
                                   groups='base.group_user,dcasa_base.group_vendedora')
        cls.vera = cls._empleado('Vera Meta Envío', 1200, '2025-01-01', department_id=cls.ventas.id,
                                 user_id=cls.u_vera.id)
        cls.cliente = cls.env['res.partner'].create({'name': 'Cliente meta sin envío', 'phone': '+507 6555-0301'})
        cls.flete = cls.env.ref('dcasa_invoice.product_flete')
        cls.mueble = cls.env['product.product'].create({
            'name': 'CAMA META SIN ENVÍO', 'type': 'consu', 'list_price': 400.0})
        cls.Bono = cls.env['dcasa.nomina.meta.bono']
        cls.Regla = cls.env['dcasa.envio.regla']

    def factura(self, productos, envio, fecha, pagar_en=None, abono=None):
        """``productos`` y ``envio`` sin ITBMS; ``pagar_en``: el día del pago que la completa (o solo ``abono``)."""
        lineas = [Command.create({'product_id': self.mueble.id, 'quantity': 1, 'price_unit': productos,
                                  'tax_ids': [Command.clear()]})]
        if envio:
            lineas.append(Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': envio,
                                          'tax_ids': [Command.clear()]}))
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': fecha,
            'invoice_user_id': self.u_vera.id, 'invoice_line_ids': lineas})
        factura.action_post()
        if pagar_en:
            self.pagar(factura, pagar_en, abono)
        return factura

    def pagar(self, factura, fecha, monto=None):
        valores = {'payment_date': fecha}
        if monto:
            valores['amount'] = monto
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create(valores)._create_payments()

    def bono(self, mes):
        return self.Bono._calcular(self.vera, mes, self.company)

    # --- Con la fecha de fábrica ---------------------------------------------------------------------------

    def test_antes_de_la_fecha_el_envio_cuenta_como_hoy_y_desde_la_fecha_ya_no(self):
        self.factura(29990, 20, '2026-12-20', pagar_en='2026-12-21')
        diciembre = self.bono(DICIEMBRE)
        self.assertEqual(diciembre.cobrado, 30010.0, 'hoy: 29,990 + 20 de envío cuentan completos')
        self.assertTrue(diciembre.cumplio, 'y llega a la meta de 30,000')
        self.assertEqual((diciembre.monto, diciembre.envio_fuera), (300.10, 0.0))
        self.factura(29990, 20, '2027-01-04', pagar_en='2027-01-05')
        enero = self.bono(ENERO)
        self.assertEqual(enero.cobrado, 29990.0, 'desde la fecha: solo cuentan los 29,990')
        self.assertFalse(enero.cumplio, 'sin el envío ya no llega a la meta')
        self.assertEqual((enero.monto, enero.envio_fuera), (0.0, 20.0))

    def test_el_dia_de_la_fecha_ya_cuenta_sin_envio_y_el_dia_anterior_con_envio(self):
        self.factura(10000, 20, '2026-12-30', pagar_en='2026-12-31')
        self.factura(10000, 20, '2026-12-30', pagar_en='2027-01-01')
        self.assertEqual(self.bono(DICIEMBRE).cobrado, 10020.0)
        self.assertEqual(self.bono(ENERO).cobrado, 10000.0)

    def test_una_venta_sin_envio_no_cambia_antes_ni_despues(self):
        self.factura(1234.56, 0, '2026-12-20', pagar_en='2026-12-21')
        self.factura(1234.56, 0, '2027-01-20', pagar_en='2027-01-21')
        self.assertEqual((self.bono(DICIEMBRE).cobrado, self.bono(DICIEMBRE).envio_fuera), (1234.56, 0.0))
        self.assertEqual((self.bono(ENERO).cobrado, self.bono(ENERO).envio_fuera), (1234.56, 0.0))

    def test_un_pago_parcial_cuenta_el_dia_que_se_completa_la_venta(self):
        """Un abono no cuenta nada; cuando se completa el pago cuenta la venta entera, con la regla de ESE día."""
        factura = self.factura(500, 20, '2026-12-28', pagar_en='2026-12-29', abono=210.0)
        self.assertEqual(self.bono(DICIEMBRE).cobrado, 0.0, 'el abono solo no cuenta')
        self.pagar(factura, '2027-01-03')                      # se completa ya con la regla encendida
        self.assertEqual(self.bono(DICIEMBRE).cobrado, 0.0)
        enero = self.bono(ENERO)
        self.assertEqual((enero.cobrado, enero.envio_fuera), (500.0, 20.0), 'cuenta en enero, y sin el envío')

    def test_el_itbms_no_cuenta_ni_con_envio_ni_sin_envio(self):
        itbms = self.company.account_sale_tax_id
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': '2027-01-10',
            'invoice_user_id': self.u_vera.id, 'invoice_line_ids': [
                Command.create({'product_id': self.mueble.id, 'quantity': 1, 'price_unit': 400.0,
                                'tax_ids': [Command.set(itbms.ids)]}),
                Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': 20.0,
                                'tax_ids': [Command.set(itbms.ids)]})]})
        factura.action_post()
        self.pagar(factura, '2027-01-11')
        self.assertEqual(self.bono(ENERO).cobrado, 400.0, 'sin ITBMS y sin el envío de 20')

    # --- Devoluciones --------------------------------------------------------------------------------------

    def test_la_nota_de_credito_sigue_la_regla_de_la_venta_que_corrige(self):
        # Venta de diciembre (con envío: 420) devuelta por completo en enero: resta 420, no 400.
        vieja = self.factura(400, 20, '2026-12-20', pagar_en='2026-12-21')
        nota = vieja._reverse_moves([{'date': '2027-01-10', 'invoice_date': '2027-01-10'}])
        nota.action_post()
        self.assertEqual(self.bono(DICIEMBRE).cobrado, 420.0)
        self.assertEqual(self.bono(ENERO).cobrado, -420.0, 'la nota resta lo mismo que contó la venta: queda en cero')
        # Venta de enero (sin envío: 400) devuelta por completo: resta 400, no 420.
        nueva = self.factura(400, 20, '2027-01-12', pagar_en='2027-01-13')
        devolucion = nueva._reverse_moves([{'date': '2027-01-20', 'invoice_date': '2027-01-20'}])
        devolucion.action_post()
        self.assertEqual(self.bono(ENERO).cobrado, -420.0 + 400.0 - 400.0)

    def test_devolver_solo_el_envio_no_cambia_la_meta_cuando_el_envio_ya_no_cuenta(self):
        factura = self.factura(400, 20, '2027-01-12', pagar_en='2027-01-13')
        nota = factura._reverse_moves([{'date': '2027-01-20', 'invoice_date': '2027-01-20'}])
        nota.invoice_line_ids.filtered(lambda ln: ln.product_id == self.mueble).unlink()
        nota.action_post()
        self.assertEqual(nota.amount_untaxed_signed, -20.0)
        self.assertEqual(self.bono(ENERO).cobrado, 400.0, 'el envío devuelto nunca contó: no resta')

    def test_devolucion_parcial_de_un_mueble_resta_el_mueble_y_nada_del_envio(self):
        factura = self.factura(400, 20, '2027-01-12', pagar_en='2027-01-13')
        nota = factura._reverse_moves([{'date': '2027-01-20', 'invoice_date': '2027-01-20'}])
        nota.invoice_line_ids.filtered(lambda ln: ln.product_id == self.flete).unlink()
        nota.invoice_line_ids.price_unit = 150.0
        nota.action_post()
        self.assertEqual(self.bono(ENERO).cobrado, 250.0)

    # --- El mes que cruza la fecha -------------------------------------------------------------------------

    def test_un_mes_que_cruza_la_fecha_suma_lo_de_antes_con_envio_y_lo_de_despues_sin_envio(self):
        # La fecha cae a mitad de un mes de prueba lejano: lo cobrado hasta el 15 cuenta con envío, desde el 16 sin él.
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2029, 12, 1),
                           'fecha_desde': date(2030, 3, 16), 'motivo': 'prueba: la fecha cae a mitad de mes'})
        self.env['dcasa.nomina.meta.regla'].create({
            'company_id': self.company.id, 'fecha_desde': '2030-01-01', 'meta_mensual': 1000, 'porcentaje': 1})
        self.factura(600, 20, '2030-03-10', pagar_en='2030-03-15')
        self.factura(600, 20, '2030-03-10', pagar_en='2030-03-16')
        marzo = self.bono(date(2030, 3, 1))
        self.assertEqual(marzo.cobrado, 620.0 + 600.0)
        self.assertEqual(marzo.envio_fuera, 20.0)
        self.assertTrue(marzo.cumplio)

    # --- El interruptor ------------------------------------------------------------------------------------

    def test_con_la_fecha_vacia_el_envio_sigue_contando_como_siempre(self):
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2026, 12, 1), 'fecha_desde': False,
                           'motivo': 'prueba: apagado'})
        self.factura(29990, 20, '2027-01-04', pagar_en='2027-01-05')
        enero = self.bono(ENERO)
        self.assertEqual((enero.cobrado, enero.envio_fuera, enero.cumplio), (30010.0, 0.0, True))

    def test_apagarlo_despues_no_mueve_lo_que_ya_se_cobro_sin_envio(self):
        self.factura(1000, 20, '2027-01-04', pagar_en='2027-01-05')
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2027, 2, 1), 'fecha_desde': False,
                           'motivo': 'prueba: se apaga en febrero'})
        self.factura(1000, 20, '2027-02-04', pagar_en='2027-02-05')
        self.assertEqual(self.bono(ENERO).cobrado, 1000.0, 'enero ya se contó sin envío: no se mueve')
        self.assertEqual(self.bono(FEBRERO).cobrado, 1020.0, 'desde que rige el apagado el envío vuelve a contar')

    def test_un_bono_que_ya_esta_en_planilla_no_se_recalcula(self):
        self.env['dcasa.nomina.meta.regla'].create({
            'company_id': self.company.id, 'fecha_desde': '2030-01-01', 'meta_mensual': 1000, 'porcentaje': 1})
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2029, 12, 1),
                           'fecha_desde': date(2030, 3, 1), 'motivo': 'prueba: el envío no cuenta en marzo'})
        self.factura(1010, 20, '2030-03-05', pagar_en='2030-03-06')
        marzo = date(2030, 3, 1)
        bono = self.bono(marzo)
        self.assertEqual((bono.cobrado, bono.monto), (1010.0, 10.10))
        planilla = self._planilla(date(2030, 4, 1), date(2030, 4, 15))
        planilla.action_calcular()
        self.assertEqual(bono.estado, 'en_planilla')
        # Aunque alguien apagara después la regla con una fecha que cubre marzo, lo que ya está en planilla no se mueve.
        self.Regla.create({'company_id': self.company.id, 'rige_desde': date(2029, 12, 2), 'fecha_desde': False,
                           'motivo': 'prueba: un apagado que llega tarde'})
        self.assertEqual(self.bono(marzo).monto, 10.10, 'lo que ya está en una planilla no cambia')
        self.assertEqual(self.bono(marzo).cobrado, 1010.0)

    # --- Lo que ve la vendedora ----------------------------------------------------------------------------

    def test_el_avance_del_inicio_usa_la_misma_base_sin_envio(self):
        self.factura(15000, 20, '2027-01-04', pagar_en='2027-01-05')
        tarjeta = self.Bono._para_inicio(self.u_vera, date(2027, 1, 20))
        self.assertEqual(tarjeta['avance_real'], 50, '15,000 de 30,000: el envío de 20 no suma')
        self.factura(15000, 20, '2026-12-04', pagar_en='2026-12-05')
        self.assertEqual(self.Bono._para_inicio(self.u_vera, date(2026, 12, 20))['avance_real'], 50)
