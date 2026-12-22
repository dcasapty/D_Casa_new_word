"""«🚚 Envío», «¿Cómo se entrega?» y la tarjeta de la ubicación en Conversaciones (aprobado por la dueña, 2026-12-22).

* Apagado de fábrica para las vendedoras: no ven nada y el servidor rechaza cada llamada; la persona de la Zona,
  Gerencia y los administradores lo tienen siempre. Solo Gerencia y administradores cambian el interruptor.
* Una vendedora, solo en sus chats y con las cotizaciones del cliente del chat.
* La ubicación que manda el cliente por su cuenta: la tarjeta con el precio y el botón; nada se suma solo.
* La que se pidió PARA una cotización y se marcó en ese enlace: se suma sola. Nunca a una venta confirmada, pagada, con
  un pago en curso o con otra entrega ya decidida.
* Sin tarifa: «se cotiza aparte», no suma nada y el enlace de pago lo avisa antes de salir. Uno Express: nunca $0.00.
"""
import json
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import JuanCase
from odoo.addons.dcasa_envios.motor.texto import dinero
from odoo.addons.dcasa_envios.tests.common import importar
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .test_enlace_pago_vendedoras import DATOS_COMPLETOS

# Junto a «Villa Prueba II» del fixture de envíos (La Chorrera).
CERCA = (8.9012, -79.8013)
COMPARTIDA = '(el cliente compartió su ubicación de entrega)'


class EnvioChatCase(JuanCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.otra = new_test_user(cls.env, login='ec_otra', name='Otra Vendedora',
                                 groups='base.group_user,sales_team.group_sale_salesman')
        cls.persona_za = new_test_user(
            cls.env, login='ec_persona', name='Persona Zona',
            groups='base.group_user,sales_team.group_sale_salesman,dcasa_zona_ataque.group_za_persona')
        cls.admin = new_test_user(cls.env, login='ec_admin', name='Admin Envío',
                                  groups='base.group_user,base.group_system,sales_team.group_sale_manager')
        cls.gerencia_envios = new_test_user(cls.env, login='ec_ger', name='Gerencia Envíos',
                                            groups='base.group_user,dcasa_base.group_gerencia')
        importar(cls.env, cls.gerencia_envios)
        cls.env['dcasa.envio.tarifa'].search([], limit=1).with_user(cls.gerencia_envios).action_aprobar()
        cls.producto = cls.env['product.product'].create({
            'name': 'ZZ Mesa Envío', 'list_price': 300.0, 'type': 'consu', 'sale_ok': True})
        cls.za_ajustes = cls.env['dcasa.za.ajustes'].obtener()
        cls.Tarjeta = cls.env['dcasa.envio.tarjeta']
        cls.env['delivery.carrier']._dcasa_uno_express_crear()
        cls.env['res.users']._dcasa_poner_restriccion(True)

    def setUp(self):
        super().setUp()
        self.conv = self.conversacion('Hola, quiero la mesa', id_externo='50761240001')
        self.cliente = self.conv.partner_id
        self.cliente.sudo().write(DATOS_COMPLETOS)
        self.conv._poner_en_humano(usuario=self.vendedora)
        self.orden = self.cotizacion()
        self.za_ajustes.sudo().envio_vendedoras = True
        self.configurar_worker()

    def cotizacion(self, cliente=None, vendedora=None):
        return self.env['sale.order'].sudo().create({
            'partner_id': (cliente or self.cliente).id, 'user_id': (vendedora or self.vendedora).id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 300.0})]})

    def panel(self, usuario=None):
        return self.Conversacion.with_user(usuario or self.vendedora)

    def envio(self, usuario=None):
        return self.panel(usuario).ficha(self.conv.id)['envio']

    def lineas_de_envio(self, orden=None):
        return (orden or self.orden).order_line.filtered('is_delivery')

    def llega_ubicacion(self, punto=CERCA, conv=None, origen='whatsapp'):
        """Lo que hace el Worker de Juan: el mensaje y, aparte, el punto (``POST /ubicacion``)."""
        conv = conv or self.conv
        mensaje = self._mensaje(conv, COMPARTIDA)
        ficha = conv.partner_id.sudo()
        ficha._dcasa_poner_ubicacion(*punto, origen, confirmada=True)
        conv.sudo()._dcasa_ubic_avisar_al_equipo(ficha)
        return mensaje

    def _mensaje(self, conv, texto):
        mensaje, _creado = self.Mensaje._crear_si_no_existe({
            'conversacion_id': conv.id, 'id_mensaje': self.Mensaje._id_local(), 'direccion': 'entrante',
            'autor': 'cliente', 'texto': texto, 'ts': fields.Datetime.now(), 'origen': 'canal',
            'estado_envio': 'recibido'})
        return mensaje

    def tarjetas(self, usuario=None):
        return {m['id']: m['ubicacion'] for m in self.panel(usuario).hilo(self.conv.id)['mensajes'] if 'ubicacion' in m}

    def sin_tarifa(self):
        """La zona del punto se queda sin precio en la tabla (un lugar sin revisar no le da precio al cliente)."""
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        self.env.cr.execute('UPDATE dcasa_envio_lugar SET revisado = FALSE WHERE id = %s', [lugar.id])
        lugar.invalidate_recordset()
        return lugar

    def pago(self, orden, estado='pending'):
        proveedor = self.env['payment.provider'].sudo().with_context(active_test=False).search([], limit=1)
        metodo = self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1)
        return self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id,
            'reference': f'EC-{orden.id}-{estado}', 'state': estado, 'sale_order_ids': [(6, 0, orden.ids)]})

    def pedir(self, orden=None, usuario=None):
        r = self.panel(usuario).envio_pedir_ubicacion(self.conv.id, orden.id if orden else None)
        return r, self.Tarjeta.sudo().search([('partner_id', '=', self.cliente.id), ('pedida', '=', True)], limit=1)


@tagged('post_install', '-at_install')
class TestLaPuertaDelEnvio(EnvioChatCase):

    def llamadas(self, usuario, conv=None, orden=None):
        conv, orden, p = (conv or self.conv).id, (orden or self.orden).id, self.panel(usuario)
        return {
            'envio_ubicacion': lambda: p.envio_ubicacion(conv),
            'envio_buscar': lambda: p.envio_buscar(conv, 'Villa Prueba'),
            'envio_precio': lambda: p.envio_precio(conv, 1),
            'envio_poner_entrega': lambda: p.envio_poner_entrega(conv, orden, 'retiro'),
            'envio_sumar_ubicacion': lambda: p.envio_sumar_ubicacion(conv, 1, orden),
            'envio_pedir_ubicacion': lambda: p.envio_pedir_ubicacion(conv, orden),
            'envio_poner_ubicacion': lambda: p.envio_poner_ubicacion(conv, f'{CERCA[0]}, {CERCA[1]}'),
        }

    def test_apagado_de_fabrica_la_vendedora_no_ve_nada_y_el_servidor_la_rechaza(self):
        self.assertFalse(self.env['dcasa.za.ajustes'].default_get(['envio_vendedoras'])['envio_vendedoras'])
        self.za_ajustes.sudo().envio_vendedoras = False
        self.llega_ubicacion()
        self.assertEqual(self.envio(), {'activo': False})
        self.assertFalse(self.tarjetas())
        for nombre, llamada in self.llamadas(self.vendedora).items():
            with self.subTest(metodo=nombre), self.assertRaisesRegex(AccessError, 'está apagado'):
                llamada()
        self.assertFalse(self.lineas_de_envio())

    def test_la_persona_de_la_zona_gerencia_y_administradores_siempre(self):
        self.za_ajustes.sudo().envio_vendedoras = False
        self.llega_ubicacion()
        self.orden.sudo().user_id = False
        for quien in (self.persona_za, self.gerente, self.admin):
            with self.subTest(quien=quien.login):
                self.assertTrue(self.envio(quien)['activo'])
                self.assertTrue(self.tarjetas(quien))
                self.assertTrue(self.panel(quien).envio_buscar(self.conv.id, 'Villa Prueba')['resultados'])

    def test_una_vendedora_solo_en_sus_chats(self):
        self.llega_ubicacion()
        self.assertEqual(self.envio(self.otra), {'activo': False})
        self.assertFalse(self.tarjetas(self.otra))
        for nombre, llamada in self.llamadas(self.otra).items():
            with self.subTest(metodo=nombre), self.assertRaisesRegex(AccessError, 'no es tuyo'):
                llamada()
        # El que atiende el asistente tampoco: primero lo toma.
        self.conv.sudo().asignada_a = False
        with self.assertRaisesRegex(AccessError, 'Atender'):
            self.panel().envio_poner_entrega(self.conv.id, self.orden.id, 'retiro')

    def test_ni_la_venta_de_otro_cliente_ni_la_de_otra_vendedora(self):
        ajena = self.cotizacion(self.Partner.create({**DATOS_COMPLETOS, 'name': 'Pedro Pablo Ajeno',
                                                     'phone': '6123-9999', 'vat': '8-765-432',
                                                     'email': 'pedro.ajeno@gmail.com'}))
        with self.assertRaisesRegex(UserError, 'no es del cliente'):
            self.panel().envio_poner_entrega(self.conv.id, ajena.id, 'ferguson')
        with self.assertRaisesRegex(UserError, 'no es del cliente'):
            self.panel().envio_pedir_ubicacion(self.conv.id, ajena.id)
        de_la_otra = self.cotizacion(vendedora=self.otra)
        with self.assertRaisesRegex(AccessError, 'otra vendedora'):
            self.panel().envio_poner_entrega(self.conv.id, de_la_otra.id, 'ferguson')
        self.assertFalse(self.lineas_de_envio(ajena) | self.lineas_de_envio(de_la_otra))
        self.assertNotIn(de_la_otra.id, [o['id'] for o in self.envio()['ordenes']])

    def test_la_tarjeta_de_otro_chat_no_se_suma(self):
        otra_conv = self.conversacion('Hola', id_externo='50761240002')
        otra_conv.partner_id.sudo().name = 'Otro Cliente'
        self.llega_ubicacion(conv=otra_conv)
        tarjeta = self.Tarjeta.sudo().search([('conversacion_id', '=', otra_conv.id)])
        with self.assertRaisesRegex(UserError, 'no es de este chat'):
            self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta.id, self.orden.id)

    def test_solo_gerencia_y_los_administradores_cambian_el_interruptor(self):
        for quien in (self.vendedora, self.persona_za):
            with self.subTest(quien=quien.login), self.assertRaises(AccessError):
                self.za_ajustes.with_user(quien).write({'envio_vendedoras': False})
        self.za_ajustes.with_user(self.gerente).write({'envio_vendedoras': False})
        self.za_ajustes.with_user(self.admin).write({'envio_vendedoras': True})
        self.assertTrue(self.za_ajustes.envio_vendedoras)


@tagged('post_install', '-at_install')
class TestLaTarjetaDeLaUbicacion(EnvioChatCase):

    def test_debajo_de_su_mensaje_con_el_precio_y_nada_se_suma_solo(self):
        mensaje = self.llega_ubicacion()
        self.assertFalse(self.lineas_de_envio(), 'la mandó por su cuenta: solo sale el botón')
        tarjeta = self.tarjetas()[mensaje.id]
        cifras = self.env['dcasa.envio.reglas']._cifras(self.cliente.dcasa_ubic_lugar_id.id)
        self.assertEqual((tarjeta['estado'], tarjeta['con_precio'], tarjeta['precio_texto']),
                         ('recibida', True, cifras['total_con_itbms_texto']))
        self.assertIn('La Chorrera', tarjeta['zona'])
        texto = json.dumps(tarjeta, ensure_ascii=False)
        self.assertNotIn(str(CERCA[0]), texto, 'nunca las coordenadas')
        self.assertNotIn(str(CERCA[1]), texto)
        r = self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta['id'], self.orden.id)
        self.assertTrue(r['envio']['agregado'], r)
        self.assertEqual(self.lineas_de_envio().dcasa_envio_lugar_id, self.cliente.dcasa_ubic_lugar_id)
        self.assertEqual(self.lineas_de_envio().price_unit, cifras['envio'])
        self.assertEqual(self.orden.partner_shipping_id, self.cliente)
        # Un doble clic no lo suma dos veces.
        total = self.orden.amount_total
        self.assertTrue(self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta['id'], self.orden.id)['ya_estaba'])
        self.assertEqual((len(self.lineas_de_envio()), self.orden.amount_total), (1, total))
        self.assertTrue(self.tarjetas()[mensaje.id]['ordenes'][0]['sumado'])

    def test_sin_tarifa_se_cotiza_aparte_y_sin_boton(self):
        self.sin_tarifa()
        mensaje = self.llega_ubicacion()
        tarjeta = self.tarjetas()[mensaje.id]
        self.assertFalse(tarjeta['con_precio'])
        self.assertEqual(tarjeta['precio_texto'], '')
        with self.assertRaisesRegex(UserError, 'se cotiza aparte'):
            self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta['id'], self.orden.id)
        self.assertFalse(self.lineas_de_envio())

    def test_con_varias_cotizaciones_se_escoge_cual(self):
        segunda = self.cotizacion()
        mensaje = self.llega_ubicacion()
        tarjeta = self.tarjetas()[mensaje.id]
        self.assertEqual({o['id'] for o in tarjeta['ordenes']}, {self.orden.id, segunda.id})
        self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta['id'], segunda.id)
        self.assertTrue(self.lineas_de_envio(segunda))
        self.assertFalse(self.lineas_de_envio(self.orden))

    def test_si_despues_manda_otra_ubicacion_la_primera_ya_no_se_suma(self):
        primero = self.llega_ubicacion()
        self.Tarjeta.sudo().search([]).recibida_el = fields.Datetime.now() - timedelta(minutes=5)
        segundo = self.llega_ubicacion()
        tarjetas = self.tarjetas()
        self.assertEqual((tarjetas[primero.id]['vigente'], tarjetas[segundo.id]['vigente']), (False, True))
        with self.assertRaisesRegex(UserError, 'otra ubicación'):
            self.panel().envio_sumar_ubicacion(self.conv.id, tarjetas[primero.id]['id'], self.orden.id)

    def test_una_venta_confirmada_solo_dice_que_es_distinto(self):
        self.panel().envio_poner_entrega(self.conv.id, self.orden.id, 'ferguson')
        self.orden.action_confirm()
        antes = self.orden.amount_total
        mensaje = self.llega_ubicacion()
        tarjeta = self.tarjetas()[mensaje.id]
        self.assertFalse(tarjeta['ordenes'])
        with self.assertRaisesRegex(UserError, 'ya está confirmada'):
            self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta['id'], self.orden.id)
        self.assertEqual(self.orden.amount_total, antes)

    def test_un_pago_en_curso_no_se_toca_y_se_dice(self):
        self.pago(self.orden)
        antes = self.orden.amount_total
        mensaje = self.llega_ubicacion()
        tarjeta = self.tarjetas()[mensaje.id]
        self.assertFalse(tarjeta['ordenes'])
        self.assertIn('pago en curso', ' '.join(tarjeta['diferencias']))
        for hacer in (lambda: self.panel().envio_sumar_ubicacion(self.conv.id, tarjeta['id'], self.orden.id),
                      lambda: self.panel().envio_poner_entrega(self.conv.id, self.orden.id, 'ferguson')):
            with self.assertRaisesRegex(UserError, 'pago en curso'):
                hacer()
        self.assertEqual(self.orden.amount_total, antes)
        self.assertIn('pago en curso', self.envio()['ordenes'][0]['freno_texto'])


@tagged('post_install', '-at_install')
class TestSeSumaSola(EnvioChatCase):

    def test_pedida_para_una_cotizacion_se_suma_sola_al_marcarla(self):
        otra = self.cotizacion()
        r, tarjeta = self.pedir(self.orden)
        self.assertTrue(r['enviado'])
        mensaje = self.Mensaje.browse(r['mensaje']['id'])
        self.assertIn('/u/', mensaje.texto)
        self.assertFalse(tarjeta.enlace_id.conversacion_id, 'Juan no le contesta solo a quien atiende una persona')
        self.assertEqual(self.tarjetas()[mensaje.id]['estado'], 'esperando')
        self.assertEqual(self.envio()['esperando']['para'], self.orden.name)
        # Un doble clic no manda dos enlaces.
        self.assertTrue(self.panel().envio_pedir_ubicacion(self.conv.id, self.orden.id)['ya_estaba'])
        salientes = self.Mensaje.search_count([('conversacion_id', '=', self.conv.id), ('direccion', '=', 'saliente')])
        tarjeta.enlace_id._confirmar(*CERCA, 'pin', referencia='Casa 12')
        self.assertEqual(self.lineas_de_envio().dcasa_envio_lugar_id, self.cliente.dcasa_ubic_lugar_id)
        self.assertFalse(self.lineas_de_envio(otra), 'solo a la cotización para la que se pidió')
        vista = self.tarjetas()[mensaje.id]
        self.assertTrue(vista['sumada'])
        self.assertIn(self.orden.name, vista['resultado'])
        self.assertIn('Ubicación recibida', self.Mensaje.search([('conversacion_id', '=', self.conv.id)], limit=1,
                                                                order='id desc').texto)
        self.assertEqual(salientes, self.Mensaje.search_count(
            [('conversacion_id', '=', self.conv.id), ('direccion', '=', 'saliente')]), 'no se le escribió al cliente')
        self.assertFalse(self.envio()['esperando'])

    def test_pedida_sin_cotizacion_o_mandada_por_el_chat_no_se_suma_sola(self):
        _r, tarjeta = self.pedir()
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertFalse(self.lineas_de_envio())
        self.env.cr.execute("UPDATE dcasa_envio_tarjeta SET create_date = create_date - interval '5 minutes'")
        self.Tarjeta.invalidate_model()
        _r, segunda = self.pedir(self.orden)
        self.assertNotEqual(tarjeta, segunda)
        self.env.cr.execute("UPDATE dcasa_envio_tarjeta SET create_date = create_date - interval '1 minutes'")
        self.Tarjeta.invalidate_model()
        self.llega_ubicacion()
        self.assertFalse(self.lineas_de_envio(), 'la mandó por el chat, no con el enlace: solo el botón')
        self.assertEqual(segunda._estado(), 'otro_camino')

    def test_ya_enviada_dice_que_el_total_cambio_y_se_vuelve_a_mandar(self):
        self.orden.action_quotation_sent()
        antes = self.orden.amount_total
        _r, tarjeta = self.pedir(self.orden)
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertGreater(self.orden.amount_total, antes)
        cambio = self.envio()['ordenes'][0]['total_cambio']
        self.assertEqual(cambio['antes_texto'], dinero(antes))
        self.assertNotIn('otra vez', tarjeta.resultado, 'eso lo dice la línea del pedido: aquí no se repite')
        self.env['dcasa.envio.reglas']._ya_se_mando(self.orden)
        self.assertIsNone(self.envio()['ordenes'][0]['total_cambio'])

    def test_confirmada_o_con_un_pago_en_curso_no_se_cambia(self):
        _r, tarjeta = self.pedir(self.orden)
        self.pago(self.orden)
        antes = self.orden.amount_total
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertEqual(self.orden.amount_total, antes)
        self.assertIn('pago en curso', tarjeta.resultado)
        self.assertIn('sería', tarjeta.resultado, 'dice qué es distinto')
        self.assertFalse(tarjeta.sumada)
        confirmada = self.cotizacion()
        self.env.cr.execute("UPDATE dcasa_envio_tarjeta SET create_date = create_date - interval '5 minutes'")
        self.Tarjeta.invalidate_model()
        _r, segunda = self.pedir(confirmada)
        confirmada.action_confirm()
        antes = confirmada.amount_total
        segunda.enlace_id._confirmar(*CERCA, 'pin')
        self.assertEqual(confirmada.amount_total, antes)
        self.assertIn('ya está confirmada', segunda.resultado)

    def test_si_mientras_tanto_se_dijo_otra_entrega_no_se_pisa(self):
        _r, tarjeta = self.pedir(self.orden)
        self.panel().envio_poner_entrega(self.conv.id, self.orden.id, 'ferguson')
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertTrue(self.orden.carrier_id.dcasa_ferguson)
        self.assertIn('otra forma', tarjeta.resultado)

    def test_si_la_cotizacion_cambio_de_cliente_no_se_le_toca_nada(self):
        _r, tarjeta = self.pedir(self.orden)
        otro = self.Partner.create({'name': 'Otro Cliente', 'phone': '6123-0000'})
        self.orden.sudo().write({'partner_id': otro.id, 'partner_shipping_id': otro.id, 'partner_invoice_id': otro.id})
        antes = self.orden.amount_total
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertEqual((self.orden.amount_total, self.orden.partner_shipping_id), (antes, otro))
        self.assertFalse(tarjeta.sumada)
        self.assertIn('ahora es de otro cliente', tarjeta.resultado)
        self.assertTrue(self.cliente._dcasa_ubic_confiable(), 'su punto sí quedó guardado')

    def test_sin_tarifa_no_suma_nada(self):
        self.sin_tarifa()
        _r, tarjeta = self.pedir(self.orden)
        antes = self.orden.amount_total
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.assertEqual(self.orden.amount_total, antes)
        self.assertIn('se cotiza aparte', tarjeta.resultado)
        self.assertEqual(self.envio()['ordenes'][0]['falta'], 'aparte')

    def test_vencida_se_ve_y_se_vuelve_a_mandar_sin_escribirle_sola(self):
        r, tarjeta = self.pedir(self.orden)
        ayer = fields.Datetime.now() - timedelta(hours=25)
        self.env.cr.execute('UPDATE dcasa_envio_tarjeta SET create_date = %s, vence = %s WHERE id = %s',
                            [ayer, ayer + timedelta(hours=24), tarjeta.id])
        self.Tarjeta.invalidate_model()
        tarjeta.enlace_id.vence = ayer + timedelta(hours=24)
        vista = self.tarjetas()[r['mensaje']['id']]
        self.assertEqual((vista['estado'], vista['puede_reenviar']), ('vencida', True))
        self.assertEqual(self.envio()['esperando']['estado'], 'vencida')
        self.assertEqual(self.panel().envio_ubicacion(self.conv.id)['estado'], 'vencida')
        nueva, segunda = self.pedir(self.orden)
        self.assertNotEqual(tarjeta, segunda)
        self.assertTrue(tarjeta.reemplazada)
        self.assertFalse(self.tarjetas()[r['mensaje']['id']]['puede_reenviar'])
        self.assertEqual(self.tarjetas()[nueva['mensaje']['id']]['estado'], 'esperando')


@tagged('post_install', '-at_install')
class TestComoSeEntrega(EnvioChatCase):

    def poner(self, opcion, orden=None, **extra):
        return self.panel().envio_poner_entrega(self.conv.id, (orden or self.orden).id, opcion, **extra)

    def test_un_toque_y_cambiarla_pone_al_dia_el_total(self):
        self.assertEqual(self.envio()['ordenes'][0]['opcion'], '')
        base = self.orden.amount_total
        r = self.poner('ferguson')
        self.assertEqual(r['orden']['opcion'], 'ferguson')
        self.assertGreater(self.orden.amount_total, base)
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        r = self.poner('domicilio', lugar_id=lugar.id)
        self.assertTrue(r['envio']['agregado'], r)
        self.assertEqual(self.lineas_de_envio().dcasa_envio_lugar_id, lugar)
        self.assertFalse(self.orden.carrier_id.dcasa_ferguson)
        r = self.poner('uno_express')
        self.assertEqual(self.orden.amount_total, base)
        if self.env['dcasa.za.caso']._za_metodo_retiro():
            self.assertEqual(self.poner('retiro')['orden']['precio_texto'], 'Sin envío')
        with self.assertRaises(UserError):
            self.poner('en_burro')

    def test_a_domicilio_con_un_toque_usa_su_ubicacion_de_hoy_o_dice_que_falta(self):
        r = self.poner('domicilio')
        self.assertEqual((r['orden']['opcion'], r['orden']['falta']), ('domicilio', 'envio'))
        self.assertFalse(self.lineas_de_envio())
        self.llega_ubicacion()
        self.assertTrue(self.poner('domicilio')['envio']['agregado'])

    def test_uno_express_nunca_dice_cero_y_no_se_cobra_hasta_ponerle_precio(self):
        base = self.orden.amount_total
        r = self.poner('uno_express')['orden']
        self.assertEqual((r['precio_texto'], r['falta']), ('Tarifa por confirmar', 'tarifa'))
        self.assertNotIn('$0.00', json.dumps(r, ensure_ascii=False))
        self.assertFalse(self.lineas_de_envio(), 'ni una línea en $0.00: el cliente la leería como envío gratis')
        self.assertIn(('Entrega', 'Uno Express (tarifa por confirmar, no va en el total)'), self.orden._dcasa_datos())
        Pago = self.env['dcasa.enlace.pago']
        self.assertTrue(any('Uno Express' in f for f in Pago._datos_que_faltan(self.orden)))
        self.za_ajustes.sudo().enlace_pago_vendedoras = True
        enlace = self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True)
        self.assertEqual((enlace['listo'], enlace['enlace'], enlace['enviado']), (False, None, False))
        # Ni con un enlace de antes: la página no deja pagar ni firmar, y abrir un pago falla.
        self.orden.write({'require_payment': True, 'require_signature': True})
        self.assertFalse(self.orden._has_to_be_paid() or self.orden._has_to_be_signed())
        with self.assertRaisesRegex(UserError, 'Uno Express'), self.env.cr.savepoint():
            self.pago(self.orden, 'draft')
        self.env.invalidate_all()
        for malo in (0, -5, 5000, 'gratis', True):
            with self.subTest(monto=malo), self.assertRaisesRegex(UserError, 'monto en dólares'):
                self.poner('uno_express', monto=malo)
        r = self.poner('uno_express', monto=12.5)['orden']
        self.assertFalse(r['falta'])
        self.assertGreaterEqual(self.orden.amount_total, base + 12.5)
        self.assertTrue(self.orden._has_to_be_paid())
        self.assertTrue(self.panel().enlace_de_pago(self.conv.id, self.orden.id)['listo'])
        # De Uno Express a domicilio: ese precio sale.
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        self.assertTrue(self.poner('domicilio', lugar_id=lugar.id)['envio']['agregado'])
        self.assertEqual(self.lineas_de_envio().dcasa_envio_lugar_id, lugar)

    def test_uno_express_no_sale_en_la_tienda_web_ni_tiene_precio_en_odoo(self):
        metodo = self.env['delivery.carrier']._dcasa_uno_express_metodo()
        self.assertEqual(len(metodo), 1)
        self.assertFalse(metodo.is_published)
        self.assertFalse(metodo.rate_shipment(self.orden)['success'])
        self.assertEqual(self.env['delivery.carrier']._dcasa_uno_express_crear(), metodo, 'una sola vez')

    def test_el_enlace_de_pago_avisa_la_zona_sin_tarifa_antes_de_salir(self):
        self.za_ajustes.sudo().enlace_pago_vendedoras = True
        lugar = self.sin_tarifa()
        r = self.poner('domicilio', lugar_id=lugar.id)
        self.assertFalse(r['envio']['agregado'])
        self.assertEqual(r['orden']['falta'], 'aparte')
        mensajes = self.Mensaje.search_count([('conversacion_id', '=', self.conv.id)])
        visto = self.panel().enlace_de_pago(self.conv.id, self.orden.id)
        self.assertTrue(any('se cotiza aparte' in a for a in visto['avisos']), visto['avisos'])
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True)
        self.assertIn('se cotiza aparte', r['confirmar'])
        self.assertFalse(r['enviado'])
        self.assertEqual(self.Mensaje.search_count([('conversacion_id', '=', self.conv.id)]), mensajes, 'no salió nada')
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True, confirmado=True)
        self.assertTrue(r['enviado'], r)

    def test_un_enlace_de_pago_viejo_no_cobra_sin_el_envio(self):
        """El enlace salió con el envío sumado; el cliente marca su casa en una zona sin tarifa y el envío sale solo:
        el MISMO enlace no puede cobrar menos hasta que una persona lo confirme."""
        self.panel(self.persona_za).envio_poner_ubicacion(self.conv.id, f'{CERCA[0]}, {CERCA[1]}')
        self.poner('domicilio', lugar_id=self.cliente.dcasa_ubic_lugar_id.id)
        self.za_ajustes.sudo().enlace_pago_vendedoras = True
        self.assertTrue(self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True)['enviado'])
        self.assertEqual(self.orden.state, 'draft')
        antes = self.orden.amount_total
        self.assertIsNone(self.envio()['ordenes'][0]['total_cambio'])
        _r, tarjeta = self.pedir(self.orden)
        self.sin_tarifa()
        tarjeta.enlace_id._confirmar(*CERCA, 'pin')
        self.orden.invalidate_recordset()
        self.assertLess(self.orden.amount_total, antes)
        self.orden.require_signature = True
        self.assertFalse(self.orden._has_to_be_paid() or self.orden._has_to_be_signed())
        self.orden.require_signature = False
        with self.assertRaisesRegex(UserError, 'costo del envío'), self.env.cr.savepoint():
            self.pago(self.orden, 'draft')
        self.env.invalidate_all()
        self.assertIn('No se puede pagar en línea', tarjeta.resultado)
        # «El total cambió», aunque la cotización nunca se mandó: el cliente tiene el del enlace.
        self.assertEqual(self.envio()['ordenes'][0]['total_cambio'],
                         {'antes_texto': dinero(antes), 'ahora_texto': dinero(self.orden.amount_total)})
        # Copiar el enlace tampoco lo destraba; confirmarlo, sí.
        visto = self.panel().enlace_de_pago(self.conv.id, self.orden.id)
        self.assertIsNone(visto['enlace'])
        self.assertTrue(self.envio()['ordenes'][0]['total_cambio'], 'mirar el enlace no es mandárselo')
        self.assertIn('se cotiza aparte', visto['confirmar'])
        with self.assertRaisesRegex(UserError, 'Una persona tiene que confirmarlo'):
            self.env['dcasa.enlace.pago']._url_de_pago(self.orden)
        r = self.panel().enlace_de_pago(self.conv.id, self.orden.id, enviar=True, confirmado=True)
        self.assertTrue(r['ya_estaba'], 'es el mismo enlace de hace un momento: vuelve a servir y no sale dos veces')
        self.assertTrue(self.orden._has_to_be_paid())
        self.assertIsNone(self.envio()['ordenes'][0]['total_cambio'], 'el cliente ya tiene el total de ahora')
        self.assertTrue(self.panel().enlace_de_pago(self.conv.id, self.orden.id)['enlace'], 'ya se puede copiar')

    def test_con_el_precio_puesto_o_en_otra_entrega_el_enlace_vuelve_a_servir(self):
        lugar = self.sin_tarifa()
        self.poner('domicilio', lugar_id=lugar.id)
        self.orden.require_payment = True
        self.assertFalse(self.orden._has_to_be_paid())
        self.poner('ferguson')
        self.assertTrue(self.orden._has_to_be_paid())
        self.poner('domicilio', lugar_id=lugar.id)
        self.assertFalse(self.orden._has_to_be_paid(), 'otra vez a la zona sin tarifa: se confirma otra vez')
        self.orden.set_delivery_line(self.env['sale.order'].sudo()._dcasa_envio_transportista(), 35.0)
        self.assertTrue(self.orden._has_to_be_paid(), 'una persona le puso el precio')

    def test_uno_express_sin_precio_no_se_confirma(self):
        self.assertFalse(self.za_ajustes.envio_obligatorio_ventas)
        self.poner('uno_express')
        with self.assertRaisesRegex(UserError, 'Uno Express'):
            self.orden.with_user(self.vendedora).action_confirm()
        self.assertEqual(self.orden.state, 'draft')
        self.poner('uno_express', monto=12.5)
        self.orden.with_user(self.vendedora).action_confirm()
        self.assertEqual(self.orden.state, 'sale')

    def test_uno_express_sin_precio_ya_pagado_si_se_confirma(self):
        pagada = self.cotizacion()
        self.pago(pagada, 'done')
        pagada.sudo().carrier_id = self.env['delivery.carrier']._dcasa_uno_express_metodo()
        self.assertTrue(pagada._dcasa_uno_express_por_confirmar())
        pagada.action_confirm()
        self.assertEqual(pagada.state, 'sale')

    def test_sin_decidir_el_enlace_de_pago_sigue_preguntando(self):
        if not self.env['dcasa.za.caso']._za_metodo_retiro():
            self.skipTest('sin un método de retiro (dcasa_barras) no hay pregunta')
        self.za_ajustes.sudo().enlace_pago_vendedoras = True
        self.assertTrue(self.panel().enlace_de_pago(self.conv.id, self.orden.id)['falta_entrega'])

    def test_a_la_misma_casa_de_la_compra_anterior(self):
        self.assertIsNone(self.envio()['casa'])
        self.cliente.sudo()._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Casa 12', confirmada=True)
        anterior = self.cotizacion()
        self.assertTrue(self.poner('domicilio', orden=anterior)['envio']['agregado'])
        anterior.action_confirm()
        self.cliente.sudo().dcasa_ubic_fecha = fields.Datetime.now() - timedelta(days=40)
        casa = self.envio()['casa']
        self.assertIn('La Chorrera', casa['zona'])
        self.assertEqual(casa['referencia'], 'Casa 12')
        # «A domicilio» solo no la usa sin preguntar; «Sí, a la misma», sí.
        self.assertEqual(self.poner('domicilio')['orden']['falta'], 'envio')
        r = self.poner('domicilio', misma_casa=True)
        self.assertTrue(r['envio']['agregado'], r)
        self.assertEqual(self.orden.partner_shipping_id, self.cliente)
        self.assertFalse(r['orden']['falta'])

    def test_misma_casa_sin_compra_anterior_no_inventa(self):
        with self.assertRaisesRegex(UserError, 'ya no tiene una casa'):
            self.poner('domicilio', misma_casa=True)

    def test_el_envio_que_puso_una_persona_no_se_pisa(self):
        self.orden.sudo().set_delivery_line(self.env['sale.order']._dcasa_envio_transportista(), 33.0)
        self.lineas_de_envio().sudo().dcasa_envio_lugar_id = False
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        r = self.poner('domicilio', lugar_id=lugar.id)
        self.assertFalse(r['envio']['agregado'])
        self.assertIn('lo puso una persona', r['mensaje'])
        self.assertEqual(self.lineas_de_envio().price_unit, 33.0)

    def test_pegar_un_enlace_y_calcular(self):
        with self.assertRaisesRegex(UserError, 'Todavía no tenemos'):
            self.panel().envio_precio(self.conv.id)
        r = self.panel().envio_poner_ubicacion(self.conv.id, f'https://www.google.com/maps/@{CERCA[0]},{CERCA[1]},17z')
        self.assertEqual(r['ubicacion']['estado'], 'recibida')
        precio = self.panel().envio_precio(self.conv.id)
        self.assertTrue(precio['con_precio'])
        self.assertEqual(precio, {**precio, **self.env['dcasa.envio.reglas']._cifras(precio['lugar_id'])})
        r = self.poner('domicilio', con_ubicacion=True)
        self.assertTrue(r['envio']['agregado'])
