"""La cola de la Zona mira TODOS los casos abiertos (incidente del 2026-12-21).

La cola, sus conteos, el buscador de la pantalla, ``buscar_en_la_cola`` (MCP) y la ráfaga cargaban como mucho 3,000
casos abiertos y, como el caso se ordena por ``id desc``, se quedaban con los 3,000 MÁS NUEVOS. Tras la asignación de
los «acumulados» había más de 6,000 abiertos: «Mary Perdomo» salía «En la Zona · Hillary Medina» en Conversaciones, pero
no aparecía en la Zona ni buscándola por su nombre o su celular, y Hillary no le podía mandar el enlace de pago.

Aquí el número que antes cortaba (``MAX_CASOS_EN_LA_COLA``) se baja a 2 con tres clientes más nuevos que ella: el
caso VIEJO tiene que salir por nombre y por los últimos números del celular (pantalla y MCP), contarse y listarse en la
cola, y la ráfaga tiene que poder elegirlo. Pasarse de ese número solo deja un aviso en el log.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from ..models import caso as caso_modelo
from ..models import caso_alerta as CA
from ..models import caso_api
from ..models import lote as lote_modelo
from .common import AHORA
from .test_alerta_sin_atender import AlertaCase
from .test_herramientas_za_novedades import BUSCAR, NovedadesCase
from .test_lote import LoteCase

TOPE_DE_PRUEBA = 2
AVISO = 'odoo.addons.dcasa_zona_ataque.models.caso_api'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaColaMiraTodosLosAbiertos(NovedadesCase):

    def setUp(self):
        super().setUp()
        # El caso más viejo (el id más bajo) y, después, más clientes que el número que antes cortaba.
        self.mary = self.sin_chat('Mary Perdomo', '69702073', temperatura=CRM.TIBIO)
        self.nuevos = [self.sin_chat(f'Cliente Nuevo {n}', f'6100{n:04d}', temperatura=CRM.TIBIO)
                       for n in range(TOPE_DE_PRUEBA + 1)]
        self.abiertos = self.Caso.sudo().search([('abierto', '=', True)])
        self.assertGreater(len(self.abiertos), TOPE_DE_PRUEBA)
        self.assertEqual(self.abiertos.sorted('id')[0], self.mary, 'Mary es el caso más viejo de la cola')
        tope = patch.object(caso_api, 'MAX_CASOS_EN_LA_COLA', TOPE_DE_PRUEBA)
        tope.start()
        self.addCleanup(tope.stop)

    def cola(self, **kw):
        with self.assertLogs(AVISO, level='WARNING') as avisos:
            respuesta = self.Caso.with_user(self.persona).za_cola(**kw)
        self.assertIn('se está poniendo lenta', avisos.output[0])
        return respuesta

    def buscar_en_pantalla(self, texto):
        return [fila['id'] for fila in self.Caso.with_user(self.persona).za_cola(texto=texto)['casos']]

    def buscar_por_mcp(self, texto):
        return [caso['caso_id'] for caso in self.bien(self.agente_zona, BUSCAR, {'texto': texto})['casos']]

    def test_el_caso_viejo_sale_por_su_nombre_en_la_pantalla_y_por_el_mcp(self):
        for texto in ('Mary Perdomo', 'mary', 'PERDOMO', 'perdomo mary', 'Pérdomo'):
            self.assertEqual(self.buscar_en_pantalla(texto), [self.mary.id], texto)
            self.assertEqual(self.buscar_por_mcp(texto), [self.mary.id], texto)

    def test_el_caso_viejo_sale_por_los_ultimos_numeros_del_celular(self):
        for texto in ('2073', '702073', '6970-2073', '6970 2073', '+507 6970-2073', '50769702073'):
            self.assertEqual(self.buscar_en_pantalla(texto), [self.mary.id], texto)
            self.assertEqual(self.buscar_por_mcp(texto), [self.mary.id], texto)
        # Por el principio o el medio no (la regla de siempre: los ÚLTIMOS números).
        self.assertEqual(self.buscar_por_mcp('6970'), [])

    def test_por_el_numero_del_chat_aunque_la_ficha_no_lo_tenga(self):
        """El celular también se busca en el chat oficial (y en el del QR), no solo en la ficha."""
        self.mary.partner_id.sudo().write({'phone': False})
        for campo in ('mobile', 'dcasa_celular'):
            if campo in self.mary.partner_id._fields:
                self.mary.partner_id.sudo()[campo] = False
        self.assertEqual(self.buscar_por_mcp('2073'), [self.mary.id])
        self.assertEqual(self.buscar_en_pantalla('6970-2073'), [self.mary.id])

    def test_sin_la_extension_unaccent_el_nombre_tambien_se_encuentra_sin_tildes(self):
        self.mary.partner_id.sudo().name = 'María Pérdomo'
        with patch.object(self.env.registry, 'has_unaccent', False):
            self.assertEqual(self.buscar_por_mcp('maria perdomo'), [self.mary.id])
            self.assertEqual(self.buscar_en_pantalla('MARÍA'), [self.mary.id])
        self.assertEqual(self.buscar_por_mcp('maria perdomo'), [self.mary.id])

    def test_un_nombre_con_comodines_de_sql_no_encuentra_a_todos(self):
        for texto in ('m_ry', 'y_', 'mary_'):
            self.assertEqual(self.buscar_por_mcp(texto), [], texto)

    def test_el_caso_viejo_se_cuenta_y_se_lista_en_la_cola(self):
        respuesta = self.cola(filtro='todos', limite=200)
        self.assertIn(self.mary.id, [fila['id'] for fila in respuesta['casos']])
        self.assertEqual(respuesta['total'], len(self.abiertos))
        self.assertEqual(respuesta['conteos']['todos'], len(self.abiertos))
        self.assertEqual(respuesta['conteos']['por_escribir'], len(self.abiertos))
        # Página a página (de 1 en 1) salen todos, cada uno una vez, y el último dice que no hay más.
        vistos, offset = [], 0
        while True:
            pagina = self.cola(filtro='todos', limite=1, offset=offset)
            vistos += [fila['id'] for fila in pagina['casos']]
            offset += 1
            if not pagina['hay_mas']:
                break
        self.assertCountEqual(vistos, self.abiertos.ids)

    def test_la_rafaga_puede_elegir_el_caso_viejo(self):
        """A igual puntuación y hora de pase, la ráfaga toma el de id más bajo: el de Mary, que antes ni miraba."""
        def todos_se_pueden_escribir(casos):
            return {caso.id: (True, None, None) for caso in casos}
        with patch.object(type(self.Caso), '_estado_de_contacto', todos_se_pueden_escribir), \
                self.assertLogs(AVISO, level='WARNING'):
            elegido = self.Caso.with_user(self.persona)._za_rafaga_elegir(
                self.persona, 'todos', self.env['dcasa.za.tanda'])
        self.assertEqual(elegido, self.mary)


# ---------------------------------------------------------------------------
# Los otros «N más nuevos»: el mantenimiento, el envío masivo y la alerta de caso sin atender
# ---------------------------------------------------------------------------

@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElMantenimientoRecorreTodosLosAbiertos(NovedadesCase):
    """El cron de cada 30 minutos va por tandas que dan la vuelta: ningún caso abierto se queda sin poner al día."""

    def setUp(self):
        super().setUp()
        self.viejo = self.sin_chat('Mary Perdomo', '69702073')
        self.nuevos = [self.sin_chat(f'Cliente Nuevo {n}', f'6100{n:04d}') for n in range(4)]
        self.abiertos = self.Caso.sudo().search([('abierto', '=', True)])
        tanda = patch.object(caso_modelo, 'MAX_CASOS_POR_MANTENIMIENTO', 2)
        tanda.start()
        self.addCleanup(tanda.stop)
        self.revisados = []
        original = type(self.Caso)._sincronizar
        revisados = self.revisados

        def espia(caso):
            revisados.append(caso.id)
            return original(caso)
        espiar = patch.object(type(self.Caso), '_sincronizar', espia)
        espiar.start()
        self.addCleanup(espiar.stop)

    def corridas(self, cuantas):
        por_corrida = []
        for __ in range(cuantas):
            antes = len(self.revisados)
            self.Caso._cron_mantenimiento()
            por_corrida.append(self.revisados[antes:])
        return por_corrida

    def test_cada_corrida_es_una_tanda_y_en_unas_cuantas_se_revisan_todos(self):
        vueltas = -(-len(self.abiertos) // 2)
        por_corrida = self.corridas(vueltas)
        self.assertTrue(all(len(tanda) <= 2 for tanda in por_corrida), por_corrida)
        # Todos al menos una vez (la última tanda, si sobra lugar, sigue desde el principio).
        self.assertEqual(set(sum(por_corrida, [])), set(self.abiertos.ids))
        # Y la vuelta siguiente vuelve a pasar por todos (también por el viejo).
        self.assertEqual(set(sum(self.corridas(vueltas), [])), set(self.abiertos.ids))

    def test_el_caso_viejo_se_cierra_cuando_su_oportunidad_se_gana(self):
        # Primero pasan las corridas que ya lo revisaron; DESPUÉS se gana su oportunidad.
        self.corridas(1)
        self.assertIn(self.viejo.id, self.revisados)
        self.viejo.lead_id.action_set_won()
        self.corridas(-(-len(self.abiertos) // 2))
        self.assertEqual(self.viejo.etapa, 'cerrado')

    def test_los_casos_nuevos_entran_al_recorrido(self):
        self.corridas(1)
        otro = self.sin_chat('Recien Llegado', '61009999')
        self.corridas(-(-(len(self.abiertos) + 1) // 2))
        self.assertIn(otro.id, self.revisados)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaAlertaMiraTodosLosAbiertos(AlertaCase):

    def test_el_caso_viejo_tambien_avisa(self):
        nuevos = [self.caso_de(f'Cliente Nuevo {n}', f'6100{n:04d}')[3] for n in range(3)]
        self.assertLess(self.caso.id, min(caso.id for caso in nuevos), 'Marta es el caso más viejo')
        with patch.object(CA, 'MAX_CASOS_A_REVISAR', 2):
            self.assertEqual(self.pasan(25), 4)
        for caso in (self.caso, *nuevos):
            self.assertTrue(caso.sudo().alerta_sin_atender_en, caso.partner_id.name)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEnvioMasivoMiraTodosLosNuevos(LoteCase):

    def test_el_caso_viejo_entra_a_la_lista(self):
        clientes = self.clientes_nuevos(4)
        viejo = clientes[0][3]
        with patch.object(lote_modelo, 'MAX_CASOS_A_MIRAR', 2), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.lote', level='WARNING'):
            self.Lote.sudo()._armar()
        self.assertIn(viejo, self.lote_de().linea_ids.caso_id)
        self.assertEqual(len(self.lote_de().linea_ids), 4)
