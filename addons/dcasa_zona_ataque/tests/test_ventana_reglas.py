"""La etiqueta de la ventana de 24 horas del WhatsApp oficial: las palabras y la hora, sin base de datos (tanda 6,
2026-12-12). Lo que se prueba es lo que lee la persona y lo que leen los agentes de IA, así que se miran las frases
tal cual y la hora de Panamá (UTC-5)."""
from datetime import datetime, timedelta

from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_zona_ataque.models import ventana as V
from odoo.tests import BaseCase, tagged

HORARIO = H.Horario()   # Panamá, UTC-5 todo el año
# 1:30 p. m. en Panamá (18:30 UTC) del lunes 7 de diciembre de 2026.
AHORA = datetime(2026, 12, 7, 18, 30)


def hace(**tiempo):
    return AHORA - timedelta(**tiempo)


@tagged('post_install', '-at_install')
class TestLaEtiquetaDeLaVentana(BaseCase):

    def etiqueta(self, canal='whatsapp_cloud', ultimo=None, **extra):
        return V.ventana_24h(canal, ultimo, AHORA, HORARIO, **extra)

    # --- abierta -----------------------------------------------------------------------------------

    def test_abierta_dice_a_que_hora_cierra_y_en_cuanto_tiempo(self):
        """El ejemplo del dueño: cierra a las 3:40 p. m. (hora de Panamá), en 2 h 10 min."""
        ultimo = datetime(2026, 12, 6, 20, 40)   # ayer 3:40 p. m. en Panamá: cierra hoy a las 3:40 p. m.
        v = self.etiqueta(ultimo=ultimo, quien=V.JUAN)
        self.assertEqual(v['estado'], 'abierta')
        self.assertEqual(v['etiqueta'], 'Ventana abierta · cierra a las 3:40 p. m. (en 2 h 10 min)')
        self.assertEqual(v['cierra_en_minutos'], 130)
        self.assertEqual(v['cierra_a_las'], '2026-12-07T20:40:00Z')
        self.assertEqual(v['nota'], 'Contesta Juan; la Zona espera.')
        self.assertEqual(v['texto'], 'Ventana abierta · cierra a las 3:40 p. m. (en 2 h 10 min). '
                                     'Contesta Juan; la Zona espera.')

    def test_la_hora_es_la_de_panama_no_la_del_servidor(self):
        # 21:05 UTC es 4:05 p. m. en Panamá
        v = self.etiqueta(ultimo=datetime(2026, 12, 6, 21, 5))
        self.assertIn('cierra a las 4:05 p. m.', v['etiqueta'])
        # y de noche: cierra el 8 a las 03:15 UTC, que en Panamá es todavía HOY a las 10:15 p. m. (no «mañana»)
        v = self.etiqueta(ultimo=datetime(2026, 12, 7, 3, 15))
        self.assertEqual(v['etiqueta'], 'Ventana abierta · cierra a las 10:15 p. m. (en 8 h 45 min)')

    def test_si_cierra_otro_dia_lo_dice(self):
        """Escribió hace 5 minutos: cierra mañana a esta misma hora (con «a las 1:25 p. m.» a secas se confundiría)."""
        v = self.etiqueta(ultimo=hace(minutes=5))
        self.assertEqual(v['etiqueta'], 'Ventana abierta · cierra mañana a las 1:25 p. m. (en 23 h 55 min)')

    def test_en_minutos_cuando_falta_menos_de_una_hora_y_en_horas_redondas(self):
        casi = self.etiqueta(ultimo=hace(hours=23, minutes=15))
        self.assertTrue(casi['etiqueta'].endswith('(en 45 min)'), casi['etiqueta'])
        redonda = self.etiqueta(ultimo=hace(hours=22))
        self.assertTrue(redonda['etiqueta'].endswith('(en 2 h)'), redonda['etiqueta'])

    def test_los_segundos_que_faltan_cuentan_como_un_minuto(self):
        v = self.etiqueta(ultimo=hace(hours=23, minutes=59, seconds=30))
        self.assertEqual(v['cierra_en_minutos'], 1)
        self.assertTrue(v['etiqueta'].endswith('(en 1 min)'))

    def test_con_la_vendedora_o_sin_saber_quien_contesta(self):
        ultimo = hace(hours=3)
        self.assertEqual(self.etiqueta(ultimo=ultimo, quien=V.VENDEDORA)['nota'],
                         'Contesta una vendedora; la Zona espera.')
        self.assertEqual(self.etiqueta(ultimo=ultimo)['nota'], 'La Zona espera.')

    def test_un_caso_cerrado_no_dice_que_la_zona_espera(self):
        v = self.etiqueta(ultimo=hace(hours=3), quien=V.JUAN, caso_abierto=False)
        self.assertEqual(v['nota'], 'Contesta Juan.')

    def test_si_tambien_escribio_por_el_qr_se_le_puede_contestar_por_ahi(self):
        v = self.etiqueta(ultimo=hace(hours=3), quien=V.JUAN, escribio_por_el_qr=True)
        self.assertEqual(v['nota'], 'También escribió por el QR: por ahí se le puede contestar.')

    def test_con_la_ventana_abierta_no_se_dice_si_por_el_qr_se_puede(self):
        """«Se puede por el QR» no quiere decir que la Zona le escriba: con la ventana abierta contesta Juan o la
        vendedora y la Zona espera (a menos que el cliente haya escrito por el QR después)."""
        for se_puede in (None, True, False):
            v = self.etiqueta(ultimo=hace(hours=3), quien=V.JUAN, se_puede_qr=se_puede)
            self.assertEqual(v['nota'], 'Contesta Juan; la Zona espera.')
            self.assertNotIn('QR', v['texto'])

    def test_justo_a_las_24_horas_ya_esta_cerrada(self):
        """La misma cuenta de ``seguimiento_qr.ventana_abierta`` (menos de 24 horas)."""
        self.assertEqual(self.etiqueta(ultimo=hace(hours=24))['estado'], 'cerrada')
        self.assertEqual(self.etiqueta(ultimo=hace(hours=23, minutes=59))['estado'], 'abierta')

    # --- cerrada -----------------------------------------------------------------------------------

    def test_cerrada_dice_desde_cuando(self):
        v = self.etiqueta(ultimo=hace(hours=29), se_puede_qr=True)
        self.assertEqual(v['estado'], 'cerrada')
        self.assertEqual(v['etiqueta'], 'Ventana cerrada desde hace 5 h')
        self.assertIsNone(v['cierra_a_las'])
        self.assertIsNone(v['cierra_en_minutos'])
        self.assertEqual(v['texto'], 'Ventana cerrada desde hace 5 h. Se le puede escribir por el QR.')
        self.assertEqual(v['nota'], '')

    def test_cerrada_en_minutos_y_en_dias(self):
        self.assertEqual(self.etiqueta(ultimo=hace(hours=24, minutes=20))['etiqueta'],
                         'Ventana cerrada desde hace 20 min')
        self.assertEqual(self.etiqueta(ultimo=hace(hours=24, seconds=20))['etiqueta'],
                         'Ventana cerrada desde hace menos de 1 min')
        self.assertEqual(self.etiqueta(ultimo=hace(days=3, hours=5))['etiqueta'], 'Ventana cerrada desde hace 2 días')
        # a las 47 h de haber cerrado todavía son horas; a las 48, días
        self.assertEqual(self.etiqueta(ultimo=hace(hours=24 + 47))['etiqueta'], 'Ventana cerrada desde hace 47 h')
        self.assertEqual(self.etiqueta(ultimo=hace(hours=24 + 48))['etiqueta'], 'Ventana cerrada desde hace 2 días')

    def test_cerrada_dice_si_por_el_qr_se_puede_o_no_y_no_inventa_si_no_sabe(self):
        ultimo = hace(hours=30)
        self.assertIn('Se le puede escribir por el QR.', self.etiqueta(ultimo=ultimo, se_puede_qr=True)['texto'])
        self.assertIn('Por el QR ahora no se le puede escribir.',
                      self.etiqueta(ultimo=ultimo, se_puede_qr=False)['texto'])
        sin_saber = self.etiqueta(ultimo=ultimo)
        self.assertNotIn('QR', sin_saber['texto'])

    def test_la_plantilla_solo_se_menciona_si_se_dijo_que_se_puede(self):
        ultimo = hace(hours=30)
        sin = self.etiqueta(ultimo=ultimo, se_puede_qr=True)
        con = self.etiqueta(ultimo=ultimo, se_puede_qr=True, plantilla=True)
        self.assertNotIn('plantilla', sin['texto'].lower())
        self.assertEqual(sin['nota'], '')
        self.assertEqual(con['nota'], 'Se puede mandar una plantilla oficial.')
        self.assertEqual(con['texto'], 'Ventana cerrada desde hace 6 h. Se le puede escribir por el QR. '
                                       'Se puede mandar una plantilla oficial.')

    def test_la_plantilla_nunca_se_menciona_con_la_ventana_abierta(self):
        v = self.etiqueta(ultimo=hace(hours=3), plantilla=True)
        self.assertNotIn('plantilla', v['texto'].lower())

    def test_nunca_escribio_al_oficial(self):
        v = self.etiqueta(ultimo=None, se_puede_qr=True)
        self.assertEqual(v['estado'], 'cerrada')
        self.assertEqual(v['etiqueta'], 'Ventana cerrada: nunca le escribió al WhatsApp oficial')

    # --- sin chat oficial ---------------------------------------------------------------------------

    def test_sin_chat_oficial(self):
        for canal in (None, '', 'whatsapp_qr', 'telegram'):
            v = V.ventana_24h(canal, hace(hours=3), AHORA, HORARIO)
            self.assertEqual(v, {'estado': 'sin_chat_oficial', 'cierra_a_las': None, 'cierra_en_minutos': None,
                                 'etiqueta': '', 'nota': '', 'texto': 'Sin chat por el WhatsApp oficial.'}, canal)

    def test_messenger_e_instagram_tienen_la_misma_ventana(self):
        for canal in ('messenger', 'instagram'):
            self.assertEqual(V.ventana_24h(canal, hace(hours=3), AHORA, HORARIO)['estado'], 'abierta')

    # --- quién contesta -----------------------------------------------------------------------------

    def test_quien_contesta_es_la_misma_cuenta_de_la_conversacion(self):
        self.assertEqual(V.quien_contesta('bot', None, AHORA), V.JUAN)
        self.assertEqual(V.quien_contesta('humano', AHORA + timedelta(minutes=5), AHORA), V.VENDEDORA)
        self.assertEqual(V.quien_contesta('humano', None, AHORA), V.VENDEDORA)
        # la pausa de la vendedora venció: Juan vuelve a contestar
        self.assertEqual(V.quien_contesta('humano', AHORA - timedelta(minutes=1), AHORA), V.JUAN)
        self.assertIsNone(V.quien_contesta('cerrada', None, AHORA))

    # --- largo --------------------------------------------------------------------------------------

    def test_ninguna_frase_pasa_de_260_letras(self):
        """Las respuestas de los agentes de IA no engordan: cada ``texto`` cabe en 260 letras, con todo encendido."""
        for ultimo in (None, hace(minutes=5), hace(hours=3), hace(hours=30), hace(days=40)):
            for canal in ('whatsapp_cloud', None):
                for quien in (None, V.JUAN, V.VENDEDORA):
                    for qr in (None, True, False):
                        v = V.ventana_24h(canal, ultimo, AHORA, HORARIO, quien=quien, se_puede_qr=qr, plantilla=True)
                        self.assertLess(len(v['texto']), 260, v['texto'])
