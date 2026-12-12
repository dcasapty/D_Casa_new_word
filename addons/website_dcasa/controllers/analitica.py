"""Los eventos de compra de Google Analytics 4 (models/analitica_eventos.py, static/src/js/analitica.js, docs/SEO.md).

* ``add_to_cart`` (agregar desde la ficha o la tienda, el JavaScript de Odoo): los mismos ``item_id`` y nombre en
  todo el recorrido (``Cart._get_tracking_information``).
* ``begin_checkout`` («Ir a pagar»): la página ``/shop/checkout`` lleva los productos del carrito en un
  ``<script type="application/json" id="dcasa-ga-datos">`` y ``analitica.js`` manda el evento al cargarla. Solo se
  escribe cuando la medición está encendida para esa visita (``website._dcasa_analitica_html``: ID, aviso de
  cookies, producción, visita que no es del personal), igual que el atributo ``data-dcasa-ga``.
* ``purchase`` (la confirmación del pedido, Odoo): ``transaction_id`` = número del pedido, ventas sin ITBMS ni envío.
"""
from odoo.addons.website_dcasa.models.analitica_eventos import datos_de_pedido, item_de_linea
from odoo.addons.website_sale.controllers.cart import Cart
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.http import request
from odoo.tools.json import scriptsafe as json_scriptsafe


class AnaliticaCarrito(Cart):

    def _get_tracking_information(self, order_sudo, line_ids):
        """``add_to_cart`` de Odoo con el ``item_id`` y el nombre de todo el recorrido (sin tocar las demás claves)."""
        informacion = super()._get_tracking_information(order_sudo, line_ids)
        lineas = order_sudo.order_line.filtered(lambda linea: linea.id in line_ids)
        # Mismo orden que el de Odoo: sus items salen de ``order_line.filtered(...)``.
        for item, linea in zip(informacion, lineas, strict=False):
            ficha = item_de_linea(linea)
            item['item_id'] = ficha['item_id']
            item['item_name'] = ficha['item_name']
        return informacion


class AnaliticaCompra(WebsiteSale):

    def order_lines_2_google_api(self, order_lines):
        """Los productos de ``purchase``: ``item_id`` y nombre como en los demás eventos, precio sin ITBMS."""
        return [item_de_linea(linea) for linea in order_lines.filtered(
            lambda linea: not getattr(linea, 'is_delivery', False) and linea.product_id)]

    def order_2_return_dict(self, order):
        """``purchase``: ver ``models/analitica_eventos.datos_de_pedido``."""
        return datos_de_pedido(order, 'purchase')

    def _prepare_checkout_page_values(self, order_sudo, **kwargs):
        valores = super()._prepare_checkout_page_values(order_sudo, **kwargs)
        valores['dcasa_ga_datos'] = None
        if order_sudo and request.website._dcasa_analitica_html():
            valores['dcasa_ga_datos'] = json_scriptsafe.dumps(
                {'evento': 'begin_checkout', 'datos': datos_de_pedido(order_sudo.sudo(), 'begin_checkout')})
        return valores

