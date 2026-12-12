"""Los eventos de compra de Google Analytics 4 con los mismos productos de punta a punta (docs/SEO.md).

Odoo (``website_sale``) ya manda a ``gtag`` los eventos con los nombres estándar de GA4: ``view_item`` (la ficha),
``add_to_cart`` (agregar desde la ficha o la tienda) y ``purchase`` (la confirmación del pedido). Faltaba
``begin_checkout`` («Ir a pagar»: Odoo solo manda una «página virtual» ``/stats/ecom/customer_checkout``) y el
«Agregar» de un clic de la portada (un formulario, sin JavaScript de Odoo: no mandaba nada). Eso lo agrega
``static/src/js/analitica.js``.

Aquí, lo que Odoo mandaba de forma distinta en cada evento, para que Analytics lea UN solo producto en todo el
recorrido:

* ``item_id``: el código público del producto (``DC-K7M4PX``, el mismo SKU de los datos estructurados). Odoo mandaba
  la referencia del proveedor en ``view_item`` y ``purchase`` (la que el cliente no ve) y el código de barras o el id
  en ``add_to_cart``: el mismo mueble salía con tres nombres.
* ``item_name``: en formato título («Cama King Beige 6877»), como lo lee el cliente.
* ``purchase``: ``transaction_id`` = el número del pedido (el que ve el cliente y la vendedora; Odoo mandaba el id
  interno), ``value`` = ventas SIN ITBMS y sin el envío (Odoo mandaba el total con impuesto y con envío, y además el
  impuesto y el envío aparte: Analytics los habría sumado dos veces). ``tax`` y ``shipping`` se quedan como
  parámetros propios. Criterio contable de D'CASA: ventas sin ITBMS.

Sin ID de Google Analytics nada de esto se manda (Odoo solo arma ``product_tracking_info`` con la clave puesta y el
navegador solo llama a ``gtag`` si la persona aceptó las cookies).
"""
from odoo import models
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.tools.json import scriptsafe as json_scriptsafe


def id_de_item(producto):
    """El ``item_id`` de Analytics de un producto (variante o plantilla): su código público; sin él, el id."""
    return producto.dcasa_codigo_publico or str(producto.id)


def item_de_linea(linea):
    """Un ``item`` de Analytics de una línea de pedido (sin el envío ni líneas de nota), con el precio SIN ITBMS."""
    producto = linea.product_id.with_context(display_default_code=False)
    return {
        'item_id': id_de_item(producto),
        'item_name': nombre_para_cliente(producto.display_name or producto.name or '-'),
        'item_category': producto.categ_id.name or '-',
        'currency': linea.currency_id.name,
        'price': linea.price_reduce_taxexcl,
        'quantity': linea.product_uom_qty,
    }


def datos_de_pedido(pedido, evento):
    """Lo que el navegador manda a Analytics para ``begin_checkout`` y ``purchase``: moneda, valor sin ITBMS ni envío y
    los productos. ``purchase`` además lleva ``transaction_id``, ``tax`` y ``shipping``."""
    lineas = pedido.order_line.filtered(
        lambda linea: not linea.display_type and not getattr(linea, 'is_delivery', False) and linea.product_id)
    envio = pedido.order_line.filtered(lambda linea: getattr(linea, 'is_delivery', False))
    datos = {
        'currency': pedido.currency_id.name,
        'value': pedido.currency_id.round(sum(lineas.mapped('price_subtotal'))),
        'items': [item_de_linea(linea) for linea in lineas],
    }
    if evento == 'purchase':
        datos['transaction_id'] = pedido.name
        datos['affiliation'] = pedido.company_id.name
        datos['tax'] = pedido.amount_tax
        if envio:
            datos['shipping'] = pedido.currency_id.round(sum(envio.mapped('price_subtotal')))
    return datos


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _get_google_analytics_data(self, product, combination_info):
        """``view_item``: el mismo ``item_id`` y nombre que los demás eventos."""
        datos = super()._get_google_analytics_data(product, combination_info)
        datos['item_id'] = id_de_item(self)
        if isinstance(datos.get('item_name'), str):
            datos['item_name'] = nombre_para_cliente(datos['item_name'])
        return datos

    def _dcasa_item_analitica(self, precio, moneda):
        """El producto como ``item`` de Analytics, ya en JSON (para el formulario de «Agregar» de un clic, que no
        pasa por el JavaScript de Odoo): una unidad, al precio de la tarjeta (sin ITBMS)."""
        self.ensure_one()
        return json_scriptsafe.dumps({
            'item_id': id_de_item(self),
            'item_name': nombre_para_cliente(self.name or '-'),
            'item_category': self.categ_id.name or '-',
            'currency': moneda.name,
            'price': precio,
            'quantity': 1,
        })
