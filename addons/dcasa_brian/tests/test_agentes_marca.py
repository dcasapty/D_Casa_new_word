"""La pantalla «Agentes de IA» sigue la marca D'CASA, de día y de noche, y es de la misma familia que la Zona de Ataque.

* Sistema plano: sin degradados, sin sombras dramáticas, sin ``!important``.
* El amarillo de la marca no aparece en esta pantalla (nunca toca el blanco).
* Ningún color suelto: todo color vive en una variable ``--ag-*`` o detrás de un ``var()`` con su valor de reserva.
* Cada par letra/fondo pasa el contraste AA (4.5:1), en la hoja clara y en la de noche.
* La paleta repite los valores de ``za_marca.scss`` de la Zona (dcasa_brian no puede depender de ella): si la Zona
  está a la mano, cada nombre que comparten tiene el mismo valor, de día y de noche.
* La hoja de noche va en el paquete oscuro y NO en el claro."""
import re

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

CLARA = 'dcasa_brian/static/src/scss/agentes.scss'
OSCURA = 'dcasa_brian/static/src/oscuro/agentes.dark.scss'
ZONA = 'dcasa_zona_ataque/static/src/comun/za_marca.scss'
ZONA_OSCURA = 'dcasa_zona_ataque/static/src/comun/za_marca.dark.scss'
# Lo único que la noche de esta pantalla NO copia de la Zona: el relleno «al pasar el puntero» de la noche de la Zona
# (#4A72DC) no llega a AA con letra blanca (4.44:1); aquí se oscurece un poco, igual que hace la pantalla de resultados.
DIFERENCIAS_DE_NOCHE = {'relleno-2': '#2F55BE'}
HEX = re.compile(r'#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b')

# (letra, fondo): todo lo que se escribe encima de otra cosa en la pantalla.
PARES = [
    ('tinta', 'superficie'), ('tinta', 'fondo'), ('tinta', 'nieve'),
    ('tinta-2', 'superficie'), ('tinta-2', 'fondo'), ('tinta-2', 'perla'), ('tinta-2', 'nieve'),
    ('marino', 'superficie'), ('marino', 'azul-suave'), ('marino', 'fondo'), ('marino', 'nieve'),
    ('azul', 'superficie'), ('azul', 'azul-suave'), ('azul', 'nieve'), ('azul', 'azul-100'),
    ('azul-fuerte', 'azul-100'), ('azul-fuerte', 'azul-suave'),
    ('en-relleno', 'relleno'), ('en-relleno', 'relleno-2'),
    ('en-rojo', 'rojo'), ('en-rojo', 'rojo-2'),
    ('bien', 'bien-fondo'), ('falta', 'falta-fondo'), ('mal', 'mal-fondo'), ('mal', 'superficie'),
]


def leer(ruta):
    with file_open(ruta) as archivo:
        return archivo.read()


def leer_si_existe(ruta):
    try:
        return leer(ruta)
    except (FileNotFoundError, ValueError, OSError):
        return None


def sin_comentarios(scss):
    return re.sub(r'//[^\n]*', '', scss)


def declaraciones(scss, prefijo):
    """``{nombre: valor}`` de cada ``--<prefijo>-nombre: valor;`` de la hoja."""
    return {nombre: valor.strip() for nombre, valor in
            re.findall(rf'--{prefijo}-([a-z0-9-]+):\s*([^;]+);', sin_comentarios(scss))}


def paleta(de_noche):
    """``{nombre: '#RRGGBB'}`` de cada ``--ag-nombre``; la hoja de noche pisa a la clara, como en el navegador."""
    colores = declaraciones(leer(CLARA), 'ag')
    if de_noche:
        colores.update(declaraciones(leer(OSCURA), 'ag'))
    return {nombre: valor.upper() for nombre, valor in colores.items() if HEX.fullmatch(valor)}


def luminancia(color):
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lineal = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]


def contraste(a, b):
    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


@tagged('post_install', '-at_install')
class TestLaMarcaDeAgentes(TransactionCase):

    def test_sistema_plano_y_sin_amarillo(self):
        for ruta in (CLARA, OSCURA):
            with self.subTest(ruta=ruta):
                scss = sin_comentarios(leer(ruta))
                self.assertNotIn('gradient(', scss, 'sistema plano: sin degradados')
                self.assertNotIn('text-shadow', scss, 'sistema plano: sin sombras')
                self.assertNotIn('!important', scss)
                for sombra in re.findall(r'(?<![\w-])box-shadow\s*:\s*([^;]+);', scss):
                    self.assertEqual(sombra.strip(), 'none', 'sistema plano: ninguna sombra')
                self.assertNotRegex(scss, r'(?i)#FED00F|--dc-amarillo|--za-amarillo|--ag-amarillo|yellow',
                                    'el amarillo no aparece en esta pantalla: nunca toca el blanco')

    def test_ningun_color_suelto(self):
        """Un color de verdad (``#RRGGBB``) solo se escribe como valor de una variable ``--ag-*``."""
        for ruta in (CLARA, OSCURA):
            for numero, linea in enumerate(sin_comentarios(leer(ruta)).splitlines(), 1):
                if HEX.search(linea) and not re.match(r'\s*--ag-[a-z0-9-]+:', linea):
                    self.fail(f'{ruta}:{numero} tiene un color suelto: {linea.strip()}')

    def test_la_noche_y_el_dia_pasan_el_contraste_aa(self):
        for etiqueta, colores in (('día', paleta(False)), ('noche', paleta(True))):
            for nombre in {n for par in PARES for n in par}:
                self.assertIn(nombre, colores, f'{etiqueta}: no se pudo resolver --ag-{nombre}')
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
                                 f'--ag-{nombre} de noche debe ser el gris de Odoo --dc-{token}')
        for nombre in ('fondo', 'superficie', 'nieve', 'perla'):
            canales = [int(oscuro[nombre][i:i + 2], 16) / 255 for i in (1, 3, 5)]
            mayor, menor = max(canales), min(canales)
            luz = (mayor + menor) / 2
            saturacion = 0 if mayor == menor else (mayor - menor) / (1 - abs(2 * luz - 1))
            self.assertLess(saturacion, 0.15, f'--ag-{nombre} {oscuro[nombre]} tiene tinte de color: debe ser gris')
            self.assertLess(luz, 0.25, f'--ag-{nombre} {oscuro[nombre]} no es de noche')

    def test_la_paleta_es_la_misma_de_la_zona(self):
        """«Mismos valores que za_marca.scss de dcasa_zona_ataque»: si la Zona está a la mano, cada nombre que comparten
        tiene el mismo valor, de día y de noche (el amarillo no se repite aquí a propósito)."""
        zona, zona_oscura = leer_si_existe(ZONA), leer_si_existe(ZONA_OSCURA)
        if not zona or not zona_oscura:
            self.skipTest('El módulo de la Zona no está a la mano: no hay con qué comparar.')
        for etiqueta, mia, de_la_zona in (
                ('día', declaraciones(leer(CLARA), 'ag'), declaraciones(zona, 'za')),
                ('noche', declaraciones(leer(OSCURA), 'ag'), declaraciones(zona_oscura, 'za'))):
            comunes = set(mia) & set(de_la_zona)
            self.assertTrue(comunes, f'{etiqueta}: no comparte ninguna variable con la Zona')
            for nombre in sorted(comunes):
                with self.subTest(modo=etiqueta, nombre=nombre):
                    esperado = DIFERENCIAS_DE_NOCHE.get(nombre) if etiqueta == 'noche' else None
                    self.assertEqual(mia[nombre], esperado or de_la_zona[nombre],
                                     f'--ag-{nombre} ya no es --za-{nombre}')
            if etiqueta == 'noche':
                for nombre, valor in DIFERENCIAS_DE_NOCHE.items():
                    self.assertNotEqual(valor, de_la_zona[nombre], f'--za-{nombre} ya es el mismo: quita la diferencia')
        # Cada color de la paleta de día existe en la de la Zona (si allá cambia o se renombra algo, se dice aquí).
        propios = {n for n, v in declaraciones(leer(CLARA), 'ag').items() if HEX.fullmatch(v)}
        faltan = propios - set(declaraciones(zona, 'za'))
        self.assertFalse(faltan, f'La Zona no define estos colores: {faltan}')

    def test_las_letras_la_forma_y_el_ritmo_son_los_de_la_marca(self):
        familia = declaraciones(leer(CLARA), 'ag')
        self.assertTrue(familia['f-titulo'].startswith('"Anton"'))
        self.assertTrue(familia['f-sub'].startswith('"Oswald"'))
        self.assertTrue(familia['f-cuerpo'].startswith('"Inter"'))
        self.assertEqual((familia['radio'], familia['radio-chico']), ('16px', '14px'))
        self.assertEqual(familia['relleno'].upper(), '#1340B1', 'el azul de la marca')
        self.assertTrue(re.match(r'^1[5-9]0ms ', familia['trans']) or familia['trans'].startswith('200ms'),
                        'las transiciones duran entre 150 y 200 ms')
        scss = sin_comentarios(leer(CLARA))
        self.assertIn('tabular-nums', scss, 'los números alinean sus cifras')
        self.assertIn('prefers-reduced-motion: reduce', scss, 'quien pide menos movimiento no ve nada moverse')

    def test_lo_que_se_lee_de_fuera_lleva_respaldo_y_lo_propio_existe(self):
        scss = sin_comentarios(leer(CLARA))
        for nombre, cierre in re.findall(r'var\((--(?!ag-)[a-z0-9-]+)\s*([,)])', scss):
            self.assertEqual(cierre, ',', f'var({nombre}) sin respaldo')
        existentes = set(declaraciones(scss, 'ag'))
        usados = set(re.findall(r'var\(--ag-([a-z0-9-]+)', scss))
        self.assertFalse(usados - existentes, f'esta hoja lee variables que no define: {usados - existentes}')
        # La noche solo redefine nombres que la hoja clara ya tiene.
        oscuros = set(declaraciones(leer(OSCURA), 'ag'))
        self.assertFalse(oscuros - existentes, f'la noche redefine nombres que no existen: {oscuros - existentes}')

    def test_la_hoja_de_noche_va_en_su_paquete(self):
        claro = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_backend', {})}
        noche = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_web_dark', {})}
        self.assertIn(f'/{CLARA}', claro)
        self.assertNotIn(f'/{OSCURA}', claro, 'la hoja de noche no entra en el paquete claro')
        self.assertIn(f'/{OSCURA}', noche)
        self.assertIn(f'/{CLARA}', noche, 'el paquete oscuro parte de la hoja clara')
