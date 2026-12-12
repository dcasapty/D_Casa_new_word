"""Las cotizaciones que arma Juan para un cliente que ya está en la Zona quedan ENLAZADAS a su caso (pedido de la dueña,
2026-12-11, del reporte de Grok: «si el cliente vuelve por el oficial, la Zona no ve la cotización de Juan»).

Cómo se relacionaba antes. El caso busca las cotizaciones del cliente por su ficha (o la de su empresa) y por su
oportunidad (``dcasa.za.caso._cotizaciones_abiertas``), nunca por ``sale.order.dcasa_za_caso_id``: esa marca solo la
ponía la Zona al mandar, cobrar o cerrar una venta. Una cotización de Juan para un cliente de la cola se veía en su
fila si la ficha o la oportunidad coincidían, pero:

* sin la marca no figuraba como «de la Zona» (``ver_caso › ventas › es_de_la_zona``), y
* si Juan la armó con OTRA ficha del mismo cliente (un duplicado: la del chat oficial contra la del caso) y otra
  oportunidad, el caso ni la contaba: su valor en juego salía en cero.

Qué se hace ahora. En el momento en que Juan arma (o reutiliza) la cotización, y de nuevo cada 30 minutos en el
mantenimiento de los casos (para las que ya estaban), se le pone la marca del caso abierto de ese cliente cuando:

* es del chatbot (``dcasa_origen = 'chatbot'``): una de la tienda en línea o de una vendedora no se toca; su origen y
  su vendedora no cambian;
* está abierta (borrador o enviada, sin bloquear) y todavía sin caso;
* es del cliente (su ficha, la de su empresa, las de sus chats o su oportunidad); y
* se armó DESPUÉS de que el cliente entró a la Zona (como ``_sincronizar``): lo que ya estaba abierto cuando Sofía lo
  pasó es la «cotización muerta» que lo trajo, no una venta de la Zona.

Y el caso cuenta las cotizaciones enlazadas aunque la ficha o la oportunidad no coincidan (su fila, su valor y la
ficha del caso).

OJO, lo que la marca implica (sin cambiar ninguna regla): igual que cuando la Zona manda o cobra una venta, si esa
cotización se paga el caso se cierra como venta cerrada por el chat (la medición, la comisión de la Zona y la entrega
a una vendedora) y ``cotizar`` (sin ``orden_id``) actualiza la última cotización abierta del caso, que ahora puede ser
la de Juan. Para encenderlo sin desplegar (de fábrica está apagado): parámetro del sistema
``dcasa_zona_ataque.enlazar_cotizaciones_de_juan`` = ``1`` (con ``0`` o sin el parámetro queda apagado).
"""
import logging

from odoo import api, models
from odoo.fields import Domain

from .caso import CAMPOS_DE_LA_COTIZACION

_logger = logging.getLogger(__name__)

PARAMETRO_ENLACE = 'dcasa_zona_ataque.enlazar_cotizaciones_de_juan'
ESTADOS_ABIERTOS = ('draft', 'sent')


class ZaCasoCotizacionesDeJuan(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def _za_enlace_de_juan_encendido(self):
        """El enlace está APAGADO de fábrica: enlazar una cotización de Juan al caso hace que, si el cliente la paga,
        la venta cuente como cerrada por la Zona (comisión y entrega a una vendedora), y eso lo decide la dueña.
        ``1`` en el parámetro del sistema (``dcasa_zona_ataque.enlazar_cotizaciones_de_juan``) lo enciende."""
        return self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_ENLACE, '0').strip() == '1'

    def _za_es_de_juan_para_enlazar(self, orden, fichas=None):
        """¿Esta cotización de Juan se puede enlazar a este caso? (ver el encabezado)."""
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        if not caso.abierto or orden.dcasa_origen != 'chatbot' or orden.dcasa_za_caso_id:
            return False
        if orden.state not in ESTADOS_ABIERTOS or orden.locked or orden.website_id:
            return False
        if caso.pasado_en and orden.create_date and orden.create_date < caso.pasado_en:
            return False
        fichas = caso._fichas_del_cliente() if fichas is None else fichas
        return orden.partner_id in fichas or orden.partner_id.commercial_partner_id in fichas \
            or bool(caso.lead_id and orden.opportunity_id == caso.lead_id)

    def _za_enlazar_cotizaciones_de_juan(self, ordenes=None):
        """Enlaza a este caso las cotizaciones de Juan que correspondan (las de ``ordenes`` o, sin ellas, las del
        cliente que Juan armó). Devuelve las que enlazó. Nunca cambia el origen ni la vendedora."""
        self.ensure_one()
        caso = self.sudo()
        vacias = self.env['sale.order']
        if not caso.abierto or not self._za_enlace_de_juan_encendido():
            return vacias
        fichas = caso._fichas_del_cliente()
        if ordenes is None:
            dominio = Domain('dcasa_origen', '=', 'chatbot') & Domain('state', 'in', ESTADOS_ABIERTOS) \
                & Domain('locked', '=', False) & Domain('dcasa_za_caso_id', '=', False)
            suyas = Domain('partner_id', 'in', fichas.ids)
            if caso.lead_id:
                suyas |= Domain('opportunity_id', '=', caso.lead_id.id)
            ordenes = self.env['sale.order'].sudo().search(dominio & suyas, order='id', limit=20)
        enlazadas = ordenes.sudo().filtered(lambda orden: caso._za_es_de_juan_para_enlazar(orden, fichas))
        for orden in enlazadas:
            valores = {'dcasa_za_caso_id': caso.id}
            if caso.lead_id and not orden.opportunity_id:
                valores['opportunity_id'] = caso.lead_id.id   # la misma oportunidad que ya usa la Zona
            orden.write(valores)
            self.env['dcasa.za.evento']._anotar(
                caso, 'nota', 'sistema',
                self.env._('La cotización %s que armó Juan quedó enlazada a este caso.', orden.name),
                self.env['res.users'], datos={'orden_id': orden.id, 'numero': orden.name, 'enlazada_de_juan': True})
        return enlazadas

    # ------------------------------------------------------------------
    # El caso cuenta las enlazadas aunque la ficha o la oportunidad no coincidan
    # ------------------------------------------------------------------

    def _cotizaciones_abiertas(self):
        salida = super()._cotizaciones_abiertas()
        if not self:
            return salida
        hoy = self.env['dcasa.reparto']._hoy()
        enlazadas = self.env['sale.order'].sudo().search_fetch(
            Domain('dcasa_za_caso_id', 'in', self.ids) & Domain('state', 'in', ESTADOS_ABIERTOS)
            & Domain('locked', '=', False) & Domain('amount_total', '>', 0)
            & (Domain('validity_date', '=', False) | Domain('validity_date', '>=', hoy)),
            CAMPOS_DE_LA_COTIZACION + ('dcasa_za_caso_id',), order='id desc')
        for orden in enlazadas:
            actual = salida.get(orden.dcasa_za_caso_id.id)
            if not actual or orden.id > actual.id:
                salida[orden.dcasa_za_caso_id.id] = orden
        return salida

    def _za_cotizaciones_de_la_ficha(self):
        ordenes = super()._za_cotizaciones_de_la_ficha()
        hoy = self.env['dcasa.reparto']._hoy()
        enlazadas = self.env['sale.order'].sudo().search(
            Domain('dcasa_za_caso_id', '=', self.sudo().id) & Domain('state', 'in', ESTADOS_ABIERTOS)
            & Domain('locked', '=', False) & Domain('amount_total', '>', 0)
            & (Domain('validity_date', '=', False) | Domain('validity_date', '>=', hoy)), order='id desc', limit=3)
        return (ordenes | enlazadas).sorted('id', reverse=True)[:3]

    # ------------------------------------------------------------------
    # Las que ya estaban (cada 30 minutos, con el mantenimiento de los casos)
    # ------------------------------------------------------------------

    def _sincronizar(self):
        try:
            with self.env.cr.savepoint():
                self._za_enlazar_cotizaciones_de_juan()
        except Exception:   # noqa: BLE001 — enlazar es un extra: no deja al caso sin ponerse al día
            _logger.exception('Zona de Ataque: no pude enlazar las cotizaciones de Juan al caso %s', self.id)
        return super()._sincronizar()


class ConversacionCotizacionDeJuan(models.Model):
    _inherit = 'dcasa.conversacion'

    def _ligar_cotizacion(self, orden):
        """Juan acaba de armar (o reutilizó) esta cotización en esta conversación: si el cliente tiene un caso abierto
        en la Zona, queda enlazada. Nunca tumba la cotización ya hecha (``_za_seguro``)."""
        lead = super()._ligar_cotizacion(orden)
        self._za_seguro('enlazar la cotización de Juan al caso', lambda: self._za_enlazar_cotizacion_de_juan(orden))
        return lead

    def _za_enlazar_cotizacion_de_juan(self, orden):
        self.ensure_one()
        conv = self.sudo()
        caso = conv.dcasa_za_caso_id if conv.dcasa_za_caso_id.abierto else self._za_caso_del_cliente(conv.partner_id)
        if caso:
            caso._za_enlazar_cotizaciones_de_juan(orden)
