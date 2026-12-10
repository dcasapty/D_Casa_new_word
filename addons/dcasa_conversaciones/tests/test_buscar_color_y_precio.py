"""Juan busca como habla el cliente (pedido de la dueña, 2026-12-09): el color en español aunque la ficha lo traiga en
inglés («cama full gris» → «CAMA FULL DARK GREY 6220») y el precio que dice («la de 79», «la de $74.99»), a un dólar
o menos del precio de ahora (el de campaña, si rige) o del normal.

La base de pruebas puede traer el catálogo de verdad (con otras camas full grises, negras o blancas): las búsquedas van
acotadas a la categoría de estas tres camas, para que se vea qué devuelve de ellas y nada más."""
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from .test_herramientas import HerramientasCase

OSCURA = 'Cama Full Dark Grey 6220'
CLARA = 'Cama Full Light Grey 6220'
NEGRA = 'Cama Full Black UP004'
CATEGORIA = 'Zzcamasfull'


@tagged('post_install', '-at_install')
class TestBuscarPorColorYPrecio(HerramientasCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.env['ir.config_parameter'].sudo().set_param('dcasa_black_weekend.activo', '0')
        cls.campana = cls.env['dcasa.campana'].search([('website_id', '=', cls.website.id)]) \
            or cls.env['dcasa.campana'].create({'website_id': cls.website.id})
        cls.campana.write({'name': 'Black Friday', 'fecha_inicio': False, 'fecha_fin': False})
        cls.env.ref('base.group_user').write({
            'implied_ids': [Command.link(cls.env.ref('product.group_product_pricelist').id)]})
        cls.env['dcasa.campana']._dcasa_tarifa_del_sitio()
        camas = cls.env['product.public.category'].create({'name': CATEGORIA})
        Template = cls.env['product.template']
        base = {'type': 'consu', 'sale_ok': True, 'is_published': True,
                'public_categ_ids': [Command.set(camas.ids)]}
        cls.oscura = Template.create({**base, 'name': 'CAMA FULL DARK GREY 6220', 'default_code': 'ZZ6220-DG',
                                      'list_price': 79.99})
        cls.clara = Template.create({**base, 'name': 'CAMA FULL LIGHT GREY 6220', 'default_code': 'ZZ6220-LG',
                                     'list_price': 79.99})
        cls.negra = Template.create({**base, 'name': 'Cama Full Black UP004', 'default_code': 'ZZUP004',
                                     'list_price': 129.99})

    def buscar(self, argumentos):
        return self.salida('buscar_productos', {'categoria': CATEGORIA, **argumentos})

    def nombres(self, argumentos):
        return [p['nombre'] for p in self.buscar(argumentos)['productos']]

    def campana_para_la_oscura(self):
        """Black Friday hoy, con la gris oscura a $74.99 (la normal sigue en $79.99)."""
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1)})
        self.oscura.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': 74.99})
        self.assertEqual(self.env['brian.herramientas'].sudo()._j_precio(self.oscura)[:2], (74.99, 79.99))

    # --- Colores ---------------------------------------------------------------------------------------------------

    def test_cama_full_gris_encuentra_las_dos_grises(self):
        self.assertCountEqual(self.nombres({'consulta': 'cama full gris'}), [OSCURA, CLARA])
        self.assertCountEqual(self.nombres({'consulta': 'Camas Full GRISES'}), [OSCURA, CLARA])

    def test_gris_oscuro_y_gris_claro_no_se_mezclan(self):
        self.assertEqual(self.nombres({'consulta': 'cama full gris oscuro'}), [OSCURA])
        self.assertEqual(self.nombres({'consulta': 'cama gris claro'}), [CLARA])

    def test_cama_full_negra_encuentra_la_black(self):
        self.assertEqual(self.nombres({'consulta': 'cama full negra'}), [NEGRA])
        self.assertEqual(self.nombres({'consulta': 'cama full black'}), [NEGRA], 'en inglés, como siempre')

    def test_sin_categoria_tambien(self):
        """Lo que pide el cliente, tal cual: sin categoría, las tres salen entre lo que encuentra."""
        nombres = [p['nombre'] for p in self.salida('buscar_productos', {'consulta': 'zz6220 gris'})['productos']]
        self.assertCountEqual(nombres, [OSCURA, CLARA])
        nombres = [p['nombre'] for p in self.salida('buscar_productos', {'consulta': 'zzup004 negra'})['productos']]
        self.assertEqual(nombres, [NEGRA])

    def test_un_color_que_no_hay_no_trae_otra_cosa(self):
        self.assertEqual(self.nombres({'consulta': 'cama full blanca'}), [])

    # --- Precio ----------------------------------------------------------------------------------------------------

    def test_por_precio_encuentra_la_6220(self):
        self.campana_para_la_oscura()
        self.assertCountEqual(self.nombres({'consulta': 'cama full', 'precio': 79.99}), [OSCURA, CLARA],
                              'la oscura por su precio normal, la clara por el de siempre')
        self.assertCountEqual(self.nombres({'consulta': 'cama full', 'precio': 79}), [OSCURA, CLARA],
                              'a un dólar o menos')
        self.assertEqual(self.nombres({'consulta': 'cama full', 'precio': 74.99}), [OSCURA],
                         'el precio de campaña también cuenta')
        self.assertEqual(self.nombres({'consulta': 'cama full $74.99'}), [OSCURA], 'el «$» en la consulta basta')

    def test_un_numero_suelto_se_lee_como_precio_si_no_hay_otra_cosa(self):
        self.assertCountEqual(self.nombres({'consulta': 'la de 79'}), [OSCURA, CLARA])
        # Pero un modelo es un modelo: «cama 6220» busca por el nombre, no cosas de $6,220.
        self.assertCountEqual(self.nombres({'consulta': 'cama 6220'}), [OSCURA, CLARA])

    def test_el_precio_se_combina_con_el_color_y_con_las_palabras(self):
        self.assertEqual(self.nombres({'consulta': 'cama gris oscuro', 'precio': 80}), [OSCURA])
        self.assertCountEqual(self.nombres({'consulta': 'cama 6220', 'precio': 79}), [OSCURA, CLARA],
                              'el modelo de la consulta no se confunde con el precio')
        self.assertEqual(self.nombres({'consulta': 'cama UP004', 'precio': 79}), [],
                         'la Black no cuesta eso: no sale otra en su lugar')
        self.assertCountEqual(self.nombres({'consulta': '¿tienes la cama de 79?'}), [OSCURA, CLARA],
                              '«tienes» no es de ningún producto: no acota')

    def test_el_resultado_por_precio_tiene_el_formato_de_siempre(self):
        datos = self.buscar({'consulta': 'cama full', 'precio': 79})
        self.assertEqual(datos['encontrados'], 2)
        self.assertEqual(datos['mostrados'], 2)
        self.assertEqual(sorted(datos), ['encontrados', 'mostrados', 'nota', 'productos'])
        self.assertIn('sin ITBMS', datos['nota'])
        self.assertIn('Buscados por precio', datos['nota'])
        self.assertEqual({p['precio'] for p in datos['productos']}, {79.99})
        self.assertEqual(datos['productos'][0]['precio_texto'], '$79.99 + ITBMS')

    def test_sin_nada_de_ese_precio_no_niega(self):
        datos = self.buscar({'consulta': 'cama full', 'precio': 300})
        self.assertEqual(datos['productos'], [])
        self.assertEqual(datos['estado'], 'busca_de_nuevo')
        self.assertIn('$300.00', datos['nota'])
        self.assertIn('no le digas al cliente que no lo manejamos', datos['nota'])

    def test_lo_no_publicado_no_sale_por_precio(self):
        self.clara.is_published = False
        self.assertEqual(self.nombres({'consulta': 'cama full', 'precio': 79.99}), [OSCURA])

    def test_un_precio_que_no_es_numero_se_explica(self):
        for malo in ('barato', 0, -5, True):
            with self.subTest(precio=malo):
                self.assertIn('El precio va en dólares', self.error('buscar_productos',
                                                                    {'consulta': 'cama', 'precio': malo}))
        self.assertCountEqual(self.nombres({'consulta': 'cama full', 'precio': '$79.99'}), [OSCURA, CLARA],
                              'el texto «$79.99» se entiende')

    def test_la_herramienta_publica_el_precio_en_su_esquema(self):
        spec = self.env['brian.herramientas']._todas()['juan_buscar_productos']
        self.assertEqual(spec['parametros']['precio']['type'], 'number')
        self.assertNotIn('precio', spec['requeridos'])
        self.assertTrue(any('precio=79' in ejemplo for ejemplo in spec['ejemplos']))
