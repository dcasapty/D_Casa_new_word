"""Calentar los paquetes de recursos antes de abrir el puerto (velocidad tras iniciar sesión, 2026-12-11).

Lo que importa: que lo armado coincida **exactamente** con lo que el navegador pide. Si la huella o los parámetros
difieren en algo, el calentamiento arma un paquete que nadie usa y la primera persona en entrar sigue compilando.
"""
import re
from unittest.mock import patch

from odoo.addons.base.models.assetsbundle import AssetsBundle
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools import mute_logger

from ..models.calentar import PAQUETES_DEL_EQUIPO, PAQUETES_DEL_SITIO, PAQUETES_MODO_OSCURO

URL_PAQUETE = re.compile(r'(?:href|src)="(/web/assets/[^"]+)"')


def _paquetes_armados(env):
    """URL → adjunto de cada paquete de recursos guardado (los que Odoo arma al primer pedido)."""
    adjuntos = env['ir.attachment'].sudo().search([('url', '=like', '/web/assets/%'), ('res_model', '=', 'ir.ui.view')])
    return {adjunto.url: adjunto for adjunto in adjuntos}


@tagged('post_install', '-at_install')
class TestCalentarPaquetes(TransactionCase):

    def setUp(self):
        super().setUp()
        # Como tras un despliegue: ningún paquete armado con esta huella.
        self.env['ir.attachment'].sudo().search([('url', '=like', '/web/assets/%')]).unlink()

    def test_arma_cada_paquete_del_equipo_y_del_sitio(self):
        informe = self.env['dcasa.calentar']._calentar()
        self.assertTrue(informe)
        self.assertEqual([f for f in informe if not f['ok']], [])
        armados = _paquetes_armados(self.env)
        hechos = {(f['paquete'], f['tipo']) for f in informe}
        esperados = set(PAQUETES_DEL_EQUIPO) | set(PAQUETES_MODO_OSCURO)
        if 'website' in self.env:
            esperados |= set(PAQUETES_DEL_SITIO)
        self.assertEqual(hechos, esperados)
        for fila in informe:
            self.assertTrue(fila.get('url') in armados, f"{fila['paquete']} {fila['tipo']} no quedó guardado")
            self.assertIn(fila['paquete'] + '.min.', fila['url'])

    def test_la_segunda_vez_no_arma_nada_de_nuevo(self):
        self.env['dcasa.calentar']._calentar()
        antes = {url: adjunto.id for url, adjunto in _paquetes_armados(self.env).items()}
        informe = self.env['dcasa.calentar']._calentar()
        self.assertEqual([f for f in informe if not f['ok']], [])
        despues = {url: adjunto.id for url, adjunto in _paquetes_armados(self.env).items()}
        self.assertEqual(despues, antes, 'con la misma huella no se vuelve a compilar ni a guardar')

    def test_sin_modo_oscuro_no_arma_el_css_oscuro(self):
        nombres = {nombre for nombre, _tipo, _parametros in self.env['dcasa.calentar']._paquetes(modo_oscuro=False)}
        self.assertNotIn('web.assets_web_dark', nombres)
        nombres = {nombre for nombre, _tipo, _parametros in self.env['dcasa.calentar']._paquetes()}
        self.assertIn('web.assets_web_dark', nombres)

    def test_un_paquete_que_falla_no_impide_los_demas_ni_levanta_el_error(self):
        original = AssetsBundle.js

        def js_roto(paquete):
            if paquete.name == 'web.assets_web':
                raise OSError('R2 no responde')
            return original(paquete)

        with patch.object(AssetsBundle, 'js', js_roto), mute_logger('odoo.addons.dcasa_base.models.calentar'):
            informe = self.env['dcasa.calentar']._calentar()
        malos = [f for f in informe if not f['ok']]
        self.assertEqual([(f['paquete'], f['tipo']) for f in malos], [('web.assets_web', 'js')])
        self.assertIn('R2 no responde', malos[0]['error'])
        self.assertGreater(len([f for f in informe if f['ok']]), 3, 'los demás sí quedaron armados')
        # La transacción sigue sana: el paquete fallido se deshizo solo.
        self.assertTrue(self.env['dcasa.calentar']._calentar())


@tagged('post_install', '-at_install')
class TestCalentarCoincideConElNavegador(HttpCase):
    """Lo armado por el calentamiento es lo que piden la página pública, el login y el equipo (claro y oscuro)."""

    def setUp(self):
        super().setUp()
        self.env['ir.attachment'].sudo().search([('url', '=like', '/web/assets/%')]).unlink()
        self.env['dcasa.calentar']._calentar()
        self.armados = set(_paquetes_armados(self.env))

    def _urls_de(self, ruta):
        respuesta = self.url_open(ruta)
        self.assertEqual(respuesta.status_code, 200, ruta)
        return set(URL_PAQUETE.findall(respuesta.text))

    def _sin_faltantes(self, urls, donde):
        # Un paquete que la página pide y no estaba armado se compilaría en el primer pedido (y no lo calentamos).
        # `web.assets_tests` y `web.__assets_tests_call__` solo existen cuando Odoo corre con --test-enable.
        faltan = sorted(url for url in urls if url not in self.armados and '_tests' not in url)
        self.assertFalse(faltan, f'{donde} pide paquetes que el calentamiento no armó: {faltan}')

    def test_el_login_y_la_portada_piden_lo_ya_armado(self):
        urls = self._urls_de('/web/login')
        self.assertTrue(urls, 'el login debe referenciar paquetes de recursos')
        self._sin_faltantes(urls, '/web/login')
        if 'website' in self.env:
            self._sin_faltantes(self._urls_de('/'), '/')

    def test_el_equipo_pide_lo_ya_armado_en_claro_y_en_oscuro(self):
        self.authenticate('admin', 'admin')
        claro = self._urls_de('/odoo')
        self.assertTrue(any('web.assets_web.min.js' in url for url in claro), claro)
        self._sin_faltantes(claro, '/odoo (claro)')
        # El panel ya deja en el navegador su propia galleta de tema («color_scheme» y su espejo) tras el primer pedido:
        # se borran para que la única que llegue sea el «modo oscuro» puesto a mano, como lo haría una persona.
        for galleta in list(self.opener.cookies):
            if galleta.name in ('color_scheme', 'dcasa_tema_espejo'):
                self.opener.cookies.clear(galleta.domain, galleta.path, galleta.name)
        self.opener.cookies.set('color_scheme', 'dark')
        oscuro = self._urls_de('/odoo')
        self.assertTrue(any('web.assets_web_dark.min.css' in url for url in oscuro), oscuro)
        self._sin_faltantes(oscuro, '/odoo (oscuro)')
