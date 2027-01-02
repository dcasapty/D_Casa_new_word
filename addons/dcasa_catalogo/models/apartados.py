"""Lo apartado no se vende (pedido del dueño, 2026-12-18), y lo que está en cero tampoco (2027-01-02).

«Si alguien apartó, el sistema no debería poder vender o decir que están disponibles ciertas mercancías… tanto
visualmente como en el sistema no se nos debería permitir; debería salir algún tipo de aviso: productos no disponibles
por estar apartados.»

Un pedido confirmado (apartado, abono o venta por entregar) RESERVA lo que hay en bodega. La regla, en un solo lugar
(``_dcasa_falta_por_apartado``): un producto que controla inventario no se vende más allá de lo libre (existencias −
apartado), haya o no un apartado de por medio. Hasta el 2027-01-02 lo que no tenía nada apartado se vendía aunque
estuviera en cero, y las existencias bajaban de cero. Lo decidió el dueño ese día: «que ellos tengan la potestad de
decidir si lo venden o no; Juan y la tienda, totalmente bloqueados». ``allow_out_of_stock_order`` («Vender sin
existencias», encendido en todo el catálogo) ya no abre esa puerta.

Dónde se aplica:

* **Tienda web.** El producto sin nada libre sale «Agotado» (``_is_sold_out``) y no se agrega al carrito
  más de lo libre (``_verify_updated_quantity``); antes de pagar se revisa otra vez
  (``_check_cart_is_ready_to_be_paid``).
* **Confirmar un pedido** en el panel (o por Brian, Juan o la Zona): no se confirma y dice qué producto, cuánto pide y
  cuánto queda libre.
* **Factura suelta** (sin pedido): no se publica con un producto sin unidades libres. La factura de un pedido ya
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
        """Lo que no alcanza (en cero o apartado para otro). ``pedidas``: ``{variante: unidades}`` (en su unidad).

        Devuelve una lista de ``(variante, pedidas, libres, apartadas)`` de las que piden más de lo libre. Vacía si todo
        se puede vender."""
        controladas = self.browse([p.id for p in pedidas if p.is_storable])
        if not controladas:
            return []
        cuentas = controladas._dcasa_apartado_y_libre()
        faltan = []
        for variante in controladas:
            apartado, libre = cuentas[variante.id]
            cantidad = pedidas[variante]
            if cantidad > max(libre, 0.0):
                faltan.append((variante, cantidad, max(libre, 0.0), apartado))
        return faltan

    @api.model
    def _dcasa_texto_apartados(self, faltan):
        """El aviso: primero lo apartado para otros pedidos y después lo que simplemente no alcanza."""
        apartados = [
            self.env._('%(producto)s: pides %(pides)s, quedan %(libres)s libres (%(apartadas)s apartadas para otros '
                       'pedidos).', producto=variante.display_name, pides=_unidades(pedidas),
                       libres=_unidades(libres), apartadas=_unidades(apartadas))
            for variante, pedidas, libres, apartadas in faltan if apartadas > 0]
        agotados = [
            self.env._('%(producto)s: pides %(pides)s, quedan %(libres)s.', producto=variante.display_name,
                       pides=_unidades(pedidas), libres=_unidades(libres))
            for variante, pedidas, libres, apartadas in faltan if apartadas <= 0]
        bloques = []
        if apartados:
            bloques.append(self.env._(
                'Productos no disponibles por estar apartados:\n%s\n\nPara venderlos, primero hay que liberar el '
                'apartado (anular o cambiar ese pedido).', '\n'.join(apartados)))
        if agotados:
            bloques.append(self.env._('Productos sin existencias suficientes en el sistema:\n%s',
                                      '\n'.join(agotados)))
        return '\n\n'.join(bloques)

    def _is_sold_out(self):
        """En la tienda: sin nada libre, «Agotado», aunque el catálogo diga «Vender sin existencias»."""
        if super()._is_sold_out():
            return True
        if not self.is_storable:
            return False
        return self._dcasa_apartado_y_libre()[self.id][1] <= 0


class ProductTemplateApartados(models.Model):
    _inherit = 'product.template'

    def _is_sold_out(self):
        if super()._is_sold_out():
            return True
        if not self.is_storable or not self.product_variant_ids:
            return False
        return not any(libre > 0 for _apartado, libre in self.product_variant_ids._dcasa_apartado_y_libre().values())


class WebsiteApartados(models.Model):
    _inherit = 'website'

    def _dcasa_agotados(self, productos):
        """Una sola cuenta para toda la lista (portada, campaña, Andrés). Una plantilla está agotada si lo están todas
        sus variantes."""
        son_plantillas = productos._name == 'product.template'
        variantes = productos.product_variant_ids if son_plantillas else productos
        cuentas = variantes.filtered('is_storable')._dcasa_apartado_y_libre()
        sin_nada = {producto for producto, (_apartado, libre) in cuentas.items() if libre <= 0}
        if not son_plantillas:
            return sin_nada
        return {p.id for p in productos if p.product_variant_ids and set(p.product_variant_ids.ids) <= sin_nada}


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
        """¿Gerencia permitió vender esto aunque no quede libre? Aquí nunca: lo llena ``dcasa_existencias``."""
        return False

    def _dcasa_frenar_por_apartado(self, faltan):
        """El aviso del freno. Siempre termina en error."""
        if self.env.user.share:   # el cliente que acepta su cotización en el portal: sin cuentas de bodega
            raise UserError(self.env._(
                'Lo sentimos: %s no está disponible por ahora, así que no pudimos confirmar tu pedido. Escríbenos y te '
                'ofrecemos otra opción.', ', '.join(falta[0]._dcasa_nombre_cliente() for falta in faltan)))
        raise UserError(self.env['product.product']._dcasa_texto_apartados(faltan))

    def _dcasa_frenar_aumento(self, aumentos):
        """A un pedido YA confirmado le suben la cantidad o le agregan un producto (``{variante: unidades de más}``): lo
        que pide de más también tiene que estar libre (lo que ya llevaba está apartado para él y no se cuenta)."""
        self.ensure_one()
        faltan = self.env['product.product']._dcasa_falta_por_apartado(aumentos)
        if faltan and not self._dcasa_aumento_permitido(faltan):
            raise UserError(self.env._(
                '%s\n\nEste pedido ya está confirmado. Si la mercancía sí está en bodega, que Gerencia lo agregue '
                'aquí, o haz un pedido aparte y pide el permiso ahí.',
                self.env['product.product']._dcasa_texto_apartados(faltan)))

    def _dcasa_aumento_permitido(self, faltan):
        """¿Puede quien llama sumar esto a un pedido confirmado? Aquí nunca: lo llena ``dcasa_existencias``."""
        return False

    def _verify_updated_quantity(self, order_line, product_id, new_qty, uom_id, **kwargs):
        """Carrito de la tienda: no se agrega más de lo libre, aunque el catálogo diga «Vender sin existencias»."""
        cantidad, aviso = super()._verify_updated_quantity(order_line, product_id, new_qty, uom_id, **kwargs)
        producto = self.env['product.product'].browse(product_id)
        if not producto.is_storable or cantidad <= 0:
            return cantidad, aviso
        libre = producto._dcasa_apartado_y_libre()[producto.id][1]
        uom = self.env['uom.uom'].browse(uom_id)
        libre = producto.uom_id._compute_quantity(max(libre, 0.0), uom, round=False) if uom else max(libre, 0.0)
        en_otras = sum(ln.product_uom_qty for ln in self._get_common_product_lines(product_id) if ln != order_line)
        permitida = max(int(libre - en_otras), 0)
        if cantidad <= permitida:
            return cantidad, aviso
        if permitida > 0:
            return permitida, self.env._('No tenemos tantas unidades de %s ahora: te dejamos las que hay.',
                                         producto._dcasa_nombre_cliente())
        return 0, self.env._('%s está agotado por ahora.', producto._dcasa_nombre_cliente())

    def _check_cart_is_ready_to_be_paid(self):
        for orden in self:
            faltan = self.env['product.product']._dcasa_falta_por_apartado(_pedidas_de(orden.order_line))
            if faltan:
                raise ValidationError(self.env._(
                    'Algo de tu carrito ya no está disponible (se agotó): %s. Quítalo o cambia la cantidad '
                    'para poder pagar.',
                    ', '.join(variante._dcasa_nombre_cliente() for variante, *_resto in faltan)))
        return super()._check_cart_is_ready_to_be_paid()


class SaleOrderLineApartados(models.Model):
    _inherit = 'sale.order.line'

    # Lo del sistema (sudo: pagos, entregas, importaciones) no se mira: estas dos puertas son las de una persona o un
    # agente que edita un pedido ya confirmado.
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            pedidas = {}
            for vals in vals_list:
                orden = self.env['sale.order'].browse(vals.get('order_id'))
                producto = self.env['product.product'].browse(vals.get('product_id'))
                if not orden or orden.state != 'sale' or vals.get('display_type') or not producto.is_storable:
                    continue
                cantidad = vals.get('product_uom_qty', 1.0)
                uom = self.env['uom.uom'].browse(vals.get('product_uom_id'))
                if uom and uom != producto.uom_id:
                    cantidad = uom._compute_quantity(cantidad, producto.uom_id)
                pedidas.setdefault(orden, defaultdict(float))[producto] += cantidad
            for orden, aumentos in pedidas.items():
                orden._dcasa_frenar_aumento(aumentos)
        return super().create(vals_list)

    def write(self, vals):
        confirmadas = self.filtered(lambda ln: ln.state == 'sale' and not ln.display_type) \
            if not self.env.su and vals.keys() & {'product_id', 'product_uom_qty', 'product_uom_id'} else self.browse()
        for orden in confirmadas.order_id:
            aumentos = defaultdict(float)
            for linea in confirmadas.filtered(lambda ln, orden=orden: ln.order_id == orden):
                producto = self.env['product.product'].browse(vals.get('product_id', linea.product_id.id))
                uom = self.env['uom.uom'].browse(vals.get('product_uom_id', linea.product_uom_id.id))
                if producto.is_storable:
                    aumentos[producto] += uom._compute_quantity(
                        vals.get('product_uom_qty', linea.product_uom_qty), producto.uom_id)
                if linea.product_id.is_storable:
                    aumentos[linea.product_id] -= linea.product_uom_id._compute_quantity(
                        linea.product_uom_qty, linea.product_id.uom_id)
            orden._dcasa_frenar_aumento({producto: mas for producto, mas in aumentos.items() if mas > 0})
        return super().write(vals)

    @api.onchange('product_id', 'product_uom_qty', 'product_uom_id')
    def _dcasa_onchange_apartado(self):
        """Al cotizar: el aviso, sin bloquear (se bloquea al confirmar)."""
        if self.display_type or not self.product_id.is_storable:
            return None
        otras = self.order_id.order_line.filtered(lambda ln: ln.product_id == self.product_id and ln != self)
        pedidas = _pedidas_de(otras | self)
        if self.order_id.state == 'sale':   # lo que ya llevaba está apartado para este mismo pedido
            antes = _pedidas_de(self.order_id._origin.order_line)
            pedidas = {producto: cantidad - antes.get(producto, 0.0) for producto, cantidad in pedidas.items()}
        faltan = self.env['product.product']._dcasa_falta_por_apartado(pedidas)
        if not faltan:
            return None
        apartado = any(falta[3] > 0 for falta in faltan)
        return {'warning': {'title': self.env._('Producto apartado') if apartado else self.env._('Sin existencias'),
                            'message': self.env['product.product']._dcasa_texto_apartados(faltan)}}


class AccountMoveApartados(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        """Factura suelta (sin pedido): no se factura lo que no queda libre. La de un pedido ya tiene lo suyo, y las del
        sistema anterior (``dcasa_historica``) son mercancía que salió hace tiempo. Va en ``_post`` y no en el botón:
        «Confirmar» desde la lista de facturas no pasa por ``action_post``."""
        for factura in self.filtered(lambda m: m.move_type == 'out_invoice' and not m.dcasa_historica):
            sueltas = factura.invoice_line_ids.filtered(lambda ln: not ln.sale_line_ids)
            faltan = self.env['product.product']._dcasa_falta_por_apartado(_pedidas_de(sueltas))
            if faltan and not factura._dcasa_apartado_permitido(faltan):
                factura._dcasa_frenar_por_apartado(faltan)
        return super()._post(soft)

    def _dcasa_pedidas_por_apartado(self):
        """``{variante: unidades}`` de las líneas sueltas (sin pedido) de esta factura."""
        self.ensure_one()
        return _pedidas_de(self.invoice_line_ids.filtered(lambda ln: not ln.sale_line_ids))

    def _dcasa_apartado_permitido(self, faltan):
        """¿Gerencia permitió facturar esto aunque no quede libre? Aquí nunca: lo llena ``dcasa_existencias``."""
        return False

    def _dcasa_frenar_por_apartado(self, faltan):
        raise UserError(self.env['product.product']._dcasa_texto_apartados(faltan))
