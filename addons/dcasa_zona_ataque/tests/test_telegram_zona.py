"""Telegram a Gerencia: un aviso por cada venta de la Zona y un resumen cada noche. Con un Telegram falso; nunca rompe
nada."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia


class TelegramFalso(MedicionCase):

    def telegram(self, *usuarios, falla=False):
        """Vincula Telegram a esos usuarios y lo cambia por uno falso: ``enviados`` junta lo que saldría."""
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': str(n) * 3})

        def enviar(_enlace, chat_id, texto, botones=None):
            if falla:
                raise RuntimeError('Telegram caído')
            enviados.append((chat_id, texto))
            return {'ok': True}
        parche = patch.object(type(Enlace), '_enviar', enviar)
        parche.start()
        self.addCleanup(parche.stop)
        return enviados


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElAvisoDeCadaVenta(TelegramFalso):

    def test_cada_venta_de_la_zona_avisa_a_gerencia_una_sola_vez(self):
        enviados = self.telegram(self.gerente)
        self.cifras(comision=5.0, reparto=50.0)
        partner, _c, _l, caso = self.caso_nuevo('Marta Aviso', '61800001')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(partner, 200.0, cobro=dia(2), vendedora=self.vendedora2)
        self.assertEqual(enviados, [], 'el aviso no sale dentro del cobro')
        self.Atribucion._cron_medicion()
        self.assertEqual(len(enviados), 1)
        chat, texto = enviados[0]
        self.assertEqual(chat, '111')
        for dato in ('Venta de la Zona de Ataque', '$200.00', 'Marta Aviso', 'en la tienda', 'Pamela Zona',
                     'Llegó por Juan', 'La Zona le escribió', 'Compró', 'Comisión de la Zona'):
            self.assertIn(dato, texto)
        self.assertTrue(self.Atribucion.sudo().search([]).avisada_en)
        self.Atribucion._cron_medicion()
        self.assertEqual(len(enviados), 1, 'una venta se avisa una sola vez')

    def test_dos_ventas_dos_avisos(self):
        enviados = self.telegram(self.gerente)
        for n in (2, 3):
            partner, _c, _l, _caso = self.caso_nuevo(f'Cliente {n}', f'6180000{n}')
            self.factura(partner, 100.0 * n, cobro=dia(1))
        self.Atribucion._cron_medicion()
        self.assertEqual(len(enviados), 2)

    def test_la_venta_del_sitio_web_dice_que_la_comision_web_no_cambia(self):
        enviados = self.telegram(self.gerente)
        partner, _c, _l, caso = self.caso_nuevo('Marta Web', '61800004')
        orden = self.pedido(partner, 100.0)
        orden._dcasa_escribir_marca(dcasa_nacio_en_web=True)
        self.factura(partner, 100.0, cobro=dia(1), orden=orden)
        self.Atribucion._cron_medicion()
        self.assertIn('la comisión web no cambia', enviados[0][1])

    def test_una_venta_que_no_es_de_la_zona_no_avisa_nada(self):
        enviados = self.telegram(self.gerente)
        otro = self.Partner.create({'name': 'Sin Caso', 'phone': '+507 6180-0005', 'email': 'x5@example.com'})
        self.factura(otro, 100.0, cobro=dia(1))
        self.Atribucion._cron_medicion()
        self.assertEqual(enviados, [])

    def test_sin_telegram_vinculado_no_pasa_nada(self):
        partner, _c, _l, caso = self.caso_nuevo('Sin Telegram', '61800006')
        self.factura(partner, 100.0, cobro=dia(1))
        self.assertEqual(self.Atribucion._cron_medicion()['avisos'], 1)
        self.assertTrue(self.Atribucion.sudo().search([]).avisada_en)

    def test_si_telegram_falla_no_se_rompe_nada(self):
        self.telegram(self.gerente, falla=True)
        partner, _c, _l, caso = self.caso_nuevo('Telegram Caido', '61800007')
        factura = self.factura(partner, 100.0, cobro=dia(1))
        resumen = self.Atribucion._cron_medicion()
        self.assertEqual(factura.payment_state, 'paid')
        self.assertIsNotNone(resumen['avisos'], 'el paso corrió')
        self.assertEqual(self.Atribucion.sudo().search_count([('estado', '=', 'activa')]), 1)

    def test_si_armar_el_texto_falla_la_venta_sigue_en_pie(self):
        enviados = self.telegram(self.gerente)
        partner, _c, _l, caso = self.caso_nuevo('Texto Roto', '61800008')
        self.factura(partner, 100.0, cobro=dia(1))
        with patch.object(type(self.Atribucion), '_texto_del_aviso', side_effect=RuntimeError('roto')):
            self.Atribucion._cron_medicion()
        self.assertEqual(enviados, [])
        self.assertEqual(self.Atribucion.sudo().search_count([('estado', '=', 'activa')]), 1)

    def test_no_avisa_de_una_venta_que_ya_se_anulo(self):
        enviados = self.telegram(self.gerente)
        partner, _c, _l, caso = self.caso_nuevo('Anulada', '61800009')
        factura = self.factura(partner, 100.0, cobro=dia(1))
        self.nota_de_credito(factura, fecha=dia(1))
        self.Atribucion._cron_medicion()
        self.assertEqual(enviados, [])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElResumenDeLaNoche(TelegramFalso):

    def test_manda_un_resumen_con_lo_del_dia_y_solo_uno_por_dia(self):
        enviados = self.telegram(self.gerente)
        self.cifras(comision=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Resumen', '61900001')
        otro, _c2, _l2, caso2 = self.caso_nuevo('Resumen Dos', '61900002', motivo='cotizacion')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(partner, 100.0, cobro=dia(0), vendedora=self.vendedora2)
        self.factura(otro, 50.0, cobro=dia(0))
        self.Caso.with_user(self.persona).za_latido()
        self.assertTrue(self.Atribucion._cron_resumen_nocturno())
        texto = enviados[-1][1]
        for dato in ('Resumen de la Zona de Ataque', '07/12/2026', 'Ventas: 2 por $150.00',
                     'Recuperado de cotizaciones muertas: $50.00',
                     'Clientes nuevos en la Zona hoy: 2 · ya se les escribió a 1 · contestaron 0.',
                     'Esfuerzo: 1 mensaje · 0 horas conectadas.', 'Comisión devengada hoy'):
            self.assertIn(dato, texto)
        for jerga in ('Clientes que le pasaron', 'horas conectadas.\n0.0', '0.0 horas'):
            self.assertNotIn(jerga, texto)
        antes = len(enviados)
        self.assertFalse(self.Atribucion._cron_resumen_nocturno(), 'ya se mandó hoy')
        self.assertEqual(len(enviados), antes)
        with freeze_time('2026-12-08 15:00:00'):
            self.assertTrue(self.Atribucion._cron_resumen_nocturno(), 'al día siguiente, otro')
            self.assertIn('Ventas: 0 por $0.00', enviados[-1][1])

    def test_si_la_zona_esta_pausada_el_resumen_lo_dice(self):
        enviados = self.telegram(self.gerente)
        self.caso_nuevo('Pausada', '61900003')
        self.Caso.with_user(self.persona).za_pausar()
        enviados.clear()
        self.Atribucion._cron_resumen_nocturno()
        self.assertIn('pausada', enviados[-1][1])

    def test_antes_de_que_empiece_la_zona_no_manda_nada(self):
        enviados = self.telegram(self.gerente)
        self.assertFalse(self.Caso.sudo().search([]))
        self.assertFalse(self.Atribucion._cron_resumen_nocturno())
        self.assertEqual(enviados, [])

    def test_si_telegram_falla_el_resumen_no_rompe_nada(self):
        self.telegram(self.gerente, falla=True)
        self.caso_nuevo('Falla', '61900004')
        self.Atribucion._cron_resumen_nocturno()   # no levanta nada
        with freeze_time('2026-12-09 15:00:00'), \
                patch.object(type(self.Atribucion), '_texto_del_resumen', side_effect=RuntimeError('roto')):
            self.assertFalse(self.Atribucion._cron_resumen_nocturno(), 'no se pudo armar: no sale y no rompe')

    def test_el_cron_nocturno_existe_y_corre_por_la_noche_de_panama(self):
        cron = self.env.ref('dcasa_zona_ataque.ir_cron_za_resumen_nocturno')
        self.assertEqual((cron.interval_number, cron.interval_type), (1, 'days'))
        self.assertEqual(cron.nextcall.hour, 1, '1:00 a. m. UTC son las 8:00 p. m. en Panamá')
        self.assertEqual(self.env.ref('dcasa_zona_ataque.ir_cron_za_medicion').interval_number, 30)
