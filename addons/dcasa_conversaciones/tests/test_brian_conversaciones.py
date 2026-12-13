"""Brian lee el Resumen, el Reparto y las cotizaciones que vencen solas (2026-11-06, «Brian al día»).

Las mismas cifras de las pantallas de Juan, como quien pregunta: la vendedora ve lo suyo, Gerencia todo el equipo.
"""
from datetime import datetime, time, timedelta

from odoo.tests import tagged

from ..models.sale_origen import hoy_en_panama
from .test_cotizacion_automatica import CotizarCase


@tagged('post_install', '-at_install')
class TestBrianConversaciones(CotizarCase):

    def brian(self, usuario, nombre, argumentos=None):
        respuesta = self.env['brian.herramientas'].with_user(usuario).ejecutar(nombre, argumentos or {})
        self.assertTrue(respuesta.get('ok'), respuesta)
        return respuesta['datos']

    def test_las_tres_son_de_lectura_y_las_ve_la_vendedora(self):
        catalogo = {e['name']: e for e in self.env['brian.herramientas'].with_user(self.vendedora).catalogo()}
        for nombre in ('resumen_de_conversaciones', 'reparto_de_conversaciones', 'cotizaciones_que_vencen'):
            self.assertIn(nombre, catalogo)
            self.assertEqual(catalogo[nombre]['nivel'], 'lectura')
        interno = {e['name'] for e in self.env['brian.herramientas'].with_user(self.interno).catalogo()}
        self.assertNotIn('resumen_de_conversaciones', interno, 'quien no es de ventas no ve las pantallas de Juan')
        # Revisión adversarial (2026-11-06): los nombres de los clientes los escribieron ellos.
        self.assertTrue(self.env['brian.herramientas']._todas()['cotizaciones_que_vencen']['texto_externo'])

    def test_el_resumen_es_el_de_la_pantalla(self):
        self.conversacion('Hola, ¿tienen camas queen?', ts=hoy_en_panama_utc())
        datos = self.brian(self.vendedora, 'resumen_de_conversaciones', {'periodo': '7_dias'})
        pantalla = self.env['dcasa.juan.panel'].with_user(self.vendedora).resumen('7_dias')
        self.assertEqual(datos['conversaciones'], pantalla['conversaciones'])
        self.assertEqual(datos['clientes_que_escribieron'], pantalla['clientes_unicos'])
        self.assertEqual(datos['periodo'], 'Últimos 7 días')
        self.assertIn('Hoy', datos['tasa_de_cierre_por_periodo'])
        self.assertIn('no causalidad', datos['como_se_cuenta'])
        respuesta = self.env['brian.herramientas'].with_user(self.vendedora).ejecutar(
            'resumen_de_conversaciones', {'periodo': 'semana'})
        self.assertFalse(respuesta['ok'])
        self.assertIn('Periodo desconocido', respuesta['error'])

    def test_el_resumen_acepta_ayer_este_mes_y_un_desde_hasta(self):
        """2026-12-11: Brian ya no mira solo una ventana fija: también ayer, este mes, el mes pasado y cualquier
        «desde / hasta» de hasta 366 días, con las mismas cifras de la pantalla."""
        hoy = hoy_en_panama()
        self.conversacion('Hola, ¿tienen camas queen?', ts=hoy_en_panama_utc())
        self.conversacion('Hola, ayer escribí', id_externo='50760000009', ts=hoy_en_panama_utc() - timedelta(days=1))
        panel = self.env['dcasa.juan.panel'].with_user(self.vendedora)
        ayer, dd_mm_aaaa = hoy - timedelta(days=1), '%d/%m/%Y'
        for periodo in ('ayer', 'este_mes', 'mes_pasado'):
            with self.subTest(periodo=periodo):
                datos = self.brian(self.vendedora, 'resumen_de_conversaciones', {'periodo': periodo})
                pantalla = panel.resumen(periodo)
                self.assertEqual(datos['periodo'], pantalla['periodo_nombre'])
                self.assertEqual(datos['clientes_que_escribieron'], pantalla['clientes_unicos'])
                self.assertEqual(datos['mensajes']['de_clientes'], pantalla['mensajes']['entrantes'])
        datos = self.brian(self.vendedora, 'resumen_de_conversaciones',
                           {'desde': ayer.strftime(dd_mm_aaaa), 'hasta': hoy.strftime(dd_mm_aaaa)})
        pantalla = panel.resumen('rango', ayer.isoformat(), hoy.isoformat())
        self.assertEqual(datos['clientes_que_escribieron'], pantalla['clientes_unicos'])
        self.assertEqual(datos['clientes_que_escribieron'], 2)
        self.assertEqual(datos['periodo'], pantalla['periodo_nombre'])
        # «desde/hasta» mandan sobre «periodo»; sin «hasta» llega hasta hoy; sin «desde» empieza hoy.
        mandan = self.brian(self.vendedora, 'resumen_de_conversaciones',
                            {'periodo': 'hoy', 'desde': ayer.strftime(dd_mm_aaaa)})
        self.assertEqual(mandan['clientes_que_escribieron'], 2)
        solo_hoy = self.brian(self.vendedora, 'resumen_de_conversaciones', {'hasta': hoy.strftime(dd_mm_aaaa)})
        self.assertEqual(solo_hoy['clientes_que_escribieron'], panel.resumen('hoy')['clientes_unicos'])
        self.assertEqual(set(datos['comparado_con_el_periodo_anterior']), {
            'periodo_anterior', 'mensajes', 'clientes_que_escribieron', 'resueltas_por_juan_sin_una_persona',
            'oportunidades_creadas', 'ventas_atribuidas'})
        self.assertEqual(datos['comparado_con_el_periodo_anterior']['mensajes'], 'sin datos antes')
        self.assertNotIn('por_dia', datos, 'solo se pide con «por_dia»')

    def test_el_resumen_dia_por_dia(self):
        hoy = hoy_en_panama()
        self.conversacion('Hola, ¿tienen camas queen?', ts=hoy_en_panama_utc())
        datos = self.brian(self.vendedora, 'resumen_de_conversaciones', {'periodo': '7_dias', 'por_dia': True})
        por_dia = datos['por_dia']
        self.assertEqual((por_dia['agrupado_por'], len(por_dia['filas'])), ('dia', 7))
        ultimo = por_dia['filas'][-1]
        self.assertIn(f'{hoy.day} de', ultimo['dia'])
        self.assertEqual((ultimo['mensajes_recibidos'], ultimo['clientes_unicos'], ultimo['total_facturado']),
                         (1, 1, '$0.00'))
        self.assertNotIn('facturado_por_la_zona', ultimo, 'la Zona solo la ve Gerencia')
        self.assertIn('no es la suma de los días', por_dia['nota'])
        meses = self.brian(self.vendedora, 'resumen_de_conversaciones', {'periodo': '12_meses', 'por_dia': True})
        # «12 meses» = los últimos 365 días: toca 13 meses del calendario, salvo cuando el primer día cae en el día 1
        # de un mes (el 31 de dic., por ejemplo, empieza el 1 de ene. del año anterior y toca solo 12). La cuenta sale
        # de la fecha de hoy, no de un 13 fijo: así la prueba no falla esos días del año.
        desde = hoy - timedelta(days=364)
        esperados = (hoy.year - desde.year) * 12 + hoy.month - desde.month + 1
        self.assertIn(esperados, (12, 13))
        self.assertEqual((meses['por_dia']['agrupado_por'], len(meses['por_dia']['filas'])), ('mes', esperados))

    def test_el_resumen_con_un_periodo_que_no_se_puede_mirar_lo_explica(self):
        for argumentos, texto in (({'desde': '01/01/2020'}, '366 días'),
                                  ({'desde': '09/10/2026', 'hasta': '01/10/2026'}, 'no puede ser después'),
                                  ({'desde': '01/01/2999'}, 'todavía no llega'),
                                  ({'desde': 'cualquier cosa'}, 'No entendí'),
                                  ({'periodo': 'semana'}, 'Periodo desconocido')):
            with self.subTest(argumentos=argumentos):
                respuesta = self.env['brian.herramientas'].with_user(self.vendedora).ejecutar(
                    'resumen_de_conversaciones', argumentos)
                self.assertFalse(respuesta['ok'])
                self.assertIn(texto, respuesta['error'])

    def test_el_resumen_de_brian_sigue_con_sus_cuatro_parametros_opcionales(self):
        catalogo = {e['name']: e for e in self.env['brian.herramientas'].with_user(self.vendedora).catalogo()}
        esquema = catalogo['resumen_de_conversaciones']['input_schema']
        self.assertEqual(sorted(esquema['properties']), ['desde', 'hasta', 'periodo', 'por_dia'])
        self.assertFalse(esquema.get('required'), 'todos son opcionales: sin nada, el resumen de hoy')
        self.assertEqual(self.brian(self.vendedora, 'resumen_de_conversaciones')['periodo'], 'Hoy')

    def test_el_reparto_la_vendedora_ve_lo_suyo_y_gerencia_el_equipo(self):
        suyo = self.brian(self.vendedora, 'reparto_de_conversaciones')
        self.assertEqual(suyo['tu']['nombre'], 'Vendedora Prueba')
        self.assertNotIn('equipo', suyo, 'los números de las demás los ve Gerencia')
        self.assertIn('alcance', suyo)
        self.ajustes.reparto_modo = 'parejo'
        equipo = self.brian(self.gerente, 'reparto_de_conversaciones')
        self.assertIn('Vendedora Prueba', [f['nombre'] for f in equipo['equipo']])
        self.assertIn('esperan_sin_duena', equipo)
        self.assertIn('Parejo', equipo['modo'])

    def test_el_reparto_apagado_lo_dice(self):
        self.ajustes.reparto_modo = 'manual'
        datos = self.brian(self.gerente, 'reparto_de_conversaciones')
        self.assertIn('apagado', datos['nota'])

    def test_cotizaciones_que_vencen_solo_las_que_se_cancelan_solas(self):
        self.ajustes.cotizacion_dias_abierta = 3   # de fábrica son 15 desde el 12 dic; la prueba mira una ventana de 3
        web = self.env['sale.order'].create({
            'partner_id': self.conv.partner_id.id, 'website_id': self.env['website'].search([], limit=1).id,
            'order_line': [(0, 0, {'product_id': self.cama.product_variant_id.id, 'product_uom_qty': 1})]})
        de_vendedora = self.env['sale.order'].create({
            'partner_id': self.conv.partner_id.id, 'validity_date': hoy_en_panama() + timedelta(days=1),
            'order_line': [(0, 0, {'product_id': self.cama.product_variant_id.id, 'product_uom_qty': 1})]})
        bloqueada = self.env['sale.order'].create({
            'partner_id': self.conv.partner_id.id, 'website_id': self.env['website'].search([], limit=1).id,
            'order_line': [(0, 0, {'product_id': self.cama.product_variant_id.id, 'product_uom_qty': 1})]})
        bloqueada.locked = True
        datos = self.brian(self.gerente, 'cotizaciones_que_vencen', {'dias': 5})
        numeros = [c['numero'] for c in datos['cotizaciones']]
        self.assertIn(web.name, numeros)
        self.assertNotIn(de_vendedora.name, numeros, 'las de las vendedoras no vencen solas')
        self.assertNotIn(bloqueada.name, numeros, 'el cron no cancela una bloqueada')
        fila = next(c for c in datos['cotizaciones'] if c['numero'] == web.name)
        self.assertEqual(fila['origen'], 'Web')
        self.assertEqual(fila['valida_hasta'], (hoy_en_panama() + timedelta(days=3)).strftime('%d/%m/%Y'))
        self.assertEqual(datos['dias_que_queda_abierta'], 3)
        # Con 1 día de margen, la de 3 días todavía no sale.
        self.assertNotIn(web.name, [c['numero'] for c in self.brian(self.gerente, 'cotizaciones_que_vencen',
                                                                      {'dias': 1})['cotizaciones']])
        self.ajustes.cotizacion_dias_abierta = 0
        self.assertIn('apagado', self.brian(self.gerente, 'cotizaciones_que_vencen')['dias_que_queda_abierta'])

    def test_cotizaciones_que_vencen_rechaza_dias_fuera_de_rango(self):
        respuesta = self.env['brian.herramientas'].with_user(self.vendedora).ejecutar(
            'cotizaciones_que_vencen', {'dias': 90})
        self.assertFalse(respuesta['ok'])
        self.assertIn('0 a 30', respuesta['error'])


def hoy_en_panama_utc():
    """Un momento de hoy (UTC) que cae dentro de «hoy» en Panamá (17:00 UTC = 12:00 de Panamá)."""
    return datetime.combine(hoy_en_panama(), time(17, 0))
