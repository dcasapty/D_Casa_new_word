"""El filtro «Ventana de 24 horas: abierta / cerrada» de la Zona (pedido del dueño, 2026-12-12), en la lista de casos
de Odoo (su vista de búsqueda) y en los filtros de la cola de la pantalla y del MCP. Sale de la misma cuenta que la
etiqueta de cada fila (``ventana_24h``); no cambia el orden de la cola ni ningún freno, y se resuelve sin consultas por
fila.

El reloj va congelado en el lunes 7 de diciembre de 2026, 10:00 a. m. en Panamá (15:00 UTC)."""
import ast
import re
from datetime import timedelta
from pathlib import Path

from freezegun import freeze_time

from odoo.tests import tagged

from ..models import reglas as R
from ..models.ventana_filtro import ESTADOS_DE_LA_VENTANA
from .common import AHORA
from .test_ventana import VentanaCase

VISTAS = Path(__file__).resolve().parents[1] / 'views' / 'za_views.xml'
FORMATO = Path(__file__).resolve().parents[1] / 'static' / 'src' / 'pantalla' / 'js' / 'formato.js'


class FiltroCase(VentanaCase):

    def setUp(self):
        super().setUp()
        # Cuatro casos: dos abiertos (3 h y 23 h), uno cerrado (29 h) y uno sin chat oficial (cliente de la Zona).
        self.abierto_1 = self.caso_con_ventana('Filtro Abierto Uno', '61008001', horas=3)
        self.abierto_2 = self.caso_con_ventana('Filtro Abierto Dos', '61008002', horas=23)
        self.cerrado = self.caso_con_ventana('Filtro Cerrado', '61008003', horas=29)
        self.sin_chat = self.caso_sin_chat_oficial('Filtro Sin Chat', '61008004')
        self.todos = self.abierto_1 | self.abierto_2 | self.cerrado | self.sin_chat

    def ids_del_filtro(self, filtro, usuario=None):
        cola = self.Caso.with_user(usuario or self.admin).za_cola(filtro=filtro, limite=100)
        return [fila['id'] for fila in cola['casos']]


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFiltroDeLaVentanaEnLaCola(FiltroCase):

    def test_los_filtros_existen_en_el_servidor_la_pantalla_y_el_mcp(self):
        self.assertIn('ventana_abierta', R.FILTROS_DE_LA_COLA)
        self.assertIn('ventana_cerrada', R.FILTROS_DE_LA_COLA)
        formato = FORMATO.read_text(encoding='utf-8')
        self.assertIn('clave: "ventana_abierta"', formato)
        self.assertIn('clave: "ventana_cerrada"', formato)

    def test_abierta_trae_solo_las_de_menos_de_24_horas(self):
        self.assertCountEqual(self.ids_del_filtro('ventana_abierta'), (self.abierto_1 | self.abierto_2).ids)

    def test_cerrada_trae_solo_las_que_tienen_chat_oficial_y_ya_pasaron_las_24_horas(self):
        self.assertEqual(self.ids_del_filtro('ventana_cerrada'), self.cerrado.ids)

    def test_sin_chat_oficial_no_sale_en_ninguno_de_los_dos(self):
        self.assertNotIn(self.sin_chat.id, self.ids_del_filtro('ventana_abierta'))
        self.assertNotIn(self.sin_chat.id, self.ids_del_filtro('ventana_cerrada'))
        self.assertIn(self.sin_chat.id, self.ids_del_filtro('todos'))

    def test_coincide_con_lo_que_dice_la_etiqueta_de_cada_fila(self):
        filas = self.filas()
        for estado, filtro in (('abierta', 'ventana_abierta'), ('cerrada', 'ventana_cerrada')):
            con_etiqueta = {i for i, fila in filas.items() if fila['ventana_24h']['estado'] == estado}
            self.assertEqual(set(self.ids_del_filtro(filtro)), con_etiqueta & set(self.todos.ids), estado)

    def test_a_las_24_horas_en_punto_ya_esta_cerrada(self):
        justa = self.caso_con_ventana('Filtro 24 Justas', '61008005', horas=24)
        casi = self.caso_con_ventana('Filtro Casi 24', '61008006', horas=24)
        casi.sudo().conversacion_oficial_id.ultimo_mensaje_cliente += timedelta(seconds=1)
        self.assertIn(justa.id, self.ids_del_filtro('ventana_cerrada'))
        self.assertNotIn(justa.id, self.ids_del_filtro('ventana_abierta'))
        self.assertIn(casi.id, self.ids_del_filtro('ventana_abierta'), 'a las 23 h 59 min 59 s sigue abierta')

    def test_un_chat_oficial_donde_el_cliente_nunca_escribio_cuenta_como_cerrada(self):
        caso = self.caso_con_ventana('Filtro Nunca Escribio', '61008007', horas=3)
        caso.sudo().conversacion_oficial_id.ultimo_mensaje_cliente = False
        self.assertIn(caso.id, self.ids_del_filtro('ventana_cerrada'))
        self.assertEqual(caso.sudo().ventana_estado, 'cerrada')

    def test_los_conteos_traen_los_dos_y_no_suman_de_mas(self):
        conteos = self.Caso.with_user(self.admin).za_cola(filtro='todos', limite=100)['conteos']
        abiertos = len(self.ids_del_filtro('ventana_abierta'))
        cerrados = len(self.ids_del_filtro('ventana_cerrada'))
        self.assertEqual((conteos['ventana_abierta'], conteos['ventana_cerrada']), (abiertos, cerrados))
        self.assertEqual((abiertos, cerrados), (2, 1))
        self.assertLessEqual(abiertos + cerrados, conteos['todos'])

    def test_el_orden_de_la_cola_no_cambia(self):
        """Filtrar es quedarse con los de ese estado en el MISMO orden que ya traía la cola: nada se reordena."""
        orden_de_todos = self.ids_del_filtro('todos')
        for filtro, estado in (('ventana_abierta', 'abierta'), ('ventana_cerrada', 'cerrada')):
            filas = self.filas()
            esperado = [i for i in orden_de_todos if filas[i]['ventana_24h']['estado'] == estado]
            self.assertEqual(self.ids_del_filtro(filtro), esperado, filtro)

    def test_lo_ve_la_persona_de_la_zona_y_lo_cierra_el_mismo_motivo_de_siempre(self):
        self.assertCountEqual(self.ids_del_filtro('ventana_abierta', usuario=self.persona),
                              (self.abierto_1 | self.abierto_2).ids)
        with self.assertRaisesRegex(Exception, 'Ese filtro no existe'):
            self.Caso.with_user(self.persona).za_cola(filtro='ventana_media')

    def test_un_caso_cerrado_no_sale_en_la_cola(self):
        self.abierto_1.sudo().write({'etapa': 'perdido'})
        self.assertNotIn(self.abierto_1.id, self.ids_del_filtro('ventana_abierta'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFiltroDeLaVentanaEnLaListaDeOdoo(FiltroCase):
    """«Casos (lista)» de CRM › Configuración › Zona de Ataque: la vista de búsqueda y el campo buscable."""

    def buscar(self, dominio):
        return self.Caso.sudo().search([('id', 'in', self.todos.ids)] + dominio)

    def test_el_campo_dice_el_estado_de_cada_caso(self):
        self.assertEqual(
            [self.abierto_1.ventana_estado, self.abierto_2.ventana_estado, self.cerrado.ventana_estado,
             self.sin_chat.ventana_estado], ['abierta', 'abierta', 'cerrada', 'sin_chat_oficial'])
        self.assertEqual([clave for clave, _n in ESTADOS_DE_LA_VENTANA], ['abierta', 'cerrada', 'sin_chat_oficial'])

    def test_se_busca_con_igual_distinto_y_en(self):
        self.assertEqual(self.buscar([('ventana_estado', '=', 'abierta')]), self.abierto_1 | self.abierto_2)
        self.assertEqual(self.buscar([('ventana_estado', '=', 'cerrada')]), self.cerrado)
        self.assertEqual(self.buscar([('ventana_estado', '=', 'sin_chat_oficial')]), self.sin_chat)
        self.assertEqual(self.buscar([('ventana_estado', '!=', 'abierta')]), self.cerrado | self.sin_chat)
        self.assertEqual(self.buscar([('ventana_estado', 'in', ['abierta', 'cerrada'])]),
                         self.abierto_1 | self.abierto_2 | self.cerrado)
        self.assertEqual(self.buscar([('ventana_estado', 'not in', ['abierta', 'cerrada'])]), self.sin_chat)

    def test_los_dos_filtros_de_la_vista_de_busqueda_hacen_lo_mismo(self):
        vista = self.env.ref('dcasa_zona_ataque.vista_za_caso_buscar')
        self.assertIn('name="ventana_abierta"', vista.arch)
        self.assertIn('name="ventana_cerrada"', vista.arch)
        texto = VISTAS.read_text(encoding='utf-8')
        dominios = dict(re.findall(r'<filter name="(ventana_\w+)"[^>]*domain="(\[[^"]*\])"', texto))
        self.assertEqual(set(dominios), {'ventana_abierta', 'ventana_cerrada'})
        self.assertEqual(self.buscar(ast.literal_eval(dominios['ventana_abierta'])), self.abierto_1 | self.abierto_2)
        self.assertEqual(self.buscar(ast.literal_eval(dominios['ventana_cerrada'])), self.cerrado)

    def test_la_lista_trae_la_columna(self):
        vista = self.env.ref('dcasa_zona_ataque.vista_za_caso_lista')
        self.assertIn('name="ventana_estado"', vista.arch)

    def test_buscar_cambia_cuando_pasa_el_tiempo(self):
        self.assertIn(self.abierto_2, self.buscar([('ventana_estado', '=', 'abierta')]))
        with freeze_time('2026-12-07 17:00:00'):   # dos horas después: a las 23 h + 2 h ya cerró
            self.env.invalidate_all()
            self.assertIn(self.abierto_2, self.buscar([('ventana_estado', '=', 'cerrada')]))
            self.assertNotIn(self.abierto_2, self.buscar([('ventana_estado', '=', 'abierta')]))

    def test_sin_el_filtro_la_lista_trae_todo_igual(self):
        self.assertEqual(self.buscar([]), self.todos)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElFiltroNoSumaConsultasPorFila(FiltroCase):
    """Lo que el filtro suma a la cola no crece con los casos (se mide contra la misma cola sin filtro)."""

    def consultas(self, filtro):
        self.env.flush_all()
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        self.Caso.with_user(self.admin).za_cola(filtro=filtro, limite=200)
        return self.env.cr.sql_log_count - antes

    def de_mas(self):
        # Los filtros se miden uno por otro: cuántas consultas más que la cola con todos los casos.
        return max(self.consultas('ventana_abierta'), self.consultas('ventana_cerrada')) - self.consultas('todos')

    def test_con_muchos_casos_no_hay_consultas_de_mas_por_fila(self):
        self.consultas('todos')   # cachés de permisos y de vistas: se llenan una vez
        pocas = self.de_mas()
        for n in range(10):
            self.caso_con_ventana(f'Filtro Rendimiento {n:02d}', f'6108{n:04d}', horas=(3, 29, 20, 40)[n % 4])
        muchas = self.de_mas()
        self.assertLessEqual(muchas - pocas, 2, f'el filtro suma {pocas} consultas con 4 casos y {muchas} con 14')
