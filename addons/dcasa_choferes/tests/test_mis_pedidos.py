"""«Mis pedidos» (diseño de Avalon, 2026-12-21): qué pedidos entran, en qué paso va cada uno y qué botón lleva, quién
la ve, la medianoche de Panamá, el buscador, las partes del historial y que nada se consulte cuadro por cuadro."""
import base64
import itertools
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_catalogo.tests.existencias import con_existencias
from odoo.addons.dcasa_choferes.models import mis_pedidos as modelo
from odoo.addons.dcasa_choferes.models import mis_pedidos_paso as modelo_paso
from odoo.addons.dcasa_choferes.motor import mis_pedidos as motor
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import ChoferesComun

_mensajes = itertools.count(1)
PIXEL = base64.b64encode(base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='))


class MisPedidosComun(ChoferesComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ajustes.write({'modo_ofrecer': 'zona', 'listo_en_bodega_desde': datetime(2020, 1, 1)})
        cls.Caso = cls.env['dcasa.za.caso']
        cls.Mis = cls.env['dcasa.mis.pedidos']
        cls.otra = new_test_user(cls.env, login='zona_otra_mp', name='Otra Persona Zona',
                                 groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.agente = new_test_user(cls.env, login='agente_mp', name='Agente de la Persona',
                                   groups='base.group_user,dcasa_zona_ataque.group_za_agente')

    # -- datos -------------------------------------------------------------------------------------------------------

    def caso_de(self, cliente, persona=None):
        caso = self.Caso._abrir(cliente, 'propio', origen='propio', ingreso_por='persona')
        caso.sudo().persona_id = persona or self.zona
        return caso

    def de_la_zona(self, pedido, persona=None):
        pedido.sudo().dcasa_za_caso_id = self.caso_de(pedido.partner_id, persona)
        return pedido

    def vendio(self, pedido, usuario):
        """Una venta de Conversaciones: sin caso, y ``usuario`` es quien la vendió."""
        pedido.sudo().user_id = usuario
        return pedido

    def cotizacion(self, cliente, metodo=True):
        return self.env['sale.order'].create({
            'partner_id': cliente.id, 'carrier_id': self.metodo_retiro.id if metodo else False,
            'order_line': [(0, 0, {'product_id': self.mesa.id, 'product_uom_qty': 1, 'price_unit': 50.0})]})

    def comprobante(self, pedido, estado='pendiente', motivo='No se lee.'):
        comprobante = self.env['dcasa.za.comprobante'].sudo().create({
            'caso_id': pedido.sudo().dcasa_za_caso_id.id, 'orden_id': pedido.id, 'enviado_por': self.zona.id})
        if estado != 'pendiente':
            comprobante.write({'estado': estado, 'resuelto_en': fields.Datetime.now() - timedelta(minutes=10),
                               'motivo_rechazo': motivo if estado == 'rechazado' else False})
        return comprobante

    def mensaje_con_foto(self, cliente, sensible=True, ts=None, clase=False):
        """El cliente manda una foto por el WhatsApp oficial (en su chat, que se crea si no existe)."""
        Conversacion = self.env['dcasa.conversacion'].sudo()
        chat = Conversacion.search([('partner_id', '=', cliente.id)], limit=1) or Conversacion.create({
            'canal': 'whatsapp_cloud', 'id_externo': f'5076{cliente.id:07d}', 'partner_id': cliente.id,
            'estado': 'bot'})
        mensaje = self.env['dcasa.mensaje'].sudo().create({
            'conversacion_id': chat.id, 'direccion': 'entrante', 'autor': 'cliente', 'tipo': 'mensaje',
            'texto': 'Listo, ya pagué',
            'id_mensaje': f'wamid.mp.{next(_mensajes)}',
            'ts': ts or fields.Datetime.now(), 'tiene_sensible': sensible})
        mensaje.adjunto_ids = self.env['ir.attachment'].sudo().create({
            'name': 'pago.png', 'datas': PIXEL, 'mimetype': 'image/png', 'res_model': 'dcasa.mensaje',
            'res_id': mensaje.id, 'dcasa_sensible': sensible, 'dcasa_clase': clase})
        return mensaje

    def validar(self, salida):
        salida.move_ids.write({'picked': True})
        for movimiento in salida.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
        salida.with_context(skip_backorder=True)._action_done()
        self.assertEqual(salida.state, 'done')
        return salida

    # -- lo que se mira ----------------------------------------------------------------------------------------------

    def panel(self, usuario=None, persona=None):
        self.env.flush_all()
        return self.Mis.with_user(usuario or self.zona).panel(persona.id if persona else None)

    def cuadro(self, pedido, usuario=None):
        datos = self.panel(usuario)
        return next((c for c in datos['activos'] + datos['entregados_hoy'] if c['id'] == pedido.id), None)

    def paso(self, pedido, usuario=None):
        cuadro = self.cuadro(pedido, usuario)
        return (cuadro['paso'], cuadro['toca'], cuadro['boton'], cuadro['accion']) if cuadro else None

    def ids(self, usuario=None, persona=None):
        return {c['id'] for c in self.panel(usuario, persona)['activos']}


@tagged('post_install', '-at_install')
class TestMisPedidosPasos(MisPedidosComun):

    def test_por_mandar_y_lo_que_lleva_el_cuadro(self):
        pedido = self.de_la_zona(self.pedido_envio)
        self.assertEqual(self.paso(pedido), ('por_mandar', 'persona', 'Mandar al chofer', 'chofer'))
        cuadro = self.cuadro(pedido)
        self.assertEqual(cuadro['cliente'], 'CLIENTE DE PRUEBA ENVIO')
        self.assertIn('y 1 más', cuadro['producto'], 'dos productos: el primero y cuántos más')
        self.assertEqual(cuadro['destino'], 'Barrio Inventado, La Chorrera')
        self.assertEqual(cuadro['monto'], pedido.amount_total)
        self.assertEqual((cuadro['estado'], cuadro['foto'], cuadro['problema']), ('', '', False))
        self.assertNotIn(pedido.name, str(cuadro), 'el número del pedido no va en el cuadro')
        pedido.order_line[:1].product_id.product_tmpl_id.image_1920 = PIXEL
        self.assertIn('/web/image/product.product/', self.cuadro(pedido)['foto'])

    def test_de_mandarlo_al_chofer_a_entregado(self):
        self.mario.estado = 'suspendido'
        pedido = self.de_la_zona(self.pedido_envio)
        r = self.Mis.with_user(self.zona).accion(pedido.id, 'chofer')
        self.assertIn('quedó con Luis Inventado', r['mensaje'])
        self.assertEqual(r['avisos'][0]['chofer'], 'Luis')
        self.assertEqual(self.paso(pedido), ('con_chofer', 'otros', '', ''))
        self.assertEqual(self.cuadro(pedido)['detalle'], 'Luis Inventado')
        entrega = self.entrega_de(self.entrega_envio)
        entrega._salir(self.luis)
        self.assertEqual((self.paso(pedido)[0], self.cuadro(pedido)['estado']), ('en_camino', 'En camino'))
        entrega._transicion('entregada', 'tomada', tipo='entrega', origen='chofer', chofer_de=self.luis,
                            chofer_a=self.luis)
        cuadro = self.cuadro(pedido)
        self.assertEqual((cuadro['paso'], cuadro['estado'], cuadro['boton']), ('entregado', 'Entregado', ''))
        self.assertRegex(cuadro['hora'], r'^\d{1,2}:\d\d [AP]M$')
        self.assertNotIn(pedido.id, self.ids())

    def test_mandado_y_nadie_lo_toma(self):
        pedido = self.de_la_zona(self.pedido_envio)
        self.Mis.with_user(self.zona).accion(pedido.id, 'chofer')      # dos choferes: se ofrece a los dos
        self.assertEqual(self.paso(pedido), ('esperando_chofer', 'otros', '', ''))
        with self.assertRaisesRegex(UserError, 'cambió mientras'):
            self.Mis.with_user(self.zona).accion(pedido.id, 'chofer')

    def test_el_chofer_no_pudo_sale_en_rojo_y_se_vuelve_a_mandar(self):
        pedido = self.de_la_zona(self.pedido_envio)
        entrega = self.con_luis(pedido)
        entrega._transicion('no_estuvo', 'tomada', tipo='no_estuvo', origen='chofer', chofer_de=self.luis,
                            chofer_a=self.luis, nota='No contestaron el teléfono.')
        self.assertEqual(self.paso(pedido), ('no_estuvo', 'persona', 'Volver a mandarlo', 'reofrecer'))
        cuadro = self.cuadro(pedido)
        self.assertTrue(cuadro['problema'])
        self.assertEqual(cuadro['motivo'], 'El chofer no pudo entregarlo: no contestaron el teléfono')
        self.Mis.with_user(self.zona).accion(pedido.id, 'reofrecer')
        self.assertEqual(self.paso(pedido)[0], 'esperando_chofer')

    def con_luis(self, pedido):
        self.Entrega.with_user(self.zona)._mandar_orden(pedido)
        entrega = self.Entrega.sudo().search([('order_id', '=', pedido.id)])
        if entrega.estado == 'disponible':
            entrega.with_user(self.zona)._asignar(self.luis)
        return entrega.sudo()

    def test_se_devolvio(self):
        pedido = self.de_la_zona(self.pedido_envio)
        entrega = self.con_luis(pedido)
        entrega._transicion('devuelta', 'tomada', tipo='devuelve', origen='chofer', chofer_de=self.luis,
                            chofer_a=self.luis, nota='Venía golpeado')
        self.assertEqual(self.paso(pedido), ('devuelto', 'persona', 'Escribirle al cliente', 'chat'))
        self.assertEqual(self.cuadro(pedido)['motivo'], 'Se devolvió: venía golpeado')
        # Quien recibe en bodega (Gerencia) tiene ese botón; la persona de la Zona no puede.
        self.assertEqual(self.paso(pedido, self.ger)[2:], ('Recibido en bodega', 'recibido'))
        with self.assertRaises(UserError):
            self.Mis.with_user(self.zona).accion(pedido.id, 'recibido')
        self.Mis.with_user(self.ger).accion(pedido.id, 'recibido')
        self.assertEqual(self.paso(pedido, self.ger)[2:], ('Escribirle al cliente', 'chat'), 'sigue siendo un problema')

    def test_reprogramado_espera_su_dia(self):
        pedido = self.de_la_zona(self.pedido_envio)
        entrega = self.con_luis(pedido)
        manana = modelo.hoy_panama(self.env) + timedelta(days=1)
        entrega.with_user(self.zona)._reprogramar(manana, 'no_estara')
        self.assertEqual(self.paso(pedido), ('reprogramado', 'otros', '', ''))
        self.assertIn(manana.strftime('%d/%m/%Y'), self.cuadro(pedido)['estado'])
        entrega.reprogramada_para = modelo.hoy_panama(self.env)
        self.assertEqual(self.paso(pedido), ('por_mandar', 'persona', 'Mandar al chofer', 'chofer'))
        self.Mis.with_user(self.zona).accion(pedido.id, 'chofer')
        self.assertEqual(self.paso(pedido)[1], 'otros')

    def test_falta_el_pago_y_un_abono(self):
        sin_pagar = self.de_la_zona(self.venta(self.cliente_retiro, [(self.mesa, 1)], self.metodo_retiro, pago=0)[0])
        abono = self.de_la_zona(self.venta(self.cliente_flete, [(self.mesa, 1)], self.metodo_envio, pago=0.6)[0])
        for pedido in (sin_pagar, abono):
            self.assertEqual(self.paso(pedido), ('pago', 'persona', 'Mandar a Caja', 'caja'))
        self.comprobante(sin_pagar)
        self.assertEqual(self.paso(sin_pagar), ('caja', 'otros', '', ''))

    def test_como_se_entrega_y_retira_en_la_tienda(self):
        pedido, salida = self.venta(self.cliente_sin, [(self.mesa, 1)])
        self.de_la_zona(pedido)
        self.assertEqual(self.paso(pedido), ('como', 'persona', 'Elegir entrega', 'entrega'))
        self.assertEqual(self.cuadro(pedido)['destino'], '')
        self.Mis.with_user(self.zona).accion(pedido.id, 'entrega')
        self.assertTrue(pedido.carrier_id.dcasa_es_retiro)
        self.assertEqual(self.paso(pedido), ('retiro', 'otros', '', ''))
        self.assertEqual(self.cuadro(pedido)['destino'], 'Retiro en tienda')
        self.validar(salida)
        self.assertEqual(self.paso(pedido)[0], 'entregado', 'en un retiro, validar la salida es entregarlo')

    def test_bodega_lo_esta_alistando(self):
        pedido = self.de_la_zona(self.venta(self.cliente_envio, [(self.mesa, 1)], self.metodo_envio)[0])
        pedido.picking_ids.do_unreserve()
        self.assertEqual(self.paso(pedido), ('bodega', 'otros', '', ''))
        self.assertEqual(self.cuadro(pedido)['estado'], 'Bodega lo está alistando')

    def test_ferguson_no_va_con_chofer(self):
        ferguson = self.env['delivery.carrier'].search([('dcasa_ferguson', '=', True)], limit=1) \
            or self.metodo_envio.copy({'dcasa_ferguson': True})
        pedido, salida = self.venta(self.cliente_envio, [(self.mesa, 1)], ferguson)
        self.de_la_zona(pedido)
        self.assertEqual((self.paso(pedido)[0], self.cuadro(pedido)['destino']), ('bodega', 'Ferguson'))
        self.validar(salida)
        self.assertEqual(self.paso(pedido)[0], 'entregado')

    def test_uno_express_no_va_con_chofer_y_se_dice(self):
        uno = self.env['delivery.carrier']._dcasa_uno_express_crear() \
            or self.env['delivery.carrier']._dcasa_uno_express_metodo()
        # Sin precio no se confirma: ese freno se prueba en la Zona; aquí importa a quién se le entrega.
        with patch.object(type(self.env['sale.order']), '_dcasa_uno_express_por_confirmar', lambda orden: False):
            pedido, salida = self.venta(self.cliente_envio, [(self.mesa, 1)], uno)
        self.de_la_zona(pedido)
        self.assertEqual((self.paso(pedido)[0], self.cuadro(pedido)['destino']), ('bodega', 'Uno Express'))
        self.validar(salida)
        self.assertEqual(self.paso(pedido)[0], 'entregado', 'dárselo al transportista es entregarlo')

    def test_listo_en_bodega_no_es_entregado_ni_se_esconde_con_los_dias(self):
        pedido = self.de_la_zona(self.pedido_envio)
        self.validar(self.entrega_envio)
        self.assertEqual(self.paso(pedido)[0], 'por_mandar')
        self.entrega_envio.date_done = fields.Datetime.now() - timedelta(days=200)
        pedido.date_order = fields.Datetime.now() - timedelta(days=210)
        self.assertEqual(self.paso(pedido), ('confirmar', 'persona', 'Marcar entregado', 'entregado'))
        self.Mis.with_user(self.zona).accion(pedido.id, 'entregado')
        self.assertEqual(self.paso(pedido)[0], 'entregado')

    def test_lo_validado_antes_del_ajuste_ya_se_entrego(self):
        pedido = self.de_la_zona(self.pedido_envio)
        self.validar(self.entrega_envio)
        self.ajustes.listo_en_bodega_desde = fields.Datetime.now() + timedelta(days=1)
        self.assertEqual(self.paso(pedido)[0], 'entregado')

    def test_dos_salidas_manda_la_mas_urgente(self):
        pedido = self.de_la_zona(self.pedido_envio)
        otra = self.entrega_envio.copy({'sale_id': pedido.id})
        otra.move_ids.write({'sale_line_id': pedido.order_line[:1].id})
        otra.action_confirm()
        self.assertEqual(otra.sale_id, pedido)
        self.validar(self.entrega_envio)
        self.Entrega.sudo().create({'picking_id': self.entrega_envio.id, 'order_id': pedido.id,
                                    'company_id': pedido.company_id.id, 'estado': 'pendiente'})._transicion(
            'entregada', 'pendiente', tipo='entrega_mano', origen='gerencia')
        self.assertIn(pedido.id, self.ids(), 'queda una salida: el pedido sigue activo')

    def test_sin_salida_de_bodega_se_dice(self):
        pedido = self.de_la_zona(self.pedido_envio)
        self.entrega_envio.action_cancel()
        self.assertEqual(self.paso(pedido), ('sin_salida', 'otros', '', ''))


@tagged('post_install', '-at_install')
class TestMisPedidosComprobantes(MisPedidosComun):

    def test_la_cotizacion_entra_cuando_el_cliente_manda_su_comprobante(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        self.assertIsNone(self.paso(orden), 'una cotización sola no es un pedido')
        self.mensaje_con_foto(self.cliente_retiro, ts=fields.Datetime.now() + timedelta(minutes=1))
        self.assertEqual(self.paso(orden), ('comprobante', 'persona', 'Mandar a Caja', 'caja'))
        orden.carrier_id = False
        self.assertEqual(self.paso(orden), ('como', 'persona', 'Elegir entrega', 'entrega'))
        self.Mis.with_user(self.zona).accion(orden.id, 'entrega')
        self.assertEqual(self.paso(orden)[0], 'comprobante')

    def test_mandar_a_caja_de_verdad(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        mensaje = self.mensaje_con_foto(self.cliente_retiro, ts=fields.Datetime.now() + timedelta(minutes=1))
        orden.sudo().dcasa_za_caso_id.conversacion_oficial_id = mensaje.conversacion_id
        with self.assertRaises(UserError):
            self.Mis.with_user(self.zona).accion(orden.id, 'caja')          # sin decir cuál foto
        r = self.Mis.with_user(self.zona).accion(orden.id, 'caja', {'mensaje_id': mensaje.id, 'forma': 'yappy'})
        self.assertIn('Caja ya tiene', r['mensaje'])
        self.assertEqual(self.paso(orden), ('caja', 'otros', '', ''))

    def test_rechazado_pedir_otra_foto_y_llega_la_nueva(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        comprobante = self.comprobante(orden, 'rechazado')
        self.assertEqual(self.paso(orden), ('rechazado', 'persona', 'Pedir otra foto', 'otra_foto'))
        self.assertEqual(self.cuadro(orden)['motivo'], 'Caja lo rechazó: no se lee')
        Mis = self.Mis.with_user(self.zona)
        with self.assertRaisesRegex(UserError, 'Escribe el mensaje'):
            Mis.accion(orden.id, 'otra_foto', {'texto': '  '})
        mandados = []

        def za_enviar(modelo_, caso_id, texto, **_kw):
            mandados.append((caso_id, texto))
            return {'enviado': True, 'programado': False}
        with patch.object(type(self.Caso), 'za_enviar', za_enviar):
            Mis.accion(orden.id, 'otra_foto', {'texto': ' ¿Me mandas otra? '})
        self.assertEqual(mandados, [(orden.sudo().dcasa_za_caso_id.id, '¿Me mandas otra?')])
        self.assertTrue(comprobante.otra_foto_pedida_en)
        self.assertEqual(self.paso(orden), ('foto_pedida', 'otros', '', ''))
        self.mensaje_con_foto(self.cliente_retiro, sensible=False)
        self.assertEqual(self.paso(orden), ('comprobante', 'persona', 'Mandar a Caja', 'caja'))

    def test_una_foto_que_el_chat_no_deja_mandar_no_marca_nada(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        comprobante = self.comprobante(orden, 'rechazado')

        def za_enviar(modelo_, caso_id, texto, **_kw):
            raise UserError('La Zona está en pausa.')
        with patch.object(type(self.Caso), 'za_enviar', za_enviar), self.assertRaisesRegex(UserError, 'en pausa'):
            self.Mis.with_user(self.zona).accion(orden.id, 'otra_foto', {'texto': 'Hola'})
        self.assertFalse(comprobante.otra_foto_pedida_en)

    def test_lo_descartado_y_el_comprobante_de_otra_compra_no_cuentan(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        self.mensaje_con_foto(self.cliente_retiro, ts=fields.Datetime.now() + timedelta(minutes=1))
        caso = orden.sudo().dcasa_za_caso_id
        caso.etapa = 'perdido'
        self.assertIsNone(self.paso(orden))
        caso.etapa = 'contactado'
        self.assertIsNotNone(self.paso(orden))
        self.pedido_retiro.date_order = fields.Datetime.now() + timedelta(minutes=5)
        self.assertIsNone(self.paso(orden), 'el cliente confirmó otra venta después: ese comprobante era de esa')

    def test_el_problema_va_primero(self):
        self.de_la_zona(self.pedido_envio)
        self.de_la_zona(self.pedido_sin)
        self.de_la_zona(self.pedido_retiro)
        malo = self.de_la_zona(self.cotizacion(self.cliente_flete))
        self.comprobante(malo, 'rechazado')
        activos = self.panel()['activos']
        self.assertEqual([c['paso'] for c in activos], ['rechazado', 'como', 'por_mandar', 'retiro'])
        self.assertEqual(activos[0]['id'], malo.id)
        self.assertEqual([c['problema'] for c in activos], [True, False, False, False])

    # -- las fichas de arriba: filtrar por lo que toca hacer (2026-12-23) ---------------------------------------------

    def test_las_fichas_cuentan_lo_que_toca_hacer(self):
        self.de_la_zona(self.pedido_envio)                                  # mandar al chofer
        self.de_la_zona(self.pedido_sin)                                    # elegir entrega
        self.de_la_zona(self.pedido_retiro)                                 # en manos de otros
        malo = self.de_la_zona(self.cotizacion(self.cliente_flete))         # el problema
        self.comprobante(malo, 'rechazado')
        falta_pago = self.de_la_zona(self.cotizacion(self.cliente('Con Comprobante')))
        self.mensaje_con_foto(falta_pago.partner_id, ts=fields.Datetime.now() + timedelta(seconds=30))
        datos = self.panel()
        self.assertEqual([(f['id'], f['nombre'], f['cuantos']) for f in datos['filtros']], [
            ('rechazado', 'Caja lo rechazó', 1), ('hacer_caja', 'Mandar a Caja', 1),
            ('hacer_entrega', 'Elegir entrega', 1), ('hacer_chofer', 'Mandar al chofer', 1),
            ('retiro', 'Listo para retirar en la tienda', 1)],
            'en el orden de la página y solo las que tienen pedidos')
        self.assertEqual(sum(f['cuantos'] for f in datos['filtros']), len(datos['activos']), 'cada pedido, una vez')
        de_cada = {c['id']: c['filtro'] for c in datos['activos']}
        self.assertEqual((de_cada[self.pedido_envio.id], de_cada[self.pedido_sin.id], de_cada[falta_pago.id]),
                         ('hacer_chofer', 'hacer_entrega', 'hacer_caja'), 'el cuadro dice en qué ficha cae')
        # Lo entregado no cuenta: las fichas son de lo activo.
        self.validar(self.pedido_retiro.picking_ids)
        self.assertNotIn('retiro', [f['id'] for f in self.panel()['filtros']])

    def test_las_fichas_usan_los_pasos_que_ya_existen(self):
        """Ninguna ficha se inventa: cada paso cae en una, y la de lo que le toca a la persona se llama como su botón
        («Mandar a Caja» junta al que le falta el pago y al que ya mandó su comprobante)."""
        for clave, (_orden, quien, problema, texto, boton, accion) in motor.PASOS.items():
            with self.subTest(clave):
                esperado = (f'hacer_{accion}', boton) if quien == motor.PERSONA and not problema else (clave, texto)
                self.assertEqual(motor.filtro(clave), esperado)
        self.assertEqual(motor.filtros(['pago', 'en_camino', 'comprobante', 'rechazado', 'como']), [
            {'id': 'rechazado', 'nombre': 'Caja lo rechazó', 'cuantos': 1},
            {'id': 'hacer_caja', 'nombre': 'Mandar a Caja', 'cuantos': 2},
            {'id': 'hacer_entrega', 'nombre': 'Elegir entrega', 'cuantos': 1},
            {'id': 'en_camino', 'nombre': 'En camino', 'cuantos': 1}])
        self.assertEqual(motor.filtros([]), [])
        nombres = {}
        for clave in motor.PASOS:
            ficha, nombre = motor.filtro(clave)
            self.assertEqual(nombres.setdefault(ficha, nombre), nombre, 'una ficha, un solo nombre')

    # -- envío o retiro obligatorio (plan pago → chofer, 2026-12-18) --------------------------------------------------

    def test_sin_envio_ni_retiro_falta_decir_como_se_entrega(self):
        cotizacion = self.cotizacion(self.cliente_sin, metodo=False)
        self.assertTrue(self.Caso._za_falta_como_se_entrega(cotizacion))
        resultado = self.caso_de(self.cliente_sin)._za_poner_envio(cotizacion, {'retiro': True})
        self.assertTrue(resultado['retiro'])
        self.assertTrue(self.Caso._za_es_retiro(cotizacion))
        self.assertFalse(self.Caso._za_falta_como_se_entrega(cotizacion))

    def test_sin_metodo_de_retiro_no_se_exige(self):
        """Si no hay «Retiro en tienda», la persona no tendría cómo escogerlo: no se frena nada."""
        self.env['delivery.carrier'].search([('dcasa_es_retiro', '=', True)]).dcasa_es_retiro = False
        self.assertFalse(self.Caso._za_falta_como_se_entrega(self.cotizacion(self.cliente_sin, metodo=False)))

    def test_retiro_solo_para_lo_que_no_dice_como_se_entrega(self):
        pedido = self.de_la_zona(self.pedido_sin)
        self.Caso.with_user(self.zona).za_marcar_retiro(pedido.id)
        with self.assertRaisesRegex(UserError, 'ya dice cómo se entrega'):
            self.Caso.with_user(self.zona).za_marcar_retiro(pedido.id)
        with self.assertRaisesRegex(UserError, 'no es de tus clientes'):
            self.Caso.with_user(self.otra).za_marcar_retiro(self.de_la_zona(self.pedido_envio).id)
        for usuario in (self.vend, self.bodeguero, self.portal, self.agente):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_marcar_retiro(pedido.id)


@tagged('post_install', '-at_install')
class TestMisPedidosDeQuien(MisPedidosComun):

    def test_los_de_conversaciones_sin_caso_tambien_entran(self):
        segunda = new_test_user(self.env, login='segunda_mp', name='Segunda Cuenta',
                                groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        (segunda | self.agente).sudo().dcasa_za_cuenta_de_id = self.zona
        self.vendio(self.pedido_envio, self.zona)
        self.vendio(self.pedido_flete, segunda)
        self.vendio(self.pedido_retiro, self.vend)
        self.env.cr.execute('UPDATE sale_order SET create_uid = %s WHERE id = %s',
                            [self.agente.id, self.pedido_retiro.id])
        self.vendio(self.pedido_sin, self.vend)
        self.env.invalidate_all()
        suyos = {self.pedido_envio.id, self.pedido_flete.id, self.pedido_retiro.id}
        self.assertEqual(self.ids(), suyos, 'los que vendió ella, su otra cuenta y los que armó su agente')
        self.assertEqual(self.ids(segunda), suyos, 'es la misma persona: ve lo mismo con cualquiera de sus cuentas')
        self.de_la_zona(self.pedido_sin, self.otra)
        self.assertNotIn(self.pedido_sin.id, self.ids(), 'el caso es de otra persona')

    def test_sin_caso_los_mismos_botones(self):
        """Elegir entrega, pedir otra foto y mandar al chofer funcionan sin caso; «Mandar a Caja», con su
        interruptor."""
        sin_pagar = self.vendio(self.venta(self.cliente_retiro, [(self.mesa, 1)], self.metodo_retiro, pago=0)[0],
                                self.zona)
        self.vendio(self.pedido_sin, self.zona)
        self.vendio(self.pedido_envio, self.zona)
        self.assertEqual(self.paso(sin_pagar), ('pago', 'persona', 'Mandar a Caja', 'chat'), 'apagado: abre el chat')
        self.assertEqual(self.paso(self.pedido_sin), ('como', 'persona', 'Elegir entrega', 'entrega'))
        self.assertEqual(self.paso(self.pedido_envio), ('por_mandar', 'persona', 'Mandar al chofer', 'chofer'))
        Mis = self.Mis.with_user(self.zona)
        with self.assertRaises(UserError):
            Mis.accion(sin_pagar.id, 'caja', {'mensaje_id': 1})
        Mis.accion(self.pedido_envio.id, 'chofer')
        self.assertEqual(self.paso(self.pedido_envio)[1], 'otros', 'mandar al chofer no pide un caso')
        Mis.accion(self.pedido_sin.id, 'entrega')
        self.assertTrue(self.pedido_sin.carrier_id.dcasa_es_retiro)

    def test_mandar_a_caja_sin_caso_con_su_interruptor(self):
        self.env['dcasa.za.ajustes'].obtener().sudo().caja_conversaciones = True
        orden = self.vendio(self.cotizacion(self.cliente_retiro), self.zona)
        ahora = fields.Datetime.now()
        cedula = self.mensaje_con_foto(self.cliente_retiro, ts=ahora + timedelta(minutes=1), clase='identidad')
        self.assertIsNone(self.paso(orden), 'una cédula no convierte la cotización en un pedido')
        pago = self.mensaje_con_foto(self.cliente_retiro, ts=ahora + timedelta(minutes=2))
        self.assertEqual(self.paso(orden), ('comprobante', 'persona', 'Mandar a Caja', 'caja'))
        Mis = self.Mis.with_user(self.zona)
        self.assertEqual([f['id'] for f in Mis.fotos(orden.id)['fotos']], [pago.id], 'la cédula no se ofrece')
        with self.assertRaisesRegex(UserError, 'no es un comprobante'):
            Mis.accion(orden.id, 'caja', {'mensaje_id': cedula.id})
        self.assertIn('Caja ya tiene', Mis.accion(orden.id, 'caja', {'mensaje_id': pago.id})['mensaje'])
        comprobante = self.env['dcasa.za.comprobante'].sudo().search([('orden_id', '=', orden.id)])
        self.assertEqual((comprobante.desde, comprobante.caso_id.id, comprobante.partner_id, comprobante.enviado_por),
                         ('conversaciones', False, self.cliente_retiro, self.zona))
        self.assertTrue(pago.adjunto_ids.dcasa_sensible)
        self.assertFalse(orden.sudo().dcasa_za_caso_id, 'mandarlo no la vuelve de la Zona')
        self.assertEqual(self.paso(orden), ('caja', 'otros', '', ''))

    def test_no_es_un_comprobante_lo_dice_una_persona(self):
        """Si Juan no vio que era una cédula, la persona lo dice: deja de ser un pedido y sigue sensible."""
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        foto = self.mensaje_con_foto(self.cliente_retiro, ts=fields.Datetime.now() + timedelta(minutes=1))
        orden.sudo().dcasa_za_caso_id.conversacion_oficial_id = foto.conversacion_id
        self.assertEqual(self.paso(orden)[0], 'comprobante')
        self.assertEqual(self.Mis.with_user(self.zona).no_es_comprobante(orden.id, foto.id), {'fotos': []})
        self.assertIsNone(self.paso(orden))
        self.assertTrue(foto.adjunto_ids.dcasa_sensible)
        self.assertTrue(foto.tiene_sensible)
        for usuario in (self.agente, self.vend):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.Mis.with_user(usuario).no_es_comprobante(orden.id, foto.id)

    def test_pedir_otra_foto_sin_caso_sale_por_conversaciones(self):
        orden = self.vendio(self.cotizacion(self.cliente_retiro), self.zona)
        foto = self.mensaje_con_foto(self.cliente_retiro, ts=fields.Datetime.now() - timedelta(minutes=30))
        comprobante = self.comprobante(orden, 'rechazado')
        comprobante.write({'caso_id': False, 'mensaje_id': foto.id})
        self.assertEqual(self.paso(orden), ('rechazado', 'persona', 'Pedir otra foto', 'otra_foto'))
        mandados = []

        def enviar_respuesta(modelo_, conversacion_id, texto=None, **kw):
            mandados.append((conversacion_id, texto))
            return {'enviado': True, 'programado': False}
        with patch.object(type(self.env['dcasa.conversacion']), 'enviar_respuesta', enviar_respuesta):
            self.Mis.with_user(self.zona).accion(orden.id, 'otra_foto', {'texto': '¿Me mandas otra?'})
        self.assertEqual(mandados, [(foto.conversacion_id.id, '¿Me mandas otra?')])
        self.assertEqual(self.paso(orden)[0], 'foto_pedida')

    def test_el_cuadro_abre_el_chat_que_toca(self):
        Mis = self.Mis.with_user(self.zona)
        pedido = self.vendio(self.pedido_envio, self.zona)
        self.assertEqual(Mis.chat(pedido.id)['orden_id'], pedido.id, 'nunca ha escrito: se abre la venta')
        chat = self.mensaje_con_foto(self.cliente_envio).conversacion_id
        self.assertEqual(Mis.chat(pedido.id), {'caso_id': False, 'conversacion_id': chat.id, 'orden_id': False})
        self.de_la_zona(pedido)
        self.assertEqual(Mis.chat(pedido.id)['caso_id'], pedido.sudo().dcasa_za_caso_id.id)

    def test_con_el_caso_cerrado_se_abre_el_chat_donde_si_se_puede_escribir(self):
        """El cliente ya compró y su caso se cerró: la Zona no deja escribir ahí. Se abre su chat en Conversaciones; sin
        un chat que quien mira pueda abrir, el caso cerrado, como antes."""
        Mis = self.Mis.with_user(self.zona)
        pedido = self.de_la_zona(self.pedido_envio)
        caso = pedido.sudo().dcasa_za_caso_id
        nada = {'caso_id': False, 'conversacion_id': False, 'orden_id': False}
        caso.write({'etapa': 'cerrado', 'cerrado_en': fields.Datetime.now()})
        self.assertFalse(caso.abierto)
        self.assertEqual(Mis.chat(pedido.id), {**nada, 'caso_id': caso.id}, 'nunca ha escrito: el caso cerrado')
        chat = self.mensaje_con_foto(self.cliente_envio).conversacion_id
        self.assertEqual(Mis.chat(pedido.id), {**nada, 'conversacion_id': chat.id})
        self.assertEqual(self.Mis.with_user(self.ger).chat(pedido.id), {**nada, 'conversacion_id': chat.id})
        # Sin sudo: un chat que quien mira no puede abrir no se le ofrece.
        vacio = self.env['dcasa.conversacion']
        with patch.object(type(self.Mis), '_chats_visibles', lambda modelo_, orden: vacio):
            self.assertEqual(Mis.chat(pedido.id), {**nada, 'caso_id': caso.id})
        # Con el caso abierto, todo sigue igual: la Zona.
        caso.etapa = 'contactado'
        self.assertTrue(caso.abierto)
        self.assertEqual(Mis.chat(pedido.id), {**nada, 'caso_id': caso.id})

    def test_cada_quien_lo_suyo_y_gerencia_todo_con_su_selector(self):
        self.de_la_zona(self.pedido_envio)
        self.de_la_zona(self.pedido_flete, self.otra)
        self.vendio(self.pedido_sin, self.zona)
        self.vendio(self.pedido_retiro, self.vend)
        self.assertEqual(self.ids(), {self.pedido_envio.id, self.pedido_sin.id})
        self.assertEqual(self.ids(self.otra), {self.pedido_flete.id})
        self.assertEqual(self.panel()['personas'], [])
        with self.assertRaises(UserError):
            self.Mis.with_user(self.otra).accion(self.pedido_envio.id, 'chofer')
        with self.assertRaises(UserError):
            self.Mis.with_user(self.otra).chat(self.pedido_envio.id)
        # A la persona no le sirve pedir los de otra: sigue viendo lo suyo.
        self.assertEqual(self.ids(self.otra, self.zona), {self.pedido_flete.id})
        admin = self.env.ref('base.user_admin')
        for jefe in (self.ger, admin):
            with self.subTest(jefe.login):
                self.assertLessEqual({self.pedido_envio.id, self.pedido_flete.id, self.pedido_sin.id}, self.ids(jefe))
                self.assertNotIn(self.pedido_retiro.id, self.ids(jefe), 'lo de una vendedora no es de la Zona')
                self.assertEqual(self.ids(jefe, self.zona), {self.pedido_envio.id, self.pedido_sin.id})
        nombres = [p['nombre'] for p in self.panel(self.ger)['personas']]
        self.assertIn('Persona de la Zona', nombres)
        self.assertNotIn('Agente de la Persona', nombres)
        with self.assertRaisesRegex(UserError, 'no está en la lista'):
            self.panel(self.ger, self.vend)
        # Si ella no está, Gerencia hace lo que toca.
        self.Mis.with_user(self.ger).accion(self.pedido_envio.id, 'chofer')
        self.assertEqual(self.paso(self.pedido_envio, self.ger)[1], 'otros')

    def todos_los_metodos(self, usuario):
        Mis = self.Mis.with_user(usuario)
        return (Mis.panel, Mis.dias_anteriores, lambda: Mis.buscar('S'), lambda: Mis.chat(self.pedido_envio.id),
                lambda: Mis.accion(self.pedido_envio.id, 'chofer'))

    def test_ni_agentes_ni_vendedoras_ni_bodega_ni_portal(self):
        self.vendio(self.pedido_envio, self.vend)
        jefe_agente = new_test_user(self.env, login='jefe_agente_mp', name='Agente Con Gerencia', groups=(
            'base.group_user,dcasa_base.group_gerencia,dcasa_zona_ataque.group_za_agente'))
        for usuario in (self.agente, jefe_agente, self.vend, self.bodeguero, self.portal, self.sin_rol):
            for metodo in self.todos_los_metodos(usuario):
                with self.subTest(usuario.login), self.assertRaises(AccessError):
                    metodo()

    def menu_de(self, usuario):
        menus = self.env['ir.ui.menu'].with_user(usuario).load_menus(False)
        return any(isinstance(m, dict) and m.get('xmlid') == modelo.XMLID_MENU for m in menus.values())

    def test_el_menu_y_el_interruptor_de_las_vendedoras(self):
        self.vendio(self.pedido_envio, self.vend)
        self.assertFalse(self.ajustes.vendedoras_mis_pedidos, 'apagado de fábrica')
        self.assertTrue(all(self.menu_de(u) for u in (self.zona, self.ger, self.env.ref('base.user_admin'))))
        self.assertFalse(any(self.menu_de(u) for u in (self.vend, self.bodeguero, self.agente)))
        for usuario in (self.vend, self.zona, self.bodeguero):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.ajustes.with_user(usuario).write({'vendedoras_mis_pedidos': True})
        self.ajustes.with_user(self.ger).write({'vendedoras_mis_pedidos': True})
        self.assertTrue(self.menu_de(self.vend))
        self.assertFalse(self.menu_de(self.bodeguero))
        self.assertEqual(self.ids(self.vend), {self.pedido_envio.id}, 'solo sus ventas')
        self.assertEqual(self.paso(self.pedido_envio, self.vend)[2:], ('Mandar al chofer', 'chat'),
                         'mandar al chofer sigue siendo de la Zona y Gerencia (tiene su propio ajuste)')
        self.assertIn('Vendedora Choferes', [p['nombre'] for p in self.panel(self.ger)['personas']])
        with self.assertRaises(AccessError):
            self.Mis.with_user(self.agente).panel()
        self.ajustes.with_user(self.ger).write({'vendedoras_mis_pedidos': False})
        self.assertFalse(self.menu_de(self.vend))


@tagged('post_install', '-at_install')
class TestMisPedidosHistorial(MisPedidosComun):

    def entregado(self, cuando, cliente=None):
        """Un pedido de la persona que se retiró en la tienda en ``cuando`` (UTC)."""
        pedido, salida = self.venta(cliente or self.cliente_retiro, [(self.mesa, 1)], self.metodo_retiro)
        self.vendio(pedido, self.zona)
        self.validar(salida)
        salida.date_done = cuando
        pedido.date_order = cuando - timedelta(hours=1)
        return pedido

    def test_entregados_hoy_es_el_dia_de_panama(self):
        self.mesa_con_existencias()
        ahora = datetime(2026, 12, 22, 4, 30)          # las 11:30 p. m. del 21 en Panamá
        de_ayer = self.entregado(datetime(2026, 12, 21, 4, 59, 59))     # 11:59:59 p. m. del 20
        primero = self.entregado(datetime(2026, 12, 21, 5, 0))          # la medianoche: empieza el 21
        de_noche = self.entregado(datetime(2026, 12, 22, 3, 0))         # 10 p. m. del 21 (en UTC ya es 22)

        def hoy_de(momento):
            dia = modelo._a_panama(momento).date()
            with patch.object(fields.Date, 'context_today', lambda _r, timestamp=None: dia):
                panel = self.panel()
                antes = self.Mis.with_user(self.zona).dias_anteriores()
            return [c['id'] for c in panel['entregados_hoy']], [(c['id'], c['dia_texto']) for c in antes['pedidos']]
        hoy, antes = hoy_de(ahora)
        self.assertEqual(hoy, [de_noche.id, primero.id])
        self.assertEqual(antes, [(de_ayer.id, 'Ayer')])
        hoy, antes = hoy_de(datetime(2026, 12, 22, 5, 0))               # medianoche: la pestaña empieza de cero
        self.assertEqual(hoy, [])
        self.assertEqual(antes, [(de_noche.id, 'Ayer'), (primero.id, 'Ayer'), (de_ayer.id, 'Domingo 20 de diciembre')])

    def mesa_con_existencias(self):
        self.env['stock.quant'].sudo()._update_available_quantity(
            self.mesa, self.entrega_retiro.location_id, 200)

    def test_dias_anteriores_por_partes_sin_perder_ni_repetir(self):
        self.mesa_con_existencias()
        base = fields.Datetime.now().replace(microsecond=0) - timedelta(days=3)
        # Varios con la misma hora exacta: el corte entre partes no puede perder ninguno.
        pedidos = [self.entregado(base - timedelta(days=n // 3)) for n in range(8)]
        vistos, sigue, vueltas = [], None, 0
        with patch.object(modelo, 'POR_PARTES', 3):
            while True:
                r = self.Mis.with_user(self.zona).dias_anteriores(None, sigue)
                self.assertLessEqual(len(r['pedidos']), 3)
                vistos += [c['id'] for c in r['pedidos']]
                sigue, vueltas = r['sigue'], vueltas + 1
                if not sigue:
                    break
        self.assertEqual(vueltas, 3)
        self.assertEqual(len(vistos), len(set(vistos)))
        self.assertEqual(set(vistos), {p.id for p in pedidos})
        with self.assertRaises(UserError):
            self.Mis.with_user(self.zona).dias_anteriores(None, ['ayer', 'x'])

    def test_el_buscador_encuentra_por_cliente_y_por_numero_tambien_lo_viejo(self):
        self.mesa_con_existencias()
        viejo = self.entregado(datetime(2024, 3, 5, 15, 0), self.cliente('Zoila Rebuscada'))
        self.vendio(self.pedido_envio, self.zona)
        self.vendio(self.pedido_flete, self.otra)

        def buscar(texto, usuario=None, desde=0):
            return self.Mis.with_user(usuario or self.zona).buscar(texto, None, desde)
        for texto in ('zoila', 'REBUSCADA', viejo.name, f' {viejo.name} '):
            with self.subTest(texto):
                self.assertEqual([c['id'] for c in buscar(texto)['pedidos']], [viejo.id])
        cuadro = buscar('zoila')['pedidos'][0]
        self.assertEqual((cuadro['paso'], cuadro['dia_texto'], cuadro['hora']),
                         ('entregado', 'Martes 5 de marzo de 2024', '10:00 AM'))
        self.assertEqual(buscar(self.pedido_flete.name)['pedidos'], [], 'el de otra persona no sale')
        self.assertEqual(len(buscar(self.pedido_flete.name, self.ger)['pedidos']), 1)
        self.assertEqual(buscar('   ')['pedidos'], [])
        for _n in range(3):
            self.entregado(datetime(2024, 3, 6, 15, 0), viejo.partner_id)
        with patch.object(modelo, 'POR_PARTES', 3):
            primera = buscar('zoila')
            segunda = buscar('zoila', desde=primera['sigue'])
        self.assertEqual((len(primera['pedidos']), len(segunda['pedidos']), segunda['sigue']), (3, 1, None))


@tagged('post_install', '-at_install')
class TestMisPedidosRendimiento(MisPedidosComun):

    def test_quinientos_pedidos_con_las_mismas_consultas(self):
        """El panel con 500 pedidos activos (de clientes y productos distintos) hace las mismas consultas que con 20: lo
        que crece es el tamaño del lote (Odoo lee de 1,000 en 1,000), no una consulta por cuadro."""
        n = 500
        clientes = self.env['res.partner'].create([{'name': f'Cliente Lote {i}', 'city': 'La Chorrera'}
                                                   for i in range(n + 50)])
        productos = self.env['product.product'].create([
            {'name': f'Mueble {i}', 'type': 'consu', 'is_storable': True, 'list_price': 10} for i in range(40)])
        con_existencias(productos)
        Orden = self.env['sale.order'].with_context(tracking_disable=True, mail_create_nolog=True)
        metodos = [self.metodo_envio.id, self.metodo_retiro.id, False]
        ordenes = Orden.create([{
            'partner_id': clientes[i].id, 'user_id': self.zona.id, 'carrier_id': metodos[i % 3],
            'order_line': [(0, 0, {'product_id': productos[i % 40].id, 'product_uom_qty': 1, 'price_unit': 10})],
        } for i in range(n)])
        # Por tandas y con las estadísticas al día: confirmar 500 de un tirón deja a PostgreSQL sin un buen plan.
        for i in range(0, n, 50):
            ordenes[i:i + 50].action_confirm()
            self.env.flush_all()
            self.env.cr.execute('ANALYZE sale_order, sale_order_line, stock_picking, stock_move, stock_reference')
        ordenes[::5].date_order = fields.Datetime.now() - timedelta(days=400)
        # Y de todo un poco: con un chofer, los que no se pudieron entregar (con su nota) y los que Caja rechazó.
        for i, orden in enumerate(ordenes[1::7]):
            entrega = self.Entrega.sudo().create({
                'picking_id': orden.picking_ids.id, 'order_id': orden.id, 'company_id': orden.company_id.id,
                'estado': 'tomada' if i % 2 else 'no_estuvo', 'chofer_id': self.luis.id})
            self.Evento._asentar(entrega, 'no_estuvo', de='tomada', a='no_estuvo', origen='chofer', nota='No estaba')
        for orden in ordenes[2::7]:
            orden.sudo().dcasa_za_caso_id = self.caso_de(orden.partner_id)
            self.comprobante(orden, 'rechazado')
        borradores = Orden.create([{
            'partner_id': clientes[i].id, 'user_id': self.zona.id,
            'order_line': [(0, 0, {'product_id': productos[i % 40].id, 'product_uom_qty': 1, 'price_unit': 10})],
        } for i in range(n, n + 50)])
        for orden in borradores:
            orden.sudo().dcasa_za_caso_id = self.caso_de(orden.partner_id)
            self.comprobante(orden)

        def consultas(cuantos):
            suyas = ordenes[:cuantos] | borradores[:cuantos // 10]
            (ordenes | borradores).user_id = self.vend
            suyas.user_id = self.zona
            (ordenes | borradores).sudo().dcasa_za_caso_id.persona_id = self.otra
            suyas.sudo().dcasa_za_caso_id.persona_id = self.zona
            self.env.flush_all()
            self.Mis.with_user(self.zona).panel()          # calienta lo que se guarda en memoria
            self.env.invalidate_all()
            antes = self.env.cr.sql_log_count
            datos = self.Mis.with_user(self.zona).panel()
            activos = datos['activos']
            self.assertEqual({c['id'] for c in activos}, set(suyas.ids), 'salen todos, también los viejos')
            self.assertEqual(sum(f['cuantos'] for f in datos['filtros']), len(activos), 'las fichas, del mismo lote')
            return self.env.cr.sql_log_count - antes
        pocas, muchas = consultas(20), consultas(n)
        self.assertLessEqual(muchas, pocas + 12, f'con 20: {pocas} consultas; con {n}: {muchas}')
        self.assertLess(muchas, 120)

    def test_los_pasos_salen_de_una_sola_funcion(self):
        """La pantalla, el historial, el buscador y los botones preguntan lo mismo: ``_pasos``."""
        self.de_la_zona(self.pedido_envio)
        llamadas = []
        original = modelo_paso.DcasaMisPedidosPaso._pasos

        def contar(modelo_, ordenes):
            llamadas.append(len(ordenes))
            return original(modelo_, ordenes)
        with patch.object(modelo_paso.DcasaMisPedidosPaso, '_pasos', contar):
            self.panel()
            self.Mis.with_user(self.zona).buscar(self.pedido_envio.name)
        self.assertEqual(len(llamadas), 3, 'activos, entregados hoy y el buscador: un lote cada uno')

    def test_las_palabras_de_los_pasos(self):
        for clave, (_orden, quien, problema, texto, boton, accion) in motor.PASOS.items():
            with self.subTest(clave):
                self.assertTrue(texto)
                self.assertEqual(bool(boton), quien == motor.PERSONA, 'botón si le toca; si no, dónde está')
                self.assertEqual(bool(accion), bool(boton))
                self.assertFalse(problema and quien != motor.PERSONA)
        self.assertEqual(motor.motivo('rechazado', '  No se lee.. '), 'Caja lo rechazó: no se lee')
        self.assertEqual(motor.motivo('devuelto'), 'Se devolvió')
        self.assertLessEqual(len(motor.motivo('devuelto', 'x' * 400)), motor.MAX_MOTIVO + 20)
        self.assertEqual(motor.hora_txt(datetime(2026, 1, 1, 0, 5)), '12:05 AM')
        self.assertEqual(motor.hora_txt(datetime(2026, 1, 1, 14, 40)), '2:40 PM')
