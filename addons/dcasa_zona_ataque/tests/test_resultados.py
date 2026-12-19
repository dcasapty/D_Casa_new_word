"""Los resultados de la Zona (``za_resultados`` y ``za_mis_resultados``): cifras exactas con datos de prueba, antes
contra con la Zona, las dos tasas de cierre, el filtro de ventas, el esfuerzo, la comisión y quién ve qué."""
import json
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLosNumerosEstrella(MedicionCase):
    """Cuatro clientes que entran el mismo día: A (compra en tienda $100) y B (compra por el chat $200, de una
    cotización muerta) son de Pamela; C (no le escriben) y D (le escriben y contesta, pero no compra) son de Pilar."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dcasa.za.ajustes'].obtener().sudo().inicio_en = '2026-12-07 14:00:00'

    def setUp(self):
        super().setUp()
        self.a, _c, _l, self.caso_a = self.caso_nuevo('Cliente A', '61300001', persona=self.persona)
        self.b, _c, _l, self.caso_b = self.caso_nuevo('Cliente B', '61300002', persona=self.persona,
                                                      motivo='cotizacion')
        self.c, _c, _l, self.caso_c = self.caso_nuevo('Cliente C', '61300003', persona=self.persona2)
        self.d, _c, _l, self.caso_d = self.caso_nuevo('Cliente D', '61300004', persona=self.persona2)
        for caso in (self.caso_a, self.caso_b, self.caso_d):
            self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.del_cliente(self.caso_d.conversacion_id, 'Sí, me interesa', minutos=5)
        self.factura(self.a, 100.0, cobro=dia(2), vendedora=self.vendedora2)
        orden = self.pedido(self.b, 200.0)
        orden.sudo().write({'dcasa_za_caso_id': self.caso_b.id})
        self.factura(self.b, 200.0, cobro=dia(3), orden=orden)

    def resultados(self, **kw):
        return self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31', **kw)

    def test_dolares_vendidos(self):
        estrellas = self.resultados()['estrellas']
        self.assertEqual(estrellas['vendido']['monto'], 300.0)
        self.assertEqual(estrellas['vendido']['ventas'], 2)
        self.assertEqual(estrellas['vendido']['por_canal'], {'chat': 200.0, 'tienda': 100.0, 'web': 0.0})

    def test_las_dos_tasas_de_cierre(self):
        tasa = self.resultados()['estrellas']['tasa_cierre']
        # Le pasaron 4, le escribió a 3 (A, B y D), compraron 2 (A y B), los dos contactados.
        self.assertEqual((tasa['pasados'], tasa['contactados'], tasa['compraron'], tasa['compraron_contactados']),
                         (4, 3, 2, 2))
        self.assertEqual(tasa['sobre_pasados'], 50.0)
        self.assertEqual(tasa['sobre_contactados'], 66.7)

    def test_dolares_recuperados_de_cotizaciones_muertas(self):
        self.assertEqual(self.resultados()['estrellas']['recuperado']['monto'], 200.0, 'B entró con una cotización')

    def test_una_devolucion_resta_de_las_tres(self):
        self.nota_de_credito(self.caso_a.sudo().atribucion_ids.move_id, fecha=dia(5))   # A devuelve todo
        resultado = self.resultados()
        self.assertEqual(resultado['estrellas']['vendido']['monto'], 200.0)
        self.assertEqual(resultado['estrellas']['tasa_cierre']['compraron'], 1)
        self.assertEqual(resultado['estrellas']['tasa_cierre']['sobre_pasados'], 25.0)

    def test_el_embudo_con_conteos_y_porcentajes(self):
        embudo = self.resultados()['embudo']
        pasos = {p['clave']: p for p in embudo['pasos']}
        self.assertEqual([p['clave'] for p in embudo['pasos']], ['llegaron', 'escribio', 'respondio', 'compro'])
        self.assertEqual((pasos['llegaron']['cuantos'], pasos['escribio']['cuantos'], pasos['respondio']['cuantos'],
                          pasos['compro']['cuantos']), (4, 3, 1, 2))
        self.assertEqual((pasos['escribio']['pct_del_total'], pasos['escribio']['pct_del_anterior']), (75.0, 75.0))
        self.assertEqual((pasos['respondio']['pct_del_total'], pasos['respondio']['pct_del_anterior']), (25.0, 33.3))
        self.assertEqual(pasos['compro']['pct_del_total'], 50.0)

    def test_los_descartes_salen_con_su_motivo(self):
        self.Caso.with_user(self.persona2).za_descartar(self.caso_c.id, 'no_le_interesa')
        embudo = self.resultados()['embudo']
        self.assertEqual(embudo['perdidos'], {'total': 1, 'por_motivo': [
            {'motivo': 'no_le_interesa', 'nombre': 'No le interesa', 'cuantos': 1}]})

    def test_un_periodo_sin_nadie_dice_no_hay_con_que_comparar_en_vez_de_cero_por_ciento(self):
        vacio = self.Caso.with_user(self.gerente).za_resultados('2026-11-01', '2026-11-05')
        self.assertIsNone(vacio['estrellas']['tasa_cierre']['sobre_pasados'])
        self.assertIsNone(vacio['estrellas']['tasa_cierre']['sobre_contactados'])
        self.assertEqual(vacio['estrellas']['vendido']['monto'], 0.0)

    def test_periodo_libre_dia_semana_y_rango_con_sus_bordes(self):
        za = self.Caso.with_user(self.gerente)
        dia2, dia3 = str(dia(2)), str(dia(3))
        self.assertEqual(za.za_resultados(dia2, dia2)['estrellas']['vendido']['monto'], 100.0, 'un solo día')
        self.assertEqual(za.za_resultados(dia3, dia3)['estrellas']['vendido']['monto'], 200.0)
        self.assertEqual(za.za_resultados(dia2, dia3)['estrellas']['vendido']['monto'], 300.0,
                         'los dos extremos cuentan')
        self.assertEqual(za.za_resultados(str(dia(4)), str(dia(10)))['estrellas']['vendido']['monto'], 0.0)
        semana = za.za_resultados(None, str(dia(6)))
        self.assertEqual((semana['periodo']['dias'], semana['periodo']['hasta']), (30, str(dia(6))))
        self.assertEqual(semana['estrellas']['vendido']['monto'], 300.0)

    def test_periodos_invalidos_dan_errores_claros(self):
        za = self.Caso.with_user(self.gerente)
        for malo in (('2026-12-10', '2026-12-01'), ('hoy', None), (None, '2026-13-45'), ('2026-12-1', None),
                     ('2020-01-01', '2026-12-31'), (20261201, None)):
            with self.assertRaises(UserError):
                za.za_resultados(*malo)
        with self.assertRaises(UserError):
            za.za_resultados(filtro='nada')

    def test_todo_es_json(self):
        json.dumps(self.resultados())
        json.dumps(self.Caso.with_user(self.persona).za_mis_resultados())


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAntesContraConLaZona(MedicionCase):

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.za.ajustes'].obtener().sudo()
        self.ajustes.inicio_en = '2026-12-07 14:00:00'   # 9:00 a. m. del lunes 7 en Panamá
        self.otro = self.Partner.create({'name': 'Cliente de Antes', 'phone': '+507 6140-0001',
                                         'email': 'a@example.com'})

    def test_el_inicio_se_llena_solo_con_el_primer_caso(self):
        self.ajustes.inicio_en = False
        self.assertFalse(self.Caso.sudo().search([]))
        self.assertFalse(self.ajustes._inicio_efectivo())
        self.caso_nuevo('Primero', '61400010')
        self.assertEqual(self.ajustes.inicio_en, fields.Datetime.now())
        self.caso_nuevo('Segundo', '61400011')
        self.assertEqual(self.ajustes.inicio_en, fields.Datetime.now(), 'no se mueve con los demás')

    def resultados_el(self, hoy, desde, hasta):
        """Los resultados de Gerencia vistos en el día ``hoy`` (el reloj de la prueba es el lunes 7)."""
        with freeze_time(f'{hoy} 15:00:00'):
            return self.Caso.with_user(self.gerente).za_resultados(str(desde), str(hasta))['antes_vs_con']

    def test_antes_y_con_son_semanas_completas_del_mismo_largo_con_la_tienda_entera(self):
        """Desde el 2026-12-12 se comparan SEMANAS COMPLETAS: miércoles-domingo contra lunes-viernes torcía todo."""
        self.factura(self.otro, 100.0, cobro=dia(-3))   # antes de la Zona
        self.factura(self.otro, 50.0, cobro=dia(-1))
        otro2 = self.Partner.create({'name': 'Cliente Con', 'phone': '+507 6140-0002', 'email': 'b@example.com'})
        self.factura(otro2, 400.0, cobro=dia(1))   # con la Zona, sin caso: igual cuenta para la tienda
        partner, _c, _l, caso = self.caso_nuevo('Con Caso', '61400012')
        self.factura(partner, 100.0, cobro=dia(2))
        cambio = self.resultados_el('2026-12-15', dia(0), dia(6))
        self.assertTrue(cambio['disponible'])
        self.assertTrue(cambio['sin_grupo_de_control'])
        self.assertEqual((cambio['inicio'], cambio['dias'], cambio['semanas'], cambio['recortado']),
                         (str(dia(0)), 7, 1, False))
        self.assertEqual((cambio['antes']['desde'], cambio['antes']['hasta']), (str(dia(-7)), str(dia(-1))))
        self.assertEqual((cambio['con']['desde'], cambio['con']['hasta']), (str(dia(0)), str(dia(6))))
        self.assertEqual((cambio['antes']['ventas'], cambio['antes']['facturas']), (150.0, 2))
        self.assertEqual((cambio['con']['ventas'], cambio['con']['facturas']), (500.0, 2))
        self.assertEqual(cambio['con']['atribuido_a_la_zona'], 100.0)
        self.assertEqual(cambio['antes']['ventas_por_dia'], 21.43)
        self.assertEqual(cambio['con']['ventas_por_dia'], 71.43)
        self.assertEqual(cambio['cambio']['ventas_por_dia_pct'], 233.3)
        self.assertIn('semanas completas', cambio['nota'])

    def test_los_dos_periodos_tienen_los_mismos_dias_de_la_semana(self):
        for hoy, hasta, semanas in (('2026-12-15', dia(6), 1), ('2026-12-23', dia(14), 2), ('2027-01-01', dia(29), 3)):
            cambio = self.resultados_el(hoy, dia(0), hasta)
            self.assertEqual(cambio['semanas'], semanas)
            conteos = []
            for lado in ('antes', 'con'):
                desde = fields.Date.from_string(cambio[lado]['desde'])
                dias = [(desde + timedelta(days=n)).weekday() for n in range(cambio['dias'])]
                conteos.append({d: dias.count(d) for d in range(7)})
            self.assertEqual(conteos[0], conteos[1], 'cada día de la semana pesa igual antes y con la Zona')
            self.assertEqual(set(conteos[0].values()), {semanas})

    def test_un_periodo_que_no_es_multiplo_de_7_se_recorta_y_lo_dice(self):
        cambio = self.resultados_el('2026-12-30', dia(0), dia(16))   # 17 días: dos semanas y tres días de sobra
        self.assertEqual((cambio['semanas'], cambio['dias'], cambio['recortado']), (2, 14, True))
        self.assertEqual((cambio['con']['desde'], cambio['con']['hasta']), (str(dia(0)), str(dia(13))))
        self.assertEqual((cambio['antes']['desde'], cambio['antes']['hasta']), (str(dia(-14)), str(dia(-1))))
        self.assertIn('Se compara por semanas completas', cambio['nota'])
        self.assertIn('Quedan fuera 3 días', cambio['nota'])

    def test_el_dia_de_hoy_que_no_ha_terminado_no_cuenta_para_la_semana(self):
        # Domingo 13: la primera semana (lunes 7 a domingo 13) todavía no termina.
        sin = self.resultados_el('2026-12-13', dia(0), dia(6))
        self.assertFalse(sin['disponible'])
        self.assertIn('Todavía no hay una semana completa', sin['motivo'])
        self.assertIn('aún no se puede comparar', sin['motivo'])
        # El lunes 14 ya terminó la semana.
        self.assertTrue(self.resultados_el('2026-12-14', dia(0), dia(6))['disponible'])

    def test_sin_una_semana_completa_dice_que_todavia_no_se_puede_comparar(self):
        cambio = self.Caso.with_user(self.gerente).za_resultados(str(dia(0)), str(dia(4)))['antes_vs_con']
        self.assertFalse(cambio['disponible'])
        self.assertIn('Todavía no hay una semana completa', cambio['motivo'])
        self.assertNotIn('antes', cambio)

    def test_la_devolucion_resta_de_la_tienda_en_su_dia(self):
        factura = self.factura(self.otro, 100.0, cobro=dia(-3))
        self.nota_de_credito(factura, precio=40.0, fecha=dia(-2))
        antes = self.resultados_el('2026-12-15', dia(0), dia(6))['antes']
        self.assertEqual(antes['ventas'], 60.0)
        self.assertEqual(antes['devuelto'], 40.0)

    def test_un_periodo_que_empieza_antes_de_la_zona_cuenta_solo_desde_el_inicio(self):
        cambio = self.resultados_el('2026-12-15', dia(-4), dia(9))
        self.assertEqual((cambio['con']['desde'], cambio['dias']), (str(dia(0)), 7))
        self.assertEqual((cambio['antes']['desde'], cambio['antes']['hasta']), (str(dia(-7)), str(dia(-1))))

    def test_un_periodo_anterior_a_la_zona_dice_por_que_no_se_compara(self):
        cambio = self.Caso.with_user(self.gerente).za_resultados(str(dia(-9)), str(dia(-2)))['antes_vs_con']
        self.assertFalse(cambio['disponible'])
        self.assertIn('anterior', cambio['motivo'])

    def test_sin_ningun_caso_dice_que_la_zona_todavia_no_empieza(self):
        self.ajustes.inicio_en = False
        cambio = self.Caso.with_user(self.gerente).za_resultados()['antes_vs_con']
        self.assertEqual(cambio['disponible'], False)
        self.assertIn('todavía no empieza', cambio['motivo'])

    def test_las_cotizaciones_de_antes_y_con_la_zona(self):
        with freeze_time('2026-12-05 15:00:00'):
            orden = self.pedido(self.otro, 100.0)
            self.factura(self.otro, 100.0, cobro=dia(-2), orden=orden)
            otra = self.pedido(self.otro, 80.0)
        # La fecha de creación la pone la base (su hora real, no la congelada): se fija a mano.
        self.env.flush_all()
        self.env.cr.execute("UPDATE sale_order SET create_date = %s WHERE id IN %s",
                            ['2026-12-05 15:00:00', (orden.id, otra.id)])
        self.env.invalidate_all()
        cambio = self.resultados_el('2026-12-15', dia(0), dia(6))['antes']
        self.assertEqual((cambio['cotizaciones'], cambio['cotizaciones_pagadas'], cambio['tasa_cotizaciones']),
                         (2, 1, 50.0))
        self.assertTrue(cambio['madura'] is False or cambio['madura'] is True)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElFiltroDeVentas(MedicionCase):

    def setUp(self):
        super().setUp()
        self.zona, _c, _l, self.caso = self.caso_nuevo('Compra Zona', '61500001')
        self.otro = self.Partner.create({'name': 'Compra Vendedora', 'phone': '+507 6150-0002',
                                         'email': 'v@example.com'})
        self.juan_cliente = self.Partner.create({'name': 'Compra Juan', 'phone': '+507 6150-0003',
                                                 'email': 'j@example.com'})
        self.factura(self.zona, 100.0, cobro=dia(1), vendedora=self.vendedora2)
        self.factura(self.otro, 50.0, cobro=dia(1), vendedora=self.vendedora)
        orden_juan = self.env['sale.order'].with_user(self.juan).sudo().create({
            'partner_id': self.juan_cliente.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': 70.0})]})
        self.factura(self.juan_cliente, 70.0, cobro=dia(1), orden=orden_juan)

    def filas(self, filtro):
        return self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31', filtro=filtro)['ventas']

    def test_cada_filtro_muestra_lo_suyo(self):
        zona, vendedoras, juan, todas = (self.filas(f) for f in ('zona', 'vendedoras', 'juan', 'todas'))
        self.assertEqual(sorted(f['cliente']['nombre'] for f in zona['filas']), ['Compra Zona'])
        self.assertEqual(sorted(f['cliente']['nombre'] for f in juan['filas']), ['Compra Juan'])
        self.assertEqual(sorted(f['cliente']['nombre'] for f in vendedoras['filas']),
                         ['Compra Vendedora', 'Compra Zona'])
        self.assertEqual(len(todas['filas']), 3)
        self.assertEqual((zona['monto'], juan['monto'], vendedoras['monto'], todas['monto']),
                         (100.0, 70.0, 150.0, 220.0))

    def test_la_venta_de_tienda_aparece_para_la_vendedora_y_para_la_zona_a_la_vez(self):
        fila = next(f for f in self.filas('todas')['filas'] if f['cliente']['nombre'] == 'Compra Zona')
        self.assertEqual(sorted(fila['atribuida_a']), ['vendedoras', 'zona'])

    def test_los_conteos_de_los_filtros(self):
        cuentas = {f['clave']: f['cuantas'] for f in self.Caso.with_user(self.gerente).za_resultados(
            '2026-12-01', '2026-12-31')['filtros']}
        self.assertEqual(cuentas, {'zona': 1, 'juan': 1, 'vendedoras': 2, 'todas': 3})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEsfuerzoYLaComision(MedicionCase):

    def setUp(self):
        super().setUp()
        Sesion = self.env['dcasa.za.sesion'].sudo()
        self.sesiones = Sesion.create([
            {'usuario_id': self.persona.id, 'dia': dia(0), 'mensajes': 30, 'segundos_conectada': 7200},
            {'usuario_id': self.persona.id, 'dia': dia(1), 'mensajes': 10, 'segundos_conectada': 1800},
            {'usuario_id': self.persona2.id, 'dia': dia(0), 'mensajes': 5, 'segundos_conectada': 3600},
            {'usuario_id': self.persona.id, 'dia': dia(-40), 'mensajes': 99, 'segundos_conectada': 360000}])

    def test_mensajes_por_dia_y_horas_conectada_en_el_periodo(self):
        esfuerzo = self.Caso.with_user(self.gerente).za_resultados(str(dia(0)), str(dia(1)))['esfuerzo']
        pamela = next(f for f in esfuerzo['por_persona'] if f['usuario']['id'] == self.persona.id)
        self.assertEqual((pamela['mensajes'], pamela['horas_conectada'], pamela['dias_activos'],
                          pamela['mensajes_por_dia']), (40, 2.5, 2, 20.0))
        self.assertEqual((esfuerzo['mensajes'], esfuerzo['horas_conectada'], esfuerzo['mensajes_por_dia']),
                         (45, 3.5, 22.5))
        self.assertEqual([(d['dia'], d['mensajes']) for d in esfuerzo['por_dia']],
                         [(str(dia(0)), 35), (str(dia(1)), 10)])

    def test_es_lo_mismo_que_za_esfuerzo_y_no_hay_tiempo_de_respuesta_ni_metas(self):
        esfuerzo = self.Caso.with_user(self.gerente).za_resultados(str(dia(-6)), str(dia(1)))['esfuerzo']
        viejo = self.Caso.with_user(self.gerente).za_esfuerzo(7)
        self.assertEqual(sorted((f['usuario']['id'], f['dia'], f['mensajes'], f['horas_conectada'])
                                for f in esfuerzo['detalle']),
                         sorted((f['usuario']['id'], f['dia'], f['mensajes'], f['horas_conectada']) for f in viejo))
        texto = json.dumps(esfuerzo).lower()
        for prohibido in ('respuesta_tiempo', 'tiempo_de_respuesta', 'meta'):
            self.assertNotIn(prohibido, texto)

    def test_la_comision_devengada_pagada_y_pendiente(self):
        self.cifras(tienda=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Comision', '61600001')
        self.factura(partner, 200.0, cobro=dia(1))
        za = self.Caso.with_user(self.gerente)
        za.za_registrar_pago(self.persona.id, 4.0, 'Adelanto')
        comision = za.za_resultados(str(dia(0)), str(dia(2)))['comision']
        fila = next(f for f in comision['personas'] if f['usuario']['id'] == self.persona.id)
        self.assertEqual((fila['devengado'], fila['pagado'], fila['pendiente']), (10.0, 4.0, 6.0))
        self.assertEqual((comision['devengado'], comision['pagado'], comision['pendiente']), (10.0, 4.0, 6.0))
        self.assertEqual((comision['reglas']['configurada'], comision['reglas']['tienda_pct'],
                          comision['reglas']['comision_pct']), (True, 5.0, None))
        self.assertNotIn('reparto_pct', comision['reglas'])

    def test_sin_cifras_la_pantalla_avisa_y_no_inventa(self):
        resultado = self.Caso.with_user(self.gerente).za_resultados()
        self.assertFalse(resultado['comision']['reglas']['configurada'])
        self.assertTrue(any('cifras' in aviso for aviso in resultado['avisos']))
        self.assertEqual(resultado['comision']['pendiente'], 0.0)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestQuienVeQueResultados(MedicionCase):

    def setUp(self):
        super().setUp()
        self.cifras(tienda=5.0)
        self.a, _c, _l, self.caso_a = self.caso_nuevo('Clienta de Pamela', '61700001', persona=self.persona)
        self.c, _c, _l, self.caso_c = self.caso_nuevo('Clienta de Pilar', '61700002', persona=self.persona2)
        self.factura(self.a, 100.0, cobro=dia(0), vendedora=self.vendedora2)
        self.factura(self.c, 300.0, cobro=dia(0))
        # Lo que venden las vendedoras, que la persona NO debe ver
        self.otra = self.Partner.create({'name': 'Cliente Secreta', 'phone': '+507 6170-0009',
                                         'email': 's@example.com'})
        self.factura(self.otra, 1000.0, cobro=dia(0), vendedora=self.vendedora)

    def test_gerencia_y_administracion_ven_todo(self):
        for usuario in (self.gerente, self.admin):
            resultado = self.Caso.with_user(usuario).za_resultados('2026-12-01', '2026-12-31')
            self.assertEqual(resultado['estrellas']['vendido']['monto'], 400.0)
            self.assertGreaterEqual(len(resultado['comision']['personas']), 2)

    def test_la_persona_de_la_zona_no_ve_la_pantalla_de_gerencia(self):
        for usuario in (self.persona, self.persona2, self.vendedora, self.agente, self.caja, self.interno):
            with self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_resultados()

    def test_la_persona_ve_solo_lo_suyo_y_nada_de_las_vendedoras(self):
        mios = self.Caso.with_user(self.persona).za_mis_resultados()
        self.assertEqual(mios['estrellas']['vendido']['monto'], 100.0, 'solo la venta de su cliente')
        self.assertEqual([f['cliente']['nombre'] for f in mios['ventas']], ['Clienta de Pamela'])
        self.assertEqual(mios['estrellas']['tasa_cierre']['pasados'], 1)
        self.assertEqual(mios['comision']['pendiente'], 5.0, '5 % de $100: se suma, no se le quita a la vendedora')
        self.assertTrue(mios['es_persona'])
        texto = json.dumps(mios)
        for secreto in ('Cliente Secreta', 'Clienta de Pilar', self.vendedora.name, self.vendedora2.name, 'Pilar'):
            self.assertNotIn(secreto, texto)
        for llave in ('vendedora', 'atribuida_a', 'antes_vs_con', 'filtros', 'vendedora_parte'):
            self.assertNotIn(f'"{llave}"', texto)

    def test_la_otra_persona_ve_lo_suyo(self):
        mios = self.Caso.with_user(self.persona2).za_mis_resultados()
        self.assertEqual(mios['estrellas']['vendido']['monto'], 300.0)
        self.assertEqual(mios['comision']['pendiente'], 15.0)

    def test_la_forma_de_la_pestana_de_la_persona(self):
        mios = self.Caso.with_user(self.persona).za_mis_resultados(7)
        self.assertEqual(set(mios), {'es_persona', 'de_todas', 'periodo', 'generado_en', 'persona', 'estrellas',
                                     'embudo', 'ventas', 'comision', 'esfuerzo', 'cotizaciones_zona'})
        self.assertEqual(set(mios['estrellas']), {'vendido', 'tasa_cierre', 'recuperado'})
        self.assertEqual(set(mios['comision']), {'devengado', 'pagado', 'pendiente', 'hoy', 'mes', 'reglas'})
        self.assertEqual(mios['periodo']['dias'], 7)
        self.assertEqual((mios['comision']['hoy'], mios['comision']['mes']), (5.0, 5.0))

    def test_un_agente_no_ve_resultados(self):
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.agente).za_mis_resultados()

    def test_una_vendedora_no_ve_nada(self):
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_mis_resultados()
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.interno).za_mis_resultados()

    def test_gerencia_que_no_es_persona_ve_las_cifras_de_toda_la_zona(self):
        """Pedido del dueño (2026-12-18): un administrador o Gerencia ve en esa misma pestaña las cifras de todas."""
        mios = self.Caso.with_user(self.gerente).za_mis_resultados()
        self.assertFalse(mios['es_persona'])
        self.assertTrue(mios['de_todas'])
        self.assertEqual(mios['estrellas']['vendido']['monto'], 400.0, 'las ventas de Pamela y de Pilar')
        self.assertEqual(sorted(f['cliente']['nombre'] for f in mios['ventas']), ['Clienta de Pamela',
                                                                                 'Clienta de Pilar'])
        self.assertEqual(mios['comision']['pendiente'], 20.0)
        persona = self.Caso.with_user(self.persona).za_mis_resultados()
        self.assertFalse(persona['de_todas'], 'la persona sigue viendo solo lo suyo')

    def test_dias_invalidos(self):
        za = self.Caso.with_user(self.persona)
        for malo in (0, -1, 400, True, '30', 1.5):
            with self.assertRaises(UserError):
                za.za_mis_resultados(malo)

    def test_los_dias_se_cuentan_hasta_hoy(self):
        with freeze_time('2027-02-10 15:00:00'):   # 65 días después: lo de diciembre ya no cae en 30 días
            mios = self.Caso.with_user(self.persona).za_mis_resultados(30)
            self.assertEqual(mios['estrellas']['vendido']['monto'], 0.0)
            largo = self.Caso.with_user(self.persona).za_mis_resultados(90)
            self.assertEqual(largo['estrellas']['vendido']['monto'], 100.0)
            self.assertEqual(largo['comision']['pendiente'], 5.0, 'lo pendiente es de siempre, no del periodo')

    def test_la_persona_que_se_fue_conserva_su_historia(self):
        self.persona.sudo().active = False
        resultado = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31')
        self.assertIn(self.persona.id, [f['usuario']['id'] for f in resultado['comision']['personas']])
