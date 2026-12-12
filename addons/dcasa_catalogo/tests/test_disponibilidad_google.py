"""Los datos estructurados de la ficha (JSON-LD) dicen la misma disponibilidad que la ficha (docs/SEO.md).

La etiqueta «Disponible», «Quedan pocas» o «Agotado» sale de ``product.template._dcasa_disponibilidad`` (la regla vive
en ``dcasa_base/disponibilidad.py``); para Google es ``InStock``, ``LimitedAvailability`` u ``OutOfStock``. Solo se
publica con el ajuste del sitio «Decirle a Google si hay existencias» (apagado de fábrica): hasta que el inventario esté
al día, Google no recibe nada de existencias (ni la de Odoo, que cuenta existencias sin confirmar).
"""
import json
import re

from odoo import Command
from odoo.tests import HttpCase, tagged

SCHEMA = 'https://schema.org/'


def _ofertas(html):
    """Las ofertas (``offers``) de todos los productos y variantes del JSON-LD de la página."""
    ofertas = []
    for crudo in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        dato = json.loads(crudo)
        for bloque in dato if isinstance(dato, list) else [dato]:
            if bloque.get('@type') == 'Product':
                ofertas.append(bloque['offers'])
            for variante in bloque.get('hasVariant') or ():
                ofertas.append(variante['offers'])
    return ofertas


@tagged('post_install', '-at_install')
class TestDisponibilidadParaGoogle(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        Plantilla = cls.env['product.template']
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True,
                'allow_out_of_stock_order': True, 'list_price': 199.99}
        cls.muchas = Plantilla.create({**base, 'name': 'ZZMESA GOOGLE DISPONIBLE'})
        cls.pocas = Plantilla.create({**base, 'name': 'ZZMESA GOOGLE POCAS'})
        cls.agotada = Plantilla.create({**base, 'name': 'ZZMESA GOOGLE AGOTADA'})
        cls.sin_control = Plantilla.create({**base, 'name': 'ZZMESA GOOGLE SIN INVENTARIO', 'is_storable': False})
        tamano = cls.env['product.attribute'].create({
            'name': 'Zztamaño google', 'create_variant': 'always',
            'value_ids': [Command.create({'name': 'Zzqueen g'}), Command.create({'name': 'Zzking g'})]})
        cls.colchon = Plantilla.create({
            **base, 'name': 'ZZCOLCHÓN GOOGLE',
            'attribute_line_ids': [Command.create({'attribute_id': tamano.id,
                                                   'value_ids': [Command.set(tamano.value_ids.ids)]})]})
        cls.queen = cls.colchon.product_variant_ids.filtered(lambda v: 'Zzqueen g' in v.display_name)
        cls.king = cls.colchon.product_variant_ids.filtered(lambda v: 'Zzking g' in v.display_name)
        bodega = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        for variante, cantidad in ((cls.muchas.product_variant_id, 12), (cls.pocas.product_variant_id, 3),
                                   (cls.queen, 20), (cls.king, 0)):
            if cantidad:
                cls.env['stock.quant']._update_available_quantity(variante, bodega.lot_stock_id, cantidad)

    def _oferta(self, plantilla):
        ofertas = _ofertas(self.url_open(plantilla.website_url).text)
        self.assertEqual(len(ofertas), 1, plantilla.name)
        return ofertas[0]

    def test_apagado_de_fabrica_ninguna_ficha_dice_nada_de_existencias(self):
        self.assertFalse(self.website.dcasa_seo_disponibilidad)
        for plantilla in (self.muchas, self.pocas, self.agotada, self.sin_control):
            with self.subTest(producto=plantilla.name):
                self.assertNotIn('availability', self._oferta(plantilla))
        for oferta in _ofertas(self.url_open(self.colchon.website_url).text):
            self.assertNotIn('availability', oferta)

    def test_encendido_google_lee_lo_mismo_que_dice_la_ficha(self):
        self.website.dcasa_seo_disponibilidad = True
        for plantilla, estado, schema in ((self.muchas, 'disponible', 'InStock'),
                                          (self.pocas, 'pocas', 'LimitedAvailability'),
                                          (self.agotada, 'agotado', 'OutOfStock'),
                                          (self.sin_control, 'disponible', 'InStock')):
            with self.subTest(producto=plantilla.name):
                self.assertEqual(plantilla._dcasa_disponibilidad(), estado)
                self.assertEqual(self._oferta(plantilla)['availability'], SCHEMA + schema)

    def test_cada_medida_dice_la_suya(self):
        self.website.dcasa_seo_disponibilidad = True
        self.assertEqual(self.queen._dcasa_disponibilidad_schema(), SCHEMA + 'InStock')
        self.assertEqual(self.king._dcasa_disponibilidad_schema(), SCHEMA + 'OutOfStock')
        por_url = {}
        for crudo in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>',
                                self.url_open(self.colchon.website_url).text, re.S):
            dato = json.loads(crudo)
            for bloque in dato if isinstance(dato, list) else [dato]:
                if bloque.get('@type') == 'ProductGroup':
                    self.assertEqual(bloque['productGroupID'], self.colchon.dcasa_codigo_publico)
                for variante in bloque.get('hasVariant') or ():
                    por_url[variante['url']] = variante['offers']['availability']
        self.assertEqual(sorted(por_url.values()), [SCHEMA + 'InStock', SCHEMA + 'OutOfStock'])

    def test_un_cambio_de_existencias_cambia_lo_que_lee_google(self):
        self.website.dcasa_seo_disponibilidad = True
        self.assertEqual(self._oferta(self.agotada)['availability'], SCHEMA + 'OutOfStock')
        bodega = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(self.agotada.product_variant_id, bodega.lot_stock_id, 4)
        self.assertEqual(self._oferta(self.agotada)['availability'], SCHEMA + 'LimitedAvailability')
