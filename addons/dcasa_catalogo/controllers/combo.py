"""«Agregar el combo al carrito» de la ficha de la cama y de /promociones (models/combo_web.py).

Un formulario normal (funciona sin JavaScript, en cualquier teléfono) que manda SOLO ids: la cama (variante) y el
colchón escogido. El precio del combo lo pone el carrito en el servidor (combo_armable.py: el combo de la campaña en
el carrito de la tienda); lo que mande el navegador además se ignora.
"""
from odoo import http
from odoo.fields import Domain
from odoo.http import request

OTRO = 'otro'


def _id(valor):
    """Un id de registro (entero positivo de 32 bits) o 0."""
    try:
        numero = int(str(valor or '0').strip())
    except ValueError:
        return 0
    return numero if 0 < numero < 2 ** 31 else 0


class DcasaComboTienda(http.Controller):

    @http.route('/dcasa/carrito/combo', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def agregar_combo(self, cama_id=None, colchon_id=None, otro_id=None, **kwargs):
        """Pone en el carrito la cama y el colchón (uno de cada uno). Si algo no se puede (no está publicado, no es de
        la misma medida, la tienda no deja agregarlo), no agrega nada y vuelve a la ficha de la cama."""
        sitio = request.website
        variante = self._publicada(_id(cama_id))
        if not variante or variante.dcasa_tipo_combo != 'cama' or not variante.dcasa_medida:
            return request.redirect('/shop')
        ficha = variante.product_tmpl_id.website_url or '/shop'
        colchon = self._publicada(_id(otro_id) if str(colchon_id or '').strip() == OTRO else _id(colchon_id))
        if not colchon or colchon.dcasa_tipo_combo != 'colchon' or colchon.dcasa_medida != variante.dcasa_medida:
            return request.redirect(ficha)
        if not (variante._dcasa_combo_web_agregable(sitio) and colchon._dcasa_combo_web_agregable(sitio)):
            return request.redirect(ficha)
        carrito = request.cart or sitio._create_cart()
        carrito._cart_add(product_id=variante.id, quantity=1)
        carrito._cart_add(product_id=colchon.id, quantity=1)
        return request.redirect('/shop/cart')

    @staticmethod
    def _publicada(variante_id):
        """La variante, si su producto está publicado y a la venta en este sitio (buscado como el visitante)."""
        if not variante_id:
            return None
        plantilla = request.env['product.template'].search(Domain.AND([
            request.website._dcasa_dominio_publicado(), [('product_variant_ids', 'in', [variante_id])]]), limit=1)
        if not plantilla:
            return None
        return plantilla.product_variant_ids.filtered(lambda v: v.id == variante_id)[:1] or None
