"""Cotizaciones con precios de antes de una oferta (diagnóstico de Reyes, 2026-12-09, decisión D3).

Cada línea de una cotización que no es de la tienda en línea se calcula con la fecha en que se agregó
(``dcasa_fecha_precio``, website_dcasa): así una cotización de la campaña conserva su precio. El revés: una cotización
hecha ANTES de la oferta conserva el precio de antes, y Odoo solo ofrece «Actualizar precios» cuando cambia la tarifa.
La dueña (2026-12-09): esas cotizaciones se cobran al precio de la oferta.

* ``dcasa_precios_de_antes``: la cotización tiene alguna línea que HOY sale más barata (el precio de tarifa de hoy es
  menor que el de su fecha, o la cama hoy entra en el combo de la campaña con un colchón de la misma cotización). La
  cotización lo avisa arriba.
* «Poner precios de hoy» (botón del aviso y Brian): esas líneas pasan a la fecha de hoy y vuelven a calcular su precio
  con la tarifa (y los combos). Solo baja precios: una línea que hoy no sale más barata no se toca, ni una con precio
  puesto a mano, ni lo facturado. Lo puede hacer quien edita la cotización (la fecha la escribe el sistema).
"""
from odoo import api, fields, models
from odoo.addons.website_dcasa.models.campana import COMBO_SIN_CAMPANA, INTERNO
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_precios_de_antes = fields.Boolean(
        string='Precios de antes', compute='_compute_dcasa_precios_de_antes',
        help='Alguna línea de esta cotización se cotizó antes de una oferta y hoy sale más barata.')

    @api.depends('order_line.dcasa_fecha_precio', 'order_line.price_unit', 'order_line.product_id', 'state',
                 'pricelist_id')
    def _compute_dcasa_precios_de_antes(self):
        for orden in self:
            orden.dcasa_precios_de_antes = bool(orden.id and orden._dcasa_lineas_de_antes())

    def _dcasa_lineas_de_antes(self, ahora=None):
        """Las líneas de esta cotización que hoy salen más baratas que en su fecha (ver el encabezado)."""
        self.ensure_one()
        vacia = self.env['sale.order.line']
        if self.website_id or self.state not in ('draft', 'sent') or self.locked or not self.pricelist_id:
            return vacia
        ahora = ahora or fields.Datetime.now()
        moneda = self.currency_id or self.company_id.currency_id
        productos_en_venta = self.order_line.product_id
        lineas = vacia
        for linea in self.order_line:
            producto = linea.product_id
            if (linea.display_type or not producto or linea.is_downpayment or linea.combo_item_id
                    or producto.type == 'combo' or linea.qty_invoiced or linea.product_uom_qty <= 0
                    or linea.product_uom_id != producto.uom_id or linea._dcasa_precio_a_mano()):
                continue
            fecha = linea._get_order_date()
            if not fecha or fecha >= ahora:
                continue
            tarifa = self.pricelist_id
            if linea.dcasa_combo_sin_campana:
                tarifa = tarifa.with_context(**{COMBO_SIN_CAMPANA: INTERNO})
            antes = tarifa._get_product_price(producto, linea.product_uom_qty, currency=moneda, date=fecha)
            hoy = tarifa._get_product_price(producto, linea.product_uom_qty, currency=moneda, date=ahora)
            if moneda.compare_amounts(hoy, antes) < 0:
                lineas |= linea
                continue
            # La cama de un combo de los de antes (sin campaña) que hoy entra en el combo de la campaña con un colchón
            # de esta misma cotización: el par sale más barato hoy.
            if producto.dcasa_tipo_combo == 'cama' and not producto._dcasa_oferta_de_combo(self, fecha):
                oferta = producto._dcasa_oferta_de_combo(self, ahora)
                if oferta and set(productos_en_venta.ids) & oferta['colchones']:
                    lineas |= linea
        return lineas

    def action_dcasa_precios_de_hoy(self):
        """«Poner precios de hoy»: las líneas que hoy salen más baratas pasan a la fecha de hoy y a su precio de hoy."""
        self.ensure_one()
        self.check_access('write')
        lineas = self._dcasa_lineas_de_antes()
        if not lineas:
            raise UserError(self.env._('%s ya tiene los precios de hoy: no hay nada que bajar.', self.name))
        antes = {linea: linea.price_subtotal for linea in lineas}
        total_antes = self.amount_total
        exceso_previo = self._dcasa_exceso_previo()
        # La fecha del precio la escribe el sistema (la vendedora no puede fecharla: website_dcasa); aquí solo se
        # mueve a HOY y solo en líneas que bajan.
        lineas.sudo().write({'dcasa_fecha_precio': fields.Datetime.now()})
        lineas._dcasa_reponer_precio()
        # Los combos (y el de la campaña) y el tope del pedido, como en cualquier cambio de líneas.
        self._dcasa_validar_tope_del_pedido(exceso_previo)
        detalle = ', '.join(
            f'{linea.product_id.display_name}: {antes[linea]:,.2f} → {linea.price_subtotal:,.2f}'
            for linea in lineas.exists())
        self.message_post(body=self.env._(
            'Precios de hoy: %(lineas)s. Total: %(antes)s → %(despues)s.',
            lineas=detalle, antes=f'{total_antes:,.2f}', despues=f'{self.amount_total:,.2f}'))
        return True
