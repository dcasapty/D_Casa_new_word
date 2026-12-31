"""Una cotización sin pagar que va a un lugar de «A dónde no vamos» (Envíos; la persona dueña, 2026-12-30).

El lugar puede entrar en la lista DESPUÉS de mandar la cotización, o la casa que el cliente marca puede caer ahí: el
envío que sumó el sistema ya no se puede cumplir, así que no se cobra en línea, no se firma y no sale otro enlace de
pago (el mismo freno que Uno Express sin precio). Sigue si una persona decide: un envío con el precio que ella puso, el
retiro en la tienda o la sucursal de Ferguson. Una venta confirmada no se toca."""
from odoo import models
from odoo.exceptions import ValidationError

from ..motor import geo


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_pide_domicilio(self):
        """¿Va a la casa del cliente, llevado por la tienda?"""
        self.ensure_one()
        return self._dcasa_entrega_opcion() == 'domicilio'

    def _dcasa_no_vamos(self):
        """El nombre del lugar a donde no vamos si esta cotización abierta va para allá; si no, ``''``."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ('draft', 'sent') or not orden._dcasa_pide_domicilio():
            return ''
        if any(ln._dcasa_envio_ajeno() and ln.price_unit > 0 for ln in orden.order_line):
            return ''
        Ubicacion = orden.env['dcasa.ubicacion']
        destino = orden.partner_shipping_id or orden.partner_id
        if destino.dcasa_ubic_confirmada and destino._dcasa_ubic_punto() \
                and Ubicacion._precio(destino.dcasa_ubic_lugar_id).get('motivo') == 'no_vamos':
            return (destino.dcasa_ubic_zona or '').split(' · ')[0] or destino.dcasa_ubic_lugar_id.name
        for lugar in orden.order_line.dcasa_envio_lugar_id:
            if Ubicacion._precio(lugar).get('motivo') == 'no_vamos':
                return lugar.name
        return ''

    def _dcasa_no_vamos_mensaje(self, donde):
        """Lo que lee el cliente (en palabras sencillas, con salida)."""
        return self.env._('Lo sentimos mucho, por ahora no llegamos hasta %s. Si te sirve, con gusto te lo tenemos '
                          'listo en nuestra tienda de La Chorrera: escríbenos y lo cambiamos.',
                          geo.texto_corto(donde, 80))

    def _has_to_be_paid(self):
        return super()._has_to_be_paid() and not self._dcasa_no_vamos()

    def _has_to_be_signed(self):
        # Sin esto, firmar confirmaría la venta sin pagarla (como en ``uno_express.py``).
        return super()._has_to_be_signed() and not self._dcasa_no_vamos()

    def _dcasa_flete_exigir(self):
        """Al abrir un pago, también con un enlace que el cliente ya tenía."""
        for orden in self:
            donde = orden._dcasa_no_vamos()
            if donde:
                raise ValidationError(orden._dcasa_no_vamos_mensaje(donde))
        return super()._dcasa_flete_exigir()
