"""El combo de la campaña desde el chat de la tienda (2026-12-10).

* La cama y uno de los colchones de su combo, puestos con las rutas del chat (``carrito/agregar``,
  ``carrito/cantidad``), cobran el total del combo, como en /shop: el precio lo pone el carrito en el servidor
  (dcasa_catalogo, combo_armable.py). Quitar la cama devuelve el colchón a su precio.
* Las tarjetas de «Lo más buscado» en campaña: el precio solo (sin la nota que lleva para Juan), el normal y la
  campaña aparte. Antes salía «$99.99 + ITBMS (precio de Oferta de Reye».

Datos inventados (los de dcasa_catalogo/tests/test_combo_web.py).
"""
from odoo.addons.dcasa_catalogo.tests.test_combo_de_campana import CAMPANA_CAMA, COLCHON_EN_OFERTA, TOTAL
from odoo.addons.dcasa_catalogo.tests.test_combo_web import SUELTO, ComboWebCommon
from odoo.tests import tagged

from .common import TiendaCase


@tagged('post_install', '-at_install')
class TestComboDeCampanaEnElChat(ComboWebCommon, TiendaCase):

    def _orden(self):
        return self.env['sale.order'].sudo().search(
            [('website_id', '=', self.sitio.id), ('order_line.product_id', '=', self.cama_king.id)],
            order='id desc', limit=1)

    def test_la_cama_y_el_colchon_desde_el_chat_cobran_el_combo(self):
        for producto in (self.cama_king, self.colchon_sin):
            respuesta = self.post('carrito/agregar', {'producto_id': producto.id, 'cantidad': 1}).json()
            self.assertTrue(respuesta['ok'], respuesta)
        orden = self._orden()
        self.assertEqual(orden.amount_untaxed, TOTAL, 'la cama y el colchón suman el total del combo')
        colchon = self.linea(orden, self.colchon_sin)
        self.assertEqual(colchon.price_unit, COLCHON_EN_OFERTA)
        self.assertEqual(self.linea(orden, self.cama_king).price_unit, CAMPANA_CAMA)
        # Lo que la página del chat pinta sale de Odoo: el total del carrito ya con el combo.
        self.assertIn(f'${TOTAL:,.2f}', respuesta['carrito']['total_texto'])
        subtotales = {linea['producto_id']: linea['subtotal_texto'] for linea in respuesta['carrito']['lineas']}
        self.assertIn(f'${COLCHON_EN_OFERTA:,.2f}', subtotales[self.colchon_sin.id])
        self.assertFalse(orden.dcasa_tocada_por_id, 'el combo lo arma el sistema: el carrito no queda «tocado»')

        # Quitar la cama desde el chat: el colchón vuelve a su precio de siempre.
        respuesta = self.post('carrito/cantidad', {'producto_id': self.cama_king.id, 'cantidad': 0}).json()
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertEqual(colchon.price_unit, SUELTO)
        self.assertIn(f'${SUELTO:,.2f}', respuesta['carrito']['total_texto'])

    def test_dos_colchones_desde_el_chat_solo_uno_va_en_combo(self):
        self.post('carrito/agregar', {'producto_id': self.cama_king.id, 'cantidad': 1})
        respuesta = self.post('carrito/agregar', {'producto_id': self.colchon_sin.id, 'cantidad': 2}).json()
        self.assertTrue(respuesta['ok'], respuesta)
        orden = self._orden()
        self.assertEqual(sorted(self.linea(orden, self.colchon_sin).mapped('price_unit')),
                         [COLCHON_EN_OFERTA, SUELTO], 'una cama lleva un colchón: el otro, a su precio')
        self.assertEqual(orden.amount_untaxed, TOTAL + SUELTO)

    def test_la_tarjeta_de_lo_mas_buscado_lleva_el_precio_solo_y_el_normal_aparte(self):
        self.plantilla_cama.website_sequence = -99999   # primera en «Lo más buscado»
        tarjeta = self.url_open('/dcasa/brian/v1/vitrina').json()['productos'][0]
        self.assertEqual(tarjeta['plantilla_id'], self.plantilla_cama.id)
        self.assertEqual(tarjeta['precio_texto'], f'${CAMPANA_CAMA:,.2f} + ITBMS')
        self.assertEqual(tarjeta['precio_normal_texto'], f'${self.plantilla_cama.list_price:,.2f}')
        self.assertEqual(tarjeta['campana'], self.sitio._dcasa_campana_nombre())
        self.assertNotIn('(', tarjeta['precio_texto'], 'la nota de la campaña no va en la tarjeta')
