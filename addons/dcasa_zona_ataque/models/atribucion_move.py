"""Cuándo se atribuye una venta a la Zona: cuando la factura de cliente queda pagada. Y cuándo deja de contar: una
nota de crédito (devolución), la factura vuelve a borrador o se cancela.

Mismo patrón que la comisión de vendedores (``dcasa_socios/models/account_move_vend.py``): todo en un SAVEPOINT, así
que un error de la medición se registra y NUNCA impide el cobro ni la publicación de una factura; un choque de
concurrencia sí se repite (Odoo vuelve a correr el cobro con una foto nueva de la base)."""
import logging

from odoo import models
from odoo.exceptions import ConcurrencyError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)


class AccountMoveZona(models.Model):
    _inherit = 'account.move'

    def _za_medir(self, que, hacer):
        """Corre ``hacer`` sin que un error de la medición tumbe lo que se estaba haciendo."""
        try:
            with self.env.cr.savepoint():
                return hacer()
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — la medición de la Zona nunca hace fallar una factura
            _logger.exception('Zona de Ataque: falló «%s» en la factura %s', que, self.ids)
            return None

    def _invoice_paid_hook(self):
        res = super()._invoice_paid_hook()
        pagadas = self.filtered(lambda m: m.move_type == 'out_invoice' and not m.dcasa_historica
                                and m.payment_state in ('paid', 'in_payment'))
        if pagadas:
            self.env.flush_all()
            Atribucion = self.env['dcasa.za.atribucion']
            for move in pagadas:
                move._za_medir('atribuir la venta a la Zona', lambda move=move: Atribucion._atribuir_factura(move))
        return res

    def button_draft(self):
        for move in self.filtered(lambda m: m.move_type == 'out_invoice'):
            move._za_deshacer(self.env._('La factura %s volvió a borrador.', move.name))
        resultado = super().button_draft()
        self.filtered(lambda m: m.move_type == 'out_refund')._za_sincronizar_notas()
        return resultado

    def button_cancel(self):
        for move in self.filtered(lambda m: m.move_type == 'out_invoice'):
            move._za_deshacer(self.env._('Se canceló la factura %s.', move.name))
        resultado = super().button_cancel()
        self.filtered(lambda m: m.move_type == 'out_refund')._za_sincronizar_notas()
        return resultado

    def _post(self, soft=True):
        publicadas = super()._post(soft=soft)
        notas = publicadas.filtered(lambda m: m.move_type == 'out_refund')
        if notas:
            notas._za_sincronizar_notas()
        # Una factura que volvió a borrador (la venta quedó anulada) y se publica otra vez con su pago todavía puesto
        # vuelve a estar pagada sin que Odoo avise: la venta vuelve a contar, con las cifras de cuando se cobró.
        pagadas = publicadas.filtered(lambda m: m.move_type == 'out_invoice' and not m.dcasa_historica
                                      and m.payment_state in ('paid', 'in_payment'))
        for move in pagadas:
            move._za_medir('volver a contar la venta', lambda move=move: self.env[
                'dcasa.za.atribucion']._atribuir_factura(move, en_vivo=False))
        return publicadas

    def _za_deshacer(self, motivo):
        """La factura se deshace: la venta atribuida a la Zona deja de contar (con asientos contrarios)."""
        def hacer():
            ventas = self.env['dcasa.za.atribucion'].sudo().search([
                ('move_id', '=', self.id), ('estado', '=', 'activa')])
            ventas._anular(motivo)
        self._za_medir('anular la venta atribuida', hacer)

    def _za_sincronizar_notas(self):
        """Una nota de crédito se publicó (o se deshizo): lo devuelto de la factura original se pone al día."""
        def hacer():
            originales = self.sudo().mapped('reversed_entry_id')
            if originales:
                self.env['dcasa.za.atribucion'].sudo().search([
                    ('move_id', 'in', originales.ids), ('estado', '=', 'activa')])._sincronizar_devoluciones()
        self._za_medir('poner al día las devoluciones', hacer)


class AccountMoveLineZona(models.Model):
    _inherit = 'account.move.line'

    def _reconcile_post_hook(self, data):
        """Una nota de crédito suelta (sin ``reversed_entry_id``) que se concilia contra la factura de una venta
        atribuida es una devolución: se pone al día lo devuelto (idempotente) en el momento, sin esperar al cron."""
        res = super()._reconcile_post_hook(data)
        facturas = self.move_id.filtered(lambda m: m.move_type == 'out_invoice')
        if facturas:
            facturas._za_medir('poner al día las devoluciones de lo conciliado', lambda: self.env[
                'dcasa.za.atribucion'].sudo().search([('move_id', 'in', facturas.ids),
                                                      ('estado', '=', 'activa')])._sincronizar_devoluciones())
        return res
