"""Brian y las existencias por variante (aprobado por la dueña): ``ver_existencias_por_variante``.

Lo mismo que la lista de Productos con el interruptor «Existencias: Por variante» (dcasa_interfaz): cuánto hay de cada
medida o color, con las cifras de ``product.template._dcasa_existencias_por_variante`` (dcasa_catalogo), también por
MCP.
"""
import json
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


class DatosConMedidas:
    """Una cama con tres medidas (9 + 1 + 0 = 10), una mesa de una sola variante y un servicio con medidas."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tamano = cls.env['product.attribute'].create({'name': 'Brianzeta tamaño', 'create_variant': 'always'})
        Valor = cls.env['product.attribute.value']
        # Creadas al revés de su orden: Brian las dice en el orden de la tienda (la secuencia), no por código.
        king = Valor.create({'name': 'King', 'attribute_id': tamano.id, 'sequence': 30})
        queen = Valor.create({'name': 'Queen', 'attribute_id': tamano.id, 'sequence': 20})
        twin = Valor.create({'name': 'Twin', 'attribute_id': tamano.id, 'sequence': 10})
        cls.categoria = cls.env['product.category'].create({'name': 'Brianzeta Camas'})
        cls.otra_categoria = cls.env['product.category'].create({'name': 'Brianzeta Mesas'})
        cls.cama = cls.env['product.template'].create({
            'name': 'BRIANZETA CAMA POR MEDIDA', 'type': 'consu', 'is_storable': True, 'list_price': 245.0,
            'categ_id': cls.categoria.id,
            'attribute_line_ids': [Command.create({
                'attribute_id': tamano.id, 'value_ids': [Command.set((king | queen | twin).ids)]})]})
        variantes = {v.product_template_attribute_value_ids.name: v for v in cls.cama.product_variant_ids}
        for nombre, codigo in (('Twin', 'BRZ-CAM-T'), ('Queen', 'BRZ-CAM-Q'), ('King', 'BRZ-CAM-K')):
            variantes[nombre].default_code = codigo
        cls.mesa = cls.env['product.template'].create({
            'name': 'BRIANZETA MESA UNA VARIANTE', 'type': 'consu', 'is_storable': True, 'list_price': 120.0,
            'default_code': 'BRZ-MES-1', 'categ_id': cls.otra_categoria.id})
        cls.servicio = cls.env['product.template'].create({
            'name': 'BRIANZETA ARMADO CON MEDIDAS', 'type': 'service', 'list_price': 15.0,
            'attribute_line_ids': [Command.create({
                'attribute_id': tamano.id, 'value_ids': [Command.set((queen | king).ids)]})]})
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(variantes['Queen'], ubicacion, 9)
        Quant._update_available_quantity(variantes['King'], ubicacion, 1)
        Quant._update_available_quantity(cls.mesa.product_variant_id, ubicacion, 7)


@tagged('post_install', '-at_install')
class TestExistenciasPorVarianteBrian(DatosConMedidas, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = new_test_user(cls.env, login='brian_var_vendedora', groups='dcasa_base.group_vendedora')

    def datos(self, argumentos):
        respuesta = self.env['brian.herramientas'].with_user(self.vendedora).ejecutar(
            'ver_existencias_por_variante', argumentos)
        self.assertTrue(respuesta.get('ok'), respuesta)
        return respuesta['datos']

    def test_es_de_lectura_y_la_ve_la_vendedora(self):
        especificacion = self.env['brian.herramientas']._todas()['ver_existencias_por_variante']
        self.assertEqual((especificacion['nivel'], especificacion['categoria']), ('lectura', 'catalogo'))
        self.assertFalse(especificacion['agentes'], 'a los agentes de IA no se les abre sin decirlo')
        nombres = {h['name'] for h in self.env['brian.herramientas'].with_user(self.vendedora).catalogo()}
        self.assertIn('ver_existencias_por_variante', nombres)

    def test_diez_son_nueve_mas_una(self):
        datos = self.datos({'producto': 'Brianzeta cama'})
        self.assertEqual(datos['encontrados'], 1)
        cama = datos['productos'][0]
        self.assertEqual(cama['producto'], 'BRIANZETA CAMA POR MEDIDA')
        self.assertEqual(cama['existencias_total'], 10)
        self.assertEqual(self.cama.dcasa_stock, 10, 'lo mismo que la columna Stock de la lista')
        self.assertEqual(cama['variantes'], [
            {'variante': 'Twin', 'codigo': 'BRZ-CAM-T', 'existencias': 0},
            {'variante': 'Queen', 'codigo': 'BRZ-CAM-Q', 'existencias': 9},
            {'variante': 'King', 'codigo': 'BRZ-CAM-K', 'existencias': 1},
        ], 'en el orden de las medidas de la tienda, con lo que hay de cada una')
        self.assertEqual(cama['sin_existencias'], ['Twin'])
        self.assertNotIn('precio', json.dumps(datos), 'solo unidades: los precios los dice ver_producto')

    def test_con_un_pedido_confirmado_dice_lo_apartado_y_lo_libre(self):
        cliente = self.env['res.partner'].create({'name': 'BRIANZETA CLIENTE APARTA'})
        queen = self.cama.product_variant_ids.filtered(lambda v: v.default_code == 'BRZ-CAM-Q')
        orden = self.env['sale.order'].create({'partner_id': cliente.id, 'order_line': [
            Command.create({'product_id': queen.id, 'product_uom_qty': 2})]})
        orden.action_confirm()
        cama = self.datos({'producto': 'Brianzeta cama'})['productos'][0]
        self.assertEqual([(v['variante'], v['existencias'], v['apartado'], v['libre']) for v in cama['variantes']],
                         [('Twin', 0, 0, 0), ('Queen', 9, 2, 7), ('King', 1, 0, 1)])

    def test_por_el_codigo_de_una_medida_dice_el_producto_entero(self):
        datos = self.datos({'producto': 'BRZ-CAM-K'})
        self.assertEqual([v['variante'] for v in datos['productos'][0]['variantes']], ['Twin', 'Queen', 'King'])

    def test_una_sola_variante_o_sin_inventario_lo_dice(self):
        mesa = self.datos({'producto': 'BRZ-MES-1'})['productos'][0]
        self.assertEqual(mesa['existencias'], 7)
        self.assertNotIn('variantes', mesa)
        self.assertIn('una sola variante', mesa['nota'])
        servicio = self.datos({'producto': 'Brianzeta armado'})['productos'][0]
        self.assertNotIn('variantes', servicio)
        self.assertIn('No controla inventario', servicio['nota'])

    def test_sin_producto_trae_solo_los_que_tienen_variantes(self):
        datos = self.datos({'categoria': 'Brianzeta Camas'})
        self.assertEqual([p['producto'] for p in datos['productos']], ['BRIANZETA CAMA POR MEDIDA'])
        self.assertEqual(datos['productos'][0]['existencias_total'], 10)
        self.assertFalse(self.datos({'categoria': 'Brianzeta Mesas'})['productos'],
                         'la mesa tiene una sola variante: no hay nada que abrir')
        todos = self.datos({'limite': 20})
        self.assertLessEqual(todos['mostrados'], 20)
        nombres = [p['producto'] for p in todos['productos']]
        self.assertNotIn('BRIANZETA ARMADO CON MEDIDAS', nombres, 'sin inventario no entra')
        self.assertNotIn('BRIANZETA MESA UNA VARIANTE', nombres)


@tagged('post_install', '-at_install')
class TestExistenciasPorVarianteMCP(DatosConMedidas, HttpCase):
    """Por MCP, con la clave de API de la persona: la misma herramienta y las mismas cifras."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.usuario = new_test_user(cls.env, login='brian_var_mcp', groups='dcasa_base.group_vendedora')
        cls.clave = cls.env['res.users.apikeys'].with_user(cls.usuario).sudo()._generate(
            'brian', 'Cliente MCP de variantes', fields.Datetime.now() + timedelta(days=1))

    def rpc(self, metodo, params):
        respuesta = self.url_open('/brian/mcp', data=json.dumps({
            'jsonrpc': '2.0', 'id': 1, 'method': metodo, 'params': params}), headers={
            'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
            'Authorization': f'Bearer {self.clave}'})
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.json()['result']

    def test_por_mcp(self):
        herramientas = {h['name']: h for h in self.rpc('tools/list', {})['tools']}
        herramienta = herramientas['ver_existencias_por_variante']
        self.assertTrue(herramienta['annotations']['readOnlyHint'])
        self.assertFalse(herramienta['annotations']['destructiveHint'])
        resultado = self.rpc('tools/call', {'name': 'ver_existencias_por_variante',
                                            'arguments': {'producto': 'BRZ-CAM-Q'}})
        self.assertFalse(resultado['isError'], resultado)
        cama = resultado['structuredContent']['productos'][0]
        self.assertEqual([(v['variante'], v['existencias']) for v in cama['variantes']],
                         [('Twin', 0), ('Queen', 9), ('King', 1)])
