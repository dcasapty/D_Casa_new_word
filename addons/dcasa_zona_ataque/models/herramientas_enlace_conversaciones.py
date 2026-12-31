"""El enlace de pago por el MCP en las conversaciones regulares (pedido de Abrinay, 2026-12-31).

En la Zona ya estaba (``enviar_pago_por_qr``) y las vendedoras lo mandan desde la pantalla de Conversaciones
(``enlace_pago_vendedoras.py``); faltaba poder hacerlo por el MCP en un chat que no es de la Zona. No duplica lógica:

* un chat con un caso ABIERTO de la Zona va por la puerta de la Zona (``enviar_pago_por_qr``: el botón rojo, el turno,
  la guardia de salida y el libro), que escoge sola el WhatsApp oficial o el QR;
* los demás, por ``dcasa.conversacion.enlace_de_pago``, con el MISMO interruptor de las vendedoras, los mismos datos
  completos del cliente y el cobro del total, más los frenos de ``responder_conversacion``.

La usan los mismos que ``responder_conversacion`` (Gerencia, administración y sus llaves de agente). Una zona sin tarifa
la confirma una persona en la pantalla, nunca esta herramienta.
"""
from odoo import models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import CAMPO_IA, GERENCIA_O_ADMIN
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA
from odoo.addons.dcasa_conversaciones.models.seguimiento_qr import CANAL_QR

from .agentes_za import CLAVE_COMO_AGENTE

ENTREGAS = ('retiro', 'domicilio')


class BrianHerramientasEnlaceConversaciones(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre='enviar_enlace_de_pago',
        descripcion='Le manda al cliente de UNA CONVERSACIÓN (también las regulares, fuera de la Zona) el enlace para '
                    'pagar en línea el total de su cotización, sin iniciar sesión, por el mismo canal del chat. Si el '
                    'chat es de un caso abierto de la Zona, sale por la puerta de la Zona. Hacen falta los datos '
                    'completos del cliente: si falta algo, no sale nada y te dice qué. Pasa por los frenos de siempre '
                    '(«No contactar», la ventana de 24 horas, el cliente de una vendedora que está trabajando) y no '
                    'sale dos veces. Fuera de la Zona, Gerencia tiene que tener encendido «Enlace de pago para las '
                    'vendedoras». NO confirma ningún pago.',
        parametros={
            'conversacion_id': {'type': 'integer', 'description': 'El id de la conversación (buscar_conversaciones).'},
            'orden_id': {'type': 'integer', 'description': 'Opcional: el id de la cotización. Sin él, la única que el '
                                                           'cliente tenga por pagar; si hay varias, te las lista.'},
            'entrega': {'type': 'string', 'enum': list(ENTREGAS), 'description':
                        'Opcional: cómo se entrega, SOLO si el cliente ya lo dijo y la cotización no lo tiene.'},
        },
        requeridos=['conversacion_id'],
        nivel='construccion', categoria='ventas', grupos=GERENCIA_O_ADMIN, agentes=True, segura_con_adjuntos=True,
        confirma=True,   # el envío confirma la transacción por dentro, como ``responder_conversacion``
        ejemplos=['mándale el enlace de pago a la 123 → conversacion_id=123'],
    )
    def _h_enviar_enlace_de_pago(self, conversacion_id, orden_id=None, entrega=None):
        usuario = self.env.user
        if entrega is not None and entrega not in ENTREGAS:
            raise BrianError('«entrega» es «retiro» o «domicilio».')
        conv = self._b_conv(conversacion_id, 'responder', escritura=True)
        Conv = self.env['dcasa.conversacion']
        if orden_id is None:
            ordenes = Conv._ordenes_para_enlace(conv)
            if not ordenes:
                raise BrianError('Este cliente no tiene ninguna cotización por pagar que puedas ver: ármala primero.')
            if len(ordenes) > 1:
                return {'conversacion_id': conv.id, 'enviado': False,
                        'cotizaciones': [Conv._orden_para_enlace_como_dict(o) for o in ordenes],
                        'nota': 'Tiene varias por pagar: no mandé nada. Vuelve a llamarme con el «orden_id» de la que '
                                'quiere pagar.'}
            orden_id = ordenes.id
        orden = Conv._orden_del_chat(conv, orden_id)
        caso = conv.sudo()._za_caso_abierto()
        if caso:
            if entrega:
                raise BrianError('Este cliente está en la Zona de Ataque: la entrega se pone en su cotización.')
            de_la_zona = self.with_context(**{CLAVE_COMO_AGENTE: True}) if usuario._brian_es_agente() else self
            return de_la_zona._h_enviar_pago_por_qr(caso.id, orden.id, 'web')
        if conv.canal == CANAL_QR and not conv.ultimo_mensaje_cliente:
            raise BrianError('El cliente no ha escrito por este chat: no se empieza con un enlace de pago.')
        self._b_frenos_de_responder(conv, 'enlace de pago', None)
        resultado = Conv.enlace_de_pago(conv.id, orden.id, entrega=entrega, enviar=True)
        datos = {'conversacion_id': conv.id, 'canal': conv.canal, 'venta': resultado['orden'],
                 'enviado': bool(resultado.get('enviado')), 'programado': bool(resultado.get('programado')),
                 'ya_estaba': bool(resultado.get('ya_estaba')), 'faltan': resultado.get('faltan') or [],
                 'avisos': resultado.get('avisos') or []}
        if resultado.get('confirmar'):
            return {**datos, 'nota': f'No salió: {resultado["confirmar"]} Lo confirma una persona en la pantalla.'}
        mensaje = self.env['dcasa.mensaje'].sudo().browse((resultado.get('mensaje') or {}).get('id')).exists()
        if not mensaje:
            datos['nota'] = ('Ese mismo enlace ya se le mandó hace un momento: no lo repetí.' if datos['ya_estaba']
                             else 'No salió nada: completa lo que dice «faltan».')
            return datos
        mensaje.with_context(**{CLAVE_SISTEMA: True}).write({CAMPO_IA: True})
        conv._aviso(self.env._('Un agente de IA (%s) le mandó el enlace de pago al cliente.', usuario.name)
                    if usuario._brian_es_agente()
                    else self.env._('Brian le mandó el enlace de pago al cliente a pedido de %s.', usuario.name))
        datos.update(mensaje_id=mensaje.id, estado=mensaje.estado_envio, a_nombre_de=usuario.name,
                     nota='Todavía no salió: queda por enviar y se reintenta solo. No lo mandes otra vez.'
                     if mensaje.estado_envio == 'por_enviar' else 'Tú no confirmas pagos: lo hace el sistema o Caja.')
        return datos
