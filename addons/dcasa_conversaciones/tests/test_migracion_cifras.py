"""La migración 19.0.1.9.0: las cifras de fábrica nuevas de Juan (decisión del dueño, 2026-12-12) llegan a una base que
ya existía SOLO si cada cifra todavía vale la de antes (3 días y 2000 letras); lo que alguien puso a mano se respeta.
Una base nueva ya nace con las cifras nuevas."""
import importlib.util
from pathlib import Path

from odoo.tests import TransactionCase, tagged

RUTA = Path(__file__).resolve().parents[1] / 'migrations' / '19.0.1.9.0' / 'post-migrate.py'


def cargar_migracion():
    spec = importlib.util.spec_from_file_location('migracion_cifras_juan', RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@tagged('post_install', '-at_install')
class TestMigracionDeLasCifrasDeJuan(TransactionCase):

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.juan.ajustes'].obtener()
        self.migracion = cargar_migracion()

    def correr(self, version='19.0.1.8.1'):
        self.env.flush_all()
        self.migracion.migrate(self.env.cr, version)
        self.ajustes.invalidate_recordset()

    def poner(self, dias, letras):
        self.ajustes.write({'cotizacion_dias_abierta': dias, 'conocimiento_max_letras': letras})

    def test_una_base_nueva_nace_con_las_cifras_nuevas(self):
        """(a) Un módulo nuevo instala con 15 días y 3000 letras (sin pasar por la migración)."""
        por_defecto = self.env['dcasa.juan.ajustes'].default_get(['cotizacion_dias_abierta', 'conocimiento_max_letras'])
        self.assertEqual(por_defecto, {'cotizacion_dias_abierta': 15, 'conocimiento_max_letras': 3000})
        self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras), (15, 3000))

    def test_lo_que_no_se_toco_pasa_a_la_cifra_nueva(self):
        """(b) La base que ya existía, con las cifras de fábrica de antes, recibe las nuevas."""
        self.poner(3, 2000)
        self.correr()
        self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras), (15, 3000))
        notas = self.ajustes.message_ids.filtered(lambda m: 'Cifra de fábrica nueva' in (m.body or ''))
        self.assertEqual(len(notas), 2, 'cada cifra deja su nota en el historial de los ajustes')

    def test_lo_que_alguien_puso_a_mano_se_respeta(self):
        for dias, letras in ((7, 4000), (0, 2500), (60, 5000), (30, 3500)):
            with self.subTest(dias=dias, letras=letras):
                self.poner(dias, letras)
                self.correr()
                self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras),
                                 (dias, letras))

    def test_cada_cifra_se_decide_por_separado(self):
        self.poner(3, 4000)
        self.correr()
        self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras), (15, 4000))
        self.poner(10, 2000)
        self.correr()
        self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras), (10, 3000))

    def test_es_idempotente(self):
        self.poner(3, 2000)
        self.correr()
        self.correr()
        self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras), (15, 3000))
        notas = self.ajustes.message_ids.filtered(lambda m: 'Cifra de fábrica nueva' in (m.body or ''))
        self.assertEqual(len(notas), 2, 'la segunda vez no cambia nada ni deja más notas')

    def test_una_instalacion_nueva_no_toca_nada(self):
        self.poner(3, 2000)
        self.correr(version=False)
        self.assertEqual((self.ajustes.cotizacion_dias_abierta, self.ajustes.conocimiento_max_letras), (3, 2000))

    def test_no_cambia_ninguna_otra_cifra_ni_las_cotizaciones_que_ya_existen(self):
        otras = ('crm_dias_para_perdida', 'qr_dias_sin_repetir', 'qr_primeros_por_dia', 'reparto_modo')
        antes = {campo: self.ajustes[campo] for campo in otras if campo in self.ajustes._fields}
        self.poner(3, 2000)
        self.correr()
        self.assertEqual({campo: self.ajustes[campo] for campo in antes}, antes)
