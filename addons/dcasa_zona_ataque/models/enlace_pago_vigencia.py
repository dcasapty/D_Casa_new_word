"""El enlace de pago vence y no cobra lo agotado (pedido del dueño, 2026-12-22).

Lo que pasó: una clienta cotizó una cama cuando había, la vendedora le sacó el enlace de pago, la última cama se vendió
en tienda a las 4:41 p. m. y la clienta pagó a la medianoche con el enlace todavía abierto. Una cotización no aparta
la mercancía y, al pagar, nadie volvía a mirar las existencias.

Las dos reglas, en un solo lugar:

1. **El enlace vence.** Al sacarlo (la Zona y las vendedoras con «🔗 Enlace de pago», o Ventas con ⚙ › «Generar un
   enlace de pago») la venta guarda hasta cuándo vale: ahora + las horas de Ajustes de la Zona › «Horas que dura el
   enlace de pago» (8 de fábrica, palabras del dueño: «8 horas máximo, y que esto sea ajustable»). La página del pedido
   le muestra al cliente cuánto le queda; pasada la hora ya no deja pagar y le dice que le pida uno nuevo a su
   vendedora. Sacar el enlace otra vez le da otras horas completas. Una venta a la que nunca se le sacó un enlace no
   tiene vencimiento: todo sigue como hoy (la cotización que se manda por correo, la tienda web).
2. **No se cobra lo agotado.** Antes de abrir el pago en línea de una COTIZACIÓN (con enlace o mandada por correo,
   desde el 2027-01-02) se mira, producto por producto, lo
   libre en bodega (existencias − lo apartado para otros pedidos). Si algo ya no alcanza, el pago no se abre: el
   cliente lee qué producto se agotó y que su vendedora le escribe, y a la vendedora (o a Gerencia, si la venta no
   tiene vendedora) le llega el aviso en el momento: Telegram, una nota en la venta y una actividad. Se apaga en
   Ajustes de la Zona › «No cobrar en línea lo que se agotó» (encendido de fábrica: lo pidió el dueño). Una venta ya
   confirmada no se revisa: lo suyo ya está apartado.

Ninguna de las dos toca un pago que ya empezó: solo deciden si se abre uno nuevo.
"""
import logging
from collections import defaultdict
from datetime import timedelta

import pytz

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare

_logger = logging.getLogger(__name__)

HORAS_DE_FABRICA = 8
HORAS_MINIMO = 1
HORAS_MAXIMO = 72
ZONA_PANAMA = pytz.timezone('America/Panama')
# Mientras el cliente reintenta pagar lo agotado, a la vendedora le llega UN aviso en este rato (no uno por clic).
AVISO_AGOTADO_CADA = timedelta(hours=2)
ESTADOS_CON_ENLACE = ('draft', 'sent', 'sale')
COTIZACION = ('draft', 'sent')
SOLO_EL_SISTEMA = 'base.group_system'


def hora_bonita(momento):
    """``2026-12-22 23:15:00`` (UTC, como lo guarda Odoo) → «11:15 p. m.» en Panamá."""
    local = pytz.utc.localize(momento).astimezone(ZONA_PANAMA)
    hora = local.hour % 12 or 12
    return f"{hora}:{local.minute:02d} {'a. m.' if local.hour < 12 else 'p. m.'}"


def dia_y_hora(momento, ahora=None):
    """«hoy a las 6:15 p. m.», «mañana a las 2:00 a. m.» o «el 24/12/2026 a las 9:00 a. m.», en Panamá."""
    ahora = ahora or fields.Datetime.now()
    dia = pytz.utc.localize(momento).astimezone(ZONA_PANAMA).date()
    hoy = pytz.utc.localize(ahora).astimezone(ZONA_PANAMA).date()
    if dia == hoy:
        cuando = 'hoy'
    elif dia == hoy + timedelta(days=1):
        cuando = 'mañana'
    elif dia == hoy - timedelta(days=1):
        cuando = 'ayer'
    else:
        cuando = f'el {dia:%d/%m/%Y}'
    return f'{cuando} a las {hora_bonita(momento)}'


def cuanto_falta(segundos):
    """«7 h 42 min», «25 min» o «menos de 1 min»."""
    minutos = int(max(segundos, 0) // 60)
    if minutos < 1:
        return 'menos de 1 min'
    horas, minutos = divmod(minutos, 60)
    return f'{horas} h {minutos} min' if horas else f'{minutos} min'


class ZaAjustesEnlaceVigencia(models.Model):
    _inherit = 'dcasa.za.ajustes'

    enlace_pago_horas = fields.Integer(
        'Horas que dura el enlace de pago', default=HORAS_DE_FABRICA, tracking=True,
        help='Desde que se saca un enlace de pago, el cliente tiene estas horas para pagar. Después la página le dice '
             'que el enlace venció y que le pida uno nuevo a su vendedora. Sacar el enlace otra vez le da las horas '
             'completas de nuevo. De 1 a 72; de fábrica, 8.')
    enlace_pago_frenar_agotados = fields.Boolean(
        'No cobrar en línea lo que se agotó', default=True, tracking=True,
        help='Encendido: antes de abrir el pago de una cotización con enlace se revisa que quede cada producto en '
             'bodega. Si algo se agotó, no deja pagar, le dice al cliente qué producto fue y le avisa al instante a '
             'su vendedora (o a Gerencia si la venta no tiene vendedora). Una venta ya confirmada no se revisa.')

    @api.private
    def _enlace_vence(self):
        """Hasta cuándo vale un enlace que se saca ahora mismo."""
        return fields.Datetime.now() + timedelta(hours=self.enlace_pago_horas or HORAS_DE_FABRICA)

    @api.constrains('enlace_pago_horas')
    def _check_enlace_pago_horas(self):
        for ajustes in self:
            if not HORAS_MINIMO <= ajustes.enlace_pago_horas <= HORAS_MAXIMO:
                raise ValidationError(self.env._(
                    'El enlace de pago tiene que durar entre %(minimo)s y %(maximo)s horas.',
                    minimo=HORAS_MINIMO, maximo=HORAS_MAXIMO))


class SaleOrderEnlaceVigencia(models.Model):
    _inherit = 'sale.order'

    dcasa_enlace_vence = fields.Datetime(
        'El enlace de pago vence', readonly=True, copy=False,
        help='Hasta cuándo se puede pagar con el último enlace de pago que se sacó de esta venta. Lo pone el sistema '
             'al sacar el enlace (las horas salen de Ajustes de la Zona). Vacío: nunca se sacó un enlace y la venta '
             'no vence por esto.')
    dcasa_enlace_agotado_aviso = fields.Datetime(
        'Último aviso de «se agotó» al pagar', readonly=True, copy=False, groups=SOLO_EL_SISTEMA)

    # ------------------------------------------------------------------
    # 1. El vencimiento
    # ------------------------------------------------------------------

    @api.private
    def _dcasa_marcar_enlace(self, vence=None):
        """Arranca el reloj del enlace: vale desde ahora y por las horas de Ajustes. Con ``vence``, hereda la hora del
        enlace que abrió el cliente (``compra_cliente``): tocar «Pagar» no le da más tiempo. Devuelve hasta cuándo."""
        vence = vence or self.env['dcasa.za.ajustes'].sudo().obtener()._enlace_vence()
        self.sudo().write({'dcasa_enlace_vence': vence})
        return vence

    @api.private
    def _dcasa_enlace_vencido(self):
        """¿Esta venta tiene un enlace de pago y ya pasó su hora? Solo cuenta mientras quede algo por cobrar."""
        self.ensure_one()
        orden = self.sudo()
        return bool(
            orden.dcasa_enlace_vence and orden.state in ESTADOS_CON_ENLACE
            and fields.Datetime.now() >= orden.dcasa_enlace_vence
            and orden.currency_id.compare_amounts(orden.amount_paid, orden.amount_total) < 0)

    @api.private
    def _dcasa_enlace_reloj(self):
        """Lo que pinta la página del pedido: ``None`` (sin enlace) o ``{'vencido', 'vence', 'texto', 'segundos'}``."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.dcasa_enlace_vence or orden.state not in ESTADOS_CON_ENLACE \
                or orden.currency_id.compare_amounts(orden.amount_paid, orden.amount_total) >= 0:
            return None
        ahora = fields.Datetime.now()
        segundos = (orden.dcasa_enlace_vence - ahora).total_seconds()
        return {
            'vencido': segundos <= 0,
            'vence': dia_y_hora(orden.dcasa_enlace_vence, ahora),
            'falta': cuanto_falta(segundos),
            'segundos': max(int(segundos), 0),
        }

    def _has_to_be_paid(self):
        """Override de ``sale``: con el enlace vencido, la página ya no ofrece pagar («Pagar ahora» ni la ventana)."""
        return super()._has_to_be_paid() and not self._dcasa_enlace_vencido()

    # ------------------------------------------------------------------
    # 2. Lo agotado
    # ------------------------------------------------------------------

    @api.private
    def _dcasa_enlace_agotados(self):
        """Los productos de esta COTIZACIÓN que ya no alcanzan en bodega: ``[(producto, pide, libres)]``. Cuenta lo
        libre (existencias − lo apartado para pedidos confirmados), sumando las líneas del mismo producto en su unidad.
        Una venta confirmada no se revisa (lo suyo ya está apartado), ni un producto que no controla inventario."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in COTIZACION:
            return []
        pedido = defaultdict(float)
        for linea in orden.order_line:
            producto = linea.product_id
            if linea.display_type or not producto or not producto.is_storable or linea.product_uom_qty <= 0:
                continue
            unidad = linea.product_uom_id or producto.uom_id
            pedido[producto] += unidad._compute_quantity(linea.product_uom_qty, producto.uom_id)
        faltan = []
        for producto, pide in pedido.items():
            libres = max(producto.with_company(orden.company_id).free_qty, 0.0)
            if float_compare(pide, libres, precision_rounding=producto.uom_id.rounding) > 0:
                faltan.append((producto, pide, libres))
        return faltan

    @api.private
    def _dcasa_enlace_frenar_agotados(self):
        """``True`` si esta venta no se debe cobrar en línea porque algo se agotó (y deja el aviso hecho)."""
        self.ensure_one()
        if not self.env['dcasa.za.ajustes'].obtener().enlace_pago_frenar_agotados:
            return []
        faltan = self._dcasa_enlace_agotados()
        if faltan:
            self._dcasa_enlace_avisar_agotado(faltan)
        return faltan

    @api.private
    def _dcasa_enlace_quien_atiende(self):
        """A quién se le avisa: la vendedora de la venta (si es una persona activa del equipo), si no Gerencia."""
        self.ensure_one()
        vendedora = self.sudo().user_id
        if vendedora and vendedora.active and not vendedora.share:
            return vendedora
        grupo = self.env.ref('dcasa_base.group_gerencia', raise_if_not_found=False)
        if not grupo:
            return self.env['res.users']
        return self.env['res.users'].sudo().search(
            [('all_group_ids', 'in', grupo.ids), ('share', '=', False), ('active', '=', True)]).filtered(
            lambda u: not u._is_superuser() and not u._brian_es_agente())

    @api.private
    def _dcasa_enlace_avisar_agotado(self, faltan):
        """El aviso de «el cliente quiso pagar y se agotó». Va con su PROPIA conexión a la base: el intento de pago
        se deshace (no se abre), pero el aviso tiene que quedar. Uno cada ``AVISO_AGOTADO_CADA`` por venta. Nunca
        falla: si no se puede avisar, queda en el registro del servidor."""
        self.ensure_one()
        orden_id = self.id
        productos = [(producto.display_name, pide, libres) for producto, pide, libres in faltan]
        # Lo pendiente de esta petición, a la base antes de abrir la otra conexión (que solo ve lo escrito).
        self.env.flush_all()
        try:
            with self.env.registry.cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})
                orden = env['sale.order'].browse(orden_id).exists()
                if not orden:
                    return
                orden._dcasa_enlace_escribir_aviso(productos)
        except Exception:   # noqa: BLE001 — el aviso nunca cambia lo que ve el cliente
            _logger.warning('Enlace de pago: no se pudo avisar que %s tiene productos agotados.', self.name,
                            exc_info=True)

    @api.private
    def _dcasa_enlace_escribir_aviso(self, productos):
        """La nota, la tarea y el Telegram de «se agotó», con la conexión que ya tiene esta venta."""
        self.ensure_one()
        orden, env = self.sudo(), self.env
        ahora = fields.Datetime.now()
        if orden.dcasa_enlace_agotado_aviso and ahora - orden.dcasa_enlace_agotado_aviso < AVISO_AGOTADO_CADA:
            return
        orden.dcasa_enlace_agotado_aviso = ahora
        lista = '\n'.join(f'• {nombre}: pide {pide:g}, quedan {libres:g}' for nombre, pide, libres in productos)
        texto = env._(
            '🔴 %(cliente)s quiso pagar %(pedido)s con el enlace, pero se agotó:\n%(lista)s\nNo se le cobró '
            'nada. Escríbele hoy con otra opción.',
            cliente=orden.partner_id.display_name or '-', pedido=orden.name, lista=lista)
        orden.message_post(body=texto, message_type='comment', subtype_xmlid='mail.mt_note')
        personas = orden._dcasa_enlace_quien_atiende()
        if personas:
            orden.activity_schedule(
                'mail.mail_activity_data_todo', user_id=personas[0].id,
                summary=env._('El cliente quiso pagar algo agotado'), note=texto)
            Bot = env['dcasa.za.telegram.enlace']
            _enviados, resto = Bot._avisar(
                personas, texto, Bot._botones_pedido(orden) if Bot._hay_bot() else None, despues=True)
            if resto:
                orden._dcasa_telegram_despues(resto, texto)

    @api.private
    def _dcasa_enlace_mensaje_agotado(self, faltan):
        """Lo que lee el cliente cuando no se abre el pago por algo agotado."""
        nombres = ', '.join(producto.display_name for producto, _pide, _libres in faltan)
        return self.env._(
            'Lo sentimos: %(productos)s se agotó después de que te mandamos esta cotización, así que no podemos '
            'cobrártelo. No se te cobró nada. Tu vendedora ya está avisada y te escribe para ofrecerte otra opción.',
            productos=nombres)

    @api.private
    def _dcasa_enlace_mensaje_vencido(self):
        return self.env._(
            'Este enlace de pago venció (%(cuando)s). Pídele a tu vendedora que te mande uno nuevo. No se te cobró '
            'nada.',
            cuando=dia_y_hora(self.sudo().dcasa_enlace_vence))

    @api.private
    def _dcasa_enlace_puede_abrir_pago(self):
        """La puerta del pago en línea de esta venta: ``None`` si se puede abrir, o el mensaje para el cliente."""
        self.ensure_one()
        if self._dcasa_enlace_vencido():
            return self._dcasa_enlace_mensaje_vencido()
        faltan = self._dcasa_enlace_frenar_agotados()
        if faltan:
            return self._dcasa_enlace_mensaje_agotado(faltan)
        return None


class PaymentLinkWizardVigencia(models.TransientModel):
    """Ventas › una cotización › ⚙ › «Generar un enlace de pago» (el de Odoo): también arranca el reloj, y la ventana
    dice hasta cuándo vale."""
    _inherit = 'payment.link.wizard'

    dcasa_vence_texto = fields.Char('Vigencia del enlace', compute='_compute_dcasa_vence_texto')

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        if valores.get('res_model') == 'sale.order' and valores.get('res_id'):
            orden = self.env['sale.order'].browse(valores['res_id']).exists()
            if orden and orden.state in ESTADOS_CON_ENLACE:
                # Marcar escribe como sistema: antes, que quien lo pide pueda sacar enlaces y ver esta venta.
                self.check_access('create')
                orden.check_access('read')
                orden._dcasa_marcar_enlace()
        return valores

    @api.depends('res_model', 'res_id')
    def _compute_dcasa_vence_texto(self):
        for asistente in self:
            asistente.dcasa_vence_texto = False
            if asistente.res_model != 'sale.order' or not asistente.res_id:
                continue
            orden = self.env['sale.order'].browse(asistente.res_id).exists().sudo()
            if orden.dcasa_enlace_vence:
                asistente.dcasa_vence_texto = self.env._(
                    'Este enlace vale hasta %(cuando)s. Después el cliente ya no puede pagar con él y hay que sacarle '
                    'uno nuevo.', cuando=dia_y_hora(orden.dcasa_enlace_vence))
