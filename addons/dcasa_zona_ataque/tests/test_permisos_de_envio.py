"""Los permisos de lo que sale y de lo que se escribe a mano (revisión adversarial de permisos): la factura por el QR,
el asistente de WhatsApp con un cliente de la Zona, los campos de la Zona que nadie escribe por RPC, el turno de un
agente y el agente que usa la API sin el MCP."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .comun_agentes_za import AgenteZaCase
from .test_frenos_envio import SALUDO, FrenosCase

TEXTO_LIBRE = 'TOKLIBRE aprovecha este remate ¡¡CORRE!! solo $9.99'


def guardia_que_cambia_remate(texto, *args, **kwargs):
    return {'ok': True, 'texto': texto.replace('remate', 'oferta').replace('¡¡CORRE!!', ''), 'quitado': ['remate'],
            'avisos': [], 'causa': None}


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaFacturaPorElQrDeUnClienteDeLaZona(FrenosCase):

    def factura(self, usuario, partner, conv, texto=TEXTO_LIBRE):
        return self.Conversacion.with_user(usuario)._dcasa_iniciar_en_qr(partner, texto, 'factura', origen=conv)

    def test_una_vendedora_cualquiera_no_escribe_texto_libre_por_aqui(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Ajena', '61013001')
        antes = len(self.envios())
        with self.assertRaises(UserError):   # (un AccessError también lo es)
            self.factura(self.vendedora, partner, conv)
        self.assertEqual(len(self.envios()), antes, 'nada salió al Worker')
        self.assertFalse(caso.conversacion_id)

    def test_la_vendedora_de_la_entrega_si_puede_y_su_texto_pasa_por_la_guardia(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Entrega', '61013002')
        caso.sudo().entrega_id = self.vendedora
        self.guardia.side_effect = guardia_que_cambia_remate
        res = self.factura(self.vendedora, partner, conv)
        self.assertTrue(res['enviado'])
        self.guardia.assert_called()
        enviados = self.envios()
        self.assertTrue(enviados)
        self.assertNotIn('remate', enviados[-1]['texto'])
        self.assertNotIn('CORRE', enviados[-1]['texto'])

    def test_la_persona_de_la_zona_la_manda_con_la_guardia(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Persona', '61013003')
        self.guardia.side_effect = guardia_que_cambia_remate
        res = self.factura(self.persona, partner, conv)
        self.assertTrue(res['enviado'])
        self.assertNotIn('remate', self.envios()[-1]['texto'])

    def test_gerencia_tambien_puede(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Gerencia', '61013004')
        self.assertTrue(self.factura(self.gerente, partner, conv, 'Te comparto tu factura.')['enviado'])

    def test_con_el_boton_rojo_no_sale(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Pausada', '61013005')
        self.za._pausar(self.persona)
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.factura(self.persona, partner, conv, 'Te comparto tu factura.')
        self.assertEqual(len(self.envios()), antes)

    def test_la_guardia_que_no_puede_revisar_deja_el_texto_sin_salir(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Sin Guardia', '61013006')
        self.guardia.side_effect = lambda *a, **k: {'ok': False, 'texto': '', 'quitado': [], 'avisos': [],
                                                    'causa': 'no_se_pudo_revisar'}
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.factura(self.persona, partner, conv, 'Te comparto tu factura.')
        self.assertEqual(len(self.envios()), antes)

    def test_el_mismo_texto_no_sale_dos_veces(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Factura Doble', '61013007')
        self.guardia.side_effect = guardia_que_cambia_remate
        primero = self.factura(self.persona, partner, conv)
        otra_vez = self.factura(self.persona, partner, conv)
        self.assertTrue(primero['enviado'])
        self.assertTrue(otra_vez.get('ya_estaba'))
        self.assertEqual(len([e for e in self.envios() if 'TOKLIBRE' in e['texto']]), 1)

    def test_el_asistente_con_motivo_manual_falla_claro_y_sin_dejar_nada_a_medias(self):
        partner, conv, _l, caso = self.cliente_de_la_zona('Manual Zona', '61013008')
        Libro = self.env['dcasa.primer.contacto'].sudo()
        chats = self.Conversacion.sudo().search_count([('canal', '=', 'whatsapp_qr')])
        asientos = Libro.search_count([])
        for usuario in (self.vendedora, self.persona):
            with self.assertRaisesRegex(UserError, 'Zona de Ataque'):
                self.Conversacion.with_user(usuario)._dcasa_iniciar_en_qr(partner, SALUDO, 'manual', origen=conv)
        self.assertEqual(self.Conversacion.sudo().search_count([('canal', '=', 'whatsapp_qr')]), chats,
                         'no quedó una conversación a medias')
        self.assertEqual(Libro.search_count([]), asientos, 'ni un asiento del libro a medias')


# ----------------------------------------------------------------------------------------------------------------
# M5: los campos de la Zona no se escriben a mano
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestLosCamposDeLaZonaNoSeEscribenPorRpc(FrenosCase):

    def registros(self):
        """Un registro de cada modelo ajeno que lleva campos ``dcasa_za_*``."""
        partner, conv, lead, caso = self.cliente_de_la_zona('Campos Zona', '61013101')
        self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)
        orden = self.cotizacion(partner, lead)
        mensaje = self.Mensaje.sudo().search([('conversacion_id', '=', caso.conversacion_id.id)], limit=1)
        # El enlace del mapa que pide la Zona (2026-12-19, ``envio_ubicacion.py``): lleva ``dcasa_za_caso_id``.
        enlace, _url = self.env['dcasa.ubicacion.enlace'].sudo()._crear(partner)
        return {'crm.lead': lead, 'res.partner': partner, 'dcasa.conversacion': conv, 'dcasa.mensaje': mensaje,
                'sale.order': orden, 'dcasa.ubicacion.enlace': enlace,
                # «Es una cuenta de…» (2026-12-20, ``persona_unica.py``): ni en su propia ficha.
                'res.users': self.persona}

    def valor_de_prueba(self, campo):
        if campo.type == 'boolean':
            return True
        if campo.type == 'datetime':
            return fields.Datetime.now()
        if campo.type == 'date':
            return fields.Date.today()
        if campo.type == 'char':
            return 'x'
        if campo.type == 'selection':
            return campo.selection[0][0] if isinstance(campo.selection, list) else False
        if campo.type in ('integer', 'float'):
            return 1
        return False

    def campos_dcasa_za(self):
        """``[(modelo, campo)]`` de todo lo que lleva ``dcasa_za_`` en un modelo que NO es de la Zona."""
        salida = []
        for modelo in sorted(self.env.registry.models):
            if modelo.startswith('dcasa.za.'):
                continue
            for nombre, campo in self.env[modelo]._fields.items():
                if nombre.startswith('dcasa_za_') and not (campo.compute and not campo.store):
                    salida.append((modelo, nombre))
        return salida

    def test_la_persona_no_puede_escribir_ningun_campo_dcasa_za_de_un_modelo_ajeno(self):
        registros = self.registros()
        campos = self.campos_dcasa_za()
        self.assertTrue({'crm.lead', 'res.partner', 'dcasa.conversacion', 'dcasa.mensaje'}
                        <= {modelo for modelo, _n in campos})
        sin_guarda = []
        for modelo, nombre in campos:
            self.assertIn(modelo, registros, f'falta un registro de prueba para {modelo}: agrégalo a registros()')
            registro = registros[modelo].with_user(self.persona)
            valor = self.valor_de_prueba(registro._fields[nombre])
            antes = registros[modelo].sudo()[nombre]
            try:
                with self.cr.savepoint():
                    registro.write({nombre: valor})
                    registro.flush_recordset()
            except (AccessError, UserError):
                continue
            finally:
                registros[modelo].invalidate_recordset()
            sin_guarda.append(f'{modelo}.{nombre} (antes {antes!r})')
        self.assertFalse(sin_guarda, f'La persona de la Zona escribió por RPC: {sin_guarda}')

    def test_ni_al_crear_ni_con_un_valor_por_omision_del_contexto(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Default Zona', '61013103')
        lead = self.env['crm.lead'].with_user(self.persona).with_context(
            default_dcasa_za_caso_id=caso.id).create({'name': 'Lead con caso inventado', 'type': 'opportunity'})
        self.assertFalse(lead.sudo().dcasa_za_caso_id)
        partner = self.env['res.partner'].with_user(self.persona).create({
            'name': 'Cliente propio inventado', 'dcasa_za_cliente_propio': True})
        self.assertFalse(partner.sudo().dcasa_za_cliente_propio)

    def test_el_sistema_si_los_escribe(self):
        partner, conv, lead, caso = self.cliente_de_la_zona('Sistema Escribe', '61013102')
        self.assertEqual(lead.sudo().dcasa_za_caso_id, caso)
        self.assertEqual(conv.sudo().dcasa_za_caso_id, caso)
        res = self.Caso.with_user(self.persona).za_registrar_cliente('+507 6000-4455', nombre='Cliente Propio Prueba')
        ficha = self.env['res.partner'].sudo().search([('phone', 'ilike', '6000-4455')], limit=1)
        self.assertTrue(res['ok'] and ficha.dcasa_za_cliente_propio)


# ----------------------------------------------------------------------------------------------------------------
# M4 y M6: el turno de un agente y el agente que usa la API sin el MCP
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestElTurnoDeUnAgente(AgenteZaCase):

    def test_atender_con_minutos_enormes_se_recorta_al_turno_del_agente(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Turno Agente', '61013201')
        datos = self.bien(self.agente_zona, 'atender', {'caso_id': caso.id, 'minutos': 10080})
        tope = self.za.minutos_turno
        self.assertLessEqual(chat.pausada_hasta, fields.Datetime.now() + timedelta(minutes=tope, seconds=5),
                             'Juan no queda mudo siete días')
        self.assertTrue(chat.pausada_hasta, 'sigue callado el tiempo del turno')
        self.assertTrue(datos['caso']['lo_tengo_yo'])

    def test_sin_pedir_minutos_tambien_se_recorta(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Turno Por Omision', '61013202')
        self.za.minutos_vuelta_juan = 600
        self.bien(self.agente_zona, 'atender', {'caso_id': caso.id})
        self.assertLessEqual(chat.pausada_hasta, fields.Datetime.now() + timedelta(minutes=self.za.minutos_turno,
                                                                                     seconds=5))

    def test_za_tomar_dice_que_recorto(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Turno Aviso', '61013203')
        accion = self.env['brian.accion'].with_context(brian_accion_sistema=True).sudo().create({
            'herramienta': 'atender', 'canal': 'mcp'})
        tarjeta = self.Caso.with_user(self.agente_zona).with_context(dcasa_za_accion_de_brian=accion).za_tomar(
            caso.id, 10080)
        self.assertIn('aviso_turno', tarjeta)
        self.assertIn(str(self.za.minutos_turno), tarjeta['aviso_turno'])

    def test_la_persona_y_gerencia_siguen_con_lo_suyo(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Turno Persona', '61013204')
        self.Caso.with_user(self.persona).za_tomar(caso.id, 10080)
        self.assertGreater(chat.pausada_hasta, fields.Datetime.now() + timedelta(days=6))
        _p2, _c2, _l2, caso2, chat2 = self.caso_con_chat('Turno Gerencia', '61013205')
        self.Caso.with_user(self.gerente).za_tomar(caso2.id, 10080)
        self.assertGreater(chat2.pausada_hasta, fields.Datetime.now() + timedelta(days=6))


@tagged('post_install', '-at_install')
class TestUnAgenteSinElMcp(AgenteZaCase):

    def test_un_agente_que_usa_la_api_por_rpc_no_escribe(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Sin Mcp', '61013301')
        antes = len(self.envios())
        agente = self.Caso.with_user(self.agente_zona)
        for llamada in (lambda: agente.za_enviar(caso.id, 'Hola otra vez, ¿qué tal la cama?'),
                        lambda: agente.za_tomar(caso.id),
                        lambda: agente.za_devolver_al_asistente(caso.id),
                        lambda: agente.za_descartar(caso.id, 'otro')):
            with self.assertRaisesRegex(AccessError, 'MCP'):
                llamada()
        self.assertEqual(len(self.envios()), antes)
        self.assertEqual(caso.etapa, 'respondio', 'el caso sigue como estaba')

    def test_con_los_agentes_pausados_el_agente_lee_pero_no_escribe(self):
        # Como en Brian: la pausa frena lo que cambia algo; las consultas siguen.
        _p, _c, _l, caso, chat = self.caso_con_chat('Agentes Pausados', '61013302')
        self.assertTrue(self.Caso.with_user(self.agente_zona).za_cola())
        self.pausar_agentes()
        self.assertTrue(self.Caso.with_user(self.agente_zona).za_cola(), 'leer sigue en pausa')
        with self.assertRaisesRegex(AccessError, 'paus'):
            self.por_el_mcp(self.agente_zona).za_tomar(caso.id)
        self.assertTrue(self.Caso.with_user(self.persona).za_cola(), 'la persona sigue trabajando')

    def test_la_persona_que_usa_su_llave_no_se_ve_afectada_por_la_pausa_de_agentes(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Persona Con Llave', '61013303')
        self.pausar_agentes()
        self.assertTrue(self.Caso.with_user(self.persona_con_llave).za_cola())
