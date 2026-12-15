"""El botón «Plantilla» de la pantalla de la Zona (2026-12-14): la persona manda una plantilla aprobada del WhatsApp
oficial con los mismos frenos que la herramienta MCP (``za_plantillas`` / ``za_enviar_plantilla``), y la herramienta
con ``producto_id`` para las plantillas que exigen stock y publicado.

El Worker de Juan va simulado: ninguna prueba le habla a Meta."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .test_plantillas_oficiales import ENVIAR, PlantillasZonaCase


class PlantillaPantallaCase(PlantillasZonaCase):

    def panel(self, usuario=None):
        return self.Caso.with_user(usuario or self.persona)

    def producto_con_stock(self, nombre='Cama Roma Queen', existencias=4, publicado=True):
        variante = self.env['product.product'].create({
            'name': nombre, 'type': 'consu', 'is_storable': True, 'list_price': 100.0, 'sale_ok': True,
            'is_published': publicado})
        if existencias:
            ubicacion = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)],
                                                           limit=1).lot_stock_id
            self.env['stock.quant'].with_context(inventory_mode=True).create({
                'product_id': variante.id, 'location_id': ubicacion.id,
                'inventory_quantity': existencias})._apply_inventory()
        return variante.product_tmpl_id


@tagged('post_install', '-at_install')
class TestElBotonDeLaFicha(PlantillaPantallaCase):

    def test_aparece_con_chat_oficial_mas_de_24_horas_y_el_piloto_encendido(self):
        self.assertTrue(self.panel().za_tarjeta(self.caso.id)['plantilla_oficial'])

    def test_no_aparece_con_el_piloto_apagado(self):
        self.ajustes_juan.plantillas_oficiales_activas = False
        self.assertFalse(self.panel().za_tarjeta(self.caso.id)['plantilla_oficial'])

    def test_no_aparece_sin_ninguna_aprobada(self):
        self.plantilla.estado = 'pausada'
        self.assertFalse(self.panel().za_tarjeta(self.caso.id)['plantilla_oficial'])

    def test_no_aparece_dentro_de_las_24_horas(self):
        self.oficial.sudo().ultimo_mensaje_cliente = fields.Datetime.now() - timedelta(hours=2)
        self.assertFalse(self.panel().za_tarjeta(self.caso.id)['plantilla_oficial'])

    def test_no_aparece_sin_chat_oficial_o_si_nunca_escribio(self):
        self.oficial.sudo().ultimo_mensaje_cliente = False
        self.assertFalse(self.panel().za_tarjeta(self.caso.id)['plantilla_oficial'])
        self.caso.sudo().conversacion_oficial_id = False
        self.assertFalse(self.panel().za_tarjeta(self.caso.id)['plantilla_oficial'])


@tagged('post_install', '-at_install')
class TestLaListaDelPanel(PlantillaPantallaCase):

    def test_trae_las_aprobadas_con_su_para_que_sirve_y_la_firma_de_quien_escribe(self):
        datos = self.panel().za_plantillas(self.caso.id)
        self.assertEqual([p['nombre'] for p in datos['plantillas']], ['seguimiento_interes'])
        self.assertEqual(datos['plantillas'][0]['para_que_sirve'], self.plantilla.descripcion or self.plantilla.name)
        self.assertEqual(datos['plantillas'][0]['variables'], ['nombre', 'firma', 'producto'])
        self.assertEqual(datos['valores'], {'nombre': 'Marta', 'firma': 'Pamela'})
        self.assertEqual(datos['motivo'], '')

    def test_dice_el_motivo_si_no_se_puede(self):
        self.partner.dcasa_no_contactar = True
        self.assertIn('pidió que no le escribamos', self.panel().za_plantillas(self.caso.id)['motivo'])

    def test_la_vendedora_sin_rol_de_la_zona_no_entra(self):
        with self.assertRaises(AccessError):
            self.panel(self.vendedora).za_plantillas(self.caso.id)


@tagged('post_install', '-at_install')
class TestMandarDesdeElPanel(PlantillaPantallaCase):

    def test_la_persona_la_manda_con_su_firma_y_queda_en_el_libro_sin_marca_de_ia(self):
        datos = self.panel().za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto='Cama King Roma')
        self.assertTrue(datos['enviado'], datos)
        self.assertEqual(self.plantillas_enviadas()[0].kwargs['json']['plantilla']['variables'],
                         ['Marta', 'Pamela', 'Cama King Roma'])
        mensaje = self.env['dcasa.mensaje'].sudo().browse(datos['mensaje_id'])
        self.assertEqual((mensaje.usuario_id, mensaje.plantilla_id), (self.persona, self.plantilla))
        self.assertFalse(mensaje.dcasa_brian_ia, 'la escribió una persona, no una IA')
        eventos = self.libro(self.caso, 'mensaje')
        self.assertEqual(len(eventos), 1)
        self.assertEqual((eventos[0].usuario_id, eventos[0].datos['plantilla']), (self.persona, 'seguimiento_interes'))
        self.assertEqual(datos['caso']['id'], self.caso.id, 'devuelve la fila para refrescar la pantalla')

    def test_la_vendedora_sin_rol_de_la_zona_no_puede(self):
        with self.assertRaises(AccessError):
            self.panel(self.vendedora).za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto='Cama')
        self.assertEqual(self.plantillas_enviadas(), [])

    def test_un_agente_de_ia_no_escribe_por_el_panel(self):
        with self.assertRaises(AccessError):
            self.panel(self.agente_zona).za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto='Cama')
        self.assertEqual(self.plantillas_enviadas(), [])

    def test_caso_sin_chat_oficial_dice_el_motivo(self):
        self.caso.sudo().conversacion_oficial_id = False
        with self.assertRaisesRegex(UserError, 'no venía por el WhatsApp oficial'):
            self.panel().za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto='Cama King Roma')
        self.assertEqual(self.plantillas_enviadas(), [])

    def test_los_mismos_frenos_que_la_herramienta(self):
        self.ajustes_juan.plantillas_tope_diario = 1
        self.panel().za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto='Cama King Roma')
        _p2, _o2, _l2, otro = self.caso_de('Lucía Plantilla', '61008902')
        with self.assertRaisesRegex(UserError, 'plantillas de hoy'):
            self.panel().za_enviar_plantilla(otro.id, 'seguimiento_interes', producto='Cama King Roma')
        self.assertEqual(len(self.plantillas_enviadas()), 1)

    def test_sin_plantilla_o_con_precio_no_sale(self):
        with self.assertRaisesRegex(UserError, 'Escoge la plantilla'):
            self.panel().za_enviar_plantilla(self.caso.id, '  ', producto='Cama')
        with self.assertRaisesRegex(UserError, 'sin precios'):
            self.panel().za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto='Cama a $100')
        self.assertEqual(self.plantillas_enviadas(), [])


@tagged('post_install', '-at_install')
class TestExigeStockDesdeLaZona(PlantillaPantallaCase):

    def setUp(self):
        super().setUp()
        self.plantilla.exige_stock_publicado = True

    def test_la_herramienta_sin_producto_id_no_sale(self):
        self.no_sale('escoge el producto')

    def test_la_herramienta_con_un_producto_sin_publicar_o_sin_stock_no_sale(self):
        self.no_sale('no está publicado', producto_id=self.producto_con_stock(publicado=False).id)
        self.no_sale('No hay existencias', producto_id=self.producto_con_stock('Mesa Agotada', existencias=0).id)

    def test_la_herramienta_con_stock_sale_con_el_nombre_del_producto(self):
        producto = self.producto_con_stock()
        datos = self.bien(self.agente_zona, ENVIAR, {
            'caso_id': self.caso.id, 'plantilla': 'seguimiento_interes', 'producto': 'Cama',
            'producto_id': producto.id})
        self.assertTrue(datos['enviado'])
        self.assertEqual(self.plantillas_enviadas()[0].kwargs['json']['plantilla']['variables'][2], 'Cama Roma Queen')

    def test_el_panel_con_solo_el_producto_de_la_tienda(self):
        producto = self.producto_con_stock()
        datos = self.panel().za_enviar_plantilla(self.caso.id, 'seguimiento_interes', producto_id=producto.id)
        self.assertTrue(datos['enviado'])
        self.assertEqual(self.plantillas_enviadas()[0].kwargs['json']['plantilla']['variables'][2], 'Cama Roma Queen')

    def test_la_lista_dice_cual_exige_stock(self):
        self.assertTrue(self.panel().za_plantillas(self.caso.id)['plantillas'][0]['exige_stock'])
