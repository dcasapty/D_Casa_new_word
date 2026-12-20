"""En qué quedó cada caso (decisión del dueño, 2026-12-19; caso real 2698): «✅ Compró» solo con el pago, las
cotizaciones viejas reemplazadas por la compra, «Compró» a mano solo de una persona, «❌ Perdido» con las reglas de
siempre y «⏰ Volver a escribir el…» que esconde el caso de la cola hasta su día."""
from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .test_cierre_comun import CierreCase

ANTES_DEL_PASE = '2026-12-01 15:00:00'
PASE = '2026-12-03 15:00:00'
COMPRA = '2026-12-05 15:00:00'
DESPUES = '2026-12-05 16:00:00'


class DesenlaceCase(CierreCase):

    def maria(self, celular='61077001'):
        """Como el caso 2698: una cotización VIEJA (enviada, sin pagar) de antes del pase, y el caso abierto."""
        with freeze_time(ANTES_DEL_PASE):
            partner, conv, lead = self.cliente('MARIA DESENLACE', celular, temperatura=CRM.CALIENTE)
            vieja = self.cotizacion(partner, lead)
            vieja.sudo().write({'state': 'sent'})
        with freeze_time(PASE):
            caso = self.pasar(partner, conv, lead, motivo='cotizacion', persona=self.persona)
        return partner, conv, lead, caso, vieja

    def venta_de_la_vendedora(self, partner, pagar=True):
        """Una venta NUEVA que armó otra vendedora (sin oportunidad), confirmada y facturada; con ``pagar``, Caja la
        cobra sin que la regla del 2026-12-18 la vea (como un cobro de antes de esa regla)."""
        with freeze_time(COMPRA):
            nueva = self.env['sale.order'].create({
                'partner_id': partner.id, 'user_id': self.vendedora2.id,
                'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
            self.confirmada(nueva)
            factura = self.facturada(nueva)
            if pagar:
                self.cobra_caja_sin_que_la_zona_lo_vea(factura)
        return nueva, factura

    def mantenimiento(self):
        with freeze_time(DESPUES):
            return self.Caso._cron_mantenimiento()


@tagged('post_install', '-at_install')
class TestCompro(DesenlaceCase):

    def test_maria_ya_compro_con_otra_vendedora_y_el_caso_se_cierra_solo(self):
        partner, conv, _lead, caso, vieja = self.maria()
        with freeze_time(ANTES_DEL_PASE):
            otro, _c, otro_lead = self.cliente('OTRA CLIENTE', '61077002')
            ajena = self.cotizacion(otro, otro_lead)
        nueva, factura = self.venta_de_la_vendedora(partner)
        with freeze_time('2026-12-05 15:30:00'):
            posterior = self.cotizacion(partner, self.env['crm.lead'])   # una que armaron DESPUÉS de comprar
        caso.invalidate_recordset()
        self.assertTrue(caso.abierto, 'el cobro no lo vio la regla del 18 dic: queda para la red de seguridad')
        self.mantenimiento()
        caso.invalidate_recordset()
        self.assertEqual((caso.etapa, caso.desenlace), ('cerrado', D.COMPRO))
        self.assertEqual((caso.compro_orden_id, caso.vendio_id, caso.vendio_por), (nueva, self.vendedora2, 'vendedora'))
        self.assertFalse(caso.compro_a_mano)
        # La cotización vieja se canceló (no se borró) con su nota; las demás, intactas.
        self.assertEqual(vieja.state, 'cancel')
        notas = ' '.join(vieja.message_ids.mapped('body'))
        self.assertIn(f'Reemplazada por {nueva.name} (ya compró)', notas)
        self.assertEqual(ajena.state, 'draft', 'la cotización de otro cliente no se toca')
        self.assertEqual(posterior.state, 'draft', 'una cotización hecha después de la compra no se toca')
        self.assertEqual(nueva.state, 'sale', 'la venta confirmada no se toca')
        # El crédito de la vendedora no cambia y la Zona no se queda con nada que sus reglas no le dieran.
        self.assertEqual(nueva.user_id, self.vendedora2)
        self.assertEqual(factura.invoice_user_id, self.vendedora2)
        self.assertFalse(nueva.dcasa_za_caso_id)
        self.assertFalse(self.env['dcasa.za.atribucion'].sudo().search_count(
            [('move_id', '=', factura.id), ('estado', '=', 'activa')]))
        # La pantalla y Conversaciones lo dicen igual.
        desenlace = caso.with_user(self.persona)._za_desenlace_como_dict()
        self.assertIn(desenlace['etiqueta'], ('✅ Compró', '🚚 En entrega', '📦 Entregado'))
        self.assertEqual((desenlace['orden'], desenlace['vendio']), (nueva.name, self.vendedora2.name))
        self.assertEqual(desenlace['ayuda'], D.AYUDA)
        conv.invalidate_recordset()
        self.assertEqual((conv.desenlace, conv.desenlace_orden_id), (D.COMPRO, nueva))
        evento = self.Evento.sudo().search([('caso_id', '=', caso.id), ('tipo', '=', 'cierre')])
        self.assertIn(nueva.name, evento.detalle)

    def test_es_idempotente_y_cuenta_lo_que_hizo(self):
        partner, _conv, _lead, caso, _vieja = self.maria()
        self.venta_de_la_vendedora(partner)
        with freeze_time(DESPUES):
            primera = self.Caso._za_cerrar_por_compras()
            segunda = self.Caso._za_cerrar_por_compras(caso)
        self.assertEqual((primera['cerrados'], primera['cotizaciones_canceladas'], primera['errores']), (1, 1, 0))
        self.assertEqual((segunda['revisados'], segunda['cerrados']), (0, 0))
        self.assertEqual(self.Evento.sudo().search_count([('caso_id', '=', caso.id), ('tipo', '=', 'cierre')]), 1)

    def test_sin_pago_el_caso_sigue_abierto(self):
        partner, _conv, _lead, caso, vieja = self.maria()
        self.venta_de_la_vendedora(partner, pagar=False)
        self.mantenimiento()
        caso.invalidate_recordset()
        self.assertTrue(caso.abierto)
        self.assertFalse(caso.desenlace)
        self.assertEqual(vieja.state, 'sent')

    def test_una_compra_de_antes_del_pase_no_lo_cierra(self):
        with freeze_time(ANTES_DEL_PASE):
            partner, conv, lead = self.cliente('CLIENTE DE ANTES', '61077003')
            vieja = self.confirmada(self.cotizacion(partner, lead))
            self.cobra_caja_sin_que_la_zona_lo_vea(self.facturada(vieja))
        with freeze_time(PASE):
            caso = self.pasar(partner, conv, lead, persona=self.persona)
        self.mantenimiento()
        caso.invalidate_recordset()
        self.assertTrue(caso.abierto)

    def test_la_regla_del_18_dic_tambien_deja_el_desenlace(self):
        """El cobro que sí ve la regla «venta pagada con el caso abierto» (cierre_pago.py) cierra el caso como antes y,
        además, deja quién vendió y cancela la cotización vieja."""
        partner, _conv, _lead, caso, vieja = self.maria()
        with freeze_time(COMPRA):
            nueva = self.env['sale.order'].create({
                'partner_id': partner.id, 'user_id': self.vendedora2.id,
                'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
            self.confirmada(nueva)
            self.cobra_caja(self.facturada(nueva))
        caso.invalidate_recordset()
        self.assertEqual((caso.etapa, caso.desenlace, caso.compro_orden_id), ('cerrado', D.COMPRO, nueva))
        self.assertEqual(nueva.user_id, self.vendedora2, 'la venta de la vendedora sigue siendo suya')
        self.assertEqual(vieja.state, 'cancel')


@tagged('post_install', '-at_install')
class TestAMano(DesenlaceCase):

    def test_compro_a_mano_solo_una_persona_y_con_nota(self):
        _partner, _conv, _lead, caso, vieja = self.maria()
        agente = self.por_el_mcp(self.agente)
        with freeze_time(DESPUES):
            with self.assertRaises(AccessError):
                agente.za_marcar_desenlace(caso.id, D.COMPRO, nota='ya pagó')
            with self.assertRaises(UserError):
                self.za.za_marcar_desenlace(caso.id, D.COMPRO)
            respuesta = self.za.za_marcar_desenlace(caso.id, D.COMPRO, nota='Pagó en tienda con Naylin')
        caso.invalidate_recordset()
        self.assertEqual((caso.etapa, caso.desenlace, caso.compro_a_mano), ('cerrado', D.COMPRO, True))
        self.assertEqual((caso.desenlace_por_id, caso.desenlace_nota), (self.persona, 'Pagó en tienda con Naylin'))
        self.assertEqual(respuesta['desenlace']['etiqueta'], '✅ Compró')
        self.assertEqual(vieja.state, 'sent', 'sin saber con qué venta compró, ninguna cotización se cancela')

    def test_perdido_con_las_reglas_de_descartar(self):
        _partner, _conv, _lead, caso, _vieja = self.maria()
        agente = self.por_el_mcp(self.agente)
        with freeze_time(DESPUES):
            with self.assertRaises(UserError):
                agente.za_marcar_desenlace(caso.id, D.PERDIDO, motivo='duplicado', nota='repetido')
            with self.assertRaises(UserError):
                agente.za_marcar_desenlace(caso.id, D.PERDIDO, motivo='no_le_interesa')
            respuesta = agente.za_marcar_desenlace(caso.id, D.PERDIDO, motivo='no_le_interesa',
                                                   nota='Dijo que ya no quiere la cama')
        caso.invalidate_recordset()
        self.assertEqual((caso.etapa, caso.desenlace, caso.motivo_perdida), ('perdido', D.PERDIDO, 'no_le_interesa'))
        self.assertEqual(respuesta['desenlace']['etiqueta'], '❌ Perdió interés')

    def test_un_desenlace_que_no_existe(self):
        _partner, _conv, _lead, caso, _vieja = self.maria()
        with freeze_time(DESPUES), self.assertRaises(UserError):
            self.za.za_marcar_desenlace(caso.id, 'ganado')


@tagged('post_install', '-at_install')
class TestVolverAEscribir(DesenlaceCase):

    def ids_de_la_cola(self, **kw):
        return [fila['id'] for fila in self.za.za_cola(filtro=kw.pop('filtro', 'todos'), **kw)['casos']]

    def test_se_esconde_hasta_su_dia_y_vuelve_sola(self):
        _partner, _conv, _lead, caso, _vieja = self.maria()
        with freeze_time(DESPUES):
            with self.assertRaises(UserError):
                self.za.za_marcar_desenlace(caso.id, D.VOLVER, fecha='2026-12-01')   # ya pasó
            respuesta = self.za.za_marcar_desenlace(caso.id, D.VOLVER, fecha='2026-12-10', nota='Cobra el 10')
            self.assertEqual(respuesta['desenlace']['clave'], D.VOLVER)
            self.assertEqual(respuesta['desenlace']['etiqueta'], '⏰ Volver a escribir el 10/12/2026')
            self.assertNotIn(caso.id, self.ids_de_la_cola())
            cola = self.za.za_cola(filtro='volver')
            self.assertEqual([fila['id'] for fila in cola['casos']], [caso.id])
            self.assertEqual((cola['filtro'], cola['para_volver']), ('volver', 1))
            self.assertIn(caso.id, self.ids_de_la_cola(texto='MARIA'), 'buscándolo por nombre sí aparece')
        caso.invalidate_recordset()
        self.assertEqual((caso.proximo_paso, caso.desenlace, caso.abierto), ('Cobra el 10', D.VOLVER, True))
        # El 10 a las 9:00 a. m. de Panamá ya volvió (el mantenimiento le quita la marca).
        with freeze_time('2026-12-10 14:00:00'):
            self.assertIn(caso.id, self.ids_de_la_cola())
            self.Caso._cron_mantenimiento()
        caso.invalidate_recordset()
        self.assertFalse(caso.dormido)
        self.assertFalse(caso.desenlace)

    def test_si_el_cliente_escribe_vuelve_antes(self):
        _partner, conv, _lead, caso, _vieja = self.maria()
        with freeze_time(DESPUES):
            self.za.za_marcar_desenlace(caso.id, D.VOLVER, fecha='2026-12-20')
            self.del_cliente(conv, '¿Todavía tienen la cama?')
            caso.invalidate_recordset()
            self.assertFalse(caso.dormido)
            self.assertIn(caso.id, self.ids_de_la_cola())

    def test_seguir_lo_devuelve_ya(self):
        _partner, _conv, _lead, caso, _vieja = self.maria()
        with freeze_time(DESPUES):
            self.za.za_marcar_desenlace(caso.id, D.VOLVER, fecha='2026-12-20')
            self.za.za_marcar_desenlace(caso.id, 'seguir')
            self.assertIn(caso.id, self.ids_de_la_cola())


@tagged('post_install', '-at_install')
class TestLoQueVenLosAgentes(DesenlaceCase):

    def test_la_ficha_y_la_cola_dicen_en_que_quedo(self):
        partner, _conv, _lead, caso, _vieja = self.maria()
        self.venta_de_la_vendedora(partner)
        self.mantenimiento()
        Herramientas = self.env['brian.herramientas'].with_user(self.persona)
        with freeze_time(DESPUES):
            ficha = Herramientas._h_ficha_del_caso(caso.id)['ficha']
        desenlace = ficha['caso']['desenlace']
        self.assertEqual(desenlace['clave'], D.COMPRO)
        self.assertEqual(desenlace['vendio'], 'Una vendedora')
        self.assertIn('se cierra solo', desenlace['que_hacer'])


@tagged('post_install', '-at_install')
class TestReglasDelDesenlace(DesenlaceCase):

    def test_las_reglas_puras(self):
        self.assertEqual(D.estado_de_entrega([]), None)
        self.assertEqual(D.estado_de_entrega(['cancel']), None)
        self.assertEqual(D.estado_de_entrega(['done', 'assigned']), D.EN_ENTREGA)
        self.assertEqual(D.estado_de_entrega(['done', 'cancel']), D.ENTREGADO)
        self.assertEqual(D.etiqueta(D.COMPRO, D.ENTREGADO), '📦 Entregado')
        self.assertEqual(D.etiqueta(D.COMPRO, D.EN_ENTREGA), '🚚 En entrega')
        self.assertEqual(D.quien_vendio(True, True), 'web')
        self.assertEqual(D.quien_vendio(False, False), 'vendedora')
        with freeze_time(DESPUES):
            from odoo import fields
            ahora = fields.Datetime.now()
            momento, error = D.leer_fecha_de_volver('2026-12-10', ahora)
            self.assertFalse(error)
            self.assertEqual(str(momento), '2026-12-10 13:00:00', '8:00 a. m. de Panamá')
            self.assertTrue(D.leer_fecha_de_volver('mañana', ahora)[1])
            self.assertTrue(D.leer_fecha_de_volver('2028-01-01', ahora)[1])
