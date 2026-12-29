"""Juan y Andrés (el chat de la tienda) dicen el precio que cobra el carrito: durante una campaña del sitio con
precio de campaña (website_dcasa, models/campana.py), ese, con el normal de referencia (pedido de la dueña, 2026-11-15).
"""
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPrecioDeCampanaEnLaFicha(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        param = cls.env['ir.config_parameter'].sudo()
        param.set_param('dcasa_black_weekend.activo', '0')
        cls.campana = cls.env['dcasa.campana'].search([('website_id', '=', cls.website.id)]) \
            or cls.env['dcasa.campana'].create({'website_id': cls.website.id})
        cls.campana.write({'name': 'Black Friday', 'fecha_inicio': False, 'fecha_fin': False})
        cls.cama = cls.env['product.template'].create({
            'name': 'CAMA FICHA CAMPAÑA', 'list_price': 200.0, 'is_published': True, 'sale_ok': True,
            'dcasa_combo': 'Combo con colchón First Class $469.99',
            'public_categ_ids': [Command.set(cls.env.ref('website_dcasa.public_category_recamaras').ids)],
        })
        cls.herramientas = cls.env['brian.herramientas'].sudo()
        cls.env.ref('base.group_user').write({
            'implied_ids': [Command.link(cls.env.ref('product.group_product_pricelist').id)]})
        cls.env['dcasa.campana']._dcasa_tarifa_del_sitio()

    def test_sin_campana_el_precio_de_siempre(self):
        ficha = self.herramientas._j_ficha_corta(self.cama, '')
        self.assertEqual(ficha['precio'], 200.0)
        self.assertNotIn('precio de', ficha['precio_texto'])
        for llave in ('precio_tarjeta_texto', 'precio_normal_texto', 'campana'):
            self.assertNotIn(llave, ficha, 'sin campaña, la tarjeta usa precio_texto tal cual')

    def test_en_campana_el_de_campana_con_el_normal(self):
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1)})
        self.cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 150.0})
        ficha = self.herramientas._j_ficha_corta(self.cama, '')
        self.assertEqual(ficha['precio'], 150.0)
        self.assertIn('$150.00', ficha['precio_texto'])
        self.assertIn('precio de Black Friday', ficha['precio_texto'])
        self.assertIn('$200.00', ficha['precio_texto'])

    def test_en_campana_la_tarjeta_lleva_el_precio_solo_y_el_normal_aparte(self):
        """La tarjeta de Andrés mostraba «$150.00 + ITBMS (precio de Black Fr» (2026-12-10): el precio de la tarjeta
        va sin la nota, el normal y la campaña en sus llaves; ``precio_texto`` sigue igual para Juan."""
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1)})
        self.cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 150.0})
        ficha = self.herramientas._j_ficha_corta(self.cama, '')
        mas = ' + ITBMS' if ficha['mas_itbms'] else ''
        self.assertEqual(ficha['precio_tarjeta_texto'], f'$150.00{mas}')
        self.assertEqual(ficha['precio_normal_texto'], '$200.00')
        self.assertEqual(ficha['campana'], 'Black Friday')
        self.assertEqual(ficha['precio_texto'],
                         f"{ficha['precio_tarjeta_texto']} (precio de Black Friday; el normal es $200.00)")

    def test_campana_programada_todavia_no(self):
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy + timedelta(days=5), 'fecha_fin': hoy + timedelta(days=8)})
        self.cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 150.0})
        self.assertEqual(self.herramientas._j_ficha_corta(self.cama, '')['precio'], 200.0)

    def test_cada_medida_baja_lo_mismo_en_la_ficha_completa(self):
        medida = self.env['product.attribute'].create({'name': 'Medida ficha', 'create_variant': 'always'})
        full, king = self.env['product.attribute.value'].create([
            {'name': 'Full', 'attribute_id': medida.id}, {'name': 'King', 'attribute_id': medida.id}])
        self.cama.write({'attribute_line_ids': [Command.create({
            'attribute_id': medida.id, 'value_ids': [Command.set([full.id, king.id])]})]})
        self.cama.attribute_line_ids.product_template_value_ids.filtered(
            lambda v: v.product_attribute_value_id == king).price_extra = 60.0
        self.env.ref('base.group_user').write({
            'implied_ids': [Command.link(self.env.ref('product.group_product_pricelist').id)]})
        self.env['dcasa.campana']._dcasa_tarifa_del_sitio()
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1)})
        self.cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 150.0})
        precios = sorted(v['precio'] for v in self.herramientas._j_ficha_completa(self.cama)['variantes'])
        self.assertEqual(precios, [150.0, 210.0], 'la King conserva sus 60 de diferencia')
        combo = self.herramientas._j_combo(self.cama)
        self.assertEqual(combo and combo['precio'], 469.99, 'el combo es intocable: sigue con su precio de siempre')

    def test_el_combo_de_la_campana_va_en_la_ficha_y_tapa_el_del_catalogo(self):
        """Diagnóstico de Reyes (2026-12-09): Juan ve el total cama + colchón del anuncio y con qué colchones."""
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1)})
        cama = self.env['product.template'].create({
            'name': 'CAMA FICHA COMBO KING', 'list_price': 400.0, 'is_published': True, 'sale_ok': True,
            'dcasa_combo': 'Combo con colchón First Class $699.99'})
        colchon = self.env['product.product'].create({
            'name': 'COLCHON FICHA COMBO KING', 'list_price': 280.0, 'is_published': True, 'sale_ok': True})
        cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 385.0})
        cama.write({'dcasa_campana_combo_precio': 600.0, 'dcasa_campana_combo_colchon_ids': [Command.set(colchon.ids)]})
        ficha = self.herramientas._j_ficha_corta(cama, '')
        combo = ficha['combo_de_campana']
        self.assertEqual(combo['nombre'], 'Combo del Black Friday', 'el mismo nombre que la ficha y el carrito')
        self.assertEqual(combo['precio'], 600.0)
        self.assertIn('$600.00', combo['precio_texto'])
        self.assertEqual(combo['colchones'][0]['producto_id'], colchon.id)
        self.assertTrue(combo['colchones'][0]['cotizable'])
        self.assertIsNone(ficha['combo'], 'el texto del catálogo no se dice mientras rige el de la campaña')
        self.campana.write({'fecha_inicio': hoy - timedelta(days=9), 'fecha_fin': hoy - timedelta(days=5)})
        ficha = self.herramientas._j_ficha_corta(cama, '')
        self.assertIsNone(ficha['combo_de_campana'])
        self.assertEqual(ficha['combo']['precio'], 699.99)

    def test_el_combo_de_la_campana_solo_con_las_variantes_en_que_el_carrito_lo_cobra(self):
        """Revisión del combo en la web (2026-12-10): un color que cuesta más puede dejar el precio de campaña de la
        cama en el total del combo o encima; ahí el carrito no lo cobra y Juan y Andrés no lo ofrecen."""
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1)})
        color = self.env['product.attribute'].create({
            'name': 'Color ficha combo', 'create_variant': 'always',
            'value_ids': [Command.create({'name': 'Negro'}), Command.create({'name': 'Blanco'})]})
        cama = self.env['product.template'].create({
            'name': 'CAMA FICHA COMBO KING COLORES', 'list_price': 400.0, 'is_published': True, 'sale_ok': True,
            'attribute_line_ids': [Command.create({'attribute_id': color.id,
                                                   'value_ids': [Command.set(color.value_ids.ids)]})]})
        colchon = self.env['product.product'].create({
            'name': 'COLCHON FICHA COMBO KING COLORES', 'list_price': 280.0, 'is_published': True, 'sale_ok': True})
        valores = cama.attribute_line_ids.product_template_value_ids
        negro = cama.product_variant_ids.filtered(lambda v: v.product_template_attribute_value_ids.name == 'Negro')
        cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 385.0})
        cama.write({'dcasa_campana_combo_precio': 600.0, 'dcasa_campana_combo_colchon_ids': [Command.set(colchon.ids)]})
        combo = self.herramientas._j_combo_de_campana(cama)
        self.assertNotIn('variantes', combo, 'con las dos variantes el combo vale para toda la cama')
        valores.filtered(lambda v: v.name == 'Blanco').price_extra = 300.0   # blanco en campaña: 685, más que 600
        cama.product_variant_ids.invalidate_recordset()
        combo = self.herramientas._j_combo_de_campana(cama)
        self.assertEqual([v['producto_id'] for v in combo['variantes']], negro.ids)
        self.assertIn('«variantes»', combo['nota'])
        self.assertEqual([c['producto_id'] for c in combo['colchones']], colchon.ids)
        valores.filtered(lambda v: v.name == 'Negro').price_extra = 300.0
        cama.product_variant_ids.invalidate_recordset()
        self.assertIsNone(self.herramientas._j_combo_de_campana(cama), 'sin variante que lo cobre, no hay combo')

    def test_descuento_solo_en_la_web_se_dice_aparte(self):
        """El 15 % de un día en la página: el precio de la ficha sigue siendo el de una cotización por el chat."""
        ahora = fields.Datetime.now()
        self.assertNotIn('oferta_web', self.herramientas._j_ficha_corta(self.cama, ''))
        self.campana.write({'dcasa_web_descuento': 15, 'dcasa_web_desde': ahora - timedelta(hours=1),
                            'dcasa_web_hasta': ahora + timedelta(hours=1)})
        ficha = self.herramientas._j_ficha_corta(self.cama, '')
        self.assertEqual(ficha['precio'], 200.0)
        self.assertIn('15 %', ficha['oferta_web'])
        self.assertIn('$170.00', ficha['oferta_web'])
        self.campana.dcasa_web_hasta = ahora - timedelta(minutes=1)
        self.assertNotIn('oferta_web', self.herramientas._j_ficha_corta(self.cama, ''))
