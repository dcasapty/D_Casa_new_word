"""Checkout de la tienda: cómo paga y recibe un cliente de D'CASA.

La tarjeta y Yappy en línea los ofrece Tilopay (módulo ``dcasa_pago_tilopay``, apagado de fábrica: solo sale con las
claves cargadas en Cloudflare y encendido por Gerencia; docs/TILOPAY.md) y esta configuración nunca lo enciende. Sin él,
se cobra con Yappy (el número se manda por WhatsApp) o en la tienda. La transferencia bancaria ya no se ofrece
(decisión de la dueña, 2026-12-09): ``PAGOS_RETIRADOS`` la deja apagada y sin publicar, y nada de aquí la vuelve a
encender. No hay pago contra entrega: el mueble se entrega cuando está pagado completo (decisión de la dueña,
2026-10-17); «Pago en la tienda» aparta el pedido por la página web los días de apartado (models/sale_order.py) para que
pase a pagarlo.
La entrega a domicilio se cotiza por WhatsApp, como promete el sitio; no hay «envío gratis».
"""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.addons.dcasa_base import _nombrar

IDIOMA = 'es_419'

# (xmlid o None, nombre, modo, mensaje al terminar el pedido)
PAGOS = [
    (None, 'Yappy', 'wire_transfer',
     'Te escribimos por WhatsApp con el número de Yappy para que pagues. '
     'Apenas veamos el pago, confirmamos tu pedido y coordinamos la entrega.'),
    ('delivery.payment_provider_cod', 'Pago en la tienda', 'cash_on_delivery',
     'Te lo apartamos por la página web: pasa a pagarlo en la tienda (efectivo o Yappy) antes de que venza '
     'el apartado; la fecha la ves en Mi cuenta. El mueble se entrega cuando está pagado completo: el envío o el '
     'retiro en la tienda lo coordinas con tu vendedora por WhatsApp.'),
]

# Formas de pago que la tienda ya no ofrece: quedan apagadas y sin publicar (no se borran: los pedidos viejos las
# nombran). La transferencia bancaria, desde el 2026-12-09 (decisión de la dueña). El proveedor de Odoo se sigue usando
# como molde para crear el «Yappy» de arriba en una base nueva: copiarlo no lo enciende.
PAGOS_RETIRADOS = ['payment.payment_provider_transfer']

ENTREGAS = [
    # (nombre, por cotizar)
    ("Retiro en tienda (La Chorrera)", False),
    ('Entrega a domicilio: te cotizamos por WhatsApp', True),
]


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    dcasa_por_cotizar = fields.Boolean(
        string='Costo por cotizar',
        help='El costo se cotiza por WhatsApp: en la tienda sale «Por cotizar» en vez de «Gratis».')


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _dcasa_configurar_tienda(self):
        """Idioma, pagos, entregas y dirección para Panamá. Se corre al instalar o migrar."""
        self._dcasa_sitio_en_espanol()
        pa = self.env.ref('base.pa')
        pa.zip_required = False
        b2b = self.env.ref('website_sale.address_b2b', raise_if_not_found=False)
        if b2b:
            b2b.active = False  # sin «Empresa» ni «VAT» para el cliente final
        self._dcasa_pagos()
        self._dcasa_entregas()

    @api.model
    def _dcasa_sitio_en_espanol(self):
        lang = self.env['res.lang']._activate_lang(IDIOMA)
        if not lang:
            return
        self.env['ir.module.module'].search([('state', '=', 'installed')])._update_translations([IDIOMA])
        for website in self.search([]):
            website.write({'language_ids': [(6, 0, lang.ids)], 'default_lang_id': lang.id})

    @api.model
    def _dcasa_pagos(self):
        Provider = self.env['payment.provider'].sudo().with_context(active_test=False)
        molde = self.env.ref('payment.payment_provider_transfer')
        idiomas = [codigo for codigo, _n in self.env['res.lang'].get_installed()]
        for xmlid, nombre, modo, mensaje in PAGOS:
            proveedor = self.env.ref(xmlid, raise_if_not_found=False) if xmlid else Provider.search(
                [('code', '=', 'custom'), ('custom_mode', '=', modo), ('name', '=', nombre)], limit=1)
            if not proveedor:
                proveedor = molde.copy({
                    'name': nombre, 'payment_method_ids': [(6, 0, molde.payment_method_ids.ids)]})
            proveedor.write({'state': 'enabled', 'is_published': True})
            _nombrar(proveedor, nombre)
            # La tienda muestra MÉTODOS (no proveedores): Yappy necesita el suyo, si no saldría
            # con el nombre del método de Odoo («Transferencia bancaria»).
            metodo = self._dcasa_metodo_de_pago(proveedor, nombre, modo)
            if metodo:
                proveedor.payment_method_ids = [(6, 0, metodo.ids)]
                _nombrar(metodo, nombre)
            for idioma in idiomas:
                proveedor.with_context(lang=idioma).pending_msg = Markup('<p>%s</p>') % mensaje
        self._dcasa_retirar_pagos()

    @api.model
    def _dcasa_retirar_pagos(self):
        """Apaga y despublica las formas de pago que ya no se ofrecen (``PAGOS_RETIRADOS``). Se puede volver a correr;
        devuelve cuántas apagó."""
        retirados = self.env['payment.provider'].sudo()
        for xmlid in PAGOS_RETIRADOS:
            proveedor = self.env.ref(xmlid, raise_if_not_found=False)
            if proveedor and (proveedor.state != 'disabled' or proveedor.is_published):
                retirados |= proveedor.sudo()
        if retirados:
            retirados.write({'state': 'disabled', 'is_published': False})
        return len(retirados)

    @api.model
    def _dcasa_metodo_de_pago(self, proveedor, nombre, modo):
        Method = self.env['payment.method'].sudo().with_context(active_test=False)
        if modo == 'cash_on_delivery':
            return self.env.ref('delivery.payment_method_cash_on_delivery', raise_if_not_found=False)
        # Yappy: su propio método, hecho una vez con el de la transferencia de Odoo como molde. Odoo no deja encender
        # un método sin un proveedor encendido que lo use, y la transferencia ya no lo está: primero se le une el suyo.
        molde = self.env.ref('payment_custom.payment_method_wire_transfer')
        yappy = Method.search([('code', '=', 'yappy')], limit=1) or molde.copy({
            'name': 'Yappy', 'code': 'yappy', 'sequence': molde.sequence - 1, 'provider_ids': [(6, 0, proveedor.ids)]})
        if proveedor not in yappy.provider_ids:
            yappy.provider_ids = [(4, proveedor.id)]
        yappy.active = True
        return yappy

    @api.model
    def _dcasa_entregas(self):
        Carrier = self.env['delivery.carrier'].sudo().with_context(active_test=False)
        estandar = self.env.ref('delivery.free_delivery_carrier', raise_if_not_found=False)
        if estandar:
            estandar.write({'active': False, 'is_published': False})
        producto = self.env['product.product'].sudo().search([('default_code', '=', 'DCASA-ENTREGA')], limit=1) \
            or self.env['product.product'].sudo().create({
                'name': 'Entrega', 'default_code': 'DCASA-ENTREGA', 'type': 'service',
                'list_price': 0, 'sale_ok': False, 'purchase_ok': False, 'taxes_id': [(5, 0, 0)],
            })
        for orden, (nombre, por_cotizar) in enumerate(ENTREGAS, start=1):
            carrier = Carrier.search([('name', '=', nombre)], limit=1) or Carrier.create({
                'name': nombre, 'delivery_type': 'fixed', 'fixed_price': 0, 'product_id': producto.id,
            })
            carrier.write({
                'active': True, 'is_published': True, 'sequence': orden,
                'allow_cash_on_delivery': True, 'dcasa_por_cotizar': por_cotizar,
            })
            _nombrar(carrier, nombre)
