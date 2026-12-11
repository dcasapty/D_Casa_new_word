"""El Resumen de Juan por rango (2026-12-11): ayer, este mes, un mes, «desde / hasta», la comparación con el periodo
anterior y la serie día por día (o mes por mes). Lo que se prueba:

* los días son de Panamá (un mensaje a las 11 p. m. cae en su día, no en el siguiente de UTC) y los límites son exactos;
* los días sin nada salen en cero y no desaparecen;
* el tope de 366 días y los errores en español sencillo;
* que la serie dice lo mismo que el Resumen (la suma de los días y los totales del periodo);
* una sola consulta por cifra, sin importar cuántos días se miren;
* quién puede verlo.
"""
from datetime import date, datetime, timedelta

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import BaseCase, new_test_user, tagged

from ..models import panel_calculos as C
from .common import JuanCase
from .test_panel_juan import panama

HOY = date(2026, 10, 9)   # viernes


@tagged('post_install', '-at_install')
class TestRangosPuros(BaseCase):
    """Las cuentas de fechas, sin base de datos."""

    def rango(self, periodo, **kw):
        return C.rango_del_periodo(periodo, HOY, **kw)

    def test_los_atajos(self):
        esperados = {
            'hoy': (date(2026, 10, 9), date(2026, 10, 9)),
            'ayer': (date(2026, 10, 8), date(2026, 10, 8)),
            '7_dias': (date(2026, 10, 3), date(2026, 10, 9)),
            '30_dias': (date(2026, 9, 10), date(2026, 10, 9)),
            '90_dias': (date(2026, 7, 12), date(2026, 10, 9)),
            '12_meses': (date(2025, 10, 10), date(2026, 10, 9)),
            'este_mes': (date(2026, 10, 1), date(2026, 10, 9)),
            'mes_pasado': (date(2026, 9, 1), date(2026, 9, 30)),
        }
        for periodo, (desde, hasta) in esperados.items():
            with self.subTest(periodo=periodo):
                r = self.rango(periodo)
                self.assertEqual((r['desde'], r['hasta']), (desde, hasta))
                self.assertEqual(r['dias'], (hasta - desde).days + 1)

    def test_los_periodos_de_siempre_dan_lo_mismo_que_antes(self):
        """Mismos días que ``limites_del_periodo`` (hasta hoy a medianoche de Panamá)."""
        ahora = datetime(2026, 10, 9, 13, 30)
        for periodo in C.PERIODOS:
            with self.subTest(periodo=periodo):
                inicio, fin = C.limites_del_periodo(periodo, ahora)
                r = self.rango(periodo)
                self.assertEqual((r['desde'], r['hasta'] + timedelta(days=1)), (inicio.date(), fin.date()))

    def test_el_mes_pasado_en_enero_es_diciembre_del_anio_anterior(self):
        r = C.rango_del_periodo('mes_pasado', date(2027, 1, 15))
        self.assertEqual((r['desde'], r['hasta']), (date(2026, 12, 1), date(2026, 12, 31)))

    def test_un_mes_cualquiera_y_el_mes_en_curso_solo_hasta_hoy(self):
        r = self.rango('mes', mes='2026-02')
        self.assertEqual((r['desde'], r['hasta'], r['dias'], r['nombre']), (
            date(2026, 2, 1), date(2026, 2, 28), 28, 'Febrero de 2026'))
        r = self.rango('mes', mes='2026-10')
        self.assertEqual((r['desde'], r['hasta']), (date(2026, 10, 1), HOY), 'el mes en curso llega hasta hoy')
        for malo in (None, '', 'octubre', '2026-13', '2026-1', 202610, '2026-10-01'):
            with self.subTest(mes=malo), self.assertRaises(C.RangoInvalido):
                self.rango('mes', mes=malo)
        with self.assertRaises(C.RangoInvalido) as error:
            self.rango('mes', mes='2026-11')
        self.assertIn('todavía no llega', str(error.exception))

    def test_desde_y_hasta(self):
        r = self.rango('rango', desde='2026-10-03', hasta='2026-10-05')
        self.assertEqual((r['desde'], r['hasta'], r['dias']), (date(2026, 10, 3), date(2026, 10, 5), 3))
        self.assertEqual(self.rango('rango', desde='2026-10-03')['hasta'], HOY, 'sin «hasta», llega hasta hoy')
        self.assertEqual(self.rango('rango', desde='2026-10-03', hasta='2026-12-31')['hasta'], HOY,
                         'un «hasta» futuro se recorta a hoy')
        self.assertEqual(self.rango('rango', desde=date(2026, 10, 9), hasta=date(2026, 10, 9))['nombre'],
                         'El 9 de octubre de 2026')

    def test_fechas_que_no_sirven(self):
        casos = [({'desde': None}, 'Falta'), ({'desde': '2026-10-20'}, 'todavía no llega'),
                 ({'desde': '2026-10-05', 'hasta': '2026-10-01'}, 'no puede ser después'),
                 ({'desde': 'ayer'}, 'no se entiende'), ({'desde': '2026-13-45'}, 'no se entiende'),
                 ({'desde': '2026-10-01', 'hasta': 'mañana'}, 'no se entiende'), ({'desde': True}, 'no se entiende'),
                 ({'desde': ['2026-10-01']}, 'no se entiende')]
        for kw, texto in casos:
            with self.subTest(kw=kw), self.assertRaises(C.RangoInvalido) as error:
                self.rango('rango', **kw)
            self.assertIn(texto, str(error.exception))
        with self.assertRaises(C.RangoInvalido) as error:
            self.rango('semana')
        self.assertIn('Periodo desconocido', str(error.exception))

    def test_el_tope_es_de_366_dias(self):
        ultimo_bueno = HOY - timedelta(days=365)
        self.assertEqual(self.rango('rango', desde=ultimo_bueno.isoformat())['dias'], 366)
        with self.assertRaises(C.RangoInvalido) as error:
            self.rango('rango', desde=(ultimo_bueno - timedelta(days=1)).isoformat())
        self.assertIn('366 días', str(error.exception))
        self.assertIn('Pediste 367', str(error.exception))
        with self.assertRaises(C.RangoInvalido):
            self.rango('rango', desde='1900-01-01')   # el año 1900: nunca consulta nada

    def test_el_periodo_anterior_es_del_mismo_largo_y_pegado(self):
        self.assertEqual(C.periodo_anterior(date(2026, 10, 3), date(2026, 10, 9)),
                         (date(2026, 9, 26), date(2026, 10, 2)))
        self.assertEqual(C.periodo_anterior(HOY, HOY), (date(2026, 10, 8), date(2026, 10, 8)))

    def test_el_cambio_nunca_inventa_un_porcentaje(self):
        self.assertEqual(C.cambio_porcentual(112, 100), 12.0)
        self.assertEqual(C.cambio_porcentual(50, 100), -50.0)
        self.assertEqual(C.cambio_porcentual(100, 100), 0.0)
        self.assertEqual(C.cambio_porcentual(0, 100), -100.0)
        self.assertEqual(C.cambio_porcentual(1, 3), -66.7)
        self.assertIsNone(C.cambio_porcentual(5, 0), 'antes no había nada: sin datos antes')
        self.assertIsNone(C.cambio_porcentual(0, 0))
        self.assertIsNone(C.cambio_porcentual(5, None))
        self.assertIsNone(C.cambio_porcentual(None, 5))

    def test_los_casilleros_incluyen_los_dias_sin_nada(self):
        casilleros = C.casilleros(date(2026, 10, 3), date(2026, 10, 9), False)
        self.assertEqual([c['clave'] for c in casilleros], [date(2026, 10, d) for d in range(3, 10)])
        meses = C.casilleros(date(2026, 8, 20), date(2026, 10, 9), True)
        self.assertEqual([(c['clave'], c['desde'], c['hasta']) for c in meses], [
            (date(2026, 8, 1), date(2026, 8, 20), date(2026, 8, 31)),
            (date(2026, 9, 1), date(2026, 9, 1), date(2026, 9, 30)),
            (date(2026, 10, 1), date(2026, 10, 1), date(2026, 10, 9))])

    def test_los_meses_para_elegir(self):
        meses = C.meses_para_elegir(HOY)
        self.assertEqual((len(meses), meses[0], meses[1]['valor'], meses[-1]['valor']), (
            24, {'valor': '2026-10', 'nombre': 'Octubre de 2026'}, '2026-09', '2024-11'))


@tagged('post_install', '-at_install')
class TestResumenPorRango(JuanCase):

    AHORA = panama(2026, 10, 9, 13, 0)    # viernes 9 de octubre, 1:00 p. m. en Panamá

    def setUp(self):
        super().setUp()
        self.panel = self.env['dcasa.juan.panel'].with_user(self.vendedora)
        reloj = freeze_time(self.AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)

    def hablan(self, id_externo, cliente_a=None, bot_a=None, vendedora_a=None, nombre=None):
        """El cliente escribe, el asistente contesta y, si se pide, una vendedora también. Horas de Panamá."""
        conv = None
        if cliente_a:
            conv = self.registrar('Hola, busco una cama', id_externo=id_externo, ts=cliente_a, nombre=nombre)[0]
        if bot_a:
            self.registrar('Claro, te cuento.', id_externo=id_externo, autor='bot', ts=bot_a)
        if vendedora_a:
            self.registrar('Te atiendo yo.', id_externo=id_externo, autor='vendedora', ts=vendedora_a)
        return conv

    def factura(self, partner, precio, pagar=True, fecha=None, vendedora=None):
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': partner.id, 'invoice_date': fecha or fields.Date.today(),
            'invoice_user_id': (self.vendedora if vendedora is None else vendedora).id,
            'invoice_line_ids': [Command.create({'name': 'Cama', 'quantity': 1, 'price_unit': precio,
                                                 'tax_ids': [Command.clear()]})]})
        factura.action_post()
        if pagar:
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids,
            ).create({'payment_date': factura.invoice_date})._create_payments()
        return factura

    def datos_de_varios_dias(self):
        """Una semana con movimiento: Ana escribe el 7 y el 8 (el asistente contesta los dos días), Beto el 7 (lo
        atiende una persona), Carla el 8 a las 11:30 p. m. y facturas en dos días."""
        ana = self.hablan('50761000001', panama(2026, 10, 7, 9, 0), panama(2026, 10, 7, 9, 1), nombre='Ana')
        self.hablan('50761000001', panama(2026, 10, 8, 9, 0), panama(2026, 10, 8, 9, 1))
        beto = self.hablan('50761000002', panama(2026, 10, 7, 10, 0), panama(2026, 10, 7, 10, 1),
                           panama(2026, 10, 7, 10, 30), nombre='Beto')
        self.hablan('50761000003', panama(2026, 10, 8, 23, 30), panama(2026, 10, 8, 23, 31), nombre='Carla')
        self.factura(ana.partner_id, 100.0, fecha=date(2026, 10, 7))
        self.factura(beto.partner_id, 200.0, fecha=date(2026, 10, 7))
        self.factura(self.env['res.partner'].create({'name': 'Zzsin conversación'}), 40.0, fecha=date(2026, 10, 8))
        return ana, beto

    # ------------------------------------------------------------------
    # Los días son de Panamá
    # ------------------------------------------------------------------

    def test_un_mensaje_de_las_11_pm_cae_en_su_dia_y_no_en_el_de_utc(self):
        self.hablan('50761000001', panama(2026, 10, 7, 23, 0), None)     # 04:00 UTC del 8: sigue siendo del 7
        self.hablan('50761000002', panama(2026, 10, 7, 23, 59, 59), None)
        self.hablan('50761000003', panama(2026, 10, 8, 0, 0, 0), None)   # 05:00 UTC exactas: ya es del 8
        serie = self.panel.serie_por_dia('rango', '2026-10-06', '2026-10-09')
        por_dia = {f['fecha']: f for f in serie['filas']}
        self.assertEqual((por_dia['2026-10-07']['mensajes_recibidos'], por_dia['2026-10-08']['mensajes_recibidos']),
                         (2, 1))
        self.assertEqual(por_dia['2026-10-07']['clientes_unicos'], 2)
        self.assertEqual(por_dia['2026-10-06']['mensajes'], 0)

    def test_los_limites_de_ayer_y_de_hoy_son_la_medianoche_de_panama(self):
        self.hablan('50761000001', panama(2026, 10, 8, 23, 59, 59), None)    # 04:59:59 UTC de hoy: es de ayer
        self.hablan('50761000002', panama(2026, 10, 9, 0, 0, 0), None)       # 05:00 UTC: es de hoy
        self.assertEqual(self.panel.resumen('ayer')['mensajes']['entrantes'], 1)
        self.assertEqual(self.panel.resumen('hoy')['mensajes']['entrantes'], 1)
        self.assertEqual(self.panel.resumen('rango', '2026-10-08', '2026-10-09')['mensajes']['entrantes'], 2)

    def test_el_dia_de_una_factura_es_su_fecha(self):
        conv = self.hablan('50761000001', panama(2026, 10, 8, 20, 0), panama(2026, 10, 8, 20, 1))
        self.factura(conv.partner_id, 100.0, fecha=date(2026, 10, 8))
        por_dia = {f['fecha']: f for f in self.panel.serie_por_dia('rango', '2026-10-07', '2026-10-09')['filas']}
        self.assertEqual((por_dia['2026-10-08']['facturado_asistente'], por_dia['2026-10-08']['facturado_total'],
                          por_dia['2026-10-09']['facturado_total']), (100.0, 100.0, 0.0))

    # ------------------------------------------------------------------
    # Atajos, rangos y errores
    # ------------------------------------------------------------------

    def test_los_atajos_del_resumen(self):
        self.datos_de_varios_dias()
        casos = {'ayer': ('2026-10-08', '2026-10-08'), 'este_mes': ('2026-10-01', '2026-10-09'),
                 'mes_pasado': ('2026-09-01', '2026-09-30'), '7_dias': ('2026-10-03', '2026-10-09')}
        for periodo, (desde, hasta) in casos.items():
            with self.subTest(periodo=periodo):
                r = self.panel.resumen(periodo)
                self.assertEqual((r['desde_dia'], r['hasta_dia']), (desde, hasta))
        self.assertEqual(self.panel.resumen('ayer')['periodo_nombre'], 'Ayer')
        self.assertEqual(self.panel.resumen('mes', mes='2026-09')['periodo_nombre'], 'Septiembre de 2026')
        # Ayer: Ana (8), Carla (8, 11:30 p. m.): 2 clientes y 3 mensajes del asistente y de clientes... (2 + 2).
        ayer = self.panel.resumen('ayer')
        self.assertEqual((ayer['clientes_unicos'], ayer['mensajes']['entrantes'], ayer['mensajes']['del_asistente']),
                         (2, 2, 2))
        self.assertEqual(self.panel.resumen('mes_pasado')['mensajes']['total'], 0)

    def test_lo_de_siempre_sigue_igual(self):
        """Los periodos de antes dan las mismas cifras que dan los atajos nuevos con los mismos días."""
        self.datos_de_varios_dias()
        siete = self.panel.resumen('7_dias')
        mismo = self.panel.resumen('rango', '2026-10-03', '2026-10-09')
        for clave in ('mensajes', 'clientes_unicos', 'conversaciones', 'resueltas_sin_humano', 'oportunidades_creadas',
                      'ventas', 'tasa_de_cierre', 'primera_respuesta', 'desde', 'hasta'):
            self.assertEqual(siete[clave], mismo[clave], clave)

    def test_el_tope_de_366_dias_con_un_mensaje_claro(self):
        for metodo in ('resumen', 'serie_por_dia'):
            with self.subTest(metodo=metodo):
                self.assertTrue(getattr(self.panel, metodo)('rango', '2025-10-09', '2026-10-09'))   # 366 días
                with self.assertRaises(UserError) as error:
                    getattr(self.panel, metodo)('rango', '2025-10-08', '2026-10-09')
                self.assertIn('366 días', str(error.exception.args[0]))
        with self.assertRaises(UserError):
            self.env['dcasa.juan.panel'].with_user(self.gerente).por_persona('rango', '2020-01-01', '2026-10-09')

    def test_errores_en_espanol_sencillo(self):
        for argumentos, texto in ((('semana',), 'Periodo desconocido'), (('rango', None), 'Falta'),
                                  (('rango', '2026-10-09', '2026-10-01'), 'no puede ser después'),
                                  (('rango', '2026-12-01'), 'todavía no llega'), (('mes', None, None, '2026-11'),
                                                                                    'todavía no llega'),
                                  (('mes', None, None, 'nada'), 'Elige un mes')):
            with self.subTest(argumentos=argumentos), self.assertRaises(UserError) as error:
                self.panel.resumen(*argumentos)
            self.assertIn(texto, str(error.exception.args[0]))

    def test_por_persona_acepta_el_mismo_rango(self):
        self.hablan('50761000001', panama(2026, 10, 8, 9, 0), panama(2026, 10, 8, 9, 1), panama(2026, 10, 8, 9, 5))
        # Los mensajes de las personas escritos en Odoo dicen quién los escribió.
        self.env.cr.execute("UPDATE dcasa_mensaje SET usuario_id = %s WHERE autor = 'vendedora'", [self.vendedora.id])
        gerente = self.env['dcasa.juan.panel'].with_user(self.gerente)
        ayer = gerente.por_persona('ayer')['personas']
        self.assertEqual([(f['nombre'], f['mensajes'], f['conversaciones']) for f in ayer],
                         [('Vendedora Prueba', 1, 1)])
        self.assertEqual(ayer, gerente.por_persona('rango', '2026-10-08', '2026-10-08')['personas'])
        self.assertEqual(ayer, gerente.por_persona('mes', mes='2026-10')['personas'])
        self.assertEqual(gerente.por_persona('hoy')['personas'], [])

    # ------------------------------------------------------------------
    # La serie dice lo mismo que el Resumen
    # ------------------------------------------------------------------

    def test_los_dias_sin_datos_salen_en_cero(self):
        self.hablan('50761000001', panama(2026, 10, 5, 9, 0), None)
        serie = self.panel.serie_por_dia('rango', '2026-10-03', '2026-10-09')
        self.assertEqual((serie['agrupado'], serie['dias'], len(serie['filas'])), ('dia', 7, 7))
        self.assertEqual([f['fecha'] for f in serie['filas']], [f'2026-10-0{d}' for d in range(3, 10)])
        vacia = serie['filas'][0]
        for clave in ('mensajes_recibidos', 'mensajes_enviados', 'mensajes', 'clientes_unicos', 'resueltas_sin_humano',
                      'facturado_asistente', 'facturado_total'):
            self.assertEqual(vacia[clave], 0, clave)
        self.assertEqual(serie['filas'][2]['mensajes_recibidos'], 1)
        self.assertEqual(serie['filas'][0]['nombre'], 'sábado 3 de octubre de 2026')
        self.assertEqual((serie['filas'][0]['etiqueta'], serie['filas'][4]['etiqueta']), ('sáb 3', 'mié 7'))
        self.assertEqual(serie['filas'][0]['etiqueta_tabla'], 'sáb 3 oct', 'el año va solo si el periodo cruza de año')
        cruza = self.panel.serie_por_dia('rango', '2025-12-30', '2026-01-02')['filas']
        self.assertEqual([f['etiqueta_tabla'] for f in cruza], ['mar 30 dic 2025', 'mié 31 dic 2025', 'jue 1 ene 2026',
                                                              'vie 2 ene 2026'])
        # Un periodo entero sin nada también devuelve todos sus días.
        sin_nada = self.panel.serie_por_dia('mes', mes='2026-02')
        self.assertEqual(len(sin_nada['filas']), 28)
        self.assertEqual(sum(f['mensajes'] for f in sin_nada['filas']), 0)

    def test_la_suma_de_los_dias_es_el_total_del_resumen(self):
        self.datos_de_varios_dias()
        for periodo, kw in (('7_dias', {}), ('ayer', {}), ('este_mes', {}), ('30_dias', {}),
                            ('rango', {'desde': '2026-10-07', 'hasta': '2026-10-08'}), ('mes', {'mes': '2026-10'}),
                            ('12_meses', {}), ('mes_pasado', {})):
            with self.subTest(periodo=periodo, **kw):
                r = self.panel.resumen(periodo, **kw)
                s = self.panel.serie_por_dia(periodo, **kw)
                filas, t = s['filas'], s['totales']
                self.assertEqual((s['desde_dia'], s['hasta_dia'], s['dias']),
                                 (r['desde_dia'], r['hasta_dia'], r['dias']))
                # Lo que se suma: la suma de las filas es el total del Resumen.
                self.assertEqual(sum(f['mensajes_recibidos'] for f in filas), r['mensajes']['entrantes'])
                self.assertEqual(sum(f['mensajes_enviados'] for f in filas),
                                 r['mensajes']['del_asistente'] + r['mensajes']['de_vendedoras'])
                self.assertEqual(sum(f['mensajes'] for f in filas), r['mensajes']['total'])
                self.assertAlmostEqual(sum(f['facturado_asistente'] for f in filas), r['ventas']['monto'], places=2)
                self.assertAlmostEqual(sum(f['facturado_total'] for f in filas), r['ventas']['todas']['monto'],
                                       places=2)
                # Lo que se cuenta una vez en todo el periodo: el total de la serie es el del Resumen.
                self.assertEqual(t['mensajes'], r['mensajes']['total'])
                self.assertEqual((t['clientes_unicos'], t['resueltas_sin_humano']),
                                 (r['clientes_unicos'], r['resueltas_sin_humano']))
                self.assertEqual((t['facturado_asistente'], t['facturado_total']),
                                 (r['ventas']['monto'], r['ventas']['todas']['monto']))

    def test_las_cifras_de_un_solo_dia_son_las_del_resumen_de_ese_dia(self):
        self.datos_de_varios_dias()
        for dia in ('2026-10-07', '2026-10-08'):
            with self.subTest(dia=dia):
                r = self.panel.resumen('rango', dia, dia)
                fila = self.panel.serie_por_dia('rango', dia, dia)['filas'][0]
                self.assertEqual((fila['clientes_unicos'], fila['resueltas_sin_humano'], fila['mensajes']),
                                 (r['clientes_unicos'], r['resueltas_sin_humano'], r['mensajes']['total']))
                self.assertEqual((fila['facturado_asistente'], fila['facturado_total']),
                                 (r['ventas']['monto'], r['ventas']['todas']['monto']))

    def test_clientes_y_resueltas_no_son_la_suma_de_los_dias(self):
        """Ana escribe dos días: sale en los dos, pero en el periodo es un solo cliente (como en el Resumen)."""
        self.datos_de_varios_dias()
        serie = self.panel.serie_por_dia('rango', '2026-10-07', '2026-10-08')
        por_dia = {f['fecha']: f for f in serie['filas']}
        # El 7: Ana y Beto escriben (2 clientes); resuelta sin persona: solo Ana (a Beto lo atendió una persona).
        siete, ocho = por_dia['2026-10-07'], por_dia['2026-10-08']
        self.assertEqual((siete['clientes_unicos'], siete['resueltas_sin_humano']), (2, 1))
        # El 8: Ana y Carla; las dos resueltas por el asistente.
        self.assertEqual((ocho['clientes_unicos'], ocho['resueltas_sin_humano']), (2, 2))
        # En los dos días juntos: 3 clientes distintos (Ana, Beto, Carla), no 4; y 2 conversaciones resueltas, no 3.
        self.assertEqual((serie['totales']['clientes_unicos'], serie['totales']['resueltas_sin_humano']), (3, 2))
        self.assertNotIn('clientes_unicos', serie['suman_por_dia'])
        self.assertNotIn('resueltas_sin_humano', serie['suman_por_dia'])

    def test_lo_facturado_por_dia(self):
        self.datos_de_varios_dias()
        serie = self.panel.serie_por_dia('rango', '2026-10-06', '2026-10-09')
        por_dia = {f['fecha']: f for f in serie['filas']}
        # El 7: dos facturas pagadas, de clientes que hablaron con el asistente (Ana sola; Beto con una persona).
        self.assertEqual((por_dia['2026-10-07']['facturado_asistente'], por_dia['2026-10-07']['facturado_total']),
                         (300.0, 300.0))
        # El 8: una factura de un cliente que nunca habló con el asistente: cuenta en el total, no en el asistente.
        self.assertEqual((por_dia['2026-10-08']['facturado_asistente'], por_dia['2026-10-08']['facturado_total']),
                         (0.0, 40.0))
        self.assertEqual(por_dia['2026-10-06']['facturado_total'], 0.0)
        self.assertEqual(serie['totales']['facturado_total'], 340.0)
        self.assertEqual(serie['moneda'], self.env.company.currency_id.symbol)

    def test_una_factura_sin_pagar_no_se_cuenta(self):
        conv = self.hablan('50761000001', panama(2026, 10, 7, 9, 0), panama(2026, 10, 7, 9, 1))
        self.factura(conv.partner_id, 100.0, pagar=False, fecha=date(2026, 10, 7))
        self.assertEqual(self.panel.serie_por_dia('7_dias')['totales']['facturado_total'], 0.0)

    def test_si_el_asistente_hizo_la_cotizacion_cuenta_como_suya(self):
        conv = self.hablan('50761000001', panama(2026, 8, 1, 9, 0), panama(2026, 8, 1, 9, 1))   # hace más de 30 días
        factura = self.factura(conv.partner_id, 80.0, fecha=date(2026, 10, 7))
        self.assertEqual(self.panel.serie_por_dia('7_dias')['totales']['facturado_asistente'], 0.0)
        self.env.cr.execute("UPDATE account_move SET dcasa_origen = 'chatbot' WHERE id = %s", [factura.id])
        self.assertEqual(self.panel.serie_por_dia('7_dias')['totales']['facturado_asistente'], 80.0)

    def test_si_el_periodo_pasa_de_62_dias_es_un_casillero_por_mes(self):
        self.datos_de_varios_dias()
        self.hablan('50761000009', panama(2026, 8, 20, 9, 0), panama(2026, 8, 20, 9, 1))
        serie = self.panel.serie_por_dia('rango', '2026-08-01', '2026-10-09')
        self.assertEqual((serie['agrupado'], serie['dias']), ('mes', 70))
        self.assertEqual([f['fecha'] for f in serie['filas']], ['2026-08-01', '2026-09-01', '2026-10-01'])
        self.assertEqual([f['etiqueta'] for f in serie['filas']], ['ago 2026', 'sep 2026', 'oct 2026'])
        self.assertEqual([f['nombre'] for f in serie['filas']][2], 'octubre de 2026 (del 1 al 9)')
        self.assertTrue(serie['filas'][2]['parcial'])
        self.assertFalse(serie['filas'][0]['parcial'] or serie['filas'][1]['parcial'])
        self.assertEqual(serie['filas'][0]['mensajes_recibidos'], 1)
        self.assertEqual(serie['filas'][1]['mensajes'], 0, 'septiembre sin nada sigue en la lista, en cero')
        r = self.panel.resumen('rango', '2026-08-01', '2026-10-09')
        self.assertEqual(sum(f['mensajes'] for f in serie['filas']), r['mensajes']['total'])
        self.assertEqual(serie['totales']['clientes_unicos'], r['clientes_unicos'])
        # Un año entero: un casillero por mes (13 como mucho) y nada se pierde.
        anio = self.panel.serie_por_dia('12_meses')
        self.assertEqual((anio['agrupado'], len(anio['filas'])), ('mes', 13))
        self.assertEqual(sum(f['mensajes'] for f in anio['filas']), self.panel.resumen('12_meses')['mensajes']['total'])
        # Hasta 62 días todavía es una barra por día.
        self.assertEqual(self.panel.serie_por_dia('rango', '2026-08-08', '2026-10-09')['agrupado'], 'mes')   # 63 días
        self.assertEqual(self.panel.serie_por_dia('rango', '2026-08-09', '2026-10-09')['agrupado'], 'dia')   # 62 días

    def test_una_sola_consulta_por_cifra_sin_importar_cuantos_dias(self):
        """Nada de una consulta por día: mirar 7 días, 60 días o un año usa las mismas consultas."""
        self.datos_de_varios_dias()
        cuentas = {}
        self.panel.serie_por_dia('hoy')   # la primera vez se llenan las cachés de permisos y ajustes
        for periodo in ('hoy', '7_dias', '30_dias', 'este_mes', '12_meses'):
            self.env.flush_all()
            antes = self.env.cr.sql_log_count
            self.panel.serie_por_dia(periodo)
            cuentas[periodo] = self.env.cr.sql_log_count - antes
        self.assertEqual(len(set(cuentas.values())), 1, cuentas)
        self.assertLessEqual(max(cuentas.values()), 12, cuentas)

    # ------------------------------------------------------------------
    # La comparación con el periodo anterior
    # ------------------------------------------------------------------

    def test_comparacion_con_el_periodo_anterior(self):
        # Esta semana (3 al 9 de octubre): Ana, 3 mensajes. La semana de antes (26 de septiembre al 2 de octubre): Beto
        # y Dani, 4 mensajes.
        self.hablan('50761000001', panama(2026, 10, 7, 9, 0), panama(2026, 10, 7, 9, 1), nombre='Ana')
        self.registrar('Otra pregunta', id_externo='50761000001', ts=panama(2026, 10, 8, 9, 0))
        self.hablan('50761000002', panama(2026, 9, 30, 9, 0), panama(2026, 9, 30, 9, 1), nombre='Beto')
        self.hablan('50761000004', panama(2026, 9, 29, 9, 0), panama(2026, 9, 29, 9, 1), nombre='Dani')
        c = self.panel.resumen('7_dias')['comparacion']
        self.assertEqual((c['desde_dia'], c['hasta_dia'], c['dias']), ('2026-09-26', '2026-10-02', 7))
        self.assertEqual(c['mensajes'], {'antes': 4, 'cambio_pct': -25.0})
        self.assertEqual(c['clientes_unicos'], {'antes': 2, 'cambio_pct': -50.0})
        self.assertEqual(c['resueltas_sin_humano'], {'antes': 2, 'cambio_pct': -50.0})
        self.assertEqual(c['ventas_monto'], {'antes': 0.0, 'cambio_pct': None},
                         'si antes no había ventas no hay porcentaje: «sin datos antes»')
        # Y al revés: la semana de antes pasa a ser la de ahora y el cambio sube.
        subio = self.panel.resumen('rango', '2026-09-26', '2026-10-02')['comparacion']
        self.assertEqual((subio['mensajes']['antes'], subio['mensajes']['cambio_pct']), (0, None))

    def test_sin_nada_antes_no_hay_porcentaje(self):
        self.hablan('50761000001', panama(2026, 10, 8, 9, 0), panama(2026, 10, 8, 9, 1))
        c = self.panel.resumen('ayer')['comparacion']
        self.assertEqual((c['desde_dia'], c['hasta_dia']), ('2026-10-07', '2026-10-07'))
        for clave in ('mensajes', 'clientes_unicos', 'resueltas_sin_humano', 'ventas_monto'):
            self.assertIsNone(c[clave]['cambio_pct'], clave)

    def test_el_periodo_anterior_de_un_mes_es_igual_de_largo(self):
        c = self.panel.resumen('mes', mes='2026-09')['comparacion']
        self.assertEqual((c['desde_dia'], c['hasta_dia'], c['dias']), ('2026-08-02', '2026-08-31', 30))

    # ------------------------------------------------------------------
    # Quién lo ve
    # ------------------------------------------------------------------

    def test_solo_el_equipo_de_ventas(self):
        for usuario in (self.interno, self.portal):
            for metodo, argumentos in (('serie_por_dia', ['7_dias']),
                                       ('resumen', ['rango', '2026-10-01', '2026-10-09'])):
                with self.subTest(usuario=usuario.login, metodo=metodo), self.assertRaises(AccessError):
                    call_kw(self.env(user=usuario)['dcasa.juan.panel'], metodo, argumentos, {})

    def test_la_serie_solo_lleva_numeros(self):
        """Nada de lo que escribió un cliente: ni nombres, ni textos, ni celulares."""
        self.hablan('50761000001', panama(2026, 10, 7, 9, 0), panama(2026, 10, 7, 9, 1), nombre='Zzcliente Secreto')
        texto = str(self.panel.serie_por_dia('30_dias')) + str(self.panel.resumen('30_dias'))
        for privado in ('Zzcliente', 'Hola, busco una cama', '50761000001'):
            self.assertNotIn(privado, texto)

    def test_la_vendedora_solo_suma_sus_facturas_y_gerencia_las_de_toda_la_tienda(self):
        conv = self.hablan('50761000001', panama(2026, 10, 7, 9, 0), panama(2026, 10, 7, 9, 1), nombre='Ana')
        ana = new_test_user(self.env, login='serie_rol_vendedora', name='Ana Rol Vendedora',
                            groups='base.group_user,dcasa_base.group_vendedora')
        self.assertTrue(ana._dcasa_solo_lo_suyo())
        self.factura(conv.partner_id, 100.0, vendedora=ana, fecha=date(2026, 10, 7))
        self.factura(conv.partner_id, 40.0, vendedora=self.env['res.users'], fecha=date(2026, 10, 7))
        self.factura(conv.partner_id, 250.0, vendedora=self.gerente, fecha=date(2026, 10, 7))
        propia = self.env['dcasa.juan.panel'].with_user(ana).serie_por_dia('7_dias')['totales']
        todo = self.env['dcasa.juan.panel'].with_user(self.gerente).serie_por_dia('7_dias')['totales']
        self.assertEqual((propia['facturado_asistente'], propia['facturado_total']), (140.0, 140.0))
        self.assertEqual((todo['facturado_asistente'], todo['facturado_total']), (390.0, 390.0))

    def test_la_zona_no_aparece_sin_su_modulo_o_sin_ser_gerencia(self):
        """Sin la Zona de Ataque (o para quien no es de Gerencia): sin métrica y sin columna de la Zona."""
        serie = self.panel.serie_por_dia('7_dias')
        self.assertFalse(serie['zona_visible'])
        self.assertNotIn('facturado_zona', [m['clave'] for m in serie['metricas']])
        self.assertTrue(all(f['facturado_zona'] is None for f in serie['filas']))
        self.assertIsNone(serie['totales']['facturado_zona'])

    def test_las_metricas_del_grafico(self):
        serie = self.panel.serie_por_dia('7_dias')
        self.assertEqual([m['clave'] for m in serie['metricas']], [
            'mensajes', 'clientes_unicos', 'resueltas_sin_humano', 'facturado_asistente', 'facturado_total'])
        self.assertEqual({m['tipo'] for m in serie['metricas']}, {'cantidad', 'dinero'})
        self.assertTrue(all(m['ayuda'].endswith('.') for m in serie['metricas']))

    def test_la_zona_horaria_viene_de_los_ajustes(self):
        self.assertEqual(self.panel.serie_por_dia('hoy')['zona'], 'America/Panama')
        self.assertEqual(self.panel.resumen('hoy')['hoy_dia'], '2026-10-09')
        self.assertEqual(len(self.panel.resumen('hoy')['meses_para_elegir']), 24)

    def test_cada_bloque_que_cuenta_solo_mensajes_de_verdad(self):
        conv = self.hablan('50761000001', panama(2026, 10, 7, 9, 0), panama(2026, 10, 7, 9, 1))
        self.env['dcasa.conversacion'].with_user(self.vendedora).agregar_nota(conv.id, 'nota interna')
        fila = next(f for f in self.panel.serie_por_dia('7_dias')['filas'] if f['fecha'] == '2026-10-07')
        self.assertEqual((fila['mensajes_recibidos'], fila['mensajes_enviados']), (1, 1), 'la nota no cuenta')

    def test_ayer_a_las_11_pm_no_cuenta_para_hoy_aunque_en_utc_ya_sea_hoy(self):
        self.hablan('50761000001', panama(2026, 10, 8, 23, 0), panama(2026, 10, 8, 23, 1))
        hoy = self.panel.resumen('hoy')
        self.assertEqual((hoy['mensajes']['total'], hoy['clientes_unicos'], hoy['resueltas_sin_humano']), (0, 0, 0))
        ayer = self.panel.resumen('ayer')
        self.assertEqual((ayer['mensajes']['total'], ayer['clientes_unicos'], ayer['resueltas_sin_humano']), (2, 1, 1))


@tagged('post_install', '-at_install')
class TestRecuerdoDeLaFecha(BaseCase):
    """Solo para asegurar que la fecha de hoy que usa la prueba es la que se usa en las cuentas (un viernes)."""

    def test_el_dia_de_las_pruebas(self):
        self.assertEqual(HOY.weekday(), 4)
