"""El orden de la lista del chofer de fábrica (decisión del dueño, 2026-12-12): «Por zona; dentro de cada zona, el más
antiguo primero». Los pedidos de la misma zona van juntos (el chofer los lleva por lote), en cada zona sale primero el
que lleva más tiempo esperando y los que no tienen zona van al final. Las otras opciones siguen existiendo. Y la
migración que cambia la fábrica de antes («Por cercanía») en una base ya instalada, SOLO si nadie la había tocado."""
import importlib.util
from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tools.misc import file_path

from .common import CELULAR_LUIS, PIN, ChoferesComun
from .test_rutas import LISTA


def cargar_migracion():
    ruta = file_path('dcasa_choferes/migrations/19.0.1.1.0/post-migrate.py')
    especificacion = importlib.util.spec_from_file_location('migracion_orden_choferes', ruta)
    modulo = importlib.util.module_from_spec(especificacion)
    especificacion.loader.exec_module(modulo)
    return modulo


@tagged('post_install', '-at_install')
class TestLaListaVaPorZonaYAntiguedad(ChoferesComun, HttpCase):

    def setUp(self):
        super().setUp()
        self.sofa = self.producto('Zzsofa del orden', 'ZZT-SOFA-ORD', unidades=30)
        self.celulares = 0

    def lista(self):
        self.opener.cookies.clear()
        token = self.csrf_de(self.url_open('/choferes').text)
        self.url_open('/choferes/entrar', data={'csrf_token': token, 'celular': CELULAR_LUIS, 'pin': PIN},
                      allow_redirects=False)
        return self.url_open(LISTA).text

    def pedido_en(self, nombre, barriada, hora):
        """Un pedido a domicilio, pagado y listo, de una casa en esa barriada; llegó a las ``hora`` del 11 dic."""
        self.celulares += 1                      # un celular, una persona: cada cliente trae el suyo
        cliente = self.cliente(nombre, telefono=f'6001-{self.celulares:04d}', calle='Calle de prueba 7')
        cliente.write({'dcasa_barriada': barriada, 'dcasa_distrito': 'La Chorrera'})
        _pedido, salida = self.venta(cliente, [(self.sofa, 1)], metodo=self.metodo_envio)
        self.sincronizar()
        entrega = self.entrega_de(salida)
        self.assertEqual(entrega.estado, 'disponible')
        entrega.sudo().disponible_desde = f'2026-12-11 {hora}:00:00'
        return entrega

    def armar(self):
        """Zonas y antigüedades mezcladas (ninguna zona queda junta en el orden en que llegaron)."""
        self.ajustes.modo_ofrecer = 'todos'
        zeta_nuevo = self.pedido_en('Zz cliente zeta nuevo', 'Zeta Norte', '11')
        alfa_nuevo = self.pedido_en('Zz cliente alfa nuevo', 'Alfa Sur', '10')
        zeta_viejo = self.pedido_en('Zz cliente zeta viejo', 'Zeta Norte', '09')
        alfa_viejo = self.pedido_en('Zz cliente alfa viejo', 'Alfa Sur', '08')
        inventado = self.disponible(self.entrega_envio)          # «Barrio Inventado, La Chorrera»
        inventado.sudo().disponible_desde = '2026-12-11 12:00:00'
        sin_zona = self.disponible(self.entrega_flete)           # sin zona: la casa no se sabe
        sin_zona.sudo().disponible_desde = '2026-12-11 07:00:00'   # el más antiguo de todos, y aun así va al final
        return {'zeta_nuevo': zeta_nuevo, 'alfa_nuevo': alfa_nuevo, 'zeta_viejo': zeta_viejo,
                'alfa_viejo': alfa_viejo, 'inventado': inventado, 'sin_zona': sin_zona}

    def posiciones(self, pagina, entregas, claves):
        return [pagina.index(entregas[clave].name) for clave in claves]

    def assertEnOrden(self, pagina, entregas, claves):
        posiciones = self.posiciones(pagina, entregas, claves)
        self.assertEqual(posiciones, sorted(posiciones), f'el orden esperado era {claves}')

    def test_de_fabrica_las_zonas_juntas_y_en_cada_zona_el_mas_antiguo_primero(self):
        entregas = self.armar()
        self.assertEqual(self.ajustes.orden_lista, 'zona_antiguo')
        pagina = self.lista()
        # Zonas por orden alfabético; dentro de cada una, la que más espera arriba; sin zona, al final.
        self.assertEnOrden(pagina, entregas, ['alfa_viejo', 'alfa_nuevo', 'inventado', 'zeta_viejo', 'zeta_nuevo',
                                              'sin_zona'])
        self.assertEqual(entregas['alfa_viejo']._zona_txt(), 'Alfa Sur, La Chorrera')
        self.assertEqual(entregas['sin_zona']._zona_txt(), '')

    def test_lo_que_llevas_sigue_el_mismo_orden(self):
        entregas = self.armar()
        for clave in ('zeta_nuevo', 'alfa_nuevo', 'zeta_viejo'):
            entregas[clave]._tomar(self.luis)
        pagina = self.lista()
        self.assertEnOrden(pagina, entregas, ['alfa_nuevo', 'zeta_viejo', 'zeta_nuevo'])

    def test_las_otras_opciones_siguen_existiendo_y_ordenan_como_siempre(self):
        entregas = self.armar()
        self.ajustes.orden_lista = 'antiguo'
        self.assertEnOrden(self.lista(), entregas, ['sin_zona', 'alfa_viejo', 'zeta_viejo', 'alfa_nuevo', 'zeta_nuevo',
                                                    'inventado'])
        self.ajustes.orden_lista = 'cercania'
        pagina = self.lista()
        self.assertLess(pagina.index(entregas['inventado'].name), pagina.index(entregas['alfa_viejo'].name),
                        'por cercanía: la única con km sale primero')
        self.ajustes.orden_lista = 'lejos'
        pagina = self.lista()
        self.assertLess(pagina.index(entregas['inventado'].name), pagina.index(entregas['alfa_viejo'].name))
        self.ajustes.orden_lista = 'zona_antiguo'
        self.assertEnOrden(self.lista(), entregas, ['alfa_viejo', 'alfa_nuevo', 'inventado', 'zeta_viejo', 'zeta_nuevo',
                                                    'sin_zona'])

    def test_la_zona_no_cambia_por_mayusculas_ni_acentos(self):
        self.ajustes.modo_ofrecer = 'todos'
        a = self.pedido_en('Zz cliente a', 'ÁRBOL', '11')
        b = self.pedido_en('Zz cliente b', 'zeta', '10')
        c = self.pedido_en('Zz cliente c', 'Árbol', '09')
        self.assertEqual(sorted([a, b, c], key=lambda e: e._clave_de_orden('zona_antiguo')), [c, a, b])


@tagged('post_install', '-at_install')
class TestLaMigracionDelOrden(ChoferesComun):
    """19.0.1.1.0: la fábrica pasó de «Por cercanía» a «Por zona…»; una base ya instalada solo cambia si todavía vale la
    de antes y nadie la había tocado."""

    def setUp(self):
        super().setUp()
        self.Ajustes = self.env['dcasa.chofer.ajustes']
        self.ficha = self.ajustes
        # La preparación común cambió «Qué pedidos ven» con rastro y su comparación sigue pendiente: se cierra aquí,
        # con el orden todavía en su valor de fábrica, para que no cuente como un cambio del orden (en producción no
        # hay nada así).
        self.flush_tracking()

    def flush_tracking(self):
        """Fuerza el rastro de cambios (en producción lo crea el guardado; en una prueba hay que pedirlo)."""
        self.env.flush_all()
        self.env.cr.flush()

    def como_estaba_antes(self, orden='cercania'):
        """La ficha como la dejó la instalación de antes (sin ningún cambio hecho por una persona)."""
        self.ficha.with_context(tracking_disable=True).write({'orden_lista': orden})
        self.env.flush_all()
        self.assertFalse(self.ficha._orden_lo_cambio_una_persona())

    def test_la_ficha_recien_instalada_no_trae_rastro_de_cambios(self):
        """Así queda en producción: crearla (con su valor de fábrica) no cuenta como que una persona la cambió."""
        self.assertFalse(self.ficha._orden_lo_cambio_una_persona())

    def test_con_la_fabrica_de_antes_y_sin_tocar_pasa_a_la_nueva(self):
        self.como_estaba_antes()
        self.assertEqual(self.Ajustes._pasar_el_orden_a_la_fabrica_nueva(), 1)
        self.assertEqual(self.ficha.orden_lista, 'zona_antiguo')
        self.assertEqual(self.Ajustes._orden_lista_vigente(), 'zona_antiguo')
        nota = self.ficha.message_ids.filtered(lambda m: 'Cambio de fábrica' in (m.body or ''))
        self.assertEqual(len(nota), 1, 'queda una nota que dice qué pasó y cómo volver al de antes')
        self.assertIn('Por cercanía', nota.body)

    def test_se_puede_correr_dos_veces_sin_repetir_nada(self):
        self.como_estaba_antes()
        self.assertEqual(self.Ajustes._pasar_el_orden_a_la_fabrica_nueva(), 1)
        mensajes = len(self.ficha.message_ids)
        self.assertEqual(self.Ajustes._pasar_el_orden_a_la_fabrica_nueva(), 0)
        self.assertEqual(len(self.ficha.message_ids), mensajes)

    def test_quien_ya_escogio_otro_orden_se_queda_con_el_suyo(self):
        for orden in ('antiguo', 'lejos', 'zona_antiguo'):
            with self.subTest(orden=orden):
                self.como_estaba_antes(orden)
                self.assertEqual(self.Ajustes._pasar_el_orden_a_la_fabrica_nueva(), 0)
                self.assertEqual(self.ficha.orden_lista, orden)

    def test_quien_escogio_por_cercania_a_proposito_se_queda_con_ella(self):
        """Alguien cambió el orden desde la ficha y volvió a «Por cercanía»: eso es una decisión, no la fábrica."""
        self.como_estaba_antes()
        self.ficha.with_user(self.ger).orden_lista = 'antiguo'
        self.flush_tracking()
        self.ficha.with_user(self.ger).orden_lista = 'cercania'
        self.flush_tracking()
        self.assertTrue(self.ficha._orden_lo_cambio_una_persona(), 'cada cambio deja su rastro en la ficha')
        self.assertEqual(self.Ajustes._pasar_el_orden_a_la_fabrica_nueva(), 0)
        self.assertEqual(self.ficha.orden_lista, 'cercania')

    def test_otros_cambios_de_la_ficha_no_cuentan_como_haber_tocado_el_orden(self):
        self.como_estaba_antes()
        self.ficha.with_user(self.ger).minutos_sin_tomar = 30       # otro ajuste, con su rastro
        self.flush_tracking()
        self.assertFalse(self.ficha._orden_lo_cambio_una_persona())
        self.assertEqual(self.Ajustes._pasar_el_orden_a_la_fabrica_nueva(), 1)
        self.assertEqual(self.ficha.minutos_sin_tomar, 30, 'lo demás queda como estaba')

    def test_el_script_de_la_migracion(self):
        migracion = cargar_migracion()
        self.como_estaba_antes()
        migracion.migrate(self.env.cr, '19.0.1.0.0')
        self.env.invalidate_all()
        self.assertEqual(self.ficha.orden_lista, 'zona_antiguo')
        # Una instalación nueva (sin versión anterior) no toca nada.
        self.como_estaba_antes()
        migracion.migrate(self.env.cr, False)
        self.env.invalidate_all()
        self.assertEqual(self.ficha.orden_lista, 'cercania')

    def test_el_script_nunca_hace_fallar_la_actualizacion(self):
        migracion = cargar_migracion()
        self.como_estaba_antes()
        with patch.object(type(self.Ajustes), '_pasar_el_orden_a_la_fabrica_nueva', side_effect=RuntimeError('roto')), \
                self.assertLogs('migracion_orden_choferes', level='ERROR'):
            migracion.migrate(self.env.cr, '19.0.1.0.0')       # no lanza
        self.env.invalidate_all()
        self.assertEqual(self.ficha.orden_lista, 'cercania', 'queda como estaba y el orden de antes sigue sirviendo')
