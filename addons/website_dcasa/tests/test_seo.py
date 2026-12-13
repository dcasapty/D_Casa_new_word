"""SEO técnico (docs/SEO.md): lo que Google y WhatsApp leen del sitio y no se ve en pantalla.

Nada llama a Google: son páginas del propio servidor de pruebas.
"""
import base64
import html as html_lib
import io
import json
import re
from unittest.mock import patch

from markupsafe import Markup
from PIL import Image

from odoo import Command
from odoo.addons.website_dcasa.models.buscador import robots_de
from odoo.addons.website_dcasa.models.seo import (
    RE_ARCHIVO_SEARCH_CONSOLE,
    SEO_PAGINAS,
    normalizar_search_console,
    texto_plano,
)
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from .ajustes_navegador import GuardarAjustesComoElNavegador, sitio_por_codigo
from .http_flush import HttpConFlush

ARCHIVO = 'google1234567890abcdef.html'
ID_GA = 'G-ABC123XYZ4'


def _meta(html, atributo, nombre):
    """El ``content`` de ``<meta name|property="nombre">`` sin entidades de HTML (como lo lee Google)."""
    hallado = re.search(rf'<meta[^>]*{atributo}="{re.escape(nombre)}"[^>]*content="([^"]*)"', html)
    return html_lib.unescape(hallado.group(1)) if hallado else None


def _titulo(html):
    return html_lib.unescape(re.search(r'<title>(.*?)</title>', html, re.S).group(1))


def _json_ld(html):
    bloques = []
    for crudo in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        dato = json.loads(crudo)
        bloques.extend(dato if isinstance(dato, list) else [dato])
    return bloques


@tagged('post_install', '-at_install')
class TestPaginasSinIndice(TransactionCase):
    """El carrito y el pago son de una persona: ``noindex``. La regla es una función pura (``robots_de``)."""

    def test_el_recorrido_de_compra_y_el_portal_no_se_indexan(self):
        for ruta in ('/shop/cart', '/shop/checkout', '/shop/address', '/shop/payment', '/shop/confirmation',
                     '/shop/extra_info', '/shop/cart/update', '/payment/status', '/payment/pay', '/my', '/my/orders',
                     '/es/shop/cart', '/es_419/payment/confirmation', '/socios/registro', '/socios/cuenta',
                     '/socios/canjes/ABC123', '/socios/pin/codigo'):
            with self.subTest(ruta=ruta):
                self.assertEqual(robots_de(ruta, {}), 'noindex')

    def test_lo_que_si_se_indexa_no_lleva_noindex(self):
        for ruta in ('/', '/shop', '/shop/page/2', '/shop/category/salas-1', '/shop/cama-king-10', '/visitanos',
                     '/privacidad', '/terminos', '/contactus', '/socios', '/promociones', '/shop/cartera-5',
                     '/shop/paymentx', '/payments', '/mynd', '/socios/premios', '/socios/terminos'):
            with self.subTest(ruta=ruta):
                self.assertIsNone(robots_de(ruta, {}))

    def test_lo_de_antes_sigue_igual(self):
        self.assertEqual(robots_de('/web/login', {}), 'noindex')
        self.assertEqual(robots_de('/shop', {'search': 'cama'}), 'noindex, follow')
        self.assertEqual(robots_de('/website/search', {}), 'noindex, follow')


@tagged('post_install', '-at_install')
class TestSeoDelSitio(HttpConFlush):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.recamaras = cls.env.ref('website_dcasa.public_category_recamaras')
        valores = {
            'name': 'CAMA PRUEBA SEO', 'list_price': 150.0, 'is_published': True, 'taxes_id': [Command.clear()],
            'description_sale': 'Cama de prueba para el SEO.',
            'public_categ_ids': [Command.set(cls.recamaras.ids)],
        }
        if 'is_storable' in cls.env['product.template']._fields:
            valores['is_storable'] = True
        cls.cama = cls.env['product.template'].create(valores)
        cls.website.domain = False
        cls.env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://dcasapty.com')

    # -- Carrito y pago ----------------------------------------------------------------------------------------

    def test_el_carrito_y_el_estado_de_un_pago_dicen_noindex(self):
        for ruta in ('/shop/cart', '/payment/status'):
            with self.subTest(ruta=ruta):
                respuesta = self.url_open(ruta)
                self.assertEqual(respuesta.status_code, 200, ruta)
                self.assertEqual(respuesta.headers.get('X-Robots-Tag'), 'noindex')
                self.assertEqual(_meta(respuesta.text, 'name', 'robots'), 'noindex')

    def test_la_tienda_y_la_ficha_se_indexan(self):
        for ruta in ('/', '/shop', self.cama.website_url, '/visitanos', '/privacidad', '/terminos'):
            with self.subTest(ruta=ruta):
                respuesta = self.url_open(ruta)
                self.assertNotIn('X-Robots-Tag', respuesta.headers)
                self.assertIsNone(_meta(respuesta.text, 'name', 'robots'))

    # -- Título y descripción al compartir -----------------------------------------------------------------------

    def test_cada_pagina_dice_su_descripcion_y_sus_etiquetas_al_compartir_coinciden(self):
        for ruta in ('/shop', '/visitanos', '/privacidad', '/terminos', '/contactus'):
            with self.subTest(ruta=ruta):
                html = self.url_open(ruta).text
                descripcion = _meta(html, 'name', 'description')
                self.assertTrue(descripcion, f'{ruta} no trae descripción')
                self.assertNotIn('Esta es la página', descripcion, 'texto de ejemplo de Odoo')
                titulo = _titulo(html)
                for etiqueta, atributo in (('og:title', 'property'), ('twitter:title', 'name')):
                    self.assertEqual(_meta(html, atributo, etiqueta), titulo, f'{ruta} {etiqueta}')
                for etiqueta, atributo in (('og:description', 'property'), ('twitter:description', 'name')):
                    self.assertEqual(_meta(html, atributo, etiqueta), descripcion, f'{ruta} {etiqueta}')
                for interno in ('Products', 'página Visítanos', 'marco de página', 'Contact Us'):
                    self.assertNotIn(interno, titulo, f'{ruta}: el título es el nombre interno de la vista')

    def test_cada_categoria_dice_su_descripcion_y_la_del_editor_manda(self):
        categorias = self.env['product.public.category'].search([('website_id', 'in', [False, self.website.id])])
        salas, recamaras = self.env.ref('website_dcasa.public_category_salas'), self.recamaras
        descripciones = {}
        for categoria in (salas, recamaras):
            html = self.url_open(f'/shop/category/{self.env["ir.http"]._slug(categoria)}').text
            descripcion = _meta(html, 'name', 'description')
            self.assertIn(categoria.name, descripcion)
            self.assertIn("D'CASA Panamá", descripcion)
            self.assertEqual(_meta(html, 'property', 'og:description'), descripcion)
            self.assertLessEqual(len(descripcion), 160)
            descripciones[categoria.name] = descripcion
        self.assertEqual(len(set(descripciones.values())), 2, 'una por categoría, no la de toda la tienda')
        self.assertTrue(categorias)
        recamaras.website_meta_description = 'La que escribió el dueño para recámaras.'
        html = self.url_open(f'/shop/category/{self.env["ir.http"]._slug(recamaras)}').text
        self.assertEqual(_meta(html, 'name', 'description'), 'La que escribió el dueño para recámaras.')
        tienda = _meta(self.url_open('/shop').text, 'name', 'description')
        self.assertIn('Tienda en línea de', tienda, 'el catálogo completo conserva la de toda la tienda')

    def test_las_paginas_con_titulo_propio_lo_conservan(self):
        portada = self.url_open('/').text
        self.assertEqual(_meta(portada, 'property', 'og:title'), _titulo(portada))
        ficha = self.url_open(self.cama.website_url).text
        self.assertEqual(_meta(ficha, 'property', 'og:title'), 'Cama Prueba Seo', 'el nombre del producto, sin sitio')
        self.assertEqual(_meta(ficha, 'property', 'og:description'), 'Cama de prueba para el SEO.')

    def test_titulos_largos_y_unicos(self):
        titulos = {}
        for ruta in ('/', '/shop', '/visitanos', '/privacidad', '/terminos', '/contactus', self.cama.website_url):
            titulo = _titulo(self.url_open(ruta).text)
            self.assertLessEqual(len(titulo), 70, f'{ruta}: título demasiado largo para Google')
            self.assertNotIn(titulo, titulos, f'{ruta} repite el título de {titulos.get(titulo)}')
            titulos[titulo] = ruta

    def test_una_descripcion_del_editor_manda_sobre_la_de_la_plantilla(self):
        """La del editor (SEO del producto) manda sobre la que arma la plantilla (descripción de venta)."""
        self.cama.website_meta_description = 'La que escribió el dueño.'
        html = self.url_open(self.cama.website_url).text
        self.assertEqual(_meta(html, 'name', 'description'), 'La que escribió el dueño.')
        self.assertEqual(_meta(html, 'property', 'og:description'), 'La que escribió el dueño.')

    def test_meta_social_respeta_un_titulo_puesto_a_proposito(self):
        sitio = self.website
        vista = self.env.ref('website_dcasa.pagina_visitanos')
        generico = f'{vista.name} | {sitio.name}'
        # El de Odoo (el nombre interno de la vista) se cambia por el título que dice la página…
        meta = sitio._dcasa_meta_social({'og:title': generico}, vista, Markup('Visítanos | D&#39;CASA Panamá'), None)
        self.assertEqual(meta['og:title'], "Visítanos | D'CASA Panamá", 'sin doble escape: «&amp;#39;»')
        # …uno distinto (SEO del editor, nombre del producto) se deja…
        meta = sitio._dcasa_meta_social({'twitter:title': 'Cama King'}, vista, 'Otro título', 'Una descripción')
        self.assertEqual(meta['twitter:title'], 'Cama King')
        self.assertEqual(meta['twitter:description'], 'Una descripción')
        # …y la descripción solo se agrega si falta.
        meta = sitio._dcasa_meta_social({'og:title': 'x', 'og:description': 'La del editor'}, vista, 'x', 'Otra')
        self.assertEqual(meta['og:description'], 'La del editor')
        self.assertEqual(sitio._dcasa_meta_social({}, vista, 'x', 'y'), {})
        self.assertEqual(sitio._dcasa_meta_social({'og:title': generico}, False, 'Nuevo', None)['og:title'], generico)

    def test_texto_plano_quita_las_entidades_del_markup(self):
        self.assertEqual(texto_plano(Markup('D&#39;CASA &amp; Co')), "D'CASA & Co")
        self.assertEqual(texto_plano("D'CASA"), "D'CASA")
        self.assertEqual(texto_plano(None), '')

    def test_contactus_deja_de_decir_el_texto_de_ejemplo_de_odoo(self):
        html = self.url_open('/contactus').text
        self.assertNotIn('Contact Us', _titulo(html))
        self.assertIn('Contáctanos', _titulo(html))
        self.assertIn('La Chorrera', _meta(html, 'name', 'description'))

    def test_seo_de_paginas_respeta_lo_escrito_y_se_puede_repetir(self):
        pagina = self.env['website.page'].search([('url', '=', '/contactus')], limit=1)
        idioma = self.env.lang or 'en_US'
        propio = pagina.with_context(lang=idioma)
        propio.write({'website_meta_title': 'Título del dueño', 'website_meta_description': 'Texto del dueño'})
        self.env['website']._dcasa_seo_paginas()
        self.assertEqual(propio.website_meta_title, 'Título del dueño')
        self.assertEqual(propio.website_meta_description, 'Texto del dueño')
        propio.write({'website_meta_title': 'Contact Us',
                      'website_meta_description': 'This is the contact us page of the website'})
        self.env['website']._dcasa_seo_paginas()
        self.assertEqual(propio.website_meta_title, SEO_PAGINAS['/contactus']['website_meta_title'])
        self.assertEqual(propio.website_meta_description, SEO_PAGINAS['/contactus']['website_meta_description'])
        self.env['website']._dcasa_seo_paginas()   # otra vez: nada cambia

    # -- Sitemap ----------------------------------------------------------------------------------------------

    def _sitemap(self):
        self.env['ir.attachment'].sudo().search([('url', '=like', '/sitemap%')]).unlink()   # la copia de 12 horas
        self.env.flush_all()
        respuesta = self.url_open('/sitemap.xml')
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.text

    def test_el_sitemap_trae_cada_ficha_publicada_con_su_fecha_y_las_categorias(self):
        oculta = self.env['product.template'].create({
            'name': 'CAMA OCULTA SEO', 'list_price': 10.0, 'is_published': False,
            'public_categ_ids': [Command.set(self.recamaras.ids)]})
        xml = self._sitemap()
        base = self.base_url()   # el sitemap dice la dirección con que se le pidió (el borde manda dcasapty.com)
        ficha = re.search(rf'<loc>{re.escape(base + self.cama.website_url)}</loc>\s*<lastmod>([^<]+)</lastmod>', xml)
        self.assertTrue(ficha, 'la ficha publicada va en el sitemap con su fecha')
        self.assertEqual(ficha.group(1), str(self.cama.write_date.date()))
        self.assertNotIn(oculta.website_url, xml, 'lo no publicado no va')
        categoria = f'/shop/category/{self.env["ir.http"]._slug(self.recamaras)}'
        for ruta in ('/shop', '/', '/visitanos', '/privacidad', '/terminos', categoria):
            self.assertIn(f'<loc>{base}{ruta}</loc>', xml, ruta)

    def test_el_sitemap_no_trae_la_pagina_de_informacion_de_odoo_ni_paginas_privadas(self):
        xml = self._sitemap()
        base = self.base_url()
        for ruta in ('/website/info', '/shop/cart', '/shop/checkout', '/web/login', '/my', '/mi-cuenta', '/choferes',
                     '/payment'):
            self.assertNotIn(f'<loc>{base}{ruta}</loc>', xml, ruta)
        self.assertNotIn('/website/info', xml)

    def test_la_informacion_de_odoo_no_es_publica(self):
        """«Odoo Information» lista los módulos instalados (Nómina, Conversaciones…): solo para el personal."""
        self.authenticate(None, None)
        self.assertEqual(self.url_open('/website/info').status_code, 404)
        new_test_user(self.env, login='seo_staff', password='clave-seo-staff-123', groups='base.group_user')
        self.authenticate('seo_staff', 'clave-seo-staff-123')
        self.assertEqual(self.url_open('/website/info').status_code, 200)

    # -- Texto alternativo de las fotos --------------------------------------------------------------------------

    @staticmethod
    def _foto(color):
        salida = io.BytesIO()
        Image.new('RGB', (800, 800), color).save(salida, format='JPEG')
        return base64.b64encode(salida.getvalue())

    def test_las_fotos_de_la_ficha_dicen_el_nombre_del_mueble_y_su_numero(self):
        producto = self.env['product.template'].create({
            'name': 'CAMA CON FOTOS SEO', 'list_price': 99.0, 'is_published': True, 'image_1920': self._foto('blue'),
            'public_categ_ids': [Command.set(self.recamaras.ids)],
            'product_template_image_ids': [
                Command.create({'name': 'Cama king (2)', 'image_1920': self._foto('red')}),
                Command.create({'name': 'Cama king (3)', 'image_1920': self._foto('green')})]})
        html = self.url_open(producto.website_url).text
        alts = re.findall(r'<img[^>]*class="[^"]*product_detail_img[^"]*"[^>]*alt="([^"]*)"', html)
        self.assertEqual(alts, ['Cama con Fotos Seo', 'Cama con Fotos Seo - foto 2', 'Cama con Fotos Seo - foto 3'])
        miniaturas = re.findall(r'<img[^>]*image_128[^>]*alt="([^"]*)"', html)
        self.assertEqual(sorted(set(miniaturas)), sorted(set(alts)), 'las miniaturas dicen lo mismo')
        for interno in ('CAMA CON FOTOS SEO', 'Cama king ('):
            self.assertNotIn(f'alt="{interno}', html)

    # -- Datos estructurados ----------------------------------------------------------------------------------

    def test_la_ficha_dice_su_direccion_canonica_y_el_nombre_en_formato_titulo(self):
        html = self.url_open(self.cama.website_url).text
        bloques = _json_ld(html)
        producto = next(b for b in bloques if b.get('@type') == 'Product')
        canonica = re.search(r'<link rel="canonical" href="([^"]+)"', html).group(1)
        self.assertEqual(producto['url'], canonica, 'el producto dice la misma dirección que el canonical')
        self.assertNotIn('?', producto['url'])
        self.assertEqual(producto['name'], 'Cama Prueba Seo')
        self.assertEqual(producto['offers']['price'], 150.0)
        self.assertEqual(producto['offers']['priceCurrency'], 'USD')
        self.assertRegex(producto['sku'], r'^DC-')
        self.assertNotIn('aggregateRating', json.dumps(bloques), 'sin opiniones publicadas no hay estrellas')
        migas = next(b for b in bloques if b.get('@type') == 'BreadcrumbList')['itemListElement']
        self.assertEqual(migas[-1]['name'], 'Cama Prueba Seo', 'la última miga es el producto, no en MAYÚSCULAS')

    def test_sin_el_ajuste_la_disponibilidad_no_sale_aunque_odoo_la_arme(self):
        """Odoo (website_sale_stock) pone InStock/OutOfStock con existencias sin confirmar: se quita siempre."""
        self.assertFalse(self.website.dcasa_seo_disponibilidad, 'apagado de fábrica')
        html = self.url_open(self.cama.website_url).text
        self.assertNotIn('availability', json.dumps(_json_ld(html)))

    def test_con_el_ajuste_sale_solo_la_disponibilidad_de_la_ficha(self):
        self.website.dcasa_seo_disponibilidad = True
        producto = self.env['product.product'].browse(self.cama.product_variant_id.id)
        with patch.object(type(producto), '_dcasa_disponibilidad_schema', return_value='https://schema.org/InStock'):
            datos = next(b for b in _json_ld(self.url_open(self.cama.website_url).text) if b.get('@type') == 'Product')
        self.assertEqual(datos['offers']['availability'], 'https://schema.org/InStock')
        with patch.object(type(producto), '_dcasa_disponibilidad_schema', return_value=None):
            datos = next(b for b in _json_ld(self.url_open(self.cama.website_url).text) if b.get('@type') == 'Product')
        self.assertNotIn('availability', datos['offers'], 'sin dato de la ficha, nada que decirle a Google')

    def test_la_portada_dice_el_nombre_la_direccion_y_el_telefono_reales(self):
        bloques = _json_ld(self.url_open('/').text)
        tienda = next(b for b in bloques if b.get('@type') == 'FurnitureStore')
        company = self.website.company_id
        self.assertEqual(tienda['name'], company.name)
        self.assertEqual(tienda['telephone'], company.phone)
        self.assertEqual(tienda['address']['addressLocality'], company.city)
        self.assertNotIn('aggregateRating', json.dumps(bloques))
        self.assertNotIn('priceRange', tienda, 'ninguna cifra inventada')
        sitio = next(b for b in bloques if b.get('@type') == 'WebSite')
        self.assertEqual((sitio['name'], sitio['url']), (company.name, 'https://dcasapty.com'))
        self.assertEqual(sum(1 for b in _json_ld(self.url_open('/shop').text) if b.get('@type') == 'WebSite'), 0)

    def test_el_nombre_del_sitio_no_sale_con_una_url_local(self):
        self.website.domain = False
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'http://localhost:8069')
        self.assertEqual(self.website._dcasa_json_ld_sitio(), '')


@tagged('post_install', '-at_install')
class TestSearchConsole(TransactionCase):
    """El archivo de verificación de Search Console: campo nativo de Odoo, con pantalla para quien no es diseñador."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sitio_por_codigo(cls.env)
        cls.website = cls.env.ref('website.default_website')
        cls.duena = new_test_user(cls.env, login='sc_duena', groups='base.group_user,base.group_system')
        cls.gerencia = new_test_user(cls.env, login='sc_gerencia', groups='base.group_user,dcasa_base.group_gerencia')

    def ajustes(self, **valores):
        return self.env['res.config.settings'].with_user(self.duena).create(valores)

    def test_se_normaliza_lo_que_se_copia(self):
        for copiado in (ARCHIVO, f' {ARCHIVO.upper()} ', '1234567890abcdef', f'google-site-verification: {ARCHIVO}',
                        '/google1234567890ABCDEF.html'):
            with self.subTest(copiado=copiado):
                self.assertEqual(normalizar_search_console(copiado), ARCHIVO)
        for malo in ('', None, 'hola', 'google123.html', 'GTM-ABC1234'):
            self.assertFalse(RE_ARCHIVO_SEARCH_CONSOLE.match(normalizar_search_console(malo)), malo)

    def test_la_pantalla_la_ve_un_administrador_y_pega_el_archivo_en_el_campo_nativo(self):
        vista = self.env['res.config.settings'].with_user(self.duena).get_views([(False, 'form')])['views']['form']
        self.assertIn('name="dcasa_search_console"', vista['arch'])
        self.assertIn('name="dcasa_seo_disponibilidad"', vista['arch'])
        with self.assertRaises(AccessError):
            self.website.with_user(self.duena).write({'google_search_console': ARCHIVO})   # lo nativo no le sirve
        self.assertFalse(self.website.google_search_console)
        self.assertIn('Sin verificación por archivo', self.ajustes().dcasa_search_console_estado)
        self.ajustes(dcasa_search_console=f' {ARCHIVO.upper()} ').execute()
        self.assertEqual(self.website.google_search_console, ARCHIVO, 'Es el campo nativo de Odoo')
        otra_vez = self.ajustes()
        self.assertEqual(otra_vez.dcasa_search_console, ARCHIVO)
        self.assertIn('Listo', otra_vez.dcasa_search_console_estado)
        self.ajustes(dcasa_search_console='').execute()
        self.assertFalse(self.website.google_search_console)

    def test_un_nombre_malo_no_se_guarda_y_dice_por_que(self):
        for malo in ('hola', 'google123.html', 'verificacion.html'):
            with self.subTest(malo=malo), mute_logger('odoo.sql_db'), self.assertRaisesRegex(
                    ValidationError, 'google1234567890abcdef.html'), self.env.cr.savepoint():
                self.ajustes(dcasa_search_console=malo).execute()
        self.assertFalse(self.website.google_search_console)
        sin_guardar = self.env['res.config.settings'].with_user(self.duena).new({'dcasa_search_console': 'hola'})
        self.assertIn('no tiene la forma', sin_guardar.dcasa_search_console_estado)

    def test_gerencia_no_ve_la_pantalla(self):
        with self.assertRaises(AccessError):
            self.env['res.config.settings'].with_user(self.gerencia).get_views([(False, 'form')])

    def test_el_interruptor_de_existencias_para_google(self):
        self.assertFalse(self.website.dcasa_seo_disponibilidad)
        self.ajustes(dcasa_seo_disponibilidad=True).execute()
        self.assertTrue(self.website.dcasa_seo_disponibilidad)
        self.assertTrue(self.ajustes().dcasa_seo_disponibilidad)
        self.ajustes(dcasa_seo_disponibilidad=False).execute()
        self.assertFalse(self.website.dcasa_seo_disponibilidad)

    def test_guardar_otros_ajustes_no_toca_estos(self):
        self.website.write({'google_search_console': ARCHIVO, 'dcasa_seo_disponibilidad': True})
        self.ajustes(dcasa_apartado_dias=9).execute()
        self.assertEqual(self.website.google_search_console, ARCHIVO)
        self.assertTrue(self.website.dcasa_seo_disponibilidad)


@tagged('post_install', '-at_install')
class TestSearchConsoleComoElNavegador(GuardarAjustesComoElNavegador):

    def sitio(self):
        sitio = self.env.ref('website.default_website')
        sitio.invalidate_recordset()
        return sitio

    def test_pegar_el_archivo_y_guardar_desde_la_pantalla_y_el_sitio_lo_sirve(self):
        self.assertFalse(self.sitio().google_search_console)
        self.guardar_ajustes('ajustes_duena', {'dcasa_search_console': f'google-site-verification: {ARCHIVO}'})
        self.assertEqual(self.sitio().google_search_console, ARCHIVO)
        # Odoo ya sirve el archivo: lo que Search Console espera al verificar.
        self.authenticate(None, None)
        respuesta = self.url_open(f'/{ARCHIVO}')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.text, f'google-site-verification: {ARCHIVO}')
        self.assertEqual(self.url_open('/google0000000000000000.html').status_code, 404, 'otro archivo no existe')
        # Guardar otra cosa sin tocar el campo no lo borra.
        self.guardar_ajustes('ajustes_duena')
        self.assertEqual(self.sitio().google_search_console, ARCHIVO)

    def test_un_nombre_malo_no_se_guarda(self):
        with self.assertRaisesRegex(AssertionError, 'google1234567890abcdef.html'):
            self.guardar_ajustes('ajustes_duena', {'dcasa_search_console': 'verificacion.html'})
        self.assertFalse(self.sitio().google_search_console)

    def test_sin_el_archivo_guardado_no_se_sirve_nada(self):
        self.authenticate(None, None)
        self.assertEqual(self.url_open(f'/{ARCHIVO}').status_code, 404)
