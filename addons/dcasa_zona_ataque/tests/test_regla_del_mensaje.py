"""La regla del dueño del 2026-12-12: una venta es de la Zona SOLO si la Zona le escribió al cliente ANTES del pago.

Pasó así en producción (pantalla Resultados, 30 días): le pasaron 2,033 clientes, la Zona escribió a 52, «compraron» 4
($566.95, las 4 en tienda) y ninguna de esas 4 estaba entre los 52: cayeron a la zona roja y compraron solos. La
regla de
antes (30 días desde el pase) se las atribuía: «es inflar ventas que no se hicieron». Aquí se prueba:

* sin mensaje antes del pago no hay venta (ni dólares, ni «compró», ni comisión, ni Telegram) y la compra queda como un
  número INFORMATIVO aparte;
* con mensaje antes del pago sí; con mensaje DESPUÉS del pago (otro día, o el mismo día pero después de registrarse el
  cobro) no;
* quién cobra: la persona cuyo mensaje cuenta (si fue un agente o Juan, la persona del caso);
* ponerse al día: lo que ya estaba atribuido sin mensaje deja de contar, con asientos contrarios, sin borrar el libro
y sin
  mandar Telegram, y es idempotente;
* la web nunca paga comisión a la Zona.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia


def ventas_de(caso):
    return caso.sudo().atribucion_ids.filtered(lambda v: v.estado == 'activa')


def sin_mensaje_de(caso):
    return caso.sudo().atribucion_ids.filtered(lambda v: v.estado == 'sin_mensaje')


class ReglaCase(MedicionCase):

    def setUp(self):
        super().setUp()
        # Los avisos a Gerencia se cuentan sin mandar nada.
        parche = patch.object(type(self.env['dcasa.za.ajustes']), '_avisar_a_gerencia', return_value=0)
        self.avisos = parche.start()
        self.addCleanup(parche.stop)

    def textos_avisados(self):
        return [llamada.args[0] for llamada in self.avisos.call_args_list]

    def como_antes(self, venta):
        """Deja la venta como la dejaba la regla vieja (hasta el 2026-12-11): activa, sin marcar con la regla del
        mensaje
        y con la comisión por calcular, igual que las 4 de producción."""
        venta.sudo().write({'estado': 'activa', 'regla_mensaje': False, 'comision_estado': 'pendiente',
                            'anulada_en': False, 'anulada_motivo': False, 'persona_id': venta.caso_id.persona_id.id,
                            'ultimo_mensaje_en': False, 'ancla_el': dia(0), 'ventana_hasta': dia(30)})
        return venta


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSinMensajeNoHayVenta(ReglaCase):

    def test_un_cliente_en_zona_roja_que_compra_solo_no_es_venta_de_la_zona(self):
        self.cifras(comision=5.0, tienda=3.0, bono=1.0)
        partner, _c, _l, caso = self.caso_nuevo('Roja Sola', '61800001')   # cayó a la zona roja y nadie le escribió
        notas = self.Evento.search_count([('caso_id', '=', caso.id), ('tipo', '=', 'nota')])
        self.factura(partner, 100.0, cobro=dia(2), vendedora=self.vendedora2, escribio=False)
        self.assertFalse(ventas_de(caso), 'sin mensaje antes del pago no hay venta de la Zona')
        # Ni dinero, ni «compró», ni comisión, ni dato en la orden, ni aviso de Telegram.
        self.assertFalse(self.Libro.search([('caso_id', '=', caso.id)]))
        self.assertEqual(self.Ruta.search_count([('caso_id', '=', caso.id), ('hito', '=', 'compro')]), 0)
        self.assertEqual(self.Evento.search_count([('caso_id', '=', caso.id), ('tipo', '=', 'nota')]), notas,
                         'ni una nota de «venta pagada» en el libro del caso')
        self.Atribucion._cron_medicion()
        self.assertFalse([t for t in self.textos_avisados() if 'Venta de la Zona' in t])
        resultado = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31')
        self.assertEqual(resultado['estrellas']['vendido']['monto'], 0.0)
        self.assertEqual(resultado['estrellas']['tasa_cierre']['compraron'], 0)
        self.assertEqual(resultado['estrellas']['recuperado']['monto'], 0.0)
        pasos = {p['clave']: p['cuantos'] for p in resultado['embudo']['pasos']}
        self.assertEqual((pasos['llegaron'], pasos['compro']), (1, 0))

    def test_queda_como_numero_informativo_aparte(self):
        partner, _c, _l, caso = self.caso_nuevo('Roja Informa', '61800002')
        factura = self.factura(partner, 100.0, cobro=dia(2), escribio=False)
        fila = sin_mensaje_de(caso)
        self.assertEqual((len(fila), fila.estado, fila.comision_estado, fila.neto_centavos, fila.neto_final_centavos),
                         (1, 'sin_mensaje', 'sin-mensaje', 10000, 0), 'vale cero en toda suma de dinero')
        self.assertEqual((fila.move_id, fila.persona_id, fila.pagada_el), (factura, self.env['res.users'], dia(2)))
        self.assertFalse(fila.ultimo_mensaje_en)
        resultado = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31')
        informativo = resultado['compraron_sin_mensaje']
        self.assertEqual((informativo['clientes'], informativo['ventas'], informativo['monto']), (1, 1, 100.0))
        self.assertIn('no cuentan como ventas de la zona', informativo['texto'].lower())

    def test_el_numero_informativo_no_suma_a_nada_y_resta_las_devoluciones(self):
        self.cifras(tienda=3.0)
        otro, _c, _l, caso_otro = self.caso_nuevo('Con Mensaje', '61800003')
        self.factura(otro, 200.0, cobro=dia(1))   # esta SÍ es de la Zona
        solo, _c2, _l2, _caso_solo = self.caso_nuevo('Compra Solo', '61800004')
        factura = self.factura(solo, 100.0, cobro=dia(1), escribio=False)
        self.nota_de_credito(factura, precio=30.0, fecha=dia(2))
        self.Atribucion._cron_medicion()   # el mantenimiento pone al día lo devuelto
        resultado = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31')
        informativo = resultado['compraron_sin_mensaje']
        self.assertEqual((informativo['clientes'], informativo['monto']), (1, 70.0), 'lo devuelto se resta')
        self.assertEqual(resultado['estrellas']['vendido']['monto'], 200.0, 'no suma a Dólares vendidos')
        self.assertEqual(resultado['estrellas']['tasa_cierre']['compraron'], 1, 'ni a «Compró»')
        self.assertEqual(resultado['ventas']['total'], 1)
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 600, 'ni a la comisión: $200')

    def test_solo_gerencia_ve_el_numero_informativo(self):
        partner, _c, _l, _caso = self.caso_nuevo('Roja Secreta', '61800005')
        self.factura(partner, 100.0, cobro=dia(2), escribio=False)
        self.assertNotIn('compraron_sin_mensaje', self.Caso.with_user(self.persona).za_mis_resultados())

    def test_con_un_mensaje_de_la_zona_antes_del_pago_si_es_venta(self):
        partner, _c, _l, caso = self.caso_nuevo('Con Mensaje', '61800006')
        self.la_zona_le_escribio(caso, momento='2026-12-07 15:00:00')   # a la hora en que cayó a la zona roja
        self.factura(partner, 100.0, cobro=dia(0), escribio=False)
        venta = ventas_de(caso)
        self.assertEqual((len(venta), venta.persona_id, venta.ultimo_mensaje_en, venta.ancla_el),
                         (1, self.persona, fields.Datetime.to_datetime('2026-12-07 15:00:00'), dia(0)))
        self.assertFalse(sin_mensaje_de(caso))

    def test_un_mensaje_de_otro_dia_despues_del_pago_no_cuenta(self):
        partner, _c, _l, caso = self.caso_nuevo('Mensaje Tarde', '61800007')
        self.factura(partner, 100.0, cobro=dia(2), escribio=False)
        self.la_zona_le_escribio(caso, momento='2026-12-10 15:00:00')   # un día DESPUÉS de pagar
        self.Atribucion._cron_medicion()
        self.assertFalse(ventas_de(caso))
        self.assertEqual(len(sin_mensaje_de(caso)), 1)

    def test_un_mensaje_del_mismo_dia_pero_despues_de_registrarse_el_cobro_no_cuenta(self):
        """Pagó en la tienda a las 12:00 y la Zona le escribió a las 18:00 («gracias por tu compra»): el
        mantenimiento que llega tarde no se la atribuye."""
        partner, _c, _l, caso = self.caso_nuevo('Gracias Tarde', '61800008')
        with patch.object(type(self.Atribucion), '_atribuir_factura', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque', 'ERROR'):
            self.factura(partner, 100.0, cobro=dia(0), escribio=False)
        self.la_zona_le_escribio(caso, momento='2026-12-07 23:00:00')   # 6:00 p. m. en Panamá, el mismo día
        cobro = fields.Datetime.to_datetime('2026-12-07 17:00:00')   # el cobro quedó registrado a las 12:00 p. m.
        with freeze_time('2026-12-08 01:00:00'), \
                patch.object(type(self.Atribucion), '_momento_del_cobro', return_value=cobro):
            self.assertEqual(self.Atribucion._cron_medicion()['atribuidas'], 0)
        self.assertFalse(ventas_de(caso))
        self.assertEqual(len(sin_mensaje_de(caso)), 1)

    def test_un_mensaje_del_mismo_dia_antes_del_cobro_si_cuenta_aunque_el_mantenimiento_llegue_tarde(self):
        partner, _c, _l, caso = self.caso_nuevo('Antes Del Cobro', '61800009')
        self.la_zona_le_escribio(caso, momento='2026-12-07 16:00:00')   # 11:00 a. m. en Panamá
        with patch.object(type(self.Atribucion), '_atribuir_factura', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque', 'ERROR'):
            self.factura(partner, 100.0, cobro=dia(0), escribio=False)
        cobro = fields.Datetime.to_datetime('2026-12-07 17:00:00')   # cobrado a las 12:00 p. m.
        with freeze_time('2026-12-08 01:00:00'), \
                patch.object(type(self.Atribucion), '_momento_del_cobro', return_value=cobro):
            self.assertEqual(self.Atribucion._cron_medicion()['atribuidas'], 1)
        self.assertEqual(len(ventas_de(caso)), 1)

    def test_lo_que_escribe_una_vendedora_no_es_un_mensaje_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo('Solo Vendedora', '61800010')
        self.la_zona_le_escribio(caso, usuario=self.vendedora)   # la factura / la entrega, no la Zona
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        self.assertFalse(ventas_de(caso))
        self.assertEqual(len(sin_mensaje_de(caso)), 1)

    def test_una_venta_que_la_zona_cerro_sin_haberle_escrito_tampoco_cuenta(self):
        """«Cerrar» ya no basta: el cierre sin mensaje deja de ser ancla (decisión del dueño, 2026-12-12)."""
        partner, _c, _l, caso = self.caso_nuevo('Cierre Mudo', '61800011')
        orden = self.pedido(partner, 100.0)
        orden.sudo().write({'dcasa_za_caso_id': caso.id})
        self.factura(partner, 100.0, cobro=dia(1), orden=orden, escribio=False)
        self.assertFalse(ventas_de(caso))
        self.assertEqual(sin_mensaje_de(caso).via, 'cierre')

    def test_un_pago_de_mas_de_30_dias_despues_del_ultimo_mensaje_no_es_venta_ni_informativo(self):
        partner, _c, _l, caso = self.caso_nuevo('Muy Tarde', '61800012')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(partner, 100.0, cobro=dia(45), escribio=False)
        self.assertFalse(ventas_de(caso))
        self.assertFalse(sin_mensaje_de(caso), 'a este cliente sí le escribieron: no es «sin mensaje»')

    def test_lo_pagado_antes_de_caer_a_la_zona_no_es_nada(self):
        partner, _c, _l, caso = self.caso_nuevo('Pago Previo', '61800013')
        self.factura(partner, 100.0, cobro=dia(-1), escribio=False)
        self.assertFalse(caso.sudo().atribucion_ids)

    def test_pagar_dos_veces_la_misma_factura_no_duplica_la_fila_informativa(self):
        partner, _c, _l, caso = self.caso_nuevo('Una Sola Fila', '61800014')
        factura = self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        self.Atribucion._atribuir_factura(factura)
        self.Atribucion._atribuir_factura(factura, en_vivo=False)
        self.Atribucion._cron_medicion()
        self.assertEqual(len(sin_mensaje_de(caso)), 1)

    def test_si_la_factura_deja_de_estar_pagada_la_fila_informativa_se_cierra(self):
        partner, _c, _l, caso = self.caso_nuevo('Se Revierte', '61800015')
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        fila = sin_mensaje_de(caso)
        with patch.object(type(self.Atribucion), '_factura_pagada', return_value=False):
            self.assertEqual(self.Atribucion._revisar_pagos(), 1)
        self.assertEqual(fila.estado, 'anulada')
        informativo = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31')
        self.assertEqual(informativo['compraron_sin_mensaje']['clientes'], 0)

    def test_la_web_sin_mensaje_tampoco_se_atribuye_y_la_web_con_mensaje_es_solo_un_dato(self):
        self.cifras(comision=5.0, tienda=3.0, bono=1.0)
        sin, _c, _l, caso_sin = self.caso_nuevo('Web Sin Mensaje', '61800016')
        orden = self.pedido(sin, 100.0)
        orden._dcasa_escribir_marca(dcasa_nacio_en_web=True)
        self.factura(sin, 100.0, cobro=dia(1), orden=orden, escribio=False)
        self.assertFalse(ventas_de(caso_sin))
        con, _c2, _l2, caso_con = self.caso_nuevo('Web Con Mensaje', '61800017')
        orden2 = self.pedido(con, 100.0)
        orden2._dcasa_escribir_marca(dcasa_nacio_en_web=True)
        self.factura(con, 100.0, cobro=dia(1), orden=orden2)
        venta = ventas_de(caso_con)
        self.assertEqual((venta.canal_de_compra, venta.comision_estado), ('web', 'web'))
        self.assertFalse(self.Libro.search([('atribucion_id', '=', venta.id)]), 'la web no paga comisión a la Zona')
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 0)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestQuienCobra(ReglaCase):
    """«A todo aquel que la Zona le escribió y que cayó en tienda es porcentaje para esa persona»."""

    def test_cobra_la_persona_cuyo_mensaje_cuenta_aunque_el_caso_sea_de_otra(self):
        self.cifras(tienda=5.0)
        partner, _c, _l, caso = self.caso_nuevo('De Pamela', '61810001', persona=self.persona)
        self.la_zona_le_escribio(caso, momento='2026-12-07 15:00:00', usuario=self.persona)
        self.la_zona_le_escribio(caso, momento='2026-12-07 16:00:00', usuario=self.persona2)   # el último
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        self.assertEqual(ventas_de(caso).persona_id, self.persona2)
        self.assertEqual(self.Libro._saldos(self.persona2)[self.persona2.id]['pendiente'], 500)
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 0)

    def test_si_el_ultimo_mensaje_lo_escribio_un_agente_cobra_la_persona_del_caso(self):
        self.cifras(tienda=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Del Agente', '61810002', persona=self.persona)
        self.la_zona_le_escribio(caso, momento='2026-12-07 15:00:00', usuario=self.persona2)
        self.la_zona_le_escribio(caso, momento='2026-12-07 16:00:00', usuario=self.agente)
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        self.assertEqual(ventas_de(caso).persona_id, self.persona, 'la del caso, no la del último mensaje de la IA')

    def test_si_lo_escribio_juan_en_modo_zona_cobra_la_persona_del_caso(self):
        self.cifras(tienda=5.0)
        partner, _c, _l, caso = self.caso_nuevo('De Juan', '61810003', persona=self.persona2)
        self.la_zona_le_escribio(caso, momento='2026-12-07 15:00:00', autor='bot')
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        self.assertEqual(ventas_de(caso).persona_id, self.persona2)
        self.assertEqual(self.Libro._saldos(self.persona2)[self.persona2.id]['pendiente'], 500)

    def test_si_el_caso_ya_no_tiene_persona_y_escribio_un_agente_queda_sin_persona(self):
        self.cifras(tienda=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Sin Persona', '61810004')
        caso.sudo().write({'persona_id': False})
        self.la_zona_le_escribio(caso, momento='2026-12-07 15:00:00', usuario=self.agente)
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        venta = ventas_de(caso)
        self.assertEqual((len(venta), venta.comision_estado), (1, 'sin-persona'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPonerseAlDia(ReglaCase):
    """Lo que ya estaba atribuido con la regla vieja (en producción, 4 ventas por $566.95, las 4 en tienda y ninguna de
    los 52 a quienes se les escribió) deja de contar al reevaluar, sin borrar el libro."""

    PRECIOS = (100.0, 150.5, 200.45, 116.0)   # suman $566.95

    def las_cuatro_de_produccion(self):
        ventas = []
        for n, precio in enumerate(self.PRECIOS):
            partner, _c, _l, caso = self.caso_nuevo(f'Compro Solo {n}', f'6182000{n}')
            self.factura(partner, precio, cobro=dia(1), vendedora=self.vendedora2, escribio=False)
            ventas.append(self.como_antes(sin_mensaje_de(caso)))
        return ventas

    def test_las_cuatro_de_produccion_dejan_de_contar_y_solo_informan(self):
        # Hay 5 clientes a quienes la Zona sí les escribió (en producción, 52) y ninguno compró.
        for n in range(5):
            _p, _c, _l, caso = self.caso_nuevo(f'Contactado {n}', f'6183000{n}')
            self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        ventas = self.las_cuatro_de_produccion()
        gerencia = self.Caso.with_user(self.gerente)
        antes = gerencia.za_resultados('2026-12-01', '2026-12-31')
        self.assertEqual((antes['estrellas']['vendido']['monto'], antes['estrellas']['tasa_cierre']['compraron'],
                          antes['estrellas']['tasa_cierre']['compraron_contactados']), (566.95, 4, 0),
                         'así se veía: 4 «compraron» y ninguno de los contactados')
        self.assertEqual(self.Atribucion._cron_medicion()['sin_mensaje'], 4)
        despues = gerencia.za_resultados('2026-12-01', '2026-12-31')
        self.assertEqual((despues['estrellas']['vendido']['monto'], despues['estrellas']['tasa_cierre']['compraron'],
                          despues['estrellas']['tasa_cierre']['sobre_pasados'], despues['ventas']['total']),
                         (0.0, 0, 0.0, 0))
        informativo = despues['compraron_sin_mensaje']
        self.assertEqual((informativo['clientes'], informativo['monto']), (4, 566.95))
        self.assertEqual({v.estado for v in ventas}, {'sin_mensaje'})
        self.assertEqual({v.comision_estado for v in ventas}, {'sin-mensaje'})
        self.assertTrue(all(v.regla_mensaje for v in ventas))

    def test_es_idempotente(self):
        ventas = self.las_cuatro_de_produccion()
        self.assertEqual(self.Atribucion._poner_al_dia_la_regla_del_mensaje(), 4)
        notas = self.Evento.search_count([('tipo', '=', 'nota'), ('caso_id', 'in', [v.caso_id.id for v in ventas])])
        self.assertEqual(self.Atribucion._poner_al_dia_la_regla_del_mensaje(), 0)
        self.Atribucion._cron_medicion()
        self.assertEqual(self.Evento.search_count([('tipo', '=', 'nota'), ('caso_id', 'in',
                                                                          [v.caso_id.id for v in ventas])]), notas)
        self.assertEqual({v.estado for v in ventas}, {'sin_mensaje'})

    def test_con_comision_ya_asentada_se_revierte_con_asientos_contrarios_sin_borrar_el_libro(self):
        self.cifras(tienda=5.0, bono=1.0)
        venta = self.las_cuatro_de_produccion()[0]
        venta._calcular_comision()   # la regla vieja ya había asentado comisión y bono
        asientos = self.Libro.search([('atribucion_id', '=', venta.id)])
        self.assertEqual(sorted(asientos.mapped('centavos')), [100, 500])
        self.Atribucion._poner_al_dia_la_regla_del_mensaje()
        despues = self.Libro.search([('atribucion_id', '=', venta.id)], order='id')
        self.assertEqual(len(despues), 4, 'los dos asientos de antes siguen y se suman sus dos reversos')
        self.assertTrue(set(asientos.ids) <= set(despues.ids), 'el libro nunca se borra')
        reversos = despues.filtered(lambda a: a.tipo == 'reverso')
        self.assertEqual(sorted(reversos.mapped('centavos')), [-500, -100])
        self.assertTrue(all('Zona no le había escrito' in (a.motivo or '') for a in reversos))
        self.assertEqual(self.Libro._saldos(venta.persona_id)[venta.persona_id.id]['pendiente'], 0)
        self.Atribucion._poner_al_dia_la_regla_del_mensaje()
        self.assertEqual(self.Libro.search_count([('atribucion_id', '=', venta.id)]), 4, 'idempotente')

    def test_no_se_manda_el_aviso_de_venta_atribuida_de_las_que_ya_no_cuentan(self):
        venta = self.las_cuatro_de_produccion()[0]
        self.Atribucion._cron_medicion()
        self.assertFalse([t for t in self.textos_avisados() if venta.name in t])
        self.assertFalse(venta.avisada_en)

    def test_el_aviso_que_ya_salio_no_se_deshace(self):
        venta = self.las_cuatro_de_produccion()[0]
        venta.write({'avisada_en': fields.Datetime.now()})
        self.Atribucion._cron_medicion()
        self.assertEqual(venta.estado, 'sin_mensaje')
        self.assertTrue(venta.avisada_en, 'lo ya avisado queda como estaba')

    def test_una_venta_con_mensaje_antes_del_pago_sigue_contando_y_queda_marcada(self):
        partner, _c, _l, caso = self.caso_nuevo('Con Mensaje Vieja', '61840001')
        self.factura(partner, 100.0, cobro=dia(2))   # con mensaje (la Zona le escribió antes de pagar)
        venta = self.como_antes(ventas_de(caso))
        self.assertEqual(self.Atribucion._poner_al_dia_la_regla_del_mensaje(), 0)
        self.assertEqual((venta.estado, venta.regla_mensaje), ('activa', True))
        self.assertTrue(venta.ultimo_mensaje_en)
        self.assertEqual(venta.ancla_el, dia(0), 'el ancla ahora es el día de su mensaje')

    def test_una_venta_vieja_que_solo_valia_por_el_cierre_a_mas_de_30_dias_del_mensaje_se_anula(self):
        partner, _c, _l, caso = self.caso_nuevo('Cierre Viejo', '61840002')
        self.la_zona_le_escribio(caso, momento='2026-12-07 15:00:00')
        self.factura(partner, 100.0, cobro=dia(20), escribio=False)
        venta = self.como_antes(ventas_de(caso))
        venta.write({'pagada_el': dia(45)})   # la regla vieja la sostenía con el cierre: van 45 días desde el mensaje
        self.assertEqual(self.Atribucion._poner_al_dia_la_regla_del_mensaje(), 1)
        self.assertEqual(venta.estado, 'anulada')
        self.assertIn('30 días', venta.anulada_motivo)

    def test_la_actualizacion_del_modulo_no_se_cae_si_algo_falla(self):
        """El paso corre al actualizar el módulo (migración) y cada venta va en su savepoint."""
        ventas = self.las_cuatro_de_produccion()
        original = type(self.Atribucion)._revisar_regla_del_mensaje

        def falla_en_la_primera(venta):
            if venta == ventas[0]:
                raise RuntimeError('falla de prueba')
            return original(venta)
        with patch.object(type(self.Atribucion), '_revisar_regla_del_mensaje', falla_en_la_primera), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque', 'ERROR'):
            self.assertEqual(self.Atribucion._poner_al_dia_la_regla_del_mensaje(), 3)
        self.assertEqual(ventas[0].estado, 'activa', 'la que falló se reintenta en la próxima vuelta')
        self.assertEqual(self.Atribucion._poner_al_dia_la_regla_del_mensaje(), 1)
