"""«Pagos por validar» en columnas (pedido del dueño, 23 dic 2026: arrastrar el estado de un pago).

Soltar una tarjeta en «Validados» es «Sí entró» y en «Rechazados» es «No entró»: los mismos métodos del Inicio, así que
aquí se prueba lo que la vista agrega (lo resuelto de hoy y qué se puede arrastrar) y que arrastrar no abre ninguna
puerta: quien no valida no ve columnas ni mueve nada, quien lo mandó no lo valida, un agente nunca, y lo ya resuelto
no vuelve atrás."""
import json
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import ComprobanteCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPagosEnColumnas(ComprobanteCase):

    def setUp(self):
        super().setUp()
        self.za_ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.za_ajustes.write({'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id})
        self.caso, self.orden, self.factura, mensaje = self.preparar()
        self.comprobante = self.a_caja(self.caso, mensaje, self.orden, 'yappy')

    def como(self, usuario):
        return self.Comprobante.with_user(usuario)

    def otro(self, nombre, celular):
        caso, orden, factura, mensaje = self.preparar(nombre=nombre, celular=celular)
        return self.a_caja(caso, mensaje, orden, 'yappy'), factura

    # ------------------------------------------------------------------
    # Lo que pinta las columnas
    # ------------------------------------------------------------------

    def test_soltar_en_validados_es_si_entro(self):
        """La tarjeta pasa de «Por validar» a «Validados» con el pago registrado a nombre de quien la soltó."""
        total = self.factura.amount_residual
        antes = self.como(self.caja).inicio_pagos()
        self.assertTrue(antes['filas'][0]['arrastra'])
        self.assertEqual((antes['validados'], antes['rechazados']),
                         ({'cantidad': 0, 'filas': []}, {'cantidad': 0, 'filas': []}))
        datos = self.como(self.caja).inicio_si_entro(self.comprobante.id, antes['filas'][0]['monto'])
        self.assertEqual((datos['cantidad'], datos['validados']['cantidad']), (0, 1))
        fila = datos['validados']['filas'][0]
        self.assertEqual((fila['id'], fila['monto'], fila['quien'], fila['hora'], fila['canal'], fila['orden']),
                         (self.comprobante.id, total, self.caja.name, '10:00 a. m.', 'Inicio', self.orden.name))
        self.assertEqual((self.comprobante.pago_id.amount, self.comprobante.pago_id.create_uid), (total, self.caja))

    def test_soltar_en_rechazados_es_no_entro_con_su_motivo(self):
        with self.assertRaises(UserError):
            self.como(self.caja).inicio_no_entro(self.comprobante.id, '')
        datos = self.como(self.caja).inicio_no_entro(self.comprobante.id, 'No aparece en Yappy')
        fila = datos['rechazados']['filas'][0]
        self.assertEqual((fila['id'], fila['motivo'], fila['monto']),
                         (self.comprobante.id, 'No aparece en Yappy', self.factura.amount_residual))
        self.assertEqual((datos['validados']['cantidad'], self.factura.payment_state), (0, 'not_paid'))

    def test_las_columnas_son_las_de_hoy_y_sin_nada_sensible(self):
        segundo, _factura = self.otro('Beto Otro', '61010002')
        self.como(self.caja).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)
        self.como(self.caja).inicio_no_entro(segundo.id, 'La foto no se lee')
        datos = self.como(self.caja).inicio_pagos()
        self.assertEqual((datos['validados']['cantidad'], datos['rechazados']['cantidad']), (1, 1))
        texto = json.dumps(datos)
        self.assertNotIn('8-123', texto, 'nunca el texto del cliente')
        for fila in datos['validados']['filas'] + datos['rechazados']['filas']:
            self.assertFalse({'imagen', 'adjuntos', 'archivo', 'texto'} & set(fila), 'lo resuelto no trae la foto')
        # Lo de ayer (10:00 p. m. de Panamá del día anterior) ya no sale; lo de hoy a las 12:05 a. m., sí.
        hoy_0005 = fields.Datetime.to_datetime('2026-12-07 05:05:00')
        self.comprobante.sudo().resuelto_en = hoy_0005
        segundo.sudo().resuelto_en = hoy_0005 - timedelta(hours=2)
        datos = self.como(self.caja).inicio_pagos()
        self.assertEqual((datos['validados']['cantidad'], datos['validados']['filas'][0]['hora']), (1, '12:05 a. m.'))
        self.assertEqual(datos['rechazados'], {'cantidad': 0, 'filas': []})

    def test_que_se_puede_arrastrar(self):
        """Lo mismo que se puede contestar con un toque: ni lo que mandó uno mismo, ni su compra, ni lo de Odoo."""
        self.comprobante.sudo().enviado_por = self.gerencia
        self.assertFalse(self.como(self.gerencia).inicio_pagos()['filas'][0]['arrastra'])
        self.assertTrue(self.como(self.caja).inicio_pagos()['filas'][0]['arrastra'])
        self.comprobante.sudo()._dejar_a_mano('hay que revisarlo a mano.')
        fila = self.como(self.caja).inicio_pagos()['filas'][0]
        self.assertEqual((fila['arrastra'], fila['a_mano']), (False, True))

    # ------------------------------------------------------------------
    # Arrastrar no abre ninguna puerta
    # ------------------------------------------------------------------

    def test_quien_no_valida_no_ve_columnas_ni_mueve(self):
        for usuario in (self.vendedora, self.persona, self.interno, self.agente):
            self.assertIsNone(self.como(usuario).inicio_pagos(), usuario.name)
            self.assertIsNone(self.env['dcasa.tablero'].with_user(usuario).obtener_datos()['pagos_por_validar'])
            with self.assertRaises(AccessError, msg=usuario.name):
                self.como(usuario).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.como(usuario).inicio_no_entro(self.comprobante.id, 'No aparece')
            with self.assertRaises(AccessError, msg=usuario.name):
                self.comprobante.with_user(usuario).write({'estado': 'validado'})
        self.assertEqual((self.comprobante.estado, self.factura.payment_state), ('pendiente', 'not_paid'))

    def test_un_agente_nunca_aunque_tenga_caja(self):
        self.agente.sudo().write({'group_ids': [(4, self.env.ref('dcasa_base.group_caja').id)]})
        self.assertIsNone(self.como(self.agente).inicio_pagos())
        with self.assertRaises(AccessError):
            self.como(self.agente).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)
        with self.assertRaises(AccessError):
            self.como(self.agente).inicio_no_entro(self.comprobante.id, 'No aparece')
        self.assertEqual(self.comprobante.estado, 'pendiente')

    def test_quien_lo_mando_no_lo_valida_ni_lo_rechaza(self):
        self.comprobante.sudo().enviado_por = self.gerencia
        with self.assertRaisesRegex(AccessError, 'Quien mandó'):
            self.como(self.gerencia).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)
        with self.assertRaisesRegex(AccessError, 'Quien mandó'):
            self.como(self.gerencia).inicio_no_entro(self.comprobante.id, 'No aparece')
        self.assertEqual(self.comprobante.estado, 'pendiente')

    def test_lo_resuelto_no_vuelve_atras(self):
        """No existe una reversa: ni el servidor mueve un validado o un rechazado, ni Caja o Gerencia lo escriben."""
        segundo, factura2 = self.otro('Beto Otro', '61010002')
        self.como(self.caja).inicio_si_entro(self.comprobante.id, self.factura.amount_residual)
        self.como(self.caja).inicio_no_entro(segundo.id, 'La foto no se lee')
        for comprobante, factura in ((self.comprobante, self.factura), (segundo, factura2)):
            estado = comprobante.estado
            for usuario in (self.caja, self.gerencia, self.admin):
                with self.assertRaisesRegex(UserError, 'ya está'):
                    self.como(usuario).inicio_no_entro(comprobante.id, 'Me equivoqué')
                with self.assertRaisesRegex(UserError, 'ya está'):
                    self.como(usuario).inicio_si_entro(comprobante.id, factura.amount_total)
                with self.assertRaisesRegex(UserError, 'ya está'):
                    self.como(usuario).inicio_otro_monto(comprobante.id)
                with self.assertRaises(AccessError):
                    comprobante.with_user(usuario).write({'estado': 'pendiente'})
            self.assertEqual(comprobante.estado, estado)
        self.assertEqual(len(self.factura._get_reconciled_payments()), 1, 'el pago sigue ahí, uno solo')
