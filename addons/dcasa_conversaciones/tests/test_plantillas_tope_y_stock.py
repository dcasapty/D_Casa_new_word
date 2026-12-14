"""Plantillas del WhatsApp oficial (2026-12-14): el tope DIARIO (0 = sin tope, el de fábrica) y «Exige stock y
publicado» (la plantilla solo sale con un producto publicado en la web, a la venta y con existencias libres; su
nombre va en la variable «producto»). Ninguna prueba le habla a Meta ni al Worker de verdad."""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .test_plantillas_meta import PlantillasCase


class TopeYStockCase(PlantillasCase):

    def setUp(self):
        super().setUp()
        # Precio y tope del mes que no estorban: aquí se prueba el del día.
        self.ajustes.write({'plantillas_precio_usd': 0.01, 'plantillas_tope_mensual_usd': 75.0})
        self.destinatarios = [self.chat(f'5076002000{n}') for n in range(1, 5)]
        parche = patch.object(self.env.registry['dcasa.juan.ajustes'], '_avisar_al_equipo', autospec=True,
                              return_value=1)
        parche.start()
        self.addCleanup(parche.stop)

    def producto(self, nombre='Cama Roma Queen', publicado=True, existencias=3, a_la_venta=True):
        variante = self.env['product.product'].create({
            'name': nombre, 'type': 'consu', 'is_storable': True, 'list_price': 100.0, 'sale_ok': a_la_venta,
            'is_published': publicado})
        if existencias:
            ubicacion = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)],
                                                           limit=1).lot_stock_id
            self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': variante.id, 'location_id': ubicacion.id,
                'inventory_quantity': existencias})._apply_inventory()
        return variante.product_tmpl_id


@tagged('post_install', '-at_install')
class TestTopeDiario(TopeYStockCase):

    def test_de_fabrica_es_cero_y_no_frena(self):
        self.assertEqual(self.env['dcasa.juan.ajustes']._fields['plantillas_tope_diario'].default(self.ajustes), 0)
        self.ajustes.plantillas_tope_diario = 0
        for conv in self.destinatarios[:3]:
            self.enviar(conv)
        self.assertEqual(len(self.llamadas_a_plantilla()), 3)
        self.assertEqual(self.ajustes._plantillas_enviadas_del_dia(), 3)
        self.assertEqual(self.ajustes._plantillas_motivo_del_tope(), '')

    def test_al_llegar_al_tope_del_dia_no_sale_ninguna_mas(self):
        self.ajustes.plantillas_tope_diario = 2
        self.enviar(self.destinatarios[0])
        self.enviar(self.destinatarios[1])
        with self.assertRaisesRegex(UserError, 'plantillas de hoy'):
            self.enviar(self.destinatarios[2])
        self.assertEqual(len(self.llamadas_a_plantilla()), 2, 'la tercera no le habló al Worker')
        self.assertFalse(self.env['dcasa.mensaje'].sudo().search(
            [('conversacion_id', '=', self.destinatarios[2].id), ('plantilla_id', '!=', False)]))
        self.assertIn('tope del día', self.ajustes._plantillas_motivo_del_tope())
        self.ajustes.invalidate_recordset()
        self.assertEqual(self.ajustes.plantillas_enviadas_hoy, 2)

    def test_al_dia_siguiente_se_reanuda_y_el_mes_sigue_contando(self):
        self.ajustes.plantillas_tope_diario = 1
        self.enviar(self.destinatarios[0])
        manana = fields.Datetime.now() + timedelta(days=1, hours=1)
        self.assertEqual(self.ajustes._plantillas_enviadas_del_dia(manana), 0)
        self.assertEqual(self.ajustes._plantillas_motivo_del_tope(manana), '')
        inicio, fin = self.ajustes._plantillas_el_dia()
        self.assertEqual(fin - inicio, timedelta(days=1))
        self.assertEqual(inicio.hour, 5, 'medianoche de Panamá = 5:00 UTC')

    def test_el_tope_del_mes_sigue_mandando(self):
        self.ajustes.write({'plantillas_tope_diario': 10, 'plantillas_precio_usd': 10.0,
                            'plantillas_tope_mensual_usd': 15.0})
        self.enviar(self.destinatarios[0])
        with self.assertRaisesRegex(UserError, 'Se llegó al tope'):
            self.enviar(self.destinatarios[1])

    def test_no_acepta_negativos(self):
        with self.assertRaises(ValidationError):
            self.ajustes.plantillas_tope_diario = -1


@tagged('post_install', '-at_install')
class TestExigeStockYPublicado(TopeYStockCase):

    def setUp(self):
        super().setUp()
        self.plantilla.exige_stock_publicado = True

    def test_apagado_de_fabrica(self):
        self.assertFalse(self.env['dcasa.plantilla.meta'].new({}).exige_stock_publicado)

    def no_sale(self, patron, **datos):
        with self.assertRaisesRegex(UserError, patron):
            self.enviar(**datos)
        self.assertEqual(self.llamadas_a_plantilla(), [])
        self.assertFalse(self.env['dcasa.mensaje'].sudo().search([('plantilla_id', '!=', False)]))

    def test_sin_producto_no_sale(self):
        self.no_sale('escoge el producto')

    def test_sin_publicar_no_sale(self):
        self.no_sale('no está publicado', producto_id=self.producto(publicado=False).id)

    def test_sin_existencias_no_sale(self):
        self.no_sale('No hay existencias', producto_id=self.producto(existencias=0).id)

    def test_que_no_esta_a_la_venta_no_sale(self):
        self.no_sale('no está a la venta', producto_id=self.producto(a_la_venta=False).id)

    def test_con_existencias_y_publicado_sale_con_su_nombre(self):
        producto = self.producto('Cama Roma Queen')
        mensaje = self.enviar(producto='otra cosa', producto_id=producto.id)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        variables = self.llamadas_a_plantilla()[0].kwargs['json']['plantilla']['variables']
        self.assertEqual(variables[2], 'Cama Roma Queen', 'la variable «producto» lleva el nombre del producto')

    def test_sin_la_marca_no_se_mira_el_stock(self):
        self.plantilla.exige_stock_publicado = False
        self.enviar(producto_id=self.producto(existencias=0).id)
        self.assertEqual(len(self.llamadas_a_plantilla()), 1)
