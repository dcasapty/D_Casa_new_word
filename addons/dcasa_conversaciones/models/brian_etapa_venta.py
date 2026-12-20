"""La etiqueta de venta por el MCP (Brian, Stacy, Grok; 2026-12-20).

* ``ver_conversacion`` y ``buscar_conversaciones`` la traen en cada conversación (``etiqueta_de_venta``).
* ``poner_etiqueta_de_venta``: un agente solo pone las suaves (Atendido, Seguimiento, Pensativo, A punto de pagar, Irá a
  la tienda). «Compró», «Completado» y «Perdió interés» nunca a mano por un agente: la compra se marca sola con el pago
  y
  «Perdió interés» es ``descartar_lead`` con un motivo que dijo el cliente (Zona). Mismos permisos que
  ``responder_conversacion`` (Gerencia o administración y sus llaves de agente; el agente de la Zona solo en su cola).
"""
from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta

from . import etapa_venta_reglas as EV
from .brian_conversaciones import GERENCIA_O_ADMIN


class BrianHerramientasEtapaVenta(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _b_fila_de_conversacion(self, conv):
        fila = super()._b_fila_de_conversacion(conv)
        etapa = conv.sudo().etapa_venta
        fila['etiqueta_de_venta'] = {'clave': etapa or None, 'nombre': EV.NOMBRES.get(etapa) or None,
                                     'la_puso_el_sistema': bool(etapa and conv.sudo().etapa_venta_auto)}
        return fila

    @herramienta(
        nombre='poner_etiqueta_de_venta',
        descripcion='Pone la etiqueta de venta de una conversación (la que ven las vendedoras y la Zona). Un agente '
                    'solo '
                    'pone: atendido, seguimiento (con «fecha» AAAA-MM-DD opcional: se esconde hasta ese día), '
                    'pensativo, a_punto_de_pagar o ira_a_la_tienda. «Compró», «Espera envío», «Ya tiene su pedido» y '
                    '«Completado» se ponen solas con el pago y la entrega; «Perdió interés» solo con descartar_lead '
                    '(Zona) cuando el cliente lo dijo.',
        parametros={
            'conversacion_id': {'type': 'integer', 'description': 'El id de la conversación (buscar_conversaciones).'},
            'etiqueta': {'type': 'string', 'enum': list(EV.SUAVES), 'description': 'La etiqueta.'},
            'fecha': {'type': 'string', 'description': 'Solo con «seguimiento», opcional: AAAA-MM-DD.'},
        },
        requeridos=['conversacion_id', 'etiqueta'],
        nivel='construccion', categoria='ventas', grupos=GERENCIA_O_ADMIN, agentes=True,
        ejemplos=['la 123 dijo que paga mañana → conversacion_id=123, etiqueta=a_punto_de_pagar'],
    )
    def _h_poner_etiqueta_de_venta(self, conversacion_id, etiqueta, fecha=None):
        if not EV.puede_poner_agente(etiqueta):
            raise BrianError('Por aquí solo se ponen: ' + ', '.join(EV.SUAVES) + '.')
        if fecha and etiqueta != EV.SEGUIMIENTO:
            raise BrianError('La fecha solo va con «seguimiento».')
        conv = self._b_conv(conversacion_id, 'responder', escritura=True)
        fila = conv._etapa_venta_a_mano(etiqueta, fecha=fecha or None, usuario=self.env.user)
        return {'mensaje': f'Listo: quedó «{EV.NOMBRES[etiqueta]}».', 'conversacion_id': conv.id,
                'etiqueta_de_venta': (fila.get('etapa_venta') or {}).get('nombre')}
