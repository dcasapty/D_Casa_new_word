"""El envío NO cuenta para la comisión ni para la meta, desde la fecha que decida Gerencia (dueño, 2026-12-12).

Pedido del dueño, con el ejemplo delante: una cama de 400 con 20 de envío hoy cuenta 420 para la comisión y la
meta; desde el primero de enero de 2027 contarán 400. **No hacia atrás**: lo que ya se pagó, se acreditó o entró
en una planilla no se recalcula. La contadora lo va a revisar, así que todo vive en UN solo lugar, con interruptor
y con rastro (docs/ENVIO_Y_COMISION.md).

* **La regla** (``dcasa.envio.regla``, Ventas › Configuración › Envío y comisión): una fila cada vez que Gerencia o
  un administrador fija la fecha desde la que el envío no cuenta (vacía = el envío sigue contando, como hoy). De
  fábrica hay una fila con **2027-01-01**. Las filas no se editan ni se borran. Cada cambio **rige desde el día
  siguiente** a guardarlo: lo de hoy y de antes ya se contó y un cambio de fecha no lo mueve. A un hecho con fecha D
  le toca la última fila que ya regía en D, y el envío queda fuera si D es igual o posterior a la fecha de esa fila.
  Así el mismo hecho da siempre la misma respuesta, se calcule cuando se calcule.
* **Qué día mira cada cálculo** (el mismo que ya usaba): el **día del pago que completó la factura** (una factura
  con abonos cuenta cuando se completa su pago): ``account.move._dcasa_dias_de_cobro_de``. El bono por meta, la
  comisión de la Zona de Ataque, la de vendedores y la del sitio web lo leen igual. **Una nota de crédito o una
  devolución sigue la regla de la venta que corrige** (el día en que se cobró esa venta, no el de la nota): si no,
  devolver una venta de 420 restaría 400 y dejaría 20 que nunca se contaron.
* **Qué línea es envío**: el mismo criterio que ya usa el sistema para separar el envío en el tablero y en los
  envíos por pagar (``dcasa.tablero._lineas_de_envio``: la línea del método de entrega, el envío por zona, la
  promoción del envío) más el producto de flete (``lineas.productos_de_flete``). Una nota de crédito no trae el
  pedido de origen en sus líneas: una línea de la nota es de envío si su producto es flete o es el mismo producto
  con que la factura cobró el envío.
* **Pago o devolución parcial**: la parte del envío de un monto parcial se prorratea con ``repartir_sin_envio``
  (monto × subtotal sin envío ÷ subtotal, centavos, mitad hacia arriba): la parte sin envío y la del envío suman
  SIEMPRE el monto, ni un centavo más ni uno menos.
"""
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import lineas as lineas_factura

# Lo que dijo el dueño el 2026-12-12; Gerencia lo cambia en Ventas › Configuración › Envío y comisión.
FECHA_DE_FABRICA = date(2027, 1, 1)
# La fila de fábrica rige «desde siempre»: cualquier día anterior a la primera decisión de Gerencia usa la de fábrica.
DESDE_SIEMPRE = date(2000, 1, 1)
ZONA_PANAMA = 'America/Panama'
TIPOS_DE_VENTA = ('out_invoice', 'out_refund')


def a_centavos(monto):
    """Un importe de Odoo (float con 2 decimales) a centavos enteros, sin error de coma flotante."""
    return int((Decimal(str(round(float(monto or 0.0), 2))) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def repartir_sin_envio(monto, total, envio):
    """``(parte sin envío, parte del envío)`` de un ``monto`` parcial (centavos) de un documento cuyo subtotal sin
    ITBMS es ``total`` y cuyo envío es ``envio`` (los dos con el signo del documento).

    La parte sin envío es ``monto × (total − envío) ÷ total``, redondeada a centavo (mitad hacia arriba, lejos del
    cero); la del envío es lo que queda del monto. **La suma es siempre el monto**: no se pierde ni se inventa un
    centavo. Sin envío, sin total o sin monto, todo el monto es «sin envío»."""
    if not monto or not total or not envio:
        return monto, 0
    total, envio = abs(total), min(abs(envio), abs(total))
    signo = 1 if monto > 0 else -1
    exacta = Decimal(abs(monto)) * (total - envio) / total
    parte = signo * int(exacta.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return parte, monto - parte


class ReglaDelEnvio:
    """La regla ya leída de la base (sin base de datos): ``[(rige_desde, fecha_desde)]``, en el orden en que rigen.

    Se lee UNA vez y se pregunta muchas (por cada factura de una lista): ``fuera(dia)`` dice si el envío no cuenta en
    un hecho con esa fecha."""

    def __init__(self, filas):
        self.filas = sorted(filas, key=lambda fila: fila[0])

    def fecha_en(self, dia):
        """La fecha «desde la que el envío no cuenta» que regía en ``dia`` (``None``: el envío contaba). Antes de la
        primera decisión guardada, y sin ninguna, rige la de fábrica."""
        previas = [fecha for rige_desde, fecha in self.filas if rige_desde <= dia]
        return (previas[-1] or None) if previas else FECHA_DE_FABRICA

    def fuera(self, dia):
        """¿El envío NO cuenta en un hecho con fecha ``dia`` (el día del pago que completó la factura)?"""
        if not dia:
            return False
        fecha = self.fecha_en(dia)
        return bool(fecha and dia >= fecha)


class DcasaEnvioRegla(models.Model):
    _name = 'dcasa.envio.regla'
    _description = 'Desde cuándo el envío no cuenta para la comisión ni para la meta'
    _order = 'company_id, rige_desde desc, id desc'
    _rec_name = 'resumen'

    company_id = fields.Many2one('res.company', 'Empresa', required=True, index=True, readonly=True,
                                 default=lambda self: self.env.company)
    fecha_desde = fields.Date(
        'El envío no cuenta desde', help='Desde este día, un pago que complete una venta cuenta SIN el envío para la '
                                         'comisión y para la meta (por la fecha del pago). Vacío: el envío sigue '
                                         'contando como siempre.')
    rige_desde = fields.Date(
        'Este cambio rige desde', required=True, readonly=True, index=True,
        default=lambda self: self._manana(),
        help='El día siguiente a guardarlo: lo de hoy y de antes ya se contó y no cambia. Un hecho con fecha anterior '
             'sigue con la regla que tenía.')
    motivo = fields.Char('Motivo', required=True, help='Por qué se cambia (queda escrito).')
    creado_por_id = fields.Many2one('res.users', 'Lo guardó', required=True, readonly=True, ondelete='restrict',
                                    default=lambda self: self.env.user)
    resumen = fields.Char('Qué dice', compute='_compute_resumen')

    @api.depends('fecha_desde')
    def _compute_resumen(self):
        for regla in self:
            regla.resumen = (self.env._('El envío no cuenta desde %s', regla.fecha_desde.strftime('%d/%m/%Y'))
                             if regla.fecha_desde else self.env._('El envío cuenta (apagado)'))

    @api.model
    def _hoy(self):
        return fields.Date.context_today(self.with_context(tz=ZONA_PANAMA))

    @api.model
    def _manana(self):
        return self._hoy() + timedelta(days=1)

    @api.model_create_multi
    def create(self, vals_list):
        manana = self._manana()
        limpias = []
        for original in vals_list:
            vals = dict(original)
            if not self.env.su:
                # Quien guarda desde la pantalla no escoge desde cuándo rige ni quién lo guardó.
                vals['rige_desde'] = manana
                vals['creado_por_id'] = self.env.user.id
            vals['motivo'] = (vals.get('motivo') or '').strip()
            if not vals['motivo']:
                raise UserError(self.env._('Escribe por qué cambias la fecha: queda en el historial.'))
            limpias.append(vals)
        return super().create(limpias)

    def write(self, vals):
        if not self.env.su:
            raise UserError(self.env._('Una decisión guardada no se edita: guarda una nueva (queda el historial).'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _no_borrar(self):
        if not self.env.su:
            raise UserError(self.env._('Una decisión guardada no se borra: guarda una nueva (queda el historial).'))

    @api.model
    def _regla(self, company=None):
        """La regla de ``company`` ya leída (``ReglaDelEnvio``). Se lee con ``sudo``: la usan los cálculos de
        comisión de quien llama, que no tiene por qué ver esta tabla."""
        company = company or self.env.company
        filas = self.sudo().search_read([('company_id', '=', company.id)], ['rige_desde', 'fecha_desde'],
                                        order='rige_desde, id')
        return ReglaDelEnvio([(fila['rige_desde'], fila['fecha_desde']) for fila in filas])

    @api.model
    def _envio_fuera(self, company, dia):
        """¿El envío NO cuenta en un hecho con fecha ``dia`` para ``company``?"""
        return self._regla(company).fuera(dia)


class AccountMoveEnvioComision(models.Model):
    _inherit = 'account.move'

    @api.model
    def _dcasa_lineas_de_envio(self, lineas):
        """Las líneas de producto de ``lineas`` (``account.move.line``) que son envío o flete. El criterio del sistema
        (ver el encabezado): la línea que viene de un renglón de envío del pedido (``is_delivery``: el método de
        entrega, el envío por zona y la promoción del envío), el producto de flete (el de la línea o el del renglón
        del pedido) y, si el tablero tiene una definición más ancha (``dcasa_envios``), también lo que él cuenta."""
        lineas = lineas.filtered(lambda linea: linea.display_type == 'product')
        if not lineas:
            return lineas
        de_flete = lineas_factura.productos_de_flete(lineas.product_id | lineas.sale_line_ids.product_id)
        con_entrega = 'is_delivery' in self.env['sale.order.line']._fields
        envio = lineas.filtered(lambda linea: linea.product_id in de_flete or any(
            (sl.product_id in de_flete) or (con_entrega and sl.is_delivery) for sl in linea.sale_line_ids))
        tablero = self.env.get('dcasa.tablero')
        if tablero is not None:
            envio |= tablero._lineas_de_envio(lineas)
        return envio

    def _dcasa_envio_centavos(self):
        """``{id: centavos}``: el envío (sin ITBMS) de cada factura o nota de crédito de cliente de ``self``, con el
        signo de ``amount_untaxed_signed`` (positivo en una factura, negativo en una nota). Una línea de envío gratis
        por promoción (en negativo) resta del envío. Una nota de crédito reconoce su envío por el producto (la copia
        de las líneas no trae el pedido de origen): el flete, o el mismo producto con que la factura que corrige
        cobró el envío. Una nota suelta (sin factura enlazada) solo se reconoce por el flete: para esa, usa
        ``_dcasa_envio_de_nota``."""
        resultado = dict.fromkeys(self.ids, 0)
        documentos = self.filtered(lambda m: m.move_type in TIPOS_DE_VENTA)
        if not documentos:
            return resultado
        notas = documentos.filtered(lambda m: m.move_type == 'out_refund')
        origen = documentos.filtered(lambda m: m.move_type == 'out_invoice') | notas.reversed_entry_id
        lineas = self.env['account.move.line'].sudo().search_fetch(
            [('move_id', 'in', (documentos | origen).ids), ('display_type', '=', 'product')],
            ['move_id', 'product_id', 'balance', 'sale_line_ids'])
        de_envio = self._dcasa_lineas_de_envio(lineas)
        productos_de_envio = {}
        for linea in de_envio:
            if linea.move_id.move_type == 'out_invoice' and linea.product_id:
                productos_de_envio.setdefault(linea.move_id.id, set()).add(linea.product_id.id)
        for linea in lineas:
            documento = linea.move_id
            if documento not in documentos:
                continue
            es_envio = linea in de_envio or (
                documento.move_type == 'out_refund' and linea.product_id.id
                and linea.product_id.id in productos_de_envio.get(documento.reversed_entry_id.id, ()))
            if es_envio:
                resultado[documento.id] += a_centavos(-linea.balance)
        return resultado

    def _dcasa_envio_de_nota(self, factura):
        """El envío (centavos, con el signo de la nota: negativo) de ESTA nota de crédito cuando corrige ``factura``.
        Sirve para una nota suelta que se aplicó a la factura: el producto del envío sale de la factura."""
        self.ensure_one()
        if self.move_type != 'out_refund':
            return 0
        propio = self._dcasa_envio_centavos()[self.id]
        if self.reversed_entry_id == factura or propio:
            return propio
        de_la_factura = self._dcasa_lineas_de_envio(
            factura.sudo().line_ids.filtered(lambda linea: linea.display_type == 'product')).product_id
        lineas = self.sudo().line_ids.filtered(
            lambda linea: linea.display_type == 'product' and linea.product_id in de_la_factura)
        return sum(a_centavos(-linea.balance) for linea in lineas)

    def _dcasa_base_sin_envio(self, dia, regla=None):
        """``(base, envio_que_no_cuenta)`` en centavos de ESTA factura o nota (con su signo): ``base`` es lo que cuenta
        para la comisión o la meta si el pago fue el ``dia`` y ``envio_que_no_cuenta`` lo que se quitó (cero si el envío
        todavía cuenta ese día o el documento no lleva envío). ``regla`` (``ReglaDelEnvio``) se pasa cuando se
        preguntan muchas facturas a la vez."""
        self.ensure_one()
        base = a_centavos(self.amount_untaxed_signed)
        regla = regla or self.env['dcasa.envio.regla']._regla(self.company_id)
        if not regla.fuera(dia):
            return base, 0
        envio = self._dcasa_envio_centavos()[self.id]
        return base - envio, envio
