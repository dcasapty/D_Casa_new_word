"""Existencias para las pruebas de otros módulos.

Desde el 2027-01-02 lo que está en cero no se vende (``models/apartados.py``): una prueba que confirma una venta
necesita mercancía en bodega, igual que la tienda.
"""
from unittest.mock import patch


def con_existencias(productos, cantidad=100):
    """Pone ``cantidad`` unidades en la bodega de la empresa a cada variante de ``productos`` que controla inventario
    (plantillas o variantes). Devuelve ``productos``, para usarla al crearlos."""
    env = productos.env
    variantes = productos.product_variant_ids if productos._name == 'product.template' else productos
    almacen = env['stock.warehouse'].sudo().search([('company_id', '=', env.company.id)], limit=1)
    for variante in variantes.sudo().filtered('is_storable'):
        env['stock.quant'].sudo()._update_available_quantity(variante, almacen.lot_stock_id, cantidad)
    return productos


def confirmar_con_permiso(ordenes):
    """Confirma pedidos de algo que no alcanza, como cuando Gerencia dice que sí: para probar lo que pasa DESPUÉS
    (entregar sin existencias, listas de bodega…). El permiso de verdad se prueba en ``dcasa_existencias``."""
    with patch.object(type(ordenes), '_dcasa_apartado_permitido', return_value=True):
        return ordenes.action_confirm()


def publicar_con_permiso(facturas):
    """Lo mismo que ``confirmar_con_permiso`` para una factura suelta."""
    with patch.object(type(facturas), '_dcasa_apartado_permitido', return_value=True):
        return facturas.action_post()
