"""``/mi-compra/<id>/<firma>``: el cliente completa lo que falta de su pedido, lo revisa y lo paga
(``models/compra_cliente.py``). Sin sesión: la firma del enlace es lo que autentica.

Las mismas defensas del enlace del mapa (``dcasa_ubicacion/controllers/publico.py``, de donde salen los límites):
cuerpo de a lo sumo 2 KB, 60 peticiones por minuto por IP, ``no-store``, sin indexar, CSP con nonce y nadie la mete en
un marco. El ``GET`` no lleva ningún dato del cliente (la vista previa de WhatsApp también lo abre): la página los pide
después, y llegan tapados."""
import logging

from odoo import fields, http
from odoo.addons.dcasa_base.red import llave_ip
from odoo.addons.dcasa_envios.controllers.choferes import excede
from odoo.addons.dcasa_ubicacion.controllers.publico import (
    MAX_CUERPO,
    MAX_POR_MINUTO,
    _cuerpo,
    _demasiado,
    _json,
    _pagina,
    _tope_en_pagina,
    _whatsapp_de_la_tienda,
)
from odoo.http import request

_logger = logging.getLogger(__name__)
PLANTILLA = 'dcasa_zona_ataque.compra_pagina'
ACCIONES = {'datos': '_guardar_datos', 'entrega': '_poner_entrega', 'mal': '_esta_mal', 'pagar': '_pagar'}


def _limite():
    return excede('compra:' + llave_ip(request.httprequest.remote_addr), maximo=MAX_POR_MINUTO)


class CompraDelCliente(http.Controller):

    @http.route('/mi-compra/<int:enlace_id>/<string:firma>', type='http', auth='public', methods=['GET'], csrf=False,
                save_session=False)
    def pagina(self, enlace_id, firma, **_parametros):
        ayuda = _whatsapp_de_la_tienda('Hola 👋 Necesito ayuda para completar mi pedido.')
        if _limite():
            return _tope_en_pagina(PLANTILLA, {'ruta': '', 'ayuda': ayuda})
        enlace = request.env['dcasa.compra.enlace']._del_enlace(enlace_id, firma)
        sirve = bool(enlace) and enlace._situacion() != 'no_sirve'
        return _pagina(PLANTILLA, {
            'empresa': request.env.company.sudo().name, 'ayuda': ayuda, 'estado': 'abierto' if sirve else 'no_sirve',
            'ruta': enlace._ruta() if sirve else ''}, status=200 if sirve else 404)

    @http.route('/mi-compra/<int:enlace_id>/<string:firma>/<string:accion>', type='http', auth='public',
                methods=['POST'], csrf=False, save_session=False, max_content_length=MAX_CUERPO)
    def accion(self, enlace_id, firma, accion, **_parametros):
        if _limite():
            return _demasiado()
        enlace = request.env['dcasa.compra.enlace']._del_enlace(enlace_id, firma)
        if not enlace or (accion != 'estado' and accion not in ACCIONES):
            return _json({'estado': {'situacion': 'no_sirve'}}, 404)
        cuerpo = _cuerpo()
        if cuerpo is None:
            return _json({'aviso': 'No nos llegó lo que escribiste. Intenta otra vez.'}, 400)
        if accion != 'estado':
            return _json(getattr(enlace, ACCIONES[accion])(cuerpo))
        if not enlace.abierto_el:
            enlace.abierto_el = fields.Datetime.now()
        return _json({'estado': enlace._como_lo_ve()})
