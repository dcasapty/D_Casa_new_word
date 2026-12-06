"""Los dos asistentes de Caja para un comprobante de la Zona: «Validar» y «Rechazar con motivo».

«Validar» NO inventa reglas de dinero: registra el pago con el asistente «Pagar» de siempre (``account.payment.register``,
el mismo que usa Brian con ``registrar_pago`` y que revisa el primer abono de al menos la mitad, quién cobra y lo demás
en ``dcasa_base`` y ``dcasa_invoice``) sobre la factura publicada del pedido, y lo hace CON EL USUARIO DE CAJA (sin
``sudo``): lo que Caja no puede cobrar, aquí tampoco. Solo después el comprobante queda «Validado» con quién y cuándo.
Al quedar pagada la factura, el pedido vuelve al panel de ventas (``cierre_pago.py``: nunca hace fallar el pago).
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import UserError

from .comprobante import MAX_MOTIVO, es_caja

_logger = logging.getLogger(__name__)


class ZaComprobanteValidar(models.TransientModel):
    _name = 'dcasa.za.comprobante.validar'
    _description = 'Validar un comprobante de la Zona (Caja)'

    comprobante_id = fields.Many2one('dcasa.za.comprobante', 'Comprobante', required=True, readonly=True,
                                     ondelete='cascade')
    orden_id = fields.Many2one(related='comprobante_id.orden_id', string='Pedido')
    factura_id = fields.Many2one('account.move', 'Factura', readonly=True)
    currency_id = fields.Many2one(related='comprobante_id.currency_id')
    pendiente = fields.Monetary('Falta por cobrar', readonly=True)
    monto = fields.Monetary('Monto que pagó', required=True,
                            help='Lo que de verdad entró (el comprobante). El primer abono es de al menos la mitad del '
                                 'total: si es menos, lo registra Gerencia (el sistema lo revisa).')
    diario_id = fields.Many2one('account.journal', 'Cómo pagó (diario)', required=True,
                                domain="[('type', 'in', ('bank', 'cash'))]")
    fecha = fields.Date('Fecha del pago', required=True)
    aviso = fields.Char('Aviso', readonly=True)

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        comprobante = self.env['dcasa.za.comprobante'].browse(
            valores.get('comprobante_id') or self.env.context.get('default_comprobante_id')).exists()
        if comprobante:
            comprobante._exigir_caja()
            comprobante._exigir_pendiente()
            factura = comprobante.sudo()._factura_para_cobrar()
            valores.update({
                'comprobante_id': comprobante.id, 'factura_id': factura.id or False,
                'pendiente': factura.amount_residual if factura else 0.0,
                'monto': min(comprobante.sudo().monto_esperado, factura.amount_residual) if factura
                else comprobante.sudo().monto_esperado,
                'fecha': self.env['dcasa.reparto']._hoy(),
                'aviso': '' if factura else self.env._(
                    'Este pedido todavía no tiene una factura publicada: primero hay que confirmar la venta y '
                    'facturarla (Ventas); después se valida el comprobante.')})
        return valores

    def action_confirmar(self):
        """Registra el pago con «Pagar» (como Caja) y deja el comprobante validado."""
        self.ensure_one()
        comprobante = self.comprobante_id
        comprobante._exigir_caja()
        comprobante._exigir_pendiente()
        factura = comprobante.sudo()._factura_para_cobrar()
        if not factura:
            raise UserError(self.env._(
                'Este pedido todavía no tiene una factura publicada con saldo: primero hay que confirmar la venta y '
                'facturarla (Ventas). Después se valida el comprobante.'))
        moneda = factura.currency_id
        if moneda.compare_amounts(self.monto, 0) <= 0 or moneda.compare_amounts(self.monto, factura.amount_residual) > 0:
            raise UserError(self.env._('El monto tiene que ser mayor que cero y hasta lo que falta por cobrar (%s).',
                                       f'${factura.amount_residual:,.2f}'))
        # Con el usuario de Caja y SIN sudo: «Pagar» exige quién cobra y el primer abono de la mitad (los de siempre).
        asistente = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'amount': self.monto, 'journal_id': self.diario_id.id, 'payment_date': self.fecha})
        pagos = asistente._create_payments()
        comprobante.sudo().write({
            'estado': 'validado', 'resuelto_por': self.env.uid, 'resuelto_en': fields.Datetime.now(),
            'pago_id': pagos[:1].id or False, 'monto_pagado': self.monto, 'factura_id': factura.id})
        comprobante.sudo()._despues_de_resolver('validado')
        return {'type': 'ir.actions.act_window_close'}


class ZaComprobanteRechazar(models.TransientModel):
    _name = 'dcasa.za.comprobante.rechazar'
    _description = 'Rechazar un comprobante de la Zona (Caja)'

    comprobante_id = fields.Many2one('dcasa.za.comprobante', 'Comprobante', required=True, readonly=True,
                                     ondelete='cascade')
    motivo = fields.Char('Por qué se rechaza', required=True, size=MAX_MOTIVO,
                         help='Se lo decimos a la persona de la Zona para que le avise al cliente.')

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        comprobante = self.env['dcasa.za.comprobante'].browse(
            valores.get('comprobante_id') or self.env.context.get('default_comprobante_id')).exists()
        if comprobante:
            comprobante._exigir_caja()
            comprobante._exigir_pendiente()
            valores['comprobante_id'] = comprobante.id
        return valores

    def action_confirmar(self):
        self.ensure_one()
        comprobante = self.comprobante_id
        comprobante._exigir_caja()
        comprobante._exigir_pendiente()
        motivo = ' '.join((self.motivo or '').split())[:MAX_MOTIVO]
        if len(motivo) < 3:
            raise UserError(self.env._('Escribe por qué se rechaza el comprobante.'))
        comprobante.sudo().write({'estado': 'rechazado', 'motivo_rechazo': motivo, 'resuelto_por': self.env.uid,
                                  'resuelto_en': fields.Datetime.now()})
        comprobante.sudo()._despues_de_resolver('rechazado')
        return {'type': 'ir.actions.act_window_close'}
