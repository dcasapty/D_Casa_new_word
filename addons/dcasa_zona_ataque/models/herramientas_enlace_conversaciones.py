"""El enlace de pago por el MCP en las conversaciones regulares (pedido de Abrinay, 2026-12-31).

En la Zona ya estaba (``enviar_pago_por_qr``) y las vendedoras lo mandan desde la pantalla de Conversaciones
(``enlace_pago_vendedoras.py``); faltaba poder hacerlo por el MCP en un chat que no es de la Zona. No duplica lógica:

* un cliente con un caso ABIERTO de la Zona (por este chat, por otro o por la venta) se manda a ``enviar_pago_por_qr``:
  ahí viven el botón rojo, el turno, la guardia de salida y el libro de la Zona;
* los demás, por ``dcasa.conversacion.enlace_de_pago``, con el MISMO interruptor de las vendedoras, el cobro del
  total y, si faltan datos, el enlace para que los ponga el cliente (``compra_cliente.py``), más los
  frenos de ``responder_conversacion``;
* sin una persona que mire la venta antes: nunca cambia una entrega ya decidida, no cobra lo que Caja está revisando y
  solo escoge sola la cotización si es la única y es de quien escribe en el chat.

La usan los mismos que ``responder_conversacion`` (Gerencia, administración y sus llaves de agente). Una zona sin tarifa
la confirma una persona en la pantalla, nunca esta herramienta.
"""
from odoo import models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import CAMPO_IA, GERENCIA_O_ADMIN
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA
from odoo.addons.dcasa_conversaciones.models.seguimiento_qr import CANAL_QR

ENTREGAS = ('retiro', 'domicilio')
NOTAS = {
    'por_enviar': 'Todavía no salió: queda por enviar y se reintenta solo. No lo mandes otra vez.',
    'programado': 'Todavía no salió: está en fila y sale solo cuando le toque. No lo mandes otra vez.',
    'fallido': 'NO salió: el envío falló. Mira el motivo en la conversación antes de intentarlo otra vez.',
}


class BrianHerramientasEnlaceConversaciones(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre='enviar_enlace_de_pago',
        descripcion='Le manda al cliente de UNA CONVERSACIÓN (también las regulares, fuera de la Zona) el enlace para '
                    'pagar en línea el total de su cotización, sin iniciar sesión, por el mismo canal del chat. Si el '
                    'cliente tiene un caso abierto en la Zona, no sale por aquí: te dice el caso para '
                    'enviar_pago_por_qr. Si al cliente le faltan datos (cédula, correo, dirección), sale igual: él '
                    'los pone en el enlace y paga; «faltan» dice cuáles. Pasa por los frenos de siempre («No '
                    'contactar», la ventana de 24 horas, el cliente de una vendedora que está trabajando) y no sale '
                    'dos veces. Gerencia tiene que tener encendido «Enlace de '
                    'pago para las vendedoras». NO confirma ningún pago.',
        parametros={
            'conversacion_id': {'type': 'integer', 'description': 'El id de la conversación (buscar_conversaciones).'},
            'orden_id': {'type': 'integer', 'description': 'Opcional: el id de la cotización. Sin él, la única que '
                                                           'tenga por pagar; si hay duda, te las lista.'},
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
        orden, para_escoger = self._enlace_que_cotizacion(conv, orden_id)
        if para_escoger:
            return para_escoger
        ya_dice = self.env['dcasa.enlace.pago']._entrega(orden)
        if entrega and ya_dice and entrega != ya_dice:
            raise BrianError(f'{orden.name} ya dice cómo se entrega ({ya_dice}) y cambiarla puede mover el total: '
                             'no lo hago desde aquí. Se cambia en la cotización.')
        entrega = None if ya_dice else entrega
        if conv.canal == CANAL_QR and not conv.ultimo_mensaje_cliente:
            raise BrianError('El cliente no ha escrito por este chat: no se empieza con un enlace de pago.')
        self._b_frenos_de_responder(conv, 'enlace de pago', None)
        resultado = Conv.enlace_de_pago(conv.id, orden.id, entrega=entrega, enviar=True)
        datos = {'conversacion_id': conv.id, 'canal': conv.canal, 'venta': resultado['orden'],
                 'enviado': bool(resultado.get('enviado')), 'programado': bool(resultado.get('programado')),
                 'ya_estaba': bool(resultado.get('ya_estaba')), 'faltan': resultado.get('faltan') or [],
                 'completa_el_cliente': bool(resultado.get('completa_cliente')),
                 'avisos': resultado.get('avisos') or []}
        if entrega:
            datos['entrega_puesta'] = entrega   # queda en la venta aunque el enlace no haya salido
        if resultado.get('confirmar'):
            return {**datos, 'nota': f'No salió: {resultado["confirmar"]} Lo confirma una persona en la pantalla.'}
        mensaje = self.env['dcasa.mensaje'].sudo().browse((resultado.get('mensaje') or {}).get('id')).exists()
        if not mensaje:
            datos['nota'] = ('Ese mismo enlace ya se le mandó hace un momento: no lo repetí.' if datos['ya_estaba']
                             else 'No salió nada: completa lo que dice «faltan».')
            return datos
        mensaje.with_context(**{CLAVE_SISTEMA: True}).write({CAMPO_IA: True})
        if mensaje.estado_envio == 'fallido':
            texto = self.env._('Se intentó mandarle el enlace de pago al cliente a pedido de %s, pero no salió.',
                               usuario.name)
        elif usuario._brian_es_agente():
            texto = self.env._('Un agente de IA (%s) le mandó el enlace de pago al cliente.', usuario.name)
        else:
            texto = self.env._('Brian le mandó el enlace de pago al cliente a pedido de %s.', usuario.name)
        conv._aviso(texto)
        datos.update(mensaje_id=mensaje.id, estado=mensaje.estado_envio, a_nombre_de=usuario.name,
                     programado=mensaje.estado_envio == 'programado', nota=NOTAS.get(
                         mensaje.estado_envio, 'Tú no confirmas pagos: lo hace el sistema o Caja.' + (
                             ' Los datos que faltan los pone el cliente en ese enlace.'
                             if datos['completa_el_cliente'] else '')))
        return datos

    def _enlace_que_cotizacion(self, conv, orden_id):
        """``(la cotización, None)`` o ``(None, la lista para que escoja quien llama)``."""
        Conv = self.env['dcasa.conversacion']
        if orden_id is None:
            ordenes = Conv._ordenes_para_enlace(conv)
            if not ordenes:
                raise BrianError('Este cliente no tiene ninguna cotización por pagar que puedas ver: ármala primero.')
            if len(ordenes) > 1 or ordenes.sudo().partner_id != conv.sudo().partner_id:
                return None, {'conversacion_id': conv.id, 'enviado': False,
                        'cotizaciones': [{**Conv._orden_para_enlace_como_dict(o), 'cliente': o.sudo().partner_id.name}
                                         for o in ordenes],
                        'nota': 'No mandé nada: hay varias por pagar, o la que hay está a nombre de otro contacto. '
                                'Confirma cuál es y vuelve a llamarme con su «orden_id».'}
            orden_id = ordenes.id
        orden = Conv._orden_del_chat(conv, orden_id)
        self._enlace_que_no_sea_de_la_zona(conv, orden)
        if self.env['dcasa.za.comprobante'].sudo().search_count(
                [('orden_id', '=', orden.id), ('estado', '=', 'pendiente')], limit=1):
            raise BrianError(f'Caja está revisando un comprobante de {orden.name}: no se le pide pagar otra vez.')
        return orden, None

    def _enlace_que_no_sea_de_la_zona(self, conv, orden):
        """El cliente que está en la Zona se cobra por la Zona, aunque escriba también por otro chat."""
        Caso = self.env['dcasa.za.caso']
        propio = orden.sudo().dcasa_za_caso_id
        caso = conv.sudo()._za_caso_abierto() or (propio if propio.abierto else Caso) \
            or Caso._za_caso_abierto_del_cliente(orden)
        if caso:
            raise BrianError(f'Este cliente está en la Zona de Ataque (caso {caso.id}): el enlace se manda con '
                             f'enviar_pago_por_qr, caso_id={caso.id}, orden_id={orden.id}, como=web.')
