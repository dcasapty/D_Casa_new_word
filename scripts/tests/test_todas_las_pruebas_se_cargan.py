"""Toda prueba de un módulo se carga: un archivo ``test_*.py`` que nadie importa NO corre y nadie se entera.

Odoo solo ve los archivos que importa ``tests/__init__.py`` (directamente o porque otro archivo de pruebas los importa).
Un archivo olvidado no falla: el resultado dice «0 failed, 0 error(s) of N tests», que parece verde. Le pasó a
``dcasa_zona_ataque`` (6 pruebas de «Por escribir / Ya les escribimos», ya arregladas) y a ``dcasa_catalogo`` (22 de
«Cama + colchón»): corrieron cero veces desde que se escribieron (auditoría de calidad, 2026-12-12).

Esta prueba corre sin Odoo (como las demás de ``scripts/tests``): sigue los ``from . import x`` y ``from .x import y``
de cada ``tests/__init__.py`` y falla si hay un ``test_*.py`` con pruebas que no se alcanza."""
import ast
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

# Archivos que hoy NO se cargan y se sabe por qué. Agregar aquí solo con una decisión escrita; lo arreglado, se saca.
# Al importarlos (2026-12-12) fallan 7 de sus 22 pruebas: 4 de ``TestComboWebColchonAgotado`` (``agotar()`` espera que
# ``_is_sold_out()`` sea verdadero y no lo es; otra espera 3 radios de colchón y salen 2), ``TestComboWebSinAhorro`` (el
# texto «Con otro colchón no aplica el precio del combo» ya no sale) y 2 de navegador (el selector es ``relative`` y
# no ``static`` a 1366 px; las flechas del teclado no cambian a «Cama + colchón»). Hay que decidir con quien lleva la
# ficha de la cama si son pruebas viejas o si la ficha cambió; mientras tanto no pueden entrar al CI (lo pondrían rojo).
PENDIENTES = {
    'addons/dcasa_catalogo/tests/test_combo_web_selector.py': '7 de las 22 pruebas de «Cama + colchón» fallan',
    'addons/dcasa_catalogo/tests/test_combo_web_navegador.py': 'ídem (las de navegador)',
}


def importados_por(archivo):
    """Los módulos hermanos que ``archivo`` importa con ``from . import x`` o ``from .x import y``."""
    hallados = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding='utf-8'))):
        if isinstance(nodo, ast.ImportFrom) and nodo.level == 1:
            if nodo.module:
                hallados.add(nodo.module.split('.')[0])
            else:
                hallados.update(alias.name for alias in nodo.names)
    return hallados


def alcanzados(carpeta):
    """Los módulos de ``carpeta`` que Odoo carga: los que importa ``__init__.py`` y, de ahí, los que esos importan."""
    vistos, pendientes = set(), ['__init__']
    while pendientes:
        archivo = carpeta / f'{pendientes.pop()}.py'
        if not archivo.exists():
            continue
        for nombre in importados_por(archivo):
            if nombre not in vistos:
                vistos.add(nombre)
                pendientes.append(nombre)
    return vistos


def sin_cargar():
    """``['modulo/tests/test_x.py (N pruebas)', …]`` de los archivos con pruebas que Odoo nunca importa."""
    perdidos = []
    for carpeta in sorted((RAIZ / 'addons').glob('*/tests')):
        if not (carpeta / '__init__.py').exists():
            continue
        cargados = alcanzados(carpeta)
        for archivo in sorted(carpeta.glob('test_*.py')):
            pruebas = sum(1 for nodo in ast.walk(ast.parse(archivo.read_text(encoding='utf-8')))
                          if isinstance(nodo, ast.FunctionDef) and nodo.name.startswith('test_'))
            if pruebas and archivo.stem not in cargados and str(archivo.relative_to(RAIZ)) not in PENDIENTES:
                perdidos.append(f'{archivo.relative_to(RAIZ)} ({pruebas} pruebas)')
    return perdidos


class TestTodasLasPruebasSeCargan(unittest.TestCase):

    def test_ningun_archivo_de_pruebas_queda_sin_importar(self):
        self.assertEqual(sin_cargar(), [], 'Estos archivos tienen pruebas que Odoo nunca corre: agrega '
                                           '«from . import <archivo>» a su tests/__init__.py')

    def test_lo_pendiente_sigue_sin_cargarse(self):
        """Un archivo que ya se cargó (o ya no existe) se saca de ``PENDIENTES``: la lista no se llena de olvidos."""
        for ruta in PENDIENTES:
            with self.subTest(ruta):
                archivo = RAIZ / ruta
                self.assertTrue(archivo.exists(), 'ya no existe: quítalo de PENDIENTES')
                self.assertNotIn(archivo.stem, alcanzados(archivo.parent), 'ya se carga: quítalo de PENDIENTES')

    def test_se_encuentra_a_un_archivo_olvidado(self):
        """La de arriba no es decorativa: sigue un ``from .x import y`` y distingue lo importado de lo olvidado."""
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            (carpeta / '__init__.py').write_text('from . import test_a\n', encoding='utf-8')
            (carpeta / 'test_a.py').write_text('from .test_b import Base\n', encoding='utf-8')
            (carpeta / 'test_b.py').write_text('class Base: pass\n', encoding='utf-8')
            (carpeta / 'test_c.py').write_text('class T:\n    def test_x(self): pass\n', encoding='utf-8')
            self.assertEqual(alcanzados(carpeta), {'test_a', 'test_b'})


if __name__ == '__main__':
    unittest.main()
