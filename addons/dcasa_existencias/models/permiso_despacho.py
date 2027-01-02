"""«Ventas por permitir» (``permiso_venta.py``) enganchado al pedido, la factura, la entrega y los conteos.

* **Pedido y factura suelta**: los ganchos del freno (``dcasa_catalogo``), el botón «Pedir permiso a Gerencia» y el
  renglón que dice en qué va el permiso. Una venta que se anula, se borra o se confirma por otro lado cierra sola su
  permiso abierto.
* **Entrega**: un pedido vendido con permiso se despacha sin que Bodega tenga que saber nada. Al validar su salida
  desde Inventario, lo permitido toma la cantidad pedida aunque el sistema no lo tenga apartado (sin esto Odoo dice
  «no puedes validar una transferencia con cantidad cero»). El Escáner de bodega ya escribía la cantidad marcada.
* **Productos por contar**: lo que se vendió con permiso y quedó sin cuadrar (se vendió sin unidades libres, al
  entregar se le quitó a otro apartado, o las existencias quedaron en negativo). Sale de la lista cuando Gerencia
  aplica un conteo de ese producto o toca «Ya se contó».
"""
import logging

from odoo import api, fields, models

from .permiso_venta import hace

_logger = logging.getLogger(__name__)


def _texto_del_permiso(env, objetivo):
    """El renglón del pedido o la factura: «esperando a Gerencia» o «Gerencia dijo que no»."""
    campo = env['dcasa.permiso.venta']._campo_de(objetivo)
    ultimo = env['dcasa.permiso.venta'].sudo().search([(campo, '=', objetivo.id)], limit=1)
    if ultimo.estado == 'esperando':
        return env._('Esperando el permiso de Gerencia para vender sin unidades libres (lo pidió %(quien)s, %(hace)s).',
                     quien=ultimo.solicitante_id.name, hace=hace(env, ultimo.pedido_en))
    if ultimo.estado == 'negado':
        texto = env._('Gerencia dijo que no a esta venta (%s).', ultimo.decidio_id.name)
        return f'{texto} {ultimo.nota_gerencia}' if ultimo.nota_gerencia else texto
    return False


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_apartado_frena = fields.Boolean(
        compute='_compute_dcasa_permiso_apartado',
        help='Este pedido pide más de lo que queda libre (en cero o apartado para otro): al confirmarlo se frena.')
    dcasa_permiso_texto = fields.Char(compute='_compute_dcasa_permiso_apartado')

    @api.depends('state', 'order_line.product_id', 'order_line.product_uom_qty')
    @api.depends_context('uid')
    def _compute_dcasa_permiso_apartado(self):
        Permiso = self.env['dcasa.permiso.venta']
        persona = Permiso._es_persona()
        for orden in self:
            por_confirmar = bool(orden.id) and isinstance(orden.id, int) and orden.state in ('draft', 'sent')
            orden.dcasa_permiso_texto = _texto_del_permiso(self.env, orden) if por_confirmar else False
            orden.dcasa_apartado_frena = bool(
                por_confirmar and persona and Permiso._faltan_de(orden)
                and not orden.sudo().transaction_ids.filtered(lambda t: t.state in ('pending', 'authorized', 'done')))

    def _dcasa_apartado_permitido(self, faltan):
        Permiso = self.env['dcasa.permiso.venta']
        return Permiso._permitido_para(self, faltan) or super()._dcasa_apartado_permitido(faltan)

    def _dcasa_frenar_por_apartado(self, faltan):
        self.env['dcasa.permiso.venta']._frenar(self, faltan)
        return super()._dcasa_frenar_por_apartado(faltan)

    def _dcasa_aumento_permitido(self, faltan):
        return self.env['dcasa.permiso.venta']._aumento_permitido(self, faltan) \
            or super()._dcasa_aumento_permitido(faltan)

    def action_dcasa_permiso_apartado(self):
        """«Pedir permiso a Gerencia» (o «Decidir ahora» si quien toca es de Gerencia). Todo lo revisa
        ``dcasa.permiso.venta._dcasa_pedir``: que sea una persona del equipo y que pueda editar el pedido."""
        self.ensure_one()
        return self.env['dcasa.permiso.venta']._accion_para(self)

    def _action_confirm(self):
        resultado = super()._action_confirm()
        Permiso = self.env['dcasa.permiso.venta'].sudo()
        # Se confirmó por otro lado (un pago, ya no estaba apartado): lo que esperaba a Gerencia ya no hace falta.
        Permiso.search([('order_id', 'in', self.ids), ('estado', '=', 'esperando')])._cerrar('cancelado')
        for permiso in Permiso.search([('order_id', 'in', self.ids), ('estado', '=', 'permitido'),
                                       ('vendida_en', '=', False)]):
            permiso.write({'vendida_en': fields.Datetime.now()})
            permiso.linea_ids._dcasa_revisar_si_cuadra()
        return resultado

    def _action_cancel(self):
        self.env['dcasa.permiso.venta'].sudo().search(
            [('order_id', 'in', self.ids), ('estado', '=', 'esperando')])._cerrar('cancelado')
        return super()._action_cancel()

    def unlink(self):
        self.env['dcasa.permiso.venta'].sudo().search(
            [('order_id', 'in', self.ids), ('estado', '=', 'esperando')])._cerrar('cancelado')
        return super().unlink()


class AccountMove(models.Model):
    _inherit = 'account.move'

    dcasa_apartado_frena = fields.Boolean(compute='_compute_dcasa_permiso_apartado')
    dcasa_permiso_texto = fields.Char(compute='_compute_dcasa_permiso_apartado')

    @api.depends('state', 'invoice_line_ids.product_id', 'invoice_line_ids.quantity')
    @api.depends_context('uid')
    def _compute_dcasa_permiso_apartado(self):
        Permiso = self.env['dcasa.permiso.venta']
        persona = Permiso._es_persona()
        for factura in self:
            por_publicar = bool(factura.id) and isinstance(factura.id, int) and factura.state == 'draft' \
                and factura.move_type == 'out_invoice'
            factura.dcasa_permiso_texto = _texto_del_permiso(self.env, factura) if por_publicar else False
            factura.dcasa_apartado_frena = bool(por_publicar and persona and Permiso._faltan_de(factura))

    def _dcasa_apartado_permitido(self, faltan):
        Permiso = self.env['dcasa.permiso.venta']
        return Permiso._permitido_para(self, faltan) or super()._dcasa_apartado_permitido(faltan)

    def _dcasa_frenar_por_apartado(self, faltan):
        self.env['dcasa.permiso.venta']._frenar(self, faltan)
        return super()._dcasa_frenar_por_apartado(faltan)

    def action_dcasa_permiso_apartado(self):
        """«Pedir permiso a Gerencia» de una factura suelta. Lo revisa ``dcasa.permiso.venta._dcasa_pedir``."""
        self.ensure_one()
        return self.env['dcasa.permiso.venta']._accion_para(self)

    def _post(self, soft=True):
        publicadas = super()._post(soft)
        # Se publicó por otro lado (ya no estaba apartado): lo que esperaba a Gerencia ya no hace falta.
        self.env['dcasa.permiso.venta'].sudo().search(
            [('move_id', 'in', publicadas.ids), ('estado', '=', 'esperando')])._cerrar('cancelado')
        return publicadas

    def button_cancel(self):
        self.env['dcasa.permiso.venta'].sudo().search(
            [('move_id', 'in', self.ids), ('estado', '=', 'esperando')])._cerrar('cancelado')
        return super().button_cancel()

    def unlink(self):
        self.env['dcasa.permiso.venta'].sudo().search(
            [('move_id', 'in', self.ids), ('estado', '=', 'esperando')])._cerrar('cancelado')
        return super().unlink()


class DcasaPermisoVentaLinea(models.Model):
    _inherit = 'dcasa.permiso.venta.linea'

    def _dcasa_revisar_si_cuadra(self):
        """Recién confirmado el pedido: si no alcanzó a apartar todo lo permitido, el producto queda por contar."""
        for linea in self.sudo():
            orden = linea.permiso_id.order_id
            movimientos = orden.order_line.move_ids.filtered(
                lambda m, producto=linea.producto_id: m.product_id == producto and m.state not in ('done', 'cancel'))
            if not movimientos:
                continue
            pedido = sum(movimientos.mapped('product_uom_qty'))
            apartado = sum(movimientos.mapped('quantity'))
            if movimientos[0].product_uom.compare(apartado, pedido) < 0:
                linea.write({'por_contar': True, 'motivo_contar': 'sin_libres'})

    @api.model
    def _dcasa_cuadrar_por_conteo(self, productos):
        """Gerencia aplicó un conteo de esos productos: lo que estaba «por contar» ya se contó."""
        pendientes = self.sudo().search([('por_contar', '=', True), ('producto_id', 'in', productos.ids)])
        pendientes.write({'por_contar': False, 'cuadrado_en': fields.Datetime.now(), 'cuadrado_por': self.env.uid})


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    def _apply_inventory(self, date=None):
        productos = self.product_id
        resultado = super()._apply_inventory(date)
        if productos:
            self.env['dcasa.permiso.venta.linea']._dcasa_cuadrar_por_conteo(productos)
        return resultado


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _dcasa_lineas_permitidas(self):
        """Los renglones de permiso (por producto) de los pedidos de estas salidas."""
        self.ensure_one()
        if self.picking_type_code != 'outgoing' or not self.sale_id:
            return self.env['dcasa.permiso.venta.linea']
        return self.env['dcasa.permiso.venta.linea'].sudo().search([
            ('permiso_id.order_id', '=', self.sale_id.id), ('permiso_id.estado', '=', 'permitido')])

    def _dcasa_llenar_lo_permitido(self):
        """Lo vendido con permiso sale con su cantidad pedida aunque no esté apartado. Solo si nadie marcó nada a mano
        (quien marcó decide) y sin pasar de lo que Gerencia permitió."""
        for entrega in self.filtered(lambda e: e.state not in ('done', 'cancel', 'draft')):
            lineas = entrega._dcasa_lineas_permitidas()
            movimientos = entrega.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            if not lineas or any(movimientos.mapped('picked')):
                continue
            permitidas = {}
            for linea in lineas:
                permitidas[linea.producto_id] = max(permitidas.get(linea.producto_id, 0.0), linea.cantidad)
            for producto, permitida in permitidas.items():
                suyos = movimientos.filtered(lambda m, producto=producto: m.product_id == producto)
                if not suyos or producto.tracking != 'none' \
                        or producto.uom_id.compare(sum(suyos.mapped('product_qty')), permitida) > 0:
                    continue
                for movimiento in suyos:
                    if movimiento.product_uom.compare(movimiento.quantity, movimiento.product_uom_qty) < 0:
                        movimiento.quantity = movimiento.product_uom_qty

    def _dcasa_llenar_lo_recortado(self):
        """El pedido que TENÍA el apartado y se quedó sin él porque Gerencia permitió vender esas unidades a otro
        (pedido del dueño, 2026-12-26): también sale con su cantidad pedida. Solo las salidas de una venta, solo los
        productos que siguen «por contar» por un permiso, y solo si nadie marcó nada a mano."""
        Linea = self.env['dcasa.permiso.venta.linea'].sudo()
        for entrega in self.filtered(lambda e: e.state not in ('done', 'cancel', 'draft')):
            if entrega.picking_type_code != 'outgoing' or not entrega.sale_id:
                continue
            movimientos = entrega.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            if any(movimientos.mapped('picked')):
                continue
            cortos = movimientos.filtered(
                lambda m: m.product_id.tracking == 'none'
                and m.product_uom.compare(m.quantity, m.product_uom_qty) < 0)
            if not cortos:
                continue
            # Lo que ESTE pedido vendió con permiso tiene su propio tope (``_dcasa_llenar_lo_permitido``): no se
            # rellena por aquí, o saldría más de lo que Gerencia permitió.
            por_contar = Linea.search([('producto_id', 'in', cortos.product_id.ids), ('por_contar', '=', True)
                                       ]).producto_id - entrega._dcasa_lineas_permitidas().producto_id
            for movimiento in cortos:
                if movimiento.product_id in por_contar:
                    movimiento.quantity = movimiento.product_uom_qty

    def _dcasa_apartado_de_otros(self, productos):
        """``{producto: lo apartado para otras salidas}``, para saber si esta entrega le quitó a otro."""
        if not productos:
            return {}
        cuentas = productos._dcasa_apartado_y_libre()
        propio = dict.fromkeys(productos.ids, 0.0)
        for movimiento in self.move_ids.filtered(lambda m: m.product_id in productos and m.state != 'cancel'):
            if movimiento.state != 'done':
                propio[movimiento.product_id.id] += movimiento.product_uom._compute_quantity(
                    movimiento.quantity, movimiento.product_id.uom_id)
        return {producto: cuentas[producto.id][0] - propio[producto.id] for producto in productos}

    def _dcasa_anotar_despacho(self, antes):
        """Después de entregar: cómo quedaron las existencias de lo vendido con permiso y si hay que contarlo."""
        for entrega, (lineas, apartado_antes) in antes.items():
            if entrega.state != 'done':
                continue
            productos = lineas.producto_id
            cuentas = productos._dcasa_apartado_y_libre()
            for linea in lineas.filtered(lambda ln: not ln.despachada_en):
                producto = linea.producto_id
                apartado, libre = cuentas[producto.id]
                quedaron = apartado + libre
                valores = {'despachada_en': fields.Datetime.now(), 'quedaron': quedaron}
                if producto.uom_id.compare(quedaron, 0.0) < 0:
                    valores.update(por_contar=True, motivo_contar='negativo')
                elif producto.uom_id.compare(apartado, apartado_antes.get(producto, 0.0)) < 0:
                    valores.update(por_contar=True, motivo_contar='recortado')
                linea.write(valores)

    def button_validate(self):
        antes = {}
        try:
            with self.env.cr.savepoint():
                self._dcasa_llenar_lo_permitido()
                self._dcasa_llenar_lo_recortado()
                for entrega in self.filtered(lambda e: e.state not in ('done', 'cancel')):
                    lineas = entrega._dcasa_lineas_permitidas()
                    if lineas:
                        antes[entrega] = (lineas, entrega._dcasa_apartado_de_otros(lineas.producto_id))
        except Exception:  # noqa: BLE001 — un error de aquí nunca frena una entrega
            _logger.exception('Ventas por permitir: no se pudo preparar la salida de lo permitido.')
            antes = {}
        resultado = super().button_validate()
        if antes:
            try:
                with self.env.cr.savepoint():
                    self._dcasa_anotar_despacho(antes)
            except Exception:  # noqa: BLE001 — un error de aquí nunca frena una entrega
                _logger.exception('Ventas por permitir: no se pudo anotar cómo quedó lo entregado con permiso.')
        return resultado
