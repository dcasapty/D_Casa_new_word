"""``base_quieta`` (tests/navegador.py): la prueba toca la base con un navegador abierto sin pisarse con la página.

No hace falta Chrome para demostrarlo: basta una petición HTTP de verdad, detenida a mitad de camino con su cursor
abierto (como una foto que la página todavía está bajando), y mirar en qué orden pasan las cosas.
"""
import threading
from unittest.mock import patch

import requests

from odoo.tests import HttpCase, tagged
from odoo.tests.common import TEST_CURSOR_COOKIE_NAME, _registry_test_lock

from .navegador import base_quieta


@tagged('post_install', '-at_install')
class TestBaseQuieta(HttpCase):

    def setUp(self):
        super().setUp()
        self.pasos = []
        self.adentro = [threading.Event(), threading.Event()]     # la petición n ya tiene su cursor
        self.seguir = threading.Event()                           # deja terminar a la primera petición
        self.respuestas = []
        IrHttp = self.registry['ir.http']
        original = IrHttp._pre_dispatch

        def detenida(rule, args):
            # Aquí la petición ya abrió su cursor de pruebas: tiene el candado hasta que termine.
            n = len(self.pasos_de_peticion)
            self.pasos_de_peticion.append(n)
            if n < len(self.adentro):
                self.pasos.append(f'petición {n + 1}: adentro')
                self.adentro[n].set()
                if n == 0:
                    self.seguir.wait(30)
                    self.pasos.append('petición 1: sigue')
            return original(rule, args)

        self.pasos_de_peticion = []
        self.startPatcher(patch.object(IrHttp, '_pre_dispatch', side_effect=detenida))
        self.authenticate(None, None)       # una sesión con su base: sin ella la petición no abriría cursor
        self.partner = self.env['res.partner'].create({'name': 'ZZ Base Quieta'})

    @staticmethod
    def _es_mio():
        """¿El candado de las pruebas lo tiene este hilo? (``count`` no sirve: cuenta también el de una petición)."""
        return _registry_test_lock._is_owned()

    def _pedir(self):
        """Una petición como las de la página: otro hilo, con la sesión y la llave del cursor de la prueba."""
        galletas = {TEST_CURSOR_COOKIE_NAME: self.http_request_key, 'session_id': self.session.sid}
        url = self.base_url() + '/web/login'

        def pedir():
            self.respuestas.append(requests.get(url, cookies=galletas, timeout=60, allow_redirects=False).status_code)

        hilo = threading.Thread(target=pedir, name='prueba.base_quieta.peticion')
        hilo.start()
        self.addCleanup(hilo.join, 60)
        self.addCleanup(self.seguir.set)
        return hilo

    def test_espera_a_la_peticion_en_curso_y_frena_a_las_nuevas(self):
        self.cr.flush()
        self.cr.clear()
        with self.allow_requests():
            primera = self._pedir()
            self.assertTrue(self.adentro[0].wait(30), 'la primera petición llegó y tiene su cursor abierto')
            self.assertFalse(self._es_mio(), 'con las peticiones permitidas, el candado no es de la prueba')
            # La petición sigue a medias. Dentro de un rato se la deja terminar; mientras, la prueba quiere leer.
            threading.Timer(0.3, self.seguir.set).start()
            with base_quieta(self):
                self.pasos.append('prueba: lee')
                self.assertEqual(self.partner.name, 'ZZ Base Quieta')     # va a la base: la memoria se limpió
                self.assertTrue(self._es_mio(), 'adentro, el candado es de la prueba')
                # Una petición nueva, con la prueba todavía adentro: espera en la puerta, no entra.
                segunda = self._pedir()
                self.assertFalse(self.adentro[1].wait(0.5), 'mientras la prueba usa la base, la petición nueva espera')
                self.partner.name = 'ZZ Base Quieta 2'                     # queda pendiente: sale al cerrar el bloque
                self.pasos.append('prueba: sale')
            self.assertFalse(self._es_mio(), 'al salir, la prueba suelta el candado')
            self.assertTrue(self.adentro[1].wait(30), 'al salir la prueba, la petición nueva entra')
            primera.join(60)
            segunda.join(60)
        self.assertEqual(self.pasos, ['petición 1: adentro', 'petición 1: sigue', 'prueba: lee', 'prueba: sale',
                                      'petición 2: adentro'],
                         'la prueba leyó DESPUÉS de que la petición en curso siguió, y la nueva entró después de ella')
        self.assertEqual(len(self.respuestas), 2)
        self.assertTrue(all(codigo < 500 for codigo in self.respuestas), self.respuestas)
        self.cr.execute('SELECT name FROM res_partner WHERE id = %s', [self.partner.id])
        self.assertEqual(self.cr.fetchone()[0], 'ZZ Base Quieta 2', 'lo pendiente se escribió al salir del bloque')

    def test_si_la_peticion_no_termina_falla_con_un_mensaje_claro_y_no_se_queda_con_el_candado(self):
        self.cr.flush()
        self.cr.clear()
        with self.allow_requests():
            peticion = self._pedir()
            self.assertTrue(self.adentro[0].wait(30))
            with self.assertRaisesRegex(AssertionError, r'La base no quedó libre en 0\.2 s'):
                with base_quieta(self, espera=0.2):
                    self.pasos.append('prueba: entró (no debía: la petición sigue en curso)')
            self.assertFalse(self._es_mio(), 'no se quedó con el candado')
            self.seguir.set()
            peticion.join(60)
        self.assertEqual(self.pasos, ['petición 1: adentro', 'petición 1: sigue'])

    def test_sin_navegador_no_estorba(self):
        """Fuera de ``allow_requests`` la prueba ya tiene el candado: el bloque entra, lee y lo deja como estaba."""
        antes = _registry_test_lock.count
        self.assertTrue(self._es_mio())
        with base_quieta(self):
            self.assertEqual(self.env['res.partner'].search_count([('id', '=', self.partner.id)]), 1)
        self.assertTrue(self._es_mio())
        self.assertEqual(_registry_test_lock.count, antes, 'ni una vuelta de más ni una de menos')
