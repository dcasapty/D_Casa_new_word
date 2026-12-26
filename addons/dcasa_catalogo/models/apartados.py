"""Lo apartado no se vende (pedido del dueño, 2026-12-18).

«Si alguien apartó, el sistema no debería poder vender o decir que están disponibles ciertas mercancías… tanto
visualmente como en el sistema no se nos debería permitir; debería salir algún tipo de aviso: productos no disponibles
por estar apartados.»

Un pedido confirmado (apartado, abono o venta por entregar) RESERVA lo que hay en bodega. La regla, en un solo lugar
(``_dcasa_falta_por_apartado``): un producto que controla inventario y que TIENE algo apartado no se le vende a otro
más allá de lo libre (existencias − apartado). Si no tiene nada apartado, todo sigue como antes: el catálogo vende «sin
existencias» porque las existencias no están confirmadas (``allow_out_of_stock_order``), y eso no se toca aquí.

Dónde se aplica:

* **Tienda web.** El producto sin nada libre por apartados sale «Agotado» (``_is_sold_out``) y no se agrega al carrito
  más de lo libre (``_verify_updated_quantity``); antes de pagar se revisa otra vez
  (``_check_cart_is_ready_to_be_paid``).
* **Confirmar un pedido** en el panel (o por Brian, Juan o la Zona): no se confirma y dice qué producto, cuánto pide y
  cuánto queda libre.
* **Factura suelta** (sin pedido): no se publica con un producto apartado sin libre. La factura de un pedido ya
  confirmado no se revisa: ese pedido ya tiene lo suyo reservado.
* **Al cotizar**: aviso en la línea («solo quedan N libres; M están apartados»), sin bloquear la cotización.

Un pedido que ya trae un pago en marcha o hecho (la pasarela confirma después de cobrar) nunca se bloquea: un pago no
falla por esto. Por eso el carrito se revisa antes de pagar.

**Permiso de Gerencia (2026-12-26).** El freno se queda, pero al confirmar un pedido o publicar una factura suelta hay
dos ganchos: ``_dcasa_apartado_permitido`` (¿hay un permiso de Gerencia para ESTO?; aquí siempre «no») y
``_dcasa_frenar_por_apartado`` (el aviso). Los llena ``dcasa_existencias`` («Ventas por permitir»,
docs/VENTAS_POR_PERMITIR.md). La tienda web no pasa por esos ganchos: sigue estricta.
"""
from collections import defaultdict

from odoo import api, models
from odoo.exceptions import UserError, ValidationError


def _unidades(valor):
    return int(valor) if float(valor).is_integer() else round(valor, 2)


class ProductProductApartados(models.Model):
    _inherit = 'product.product'

    @api.private
    def _dcasa_apartado_y_libre(self):
        """``{id de variante: (apartado, libre)}``: lo reservado en ubicaciones internas y existencias − reservado.
        De una vez para todas, sin el filtro de almacén de una pantalla."""
        cuentas = {
            producto.id: (reservado, cantidad - reservado)
            for producto, cantidad, reservado in self.env['stock.quant'].sudo()._read_group(
                [('product_id', 'in', self.ids), ('location_id.usage', '=', 'internal')],
                ['product_id'], ['quantity:sum', 'reserved_quantity:sum'])}
        return {producto.id: cuentas.get(producto.id, (0.0, 0.0)) for producto in self}

    @api.private
    def _dcasa_falta_por_apartado(self, pedidas):
        """Lo que no se puede vender por estar apartado. ``pedidas``: ``{variante: unidades}`` (en su unidad).

        Devuelve una lista de ``(variante, pedidas, libres, apartadas)`` de las que piden más de lo libre y tienen algo
        apartado. Vacía si todo se puede vender."""
        controladas = self.browse([p.id for p in pedidas if p.is_storable])
        if not controladas:
            return []
        cuentas = controladas._dcasa_apartado_y_libre()
        faltan = []
        for variante in controladas:
            apartado, libre = cuentas[variante.id]
            cantidad = pedidas[variante]
            if apartado > 0 and cantidad > max(libre, 0.0):
                faltan.append((variante, cantidad, max(libre, 0.0), apartado))
        return faltan

    @api.model
    def _dcasa_texto_apartados(self, faltan):
        renglones = [
            self.env._('%(producto)s: pides %(pides)s, quedan %(libres)s libres (%(apartadas)s apartadas para otros '
                       'pedidos).', producto=variante.display_name, pides=_unidades(pedidas),
                       libres=_unidades(libres), apartadas=_unidades(apartadas))
            for variante, pedidas, libres, apartadas in faltan]
        return self.env._('Productos no disponibles por estar apartados:\n%s\n\nPara venderlos, primero hay que '
                          'liberar el apartado (anular o cambiar ese pedido).', '\n'.join(renglones))

    def _is_sold_out(self):
        """En la tienda: sin nada libre por apartados, «Agotado» aunque el catálogo venda sin existencias."""
        if super()._is_sold_out():
            return True
        if not self.is_storable:
            return False
        apartado, libre = self._dcasa_apartado_y_libre()[self.id]
        return apartado > 0 and libre <= 0


class ProductTemplateApartados(models.Model):
    _inherit = 'product.template'

    def _is_sold_out(self):
        if super()._is_sold_out():
            return True
        if not self.is_storable or not self.product_variant_ids:
            return False
        return all(variante._is_sold_out() for variante in self.product_variant_ids)


def _pedidas_de(lineas):
    """``{variante: unidades en su unidad}`` de las líneas de producto (sin secciones, notas ni la línea del combo)."""
    pedidas = defaultdict(float)
    for linea in lineas:
        # En la factura las líneas de producto tienen display_type «product»; en el pedido, vacío.
        if linea.display_type not in (False, 'product') or not linea.product_id or not linea.product_id.is_storable:
            continue
        uom = getattr(linea, 'product_uom_id', False)
        cantidad = linea.product_uom_qty if 'product_uom_qty' in linea._fields else linea.quantity
        if uom and uom != linea.product_id.uom_id:
            cantidad = uom._compute_quantity(cantidad, linea.product_id.uom_id)
        pedidas[linea.product_id] += cantidad
    return pedidas


class SaleOrderApartados(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        # Antes de reservar: lo de este pedido todavía no está apartado, así que «libre» es lo que dejan los demás.
        # Lo que ya trae un pago en marcha o hecho (la pasarela confirma después de cobrar) no se frena: un pago nunca
        # falla por esto; el carrito se revisó antes de pagar.
        for orden in self:
            # Solo se lee el estado del pago (la vendedora no ve las transacciones); no se escribe nada con sudo.
            if not orden.sudo().transaction_ids.filtered(lambda t: t.state in ('pending', 'authorized', 'done')):
                faltan = self.env['product.product']._dcasa_falta_por_apartado(_pedidas_de(orden.order_line))
                if faltan and not orden._dcasa_apartado_permitido(faltan):
                    orden._dcasa_frenar_por_apartado(faltan)
        return super().action_confirm()

    def _dcasa_pedidas_por_apartado(self):
        """``{variante: unidades}`` de lo que este pedido pide de productos que controlan inventario."""
        self.ensure_one()
        return _pedidas_de(self.order_line)

    def _dcasa_apartado_permitido(self, faltan):
        """¿Gerencia permitió vender esto aunque esté apartado? Aquí nunca: lo llena ``dcasa_existencias``."""
        return False

    def _dcasa_frenar_por_apartado(self, faltan):
        """El aviso del freno. Siempre termina en error."""
        raise UserError(self.env['product.product']._dcasa_texto_apartados(faltan))

    def _verify_updated_quantity(self, order_line, product_id, new_qty, uom_id, **kwargs):
        """Carrito de la tienda: lo apartado no se agrega aunque el catálogo venda sin existencias."""
        cantidad, aviso = super()._verify_updated_quantity(order_line, product_id, new_qty, uom_id, **kwargs)
        producto = self.env['product.product'].browse(product_id)
        if not producto.is_storable or cantidad <= 0:
            return cantidad, aviso
        apartado, libre = producto._dcasa_apartado_y_libre()[producto.id]
        if apartado <= 0:
            return cantidad, aviso
        uom = self.env['uom.uom'].browse(uom_id)
        libre = producto.uom_id._compute_quantity(max(libre, 0.0), uom, round=False) if uom else max(libre, 0.0)
        en_otras = sum(ln.product_uom_qty for ln in self._get_common_product_lines(product_id) if ln != order_line)
        permitida = max(int(libre - en_otras), 0)
        if cantidad <= permitida:
            return cantidad, aviso
        if permitida > 0:
            return permitida, self.env._('Solo quedan %(libres)s de %(producto)s: lo demás está apartado.',
                                         libres=permitida, producto=producto.display_name)
        return 0, self.env._('%s no está disponible: está apartado.', producto.display_name)

    def _check_cart_is_ready_to_be_paid(self):
        for orden in self:
            faltan = self.env['product.product']._dcasa_falta_por_apartado(_pedidas_de(orden.order_line))
            if faltan:
                raise ValidationError(self.env._(
                    'Algo de tu carrito ya no está disponible (está apartado): %s. Quítalo o cambia la cantidad para '
                    'poder pagar.', ', '.join(variante.display_name for variante, *_resto in faltan)))
        return super()._check_cart_is_ready_to_be_paid()


class SaleOrderLineApartados(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('product_id', 'product_uom_qty', 'product_uom_id')
    def _dcasa_onchange_apartado(self):
        """Al cotizar: el aviso, sin bloquear (se bloquea al confirmar)."""
        if self.display_type or not self.product_id.is_storable:
            return None
        otras = self.order_id.order_line.filtered(lambda ln: ln.product_id == self.product_id and ln != self)
        pedidas = _pedidas_de(otras | self)
        faltan = self.env['product.product']._dcasa_falta_por_apartado(pedidas)
        if not faltan:
            return None
        return {'warning': {'title': self.env._('Producto apartado'),
                            'message': self.env['product.product']._dcasa_texto_apartados(faltan)}}


class AccountMoveApartados(models.Model):
    _inherit = 'account.move'

    def action_post(self):
        """Factura suelta (sin pedido): lo apartado no se factura a otro. La de un pedido ya tiene lo suyo."""
        for factura in self.filtered(lambda m: m.move_type == 'out_invoice'):
            sueltas = factura.invoice_line_ids.filtered(lambda ln: not ln.sale_line_ids)
            faltan = self.env['product.product']._dcasa_falta_por_apartado(_pedidas_de(sueltas))
            if faltan and not factura._dcasa_apartado_permitido(faltan):
                factura._dcasa_frenar_por_apartado(faltan)
        return super().action_post()

    def _dcasa_pedidas_por_apartado(self):
        """``{variante: unidades}`` de las líneas sueltas (sin pedido) de esta factura."""
        self.ensure_one()
        return _pedidas_de(self.invoice_line_ids.filtered(lambda ln: not ln.sale_line_ids))

    def _dcasa_apartado_permitido(self, faltan):
        """¿Gerencia permitió facturar esto aunque esté apartado? Aquí nunca: lo llena ``dcasa_existencias``."""
        return False

    def _dcasa_frenar_por_apartado(self, faltan):
        raise UserError(self.env['product.product']._dcasa_texto_apartados(faltan))
