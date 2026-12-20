"""El paso «Chofer» de la franja del pedido de la Zona (boceto de Hillary, 2026-12-19): siempre se ve; «Mandar al
chofer» solo con el pago y lo listo; en camino dice con quién y trae el aviso «sale hoy» para la caja; «Se devolvió»,
«No estuvo en casa» y lo reprogramado traen los botones que YA existen en el tablero (mismos permisos). Nada toca pagos,
facturas ni inventario, y un agente de IA no usa nada de esto."""
from datetime import timedelta

from odoo.addons.dcasa_choferes.models.reprogramar import hoy_panama
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import ChoferesComun


@tagged('post_install', '-at_install')
class TestFranjaChofer(ChoferesComun):

    def setUp(self):
        super().setUp()
        self.ajustes.modo_ofrecer = 'zona'
        self.Caso = self.env['dcasa.za.caso']
        self.mario.write({'estado': 'suspendido'})     # un solo chofer con PIN: al mandar queda con Luis
        self.caso = self.Caso._abrir(self.cliente_envio, 'propio', origen='propio', ingreso_por='persona')
        self.pedido_envio.sudo().dcasa_za_caso_id = self.caso

    def franja(self, usuario=None):
        return self.Caso.with_user(usuario or self.zona).za_franja_pedido(self.caso.id)

    def accion(self, clave, usuario=None, **kw):
        return self.Caso.with_user(usuario or self.zona).za_franja_accion(self.caso.id, self.pedido_envio.id, clave,
                                                                            **kw)

    def claves(self, paso):
        return [a['clave'] for a in paso['acciones']]

    def test_pagado_y_listo_se_manda_desde_la_franja_y_dice_con_quien_va(self):
        franja = self.franja()
        self.assertEqual((franja['pago']['estado'], franja['chofer']['estado']), ('pagado', 'lista'))
        self.assertEqual(franja['chofer']['detalle'], 'listo para salir')
        self.assertEqual(self.claves(franja['chofer']), ['mandar'])
        r = self.accion('mandar')
        self.assertIn('Luis', r['mensaje'])
        self.assertEqual([a['chofer'] for a in r['avisos']], ['Luis'])
        chofer = r['franja']['chofer']
        # «Con el chofer» hasta que él toca «Ya voy en camino» (19 dic 2026); después, «En camino».
        self.assertEqual((chofer['estado'], chofer['texto']), ('en_camino', 'Con el chofer · Luis'))
        entrega = self.Entrega.search([('order_id', '=', self.pedido_envio.id)])
        entrega._salir(entrega.chofer_id)
        self.assertEqual(self.franja()['chofer']['texto'], 'En camino · Luis')
        self.assertIn(self.pedido_envio.name, chofer['texto_sale_hoy'])
        self.assertIn('Hoy te llega tu pedido', chofer['texto_sale_hoy'])
        self.assertEqual(self.claves(chofer), ['soltar'])
        # El aviso «sale hoy» NO se manda solo: solo viene el texto para la caja (sale por la Zona, con sus frenos).
        self.assertFalse(self.pedido_envio.dcasa_aviso_sale_hoy_el)

    def test_quitarselo_al_chofer_lo_devuelve_a_la_lista_sin_tocar_el_dinero(self):
        self.accion('mandar')
        factura = self.pedido_envio.invoice_ids
        antes = (factura.payment_state, factura.amount_residual, self.entrega_envio.state)
        r = self.accion('soltar')
        self.assertIn('ya no lo lleva', r['mensaje'])
        self.assertEqual(r['franja']['chofer']['estado'], 'ofrecida')
        entrega = self.Entrega.search([('order_id', '=', self.pedido_envio.id)])
        self.assertEqual((entrega.estado, entrega.chofer_id.id), ('disponible', False))
        self.assertIn('Zona de Ataque', entrega.evento_ids[-1:].nota)
        self.assertEqual((factura.payment_state, factura.amount_residual, self.entrega_envio.state), antes)
        with self.assertRaises(UserError):
            self.accion('soltar')     # ya no la lleva nadie

    def test_se_devolvio_dice_la_nota_y_solo_bodega_o_gerencia_la_reciben(self):
        self.accion('mandar')
        entrega = self.Entrega.search([('order_id', '=', self.pedido_envio.id)])
        entrega._marcar(self.luis, 'devuelta', 'El cliente no quiso el color')
        chofer = self.franja()['chofer']
        self.assertEqual((chofer['estado'], chofer['texto']), ('devuelta', 'Se devolvió'))
        self.assertIn('no quiso el color', chofer['detalle'])
        self.assertEqual(chofer['acciones'], [], 'la persona de la Zona no dice «recibido en bodega»')
        self.assertTrue(chofer['ayuda'])
        with self.assertRaises(AccessError):
            self.accion('recibido_en_bodega')
        chofer = self.franja(self.ger)['chofer']
        self.assertEqual(self.claves(chofer), ['recibido_en_bodega'])
        r = self.accion('recibido_en_bodega', self.ger)
        self.assertIn('No se movió inventario ni dinero', r['mensaje'])
        self.assertEqual(r['franja']['chofer']['estado'], 'recibida')
        self.assertTrue(entrega.recibida_en_bodega_el)

    def test_no_estuvo_en_casa_se_vuelve_a_ofrecer(self):
        self.accion('mandar')
        entrega = self.Entrega.search([('order_id', '=', self.pedido_envio.id)])
        entrega._marcar(self.luis, 'no_estuvo', 'No abrieron')
        chofer = self.franja()['chofer']
        self.assertEqual((chofer['estado'], self.claves(chofer)), ('no_estuvo', ['reofrecer']))
        r = self.accion('reofrecer', entrega=entrega.name)
        self.assertEqual(r['franja']['chofer']['estado'], 'ofrecida')
        self.assertEqual(entrega.intento, 2)

    def test_lo_reprogramado_se_manda_de_nuevo_cuando_llega_su_dia(self):
        self.accion('mandar')
        entrega = self.Entrega.search([('order_id', '=', self.pedido_envio.id)])
        hoy = hoy_panama(self.env)
        entrega.with_user(self.zona)._reprogramar(hoy + timedelta(days=2), 'otro_dia')
        chofer = self.franja()['chofer']
        self.assertEqual((chofer['estado'], chofer['acciones']), ('reprogramada', []), 'antes de su día no se manda')
        entrega.sudo().reprogramada_para = hoy
        chofer = self.franja()['chofer']
        self.assertEqual(self.claves(chofer), ['mandar_de_nuevo'])
        r = self.accion('mandar_de_nuevo')
        self.assertEqual(r['franja']['chofer']['estado'], 'en_camino')

    def test_una_entrega_que_cambio_no_se_toca_a_ciegas(self):
        self.accion('mandar')
        with self.assertRaises(UserError):
            self.accion('soltar', entrega='E-NO-ES')

    def test_solo_la_persona_y_gerencia_y_solo_ventas_de_este_cliente(self):
        agente = new_test_user(self.env, login='agente_za_franja', name='Agente Franja',
                               groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        for usuario in (self.vend, self.bodeguero, self.portal, self.sin_rol, agente):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.accion('mandar', usuario)
        self.assertFalse(self.Entrega.search([]))
        with self.assertRaises(UserError):
            self.Caso.with_user(self.zona).za_franja_accion(self.caso.id, self.pedido_flete.id, 'mandar')
        for mala in ('borrar', '', None, 'unlink'):
            with self.subTest(accion=mala), self.assertRaises(UserError):
                self.accion(mala)
        self.assertFalse(self.Entrega.search([]))

    def test_con_un_abono_el_chofer_dice_que_falta_y_no_hay_mandar(self):
        abono = self.venta(self.cliente_envio, [(self.mesa, 1)], metodo=self.metodo_envio, pago=0.6)[0]
        self.pedido_envio.sudo().dcasa_za_caso_id = False
        abono.sudo().dcasa_za_caso_id = self.caso
        franja = self.franja()
        self.assertEqual(franja['orden']['id'], abono.id)
        chofer = franja['chofer']
        self.assertEqual((chofer['estado'], chofer['acciones']), ('falta', []))
        self.assertTrue(any('abono' in falta or 'pago' in falta for falta in chofer['faltas']), chofer['faltas'])
        with self.assertRaises(UserError):
            self.Caso.with_user(self.zona).za_franja_accion(self.caso.id, abono.id, 'mandar')
