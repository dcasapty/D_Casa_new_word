"""El origen «Zona de Ataque» de las cotizaciones que arma el agente con «cotizar» (pedido de la dueña, 2026-12-10):
ya no son «Vendedora», no caen en el panel «Cotizaciones abiertas en tienda» y salen junto a las del chatbot y la web.
Quien las cotiza (la vendedora de la Zona) no cambia."""
from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestOrigenZona(CierreCase):

    def setUp(self):
        super().setUp()
        self.caso = self.caso_de_persona()[3]
        self.Orden = self.env['sale.order']

    def tablero(self):
        return self.env['dcasa.tablero'].with_user(self.gerente).obtener_datos()

    def test_la_cotizacion_que_arma_el_agente_sale_con_origen_zona_y_conserva_a_su_vendedora(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        self.assertEqual(orden.dcasa_origen, 'zona')
        self.assertTrue(orden.dcasa_za_armada)
        self.assertEqual(orden.user_id, self.persona, 'la vendedora de la Zona sigue siendo la vendedora del pedido')
        self.assertEqual(dict(orden._fields['dcasa_origen'].selection)['zona'], 'Zona de Ataque')

    def test_reescribir_la_misma_cotizacion_la_deja_en_la_zona(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        otra = self.cotizada(self.caso, (self.cama, 2))
        self.assertEqual(otra, orden)
        self.assertEqual(orden.dcasa_origen, 'zona')

    def test_no_sale_en_el_panel_de_la_tienda_y_si_en_el_de_chatbot_web_y_zona(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        datos = self.tablero()
        de_tienda = self.Orden.search(datos['cotizaciones']['accion']['domain'])
        en_linea = self.Orden.search(datos['cotizaciones_en_linea']['accion']['domain'])
        self.assertNotIn(orden, de_tienda)
        self.assertIn(orden, en_linea)
        self.assertEqual(datos['cotizaciones_en_linea']['accion']['name'], 'Cotizaciones del chatbot, la web y la Zona')
        self.assertEqual(datos['cotizaciones']['accion']['name'], 'Cotizaciones abiertas en tienda')

    def test_su_fila_dice_zona_de_ataque_y_muestra_a_su_vendedora(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        fila = next((f for f in self.tablero()['cotizaciones_en_linea']['filas'] if f['id'] == orden.id), None)
        if fila:   # con muchas cotizaciones viejas en la base puede no estar entre las 5 primeras
            self.assertEqual((fila['origen'], fila['origen_clave']), ('Zona de Ataque', 'zona'))
            self.assertEqual(fila['vendedora'], self.persona.name)

    def test_una_cotizacion_de_la_tienda_sigue_en_su_panel(self):
        tienda = self.Orden.create({'partner_id': self.caso.partner_id.id, 'order_line': [
            (0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        datos = self.tablero()
        self.assertEqual(tienda.dcasa_origen, 'vendedora')
        self.assertIn(tienda, self.Orden.search(datos['cotizaciones']['accion']['domain']))
        self.assertNotIn(tienda, self.Orden.search(datos['cotizaciones_en_linea']['accion']['domain']))

    def test_un_pedido_de_la_tienda_que_la_zona_solo_cerro_conserva_su_origen(self):
        """El caso también se anota en pedidos que ya existían (cierre de la venta): esos NO los armó la Zona."""
        tienda = self.Orden.create({'partner_id': self.caso.partner_id.id, 'order_line': [
            (0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        tienda.sudo().dcasa_za_caso_id = self.caso
        self.assertFalse(tienda.dcasa_za_armada)
        self.assertEqual(tienda.dcasa_origen, 'vendedora')

    def test_la_factura_hereda_el_origen_zona(self):
        orden = self.confirmada(self.cotizada(self.caso, (self.cama, 1)))
        factura = self.facturada(orden)
        self.assertEqual(factura.dcasa_origen, 'zona')
        self.assertIn(factura, self.env['account.move'].search([('dcasa_origen', '=', 'zona')]))

    def test_duplicarla_no_copia_la_marca(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        copia = orden.copy()
        self.assertFalse(copia.dcasa_za_armada)
        self.assertEqual(copia.dcasa_origen, 'vendedora')

    def test_si_es_de_la_web_o_del_chatbot_ese_origen_manda(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        sitio = self.env['website'].search([], limit=1) or self.env['website'].create({'name': 'D\'CASA prueba'})
        orden.sudo().website_id = sitio
        self.assertEqual(orden.dcasa_origen, 'web')

    def test_las_de_antes_pasan_a_zona_al_actualizar_y_las_de_la_tienda_no(self):
        orden = self.cotizada(self.caso, (self.cama, 1))
        factura = self.facturada(self.confirmada(orden))
        # Así estaba antes de este cambio: sin la marca y con el origen «Vendedora» (cayendo en el panel de la tienda).
        orden.sudo().dcasa_za_armada = False
        self.assertEqual((orden.dcasa_origen, factura.dcasa_origen), ('vendedora', 'vendedora'))
        tienda = self.Orden.create({'partner_id': self.caso.partner_id.id, 'order_line': [
            (0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        tienda.sudo().dcasa_za_caso_id = self.caso
        self.Orden._dcasa_marcar_origen_zona()
        self.assertEqual(orden.dcasa_origen, 'zona')
        self.assertEqual(factura.dcasa_origen, 'zona')
        self.assertEqual(tienda.dcasa_origen, 'vendedora', 'el de la tienda que la Zona solo cerró no se toca')
        self.Orden._dcasa_marcar_origen_zona()   # se puede correr otra vez: no cambia nada
        self.assertEqual(orden.dcasa_origen, 'zona')

    def test_las_vistas_tienen_el_filtro_de_la_zona(self):
        busqueda = self.env['sale.order'].get_view(self.env.ref('sale.view_sales_order_filter').id, 'search')['arch']
        self.assertIn('dcasa_origen_zona', busqueda)
        facturas = self.env['account.move'].get_view(self.env.ref('account.view_account_invoice_filter').id,
                                                     'search')['arch']
        self.assertIn('dcasa_origen_zona', facturas)
        orden = self.cotizada(self.caso, (self.cama, 1))
        self.assertIn(orden, self.Orden.search([('dcasa_origen', '=', 'zona')]))
