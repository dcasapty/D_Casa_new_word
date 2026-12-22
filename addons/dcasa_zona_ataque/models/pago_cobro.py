"""«¿Entró este pago?» con un solo toque: lo común de WhatsApp (``pago_wa.py``) y del Inicio (``pago_inicio.py``).

«Sí entró» registra el monto COMPLETO que falta por cobrar, por el mismo camino que «Validar»
(``_registrar_el_pago``), con el usuario que contesta y sin sudo. Si el pedido todavía no tiene factura, antes hace lo
que hoy hace una persona a mano, en ese orden: confirma la venta (``action_confirm``: entrega decidida, apartados,
combos, datos del cliente…), crea la factura del pedido (``_create_invoices``) y la publica (``action_post``). Todo en
la misma transacción: si una regla lo frena, no queda nada a medias.

Un abono (menos de lo que falta) no se registra por aquí: se hace en Odoo, con «Validar».
"""
from contextlib import contextmanager

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.wa_interno import GRUPOS_DEL_DIRECTORIO, exigir_gerencia_persona
from odoo.exceptions import AccessError, UserError

from .comprobante import es_caja

DIARIO_DE_LA_FORMA = {'yappy': 'pagos_diario_yappy_id', 'transferencia': 'pagos_diario_transferencia_id'}
DIARIO_SIN_FORMA = 'pagos_diario_otra_id'
INTERRUPTORES = frozenset({'pagos_wa_activo', 'pagos_inicio_activo', 'pagos_diario_yappy_id',
                           'pagos_diario_transferencia_id', DIARIO_SIN_FORMA})
DOMINIO_DIARIO = "[('type', 'in', ('bank', 'cash'))]"


def dinero(valor):
    return f'${valor:,.2f}'


@contextmanager
def todo_o_nada(env):
    """Un savepoint que también olvida lo que quedó para después del commit (los Telegram de «venta nueva» o «entró un
    pago»): si el pago se deshace, nadie recibe un aviso de algo que no pasó."""
    cola = env.cr.postcommit
    antes = list(cola._funcs)
    try:
        with env.cr.savepoint():
            yield
    except Exception:
        cola._funcs.clear()
        cola._funcs.extend(antes)
        env.invalidate_all()
        raise


class ZaAjustesPagos(models.Model):
    _inherit = 'dcasa.za.ajustes'

    pagos_wa_activo = fields.Boolean(
        'Validar pagos por WhatsApp', default=False, tracking=True, groups=GRUPOS_DEL_DIRECTORIO,
        help='Encendido, cada comprobante que se manda a Caja le llega por el WhatsApp interno a quien «Valida pagos», '
             'con la imagen y el monto, y contesta 1 (entró) o 2 (no entró). Necesita «WhatsApp interno» encendido en '
             'Ajustes de Juan. Apagado (de fábrica): se valida en Odoo como siempre.')
    pagos_inicio_activo = fields.Boolean(
        '«Pagos por validar» en el Inicio', default=False, tracking=True, groups=GRUPOS_DEL_DIRECTORIO,
        help='Encendido, quien puede cobrar ve en su Inicio los comprobantes que esperan, con «Sí entró» y «No entró». '
             'Apagado (de fábrica): el Inicio queda como siempre.')
    pagos_diario_yappy_id = fields.Many2one(
        'account.journal', 'Yappy entra en', domain=DOMINIO_DIARIO, groups=GRUPOS_DEL_DIRECTORIO, tracking=True,
        help='El diario en que se registra un pago por Yappy con «Sí entró». Vacío: el único que se llame Yappy.')
    pagos_diario_transferencia_id = fields.Many2one(
        'account.journal', 'Una transferencia entra en', domain=DOMINIO_DIARIO, groups=GRUPOS_DEL_DIRECTORIO,
        tracking=True)
    pagos_diario_otra_id = fields.Many2one(
        'account.journal', 'Si no dice cómo pagó, entra en', domain=DOMINIO_DIARIO, groups=GRUPOS_DEL_DIRECTORIO,
        tracking=True, help='Vacío: esos comprobantes se validan en Odoo, donde se escoge el diario.')

    def write(self, vals):
        if INTERRUPTORES & set(vals):
            exigir_gerencia_persona(self.env)
        resultado = super().write(vals)
        if vals.get('pagos_wa_activo') is False:
            self.env['dcasa.za.pago.pregunta']._apagar()
        return resultado


class ZaComprobanteCobro(models.Model):
    _inherit = 'dcasa.za.comprobante'

    @api.private
    def _ya_pagado(self):
        """¿El pedido ya está pagado COMPLETO por otro lado? Un pago real (no una nota de crédito) que no deja nada por
        cobrar ni por facturar, o el total pagado en línea."""
        self.ensure_one()
        orden = self.sudo().orden_id
        moneda = orden.currency_id
        en_linea = sum(orden.transaction_ids.filtered(lambda t: t.state == 'done').mapped('amount'))
        if en_linea and moneda.compare_amounts(en_linea, orden.amount_total) >= 0:
            return True
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        return bool(facturas) and orden.invoice_status != 'to invoice' \
            and moneda.is_zero(sum(facturas.mapped('amount_residual'))) \
            and self.env['dcasa.za.caso']._za_pago_confirmado(orden)

    @api.private
    def _por_cobrar(self):
        """Lo que falta por cobrar AHORA (la misma cuenta que al mandarlo a Caja)."""
        self.ensure_one()
        comprobante = self.sudo()
        factura = comprobante._factura_para_cobrar()
        if factura:
            return factura.amount_residual
        if comprobante._ya_pagado():
            return 0.0
        orden = comprobante.orden_id
        facturado = sum(f.amount_total if f.move_type == 'out_invoice' else -f.amount_total
                        for f in orden.invoice_ids if f.state == 'posted')
        return max(orden.amount_total - facturado, 0.0)

    @api.private
    def _diario_para_cobrar(self):
        """El diario según cómo dijo que pagó, o vacío si no se sabe (no se adivina)."""
        self.ensure_one()
        comprobante = self.sudo()
        Diario = self.env['account.journal']
        campo = DIARIO_DE_LA_FORMA.get(comprobante.forma, DIARIO_SIN_FORMA)
        diario = self.env['dcasa.za.ajustes'].obtener()[campo]
        if not diario and comprobante.forma == 'yappy':
            # sudo-contable-ok: solo busca cuál es el diario de Yappy; el pago lo registra la persona, sin sudo.
            posibles = Diario.sudo().search([
                ('type', 'in', ('bank', 'cash')), ('name', 'ilike', 'yappy'),
                ('company_id', '=', comprobante.orden_id.company_id.id)])
            diario = posibles if len(posibles) == 1 else Diario
        return Diario.browse(diario.id) if diario else Diario

    @api.private
    def _confirmar_y_facturar(self):
        """La factura publicada del pedido, haciendo lo que falte, con el usuario de ``self`` y sus reglas."""
        self.ensure_one()
        orden = self.orden_id
        if orden.state == 'cancel':
            raise UserError(self.env._('El pedido %s está cancelado.', orden.name))
        falta = self.env['dcasa.za.caso']._za_lo_que_falta_para_entregar(orden)
        if falta:
            raise UserError(self.env._('Antes de confirmar, %s', falta))
        if orden.state in ('draft', 'sent'):
            orden.action_confirm()
        borradores = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'draft')
        if len(borradores) > 1:
            raise UserError(self.env._('El pedido %s tiene varias facturas en borrador: publica la que va.',
                                       orden.name))
        factura = borradores or orden._create_invoices()
        factura.action_post()
        return factura

    @api.private
    def _cobrar_completo(self, monto, canal):
        """«Sí entró»: confirma y factura si hace falta, y registra ``monto``, que tiene que ser justo lo que falta.
        Como el usuario de ``self`` (sin sudo). Cualquier regla que lo frene es un ``UserError`` y no queda nada."""
        self.ensure_one()
        if self.env.su:
            raise AccessError(self.env._('Un pago lo registra una persona, con su usuario.'))
        with todo_o_nada(self.env):
            self._exigir_caja()
            self._bloquear()
            self._exigir_pendiente()
            diario = self._diario_para_cobrar()
            if not diario:
                raise UserError(self.env._('No sé en qué cuenta entró. Valídalo en Odoo, donde se escoge el diario.'))
            factura = self.sudo()._factura_para_cobrar().with_env(self.env) or self._confirmar_y_facturar()
            if factura.currency_id.compare_amounts(factura.amount_residual, monto) != 0:
                raise UserError(self.env._(
                    'La factura %(factura)s tiene por cobrar %(falta)s, no %(monto)s. Valídalo en Odoo.',
                    factura=factura.name, falta=dinero(factura.amount_residual), monto=dinero(monto)))
            self._registrar_el_pago(factura, monto, diario, self.env['dcasa.reparto']._hoy(), canal)

    @api.model
    def _pagos_encendidos(self):
        """``(por WhatsApp, en el Inicio)``. Por WhatsApp hacen falta los dos interruptores."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        return (bool(ajustes.pagos_wa_activo and self.env['dcasa.wa.interno']._encendido()),
                bool(ajustes.pagos_inicio_activo))

    @api.model
    def _despertar_pagos(self):
        if any(self._pagos_encendidos()):
            cron = self.env.ref('dcasa_zona_ataque.ir_cron_za_pagos', raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger()

    @api.model_create_multi
    def create(self, vals_list):
        comprobantes = super().create(vals_list)
        self._despertar_pagos()
        return comprobantes

    @api.private
    def _despues_de_resolver(self, estado):
        resultado = super()._despues_de_resolver(estado)
        self._despertar_pagos()   # la pregunta que quedó abierta por WhatsApp se cancela
        return resultado

    @api.model
    def _cerrar_los_ya_pagados(self):
        """El pedido se pagó por otro lado (en línea, en Caja): su comprobante ya no espera. Devuelve cuántos cerró."""
        cerrados = 0
        for comprobante in self.sudo().search([('estado', '=', 'pendiente')], order='id'):
            if not comprobante._ya_pagado():
                continue
            comprobante._bloquear()
            if comprobante.estado != 'pendiente':
                continue
            comprobante.write({'estado': 'cerrado', 'resuelto_en': fields.Datetime.now(),
                               'resuelto_canal': 'sistema'})
            comprobante.orden_id.message_post(
                body=self.env._('El pedido se pagó por otro lado: el comprobante que esperaba en Caja se cerró solo.'),
                subtype_xmlid='mail.mt_note')
            cerrados += 1
        return cerrados

    @api.model
    def _puede_validar(self, usuario):
        return es_caja(usuario) and usuario.active
