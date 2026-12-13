"""Descartar a un cliente de la Zona anula sus cotizaciones abiertas sin pagar (decisión del dueño, 2026-12-12): las
que armó la Zona y las que armó Juan, ligadas al cliente o a su caso, en borrador o enviadas, sin pagos ni anticipos. Se
cancelan con el flujo normal de Odoo (estado «cancelado», nunca se borran) con una nota que dice el motivo y quién, y un
asiento en el libro del caso. No se toca nada más: otros clientes, la cotización de una vendedora de tienda, la compra
de la tienda en línea, un pedido confirmado o pagado, una factura, un comprobante por validar. Un problema con una
cotización nunca impide descartar. El MCP (``descartar_lead``, ``registrar_resultado`` perdida) hace lo mismo porque
pasa por la misma puerta (``za_descartar``).

Los datos de las pruebas son inventados; el Worker, la guardia de salida y el PDF van simulados."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.addons.dcasa_conversaciones.models.sale_origen import hoy_en_panama
from odoo.tests import tagged

from .common import AHORA
from .comun_agentes_za_cierre import AgenteCierreCase
from .test_comprobante import SALUDO, ComprobanteCase

LOGGER = 'odoo.addons.dcasa_zona_ataque.models.descarte_cotizaciones'


class DescarteCase(AgenteCierreCase):
    """``self.caso`` (Marta Cierre, de ``self.persona``) y otro cliente aparte con sus propias cotizaciones."""

    def setUp(self):
        super().setUp()
        self.Orden = self.env['sale.order']
        self.partner2, _conv2, self.lead2, self.caso2 = self.caso_de_persona('Otra Clienta', '61012002')

    def de_juan(self, partner=None, lead=None, estado='sent', **valores):
        """Una cotización como la arma Juan: la crea su usuario técnico (origen «Chatbot») y queda enviada."""
        orden = self.Orden.with_user(self.juan).sudo().with_context(mail_create_nosubscribe=True).create({
            'partner_id': (partner or self.partner).id, 'opportunity_id': (lead or self.lead).id, 'user_id': False,
            'order_line': [Command.create({'product_id': self.cama.id, 'product_uom_qty': 1})], **valores})
        if estado == 'sent':
            orden.sudo().write({'state': 'sent'})
        return orden

    def de_la_zona(self, caso=None, *productos):
        """Una cotización de borrador armada por la Zona; el turno queda libre (para que actúe un agente)."""
        caso = caso or self.caso
        orden = self.cotizada(caso, *(productos or (self.cama,)))
        self.soltar(caso)
        return orden

    def de_una_vendedora(self, partner=None, lead=None, **valores):
        return self.cotizacion(partner or self.partner, lead or self.lead, **valores)

    def estados(self, *ordenes):
        return [orden.state for orden in ordenes]

    def libro(self, caso, tipo):
        return self.Evento.sudo().search([('caso_id', '=', caso.id), ('tipo', '=', tipo)], order='id')

    def notas(self, orden):
        return ' '.join(str(m.body or '') for m in orden.message_ids)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSeAnulanLasCotizacionesAbiertas(DescarteCase):

    def test_la_persona_descarta_y_se_anulan_las_de_la_zona_y_las_de_juan(self):
        zona, juan = self.cotizada(self.caso), self.de_juan()
        self.assertEqual((zona.dcasa_origen, juan.dcasa_origen), ('zona', 'chatbot'))
        self.assertEqual(self.estados(zona, juan), ['draft', 'sent'])
        resultado = self.za.za_descartar(self.caso.id, 'compro_en_otro_lado')
        self.assertEqual(self.estados(zona, juan), ['cancel', 'cancel'], 'el estado «cancelado» de Odoo')
        self.assertTrue(zona.exists() and juan.exists(), 'nunca se borran')
        self.assertEqual(self.caso.etapa, 'perdido')
        self.assertCountEqual(resultado['cotizaciones_anuladas'], [zona.name, juan.name])
        self.assertEqual(resultado['cotizaciones_sin_anular'], [])
        self.assertIn(zona.name, resultado['resultado'])
        self.assertIn(juan.name, resultado['resultado'])

    def test_cada_cotizacion_lleva_la_nota_con_el_motivo_y_quien(self):
        zona, juan = self.cotizada(self.caso), self.de_juan()
        self.za.za_descartar(self.caso.id, 'no_le_interesa')
        for orden in (zona, juan):
            texto = self.notas(orden)
            self.assertIn('Pamela Zona', texto)
            self.assertIn('descartó al cliente', texto)
            self.assertIn('No le interesa', texto)
            self.assertIn('No se borró', texto)

    def test_el_libro_del_caso_lo_dice(self):
        zona, juan = self.cotizada(self.caso), self.de_juan()
        self.za.za_descartar(self.caso.id, 'numero_equivocado')
        self.assertTrue(self.libro(self.caso, 'descarte'))
        asiento = self.libro(self.caso, 'nota')[-1]
        self.assertEqual(asiento.usuario_id, self.persona)
        self.assertIn('Número equivocado', asiento.detalle)
        self.assertIn(zona.name, asiento.detalle)
        self.assertCountEqual(asiento.datos['anuladas'], [zona.name, juan.name])
        self.assertEqual(asiento.datos['motivo'], 'numero_equivocado')

    def test_sin_cotizaciones_solo_descarta(self):
        resultado = self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual((resultado['resultado'], resultado['cotizaciones_anuladas']), ('Descartado.', []))
        self.assertFalse(self.libro(self.caso, 'nota'), 'sin nada que anular no se anota nada de más')
        self.assertEqual(self.caso.etapa, 'perdido')

    def test_una_de_juan_ligada_por_la_oportunidad_aunque_sea_de_otra_ficha_tambien_se_anula(self):
        otra_ficha = self.env['res.partner'].create({'name': 'Marta Cierre (duplicada)', 'phone': '+507 6101-9999'})
        juan = self.de_juan(partner=otra_ficha, lead=self.lead)
        enlazada = self.de_juan(partner=otra_ficha, lead=self.lead2)   # otra oportunidad, pero enlazada al caso
        enlazada.sudo().write({'dcasa_za_caso_id': self.caso.id})
        self.za.za_descartar(self.caso.id, 'duplicado')
        self.assertEqual(self.estados(juan, enlazada), ['cancel', 'cancel'])

    def test_vale_para_cualquier_motivo_de_descarte(self):
        motivos = ('no_le_interesa', 'compro_en_otro_lado', 'numero_equivocado', 'duplicado', 'otro')
        for numero, motivo in enumerate(motivos):
            with self.subTest(motivo):
                _partner, _conv, _lead, caso = self.caso_de_persona(f'Motivo {numero}', f'6102{numero:04d}')
                orden = self.de_la_zona(caso)
                self.Caso.with_user(self.persona).za_descartar(caso.id, motivo)
                self.assertEqual((orden.state, caso.etapa), ('cancel', 'perdido'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoQueNoSeToca(DescarteCase):

    def test_otros_clientes_no_se_tocan(self):
        suyas = (self.cotizada(self.caso), self.de_juan())
        de_otro = (self.de_la_zona(self.caso2), self.de_juan(partner=self.partner2, lead=self.lead2))
        self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(self.estados(*suyas), ['cancel', 'cancel'])
        self.assertEqual(self.estados(*de_otro), ['draft', 'sent'], 'el otro cliente sigue con las suyas')
        self.assertTrue(self.caso2.abierto)

    def test_la_cotizacion_de_una_vendedora_de_tienda_no_se_toca_ni_ligada_al_caso(self):
        zona = self.cotizada(self.caso)   # primero: «cotizar» rearma la última abierta ligada al caso
        vendedora = self.de_una_vendedora()
        ligada = self.de_una_vendedora()
        # La Zona la mandó o la cobró: queda ligada al caso, pero sigue siendo de la tienda.
        ligada.sudo().write({'dcasa_za_caso_id': self.caso.id})
        self.assertEqual((vendedora.dcasa_origen, ligada.dcasa_origen), ('vendedora', 'vendedora'))
        self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(zona.state, 'cancel')
        self.assertEqual(self.estados(vendedora, ligada), ['draft', 'draft'])

    def test_un_pedido_confirmado_no_se_toca_ni_su_factura(self):
        confirmada = self.confirmada(self.cotizada(self.caso))
        factura = self.facturada(confirmada)
        abierta = self.cotizada(self.caso)    # otra cotización nueva (la anterior ya es un pedido)
        self.assertNotEqual(abierta, confirmada)
        self.soltar(self.caso)
        self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual((confirmada.state, abierta.state), ('sale', 'cancel'))
        self.assertEqual(factura.state, 'posted', 'una factura no se toca')
        self.assertEqual(confirmada.invoice_status, 'invoiced')

    def test_la_compra_de_la_tienda_en_linea_no_se_toca(self):
        sitio = self.env['website'].search([], limit=1)
        self.assertTrue(sitio, 'la prueba necesita un sitio web')
        web = self.Orden.create({
            'partner_id': self.partner.id, 'opportunity_id': self.lead.id, 'website_id': sitio.id,
            'order_line': [Command.create({'product_id': self.cama.id, 'product_uom_qty': 1})]})
        self.assertEqual(web.dcasa_origen, 'web')
        self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(web.state, 'draft')

    def test_una_bloqueada_no_se_toca(self):
        zona = self.de_la_zona()
        self.env.cr.execute('UPDATE sale_order SET locked = true WHERE id = %s', [zona.id])
        zona.invalidate_recordset(['locked'])
        self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(zona.state, 'draft')

    def test_con_un_pago_en_curso_no_se_anula_y_se_dice(self):
        con_pago, sin_pago = self.de_la_zona(self.caso), self.de_juan()
        proveedor = self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'amount': con_pago.amount_total, 'currency_id': con_pago.currency_id.id, 'partner_id': self.partner.id,
            'reference': 'ZA-DESCARTE-1', 'sale_order_ids': [Command.set(con_pago.ids)], 'state': 'pending'})
        resultado = self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(con_pago.state, 'draft', 'ya se está cobrando: no se toca')
        self.assertEqual(sin_pago.state, 'cancel')
        self.assertEqual(resultado['cotizaciones_anuladas'], [sin_pago.name])
        self.assertEqual([f['numero'] for f in resultado['cotizaciones_sin_anular']], [con_pago.name])
        self.assertIn('pago', resultado['cotizaciones_sin_anular'][0]['por_que'])
        self.assertEqual(self.caso.etapa, 'perdido', 'el cliente se descarta igual')
        self.assertIn(con_pago.name, self.libro(self.caso, 'nota')[-1].detalle)

    def test_un_apartado_no_se_toca(self):
        if 'dcasa_apartado_vence' not in self.Orden._fields:
            self.skipTest('el apartado es de website_dcasa')
        apartado = self.de_juan()
        apartado.sudo().write({'dcasa_apartado_vence': hoy_en_panama() + timedelta(days=3)})
        self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(apartado.state, 'sent')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnProblemaNuncaImpideDescartar(DescarteCase):

    def test_si_una_cotizacion_no_se_puede_anular_se_descarta_igual_y_se_dice(self):
        mala, buena = self.de_la_zona(), self.de_juan()
        original = type(mala)._action_cancel

        def cancelar(ordenes):
            if mala in ordenes:
                raise ValueError('falla de prueba')
            return original(ordenes)

        with self.assertLogs(LOGGER, level='ERROR'), patch.object(type(mala), '_action_cancel', cancelar):
            resultado = self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(self.caso.etapa, 'perdido')
        self.assertEqual((mala.state, buena.state), ('draft', 'cancel'))
        self.assertEqual(resultado['cotizaciones_anuladas'], [buena.name])
        self.assertEqual([f['numero'] for f in resultado['cotizaciones_sin_anular']], [mala.name])

    def test_si_ni_se_pueden_buscar_las_cotizaciones_se_descarta_igual(self):
        orden = self.de_la_zona()
        with self.assertLogs(LOGGER, level='ERROR'), patch.object(
                type(self.caso), '_za_cotizaciones_por_anular', side_effect=ValueError('falla de prueba')):
            resultado = self.za.za_descartar(self.caso.id, 'otro')
        self.assertEqual(self.caso.etapa, 'perdido')
        self.assertEqual((orden.state, resultado['cotizaciones_anuladas']), ('draft', []))

    def test_descartar_dos_veces_sigue_diciendo_que_ya_esta_cerrado(self):
        self.de_la_zona()
        self.za.za_descartar(self.caso.id, 'otro')
        with self.assertRaisesRegex(Exception, 'ya está cerrado'):
            self.za.za_descartar(self.caso.id, 'otro')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElComprobantePorValidarNoSeTocaAlDescartar(ComprobanteCase):

    def test_con_un_comprobante_en_caja_la_cotizacion_no_se_anula(self):
        _partner, _conv, _lead, caso = self.caso_de_persona('Con Comprobante', '61012003')
        con_comprobante = self.cotizada(caso)
        self.za.za_enviar(caso.id, SALUDO)
        mensaje = self.del_cliente_con_comprobante(caso)
        self.a_caja(caso, mensaje, con_comprobante)
        otra = self.env['sale.order'].with_user(self.juan).sudo().create({
            'partner_id': caso.partner_id.id, 'opportunity_id': caso.lead_id.id, 'user_id': False,
            'order_line': [Command.create({'product_id': self.cama.id, 'product_uom_qty': 1})]})
        resultado = self.za.za_descartar(caso.id, 'otro')
        self.assertEqual(con_comprobante.state, 'draft', 'Caja todavía tiene que validar o rechazar ese pago')
        self.assertEqual(otra.state, 'cancel')
        self.assertEqual([f['numero'] for f in resultado['cotizaciones_sin_anular']], [con_comprobante.name])
        self.assertIn('comprobante', resultado['cotizaciones_sin_anular'][0]['por_que'])
        self.assertEqual(caso.etapa, 'perdido')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElAgenteDelMcpHaceLoMismo(DescarteCase):

    def test_descartar_lead_con_motivo_claro_anula_y_lo_dice(self):
        zona = self.de_la_zona()
        juan = self.de_juan()
        datos = self.bien(self.agente_zona, 'descartar_lead', {
            'caso_id': self.caso.id, 'motivo': 'no_le_interesa', 'nota': 'Dijo: ya no me interesa, gracias'})
        self.assertEqual(self.estados(zona, juan), ['cancel', 'cancel'])
        self.assertCountEqual(datos['cotizaciones_anuladas'], [zona.name, juan.name])
        self.assertIn('anuladas', datos['mensaje'])
        self.assertIn(zona.name, datos['mensaje'])
        asiento = self.libro(self.caso, 'nota')[-1]
        self.assertEqual((asiento.usuario_id, asiento.canal), (self.agente_zona, 'mcp'))
        self.assertIn(self.agente_zona.name, self.notas(zona))

    def test_con_permiso_de_una_persona_tambien(self):
        zona = self.de_la_zona()
        pedido = self.correr(self.agente_zona, 'descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro'})
        self.assertTrue(pedido.get('requiere_confirmacion'), pedido)
        self.assertEqual(zona.state, 'draft', 'mientras nadie lo permite no se anula nada')
        self.assertIn('se anulan sus cotizaciones abiertas sin pagar', pedido['resumen'])
        self.herramientas(self.persona).confirmar_de_agente(pedido['accion_id'])
        self.assertEqual(zona.state, 'cancel')

    def test_registrar_resultado_perdida_pasa_por_la_misma_puerta(self):
        zona = self.de_la_zona()
        self.bien_con_permiso(self.agente_zona, 'registrar_resultado', {
            'caso_id': self.caso.id, 'etapa': 'perdida', 'motivo': 'compro_en_otro_lado'})
        self.assertEqual((self.caso.etapa, zona.state), ('perdido', 'cancel'))

    def test_el_mensaje_de_la_herramienta_dice_lo_que_no_se_anulo(self):
        con_pago = self.de_la_zona()
        proveedor = self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'amount': con_pago.amount_total, 'currency_id': con_pago.currency_id.id, 'partner_id': self.partner.id,
            'reference': 'ZA-DESCARTE-2', 'sale_order_ids': [Command.set(con_pago.ids)], 'state': 'pending'})
        datos = self.bien(self.agente_zona, 'descartar_lead', {
            'caso_id': self.caso.id, 'motivo': 'no_le_interesa', 'nota': 'Dijo que no le interesa'})
        self.assertIn('ya se estaban cobrando', datos['mensaje'])
        self.assertIn(con_pago.name, datos['mensaje'])
        self.assertEqual(con_pago.state, 'draft')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLosContadoresBajan(DescarteCase):

    def en_linea(self):
        """«Cotizaciones del chatbot, la web y la Zona» del Inicio: cuántas y cuáles."""
        lista = self.env['dcasa.tablero'].with_user(self.gerencia)._lista_de_cotizaciones(
            hoy_en_panama(), en_linea=True)
        return lista['cantidad'], {fila['nombre'] for fila in lista['filas']}

    def por_vencer(self):
        datos = self.herramientas(self.gerencia).ejecutar('cotizaciones_que_vencen', {'dias': 30})['datos']
        return {c['numero'] for c in datos['cotizaciones']}

    def test_el_inicio_y_cotizaciones_que_vencen_ya_no_las_cuentan(self):
        zona, juan = self.cotizada(self.caso), self.de_juan()
        ajena = self.de_la_zona(self.caso2)
        antes, nombres = self.en_linea()
        self.assertTrue({zona.name, juan.name, ajena.name} <= nombres)
        self.assertTrue({juan.name} <= self.por_vencer())
        self.soltar(self.caso)
        self.za.za_descartar(self.caso.id, 'compro_en_otro_lado')
        despues, nombres = self.en_linea()
        self.assertEqual(despues, antes - 2, 'bajaron las dos que se anularon')
        self.assertTrue({ajena.name} <= nombres, 'la del otro cliente sigue contando')
        self.assertFalse({zona.name, juan.name} & nombres)
        self.assertNotIn(juan.name, self.por_vencer())

    def test_el_valor_cotizado_del_caso_y_la_cola_ya_no_la_cuentan(self):
        self.cotizada(self.caso)
        self.caso.invalidate_recordset()
        self.assertGreater(self.caso.cotizacion_total, 0)
        antes = self.Caso.with_user(self.admin).za_cola(filtro='cotizacion', limite=100)['conteos']['cotizacion']
        self.soltar(self.caso)
        self.za.za_descartar(self.caso.id, 'otro')
        self.caso.invalidate_recordset()
        self.assertEqual(self.caso.cotizacion_total, 0.0, 'el valor en juego del caso ya no cuenta lo anulado')
        self.assertFalse(self.caso.cotizacion_id)
        despues = self.Caso.with_user(self.admin).za_cola(filtro='cotizacion', limite=100)['conteos']['cotizacion']
        self.assertEqual(despues, antes - 1)

    def test_el_cliente_descartado_no_vuelve_a_la_cola_por_su_cotizacion(self):
        """Sofía pasa a la cola a quien tiene una cotización sin pagar: una anulada ya no cuenta como «cotización sin
        pagar» del cliente (``_cotizaciones_abiertas`` solo mira borrador y enviada)."""
        self.de_juan()
        self.de_la_zona()
        self.za.za_descartar(self.caso.id, 'no_le_interesa')
        self.assertEqual(self.Caso.sudo().browse(self.caso.id)._cotizaciones_abiertas(), {})
