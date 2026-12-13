"""La migración 19.0.1.2.0: las acciones por minuto de Brian pasan de 30 a 60 (decisión del dueño, 2026-12-12) en una
base que ya existía SOLO si el parámetro todavía vale 30; lo que alguien puso a mano se respeta."""
import importlib.util
from pathlib import Path

from odoo.addons.dcasa_brian.models.politica import LIMITE_POR_MINUTO
from odoo.tests import TransactionCase, tagged

RUTA = Path(__file__).resolve().parents[1] / 'migrations' / '19.0.1.2.0' / 'post-migrate.py'
PARAMETRO = 'dcasa_brian.acciones_por_minuto'


def cargar_migracion():
    spec = importlib.util.spec_from_file_location('migracion_cifras_brian', RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@tagged('post_install', '-at_install')
class TestMigracionDeLasAccionesPorMinuto(TransactionCase):

    def setUp(self):
        super().setUp()
        self.parametros = self.env['ir.config_parameter'].sudo()
        self.migracion = cargar_migracion()

    def correr(self, version='19.0.1.1.0'):
        self.migracion.migrate(self.env.cr, version)
        self.parametros.env.invalidate_all()

    def test_una_base_nueva_nace_con_60(self):
        """(a) Un módulo nuevo instala con 60: el dato de fábrica y la cifra del código."""
        self.assertEqual(LIMITE_POR_MINUTO, 60)
        self.assertEqual(self.parametros.get_param(PARAMETRO), '60')
        self.assertEqual(self.env['brian.politica']._limite(), 60)

    def test_lo_que_no_se_toco_pasa_de_30_a_60(self):
        """(b) La base que ya existía con los 30 de fábrica de antes recibe los 60."""
        self.parametros.set_param(PARAMETRO, '30')
        self.correr()
        self.assertEqual(self.parametros.get_param(PARAMETRO), '60')
        self.assertEqual(self.env['brian.politica']._limite(), 60)

    def test_lo_que_alguien_puso_a_mano_se_respeta(self):
        for puesto in ('1', '10', '45', '90', '120'):
            with self.subTest(puesto):
                self.parametros.set_param(PARAMETRO, puesto)
                self.correr()
                self.assertEqual(self.parametros.get_param(PARAMETRO), puesto)

    def test_sin_parametro_queda_sin_parametro_y_vale_la_de_fabrica(self):
        self.parametros.search([('key', '=', PARAMETRO)]).unlink()
        self.correr()
        self.assertFalse(self.parametros.get_param(PARAMETRO))
        self.assertEqual(self.env['brian.politica']._limite(), 60)

    def test_es_idempotente(self):
        self.parametros.set_param(PARAMETRO, '30')
        self.correr()
        self.correr()
        self.assertEqual(self.parametros.get_param(PARAMETRO), '60')

    def test_una_instalacion_nueva_no_toca_nada(self):
        self.parametros.set_param(PARAMETRO, '30')
        self.correr(version=False)
        self.assertEqual(self.parametros.get_param(PARAMETRO), '30')

    def test_no_toca_los_otros_limites(self):
        otro = 'dcasa_brian.mensajes_por_minuto'
        antes = self.parametros.get_param(otro)
        self.parametros.set_param(PARAMETRO, '30')
        self.correr()
        self.assertEqual(self.parametros.get_param(otro), antes)
