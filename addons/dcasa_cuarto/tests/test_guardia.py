"""La revisión liviana del resultado (models/guardia.py), con imágenes inventadas en el momento: ninguna foto real."""
import io

from PIL import Image, ImageDraw

from odoo.tests import BaseCase, tagged

from ..models import guardia

CAMA = (120, 70, 30)


def _jpeg(imagen):
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=92)
    return salida.getvalue()


def cuarto(ancho=640, alto=480):
    imagen = Image.new('RGB', (ancho, alto), (200, 205, 210))
    ImageDraw.Draw(imagen).rectangle([0, int(alto * 0.7), ancho, alto], fill=(150, 120, 90))   # el piso
    return imagen


def producto():
    imagen = Image.new('RGB', (400, 400), (255, 255, 255))
    ImageDraw.Draw(imagen).rectangle([60, 140, 340, 300], fill=CAMA)
    return imagen


def con_cama(base, cajas, color=CAMA):
    imagen = base.copy()
    for caja in cajas:
        ImageDraw.Draw(imagen).rectangle(caja, fill=color)
    return imagen


@tagged('post_install', '-at_install')
class TestGuardia(BaseCase):

    def setUp(self):
        self.cuarto = cuarto()
        self.bytes_cuarto = _jpeg(self.cuarto)
        self.bytes_producto = _jpeg(producto())

    def _revisar(self, resultado):
        return guardia.revisar(self.bytes_cuarto, _jpeg(resultado), self.bytes_producto)

    def test_una_cama_bien_puesta_pasa(self):
        ok, motivo, detalle = self._revisar(con_cama(self.cuarto, [(200, 250, 460, 400)]))
        self.assertTrue(ok, (motivo, detalle))
        self.assertIsNone(motivo)

    def test_si_no_cambio_nada_la_cama_no_se_ve(self):
        ok, motivo, _ = self._revisar(self.cuarto)
        self.assertFalse(ok)
        self.assertEqual(motivo, 'no_se_ve_la_cama')

    def test_si_redibujo_todo_el_cuarto_se_rechaza(self):
        ok, motivo, _ = self._revisar(Image.new('RGB', self.cuarto.size, (20, 20, 60)))
        self.assertFalse(ok)
        self.assertEqual(motivo, 'cambio_el_cuarto')

    def test_si_cambia_el_encuadre_se_rechaza(self):
        ok, motivo, _ = self._revisar(Image.new('RGB', (640, 640), (200, 205, 210)))
        self.assertFalse(ok)
        self.assertEqual(motivo, 'cambio_el_cuarto')

    def test_dos_camas_se_rechazan(self):
        ok, motivo, _ = self._revisar(con_cama(self.cuarto, [(20, 250, 280, 400), (340, 250, 600, 400)]))
        self.assertFalse(ok)
        self.assertEqual(motivo, 'varias_camas')

    def test_una_cama_de_otro_color_se_rechaza(self):
        ok, motivo, _ = self._revisar(con_cama(self.cuarto, [(200, 250, 460, 400)], color=(30, 120, 220)))
        self.assertFalse(ok)
        self.assertEqual(motivo, 'otro_color')

    def test_bytes_que_no_son_imagen(self):
        self.assertEqual(guardia.revisar(self.bytes_cuarto, b'no soy una imagen', self.bytes_producto)[1],
                         'imagen_no_valida')

    def test_preparar_cuarto_quita_los_metadatos_y_achica(self):
        imagen = Image.new('RGB', (3000, 2000), (10, 20, 30))
        exif = Image.Exif()
        exif[0x010F] = 'CamaraSecreta'   # fabricante de la cámara
        crudo = io.BytesIO()
        imagen.save(crudo, 'JPEG', exif=exif)
        self.assertIn(b'CamaraSecreta', crudo.getvalue())
        salida, mime = guardia.preparar_cuarto(crudo.getvalue())
        self.assertEqual(mime, 'image/jpeg')
        self.assertNotIn(b'CamaraSecreta', salida)
        self.assertLessEqual(max(Image.open(io.BytesIO(salida)).size), 1280)

    def test_preparar_cuarto_rechaza_lo_muy_chico_y_lo_roto(self):
        with self.assertRaises(guardia.ImagenNoValida):
            guardia.preparar_cuarto(_jpeg(Image.new('RGB', (200, 200))))
        with self.assertRaises(guardia.ImagenNoValida):
            guardia.preparar_cuarto(b'basura')

    def test_producto_con_transparencia_queda_con_fondo_blanco(self):
        imagen = Image.new('RGBA', (300, 300), (0, 0, 0, 0))
        crudo = io.BytesIO()
        imagen.save(crudo, 'PNG')
        salida, _ = guardia.preparar_producto(crudo.getvalue())
        self.assertEqual(Image.open(io.BytesIO(salida)).getpixel((5, 5))[:3], (255, 255, 255))
