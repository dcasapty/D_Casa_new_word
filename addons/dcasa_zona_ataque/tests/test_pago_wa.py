"""Validar pagos por WhatsApp (docs/WHATSAPP_INTERNO.md): el dinero, los repetidos, quién contesta y a qué pregunta.
Los números son inventados (6000-00xx)."""
import itertools
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time
from psycopg2.errors import SerializationFailure

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import AHORA
from .test_comprobante import ComprobanteCase
from .test_envio_ubicacion import CERCA, EntregaCase

JORGE, SUPLENTE = '50760000001', '50760000002'
_numero = itertools.count(1)
VENTANA = 'odoo.addons.dcasa_zona_ataque.models.pago_wa'


class PagoWaCase(ComprobanteCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.jorge = new_test_user(cls.env, login='za_jorge', name='Validador Uno',
                                  groups='base.group_user,dcasa_base.group_gerencia,base.group_system')
        cls.suplente = new_test_user(cls.env, login='za_suplente', name='Suplente Dos',
                                     groups='base.group_user,dcasa_base.group_caja')
        Interno = cls.env['dcasa.wa.interno']
        cls.fila = Interno.create({'usuario_id': cls.jorge.id, 'celular': '6000-0001', 'valida_pagos': True,
                                   'orden': 1})
        cls.fila2 = Interno.create({'usuario_id': cls.suplente.id, 'celular': '6000-0002', 'orden': 2})
        cls.Pregunta = cls.env['dcasa.za.pago.pregunta']
        cls.Cola = cls.env['dcasa.wa.interno.mensaje']
        cls.reloj_ahora = fields.Datetime.to_datetime(AHORA)

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()
        self.worker.side_effect = None
        self.reloj = freeze_time(AHORA)
        self.congelado = self.reloj.start()
        self.addCleanup(self.reloj.stop)
        self.encender()

    def encender(self):
        self.ajustes.qr_interno_activo = True
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_wa_activo': True, 'pagos_diario_yappy_id': self.diario.id, 'pagos_diario_otra_id': self.diario.id})

    def pasa(self, **kw):
        self.congelado.tick(timedelta(**kw))

    def vuelta(self):
        """Lo que hacen los dos crons."""
        self.Pregunta._cron_pagos()
        self.Cola._cron_enviar()

    def comprobante(self, facturada=True, forma='yappy', nombre='Marta Cierre', celular='61010001'):
        caso, orden, factura, mensaje = self.preparar(facturada=facturada, nombre=nombre, celular=celular)
        return self.a_caja(caso, mensaje, orden, forma), orden, factura

    def preguntado(self, **kw):
        datos = self.comprobante(**kw)
        self.vuelta()
        self.pasa(seconds=30)
        return datos

    def contesta(self, texto, numero=JORGE, **extra):
        resultado = self.env['dcasa.wa.interno']._recibir({
            'id_externo': numero, 'id_mensaje': f'wa.p.{next(_numero)}', 'texto': texto, 'tipo': 'texto',
            'propio': False, 'reenviado': False, 'ts': fields.Datetime.now().replace(microsecond=0), **extra})
        self.vuelta()
        return resultado.get('accion')

    def dichos(self, usuario=None):
        """Lo que se le dijo a esa persona, en orden."""
        return self.Cola.search([('usuario_id', '=', (usuario or self.jorge).id), ('direccion', '=', 'saliente'),
                                 ('estado', '!=', 'cancelado')], order='id').mapped('texto')

    def viva(self, usuario=None):
        return self.Pregunta.search([('usuario_id', '=', (usuario or self.jorge).id), ('estado', '!=', 'cerrada')])

    def assertSinPago(self, comprobante, orden):
        comprobante.invalidate_recordset()
        self.assertEqual(comprobante.estado, 'pendiente')
        self.assertFalse(comprobante.pago_id)
        self.assertFalse(orden.invoice_ids.filtered(lambda f: f.payment_state in ('paid', 'in_payment', 'partial')))


@tagged('post_install', '-at_install')
class TestPreguntaYRespuesta(PagoWaCase):

    def test_le_llega_con_todo_y_un_uno_registra_el_pago(self):
        comprobante, orden, factura = self.preguntado()
        texto = self.dichos()[0]
        for dato in ('Marta Cierre', orden.name, f'${factura.amount_total:,.2f}', 'Yappy', 'Responde 1'):
            self.assertIn(dato, texto)
        cuerpo = [c.kwargs['json'] for c in self.worker.call_args_list][-1]
        self.assertEqual([a['tipo'] for a in cuerpo['adjuntos']], ['imagen'])
        self.assertEqual(self.contesta('1'), 'validado')
        self.assertEqual((comprobante.estado, comprobante.resuelto_por, comprobante.resuelto_canal),
                         ('validado', self.jorge, 'whatsapp'))
        self.assertEqual((comprobante.monto_pagado, comprobante.pago_id.amount), (factura.amount_total,) * 2)
        self.assertEqual(comprobante.pago_id.create_uid, self.jorge, 'lo registra la persona, no el sistema')
        self.assertEqual(comprobante.pago_id.journal_id, self.diario)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertIn(orden.name, self.dichos()[-1])
        self.assertIn(f'${factura.amount_total:,.2f}', self.dichos()[-1])
        notas = ' '.join(str(n) for n in orden.message_ids.mapped('body'))
        self.assertIn('Validador Uno validó', notas)
        self.assertIn('por WhatsApp', notas)

    def test_sin_factura_confirma_factura_y_registra(self):
        """El caso de siempre en la Zona: la cotización todavía no es una venta."""
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.za.za_enviar(caso.id, 'Hola, ¿pudiste ver la cama?')
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden, 'yappy')
        self.assertIn(orden.state, ('draft', 'sent'))
        total = orden.amount_total
        self.vuelta()
        self.pasa(seconds=30)
        self.assertEqual(self.contesta('1'), 'validado')
        self.assertEqual(orden.state, 'sale')
        self.assertEqual((orden.invoice_ids.state, orden.invoice_ids.amount_total), ('posted', total))
        self.assertIn(orden.invoice_ids.payment_state, ('paid', 'in_payment'))
        self.assertEqual(comprobante.pago_id.amount, total)

    def test_dos_pregunta_el_motivo_rechaza_y_avisa_a_quien_lo_mando(self):
        for respuesta, motivo in (('1', 'No aparece en Yappy'), ('2', 'El monto es otro'), ('3', 'La foto no se lee'),
                                  ('es de otra tienda', 'es de otra tienda')):
            with self.subTest(respuesta):
                comprobante, orden, _f = self.preguntado(celular=f'6101{next(_numero):04d}')
                self.assertEqual(self.contesta('2'), 'motivo')
                self.assertEqual(comprobante.estado, 'pendiente')
                self.pasa(seconds=2)
                self.assertEqual(self.contesta(respuesta), 'rechazado')
                self.assertEqual((comprobante.estado, comprobante.motivo_rechazo), ('rechazado', motivo))
                self.assertFalse(comprobante.pago_id)
                tarea = orden.activity_ids.filtered(lambda a: a.summary == 'Comprobante rechazado')
                self.assertEqual(tarea.user_id, self.persona, 'sin Telegram, le queda la tarea')

    def test_cualquier_otra_cosa_no_cambia_nada(self):
        comprobante, orden, _f = self.preguntado()
        for texto, extra in (('sí', {}), ('1.', {}), ('11', {}), ('uno', {}), ('1 2', {}), ('1️⃣', {}), ('１', {}),
                             ('', {}), ('OK 1', {}), ('1', {'tipo': 'archivo'}), ('1', {'reenviado': True})):
            self.pasa(minutes=10)
            self.assertEqual(self.contesta(texto, **extra), 'ayuda', (texto, extra))
            self.assertSinPago(comprobante, orden)
        self.assertEqual(self.viva().estado, 'abierta')
        self.assertIn('Responde solo 1', self.dichos()[-1])

    def test_una_a_la_vez_y_la_siguiente_despues_de_contestar(self):
        uno, orden1, _f = self.preguntado()
        dos, orden2, _f2 = self.preguntado(nombre='Beto Otro', celular='61010002')
        self.assertEqual(self.viva().comprobante_id, uno)
        self.assertNotIn(orden2.name, ' '.join(self.dichos()))
        self.contesta('1')
        self.assertEqual(self.viva().comprobante_id, dos)
        self.assertIn(orden2.name, self.dichos()[-1])
        # Un segundo «1» escrito antes de ver la nueva pregunta no la contesta.
        self.assertEqual(self.contesta('1', ts=fields.Datetime.now() - timedelta(seconds=1)), 'demasiado_pronto')
        self.assertEqual(self.contesta('1'), 'demasiado_pronto')
        self.assertSinPago(dos, orden2)
        self.pasa(seconds=20)
        self.assertEqual(self.contesta('1'), 'validado')
        self.assertEqual((uno.pago_id.partner_id, dos.pago_id.partner_id),
                         (orden1.partner_id, orden2.partner_id))

    def test_el_mismo_mensaje_dos_veces_registra_una(self):
        comprobante, _o, factura = self.preguntado()
        self.assertEqual(self.contesta('1', id_mensaje='wa.repetido'), 'validado')
        self.pasa(minutes=1)
        self.assertEqual(self.contesta('1', id_mensaje='wa.repetido'), 'duplicado')
        self.assertIn(self.contesta('1'), ('ayuda', 'consumida'))
        self.assertEqual(len(factura._get_reconciled_payments()), 1)
        self.assertEqual(comprobante.pago_id.amount, factura.amount_total)

    def test_sin_nada_pendiente_un_uno_solo_recibe_ayuda(self):
        self.assertEqual(self.contesta('1'), 'ayuda')

    def test_en_el_motivo_un_dos_repetido_no_es_el_motivo_dos(self):
        comprobante, _o, _f = self.preguntado()
        self.contesta('2')
        self.assertEqual(self.contesta('2', ts=fields.Datetime.now() - timedelta(seconds=1)), 'demasiado_pronto')
        self.assertEqual(comprobante.estado, 'pendiente')


@tagged('post_install', '-at_install')
class TestQuienPuede(PagoWaCase):

    def test_solo_desde_su_numero(self):
        comprobante, orden, _f = self.preguntado()
        self.fila2.valida_pagos = True
        self.assertEqual(self.contesta('1', numero=SUPLENTE), 'ayuda', 'es del directorio, pero no se le preguntó')
        for otro in ('50760000099', '60000001', '150760000001', f'{JORGE}@lid', f'{JORGE}-1@g.us'):
            self.assertIsNone(self.contesta('1', numero=otro), otro)
        self.assertSinPago(comprobante, orden)

    def test_quien_ya_no_puede_cobrar_no_valida(self):
        comprobante, orden, _f = self.preguntado()
        self.jorge.sudo().write({'group_ids': [(6, 0, self.env.ref('base.group_user').ids)]})
        self.assertEqual(self.contesta('1'), 'sin_permiso')
        self.assertSinPago(comprobante, orden)

    def test_un_agente_nunca_aunque_este_en_el_directorio(self):
        comprobante, orden, _f = self.preguntado()
        self.jorge.sudo().write({'group_ids': [(4, self.env.ref('dcasa_brian.group_agente_ia').id)]})
        self.assertIsNone(self.contesta('1'), 'ya no es del directorio')
        self.assertSinPago(comprobante, orden)

    def test_a_quien_lo_mando_no_se_le_pregunta(self):
        caso, orden, _f, mensaje = self.preparar()
        self.soltar(caso)
        self.Caso.with_user(self.jorge).za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id, 'yappy')
        self.vuelta()
        self.assertFalse(self.viva())
        self.fila2.valida_pagos = True
        self.vuelta()
        self.assertEqual(self.viva(self.suplente).comprobante_id.enviado_por, self.jorge)

    def test_ni_por_la_puerta_de_atras(self):
        """El camino del dinero vuelve a mirar: ni quien lo mandó, ni quien no es Caja, ni el sistema con sudo."""
        comprobante, orden, factura = self.comprobante()
        comprobante.sudo().enviado_por = self.jorge
        for usuario in (self.jorge, self.persona, self.agente, self.vendedora):
            with self.assertRaises(AccessError, msg=usuario.name):
                comprobante.with_user(usuario)._cobrar_completo(factura.amount_residual, 'whatsapp')
        with self.assertRaises(AccessError):
            comprobante.sudo()._cobrar_completo(factura.amount_residual, 'whatsapp')
        self.assertSinPago(comprobante, orden)

    def test_apagado_no_pregunta_ni_registra(self):
        self.env['dcasa.za.ajustes'].obtener().pagos_wa_activo = False
        comprobante, orden, _f = self.preguntado()
        self.assertFalse(self.Pregunta.search([]))
        self.assertEqual(self.contesta('1'), 'ayuda')
        self.assertSinPago(comprobante, orden)

    def test_al_apagarlo_se_cierra_lo_abierto(self):
        comprobante, orden, _f = self.preguntado()
        self.ajustes.qr_interno_activo = False
        self.assertFalse(self.viva())
        self.encender()
        self.assertEqual(self.contesta('1'), 'consumida')
        self.assertSinPago(comprobante, orden)

    def test_solo_gerencia_lo_enciende(self):
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        for usuario in (self.gerente, self.caja, self.persona):
            with self.assertRaises(AccessError, msg=usuario.name):
                ajustes.with_user(usuario).write({'pagos_wa_activo': True})
        ajustes.with_user(self.jorge).write({'pagos_wa_activo': True})


@tagged('post_install', '-at_install')
class TestDinero(PagoWaCase):

    def test_si_el_monto_cambio_no_registra_y_vuelve_a_preguntar(self):
        comprobante, orden, factura = self.preguntado()
        viejo = factura.amount_total
        self.cobra_caja(factura, monto=round(viejo * 0.6, 2))
        falta = factura.amount_residual
        self.assertEqual(self.contesta('1'), 'monto_cambio')
        self.assertEqual(comprobante.estado, 'pendiente')
        self.assertEqual(factura.amount_residual, falta, 'no se registró nada')
        self.assertIn(f'${falta:,.2f}', self.dichos()[-1])
        self.assertEqual((self.viva().monto, comprobante.monto_esperado), (falta, falta))
        self.assertEqual(self.contesta('1'), 'demasiado_pronto', 'un «1» repetido no acepta el monto nuevo')
        self.pasa(seconds=20)
        self.assertEqual(self.contesta('1'), 'validado')
        self.assertEqual((comprobante.monto_pagado, factura.amount_residual), (falta, 0.0))

    def test_una_regla_lo_frena_y_no_queda_nada_a_medias(self):
        """La factura no se puede publicar: la venta no queda confirmada y nadie recibe un aviso de algo que no fue."""
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.za.za_enviar(caso.id, 'Hola, ¿pudiste ver la cama?')
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden, 'yappy')
        self.vuelta()
        self.pasa(seconds=30)
        cola = list(self.env.cr.postcommit._funcs)

        def no_deja(_f):
            self.env.cr.postcommit.add(lambda: None)   # un aviso que quedó para después
            raise UserError('Falta el RUC del cliente.')
        with patch.object(type(self.env['account.move']), 'action_post', no_deja):
            self.assertEqual(self.contesta('1'), 'frenada')
        self.assertIn(orden.state, ('draft', 'sent'))
        self.assertFalse(orden.invoice_ids)
        self.assertSinPago(comprobante, orden)
        self.assertEqual([f for f in self.env.cr.postcommit._funcs if '<lambda>' in f.__qualname__ and f not in cola],
                         [])
        self.assertIn('Falta el RUC del cliente.', self.dichos()[-1])
        self.assertIn('Falta el RUC', comprobante.wa_freno)
        self.pasa(minutes=5)
        self.vuelta()
        self.assertFalse(self.viva(), 'se resuelve en Odoo: no se vuelve a preguntar')

    def test_un_error_del_sistema_tampoco_deja_nada(self):
        comprobante, orden, _f = self.preguntado()
        with mute_logger(VENTANA), patch.object(type(self.env['account.payment.register']), '_create_payments',
                                                side_effect=ValueError('x')):
            self.assertEqual(self.contesta('1'), 'frenada')
        self.assertSinPago(comprobante, orden)

    def test_reglas_de_siempre_al_confirmar(self):
        """Entrega sin decidir y mercancía apartada para otro cliente: las mismas puertas que en Ventas."""
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, self.colchon)
        self.za.za_enviar(caso.id, 'Hola, ¿pudiste ver la cama?')
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden, 'yappy')
        como = comprobante.with_user(self.jorge)
        if self.env['dcasa.za.caso']._za_metodo_retiro():
            metodo, orden.sudo().carrier_id = orden.carrier_id, False
            with self.assertRaisesRegex(UserError, 'cómo se entrega'):
                como._cobrar_completo(orden.amount_total, 'whatsapp')
            orden.sudo().carrier_id = metodo
        with patch.object(type(self.env['product.product']), '_dcasa_falta_por_apartado',
                          return_value=[(self.colchon, 1, 0)]), \
                patch.object(type(self.env['product.product']), '_dcasa_texto_apartados', return_value='Apartado'), \
                self.assertRaisesRegex(UserError, 'Apartado'):
            como._cobrar_completo(orden.amount_total, 'whatsapp')
        self.assertIn(orden.state, ('draft', 'sent'))
        self.assertSinPago(comprobante, orden)

    def test_un_pedido_cancelado_no_se_cobra(self):
        comprobante, orden, _f = self.preguntado(facturada=False)
        orden.sudo().write({'state': 'cancel'})
        self.assertEqual(self.contesta('1'), 'frenada')
        self.assertIn('cancelado', self.dichos()[-1])
        self.assertSinPago(comprobante, orden)

    def test_sin_saber_en_que_cuenta_entro_no_se_pregunta(self):
        self.env['dcasa.za.ajustes'].obtener().pagos_diario_otra_id = False
        comprobante, orden, _f = self.preguntado(forma='otra')
        self.assertFalse(self.viva())
        self.assertIn('validarlo en Odoo', self.dichos()[-1])
        self.assertEqual(self.contesta('1'), 'ayuda')
        self.assertSinPago(comprobante, orden)

    def test_si_se_paga_por_otro_lado_se_cierra_solo_y_se_cancela_la_pregunta(self):
        comprobante, orden, factura = self.preguntado()
        self.cobra_caja(factura)
        self.vuelta()
        self.assertEqual((comprobante.estado, comprobante.resuelto_canal), ('cerrado', 'sistema'))
        self.assertFalse(self.viva())
        self.assertIn('ya se resolvió', self.dichos()[-1])
        self.assertIn('se cerró solo', ' '.join(str(n) for n in orden.message_ids.mapped('body')))
        # Su «1» atrasado se gasta ahí y no en el cliente siguiente.
        otro, otra_orden, _f2 = self.preguntado(nombre='Beto Otro', celular='61010002')
        self.assertFalse(self.viva(), 'espera a que escriba algo')
        self.assertEqual(self.contesta('1'), 'consumida')
        self.assertSinPago(otro, otra_orden)
        self.assertEqual(self.viva().comprobante_id, otro)
        self.assertEqual(len(factura._get_reconciled_payments()), 1)

    def test_pagado_por_otro_lado_y_contesta_antes_de_que_se_cierre(self):
        _comprobante, _orden, factura = self.preguntado()
        self.cobra_caja(factura)
        self.assertEqual(self.contesta('1'), 'resuelto_aparte')
        self.assertEqual(len(factura._get_reconciled_payments()), 1)

    def test_validado_en_la_bandeja_cancela_la_pregunta(self):
        comprobante, _orden, factura = self.preguntado()
        self.valida_caja(comprobante)
        self.assertEqual(comprobante.resuelto_canal, 'odoo')
        self.assertEqual(self.contesta('1'), 'resuelto_aparte')
        self.assertEqual(len(factura._get_reconciled_payments()), 1)

    def test_si_no_le_habia_llegado_se_cancela_en_silencio(self):
        comprobante, orden, _factura = self.comprobante()
        self.salud.return_value = {'ok': True, 'canales': {'whatsapp_qr': {'conectado': False}}}
        self.vuelta()
        self.pasa(seconds=30)
        self.assertEqual(self.viva().mensaje_id.estado, 'pendiente', 'con el QR caído, espera')
        self.assertEqual(self.contesta('1'), 'demasiado_pronto', 'no pudo haberla visto')
        self.assertSinPago(comprobante, orden)
        self.valida_caja(comprobante)
        self.vuelta()
        self.assertFalse(self.viva())
        self.assertFalse(self.Pregunta.search([]).por_consumir)
        self.assertFalse([t for t in self.dichos() if 'ya se resolvió' in t])


@tagged('post_install', '-at_install')
class TestConEnvioORetiroObligatorio(PagoWaCase, EntregaCase):
    """Un «1» sobre una COTIZACIÓN, con la regla «envío o retiro» activa (como en producción, con Bodega y Choferes):
    confirma y factura solo si el pedido dice cómo se entrega."""

    def encender(self):
        zona, self.ajustes = self.ajustes, self.env['dcasa.juan.ajustes'].obtener()
        super().encender()
        self.assertTrue(zona.envio_obligatorio_zona, 'encendido de fábrica')

    def preguntada(self, caso, orden):
        """La cotización, sin confirmar, con su comprobante en Caja y la pregunta en el WhatsApp del validador."""
        self.za.za_enviar(caso.id, 'Hola, ¿pudiste ver la cama?')
        comprobante = self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden, 'yappy')
        self.assertIn(orden.state, ('draft', 'sent'))
        self.vuelta()
        self.pasa(seconds=30)
        self.assertEqual(self.viva().comprobante_id, comprobante)
        return comprobante

    def assertCobrada(self, comprobante, orden, total):
        self.assertEqual(self.contesta('1'), 'validado', self.dichos()[-1])
        self.assertEqual(orden.state, 'sale')
        factura = orden.invoice_ids
        self.assertEqual((len(factura), factura.state, factura.amount_total), (1, 'posted', total))
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual((comprobante.estado, comprobante.pago_id.amount, comprobante.pago_id.create_uid),
                         ('validado', total, self.jorge))

    def assertFrenada(self, comprobante, orden, porque):
        self.assertEqual(self.contesta('1'), 'frenada')
        self.assertIn(orden.state, ('draft', 'sent'))
        self.assertFalse(orden.invoice_ids)
        self.assertSinPago(comprobante, orden)
        self.assertIn(porque, self.dichos()[-1])

    def test_retira_en_la_tienda_confirma_factura_y_registra(self):
        _p, _c, _l, caso = self.caso_de_persona('Nayeli Retira', '61030011')
        orden = self.cotizada(caso)
        comprobante = self.preguntada(caso, orden)
        self.assertCobrada(comprobante, orden, orden.amount_total)

    def test_a_domicilio_con_zona_precio_y_punto_cobra_tambien_el_envio(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Domicilio', '61030012')
        orden = self.con_envio_escrito(caso)
        partner._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
        envio = orden.order_line.filtered(lambda linea: linea._dcasa_es_envio())
        self.assertGreater(envio.price_total, 0)
        total = orden.amount_total
        comprobante = self.preguntada(caso, orden)
        self.assertCobrada(comprobante, orden, total)
        self.assertIn(envio, orden.invoice_ids.invoice_line_ids.sale_line_ids)

    def test_si_despues_de_mandarlo_ya_no_dice_como_se_entrega_no_registra(self):
        _p, _c, _l, caso = self.caso_de_persona('Nayeli Sin Decir', '61030013')
        orden = self.cotizada(caso)
        comprobante = self.preguntada(caso, orden)
        orden.sudo().carrier_id = False
        self.assertFrenada(comprobante, orden, 'cómo se entrega')

    def test_a_domicilio_sin_el_punto_no_registra(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Sin Punto', '61030014')
        orden = self.con_envio_escrito(caso)
        partner._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
        comprobante = self.preguntada(caso, orden)
        partner._dcasa_poner_ubicacion(*CERCA, 'busqueda', confirmada=False)
        self.assertFrenada(comprobante, orden, 'ubicación exacta')


@tagged('post_install', '-at_install')
class TestRecordatorioYSuplente(PagoWaCase):

    def test_a_los_30_minutos_recuerda_y_sin_suplente_no_insiste(self):
        self.preguntado()
        self.pasa(minutes=29)
        self.vuelta()
        antes = len(self.dichos())
        self.pasa(minutes=1)
        self.vuelta()
        self.assertEqual(len(self.dichos()), antes + 1)
        self.assertIn('Todavía espera', self.dichos()[-1])
        for _ in range(4):
            self.pasa(minutes=30)
            self.vuelta()
        self.assertEqual(len(self.dichos()), antes + 1)
        self.assertEqual(self.contesta('1'), 'validado', 'sigue siendo su pregunta')

    def pasado_al_suplente(self):
        self.fila2.valida_pagos = True
        datos = self.preguntado()
        for _ in range(2):
            self.pasa(minutes=30)
            self.vuelta()
        self.vuelta()
        self.pasa(seconds=30)
        return datos

    def test_pasa_al_suplente_y_la_respuesta_tarde_del_primero_no_vale(self):
        comprobante, orden, factura = self.pasado_al_suplente()
        self.assertFalse(self.viva())
        self.assertIn('Suplente Dos', self.dichos()[-1])
        self.assertEqual(self.viva(self.suplente).comprobante_id, comprobante)
        otro, otra_orden, _f = self.preguntado(nombre='Beto Otro', celular='61010002')
        self.assertEqual(self.contesta('1'), 'consumida')
        self.assertSinPago(comprobante, orden)
        self.assertSinPago(otro, otra_orden)
        self.assertEqual(self.viva().comprobante_id, otro, 'ya escribió: le toca el siguiente')
        self.assertEqual(self.contesta('1', numero=SUPLENTE), 'validado')
        self.assertEqual((comprobante.resuelto_por, len(factura._get_reconciled_payments())), (self.suplente, 1))

    def test_si_el_suplente_ya_lo_registro_el_primero_no_lo_registra_otra_vez(self):
        _c, _o, factura = self.pasado_al_suplente()
        self.contesta('1', numero=SUPLENTE)
        self.assertEqual(self.contesta('1'), 'consumida')
        self.assertEqual(len(factura._get_reconciled_payments()), 1)

    def test_mientras_no_escriba_lo_nuevo_va_al_suplente(self):
        self.pasado_al_suplente()
        self.contesta('1', numero=SUPLENTE)
        otro, _o, _f = self.preguntado(nombre='Beto Otro', celular='61010002')
        self.assertEqual(self.viva(self.suplente).comprobante_id, otro)

    def test_de_noche_no_pregunta_ni_recuerda(self):
        self.ajustes.write({'horario_inicio': 8, 'horario_fin': 17, 'horario_fin_domingo': 0})
        with freeze_time('2026-12-08 03:00:00'):   # 10 p. m. en Panamá
            self.comprobante()
            self.vuelta()
            self.assertFalse(self.Pregunta.search([]))
        with freeze_time('2026-12-08 13:05:00'):   # 8:05 a. m.
            self.vuelta()
            self.assertTrue(self.viva())


@tagged('post_install', '-at_install', 'dcasa_concurrencia')
class TestDosALaVez(PagoWaCase):

    def test_la_fila_del_comprobante_queda_bloqueada(self):
        """Otra conexión no puede tocar el comprobante mientras se registra su pago (el resto lo hace Postgres: quien
        llega segundo choca y Odoo repite su petición, donde ya no está «por validar»)."""
        comprobante, _o, _f = self.preguntado()
        consultas = []
        original = type(self.env.cr).execute

        def execute(cr, consulta, *args, **kw):
            consultas.append(str(consulta))
            return original(cr, consulta, *args, **kw)
        with patch.object(type(self.env.cr), 'execute', execute):
            self.contesta('1')
        bloqueos = [i for i, c in enumerate(consultas) if 'FOR UPDATE' in c]
        pago = next(i for i, c in enumerate(consultas) if 'INSERT INTO "account_payment"' in c)
        self.assertTrue(any('dcasa_za_pago_pregunta' in consultas[i] for i in bloqueos))
        self.assertTrue(any('dcasa_za_comprobante' in consultas[i] and i < pago for i in bloqueos))
        self.assertEqual(comprobante.estado, 'validado')

    def test_un_choque_no_se_traga(self):
        """Un choque entre dos peticiones sube (Odoo la repite); no se toma por «una regla lo frenó»."""
        self.preguntado()
        with patch.object(type(self.Comprobante), '_registrar_el_pago', side_effect=SerializationFailure()), \
                self.assertRaises(SerializationFailure):
            self.contesta('1')
