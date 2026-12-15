"""«Coordinar mi entrega por WhatsApp» después de pagar en la web (el dueño, 2026-12-14; docs/ENVIOS.md).

El proceso: el cliente compra en la web y paga (con el flete si va a provincia); después un agente de D'CASA lo contacta
para coordinar la entrega (incluye llevarlo a Ferguson u otra transportista). Para que no espere, la confirmación
(/shop/confirmation) y el detalle de la compra en Mi cuenta le dan un botón con el mensaje ya escrito: el número del
pedido y la ciudad, nada más (sin teléfono, correo ni dirección exacta), y el enlace «Descargar mi comprobante» (el PDF
del pedido; ahí el pago dice cuánto se pagó y que incluye el flete: dcasa_ubicacion). Nada de factura automática.

Con «Retiro en tienda» el mismo botón sirve para coordinar el retiro (decisión: el retiro también se coordina, y un
botón que desaparece confunde más que uno que dice «retiro»).

Con «Lo retiras en una sucursal de Ferguson» (dcasa_ubicacion, ``_dcasa_coordinar_con_transportista``) el mensaje lo
dice; a domicilio dice «a domicilio» (2026-12-15: que se vea qué opción escogió). Las plantillas viven aquí, en código,
con sus dos variables (``{pedido}`` y ``{destino}``).
"""
import logging

from odoo import models

_logger = logging.getLogger(__name__)

SALUDO = "Hola D'CASA, compré por la web el pedido {pedido} y ya pagué. "
PLANTILLA_TRANSPORTISTA = SALUDO + 'Escogí retirarlo en una sucursal de Ferguson{destino}: quiero coordinar el envío.'
PLANTILLA_DOMICILIO = SALUDO + 'Quiero coordinar la entrega a domicilio{destino}.'
PLANTILLA_RETIRO = SALUDO + 'Quiero coordinar el retiro en la tienda.'
BOTON_ENTREGA = 'Coordinar mi entrega por WhatsApp'
BOTON_RETIRO = 'Coordinar mi retiro por WhatsApp'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_coordinar_con_transportista(self):
        """¿La entrega pasa por Ferguson (la opción B de dcasa_ubicacion)? Aquí, no."""
        return False

    def _dcasa_entrega_como(self):
        """Cómo se entrega, en palabras del cliente (Mi cuenta): aquí, el nombre del método de entrega o ``''``.
        dcasa_ubicacion dice la opción escogida («A domicilio», «Retiro en sucursal de Ferguson»…)."""
        self.ensure_one()
        return self.carrier_id.name or ''

    def _dcasa_destino_corto(self):
        """«La Chorrera, Panamá Oeste»: la ciudad y la provincia de la dirección de entrega, o ``''``."""
        self.ensure_one()
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        provincia = destino.state_id.name or (destino.dcasa_provincia if 'dcasa_provincia' in destino._fields else '')
        partes = []
        for crudo in (destino.city, provincia):
            parte = (crudo or '').strip()
            if parte and parte.lower() not in (p.lower() for p in partes):
                partes.append(parte)
        return ', '.join(partes)

    def _dcasa_pagada_en_la_web(self):
        """Una compra de la tienda web confirmada con un pago en línea hecho."""
        self.ensure_one()
        orden = self.sudo()
        return bool(orden.website_id and orden.state == 'sale'
                    and orden.transaction_ids.filtered(lambda tx: tx.state == 'done' and tx.operation != 'refund'))

    def _dcasa_coordinar_entrega(self):
        """``{'url', 'boton', 'mensaje'}`` del botón «Coordinar mi entrega/retiro por WhatsApp» de una compra web ya
        pagada con algo que entregar, o ``{}``. Nunca lanza un error (sale en la confirmación y en Mi cuenta)."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden._dcasa_pagada_en_la_web() or not orden._has_deliverable_products():
                return {}
            carrier = orden.carrier_id
            destino = orden._dcasa_destino_corto()
            if orden._dcasa_coordinar_con_transportista():
                mensaje = PLANTILLA_TRANSPORTISTA.format(pedido=orden.name, destino=f' en {destino}' if destino else '')
                boton = BOTON_ENTREGA
            elif carrier and not carrier._dcasa_es_domicilio():
                mensaje, boton = PLANTILLA_RETIRO.format(pedido=orden.name), BOTON_RETIRO
            else:
                mensaje = PLANTILLA_DOMICILIO.format(pedido=orden.name, destino=f' en {destino}' if destino else '')
                boton = BOTON_ENTREGA
            return {'url': orden.website_id._dcasa_whatsapp_url(mensaje), 'boton': boton, 'mensaje': mensaje}
        except Exception:  # noqa: BLE001 - la página de gracias y Mi cuenta se ven igual sin el botón
            _logger.warning('No se pudo armar el botón de coordinar la entrega.', exc_info=True)
            return {}

    def _dcasa_comprobante_url(self):
        """El enlace para descargar el comprobante de la compra web ya pagada (el PDF del pedido, con su llave del
        portal), o ``''``. Nunca lanza un error."""
        try:
            self.ensure_one()
            if not self._dcasa_pagada_en_la_web():
                return ''
            return self.sudo().get_portal_url(report_type='pdf', download=True)
        except Exception:  # noqa: BLE001
            _logger.warning('No se pudo armar el enlace del comprobante.', exc_info=True)
            return ''
