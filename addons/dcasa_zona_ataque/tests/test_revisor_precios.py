"""El revisor de precios del borrador (pedido de la dueña, 2026-12-11): marca el precio de un mensaje que no coincide
con la cotización del cliente ni con el catálogo de hoy, ANTES de mandarlo. Solo lee: no escribe ni corrige."""
from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tests.common import BaseCase

from ..models import precios_texto as T
from ..models.revisor_precios import HERRAMIENTAS_DEL_REVISOR, montos_del_borrador
from .common import AHORA
from .comun_agentes_za import AgenteZaCase
from .test_cierre_comun import CierreCase


@tagged('post_install', '-at_install')
class TestLosMontosDelBorrador(BaseCase):
    """Lo que el texto dice (piezas puras): cada monto con la forma de su ITBMS."""

    def test_cada_monto_con_su_forma(self):
        self.assertEqual(
            montos_del_borrador('La cama $159.99 + ITBMS, el combo $171.19 con ITBMS y el envío $25.'),
            [(159.99, T.MAS), (171.19, T.CON), (25.0, None)])

    def test_sin_repetir_y_en_el_orden_en_que_salen(self):
        self.assertEqual(montos_del_borrador('$50 + ITBMS, $50 + ITBMS, $30 + ITBMS, $50'),
                         [(50.0, T.MAS), (30.0, T.MAS), (50.0, None)])

    def test_el_precio_normal_junto_al_de_campana(self):
        self.assertEqual(montos_del_borrador('$99.99 + ITBMS (el normal es $159.99)'),
                         [(99.99, T.MAS), (159.99, T.MAS)])

    def test_sin_montos(self):
        for texto in ('', None, 'Hola, ¿qué cama buscas?', 'Son 100 dólares'):
            self.assertEqual(montos_del_borrador(texto), [], texto)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRevisarLosPreciosDeUnBorrador(CierreCase):

    def setUp(self):
        super().setUp()
        self.partner, _conv, self.lead, self.caso = self.caso_de_persona()
        self.con_cama = f'${self.con_itbms(300.0):,.2f}'

    def revisar(self, texto):
        return self.caso._za_revisar_precios(texto)

    def problemas(self, texto):
        return [(fila['monto'], fila['problema']) for fila in self.revisar(texto)['montos']]

    def test_los_precios_del_catalogo_bien_dichos_pasan(self):
        self.assertGreater(self.tasa, 0)
        for texto in ('La cama cuesta $300.00 + ITBMS', f'La cama te queda en {self.con_cama} con ITBMS'):
            revision = self.revisar(texto)
            self.assertTrue(revision['ok'], texto)
            self.assertEqual((revision['montos'][0]['coincide'], revision['montos'][0]['con_que']), (True, 'catalogo'))
            self.assertEqual(revision['avisos'], [])

    def test_un_precio_que_no_existe_se_marca_con_el_porque(self):
        revision = self.revisar('La cama te queda en $123.45 con ITBMS')
        self.assertFalse(revision['ok'])
        fila = revision['montos'][0]
        self.assertEqual((fila['monto'], fila['coincide'], fila['con_que'], fila['problema']),
                         ('$123.45', False, None, 'no_existe'))
        self.assertIn('buscar_productos_za', fila['aviso'])
        self.assertEqual(revision['avisos'], [fila['aviso']])

    def test_un_precio_que_existe_pero_con_el_itbms_cruzado_se_marca(self):
        self.assertEqual(self.problemas('La cama te queda en $300.00 con ITBMS'), [('$300.00', 'itbms_cruzado')])
        self.assertEqual(self.problemas(f'La cama cuesta {self.con_cama} + ITBMS'), [(self.con_cama, 'itbms_cruzado')])

    def test_un_precio_del_sistema_que_no_dice_su_itbms_se_marca(self):
        for texto in ('La cama cuesta $300.00', 'La cama cuesta $300.00 sin ITBMS', f'Te queda en {self.con_cama}'):
            revision = self.revisar(texto)
            self.assertFalse(revision['ok'], texto)
            self.assertEqual(revision['montos'][0]['problema'], 'sin_itbms', texto)
            self.assertTrue(revision['montos'][0]['coincide'], texto)
            self.assertIn('ITBMS', revision['montos'][0]['aviso'])

    def test_marca_solo_lo_que_esta_mal_entre_varios_precios(self):
        texto = f'La cama $300.00 + ITBMS, el colchón $123.45 + ITBMS y el combo {self.con_cama} con ITBMS'
        self.assertEqual(self.problemas(texto), [('$300.00', None), ('$123.45', 'no_existe'), (self.con_cama, None)])
        self.assertFalse(self.revisar(texto)['ok'])
        self.assertEqual(len(self.revisar(texto)['avisos']), 1)

    def test_el_precio_de_la_cotizacion_del_cliente_pasa_aunque_no_este_en_el_catalogo(self):
        orden = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'opportunity_id': self.lead.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': 250.55})]})
        self.caso.invalidate_recordset(['cotizacion_id', 'cotizacion_total', 'cotizacion_cantidad', 'apartado_id'])
        total = f'${orden.amount_total:,.2f}'
        revision = self.revisar(f'Tu cotización {orden.name}: $250.55 + ITBMS, total {total} con ITBMS')
        self.assertTrue(revision['ok'], revision)
        self.assertEqual([fila['con_que'] for fila in revision['montos']], ['cotizacion', 'cotizacion'])
        # ... pero el de una cotización de OTRO cliente o uno viejo no.
        self.assertEqual(self.problemas('Te queda en $251.55 + ITBMS'), [('$251.55', 'no_existe')])

    def test_sin_precios_no_hay_nada_que_revisar(self):
        for texto in ('Hola, ¿qué cama buscas?', ''):
            self.assertEqual(self.revisar(texto), {'ok': True, 'montos': [], 'avisos': []})

    def test_es_de_solo_lectura(self):
        eventos = self.Evento.sudo().search_count([])
        mensajes = self.Mensaje.sudo().search_count([])
        self.revisar('La cama $99.99 + ITBMS y $300.00 + ITBMS')
        self.assertEqual((self.Evento.sudo().search_count([]), self.Mensaje.sudo().search_count([])),
                         (eventos, mensajes))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaHerramientaRevisarPrecios(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso = self.caso_de('Marta Zona', '61009801')

    def test_esta_declarada_y_la_ven_los_mismos_que_ver_caso(self):
        todas = self.env['brian.herramientas']._todas()
        self.assertEqual(set(HERRAMIENTAS_DEL_REVISOR), {'revisar_precios_del_mensaje'})
        ficha = todas['revisar_precios_del_mensaje']
        self.assertEqual((ficha['nivel'], ficha['agentes'], ficha['categoria'], ficha['requeridos']),
                         ('lectura', True, 'ventas', ['caso_id', 'texto']))
        self.assertEqual(ficha['grupos'], todas['ver_caso']['grupos'])
        for usuario in (self.agente_zona, self.agente_gerencia, self.agente_doble, self.gerente):
            self.assertIn('revisar_precios_del_mensaje', self.nombres(usuario), usuario.login)
        for usuario in (self.persona, self.vendedora, self.interno, self.caja):
            self.assertNotIn('revisar_precios_del_mensaje', self.nombres(usuario), usuario.login)
            self.assertFalse(self.herramientas(usuario).ejecutar(
                'revisar_precios_del_mensaje', {'caso_id': self.caso.id, 'texto': 'x'})['ok'], usuario.login)

    def test_marca_el_precio_inventado_y_deja_pasar_el_de_la_cotizacion(self):
        orden = self.cotizacion(self.partner, self.lead)
        malo = self.bien(self.agente_zona, 'revisar_precios_del_mensaje',
                         {'caso_id': self.caso.id, 'texto': 'La cama te queda en $123.45 + ITBMS, ¿te la aparto?'})
        self.assertFalse(malo['ok'])
        self.assertEqual([(f['monto'], f['problema']) for f in malo['montos']], [('$123.45', 'no_existe')])
        self.assertIn('Corrige lo marcado', malo['siguiente'])
        bueno = self.bien(self.agente_zona, 'revisar_precios_del_mensaje', {
            'caso_id': self.caso.id,
            'texto': f'Tu cotización {orden.name} sale en ${orden.amount_total:,.2f} con ITBMS, ¿te la aparto?'})
        self.assertTrue(bueno['ok'], bueno)
        self.assertEqual(bueno['montos'][0]['con_que'], 'cotizacion')
        self.assertIn('escribir_al_cliente', bueno['siguiente'])

    def test_no_manda_nada_ni_deja_asientos(self):
        eventos = self.Evento.sudo().search_count([])
        mensajes = self.Mensaje.sudo().search_count([])
        salidas = len(self.worker.call_args_list)
        self.bien(self.agente_zona, 'revisar_precios_del_mensaje', {'caso_id': self.caso.id, 'texto': 'Son $5 + ITBMS'})
        self.assertEqual((self.Evento.sudo().search_count([]), self.Mensaje.sudo().search_count([]),
                          len(self.worker.call_args_list)), (eventos, mensajes, salidas))

    def test_los_errores_son_claros(self):
        self.assertIn('no puede ir vacío', self.mal(self.agente_zona, 'revisar_precios_del_mensaje',
                                                      {'caso_id': self.caso.id, 'texto': '   '}))
        self.assertIn('Faltan datos', self.mal(self.agente_zona, 'revisar_precios_del_mensaje',
                                                 {'caso_id': self.caso.id}))
        self.assertIn('ya no existe', self.mal(self.agente_zona, 'revisar_precios_del_mensaje',
                                                 {'caso_id': 999999, 'texto': 'x'}))
        self.caso.sudo()._terminar('perdido', motivo='otro')
        self.assertIn('ya está cerrado', self.mal(self.agente_zona, 'revisar_precios_del_mensaje',
                                                    {'caso_id': self.caso.id, 'texto': '$5 + ITBMS'}))
