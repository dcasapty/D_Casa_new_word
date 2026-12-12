"""El diseño de los correos de D'CASA (pedido de la dueña, 2026-12-11: «mejorar el diseño de los correos» y «van sin
logo»). Los tres marcos (la campaña de Camila, el correo de facturas y bienvenida de ``dcasa_correo`` y los de Socios)
comparten lo que se arregló:

* **El logo**: uno propio para correo (300 px, unos 4 KB, nítido a 150 px en pantallas de doble resolución) en vez del
  de 892 px y 56 KB de la empresa; con su ancho y alto, y con texto alterno de marca (si el programa de correo no carga
  imágenes, se lee «D'CASA Panamá» en azul y no un hueco).
* **El titular**: pila de respaldo que no depende de fuentes web (Anton → Impact → Arial Black → Arial) y en negrita:
  donde no hay Anton ni Impact (Android) el respaldo se ve firme, no flaco.
* **La vista previa** que lee el cliente junto al asunto lleva relleno para que no se cuele el principio del cuerpo.
* En la campaña, cada producto con enlace dice «Ver este producto» (la foto y el nombre ya llevaban ahí).
Sin cambiar ninguna regla: los botones, el pie, la baja y el permiso son los de siempre.
"""
import io
import os

from lxml import html as lxml_html
from markupsafe import Markup
from PIL import Image

from odoo.tests import tagged
from odoo.tools import file_open

from .comun import CamilaComun

PILA_TITULAR = "Anton, Impact, 'Arial Black', 'Helvetica Neue', Arial, sans-serif"


class DisenoComun(CamilaComun):

    def arbol(self, html):
        return lxml_html.fromstring(html)

    def revisar_marco(self, html, esperado_logo='/dcasa_base/static/img/logo_correo.png'):
        arbol = self.arbol(html)
        logo = arbol.xpath('//img')[0]
        self.assertTrue(logo.get('src').endswith(esperado_logo), logo.get('src'))
        self.assertEqual((logo.get('width'), logo.get('height')), ('150', '68'), 'Con su ancho y su alto')
        self.assertEqual(logo.get('alt'), "D'CASA Panamá")
        self.assertIn('color:#1340B1', logo.get('style'), 'Sin imágenes, el texto alterno se lee en azul')
        self.assertIn('height:68px', logo.get('style'), 'Sin imágenes el hueco mide lo mismo que el logo (no 150 px)')
        self.assertNotIn('height:auto', logo.get('style'))
        titulares = arbol.xpath('//h1')
        self.assertTrue(titulares)
        for titular in titulares:
            estilo = titular.get('style')
            self.assertIn(PILA_TITULAR, estilo)
            self.assertIn('font-weight:bold', estilo)
            self.assertNotIn('font-weight:normal', estilo)
        for prohibido in ('gradient', 'box-shadow', 'text-shadow', '<script', '<style', 'javascript:'):
            self.assertNotIn(prohibido, html)
        return arbol

    def revisar_vista_previa(self, html, texto):
        (oculto,) = lxml_html.fromstring(html).xpath("//div[contains(@style, 'display:none')]")
        contenido = oculto.text_content()
        self.assertTrue(contenido.startswith(texto), contenido[:80])
        self.assertGreater(len(contenido), len(texto) + 40, 'Con relleno detrás de la vista previa')


@tagged('post_install', '-at_install')
class TestElLogoParaCorreo(DisenoComun):

    def test_el_logo_de_correo_es_chico_y_nitido(self):
        with file_open('dcasa_base/static/img/logo_correo.png', 'rb') as archivo:
            crudo = archivo.read()
        imagen = Image.open(io.BytesIO(crudo))
        self.assertEqual(imagen.format, 'PNG')
        self.assertEqual(imagen.size[0], 300, 'El doble de los 150 px a los que se muestra')
        self.assertLess(len(crudo), 20_000, 'Pesa mucho menos que el de 56 KB')
        self.assertEqual(imagen.convert('RGBA').getpixel((0, 0))[3], 0, 'Las esquinas redondas son transparentes')

    def test_el_logo_de_la_empresa_sigue_donde_estaba(self):
        with file_open('dcasa_base/static/img/logo.png', 'rb') as archivo:
            self.assertEqual(Image.open(io.BytesIO(archivo.read())).size, (892, 405))

    def test_los_tres_marcos_apuntan_al_logo_de_correo(self):
        enlaces = self.env['dcasa.correo']._enlaces()
        self.assertEqual(enlaces['logo'], 'https://tienda.example.com/dcasa_base/static/img/logo_correo.png')
        self.assertEqual(self.ana._dcasa_correo_marca()['logo'], enlaces['logo'])
        self.assertTrue(os.path.basename(enlaces['logo']).startswith('logo_correo'))


@tagged('post_install', '-at_install')
class TestDisenoDeLaCampana(DisenoComun):

    def setUp(self):
        super().setUp()
        self.permiso(self.ana)
        self.camila = self.Camila.with_user(self.marketing)

    def test_la_campana_con_productos(self):
        campana = self.camila.armar()['campana']
        self.camila.guardar(campana['id'], {'botones': {'productos': True}})
        html = self.camila.panel(campana['id'])['campana']['html']
        arbol = self.revisar_marco(html)
        self.revisar_vista_previa(html, self.env['dcasa.camila.campana'].browse(campana['id']).entrada)
        # Cada producto con enlace dice «Ver este producto», con la marca de la campaña; la foto y el nombre, igual.
        ver = arbol.xpath("//a[contains(@class, 'o_camila_ver_producto')]")
        fotos = arbol.xpath("//a[contains(@class, 'o_camila_producto_enlace')]")
        self.assertEqual(len(ver), len(fotos))
        self.assertTrue(ver)
        self.assertTrue(all('utm_campaign=DCN-' in a.get('href') for a in ver))
        self.assertEqual([a.get('href') for a in ver], [a.get('href') for a in fotos])
        self.assertEqual({a.text_content() for a in ver}, {'Ver este producto'})

    def test_sin_enlaces_a_los_productos_no_hay_ver_este_producto(self):
        campana = self.camila.armar()['campana']
        html = self.camila.guardar(campana['id'], {'botones': {'productos': False}})['campana']['html']
        self.assertFalse(self.arbol(html).xpath("//a[contains(@class, 'o_camila_ver_producto')]"))
        self.revisar_marco(html)

    def test_los_botones_y_el_pie_son_los_de_siempre(self):
        campana = self.camila.armar()['campana']
        html = self.camila.guardar(campana['id'], {'botones': {'whatsapp': True, 'web': True}})['campana']['html']
        arbol = self.arbol(html)
        self.assertEqual(len(arbol.xpath("//td[@bgcolor='#FED00F']")), 1, 'El amarillo solo en el botón')
        self.assertTrue(arbol.xpath("//td[contains(@class, 'o_camila_boton_whatsapp')]"))
        self.assertTrue(arbol.xpath("//td[contains(@class, 'o_camila_boton_tienda')]"))
        self.assertTrue(arbol.xpath("//a[contains(@class, 'o_camila_baja')]"))
        self.assertIn('{{{RESEND_UNSUBSCRIBE_URL}}}', self.Camila._html(
            self.env['dcasa.camila.campana'].browse(campana['id']), para_resend=True))

    def test_el_correo_libre_y_tus_puntos(self):
        libre = self.libre(asunto='Algo nuevo para tu sala', preencabezado='Te lo contamos en un minuto.',
                           titulo='Para tu sala', texto='Pasa a vernos.')
        html = self.Camila._html(self.env['dcasa.camila.campana'].browse(libre['id']))
        self.revisar_marco(html)
        self.revisar_vista_previa(html, 'Te lo contamos en un minuto.')
        puntos = self.libre('puntos')
        self.revisar_marco(self.Camila._html(self.env['dcasa.camila.campana'].browse(puntos['id']), prueba=True))


@tagged('post_install', '-at_install')
class TestDisenoDeLosAutomaticos(DisenoComun):

    def test_el_correo_de_facturas_y_bienvenida(self):
        mensaje = self.env['mail.message'].sudo().create({
            'body': Markup('<p>Gracias por tu compra.</p>'), 'subject': 'Tu factura de prueba',
            'model': 'res.partner', 'res_id': self.ana.id})
        html = str(self.env['ir.qweb'].sudo()._render('dcasa_correo.layout_correo', {
            'message': mensaje, 'record': self.ana, 'company': self.env.company}, minimal_qcontext=True))
        self.revisar_marco(html)
        self.revisar_vista_previa(html, 'Tu factura de prueba')
        self.assertIn('Gracias por tu compra.', html)

    def test_los_correos_de_socios(self):
        marca = self.ana._dcasa_correo_marca()
        for plantilla, extra in (('dcasa_socios.correo_verificar', {'horas': 24}),
                                 ('dcasa_socios.correo_pin', {'minutos': 30, 'de_la_tienda': False})):
            html = str(self.env['ir.qweb']._render(plantilla, dict(
                extra, nombre='Ana', asunto='Un correo de socios', marca=marca,
                url='https://tienda.example.com/socios/enlace/x'), minimal_qcontext=True))
            self.revisar_marco(html)
            self.revisar_vista_previa(html, 'Un correo de socios')


@tagged('post_install', '-at_install')
class TestElMismoLogoEnTodosLosCorreos(DisenoComun):
    """Pedido del dueño (2026-12-12): «los correos llegan sin el logo». Las cuatro familias de correo (la campaña y el
    correo libre de Camila, el marco de facturas y cotizaciones, y los de Socios) llevan LA MISMA imagen, con dirección
    absoluta, pública y con https. (Que el borde sirve esa ruta lo prueba ``edge/test/correo-logo.test.ts``.)"""

    def logo_de(self, html):
        (logo,) = self.arbol(html).xpath("//img[contains(@class, 'o_dcasa_logo')]")
        return logo.get('src')

    def test_las_cuatro_familias_apuntan_al_mismo_logo_publico(self):
        esperado = self.env['dcasa.correo']._url_logo()
        self.assertEqual(esperado, 'https://tienda.example.com/dcasa_base/static/img/logo_correo.png')
        self.permiso(self.ana)
        camila = self.Camila.with_user(self.marketing)
        campana = camila.armar()['campana']
        camila.guardar(campana['id'], {'botones': {'productos': True}})
        libre = self.libre(asunto='Algo nuevo', texto='Pasa a vernos.')
        mensaje = self.env['mail.message'].sudo().create({
            'body': Markup('<p>Gracias por tu compra.</p>'), 'subject': 'Tu factura', 'model': 'res.partner',
            'res_id': self.ana.id})
        encontrados = {
            'campaña': self.logo_de(camila.panel(campana['id'])['campana']['html']),
            'campaña (como va a Resend)': self.logo_de(self.Camila._html(
                self.env['dcasa.camila.campana'].browse(campana['id']), para_resend=True)),
            'correo libre': self.logo_de(self.Camila._html(self.env['dcasa.camila.campana'].browse(libre['id']))),
            'factura, cotización y bienvenida': self.logo_de(str(self.env['ir.qweb'].sudo()._render(
                'dcasa_correo.layout_correo',
                {'message': mensaje, 'record': self.ana, 'company': self.env.company}, minimal_qcontext=True))),
            'socios': self.logo_de(str(self.env['ir.qweb']._render(
                'dcasa_socios.correo_pin', dict(
                    nombre='Ana', asunto='PIN', marca=self.ana._dcasa_correo_marca(), minutos=30, de_la_tienda=False,
                    url='https://tienda.example.com/socios/enlace/x'), minimal_qcontext=True))),
        }
        for familia, logo in encontrados.items():
            with self.subTest(familia=familia):
                self.assertEqual(logo, esperado)
                self.assertTrue(logo.startswith('https://'), 'Nunca una ruta relativa ni http')
