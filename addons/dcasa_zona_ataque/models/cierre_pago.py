"""El punto del pago donde la Zona cierra la venta: cuando una factura de un pedido de la Zona recibe su primer pago.

Lo que el dinero dice (nunca la Zona): al conciliarse un cobro con una factura de cliente publicada que ya quedó
abonada o pagada, si alguno de sus pedidos lo atribuyó la Zona a un caso (``dcasa_za_caso_id``) y todavía no se
devolvió, se llama a ``dcasa.za.caso._al_cerrarse_la_venta``. Es el mismo punto por donde pasa el cobro de Caja
(«Pagar», Brian, la conciliación) y el de la pasarela de la tienda; ``dcasa_socios`` cuelga sus puntos y comisiones de
``_invoice_paid_hook``, que no se dispara con un abono: por eso aquí se usa el gancho de la conciliación, que sí.

REGLA DE ORO (como las comisiones de vendedores): un error de la Zona NUNCA hace fallar un pago. Todo corre dentro de
un savepoint y, si algo falla, queda en el registro del servidor y el pago sigue. Solo se repiten los choques de
concurrencia (Odoo repite el cobro con una foto nueva de la base).
"""
import logging

from odoo import models
from odoo.exceptions import ConcurrencyError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .cierre_caso import PAGO_CONFIRMADO

_logger = logging.getLogger(__name__)


class AccountMoveLineCierre(models.Model):
    _inherit = 'account.move.line'

    def _reconcile_post_hook(self, data):
        res = super()._reconcile_post_hook(data)
        facturas = self.move_id.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted' and m.payment_state in PAGO_CONFIRMADO)
        if not facturas:
            return res
        ordenes = facturas.sudo().invoice_line_ids.sale_line_ids.order_id.filtered(
            lambda o: o.dcasa_za_caso_id and not o.dcasa_za_cerrada_en)
        if not ordenes:
            return res
        # Lo pendiente de otros se escribe aquí, fuera del ``try`` (``savepoint()`` lo vacía antes de abrirse).
        self.env.flush_all()
        for orden in ordenes:
            try:
                with self.env.cr.savepoint():
                    orden.dcasa_za_caso_id._al_cerrarse_la_venta(orden)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise      # Odoo repite el cobro con una foto nueva de la base
            except Exception:   # noqa: BLE001 — la Zona nunca hace fallar un pago
                _logger.exception('Zona de Ataque: no se pudo cerrar la venta %s al confirmarse su pago', orden.id)
        return res
