"""La hoja de la pantalla de resultados sigue la marca D'CASA, de día y de noche.

* Sistema plano: sin degradados, sin sombras, sin ``!important``.
* El amarillo de la marca no aparece en esta pantalla (nunca toca el blanco).
* Ningún color suelto: todo color vive en una variable ``--zr-*`` o detrás de un ``var()`` con su valor de reserva.
* Cada par letra/fondo pasa el contraste AA (4.5:1), en la hoja clara y en la de noche.
* La hoja de noche va en el paquete oscuro y NO en el claro; la clara conserva la regla fuerte de scroll."""
import re

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

MODULO = 'dcasa_zona_ataque'
CLARA = f'{MODULO}/static/src/resultados/scss/resultados.scss'
OSCURA = f'{MODULO}/static/src/resultados/oscuro/resultados.dark.scss'
MARCA = f'{MODULO}/static/src/comun/za_marca.scss'
MARCA_OSCURA = f'{MODULO}/static/src/comun/za_marca.dark.scss'
HEX = re.compile(r'#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b')

# (letra, fondo): todo lo que se escribe encima de otra cosa en la pantalla.
PARES = [
    ('tinta', 'superficie'), ('tinta', 'fondo'), ('tinta', 'nieve'),
    ('tinta-2', 'superficie'), ('tinta-2', 'fondo'), ('tinta-2', 'perla'), ('tinta-2', 'nieve'),
    ('tinta-3', 'superficie'), ('tinta-3', 'azul-suave'), ('tinta-3', 'nieve'), ('tinta-3', 'perla'),
    ('tinta-3', 'fondo'),
    ('marino', 'superficie'), ('marino', 'azul-suave'), ('marino', 'fondo'),
    ('azul', 'superficie'), ('azul', 'azul-suave'), ('azul', 'fondo'),
    ('azul-fuerte', 'azul-100'), ('azul-fuerte', 'azul-suave'),
    ('en-relleno', 'relleno'), ('en-relleno', 'relleno-2'),
    ('bien', 'bien-fondo'), ('falta', 'falta-fondo'), ('mal', 'mal-fondo'),
]


def leer(ruta):
    with file_open(ruta) as archivo:
        return archivo.read()


def sin_comentarios(scss):
    return re.sub(r'//[^\n]*', '', scss)


def declaraciones(scss, prefijo):
    """``{nombre: valor}`` de cada ``--<prefijo>-nombre: valor;`` de la hoja."""
    return {nombre: valor.strip() for nombre, valor in
            re.findall(rf'--{prefijo}-([a-z0-9-]+):\s*([^;]+);', sin_comentarios(scss))}


def paleta(de_noche):
    """Los colores de verdad de la pantalla: ``{nombre: '#RRGGBB'}`` de cada ``--zr-nombre``. Se resuelve como lo
    hace el navegador: la variable ``--za-…`` de la familia (la de noche pisa la de día), con el respaldo escrito si
    no existe, y lo que la hoja de noche de esta pantalla redefine."""
    familia = declaraciones(leer(MARCA), 'za')
    if de_noche:
        familia.update(declaraciones(leer(MARCA_OSCURA), 'za'))
    propias = declaraciones(leer(CLARA), 'zr')
    if de_noche:
        propias.update(declaraciones(leer(OSCURA), 'zr'))
    salida = {}
    for nombre, valor in propias.items():
        directo = re.match(r'^var\(--za-([a-z0-9-]+),', valor)
        if directo and directo.group(1) in familia and HEX.fullmatch(familia[directo.group(1)]):
            salida[nombre] = familia[directo.group(1)].upper()
        elif HEX.findall(valor):
            salida[nombre] = HEX.findall(valor)[-1].upper()
    return salida


def luminancia(color):
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lineal = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]


def contraste(a, b):
    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


@tagged('post_install', '-at_install')
class TestLaMarcaDeResultados(TransactionCase):

    def test_sistema_plano_y_sin_amarillo(self):
        for ruta in (CLARA, OSCURA):
            with self.subTest(ruta=ruta):
                scss = sin_comentarios(leer(ruta))
                self.assertNotIn('gradient(', scss, 'sistema plano: sin degradados')
                self.assertNotIn('box-shadow', scss, 'sistema plano: sin sombras')
                self.assertNotIn('text-shadow', scss, 'sistema plano: sin sombras')
                self.assertNotIn('!important', scss)
                self.assertNotRegex(scss, r'(?i)#FED00F|--dc-amarillo|--za-amarillo',
                                    'el amarillo no aparece en esta pantalla: nunca toca el blanco')

    def test_ningun_color_suelto(self):
        """Un color de verdad (``#RRGGBB``) solo se escribe como valor de una variable o como reserva de un
        ``var()``."""
        for ruta in (CLARA, OSCURA):
            for numero, linea in enumerate(sin_comentarios(leer(ruta)).splitlines(), 1):
                if HEX.search(linea) and '--zr-' not in linea.split(':')[0] and 'var(' not in linea:
                    self.fail(f'{ruta}:{numero} tiene un color suelto: {linea.strip()}')

    def test_la_noche_y_el_dia_pasan_el_contraste_aa(self):
        for etiqueta, colores in (('día', paleta(False)), ('noche', paleta(True))):
            for nombre in {n for par in PARES for n in par}:
                self.assertIn(nombre, colores, f'{etiqueta}: no se pudo resolver --zr-{nombre}')
            for letra, fondo in PARES:
                with self.subTest(modo=etiqueta, letra=letra, fondo=fondo):
                    razon = contraste(colores[letra], colores[fondo])
                    self.assertGreaterEqual(
                        razon, 4.5,
                        f'{etiqueta}: {letra} {colores[letra]} sobre {fondo} {colores[fondo]} = {razon:.2f}')

    def test_la_noche_es_el_gris_de_odoo_no_azul_marino(self):
        """De noche el fondo y las tarjetas son los MISMOS grises que el resto del panel (CRM, listas, Conversaciones:
        ``dcasa_interfaz/static/src/oscuro/tokens.dark.scss``), neutros, sin tinte marino. El dueño, 2026-12-20:
        «el azul oscuro lo detesto, es el gris, de forma nativa… que todo tenga una misma estética»."""
        oscuro = paleta(True)
        with file_open('dcasa_interfaz/static/src/oscuro/tokens.dark.scss') as archivo:
            dc = dict(re.findall(r'--dc-([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})\s*;', archivo.read()))
        iguales = {'fondo': 'niebla', 'superficie': 'blanco', 'nieve': 'nieve', 'perla': 'perla', 'linea': 'linea',
                   'linea-fuerte': 'linea-fuerte', 'tinta': 'tinta', 'tinta-2': 'tinta-2'}
        self.assertTrue({'fondo', 'superficie', 'nieve', 'perla'} <= set(oscuro))
        for nombre, token in iguales.items():
            if nombre in oscuro:
                self.assertEqual(oscuro[nombre].upper(), dc[token].upper(),
                                 f'--zr-{nombre} de noche debe ser el gris de Odoo --dc-{token}')
        for nombre in ('fondo', 'superficie', 'nieve', 'perla'):
            canales = [int(oscuro[nombre][i:i + 2], 16) / 255 for i in (1, 3, 5)]
            mayor, menor = max(canales), min(canales)
            luz = (mayor + menor) / 2
            saturacion = 0 if mayor == menor else (mayor - menor) / (1 - abs(2 * luz - 1))
            self.assertLess(saturacion, 0.15, f'--zr-{nombre} {oscuro[nombre]} tiene tinte de color: debe ser gris')
            self.assertLess(luz, 0.25, f'--zr-{nombre} {oscuro[nombre]} no es de noche')

    def test_la_hoja_clara_trae_la_regla_fuerte_de_scroll_y_la_de_noche_va_en_su_paquete(self):
        scss = sin_comentarios(leer(CLARA))
        self.assertIn('.o_web_client > .o_action_manager > .o_zr.o_action {', scss)
        self.assertRegex(scss, r'\.o_zr\.o_action \{[^}]*overflow-y:\s*auto')
        self.assertIn('prefers-reduced-motion: reduce', scss, 'quien pide menos movimiento no ve nada moverse')
        claro = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_backend', {})}
        noche = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_web_dark', {})}
        self.assertIn(f'/{CLARA}', claro)
        self.assertNotIn(f'/{OSCURA}', claro, 'la hoja de noche no entra en el paquete claro')
        self.assertIn(f'/{OSCURA}', noche)
        self.assertIn(f'/{CLARA}', noche, 'el paquete oscuro parte de la hoja clara')

    def test_las_variables_de_la_familia_se_consumen_con_respaldo(self):
        """Cada ``var(--za-…)`` de la hoja lleva su respaldo (la familia de la pantalla de trabajo puede no estar)."""
        scss = sin_comentarios(leer(CLARA))
        for nombre, cierre in re.findall(r'var\((--za-[a-z0-9-]+)\s*([,)])', scss):
            self.assertEqual(cierre, ',', f'var({nombre}) sin respaldo')
        self.assertIn('var(--za-fondo, ', scss)
        # Y cada nombre que se lee existe en la hoja de la familia (si allá se renombra algo, esta prueba lo dice).
        existentes = set(declaraciones(leer(MARCA), 'za'))
        usados = set(re.findall(r'var\(--za-([a-z0-9-]+)', scss))
        faltan = usados - existentes
        self.assertFalse(faltan, f'esta hoja lee variables que la familia no define: {faltan}')
