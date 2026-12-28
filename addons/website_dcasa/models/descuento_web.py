"""Descuento de la tienda en línea por unas horas o un día (el dueño, 2026-12-28: «compras por internet, solo por
este día, 15 % de descuento… no aplican promociones ni colchones, no incluye delivery»).

Se pone en la misma pantalla de la campaña del sitio (``dcasa.campana``) y puede ir a la vez que ella (el 1 de enero
sigue la Oferta de Reyes Magos): un porcentaje, desde cuándo y hasta cuándo (con hora) y los productos que no lo llevan.

* **Solo la web.** Cada producto que lo lleva recibe una regla en % en las tarifas del sitio, marcada
  ``dcasa_solo_web``. Esa tarifa es la misma de la tienda y de las vendedoras, así que la regla está ESCONDIDA para todo
  el mundo (``_get_applicable_rules_domain``) salvo para quien trae la bandera interna ``PRECIO_WEB``, que ponen dos
  sitios: los precios que pinta la tienda (``_get_sales_prices``, ``_get_additionnal_combination_info``) y las líneas de
  un pedido que nació en el carrito de la página (``website_id`` y ``dcasa_nacio_en_web``). Cotizaciones, enlaces de
  pago, Punto de Venta, Juan, Brian y la Zona siguen con su precio de siempre.
* **Quién no lo lleva** (``_dcasa_descuento_web_excluidos``): lo que ya está en la campaña del sitio si las dos se
  cruzan, lo que ya muestra un precio anterior tachado, los combos, los servicios (el envío) y lo que escoja Gerencia.
  dcasa_catalogo suma los colchones.
* La regla es también ``dcasa_campana``: la maneja solo el sistema, no toca las piezas de un combo y los carritos se
  ponen al día al empezar, al terminar y al pagar, con lo mismo que ya usa la campaña.
* Un pedido de la página que ya no es carrito (pagado, o apartado ese día) se queda con el precio con que se hizo.
"""
from odoo import api, fields, models, tools
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools import float_round

from .campana import DESPUES_DEL_FIN, INTERNO, es_interno, limites_utc

# Contexto (con ``INTERNO``) con que se calcula un precio de la tienda en línea: deja ver las reglas ``dcasa_solo_web``.
PRECIO_WEB = 'dcasa_precio_de_la_web'
CAMPOS_DESCUENTO_WEB = frozenset({'dcasa_web_descuento', 'dcasa_web_desde', 'dcasa_web_hasta', 'dcasa_web_sin_ids'})


class DcasaCampana(models.Model):
    _inherit = 'dcasa.campana'

    dcasa_web_descuento = fields.Float(
        'Descuento en la web %', digits=(16, 1), tracking=True,
        help='Solo para lo que el cliente compra en la página. Las cotizaciones, los enlaces de pago y la tienda '
             'siguen con su precio de siempre. Vacío o 0: apagado.')
    dcasa_web_desde = fields.Datetime('Empieza', tracking=True)
    dcasa_web_hasta = fields.Datetime('Termina', tracking=True)
    dcasa_web_sin_ids = fields.Many2many(
        'product.template', 'dcasa_campana_web_sin_rel', 'campana_id', 'plantilla_id', string='Tampoco lo llevan',
        help='Otros productos sin este descuento. Los colchones, los combos, el envío y lo que ya está en promoción '
             'quedan fuera solos.')
    dcasa_web_count = fields.Integer('Llevan el descuento', compute='_compute_dcasa_web_count')

    @api.constrains('dcasa_web_descuento', 'dcasa_web_desde', 'dcasa_web_hasta')
    def _check_dcasa_web(self):
        for campana in self:
            if not 0 <= campana.dcasa_web_descuento < 100:
                raise ValidationError(self.env._('El descuento en la web tiene que estar entre 0 y 100 %.'))
            desde, hasta = campana.dcasa_web_desde, campana.dcasa_web_hasta
            if desde and hasta and desde >= hasta:
                raise ValidationError(self.env._('El descuento en la web tiene que terminar después de empezar.'))

    @api.depends('dcasa_web_descuento', 'dcasa_web_desde', 'dcasa_web_hasta', 'dcasa_web_sin_ids', 'fecha_inicio',
                 'fecha_fin')
    def _compute_dcasa_web_count(self):
        for campana in self:
            campana.dcasa_web_count = len(campana._dcasa_descuento_web_productos()) \
                if campana.dcasa_web_descuento else 0

    @api.model_create_multi
    def create(self, vals_list):
        campanas = super().create(vals_list)
        self.env.registry.clear_cache()   # _dcasa_descuento_web_ventana
        return campanas

    def unlink(self):
        resultado = super().unlink()
        self.env.registry.clear_cache()   # _dcasa_descuento_web_ventana
        return resultado

    def write(self, vals):
        resultado = super().write(vals)
        if (CAMPOS_DESCUENTO_WEB | {'website_id'}) & set(vals):
            self.env.registry.clear_cache()   # _dcasa_descuento_web_ventana
        if CAMPOS_DESCUENTO_WEB & set(vals):
            self.env['product.template']._dcasa_campana_sincronizar()
            self._dcasa_campana_programar()
        return resultado

    def _dcasa_descuento_web_completo(self):
        """Las que tienen porcentaje, inicio y fin (un descuento sin fin no sale solo)."""
        return self.filtered(lambda c: c.dcasa_web_descuento > 0 and c.dcasa_web_desde and c.dcasa_web_hasta)

    def _dcasa_campana_momentos(self):
        momentos = super()._dcasa_campana_momentos()
        ahora = fields.Datetime.now()
        for campana in self._dcasa_descuento_web_completo():
            momentos += [m for m in (campana.dcasa_web_desde, fields.Datetime.add(campana.dcasa_web_hasta, seconds=1))
                         if m > ahora]
        return momentos

    def _dcasa_descuento_web_productos(self):
        """Los productos publicados que llevan el descuento de la web de esta campaña."""
        self.ensure_one()
        publicados = self.env['product.template'].sudo().search(
            [('is_published', '=', True), ('sale_ok', '=', True), ('website_id', 'in', [False, self.website_id.id])])
        return publicados - publicados._dcasa_descuento_web_excluidos(self)

    def action_productos_web(self):
        """La lista de los productos que llevan el descuento, para revisarla antes del día."""
        self.ensure_one()
        self.check_access('read')   # la lista se arma en sudo: solo para quien puede ver la campaña
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Llevan el descuento de la web'),
            'res_model': 'product.template',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self._dcasa_descuento_web_productos().ids)],
        }

    @api.model
    def _dcasa_descuento_web_vigente(self, sitio=None, ahora=None):
        """La campaña de ``sitio`` (o de cualquiera) si su descuento de la web rige en este momento; vacía si no."""
        momento = ahora or fields.Datetime.now()
        return self.sudo().browse([
            id_ for id_, sitio_id, desde, hasta in self._dcasa_descuento_web_ventanas()
            if desde <= momento <= hasta and (sitio is None or sitio_id == sitio.id)])

    @api.model
    @tools.ormcache()
    def _dcasa_descuento_web_ventanas(self):
        """``((id, sitio, desde, hasta), …)`` de los descuentos de la web. En memoria: Juan y el chat de la tienda
        lo preguntan por cada producto que enseñan, y casi todo el año no hay ninguno."""
        campanas = self.sudo().search([])._dcasa_descuento_web_completo()
        return tuple((c.id, c.website_id.id, c.dcasa_web_desde, c.dcasa_web_hasta) for c in campanas)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _dcasa_descuento_web_excluidos(self, campana):
        """De estos productos, los que NO llevan el descuento de la web de ``campana``."""
        fuera = self.filtered(lambda p: p.type != 'consu' or p.compare_list_price > p.list_price)
        fuera |= self & campana.sudo().dcasa_web_sin_ids
        if campana.fecha_inicio and campana.fecha_fin and campana.dcasa_web_desde and campana.dcasa_web_hasta:
            desde, hasta = limites_utc(campana.fecha_inicio, campana.fecha_fin)
            if desde <= campana.dcasa_web_hasta and hasta >= campana.dcasa_web_desde:
                fuera |= self.filtered('dcasa_black_weekend')   # ya están en promoción esos días
        return fuera

    @api.model
    def _dcasa_campana_deseadas(self, ahora=None):
        """Las reglas de la campaña más las del descuento de la web (nunca rigen dos a la vez: ver los excluidos)."""
        deseadas = super()._dcasa_campana_deseadas(ahora)
        if not self.env['res.groups']._is_feature_enabled('product.group_product_pricelist'):
            return deseadas
        momento = ahora or fields.Datetime.now()
        campanas = self.env['dcasa.campana'].sudo().search([])._dcasa_descuento_web_completo()
        for campana in campanas.filtered(lambda c: momento <= c.dcasa_web_hasta + DESPUES_DEL_FIN):
            productos = campana._dcasa_descuento_web_productos()
            for tarifa in self._dcasa_campana_tarifas(campana.website_id):
                # Un precio propio vigente en esa tarifa (precio especial) manda, como en la campaña.
                propias = self.env['product.pricelist.item'].sudo().search([
                    ('pricelist_id', '=', tarifa.id), ('dcasa_campana', '=', False), ('min_quantity', '<=', 1),
                    '|', ('date_end', '=', False), ('date_end', '>=', momento),
                    '|', ('product_tmpl_id', '!=', False), ('product_id', '!=', False)])
                con_precio_propio = propias.product_tmpl_id | propias.product_id.product_tmpl_id
                for producto in productos - con_precio_propio:
                    deseadas[(tarifa.id, producto.id, True)] = {
                        'compute_price': 'percentage', 'percent_price': campana.dcasa_web_descuento,
                        'price_surcharge': 0.0, 'dcasa_solo_web': True, 'date_start': campana.dcasa_web_desde,
                        'date_end': campana.dcasa_web_hasta, 'dcasa_campana_id': campana.id}
        return deseadas

    def write(self, vals):
        resultado = super().write(vals)
        # Lo que hace entrar o salir a un producto del descuento de la web (lo demás ya sincroniza: campana.py).
        if {'is_published', 'website_published', 'sale_ok', 'compare_list_price', 'type'} & set(vals) \
                and self.env['dcasa.campana'].sudo().search([])._dcasa_descuento_web_completo().filtered(
                    lambda c: c.dcasa_web_hasta >= fields.Datetime.now()):
            self._dcasa_campana_sincronizar()
        return resultado

    def _get_sales_prices(self, website):
        # Odoo lee la tarifa de la petición: se le presta con la bandera solo mientras calcula.
        if not self:
            return super()._get_sales_prices(website)
        tarifa = request.pricelist
        request.pricelist = tarifa.with_context(**{PRECIO_WEB: INTERNO})
        try:
            return super()._get_sales_prices(website)
        finally:
            request.pricelist = tarifa

    def _get_additionnal_combination_info(self, product_or_template, quantity, uom, date, website):
        web = self.with_context(**{PRECIO_WEB: INTERNO})
        return super(ProductTemplate, web)._get_additionnal_combination_info(
            product_or_template, quantity, uom, date, website)


class ProductPricelistItem(models.Model):
    _inherit = 'product.pricelist.item'

    dcasa_solo_web = fields.Boolean(
        'Solo en la tienda en línea', readonly=True, copy=False,
        help='Regla del descuento de la web: no cuenta en cotizaciones, enlaces de pago ni Punto de Venta.')


class ProductPricelist(models.Model):
    _inherit = 'product.pricelist'

    def _get_applicable_rules_domain(self, products, date, **kwargs):
        dominio = super()._get_applicable_rules_domain(products, date, **kwargs)
        if not es_interno(self.env, PRECIO_WEB):
            dominio = [*dominio, ('dcasa_solo_web', '=', False)]
        return dominio


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _compute_pricelist_item_id(self):
        # Solo el carrito de la página ve el descuento de la web. ``website_id`` no basta: se acepta por RPC
        # (dcasa_base, venta_online.py); ``dcasa_nacio_en_web`` lo pone solo el flujo real.
        web = self.filtered(lambda linea: linea.order_id.website_id and linea.order_id.dcasa_nacio_en_web)
        super(SaleOrderLine, self - web)._compute_pricelist_item_id()
        if web:
            super(SaleOrderLine, web.with_context(**{PRECIO_WEB: INTERNO}))._compute_pricelist_item_id()


class Website(models.Model):
    _inherit = 'website'

    def _dcasa_descuento_web_de(self, plantilla, ahora=None):
        """``{'porcentaje', 'precio', 'hasta'}`` si ``plantilla`` lleva ahora el descuento de la web; ``None`` si no.
        ``precio`` sin ITBMS, el que cobra el carrito. Para Juan y Andrés."""
        sitio = self if (self and len(self) == 1) else self.get_current_website()
        momento = ahora or fields.Datetime.now()
        campana = self.env['dcasa.campana']._dcasa_descuento_web_vigente(sitio, momento)
        if not campana:
            return None
        regla = self.env['product.pricelist.item'].sudo().search([
            ('dcasa_solo_web', '=', True), ('product_tmpl_id', '=', plantilla.id),
            ('pricelist_id', 'in', self.env['product.template']._dcasa_campana_tarifas(sitio).ids),
            ('date_start', '<=', momento), ('date_end', '>=', momento)], limit=1)
        if not regla:
            return None
        moneda = sitio.company_id.currency_id
        precio = float_round(plantilla.sudo().list_price * (1 - regla.percent_price / 100),
                             precision_rounding=moneda.rounding)
        return {'porcentaje': regla.percent_price, 'precio': precio, 'hasta': regla.date_end}
