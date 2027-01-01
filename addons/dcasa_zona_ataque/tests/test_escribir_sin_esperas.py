"""«Escribir sin esperas ni topes de insistencia» (pedido de la dueña, 2026-12-11).

Su frase: «no le puedo escribir más por QR si le envío un mensaje. Debería poder… Esa regla tonta que pusimos nosotros
hasta que no nos conteste es absurdo… debería yo poder con libertad enviarle eso y después poderle enviar una foto o
un link. No debería haber límite». El caso de la captura: a «Kerube» ya se le había escrito por el WhatsApp de
seguimiento y la pantalla decía «Ya le escribimos… Para no insistir, no se le vuelve a escribir primero hasta que
pasen 1 días».

Un solo interruptor en Ajustes de la Zona (``escribir_sin_esperas``, de fábrica ENCENDIDO). Encendido, la Zona ignora la
espera de 48 y 72 horas, el tope de «ya le escribiste 3 veces» y los «días sin volver a escribirle primero» del QR.
Apagado, todo vuelve a ser como antes. Lo que NO depende del interruptor (el botón rojo, «No contactar», el equipo,
«volvió por el oficial», el turno, el doble clic) gana siempre, con el interruptor en cualquier posición.

Estas clases corren con las 48 y 72 horas de fábrica y con los 30 días de los Ajustes de Juan puestos: si el
interruptor no hiciera su trabajo, las reglas de antes saltarían."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre_pagos import PagosCase, foto_de_prueba
from .test_frenos_envio import SALUDO, FrenosCase, texto_n

ENLACE = 'Mira la cama aquí: https://dcasapty.com/shop/cama-king-6877 ¿Qué te parece?'


class SinEsperasCase(FrenosCase):
    ESCRIBIR_SIN_ESPERAS = True
    CON_ESPERA_DE_SEGUIMIENTO = True   # las 48 y 72 horas de fábrica corren: encendido, el interruptor las quita

    def fuera_de_la_zona(self, caso):
        """Como en la captura: al cliente ya se le escribió por el QR (el libro de primeros mensajes lo sabe) pero no
        por la Zona (el caso no está «Contactado»)."""
        caso.sudo().write({'contactado_en': False})
        return caso

    def escribe(self, caso, texto, usuario=None):
        return self.Caso.with_user(usuario or self.persona).za_enviar(caso.id, texto)

    def contacto(self, caso):
        return caso.sudo()._estado_de_contacto()[caso.id]

    def con_contacto_distinto(self, nombre='Empresa Sofa', celular='61012101'):
        """El caso es de la empresa de la oportunidad; el que escribió por el oficial es un contacto de ella."""
        partner, conv, lead = self.cliente(nombre, celular, horas=30)
        contacto = self.Partner.create({'name': f'Contacto de {nombre}', 'parent_id': partner.id,
                                        'phone': '+507 6000-1234'})
        conv.partner_id = contacto
        caso = self.pasar(partner, conv, lead)
        return partner, contacto, conv, lead, caso


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElInterruptor(SinEsperasCase):
    ESCRIBIR_SIN_ESPERAS = None   # el valor tal como lo instala el módulo

    def test_de_fabrica_viene_encendido(self):
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.assertTrue(ajustes.escribir_sin_esperas, 'la dueña lo pidió: viene encendido')
        self.assertTrue(ajustes.sin_esperas(self.persona))
        self.assertTrue(ajustes.sin_esperas(self.admin), 'Gerencia es una persona')
        self.assertFalse(ajustes.sin_esperas(self.agente), 'un agente de IA no queda libre')
        self.assertIn('agente de IA', ajustes._fields['escribir_sin_esperas'].help)

    def test_se_apaga_y_se_enciende_desde_los_ajustes_y_queda_en_el_historial(self):
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        ajustes.escribir_sin_esperas = False
        self.assertFalse(ajustes.sin_esperas(self.persona))
        ajustes.escribir_sin_esperas = True
        self.assertTrue(ajustes.sin_esperas(self.persona))
        self.assertIn('escribir_sin_esperas', ajustes._fields)
        self.assertTrue(ajustes._fields['escribir_sin_esperas'].tracking)

    def test_la_vista_de_ajustes_lo_muestra(self):
        vista = self.env['dcasa.za.ajustes'].get_view(
            self.env.ref('dcasa_zona_ataque.vista_za_ajustes_form').id, 'form')
        self.assertIn('escribir_sin_esperas', vista['arch'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEncendidoSeEscribeLibre(SinEsperasCase):

    def test_al_minuto_se_le_vuelve_a_escribir_sin_esperar_las_48_horas(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.assertEqual(self.contacto(caso), (True, '', False))
        with freeze_time(fields.Datetime.now() + timedelta(minutes=1)):
            self.assertTrue(self.escribe(caso, texto_n(2))['enviado'])

    def test_tras_tres_sin_respuesta_y_mas_sigue_saliendo(self):
        _p, _c, _l, caso, chat = self.contactado()
        antes = len(self.envios())
        for n in range(2, 8):   # el primero ya salió: siguen seis más, sin tope
            self.assertTrue(self.escribe(caso, texto_n(n))['enviado'], f'el mensaje {n}')
        self.assertEqual(len(self.envios()), antes + 6)
        self.assertEqual(self.contacto(caso), (True, '', False))
        self.assertGreaterEqual(chat._za_sin_respuesta()[0], 7, 'el cliente no contestó: el tope ya pasó de largo')

    def test_un_enlace_y_un_texto_cualquiera_tambien_salen(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.assertTrue(self.escribe(caso, ENLACE)['enviado'])
        self.assertTrue(self.escribe(caso, 'Y si quieres te la separo con $20, dime.')['enviado'])
        self.assertIn('dcasapty.com', self.envios()[-2]['texto'])

    def test_lo_programado_tampoco_tiene_tope(self):
        _p, _c, _l, caso, _chat = self.contactado()
        for n in (2, 3, 4, 5):
            self.assertTrue(self.programar(caso, texto_n(n))['programado'])

    def test_la_persona_va_libre_y_un_agente_de_ia_sigue_con_su_espera_y_su_tope(self):
        """La dueña pidió libertad para las PERSONAS que escriben, no para un agente de IA que podría entrar en un
        bucle (orquestador, 2026-12-11): con el interruptor encendido la persona sigue y el agente se topa con lo de
        siempre."""
        _p, _c, _l, caso, chat = self.contactado()
        self.saliente(chat, autor='bot', minutos=2)
        self.saliente(chat, autor='bot', minutos=3)   # ya van tres sin respuesta
        # la persona, libre (en el mismo caso y con el mismo interruptor)
        self.assertTrue(self.escribe(caso, texto_n(4))['enviado'])
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)   # suelta el turno
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, r'Ya le escribiste \d+ veces sin respuesta'):
            self.Caso._za_enviar(caso.id, texto_n(5), None, self.agente)
        self.assertEqual(len(self.envios()), antes, 'el agente no mandó nada')

    def test_un_agente_de_ia_con_el_interruptor_encendido_sigue_con_la_espera_de_horas(self):
        _p, _c, _l, caso, _chat = self.contactado()   # la persona ya escribió: hay que esperar 48 horas
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        with self.assertRaisesRegex(UserError, 'Espera hasta'):
            self.Caso._za_enviar(caso.id, texto_n(2), None, self.agente)
        with freeze_time(fields.Datetime.now() + timedelta(hours=49)):   # pasadas las 48 horas, sí
            self.assertTrue(self.Caso._za_enviar(caso.id, texto_n(2), None, self.agente)['enviado'])

    def por_el_mcp(self, caso, texto):
        return self.Caso.with_context(brian_canal='mcp')._za_enviar(caso.id, texto, None, self.agente)

    def test_un_asistente_por_el_mcp_no_espera_las_horas_pero_si_tiene_el_tope(self):
        """Abrinay, 2026-12-31: fuera la espera para los asistentes por el MCP. El tope de mensajes sin respuesta y
        «No contactar» siguen."""
        partner, _c, _l, caso, chat = self.contactado()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        tarjeta = caso.with_user(self.agente).with_context(brian_canal='mcp').sudo()._estado_de_contacto()[caso.id]
        self.assertTrue(tarjeta[0], 'la tarjeta dice lo mismo que el servidor')
        self.assertTrue(self.por_el_mcp(caso, texto_n(2))['enviado'])
        self.assertIs(self.guardia.call_args.kwargs.get('ofertas_ok'), True)
        self.assertEqual(self.guardia.call_args.kwargs.get('autor'), 'agente')
        self.saliente(chat, autor='bot', minutos=2)
        with self.assertRaisesRegex(UserError, r'Ya le escribiste \d+ veces sin respuesta'):
            self.por_el_mcp(caso, texto_n(4))
        partner.dcasa_no_contactar = True
        with self.assertRaises(UserError):
            self.por_el_mcp(caso, texto_n(5))

    def test_apagado_el_asistente_por_el_mcp_vuelve_a_esperar(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.assertTrue(ajustes.asistentes_mcp_libres, 'de fábrica, encendido')
        ajustes.asistentes_mcp_libres = False
        with self.assertRaisesRegex(UserError, 'Espera hasta'):
            self.por_el_mcp(caso, texto_n(2))
        self.assertIsNone(self.guardia.call_args.kwargs.get('ofertas_ok') if self.guardia.call_args else None)

    def test_la_oferta_de_un_asistente_queda_en_el_libro_y_se_le_avisa(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        oferta = 'El envío gratis es solo por hoy.'
        self.guardia.side_effect = lambda t, *a, **k: {
            'ok': True, 'texto': t, 'quitado': [], 'causa': None, 'a_revisar': [oferta],
            'avisos': ['Salió como lo escribiste, pero lleva una oferta que Odoo no respalda.']}
        r = self.por_el_mcp(caso, oferta)
        self.assertTrue(r['enviado'])
        self.assertEqual(self.envios()[-1]['texto'], oferta)
        self.assertIn('oferta', r['aviso_guardia'])
        self.assertTrue(self.env['dcasa.za.evento'].sudo().search(
            [('caso_id', '=', caso.id), ('detalle', 'like', 'una oferta que Odoo no respalda')]))

    def test_la_tarjeta_le_dice_a_cada_quien_lo_suyo(self):
        _p, _c, _l, caso, chat = self.contactado()
        se_puede, _por_que, _cuando = caso.with_user(self.persona).sudo()._estado_de_contacto()[caso.id]
        self.assertTrue(se_puede, 'la persona, libre')
        se_puede, por_que, cuando = caso.with_user(self.agente).sudo()._estado_de_contacto()[caso.id]
        self.assertFalse(se_puede, 'el agente, con la espera de siempre')
        self.assertIn('Se le puede escribir otra vez', por_que)
        self.assertEqual(cuando, fields.Datetime.now() + timedelta(hours=48))

    def test_el_caso_de_la_captura_para_un_agente_sigue_frenado_por_los_dias(self):
        partner, _c, _l, caso, _chat = self.contactado('Kerube Agente', '61013004')
        self.fuera_de_la_zona(caso)
        con_agente = self.Conversacion.with_user(self.agente)
        self.assertIn('Ya le escribimos', con_agente._dcasa_motivo_para_no_escribir(partner, 'zona'))
        con_persona = self.Conversacion.with_user(self.persona)
        self.assertEqual(con_persona._dcasa_motivo_para_no_escribir(partner, 'zona'), '')

    def test_si_el_cliente_contesta_sigue_igual_de_libre(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.escribe(caso, texto_n(2))
        self.del_cliente(chat, 'Perdón, estaba ocupada', minutos=5)
        self.assertEqual(self.contacto(caso), (True, '', False))
        self.assertTrue(self.escribe(caso, texto_n(3))['enviado'])

    def test_a_quien_ya_se_le_escribio_por_el_qr_fuera_de_la_zona_tambien_(self):
        """La captura: «Ya le escribimos por el WhatsApp de seguimiento… no se le vuelve a escribir primero hasta que
        pasen N días». Encendido, la pantalla dice que se puede y el envío sale (con los 30 días de Juan puestos)."""
        _p, _c, _l, caso, _chat = self.contactado('Kerube Cierto', '61013001')
        self.fuera_de_la_zona(caso)
        se_puede, por_que, _cuando = self.contacto(caso)
        self.assertEqual((se_puede, por_que), (True, ''))
        self.assertTrue(self.escribe(caso, texto_n(2))['enviado'])
        self.assertTrue(self.escribe(caso, ENLACE)['enviado'])

    def test_quitar_la_espera_no_toca_lo_que_los_ajustes_de_juan_dicen_para_los_demas(self):
        """El interruptor es de la Zona: la regla de Juan queda como la puso la dueña para el resto de las puertas."""
        partner, _c, _l, caso, _chat = self.contactado('Otra Puerta', '61013002')
        motivo = self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'manual')
        self.assertIn('Ya le escribimos', motivo)
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'zona'), '')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestApagadoSeComportaComoAntes(SinEsperasCase):
    ESCRIBIR_SIN_ESPERAS = False

    def test_la_espera_de_48_horas_vuelve(self):
        _p, _c, _l, caso, _chat = self.contactado()
        se_puede, por_que, cuando = self.contacto(caso)
        self.assertFalse(se_puede)
        self.assertIn('Se le puede escribir otra vez', por_que)
        self.assertEqual(cuando, fields.Datetime.now() + timedelta(hours=48))
        with self.assertRaisesRegex(UserError, 'Espera hasta'):
            self.escribe(caso, texto_n(2))

    def test_el_tope_de_tres_vuelve(self):
        _p, _c, _l, caso, chat = self.contactado()
        for n in (2, 3):
            self.saliente(chat, autor='bot', minutos=n)
        se_puede, por_que, _cuando = self.contacto(caso)
        self.assertFalse(se_puede)
        self.assertIn('Ya le escribiste 3 veces', por_que)
        with self.assertRaisesRegex(UserError, 'Ya le escribiste 3 veces'):
            self.escribe(caso, texto_n(4))

    def test_los_dias_sin_repetir_de_juan_vuelven_para_la_zona(self):
        partner, _c, _l, caso, _chat = self.contactado('Kerube Apagado', '61013003')
        self.fuera_de_la_zona(caso)
        se_puede, por_que, _cuando = self.contacto(caso)
        self.assertFalse(se_puede)
        self.assertIn('Ya le escribimos', por_que)
        # (al enviar, con las 48 horas de fábrica, la espera se dice primero; sin ella saldría lo de los días)
        with self.assertRaisesRegex(UserError, 'Espera hasta|Ya le escribimos'):
            self.escribe(caso, texto_n(2))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoDuroGanaConElInterruptorEncendido(SinEsperasCase):

    def test_no_contactar_gana_en_cualquier_ficha(self):
        _p, contacto, _conv, _lead, caso = self.con_contacto_distinto('Empresa Libre', '61013101')
        self.escribe(caso, SALUDO)
        contacto.dcasa_no_contactar = True
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.escribe(caso, texto_n(2))
        self.assertEqual(len(self.envios()), antes)

    def test_no_contactar_gana_tambien_en_el_caso_de_la_captura(self):
        partner, _c, _l, caso, _chat = self.contactado('Baja Kerube', '61013102')
        self.fuera_de_la_zona(caso)
        partner.dcasa_no_contactar = True
        self.assertFalse(self.contacto(caso)[0])
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.escribe(caso, texto_n(2))

    def test_el_boton_rojo_gana(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.za._pausar(self.persona)
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.escribe(caso, texto_n(2))
        self.assertEqual(len(self.envios()), antes)
        self.assertFalse(self.contacto(caso)[0])

    def test_el_equipo_gana_y_volver_por_el_oficial_sale_por_ahi(self):
        _p, conv, _l, caso, _chat = self.contactado('Marta Oficial Libre', '61013103')
        self.del_cliente(conv, 'Hola, ¿siguen ahí?', minutos=10)
        self.assertEqual(self.escribe(caso, texto_n(2))['conversacion_id'], conv.id)   # 2026-12-17
        _p, _c, _l, otro, _chat = self.contactado('Marta Equipo Libre', '61013104')
        otro.sudo().write({'partner_id': self.vendedora2.partner_id.id})
        with self.assertRaisesRegex(UserError, 'equipo'):
            self.escribe(otro, texto_n(2))

    def test_el_turno_de_otra_persona_gana(self):
        _p, _c, _l, caso, _chat = self.contactado()
        caso.sudo().write({'reclamado_por': self.persona2.id,
                           'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=10)})
        with self.assertRaisesRegex(UserError, 'Lo atiende'):
            self.escribe(caso, texto_n(2))

    def test_el_doble_clic_no_sale_dos_veces(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.assertFalse(self.escribe(caso, texto_n(2))['ya_estaba'])
        antes = len(self.envios())
        self.assertTrue(self.escribe(caso, texto_n(2))['ya_estaba'])
        self.assertEqual(len(self.envios()), antes)

    def test_la_guardia_de_salida_sigue_mandando(self):
        """Lo que la guardia quita del todo (una cuenta o un enlace ajenos) no sale, aunque lo escriba una persona."""
        _p, _c, _l, caso, _chat = self.contactado()
        self.guardia.side_effect = lambda texto, canal='whatsapp_qr', precios_ok=None, **kw: {
            'ok': False, 'texto': '', 'quitado': [texto], 'avisos': [], 'causa': 'revision'}
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.escribe(caso, texto_n(2))

    def test_el_qr_apagado_o_caido_sigue_frenando(self):
        _p, _c, _l, caso, _chat = self.contactado()
        self.ajustes.qr_seguimiento_activo = False
        self.assertFalse(self.contacto(caso)[0])
        with self.assertRaisesRegex(UserError, 'apagado'):
            self.escribe(caso, texto_n(2))

    def test_un_caso_cerrado_no_recibe(self):
        _p, _c, _l, caso, _chat = self.contactado()
        caso.sudo()._terminar('perdido', motivo='otro')
        self.assertFalse(self.contacto(caso)[0])
        with self.assertRaises(UserError):
            self.escribe(caso, texto_n(2))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElMaterialDeCierreSinEsperas(PagosCase):
    """La cotización, la foto, el pago y la factura salen a quien no ha contestado, hayan escrito por donde hayan
    escrito (la Zona o, como en la captura, otra puerta del QR)."""
    ESCRIBIR_SIN_ESPERAS = True
    CON_ESPERA_DE_SEGUIMIENTO = True

    def contactada(self, nombre='Marta Libre', celular='61013201', fuera=False):
        partner, conv, lead, caso = self.caso_de_persona(nombre, celular)
        self.za.za_enviar(caso.id, "Hola, soy Hillary de D'CASA. ¿Todavía estás buscando muebles?")
        for n in (2, 3, 4):   # tres más sin respuesta: pasa el tope de antes
            self.za.za_enviar(caso.id, texto_n(n))
        if fuera:
            caso.sudo().write({'contactado_en': False})
        return partner, conv, lead, caso

    def test_cotizacion_y_foto_salen_despues_de_cuatro_sin_respuesta(self):
        self.cama.product_tmpl_id.image_1920 = self.foto()
        _p, _c, _l, caso = self.contactada()
        self.cotizada(caso)
        self.assertTrue(self.za.za_enviar_cotizacion(caso.id)['enviado'])
        self.assertTrue(self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id)['enviado'])
        self.assertTrue(self.za.za_enviar(caso.id, 'Y aquí el enlace de pago: https://dcasapty.com/pago')['enviado'])

    def test_cotizacion_foto_y_texto_salen_a_quien_se_le_escribio_fuera_de_la_zona(self):
        self.cama.product_tmpl_id.image_1920 = self.foto()
        _p, _c, _l, caso = self.contactada('Kerube Cierre', '61013202', fuera=True)
        self.cotizada(caso)
        self.assertTrue(self.za.za_enviar_cotizacion(caso.id)['enviado'])
        self.assertTrue(self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id)['enviado'])

    def test_apagado_lo_de_antes_a_quien_se_le_escribio_fuera_de_la_zona(self):
        _p, _c, _l, caso = self.caso_de_persona('Kerube Apagado Cierre', '61013203')
        self.za.za_enviar(caso.id, "Hola, soy Hillary de D'CASA. ¿Todavía estás buscando muebles?")
        caso.sudo().write({'contactado_en': False})
        self.env['dcasa.za.ajustes'].obtener().escribir_sin_esperas = False
        self.cotizada(caso)
        with self.assertRaisesRegex(UserError, 'Ya le escribimos'):
            self.za.za_enviar_cotizacion(caso.id)

    def foto(self):
        return foto_de_prueba()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLosDiasSinRepetirEnCero(FrenosCase):
    """Ajustes de Juan: «días sin volver a escribirle primero» acepta 0 («sin espera») y 0 se respeta."""
    ESCRIBIR_SIN_ESPERAS = False   # con la Zona apagada, para que mande solo la regla de Juan

    def test_cero_es_valido_y_366_o_menos_uno_no(self):
        self.ajustes.qr_dias_sin_repetir = 0
        self.assertEqual(self.ajustes.qr_dias_sin_repetir, 0)
        for malo in (-1, 366):
            with self.assertRaises(ValidationError):
                self.ajustes.qr_dias_sin_repetir = malo
        self.ajustes.qr_dias_sin_repetir = 365

    def test_con_cero_no_hay_espera_para_otra_puerta_y_con_uno_si(self):
        partner, _c, _l, _caso, _chat = self.contactado('Cero Dias', '61013301')
        self.ajustes.qr_dias_sin_repetir = 1
        self.assertIn('Ya le escribimos', self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'manual'))
        self.ajustes.qr_dias_sin_repetir = 0
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'manual'), '')
        self.assertEqual(self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'zona'), '')

    def test_con_cero_la_baja_sigue_ganando(self):
        partner, _c, _l, _caso, _chat = self.contactado('Cero Baja', '61013302')
        self.ajustes.qr_dias_sin_repetir = 0
        partner.dcasa_no_contactar = True
        self.assertIn('no le escribamos', self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'manual'))
