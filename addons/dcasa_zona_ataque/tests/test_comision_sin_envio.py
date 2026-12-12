"""El envío no cuenta para la comisión ni para el bono de la Zona desde la fecha que fija Gerencia (decisión del
dueño, 2026-12-12; de fábrica 2027-01-01). Con números: una cama de 400 con 20 de envío cuenta 420 si se pagó antes de
la fecha y 400 desde ella. Lo ya acreditado no se recalcula y una devolución sigue la regla de la venta que corrige.

Las cifras de la comisión son de PRUEBA (5 % de tienda y 1 % de bono): las reales las pone Gerencia en Ajustes."""
from datetime import date

from freezegun import freeze_time

from odoo.addons.dcasa_base.models.enlace_factura import CLAVE_ENLACE, ENLACE
from odoo.tests import tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia


def la_venta(caso):
    return caso.sudo().atribucion_ids.filtered(lambda v: v.estado == 'activa')


ANTES, DESDE, DESPUES = dia(24), dia(25), dia(26)       # 2026-12-31, 2027-01-01 y 2027-01-02


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestComisionSinEnvio(MedicionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.flete = cls.env.ref('dcasa_invoice.product_flete')
        cls.Regla = cls.env['dcasa.envio.regla']

    def setUp(self):
        super().setUp()
        self.cifras(tienda=5.0, bono=1.0)

    def con_envio(self, partner, precio, envio, cobro, monto=None):
        """Una factura de cama y envío (sin ITBMS), con la Zona ya escrita, pagada el día ``cobro`` (``monto``: un
        abono)."""
        for caso in self.Caso.sudo().search([('partner_id', '=', partner.id)]):
            self.la_zona_ya_le_escribio(caso)
        lineas = [(0, 0, {'product_id': self.cama.id, 'quantity': 1, 'price_unit': precio})]
        if envio:
            lineas.append((0, 0, {'product_id': self.flete.id, 'quantity': 1, 'price_unit': envio,
                                  'tax_ids': [(5, 0, 0)]}))
        factura = self.env['account.move'].with_context(**{CLAVE_ENLACE: ENLACE}).create({
            'move_type': 'out_invoice', 'partner_id': partner.id, 'invoice_date': cobro, 'invoice_line_ids': lineas})
        factura.action_post()
        self.pagar(factura, cobro, monto)
        return factura

    def nota(self, factura, cama=None, envio=None, fecha=DESPUES):
        """Una nota de crédito de ``factura`` por esos montos (``None``: no devuelve esa línea)."""
        nota = factura._reverse_moves([{'invoice_date': fecha, 'date': fecha}])
        for linea in nota.invoice_line_ids:
            monto = envio if linea.product_id == self.flete else cama
            if monto is None:
                linea.unlink()
            else:
                linea.price_unit = monto
        nota.action_post()
        return nota

    def asientos(self, venta):
        return [(a.componente, a.centavos) for a in self.Libro.search([('atribucion_id', '=', venta.id)], order='id')]

    # --- Con la fecha de fábrica ---------------------------------------------------------------------------

    def test_antes_de_la_fecha_la_base_es_420_y_el_envio_cuenta_como_hoy(self):
        partner, _c, _l, caso = self.caso_nuevo('Antes Envío', '61300001')
        self.con_envio(partner, 400.0, 20.0, ANTES)
        venta = la_venta(caso)
        self.assertEqual((venta.neto_centavos, venta.envio_centavos), (42000, 0))
        self.assertEqual(venta._comision_base_centavos(), 42000)
        self.assertEqual(self.asientos(venta), [('comision', 2100), ('bono', 420)], '5 % y 1 % de 420')
        self.assertEqual(venta.calculo['base']['comision'], 42000)

    def test_desde_la_fecha_la_base_es_400_y_queda_escrito_cuanto_envio_no_conto(self):
        partner, _c, _l, caso = self.caso_nuevo('Desde Envío', '61300002')
        self.con_envio(partner, 400.0, 20.0, DESDE)
        venta = la_venta(caso)
        self.assertEqual((venta.neto_centavos, venta.envio_centavos), (42000, 2000))
        self.assertEqual(venta._comision_base_centavos(), 40000)
        self.assertEqual(self.asientos(venta), [('comision', 2000), ('bono', 400)], '5 % y 1 % de 400')
        self.assertEqual(venta.calculo['base'], {'neto': 42000, 'envio_fuera': 2000, 'devuelto': 0,
                                                 'devuelto_envio': 0, 'comision': 40000})
        self.assertEqual(venta.neto_final_centavos, 42000, 'Dólares vendidos sigue siendo la venta completa')

    def test_una_venta_sin_envio_no_cambia(self):
        partner, _c, _l, caso = self.caso_nuevo('Sin Envío', '61300003')
        self.con_envio(partner, 400.0, 0, DESPUES)
        venta = la_venta(caso)
        self.assertEqual((venta.envio_centavos, venta._comision_base_centavos()), (0, 40000))
        self.assertEqual(self.asientos(venta), [('comision', 2000), ('bono', 400)])

    def test_un_pago_en_dos_veces_cuenta_el_dia_en_que_se_completa(self):
        partner, _c, _l, caso = self.caso_nuevo('Dos Pagos', '61300004')
        factura = self.con_envio(partner, 400.0, 20.0, ANTES, monto=210.0)      # abono con la regla apagada
        self.assertFalse(la_venta(caso), 'un abono solo no atribuye la venta')
        self.pagar(factura, DESDE, 210.0)                                       # se completa con la regla encendida
        venta = la_venta(caso)
        self.assertEqual((venta.pagada_el, venta.envio_centavos), (DESDE, 2000))
        self.assertEqual(self.asientos(venta), [('comision', 2000), ('bono', 400)])

    def test_el_prorrateo_de_un_pago_parcial_suma_siempre_el_monto(self):
        from odoo.addons.dcasa_invoice.models.envio_comision import repartir_sin_envio
        self.assertEqual(repartir_sin_envio(21000, 42000, 2000), (20000, 1000), 'la mitad: 200 de cama y 10 de envío')

    # --- Devoluciones --------------------------------------------------------------------------------------

    def test_devolver_un_mueble_despues_de_la_fecha_resta_solo_el_mueble(self):
        partner, _c, _l, caso = self.caso_nuevo('Parcial Después', '61300005')
        factura = self.con_envio(partner, 400.0, 20.0, DESDE)
        venta = la_venta(caso)
        self.nota(factura, cama=150.0)                                          # devuelve 150 de la cama
        self.assertEqual((venta.devuelto_centavos, venta.devuelto_envio_centavos), (15000, 0))
        self.assertEqual(venta._comision_base_centavos(), 25000)
        self.assertEqual(self.asientos(venta), [('comision', 2000), ('bono', 400), ('comision', -750), ('bono', -150)],
                         '5 % y 1 % de 150 menos: la base quedó en 250')

    def test_devolver_solo_el_envio_no_le_resta_nada_a_una_venta_que_no_lo_conto(self):
        partner, _c, _l, caso = self.caso_nuevo('Solo Envío', '61300006')
        factura = self.con_envio(partner, 400.0, 20.0, DESDE)
        venta = la_venta(caso)
        self.nota(factura, envio=20.0)
        self.assertEqual((venta.devuelto_centavos, venta.devuelto_envio_centavos), (2000, 2000))
        self.assertEqual(venta._comision_base_centavos(), 40000)
        self.assertEqual(self.asientos(venta), [('comision', 2000), ('bono', 400)], 'el libro no se movió')
        venta._sincronizar_devoluciones()
        self.assertEqual(len(self.asientos(venta)), 2, 'correrlo otra vez no asienta nada')

    def test_devolver_todo_anula_la_venta_y_deja_el_libro_en_cero(self):
        partner, _c, _l, caso = self.caso_nuevo('Total Después', '61300007')
        factura = self.con_envio(partner, 400.0, 20.0, DESDE)
        venta = la_venta(caso)
        self.nota(factura, cama=400.0, envio=20.0)
        self.assertEqual(venta.estado, 'anulada')
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 0)
        self.assertEqual(sum(centavos for _c, centavos in self.asientos(venta)), 0)

    def test_una_venta_de_antes_de_la_fecha_devuelta_despues_resta_con_la_regla_de_antes(self):
        """La nota sigue la regla de la venta que corrige: la venta contó 420, devolver los 20 del envío resta 20."""
        partner, _c, _l, caso = self.caso_nuevo('Vieja Devuelta', '61300008')
        factura = self.con_envio(partner, 400.0, 20.0, ANTES)
        venta = la_venta(caso)
        self.nota(factura, envio=20.0, fecha=DESPUES)
        self.assertEqual((venta.devuelto_centavos, venta.devuelto_envio_centavos), (2000, 0),
                         'el envío sí contó en esta venta: devolverlo resta')
        self.assertEqual(venta._comision_base_centavos(), 40000)
        self.assertEqual(self.asientos(venta), [('comision', 2100), ('bono', 420), ('comision', -100), ('bono', -20)])

    # --- Lo acreditado no se recalcula y el interruptor -----------------------------------------------------

    def test_apagar_la_regla_despues_no_recalcula_lo_ya_acreditado(self):
        partner, _c, _l, caso = self.caso_nuevo('Apagado Después', '61300009')
        self.con_envio(partner, 400.0, 20.0, DESDE)
        venta = la_venta(caso)
        self.assertEqual(self.asientos(venta), [('comision', 2000), ('bono', 400)])
        self.Regla.create({'company_id': self.env.company.id, 'rige_desde': dia(27), 'fecha_desde': False,
                           'motivo': 'prueba: se apaga el interruptor'})
        self.assertFalse(venta._calcular_comision(), 'ya estaba calculada')
        venta._sincronizar_devoluciones()
        self.assertEqual((venta.envio_centavos, self.asientos(venta)), (2000, [('comision', 2000), ('bono', 400)]))
        # Lo que se paga después de apagarla sí cuenta con envío, como hoy.
        otro, _c2, _l2, caso2 = self.caso_nuevo('Después del Apagado', '61300010')
        self.con_envio(otro, 400.0, 20.0, dia(28))
        venta2 = la_venta(caso2)
        self.assertEqual((venta2.envio_centavos, self.asientos(venta2)), (0, [('comision', 2100), ('bono', 420)]))

    def test_con_la_fecha_vacia_el_envio_sigue_contando_como_siempre(self):
        self.Regla.create({'company_id': self.env.company.id, 'rige_desde': dia(1), 'fecha_desde': False,
                           'motivo': 'prueba: apagado'})
        partner, _c, _l, caso = self.caso_nuevo('Apagado', '61300011')
        self.con_envio(partner, 400.0, 20.0, DESDE)
        venta = la_venta(caso)
        self.assertEqual((venta.envio_centavos, venta._comision_base_centavos()), (0, 42000))
        self.assertEqual(self.asientos(venta), [('comision', 2100), ('bono', 420)])

    def test_nada_cambia_hoy_con_la_fecha_de_fabrica(self):
        """Con la fecha de fábrica y pagos de hoy (diciembre de 2026) todo da lo de siempre: 420."""
        self.assertEqual(self.Regla._regla(self.env.company).fecha_en(date(2026, 12, 7)), date(2027, 1, 1))
        partner, _c, _l, caso = self.caso_nuevo('Hoy', '61300012')
        self.con_envio(partner, 400.0, 20.0, dia(1))
        venta = la_venta(caso)
        self.assertEqual((venta.envio_centavos, venta._comision_base_centavos(), venta.neto_final_centavos),
                         (0, 42000, 42000))
        self.assertEqual(self.asientos(venta), [('comision', 2100), ('bono', 420)])
