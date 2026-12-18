"""«Cotizaciones de la Zona» en los resultados (pedido de la dueña, 2026-12-18): las que armó la Zona cuentan, las de
la tienda no; pagadas, abiertas, vencidas o canceladas y confirmadas sin pagar se separan bien; cada una es de quien
la armó (o de la persona del caso si la armó un agente); la persona solo ve las suyas y el periodo respeta sus
bordes."""
import json

from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia
from .test_cierre_comun import CierreCase


def fechar(orden, cuando):
    """Pone la fecha de creación (UTC): Odoo la toma del reloj de la base, que la prueba no congela."""
    orden.env.cr.execute('UPDATE sale_order SET create_date = %s WHERE id = %s', [cuando, orden.id])
    orden.invalidate_recordset(['create_date'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCotizacionesDeLaZona(MedicionCase):
    """Pamela arma cuatro en diciembre ($100 abierta, $200 pagada, $50 vencida y $70 cancelada); un agente arma una de
    $300 para un cliente de Pilar, que se confirma sin pagarse; Pamela tiene otra de octubre ($400) y una vendedora una
    de la tienda ($1,000): esas dos no cuentan."""

    def cotizacion(self, nombre, precio, creo, persona=None, cuando=AHORA, **extra):
        partner = self.Partner.create({'name': nombre})
        orden = self.env['sale.order'].with_user(creo).sudo().create({
            'partner_id': partner.id, 'user_id': (persona or creo).id, 'origin': 'Zona de Ataque',
            'dcasa_za_armada': True, **extra,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': precio})]})
        fechar(orden, cuando)
        return orden

    def setUp(self):
        super().setUp()
        self.abierta = self.cotizacion('Abierta', 100.0, self.persona, validity_date=dia(10))
        self.pagada = self.cotizacion('Pagada', 200.0, self.persona)
        self.pagada.action_confirm()
        self.factura(self.pagada.partner_id, 200.0, cobro=dia(1), orden=self.pagada, escribio=False)
        self.vencida = self.cotizacion('Vencida', 50.0, self.persona, validity_date=dia(-6))
        self.cancelada = self.cotizacion('Cancelada', 70.0, self.persona)
        self.cancelada.sudo().write({'state': 'cancel'})
        self.del_agente = self.cotizacion('Del agente', 300.0, self.agente, persona=self.persona2)
        self.del_agente.action_confirm()
        self.cotizacion('De octubre', 400.0, self.persona, cuando='2026-10-20 15:00:00')
        tienda = self.pedido(self.Partner.create({'name': 'De la tienda'}), 1000.0)
        fechar(tienda, AHORA)

    def bloque(self, desde='2026-12-01', hasta='2026-12-31'):
        return self.Caso.with_user(self.gerente).za_resultados(desde, hasta)['cotizaciones_zona']

    def test_cuenta_las_de_la_zona_y_no_las_de_la_tienda(self):
        bloque = self.bloque()
        self.assertEqual(bloque['cotizaciones'], {'cuantas': 5, 'monto': 720.0},
                         'ni la de la tienda ($1,000) ni la de octubre ($400)')

    def test_separa_pagadas_abiertas_vencidas_y_confirmadas(self):
        bloque = self.bloque()
        self.assertEqual(bloque['pagadas'], {'cuantas': 1, 'monto': 200.0, 'pct': 20.0, 'pct_monto': 27.8})
        self.assertEqual(bloque['abiertas'], {'cuantas': 1, 'monto': 100.0})
        self.assertEqual(bloque['vencidas'], {'cuantas': 2, 'monto': 120.0}, 'la vencida y la cancelada')
        self.assertEqual(bloque['confirmadas_sin_pagar'], {'cuantas': 1, 'monto': 300.0})

    def test_un_abono_no_la_hace_pagada(self):
        self.factura(self.del_agente.partner_id, 300.0, cobro=dia(1), orden=self.del_agente, monto=50.0,
                     escribio=False)
        bloque = self.bloque()
        self.assertEqual(bloque['pagadas']['cuantas'], 1)
        self.assertEqual(bloque['confirmadas_sin_pagar']['cuantas'], 1)

    def test_el_desglose_por_persona(self):
        filas = {f['usuario']['nombre']: f for f in self.bloque()['por_persona']}
        self.assertEqual(list(filas), ['Pamela Zona', 'Pilar Zona'], 'primero la de más dinero cotizado')
        pamela, pilar = filas['Pamela Zona'], filas['Pilar Zona']
        self.assertEqual((pamela['cotizaciones']['cuantas'], pamela['cotizaciones']['monto']), (4, 420.0))
        self.assertEqual((pamela['pagadas']['cuantas'], pamela['pagadas']['pct']), (1, 25.0))
        self.assertEqual((pamela['abiertas']['cuantas'], pamela['vencidas']['cuantas'],
                          pamela['confirmadas_sin_pagar']['cuantas']), (1, 2, 0))
        self.assertEqual((pilar['cotizaciones']['cuantas'], pilar['pagadas']['pct'],
                          pilar['confirmadas_sin_pagar']['monto']), (1, 0.0, 300.0),
                         'la que armó el agente es de la persona del caso')

    def test_cuenta_para_la_persona_que_la_armo_aunque_el_cliente_sea_de_otra(self):
        self.cotizacion('De Pamela, la armó Pilar', 80.0, self.persona2, persona=self.persona)
        filas = {f['usuario']['nombre']: f for f in self.bloque()['por_persona']}
        self.assertEqual(filas['Pilar Zona']['cotizaciones'], {'cuantas': 2, 'monto': 380.0})
        self.assertEqual(filas['Pamela Zona']['cotizaciones']['cuantas'], 4)

    def test_los_bordes_del_periodo(self):
        # Panamá es UTC-5: el 1 de diciembre empieza a las 05:00 UTC y el 9 termina a las 04:59:59 UTC del 10.
        for cuando in ('2026-12-01 04:59:59', '2026-12-01 05:00:00', '2026-12-10 04:59:59', '2026-12-10 05:00:00'):
            self.cotizacion(f'Borde {cuando}', 10.0, self.persona2, cuando=cuando)
        self.assertEqual(self.bloque('2026-12-01', '2026-12-09')['cotizaciones'], {'cuantas': 7, 'monto': 740.0},
                         'entran las dos de adentro; las de las 04:59:59 del 1 y las 05:00 del 10 se quedan fuera')
        self.assertEqual(self.bloque('2026-12-08', '2026-12-09')['cotizaciones'], {'cuantas': 1, 'monto': 10.0})

    def test_un_periodo_sin_cotizaciones_da_cero(self):
        bloque = self.bloque('2026-11-01', '2026-11-05')
        self.assertEqual(bloque['cotizaciones'], {'cuantas': 0, 'monto': 0.0})
        self.assertEqual((bloque['pagadas']['cuantas'], bloque['pagadas']['monto']), (0, 0.0))
        self.assertIsNone(bloque['pagadas']['pct'], 'sin cotizaciones no hay porcentaje (nada de «0 %» que engañe)')
        self.assertEqual(bloque['por_persona'], [])

    def test_la_persona_ve_solo_las_suyas(self):
        pamela = self.Caso.with_user(self.persona).za_mis_resultados(30)['cotizaciones_zona']
        self.assertEqual(pamela['cotizaciones'], {'cuantas': 4, 'monto': 420.0}, 'la de octubre queda fuera de 30 días')
        self.assertEqual((pamela['pagadas']['cuantas'], pamela['abiertas']['cuantas'], pamela['vencidas']['cuantas']),
                         (1, 1, 2))
        self.assertNotIn('por_persona', pamela, 'nada de las demás personas')
        pilar = self.Caso.with_user(self.persona2).za_mis_resultados(30)['cotizaciones_zona']
        self.assertEqual(pilar['cotizaciones'], {'cuantas': 1, 'monto': 300.0})
        self.assertEqual(pilar['confirmadas_sin_pagar']['cuantas'], 1)
        con_octubre = self.Caso.with_user(self.persona).za_mis_resultados(90)['cotizaciones_zona']
        self.assertEqual(con_octubre['cotizaciones'], {'cuantas': 5, 'monto': 820.0})

    def test_gerencia_sin_ser_persona_ve_las_de_toda_la_zona_y_el_agente_no_ve(self):
        propias = self.Caso.with_user(self.gerente).za_mis_resultados(30)['cotizaciones_zona']
        self.assertEqual(propias['cotizaciones'], {'cuantas': 5, 'monto': 720.0}, 'las de Pamela y Pilar (18 dic)')
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.agente).za_mis_resultados(30)
        for usuario in (self.persona, self.agente, self.vendedora):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_resultados('2026-12-01', '2026-12-31')

    def test_todo_es_json(self):
        json.dumps(self.bloque())


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCotizarSeAcumula(CierreCase):

    def test_la_que_arma_la_persona_con_cotizar_se_le_suma(self):
        _partner, _conv, _lead, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas((self.cama, 2)))
        orden = self.env['sale.order'].browse(datos['id'])
        self.assertEqual((orden.create_uid, orden.user_id, orden.dcasa_origen), (self.persona, self.persona, 'zona'))
        fechar(orden, AHORA)
        bloque = self.Caso.with_user(self.gerente).za_resultados()['cotizaciones_zona']
        self.assertEqual(bloque['cotizaciones'], {'cuantas': 1, 'monto': orden.amount_untaxed})
        self.assertEqual(bloque['abiertas']['cuantas'], 1)
        self.assertEqual([f['usuario']['id'] for f in bloque['por_persona']], [self.persona.id])
        mias = self.za.za_mis_resultados(7)['cotizaciones_zona']
        self.assertEqual(mias['cotizaciones']['cuantas'], 1)
