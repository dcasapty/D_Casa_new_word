"""El WhatsApp de seguimiento después de la auditoría de Sofía (2026-12-03, docs/SEGUIMIENTO_QR.md).

* Un primer mensaje PROGRAMADO vuelve a pasar los frenos a la hora de salir; quien pide que no le escriban se lleva por
  delante lo que tenía programado.
* «BAJA por favor», «Baja gracias», «BAJA 🙏» y «dame de baja» marcan «No contactar»; «Baja» como respuesta a «¿alta o
  baja?» no.
* El libro no cuenta un primer mensaje que no salió (falló o se canceló): ni para «ya le escribimos» ni para el tope.
* «No insistir» también por número; la salud del Worker se guarda un minuto; un primer mensaje a la vez.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from ..models import seguimiento_qr as Q
from ..models.mensaje import TEXTO_SIN_WHATSAPP, numero_sin_whatsapp
from .common import respuesta_http
from .test_seguir_qr import CELULAR, SALUD_QR_CAIDO, SeguirQrCase

OTRO = '50762223333'


class RevisionCase(SeguirQrCase):

    def setUp(self):
        super().setUp()
        self.Libro = self.env['dcasa.primer.contacto']

    def otro_cliente(self, celular=OTRO, nombre='Zzotro Cliente'):
        """Otro cliente del WhatsApp oficial, ya fuera de las 24 horas."""
        oficial = self.conversacion('Hola, ¿tienen camas?', canal='whatsapp_cloud', id_externo=celular, nombre=nombre,
                                    ts=fields.Datetime.now() - timedelta(days=2))
        return oficial.partner_id, oficial

    def programar(self, motivo='seguir_qr', **kw):
        """Deja un primer mensaje PROGRAMADO para ``self.cliente``: antes sale uno a otro cliente y hay 10 minutos
        entre uno y otro. Devuelve el mensaje programado."""
        self.ajustes.qr_minutos_entre_primeros = 10
        otro, oficial_otro = self.otro_cliente()
        self.Conv._dcasa_iniciar_en_qr(otro, "Hola, soy Ana de D'CASA.", 'seguir_qr', origen=oficial_otro)
        r = self.iniciar(motivo=motivo, **kw)
        self.assertTrue(r.get('programado'), 'el segundo espera sus 10 minutos')
        return self.Mensaje.browse(r['mensaje']['id'])

    def a_su_hora(self):
        """Corre el despacho de programados 45 minutos después. Devuelve los celulares a los que salió algo nuevo."""
        antes = len(self.envios())
        with freeze_time(fields.Datetime.now() + timedelta(minutes=45)):
            self.Mensaje._cron_enviar_programados()
        return [envio['id_externo'] for envio in self.envios()[antes:]]

    def asiento(self, partner=None):
        return self.Libro.search([('partner_id', '=', (partner or self.cliente).id)])


@tagged('post_install', '-at_install')
class TestProgramadoVuelveAPasarLosFrenos(RevisionCase):

    def test_si_nada_cambio_sale_y_el_mensaje_nuevo_se_lleva_el_asiento(self):
        programado = self.programar()
        self.assertEqual(programado.dcasa_primer_contacto_id, self.asiento())
        self.assertEqual(self.a_su_hora(), [CELULAR])
        salio = self.Mensaje.search([('dcasa_primer_contacto_id', '=', self.asiento().id)])
        self.assertEqual((len(salio), salio.estado_envio, salio.tipo), (1, 'enviado', 'mensaje'))
        self.assertTrue(self.asiento()._vigentes(), 'salió: cuenta en el libro')

    def test_si_pidio_que_no_le_escriban_no_sale_y_queda_como_nota(self):
        programado = self.programar()
        self.cliente.dcasa_no_contactar = True   # lo marcó alguien en su ficha
        self.assertEqual(self.a_su_hora(), [])
        self.assertEqual((programado.tipo, programado.direccion), ('nota', 'interna'))
        self.assertIn('pidió que no le escribamos', programado.texto)
        self.assertIn('¿Seguimos con tu cama?', programado.texto, 'el texto no se pierde')
        self.assertNotIn('cópialo y envíalo', programado.texto)
        self.assertFalse(self.asiento()._vigentes(), 'no salió: no cuenta')

    def test_si_volvio_a_escribir_por_el_oficial_no_sale(self):
        programado = self.programar()
        self.conversacion('Hola, ya volví', canal='whatsapp_cloud', id_externo=CELULAR, ts=fields.Datetime.now())
        self.assertEqual(self.a_su_hora(), [])
        self.assertEqual(programado.tipo, 'nota')
        self.assertIn('volvió a escribir por', programado.texto)

    def test_si_ya_escribio_por_el_numero_del_qr_no_sale(self):
        programado = self.programar()
        self.conversacion('Hola, ¿son ustedes?', canal='whatsapp_qr', id_externo=CELULAR, ts=fields.Datetime.now())
        self.assertEqual(self.a_su_hora(), [])
        self.assertIn('ya escribió por este número', programado.texto)

    def test_si_su_oportunidad_se_cerro_no_sale(self):
        lead, _nueva = self.oficial._oportunidad('Quiere la cama', interes='cama queen')
        programado = self.programar()
        lead.sudo().action_set_won()
        self.assertEqual(self.a_su_hora(), [])
        self.assertIn('su oportunidad ya se cerró', programado.texto)

    def test_la_factura_sale_aunque_haya_vuelto_a_escribir_pero_no_si_pidio_que_no(self):
        self.programar(motivo='factura')
        self.conversacion('Gracias', canal='whatsapp_cloud', id_externo=CELULAR, ts=fields.Datetime.now())
        self.assertEqual(self.a_su_hora(), [CELULAR], 'su factura se le manda igual')

    def test_el_que_se_cancela_avisa_por_telegram_a_quien_lo_programo(self):
        self.programar()
        self.cliente.dcasa_no_contactar = True
        avisos = []
        with patch.object(type(self.Conversacion), '_avisar_por_telegram',
                          lambda conv, texto, usuarios=None, **kw: avisos.append((usuarios, texto)) or 1):
            self.a_su_hora()
        (usuarios, texto), = avisos
        self.assertEqual(usuarios, self.vendedora)
        self.assertIn('no salió', texto)
        self.assertIn('pidió que no le escribamos', texto)


@tagged('post_install', '-at_install')
class TestNoContactarCancelaLoProgramado(RevisionCase):

    def test_al_pedir_que_no_le_escriban_se_cancela_su_primer_mensaje_programado(self):
        programado = self.programar()
        self.conversacion('Por favor no me escriban más', canal='whatsapp_cloud', id_externo=CELULAR,
                          ts=fields.Datetime.now())
        self.assertTrue(self.cliente.dcasa_no_contactar)
        self.assertEqual((programado.tipo, programado.estado_envio), ('nota', 'enviado'), 'en el acto, sin esperar')
        self.assertFalse(programado.programado_para)
        self.assertEqual(self.a_su_hora(), [])

    def test_tambien_lo_que_una_vendedora_le_programo_en_otro_chat(self):
        telegram = self.conversacion('Hola', canal='telegram', id_externo='tg-900', ts=fields.Datetime.now())
        telegram.sudo().partner_id = self.cliente
        manana = (fields.Datetime.now() + timedelta(hours=20)).replace(microsecond=0)
        r = self.Conv.enviar_respuesta(telegram.id, 'Mañana te confirmo la entrega.', programar_para=manana.isoformat())
        programado = self.Mensaje.browse(r['mensaje']['id'])
        self.assertEqual(programado.estado_envio, 'programado')
        self.conversacion('BAJA', canal='whatsapp_cloud', id_externo=CELULAR, ts=fields.Datetime.now())
        self.assertEqual(programado.tipo, 'nota')
        self.assertIn('pidió que no le escribamos', programado.texto)
        # El de otro cliente no se toca.
        otro, oficial_otro = self.otro_cliente()
        r = self.Conv.enviar_respuesta(oficial_otro.id, 'Hola otra vez', programar_para=manana.isoformat())
        self.conversacion('STOP', canal='whatsapp_cloud', id_externo=CELULAR, ts=fields.Datetime.now())
        self.assertEqual(self.Mensaje.browse(r['mensaje']['id']).estado_envio, 'programado')


@tagged('post_install', '-at_install')
class TestBajaConCortesias(RevisionCase):

    def test_las_formas_de_contestar_baja_al_primer_mensaje(self):
        for n, texto in enumerate(('BAJA por favor', 'Baja gracias', 'BAJA 🙏', '"BAJA"', 'Dame de baja',
                                   'Quiero darme de baja por favor')):
            with self.subTest(texto=texto):
                celular = f'5076333{n:04d}'
                partner, oficial = self.otro_cliente(celular, f'Zzbaja Numero{n}')
                self.Conv._dcasa_iniciar_en_qr(partner, "Hola, soy Ana de D'CASA.", 'seguir_qr', origen=oficial)
                self.conversacion(texto, canal='whatsapp_qr', id_externo=celular, ts=fields.Datetime.now())
                self.assertTrue(partner.dcasa_no_contactar)

    def test_baja_como_respuesta_a_alta_o_baja_no_es_pedir_la_baja(self):
        telegram = self.conversacion('Hola, busco una base de cama', canal='telegram', id_externo='tg-901',
                                     ts=fields.Datetime.now() - timedelta(minutes=10))
        self.Conv.enviar_respuesta(telegram.id, '¡Claro! ¿La quieres alta o baja?')
        for texto in ('Baja por favor', 'Baja'):
            with self.subTest(texto=texto):
                self.conversacion(texto, canal='telegram', id_externo='tg-901', ts=fields.Datetime.now())
                self.assertFalse(telegram.partner_id.dcasa_no_contactar, 'contestó la pregunta')
        # Dicho sin rodeos sí vale, aunque lo último que le escribimos hablara de la cama baja.
        self.conversacion('Ya no me escriban', canal='telegram', id_externo='tg-901', ts=fields.Datetime.now())
        self.assertTrue(telegram.partner_id.dcasa_no_contactar)

    def test_baja_sola_sigue_valiendo_si_no_se_le_pregunto_nada_con_esa_palabra(self):
        telegram = self.conversacion('Hola', canal='telegram', id_externo='tg-902',
                                     ts=fields.Datetime.now() - timedelta(minutes=10))
        self.Conv.enviar_respuesta(telegram.id, 'Hola, ¿en qué te ayudo?')
        self.conversacion('Baja, gracias', canal='telegram', id_externo='tg-902', ts=fields.Datetime.now())
        self.assertTrue(telegram.partner_id.dcasa_no_contactar)


@tagged('post_install', '-at_install')
class TestElLibroSoloCuentaLoQueSalio(RevisionCase):

    def fallar(self, estado=400):
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'ese número no tiene WhatsApp'}, estado=estado)

    def test_un_envio_fallido_no_frena_ni_gasta_el_tope_del_dia(self):
        self.ajustes.qr_primeros_por_dia = 1
        self.fallar()
        r = self.iniciar()
        self.assertFalse(r['enviado'])
        self.assertEqual(r['mensaje']['estado_envio'], 'fallido')
        asiento = self.asiento()
        self.assertEqual(len(asiento), 1, 'el intento queda en el libro, que no se toca')
        self.assertFalse(asiento._vigentes())
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(
            self.cliente, 'seguir_qr', origen=self.oficial), '', 'no salió: no es «ya le escribimos»')
        self.assertIsNone(self.Conversacion._dcasa_cuando_sale(self.ajustes), 'el tope de 1 sigue libre')
        # Se puede volver a intentar: otro asiento, y este sí cuenta.
        self.worker.return_value = respuesta_http({'ok': True, 'id_mensaje': 'wamid.worker.2'})
        self.assertTrue(self.iniciar()['enviado'])
        self.assertEqual(len(self.asiento()), 2)
        self.assertEqual(len(self.asiento()._vigentes()), 1)
        with self.assertRaisesRegex(UserError, 'no ha contestado'):
            self.iniciar('¿Pudiste verlo?')
        self.assertIsNotNone(self.Conversacion._dcasa_cuando_sale(self.ajustes), 'ahora sí: el día está lleno')

    def test_reintentar_el_fallido_y_que_salga_vuelve_a_contar(self):
        self.fallar()
        r = self.iniciar()
        mensaje = self.Mensaje.browse(r['mensaje']['id'])
        self.assertFalse(self.asiento()._vigentes())
        self.worker.return_value = respuesta_http({'ok': True, 'id_mensaje': 'wamid.worker.3'})
        mensaje.with_user(self.vendedora).action_reintentar()
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertTrue(self.asiento()._vigentes())
        with self.assertRaisesRegex(UserError, 'no ha contestado'):
            self.iniciar('¿Pudiste verlo?')

    def test_el_que_queda_por_enviar_si_cuenta_porque_va_a_salir(self):
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'el puente no contesta'}, estado=503)
        r = self.iniciar()
        self.assertEqual(r['mensaje']['estado_envio'], 'por_enviar')
        self.assertTrue(self.asiento()._vigentes())

    def test_un_programado_que_se_cancela_no_cuenta(self):
        programado = self.programar()
        self.assertTrue(self.asiento()._vigentes(), 'programado: va a salir')
        self.Conv.cancelar_programado(programado.id)
        self.assertFalse(self.asiento()._vigentes())
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(
            self.cliente, 'seguir_qr', origen=self.oficial), '')

    def test_un_numero_sin_whatsapp_queda_fallido_al_momento_y_no_cuenta(self):
        """El puente contesta 422 «sin_whatsapp» (Juan lo pasa en el texto del error): no se reintenta doce veces."""
        error = ('puente /api/enviar → 422 {"ok":false,"error":"Ese número no tiene WhatsApp: no se le escribió.",'
                 '"motivo":"sin_whatsapp"}')
        self.assertTrue(numero_sin_whatsapp(error))
        self.assertFalse(numero_sin_whatsapp('puente /api/enviar → 503 {"motivo":"sin_comprobar"}'))
        self.assertFalse(numero_sin_whatsapp('puente /api/enviar → 429 {"limite":"frios"}'))
        self.assertFalse(numero_sin_whatsapp(None))
        self.worker.return_value = respuesta_http({'ok': False, 'error': error}, estado=502)
        r = self.iniciar()
        mensaje = self.Mensaje.browse(r['mensaje']['id'])
        self.assertEqual((mensaje.estado_envio, mensaje.intentos), ('fallido', 1), 'sin reintentos')
        self.assertEqual(mensaje.error_envio, TEXTO_SIN_WHATSAPP)
        self.assertFalse(self.asiento()._vigentes())
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(
            self.cliente, 'seguir_qr', origen=self.oficial), '', 'no es «ya le escribimos»')

    def test_si_no_se_pudo_comprobar_el_numero_se_reintenta_como_siempre(self):
        self.worker.return_value = respuesta_http({'ok': False, 'error': (
            'puente /api/enviar → 503 {"ok":false,"error":"No se pudo comprobar si ese número tiene WhatsApp; se '
            'reintenta en un momento.","motivo":"sin_comprobar"}')}, estado=502)
        r = self.iniciar()
        self.assertEqual(r['mensaje']['estado_envio'], 'por_enviar')
        self.assertTrue(self.asiento()._vigentes(), 'va a salir')

    def test_si_el_worker_ya_habia_registrado_su_eco_el_eco_se_lleva_el_asiento(self):
        def con_eco(*_args, **kwargs):
            datos = kwargs['json']
            conv = self.Conversacion.sudo().search(
                [('canal', '=', datos['canal']), ('id_externo', '=', datos['id_externo'])])
            self.Mensaje.sudo().create({
                'conversacion_id': conv.id, 'id_mensaje': 'wamid.eco.1', 'direccion': 'saliente', 'autor': 'vendedora',
                'tipo': 'mensaje', 'texto': 'El mismo texto, como lo vio el canal', 'ts': fields.Datetime.now(),
                'estado_envio': 'enviado'})
            return respuesta_http({'ok': True, 'id_mensaje': 'wamid.eco.1'})
        self.worker.side_effect = con_eco
        r = self.iniciar()
        self.assertTrue(r['enviado'])
        eco = self.Mensaje.search([('conversacion_id', '=', r['conversacion_id']), ('tipo', '=', 'mensaje')])
        self.assertEqual((len(eco), eco.id_mensaje), (1, 'wamid.eco.1'))
        self.assertEqual(eco.dcasa_primer_contacto_id, self.asiento())
        self.assertTrue(self.asiento()._vigentes())

    def test_el_asiento_no_se_liga_a_un_mensaje_cualquiera_por_el_contexto(self):
        """El contexto lo manda quien quiera por RPC: solo vale el asiento de esa conversación y de esa persona."""
        r = self.iniciar()
        ajeno = self.asiento()
        telegram = self.conversacion('Hola', canal='telegram', id_externo='tg-903', ts=fields.Datetime.now())
        r2 = self.Conv.with_context(**{Q.CONTEXTO_PRIMER_CONTACTO: ajeno.id}).enviar_respuesta(telegram.id, 'Hola')
        self.assertFalse(self.Mensaje.browse(r2['mensaje']['id']).dcasa_primer_contacto_id)
        self.assertEqual(self.Mensaje.search([('dcasa_primer_contacto_id', '=', ajeno.id)]).conversacion_id.id,
                         r['conversacion_id'])


@tagged('post_install', '-at_install')
class TestMenoresDeLaAuditoria(RevisionCase):

    def test_no_insistir_tambien_por_numero_aunque_la_ficha_sea_otra(self):
        self.iniciar()
        empresa = self.Partner.create({'name': 'Zzhotel Las Brisas', 'is_company': True})
        freno = self.Conversacion._dcasa_motivo_para_no_escribir(empresa, 'seguir_qr', origen=self.oficial)
        self.assertIn('no ha contestado', freno, 'es el mismo número: ya se le escribió primero')
        with self.assertRaisesRegex(UserError, 'no ha contestado'):
            self.Conv._dcasa_iniciar_en_qr(empresa, 'Hola de nuevo', 'seguir_qr', origen=self.oficial)
        self.assertEqual(len(self.envios()), 1)

    def test_la_salud_del_worker_se_guarda_un_minuto(self):
        reloj = [1000.0]
        with patch.object(Q, 'SALUD_GUARDADA_EN_PRUEBAS', True), patch.dict(Q._salud_guardada, clear=True), \
                patch.object(Q.reloj, 'monotonic', lambda: reloj[0]):
            for _vez in range(3):
                self.assertEqual(self.Conversacion._dcasa_qr_disponible(), (True, ''))
            self.assertEqual(self.salud_simulada.call_count, 1, 'una sola pregunta al Worker')
            # Apagado en Ajustes: se sabe sin preguntar y sin esperar al minuto.
            self.ajustes.qr_seguimiento_activo = False
            self.assertFalse(self.Conversacion._dcasa_qr_disponible()[0])
            self.ajustes.qr_seguimiento_activo = True
            # Pasado el minuto se vuelve a preguntar (y se entera de que se cayó).
            self.salud_simulada.return_value = SALUD_QR_CAIDO
            reloj[0] += Q.SEGUNDOS_DE_SALUD + 1
            self.assertFalse(self.Conversacion._dcasa_qr_disponible()[0])
            self.assertEqual(self.salud_simulada.call_count, 2)

    def test_sin_guardar_cada_pregunta_llega_al_worker(self):
        """En las pruebas (y con ``SEGUNDOS_DE_SALUD = 0``) no se guarda nada: cada una simula su Worker."""
        self.Conversacion._dcasa_qr_disponible()
        self.salud_simulada.return_value = SALUD_QR_CAIDO
        self.assertFalse(self.Conversacion._dcasa_qr_disponible()[0])
        self.assertEqual(self.salud_simulada.call_count, 2)

    def test_un_primer_mensaje_a_la_vez_el_turno_se_toma_antes_de_calcular_la_hora(self):
        pasos = []
        Modelo = type(self.Conversacion)
        tomar, cuando = Modelo._dcasa_tomar_turno, Modelo._dcasa_cuando_sale
        with patch.object(Modelo, '_dcasa_tomar_turno',
                          lambda conv, ajustes: pasos.append('turno') or tomar(conv, ajustes)), \
                patch.object(Modelo, '_dcasa_cuando_sale',
                             lambda conv, *a, **kw: pasos.append('hora') or cuando(conv, *a, **kw)):
            self.iniciar()
            self.assertEqual(pasos, ['turno', 'hora'])
            # Cuando ya contestó por ese número no es un primer mensaje: ni turno ni libro.
            self.conversacion('Hola, sí', canal='whatsapp_qr', id_externo=CELULAR, ts=fields.Datetime.now())
            self.iniciar('Perfecto, te espero.', motivo='manual')
            self.assertEqual(pasos, ['turno', 'hora'])
