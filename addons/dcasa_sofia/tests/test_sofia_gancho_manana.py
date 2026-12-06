"""El gancho de la revisión de la mañana (``_despues_de_la_manana``): otros módulos (la Zona de Ataque arma ahí la lista
del envío masivo) se cuelgan de él. Cambio pequeño: por defecto no hace nada y, si falla, la mañana de Sofía sigue
igual."""
from unittest.mock import patch

from freezegun import freeze_time
from psycopg2.errors import SerializationFailure

from odoo.tests import tagged

from .test_sofia import AHORA, SofiaCase

LA_MANANA = '2026-11-05 13:40:00'   # 8:40 a. m. en Panamá


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestGanchoDeLaManana(SofiaCase):

    def test_la_revision_de_la_manana_lo_llama_una_vez_con_su_corrida(self):
        self.cliente('Cliente Gancho', '+507 6000-3101', vendedora=self.vendedora)
        llamadas = []
        with patch.object(type(self.Sofia), '_despues_de_la_manana',
                          lambda sofia, corrida: llamadas.append(corrida)), freeze_time(LA_MANANA):
            self.assertTrue(self.Sofia._cron_manana())
            self.assertFalse(self.Sofia._cron_manana(), 'una vez al día: tampoco vuelve a llamar al gancho')
        corrida = self.env['dcasa.sofia.corrida'].search([], limit=1)
        self.assertEqual(llamadas, [corrida])
        self.assertEqual(corrida.origen, 'manana')

    def test_el_boton_revisar_ahora_no_lo_llama(self):
        llamadas = []
        with patch.object(type(self.Sofia), '_despues_de_la_manana', lambda sofia, corrida: llamadas.append(corrida)):
            self.Sofia.sudo()._analizar('boton')
        self.assertEqual(llamadas, [])

    def test_por_defecto_no_hace_nada(self):
        corrida = self.env['dcasa.sofia.corrida'].sudo().create({'origen': 'manana', 'dia': '2026-11-05'})
        self.assertIsNone(self.Sofia._despues_de_la_manana(corrida))

    def test_si_el_gancho_falla_la_manana_sigue_y_el_resumen_sale(self):
        self.cliente('Cliente Falla', '+507 6000-3102', vendedora=self.vendedora)
        Enlace = self.env['brian.telegram.enlace'].sudo()
        Enlace.create({'user_id': self.gerente.id, 'chat_id': '222'})
        enviados = []

        def se_cae(sofia, corrida):
            raise RuntimeError('un módulo con un error')
        with patch.object(type(Enlace), '_enviar', lambda self, chat_id, texto, botones=None:
                          enviados.append((chat_id, texto)) or {'ok': True}), \
                patch.object(type(self.Sofia), '_despues_de_la_manana', se_cae), freeze_time(LA_MANANA), \
                self.assertLogs('odoo.addons.dcasa_sofia.models.manana', 'ERROR') as registro:   # (queda en el registro)
            self.assertTrue(self.Sofia._cron_manana())
        self.assertIn('falló lo que se hace después de la revisión de la mañana', registro.output[0])
        corrida = self.env['dcasa.sofia.corrida'].search([], limit=1)
        self.assertEqual((corrida.origen, corrida.avisos_telegram), ('manana', 1))
        self.assertTrue(enviados, 'Gerencia recibió su resumen aunque el gancho falló')
        self.assertEqual(self.env['dcasa.sofia.corrida'].search_count([('origen', '=', 'manana')]), 1)

    def test_un_choque_de_concurrencia_si_sube_para_que_el_cron_se_repita(self):
        def choque(sofia, corrida):
            raise SerializationFailure('choque')
        with patch.object(type(self.Sofia), '_despues_de_la_manana', choque), freeze_time(LA_MANANA), \
                self.assertRaises(SerializationFailure):
            self.Sofia._cron_manana()
