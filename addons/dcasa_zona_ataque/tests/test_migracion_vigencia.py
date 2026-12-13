"""La migración 19.0.1.0.4: la vigencia de las cotizaciones de la Zona pasa de «vacío» a 15 días (decisión del dueño,
2026-12-12) SOLO si el ajuste todavía está como venía de fábrica; lo que alguien puso a mano se respeta."""
import importlib.util
from pathlib import Path

from odoo.tests import TransactionCase, tagged

RUTA = Path(__file__).resolve().parents[1] / 'migrations' / '19.0.1.0.4' / 'post-migrate.py'


def cargar_migracion():
    spec = importlib.util.spec_from_file_location('migracion_vigencia_za', RUTA)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@tagged('post_install', '-at_install')
class TestMigracionDeLaVigencia(TransactionCase):

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.migracion = cargar_migracion()

    def correr(self, version='19.0.1.0.3'):
        self.env.flush_all()
        self.migracion.migrate(self.env.cr, version)
        self.ajustes.invalidate_recordset()

    def test_una_base_nueva_nace_con_15_dias(self):
        """(a) Un módulo nuevo instala con la cifra nueva: el campo ya nace con 15 (sin pasar por la migración)."""
        self.assertEqual(self.env['dcasa.za.ajustes'].default_get(['dias_vigencia_cotizacion']),
                         {'dias_vigencia_cotizacion': 15})
        self.assertEqual(self.ajustes.dias_vigencia_cotizacion, 15)

    def test_lo_que_no_se_toco_pasa_de_cero_a_15(self):
        """(b) La base que ya existía, con el ajuste como venía de fábrica (0), recibe los 15 días."""
        self.ajustes.dias_vigencia_cotizacion = 0
        self.correr()
        self.assertEqual(self.ajustes.dias_vigencia_cotizacion, 15)
        self.assertTrue(any('Cifra de fábrica nueva' in (m.body or '') for m in self.ajustes.message_ids),
                        'queda escrito en el historial de los ajustes')

    def test_lo_que_alguien_puso_a_mano_se_respeta(self):
        for puesto in (3, 7, 25, 60):
            with self.subTest(puesto):
                self.ajustes.dias_vigencia_cotizacion = puesto
                self.correr()
                self.assertEqual(self.ajustes.dias_vigencia_cotizacion, puesto)

    def test_es_idempotente(self):
        self.ajustes.dias_vigencia_cotizacion = 0
        self.correr()
        self.correr()
        self.assertEqual(self.ajustes.dias_vigencia_cotizacion, 15)
        mensajes = self.ajustes.message_ids.filtered(lambda m: 'Cifra de fábrica nueva' in (m.body or ''))
        self.assertEqual(len(mensajes), 1, 'la segunda vez no cambia nada ni deja otra nota')

    def test_una_instalacion_nueva_no_toca_nada(self):
        self.ajustes.dias_vigencia_cotizacion = 0
        self.correr(version=False)
        self.assertEqual(self.ajustes.dias_vigencia_cotizacion, 0, 'sin versión anterior no es una actualización')

    def test_no_cambia_ninguna_otra_cifra_de_la_zona(self):
        otras = ('descuento_max_pct', 'primeros_por_dia', 'minutos_entre_primeros', 'rafaga_por_hora',
                 'minutos_vuelta_juan', 'horas_seguimiento_1', 'horas_seguimiento_2', 'minutos_turno')
        antes = {campo: self.ajustes[campo] for campo in otras}
        self.ajustes.dias_vigencia_cotizacion = 0
        self.correr()
        self.assertEqual({campo: self.ajustes[campo] for campo in otras}, antes)
