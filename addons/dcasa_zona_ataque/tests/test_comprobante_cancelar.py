"""Cancelar un pedido con un comprobante de pago por validar (auditoría Baby Caleb, 2026-12-10, punto 2).

El cliente de la Zona mandó su comprobante a Caja y el pedido se cancela (la vendedora, Brian o un cron de cotizaciones
vencidas): el comprobante se quedaba pegado a un pedido cancelado, Caja no podía validarlo y nadie se enteraba. Ahora
un pedido con un comprobante «Por validar» NO se cancela hasta que Caja lo valida o lo rechaza, con un mensaje claro, y
el comprobante nunca se borra. Los cron de cotizaciones vencidas ni lo intentan (no dejan un error en el registro).
"""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models.sale_origen import hoy_en_panama
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import SALUDO, ComprobanteCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCancelarConComprobante(ComprobanteCase):

    def con_comprobante(self, confirmada=True):
        """Un pedido (confirmado o todavía cotización) cuyo comprobante ya está en Caja, «Por validar»."""
        partner, conv, lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        if confirmada:
            self.confirmada(orden)
        self.za.za_enviar(caso.id, SALUDO)
        mensaje = self.del_cliente_con_comprobante(caso)
        return caso, orden, self.a_caja(caso, mensaje, orden)

    def rechaza(self, comprobante, motivo):
        accion = comprobante.with_user(self.caja).action_rechazar()
        self.env['dcasa.za.comprobante.rechazar'].with_user(self.caja).with_context(
            **accion['context']).create({'motivo': motivo}).action_confirmar()

    def test_no_se_cancela_una_cotizacion_con_comprobante_por_validar(self):
        _caso, orden, comprobante = self.con_comprobante(confirmada=False)
        self.assertIn(orden.state, ('draft', 'sent'))
        with self.assertRaisesRegex(UserError, 'comprobante'):
            orden.action_cancel()
        orden.invalidate_recordset()
        self.assertIn(orden.state, ('draft', 'sent'), 'la cotización sigue abierta')
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_tampoco_una_venta_confirmada_ni_por_el_camino_interno(self):
        _caso, orden, comprobante = self.con_comprobante()
        self.assertEqual(orden.state, 'sale')
        for cancelar in (orden.action_cancel, orden._action_cancel, orden.sudo()._action_cancel):
            with self.assertRaisesRegex(UserError, 'comprobante'):
                cancelar()
        self.assertEqual((orden.state, comprobante.estado), ('sale', 'pendiente'))

    def test_el_mensaje_dice_que_pedido_y_que_hacer(self):
        _caso, orden, _comprobante = self.con_comprobante(confirmada=False)
        with self.assertRaises(UserError) as error:
            orden.action_cancel()
        mensaje = str(error.exception)
        self.assertIn(orden.name, mensaje)
        self.assertIn('Caja', mensaje)
        self.assertIn('Comprobantes de la Zona', mensaje)

    def test_el_comprobante_nunca_se_pierde_aunque_se_intente_cancelar(self):
        caso, orden, comprobante = self.con_comprobante(confirmada=False)
        adjuntos = comprobante.sudo().adjunto_ids
        self.assertTrue(adjuntos)
        with self.assertRaises(UserError):
            orden.action_cancel()
        comprobante.invalidate_recordset()
        self.assertTrue(comprobante.exists())
        self.assertEqual((comprobante.orden_id, comprobante.caso_id, comprobante.estado), (orden, caso, 'pendiente'))
        self.assertEqual(comprobante.sudo().adjunto_ids, adjuntos)
        self.assertTrue(all(a.exists() for a in adjuntos))

    def test_cuando_caja_lo_rechaza_ya_se_puede_cancelar_y_el_comprobante_queda(self):
        _caso, orden, comprobante = self.con_comprobante(confirmada=False)
        self.rechaza(comprobante, 'Es de otra compra')
        orden.action_cancel()
        self.assertEqual(orden.state, 'cancel')
        self.assertEqual(comprobante.estado, 'rechazado', 'rechazado y guardado: nada se borra')
        self.assertTrue(comprobante.exists())

    def test_un_pedido_sin_comprobante_o_con_otro_pedido_se_cancela_como_siempre(self):
        _caso, orden, comprobante = self.con_comprobante(confirmada=False)
        _partner, _conv, _lead, otro_caso = self.caso_de_persona(nombre='Otra Cliente', celular='61010077')
        otra = self.cotizada(otro_caso)
        otra.action_cancel()
        self.assertEqual(otra.state, 'cancel')
        self.assertIn(orden.state, ('draft', 'sent'))
        self.assertEqual(comprobante.estado, 'pendiente')

    def vencer(self, orden):
        """Una cotización del chatbot cuya «válida hasta» pasó ayer y que nadie toca desde hace dos días (con la hora
        congelada de la prueba: la base de datos no la conoce)."""
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sale_order SET dcasa_origen = 'chatbot', validity_date = %s, write_date = %s WHERE id = %s",
            [hoy_en_panama() - timedelta(days=1), fields.Datetime.now() - timedelta(hours=48), orden.id])
        orden.invalidate_recordset(['dcasa_origen', 'validity_date', 'write_date'])

    def test_el_cron_de_cotizaciones_vencidas_la_deja_en_paz(self):
        """Una cotización del chatbot o de la web vencida se cancela sola, salvo con un comprobante por validar:
        ni la intenta (así no hay un error en el registro cada vez que corre)."""
        _caso, orden, comprobante = self.con_comprobante(confirmada=False)
        Orden = self.env['sale.order']
        self.vencer(orden)
        self.assertNotIn(orden.id, Orden.search(Orden._dcasa_dominio_vencidas()).ids,
                         'con un comprobante por validar no es de las que vencen')
        self.assertEqual(Orden._cron_dcasa_cancelar_vencidas(), 0)
        self.assertIn(orden.state, ('draft', 'sent'))
        self.assertEqual(comprobante.estado, 'pendiente')
        # Resuelto el comprobante, la cotización vencida vuelve a ser de las que se cancelan solas.
        self.rechaza(comprobante, 'Es de otra compra')
        self.vencer(orden)
        self.assertIn(orden.id, Orden.search(Orden._dcasa_dominio_vencidas()).ids)
        self.assertEqual(Orden._cron_dcasa_cancelar_vencidas(), 1)
        self.assertEqual(orden.state, 'cancel')
        self.assertTrue(comprobante.exists(), 'el comprobante rechazado queda guardado')

    def test_el_apartado_vencido_no_se_anula_esa_noche_y_conserva_su_fecha(self):
        _caso, orden, comprobante = self.con_comprobante()
        self.assertTrue(orden._dcasa_apartado_en_pausa(), 'un comprobante por validar pone el apartado en pausa')
        self.rechaza(comprobante, 'Es de otra compra')
        self.assertFalse(orden._dcasa_apartado_en_pausa())
