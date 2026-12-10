"""Sumar el envío con la casa ya marcada en el mapa y la promoción de envío vigente (2026-12-10).

En la otra tienda (revisión de su pasarela de envíos, 2026-12-01) Juan con ``agregar_envio`` y Andrés con «sumar envío»
fallaban con «El registro no existe»: ``_dcasa_envio_poner`` ponía el envío con ``set_delivery_line`` y la entrega a
domicilio de ``dcasa_ubicacion`` (que hereda ``set_delivery_line``) volvía a marcar la línea con el lugar del punto y le
sumaba la promoción; después ``_dcasa_envio_poner`` tomaba la ÚLTIMA línea de envío (que era la de la promoción, también
``is_delivery``), la marcaba con su lugar y sumaba otra promoción. Con dos líneas «con lugar» la revisión de la
promoción borraba una y luego se leía la borrada.

En D'CASA pasaba igual (las dos primeras pruebas daban ``MissingError`` y la de Juan «Record does not exist» antes del
arreglo con ``PONIENDO_ENVIO``). Estas pruebas fijan que sumar el envío con la casa marcada deja UNA línea de envío (la
del lugar que se pidió) y UNA de promoción: por el camino completo de Juan y por ``_dcasa_envio_poner``, el método que
usan también Andrés (la tienda) y la Zona de Ataque.
"""
from datetime import timedelta
from unittest.mock import patch

from odoo.addons.dcasa_conversaciones.tests.test_cotizacion_automatica import PDF_DE_PRUEBA, RENDER
from odoo.tests import tagged

from .common import CERCA, UbicacionCase


def promocion_de_hoy(env):
    """Una promoción de envío vigente hoy (y ninguna otra): más de $100 sin ITBMS, envío gratis en Panamá Oeste. Cifras
    de prueba, no las de la tienda."""
    Promocion = env['dcasa.envio.promocion']
    Promocion.search([]).write({'active': False})
    hoy = Promocion._hoy()
    return Promocion.create({
        'name': 'Promoción de prueba', 'desde': hoy, 'hasta': hoy + timedelta(days=5), 'minimo': 100,
        'mide': 'sin_itbms', 'provincias_gratis': 'Panamá Oeste', 'abono': 0, 'excluye_colchon': False})


@tagged('post_install', '-at_install')
class TestEnvioConLaCasaMarcada(UbicacionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['website']._dcasa_entregas()
        cls.producto = cls.env['product.product'].create(
            {'name': 'Cama de prueba casa marcada', 'type': 'consu', 'list_price': 250, 'sale_ok': True})
        cls.promocion = promocion_de_hoy(cls.env)
        cls.precio = cls.env['dcasa.envio.tarifa'].sudo().cotizar_lugar(cls.villa)['total']
        # «Villa Prueba», a unos 15 m de «Villa Prueba II»: otro lugar de la tabla, también en La Chorrera.
        cls.vecina = cls.env['dcasa.envio.lugar'].search([('name', '=', 'Villa Prueba')], limit=1)

    def cotizacion(self, partner=None):
        return self.env['sale.order'].create({
            'partner_id': (partner or self.cliente).id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})]})

    @staticmethod
    def envio(orden):
        return orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)

    @staticmethod
    def promocion_de(orden):
        return orden.order_line.filtered('dcasa_promocion_envio_id')

    def comprobar_envio_gratis(self, orden, lugar, precio):
        envio = self.envio(orden)
        self.assertEqual(len(envio), 1, 'una sola línea de envío')
        self.assertEqual((envio.price_unit, envio.dcasa_envio_lugar_id), (precio, lugar))
        promocion = self.promocion_de(orden)
        self.assertEqual(len(promocion), 1, 'una sola línea de promoción')
        self.assertEqual(promocion.price_unit, -precio)
        self.assertFalse(promocion.dcasa_envio_lugar_id, 'la línea de la promoción no lleva lugar')

    def test_sumar_el_envio_con_la_casa_marcada_y_la_promocion_no_falla(self):
        self.cliente._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Casa 1')
        self.assertEqual(self.cliente.dcasa_ubic_lugar_id, self.villa)
        orden = self.cotizacion()
        solo_productos = orden.amount_total
        puesto = orden._dcasa_envio_poner(self.villa, self.precio)
        self.assertTrue(puesto['puesto'], puesto)
        self.comprobar_envio_gratis(orden, self.villa, self.precio)
        self.assertEqual(puesto['linea_envio'], self.envio(orden))
        self.assertEqual(puesto['linea_promocion'], self.promocion_de(orden))
        self.assertEqual(orden.amount_total, solo_productos, 'envío gratis: el total es el de los productos')

    def test_sumar_otro_lugar_que_el_del_punto_deja_el_que_se_pidio(self):
        """Lo que se suma es el lugar que se cotizó en la conversación (la barriada que escribió): el punto no lo
        cambia por su cuenta."""
        self.cliente._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Casa 1')
        orden = self.cotizacion()
        precio = self.env['dcasa.envio.tarifa'].sudo().cotizar_lugar(self.vecina)['total']
        puesto = orden._dcasa_envio_poner(self.vecina, precio)
        self.assertTrue(puesto['puesto'], puesto)
        self.comprobar_envio_gratis(orden, self.vecina, precio)

    def test_juan_suma_el_envio_con_la_casa_marcada(self):
        """El camino completo de Juan: ``cotizar_envio`` y, con el «sí», ``agregar_envio``."""
        self.startPatcher(patch(RENDER, return_value=PDF_DE_PRUEBA))
        conv = self.conversacion(id_externo='50761239901')
        conv.partner_id._dcasa_poner_ubicacion(*CERCA, 'whatsapp')
        orden = self.cotizacion(conv.partner_id)
        orden.write({'origin': self.env._('Conversación %s', conv.name or conv.id_externo)})
        Herramientas = self.env['brian.herramientas'].with_user(self.juan).with_context(juan_conversacion_id=conv.id)
        cotizado = Herramientas.ejecutar('juan_cotizar_envio', {'lugar_id': self.villa.id}, canal='juan')
        self.assertTrue(cotizado.get('ok'), cotizado)
        sumado = Herramientas.ejecutar('juan_agregar_envio', {'lugar_id': self.villa.id}, canal='juan')
        self.assertTrue(sumado.get('ok'), sumado)
        self.assertTrue(sumado['datos']['sumado'], sumado['datos'])
        self.comprobar_envio_gratis(orden, self.villa, self.precio)
