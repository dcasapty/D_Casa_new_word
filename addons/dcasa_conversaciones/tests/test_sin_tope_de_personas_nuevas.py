"""«Primeros mensajes por día» = 0 es SIN TOPE (Zona de Ataque, docs/ZONA_DE_ATAQUE.md contrato C4).

Con 0 el tope del día no difiere ningún primer mensaje (ni calcula «cuándo sale» por él); con un valor positivo todo
sigue como antes. Los demás frenos (minutos entre uno y otro, un solo intento, «No contactar») no cambian. Y si el
puente todavía tiene su tope de fábrica (15) y contesta 429 «frios», el mensaje queda fallido con aviso, como antes."""
from datetime import datetime, timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from ..models.mensaje import TEXTO_TOPE_QR
from .common import respuesta_http
from .test_seguir_qr import SeguirQrCase


@tagged('post_install', '-at_install')
class TestSinTopeDePersonasNuevas(SeguirQrCase):

    def cliente_nuevo(self, n):
        """Otra persona del WhatsApp oficial, ya fuera de las 24 horas (un celular distinto por ``n``)."""
        oficial = self.conversacion('Hola, ¿tienen camas?', canal='whatsapp_cloud', id_externo=f'5076{2000000 + n:07d}',
                                    nombre=f'Zzcliente Nuevo {n}', ts=fields.Datetime.now() - timedelta(days=2))
        return oficial.partner_id, oficial

    def escribir_a(self, cuantos, desde=0):
        """Le escribe primero a ``cuantos`` personas distintas; devuelve lo que contestó cada envío."""
        resultados = []
        for n in range(desde, desde + cuantos):
            partner, oficial = self.cliente_nuevo(n)
            resultados.append(self.Conv._dcasa_iniciar_en_qr(
                partner, 'Hola, soy Ana de D\'CASA. ¿Seguimos con tu cama?', 'seguir_qr', origen=oficial))
        return resultados

    def test_el_ajuste_acepta_cero_y_hasta_mil(self):
        for dentro in (0, 1, 15, 16, 1000):
            with self.subTest(dentro=dentro):
                self.ajustes.qr_primeros_por_dia = dentro
                self.assertEqual(self.ajustes.qr_primeros_por_dia, dentro)
        for fuera in (-1, 1001):
            with self.subTest(fuera=fuera), self.assertRaisesRegex(ValidationError, '0 = sin tope'):
                self.ajustes.qr_primeros_por_dia = fuera

    def test_sin_tope_ninguno_sale_programado_para_otro_dia(self):
        self.ajustes.qr_primeros_por_dia = 0
        resultados = self.escribir_a(25)   # más que el tope de fábrica (10) y que el del puente (15)
        self.assertTrue(all(r['enviado'] and not r.get('programado') for r in resultados), resultados)
        self.assertTrue(all(r['programado_para'] is None for r in resultados))
        self.assertEqual(len(self.envios()), 25)
        self.assertEqual(self.env['dcasa.primer.contacto'].search_count([]), 25, 'cada uno queda en el libro')
        self.assertIsNone(self.Conversacion._dcasa_cuando_sale(self.ajustes), 'el tope no difiere nada')

    def test_con_un_tope_positivo_todo_sigue_como_antes(self):
        self.ajustes.qr_primeros_por_dia = 3
        resultados = self.escribir_a(5)
        self.assertEqual([bool(r['enviado']) for r in resultados], [True, True, True, False, False])
        self.assertEqual([bool(r.get('programado')) for r in resultados], [False, False, False, True, True])
        for r in resultados[3:]:
            self.assertGreater(fields.Datetime.from_string(r['programado_para'].replace('T', ' ')[:19]),
                               fields.Datetime.now())
        self.assertEqual(len(self.envios()), 3)
        self.assertIsNotNone(self.Conversacion._dcasa_cuando_sale(self.ajustes), 'el día está lleno')

    def test_sin_tope_los_minutos_entre_uno_y_otro_siguen_mandando(self):
        self.ajustes.write({'qr_primeros_por_dia': 0, 'qr_minutos_entre_primeros': 15})
        (primero,) = self.escribir_a(1)
        self.assertTrue(primero['enviado'])
        libro = self.env['dcasa.primer.contacto'].search([], limit=1)
        cuando = self.Conversacion._dcasa_cuando_sale(self.ajustes, libro.create_date + timedelta(minutes=5))
        self.assertIsNotNone(cuando, 'quedan 10 minutos de los 15: el siguiente espera')
        self.assertGreaterEqual(cuando, libro.create_date + timedelta(minutes=15))
        self.assertLess(cuando, libro.create_date + timedelta(minutes=17), 'espera los minutos, no un día')

    def test_los_minutos_entre_uno_y_otro_cuentan_aunque_cambie_el_dia_a_medianoche(self):
        """Uno salió a las 11:56 p. m. de Panamá: a las 12:01 a. m. el siguiente sigue esperando sus 15 minutos.

        Antes solo se miraban los del mismo día local: pasada la medianoche no veía el de las 11:56 y dejaba salir el
        siguiente al momento (lo destapó el CI #429, que corrió a las 11:56 p. m.)."""
        self.ajustes.write({'qr_primeros_por_dia': 0, 'qr_minutos_entre_primeros': 15})
        (primero,) = self.escribir_a(1)
        self.assertTrue(primero['enviado'])
        libro = self.env['dcasa.primer.contacto'].search([], limit=1)
        noche = datetime(2026, 12, 9, 4, 56)   # 23:56 del 8 de diciembre en Panamá (UTC-5)
        self.env.cr.execute('UPDATE dcasa_primer_contacto SET create_date = %s WHERE id = %s', (noche, libro.id))
        libro.invalidate_recordset(['create_date'])
        cuando = self.Conversacion._dcasa_cuando_sale(self.ajustes, noche + timedelta(minutes=5))
        self.assertIsNotNone(cuando, 'pasada la medianoche todavía faltan 10 de los 15 minutos')
        self.assertGreaterEqual(cuando, noche + timedelta(minutes=15))
        self.assertLess(cuando, noche + timedelta(minutes=17), 'espera los minutos, no un día')

    def test_sin_tope_un_solo_intento_y_no_contactar_siguen_mandando(self):
        self.ajustes.qr_primeros_por_dia = 0
        self.iniciar()
        with self.assertRaisesRegex(UserError, 'no ha contestado'):
            self.iniciar('¿Pudiste verlo?')
        otro, oficial = self.cliente_nuevo(1)
        otro.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.Conv._dcasa_iniciar_en_qr(otro, 'Hola', 'seguir_qr', origen=oficial)

    def test_si_el_puente_aun_tiene_su_tope_de_15_el_mensaje_queda_fallido_con_aviso(self):
        """Odoo sin tope pero el puente todavía en 15: el 429 «frios» no se reintenta días después."""
        self.ajustes.qr_primeros_por_dia = 0
        self.worker.return_value = respuesta_http(
            {'ok': False, 'error': 'puente /api/enviar → 429 {"ok":false,"limite":"frios","detalle":"tope de 15 '
                                   'personas nuevas por día"}'}, estado=502)
        r = self.iniciar()
        mensaje = self.Mensaje.search([('conversacion_id', '=', r['conversacion_id']), ('tipo', '=', 'mensaje')],
                                      limit=1)
        self.assertEqual((mensaje.estado_envio, mensaje.error_envio), ('fallido', TEXTO_TOPE_QR[:200]))
