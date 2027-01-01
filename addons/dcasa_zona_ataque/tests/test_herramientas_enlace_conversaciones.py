"""``enviar_enlace_de_pago``: el enlace de pago por el MCP en las conversaciones regulares (2026-12-31)."""
from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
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

    def test_por_el_mcp_los_datos_que_faltan_los_pone_el_cliente(self):
        """Abrinay, 2026-12-31: la conversación rechazada por la cédula. El agente nunca ve el enlace."""
        self.cliente.vat = False
        self.assertFalse(self.ajustes_za.cliente_completa_datos, 'el interruptor de las vendedoras sigue apagado')
        datos = self.bien(self.agente, NOMBRE, self.pedir(entrega='domicilio'), brian_canal='mcp')
        self.assertTrue(datos['enviado'] and datos['completa_el_cliente'], datos)
        self.assertIn('Falta la cédula del cliente.', datos['faltan'])
        (envio,) = self.salidas()
        self.assertIn('/mi-compra/', envio['texto'])
        enlace = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)])
        self.assertEqual((enlace.por_asistente, enlace._situacion()), (True, 'abierto'))
        leido = self.bien(self.agente, 'ver_conversacion', {'conversacion_id': self.conv.id}, brian_canal='mcp')
        self.assertIn('[enlace del cliente]', str(leido))
        self.assertNotIn('/mi-compra/', str(datos) + str(leido))
        otra_vez = self.bien(self.agente, NOMBRE, self.pedir(), brian_canal='mcp')
        self.assertTrue(otra_vez['ya_estaba'])
        self.assertEqual(len(self.salidas()), 1)
        # A una vendedora no se le abre nada: desde su pantalla sigue pidiendo los datos.
        Conv = self.env['dcasa.conversacion'].with_user(self.vendedora)
        self.assertIsNone(Conv.enlace_de_pago(self.conv.id, self.orden.id)['enlace'])
        self.assertFalse(self.ajustes_za.with_user(self.vendedora).with_context(brian_canal='mcp').sudo()
                         .asistente_libre(), 'ni aunque su llamada diga «mcp»')
        # Lo que el cliente cambie le llega a una persona, no a la cuenta del agente.
        enlace.usuario_id = self.agente
        enlace._avisar('Quiere otra dirección', tarea='Revisar la dirección')
        self.assertEqual(self.orden.activity_ids.user_id, self.vendedora)
        self.ajustes_za.asistentes_mcp_libres = False
        self.assertEqual(enlace._situacion(), 'no_sirve')
        self.assertFalse(self.bien(self.agente, NOMBRE, self.pedir(), brian_canal='mcp')['completa_el_cliente'])

    def test_sin_celular_no_sale_ni_por_el_mcp(self):
        self.cliente.write({'vat': False, 'phone': '123'})
        datos = self.bien(self.agente, NOMBRE, self.pedir(entrega='domicilio'), brian_canal='mcp')
        self.assertFalse(datos['enviado'] or datos['completa_el_cliente'])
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

    def test_no_cambia_una_entrega_ya_decidida(self):
        self.orden.dcasa_za_a_domicilio = True
        total = self.orden.amount_total
        self.assertIn('ya dice cómo se entrega', self.mal(self.agente, NOMBRE, self.pedir(entrega='retiro')))
        self.assertEqual(self.orden.amount_total, total)
        self.assertFalse(self.salidas())

    def test_la_unica_de_otro_contacto_de_la_empresa_no_sale_sola(self):
        contacto = self.env['res.partner'].create({'name': 'Otro Contacto', 'parent_id': self.cliente.id})
        self.orden.partner_id = contacto
        datos = self.bien(self.agente, NOMBRE, self.pedir())
        self.assertEqual([o['cliente'] for o in datos['cotizaciones']], ['Otro Contacto'])
        self.assertFalse(self.salidas())

    def test_un_envio_fallido_se_dice_y_se_puede_repetir(self):
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': False, 'motivo': 'sin_whatsapp'}, 422)
        datos = self.bien(self.agente, NOMBRE, self.pedir(entrega='domicilio'))
        self.assertFalse(datos['enviado'])
        self.assertEqual(datos['estado'], 'fallido')
        self.assertIn('NO salió', datos['nota'])
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': True, 'id_mensaje': 'wamid.segundo'})
        self.assertTrue(self.bien(self.agente, NOMBRE, self.pedir())['enviado'])

    def test_una_vendedora_suelta_no_tiene_la_herramienta(self):
        suelta = new_test_user(self.env, login='enl_suelta', groups='base.group_user,sales_team.group_sale_salesman')
        self.assertFalse(self.correr(suelta, NOMBRE, self.pedir()).get('ok'))
        self.assertFalse(self.salidas())


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnlacePorElMcpYLaZona(AgenteCierreCase):

    def test_al_cliente_de_la_zona_se_le_cobra_por_la_zona_aunque_escriba_por_otro_chat(self):
        self.env['dcasa.za.ajustes'].obtener().sudo().enlace_pago_vendedoras = True
        partner, oficial, _lead, caso, chat = self.caso_con_chat('Zoila Zona', '61010097')
        self.completar_datos(partner)
        orden = self.cotizada_por_la_persona(caso)
        otro_chat = self.Conversacion._registrar_mensaje(self.datos(
            'Hola por Messenger', canal='messenger', id_externo='psid-zoila', autor='cliente',
            ts=fields.Datetime.now()))[0]
        otro_chat = self.Conversacion.search([('id_externo', '=', 'psid-zoila')]) or otro_chat
        otro_chat.sudo().partner_id = partner
        self.worker.reset_mock()
        for conversacion in (chat, oficial, otro_chat):
            error = self.mal(self.agente_gerencia, NOMBRE, {'conversacion_id': conversacion.id, 'orden_id': orden.id})
            self.assertIn(f'enviar_pago_por_qr, caso_id={caso.id}, orden_id={orden.id}', error)
        self.assertFalse(self.envios())

    def test_en_la_zona_tambien_los_pone_el_cliente(self):
        partner, _oficial, _lead, caso, _chat = self.caso_con_chat('Zoraida Zona', '61010098')
        self.completar_datos(partner)
        partner.sudo().vat = False
        orden = self.cotizada_por_la_persona(caso)
        self.worker.reset_mock()
        pedido = {'caso_id': caso.id, 'orden_id': orden.id, 'como': 'web'}
        ajustes = self.env['dcasa.za.ajustes'].obtener().sudo()
        ajustes.asistentes_mcp_libres = False
        self.assertIn('cédula', self.mal(self.agente_zona, 'enviar_pago_por_qr', pedido), 'apagado, como siempre')
        ajustes.asistentes_mcp_libres = True
        datos = self.bien(self.agente_zona, 'enviar_pago_por_qr', pedido)
        self.assertIn('Falta la cédula del cliente.', datos['completa_el_cliente'])
        self.assertIn('/mi-compra/', self.envios()[-1]['texto'])
        self.assertNotIn('/mi-compra/', str(datos))
        self.assertEqual(orden.dcasa_za_caso_id, caso)

    def test_lo_que_caja_esta_revisando_no_se_cobra_otra_vez(self):
        self.env['dcasa.za.ajustes'].obtener().sudo().enlace_pago_vendedoras = True
        orden, _factura, _mensaje, _comprobante = self.comprobante_pendiente()
        chat = self.caso.conversacion_id
        self.caso.sudo().etapa = 'perdido'   # fuera de la Zona, pero Caja todavía lo tiene
        self.assertIn('Caja está revisando', self.mal(self.agente_gerencia, NOMBRE, {
            'conversacion_id': chat.id, 'orden_id': orden.id}))
