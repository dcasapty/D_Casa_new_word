import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.addons.dcasa_invoice.models import lineas as lineas_factura
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from . import reglas as R
from .seguridad_dinero import (
    APLICANDO_PREMIO,
    PREMIO_A_CARGO_DE_QUIEN_LLAMA,
    con_permiso,
    tiene_permiso,
    valores_que_cambian,
)

_logger = logging.getLogger(__name__)

# Cómo pueden usarse los puntos en el carrito de la tienda web (parámetro
# ``dcasa_socios.puntos_en_carrito``). La dueña todavía no decidió: los dos modos están probados.
#   'premios': solo los premios de descuento del catálogo que edita Gerencia (por defecto).
#   'todo':    además, el socio elige cuántos puntos usar contra cualquier producto; el descuento
#              sale de canje.puntosPorDolar en puntos.json.
PARAM_PUNTOS_EN_CARRITO = 'dcasa_socios.puntos_en_carrito'
MODOS_PUNTOS_EN_CARRITO = ('premios', 'todo')
# Lo que decide cuánto descuenta la línea de un premio. Lo pone el sistema al aplicar el canje
# (``dcasa.canje._aplicar_en_venta``) y después no se cambia: ni el importe, ni la cantidad, ni el impuesto, ni a qué
# canje apunta (auditoría 2026-12-03: con un premio de $10 puesto, bastaba editar la línea para descontar $300).
CAMPOS_DEL_PREMIO = frozenset({'price_unit', 'technical_price_unit', 'product_uom_qty', 'discount', 'tax_ids',
                               'product_id', 'product_uom_id', 'order_id', 'dcasa_canje_id'})
# Cuánto puede diferir lo que descuenta la línea del valor del premio: el centavo del redondeo del ITBMS.
CENTAVO = 0.01


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_socio_codigo = fields.Char(related='partner_id.commercial_partner_id.dcasa_socio_codigo',
                                     string='Código de socio')
    dcasa_socio_saldo = fields.Integer(related='partner_id.commercial_partner_id.dcasa_saldo',
                                       string='Puntos del cliente')
    dcasa_socio_canjeable = fields.Integer(
        string='Puntos que puede usar', compute='_compute_dcasa_socio_canjeable',
        help='Lo que el cliente puede usar hoy. Es menos que sus puntos mientras tenga puntos de misiones sin una '
             'compra que le haya dado puntos, o si debe puntos. Sale del libro: no se guarda en ningún sitio.')
    dcasa_socio_con_candado = fields.Boolean(
        compute='_compute_dcasa_socio_canjeable',
        help='Lo que puede usar no es igual a sus puntos: solo entonces se enseña «Puntos que puede usar».')
    dcasa_referido_por_id = fields.Many2one(
        'res.partner', string='Invitado por', copy=False, index='btree_not_null',
        compute='_compute_dcasa_referido_por_id', store=True, readonly=False, precompute=True,
        domain="[('dcasa_socio_codigo', '!=', False)]",
        help='Quién invitó a este cliente (escribe su código DCA… o su nombre). Solo se registra si el '
             'cliente todavía no tiene padrino y no ha comprado con puntos; después no se cambia nunca.')
    dcasa_padrino_fijo = fields.Boolean(compute='_compute_dcasa_padrino_fijo')

    @api.depends('partner_id')
    def _compute_dcasa_referido_por_id(self):
        for order in self:
            padrino = order.partner_id.commercial_partner_id.dcasa_referido_por_id
            # El padrino ya registrado manda; si no hay, se conserva la propuesta (p. ej. el link web).
            order.dcasa_referido_por_id = padrino or order.dcasa_referido_por_id

    @api.depends('partner_id')
    def _compute_dcasa_socio_canjeable(self):
        for order in self:
            ficha = order.partner_id.commercial_partner_id.sudo()
            usable = ficha._dcasa_saldo_canjeable() if ficha.id and ficha.dcasa_socio_codigo else 0
            order.dcasa_socio_canjeable = usable
            order.dcasa_socio_con_candado = bool(ficha.id and ficha.dcasa_socio_codigo
                                                 and usable != ficha.dcasa_saldo)

    @api.depends('partner_id')
    def _compute_dcasa_padrino_fijo(self):
        for order in self:
            order.dcasa_padrino_fijo = bool(order.partner_id.commercial_partner_id.dcasa_referido_por_id)

    def action_confirm(self):
        # Los premios se sellan en la misma transacción que la venta: si alguno ya
        # no está disponible, la venta entera no se confirma. El permiso de escribir la
        # venta se comprueba ANTES de sellar premios con sudo (método público por RPC).
        self.check_access('write')
        for order in self:
            # Última red (revisión adversarial, 2026-11-16): una venta con premio nunca se confirma en negativo, por
            # el camino que sea. Lo normal es que no llegue aquí (_aplicar_en_venta ya lo frena al poner el premio),
            # pero el precio de los productos puede bajar DESPUÉS de aplicarlo.
            if order.order_line.dcasa_canje_id and order.currency_id.compare_amounts(order.amount_total, 0.0) < 0:
                raise UserError(self.env._(
                    'Esta venta queda en negativo (%s) por el premio del programa Socios. Quita el premio o agrega '
                    'productos antes de confirmarla.', order.currency_id.format(order.amount_total)))
            order._dcasa_exigir_premios_intactos()
            order.order_line.dcasa_canje_id._entregar(
                self.env.user.login, sale_order=order, partner=order.partner_id.commercial_partner_id)
        res = super().action_confirm()
        for order in self.filtered('dcasa_referido_por_id'):
            if not order.partner_id.commercial_partner_id._is_public():
                order.partner_id._dcasa_asignar_padrino(order.dcasa_referido_por_id)
        return res

    def _dcasa_exigir_premios_intactos(self):
        """Al confirmar: cada línea de premio descuenta lo que vale su canje, ni un centavo más. Una sola unidad, sin
        descuento encima y con el producto del premio. Si alguien la cambió (o un recálculo de precios la dejó en
        cero, y el socio perdía sus puntos sin descuento), la venta no se confirma: se quita el premio y se vuelve a
        cobrar con «Cobrar premio»."""
        self.ensure_one()
        lineas = self._dcasa_lineas_premio().sudo()
        if not lineas:
            return      # la inmensa mayoría de las ventas: sin premio no hay nada que revisar (ni producto que buscar)
        # Sin ``raise_if_not_found``, borrar el producto del premio dejaba a TODAS las ventas sin poder confirmarse.
        producto = (self.env.ref('dcasa_socios.product_premio_canje', raise_if_not_found=False)
                    or self.env['product.product']).sudo()
        for linea in lineas:
            canje = linea.dcasa_canje_id
            intacta = (
                linea.product_id == producto
                and float_compare(linea.product_uom_qty, 1.0, precision_digits=3) == 0
                and not linea.discount
                and linea.price_total <= 0
                and abs(abs(linea.price_total) - canje.valor) <= CENTAVO + 1e-6
            )
            if not intacta:
                raise UserError(self.env._(
                    'El premio %(codigo)s vale %(valor)s y en esta venta su línea descuenta %(linea)s. La línea de un '
                    'premio no se cambia a mano: quítala y vuelve a cobrarlo con «Cobrar premio» (el código sigue '
                    'sirviendo).', codigo=canje.codigo, valor=R.como_dolares(R.a_centavos(canje.valor)),
                    linea=R.como_dolares(R.a_centavos(abs(linea.price_total)))))

    def _dcasa_lineas_con_premio_cobrado(self):
        """Las líneas de premio cuyo descuento ya se cobró: están en una factura de cliente publicada que no se ha
        devuelto entera con notas de crédito."""
        self.ensure_one()
        return self._dcasa_lineas_premio().sudo().filtered(lambda linea: linea.invoice_lines.move_id.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted' and not m._dcasa_devuelta_entera()))

    def _dcasa_devolver_premios(self, motivo):
        """Devuelve los puntos de los premios de este pedido que NO se llegaron a cobrar (asiento contrario; el libro
        no se edita). Los que ya se cobraron en una factura publicada se quedan como están y se avisa: cancelar el
        pedido no deshace esa factura, y devolver sus puntos dejaba usarlos otra vez (auditoría 2026-12-03). Vuelven
        solos cuando la factura se devuelve entera (``account.move._dcasa_devolver_premios_de_pedidos_cancelados``).
        Devuelve los canjes que se quedaron sin devolver."""
        self.ensure_one()
        lineas = self._dcasa_lineas_premio().sudo()
        cobradas = self._dcasa_lineas_con_premio_cobrado()
        (lineas - cobradas).dcasa_canje_id._devolver_por_pedido(motivo, self.env.user.login)
        retenidos = cobradas.dcasa_canje_id.filtered(lambda canje: canje.estado == 'entregado')
        if retenidos:
            self._dcasa_avisar_premio_cobrado(cobradas.filtered(lambda linea: linea.dcasa_canje_id in retenidos))
        return retenidos

    def _dcasa_avisar_premio_cobrado(self, lineas):
        """Le dice a quien cancela (aviso que se queda hasta cerrarlo) y deja en el pedido una nota: los puntos de ese
        premio no vuelven mientras su factura siga en pie. Nunca hace fallar la cancelación."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                for linea in lineas:
                    canje = linea.dcasa_canje_id
                    facturas = ', '.join(linea.invoice_lines.move_id.filtered(
                        lambda m: m.move_type == 'out_invoice' and m.state == 'posted').mapped('name'))
                    texto = self.env._(
                        'El premio %(codigo)s (%(premio)s) ya se cobró en la factura %(facturas)s, que sigue en pie: '
                        'sus %(puntos)s puntos NO vuelven al cancelar el pedido %(pedido)s. Si la venta se deshace de '
                        'verdad, Gerencia hace la nota de crédito de esa factura por el total y los puntos vuelven '
                        'solos.', codigo=canje.codigo, premio=canje.premio_nombre, facturas=facturas,
                        puntos=R.como_puntos(canje.puntos), pedido=self.name)
                    self.sudo().message_post(body=Markup('<p>%s</p>') % texto, message_type='comment',
                                             subtype_xmlid='mail.mt_note')
                    persona = self.env.user.partner_id
                    if persona:
                        self.env['bus.bus']._sendone(persona, 'simple_notification', {
                            'type': 'warning', 'sticky': True,
                            'title': self.env._('Los puntos del premio no vuelven'), 'message': texto})
        except Exception:  # noqa: BLE001 — un aviso nunca hace fallar la cancelación
            _logger.exception('No se pudo avisar del premio ya cobrado del pedido %s', self.name)

    def _action_cancel(self):
        """Un pedido cancelado nunca consumió sus premios: los puntos vuelven con un asiento contrario
        (el libro no se edita). Vale para el carrito web y para la venta del mostrador. Salvo el premio que ya se
        cobró en una factura publicada que sigue en pie: ese no vuelve (``_dcasa_devolver_premios``)."""
        for order in self:
            if order.order_line.dcasa_canje_id:
                order._dcasa_devolver_premios(
                    self.env._('Se canceló el pedido %s. Te devolvimos los puntos.', order.name))
        return super()._action_cancel()

    def _get_update_prices_lines(self):
        # La línea del premio la paga el socio con puntos: la tarifa no la toca.
        return super()._get_update_prices_lines().filtered(lambda line: not line.dcasa_canje_id)

    def action_dcasa_cobrar_premio(self):
        self.ensure_one()
        if self.state not in ('draft', 'sent'):
            raise UserError(self.env._('Los premios se cobran antes de confirmar la venta.'))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Cobrar premio'),
            'res_model': 'dcasa.cobrar.premio.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    # ------------------------------------------------------------------------
    # Puntos en el carrito de la tienda web
    # ------------------------------------------------------------------------

    @api.depends('order_line.product_uom_qty', 'order_line.product_id')
    def _compute_cart_info(self):
        super()._compute_cart_info()
        # El premio no es un producto más en la bolsa: no cuenta en el globo del carrito.
        for order in self:
            premios = order.website_order_line.filtered('dcasa_canje_id')
            if premios:
                order.cart_quantity -= int(sum(premios.mapped('product_uom_qty')))

    def _cart_update_line_quantity(self, line_id, quantity, **kwargs):
        """La línea del premio solo se quita (y eso devuelve los puntos): cambiarle la cantidad
        multiplicaría el descuento. El botón de la tienda no lo permite; esta guarda cubre la RPC."""
        linea = self.order_line.filtered(lambda sol: sol.id == line_id and sol.dcasa_canje_id)
        if linea and quantity > 0:
            return {
                'added_qty': 0,
                'line_id': linea.id,
                'quantity': linea.product_uom_qty,
                'warning': self.env._('El premio se usa una sola vez. Si no lo quieres, quítalo.'),
            }
        return super()._cart_update_line_quantity(line_id, quantity, **kwargs)

    def _set_delivery_method(self, delivery_method, rate=None):
        # Al elegir la entrega (en el pago, o /shop/payment al rehacer el carrito) el envío puede cambiar: el premio se
        # vuelve a revisar para que el total nunca quede negativo.
        resultado = super()._set_delivery_method(delivery_method, rate=rate)
        for orden in self:
            aviso = orden._dcasa_limpiar_premios_web()
            if aviso:
                orden.shop_warning = aviso
        return resultado

    def _verify_cart_after_update(self):
        res = super()._verify_cart_after_update()
        # Si la bolsa se achicó por debajo del premio o el código venció, el premio sale solo
        # y los puntos vuelven (se avisa en la página del carrito).
        aviso = self._dcasa_limpiar_premios_web()
        if aviso:
            self.shop_warning = aviso
        return res

    def _check_cart_is_ready_to_be_paid(self):
        # El último paso antes de cobrar: un premio que venció o se canceló mientras el socio estaba en el pago sale
        # AHORA. Si se quedaba, el pago se capturaba y la venta no se confirmaba («El premio ya no está pendiente»): el
        # cliente pagó y su pedido quedaba en borrador (revisión adversarial, 2026-12-04). Con o sin campaña de precios.
        for orden in self:
            orden._dcasa_limpiar_premios_web()
        return super()._check_cart_is_ready_to_be_paid()

    @api.model
    def _dcasa_modo_puntos_en_carrito(self):
        modo = self.env['ir.config_parameter'].sudo().get_param(PARAM_PUNTOS_EN_CARRITO, 'premios')
        return modo if modo in MODOS_PUNTOS_EN_CARRITO else 'premios'

    def _dcasa_socio_del_carrito(self):
        """La ficha de socio con la que paga este carrito, o vacío: hace falta sesión de la tienda
        (no el visitante público) y una ficha reclamada con PIN y activa. La misma ficha es cliente
        y socio (llave = celular)."""
        self.ensure_one()
        # El visitante sin sesión nunca usa ni ve puntos, aunque el carrito cuelgue de una ficha de socio (compra web
        # sin cuenta con el celular de un socio: dcasa_contactos, compra_sin_cuenta.py).
        if self.env.user._is_public():
            return self.env['res.partner']
        ficha = self.partner_id.commercial_partner_id.sudo()
        if not ficha or ficha._is_public() or not ficha.dcasa_socio_codigo or not ficha.dcasa_reclamada \
                or ficha.dcasa_socio_estado != 'activo':
            return self.env['res.partner']
        return ficha

    def _dcasa_lineas_premio(self):
        return self.order_line.filtered('dcasa_canje_id')

    def _dcasa_total_sin_premios(self):
        """Lo que paga el cliente por los PRODUCTOS antes del descuento con puntos (centavos). El envío no cuenta (ni el
        flete): el que suma el chat de la tienda (dcasa_brian_tienda) puede irse al pagar, cuando la tienda vuelve a
        «te cotizamos» ($0), y un premio que solo cabía gracias al envío dejaría el total negativo (revisión
        adversarial, 2026-11-16). Antes de esa suma los carritos web no tenían envío con precio: es lo de siempre."""
        self.ensure_one()
        lineas = self.order_line - self._dcasa_lineas_premio()
        fletes = lineas_factura.productos_de_flete(lineas.product_id)
        productos = lineas.filtered(lambda line: not line.is_delivery and line.product_id not in fletes)
        return R.a_centavos(sum(productos.mapped('price_total')))

    def _dcasa_envio_que_cuesta_el_premio(self, valor_centavos, puesto=False):
        """Lo que el socio pagaría DE MÁS en el envío por usar un premio de ``valor_centavos`` en este carrito,
        porque la compra queda por debajo del mínimo de la promoción de envío. ``0.0`` si no pierde nada.

        Decisión de la dueña (2026-11-17): «avisarle y no dejar canjear». La revisión adversarial encontró que un
        premio podía tirar la compra por debajo del mínimo y hacerle perder el envío gratis: gastaba puntos para
        pagar más. Aquí solo se MIDE; quien llama decide. ``puesto`` dice si el premio ya está en el carrito (al
        limpiar) o todavía no (al canjear).

        El mínimo lo mide ``dcasa_envios``, que es su dueño, y no siempre está instalado (las pruebas de Socios
        corren solas): sin él no hay promoción que perder y esto devuelve ``0.0``."""
        self.ensure_one()
        if not valor_centavos or not hasattr(self, '_dcasa_promocion_si_la_compra_cambia'):
            return 0.0
        # Cuánto mueve la compra medida la línea del premio: la base sin ITBMS y el valor entero con ITBMS, igual que
        # la pone dcasa.canje._aplicar_en_venta. Tomarlos por igual se equivoca por el impuesto y el aviso mentiría.
        # La compra de ahora, primero: si tal como está no hay promoción (ni envío, ni mínimo, ni fechas), con el
        # premio tampoco la habrá y no hay nada que perder. Así el caso de todos los días sale por aquí sin pagar la
        # segunda cuenta ni la del impuesto del premio.
        ahora = self._dcasa_promocion_si_la_compra_cambia()[1]
        if not puesto and not ahora:
            return 0.0
        valor = valor_centavos / 100.0
        base = self.env['dcasa.canje']._dcasa_impuestos_y_base(valor, self.company_id)[1]
        if puesto:   # ya está en el carrito: «sin premio» es devolverle lo que el premio le bajó
            sin_premio = self._dcasa_promocion_si_la_compra_cambia(base, valor)[1]
            con_premio = ahora
        else:        # todavía no está: «con premio» es la compra de ahora menos lo que le bajaría
            sin_premio = ahora
            con_premio = self._dcasa_promocion_si_la_compra_cambia(-base, -valor)[1]
        perdida = sin_premio - con_premio
        return perdida if perdida > 0 else 0.0

    def _dcasa_limpiar_premios_web(self):
        """Antes de enseñar o cobrar el carrito: fuera las líneas de premios que ya no están pendientes
        (vencieron o se cancelaron) y, si el carrito se achicó por debajo del premio, se quita el
        premio y sus puntos vuelven. Devuelve el aviso para el socio, si lo hay."""
        self.ensure_one()
        if self.state != 'draft' or not self.website_id:
            return None
        aviso = None
        lineas = self._dcasa_lineas_premio().sudo()
        caducas = lineas.filtered(lambda line: line.dcasa_canje_id.estado != 'solicitado')
        if caducas:
            con_permiso(caducas, PREMIO_A_CARGO_DE_QUIEN_LLAMA).unlink()
            aviso = self.env._('El código de tu premio venció o se canceló: lo quitamos del carrito.')
        vivas = lineas - caducas
        # Red: un total negativo nunca (p. ej. si el envío cambió al pagar); los puntos vuelven.
        if vivas and (self._dcasa_total_sin_premios() < R.a_centavos(sum(vivas.dcasa_canje_id.mapped('valor')))
                      or self.currency_id.compare_amounts(self.amount_total, 0.0) < 0):
            self._dcasa_quitar_puntos_web(
                self.env._('Tu carrito quedó por debajo del descuento del premio: te devolvimos los puntos.'))
            aviso = self.env._('Tu carrito quedó por debajo del descuento del premio: te devolvimos los puntos.')
        # Y si el carrito cambió de modo que el premio ahora le cuesta la promoción del envío (y eso le sale igual o
        # más caro que el propio descuento), los puntos vuelven antes de que pague: la dueña eligió que un premio
        # nunca le salga más caro al socio (2026-11-17). Se vuelve a leer porque el bloque de arriba pudo quitarlo.
        puestas = self._dcasa_lineas_premio().sudo().filtered(
            lambda line: line.dcasa_canje_id.estado == 'solicitado')
        if puestas:
            valor = R.a_centavos(sum(puestas.dcasa_canje_id.mapped('valor')))
            if self._dcasa_premio_no_conviene(valor, puesto=True):
                texto = self.env._('Tu carrito cambió y con el premio perderías la promoción del envío: te '
                                   'devolvimos los puntos para que no pagues más.')
                self._dcasa_quitar_puntos_web(texto)
                aviso = texto
        return aviso

    def _dcasa_valores_puntos_web(self):
        """Lo que necesita el carrito para pintar el paso «Usar mis puntos»."""
        self.ensure_one()
        reglas = R.cargar_reglas()
        socio = self._dcasa_socio_del_carrito()
        minimo = reglas['canje'].get('saldoMinimoParaCanjear') or 0
        valores = {
            'dcasa_socio': socio,
            'dcasa_modo_puntos': self._dcasa_modo_puntos_en_carrito(),
            'dcasa_reglas': reglas,
            'dcasa_fmt_puntos': R.como_puntos,
            'dcasa_fmt_dolares': R.como_dolares,
            'dcasa_premio_aplicado': self._dcasa_lineas_premio().dcasa_canje_id.filtered(
                lambda c: c.estado == 'solicitado')[:1],
            'dcasa_premios': self.env['dcasa.premio'],
            'dcasa_puntos_libres_max': 0,
            'dcasa_saldo': 0,
            # Lo que puede USAR hoy: los puntos de misiones no se canjean hasta su primera compra con puntos.
            'dcasa_canjeable': 0,
            'dcasa_minimo': minimo,
            'dcasa_total_centavos': 0,
        }
        if not socio or self.state != 'draft':
            return valores
        saldo = socio.dcasa_saldo
        canjeable = socio._dcasa_saldo_canjeable()
        total = self._dcasa_total_sin_premios()
        valores['dcasa_saldo'] = saldo
        valores['dcasa_canjeable'] = canjeable
        valores['dcasa_total_centavos'] = total
        valores['dcasa_premios'] = self.env['dcasa.premio']._catalogo('descuento').filtered(
            lambda p: p.puntos >= minimo and R.a_centavos(p.valor) <= total)
        if valores['dcasa_modo_puntos'] == 'todo':
            try:
                cabe = min(canjeable, R.puntos_que_caben(total, reglas))
            except R.FaltaConfigurar:
                cabe = 0  # sin la cifra en puntos.json, el canje libre no existe
            valores['dcasa_puntos_libres_max'] = cabe if cabe >= minimo else 0
        return valores

    def _dcasa_premio_no_conviene(self, valor_centavos, puesto=False):
        """¿Un premio de ``valor_centavos`` en este carrito le sale al socio igual o más caro que su descuento, por
        hacerle perder la promoción del envío? Devuelve lo que pagaría de envío (dinero) o ``0.0``."""
        self.ensure_one()
        perdida = self._dcasa_envio_que_cuesta_el_premio(valor_centavos, puesto=puesto)
        return perdida if perdida and R.a_centavos(perdida) >= valor_centavos else 0.0

    def _dcasa_exigir_que_el_premio_convenga(self, valor_centavos):
        """El premio nunca puede salirle más caro que su descuento (la dueña, 2026-11-17: «avisarle y no dejar
        canjear»): si al usarlo la compra baja del mínimo de la promoción del envío y el envío que pagaría iguala o
        pasa lo que le descuenta el premio, se le avisa y no se canjea. Sus puntos no se mueven: el canje ni se pide.
        Si le sigue conviniendo (el descuento es mayor que el envío que perdería), se deja."""
        self.ensure_one()
        perdida = self._dcasa_premio_no_conviene(valor_centavos)
        if not perdida:
            return
        raise UserError(self.env._(
            'Con ese premio tu compra baja de lo que pide la promoción del envío, así que pagarías %(envio)s de '
            'envío y el premio solo te descuenta %(premio)s: te saldría más caro. Guarda tus puntos para la próxima '
            'o agrega algo al carrito.',
            envio=R.como_dolares(R.a_centavos(perdida)), premio=R.como_dolares(valor_centavos)))

    def _dcasa_usar_puntos_web(self, premio=None, puntos=None):
        """El socio usa sus puntos en su carrito: se pide el canje (reserva los puntos, código de
        72 h) y se aplica a la orden como una línea negativa. Nunca deja saldo negativo ni un total
        negativo: solo cabe un premio por carrito y su valor no pasa del carrito."""
        self.ensure_one()
        socio = self._dcasa_socio_del_carrito()
        if not socio:
            raise UserError(self.env._('Para usar tus puntos entra a tu cuenta de socio.'))
        if self.state != 'draft':
            raise UserError(self.env._('Este pedido ya no es un carrito.'))
        self._dcasa_limpiar_premios_web()
        if self._dcasa_lineas_premio().filtered(lambda line: line.dcasa_canje_id.estado == 'solicitado'):
            raise UserError(self.env._('Ya tienes un premio en este carrito. Quítalo para elegir otro.'))
        reglas = R.cargar_reglas()
        total = self._dcasa_total_sin_premios()
        if total <= 0:
            raise UserError(self.env._('Tu carrito está vacío: agrega productos antes de usar tus puntos.'))
        Premio = self.env['dcasa.premio'].sudo()
        if not premio:
            if self._dcasa_modo_puntos_en_carrito() != 'todo':
                raise UserError(self.env._('En la tienda web los puntos se usan con los premios del catálogo.'))
            premio = Premio.search([('libre', '=', True)], limit=1)
            if not premio:
                raise UserError(self.env._('El canje libre no está configurado.'))
            if not isinstance(puntos, int) or isinstance(puntos, bool) or puntos <= 0:
                raise UserError(self.env._('Escribe cuántos puntos quieres usar.'))
            try:
                valor_centavos = R.centavos_de_puntos(puntos, reglas)
            except R.FaltaConfigurar as error:
                raise UserError(self.env._('El canje libre no está configurado.')) from error
        else:
            premio = premio.sudo()
            if premio.libre or premio.tipo != 'descuento' or premio not in Premio._catalogo('descuento'):
                raise UserError(self.env._('Ese premio no se puede usar en la tienda web.'))
            puntos = None
            valor_centavos = R.a_centavos(premio.valor)
        if valor_centavos > total:
            raise UserError(self.env._(
                'Ese descuento (%s) es mayor que tu carrito. Elige uno más pequeño.', R.como_dolares(valor_centavos)))
        self._dcasa_exigir_que_el_premio_convenga(valor_centavos)
        canje = self.env['dcasa.canje']._pedir(socio, premio, puntos=puntos, origen='web')
        canje._aplicar_en_venta(self)
        return canje

    def _dcasa_quitar_puntos_web(self, motivo=None):
        """El socio quita el premio del carrito: se cancela el canje y los puntos vuelven. Y si con el premio puesto
        la compra había bajado del mínimo de la promoción del envío, se vuelve a ofrecer: el sincronizador de envíos
        solo quita esa línea, nunca la repone, así que sin esto el socio se quedaba sin puntos Y sin envío gratis."""
        self.ensure_one()
        lineas = self._dcasa_lineas_premio().sudo()
        # Esta función quita la línea ella misma: cerrar el canje no tiene que volver a quitarla.
        con_permiso(lineas.dcasa_canje_id, PREMIO_A_CARGO_DE_QUIEN_LLAMA)._cancelar_por_socio(
            motivo or self.env._('Quitaste el premio del carrito.'))
        con_permiso(lineas, PREMIO_A_CARGO_DE_QUIEN_LLAMA).unlink()
        if hasattr(self, '_dcasa_promocion_volver_a_ofrecer'):
            self._dcasa_promocion_volver_a_ofrecer()
        return True


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_canje_id = fields.Many2one('dcasa.canje', string='Premio cobrado', readonly=True, copy=False,
                                     index='btree_not_null', ondelete='restrict')

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('dcasa_canje_id') for vals in vals_list):
            self._dcasa_exigir_servidor_para_el_premio()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('dcasa_canje_id'):
            self._dcasa_exigir_servidor_para_el_premio()
        if CAMPOS_DEL_PREMIO.intersection(vals) and not self._dcasa_lo_escribe_el_sistema():
            premios = self.filtered(lambda linea: linea.dcasa_canje_id and linea._dcasa_premio_cambiaria(vals))
            if premios and not (self - premios):
                # Alguien edita la línea del premio: no. Vale para cualquiera (también Gerencia): lo que descuenta un
                # premio lo pone su canje.
                raise UserError(self.env._(
                    'La línea de un premio no se cambia: lo que descuenta lo pone el premio (%s). Si no va en esta '
                    'venta, quítala; el código sigue sirviendo para otra.',
                    ', '.join(premios.dcasa_canje_id.mapped('codigo'))))
            if premios:
                # Un cambio a muchas líneas a la vez (p. ej. «descuento en todas las líneas»): va a los productos y el
                # premio se queda entero.
                libres = {campo: valor for campo, valor in vals.items() if campo not in CAMPOS_DEL_PREMIO}
                if libres:
                    super(SaleOrderLine, premios).write(libres)
                return super(SaleOrderLine, self - premios).write(vals)
        return super().write(vals)

    @api.model
    def _dcasa_lo_escribe_el_sistema(self):
        """El servidor aplicando el canje (``_aplicar_en_venta``) o un proceso con ``sudo()`` (la tienda web)."""
        return bool(self.env.su or tiene_permiso(self.env, APLICANDO_PREMIO))

    def _dcasa_premio_cambiaria(self, vals):
        """¿Estos valores cambian de verdad lo que descuenta esta línea de premio? Volver a escribir lo mismo (lo hace
        la pantalla al guardar) no es un cambio."""
        self.ensure_one()
        return valores_que_cambian(self, vals, CAMPOS_DEL_PREMIO)

    @api.model
    def _dcasa_exigir_servidor_para_el_premio(self):
        """La marca «premio cobrado» exime a la línea del tope de descuento: solo la pone el servidor al aplicar un
        canje (``dcasa.canje._aplicar_en_venta``) o Gerencia. Si la vendedora pudiera escribirla a mano, bastaría con
        apuntar a cualquier canje para meter una rebaja sin tope (revisión adversarial, 2026-10-16)."""
        usuario = self.env.user
        if (self.env.su or tiene_permiso(self.env, APLICANDO_PREMIO)
                or usuario.has_group('sales_team.group_sale_manager') or usuario.has_group('base.group_system')):
            return
        raise AccessError(self.env._(
            'El premio canjeado lo pone el sistema al aplicar el código, no se escribe a mano.'))

    def _dcasa_exenta_tope_descuento(self):
        # La línea de premio es negativa por diseño: la pagan los puntos, no la vendedora.
        return super()._dcasa_exenta_tope_descuento() or bool(self.dcasa_canje_id)

    def _dcasa_pagada_por_el_programa(self):
        return super()._dcasa_pagada_por_el_programa() or bool(self.dcasa_canje_id)

    def _is_sellable(self):
        # En el carrito, la línea del premio no enlaza a ningún producto ni cambia de cantidad.
        return super()._is_sellable() and not self.dcasa_canje_id

    def unlink(self):
        # En un carrito web, quitar la línea del premio (el botón «Quitar» de la tienda) devuelve los
        # puntos: si no, quedarían reservados hasta que el código venza. En el mostrador la vendedora
        # puede quitar la línea y el código sigue valiendo (se cobra en otra venta).
        if not tiene_permiso(self.env, PREMIO_A_CARGO_DE_QUIEN_LLAMA):
            web = self.filtered(lambda line: line.dcasa_canje_id and line.order_id.website_id
                                and line.order_id.state == 'draft')
            # La línea se quita justo después, aquí: cerrar el canje no la busca para quitarla (ya se va).
            con_permiso(web.sudo().dcasa_canje_id, PREMIO_A_CARGO_DE_QUIEN_LLAMA)._cancelar_por_socio(
                self.env._('Quitaste el premio del carrito.'))
        return super().unlink()

    def _dcasa_etiqueta(self):
        """La línea con que se cobró un premio se imprime identificada como tal."""
        if self.dcasa_canje_id:
            return "Premio Socios D'CASA"
        return super()._dcasa_etiqueta()

    def _dcasa_va_aparte(self):
        """El premio es un descuento, no un servicio que se cobra: se queda entre los muebles."""
        if self.dcasa_canje_id:
            return False
        return super()._dcasa_va_aparte()
