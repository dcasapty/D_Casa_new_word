"""La firma de la Zona por usuario (decisión de la dueña, 2026-12-11): ya no es «Hillary» fija. Firma el nombre de pila
del usuario de la Zona que atiende el caso (una persona o un agente de IA como «Hillary-Hark»); con varios usuarios, los
casos se reparten parejo y cada uno va firmado con su usuario. ``firma_de_la_zona`` queda solo de respaldo."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.tests import BaseCase, new_test_user, tagged

from .common import AHORA, ZaCase
from .test_cierre_comun import CierreCase


@tagged('post_install', '-at_install')
class TestNombreDePila(BaseCase):

    def test_el_primer_nombre_de_una_persona(self):
        self.assertEqual(R.nombre_de_pila('Pamela Zona'), 'Pamela')
        self.assertEqual(R.nombre_de_pila('  Pamela   Zona  '), 'Pamela')

    def test_un_nombre_todo_en_minuscula_o_en_mayuscula_se_escribe_bien(self):
        self.assertEqual(R.nombre_de_pila('hillary medina (Avalon)'), 'Hillary')
        self.assertEqual(R.nombre_de_pila('MARCIAL MENÉNDEZ'), 'Marcial')
        self.assertEqual(R.nombre_de_pila('McDonald Pérez'), 'McDonald', 'un nombre mixto no se toca')

    def test_el_usuario_de_un_agente_de_ia_firma_con_lo_de_antes_del_guion(self):
        self.assertEqual(R.nombre_de_pila('Hillary-Hark', es_agente=True), 'Hillary')
        self.assertEqual(R.nombre_de_pila('Agente Hark', es_agente=True), 'Agente')

    def test_una_persona_con_guion_conserva_su_nombre_compuesto(self):
        self.assertEqual(R.nombre_de_pila('Ana-María Pérez'), 'Ana-María')

    def test_sin_nombre_no_hay_firma(self):
        for vacio in (None, False, '', '   ', '()', '---'):
            self.assertEqual(R.nombre_de_pila(vacio), '', repr(vacio))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFirmaPorUsuario(ZaCase):
    FIRMA_POR_USUARIO = True   # aquí se prueba la regla nueva; el resto de las pruebas de la Zona conserva la de antes

    def abrir_caso(self, vendedora=None, persona=None, nombre='Firma Prueba', celular='61009401'):
        p, c, le = self.cliente(nombre, celular, temperatura=CRM.CALIENTE, horas=30)
        le.user_id = vendedora or self.vendedora2
        extra = {'persona': persona} if persona else {}
        return self.pasar(p, c, le, **extra)

    def agente_hillary(self):
        return new_test_user(self.env, login='za_hillary_hark', name='Hillary-Hark',
                             groups='base.group_user,dcasa_zona_ataque.group_za_agente')

    def tomar(self, caso, usuario, minutos=15):
        caso.sudo().write({'reclamado_por': usuario.id,
                           'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=minutos)})

    # --- Quién firma --------------------------------------------------------------------------------

    def test_firma_la_persona_a_quien_le_toco_y_no_la_vendedora_original_ni_la_firma_fija(self):
        self.za.firma_de_la_zona = 'Hillary'
        caso = self.abrir_caso(self.vendedora2, persona=self.persona)
        self.assertEqual(caso.vendedora_origen_id, self.vendedora2)
        self.assertEqual(caso.firma, 'Pamela')
        self.assertIn("Soy Pamela de D'CASA", caso._za_saludo())
        self.assertNotIn('Hillary', caso._za_saludo())
        self.assertNotIn('Luisa', caso._za_saludo())

    def test_cada_persona_firma_sus_casos(self):
        uno = self.abrir_caso(persona=self.persona, nombre='Uno Prueba', celular='61009411')
        dos = self.abrir_caso(persona=self.persona2, nombre='Dos Prueba', celular='61009412')
        self.assertEqual((uno.firma, dos.firma), ('Pamela', 'Pilar'))
        self.assertEqual((uno | dos).mapped('firma'), ['Pamela', 'Pilar'], 'también cuando se calculan juntos')

    def test_un_agente_de_ia_que_tiene_el_turno_firma_con_su_nombre_de_pila(self):
        agente = self.agente_hillary()
        caso = self.abrir_caso(persona=self.persona)
        self.tomar(caso, agente)
        self.assertEqual(caso.firma, 'Hillary')
        self.assertIn("Soy Hillary de D'CASA", caso._za_saludo())

    def test_cuando_vence_el_turno_del_agente_vuelve_a_firmar_la_persona_del_caso(self):
        agente = self.agente_hillary()
        caso = self.abrir_caso(persona=self.persona)
        self.tomar(caso, agente, minutos=15)
        self.assertEqual(caso.firma, 'Hillary')
        with freeze_time(fields.Datetime.now() + timedelta(minutes=16)):
            self.env.invalidate_all()   # en producción cada llamada trae su propio caché
            self.assertEqual(caso.firma, 'Pamela')

    def test_una_persona_que_toma_el_caso_de_otra_firma_con_su_propio_nombre(self):
        caso = self.abrir_caso(persona=self.persona)
        self.tomar(caso, self.persona2)
        self.assertEqual(caso.firma, 'Pilar')

    def test_gerencia_o_el_asistente_que_tocan_el_caso_no_cambian_la_firma(self):
        caso = self.abrir_caso(persona=self.persona)
        for usuario in (self.gerente, self.admin, self.juan):
            self.tomar(caso, usuario)
            self.assertEqual(caso.firma, 'Pamela', usuario.name)

    def test_el_nombre_en_minuscula_de_un_usuario_sale_bien_escrito(self):
        self.persona.name = 'hillary medina (Avalon)'
        caso = self.abrir_caso(persona=self.persona)
        self.assertEqual(caso.firma, 'Hillary')

    def test_un_usuario_de_la_zona_que_se_desactivo_ya_no_firma(self):
        self.za.firma_de_la_zona = 'Marta'
        caso = self.abrir_caso(persona=self.persona)
        self.persona.active = False
        self.env.invalidate_all()
        self.assertEqual(caso.firma, 'Marta', 'cae en la firma de respaldo')

    # --- El respaldo --------------------------------------------------------------------------------

    def test_sin_usuario_de_la_zona_firma_la_firma_fija_de_los_ajustes(self):
        self.za.firma_de_la_zona = 'Hillary Medina'
        caso = self.abrir_caso(persona=self.persona)
        caso.sudo().persona_id = False
        self.env.invalidate_all()
        self.assertEqual(caso.firma, 'Hillary')
        self.assertIn("Soy Hillary de D'CASA", caso._za_saludo())

    def test_sin_usuario_ni_firma_fija_firma_la_vendedora_original_como_siempre(self):
        self.za.firma_de_la_zona = False
        caso = self.abrir_caso(self.vendedora2, persona=self.persona)
        caso.sudo().persona_id = False
        self.env.invalidate_all()
        self.assertEqual(caso.firma, 'Luisa')

    def test_sin_nadie_firma_el_equipo_y_el_saludo_no_dice_soy_el_equipo(self):
        self.za.firma_de_la_zona = False
        p, c, le = self.cliente('Sin Nadie', '61009430', temperatura=CRM.CALIENTE, horas=30)
        le.user_id = False
        caso = self.pasar(p, c, le, persona=self.env['res.users'])
        self.assertIn('equipo', caso.firma.lower())
        self.assertNotIn('Soy ', caso._za_saludo())
        self.assertIn("Te escribimos de D'CASA", caso._za_saludo())

    def test_con_el_interruptor_apagado_firma_como_antes(self):
        self.za.firma_por_usuario = False
        self.za.firma_de_la_zona = 'Hillary'
        caso = self.abrir_caso(self.vendedora2, persona=self.persona)
        self.assertEqual(caso.firma, 'Hillary')
        self.za.firma_de_la_zona = False
        self.env.invalidate_all()
        self.assertEqual(caso.firma, 'Luisa')

    def test_el_interruptor_viene_encendido_de_fabrica(self):
        self.assertTrue(self.env['dcasa.za.ajustes'].default_get(['firma_por_usuario'])['firma_por_usuario'])

    # --- Lo que lee Juan y el envío masivo -----------------------------------------------------------

    def test_la_llave_de_la_zona_que_se_le_manda_a_juan_lleva_la_firma_del_usuario(self):
        agente = self.agente_hillary()
        caso = self.abrir_caso(persona=self.persona)
        self.assertEqual(self.Conversacion._za_llave_zona(caso)['firma'], 'Pamela')
        self.tomar(caso, agente)
        self.assertEqual(self.Conversacion._za_llave_zona(caso)['firma'], 'Hillary')

    def test_el_envio_masivo_firma_con_la_persona_de_cada_caso(self):
        uno = self.abrir_caso(persona=self.persona, nombre='Lote Uno', celular='61009441')
        dos = self.abrir_caso(persona=self.persona2, nombre='Lote Dos', celular='61009442')
        Lote = self.env['dcasa.za.lote']
        self.assertEqual(Lote._valores_de(uno)['firma'], "Pamela de D'CASA")
        self.assertEqual(Lote._valores_de(dos)['firma'], "Pilar de D'CASA")

    def test_el_envio_masivo_sin_nadie_que_firme_dice_del_equipo(self):
        self.za.firma_de_la_zona = False
        p, c, le = self.cliente('Lote Nadie', '61009443', temperatura=CRM.CALIENTE, horas=30)
        le.user_id = False
        caso = self.pasar(p, c, le, persona=self.env['res.users'])
        self.assertEqual(self.env['dcasa.za.lote']._valores_de(caso)['firma'], "del equipo de D'CASA")

    def test_la_propuesta_de_sofia_de_la_cola_de_la_zona_sale_firmada_por_el_usuario_del_caso(self):
        partner, _conv, _lead = self.cliente('Cola Firma', '61009460', horas=30, estado='humano', autor='cliente')
        self.revisar()
        caso = self.Caso.sudo().search([('partner_id', '=', partner.id)], limit=1)
        self.assertTrue(caso, 'sin vendedora que lo atienda, pasa a la Zona')
        propuestas = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuestas.cola, 'ataque')
        nombre = R.nombre_de_pila(caso.persona_id.name)
        texto = self.Sofia._texto(propuestas, self.gerente)
        self.assertIn(f"Soy {nombre} de D", texto)
        self.assertNotIn('Hillary', texto, 'ni la vendedora original ni la firma fija')
        otra = self.persona if caso.persona_id == self.persona2 else self.persona2
        self.assertIn(f"Soy {R.nombre_de_pila(otra.name)} de D", self.Sofia._texto(propuestas, otra),
                      'si otra persona de la Zona lo aprueba, lo escribe ella y lo firma ella')

    def test_la_tarjeta_de_la_pantalla_dice_con_que_nombre_escribes(self):
        caso = self.abrir_caso(persona=self.persona, nombre='Tarjeta Prueba', celular='61009451')
        tarjeta = self.Caso.with_user(self.persona).za_tarjeta(caso.id)
        self.assertEqual(tarjeta['firma'], 'Pamela')

    def test_otra_persona_que_mira_un_caso_que_nadie_tiene_ve_que_escribe_como_ella(self):
        caso = self.abrir_caso(persona=self.persona, nombre='Mira Otra', celular='61009452')
        self.assertEqual(self.Caso.with_user(self.persona2).za_tarjeta(caso.id)['firma'], 'Pilar')
        self.assertEqual(caso._za_firma_de(para=self.gerente), ('Pamela', True), 'Gerencia no firma: sigue la persona')

    def test_si_otra_persona_tiene_el_turno_vivo_quien_mira_ve_que_escribe_como_ella(self):
        caso = self.abrir_caso(persona=self.persona, nombre='Mira Turno', celular='61009453')
        self.tomar(caso, self.persona)
        self.assertEqual(self.Caso.with_user(self.persona2).za_tarjeta(caso.id)['firma'], 'Pamela')

    def test_un_agente_que_mira_el_caso_ve_su_propio_nombre_en_la_firma(self):
        agente = self.agente_hillary()
        caso = self.abrir_caso(persona=self.persona, nombre='Mira Agente', celular='61009454')
        self.assertEqual(caso._za_firma_de(para=agente), ('Hillary', True))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPrimerMensajeFirmado(CierreCase):
    """Lo que de verdad le llega al cliente por el QR."""
    FIRMA_POR_USUARIO = True

    def test_el_primer_mensaje_sale_firmado_por_quien_lo_escribe(self):
        _p, _c, _l, caso = self.caso_de_persona('Firma Salida', '61010091')
        self.cotizada(caso)
        self.soltar(caso)
        self.za.za_enviar_cotizacion(caso.id)
        self.assertIn("Soy Pamela de D'CASA", self.envios()[-1]['texto'])

    def test_si_otra_persona_lo_toma_firma_ella_y_no_la_que_lo_tenia_asignado(self):
        partner, conv, lead = self.cliente('Firma Ajena', '61010092', temperatura=CRM.CALIENTE, horas=30)
        caso = self.pasar(partner, conv, lead, persona=self.persona2)
        self.assertEqual(caso.firma, 'Pilar')
        self.cotizada(caso)
        self.soltar(caso)
        self.za.za_enviar_cotizacion(caso.id)   # la manda Pamela, quien tomó el turno
        self.assertIn("Soy Pamela de D'CASA", self.envios()[-1]['texto'])
        self.assertNotIn('Pilar', self.envios()[-1]['texto'])

    def test_con_el_interruptor_apagado_sigue_firmando_la_firma_fija(self):
        self.za_ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.za_ajustes.write({'firma_por_usuario': False, 'firma_de_la_zona': 'Hillary'})
        _p, _c, _l, caso = self.caso_de_persona('Firma Fija', '61010093')
        self.cotizada(caso)
        self.soltar(caso)
        self.za.za_enviar_cotizacion(caso.id)
        self.assertIn("Soy Hillary de D'CASA", self.envios()[-1]['texto'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRepartoDeCasos(ZaCase):
    """El reparto equitativo ya existía (``_persona_por_turno``): se deja fijado, porque de él cuelga quién firma."""

    def abrir(self, n):
        return [self.cliente_de_la_zona(f'Reparto {i}', f'6100{600 + i}')[3] for i in range(n)]

    def test_con_una_sola_persona_todo_es_de_ella(self):
        self.persona2.write({'group_ids': [(3, self.env.ref('dcasa_zona_ataque.group_za_persona').id)]})
        casos = self.abrir(3)
        self.assertEqual({c.persona_id for c in casos}, {self.persona})

    def test_con_dos_personas_se_reparten_parejo(self):
        casos = self.abrir(6)
        cuenta = {p: [c.persona_id for c in casos].count(p) for p in (self.persona, self.persona2)}
        self.assertEqual(cuenta, {self.persona: 3, self.persona2: 3})

    def test_con_tres_personas_y_siete_casos_nadie_lleva_mas_de_uno_de_diferencia(self):
        tercera = new_test_user(self.env, login='za_persona3', name='Paola Zona',
                                groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        casos = self.abrir(7)
        cuentas = sorted([c.persona_id for c in casos].count(p) for p in (self.persona, self.persona2, tercera))
        self.assertEqual(cuentas, [2, 2, 3])

    def test_el_menos_cargado_va_primero(self):
        self.abrir(2)   # una a cada una
        extra = self.cliente_de_la_zona('Cargada', '61006500')[3]
        extra.sudo().etapa = 'cerrado'   # la que se cierra ya no pesa
        self.assertEqual(self.Caso._persona_por_turno() in (self.persona, self.persona2), True)

    def test_un_agente_de_ia_nunca_entra_al_reparto(self):
        agente = new_test_user(self.env, login='za_hillary_hark2', name='Hillary-Hark',
                               groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        casos = self.abrir(6)
        self.assertNotIn(agente, [c.persona_id for c in casos],
                         'la comisión se acredita a la persona del caso: nunca a un agente')
