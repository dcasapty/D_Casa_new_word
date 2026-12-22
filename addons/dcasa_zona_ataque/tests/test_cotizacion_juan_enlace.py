"""Las cotizaciones que arma Juan para un cliente que ya está en la Zona quedan enlazadas a su caso (pedido de la dueña,
2026-12-11, del reporte de Grok: «si el cliente vuelve por el oficial, la Zona no ve la cotización de Juan»).

Se enlaza (``dcasa_za_caso_id``) la cotización ABIERTA del CHATBOT que se armó DESPUÉS de que el cliente entró a la
Zona: su origen y su vendedora no cambian, las de la tienda y las de las vendedoras no se tocan, y el caso la cuenta
aunque Juan la haya armado con otra ficha del mismo cliente.

El Worker de Juan, la guardia de salida y la salud del QR van simulados: nada sale a internet.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models.cotizacion_juan_enlace import PARAMETRO_ENLACE
from .common import AHORA
from .test_cierre_comun import CierreCase


class EnlaceCase(CierreCase):

    def setUp(self):
        # De fábrica está apagado (lo decide la dueña): aquí se prueba encendido.
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_ENLACE, '1')
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso = self.caso_de_persona('Clienta Enlace', '61011001')
        self.Orden = self.env['sale.order']

    def de_juan(self, partner=None, lead=None, estado='sent', **valores):
        """Una cotización como la arma Juan: la crea su usuario técnico (origen «Chatbot») y queda enviada."""
        orden = self.Orden.with_user(self.juan).sudo().with_context(mail_create_nosubscribe=True).create({
            'partner_id': (partner or self.partner).id, 'opportunity_id': (lead or self.lead).id, 'user_id': False,
            'order_line': [Command.create({'product_id': self.cama.id, 'product_uom_qty': 1})], **valores})
        if estado == 'sent':
            orden.sudo().write({'state': 'sent'})
        return orden

    def libro(self, caso, tipo=None):
        dominio = [('caso_id', '=', caso.id)] + ([('tipo', '=', tipo)] if tipo else [])
        return self.Evento.sudo().search(dominio, order='id')

    def juan_ligo(self, orden, conv=None):
        """Lo que hace Juan al terminar de armar la cotización en una conversación (``_juan_cotizar``)."""
        return (conv or self.oficial)._ligar_cotizacion(orden)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaCotizacionDeJuanQuedaEnlazada(EnlaceCase):

    def test_al_armarla_juan_queda_enlazada_al_caso_sin_cambiar_su_origen(self):
        orden = self.de_juan()
        self.assertFalse(orden.dcasa_za_caso_id)
        self.juan_ligo(orden)
        self.assertEqual(orden.dcasa_za_caso_id, self.caso)
        self.assertEqual((orden.dcasa_origen, orden.create_uid, orden.state), ('chatbot', self.juan, 'sent'))
        self.assertFalse(orden.dcasa_za_armada, 'no la armó la Zona: sigue siendo del chatbot')
        self.assertFalse(orden.user_id, 'su vendedora no cambia')
        self.assertIn(orden, self.caso.orden_ids)
        asiento = self.libro(self.caso, 'nota')[-1]
        self.assertTrue(asiento.datos['enlazada_de_juan'])
        self.assertIn(orden.name, asiento.detalle)

    def test_el_caso_la_ve_y_la_cuenta(self):
        orden = self.de_juan()
        self.juan_ligo(orden)
        self.caso.invalidate_recordset()
        self.assertEqual((self.caso.cotizacion_id, self.caso.cotizacion_total), (orden, orden.amount_total))
        tarjeta = self.Caso.with_user(self.persona).za_tarjeta(self.caso.id)
        self.assertEqual((tarjeta['cotizacion']['id'], tarjeta['valor']), (orden.id, round(orden.amount_total, 2)))

    def test_es_de_la_zona_en_lo_que_ve_el_agente(self):
        """El «es_de_la_zona» de las ventas de ``ver_caso`` (el que Grok veía en falso)."""
        orden = self.de_juan()
        self.juan_ligo(orden)
        extras = self.env['brian.herramientas']._za_extras_del_caso(self.caso)
        (fila,) = [v for v in extras['ventas'] if v['id'] == orden.id]
        self.assertTrue(fila['es_de_la_zona'])

    def test_si_juan_la_reutiliza_no_se_enlaza_dos_veces(self):
        orden = self.de_juan()
        self.juan_ligo(orden)
        self.juan_ligo(orden)
        enlaces = [a for a in self.libro(self.caso, 'nota') if (a.datos or {}).get('enlazada_de_juan')]
        self.assertEqual(len(enlaces), 1)
        self.assertEqual(orden.dcasa_za_caso_id, self.caso)

    def test_con_otra_ficha_del_mismo_cliente_y_otra_oportunidad_el_caso_igual_la_ve(self):
        """El duplicado: la cotización quedó con la ficha de su chat y otra oportunidad, no con las del caso. Se enlaza
        por la ficha del chat del caso y el caso la cuenta; su oportunidad no se pisa."""
        duplicada = self.env['res.partner'].create({'name': 'Clienta Enlace (chat)'})
        otra_oportunidad = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': 'Otra oportunidad', 'type': 'opportunity', 'partner_id': duplicada.id})
        self.oficial.sudo().partner_id = duplicada
        orden = self.de_juan(partner=duplicada, lead=otra_oportunidad)
        self.caso.invalidate_recordset()
        self.assertFalse(self.caso.cotizacion_id, 'sin el enlace el caso no la contaba: valor en cero')
        self.assertEqual(self.caso._za_enlazar_cotizaciones_de_juan(), orden)
        self.caso.invalidate_recordset()
        self.assertEqual(orden.dcasa_za_caso_id, self.caso)
        self.assertEqual((self.caso.cotizacion_id, self.caso.cotizacion_total), (orden, orden.amount_total))
        self.assertEqual(orden.opportunity_id, otra_oportunidad, 'su oportunidad no se pisa')

    def test_el_mantenimiento_enlaza_las_que_ya_estaban(self):
        orden = self.de_juan()
        self.assertFalse(orden.dcasa_za_caso_id)
        self.caso._sincronizar()
        self.assertEqual(orden.dcasa_za_caso_id, self.caso)
        self.assertEqual(self.caso.etapa, 'cotizado', 'y el caso sube a «Cotizado», como antes')

    def test_la_ficha_del_caso_trae_la_enlazada(self):
        orden = self.de_juan()
        self.juan_ligo(orden)
        self.assertEqual(self.caso._za_cotizaciones_de_la_ficha(), orden)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoQueNoSeEnlaza(EnlaceCase):

    def test_la_de_una_vendedora_o_la_de_la_tienda_no_se_toca(self):
        de_vendedora = self.cotizacion(self.partner, self.lead)
        carrito = self.cotizacion(self.partner, self.lead)
        carrito.sudo().website_id = self.env['website'].search([], limit=1) \
            or self.env['website'].create({'name': "D'CASA prueba"})
        for orden in (de_vendedora, carrito):
            self.juan_ligo(orden)
            self.caso._sincronizar()
            self.assertFalse(orden.dcasa_za_caso_id, orden.dcasa_origen)
        self.assertEqual((de_vendedora.dcasa_origen, carrito.dcasa_origen), ('vendedora', 'web'))

    def test_la_que_estaba_abierta_antes_de_entrar_a_la_zona_es_la_cotizacion_muerta_y_no_se_enlaza(self):
        antes = self.de_juan()
        self.env.cr.execute('UPDATE sale_order SET create_date = %s WHERE id = %s',
                            [fields.Datetime.now() - timedelta(days=3), antes.id])
        antes.invalidate_recordset(['create_date'])
        self.juan_ligo(antes)
        self.caso._sincronizar()
        self.assertFalse(antes.dcasa_za_caso_id)
        despues = self.de_juan()
        self.caso._sincronizar()
        self.assertEqual(despues.dcasa_za_caso_id, self.caso)

    def test_la_cancelada_la_bloqueada_o_la_confirmada_no_se_enlazan(self):
        cancelada = self.de_juan()
        cancelada.sudo()._action_cancel()
        confirmada = self.confirmada(self.de_juan())
        for orden in (cancelada, confirmada):
            self.juan_ligo(orden)
            self.caso._sincronizar()
            self.assertFalse(orden.dcasa_za_caso_id, orden.state)

    def test_la_de_un_cliente_sin_caso_abierto_o_de_otro_cliente_no_se_enlaza(self):
        otro_partner, otro_chat, otro_lead = self.cliente('Cliente Sin Caso', '61011002', temperatura=CRM.CALIENTE)[:3]
        sin_caso = self.de_juan(partner=otro_partner, lead=otro_lead)
        self.juan_ligo(sin_caso, otro_chat)
        self.assertFalse(sin_caso.dcasa_za_caso_id)
        # Un caso cerrado tampoco.
        cerrado = self.caso_de_persona('Otra Cerrada', '61011003')
        self.za.za_descartar(cerrado[3].id, 'otro')
        del_cerrado = self.de_juan(partner=cerrado[0], lead=cerrado[2])
        self.juan_ligo(del_cerrado, cerrado[1])
        cerrado[3]._sincronizar()
        self.assertFalse(del_cerrado.dcasa_za_caso_id)
        # Una de otro cliente no se le enlaza a este caso, ni en el mantenimiento.
        ajena = self.de_juan(partner=otro_partner, lead=otro_lead)
        self.caso._sincronizar()
        self.assertFalse(ajena.dcasa_za_caso_id)

    def test_la_que_ya_es_de_otro_caso_no_se_pisa(self):
        otro = self.caso_de_persona('Otra Clienta', '61011004')[3]
        orden = self.de_juan()
        orden.sudo().dcasa_za_caso_id = otro
        self.juan_ligo(orden)
        self.assertEqual(orden.dcasa_za_caso_id, otro)

    def test_de_fabrica_esta_apagado_y_se_enciende_con_el_parametro_del_sistema(self):
        self.env['ir.config_parameter'].sudo().search([('key', '=', PARAMETRO_ENLACE)]).unlink()
        self.assertFalse(self.caso._za_enlace_de_juan_encendido(), 'sin parámetro, apagado: lo decide la dueña')
        orden = self.de_juan()
        self.juan_ligo(orden)
        self.caso._sincronizar()
        self.assertFalse(orden.dcasa_za_caso_id)
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_ENLACE, '1')
        self.caso._sincronizar()
        self.assertEqual(orden.dcasa_za_caso_id, self.caso)
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_ENLACE, '0')
        orden2 = self.de_juan()
        self.juan_ligo(orden2)
        self.assertFalse(orden2.dcasa_za_caso_id)

    def test_si_enlazar_falla_la_cotizacion_de_juan_sigue_en_pie(self):
        orden = self.de_juan()
        # El fallo es el esperado y queda anotado en el registro: se silencia para que el CI no lo cuente como error.
        with patch.object(type(self.caso), '_za_enlazar_cotizaciones_de_juan', side_effect=Exception('se cayó')), \
                mute_logger('odoo.addons.dcasa_zona_ataque.models.conversacion'):
            lead = self.juan_ligo(orden)
        self.assertEqual((orden.state, orden.opportunity_id), ('sent', lead or self.lead))
        self.assertFalse(orden.dcasa_za_caso_id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoQueImplicaElEnlace(EnlaceCase):
    """Lo que la marca del caso ya hacía con cualquier venta de la Zona (y que ahora alcanza a la de Juan)."""

    def test_cotizar_sin_orden_id_actualiza_la_ultima_abierta_del_caso_aunque_sea_la_de_juan(self):
        orden = self.de_juan()
        self.juan_ligo(orden)
        datos = self.por_el_mcp(self.persona).za_cotizar(self.caso.id, self.lineas((self.colchon, 1)))
        self.assertEqual(datos['id'], orden.id, 'es la última sin confirmar de este caso')
        self.assertEqual(orden.dcasa_origen, 'chatbot', 'y no cambia de origen')

    def test_si_se_paga_se_cierra_el_caso_como_venta_de_la_zona(self):
        orden = self.de_juan()
        self.juan_ligo(orden)
        factura = self.facturada(self.confirmada(orden))
        self.cobra_caja(factura)
        self.entregar_avisos()
        self.caso.invalidate_recordset()
        self.assertEqual(self.caso.etapa, 'cerrado')
        self.assertEqual(orden.dcasa_origen, 'chatbot', 'sigue siendo del chatbot')
        self.assertTrue(self.caso.entrega_id, 'la venta no tenía vendedora y aun así alguien coordina la entrega')
        self.assertEqual(orden.user_id, self.caso.entrega_id)
