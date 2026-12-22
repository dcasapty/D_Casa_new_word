"""Las dos entregas de la tienda web y el flete hasta Ferguson (el dueño, 2026-12-15; docs/ENVIOS.md).

Lo que pasó (2026-12-15, pedido S03468): una compra a San Francisco (Ciudad de Panamá, con tarifa en la tabla) pagó solo
$5 de «flete»: la única opción a domicilio se volvió el flete sin que la clienta pudiera escoger, y ella creyó que había
pagado la entrega a su casa (leyó «aprox. $5 a $15» como el precio del envío). La causa: con la entrega a domicilio,
cualquier dirección SIN precio de la tabla caía en el flete. Eso pasaba con una dirección escrita sin el punto en el
mapa (Odoo no trae las provincias de Panamá, así que la regla «Panamá y Panamá Oeste: marca tu casa» solo veía la
provincia del punto, que una dirección escrita no tiene) y con un punto marcado cuyo lugar más cercano de la tabla (a
3 km) no daba precio (sin revisar, sin medir o «cotizar aparte»), aunque la tarifa estuviera aprobada.

La regla nueva del dueño: el cliente ESCOGE entre dos opciones bien separadas, y el $5 nunca reemplaza la entrega a la
casa:

* **A. «Te lo llevamos a tu casa»** (la «Entrega a domicilio», ``dcasa_por_cotizar``): la tarifa de la tabla desde la
  tienda hasta el punto. Pide el punto confirmado en el mapa (una dirección escrita no basta: ``marcar_casa``), el
  celular y el correo (``sin_contacto``). Sin precio de la tabla para ese punto (lejos, sin revisar…) no se puede pagar
  (``sin_precio``): no sale en la lista y el paso de entrega dice qué hacer (B si se puede, «Retiro en tienda» o
  WhatsApp). Lo que ya calcularon Juan, Andrés o la Zona, o un envío que puso una persona, se respeta como antes.
* **B. «Lo retiras en una sucursal de Ferguson»** (el método ``dcasa_ferguson``): el flete del ajuste
  ``website.dcasa_flete_transporte`` (de fábrica $5.00) para llevarlo de la tienda a Ferguson. Ferguson lo manda de
  sucursal a sucursal y NO lo lleva a la casa: el cliente lo retira allá y le paga a Ferguson su parte al retirar. Con
  la casilla obligatoria (``sin_aceptar``). No sale si el carrito lleva colchones (``colchon``: Ferguson no los lleva
  por el tamaño; Ajustes › Sitio web lo configura), si el flete está en 0 (``sin_flete``) ni a Darién.
* **Darién**: ni A ni B (``darien``). «Retiro en tienda», sin cambios y sin cobro.
* **El servidor lo cierra de verdad** con el mismo motivo en las tres puertas:
  ``delivery.carrier._is_available_for_order`` (la lista del checkout), ``sale.order._check_cart_is_ready_to_be_paid``
  (``/shop/payment/transaction``, Tilopay incluido; y ``/shop/payment`` no enseña las formas de pago) y
  ``payment.transaction.create`` (cualquier pago nuevo de una venta web abierta: el enlace de pago, «Pagar» de Mi
  cuenta). Nunca toca un pago que ya existe.
* **La línea del flete** es la de la entrega de la tienda (``is_delivery``, ``DCASA-ENTREGA``: «flete y envío» para la
  factura, las comisiones y los envíos por pagar) con la marca ``dcasa_flete_web`` (solo la escribe el servidor).
* **La hora** (de Panamá, nunca UTC): antes de las 12 m. sale hoy, lo más probable; después, mañana. Nunca lanza un
  error.
"""
import logging
import re
import unicodedata

import pytz
from markupsafe import Markup, escape
from psycopg2.extras import Json

from odoo import api, fields, models
from odoo.addons.dcasa_base import _nombrar
from odoo.addons.dcasa_envios.models.venta import CAMPOS_DE_LA_PERSONA
from odoo.addons.website_dcasa.models.plazo_entrega import ANCLA_EN_CORREO, PLANTILLA_CONFIRMACION
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

ZONA_PANAMA = 'America/Panama'
HORA_DE_CORTE = 12      # las 12 del mediodía, hora de Panamá (el dueño, 2026-12-14)

# El dueño, 2026-12-14: «el flete hasta la empresa de transporte es $5.00». Gerencia lo cambia en Ajustes › Sitio web.
FLETE_DE_FABRICA = 5.0

# La opción B (el dueño, 2026-12-15): el método de entrega de la tienda web «Lo retiras en una sucursal de Ferguson».
# El nombre NO empieza por «Retiro»: así Bodega no lo toma por un retiro en la tienda (dcasa_barras marca solos los
# «Retiro…») y sale en «Para despachar», porque sí hay que llevarlo a Ferguson.
FERGUSON_NOMBRE = 'Lo retiras en una sucursal de Ferguson'
FERGUSON_LINEA = 'Flete de la tienda a Ferguson (lo retiras en su sucursal)'

# Los textos cortos de la opción B (el dueño: «la gente no lee»; letra grande, 2 o 3 líneas). Cada uno es un ajuste del
# sitio (vacío = no sale). Sin la cifra «aprox. $5 a $15» de lo que cobra Ferguson: la clienta del S03468 la leyó como
# el precio del envío a su casa (2026-12-15).
QUE_DE_FABRICA = 'lo llevamos de la tienda a Ferguson.'
TRANSPORTE_DE_FABRICA = 'Ferguson NO lo lleva a tu casa: lo retiras en su sucursal y le pagas su envío al retirar.'
ANTES_DE_FABRICA = 'Antes de las 12 m.: sale hoy (lo más probable).'
DESPUES_DE_FABRICA = 'Después de las 12 m.: sale mañana (lo más probable).'
RESUMEN_DE_FABRICA = 'Ferguson NO lo lleva a tu casa: lo retiras en su sucursal y le pagas su envío al retirar.'
# La casilla es obligatoria: si el ajuste queda vacío, sale la frase de fábrica (no se puede esconder).
CASILLA_DE_FABRICA = ('Entiendo que Ferguson NO lo lleva a mi casa: lo retiro en su sucursal y le pago a Ferguson su '
                      'envío al retirar.')
# Los textos de fábrica del 2026-12-14 (con «la transportista» y «aprox. $5 a $15»): si siguen tal cual en el sitio, se
# cambian por los nuevos al actualizar (``Website._dcasa_ferguson_preparar``). Lo que Gerencia escribió se respeta.
TEXTOS_VIEJOS = {
    'dcasa_flete_texto_que': ('lo llevamos a Ferguson u otra transportista.', QUE_DE_FABRICA),
    'dcasa_flete_texto_transporte': ('La transportista te cobra aparte el tramo a tu ciudad: aprox. $5 a $15.',
                                     TRANSPORTE_DE_FABRICA),
    'dcasa_flete_texto_casilla': ('Entiendo que la transportista me cobra aparte el envío hasta mi ciudad.',
                                  CASILLA_DE_FABRICA),
    'dcasa_flete_texto_resumen': ('El tramo a tu ciudad lo pagas aparte (aprox. $5–$15).', RESUMEN_DE_FABRICA),
}

# Se pusieron ya las categorías de fábrica que Ferguson no lleva (``Website._dcasa_ferguson_preparar``)?
PARAMETRO_CATEGORIAS_PUESTAS = 'dcasa_ubicacion.ferguson_categorias_puestas'

# Las cifras en dólares (y los rangos «$5 a $15») y la palabra «NO» en mayúsculas van en negrita.
CIFRA = re.compile(r'\$\s?\d+(?:[.,]\d{1,2})?(?:\s*(?:a|–|-|y)\s*\$\s?\d+(?:[.,]\d{1,2})?)?|\bNO\b')

# Darién y la comarca Emberá-Wounaan (dentro de esa zona), por provincia o distrito; sin acentos y en minúscula.
# Guna Yala no: el dueño solo dijo Darién.
PALABRAS_DARIEN = ('darien', 'embera', 'wounaan', 'chepigana', 'pinogana', 'cemaco', 'sambu')

ESTADOS_ABIERTOS = ('draft', 'sent')

# Por qué una opción no sale en la lista del paso de entrega (``_is_available_for_order``).
NO_SALE_DOMICILIO = ('darien', 'sin_precio')
NO_SALE_FERGUSON = ('darien', 'colchon', 'sin_flete')
# Los motivos que frenan el pago (las tres puertas del servidor).
FRENAN_EL_PAGO = ('darien', 'marcar_casa', 'sin_precio', 'colchon', 'sin_flete')

OPCIONES = {
    'domicilio': 'A domicilio',
    'ferguson': 'Retiro en sucursal de Ferguson',
    'retiro': 'Retiro en tienda',
    'uno_express': 'Uno Express',      # models/uno_express.py (2026-12-22)
}

# El bloque de la entrega en el correo de confirmación del pedido (como el del plazo de website_dcasa, con su propia
# marca). Se llama ``_dcasa_flete_texto_compra`` desde el 2026-12-14: el nombre se conserva para no tocar las plantillas
# que ya lo tienen.
BLOQUE_FLETE_EN_CORREO = (
    '<t t-set="dcasa_flete" t-value="object._dcasa_flete_texto_compra()"/>'
    '<t t-if="dcasa_flete"><br/>'
    '<span style="color:#0B1F4D;" t-out="dcasa_flete"/>'
    '<br/></t>\n        ')
MARCA_FLETE_EN_CORREO = '_dcasa_flete_texto_compra'


def con_cifras_en_negrita(texto):
    """``texto`` (escapado) con las cifras en dólares y el «NO» en negrita."""
    return Markup(CIFRA.sub(lambda m: f'<strong>{m.group(0)}</strong>', str(escape(texto or ''))))


def dinero_corto(monto):
    """``$5`` o ``$5.50`` (sin centavos si es entero)."""
    monto = float(monto or 0.0)
    return f'${monto:.0f}' if monto == int(monto) else f'${monto:.2f}'


def _sin_acentos(texto):
    texto = unicodedata.normalize('NFKD', texto or '')
    return ''.join(c for c in texto if not unicodedata.combining(c)).lower()


def es_darien(*textos):
    """¿Alguno de los textos (provincia, distrito, ciudad, zona) nombra Darién o la comarca Emberá-Wounaan?"""
    for texto in textos:
        limpio = _sin_acentos(texto)
        if limpio and any(palabra in limpio for palabra in PALABRAS_DARIEN):
            return True
    return False


def flete_en_correo(env):
    """Agrega al correo «Pedido: confirmación» de Odoo, en todos los idiomas, el bloque de la entrega
    (``_dcasa_flete_texto_compra``), justo antes de los documentos del producto (después del plazo de website_dcasa).
    Solo si la plantilla conserva su ancla y todavía no lo tiene: se puede repetir sin cambiar nada; lo que alguien
    reescribió a mano se respeta. Devuelve la plantilla si la cambió (si no, un registro vacío)."""
    vacia = env['mail.template']
    plantilla = env.ref(PLANTILLA_CONFIRMACION, raise_if_not_found=False)
    if not plantilla:
        return vacia
    plantilla.flush_recordset(['body_html'])
    env.cr.execute('SELECT body_html FROM mail_template WHERE id = %s', [plantilla.id])
    cuerpos = env.cr.fetchone()[0] or {}
    nuevos = {}
    for idioma, cuerpo in cuerpos.items():
        texto = cuerpo or ''
        ancla = ANCLA_EN_CORREO.search(texto)
        if ancla and MARCA_FLETE_EN_CORREO not in texto:
            texto = texto[:ancla.start()] + BLOQUE_FLETE_EN_CORREO + texto[ancla.start():]
        nuevos[idioma] = texto
    if nuevos == cuerpos:
        return vacia
    env.cr.execute('UPDATE mail_template SET body_html = %s WHERE id = %s', [Json(nuevos), plantilla.id])
    plantilla.invalidate_recordset(['body_html'])
    return plantilla


def hora_panama(ahora=None):
    """``ahora`` (UTC sin zona, como lo guarda Odoo; por defecto, este momento) en la hora de Panamá."""
    ahora = ahora or fields.Datetime.now()
    return pytz.utc.localize(ahora).astimezone(pytz.timezone(ZONA_PANAMA))


def _categorias_de_colchones(env):
    """De fábrica, lo que Ferguson no lleva: la categoría «Colchones» de la tienda (website_dcasa)."""
    categoria = env.ref('website_dcasa.public_category_colchones', raise_if_not_found=False)
    return categoria.ids if categoria else []


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _dcasa_flete_en_correo(self):
        """Al instalar o actualizar (data/flete_data.xml): el bloque de la entrega en el correo de confirmación."""
        return flete_en_correo(self.env)

    dcasa_flete_transporte = fields.Float(
        'Flete de la tienda a Ferguson (USD)', digits=(10, 2), default=FLETE_DE_FABRICA,
        help='Lo que paga en la tienda web quien elige «Lo retiras en una sucursal de Ferguson»: llevar su pedido '
             'desde la tienda hasta Ferguson. Ferguson no lo lleva a la casa: el cliente lo retira en su sucursal y le '
             'paga a Ferguson su parte al retirar. En 0 esa opción no sale. Nunca reemplaza la entrega a domicilio.')
    dcasa_flete_texto_que = fields.Char(
        'Ferguson: qué cubre', default=QUE_DE_FABRICA, translate=False,
        help='Va después del monto («$5: …»), en el paso de entrega. Vacío = no sale.')
    dcasa_flete_texto_transporte = fields.Char(
        'Ferguson: no lo lleva a la casa', default=TRANSPORTE_DE_FABRICA,
        help='En el paso de entrega; el «NO» y las cifras salen en negrita. Vacío = no sale. No pongas aquí lo que '
             'cobra Ferguson: se lee como nuestro precio.')
    dcasa_flete_texto_antes = fields.Char(
        'Antes de las 12 m. (las dos entregas)', default=ANTES_DE_FABRICA,
        help='En el paso de entrega, bajo «Te lo llevamos a tu casa» y bajo Ferguson, si es antes de las 12 del '
             'mediodía (hora de Panamá). Vacío = no sale.')
    dcasa_flete_texto_despues = fields.Char(
        'Después de las 12 m. (las dos entregas)', default=DESPUES_DE_FABRICA,
        help='En el paso de entrega, bajo «Te lo llevamos a tu casa» y bajo Ferguson, si ya pasaron las 12 del '
             'mediodía (hora de Panamá): ese día ya no sale, sale al día siguiente. Vacío = no sale.')
    dcasa_flete_texto_casilla = fields.Char(
        'Ferguson: casilla obligatoria', default=CASILLA_DE_FABRICA,
        help='La casilla que el cliente marca antes de pagar. Es obligatoria: vacía, sale la frase de fábrica.')
    dcasa_flete_texto_resumen = fields.Char(
        'Ferguson: pago, confirmación y correo', default=RESUMEN_DE_FABRICA,
        help='Segunda línea del recuadro del pago, la confirmación y el correo (la primera dice la opción y el flete). '
             'Vacío = no sale.')
    dcasa_ferguson_sin_colchon = fields.Boolean(
        'Ferguson no lleva colchones', default=True,
        help='Encendido: si el carrito lleva un colchón o un combo con colchón, la opción de Ferguson no sale '
             '(Ferguson no los lleva por el tamaño).')
    dcasa_ferguson_categ_excluidas_ids = fields.Many2many(
        'product.public.category', 'dcasa_ferguson_categ_excluida_rel', 'website_id', 'categ_id',
        string='Ferguson no lleva estas categorías', default=lambda self: _categorias_de_colchones(self.env),
        help='Si el carrito lleva un producto de estas categorías de la tienda (o de sus subcategorías), la opción de '
             'Ferguson no sale.')

    def _dcasa_flete_monto(self):
        self.ensure_one()
        return max(self.dcasa_flete_transporte or 0.0, 0.0)

    def _dcasa_flete_texto(self, campo):
        """El texto del ajuste ``campo``, limpio (``''`` si está vacío: no sale); la casilla, nunca vacía."""
        self.ensure_one()
        texto = (self[campo] or '').strip()
        if not texto and campo == 'dcasa_flete_texto_casilla':
            return CASILLA_DE_FABRICA
        return texto

    @api.model
    def _dcasa_ferguson_preparar(self):
        """Al instalar o actualizar (data/flete_data.xml): el método «Lo retiras en una sucursal de Ferguson» (solo si
        no existe: lo que Gerencia cambió en él se respeta) y los textos de fábrica nuevos donde siguen los del
        2026-12-14. Se puede repetir sin cambiar nada. Devuelve el método."""
        Parametros = self.env['ir.config_parameter'].sudo()
        # Las categorías que Ferguson no lleva: un Many2many no toma su valor de fábrica en los sitios que ya existían.
        # Se ponen una sola vez; si Gerencia las quita después, se respeta.
        poner_categorias = not Parametros.get_param(PARAMETRO_CATEGORIAS_PUESTAS)
        for sitio in self.sudo().search([]):
            cambios = {campo: nuevo for campo, (viejo, nuevo) in TEXTOS_VIEJOS.items()
                       if (sitio[campo] or '').strip() == viejo}
            if poner_categorias and not sitio.dcasa_ferguson_categ_excluidas_ids:
                cambios['dcasa_ferguson_categ_excluidas_ids'] = [(6, 0, _categorias_de_colchones(self.env))]
            if cambios:
                sitio.write(cambios)
        if poner_categorias:
            Parametros.set_param(PARAMETRO_CATEGORIAS_PUESTAS, '1')
        return self.env['delivery.carrier']._dcasa_ferguson_crear()


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_flete_transporte = fields.Float(related='website_id.dcasa_flete_transporte', readonly=False)
    dcasa_flete_texto_que = fields.Char(related='website_id.dcasa_flete_texto_que', readonly=False)
    dcasa_flete_texto_transporte = fields.Char(related='website_id.dcasa_flete_texto_transporte', readonly=False)
    dcasa_flete_texto_antes = fields.Char(related='website_id.dcasa_flete_texto_antes', readonly=False)
    dcasa_flete_texto_despues = fields.Char(related='website_id.dcasa_flete_texto_despues', readonly=False)
    dcasa_flete_texto_casilla = fields.Char(related='website_id.dcasa_flete_texto_casilla', readonly=False)
    dcasa_flete_texto_resumen = fields.Char(related='website_id.dcasa_flete_texto_resumen', readonly=False)
    dcasa_ferguson_sin_colchon = fields.Boolean(related='website_id.dcasa_ferguson_sin_colchon', readonly=False)
    dcasa_ferguson_categ_excluidas_ids = fields.Many2many(
        related='website_id.dcasa_ferguson_categ_excluidas_ids', readonly=False)


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    dcasa_ferguson = fields.Boolean(
        'Lo retiras en una sucursal de Ferguson',
        help='La opción B de la tienda web: cobra el flete de la tienda a Ferguson (Ajustes › Sitio web) y el cliente '
             'retira su pedido en la sucursal de Ferguson, donde le paga su envío. Ferguson no lo lleva a la casa.')

    @api.model
    def _dcasa_ferguson_crear(self):
        """El método de Ferguson (opción B), creado una sola vez: publicado, de precio fijo (el precio lo pone el ajuste
        del sitio), con el producto de la entrega de la tienda (``DCASA-ENTREGA``) y después de la entrega a
        domicilio. Si ya existe (aunque esté archivado o despublicado), no se toca."""
        Carrier = self.sudo().with_context(active_test=False)
        metodo = Carrier.search([('dcasa_ferguson', '=', True)], limit=1)
        if metodo:
            return metodo
        Producto = self.env['product.product'].sudo().with_context(active_test=False)
        producto = Producto.search([('default_code', '=', 'DCASA-ENTREGA')], limit=1) or Producto.create({
            'name': 'Entrega', 'default_code': 'DCASA-ENTREGA', 'type': 'service', 'list_price': 0,
            'sale_ok': False, 'purchase_ok': False, 'taxes_id': [(5, 0, 0)]})
        domicilio = Carrier.search([('dcasa_por_cotizar', '=', True)], order='sequence desc, id desc', limit=1)
        valores = {'name': FERGUSON_NOMBRE, 'delivery_type': 'fixed', 'fixed_price': 0, 'product_id': producto.id,
                   'dcasa_ferguson': True, 'is_published': True, 'allow_cash_on_delivery': True,
                   'sequence': (domicilio.sequence + 1) if domicilio else 3}
        if 'dcasa_es_retiro' in Carrier._fields:
            valores['dcasa_es_retiro'] = False      # Bodega: «Para despachar» (se lleva a Ferguson)
        metodo = Carrier.create(valores)
        _nombrar(metodo, FERGUSON_NOMBRE)
        return metodo

    def _dcasa_es_domicilio(self):
        # Ferguson no lo lleva a la casa: no lleva la frase del plazo a domicilio (website_dcasa) ni se coordina como
        # una entrega a la casa.
        if self.dcasa_ferguson:
            return False
        return super()._dcasa_es_domicilio()

    def _is_available_for_order(self, order):
        disponible = super()._is_available_for_order(order)
        if disponible and (self.dcasa_por_cotizar or self.dcasa_ferguson):
            try:
                estado = order._dcasa_flete_estado(self)
                if estado in (NO_SALE_FERGUSON if self.dcasa_ferguson else NO_SALE_DOMICILIO):
                    return False
            except Exception:  # noqa: BLE001 - nunca tumba el checkout: sigue como antes
                _logger.warning('Entrega web: no se pudo revisar el método %s.', self.id, exc_info=True)
        return disponible

    def fixed_rate_shipment(self, order):
        resultado = super().fixed_rate_shipment(order)
        if resultado.get('success') and self.dcasa_ferguson:
            # Opción B: el flete de la tienda a Ferguson (el ajuste del sitio de la compra; en el panel, el del sitio).
            sitio = order.sudo().website_id or self.env['website'].sudo().get_current_website()
            resultado = dict(resultado, price=sitio._dcasa_flete_monto() if sitio else 0.0)
        return resultado


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_flete_web = fields.Boolean(
        'Flete de la tienda web', readonly=True, copy=False,
        help='El flete de la tienda a Ferguson que puso la tienda web (opción «Lo retiras en una sucursal de '
             'Ferguson»). Lo pone el sistema; si una persona le cambia el precio, pasa a ser de ella.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self._dcasa_es_el_servidor():
            vals_list = [dict(vals, dcasa_flete_web=False) if vals.get('dcasa_flete_web') else vals
                         for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self._dcasa_es_el_servidor():
            if vals.get('dcasa_flete_web'):
                vals = {campo: valor for campo, valor in vals.items() if campo != 'dcasa_flete_web'}
            # La marca se quita en una escritura APARTE y solo donde está: sumarla a ``vals`` rompía la vigilancia del
            # carrito de dcasa_base, que solo deja pasar sin huella el precio que repone el servidor si ``vals`` trae
            # nada más que precios (``PRECIO_SOLO``).
            con_flete = self.filtered('dcasa_flete_web') if CAMPOS_DE_LA_PERSONA & set(vals) else self.browse()
            if con_flete:
                super(SaleOrderLine, con_flete).write({'dcasa_flete_web': False})
        return super().write(vals)

    def _dcasa_envio_ajeno(self):
        # El flete que puso la tienda no es «de una persona», ni el «por cotizar» en $0 que pone la entrega a domicilio
        # de la tienda web sin precio de la tabla (así Juan y Andrés pueden sumar su envío calculado encima).
        if not super()._dcasa_envio_ajeno() or self.dcasa_flete_web:
            return False
        orden = self.order_id
        return not (orden.website_id and orden.state in ESTADOS_ABIERTOS and self.is_delivery and not self.price_unit
                    and orden.carrier_id.dcasa_por_cotizar)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_flete_aceptado = fields.Datetime(
        'Aceptó lo de Ferguson', readonly=True, copy=False,
        help='Cuándo marcó el cliente, en la tienda web, la casilla «Entiendo que Ferguson NO lo lleva a mi casa…». '
             'Sin marcarla no se puede pagar la opción de Ferguson.')
    dcasa_entrega_opcion = fields.Char(
        'Entrega', compute='_compute_dcasa_entrega_opcion',
        help='Lo que escogió el cliente: a domicilio, retiro en sucursal de Ferguson o retiro en tienda.')

    @api.depends('carrier_id', 'order_line.dcasa_envio_lugar_id')
    def _compute_dcasa_entrega_opcion(self):
        for orden in self:
            orden.dcasa_entrega_opcion = OPCIONES.get(orden._dcasa_entrega_opcion(), False)

    # ------------------------------------------------------------------ qué escogió
    def _dcasa_entrega_opcion(self):
        """``'domicilio'``, ``'ferguson'``, ``'uno_express'``, ``'retiro'`` o ``''`` (sin método ni envío)."""
        self.ensure_one()
        orden = self.sudo()
        carrier = orden.carrier_id
        if carrier.dcasa_ferguson:
            return 'ferguson'
        if carrier.dcasa_uno_express:
            return 'uno_express'
        if carrier.dcasa_por_cotizar:
            return 'domicilio'
        if carrier:
            return 'domicilio' if carrier._dcasa_es_domicilio() else 'retiro'
        return 'domicilio' if any(orden.order_line.mapped('dcasa_envio_lugar_id')) else ''

    def _dcasa_entrega_como(self):
        # Mi cuenta (dcasa_mi_cuenta): la opción en palabras del cliente, no el nombre interno del método.
        texto = OPCIONES.get(self._dcasa_entrega_opcion()) if self.website_id else ''
        return texto or super()._dcasa_entrega_como()

    # ------------------------------------------------------------------ cuándo
    def _dcasa_destino_darien(self):
        """¿La dirección de entrega es de Darién (o de la comarca Emberá-Wounaan)?"""
        self.ensure_one()
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        if not destino:
            return False
        lugar = destino.dcasa_ubic_lugar_id
        if es_darien(destino.dcasa_provincia, destino.dcasa_distrito, destino.city,
                     destino.state_id.name, lugar.prov, lugar.dist):
            return True
        # El lugar del envío que sumó Juan/Andrés/la Zona con la tabla (el que escribió en el chat) también cuenta.
        return any(es_darien(sumado.prov, sumado.dist) for sumado in self.sudo().order_line.dcasa_envio_lugar_id)

    def _dcasa_flete_envio_calculado(self):
        """La línea del envío ya calculado con la tabla que sumó Juan, Andrés o la Zona (``_dcasa_envio_poner``: con su
        lugar y su precio) mientras valgan las reglas con que se sumó (``_dcasa_envio_sumado_vale``),
        o vacía. Ese envío YA se calcula: la tienda lo respeta (el dueño, 2026-12-14). Nunca lanza un error."""
        self.ensure_one()
        orden = self.sudo()
        vacia = orden.env['sale.order.line']
        try:
            lineas = orden.order_line.filtered(lambda ln: ln.dcasa_envio_lugar_id and not ln.display_type)
            if len(lineas) != 1 or not lineas._dcasa_envio_a_domicilio_del_sistema():
                return vacia
            # El envío que puso el punto de la dirección (``_dcasa_marcar_envio_por_ubicacion``) tiene el lugar de ese
            # punto: ese lo manda el punto, no es el que se sumó en el chat.
            destino = (orden.partner_shipping_id or orden.partner_id).sudo()
            if destino.dcasa_ubic_lugar_id and destino.dcasa_ubic_lugar_id == lineas.dcasa_envio_lugar_id:
                return vacia
            if not orden._dcasa_envio_sumado_en_el_carrito() or not orden._dcasa_envio_sumado_vale():
                return vacia
            return lineas
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo revisar el envío calculado del pedido %s.', orden.id,
                            exc_info=True)
            return vacia

    def _dcasa_flete_conservar_envio(self, carrier):
        """¿Al volver a poner la entrega a domicilio ``carrier`` (el checkout, ``/shop/payment``) se deja el envío
        calculado que ya tiene? Solo en el carrito, con la misma entrega, sin un punto con precio (ese manda) y fuera
        de Darién."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ESTADOS_ABIERTOS or orden.locked or not orden.website_id:
            return False
        if not carrier or not carrier.dcasa_por_cotizar or orden.carrier_id != carrier:
            return False
        if orden._dcasa_envio_por_ubicacion() or orden._dcasa_destino_darien():
            return False
        return bool(orden._dcasa_flete_envio_calculado())

    def _dcasa_flete_estado(self, carrier=None, ignorar=None):
        """Qué pasa con la entrega ``carrier`` (por defecto, la del pedido) en esta compra web:

        * ``''``: nada que frenar (no es de la tienda web, no hay qué entregar, «Retiro en tienda», la tabla da precio
          para su punto, Juan/Andrés/la Zona ya calcularon el envío o una persona puso uno con precio);
        * A domicilio: ``'marcar_casa'`` (sin el punto confirmado en el mapa) o ``'sin_precio'`` (punto sin precio de
          la tabla: no se puede pagar a domicilio; nunca se cambia por el flete);
        * Ferguson: ``'flete'`` (se cobra el flete del ajuste), ``'colchon'`` (el carrito lleva lo que Ferguson no
          lleva) o ``'sin_flete'`` (el flete en 0);
        * ``'darien'``: no se envía a Darién (ni a domicilio ni por Ferguson).

        ``ignorar``: la línea de la entrega que Odoo acaba de poner y todavía no se marcó."""
        self.ensure_one()
        orden = self.sudo()
        carrier = carrier if carrier is not None else orden.carrier_id
        if not orden.website_id or not carrier or not (carrier.dcasa_por_cotizar or carrier.dcasa_ferguson):
            return ''
        if not orden._has_deliverable_products():
            return ''
        if orden._dcasa_destino_darien():
            return 'darien'
        if carrier.dcasa_ferguson:
            if orden._dcasa_ferguson_no_lleva():
                return 'colchon'
            return 'flete' if orden._dcasa_flete_monto() > 0 else 'sin_flete'
        lineas = orden.order_line - ignorar if ignorar else orden.order_line
        if orden._dcasa_envio_por_ubicacion():
            return ''
        # El envío que Juan/Andrés/la Zona ya calcularon con la tabla.
        if orden._dcasa_flete_envio_calculado() - (ignorar or orden.env['sale.order.line']):
            return ''
        if any(linea._dcasa_envio_ajeno() and linea.price_unit > 0 for linea in lineas):
            return ''
        if orden._dcasa_debe_marcar_casa():
            return 'marcar_casa'
        return 'sin_precio'

    def _dcasa_debe_marcar_casa(self):
        """¿La dirección de entrega todavía no tiene la casa marcada y confirmada en el mapa? A domicilio se exige
        (el dueño, 2026-12-15: «la dirección escrita no basta»), en cualquier provincia."""
        self.ensure_one()
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        return not (destino and destino.dcasa_ubic_confirmada and destino._dcasa_ubic_punto())

    def _dcasa_ferguson_no_lleva(self):
        """¿El carrito lleva algo que Ferguson no lleva? Con el ajuste encendido, un colchón o un combo con colchón
        (``_dcasa_lleva_colchon``: también las piezas de un combo de Odoo); y cualquier producto de las categorías de la
        tienda que dice Ajustes › Sitio web (o de sus subcategorías)."""
        self.ensure_one()
        orden = self.sudo()
        sitio = orden.website_id
        if not sitio:
            return False
        lineas = orden.order_line.filtered(lambda ln: not ln.display_type and not ln.is_delivery and ln.product_id)
        if sitio.dcasa_ferguson_sin_colchon and any(linea._dcasa_lleva_colchon() for linea in lineas):
            return True
        excluidas = sitio.dcasa_ferguson_categ_excluidas_ids
        if not excluidas:
            return False
        ids = {str(categoria.id) for categoria in excluidas}
        for categoria in lineas.product_id.product_tmpl_id.public_categ_ids:
            if ids & set((categoria.parent_path or '').strip('/').split('/')):
                return True
        return False

    def _dcasa_flete_monto(self):
        self.ensure_one()
        return self.sudo().website_id._dcasa_flete_monto() if self.website_id else 0.0

    def _dcasa_flete_linea(self):
        """La línea del flete que puso la tienda (o vacía)."""
        self.ensure_one()
        return self.order_line.filtered('dcasa_flete_web')[-1:]

    def _dcasa_falta_contacto(self):
        """¿Falta el celular o el correo de quien compra? (A domicilio y Ferguson los piden: el chofer y Ferguson
        llaman, y ahí le llega su comprobante.)"""
        self.ensure_one()
        orden = self.sudo()
        comprador = orden.partner_id
        destino = orden.partner_shipping_id or comprador
        return not ((destino.phone or comprador.phone) and (comprador.email or destino.email))

    def _dcasa_flete_bloqueo(self):
        """Por qué NO se puede abrir un pago de esta compra web, o ``''``: los motivos de ``_dcasa_flete_estado`` que
        frenan (``darien``, ``marcar_casa``, ``sin_precio``, ``colchon``, ``sin_flete``), ``sin_contacto`` (sin
        celular o correo), ``falta_flete`` (Ferguson sin la línea del flete: un carrito o un enlace de pago de antes) o
        ``sin_aceptar`` (la casilla de Ferguson). Solo cotizaciones abiertas: una venta confirmada no se toca."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ESTADOS_ABIERTOS:
            return ''
        estado = orden._dcasa_flete_estado()
        if estado in FRENAN_EL_PAGO:
            return estado
        carrier = orden.carrier_id
        if not orden.website_id or not (carrier.dcasa_por_cotizar or carrier.dcasa_ferguson) \
                or not orden._has_deliverable_products():
            return ''
        if orden._dcasa_falta_contacto():
            return 'sin_contacto'
        if estado == 'flete':
            envio = orden.order_line.filtered(
                lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id and not ln.display_type)
            if orden.currency_id.compare_amounts(sum(envio.mapped('price_unit')), 0) <= 0:
                return 'falta_flete'
            if not orden.dcasa_flete_aceptado:
                return 'sin_aceptar'        # la casilla obligatoria del paso de entrega
        return ''

    def _dcasa_url_editar_casa(self):
        """«Marcar mi casa en el mapa» / «Corregir mi casa» del paso de entrega: el formulario de la dirección de
        entrega de esta compra, o ``''`` (una visita que todavía no dio su dirección)."""
        self.ensure_one()
        orden = self.sudo()
        destino = orden.partner_shipping_id
        if not destino or destino == orden.website_id.user_id.partner_id:
            return ''
        return f'/shop/address?partner_id={destino.id}&address_type=delivery'

    def _dcasa_ferguson_metodo(self):
        """El método de Ferguson publicado (o vacío)."""
        return self.env['delivery.carrier'].sudo().search(
            [('dcasa_ferguson', '=', True), ('is_published', '=', True)], order='sequence, id', limit=1)

    def _dcasa_ferguson_disponible(self):
        """¿Esta compra puede escoger «Lo retiras en una sucursal de Ferguson»? Nunca lanza un error."""
        try:
            self.ensure_one()
            metodo = self._dcasa_ferguson_metodo()
            return bool(metodo) and metodo._is_available_for_order(self)
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo revisar Ferguson.', exc_info=True)
            return False

    def _dcasa_flete_bloqueo_de_la_tienda(self):
        """Para el aviso del paso de entrega: ``darien`` o ``sin_precio`` si «Te lo llevamos a tu casa» no se puede
        escoger en esta compra (y por eso no sale en la lista); si no, ``''``. Nunca lanza un error."""
        try:
            self.ensure_one()
            if self.state not in ESTADOS_ABIERTOS:
                return ''
            domicilio = self.env['delivery.carrier'].sudo().search(
                [('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], order='sequence, id', limit=1)
            estado = self._dcasa_flete_estado(domicilio) if domicilio else ''
            return estado if estado in NO_SALE_DOMICILIO else ''
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo revisar el aviso de la entrega.', exc_info=True)
            return ''

    def _dcasa_flete_mensaje(self, motivo):
        """Lo que lee el cliente cuando no se puede pagar (en palabras sencillas, con salida)."""
        if motivo == 'darien':
            return self.env._('Por ahora no hacemos entregas a Darién. Puedes elegir «Retiro en tienda» (La '
                              'Chorrera) o escribirnos por WhatsApp.')
        if motivo == 'sin_precio':
            if self._dcasa_ferguson_disponible():
                return self.env._('No llegamos a domicilio hasta tu casa. Elige «%s», «Retiro en tienda» (La '
                                  'Chorrera) o escríbenos por WhatsApp.', FERGUSON_NOMBRE)
            return self.env._('No llegamos a domicilio hasta tu casa. Elige «Retiro en tienda» (La Chorrera) o '
                              'escríbenos por WhatsApp.')
        if motivo == 'marcar_casa':
            return self.env._('Para llevártelo a tu casa, marca tu casa en el mapa y toca «Sí, aceptar». También '
                              'puedes elegir otra opción de entrega.')
        if motivo == 'colchon':
            return self.env._('Ferguson no lleva colchones. Elige «Te lo llevamos a tu casa», «Retiro en tienda» o '
                              'escríbenos por WhatsApp.')
        if motivo == 'sin_contacto':
            return self.env._('Para la entrega necesitamos tu celular y tu correo. Vuelve a tu dirección y '
                              'escríbelos.')
        if motivo == 'sin_aceptar':
            casilla = self.sudo().website_id._dcasa_flete_texto('dcasa_flete_texto_casilla') if self.website_id \
                else CASILLA_DE_FABRICA
            return self.env._('Para «%(opcion)s», vuelve al paso de entrega y marca la casilla «%(casilla)s», o '
                              'elige otra opción.', opcion=FERGUSON_NOMBRE, casilla=casilla)
        if motivo == 'falta_flete':
            return self.env._('A tu pedido le falta el flete hasta Ferguson. Vuelve al paso de entrega para que se '
                              'sume, elige «Retiro en tienda» o escríbenos por WhatsApp.')
        return self.env._('Por ahora no podemos mandarlo a Ferguson. Elige «Retiro en tienda» (La Chorrera) o '
                          'escríbenos por WhatsApp y te ayudamos.')

    def _dcasa_flete_exigir(self):
        """Levanta un error con el mensaje para el cliente si no se puede pagar (ver ``_dcasa_flete_bloqueo``)."""
        for orden in self:
            motivo = orden._dcasa_flete_bloqueo()
            if motivo:
                raise ValidationError(orden._dcasa_flete_mensaje(motivo))

    def _check_cart_is_ready_to_be_paid(self):
        resultado = super()._check_cart_is_ready_to_be_paid()
        self._dcasa_flete_exigir()
        return resultado

    def _get_preferred_delivery_method(self, available_delivery_methods):
        # Ferguson se escoge, nunca llega solo (2026-12-15: el S03468 pagó $5 sin escoger). Si Odoo cambia el método
        # porque el de antes ya no sale, prefiere cualquier otro (el primero es «Retiro en tienda»).
        metodo = super()._get_preferred_delivery_method(available_delivery_methods)
        if metodo and metodo.dcasa_ferguson and self.carrier_id != metodo:
            otros = (available_delivery_methods or metodo.browse()).filtered(lambda m: not m.dcasa_ferguson)
            if otros:
                return otros[0]
        return metodo

    def _dcasa_flete_marcar(self):
        """La línea de la entrega que acaba de poner Odoo con el precio del flete queda como el flete de Ferguson (con
        su nombre y su marca). Solo en el carrito y si de verdad le toca el flete."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.carrier_id.dcasa_ferguson:
            return
        linea = orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)[-1:]
        if not linea or linea.dcasa_envio_lugar_id or orden._dcasa_flete_estado(ignorar=linea) != 'flete':
            return
        if orden.currency_id.compare_amounts(linea.price_unit, orden._dcasa_flete_monto()):
            return
        nombre = self.env._('Flete de la tienda a Ferguson (lo retiras en su sucursal)')
        if linea.dcasa_flete_web and linea.name == nombre:
            return
        linea.write({'name': nombre, 'dcasa_flete_web': True})

    # ------------------------------------------------------------------ textos
    def _dcasa_flete_cobra(self, carrier=None):
        """¿Esta compra web va (o iría, con ``carrier``) por Ferguson con el flete? Para los textos."""
        self.ensure_one()
        carrier = carrier if carrier is not None else self.carrier_id
        if not carrier.dcasa_ferguson:
            return False
        if self._dcasa_flete_linea():
            return True
        return self._dcasa_flete_estado(carrier) == 'flete'

    def _dcasa_flete_despacho_texto(self, ahora=None, carrier=None):
        """La línea de cuándo sale hacia Ferguson (hora de Panamá): solo en el carrito, solo la que aplica ahora
        («Antes de las 12 m.: sale hoy…» / «Después de las 12 m.: sale mañana…», ajustes del sitio), o ``''``.
        Nunca lanza un error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden.website_id or orden.state not in ESTADOS_ABIERTOS or not orden._dcasa_flete_cobra(carrier):
                return ''
            antes = hora_panama(ahora).hour < HORA_DE_CORTE
            campo = 'dcasa_flete_texto_antes' if antes else 'dcasa_flete_texto_despues'
            return orden.website_id._dcasa_flete_texto(campo)
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('Entrega web: no se pudo armar el texto de despacho.', exc_info=True)
            return ''

    def _dcasa_domicilio_despacho_texto(self, ahora=None, carrier=None):
        """La misma línea de la hora de corte (12 m., hora de Panamá) bajo «Te lo llevamos a tu casa» (el dueño: «si
        compra después de las 12 m., no sale hacia la ciudad ese día, sale al día siguiente»), en lugar de la frase
        general del plazo. Solo en el carrito web y con la entrega a domicilio (``carrier`` o la elegida), o ``''``.
        Nunca lanza un error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            carrier = carrier if carrier is not None else orden.carrier_id
            if not orden.website_id or orden.state not in ESTADOS_ABIERTOS or not carrier.dcasa_por_cotizar:
                return ''
            antes = hora_panama(ahora).hour < HORA_DE_CORTE
            campo = 'dcasa_flete_texto_antes' if antes else 'dcasa_flete_texto_despues'
            return orden.website_id._dcasa_flete_texto(campo)
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('Entrega web: no se pudo armar el texto de despacho a domicilio.', exc_info=True)
            return ''

    def _dcasa_flete_textos(self, ahora=None, carrier=None):
        """Las líneas cortas bajo «Lo retiras en una sucursal de Ferguson» en el paso de entrega (``carrier``: cada
        opción de la lista aunque no esté elegida), o ``{}``: ``{'monto', 'que', 'transporte', 'despacho', 'casilla'}``
        (``que`` y ``transporte`` con las cifras y el «NO» en negrita; vacías si su ajuste está vacío). Nunca lanza un
        error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden.website_id or not orden._dcasa_flete_cobra(carrier):
                return {}
            sitio = orden.website_id
            monto = orden._dcasa_flete_monto()
            que = sitio._dcasa_flete_texto('dcasa_flete_texto_que')
            return {
                'monto': monto,
                'que': con_cifras_en_negrita(f'{dinero_corto(monto)}: {que}') if que else '',
                'transporte': con_cifras_en_negrita(sitio._dcasa_flete_texto('dcasa_flete_texto_transporte')),
                'despacho': orden._dcasa_flete_despacho_texto(ahora, carrier),
                'casilla': sitio._dcasa_flete_texto('dcasa_flete_texto_casilla'),
            }
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudieron armar los textos del checkout.', exc_info=True)
            return {}

    def _dcasa_flete_texto_compra(self, con_titulo=True):
        """El recuadro del pago, la confirmación y el correo de confirmación con la opción escogida, o ``''``:

        * Ferguson: «Entrega: Retiro en sucursal de Ferguson. Flete $5: lo llevamos de la tienda a Ferguson.» y el
          ajuste del resumen («Ferguson NO lo lleva a tu casa…»);
        * a domicilio: «Entrega: A domicilio (te lo llevamos a tu casa).».

        Con «Retiro en tienda» o fuera de la tienda web, nada. ``con_titulo=False`` (el pago y la confirmación, donde la
        opción va de título): sin la línea «Entrega: …». Nunca lanza un error (sale en el correo)."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden.website_id or not orden._has_deliverable_products():
                return ''
            opcion = orden._dcasa_entrega_opcion()
            if opcion == 'ferguson':
                linea = orden._dcasa_flete_linea()
                monto = linea.price_total if linea else orden._dcasa_flete_monto()
                lineas = [self.env._('Entrega: %s.', OPCIONES['ferguson']),
                          self.env._('Flete %s: lo llevamos de la tienda a Ferguson.', dinero_corto(monto))]
                resumen = orden.website_id._dcasa_flete_texto('dcasa_flete_texto_resumen')
                if resumen:
                    lineas.append(resumen)
            elif opcion == 'domicilio':
                lineas = [self.env._('Entrega: %s (te lo llevamos a tu casa).', OPCIONES['domicilio'])]
            else:
                return ''
            if not con_titulo:
                lineas = lineas[1:] or [self.env._('Te lo llevamos a tu casa.')]
            return Markup('<br/>').join(con_cifras_en_negrita(linea) for linea in lineas)
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo armar el texto de la compra.', exc_info=True)
            return ''

    def _dcasa_flete_titulo_compra(self):
        """El título del recuadro del pago y la confirmación: la opción escogida («A domicilio», «Retiro en sucursal
        de Ferguson») o ``''``."""
        try:
            self.ensure_one()
            opcion = self._dcasa_entrega_opcion() if self.website_id else ''
            return OPCIONES[opcion] if opcion in ('domicilio', 'ferguson') else ''
        except Exception:  # noqa: BLE001
            return ''

    # ------------------------------------------------------------------ la casilla, el comprobante y WhatsApp
    def _dcasa_flete_aceptar(self, aceptado):
        """El cliente marca (o desmarca) la casilla de Ferguson en el paso de entrega: se guarda con fecha y hora. Solo
        en el carrito."""
        for orden in self.sudo():
            if orden.state in ESTADOS_ABIERTOS and not orden.locked:
                orden.dcasa_flete_aceptado = fields.Datetime.now() if aceptado else False

    def _dcasa_datos(self, proforma=False):
        # El comprobante (el PDF del pedido, dcasa_invoice): la opción de entrega de la compra web y, ya pagada, cuánto
        # se pagó en línea y, con flete, que va pagado dentro de ese total. Solo datos más en su columna.
        datos = super()._dcasa_datos(proforma)
        try:
            if self.website_id and self._has_deliverable_products():
                opcion = OPCIONES.get(self._dcasa_entrega_opcion())
                if opcion:
                    datos.append((self.env._('Entrega'), opcion))
            if not proforma and self._dcasa_pagada_en_la_web():
                pagos = self.sudo().transaction_ids.filtered(lambda tx: tx.state == 'done' and tx.operation != 'refund')
                texto = dinero_corto(sum(pagos.mapped('amount')))
                flete_linea = self._dcasa_flete_linea()
                if flete_linea:
                    texto += self.env._(' (incluye el flete de %s)', dinero_corto(flete_linea.price_total))
                datos.append((self.env._('Pagado'), texto))
        except Exception:  # noqa: BLE001 - el PDF sale igual sin este dato
            _logger.warning('Entrega web: no se pudo poner la entrega o el pago en el comprobante.', exc_info=True)
        return datos

    def _dcasa_coordinar_con_transportista(self):
        # «Coordinar mi entrega por WhatsApp» (website_dcasa): con Ferguson, el mensaje lo dice.
        return super()._dcasa_coordinar_con_transportista() or self._dcasa_entrega_opcion() == 'ferguson'


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        transacciones = super().create(vals_list)
        # Cualquier pago nuevo de una venta web abierta (el checkout, Tilopay, el enlace de pago, «Pagar» de Mi cuenta):
        # si la entrega escogida no se puede pagar (ver ``_dcasa_flete_bloqueo``), no se abre. Un pago que ya existía
        # no se toca.
        for transaccion in transacciones:
            if transaccion.operation in ('refund', 'validation'):
                continue
            transaccion.sale_order_ids.sudo()._dcasa_flete_exigir()
        return transacciones
