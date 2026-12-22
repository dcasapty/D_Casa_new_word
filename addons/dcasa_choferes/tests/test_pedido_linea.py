"""La línea del pedido arriba del chat: dice lo mismo que «Mis pedidos», un botón como mucho y quién puede tocarlo, en
la Zona y en Conversaciones (2026-12-22)."""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_choferes.motor import mis_pedidos as motor
from odoo.addons.dcasa_zona_ataque.models import linea_reglas as reglas
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from .test_mis_pedidos import MisPedidosComun


@tagged('post_install', '-at_install')
class TestLosTresCirculos(TransactionCase):

    def test_cada_paso_de_mis_pedidos_tiene_su_dibujo(self):
        self.assertEqual(set(motor.PASOS) - set(reglas.PASOS), set())
        for paso, (_n, _quien, problema, *_resto) in motor.PASOS.items():
            with self.subTest(paso):
                estados = [estado for _cual, estado, _texto in reglas.circulos(paso, 'pagada', 'Carlos Pérez')]
                self.assertEqual(reglas.MAL in estados, problema or paso == 'volvio')

    def test_sin_pagar_completo_el_pago_nunca_sale_hecho(self):
        for paso in reglas.PASOS:
            for pago in ('', 'abono'):
                with self.subTest(paso, pago=pago):
                    cual, estado, _texto = reglas.circulos(paso, pago)[0]
                    if paso != 'cerrado':
                        self.assertEqual(cual, 'pago')
                        self.assertNotEqual(estado, reglas.HECHO)
        self.assertEqual(reglas.circulos('pago', 'abono')[0][2], 'Falta completarlo')
        self.assertEqual(reglas.circulos('con_chofer', 'pagada', 'Luis Inventado')[2],
                         ('chofer', reglas.AHORA, 'Lo tiene Luis'))


@tagged('post_install', '-at_install')
class TestPedidoLinea(MisPedidosComun):

    def chat_de(self, cliente):
        return self.mensaje_con_foto(cliente, sensible=False).conversacion_id

    def en_la_zona(self, pedido, usuario=None):
        caso = pedido.sudo().dcasa_za_caso_id
        self.env.flush_all()
        return self.Caso.with_user(usuario or self.zona).za_como_se_entrega(caso.id)['pedidos']

    def en_el_chat(self, chat, usuario=None):
        self.env.flush_all()
        return self.env['dcasa.conversacion'].with_user(usuario or self.zona).ficha(chat.id)['envio'].get('pedidos')

    def el(self, pedidos, orden):
        [pedido] = [p for p in pedidos if p['id'] == orden.id]
        return pedido

    def encender(self, valor=True):
        self.env['dcasa.za.ajustes'].obtener().sudo().caja_conversaciones = valor

    def test_dice_lo_mismo_que_mis_pedidos(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        self.comprobante(orden, 'rechazado')
        for pedido in (self.de_la_zona(self.pedido_envio), self.de_la_zona(self.pedido_sin), orden):
            with self.subTest(pedido.name):
                [linea] = [p['linea'] for p in self.en_la_zona(pedido) if p['id'] == pedido.id]
                cuadro = self.cuadro(pedido)
                self.assertEqual(linea['paso'], cuadro['paso'])
                self.assertEqual(linea['motivo'], cuadro['motivo'])

    def test_una_cotizacion_sola_falta_el_pago(self):
        orden = self.de_la_zona(self.cotizacion(self.cliente_retiro))
        pedido = self.el(self.en_la_zona(orden), orden)
        self.assertEqual((pedido['numero'], pedido['linea']['paso'], pedido['linea']['accion']),
                         (orden.name, 'pago', None))
        self.assertEqual([p['estado'] for p in pedido['linea']['pasos']], ['ahora', 'espera', 'espera'])
        self.assertEqual(pedido['linea']['pasos'][2]['nombre'], 'Retiro')

    def test_un_abono_no_es_pagado_ni_en_el_detalle(self):
        abono = self.de_la_zona(self.venta(self.cliente_flete, [(self.mesa, 1)], self.metodo_envio, pago=0.6)[0])
        pedido = self.el(self.en_la_zona(abono), abono)
        self.assertEqual((pedido['linea']['pago'], pedido['linea']['pasos'][0]['estado']), ('abono', 'ahora'))
        franja = self.Caso.with_user(self.zona).za_franja_pedido(abono.sudo().dcasa_za_caso_id.id, abono.id)
        self.assertEqual(franja['pago']['estado'], 'falta')
        self.assertEqual(franja['bodega']['estado'], 'espera')

    def test_mandar_al_chofer_desde_la_linea_de_la_zona(self):
        pedido = self.de_la_zona(self.pedido_envio)
        [linea] = [p['linea'] for p in self.en_la_zona(pedido)]
        self.assertEqual(linea['accion'], {'clave': 'chofer', 'texto': 'Mandar al chofer'})
        caso = pedido.sudo().dcasa_za_caso_id
        Caso = self.Caso.with_user(self.zona)
        with self.assertRaisesRegex(UserError, 'cambió'):
            Caso.za_pedido_accion(caso.id, pedido.id, 'reofrecer')
        self.assertIn('Listo', Caso.za_pedido_accion(caso.id, pedido.id, 'chofer')['mensaje'])
        self.assertIsNone(self.en_la_zona(pedido)[0]['linea']['accion'])
        for usuario in (self.vend, self.agente, self.bodeguero):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_pedido_accion(caso.id, pedido.id, 'chofer')

    def test_en_conversaciones_el_chofer_va_con_el_interruptor(self):
        pedido = self.vendio(self.pedido_envio, self.zona)
        chat = self.chat_de(self.cliente_envio)
        [linea] = [p['linea'] for p in self.en_el_chat(chat)]
        self.assertEqual((linea['paso'], linea['accion']), ('por_mandar', None), 'apagado: se ve el paso, sin botón')
        Chat = self.env['dcasa.conversacion'].with_user(self.zona)
        with self.assertRaises(UserError):
            Chat.pedido_accion(chat.id, pedido.id, 'chofer')
        self.encender()
        self.assertEqual(self.en_el_chat(chat)[0]['linea']['accion']['clave'], 'chofer')
        for usuario in (self.vend, self.agente):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.env['dcasa.conversacion'].with_user(usuario).pedido_accion(chat.id, pedido.id, 'chofer')
        Chat.pedido_accion(chat.id, pedido.id, 'chofer')
        self.assertIn(self.en_el_chat(chat)[0]['linea']['paso'], ('esperando_chofer', 'con_chofer'))
        with self.assertRaises(UserError):
            Chat.pedido_accion(chat.id, self.pedido_flete.id, 'chofer')       # la venta de otro cliente

    def test_pedir_otra_foto_en_conversaciones(self):
        orden = self.vendio(self.cotizacion(self.cliente_retiro), self.zona)
        foto = self.mensaje_con_foto(self.cliente_retiro, ts=fields.Datetime.now() - timedelta(minutes=30))
        self.comprobante(orden, 'rechazado').write({'caso_id': False, 'mensaje_id': foto.id})
        chat = foto.conversacion_id
        linea = self.el(self.en_el_chat(chat), orden)['linea']
        self.assertEqual((linea['motivo'], linea['accion']['clave']), ('Caja lo rechazó: no se lee', 'otra_foto'))
        mandados = []

        def enviar_respuesta(modelo_, conversacion_id, texto=None, **kw):
            mandados.append((conversacion_id, kw.get('tomar_de')))
            return {'enviado': True, 'programado': False}
        with patch.object(type(self.env['dcasa.conversacion']), 'enviar_respuesta', enviar_respuesta):
            self.env['dcasa.conversacion'].with_user(self.zona).pedido_accion(
                chat.id, orden.id, 'otra_foto', {'texto': '¿Me mandas otra?'}, tomar_de=7)
        self.assertEqual(mandados, [(chat.id, 7)])
        self.assertEqual(self.el(self.en_el_chat(chat), orden)['linea']['paso'], 'foto_pedida')

    def test_una_venta_confirmada_sin_entrega_pasa_a_retiro(self):
        pedido = self.vendio(self.pedido_sin, self.zona)
        chat = self.chat_de(self.cliente_sin)
        self.assertEqual(self.en_el_chat(chat)[0]['linea']['accion'],
                         {'clave': 'entrega', 'texto': 'Retira en la tienda'})
        self.env['dcasa.conversacion'].with_user(self.zona).pedido_accion(chat.id, pedido.id, 'entrega')
        self.assertTrue(pedido.carrier_id.dcasa_es_retiro)

    def test_con_un_pago_en_linea_en_curso_la_entrega_no_se_cambia(self):
        """Va a domicilio con su envío cobrado y le falta el punto; el cliente está pagando en línea. «Elegir
        entrega» no le quita el envío (bajaría el total a mitad del pago), ni en «Mis pedidos» ni en el chat."""
        cliente = self.pedido_envio.partner_id.create({'name': 'Cliente Pagando', 'phone': '6000-0931'})
        orden = self.de_la_zona(self.cotizacion(cliente, metodo=False))
        orden.sudo().set_delivery_line(self.env['sale.order'].sudo()._dcasa_envio_transportista(), 25.0)
        orden.sudo().dcasa_za_a_domicilio = True
        self.mensaje_con_foto(cliente, ts=fields.Datetime.now() + timedelta(minutes=1))
        proveedor = self.env['payment.provider'].sudo().with_context(active_test=False).search([], limit=1)
        metodo = self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1)
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': cliente.id, 'reference': 'MP-PAGANDO',
            'state': 'pending', 'sale_order_ids': [(6, 0, orden.ids)]})
        antes = orden.amount_total
        caso, chat = orden.sudo().dcasa_za_caso_id, self.env['dcasa.conversacion'].sudo().search(
            [('partner_id', '=', cliente.id)], limit=1)
        for nombre, tocar in (
                ('Mis pedidos', lambda: self.Mis.with_user(self.zona).accion(orden.id, 'entrega')),
                ('la Zona', lambda: self.Caso.with_user(self.zona).za_pedido_accion(caso.id, orden.id, 'entrega')),
                ('Conversaciones', lambda: self.env['dcasa.conversacion'].with_user(self.zona).pedido_accion(
                    chat.id, orden.id, 'entrega'))):
            with self.subTest(nombre), self.assertRaises(UserError):
                tocar()
        with self.assertRaisesRegex(UserError, 'pago en curso'):
            self.Mis.sudo()._accion_entrega(orden.sudo(), {'caso': caso.browse()}, self.zona, {})
        orden.sudo().action_confirm()
        with self.assertRaisesRegex(UserError, 'pago en curso'):
            self.Caso.with_user(self.zona)._za_poner_retiro_en_la_venta(orden.sudo(), self.zona)
        orden.invalidate_recordset()
        self.assertEqual(orden.amount_total, antes)

    def test_lo_terminado_sale_unos_dias_y_solo_si_no_hay_nada_vivo(self):
        pedido = self.vendio(self.pedido_retiro, self.zona)
        self.validar(self.entrega_retiro)
        chat = self.chat_de(self.cliente_retiro)
        self.assertEqual([p['linea']['paso'] for p in self.en_el_chat(chat)], ['entregado'])
        nueva = self.vendio(self.cotizacion(self.cliente_retiro), self.zona)
        self.assertEqual([p['id'] for p in self.en_el_chat(chat)], [nueva.id])
        nueva.action_cancel()
        self.entrega_retiro.date_done = fields.Datetime.now() - timedelta(days=30)
        self.assertEqual(self.en_el_chat(chat), [])
        self.assertEqual(pedido.state, 'sale')

    def test_una_vendedora_no_ve_nada_nuevo(self):
        self.vendio(self.pedido_envio, self.vend)
        chat = self.chat_de(self.cliente_envio)
        chat.sudo().asignada_a = self.vend
        self.encender()
        self.assertIsNone(self.en_el_chat(chat, self.vend), 'sin «Envío en el chat» no hay línea')
        self.assertEqual(self.env['dcasa.conversacion'].with_user(self.vend).ficha(chat.id)['caja'], {'activa': False})
        self.env['dcasa.za.ajustes'].obtener().sudo().envio_vendedoras = True
        self.assertEqual(self.en_el_chat(chat, self.vend), [], 'con él, solo sus cotizaciones abiertas')

    def test_solo_gerencia_y_administradores_lo_encienden(self):
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.assertFalse(ajustes.caja_conversaciones, 'apagado de fábrica')
        jefe_agente = new_test_user(self.env, login='jefe_agente_linea', name='Agente Con Gerencia', groups=(
            'base.group_user,dcasa_base.group_gerencia,dcasa_zona_ataque.group_za_agente'))
        for usuario in (self.zona, self.vend, self.agente, jefe_agente):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                ajustes.with_user(usuario).write({'caja_conversaciones': True})
        ajustes.with_user(self.ger).write({'caja_conversaciones': True})
        self.assertTrue(ajustes.caja_conversaciones)
