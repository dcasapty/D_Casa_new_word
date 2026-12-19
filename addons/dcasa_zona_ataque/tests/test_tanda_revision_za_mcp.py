"""De punta a punta por HTTP, con la llave de cada perfil, los arreglos de la revisión adversarial:

* el aviso de un permiso que espera un agente (Telegram, con sus botones), en español sencillo y con el nombre del
  cliente;
* una llave de API global en el usuario de un agente no abre ``/json/2``, xmlrpc ni nada fuera del MCP, y no se puede
  crear;
* ``escribir_al_cliente`` y ``responder_conversacion`` (de la Zona y la de gerencia) se frenan IGUAL que la API de la
  pantalla, porque llaman a la misma función del núcleo (``_za_enviar``) y no a copias.
"""
import inspect
import json
from datetime import timedelta
from unittest.mock import patch
from xmlrpc.client import Fault

from odoo import fields
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import MAX_RESPUESTA
from odoo.addons.dcasa_sofia.tests.test_sofia_qr import SALUD_QR_CAIDO
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models import herramientas_za, herramientas_za_conversaciones
from .comun_agentes_za import RESPUESTA, TEXTO
from .test_herramientas_za_mcp import McpDeLaZonaCase

CT_JSON = {'Content-Type': 'application/json; charset=utf-8'}
PERMISO_ESPERADO = (
    '🤖 El agente «Hark Zona» te pide permiso para descartar a Marta Zona de la cola (motivo: otro). Si lo permites, '
    'se cierra su caso, se cancela lo que estaba programado, se anulan sus cotizaciones abiertas sin pagar y Juan deja '
    'de seguirlo. Te lo pregunto porque el agente acaba de leer mensajes de clientes y, después de eso, nada se hace '
    'sin tu visto bueno.')


@tagged('post_install', '-at_install')
class TestElAvisoDeUnPermisoPorTelegram(McpDeLaZonaCase):

    def pedir_permiso(self, leer=True, **extra):
        if leer:
            self.bien_mcp(self.agente_zona, 'cola_de_ataque')
        respuesta = self.llamar(self.agente_zona, 'descartar_lead', {
            'caso_id': self.caso.id, 'motivo': 'otro', **extra})['result']
        self.assertTrue(respuesta['isError'])
        return respuesta['structuredContent']

    def test_el_texto_dice_el_cliente_el_motivo_y_lo_que_pasa_en_una_sola_voz_con_sus_botones(self):
        enviados = self.telegram_con_botones(self.persona)
        datos = self.pedir_permiso()
        self.assertTrue(datos['requiere_confirmacion'])
        self.assertEqual(datos['resumen'], PERMISO_ESPERADO)
        self.assertEqual(len(enviados), 1)
        chat_id, texto, botones = enviados[0]
        self.assertEqual(texto, PERMISO_ESPERADO, 'tal cual: sin encabezado ni «Detalle exacto»')
        self.assertEqual([[boton['text'] for boton in fila] for fila in botones], [['Permitir', 'Rechazar']])
        self.assertIn(str(datos['accion_id']), json.dumps(botones))
        for sobra in ('Caso id', 'Detalle exacto', '•', 'Brian', 'acabo de', 'quiere hacer algo'):
            self.assertNotIn(sobra, texto)
        # Los botones funcionan como siempre: la persona permite y se hace como el agente.
        self.assertTrue(self.herramientas(self.persona).confirmar_de_agente(datos['accion_id'])['ok'])
        self.assertEqual(self.caso.etapa, 'perdido')

    def test_sin_haber_leido_nada_el_porque_es_que_lo_decide_siempre_una_persona(self):
        enviados = self.telegram_con_botones(self.persona)
        datos = self.pedir_permiso(leer=False)
        self.assertTrue(datos['resumen'].endswith(
            'Te lo pregunto porque descartar a un cliente lo decide siempre una persona, nunca un agente.'))
        self.assertEqual(enviados[0][1], datos['resumen'])
        self.assertTrue(self.caso.abierto, 'todavía no se hizo')

    def test_las_otras_herramientas_siguen_con_el_encabezado_de_siempre_pero_en_voz_del_agente(self):
        from .comun_agentes_za import abrir_las_herramientas_de_permiso
        abrir_las_herramientas_de_permiso(self)
        enviados = self.telegram_con_botones(self.persona)
        self.bien_mcp(self.agente_zona, 'cola_de_ataque')
        respuesta = self.llamar(self.agente_zona, 'prueba_za_pide_permiso', {'cliente': 'Marta'})['result']
        self.assertTrue(respuesta['structuredContent']['requiere_confirmacion'])
        texto = enviados[0][1]
        self.assertTrue(texto.startswith('El agente de IA «Hark Zona» quiere hacer algo que necesita tu permiso:'))
        self.assertIn('el agente acaba de leer mensajes de clientes', texto)
        self.assertNotIn('acabo de leer', texto)


@tagged('post_install', '-at_install')
class TestLasLlavesDeUnAgente(McpDeLaZonaCase):

    def global_vieja(self, usuario):
        """Una llave global como las que pudo haber antes de la regla (la regla ya no deja crearlas)."""
        Llaves = self.env['res.users.apikeys']
        with patch.object(type(Llaves), '_brian_llave_global_permitida', lambda s: True):
            return Llaves.with_user(usuario).sudo()._generate(
                None, 'Global vieja', fields.Datetime.now() + timedelta(days=1))

    def json2(self, llave):
        return self.url_open('/json/2/dcasa.za.caso/za_cola', data=json.dumps({}), headers={
            **CT_JSON, 'Authorization': f'Bearer {llave}'})

    def test_no_se_puede_crear_una_llave_sin_alcance_brian_para_un_agente(self):
        Llaves = self.env['res.users.apikeys']
        vence = fields.Datetime.now() + timedelta(days=1)
        for usuario in (self.agente_zona, self.agente_gerencia, self.agente_doble, self.persona_con_llave):
            for alcance in (None, 'rpc', 'otro'):
                with self.assertRaises(AccessError, msg=f'{usuario.login} {alcance}'):
                    Llaves.with_user(usuario).sudo()._generate(alcance, 'Sin alcance brian', vence)
            self.assertTrue(Llaves.with_user(usuario).sudo()._generate('brian', 'Con alcance', vence))
        # Las de los demás usuarios no cambian (la persona, Gerencia, la vendedora).
        for usuario in (self.persona, self.gerente, self.vendedora):
            self.assertTrue(Llaves.with_user(usuario).sudo()._generate(None, 'Global', vence), usuario.login)
            self.assertTrue(Llaves.with_user(usuario).sudo()._generate('brian', 'Brian', vence), usuario.login)

    def test_una_llave_global_vieja_de_un_agente_no_abre_json2_y_la_de_una_persona_si(self):
        llave_agente = self.global_vieja(self.agente_zona)
        llave_persona = self.global_vieja(self.persona)
        self.env.registry.clear_cache()   # la primera llamada de cada usuario: sin los grupos ya calculados en memoria
        servida = self.json2(llave_persona)
        self.assertEqual(servida.status_code, 200, f'la de una persona sigue sirviendo: {servida.text[:300]}')
        rechazada = self.json2(llave_agente)
        self.assertIn(rechazada.status_code, (401, 403), rechazada.text[:200])
        self.assertNotIn('casos', rechazada.text)

    def test_ni_por_xmlrpc(self):
        llave_agente = self.global_vieja(self.agente_zona)
        llave_persona = self.global_vieja(self.persona)
        db = self.env.cr.dbname
        self.env.registry.clear_cache()
        self.assertEqual(self.xmlrpc_common.authenticate(db, self.persona.login, llave_persona, {}), self.persona.id)
        self.assertFalse(self.xmlrpc_common.authenticate(db, self.agente_zona.login, llave_agente, {}))
        self.assertTrue(self.xmlrpc_object.execute_kw(db, self.persona.id, llave_persona, 'res.users', 'context_get',
                                                      []))
        with self.assertRaises(Fault):
            self.xmlrpc_object.execute_kw(db, self.agente_zona.id, llave_agente, 'res.users', 'context_get', [])

    def test_ni_para_entrar_a_la_sesion_web_y_llamar_call_kw(self):
        llave = self.global_vieja(self.agente_zona)
        entrada = self.url_open('/web/session/authenticate', data=json.dumps({
            'jsonrpc': '2.0', 'method': 'call',
            'params': {'db': self.env.cr.dbname, 'login': self.agente_zona.login, 'password': llave}}),
            headers=CT_JSON).json()
        self.assertFalse(entrada.get('result', {}).get('uid'), 'una llave no es una contraseña')
        respuesta = self.url_open('/web/dataset/call_kw/dcasa.za.caso/za_cola', data=json.dumps({
            'jsonrpc': '2.0', 'method': 'call', 'params': {'model': 'dcasa.za.caso', 'method': 'za_cola',
                                                           'args': [], 'kwargs': {}}}), headers=CT_JSON)
        self.assertTrue(respuesta.status_code in (302, 401, 403) or 'error' in respuesta.text, respuesta.text[:200])

    def test_la_llave_con_alcance_brian_sigue_sirviendo_en_el_mcp_y_el_mcp_rechaza_la_global(self):
        self.bien_mcp(self.agente_zona, 'pausa_de_la_zona')   # la llave con alcance brian sirve
        self.claves[self.agente_zona] = self.global_vieja(self.agente_zona)
        respuesta = self.url_open('/brian/mcp', data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
                                  headers={**CT_JSON, 'Authorization': f'Bearer {self.claves[self.agente_zona]}'})
        self.assertEqual(respuesta.status_code, 403)

    def test_un_administrador_puede_abrirlo_a_su_riesgo(self):
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian.agentes_llave_global', 'True')
        llave = self.global_vieja(self.agente_zona)
        self.assertEqual(self.json2(llave).status_code, 200)
        self.assertTrue(self.env['res.users.apikeys'].with_user(self.agente_zona).sudo()._generate(
            None, 'A su riesgo', fields.Datetime.now() + timedelta(days=1)))


@tagged('post_install', '-at_install')
class TestLasHerramientasSeFrenanComoLaApi(McpDeLaZonaCase):
    """Un envío por el QR de un agente se frena con las mismas palabras que el de la pantalla: es la misma función."""

    def api(self, caso, texto=TEXTO, programar_para=None):
        with self.assertRaises(UserError) as contexto:
            self.Caso.with_user(self.persona2).za_enviar(caso.id, texto, programar_para)
        return contexto.exception.args[0]

    def por_las_herramientas(self, caso, chat, texto=TEXTO, **extra):
        """Lo que dicen las tres puertas de un agente: ``escribir_al_cliente``, ``responder_conversacion`` del agente de
        la Zona y la del agente de gerencia (en el chat de la Zona)."""
        puertas = {
            'escribir_al_cliente': (self.agente_zona, 'escribir_al_cliente', {'caso_id': caso.id, 'texto': texto}),
            'responder (Zona)': (self.agente_zona, 'responder_conversacion',
                                 {'conversacion_id': chat.id, 'texto': texto}),
            'responder (gerencia)': (self.agente_gerencia, 'responder_conversacion',
                                     {'conversacion_id': chat.id, 'texto': texto}),
        }
        return {nombre: self.mal_mcp(usuario, herramienta, {**argumentos, **extra})
                for nombre, (usuario, herramienta, argumentos) in puertas.items()}

    def igual(self, caso, chat, texto=TEXTO, **extra):
        esperado = self.api(caso, texto, extra.get('programar_para'))
        for puerta, dicen in self.por_las_herramientas(caso, chat, texto, **extra).items():
            self.assertEqual(dicen, esperado, puerta)
        self.assertFalse(self.envios(), 'no salió nada por ninguna puerta')

    def test_el_turno_de_otra_persona(self):
        _p, _o, _l, caso, chat = self.caso_con_chat('Turno Igual', '61031101')
        self.Caso.with_user(self.persona).za_tomar(caso.id)
        self.igual(caso, chat)

    def test_no_contactar(self):
        partner, _o, _l, caso, chat = self.caso_con_chat('No Contactar Igual', '61031102')
        partner.sudo().dcasa_no_contactar = True
        self.igual(caso, chat)

    def test_el_cliente_que_volvio_por_el_oficial_no_se_programa(self):
        # 2026-12-17: se le contesta por el oficial, pero por ahí no se programa (la ventana se puede cerrar).
        _p, oficial, _l, caso, chat = self.caso_con_chat('Oficial Igual', '61031103', respuesta=None)
        self.del_cliente(oficial, 'Hola de nuevo, por el oficial', minutos=1)
        self.worker.reset_mock()
        luego = (fields.Datetime.now() + timedelta(hours=2)).isoformat() + 'Z'
        self.igual(caso, chat, programar_para=luego)

    def test_la_guardia_que_no_pudo_revisar(self):
        """2026-12-19 (paridad con Conversaciones): lo que una PERSONA contesta a mano sale aunque la guardia no
        conteste; las tres puertas de un agente siguen frenadas (falla cerrado)."""
        _p, _o, _l, caso, chat = self.caso_con_chat('Guardia Igual', '61031104')
        self.guardia.side_effect = lambda *a, **k: {'ok': False, 'texto': '', 'quitado': [], 'avisos': [],
                                                    'causa': 'no_se_pudo_revisar'}
        for puerta, dicen in self.por_las_herramientas(caso, chat).items():
            self.assertIn('guardia', dicen, puerta)
        self.assertFalse(self.envios(), 'ningún agente mandó nada')
        if chat.sudo().ultimo_mensaje_cliente:
            self.assertTrue(self.Caso.with_user(self.persona2).za_enviar(caso.id, TEXTO)['enviado'])

    def test_la_hora_programada_en_el_pasado_y_el_texto_vacio_o_larguisimo(self):
        _p, _o, _l, caso, chat = self.caso_con_chat('Texto Igual', '61031105')
        ayer = (fields.Datetime.now() - timedelta(hours=1)).isoformat() + 'Z'
        self.igual(caso, chat, programar_para=ayer)
        self.igual(caso, chat, texto='   ')
        self.igual(caso, chat, texto='x' * (MAX_RESPUESTA + 1))

    def test_el_qr_caido_en_el_primer_mensaje(self):
        _p, _o, _l, caso = self.caso_de('QR Igual', '61031106')
        self.salud.return_value = SALUD_QR_CAIDO
        esperado = self.api(caso)
        self.assertEqual(self.mal_mcp(self.agente_zona, 'escribir_al_cliente', {'caso_id': caso.id, 'texto': TEXTO}),
                         esperado)
        self.assertFalse(self.envios())

    def test_el_boton_rojo_los_frena_a_todos(self):
        _p, _o, _l, caso, chat = self.caso_con_chat('Rojo Igual', '61031107')
        self.za._pausar(self.persona)
        with self.assertRaises(UserError) as contexto:
            self.Caso.with_user(self.persona2).za_enviar(caso.id, TEXTO)
        self.assertIn('pausada', contexto.exception.args[0])
        for puerta, dicen in self.por_las_herramientas(caso, chat).items():
            self.assertIn('pausada', dicen, puerta)
        self.assertFalse(self.envios())

    def test_un_reintento_no_sale_dos_veces_ni_por_la_api_ni_por_las_herramientas(self):
        _p, _o, _l, caso, chat = self.caso_con_chat('Reintento Igual', '61031108')
        _p, _o, _l, otro, chat_otro = self.caso_con_chat('Reintento Gerencia', '61031110')   # reinicia el espía
        primero = self.bien_mcp(self.agente_zona, 'escribir_al_cliente', {'caso_id': caso.id, 'texto': TEXTO})
        segundo = self.bien_mcp(self.agente_zona, 'responder_conversacion', {
            'conversacion_id': chat.id, 'texto': TEXTO})
        self.assertEqual((primero['ya_estaba'], segundo['ya_estaba']), (False, True))
        self.assertEqual(len(self.envios()), 1)
        # El agente de gerencia en OTRO caso: lo mismo. Y en el de arriba lo frena el turno del agente de la Zona.
        args = {'conversacion_id': chat_otro.id, 'texto': TEXTO}
        self.assertFalse(self.bien_mcp(self.agente_gerencia, 'responder_conversacion', args)['ya_estaba'])
        self.assertTrue(self.bien_mcp(self.agente_gerencia, 'responder_conversacion', args)['ya_estaba'])
        self.assertIn('Lo atiende Hark Zona', self.mal_mcp(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': chat.id, 'texto': RESPUESTA}))
        self.assertEqual(len(self.envios()), 2)

    def test_las_tres_puertas_llaman_a_la_misma_funcion_del_nucleo_con_su_accion_de_brian(self):
        _p, _o, _l, caso, chat = self.caso_con_chat('Funcion Igual', '61031109')
        _p, _o, _l, otro, chat_otro = self.caso_con_chat('Funcion Igual Gerencia', '61031111')
        Caso = type(self.env['dcasa.za.caso'])
        original = Caso._za_enviar
        llamadas = []

        def espia(este, *args, **kwargs):
            llamadas.append((args, kwargs))
            return original(este, *args, **kwargs)

        with patch.object(Caso, '_za_enviar', espia):
            self.bien_mcp(self.agente_zona, 'escribir_al_cliente', {'caso_id': caso.id, 'texto': TEXTO})
            self.bien_mcp(self.agente_zona, 'responder_conversacion', {'conversacion_id': chat.id,
                                                                       'texto': TEXTO + ' Otra vez.'})
            self.bien_mcp(self.agente_gerencia, 'responder_conversacion', {'conversacion_id': chat_otro.id,
                                                                           'texto': RESPUESTA})
        self.assertEqual(len(llamadas), 3)
        self.assertEqual([args[0] for args, _k in llamadas], [caso.id, caso.id, otro.id])
        for _args, kwargs in llamadas:
            self.assertTrue(kwargs['brian_accion'], 'la acción de Brian viaja al libro')

    def test_las_herramientas_no_traen_copias_de_los_frenos_del_nucleo(self):
        codigo = '\n'.join(inspect.getsource(funcion) for funcion in (
            herramientas_za.BrianHerramientasZona._za_enviar_como_agente,
            herramientas_za.BrianHerramientasZona._h_escribir_al_cliente,
            herramientas_za_conversaciones.BrianHerramientasZonaConversaciones._h_responder_conversacion))
        self.assertIn('_za_enviar', codigo)
        for copia in ('dcasa_no_contactar', '_hora_de_envio', 'revisar_texto', '_za_exigir_turno',
                      'ultimo_mensaje_cliente', '_dcasa_iniciar_en_qr', 'enviar_respuesta'):
            self.assertNotIn(copia, codigo, f'«{copia}» vive solo en el núcleo (``_za_enviar``)')
