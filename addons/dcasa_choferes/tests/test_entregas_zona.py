"""«Entregas» de la Zona y envío o retiro obligatorio (plan pago → chofer, aprobado por el dueño el 2026-12-18): la
persona de la Zona ve en qué paso va cada venta suya (Caja, pago, cómo se entrega, chofer, entregado) sin preguntar, y
no manda un comprobante a Caja sin decir si va a domicilio o si retira."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import ChoferesComun


@tagged('post_install', '-at_install')
class TestEntregasDeLaZona(ChoferesComun):

    def setUp(self):
        super().setUp()
        self.ajustes.modo_ofrecer = 'zona'
        self.Caso = self.env['dcasa.za.caso']

    def caso_de(self, cliente, persona=None):
        caso = self.Caso._abrir(cliente, 'propio', origen='propio', ingreso_por='persona')
        caso.sudo().persona_id = persona or self.zona
        return caso

    def de_la_zona(self, pedido, caso):
        pedido.sudo().dcasa_za_caso_id = caso
        return pedido

    def pasos(self, usuario=None):
        datos = self.Caso.with_user(usuario or self.zona).za_mis_entregas()
        return {fila['numero']: fila['paso'] for fila in datos['filas']}

    def test_cada_venta_dice_en_que_paso_va(self):
        envio = self.de_la_zona(self.pedido_envio, self.caso_de(self.cliente_envio))
        sin = self.de_la_zona(self.pedido_sin, self.caso_de(self.cliente_sin))
        retiro = self.de_la_zona(self.pedido_retiro, self.caso_de(self.cliente_retiro))
        pasos = self.pasos()
        self.assertEqual(pasos, {envio.name: 'por_mandar', sin.name: 'como', retiro.name: 'retiro'})
        self.assertNotIn(self.pedido_flete.name, pasos, 'una venta que no es de la Zona no sale')
        # Lo que pide algo va primero.
        filas = self.Caso.with_user(self.zona).za_mis_entregas()['filas']
        self.assertEqual([f['paso'] for f in filas], ['como', 'por_mandar', 'retiro'])
        # Mandada con un solo chofer: va en camino y dice con quién.
        self.mario.write({'estado': 'suspendido'})
        self.Entrega.with_user(self.zona)._mandar_orden(envio)
        fila = next(f for f in self.Caso.with_user(self.zona).za_mis_entregas()['filas'] if f['id'] == envio.id)
        self.assertEqual((fila['paso'], fila['detalle']), ('en_camino', 'Luis Inventado'))

    def test_un_abono_dice_que_falta_el_pago(self):
        caso = self.caso_de(self.cliente_envio)
        abono = self.venta(self.cliente_envio, [(self.mesa, 1)], metodo=self.metodo_envio, pago=0.6)[0]
        self.de_la_zona(abono, caso)
        self.assertEqual(self.pasos()[abono.name], 'pago')

    def test_retira_en_la_tienda_desde_entregas(self):
        sin = self.de_la_zona(self.pedido_sin, self.caso_de(self.cliente_sin))
        self.Caso.with_user(self.zona).za_marcar_retiro(sin.id)
        self.assertTrue(sin.carrier_id.dcasa_es_retiro)
        self.assertEqual(self.pasos()[sin.name], 'retiro')
        with self.assertRaisesRegex(UserError, 'ya dice cómo se entrega'):
            self.Caso.with_user(self.zona).za_marcar_retiro(sin.id)

    def test_cada_persona_ve_lo_suyo_y_gerencia_todo(self):
        otra = new_test_user(self.env, login='zona_otra_entregas', name='Otra Persona Zona',
                             groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        envio = self.de_la_zona(self.pedido_envio, self.caso_de(self.cliente_envio))
        self.assertEqual(self.pasos(otra), {})
        self.assertIn(envio.name, self.pasos(self.ger))
        with self.assertRaisesRegex(UserError, 'no es de tus clientes'):
            self.Caso.with_user(otra).za_marcar_retiro(envio.id)

    def test_solo_la_zona_y_gerencia(self):
        agente = new_test_user(self.env, login='agente_za_entregas', name='Agente Zona Entregas',
                               groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        for usuario in (self.vend, self.bodeguero, self.portal, agente):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_mis_entregas()
            with self.subTest('retiro', usuario=usuario.login), self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_marcar_retiro(self.pedido_sin.id)

    # -- envío o retiro obligatorio ----------------------------------------------------------------------------------

    def test_sin_envio_ni_retiro_falta_decir_como_se_entrega(self):
        cotizacion = self.env['sale.order'].create({'partner_id': self.cliente_sin.id, 'order_line': [
            (0, 0, {'product_id': self.mesa.id, 'product_uom_qty': 1, 'price_unit': 50.0})]})
        self.assertTrue(self.Caso._za_falta_como_se_entrega(cotizacion))
        caso = self.caso_de(self.cliente_sin)
        resultado = caso._za_poner_envio(cotizacion, {'retiro': True})
        self.assertTrue(resultado['retiro'])
        self.assertTrue(self.Caso._za_es_retiro(cotizacion))
        self.assertFalse(self.Caso._za_falta_como_se_entrega(cotizacion))

    def test_sin_metodo_de_retiro_no_se_exige(self):
        """Si no hay «Retiro en tienda», la persona no tendría cómo escogerlo: no se frena nada."""
        self.metodo_retiro.dcasa_es_retiro = False
        self.env['delivery.carrier'].search([('dcasa_es_retiro', '=', True)]).dcasa_es_retiro = False
        cotizacion = self.env['sale.order'].create({'partner_id': self.cliente_sin.id, 'order_line': [
            (0, 0, {'product_id': self.mesa.id, 'product_uom_qty': 1, 'price_unit': 50.0})]})
        self.assertFalse(self.Caso._za_falta_como_se_entrega(cotizacion))
