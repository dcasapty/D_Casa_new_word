"""El descuento de un día solo en la web (el dueño, 2026-12-28): 15 % en compras por internet, sin colchones, sin lo que
ya está en promoción ni sus combos, sin el envío, y sin tocar lo que cotiza una vendedora (website_dcasa,
models/descuento_web.py). Datos inventados."""
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.addons.website_dcasa.models.descuento_web import PRECIO_WEB
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged

from .test_combo_de_campana import CAMPANA_CAMA, COLCHON_EN_OFERTA
from .test_combo_web import ComboWebCommon

PAGO_ODOO = 'odoo.addons.website_sale.models.sale_order.SaleOrder._check_cart_is_ready_to_be_paid'


class DescuentoWebCommon(ComboWebCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ahora = fields.Datetime.now()
        cls.normal = cls.mesa.lst_price
        cls.rebajado = cls.normal * 0.85

    def encender(self, desde=-1, hasta=1, porcentaje=15.0):
        self.campana.write({'dcasa_web_descuento': porcentaje, 'dcasa_web_desde': self.ahora + timedelta(hours=desde),
                            'dcasa_web_hasta': self.ahora + timedelta(hours=hasta)})

    def reglas(self, producto=None):
        dominio = [('dcasa_solo_web', '=', True)]
        if producto:
            dominio.append(('product_tmpl_id', '=', producto.product_tmpl_id.id))
        return self.env['product.pricelist.item'].sudo().search(dominio)

    def neto(self, orden, producto):
        linea = orden.order_line.filtered(lambda ln: ln.product_id == producto)
        return round(linea.price_unit * (1 - linea.discount / 100), 2)


@tagged('post_install', '-at_install', 'descuento_web')
class TestDescuentoWeb(DescuentoWebCommon):

    def test_el_carrito_de_la_web_lo_cobra(self):
        self.encender()
        orden = self.carrito(self.mesa)
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.rebajado, places=2)

    def test_colchon_promocion_y_combo_quedan_igual(self):
        self.encender()
        self.assertFalse(self.reglas(self.colchon_king) | self.reglas(self.colchon_sin) | self.reglas(self.cama_king))
        orden = self.carrito(self.cama_king, self.colchon_sin, self.mesa)
        self.assertAlmostEqual(self.neto(orden, self.cama_king), CAMPANA_CAMA, places=2)
        self.assertAlmostEqual(self.neto(orden, self.colchon_sin), COLCHON_EN_OFERTA, places=2)
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.rebajado, places=2)
        suelto = self.carrito(self.colchon_king)
        self.assertAlmostEqual(self.neto(suelto, self.colchon_king), self.colchon_king.lst_price, places=2)

    def test_la_cama_sin_promocion_baja_aunque_vaya_con_colchon(self):
        self.terminar_la_campana()
        self.encender()
        orden = self.carrito(self.cama_king, self.colchon_king)
        self.assertAlmostEqual(self.neto(orden, self.cama_king), self.cama_king.lst_price * 0.85, places=2)
        self.assertAlmostEqual(self.neto(orden, self.colchon_king), self.colchon_king.lst_price, places=2)

    def test_la_cotizacion_y_el_enlace_de_pago_no_lo_llevan(self):
        self.encender()
        valores = {'partner_id': self.cliente.id, 'pricelist_id': self.tarifa.id,
                   'order_line': [Command.create({'product_id': self.mesa.id, 'product_uom_qty': 1})]}
        cotizacion = self.env['sale.order'].create(valores)
        self.assertAlmostEqual(self.neto(cotizacion, self.mesa), self.normal, places=2)
        # Con ``website_id`` puesto a mano tampoco: tiene que haber nacido en el carrito de la página.
        tecleada = self.env['sale.order'].create({**valores, 'website_id': self.sitio.id})
        self.assertAlmostEqual(self.neto(tecleada, self.mesa), self.normal, places=2)

    def test_la_bandera_no_se_fabrica_desde_afuera(self):
        self.encender()
        tarifa = self.tarifa.with_context(**{PRECIO_WEB: True})
        self.assertAlmostEqual(tarifa._get_product_price(self.mesa, 1.0), self.normal, places=2)

    def test_antes_y_despues_va_a_precio_normal(self):
        self.encender(desde=1, hasta=2)
        orden = self.carrito(self.mesa)
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.normal, places=2, msg='todavía no empieza')
        # Empieza: el carrito que ya estaba abierto toma el descuento al pagar.
        self.encender()
        with patch(PAGO_ODOO, return_value=True):
            orden._check_cart_is_ready_to_be_paid()
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.rebajado, places=2)
        # Termina: el carrito sin pagar vuelve al precio normal.
        self.encender(desde=-3, hasta=-2)
        with patch(PAGO_ODOO, return_value=True):
            orden._check_cart_is_ready_to_be_paid()
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.normal, places=2)

    def test_el_cron_pone_al_dia_los_carritos(self):
        self.encender(desde=1, hasta=2)
        orden = self.carrito(self.mesa)
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.encender()
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.rebajado, places=2)

    def test_el_pedido_hecho_ese_dia_conserva_su_precio(self):
        self.encender()
        orden = self.carrito(self.mesa)
        orden.action_confirm()
        self.encender(desde=-3, hasta=-2)
        orden._dcasa_campana_al_dia_si_hay()
        self.assertAlmostEqual(self.neto(orden, self.mesa), self.rebajado, places=2)

    def test_lo_que_escoge_gerencia_y_lo_ya_tachado_quedan_fuera(self):
        self.encender()
        self.assertTrue(self.reglas(self.mesa))
        self.campana.dcasa_web_sin_ids = [Command.link(self.mesa.product_tmpl_id.id)]
        self.assertFalse(self.reglas(self.mesa))
        self.campana.dcasa_web_sin_ids = [Command.clear()]
        self.assertTrue(self.reglas(self.mesa))
        self.mesa.product_tmpl_id.compare_list_price = self.normal + 50
        self.assertFalse(self.reglas(self.mesa))

    def test_en_cero_se_apaga(self):
        self.encender()
        self.campana.dcasa_web_descuento = 0
        self.assertFalse(self.reglas())

    def test_sincronizar_otra_vez_no_reescribe_nada(self):
        self.encender()
        Regla = type(self.env['product.pricelist.item'])
        with patch.object(Regla, 'write', autospec=True) as escribir, \
                patch.object(Regla, 'create', autospec=True) as crear:
            self.env['product.template']._dcasa_campana_sincronizar()
        self.assertFalse(escribir.called or crear.called, 'cada cambio de tarifa regenera toda la tienda')

    def test_entrar_a_la_campana_cambia_la_regla(self):
        self.encender()
        self.mesa.product_tmpl_id.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': self.normal - 1})
        regla = self.env['product.pricelist.item'].sudo().search([
            ('product_tmpl_id', '=', self.mesa.product_tmpl_id.id), ('pricelist_id', '=', self.tarifa.id)])
        self.assertEqual((regla.compute_price, regla.dcasa_solo_web), ('formula', False))
        self.assertAlmostEqual(self.tarifa._get_product_price(self.mesa, 1.0), self.normal - 1, places=2)

    def test_validaciones_y_permisos(self):
        with self.assertRaises(ValidationError):
            self.encender(porcentaje=100)
        with self.assertRaises(ValidationError):
            self.encender(desde=2, hasta=1)
        with self.assertRaises(AccessError):
            self.campana.with_user(self.vendedora).write({'dcasa_web_descuento': 50})
        self.encender()
        with self.assertRaises(AccessError):
            self.campana.with_user(self.vendedora).action_productos_web()
        self.assertTrue(self.campana.with_user(self.gerencia).action_productos_web()['domain'])
        with self.assertRaises(UserError):
            self.reglas(self.mesa).with_user(self.gerencia).sudo(False).write({'percent_price': 50})

    def test_preguntar_por_cada_producto_no_cuesta_consultas_si_no_hay_descuento(self):
        """Juan y «Lo más buscado» lo preguntan por cada producto; al encender y apagar se entera enseguida."""
        plantilla = self.mesa.product_tmpl_id
        self.encender(porcentaje=0)
        self.assertIsNone(self.sitio._dcasa_descuento_web_de(plantilla))
        self.env.flush_all()
        with self.assertQueryCount(0):
            self.sitio._dcasa_descuento_web_de(plantilla)
        self.encender()
        self.assertEqual(self.sitio._dcasa_descuento_web_de(plantilla)['porcentaje'], 15)
        self.encender(porcentaje=0)
        self.assertIsNone(self.sitio._dcasa_descuento_web_de(plantilla))

    def test_programa_los_momentos(self):
        self.encender(desde=1, hasta=2)
        momentos = self.campana._dcasa_campana_momentos()
        self.assertIn(self.campana.dcasa_web_desde, momentos)
        self.assertIn(self.campana.dcasa_web_hasta + timedelta(seconds=1), momentos)


@tagged('post_install', '-at_install', 'descuento_web')
class TestDescuentoWebPagina(DescuentoWebCommon, HttpCase):

    def test_la_ficha_muestra_el_normal_tachado(self):
        self.encender()
        ficha = self.url_open(self.mesa.product_tmpl_id.website_url).text
        self.assertIn(f'{self.rebajado:.2f}', ficha.replace(',', '.'))
        self.assertIn(f'{self.normal:.2f}', ficha.replace(',', '.'))
        self.campana.dcasa_web_descuento = 0
        ficha = self.url_open(self.mesa.product_tmpl_id.website_url).text
        self.assertNotIn(f'{self.rebajado:.2f}', ficha.replace(',', '.'))

    def test_la_lista_y_el_carrito_dicen_lo_mismo(self):
        self.encender()
        tienda = self.url_open(f'/shop?search={self.mesa.name}').text
        self.assertIn(f'{self.rebajado:.2f}', tienda.replace(',', '.'))
