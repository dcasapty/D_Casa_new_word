"""El punto del pago donde la Zona cierra la venta: cuando una factura de un pedido de la Zona recibe su primer pago.

Lo que el dinero dice (nunca la Zona): al conciliarse un cobro con una factura de cliente publicada que ya quedó
abonada o pagada CON UN PAGO REAL (una nota de crédito no es un pago), si alguno de sus pedidos lo atribuyó la Zona a
un caso (``dcasa_za_caso_id``) y todavía no se devolvió, se llama a ``dcasa.za.caso._al_cerrarse_la_venta``. Corre
ANTES que la atribución y la comisión de la medición, para que ya exista la vendedora de la entrega. Es el mismo punto
por donde pasa el cobro de Caja («Pagar», Brian, la conciliación) y el de la pasarela de la tienda; ``dcasa_socios``
cuelga sus puntos y comisiones de ``_invoice_paid_hook``, que no se dispara con un abono: por eso aquí se usa el gancho
de la conciliación, que sí.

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
        # El cierre (que da la entrega) corre ANTES de lo demás que cuelga del pago (la atribución y la comisión de la
        # medición): con un pago único la comisión ya encuentra a la vendedora de la entrega, igual que con dos pagos.
        self._za_cerrar_las_ventas_pagadas()
        return super()._reconcile_post_hook(data)

    def _za_cerrar_las_ventas_pagadas(self):
        Caso = self.env['dcasa.za.caso']
        facturas = self.move_id.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted' and m.payment_state in PAGO_CONFIRMADO
            and Caso._za_factura_con_pago_real(m))
        if not facturas:
            return
        todas = facturas.sudo().invoice_line_ids.sale_line_ids.order_id.filtered(lambda o: not o.dcasa_za_cerrada_en)
        ordenes = todas.filtered('dcasa_za_caso_id')
        # Regla del dueño (2026-12-18, «toda venta que pasó por la Zona cuenta para la Zona»): la venta pagada de un
        # cliente que tiene su caso ABIERTO en la Zona también es de la Zona y cierra el caso, aunque la armara Juan u
        # otra vendedora y el cobro no pasara por «Mandar comprobante a Caja». Solo si se pagó después del pase (lo de
        # antes no es mérito de la Zona). La vendedora que ya era dueña de la venta la conserva.
        sin_caso = {}
        for orden in todas - ordenes:
            if orden.state not in ('sale', 'done'):
                continue
            caso = Caso._za_caso_abierto_del_cliente(orden)
            if caso and Caso._za_pagada_despues_del_pase(caso, orden):
                sin_caso[orden] = caso
        if not ordenes and not sin_caso:
            return
        # Lo pendiente de otros se escribe aquí, fuera del ``try`` (``savepoint()`` lo vacía antes de abrirse).
        self.env.flush_all()
        pares = [(orden, orden.dcasa_za_caso_id) for orden in ordenes] + list(sin_caso.items())
        for orden, caso in pares:
            try:
                with self.env.cr.savepoint():
                    caso._al_cerrarse_la_venta(orden)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise      # Odoo repite el cobro con una foto nueva de la base
            except Exception:   # noqa: BLE001 — la Zona nunca hace fallar un pago
                _logger.exception('Zona de Ataque: no se pudo cerrar la venta %s al confirmarse su pago', orden.id)
