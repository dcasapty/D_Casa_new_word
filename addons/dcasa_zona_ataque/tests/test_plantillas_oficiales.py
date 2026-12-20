"""Las plantillas del WhatsApp oficial para el agente de la Zona (piloto de la API oficial de Meta, 2026-12-11): las
herramientas MCP ``plantillas_oficiales`` y ``enviar_plantilla_oficial`` con los frenos de la Zona, y que lo mandado
cuente para la atribución de 30 días.

El Worker de Juan va simulado (``ZaCase``): ninguna prueba le habla a Meta."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models.herramientas_za_plantillas import HERRAMIENTAS_DE_PLANTILLAS, interes_de_la_plantilla
from .common import AHORA
from .common_medicion import MedicionCase, dia
from .comun_agentes_za import AgenteZaCase
from .comun_agentes_za_cierre import AgenteCierreCase
from .test_herramientas_za_commit import sin_savepoints

LISTA = 'plantillas_oficiales'
ENVIAR = 'enviar_plantilla_oficial'


class PlantillasZonaCase(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso = self.caso_de('Marta Plantilla', '61008901')
        self.ajustes_juan = self.env['dcasa.juan.ajustes'].obtener()
        self.ajustes_juan.write({'plantillas_oficiales_activas': True, 'canal_whatsapp_cloud': True})
        self.plantilla = self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes')
        self.plantilla.estado = 'aprobada'
        self.worker.reset_mock()

    def plantillas_enviadas(self):
        return [c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/plantilla')]

    def mandar(self, usuario=None, **extra):
        return self.correr(usuario or self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma', **extra})

    def no_sale(self, patron, usuario=None, **extra):
        resultado = self.mandar(usuario, **extra)
        self.assertFalse(resultado.get('ok'), resultado)
        self.assertRegex(resultado.get('error') or '', patron)
        self.assertEqual(self.plantillas_enviadas(), [], 'no se le habló al Worker')
        self.assertFalse(self.env['dcasa.mensaje'].sudo().search([('plantilla_id', '!=', False)]))
        return resultado['error']


@tagged('post_install', '-at_install')
class TestComoEstanDeclaradasLasPlantillas(PlantillasZonaCase):

    def test_nivel_categoria_grupos_y_apertura_a_agentes(self):
        todas = self.env['brian.herramientas']._todas()
        lista, enviar = todas[LISTA], todas[ENVIAR]
        self.assertEqual((lista['nivel'], lista['categoria'], lista['agentes'], lista['confirma']),
                         ('lectura', 'ventas', True, False))
        self.assertEqual((enviar['nivel'], enviar['categoria'], enviar['agentes'], enviar['confirma']),
                         ('construccion', 'ventas', True, True), 'el envío confirma por dentro (como los del QR)')
        self.assertEqual(enviar['requeridos'], ['caso_id', 'plantilla', 'producto'])
        self.assertEqual(enviar['grupos'], (('dcasa_zona_ataque.group_za_agente', 'sales_team.group_sale_manager',
                                             'base.group_system'),))

    def test_cae_bajo_los_bloqueos_de_los_agentes(self):
        self.assertLessEqual(HERRAMIENTAS_DE_PLANTILLAS, self.la_zona())
        self.assertLessEqual(HERRAMIENTAS_DE_PLANTILLAS, self.env['brian.herramientas']._za_herramientas_propias())
        self.assertIn(ENVIAR, self.env['brian.agentes']._za_herramientas_con_cliente())

    def test_las_ven_los_agentes_y_gerencia_y_no_la_persona_ni_la_vendedora(self):
        for usuario in (self.agente_zona, self.agente_gerencia, self.gerente, self.admin):
            self.assertLessEqual(HERRAMIENTAS_DE_PLANTILLAS, self.nombres(usuario), usuario.login)
        for usuario in (self.persona, self.vendedora, self.interno, self.caja):
            self.assertFalse(HERRAMIENTAS_DE_PLANTILLAS & self.nombres(usuario), usuario.login)

    def test_no_se_agregaron_metodos_publicos(self):
        for modelo in ('brian.herramientas', 'brian.agentes'):
            publicos = [n for n in dir(type(self.env[modelo])) if 'plantilla' in n and not n.startswith('_')]
            self.assertEqual(publicos, [], modelo)


@tagged('post_install', '-at_install')
class TestLaRespuestaALaPlantillaEsDePersonaAPersona(PlantillasZonaCase):
    """Decisión de la dueña (2026-12-17): cuando la Zona manda una plantilla, lo que conteste el cliente lo atiende
    la persona de la Zona, no Juan. La persona se lo puede devolver a Juan caso por caso; con el ajuste «Juan contesta
    las respuestas a las plantillas» encendido, como antes."""

    def telegram(self):
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        Enlace.create({'user_id': self.persona.id, 'chat_id': '111'})
        parche = patch.object(type(Enlace), '_enviar', lambda _e, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados

    def mandar_como_persona(self):
        """La persona la manda desde la pantalla de la Zona (así el turno es suyo)."""
        return self.Caso.with_user(self.persona).za_enviar_plantilla(self.caso.id, 'seguimiento_interes',
                                                                     'Cama King Roma')

    def test_al_salir_la_plantilla_el_chat_queda_con_la_persona(self):
        self.mandar()
        oficial = self.oficial.sudo()
        self.assertEqual((oficial.estado, oficial.asignada_a, oficial.pausada_hasta), ('humano', self.persona, False))
        self.assertFalse(oficial._controla_bot(), 'Juan calla')
        with freeze_time(fields.Datetime.now() + timedelta(days=2)):
            oficial._normalizar_pausa()
            self.assertEqual(oficial.estado, 'humano', 'no vuelve solo: hasta que lo devuelvan')

    def test_juan_no_contesta_la_respuesta_y_la_persona_se_entera(self):
        avisos = self.telegram()
        self.mandar_como_persona()
        self.del_cliente(self.oficial, 'Sí, me interesa la cama', minutos=5)
        oficial = self.oficial.sudo()
        self.assertEqual(oficial.estado, 'humano')
        self.assertFalse(oficial._controla_bot(), 'Juan no contesta la respuesta')
        self.caso.invalidate_recordset()
        self.assertTrue(self.caso.espera_respuesta)
        cola = self.Caso.with_user(self.persona).za_cola(filtro='respondieron', limite=100)
        self.assertIn(self.caso.id, [c['id'] for c in cola['casos']])
        self.assertTrue(any('WhatsApp oficial' in texto for _c, texto in avisos), avisos)
        # La persona le contesta por el oficial (la ventana está abierta) y Juan sigue sin volver solo.
        res = self.Caso.with_user(self.persona).za_enviar(self.caso.id, 'Hola, con gusto te ayudo')
        self.assertEqual(res['conversacion_id'], self.oficial.id)
        self.assertEqual((oficial.estado, oficial.pausada_hasta), ('humano', False))

    def test_la_persona_se_lo_devuelve_a_juan_desde_la_zona_o_desde_conversaciones(self):
        self.mandar_como_persona()
        self.del_cliente(self.oficial, 'Sí, me interesa la cama', minutos=5)
        oficial = self.oficial.sudo()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(self.caso.id, 'Dale tú los precios')
        self.assertEqual((oficial.estado, oficial.nota_para_el_bot), ('bot', 'Dale tú los precios'))
        self.assertTrue(oficial._controla_bot(), 'Juan contesta como siempre')
        # Otra vez con la persona y de vuelta desde la pantalla de Conversaciones.
        oficial._poner_en_humano(usuario=self.persona, minutos=0)
        resumen = self.Conversacion.with_user(self.persona).devolver(self.oficial.id)
        self.assertEqual(oficial.estado, 'bot')
        self.assertEqual(resumen['id'], self.oficial.id)

    def test_el_agente_se_lo_devuelve_a_juan_por_el_mcp(self):
        self.mandar()
        self.bien(self.agente_zona, 'devolver_al_asistente', {'caso_id': self.caso.id})
        self.assertEqual(self.oficial.sudo().estado, 'bot')

    def test_con_el_ajuste_encendido_juan_contesta_como_antes(self):
        self.za.juan_contesta_plantillas = True
        datos = self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        self.assertEqual(self.oficial.sudo().estado, 'bot')
        self.assertIn('Juan le responde', datos['nota'])
        self.del_cliente(self.oficial, 'Sí, me interesa la cama', minutos=5)
        self.assertTrue(self.oficial.sudo()._controla_bot())

    def test_el_ajuste_viene_apagado_y_solo_gerencia_lo_cambia(self):
        self.assertFalse(self.env['dcasa.za.ajustes'].obtener().juan_contesta_plantillas)
        with self.assertRaises(AccessError):
            self.env['dcasa.za.ajustes'].obtener().with_user(self.persona).write({'juan_contesta_plantillas': True})
        self.env['dcasa.za.ajustes'].obtener().with_user(self.gerente).write({'juan_contesta_plantillas': True})


@tagged('post_install', '-at_install')
class TestVerLasPlantillas(PlantillasZonaCase):

    def test_apagado_de_fabrica_dice_por_que_y_no_lista_nada(self):
        self.ajustes_juan.plantillas_oficiales_activas = False
        datos = self.bien(self.agente_zona, LISTA)
        self.assertFalse(datos['encendidas'])
        self.assertIn('apagadas', datos['por_que_no'])
        self.assertEqual(datos['plantillas'], [])

    def test_encendido_lista_solo_las_aprobadas_con_sus_variables(self):
        datos = self.bien(self.agente_zona, LISTA)
        self.assertTrue(datos['encendidas'])
        self.assertIsNone(datos['por_que_no'])
        self.assertEqual([p['nombre'] for p in datos['plantillas']], ['seguimiento_interes'], 'la otra sigue pendiente')
        plantilla = datos['plantillas'][0]
        self.assertEqual([(v['hueco'], v['clave'], v['la_pones_tu']) for v in plantilla['variables']],
                         [('{{1}}', 'nombre', False), ('{{2}}', 'firma', False), ('{{3}}', 'producto', True)])
        self.assertIn('{{3}}', plantilla['texto'])
        self.assertNotIn('$', plantilla['texto'])

    def test_los_numeros_del_mes_son_un_estimado_y_nunca_un_dato_de_meta(self):
        este_mes = self.bien(self.agente_zona, LISTA)['este_mes']
        self.assertEqual((este_mes['enviadas'], este_mes['gasto_estimado_usd'], este_mes['tope_usd']), (0, 0.0, 3000.0))
        self.assertIn('estimado', este_mes['nota'])
        self.assertEqual(este_mes['quedan_aprox'], 23076, '3000 / 0.13, redondeado hacia abajo')

    def test_sin_ninguna_aprobada_lo_dice(self):
        self.plantilla.estado = 'pausada'
        datos = self.bien(self.agente_zona, LISTA)
        self.assertEqual(datos['plantillas'], [])
        self.assertIn('ninguna plantilla aprobada', datos['por_que_no'])


@tagged('post_install', '-at_install')
class TestMandarUnaPlantilla(PlantillasZonaCase):

    def test_sale_firmada_por_quien_escribe_y_queda_en_el_chat_oficial_el_libro_y_el_aviso(self):
        datos = self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        self.assertTrue(datos['enviado'])
        self.assertEqual((datos['canal'], datos['plantilla'], datos['escrito_por']),
                         ('whatsapp_cloud', 'seguimiento_interes', 'Hark Zona'))
        llamada = self.plantillas_enviadas()[0]
        cuerpo = llamada.kwargs['json']
        self.assertEqual(cuerpo['canal'], 'whatsapp_cloud')
        self.assertEqual(cuerpo['id_externo'], self.oficial.id_externo)
        self.assertEqual(cuerpo['plantilla']['variables'], ['Marta', 'Hark', 'Cama King Roma'],
                         'la firma es el nombre de pila del usuario que escribe, no un nombre fijo')
        # En el chat OFICIAL del caso, marcado como de un agente de IA.
        mensaje = self.env['dcasa.mensaje'].sudo().browse(datos['mensaje_id'])
        self.assertEqual((mensaje.conversacion_id, mensaje.plantilla_id, mensaje.usuario_id),
                         (self.oficial, self.plantilla, self.agente_zona))
        self.assertTrue(mensaje.dcasa_brian_ia)
        # En el libro de la Zona.
        eventos = self.libro(self.caso, 'mensaje')
        self.assertEqual(len(eventos), 1)
        self.assertEqual((eventos[0].canal, eventos[0].usuario_id, eventos[0].datos['plantilla']),
                         ('mcp', self.agente_zona, 'seguimiento_interes'))
        # 2026-12-17: Juan NO contesta la respuesta: el chat oficial queda con la persona de la Zona, sin tiempo.
        oficial = self.oficial.sudo()
        self.assertEqual((oficial.estado, oficial.asignada_a, oficial.pausada_hasta), ('humano', self.persona, False))
        self.assertIn('Juan no contesta', datos['nota'])
        # La Zona ya le escribió: el caso sale de «Nuevo» (no vuelve arriba de la cola) y queda como contactado.
        self.caso.invalidate_recordset()
        self.assertEqual(self.caso.etapa, 'contactado')
        self.assertTrue(self.caso.contactado_en)

    def test_el_nombre_se_puede_dar_y_el_producto_no_lleva_precios(self):
        datos = self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma',
            'nombre': 'Martica'})
        self.assertEqual(self.plantillas_enviadas()[0].kwargs['json']['plantilla']['variables'][0], 'Martica')
        self.assertTrue(datos['enviado'])

    def test_un_producto_con_precio_o_vacio_no_sale(self):
        for producto in ('Cama King a $100', '', '   ', 'Cama por 50 USD'):
            self.no_sale('Faltan datos|precios', producto=producto)

    def test_un_codigo_de_modelo_no_es_un_precio(self):
        """2026-12-17: «6220» es el modelo de la cama, no un precio. Lo que sí parece un precio sigue sin salir."""
        for producto in ('Cama 6220 a $899', 'precio de la 6220', 'Cama 6220 en 450', 'Cama 1,200', 'Cama 899.00'):
            self.no_sale('Faltan datos|precios', producto=producto)
        datos = self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama 6220'})
        self.assertTrue(datos['enviado'])
        self.assertEqual(self.plantillas_enviadas()[0].kwargs['json']['plantilla']['variables'][2], 'Cama 6220')

    def test_lo_que_le_interesa_en_la_plantilla_regla_pura(self):
        for producto, esperado in (('6220', '6220'), ('King 6877.', 'King 6877'),
                                   ('Cama Roma Queen', 'Cama Roma Queen'), ('Sofá $899', ''),
                                   ('B/. 300 la cama', ''), ('Cama por 50 USD', ''),
                                   ('Precio especial', ''), ('1 × [COL-001] Colchón Queen', ''), ('', '')):
            with self.subTest(producto=producto):
                self.assertEqual(interes_de_la_plantilla(producto), esperado)

    def test_una_plantilla_que_no_existe_o_sin_aprobar_no_sale(self):
        self.no_sale('No existe la plantilla', plantilla='inventada')
        self.no_sale('no sale', plantilla='cotizacion_vigente')   # pendiente de Meta

    def test_apagado_no_sale_nada(self):
        self.ajustes_juan.plantillas_oficiales_activas = False
        self.no_sale('apagadas')

    def test_el_tope_del_mes_frena(self):
        self.ajustes_juan.write({'plantillas_precio_usd': 10.0, 'plantillas_tope_mensual_usd': 5.0})
        self.no_sale('Se llegó al tope')

    def test_el_boton_rojo_la_corta(self):
        self.za._pausar(self.persona)
        self.no_sale('pausada')

    def test_un_caso_cerrado_no_sale(self):
        self.por_el_mcp(self.agente_zona).za_descartar(self.caso.id, 'otro')
        self.no_sale('no está en la cola de la Zona')

    def test_no_contactar_no_sale(self):
        self.partner.dcasa_no_contactar = True
        self.no_sale('pidió que no le escribamos')

    def test_quien_ya_compro_no_sale(self):
        with patch.object(type(self.partner), '_dcasa_conv_ya_compro', lambda partner: True):
            self.no_sale('ya es cliente')

    def test_el_turno_de_otra_persona_la_frena(self):
        self.caso.sudo().write({'reclamado_por': self.persona.id,
                                'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=30)})
        self.no_sale('Lo atiende Pamela Zona')

    def test_quien_escribio_hace_menos_de_24_horas_se_le_escribe_normal(self):
        self.oficial.sudo().ultimo_mensaje_cliente = fields.Datetime.now() - timedelta(hours=2)
        self.no_sale('24|escribió hace menos|volvió a escribir')

    def test_un_cliente_que_no_venia_por_el_oficial_no_sale(self):
        self.caso.sudo().conversacion_oficial_id = False
        self.no_sale('no venía por el WhatsApp oficial')

    def con_cotizacion(self, nombre, celular):
        """Un cliente que nunca le escribió al oficial pero dejó su celular en una cotización de tienda."""
        partner = self.env['res.partner'].create({'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}',
                                                  'email': f'{celular}@example.com'})
        producto = self.env['product.product'].create({'name': 'Cama Prueba Plantilla', 'list_price': 300.0,
                                                       'sale_ok': True})
        self.env['sale.order'].create({'partner_id': partner.id, 'order_line': [
            (0, 0, {'product_id': producto.id, 'product_uom_qty': 1})]})
        caso = self.Caso._abrir(partner, 'propio', ingreso_por='persona', origen='propio', usuario=self.persona,
                                canal='pantalla', persona=self.persona)
        return partner, caso

    def test_quien_nunca_escribio_pero_tiene_cotizacion_si_la_recibe_con_tope_del_dia(self):
        """Decisión del dueño (2026-12-18): carritos y cotizaciones de tienda también, máximo N al día."""
        self.env['ir.config_parameter'].sudo().set_param(
            'dcasa_conversaciones.plantillas_primer_contacto_por_dia', '1')
        partner, caso = self.con_cotizacion('Gerson Prueba', '61008950')
        self.assertTrue(caso._za_boton_plantilla(), 'la pantalla le ofrece la plantilla')
        resultado = self.Caso.with_user(self.persona).za_enviar_plantilla(caso.id, 'seguimiento_interes',
                                                                          'Cama King Roma')
        self.assertTrue(resultado['mensaje_id'])
        chat = caso.sudo().conversacion_oficial_id
        self.assertEqual((chat.canal, chat.partner_id, chat.dcasa_iniciada_por), ('whatsapp_cloud', partner, 'equipo'))
        self.assertEqual(chat.id_externo, '50761008950')
        otro, otro_caso = self.con_cotizacion('Freddy Prueba', '61008951')
        with self.assertRaisesRegex(UserError, 'tope del día'):
            self.Caso.with_user(self.persona).za_enviar_plantilla(otro_caso.id, 'seguimiento_interes',
                                                                  'Cama King Roma')
        sin_nada = self.env['res.partner'].create({'name': 'Sin Cotizacion', 'phone': '+507 6100-8952'})
        sin_caso = self.Caso._abrir(sin_nada, 'propio', ingreso_por='persona', origen='propio',
                                    usuario=self.persona, canal='pantalla', persona=self.persona)
        self.assertFalse(sin_caso._za_boton_plantilla())
        with self.assertRaisesRegex(UserError, 'ni tiene una cotización'):
            self.Caso.with_user(self.persona).za_enviar_plantilla(sin_caso.id, 'seguimiento_interes',
                                                                  'Cama King Roma')

    def test_una_plantilla_a_la_vez_hasta_que_conteste(self):
        self.assertTrue(self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})['enviado'])
        otra = self.mandar()
        self.assertFalse(otra.get('ok'))
        self.assertIn('Ya se le mandó una plantilla', otra['error'])
        self.assertEqual(len(self.plantillas_enviadas()), 1)

    def test_un_envio_fallido_no_cambia_el_caso(self):
        from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http  # noqa: PLC0415
        self.worker.side_effect = lambda *a, **k: respuesta_http(
            {'ok': False, 'error': 'whatsapp cloud 400: Template does not exist (código 132001)'}, 422)
        self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        self.caso.invalidate_recordset()
        self.assertEqual(self.caso.etapa, 'nuevo', 'no salió: el cliente sigue sin contactar')
        self.assertFalse(self.caso.contactado_en)

    def test_un_envio_que_meta_rechaza_queda_fallido_y_la_nota_lo_dice(self):
        from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http  # noqa: PLC0415
        self.worker.side_effect = lambda *a, **k: respuesta_http(
            {'ok': False, 'error': 'whatsapp cloud 400: Template does not exist (código 132001)'}, 422)
        datos = self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        self.assertFalse(datos['enviado'])
        self.assertEqual(datos['estado'], 'fallido')
        self.assertIn('132001', datos['nota'])
        self.assertIn('No se cobra', datos['nota'])

    def test_gerencia_tambien_puede_pero_con_su_firma(self):
        resultado = self.herramientas(self.gerente).ejecutar(ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        self.assertTrue(resultado['ok'], resultado)
        self.assertEqual(self.plantillas_enviadas()[0].kwargs['json']['plantilla']['variables'][1], 'Gerente')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaVentaDeUnaPlantillaEsDeLaZona(MedicionCase):
    """Decisión de la dueña (2026-12-11): las ventas que salen de un seguimiento de la Zona son de la Zona. Una
    plantilla es un mensaje de la Zona que renueva los 30 días, aunque vaya por el chat oficial y no por el del QR."""

    def setUp(self):
        super().setUp()
        self.partner, _oficial, _lead, self.caso = self.caso_nuevo('Plantilla Compra', '61100099')
        self.oficial = self.caso.sudo().conversacion_oficial_id
        self.plantilla = self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes')

    def plantilla_enviada_el(self, momento, estado='enviado'):
        mensaje, _creado = self.env['dcasa.mensaje'].sudo()._crear_si_no_existe({
            'conversacion_id': self.oficial.id, 'id_mensaje': self.env['dcasa.mensaje']._id_local(),
            'direccion': 'saliente', 'autor': 'vendedora', 'texto': 'Hola', 'ts': fields.Datetime.to_datetime(momento),
            'origen': 'odoo',
            'usuario_id': self.persona.id, 'estado_envio': estado, 'plantilla_id': self.plantilla.id,
            'plantilla_variables': ['x']})
        return mensaje

    def ventas(self):
        return self.caso.sudo().atribucion_ids.filtered(lambda v: v.estado == 'activa')

    def test_sin_plantilla_una_venta_a_los_45_dias_no_es_de_la_zona(self):
        self.factura(self.partner, cobro=dia(45))
        self.assertFalse(self.ventas())

    def test_una_plantilla_renueva_los_30_dias_aunque_vaya_por_el_chat_oficial(self):
        self.plantilla_enviada_el('2026-12-27 15:00:00')   # día 20 después del pase
        self.factura(self.partner, cobro=dia(45))          # 25 días después de la plantilla
        venta = self.ventas()
        self.assertEqual(len(venta), 1)
        self.assertEqual(str(venta.ultimo_mensaje_en), '2026-12-27 15:00:00')
        self.assertEqual((venta.ancla_el, venta.ventana_hasta), (dia(20), dia(50)))

    def test_pasados_30_dias_de_la_plantilla_ya_no(self):
        self.plantilla_enviada_el('2026-12-27 15:00:00')
        self.factura(self.partner, cobro=dia(51))
        self.assertFalse(self.ventas())

    def test_una_plantilla_que_no_salio_no_renueva_nada(self):
        self.plantilla_enviada_el('2026-12-27 15:00:00', estado='fallido')
        self.factura(self.partner, cobro=dia(45))
        self.assertFalse(self.ventas())

    def test_una_plantilla_de_antes_del_pase_no_cuenta(self):
        """Solo lo que la Zona mandó desde el pase: lo de antes era de Juan o de las vendedoras."""
        self.plantilla_enviada_el('2026-11-20 15:00:00')
        self.factura(self.partner, cobro=dia(45))
        self.assertFalse(self.ventas())


@tagged('post_install', '-at_install')
class TestLaPlantillaConfirmaSinSavepoints(AgenteCierreCase):
    """Como los envíos por el QR: la herramienta confirma la transacción por dentro (el Worker llama de vuelta a Odoo)
    y no puede haber un savepoint abierto en ese momento, o el ``RELEASE`` de después revienta en producción."""

    def setUp(self):
        super().setUp()
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        ajustes.write({'plantillas_oficiales_activas': True, 'canal_whatsapp_cloud': True})
        self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes').estado = 'aprobada'
        self.soltar(self.caso)
        self.worker.reset_mock()

    def test_sale_confirmando_con_cero_savepoints_y_deja_la_accion_hecha(self):
        with self.commit_de_verdad() as simulador:
            datos = self.bien(self.agente_zona, ENVIAR, {
                'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama King Roma'})
        sin_savepoints(self, simulador, ENVIAR)
        self.assertTrue(datos['enviado'])
        accion = self.acciones(ENVIAR, self.agente_zona)[:1]
        self.assertEqual((accion.estado, accion.canal, accion.agente), ('hecha', 'mcp', True))
        llamadas = [c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/plantilla')]
        self.assertEqual(len(llamadas), 1)
