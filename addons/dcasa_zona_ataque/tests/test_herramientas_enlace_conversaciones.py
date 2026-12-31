"""``enviar_enlace_de_pago``: el enlace de pago por el MCP en las conversaciones regulares (2026-12-31)."""
from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.tests.test_brian_conversaciones_agentes import AgentesCase
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .comun_agentes_za_cierre import AgenteCierreCase
from .test_enlace_pago_vendedoras import DATOS_COMPLETOS

NOMBRE = 'enviar_enlace_de_pago'


@tagged('post_install', '-at_install')
class TestEnlacePorElMcpEnConversaciones(AgentesCase):

    def setUp(self):
        super().setUp()
        self.ajustes_za = self.env['dcasa.za.ajustes'].obtener().sudo()
        self.ajustes_za.enlace_pago_vendedoras = True
        self.conv = self.abierta()
        if not self.conv.partner_id:
            self.conv.sudo().partner_id = self.env['res.partner'].create({'name': 'Cliente Chat'})
        self.cliente = self.conv.partner_id.sudo()
        self.cliente.write(DATOS_COMPLETOS)
        self.producto = self.env['product.product'].create({
            'name': 'ZZ Cama MCP', 'list_price': 300.0, 'type': 'consu', 'sale_ok': True})
        self.orden = self.cotizacion()
        self.worker.reset_mock()

    def cotizacion(self, cliente=None):
        return self.env['sale.order'].sudo().create({
            'partner_id': (cliente or self.cliente).id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 300.0})]})

    def pedir(self, **extra):
        return {'conversacion_id': self.conv.id, **extra}

    def test_sale_por_el_canal_del_chat_marcado_como_de_ia_y_una_sola_vez(self):
        datos = self.bien(self.agente, NOMBRE, self.pedir(entrega='domicilio'))
        self.assertTrue(datos['enviado'], datos)
        self.assertEqual((datos['canal'], datos['venta']['id'], datos['faltan']), ('whatsapp_cloud', self.orden.id, []))
        (envio,) = self.salidas()
        self.assertEqual(envio['canal'], 'whatsapp_cloud')
        self.assertIn(f'/my/orders/{self.orden.id}?access_token=', envio['texto'])
        self.assertTrue(self.env['dcasa.mensaje'].sudo().browse(datos['mensaje_id']).dcasa_brian_ia)
        self.assertEqual(self.orden.prepayment_percent, 1.0, 'cobra el total')
        self.assertEqual(self.orden.user_id, self.vendedora, 'la venta sigue siendo de su vendedora')
        self.assertFalse(self.orden.dcasa_za_caso_id)
        otra_vez = self.bien(self.agente, NOMBRE, self.pedir(orden_id=self.orden.id))
        self.assertTrue(otra_vez['ya_estaba'])
        self.assertEqual(len(self.salidas()), 1)

    def test_apagado_no_sale(self):
        self.ajustes_za.enlace_pago_vendedoras = False
        self.assertIn('está apagado', self.mal(self.agente, NOMBRE, self.pedir(entrega='domicilio')))
        self.assertFalse(self.salidas())

    def test_si_falta_un_dato_dice_cual_y_no_sale(self):
        self.cliente.vat = False
        datos = self.bien(self.agente, NOMBRE, self.pedir(entrega='domicilio'))
        self.assertFalse(datos['enviado'])
        self.assertIn('Falta la cédula del cliente.', datos['faltan'])
        self.assertFalse(self.salidas())

    def test_con_varias_las_lista_y_sin_ninguna_lo_dice(self):
        otra = self.cotizacion()
        datos = self.bien(self.agente, NOMBRE, self.pedir())
        self.assertEqual({o['id'] for o in datos['cotizaciones']}, {self.orden.id, otra.id})
        (self.orden | otra).write({'state': 'cancel'})
        self.assertIn('ninguna cotización por pagar', self.mal(self.agente, NOMBRE, self.pedir()))
        self.assertFalse(self.salidas())

    def test_los_frenos_de_siempre(self):
        ajeno = self.cotizacion(self.env['res.partner'].create({'name': 'Otro Cliente'}))
        self.assertIn('no es del cliente', self.mal(self.agente, NOMBRE, self.pedir(orden_id=ajeno.id)))
        self.assertIn('entrega', self.mal(self.agente, NOMBRE, self.pedir(entrega='mañana')))
        vieja = self.abierta(id_externo='50762224444', nombre='Zzvieja', ts=self.ahora(hours=30))
        vieja.sudo().partner_id = self.cliente
        self.assertIn('24 horas', self.mal(self.agente, NOMBRE, {'conversacion_id': vieja.id, 'entrega': 'domicilio'}))
        self.cliente.dcasa_no_contactar = True
        self.assertIn('No contactar', self.mal(self.agente, NOMBRE, self.pedir(entrega='domicilio')))
        self.assertFalse(self.salidas())
        self.assertFalse(self.orden.require_payment, 'no se tocó el cobro')

    def test_una_vendedora_suelta_no_tiene_la_herramienta(self):
        suelta = new_test_user(self.env, login='enl_suelta', groups='base.group_user,sales_team.group_sale_salesman')
        self.assertFalse(self.correr(suelta, NOMBRE, self.pedir()).get('ok'))
        self.assertFalse(self.salidas())


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnlacePorElMcpEnUnChatDeLaZona(AgenteCierreCase):

    def test_va_por_la_puerta_de_la_zona_aunque_el_interruptor_de_las_vendedoras_este_apagado(self):
        partner, _oficial, _lead, caso, chat = self.caso_con_chat('Zoila Zona', '61010097')
        self.completar_datos(partner)
        orden = self.cotizada_por_la_persona(caso)
        self.worker.reset_mock()
        self.assertFalse(self.env['dcasa.za.ajustes'].obtener().enlace_pago_vendedoras)
        datos = self.bien(self.agente_gerencia, NOMBRE, {'conversacion_id': chat.id, 'orden_id': orden.id})
        self.assertEqual((datos['caso_id'], datos['como'], datos['venta']['numero']), (caso.id, 'web', orden.name))
        self.assertIn(f'/my/orders/{orden.id}?access_token=', self.ultimo_envio()['texto'])
        # El botón rojo de la Zona también la frena.
        self.env['dcasa.za.ajustes'].obtener().sudo().pausada = True
        self.assertTrue(self.mal(self.agente_gerencia, NOMBRE, {'conversacion_id': chat.id, 'orden_id': orden.id}))
        self.assertEqual(len(self.envios()), 1)
