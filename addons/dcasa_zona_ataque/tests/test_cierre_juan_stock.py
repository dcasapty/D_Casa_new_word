"""«Quedan 2»: Juan, en modo Zona, solo puede crear urgencia con una herramienta que le dé el ENTERO de existencias
(``unidades_reales``). Solo para la conversación de un cliente de la Zona; a un cliente normal, nunca el número."""
from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestQuedanN(CierreCase):

    def herramientas(self, conversacion=None):
        contexto = {'juan_conversacion_id': conversacion.id} if conversacion else {}
        return self.env['brian.herramientas'].with_context(**contexto)

    def busca(self, conversacion=None):
        resultado = self.herramientas(conversacion)._juan_buscar_productos('cama cierre')
        (cama,) = [p for p in resultado['productos'] if p['producto_id'] == self.cama.id]
        return cama

    def chat_de_la_zona(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.za.za_enviar(caso.id, "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?")
        return caso, caso.conversacion_id

    def test_en_el_chat_de_la_zona_la_ficha_trae_el_entero_de_existencias(self):
        caso, chat = self.chat_de_la_zona()
        cama = self.busca(chat)
        self.assertEqual(cama['unidades_reales'], 5)
        self.assertIsInstance(cama['unidades_reales'], int)
        self.assertIn(cama['disponibilidad'], ('disponible', 'pocas'), 'la etiqueta de siempre sigue ahí')

    def test_lo_reservado_ya_no_cuenta(self):
        caso, chat = self.chat_de_la_zona()
        self.confirmada(self.cotizada(caso, (self.cama, 2)))
        self.assertEqual(self.busca(chat)['unidades_reales'], 3)

    def test_ver_producto_y_las_variantes_tambien(self):
        _caso, chat = self.chat_de_la_zona()
        ficha = self.herramientas(chat)._juan_ver_producto(producto_id=self.cama.id)
        self.assertEqual(ficha['unidades_reales'], 5)
        self.assertNotIn('unidades_reales', self.herramientas()._juan_ver_producto(producto_id=self.cama.id))

    def test_la_cotizacion_de_juan_tambien_dice_cuantas_quedan_solo_en_la_zona(self):
        caso, chat = self.chat_de_la_zona()
        orden = self.cotizada(caso, (self.colchon, 1))
        con = self.herramientas(chat)._j_cotizacion_como_dict(orden)
        self.assertEqual(con['lineas'][0]['unidades_reales'], 2)
        self.assertNotIn('unidades_reales', self.herramientas()._j_cotizacion_como_dict(orden)['lineas'][0])

    def test_a_un_cliente_normal_nunca_sale_el_numero(self):
        partner, conv, _lead = self.cliente('Cliente Normal', '61040001', horas=2)
        for conversacion in (conv, None):
            self.assertNotIn('unidades_reales', self.busca(conversacion))
        qr = self.Conversacion.create({'canal': 'whatsapp_qr', 'id_externo': '50761040001', 'partner_id': partner.id})
        self.assertNotIn('unidades_reales', self.busca(qr), 'un chat del QR sin caso de la Zona tampoco')

    def test_el_chat_oficial_de_un_cliente_de_la_zona_tampoco(self):
        _p, oficial, _l, _caso = self.caso_de_persona('Con Oficial', '61040002')
        self.assertNotIn('unidades_reales', self.busca(oficial), 'el oficial lo contesta Juan como hoy')

    def test_un_caso_cerrado_vuelve_a_ser_un_cliente_normal(self):
        caso, chat = self.chat_de_la_zona()
        self.assertIn('unidades_reales', self.busca(chat))
        caso._terminar('perdido', motivo='otro')
        self.assertNotIn('unidades_reales', self.busca(chat))

    def test_el_contexto_no_se_puede_fabricar_con_algo_que_no_sea_una_conversacion(self):
        for valor in (True, 'x', 0, -1, 9999999, [1]):
            herramientas = self.env['brian.herramientas'].with_context(juan_conversacion_id=valor)
            resultado = herramientas._juan_buscar_productos('cama cierre')
            (cama,) = [p for p in resultado['productos'] if p['producto_id'] == self.cama.id]
            self.assertNotIn('unidades_reales', cama, repr(valor))

    def test_un_producto_sin_control_de_inventario_no_trae_numero_ni_en_la_zona(self):
        _caso, chat = self.chat_de_la_zona()
        resultado = self.herramientas(chat)._juan_buscar_productos('lampara sin control')
        self.assertNotIn('unidades_reales', resultado['productos'][0])

    def test_el_worker_recibe_una_de_las_llaves_que_acepta(self):
        """El contrato C1/C2: el Worker solo deja decir «quedan N» con una de estas llaves en el resultado."""
        _caso, chat = self.chat_de_la_zona()
        llaves = {'unidades_reales', 'existencias', 'stock', 'qty_available', 'free_qty', 'cantidad_disponible',
                  'unidades_disponibles'}
        self.assertTrue(llaves & set(self.busca(chat)))
