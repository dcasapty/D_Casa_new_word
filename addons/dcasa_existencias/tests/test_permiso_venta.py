"""«Ventas por permitir»: el permiso de Gerencia para vender lo apartado (docs/VENTAS_POR_PERMITIR.md).

Cada regla del dueño (2026-12-26) y cada peor escenario con su prueba: el freno se queda; quién pide, quién contesta y
quién no (vendedoras, agentes, Brian, el sistema, la web); la huella del pedido; un solo permiso abierto; la corrección
de existencias por la bitácora; el permiso del día; la factura suelta; la entrega de lo permitido y «Productos por
contar».
"""
import json
from datetime import timedelta
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.addons.dcasa_catalogo.tests.existencias import confirmar_con_permiso
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger

from .comun import crear_usuario

PERMISO = 'odoo.addons.dcasa_existencias.models.permiso_venta.DcasaPermisoVenta'


class PermisoComun(TransactionCase):
    """Una cama con 5 en bodega; el pedido A (de otro cliente) apartó las 5; el pedido B pide 2."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = crear_usuario(cls.env, 'permiso_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = crear_usuario(cls.env, 'permiso_caja', 'dcasa_base.group_caja')
        cls.gerencia = crear_usuario(cls.env, 'permiso_gerencia', 'dcasa_base.group_gerencia')
        cls.gerencia2 = crear_usuario(cls.env, 'permiso_gerencia_dos', 'dcasa_base.group_gerencia')
        agente = cls.env['brian.agentes'].grupos_agente()[0]
        cls.agente = crear_usuario(cls.env, 'permiso_agente', 'dcasa_base.group_vendedora', agente)
        cls.agente_gerencia = crear_usuario(cls.env, 'permiso_agente_gerencia', 'dcasa_base.group_gerencia', agente)
        cls.cama = cls.env['product.product'].create({
            'name': 'ZZCAMA PERMISO', 'is_storable': True, 'sale_ok': True, 'list_price': 300.0,
            'taxes_id': [Command.clear()]})
        cls.silla = cls.env['product.product'].create({
            'name': 'ZZSILLA PERMISO', 'is_storable': True, 'sale_ok': True, 'list_price': 40.0,
            'taxes_id': [Command.clear()]})
        cls.almacen = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.ubicacion = cls.almacen.lot_stock_id
        cls.env['stock.quant']._update_available_quantity(cls.cama, cls.ubicacion, 5)
        cls.env['stock.quant']._update_available_quantity(cls.silla, cls.ubicacion, 10)
        cls.cliente_a = cls.env['res.partner'].create({
            'name': 'ZZ CLIENTE QUE APARTO', 'phone': '+507 6000-0001', 'email': 'aparto@example.com'})
        cls.cliente_b = cls.env['res.partner'].create({
            'name': 'ZZ CLIENTE QUE COMPRA', 'phone': '+507 6000-0002', 'email': 'compra@example.com'})
        cls.Permiso = cls.env['dcasa.permiso.venta']
        cls.pedido_a = cls.cotizacion(cls.cliente_a, (cls.cama, 5))
        cls.pedido_a.action_confirm()
        cls.pedido_b = cls.cotizacion(cls.cliente_b, (cls.cama, 2))

    @classmethod
    def cotizacion(cls, cliente, *lineas, vendedor=None):
        return cls.env['sale.order'].create({
            'partner_id': cliente.id, 'user_id': (vendedor or cls.vendedora).id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': cantidad})
                           for producto, cantidad in lineas]})

    def pedir(self, orden=None, usuario=None):
        orden = (orden or self.pedido_b).with_user(usuario or self.vendedora)
        orden.action_dcasa_permiso_apartado()
        return self.Permiso.search([(self.Permiso._campo_de(orden), '=', orden.id)], limit=1)

    def cifras(self, producto=None):
        """(existencias, apartado, libre) de la cama según el sistema."""
        producto = producto or self.cama
        apartado, libre = producto._dcasa_apartado_y_libre()[producto.id]
        return apartado + libre, apartado, libre

    def del_inicio(self, usuario=None):
        return self.Permiso.with_user(usuario or self.gerencia)

    def avisos(self, objetivo, para=None):
        """Los avisos de bandeja de «Ventas por permitir» en ese pedido (no los de «te asignaron este pedido»)."""
        dominio = [('model', '=', objetivo._name), ('res_id', '=', objetivo.id),
                   ('message_type', '=', 'user_notification'), '|', ('body', 'ilike', 'Gerencia'),
                   ('body', 'ilike', 'por permitir')]
        if para:
            dominio.append(('partner_ids', 'in', para.partner_id.ids))
        return self.env['mail.message'].search(dominio)


@tagged('post_install', '-at_install')
class TestPedirPermiso(PermisoComun):

    def test_el_freno_se_queda_y_dice_como_pedir_permiso(self):
        with self.assertRaises(UserError) as error:
            self.pedido_b.with_user(self.vendedora).action_confirm()
        self.assertIn('Productos no disponibles por estar apartados', str(error.exception))
        self.assertIn('pide permiso a Gerencia', str(error.exception))
        self.assertIn('«Pedir permiso a Gerencia»', str(error.exception))
        self.assertEqual(self.pedido_b.state, 'draft')
        self.assertFalse(self.Permiso.search([('order_id', '=', self.pedido_b.id)]), 'frenar no pide nada solo')
        with self.assertRaises(UserError) as error:
            self.pedido_b.with_user(self.gerencia).action_confirm()
        self.assertIn('tú puedes permitir esta venta', str(error.exception))
        self.assertIn('«Decidir esta venta»', str(error.exception), 'a Gerencia le nombra su botón')

    def test_desde_un_boton_del_panel_el_aviso_trae_el_boton(self):
        with patch(f'{PERMISO}._desde_un_boton', return_value=True):
            with self.assertRaises(RedirectWarning) as aviso:
                self.pedido_b.with_user(self.vendedora).action_confirm()
            texto, accion, boton, contexto = aviso.exception.args
            self.assertEqual(boton, 'Pedir permiso a Gerencia')
            self.assertEqual(accion, self.env.ref('dcasa_existencias.accion_permiso_desde_pedido').id)
            self.assertEqual(contexto, {'active_id': self.pedido_b.id, 'active_ids': self.pedido_b.ids,
                                        'active_model': 'sale.order'})
            self.assertIn('ZZCAMA PERMISO', texto)
            with self.assertRaises(RedirectWarning) as aviso:
                self.pedido_b.with_user(self.gerencia).action_confirm()
            self.assertEqual(aviso.exception.args[2], 'Decidir ahora')

    def test_el_boton_del_aviso_corre_como_la_vendedora_y_deja_la_venta_esperando(self):
        accion = self.env.ref('dcasa_existencias.accion_permiso_desde_pedido').with_user(self.vendedora).with_context(
            active_id=self.pedido_b.id, active_ids=self.pedido_b.ids, active_model='sale.order')
        resultado = accion.run()
        self.assertEqual(resultado['tag'], 'display_notification')
        permiso = self.Permiso.search([('order_id', '=', self.pedido_b.id)])
        self.assertEqual((permiso.estado, permiso.solicitante_id), ('esperando', self.vendedora))

    def test_la_vendedora_pide_y_la_venta_queda_esperando_sin_tocar_el_inventario(self):
        antes = self.cifras()
        permiso = self.pedir()
        self.assertEqual(permiso.estado, 'esperando')
        self.assertEqual((permiso.solicitante_id, permiso.vendedor_id, permiso.partner_id, permiso.referencia),
                         (self.vendedora, self.vendedora, self.cliente_b, self.pedido_b.name))
        linea = permiso.linea_ids
        self.assertEqual((linea.producto_id, linea.cantidad, linea.libres, linea.apartadas, linea.existencias),
                         (self.cama, 2, 0, 5, 5))
        self.assertIn(self.pedido_a.name, linea.apartado_para)
        self.assertIn('ZZ CLIENTE QUE APARTO', linea.apartado_para, 'la ficha dice de quién es el apartado')
        self.assertEqual(self.pedido_b.state, 'draft', 'la venta espera')
        self.assertEqual(self.cifras(), antes, 'pedir no mueve existencias')
        self.assertIn('Esperando el permiso de Gerencia', self.pedido_b.with_user(self.vendedora).dcasa_permiso_texto)
        notas = self.pedido_b.message_ids.filtered(lambda m: 'Se pidió permiso a Gerencia' in (m.body or ''))
        self.assertTrue(notas, 'queda en el historial del pedido')

    def test_el_aviso_le_llega_a_la_bandeja_de_gerencia_sin_telegram(self):
        self.pedir()
        avisos = self.avisos(self.pedido_b)
        destinatarios = avisos.partner_ids
        self.assertIn(self.gerencia.partner_id, destinatarios)
        self.assertIn(self.gerencia2.partner_id, destinatarios)
        self.assertNotIn(self.agente_gerencia.partner_id, destinatarios, 'a un agente no se le avisa')
        self.assertIn('Ventas por permitir', avisos[:1].body)

    def test_un_aviso_que_falla_no_frena_el_pedido(self):
        with patch('odoo.addons.dcasa_base.models.aviso_vendedora.MailThread._dcasa_avisar',
                   side_effect=RuntimeError('sin correo')), mute_logger(
                       'odoo.addons.dcasa_existencias.models.permiso_venta'):
            permiso = self.pedir()
        self.assertEqual(permiso.estado, 'esperando')

    def test_pedir_dos_veces_no_deja_dos_abiertos(self):
        uno = self.pedir()
        dos = self.pedir(usuario=self.caja)
        self.assertEqual(uno, dos, 'el mismo pedido sin cambios: el mismo permiso')
        self.assertEqual(self.Permiso.search_count([('order_id', '=', self.pedido_b.id)]), 1)
        # Y aunque dos peticiones entraran a la vez, la base no deja dos «esperando» del mismo pedido.
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.env.cr.savepoint():
            self.Permiso.sudo().create({'order_id': self.pedido_b.id, 'referencia': 'X',
                                        'solicitante_id': self.caja.id})

    def test_con_un_permiso_esperando_el_freno_dice_que_falta_la_respuesta(self):
        self.pedir()
        with self.assertRaises(UserError) as error:
            self.pedido_b.with_user(self.caja).action_confirm()
        self.assertIn('Ya se pidió permiso a Gerencia', str(error.exception))

    def test_si_no_hay_nada_apartado_no_hay_nada_que_pedir(self):
        libre = self.cotizacion(self.cliente_b, (self.silla, 1))
        self.assertFalse(libre.with_user(self.vendedora).dcasa_apartado_frena)
        with self.assertRaises(UserError):
            libre.with_user(self.vendedora).action_dcasa_permiso_apartado()
        self.assertTrue(self.pedido_b.with_user(self.vendedora).dcasa_apartado_frena)

    def test_una_venta_ya_confirmada_no_pide_permiso(self):
        with self.assertRaises(UserError):
            self.pedido_a.with_user(self.vendedora).action_dcasa_permiso_apartado()


@tagged('post_install', '-at_install')
class TestQuienNo(PermisoComun):
    """Agentes de IA, Brian, el sistema y la web: ni piden ni reciben permiso."""

    def test_un_agente_no_pide_permiso_y_su_aviso_no_lo_ofrece(self):
        for agente in (self.agente, self.agente_gerencia):
            with self.subTest(agente=agente.login):
                with self.assertRaises(UserError) as error:
                    self.pedido_b.with_user(agente).action_confirm()
                self.assertNotIn('Gerencia', str(error.exception), 'para un agente, el aviso de siempre')
                with self.assertRaises(AccessError):
                    self.pedido_b.with_user(agente).action_dcasa_permiso_apartado()
                with patch(f'{PERMISO}._desde_un_boton', return_value=True), self.assertRaises(UserError):
                    self.pedido_b.with_user(agente).action_confirm()
        self.assertFalse(self.pedido_b.with_user(self.agente_gerencia).dcasa_apartado_frena, 'ni ve el botón')
        self.assertFalse(self.Permiso.with_user(self.agente_gerencia)._es_persona())

    def test_por_brian_ni_una_persona_pide_permiso(self):
        por_brian = self.pedido_b.with_user(self.vendedora).with_context(brian_canal='mcp')
        with self.assertRaises(UserError) as error:
            por_brian.action_confirm()
        self.assertNotIn('Gerencia', str(error.exception))
        with self.assertRaises(AccessError):
            por_brian.action_dcasa_permiso_apartado()
        with self.assertRaises(AccessError):
            self.pedido_b.with_user(self.gerencia).with_context(brian_canal='telegram').action_dcasa_permiso_apartado()

    def test_el_sistema_no_pide_permiso(self):
        with self.assertRaises(AccessError):
            self.pedido_b.action_dcasa_permiso_apartado()            # OdooBot
        with self.assertRaises(AccessError):
            self.pedido_b.with_user(self.vendedora).sudo().action_dcasa_permiso_apartado()

    def test_quien_no_es_de_gerencia_no_permite_ni_niega(self):
        permiso = self.pedir()
        for usuario in (self.vendedora, self.caja, self.agente):
            with self.subTest(usuario=usuario.login):
                Permiso = self.del_inicio(usuario)
                self.assertIsNone(Permiso.inicio_ventas(), 'no ve el panel')
                with self.assertRaises(AccessError):
                    Permiso.inicio_permitir(permiso.id)
                with self.assertRaises(AccessError):
                    Permiso.inicio_negar(permiso.id, '')
                with self.assertRaises(AccessError):
                    permiso.with_user(usuario).action_permitir()
                with self.assertRaises(AccessError):
                    permiso.with_user(usuario).action_negar()
                with self.assertRaises(AccessError):
                    permiso.with_user(usuario).write({'estado': 'permitido'})
                with self.assertRaises(AccessError):
                    permiso.linea_ids.with_user(usuario).write({'contado_escrito': '9'})
                with self.assertRaises(AccessError):
                    Permiso.create({'order_id': self.pedido_b.id, 'referencia': 'X', 'solicitante_id': usuario.id,
                                    'estado': 'permitido'})
                with self.assertRaises(AccessError):
                    self.env['dcasa.permiso.venta.hoy'].with_user(usuario).create(
                        {'producto_id': self.cama.id, 'dia': fields.Date.today(), 'dio_id': usuario.id})
        self.assertEqual((permiso.estado, self.pedido_b.state), ('esperando', 'draft'))

    def test_un_agente_de_gerencia_tampoco_ni_gerencia_por_brian_ni_el_sistema(self):
        permiso = self.pedir()
        with self.assertRaises(AccessError):
            self.del_inicio(self.agente_gerencia).inicio_permitir(permiso.id)
        with self.assertRaises(AccessError):
            self.del_inicio().with_context(brian_canal='mcp').inicio_permitir(permiso.id)
        with self.assertRaises(AccessError):
            self.Permiso.inicio_permitir(permiso.id)                 # OdooBot
        with self.assertRaises(AccessError):
            permiso.with_user(self.agente_gerencia).action_negar()
        self.assertIsNone(self.del_inicio(self.agente_gerencia).inicio_ventas())
        self.assertEqual(permiso.estado, 'esperando')

    def test_la_vendedora_ve_su_permiso_pero_no_de_quien_es_el_apartado(self):
        permiso = self.pedir()
        suyo = permiso.with_user(self.vendedora)
        self.assertEqual(suyo.estado, 'esperando')
        with self.assertRaises(AccessError):
            suyo.linea_ids.read(['apartado_para'])
        with self.assertRaises(AccessError):
            permiso.with_user(self.caja).read(['estado'])

    def test_ni_gerencia_edita_lo_esencial_ni_lo_borra(self):
        permiso = self.pedir().with_user(self.gerencia)
        permiso.write({'nota_gerencia': 'la vi en bodega'})           # lo único que escribe, mientras espera
        for valores in ({'estado': 'permitido'}, {'solicitante_id': self.gerencia.id}, {'decidio_id': self.caja.id},
                        {'huella': 'x'}, {'order_id': self.pedido_a.id}):
            with self.assertRaises(UserError):
                permiso.write(valores)
        with self.assertRaises(UserError):
            permiso.linea_ids.write({'cantidad': 1})
        with self.assertRaises(UserError):
            permiso.unlink()
        with self.assertRaises(UserError):
            permiso.sudo().linea_ids.unlink()
        self.del_inicio().inicio_negar(permiso.id, '')
        with self.assertRaises(UserError):
            permiso.write({'nota_gerencia': 'después'})


@tagged('post_install', '-at_install')
class TestContestar(PermisoComun):

    def test_el_panel_del_inicio_trae_la_ficha_completa(self):
        self.env['sale.order'].flush_model()
        self.env.cr.execute("UPDATE sale_order SET date_order = now() - interval '12 days' WHERE id = %s",
                            [self.pedido_a.id])
        self.pedido_a.invalidate_recordset(['date_order'])
        permiso = self.pedir()
        datos = self.del_inicio().inicio_ventas()
        self.assertEqual(datos['cantidad'], 1)
        ficha = datos['filas'][0]
        self.assertEqual((ficha['id'], ficha['venta'], ficha['cliente'], ficha['vende'], ficha['pidio']),
                         (permiso.id, self.pedido_b.name, 'ZZ CLIENTE QUE COMPRA', self.vendedora.name,
                          self.vendedora.name))
        linea = ficha['lineas'][0]
        self.assertEqual((linea['producto'], linea['pide'], linea['libres'], linea['apartadas'], linea['existencias']),
                         ('ZZCAMA PERMISO', 2, 0, 5, 5))
        self.assertEqual(linea['apartado_para'], [{
            'orden': self.pedido_a.name, 'cliente': 'ZZ CLIENTE QUE APARTO', 'cantidad': 5, 'hace': 'hace 12 días'}],
            'de quién es, cuántas y desde cuándo (un apartado viejo se nota)')
        tablero = self.env['dcasa.tablero'].with_user(self.gerencia).obtener_datos()
        self.assertEqual(tablero['ventas_por_permitir']['cantidad'], 1)
        self.assertIsNone(self.env['dcasa.tablero'].with_user(self.vendedora).obtener_datos()['ventas_por_permitir'])

    def test_sin_nada_esperando_el_panel_viene_vacio(self):
        self.assertEqual(self.del_inicio().inicio_ventas(), {'cantidad': 0, 'filas': []})

    def test_si_vendela_confirma_al_momento_sin_motivo(self):
        permiso = self.pedir()
        datos = self.del_inicio().inicio_permitir(permiso.id)
        self.assertEqual((datos['cantidad'], datos['aviso']), (0, ''))
        self.assertEqual(self.pedido_b.state, 'sale', 'la venta se confirma al momento')
        self.assertEqual((permiso.estado, permiso.decidio_id, permiso.canal), ('permitido', self.gerencia, 'inicio'))
        self.assertTrue(permiso.decidido_en and permiso.vendida_en)
        self.assertFalse(permiso.nota_gerencia)
        self.assertIn(self.pedido_a.name, permiso.linea_ids.apartado_para, 'queda de quién era el apartado')
        self.assertEqual(self.cifras(), (5, 5, 0), 'confirmar no mueve existencias ni le quita el apartado al otro')
        self.assertEqual((permiso.linea_ids.por_contar, permiso.linea_ids.motivo_contar), (True, 'sin_libres'))
        salida = self.pedido_b.picking_ids
        self.assertEqual((salida.state, salida.move_ids.quantity), ('confirmed', 0), 'la salida espera, sin apartar')
        self.assertIn('Gerencia dijo que sí', self.avisos(self.pedido_b, self.vendedora)[:1].body)
        self.assertFalse(self.pedido_b.dcasa_permiso_texto)

    def test_no_sin_motivo_y_con_una_linea_opcional(self):
        permiso = self.pedir()
        datos = self.del_inicio().inicio_negar(permiso.id)
        self.assertEqual(datos['cantidad'], 0)
        self.assertEqual((permiso.estado, permiso.decidio_id, self.pedido_b.state), ('negado', self.gerencia, 'draft'))
        self.assertFalse(permiso.nota_gerencia)
        with self.assertRaises(UserError):
            self.pedido_b.with_user(self.vendedora).action_confirm()
        # Se puede volver a pedir; esta vez el «no» lleva una línea para la vendedora.
        otro = self.pedir()
        self.assertNotEqual(otro, permiso)
        self.del_inicio(self.gerencia2).inicio_negar(otro.id, 'Esas son de la señora que viene mañana')
        self.assertEqual(otro.nota_gerencia, 'Esas son de la señora que viene mañana')
        self.assertIn('Esas son de la señora', self.pedido_b.with_user(self.vendedora).dcasa_permiso_texto)
        self.assertTrue(any('Esas son de la señora' in aviso.body
                            for aviso in self.avisos(self.pedido_b, self.vendedora)))

    def test_contestar_dos_veces_la_segunda_no_hace_nada(self):
        permiso = self.pedir()
        self.del_inicio().inicio_permitir(permiso.id)
        for metodo, argumentos in (('inicio_permitir', [permiso.id]), ('inicio_negar', [permiso.id, 'tarde'])):
            with self.assertRaises(UserError) as error:
                getattr(self.del_inicio(self.gerencia2), metodo)(*argumentos)
            self.assertIn('ya se permitió', str(error.exception))
        self.assertEqual((permiso.estado, permiso.decidio_id), ('permitido', self.gerencia))

    def test_contestar_bloquea_la_fila(self):
        permiso = self.pedir()
        with patch.object(type(self.env.cr), 'execute', autospec=True,
                          side_effect=type(self.env.cr).execute) as consultas:
            self.del_inicio().inicio_negar(permiso.id)
        bloqueos = [str(llamada.args[1]) for llamada in consultas.call_args_list
                    if 'FOR UPDATE' in str(llamada.args[1])]
        self.assertTrue(any('dcasa_permiso_venta' in consulta for consulta in bloqueos), bloqueos)

    def test_si_el_pedido_cambio_hay_que_pedirlo_otra_vez(self):
        permiso = self.pedir()
        self.pedido_b.order_line.product_uom_qty = 3
        datos = self.del_inicio().inicio_permitir(permiso.id)
        self.assertIn('cambió', datos['aviso'])
        self.assertEqual((permiso.estado, self.pedido_b.state, datos['cantidad']), ('cambio', 'draft', 0))
        with self.assertRaises(UserError):
            self.pedido_b.with_user(self.vendedora).action_confirm()
        nuevo = self.pedir()
        self.assertEqual((nuevo.estado, nuevo.linea_ids.cantidad), ('esperando', 3))

    def test_una_linea_nueva_tambien_cambia_la_huella(self):
        permiso = self.pedir()
        self.pedido_b.write({'order_line': [Command.create({'product_id': self.silla.id, 'product_uom_qty': 1})]})
        self.assertIn('cambió', self.del_inicio().inicio_permitir(permiso.id)['aviso'])
        self.assertEqual(self.pedido_b.state, 'draft')

    def test_pedir_otra_vez_con_el_pedido_cambiado_cierra_el_viejo(self):
        viejo = self.pedir()
        self.pedido_b.order_line.product_uom_qty = 4
        nuevo = self.pedir()
        self.assertNotEqual(viejo, nuevo)
        self.assertEqual((viejo.estado, nuevo.estado), ('cambio', 'esperando'))

    def test_el_permiso_es_para_ese_pedido_no_para_otro(self):
        self.del_inicio().inicio_permitir(self.pedir().id)
        otro = self.cotizacion(self.cliente_b, (self.cama, 1))
        with self.assertRaises(UserError):
            otro.with_user(self.vendedora).action_confirm()

    def test_venta_anulada_o_borrada_cierra_su_permiso(self):
        permiso = self.pedir()
        self.pedido_b._action_cancel()
        self.assertEqual(permiso.estado, 'cancelado')
        self.assertEqual(self.del_inicio().inicio_ventas()['cantidad'], 0)
        otra = self.cotizacion(self.cliente_b, (self.cama, 1))
        de_otra = self.pedir(otra)
        otra.unlink()
        self.assertEqual((de_otra.estado, bool(de_otra.order_id), de_otra.referencia[:1]), ('cancelado', False, 'S'))

    def test_contestar_una_venta_que_ya_no_espera_la_cierra_sin_error(self):
        permiso = self.pedir()
        self.env['sale.order'].flush_model()
        self.env.cr.execute("UPDATE sale_order SET state = 'cancel' WHERE id = %s", [self.pedido_b.id])
        self.pedido_b.invalidate_recordset(['state'])
        datos = self.del_inicio().inicio_permitir(permiso.id)
        self.assertIn('ya no está por confirmar', datos['aviso'])
        self.assertEqual(permiso.estado, 'cancelado')

    def test_si_la_venta_no_se_puede_confirmar_por_otra_razon_no_queda_nada(self):
        permiso = self.pedir()
        with patch('odoo.addons.sale.models.sale_order.SaleOrder._action_confirm',
                   side_effect=UserError('Falta la dirección')), self.assertRaises(UserError) as error:
            with self.env.cr.savepoint():
                self.del_inicio().inicio_permitir(permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': 9}])
        self.assertIn('Falta la dirección', str(error.exception))
        permiso.invalidate_recordset()
        self.pedido_b.invalidate_recordset()
        self.assertEqual((permiso.estado, self.pedido_b.state, self.cifras()[0]), ('esperando', 'draft', 5),
                         'ni el permiso, ni la venta, ni el conteo')

    def test_gerencia_no_pide_permiso_a_nadie_le_sale_la_ficha(self):
        accion = self.pedido_b.with_user(self.gerencia).action_dcasa_permiso_apartado()
        self.assertEqual((accion['res_model'], accion['target']), ('dcasa.permiso.venta', 'new'))
        ficha = self.Permiso.with_user(self.gerencia).browse(accion['res_id'])
        self.assertEqual((ficha.estado, ficha.solicitante_id), ('esperando', self.gerencia))
        self.assertFalse(self.avisos(self.pedido_b), 'no se avisa a sí misma ni a nadie')
        ficha.write({'linea_ids': [Command.update(ficha.linea_ids.id, {'contado_escrito': '7'})],
                     'nota_gerencia': 'Conté 7 en bodega'})
        resultado = ficha.action_permitir()
        self.assertEqual(resultado['params']['next']['tag'], 'soft_reload')
        self.assertEqual((self.pedido_b.state, ficha.estado, ficha.canal, ficha.decidio_id),
                         ('sale', 'permitido', 'ficha', self.gerencia))
        self.assertEqual(self.cifras(), (7, 7, 0), '7 en bodega: 5 del otro pedido y 2 de este')
        self.assertFalse(ficha.linea_ids.por_contar)

    def test_la_ficha_tambien_dice_que_no(self):
        accion = self.pedido_b.with_user(self.gerencia).action_dcasa_permiso_apartado()
        ficha = self.Permiso.with_user(self.gerencia).browse(accion['res_id'])
        ficha.action_negar()
        self.assertEqual((ficha.estado, ficha.canal, self.pedido_b.state), ('negado', 'ficha', 'draft'))

    def test_argumentos_raros_no_pasan(self):
        permiso = self.pedir()
        Permiso = self.del_inicio()
        for argumentos in (['1'], [True], [None], [permiso.id, 'x'], [permiso.id, [{'id': 999999, 'cantidad': 1}]],
                           [permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': '3'}]],
                           [permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': True}]],
                           [permiso.id, [], 'si'], [permiso.id, [], False, 5]):
            with self.subTest(argumentos=argumentos), self.assertRaises(UserError):
                Permiso.inicio_permitir(*argumentos)
        for cantidad in (-1, float('nan'), float('inf'), 10 ** 9):
            with self.subTest(cantidad=cantidad), self.assertRaises(UserError):
                Permiso.inicio_permitir(permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': cantidad}])
        with self.assertRaises(UserError):
            Permiso.inicio_negar(permiso.id, 5)
        self.assertEqual((permiso.estado, self.pedido_b.state), ('esperando', 'draft'))


@tagged('post_install', '-at_install')
class TestContarAlPermitir(PermisoComun):

    def test_si_cuenta_se_corrigen_las_existencias_por_la_bitacora_y_luego_sale_la_venta(self):
        permiso = self.pedir()
        self.del_inicio().inicio_permitir(permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': 8}])
        self.assertEqual(self.pedido_b.state, 'sale')
        self.assertEqual(self.cifras(), (8, 7, 1), '8 contadas: 5 del otro pedido, 2 de este y 1 libre')
        fila = self.env['dcasa.bitacora.bodega'].search([('producto_id', '=', self.cama.id)], limit=1)
        self.assertEqual((fila.antes, fila.despues, fila.diferencia, fila.usuario_id, fila.origen),
                         (5, 8, 3, self.gerencia, 'permiso'))
        self.assertIn(self.pedido_b.name, fila.motivo)
        linea = permiso.linea_ids
        self.assertEqual((linea.se_conto, linea.contado, linea.por_contar), (True, 8, False),
                         'contó y alcanzó: no queda por contar')
        self.assertEqual(self.pedido_b.picking_ids.state, 'assigned', 'la salida quedó apartada, como cualquier otra')

    def test_contar_lo_mismo_que_dice_el_sistema_no_ajusta_nada(self):
        permiso = self.pedir()
        self.del_inicio().inicio_permitir(permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': 5}])
        self.assertFalse(self.env['dcasa.bitacora.bodega'].search([('producto_id', '=', self.cama.id)]))
        self.assertEqual((permiso.linea_ids.se_conto, permiso.linea_ids.por_contar), (True, True))

    def test_contar_de_menos_tambien_queda_en_la_bitacora(self):
        permiso = self.pedir()
        self.del_inicio().inicio_permitir(permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': 4}])
        fila = self.env['dcasa.bitacora.bodega'].search([('producto_id', '=', self.cama.id)], limit=1)
        self.assertEqual((fila.antes, fila.despues), (5, 4))
        self.assertEqual(self.cifras()[0], 4)
        self.assertEqual((self.pedido_b.state, permiso.linea_ids.por_contar), ('sale', True))

    def test_lo_que_lleva_serie_no_se_cuenta_aqui(self):
        self.cama.tracking = 'serial'
        permiso = self.pedir()
        self.assertFalse(self.del_inicio().inicio_ventas()['filas'][0]['lineas'][0]['cuenta'])
        with self.assertRaises(UserError):
            self.del_inicio().inicio_permitir(permiso.id, [{'id': permiso.linea_ids.id, 'cantidad': 8}])

    def test_la_ficha_solo_acepta_un_numero(self):
        accion = self.pedido_b.with_user(self.gerencia).action_dcasa_permiso_apartado()
        ficha = self.Permiso.with_user(self.gerencia).browse(accion['res_id'])
        ficha.linea_ids.write({'contado_escrito': 'ocho'})
        with self.assertRaises(UserError):
            ficha.action_permitir()


@tagged('post_install', '-at_install')
class TestPermisoDelDia(PermisoComun):

    def setUp(self):
        super().setUp()
        self.permiso = self.pedir()
        self.del_inicio().inicio_permitir(self.permiso.id, [], True)
        self.otro = self.cotizacion(self.cliente_b, (self.cama, 1))

    def test_no_pregunta_mas_por_ese_producto_hoy(self):
        self.assertTrue(self.permiso.por_hoy)
        del_dia = self.env['dcasa.permiso.venta.hoy'].search([('producto_id', '=', self.cama.id)])
        self.assertEqual((len(del_dia), del_dia.dio_id), (1, self.gerencia))
        self.otro.with_user(self.caja).action_confirm()
        self.assertEqual(self.otro.state, 'sale')
        anotado = self.Permiso.search([('order_id', '=', self.otro.id)])
        self.assertEqual((anotado.estado, anotado.canal, anotado.solicitante_id, anotado.decidio_id),
                         ('permitido', 'por_hoy', self.caja, self.gerencia), 'queda quién vendió y quién lo permitió')
        self.assertTrue(anotado.vendida_en)
        self.assertEqual(anotado.linea_ids.motivo_contar, 'sin_libres')

    def test_solo_para_ese_producto(self):
        self.env['sale.order'].create({
            'partner_id': self.cliente_a.id,
            'order_line': [Command.create({'product_id': self.silla.id, 'product_uom_qty': 10})]}).action_confirm()
        mixto = self.cotizacion(self.cliente_b, (self.cama, 1), (self.silla, 1))
        with self.assertRaises(UserError):
            mixto.with_user(self.vendedora).action_confirm()

    def test_no_vale_para_agentes_brian_ni_el_sistema(self):
        for orden in (self.otro.with_user(self.agente), self.otro.with_user(self.agente_gerencia),
                      self.otro.with_user(self.vendedora).with_context(brian_canal='mcp'),
                      self.otro, self.otro.with_user(self.vendedora).sudo()):
            with self.subTest(usuario=orden.env.user.login, su=orden.env.su), self.assertRaises(UserError):
                orden.action_confirm()
        self.assertEqual(self.otro.state, 'draft')

    def test_no_vale_para_la_tienda_web(self):
        self.assertTrue(self.cama._is_sold_out(), 'en la tienda sigue «Agotado»')
        publico = self.env.ref('base.public_user')
        with self.assertRaises(ValidationError):
            self.otro.with_user(publico).sudo()._check_cart_is_ready_to_be_paid()
        cantidad, aviso = self.otro._verify_updated_quantity(
            self.otro.order_line, self.cama.id, 1, self.cama.uom_id.id)
        self.assertEqual(cantidad, 0)
        self.assertIn('apartado', aviso)
        with self.assertRaises(UserError):
            self.otro.with_user(publico).sudo().action_confirm()

    def test_caduca_solo_al_terminar_el_dia(self):
        self.env['dcasa.permiso.venta.hoy'].flush_model()
        self.env.cr.execute("UPDATE dcasa_permiso_venta_hoy SET dia = dia - 1")
        self.env['dcasa.permiso.venta.hoy'].invalidate_model()
        with self.assertRaises(UserError):
            self.otro.with_user(self.caja).action_confirm()

    def test_el_dia_es_el_de_panama(self):
        from odoo.addons.dcasa_existencias.models import permiso_venta
        # 03:30 UTC del día 11 todavía es el día 10 en Panamá (UTC−5).
        with patch.object(fields.Datetime, 'now', return_value=fields.Datetime.to_datetime('2026-03-11 03:30:00')):
            self.assertEqual(permiso_venta.hoy_en_panama(self.env), fields.Date.to_date('2026-03-10'))

    def test_el_permiso_del_dia_no_se_edita(self):
        del_dia = self.env['dcasa.permiso.venta.hoy'].search([('producto_id', '=', self.cama.id)])
        with self.assertRaises(UserError):
            del_dia.with_user(self.gerencia).write({'dia': fields.Date.today() + timedelta(days=30)})
        with self.assertRaises(AccessError):
            del_dia.with_user(self.gerencia).unlink()


@tagged('post_install', '-at_install')
class TestPagoEnMarcha(PermisoComun):

    def test_un_pago_en_marcha_nunca_falla_por_esto_y_cierra_el_permiso(self):
        permiso = self.pedir()
        proveedor = self.env['payment.provider'].create({'name': 'Proveedor de prueba permiso', 'code': 'none'})
        tx = self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': self.env.ref('payment.payment_method_card').id,
            'amount': self.pedido_b.amount_total, 'currency_id': self.pedido_b.currency_id.id,
            'partner_id': self.pedido_b.partner_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(self.pedido_b.ids)]})
        tx._set_pending()
        self.assertFalse(self.pedido_b.with_user(self.vendedora).dcasa_apartado_frena, 'con pago no hay freno')
        self.pedido_b.action_confirm()
        self.assertEqual(self.pedido_b.state, 'sale')
        self.assertEqual(permiso.estado, 'cancelado', 'ya no hizo falta')
        self.assertEqual(self.del_inicio().inicio_ventas()['cantidad'], 0)


@tagged('post_install', '-at_install')
class TestFacturaSuelta(PermisoComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.contadora = crear_usuario(cls.env, 'permiso_factura', 'dcasa_base.group_caja',
                                      'account.group_account_invoice')
        cls.factura = cls.env['account.move'].with_user(cls.contadora).create({
            'move_type': 'out_invoice', 'partner_id': cls.cliente_b.id,
            'invoice_line_ids': [Command.create({'product_id': cls.cama.id, 'quantity': 2, 'price_unit': 300.0})]})

    def test_la_factura_suelta_pide_el_mismo_permiso(self):
        with self.assertRaises(UserError) as error:
            self.factura.action_post()
        self.assertIn('pide permiso a Gerencia', str(error.exception))
        permiso = self.pedir(self.factura, self.contadora)
        self.assertEqual((permiso.estado, permiso.move_id, bool(permiso.order_id)), ('esperando', self.factura, False))
        self.assertIn('ZZ CLIENTE QUE COMPRA', permiso.referencia)
        ficha = self.del_inicio().inicio_ventas()['filas'][0]
        self.assertTrue(ficha['es_factura'])
        self.del_inicio().inicio_permitir(permiso.id)
        self.assertEqual((self.factura.state, permiso.estado), ('posted', 'permitido'))
        self.assertTrue(permiso.vendida_en)
        self.assertEqual(self.cifras(), (5, 5, 0), 'una factura suelta no mueve la bodega')
        self.assertFalse(permiso.linea_ids.por_contar)

    def test_el_aviso_de_la_factura_trae_su_boton(self):
        with patch(f'{PERMISO}._desde_un_boton', return_value=True), self.assertRaises(RedirectWarning) as aviso:
            self.factura.action_post()
        self.assertEqual(aviso.exception.args[1], self.env.ref('dcasa_existencias.accion_permiso_desde_factura').id)

    def test_no_y_factura_anulada(self):
        permiso = self.pedir(self.factura, self.contadora)
        self.del_inicio().inicio_negar(permiso.id, 'No')
        self.assertEqual(self.factura.state, 'draft')
        otro = self.pedir(self.factura, self.contadora)
        self.factura.button_cancel()
        self.assertEqual(otro.estado, 'cancelado')

    def test_un_agente_no_pide_permiso_para_una_factura(self):
        with self.assertRaises(AccessError):
            self.factura.with_user(self.agente_gerencia).action_dcasa_permiso_apartado()


@tagged('post_install', '-at_install')
class TestEntregarLoPermitido(PermisoComun):

    def permitido(self):
        self.del_inicio().inicio_permitir(self.pedir().id)
        return self.pedido_b.picking_ids, self.Permiso.search([('order_id', '=', self.pedido_b.id)]).linea_ids

    def test_la_salida_de_lo_permitido_se_valida_sin_que_bodega_haga_nada_especial(self):
        salida, linea = self.permitido()
        self.assertEqual(salida.state, 'confirmed')
        resultado = salida.with_user(self.gerencia).button_validate()
        self.assertIs(resultado, True, 'sin ventanas de por medio')
        self.assertEqual((salida.state, salida.move_ids.quantity), ('done', 2))
        self.assertEqual(self.cifras(), (3, 3, 0), 'salieron 2 de 5 y al otro pedido le quedan 3 apartadas')
        self.assertEqual(self.pedido_a.picking_ids.move_ids.quantity, 3, 'al apartado del otro se le quitaron 2')
        self.assertEqual((linea.quedaron, linea.por_contar, linea.motivo_contar), (3, True, 'recortado'))
        self.assertTrue(linea.despachada_en)

    def test_sin_permiso_odoo_no_valida_una_salida_sin_nada_apartado(self):
        """El punto de partida (y lo que les pasa hoy a los pedidos con pago en marcha que se saltan el freno)."""
        proveedor = self.env['payment.provider'].create({'name': 'Proveedor de prueba permiso', 'code': 'none'})
        self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': self.env.ref('payment.payment_method_card').id,
            'amount': self.pedido_b.amount_total, 'currency_id': self.pedido_b.currency_id.id,
            'partner_id': self.pedido_b.partner_id.id, 'operation': 'online_direct',
            'sale_order_ids': [Command.set(self.pedido_b.ids)]})._set_pending()
        self.pedido_b.action_confirm()
        with self.assertRaises(UserError):
            self.pedido_b.picking_ids.with_user(self.gerencia).button_validate()

    def test_si_se_agotan_las_existencias_quedan_en_negativo_y_por_contar(self):
        self.env['stock.quant']._update_available_quantity(self.silla, self.ubicacion, -9)        # queda 1
        self.cotizacion(self.cliente_a, (self.silla, 1)).action_confirm()                        # apartada
        orden = self.cotizacion(self.cliente_b, (self.silla, 2))
        self.del_inicio().inicio_permitir(self.pedir(orden).id)
        orden.picking_ids.with_user(self.gerencia).button_validate()
        self.assertEqual(orden.picking_ids.state, 'done')
        linea = self.Permiso.search([('order_id', '=', orden.id)]).linea_ids
        self.assertEqual(self.silla.qty_available, -1)
        self.assertEqual((linea.quedaron, linea.por_contar, linea.motivo_contar), (-1, True, 'negativo'))

    def test_el_pedido_que_se_quedo_sin_su_apartado_tambien_sale(self):
        """Pedido del dueño (2026-12-26): al que le recortaron el apartado no le sale «cantidad cero» al entregar."""
        self.env['stock.quant']._update_available_quantity(self.silla, self.ubicacion, -9)        # queda 1
        orden_a = self.cotizacion(self.cliente_a, (self.silla, 1))
        orden_a.action_confirm()                                                                  # apartada
        orden = self.cotizacion(self.cliente_b, (self.silla, 2))
        self.del_inicio().inicio_permitir(self.pedir(orden).id)
        orden.picking_ids.with_user(self.gerencia).button_validate()
        salida_a = orden_a.picking_ids
        self.assertEqual(salida_a.move_ids.quantity, 0, 'se quedó sin su apartado')
        self.assertIs(salida_a.with_user(self.gerencia).button_validate(), True)
        self.assertEqual((salida_a.state, salida_a.move_ids.quantity), ('done', 1))
        self.assertEqual(self.silla.qty_available, -2)

    def test_un_producto_que_no_esta_por_contar_no_sale_sin_apartado(self):
        """Solo lo que quedó por contar por un permiso: lo demás sigue como en Odoo."""
        self.env['stock.quant']._update_available_quantity(self.silla, self.ubicacion, -10)       # queda 0
        orden = self.cotizacion(self.cliente_a, (self.silla, 1))
        confirmar_con_permiso(orden)
        with self.assertRaises(UserError):
            orden.picking_ids.with_user(self.gerencia).button_validate()

    def test_lo_que_la_persona_marco_a_mano_se_respeta(self):
        salida, _linea = self.permitido()
        movimiento = salida.move_ids
        movimiento.quantity = 1
        movimiento.picked = True
        salida.with_user(self.gerencia).with_context(skip_backorder=True).button_validate()
        self.assertEqual(movimiento.quantity, 1, 'salió lo que marcó, no lo permitido')

    def test_si_al_pedido_le_subieron_la_cantidad_despues_no_sale_mas_de_lo_permitido(self):
        salida, _linea = self.permitido()
        self.pedido_b.order_line.product_uom_qty = 4
        salida = self.pedido_b.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
        with self.assertRaises(UserError):
            salida.with_user(self.gerencia).button_validate()
        self.assertEqual(self.cifras()[0], 5, 'no salió nada: Gerencia permitió 2, no 4')

    def test_el_escaner_de_bodega_tambien_la_despacha(self):
        if 'dcasa.bodega' not in self.env:
            self.skipTest('dcasa_barras no está instalado')
        salida, linea = self.permitido()
        bodega = self.env['dcasa.bodega'].with_user(self.gerencia)
        with patch.object(type(self.env['dcasa.bodega']), '_exigir_pago', lambda *a, **k: None):
            resultado = bodega.validar(salida.id, [{'id': salida.move_ids.id, 'cantidad': 2}])
        self.assertEqual((resultado['resultado'], salida.state), ('hecha', 'done'))
        self.assertEqual((linea.quedaron, linea.motivo_contar), (3, 'recortado'))

    def test_una_salida_sin_permiso_no_cambia(self):
        salida = self.pedido_a.picking_ids
        salida.with_user(self.gerencia).button_validate()
        self.assertEqual((salida.state, self.cifras()), ('done', (0, 0, 0)))


@tagged('post_install', '-at_install')
class TestProductosPorContar(PermisoComun):

    def setUp(self):
        super().setUp()
        self.del_inicio().inicio_permitir(self.pedir().id)
        self.linea = self.Permiso.search([('order_id', '=', self.pedido_b.id)]).linea_ids

    def por_contar(self, usuario=None):
        accion = self.env.ref('dcasa_existencias.accion_por_contar')
        return self.env['dcasa.permiso.venta.linea'].with_user(usuario or self.gerencia).search(
            [('por_contar', '=', True)] + json.loads(accion.domain.replace("'", '"').replace('True', 'true')
                                                     .replace('False', 'false').replace('(', '[').replace(')', ']')))

    def test_lo_vendido_con_permiso_sale_en_la_lista(self):
        self.assertIn(self.linea, self.por_contar())
        self.assertEqual((self.linea.existencias_ahora, self.linea.apartadas_ahora), (5, 5))
        menu = self.env.ref('dcasa_existencias.menu_por_contar')
        self.assertIn(self.env.ref('dcasa_base.group_gerencia'), menu.group_ids)
        self.assertFalse(self.env['dcasa.permiso.venta.linea'].with_user(self.caja).search(
            [('por_contar', '=', True)]), 'quien no lo pidió ni es de Gerencia no lo ve')

    def test_un_conteo_de_gerencia_lo_saca_de_la_lista(self):
        quant = self.env['stock.quant'].with_user(self.gerencia).with_context(inventory_mode=True).create({
            'product_id': self.cama.id, 'location_id': self.ubicacion.id, 'inventory_quantity': 7})
        quant.with_context(inventory_name='Conteo de fin de mes').action_apply_inventory()
        self.assertEqual((self.linea.por_contar, self.linea.cuadrado_por), (False, self.gerencia))
        self.assertTrue(self.linea.cuadrado_en)
        self.assertNotIn(self.linea, self.por_contar())

    def test_ya_se_conto_es_de_gerencia(self):
        with self.assertRaises(AccessError):
            self.linea.with_user(self.vendedora).action_ya_se_conto()
        with self.assertRaises(AccessError):
            self.linea.with_user(self.agente_gerencia).action_ya_se_conto()
        self.linea.with_user(self.gerencia).action_ya_se_conto()
        self.assertEqual((self.linea.por_contar, self.linea.cuadrado_por), (False, self.gerencia))


@tagged('post_install', '-at_install')
class TestElBotonDeVerdad(HttpCase):
    """El botón «Confirmar» del pedido, como lo llama el panel: el aviso llega con su botón."""

    def test_confirmar_desde_el_panel_ofrece_pedir_permiso(self):
        vendedora = crear_usuario(self.env, 'permiso_http_vendedora', 'dcasa_base.group_vendedora')
        vendedora.password = 'permiso_http_vendedora'
        cama = self.env['product.product'].create({'name': 'ZZCAMA HTTP', 'is_storable': True, 'list_price': 10.0})
        ubicacion = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        self.env['stock.quant']._update_available_quantity(cama, ubicacion, 1)
        cliente = self.env['res.partner'].create({
            'name': 'ZZ CLIENTE HTTP', 'phone': '+507 6000-0003', 'email': 'http@example.com'})

        def cotizacion(cantidad):
            return self.env['sale.order'].create({
                'partner_id': cliente.id, 'user_id': vendedora.id,
                'order_line': [Command.create({'product_id': cama.id, 'product_uom_qty': cantidad})]})

        cotizacion(1).action_confirm()
        orden = cotizacion(1)
        self.authenticate('permiso_http_vendedora', 'permiso_http_vendedora')

        def llamar(ruta):
            respuesta = self.url_open(ruta, data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
                'model': 'sale.order', 'method': 'action_confirm', 'args': [[orden.id]], 'kwargs': {}}}),
                headers={'Content-Type': 'application/json'})
            return respuesta.json()['error']['data']

        with mute_logger('odoo.http'):
            boton = llamar('/web/dataset/call_button/sale.order/action_confirm')
            sin_boton = llamar('/web/dataset/call_kw/sale.order/action_confirm')
        self.assertEqual(boton['name'], 'odoo.exceptions.RedirectWarning')
        self.assertEqual(boton['arguments'][2], 'Pedir permiso a Gerencia')
        self.assertEqual(boton['arguments'][1], self.env.ref('dcasa_existencias.accion_permiso_desde_pedido').id)
        self.assertEqual(sin_boton['name'], 'odoo.exceptions.UserError', 'por RPC, el aviso de siempre con la pista')
        self.assertIn('Pedir permiso a Gerencia', sin_boton['message'])


@tagged('post_install', '-at_install')
class TestElPanelEnElNavegador(HttpCase):
    """El panel del Inicio en un navegador de verdad, en celular y computadora: aparece solo cuando hay algo esperando,
    cabe en la pantalla, «No» y «Sí, véndela» contestan y, sin nada esperando, el panel desaparece."""

    def test_aparece_contesta_y_desaparece(self):
        gerencia = crear_usuario(self.env, 'permiso_nav_gerencia', 'dcasa_base.group_gerencia')
        vendedora = crear_usuario(self.env, 'permiso_nav_vendedora', 'dcasa_base.group_vendedora')
        cama = self.env['product.product'].create({'name': 'ZZCAMA NAVEGADOR', 'is_storable': True, 'list_price': 10.0})
        ubicacion = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        self.env['stock.quant']._update_available_quantity(cama, ubicacion, 1)

        creados = []

        def cotizacion(numero):
            creados.append(numero)
            cliente = self.env['res.partner'].create({
                'name': f'ZZ CLIENTE NAVEGADOR {numero}', 'phone': f'+507 6000-01{len(creados):02d}',
                'email': f'navegador{len(creados)}@example.com'})
            return self.env['sale.order'].create({
                'partner_id': cliente.id, 'user_id': vendedora.id,
                'order_line': [Command.create({'product_id': cama.id, 'product_uom_qty': 1})]})

        apartado = cotizacion(0)
        apartado.action_confirm()
        codigo = """(async () => {
            const esperar = async (fn, que, intentos = 200) => {
                for (let i = 0; i < intentos; i++) {
                    const r = fn();
                    if (r) { return r; }
                    await new Promise((ok) => setTimeout(ok, 100));
                }
                throw new Error('No apareció: ' + que);
            };
            const fichas = () => document.querySelectorAll('.o_dcasa_vxp_ficha');
            await esperar(() => fichas().length === 2, 'las dos ventas por permitir');
            const panel = document.querySelector('.o_dcasa_ventas_permitir');
            const texto = panel.textContent.replace(/\\s+/g, ' ');
            for (const dato of ['ZZCAMA NAVEGADOR', 'Pide 1', 'ZZ CLIENTE NAVEGADOR 0', '__APARTADO__', 'Vende']) {
                if (!texto.includes(dato)) { throw new Error('La ficha no dice: ' + dato + ' · ' + texto); }
            }
            if (document.documentElement.scrollWidth > window.innerWidth + 1) { throw new Error('Se sale de costado'); }
            for (const boton of panel.querySelectorAll('.o_dcasa_vxp_no, .o_dcasa_vxp_si')) {
                const caja = boton.getBoundingClientRect();
                if (caja.height < 52 || caja.right > window.innerWidth) { throw new Error('Botón chico o cortado'); }
            }
            fichas()[0].querySelector('.o_dcasa_vxp_no').click();
            (await esperar(() => document.querySelector('.o_dcasa_vxp_no_seguro'), 'la línea opcional del no')).click();
            await esperar(() => fichas().length === 1, 'que salga la que se negó');
            fichas()[0].querySelector('.o_dcasa_vxp_si').click();
            await esperar(() => !document.querySelector('.o_dcasa_ventas_permitir'), 'que el panel desaparezca');
            console.log('test successful');
        })();""".replace('__APARTADO__', apartado.name)
        for tamano in ('390x844', '1440x900'):
            with self.subTest(tamano=tamano):
                negada, permitida = cotizacion(1), cotizacion(2)
                for orden in (negada, permitida):
                    orden.with_user(vendedora).action_dcasa_permiso_apartado()
                self.browser_size = tamano
                self.browser_js('/odoo/action-dcasa_interfaz.action_dcasa_inicio', codigo,
                                login=gerencia.login, timeout=120)
                (negada | permitida).invalidate_recordset()
                self.assertEqual((negada.state, permitida.state), ('draft', 'sale'))
                permisos = self.env['dcasa.permiso.venta'].search([('order_id', 'in', (negada | permitida).ids)])
                self.assertEqual(set(permisos.mapped('estado')), {'negado', 'permitido'})
                self.assertEqual(permisos.mapped('decidio_id'), gerencia)


@tagged('post_install', '-at_install')
class TestVenderEnCero(PermisoComun):
    """Dueño, 2027-01-02: lo que está en cero, aunque nadie lo tenga apartado, lo decide Gerencia; Juan y la web, no."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agotada = cls.env['product.product'].create({
            'name': 'ZZCAMA EN CERO', 'is_storable': True, 'sale_ok': True, 'list_price': 90.0,
            'allow_out_of_stock_order': True, 'taxes_id': [Command.clear()]})
        cls.venta = cls.cotizacion(cls.cliente_b, (cls.agotada, 1))

    def test_la_vendedora_no_la_confirma_y_puede_pedir_permiso(self):
        with self.assertRaisesRegex(UserError, 'sin existencias suficientes') as error:
            self.venta.with_user(self.vendedora).action_confirm()
        self.assertIn('pide permiso a Gerencia', str(error.exception))
        self.assertTrue(self.venta.with_user(self.vendedora).dcasa_apartado_frena)
        permiso = self.pedir(self.venta)
        self.assertEqual((permiso.estado, permiso.linea_ids.libres, permiso.linea_ids.apartadas), ('esperando', 0, 0))
        resumen = permiso.with_user(self.gerencia).resumen
        self.assertIn('Nadie lo tiene apartado', resumen)
        self.assertIn('0 en bodega', resumen)
        self.assertEqual(self.venta.state, 'draft')

    def test_gerencia_dice_que_si_y_la_venta_sale_y_se_entrega(self):
        permiso = self.pedir(self.venta)
        self.del_inicio().inicio_permitir(permiso.id)
        self.assertEqual((self.venta.state, permiso.estado), ('sale', 'permitido'))
        self.assertTrue(permiso.linea_ids.por_contar, 'queda en «Productos por contar»')
        self.venta.picking_ids.button_validate()
        self.assertEqual(self.venta.picking_ids.state, 'done')
        self.assertEqual(self.cifras(self.agotada)[0], -1)

    def test_si_gerencia_conto_las_existencias_cuadran(self):
        permiso = self.pedir(self.venta)
        self.del_inicio().inicio_permitir(permiso.id, contados=[{'id': permiso.linea_ids.id, 'cantidad': 3}])
        self.assertEqual(self.venta.state, 'sale')
        self.assertEqual(self.cifras(self.agotada), (3, 1, 2))

    def test_gerencia_dice_que_no_y_no_se_vende(self):
        permiso = self.pedir(self.venta)
        self.del_inicio().inicio_negar(permiso.id)
        self.assertEqual((self.venta.state, permiso.estado), ('draft', 'negado'))

    def test_ni_un_agente_ni_brian_ni_el_sistema_la_venden(self):
        for quien in (self.agente, self.agente_gerencia):
            with self.assertRaises(UserError):
                self.venta.with_user(quien).action_confirm()
        with self.assertRaises(UserError):
            self.venta.with_user(self.gerencia).with_context(brian_canal='telegram').action_confirm()
        with self.assertRaises(UserError):
            self.venta.action_confirm()
        self.assertEqual(self.venta.state, 'draft')

    def test_el_permiso_del_dia_no_abre_la_tienda(self):
        permiso = self.pedir(self.venta)
        self.del_inicio().inicio_permitir(permiso.id, por_hoy=True)
        self.assertTrue(self.agotada._is_sold_out())
        cantidad, _aviso = self.cotizacion(self.cliente_a)._verify_updated_quantity(
            self.env['sale.order.line'], self.agotada.id, 1, self.agotada.uom_id.id)
        self.assertEqual(cantidad, 0)

    def test_a_un_pedido_confirmado_no_se_le_suma_lo_que_no_hay(self):
        """Confirmar algo que sí hay y después agregarle lo que está en cero no es una puerta de atrás."""
        pedido = self.cotizacion(self.cliente_b, (self.silla, 2))
        pedido.action_confirm()
        suyo = pedido.with_user(self.vendedora)
        with self.assertRaisesRegex(UserError, 'ya está confirmado'):
            suyo.write({'order_line': [Command.create({'product_id': self.agotada.id, 'product_uom_qty': 1})]})
        with self.assertRaisesRegex(UserError, 'pides 9, quedan 8'):
            suyo.order_line.product_uom_qty = 11
        suyo.order_line.product_uom_qty = 10      # las 2 suyas y las 8 libres
        suyo.order_line.product_uom_qty = 1       # bajar siempre se puede
        self.assertEqual(pedido.order_line.product_uom_qty, 1)
        with self.assertRaises(UserError):
            pedido.with_user(self.agente_gerencia).write(
                {'order_line': [Command.create({'product_id': self.agotada.id, 'product_uom_qty': 1})]})

    def test_gerencia_si_lo_suma_y_queda_anotado(self):
        pedido = self.cotizacion(self.cliente_b, (self.silla, 1))
        pedido.action_confirm()
        pedido.with_user(self.gerencia).write(
            {'order_line': [Command.create({'product_id': self.agotada.id, 'product_uom_qty': 1})]})
        permiso = self.Permiso.search([('order_id', '=', pedido.id)])
        self.assertEqual((permiso.estado, permiso.decidio_id, permiso.linea_ids.producto_id),
                         ('permitido', self.gerencia, self.agotada))
        self.assertTrue(permiso.linea_ids.por_contar)
        pedido.picking_ids.with_user(self.gerencia).button_validate()
        self.assertEqual(self.cifras(self.agotada)[0], -1, 'se entrega sin trabas')
