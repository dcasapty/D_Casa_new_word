"""La marca de la bandeja de comprobantes (la hoja y las vistas): sin degradados ni sombras, el amarillo nunca sobre
claro (aquí ni se usa), los colores salen de las variables ``--za-*`` y cada par letra / fondo pasa el contraste AA de
día y de noche. La medición ya pintada en el navegador está en ``test_comprobante_navegador.py``."""
import re
from pathlib import Path

from odoo.tests import TransactionCase, tagged

MODULO = Path(__file__).resolve().parent.parent
HOJA = MODULO / 'static/src/comprobantes/scss/comprobantes.scss'
MARCA_CLARA = MODULO / 'static/src/comun/za_marca.scss'
MARCA_NOCHE = MODULO / 'static/src/comun/za_marca.dark.scss'
VISTAS = MODULO / 'views/comprobante_views.xml'
HEX = r'#[0-9A-Fa-f]{6}'


def sin_comentarios(texto):
    return re.sub(r'/\*.*?\*/|//[^\n]*', '', texto, flags=re.S)


def variables(ruta):
    return {nombre: valor.upper() for nombre, valor in re.findall(rf'--za-([a-z0-9-]+):\s*({HEX})', ruta.read_text())}


def luz(color):
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in canales]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a, b):
    la, lb = luz(a), luz(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


# (letra, fondo): lo que de verdad se pinta junto en la bandeja
PARES = (
    ('tinta', 'superficie'), ('tinta-2', 'superficie'), ('tinta-2', 'fondo'), ('marino', 'superficie'),
    ('marino', 'fondo'), ('azul', 'superficie'), ('azul', 'fondo'), ('falta', 'falta-fondo'), ('bien', 'bien-fondo'),
    ('mal', 'mal-fondo'), ('azul-fuerte', 'azul-100'), ('azul-fuerte', 'azul-suave'), ('en-relleno', 'relleno'),
    ('en-relleno', 'relleno-2'), ('mal', 'superficie'), ('en-rojo', 'rojo'), ('en-rojo', 'rojo-2'),
    ('falta', 'superficie'), ('tinta-2', 'perla'),
)


@tagged('post_install', '-at_install')
class TestLaMarcaDeLaBandeja(TransactionCase):

    def test_la_hoja_es_plana_y_sin_amarillo(self):
        hoja = sin_comentarios(HOJA.read_text())
        self.assertNotIn('gradient', hoja, 'nada de degradados')
        self.assertNotIn('text-shadow', hoja)
        for sombra in re.findall(r'box-shadow\s*:\s*([^;]+);', hoja):
            self.assertEqual(sombra.strip(), 'none', 'ninguna sombra: el sistema es plano')
        self.assertFalse(re.search(r'fed00f|--za-amarillo|za\(amarillo|yellow', hoja, re.I),
                         'el amarillo de la marca no toca el blanco: aquí no se usa')

    def test_todo_color_sale_de_las_variables_de_la_zona(self):
        hoja = sin_comentarios(HOJA.read_text())
        claras = variables(MARCA_CLARA)
        for nombre, respaldo in re.findall(rf'za\(([a-z0-9-]+),\s*({HEX})\)', hoja):
            self.assertIn(nombre, claras, f'--za-{nombre} no existe en la marca de la Zona')
            self.assertEqual(respaldo.upper(), claras[nombre], f'el respaldo de --za-{nombre} no es el de la clara')
        sin_variables = re.sub(rf'za\([a-z0-9-]+,\s*{HEX}\)', '', hoja)
        mensaje = 'un color escrito a mano fuera de una variable'
        self.assertFalse(re.search(r'#[0-9A-Fa-f]{3,8}\b', sin_variables), mensaje)
        self.assertFalse(re.search(r'\b(rgb|rgba|hsl)\(', sin_variables), mensaje)

    def test_tipografia_de_la_marca_formas_y_numeros_tabulares(self):
        hoja = sin_comentarios(HOJA.read_text())
        for fuente in ('--za-f-titulo', '--za-f-sub', '--za-f-cuerpo'):
            self.assertIn(fuente, hoja)
        for fuente in re.findall(r'font(?:-family)?\s*:[^;]*', hoja):
            self.assertFalse(re.search(r'Arial|Roboto|Helvetica|Times', fuente), f'letra fuera de la marca: {fuente}')
        self.assertIn('tabular-nums', hoja, 'los montos se leen alineados')
        radios = set(re.findall(r'border-radius\s*:\s*([0-9]+px|999px)', hoja))
        self.assertTrue({'16px', '14px'} <= radios, f'radios 14 y 16 px: {radios}')
        self.assertLessEqual({int(r[:-2]) for r in radios if r != '999px'}, {12, 14, 16}, 'solo radios de la marca')

    def test_las_vistas_no_traen_colores_ni_estilos_a_mano(self):
        xml = VISTAS.read_text()
        self.assertNotRegex(xml, r'style\s*=', 'el aspecto vive en la hoja, no en las vistas')
        self.assertFalse(re.search(r'#[0-9A-Fa-f]{6}\b', xml), 'un color en las vistas')
        self.assertNotIn('access_token', xml)
        sin_adjuntos = re.sub(r'<field name="adjunto_ids".*', '', xml)
        self.assertNotIn('ir.attachment', sin_adjuntos, 'la miniatura no sale de un adjunto')

    def test_cada_par_de_letra_y_fondo_pasa_AA_de_dia_y_de_noche(self):
        claras = variables(MARCA_CLARA)
        noche = {**claras, **variables(MARCA_NOCHE)}
        for tema, colores in (('día', claras), ('noche', noche)):
            for letra, fondo in PARES:
                razon = contraste(colores[letra], colores[fondo])
                self.assertGreaterEqual(razon, 4.5, f'{tema}: --za-{letra} sobre --za-{fondo} = {razon:.2f}')
