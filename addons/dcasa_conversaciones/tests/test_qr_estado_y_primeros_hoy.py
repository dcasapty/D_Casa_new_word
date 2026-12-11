"""Lo que Odoo sabe del puente del QR (conectado, caído o BLOQUEADO por WhatsApp) y cuántos primeros salieron hoy.

* ``_dcasa_qr_estado``: el Worker dice «bloqueado: …» cuando WhatsApp restringió, limitó o cerró la cuenta
  (``juan/src/canales/whatsappQr.ts``); Odoo lo lee de ahí y, con el puente bloqueado, ``_dcasa_qr_disponible`` lo dice
  claro. Un puente solo caído («desconectado hace 4 min») o un Worker que no contesta NO es un bloqueo.
* ``dcasa.primer.contacto._enviados_del_dia``: los primeros mensajes ENVIADOS hoy (día de Panamá): ni fallidos ni
  programados que todavía no salen.
"""
from datetime import datetime, timedelta

from odoo import fields
from odoo.tests import tagged

from .common import respuesta_http
from .test_seguir_qr import SALUD_QR, SALUD_QR_CAIDO, SeguirQrCase

# Lo que de verdad contesta el Worker cuando el puente dice «bloqueado» (juan/test/canales/whatsappQr.test.ts).
DETALLE_BLOQUEADO = ('bloqueado: WhatsApp restringió o cerró la sesión; el puente no reintenta solo '
                     '(ver docs/JUAN_PUENTE.md)')


def salud(**canal):
    return {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': False, **canal}}}


@tagged('post_install', '-at_install')
class TestEstadoDelQr(SeguirQrCase):

    def estado(self, respuesta):
        self.salud_simulada.return_value = respuesta
        return self.Conversacion._dcasa_qr_estado()

    def test_conectado(self):
        e = self.estado(SALUD_QR)
        self.assertEqual((e['consultado'], e['conectado'], e['bloqueado']), (True, True, False))
        self.assertEqual(self.Conversacion._dcasa_qr_disponible(), (True, ''))

    def test_bloqueado_por_whatsapp_se_lee_del_detalle_del_worker(self):
        e = self.estado(salud(detalle=DETALLE_BLOQUEADO))
        self.assertEqual((e['consultado'], e['conectado'], e['bloqueado']), (True, False, True))
        self.assertTrue(e['detalle'].startswith('bloqueado:'))
        disponible, por_que = self.Conversacion._dcasa_qr_disponible()
        self.assertFalse(disponible)
        self.assertIn('bloqueó o limitó', por_que, 'no dice «no está conectado»: dice lo que de verdad pasa')
        self.assertFalse(self.Conversacion._dcasa_qr_conectado())

    def test_otras_formas_de_decir_que_whatsapp_limito_el_numero(self):
        for detalle in ('Bloqueada', 'bloqueado', 'limitado por WhatsApp', 'restringida',
                        'cuenta cerrada por WhatsApp'):
            with self.subTest(detalle=detalle):
                self.assertTrue(self.estado(salud(detalle=detalle))['bloqueado'])
        self.assertTrue(self.estado(salud(detalle='otra cosa', bloqueado=True))['bloqueado'], 'o con su propia llave')

    def test_un_puente_solo_caido_no_es_un_bloqueo(self):
        for detalle in ('desconectado hace 4 min (se reintenta solo)', 'necesita_qr', 'iniciando',
                        'el puente contestó 502', 'desbloqueado', 'no está bloqueado', ''):
            with self.subTest(detalle=detalle):
                e = self.estado(salud(detalle=detalle))
                self.assertEqual((e['consultado'], e['conectado'], e['bloqueado']), (True, False, False))
        self.assertEqual(self.estado(SALUD_QR_CAIDO)['bloqueado'], False)
        self.assertIn('no está conectado', self.Conversacion._dcasa_qr_disponible()[1])

    def test_conectado_manda_aunque_el_detalle_diga_otra_cosa(self):
        self.assertFalse(self.estado(salud(conectado=True, detalle=DETALLE_BLOQUEADO))['bloqueado'])

    def test_si_el_worker_no_contesta_no_se_sabe_nada(self):
        for respuesta in ({'ok': False, 'estado_http': 502}, {'ok': True, 'canales': {}}, {'ok': True}):
            with self.subTest(respuesta=respuesta):
                e = self.estado(respuesta)
                self.assertEqual((e['consultado'], e['conectado'], e['bloqueado']), (False, False, False))


@tagged('post_install', '-at_install')
class TestPrimerosEnviadosHoy(SeguirQrCase):

    def cliente_nuevo(self, n):
        oficial = self.conversacion('Hola, ¿tienen camas?', canal='whatsapp_cloud', id_externo=f'5076{3000000 + n:07d}',
                                    nombre=f'Zzcliente Hoy {n}', ts=fields.Datetime.now() - timedelta(days=2))
        return oficial.partner_id, oficial

    def escribir_a(self, n):
        partner, oficial = self.cliente_nuevo(n)
        return self.Conv._dcasa_iniciar_en_qr(partner, 'Hola, soy Ana de D\'CASA. ¿Seguimos?', 'seguir_qr',
                                              origen=oficial)

    def hoy(self, libro=None):
        """Los de hoy, a la hora (de la base) del último asiento: así la prueba no depende de cuándo corra."""
        asiento = libro or self.Libro.search([], limit=1)
        return self.Libro._enviados_del_dia(ahora=asiento.create_date)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Libro = cls.env['dcasa.primer.contacto']

    def test_cuenta_los_que_salieron_y_solo_esos(self):
        self.ajustes.qr_primeros_por_dia = 0
        self.assertEqual(self.Libro._enviados_del_dia(), 0)
        self.escribir_a(1)
        self.escribir_a(2)
        self.assertEqual(self.hoy(), 2)

    def test_un_envio_fallido_o_por_enviar_no_cuenta(self):
        self.ajustes.qr_primeros_por_dia = 0
        self.escribir_a(1)
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'puente caído'}, estado=502)
        resultado = self.escribir_a(2)
        self.assertFalse(resultado['enviado'])
        self.assertEqual(self.Libro.search_count([]), 2, 'los dos quedan en el libro')
        self.assertEqual(self.hoy(), 1, 'pero solo uno salió')

    def test_lo_programado_para_otro_dia_no_cuenta_hoy(self):
        self.ajustes.qr_primeros_por_dia = 1
        self.escribir_a(1)
        programado = self.escribir_a(2)
        self.assertTrue(programado['programado'])
        self.assertEqual(self.hoy(), 1)

    def test_el_dia_es_el_de_panama_no_el_de_utc(self):
        self.ajustes.qr_primeros_por_dia = 0
        self.escribir_a(1)
        asiento = self.Libro.search([], limit=1)
        ahora = datetime(2026, 12, 7, 15, 0)   # 10:00 a. m. del 7 de diciembre en Panamá (UTC-5)
        casos = (
            (datetime(2026, 12, 7, 4, 59), 0),    # 11:59 p. m. del 6 en Panamá: es de ayer
            (datetime(2026, 12, 7, 5, 0), 1),     # medianoche en Panamá: ya es hoy
            (datetime(2026, 12, 8, 4, 59), 1),    # 11:59 p. m. del 7 en Panamá: todavía es hoy
            (datetime(2026, 12, 8, 5, 0), 0),     # ya es mañana
        )
        for cuando, esperado in casos:
            with self.subTest(cuando=cuando):
                self.env.cr.execute('UPDATE dcasa_primer_contacto SET create_date = %s, sale_en = NULL WHERE id = %s',
                                    (cuando, asiento.id))
                asiento.invalidate_recordset()
                self.assertEqual(self.Libro._enviados_del_dia(ahora=ahora), esperado)

    def test_el_dia_de_lo_programado_es_el_de_cuando_sale(self):
        """Como el tope: un primer mensaje que se anotó ayer y salió hoy (programado) cuenta hoy, no ayer."""
        self.ajustes.qr_primeros_por_dia = 0
        self.escribir_a(1)
        asiento = self.Libro.search([], limit=1)
        ahora = datetime(2026, 12, 7, 15, 0)
        self.env.cr.execute('UPDATE dcasa_primer_contacto SET create_date = %s, sale_en = %s WHERE id = %s',
                            (datetime(2026, 12, 6, 15, 0), datetime(2026, 12, 7, 13, 0), asiento.id))
        asiento.invalidate_recordset()
        self.assertEqual(self.Libro._enviados_del_dia(ahora=ahora), 1)
        self.assertEqual(self.Libro._enviados_del_dia(ahora=ahora + timedelta(days=1)), 0)
