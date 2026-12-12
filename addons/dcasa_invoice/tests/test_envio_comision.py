"""El envío no cuenta para la comisión ni para la meta (decisión del dueño, 2026-12-12): la regla con su historial, qué
línea es envío y el prorrateo de un monto parcial. Con números: una cama de 400 con 20 de envío cuenta 420 antes de la
fecha y 400 desde ella. Las pruebas de cada comisión (Zona, vendedores, meta, sitio web) están en su módulo."""
from datetime import date, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import BaseCase, TransactionCase, new_test_user, tagged

from ..models.envio_comision import DESDE_SIEMPRE, FECHA_DE_FABRICA, ReglaDelEnvio, a_centavos, repartir_sin_envio

DIA_ANTES, DIA_FECHA, DIA_DESPUES = date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2)
GERENCIA = 'base.group_user,dcasa_base.group_gerencia'
VENDEDORA = 'base.group_user,dcasa_base.group_vendedora'
CAJA = 'base.group_user,dcasa_base.group_caja'
CONTA = 'base.group_user,account.group_account_user'
ADMIN = 'base.group_user,base.group_system'


@tagged('post_install', '-at_install')
class TestReglaPura(BaseCase):
    """La regla leída (sin base de datos) y el prorrateo: aritmética de centavos."""

    def test_de_fabrica_el_envio_deja_de_contar_el_primero_de_enero_de_2027(self):
        self.assertEqual(FECHA_DE_FABRICA, date(2027, 1, 1))
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA)])
        self.assertFalse(regla.fuera(DIA_ANTES), 'un día antes: el envío cuenta como siempre')
        self.assertTrue(regla.fuera(DIA_FECHA), 'el día de la fecha ya no cuenta')
        self.assertTrue(regla.fuera(DIA_DESPUES))
        self.assertFalse(regla.fuera(None), 'sin día no se puede decir que rija')

    def test_sin_ninguna_fila_rige_lo_de_fabrica(self):
        regla = ReglaDelEnvio([])
        self.assertFalse(regla.fuera(DIA_ANTES))
        self.assertTrue(regla.fuera(DIA_DESPUES))

    def test_fecha_vacia_es_apagado_y_el_envio_cuenta_como_siempre(self):
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, None)])
        self.assertFalse(regla.fuera(DIA_DESPUES))
        self.assertFalse(regla.fuera(date(2035, 1, 1)))

    def test_un_cambio_rige_hacia_adelante_y_lo_que_paso_no_cambia(self):
        """Se apagó el 1 de marzo de 2027 (rige desde el 2): lo cobrado antes sigue con el envío fuera."""
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA), (date(2027, 3, 2), None)])
        self.assertTrue(regla.fuera(date(2027, 2, 20)), 'febrero ya se contó sin envío: no se mueve')
        self.assertTrue(regla.fuera(date(2027, 3, 1)))
        self.assertFalse(regla.fuera(date(2027, 3, 2)), 'desde el 2 de marzo el envío vuelve a contar')
        # Y se vuelve a encender más tarde, con una fecha que ya pasó: solo rige hacia adelante.
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA), (date(2027, 3, 2), None),
                               (date(2027, 6, 11), date(2027, 1, 1))])
        self.assertFalse(regla.fuera(date(2027, 5, 1)), 'lo de mayo no cambia aunque la fecha nueva sea de enero')
        self.assertTrue(regla.fuera(date(2027, 6, 11)))

    def test_adelantar_la_fecha_antes_de_que_llegue_evita_el_cambio(self):
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA), (date(2026, 12, 20), date(2027, 2, 1))])
        self.assertFalse(regla.fuera(date(2027, 1, 15)))
        self.assertTrue(regla.fuera(date(2027, 2, 1)))

    def test_las_filas_se_leen_en_orden_de_fecha_aunque_lleguen_revueltas(self):
        regla = ReglaDelEnvio([(date(2027, 3, 2), None), (DESDE_SIEMPRE, FECHA_DE_FABRICA)])
        self.assertTrue(regla.fuera(date(2027, 3, 1)))
        self.assertFalse(regla.fuera(date(2027, 3, 3)))

    def test_centavos_sin_error_de_coma_flotante(self):
        self.assertEqual([a_centavos(x) for x in (400.0, 20.0, 0.1 + 0.2, -19.995, 0, None)],
                         [40000, 2000, 30, -2000, 0, 0])

    def test_prorrateo_de_un_pago_parcial_suma_siempre_el_monto(self):
        # Una venta de 420 con 20 de envío: la mitad pagada (210) es 200 de cama y 10 de envío.
        self.assertEqual(repartir_sin_envio(21000, 42000, 2000), (20000, 1000))
        # Un monto que no divide exacto: 100.01 de 420.00. Mitad hacia arriba y el envío es lo que sobra.
        sin_envio, envio = repartir_sin_envio(10001, 42000, 2000)
        self.assertEqual(sin_envio, 9525)
        self.assertEqual(sin_envio + envio, 10001, 'ni un centavo más ni uno menos')
        # Cualquier monto, de a centavo: las dos partes suman el monto y la del envío nunca pasa del envío.
        for monto in range(0, 42001, 137):
            sin_envio, envio = repartir_sin_envio(monto, 42000, 2000)
            self.assertEqual(sin_envio + envio, monto)
            self.assertTrue(0 <= envio <= 2000, (monto, envio))
        # Todo el pago de la venta: 420 → 400 de cama y 20 de envío.
        self.assertEqual(repartir_sin_envio(42000, 42000, 2000), (40000, 2000))

    def test_prorrateo_con_signo_de_nota_de_credito(self):
        sin_envio, envio = repartir_sin_envio(-21000, -42000, -2000)
        self.assertEqual((sin_envio, envio), (-20000, -1000))
        self.assertEqual(sin_envio + envio, -21000)

    def test_prorrateo_sin_envio_o_sin_total_no_cambia_nada(self):
        self.assertEqual(repartir_sin_envio(10001, 42000, 0), (10001, 0))
        self.assertEqual(repartir_sin_envio(10001, 0, 2000), (10001, 0))
        self.assertEqual(repartir_sin_envio(0, 42000, 2000), (0, 0))
        # Un envío que dice ser más que el total no puede dejar la cama en negativo.
        sin_envio, envio = repartir_sin_envio(1000, 4000, 9000)
        self.assertEqual((sin_envio, envio), (0, 1000))


@tagged('post_install', '-at_install')
class TestEnvioComision(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.empresa = cls.env.company
        cls.cliente = cls.env['res.partner'].create({'name': 'CLIENTE ENVÍO COMISIÓN'})
        cls.cama = cls.env['product.product'].create({
            'name': 'CAMA ENVÍO COMISIÓN', 'type': 'consu', 'list_price': 400.0, 'taxes_id': [Command.clear()]})
        cls.silla = cls.env['product.product'].create({
            'name': 'SILLA ENVÍO COMISIÓN', 'type': 'consu', 'list_price': 100.0, 'taxes_id': [Command.clear()]})
        cls.flete = cls.env.ref('dcasa_invoice.product_flete')
        cls.Regla = cls.env['dcasa.envio.regla']

    def factura(self, con_envio=True, fecha=DIA_ANTES):
        lineas = [Command.create({'product_id': self.cama.id, 'quantity': 1, 'price_unit': 400.0,
                                  'tax_ids': [Command.clear()]})]
        if con_envio:
            lineas.append(Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': 20.0,
                                          'tax_ids': [Command.clear()]}))
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': fecha,
            'invoice_line_ids': lineas})
        factura.action_post()
        return factura

    # --- La regla guardada ---------------------------------------------------------------------------------

    def test_viene_cargada_la_fecha_de_fabrica_de_la_empresa(self):
        filas = self.Regla.search([('company_id', '=', self.empresa.id)])
        self.assertTrue(filas, 'hay una decisión de fábrica')
        de_fabrica = self.env.ref('dcasa_invoice.envio_regla_de_fabrica')
        self.assertEqual(de_fabrica.fecha_desde, date(2027, 1, 1))
        self.assertEqual(de_fabrica.rige_desde, DESDE_SIEMPRE)
        regla = self.Regla._regla(de_fabrica.company_id)
        self.assertFalse(regla.fuera(DIA_ANTES))
        self.assertTrue(regla.fuera(DIA_DESPUES))

    def test_guardar_una_fecha_rige_desde_manana_y_deja_quien_y_por_que(self):
        gerente = new_test_user(self.env, login='envio_regla_gerente', groups=GERENCIA)
        hoy = self.Regla._hoy()
        regla = self.Regla.with_user(gerente).create({
            'fecha_desde': hoy + timedelta(days=40), 'motivo': '  La contadora pidió más tiempo  ',
            'rige_desde': date(2001, 1, 1)})                    # lo que mande la pantalla no se obedece
        self.assertEqual(regla.rige_desde, hoy + timedelta(days=1), 'un cambio rige desde mañana')
        self.assertEqual(regla.creado_por_id, gerente)
        self.assertEqual(regla.motivo, 'La contadora pidió más tiempo')
        self.assertEqual(regla.company_id, self.env.company)
        self.assertIn('no cuenta desde', regla.resumen)

    def test_el_motivo_es_obligatorio(self):
        with self.assertRaises(UserError):
            self.Regla.create({'fecha_desde': date(2028, 1, 1), 'motivo': '   '})

    def test_apagarlo_es_una_fecha_vacia(self):
        regla = self.Regla.create({'fecha_desde': False, 'motivo': 'Apagado a pedido de la contadora'})
        self.assertEqual(regla.resumen, 'El envío cuenta (apagado)')

    def test_lo_guardado_no_se_edita_ni_se_borra(self):
        gerente = new_test_user(self.env, login='envio_regla_gerente2', groups=GERENCIA)
        regla = self.Regla.with_user(gerente).create({'fecha_desde': date(2028, 1, 1), 'motivo': 'prueba'})
        with self.assertRaises(UserError):          # el código lo frena antes que el permiso: dice por qué
            regla.with_user(gerente).write({'fecha_desde': date(2029, 1, 1)})
        with self.assertRaises(UserError):          # tampoco un administrador
            regla.with_user(new_test_user(self.env, login='envio_regla_admin3', groups=ADMIN)).write(
                {'fecha_desde': date(2029, 1, 1)})
        with self.assertRaises(AccessError):        # nadie tiene permiso de borrar
            regla.with_user(gerente).unlink()
        self.assertEqual(regla.fecha_desde, date(2028, 1, 1))

    def test_solo_gerencia_y_administradores_la_guardan_y_contabilidad_la_ve(self):
        vendedora = new_test_user(self.env, login='envio_regla_vendedora', groups=VENDEDORA)
        caja = new_test_user(self.env, login='envio_regla_caja', groups=CAJA)
        contadora = new_test_user(self.env, login='envio_regla_conta', groups=CONTA)
        admin = new_test_user(self.env, login='envio_regla_admin', groups=ADMIN)
        valores = {'fecha_desde': date(2028, 1, 1), 'motivo': 'prueba de permisos'}
        for usuario in (vendedora, caja, contadora):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.Regla.with_user(usuario).create(valores)
        self.assertTrue(self.Regla.with_user(admin).create(valores))
        self.assertTrue(self.Regla.with_user(contadora).search([]), 'la contadora lo lee')
        with self.assertRaises(AccessError):
            self.Regla.with_user(vendedora).search([])

    def test_quien_calcula_una_comision_la_lee_sin_tener_permiso_sobre_la_tabla(self):
        vendedora = new_test_user(self.env, login='envio_regla_vend2', groups=VENDEDORA)
        regla = self.Regla.with_user(vendedora)._regla(self.empresa)
        self.assertTrue(regla.fuera(DIA_DESPUES))

    # --- Qué línea es envío --------------------------------------------------------------------------------

    def test_el_envio_de_la_factura_es_la_linea_de_flete_sin_itbms(self):
        con, sin = self.factura(True), self.factura(False)
        self.assertEqual((con | sin)._dcasa_envio_centavos(), {con.id: 2000, sin.id: 0})
        self.assertEqual(con.amount_untaxed_signed, 420.0)

    def test_antes_de_la_fecha_la_base_es_420_y_desde_la_fecha_400(self):
        factura = self.factura()
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA)])
        self.assertEqual(factura._dcasa_base_sin_envio(DIA_ANTES, regla), (42000, 0), 'hoy: 420, como siempre')
        self.assertEqual(factura._dcasa_base_sin_envio(DIA_FECHA, regla), (40000, 2000), 'desde la fecha: 400')

    def test_una_venta_sin_envio_no_cambia_con_la_regla_encendida_ni_apagada(self):
        factura = self.factura(False)
        for regla in (ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA)]), ReglaDelEnvio([(DESDE_SIEMPRE, None)])):
            self.assertEqual(factura._dcasa_base_sin_envio(DIA_DESPUES, regla), (40000, 0))

    def test_la_nota_de_credito_total_reconoce_su_envio_por_el_producto(self):
        factura = self.factura()
        nota = factura._reverse_moves([{'invoice_date': fields.Date.today()}])
        nota.action_post()
        self.assertEqual(nota._dcasa_envio_centavos()[nota.id], -2000)
        regla = ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA)])
        self.assertEqual(nota._dcasa_base_sin_envio(DIA_DESPUES, regla), (-40000, -2000))

    def test_una_nota_parcial_de_otro_mueble_o_solo_del_envio(self):
        factura = self.factura()
        solo_cama = factura._reverse_moves([{'invoice_date': fields.Date.today()}])
        solo_cama.invoice_line_ids.filtered(lambda ln: ln.product_id == self.flete).unlink()
        solo_cama.invoice_line_ids.price_unit = 100.0
        solo_cama.action_post()
        self.assertEqual(solo_cama._dcasa_envio_centavos()[solo_cama.id], 0, 'devolvió cama: nada de envío')
        solo_envio = factura._reverse_moves([{'invoice_date': fields.Date.today()}])
        solo_envio.invoice_line_ids.filtered(lambda ln: ln.product_id == self.cama).unlink()
        solo_envio.action_post()
        self.assertEqual(solo_envio._dcasa_envio_centavos()[solo_envio.id], -2000)
        self.assertEqual(solo_envio.amount_untaxed_signed, -20.0)

    def test_una_nota_suelta_reconoce_el_envio_por_el_producto_de_la_factura(self):
        factura = self.factura()
        suelta = self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': self.cliente.id, 'invoice_date': DIA_ANTES,
            'invoice_line_ids': [Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': 20.0,
                                                 'tax_ids': [Command.clear()]})]})
        suelta.action_post()
        self.assertFalse(suelta.reversed_entry_id)
        self.assertEqual(suelta._dcasa_envio_de_nota(factura), -2000)

    def test_la_promocion_de_envio_gratis_deja_el_envio_en_cero(self):
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': DIA_ANTES,
            'invoice_line_ids': [
                Command.create({'product_id': self.cama.id, 'quantity': 1, 'price_unit': 400.0,
                                'tax_ids': [Command.clear()]}),
                Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': 20.0,
                                'tax_ids': [Command.clear()]}),
                Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': -20.0,
                                'tax_ids': [Command.clear()]})]})
        factura.action_post()
        self.assertEqual(factura._dcasa_envio_centavos()[factura.id], 0)
        self.assertEqual(factura._dcasa_base_sin_envio(DIA_DESPUES, ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA)])),
                         (40000, 0))

    def test_el_itbms_no_entra_en_el_envio(self):
        itbms = self.empresa.account_sale_tax_id
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': DIA_ANTES,
            'invoice_line_ids': [
                Command.create({'product_id': self.cama.id, 'quantity': 1, 'price_unit': 400.0,
                                'tax_ids': [Command.set(itbms.ids)]}),
                Command.create({'product_id': self.flete.id, 'quantity': 1, 'price_unit': 20.0,
                                'tax_ids': [Command.set(itbms.ids)]})]})
        factura.action_post()
        self.assertEqual(factura._dcasa_envio_centavos()[factura.id], 2000)
        self.assertEqual(factura._dcasa_base_sin_envio(DIA_FECHA, ReglaDelEnvio([(DESDE_SIEMPRE, FECHA_DE_FABRICA)])),
                         (40000, 2000))
