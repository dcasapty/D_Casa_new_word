"""El caso, el embudo, los libros y el mantenimiento."""
from datetime import timedelta

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AHORA, ZaCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCaso(ZaCase):

    def test_abrir_un_caso_deja_el_ingreso_y_la_ruta(self):
        partner, conv, lead, caso = self.cliente_de_la_zona()
        self.assertEqual((caso.etapa, caso.abierto, caso.atiende), ('nuevo', True, 'espera'))
        self.assertEqual(caso.name, 'Marta Zona · Nuevo')
        self.assertEqual(lead.sudo().dcasa_za_caso_id, caso)
        self.assertEqual((conv.dcasa_za_caso_id, conv.dcasa_za_corte), (caso, fields.Datetime.now()))
        self.assertFalse(conv.dcasa_za_oculta, 'el chat oficial sigue a la vista: lo posterior es lo que se esconde')
        self.assertEqual(set(self.Evento.search([('caso_id', '=', caso.id)]).mapped('tipo')), {'ingreso', 'asignacion'})

    def test_un_solo_caso_abierto_por_cliente_y_por_oportunidad(self):
        partner, conv, lead, caso = self.cliente_de_la_zona()
        self.assertEqual(self.pasar(partner, conv, lead), caso, 'abrirlo otra vez devuelve el mismo')
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id)]), 1)
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.Caso.sudo().create({'partner_id': partner.id, 'motivo_ingreso': 'caliente'})
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            otro = self.Partner.create({'name': 'Otra Ficha'})
            self.Caso.sudo().create({'partner_id': otro.id, 'lead_id': lead.id, 'motivo_ingreso': 'caliente'})

    def test_cerrado_el_caso_el_cliente_puede_tener_otro(self):
        partner, conv, lead, caso = self.cliente_de_la_zona()
        caso._terminar('perdido', motivo='no_le_interesa')
        nuevo = self.pasar(partner, conv, lead)
        self.assertNotEqual(nuevo, caso)
        self.assertTrue(nuevo.abierto)

    def test_el_embudo_no_retrocede_y_guarda_la_fecha_de_cada_etapa(self):
        _p, _c, _l, caso = self.cliente_de_la_zona()
        self.assertTrue(caso._subir_a('contactado'))
        self.assertEqual(caso.contactado_en, fields.Datetime.now())
        self.assertFalse(caso._subir_a('nuevo'))
        self.assertFalse(caso._subir_a('contactado'))
        self.assertTrue(caso._subir_a('cotizado'))
        self.assertEqual(caso.etapa, 'cotizado')
        self.assertFalse(caso._subir_a('respondio'), 'no baja de cotizado a respondió')
        self.assertEqual(self.Evento.search_count([('caso_id', '=', caso.id), ('tipo', '=', 'etapa')]), 2)

    def test_terminar_libera_el_candado_y_cierra_el_embudo(self):
        _p, _c, _l, caso = self.cliente_de_la_zona()
        caso.write({'reclamado_por': self.persona.id, 'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=10),
                    'espera_persona': True})
        self.assertTrue(caso._terminar('perdido', usuario=self.persona, motivo='compro_en_otro_lado', nota='Ya compró'))
        self.assertEqual((caso.etapa, caso.abierto, caso.motivo_perdida, caso.perdido_en),
                         ('perdido', False, 'compro_en_otro_lado', fields.Datetime.now()))
        self.assertFalse(caso.reclamado_por or caso.espera_persona)
        self.assertFalse(caso._terminar('perdido'), 'ya estaba cerrado')
        with self.assertRaises(UserError):
            caso._error_si_cerrado()

    def test_el_libro_y_la_ruta_no_se_editan_ni_se_borran(self):
        _p, _c, _l, caso = self.cliente_de_la_zona()
        evento = self.Evento.search([('caso_id', '=', caso.id)], limit=1)
        ruta = self.Ruta.search([('caso_id', '=', caso.id)], limit=1)
        for registro in (evento, ruta):
            with self.assertRaises(UserError):
                registro.write({'detalle': 'cambiado'})
            with self.assertRaises(UserError):
                registro.sudo().unlink()
        self.assertEqual(self.Ruta.search_count([('caso_id', '=', caso.id), ('hito', '=', 'entro_zona')]), 1)
        self.assertFalse(self.Ruta._anotar(caso.partner_id, 'entro_zona', None, caso), 'un hito una sola vez por caso')

    def test_el_mantenimiento_cierra_el_caso_si_la_oportunidad_se_gano_o_se_perdio(self):
        _p, _c, lead, caso = self.cliente_de_la_zona()
        otro_partner, otra_conv, otro_lead, otro_caso = self.cliente_de_la_zona('Ana Perdida', '61005002')
        lead.action_set_won()
        otro_lead.action_set_lost()
        self.assertEqual(self.Caso._cron_mantenimiento(), 2)
        self.assertEqual((caso.etapa, otro_caso.etapa), ('cerrado', 'perdido'))
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'venta')]).canal, 'sistema')

    def test_el_mantenimiento_sube_a_cotizado_si_se_cotizo_despues_del_pase(self):
        partner, _c, lead, caso = self.cliente_de_la_zona()
        with freeze_time('2026-12-07 15:30:00'):
            orden = self.cotizacion(partner, lead)
            # ``create_date`` es la hora de la base, no la del reloj congelado de la prueba
            self.env.cr.execute('UPDATE sale_order SET create_date = %s WHERE id = %s',
                                [fields.Datetime.now(), orden.id])
            orden.invalidate_recordset(['create_date'])
            self.assertEqual(caso.cotizacion_id, orden)
            self.assertEqual(caso.cotizacion_total, orden.amount_total)
            self.assertEqual(self.Caso._cron_mantenimiento(), 1)
        self.assertEqual(caso.etapa, 'cotizado')

    def test_los_casos_nuevos_se_reparten_parejo_entre_las_personas(self):
        casos = [self.cliente_de_la_zona(f'Cliente {n}', f'6100510{n}')[3] for n in range(4)]
        personas = [c.persona_id for c in casos]
        self.assertEqual({self.persona, self.persona2}, set(personas))
        self.assertEqual(personas.count(self.persona), 2, personas)

    def test_la_firma_cae_en_el_equipo_si_no_hay_vendedora(self):
        partner, conv, lead = self.cliente('Sin Vendedora', '61005103', horas=30)
        lead.user_id = False
        caso = self.pasar(partner, conv, lead)
        self.assertEqual(caso.firma, self.ajustes.nombre_publico)
        self.assertIn('equipo', caso.firma.lower())

    def test_la_puntuacion_ordena_por_valor_e_interes(self):
        p1, c1, l1 = self.cliente('Caro Frio', '61005104', temperatura=CRM.FRIO, horas=30)
        p2, c2, l2 = self.cliente('Barato Caliente', '61005105', temperatura=CRM.CALIENTE, horas=30)
        p3, c3, l3 = self.cliente('Nada Frio', '61005106', temperatura=CRM.FRIO, horas=30)
        caros = self.cotizacion(p1, l1)
        caros.order_line.write({'price_unit': 5000.0, 'product_uom_qty': 3})
        barato = self.cotizacion(p2, l2)
        barato.order_line.price_unit = 10.0
        casos = self.pasar(p1, c1, l1) | self.pasar(p2, c2, l2) | self.pasar(p3, c3, l3)
        puntos = {c.partner_id: c.puntuacion for c in casos}
        self.assertGreater(puntos[p1], puntos[p3])
        self.assertGreater(puntos[p2], puntos[p3])
        self.assertGreater(puntos[p1], puntos[p2], 'el valor pesa igual que el interés: lo que más cotizó va primero')
