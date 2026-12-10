"""Cotizaciones con precios de antes de una oferta (diagnóstico de Reyes, 2026-12-09, decisión D3).

Cada línea de una cotización que no es de la tienda en línea se calcula con la fecha en que se agregó
(``dcasa_fecha_precio``, website_dcasa): así una cotización de la campaña conserva su precio. El revés: una cotización
hecha ANTES de la oferta conserva el precio de antes, y Odoo solo ofrece «Actualizar precios» cuando cambia la tarifa.
La dueña (2026-12-09): esas cotizaciones se cobran al precio de la oferta.

* ``dcasa_precios_de_antes``: la cotización tiene alguna línea que HOY sale más barata. La cotización lo avisa arriba.
  Cuenta una línea (sin precio a mano, sin facturar) cuyo precio de tarifa de hoy es menor que el de su fecha (se
  cotizó antes de la oferta) o que el que tiene puesto (se cotizó el mismo día de la oferta, antes de encenderla: la
  regla rige desde las 00:00, así que en su fecha ya «tocaba» la oferta pero nadie le recalculó el precio), y el
  colchón que hoy, con todas las líneas a la fecha de hoy, iría a un precio de combo de la campaña menor que el suyo
  (con su cama).
* «Poner precios de hoy» (botón del aviso y Brian): esas líneas pasan a la fecha de hoy y vuelven a calcular su precio
  con la tarifa y los combos. Si al final el total no baja, no se cambia nada (savepoint): solo baja precios. Una línea
  con precio puesto a mano o facturada no se toca. Lo puede hacer quien edita la cotización (la fecha la escribe el
  sistema).
"""
from odoo import api, fields, models
from odoo.addons.website_dcasa.models.campana import COMBO_SIN_CAMPANA, INTERNO, es_interno
from odoo.exceptions import UserError

# Bandera interna: el precio de cada línea se calcula como si se hubiera agregado AHORA (simular «precios de hoy» sin
# escribir nada). Su valor: ``INTERNO``; una llamada de afuera no la puede poner.
PRECIO_DE_HOY = 'dcasa_precio_de_hoy'


class _NoBaja(Exception):
    """«Poner precios de hoy» no bajó el total: se deshace."""


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _get_order_date(self):
        if es_interno(self.env, PRECIO_DE_HOY) and not self.order_id.website_id:
            return fields.Datetime.now()
        return super()._get_order_date()

    def _dcasa_puede_ir_a_hoy(self):
        """¿Esta línea puede pasar a los precios de hoy? Un producto con cantidad, en su unidad, sin facturar y con el
        precio que puso el sistema: ni secciones, ni anticipos, ni combos de Odoo, ni un precio negociado a mano."""
        self.ensure_one()
        producto = self.product_id
        # Ni el envío ni un premio: su precio no sale de la tarifa (revisión adversarial, 2026-12-09: el envío que
        # puso el sistema iba a 0 al «poner precios de hoy»).
        if getattr(self, 'is_delivery', False) or getattr(self, 'reward_id', False):
            return False
        return bool(not self.display_type and producto and not self.is_downpayment and not self.combo_item_id
                    and producto.type != 'combo' and not self.qty_invoiced and self.product_uom_qty > 0
                    and self.product_uom_id == producto.uom_id and not self._dcasa_precio_a_mano())


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_precios_de_antes = fields.Boolean(
        string='Precios de antes', compute='_compute_dcasa_precios_de_antes',
        help='Alguna línea de esta cotización se cotizó antes de una oferta y hoy sale más barata.')

    @api.depends('order_line.dcasa_fecha_precio', 'order_line.price_unit', 'order_line.technical_price_unit',
                 'order_line.product_id', 'order_line.product_uom_qty', 'order_line.dcasa_combo_precio_campana',
                 'state', 'pricelist_id')
    def _compute_dcasa_precios_de_antes(self):
        for orden in self:
            orden.dcasa_precios_de_antes = bool(orden.id and orden._dcasa_lineas_de_antes())

    def _dcasa_lineas_de_antes(self, ahora=None):
        """Las líneas de esta cotización que hoy salen más baratas (ver el encabezado)."""
        self.ensure_one()
        vacia = self.env['sale.order.line']
        if self.website_id or self.state not in ('draft', 'sent') or self.locked or not self.pricelist_id:
            return vacia
        ahora = ahora or fields.Datetime.now()
        moneda = self.currency_id or self.company_id.currency_id
        candidatas = self.order_line.filtered(lambda ln: ln._dcasa_puede_ir_a_hoy())
        # Una cama que ya va en un combo de la campaña tiene el total del par fijo: si baja la cama, sube el colchón.
        en_par_de_campana = self.order_line.filtered('dcasa_combo_precio_campana').dcasa_combo_cama_id
        Regla = self.env['product.pricelist.item'].sudo()
        lineas = vacia
        for linea in candidatas - en_par_de_campana:
            producto = linea.product_id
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
            elif (not linea.dcasa_combo_con_precio and moneda.compare_amounts(hoy, linea.technical_price_unit) < 0
                    and Regla.browse(tarifa._get_product_rule(producto, linea.product_uom_qty, currency=moneda,
                                                              date=ahora)).dcasa_campana):
                # Cotizada el día de la oferta antes de encenderla: la tarifa de su fecha ya da la oferta (la regla de
                # la campaña rige desde las 00:00), pero la línea conserva el precio que puso el sistema entonces. Solo
                # con una regla de la campaña: un precio del sistema que no sale de la tarifa (envío, extras) no
                # cuenta.
                lineas |= linea
        return lineas | self._dcasa_combos_de_hoy(candidatas)

    def _dcasa_combos_de_hoy(self, candidatas):
        """Los colchones (y sus camas) que con todas las líneas a la fecha de hoy irían a un precio de combo de la
        campaña menor que el que tienen: una cotización de antes de la oferta, o de antes de que Gerencia le pusiera
        el combo a la cama."""
        vacia = self.env['sale.order.line']
        if not any(ln.product_id.dcasa_tipo_combo == 'cama'
                   and ln.product_id.product_tmpl_id.sudo().dcasa_campana_combo_precio for ln in candidatas):
            return vacia
        precios = {}
        hoy = self.with_context(**{PRECIO_DE_HOY: INTERNO})
        pares = hoy._dcasa_emparejar(precios=precios)
        # La simulación no deja en caché la regla de la tarifa «de hoy» de ninguna línea.
        self.order_line.invalidate_recordset(['pricelist_item_id'])
        moneda = self.currency_id or self.company_id.currency_id
        lineas = vacia
        for simulado, precio in precios.items():
            colchon = simulado.with_env(self.env)
            if colchon in candidatas and moneda.compare_amounts(precio, colchon.price_unit) < 0:
                lineas |= colchon
                cama = pares.get(simulado, (vacia,))[0].with_env(self.env)
                if cama in candidatas:
                    lineas |= cama
        return lineas

    def action_dcasa_precios_de_hoy(self):
        """«Poner precios de hoy»: las líneas que hoy salen más baratas pasan a la fecha de hoy y a su precio de hoy."""
        self.ensure_one()
        self.check_access('write')
        lineas = self._dcasa_lineas_de_antes()
        if not lineas:
            raise UserError(self.env._('%s ya tiene los precios de hoy: no hay nada que bajar.', self.name))
        antes = {linea.id: linea.price_subtotal for linea in self.order_line}
        total_antes = self.amount_total
        moneda = self.currency_id or self.company_id.currency_id
        exceso_previo = self._dcasa_exceso_previo()
        try:
            with self.env.cr.savepoint():
                # La fecha del precio la escribe el sistema (la vendedora no puede fecharla: website_dcasa); aquí solo
                # se mueve a HOY y solo en líneas que bajan.
                lineas.sudo().write({'dcasa_fecha_precio': fields.Datetime.now()})
                lineas._dcasa_reponer_precio()
                # Los combos (y el de la campaña) y el tope del pedido, como en cualquier cambio de líneas.
                self._dcasa_validar_tope_del_pedido(exceso_previo)
                if moneda.compare_amounts(self.amount_total, total_antes) >= 0:
                    raise _NoBaja()
        except _NoBaja:
            raise UserError(self.env._('%s ya tiene los precios de hoy: no hay nada que bajar.', self.name)) from None
        # Todas las líneas que cambiaron, también las que subieron dentro de un combo que en total baja.
        detalle = ', '.join(
            f'{linea.product_id.display_name}: {antes[linea.id]:,.2f} → {linea.price_subtotal:,.2f}'
            for linea in self.order_line
            if linea.id in antes and moneda.compare_amounts(antes[linea.id], linea.price_subtotal))
        self.message_post(body=self.env._(
            'Precios de hoy: %(lineas)s. Total: %(antes)s → %(despues)s.',
            lineas=detalle, antes=f'{total_antes:,.2f}', despues=f'{self.amount_total:,.2f}'))
        return True
