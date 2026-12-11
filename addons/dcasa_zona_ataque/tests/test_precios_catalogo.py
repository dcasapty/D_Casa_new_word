"""Los precios REALES del catálogo que un mensaje de la Zona puede decir con su ITBMS (pedido de la dueña, 2026-12-10):
«El combo de Reyes te queda en $171.19 con ITBMS 🎁» llega completo; un precio sin ITBMS o inventado sigue frenado."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.tests import tagged
from odoo.tests.common import BaseCase

from ..models import precios_texto as T
from .common import AHORA
from .test_cierre_comun import CierreCase


@tagged('post_install', '-at_install')
class TestPreciosEnElTexto(BaseCase):
    """Lo que el texto dice con su ITBMS (piezas puras)."""

    def test_con_itbms_y_mas_itbms(self):
        dicho = T.montos_con_su_itbms('El combo te queda en $171.19 con ITBMS y la cama en $159.99 + ITBMS.')
        self.assertEqual(dicho[T.CON], {171.19})
        self.assertEqual(dicho[T.MAS], {159.99})

    def test_las_formas_que_lee_la_guardia(self):
        for texto, forma, valor in (
                ('Cuesta $1,299.00 con ITBMS', T.CON, 1299.0), ('Cuesta $1,299.00 (ITBMS incluido)', T.CON, 1299.0),
                ('Cuesta $171.19, ya con el ITBMS', T.CON, 171.19), ('Cuesta US$ 200 más ITBMS', T.MAS, 200.0),
                ('Cuesta $159.99 +ITBMS', T.MAS, 159.99), ('Cuesta B/. 15 + el ITBMS', T.MAS, 15.0)):
            self.assertEqual(T.montos_con_su_itbms(texto)[forma], {valor}, texto)

    def test_un_monto_que_no_nombra_el_itbms_o_dice_sin_itbms_no_cuenta(self):
        for texto in ('Te queda en $171.19', 'Te queda en $171.19 sin ITBMS', 'Son 171.19 dólares con ITBMS',
                      'Con ITBMS te queda mejor, son $171.19', 'Sin montos, solo ITBMS'):
            dicho = T.montos_con_su_itbms(texto)
            self.assertEqual((dicho[T.CON], dicho[T.MAS]), (set(), set()), texto)

    def test_el_mismo_monto_dicho_de_dos_formas_no_se_declara(self):
        """La guardia lee el monto por su número: si una vez va con ITBMS y otra suelto, no se respalda ninguna."""
        dicho = T.montos_con_su_itbms('Son $171.19 con ITBMS. Hoy $171.19.')
        self.assertEqual((dicho[T.CON], dicho[T.MAS]), (set(), set()))
        dicho = T.montos_con_su_itbms('Son $171.19 con ITBMS. Repito: $171.19 con ITBMS.')
        self.assertEqual(dicho[T.CON], {171.19})

    def test_el_precio_normal_que_escribe_el_catalogo_junto_al_de_campana(self):
        dicho = T.montos_con_su_itbms('$99.99 + ITBMS (precio de Oferta de Reyes; el normal es $159.99)')
        self.assertEqual((dicho[T.CON], dicho[T.MAS]), (set(), {99.99, 159.99}))
        dicho = T.montos_con_su_itbms('Antes $159.99 y ahora $99.99')
        self.assertEqual((dicho[T.CON], dicho[T.MAS]), (set(), set()))

    def test_texto_vacio_o_sin_texto(self):
        for texto in ('', None, 'Hola, ¿qué cama buscas?'):
            dicho = T.montos_con_su_itbms(texto)
            self.assertEqual((dicho[T.CON], dicho[T.MAS]), (set(), set()))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPreciosDelCatalogo(CierreCase):

    def setUp(self):
        super().setUp()
        self.caso = self.caso_de_persona()[3]
        self.con_cama = f'${self.con_itbms(300.0):,.2f}'

    def montos(self, texto):
        return self.Caso._montos_del_catalogo_en(texto)

    def test_el_precio_con_itbms_de_un_producto_del_catalogo_pasa(self):
        self.assertEqual(self.montos(f'La cama te queda en {self.con_cama} con ITBMS 🎁'), {self.con_cama})

    def test_el_precio_de_lista_dicho_mas_itbms_pasa(self):
        self.assertEqual(self.montos('La cama cuesta $300.00 + ITBMS'), {'$300.00'})

    def test_un_precio_inventado_no_pasa(self):
        for texto in ('La cama te queda en $99.99 con ITBMS', 'La cama cuesta $123.45 + ITBMS'):
            self.assertEqual(self.montos(texto), set(), texto)

    def test_un_precio_sin_itbms_sigue_frenado_aunque_exista(self):
        for texto in (f'La cama te queda en {self.con_cama}', 'La cama cuesta $300.00',
                      'La cama cuesta $300.00 sin ITBMS'):
            self.assertEqual(self.montos(texto), set(), texto)

    def test_el_precio_con_itbms_no_se_confunde_con_el_de_lista(self):
        """$300.00 «con ITBMS» no existe: es el precio SIN impuesto; y el precio con impuesto «+ ITBMS» tampoco."""
        self.assertEqual(self.montos('La cama te queda en $300.00 con ITBMS'), set())
        self.assertEqual(self.montos(f'La cama cuesta {self.con_cama} + ITBMS'), set())

    def test_un_producto_que_no_se_vende_no_cuenta(self):
        raro = self.env['product.template'].create({
            'name': 'CAMA QUE YA NO SE VENDE', 'list_price': 487.65, 'taxes_id': [(6, 0, self.cama.taxes_id.ids)],
            'sale_ok': False})
        con = f'${self.con_itbms(487.65):,.2f}'
        texto = f'La cama te queda en {con} con ITBMS'
        self.assertEqual(self.montos(texto), set())
        raro.sale_ok = True
        self.assertEqual(self.montos(texto), {con}, 'el mismo precio, ya a la venta, sí existe')

    def test_el_combo_de_reyes_con_itbms_pasa_y_sin_campana_vigente_no(self):
        """El combo de campaña no es el precio de lista de un producto: sale de ``_dcasa_oferta_de_combo_vigente``."""
        plantilla = self.cama.product_tmpl_id
        combo = 612.34   # un precio que ningún producto de la base de pruebas tiene
        con = f'${self.con_itbms(combo):,.2f}'
        self.env.cr.execute('UPDATE product_template SET dcasa_campana_combo_precio = %s WHERE id = %s',
                            (combo, plantilla.id))
        plantilla.invalidate_recordset()
        texto = f'El combo de Reyes te queda en {con} con ITBMS 🎁'
        vigente = {'precio': combo, 'con_itbms': self.con_itbms(combo), 'colchones': self.colchon}
        original = type(plantilla)._dcasa_oferta_de_combo_vigente
        with patch.object(type(plantilla), '_dcasa_oferta_de_combo_vigente',
                          lambda este, sitio=None: vigente if este == plantilla else original(este, sitio)):
            self.assertEqual(self.montos(texto), {con})
            self.assertEqual(self.montos(f'El combo de Reyes te queda en ${combo:,.2f} + ITBMS'), {f'${combo:,.2f}'})
        with patch.object(type(plantilla), '_dcasa_oferta_de_combo_vigente', lambda este, sitio=None: None):
            self.assertEqual(self.montos(texto), set(), 'la campaña ya no rige: ese precio ya no existe')

    def test_la_guardia_recibe_los_montos_de_la_cotizacion_y_los_del_catalogo(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        total = f'${orden.amount_total:,.2f}'
        texto = f'Tu cotización es {total}. La misma cama suelta te queda en {self.con_cama} con ITBMS 🎁'
        self.env['dcasa.conversacion']._za_pedir_a_la_guardia(self.caso, texto, self.persona)
        enviados = self.guardia.call_args.kwargs['precios_ok']
        self.assertIn(total, enviados, 'los de siempre: la cotización del caso')
        self.assertIn(self.con_cama, enviados, 'y el del catálogo que el texto dice con su ITBMS')

    def test_quedan_pocas_se_respalda_solo_si_el_inventario_lo_dice(self):
        """La guardia quitaba «quedan pocas» siempre: ahora Odoo declara «pocas» si es cierto para un producto de la
        cotización o el apartado del caso."""
        self.cotizada(self.caso, (self.cama, 1))
        herramientas = type(self.env['brian.herramientas'])
        dicho = 'De esa cama quedan pocas. ¿Te la aparto?'
        with patch.object(herramientas, '_j_existencias', return_value='pocas'):
            self.env['dcasa.conversacion']._za_pedir_a_la_guardia(self.caso, dicho, self.persona)
            self.assertEqual(self.guardia.call_args.kwargs['disponibilidad_ok'], ['pocas'])
            self.env['dcasa.conversacion']._za_pedir_a_la_guardia(self.caso, 'Hola, ¿qué cama buscas?', self.persona)
            self.assertNotIn('disponibilidad_ok', self.guardia.call_args.kwargs, 'no habla de existencias')
        with patch.object(herramientas, '_j_existencias', return_value='disponible'):
            self.env['dcasa.conversacion']._za_pedir_a_la_guardia(self.caso, dicho, self.persona)
            self.assertNotIn('disponibilidad_ok', self.guardia.call_args.kwargs, 'hay de sobra: no son pocas')

    def test_un_texto_sin_precios_no_agrega_nada(self):
        self.env['dcasa.conversacion']._za_pedir_a_la_guardia(self.caso, 'Hola, ¿qué cama buscas?', self.persona)
        self.assertEqual(self.guardia.call_args.kwargs['precios_ok'], [])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElPieDeLaFotoEnCampana(CierreCase):
    """La foto de un producto en campaña (cama 6220 de Reyes) llegaba sin precio: el pie dice el precio de campaña
    con su «+ ITBMS» y, entre paréntesis, «el normal es $…» (sin impuesto); la guardia quitaba toda la línea."""

    def test_el_pie_de_un_producto_en_campana_respalda_los_dos_precios(self):
        cama = self.cama.product_tmpl_id
        self.env.cr.execute('UPDATE product_template SET dcasa_campana_precio = 412.34 WHERE id = %s', (cama.id,))
        cama.invalidate_recordset()
        website = type(self.env['website'])
        original = website._dcasa_campana_rebaja_vigente
        with patch.object(website, '_dcasa_campana_rebaja_vigente',
                          lambda sitio, plantilla, ahora=None: (412.34 - cama.list_price) if plantilla == cama
                          else original(sitio, plantilla, ahora)):
            pie = ('CAMA CIERRE DE PRUEBA\n$412.34 + ITBMS (precio de Oferta de Reyes; el normal es $300.00)\n'
                   'Medidas: 160 x 200 cm\nhttps://dcasapty.com/shop/cama-cierre-1')
            self.assertEqual(self.Caso._montos_del_catalogo_en(pie), {'$412.34', '$300.00'})
        sin_campana = self.Caso._montos_del_catalogo_en(pie)
        self.assertNotIn('$412.34', sin_campana, 'si la campaña ya no rige, ese precio ya no existe')

    def test_el_precio_normal_solo_se_respalda_si_existe_y_con_la_frase_del_catalogo(self):
        for texto in ('Antes salía en $77.77 y el normal es $77.77', 'El normal es $87.65 y no se vende'):
            self.assertEqual(self.Caso._montos_del_catalogo_en(texto), set(), texto)
        self.assertEqual(self.Caso._montos_del_catalogo_en('La cama, el normal es $300.00'), {'$300.00'})
        self.assertEqual(self.Caso._montos_del_catalogo_en('La cama normal: $300.00'), set(),
                         'solo la frase «el normal es» que escribe el catálogo')
