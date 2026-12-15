"""El plazo de entrega a domicilio, dicho con claridad en la compra web (decisión de la dueña, 11 dic 2026).

«El cliente debe saber SIEMPRE que su pedido sale en máximo 1 o 2 días (según la demanda) y que el equipo de ventas lo
contactará para coordinar la entrega.» La frase sale en cuatro lugares, SOLO si la compra es una compra de la tienda web
con entrega **a domicilio** (nunca con «Retiro en tienda»):

* el paso de entrega de la tienda (``/shop/checkout``), debajo de la opción «Entrega a domicilio»;
* el paso de pago (``/shop/payment``) y la confirmación (``/shop/confirmation``), debajo de la tarjeta de la dirección;
* el correo de confirmación del pedido (``plazo_en_correo`` más abajo; ese correo lo deja salir la dueña, ver
  docs/CORREO.md);
* el detalle de la compra en Mi cuenta (``dcasa_mi_cuenta``), mientras la entrega no haya terminado.

El texto es UN ajuste del sitio (``website.dcasa_plazo_entrega``, Ajustes › Sitio web): de fábrica es la frase de la
dueña; **vacío = no se muestra en ninguna parte**. Vive en un campo del sitio y no en un parámetro del sistema porque
Odoo borra el parámetro cuando un campo de texto de Ajustes queda vacío y la frase de fábrica volvería sola: así no se
podría apagar. No hay ninguna cifra aquí más allá de las de la dueña.

``sale.order._dcasa_plazo_entrega_texto`` es la única fuente (pantallas, correo y Mi cuenta) y **nunca lanza un error**:
un fallo se anota y devuelve ``''``. Esa frase se pinta dentro del correo de confirmación, que Odoo arma al confirmar un
pago; un error aquí no puede tumbar un pago ni una compra.
"""
import logging
import re

from psycopg2.extras import Json

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# La frase de la dueña, tal cual («máximo 1 o 2 días, según la demanda» y «nuestro equipo de ventas te contactará para
# coordinar la entrega»). No se agregan plazos ni cifras.
PLAZO_DE_FABRICA = ('Tu pedido sale en máximo 1 o 2 días, según la demanda. '
                    'Nuestro equipo de ventas te contactará para coordinar la entrega.')

PLANTILLA_CONFIRMACION = 'sale.mail_template_sale_confirmation'
# Dónde se agrega el bloque en el correo de confirmación de Odoo (sin cambiar nada más): justo antes de los documentos
# adicionales del producto. Es código de la plantilla, igual en todos los idiomas (no se traduce).
ANCLA_EN_CORREO = re.compile(r'<t\s+t-set="documents"[^>]*>')
BLOQUE_EN_CORREO = (
    '<t t-set="dcasa_plazo" t-value="object._dcasa_plazo_entrega_texto()"/>'
    '<t t-if="dcasa_plazo"><br/>'
    '<span style="font-weight:bold;color:#1340B1;" t-out="dcasa_plazo"/>'
    '<br/></t>\n        ')
MARCA_EN_CORREO = '_dcasa_plazo_entrega_texto'
# Donde empieza el bloque del flete que agrega dcasa_ubicacion (models/flete.py) al mismo correo.
BLOQUE_FLETE_INICIO = '<t t-set="dcasa_flete"'


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    def _dcasa_es_domicilio(self):
        """¿Este método de entrega lleva el pedido a la casa del cliente (y no es «Retiro en tienda»)?

        «Entrega a domicilio» de la tienda es el método ``dcasa_por_cotizar``. Cualquier otro método que Gerencia
        agregue cuenta como domicilio salvo que sea un retiro: marcado «Es retiro en la tienda» (dcasa_barras) o con un
        nombre que empieza por «Retiro». Sin método (carrito sin elegir) no hay nada que decir."""
        self.ensure_one()
        if self.dcasa_por_cotizar:
            return True
        if 'dcasa_es_retiro' in self._fields and self.dcasa_es_retiro:
            return False
        return not (self.name or '').strip().lower().startswith('retiro')


class Website(models.Model):
    _inherit = 'website'

    dcasa_plazo_entrega = fields.Text(
        string='Plazo de entrega a domicilio', default=PLAZO_DE_FABRICA,
        help='Lo que lee el cliente que pide entrega a domicilio: en la tienda (entrega, pago y confirmación), en el '
             'correo de confirmación y en Mi cuenta. Déjalo vacío para no mostrarlo. No sale con «Retiro en tienda».')

    def _dcasa_plazo_texto(self):
        """El texto del plazo de este sitio, limpio, o ``''`` si está vacío (apagado)."""
        self.ensure_one()
        return (self.dcasa_plazo_entrega or '').strip()

    @api.model
    def _dcasa_plazo_en_correo(self):
        """Al instalar (data/plazo_entrega_data.xml) y en la migración 19.0.1.19.0: deja listo el bloque del plazo en el
        correo de confirmación del pedido (``plazo_en_correo``)."""
        return plazo_en_correo(self.env)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_plazo_entrega_texto(self):
        """El plazo de entrega que se le dice al cliente de ESTA compra web, o ``''`` si no toca decirlo: no es de la
        tienda web, no va a domicilio (retiro en tienda o sin método de entrega) o el ajuste del sitio está vacío.
        Nunca lanza un error (lo lee el correo de confirmación): un fallo se anota y devuelve ``''``."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden.website_id or not orden.carrier_id or not orden.carrier_id._dcasa_es_domicilio():
                return ''
            return orden.website_id._dcasa_plazo_texto()
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('No se pudo armar el plazo de entrega de la compra web.', exc_info=True)
            return ''


# ----------------------------------------------------------------------------------------------------------------------
# El bloque en el correo de confirmación del pedido (plantilla de Odoo, ``noupdate``: se cambia el texto guardado)
# ----------------------------------------------------------------------------------------------------------------------

def plazo_en_correo(env):
    """Agrega a la plantilla «Pedido: confirmación» de Odoo el bloque con el plazo, en todos los idiomas, solo si la
    plantilla sigue como la dejó Odoo (con su ancla) y todavía no lo tiene. Se puede repetir: la segunda vez no cambia
    nada. Devuelve la plantilla si la cambió (si no, un registro vacío). Lo que alguien reescribió a mano se respeta."""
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
        if ancla and MARCA_EN_CORREO not in texto:
            # El plazo va antes del bloque del flete (dcasa_ubicacion), si ya está: siempre en el mismo orden.
            inicio = texto.find(BLOQUE_FLETE_INICIO, 0, ancla.start())
            corte = inicio if inicio >= 0 else ancla.start()
            texto = texto[:corte] + BLOQUE_EN_CORREO + texto[corte:]
        nuevos[idioma] = texto
    if nuevos == cuerpos:
        return vacia
    env.cr.execute('UPDATE mail_template SET body_html = %s WHERE id = %s', [Json(nuevos), plantilla.id])
    plantilla.invalidate_recordset(['body_html'])
    return plantilla
