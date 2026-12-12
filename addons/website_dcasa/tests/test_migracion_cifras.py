"""La migración 19.0.1.20.0: una compra web sin pago se cancela sola a las 72 horas (decisión del dueño, 2026-12-12). La
base que ya existía la recibe SOLO si el ajuste todavía estaba como venía de fábrica (sin parámetro o en 0); un número
de horas que alguien puso a mano se respeta."""
import importlib.util
from pathlib import Path

from odoo.addons.website_dcasa.models.pago_web import HORAS_SIN_PAGO_DE_FABRICA, PARAMETRO_HORAS
from odoo.tests import TransactionCase, tagged

RUTA = Path(__file__).resolve().parents[1] / 'migrations' / '19.0.1.20.0' / 'post-migrate.py'


def cargar_migracion():
    spec = importlib.util.spec_from_file_location('migracion_cifras_web', RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@tagged('post_install', '-at_install')
class TestMigracionDeLasHorasSinPago(TransactionCase):

    def setUp(self):
        super().setUp()
        self.parametros = self.env['ir.config_parameter'].sudo()
        self.Orden = self.env['sale.order']
        self.migracion = cargar_migracion()

    def correr(self, version='19.0.1.19.0'):
        self.migracion.migrate(self.env.cr, version)
        self.parametros.env.invalidate_all()

    def test_una_base_nueva_nace_con_72_horas(self):
        """(a) Un módulo nuevo instala con 72 horas: sin parámetro valen las de fábrica, y la pantalla de Ajustes."""
        self.parametros.search([('key', '=', PARAMETRO_HORAS)]).unlink()
        self.assertEqual(HORAS_SIN_PAGO_DE_FABRICA, 72)
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 72)
        self.assertEqual(self.env['res.config.settings'].default_get(['dcasa_web_sin_pago_horas']),
                         {'dcasa_web_sin_pago_horas': 72})

    def test_lo_que_no_se_toco_pasa_a_72(self):
        """(b) La base que ya existía con el ajuste como venía de fábrica (sin parámetro, en 0 o vacío) recibe 72."""
        for antes in (None, '0', '', ' 0 '):
            with self.subTest(antes=antes):
                self.parametros.search([('key', '=', PARAMETRO_HORAS)]).unlink()
                if antes is not None:
                    self.parametros.set_param(PARAMETRO_HORAS, antes)
                self.correr()
                self.assertEqual(self.parametros.get_param(PARAMETRO_HORAS), '72')
                self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 72)

    def test_lo_que_alguien_puso_a_mano_se_respeta(self):
        for puesto in ('1', '24', '48', '96', '720'):
            with self.subTest(puesto):
                self.parametros.set_param(PARAMETRO_HORAS, puesto)
                self.correr()
                self.assertEqual(self.parametros.get_param(PARAMETRO_HORAS), puesto)
                self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), int(puesto))

    def test_es_idempotente(self):
        self.parametros.set_param(PARAMETRO_HORAS, '0')
        self.correr()
        self.correr()
        self.assertEqual(self.parametros.get_param(PARAMETRO_HORAS), '72')

    def test_una_instalacion_nueva_no_toca_nada(self):
        self.parametros.set_param(PARAMETRO_HORAS, '0')
        self.correr(version=False)
        self.assertEqual(self.parametros.get_param(PARAMETRO_HORAS), '0')
        self.assertEqual(self.Orden._dcasa_horas_web_sin_pago(), 0)

    def test_no_toca_el_interruptor_de_separar_ni_los_dias_del_apartado(self):
        otros = ('website_dcasa.web_pago_pendiente', 'website_dcasa.apartado_dias')
        antes = {clave: self.parametros.get_param(clave) for clave in otros}
        self.parametros.set_param(PARAMETRO_HORAS, '0')
        self.correr()
        self.assertEqual({clave: self.parametros.get_param(clave) for clave in otros}, antes)
