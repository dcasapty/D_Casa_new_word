"""«Rehacer una cotización a los precios de hoy» (pedido de la dueña, 2026-12-11, del reporte de Grok: cotizaciones con
precio de antes de la oferta que la Zona no podía rehacer): la herramienta MCP ``recotizar_a_precios_de_hoy``.

Rehace UNA cotización abierta del cliente (la de Juan o la que armó la Zona) como una cotización nueva de la Zona, con
las mismas líneas a los precios del catálogo de hoy; la anterior queda cancelada con nota. Nada de descuentos ni
precios a mano, y si hoy no sale más barata (o un producto no tiene precio) no se cambia nada.

El Worker de Juan, la guardia de salida, el PDF y la salud del QR van simulados: nada sale a internet.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import agentes_za as AZ
from ..models.herramientas_za_recotizar import (
    HERRAMIENTAS_DE_RECOTIZAR,
    SALE_MAS_CARA,
    SIN_PRECIO_VIGENTE,
    YA_TIENE_LOS_DE_HOY,
)
from .common import AHORA
from .comun_agentes_za_cierre import AgenteCierreCase

HERRAMIENTA = 'recotizar_a_precios_de_hoy'


class RecotizarCase(AgenteCierreCase):
    """El caso de siempre (``AgenteCierreCase``) con una cama de 300 y un colchón de 200 de catálogo."""

    def cotizacion_de_juan(self, *productos, partner=None, lead=None, estado='sent'):
        """Una cotización como la arma Juan (la crea su usuario técnico: origen «Chatbot», sin vendedora), abierta,
        a los
        precios de lista de ese momento."""
        pares = [p if isinstance(p, tuple) else (p, 1) for p in (productos or (self.cama,))]
        orden = self.env['sale.order'].with_user(self.juan).sudo().with_context(mail_create_nosubscribe=True).create({
            'partner_id': (partner or self.partner).id, 'opportunity_id': (lead or self.lead).id, 'user_id': False,
            'order_line': [Command.create({'product_id': v.id, 'product_uom_qty': c}) for v, c in pares]})
        if estado == 'sent':
            orden.sudo().write({'state': 'sent'})
        return orden

    def rehacer(self, orden=None, usuario=None, **extra):
        argumentos = {'caso_id': self.caso.id, **extra}
        if orden is not None:
            argumentos['orden_id'] = orden.id
        return self.bien(usuario or self.agente_zona, HERRAMIENTA, argumentos)

    def bajar(self, producto, precio):
        """Hoy el catálogo vende ``producto`` a ``precio`` (sin ITBMS)."""
        producto.product_tmpl_id.sudo().list_price = precio

    def ordenes(self, caso=None):
        partner = (caso or self.caso).partner_id
        return self.env['sale.order'].sudo().search([('partner_id', '=', partner.id)], order='id')

    def sin_cambios(self, antes):
        """Nada nuevo, nada cancelado, nada movido: ``antes`` es ``[(id, estado, total)]`` de ``ordenes()``."""
        self.env['sale.order'].invalidate_model()
        self.assertEqual([(o.id, o.state, o.amount_total) for o in self.ordenes()], antes)

    def estado_de_las_ordenes(self):
        return [(o.id, o.state, o.amount_total) for o in self.ordenes()]


@tagged('post_install', '-at_install')
class TestComoEstaDeclaradaLaRecotizacion(RecotizarCase):

    def test_nivel_categoria_grupos_y_apertura_a_agentes(self):
        spec = self.env['brian.herramientas']._todas()[HERRAMIENTA]
        self.assertEqual((spec['nivel'], spec['categoria'], spec['texto_externo'], spec['segura_con_adjuntos']),
                         ('construccion', 'ventas', False, True))
        self.assertTrue(spec['agentes'])
        self.assertFalse(spec['confirma'], 'no sale por el QR: no confirma la transacción por dentro')
        self.assertEqual(spec['grupos'], (('dcasa_zona_ataque.group_za_agente', 'sales_team.group_sale_manager',
                                           'base.group_system'),))
        self.assertEqual(spec['requeridos'], ['caso_id'])

    def test_cae_bajo_los_bloqueos_de_los_agentes_y_corre_como_agente(self):
        self.assertLessEqual(HERRAMIENTAS_DE_RECOTIZAR, self.la_zona())
        self.assertLessEqual(HERRAMIENTAS_DE_RECOTIZAR, self.env['brian.herramientas']._za_herramientas_propias())
        agentes = self.env['brian.agentes']
        self.assertLessEqual(HERRAMIENTAS_DE_RECOTIZAR, agentes._za_herramientas_con_cliente())
        self.assertLessEqual(HERRAMIENTAS_DE_RECOTIZAR, agentes._za_herramientas_de_cotizacion())
        # Lo de antes sigue donde estaba.
        self.assertLessEqual(AZ.HERRAMIENTAS_CON_CLIENTE, agentes._za_herramientas_con_cliente())

    def test_la_ven_los_agentes_y_gerencia_y_no_la_persona_ni_la_vendedora(self):
        for usuario in (self.agente_zona, self.agente_gerencia, self.agente_doble, self.persona_con_llave,
                        self.gerente, self.admin):
            self.assertIn(HERRAMIENTA, self.nombres(usuario), usuario.login)
        self.assertEqual(self.nombres(self.agente_doble), self.nombres(self.agente_zona))
        for usuario in (self.persona, self.vendedora, self.interno, self.caja):
            self.assertNotIn(HERRAMIENTA, self.nombres(usuario), usuario.login)
            resultado = self.herramientas(usuario).ejecutar(HERRAMIENTA, {'caso_id': self.caso.id})
            self.assertFalse(resultado['ok'], usuario.login)
            self.assertIn('no tienes permiso', resultado['error'])

    def test_no_se_agregaron_metodos_publicos(self):
        """Todo lo nuevo es privado (la lista blanca de ``dcasa_base`` no se toca)."""
        for modelo in ('dcasa.za.caso', 'brian.herramientas', 'brian.agentes'):
            publicos = [n for n in dir(type(self.env[modelo])) if 'recotiz' in n and not n.startswith('_')]
            self.assertEqual(publicos, [], modelo)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRehacerALosPreciosDeHoy(RecotizarCase):

    def test_rehace_la_de_juan_con_los_precios_de_hoy_y_deja_la_anterior_cancelada(self):
        vieja = self.cotizacion_de_juan((self.cama, 1), (self.colchon, 1))
        self.assertEqual((vieja.dcasa_origen, vieja.amount_untaxed, vieja.state), ('chatbot', 500.0, 'sent'))
        self.bajar(self.cama, 250.0)   # hoy el catálogo la vende más barata (la oferta)
        datos = self.rehacer(vieja)
        self.assertTrue(datos['rehecha'])
        nueva = self.env['sale.order'].browse(datos['cotizacion_nueva']['id'])
        self.assertNotEqual(nueva, vieja)
        # La nueva: de la Zona, con la vendedora del caso, en borrador y a los precios de hoy.
        self.assertEqual((nueva.state, nueva.dcasa_origen, nueva.dcasa_za_armada, nueva.user_id),
                         ('draft', 'zona', True, self.persona))
        self.assertEqual((nueva.partner_id, nueva.dcasa_za_caso_id, nueva.opportunity_id),
                         (self.partner, self.caso, self.lead))
        self.assertEqual([(lin.product_id, lin.product_uom_qty, lin.price_unit, lin.discount)
                          for lin in nueva.order_line], [(self.cama, 1.0, 250.0, 0.0), (self.colchon, 1.0, 200.0, 0.0)])
        self.assertEqual(nueva.amount_untaxed, 450.0)
        # La anterior: cancelada (no borrada) y con la nota de cuál la reemplazó; la nueva dice de cuál viene.
        self.assertEqual(vieja.state, 'cancel')
        self.assertTrue(vieja.exists())
        self.assertIn(nueva.name, ' '.join(vieja.message_ids.mapped('body')))
        self.assertIn(vieja.name, ' '.join(nueva.message_ids.mapped('body')))
        # Lo que se le cuenta al agente.
        self.assertEqual((datos['total_anterior_sin_itbms'], datos['total_hoy_sin_itbms'], datos['baja_sin_itbms']),
                         (500.0, 450.0, 50.0))
        self.assertEqual(datos['cotizacion_anterior']['numero'], vieja.name)
        self.assertEqual(datos['cotizacion_anterior']['estado'], 'cancel')
        self.assertEqual(datos['cotizacion_nueva']['total'], self.con_itbms(450))
        self.assertEqual(datos['caso_id'], self.caso.id)
        self.assertIn('enviar_cotizacion_por_qr', datos['siguiente'])

    def test_la_nueva_es_la_cotizacion_abierta_del_caso_y_sube_el_embudo(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        nueva = self.env['sale.order'].browse(self.rehacer(vieja)['cotizacion_nueva']['id'])
        self.caso.invalidate_recordset()
        self.assertEqual((self.caso.cotizacion_id, self.caso.etapa), (nueva, 'cotizado'))
        self.assertEqual(self.caso.cotizacion_total, nueva.amount_total)
        # Y es la que manda ``enviar_cotizacion_por_qr`` (la abierta del caso).
        self.assertEqual(self.caso._cotizaciones_abiertas().get(self.caso.id), nueva)

    def test_sale_con_origen_zona_y_no_entra_al_panel_de_cotizaciones_de_la_tienda(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        nueva = self.env['sale.order'].browse(self.rehacer(vieja)['cotizacion_nueva']['id'])
        datos = self.env['dcasa.tablero'].with_user(self.gerente).obtener_datos()
        Orden = self.env['sale.order']
        self.assertNotIn(nueva, Orden.search(datos['cotizaciones']['accion']['domain']))
        self.assertIn(nueva, Orden.search(datos['cotizaciones_en_linea']['accion']['domain']))
        self.assertNotIn(vieja, Orden.search(datos['cotizaciones']['accion']['domain']))

    def test_sin_orden_id_rehace_la_cotizacion_abierta_del_caso(self):
        vieja = self.cotizacion_de_juan((self.cama, 2))
        self.bajar(self.cama, 250.0)
        datos = self.rehacer()
        nueva = self.env['sale.order'].browse(datos['cotizacion_nueva']['id'])
        self.assertEqual((vieja.state, nueva.order_line.product_uom_qty, nueva.amount_untaxed), ('cancel', 2.0, 500.0))

    def test_tambien_rehace_la_que_armo_la_zona_con_su_envio(self):
        self.con_tarifa_aprobada()
        armada = self.bien(self.agente_zona, 'cotizar', {
            'caso_id': self.caso.id, 'lineas': self.lineas(self.cama), 'envio': {'lugar': 'Costa Inventada'}})
        vieja = self.env['sale.order'].browse(armada['id'])
        self.assertTrue(vieja.order_line.filtered('is_delivery'))
        self.bajar(self.cama, 250.0)
        datos = self.rehacer()
        nueva = self.env['sale.order'].browse(datos['cotizacion_nueva']['id'])
        self.assertNotEqual(nueva, vieja, 'siempre una nueva: la anterior queda como estaba, cancelada')
        self.assertEqual((vieja.state, nueva.dcasa_origen, nueva.dcasa_za_caso_id), ('cancel', 'zona', self.caso))
        self.assertTrue(nueva.order_line.filtered('is_delivery'), 'el envío se repite con la calculadora')
        self.assertEqual(self.env['sale.order'].search_count([
            ('dcasa_za_caso_id', '=', self.caso.id), ('state', 'in', ('draft', 'sent'))]), 1)

    def test_sin_descuentos_la_nueva_va_a_precio_de_catalogo_y_se_avisa(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        vieja.order_line.sudo().write({'discount': 10.0})   # alguien le dio un descuento
        self.assertEqual(vieja.amount_untaxed, 270.0)
        self.bajar(self.cama, 250.0)
        datos = self.rehacer(vieja)
        nueva = self.env['sale.order'].browse(datos['cotizacion_nueva']['id'])
        self.assertEqual(nueva.order_line.mapped('discount'), [0.0])
        self.assertEqual(nueva.amount_untaxed, 250.0)
        self.assertTrue(any('descuento' in aviso for aviso in datos['avisos_de_la_recotizacion']))

    def test_el_agente_nunca_recibe_las_existencias_en_numero(self):
        vieja = self.cotizacion_de_juan((self.colchon, 3))   # 3 colchones y solo hay 2 libres
        self.bajar(self.colchon, 150.0)
        datos = self.rehacer(vieja)
        for fila in datos['cotizacion_nueva']['lineas']:
            self.assertFalse({'existencias', 'unidades_reales'} & set(fila))
        for aviso in datos['cotizacion_nueva']['avisos']:
            self.assertFalse(any(letra.isdigit() for letra in aviso), aviso)
        self.assertNotIn('existencias', str(datos['cotizacion_anterior']))

    def test_queda_en_el_libro_y_en_la_bitacora_del_agente(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        datos = self.rehacer(vieja)
        accion = self.acciones(HERRAMIENTA, self.agente_zona)[:1]
        self.assertEqual((accion.estado, accion.canal, accion.agente), ('hecha', 'mcp', True))
        asiento = self.libro(self.caso, 'nota')[-1]
        self.assertEqual((asiento.canal, asiento.brian_accion_id), ('mcp', accion))
        self.assertIn(vieja.name, asiento.detalle)
        self.assertEqual(asiento.datos['orden_id'], datos['cotizacion_nueva']['id'])
        self.assertEqual(asiento.datos['anterior_id'], vieja.id)

    def test_una_persona_de_gerencia_tambien_puede(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        datos = self.rehacer(vieja, usuario=self.gerente)
        self.assertTrue(datos['rehecha'])
        self.assertEqual(self.env['sale.order'].browse(datos['cotizacion_nueva']['id']).user_id, self.persona)

    def test_hacerlo_dos_veces_la_segunda_no_hace_nada(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        nueva = self.env['sale.order'].browse(self.rehacer(vieja)['cotizacion_nueva']['id'])
        antes = self.estado_de_las_ordenes()
        datos = self.rehacer()   # sin orden_id: la abierta del caso, que ya es la nueva
        self.assertEqual((datos['rehecha'], datos['motivo']), (False, YA_TIENE_LOS_DE_HOY))
        self.assertEqual(datos['cotizacion_anterior']['numero'], nueva.name)
        self.sin_cambios(antes)
        self.assertEqual(nueva.state, 'draft')

    def test_la_nueva_sale_igual_que_la_que_arma_cotizar(self):
        """Paridad: lo que ``cotizar`` le pone a una cotización nueva (origen, vendedora, oportunidad, vigencia…) la
        nueva lo lleva igual. Si ``cotizar`` cambia lo que pone al crearla, esta prueba lo avisa."""
        otro = self.caso_de_persona('Otra Paridad', '61010077')
        por_cotizar = self.env['sale.order'].browse(self.bien(self.agente_zona, 'cotizar', {
            'caso_id': otro[3].id, 'lineas': self.lineas(self.cama)})['id'])
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        nueva = self.env['sale.order'].browse(self.rehacer(vieja)['cotizacion_nueva']['id'])
        for campo in ('origin', 'dcasa_origen', 'dcasa_za_armada', 'state', 'user_id', 'validity_date', 'pricelist_id'):
            self.assertEqual(nueva[campo], por_cotizar[campo], campo)
        self.assertEqual((nueva.opportunity_id, por_cotizar.opportunity_id), (self.lead, otro[2]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCuandoNoSeRehace(RecotizarCase):

    def test_si_ya_esta_a_los_precios_de_hoy_no_hay_nada_que_rehacer(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        antes = self.estado_de_las_ordenes()
        datos = self.rehacer(vieja)
        self.assertEqual((datos['rehecha'], datos['motivo']), (False, YA_TIENE_LOS_DE_HOY))
        self.assertIn(vieja.name, datos['por_que'])
        self.assertIn('No se cambió nada', datos['siguiente'])
        self.sin_cambios(antes)
        self.assertEqual(vieja.state, 'sent')

    def test_si_hoy_sale_mas_cara_no_se_rehace_y_la_anterior_sigue_como_estaba(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 350.0)   # se acabó la oferta: hoy sube
        antes = self.estado_de_las_ordenes()
        datos = self.rehacer(vieja)
        self.assertEqual((datos['rehecha'], datos['motivo']), (False, SALE_MAS_CARA))
        self.assertEqual((datos['total_anterior_sin_itbms'], datos['total_hoy_sin_itbms']), (300.0, 350.0))
        self.sin_cambios(antes)
        self.assertEqual((vieja.state, vieja.amount_untaxed), ('sent', 300.0))
        self.assertFalse(self.env['sale.order'].search_count([('dcasa_za_caso_id', '=', self.caso.id)]))

    def test_un_producto_sin_precio_vigente_se_dice_y_no_se_cotiza(self):
        vieja = self.cotizacion_de_juan((self.cama, 1), (self.colchon, 1))
        self.bajar(self.colchon, 0.0)
        antes = self.estado_de_las_ordenes()
        datos = self.rehacer(vieja)
        self.assertEqual((datos['rehecha'], datos['motivo']), (False, SIN_PRECIO_VIGENTE))
        self.assertEqual(datos['productos'], [self.colchon.display_name])
        self.assertIn(self.colchon.display_name, datos['por_que'])
        self.sin_cambios(antes)

    def test_un_producto_que_ya_no_se_vende_tampoco_se_cotiza(self):
        vieja = self.cotizacion_de_juan((self.cama, 1), (self.colchon, 1))
        self.bajar(self.cama, 250.0)
        self.colchon.sudo().sale_ok = False
        antes = self.estado_de_las_ordenes()
        datos = self.rehacer(vieja)
        self.assertEqual((datos['rehecha'], datos['motivo']), (False, SIN_PRECIO_VIGENTE))
        self.assertEqual(datos['productos'], [self.colchon.display_name])
        self.sin_cambios(antes)

    def test_la_de_una_vendedora_o_la_de_la_tienda_no_se_toca(self):
        de_vendedora = self.cotizacion(self.partner, self.lead)
        self.assertEqual(de_vendedora.dcasa_origen, 'vendedora')
        carrito = self.cotizacion(self.partner, self.lead)
        carrito.sudo().website_id = self.env['website'].search([], limit=1) \
            or self.env['website'].create({'name': "D'CASA prueba"})
        self.assertEqual(carrito.dcasa_origen, 'web')
        self.bajar(self.producto, 1.0)
        antes = self.estado_de_las_ordenes()
        for orden in (de_vendedora, carrito):
            mensaje = self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': self.caso.id, 'orden_id': orden.id})
            self.assertIn('no es de Juan ni de la Zona', mensaje)
        self.sin_cambios(antes)

    def test_una_con_pago_o_comprobante_encima_no_se_rehace(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        antes = self.estado_de_las_ordenes()
        with patch.object(type(self.env['sale.order']), '_dcasa_comprobantes_por_validar', lambda s: s):
            mensaje = self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': self.caso.id, 'orden_id': vieja.id})
        self.assertIn('comprobante de pago por validar', mensaje)
        self.sin_cambios(antes)
        # Un apartado (la tienda lo cobra) tampoco.
        if 'dcasa_apartado_vence' in vieja._fields:
            vieja.sudo().dcasa_apartado_vence = fields.Date.today() + timedelta(days=2)
            self.assertIn('apartado', self.mal(self.agente_zona, HERRAMIENTA, {
                'caso_id': self.caso.id, 'orden_id': vieja.id}))
            self.sin_cambios(antes)

    def test_una_confirmada_o_cancelada_no_se_rehace(self):
        confirmada = self.confirmada(self.cotizacion_de_juan((self.cama, 1)))
        cancelada = self.cotizacion_de_juan((self.cama, 1))
        cancelada.sudo()._action_cancel()
        self.bajar(self.cama, 250.0)
        for orden in (confirmada, cancelada):
            self.assertIn('ya no se puede cambiar', self.mal(self.agente_zona, HERRAMIENTA, {
                'caso_id': self.caso.id, 'orden_id': orden.id}))
        self.assertEqual(confirmada.state, 'sale')

    def test_sin_cotizacion_abierta_lo_dice(self):
        self.assertIn('no tiene una cotización abierta', self.mal(self.agente_zona, HERRAMIENTA, {
            'caso_id': self.caso.id}))

    def test_la_cotizacion_de_otro_cliente_o_de_otro_caso_no_se_toca(self):
        otro_partner, _conv, otro_lead, otro_caso = self.caso_de_persona('Otra Clienta', '61010093')
        ajena = self.cotizacion_de_juan((self.cama, 1), partner=otro_partner, lead=otro_lead)
        self.bajar(self.cama, 250.0)
        self.assertIn('no es de', self.mal(self.agente_zona, HERRAMIENTA, {
            'caso_id': self.caso.id, 'orden_id': ajena.id}))
        # De otro caso de la Zona (ya enlazada a él) tampoco.
        ajena.sudo().dcasa_za_caso_id = otro_caso
        self.assertIn('otro caso', self.mal(self.agente_zona, HERRAMIENTA, {
            'caso_id': self.caso.id, 'orden_id': ajena.id}))
        self.assertEqual((ajena.state, ajena.amount_untaxed), ('sent', 300.0))

    def test_un_cliente_sin_caso_abierto_no_se_cotiza(self):
        cerrado = self.caso_de_persona('Otra Cerrada', '61010094')[3]
        self.za.za_descartar(cerrado.id, 'otro')
        for caso_id in (cerrado.id, 999999999):
            self.assertEqual(self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': caso_id}), AZ.MENSAJE_SIN_CASO)
        for caso_id in ('x', True, 0, -5):
            self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': caso_id})

    def test_una_persona_que_tiene_el_caso_no_se_pisa(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        self.za.za_tomar(self.caso.id)
        self.assertIn(f'Lo atiende {self.persona.name}', self.mal(self.agente_zona, HERRAMIENTA, {
            'caso_id': self.caso.id, 'orden_id': vieja.id}))
        self.assertEqual(vieja.state, 'sent')

    def test_con_la_zona_o_los_agentes_pausados_no_escribe(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        self.ajustes._pausar(self.persona)
        self.assertEqual(self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': self.caso.id, 'orden_id': vieja.id}),
                         AZ.MENSAJE_PAUSA_DE_LA_ZONA)
        self.assertEqual(self.mal(self.agente_gerencia, HERRAMIENTA, {'caso_id': self.caso.id}),
                         AZ.MENSAJE_PAUSA_DE_LA_ZONA)
        self.ajustes._reanudar(self.gerente)
        self.pausar_agentes()
        self.assertIn('pausados', self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': self.caso.id}))
        self.assertEqual(vieja.state, 'sent')

    def test_todo_o_nada_si_algo_falla_a_la_mitad(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        self.bajar(self.cama, 250.0)
        antes = self.estado_de_las_ordenes()
        # El fallo es el esperado y queda anotado en el registro: se silencia para que el CI no lo cuente como error.
        with patch.object(type(self.env['sale.order']), '_action_cancel', side_effect=Exception('se cayó')), \
                mute_logger('odoo.addons.dcasa_brian.models.registro'):
            self.mal(self.agente_zona, HERRAMIENTA, {'caso_id': self.caso.id, 'orden_id': vieja.id})
        self.sin_cambios(antes)

    def test_una_cotizacion_sin_productos_no_se_rehace(self):
        vieja = self.cotizacion_de_juan((self.cama, 1))
        vieja.order_line.sudo().unlink()
        antes = self.estado_de_las_ordenes()
        self.assertIn('no tiene productos', self.mal(self.agente_zona, HERRAMIENTA, {
            'caso_id': self.caso.id, 'orden_id': vieja.id}))
        self.sin_cambios(antes)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRehacerConLaCampanaYElCombo(RecotizarCase):
    """El caso del reporte: Juan cotizó antes de la oferta (cama y colchón a su precio de lista, sin el combo) y hoy el
    catálogo vende el par al precio del combo de la campaña. Datos inventados."""

    def setUp(self):
        super().setUp()
        Campana = self.env['dcasa.campana']
        Campana._dcasa_tarifa_del_sitio()
        sitio = self.env.ref('website.default_website')
        tarifa = self.env['product.template']._dcasa_campana_tarifas(sitio)[:1]
        campana = Campana.search([('website_id', '=', sitio.id)]) or Campana.create({'website_id': sitio.id})
        hoy = fields.Date.context_today(campana)
        campana.write({'name': 'Oferta de Prueba', 'fecha_inicio': hoy - timedelta(days=1),
                       'fecha_fin': hoy + timedelta(days=1), 'dcasa_rebaja_combos': False})
        self.env.ref('base.group_user').write({
            'implied_ids': [Command.link(self.env.ref('product.group_product_pricelist').id)]})
        self.partner.sudo().property_product_pricelist = tarifa.id
        # La medida sale del nombre (el combo de la campaña es de una cama de UNA medida, con su colchón).
        self.cama.product_tmpl_id.sudo().write({
            'name': 'CAMA CIERRE DE PRUEBA KING', 'list_price': 400.0, 'dcasa_black_weekend': True,
            'dcasa_campana_precio': 385.0})
        self.colchon.product_tmpl_id.sudo().write({'name': 'COLCHON CIERRE DE PRUEBA KING', 'list_price': 280.0})

    def test_el_par_de_antes_de_la_oferta_pasa_al_precio_del_combo_de_hoy(self):
        vieja = self.cotizacion_de_juan((self.cama, 1), (self.colchon, 1))
        vieja.order_line.sudo().write({'dcasa_fecha_precio': fields.Datetime.now() - timedelta(days=5)})
        vieja.order_line._dcasa_reponer_precio()
        vieja._dcasa_recalcular_combos()
        self.assertEqual(vieja.amount_untaxed, 680.0, 'cotizada antes de la oferta: 400 + 280')
        # Gerencia pone el combo de la campaña: la cama y el colchón, a 600.
        respuesta = self.herramientas(self.gerencia).ejecutar('poner_combo_de_campana', {
            'cama': self.cama.default_code, 'precio': 600, 'colchones': self.colchon.default_code})
        self.assertTrue(respuesta['ok'], respuesta)
        datos = self.rehacer(vieja)
        self.assertTrue(datos['rehecha'], datos)
        nueva = self.env['sale.order'].browse(datos['cotizacion_nueva']['id'])
        self.assertEqual(nueva.amount_untaxed, 600.0, 'hoy: el combo de la oferta, como el catálogo')
        self.assertEqual((nueva.dcasa_origen, nueva.user_id, vieja.state), ('zona', self.persona, 'cancel'))
        self.assertEqual((datos['total_anterior_sin_itbms'], datos['total_hoy_sin_itbms']), (680.0, 600.0))
        self.assertEqual(sorted(nueva.order_line.product_id.ids), sorted((self.cama | self.colchon).ids))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRehacerUnComboDeOdoo(RecotizarCase):
    """Un combo de Odoo (la cabeza y sus piezas): se rehace con la misma elección de pieza."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.otro_colchon = cls.env['product.product'].create({
            'name': 'COLCHON OTRO DE PRUEBA', 'type': 'consu', 'list_price': 230.0, 'sale_ok': True,
            'taxes_id': [(6, 0, cls.itbms.ids)]})
        cls.grupo = cls.env['product.combo'].create([{'name': 'Colchón a elegir', 'combo_item_ids': [
            (0, 0, {'product_id': cls.colchon.id}), (0, 0, {'product_id': cls.otro_colchon.id})]}])
        cls.combo = cls.env['product.template'].create({
            'name': 'COMBO A ELEGIR DE PRUEBA', 'type': 'combo', 'list_price': 500.0, 'sale_ok': True,
            'taxes_id': [(6, 0, cls.itbms.ids)], 'combo_ids': [(6, 0, cls.grupo.ids)]})

    def test_el_combo_se_rehace_con_la_pieza_que_se_habia_escogido(self):
        vieja = self.env['sale.order'].with_user(self.juan).sudo().create({
            'partner_id': self.partner.id, 'opportunity_id': self.lead.id, 'user_id': False})
        vieja._dcasa_agregar_producto(
            self.combo.product_variant_id, 1, elecciones={self.grupo.id: self.otro_colchon.id})
        vieja.sudo().write({'state': 'sent'})
        self.assertEqual((vieja.dcasa_origen, len(vieja.order_line)), ('chatbot', 2))
        total_antes = vieja.amount_untaxed
        self.combo.sudo().list_price = 400.0
        datos = self.rehacer(vieja)
        self.assertTrue(datos['rehecha'], datos)
        nueva = self.env['sale.order'].browse(datos['cotizacion_nueva']['id'])
        self.assertEqual(vieja.state, 'cancel')
        self.assertEqual(nueva.order_line.mapped('product_id'),
                         self.combo.product_variant_id | self.otro_colchon, 'la cabeza y la pieza que escogió')
        self.assertEqual(len(nueva.order_line), 2)
        self.assertEqual((datos['total_anterior_sin_itbms'], datos['total_hoy_sin_itbms']), (total_antes, 400.0))
        self.assertEqual(sum(1 for fila in datos['cotizacion_nueva']['lineas'] if fila['es_pieza']), 1)
