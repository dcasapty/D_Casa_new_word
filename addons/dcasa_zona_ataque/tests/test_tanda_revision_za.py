"""Los arreglos de la revisión adversarial de las herramientas MCP de la Zona (cada uno con una prueba que fallaba
antes):

* M5: el agente de GERENCIA que contesta en el chat del QR de un caso abierto de la Zona lleva los frenos de la Zona
  (el turno de la persona, «espera a una persona», la guardia con las reglas de la Zona, el libro), igual que el agente
  de la Zona y la pantalla; el WhatsApp oficial y lo que no es de la Zona siguen como siempre.
* M7: descartar un cliente (o darlo por perdido con ``registrar_resultado``) lo decide SIEMPRE una persona cuando lo
  pide un agente, no solo en los 10 minutos que siguen a leer mensajes de clientes.
* El resumen de lo que espera permiso: español sencillo, con el nombre del cliente y en una sola voz.
* Las tareas de la Zona son para personas de verdad (nunca un agente de IA ni el usuario técnico de Juan), no mandan
  correo y no llevan el celular completo.
* El agente de la Zona ve del catálogo solo la ETIQUETA de existencia y su error nunca lista grupos.
"""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from ..models import agentes_za as AZ
from .comun_agentes_za import RESPUESTA, TEXTO, AgenteZaCase, abrir_las_herramientas_de_permiso
from .comun_agentes_za_cierre import AgenteCierreCase

PORQUE_LEYO = 'el agente acaba de leer mensajes de clientes y, después de eso, nada se hace sin tu visto bueno.'
PORQUE_SIEMPRE = 'descartar a un cliente lo decide siempre una persona, nunca un agente.'


def claves_de(valor):
    """Todas las llaves de los diccionarios de ``valor``, a cualquier profundidad."""
    if isinstance(valor, dict):
        return set(valor).union(*(claves_de(sub) for sub in valor.values())) if valor else set()
    if isinstance(valor, list):
        return set().union(*(claves_de(sub) for sub in valor)) if valor else set()
    return set()


@tagged('post_install', '-at_install')
class TestM5ElAgenteDeGerenciaEnUnChatDeLaZona(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso, self.chat = self.caso_con_chat('Marta Revision', '61031001')

    def responder(self, usuario=None, texto=RESPUESTA, **extra):
        return self.correr(usuario or self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': texto, **extra})

    def test_si_una_persona_tiene_el_turno_el_agente_de_gerencia_no_lo_pisa(self):
        self.Caso.with_user(self.persona).za_tomar(self.caso.id)
        resultado = self.responder()
        self.assertFalse(resultado['ok'], resultado)
        self.assertIn('Lo atiende Pamela Zona', resultado['error'])
        self.assertFalse(self.envios())
        # El agente de la Zona en el mismo caso ya se frenaba: ahora los dos dicen lo mismo.
        self.assertEqual(self.responder(self.agente_zona)['error'], resultado['error'])

    def test_si_el_caso_espera_a_una_persona_tampoco(self):
        self.bien(self.agente_zona, 'pasar_a_persona', {'caso_id': self.caso.id, 'nota': 'Quiere negociar'})
        resultado = self.responder()
        self.assertFalse(resultado['ok'], resultado)
        self.assertIn('espera a una persona', resultado['error'])
        self.assertFalse(self.envios())

    def test_la_guardia_recibe_las_reglas_de_la_zona_y_el_texto_como_de_un_agente(self):
        datos = self.bien(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': RESPUESTA})
        self.assertTrue(datos['enviado'])
        llamada = self.guardia.call_args.kwargs
        self.assertEqual(llamada['autor'], 'agente')
        self.assertTrue(llamada['zona']['activo'], 'la guardia con las reglas de la Zona, no la general')
        self.assertEqual([e['canal'] for e in self.envios()], ['whatsapp_qr'])

    def test_queda_en_el_libro_como_del_agente_por_el_mcp_y_ligado_a_su_accion(self):
        datos = self.bien(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': RESPUESTA})
        self.assertEqual((datos['caso_id'], datos['canal'], datos['escrito_por']),
                         (self.caso.id, 'whatsapp_qr', self.agente_gerencia.name))
        accion = self.acciones('responder_conversacion', self.agente_gerencia)[:1]
        asiento = self.libro(self.caso, 'mensaje')[-1]
        self.assertEqual((asiento.canal, asiento.usuario_id, asiento.brian_accion_id),
                         ('mcp', self.agente_gerencia, accion))
        mensaje = self.env['dcasa.mensaje'].browse(datos['mensaje_id'])
        self.assertTrue(mensaje.dcasa_brian_ia)

    def test_un_reintento_no_sale_dos_veces(self):
        primero = self.bien(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': RESPUESTA})
        segundo = self.bien(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': RESPUESTA})
        self.assertEqual((primero['ya_estaba'], segundo['ya_estaba']), (False, True))
        self.assertEqual(len(self.envios()), 1)

    def test_los_otros_frenos_del_qr_tambien_valen(self):
        self.partner.sudo().dcasa_no_contactar = True
        self.assertIn('pidió que no le escribamos', self.responder()['error'])
        self.partner.sudo().dcasa_no_contactar = False
        self.guardia.side_effect = lambda *a, **k: {'ok': False, 'texto': '', 'quitado': [], 'avisos': [],
                                                    'causa': 'no_se_pudo_revisar'}
        self.assertIn('guardia', self.responder()['error'])
        self.assertFalse(self.envios())

    def test_con_el_boton_rojo_sigue_igual(self):
        self.za._pausar(self.persona)
        self.assertEqual(self.responder()['error'], AZ.MENSAJE_PAUSA_DE_LA_ZONA)

    def test_el_whatsapp_oficial_y_lo_que_no_es_de_la_zona_siguen_como_siempre(self):
        # El oficial del mismo cliente (ventana abierta): el agente de gerencia contesta todo, como decidió la dueña.
        self.del_cliente(self.oficial, 'Hola de nuevo, por el oficial', minutos=1)
        self.worker.reset_mock()
        datos = self.bien(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.oficial.id, 'texto': RESPUESTA})
        self.assertEqual(datos['canal'], 'whatsapp_cloud')
        self.assertNotIn('caso_id', datos, 'es el camino general')
        self.assertEqual([e['canal'] for e in self.envios()], ['whatsapp_cloud'])
        # Un caso ya cerrado: su chat ya no es «de la Zona»; sigue el camino de siempre.
        self.Caso.with_user(self.persona).za_descartar(self.caso.id, 'otro')
        self.worker.reset_mock()
        datos = self.bien(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': 'Gracias por avisarnos.'})
        self.assertNotIn('caso_id', datos)

    def test_el_texto_tiene_que_ser_texto(self):
        resultado = self.correr(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': self.chat.id, 'texto': 5})
        self.assertFalse(resultado['ok'])
        self.assertFalse(self.envios())


@tagged('post_install', '-at_install')
class TestM7DescartarLoDecideSiempreUnaPersona(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, _c, _l, self.caso = self.cliente_de_la_zona('Tomás Arosemena', '61031010')

    def descartar(self, usuario, **extra):
        return self.correr(usuario, 'descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro', **extra})

    def test_sin_haber_leido_nada_igual_queda_por_confirmar(self):
        for usuario in (self.agente_zona, self.agente_gerencia, self.agente_doble):
            resultado = self.descartar(usuario)
            self.assertTrue(resultado.get('requiere_confirmacion'), f'{usuario.login}: {resultado}')
            self.assertEqual(self.env['brian.accion'].browse(resultado['accion_id']).estado, 'por_confirmar')
        self.assertTrue(self.caso.abierto, 'ninguno lo descartó solo')

    def test_darlo_por_perdido_con_registrar_resultado_tambien(self):
        resultado = self.correr(self.agente_zona, 'registrar_resultado', {
            'caso_id': self.caso.id, 'etapa': 'perdida', 'motivo': 'no_le_interesa'})
        self.assertTrue(resultado.get('requiere_confirmacion'), resultado)
        self.assertTrue(self.caso.abierto)
        # Lo demás de registrar_resultado sigue directo: es parte del trabajo.
        self.assertEqual(self.bien(self.agente_zona, 'registrar_resultado', {
            'caso_id': self.caso.id, 'etapa': 'contactado'})['cambios'], ['contactado'])

    def test_la_persona_lo_permite_y_se_hace_como_el_agente(self):
        resultado = self.correr(self.agente_zona, 'registrar_resultado', {
            'caso_id': self.caso.id, 'etapa': 'perdida', 'motivo': 'no_le_interesa'})
        permitido = self.herramientas(self.persona).confirmar_de_agente(resultado['accion_id'])
        self.assertTrue(permitido['ok'], permitido)
        self.assertEqual((self.caso.etapa, self.caso.motivo_perdida), ('perdido', 'no_le_interesa'))
        accion = self.env['brian.accion'].browse(resultado['accion_id'])
        self.assertEqual((accion.estado, accion.confirmado_por), ('hecha', self.persona))

    def test_quien_no_es_agente_sigue_directo(self):
        """Gerencia en el chat de Brian (sin llave de agente) no pasa por esto: lo suyo es lo de siempre."""
        datos = self.bien(self.gerente, 'descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro'})
        self.assertEqual(datos['etapa'], 'perdido')

    def test_lo_que_ya_era_seguro_se_queda_como_estaba(self):
        for nombre in ('atender', 'devolver_al_asistente', 'pasar_a_persona', 'escribir_al_cliente',
                       'registrar_resultado', 'crear_tarea_de_llamada'):
            self.assertTrue(self.env['brian.herramientas']._todas()[nombre]['segura_con_adjuntos'], nombre)
        resultado = self.correr(self.agente_zona, 'atender', {'caso_id': self.caso.id})
        self.assertTrue(resultado['ok'], resultado)


@tagged('post_install', '-at_install')
class TestElResumenDeLoQueEsperaPermiso(AgenteZaCase):

    def setUp(self):
        super().setUp()
        abrir_las_herramientas_de_permiso(self)
        self.partner, _c, _l, self.caso = self.cliente_de_la_zona('Tomás Arosemena', '61031011')

    def test_descartar_dice_el_cliente_el_motivo_y_lo_que_pasa_en_una_sola_voz(self):
        self.bien(self.agente_zona, 'cola_de_ataque')   # acaba de leer mensajes de clientes
        resultado = self.correr(self.agente_zona, 'descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro'})
        self.assertEqual(resultado['resumen'], (
            '🤖 El agente «Hark Zona» te pide permiso para descartar a Tomás Arosemena de la cola (motivo: otro). Si '
            'lo permites, se cierra su caso, se cancela lo que estaba programado, se anulan sus cotizaciones abiertas '
            'sin pagar y Juan deja de seguirlo. Te lo pregunto porque el agente acaba de leer mensajes de clientes y, '
            'después de eso, nada se hace sin tu visto bueno.'))
        texto = resultado['resumen']
        for sobra in ('Caso id', 'Motivo:', '•', 'Brian', 'acabo de'):
            self.assertNotIn(sobra, texto)

    def test_sin_haber_leido_nada_dice_que_descartar_lo_decide_siempre_una_persona(self):
        resultado = self.correr(self.agente_zona, 'descartar_lead', {
            'caso_id': self.caso.id, 'motivo': 'compro_en_otro_lado'})
        self.assertIn('descartar a Tomás Arosemena de la cola (motivo: compró en otro lado)', resultado['resumen'])
        self.assertTrue(resultado['resumen'].endswith(f'Te lo pregunto porque {PORQUE_SIEMPRE}'))
        self.assertNotIn(PORQUE_LEYO, resultado['resumen'])

    def test_dar_por_perdido_con_registrar_resultado_dice_lo_mismo(self):
        resultado = self.correr(self.agente_zona, 'registrar_resultado', {
            'caso_id': self.caso.id, 'etapa': 'perdida', 'motivo': 'no_le_interesa'})
        self.assertIn('te pide permiso para dar por perdido a Tomás Arosemena (motivo: no le interesa)',
                      resultado['resumen'])

    def test_un_celular_puesto_de_nombre_sale_enmascarado(self):
        self.partner.sudo().name = '+507 6103-1011'
        resultado = self.correr(self.agente_zona, 'descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro'})
        self.assertIn('descartar a ••••1011 de la cola', resultado['resumen'])
        self.assertNotIn('61031011', resultado['resumen'].replace('-', ''))

    def test_cada_herramienta_de_la_zona_tiene_su_resumen_propio_con_el_nombre(self):
        politica = self.env['brian.politica']
        argumentos = {
            'descartar_lead': {'motivo': 'otro'}, 'registrar_resultado': {'etapa': 'cotizado'},
            'escribir_al_cliente': {'texto': TEXTO}, 'atender': {}, 'devolver_al_asistente': {},
            'pasar_a_persona': {'nota': 'Quiere negociar'}, 'crear_tarea_de_llamada': {'cuando': '2099-01-01'},
            'cotizar': {'lineas': [{'producto_id': 1}]}, 'quitar_linea_cotizacion_za': {'linea_id': 1},
            'enviar_cotizacion_por_qr': {}, 'enviar_foto_por_qr': {}, 'enviar_pago_por_qr': {'como': 'yappy'},
            'enviar_factura_por_qr': {}, 'proponer_comprobante': {},
        }
        for nombre, datos in argumentos.items():
            spec = self.env['brian.herramientas']._todas()[nombre]
            resumen = politica.resumir(spec, {'caso_id': self.caso.id, **datos})
            self.assertIn('Tomás Arosemena', resumen, nombre)
            self.assertNotIn('Caso id', resumen, nombre)
            self.assertIn('Si lo permites', resumen, nombre)

    def test_las_demas_herramientas_siguen_con_el_texto_generico_pero_en_voz_del_agente(self):
        self.bien(self.agente_zona, 'cola_de_ataque')
        resultado = self.correr(self.agente_zona, 'prueba_za_pide_permiso', {'cliente': 'Marta'})
        self.assertTrue(resultado.get('requiere_confirmacion'), resultado)
        self.assertIn('• Cliente: Marta', resultado['resumen'], 'el genérico de siempre')
        self.assertIn('el agente acaba de leer mensajes de clientes', resultado['resumen'])
        self.assertNotIn('acabo de leer', resultado['resumen'])

    def test_para_una_persona_en_el_chat_de_brian_sigue_la_voz_de_brian(self):
        estado = {'texto_externo': True}   # acaba de leer textos de clientes en el chat
        resultado = self.herramientas(self.gerente).with_context(brian_turno_estado=estado).ejecutar(
            'descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro'})
        self.assertTrue(resultado.get('requiere_confirmacion'), resultado)
        self.assertTrue(resultado['resumen'].startswith('Descartar a Tomás Arosemena de la cola (motivo: otro).'))
        self.assertIn('Te lo pregunto porque acabo de leer textos que escribieron clientes', resultado['resumen'])
        self.assertNotIn('🤖', resultado['resumen'])


@tagged('post_install', '-at_install')
class TestLasTareasSonParaPersonasDeVerdad(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, _c, _l, self.caso, self.chat = self.caso_con_chat('Tarea Cliente', '61031020')

    def actividades(self):
        return self.env['mail.activity'].sudo().search([('res_model', '=', 'dcasa.za.caso'),
                                                        ('res_id', '=', self.caso.id)])

    def sin_el_celular(self, texto):
        for completo in ('61031020', '6103-1020', '6103 1020'):
            self.assertNotIn(completo, texto or '')

    def test_es_persona_de_verdad(self):
        tecnico = new_test_user(self.env, login='za_juan_tecnico', name='Juan técnico',
                                groups='base.group_user,dcasa_conversaciones.group_juan')
        esperado = {self.persona: True, self.persona_con_llave: True, self.vendedora: True, self.agente_zona: False,
                    self.agente_gerencia: False, self.agente_doble: False, tecnico: False, self.portal: False}
        for usuario, es in esperado.items():
            self.assertEqual(usuario._za_es_persona_real(), es, usuario.login)
        archivada = new_test_user(self.env, login='za_persona_archivada', name='Archivada',
                                  groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        archivada.active = False
        self.assertFalse(archivada._za_es_persona_real())

    def test_pasar_a_persona_y_la_tarea_no_mandan_correo_ni_llevan_el_celular(self):
        enviados = self.telegram(self.persona)
        correos = self.env['mail.mail'].sudo().search_count([])
        self.bien(self.agente_zona, 'pasar_a_persona', {'caso_id': self.caso.id, 'nota': 'Quiere negociar'})
        self.soltar_el_turno()
        self.bien(self.agente_zona, 'crear_tarea_de_llamada', {
            'caso_id': self.caso.id, 'cuando': (fields.Date.today() + timedelta(days=1)).isoformat(),
            'guion': 'Ofrecerle la cama queen que vio.'})
        self.assertEqual(self.env['mail.mail'].sudo().search_count([]), correos, 'ni un solo correo')
        self.assertFalse(self.env['mail.message'].sudo().search([('model', '=', 'dcasa.za.caso'),
                                                                 ('res_id', '=', self.caso.id)]))
        actividades = self.actividades()
        self.assertEqual(len(actividades), 2)
        self.assertEqual(actividades.user_id, self.persona)
        for actividad in actividades:
            self.sin_el_celular(actividad.summary)
            self.sin_el_celular(actividad.note)
        for _chat_id, texto in enviados:
            self.sin_el_celular(texto)
        for mensaje in self.chat.sudo().mensaje_ids:
            self.sin_el_celular(mensaje.texto)
        for asiento in self.libro(self.caso):
            self.sin_el_celular(asiento.detalle)

    def soltar_el_turno(self):
        self.caso.sudo().write({'reclamado_por': False, 'reclamado_hasta': False, 'espera_persona': False})

    def test_si_la_del_caso_es_un_agente_o_el_usuario_tecnico_va_a_una_persona_de_verdad(self):
        tecnico = new_test_user(self.env, login='za_juan_tecnico2', name='Juan técnico',
                                groups='base.group_user,dcasa_conversaciones.group_juan')
        for impostor in (self.agente_gerencia, self.agente_zona, tecnico):
            self.caso.sudo().write({'persona_id': impostor.id, 'espera_persona': False, 'reclamado_por': False})
            self.actividades().unlink()
            self.bien(self.agente_zona, 'crear_tarea_de_llamada', {
                'caso_id': self.caso.id, 'cuando': (fields.Date.today() + timedelta(days=2)).isoformat(),
                'guion': f'Para {impostor.login}'})
            self.assertEqual(self.actividades().user_id & (self.agente_gerencia | self.agente_zona | tecnico),
                             self.env['res.users'], impostor.login)
            self.assertTrue(self.actividades().user_id._za_es_persona_real(), impostor.login)
        # La persona que además usa su llave de agente SÍ es una persona.
        self.caso.sudo().write({'persona_id': self.persona_con_llave.id})
        self.actividades().unlink()
        self.bien(self.agente_zona, 'crear_tarea_de_llamada', {
            'caso_id': self.caso.id, 'cuando': (fields.Date.today() + timedelta(days=3)).isoformat(), 'guion': 'x'})
        self.assertEqual(self.actividades().user_id, self.persona_con_llave)

    def test_pasar_a_persona_tampoco_se_la_deja_a_un_agente(self):
        self.caso.sudo().write({'persona_id': self.agente_gerencia.id})
        datos = self.bien(self.agente_zona, 'pasar_a_persona', {'caso_id': self.caso.id, 'nota': 'Hablar'})
        self.assertNotIn(datos['persona'], (self.agente_gerencia.name, self.agente_zona.name))
        self.assertTrue(self.actividades().user_id._za_es_persona_real())

    def test_sin_ninguna_persona_de_verdad_dice_que_no_hay(self):
        self.env['res.users']._za_personas().sudo().write({'active': False})
        resultado = self.correr(self.agente_zona, 'crear_tarea_de_llamada', {
            'caso_id': self.caso.id, 'cuando': (fields.Date.today() + timedelta(days=1)).isoformat(), 'guion': 'x'})
        self.assertFalse(resultado['ok'])
        self.assertIn('No hay ninguna persona de la Zona activa', resultado['error'])
        self.assertFalse(self.actividades())

    def test_la_actividad_se_niega_a_un_agente(self):
        caso = self.caso.sudo()
        with self.assertRaises(UserError):
            caso._za_actividad('mail.mail_activity_data_todo', self.agente_gerencia, 'Validar el comprobante')
        caso._za_actividad('mail.mail_activity_data_todo', self.persona, 'Validar el comprobante')
        self.assertEqual(self.actividades().user_id, self.persona)

    def test_un_celular_puesto_de_nombre_no_sale_entero_en_la_tarea_ni_en_el_aviso(self):
        self.partner.sudo().name = '+507 6103-1020'
        enviados = self.telegram(self.persona)
        self.bien(self.agente_zona, 'pasar_a_persona', {'caso_id': self.caso.id, 'nota': 'Hablar'})
        self.soltar_el_turno()
        self.bien(self.agente_zona, 'crear_tarea_de_llamada', {
            'caso_id': self.caso.id, 'cuando': (fields.Date.today() + timedelta(days=1)).isoformat(), 'guion': 'x'})
        for actividad in self.actividades():
            self.assertIn('••••1020', actividad.summary)
            self.sin_el_celular(actividad.summary)
        self.assertTrue(any('••••1020' in texto for _c, texto in enviados))
        for _chat_id, texto in enviados:
            self.sin_el_celular(texto)


@tagged('post_install', '-at_install')
class TestElCatalogoDelAgenteDeLaZona(AgenteCierreCase):

    def test_buscar_y_ver_producto_funcionan_con_solo_la_etiqueta(self):
        datos = self.bien(self.agente_zona, 'buscar_productos', {'texto': 'cierre de prueba'})
        self.assertGreaterEqual(datos['encontrados'], 2)
        self.assertFalse({'existencias', 'existencias_total', 'existencias_por_almacen'} & claves_de(datos))
        cama = next(p for p in datos['productos'] if p['codigo'] == 'ZC-CAMA')
        self.assertIn(cama['disponibilidad'], ('disponible', 'pocas'))
        ficha = self.bien(self.agente_zona, 'ver_producto', {'producto': 'ZC-CAMA'})
        self.assertFalse({'existencias', 'existencias_total', 'existencias_por_almacen'} & claves_de(ficha))
        self.assertIn(ficha['disponibilidad'], ('disponible', 'pocas'))
        self.assertEqual(ficha['codigo'], 'ZC-CAMA')

    def test_el_filtro_de_agotados_tambien_y_dice_agotado(self):
        datos = self.bien(self.agente_zona, 'buscar_productos', {'texto': 'mesa agotada', 'disponibilidad': 'agotados'})
        (mesa,) = [p for p in datos['productos'] if p['codigo'] == 'ZC-AGO']
        self.assertEqual(mesa['disponibilidad'], 'agotado')
        self.assertFalse({'existencias'} & claves_de(datos))

    def test_gerencia_y_el_agente_de_gerencia_siguen_con_sus_numeros(self):
        for usuario in (self.gerencia, self.agente_gerencia):
            datos = self.bien(usuario, 'buscar_productos', {'texto': 'cierre de prueba'})
            cama = next(p for p in datos['productos'] if p['codigo'] == 'ZC-CAMA')
            self.assertEqual(cama['existencias'], 5, usuario.login)
            self.assertNotIn('disponibilidad', cama)
            self.assertEqual(self.bien(usuario, 'ver_producto', {'producto': 'ZC-CAMA'})['existencias_total'], 5)

    def test_el_error_de_acceso_de_un_agente_nunca_lista_grupos(self):
        abrir_las_herramientas_de_permiso(self)
        resultado = self.correr(self.agente_zona, 'prueba_za_sin_permiso_de_stock')
        self.assertFalse(resultado['ok'], resultado)
        for sobra in ('groups', 'grupos', 'Inventory', 'Inventario', '\t-', 'administrator'):
            self.assertNotIn(sobra, resultado['error'])
        self.assertIn('stock.move', resultado['error'], 'sí dice qué no pudo')
        self.assertEqual(self.acciones('prueba_za_sin_permiso_de_stock', self.agente_zona)[:1].estado, 'error')

    def test_sin_lista_de_grupos_con_el_mensaje_de_verdad_de_odoo(self):
        from odoo.addons.dcasa_brian.models.registro import sin_lista_de_grupos
        try:
            self.env['stock.move'].with_user(self.agente_zona).search([], limit=1)
        except AccessError as error:
            mensaje = error.args[0]
        self.assertIn('\n\n', mensaje)
        limpio = sin_lista_de_grupos(mensaje)
        self.assertNotIn('\n', limpio)
        self.assertTrue(mensaje.startswith(limpio))
        self.assertEqual(sin_lista_de_grupos('Sin párrafos'), 'Sin párrafos')
        self.assertEqual(sin_lista_de_grupos(''), '')


@tagged('post_install', '-at_install')
class TestAtenderDiceQueElServidorFijaElTiempo(AgenteZaCase):

    def test_la_descripcion_y_el_parametro_lo_dicen(self):
        ficha = self.env['brian.herramientas']._todas()['atender']
        self.assertIn('lo fija el servidor', ficha['descripcion'])
        self.assertIn('lo fija el servidor', ficha['parametros']['minutos']['description'])
