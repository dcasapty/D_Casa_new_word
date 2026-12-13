"""El vigilante del QR no se queda esperando al Worker (2026-12-12, auditoría de rendimiento).

El vigilante es un cron de cada minuto y los crons de Odoo corren en UN solo hilo (``max_cron_threads = 1``): con el
Worker colgado (acepta la conexión y no contesta) esperaba 12 segundos CADA minuto, y todos los demás crons esperaban
detrás. Ahora le pregunta con un tiempo máximo corto, un fallo suyo no deja la transacción rota para los demás crons y
su «no contestó» no se le da por bueno a las pantallas (que esperan más).

Con el Worker simulado: ninguna prueba espera de verdad ni sale a internet.
"""
from datetime import datetime, timedelta
from unittest.mock import patch

import requests
from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import cliente_worker as W
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import seguimiento_qr_caida as C
from .common import respuesta_http
from .test_qr_caida_aviso import CaidaDelQrCase
from .test_seguir_qr import SALUD_QR

AHORA = datetime(2026, 12, 12, 15, 0, 0)


@tagged('post_install', '-at_install')
class TestElVigilanteDelQrNoEsperaDeMas(CaidaDelQrCase):

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()
        self.Conversacion = self.env['dcasa.conversacion']

    def tiempos_pedidos(self):
        return [llamada.kwargs['timeout'] for llamada in self.worker.call_args_list
                if llamada.args[1].endswith('/odoo/salud')]

    def test_el_tiempo_del_vigilante_es_corto(self):
        """Más corto que el de las pantallas (12 s) y no más de unos 8 s; pero que alcance al Worker sano (~7 s con un
        canal colgado, ``juan/src/salud.ts``)."""
        self.assertLess(W.TIMEOUT_VIGILANTE[1], W.TIMEOUT_SALUD[1])
        self.assertLessEqual(W.TIMEOUT_VIGILANTE[1], 8)
        self.assertGreaterEqual(W.TIMEOUT_VIGILANTE[1], 7, 'menos que lo que tarda el Worker sano con un canal colgado')

    def test_el_cron_le_pregunta_al_worker_con_el_tiempo_corto(self):
        self.worker.return_value = respuesta_http(SALUD_QR)
        self.Ajustes._cron_vigilar_conexion_qr()
        self.assertEqual(self.tiempos_pedidos(), [W.TIMEOUT_VIGILANTE])

    def test_las_pantallas_siguen_esperando_los_12_segundos_de_siempre(self):
        self.worker.return_value = respuesta_http(SALUD_QR)
        self.assertTrue(self.Conversacion._dcasa_qr_estado()['conectado'])
        self.assertEqual(self.tiempos_pedidos(), [W.TIMEOUT_SALUD])

    def test_un_worker_colgado_se_anota_como_que_no_contesta_y_avisa_a_su_hora(self):
        self.worker.side_effect = requests.exceptions.ReadTimeout('colgado')
        with freeze_time(AHORA):
            self.ajustes.invalidate_recordset()
            self.assertIsNone(self.Ajustes._cron_vigilar_conexion_qr(), 'el cron no falla')
            self.assertTrue(self.ajustes.qr_caido_desde)
            self.assertIn('no contesta', self.ajustes.qr_caida_detalle)
            self.assertFalse(self.enviar.called, 'una vuelta sola, sin pasar los minutos de los Ajustes, no avisa')
        with freeze_time(AHORA + timedelta(minutes=3)):
            self.Ajustes._cron_vigilar_conexion_qr()
        self.assertIn('el Worker de Juan no contesta', self.textos()[0])
        self.assertEqual(self.tiempos_pedidos(), [W.TIMEOUT_VIGILANTE] * 2)

    def test_un_no_contesto_del_vigilante_no_se_le_da_por_bueno_a_las_pantallas(self):
        """Si el Worker tarda más de lo que espera el vigilante pero sí contesta a una pantalla, la pantalla no debe
        ver «no conectado» por lo que el vigilante guardó."""
        with patch.object(Q, 'SALUD_GUARDADA_EN_PRUEBAS', True), patch.dict(Q._salud_guardada, clear=True):
            self.worker.side_effect = requests.exceptions.ReadTimeout('lento')
            estado = self.Conversacion._dcasa_qr_estado(timeout=W.TIMEOUT_VIGILANTE)
            self.assertFalse(estado['consultado'])
            self.worker.side_effect = None
            self.worker.return_value = respuesta_http(SALUD_QR)
            self.assertTrue(self.Conversacion._dcasa_qr_estado()['conectado'], 'la pantalla pregunta por su cuenta')

    def test_una_respuesta_del_vigilante_si_se_guarda_para_las_pantallas(self):
        with patch.object(Q, 'SALUD_GUARDADA_EN_PRUEBAS', True), patch.dict(Q._salud_guardada, clear=True):
            self.worker.return_value = respuesta_http(SALUD_QR)
            self.assertTrue(self.Conversacion._dcasa_qr_estado(timeout=W.TIMEOUT_VIGILANTE)['conectado'])
            self.assertTrue(self.Conversacion._dcasa_qr_estado()['conectado'])
            self.assertEqual(len(self.tiempos_pedidos()), 1, 'la segunda no sale otra vez al Worker')

    def test_un_error_del_vigilante_no_deja_la_transaccion_rota_para_los_demas_crons(self):
        """Un error de la base dentro del vigilante deja la transacción abortada; sin su propio punto de guardado, el
        siguiente cron del mismo hilo fallaría con «current transaction is aborted»."""
        def rompe_la_base(ajustes, *args, **kwargs):
            ajustes.env.cr.execute('SELECT * FROM tabla_que_no_existe_del_vigilante')

        with patch.object(type(self.ajustes), '_vigilar_conexion_qr', rompe_la_base), \
                mute_logger(C.__name__, 'odoo.sql_db'):
            self.assertIsNone(self.Ajustes._cron_vigilar_conexion_qr())
        self.env.cr.execute('SELECT 1')   # sigue usable
        self.assertEqual(self.env.cr.fetchone(), (1,))
