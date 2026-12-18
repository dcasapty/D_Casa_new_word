"""Webhook del bot de Telegram de la Zona: ``POST /zona/telegram/<secreto>`` (``models/telegram_bot_zona.py``).

El mismo cuidado que el de Brian (``dcasa_brian/controllers/telegram.py``): el secreto de la ruta y el encabezado
``X-Telegram-Bot-Api-Secret-Token`` deben coincidir con ``ZONA_TELEGRAM_SECRETO`` (comparados en tiempo constante); si
no hay secreto o no coincide, 404 como si la ruta no existiera. Una vez validado responde siempre 200 para que Telegram
no reintente en bucle.
"""
import json
import logging

from odoo import SUPERUSER_ID, http
from odoo.addons.dcasa_brian.controllers.telegram import MAX_CUERPO, _iguales
from odoo.http import request
from odoo.modules import module as modulo_odoo

_logger = logging.getLogger(__name__)


class ZonaTelegram(http.Controller):

    @http.route('/zona/telegram/<string:secreto>', type='http', auth='none', methods=['POST'], csrf=False,
                save_session=False, readonly=False)
    def webhook(self, secreto, **_kw):
        env = request.env(user=SUPERUSER_ID)
        Enlace = env['dcasa.za.telegram.enlace']
        esperado = Enlace._secreto()
        encabezado = request.httprequest.headers.get('X-Telegram-Bot-Api-Secret-Token')
        if not _iguales(secreto, esperado) or not _iguales(encabezado, esperado):
            return request.make_response('Not Found', status=404)
        if (request.httprequest.content_length or 0) > MAX_CUERPO:
            return request.make_response('Payload Too Large', status=413)
        try:
            update = json.loads(request.httprequest.get_data(cache=False, as_text=True) or '{}')
        except ValueError:
            return request.make_response('Bad Request', status=400)
        if not isinstance(update, dict):
            return request.make_response('Bad Request', status=400)
        try:
            if modulo_odoo.current_test:
                with env.cr.savepoint():
                    Enlace._procesar_update(update)
            else:
                # Sin savepoint: mandarle un mensaje al cliente confirma la transacción (COMMIT antes y después de
                # llamar al Worker) y un COMMIT destruye los savepoints abiertos (igual que el webhook de Brian).
                Enlace._procesar_update(update)
        except Exception:  # noqa: BLE001 — Telegram no debe reintentar en bucle
            _logger.exception('Zona/Telegram: error procesando el update %s', update.get('update_id'))
            if not modulo_odoo.current_test:
                env.cr.rollback()
        return request.make_json_response({'ok': True})
