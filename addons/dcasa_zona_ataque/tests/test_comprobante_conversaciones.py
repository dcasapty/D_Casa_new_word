"""«Mandar a Caja» en Conversaciones (2026-12-22): el interruptor, quién lo ve, un cliente SIN caso de la Zona y que
cada cuidado de siempre sigue: sensible, ningún agente lo ve, quien lo manda no lo valida, la entrega dicha y sin
repetidos. Datos inventados."""
import base64
import itertools

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from ..models.linea_reglas import circulos
from ..models.pedido_linea import PedidoLinea
from .test_comprobante import TEXTO_PRIVADO, jpeg_de_prueba
from .test_pago_wa import PagoWaCase

_mensajes = itertools.count(1)


class SinCasoCase(PagoWaCase):

    def setUp(self):
        super().setUp()
        self.ajustes_za = self.env['dcasa.za.ajustes'].obtener()
        self.ajustes_za.caja_conversaciones = True

    def chat(self, usuario=None):
        return self.env['dcasa.conversacion'].with_user(usuario or self.persona)

    def foto(self, conv, clase='comprobante', texto=TEXTO_PRIVADO):
        """La foto que manda el cliente, con lo que Juan dijo que era."""
        mensaje = self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': f'wamid.sin.{next(_mensajes)}', 'direccion': 'entrante',
            'autor': 'cliente', 'tipo': 'mensaje', 'texto': texto,
            'estado_envio': 'recibido', 'ts': fields.Datetime.now()})
        mensaje.adjunto_ids = self.env['ir.attachment'].create({
            'name': 'foto.jpg', 'raw': jpeg_de_prueba(), 'mimetype': 'image/jpeg', 'dcasa_clase': clase or False,
            'dcasa_sensible': bool(clase)})
        return mensaje

    def sin_caso(self, nombre='Ana Sin Caso', celular='61015001', retiro=True, confirmada=False):
        """``(chat, venta, foto)`` de un cliente que nunca pasó por la Zona; la venta es de la persona."""
        partner, conv, _lead = self.cliente(nombre, celular)
        conv._poner_en_humano(usuario=self.persona)
        self.env['sale.order'].search([('partner_id', '=', partner.id)]).action_cancel()
        orden = self.env['sale.order'].create({
            'partner_id': partner.id, 'user_id': self.persona.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        if retiro:
            orden.carrier_id = self.env['dcasa.za.caso']._za_metodo_retiro()
        if confirmada:
            orden.action_confirm()
        self.assertFalse(self.Caso.search([('partner_id', '=', partner.id)]))
        return conv, orden, self.foto(conv)

    def manda(self, conv, orden, mensaje, usuario=None, forma='yappy'):
        datos = self.chat(usuario).mandar_a_caja(conv.id, mensaje.id, orden.id, forma)
        return self.Comprobante.browse(datos['comprobante']['id'])


@tagged('post_install', '-at_install')
class TestMandarACajaSinCaso(SinCasoCase):

    def test_apagado_de_fabrica_y_la_zona_no_lo_mira(self):
        self.assertFalse(self.env['dcasa.za.ajustes'].default_get(['caja_conversaciones']).get('caja_conversaciones'))
        self.ajustes_za.caja_conversaciones = False
        conv, orden, mensaje = self.sin_caso()
        self.assertEqual(self.chat().ficha(conv.id)['caja'], {'activa': False})
        for llamar in (lambda: self.manda(conv, orden, mensaje),
                       lambda: self.chat().es_comprobante(conv.id, mensaje.id, False)):
            with self.assertRaisesRegex(AccessError, 'apagado'):
                llamar()
        caso, de_la_zona, _f, suyo = self.preparar()
        self.assertEqual(self.a_caja(caso, suyo, de_la_zona, 'yappy').desde, 'zona')

    def test_queda_sensible_sin_caso_y_dice_desde_donde(self):
        conv, orden, mensaje = self.sin_caso()
        caja = self.chat().ficha(conv.id)['caja']
        self.assertEqual((caja['activa'], [o['id'] for o in caja['ordenes']]), (True, orden.ids))
        comprobante = self.manda(conv, orden, mensaje)
        self.assertEqual((comprobante.desde, comprobante.caso_id.id, comprobante.partner_id, comprobante.enviado_por),
                         ('conversaciones', False, conv.partner_id, self.persona))
        self.assertTrue(mensaje.tiene_sensible and all(mensaje.adjunto_ids.mapped('dcasa_sensible')))
        self.assertFalse(orden.dcasa_za_caso_id, 'sin caso no se marca nada: la comisión la dice quién la vendió')
        self.assertEqual(self.chat().ficha(conv.id)['caja']['comprobantes'][mensaje.id]['nombre'], 'En Caja')
        self.assertTrue(self.chat().mandar_a_caja(conv.id, mensaje.id, orden.id)['ya_estaba'], 'dos toques, uno solo')
        self.assertEqual(self.Comprobante.search_count([('orden_id', '=', orden.id)]), 1)
        # El panel de Caja dice de dónde vino.
        self.assertIn('name="desde"', self.env.ref('dcasa_zona_ataque.accion_za_comprobantes').search_view_id.arch_db
                      or self.Comprobante.get_view(view_type='kanban')['arch'])
        self.assertIn('desde', self.Comprobante.get_view(view_type='kanban')['arch'])

    def test_quien_lo_ve(self):
        conv, orden, mensaje = self.sin_caso()
        agente_jefe = new_test_user(self.env, login='za_agente_jefe', name='Agente Jefe', groups=(
            'base.group_user,dcasa_brian.group_agente_ia,sales_team.group_sale_manager,dcasa_base.group_gerencia'))
        for usuario in (self.vendedora, self.agente, agente_jefe):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.manda(conv, orden, mensaje, usuario)
        self.assertFalse(self.Comprobante.search([('orden_id', '=', orden.id)]))
        self.admin.group_ids += self.env.ref('sales_team.group_sale_salesman_all_leads')     # abre Conversaciones
        for usuario in (self.persona, self.gerencia, self.admin):
            self.assertTrue(self.chat(usuario).ficha(conv.id)['caja']['activa'], usuario.login)

    def test_ningun_agente_lo_ve(self):
        conv, orden, mensaje = self.sin_caso()
        comprobante = self.manda(conv, orden, mensaje)
        self.assertFalse([c for c in self.Caso.with_user(self.agente).za_comprobantes('todos')['comprobantes']
                          if c['id'] == comprobante.id])
        with self.assertRaises(AccessError):
            comprobante.with_user(self.agente).read(['adjunto_ids'])

    def test_los_mismos_cuidados_de_la_zona(self):
        conv, orden, mensaje = self.sin_caso(retiro=False)
        with self.assertRaisesRegex(UserError, 'di cómo se entrega'):
            self.manda(conv, orden, mensaje)
        orden.carrier_id = self.env['dcasa.za.caso']._za_metodo_retiro()
        otro, ajena, _foto = self.sin_caso('Beto Ajeno', '61015002')
        for conv_, orden_, mensaje_ in ((conv, ajena, mensaje), (otro, orden, mensaje), (otro, ajena, mensaje)):
            with self.assertRaises(UserError):
                self.manda(conv_, orden_, mensaje_)
        with self.assertRaises(UserError):
            self.manda(conv, orden, mensaje, forma='efectivo')
        nuestro = self.foto(conv)
        nuestro.sudo().autor = 'vendedora'
        with self.assertRaisesRegex(UserError, 'mensaje del cliente'):
            self.manda(conv, orden, nuestro)
        self.assertFalse(self.Comprobante.search([('orden_id', 'in', (orden | ajena).ids)]))

    def test_una_cedula_no_va_a_caja_y_una_persona_lo_corrige(self):
        conv, orden, _foto = self.sin_caso()
        cedula = self.foto(conv, 'identidad', 'Mi cédula')
        with self.assertRaisesRegex(UserError, 'cédula'):
            self.manda(conv, orden, cedula)
        self.chat().es_comprobante(conv.id, cedula.id, True)
        self.assertEqual(self.manda(conv, orden, cedula).estado, 'pendiente')
        with self.assertRaisesRegex(UserError, 'ya lo tiene Caja'):
            self.chat().es_comprobante(conv.id, cedula.id, False)

    def test_lo_que_vio_juan_se_guarda_con_la_foto(self):
        """Juan ya dice qué es cada foto (``clase``): se guarda, sin volver a leer la imagen."""
        conv, _orden, _foto = self.sin_caso()
        for clase, guardada in (('comprobante', 'comprobante'), ('identidad', 'identidad'), ('producto', False),
                                (None, False)):
            with self.subTest(clase):
                mensaje = self.foto(conv, False)
                mensaje.adjunto_ids = False
                mensaje._adjuntar([{
                    'tipo': 'imagen', 'nombre': 'a.jpg', 'mime': 'image/jpeg', 'url': None, 'clase': clase,
                    'base64': base64.b64encode(jpeg_de_prueba()).decode(), 'sensible': bool(guardada),
                    'sin_leer': None}])
                self.assertEqual(mensaje.adjunto_ids.dcasa_clase, guardada)

    def test_sin_el_modulo_de_choferes_la_linea_sigue(self):
        """Lo que hace la Zona sola: pago, comprobante y bodega; el chofer no se pinta y no hay botones de chofer."""
        conv, orden, mensaje = self.sin_caso()
        Linea = self.env['dcasa.pedido.linea']
        paso = PedidoLinea._pasos_de(Linea, orden)[orden.id]
        self.assertEqual((paso['paso'], paso['pago']), ('pago', ''))
        comprobante = self.manda(conv, orden, mensaje)
        self.assertEqual(PedidoLinea._pasos_de(Linea, orden)[orden.id]['paso'], 'caja')
        comprobante.with_user(self.caja)._rechazar('No se lee')
        paso = PedidoLinea._pasos_de(Linea, orden)[orden.id]
        self.assertIn('No se lee', PedidoLinea._motivo(Linea, paso))
        self.assertEqual([c[0] for c in circulos(paso['paso'], '', '', con_chofer=False)], ['pago', 'bodega'])
        self.assertIsNone(PedidoLinea._accion_de(Linea, orden, paso, self.persona, 'zona'))

    def test_si_la_venta_ya_es_de_un_caso_va_con_el(self):
        caso, orden, _factura, mensaje = self.preparar()
        comprobante = self.manda(caso.conversacion_id, orden, mensaje)
        self.assertEqual((comprobante.caso_id, comprobante.desde), (caso, 'conversaciones'))
        vistos = self.za.za_comprobantes('todos', caso_id=caso.id)['comprobantes']
        self.assertEqual([c['id'] for c in vistos], comprobante.ids)


@tagged('post_install', '-at_install')
class TestValidarSinCaso(SinCasoCase):

    def test_por_whatsapp(self):
        conv, orden, mensaje = self.sin_caso()
        comprobante = self.manda(conv, orden, mensaje)
        self.vuelta()
        self.pasa(seconds=30)
        self.assertIn('Ana Sin Caso', self.dichos()[0])
        self.assertEqual(self.contesta('1'), 'validado')
        self.assertEqual((comprobante.estado, comprobante.resuelto_canal, orden.state),
                         ('validado', 'whatsapp', 'sale'))
        self.assertIn(orden.invoice_ids.payment_state, ('paid', 'in_payment'))

    def test_en_el_inicio_y_quien_lo_mando_no_lo_valida(self):
        self.ajustes_za.write({'pagos_wa_activo': False, 'pagos_inicio_activo': True})
        conv, orden, mensaje = self.sin_caso()
        comprobante = self.manda(conv, orden, mensaje, self.gerencia)
        filas = self.env['dcasa.tablero'].with_user(self.caja).obtener_datos()['pagos_por_validar']['filas']
        self.assertEqual([f['id'] for f in filas], comprobante.ids)
        with self.assertRaisesRegex(AccessError, 'Quien mandó'):
            self.Comprobante.with_user(self.gerencia).inicio_si_entro(comprobante.id, filas[0]['monto'])
        self.Comprobante.with_user(self.caja).inicio_si_entro(comprobante.id, filas[0]['monto'])
        self.assertEqual((comprobante.estado, comprobante.pago_id.amount), ('validado', orden.amount_total))

    def test_nadie_valida_el_de_su_propia_compra(self):
        self.ajustes_za.write({'pagos_wa_activo': False, 'pagos_inicio_activo': True})
        conv, orden, mensaje = self.sin_caso()
        comprobante = self.manda(conv, orden, mensaje)
        orden.partner_id = self.caja.partner_id
        with self.assertRaisesRegex(AccessError, 'compra tuya'):
            self.Comprobante.with_user(self.caja).inicio_si_entro(comprobante.id, orden.amount_total)
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_con_otro_pago_despues_de_la_foto_un_toque_no_registra(self):
        self.ajustes_za.write({'pagos_wa_activo': False, 'pagos_inicio_activo': True})
        conv, orden, mensaje = self.sin_caso(confirmada=True)
        factura = self.facturada(orden)
        comprobante = self.manda(conv, orden, mensaje)
        self.pasa(minutes=5)
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create(
                {'amount': 200.0, 'journal_id': self.diario.id})._create_payments()
        with self.assertRaisesRegex(UserError, 'No se registró nada'):
            self.Comprobante.with_user(self.caja).inicio_si_entro(comprobante.id, factura.amount_residual)
        self.assertEqual(comprobante.estado, 'pendiente')

    def test_en_la_bandeja_de_caja(self):
        conv, orden, mensaje = self.sin_caso(confirmada=True)
        factura = self.facturada(orden)
        comprobante = self.manda(conv, orden, mensaje)
        self.assertEqual(comprobante.factura_id, factura)
        with self.assertRaises(AccessError):
            self.valida_caja(comprobante, usuario=self.persona)
        self.valida_caja(comprobante)
        self.assertEqual(comprobante.estado, 'validado')
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))

    def test_el_rechazo_lo_sabe_quien_lo_mando_y_se_puede_mandar_otra_vez(self):
        self.ajustes_za.pagos_wa_activo = False
        conv, orden, mensaje = self.sin_caso()
        comprobante = self.manda(conv, orden, mensaje)
        comprobante.with_user(self.caja)._rechazar('No se lee')
        tarea = orden.activity_ids.filtered(lambda a: a.summary == 'Comprobante rechazado')
        self.assertEqual(tarea.user_id, self.persona)
        self.assertEqual(self.chat().ficha(conv.id)['caja']['comprobantes'][mensaje.id]['estado'], 'rechazado')
        nuevo = self.manda(conv, orden, mensaje)
        self.assertNotEqual(nuevo, comprobante)
        self.assertEqual(self.chat().ficha(conv.id)['caja']['comprobantes'][mensaje.id]['estado'], 'pendiente')


@tagged('post_install', '-at_install')
class TestElAvisoDeLaUbicacion(SinCasoCase):

    def test_con_la_tarjeta_el_aviso_largo_se_acorta_y_dice_si_falta_la_casa(self):
        """La tarjeta ya dice la zona y el precio: el aviso no los repite, y «falta el número de casa» no se pierde."""
        conv, _orden, _foto = self.sin_caso()
        ficha = conv.partner_id
        for referencia, falta in ((False, True), ('Casa 12', False)):
            with self.subTest(referencia):
                self.pasa(minutes=20)
                ficha._dcasa_poner_ubicacion(8.905, -79.805, 'whatsapp', referencia=referencia, confirmada=True)
                conv._dcasa_ubic_avisar_al_equipo(ficha)
                tarjeta = self.env['dcasa.envio.tarjeta'].search([('conversacion_id', '=', conv.id)], limit=1,
                                                                 order='id desc')
                self.assertTrue(tarjeta.aviso_id)
                largo = tarjeta.aviso_id.texto
                filas = [{'id': m.id, 'texto': m.texto} for m in conv.mensaje_ids]
                self.env['dcasa.envio.tarjeta']._poner_en(filas, self.env['sale.order'], True)
                aviso = next(f for f in filas if f['id'] == tarjeta.aviso_id.id)
                self.assertEqual(aviso['texto'], 'Ubicación recibida')
                self.assertNotEqual(largo, aviso['texto'], 'el mensaje guardado no cambia')
                puesta = next(f['ubicacion'] for f in filas if (f.get('ubicacion') or {}).get('id') == tarjeta.id)
                self.assertEqual(puesta['falta_casa'], falta)
