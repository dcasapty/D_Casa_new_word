"""Los filtros de la cola como en Conversaciones (auditoría del 19 dic, P0-1) y las cifras de arriba (E4, E5, E17).

* ``za_cola(filtros=[...])``: varios a la vez, combinados con Y; sin ninguno, TODOS (también la persona de la Zona);
  cada conteo dice cuántos quedarían si se prende ese filtro además de los que ya están.
* ``filtro`` (un texto) se sigue aceptando: lo mandan las herramientas del MCP y la ráfaga.
* La cifra «esperan respuesta» de arriba no cambia con el buscador ni con los filtros.
* «cotizado hoy» suma solo lo que armó la Zona; «cierran hoy», las ventanas que cierran antes de la medianoche.
* «contestó hace…» sale de lo último que escribió el CLIENTE, no de lo nuestro ni de la hora del pase.
"""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre import CierreDeVentaCase

TEXTO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFiltrosCombinables(CierreDeVentaCase):

    def setUp(self):
        super().setUp()
        p1, c1, l1 = self.cliente('Ana Mía Caliente', '61019001', temperatura=CRM.CALIENTE, horas=30)
        p2, c2, l2 = self.cliente('Beto Mío Frío', '61019002', temperatura=CRM.FRIO, horas=30)
        p3, c3, l3 = self.cliente('Cata De Pilar', '61019003', temperatura=CRM.CALIENTE, horas=30)
        p4, c4, l4 = self.cliente('Dani Libre', '61019004', temperatura=CRM.FRIO, horas=30)
        self.ana = self.pasar(p1, c1, l1, persona=self.persona)
        self.beto = self.pasar(p2, c2, l2, persona=self.persona)
        self.cata = self.pasar(p3, c3, l3, persona=self.persona2)
        self.dani = self.pasar(p4, c4, l4, persona=self.env['res.users'])
        # Ana y Cata contestaron por el QR: esperan respuesta.
        for caso, quien in ((self.ana, self.persona), (self.cata, self.persona2)):
            self.Caso.with_user(quien).za_enviar(caso.id, TEXTO)
            self.del_cliente(caso.conversacion_id, 'Sí, dime', minutos=1)

    def ids(self, usuario=None, **kw):
        return {fila['id'] for fila in self.Caso.with_user(usuario or self.persona).za_cola(limite=100, **kw)['casos']}

    def test_sin_filtros_la_persona_ve_a_todos(self):
        cola = self.Caso.with_user(self.persona).za_cola()
        self.assertEqual({f['id'] for f in cola['casos']}, {self.ana.id, self.beto.id, self.cata.id, self.dani.id})
        self.assertEqual((cola['filtro'], cola['filtros'], cola['total']), ('todos', [], 4))
        self.assertEqual(self.ids(filtros=[]), self.ids(filtro='todos'))
        self.assertEqual(self.ids(filtros=['todos']), self.ids(), '«todos» no filtra')

    def test_los_filtros_se_combinan_con_y(self):
        self.assertEqual(self.ids(filtros=['mios']), {self.ana.id, self.beto.id})
        self.assertEqual(self.ids(filtros=['respondieron']), {self.ana.id, self.cata.id})
        self.assertEqual(self.ids(filtros=['mios', 'respondieron']), {self.ana.id}, 'Míos + Esperan')
        self.assertEqual(self.ids(filtros=['respondieron', 'mios', 'calientes']), {self.ana.id})
        self.assertEqual(self.ids(filtros=['mios', 'libres']), set(), 'nadie es mío y libre a la vez')
        cola = self.Caso.with_user(self.persona).za_cola(filtros=['respondieron', 'mios'])
        self.assertEqual(cola['filtros'], ['mios', 'respondieron'], 'sin repetidos y en el orden de siempre')
        self.assertIsNone(cola['filtro'], 'con varios no hay un solo nombre')
        self.assertEqual(self.Caso.with_user(self.persona).za_cola(filtros=['mios'])['filtro'], 'mios')

    def test_los_conteos_siguen_a_la_seleccion(self):
        sin = self.Caso.with_user(self.persona).za_cola()['conteos']
        self.assertEqual((sin['mios'], sin['respondieron'], sin['calientes'], sin['libres']), (2, 2, 2, 1))
        con = self.Caso.with_user(self.persona).za_cola(filtros=['mios'])['conteos']
        self.assertEqual((con['mios'], con['respondieron'], con['calientes'], con['libres'], con['todos']),
                         (2, 1, 1, 0, 2), 'cuántos quedarían si se prende cada uno además de «Míos»')

    def test_el_texto_de_siempre_sigue_sirviendo_para_el_mcp(self):
        self.assertEqual(self.ids(filtro='mios'), {self.ana.id, self.beto.id})
        self.assertEqual(self.Caso.with_user(self.persona).za_cola('respondieron')['filtro'], 'respondieron')
        herramienta = self.env['brian.herramientas'].with_user(self.gerente)
        cola = herramienta._h_cola_de_ataque(limite=10, filtro='respondieron')
        self.assertEqual((cola['filtro'], cola['total']), ('respondieron', 2))

    def test_filtros_que_no_sirven_dan_un_error_claro(self):
        za = self.Caso.with_user(self.persona)
        for llamada in (lambda: za.za_cola(filtros=['nada']), lambda: za.za_cola(filtros='mios'),
                        lambda: za.za_cola(filtros=[1]), lambda: za.za_cola(filtros=['mios'] * 20),
                        lambda: za.za_cola(filtro='mios', filtros=['mios'])):
            with self.assertRaises(UserError):
                llamada()

    def test_la_cifra_de_arriba_no_cambia_con_el_buscador_ni_con_los_filtros(self):
        za = self.Caso.with_user(self.persona)
        self.assertEqual(za.za_cola()['encabezado']['esperan'], 2)
        self.assertEqual(za.za_cola(filtros=['libres'])['encabezado']['esperan'], 2)
        buscado = za.za_cola(texto='Beto')
        self.assertEqual(([f['id'] for f in buscado['casos']], buscado['conteos']['respondieron']), ([self.beto.id], 0))
        self.assertEqual(buscado['encabezado']['esperan'], 2, 'buscar no cambia «2 esperan respuesta»')

    def test_contesto_hace_cuenta_lo_que_escribio_el_cliente(self):
        """Beto escribió por el oficial hace 30 h y entró a la Zona ahora: «contestó hace 30 h», no «hace un momento».
        Y lo que le mandamos después no cuenta."""
        self.Caso.with_user(self.persona).za_enviar(self.beto.id, TEXTO)
        fila = next(f for f in self.Caso.with_user(self.persona).za_cola()['casos'] if f['id'] == self.beto.id)
        cuando = fields.Datetime.from_string(fila['ultimo_del_cliente_en'].replace('T', ' ').rstrip('Z')[:19])
        self.assertLessEqual(cuando, fields.Datetime.now() - timedelta(hours=29))
        ana = next(f for f in self.Caso.with_user(self.persona).za_cola()['casos'] if f['id'] == self.ana.id)
        self.assertEqual(ana['ultimo_del_cliente'], 'Sí, dime')
        self.assertEqual(fields.Datetime.from_string(ana['ultimo_del_cliente_en'].replace('T', ' ').rstrip('Z')[:19]),
                         (fields.Datetime.now() + timedelta(minutes=1)).replace(microsecond=0))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)   # 10:00 a. m. en Panamá
class TestLasCifrasDeArriba(CierreDeVentaCase):

    def test_cotizado_hoy_es_solo_lo_que_armo_la_zona(self):
        _partner, _conv, lead, caso = self.caso_de_persona()
        de_la_zona = self.cotizada(caso)
        # Una cotización de la vendedora ligada al mismo caso NO es de la Zona.
        de_la_vendedora = self.env['sale.order'].sudo().create({
            'partner_id': caso.partner_id.id, 'opportunity_id': lead.id, 'dcasa_za_caso_id': caso.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 2})]})
        self.assertFalse(de_la_vendedora.dcasa_za_armada)
        self.assertEqual(self.za.za_cola()['encabezado']['cotizado_hoy'], round(de_la_zona.amount_untaxed, 2))

    def test_cierran_hoy_son_las_ventanas_que_cierran_antes_de_medianoche(self):
        # Escribió hace 20 h (cierra hoy a las 2 p. m.), hace 2 h (cierra mañana) y hace 30 h (ya cerró).
        for nombre, celular, horas in (('Hoy Cierra', '61019101', 20), ('Mañana Cierra', '61019102', 2),
                                       ('Ya Cerró', '61019103', 30)):
            partner, conv, lead = self.cliente(nombre, celular, temperatura=CRM.CALIENTE, horas=horas)
            self.pasar(partner, conv, lead, persona=self.persona)
        self.assertEqual(self.za.za_cola()['encabezado']['cierran_hoy'], 1)
