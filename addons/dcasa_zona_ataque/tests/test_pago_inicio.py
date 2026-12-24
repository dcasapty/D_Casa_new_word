"""«Pagos por validar» en el Inicio (docs/WHATSAPP_INTERNO.md)."""
import json

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import ComprobanteCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPagosEnElInicio(ComprobanteCase):

    def setUp(self):
        super().setUp()
        self.za_ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.za_ajustes.write({'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id})
        self.caso, self.orden, self.factura, mensaje = self.preparar()
        self.comprobante = self.a_caja(self.caso, mensaje, self.orden, 'yappy')

    def como(self, usuario):
        return self.Comprobante.with_user(usuario)

    def en_el_inicio(self, usuario):
        return self.env['dcasa.tablero'].with_user(usuario).obtener_datos()['pagos_por_validar']

    def test_lo_ve_quien_puede_cobrar_y_nadie_mas(self):
        for usuario in (self.caja, self.gerencia, self.admin):
            datos = self.en_el_inicio(usuario)
            self.assertEqual((datos['cantidad'], datos['filas'][0]['monto']), (1, self.factura.amount_residual))
            self.assertTrue(datos['filas'][0]['imagen'])
        for usuario in (self.vendedora, self.persona, self.agente, self.interno):
            self.assertIsNone(self.como(usuario).inicio_pagos(), usuario.name)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.como(usuario).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.como(usuario).inicio_no_entro(self.comprobante.id, 'No aparece')
        self.assertNotIn('8-123', json.dumps(self.en_el_inicio(self.caja)), 'nunca el texto del cliente')

    def test_apagado_no_sale_ni_se_puede_usar(self):
        self.za_ajustes.pagos_inicio_activo = False
        self.assertIsNone(self.en_el_inicio(self.caja))
        with self.assertRaisesRegex(UserError, 'apagado'):
            self.como(self.caja).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)

    def test_si_entro_registra_como_esa_persona(self):
        total = self.factura.amount_residual
        datos = self.como(self.caja).inicio_si_entro(self.comprobante.id, total)
        self.assertEqual(datos['cantidad'], 0)
        self.assertEqual((self.comprobante.estado, self.comprobante.resuelto_canal, self.comprobante.resuelto_por),
                         ('validado', 'inicio', self.caja))
        self.assertEqual((self.comprobante.pago_id.amount, self.comprobante.pago_id.create_uid), (total, self.caja))
        with self.assertRaisesRegex(UserError, 'ya está'):
            self.como(self.caja).inicio_si_entro(self.comprobante.id, total)
        self.assertEqual(len(self.factura._get_reconciled_payments()), 1)

    def test_si_el_monto_cambio_no_registra(self):
        total = self.factura.amount_residual
        for malo in (total - 1, total + 1, 0, True, None, 'x'):
            with self.assertRaises(UserError, msg=repr(malo)):
                self.como(self.caja).inicio_si_entro(self.comprobante.id, malo)
        self.assertEqual((self.comprobante.estado, self.factura.payment_state), ('pendiente', 'not_paid'))

    def test_no_entro_con_su_motivo(self):
        with self.assertRaises(UserError):
            self.como(self.caja).inicio_no_entro(self.comprobante.id, ' ')
        self.como(self.caja).inicio_no_entro(self.comprobante.id, 'La foto no se lee')
        self.assertEqual((self.comprobante.estado, self.comprobante.motivo_rechazo, self.comprobante.resuelto_canal),
                         ('rechazado', 'La foto no se lee', 'inicio'))

    def test_entro_otro_monto(self):
        for usuario in (self.vendedora, self.persona, self.agente):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.como(usuario).inicio_otro_monto(self.comprobante.id)
        datos = self.como(self.caja).inicio_otro_monto(self.comprobante.id)
        self.assertEqual((datos['cantidad'], datos['filas'][0]['a_mano']), (1, True), 'sigue por validar, en Odoo')
        self.assertIn('otro monto', datos['filas'][0]['freno'])
        self.assertEqual((self.comprobante.estado, self.factura.payment_state), ('pendiente', 'not_paid'))
        self.assertEqual(self.orden.activity_ids.filtered(lambda a: a.summary == 'Entró otro monto').user_id,
                         self.persona)
        for llamada in (lambda c: c.inicio_si_entro(self.comprobante.id, self.factura.amount_residual),
                        lambda c: c.inicio_no_entro(self.comprobante.id, 'No aparece'),
                        lambda c: c.inicio_otro_monto(self.comprobante.id)):
            with self.assertRaisesRegex(UserError, 'se resuelve en Odoo'):
                llamada(self.como(self.caja))
        self.assertNotIn('El monto es otro', datos['motivos'])

    def test_si_ya_se_registro_una_parte_no_registra_el_resto(self):
        self.cobra_caja(self.factura, monto=round(self.factura.amount_total / 2, 2))
        falta = self.factura.amount_residual
        fila = self.en_el_inicio(self.caja)['filas'][0]
        self.assertTrue(fila['a_mano'])
        self.assertIn('misma transferencia', fila['freno'])
        with self.assertRaisesRegex(UserError, 'misma transferencia'):
            self.como(self.caja).inicio_si_entro(self.comprobante.id, falta)
        self.assertEqual(self.factura.amount_residual, falta)

    def test_quien_lo_mando_lo_ve_pero_no_lo_valida(self):
        self.comprobante.sudo().enviado_por = self.gerencia
        self.assertTrue(self.en_el_inicio(self.gerencia)['filas'][0]['propio'])
        with self.assertRaisesRegex(AccessError, 'Quien mandó'):
            self.como(self.gerencia).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestTodoApagado(ComprobanteCase):

    def test_de_fabrica_nada_cambia(self):
        """Con los interruptores apagados: ni pregunta, ni cierre solo, ni tarjeta, ni una palabra distinta."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.assertFalse(ajustes.pagos_wa_activo or ajustes.pagos_inicio_activo)
        caso, orden, factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.cobra_caja(factura)
        self.env['dcasa.za.pago.pregunta']._cron_pagos()
        self.assertEqual(comprobante.estado, 'pendiente', 'como siempre: lo resuelve Caja')
        self.assertFalse(self.env['dcasa.za.pago.pregunta'].search([]))
        self.assertFalse(self.env['dcasa.wa.interno.mensaje'].search([]))
        self.assertEqual(self.Comprobante._expandir_estados([], []), ['pendiente', 'validado', 'rechazado'])
        caso2, orden2, _f2, mensaje2 = self.preparar(nombre='Beto Otro', celular='61010002')
        self.valida_caja(self.a_caja(caso2, mensaje2, orden2))
        self.assertIn(f'validó el comprobante de {orden2.name} y registró el pago.</p>',
                      ' '.join(str(n) for n in orden2.message_ids.mapped('body')), 'el texto de siempre')
