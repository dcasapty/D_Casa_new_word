"""«Asignar en bloque», los ACUMULADOS, con la Zona instalada (pedido del dueño, 2026-12-20: «esos 6000 casos […] que
nadie le pudo dar seguimiento, pero que Hillary sí les está dando, así que Duet necesita todos los permisos para poder
asignarlos a Hillary y poderles enviar mensajes de forma fácil»).

Los que nadie sigue entran a la cola de la Zona (por turno) o como casos de la persona de la Zona que se elija; el
asistente de IA de Gerencia lo aplica por el MCP con el interruptor encendido y después les manda la plantilla
oficial con la herramienta de siempre. La regla vive en ``dcasa_sofia/models/bloque_acumulados.py``."""
from freezegun import freeze_time

from odoo.addons.dcasa_sofia.models import bloque as B
from odoo.tests import tagged

from .common import AHORA
from .comun_agentes_za import AgenteZaCase

NOMBRE = 'asignar_vendedora_en_bloque'
ACUM = ['acumulados']


class AcumuladosZonaCase(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param(B.PARAM_TRABAJO, '')
        self.ajustes_juan = self.env['dcasa.juan.ajustes'].obtener()

    def huerfano(self, nombre, celular, **kw):
        partner, conv, lead = self.cliente(nombre, celular, horas=24 * 60, **kw)
        lead.user_id = False
        return partner, conv, lead

    def acum(self, usuario=None, **kw):
        return self.Sofia.with_user(usuario or self.gerente)._asignar_en_bloque(tipos=ACUM, **kw)

    def el_caso(self, partner):
        return self.Caso.sudo().search([('partner_id', '=', partner.id)], order='id desc', limit=1)

    def canal_interno(self):
        Canal = self.env['discuss.channel'].sudo()
        return Canal.search([('name', '=ilike', 'Agente de Programacion')], limit=1) \
            or Canal.create({'name': 'Agente de Programacion'})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAcumuladosALaZona(AcumuladosZonaCase):

    def test_a_la_zona_entran_a_la_cola_por_turno_y_los_que_tienen_vendedora_no(self):
        partner, conv, lead = self.huerfano('Acum Zona Uno', '61019001')
        partner2, _conv2, lead2 = self.huerfano('Acum Zona Dos', '61019002')
        partner3, _conv3, lead3 = self.cliente('Acum Con Hillary', '61019003', horas=24 * 60)   # de la vendedora
        simulado = self.acum()
        self.assertNotIn('problema', simulado)
        self.assertEqual(simulado['sin_vendedora']['a_la_zona'], 2)
        self.assertEqual(simulado['con_su_vendedora']['por_vendedora'], {self.vendedora.name: 1})
        self.assertFalse(self.el_caso(partner) or self.el_caso(partner2), 'simular no abre nada')
        datos = self.acum(aplicar=True)   # la Zona es el destino de fábrica
        caso, caso2 = self.el_caso(partner), self.el_caso(partner2)
        self.assertTrue(caso.abierto and caso2.abierto)
        self.assertEqual((caso.ingreso_por, caso.motivo_ingreso, caso.lead_id, caso.conversacion_oficial_id),
                         ('gerencia', 'sin_seguimiento', lead, conv))
        self.assertEqual(caso.persona_id | caso2.persona_id, self.persona | self.persona2, 'parejo, por turno')
        self.assertFalse(lead.user_id or lead2.user_id, 'a la cola: la oportunidad no cambia de vendedora')
        self.assertFalse(self.el_caso(partner3))
        self.assertEqual(lead3.user_id, self.vendedora)
        self.assertEqual(datos['sin_vendedora']['a_la_zona'], 2)
        self.assertFalse(self.envios(), 'no se le escribe a nadie')
        # Otra vuelta: ya están en la Zona, no se repite nada.
        otra = self.acum(aplicar=True)
        self.assertEqual(otra['sin_vendedora']['a_la_zona'], 0)
        self.assertEqual(otra['no_se_pudo_decidir']['por_motivo'].get('Ya está en la Zona de Ataque.'), 2)
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', 'in', (partner | partner2).ids)]), 2)

    def test_a_una_persona_de_la_zona_el_caso_y_la_oportunidad_quedan_con_ella(self):
        partner, _conv, lead = self.huerfano('Acum Para Pamela', '61019004')
        partner2, _conv2, lead2 = self.huerfano('Acum Para Pamela Dos', '61019005')
        datos = self.acum(aplicar=True, destino=self.persona.name)
        for ficha, oportunidad in ((partner, lead), (partner2, lead2)):
            caso = self.el_caso(ficha)
            self.assertTrue(caso.abierto)
            self.assertEqual((caso.persona_id, caso.ingreso_por), (self.persona, 'gerencia'))
            self.assertEqual(oportunidad.user_id, self.persona)
        self.assertEqual(datos['sin_vendedora']['a_la_vendedora_elegida'], 2)
        self.assertFalse(self.envios())

    def test_a_una_vendedora_no_se_abre_caso(self):
        partner, _conv, lead = self.huerfano('Acum A Luisa', '61019006')
        self.acum(aplicar=True, destino=self.vendedora2.name)
        self.assertEqual(lead.user_id, self.vendedora2)
        self.assertFalse(self.el_caso(partner))

    def test_no_contactar_ya_en_la_zona_ya_paso_y_el_mismo_celular(self):
        callado, _c, _lead_callado = self.huerfano('Acum Callado Zona', '61019010')
        callado.dcasa_no_contactar = True
        en_zona, conv_zona, lead_zona = self.huerfano('Acum Ya En Zona', '61019011')
        antes = self.pasar(en_zona, conv_zona, lead_zona)
        paso, conv_paso, lead_paso = self.huerfano('Acum Ya Pasó', '61019012')
        cerrado = self.pasar(paso, conv_paso, lead_paso)
        cerrado._terminar('perdido', motivo='no_le_interesa')
        self.assertFalse(cerrado.abierto)
        # Otra ficha con el celular de quien ya está en la Zona: un solo caso por cliente.
        gemelo = self.Partner.create({'name': 'Acum Gemelo'})
        conv_gemelo = self.Conversacion.create({'canal': 'whatsapp_qr', 'id_externo': '50761019011',
                                                'partner_id': gemelo.id, 'estado': 'bot'})
        lead_gemelo = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': 'WhatsApp (QR): cama', 'type': 'opportunity', 'partner_id': gemelo.id, 'user_id': False})
        conv_gemelo.oportunidad_id = lead_gemelo
        datos = self.acum(aplicar=True)
        motivos = datos['no_se_pudo_decidir']['por_motivo']
        for motivo in ('Pidió que no lo contacten.', 'Ya está en la Zona de Ataque.', 'Ya pasó por la Zona de Ataque.',
                       'Repetido: ese celular ya está en la Zona de Ataque.'):
            self.assertEqual(motivos.get(motivo), 1, motivo)
        self.assertEqual(datos['sin_vendedora']['a_la_zona'], 0)
        self.assertFalse(self.el_caso(callado) or self.el_caso(gemelo))
        self.assertEqual(self.Caso.sudo().search([('partner_id', '=', en_zona.id)]), antes)
        self.assertEqual(self.Caso.sudo().search([('partner_id', '=', paso.id)]), cerrado, 'no vuelve a entrar')

    def test_sin_personas_en_la_zona_no_hace_nada(self):
        (self.persona | self.persona2 | self.persona_con_llave).write({'active': False})
        partner, _conv, _lead = self.huerfano('Acum Sin Personas', '61019014')
        self.assertIn('Nadie trabaja la Zona', self.acum()['problema'])
        respuesta = self.correr(self.gerente, NOMBRE, {'tipos': 'acumulados', 'confirmar': True})
        self.assertFalse(respuesta['ok'])
        self.assertFalse(self.el_caso(partner))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAcumuladosElAsistenteDeGerencia(AcumuladosZonaCase):
    """Duet: un usuario agente de IA con Gerencia de ventas, por el MCP."""

    def test_con_el_interruptor_encendido_la_ve_y_la_aplica_y_deja_resumen_con_su_nombre(self):
        self.assertTrue(self.ajustes_juan.sofia_bloque_ia, 'encendido de fábrica')
        self.assertIn(NOMBRE, self.nombres(self.agente_gerencia))
        self.assertIn(NOMBRE, self.nombres(self.gerente))
        for usuario in (self.agente_zona, self.agente_doble, self.persona, self.vendedora):
            self.assertNotIn(NOMBRE, self.nombres(usuario), usuario.login)
        partner, _conv, lead = self.huerfano('Marta Acumulada Secreta', '61019020')
        canal = self.canal_interno()
        simulado = self.bien(self.agente_gerencia, NOMBRE, {'tipos': 'acumulados', 'destino': self.persona.name})
        self.assertEqual(simulado['sin_vendedora']['a_la_vendedora_elegida'], 1)
        self.assertIn('confirmar=true', simulado['siguiente_paso'])
        self.assertFalse(self.el_caso(partner))
        antes = len(canal.message_ids)
        hecho = self.correr(self.agente_gerencia, NOMBRE, {
            'tipos': 'acumulados', 'destino': self.persona.name, 'confirmar': True})
        self.assertTrue(hecho.get('ok'), hecho)
        self.assertNotIn('requiere_confirmacion', hecho)
        self.assertIn('enviar_plantilla_oficial', hecho['datos']['siguiente_paso'])
        caso = self.el_caso(partner)
        self.assertEqual((caso.persona_id, lead.user_id), (self.persona, self.persona))
        canal.invalidate_recordset(['message_ids'])
        self.assertEqual(len(canal.message_ids), antes + 1, 'deja el resumen en el chat interno')
        resumen = canal.message_ids.sorted('id')[-1].body
        self.assertIn(f'aplicada por {self.agente_gerencia.name} (asistente de IA)', resumen)
        self.assertNotIn('Marta Acumulada Secreta', resumen, 'sin nombres de clientes')
        accion = self.env['brian.accion'].sudo().search(
            [('herramienta', '=', NOMBRE), ('create_uid', '=', self.agente_gerencia.id)], order='id desc', limit=1)
        self.assertEqual((accion.estado, accion.agente), ('hecha', True), 'queda en la bitácora de Brian')

    def test_con_el_interruptor_apagado_ni_la_ve_ni_la_aplica(self):
        self.ajustes_juan.with_user(self.gerente).sofia_bloque_ia = False
        partner, _conv, _lead = self.huerfano('Acum Apagado', '61019021')
        self.assertNotIn(NOMBRE, self.nombres(self.agente_gerencia))
        self.assertIn(NOMBRE, self.nombres(self.gerente), 'las personas de Gerencia, como siempre')
        respuesta = self.correr(self.agente_gerencia, NOMBRE, {'tipos': 'acumulados', 'confirmar': True})
        self.assertFalse(respuesta.get('ok'), respuesta)
        self.assertFalse(self.el_caso(partner))

    def test_con_los_agentes_pausados_no_la_aplica(self):
        partner, _conv, _lead = self.huerfano('Acum Pausa', '61019022')
        self.env['brian.agentes'].with_user(self.gerente).poner_pausa(True)
        respuesta = self.correr(self.agente_gerencia, NOMBRE, {'tipos': 'acumulados', 'confirmar': True})
        self.assertFalse(respuesta.get('ok'), respuesta)
        self.assertFalse(self.el_caso(partner))

    def test_juan_nunca(self):
        juan = self.env.ref('dcasa_conversaciones.user_juan')
        partner, _conv, _lead = self.huerfano('Acum Juan', '61019023')
        for confirmar in (False, True):
            respuesta = self.correr(juan, NOMBRE, {'tipos': 'acumulados', 'confirmar': confirmar})
            self.assertFalse(respuesta.get('ok'), respuesta)
        self.assertFalse(self.el_caso(partner))

    def test_despues_les_manda_la_plantilla_oficial_con_la_herramienta_de_siempre(self):
        """«Enviarles mensajes de forma fácil»: no hay envío masivo nuevo; el caso que quedó a nombre de la persona
        de la Zona recibe la plantilla aprobada por Meta que manda el asistente de Gerencia, con los frenos de
        siempre («No contactar» ya lo dejó fuera el reparto)."""
        self.ajustes_juan.write({'plantillas_oficiales_activas': True, 'canal_whatsapp_cloud': True})
        self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes').estado = 'aprobada'
        partner, oficial, _lead = self.huerfano('Acum Con Plantilla', '61019024')
        self.acum(self.agente_gerencia, aplicar=True, destino=self.persona.name)
        caso = self.el_caso(partner)
        self.assertEqual((caso.persona_id, caso.atiende), (self.persona, 'espera'))
        self.worker.reset_mock()
        enviado = self.correr(self.agente_gerencia, 'enviar_plantilla_oficial', {
            'caso_id': caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        self.assertTrue(enviado.get('ok'), enviado)
        self.assertNotIn('requiere_confirmacion', enviado)
        self.assertTrue(enviado['datos']['enviado'])
        self.assertEqual(len([c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/plantilla')]), 1)
        mensaje = self.env['dcasa.mensaje'].sudo().search(
            [('conversacion_id', '=', oficial.id), ('plantilla_id', '!=', False)])
        self.assertEqual(len(mensaje), 1)
        # Una vez que la persona tomó el caso, el asistente ya no escribe ahí.
        caso.invalidate_recordset()
        self.assertEqual(oficial.sudo().asignada_a, self.persona, 'la respuesta la atiende la persona de la Zona')
