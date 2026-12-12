"""La ventana de 24 horas del WhatsApp oficial a la vista de la Zona (tanda 6, 2026-12-12): la fila de la cola, la ficha
del caso y las herramientas MCP dicen si el cliente está dentro de la ventana, cuándo cierra y quién contesta, con la
hora de Panamá; y, solo con el ajuste de las plantillas oficiales encendido (apagado de fábrica), que se le puede mandar
una plantilla. Nada se envía: solo se informa.

El reloj va congelado en el lunes 7 de diciembre de 2026, 10:00 a. m. en Panamá (15:00 UTC)."""
import json
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from ..models import ventana as V
from .common import AHORA
from .comun_agentes_za import AgenteZaCase

CLAVES_DEL_AGENTE = {'estado', 'cierra_a_las', 'cierra_en_minutos', 'texto'}
SIN_CHAT = 'Sin chat por el WhatsApp oficial.'


class VentanaCase(AgenteZaCase):

    def caso_con_ventana(self, nombre, celular, horas, **extra):
        """Un caso cuyo cliente escribió por el WhatsApp oficial hace ``horas``."""
        partner, oficial, lead = self.cliente(nombre, celular, horas=horas, **extra)
        return self.pasar(partner, oficial, lead, persona=self.persona)

    def caso_sin_chat_oficial(self, nombre='Rosa Propia', celular='61007001'):
        """Un cliente que la persona de la Zona consiguió por su cuenta: nunca escribió por el WhatsApp oficial."""
        partner = self.env['res.partner'].create({'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}'})
        return self.Caso._abrir(partner, 'propio', origen='propio', ingreso_por='persona', persona=self.persona,
                                canal='pantalla', usuario=self.persona)

    def filas(self, usuario=None, filtro='todos'):
        cola = self.Caso.with_user(usuario or self.admin).za_cola(filtro=filtro, limite=100)
        return {f['id']: f for f in cola['casos']}

    def ventana(self, caso, usuario=None):
        return self.filas(usuario)[caso.id]['ventana_24h']

    def aprobar_plantilla(self):
        plantilla = self.env.ref('dcasa_conversaciones.plantilla_meta_seguimiento_interes')
        plantilla.estado = 'aprobada'
        return plantilla

    def encender_las_plantillas(self):
        self.env['dcasa.juan.ajustes'].obtener().write({'plantillas_oficiales_activas': True,
                                                        'canal_whatsapp_cloud': True})
        return self.aprobar_plantilla()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaVentanaEnLaFilaDeLaCola(VentanaCase):

    def test_abierta_dice_a_que_hora_cierra_en_hora_de_panama(self):
        caso = self.caso_con_ventana('Abierta Zona', '61007101', horas=20)
        v = self.ventana(caso)
        # escribió ayer a las 2:00 p. m. (19:00 UTC): cierra hoy a las 2:00 p. m., dentro de 4 horas
        self.assertEqual(v['estado'], 'abierta')
        self.assertEqual(v['etiqueta'], 'Ventana abierta · cierra a las 2:00 p. m. (en 4 h)')
        self.assertEqual((v['cierra_a_las'], v['cierra_en_minutos']), ('2026-12-07T19:00:00Z', 240))
        self.assertEqual(v['nota'], 'Contesta Juan; la Zona espera.')

    def test_cerrada_dice_desde_hace_cuanto_y_que_se_puede_por_el_qr(self):
        caso = self.caso_con_ventana('Cerrada Zona', '61007102', horas=29)
        v = self.ventana(caso)
        self.assertEqual(v['estado'], 'cerrada')
        self.assertEqual(v['etiqueta'], 'Ventana cerrada desde hace 5 h')
        self.assertEqual(v['texto'], 'Ventana cerrada desde hace 5 h. Se le puede escribir por el QR.')
        self.assertFalse(v['nota'])

    def test_cerrada_y_el_qr_no_se_puede_lo_dice_sin_inventar_el_motivo(self):
        caso = self.caso_con_ventana('Pausada Zona', '61007103', horas=29)
        self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).write({'pausada': True})
        fila = self.filas()[caso.id]
        self.assertFalse(fila['contacto']['se_puede'])
        self.assertEqual(fila['ventana_24h']['texto'],
                         'Ventana cerrada desde hace 5 h. Por el QR ahora no se le puede escribir.')

    def test_sin_chat_oficial(self):
        caso = self.caso_sin_chat_oficial()
        self.assertEqual(self.ventana(caso), {'estado': 'sin_chat_oficial', 'cierra_a_las': None,
                                              'cierra_en_minutos': None, 'etiqueta': '', 'nota': '',
                                              'texto': SIN_CHAT})

    def test_con_una_vendedora_dice_que_contesta_ella(self):
        partner, oficial, lead = self.cliente('Con Vendedora', '61007104', horas=3, estado='humano',
                                              asignada=self.vendedora, autor='cliente')
        caso = self.pasar(partner, oficial, lead, persona=self.persona)
        self.assertEqual(self.ventana(caso)['nota'], 'Contesta una vendedora; la Zona espera.')
        # con la pausa de la vendedora vencida el asistente vuelve a contestar
        oficial.write({'pausada_hasta': fields.Datetime.now() - timedelta(minutes=1)})
        self.assertEqual(self.ventana(caso)['nota'], 'Contesta Juan; la Zona espera.')

    def test_si_tambien_escribio_por_el_qr_lo_dice(self):
        caso = self.caso_con_ventana('Escribio Doble', '61007105', horas=20)
        self.Caso.with_user(self.persona).za_enviar(caso.id, 'Hola, soy Hillary de D\'CASA. ¿Te ayudo con la cama?')
        self.del_cliente(caso.sudo().conversacion_id, 'Sí, gracias', minutos=-5)
        self.assertEqual(self.ventana(caso)['nota'], 'También escribió por el QR: por ahí se le puede contestar.')

    def test_la_ficha_del_caso_trae_la_misma_etiqueta_que_la_fila(self):
        caso = self.caso_con_ventana('Ficha Ventana', '61007106', horas=20)
        tarjeta = self.Caso.with_user(self.persona).za_tarjeta(caso.id)
        self.assertEqual(tarjeta['ventana_24h'], self.ventana(caso))
        self.assertTrue(tarjeta['oficial']['ventana_abierta'], 'lo que ya traía la ficha sigue igual')

    def test_un_caso_cerrado_no_dice_que_la_zona_espera(self):
        caso = self.caso_con_ventana('Cerrado Ventana', '61007107', horas=3)
        caso.sudo().write({'etapa': 'perdido', 'perdido_en': fields.Datetime.now()})
        v = self.Caso.with_user(self.admin).za_tarjeta(caso.id)['ventana_24h']
        self.assertEqual(v['nota'], 'Contesta Juan.')

    def test_ninguna_frase_pasa_de_260_letras(self):
        casos = [self.caso_con_ventana('Uno Largo', '61007111', horas=1),
                 self.caso_con_ventana('Dos', '61007112', horas=40), self.caso_sin_chat_oficial('Tres', '61007113')]
        for caso in casos:
            self.assertLess(len(self.ventana(caso)['texto']), 260)

    def test_no_se_agregaron_metodos_publicos(self):
        modelo = self.env['dcasa.za.caso']
        # Métodos: ningún nombre público con «ventana» (los campos, como ``ventana_estado``, no cuentan).
        publicos = [n for n in dir(type(modelo))
                    if 'ventana' in n and not n.startswith('_') and n not in modelo._fields]
        self.assertEqual(publicos, [])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaPlantillaSoloSiElAjusteEstaEncendido(VentanaCase):

    def setUp(self):
        super().setUp()
        self.cerrada = self.caso_con_ventana('Plantilla Cerrada', '61007201', horas=40)
        self.abierta = self.caso_con_ventana('Plantilla Abierta', '61007202', horas=3)

    def menciona(self, caso):
        v = self.ventana(caso)
        return 'plantilla' in (v['texto'] + v['nota']).lower()

    def test_de_fabrica_no_se_menciona_en_ninguna_parte(self):
        self.assertFalse(self.env['dcasa.juan.ajustes'].obtener().plantillas_oficiales_activas)
        self.aprobar_plantilla()   # aunque haya una aprobada: con el ajuste apagado ni se nombra
        for caso in (self.cerrada, self.abierta):
            self.assertFalse(self.menciona(caso))
        self.assertEqual(self.ventana(self.cerrada)['nota'], '')

    def test_encendido_y_con_la_ventana_cerrada_se_menciona(self):
        self.encender_las_plantillas()
        v = self.ventana(self.cerrada)
        self.assertEqual(v['nota'], 'Se puede mandar una plantilla oficial.')
        self.assertEqual(v['texto'], 'Ventana cerrada desde hace 16 h. Se le puede escribir por el QR. '
                                     'Se puede mandar una plantilla oficial.')
        self.assertFalse(self.menciona(self.abierta), 'con la ventana abierta se contesta con texto normal')

    def test_la_ficha_tambien_la_menciona(self):
        self.encender_las_plantillas()
        v = self.Caso.with_user(self.persona).za_tarjeta(self.cerrada.id)['ventana_24h']
        self.assertEqual(v['nota'], 'Se puede mandar una plantilla oficial.')

    def test_sin_plantilla_aprobada_no_se_menciona(self):
        self.encender_las_plantillas()
        self.env['dcasa.plantilla.meta'].sudo().search([]).write({'estado': 'pendiente'})
        self.assertFalse(self.menciona(self.cerrada))

    def test_sin_el_whatsapp_oficial_encendido_no_se_menciona(self):
        self.encender_las_plantillas()
        self.env['dcasa.juan.ajustes'].obtener().canal_whatsapp_cloud = False
        self.assertFalse(self.menciona(self.cerrada))

    def test_si_ya_se_llego_al_tope_del_mes_no_se_menciona(self):
        self.encender_las_plantillas()
        self.env['dcasa.juan.ajustes'].obtener().plantillas_tope_mensual_usd = 0
        self.assertFalse(self.menciona(self.cerrada))

    def test_con_la_zona_pausada_no_se_menciona(self):
        self.encender_las_plantillas()
        self.env['dcasa.za.ajustes'].obtener().with_context(tracking_disable=True).write({'pausada': True})
        self.assertFalse(self.menciona(self.cerrada))

    def test_quien_pidio_no_contactar_no_la_recibe(self):
        self.encender_las_plantillas()
        self.cerrada.partner_id.sudo().dcasa_no_contactar = True
        self.assertFalse(self.menciona(self.cerrada))

    def test_quien_ya_compro_no_la_recibe(self):
        self.encender_las_plantillas()
        with patch.object(type(self.cerrada.partner_id), '_dcasa_conv_ya_compro', return_value=True):
            self.assertFalse(self.menciona(self.cerrada))

    def mandada(self, caso, plantilla, horas):
        """Una plantilla que ya salió a ese cliente hace ``horas``."""
        return self.env['dcasa.mensaje'].sudo().create({
            'conversacion_id': caso.conversacion_oficial_id.id, 'id_mensaje': f'wamid.plantilla.previa.{caso.id}',
            'direccion': 'saliente', 'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Hola', 'origen': 'odoo',
            'estado_envio': 'enviado', 'ts': fields.Datetime.now() - timedelta(hours=horas),
            'plantilla_id': plantilla.id})

    def test_si_ya_se_le_mando_una_desde_su_ultimo_mensaje_no_se_menciona(self):
        plantilla = self.encender_las_plantillas()
        # él escribió hace 40 horas y la plantilla salió hace 2: hay que esperar a que conteste
        self.mandada(self.cerrada, plantilla, horas=2)
        self.assertFalse(self.menciona(self.cerrada))

    def test_si_contesto_despues_de_la_plantilla_y_se_volvio_a_cerrar_se_menciona_otra_vez(self):
        plantilla = self.encender_las_plantillas()
        # la plantilla salió hace 50 horas, él contestó hace 40 y la ventana se cerró de nuevo
        self.mandada(self.cerrada, plantilla, horas=50)
        self.assertTrue(self.menciona(self.cerrada))

    def test_sin_chat_oficial_nunca_se_menciona(self):
        self.encender_las_plantillas()
        self.assertFalse(self.menciona(self.caso_sin_chat_oficial()))

    def test_encender_el_ajuste_no_manda_nada(self):
        self.encender_las_plantillas()
        self.worker.reset_mock()
        self.filas()
        self.Caso.with_user(self.persona).za_tarjeta(self.cerrada.id)
        self.assertEqual([c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/plantilla')], [])
        self.assertFalse(self.env['dcasa.mensaje'].sudo().search([('plantilla_id', '!=', False)]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaVentanaEnLasHerramientasMcp(VentanaCase):

    def setUp(self):
        super().setUp()
        self.abierta = self.caso_con_ventana('Mcp Abierta', '61007301', horas=20)
        self.cerrada = self.caso_con_ventana('Mcp Cerrada', '61007302', horas=29)
        self.sin = self.caso_sin_chat_oficial('Mcp Propia', '61007303')

    def revisar(self, ventana, estado, texto):
        self.assertEqual(set(ventana), CLAVES_DEL_AGENTE)
        self.assertEqual(ventana['estado'], estado)
        self.assertIn(texto, ventana['texto'])
        self.assertLess(len(ventana['texto']), 260)

    def test_cola_de_ataque_trae_el_campo_en_cada_fila(self):
        datos = self.bien(self.agente_zona, 'cola_de_ataque', {'limite': 10})
        filas = {f['caso_id']: f['ventana_24h'] for f in datos['casos']}
        self.revisar(filas[self.abierta.id], 'abierta', 'Ventana abierta · cierra a las 2:00 p. m. (en 4 h)')
        self.assertEqual((filas[self.abierta.id]['cierra_a_las'], filas[self.abierta.id]['cierra_en_minutos']),
                         ('2026-12-07T19:00:00Z', 240))
        self.revisar(filas[self.cerrada.id], 'cerrada', 'Ventana cerrada desde hace 5 h')
        self.revisar(filas[self.sin.id], 'sin_chat_oficial', SIN_CHAT)
        self.assertIsNone(filas[self.sin.id]['cierra_a_las'])

    def test_ver_caso_trae_el_campo(self):
        datos = self.bien(self.agente_zona, 'ver_caso', {'caso_id': self.abierta.id})
        self.revisar(datos['caso']['ventana_24h'], 'abierta', 'Contesta Juan; la Zona espera.')

    def test_ficha_del_caso_trae_el_campo(self):
        datos = self.bien(self.agente_zona, 'ficha_del_caso', {'caso_id': self.cerrada.id})
        self.revisar(datos['ficha']['ventana_24h'], 'cerrada', 'Se le puede escribir por el QR.')

    def test_estado_de_contacto_trae_el_campo(self):
        datos = self.bien(self.agente_zona, 'estado_de_contacto', {'caso_id': self.abierta.id})
        self.revisar(datos['ventana_24h'], 'abierta', 'cierra a las 2:00 p. m.')

    def test_buscar_en_la_cola_trae_el_campo(self):
        datos = self.bien(self.agente_zona, 'buscar_en_la_cola', {'texto': 'Mcp Cerrada'})
        self.assertEqual([f['caso_id'] for f in datos['casos']], [self.cerrada.id])
        self.revisar(datos['casos'][0]['ventana_24h'], 'cerrada', 'Ventana cerrada desde hace 5 h')

    def test_novedades_de_la_zona_trae_el_campo(self):
        caso = self.cerrada
        self.Caso.with_user(self.persona).za_enviar(caso.id, "Hola, soy Hillary de D'CASA. ¿Te ayudo con la cama?")
        self.del_cliente(caso.sudo().conversacion_id, 'Sí, me interesa', minutos=-10)
        datos = self.bien(self.agente_zona, 'novedades_de_la_zona', {'horas': 2})
        filas = {f['caso_id']: f for f in datos['novedades']}
        self.revisar(filas[caso.id]['ventana_24h'], 'cerrada', 'Ventana cerrada desde hace 5 h')
        # sin saber (esta herramienta no le pregunta al Worker) no dice si por el QR se puede
        self.assertNotIn('QR', filas[caso.id]['ventana_24h']['texto'])

    def test_atender_devuelve_el_mismo_campo_que_la_cola(self):
        datos = self.bien(self.agente_zona, 'atender', {'caso_id': self.cerrada.id})
        self.revisar(datos['caso']['ventana_24h'], 'cerrada', 'Ventana cerrada desde hace 5 h')

    def test_un_agente_ve_las_plantillas_solo_con_el_ajuste_encendido(self):
        datos = self.bien(self.agente_zona, 'ficha_del_caso', {'caso_id': self.cerrada.id})
        self.assertNotIn('plantilla', json.dumps(datos['ficha']['ventana_24h']).lower())
        self.encender_las_plantillas()
        datos = self.bien(self.agente_zona, 'ficha_del_caso', {'caso_id': self.cerrada.id})
        self.assertIn('Se puede mandar una plantilla oficial.', datos['ficha']['ventana_24h']['texto'])

    def test_el_catalogo_no_engorda(self):
        """Ninguna descripción de las herramientas de la Zona habla de la ventana (el campo se explica solo): el
        catálogo pesa lo mismo que antes."""
        for spec in self.env['brian.herramientas']._todas().values():
            if spec['nombre'] in self.la_zona():
                self.assertNotIn('ventana_24h', spec['descripcion'], spec['nombre'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaVentanaNoSumaConsultasPorFila(VentanaCase):
    """Como ``test_cola_rendimiento``: lo que la etiqueta suma a la cola es fijo, no crece con los casos. Se mide contra
    la misma cola con la etiqueta apagada (un reemplazo que no consulta nada)."""

    FILAS_DE_MAS = 8
    CONSULTAS_DE_MAS_POR_FILA = 0.5

    def abrir(self, n):
        horas = (3, 29, 40, 20)[n % 4]
        estado, asignada = ('humano', self.vendedora) if n % 5 == 0 else ('bot', None)
        partner, oficial, lead = self.cliente(f'Ventana Rendimiento {n:02d}', f'6107{n:04d}', horas=horas,
                                              estado=estado, asignada=asignada)
        return self.pasar(partner, oficial, lead, persona=self.persona if n % 2 else self.persona2)

    def consultas_de_la_cola(self, limite, con_etiqueta):
        self.env.flush_all()
        self.env.invalidate_all()
        Caso = self.Caso.with_user(self.admin)
        sin_etiqueta = {
            '_za_ventana_24h': lambda caso, lote, se_puede_qr=None: V.ventana_24h(None, None, lote['ahora'],
                                                                                 lote['horario']),
            '_za_plantillas_posibles': lambda caso, *args, **kw: caso.browse(),
        }
        antes = self.env.cr.sql_log_count
        if con_etiqueta:
            Caso.za_cola(filtro='todos', limite=limite)
        else:
            with patch.multiple(type(Caso), **sin_etiqueta):
                Caso.za_cola(filtro='todos', limite=limite)
        return self.env.cr.sql_log_count - antes

    def de_mas(self, filas):
        con = self.consultas_de_la_cola(filas, True)
        sin = self.consultas_de_la_cola(filas, False)
        return con - sin

    def comprobar(self):
        casos = [self.abrir(n) for n in range(2 + self.FILAS_DE_MAS)]
        self.consultas_de_la_cola(2, True)   # cachés de permisos y de vistas: se llenan una vez
        pocas, muchas = self.de_mas(2), self.de_mas(len(casos))
        self.assertLessEqual(
            muchas - pocas, self.FILAS_DE_MAS * self.CONSULTAS_DE_MAS_POR_FILA,
            f'la ventana suma {pocas} consultas con 2 filas y {muchas} con {len(casos)}: se busca una vez por caso')

    def test_apagado_de_fabrica_la_etiqueta_no_suma_consultas_por_fila(self):
        self.comprobar()

    def test_con_las_plantillas_encendidas_tampoco(self):
        self.encender_las_plantillas()
        self.comprobar()

    def test_todos_los_casos_traen_su_etiqueta(self):
        casos = [self.abrir(n) for n in range(6)]
        filas = self.filas()
        self.assertEqual({filas[c.id]['ventana_24h']['estado'] for c in casos}, {'abierta', 'cerrada'})
