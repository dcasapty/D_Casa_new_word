"""Decisión de la dueña (2026-12-09): ya no se ofrece la transferencia bancaria y al interior sí se envía (encomienda).

* La «Transferencia bancaria» del pago en la tienda en línea queda apagada y sin publicar (``_dcasa_retirar_pagos``).
  Yappy, la tarjeta (Tilopay) y el pago en la tienda no se tocan. No se borra: los pedidos viejos la nombran.
* Las preguntas frecuentes de la portada: «¿Qué formas de pago manejan?» deja de nombrar la transferencia y «¿A dónde
  hacen entregas?» dice Panamá Oeste, Panamá y Colón, y el interior por encomienda. La plantilla del módulo ya trae el
  texto nuevo; aquí se corrigen las copias por sitio que dejó el editor (``TEXTOS_CORREGIDOS``), solo si conservan el
  texto de antes tal cual: lo que alguien reescribió a mano se respeta.

Se puede volver a correr: lo ya corregido no se vuelve a tocar.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    apagados = env['website']._dcasa_retirar_pagos()
    vistas = env['website']._dcasa_corregir_textos()
    _logger.info("D'CASA pagos y entregas (2026-12-09): %s forma(s) de pago apagada(s), %s copia(s) de la portada "
                 "corregida(s).", apagados, vistas)
