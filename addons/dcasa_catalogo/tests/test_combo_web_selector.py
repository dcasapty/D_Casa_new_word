"""La cama sola o con colchón en la ficha (propuesta B de la auditoría de combos, 2026-12-11; la dueña la aprobó).

Se prueba el HTML que escribe el servidor en cada estado:

* **Solo la cama** (viene marcada) y **Cama + colchón** (el total, «Llevas:» y «Te ahorras» solo si ahorra);
* **el colchón destacado agotado con otro disponible**: la lista ofrece solo colchones con existencias y viene
  marcado el más barato disponible;
* **todos los colchones agotados**: no se ofrece «Cama + colchón», se dice y queda la cama sola. «Agotado» se prueba
  con las dos políticas de la tienda: el catálogo real se carga con «Vender sin existencias» encendido
  (``catalogo.py``; es la forma de producción, y ahí la regla de Odoo ``_is_sold_out`` nunca da agotado: un colchón
  con cero unidades se ofrecía igual, 2026-12-12) y el producto que sí tiene ese permiso apagado;
* **sin ahorro**: nunca «Te ahorras $0.00» (ni con «Otro colchón»);
* **sin WhatsApp** en la zona de comprar, y las dos listas del más barato al más caro.

Datos inventados (los de test_combo_web): cama king 400 → 385 en campaña; combo de 600; colchón king sin precio en combo
a 280 (ahorra 65) y colchón king de siempre a 300 (ahorra 85).
"""
import re
from unittest.mock import patch

from odoo import Command
from odoo.addons.website_dcasa.tests import test_black_weekend as marca
from odoo.tests import HttpCase, tagged

from .test_combo_de_campana import CAMPANA_CAMA, TOTAL
from .test_combo_web import AHORRO, SUELTO, ComboWebCommon
from .test_combos_armables import NORMAL_KING


class ComboWebSelectorCommon(ComboWebCommon, HttpCase):

    # «Vender sin existencias» (``allow_out_of_stock_order``) de las piezas de la prueba. Encendido es la forma del
    # catálogo real y de producción (catalogo.py: «existencias sin confirmar»); es también lo que trae Odoo de fábrica.
    VENDE_SIN_EXISTENCIAS = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Con el catálogo real cargado hay colchones publicados de todas las medidas: la lista de «Otro colchón» y las
        # cuentas de estas pruebas se hacen solo con los de la prueba.
        propios = (cls.colchon_sin | cls.colchon_king | cls.colchon_queen).product_tmpl_id
        cls.env['product.template'].search([('dcasa_tipo_combo', '=', 'colchon'), ('id', 'not in', propios.ids)]
                                           ).write({'website_published': False})
        (propios | cls.cama_king.product_tmpl_id).write({'allow_out_of_stock_order': cls.VENDE_SIN_EXISTENCIAS})

    def agotar(self, variante, cantidad=0):
        """Deja la variante sin una sola unidad libre (``cantidad`` ≤ 0; producción tiene un colchón en −1)."""
        for quant in self.env['stock.quant'].search([('product_id', '=', variante.id),
                                                     ('location_id', 'child_of', self.ubicacion.id)]):
            quant.with_context(inventory_mode=True).inventory_quantity = cantidad
            quant.action_apply_inventory()
        self.assertLessEqual(variante.free_qty, 0, 'sin unidades libres')
        if not self.VENDE_SIN_EXISTENCIAS:
            self.assertTrue(variante._is_sold_out(), 'sin permiso de vender sin existencias, la tienda lo agota')
        else:
            self.assertFalse(variante._is_sold_out(), 'con el permiso encendido la regla de Odoo nunca da agotado')

    def dos_colchones(self):
        """La lista del combo con los dos colchones king: el sin precio (280) y el de siempre (300)."""
        self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_colchon_ids = [
            Command.set((self.colchon_sin | self.colchon_king).ids)]

    def ficha(self):
        self.authenticate(None, None)
        respuesta = self.url_open(self.plantilla_cama.website_url)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.text

    @staticmethod
    def zona_de_comprar(html):
        """Desde el nombre de la ficha hasta los sellos de confianza (debajo del botón de comprar)."""
        return html.split('id="product_details"')[1].split('o_dcasa_sellos')[0]

    @staticmethod
    def bloque(html):
        """El bloque de la cama sola o con colchón (de la primera sección a «Llevas:» completo)."""
        return html.split('o_dcasa_combo_web ')[1].split('</section>')[0]

    @staticmethod
    def radios(html, nombre):
        return re.findall(rf'<input[^>]*name="{nombre}"[^>]*>', html)


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebSelector(ComboWebSelectorCommon):

    def test_solo_la_cama_viene_marcada_y_cada_opcion_trae_su_precio(self):
        html = self.ficha()
        bloque = self.bloque(html)
        # Dos opciones de un mismo grupo de radios (flechas de teclado) con nombre accesible.
        self.assertIn('role="radiogroup"', bloque)
        self.assertIn('¿Cómo la quieres?', bloque)
        modo = self.radios(bloque, f'o_dcasa_modo_{self.cama_king.id}')
        self.assertEqual(len(modo), 2)
        self.assertIn('value="sola"', modo[0])
        self.assertIn('checked', modo[0], 'viene marcada «Solo la cama»: nadie recibe un colchón que no pidió')
        self.assertIn('value="combo"', modo[1])
        self.assertNotIn('checked', modo[1])
        self.assertIn('Solo la cama', bloque)
        self.assertIn('Cama + colchón', bloque)
        # Cada opción con SU precio, escrito por el servidor (+ ITBMS).
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertIn(combo['cama_precio_texto'], bloque)
        self.assertIn(combo['colchones'][0]['total_texto'], bloque)
        self.assertIn('+ ITBMS', bloque)
        # La miniatura del colchón y su nombre (en «Llevas:» y en la opción).
        self.assertIn(f'/web/image/product.product/{self.colchon_sin.id}/image_128', bloque)
        self.assertIn(self.colchon_sin._dcasa_nombre_cliente(), bloque)

    def test_un_solo_boton_de_comprar_que_dice_que_agrega(self):
        html = self.ficha()
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        colchon = combo['colchones'][0]
        # El botón de siempre (el de Odoo, con su id) dice qué agrega y trae el texto de cada opción ya escrito.
        self.assertEqual(html.count('id="add_to_cart"'), 1, 'un solo botón de comprar')
        self.assertRegex(html, r'id="add_to_cart"[^>]*>\s*<i class="fa fa-shopping-cart me-2"></i>\s*'
                               r'<span class="o_dcasa_boton_texto">Agregar la cama · [^<]*</span>')
        self.assertIn(f'data-boton-sola="{combo["boton_cama"]}"', html)
        self.assertIn('data-boton-sola-n="Agregar %s camas"', html)
        self.assertIn(f'data-boton="{colchon["boton_texto"]}"', html)
        self.assertIn('Agregar cama + colchón · ', colchon['boton_texto'])
        self.assertIn(colchon['total_texto'], colchon['boton_texto'])
        self.assertIn(combo['cama_precio_texto'], combo['boton_cama'])

    def test_cama_mas_colchon_trae_llevas_el_total_y_te_ahorras(self):
        bloque = self.bloque(self.ficha())
        self.assertIn('Llevas:', bloque)
        self.assertIn('Por separado', bloque)
        self.assertIn('Te ahorras', bloque)
        self.assertIn(f'{AHORRO:,.2f}', bloque)
        self.assertIn(f'{TOTAL:,.2f}', bloque)
        # El combo es 1 cama y 1 colchón: la frase corta que reemplaza a la caja de cantidad.
        self.assertIn('El combo es 1 cama y 1 colchón', bloque)
        # El colchón viaja en el formulario del combo (aunque no haya lista para cambiar: va marcado y escondida).
        radios = self.radios(bloque, 'colchon_id')
        self.assertEqual(len(radios), 2, 'el colchón del combo y «Otro colchón»')
        self.assertIn(f'form="o_dcasa_combo_form_{self.cama_king.id}"', radios[0])
        self.assertIn(f'value="{self.colchon_sin.id}"', radios[0])
        self.assertIn('checked', radios[0])

    def test_sin_whatsapp_en_la_zona_de_comprar(self):
        """La dueña (2026-12-11): WhatsApp ya no es un botón de la ficha: queda en el pie y en Andrés."""
        html = self.ficha()
        zona = self.zona_de_comprar(html)
        self.assertNotIn('o_dcasa_wa_producto', html)
        self.assertNotIn('Pregunta por este mueble', html)
        self.assertNotIn('Escríbenos por WhatsApp', zona)
        self.assertIsNone(re.search(r'<a[^>]+href="[^"]*(wa\.me|whatsapp)', zona), 'ni un enlace de WhatsApp')

    def test_la_jerarquia_de_botones_un_solo_boton_relleno(self):
        """Comprar es el botón principal; los sellos de confianza van debajo del botón, no entre el selector y él."""
        html = self.ficha()
        self.assertLess(html.index('o_dcasa_combo_modos'), html.index('id="add_to_cart"'),
                        'el selector va arriba del botón de comprar')
        self.assertLess(html.index('id="add_to_cart"'), html.index('o_dcasa_sellos'),
                        'los sellos de confianza van debajo del botón')
        self.assertNotIn('btn-outline-primary o_dcasa_btn_contorno', self.bloque(html), 'nada compite con el botón')

    def test_el_amarillo_solo_va_dentro_del_panel_navy(self):
        """Regla de la marca: el amarillo nunca toca el blanco. «Te ahorras» (amarillo) solo cae dentro de «Llevas:»
        (navy), con la misma revisión que usan las páginas de la campaña."""
        html = self.ficha()
        self.assertIn('o_dcasa_combo_ahorro', html)
        with patch.object(marca, 'CLASES_AMARILLAS', {'o_dcasa_combo_ahorro'}), \
                patch.object(marca, 'FONDOS_OSCUROS', {'o_dcasa_lleva'}):
            self.assertEqual(marca.amarillo_sobre_blanco(html), [])
            self.assertEqual(marca.amarillo_sobre_blanco('<div class="o_dcasa_combo_ahorro">sobre blanco</div>'),
                             [('div', ['o_dcasa_combo_ahorro'])], 'la revisión sí ve el amarillo sobre blanco')

    def test_la_lista_de_otros_va_del_mas_barato_al_mas_caro_con_el_precio_primero(self):
        Plantilla = self.env['product.template']
        for nombre, precio in (('COLCHON DE PRUEBA KING CARO', 380.0), ('COLCHON DE PRUEBA KING BARATO', 290.0)):
            variante = Plantilla.create({
                'name': nombre, 'list_price': precio, 'type': 'consu', 'is_storable': True,
                'taxes_id': [Command.set(self.itbms.ids)], 'website_published': True,
                'sale_ok': True}).product_variant_id
            self._stock(variante, 3)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        precios = [o['precio'] for o in combo['otros']]
        self.assertEqual(len(precios), 3)
        self.assertEqual(precios, sorted(precios), 'del más barato al más caro (antes, por nombre)')
        self.assertEqual(precios[0], 290.0)
        # En la lista desplegable el precio va primero: el nombre largo se corta, el precio no.
        opciones = re.findall(r'<option value="\d+"[^>]*>([^<]*)</option>', self.bloque(self.ficha()))
        self.assertEqual(len(opciones), 3)
        self.assertTrue(opciones[0].startswith('$') and '290.00' in opciones[0].split('—')[0], opciones[0])
        self.assertEqual([o.split('—')[0].strip() for o in opciones],
                         [o['precio_texto'] for o in combo['otros']])

    def test_con_dos_colchones_van_del_mas_barato_al_mas_caro_y_viene_marcado_el_primero(self):
        self.dos_colchones()
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual([c['id'] for c in combo['colchones']], [self.colchon_sin.id, self.colchon_king.id])
        self.assertEqual([c['precio'] for c in combo['colchones']], [SUELTO, NORMAL_KING])
        # Mismo total del combo para los dos; el ahorro de cada uno es el suyo (nunca inventado).
        self.assertEqual({c['total'] for c in combo['colchones']}, {TOTAL})
        self.assertEqual([c['ahorro'] for c in combo['colchones']], [AHORRO, CAMPANA_CAMA + NORMAL_KING - TOTAL])
        radios = self.radios(self.bloque(self.ficha()), 'colchon_id')
        self.assertIn('checked', radios[0])
        self.assertNotIn('checked', radios[1])


class ColchonAgotadoPruebas:
    """La regla de la dueña (2026-12-11) para los colchones sin existencias: nunca se ofrece uno agotado. Las mismas
    pruebas corren con las dos políticas de la tienda (``VENDE_SIN_EXISTENCIAS``): con «Vender sin existencias»
    encendido (el catálogo real y producción) y apagado (la regla ``_is_sold_out`` de Odoo)."""

    def test_el_destacado_agotado_con_otro_disponible_el_combo_sigue_con_el_mas_barato_disponible(self):
        self.dos_colchones()
        self.agotar(self.colchon_sin)    # el primero (el más barato) se agotó; el otro tiene existencias
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'disponible')
        agotado, disponible = combo['colchones']
        self.assertTrue(agotado['agotado'])
        self.assertFalse(agotado['agregable'])
        self.assertTrue(disponible['agregable'])
        bloque = self.bloque(self.ficha())
        radios = self.radios(bloque, 'colchon_id')
        valores = [re.search(r'value="(\w+)"', r).group(1) for r in radios]
        self.assertNotIn(str(self.colchon_sin.id), valores, 'el agotado no se ofrece')
        self.assertEqual(valores[0], str(self.colchon_king.id))
        self.assertIn('checked', radios[0], 'viene marcado el más barato que hay')
        # Con SU precio real, calculado como hoy: el total del combo y su ahorro (85), no el del agotado (65).
        self.assertIn(f'{CAMPANA_CAMA + NORMAL_KING - TOTAL:,.2f}', bloque)
        self.assertNotIn(f'{AHORRO:,.2f}', bloque, 'el ahorro del colchón agotado no se dice')
        self.assertIn(disponible['boton_texto'], bloque)
        self.assertNotIn(self.colchon_sin._dcasa_nombre_cliente(), bloque)
        # El servidor tampoco lo agrega aunque el navegador lo pida.
        self.authenticate(None, None)
        html = self.url_open(self.plantilla_cama.website_url).text
        token = re.search(r'name="csrf_token" value=[\'"]([^\'"]+)', html).group(1)
        respuesta = self.url_open('/dcasa/carrito/combo', allow_redirects=False, data={
            'csrf_token': token, 'cama_id': self.cama_king.id, 'colchon_id': self.colchon_sin.id})
        self.assertNotIn('/shop/cart', respuesta.headers['Location'])

    def test_si_ninguno_tiene_existencias_no_se_ofrece_cama_mas_colchon(self):
        self.agotar(self.colchon_sin)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'agotado')
        self.assertFalse(combo['agregable'])
        html = self.ficha()
        bloque = self.bloque(html)
        self.assertIn('Los colchones de este combo están agotados por ahora.', bloque)
        self.assertNotIn('Cama + colchón', bloque, 'no se ofrece')
        self.assertNotIn('o_dcasa_combo_modo_radio', html)
        self.assertNotIn('o_dcasa_combo_form_', html, 'sin formulario del combo')
        # «Solo la cama» sigue: el botón de Odoo dice qué agrega y su texto viene escrito.
        self.assertIn('id="add_to_cart"', html)
        self.assertRegex(html, r'<span class="o_dcasa_boton_texto">Agregar la cama · [^<]*</span>')
        self.assertIsNone(re.search(r'<a[^>]+href="[^"]*(wa\.me|whatsapp)', self.zona_de_comprar(html)),
                          'sin enlace de WhatsApp: Andrés y el pie cubren ese contacto')
        self.assertNotIn('Escríbenos por WhatsApp', self.zona_de_comprar(html))

    def test_todos_disponibles_es_el_caso_normal(self):
        self.dos_colchones()
        # «Otro colchón» solo se ofrece si hay otro colchón de la medida (publicado y que se pueda agregar) fuera del
        # combo; con los dos king dentro del combo y ninguno más publicado (setUpClass los despublica), no sale.
        self.assertEqual(len(self.radios(self.bloque(self.ficha()), 'colchon_id')), 2, 'los dos colchones del combo')
        otro = self.env['product.template'].create({
            'name': 'COLCHON DE PRUEBA KING OTRO', 'list_price': 350.0, 'type': 'consu', 'is_storable': True,
            'taxes_id': [Command.set(self.itbms.ids)], 'website_published': True, 'sale_ok': True,
            'allow_out_of_stock_order': self.VENDE_SIN_EXISTENCIAS}).product_variant_id
        self._stock(otro, 3)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'disponible')
        self.assertFalse(any(c['agotado'] for c in combo['colchones']))
        self.assertEqual([o['id'] for o in combo['otros']], [otro.id])
        self.assertEqual(len(self.radios(self.bloque(self.ficha()), 'colchon_id')), 3, 'dos colchones y «Otro colchón»')

    def test_un_colchon_sin_publicar_no_se_dice_agotado(self):
        self.colchon_sin.product_tmpl_id.website_published = False
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'no_agregable')
        bloque = self.bloque(self.ficha())
        self.assertIn('Este combo no se puede agregar al carrito desde aquí por ahora.', bloque)
        self.assertNotIn('agotados', bloque)
        self.assertNotIn('Cama + colchón', bloque)

    def test_un_colchon_con_existencias_negativas_tambien_esta_agotado(self):
        """En producción hay un colchón en −1 (movimientos por registrar): cuenta como agotado, no como «hay»."""
        self.agotar(self.colchon_sin, cantidad=-1)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'agotado')
        self.assertNotIn('o_dcasa_combo_modo_radio', self.ficha())

    def test_el_otro_colchon_agotado_tampoco_se_ofrece(self):
        """«Otro colchón» sigue la misma regla: el que no tiene unidades no está en la lista, y si ninguno tiene, la
        opción «Otro colchón» no sale."""
        self.agotar(self.colchon_king)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'disponible', 'el colchón del combo sí hay')
        self.assertEqual([o['agregable'] for o in combo['otros']], [False])
        bloque = self.bloque(self.ficha())
        self.assertEqual(len(self.radios(bloque, 'colchon_id')), 1, 'solo el colchón del combo, sin «Otro colchón»')
        self.assertNotIn('<select', bloque)
        self.assertNotIn('Con otro colchón no aplica', bloque)

    def test_el_servidor_no_agrega_un_colchon_agotado_ni_deja_una_combinacion_imposible(self):
        """Aunque alguien mande el formulario a mano: ni el colchón agotado del combo ni «otro» agotado entran al
        carrito (la ficha lo vuelve a la cama)."""
        self.agotar(self.colchon_sin)
        self.agotar(self.colchon_king)
        self.authenticate(None, None)
        html = self.url_open(self.plantilla_cama.website_url).text
        token = re.search(r'name="csrf_token" value=[\'"]([^\'"]+)', html)
        token = token.group(1) if token else self.url_open('/shop').text.split('csrf_token" value="')[1].split('"')[0]
        for datos in ({'colchon_id': self.colchon_sin.id}, {'colchon_id': 'otro', 'otro_id': self.colchon_king.id}):
            respuesta = self.url_open('/dcasa/carrito/combo', allow_redirects=False, data={
                'csrf_token': token, 'cama_id': self.cama_king.id, **datos})
            self.assertNotIn('/shop/cart', respuesta.headers['Location'], datos)
        carrito = self.env['sale.order'].sudo().search([('website_id', '=', self.sitio.id), ('state', '=', 'draft'),
                                                        ('partner_id', '=', self.sitio.user_id.partner_id.id)])
        self.assertFalse(carrito.order_line, 'no se agregó ni la cama sola')

    def test_la_tarjeta_de_promociones_no_ofrece_el_combo_con_el_colchon_agotado(self):
        """La tarjeta de /promociones («Agregar el combo al carrito») sigue la misma regla."""
        self.authenticate(None, None)
        antes = self.url_open('/promociones').text
        self.assertIn('Agregar el combo al carrito', antes, 'con colchón disponible la tarjeta lo ofrece')
        self.agotar(self.colchon_sin)
        despues = self.url_open('/promociones').text
        self.assertNotIn('Agregar el combo al carrito', despues)


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebColchonAgotado(ColchonAgotadoPruebas, ComboWebSelectorCommon):
    """Como producción: «Vender sin existencias» encendido (el catálogo se carga así). Aquí la regla de Odoo
    (``_is_sold_out``) nunca da agotado; el colchón sin unidades se esconde por sus unidades libres."""

    VENDE_SIN_EXISTENCIAS = True
    allow_inherited_tests_method = True    # Odoo solo corre los test_* definidos en la propia clase, no los del mixin

    def test_la_cama_sin_unidades_sigue_con_su_combo_como_el_sitio_la_vende_hoy(self):
        """La regla de las unidades es de los colchones: una cama con el permiso encendido se sigue agregando (se
        confirma por WhatsApp, como hoy) y su combo con un colchón que sí hay no se esconde."""
        self.agotar(self.cama_king)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'disponible')
        self.assertTrue(combo['cama_agregable'])
        self.assertIn('o_dcasa_combo_modo_radio', self.ficha())


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebColchonAgotadoSinPermiso(ColchonAgotadoPruebas, ComboWebSelectorCommon):
    """Con «Vender sin existencias» apagado: la regla de la tienda (``_is_sold_out``) también lo da por agotado."""

    VENDE_SIN_EXISTENCIAS = False
    allow_inherited_tests_method = True    # Odoo solo corre los test_* definidos en la propia clase, no los del mixin

    def test_la_cama_agotada_no_ofrece_el_combo(self):
        self.agotar(self.cama_king)
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        self.assertEqual(combo['estado'], 'sin_cama')
        html = self.ficha()
        self.assertNotIn('o_dcasa_combo_web', html)
        self.assertIn('Agregar al carrito', html, 'la ficha de siempre')


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebSinAhorro(ComboWebSelectorCommon):
    """«Te ahorras» solo si el ahorro es mayor que cero y comprobado: nunca «Te ahorras $0.00»."""

    def test_con_otro_colchon_no_hay_te_ahorras(self):
        bloque = self.bloque(self.ficha())
        # El resumen de «Otro colchón» es el bloque con data-opcion="otro" (hasta «Cambiar colchón»). Antes se partía
        # por «o_dcasa_lleva_otro», un prefijo que comparten sus clases internas (_foto, _nombre, _total): se cortaba
        # antes del aviso y la prueba fallaba aunque la ficha lo decía.
        self.assertIn('data-opcion="otro"', bloque, 'hay otro colchón de la medida: la opción existe')
        otro = bloque.split('data-opcion="otro"')[1].split('o_dcasa_cambiar')[0]
        self.assertIn('Con otro colchón no aplica el precio del combo', otro)
        self.assertNotIn('Te ahorras', otro)
        self.assertNotIn('Por separado', otro)
        self.assertNotIn('$0.00', bloque.replace('$ 0.00', '$0.00'))

    def test_un_ahorro_en_cero_no_se_pinta_aunque_llegue_asi(self):
        """Aunque el cálculo diera ahorro cero (o negativo) el bloque no escribe «Te ahorras»: se decide con
        ``hay_ahorro`` (ahorro > 0 y las piezas sueltas cuestan más que el combo), no con el texto."""
        combo = self.cama_king._dcasa_combo_web(self.sitio, self.tarifa)
        for ahorro, hay in ((0.0, False), (-5.0, False)):
            falso = {**combo, 'colchones': [{**combo['colchones'][0], 'ahorro': ahorro, 'hay_ahorro': hay,
                                             'ahorro_texto': self.sitio.currency_id.format(ahorro)}]}
            html = self.env['ir.qweb']._render('dcasa_catalogo.combo_web_bloque', {
                'combo': falso, 'product_variant': self.cama_king, 'website': self.sitio})
            html = str(html)
            self.assertIn('Llevas:', html)
            self.assertNotIn('Te ahorras', html)
            self.assertNotIn('Por separado', html)
        # Y con ahorro de verdad, sí.
        html = str(self.env['ir.qweb']._render('dcasa_catalogo.combo_web_bloque', {
            'combo': combo, 'product_variant': self.cama_king, 'website': self.sitio}))
        self.assertIn('Te ahorras', html)
        self.assertIn(f'{AHORRO:,.2f}', html)


class ComboWebColoresCommon(ComboWebSelectorCommon):
    """Una cama king de colores (el blanco cuesta 50 más) con el mismo combo de la campaña: dos bloques."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        color = cls.env['product.attribute'].create({
            'name': 'Color del selector', 'create_variant': 'always',
            'value_ids': [Command.create({'name': 'Negro'}), Command.create({'name': 'Blanco'})]})
        cls.cama_colores = cls.env['product.template'].create({
            'name': 'CAMA DE PRUEBA KING COLORES', 'list_price': 400.0, 'type': 'consu', 'is_storable': True,
            'invoice_policy': 'order', 'taxes_id': [Command.set(cls.itbms.ids)], 'website_published': True,
            'sale_ok': True, 'attribute_line_ids': [Command.create({
                'attribute_id': color.id, 'value_ids': [Command.set(color.value_ids.ids)]})]})
        cls.cama_colores.attribute_line_ids.product_template_value_ids.filtered(
            lambda v: v.name == 'Blanco').price_extra = 50.0
        cls.negro, cls.blanco = cls._por_medida(cls.cama_colores, 'Negro', 'Blanco')
        cls.cama_colores.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': CAMPANA_CAMA})
        cls.cama_colores.with_user(cls.gerencia).write({
            'dcasa_campana_combo_precio': TOTAL, 'dcasa_campana_combo_colchon_ids': [Command.set(cls.colchon_sin.ids)]})
        for variante in (cls.negro, cls.blanco):
            cls._stock(variante, 5)


@tagged('post_install', '-at_install', 'combo_web')
class TestComboWebVariantes(ComboWebColoresCommon):

    def test_cada_variante_trae_su_bloque_con_su_colchon_marcado(self):
        """Los radios de colchón de cada variante se llaman igual (``colchon_id``) y viajan en formularios distintos:
        si el navegador leyera esos radios antes que sus formularios, caerían en un solo grupo y solo quedaría marcado
        el de la última variante (se vio con un color de prueba). Por eso los formularios van ANTES del de Odoo."""
        self.authenticate(None, None)
        html = self.url_open(self.cama_colores.website_url).text
        formas = [m.start() for m in re.finditer(r'<form[^>]*action="/dcasa/carrito/combo"', html)]
        radios = [m.start() for m in re.finditer(r'class="o_dcasa_colchon_radio"', html)]
        self.assertEqual(len(formas), 2, 'un formulario por variante')
        self.assertLess(max(formas), min(radios), 'los formularios se leen antes que los radios que les pertenecen')
        self.assertLess(max(formas), html.index('o_dcasa_combo_modos'))
        secciones = html.split('o_dcasa_combo_web o_dcasa_combo_web_elegir')[1:]
        self.assertEqual(len(secciones), 2)
        for seccion in secciones:
            marcados = [r for r in self.radios(seccion.split('</section>')[0], 'colchon_id') if 'checked' in r]
            self.assertEqual(len(marcados), 1, 'cada bloque trae su colchón marcado')
        # Y solo se ve el de la variante que pinta la página; cada una con el precio de su cama.
        combos = {c['cama'].id: c for c in self.cama_colores._dcasa_combo_web_variantes(self.sitio, self.tarifa)}
        self.assertEqual(set(combos), {self.negro.id, self.blanco.id})
        self.assertEqual(combos[self.negro.id]['cama_precio'], CAMPANA_CAMA)
        self.assertEqual(combos[self.blanco.id]['cama_precio'], CAMPANA_CAMA + 50.0)
