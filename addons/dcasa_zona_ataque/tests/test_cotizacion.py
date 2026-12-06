"""Cotizar desde la Zona: buscar productos (con existencias reales), armar y actualizar la cotización de borrador, el
tope de descuento PROPIO de la Zona, los combos que ya existen, el envío de la calculadora y quién puede qué."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_envios.tests.common import importar
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestBuscarProductos(CierreCase):

    def test_trae_el_precio_con_itbms_y_las_existencias_reales_como_numero(self):
        busqueda = self.za.za_buscar_productos('cama cierre')
        (cama,) = [p for p in busqueda['productos'] if p['nombre'] == 'CAMA CIERRE DE PRUEBA']
        self.assertEqual(cama['producto_id'], self.cama.id)
        self.assertEqual((cama['precio'], cama['precio_texto']), (300.0, '$300.00 + ITBMS'))
        self.assertEqual(cama['existencias'], 5, 'el número real, para la persona')
        self.assertIsInstance(cama['existencias'], int)
        self.assertIn(cama['disponibilidad'], ('disponible', 'pocas'))
        self.assertTrue(cama['publicado'] and not cama['es_combo'])
        self.assertEqual(busqueda['encontrados'], busqueda['mostrados'])

    def test_lo_reservado_no_cuenta_y_lo_agotado_dice_cero(self):
        agotado = self.za.za_buscar_productos('mesa agotada')['productos'][0]
        self.assertEqual((agotado['existencias'], agotado['disponibilidad']), (0, 'agotado'))
        orden = self.cotizada(self.caso_de_persona()[3], (self.colchon, 1))
        self.confirmada(orden)
        colchon = self.za.za_buscar_productos('colchon cierre')['productos'][0]
        self.assertEqual(colchon['existencias'], 1, 'de 2, uno ya está reservado por la venta confirmada')

    def test_un_producto_sin_control_de_inventario_no_trae_numero(self):
        lampara = self.za.za_buscar_productos('lampara sin control')['productos'][0]
        self.assertIsNone(lampara['existencias'])

    def test_tambien_encuentra_lo_que_se_vende_sin_estar_publicado(self):
        self.servicio_libre.product_tmpl_id.is_published = False
        fila = self.za.za_buscar_productos('lampara sin control')['productos'][0]
        self.assertFalse(fila['publicado'])
        self.assertEqual(fila['precio_texto'], '$50.00 + ITBMS')

    def test_valida_lo_que_se_pide(self):
        for texto in ('', '   ', None, 7, '!!'):
            with self.assertRaises(UserError, msg=repr(texto)):
                self.za.za_buscar_productos(texto)
        for limite in (0, -1, True, 'tres', 41):
            with self.assertRaises(UserError, msg=repr(limite)):
                self.za.za_buscar_productos('cama', limite)
        self.assertEqual(len(self.za.za_buscar_productos('cierre de prueba', 1)['productos']), 1)

    def test_lo_buscan_la_persona_el_agente_y_gerencia_pero_no_una_vendedora(self):
        for usuario in (self.persona, self.agente, self.gerente):
            self.assertTrue(self.Caso.with_user(usuario).za_buscar_productos('cama cierre')['productos'], usuario.name)
        for usuario in (self.vendedora, self.interno, self.caja):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_buscar_productos('cama cierre')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCotizar(CierreCase):

    def test_crea_la_cotizacion_de_borrador_del_caso_con_los_precios_del_catalogo(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas((self.cama, 2), self.colchon))
        orden = self.env['sale.order'].browse(datos['id'])
        self.assertEqual((orden.state, orden.partner_id, orden.dcasa_za_caso_id, orden.opportunity_id),
                         ('draft', partner, caso, lead))
        self.assertEqual(orden.user_id, self.persona, 'queda a nombre de la persona del caso')
        self.assertEqual([(lin.product_id, lin.product_uom_qty, lin.price_unit) for lin in orden.order_line],
                         [(self.cama, 2.0, 300.0), (self.colchon, 1.0, 200.0)])
        self.assertEqual((datos['subtotal'], datos['total']), (800.0, self.con_itbms(800)), 'el ITBMS se suma al total')
        self.assertEqual(datos['lineas'][0]['precio_unitario_texto'], '$300.00 + ITBMS')
        self.assertEqual((datos['estado'], datos['reenviar']), ('draft', False))
        self.assertEqual([f['producto_id'] for f in datos['lineas']], [self.cama.id, self.colchon.id])
        self.assertEqual(self.eventos(caso, 'nota').mapped('canal'), ['pantalla'])

    def test_el_nucleo_la_ve_como_la_cotizacion_abierta_del_caso(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.cama, 2))
        caso.invalidate_recordset()
        self.assertEqual(caso.cotizacion_id, orden)
        self.assertEqual((caso.cotizacion_total, caso.cotizacion_cantidad), (self.con_itbms(600), 2.0))
        self.assertEqual(caso.etapa, 'cotizado', 'cotizar sube el embudo')
        self.assertEqual(self.za.za_tarjeta(caso.id)['cotizacion']['numero'], orden.name)
        # Si la cotización vence, el núcleo ya no la cuenta como abierta (y deja de ser «cotizacion abierta»).
        orden.validity_date = fields.Date.today() - timedelta(days=1)
        caso.invalidate_recordset()
        self.assertFalse(caso.cotizacion_id)

    def test_cotizar_otra_vez_actualiza_la_misma_cotizacion(self):
        _p, _c, _l, caso = self.caso_de_persona()
        primera = self.za.za_cotizar(caso.id, self.lineas(self.cama))
        segunda = self.za.za_cotizar(caso.id, self.lineas((self.colchon, 3)))
        self.assertEqual(primera['id'], segunda['id'])
        orden = self.env['sale.order'].browse(segunda['id'])
        self.assertEqual([(lin.product_id, lin.product_uom_qty) for lin in orden.order_line],
                         [(self.colchon, 3.0)], 'las líneas son la lista completa que se mandó')
        self.assertEqual(self.env['sale.order'].search_count([('dcasa_za_caso_id', '=', caso.id)]), 1)

    def test_no_toca_las_cotizaciones_de_otros_ni_las_confirmadas(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        ajena = self.cotizacion(partner, lead)
        propia = self.cotizada(caso)
        self.assertNotEqual(ajena, propia, 'la cotización de la vendedora no se pisa: la Zona arma la suya')
        self.assertEqual(ajena.order_line.product_id, self.producto)
        self.confirmada(propia)
        nueva = self.za.za_cotizar(caso.id, self.lineas(self.colchon))
        self.assertNotEqual(nueva['id'], propia.id, 'una venta confirmada no se cambia: se arma otra cotización')
        with self.assertRaisesRegex(UserError, 'confirmada|ya no se puede'):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), orden_id=propia.id)
        otro_partner, _c2, _l2, otro_caso = self.caso_de_persona('Otra Cliente', '61010002')
        with self.assertRaisesRegex(UserError, 'otro caso'):
            self.za.za_cotizar(otro_caso.id, self.lineas(self.cama), orden_id=nueva['id'])

    def test_el_precio_nunca_se_pone_a_mano(self):
        _p, _c, _l, caso = self.caso_de_persona()
        for clave in ('precio', 'price_unit', 'precio_unitario', 'price'):
            linea = {'producto_id': self.cama.id, 'cantidad': 1, clave: 1.0}
            with self.assertRaisesRegex(UserError, 'precio sale del catálogo'):
                self.za.za_cotizar(caso.id, [linea])
        with self.assertRaisesRegex(UserError, 'no entiendo'):
            self.za.za_cotizar(caso.id, [{'producto_id': self.cama.id, 'cantidad': 1, 'cosa': 1}])
        self.assertFalse(self.env['sale.order'].search_count([('dcasa_za_caso_id', '=', caso.id)]))

    def test_valida_cada_linea(self):
        _p, _c, _l, caso = self.caso_de_persona()
        malas = ([], None, 'no', [5], [{'cantidad': 1}], [{'producto_id': 'x', 'cantidad': 1}],
                 [{'producto_id': self.cama.id, 'cantidad': 0}], [{'producto_id': self.cama.id, 'cantidad': 1000}],
                 [{'producto_id': self.cama.id, 'cantidad': True}], [{'producto_id': 999999999, 'cantidad': 1}],
                 [{'producto_id': self.cama.id, 'cantidad': 1}] * 21)
        for lineas in malas:
            with self.assertRaises(UserError, msg=repr(lineas)[:60]):
                self.za.za_cotizar(caso.id, lineas)
        with self.assertRaises(UserError):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), nota=5)
        with self.assertRaises(UserError):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), envio='Villa Lucre')
        with self.assertRaises(UserError):
            self.za.za_cotizar(True, self.lineas(self.cama))
        self.cama.sale_ok = False
        with self.assertRaisesRegex(UserError, 'no se puede cotizar'):
            self.za.za_cotizar(caso.id, self.lineas(self.cama))

    def test_avisa_si_pide_mas_de_lo_que_hay_sin_impedirlo(self):
        _p, _c, _l, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas((self.colchon, 5)))
        self.assertTrue(any('solo hay 2' in aviso for aviso in datos['avisos']), datos['avisos'])
        self.assertEqual(datos['lineas'][0]['existencias'], 2)

    def test_la_nota_queda_como_nota_interna_del_pedido(self):
        _p, _c, _l, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), nota='  Pidió entrega   el sábado ')
        orden = self.env['sale.order'].browse(datos['id'])
        notas = orden.message_ids.filtered(lambda m: 'Pidió entrega el sábado' in (m.body or ''))
        self.assertTrue(notas)
        self.assertFalse(orden.note and 'sábado' in orden.note, 'no sale impresa en el PDF del cliente')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElTopeDeLaZona(CierreCase):

    def test_sin_tope_configurado_ningun_descuento(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.assertIsNone(self.env['dcasa.za.ajustes'].obtener().descuento_maximo())
        with self.assertRaisesRegex(UserError, 'no tiene descuento autorizado'):
            self.cotizada(caso, descuento=1)
        orden = self.cotizada(caso, descuento=0)
        self.assertEqual(orden.order_line.discount, 0.0)

    def test_con_tope_deja_hasta_el_tope_y_rechaza_lo_que_pasa(self):
        self.tope(8)
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, descuento=8)
        self.assertEqual(orden.order_line.discount, 8.0)
        self.assertEqual(orden.amount_untaxed, 276.0, '$300 con 8 %')
        for pedido in (8.01, 9, 50, 100):
            with self.assertRaisesRegex(UserError, 'máximo de la Zona es 8'):
                self.cotizada(caso, descuento=pedido)
        for raro in (-1, 101, True, 'mucho', float('nan'), float('inf'), [5]):
            with self.assertRaises(UserError, msg=repr(raro)):
                self.cotizada(caso, descuento=raro)
        self.assertEqual(orden.order_line.discount, 8.0, 'lo rechazado no cambió la cotización')

    def test_el_tope_aplica_por_cada_linea_y_tambien_a_los_agentes_y_a_gerencia(self):
        self.tope(5)
        _p, _c, _l, caso = self.caso_de_persona()
        lineas = [{'producto_id': self.cama.id, 'cantidad': 1, 'descuento_pct': 5},
                  {'producto_id': self.colchon.id, 'cantidad': 1, 'descuento_pct': 6}]
        for usuario in (self.persona, self.agente, self.gerente):
            with self.assertRaisesRegex(UserError, 'máximo de la Zona', msg=usuario.name):
                self.Caso.with_user(usuario).za_cotizar(caso.id, lineas)

    def test_tambien_vale_por_el_camino_normal_de_ventas(self):
        """La persona de la Zona es también vendedora: el tope de las vendedoras (10 %) no le abre más descuento en una
        venta de la Zona. Gerencia sí lo cambia (no tiene tope)."""
        self.tope(5)
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, descuento=5)
        linea = orden.order_line.with_user(self.persona)
        linea.write({'discount': 4})
        with self.assertRaisesRegex(ValidationError, 'descuento máximo es 5'), self.env.cr.savepoint():
            linea.write({'discount': 7})
        self.env.invalidate_all()
        self.assertEqual(orden.order_line.discount, 4.0)
        orden.order_line.with_user(self.gerente).write({'discount': 12})
        self.assertEqual(orden.order_line.discount, 12.0)

    def test_sin_tope_la_persona_no_rebaja_una_venta_de_la_zona_por_ventas(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        with self.assertRaisesRegex(ValidationError, 'descuento máximo es 0'):
            orden.order_line.with_user(self.persona).write({'discount': 1})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCombos(CierreCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        grupos = cls.env['product.combo'].create([
            {'name': 'Cama', 'combo_item_ids': [(0, 0, {'product_id': cls.cama.id})]},
            {'name': 'Colchón', 'combo_item_ids': [(0, 0, {'product_id': cls.colchon.id})]}])
        cls.combo = cls.env['product.template'].create({
            'name': 'COMBO CIERRE DE PRUEBA', 'type': 'combo', 'list_price': 450.0, 'sale_ok': True,
            'taxes_id': [(6, 0, cls.itbms.ids)], 'combo_ids': [(6, 0, grupos.ids)]})
        cls.otro_colchon = cls.env['product.product'].create({
            'name': 'COLCHON OTRO DE PRUEBA', 'type': 'consu', 'list_price': 230.0, 'sale_ok': True,
            'taxes_id': [(6, 0, cls.itbms.ids)]})
        cls.combo_a_elegir = cls.env['product.template'].create({
            'name': 'COMBO A ELEGIR DE PRUEBA', 'type': 'combo', 'list_price': 500.0, 'sale_ok': True,
            'taxes_id': [(6, 0, cls.itbms.ids)], 'combo_ids': [(6, 0, cls.env['product.combo'].create([
                {'name': 'Colchón a elegir', 'combo_item_ids': [
                    (0, 0, {'product_id': cls.colchon.id}), (0, 0, {'product_id': cls.otro_colchon.id})]},
            ]).ids)]})

    def test_un_combo_que_ya_existe_entra_con_sus_piezas(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.combo.product_variant_id, 1))
        productos = orden.order_line.mapped('product_id')
        self.assertEqual(productos[0], self.combo.product_variant_id)
        self.assertEqual(set(productos[1:].ids), {self.cama.id, self.colchon.id})
        datos = self.za.za_cotizar(caso.id, self.lineas(self.combo.product_variant_id), orden_id=orden.id)
        self.assertTrue(any(fila['es_combo'] for fila in datos['lineas']))
        self.assertEqual(sum(1 for fila in datos['lineas'] if fila['es_pieza']), 2)
        self.assertEqual(len(orden.order_line), 3, 'cotizar otra vez lo rearma, no lo duplica')

    def test_un_combo_con_opciones_pide_escoger_y_con_la_eleccion_entra(self):
        _p, _c, _l, caso = self.caso_de_persona()
        variante = self.combo_a_elegir.product_variant_id
        with self.assertRaisesRegex(UserError, 'hay que escoger'):
            self.za.za_cotizar(caso.id, [{'producto_id': variante.id, 'cantidad': 1}])
        grupo = self.combo_a_elegir.combo_ids
        datos = self.za.za_cotizar(caso.id, [{'producto_id': variante.id, 'cantidad': 1,
                                              'elecciones': {grupo.id: self.otro_colchon.id}}])
        orden = self.env['sale.order'].browse(datos['id'])
        self.assertIn(self.otro_colchon, orden.order_line.product_id)
        for mala in ('x', {'a': 'b'}, [1]):
            with self.assertRaises(UserError, msg=repr(mala)):
                self.za.za_cotizar(caso.id, [{'producto_id': variante.id, 'cantidad': 1, 'elecciones': mala}])

    def test_el_precio_de_un_combo_no_se_cambia_a_mano_pero_si_se_rebaja_dentro_del_tope(self):
        self.tope(10)
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.combo.product_variant_id, 1), descuento=10)
        self.assertEqual(orden.order_line[0].discount, 10.0)
        with self.assertRaisesRegex(UserError, 'precio sale del catálogo'):
            self.za.za_cotizar(caso.id, [{'producto_id': self.combo.product_variant_id.id, 'cantidad': 1,
                                          'precio': 1}])

    def test_quitar_un_combo_se_lleva_sus_piezas_y_una_pieza_sola_no_se_quita(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.combo.product_variant_id, 1), (self.cama, 1))
        pieza = orden.order_line.filtered('combo_item_id')[:1]
        with self.assertRaisesRegex(UserError, 'pieza de un combo'):
            self.za.za_quitar_linea(caso.id, pieza.id)
        cabeza = orden.order_line.filtered(lambda lin: lin.product_id == self.combo.product_variant_id)
        datos = self.za.za_quitar_linea(caso.id, cabeza.id)
        self.assertEqual(orden.order_line.product_id, self.cama)
        self.assertEqual([f['producto_id'] for f in datos['lineas']], [self.cama.id])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestQuitarLinea(CierreCase):

    def test_quita_una_linea_y_devuelve_la_cotizacion(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.cama, 1), (self.colchon, 1))
        colchon = orden.order_line.filtered(lambda lin: lin.product_id == self.colchon)
        datos = self.za.za_quitar_linea(caso.id, colchon.id)
        self.assertEqual(orden.order_line.product_id, self.cama)
        self.assertEqual(datos['total'], self.con_itbms(300))
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'Quitó' in e.detalle))

    def test_no_quita_lineas_de_otras_cotizaciones_ni_de_ventas_confirmadas(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        ajena = self.cotizacion(partner, lead)
        with self.assertRaisesRegex(UserError, 'no la armó la Zona'):
            self.za.za_quitar_linea(caso.id, ajena.order_line.id)
        propia = self.confirmada(self.cotizada(caso))
        with self.assertRaisesRegex(UserError, 'ya no se puede cambiar'):
            self.za.za_quitar_linea(caso.id, propia.order_line.id)
        for malo in (0, True, 'x', 99999999):
            with self.assertRaises(UserError, msg=repr(malo)):
                self.za.za_quitar_linea(caso.id, malo)
        with self.assertRaises(UserError):
            self.za.za_quitar_linea(caso.id, ajena.order_line.id, orden_id=propia.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnvio(CierreCase):

    def test_cotiza_el_envio_con_la_calculadora_y_lo_suma(self):
        self.con_tarifa_aprobada()
        _p, _c, _l, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': 'Costa Inventada'})
        self.assertTrue(datos['envio']['agregado'])
        self.assertEqual((datos['envio']['estado'], datos['envio']['envio_normal_texto']), ('precio', '$45'))
        orden = self.env['sale.order'].browse(datos['id'])
        envio = orden.order_line.filtered('is_delivery')
        self.assertEqual(envio.mapped('dcasa_envio_lugar_id.name'), ['Costa Inventada'])
        self.assertIn('45', datos['envio_cotizado']['total_envio_texto'])
        # Cotizar de nuevo (otras líneas) conserva el envío.
        otra = self.za.za_cotizar(caso.id, self.lineas((self.cama, 2)))
        self.assertTrue(otra['envio_cotizado'], 'el envío se queda')

    def test_con_el_id_del_lugar_y_quitarlo(self):
        self.con_tarifa_aprobada()
        _p, _c, _l, caso = self.caso_de_persona()
        lugar = self.env['dcasa.envio.lugar'].search([('name', '=', 'Villa Prueba')], limit=1)
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar_id': lugar.id})
        self.assertTrue(datos['envio']['agregado'])
        quitado = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'quitar': True})
        self.assertEqual(quitado['envio']['estado'], 'quitado')
        self.assertFalse(self.env['sale.order'].browse(quitado['id']).order_line.filtered('is_delivery'))

    def test_un_lugar_que_no_esta_claro_no_es_un_error_y_la_cotizacion_se_guarda(self):
        self.con_tarifa_aprobada()
        _p, _c, _l, caso = self.caso_de_persona()
        varios = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': 'ensayo'})
        self.assertEqual((varios['envio']['agregado'], varios['envio']['estado']), (False, 'varios'))
        self.assertGreater(len(varios['envio']['opciones']), 1)
        self.assertTrue(varios['id'], 'la cotización quedó guardada')
        no_esta = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': 'Atlantida Perdida'})
        self.assertEqual((no_esta['envio']['agregado'], no_esta['envio']['estado']), (False, 'no_encontrado'))
        with self.assertRaises(UserError):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': '   '})
        with self.assertRaises(UserError):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar_id': 999999999})

    def test_sin_tarifa_aprobada_no_hay_precio_de_envio(self):
        importar(self.env, self.gerencia)   # cargada pero sin aprobar
        _p, _c, _l, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': 'Costa Inventada'})
        self.assertEqual((datos['envio']['agregado'], datos['envio']['estado']), (False, 'en_revision'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestQuienCotiza(CierreCase):

    def test_el_agente_cotiza_y_la_cotizacion_cuenta_para_la_persona_del_caso(self):
        _p, _c, _l, caso = self.caso_de_persona()
        datos = self.Caso.with_user(self.agente).za_cotizar(caso.id, self.lineas(self.cama))
        orden = self.env['sale.order'].browse(datos['id'])
        self.assertEqual(orden.user_id, self.persona, 'lo que cierra un agente cuenta para la persona')
        self.assertEqual(self.eventos(caso, 'nota').mapped('canal'), ['mcp'])

    def test_gerencia_cotiza_y_el_resto_no(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.Caso.with_user(self.gerente).za_cotizar(caso.id, self.lineas(self.cama))
        for usuario in (self.vendedora, self.interno, self.portal, self.caja):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_cotizar(caso.id, self.lineas(self.cama))
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_quitar_linea(caso.id, 1)

    def test_no_cotiza_un_caso_cerrado_ni_uno_ajeno_con_turno(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.za.za_tomar(caso.id)
        with self.assertRaisesRegex(UserError, 'Lo atiende Pamela Zona'):
            self.Caso.with_user(self.persona2).za_cotizar(caso.id, self.lineas(self.cama))
        caso._terminar('perdido', motivo='no_le_interesa')
        with self.assertRaisesRegex(UserError, 'cerrado'):
            self.za.za_cotizar(caso.id, self.lineas(self.cama))

    def test_un_agente_no_cotiza_donde_una_persona_ya_tiene_el_caso(self):
        _p, _c, _l, caso = self.caso_de_persona()
        caso.sudo().write({'espera_persona': True})
        with self.assertRaisesRegex(UserError, 'espera a una persona'):
            self.Caso.with_user(self.agente).za_cotizar(caso.id, self.lineas(self.cama))
