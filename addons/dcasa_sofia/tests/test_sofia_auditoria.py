"""Lo que arregló la auditoría de Sofía del 2026-12-03 (docs/SOFIA.md, «Sin insistir» y «Si algo falla»).

* Sin insistir: tope de mensajes sin respuesta, nada encima del seguimiento automático de Juan, lo aprobado hoy vuelve
  mañana.
* Textos seguros: lo que le interesó nunca es un texto interno ni un precio; las plantillas no aceptan claves mal
  escritas y un mensaje con llaves no se envía.
* Lo de UN registro no tumba la revisión, y Gerencia se entera si Sofía no revisó (el latido).
* El WhatsApp de seguimiento: un envío que no salió no cuenta, «Crear tarea» no lo esconde un mes, al aprobar se revisa
  la cotización o el apartado del texto, las 24 horas de verdad, el cliente de otra vendedora y «No contactar».
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged

from ..models import reglas as R
from ..models.motor import RevisionEnCurso
from .test_sofia import AHORA, SofiaCase
from .test_sofia_qr import SALUD_QR, SALUD_QR_CAIDO, SofiaQrCase


class Ayudas:
    """Lo común de las clases de este archivo."""

    def revisar(self):
        return self.Sofia.sudo()._analizar('boton')

    def de(self, partner):
        """Las propuestas pendientes de ese cliente, sin las de repartir (que son de la oportunidad)."""
        return self.propuestas(partner_id=partner.id).filtered(lambda p: not p.solo_gerencia)

    def escrito(self, conv, horas, autor='vendedora', estado='enviado'):
        """Un mensaje del equipo (o de Juan) en ese chat, hace ``horas``."""
        return self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': f'aud.{conv.id}.{horas}.{autor}', 'direccion': 'saliente',
            'autor': autor, 'tipo': 'mensaje', 'texto': 'Hola, ¿seguimos?', 'estado_envio': estado,
            'ts': fields.Datetime.now() - timedelta(hours=horas),
            'usuario_id': self.vendedora.id if autor == 'vendedora' else False})

    def telegram(self, *usuarios):
        """Vincula el Telegram de esas personas y devuelve la lista donde caen los avisos ``(chat, texto)``."""
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': str(n) * 3})
        enviados = []
        parche = patch.object(type(Enlace), '_enviar', lambda _enlace, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados


# ----------------------------------------------------------------------------------------------------------------------
# Sin insistir
# ----------------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSinInsistir(Ayudas, SofiaCase):

    def silencioso(self, nombre, telefono, **valores):
        """Un tibio por WhatsApp QR (canal sin ventana de 24 horas) que escribió hace 100 horas y no volvió."""
        valores.setdefault('temperatura', CRM.TIBIO)
        return self.cliente(nombre, telefono, vendedora=self.vendedora, correo=f'{telefono[-4:]}@example.com',
                            horas_sin_escribir=100, **valores)

    def test_despues_de_dos_mensajes_sin_respuesta_solo_propone_llamarlo_y_dice_por_que(self):
        partner, conv, _lead = self.silencioso('Marta Silencio', '+507 6000-4001')
        self.escrito(conv, 76)   # al día siguiente de su último mensaje
        self.revisar()
        self.assertEqual(self.de(partner).tipo, 'escribir', 'una vez: todavía se le puede escribir')
        self.escrito(conv, 50)   # y otro día más
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual(propuesta.tipo, 'llamar')
        self.assertIn('Ya se le escribió 2 veces después de su último mensaje y no ha contestado', propuesta.motivo)
        self.assertIn('insistir', propuesta.motivo)
        self.assertNotIn('ya pasaron 24 horas', propuesta.motivo, 'aquí no es por la ventana de Meta')
        self.assertEqual(self.Sofia.with_user(self.vendedora).panel()['propuestas'][0]['acciones'], ['tarea'])

    def test_contestarle_el_mismo_dia_y_varios_mensajes_de_una_sentada_no_cuentan_de_mas(self):
        partner, conv, _lead = self.silencioso('Rita Sentada', '+507 6000-4002')
        self.escrito(conv, 98)   # le contestó el mismo día que escribió: eso es contestarle
        self.escrito(conv, 52)
        self.escrito(conv, 51)   # la misma sentada
        self.escrito(conv, 28, estado='fallido')   # no salió: no cuenta
        self.revisar()
        self.assertEqual(self.de(partner).tipo, 'escribir')

    def test_los_seguimientos_automaticos_de_juan_tambien_cuentan(self):
        partner, conv, _lead = self.silencioso('Luis De Juan', '+507 6000-4003')
        conv.write({'seguimientos_enviados': 1, 'ultimo_seguimiento_en': fields.Datetime.now() - timedelta(hours=90)})
        self.escrito(conv, 50)
        otro, conv2, _lead2 = self.silencioso('Ana Saltados', '+507 6000-4004')
        conv2.write({'seguimientos_enviados': 2})   # se saltaron por atraso: nunca salieron
        self.revisar()
        self.assertEqual(self.de(partner).tipo, 'llamar', '1 de Juan + 1 día del equipo')
        self.assertEqual(self.de(otro).tipo, 'escribir')

    def test_el_tope_es_el_maximo_de_seguimientos_de_los_ajustes_de_juan(self):
        partner, conv, _lead = self.silencioso('Tope Uno', '+507 6000-4005')
        self.escrito(conv, 50)
        self.ajustes.seguimiento_maximo = 1
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual(propuesta.tipo, 'llamar')
        self.assertIn('Ya se le escribió una vez', propuesta.motivo)
        # Con los seguimientos automáticos apagados (0) vale el de fábrica, no «nunca se le escribe».
        self.ajustes.seguimiento_maximo = 0
        self.assertEqual(self.Sofia._tope_sin_respuesta(self.ajustes), 2)
        self.revisar()
        self.assertEqual(self.de(partner).tipo, 'escribir')

    def test_con_el_tope_tampoco_se_le_piden_los_datos_aparte(self):
        partner, conv, _lead = self.cliente('🌻', '+507 6000-4006', vendedora=self.vendedora, horas_sin_escribir=100)
        for horas in (76, 50, 2):   # la última, hoy: hoy ya no toca escribirle
            self.escrito(conv, horas)
        self.revisar()
        self.assertFalse(self.de(partner), 'ni otro mensaje para pedirle sus datos, ni una llamada que hoy no toca')

    def test_al_aprobar_se_revisa_el_tope_otra_vez(self):
        partner, conv, _lead = self.silencioso('Tope Despues', '+507 6000-4007')
        self.escrito(conv, 76)
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual(propuesta.tipo, 'escribir')
        self.escrito(conv, 30)   # entre la revisión y el clic se enteró de otro mensaje de ayer
        resultado = self.Sofia.with_user(self.vendedora).aplicar(propuesta.id, 'enviar', texto='Hola')
        self.assertTrue(resultado['ya_no_hace_falta'])
        self.assertIn('Mejor llámalo', resultado['resultado'])
        self.assertEqual(propuesta.estado, 'vencida')

    def test_si_juan_le_mando_su_seguimiento_hace_menos_de_un_dia_no_se_propone_nada(self):
        ahora = fields.Datetime.now()
        recien, conv1, _l1 = self.cliente('Juan Recien', '+507 6000-4011', vendedora=self.vendedora,
                                          correo='recien@example.com', horas_sin_escribir=18)
        conv1.write({'seguimientos_enviados': 1, 'ultimo_seguimiento_en': ahora - timedelta(minutes=30)})
        ayer, conv2, _l2 = self.cliente('Juan Ayer', '+507 6000-4012', vendedora=self.vendedora,
                                        correo='ayer@example.com', horas_sin_escribir=40)
        conv2.write({'seguimientos_enviados': 1, 'ultimo_seguimiento_en': ahora - timedelta(hours=25)})
        vence, conv3, lead3 = self.cliente('Juan Vence', '+507 6000-4013', vendedora=self.vendedora,
                                           correo='vence@example.com', horas_sin_escribir=18)
        conv3.write({'seguimientos_enviados': 1, 'ultimo_seguimiento_en': ahora - timedelta(hours=2)})
        self.env['sale.order'].create({
            'partner_id': vence.id, 'opportunity_id': lead3.id, 'validity_date': self.env['dcasa.reparto']._hoy(),
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})]})
        self.revisar()
        self.assertFalse(self.de(recien), 'hace media hora: que le conteste a Juan')
        self.assertFalse(self.de(vence), 'ni el recordatorio de su cotización')
        propuesta = self.de(ayer)
        self.assertEqual(propuesta.tipo, 'escribir', 'pasado un día, sí')
        # Y al aprobar se mira otra vez: mientras tanto Juan le mandó el segundo.
        conv2.ultimo_seguimiento_en = ahora - timedelta(hours=1)
        resultado = self.Sofia.with_user(self.vendedora).aplicar(propuesta.id, 'enviar', texto='Hola')
        self.assertTrue(resultado['ya_no_hace_falta'])
        self.assertIn('Juan le mandó su seguimiento automático', resultado['resultado'])

    def test_lo_aprobado_hoy_no_vuelve_hoy_pero_si_en_la_revision_de_manana(self):
        partner, _conv, lead = self.silencioso('Tarde Aprobada', '+507 6000-4014')
        with freeze_time('2026-11-05 21:00:00'):   # 4:00 p. m.
            self.revisar()
            self.Sofia.with_user(self.vendedora).aplicar(self.de(partner).id, 'tarea', texto='Hola')
        with freeze_time('2026-11-05 22:30:00'):   # el mismo día
            self.revisar()
            self.assertFalse(self.de(partner))
        with freeze_time('2026-11-06 13:30:00'):   # 8:30 a. m. del día siguiente (16 horas y media después)
            self.revisar()
            self.assertEqual(self.de(partner).tipo, 'escribir', 'antes eran 20 horas y se saltaba la mañana')
        self.assertEqual(len(lead.activity_ids), 1)


# ----------------------------------------------------------------------------------------------------------------------
# Textos seguros
# ----------------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestTextosSeguros(Ayudas, SofiaCase):

    def test_el_nombre_que_el_sistema_le_pone_a_la_oportunidad_no_se_le_dice_al_cliente(self):
        """Las oportunidades que crea una vendedora con el botón se llaman «Creada por … desde …»."""
        ahora = fields.Datetime.now()
        pantalla = self.conversacion('Hola, ¿tienen sofás?', canal='telegram', id_externo='tg-4101',
                                     ts=ahora - timedelta(hours=5))
        self.Conversacion.with_user(self.vendedora).nueva_oportunidad(pantalla.id)
        bandeja = self.conversacion('Hola, busco una cama', canal='telegram', id_externo='tg-4102',
                                    ts=ahora - timedelta(hours=5))
        bandeja.with_user(self.vendedora).action_crear_oportunidad()
        for conv in (pantalla, bandeja):
            self.assertIn('Creada por', conv.oportunidad_id.name)
            conv.oportunidad_id.with_context(dcasa_auto=True).write(
                {'dcasa_temperatura': CRM.CALIENTE, 'user_id': self.vendedora.id})
            conv.sudo().seguimiento_proximo = False
        self.revisar()
        for conv in (pantalla, bandeja):
            with self.subTest(oportunidad=conv.oportunidad_id.name):
                propuesta = self.propuestas(lead_id=conv.oportunidad_id.id, tipo='escribir')
                texto = self.Sofia._texto(propuesta, self.vendedora)
                self.assertIn('nuestros muebles', texto)
                self.assertNotIn('Creada', texto)
                self.assertNotIn('..', texto)

    def test_ni_un_numero_que_parece_precio_ni_la_lista_de_una_cotizacion(self):
        casos = {'sofá 3 puestos de 599': False, 'juego de sala en 1,200': False, 'Consulta': False,
                 '1 × [COL-001] Colchón Queen, 2 × Almohada': False, 'S00012': False,
                 'El cliente pregunta por un juego de comedor y quiere saber si hay entrega a Arraiján hoy': False,
                 'juego de comedor de 6 sillas': True, 'sofá 3 puestos': True}
        for n, (interes, se_usa) in enumerate(casos.items()):
            with self.subTest(interes=interes):
                _p, _c, lead = self.cliente(f'Rosa Caso{chr(65 + n)}', f'+507 6000-41{n + 10}',
                                            vendedora=self.vendedora, correo=f'caso{n}@example.com', interes=interes)
                self.revisar()
                texto = self.Sofia._texto(self.propuestas(lead_id=lead.id, tipo='escribir'), self.vendedora)
                self.assertEqual(interes in texto, se_usa, texto)
                self.assertEqual('nuestros muebles' in texto, not se_usa, texto)

    def test_las_plantillas_no_aceptan_claves_mal_escritas_ni_las_que_ahi_salen_vacias(self):
        plantilla = self.env.ref('dcasa_sofia.plantilla_seguimiento_interes').with_user(self.gerente)
        for texto in ('¡Hola {Nombre}! Soy {vendedora}.', 'Hola { nombre }, soy {vendedora}.',
                      'Hola {nombre}, tu cotización {cotización} sigue.', 'Hola {nombre, soy {vendedora}.',
                      'Hola {nombre}} soy {vendedora}.',
                      'Hola {nombre}, vale hasta el {vence}.',          # aquí no hay cotización: saldría vacío
                      'Hola {nombre}, ¿me regalas {que_falta}?',        # ni datos que pedir
                      'Hola {nombre}, tu apartado {apartado} te espera.'):
            with self.subTest(texto=texto), self.assertRaises(ValidationError):
                plantilla.texto = texto
        plantilla.texto = 'Hola {nombre}, soy {vendedora}. ¿Seguimos con {interes}?'
        # Cada mensaje acepta las suyas.
        self.env.ref('dcasa_sofia.plantilla_cotizacion_por_vencer').with_user(self.gerente).texto = \
            'Hola {nombre}: tu cotización {cotizacion} vale hasta el {vence}.'
        self.env.ref('dcasa_sofia.plantilla_seguir_qr_apartado').with_user(self.gerente).texto = \
            'Hola {nombre}, soy {vendedora}. Tu apartado {apartado} te lo guardamos hasta el {vence}.'

    def test_un_mensaje_con_llaves_sin_llenar_no_se_envia(self):
        partner, _conv, lead = self.cliente('Llaves Sueltas', '+507 6000-4130', vendedora=self.vendedora,
                                            correo='llaves@example.com')
        worker = self.configurar_worker()
        self.revisar()
        propuesta = self.de(partner)
        Sofia = self.Sofia.with_user(self.vendedora)
        for accion in ('enviar', 'chat'):
            with self.subTest(accion=accion), self.assertRaisesRegex(UserError, 'llaves'):
                Sofia.aplicar(propuesta.id, accion, texto='¡Hola {Nombre}! ¿Seguimos?')
        self.assertEqual(propuesta.estado, 'pendiente')
        self.assertFalse([c for c in worker.call_args_list if c.args[1].endswith('/odoo/enviar')])
        # En la nota de una tarea no le llega a nadie: se puede.
        Sofia.aplicar(propuesta.id, 'tarea', texto='¡Hola {Nombre}! ¿Seguimos?')
        self.assertEqual(len(lead.activity_ids), 1)


# ----------------------------------------------------------------------------------------------------------------------
# Si algo falla
# ----------------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSiAlgoFalla(Ayudas, SofiaCase):

    def con_una_conversacion_rota(self, conv):
        """Hace que leer lo que le interesó a ESE cliente falle (un dato raro en un solo registro)."""
        Modelo = type(self.Conversacion)
        original = Modelo._interes

        def interes(registro):
            if registro.id == conv.id:
                raise ValueError('un dato raro en una sola conversación')
            return original(registro)
        parche = patch.object(Modelo, '_interes', interes)
        parche.start()
        self.addCleanup(parche.stop)

    def test_un_registro_con_un_dato_raro_no_deja_a_los_demas_sin_propuestas(self):
        buena, _c1, _l1 = self.cliente('Cliente Buena', '+507 6000-4201', vendedora=self.vendedora,
                                       correo='buena@example.com')
        mala, conv_mala, _l2 = self.cliente('Cliente Mala', '+507 6000-4202', vendedora=self.vendedora,
                                            correo='mala@example.com')
        otra, _c3, _l3 = self.cliente('Cliente Otra', '+507 6000-4203', vendedora=self.vendedora,
                                      correo='otra@example.com')
        self.con_una_conversacion_rota(conv_mala)
        with self.assertLogs('odoo.addons.dcasa_sofia.models.motor', level='ERROR') as registro:
            corrida = self.revisar()
        self.assertIn('no pude revisar la oportunidad', registro.output[0])
        self.assertEqual(self.de(buena).tipo, 'escribir')
        self.assertEqual(self.de(otra).tipo, 'escribir', 'la que venía después también')
        self.assertFalse(self.de(mala))
        self.assertEqual(corrida.omitidas, {'errores': 1})
        self.assertEqual(corrida.total, 2)
        # En la pantalla, «lo que no cabe» y «lo que no se pudo revisar» son cosas distintas.
        pantalla = self.Sofia.with_user(self.gerente).panel()
        self.assertEqual((pantalla['omitidas'], pantalla['errores']), ({}, 1))
        self.assertEqual(self.Sofia.with_user(self.vendedora).panel()['errores'], 0, 'solo lo ve Gerencia')

    def test_si_la_revision_de_la_manana_falla_gerencia_se_entera_una_vez_y_se_reintenta(self):
        self.cliente('Cliente Mañana', '+507 6000-4211', vendedora=self.vendedora, correo='manana@example.com')
        avisos = self.telegram(self.vendedora, self.gerente)
        Modelo = type(self.Sofia)
        with freeze_time('2026-11-05 13:40:00'):   # 8:40 a. m.
            with patch.object(Modelo, '_analizar', side_effect=ValueError('se rompió')), \
                    self.assertLogs('odoo.addons.dcasa_sofia.models.manana', level='ERROR'):
                self.assertFalse(self.Sofia._cron_manana(), 'no revienta el cron')
                self.assertFalse(self.Sofia._cron_manana())
            self.assertEqual([chat for chat, _texto in avisos], ['222'], 'solo Gerencia, y una vez')
            self.assertIn('Sofía no revisó el CRM hoy', avisos[0][1])
            self.assertIn('falló', avisos[0][1])
            self.assertFalse(self.env['dcasa.sofia.corrida'].search_count([]), 'nada a medias')
            # Alguien tocó «Revisar ahora» justo en ese momento: no es una falla, se espera en silencio.
            with patch.object(Modelo, '_analizar', side_effect=RevisionEnCurso('ya está revisando')):
                self.assertFalse(self.Sofia._cron_manana())
            self.assertEqual(len(avisos), 1)
        with freeze_time('2026-11-05 14:10:00'):   # media hora después ya funciona: revisa y manda el resumen
            self.assertTrue(self.Sofia._cron_manana())
        self.assertEqual(len(avisos), 3)
        self.assertIn('Cliente Mañana', dict(avisos[1:])['111'])

    def test_el_latido_avisa_si_pasados_los_minutos_no_hubo_revision(self):
        avisos = self.telegram(self.gerente)
        self.assertEqual(self.ajustes.sofia_minutos_sin_revisar, 90, 'de fábrica')
        with freeze_time('2026-11-05 14:10:00'):   # 9:10 a. m.: 70 minutos después de abrir
            self.assertFalse(self.Sofia._cron_latido(), 'todavía puede estar por correr')
        with freeze_time('2026-11-05 14:40:00'):   # 9:40 a. m.: 100 minutos
            self.assertTrue(self.Sofia._cron_latido())
            self.assertFalse(self.Sofia._cron_latido(), 'una vez al día')
        (chat, texto), = avisos
        self.assertEqual(chat, '111')
        self.assertIn('Sofía no revisó el CRM hoy', texto)
        self.assertIn('90 minutos', texto)
        with freeze_time('2026-11-06 14:40:00'):   # al día siguiente revisó: no hay aviso
            self.env['dcasa.sofia.corrida'].sudo().create({'origen': 'manana', 'dia': '2026-11-06'})
            self.assertFalse(self.Sofia._cron_latido())
        with freeze_time('2026-11-07 03:00:00'):   # de noche (fuera del horario) no se mira
            self.assertFalse(self.Sofia._cron_latido())
        self.assertEqual(len(avisos), 1)

    def test_el_latido_se_apaga_con_cero_y_no_acepta_menos_de_noventa(self):
        avisos = self.telegram(self.gerente)
        self.ajustes.sofia_minutos_sin_revisar = 0
        with freeze_time('2026-11-05 16:00:00'):
            self.assertFalse(self.Sofia._cron_latido())
        self.ajustes.write({'sofia_minutos_sin_revisar': 120, 'sofia_manana': False})
        with freeze_time('2026-11-05 16:00:00'):
            self.assertFalse(self.Sofia._cron_latido(), 'con la revisión de la mañana apagada no hay nada que vigilar')
        self.assertFalse(avisos)
        with self.assertRaises(ValidationError):
            self.ajustes.sofia_minutos_sin_revisar = 30

    def test_sin_nada_pendiente_gerencia_igual_recibe_todo_al_dia(self):
        avisos = self.telegram(self.vendedora, self.gerente)
        with freeze_time('2026-11-05 13:40:00'):
            self.assertTrue(self.Sofia._cron_manana())
        (chat, texto), = avisos
        self.assertEqual(chat, '222', 'a la vendedora sin nada pendiente no se le escribe')
        self.assertIn('todo al día', texto)
        self.assertEqual(self.env['dcasa.sofia.corrida'].search([], limit=1).avisos_telegram, 1)

    def test_el_resumen_de_gerencia_dice_si_hubo_registros_que_no_se_pudieron_revisar(self):
        self.cliente('Cliente Buena', '+507 6000-4221', vendedora=self.vendedora, correo='buena2@example.com')
        _mala, conv_mala, _l = self.cliente('Cliente Mala', '+507 6000-4222', vendedora=self.vendedora,
                                            correo='mala2@example.com')
        self.con_una_conversacion_rota(conv_mala)
        avisos = self.telegram(self.gerente)
        with freeze_time('2026-11-05 13:40:00'), self.assertLogs('odoo.addons.dcasa_sofia.models.motor', 'ERROR'):
            self.assertTrue(self.Sofia._cron_manana())
        self.assertIn('no pudo revisar 1 registro', avisos[0][1])


# ----------------------------------------------------------------------------------------------------------------------
# El WhatsApp de seguimiento
# ----------------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestSeguirQrAuditoria(Ayudas, SofiaQrCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora2 = new_test_user(cls.env, login='sofia_qr_vendedora2', name='Beto Segundo',
                                       groups='base.group_user,sales_team.group_sale_salesman')

    def no_sale(self, estado=400, error='ese número no existe'):
        self.worker.return_value = respuesta_http({'ok': False, 'error': error}, estado=estado)

    def si_sale(self, id_mensaje='wamid.worker.9'):
        self.worker.return_value = respuesta_http({'ok': True, 'id_mensaje': id_mensaje})

    def mas_tarde(self, **cuanto):
        return freeze_time(fields.Datetime.now() + timedelta(**cuanto))

    # --- un envío que no salió no cuenta ------------------------------------------------------------------------

    def test_si_el_primer_mensaje_no_sale_no_se_dice_que_se_reintenta_ni_cuenta_como_ya_le_escribimos(self):
        self.ajustes.qr_primeros_por_dia = 1
        partner, _conv, _lead = self.cliente('Falla Envio', '61014001')
        otro, _conv2, lead2 = self.cliente('Otro Cupo', '61014002', temperatura=CRM.TIBIO)
        self.cotizacion(otro, lead2)
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual((propuesta.tipo, self.de(otro).tipo), ('seguir_qr', 'llamar'), 'tope de 1: el caliente')
        self.assertIn('Hoy ya no quedan primeros mensajes', self.de(otro).motivo)
        self.no_sale()
        resultado = self.aplicar(propuesta)
        self.assertIn('No salió por el WhatsApp de seguimiento', resultado['resultado'])
        self.assertIn('ese número no existe', resultado['resultado'])
        self.assertNotIn('se reintenta solo', resultado['resultado'])
        self.assertEqual(propuesta.resultado, resultado['resultado'][:300])
        self.assertEqual(self.Libro.search_count([('partner_id', '=', partner.id)]), 1, 'el intento queda en el libro')
        # El cupo del día no se gastó: el que seguía ya cabe.
        self.si_sale()
        self.revisar()
        self.assertEqual(self.de(otro).tipo, 'seguir_qr')
        self.assertFalse(self.de(partner), 'lo aprobado hoy no vuelve hoy')
        # Mañana se le vuelve a proponer por el QR: no es «ya le escribimos y no ha contestado».
        with self.mas_tarde(hours=25):
            self.revisar()
            self.assertEqual(self.de(partner).tipo, 'seguir_qr')

    def test_enviar_ya_que_no_sale_tampoco_dice_que_se_reintenta_ni_cuenta_como_datos_pedidos(self):
        falla, _c1, _l1 = self.cliente('🌻', '61014011', horas=5)
        sale, _c2, _l2 = self.cliente('🌼', '61014012', horas=5)
        falla.email = sale.email = False
        self.revisar()
        self.no_sale()
        propuesta = self.de(falla)
        self.assertTrue(propuesta.pide_datos)
        resultado = self.Sofia.with_user(self.vendedora).aplicar(
            propuesta.id, 'enviar', texto=self.Sofia._texto(propuesta, self.vendedora))
        self.assertIn('No salió por WhatsApp (API oficial)', resultado['resultado'])
        self.assertNotIn('se reintenta solo', resultado['resultado'])
        self.si_sale()
        propuesta = self.de(sale)
        resultado = self.Sofia.with_user(self.vendedora).aplicar(
            propuesta.id, 'enviar', texto=self.Sofia._texto(propuesta, self.vendedora))
        self.assertEqual(resultado['resultado'], 'Enviado por WhatsApp (API oficial).')
        self.assertEqual(self.Sofia._datos_pedidos_hace_poco(), {sale.id}, 'solo a quien SÍ le llegó el pedido')

    # --- «Crear tarea» no lo esconde un mes (lo descartado: ``test_sofia_qr``) -------------------------------------

    def test_crear_tarea_en_la_tarjeta_del_qr_no_la_esconde_treinta_dias(self):
        partner, _conv, lead = self.cliente('Qr Caido Tarea', '61014021')
        self.revisar()
        propuesta = self.de(partner)
        self.salud.return_value = SALUD_QR_CAIDO   # la tarjeta misma aconseja la tarea
        self.Sofia.with_user(self.vendedora).aplicar(propuesta.id, 'tarea', texto='Hola')
        self.salud.return_value = SALUD_QR
        self.assertEqual(len(lead.activity_ids), 1)
        self.assertFalse(self.Libro.search_count([]), 'por el QR no salió nada')
        self.revisar()
        self.assertFalse(self.de(partner), 'hoy, nada más: ni otro mensaje ni «Llámalo»')
        with self.mas_tarde(hours=25):
            self.revisar()
            self.assertEqual(self.de(partner).tipo, 'seguir_qr', 'no salió nada por el QR: mañana se puede')

    # --- al aprobar, lo que dice el texto sigue siendo cierto -------------------------------------------------------

    def test_al_aprobar_se_revisa_la_cotizacion_y_el_apartado_del_mensaje(self):
        hoy = self.env['dcasa.reparto']._hoy()
        confirmada, _c1, lead1 = self.cliente('Tibia Confirmo', '61014031', temperatura=CRM.TIBIO)
        orden = self.cotizacion(confirmada, lead1)
        anulado, _c2, lead2 = self.cliente('Tibia Anulado', '61014032', temperatura=CRM.TIBIO)
        apartado = self.cotizacion(anulado, lead2)
        apartado.write({'state': 'sent', 'dcasa_apartado_vence': hoy + timedelta(days=5)})
        movido, _c3, lead3 = self.cliente('Tibia Movido', '61014033', temperatura=CRM.TIBIO)
        extendido = self.cotizacion(movido, lead3)
        extendido.write({'state': 'sent', 'dcasa_apartado_vence': hoy + timedelta(days=5)})
        igual, _c4, lead4 = self.cliente('Tibia Igual', '61014034', temperatura=CRM.TIBIO)
        self.cotizacion(igual, lead4)
        self.revisar()
        self.assertEqual([self.de(p).plantilla for p in (confirmada, anulado, movido, igual)],
                         ['seguir_qr_cotizacion', 'seguir_qr_apartado', 'seguir_qr_apartado', 'seguir_qr_cotizacion'])
        orden.action_confirm()
        apartado.write({'state': 'cancel', 'dcasa_apartado_vence': False})
        extendido.dcasa_apartado_vence = hoy + timedelta(days=9)
        for partner, dice in ((confirmada, 'cotización ya no está abierta'), (anulado, 'apartado ya no está igual'),
                              (movido, 'apartado ya no está igual')):
            with self.subTest(cliente=partner.name):
                propuesta = self.de(partner)
                resultado = self.aplicar(propuesta)
                self.assertTrue(resultado.get('ya_no_hace_falta'), resultado)
                self.assertIn(dice, resultado['resultado'])
                self.assertEqual(propuesta.estado, 'vencida')
        self.assertFalse(self.envios())
        self.assertEqual(self.aplicar(self.de(igual))['resultado'], 'Enviado por el WhatsApp de seguimiento.')

    def test_escribirle_con_su_cotizacion_tambien_se_revisa(self):
        partner, _conv, lead = self.cliente('Cotiza Y Confirma', '61014035', horas=5)
        orden = self.cotizacion(partner, lead)
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual((propuesta.tipo, propuesta.plantilla), ('escribir', 'seguimiento_cotizacion'))
        orden.action_confirm()
        resultado = self.Sofia.with_user(self.vendedora).aplicar(
            propuesta.id, 'enviar', texto=self.Sofia._texto(propuesta, self.vendedora))
        self.assertTrue(resultado['ya_no_hace_falta'])
        self.assertIn('cotización ya no está abierta', resultado['resultado'])
        self.assertFalse(self.envios())

    # --- los menores ------------------------------------------------------------------------------------------------

    def test_entre_las_23_y_las_24_horas_todavia_no_se_salta_al_otro_numero(self):
        partner, oficial, _lead = self.cliente('Casi Veinticuatro', '61014041', horas=23.5, estado='humano',
                                               autor='cliente', asignada=self.vendedora)
        self.revisar()
        self.assertEqual(self.de(partner).tipo, 'llamar', 'Meta todavía deja contestarle por el oficial')
        with self.mas_tarde(hours=1):
            self.revisar()
            propuesta = self.de(partner)
            self.assertEqual(propuesta.tipo, 'seguir_qr')
            # Y al aprobar valen las 24 horas de verdad: escribió hace 23 horas y media.
            oficial.ultimo_mensaje_cliente = fields.Datetime.now() - timedelta(hours=23, minutes=30)
            resultado = self.aplicar(propuesta)
        self.assertTrue(resultado['ya_no_hace_falta'])
        self.assertIn('Volvió a escribir', resultado['resultado'])
        self.assertFalse(self.envios())

    def test_por_el_qr_tampoco_se_le_quita_el_cliente_a_otra_vendedora(self):
        partner, oficial, lead = self.cliente('De Ana', '61014042', estado='humano', autor='vendedora',
                                              asignada=self.vendedora)
        lead.user_id = self.vendedora2   # la oportunidad dice Beto; el chat lo atiende la otra vendedora
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual((propuesta.tipo, propuesta.usuario_id), ('seguir_qr', self.vendedora2))
        with self.assertRaisesRegex(UserError, 'lo atiende'):
            self.aplicar(propuesta, usuario=self.vendedora2)
        self.assertEqual(propuesta.estado, 'pendiente')
        self.assertFalse(self.envios())
        self.assertFalse(self.Libro.search_count([]))
        # Gerencia sí puede (la regla es solo entre vendedoras), y quien lo atiende, también.
        self.assertEqual(self.aplicar(propuesta, usuario=self.gerente)['resultado'],
                         'Enviado por el WhatsApp de seguimiento.')
        self.assertEqual(oficial.asignada_a, self.vendedora, 'su chat del oficial no cambia de mano')

    def test_llamalo_no_crea_la_tarea_si_ya_pidio_que_no_lo_contacten(self):
        partner, _conv, lead = self.cliente('Llamar No Contactar', '61014043', canal='messenger')
        self.revisar()
        propuesta = self.de(partner)
        self.assertEqual(propuesta.tipo, 'llamar')
        partner.dcasa_no_contactar = True
        resultado = self.Sofia.with_user(self.vendedora).aplicar(propuesta.id, 'tarea')
        self.assertTrue(resultado['ya_no_hace_falta'])
        self.assertFalse(lead.activity_ids)

    def test_no_insistir_va_por_numero_aunque_la_oportunidad_este_en_otra_ficha(self):
        empresa = self.Partner.create({'name': 'Hotel Las Brisas', 'is_company': True})
        partner, oficial, lead = self.cliente('Marta Contacto', '61014044', estado='humano', autor='cliente',
                                              asignada=self.vendedora)
        partner.parent_id = empresa
        lead.partner_id = empresa
        self.revisar()
        propuesta = self.propuestas(conversacion_id=oficial.id)
        self.assertEqual((propuesta.tipo, propuesta.partner_id), ('seguir_qr', partner))
        self.aplicar(propuesta)
        oficial.write({'estado': 'bot', 'ultimo_mensaje_autor': 'bot'})
        with self.mas_tarde(days=2):
            self.revisar()
            otra = self.propuestas(lead_id=lead.id).filtered(lambda p: not p.solo_gerencia)
            self.assertEqual(otra.tipo, 'llamar', 'la oportunidad está en la ficha de la empresa: mismo número')
            self.assertIn('no ha contestado', otra.motivo)
        self.assertEqual(len(self.envios()), 1)

    def test_ni_el_qr_encima_del_seguimiento_de_juan_ni_un_tercer_mensaje(self):
        ahora = fields.Datetime.now()
        recien, conv1, _l1 = self.cliente('Juan Recien Qr', '61014045')
        conv1.write({'seguimientos_enviados': 1, 'ultimo_seguimiento_en': ahora - timedelta(hours=3)})
        dos, conv2, _l2 = self.cliente('Dos Veces Qr', '61014046', horas=200)
        conv2.write({'seguimientos_enviados': 2, 'ultimo_seguimiento_en': ahora - timedelta(hours=40)})
        self.revisar()
        self.assertFalse(self.de(recien), 'Juan le mandó su seguimiento hace 3 horas: se le deja')
        propuesta = self.de(dos)
        self.assertEqual(propuesta.tipo, 'llamar', 'ya van dos sin respuesta: no un primer mensaje por otro número')
        self.assertIn('Ya se le escribió 2 veces', propuesta.motivo)
        self.salud.assert_not_called()


@tagged('post_install', '-at_install')
class TestReglasDeLaAuditoria(SofiaCase):
    """Las funciones puras nuevas de ``reglas.py``."""

    def test_interes_seguro(self):
        for texto in ('sofá gris', 'juego de comedor de 6 sillas', 'cama queen y 2 mesas de noche', 'mesa 200x180'):
            self.assertEqual(R.interes_seguro(texto), texto)
        self.assertEqual(R.interes_seguro('sofá gris.'), 'sofá gris', 'sin el punto final')
        for texto in ('Creada por Ana desde la bandeja.', 'Creada por Ana desde la pantalla de Conversaciones.',
                      'Consulta', 'consulta.', 'S00012', '1 × [COL-001] Colchón Queen', '2 x Almohada viscoelástica',
                      'Cotización S00012: 1 × Cama', 'sofá de $899', 'sofá de 599', 'sala en 1,200', 'sala 1.200',
                      'El cliente quiere un juego de sala grande para su casa nueva en Arraiján', 'x' * 81, '', None):
            self.assertEqual(R.interes_seguro(texto), '', texto)

    def test_claves_y_llaves(self):
        self.assertEqual(R.claves_desconocidas('Hola {Nombre}, {cotización} y { vendedora }'),
                         [' vendedora ', 'Nombre', 'cotización'])
        self.assertEqual(R.claves_desconocidas('Hola {nombre} {vence}', 'seguimiento_interes'), ['vence'])
        self.assertEqual(R.claves_desconocidas('Hola {nombre} {vence}', 'cotizacion_por_vencer'), [])
        self.assertTrue(R.llaves_sueltas('Hola {nombre'))
        self.assertTrue(R.llaves_sueltas('Hola nombre}'))
        self.assertFalse(R.llaves_sueltas('Hola {nombre}'))
        self.assertTrue(R.tiene_llaves('Hola {Nombre}'))
        self.assertFalse(R.tiene_llaves('Hola Marta'))
        self.assertEqual(set(R.CLAVES_POR_PLANTILLA), {clave for clave, _nombre in self.env[
            'dcasa.sofia.plantilla']._fields['clave'].selection}, 'cada plantilla dice qué claves acepta')
