"""Reseñas en Google (2026-12-02): el enlace y el QR los pone cada negocio en su empresa (nada en el código); la factura
de venta invita a opinar solo si están puestos. Sin puntos: Google prohíbe dar algo a cambio de una reseña."""
import base64
import io

from lxml import html as lxml_html
from PIL import Image

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.image import image_data_uri

from .documentos import DocumentosDePrueba
from .test_documentos_intactos import INFORME_FACTURA

ENLACE = 'https://g.page/r/CasaDePrueba/review'


def bloque_google(contenido):
    return lxml_html.document_fromstring(contenido).xpath("//table[@name='dcasa_resena_google']")


def png(color='blue'):
    salida = io.BytesIO()
    Image.new('RGB', (40, 40), color).save(salida, format='PNG')
    return base64.b64encode(salida.getvalue())


@tagged('post_install', '-at_install')
class TestResenaGoogle(DocumentosDePrueba):

    def test_sin_enlace_no_sale_nada(self):
        self.company.dcasa_resena_google_url = False
        self.assertEqual(self.company._dcasa_resena_google(), {})
        factura = self.factura_completa()
        self.assertFalse(bloque_google(self.html(INFORME_FACTURA, factura, normalizado=False)))

    def test_con_enlace_la_factura_invita_con_un_qr_armado_del_enlace(self):
        self.company.dcasa_resena_google_url = ENLACE
        datos = self.company._dcasa_resena_google()
        self.assertEqual(datos['url'], ENLACE)
        self.assertTrue(datos['qr_src'].startswith('data:image/png;base64,'))
        factura = self.factura_completa()
        (bloque,) = bloque_google(self.html(INFORME_FACTURA, factura, normalizado=False))
        self.assertIn('Déjanos tu opinión en Google', bloque.text_content())
        self.assertEqual(bloque.xpath('.//img/@src'), [datos['qr_src']])

    def test_el_qr_que_sube_la_empresa_gana(self):
        self.company.dcasa_resena_google_url = ENLACE
        armado = self.company._dcasa_resena_google()['qr_src']
        self.company.dcasa_resena_google_qr = png()
        subido = self.company._dcasa_resena_google()['qr_src']
        self.assertEqual(subido, image_data_uri(self.company.dcasa_resena_google_qr))
        self.assertNotEqual(subido, armado)

    def test_la_nota_de_credito_no_invita(self):
        self.company.dcasa_resena_google_url = ENLACE
        factura = self.factura_completa()
        nota = factura._reverse_moves([{'ref': 'Devolución de prueba'}])
        self.assertFalse(bloque_google(self.html(INFORME_FACTURA, nota, normalizado=False)))

    def test_solo_enlaces_https_sin_espacios(self):
        for malo in ('http://g.page/r/x', 'javascript:alert(1)', 'https://g.page/r/ x', 'g.page/r/x'):
            with self.subTest(malo=malo), self.assertRaises(ValidationError):
                self.company.dcasa_resena_google_url = malo
