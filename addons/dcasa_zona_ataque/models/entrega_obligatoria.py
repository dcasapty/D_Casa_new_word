"""Envío o retiro OBLIGATORIO antes de cobrar o confirmar (aprobado por el dueño el 2026-12-19, punto 2 del plan «del
pago al chofer»). Extiende lo de PR #169 (``cotizacion_api._za_falta_como_se_entrega``): ya no basta con «tiene envío».

«Así ningún pedido se queda sin saber a dónde va.» Cuenta como «dicho» una de estas tres:

* **Retiro en la tienda** (el método de entrega de retiro de Bodega, ``dcasa_es_retiro``, u otro que no es a domicilio);
* **Sucursal de una transportista** (el método de Ferguson de la tienda web, ``dcasa_ferguson``): el cliente lo retira
  en la sucursal;
* **A domicilio, directo**: con la ZONA y el precio del envío en la cotización (la línea del envío con su lugar de la
  calculadora) **y** la UBICACIÓN EXACTA del cliente, confirmada (el punto en el mapa, ``dcasa_ubicacion``). La zona
  sola no basta (el caso S04143: entrega directa en La Chorrera, ni Ferguson ni Uno Express): el chofer necesita el
  punto.

Interruptores (Ajustes de la Zona › «Envío o retiro obligatorio»):

* ``envio_obligatorio_zona`` (ENCENDIDO de fábrica): la Zona no manda el comprobante a Caja sin eso (Caja confirma la
  venta al validar el comprobante). El **enlace de pago** ya no depende del envío (el dueño, 2026-12-20): solo pide
  decir si es envío o retiro, con un toque (``enlace_pago.py``); la zona, el precio del envío y el punto no lo frenan.
* ``envio_obligatorio_ventas`` (APAGADO): una vendedora no confirma una venta suya (origen «Vendedora») sin eso.
* ``envio_obligatorio_juan`` (APAGADO): nadie confirma a mano una cotización de Juan (origen «Chatbot») sin eso.

Lo que nunca se frena: un pedido con un pago en marcha o hecho (la pasarela confirma después de cobrar: un pago nunca
falla por esto, igual que los apartados), las compras de la tienda web (tienen sus propias reglas en el paso de entrega,
``dcasa_ubicacion/models/flete.py``) y, como en PR #169, nada si no existe un método de «Retiro en tienda» (la persona
no tendría cómo escoger el retiro).
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

# Lo que falta, en una palabra (para la pantalla y las pruebas).
FALTA_DECIR = 'sin_decir'          # ni retiro, ni sucursal, ni envío
FALTA_ENVIO = 'sin_envio'          # va a domicilio pero sin la zona ni el precio del envío
FALTA_PUNTO = 'sin_punto'          # tiene la zona y el precio, pero no la ubicación exacta confirmada
FALTA_TARIFA = 'sin_tarifa'        # va por Uno Express y una persona todavía no le puso el precio
CANALES = ('zona', 'ventas', 'juan')
# Saltarse la revisión en una confirmación del sistema que ya la hizo (p. ej. Caja al validar un comprobante que la Zona
# mandó cuando la regla estaba apagada). Solo por código: por RPC no llega un objeto.
CLAVE_SIN_EXIGIR_ENTREGA = 'dcasa_sin_exigir_entrega'


class ZaAjustesEntregaObligatoria(models.Model):
    _inherit = 'dcasa.za.ajustes'

    envio_obligatorio_zona = fields.Boolean(
        'Zona: envío o retiro obligatorio', default=True, tracking=True,
        help='La Zona no manda el comprobante a Caja de una venta que no dice cómo se entrega: «Retira en la tienda», '
             '«Sucursal de Ferguson» o a domicilio con su zona, el precio del envío y la ubicación exacta del cliente '
             '(la zona sola no basta). El enlace de pago solo pide decir si es envío o retiro. Encendido de fábrica.')
    envio_obligatorio_ventas = fields.Boolean(
        'Ventas: envío o retiro obligatorio', default=False, tracking=True,
        help='Lo mismo para las ventas de las vendedoras de tienda: no se confirman sin decir cómo se entregan. '
             'Apagado de fábrica.')
    envio_obligatorio_juan = fields.Boolean(
        'Juan: envío o retiro obligatorio', default=False, tracking=True,
        help='Lo mismo para las cotizaciones que arma Juan: no se confirman a mano sin decir cómo se entregan (un pago '
             'en línea nunca se frena). Apagado de fábrica.')

    @api.private
    def envio_obligatorio(self, canal):
        """¿El interruptor de ``canal`` (``zona``, ``ventas`` o ``juan``) está encendido?"""
        self.ensure_one()
        return canal in CANALES and bool(self.sudo()[f'envio_obligatorio_{canal}'])


class SaleOrderEntregaObligatoria(models.Model):
    _inherit = 'sale.order'

    @api.private
    def _dcasa_canal_de_entrega(self):
        """De quién es la venta para esta regla: ``zona``, ``juan`` (la armó el chatbot), ``web`` (tienda en línea:
        tiene sus propias reglas) o ``ventas`` (una vendedora)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.dcasa_za_caso_id or orden.dcasa_za_armada or orden.dcasa_origen == 'zona':
            return 'zona'
        if orden.dcasa_origen == 'chatbot':
            return 'juan'
        if orden.website_id or orden.dcasa_origen == 'web':
            return 'web'
        return 'ventas'

    @api.private
    def _dcasa_destino_de_entrega(self):
        """La dirección a la que va (la de entrega de la venta, o el cliente)."""
        self.ensure_one()
        orden = self.sudo()
        return orden.partner_shipping_id or orden.partner_id

    @api.private
    def _dcasa_como_se_entrega(self):
        """Cómo se entrega y qué le falta: ``{opcion, falta, zona, tiene_punto, punto_confirmado}``.

        ``opcion``: ``retiro``, ``ferguson``, ``uno_express``, ``domicilio`` o ``''``. ``falta``: ``''`` (está dicho) o
        ``sin_decir`` / ``sin_envio`` / ``sin_punto`` / ``sin_tarifa``. ``zona``: el lugar de la calculadora
        del envío sumado."""
        self.ensure_one()
        orden = self.sudo()
        opcion = orden._dcasa_entrega_opcion()     # dcasa_ubicacion/models/flete.py: la misma regla del checkout
        envios = orden.order_line.filtered(lambda linea: linea._dcasa_es_envio() and not linea.display_type)
        lugar = envios.dcasa_envio_lugar_id[:1]
        destino = orden._dcasa_destino_de_entrega()
        tiene_punto = bool(destino and destino._dcasa_ubic_punto())
        confiable = bool(destino and destino._dcasa_ubic_confiable())
        datos = {'opcion': opcion, 'falta': '', 'zona': lugar.display_name if lugar else '',
                 'tiene_punto': tiene_punto, 'punto_confirmado': confiable,
                 'zona_del_punto': (destino.dcasa_ubic_zona or '') if destino else ''}
        if opcion in ('retiro', 'ferguson'):
            return datos
        if opcion == 'uno_express':
            return {**datos, 'falta': FALTA_TARIFA if orden._dcasa_uno_express_por_confirmar() else ''}
        if opcion != 'domicilio':
            return {**datos, 'falta': FALTA_DECIR}
        cobrado = sum(envios.filtered(lambda linea: not linea.dcasa_promocion_envio_id).mapped('price_unit'))
        if not lugar or orden.currency_id.compare_amounts(cobrado, 0) <= 0 and not envios.dcasa_promocion_envio_id:
            return {**datos, 'falta': FALTA_ENVIO}
        if not confiable:
            return {**datos, 'falta': FALTA_PUNTO}
        return datos

    @api.private
    def _dcasa_texto_de_lo_que_falta(self, falta, zona=''):
        """La frase para la persona (sin el «antes de…», que pone cada puerta)."""
        self.ensure_one()
        if falta == FALTA_DECIR:
            return self.env._(
                'di cómo se entrega %s: en «Cerrar venta», toca «Retira en la tienda» o «Sucursal de Ferguson», o '
                'cotiza el envío a domicilio (con su zona y su ubicación exacta).', self.name)
        if falta == FALTA_ENVIO:
            return self.env._(
                '%s va a domicilio pero no tiene la zona ni el precio del envío: en «🚚 Envío», «Calcular con su '
                'ubicación» y «Agregar a la cotización» (o cotiza el envío en «Cerrar venta»).', self.name)
        if falta == FALTA_PUNTO:
            return self.env._(
                '%(n)s va a domicilio%(a)s, pero falta la ubicación exacta del cliente: la zona sola no basta para el '
                'chofer. En «🚚 Envío», toca «Pedir ubicación al cliente» o pega el enlace de Google Maps que te '
                'mandó.',
                n=self.name, a=self.env._(' a %s', zona) if zona else '')
        if falta == FALTA_TARIFA:
            return self.env._('%s va por Uno Express y no tiene precio: pónselo en «🚚 ¿Cómo se entrega?».', self.name)
        return ''

    @api.private
    def _dcasa_falta_entrega(self, canal=None):
        """La frase de lo que falta para decir cómo se entrega, o ``''`` si está dicho o la regla no aplica a esta venta
        (su interruptor apagado, tienda web, o sin un método de «Retiro en tienda» para escoger)."""
        self.ensure_one()
        canal = canal or self._dcasa_canal_de_entrega()
        if canal not in CANALES or not self.env['dcasa.za.ajustes'].obtener().envio_obligatorio(canal):
            return ''
        if not self.env['dcasa.za.caso']._za_metodo_retiro():
            return ''
        orden = self.sudo()
        if not orden._has_deliverable_products() and not orden.order_line.filtered(lambda ln: ln._dcasa_es_envio()):
            return ''      # solo servicios: no hay nada que entregar
        como = orden._dcasa_como_se_entrega()
        return orden._dcasa_texto_de_lo_que_falta(como['falta'], como['zona']) if como['falta'] else ''

    def action_confirm(self):
        """Ventas y Juan (con su interruptor encendido): no se confirma sin decir cómo se entrega. La Zona se revisa en
        sus propias puertas (el comprobante a Caja; el enlace de pago solo pregunta si es envío o retiro); la tienda
        web, en su paso de entrega. Lo que ya trae un pago en marcha o hecho nunca se frena (un pago no falla por
        esto).

        Por Uno Express sin precio no se confirma ninguna, sin importar los interruptores: el envío quedaría sin cobrar.
        Solo pasa si ya se pagó en línea."""
        for orden in self:
            if orden._dcasa_uno_express_por_confirmar() and not orden.sudo().transaction_ids.filtered(
                    lambda t: t.state in ('authorized', 'done')):
                raise UserError(self.env._('Antes de confirmar, %s',
                                           orden._dcasa_texto_de_lo_que_falta(FALTA_TARIFA)))
        if not self.env.context.get(CLAVE_SIN_EXIGIR_ENTREGA):
            for orden in self:
                canal = orden._dcasa_canal_de_entrega()
                if canal not in ('ventas', 'juan'):
                    continue
                # Solo se lee el estado del pago (la vendedora no ve las transacciones).
                if orden.sudo().transaction_ids.filtered(lambda t: t.state in ('pending', 'authorized', 'done')):
                    continue
                falta = orden._dcasa_falta_entrega(canal)
                if falta:
                    raise UserError(self.env._('Antes de confirmar, %s', falta))
        return super().action_confirm()
