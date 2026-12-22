"""Las conversaciones de la Zona: quién contesta, el contrato C1 con el Worker, los 2 seguimientos y el primer
mensaje."""
from datetime import datetime, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA, ZaCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
DIAS = ('dia_domingo', 'dia_lunes', 'dia_martes', 'dia_miercoles', 'dia_jueves', 'dia_viernes', 'dia_sabado')


class ZonaEnElQr(ZaCase):
    """Un cliente de la Zona al que ya se le escribió por el QR."""

    def zona_escribe(self, nombre='Marta Zona', celular='61007001', texto=SALUDO, usuario=None, **kw):
        partner, conv, lead, caso = self.cliente_de_la_zona(nombre, celular, **kw)
        resultado = self.Caso.with_user(usuario or self.persona).za_enviar(caso.id, texto)
        return partner, conv, lead, caso, caso.conversacion_id, resultado

    def telegram(self, *usuarios):
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': str(n) * 3})
        parche = patch.object(type(Enlace), '_enviar', lambda _e, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEstadoParaElWorker(ZonaEnElQr):

    def test_el_chat_del_qr_de_la_zona_lleva_la_llave_zona_exacta(self):
        _p, _conv, _lead, caso, chat, _res = self.zona_escribe()
        estado = chat._estado_para_worker()
        self.assertEqual(estado['zona'], {
            'activo': True, 'firma': 'Hillary', 'descuento_max_pct': None, 'puede_confirmar_pagos': False,
            'seguimiento_n': None, 'seguimientos_max': 2, 'urgencia_solo_con_stock': True})
        self.assertEqual(list(estado['zona']), ['activo', 'firma', 'descuento_max_pct', 'puede_confirmar_pagos',
                                                'seguimiento_n', 'seguimientos_max', 'urgencia_solo_con_stock'])

    def test_si_no_es_de_la_zona_la_llave_no_existe(self):
        partner, conv, _lead = self.cliente('Normal', '61007002', horas=5)
        self.assertNotIn('zona', conv._estado_para_worker())
        _p, oficial, _l, _caso = self.cliente_de_la_zona('Con Caso', '61007003')
        self.assertNotIn('zona', oficial._estado_para_worker(), 'el chat oficial lo contesta Juan como hoy')
        chat_sin_caso = self.Conversacion.create({'canal': 'whatsapp_qr', 'id_externo': '50761007999',
                                                  'partner_id': partner.id})
        self.assertNotIn('zona', chat_sin_caso._estado_para_worker())

    def test_el_descuento_maximo_es_el_de_la_zona_y_vacio_es_ninguno(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        self.assertIsNone(chat._estado_para_worker()['zona']['descuento_max_pct'])
        self.za.descuento_max_pct = 5.0
        self.assertEqual(chat._estado_para_worker()['zona']['descuento_max_pct'], 5.0)

    def test_el_numero_de_seguimiento_se_ve_cuando_se_redacta_uno(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        chat.write({'seguimiento_pedido_en': fields.Datetime.now(), 'seguimiento_numero_pedido': 2})
        self.assertEqual(chat._estado_para_worker()['zona']['seguimiento_n'], 2)

    def test_la_firma_cae_en_el_equipo_sin_vendedora_de_origen(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        caso.vendedora_origen_id = False
        self.assertIn('equipo', chat._estado_para_worker()['zona']['firma'].lower())

    def test_con_la_zona_pausada_juan_no_contesta(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        chat.write({'estado': 'bot', 'pausada_hasta': False})
        self.assertTrue(chat._estado_para_worker()['bot_activo'])
        self.za._pausar(self.persona)
        estado = chat._estado_para_worker()
        self.assertFalse(estado['bot_activo'])
        self.assertTrue(estado['zona']['activo'])
        self.assertFalse(chat._controla_bot())
        self.assertEqual(chat._motivo_sin_seguimiento(), 'la Zona de Ataque está pausada')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElPrimerMensaje(ZonaEnElQr):

    def test_el_primer_mensaje_sale_por_el_qr_con_todo_anotado(self):
        partner, conv, _lead, caso, chat, res = self.zona_escribe()
        self.assertTrue(res['enviado'] and not res['ya_estaba'])
        self.assertEqual((chat.canal, chat.id_externo), ('whatsapp_qr', '50761007001'))
        self.assertEqual((chat.dcasa_za_caso_id, chat.dcasa_za_oculta, chat.estado, chat.asignada_a),
                         (caso, True, 'humano', self.persona))
        self.assertEqual((caso.etapa, caso.atiende), ('contactado', 'persona'))
        envio = self.envios()[-1]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', '50761007001'))
        self.assertIn('Buenos días, soy Hillary', envio['texto'])
        self.assertNotIn('BAJA', envio['texto'], 'el primer mensaje ya no lleva la frase de baja')
        asiento = self.env['dcasa.primer.contacto'].search([('partner_id', '=', partner.id)])
        self.assertEqual((asiento.motivo, asiento.usuario_id, asiento.origen_id), ('zona', self.persona, conv))
        tipos = self.Evento.search([('caso_id', '=', caso.id)]).mapped('tipo')
        self.assertTrue({'primer_mensaje', 'mensaje'} <= set(tipos), tipos)
        self.assertEqual(self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'zona_escribio')]).usuario_id,
                         self.persona)
        self.assertEqual(self.env['dcasa.za.sesion'].search([('usuario_id', '=', self.persona.id)]).mensajes, 1)

    def test_nunca_por_el_oficial_aunque_el_cliente_siga_en_la_ventana(self):
        partner, conv, _lead, caso, chat, _res = self.zona_escribe()
        self.assertEqual({e['canal'] for e in self.envios()}, {'whatsapp_qr'})
        self.assertFalse(self.Mensaje.sudo().search([('conversacion_id', '=', conv.id), ('origen', '=', 'odoo'),
                                                     ('tipo', '=', 'mensaje')]))

    def test_a_cualquier_hora_salvo_que_gerencia_active_el_horario(self):
        self.ajustes.write({'horario_inicio': 8.0, 'horario_fin': 17.0, **dict.fromkeys(DIAS, True)})
        with freeze_time('2026-12-07 03:00:00'):   # domingo 10 p. m. en Panamá
            self.assertIsNone(self.Conversacion._za_cuando_sale(), 'la persona escribe a cualquier hora')
            self.za.primeros_solo_horario = True
            self.assertEqual(self.Conversacion._za_cuando_sale(), datetime(2026, 12, 7, 13, 0),
                             'con el horario activado, queda para la apertura (lunes 8:00 a. m. en Panamá)')
            self.za.primeros_solo_horario = False
            self.assertIsNone(self.Conversacion._za_cuando_sale())

    def test_la_persona_programa_el_primer_mensaje_para_el_horario_laboral(self):
        partner, conv, lead, caso = self.cliente_de_la_zona('Programada', '61007501')
        cuando = fields.Datetime.now() + timedelta(hours=14)
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO, programar_para=cuando.isoformat())
        self.assertTrue(res['programado'] and not res['enviado'])
        self.assertFalse([e for e in self.envios() if e['id_externo'] == '50761007501'], 'todavía no sale')
        primer = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'primer_mensaje')])
        self.assertEqual(primer.datos['programado'], res['programado_para'])

    def test_los_frenos_del_qr_siguen_no_contactar_apagado_y_un_solo_intento(self):
        partner, conv, lead, caso = self.cliente_de_la_zona('Frenos', '61007601')
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'pidió que no le escribamos'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        partner.dcasa_no_contactar = False
        self.ajustes.qr_seguimiento_activo = False
        with self.assertRaisesRegex(UserError, 'apagado'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.ajustes.qr_seguimiento_activo = True
        self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertIn('Ya le escribimos', self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'zona'),
                      'un solo intento: no se le vuelve a escribir primero en 30 días')

    def test_si_el_cliente_volvio_por_el_oficial_la_zona_le_contesta_por_ahi(self):
        """2026-12-17: antes la Zona no escribía hasta que se cerrara la ventana; ahora le contesta por el oficial."""
        partner, conv, lead, caso = self.cliente_de_la_zona('Volvio', '61007701')
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        self.assertTrue(caso.volvio_oficial_en)
        volvio = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'volvio_oficial')])
        self.assertEqual(volvio.canal, 'sistema')
        self.assertTrue(caso._estado_de_contacto()[caso.id][0])
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertEqual((res['conversacion_id'], self.envios()[-1]['canal']), (conv.id, 'whatsapp_cloud'))
        with freeze_time('2026-12-08 16:00:00'):   # pasaron las 24 horas otra vez: por el QR
            self.assertTrue(caso._estado_de_contacto()[caso.id][0])
            self.assertFalse(caso._za_oficial_para_escribir())

    def test_la_guardia_de_salida_falla_cerrado(self):
        """Para un agente de IA; lo que escribe a mano una persona sale igual (``test_guardia_todos_los_caminos``)."""
        _p, _c, _l, caso = self.cliente_de_la_zona('Guardia', '61007801')
        self.guardia.side_effect = lambda texto, canal='whatsapp_qr', precios_ok=None, **kw: {
            'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'}
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.por_el_mcp(self.agente).za_enviar(caso.id, 'Mensaje cualquiera')
        self.assertEqual(len(self.envios()), antes, 'no salió nada')
        self.assertFalse(caso.conversacion_id)
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'bloqueo')]))

    def test_sin_guardia_de_salida_no_se_envia(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Sin Guardia', '61007802')
        cliente = type(self.env['dcasa.juan.cliente'])
        with patch.object(cliente, 'revisar_texto', None):
            antes = len(self.envios())
            with self.assertRaisesRegex(UserError, 'guardia de salida'):
                self.por_el_mcp(self.agente).za_enviar(caso.id, 'Hola')
            self.assertEqual(len(self.envios()), antes)

    def test_la_guardia_quita_lo_grave_y_sale_el_texto_limpio(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Limpia', '61007803')
        self.guardia.side_effect = lambda texto, canal='whatsapp_qr', precios_ok=None, **kw: {
            'ok': True, 'texto': 'Hola, ¿pudiste ver la cama?', 'quitado': ['REMATE'], 'avisos': [], 'causa': None}
        self.Caso.with_user(self.persona).za_enviar(caso.id, 'REMATE de camas, ¿pudiste ver la cama?')
        self.assertIn('Hola, ¿pudiste ver la cama?', self.envios()[-1]['texto'])
        self.assertNotIn('REMATE', self.envios()[-1]['texto'])
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')]))

    def test_los_precios_de_la_cotizacion_se_le_pasan_a_la_guardia(self):
        partner, conv, lead, caso = self.cliente_de_la_zona('Con Precio', '61007804')
        orden = self.cotizacion(partner, lead)
        self.Caso.with_user(self.persona).za_enviar(caso.id, f'Tu cotización es de ${orden.amount_total:.2f}')
        precios = self.guardia.call_args.kwargs['precios_ok']
        self.assertTrue(any(f'{orden.amount_total:,.2f}' in p for p in precios), precios)

    def test_la_guardia_sabe_quien_escribe_y_en_que_modo_de_la_zona(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Autor', '61007805')
        self.za.descuento_max_pct = 7.0
        self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola, soy Pamela de D\'CASA.')
        kw = self.guardia.call_args.kwargs
        self.assertEqual(kw['autor'], 'persona')
        self.assertEqual(kw['zona']['descuento_max_pct'], 7.0)
        self.assertIs(kw['zona']['puede_confirmar_pagos'], False)
        self.assertTrue(kw['zona']['activo'])
        self.assertEqual(sorted(kw['zona']), sorted(['activo', 'firma', 'descuento_max_pct', 'puede_confirmar_pagos',
                                                     'seguimiento_n', 'seguimientos_max', 'urgencia_solo_con_stock']))

    def test_si_escribe_un_agente_la_guardia_lo_sabe(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Autor Agente', '61007806')
        self.por_el_mcp(self.agente).za_enviar(caso.id, 'Hola, ¿pudiste ver la cama?')
        self.assertEqual(self.guardia.call_args.kwargs['autor'], 'agente')


@tagged('post_install', '-at_install')
class TestTopesDePersonasNuevas(ZonaEnElQr):
    """Sin reloj congelado: el libro de primeros mensajes se fecha con la hora de la base, no con la de Python."""

    def test_sin_tope_de_personas_nuevas_salen_todas_enseguida(self):
        self.ajustes.qr_primeros_por_dia = 2   # el tope de Juan NO manda en la Zona
        self.assertFalse(self.za.primeros_por_dia)
        for n in range(5):
            _p, _c, _l, _caso, _chat, res = self.zona_escribe(f'Cliente {n}', f'6100710{n}')
            self.assertTrue(res['enviado'], f'el cliente {n} sale enseguida')
            self.assertFalse(res['programado'])

    def test_con_tope_de_la_zona_lo_que_no_cabe_sale_al_dia_siguiente(self):
        self.za.primeros_por_dia = 2
        resultados = [self.zona_escribe(f'Cliente {n}', f'6100720{n}')[5] for n in range(3)]
        self.assertEqual([r['programado'] for r in resultados], [False, False, True])

    def test_sin_minutos_entre_mensajes_salen_juntos_y_con_minutos_se_separan(self):
        self.ajustes.qr_minutos_entre_primeros = 30   # el de Juan no cuenta en la Zona
        r1 = self.zona_escribe('Uno', '61007301')[5]
        r2 = self.zona_escribe('Dos', '61007302')[5]
        self.assertFalse(r1['programado'] or r2['programado'])
        self.za.minutos_entre_primeros = 30
        r3 = self.zona_escribe('Tres', '61007303')[5]
        self.assertTrue(r3['programado'], 'con los minutos de la Zona puestos, el tercero espera')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestJuanEnModoZona(ZonaEnElQr):
    """Con «Juan contesta las respuestas a las plantillas» encendido, Juan vuelve solo tras el tiempo de la Zona (como
    antes). Apagado (de fábrica) no vuelve solo: ver ``test_atiende_la_persona``."""

    def setUp(self):
        super().setUp()
        self.za.juan_contesta_plantillas = True

    def test_la_persona_escribe_juan_calla_el_tiempo_de_la_zona_y_vuelve(self):
        self.za.minutos_vuelta_juan = 30
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        self.assertEqual(chat.pausada_hasta, fields.Datetime.now() + timedelta(minutes=30))
        self.assertFalse(chat._controla_bot())
        with freeze_time('2026-12-07 15:31:00'):
            chat._normalizar_pausa()
            self.assertEqual((chat.estado, caso.atiende), ('bot', 'juan'))
            self.assertTrue(chat._estado_para_worker()['bot_activo'])
            self.assertIn('zona', chat._estado_para_worker(), 'vuelve Juan en MODO ZONA')
            self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'devolver')]))

    def test_despues_de_enviar_odoo_le_dice_al_worker_hasta_cuando_calla_juan(self):
        """El Worker pausa a Juan los minutos de Ajustes de Juan en cada envío de vendedora: el tiempo PROPIO de la Zona
        manda porque Odoo le manda después ``POST /odoo/estado`` con ``humano`` y ``pausada_hasta``."""
        self.za.minutos_vuelta_juan = 30
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        llamadas = [c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/estado')]
        self.assertTrue(llamadas, 'Odoo le avisó el estado al Worker')
        cuerpo = llamadas[-1].kwargs['json']
        self.assertEqual((cuerpo['estado'], cuerpo['id_externo']), ('humano', chat.id_externo))
        self.assertEqual(cuerpo['pausada_hasta'][:16], '2026-12-07T15:30')
        # y está DESPUÉS del envío (si no, el Worker lo pisaría con sus 120 minutos)
        rutas = [c.args[1].rsplit('/odoo/', 1)[1] for c in self.worker.call_args_list]
        self.assertLess(rutas.index('enviar'), len(rutas) - 1 - rutas[::-1].index('estado'))

    def test_con_la_pausa_de_la_zona_vacia_se_usa_la_de_juan(self):
        self.ajustes.pausa_por_defecto_minutos = 90
        _p, _c, _l, _caso, chat, _res = self.zona_escribe()
        self.assertEqual(chat.pausada_hasta, fields.Datetime.now() + timedelta(minutes=90))

    def test_cada_mensaje_de_la_persona_renueva_la_pausa(self):
        self.za.minutos_vuelta_juan = 30
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        with freeze_time('2026-12-07 15:20:00'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Te cuento que tengo la cama en stock')
            self.assertEqual(chat.pausada_hasta, fields.Datetime.now() + timedelta(minutes=30))

    def test_devolver_al_asistente_vuelve_juan_con_su_nota(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        res = self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id, nota='Quiere la cama king gris')
        self.assertEqual(res['atiende'], 'juan')
        self.assertEqual((chat.estado, chat.nota_para_el_bot), ('bot', 'Quiere la cama king gris'))
        self.assertFalse(caso.reclamado_por)

    def test_los_dos_seguimientos_los_programa_con_los_horarios_de_la_zona(self):
        self.za.write({'horas_seguimiento_1': 3.0, 'horas_seguimiento_2': 48.0, 'minutos_vuelta_juan': 10})
        self.ajustes.write({'seguimiento_solo_horario_laboral': False, 'seguimiento_maximo': 2})
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        with freeze_time('2026-12-07 15:11:00'):
            chat._normalizar_pausa()
            self.assertIsNone(chat._motivo_sin_seguimiento())
            self.assertEqual(chat.seguimiento_proximo, fields.Datetime.now() + timedelta(hours=3))
        chat.write({'seguimientos_enviados': 1, 'ultimo_seguimiento_en': fields.Datetime.now()})
        chat._programar_seguimiento()
        self.assertEqual(chat.seguimiento_proximo, fields.Datetime.now() + timedelta(hours=48))
        chat.write({'seguimientos_enviados': 2})
        self.assertEqual(chat._motivo_sin_seguimiento(), 'ya recibió los seguimientos')

    def test_con_los_horarios_de_la_zona_vacios_son_los_de_juan(self):
        self.ajustes.write({'seguimiento_primero_horas': 5.0, 'seguimiento_solo_horario_laboral': False})
        self.za.minutos_vuelta_juan = 10
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        with freeze_time('2026-12-07 15:11:00'):
            chat._normalizar_pausa()
            self.assertEqual(chat.seguimiento_proximo, fields.Datetime.now() + timedelta(hours=5))

    def test_el_seguimiento_corre_aunque_el_chat_oficial_ya_gasto_los_suyos(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        conv.write({'seguimientos_enviados': 2, 'ultimo_seguimiento_en': fields.Datetime.now() - timedelta(days=3)})
        chat.write({'estado': 'bot', 'pausada_hasta': False})
        self.assertIsNone(chat._motivo_sin_seguimiento(), 'los 2 seguimientos de la Zona son de la Zona')

    def test_no_hay_seguimiento_si_la_persona_lo_tiene_si_espera_persona_o_si_contesto(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        self.assertEqual(chat._motivo_sin_seguimiento(), 'la atiende una persona')
        chat.write({'estado': 'bot', 'pausada_hasta': False})
        caso.espera_persona = True
        self.assertEqual(chat._motivo_sin_seguimiento(), 'espera a una persona de la Zona')
        caso.espera_persona = False
        self.del_cliente(chat, 'Me interesa')
        self.assertEqual(chat._motivo_sin_seguimiento(), 'el último mensaje no es nuestro: Juan le contesta')

    def test_si_el_cliente_contesta_por_el_qr_sube_a_respondio_y_avisa_a_la_persona(self):
        avisos = self.telegram(self.persona, self.vendedora)
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        self.del_cliente(chat, 'Sí, me interesa la cama', minutos=5)
        self.assertEqual((caso.etapa, caso.espera_respuesta), ('respondio', True))
        self.assertTrue(caso.respondio_en)
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'respuesta')]).canal, 'sistema')
        destinos = {chat_id for chat_id, _t in avisos}
        self.assertEqual(destinos, {'111'}, 'solo a la persona de la Zona, nunca a la vendedora')

    def test_si_el_cliente_pide_que_no_lo_contacten_el_caso_se_descarta_solo(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        self.del_cliente(chat, 'BAJA', minutos=5)
        self.assertEqual((caso.etapa, caso.motivo_perdida), ('perdido', 'no_le_interesa'))

    def test_un_cliente_que_le_escribe_primero_al_qr_cae_en_su_caso(self):
        partner, conv, lead, caso = self.cliente_de_la_zona('Escribe Al Qr', '61007901')
        self.del_cliente(conv, 'Hola, ¿tienen la cama?', canal='whatsapp_qr', id_externo='50761007901', minutos=5)
        chat = caso.conversacion_id
        self.assertTrue(chat)
        self.assertEqual((chat.dcasa_za_caso_id, chat.dcasa_za_oculta), (caso, True))

    def test_hacia_las_vendedoras_nada_se_avisa_de_un_chat_de_la_zona(self):
        avisos = self.telegram(self.persona, self.vendedora)
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        self.assertEqual(chat._avisar_por_telegram('aviso a todas'), 1)
        self.assertEqual(chat._avisar_por_telegram('a la vendedora', usuarios=self.vendedora), 1,
                         'se manda a la persona')
        self.assertEqual({c for c, _t in avisos}, {'111'})
        self.assertEqual(conv._avisar_por_telegram('también el oficial'), 1)
        self.assertEqual({c for c, _t in avisos}, {'111'})
        otra, otro_chat, _lead = self.cliente('Normal', '61007902', horas=5)
        self.assertGreaterEqual(otro_chat._avisar_por_telegram('de siempre'), 1)
        self.assertIn('222', {c for c, _t in avisos}, 'lo de siempre sigue a las vendedoras')

    def test_hace_falta_una_persona_en_el_qr_va_a_la_persona_de_la_zona(self):
        avisos = self.telegram(self.persona, self.vendedora)
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        chat.write({'estado': 'bot', 'pausada_hasta': False})
        res = chat._pasar_a_vendedora('Quiere hablar con alguien por la entrega', urgencia='normal')
        self.assertIn('persona', res['texto_para_el_cliente'])
        self.assertTrue(caso.espera_persona)
        self.assertEqual(caso.espera_persona_nota, 'Quiere hablar con alguien por la entrega')
        self.assertEqual(chat.estado, 'humano')
        self.assertFalse(chat.reparto_desde, 'no entra al reparto de las vendedoras')
        self.assertEqual({c for c, _t in avisos}, {'111'})
        self.assertEqual(chat.activity_ids.user_id, caso.persona_id)
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'traspaso')]))

    def test_hace_falta_una_persona_en_el_oficial_se_queda_en_la_zona(self):
        """2026-12-17 (decisión de la dueña): lo que contesta un cliente de la Zona se queda en la Zona. Antes pasaba a
        la vendedora de turno; ahora le toca a la persona del caso, el chat sigue congelado para ventas y la Zona le
        contesta por el oficial mientras la ventana está abierta."""
        avisos = self.telegram(self.persona, self.vendedora)
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        caso.sudo().persona_id = self.persona
        self.del_cliente(conv, 'Quiero hablar con alguien', minutos=5)
        res = conv._pasar_a_vendedora('Pide una persona por el oficial')
        self.assertEqual(res['texto_para_el_cliente'],
                         'Listo, ya avisé a una persona para que te atienda por aquí. Te escribe en cuanto pueda.')
        self.assertEqual((conv.estado, conv.asignada_a), ('humano', self.persona), 'Juan calla: lo tiene la Zona')
        self.assertFalse(conv.reparto_desde, 'no entra al reparto de las vendedoras')
        self.assertEqual((caso.espera_persona, caso.espera_persona_a_id, caso.espera_persona_nota),
                         (True, self.persona, 'Pide una persona por el oficial'))
        self.assertTrue(conv.sudo().dcasa_za_corte, 'sigue congelado para ventas')
        self.assertEqual({c for c, _t in avisos}, {'111'}, 'solo a la persona de la Zona, nunca a la vendedora')
        self.assertIn('WhatsApp oficial', avisos[-1][1])
        self.assertIn('Zona de Ataque', avisos[-1][1])
        self.assertEqual(conv.activity_ids.user_id, self.persona)
        traspaso = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'traspaso')])
        self.assertEqual(traspaso.datos, {'oficial': True, 'a': self.persona.id})
        self.assertEqual(conv._motivo_sin_seguimiento(), 'espera a una persona de la Zona')
        with self.assertRaisesRegex(AccessError, 'solo lectura'):
            conv.with_user(self.vendedora)._za_exigir_via_de_la_zona(self.vendedora)

    def test_fuera_de_horario_en_el_oficial_le_dice_cuando_le_escriben(self):
        self.ajustes.write({'horario_inicio': 8.0, 'horario_fin': 17.0, **dict.fromkeys(DIAS, True)})
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Quiero hablar con alguien', minutos=5)
        with freeze_time('2026-12-08 03:00:00'):   # lunes 10 p. m. en Panamá
            res = conv._pasar_a_vendedora('Pide una persona de noche')
        self.assertTrue(res['texto_para_el_cliente'].startswith('Listo, ya avisé a una persona para que te atienda. '
                                                                'Te escribe '), res)
        self.assertTrue(caso.espera_persona)

    def test_en_el_oficial_le_toca_a_la_persona_de_la_zona_menos_cargada(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        personas = self.env['res.users']._za_personas().filtered(lambda u: u._za_es_persona_real())
        self.assertLessEqual(self.persona | self.persona2, personas)
        # Todas las personas de la Zona menos una (``libre``) ya tienen un cliente esperándolas.
        libre = self.persona2
        ocupadas = personas - libre
        for n, persona in enumerate(ocupadas):
            otro = self.cliente_de_la_zona(f'Espera {n}', f'6100780{n}')[3]
            otro.sudo().write({'espera_persona': True, 'espera_persona_a_id': persona.id})
        caso.sudo().persona_id = False
        self.del_cliente(conv, 'Quiero hablar con alguien', minutos=5)
        conv._pasar_a_vendedora('Pide una persona')
        self.assertEqual((caso.espera_persona_a_id, conv.asignada_a), (libre, libre))

    def test_en_el_oficial_empate_va_a_la_de_id_mas_bajo_y_una_persona_inactiva_no_cuenta(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        personas = self.env['res.users']._za_personas().filtered(lambda u: u._za_es_persona_real())
        caso.sudo().persona_id = self.persona2
        self.persona2.sudo().active = False   # ya no está: no se le da
        conv._pasar_a_vendedora('Pide una persona')
        self.assertEqual(caso.espera_persona_a_id, min(personas - self.persona2, key=lambda u: u.id))

    def test_en_el_oficial_sin_ninguna_persona_en_la_zona_pasa_a_ventas(self):
        """El último recurso: si la Zona no tiene a nadie, nadie se queda esperando (va a la vendedora de turno)."""
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        with patch.object(type(self.env['res.users']), '_za_personas', lambda usuarios: usuarios.browse()):
            res = conv._pasar_a_vendedora('Pide una persona por el oficial')
        self.assertIn('ya avisé', res['texto_para_el_cliente'])
        self.assertEqual(conv.estado, 'humano')
        self.assertTrue(conv.traspaso_sin_atender_desde, 'queda esperando a una vendedora')
        self.assertFalse(conv.sudo().dcasa_za_corte, 'ventas ve todo el chat')
        self.assertFalse(caso.espera_persona)
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'traspaso')]).datos['a_ventas'])
        conv.with_user(self.vendedora)._za_exigir_via_de_la_zona(self.vendedora)   # ya puede contestar


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElOficialSeQuedaEnLaZona(ZonaEnElQr):
    """2026-12-17: el cliente de la Zona que contesta por el WhatsApp oficial cuenta en la cola y se le contesta por
    ahí mientras la ventana de 24 horas está abierta."""

    def ids_de(self, filtro):
        return [c['id'] for c in self.Caso.with_user(self.persona).za_cola(filtro=filtro, limite=100)['casos']]

    def test_contesto_por_el_oficial_cuenta_como_respondio(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        self.assertFalse(caso.espera_respuesta)
        self.del_cliente(conv, 'Sí, me interesa', minutos=5)
        caso.invalidate_recordset()
        self.assertTrue(caso.espera_respuesta)
        self.assertIn(caso.id, self.ids_de('respondieron'))

    def test_si_no_se_le_escribio_ni_se_le_mando_plantilla_no_cuenta(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Sin Contacto', '61007711')
        self.del_cliente(conv, 'Hola', minutos=5)
        caso.invalidate_recordset()
        self.assertFalse(caso.espera_respuesta)
        plantilla = self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes')
        self.env['dcasa.mensaje'].sudo().create({
            'conversacion_id': conv.id, 'id_mensaje': 'wamid.plantilla.za.1', 'direccion': 'saliente',
            'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Hola', 'origen': 'odoo', 'estado_envio': 'enviado',
            'ts': fields.Datetime.now() + timedelta(minutes=1), 'plantilla_id': plantilla.id})
        self.del_cliente(conv, 'Sí, me interesa', minutos=5)
        caso.invalidate_recordset()
        self.assertTrue(caso.espera_respuesta, 'contestó una plantilla')

    def test_lo_que_escribio_antes_del_pase_no_cuenta(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        conv.sudo().write({'ultimo_mensaje_autor': 'cliente'})   # su último mensaje es de hace 30 horas
        caso.invalidate_recordset()
        self.assertFalse(caso.espera_respuesta)

    def test_el_que_espera_a_una_persona_por_el_oficial_sale_en_su_filtro(self):
        _p, conv, _l, caso, _chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Quiero hablar con alguien', minutos=5)
        conv._pasar_a_vendedora('Pide una persona')
        self.assertIn(caso.id, self.ids_de('esperan_persona'))
        self.assertIn(caso.id, self.ids_de('respondieron'))
        conteos = self.Caso.with_user(self.persona).za_cola(filtro='todos')['conteos']
        self.assertGreaterEqual(conteos['esperan_persona'], 1)

    def test_con_la_ventana_abierta_la_zona_le_contesta_por_el_oficial(self):
        partner, conv, _l, caso, chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        self.assertTrue(caso._estado_de_contacto()[caso.id][0], 'se le puede contestar')
        self.assertEqual(caso._za_oficial_para_escribir(), conv.sudo())
        antes = len(self.envios())
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola, aquí estoy para ayudarte')
        self.assertTrue(res['enviado'])
        self.assertEqual(res['conversacion_id'], conv.id)
        envio = self.envios()[antes]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_cloud', conv.id_externo))
        mensaje = self.Mensaje.sudo().browse(res['mensaje']['id'])
        self.assertTrue(mensaje.dcasa_za_oculto, 'ventas no lo ve: el chat sigue congelado')
        self.assertTrue(mensaje.dcasa_za_libre)
        self.assertEqual(mensaje.usuario_id, self.persona)
        self.assertEqual(self.guardia.call_args.args[1], 'whatsapp_cloud', 'pasó por la guardia de salida')
        asiento = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'mensaje')], order='id desc', limit=1)
        self.assertEqual((asiento.usuario_id, asiento.datos.get('oficial')), (self.persona, True))
        # Por el QR sigue frenado mientras tanto.
        with self.assertRaisesRegex(UserError, 'WhatsApp oficial'):
            self.Conversacion.with_user(self.persona)._dcasa_iniciar_en_qr(partner, SALUDO, 'zona')
        # Por el oficial no se programa (la ventana se puede cerrar antes).
        with self.assertRaisesRegex(UserError, 'no se programa'):
            self.Caso.with_user(self.persona).za_enviar(
                caso.id, 'Te escribo luego', programar_para=(fields.Datetime.now() + timedelta(hours=2)).isoformat())

    def test_por_el_oficial_tambien_valen_los_frenos(self):
        partner, conv, _l, caso, _chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        antes = len(self.envios())
        self.za._pausar(self.persona)
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola')
        self.za._reanudar(self.persona)
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola')
        partner.dcasa_no_contactar = False
        with self.assertRaisesRegex(UserError, 'Lo atiende'):   # el turno de quien le escribió primero
            self.Caso.with_user(self.persona2).za_enviar(caso.id, 'Hola')
        self.assertEqual(len(self.envios()), antes)

    def test_con_la_ventana_cerrada_no_se_escribe_por_el_oficial(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        with freeze_time('2026-12-08 16:00:00'):   # pasaron las 24 horas otra vez
            self.assertFalse(caso._za_oficial_para_escribir())
            antes = len(self.envios())
            res = self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola otra vez por aquí')
            self.assertEqual(res['conversacion_id'], chat.id, 'sale por el QR')
            self.assertEqual(self.envios()[antes]['canal'], 'whatsapp_qr')
            with self.assertRaisesRegex(AccessError, 'no se escribe en el WhatsApp oficial'):
                conv.with_user(self.persona)._crear_mensaje_de_odoo('Hola', usuario=self.persona)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSoloPorLaZona(ZonaEnElQr):

    def test_la_persona_no_escribe_por_la_puerta_de_siempre_en_un_chat_de_la_zona(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        with self.assertRaisesRegex(AccessError, 'no se escribe en el WhatsApp oficial'):
            self.Conversacion.with_user(self.persona).enviar_respuesta(conv.id, 'Hola por el oficial')
        with self.assertRaisesRegex(AccessError, 'desde la pantalla de la Zona'):
            self.Conversacion.with_user(self.persona).enviar_respuesta(chat.id, 'Hola por la puerta de siempre')
        with self.assertRaisesRegex(AccessError, 'no se escribe en el WhatsApp oficial'):
            conv.with_user(self.persona)._crear_mensaje_de_odoo('Hola', usuario=self.persona)

    def test_la_vendedora_no_escribe_en_el_chat_que_tenia_ahora_es_de_solo_lectura(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        with self.assertRaisesRegex(AccessError, 'solo lectura'):
            self.Conversacion.with_user(self.vendedora).enviar_respuesta(conv.id, 'Hola otra vez')
        with self.assertRaisesRegex(AccessError, 'solo lectura'):
            self.Conversacion.with_user(self.vendedora).tomar(conv.id)
        with self.assertRaises(AccessError):
            conv.with_user(self.vendedora).write({'asignada_a': self.vendedora.id})

    def test_gerencia_si_puede_intervenir(self):
        _p, conv, _l, caso, chat, _res = self.zona_escribe()
        res = self.Conversacion.with_user(self.gerente).enviar_respuesta(chat.id, 'Soy Gerencia, te ayudo')
        self.assertTrue(res['enviado'])

    def test_un_programado_de_la_zona_no_sale_con_la_zona_pausada(self):
        _p, _c, _l, caso, chat, _res = self.zona_escribe()
        cuando = fields.Datetime.now() + timedelta(hours=2)
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, 'Te escribo luego',
                                                          programar_para=cuando.isoformat())
        self.assertTrue(res['programado'])
        self.za._pausar(self.persona)
        with freeze_time('2026-12-07 17:30:00'):
            self.assertEqual(self.Mensaje._cron_enviar_programados(), 0, 'no salió: la Zona está pausada')
        nota = self.Mensaje.sudo().search([('conversacion_id', '=', chat.id), ('tipo', '=', 'nota')])
        self.assertIn('pausada', nota.texto)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFacturasPorElQr(ZonaEnElQr):

    def test_una_vendedora_puede_mandar_la_factura_de_un_cliente_de_la_zona_y_no_cuenta_como_primer_mensaje(self):
        partner, conv, lead, caso = self.cliente_de_la_zona('Con Factura', '61007950')
        # Revisión de permisos A2: solo la vendedora de la ENTREGA (además de la Zona y Gerencia) manda la factura
        with self.assertRaises(AccessError):
            self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(partner, 'Aquí tu factura', 'factura',
                                                                            origen=conv)
        caso.sudo().entrega_id = self.vendedora
        res = self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(partner, 'Aquí tu factura', 'factura',
                                                                               origen=conv)
        self.assertTrue(res['enviado'])
        chat = caso.conversacion_id
        self.assertEqual(chat.dcasa_za_caso_id, caso)
        # la vendedora de la entrega ve todo (B1); otra vendedora no ve lo que escondió la Zona
        self.assertEqual(self.mensajes_de(chat, self.vendedora2), self.Mensaje, 'otra no ve lo que escondió la Zona')
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')]))
        # el primer mensaje de la Zona sigue siendo el primero: pasa por todos los frenos
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertTrue(res['enviado'])
        motivos = self.env['dcasa.primer.contacto'].search([('partner_id', '=', partner.id)]).mapped('motivo')
        self.assertEqual(sorted(motivos), ['factura', 'zona'])
        self.assertEqual(caso.etapa, 'contactado')
