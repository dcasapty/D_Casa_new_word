"""El envío no cuenta para la comisión del sitio web desde la fecha que fija Gerencia (decisión del dueño,
2026-12-12), aunque la versión de las reglas diga «Cuenta el envío». La casilla sigue valiendo antes de esa fecha y si
Gerencia deja la fecha vacía. Se mira el día del cobro de la venta; una devolución sigue la regla de la venta que
corrige.

Cifras de PRUEBA: 10 % de comisión; una venta de 1,000 con 50 de envío. La fecha de estas pruebas es el 10 de marzo de
2030 (la de fábrica, 2027-01-01, ya pasó en esas fechas: aquí se mueve para poder ver «antes» y «desde»)."""
from datetime import date

from odoo import Command
from odoo.tests import tagged

from .test_comision import ComisionReloj

ANTES, DESDE = '2030-03-09', '2030-03-10'


@tagged('post_install', '-at_install')
class TestComisionWebSinEnvio(ComisionReloj):

    def setUp(self):
        super().setUp()
        self.env['dcasa.envio.regla'].create({
            'company_id': self.company.id, 'rige_desde': date(2029, 12, 1), 'fecha_desde': date(2030, 3, 10),
            'motivo': 'prueba: el envío no cuenta desde el 10 de marzo de 2030'})
        self.lineas = [(self.mueble, 1000.0, 1, {}), (self.envio, 50.0, 1, {'is_delivery': True})]
        self.avanzar('2030-03-05 15:00:00')

    def vender_el(self, dia, **opciones):
        """Una versión con ``opciones`` rige desde ya; la venta se factura y se cobra el ``dia``."""
        self.version(10.0, **opciones)
        self.avanzar('2030-03-12 15:00:00')
        return self.venta_web(lineas=self.lineas, fecha=dia)

    def nota_con_producto(self, factura, producto, monto):
        """Una nota de crédito (como la del asistente «Nota de crédito») con una línea de ``producto``."""
        nota = self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': factura.partner_id.id, 'invoice_date': '2030-03-12',
            'reversed_entry_id': factura.id,
            'invoice_line_ids': [Command.create({
                'product_id': producto.id, 'name': producto.name, 'quantity': 1, 'price_unit': monto,
                'tax_ids': [Command.set(producto.taxes_id.ids)]})]})
        nota.action_post()
        return nota

    def test_con_la_casilla_cuenta_el_envio_antes_de_la_fecha_la_base_es_1050(self):
        venta = self.venta(self.vender_el(ANTES, base_envio='con'))
        self.assertEqual((venta.envio_centavos, venta.base_centavos, venta.comision_centavos), (5000, 105000, 10500))

    def test_con_la_casilla_cuenta_el_envio_desde_la_fecha_la_base_es_1000(self):
        venta = self.venta(self.vender_el(DESDE, base_envio='con'))
        self.assertEqual((venta.envio_centavos, venta.base_centavos, venta.comision_centavos), (5000, 100000, 10000))

    def test_con_la_casilla_no_cuenta_el_envio_nada_cambia(self):
        antes = self.vender_el(ANTES)
        desde = self.venta_web(lineas=self.lineas, fecha=DESDE)
        for factura in (antes, desde):
            venta = self.venta(factura)
            self.assertEqual((venta.base_centavos, venta.comision_centavos), (100000, 10000), factura.name)

    def test_una_venta_sin_envio_no_cambia(self):
        self.lineas = [(self.mueble, 1000.0, 1, {})]
        venta = self.venta(self.vender_el(DESDE, base_envio='con'))
        self.assertEqual((venta.envio_centavos, venta.base_centavos), (0, 100000))

    def test_devolver_solo_el_envio_resta_antes_de_la_fecha_y_no_resta_desde_ella(self):
        antes = self.vender_el(ANTES, base_envio='con')
        self.nota_con_producto(antes, self.envio, 50.0)
        self.assertEqual(self.venta(antes).base_centavos, 100000, 'contó 1,050 y se devolvieron los 50')
        desde = self.venta_web(lineas=self.lineas, fecha=DESDE)
        self.nota_con_producto(desde, self.envio, 50.0)
        self.assertEqual(self.venta(desde).base_centavos, 100000, 'no contó el envío: devolverlo no resta nada')

    def test_con_la_fecha_vacia_la_casilla_vuelve_a_mandar(self):
        self.env['dcasa.envio.regla'].create({
            'company_id': self.company.id, 'rige_desde': date(2030, 3, 6), 'fecha_desde': False,
            'motivo': 'prueba: se apaga el interruptor'})
        venta = self.venta(self.vender_el(DESDE, base_envio='con'))
        self.assertEqual(venta.base_centavos, 105000)
