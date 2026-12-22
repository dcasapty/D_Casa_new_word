"""Auditoría del paquete (2026-12-22): pruebas que DEMUESTRAN defectos. Cada una afirma lo que debería pasar."""
from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from .common import AHORA
from .test_envio_conversaciones import CERCA, EnvioChatCase
from .test_pago_wa import PagoWaCase
from .test_venta_propia import VentaPropiaCase


@tagged('post_install', '-at_install')
class TestAuditoriaPagos(PagoWaCase):

    def pagos(self, factura):
        return factura._get_reconciled_payments()

    def test_a1_la_misma_foto_no_se_cobra_dos_veces_whatsapp(self):
        """El cliente abona la mitad; Caja registra ESE abono en la factura («Pagar»). La misma foto vuelve a preguntar
        por la otra mitad y el «1» la da por pagada: entró 1 vez, quedan 2 pagos."""
        _c, _o, factura = self.preguntado()
        mitad = round(factura.amount_total / 2, 2)
        self.cobra_caja(factura, monto=mitad)
        self.assertEqual(self.contesta('1'), 'monto_cambio')
        self.pasa(seconds=30)
        self.contesta('1')
        self.assertEqual(len(self.pagos(factura)), 1)

    def test_a1c_abono_antes_de_que_salga_la_pregunta(self):
        """Peor: Caja registró el abono antes de preguntar. La PRIMERA pregunta ya sale por la otra mitad."""
        _c, _o, factura = self.comprobante()
        self.cobra_caja(factura, monto=round(factura.amount_total / 2, 2))
        self.vuelta()
        self.pasa(seconds=30)
        self.contesta('1')
        self.assertEqual(len(self.pagos(factura)), 1)

    def test_a1d_dos_fotos_del_mismo_abono(self):
        """Dos mensajes con la misma transferencia: Caja valida una por la mitad; la otra pregunta por el resto."""
        caso, orden, factura, mensaje = self.preparar()
        uno = self.a_caja(caso, mensaje, orden, 'yappy')
        dos = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden, 'yappy')
        self.valida_caja(uno, monto=round(factura.amount_total / 2, 2))
        self.vuelta()
        self.pasa(seconds=30)
        self.assertEqual(self.viva().comprobante_id, dos)
        self.contesta('1')
        self.assertEqual(len(self.pagos(factura)), 1)

    def test_a1e_tambien_en_el_inicio(self):
        comprobante, _o, factura = self.comprobante()
        self.env['dcasa.za.ajustes'].obtener().pagos_inicio_activo = True
        self.cobra_caja(factura, monto=round(factura.amount_total / 2, 2))
        comprobante.with_user(self.caja).inicio_si_entro(comprobante.id, factura.amount_residual)
        self.assertEqual(len(self.pagos(factura)), 1)

    def test_a2_el_dos_se_atrasa_y_el_uno_del_motivo_registra_el_pago(self):
        """Odoo no contestó cuando llegó el «2» (quedó en la cola del puente); el «1» («No aparece en Yappy») entra
        antes."""
        comprobante, orden, _f = self.preguntado()
        dos = fields.Datetime.now().replace(microsecond=0)
        self.pasa(seconds=40)
        self.contesta('1')
        self.contesta('2', ts=dos)
        self.assertSinPago(comprobante, orden)

    def test_a3_el_validador_no_valida_su_propia_compra(self):
        comprobante, orden, factura = self.comprobante()
        self.jorge.sudo().partner_id = orden.partner_id
        self.assertEqual(self.jorge.partner_id, orden.partner_id)
        self.vuelta()
        self.pasa(seconds=30)
        self.contesta('1')
        self.assertSinPago(comprobante, orden)

    def test_a4_se_arrepiente_en_el_motivo(self):
        comprobante, _o, _f = self.preguntado()
        self.contesta('2')
        self.pasa(seconds=5)
        self.contesta('Perdón, sí entró')
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_a6_con_un_pago_en_linea_en_curso(self):
        comprobante, orden, factura = self.preguntado()
        proveedor = self.env['payment.provider'].sudo().with_context(active_test=False).search([], limit=1)
        metodo = self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1)
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'reference': 'AUD-1',
            'state': 'pending', 'sale_order_ids': [(6, 0, orden.ids)]})
        self.assertTrue(orden._dcasa_pago_en_curso())
        self.contesta('1')
        self.assertSinPago(comprobante, orden)




@tagged('post_install', '-at_install')
class TestAuditoriaEnvio(EnvioChatCase):

    def test_b1_enlace_de_pago_viejo_cobra_sin_el_envio(self):
        """El enlace de pago ya salió con el envío sumado; el cliente marca su casa en una zona sin tarifa: el envío
        sale solo de la cotización y el MISMO enlace le cobra menos, sin que nadie lo confirme."""
        self.panel(self.persona_za).envio_poner_ubicacion(self.conv.id, f'{CERCA[0]}, {CERCA[1]}')
        lugar = self.cliente.dcasa_ubic_lugar_id
        self.panel().envio_poner_entrega(self.conv.id, self.orden.id, 'domicilio', lugar_id=lugar.id)
        self.za_ajustes.sudo().enlace_pago_vendedoras = True
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True)
        self.assertTrue(r['enviado'], r)
        antes = self.orden.amount_total
        _r, tarjeta = self.pedir(self.orden)
        self.sin_tarifa()
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.orden.invalidate_recordset()
        self.assertFalse(self.orden._has_to_be_paid() and self.orden.amount_total < antes)

    def test_b2_uno_express_sin_precio_se_confirma(self):
        self.panel().envio_poner_entrega(self.conv.id, self.orden.id, 'uno_express')
        self.assertTrue(self.orden._dcasa_uno_express_por_confirmar())
        self.orden.with_user(self.vendedora).action_confirm()
        self.assertNotEqual(self.orden.state, 'sale')

    def test_b3_la_cotizacion_cambio_de_cliente_mientras_marcaba(self):
        _r, tarjeta = self.pedir(self.orden)
        otro = self.Partner.create({'name': 'Otro Cliente Aud', 'phone': '6123-0000'})
        self.orden.sudo().write({'partner_id': otro.id, 'partner_shipping_id': otro.id, 'partner_invoice_id': otro.id})
        antes = self.orden.amount_total
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertEqual((self.orden.amount_total, self.orden.partner_shipping_id), (antes, otro))



@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAuditoriaComision(VentaPropiaCase):

    def test_c1_mensaje_sin_persona_y_la_venta_es_de_ella(self):
        """Juan en modo Zona le escribió, el caso no tiene persona y ella cotizó: la venta es suya."""
        partner, _conv, _lead, caso = self.caso_nuevo('Sin Persona', '61700031')
        caso.sudo().persona_id = False
        self.la_zona_le_escribio(caso, autor='bot')
        factura = self.vendida(self.cotizacion(partner, self.persona))
        venta = self.activas(factura)
        self.assertEqual(venta.persona_id, self.persona)
