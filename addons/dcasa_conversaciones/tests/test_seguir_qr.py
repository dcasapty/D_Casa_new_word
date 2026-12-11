"""El WhatsApp de seguimiento (docs/SEGUIMIENTO_QR.md): escribir PRIMERO por el número del QR a un cliente que venía
por el WhatsApp oficial (o enviarle su factura), con los frenos en el servidor."""
from datetime import datetime, timedelta
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import fields
from odoo.addons.dcasa_contactos.models.res_partner import SIN_DUPLICADOS
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import seguimiento_qr as Q
from ..models.mensaje import TEXTO_TOPE_QR, tope_de_personas_nuevas
from .common import JuanCase, respuesta_http

SALUD_QR = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': True}}}
SALUD_QR_CAIDO = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': False}}}
CELULAR = '50761112222'


@tagged('post_install', '-at_install')
class TestFuncionesPuras(JuanCase):

    def test_ventana_de_24_horas_solo_en_los_canales_de_meta(self):
        ahora = datetime(2026, 12, 2, 15, 0)
        self.assertTrue(Q.ventana_abierta('whatsapp_cloud', ahora - timedelta(hours=23), ahora))
        self.assertFalse(Q.ventana_abierta('whatsapp_cloud', ahora - timedelta(hours=25), ahora))
        self.assertFalse(Q.ventana_abierta('whatsapp_cloud', None, ahora))
        self.assertTrue(Q.ventana_abierta('whatsapp_qr', None, ahora))

    def test_celular_e164(self):
        self.assertEqual(Q.celular_e164('', None, '6111-2222'), CELULAR)
        self.assertEqual(Q.celular_e164('+507 6111 2222'), CELULAR)
        self.assertEqual(Q.celular_e164('13055551234'), '13055551234')
        self.assertEqual(Q.celular_e164('abc', ''), '')

    def test_ningun_mensaje_lleva_ya_la_frase_de_baja_y_la_antigua_se_reconoce(self):
        self.assertFalse(hasattr(Q, 'con_frase_de_baja'), 'la frase ya no se agrega a ningún mensaje (2026-12-10)')
        self.assertEqual(Q.textos_posibles('  Hola, soy Ana de D\'CASA. '),
                         ['Hola, soy Ana de D\'CASA.', 'Hola, soy Ana de D\'CASA.\n\n' + Q.FRASE_DE_BAJA_ANTIGUA])

    def test_tope_de_personas_nuevas_del_puente(self):
        self.assertTrue(tope_de_personas_nuevas(
            'puente /api/enviar → 429 {"ok":false,"limite":"frios","detalle":"tope de 15 personas nuevas por día"}'))
        self.assertFalse(tope_de_personas_nuevas('puente /api/enviar → 429 {"limite":"destinatario"}'))
        self.assertFalse(tope_de_personas_nuevas(None))


class SeguirQrCase(JuanCase):

    def setUp(self):
        super().setUp()
        # Horario de todo el día: las pruebas corren a cualquier hora (el horario se prueba aparte con su reloj).
        self.ajustes.write({'horario_inicio': 0.0, 'horario_fin': 23.99, 'qr_seguimiento_activo': True,
                            'qr_minutos_entre_primeros': 0, 'qr_primeros_por_dia': 10,
                            **{campo: True for campo in ('dia_domingo', 'dia_lunes', 'dia_martes', 'dia_miercoles',
                                                        'dia_jueves', 'dia_viernes', 'dia_sabado')}})
        if 'horario_fin_domingo' in self.ajustes._fields:
            self.ajustes.horario_fin_domingo = 0.0
        self.worker = self.configurar_worker()
        self.salud = patch.object(type(self.env['dcasa.juan.cliente']), 'salud', return_value=SALUD_QR)
        self.salud_simulada = self.salud.start()
        self.addCleanup(self.salud.stop)
        # La conversación del WhatsApp oficial, ya fuera de las 24 horas.
        hace_dos_dias = fields.Datetime.now() - timedelta(days=2)
        self.oficial = self.conversacion('Apártame la cama, vuelvo en 4 o 5 días', canal='whatsapp_cloud',
                                         id_externo=CELULAR, nombre='Zzmaria Perez', ts=hace_dos_dias)
        self.cliente = self.oficial.partner_id
        self.Conv = self.Conversacion.with_user(self.vendedora)

    def envios(self):
        return [c.kwargs['json'] for c in self.worker.call_args_list if c.args[1].endswith('/odoo/enviar')]

    def iniciar(self, texto='¡Hola María! Soy Ana de D\'CASA. ¿Seguimos con tu cama?', motivo='seguir_qr', **kw):
        kw.setdefault('origen', self.oficial)
        return self.Conv._dcasa_iniciar_en_qr(self.cliente, texto, motivo, **kw)


@tagged('post_install', '-at_install')
class TestEscribirPrimero(SeguirQrCase):

    def test_crea_la_conversacion_qr_con_su_ficha_y_el_mensaje_sale_por_el_qr(self):
        r = self.iniciar()
        conv = self.Conversacion.browse(r['conversacion_id'])
        self.assertEqual((conv.canal, conv.id_externo, conv.partner_id), ('whatsapp_qr', CELULAR, self.cliente))
        self.assertEqual(conv.dcasa_iniciada_por, 'equipo')
        self.assertEqual(conv.dcasa_viene_de_id, self.oficial)
        self.assertTrue(r['enviado'])
        envio = self.envios()[-1]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', CELULAR))
        self.assertNotIn('BAJA', envio['texto'], 'el primer mensaje ya no lleva la frase de baja')
        libro = self.env['dcasa.primer.contacto'].search([('partner_id', '=', self.cliente.id)])
        self.assertEqual(len(libro), 1)
        self.assertEqual((libro.motivo, libro.usuario_id, libro.celular), ('seguir_qr', self.vendedora, CELULAR))
        self.assertIn('Nos escribió por', libro.base_legal)
        # Queda dicho en los dos chats.
        self.assertTrue(self.oficial.mensaje_ids.filtered(lambda m: m.tipo == 'aviso' and 'seguimiento' in m.texto))
        self.assertTrue(conv.mensaje_ids.filtered(lambda m: m.tipo == 'aviso' and 'escribió primero' in m.texto))

    def test_la_ficha_es_la_del_cliente_aunque_otra_tenga_el_mismo_celular(self):
        # Datos viejos (de antes del candado de dcasa_contactos) pueden tener dos fichas con el mismo número.
        self.Partner.with_context(**{SIN_DUPLICADOS: True}).create(
            {'name': 'Zzempresa Con El Mismo Numero', 'phone': '+507 6111-2222'})
        r = self.iniciar()
        self.assertEqual(self.Conversacion.browse(r['conversacion_id']).partner_id, self.cliente)

    def test_juan_sabe_lo_que_se_hablo_por_el_oficial_unos_dias(self):
        r = self.iniciar(resumen='Quiere la cama Queen Roma; vuelve en 4 o 5 días.')
        conv = self.Conversacion.browse(r['conversacion_id'])
        self.assertEqual(conv._estado_para_worker()['contexto_previo'],
                         'Quiere la cama Queen Roma; vuelve en 4 o 5 días.')
        conv.sudo().write({'dcasa_contexto_hasta': fields.Datetime.now() - timedelta(minutes=1)})
        self.assertNotIn('contexto_previo', conv._estado_para_worker())

    def test_sin_resumen_usa_el_ultimo_mensaje_del_oficial(self):
        r = self.iniciar()
        conv = self.Conversacion.browse(r['conversacion_id'])
        self.assertIn('Apártame la cama', conv.dcasa_contexto_previo)

    def test_la_respuesta_del_cliente_entra_al_mismo_chat_y_ya_no_es_un_primer_mensaje(self):
        r = self.iniciar()
        conv = self.Conversacion.browse(r['conversacion_id'])
        mismo = self.conversacion('¡Hola! Sí, el sábado paso', canal='whatsapp_qr', id_externo=CELULAR,
                                  ts=fields.Datetime.now())
        self.assertEqual(mismo, conv)
        # Ahora ya nos escribió a este número: sin frase de BAJA, sin libro y sin el freno de «no repetir».
        self.iniciar('Perfecto, te espero.', motivo='manual')
        self.assertEqual(self.envios()[-1]['texto'], 'Perfecto, te espero.')
        self.assertEqual(self.env['dcasa.primer.contacto'].search_count([('partner_id', '=', self.cliente.id)]), 1)

    def test_baja_por_el_qr_lo_marca_no_contactar_y_ya_no_se_le_escribe(self):
        self.iniciar()
        self.conversacion('BAJA', canal='whatsapp_qr', id_externo=CELULAR, ts=fields.Datetime.now())
        self.assertTrue(self.cliente.dcasa_no_contactar)
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.iniciar('Hola otra vez', motivo='factura')


@tagged('post_install', '-at_install')
class TestFrenos(SeguirQrCase):

    def test_apagado_o_desconectado_no_sale_nada(self):
        self.ajustes.qr_seguimiento_activo = False
        with self.assertRaisesRegex(UserError, 'apagado'):
            self.iniciar()
        self.ajustes.qr_seguimiento_activo = True
        self.salud_simulada.return_value = SALUD_QR_CAIDO
        with self.assertRaisesRegex(UserError, 'no está conectado'):
            self.iniciar()
        self.assertFalse(self.envios())
        self.assertFalse(self.env['dcasa.primer.contacto'].search_count([]))

    def test_nunca_a_quien_pidio_que_no_le_escribamos(self):
        self.cliente.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.iniciar()
        self.assertFalse(self.envios())

    def test_sin_celular_valido(self):
        sin_celular = self.Partner.create({'name': 'Zzsin Celular'})
        with self.assertRaisesRegex(UserError, 'celular válido'):
            self.Conv._dcasa_iniciar_en_qr(sin_celular, 'Hola', 'manual')

    def test_si_no_contesto_no_se_le_vuelve_a_escribir_primero_pero_la_factura_si(self):
        self.iniciar()
        with self.assertRaisesRegex(UserError, 'no ha contestado'):
            self.iniciar('¿Pudiste verlo?')
        self.iniciar('Aquí tienes tu factura.', motivo='factura')
        self.assertEqual(len(self.envios()), 2)

    def test_con_cero_dias_sin_repetir_no_hay_espera_y_la_baja_sigue_ganando(self):
        """«Días sin volver a escribirle primero» = 0 es «sin espera» (pedido de la dueña, 2026-12-11)."""
        self.ajustes.qr_dias_sin_repetir = 0
        self.iniciar()
        self.iniciar('¿Pudiste verlo?')
        self.iniciar('Te dejo una foto y un enlace: https://dcasapty.com')
        self.assertEqual(len(self.envios()), 3)
        self.assertEqual(self.Conv._dcasa_motivo_para_no_escribir(self.cliente, 'seguir_qr', origen=self.oficial), '')
        self.cliente.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.iniciar('Una más')
        self.assertEqual(len(self.envios()), 3)
        self.cliente.dcasa_no_contactar = False
        self.ajustes.qr_dias_sin_repetir = 1   # con 1 día vuelve la espera
        with self.assertRaisesRegex(UserError, 'no ha contestado'):
            self.iniciar('Otra vez')

    def test_lo_que_no_cabe_en_el_dia_sale_programado_al_dia_siguiente(self):
        self.ajustes.qr_primeros_por_dia = 1
        self.iniciar()
        otro = self.conversacion('Hola', canal='whatsapp_cloud', id_externo='50762223333', nombre='Zzotro Cliente',
                                 ts=fields.Datetime.now() - timedelta(days=2))
        r = self.Conv._dcasa_iniciar_en_qr(otro.partner_id, 'Hola, soy Ana de D\'CASA.', 'seguir_qr', origen=otro)
        self.assertTrue(r.get('programado'))
        self.assertFalse(r['enviado'])
        self.assertGreater(fields.Datetime.from_string(r['programado_para'].replace('T', ' ')[:19]),
                           fields.Datetime.now())
        self.assertEqual(len(self.envios()), 1)

    def test_fuera_del_horario_queda_para_la_apertura(self):
        self.ajustes.write({'horario_inicio': 8.0, 'horario_fin': 17.0})
        ahora = datetime(2026, 12, 2, 3, 0)   # 10:00 p. m. del 1 de diciembre en Panamá
        cuando = self.Conversacion._dcasa_cuando_sale(self.ajustes, ahora)
        self.assertEqual(cuando, datetime(2026, 12, 2, 13, 0))   # 8:00 a. m. en Panamá

    def test_minutos_entre_un_primer_mensaje_y_otro(self):
        self.ajustes.qr_minutos_entre_primeros = 15
        self.iniciar()
        cuando = self.Conversacion._dcasa_cuando_sale(self.ajustes)
        self.assertIsNotNone(cuando)
        self.assertGreater(cuando, fields.Datetime.now() + timedelta(minutes=13))

    def test_el_libro_no_se_edita_ni_se_borra(self):
        self.iniciar()
        libro = self.env['dcasa.primer.contacto'].search([], limit=1)
        with self.assertRaises(UserError):
            libro.write({'texto': 'otro'})
        with self.assertRaises(UserError):
            libro.unlink()

    def test_el_tope_diario_del_puente_no_se_reintenta(self):
        self.worker.return_value = respuesta_http(
            {'ok': False, 'error': 'puente /api/enviar → 429 {"limite":"frios","detalle":"tope de 15 personas nuevas '
                                   'por día"}'}, estado=502)
        r = self.iniciar()
        mensaje = self.Mensaje.search([('conversacion_id', '=', r['conversacion_id']), ('tipo', '=', 'mensaje')],
                                      limit=1)
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertEqual(mensaje.error_envio, TEXTO_TOPE_QR[:200])

    def test_ajustes_con_limites(self):
        # De 0 (sin tope, docs/ZONA_DE_ATAQUE.md C4) a 1000; fuera de eso, no.
        for fuera in (-1, 1001):
            with self.subTest(fuera=fuera), self.assertRaises(ValidationError):
                self.ajustes.qr_primeros_por_dia = fuera
        for dentro in (0, 1, 15, 16, 1000):
            with self.subTest(dentro=dentro):
                self.ajustes.qr_primeros_por_dia = dentro
                self.assertEqual(self.ajustes.qr_primeros_por_dia, dentro)


@tagged('post_install', '-at_install')
class TestRevisionDelSeguimiento(SeguirQrCase):
    """Lo que encontró la auditoría del 2026-12-03."""

    def test_el_primer_mensaje_sale_tal_cual_aunque_hable_de_baja(self):
        texto = 'Hola María, la cama baja que te gustó sigue disponible. Respóndenos BAJA si no quieres más.'
        self.iniciar(texto)
        self.assertEqual(self.envios()[-1]['texto'], texto, 'sale tal cual: sin la frase «responde BAJA» agregada')

    def test_la_hora_programada_siempre_queda_al_menos_dos_minutos_adelante_y_en_minuto_exacto(self):
        self.ajustes.qr_minutos_entre_primeros = 10
        self.iniciar()
        primero = self.env['dcasa.primer.contacto'].search([], limit=1)
        # Faltan 90 segundos para que se cumplan los 10 minutos (más de 1 minuto: se programa), con segundos sueltos.
        ahora = primero.create_date + timedelta(minutes=8, seconds=30)
        cuando = self.Conversacion._dcasa_cuando_sale(self.ajustes, ahora)
        self.assertIsNotNone(cuando)
        self.assertEqual((cuando.second, cuando.microsecond), (0, 0))
        self.assertGreaterEqual(cuando, ahora + timedelta(minutes=2))

    def test_una_factura_por_el_qr_no_frena_el_seguimiento_de_sofia(self):
        self.iniciar('Aquí tienes tu factura.', motivo='factura')
        r = self.iniciar('¡Hola María! ¿Seguimos con tu cama?', motivo='seguir_qr')
        self.assertTrue(r['enviado'])

    def test_los_frenos_miran_el_mismo_numero_al_que_sale_el_mensaje(self):
        # La ficha dice un número; el cliente escribe desde otro (el del chat oficial).
        self.cliente.with_context(**{SIN_DUPLICADOS: True}).phone = '+507 6999-8888'
        self.conversacion('Hola, sí sigo interesada', canal='whatsapp_qr', id_externo=CELULAR,
                          ts=fields.Datetime.now())
        # Ya contestó por el QR en ESE número: no es un primer mensaje (sin libro ni frase de BAJA).
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(
            self.cliente, 'seguir_qr', origen=self.oficial), '')
        self.iniciar('Perfecto, te espero el sábado.', motivo='manual')
        self.assertEqual(self.envios()[-1]['id_externo'], CELULAR)
        self.assertNotIn('BAJA', self.envios()[-1]['texto'])
        self.assertFalse(self.env['dcasa.primer.contacto'].search_count([('partner_id', '=', self.cliente.id)]))

    def test_borrar_la_conversacion_no_borra_el_libro(self):
        r = self.iniciar()
        conv = self.Conversacion.browse(r['conversacion_id'])
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.cr.savepoint():
            conv.sudo().unlink()
        self.assertEqual(self.env['dcasa.primer.contacto'].search_count([('conversacion_id', '=', conv.id)]), 1)
