"""El ritmo del WhatsApp de seguimiento (QR): tope por hora, tope por día, espera al azar y calentamiento (2026-12-14,
docs/SEGUIMIENTO_QR.md › «Ritmo del QR»).

WhatsApp ya bloqueó el número una vez por mandar muchos mensajes juntos y el «Lote de hoy» trae 300 clientes. Con el
interruptor apagado (de fábrica) todo sale igual que siempre; encendido, lo que no cabe queda «programado» en fila y un
cron de 1 minuto lo suelta de a poco. La factura que pidió un cliente en un chat vivo cuenta pero no espera, y un error
del cálculo deja el mensaje en fila (nunca se pierde)."""
import itertools
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import ritmo_qr as RQ
from .common import respuesta_http
from .test_seguir_qr import SeguirQrCase

# 10:00 de la mañana en Panamá (UTC-5): lejos de la medianoche.
DIEZ_DE_LA_MANANA = datetime(2026, 12, 14, 15, 0)
LOG_DEL_RITMO = 'odoo.addons.dcasa_conversaciones.models.mensaje_ritmo'


@contextmanager
def reloj(instante=DIEZ_DE_LA_MANANA):
    """El reloj de Python y el de la base de datos quietos en ``instante`` (se mueven con ``tick``)."""
    with freeze_time(instante) as congelado, \
            patch('odoo.sql_db.BaseCursor.now', lambda cursor: fields.Datetime.now()):
        yield congelado


@tagged('post_install', '-at_install')
class TestReglasDelRitmo(SeguirQrCase):
    """Las cuentas puras, sin base de datos."""

    def test_calentamiento_sube_cada_dia_hasta_el_maximo(self):
        desde = date(2026, 12, 14)
        cupo = lambda dias, **kw: RQ.cupo_del_dia(desde + timedelta(days=dias), calentar_desde=desde,  # noqa: E731
                                                  inicio=20, subida_pct=20, **kw)
        self.assertEqual([cupo(d) for d in range(4)], [20, 24, 29, 35])
        self.assertEqual(cupo(5), 50, '20 × 1,2⁵ = 49,8 → 50')
        self.assertEqual(cupo(30, maximo=150), 150, 'no pasa del máximo')
        self.assertEqual(cupo(10, maximo=150, tope_dia=80), 80, 'ni del tope del día')
        self.assertEqual(cupo(-3), 20, 'antes de empezar cuenta como el primer día')
        self.assertEqual(cupo(5000, maximo=150), 150, 'sin desbordarse')

    def test_cero_es_sin_ese_limite(self):
        hoy = date(2026, 12, 14)
        self.assertIsNone(RQ.cupo_del_dia(hoy))
        self.assertEqual(RQ.cupo_del_dia(hoy, tope_dia=80), 80)
        self.assertIsNone(RQ.cupo_del_dia(hoy, calentar_desde=hoy, inicio=0, maximo=150), 'sin inicio no calienta')
        self.assertEqual(RQ.cupo_del_dia(hoy, tope_dia=80, inicio=20, subida_pct=20), 80, 'sin fecha no calienta')

    def test_la_espera_al_azar_queda_dentro_del_rango(self):
        self.assertEqual(RQ.espera_segundos(45, 120, 0), 45)
        self.assertEqual(RQ.espera_segundos(45, 120, 1), 120)
        self.assertEqual(RQ.espera_segundos(45, 120, 0.5), 82.5)
        self.assertEqual(RQ.espera_segundos(45, 0, 0.7), 45, 'sin máxima, la mínima')
        self.assertEqual(RQ.espera_segundos(0, 0, 0.7), 0)
        salida = DIEZ_DE_LA_MANANA
        for azar in (0, 0.001, 0.25, 0.5, 0.999, 1, -2, 7):
            with self.subTest(azar=azar):
                siguiente = RQ.siguiente_salida(salida, 45, 120, azar)
                self.assertGreaterEqual(siguiente, salida + timedelta(seconds=45))
                self.assertLessEqual(siguiente, salida + timedelta(seconds=120))

    def test_cuando_sale_por_hora_por_dia_y_por_la_espera(self):
        ahora = DIEZ_DE_LA_MANANA
        manana = datetime(2026, 12, 15, 5, 0)
        hace = [ahora - timedelta(minutes=m) for m in (50, 40, 30)]
        self.assertIsNone(RQ.cuando_sale(ahora, hace, 3, 4, None, None, manana))
        lleno = RQ.cuando_sale(ahora, sorted(hace), 3, 3, None, None, manana)
        self.assertEqual(lleno, hace[0] + timedelta(hours=1, seconds=1), 'cuando la más vieja cumple la hora')
        self.assertEqual(RQ.cuando_sale(ahora, [], 80, 0, 80, None, manana), manana)
        self.assertIsNone(RQ.cuando_sale(ahora, [], 79, 0, 80, None, manana))
        espera = ahora + timedelta(seconds=70)
        self.assertEqual(RQ.cuando_sale(ahora, [], 0, 0, None, espera, manana), espera)
        en_hora, en_dia = RQ.cuentas(ahora, [ahora - timedelta(hours=1), ahora - timedelta(minutes=59)],
                                     datetime(2026, 12, 14, 5, 0))
        self.assertEqual((len(en_hora), en_dia), (1, 2), 'la de hace justo una hora ya no cuenta en la hora')

    def test_la_marca_de_material_no_se_manda_desde_afuera(self):
        self.assertTrue(RQ.es_material(RQ.con_material()))
        self.assertFalse(RQ.es_material({RQ.CLAVE_MATERIAL: True}), 'por RPC solo llega un True: no vale')
        self.assertFalse(RQ.es_material({}))


class RitmoCase(SeguirQrCase):

    def setUp(self):
        super().setUp()
        self.azar = patch.object(type(self.Mensaje), '_ritmo_azar', return_value=0.5)
        self.azar.start()
        self.addCleanup(self.azar.stop)
        self._chats = {}
        # Cada envío con su propio id del canal (con uno solo, el segundo se fusionaría con el primero como su eco).
        ids = itertools.count(1)
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': True, 'id_mensaje': f'wamid.ritmo.{next(ids)}'})

    def chat(self, n=0, vivo=True):
        """Un chat del QR donde el cliente ya escribió (``vivo``: hace un rato; si no, hace dos días)."""
        if n not in self._chats:
            cuando = fields.Datetime.now() - (timedelta(minutes=5) if vivo else timedelta(days=2))
            self._chats[n] = self.conversacion('Hola, ¿tienen camas?', canal='whatsapp_qr',
                                               id_externo=f'5076{3000000 + n:07d}', nombre=f'Zzritmo {n}', ts=cuando)
        return self._chats[n]

    def escribir(self, n=0, texto='¿Seguimos con tu cama?', material=False, **kw):
        conv = self.chat(n, **kw)
        Conv = self.Conversacion.with_user(self.vendedora)
        if material:
            Conv = Conv.with_context(**RQ.con_material())
        Conv.enviar_respuesta(conv.id, texto)
        return self.Mensaje.search([('conversacion_id', '=', conv.id), ('tipo', '=', 'mensaje'),
                                    ('direccion', '=', 'saliente')], order='id desc', limit=1)

    def encender(self, **valores):
        self.ajustes.write({'qr_ritmo_activo': True, 'qr_tope_hora': 0, 'qr_tope_dia': 0, 'qr_pausa_min_seg': 0,
                            'qr_pausa_max_seg': 0, **valores})

    def en_fila(self):
        return self.Mensaje.search([('dcasa_ritmo_retenido', '=', True), ('estado_envio', '=', 'programado')])


@tagged('post_install', '-at_install')
class TestRitmoQr(RitmoCase):

    def test_viene_apagado_y_sin_cifras(self):
        ajustes = self.env['dcasa.juan.ajustes'].new({})
        self.assertFalse(ajustes.qr_ritmo_activo)
        for campo in ('qr_tope_hora', 'qr_tope_dia', 'qr_pausa_min_seg', 'qr_pausa_max_seg', 'qr_calentar_inicio',
                      'qr_calentar_subida_pct', 'qr_calentar_maximo'):
            self.assertEqual(ajustes[campo], 0, campo)
        self.assertFalse(ajustes.qr_calentar_desde)

    def test_apagado_todo_sale_como_hoy(self):
        self.ajustes.write({'qr_ritmo_activo': False, 'qr_tope_hora': 1, 'qr_pausa_min_seg': 600,
                            'qr_pausa_max_seg': 900})
        mensajes = [self.escribir(n % 3) for n in range(12)]
        self.assertEqual({m.estado_envio for m in mensajes}, {'enviado'})
        self.assertEqual(len(self.envios()), 12)
        self.assertFalse(any(m.dcasa_ritmo_salida or m.dcasa_ritmo_retenido for m in mensajes),
                         'apagado no anota nada')
        self.assertEqual(self.Mensaje._cron_ritmo_qr(), 0)

    def test_los_numeros_no_pueden_ser_negativos_ni_la_minima_mayor_que_la_maxima(self):
        for valores in ({'qr_tope_hora': -1}, {'qr_tope_dia': -1}, {'qr_pausa_min_seg': -5},
                        {'qr_calentar_subida_pct': 101}, {'qr_calentar_inicio': -1}):
            with self.subTest(valores=valores), self.assertRaises(ValidationError):
                self.ajustes.write(valores)
        with self.assertRaisesRegex(ValidationError, 'igual o mayor que la mínima'):
            self.ajustes.write({'qr_pausa_min_seg': 120, 'qr_pausa_max_seg': 45})
        self.ajustes.write({'qr_pausa_min_seg': 45, 'qr_pausa_max_seg': 120})
        self.ajustes.write({'qr_pausa_min_seg': 45, 'qr_pausa_max_seg': 0})   # 0 = la mínima siempre

    def test_la_espera_al_azar_deja_el_siguiente_programado_y_el_cron_lo_suelta(self):
        self.encender(qr_pausa_min_seg=60, qr_pausa_max_seg=120)
        with reloj() as tiempo:
            primero = self.escribir(0)
            segundo = self.escribir(1)
            self.assertEqual(primero.estado_envio, 'enviado')
            self.assertEqual(primero.dcasa_ritmo_salida, DIEZ_DE_LA_MANANA)
            self.assertEqual((segundo.estado_envio, segundo.dcasa_ritmo_retenido), ('programado', True),
                             'no es un error: espera su turno')
            self.assertFalse(segundo.error_envio)
            self.assertEqual(segundo.programado_para, DIEZ_DE_LA_MANANA + timedelta(seconds=90),
                             'azar 0,5 entre 60 y 120 segundos')
            self.assertIn('En fila', segundo._texto_de_envio())
            self.assertEqual(len(self.envios()), 1)
            tiempo.tick(timedelta(minutes=1))
            self.assertEqual(self.Mensaje._cron_ritmo_qr(), 0, 'todavía no le toca')
            tiempo.tick(timedelta(minutes=1))
            self.assertEqual(self.Mensaje._cron_ritmo_qr(), 1)
            self.assertEqual((segundo.estado_envio, segundo.dcasa_ritmo_retenido), ('enviado', False))
            self.assertEqual(segundo.ts, DIEZ_DE_LA_MANANA + timedelta(minutes=2), 'queda al final del hilo')
            self.assertEqual(len(self.envios()), 2)

    def test_un_lote_de_300_no_pasa_del_tope_por_hora(self):
        """Los valores que se le proponen a la dueña: 15 por hora, 80 por día, espera de 45 a 120 segundos."""
        self.encender(qr_tope_hora=15, qr_tope_dia=80, qr_pausa_min_seg=45, qr_pausa_max_seg=120)
        with reloj() as tiempo:
            lote = self.Mensaje
            for n in range(300):
                conv = self.chat(n % 20)
                lote |= conv.with_user(self.vendedora).sudo()._crear_mensaje_de_odoo(
                    f'Hola {n}, te escribo de D\'CASA.', usuario=self.vendedora)
            salieron = lote._enviar()
            self.assertEqual(salieron, 1, 'de un lote de 300 sale uno; los demás esperan su turno')
            self.assertEqual(len(self.en_fila()), 299)
            for _minuto in range(180):
                tiempo.tick(timedelta(minutes=1))
                self.Mensaje._cron_ritmo_qr()
        salidas = sorted(lote.filtered(lambda m: m.estado_envio == 'enviado').mapped('dcasa_ritmo_salida'))
        self.assertEqual(len(self.envios()), len(salidas))
        self.assertEqual(len(salidas), 45, '15 por hora durante 3 horas')
        for salida in salidas:
            en_una_hora = [s for s in salidas if salida <= s < salida + timedelta(hours=1)]
            self.assertLessEqual(len(en_una_hora), 15, salida)
        separaciones = [b - a for a, b in zip(salidas, salidas[1:], strict=False)]
        self.assertGreaterEqual(min(separaciones), timedelta(seconds=45), 'nunca dos juntos')
        self.assertEqual(len(self.en_fila()), 255, 'lo demás sigue en fila; nada fallido ni perdido')
        self.assertFalse(lote.filtered(lambda m: m.estado_envio == 'fallido'))

    def test_el_tope_del_dia_deja_lo_demas_para_manana(self):
        self.encender(qr_tope_dia=20)
        with reloj():
            mensajes = [self.escribir(n % 5) for n in range(25)]
        self.assertEqual([m.estado_envio for m in mensajes].count('enviado'), 20)
        manana = datetime(2026, 12, 15, 5, 0)   # medianoche de Panamá
        self.assertEqual(set(self.en_fila().mapped('programado_para')), {manana})

    def test_el_calentamiento_frena_el_primer_dia(self):
        self.encender(qr_calentar_desde=date(2026, 12, 13), qr_calentar_inicio=4, qr_calentar_subida_pct=50,
                      qr_calentar_maximo=150)
        with reloj():
            mensajes = [self.escribir(n % 3) for n in range(10)]
            self.assertEqual(self.ajustes.qr_ritmo_cupo_hoy, '6', 'segundo día: 4 × 1,5')
            self.assertEqual(self.ajustes.qr_ritmo_enviados_hoy, 6)
            self.assertEqual(self.ajustes.qr_ritmo_enviados_hora, 6)
            self.assertEqual(self.ajustes.qr_ritmo_en_fila, 4)
        self.assertEqual([m.estado_envio for m in mensajes].count('enviado'), 6)

    def test_la_factura_que_pidio_el_cliente_cuenta_pero_no_se_frena(self):
        self.encender(qr_tope_hora=1, qr_pausa_min_seg=600, qr_pausa_max_seg=600)
        with reloj():
            normal = self.escribir(0)
            factura = self.escribir(0, 'Aquí tienes tu factura.', material=True)
            otro = self.escribir(0)
            sin_chat_vivo = self.escribir(1, 'Aquí tienes tu factura.', material=True, vivo=False)
            conv = self.chat(0)
            self.Conversacion.with_user(self.vendedora).with_context(**{RQ.CLAVE_MATERIAL: True}).enviar_respuesta(
                conv.id, 'Te mando el pago.')
            falsa = self.Mensaje.search([('conversacion_id', '=', conv.id)], order='id desc', limit=1)
            self.assertEqual(self.ajustes.qr_ritmo_enviados_hora, 2, 'la factura cuenta')
        self.assertEqual((normal.estado_envio, factura.estado_envio), ('enviado', 'enviado'))
        self.assertTrue(factura.dcasa_ritmo_material)
        self.assertEqual(otro.estado_envio, 'programado', 'lo demás sí espera')
        self.assertEqual(sin_chat_vivo.estado_envio, 'programado', 'fuera de un chat vivo, espera')
        self.assertFalse(falsa.dcasa_ritmo_material, 'la marca no se manda por RPC')
        self.assertEqual(falsa.estado_envio, 'programado')

    def test_si_el_calculo_falla_el_mensaje_queda_en_fila_y_no_se_pierde(self):
        self.encender(qr_tope_hora=15)
        with reloj() as tiempo:
            with patch.object(type(self.Mensaje), '_ritmo_estado', side_effect=RuntimeError('se rompió')), \
                    mute_logger(LOG_DEL_RITMO):
                mensaje = self.escribir(0)
            self.assertEqual((mensaje.estado_envio, mensaje.dcasa_ritmo_retenido), ('programado', True))
            self.assertFalse(mensaje.error_envio)
            self.assertEqual(self.envios(), [], 'no salió sin su turno')
            tiempo.tick(timedelta(minutes=1))
            self.assertEqual(self.Mensaje._cron_ritmo_qr(), 1, 'al siguiente minuto sale')
        self.assertEqual(mensaje.estado_envio, 'enviado')

    def test_al_apagarlo_lo_que_estaba_en_fila_sale_como_siempre(self):
        self.encender(qr_tope_hora=1)
        with reloj():
            self.escribir(0)
            esperan = self.escribir(1) | self.escribir(2)
            self.assertEqual(esperan.mapped('estado_envio'), ['programado', 'programado'])
            self.ajustes.qr_ritmo_activo = False
            self.assertEqual(self.Mensaje._cron_ritmo_qr(), 2)
        self.assertEqual(esperan.mapped('estado_envio'), ['enviado', 'enviado'])
        self.assertEqual(len(self.envios()), 3)

    def test_lo_que_espera_en_fila_no_sale_si_el_cliente_pidio_que_no_le_escribamos(self):
        self.encender(qr_tope_hora=1)
        with reloj() as tiempo:
            self.escribir(0)
            espera = self.escribir(1, 'Te tengo la cama apartada')
            self.chat(1).partner_id.dcasa_no_contactar = True
            tiempo.tick(timedelta(hours=1, minutes=2))
            self.Mensaje._cron_ritmo_qr()
        self.assertEqual(len(self.envios()), 1, 'no le llega')
        self.assertEqual((espera.tipo, espera.estado_envio), ('nota', 'enviado'), 'queda como nota interna')
        self.assertIn('no le escribamos', espera.texto)

    def test_el_cron_de_siempre_no_suelta_la_fila_del_ritmo(self):
        self.encender(qr_tope_hora=1)
        with reloj() as tiempo:
            self.escribir(0)
            espera = self.escribir(1)
            tiempo.tick(timedelta(hours=2))
            self.Mensaje._cron_enviar_programados()
            self.assertEqual(espera.estado_envio, 'programado', 'la fila la suelta el cron del ritmo')

    def test_con_el_qr_caido_no_se_suelta_nada(self):
        self.encender(qr_tope_hora=1)
        with reloj() as tiempo:
            self.escribir(0)
            espera = self.escribir(1)
            tiempo.tick(timedelta(hours=2))
            with patch.object(type(self.Conversacion), '_dcasa_qr_estado',
                              return_value={'consultado': True, 'conectado': False, 'bloqueado': False,
                                            'detalle': ''}):
                self.assertEqual(self.Mensaje._cron_ritmo_qr(), 0)
            self.assertEqual(espera.estado_envio, 'programado')
