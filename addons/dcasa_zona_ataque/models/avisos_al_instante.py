"""Avisos al instante por Telegram a la gente de la Zona de Ataque (pedido de la dueña, 2026-12-17).

Antes los mandaba a mano un agente de IA que revisaba cada 5 minutos. Ahora los manda el sistema en el momento, por el
MISMO bot de siempre (``brian.telegram.enlace``), a las personas de la Zona (``res.users._za_personas()``, sin los
agentes de IA):

1. **Venta web nueva**: al confirmarse una compra de la tienda en línea, pagada o no. Dice el pedido, el total, el
   primer producto y cómo se entrega; con «Retiro en sucursal de Ferguson» lo marca con ⚠️ para que se le confirme la
   sucursal al cliente. Si además la compra quedó sin pago (el aviso «Web: pago pendiente» de ``website_dcasa``), a la
   Zona le llega UN solo mensaje con las dos cosas (Caja y Gerencia reciben el suyo como siempre).
2. **Entró un pago**: una transacción de la tienda (Yappy, tarjeta, transferencia) que queda hecha o autorizada, una
   factura de la compra web que queda pagada en Caja, o un comprobante que se manda a Caja para validar. Una vez por
   pago (marca en la transacción, la factura o el comprobante). Si el pago llega junto con la confirmación de la compra,
   va dentro del aviso de la venta y no se repite.
3. **Contestó un cliente de la Zona** (``avisos_al_instante_chat.py``).

Cada aviso tiene su interruptor en los Ajustes de la Zona (encendidos de fábrica). Un aviso NUNCA hace fallar lo que lo
dispara (una venta, un pago, un mensaje): todo va en un savepoint propio, un error queda como advertencia en el registro
y los de la tienda salen DESPUÉS del commit (``_dcasa_telegram_despues``: Telegram puede tardar).
"""
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Mientras se confirma una compra web cuyo aviso de «venta nueva» va a la Zona: el aviso de «Web: pago pendiente» no le
# manda Telegram a la Zona (lo lleva el de la venta: un solo mensaje).
CLAVE_SIN_ZONA = 'dcasa_za_venta_nueva_avisa'
ESTADOS_PAGADOS = ('done', 'authorized')
OPERACIONES_SIN_AVISO = ('refund', 'validation')
# Las marcas de «ya se avisó» en la venta, el pago y la factura las escribe solo el servidor (con sudo): por RPC nadie
# las toca (así nadie calla un aviso a mano). No empiezan por ``dcasa_za_``: no son datos de la Zona en esos modelos.
SOLO_EL_SISTEMA = 'base.group_system'


def dinero(valor):
    return f'${valor or 0:,.2f}'


def en_silencio(env, que, funcion, *args, **kwargs):
    """Corre ``funcion`` sin que un error suyo toque lo de quien llama. Lo pendiente de quien llama se escribe ANTES y
    fuera del savepoint: así un error que no es del aviso no se traga aquí (lo mismo que ``pago_web._action_confirm``).
    Devuelve lo que devuelva la función, o 0 si falló."""
    env.flush_all()
    try:
        with env.cr.savepoint(flush=False):
            return funcion(*args, **kwargs)
    except Exception:   # noqa: BLE001 — un aviso es un extra: nunca frena nada
        _logger.warning('Zona de Ataque: no se pudo %s.', que, exc_info=True)
        return 0


class ZaAjustesAvisosAlInstante(models.Model):
    _inherit = 'dcasa.za.ajustes'

    aviso_venta_web = fields.Boolean(
        'Avisar cada venta web nueva', default=True, tracking=True,
        help='Al confirmarse una compra de la tienda en línea (pagada o no) le llega un Telegram a la gente de la '
             'Zona: el pedido, el total, el primer producto y cómo se entrega (con ⚠️ si es retiro en una sucursal '
             'de Ferguson). Encendido de fábrica.')
    aviso_pago_web = fields.Boolean(
        'Avisar cada pago de una compra web', default=True, tracking=True,
        help='Cuando entra un pago de una compra de la tienda en línea (Yappy, tarjeta, transferencia, un pago que '
             'registra Caja o un comprobante que se manda a Caja) le llega un Telegram a la gente de la Zona, una vez '
             'por pago. Encendido de fábrica.')
    aviso_cliente_contesto = fields.Boolean(
        'Avisar cuando contesta un cliente de la Zona', default=True, tracking=True,
        help='Cuando un cliente de la Zona contesta después de un mensaje nuestro (de la Zona o una plantilla), le '
             'llega un Telegram a la persona de su caso (o a toda la Zona si el caso no tiene persona). Como mucho uno '
             'por caso cada 15 minutos; con 🔴 URGENTE si habla de pago, entrega, demora o una queja. Encendido de '
             'fábrica.')


class ResUsersAvisosAlInstante(models.Model):
    _inherit = 'res.users'

    @api.private
    @api.model
    def _za_personas_para_avisos(self):
        """Las personas de la Zona que reciben los avisos al instante: activas, sin los agentes de IA ni el
        superusuario."""
        return self._za_personas().filtered(
            lambda u: u.active and not u._is_superuser() and not u._brian_es_agente())


class SaleOrderAvisosAlInstante(models.Model):
    _inherit = 'sale.order'

    dcasa_aviso_zona_venta_en = fields.Datetime(
        'Aviso de venta web a la Zona', readonly=True, copy=False, groups=SOLO_EL_SISTEMA,
        help='Cuándo se le avisó a la gente de la Zona por Telegram de esta venta web nueva. Se avisa una sola vez.')

    # ------------------------------------------------------------------
    # Lo que dice el aviso
    # ------------------------------------------------------------------

    def _za_es_ferguson(self):
        """¿El cliente escogió retirarlo en una sucursal de Ferguson? Con la misma regla del checkout
        (``_dcasa_coordinar_con_transportista``, que ``dcasa_ubicacion`` extiende) y, de respaldo, el nombre del método
        de entrega o la línea del flete a Ferguson."""
        self.ensure_one()
        orden = self.sudo()
        if orden._dcasa_coordinar_con_transportista():
            return True
        textos = [orden.carrier_id.name or ''] + orden.order_line.mapped('name')
        return any('ferguson' in (texto or '').lower() for texto in textos)

    def _za_texto_productos(self):
        """«Cama Queen Rio (+2 más)»: el primer producto de la compra y cuántos más (sin envío ni notas)."""
        self.ensure_one()
        lineas = self.sudo().order_line.filtered(
            lambda linea: not linea.display_type and linea.product_id
            and not getattr(linea, 'is_delivery', False))
        if not lineas:
            return self.env._('sin productos')
        bienes = lineas.filtered(lambda linea: linea.product_id.type != 'service') or lineas
        primero = bienes[0].product_id.with_context(display_default_code=False).display_name
        resto = len(lineas) - 1
        return primero if not resto else self.env._('%(primero)s (+%(n)s más)', primero=primero, n=resto)

    def _za_texto_entrega(self):
        self.ensure_one()
        if self._za_es_ferguson():
            return self.env._('⚠️ Retiro en sucursal Ferguson, confírmale la sucursal.')
        como = (self._dcasa_entrega_como() or '').strip()
        return self.env._('Entrega: %s.', como.rstrip('.')) if como else self.env._('Entrega: por coordinar.')

    def _za_texto_venta_nueva(self, pagos, sin_pago_avisado):
        """El aviso de la venta. ``pagos``: las transacciones ya cobradas que entran en este mismo aviso;
        ``sin_pago_avisado``: la tienda la confirmó sola y sin dinero (el aviso de «Web: pago pendiente»)."""
        self.ensure_one()
        orden = self.sudo()
        lineas = [
            self.env._('🛒 Venta web nueva · %(pedido)s · %(monto)s · %(productos)s.', pedido=orden.name,
                       monto=dinero(orden.amount_total), productos=orden._za_texto_productos()),
            orden._za_texto_entrega(),
        ]
        if orden.partner_id:
            lineas.append(self.env._('Cliente: %s.', orden.partner_id.display_name))
        if pagos:
            lineas.append(self.env._('✅ Ya pagada · %(monto)s · %(forma)s.', monto=dinero(sum(pagos.mapped('amount'))),
                                     forma=', '.join(dict.fromkeys(tx._za_forma_de_pago() for tx in pagos))))
        elif sin_pago_avisado:
            lineas.append(self.env._(
                '⏳ Todavía no hay pago: mira si llegó (banco, Yappy o comprobante) o escríbele; no se entrega hasta '
                'que esté pagado. Lo ves en Ventas › Hoy › Web: pago por validar.'))
        elif orden.dcasa_web_pago_pendiente:
            lineas.append(self.env._('⏳ Todavía sin pago.'))
        return '\n'.join(lineas)

    # ------------------------------------------------------------------
    # Mandar
    # ------------------------------------------------------------------

    @api.model
    def _za_mandar_a_la_zona(self, texto, orden=None):
        """El Telegram a la gente de la Zona, después del commit. Con el bot de la Zona (``telegram_bot_zona.py``), por
        él y con «👀 Ver pedido» a quien lo vinculó; a los demás (o a todos, sin ese bot), por el de Brian como el
        aviso de «Web: pago pendiente». Devuelve a cuántos chats."""
        personas = self.env['res.users']._za_personas_para_avisos()
        if not personas:
            return 0
        Bot = self.env['dcasa.za.telegram.enlace']
        enviados, resto = Bot._avisar(personas, texto, Bot._botones_pedido(orden) if Bot._hay_bot() else None,
                                      despues=True)
        if resto:
            enviados += self.with_context(**{CLAVE_SIN_ZONA: False})._dcasa_telegram_despues(resto, texto)
        return enviados

    @api.model
    def _dcasa_telegram_despues(self, usuarios, texto):
        """Mientras se confirma una compra cuyo aviso de venta va a la Zona, el de «Web: pago pendiente» no le llega
        aparte: lo lleva el de la venta."""
        if self.env.context.get(CLAVE_SIN_ZONA) and usuarios:
            usuarios = usuarios - self.env['res.users']._za_personas_para_avisos()
        return super()._dcasa_telegram_despues(usuarios, texto)

    def _za_pendientes_de_aviso_de_venta(self):
        return self.sudo().filtered(lambda o: o.website_id and o.state == 'sale' and not o.dcasa_aviso_zona_venta_en)

    def _action_confirm(self):
        avisar = False
        try:
            avisar = bool(self.env['dcasa.za.ajustes'].obtener().aviso_venta_web and self.sudo().filtered(
                lambda o: o.website_id and not o.dcasa_aviso_zona_venta_en))
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo revisar el aviso de venta web.', exc_info=True)
        if not avisar:
            return super()._action_confirm()
        resultado = super(SaleOrderAvisosAlInstante, self.with_context(**{CLAVE_SIN_ZONA: True}))._action_confirm()
        en_silencio(self.env, 'avisar la venta web nueva', self._za_avisar_venta_nueva)
        return resultado

    def _za_avisar_venta_nueva(self):
        """El aviso de cada compra web recién confirmada (una vez por pedido). Devuelve cuántas avisó."""
        if not self.env['dcasa.za.ajustes'].obtener().aviso_venta_web:
            return 0
        sin_pago_avisado = self._dcasa_separar_web_sin_pago() and self._dcasa_la_confirmo_la_tienda()
        avisadas = 0
        for orden in self._za_pendientes_de_aviso_de_venta():
            orden.write({'dcasa_aviso_zona_venta_en': fields.Datetime.now()})
            pagos = orden.transaction_ids._za_pagos_sin_aviso()
            texto = orden._za_texto_venta_nueva(pagos, sin_pago_avisado and orden.dcasa_web_pago_pendiente)
            if pagos:
                # El pago va dentro de este aviso: ya no sale aparte.
                pagos.write({'dcasa_aviso_zona_pago_en': fields.Datetime.now()})
            self._za_mandar_a_la_zona(texto, orden)
            avisadas += 1
        return avisadas

    # ------------------------------------------------------------------
    # Entró un pago
    # ------------------------------------------------------------------

    @api.model
    def _za_avisar_pago(self, orden, monto, forma):
        """«💰 Entró un pago · S0XXXX · $XXX.XX · Yappy.» a la gente de la Zona."""
        texto = self.env._('💰 Entró un pago · %(pedido)s · %(monto)s · %(forma)s.', pedido=orden.name,
                           monto=dinero(monto), forma=forma)
        if orden.partner_id:
            texto += '\n' + self.env._('Cliente: %s.', orden.partner_id.sudo().display_name)
        return self._za_mandar_a_la_zona(texto, orden)


class PaymentTransactionAvisosAlInstante(models.Model):
    _inherit = 'payment.transaction'

    dcasa_aviso_zona_pago_en = fields.Datetime(
        'Aviso del pago a la Zona', readonly=True, copy=False, groups=SOLO_EL_SISTEMA,
        help='Cuándo se le avisó a la gente de la Zona por Telegram de este pago de una compra web. Una sola vez.')

    def _za_pagos_sin_aviso(self):
        return self.sudo().filtered(
            lambda tx: tx.state in ESTADOS_PAGADOS and tx.operation not in OPERACIONES_SIN_AVISO
            and not tx.dcasa_aviso_zona_pago_en)

    def _za_forma_de_pago(self):
        """En palabras: Yappy, tarjeta, transferencia o pago en la tienda."""
        self.ensure_one()
        codigo = self.provider_code
        if codigo == 'yappy':
            return 'Yappy'
        if codigo == 'tilopay':
            return self.env._('tarjeta')
        if codigo == 'custom':
            if getattr(self.provider_id, 'custom_mode', '') == 'cash_on_delivery':
                return self.env._('pago en la tienda')
            return self.env._('transferencia')
        return self.provider_id.name or codigo or self.env._('pago en línea')

    def _za_avisar_pagos(self, solo_confirmadas):
        """El aviso de cada pago cobrado de una compra web que todavía no lo tiene. ``solo_confirmadas``: si la compra
        todavía no está confirmada, se espera a que se confirme (el pago irá dentro del aviso de la venta)."""
        if not self.env['dcasa.za.ajustes'].obtener().aviso_pago_web:
            return 0
        Orden = self.env['sale.order']
        avisados = 0
        for tx in self._za_pagos_sin_aviso():
            ordenes = tx.sale_order_ids.filtered(lambda o: o.website_id and o.state != 'cancel')
            if solo_confirmadas:
                ordenes = ordenes.filtered(lambda o: o.state == 'sale')
            if not ordenes:
                continue
            tx.write({'dcasa_aviso_zona_pago_en': fields.Datetime.now()})
            Orden._za_avisar_pago(ordenes[0], tx.amount, tx._za_forma_de_pago())
            avisados += 1
        return avisados

    def _set_done(self, *, state_message=None, extra_allowed_states=()):
        hechas = super()._set_done(state_message=state_message, extra_allowed_states=extra_allowed_states)
        en_silencio(self.env, 'avisar un pago web', hechas._za_avisar_pagos, True)
        return hechas

    def _set_authorized(self, *, state_message=None, extra_allowed_states=()):
        autorizadas = super()._set_authorized(state_message=state_message, extra_allowed_states=extra_allowed_states)
        en_silencio(self.env, 'avisar un pago web', autorizadas._za_avisar_pagos, True)
        return autorizadas

    def _post_process(self):
        """Después del proceso de Odoo (que confirma la compra): el pago que no entró en el aviso de la venta (por
        ejemplo, si la compra no se pudo confirmar sola) se avisa aquí."""
        resultado = super()._post_process()
        en_silencio(self.env, 'avisar un pago web', self._za_avisar_pagos, False)
        return resultado


class AccountMoveAvisosAlInstante(models.Model):
    _inherit = 'account.move'

    dcasa_aviso_zona_pago_en = fields.Datetime(
        'Aviso del pago a la Zona', readonly=True, copy=False, groups=SOLO_EL_SISTEMA,
        help='Cuándo se le avisó a la gente de la Zona por Telegram de que esta factura de una compra web quedó '
             'pagada. Una sola vez.')

    def _invoice_paid_hook(self):
        resultado = super()._invoice_paid_hook()
        en_silencio(self.env, 'avisar una factura web pagada', self._za_avisar_factura_pagada)
        return resultado

    def _za_avisar_factura_pagada(self):
        """Una factura de una compra web que Caja deja pagada. Si la compra ya se cobró en línea, ese pago ya se avisó
        (la factura es la del mismo dinero): no se repite."""
        if not self.env['dcasa.za.ajustes'].obtener().aviso_pago_web:
            return 0
        avisadas = 0
        for factura in self.sudo().filtered(
                lambda m: m.move_type == 'out_invoice' and m.state == 'posted' and not m.dcasa_aviso_zona_pago_en
                and m.payment_state in ('paid', 'in_payment')):
            ordenes = factura.invoice_line_ids.sale_line_ids.order_id.filtered(
                lambda o: o.website_id and o.state != 'cancel')
            if not ordenes:
                continue
            factura.write({'dcasa_aviso_zona_pago_en': fields.Datetime.now()})
            if ordenes.transaction_ids.filtered(
                    lambda tx: tx.state in ESTADOS_PAGADOS and tx.operation not in OPERACIONES_SIN_AVISO):
                continue
            pagos = factura._get_reconciled_payments()
            diarios = ', '.join(dict.fromkeys(pagos.journal_id.mapped('name')))
            forma = self.env._('pago registrado en Caja (%s)', diarios) if diarios \
                else self.env._('pago registrado en Caja')
            self.env['sale.order']._za_avisar_pago(ordenes[0], factura.amount_total - factura.amount_residual
                                                   or factura.amount_total, forma)
            avisadas += 1
        return avisadas


class ZaComprobanteAvisosAlInstante(models.Model):
    _inherit = 'dcasa.za.comprobante'

    @api.model_create_multi
    def create(self, vals_list):
        comprobantes = super().create(vals_list)
        en_silencio(self.env, 'avisar un comprobante de una compra web', comprobantes._za_avisar_comprobante)
        return comprobantes

    def _za_avisar_comprobante(self):
        """Un comprobante de pago de una compra web que se manda a Caja: entró un pago, por validar."""
        if not self.env['dcasa.za.ajustes'].obtener().aviso_pago_web:
            return 0
        avisados = 0
        for comprobante in self.sudo().filtered(lambda c: c.orden_id.website_id and c.estado == 'pendiente'):
            forma = dict(self._fields['forma']._description_selection(self.env)).get(comprobante.forma) \
                if comprobante.forma else ''
            texto = self.env._('comprobante por validar (%s)', forma) if forma \
                else self.env._('comprobante por validar')
            self.env['sale.order']._za_avisar_pago(comprobante.orden_id, comprobante.monto_esperado
                                                   or comprobante.orden_id.amount_total, texto)
            avisados += 1
        return avisados
