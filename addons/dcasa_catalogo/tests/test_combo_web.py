"""El combo de la campaña en la tienda en línea (la dueña, 2026-12-10): el carrito lo cobra y la ficha de la cama lo
ofrece con «Te ahorras», como la cotización de una vendedora. (La ficha con el selector «Solo la cama» / «Cama +
colchón» y sus estados están en test_combo_web_selector.py.)

Datos inventados (los de test_combo_de_campana): cama king 400 → 385 en campaña; su combo de la campaña con el colchón
king SIN precio en combo (280 suelto) es de 600, así que el colchón va a 215 y el cliente ahorra 65.
"""
import re
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from .test_combo_de_campana import CAMPANA_CAMA, COLCHON_EN_OFERTA, TOTAL
from .test_combos_armables import COMBO_KING, NORMAL_KING, CombosCommon

SUELTO = 280.0                       # el colchón de la oferta, suelto
AHORRO = SUELTO - COLCHON_EN_OFERTA  # 65
PAGO_ODOO = 'odoo.addons.website_sale.models.sale_order.SaleOrder._check_cart_is_ready_to_be_paid'


class ComboWebCommon(CombosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.group_user').write({
            'implied_ids': [Command.link(cls.env.ref('product.group_product_pricelist').id)]})
        Campana = cls.env['dcasa.campana']
        Campana._dcasa_tarifa_del_sitio()
        cls.sitio = cls.env.ref('website.default_website')
        cls.tarifa = cls.env['product.template']._dcasa_campana_tarifas(cls.sitio)[:1]
        cls.cliente.property_product_pricelist = cls.tarifa
        cls.campana = Campana.search([('website_id', '=', cls.sitio.id)]) or Campana.create(
            {'website_id': cls.sitio.id})
        hoy = fields.Date.context_today(cls.campana)
        cls.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1),
                           'dcasa_rebaja_combos': False})
        cls.plantilla_cama = cls.cama_king.product_tmpl_id
        cls.plantilla_cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': CAMPANA_CAMA})
        cls.plantilla_cama.with_user(cls.gerencia).write({
            'dcasa_campana_combo_precio': TOTAL, 'dcasa_campana_combo_colchon_ids': [Command.set(cls.colchon_sin.ids)]})
        cls.publico = cls.env.ref('base.public_user')
        # Publicados y a la venta en el sitio (la ficha y «Agregar el combo» solo trabajan con lo publicado).
        for producto in (cls.cama_king, cls.colchon_sin, cls.colchon_king, cls.mesa):
            producto.product_tmpl_id.write({'website_published': True, 'sale_ok': True})

    def carrito(self, *productos):
        """Un carrito de la tienda armado como lo arma el visitante (usuario público, ``sudo`` como la tienda)."""
        orden = self.env['sale.order'].with_user(self.publico).sudo().create({
            'partner_id': self.sitio.user_id.partner_id.id, 'website_id': self.sitio.id,
            'pricelist_id': self.tarifa.id})
        orden._dcasa_escribir_marca(dcasa_nacio_en_web=True, dcasa_creada_por_id=self.publico.id)
        for producto in productos:
            orden._cart_add(product_id=producto.id, quantity=1)
        return orden

    def precios(self, orden):
        """``{producto: [precios por línea]}`` (después de partir, un colchón puede ir en dos líneas)."""
        resultado = {}
        for linea in orden.order_line.filtered(lambda ln: not ln.display_type):
            resultado.setdefault(linea.product_id, []).append((linea.product_uom_qty, linea.price_unit))
        return {producto: sorted(filas) for producto, filas in resultado.items()}

    def terminar_la_campana(self):
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=10), 'fecha_fin': hoy - timedelta(days=5)})


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebCarrito(ComboWebCommon):

    def test_cama_y_colchon_de_la_oferta_cobran_el_total_del_anuncio(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)],
                                               self.colchon_sin: [(1, COLCHON_EN_OFERTA)]})
        self.assertEqual(orden.amount_untaxed, TOTAL, 'la cama y el colchón suman justo el total del combo')
        colchon = self.linea(orden, self.colchon_sin)
        self.assertEqual(colchon.dcasa_combo_cama_id, self.linea(orden, self.cama_king))
        self.assertEqual(colchon.dcasa_combo_precio_campana, COLCHON_EN_OFERTA)
        self.assertEqual(colchon.dcasa_combo_ahorro, AHORRO)
        # Lo mismo que la cotización de una vendedora con las mismas piezas (y su papel).
        cotizacion = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(orden.amount_total, cotizacion.amount_total)
        html = self.env['ir.actions.report']._render_qweb_html('sale.report_saleorder', orden.ids)[0].decode()
        self.assertIn(f'{orden.amount_total:,.2f}', html, 'el papel del carrito dice el mismo total')
        # El carrito lo dice en corto: el nombre del combo y lo que ahorra.
        texto = colchon._dcasa_combo_web_texto()
        self.assertTrue(texto.startswith('Combo '), texto)
        self.assertIn(f'te ahorras ${AHORRO:,.2f}', texto)
        self.assertFalse(self.linea(orden, self.cama_king)._dcasa_combo_web_texto(), 'la cama no lo repite')
        self.assertFalse(orden.dcasa_tocada_por_id, 'armar el combo no deja el carrito como tocado por el equipo')

    def test_el_orden_en_que_se_agregan_no_importa(self):
        orden = self.carrito(self.colchon_sin, self.cama_king)
        self.assertEqual(orden.amount_untaxed, TOTAL)
        self.assertEqual(self.linea(orden, self.colchon_sin).price_unit, COLCHON_EN_OFERTA)

    def test_dos_camas_y_un_colchon(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        cama = self.linea(orden, self.cama_king)
        orden._cart_update_line_quantity(line_id=cama.id, quantity=2)
        self.assertEqual(self.precios(orden), {self.cama_king: [(2, CAMPANA_CAMA)],
                                               self.colchon_sin: [(1, COLCHON_EN_OFERTA)]})
        self.assertEqual(orden.amount_untaxed, 2 * CAMPANA_CAMA + COLCHON_EN_OFERTA)

    def test_una_cama_y_dos_colchones_el_segundo_va_a_su_precio(self):
        """Una cama lleva un colchón: el segundo pasa a su propia línea, a su precio. Sin partir, la regla de «todo el
        colchón o nada» dejaba sin combo a los dos (agregar un segundo colchón le quitaba el combo al primero)."""
        orden = self.carrito(self.cama_king, self.colchon_sin, self.colchon_sin)
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)],
                                               self.colchon_sin: [(1, COLCHON_EN_OFERTA), (1, SUELTO)]})
        self.assertEqual(orden.amount_untaxed, TOTAL + SUELTO)
        self.assertFalse(orden.dcasa_tocada_por_id, 'partir la línea lo hace el sistema: no marca el carrito')
        # Un tercero se suma a la línea sin combo; con una segunda cama, uno de ellos entra al combo.
        orden._cart_add(product_id=self.colchon_sin.id, quantity=1)
        self.assertEqual(self.precios(orden)[self.colchon_sin], [(1, COLCHON_EN_OFERTA), (2, SUELTO)])
        orden._cart_update_line_quantity(line_id=self.linea(orden, self.cama_king).id, quantity=2)
        self.assertEqual(self.precios(orden)[self.colchon_sin],
                         [(1, COLCHON_EN_OFERTA), (1, COLCHON_EN_OFERTA), (1, SUELTO)])
        self.assertEqual(orden.amount_untaxed, 2 * TOTAL + SUELTO)

    def test_cambiar_la_cantidad_del_colchon_en_el_carrito(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        orden._cart_update_line_quantity(line_id=self.linea(orden, self.colchon_sin).id, quantity=3)
        self.assertEqual(self.precios(orden)[self.colchon_sin], [(1, COLCHON_EN_OFERTA), (2, SUELTO)])
        self.assertEqual(orden.amount_untaxed, TOTAL + 2 * SUELTO)

    def test_quitar_la_cama_devuelve_el_colchon_a_su_precio(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        orden._cart_update_line_quantity(line_id=self.linea(orden, self.cama_king).id, quantity=0)
        colchon = self.linea(orden, self.colchon_sin)
        self.assertEqual(colchon.price_unit, SUELTO)
        self.assertFalse(colchon.dcasa_combo_cama_id)
        self.assertFalse(colchon.dcasa_combo_precio_campana)
        self.assertFalse(colchon._dcasa_combo_web_texto())

    def test_un_colchon_que_no_esta_en_la_lista_no_hace_combo(self):
        """El colchón king tiene precio en combo de siempre (260): en la cotización va en ese combo, en el carrito no
        (el carrito solo cobra el combo de la campaña) y la cama se queda con su precio de campaña."""
        orden = self.carrito(self.cama_king, self.colchon_king)
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)],
                                               self.colchon_king: [(1, NORMAL_KING)]})
        self.assertFalse(self.linea(orden, self.colchon_king)._dcasa_combo_web_texto())
        cotizacion = self.orden(productos=[self.cama_king, self.colchon_king])
        self.assertEqual(self.linea(cotizacion, self.colchon_king).price_unit, COMBO_KING, 'la cotización, igual')

    def test_un_colchon_solo_va_a_su_precio(self):
        orden = self.carrito(self.colchon_sin, self.mesa)
        self.assertEqual(self.precios(orden)[self.colchon_sin], [(1, SUELTO)])

    def test_el_combo_de_siempre_mas_barato_se_queda_en_la_cotizacion_y_el_carrito_nunca_cobra_de_mas(self):
        """Como la Queen con el Dulces Sueños: en la cotización el combo de siempre sale más barato que el de la campaña
        y se queda ese. En el carrito no hay combo de siempre: va el de la campaña, que nunca es más caro que las dos
        piezas sueltas."""
        self.campana.dcasa_rebaja_combos = True
        self.plantilla_cama.with_user(self.gerencia).write({
            'dcasa_campana_combo_precio': 660.0,
            'dcasa_campana_combo_colchon_ids': [Command.set((self.colchon_sin | self.colchon_king).ids)]})
        cotizacion = self.orden(productos=[self.cama_king, self.colchon_king])
        self.assertEqual(cotizacion.amount_untaxed, CAMPANA_CAMA + COMBO_KING, 'el combo de siempre (645)')
        orden = self.carrito(self.cama_king, self.colchon_king)
        self.assertEqual(orden.amount_untaxed, 660.0)
        self.assertLess(orden.amount_untaxed, CAMPANA_CAMA + NORMAL_KING, 'menos que las piezas sueltas')

    def test_si_el_colchon_baja_y_el_combo_ya_no_ahorra_no_hay_combo(self):
        """Gerencia no puede guardar un combo que no ahorra, pero el colchón puede bajar después (a 210, menos que los
        215 del combo). Ahí no hay combo: cada pieza a su precio, nunca más caro que sueltas."""
        self.colchon_sin.product_tmpl_id.list_price = 210.0
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.assertEqual(self.precios(orden)[self.colchon_sin], [(1, 210.0)])
        self.assertEqual(orden.amount_untaxed, CAMPANA_CAMA + 210.0)
        self.assertFalse(self.linea(orden, self.colchon_sin)._dcasa_combo_web_texto())
        self.assertFalse(self.cama_king._dcasa_combo_web(self.sitio, self.tarifa), 'la ficha tampoco lo ofrece')

    def test_al_terminar_la_campana_el_carrito_vuelve_a_los_precios_normales(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.assertEqual(orden.amount_untaxed, TOTAL)
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()   # el cron ya anotó lo que regía
        self.terminar_la_campana()
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()   # el cron
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, 400.0)], self.colchon_sin: [(1, SUELTO)]})
        self.assertFalse(self.linea(orden, self.colchon_sin)._dcasa_combo_web_texto())
        self.assertFalse(orden.dcasa_tocada_por_id, 'el cron corre como OdooBot y no marca el carrito')

    def test_si_gerencia_quita_el_combo_el_colchon_vuelve_a_su_precio(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.plantilla_cama.with_user(self.gerencia).write({
            'dcasa_campana_combo_precio': 0.0, 'dcasa_campana_combo_colchon_ids': [Command.clear()]})
        self.env['dcasa.campana']._dcasa_campana_carritos_al_dia()
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)], self.colchon_sin: [(1, SUELTO)]})

    def test_cambiar_la_lista_de_precios_conserva_el_combo(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        orden._recompute_prices()   # lo que la tienda corre al cambiar la lista de precios o la posición fiscal
        self.assertEqual(orden.amount_untaxed, TOTAL)
        self.assertEqual(self.linea(orden, self.colchon_sin).dcasa_combo_precio_campana, COLCHON_EN_OFERTA)

    def test_lo_que_se_cobra_es_el_total_del_pedido(self):
        """El último paso antes de cobrar (``_check_cart_is_ready_to_be_paid``) pone el combo al día; Odoo compara el
        monto que manda el navegador con ``amount_total`` y Tilopay/Yappy cobran ese mismo total."""
        orden = self.carrito(self.cama_king, self.colchon_sin)
        en_pantalla = orden.amount_total
        with patch(PAGO_ODOO):
            orden._check_cart_is_ready_to_be_paid()
        self.assertEqual(orden.amount_total, en_pantalla, 'nada cambió: se cobra lo que se vio')
        self.assertEqual(orden.amount_untaxed, TOTAL)
        # Si la campaña terminó con el pago abierto, el total vuelve a las piezas sueltas antes de cobrar: el monto
        # viejo del navegador ya no cuadra y Odoo pide recargar («The cart has been updated»).
        self.terminar_la_campana()
        with patch(PAGO_ODOO):
            orden._check_cart_is_ready_to_be_paid()
        self.assertEqual(orden.amount_untaxed, 400.0 + SUELTO)
        self.assertTrue(orden.currency_id.compare_amounts(en_pantalla, orden.amount_total))

    def test_un_pedido_que_ya_no_es_carrito_no_cambia(self):
        """Pago pendiente o confirmado: lo que el cliente aceptó. Ni «Actualizar precios» le quita el combo."""
        orden = self.carrito(self.cama_king, self.colchon_sin)
        orden.state = 'sent'
        self.terminar_la_campana()
        orden._dcasa_campana_al_dia()
        orden._recompute_prices()
        self.assertEqual(self.linea(orden, self.colchon_sin).price_unit, COLCHON_EN_OFERTA)
        self.assertEqual(self.linea(orden, self.colchon_sin).dcasa_combo_precio_campana, COLCHON_EN_OFERTA)

    def test_un_apartado_no_cambia(self):
        orden = self.carrito(self.cama_king, self.colchon_sin)
        if 'dcasa_apartado_vence' not in orden._fields:
            self.skipTest('sin apartados en esta base')
        orden.dcasa_apartado_vence = fields.Date.today() + timedelta(days=3)
        self.linea(orden, self.cama_king).sudo().unlink()
        self.assertEqual(self.linea(orden, self.colchon_sin).price_unit, COLCHON_EN_OFERTA,
                         'el apartado guarda el precio que se le dio')

    def test_la_cotizacion_de_una_vendedora_sigue_igual(self):
        cotizacion = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(cotizacion.amount_untaxed, TOTAL)
        self.assertFalse(self.linea(cotizacion, self.colchon_sin)._dcasa_combo_web_texto(), 'eso es de la tienda')


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebFicha(ComboWebCommon):
    """Los números del bloque del combo de la ficha de la cama: los mismos del carrito y del panel de la cotización."""

    def test_el_bloque_tiene_el_total_y_el_ahorro(self):
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertTrue(combo['nombre'].startswith('Combo '))
        self.assertEqual(combo['cama_precio'], CAMPANA_CAMA)
        (colchon,) = combo['colchones']
        self.assertEqual((colchon['id'], colchon['precio'], colchon['precio_combo']),
                         (self.colchon_sin.id, SUELTO, COLCHON_EN_OFERTA))
        self.assertEqual((colchon['total'], colchon['separado'], colchon['ahorro']),
                         (TOTAL, CAMPANA_CAMA + SUELTO, AHORRO))
        self.assertTrue(colchon['agregable'])
        self.assertTrue(combo['agregable'])
        self.assertEqual(combo['estado'], 'disponible')
        self.assertTrue(colchon['hay_ahorro'], 'el ahorro es mayor que cero y las piezas sueltas cuestan más')
        # Los textos del botón los escribe el servidor, con el monto de cada opción.
        self.assertIn(combo['cama_precio_texto'], combo['boton_cama'])
        self.assertIn(colchon['total_texto'], colchon['boton_texto'])
        self.assertNotIn('whatsapp', combo, 'la ficha ya no lleva el enlace de WhatsApp del combo')
        # «Otro colchón»: los de su medida que no entran, a su precio y sin ahorro.
        otro = next(o for o in combo['otros'] if o['id'] == self.colchon_king.id)
        self.assertEqual((otro['precio'], otro['total'], otro['ahorro']),
                         (NORMAL_KING, CAMPANA_CAMA + NORMAL_KING, 0.0))
        self.assertFalse(otro['hay_ahorro'], 'con otro colchón no hay ahorro que decir')
        self.assertNotIn(self.colchon_sin.id, [o['id'] for o in combo['otros']])
        self.assertNotIn(self.colchon_queen.id, [o['id'] for o in combo['otros']], 'solo los de su medida')
        # El ahorro de la ficha es el del carrito.
        orden = self.carrito(self.cama_king, self.colchon_sin)
        self.assertEqual(self.linea(orden, self.colchon_sin).dcasa_combo_ahorro, colchon['ahorro'])
        self.assertEqual(orden.amount_untaxed, colchon['total'])

    def test_sin_campana_o_sin_combo_no_hay_bloque(self):
        self.assertFalse(self.cama_var_king._dcasa_combo_web(self.sitio, self.tarifa), 'esa cama no tiene combo')
        self.assertFalse(self.colchon_sin._dcasa_combo_web(self.sitio, self.tarifa))
        self.terminar_la_campana()
        self.assertFalse(self.cama_king._dcasa_combo_web(self.sitio, self.tarifa))
        self.assertFalse(self.plantilla_cama._dcasa_combo_web_variantes(self.sitio, self.tarifa))

    def test_lo_que_no_se_puede_agregar_sale_sin_boton(self):
        self.colchon_sin.product_tmpl_id.website_published = False
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertFalse(combo['colchones'][0]['agregable'], 'sin publicar: no se agrega desde la ficha')
        self.assertFalse(combo['agregable'])
        self.assertEqual(combo['estado'], 'no_agregable', 'no es que se haya agotado: solo no se agrega desde aquí')


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebTienda(ComboWebCommon, HttpCase):
    """La ficha de la cama y «Agregar el combo al carrito», por HTTP como un visitante."""

    def ficha(self):
        self.authenticate(None, None)
        respuesta = self.url_open(self.plantilla_cama.website_url)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.text

    def agregar(self, html, **datos):
        token = re.search(r'name="csrf_token" value=[\'"]([^\'"]+)', html).group(1)
        return self.url_open('/dcasa/carrito/combo', data={'csrf_token': token, **datos}, allow_redirects=False)

    def carrito_del_visitante(self):
        return self.env['sale.order'].sudo().search([('website_id', '=', self.sitio.id), ('state', '=', 'draft'),
                                                     ('partner_id', '=', self.sitio.user_id.partner_id.id)],
                                                    order='id desc', limit=1)

    def test_la_ficha_ofrece_el_combo_y_el_boton_agrega_las_dos_piezas(self):
        html = self.ficha()
        self.assertIn('o_dcasa_combo_web', html)
        self.assertIn('Solo la cama', html)
        self.assertIn('Cama + colchón', html)
        self.assertIn('Llevas:', html)
        self.assertIn('Te ahorras', html)
        self.assertIn(f'{AHORRO:,.2f}', html)
        self.assertIn('Con otro colchón no aplica el precio del combo', html)
        self.assertNotIn('Escríbenos por WhatsApp', html.split('id="product_details"')[1].split('o_dcasa_sellos')[0],
                         'la zona de comprar ya no lleva WhatsApp')
        self.assertIn('Agregar cama + colchón al carrito', html, 'sin JavaScript, el formulario del combo se envía así')
        respuesta = self.agregar(html, cama_id=self.cama_king.id, colchon_id=self.colchon_sin.id)
        self.assertTrue(respuesta.headers['Location'].endswith('/shop/cart'), respuesta.headers.get('Location'))
        orden = self.carrito_del_visitante()
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)],
                                               self.colchon_sin: [(1, COLCHON_EN_OFERTA)]})
        carrito = self.url_open('/shop/cart').text
        self.assertIn(f'te ahorras ${AHORRO:,.2f}', carrito, 'el carrito dice el combo y lo que ahorra')

    def test_el_combo_agrega_una_cama_y_un_colchon_aunque_el_navegador_pida_mas(self):
        """El combo es 1 y 1 (controllers/combo.py): la caja de cantidad no cuenta y la ficha la esconde con el combo
        marcado. Si alguien manda otra cantidad, el servidor la ignora."""
        html = self.ficha()
        self.agregar(html, cama_id=self.cama_king.id, colchon_id=self.colchon_sin.id,
                     add_qty='5', quantity='5', product_uom_qty='5')
        orden = self.carrito_del_visitante()
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)],
                                               self.colchon_sin: [(1, COLCHON_EN_OFERTA)]})

    def test_con_otro_colchon_cada_pieza_va_a_su_precio(self):
        html = self.ficha()
        self.agregar(html, cama_id=self.cama_king.id, colchon_id='otro', otro_id=self.colchon_king.id)
        orden = self.carrito_del_visitante()
        self.assertEqual(self.precios(orden), {self.cama_king: [(1, CAMPANA_CAMA)],
                                               self.colchon_king: [(1, NORMAL_KING)]})

    def test_el_precio_lo_pone_el_servidor_y_no_se_agrega_lo_que_no_va(self):
        html = self.ficha()
        # Un precio mandado por el navegador se ignora.
        self.agregar(html, cama_id=self.cama_king.id, colchon_id=self.colchon_sin.id, price_unit='1', precio='1')
        orden = self.carrito_del_visitante()
        self.assertEqual(orden.amount_untaxed, TOTAL)
        orden.order_line.unlink()
        # Otra medida, un producto que no es colchón o uno sin publicar: no agrega nada y vuelve a la ficha.
        self.colchon_queen.product_tmpl_id.write({'website_published': True, 'sale_ok': True})
        for colchon in (self.colchon_queen, self.mesa):
            respuesta = self.agregar(html, cama_id=self.cama_king.id, colchon_id=colchon.id)
            self.assertNotIn('/shop/cart', respuesta.headers['Location'])
        self.colchon_sin.product_tmpl_id.website_published = False
        respuesta = self.agregar(html, cama_id=self.cama_king.id, colchon_id=self.colchon_sin.id)
        self.assertNotIn('/shop/cart', respuesta.headers['Location'])
        self.assertFalse(orden.order_line)
