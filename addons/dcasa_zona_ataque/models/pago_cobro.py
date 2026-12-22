"""«¿Entró este pago?» con un solo toque: lo común de WhatsApp (``pago_wa.py``) y del Inicio (``pago_inicio.py``).

«Sí entró» registra el monto COMPLETO que falta por cobrar, por el mismo camino que «Validar»
(``_registrar_el_pago``), con el usuario que contesta y sin sudo. Si el pedido todavía no tiene factura, antes hace lo
que hoy hace una persona a mano, en ese orden: confirma la venta (``action_confirm``: entrega decidida, apartados,
combos, datos del cliente…), crea la factura del pedido (``_create_invoices``) y la publica (``action_post``). Todo en
la misma transacción: si una regla lo frena, no queda nada a medias.

Un abono (menos de lo que falta) no se registra por aquí: se hace en Odoo, con «Validar».

Una transferencia nunca se registra dos veces. Un toque no sabe si el pago que falta es OTRO o el mismo que alguien ya
registró, así que ante la duda no pregunta ni registra: el comprobante queda «a mano» (``_por_que_a_mano``) y una
persona lo resuelve en Odoo, con «Validar» o, si ya estaba, con «Ya está registrado».
"""
from contextlib import contextmanager
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.wa_interno import GRUPOS_DEL_DIRECTORIO, exigir_gerencia_persona
from odoo.addons.website_dcasa.models.campana import PAGO_EN_BORRADOR_RECIENTE
from odoo.exceptions import AccessError, UserError

from .comprobante import es_caja

DIARIO_DE_LA_FORMA = {'yappy': 'pagos_diario_yappy_id', 'transferencia': 'pagos_diario_transferencia_id'}
DIARIO_SIN_FORMA = 'pagos_diario_otra_id'
INTERRUPTORES = frozenset({'pagos_wa_activo', 'pagos_inicio_activo', 'pagos_diario_yappy_id',
                           'pagos_diario_transferencia_id', DIARIO_SIN_FORMA})
# Caja pudo ver entrar la transferencia y registrarla un rato antes de que el cliente mandara la foto.
ANTES_DE_LA_FOTO = timedelta(hours=2)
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

    a_mano = fields.Boolean('Se resuelve en Odoo', readonly=True, copy=False,
                            help='Un toque no lo puede registrar (el motivo está al lado): lo resuelve Caja, aquí.')

    # ------------------------------------------------------------------
    # ¿Puede ser un pago que ya está?
    # ------------------------------------------------------------------

    @api.private
    def _por_que_a_mano(self):
        """Por qué un toque NO puede registrar este pago, o ``''``: podría ser la misma transferencia dos veces."""
        self.ensure_one()
        comprobante = self.sudo()
        if comprobante.a_mano:
            return comprobante.wa_freno or self.env._('hay que revisarlo a mano.')
        desde = (comprobante.mensaje_id.ts or comprobante.enviado_en or comprobante.create_date) - ANTES_DE_LA_FOTO
        if comprobante._hubo_otro_movimiento(desde):
            return self.env._('este pedido tuvo otro pago o una devolución por la misma hora de la foto o después, y '
                              'puede ser la misma transferencia.')
        if comprobante._otro_comprobante_igual(desde):
            return self.env._('ya hay otro comprobante que puede ser de esta misma transferencia.')
        ahora = comprobante._por_cobrar()
        if comprobante.currency_id.compare_amounts(ahora, comprobante.monto_esperado) != 0:
            return self.env._('lo que falta por cobrar cambió de %(antes)s a %(ahora)s desde que se mandó.',
                              antes=dinero(comprobante.monto_esperado), ahora=dinero(ahora))
        return ''

    def _hubo_otro_movimiento(self, desde):
        """¿Entró o salió dinero de este pedido desde ``desde``? En línea (aunque sea una parte), un pago o una
        devolución (aunque después lo hayan anulado), una nota de crédito, o algo conciliado con su factura."""
        self.ensure_one()
        orden = self.orden_id
        transacciones = orden.transaction_ids | orden.transaction_ids.child_transaction_ids
        if transacciones.filtered(lambda t: t.state in ('authorized', 'done')
                                  and (t.last_state_change or t.create_date) >= desde):
            return True
        facturas = orden.invoice_ids | orden.invoice_ids.reversal_move_ids
        if facturas.filtered(lambda f: f.move_type == 'out_refund' and f.state == 'posted' and f.create_date >= desde):
            return True
        lineas = facturas.line_ids.filtered(lambda linea: linea.account_id.account_type == 'asset_receivable')
        # sudo-contable-ok: solo mira si se concilió algo con las facturas (out_invoice) de este pedido.
        if self.env['account.partial.reconcile'].sudo().search_count([
                ('create_date', '>=', desde),
                '|', ('debit_move_id', 'in', lineas.ids), ('credit_move_id', 'in', lineas.ids)], limit=1):
            return True
        # Los del cliente que no están en la factura de OTRO pedido: sueltos, anulados o de este.
        # sudo-contable-ok: solo mira si hay pagos de este cliente; no devuelve ninguno.
        pagos = self.env['account.payment'].sudo().search([
            ('partner_id', 'child_of', orden.partner_id.commercial_partner_id.id), ('create_date', '>=', desde),
            ('state', '!=', 'draft')])
        return bool(pagos.filtered(lambda p: not p.reconciled_invoice_ids or p.reconciled_invoice_ids & facturas))

    def _otro_comprobante_igual(self, desde):
        """¿Otro comprobante puede ser de esta transferencia? Uno de este pedido ya resuelto como pagado, uno del mismo
        cliente validado por el mismo monto, o la misma foto en cualquier pedido."""
        self.ensure_one()
        otros = self.sudo().search([('id', '!=', self.id), ('estado', 'in', ('validado', 'cerrado')),
                                    ('resuelto_en', '>=', desde), '|', ('orden_id', '=', self.orden_id.id),
                                    ('partner_id', 'child_of', self.orden_id.partner_id.commercial_partner_id.id)])
        if otros.filtered(lambda c: c.orden_id == self.orden_id or self.currency_id.compare_amounts(
                c.monto_pagado, self.monto_esperado) == 0):
            return True
        fotos = [suma for suma in self.adjunto_ids.mapped('checksum') if suma]
        misma_foto = self.sudo().search([('id', '!=', self.id), ('estado', '!=', 'rechazado'),
                                         ('adjunto_ids.checksum', 'in', fotos)]) if fotos else self.browse()
        # Dos por validar del MISMO pedido: se pregunta por el primero, y al resolverlo el otro cae en lo de arriba.
        return bool(misma_foto.filtered(lambda c: c.estado != 'pendiente' or c.orden_id != self.orden_id))

    @api.private
    def _pago_en_linea_en_curso(self):
        """¿El cliente está pagando este pedido en línea ahora mismo?"""
        self.ensure_one()
        reciente = fields.Datetime.now() - PAGO_EN_BORRADOR_RECIENTE
        return bool(self.sudo().orden_id.transaction_ids.filtered(
            lambda t: t.state in ('pending', 'authorized')
            or (t.state == 'draft' and t.create_date and t.create_date > reciente)))

    @api.private
    def _dejar_a_mano(self, porque):
        """Deja de preguntarse y de poder registrarse con un toque: lo resuelve Caja en Odoo."""
        self.sudo().write({'a_mano': True, 'wa_freno': porque})

    @api.private
    def _entro_otro_monto(self, canal):
        """«Entró otro monto»: no registra ni rechaza nada. Queda para resolver en Odoo y se le dice a quien lo mandó.
        Como el usuario de ``self``; quien llama ya bloqueó el comprobante y vio que sigue por validar."""
        self.ensure_one()
        self._exigir_caja()
        quien, comprobante = self.env.user, self.sudo()
        orden = comprobante.orden_id
        comprobante._dejar_a_mano(self.env._('%s dice que entró otro monto.', quien.name))
        orden.message_post(body=self.env._(
            '%(quien)s dice que del comprobante de %(orden)s entró otro monto (%(por)s). No se registró nada: se '
            'resuelve en la bandeja de comprobantes.', quien=quien.name, orden=orden.name,
            por=self.env._('por WhatsApp') if canal == 'whatsapp' else self.env._('desde el Inicio')),
            subtype_xmlid='mail.mt_note')
        comprobante._avisar_a_quien_lo_mando(self.env._(
            '⚠️ Del comprobante de %(cliente)s (pedido %(orden)s) entró otro monto, no %(monto)s. Todavía no está '
            'registrado: Caja lo resuelve en Odoo.', cliente=comprobante.partner_id.display_name, orden=orden.name,
            monto=dinero(comprobante.monto_esperado)), self.env['res.users'],
            resumen=self.env._('Entró otro monto'))
        self._despertar_pagos()

    def action_ya_registrado(self):
        """«Ya está registrado»: era un pago que ya estaba (o ya se devolvió). Lo cierra sin registrar nada."""
        self.ensure_one()
        self._exigir_caja()
        self._bloquear()
        self._exigir_pendiente()
        if not self.sudo().a_mano:
            raise UserError(self.env._('Este comprobante todavía se puede validar o rechazar.'))
        self.sudo().write({'estado': 'cerrado', 'resuelto_por': self.env.uid, 'resuelto_en': fields.Datetime.now(),
                           'resuelto_canal': 'odoo'})
        self.sudo().orden_id.message_post(body=self.env._(
            '%s cerró el comprobante sin registrar nada: ese pago ya estaba resuelto.', self.env.user.name),
            subtype_xmlid='mail.mt_note')
        self._despertar_pagos()

    @api.private
    def _avisar_a_validadores(self, texto):
        """A quienes validan pagos: por el WhatsApp interno o, si está apagado o no hay nadie, una tarea en el
        pedido."""
        self.ensure_one()
        Cola, orden = self.env['dcasa.wa.interno.mensaje'], self.sudo().orden_id
        if self._pagos_encendidos()[0]:
            filas = self.env['dcasa.wa.interno'].sudo().search([('valida_pagos', '=', True)])
            if [f for f in filas if self._puede_validar(f.usuario_id) and Cola._poner(f.usuario_id, texto)]:
                return
        grupo = self.env.ref('dcasa_base.group_caja')
        cajas = self.env['res.users'].sudo().search([('all_group_ids', 'in', grupo.ids), ('share', '=', False)])
        for caja in cajas.filtered(lambda u: not u._is_superuser() and self._puede_validar(u))[:3]:
            orden.with_context(mail_activity_quick_update=True).activity_schedule(
                'mail.mail_activity_data_todo', user_id=caja.id, summary=self.env._('Revisar un posible pago doble'),
                note=texto)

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
            if self._pago_en_linea_en_curso():
                raise UserError(self.env._('El cliente está pagando este pedido en línea ahora mismo. Espera a que '
                                           'termine y revisa si también entró esta transferencia.'))
            porque = self._por_que_a_mano()
            if porque:
                raise UserError(self.env._('No se registró nada: %s Resuélvelo en Odoo.', porque))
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
        """El pedido se pagó por otro lado (en Caja): su comprobante ya no espera. Devuelve cuántos cerró.

        Si se pagó EN LÍNEA no se cierra: el cliente mandó además una transferencia y puede haber pagado dos veces.
        Queda para revisar en Odoo y se le avisa una vez a quien valida."""
        cerrados = 0
        for comprobante in self.sudo().search([('estado', '=', 'pendiente')], order='id'):
            if not comprobante._ya_pagado():
                continue
            comprobante._bloquear()
            if comprobante.estado != 'pendiente':
                continue
            if comprobante.orden_id.transaction_ids.filtered(lambda t: t.state == 'done'):
                porque = self.env._('el pedido se pagó en línea y el cliente también mandó este comprobante: puede '
                                    'haber pagado dos veces.')
                if comprobante.wa_freno != porque:
                    comprobante._dejar_a_mano(porque)
                    texto = self.env._(
                        '⚠️ %(cliente)s pagó en línea el pedido %(orden)s y también mandó un comprobante de '
                        '%(monto)s. Puede haber pagado dos veces: revisa la cuenta y, si entró, hay que devolvérselo.',
                        cliente=comprobante.partner_id.display_name, orden=comprobante.orden_id.name,
                        monto=dinero(comprobante.monto_esperado))
                    comprobante.orden_id.message_post(body=texto, subtype_xmlid='mail.mt_note')
                    comprobante._avisar_a_validadores(texto)
                continue
            comprobante.write({'estado': 'cerrado', 'resuelto_en': fields.Datetime.now(),
                               'resuelto_canal': 'sistema'})
            comprobante.orden_id.message_post(
                body=self.env._('El pedido se pagó por otro lado: el comprobante que esperaba en Caja se cerró solo.'),
                subtype_xmlid='mail.mt_note')
            cerrados += 1
        return cerrados

    @api.model
    def _apartar_los_de_a_mano(self):
        """Sin WhatsApp (que lo hace al repartir): deja marcados los que un toque no puede registrar."""
        for comprobante in self.sudo().search([('estado', '=', 'pendiente'), ('a_mano', '=', False)], order='id'):
            porque = comprobante._por_que_a_mano()
            if porque:
                comprobante._dejar_a_mano(porque)

    @api.model
    def _puede_validar(self, usuario):
        return es_caja(usuario) and usuario.active
