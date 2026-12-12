"""El medidor del catálogo de herramientas de Brian (``medir_herramientas.py``, en
``docs/auditoria/ronda2/brian-evals-prototipo``) sigue corriendo.

Lee los ``herramientas_*.py`` con ``ast`` (sin Odoo), así que una herramienta nueva con un ``grupos=`` o un
``parametros=`` armado con constantes de otro archivo puede romperlo en silencio (pasó el 2026-12-12: ``NameError`` con
``GERENCIA_O_ADMINISTRACION``; nadie lo corría). Aquí solo se comprueba que corre y que ve las herramientas; no se fija
ningún tope de tamaño (ese número lo decide quien lleva Brian)."""
import importlib.util
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / 'docs' / 'auditoria' / 'ronda2' / 'brian-evals-prototipo' / 'medir_herramientas.py'


class TestElMedidorDeHerramientasCorre(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not SCRIPT.exists():
            raise unittest.SkipTest('el prototipo de evals de Brian no está en esta copia del código')
        especificacion = importlib.util.spec_from_file_location('medir_herramientas_de_prueba', SCRIPT)
        cls.medidor = importlib.util.module_from_spec(especificacion)
        especificacion.loader.exec_module(cls.medidor)

    def test_lee_todas_las_herramientas_y_sus_esquemas(self):
        herramientas = self.medidor.cargar()
        self.assertGreater(len(herramientas), 100, 'el catálogo de Brian pasa de 100 herramientas')
        nombres = [h['nombre'] for h in herramientas]
        self.assertEqual(len(nombres), len(set(nombres)), 'una herramienta repetida')
        for h in herramientas:
            with self.subTest(h['nombre']):
                self.assertTrue(all(isinstance(g, str) for g in h['grupos']), 'los grupos van aplanados')
                self.assertEqual(self.medidor.esquema(h)['name'], h['nombre'])

    def test_main_termina_bien(self):
        import contextlib
        import io
        import sys
        anterior = sys.argv
        sys.argv = ['medir_herramientas.py']
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.medidor.main(), 0)
        finally:
            sys.argv = anterior


if __name__ == '__main__':
    unittest.main()
