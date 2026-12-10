"""El envío no es venta: se le debe al chofer y se le paga por entrega (la dueña, 2026-12-10).

Pedido de la dueña: «los envíos los tienen que descontar a nivel contable… lo estamos trabajando con unos empleados que
son externos… hay que pagarles; si no, se inflaría la contabilidad… preferiblemente no en el dashboard, pero sí a nivel
contable, que lo podamos ver en los balances». Con las palabras de D'CASA («chofer», docs/UBICACION.md) y con varios
choferes externos: el de siempre sale de una vez y quien paga puede escoger otro.

* **Los ajustes** (de la empresa, vacíos de fábrica; los cambian Gerencia y contabilidad desde Envíos › Ajustes de
  envíos por pagar o con ``cambiar_ajustes_de_envios_por_pagar``): la **cuenta de los envíos por pagar** (solo una
  cuenta de pasivo corriente o no corriente de la empresa; nunca la de proveedores, la de un impuesto ni la de
  anticipos de clientes; el número lo escoge la contadora: PENDIENTE), el **chofer de siempre** (el que sale de una vez
  al pagar) y el **diario con que se le paga** (banco o efectivo). Con la cuenta vacía, el envío se factura como venta.
* **La factura** sigue llevando el envío (el cliente paga productos y envío), pero con la cuenta puesta sus líneas (las
  de ``_dcasa_es_envio``: el envío y, si la hay, la línea de la promoción; no el «Retiro en tienda» en $0) van a esa
  cuenta de pasivo y no a ventas, y quedan **marcadas** (``dcasa_envio_por_pagar`` en la línea del asiento). El cambio
  de cuenta se hace al calcular la cuenta de la línea (``_compute_account_id``): sobrevive a «Actualizar impuestos y
  cuentas» y a cambiar el producto en el borrador. La nota de crédito («Revertir») copia la cuenta y la marca. El ITBMS,
  si la línea lo lleva, sigue yendo a su cuenta de impuesto: al pasivo va el monto sin ITBMS.
* **Lo que se le debe sale de las líneas marcadas**, no del ajuste de hoy: cambiar o vaciar la cuenta no deja nada
  varado (se paga contra la cuenta donde quedó cada línea) ni abre una diferencia falsa en el Inicio. Cada venta cuenta
  solo las líneas de SUS renglones: una factura de dos ventas no paga dos veces.
* **El envío por pagar** (``dcasa.envio.por.pagar``) aparece cuando la venta tiene líneas marcadas y su entrega ya
  salió: al validar la salida o, si la factura se publica después, al publicarla. Aparece aunque falten el chofer o el
  diario (esos dos solo hacen falta para PAGAR, y pagar dice cuál falta). Nunca hace fallar la entrega ni la factura.
* **Pagarle al chofer** lo confirma una persona de contabilidad o Gerencia: en la pantalla (Envíos › Envíos por pagar,
  donde escoge o confirma el chofer que lo llevó) o con «Permitir» en Telegram (al chofer de siempre; es una acción
  sensible de Brian, ``pagar_envio_al_chofer``; el aviso sale DESPUÉS del commit). Al confirmar se hacen la factura del
  proveedor al chofer (contra la misma cuenta de pasivo donde quedó el envío, que queda en cero) y su pago con el diario
  de los ajustes, como esa persona y sin ``sudo`` en la contabilidad.
* **Una sola vez por venta:** un envío por pagar por venta (índice único) y la fila se bloquea antes de pagar: si dos
  personas pagan a la vez, a la segunda le dice que ya se pagó.
* **Si la factura cambió** después del despacho (una nota de crédito, otra factura), no se paga nada: el monto ya no es
  el que se le enseñó a la persona. Qué se le paga al chofer en ese caso lo deciden Gerencia y la contadora (no hay
  regla todavía; ver docs/CONTABILIDAD.md).
"""
import logging
from collections import defaultdict

from psycopg2 import errors as errores_pg

from odoo import SUPERUSER_ID, Command, api, fields, models
from odoo.addons.dcasa_brian.models.herramientas_comun import moneda
from odoo.addons.dcasa_invoice.models import lineas as lineas_factura
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.sql import column_exists, create_column

_logger = logging.getLogger(__name__)

# Gerencia (lo implica) y contabilidad.
GRUPO_PAGA = 'account.group_account_user'
# Solo pasivo: «por pagar» (``liability_payable``) no, porque Odoo usa esa cuenta para el saldo de los proveedores.
TIPOS_PASIVO = ('liability_current', 'liability_non_current')
TIPOS_DIARIO = ('bank', 'cash')
# Las facturas de cliente: solo ahí el envío va a la cuenta de los envíos por pagar.
FACTURAS_DE_CLIENTE = ('out_invoice', 'out_refund')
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
            problema = cuenta and empresa._dcasa_envio_cuenta_no_sirve(cuenta)
            if problema:
                raise ValidationError(problema)
            diario = empresa.dcasa_envio_diario_id
            if diario and diario.type not in TIPOS_DIARIO:
                raise ValidationError(self.env._(
                    'El diario con que se le paga al chofer tiene que ser de banco o de efectivo: %s no lo es.',
                    diario.display_name))
            if diario and diario.company_id not in empresa.parent_ids:
                raise ValidationError(self.env._(
                    'El diario con que se le paga al chofer tiene que ser de esta empresa: %s no lo es.',
                    diario.display_name))

    def _dcasa_envio_cuenta_no_sirve(self, cuenta):
        """Por qué esa cuenta no sirve para los envíos por pagar (vacío: sirve; el tipo de cuenta se revisa aparte):
        tiene que ser de esta empresa y no puede ser la de un impuesto (el ITBMS se mezclaría con lo del chofer) ni la
        de anticipos de clientes."""
        self.ensure_one()
        empresa = self.sudo()
        Cuentas = self.env['account.account'].sudo()
        if not Cuentas.search_count([*Cuentas._check_company_domain(empresa), ('id', '=', cuenta.id)], limit=1):
            return self.env._('La cuenta de los envíos por pagar tiene que ser de esta empresa: %s no lo es.',
                              cuenta.display_name)
        if self.env['account.tax.repartition.line'].sudo().search_count([('account_id', '=', cuenta.id)], limit=1):
            return self.env._('La cuenta de los envíos por pagar no puede ser la de un impuesto: %s la usa un impuesto '
                              '(el ITBMS se mezclaría con lo que se le debe al chofer).', cuenta.display_name)
        if cuenta == empresa.downpayment_account_id:
            return self.env._('La cuenta de los envíos por pagar no puede ser la de los anticipos de clientes: %s lo '
                              'es.', cuenta.display_name)
        return ''

    def _dcasa_envio_por_pagar_faltan(self):
        """Los nombres de los ajustes que están vacíos (vacío: están los tres)."""
        self.ensure_one()
        empresa = self.sudo()
        nombres = {'dcasa_envio_cuenta_pasivo_id': 'la cuenta de los envíos por pagar',
                   'dcasa_envio_chofer_id': 'el chofer de siempre',
                   'dcasa_envio_diario_id': 'el diario con que se le paga'}
        return [texto for campo, texto in nombres.items() if not empresa[campo]]

    def _dcasa_envio_faltan_para_pagar(self, chofer=None):
        """Lo que falta para PAGARLE al chofer: el diario y, si no se dijo quién lo llevó, el chofer de siempre. La
        cuenta no: se paga contra la cuenta donde quedó cada envío, aunque hoy el ajuste esté vacío o sea otra."""
        self.ensure_one()
        empresa = self.sudo()
        faltan = []
        if not (chofer or empresa.dcasa_envio_chofer_id):
            faltan.append('el chofer de siempre (o escoger quién lo llevó)')
        if not empresa.dcasa_envio_diario_id:
            faltan.append('el diario con que se le paga')
        return faltan

    def _dcasa_envio_texto_faltan(self, faltan):
        return self.env._('Para pagarle al chofer falta: %s. Ponlo en Envíos › Ajustes de envíos por pagar (o con '
                          'cambiar_ajustes_de_envios_por_pagar).', ', '.join(faltan))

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
        """Con la cuenta puesta, el envío de la factura va al pasivo «envíos por pagar», no a ventas, y la línea queda
        marcada. El «Retiro en tienda» ($0) no es un envío que se le pague a nadie: se queda como está."""
        valores = super()._prepare_invoice_line(**optional_values)
        if self.display_type or valores.get('display_type', 'product') != 'product':
            return valores
        originales = self._dcasa_envio_ya_facturado() if valores.get('quantity', 0) < 0 else None
        if originales:
            # Se devuelve lo ya facturado (nota de crédito desde la venta): el envío vuelve por donde fue, al pasivo
            # solo si allá fue; lo facturado antes de poner la cuenta vuelve por ventas.
            marcada = originales.filtered('dcasa_envio_por_pagar')[:1]
            if marcada or self._dcasa_cuenta_de_envio_por_pagar():
                valores.update(account_id=(marcada or originales[:1]).account_id.id,
                               dcasa_envio_por_pagar=bool(marcada))
            return valores
        cuenta = self._dcasa_cuenta_de_envio_por_pagar()
        if cuenta:
            valores.update(account_id=cuenta.id, dcasa_envio_por_pagar=True)
        return valores

    def _dcasa_envio_ya_facturado(self):
        """Las líneas de factura de cliente ya publicadas de estos renglones (a las que sigue una devolución)."""
        return self.invoice_lines.filtered(lambda ln: ln.display_type == 'product' and ln.parent_state == 'posted'
                                           and ln.move_id.move_type == 'out_invoice')

    def _dcasa_cuenta_de_envio_por_pagar(self):
        """La cuenta de los envíos por pagar si esta línea es un envío que se le paga al chofer (vacía si no)."""
        cuenta = self.env['account.account']
        if len(self) != 1 or self.display_type or not self._dcasa_es_envio() or self._dcasa_es_retiro():
            return cuenta
        return self.order_id.company_id.sudo().dcasa_envio_cuenta_pasivo_id.sudo(False)


class AccountMoveLineEnviosPorPagar(models.Model):
    """La marca de la línea: «este envío se le debe al chofer». Se pone cuando la línea va a la cuenta de los envíos
    por pagar y no depende del ajuste de hoy: lo que se le debe, el pago y el cuadre del Inicio salen de ella."""
    _inherit = 'account.move.line'

    dcasa_envio_por_pagar = fields.Boolean(
        'Envío por pagar al chofer', compute='_compute_dcasa_envio_por_pagar', store=True, readonly=False,
        precompute=True, copy=False,
        help='La línea es un envío que fue a la cuenta de los envíos por pagar: se le debe al chofer, no es venta.')

    def _auto_init(self):
        """La columna se crea vacía (falso para todas las líneas que ya existen): calcularla al instalar recorrería
        todos los asientos, y antes de esto ningún envío iba a la cuenta (en producción la cuenta está vacía)."""
        if not column_exists(self.env.cr, 'account_move_line', 'dcasa_envio_por_pagar'):
            create_column(self.env.cr, 'account_move_line', 'dcasa_envio_por_pagar', 'boolean')
        return super()._auto_init()

    def copy_data(self, default=None):
        """«Revertir» (y «Revertir y crear otra») copian la venta, la cuenta y la marca: la línea sigue a su factura.
        «Duplicar» no copia la venta (la copia no es de ninguna entrega despachada): un envío marcado vuelve a su
        cuenta normal, que Odoo calcula de nuevo, y la copia no queda marcada."""
        vals_list = super().copy_data(default=default)
        con_la_venta = self.env.context.get('include_business_fields')
        for linea, vals in zip(self, vals_list, strict=True):
            if not linea.dcasa_envio_por_pagar:
                continue
            if con_la_venta:
                vals['dcasa_envio_por_pagar'] = True
            else:
                vals.pop('account_id', None)
        return vals_list

    def _dcasa_lineas_que_devuelve(self):
        """En una nota de crédito de cliente, las líneas de la factura que devuelve: las de la factura revertida (el
        mismo renglón de la venta o, sin venta, el mismo producto) o, hecha desde la venta sin enlace, las ya
        publicadas de los mismos renglones. ``None`` si no hay a qué seguir (entonces manda el ajuste)."""
        movimiento = self.move_id
        if movimiento.move_type != 'out_refund':
            return None
        revertida = movimiento.reversed_entry_id
        if revertida:
            candidatas = revertida.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product')
            mismas = candidatas.filtered(lambda ln: ln.sale_line_ids & self.sale_line_ids)
            return mismas or candidatas.filtered(lambda ln: ln.product_id == self.product_id)
        return self.sale_line_ids._dcasa_envio_ya_facturado() or None

    def _dcasa_cuenta_de_envio(self):
        """La cuenta de los envíos por pagar si esta línea de factura de cliente es un envío que se le paga al
        chofer (vacía si no). Una nota de crédito sigue a la factura que devuelve: al pasivo solo si allá fue el
        envío (lo facturado antes de poner la cuenta se devuelve por ventas), aunque hoy el ajuste sea otro."""
        self.ensure_one()
        if self.display_type != 'product' or self.move_id.move_type not in FACTURAS_DE_CLIENTE:
            return self.env['account.account']
        originales = self._dcasa_lineas_que_devuelve()
        if originales is not None:
            return originales.filtered('dcasa_envio_por_pagar')[:1].account_id
        if not self.move_id.company_id.sudo().dcasa_envio_cuenta_pasivo_id:
            return self.env['account.account']
        for venta in self.sale_line_ids:
            cuenta = venta._dcasa_cuenta_de_envio_por_pagar()
            if cuenta:
                return cuenta
        return self.env['account.account']

    @api.depends('account_id')
    def _compute_dcasa_envio_por_pagar(self):
        for linea in self:
            cuenta = linea._dcasa_cuenta_de_envio()
            linea.dcasa_envio_por_pagar = bool(cuenta) and linea.account_id == cuenta

    def _compute_account_id(self):
        """El envío va a la cuenta de los envíos por pagar también cuando Odoo vuelve a calcular la cuenta («Actualizar
        impuestos y cuentas», otro producto en el borrador), y la marca se recalcula con ella."""
        super()._compute_account_id()
        for linea in self:
            cuenta = linea._dcasa_cuenta_de_envio()
            if cuenta:
                linea.account_id = cuenta
        existentes = self.filtered('id')
        if existentes:
            # La cuenta recalculada así no avisa a quienes dependen de ella: la marca se recalcula a mano.
            self.env.add_to_compute(self._fields['dcasa_envio_por_pagar'], existentes)


class AccountMoveEnviosPorPagar(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        """Si la factura con envío por pagar se publica cuando la entrega ya salió (un anticipo antes del despacho y la
        factura final después, o se facturó tarde), queda el envío por pagar al publicarla. Nunca hace fallar la
        factura: va en su propio savepoint y un error solo queda en el registro."""
        publicados = super()._post(soft)
        lineas = publicados.sudo().filtered(
            lambda m: m.move_type in FACTURAS_DE_CLIENTE and m.state == 'posted').line_ids.filtered(
            'dcasa_envio_por_pagar')
        for orden in lineas.sale_line_ids.order_id:
            try:
                with self.env.cr.savepoint():
                    self.env['dcasa.envio.por.pagar']._preparar_de_la_venta(orden)
            except Exception:  # noqa: BLE001
                _logger.warning('Envíos: no se pudo preparar el envío por pagar de %s al publicar la factura.',
                                orden.name, exc_info=True)
        return publicados


class DcasaTableroEnvios(models.AbstractModel):
    """Los datos de las ventas traen los productos y los envíos por separado (Brian los dice en ``reporte_del_dia``; el
    Inicio no los muestra: «preferiblemente no en el dashboard») y el cuadre con Contabilidad no ve una diferencia falsa
    cuando el envío va a la cuenta de pasivo."""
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
    def _dominio_fuera_de_ingresos(self):
        """Las líneas marcadas como envío por pagar: lo que la factura manda ahí no es venta, aunque hoy la cuenta del
        ajuste sea otra o esté vacía (la lectura de los asientos la hace ``dcasa_interfaz``, solo en facturas de
        cliente)."""
        return [('dcasa_envio_por_pagar', '=', True)]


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
    def _lineas_de_la_venta(self, orden):
        """Las líneas marcadas como envío por pagar de las facturas de cliente publicadas de ESTA venta: solo las de sus
        renglones (en una factura de dos ventas, cada una ve su envío). Una nota de crédito resta."""
        orden = orden.sudo()
        return orden.order_line.invoice_lines.filtered(
            lambda ln: ln.dcasa_envio_por_pagar and ln.parent_state == 'posted'
            and ln.move_id.move_type in FACTURAS_DE_CLIENTE and ln.sale_line_ids.order_id == orden)

    @api.model
    def _monto_de_la_venta(self, orden):
        """Lo que las facturas publicadas de la venta acreditaron como envío por pagar (las líneas marcadas, en la
        cuenta donde quedaron, aunque hoy el ajuste sea otra; una nota de crédito lo resta), sin ITBMS."""
        orden = orden.sudo()
        return orden.company_id.currency_id.round(-sum(self._lineas_de_la_venta(orden).mapped('balance')))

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
        """El envío por pagar de la venta de esta entrega (ya despachada), si falta y la venta tiene envío por pagar.
        Aparece aunque falten el chofer o el diario (solo hacen falta para pagar); el aviso por Telegram, solo con los
        dos puestos. Devuelve el registro o nada."""
        entrega = entrega.sudo()
        orden = entrega.sale_id
        if not orden or entrega.picking_type_code != 'outgoing' or entrega.state != 'done':
            return self.browse()
        if self.sudo().search_count([('orden_id', '=', orden.id)], limit=1):
            return self.browse()
        monto = self._monto_de_la_venta(orden)
        if monto <= 0:
            return self.browse()
        empresa = orden.company_id
        registro = self.sudo().create({
            'name': self.env._('Envío de %(venta)s (%(entrega)s)', venta=orden.name, entrega=entrega.name),
            'orden_id': orden.id, 'entrega_id': entrega.id, 'company_id': empresa.id, 'monto': monto})
        if avisar and not empresa._dcasa_envio_faltan_para_pagar():
            registro._avisar()
        return registro

    @api.model
    def _preparar_de_la_venta(self, orden, avisar=True):
        """Lo mismo desde la venta (al publicar su factura): solo si su entrega ya salió."""
        salidas = orden.sudo().picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state == 'done')
        if not salidas:
            return self.browse()
        return self._preparar_de_la_entrega(salidas.sorted('date_done')[-1:], avisar=avisar)

    def _referencia(self):
        """Cómo se nombra este envío ante una persona: la entrega o, si no quedó, la venta."""
        self.ensure_one()
        registro = self.sudo()
        return registro.entrega_id.name or registro.orden_id.name

    def _para_brian(self):
        """Cómo se lo nombra a Brian sin ambigüedad: el número de registro de la venta (``#26``). Dos empresas pueden
        tener una entrega con el mismo nombre."""
        self.ensure_one()
        return f'#{self.sudo().orden_id.id}'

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
        chofer de siempre). La prepara Brian como esa persona (``canal='sistema'``); los mensajes salen DESPUÉS del
        commit (``_mandar_avisos_despues``): Telegram no retiene la validación de la entrega y un aviso que falla no
        deshace nada."""
        self.ensure_one()
        Enlace = self.env['brian.telegram.enlace'].sudo()
        acciones = []
        mensajes = []
        for persona in self._quien_paga_por_telegram():
            try:
                with self.env.cr.savepoint():
                    respuesta = self.env['brian.herramientas'].with_user(persona).ejecutar(
                        HERRAMIENTA, {'entrega': self._para_brian()}, canal='sistema')
                if not respuesta.get('requiere_confirmacion'):
                    continue
                acciones.append(respuesta['accion_id'])
                texto = self.env._(
                    'Bodega despachó %(entrega)s. Falta pagarle el envío al chofer:\n\n%(resumen)s\n\nSi lo llevó '
                    'otro chofer, toca «Rechazar» y págalo desde Envíos › Envíos por pagar, donde escoges el chofer.',
                    entrega=self._referencia(), resumen=respuesta['resumen'])
                for enlace in Enlace.search([('user_id', '=', persona.id), ('activo', '=', True)]):
                    mensajes.append((enlace.chat_id, texto, respuesta['accion_id']))
            except Exception:  # noqa: BLE001 — un aviso nunca tumba la entrega
                _logger.warning('Envíos: no se pudo avisar del pago al chofer de %s.', self.orden_id.name,
                                exc_info=True)
        self.sudo().avisos = acciones
        self._mandar_avisos_despues(mensajes)
        return acciones

    def _mandar_avisos_despues(self, mensajes):
        """Manda ``[(chat_id, texto, accion_id)]`` por Telegram después del commit, con su propia conexión (como la
        Zona de Ataque): Telegram puede tardar y la entrega no lo espera. Sin commit (se deshizo), no sale nada."""
        if not mensajes:
            return
        registro = self.env.registry

        def mandar():
            try:
                with registro.cursor() as cr:
                    Enlace = api.Environment(cr, SUPERUSER_ID, {})['brian.telegram.enlace']
                    for chat_id, texto, accion_id in mensajes:
                        try:
                            Enlace._enviar(chat_id, texto, botones=Enlace._botones(accion_id))
                        except Exception:  # noqa: BLE001 — un aviso que falla no afecta nada
                            _logger.warning('Envíos: no se pudo mandar un aviso de pago al chofer.', exc_info=True)
            except Exception:  # noqa: BLE001
                _logger.warning('Envíos: no se pudieron mandar los avisos de pago al chofer.', exc_info=True)
        self.env.cr.postcommit.add(mandar)

    # ------------------------------------------------------------------
    # Pagar (como la persona)
    # ------------------------------------------------------------------

    def _bloquear(self):
        """Bloquea la fila sin esperar. ``False`` si otra persona la tiene bloqueada (lo está pagando en este momento)
        o la cambió después de que empezó esta transacción (ya la pagó): el pago de ella es el que vale."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute('SELECT id FROM dcasa_envio_por_pagar WHERE id = %s FOR UPDATE NOWAIT', [self.id])
        except (errores_pg.LockNotAvailable, errores_pg.SerializationFailure):
            return False
        return True

    def _pagar(self, chofer=None):
        """Factura del proveedor al chofer y su pago, como la persona (contabilidad o Gerencia), sin ``sudo`` en la
        contabilidad. ``chofer``: a quién se le paga (sin decirlo, el chofer de siempre de los ajustes). Una sola vez:
        la fila se bloquea y, si ya estaba pagado (o otra persona lo está pagando), no se repite nada. Se paga contra la
        cuenta donde quedó cada envío (las líneas marcadas), aunque hoy el ajuste sea otra cuenta o esté vacío."""
        self.ensure_one()
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Pagarle el envío al chofer es de contabilidad: lo hacen Gerencia o '
                                         'contabilidad.'))
        registro = self.sudo()
        orden = registro.orden_id
        if not self._bloquear():
            return {'repetido': True, 'mensaje': self.env._(
                'El envío de %s ya se pagó o lo está pagando otra persona en este mismo momento: no hice otro pago. '
                'Revisa Envíos › Envíos por pagar en un momento.', orden.name)}
        self.invalidate_recordset()
        if registro.estado == 'pagado':
            return {'repetido': True, 'mensaje': self.env._(
                'El envío de %(venta)s ya se le pagó al chofer (%(factura)s, lo pagó %(quien)s): no hice otro pago.',
                venta=orden.name, factura=registro.factura_id.name, quien=registro.pagado_por.name)}
        empresa = registro.company_id
        faltan = empresa._dcasa_envio_faltan_para_pagar(chofer)
        if faltan:
            raise UserError(empresa._dcasa_envio_texto_faltan(faltan))
        vivo = self._monto_cambio()
        if vivo is not None:
            raise UserError(self._texto_monto_cambio(vivo))
        ajustes = empresa.sudo()
        diario = ajustes.dcasa_envio_diario_id
        chofer = chofer or ajustes.dcasa_envio_chofer_id.sudo(False)
        por_cuenta = defaultdict(float)
        for linea in self._lineas_de_la_venta(orden):
            por_cuenta[linea.account_id.id] -= linea.balance
        moneda_empresa = empresa.currency_id
        nombre = self.env._('Envío de %(venta)s (%(entrega)s)', venta=orden.name,
                            entrega=registro.entrega_id.name or '—')
        hoy = fields.Date.context_today(self)
        Movimiento = self.env['account.move'].with_company(empresa)
        factura = Movimiento.create({
            'move_type': 'in_invoice', 'partner_id': chofer.id, 'invoice_date': hoy,
            'ref': self.env._('Envío %s', orden.name), 'invoice_origin': orden.name,
            'invoice_line_ids': [Command.create({
                'name': nombre, 'account_id': cuenta_id, 'quantity': 1, 'price_unit': moneda_empresa.round(monto),
                'tax_ids': [Command.clear()]})
                for cuenta_id, monto in por_cuenta.items() if not moneda_empresa.is_zero(monto)],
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
        """Al validar la salida, queda el envío por pagar al chofer (si la venta llevó envío por pagar). Nunca hace
        fallar la entrega: va en su propio savepoint y un error solo queda en el registro."""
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
        'res.partner', 'Chofer', required=True, default=lambda self: self._chofer_de_siempre(),
        help='A quién se le paga este envío: sale el chofer de siempre (Ajustes de envíos por pagar). Cámbialo si lo '
             'llevó otro.')
    diario = fields.Char('Se paga por', compute='_compute_diario')

    @api.model
    def _chofer_de_siempre(self):
        """El chofer de siempre de la empresa del ENVÍO (no la empresa en que está quien paga)."""
        registro = self.env['dcasa.envio.por.pagar'].sudo().browse(
            self.env.context.get('default_registro_id')).exists()
        empresa = registro.company_id or self.env.company
        return empresa.sudo().dcasa_envio_chofer_id.sudo(False)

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
            HERRAMIENTA, {'entrega': registro._para_brian(), 'chofer': f'#{self.chofer_id.id}'}, canal='chat',
            confirmado=True)
        if not respuesta.get('ok'):
            raise UserError(respuesta.get('error') or self.env._('No se pudo pagar.'))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'warning' if respuesta['datos'].get('repetido') else 'success',
            'message': respuesta['datos'].get('mensaje'), 'sticky': False,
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
