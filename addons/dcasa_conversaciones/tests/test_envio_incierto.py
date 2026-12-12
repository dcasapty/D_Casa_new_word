"""Un mensaje por el QR cuyo envío terminó sin una respuesta clara del Worker (2026-12-11, tres casos reales): pudo
haber salido aunque la pantalla dijera «error» o «por enviar». Ahora se marca ``envio_incierto``, la pantalla y las
herramientas de los agentes lo dicen, y se pone al día cuando llega la confirmación (el reintento con la misma llave, o
el cliente que contesta el primer mensaje)."""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models.mensaje import HTTP_QUE_NO_SALIO, MAX_INTENTOS
from .common import respuesta_http
from .test_bandeja import BandejaCase
from .test_seguir_qr import SALUD_QR


class EnvioCase(BandejaCase):

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()

    def escribir(self, texto='Hola Karen, soy Marta. Sí tenemos queen.'):
        conv = self.conv.with_user(self.vendedora)
        conv.write({'borrador': texto})
        return conv.action_enviar()

    def mensaje_de_odoo(self):
        """El último mensaje que una vendedora escribió en Odoo."""
        return self.conv.mensaje_ids.filtered(lambda m: m.origen == 'odoo' and m.tipo == 'mensaje').sorted('id')[-1:]


@tagged('post_install', '-at_install')
class TestEnvioIncierto(EnvioCase):

    def mensaje(self, texto='No se sabe si salió'):
        self.escribir(texto)
        return self.mensaje_de_odoo()

    # ------------------------------------------------------------------
    # Cuándo hay duda y cuándo no
    # ------------------------------------------------------------------

    def test_si_el_worker_no_contesta_queda_por_enviar_y_dudoso(self):
        self.worker_caido()
        mensaje = self.mensaje()
        self.assertEqual(mensaje.estado_envio, 'por_enviar')
        self.assertTrue(mensaje.envio_incierto)

    def test_un_5xx_o_un_tiempo_agotado_deja_la_duda(self):
        for respuesta in (respuesta_http({'ok': False, 'error': 'puente /api/enviar → 503'}, 502),
                          respuesta_http({'ok': False, 'error': 'boom'}, 500)):
            with self.subTest(estado=respuesta.status_code):
                self.worker.side_effect = None
                self.worker.return_value = respuesta
                mensaje = self.mensaje(f'Prueba {respuesta.status_code}')
                self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('por_enviar', True))

    def test_si_el_worker_dice_con_claridad_que_no_salio_no_hay_duda(self):
        for codigo in HTTP_QUE_NO_SALIO:
            with self.subTest(codigo=codigo):
                self.worker.side_effect = None
                self.worker.return_value = respuesta_http({'ok': False, 'error': 'rechazado'}, codigo)
                mensaje = self.mensaje(f'Claro {codigo}')
                self.assertFalse(mensaje.envio_incierto)

    def test_el_tope_de_personas_nuevas_y_el_numero_sin_whatsapp_no_dejan_duda(self):
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'puente /api/enviar → 429 {"limite":"frios"}'},
                                                  502)
        mensaje = self.mensaje('Tope')
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('fallido', False))

    def test_sin_worker_configurado_no_se_intento_nada_y_no_se_marca_duda(self):
        with patch.dict('os.environ', {'JUAN_URL': '', 'JUAN_WORKER_TOKEN': ''}):
            mensaje = self.mensaje('Antes de configurar')
        self.assertFalse(mensaje.envio_incierto)

    # ------------------------------------------------------------------
    # Se pone al día cuando llega la confirmación
    # ------------------------------------------------------------------

    def test_el_reintento_que_confirma_apaga_la_duda(self):
        self.worker_caido()
        mensaje = self.mensaje()
        self.envejecer(mensaje)
        self.worker_ok('wamid.confirmado.1')
        self.Mensaje._cron_reintentar_envios()
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto, mensaje.error_envio),
                         ('enviado', False, False))

    def test_agotados_los_intentos_queda_fallido_pero_dice_que_no_se_sabe_si_salio(self):
        self.worker_caido()
        mensaje = self.mensaje()
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().intentos = MAX_INTENTOS - 1
        self.envejecer(mensaje)
        self.Mensaje._cron_reintentar_envios()
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('fallido', True))
        self.assertIn('No se pudo confirmar si salió', mensaje.conversacion_id.chat_html)
        self.assertIn('antes de repetirlo', mensaje.conversacion_id.chat_html)

    def test_el_boton_reintentar_usa_la_misma_llave_y_lo_deja_enviado(self):
        self.worker_caido()
        mensaje = self.mensaje()
        llave = mensaje.id_mensaje
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().write({'estado_envio': 'fallido'})
        self.worker_ok('wamid.confirmado.2')
        mensaje.with_user(self.vendedora).action_reintentar()
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('enviado', False))
        self.assertEqual(self.llamadas('/odoo/enviar')[-1].kwargs['json']['id_envio'], llave)

    def test_el_eco_del_worker_que_adopta_el_mensaje_apaga_la_duda(self):
        self.worker_caido()
        mensaje = self.mensaje('Eco que llega')
        self.Conversacion._registrar_mensaje(self.datos('Eco que llega', autor='vendedora', ts=fields.Datetime.now()))
        mensaje.invalidate_recordset()
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('enviado', False))

    # ------------------------------------------------------------------
    # Cómo se ve
    # ------------------------------------------------------------------

    def test_la_pantalla_dice_que_no_se_sabe_si_salio(self):
        self.worker_caido()
        mensaje = self.mensaje()
        dato = mensaje._como_dict()
        self.assertTrue(dato['envio_incierto'])
        self.assertIn('No se sabe si ya salió', mensaje.conversacion_id.chat_html)
        self.assertIn('se reintenta solo', mensaje.conversacion_id.chat_html)

    def test_un_mensaje_enviado_o_con_fallo_claro_no_dice_dudoso(self):
        self.worker_ok()
        enviado = self.mensaje('Salió bien')
        self.assertFalse(enviado._como_dict()['envio_incierto'])
        self.worker.side_effect = None
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'canal sin sesión'}, 422)
        claro = self.mensaje('Rechazado claro')
        self.assertEqual(claro.estado_envio, 'fallido')
        self.assertFalse(claro._como_dict()['envio_incierto'])
        self.assertIn('No se pudo enviar: canal sin sesión', claro.conversacion_id.chat_html)
        self.assertNotIn('No se pudo confirmar', claro.conversacion_id.chat_html)

    def test_el_texto_de_cada_estado(self):
        self.worker_caido()
        mensaje = self.mensaje()
        self.assertEqual(mensaje._texto_de_envio(),
                         'Por enviar: se reintenta solo. No se sabe si ya salió; se confirma al reintentar')
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().envio_incierto = False
        self.assertEqual(mensaje._texto_de_envio(), 'Por enviar: se reintenta solo')
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().write({'estado_envio': 'enviado'})
        self.assertEqual(mensaje._texto_de_envio(), '')


@tagged('post_install', '-at_install')
class TestEstadoParaLosAgentes(EnvioCase):
    """Las herramientas de lectura (``ver_conversacion``, ``ver_caso``) no decían si un mensaje salió: ahora cada
    mensaje nuestro trae su estado de envío."""

    def setUp(self):
        super().setUp()
        self.Herramientas = self.env['brian.herramientas']

    def fila(self, mensaje):
        return self.Herramientas._b_fila_de_mensaje(mensaje, self.ajustes.horario())

    def test_un_mensaje_que_salio_dice_enviado(self):
        self.worker_ok()
        self.escribir('Salió')
        fila = self.fila(self.mensaje_de_odoo())
        self.assertEqual(fila['envio'], 'enviado')
        self.assertNotIn('envio_nota', fila)
        self.assertNotIn('envio_incierto', fila)

    def test_por_enviar_dudoso_dice_que_no_se_sabe_y_que_no_lo_repita(self):
        self.worker_caido()
        self.escribir('Duda')
        fila = self.fila(self.mensaje_de_odoo())
        self.assertEqual((fila['envio'], fila['envio_incierto']), ('por_enviar', True))
        self.assertIn('No se sabe si ya salió', fila['envio_nota'])
        self.assertIn('No lo mandes otra vez', fila['envio_nota'])

    def test_fallido_dudoso_dice_que_puede_que_el_cliente_ya_lo_tenga(self):
        self.worker_caido()
        self.escribir('Duda larga')
        mensaje = self.mensaje_de_odoo()
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().write({'estado_envio': 'fallido'})
        fila = self.fila(mensaje)
        self.assertEqual((fila['envio'], fila['envio_incierto']), ('fallido', True))
        self.assertIn('puede que el cliente ya lo tenga', fila['envio_nota'])
        self.assertIn('avisar a una persona del equipo', fila['envio_nota'])

    def test_fallido_claro_dice_por_que_no_salio(self):
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'canal sin sesión'}, 422)
        self.escribir('Claro')
        fila = self.fila(self.mensaje_de_odoo())
        self.assertEqual(fila['envio'], 'fallido')
        self.assertNotIn('envio_incierto', fila)
        self.assertTrue(fila['envio_nota'].startswith('No salió: canal sin sesión'), fila['envio_nota'])

    def test_lo_que_dice_el_cliente_no_lleva_estado_de_envio(self):
        mensaje = self.conv.mensaje_ids.filtered(lambda m: m.direccion == 'entrante')[:1] or \
            self.registrar('Hola')[1]
        self.assertNotIn('envio', self.fila(mensaje))


@tagged('post_install', '-at_install')
class TestPrimerMensajeContestado(EnvioCase):
    """Si el cliente contesta POR PRIMERA VEZ una conversación que empezamos nosotros, el primer mensaje que no se sabía
    si había salido, sí salió."""

    def setUp(self):
        super().setUp()
        self.oficial = self.conversacion('Apártame la cama', canal='whatsapp_cloud', id_externo='50761112222',
                                         nombre='Zzcliente Conciliar', ts=fields.Datetime.now() - timedelta(days=2))
        self.ajustes.write({'qr_seguimiento_activo': True, 'qr_minutos_entre_primeros': 0, 'horario_inicio': 0.0,
                            'horario_fin': 23.99, 'qr_primeros_por_dia': 10,
                            **{c: True for c in ('dia_domingo', 'dia_lunes', 'dia_martes', 'dia_miercoles',
                                                 'dia_jueves', 'dia_viernes', 'dia_sabado')}})
        if 'horario_fin_domingo' in self.ajustes._fields:
            self.ajustes.horario_fin_domingo = 0.0   # (como SeguirQrCase: el domingo también sale al momento)
        parche = patch.object(type(self.env['dcasa.juan.cliente']), 'salud', return_value=SALUD_QR)
        parche.start()
        self.addCleanup(parche.stop)

    def primer_mensaje_dudoso(self):
        self.worker_caido()
        resultado = self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(
            self.oficial.partner_id, 'Hola, soy Ana de D\'CASA. ¿Seguimos?', 'seguir_qr', origen=self.oficial)
        mensaje = self.Mensaje.browse(resultado['mensaje']['id'])
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('por_enviar', True))
        return self.Conversacion.browse(resultado['conversacion_id']), mensaje

    def responder(self, conv, texto='Sí, ¿cuánto cuesta?', minutos=5):
        cuando = fields.Datetime.now() + timedelta(minutes=minutos)
        return self.Conversacion._registrar_mensaje(self.datos(
            texto, canal='whatsapp_qr', id_externo=conv.id_externo, ts=cuando))

    def test_la_primera_respuesta_confirma_el_primer_mensaje_dudoso(self):
        conv, mensaje = self.primer_mensaje_dudoso()
        self.responder(conv)
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto, mensaje.error_envio),
                         ('enviado', False, False))
        avisos = [m.texto for m in conv.mensaje_ids if m.tipo == 'aviso']
        self.assertTrue(any('sí le llegó' in texto for texto in avisos), avisos)

    def test_tambien_si_ya_se_habia_rendido_y_estaba_fallido(self):
        conv, mensaje = self.primer_mensaje_dudoso()
        mensaje.with_context(dcasa_mensaje_sistema=True).sudo().write({'estado_envio': 'fallido'})
        self.responder(conv)
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('enviado', False))
        self.assertEqual(self.env['dcasa.primer.contacto']._enviados_del_dia(), 1, 'y ya cuenta como enviado hoy')

    def test_una_segunda_respuesta_no_cambia_nada(self):
        conv, mensaje = self.primer_mensaje_dudoso()
        self.responder(conv, minutos=5)
        otro = conv._crear_mensaje_de_odoo('Otro que no se sabe', usuario=self.vendedora)
        self.worker_caido()
        otro._enviar()
        self.assertTrue(otro.envio_incierto)
        self.responder(conv, 'Y otra cosa', minutos=9)
        self.assertEqual((otro.estado_envio, otro.envio_incierto), ('por_enviar', True),
                         'que conteste no prueba que ESTE mensaje haya llegado: solo el primero se concilia')

    def test_un_mensaje_claramente_fallido_no_se_toca(self):
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'puente /api/enviar → 422 sin_whatsapp'}, 502)
        resultado = self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(
            self.oficial.partner_id, 'Hola, soy Ana de D\'CASA.', 'seguir_qr', origen=self.oficial)
        mensaje = self.Mensaje.browse(resultado['mensaje']['id'])
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('fallido', False))
        self.responder(self.Conversacion.browse(resultado['conversacion_id']))
        self.assertEqual(mensaje.estado_envio, 'fallido', 'el Worker dijo con claridad que no salió')

    def test_una_conversacion_que_empezo_el_cliente_no_se_concilia(self):
        conv = self.conversacion('Hola, ¿tienen camas?', canal='whatsapp_qr', id_externo='50761119999',
                                 nombre='Zzcliente Escribio Primero')
        mensaje = conv._crear_mensaje_de_odoo('Te ayudo', usuario=self.vendedora)
        self.worker_caido()
        mensaje._enviar()
        self.assertTrue(mensaje.envio_incierto)
        self.responder(conv)
        self.assertEqual((mensaje.estado_envio, mensaje.envio_incierto), ('por_enviar', True))


@tagged('post_install', '-at_install')
class TestConfirmarPronto(EnvioCase):
    """Un envío dudoso se vuelve a preguntar a los 2 minutos y medio (no hasta 7)."""

    def disparos(self):
        cron = self.env.ref('dcasa_conversaciones.ir_cron_mantenimiento')
        return self.env['ir.cron.trigger'].sudo().search([('cron_id', '=', cron.id)])

    def test_un_envio_dudoso_adelanta_el_reintento(self):
        antes = self.disparos()
        self.worker_caido()
        self.escribir('Duda 1')
        nuevos = self.disparos() - antes
        self.assertEqual(len(nuevos), 1)
        espera = nuevos.call_at - fields.Datetime.now()
        self.assertGreater(espera, timedelta(minutes=2), 'el reintento exige 2 minutos de edad: no antes')
        self.assertLess(espera, timedelta(minutes=3))

    def test_varios_dudosos_juntos_piden_un_solo_aviso_al_cron(self):
        antes = self.disparos()
        self.worker_caido()
        for n in range(4):
            self.escribir(f'Duda {n}')
        self.assertEqual(len(self.disparos() - antes), 1)

    def test_un_envio_que_salio_o_con_fallo_claro_no_pide_nada(self):
        antes = self.disparos()
        self.worker_ok()
        self.escribir('Salió')
        self.worker.side_effect = None
        self.worker.return_value = respuesta_http({'ok': False, 'error': 'canal sin sesión'}, 422)
        self.escribir('Rechazado')
        self.assertEqual(self.disparos(), antes)

    def test_si_adelantar_el_reintento_falla_el_envio_no_se_entera(self):
        self.worker_caido()
        with patch.object(type(self.env['ir.cron']), '_trigger', side_effect=RuntimeError('boom')), \
                mute_logger('odoo.addons.dcasa_conversaciones.models.mensaje'):
            self.escribir('Duda y cron roto')
        self.assertEqual(self.mensaje_de_odoo().estado_envio, 'por_enviar')
