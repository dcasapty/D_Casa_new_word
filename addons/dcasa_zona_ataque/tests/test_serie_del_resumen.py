"""La Zona de Ataque en el «Día por día» del Resumen de Juan (2026-12-11): ``Facturado por la Zona`` por día, solo para
Gerencia, con la MISMA cuenta de ``za_resultados`` (lo cobrado de lo que la Zona atribuye, sin ITBMS y con las
devoluciones restadas, el día en que se terminó de pagar)."""
from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSerieDeLaZona(MedicionCase):
    """A (tienda, $100, cobrada el día 2) y B (chat, $200, cobrada el día 3): las dos ventas de la Zona de diciembre."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dcasa.za.ajustes'].obtener().sudo().inicio_en = '2026-12-07 14:00:00'

    def setUp(self):
        super().setUp()
        self.a, _c, _l, self.caso_a = self.caso_nuevo('Cliente A', '61300001', persona=self.persona)
        self.b, _c, _l, self.caso_b = self.caso_nuevo('Cliente B', '61300002', persona=self.persona,
                                                      motivo='cotizacion')
        for caso in (self.caso_a, self.caso_b):
            self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(self.a, 100.0, cobro=dia(2), vendedora=self.vendedora2)
        orden = self.pedido(self.b, 200.0)
        orden.sudo().write({'dcasa_za_caso_id': self.caso_b.id})
        self.factura(self.b, 200.0, cobro=dia(3), orden=orden)

    def serie(self, usuario=None, periodo='rango', desde='2026-12-01', hasta='2026-12-14', **kw):
        """La serie vista una semana después del pase: el Resumen nunca pasa de hoy, y los cobros de la prueba caen en
        los días 2 y 3 después del pase."""
        panel = self.env['dcasa.juan.panel'].with_user(usuario or self.gerente)
        with freeze_time('2026-12-14 15:00:00'):
            return panel.serie_por_dia(periodo, desde, hasta, **kw)

    def test_gerencia_ve_lo_facturado_por_la_zona_cada_dia(self):
        serie = self.serie()
        self.assertTrue(serie['zona_visible'])
        por_dia = {f['fecha']: f['facturado_zona'] for f in serie['filas']}
        self.assertEqual((por_dia[str(dia(2))], por_dia[str(dia(3))], por_dia[str(dia(4))]), (100.0, 200.0, 0.0))
        self.assertEqual(len(serie['filas']), 14, 'los días sin ventas de la Zona salen en cero')
        self.assertEqual(serie['totales']['facturado_zona'], 300.0)
        self.assertIn('facturado_zona', [m['clave'] for m in serie['metricas']])

    def test_es_la_misma_cuenta_que_la_pantalla_de_resultados(self):
        resultados = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-14')
        self.assertEqual(self.serie()['totales']['facturado_zona'], resultados['estrellas']['vendido']['monto'])
        # Un día suelto: lo mismo que pedirle a los resultados ese solo día.
        for n in (2, 3):
            fila = self.serie(desde=str(dia(n)), hasta=str(dia(n)))['filas'][0]
            self.assertEqual(fila['facturado_zona'],
                             self.Caso.with_user(self.gerente).za_resultados(
                                 str(dia(n)), str(dia(n)))['estrellas']['vendido']['monto'])

    def test_una_devolucion_resta_el_dia_en_que_se_cobro_la_venta(self):
        self.nota_de_credito(self.caso_a.sudo().atribucion_ids.move_id, fecha=dia(5))   # A devuelve todo
        por_dia = {f['fecha']: f['facturado_zona'] for f in self.serie()['filas']}
        self.assertEqual((por_dia[str(dia(2))], por_dia[str(dia(3))]), (0.0, 200.0),
                         'las devoluciones se restan siempre, como en la pantalla de resultados')

    def test_la_serie_por_mes_suma_lo_mismo(self):
        serie = self.serie(periodo='rango', desde='2026-09-01', hasta='2026-12-14')
        self.assertEqual(serie['agrupado'], 'mes')
        por_mes = {f['fecha']: f['facturado_zona'] for f in serie['filas']}
        self.assertEqual((por_mes['2026-12-01'], por_mes['2026-11-01']), (300.0, 0.0))
        self.assertEqual(serie['totales']['facturado_zona'], 300.0)

    def test_el_equipo_de_ventas_no_ve_lo_de_la_zona(self):
        """La Zona se mide en su pantalla de Gerencia: el Resumen que ven las vendedoras no se la abre."""
        for usuario in (self.vendedora, self.vendedora2):
            with self.subTest(usuario=usuario.login):
                serie = self.serie(usuario)
                self.assertFalse(serie['zona_visible'])
                self.assertNotIn('facturado_zona', [m['clave'] for m in serie['metricas']])
                self.assertTrue(all(f['facturado_zona'] is None for f in serie['filas']))
                self.assertIsNone(serie['totales']['facturado_zona'])
                self.assertNotIn('300', str(serie['totales']))

    def test_administradores_si_la_ven_y_la_zona_misma_no(self):
        admin_de_ventas = new_test_user(
            self.env, login='za_admin_ventas', name='Admin de ventas',
            groups='base.group_user,base.group_system,sales_team.group_sale_salesman')
        self.assertTrue(self.serie(admin_de_ventas)['zona_visible'])
        # La persona y el agente de la Zona no son equipo de ventas: o no entran, o no ven la Zona entera.
        for usuario in (self.persona, self.agente):
            with self.subTest(usuario=usuario.login):
                try:
                    serie = self.serie(usuario)
                except AccessError:
                    continue
                self.assertFalse(serie['zona_visible'])
                self.assertIsNone(serie['totales']['facturado_zona'])

    def test_el_total_facturado_incluye_la_venta_de_la_zona_y_no_se_suma_dos_veces(self):
        """Una venta de la Zona también es una factura pagada de la tienda: está en «Total facturado» (una vez). Y una
        venta puede ser del asistente y de la Zona: por eso esas columnas no se suman entre sí."""
        total = self.serie()['totales']
        self.assertEqual(total['facturado_total'], 300.0)
        self.assertEqual(total['facturado_zona'], 300.0)
        self.assertEqual(total['facturado_total'], total['facturado_zona'],
                         'las dos ventas de la Zona son todas las ventas de la tienda en este escenario')
