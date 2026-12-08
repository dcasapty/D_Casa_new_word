"""La medición frente a lo que podría torcer el dinero (revisión adversarial de dinero, 2026-12-07).

Cada prueba fue escrita primero contra el código anterior (falla) y pasa con el arreglo:

* C1: la persona de la Zona puede escribir ``payment_state`` en su propia factura: sin un pago REAL conciliado no hay
  atribución, ni comisión, y una atribución cuyo pago ya no es real se anula.
* A1: «la cerró la Zona» solo vale si el caso es del mismo cliente de la venta.
* A2: pago único = pago en dos (la comisión espera a que el cierre dé la entrega y se divide igual).
* M1: un caso descartado que paga queda como dato, sin comisión y con aviso a Gerencia.
* M4: un cliente propio no «recupera» cotizaciones de una vendedora.
* B3: una nota de crédito suelta, conciliada contra la factura, resta.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase


class DineroCase(CierreCase):
    """Los flujos reales del cierre (cotizar, confirmar, facturar, cobrar como Caja) con la medición encendida."""

    def setUp(self):
        super().setUp()
        self.Atribucion = self.env['dcasa.za.atribucion']
        self.Libro = self.env['dcasa.za.comision.movimiento']

    def cifras(self, comision=0.0, reparto=0.0, bono=0.0, dividir_entrega=True):
        return self.env['dcasa.za.comision.reglas'].with_user(self.gerente).create({
            'comision_pct': comision, 'reparto_pct': reparto, 'bono_pct': bono, 'dividir_entrega': dividir_entrega})

    def telegram(self, *usuarios):
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': str(n) * 3})
        parche = patch.object(type(Enlace), '_enviar',
                              lambda _e, chat_id, texto, botones=None: enviados.append((chat_id, texto)) or {'ok': 1})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados

    def vender(self, nombre, celular):
        """Un cliente de la Zona con su cotización confirmada y facturada (todavía sin pagar)."""
        partner, _conv, _lead, caso = self.caso_de_persona(nombre, celular)
        self.za.za_enviar(caso.id, 'Buenos días, ¿pudiste ver la cama?')
        orden = self.confirmada(self.cotizada(caso))
        factura = self.facturada(orden)
        return partner, caso, orden, factura

    def la_venta(self, factura):
        return self.Atribucion.sudo().search([('move_id', '=', factura.id), ('estado', '=', 'activa')])

    def nota_suelta(self, partner, precio):
        """Una nota de crédito de cliente publicada que NO viene de «Revertir» (sin ``reversed_entry_id``)."""
        nota = self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': partner.id, 'invoice_date': fields.Date.today(),
            'invoice_line_ids': [(0, 0, {'product_id': self.cama.id, 'quantity': 1, 'price_unit': precio})]})
        nota.action_post()
        return nota

    def forjar_pagada(self, factura, estado_real):
        """Deja ``payment_state = 'paid'`` guardado sin que haya pago: lo que consigue quien puede escribir en su propia
        factura (aquí directo en la base, para que Odoo no lo vuelva a calcular encima)."""
        self.env.flush_all()
        factura.invalidate_recordset()
        self.assertEqual(factura.payment_state, estado_real)
        self.env.cr.execute("UPDATE account_move SET payment_state = 'paid' WHERE id = %s", [factura.id])
        factura.invalidate_recordset(['payment_state'])

    def conciliar(self, *asientos):
        lineas = self.env['account.move.line']
        for asiento in asientos:
            lineas |= asiento.line_ids.filtered(
                lambda linea: linea.account_id.account_type == 'asset_receivable' and not linea.reconciled)
        lineas.reconcile()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElPagoTieneQueSerReal(DineroCase):
    """C1: ``payment_state`` solo no basta."""

    def test_payment_state_escrito_a_mano_no_atribuye_ni_da_comision(self):
        self.cifras(comision=5.0)
        _p, caso, _orden, factura = self.vender('Marta Falsa', '61040001')
        self.assertEqual(factura.payment_state, 'not_paid')   # (se calcula antes de escribirlo a mano)
        factura.sudo().write({'payment_state': 'paid'})   # lo que haría quien tiene permiso sobre su propia factura
        self.assertEqual(factura.payment_state, 'paid', 'la escritura a mano quedó')
        self.assertFalse(self.Atribucion._atribuir_factura(factura), 'sin un pago real no hay venta de la Zona')
        self.assertEqual(self.Atribucion._atribuir_pendientes(), 0)
        factura.sudo().write({'payment_state': 'paid', 'amount_residual': 0.0, 'amount_residual_signed': 0.0})
        self.assertFalse(self.Atribucion._atribuir_factura(factura), 'ni escribiendo también el saldo')
        self.assertFalse(self.la_venta(factura))
        self.assertFalse(self.Libro.sudo().search([('caso_id', '=', caso.id)]), 'ni un centavo de comisión')

    def test_un_pago_parcial_real_mas_un_payment_state_falso_tampoco_alcanza(self):
        _p, _caso, _orden, factura = self.vender('Marta Parcial', '61040002')
        self.cobra_caja(factura, monto=160.50)
        self.forjar_pagada(factura, 'partial')
        self.assertEqual(factura.payment_state, 'paid')
        self.assertFalse(self.Atribucion._atribuir_factura(factura), 'lo conciliado no cubre la factura')

    def test_una_nota_de_credito_sola_no_es_un_pago(self):
        partner, _caso, _orden, factura = self.vender('Marta Nota', '61040003')
        nota = self.nota_suelta(partner, 50.0)
        self.conciliar(factura, nota)
        self.forjar_pagada(factura, 'partial')   # y alguien escribe además el estado
        self.assertEqual(factura.payment_state, 'paid')
        self.assertFalse(self.Atribucion._atribuir_factura(factura), 'una nota de crédito no es un cobro')

    def test_un_pago_real_completo_sigue_atribuyendo(self):
        self.cifras(comision=5.0)
        _p, _caso, _orden, factura = self.vender('Marta Real', '61040004')
        self.cobra_caja(factura)
        venta = self.la_venta(factura)
        self.assertEqual((len(venta), venta.neto_centavos), (1, 30000))

    def test_si_el_pago_deja_de_ser_real_la_venta_se_anula(self):
        self.cifras(comision=5.0, dividir_entrega=False)
        _p, caso, _orden, factura = self.vender('Marta Revertida', '61040005')
        self.cobra_caja(factura)
        venta = self.la_venta(factura)
        self.assertEqual(sum(self.Libro.sudo().search([('atribucion_id', '=', venta.id)]).mapped('centavos')), 1500)
        # Se quita el pago de verdad y se deja el payment_state escrito a mano
        factura.line_ids.remove_move_reconcile()
        self.forjar_pagada(factura, 'not_paid')
        self.assertEqual(factura.payment_state, 'paid')
        self.assertEqual(self.Atribucion._revisar_pagos(), 1)
        self.assertEqual(venta.estado, 'anulada')
        self.assertEqual(sum(self.Libro.sudo().search([('atribucion_id', '=', venta.id)]).mapped('centavos')), 0,
                         'la comisión se devolvió con asientos contrarios')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElCasoTieneQueSerDelCliente(DineroCase):
    """A1: la marca ``dcasa_za_caso_id`` del pedido no basta."""

    def test_el_pedido_de_otro_cliente_marcado_con_un_caso_no_se_atribuye_a_ese_caso(self):
        self.cifras(comision=5.0)
        _p, caso, _orden, _factura = self.vender('Marta Dueña', '61040010')
        ajeno = self.Partner.create({'name': 'Cliente Ajeno', 'phone': '+507 6104-0011', 'email': 'ajeno@example.com'})
        pedido = self.env['sale.order'].create({
            'partner_id': ajeno.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': 300.0})]})
        pedido.sudo().write({'dcasa_za_caso_id': caso.id})   # la persona lo escribió a mano
        pedido.sudo().action_confirm()
        factura = pedido.sudo()._create_invoices()
        factura.action_post()
        # El cierre de esa venta ajena falla adentro y queda en el registro; el pago sigue.
        with self.assertLogs('odoo.addons.dcasa_zona_ataque.models.cierre_pago', 'ERROR'):
            self.cobra_caja(factura)
        self.assertFalse(self.la_venta(factura), 'una venta ajena no se le atribuye a la Zona por esa marca')
        self.assertFalse(self.Libro.sudo().search([('caso_id', '=', caso.id)]))

    def test_el_pedido_del_mismo_cliente_si_cuenta(self):
        _p, caso, _orden, factura = self.vender('Marta Misma', '61040012')
        self.cobra_caja(factura)
        self.assertEqual(self.la_venta(factura).caso_id, caso)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPagoUnicoIgualADosPagos(DineroCase):
    """A2: $300 sin ITBMS, comisión 5 %, reparto 50 %: la Zona gana $7.50 y la vendedora $7.50, sea cual sea el pago."""

    def pagar(self, factura, en_dos):
        if en_dos:
            self.cobra_caja(factura, monto=160.50)   # el primer abono es de al menos la mitad
            self.cobra_caja(factura)
        else:
            self.cobra_caja(factura)

    def mirar(self, nombre, celular, en_dos):
        _p, caso, _orden, factura = self.vender(nombre, celular)
        self.pagar(factura, en_dos)
        venta = self.la_venta(factura)
        libro = self.Libro.sudo().search([('atribucion_id', '=', venta.id), ('componente', '=', 'comision')])
        return caso, venta, sum(libro.mapped('centavos'))

    def test_un_pago_y_dos_pagos_dan_lo_mismo(self):
        self.cifras(comision=5.0, reparto=50.0)
        caso1, unico, libro1 = self.mirar('Pago Unico', '61040020', en_dos=False)
        caso2, doble, libro2 = self.mirar('Pago Doble', '61040021', en_dos=True)
        for caso, venta, libro in ((caso1, unico, libro1), (caso2, doble, libro2)):
            self.assertEqual(venta.neto_centavos, 30000)
            self.assertTrue(caso.entrega_id, 'el cierre le dio la entrega a una vendedora')
            self.assertEqual(venta.vendedora_id, caso.entrega_id)
            self.assertEqual(venta.calculo['resultado']['dividida'], True)
            self.assertEqual((libro, venta.vendedora_parte_centavos), (750, 750))
            self.assertEqual(venta.comision_estado, 'calculada')

    def test_la_comision_espera_a_que_el_cierre_de_la_entrega_y_se_calcula_sola_al_darla(self):
        self.cifras(comision=5.0, reparto=50.0)
        _p, caso, _orden, factura = self.vender('Espera Entrega', '61040022')
        # Sin el cierre (se simula que no ha corrido): la venta se atribuye pero la comisión espera.
        with patch.object(type(caso), '_al_cerrarse_la_venta', lambda self, orden: None):
            self.cobra_caja(factura)
        venta = self.la_venta(factura)
        self.assertEqual((venta.comision_estado, venta.vendedora_id), ('pendiente', self.env['res.users']))
        self.assertFalse(self.Libro.sudo().search([('atribucion_id', '=', venta.id)]), 'nada asentado todavía')
        # Ahora corre el cierre: da la entrega y la comisión se calcula con la vendedora
        orden = factura.invoice_line_ids.sale_line_ids.order_id
        caso._al_cerrarse_la_venta(orden)
        self.assertEqual(venta.comision_estado, 'calculada')
        self.assertEqual(venta.vendedora_id, caso.entrega_id)
        self.assertEqual(sum(self.Libro.sudo().search([('atribucion_id', '=', venta.id)]).mapped('centavos')), 750)

    def test_si_el_cierre_nunca_corre_a_las_24_horas_se_calcula_con_lo_que_haya(self):
        self.cifras(comision=5.0, reparto=50.0)
        _p, caso, _orden, factura = self.vender('Nunca Cierra', '61040023')
        with patch.object(type(caso), '_al_cerrarse_la_venta', lambda self, orden: None):
            self.cobra_caja(factura)
        venta = self.la_venta(factura)
        self.assertEqual(venta.comision_estado, 'pendiente')
        self.assertEqual(self.Atribucion._calcular_pendientes(), 0, 'dentro del día todavía espera')
        with freeze_time('2026-12-08 16:00:00'):
            self.assertEqual(self.Atribucion._calcular_pendientes(), 1)
        self.assertEqual(venta.comision_estado, 'calculada')
        self.assertFalse(venta.calculo['resultado']['dividida'], 'sin vendedora no hay con quién dividir')

    def test_el_aviso_de_la_venta_sale_con_la_comision_ya_calculada(self):
        enviados = self.telegram(self.gerente)
        self.cifras(comision=5.0, reparto=50.0)
        _p, _caso, _orden, factura = self.vender('Aviso Calculado', '61040024')
        self.cobra_caja(factura)
        self.Atribucion._cron_medicion()
        textos = [texto for _chat, texto in enviados if 'Venta de la Zona de Ataque' in texto]
        self.assertEqual(len(textos), 1)
        self.assertIn('Comisión de la Zona: $7.50', textos[0])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElCasoDescartadoQuePaga(DineroCase):
    """M1: la venta queda como dato, sin comisión, con aviso a Gerencia."""

    def test_una_venta_de_un_caso_descartado_no_da_comision_y_avisa_a_gerencia(self):
        enviados = self.telegram(self.gerente)
        self.cifras(comision=5.0, reparto=50.0, bono=1.0)
        _p, caso, _orden, factura = self.vender('Marta Descartada', '61040030')
        caso.sudo()._terminar('perdido', 'pantalla', self.persona, motivo='otro')
        with patch.object(type(caso), '_al_cerrarse_la_venta', lambda self, orden: None):
            self.cobra_caja(factura)
        venta = self.la_venta(factura)
        self.assertEqual(venta.caso_id, caso, 'la venta sí se atribuye, como dato')
        self.assertEqual(venta.comision_estado, 'descartado')
        self.assertFalse(self.Libro.sudo().search([('caso_id', '=', caso.id)]), 'ni comisión ni bono')
        self.assertEqual((venta.zona_comision_centavos, venta.zona_bono_centavos), (0, 0))
        self.Atribucion._cron_medicion()
        avisos = [texto for _chat, texto in enviados if 'caso descartado' in texto]
        self.assertEqual(len(avisos), 1, 'Gerencia recibe el aviso una sola vez')
        self.assertIn('Venta pagada de un caso descartado', avisos[0])
        self.assertIn('Marta Descartada', avisos[0])
        self.assertIn('sin comisión', avisos[0])
        self.Atribucion._cron_medicion()
        self.assertEqual(len([t for _c, t in enviados if 'caso descartado' in t]), 1)

    def test_una_devolucion_de_esa_venta_no_toca_el_libro(self):
        self.cifras(comision=5.0)
        _p, caso, _orden, factura = self.vender('Descartada Devuelve', '61040031')
        caso.sudo()._terminar('perdido', 'pantalla', self.persona, motivo='otro')
        with patch.object(type(caso), '_al_cerrarse_la_venta', lambda self, orden: None):
            self.cobra_caja(factura)
        venta = self.la_venta(factura)
        venta._anular('prueba')
        self.assertFalse(self.Libro.sudo().search([('caso_id', '=', caso.id)]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElClientePropioNoRecupera(DineroCase):
    """M4: lo que ya estaba cotizado con una vendedora no es «recuperado» por la Zona si el cliente es propio."""

    def venta_con_cotizacion_vieja(self, partner, caso):
        with freeze_time('2026-12-07 14:00:00'):   # la cotización es de ANTES de que el caso pasara a la Zona (15:00)
            vieja = self.env['sale.order'].create({
                'partner_id': partner.id, 'user_id': self.vendedora.id,
                'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': 300.0})]})
        vieja.sudo().action_confirm()
        factura = vieja.sudo()._create_invoices()
        factura.action_post()
        self.cobra_caja(factura)
        return self.la_venta(factura)

    def test_un_cliente_propio_con_cotizacion_de_una_vendedora_no_cuenta_como_recuperado(self):
        partner = self.Partner.create({'name': 'Rita Propia', 'phone': '+507 6104-0040', 'email': 'rita@example.com'})
        caso = self.Caso._abrir(partner, 'propio', ingreso_por='persona', origen='propio', usuario=self.persona,
                                canal='pantalla', persona=self.persona)
        venta = self.venta_con_cotizacion_vieja(partner, caso)
        self.assertEqual(venta.origen, 'propio')
        self.assertFalse(venta.recupera_cotizacion)

    def test_un_cliente_de_sofia_con_cotizacion_vieja_si_cuenta(self):
        partner, conv, lead = self.cliente('Marta Vieja', '61040041', temperatura=CRM.CALIENTE)
        caso = self.pasar(partner, conv, lead, persona=self.persona)
        venta = self.venta_con_cotizacion_vieja(partner, caso)
        self.assertTrue(venta.recupera_cotizacion)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLasNotasDeCreditoSueltas(DineroCase):
    """B3: una nota de crédito suelta, conciliada contra la factura de la venta, resta."""

    def test_la_nota_suelta_conciliada_resta_de_lo_vendido_y_de_la_comision(self):
        self.cifras(comision=5.0, dividir_entrega=False)
        partner, caso, _orden, factura = self.vender('Marta Nota Suelta', '61040050')
        nota = self.nota_suelta(partner, 50.0)   # $50 sin ITBMS: $53.50 con ITBMS
        self.assertFalse(nota.reversed_entry_id, 'es una nota suelta')
        self.cobra_caja(factura, monto=factura.amount_total - nota.amount_total)
        self.assertFalse(self.la_venta(factura), 'todavía falta cubrir la factura')
        self.conciliar(factura, nota)
        venta = self.la_venta(factura)
        self.assertEqual((venta.neto_centavos, venta.devuelto_centavos, venta.neto_final_centavos),
                         (30000, 5000, 25000))
        self.assertEqual(sum(self.Libro.sudo().search([('atribucion_id', '=', venta.id)]).mapped('centavos')), 1250,
                         'la comisión es sobre lo que quedó vendido ($250)')
