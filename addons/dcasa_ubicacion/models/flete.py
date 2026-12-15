"""El flete hasta la empresa de transporte en la compra web (decisión del dueño, 2026-12-14; docs/ENVIOS.md).

Lo que pasó: una compra web de un cliente lejos (fuera de las zonas que la tabla calcula) se pagó por Tilopay con la
«Entrega a domicilio» en $0 «por cotizar». La regla del dueño, textual: «Todo pago web que no sea parte de lo que se
calcula debe sumarse un flete. El flete no es lo mismo que el envío: es el envío de la tienda a Ferguson o a la empresa
de transporte escogida.» «Nadie puede comprar en Chitré si no paga el flete. Salvo que la persona diga que va a retirar
en la tienda: ahí no se le cobra.» Y: «NO se envía a Darién».

* **Cuándo se cobra el flete** (``sale.order._dcasa_flete_estado``): compra de la tienda web, con algo que entregar, con
  la «Entrega a domicilio» (``dcasa_por_cotizar``) y SIN precio de la tabla para su punto (sin punto confirmado, lugar
  «cotizar aparte», sin revisar, tarifa en revisión). Con precio de la tabla, todo igual que antes. Con «Retiro en
  tienda», nada. Si una persona ya puso un envío o flete con precio, se respeta (no se suma otro).
* **Cuánto**: el ajuste del sitio «Flete hasta la empresa de transporte (USD)» (``website.dcasa_flete_transporte``,
  Ajustes › Sitio web). De fábrica **$5.00** (el dueño, 2026-12-14). **En 0 no se puede pagar** una entrega a domicilio
  sin precio: la opción no sale en el checkout (solo «Retiro en tienda» o escribirnos) y el servidor lo bloquea.
* **La línea** es la misma de la entrega de la tienda (``is_delivery``, el producto ``DCASA-ENTREGA``), con el nombre
  «Flete hasta la empresa de transporte (Ferguson u otra)» y la marca ``dcasa_flete_web``. Ese producto ya es «flete y
  envío» para la factura (``dcasa_invoice.lineas.productos_de_flete``), las comisiones (envío, no venta;
  ``dcasa_invoice.envio_comision``, ``dcasa_comision_web``) y los envíos por pagar (``dcasa_envios.por_pagar``): no hace
  falta otro producto. La marca solo la escribe el servidor y se pierde si una persona cambia el precio (como las del
  envío del sistema): así el flete se cambia solo por el envío de la tabla cuando el cliente marca su punto, y al revés.
* **Darién**: si la dirección de entrega es de Darién (provincia, distrito o lugar de la tabla, también la comarca
  Emberá-Wounaan), la «Entrega a domicilio» no sale y el servidor no deja pagarla.
* **El servidor lo cierra de verdad**: ``_check_cart_is_ready_to_be_paid`` (``/shop/payment/transaction``, Tilopay
  incluido), la página ``/shop/payment`` (``controllers/checkout.py``) y la creación de CUALQUIER transacción de pago de
  una venta web en borrador o enviada (``payment.transaction.create``: el enlace de pago, «Pagar» de Mi cuenta, el
  portal). Nunca toca un pago que ya existe: solo impide abrir uno nuevo.
* **El texto de despacho** (hora de Panamá, nunca UTC): «antes de las 12 del mediodía, lo más probable es que salga hoy
  mismo hacia la empresa de transporte; después, mañana». En el checkout y el pago, en condicional (todavía no compró);
  en la confirmación y el correo de confirmación (su bloque, ``flete_en_correo``), con la hora de la compra. No se
  mezcla con el plazo de website_dcasa (su ajuste vacío sigue sin decir nada). Nunca lanza un error.
"""
import logging
import re
import unicodedata

import pytz
from markupsafe import Markup, escape
from psycopg2.extras import Json

from odoo import api, fields, models
from odoo.addons.dcasa_envios.models.venta import CAMPOS_DE_LA_PERSONA
from odoo.addons.website_dcasa.models.plazo_entrega import ANCLA_EN_CORREO, PLANTILLA_CONFIRMACION
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

ZONA_PANAMA = 'America/Panama'
HORA_DE_CORTE = 12      # las 12 del mediodía, hora de Panamá (el dueño, 2026-12-14)

# El dueño, 2026-12-14: «el flete hasta la empresa de transporte es $5.00». Gerencia lo cambia en Ajustes › Sitio web.
FLETE_DE_FABRICA = 5.0
# Los textos cortos del flete (el dueño, 2026-12-14: «demasiado texto y la gente no lee»; corto y asertivo). Cada uno es
# un ajuste del sitio (vacío = no sale). Lo que cobra la transportista «suele estar entre $5 y $15 aproximadamente»; no
# hay certeza de que se cobre al recibir: se dice «aparte».
QUE_DE_FABRICA = 'lo llevamos a Ferguson u otra transportista.'
TRANSPORTE_DE_FABRICA = 'La transportista te cobra aparte el tramo a tu ciudad: aprox. $5 a $15.'
ANTES_DE_FABRICA = 'Antes de las 12 m.: sale hoy (lo más probable).'
DESPUES_DE_FABRICA = 'Después de las 12 m.: sale mañana (lo más probable).'
RESUMEN_DE_FABRICA = 'El tramo a tu ciudad lo pagas aparte (aprox. $5–$15).'
# La casilla es obligatoria: si el ajuste queda vacío, sale la frase de fábrica (no se puede esconder).
CASILLA_DE_FABRICA = 'Entiendo que la transportista me cobra aparte el envío hasta mi ciudad.'

# Las cifras en dólares (y los rangos «$5 a $15», «$5–$15») van en negrita.
CIFRA = re.compile(r'\$\s?\d+(?:[.,]\d{1,2})?(?:\s*(?:a|–|-|y)\s*\$\s?\d+(?:[.,]\d{1,2})?)?')

# Darién y la comarca Emberá-Wounaan (dentro de esa zona), por provincia o distrito; sin acentos y en minúscula.
# Guna Yala no: el dueño solo dijo Darién.
PALABRAS_DARIEN = ('darien', 'embera', 'wounaan', 'chepigana', 'pinogana', 'cemaco', 'sambu')

ESTADOS_ABIERTOS = ('draft', 'sent')

# El bloque del flete en el correo de confirmación del pedido (como el del plazo de website_dcasa, con su propia marca).
BLOQUE_FLETE_EN_CORREO = (
    '<t t-set="dcasa_flete" t-value="object._dcasa_flete_texto_compra()"/>'
    '<t t-if="dcasa_flete"><br/>'
    '<span style="color:#0B1F4D;" t-out="dcasa_flete"/>'
    '<br/></t>\n        ')
MARCA_FLETE_EN_CORREO = '_dcasa_flete_texto_compra'


def con_cifras_en_negrita(texto):
    """``texto`` (escapado) con las cifras en dólares en negrita."""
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


# Las provincias donde la tabla de envíos calcula el precio con la casa marcada en el mapa (el dueño, 2026-12-14: «que
# marquen la casa en el mapa antes de pagar»): ahí, sin punto, no se cobra flete; se pide marcar la casa.
PROVINCIAS_CON_TABLA = ('panama', 'panama oeste')


def es_provincia_con_tabla(texto):
    """¿``texto`` (el nombre de la provincia) es Panamá o Panamá Oeste?"""
    return ' '.join(_sin_acentos(texto).split()) in PROVINCIAS_CON_TABLA


def flete_en_correo(env):
    """Agrega al correo «Pedido: confirmación» de Odoo, en todos los idiomas, el bloque del flete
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


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _dcasa_flete_en_correo(self):
        """Al instalar o actualizar (data/flete_data.xml): el bloque del flete en el correo de confirmación."""
        return flete_en_correo(self.env)

    dcasa_flete_transporte = fields.Float(
        'Flete hasta la empresa de transporte (USD)', digits=(10, 2), default=FLETE_DE_FABRICA,
        help='Lo que paga en la tienda web quien pide entrega a domicilio a un lugar que la tabla de envíos no '
             'calcula (lejos, sin punto en el mapa o «cotizar aparte»): llevar su pedido desde la tienda hasta '
             'Ferguson u otra empresa de transporte. En 0 no se puede pagar esa entrega: solo «Retiro en tienda» o '
             'escribirnos. Con «Retiro en tienda» nunca se cobra.')
    dcasa_flete_texto_que = fields.Char(
        'Flete: qué cubre', default=QUE_DE_FABRICA, translate=False,
        help='Va después del monto («$5: …»), en el paso de entrega. Vacío = no sale.')
    dcasa_flete_texto_transporte = fields.Char(
        'Flete: lo que cobra la transportista', default=TRANSPORTE_DE_FABRICA,
        help='En el paso de entrega; las cifras salen en negrita. Vacío = no sale.')
    dcasa_flete_texto_antes = fields.Char(
        'Flete: antes de las 12 m.', default=ANTES_DE_FABRICA,
        help='En el paso de entrega si es antes de las 12 del mediodía (hora de Panamá). Vacío = no sale.')
    dcasa_flete_texto_despues = fields.Char(
        'Flete: después de las 12 m.', default=DESPUES_DE_FABRICA,
        help='En el paso de entrega si ya pasaron las 12 del mediodía (hora de Panamá). Vacío = no sale.')
    dcasa_flete_texto_casilla = fields.Char(
        'Flete: casilla obligatoria', default=CASILLA_DE_FABRICA,
        help='La casilla que el cliente marca antes de pagar. Es obligatoria: vacía, sale la frase de fábrica.')
    dcasa_flete_texto_resumen = fields.Char(
        'Flete: pago, confirmación y correo', default=RESUMEN_DE_FABRICA,
        help='Segunda línea del recuadro del pago, la confirmación y el correo (la primera es «Flete $5 hasta la '
             'transportista.»). Vacío = no sale.')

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


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_flete_transporte = fields.Float(related='website_id.dcasa_flete_transporte', readonly=False)
    dcasa_flete_texto_que = fields.Char(related='website_id.dcasa_flete_texto_que', readonly=False)
    dcasa_flete_texto_transporte = fields.Char(related='website_id.dcasa_flete_texto_transporte', readonly=False)
    dcasa_flete_texto_antes = fields.Char(related='website_id.dcasa_flete_texto_antes', readonly=False)
    dcasa_flete_texto_despues = fields.Char(related='website_id.dcasa_flete_texto_despues', readonly=False)
    dcasa_flete_texto_casilla = fields.Char(related='website_id.dcasa_flete_texto_casilla', readonly=False)
    dcasa_flete_texto_resumen = fields.Char(related='website_id.dcasa_flete_texto_resumen', readonly=False)


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    def _is_available_for_order(self, order):
        disponible = super()._is_available_for_order(order)
        if disponible and self.dcasa_por_cotizar:
            try:
                if order._dcasa_flete_estado(self) in ('darien', 'sin_flete'):
                    return False
            except Exception:  # noqa: BLE001 - nunca tumba el checkout: sigue como antes
                _logger.warning('Flete: no se pudo revisar la entrega a domicilio.', exc_info=True)
        return disponible


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_flete_web = fields.Boolean(
        'Flete de la tienda web', readonly=True, copy=False,
        help='El flete hasta la empresa de transporte que puso la tienda web (sin precio de la tabla para el punto). '
             'Lo pone el sistema; si una persona le cambia el precio, pasa a ser de ella.')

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
        # El flete que puso la tienda no es «de una persona»: se cambia solo por el envío de la tabla.
        return super()._dcasa_envio_ajeno() and not self.dcasa_flete_web


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_flete_aceptado = fields.Datetime(
        'Aceptó el flete', readonly=True, copy=False,
        help='Cuándo marcó el cliente, en la tienda web, «Entiendo que la transportista me cobra aparte el envío hasta '
             'mi ciudad.». Sin marcarla no se puede pagar una compra con flete.')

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
        o vacía. Ese envío YA se calcula: no lleva flete y la tienda no lo cambia por el flete (el dueño, 2026-12-14:
        «flete solo si no se calcula el envío»). Nunca lanza un error (sin envío calculado, vacía)."""
        self.ensure_one()
        orden = self.sudo()
        vacia = orden.env['sale.order.line']
        try:
            lineas = orden.order_line.filtered(lambda ln: ln.dcasa_envio_lugar_id and not ln.display_type)
            if len(lineas) != 1 or not lineas._dcasa_envio_a_domicilio_del_sistema():
                return vacia
            # El envío que puso el punto de la dirección (``_dcasa_marcar_envio_por_ubicacion``) tiene el lugar de ese
            # punto: ese lo manda el punto (si deja de valer, vuelve el flete), no es el que se sumó en el chat.
            destino = (orden.partner_shipping_id or orden.partner_id).sudo()
            if destino.dcasa_ubic_lugar_id and destino.dcasa_ubic_lugar_id == lineas.dcasa_envio_lugar_id:
                return vacia
            if not orden._dcasa_envio_sumado_en_el_carrito() or not orden._dcasa_envio_sumado_vale():
                return vacia
            return lineas
        except Exception:  # noqa: BLE001
            _logger.warning('Flete: no se pudo revisar el envío calculado del pedido %s.', orden.id, exc_info=True)
            return vacia

    def _dcasa_flete_conservar_envio(self, carrier):
        """¿Al volver a poner la entrega a domicilio ``carrier`` (el checkout, ``/shop/payment``) se deja el envío
        calculado que ya tiene, en vez de cambiarlo por el flete? Solo en el carrito, con la misma entrega, sin un punto
        con precio (ese manda) y fuera de Darién."""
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
        """Qué pasa con la entrega a domicilio ``carrier`` (por defecto, la del pedido) en esta compra web:

        * ``''``: nada nuevo (no es de la tienda web, no es la entrega a domicilio, no hay qué entregar, la tabla da
          precio para su punto o una persona ya puso un envío con precio);
        * ``'flete'``: sin precio de la tabla, se cobra el flete del ajuste;
        * ``'sin_flete'``: sin precio de la tabla y el flete en 0: no se puede pagar a domicilio;
        * ``'darien'``: no se envía a Darién.

        ``ignorar``: la línea de la entrega que Odoo acaba de poner y todavía no se marcó como flete."""
        self.ensure_one()
        orden = self.sudo()
        carrier = carrier if carrier is not None else orden.carrier_id
        if not orden.website_id or not carrier or not carrier.dcasa_por_cotizar:
            return ''
        if not orden._has_deliverable_products():
            return ''
        if orden._dcasa_destino_darien():
            return 'darien'
        if orden._dcasa_envio_por_ubicacion():
            return ''
        # El envío que Juan/Andrés/la Zona ya calcularon con la tabla: ya se calcula, no lleva flete.
        if orden._dcasa_flete_envio_calculado() - (ignorar or orden.env['sale.order.line']):
            return ''
        # Un envío o flete con precio que puso una persona (o Juan/Andrés con el lugar escrito): se respeta.
        lineas = orden.order_line - ignorar if ignorar else orden.order_line
        if any(linea._dcasa_envio_ajeno() and linea.price_unit > 0 for linea in lineas):
            return ''
        if orden._dcasa_debe_marcar_casa():
            return 'marcar_casa'
        return 'flete' if orden.website_id._dcasa_flete_monto() > 0 else 'sin_flete'

    def _dcasa_debe_marcar_casa(self):
        """¿La dirección de entrega es de Panamá o Panamá Oeste y todavía no tiene la casa marcada en el mapa? Ahí la
        tabla calcula el envío con el punto: se pide marcar la casa antes de pagar en vez de cobrar el flete (el dueño,
        2026-12-14). Con la casa marcada y sin precio de la tabla (cotizar aparte), sigue el flete."""
        self.ensure_one()
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        if not destino or (destino.dcasa_ubic_confirmada and destino._dcasa_ubic_punto()):
            return False
        return es_provincia_con_tabla(destino.state_id.name) or es_provincia_con_tabla(destino.dcasa_provincia)

    def _dcasa_flete_monto(self):
        self.ensure_one()
        return self.sudo().website_id._dcasa_flete_monto() if self.website_id else 0.0

    def _dcasa_flete_linea(self):
        """La línea del flete que puso la tienda (o vacía)."""
        self.ensure_one()
        return self.order_line.filtered('dcasa_flete_web')[-1:]

    def _dcasa_flete_bloqueo(self):
        """Por qué NO se puede abrir un pago de esta compra web, o ``''``: ``darien`` (no se envía a Darién),
        ``sin_flete`` (sin precio de la tabla y el flete en 0) o ``falta_flete`` (le toca el flete y el pedido aún no
        lo tiene: un carrito de antes o un enlace de pago viejo). Solo cotizaciones abiertas: una venta confirmada no se
        toca."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ESTADOS_ABIERTOS:
            return ''
        estado = orden._dcasa_flete_estado()
        if estado in ('darien', 'sin_flete', 'marcar_casa'):
            return estado
        if estado == 'flete':
            envio = orden.order_line.filtered(
                lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id and not ln.display_type)
            if orden.currency_id.compare_amounts(sum(envio.mapped('price_unit')), 0) <= 0:
                return 'falta_flete'
        if orden._dcasa_flete_linea() and not orden.dcasa_flete_aceptado:
            return 'sin_aceptar'        # la casilla obligatoria del paso de entrega (el dueño, 2026-12-14)
        return ''

    def _dcasa_flete_bloqueo_de_la_tienda(self):
        """Para el aviso del paso de entrega: ``darien`` o ``sin_flete`` si la «Entrega a domicilio» de la tienda no se
        puede elegir en esta compra (y por eso no sale en la lista); si no, ``''``. Nunca lanza un error."""
        try:
            self.ensure_one()
            if self.state not in ESTADOS_ABIERTOS:
                return ''
            domicilio = self.env['delivery.carrier'].sudo().search(
                [('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], order='sequence, id', limit=1)
            estado = self._dcasa_flete_estado(domicilio) if domicilio else ''
            return estado if estado in ('darien', 'sin_flete') else ''
        except Exception:  # noqa: BLE001
            _logger.warning('Flete: no se pudo revisar el aviso de la entrega.', exc_info=True)
            return ''

    def _dcasa_flete_mensaje(self, motivo):
        """Lo que lee el cliente cuando no se puede pagar (en palabras sencillas, con salida)."""
        if motivo == 'darien':
            return self.env._('Por ahora no hacemos entregas a Darién. Puedes elegir «Retiro en tienda» (La Chorrera) '
                              'o escribirnos por WhatsApp.')
        if motivo == 'sin_aceptar':
            casilla = self.sudo().website_id._dcasa_flete_texto('dcasa_flete_texto_casilla') if self.website_id \
                else CASILLA_DE_FABRICA
            return self.env._('Para pagar el envío a provincia, vuelve al paso de entrega y marca la casilla «%s» '
                              'o elige «Retiro en tienda».', casilla)
        if motivo == 'marcar_casa':
            return self.env._('Para calcular tu envío, marca tu casa en el mapa en la dirección de entrega. '
                              'También puedes elegir «Retiro en tienda».')
        if motivo == 'falta_flete':
            return self.env._('A tu pedido le falta el flete hasta la empresa de transporte. Vuelve al paso de entrega '
                              'para que se sume, elige «Retiro en tienda» o escríbenos por WhatsApp.')
        return self.env._('Para enviarlo a tu zona tenemos que cotizar el traslado. Elige «Retiro en tienda» '
                          '(La Chorrera) o escríbenos por WhatsApp y te ayudamos.')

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

    def _dcasa_flete_marcar(self):
        """La línea de la entrega que acaba de poner Odoo con el precio del flete queda como el flete de la tienda
        (con su nombre y su marca). Solo en el carrito y si de verdad le toca el flete."""
        self.ensure_one()
        orden = self.sudo()
        linea = orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)[-1:]
        if not linea or linea.dcasa_envio_lugar_id or orden._dcasa_flete_estado(ignorar=linea) != 'flete':
            return
        if orden.currency_id.compare_amounts(linea.price_unit, orden._dcasa_flete_monto()):
            return
        nombre = self.env._('Flete hasta la empresa de transporte (Ferguson u otra)')
        if linea.dcasa_flete_web and linea.name == nombre:
            return
        linea.write({'name': nombre, 'dcasa_flete_web': True})

    # ------------------------------------------------------------------ textos
    def _dcasa_flete_cobra(self, carrier=None):
        """¿A esta compra web le toca (o ya lleva) el flete con la entrega ``carrier`` (por defecto, la del pedido)?
        Para los textos."""
        self.ensure_one()
        if carrier is None and self._dcasa_flete_linea():
            return True
        return self._dcasa_flete_estado(carrier) == 'flete'

    def _dcasa_flete_despacho_texto(self, ahora=None, carrier=None):
        """La línea de cuándo sale (hora de Panamá): solo en el carrito, solo la que aplica ahora («Antes de las 12 m.:
        sale hoy…» / «Después de las 12 m.: sale mañana…», ajustes del sitio), o ``''`` (sin flete, ya comprada o el
        ajuste vacío). Nunca lanza un error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden.website_id or orden.state not in ESTADOS_ABIERTOS or not orden._dcasa_flete_cobra(carrier):
                return ''
            antes = hora_panama(ahora).hour < HORA_DE_CORTE
            campo = 'dcasa_flete_texto_antes' if antes else 'dcasa_flete_texto_despues'
            return orden.website_id._dcasa_flete_texto(campo)
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('Flete: no se pudo armar el texto de despacho.', exc_info=True)
            return ''

    def _dcasa_flete_textos(self, ahora=None, carrier=None):
        """Las líneas cortas del paso de entrega si la compra lleva flete con la entrega ``carrier`` (por defecto, la
        del pedido; en el checkout, cada opción de la lista aunque no esté elegida), o ``{}``:
        ``{'monto', 'que', 'transporte', 'despacho', 'casilla'}`` (``que`` y ``transporte`` con las cifras en negrita;
        vacías si su ajuste está vacío). Nunca lanza un error."""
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
            _logger.warning('Flete: no se pudieron armar los textos del checkout.', exc_info=True)
            return {}

    def _dcasa_flete_texto_compra(self):
        """El recuadro del pago, la confirmación y el correo de confirmación, en dos líneas: «Flete $5 hasta la
        transportista.» y el ajuste del resumen («El tramo a tu ciudad lo pagas aparte (aprox. $5–$15).»), con las
        cifras en negrita; ``''`` si la compra no lleva flete. Nunca lanza un error (sale en el correo)."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden.website_id or not orden._dcasa_flete_cobra():
                return ''
            lineas = [self.env._('Flete %s hasta la transportista.', dinero_corto(orden._dcasa_flete_monto()))]
            resumen = orden.website_id._dcasa_flete_texto('dcasa_flete_texto_resumen')
            if resumen:
                lineas.append(resumen)
            return Markup('<br/>').join(con_cifras_en_negrita(linea) for linea in lineas)
        except Exception:  # noqa: BLE001
            _logger.warning('Flete: no se pudo armar el texto de la compra.', exc_info=True)
            return ''

    # ------------------------------------------------------------------ la casilla y el plazo genérico
    def _dcasa_flete_aceptar(self, aceptado):
        """El cliente marca (o desmarca) la casilla del flete en el paso de entrega: se guarda con fecha y hora. Solo
        en el carrito."""
        for orden in self.sudo():
            if orden.state in ESTADOS_ABIERTOS and not orden.locked:
                orden.dcasa_flete_aceptado = fields.Datetime.now() if aceptado else False

    def _dcasa_datos(self, proforma=False):
        # El comprobante de la compra web ya pagada (el PDF del pedido, dcasa_invoice): cuánto se pagó en línea y, con
        # flete, que el flete va pagado dentro de ese total (el dueño, 2026-12-14). Solo un dato más en su columna.
        datos = super()._dcasa_datos(proforma)
        try:
            if not proforma and self._dcasa_pagada_en_la_web():
                pagos = self.sudo().transaction_ids.filtered(lambda tx: tx.state == 'done' and tx.operation != 'refund')
                texto = dinero_corto(sum(pagos.mapped('amount')))
                flete_linea = self._dcasa_flete_linea()
                if flete_linea:
                    texto += self.env._(' (incluye el flete de %s)', dinero_corto(flete_linea.price_total))
                datos.append((self.env._('Pagado'), texto))
        except Exception:  # noqa: BLE001 - el PDF sale igual sin este dato
            _logger.warning('Flete: no se pudo poner el pago en el comprobante.', exc_info=True)
        return datos

    def _dcasa_coordinar_con_transportista(self):
        # «Coordinar mi entrega por WhatsApp» (website_dcasa): con flete, el mensaje nombra la transportista.
        return super()._dcasa_coordinar_con_transportista() or self._dcasa_flete_cobra()

    def _dcasa_plazo_entrega_texto(self):
        # Con flete no sale además la frase genérica del plazo («máximo 1 o 2 días…»): es redundante (el dueño,
        # 2026-12-14). Con envío calculado o retiro, todo igual.
        texto = super()._dcasa_plazo_entrega_texto()
        try:
            if texto and self._dcasa_flete_cobra():
                return ''
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('Flete: no se pudo revisar el plazo de la compra.', exc_info=True)
        return texto


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        transacciones = super().create(vals_list)
        # Cualquier pago nuevo de una venta web abierta (el checkout, Tilopay, el enlace de pago, «Pagar» de Mi cuenta):
        # si le toca el flete y no lo tiene, o es a Darién, no se abre. Un pago que ya existía no se toca.
        for transaccion in transacciones:
            if transaccion.operation in ('refund', 'validation'):
                continue
            transaccion.sale_order_ids.sudo()._dcasa_flete_exigir()
        return transacciones
