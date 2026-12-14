"""La ráfaga y el envío masivo no prometen más de lo que dejará salir el ritmo del WhatsApp de seguimiento (2026-12-14,
docs/SEGUIMIENTO_QR.md › «Ritmo del QR»)."""
from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .test_lote import LoteCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRitmoQrEnLaZona(LoteCase):

    def setUp(self):
        super().setUp()
        self.juan = self.env['dcasa.juan.ajustes'].obtener()

    def ritmo(self, **valores):
        self.juan.write({'qr_ritmo_activo': True, 'qr_tope_hora': 0, 'qr_tope_dia': 0, **valores})

    def test_apagado_manda_clientes_por_hora_de_la_zona(self):
        self.za.rafaga_por_hora = 3
        self.juan.write({'qr_ritmo_activo': False, 'qr_tope_hora': 1, 'qr_tope_dia': 1})
        self.assertEqual(self.Caso._za_limite_por_hora(self.za), 3)
        self.assertEqual(len(self.Caso._za_plan_vivo(5, self.za)), 5)

    def test_con_el_ritmo_vale_el_menor_de_los_dos_topes_por_hora(self):
        self.za.rafaga_por_hora = 3
        self.ritmo(qr_tope_hora=2)
        self.assertEqual(self.Caso._za_limite_por_hora(self.za), 2)
        self.ritmo(qr_tope_hora=10)
        self.assertEqual(self.Caso._za_limite_por_hora(self.za), 3)
        self.ritmo(qr_tope_hora=0)
        self.assertEqual(self.Caso._za_limite_por_hora(self.za), 3, '0 = sin tope del ritmo')
        self.za.rafaga_por_hora = 0
        self.ritmo(qr_tope_hora=2)
        self.assertEqual(self.Caso._za_limite_por_hora(self.za), 0, 'la ráfaga sigue apagada sin su cifra')

    def test_el_plan_no_pone_en_el_dia_mas_que_el_cupo_del_ritmo(self):
        self.za.rafaga_por_hora = 3
        self.ritmo(qr_tope_dia=3)
        plan = self.Caso._za_plan_vivo(5, self.za)
        self.assertEqual(len(plan), 3, 'hoy solo caben 3')
        hora = self.Caso._za_hora_de_la_rafaga(self.za)
        self.assertEqual(hora['quedan'], 3)

    def test_la_lista_aprobada_sale_al_ritmo_mas_lento(self):
        self.za.rafaga_por_hora = 3
        self.ritmo(qr_tope_hora=2)
        self.clientes_nuevos(5)
        self.arma_sofia()
        lote = self.lote_de()
        vista = self.api().za_lote_actual()['lote']
        self.assertEqual(vista['limite_por_hora'], 2)
        self.assertTrue(all(fila['cantidad'] <= 2 for fila in vista['plan']['por_hora']), vista['plan'])
        res = self.aprobar(lote)
        self.assertEqual(res['enviadas'] + res['programadas'], 5)
        gastados = [c.enviados for c in self.Cupo.sudo().search([])]
        self.assertTrue(gastados and max(gastados) <= 2, gastados)
        self.assertEqual(len(self.envios()), 1)
