"""El envío no es venta: se le debe al chofer y se le paga por entrega (la dueña, 2026-12-10).

Pedido de la dueña: «los envíos los tienen que descontar a nivel contable… lo estamos trabajando con unos empleados que
son externos… hay que pagarles; si no, se inflaría la contabilidad… preferiblemente no en el dashboard, pero sí a nivel
contable, que lo podamos ver en los balances». Con las palabras de D'CASA («chofer», docs/UBICACION.md) y con varios
choferes externos: el de siempre sale de una vez y quien paga puede escoger otro.

* **Los ajustes** (de la empresa, vacíos de fábrica; los cambian Gerencia y contabilidad desde Envíos › Ajustes de
  envíos por pagar o con ``cambiar_ajustes_de_envios_por_pagar``): la **cuenta de los envíos por pagar** (solo una
  cuenta de pasivo corriente o no corriente, nunca la de proveedores; el número lo escoge la contadora: PENDIENTE), el
  **chofer de siempre** (el que sale de una vez al pagar) y el **diario con que se le paga** (banco o efectivo). Con la
  cuenta vacía, el envío se factura como siempre (como venta) y nada de esto corre.
* **La factura** sigue llevando el envío (el cliente paga productos y envío), pero con la cuenta puesta sus líneas (las
  de ``_dcasa_es_envio``: el envío y, si la hay, la línea de la promoción; no el «Retiro en tienda» en $0) van a esa
  cuenta de pasivo y no a ventas (``_prepare_invoice_line``). El ITBMS, si la línea lo lleva, sigue yendo a su cuenta de
  impuesto: al pasivo va el monto sin ITBMS. El estado de resultados ya no lo cuenta como venta; el balance general lo
  muestra como su propia fila del pasivo.
* **Pagarle al chofer:** cuando Bodega valida la salida de una entrega cuya venta llevó envío a esa cuenta, con los
  tres ajustes puestos, queda un **envío por pagar** (``dcasa.envio.por.pagar``) por lo que las facturas le
  acreditaron a la cuenta. Nunca hace fallar la entrega. Lo confirma una persona de contabilidad o Gerencia: en la
  pantalla (Envíos › Envíos por pagar, donde escoge o confirma el chofer que lo llevó) o con «Permitir» en Telegram
  (al chofer de siempre; es una acción sensible de Brian, ``pagar_envio_al_chofer``). Al confirmar se hacen la factura
  del proveedor al chofer (una línea contra la misma cuenta de pasivo, que queda en cero) y su pago con el diario de los
  ajustes, como esa persona y sin ``sudo`` en la contabilidad.
* **Una sola vez por venta:** un envío por pagar por venta (índice único; una entrega en dos partes no paga dos
  veces) y la fila se bloquea antes de pagar: dos toques a la vez no duplican nada.
* **Si la factura cambió** después del despacho (una nota de crédito, otra factura), no se paga nada: el monto ya no es
  el que se le enseñó a la persona. Qué se le paga al chofer en ese caso lo deciden Gerencia y la contadora (no hay
  regla todavía; ver docs/CONTABILIDAD.md).
"""
import logging

from odoo import Command, api, fields, models
from odoo.addons.dcasa_brian.models.herramientas_comun import moneda
from odoo.addons.dcasa_invoice.models import lineas as lineas_factura
from odoo.exceptions import AccessError, UserError, ValidationError

_logger = logging.getLogger(__name__)

# Gerencia (lo implica) y contabilidad.
GRUPO_PAGA = 'account.group_account_user'
# Solo pasivo: «por pagar» (``liability_payable``) no, porque Odoo usa esa cuenta para el saldo de los proveedores.
TIPOS_PASIVO = ('liability_current', 'liability_non_current')
TIPOS_DIARIO = ('bank', 'cash')
ESTADOS = [('por_pagar', 'Por pagar'), ('pagado', 'Pagado')]
# A cuántas personas (con Telegram vinculado) les llega el aviso con «Permitir».
MAX_AVISOS = 10
HERRAMIENTA = 'pagar_envio_al_chofer'
SIN_PERMISO = 'Pagarle el envío al chofer y sus ajustes son de contabilidad: lo hacen Gerencia o contabilidad.'
AYUDA_CUENTA = ('Cuenta de pasivo donde va el envío de cada factura: lo que el cliente paga por el envío se le debe al '
                'chofer, no es venta. Vacía, el envío se factura como venta, como siempre. El número lo escoge la '
                'contadora.')
AYUDA_CHOFER = ('El chofer que sale de una vez al pagar un envío (y en el aviso de Telegram). Al pagar desde la '
                'pantalla se puede escoger otro.')
AYUDA_DIARIO = 'Banco o efectivo con que se le paga el envío al chofer.'


def puede_pagar(usuario):
    return bool(usuario.has_group(GRUPO_PAGA))


class ResCompanyEnviosPorPagar(models.Model):
    _inherit = 'res.company'

    dcasa_envio_cuenta_pasivo_id = fields.Many2one(
        'account.account', 'Cuenta de los envíos por pagar', domain=[('account_type', 'in', TIPOS_PASIVO)],
        ondelete='restrict', help=AYUDA_CUENTA)
    dcasa_envio_chofer_id = fields.Many2one('res.partner', 'Chofer de siempre', ondelete='restrict',
                                            help=AYUDA_CHOFER)
    dcasa_envio_diario_id = fields.Many2one(
        'account.journal', 'Diario con que se le paga al chofer', domain=[('type', 'in', TIPOS_DIARIO)],
        ondelete='restrict', help=AYUDA_DIARIO)

    @api.constrains('dcasa_envio_cuenta_pasivo_id', 'dcasa_envio_diario_id')
    def _dcasa_envio_por_pagar_revisar(self):
        for empresa in self:
            cuenta = empresa.dcasa_envio_cuenta_pasivo_id
            if cuenta and cuenta.account_type not in TIPOS_PASIVO:
                raise ValidationError(self.env._(
                    'La cuenta de los envíos por pagar tiene que ser de pasivo (corriente o no corriente): %s no lo '
                    'es.', cuenta.display_name))
            Cuentas = self.env['account.account'].sudo()
            if cuenta and not Cuentas.search_count(
                    [*Cuentas._check_company_domain(empresa), ('id', '=', cuenta.id)], limit=1):
                raise ValidationError(self.env._(
                    'La cuenta de los envíos por pagar tiene que ser de esta empresa: %s no lo es.',
                    cuenta.display_name))
            diario = empresa.dcasa_envio_diario_id
            if diario and diario.type not in TIPOS_DIARIO:
                raise ValidationError(self.env._(
                    'El diario con que se le paga al chofer tiene que ser de banco o de efectivo: %s no lo es.',
                    diario.display_name))
            if diario and diario.company_id not in empresa.parent_ids:
                raise ValidationError(self.env._(
                    'El diario con que se le paga al chofer tiene que ser de esta empresa: %s no lo es.',
                    diario.display_name))

    def _dcasa_envio_por_pagar_faltan(self):
        """Los nombres de los ajustes que faltan para pagarle al chofer (vacío: están los tres)."""
        self.ensure_one()
        empresa = self.sudo()
        nombres = {'dcasa_envio_cuenta_pasivo_id': 'la cuenta de los envíos por pagar',
                   'dcasa_envio_chofer_id': 'el chofer de siempre',
                   'dcasa_envio_diario_id': 'el diario con que se le paga'}
        return [texto for campo, texto in nombres.items() if not empresa[campo]]

    def _dcasa_envio_por_pagar_poner(self, cuenta, chofer, diario):
        """Escribe los tres ajustes (quien llama ya comprobó el permiso: escribir en la empresa es de administradores,
        por eso el ``sudo``) y deja la nota de quién los cambió en la ficha de la empresa."""
        self.ensure_one()
        antes = self._dcasa_envio_por_pagar_texto()
        self.sudo().write({'dcasa_envio_cuenta_pasivo_id': cuenta.id or False,
                           'dcasa_envio_chofer_id': chofer.id or False,
                           'dcasa_envio_diario_id': diario.id or False})
        despues = self._dcasa_envio_por_pagar_texto()
        if antes != despues:
            self.partner_id.sudo().message_post(
                body=self.env._('Ajustes de envíos por pagar cambiados por %(quien)s. Antes: %(antes)s. Ahora: '
                                '%(ahora)s.', quien=self.env.user.name, antes=antes, ahora=despues),
                subtype_xmlid='mail.mt_note')
        return despues

    def _dcasa_envio_por_pagar_texto(self):
        empresa = self.sudo()
        return '; '.join((
            self.env._('cuenta: %s', empresa.dcasa_envio_cuenta_pasivo_id.display_name or self.env._('vacía')),
            self.env._('chofer de siempre: %s', empresa.dcasa_envio_chofer_id.display_name or self.env._('vacío')),
            self.env._('diario: %s', empresa.dcasa_envio_diario_id.display_name or self.env._('vacío'))))


class SaleOrderLineEnviosPorPagar(models.Model):
    _inherit = 'sale.order.line'

    def _prepare_invoice_line(self, **optional_values):
        """Con la cuenta puesta, el envío de la factura va al pasivo «envíos por pagar», no a ventas. El «Retiro en
        tienda» ($0) no es un envío que se le pague a nadie: se queda como está."""
        valores = super()._prepare_invoice_line(**optional_values)
        if (not self.display_type and valores.get('display_type', 'product') == 'product'
                and self._dcasa_es_envio() and not self._dcasa_es_retiro()):
            cuenta = self.order_id.company_id.sudo().dcasa_envio_cuenta_pasivo_id
            if cuenta:
                valores['account_id'] = cuenta.id
        return valores


class DcasaTableroEnvios(models.AbstractModel):
    """El Inicio y Brian muestran los productos y los envíos por separado, y el cuadre con Contabilidad no ve una
    diferencia falsa cuando el envío va a la cuenta de pasivo."""
    _inherit = 'dcasa.tablero'

    @api.model
    def _lineas_de_envio(self, lineas):
        """Además del método de entrega: el envío por zona, la promoción del envío y el producto de flete
        (``_dcasa_es_envio``), también en una factura hecha a mano sin venta."""
        de_flete = lineas_factura.productos_de_flete(lineas.product_id | lineas.sale_line_ids.product_id)

        def es(linea):
            if linea.product_id in de_flete:
                return True
            return any(venta._dcasa_es_envio(de_flete) for venta in linea.sale_line_ids)
        return lineas.filtered(es)

    @api.model
    def _lineas_de_venta_de_envio(self, lineas):
        de_flete = lineas_factura.productos_de_flete(lineas.product_id)
        return lineas.filtered(lambda linea: linea._dcasa_es_envio(de_flete))

    @api.model
    def _cuentas_fuera_de_ingresos(self):
        """La cuenta de los envíos por pagar: lo que la factura manda ahí no es venta (la lectura de los asientos la
        hace ``dcasa_interfaz``, solo sobre facturas de cliente)."""
        return super()._cuentas_fuera_de_ingresos() | self.env.companies.sudo().dcasa_envio_cuenta_pasivo_id


class DcasaEnvioPorPagar(models.Model):
    _name = 'dcasa.envio.por.pagar'
    _description = 'Envío por pagar al chofer'
    _order = 'estado desc, id desc'

    name = fields.Char('Envío', required=True, readonly=True)
    orden_id = fields.Many2one('sale.order', 'Venta', required=True, readonly=True, index=True, ondelete='restrict')
    entrega_id = fields.Many2one('stock.picking', 'Entrega', readonly=True, ondelete='set null')
    cliente_id = fields.Many2one(related='orden_id.partner_id', string='Cliente')
    company_id = fields.Many2one('res.company', 'Empresa', required=True, readonly=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    monto = fields.Monetary('Monto', readonly=True,
                            help='Lo que las facturas de la venta llevaron a la cuenta de los envíos por pagar, sin '
                                 'ITBMS.')
    estado = fields.Selection(ESTADOS, default='por_pagar', required=True, readonly=True, index=True)
    chofer_id = fields.Many2one('res.partner', 'Chofer', readonly=True, ondelete='restrict',
                                help='A quién se le pagó el envío.')
    factura_id = fields.Many2one('account.move', 'Factura del chofer', readonly=True, ondelete='restrict')
    pago_id = fields.Many2one('account.payment', 'Pago', readonly=True, ondelete='restrict')
    pagado_por = fields.Many2one('res.users', 'Lo pagó', readonly=True)
    pagado_el = fields.Datetime('Pagado el', readonly=True)
    # Las acciones de Brian que se mandaron por Telegram con «Permitir» (para cerrarlas cuando alguien paga).
    avisos = fields.Json(readonly=True, groups='base.group_system')

    _un_pago_por_venta = models.UniqueIndex('(orden_id)', 'El envío de esa venta ya está por pagarle al chofer.')

    # ------------------------------------------------------------------
    # Preparar (al validar la salida)
    # ------------------------------------------------------------------

    @api.model
    def _monto_de_la_venta(self, orden):
        """Lo que las facturas publicadas de la venta acreditaron a la cuenta de los envíos por pagar (en las líneas de
        envío; una nota de crédito lo resta). Solo facturas de cliente: ``out_invoice``/``out_refund``."""
        orden = orden.sudo()
        cuenta = orden.company_id.dcasa_envio_cuenta_pasivo_id
        if not cuenta:
            return 0.0
        facturas = orden.invoice_ids.filtered(
            lambda m: m.move_type in ('out_invoice', 'out_refund') and m.state == 'posted')
        lineas = facturas.line_ids.filtered(
            lambda ln: ln.account_id == cuenta and any(sl._dcasa_es_envio() for sl in ln.sale_line_ids))
        return orden.company_id.currency_id.round(-sum(lineas.mapped('balance')))

    def _monto_cambio(self):
        """El monto de hoy si ya no es el que quedó al despachar (una nota de crédito u otra factura de la venta);
        ``None`` si sigue igual."""
        self.ensure_one()
        registro = self.sudo()
        vivo = self._monto_de_la_venta(registro.orden_id)
        if registro.company_id.currency_id.compare_amounts(vivo, registro.monto):
            return vivo
        return None

    def _texto_monto_cambio(self, vivo):
        registro = self.sudo()
        return self.env._(
            'La factura de %(venta)s cambió después del despacho (una nota de crédito u otra factura): el envío por '
            'pagar era %(antes)s y hoy la cuenta de los envíos tiene %(hoy)s. No pagué nada: cuánto se le paga al '
            'chofer en ese caso lo deciden Gerencia y la contadora.',
            venta=registro.orden_id.name, antes=moneda(registro.monto), hoy=moneda(vivo))

    @api.model
    def _preparar_de_la_entrega(self, entrega, avisar=True):
        """El envío por pagar de la venta de esta entrega (ya despachada), si falta. Devuelve el registro o nada."""
        entrega = entrega.sudo()
        orden = entrega.sale_id
        if not orden or entrega.picking_type_code != 'outgoing' or entrega.state != 'done':
            return self.browse()
        empresa = orden.company_id
        if empresa._dcasa_envio_por_pagar_faltan():
            return self.browse()
        if self.sudo().search_count([('orden_id', '=', orden.id)], limit=1):
            return self.browse()
        monto = self._monto_de_la_venta(orden)
        if monto <= 0:
            return self.browse()
        registro = self.sudo().create({
            'name': self.env._('Envío de %(venta)s (%(entrega)s)', venta=orden.name, entrega=entrega.name),
            'orden_id': orden.id, 'entrega_id': entrega.id, 'company_id': empresa.id, 'monto': monto})
        if avisar:
            registro._avisar()
        return registro

    def _referencia(self):
        """Cómo se nombra este envío ante Brian: la entrega o, si no quedó, la venta."""
        self.ensure_one()
        registro = self.sudo()
        return registro.entrega_id.name or registro.orden_id.name

    def _quien_paga_por_telegram(self):
        """Quienes pueden pagar y tienen Telegram vinculado (personas, no agentes de IA)."""
        enlaces = self.env['brian.telegram.enlace'].sudo().search([('activo', '=', True)], order='id')
        personas = self.env['res.users']
        for enlace in enlaces:
            usuario = enlace.user_id
            if (usuario.active and usuario not in personas and puede_pagar(usuario)
                    and not usuario._brian_es_agente() and self.company_id in usuario.company_ids):
                personas |= usuario
        return personas[:MAX_AVISOS]

    def _avisar(self):
        """A cada quien puede pagar, por Telegram: la tarjeta de la acción sensible con «Permitir» y «Rechazar» (al
        chofer de siempre). La prepara Brian como esa persona (``canal='sistema'``); un aviso que falla no deshace
        nada."""
        self.ensure_one()
        Enlace = self.env['brian.telegram.enlace'].sudo()
        acciones = []
        for persona in self._quien_paga_por_telegram():
            try:
                with self.env.cr.savepoint():
                    respuesta = self.env['brian.herramientas'].with_user(persona).ejecutar(
                        HERRAMIENTA, {'entrega': self._referencia()}, canal='sistema')
                if not respuesta.get('requiere_confirmacion'):
                    continue
                acciones.append(respuesta['accion_id'])
                texto = self.env._(
                    'Bodega despachó %(entrega)s. Falta pagarle el envío al chofer:\n\n%(resumen)s\n\nSi lo llevó '
                    'otro chofer, toca «Rechazar» y págalo desde Envíos › Envíos por pagar, donde escoges el chofer.',
                    entrega=self._referencia(), resumen=respuesta['resumen'])
                for enlace in Enlace.search([('user_id', '=', persona.id), ('activo', '=', True)]):
                    Enlace._enviar(enlace.chat_id, texto, botones=Enlace._botones(respuesta['accion_id']))
            except Exception:  # noqa: BLE001 — un aviso nunca tumba la entrega
                _logger.warning('Envíos: no se pudo avisar del pago al chofer de %s.', self.orden_id.name,
                                exc_info=True)
        self.sudo().avisos = acciones
        return acciones

    # ------------------------------------------------------------------
    # Pagar (como la persona)
    # ------------------------------------------------------------------

    def _pagar(self, chofer=None):
        """Factura del proveedor al chofer y su pago, como la persona (contabilidad o Gerencia), sin ``sudo`` en la
        contabilidad. ``chofer``: a quién se le paga (sin decirlo, el chofer de siempre de los ajustes). Una sola vez:
        la fila se bloquea y, si ya estaba pagado, no se repite nada."""
        self.ensure_one()
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Pagarle el envío al chofer es de contabilidad: lo hacen Gerencia o '
                                         'contabilidad.'))
        self.env.cr.execute('SELECT id FROM dcasa_envio_por_pagar WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset()
        registro = self.sudo()
        orden = registro.orden_id
        if registro.estado == 'pagado':
            return {'repetido': True, 'mensaje': self.env._(
                'El envío de %(venta)s ya se le pagó al chofer (%(factura)s, lo pagó %(quien)s): no hice otro pago.',
                venta=orden.name, factura=registro.factura_id.name, quien=registro.pagado_por.name)}
        empresa = registro.company_id
        faltan = empresa._dcasa_envio_por_pagar_faltan()
        if faltan:
            raise UserError(self.env._('Faltan los ajustes de envíos por pagar: %s. Ponlos en Envíos › Ajustes de '
                                       'envíos por pagar.', ', '.join(faltan)))
        vivo = self._monto_cambio()
        if vivo is not None:
            raise UserError(self._texto_monto_cambio(vivo))
        ajustes = empresa.sudo()
        cuenta, diario = ajustes.dcasa_envio_cuenta_pasivo_id, ajustes.dcasa_envio_diario_id
        chofer = chofer or ajustes.dcasa_envio_chofer_id.sudo(False)
        hoy = fields.Date.context_today(self)
        Movimiento = self.env['account.move'].with_company(empresa)
        factura = Movimiento.create({
            'move_type': 'in_invoice', 'partner_id': chofer.id, 'invoice_date': hoy,
            'ref': self.env._('Envío %s', orden.name), 'invoice_origin': orden.name,
            'invoice_line_ids': [Command.create({
                'name': self.env._('Envío de %(venta)s (%(entrega)s)', venta=orden.name,
                                   entrega=registro.entrega_id.name or '—'),
                'account_id': cuenta.id, 'quantity': 1, 'price_unit': registro.monto, 'tax_ids': [Command.clear()]})],
        })
        factura.action_post()
        pagos = self.env['account.payment.register'].with_company(empresa).with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'journal_id': diario.id, 'payment_date': hoy, 'amount': factura.amount_residual})._create_payments()
        registro.write({'estado': 'pagado', 'chofer_id': chofer.id, 'factura_id': factura.id,
                        'pago_id': pagos[:1].id, 'pagado_por': self.env.uid, 'pagado_el': fields.Datetime.now()})
        self._cerrar_avisos()
        nota = self.env._('Envío pagado al chofer (%(chofer)s): %(monto)s por %(diario)s, factura %(factura)s. Lo '
                          'pagó %(quien)s.', chofer=chofer.display_name, monto=moneda(registro.monto),
                          diario=diario.name, factura=factura.name, quien=self.env.user.name)
        orden.message_post(body=nota, subtype_xmlid='mail.mt_note')
        if registro.entrega_id:
            registro.entrega_id.message_post(body=nota, subtype_xmlid='mail.mt_note')
        return {'repetido': False, 'mensaje': nota, 'factura': factura.name, 'pago': pagos[:1].name,
                'monto': moneda(registro.monto), 'chofer': chofer.display_name}

    def _cerrar_avisos(self):
        """Las tarjetas «Permitir» que les llegaron a los demás quedan cerradas: ya se pagó."""
        ids = [i for i in (self.sudo().avisos or []) if isinstance(i, int)]
        pendientes = self.env['brian.accion'].sudo().browse(ids).exists().filtered(
            lambda a: a.estado == 'por_confirmar' and a.create_uid != self.env.user)
        if pendientes:
            pendientes.marcar('rechazada', error=self.env._('Ya lo pagó %s.', self.env.user.name))

    # ------------------------------------------------------------------
    # El botón de la pantalla
    # ------------------------------------------------------------------

    def action_abrir_pago(self):
        """«Pagar al chofer»: abre la ventana donde se escoge o se confirma el chofer que lo llevó (sale el de
        siempre). Pagar lo hace esa ventana (``dcasa.envio.por.pagar.pago``)."""
        self.ensure_one()
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Pagarle el envío al chofer es de contabilidad: lo hacen Gerencia o '
                                         'contabilidad.'))
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Pagar el envío al chofer'),
            'res_model': 'dcasa.envio.por.pagar.pago', 'view_mode': 'form', 'target': 'new',
            'context': {'default_registro_id': self.id},
        }


class StockPickingEnviosPorPagar(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        """Al validar la salida, queda el envío por pagar al chofer (si hay ajustes y envío). Nunca hace fallar la
        entrega: va en su propio savepoint y un error solo queda en el registro."""
        resultado = super()._action_done()
        for entrega in self.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'outgoing'
                                     and p.sale_id):
            try:
                with self.env.cr.savepoint():
                    self.env['dcasa.envio.por.pagar']._preparar_de_la_entrega(entrega)
            except Exception:  # noqa: BLE001
                _logger.warning('Envíos: no se pudo preparar el envío por pagar de %s.', entrega.name,
                                exc_info=True)
        return resultado


class DcasaEnvioPorPagarPago(models.TransientModel):
    """La ventana de «Pagar al chofer»: el chofer que lo llevó (sale el de siempre) y el botón que paga."""
    _name = 'dcasa.envio.por.pagar.pago'
    _description = 'Pagar un envío al chofer'

    registro_id = fields.Many2one('dcasa.envio.por.pagar', 'Envío', required=True, readonly=True,
                                  ondelete='cascade')
    orden_id = fields.Many2one(related='registro_id.orden_id')
    entrega_id = fields.Many2one(related='registro_id.entrega_id')
    cliente_id = fields.Many2one(related='registro_id.cliente_id')
    monto = fields.Monetary(related='registro_id.monto')
    currency_id = fields.Many2one(related='registro_id.currency_id')
    chofer_id = fields.Many2one(
        'res.partner', 'Chofer', required=True,
        default=lambda self: self.env.company.sudo().dcasa_envio_chofer_id.sudo(False),
        help='A quién se le paga este envío: sale el chofer de siempre (Ajustes de envíos por pagar). Cámbialo si lo '
             'llevó otro.')
    diario = fields.Char('Se paga por', compute='_compute_diario')

    @api.depends('registro_id')
    def _compute_diario(self):
        for asistente in self:
            asistente.diario = asistente.registro_id.sudo().company_id.dcasa_envio_diario_id.display_name or ''

    def action_pagar(self):
        """Paga: la misma acción sensible que por Telegram o por Brian, ya confirmada por quien toca, y en la bitácora
        de Brian. El chofer va por su número de registro (``#id``): es el que se escogió, sin adivinar por nombre."""
        self.ensure_one()
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Pagarle el envío al chofer es de contabilidad: lo hacen Gerencia o '
                                         'contabilidad.'))
        registro = self.registro_id
        registro.check_access('read')
        self.chofer_id.check_access('read')
        respuesta = self.env['brian.herramientas'].ejecutar(
            HERRAMIENTA, {'entrega': registro._referencia(), 'chofer': f'#{self.chofer_id.id}'}, canal='chat',
            confirmado=True)
        if not respuesta.get('ok'):
            raise UserError(respuesta.get('error') or self.env._('No se pudo pagar.'))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'message': respuesta['datos'].get('mensaje'), 'sticky': False,
            'next': {'type': 'ir.actions.act_window_close'}}}


class DcasaEnvioPorPagarAjustes(models.TransientModel):
    """Envíos › Ajustes de envíos por pagar: los tres ajustes de la empresa (Gerencia y contabilidad)."""
    _name = 'dcasa.envio.por.pagar.ajustes'
    _description = 'Ajustes de los envíos por pagar al chofer'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    cuenta_id = fields.Many2one(
        'account.account', 'Cuenta de los envíos por pagar', domain=[('account_type', 'in', TIPOS_PASIVO)],
        default=lambda self: self.env.company.sudo().dcasa_envio_cuenta_pasivo_id.sudo(False), help=AYUDA_CUENTA)
    chofer_id = fields.Many2one(
        'res.partner', 'Chofer de siempre',
        default=lambda self: self.env.company.sudo().dcasa_envio_chofer_id.sudo(False), help=AYUDA_CHOFER)
    diario_id = fields.Many2one(
        'account.journal', 'Diario con que se le paga al chofer', domain=[('type', 'in', TIPOS_DIARIO)],
        default=lambda self: self.env.company.sudo().dcasa_envio_diario_id.sudo(False), help=AYUDA_DIARIO)

    def action_guardar(self):
        """Guarda los tres ajustes en la empresa. Exige contabilidad o Gerencia ANTES del ``sudo`` (escribir en la
        empresa es de administradores) y deja la nota de quién lo cambió en la ficha de la empresa."""
        self.ensure_one()
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Los ajustes de envíos por pagar los cambian Gerencia o contabilidad.'))
        empresa = self.env.company
        if self.company_id != empresa:
            raise AccessError(self.env._('Solo se cambian los ajustes de la empresa en que estás.'))
        empresa._dcasa_envio_por_pagar_poner(self.cuenta_id, self.chofer_id, self.diario_id)
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'message': self.env._('Ajustes de envíos por pagar guardados.'), 'sticky': False,
            'next': {'type': 'ir.actions.act_window_close'}}}
