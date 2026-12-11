"""La firma de un asistente de IA nunca llega al cliente (decisión de la dueña, 2026-12-11, tanda 5).

«Stacy» (el bot de Avalon), «Claude», «Grok» y «Claude Duet» firman SOLO el chat interno de Odoo; ante el cliente firma
siempre Hillary. Si el nombre de pila que saldría coincide (sin mayúsculas ni tildes) con una firma del chat interno
(``dcasa_brian``: las de fábrica más el ajuste ``dcasa_brian.firmas_chat_interno_extra``), no se usa y se cae al
respaldo («Firma de la Zona»). Todo lo que le llega al cliente pasa por ``dcasa.za.caso._za_firma_de``: aquí se prueba
el saludo, el envío masivo, ``ver_caso``, la tarjeta, la llave ``zona.firma`` de Juan y las propuestas de Sofía.
"""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.tests import BaseCase, new_test_user, tagged

from .common import AHORA, ZaCase
from .comun_agentes_za import AgenteZaCase

FIRMAS = ('Claude', 'Grok', 'Claude Duet', 'Stacy')
PARAMETRO_EXTRA = 'dcasa_brian.firmas_chat_interno_extra'


@tagged('post_install', '-at_install')
class TestEsFirmaDeAsistente(BaseCase):

    def test_las_de_fabrica_se_reconocen_sin_mayusculas_ni_tildes(self):
        for nombre in ('Stacy', 'STACY', 'stacy', 'Claude', 'CLAUDE', 'Cláude', 'Grok', 'grok', 'Claude Duet',
                       'claude  duet', 'CLAUDE DUET', ' Stacy '):
            self.assertTrue(R.es_firma_de_asistente(nombre, FIRMAS), nombre)

    def test_un_nombre_que_solo_se_parece_no_cuenta(self):
        for nombre in ('Hillary', 'Pamela', 'Claudia', 'Stacyana', 'Stac', 'Grokk', 'Duet', 'Claudette',
                       'Hillary-Hark'):
            self.assertFalse(R.es_firma_de_asistente(nombre, FIRMAS), nombre)

    def test_sin_nombre_o_sin_firmas_nada_se_bloquea(self):
        for vacio in (None, False, '', '   ', '()'):
            self.assertFalse(R.es_firma_de_asistente(vacio, FIRMAS), repr(vacio))
        self.assertFalse(R.es_firma_de_asistente('Stacy', ()))
        self.assertFalse(R.es_firma_de_asistente('Stacy', None))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaFirmaDeUnAsistenteNuncaLlegaAlCliente(ZaCase):
    FIRMA_POR_USUARIO = True

    def setUp(self):
        super().setUp()
        self.za.firma_de_la_zona = 'Hillary'

    def abrir_caso(self, persona=None, vendedora=None, nombre='Asistente Prueba', celular='61009601'):
        p, c, le = self.cliente(nombre, celular, temperatura=CRM.CALIENTE, horas=30)
        le.user_id = vendedora or self.vendedora2
        return self.pasar(p, c, le, persona=persona or self.persona)

    def nuevo_agente(self, nombre, login):
        return new_test_user(self.env, login=login, name=nombre,
                             groups='base.group_user,dcasa_zona_ataque.group_za_agente')

    def tomar(self, caso, usuario, minutos=15):
        caso.sudo().write({'reclamado_por': usuario.id,
                           'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=minutos)})

    # --- Quién firma ---------------------------------------------------------------------------------

    def test_una_persona_que_se_llama_como_un_asistente_no_firma_con_ese_nombre(self):
        for n, nombre in enumerate(('Stacy Zona', 'stacy zona', 'CLAUDE Pérez', 'Cláude López', 'Grok', 'Claude Duet')):
            self.persona.name = nombre
            caso = self.abrir_caso(nombre=f'Cliente Asistente {n}', celular=f'6100961{n}')
            self.assertEqual(caso.firma, 'Hillary', nombre)
            self.assertIn("Soy Hillary de D'CASA", caso._za_saludo(), nombre)
            self.assertNotIn(nombre.split()[0], caso._za_saludo(), nombre)

    def test_un_agente_de_ia_con_nombre_de_asistente_tampoco_firma(self):
        for n, (nombre, login) in enumerate((('Grok-Hark', 'za_grok_hark'), ('Claude-Hark', 'za_claude_hark'),
                                             ('Stacy-Hark', 'za_stacy_hark'))):
            agente = self.nuevo_agente(nombre, login)
            caso = self.abrir_caso(nombre=f'Cliente Agente {n}', celular=f'6100962{n}')
            self.tomar(caso, agente)
            self.assertEqual(caso.firma, 'Hillary', nombre)
            self.assertEqual(caso._za_firma_de(para=agente), ('Hillary', True), nombre)
            self.assertIn("Soy Hillary de D'CASA", caso._za_saludo(agente))

    def test_las_firmas_que_se_suman_en_el_ajuste_del_chat_interno_tambien_se_bloquean(self):
        self.persona.name = 'Duendi Zona'
        antes = self.abrir_caso(nombre='Antes Extra', celular='61009631')
        self.assertEqual(antes.firma, 'Duendi', 'sin el ajuste es una persona cualquiera')
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_EXTRA, 'Avalon Bot, duendi')
        despues = self.abrir_caso(nombre='Despues Extra', celular='61009632')
        self.assertEqual(despues.firma, 'Hillary')
        self.assertIn("Soy Hillary de D'CASA", despues._za_saludo())

    def test_el_nombre_entero_del_usuario_tambien_cuenta(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_EXTRA, 'Ana Bot')
        self.persona.name = 'Ana Bot'
        self.assertEqual(self.abrir_caso(nombre='Nombre Entero', celular='61009641').firma, 'Hillary')

    def test_un_nombre_que_solo_se_parece_a_una_firma_firma_normal(self):
        for n, nombre in enumerate(('Stacyana Pérez', 'Claudia Zona', 'Duet Zona')):
            self.persona.name = nombre
            caso = self.abrir_caso(nombre=f'Cliente Parecido {n}', celular=f'6100965{n}')
            self.assertEqual(caso.firma, nombre.split()[0], nombre)

    def test_las_personas_de_siempre_siguen_firmando_con_su_nombre(self):
        caso = self.abrir_caso(persona=self.persona)
        self.assertEqual(caso.firma, 'Pamela')
        otra = self.abrir_caso(persona=self.persona2, nombre='Otra Persona', celular='61009661')
        self.assertEqual(otra.firma, 'Pilar')

    # --- El respaldo ---------------------------------------------------------------------------------

    def test_si_el_respaldo_tambien_es_de_un_asistente_firma_la_vendedora_original(self):
        self.persona.name = 'Stacy Zona'
        self.za.firma_de_la_zona = 'Claude'
        caso = self.abrir_caso(vendedora=self.vendedora2)
        self.assertEqual(caso.firma, 'Luisa')
        self.za.firma_de_la_zona = 'Claude Duet'
        self.env.invalidate_all()
        self.assertEqual(caso.firma, 'Luisa')

    def test_sin_respaldo_bueno_ni_vendedora_firma_el_equipo_y_el_saludo_no_dice_soy(self):
        self.persona.name = 'Stacy Zona'
        self.za.firma_de_la_zona = 'Grok'
        p, c, le = self.cliente('Sin Nadie Asistente', '61009671', temperatura=CRM.CALIENTE, horas=30)
        le.user_id = False
        caso = self.pasar(p, c, le, persona=self.persona)
        self.assertIn('equipo', caso.firma.lower())
        self.assertNotIn('Stacy', caso.firma)
        self.assertNotIn('Soy ', caso._za_saludo())
        self.assertIn("Te escribimos de D'CASA", caso._za_saludo())

    def test_con_el_interruptor_apagado_la_firma_de_respaldo_de_un_asistente_tampoco_sale(self):
        self.za.firma_por_usuario = False
        self.za.firma_de_la_zona = 'Stacy'
        caso = self.abrir_caso(vendedora=self.vendedora2)
        self.assertEqual(caso.firma, 'Luisa')

    # --- Todo lo que le llega al cliente o a Juan -----------------------------------------------------

    def test_el_envio_masivo_firma_hillary(self):
        self.persona.name = 'Stacy Zona'
        caso = self.abrir_caso(nombre='Lote Asistente', celular='61009681')
        self.assertEqual(self.env['dcasa.za.lote']._valores_de(caso)['firma'], "Hillary de D'CASA")

    def test_la_llave_de_la_zona_que_se_le_manda_a_juan_lleva_hillary(self):
        self.persona.name = 'Claude Zona'
        caso = self.abrir_caso(nombre='Llave Asistente', celular='61009682')
        self.assertEqual(self.Conversacion._za_llave_zona(caso)['firma'], 'Hillary')
        agente = self.nuevo_agente('Grok-Hark', 'za_grok_llave')
        self.tomar(caso, agente)
        self.assertEqual(self.Conversacion._za_llave_zona(caso)['firma'], 'Hillary')

    def test_la_tarjeta_de_la_pantalla_dice_que_escribes_como_hillary(self):
        self.persona.name = 'Stacy Zona'
        caso = self.abrir_caso(nombre='Tarjeta Asistente', celular='61009683')
        self.assertEqual(self.Caso.with_user(self.persona).za_tarjeta(caso.id)['firma'], 'Hillary')
        self.assertEqual(self.Caso.with_user(self.persona2).za_tarjeta(caso.id)['firma'], 'Pilar',
                         'una persona que no es un asistente sigue firmando con su nombre')

    def test_la_propuesta_de_sofia_de_la_cola_de_la_zona_sale_firmada_por_hillary(self):
        self.persona.name = 'Stacy Zona'
        self.persona2.name = 'Claude Zona'
        partner, _conv, _lead = self.cliente('Cola Asistente', '61009684', horas=30, estado='humano', autor='cliente')
        self.revisar()
        caso = self.Caso.sudo().search([('partner_id', '=', partner.id)], limit=1)
        self.assertTrue(caso, 'sin vendedora que lo atienda, pasa a la Zona')
        propuestas = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuestas.cola, 'ataque')
        for quien in (self.gerente, self.persona, self.persona2):
            texto = self.Sofia._texto(propuestas, quien)
            self.assertIn("Soy Hillary de D", texto, quien.name)
            self.assertNotIn('Stacy', texto)
            self.assertNotIn('Claude', texto)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestVerCasoNoDiceLaFirmaDeUnAsistente(AgenteZaCase):
    FIRMA_POR_USUARIO = True

    def test_ver_caso_y_la_cola_dicen_hillary_aunque_el_agente_se_llame_como_un_asistente(self):
        self.za.firma_de_la_zona = 'Hillary'
        self.agente_zona.name = 'Stacy-Hark'
        _p, _c, _l, caso = self.caso_de('Ver Asistente', '61009691')
        ficha = self.bien(self.agente_zona, 'ver_caso', {'caso_id': caso.id})['caso']
        self.assertEqual(ficha['firma_con_que_se_escribe'], 'Hillary')
        cola = self.bien(self.agente_zona, 'cola_de_ataque')['casos']
        self.assertEqual([c['firma_con_que_se_escribe'] for c in cola if c['caso_id'] == caso.id], ['Hillary'])

    def test_un_agente_con_otro_nombre_ve_el_suyo(self):
        self.za.firma_de_la_zona = 'Hillary'
        self.agente_zona.name = 'Hillary-Hark'
        _p, _c, _l, caso = self.caso_de('Ver Hillary', '61009692')
        ficha = self.bien(self.agente_zona, 'ver_caso', {'caso_id': caso.id})['caso']
        self.assertEqual(ficha['firma_con_que_se_escribe'], 'Hillary')
        self.agente_zona.name = 'Marcial-Hark'
        self.env.invalidate_all()
        ficha = self.bien(self.agente_zona, 'ver_caso', {'caso_id': caso.id})['caso']
        self.assertEqual(ficha['firma_con_que_se_escribe'], 'Marcial')
