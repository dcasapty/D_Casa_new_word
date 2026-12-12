"""Cifras de fábrica nuevas de Juan (decisión del dueño, 2026-12-12): las cotizaciones del chatbot y de la web quedan
abiertas 15 días (antes 3) y Juan lee 3000 letras de cada nota del conocimiento (antes 2000).

La base que ya existe recibe cada cifra SOLO si todavía vale la de fábrica de antes: si alguien ya puso otra a mano, se
respeta. Idempotente y nunca hace fallar la actualización. Una base nueva no pasa por aquí: los campos ya nacen con la
cifra nueva. No cambia ninguna cotización que ya exista (cada una conserva su «válida hasta»)."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# (campo, valor de fábrica de antes, valor de fábrica nuevo)
CIFRAS = (
    ('cotizacion_dias_abierta', 3, 15),
    ('conocimiento_max_letras', 2000, 3000),
)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    for campo, antes, ahora in CIFRAS:
        try:
            with cr.savepoint():
                sin_tocar = env['dcasa.juan.ajustes'].search([(campo, '=', antes)])
                for ajustes in sin_tocar:
                    ajustes.write({campo: ahora})
                    nombre = ajustes._fields[campo].string
                    ajustes.message_post(
                        body=f'Cifra de fábrica nueva (decisión del dueño, 12 dic 2026): «{nombre}» pasó de {antes} a '
                             f'{ahora}. Estaba sin tocar; si quieres otra, cámbiala aquí.',
                        subtype_xmlid='mail.mt_note')
                _logger.info('Juan: %s de %s a %s en %s ajuste(s) sin tocar.', campo, antes, ahora, len(sin_tocar))
        except Exception:   # noqa: BLE001 — una actualización nunca se cae por una cifra de fábrica
            _logger.exception('Juan: no se pudo poner la cifra de fábrica nueva de «%s»; se puede poner a mano.', campo)
