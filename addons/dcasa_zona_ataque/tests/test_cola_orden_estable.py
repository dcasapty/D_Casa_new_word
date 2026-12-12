"""La cola de la Zona se hizo mucho más rápida con 2,000 casos (ronda 2 del 12 dic 2026) SIN cambiar el orden ni lo que
dice cada fila. Aquí se guarda lo que no puede moverse:

* el orden de la cola y la puntuación de un caso conocido, a mano (A, E, F, B, D, C);
* lo que calculan los campos de la cola (puntuación, cotización, apartado, piezas, vence, espera, última interacción)
  contra un cálculo ingenuo caso por caso, que es lo que hacía el código de antes;
* lo que cuesta la cola en consultas: no crece con los casos ni con las filas de la página;
* las dos cosas que se traen de golpe (quién ya compró y las fichas de la página) dan lo mismo que preguntar caso por
  caso.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.tests import tagged

from .common import AHORA, ZaCase
from .test_api import TEXTO


class CasosDeLaCola(ZaCase):
    """Unos casos con cotizaciones de todos los tipos y la cola como la ve Gerencia."""

    def setUp(self):
        super().setUp()
        self.gerencia_za = self.Caso.with_user(self.gerente)
        self.za.with_context(tracking_disable=True).write(
            {'peso_valor': 1.0, 'peso_interes': 1.0, 'peso_vence_pronto': 1.0})
        self.hoy = self.env['dcasa.reparto']._hoy()
        self.numero = 61020000

    def caso(self, nombre, temperatura, precio=None, cantidad=1, vence_en=None, **cotizacion):
        """Abre el caso de un cliente (con su cotización si hay ``precio``). ``vence_en``: días hasta que vence."""
        self.numero += 1
        partner, conv, lead = self.cliente(nombre, str(self.numero), temperatura=temperatura, horas=30)
        if precio is not None:
            orden = self.cotizacion(partner, lead, **cotizacion)
            orden.order_line.write({'price_unit': precio, 'product_uom_qty': cantidad})
            if vence_en is not None:
                orden.validity_date = self.hoy + timedelta(days=vence_en)
        return self.pasar(partner, conv, lead, persona=self.persona)

    def ids(self, filtro='todos', limite=200):
        return [fila['id'] for fila in self.gerencia_za.za_cola(filtro, limite=limite)['casos']]

    def nombres(self, filtro='todos'):
        return [fila['cliente']['nombre'] for fila in self.gerencia_za.za_cola(filtro)['casos']]

    def del_que_contesto(self, caso):
        self.Caso.with_user(self.persona).za_enviar(caso.id, TEXTO)
        self.del_cliente(caso.conversacion_id, 'Sí, dime', minutos=3)

    # --- lo que hacía el código de antes, caso por caso y sin atajos --------------------------------------------

    def cotizacion_ingenua(self, caso):
        """La cotización sin confirmar más reciente del cliente (de su oportunidad o de su ficha comercial) o la que
        Juan le enlazó al caso: una búsqueda por caso."""
        Orden = self.env['sale.order'].sudo()
        abierta = [('state', 'in', ('draft', 'sent')), ('locked', '=', False), ('amount_total', '>', 0),
                   '|', ('validity_date', '=', False), ('validity_date', '>=', self.hoy)]
        suyas = [('partner_id', 'child_of', caso.partner_id.commercial_partner_id.id)]
        if caso.lead_id:
            suyas = ['|', ('opportunity_id', '=', caso.lead_id.id)] + suyas
        propia = Orden.search(abierta + suyas, order='id desc', limit=1)
        enlazada = Orden.search(abierta + [('dcasa_za_caso_id', '=', caso.id)], order='id desc', limit=1)
        return max(propia | enlazada, key=lambda orden: orden.id, default=Orden.browse())

    def lo_de_siempre(self, casos):
        """``{caso.id: {...}}`` con lo que calculaban los campos de la cola antes: uno por uno, leyendo la cotización
        y sus líneas con el ORM y midiendo la puntuación contra lo más alto del mismo grupo."""
        filas, esperado = [], {}
        for caso in casos:
            orden = self.cotizacion_ingenua(caso)
            piezas = sum(lin.product_uom_qty for lin in orden.order_line if not lin.display_type)
            chat = caso.conversacion_id.sudo()
            oficial = caso.conversacion_oficial_id.sudo()
            momentos = [m for m in (chat.ultima_actividad, oficial.ultimo_mensaje_cliente, caso.pasado_en) if m]
            esperado[caso.id] = {
                'cotizacion_id': orden.id or False, 'apartado_id': False,
                'cotizacion_total': orden.amount_total if orden else 0.0,
                'cotizacion_cantidad': piezas if orden else 0.0,
                'cotizacion_vence': (R.vence_pronto(orden.validity_date, self.hoy) or False) if orden else False,
                'espera_respuesta': bool(caso.abierto and chat and chat.ultimo_mensaje_autor == 'cliente'),
                'ultima_interaccion': max(momentos) if momentos else False}
            filas.append({'id': caso.id, 'temperatura': caso.lead_id.sudo().dcasa_temperatura,
                          'valor': orden.amount_total if orden else 0.0, 'cantidad': piezas if orden else 0.0,
                          'vence_pronto': bool(orden and R.vence_pronto(orden.validity_date, self.hoy))})
        puntos = R.puntuaciones(filas, self.za.peso_valor, self.za.peso_interes, self.za.peso_vence_pronto)
        for caso in casos:
            esperado[caso.id]['puntuacion'] = round(puntos[caso.id], 3)
        return esperado


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElOrdenDeLaColaNoCambia(CasosDeLaCola):

    def abrir_los_de_siempre(self):
        """Seis casos con la puntuación hecha a mano (pesos 1, 1 y 1; interés frío 1/3, tibio 2/3, caliente 1):
        A 1 + 1 = 2; E 2/3 + (0.025 + 0.25) / 2 + 1 (vence hoy) = 1.804; F 1/3 + 0.1375 + 1 (vence mañana) = 1.471;
        B 2/3 + (0.5 + 0.25) / 2 = 1.042; D 1; C 1/3."""
        self.A = self.caso('A Caliente Grande', CRM.CALIENTE, precio=1000.0, cantidad=4)
        self.B = self.caso('B Tibio Mediano', CRM.TIBIO, precio=2000.0)
        self.C = self.caso('C Frio Sin Nada', CRM.FRIO)
        self.D = self.caso('D Caliente Sin Nada', CRM.CALIENTE)
        self.E = self.caso('E Tibio Vence Hoy', CRM.TIBIO, precio=100.0, vence_en=0)
        self.F = self.caso('F Frio Vence Manana', CRM.FRIO, precio=100.0, vence_en=1)
        return self.A | self.B | self.C | self.D | self.E | self.F

    def test_el_orden_de_siempre_con_los_puntos_hechos_a_mano(self):
        self.abrir_los_de_siempre()
        self.assertEqual(self.nombres(), ['A Caliente Grande', 'E Tibio Vence Hoy', 'F Frio Vence Manana',
                                          'B Tibio Mediano', 'D Caliente Sin Nada', 'C Frio Sin Nada'])
        puntos = {f['cliente']['nombre'][0]: f['puntuacion'] for f in self.gerencia_za.za_cola('todos')['casos']}
        self.assertEqual(puntos, {'A': 2.0, 'E': 1.804, 'F': 1.471, 'B': 1.042, 'D': 1.0, 'C': 0.333})

    def test_el_que_contesto_va_primero_y_el_que_ya_tiene_su_mensaje_al_final(self):
        self.abrir_los_de_siempre()
        self.del_que_contesto(self.C)       # el último en puntos, pero acaba de contestar
        self.Caso.with_user(self.persona).za_enviar(self.A.id, TEXTO)   # el primero en puntos, ya tiene su mensaje
        orden = self.nombres()
        self.assertEqual(orden[0], 'C Frio Sin Nada')
        self.assertEqual(orden[-1], 'A Caliente Grande')
        self.assertEqual(orden[1:-1], ['E Tibio Vence Hoy', 'F Frio Vence Manana', 'B Tibio Mediano',
                                       'D Caliente Sin Nada'])

    def test_cada_filtro_conserva_el_orden_de_todos(self):
        self.abrir_los_de_siempre()
        self.del_que_contesto(self.C)
        self.Caso.with_user(self.persona).za_enviar(self.A.id, TEXTO)
        todos = self.ids('todos')
        for filtro in R.FILTROS_DE_LA_COLA:
            ids = self.ids(filtro)
            self.assertEqual(ids, [i for i in todos if i in set(ids)], f'el filtro «{filtro}» cambió el orden')

    def test_los_conteos_de_cada_filtro(self):
        self.abrir_los_de_siempre()
        self.del_que_contesto(self.C)
        self.Caso.with_user(self.persona).za_enviar(self.A.id, TEXTO)
        conteos = self.gerencia_za.za_cola('todos')['conteos']
        self.assertEqual((conteos['todos'], conteos['por_escribir'], conteos['ya_escritos'], conteos['respondieron'],
                          conteos['calientes'], conteos['libres']), (6, 5, 1, 1, 2, 0))
        # «cotización»: A, B, E y F tienen una abierta; el motivo de ingreso de los otros es «caliente»
        self.assertEqual(conteos['cotizacion'], 4)

    def test_los_campos_de_la_cola_dan_lo_que_calculaba_el_codigo_de_antes(self):
        """Con cotizaciones de todos los tipos, juntos (un grupo) y de uno en uno (el caso suelto de la ficha)."""
        casos = self.abrir_los_de_siempre()
        # la más reciente del mismo cliente gana, la cancelada, la sin total, la vencida y la confirmada no cuentan
        otra = self.cotizacion(self.B.partner_id, self.B.lead_id)
        otra.order_line.write({'price_unit': 700.0, 'product_uom_qty': 3})
        cancelada = self.cotizacion(self.B.partner_id, self.B.lead_id)
        cancelada.order_line.write({'price_unit': 9999.0})
        cancelada.action_cancel()
        vencida = self.cotizacion(self.C.partner_id, self.C.lead_id, validity_date=self.hoy - timedelta(days=1))
        vencida.order_line.write({'price_unit': 5000.0})
        # con secciones y notas entre las líneas: no suman piezas
        con_secciones = self.cotizacion(self.D.partner_id, self.D.lead_id)
        con_secciones.write({'order_line': [
            Command.create({'display_type': 'line_section', 'name': 'Sala'}),
            Command.create({'product_id': self.producto.id, 'product_uom_qty': 2}),
            Command.create({'display_type': 'line_note', 'name': 'Entrega a domicilio'}),
            Command.create({'product_id': self.producto.id, 'product_uom_qty': 5})]})
        # un contacto de una empresa: su cotización es de la ficha comercial
        empresa = self.env['res.partner'].create({'name': 'Empresa Cliente', 'is_company': True})
        contacto = self.env['res.partner'].create({'name': 'Contacto Empresa', 'parent_id': empresa.id})
        casos |= self.caso('G De Empresa', CRM.TIBIO)
        casos[-1].sudo().partner_id = contacto
        self.cotizacion(empresa, self.env['crm.lead']).order_line.write({'price_unit': 300.0})
        # una que Juan armó y enlazó al caso, sin oportunidad ni ficha del cliente
        enlazada = self.cotizacion(self.env['res.partner'].create({'name': 'Otra Ficha'}), self.env['crm.lead'])
        enlazada.write({'dcasa_za_caso_id': self.E.id})
        enlazada.order_line.write({'price_unit': 50.0})
        # uno que contestó y uno ya escrito: la espera y la última interacción
        self.del_que_contesto(self.F)
        self.Caso.with_user(self.persona).za_enviar(self.A.id, TEXTO)
        self.env.flush_all()
        self.env.invalidate_all()
        esperado = self.lo_de_siempre(self.Caso.sudo().browse(casos.ids))
        self.env.invalidate_all()
        grupo = self.Caso.sudo().browse(casos.ids)
        for caso in grupo:
            for campo, valor in esperado[caso.id].items():
                actual = caso[campo]
                actual = actual.id if campo.endswith('_id') else (actual or False)
                if campo == 'puntuacion':   # tres decimales: un empate exacto puede redondear al otro lado
                    self.assertAlmostEqual(actual, valor, delta=0.0011, msg=f'«{caso.partner_id.name}»: {campo}')
                else:
                    self.assertEqual(actual, valor, f'«{caso.partner_id.name}»: {campo}')
        # y un caso a la vez (lo que pinta la ficha): lo mismo, salvo la puntuación, que se mide contra su grupo
        for caso_id in casos.ids:
            self.env.invalidate_all()
            suelto = self.Caso.sudo().browse(caso_id)
            for campo in ('cotizacion_id', 'cotizacion_total', 'cotizacion_cantidad', 'cotizacion_vence',
                          'espera_respuesta', 'ultima_interaccion'):
                actual = suelto[campo]
                actual = actual.id if campo.endswith('_id') else (actual or False)
                self.assertEqual(actual, esperado[caso_id][campo], f'caso {caso_id}: {campo}')
        self.assertTrue(any(e['cotizacion_id'] for e in esperado.values()), 'la prueba cotiza algo')
        self.assertTrue(any(e['cotizacion_vence'] for e in esperado.values()))
        self.assertTrue(any(e['espera_respuesta'] for e in esperado.values()))

    def test_la_cola_pinta_lo_mismo_que_los_campos(self):
        casos = self.abrir_los_de_siempre()
        self.del_que_contesto(self.D)
        self.env.invalidate_all()
        esperado = self.lo_de_siempre(self.Caso.sudo().browse(casos.ids))
        for fila in self.gerencia_za.za_cola('todos')['casos']:
            e = esperado[fila['id']]
            self.assertAlmostEqual(fila['puntuacion'], e['puntuacion'], delta=0.0011, msg=fila['cliente']['nombre'])
            self.assertEqual((fila['espera_respuesta'], fila['valor'], fila['cantidad']),
                             (e['espera_respuesta'], round(e['cotizacion_total'], 2), e['cotizacion_cantidad']),
                             fila['cliente']['nombre'])
            self.assertEqual((fila['cotizacion'] or {}).get('id', False), e['cotizacion_id'])
            self.assertEqual(fila['cotizacion_vence'], e['cotizacion_vence'] or None)

    def test_la_puntuacion_se_mide_contra_lo_mas_alto_del_grupo_que_se_calcula_junto(self):
        """Como lo dice el texto del campo (y como siempre fue): sola, una cotización es «lo más alto» de su grupo."""
        self.A, self.B = (self.caso('Grande', CRM.TIBIO, precio=1000.0, cantidad=4),
                          self.caso('Mediana', CRM.TIBIO, precio=2000.0))
        juntos = self.Caso.sudo().browse((self.A | self.B).ids)
        self.assertAlmostEqual({c.id: c.puntuacion for c in juntos}[self.B.id], 0.667 + 0.375, places=3)
        self.env.invalidate_all()
        sola = self.Caso.sudo().browse(self.B.id)
        self.assertAlmostEqual(sola.puntuacion, 0.667 + 1.0, places=3)

    def test_sin_casos_ni_cotizaciones_no_falla(self):
        self.assertEqual(self.Caso.sudo().browse().mapped('puntuacion'), [])
        sin = self.caso('Sin Nada', CRM.FRIO)
        self.assertEqual((sin.puntuacion, sin.cotizacion_total, sin.cotizacion_cantidad, sin.espera_respuesta),
                         (0.333, 0.0, 0.0, False))
        self.assertFalse(sin.cotizacion_id)
        self.assertFalse(sin.apartado_id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaColaNoHaceConsultasDeMas(CasosDeLaCola):

    def consultas(self, limite):
        self.env.flush_all()
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        self.gerencia_za.za_cola('todos', limite=limite)
        return self.env.cr.sql_log_count - antes

    def abrir(self, desde, hasta):
        for n in range(desde, hasta):
            self.caso(f'Cliente {n:02d}', (CRM.FRIO, CRM.TIBIO, CRM.CALIENTE)[n % 3],
                      precio=100.0 * (n + 1) if n % 2 else None, cantidad=1 + n % 3, vence_en=n % 4 if n % 2 else None)

    def test_las_consultas_no_crecen_con_los_casos_abiertos(self):
        self.abrir(0, 6)
        self.consultas(3)   # las cachés de permisos y de vistas se llenan una vez
        con_pocos = self.consultas(3)
        self.abrir(6, 24)
        con_muchos = self.consultas(3)
        self.assertLessEqual(con_muchos - con_pocos, 2,
                             f'con 6 casos {con_pocos} consultas y con 24, {con_muchos}: crecen con los casos')

    def test_la_pagina_no_pregunta_por_facturas_fila_por_fila(self):
        """Antes cada fila de la página hacía su consulta de «ya compró» (100 filas = 100 consultas)."""
        self.abrir(0, 12)
        original = type(self.Caso)._ya_compro
        with patch.object(type(self.Caso), '_ya_compro', autospec=True, side_effect=original) as pregunta:
            filas = self.gerencia_za.za_cola('todos', limite=12)['casos']
        self.assertEqual(len(filas), 12)
        self.assertEqual(pregunta.call_count, 0, 'la página trae quién ya compró de golpe')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoQueSePreguntaDeGolpeEsLoMismo(CasosDeLaCola):

    def factura(self, partner, pagar=True, tipo='out_invoice'):
        factura = self.env['account.move'].create({
            'move_type': tipo, 'partner_id': partner.id, 'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({'name': 'Cama', 'quantity': 1, 'price_unit': 100.0,
                                                 'tax_ids': [Command.clear()]})]})
        factura.action_post()
        if pagar:
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids,
            ).create({'payment_date': factura.invoice_date})._create_payments()
        return factura

    def casos_de_todos_los_colores(self):
        pago = self.caso('Pago Su Factura', CRM.CALIENTE)
        debe = self.caso('Le Falta Pagar', CRM.CALIENTE)
        borrador = self.caso('Factura Sin Publicar', CRM.CALIENTE)
        de_empresa = self.caso('Contacto De Empresa', CRM.CALIENTE)
        baja = self.caso('Pidio Que No', CRM.CALIENTE)
        nada = self.caso('Nunca Compro', CRM.CALIENTE)
        self.factura(pago.partner_id)
        self.factura(debe.partner_id, pagar=False)
        self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': borrador.partner_id.id,
            'invoice_line_ids': [Command.create({'name': 'Cama', 'quantity': 1, 'price_unit': 100.0})]})
        empresa = self.env['res.partner'].create({'name': 'Mueblera Cliente', 'is_company': True})
        de_empresa.sudo().partner_id.parent_id = empresa
        self.factura(empresa)
        baja.partner_id.sudo().dcasa_no_contactar = True
        return pago | debe | borrador | de_empresa | baja | nada

    def test_quien_ya_compro_de_golpe_da_lo_mismo_que_preguntar_caso_por_caso(self):
        casos = self.casos_de_todos_los_colores()
        memoria = {}
        casos._za_precargar_la_pagina(memoria)
        esperado = {}
        for caso in casos:
            esperado[caso.partner_id.id] = caso._ya_compro()
            self.assertEqual(memoria[('compro', caso.partner_id.id)], esperado[caso.partner_id.id],
                             caso.partner_id.name)
        self.assertEqual(sorted(caso.partner_id.name for caso in casos if esperado[caso.partner_id.id]),
                         ['Contacto De Empresa', 'Pago Su Factura'], 'la prueba tiene quienes compraron y quienes no')

    def test_el_estado_de_contacto_de_la_pagina_es_el_de_cada_caso_por_separado(self):
        casos = self.casos_de_todos_los_colores()
        juntos = casos._estado_de_contacto()
        for caso in casos:
            self.assertEqual(juntos[caso.id], caso._estado_de_contacto()[caso.id], caso.partner_id.name)
        motivos = {caso.partner_id.name: juntos[caso.id][1] for caso in casos}
        self.assertIn('ya es cliente', motivos['Pago Su Factura'])
        self.assertIn('ya es cliente', motivos['Contacto De Empresa'])
        self.assertIn('pidió que no le escribamos', motivos['Pidio Que No'])
        self.assertEqual(motivos['Nunca Compro'], '')
        self.assertEqual(motivos['Le Falta Pagar'], '')

    def test_la_cola_le_dice_a_cada_fila_si_se_le_puede_escribir_como_siempre(self):
        casos = self.casos_de_todos_los_colores()
        filas = {f['id']: f for f in self.gerencia_za.za_cola('todos', limite=50)['casos']}
        for caso in casos:
            esperado = caso._estado_de_contacto()[caso.id]
            self.assertEqual(filas[caso.id]['contacto']['se_puede'], esperado[0], caso.partner_id.name)
            self.assertEqual(filas[caso.id]['contacto']['por_que_no'], esperado[1], caso.partner_id.name)

    def test_con_la_regla_de_quien_ya_compro_cambiada_se_pregunta_caso_por_caso(self):
        """Si alguien reemplaza ``_dcasa_conv_ya_compro`` (otro módulo, una prueba), ni un caso suelto ni la página se
        saltan su regla."""
        solo = self.caso('Parchado', CRM.CALIENTE)
        with patch.object(type(solo.partner_id), '_dcasa_conv_ya_compro', return_value=True):
            se_puede, por_que, __ = solo._estado_de_contacto()[solo.id]
        self.assertFalse(se_puede)
        self.assertIn('compr', por_que)
        otro = self.caso('Parchado Dos', CRM.CALIENTE)
        with patch.object(type(solo.partner_id), '_dcasa_conv_ya_compro', return_value=True):
            juntos = (solo | otro)._estado_de_contacto()
        self.assertEqual([juntos[solo.id][0], juntos[otro.id][0]], [False, False], 'también con varios casos')
