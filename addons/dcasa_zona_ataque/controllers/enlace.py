"""``/z/<código>``: el enlace de la Zona de Ataque a la tienda web.

Guarda el código en la sesión del visitante y lo lleva a la tienda; el código se anota en su carrito solo si existe (ver
``models/atribucion_web.py``). No dice si el código es válido o no: a quien lo prueba a ciegas no se le confirma nada.
"""
from odoo import http
from odoo.http import request

from ..models.atribucion_web import SESSION_ZONA
from ..models.resultados_caso import codigo_normal


class EnlaceDeLaZona(http.Controller):

    @http.route('/z/<string:codigo>', type='http', auth='public', website=True, sitemap=False, methods=['GET'])
    def enlace(self, codigo, **_kw):
        normal = codigo_normal(codigo)
        if normal:
            request.session[SESSION_ZONA] = normal
            try:
                carrito = request.cart
                if carrito and carrito.state == 'draft' and request.env['dcasa.za.caso']._por_codigo(normal):
                    carrito.sudo()._za_escribir_medicion(dcasa_za_codigo=normal)
            except Exception:   # noqa: BLE001 — sin carrito o sin permiso: el código queda en la sesión
                pass
        return request.redirect('/shop')
