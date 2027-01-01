"""Las herramientas que le escriben a un cliente CONFIRMAN la transacción por dentro (``@herramienta(confirma=True)``).

Fuera de pruebas, ``transaccion.confirmar`` (que llama todo envío por el QR o por el oficial) es un COMMIT de verdad, y
un COMMIT destruye los savepoints abiertos. ``_correr`` (``dcasa_brian``) corría TODA herramienta dentro de un
savepoint: el ``RELEASE`` de después reventaba AUNQUE EL MENSAJE YA HABÍA SALIDO, la herramienta le decía al agente
«error inesperado» (y podía repetir el envío) y la acción quedaba como error. Dentro de una prueba ``confirmar()`` no
hace nada, y por eso las pruebas normales no lo veían.

Aquí el COMMIT y el ROLLBACK se simulan (``commit_de_verdad`` de ``test_cierre_comun.py``; para la petición HTTP del
MCP, ``commit_de_verdad_del_http``; y ``PeticionReal`` de ``common_envios.py`` para ver de verdad qué se queda y qué se
va): lo que envía corre SIN savepoint, confirma con CERO savepoints abiertos, devuelve ok y deja la acción «hecha»; y
una que se cae después de confirmar deja lo confirmado, deshace solo lo suyo y deja la acción como error.
"""
import inspect
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import BrianHerramientasConversacionesAgentes
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AHORA
from .common_envios import PeticionReal
from .comun_agentes_za import RESPUESTA, TEXTO
from .comun_agentes_za_cierre import (
    ANTES,
    DESPUES,
    AgenteCierreCase,
    abrir_la_herramienta_que_confirma,
    commit_de_verdad_del_http,
)
from .test_herramientas_za_cierre_mcp import McpCierreCase

LAS_QUE_ENVIAN = frozenset({'escribir_al_cliente', 'enviar_cotizacion_por_qr', 'enviar_foto_por_qr',
                            'enviar_pago_por_qr', 'enviar_factura_por_qr', 'responder_conversacion',
                            'enviar_plantilla_oficial'})
# Fuera de la Zona (2026-12-31): el enlace de pago de las conversaciones regulares.
FUERA_DE_LA_ZONA = frozenset({'enviar_enlace_de_pago'})
# Lo que, llamado desde el método de una herramienta, termina en ``transaccion.confirmar`` (le habla al Worker).
LO_QUE_ENVIA = ('enviar_respuesta', '_dcasa_iniciar_en_qr', '_za_enviar', '_za_mandar', '_enviar()',
                'enlace_de_pago(')
SIN_PRODUCCION = SimpleNamespace(current_test=None)


def sin_savepoints(prueba, simulador, que):
    prueba.assertTrue(simulador.commits, f'{que}: salió, así que confirmó (si no, la simulación no muerde)')
    prueba.assertEqual([n for n in simulador.commits if n], [], f'{que}: confirmó con un savepoint abierto')
    prueba.assertEqual(simulador.rollbacks, [], f'{que}: no tiene por qué deshacer nada')


@tagged('post_install', '-at_install')
class TestLasQueEnvianLlevanLaMarca(AgenteCierreCase):

    def test_son_exactamente_las_que_le_escriben_a_un_cliente(self):
        todas = self.env['brian.herramientas']._todas()
        self.assertEqual({n for n, spec in todas.items() if spec['confirma']},
                         LAS_QUE_ENVIAN | FUERA_DE_LA_ZONA)
        # El nivel y la lista de la Zona no cambian por esto: son de construcción y las ven los mismos.
        for nombre in LAS_QUE_ENVIAN | FUERA_DE_LA_ZONA:
            self.assertEqual(todas[nombre]['nivel'], 'construccion', nombre)

    def test_la_de_conversaciones_y_su_copia_de_la_zona_llevan_la_misma_marca(self):
        general = BrianHerramientasConversacionesAgentes._h_responder_conversacion._brian
        self.assertTrue(general['confirma'])
        zona = self.env['brian.herramientas']._todas()['responder_conversacion']
        self.assertTrue(zona['confirma'])
        self.assertEqual(zona['metodo'], '_h_responder_conversacion')
        self.assertEqual(zona['segura_con_adjuntos'], general['segura_con_adjuntos'])

    def test_no_se_le_escapa_ninguna_herramienta_que_llame_al_worker(self):
        """Guardia de regresión: toda herramienta cuyo método llama algo que termina en ``transaccion.confirmar`` lleva
        la marca (así una herramienta nueva que envíe no vuelve a reventar solo en producción)."""
        clase = type(self.env['brian.herramientas'])
        sin_marca = []
        for nombre, spec in self.env['brian.herramientas']._todas().items():
            fuente = inspect.getsource(getattr(clase, spec['metodo']))
            if any(llamada in fuente for llamada in LO_QUE_ENVIA) and not spec['confirma']:
                sin_marca.append(nombre)
        self.assertEqual(sin_marca, [])

    def test_las_demas_de_la_zona_no_confirman_nada(self):
        zona = self.env['brian.herramientas']._za_herramientas()
        self.assertEqual({n for n in zona if self.env['brian.herramientas']._todas()[n]['confirma']}, LAS_QUE_ENVIAN)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEnvioConfirmaSinSavepoints(AgenteCierreCase):

    def corre_de_verdad(self, usuario, nombre, argumentos):
        """Corre la herramienta como el MCP (por ``_correr``) con el COMMIT y el ROLLBACK de verdad: ok, la acción
        «hecha», y confirmó con cero savepoints abiertos."""
        with self.commit_de_verdad() as simulador:
            datos = self.bien(usuario, nombre, argumentos)
        sin_savepoints(self, simulador, nombre)
        accion = self.acciones(nombre, usuario)[:1]
        self.assertEqual((accion.estado, accion.canal, accion.agente), ('hecha', 'mcp', True), nombre)
        return datos

    def test_cada_envio_del_agente_de_la_zona_sale_y_deja_la_accion_hecha(self):
        orden = self.cotizada_por_la_persona()
        self.con_foto()
        caso_id = self.caso.id
        agente = self.agente_zona
        primero = self.corre_de_verdad(agente, 'enviar_cotizacion_por_qr', {'caso_id': caso_id})   # primer mensaje
        self.assertTrue(primero['enviado'])
        self.assertTrue(self.corre_de_verdad(agente, 'escribir_al_cliente', {'caso_id': caso_id, 'texto': TEXTO})
                        ['enviado'])
        self.assertTrue(self.corre_de_verdad(agente, 'enviar_pago_por_qr', {
            'caso_id': caso_id, 'orden_id': orden.id, 'como': 'web'})['enviado'])
        self.assertTrue(self.corre_de_verdad(agente, 'enviar_foto_por_qr', {
            'caso_id': caso_id, 'producto_id': self.cama.id})['enviado'])
        self.confirmada(orden)
        factura = self.facturada(orden)
        self.assertTrue(self.corre_de_verdad(agente, 'enviar_factura_por_qr', {
            'caso_id': caso_id, 'factura_id': factura.id})['enviado'])
        self.del_cliente(self.caso.conversacion_id, 'Sí, mándamelo, gracias', minutos=2)
        self.assertTrue(self.corre_de_verdad(agente, 'responder_conversacion', {
            'conversacion_id': self.caso.conversacion_id.id, 'texto': RESPUESTA})['enviado'])
        self.assertEqual(len(self.envios()), 6, 'las seis cosas salieron por el Worker')
        self.assertEqual({e['canal'] for e in self.envios()}, {'whatsapp_qr'})

    def test_el_agente_de_gerencia_tambien_con_el_responder_de_siempre(self):
        ajena = self.cliente('Karen Ajena', '61019550', horas=1)[1]
        self.registrar('Hola, ¿tienen camas queen?', canal='whatsapp_cloud', id_externo='50761019550',
                       ts=fields.Datetime.now() - timedelta(minutes=20))
        datos = self.corre_de_verdad(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': ajena.id, 'texto': RESPUESTA})
        self.assertTrue(datos['enviado'])
        self.assertEqual([e['canal'] for e in self.envios()], ['whatsapp_cloud'])

    def test_con_el_commit_y_el_rollback_de_peticion_real_tambien_pasa(self):
        """Segundo simulador (savepoints de PostgreSQL de verdad): si quedara un savepoint abierto, el RELEASE de
        después revienta aquí igual que en producción."""
        orden = self.cotizada_por_la_persona()
        with patch.object(transaccion, 'modulo_odoo', SIN_PRODUCCION), PeticionReal(self) as peticion:
            resultado = self.correr(self.agente_zona, 'enviar_pago_por_qr', {
                'caso_id': self.caso.id, 'orden_id': orden.id, 'como': 'web'})
        self.assertTrue(resultado['ok'], resultado)
        self.assertEqual(peticion.deshechos, 0)
        self.assertGreaterEqual(peticion.confirmaciones, 2, 'confirmó antes de correr y al hablar con el Worker')
        self.assertEqual(self.acciones('enviar_pago_por_qr', self.agente_zona)[:1].estado, 'hecha')

    @mute_logger('odoo.addons.dcasa_brian.models.registro')
    def test_sin_la_marca_el_envio_revienta_como_en_produccion(self):
        """Lo que pasaba: el mensaje SÍ salió, pero la herramienta dijo «error inesperado» y la acción quedó en error
        (la prueba demuestra que el simulador muerde: lo que la salva es la marca)."""
        self.cotizada_por_la_persona()
        ficha = self.env['brian.herramientas']._todas()['enviar_cotizacion_por_qr']
        with patch.dict(ficha, {'confirma': False}), self.commit_de_verdad() as simulador:
            resultado = self.correr(self.agente_zona, 'enviar_cotizacion_por_qr', {'caso_id': self.caso.id})
        self.assertFalse(resultado['ok'])
        self.assertIn('Ocurrió un error inesperado', resultado['error'])
        self.assertEqual(len(self.envios()), 1, 'el mensaje ya había salido')
        self.assertEqual(self.acciones('enviar_cotizacion_por_qr', self.agente_zona)[:1].estado, 'error')
        self.assertIn(1, simulador.commits, 'confirmó con el savepoint de _correr abierto')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSiSeCaeDespuesDeConfirmar(AgenteCierreCase):

    def setUp(self):
        super().setUp()
        abrir_la_herramienta_que_confirma(self)

    def contactos(self, nombre):
        return self.env['res.partner'].search_count([('name', '=', nombre)])

    def test_deja_lo_confirmado_deshace_lo_suyo_y_marca_la_accion_como_error(self):
        with patch.object(transaccion, 'modulo_odoo', SIN_PRODUCCION), PeticionReal(self) as peticion:
            resultado = self.correr(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': self.caso.id,
                                                                                  'falla': True})
        self.assertEqual(resultado, {'ok': False, 'error': 'Se cayó después de confirmar'})
        self.assertEqual((peticion.confirmaciones, peticion.deshechos), (2, 1))
        self.assertEqual(self.contactos(ANTES), 1, 'lo confirmado se queda')
        self.assertEqual(self.contactos(DESPUES), 0, 'lo que hizo después del último COMMIT se va')
        accion = self.acciones('prueba_za_envia_y_falla', self.agente_zona)[:1]
        self.assertEqual((accion.estado, accion.error), ('error', 'Se cayó después de confirmar'),
                         'la acción (que ya estaba confirmada) se marca error en una escritura propia posterior')

    def test_si_no_se_cae_queda_hecha_y_nada_se_deshace(self):
        with patch.object(transaccion, 'modulo_odoo', SIN_PRODUCCION), PeticionReal(self) as peticion:
            resultado = self.correr(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': self.caso.id})
        self.assertEqual(resultado, {'ok': True, 'datos': {'confirmado': True}})
        self.assertEqual((peticion.confirmaciones, peticion.deshechos), (2, 0))
        self.assertEqual((self.contactos(ANTES), self.contactos(DESPUES)), (1, 1))
        self.assertEqual(self.acciones('prueba_za_envia_y_falla', self.agente_zona)[:1].estado, 'hecha')

    def test_con_el_simulador_de_conteo_se_cae_con_cero_savepoints_abiertos(self):
        with self.commit_de_verdad() as simulador:
            resultado = self.correr(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': self.caso.id,
                                                                                  'falla': True})
        self.assertFalse(resultado['ok'])
        self.assertEqual(simulador.commits, [0, 0], 'antes de correr y por dentro')
        self.assertEqual(simulador.rollbacks, [0])

    def test_lo_que_el_bloqueo_rechaza_no_confirma_ni_deshace_nada(self):
        """Un caso que no es de la cola nunca llega a correr: ni COMMIT ni ROLLBACK."""
        with self.commit_de_verdad() as simulador:
            resultado = self.correr(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': 999999999})
        self.assertFalse(resultado['ok'])
        self.assertEqual((simulador.commits, simulador.rollbacks), ([], []))
        self.assertEqual(self.contactos(ANTES), 0)

    def test_la_pausa_tampoco_la_deja_correr(self):
        self.ajustes._pausar(self.persona)
        with self.commit_de_verdad() as simulador:
            resultado = self.correr(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': self.caso.id})
        self.assertFalse(resultado['ok'])
        self.assertEqual((simulador.commits, simulador.rollbacks), ([], []))
        self.assertEqual(self.contactos(ANTES), 0)


@tagged('post_install', '-at_install')
class TestElMcpConfirmaSinSavepoints(McpCierreCase):
    """El controlador del MCP de verdad (``POST /brian/mcp``) con el COMMIT y el ROLLBACK de la petición."""

    def setUp(self):
        super().setUp()
        abrir_la_herramienta_que_confirma(self)

    def contactos(self, nombre):
        return self.env['res.partner'].search_count([('name', '=', nombre)])

    def test_los_envios_por_http_confirman_con_cero_savepoints_y_quedan_hechos(self):
        orden = self.cotizada_por_la_persona()
        with commit_de_verdad_del_http() as simulador:
            cotizacion = self.bien_mcp(self.agente_zona, 'enviar_cotizacion_por_qr', {'caso_id': self.caso.id})
            escrito = self.bien_mcp(self.agente_zona, 'escribir_al_cliente', {
                'caso_id': self.caso.id, 'texto': TEXTO})
            pago = self.bien_mcp(self.agente_zona, 'enviar_pago_por_qr', {
                'caso_id': self.caso.id, 'orden_id': orden.id, 'como': 'web'})
        self.assertTrue(cotizacion['enviado'] and escrito['enviado'] and pago['enviado'])
        sin_savepoints(self, simulador, 'el MCP')
        self.assertGreaterEqual(len(simulador.commits), 6, 'cada envío confirma antes de correr y con el Worker')
        for nombre in ('enviar_cotizacion_por_qr', 'escribir_al_cliente', 'enviar_pago_por_qr'):
            accion = self.acciones(nombre, self.agente_zona)[:1]
            self.assertEqual((accion.estado, accion.canal, accion.agente), ('hecha', 'mcp', True), nombre)
            self.assertFalse(accion.error, nombre)
        self.assertEqual([e['canal'] for e in self.envios()], ['whatsapp_qr'] * 3)

    def test_responder_conversacion_de_gerencia_por_http_tambien(self):
        ajena = self.cliente('Karen Ajena', '61019551', horas=1)[1]
        self.registrar('Hola, ¿tienen camas queen?', canal='whatsapp_cloud', id_externo='50761019551',
                       ts=fields.Datetime.now() - timedelta(minutes=20))
        with commit_de_verdad_del_http() as simulador:
            datos = self.bien_mcp(self.agente_gerencia, 'responder_conversacion', {
                'conversacion_id': ajena.id, 'texto': RESPUESTA})
        self.assertTrue(datos['enviado'])
        sin_savepoints(self, simulador, 'responder_conversacion por el MCP')
        self.assertEqual(self.acciones('responder_conversacion', self.agente_gerencia)[:1].estado, 'hecha')

    def test_el_reintento_del_mcp_no_manda_dos_veces_aunque_confirme(self):
        argumentos = {'caso_id': self.caso.id, 'texto': TEXTO}
        with commit_de_verdad_del_http() as simulador:
            primero = self.bien_mcp(self.agente_zona, 'escribir_al_cliente', argumentos)
            segundo = self.bien_mcp(self.agente_zona, 'escribir_al_cliente', argumentos)
        self.assertEqual((primero['ya_estaba'], segundo['ya_estaba']), (False, True))
        sin_savepoints(self, simulador, 'escribir_al_cliente repetido')
        self.assertEqual(len(self.envios()), 1)

    def test_una_que_se_cae_despues_de_confirmar_deja_lo_confirmado_y_marca_error(self):
        with commit_de_verdad_del_http() as simulador:
            error = self.mal_mcp(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': self.caso.id, 'falla': True})
        self.assertEqual(error, 'Se cayó después de confirmar')
        self.assertEqual(simulador.commits, [0, 0], 'antes de correr y por dentro, sin savepoints abiertos')
        self.assertEqual(simulador.rollbacks, [0])
        self.assertEqual(self.contactos(ANTES), 1, 'lo confirmado se queda')
        self.assertEqual(self.contactos(DESPUES), 0, 'lo que hizo después del último COMMIT se va')
        accion = self.acciones('prueba_za_envia_y_falla', self.agente_zona)[:1]
        self.assertEqual((accion.estado, accion.canal, accion.error), ('error', 'mcp', 'Se cayó después de confirmar'))

    def test_una_que_confirma_y_no_se_cae_queda_hecha(self):
        with commit_de_verdad_del_http() as simulador:
            datos = self.bien_mcp(self.agente_zona, 'prueba_za_envia_y_falla', {'caso_id': self.caso.id})
        self.assertEqual(datos, {'confirmado': True})
        self.assertEqual((simulador.commits, simulador.rollbacks), ([0, 0], []))
        self.assertEqual((self.contactos(ANTES), self.contactos(DESPUES)), (1, 1))
        self.assertEqual(self.acciones('prueba_za_envia_y_falla', self.agente_zona)[:1].estado, 'hecha')
