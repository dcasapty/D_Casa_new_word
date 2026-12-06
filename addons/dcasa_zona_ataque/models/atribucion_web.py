"""La venta de la tienda web que llega por el enlace con código de la Zona.

El enlace es ``/z/<código>`` (o ``?za=<código>`` en cualquier página del sitio): guarda el código en la sesión del
visitante y, cuando se abre su carrito, se anota en el pedido (``dcasa_za_codigo``) SOLO si ese código existe (es el de un caso
de la Zona). Un código inventado no se guarda en ningún lado y no atribuye nada. La comisión del sitio web de siempre no se
toca: la venta queda como un dato más en la orden y en los resultados de la Zona.
"""
import logging

from odoo import models
from odoo.http import request

from .resultados_caso import codigo_normal

_logger = logging.getLogger(__name__)

SESSION_ZONA = 'dcasa_za_codigo'


class IrHttpZona(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _pre_dispatch(cls, rule, args):
        super()._pre_dispatch(rule, args)
        # Cualquier página del sitio acepta ?za=ZA… (p. ej. /shop?za=ZAK7M3Q9H). Solo se guarda lo que tiene la forma de un
        # código; que exista de verdad se comprueba al abrir el carrito.
        if not getattr(request, 'is_frontend', False):
            return
        codigo = codigo_normal(request.httprequest.args.get('za'))
        if codigo:
            request.session[SESSION_ZONA] = codigo


class WebsiteZona(models.Model):
    _inherit = 'website'

    def _create_cart(self):
        """El carrito de quien llegó por el enlace de la Zona queda con su código (si es un código que existe)."""
        carrito = super()._create_cart()
        try:
            codigo = request.session.get(SESSION_ZONA) if request else None
            if codigo and self.env['dcasa.za.caso']._por_codigo(codigo):
                carrito.sudo()._za_escribir_medicion(dcasa_za_codigo=codigo_normal(codigo))
        except Exception:   # noqa: BLE001 — la medición nunca impide abrir un carrito
            _logger.exception('Zona de Ataque: no se pudo anotar el código del enlace en el carrito.')
        return carrito
