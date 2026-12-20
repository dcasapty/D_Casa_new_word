"""La etiqueta de venta con la escalera del envío (2026-12-20, ver ``dcasa_conversaciones/models/etapa_venta.py``).

* La cuenta de la entrega es la de ``logistica.py`` (``sale.order._dcasa_logistica``): «Entregado» solo cuando el chofer
  (o Gerencia, o la Zona a mano) lo marca; validar la salida es «Listo en bodega», no entregado. Mientras tanto, a
  domicilio, la etiqueta es «Espera envío». Sin envío que contar (retiro en la tienda), la regla de Conversaciones.
* Cuando una entrega queda «Entregada», sus chats y su caso de la Zona avanzan ya («Ya tiene su pedido» o «Completado»),
  sin esperar el cron. Es un extra: nunca frena la entrega (savepoint).
"""
import logging

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.addons.dcasa_conversaciones.models.etapa_venta import completado_solo
from odoo.exceptions import ConcurrencyError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from ..motor import trazabilidad as traza

_logger = logging.getLogger(__name__)


class DcasaConversacionEtapaVentaChoferes(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def _etapa_venta_de_la_venta(self, orden):
        datos = orden.sudo()._dcasa_logistica() if orden else None
        if not datos:
            return super()._etapa_venta_de_la_venta(orden)
        if datos['clave'] == traza.ENTREGADO:
            return EV.etapa_por_venta(self._etapa_venta_pagado_completo(orden), True, True, completado_solo(self.env))
        return EV.ESPERA_ENVIO


class DcasaChoferEntregaEtapaVenta(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    def _transicion(self, a, de, *, tipo, origen, chofer_de=None, chofer_a=None, usuario=None, nota='', foto=None,
                    aviso=''):
        resultado = super()._transicion(a, de, tipo=tipo, origen=origen, chofer_de=chofer_de, chofer_a=chofer_a,
                                        usuario=usuario, nota=nota, foto=foto, aviso=aviso)
        if a == 'entregada' and self.order_id:
            try:
                with self.env.cr.savepoint():
                    self.env['dcasa.za.caso'].sudo()._za_ventas_entregadas(self.sudo().order_id)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — la etiqueta nunca frena una entrega
                _logger.exception('Choferes: no pude avanzar la etiqueta de venta de la entrega %s', self.id)
        return resultado
