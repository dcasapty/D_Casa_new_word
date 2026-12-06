"""El tope de descuento PROPIO de la Zona también vale cuando una persona de la Zona (o un agente) toca las líneas de una
venta de la Zona por el camino normal de Ventas.

``za_cotizar`` ya lo hace cumplir (con sudo, mirando ``dcasa.za.ajustes.descuento_max_pct``). Aquí se cierra el otro
camino: la persona de la Zona también es Vendedora y podría rebajar la línea desde la pantalla de Ventas con el tope de las
vendedoras (el de Ajustes de Ventas, que puede ser más alto). Mientras la venta sea de un caso de la Zona, quien no es
Gerencia no deja una línea con más descuento que el de la Zona (vacío = ninguno). El descuento que Gerencia autoriza con su
clave corre con ``sudo`` y no pasa por aquí.
"""
from odoo import models
from odoo.exceptions import ValidationError

from .ajustes import es_agente, es_gerencia, es_persona


class SaleOrderLineTopeZona(models.Model):
    _inherit = 'sale.order.line'

    def _dcasa_validar_tope_descuento(self):
        super()._dcasa_validar_tope_descuento()
        usuario = self.env.user
        if self.env.su or es_gerencia(usuario) or not (es_persona(usuario) or es_agente(usuario)):
            return
        tope = None
        for linea in self.filtered(lambda lin: lin.sudo().order_id.dcasa_za_caso_id and not lin.display_type):
            if tope is None:
                tope = self.env['dcasa.za.ajustes'].obtener().descuento_maximo() or 0.0
            if (linea.discount or 0.0) > tope + 1e-9:
                raise ValidationError(self.env._(
                    '«%(producto)s»: en una venta de la Zona de Ataque el descuento máximo es %(tope)s %%. Para uno '
                    'mayor, pídeselo a Gerencia.', producto=linea.product_id.display_name or linea.name,
                    tope=f'{tope:g}'))
