"""Cuentas por chofer (la dueña, 2026-12-11): «Pagar al chofer» propone al chofer que entregó el pedido, y el reporte de
cuenta por chofer dice cuántos envíos entregó, cuánto está por pagarle y cuánto ya se le pagó.

Lo que se prueba: la propuesta aparece solo cuando el viaje salió «Entregado» y el chofer tiene su contacto ligado, y se
puede cambiar; nunca se paga sola; en camino, «no estuvo» y «se devolvió» no proponen nada y la ventana muestra el
estado y la nota; sin viaje de chofer todo sigue como antes (sale el chofer de siempre); la propuesta no cambia el
monto ni cuándo nace la deuda; las sumas del reporte coinciden con los pagos que hizo «Pagar al chofer». Datos
inventados.
"""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import FLETE, CuentasComun


@tagged('post_install', '-at_install')
class TestProponerAlChofer(CuentasComun):

    def test_entregado_por_un_chofer_con_contacto_ligado_lo_propone(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.contacto_luis)
        self.assertEqual(ventana.chofer_aviso_tipo, 'propuesto')
        self.assertIn('Luis Inventado', ventana.chofer_aviso)
        self.assertIn('cámbialo si hace falta', ventana.chofer_aviso)
        self.assertEqual(ventana.monto, FLETE)

    def test_abrir_la_ventana_no_paga_nada(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        facturas = self.env['account.move'].search_count([('move_type', '=', 'in_invoice')])
        pagos = self.env['account.payment'].search_count([])
        self.ventana(deuda)
        self.assertEqual((deuda.estado, deuda.factura_id, deuda.pago_id), ('por_pagar', self.env['account.move'],
                                                                           self.env['account.payment']))
        self.assertEqual(self.env['account.move'].search_count([('move_type', '=', 'in_invoice')]), facturas)
        self.assertEqual(self.env['account.payment'].search_count([]), pagos)

    def test_se_paga_al_propuesto_solo_cuando_contabilidad_toca_pagar(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        ventana = self.ventana(deuda)
        ventana.action_pagar()
        self.assertEqual(deuda.estado, 'pagado')
        self.assertEqual(deuda.chofer_id, self.contacto_luis)
        self.assertEqual(deuda.factura_id.partner_id, self.contacto_luis)
        self.assertEqual(deuda.pago_id.partner_id, self.contacto_luis)
        self.assertEqual(deuda.pago_id.amount, FLETE)
        self.assertEqual(deuda.pagado_por, self.contadora)

    def test_contabilidad_puede_cambiar_el_chofer_propuesto(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.contacto_luis)
        ventana.chofer_id = self.otro_contacto
        ventana.action_pagar()
        self.assertEqual(deuda.chofer_id, self.otro_contacto)
        self.assertEqual(deuda.factura_id.partner_id, self.otro_contacto)
        self.assertEqual(deuda.pago_id.amount, FLETE)

    def test_sin_contacto_ligado_no_propone_a_nadie_y_sale_el_de_siempre(self):
        _pedido, deuda, _entrega = self.envio(self.mario)
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.de_siempre, 'nada se adivina por el nombre ni por el celular')
        self.assertEqual(ventana.chofer_aviso_tipo, 'sin_contacto')
        self.assertIn('Mario Inventado', ventana.chofer_aviso)
        self.assertIn('no tiene un contacto', ventana.chofer_aviso)

    def test_un_contacto_archivado_no_se_propone(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        self.contacto_luis.active = False
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.de_siempre)
        self.assertEqual(ventana.chofer_aviso_tipo, 'sin_contacto')

    def test_va_en_camino_no_propone_y_lo_dice(self):
        _pedido, deuda, entrega = self.envio(self.luis, resultado=None)
        self.assertEqual(entrega.estado, 'tomada')
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.de_siempre)
        self.assertEqual(ventana.chofer_aviso_tipo, 'en_camino')
        self.assertIn('va en camino', ventana.chofer_aviso)
        # Cuando el chofer lo marca «Entregado», la próxima vez que se abre ya lo propone.
        entrega._marcar(self.luis, 'entregada')
        self.assertEqual(self.ventana(deuda).chofer_id, self.contacto_luis)

    def test_no_estuvo_y_se_devolvio_no_proponen_y_muestran_estado_y_nota(self):
        casos = (('no_estuvo', 'No estuvo en casa', 'nadie contestó el teléfono'),
                 ('devuelta', 'Se devolvió', 'el cliente ya no lo quiso'))
        for resultado, nombre, nota in casos:
            with self.subTest(resultado):
                _pedido, deuda, _entrega = self.envio(self.luis, resultado, nota)
                ventana = self.ventana(deuda)
                self.assertEqual(ventana.chofer_id, self.de_siempre, 'no se propone nada; sale lo de antes')
                self.assertEqual(ventana.chofer_aviso_tipo, 'fallida')
                self.assertIn(nombre, ventana.chofer_aviso)
                self.assertIn(nota, ventana.chofer_aviso)
                self.assertIn('lo decide Gerencia', ventana.chofer_aviso)

    def test_sin_viaje_de_chofer_todo_sale_como_antes(self):
        _pedido, deuda, entrega = self.envio()
        self.assertFalse(entrega)
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.de_siempre)
        self.assertEqual(ventana.chofer_aviso_tipo, 'ninguno')
        self.assertFalse(ventana.chofer_aviso)
        ventana.action_pagar()
        self.assertEqual(deuda.chofer_id, self.de_siempre)

    def test_un_viaje_cancelado_sin_chofer_no_propone(self):
        _pedido, deuda, _entrega = self.envio()
        self.sincronizar()    # Bodega despachó sin chofer: la entrega, si quedó, queda «ya no hace falta»
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.de_siempre)
        self.assertNotIn(ventana.chofer_aviso_tipo, ('propuesto', 'fallida'))

    def test_la_propuesta_no_cambia_ni_el_monto_ni_cuando_nace_la_deuda(self):
        _pedido, deuda, entrega = self.envio(self.luis, resultado=None)
        # La deuda nació al validar la salida (con el viaje en camino), como siempre: no espera a «Entregado».
        self.assertEqual((deuda.estado, deuda.monto), ('por_pagar', FLETE))
        creada = deuda.create_date
        entrega._marcar(self.luis, 'entregada')
        self.ventana(deuda)
        self.assertEqual(self.PorPagar.search_count([('orden_id', '=', deuda.orden_id.id)]), 1)
        self.assertEqual((deuda.estado, deuda.monto, deuda.create_date), ('por_pagar', FLETE, creada))
        self.assertFalse(deuda.chofer_id, 'el chofer de la deuda solo se escribe al pagar')

    def test_pagar_dos_veces_sigue_siendo_una_sola_vez(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        self.ventana(deuda).action_pagar()
        pagos = self.env['account.payment'].search_count([])
        with self.assertRaisesRegex(UserError, 'ya se le pagó al chofer'):
            self.ventana(deuda).action_pagar()
        self.assertEqual(self.env['account.payment'].search_count([]), pagos, 'no se paga dos veces')

    def test_otro_viaje_de_la_misma_venta_con_otro_chofer_se_avisa(self):
        _pedido, deuda, _entrega = self.envio(self.luis)
        # Un segundo viaje de la misma venta, de otro chofer (se arma directo: importa lo que dice la ventana).
        segunda = self.env['stock.picking'].sudo().create({
            'picking_type_id': deuda.entrega_id.picking_type_id.id, 'location_id': deuda.entrega_id.location_id.id,
            'location_dest_id': deuda.entrega_id.location_dest_id.id, 'partner_id': self.cliente_envio.id})
        viaje = self.env['dcasa.chofer.entrega'].sudo().create({
            'picking_id': segunda.id, 'order_id': deuda.orden_id.id, 'company_id': deuda.company_id.id,
            'estado': 'entregada', 'chofer_id': self.mario.id})
        self.assertTrue(viaje)
        ventana = self.ventana(deuda)
        self.assertEqual(ventana.chofer_id, self.contacto_luis, 'cuenta el viaje de la salida que dio la deuda')
        self.assertIn('otro viaje con Mario Inventado', ventana.chofer_aviso)


@tagged('post_install', '-at_install')
class TestCuentaPorChofer(CuentasComun):

    def leer(self, dominio=None, usuario=None):
        return self.Cuenta.with_user(usuario or self.contadora).search(dominio or [])

    def totales(self, agrupado):
        """{nombre del chofer o None: fila de read_group} de la cuenta, como la agrupa la pantalla."""
        grupos = self.Cuenta.with_user(self.contadora).read_group(
            [('id', 'in', self.filas.ids)], ['entregado:sum', 'monto:sum', 'monto_pendiente:sum',
                                             'monto_por_decidir:sum', 'monto_pagado:sum'], [agrupado])
        return {(g[agrupado][1] if g[agrupado] else None): g for g in grupos}

    def armar(self):
        """Luis entregó dos (uno ya pagado), Mario lleva uno y devolvió otro, y uno salió sin chofer."""
        _p, self.luis_pagado, _e = self.envio(self.luis)
        self.ventana(self.luis_pagado).action_pagar()
        _p, self.luis_debe, _e = self.envio(self.luis)
        _p, self.mario_camino, _e = self.envio(self.mario, resultado=None)
        _p, self.mario_devuelto, _e = self.envio(self.mario, 'devuelta', 'el cliente no lo recibió')
        _p, self.sin_chofer, _e = self.envio()
        self.filas = self.Cuenta.search([('envio_id', 'in', (
            self.luis_pagado | self.luis_debe | self.mario_camino | self.mario_devuelto | self.sin_chofer).ids)])
        self.assertEqual(len(self.filas), 5)

    def test_una_fila_por_envio_con_su_chofer_y_su_situacion(self):
        self.armar()
        por_envio = {fila.envio_id: fila for fila in self.filas}
        casos = (
            (self.luis_pagado, self.luis, 'entregada', 'pagado'),
            (self.luis_debe, self.luis, 'entregada', 'pendiente'),
            (self.mario_camino, self.mario, 'tomada', 'por_decidir'),
            (self.mario_devuelto, self.mario, 'devuelta', 'por_decidir'),
            (self.sin_chofer, self.env['dcasa.chofer'], False, 'pendiente'))
        for deuda, chofer, estado_entrega, situacion in casos:
            with self.subTest(deuda.name):
                fila = por_envio[deuda]
                self.assertEqual((fila.chofer_id, fila.estado_entrega, fila.situacion),
                                 (chofer, estado_entrega, situacion))
                self.assertEqual(fila.orden_id, deuda.orden_id)
                self.assertEqual(fila.monto, deuda.monto)

    def test_las_sumas_coinciden_con_los_envios_y_con_los_pagos(self):
        self.armar()
        por_chofer = self.totales('chofer_id')
        luis, mario, nadie = por_chofer['Luis Inventado'], por_chofer['Mario Inventado'], por_chofer[None]
        # Luis: entregó dos; uno ya se le pagó (lo que sumaron los pagos de «Pagar al chofer») y uno está por pagarle.
        self.assertEqual(luis['entregado'], 2)
        self.assertEqual(luis['monto_pagado'], self.luis_pagado.pago_id.amount)
        self.assertEqual(luis['monto_pagado'], FLETE)
        self.assertEqual(luis['monto_pendiente'], self.luis_debe.monto)
        self.assertEqual(luis['monto_por_decidir'], 0)
        # Mario: ninguno entregado; uno en camino y uno devuelto, por decidir (no se afirma que se le deba).
        self.assertEqual(mario['entregado'], 0)
        self.assertEqual(mario['monto_por_decidir'], 2 * FLETE)
        self.assertEqual((mario['monto_pendiente'], mario['monto_pagado']), (0, 0))
        # Sin chofer de la pantalla: por pagar como siempre; así el total cuadra con «Envíos por pagar».
        self.assertEqual((nadie['entregado'], nadie['monto_pendiente'], nadie['monto_pagado']), (0, FLETE, 0))
        # Las tres situaciones reparten cada monto sin dejar ni repetir nada, y todo coincide con las deudas.
        for fila in self.filas:
            self.assertEqual(fila.monto_pendiente + fila.monto_por_decidir + fila.monto_pagado, fila.monto)
        deudas = (self.luis_pagado | self.luis_debe | self.mario_camino | self.mario_devuelto | self.sin_chofer)
        self.assertEqual(sum(self.filas.mapped('monto')), sum(deudas.mapped('monto')))
        self.assertEqual(sum(self.filas.mapped('monto_pagado')),
                         sum(deudas.filtered(lambda d: d.estado == 'pagado').mapped('pago_id.amount')))
        self.assertEqual(sum(self.filas.mapped('monto_pendiente')) + sum(self.filas.mapped('monto_por_decidir')),
                         sum(deudas.filtered(lambda d: d.estado == 'por_pagar').mapped('monto')))

    def test_pagar_mueve_la_fila_de_por_pagar_a_pagado(self):
        _p, deuda, _e = self.envio(self.luis)
        fila = self.Cuenta.search([('envio_id', '=', deuda.id)])
        self.assertEqual((fila.situacion, fila.monto_pendiente, fila.monto_pagado), ('pendiente', FLETE, 0))
        self.ventana(deuda).action_pagar()
        self.env.invalidate_all()   # en la pantalla cada petición lee de nuevo; en una prueba el caché sigue
        fila = self.Cuenta.search([('envio_id', '=', deuda.id)])
        self.assertEqual((fila.situacion, fila.monto_pendiente, fila.monto_pagado), ('pagado', 0, FLETE))
        self.assertEqual((fila.pagado_a_id, fila.pagado_el), (deuda.chofer_id, deuda.pagado_el))
        self.assertFalse(fila.pagado_a_otro)

    def test_pagado_a_otro_contacto_se_marca(self):
        _p, deuda, _e = self.envio(self.luis)
        ventana = self.ventana(deuda)
        ventana.chofer_id = self.otro_contacto
        ventana.action_pagar()
        fila = self.Cuenta.search([('envio_id', '=', deuda.id)])
        self.assertTrue(fila.pagado_a_otro)
        self.assertEqual(fila.pagado_a_id, self.otro_contacto)
        self.assertEqual(self.leer([('pagado_a_otro', '=', True), ('id', '=', fila.id)]), fila)

    def test_el_rango_de_fechas_y_el_nombre_filtran(self):
        self.armar()
        hoy = fields.Datetime.now()
        ayer, manana = hoy - timedelta(days=1), hoy + timedelta(days=1)
        dentro = self.leer([('id', 'in', self.filas.ids), ('fecha', '>=', ayer), ('fecha', '<=', manana)])
        self.assertEqual(dentro, self.filas)
        antes = self.leer([('id', 'in', self.filas.ids), ('fecha', '<', ayer)])
        self.assertFalse(antes)
        pagados_hoy = self.leer([('id', 'in', self.filas.ids), ('pagado_el', '>=', ayer), ('pagado_el', '<=', manana)])
        self.assertEqual(pagados_hoy.envio_id, self.luis_pagado)
        por_nombre = self.leer([('id', 'in', self.filas.ids), ('chofer_nombre', 'ilike', 'mario')])
        self.assertEqual(por_nombre.envio_id, self.mario_camino | self.mario_devuelto)

    def test_la_pantalla_agrupa_por_chofer_sin_tener_permiso_de_leer_la_ficha(self):
        """Contabilidad no lee la ficha del chofer (celular, PIN): aun así ve su nombre en la cuenta y puede agrupar."""
        self.armar()
        self.assertFalse(self.env['dcasa.chofer'].with_user(self.contadora).has_access('read'))
        datos = self.Cuenta.with_user(self.contadora).web_read_group(
            [('id', 'in', self.filas.ids)], ['chofer_id'], ['monto_pendiente:sum'])
        nombres = {g['chofer_id'][1] if g['chofer_id'] else None for g in datos['groups']}
        self.assertEqual(nombres, {'Luis Inventado', 'Mario Inventado', None})
        filas = self.Cuenta.with_user(self.contadora).search_read(
            [('id', 'in', self.filas.ids)], ['chofer_id', 'chofer_nombre', 'orden_id', 'monto', 'situacion'])
        self.assertTrue(all(f['orden_id'] and f['monto'] == FLETE for f in filas))
        self.assertEqual({f['chofer_nombre'] for f in filas}, {'Luis Inventado', 'Mario Inventado', False})

    def test_las_empresas_se_filtran_por_su_regla(self):
        self.armar()
        regla = self.env.ref('dcasa_choferes_cuentas.regla_chofer_cuenta_empresa')
        self.assertEqual(regla.domain_force, "[('company_id', 'in', company_ids)]")
        self.assertEqual(self.env.ref('dcasa_choferes_cuentas.regla_chofer_cuenta_empresa').model_id.model,
                         'dcasa.chofer.cuenta')
        # Con la empresa de la persona, ve todo lo suyo (la regla filtra por empresa, no recorta de más).
        self.assertEqual(self.Cuenta.with_user(self.contadora).search([('id', 'in', self.filas.ids)]), self.filas)
