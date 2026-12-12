"""Descartar a un cliente de la Zona anula sus cotizaciones abiertas sin pagar (decisión del dueño, 2026-12-12).

El problema: la Zona descartaba al cliente («no le interesa», «compró en otro lado», «número equivocado»…), pero su
cotización seguía ABIERTA. Esa cotización seguía contando en «Cotizaciones del chatbot, la web y la Zona» del Inicio, en
«Cotizaciones que vencen» de Brian y de Juan, en el valor en juego de la cola, y era justo lo que volvía a traer al
cliente a la Zona (Sofía pasa a la cola a quien tiene una cotización sin pagar). Ahora, al descartar (el botón de la
pantalla, ``descartar_lead`` y ``registrar_resultado`` en «perdida» del MCP: todos pasan por ``za_descartar``):

* Se ANULAN (``_action_cancel``: el flujo normal de Odoo, estado «cancelado»; **nunca se borran**) las cotizaciones del
  cliente que armó la Zona o Juan (origen «Zona de Ataque» o «Chatbot»), ligadas al caso, al cliente (su ficha, la de su
  empresa, la de sus chats) o a su oportunidad, que estén en borrador o enviadas.
* **No se toca** nada que ya se esté cobrando o que no sea de la Zona ni de Juan: un pedido confirmado, una factura (ni
  una de anticipo), un pago en curso, un apartado, un comprobante por validar en Caja, una cotización bloqueada, la de
  la tienda en línea, la de una vendedora de tienda, ni las de otros clientes.
* Deja la nota en cada cotización (motivo y quién la anuló) y un asiento en el libro del caso (el historial).
* Un problema con una cotización NUNCA impide descartar: cada una va en su savepoint; la que no se pudo anular se
  dice en la respuesta y queda en el registro.
* Nada de dinero: no cobra, no devuelve, no crea ni cambia facturas. Una cotización anulada por error se reabre desde su
  ficha con «Establecer como cotización».
"""
import logging

from markupsafe import Markup, escape

from odoo import api, models
from odoo.fields import Domain

from . import reglas as R

_logger = logging.getLogger(__name__)

# Solo las cotizaciones que armó la Zona o Juan: la de una vendedora o la de la tienda en línea no son de la Zona.
ORIGENES_QUE_SE_ANULAN = ('zona', 'chatbot')
ESTADOS_ABIERTOS = ('draft', 'sent')


class ZaCasoDescarteDeCotizaciones(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_cotizaciones_por_anular(self):
        """``(se_anulan, cobrandose, motivos)``: las cotizaciones de este cliente que se anulan al descartarlo (un
        ``recordset``), las que son de la Zona o de Juan pero ya se están cobrando y por eso no se tocan (otro
        ``recordset``) y el porqué de cada una (``orden.id → texto``)."""
        self.ensure_one()
        caso = self.sudo()
        Orden = self.env['sale.order'].sudo()
        fichas = caso._fichas_del_cliente()
        suyas = Domain('dcasa_za_caso_id', '=', caso.id) | Domain('partner_id', 'in', fichas.ids)
        if caso.lead_id:
            suyas |= Domain('opportunity_id', '=', caso.lead_id.id)
        dominio = (Domain('dcasa_origen', 'in', ORIGENES_QUE_SE_ANULAN) & Domain('state', 'in', ESTADOS_ABIERTOS)
                   & Domain('locked', '=', False) & Domain('website_id', '=', False))
        ordenes = Orden.search(dominio & suyas, order='id')
        cobrandose, motivos = Orden, {}
        for orden in ordenes:
            motivo = self.env['brian.herramientas']._za_cobro_encima(orden)
            if motivo:
                cobrandose |= orden
                motivos[orden.id] = motivo
        return ordenes - cobrandose, cobrandose, motivos

    @api.private
    def _za_anular_cotizaciones(self, usuario, motivo):
        """Anula las cotizaciones abiertas y sin pagar de este cliente (ver el encabezado) y lo deja anotado. Devuelve
        ``{'anuladas': [numero…], 'no_anuladas': [{'numero', 'por_que'}…]}``. Nunca levanta un error: descartar al
        cliente no depende de esto."""
        self.ensure_one()
        resultado = {'anuladas': [], 'no_anuladas': []}
        try:
            se_anulan, cobrandose, motivos = self._za_cotizaciones_por_anular()
        except Exception:   # noqa: BLE001 — descartar al cliente no depende de poder buscar sus cotizaciones
            _logger.exception('Zona de Ataque: no pude buscar las cotizaciones del caso %s al descartarlo.', self.id)
            return resultado
        env = self.env
        razon = dict(R.MOTIVOS_DE_PERDIDA).get(motivo, motivo)
        for orden in se_anulan:
            try:
                with env.cr.savepoint():
                    orden._action_cancel()
                    cuerpo = env._(
                        'La Zona de Ataque la anuló porque %(quien)s descartó al cliente (motivo: %(motivo)s). No se '
                        'borró: quedó cancelada. Si el cliente la quiere de nuevo, toca «Establecer como '
                        'cotización».', quien=usuario.name, motivo=razon)
                    orden.message_post(body=Markup('<p>%s</p>') % escape(cuerpo), subtype_xmlid='mail.mt_note',
                                       author_id=usuario.partner_id.id)
                resultado['anuladas'].append(orden.name)
            except Exception as error:   # noqa: BLE001 — una cotización rara no impide descartar al cliente
                _logger.exception('Zona de Ataque: no pude anular la cotización %s al descartar el caso %s.',
                                  orden.name, self.id)
                resultado['no_anuladas'].append({'numero': orden.name, 'por_que': str(error)[:200]})
        for orden in cobrandose:
            resultado['no_anuladas'].append({'numero': orden.name, 'por_que': motivos[orden.id]})
        if resultado['anuladas'] or resultado['no_anuladas']:
            self.invalidate_recordset()
            partes = []
            if resultado['anuladas']:
                partes.append(env._('anuló %(n)s cotización(es) abierta(s) sin pagar: %(numeros)s (canceladas, no '
                                    'borradas)', n=len(resultado['anuladas']),
                                    numeros=', '.join(resultado['anuladas'])))
            if resultado['no_anuladas']:
                partes.append(env._('no tocó %(numeros)s porque ya se estaban cobrando o no se pudo',
                                    numeros=', '.join(f['numero'] for f in resultado['no_anuladas'])))
            env['dcasa.za.evento']._anotar(
                self, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
                env._('Al descartarlo (motivo: %(motivo)s) %(que)s.', motivo=razon, que=' y '.join(partes)), usuario,
                datos={'anuladas': resultado['anuladas'], 'no_anuladas': resultado['no_anuladas'],
                       'motivo': motivo})
        return resultado
