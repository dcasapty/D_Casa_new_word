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

from ..models import caso_api
from .common import AHORA
from .test_herramientas_za_novedades import BUSCAR, NovedadesCase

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
