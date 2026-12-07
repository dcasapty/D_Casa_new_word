"""El tope de descuento PROPIO de la Zona también vale cuando una persona de la Zona (o un agente) toca las líneas
de una venta de la Zona por el camino normal de Ventas.

``za_cotizar`` ya lo hace cumplir (con sudo, mirando ``dcasa.za.ajustes.descuento_max_pct``). Aquí se cierra el otro
camino: la persona de la Zona también es Vendedora y podría rebajar la línea desde la pantalla de Ventas con el tope
de las vendedoras (el de Ajustes de Ventas, que puede ser más alto). Mientras la venta sea de un caso de la Zona,
quien no es Gerencia no deja una línea con más descuento que el de la Zona (vacío = ninguno). El descuento que
Gerencia autoriza con su clave corre con ``sudo`` y no pasa por aquí.

El tope se mide sobre el precio NETO (revisión de dinero A3, 2026-12-07): bajar el precio unitario o agregar una línea
negativa también es descuento. Para eso se reusan las mismas medidas del tope de las vendedoras (``dcasa_base``: precio
neto contra el de tarifa por línea, y el pedido entero con sus líneas negativas), pero con el tope de la Zona.
"""
from odoo import models
from odoo.exceptions import ValidationError

from .ajustes import es_agente, es_gerencia, es_persona


CLAVE_TOPE_ZONA = 'dcasa_za_tope_zona'


def _quien_pasa_por_el_tope_de_la_zona(env):
    usuario = env.user
    return not (env.su or es_gerencia(usuario)) and (es_persona(usuario) or es_agente(usuario))


def _tope_de_la_zona(env):
    return env['dcasa.za.ajustes'].obtener().descuento_maximo() or 0.0


class SaleOrderLineTopeZona(models.Model):
    _inherit = 'sale.order.line'

    def _dcasa_descuento_max(self):
        tope = self.env.context.get(CLAVE_TOPE_ZONA)
        if tope is not None:
            return min(max(float(tope), 0.0), 100.0)
        return super()._dcasa_descuento_max()

    def _dcasa_validar_tope_descuento(self):
        super()._dcasa_validar_tope_descuento()
        if not _quien_pasa_por_el_tope_de_la_zona(self.env):
            return
        de_la_zona = self.filtered(lambda lin: lin.sudo().order_id.dcasa_za_caso_id and not lin.display_type)
        if not de_la_zona:
            return
        tope = _tope_de_la_zona(self.env)
        for linea in de_la_zona:
            if (linea.discount or 0.0) > tope + 1e-9:
                raise ValidationError(self.env._(
                    '«%(producto)s»: en una venta de la Zona de Ataque el descuento máximo es %(tope)s %%. Para uno '
                    'mayor, pídeselo a Gerencia.', producto=linea.product_id.display_name or linea.name,
                    tope=f'{tope:g}'))
        # El precio NETO (precio unitario con su descuento) contra el de tarifa, con el tope de la Zona.
        super(SaleOrderLineTopeZona, de_la_zona.with_context(**{CLAVE_TOPE_ZONA: tope}))._dcasa_validar_tope_descuento()


class SaleOrderTopeZona(models.Model):
    _inherit = 'sale.order'

    def _dcasa_medir_tope(self):
        """Un pedido de la Zona, tocado por la persona o un agente, se mide entero (líneas negativas incluidas) contra
        el tope de la Zona."""
        if self.env.context.get(CLAVE_TOPE_ZONA) is None and self.sudo().dcasa_za_caso_id \
                and _quien_pasa_por_el_tope_de_la_zona(self.env):
            return super(SaleOrderTopeZona, self.with_context(**{CLAVE_TOPE_ZONA: _tope_de_la_zona(self.env)})
                         )._dcasa_medir_tope()
        return super()._dcasa_medir_tope()

    def _dcasa_validar_tope_del_pedido(self, antes=None):
        if not _quien_pasa_por_el_tope_de_la_zona(self.env):
            return super()._dcasa_validar_tope_del_pedido(antes)
        de_la_zona = self.filtered(lambda orden: orden.sudo().dcasa_za_caso_id)
        super(SaleOrderTopeZona, self - de_la_zona)._dcasa_validar_tope_del_pedido(antes)
        if de_la_zona:
            # El mismo tope en la medida y en el mensaje («el tope de X %» es el de la Zona).
            super(SaleOrderTopeZona, de_la_zona.with_context(**{CLAVE_TOPE_ZONA: _tope_de_la_zona(self.env)})
                  )._dcasa_validar_tope_del_pedido(antes)
