"""Auditoría del 2026-12-03: por dónde se escapaba dinero del programa de puntos, y que ya no se escapa.

* Cancelar un pedido ya facturado devolvía los puntos de su premio (y se volvían a usar).
* La línea del premio se podía editar: con un premio de $10 se descontaban $300.
* Quitarle el pago a una factura dejaba sus puntos (y el referido) puestos.
* El candado de las misiones se abría con «comprar, canjear y devolver»; dos notas de crédito parciales que sumaban
  la factura entera dejaban la compra activa.
* El padrino que ya gastó su bono y pierde la compra del invitado queda debiendo puntos: no canjea hasta reponerlos.
* El reloj: un paso que falla no se lleva a los demás; el 29 de febrero se regala el 28 si el año no es bisiesto.
* Ninguna cifra a ojo: sin las horas del código, el canje de vendedores no existe (antes, 72 escrito en el código).
"""
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from ..models import reglas as R
from .common import SociosCommon
from .test_vendedores import VendedoresCommon


class AuditoriaCommon(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = new_test_user(cls.env, login='aud_vendedora', name='Vendedora Auditoría',
                                      groups='base.group_user,dcasa_base.group_vendedora')
        cls.gerente = new_test_user(cls.env, login='aud_gerente', name='Gerente Auditoría',
                                    groups='base.group_user,dcasa_base.group_gerencia')
        cls.diez = cls.env.ref('dcasa_socios.premio_desc_10')    # 1,000 puntos = $10
        cls.cinco = cls.env.ref('dcasa_socios.premio_desc_5')    # 500 puntos = $5
        cls.Mov = cls.env['dcasa.movimiento']
        cls.Canje = cls.env['dcasa.canje']

    def saldo(self, socio):
        socio.invalidate_recordset(['dcasa_saldo'])
        return socio.dcasa_saldo

    def dar(self, socio, puntos):
        self.Mov._asentar(socio, 'ajuste', puntos, 'prueba', motivo='Saldo de prueba')

    def venta_con_premio(self, socio, canje, cantidad=1, quien=None):
        """Una cotización de la vendedora con el premio cobrado por el camino de verdad («Cobrar premio»)."""
        quien = quien or self.vendedora
        orden = self.env['sale.order'].with_user(quien).create({
            'partner_id': socio.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': cantidad})],
        })
        self.env['dcasa.cobrar.premio.wizard'].with_user(quien).create({
            'order_id': orden.id, 'codigo': canje.codigo}).action_confirmar()
        return orden

    def facturar_y_cobrar(self, orden):
        factura = orden.sudo()._create_invoices()
        factura.action_post()
        self.pagar(factura)
        return factura

    def nota_de_credito(self, factura, precio=None):
        nota = factura._reverse_moves([{'invoice_date': fields.Date.today()}])
        if precio is not None:
            nota.invoice_line_ids.price_unit = precio
        nota.action_post()
        return nota

    def socio_con_misiones(self, celular='6311-0001'):
        """Una socia con 1,000 puntos de misiones y ninguna compra: no puede usar ninguno todavía."""
        socio = self.env['res.partner'].create({'name': 'Nueva Socia', 'phone': celular,
                                                'email': f'socia.{celular[-4:]}@example.com'})
        socio._dcasa_asegurar_ficha()
        for clave, puntos in (('registro', 250), ('perfil', 250), ('resena', 500)):
            self.Mov._asentar(socio, 'mision', puntos, 'socio', mision=clave, motivo='Misión de prueba')
        return socio

    def notas_de(self, ficha):
        return ' '.join(ficha.sudo().message_ids.mapped('body'))


@tagged('post_install', '-at_install')
class TestCancelarPedidoConPremio(AuditoriaCommon):

    def setUp(self):
        super().setUp()
        self.dar(self.padrino, 1000)
        self.canje = self.Canje._pedir(self.padrino, self.diez)
        self.orden = self.venta_con_premio(self.padrino, self.canje)
        self.orden.with_user(self.vendedora).action_confirm()

    def test_con_la_factura_en_pie_los_puntos_del_premio_no_vuelven(self):
        factura = self.facturar_y_cobrar(self.orden)
        self.assertEqual((factura.amount_total, factura.payment_state), (97.0, 'paid'))
        self.assertEqual(self.saldo(self.padrino), 97, 'Los 1,000 del premio gastados y los 97 de esta compra')
        self.orden.with_user(self.vendedora).action_cancel()
        self.assertEqual(self.orden.state, 'cancel')
        self.assertEqual(self.canje.estado, 'entregado', 'El premio se cobró en una factura que sigue en pie')
        self.assertEqual(self.saldo(self.padrino), 97, 'Cancelar el pedido no devuelve los puntos ya cobrados')
        with self.assertRaises(UserError):
            self.Canje._pedir(self.padrino, self.diez)    # no hay con qué pedirlo otra vez
        nota = ' '.join(self.orden.sudo().message_ids.mapped('body'))
        self.assertIn('NO vuelven', nota)
        self.assertIn(factura.name, nota)
        self.assertIn(self.canje.codigo, nota)

    def test_cuando_esa_factura_se_devuelve_entera_los_puntos_vuelven_solos(self):
        factura = self.facturar_y_cobrar(self.orden)
        self.orden.with_user(self.vendedora).action_cancel()
        self.nota_de_credito(factura)
        self.assertEqual(self.canje.estado, 'cancelado')
        self.assertEqual(self.saldo(self.padrino), 1000, 'Vuelven los del premio y se van los 97 de la compra devuelta')
        self.assertEqual(self.saldo(self.padrino), sum(self.movimientos(self.padrino).mapped('puntos')))

    def test_da_igual_el_orden_primero_la_nota_de_credito_y_luego_cancelar(self):
        factura = self.facturar_y_cobrar(self.orden)
        self.nota_de_credito(factura)
        self.assertEqual(self.canje.estado, 'entregado', 'El pedido sigue confirmado')
        self.orden.sudo().action_cancel()
        self.assertEqual(self.canje.estado, 'cancelado')
        self.assertEqual(self.saldo(self.padrino), 1000)

    def test_sin_factura_publicada_cancelar_devuelve_los_puntos_como_siempre(self):
        self.assertEqual(self.canje.estado, 'entregado')
        self.orden.with_user(self.vendedora).action_cancel()
        self.assertEqual(self.canje.estado, 'cancelado')
        self.assertEqual(self.saldo(self.padrino), 1000)


@tagged('post_install', '-at_install')
class TestLineaDelPremio(AuditoriaCommon):

    def setUp(self):
        super().setUp()
        self.dar(self.padrino, 1500)
        self.canje = self.Canje._pedir(self.padrino, self.diez)
        self.orden = self.venta_con_premio(self.padrino, self.canje, cantidad=5)    # $535 − $10
        self.linea = self.orden.order_line.filtered('dcasa_canje_id')
        self.assertAlmostEqual(self.orden.amount_total, 525.0)

    def test_nadie_cambia_lo_que_descuenta_el_premio(self):
        otro = self.Canje._pedir(self.padrino, self.cinco)
        intentos = ({'price_unit': -300.0}, {'product_uom_qty': 20}, {'discount': 50.0},
                    {'product_id': self.producto.id}, {'tax_ids': [Command.clear()]},
                    {'dcasa_canje_id': False}, {'dcasa_canje_id': otro.id})
        for quien in (self.vendedora, self.gerente):
            for valores in intentos:
                with self.subTest(quien=quien.login, valores=valores), self.assertRaises(UserError):
                    self.linea.with_user(quien).write(valores)
        # Por la venta tampoco (la pantalla guarda las líneas así).
        with self.assertRaises(UserError):
            self.orden.with_user(self.vendedora).write({
                'order_line': [Command.update(self.linea.id, {'price_unit': -300.0})]})
        self.orden.invalidate_recordset()
        self.assertAlmostEqual(self.linea.price_unit, -9.35)
        self.assertEqual(self.linea.dcasa_canje_id, self.canje)
        self.assertAlmostEqual(self.orden.amount_total, 525.0)
        # Y la venta de verdad sigue andando: se confirma con su premio de $10.
        self.orden.with_user(self.vendedora).action_confirm()
        self.assertEqual((self.orden.state, self.canje.estado), ('sale', 'entregado'))

    def test_volver_a_escribir_lo_mismo_no_es_un_cambio(self):
        self.linea.with_user(self.vendedora).write({'price_unit': self.linea.price_unit, 'product_uom_qty': 1.0,
                                                    'name': 'Premio (nota de la vendedora)'})
        self.assertAlmostEqual(self.orden.amount_total, 525.0)

    def test_un_descuento_a_todas_las_lineas_va_a_los_productos_y_el_premio_queda_entero(self):
        self.orden.order_line.with_user(self.gerente).write({'discount': 10.0})
        self.assertEqual(self.linea.discount, 0.0)
        self.assertEqual((self.orden.order_line - self.linea).discount, 10.0)
        self.assertAlmostEqual(self.orden.amount_total, 535.0 * 0.9 - 10.0)

    def test_al_confirmar_el_premio_vale_lo_que_vale_su_canje(self):
        # Aunque un proceso con permisos de sistema (o un recálculo de precios) la haya dejado distinta.
        for valores in ({'price_unit': -300.0}, {'product_uom_qty': 3.0}, {'price_unit': 0.0}):
            self.linea.sudo().write(valores)
            with self.subTest(valores=valores), self.assertRaisesRegex(UserError, 'Cobrar premio'):
                self.orden.with_user(self.vendedora).action_confirm()
            self.linea.sudo().write({'price_unit': -9.35, 'product_uom_qty': 1.0})
        self.assertEqual((self.orden.state, self.canje.estado), ('draft', 'solicitado'))
        self.orden.with_user(self.vendedora).action_confirm()
        self.assertEqual(self.canje.estado, 'entregado')


@tagged('post_install', '-at_install')
class TestFacturaQueDejaDeEstarPagada(AuditoriaCommon):

    def setUp(self):
        super().setUp()
        self.cliente.write({'dcasa_referido_por_id': self.padrino.id})
        self.factura_pagada = self.factura()    # $107: 107 puntos, y el referido (250 al invitado, 500 al padrino)
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (357, 500))

    def comprobar_sin_puntos(self):
        self.assertEqual(self.factura_pagada.payment_state, 'not_paid')
        compra = self.factura_pagada.dcasa_compra_ids
        self.assertEqual(compra.estado, 'anulada')
        self.assertTrue(compra.anulada_por_factura, 'Si vuelve a pagarse, puede dar puntos otra vez')
        self.assertIn('dejó de estar pagada', compra.anulada_motivo)
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (0, 0))
        self.assertFalse(self.cliente.dcasa_referido_pagado_en, 'El referido se deshizo: se suelta el sello')
        for socio in (self.cliente, self.padrino):
            self.assertEqual(self.saldo(socio), sum(self.movimientos(socio).mapped('puntos')),
                             'El libro no se edita: son asientos contrarios')

    def test_quitar_la_conciliacion_del_pago_devuelve_los_puntos_y_el_referido(self):
        self.factura_pagada.line_ids.remove_move_reconcile()
        self.comprobar_sin_puntos()

    def test_cancelar_el_pago_tambien(self):
        pagos = self.factura_pagada._get_reconciled_payments()
        pagos.action_draft()
        pagos.action_cancel()
        self.comprobar_sin_puntos()

    def test_borrar_el_pago_tambien(self):
        pagos = self.factura_pagada._get_reconciled_payments()
        pagos.action_draft()
        pagos.unlink()
        self.comprobar_sin_puntos()

    def test_volver_a_pagarla_da_los_puntos_otra_vez_una_sola_vez(self):
        self.factura_pagada.line_ids.remove_move_reconcile()
        self.pagar(self.factura_pagada)
        self.assertEqual(self.factura_pagada.dcasa_compra_ids.sorted('id').mapped('estado'), ['anulada', 'activa'])
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (357, 500))
        self.factura_pagada._invoice_paid_hook()
        self.env['dcasa.compra']._registrar_desde_factura(self.factura_pagada)
        self.assertEqual(len(self.factura_pagada.dcasa_compra_ids), 2)
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (357, 500))

    def test_un_cobro_sin_asiento_que_se_cancela_tambien_los_quita(self):
        """El cobro sin cuenta de cobros pendientes paga con su solo estado: no hay conciliación que quitar."""
        factura = self.factura(self.padrino, pagar=False)
        pago = self.env['account.payment'].create({
            'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': self.padrino.id,
            'amount': factura.amount_total, 'invoice_ids': [Command.set(factura.ids)]})
        pago.outstanding_account_id = False
        pago.action_post()
        self.assertFalse(pago.move_id, 'Sin asiento contable')
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        factura._invoice_paid_hook()
        self.assertEqual(self.saldo(self.padrino), 500 + 107)
        pago.action_cancel()
        self.assertEqual(factura.payment_state, 'not_paid')
        self.assertEqual(factura.dcasa_compra_ids.estado, 'anulada')
        self.assertEqual(self.saldo(self.padrino), 500)

    def test_revertir_y_crear_otra_la_anula_la_nota_de_credito_no_el_pago_que_se_quita(self):
        """«Revertir y crear otra» le quita primero el pago: el motivo que lee el socio es la nota de crédito, y ese
        número de factura no vuelve a dar puntos."""
        notas = self.factura_pagada._reverse_moves([{'invoice_date': fields.Date.today()}], cancel=True)
        compra = self.factura_pagada.dcasa_compra_ids
        self.assertEqual(compra.estado, 'anulada')
        self.assertFalse(compra.anulada_por_factura)
        self.assertIn(notas.name, compra.anulada_motivo)
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (0, 0))


@tagged('post_install', '-at_install')
class TestNotasDeCreditoQueSuman(AuditoriaCommon):

    def setUp(self):
        super().setUp()
        self.cliente.write({'dcasa_referido_por_id': self.padrino.id})
        self.pagada = self.factura()    # $107
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (357, 500))

    def test_una_parcial_descuenta_su_parte_y_la_compra_sigue(self):
        self.nota_de_credito(self.pagada, precio=50.0)    # $53.50 de $107
        self.assertEqual(self.pagada.dcasa_compra_ids.estado, 'activa')
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (357 - 53, 500))

    def test_dos_parciales_que_devuelven_la_factura_entera_la_anulan(self):
        self.nota_de_credito(self.pagada, precio=50.0)
        self.nota_de_credito(self.pagada, precio=50.0)
        compra = self.pagada.dcasa_compra_ids
        self.assertEqual(compra.estado, 'anulada')
        self.assertFalse(compra.anulada_por_factura, 'Una devolución no deja libre el número de la factura')
        self.assertEqual((self.saldo(self.cliente), self.saldo(self.padrino)), (0, 0),
                         'Ni un punto de la compra, ni el referido que había pagado')
        self.assertFalse(self.cliente.dcasa_referido_pagado_en)
        self.assertFalse(self.cliente._dcasa_compras_con_puntos(), 'Ya no cuenta como «ya compró»')
        for socio in (self.cliente, self.padrino):
            self.assertEqual(self.saldo(socio), sum(self.movimientos(socio).mapped('puntos')))


@tagged('post_install', '-at_install')
class TestCandadoDeMisionesYDevoluciones(AuditoriaCommon):

    def test_comprar_pedir_el_premio_y_devolver_la_compra_ya_no_abre_el_candado(self):
        socia = self.socio_con_misiones()
        self.assertEqual((self.saldo(socia), socia._dcasa_saldo_canjeable()), (1000, 0))
        factura = self.factura(socia, precio=20.0)    # $21.40: 21 puntos y el candado se abre
        self.assertEqual(socia._dcasa_saldo_canjeable(), 1021)
        canje = self.Canje._pedir(socia, self.diez)
        self.nota_de_credito(factura)
        self.assertEqual(canje.estado, 'cancelado', 'El premio pendiente ya no tenía con qué: se cancela solo')
        self.assertIn('Ya no te alcanzaban', canje.cerrado_motivo)
        self.assertEqual((self.saldo(socia), socia._dcasa_saldo_canjeable()), (1000, 0))
        self.assertEqual(self.saldo(socia), sum(self.movimientos(socia).mapped('puntos')))
        # Y no se cobra en ninguna venta.
        orden = self.env['sale.order'].with_user(self.vendedora).create({
            'partner_id': socia.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        with self.assertRaises(UserError):
            self.env['dcasa.cobrar.premio.wizard'].with_user(self.vendedora).create({
                'order_id': orden.id, 'codigo': canje.codigo}).action_confirmar()
        # Gerencia se entera: nota en la ficha y aviso a su bandeja.
        self.assertIn(canje.codigo, self.notas_de(socia))
        avisos = self.env['mail.message'].sudo().search([
            ('model', '=', 'res.partner'), ('res_id', '=', socia.id), ('message_type', '=', 'user_notification'),
            ('partner_ids', 'in', self.gerente.partner_id.ids)])
        self.assertTrue(avisos, 'A cada persona de Gerencia le llega el aviso')

    def test_si_ya_habia_gastado_los_puntos_de_misiones_gerencia_recibe_el_aviso(self):
        socia = self.socio_con_misiones('6311-0002')
        factura = self.factura(socia, precio=20.0)
        canje = self.Canje._pedir(socia, self.diez)
        canje.with_user(self.vendedora).action_entregar()
        self.nota_de_credito(factura)
        self.assertEqual(canje.estado, 'entregado', 'Lo entregado no se deshace solo')
        self.assertEqual((self.saldo(socia), socia._dcasa_saldo_canjeable()), (0, 0))
        self.assertIn('1,000 puntos de misiones', self.notas_de(socia))

    def test_un_premio_no_se_entrega_si_sus_puntos_ya_no_lo_respaldan(self):
        self.dar(self.padrino, 1000)
        canje = self.Canje._pedir(self.padrino, self.diez)
        self.Mov._asentar(self.padrino, 'ajuste', -200, 'prueba', motivo='Se le quitaron puntos después de pedirlo')
        with self.assertRaisesRegex(UserError, 'ya no se puede entregar'):
            canje.with_user(self.vendedora).action_entregar()
        orden = self.venta_con_premio(self.padrino, canje)
        with self.assertRaisesRegex(UserError, 'ya no se puede entregar'):
            orden.with_user(self.vendedora).action_confirm()
        self.assertEqual(canje.estado, 'solicitado')
        self.dar(self.padrino, 200)
        canje.with_user(self.vendedora).action_entregar()
        self.assertEqual(canje.estado, 'entregado')

    def test_a_un_socio_suspendido_no_se_le_entrega(self):
        self.dar(self.padrino, 1000)
        canje = self.Canje._pedir(self.padrino, self.diez)
        self.padrino.dcasa_socio_estado = 'suspendido'
        with self.assertRaisesRegex(UserError, 'suspendido'):
            canje.with_user(self.vendedora).action_entregar()
        self.assertEqual(canje.estado, 'solicitado')

    def test_la_espera_esta_apagada_en_puntos_json_y_si_la_duena_la_enciende_se_respeta(self):
        reglas = R.cargar_reglas()
        self.assertIn('diasDeEsperaTrasLaPrimeraCompra', reglas['misiones']['candado'])
        self.assertIsNone(reglas['misiones']['candado']['diasDeEsperaTrasLaPrimeraCompra'],
                          'La cifra la decide la dueña')
        self.assertIsNone(self.Canje._espera_de_misiones(reglas))
        socia = self.socio_con_misiones('6311-0003')
        factura = self.factura(socia, precio=20.0)
        reglas['misiones']['candado']['diasDeEsperaTrasLaPrimeraCompra'] = 30
        with patch('odoo.addons.dcasa_socios.models.reglas.cargar_reglas', return_value=reglas):
            with self.assertRaisesRegex(UserError, '30 días'):
                self.Canje._pedir(socia, self.diez)
            factura.dcasa_compra_ids.sudo().write({'registrada_en': fields.Datetime.now() - timedelta(days=31)})
            self.assertEqual(self.Canje._pedir(socia, self.diez).estado, 'solicitado')


@tagged('post_install', '-at_install')
class TestPadrinoQueQuedaDebiendo(AuditoriaCommon):

    def setUp(self):
        super().setUp()
        self.cliente.write({'dcasa_referido_por_id': self.padrino.id})
        self.del_invitado = self.factura()    # el padrino gana 500
        self.assertEqual(self.saldo(self.padrino), 500)

    def test_si_ya_gasto_el_bono_queda_debiendo_y_no_canjea_hasta_reponerlo(self):
        canje = self.Canje._pedir(self.padrino, self.cinco)
        canje.with_user(self.vendedora).action_entregar()
        self.nota_de_credito(self.del_invitado)
        self.assertEqual(self.saldo(self.padrino), -500, 'El libro puede quedar en negativo: debe esos puntos')
        self.assertEqual(self.padrino._dcasa_saldo_canjeable(), 0)
        with self.assertRaises(UserError):
            self.Canje._pedir(self.padrino, self.cinco)
        self.assertIn('debiendo 500 puntos', self.notas_de(self.padrino))
        # Gerencia lo ve en «Socios por puntos › Deben puntos».
        self.assertIn(self.padrino.id, self.env['dcasa.socio.ranking'].search([('saldo', '<', 0)]).ids)
        # Con sus compras lo repone: 107 puntos de una compra suya todavía no alcanzan para nada.
        self.factura(self.padrino)
        self.assertEqual((self.saldo(self.padrino), self.padrino._dcasa_saldo_canjeable()), (-393, 0))

    def test_si_el_premio_seguia_pendiente_se_cancela_y_no_debe_nada(self):
        canje = self.Canje._pedir(self.padrino, self.cinco)
        self.nota_de_credito(self.del_invitado)
        self.assertEqual(canje.estado, 'cancelado')
        self.assertEqual(self.saldo(self.padrino), 0)
        self.assertIn('de su invitado', self.notas_de(self.padrino))


@tagged('post_install', '-at_install')
class TestRelojDelPrograma(AuditoriaCommon):

    def test_si_un_paso_falla_los_demas_corren(self):
        self.factura(self.padrino)
        hoy = fields.Datetime.context_timestamp(self.env['res.partner'].with_context(tz='America/Panama'),
                                                fields.Datetime.now())
        self.padrino.dcasa_cumple = hoy.strftime('%m-%d')
        antes = self.saldo(self.padrino)
        with patch.object(type(self.Canje), '_vencer_codigos', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_socios.models.dcasa_canje', level='ERROR'):
            self.Canje._cron_programa()
        self.assertEqual(self.saldo(self.padrino), antes + R.cargar_reglas()['cumpleanos']['puntos'],
                         'El regalo de cumpleaños se dio aunque fallara el paso de vencer códigos')

    def test_quien_nacio_el_29_de_febrero_recibe_su_regalo_el_28_si_el_ano_no_es_bisiesto(self):
        self.factura(self.padrino)
        self.padrino.dcasa_cumple = '02-29'
        mediodia = dict(hour=17)    # las 12 del día en Panamá
        felicitar = self.Canje._felicitar_a_los_de_hoy
        self.assertFalse(felicitar(datetime(2027, 2, 27, **mediodia)))
        self.assertEqual(felicitar(datetime(2027, 2, 28, **mediodia)), self.padrino)
        self.assertFalse(felicitar(datetime(2027, 3, 1, **mediodia)), 'Una sola vez en el año')
        self.assertFalse(felicitar(datetime(2028, 2, 28, **mediodia)), 'En un año bisiesto, su día')
        self.assertEqual(felicitar(datetime(2028, 2, 29, **mediodia)), self.padrino)


@tagged('post_install', '-at_install')
class TestLoQuePuedeUsarEnLaVentaYLaFactura(AuditoriaCommon):

    def test_la_cotizacion_dice_lo_que_puede_usar_solo_cuando_no_es_su_saldo(self):
        socia = self.socio_con_misiones('6311-0004')
        orden = self.env['sale.order'].with_user(self.vendedora).create({'partner_id': socia.id})
        self.assertEqual((orden.dcasa_socio_saldo, orden.dcasa_socio_canjeable, orden.dcasa_socio_con_candado),
                         (1000, 0, True))
        self.dar(self.padrino, 300)
        normal = self.env['sale.order'].with_user(self.vendedora).create({'partner_id': self.padrino.id})
        self.assertEqual((normal.dcasa_socio_canjeable, normal.dcasa_socio_con_candado), (300, False))
        sin_ficha = self.env['sale.order'].with_user(self.vendedora).create({'partner_id': self.cliente.id})
        self.assertFalse(sin_ficha.dcasa_socio_con_candado)

    def test_la_factura_impresa_tambien(self):
        from html import unescape
        socia = self.socio_con_misiones('6311-0005')
        factura = self.factura(socia, pagar=False)
        self.assertEqual(factura._dcasa_socios_factura()['canjeable'], 0)
        html = unescape(self.env['ir.actions.report']._render_qweb_html('account.report_invoice', factura.ids)[0]
                        .decode())
        self.assertIn('Tu saldo hoy: <strong>1000</strong>', html)
        self.assertIn('Puedes usar hoy: <strong>0</strong>', html)
        self.dar(self.padrino, 300)
        normal = self.factura(self.padrino, pagar=False)
        html = unescape(self.env['ir.actions.report']._render_qweb_html('account.report_invoice', normal.ids)[0]
                        .decode())
        self.assertNotIn('Puedes usar hoy', html)


@tagged('post_install', '-at_install')
class TestSinCifraNoHayCanjeDeVendedores(VendedoresCommon):

    def test_sin_las_horas_del_codigo_no_se_inventan_72(self):
        premio = self.env['dcasa.premio'].create({
            'name': 'Cama box Twin', 'tipo': 'producto', 'puntos': 1500, 'valor': 39.99, 'costo': 14.0,
            'para_vendedores': True})
        empleado = self.vendedor('Elena Empleada', '8-555-556', '6100-0056', tipo='empleado')
        self.dar_puntos_disponibles(empleado, 2000)
        self.reglas['vendedores']['canje']['vigenciaDelCodigoHoras'] = None
        with self.assertRaisesRegex(UserError, 'todavía no está configurado'):
            self.env['dcasa.vend.canje']._pedir(empleado, premio)
        self.assertEqual(empleado.dcasa_vend_saldo, 2000, 'No se movió ni un punto')
        self.reglas['vendedores']['canje']['vigenciaDelCodigoHoras'] = 48
        canje = self.env['dcasa.vend.canje']._pedir(empleado, premio)
        self.assertEqual(canje.expira_en - canje.solicitado_en, timedelta(hours=48))
