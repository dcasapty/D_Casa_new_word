"""Avisos al instante por Telegram a la gente de la Zona (pedido de la dueña, 2026-12-17): venta web nueva (con
Ferguson marcado), entró un pago y contestó un cliente de la Zona. Una vez por cosa, con su interruptor, y sin hacer
fallar nunca lo que los dispara."""
import itertools
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.addons.dcasa_zona_ataque.models.avisos_al_instante_chat import es_urgente, ultimos_cuatro
from odoo.addons.website_dcasa.models.pago_web import SaleOrderPagoWeb
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import AHORA
from .comun_agentes_za import AgenteZaCase

LOGGER_WEB = 'odoo.addons.dcasa_zona_ataque.models.avisos_al_instante'
CONTADOR = itertools.count(1)


@tagged('post_install', '-at_install')
class TestAvisosWebAlInstante(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.cliente = cls.env['res.partner'].create({'name': 'Cliente aviso web', 'phone': '+507 6000-0909'})
        cls.cama = cls.env['product.product'].create({
            'name': 'Cama Aviso Queen', 'type': 'consu', 'list_price': 300.0, 'invoice_policy': 'order',
            'taxes_id': [Command.clear()]})
        cls.mesa = cls.env['product.product'].create({
            'name': 'Mesa Aviso', 'type': 'consu', 'list_price': 50.0, 'invoice_policy': 'order',
            'taxes_id': [Command.clear()]})
        cls.caja = new_test_user(cls.env, login='caja_aviso_instante', groups='base.group_user,dcasa_base.group_caja')
        cls.persona = new_test_user(cls.env, login='persona_aviso_instante', name='Hillary Aviso',
                                    groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.agente = new_test_user(cls.env, login='agente_aviso_instante',
                                   groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        cls.za = cls.env['dcasa.za.ajustes'].obtener()
        cls.proveedor = cls.env.ref('payment.payment_provider_transfer', raise_if_not_found=False) \
            or cls.env['payment.provider'].search([('code', '=', 'custom'), ('custom_mode', '=', 'wire_transfer')],
                                                  limit=1)

    def setUp(self):
        super().setUp()
        self.mandados = []   # [(usuarios, texto)] de cada Telegram que saldría después del commit

        def telegram_despues(_orden, usuarios, texto):
            self.mandados.append((usuarios, texto))
            return len(usuarios)
        parche = patch.object(SaleOrderPagoWeb, '_dcasa_telegram_despues', telegram_despues)
        parche.start()
        self.addCleanup(parche.stop)

    # -- ayudas -----------------------------------------------------------------------------------------------

    def pedido(self, web=True, confirmar=True, lineas=None):
        orden = self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': self.website.id if web else False,
            'order_line': lineas or [Command.create({'product_id': self.cama.id, 'product_uom_qty': 1}),
                                     Command.create({'product_id': self.mesa.id, 'product_uom_qty': 2})]})
        if confirmar:
            orden.action_confirm()
        return orden

    def transaccion(self, orden, hecha=True):
        metodo = self.proveedor.payment_method_ids[:1] or self.env['payment.method'].search([], limit=1)
        tx = self.env['payment.transaction'].create({
            'provider_id': self.proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': self.cliente.id,
            'reference': f'PRUEBA-AVISO-{orden.id}-{next(CONTADOR)}', 'sale_order_ids': [Command.set(orden.ids)]})
        if hecha:
            tx._set_done()
        return tx

    def nombre_cama(self):
        return self.cama.with_context(display_default_code=False).display_name

    def a_la_zona(self, contiene=''):
        return [texto for usuarios, texto in self.mandados if self.persona in usuarios and contiene in texto]

    # -- venta web nueva --------------------------------------------------------------------------------------

    def test_venta_web_sin_pago_un_solo_mensaje_a_la_zona(self):
        orden = self.pedido()
        textos = self.a_la_zona()
        self.assertEqual(len(textos), 1, 'a la Zona le llega UN solo mensaje: la venta y el «sin pago» juntos')
        texto = textos[0]
        self.assertIn(f'🛒 Venta web nueva · {orden.name} · $400.00 · {self.nombre_cama()} (+1 más).', texto)
        self.assertIn('Todavía no hay pago', texto)
        self.assertIn('Entrega:', texto)
        self.assertNotIn('Ferguson', texto)
        # Caja sigue recibiendo su aviso de «Web: pago pendiente» como siempre.
        self.assertTrue(any(self.caja in usuarios and 'Web: pago pendiente' in texto
                            for usuarios, texto in self.mandados))
        self.assertFalse(any(self.agente in usuarios for usuarios, _texto in self.mandados), 'nunca a un agente')
        self.assertTrue(orden.dcasa_aviso_zona_venta_en)
        # Una sola vez por pedido.
        self.assertEqual(orden._za_avisar_venta_nueva(), 0)
        self.assertEqual(len(self.a_la_zona()), 1)

    def test_venta_ya_pagada_lleva_el_pago_y_no_se_repite(self):
        orden = self.pedido(confirmar=False)
        tx = self.transaccion(orden)
        self.assertFalse(self.a_la_zona(), 'sin confirmar todavía: el pago va dentro del aviso de la venta')
        orden.action_confirm()
        textos = self.a_la_zona()
        self.assertEqual(len(textos), 1)
        self.assertIn('✅ Ya pagada · $400.00 · transferencia', textos[0])
        self.assertNotIn('Todavía', textos[0])
        self.assertTrue(tx.dcasa_aviso_zona_pago_en)
        self.assertEqual(tx._za_avisar_pagos(False), 0, 'el pago ya iba en el aviso de la venta')
        self.assertEqual(len(self.a_la_zona()), 1)

    def test_ferguson_se_marca(self):
        with patch.object(type(self.env['sale.order']), '_dcasa_coordinar_con_transportista', return_value=True):
            self.pedido()
        self.assertIn('⚠️ Retiro en sucursal Ferguson, confírmale la sucursal.', self.a_la_zona()[0])
        # De respaldo: la línea del flete a Ferguson también lo delata.
        flete = self.env['product.product'].create({'name': 'Flete', 'type': 'service', 'list_price': 5.0,
                                                    'taxes_id': [Command.clear()]})
        self.pedido(lineas=[Command.create({'product_id': self.cama.id, 'product_uom_qty': 1}),
                            Command.create({'product_id': flete.id, 'product_uom_qty': 1,
                                            'name': 'Flete de la tienda a Ferguson (lo retiras en su sucursal)'})])
        self.assertIn('⚠️ Retiro en sucursal Ferguson', self.a_la_zona()[1])
        self.assertIn(f'{self.nombre_cama()} (+1 más)', self.a_la_zona()[1])

    def test_una_venta_que_no_es_web_no_avisa(self):
        self.pedido(web=False)
        self.assertFalse(self.a_la_zona())

    def test_interruptor_de_la_venta(self):
        self.za.aviso_venta_web = False
        orden = self.pedido()
        self.assertFalse(self.a_la_zona('Venta web nueva'))
        self.assertFalse(orden.dcasa_aviso_zona_venta_en)
        # Sin el aviso de la venta, el de «Web: pago pendiente» le vuelve a llegar a la Zona como antes.
        self.assertTrue(self.a_la_zona('Web: pago pendiente'))

    def test_un_error_del_aviso_no_frena_la_venta(self):
        with patch.object(type(self.env['sale.order']), '_za_texto_venta_nueva', side_effect=ValueError('prueba')), \
                self.assertLogs(LOGGER_WEB, level='WARNING'):
            orden = self.pedido()
        self.assertEqual(orden.state, 'sale')
        self.assertFalse(self.a_la_zona('Venta web nueva'))

    # -- entró un pago ----------------------------------------------------------------------------------------

    def test_pago_de_una_venta_ya_confirmada_una_vez(self):
        orden = self.pedido()
        self.mandados.clear()
        tx = self.transaccion(orden)
        textos = self.a_la_zona()
        self.assertEqual(textos, [f'💰 Entró un pago · {orden.name} · $400.00 · transferencia.\n'
                                  f'Cliente: {self.cliente.display_name}.'])
        self.assertEqual(tx._za_avisar_pagos(False), 0)
        self.assertEqual(len(self.a_la_zona()), 1)

    def test_interruptor_del_pago(self):
        self.za.aviso_pago_web = False
        orden = self.pedido()
        self.mandados.clear()
        self.transaccion(orden)
        self.assertFalse(self.a_la_zona())

    def test_un_error_del_aviso_no_frena_el_pago(self):
        orden = self.pedido()
        with patch.object(type(self.env['sale.order']), '_za_avisar_pago', side_effect=ValueError('prueba')), \
                self.assertLogs(LOGGER_WEB, level='WARNING'):
            tx = self.transaccion(orden)
        self.assertEqual(tx.state, 'done')

    def test_comprobante_por_validar(self):
        orden = self.pedido()
        self.mandados.clear()
        caso = self.env['dcasa.za.caso'].sudo().create({
            'partner_id': self.cliente.id, 'motivo_ingreso': R.MOTIVOS_DE_INGRESO[0][0]})
        self.env['dcasa.za.comprobante'].sudo().create({
            'caso_id': caso.id, 'orden_id': orden.id, 'monto_esperado': orden.amount_total, 'forma': 'yappy'})
        textos = self.a_la_zona()
        self.assertEqual(len(textos), 1)
        self.assertIn(f'💰 Entró un pago · {orden.name} · $400.00 · comprobante por validar', textos[0])

    def test_factura_pagada_en_caja(self):
        orden = self.pedido()
        self.mandados.clear()
        factura = orden._create_invoices()
        factura.action_post()
        banco = self.env['account.journal'].search([('type', '=', 'bank')], limit=1)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({'journal_id': banco.id})._create_payments()
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        textos = self.a_la_zona('Entró un pago')
        self.assertEqual(len(textos), 1)
        self.assertIn(f'{orden.name} · $400.00 · pago registrado en Caja', textos[0])
        self.assertTrue(factura.dcasa_aviso_zona_pago_en)
        self.assertEqual(factura._za_avisar_factura_pagada(), 0)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAvisoClienteContesto(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.enviados = self.telegram(self.persona, self.persona2)
        self.partner, self.oficial, self.lead, self.caso, self.chat = self.caso_con_chat('Marta Zona', '61008001')
        self.caso.sudo().aviso_contesto_en = False
        self.enviados.clear()

    def nuestro(self, conv, minutos, autor='vendedora'):
        """Un mensaje nuestro (o de Juan, con ``autor='bot'``) en ese chat, ``minutos`` después de ahora."""
        return self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': f'aviso.{conv.id}.{next(CONTADOR)}.{autor}',
            'direccion': 'saliente',
            'autor': autor, 'tipo': 'mensaje', 'texto': 'Hola, ¿seguimos?', 'estado_envio': 'enviado',
            'ts': (fields.Datetime.now() + timedelta(minutes=minutos)).replace(microsecond=0)})

    def nuevos(self):
        return [texto for _chat, texto in self.enviados if 'Contestó' in texto]

    def a(self, usuario, solo_nuevos=True):
        chats = set(self.env['brian.telegram.enlace'].sudo().with_context(active_test=False).search(
            [('user_id', '=', usuario.id)]).mapped('chat_id'))
        return [texto for chat_id, texto in self.enviados
                if chat_id in chats and (not solo_nuevos or 'Contestó' in texto)]

    def test_contesto_despues_de_nosotros_avisa_a_su_persona(self):
        self.nuestro(self.chat, 5)
        self.del_cliente(self.chat, 'Sí, la quiero en gris', minutos=6)
        textos = self.a(self.persona)
        self.assertEqual(len(textos), 1)
        self.assertIn(f'💬 Contestó Marta Zona (****8001) · conv. {self.chat.id} · caso {self.caso.id}: '
                      f'"Sí, la quiero en gris"', textos[0])
        self.assertNotIn('URGENTE', textos[0])
        self.assertNotIn('61008001', textos[0])
        self.assertEqual(len(self.a(self.persona, solo_nuevos=False)), 1,
                         'el «te contestó» de siempre no sale además por el mismo mensaje')
        self.assertFalse(self.a(self.persona2), 'solo a la persona del caso')
        # Otro mensaje seguido del cliente: el anterior ya es suyo, no avisa (sale solo el «te contestó» de siempre).
        self.del_cliente(self.chat, '¿Me escuchas?', minutos=7)
        self.assertEqual(len(self.nuevos()), 1)
        self.assertEqual(len(self.a(self.persona, solo_nuevos=False)), 2)

    def test_como_mucho_uno_cada_15_minutos_y_otro_si_vuelve_a_contestar(self):
        self.nuestro(self.chat, 5)
        self.del_cliente(self.chat, 'Hola', minutos=6)
        self.assertEqual(len(self.nuevos()), 1)
        with freeze_time(fields.Datetime.now() + timedelta(minutes=10)):
            self.nuestro(self.chat, 0)
            self.del_cliente(self.chat, 'Ok', minutos=1)
        self.assertEqual(len(self.nuevos()), 1, 'dentro de los 15 minutos no se repite')
        with freeze_time(fields.Datetime.now() + timedelta(minutes=30)):
            self.nuestro(self.chat, 0)
            self.del_cliente(self.chat, 'Listo, mándame la cotización', minutos=1)
        self.assertEqual(len(self.nuevos()), 2, 'pasados los 15 minutos y tras nuestra respuesta, otro aviso')

    def test_si_el_anterior_es_de_juan_no_avisa(self):
        self.nuestro(self.chat, 5, autor='bot')
        self.del_cliente(self.chat, 'Gracias', minutos=6)
        self.assertFalse(self.nuevos())

    def test_urgente(self):
        self.nuestro(self.chat, 5)
        self.del_cliente(self.chat, 'Ya pagué por Yappy, ¿cuándo llega?', minutos=6)
        self.assertTrue(self.a(self.persona)[0].startswith('🔴 URGENTE · 💬 Contestó Marta Zona'))

    def test_en_el_chat_oficial_tras_una_plantilla(self):
        self.nuestro(self.oficial, 5)
        self.del_cliente(self.oficial, 'Hola, sí sigo interesada', minutos=6)
        textos = self.a(self.persona)
        self.assertEqual(len(textos), 1)
        self.assertIn(f'conv. {self.oficial.id} · caso {self.caso.id}', textos[0])

    def test_sin_persona_activa_va_a_toda_la_zona(self):
        self.persona.sudo().active = False
        self.nuestro(self.chat, 5)
        self.del_cliente(self.chat, 'Hola', minutos=6)
        self.assertEqual(len(self.a(self.persona2)), 1)

    def test_interruptor(self):
        self.za.aviso_cliente_contesto = False
        self.nuestro(self.chat, 5)
        self.del_cliente(self.chat, 'Hola', minutos=6)
        self.assertFalse(self.nuevos())

    def test_un_error_no_frena_el_mensaje(self):
        self.nuestro(self.chat, 5)
        with patch.object(type(self.Mensaje), '_za_texto_contesto', side_effect=ValueError('prueba')), \
                self.assertLogs(LOGGER_WEB, level='WARNING'):
            _conv, mensaje, creado = self.del_cliente(self.chat, 'Hola', minutos=6)
        self.assertTrue(creado and mensaje.exists())
        self.assertFalse(self.nuevos())

    def test_palabras_y_celular(self):
        for texto in ('Ya transferí', 'mandé el comprobante', 'cuando llega?', 'nadie me contesta', 'una queja',
                      'la entrega', 'PAGO'):
            self.assertTrue(es_urgente(texto), texto)
        for texto in ('Hola', 'me gusta la cama', 'pagina', ''):
            self.assertFalse(es_urgente(texto), texto)
        self.assertEqual(ultimos_cuatro('+507 6100-8001'), '****8001')
        self.assertEqual(ultimos_cuatro('', None, '12'), '')
