"""Los frenos de los envíos de la Zona, después de la revisión adversarial de envíos y de permisos.

Cada prueba reproduce lo que el revisor encontró (un mensaje que salió cuando no debía) y falla sin el arreglo. Los
envíos corren con el COMMIT y el ROLLBACK de verdad (``peticion_real``) cuando importa."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.exceptions import UserError
from odoo.tests import BaseCase, tagged

from .common import AHORA
from .common_envios import SALUD_QR_CAIDO, EnviosCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
LUEGO = 'Te escribo en un rato, ¿sigues interesada en la cama?'
DOS_HORAS_DESPUES = '2026-12-07 17:30:00'


def texto_n(n):
    return f'Seguimiento número {n}: ¿pudiste ver la cama que te mostré?'


class FrenosCase(EnviosCase):
    """Casos de la Zona con el chat del QR ya abierto."""

    def contactado(self, nombre='Marta Frenos', celular='61012001'):
        """La persona ya le escribió por el QR y el cliente NO ha contestado: ``(partner, conv, lead, caso, chat)``."""
        partner, conv, lead, caso = self.cliente_de_la_zona(nombre, celular)
        self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        return partner, conv, lead, caso, caso.conversacion_id

    def conversando(self, nombre='Marta Conversa', celular='61012002'):
        """Lo mismo, pero el cliente contestó por el QR."""
        partner, conv, lead, caso, chat = self.contactado(nombre, celular)
        self.del_cliente(chat, 'Sí, me interesa', minutos=1)
        return partner, conv, lead, caso, chat

    def programar(self, caso, texto=LUEGO):
        cuando = fields.Datetime.now() + timedelta(hours=2)
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, texto, programar_para=cuando.isoformat())
        self.assertTrue(res['programado'])
        return res

    def despachar_programados(self):
        with freeze_time(DOS_HORAS_DESPUES), self.peticion_real():
            return self.Mensaje._cron_enviar_programados()

    def saliente(self, chat, autor='bot', minutos=0, usuario=None, texto=None):
        """Un mensaje que ya salió de ese chat (de Juan, o de una persona sin pasar por ``za_enviar``)."""
        n = self.Mensaje.sudo().search_count([])
        return self.Mensaje.sudo().create({
            'conversacion_id': chat.id, 'id_mensaje': f'za.frenos.{n}', 'direccion': 'saliente', 'autor': autor,
            'tipo': 'mensaje', 'texto': texto or f'Mensaje de prueba {n}', 'estado_envio': 'enviado',
            'ts': fields.Datetime.now() + timedelta(minutes=minutos),
            'usuario_id': usuario.id if usuario else False})

    def salieron(self, texto):
        return [e for e in self.envios() if texto in e['texto']]

    def notas(self, chat, que):
        return self.Mensaje.sudo().search([('conversacion_id', '=', chat.id), ('tipo', '=', 'nota'),
                                           ('texto', 'ilike', que)])


# ----------------------------------------------------------------------------------------------------------------
# A1: lo programado vuelve a pasar TODOS los frenos a su hora
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestProgramadosVuelvenAPasarLosFrenos(FrenosCase):

    def test_sin_ningun_freno_el_programado_sale_a_su_hora(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.programar(caso)
        self.assertEqual(self.despachar_programados(), 1)
        self.assertEqual(len(self.salieron('Te escribo en un rato')), 1)

    def test_si_el_cliente_pidio_que_no_le_escriban_no_sale(self):
        partner, _c, _l, caso, chat = self.contactado()
        self.programar(caso)
        partner.sudo().dcasa_no_contactar = True
        self.assertEqual(self.despachar_programados(), 0)
        self.assertFalse(self.salieron('Te escribo en un rato'))
        self.assertTrue(self.notas(chat, 'no le escribamos'), 'queda como nota interna con el porqué')

    def test_si_el_caso_ya_se_cerro_no_sale(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.programar(caso)
        caso.sudo().write({'etapa': 'perdido', 'perdido_en': fields.Datetime.now()})
        self.assertEqual(self.despachar_programados(), 0)
        self.assertFalse(self.salieron('Te escribo en un rato'))
        self.assertTrue(self.notas(chat, 'cerr'))

    def test_si_el_cliente_volvio_por_el_oficial_sin_contestar_por_el_qr_no_sale(self):
        _p, conv, _l, caso, chat = self.contactado()
        self.programar(caso)
        self.del_cliente(conv, 'Hola, ¿siguen ahí?', minutos=10)
        self.assertTrue(caso._volvio_por_el_oficial(), 'el caso de prueba es el del revisor')
        self.assertEqual(self.despachar_programados(), 0)
        self.assertFalse(self.salieron('Te escribo en un rato'))
        self.assertTrue(self.notas(chat, 'oficial'))

    def test_si_el_cliente_resulta_ser_del_equipo_no_sale(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.programar(caso)
        caso.sudo().write({'partner_id': self.vendedora2.partner_id.id})
        self.assertEqual(self.despachar_programados(), 0)
        self.assertFalse(self.salieron('Te escribo en un rato'))
        self.assertTrue(self.notas(chat, 'equipo'))

    def test_si_se_cierra_el_caso_lo_programado_se_cancela_en_el_momento(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.programar(caso)
        self.assertTrue(self.Mensaje.sudo().search([('conversacion_id', '=', chat.id),
                                                    ('estado_envio', '=', 'programado')]))
        caso._terminar('perdido', motivo='otro')
        self.assertFalse(self.Mensaje.sudo().search([('conversacion_id', '=', chat.id),
                                                     ('estado_envio', '=', 'programado')]), 'ya no queda ninguno')
        self.assertTrue(self.notas(chat, LUEGO[:20]), 'quedó como nota interna con su texto')
        self.assertEqual(self.despachar_programados(), 0)
        self.assertFalse(self.salieron('Te escribo en un rato'))


# ----------------------------------------------------------------------------------------------------------------
# A3: «No contactar» en CUALQUIERA de las fichas del cliente
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestNoContactarEnCualquierFicha(FrenosCase):

    def con_contacto_distinto(self, nombre='Empresa Sofa', celular='61012101'):
        """El caso es de la empresa de la oportunidad; el que escribió por el oficial es un contacto de ella."""
        partner, conv, lead = self.cliente(nombre, celular, horas=30)
        contacto = self.Partner.create({'name': f'Contacto de {nombre}', 'parent_id': partner.id,
                                        'phone': '+507 6000-1234'})
        conv.partner_id = contacto
        caso = self.pasar(partner, conv, lead)
        self.assertNotEqual(caso.partner_id, conv.partner_id)
        return partner, contacto, conv, lead, caso

    def test_la_baja_del_contacto_frena_el_primer_mensaje(self):
        _partner, contacto, _conv, _lead, caso = self.con_contacto_distinto()
        contacto.dcasa_no_contactar = True
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertEqual(len(self.envios()), antes)
        self.assertFalse(caso.conversacion_id, 'ni siquiera se abrió el chat')

    def test_la_baja_de_la_empresa_frena_aunque_el_contacto_no_la_tenga(self):
        partner, _contacto, _conv, _lead, caso = self.con_contacto_distinto('Empresa Dos', '61012102')
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)

    def test_el_estado_de_contacto_y_el_motivo_para_no_escribir_la_ven(self):
        partner, contacto, conv, _lead, caso = self.con_contacto_distinto('Empresa Tres', '61012103')
        self.assertTrue(caso._estado_de_contacto()[caso.id][0], 'sin la baja se puede')
        contacto.dcasa_no_contactar = True
        se_puede, por_que, _cuando = caso._estado_de_contacto()[caso.id]
        self.assertFalse(se_puede)
        self.assertIn('no le escribamos', por_que)
        self.assertTrue(self.Conversacion._dcasa_motivo_para_no_escribir(partner, 'zona', origen=conv))

    def test_la_baja_con_el_chat_ya_abierto_tambien_frena(self):
        _partner, contacto, _conv, _lead, caso = self.con_contacto_distinto('Empresa Cuatro', '61012104')
        self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        contacto.dcasa_no_contactar = True
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        self.assertEqual(len(self.envios()), antes)

    def test_la_baja_gana_a_la_espera_y_al_tope_con_la_espera_de_fabrica_encendida(self):
        """El orden de los frenos: «No contactar» se dice SIEMPRE, antes que «Espera hasta…» y que «ya le escribiste 3
        veces». Si saliera el de la espera, la persona creería que basta esperar a que pasen las horas."""
        _partner, contacto, _conv, _lead, caso = self.con_contacto_distinto('Empresa Siete', '61012107')
        self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        contacto.dcasa_no_contactar = True
        antes = len(self.envios())
        with self.con_la_espera_de_fabrica():
            with self.assertRaisesRegex(UserError, 'no le escribamos') as error:
                self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
            self.assertNotIn('Espera', str(error.exception))
            for n in (2, 3):   # y con el tope de tres ya lleno, igual
                self.saliente(caso.conversacion_id, autor='bot', minutos=n)
            with self.assertRaisesRegex(UserError, 'no le escribamos'):
                self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(3))
        self.assertEqual(len(self.envios()), antes)

    def test_volver_por_el_oficial_sale_por_ahi_y_ser_del_equipo_gana_a_la_espera(self):
        _p, conv, _l, caso, chat = self.contactado('Marta Oficial', '61012108')
        self.del_cliente(conv, 'Hola, ¿siguen ahí?', minutos=10)
        antes = len(self.envios())
        with self.con_la_espera_de_fabrica():
            # Contestó por el oficial (2026-12-17): se le contesta por ahí, sin la espera del seguimiento del QR.
            resultado = self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        self.assertEqual(resultado['conversacion_id'], conv.id)
        antes += 1
        _p, _c, _l, otro, _chat = self.contactado('Marta Equipo', '61012109')
        otro.sudo().write({'partner_id': self.vendedora2.partner_id.id})
        antes += 1   # el saludo de esta segunda clienta
        with self.con_la_espera_de_fabrica():
            with self.assertRaisesRegex(UserError, 'equipo'):
                self.Caso.with_user(self.persona).za_enviar(otro.id, texto_n(2))
        self.assertEqual(len(self.envios()), antes)

    def test_marcar_la_baja_cierra_los_casos_ligados_a_esa_conversacion(self):
        _partner, contacto, conv, _lead, caso = self.con_contacto_distinto('Empresa Cinco', '61012105')
        conv._marcar_no_contactar('Pidió la baja')
        self.assertTrue(contacto.dcasa_no_contactar)
        self.assertEqual(caso.etapa, 'perdido', 'el caso es de la empresa, la baja la dio el contacto')
        self.assertEqual(caso.motivo_perdida, 'no_le_interesa')

    def test_la_palabra_baja_del_cliente_cierra_el_caso(self):
        _partner, contacto, conv, _lead, caso = self.con_contacto_distinto('Empresa Seis', '61012106')
        self.del_cliente(conv, 'BAJA')
        self.assertTrue(contacto.dcasa_no_contactar)
        self.assertEqual(caso.etapa, 'perdido')


# ----------------------------------------------------------------------------------------------------------------
# A2: tope de mensajes DESPUÉS del primero
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestTopeDeInsistencias(FrenosCase):

    def test_la_persona_no_pasa_de_tres_sin_respuesta(self):
        _p, _c, _l, caso, chat = self.contactado()
        with self.peticion_real():
            for n in (2, 3):
                self.assertTrue(self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(n))['enviado'])
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError,
                                    r'Ya le escribiste 3 veces sin respuesta: desc.rtalo o p.salo a llamada'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(4))
        self.assertEqual(len(self.envios()), antes, 'no salió ni el cuarto ni los siguientes')
        with self.assertRaises(UserError):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(5))

    def test_cuando_el_cliente_contesta_se_vuelve_a_poder(self):
        _p, _c, _l, caso, chat = self.contactado()
        for n in (2, 3):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(n))
        self.del_cliente(chat, 'Perdón, estaba ocupada', minutos=5)
        self.assertTrue(self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(4))['enviado'])

    def test_la_cotizacion_la_foto_el_pago_y_la_factura_ni_cuentan_ni_estorban(self):
        _p, _c, _l, caso, chat = self.contactado()
        for n in (2, 3):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(n))
        # Material de cierre (no pasó por ``za_enviar``): responde a un paso del cliente y empieza la cuenta de nuevo.
        self.saliente(chat, autor='vendedora', minutos=3, usuario=self.persona, texto='Aquí tu cotización')
        with freeze_time('2026-12-07 15:10:00'):   # (los mensajes de después llevan una hora posterior al material)
            self.assertTrue(self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(4))['enviado'])
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(5))
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(6))
            with self.assertRaisesRegex(UserError, 'Ya le escribiste 3 veces'):
                self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(7))

    def test_un_agente_tampoco_pasa_de_tres(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)   # suelta el turno
        for n in (2, 3):
            self.Caso._za_enviar(caso.id, texto_n(n), None, self.agente)
        with self.assertRaisesRegex(UserError, 'Ya le escribiste 3 veces'):
            self.Caso._za_enviar(caso.id, texto_n(4), None, self.agente)

    def test_lo_que_escribe_juan_cuenta(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.saliente(chat, autor='bot', minutos=2)
        self.saliente(chat, autor='bot', minutos=3)
        with self.assertRaisesRegex(UserError, 'Ya le escribiste 3 veces'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))

    def test_lo_programado_tambien_cuenta(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.programar(caso, texto_n(2))
        self.programar(caso, texto_n(3))
        with self.assertRaisesRegex(UserError, 'Ya le escribiste 3 veces'):
            self.programar(caso, texto_n(4))

    def test_el_minimo_de_horas_entre_uno_y_otro_si_la_duena_lo_puso(self):
        _p, _c, _l, caso, chat = self.contactado()
        self.za.horas_seguimiento_1 = 24.0
        with self.assertRaisesRegex(UserError, 'Espera'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        with freeze_time('2026-12-08 16:00:00'):   # pasaron más de 24 horas
            self.assertTrue(self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))['enviado'])

    def test_con_el_ajuste_vacio_la_espera_es_la_de_fabrica_y_no_hay_mas_que_esa(self):
        """Vacío ya no es «sin mínimo» (pedido de la dueña, 2026-12-10): son las 48 horas de fábrica. Aquí las pruebas
        la apagan para probar el tope; esta la enciende para ver que el servidor sí la exige."""
        _p, _c, _l, caso, chat = self.contactado()
        self.assertFalse(self.za.horas_seguimiento_1)
        with self.con_la_espera_de_fabrica(), self.assertRaisesRegex(UserError, 'Espera hasta'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        self.assertTrue(self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))['enviado'],
                        'y con la espera apagada (lo normal en estas pruebas) no hay mínimo')


# ----------------------------------------------------------------------------------------------------------------
# M1: el doble clic se compara con el texto que dejó la guardia
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElDobleClicConGuardiaQueReescribe(FrenosCase):

    def setUp(self):
        super().setUp()
        self.guardia.side_effect = lambda texto, *a, **k: {
            'ok': True, 'texto': texto.replace('😀', '').replace('¡¡', '¡').replace('!!', '!').strip() + ' + ITBMS',
            'quitado': ['emoji'], 'avisos': [], 'causa': None}

    def test_un_reintento_del_primer_mensaje_no_sale_dos_veces(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Doble Primero', '61012301')
        primero = self.Caso.with_user(self.persona).za_enviar(caso.id, '¡¡Hola 😀 mira esta cama!!')
        otra_vez = self.Caso.with_user(self.persona).za_enviar(caso.id, '¡¡Hola 😀 mira esta cama!!')
        self.assertFalse(primero['ya_estaba'])
        self.assertTrue(otra_vez['ya_estaba'])
        self.assertEqual(len(self.salieron('mira esta cama')), 1)

    def test_un_reintento_de_un_mensaje_de_seguimiento_no_sale_dos_veces(self):
        _p, _c, _l, caso, chat = self.conversando('Doble Seguimiento', '61012302')
        primero = self.Caso.with_user(self.persona).za_enviar(caso.id, '¡¡Mira 😀 esta otra cama!!')
        otra_vez = self.Caso.with_user(self.persona).za_enviar(caso.id, '¡¡Mira 😀 esta otra cama!!')
        self.assertFalse(primero['ya_estaba'])
        self.assertTrue(otra_vez['ya_estaba'])
        self.assertEqual(len(self.salieron('esta otra cama')), 1)

    def test_ya_salio_reconoce_el_texto_limpio_para_la_rafaga_y_el_cierre(self):
        _p, _c, _l, caso, chat = self.conversando('Doble Cierre', '61012303')
        self.Caso.with_user(self.persona).za_enviar(caso.id, '¡¡Mira 😀 la tercera cama!!')
        self.assertTrue(self.Caso._za_ya_salio(chat, '¡¡Mira 😀 la tercera cama!!', self.persona))
        self.assertFalse(self.Caso._za_ya_salio(chat, 'Otra cosa distinta', self.persona))
        self.assertFalse(self.Caso._za_ya_salio(chat, '¡¡Mira 😀 la tercera cama!!', self.persona2),
                         'es de otra persona')


# ----------------------------------------------------------------------------------------------------------------
# M3: el reintento de lo «por enviar» vuelve a pasar los frenos
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestReintentosDeEnvio(FrenosCase):

    def con_el_worker_caido(self):
        """El siguiente envío no sale (queda «por enviar»); devuelve cómo volver a ponerlo bien."""
        bueno = self.worker.side_effect
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': False, 'error': 'caído'}, 502)
        return bueno

    def por_enviar(self):
        _p, _c, _l, caso, chat = self.conversando('Reintento', '61012401')
        bueno = self.con_el_worker_caido()
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, 'Mensaje que no alcanzó a salir de verdad')
        self.assertFalse(res['enviado'])
        mensaje = self.Mensaje.sudo().browse(res['mensaje']['id'])
        self.assertEqual(mensaje.estado_envio, 'por_enviar')
        self.worker.side_effect = bueno
        return caso, chat, mensaje

    def reintentar(self):
        with freeze_time('2026-12-07 15:30:00'), self.peticion_real():
            return self.Mensaje._cron_reintentar_envios()

    def test_sin_frenos_el_reintento_lo_manda(self):
        _caso, _chat, mensaje = self.por_enviar()
        self.reintentar()
        self.assertEqual(mensaje.estado_envio, 'enviado')

    def test_si_la_zona_se_pauso_el_reintento_no_lo_manda(self):
        _caso, chat, mensaje = self.por_enviar()
        self.za._pausar(self.persona)
        antes = len(self.envios())
        self.reintentar()
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertEqual(len(self.envios()), antes)
        self.assertIn('pausada', mensaje.error_envio)

    def test_si_el_cliente_pidio_que_no_le_escriban_el_reintento_no_lo_manda(self):
        caso, _chat, mensaje = self.por_enviar()
        caso.partner_id.sudo().dcasa_no_contactar = True
        antes = len(self.envios())
        self.reintentar()
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertEqual(len(self.envios()), antes)

    def test_si_el_caso_ya_se_cerro_el_reintento_no_lo_manda(self):
        caso, _chat, mensaje = self.por_enviar()
        caso.sudo().write({'etapa': 'perdido', 'perdido_en': fields.Datetime.now()})
        antes = len(self.envios())
        self.reintentar()
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertEqual(len(self.envios()), antes)


# ----------------------------------------------------------------------------------------------------------------
# M4 / M7 / lo bajo: el WhatsApp de seguimiento apagado, quien ya compró, el equipo, [CONFIRMAR…]
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestOtrosFrenosAlEnviar(FrenosCase):

    def test_con_el_whatsapp_de_seguimiento_apagado_el_chat_abierto_tampoco_envia(self):
        _p, _c, _l, caso, chat = self.conversando()
        self.ajustes.qr_seguimiento_activo = False
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'apagado'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        self.assertEqual(len(self.envios()), antes)

    def test_con_el_puente_desconectado_el_chat_abierto_tampoco_envia(self):
        _p, _c, _l, caso, chat = self.conversando()
        self.salud.return_value = SALUD_QR_CAIDO
        with self.assertRaisesRegex(UserError, 'no está conectado'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))

    def test_quien_ya_compro_no_recibe_mensajes_de_la_zona(self):
        partner, _c, _l, caso = self.cliente_de_la_zona('Ya Compro', '61012501')
        with patch.object(type(self.env['res.partner']), '_dcasa_conv_ya_compro', return_value=True):
            se_puede, por_que, _cuando = caso._estado_de_contacto()[caso.id]
            self.assertFalse(se_puede)
            self.assertIn('compr', por_que)
            antes = len(self.envios())
            with self.assertRaisesRegex(UserError, 'compr'):
                self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
            self.assertEqual(len(self.envios()), antes)
        self.assertTrue(self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)['enviado'], 'y sin eso, sí')

    def test_a_un_empleado_con_caso_abierto_no_se_le_escribe(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Empleado Con Caso', '61012502')
        caso.sudo().write({'partner_id': self.vendedora2.partner_id.id})
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'equipo'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        self.assertEqual(len(self.envios()), antes)

    def test_un_texto_con_marcadores_sin_completar_no_sale(self):
        _p, _c, _l, caso, chat = self.conversando()
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, r'Falta completar: .*CONFIRMAR'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Te queda en [CONFIRMAR: precio] con envío')
        with self.assertRaisesRegex(UserError, 'Falta completar'):
            self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola [confirmar] ¿sí?')
        self.assertEqual(len(self.envios()), antes)

    def test_un_enlace_con_un_dato_tapado_no_sale(self):
        """«[número]» y «[correo]» son lo que se le tapa al agente al LEER un chat: copiados en un mensaje romperían el
        enlace del cliente (2026-12-10)."""
        _p, _c, _l, caso, chat = self.conversando()
        antes = len(self.envios())
        for roto in ('Mira https://dcasapty.com/shop/cama-full-beige-[número]', 'Escríbeme a [correo] por favor'):
            with self.assertRaisesRegex(UserError, 'Falta completar'):
                self.Caso.with_user(self.persona).za_enviar(caso.id, roto)
        self.assertEqual(len(self.envios()), antes)

    def test_la_guardia_sabe_que_escribe_un_agente_aunque_sea_de_gerencia(self):
        _p, _c, _l, caso, chat = self.conversando()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)   # suelta el turno
        gerencia_ia = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'IA de Gerencia', 'login': 'ia_gerencia_frenos',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('dcasa_brian.group_agente_ia').id,
                                  self.env.ref('sales_team.group_sale_manager').id])]})
        self.assertTrue(gerencia_ia._brian_es_agente())
        self.Caso._za_enviar(caso.id, texto_n(2), None, gerencia_ia)
        self.assertEqual(self.guardia.call_args.kwargs['autor'], 'agente')
        self.Caso.with_user(self.gerente).za_devolver_al_asistente(caso.id)
        self.Caso._za_enviar(caso.id, texto_n(3), None, self.gerente)
        self.assertEqual(self.guardia.call_args.kwargs['autor'], 'persona')


# ----------------------------------------------------------------------------------------------------------------
# Textos de avisos (⚠2, ⚠3, ⚠4)
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestTextosDeAvisos(FrenosCase):

    def test_un_cliente_te_espera_en_un_chat_de_la_zona_no_dice_toca_atender(self):
        _p, _c, _l, caso, chat = self.conversando()
        texto = chat._texto_espera(10, True)
        self.assertNotIn('Atender', texto)
        self.assertIn('CRM › Zona de Ataque', texto)
        self.assertIn('WhatsApp de seguimiento', texto)
        otro = chat._texto_espera(10, False)
        self.assertNotIn('Atender', otro)

    def test_el_titulo_de_la_tarea_no_lleva_parentesis_dobles(self):
        _p, _c, _l, caso, chat = self.conversando('Tarea Titulo', '61012601')
        chat._pasar_a_vendedora('Quiere hablar con alguien')
        tarea = self.env['mail.activity'].sudo().search([('res_model', '=', 'dcasa.conversacion'),
                                                         ('res_id', '=', chat.id)], limit=1)
        self.assertEqual(tarea.summary, 'Atender a Tarea Titulo · WhatsApp de seguimiento')

    def test_al_cliente_que_volvio_por_el_oficial_lo_atiende_la_zona(self):
        _p, conv, _l, caso, chat = self.contactado('Oficial Texto', '61012602')
        self.del_cliente(conv, 'Necesito hablar con una persona', minutos=10)
        resultado = conv._pasar_a_vendedora('Quiere hablar con alguien')
        # Desde el 2026-12-17 (decisión de la dueña) se queda en la Zona: la tarea es para su persona, no para ventas.
        self.assertIn('ya avisé a una persona', resultado['texto_para_el_cliente'])
        tarea = self.env['mail.activity'].sudo().search([('res_model', '=', 'dcasa.conversacion'),
                                                         ('res_id', '=', conv.id)], limit=1)
        self.assertEqual(tarea.summary, 'Atender a Oficial Texto · WhatsApp oficial')
        self.assertEqual(tarea.user_id, caso.espera_persona_a_id)
        self.assertTrue(caso.espera_persona_a_id.has_group('dcasa_zona_ataque.group_za_persona'))

    def test_la_linea_del_sistema_no_lleva_el_celular_completo(self):
        partner, conv, _lead = self.cliente('Sin Celular En La Linea', '61012603', horas=30)
        self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(partner, SALUDO, 'manual', origen=conv)
        avisos = self.Mensaje.sudo().search([('conversacion_id', '=', conv.id), ('tipo', '=', 'aviso')])
        linea = avisos.filtered(lambda m: 'siguió a este cliente' in (m.texto or ''))
        self.assertTrue(linea)
        self.assertNotIn('61012603', linea.texto)
        self.assertNotIn('+507', linea.texto)


# ----------------------------------------------------------------------------------------------------------------
# La baja dicha con otras palabras
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestLaBajaConOtrasPalabras(BaseCase):

    def test_otras_formas_de_pedir_la_baja_tambien_cuentan(self):
        for texto in ('Bájenme de la lista', 'bajame de la lista por favor', 'Sáquenme de su lista',
                      'sacame de la lista', 'Unsubscribe', 'quiero cancelar la suscripción',
                      'cancelen mi suscripcion'):
            with self.subTest(texto=texto):
                self.assertTrue(H.pide_no_contactar(texto))

    def test_sin_falsos_positivos(self):
        for texto in ('Bájame el precio de la lista de precios', 'baja el precio de la cama', 'la lista de bodas',
                      'Quiero suscribirme a las ofertas', 'me gustaría ver la lista de camas', 'bajamos de la lista'):
            with self.subTest(texto=texto):
                self.assertFalse(H.pide_no_contactar(texto))
