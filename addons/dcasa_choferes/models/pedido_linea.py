"""La línea del pedido arriba del chat, con el paso de «Mis pedidos» y sus botones (2026-12-22).

``dcasa_zona_ataque/models/pedido_linea.py`` pinta la tira. Aquí se hereda para que el paso salga de
``dcasa.mis.pedidos._pasos``, la misma función de «Mis pedidos»: las dos pantallas no pueden decir cosas distintas. El
botón (``_accion_de``) también es el de «Mis pedidos» y lo hace el mismo código (``_hacer``); cada puerta solo revisa
quién llama y de quién es la venta:

* ``dcasa.za.caso.za_pedido_accion(caso_id, orden_id, accion, datos)`` — la Zona;
* ``dcasa.conversacion.pedido_accion(conversacion_id, orden_id, accion, datos, tomar_de)`` — Conversaciones. «Mandar al
  chofer» ahí va detrás del mismo interruptor que «Mandar a Caja» (``dcasa.za.ajustes.caja_conversaciones``)."""
from odoo import api, models
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import _entero
from odoo.addons.dcasa_zona_ataque.models.ajustes import es_gerencia, es_persona
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from ..motor import mis_pedidos as motor
from .mis_pedidos_paso import CONFIRMADAS

# Lo que hace el botón de la línea. «Mandar a Caja» no: ese botón sale en la foto del comprobante.
ACCIONES_DE_LA_LINEA = ('otra_foto', 'entrega', 'chofer', 'reofrecer', 'recibido', 'entregado')
# Lo que mueve mercancía hacia un chofer: en Conversaciones, con su interruptor.
DEL_CHOFER = ('chofer', 'reofrecer')


class PedidoLinea(models.AbstractModel):
    _inherit = 'dcasa.pedido.linea'

    @api.private
    @api.model
    def _pasos_de(self, ordenes):
        Mis = self.env['dcasa.mis.pedidos']
        ordenes = ordenes.sudo()
        # Una cotización es un pedido cuando el cliente mandó su comprobante (la misma regla de «Mis pedidos»). Antes de
        # eso, lo único que se sabe es que falta el pago.
        pedidos = self.env['sale.order'].sudo().search(
            Mis._dominio_es_pedido() & Domain('id', 'in', ordenes.ids)) if ordenes else ordenes
        pasos = Mis._pasos(pedidos) if pedidos else {}
        for orden in ordenes - pedidos:
            pasos[orden.id] = {'paso': 'pago', 'detalle': '', 'cuando': None, 'pago': '',
                               'entrega': self.env['dcasa.chofer.entrega'], 'caso': orden.dcasa_za_caso_id}
        for dato in pasos.values():
            dato['pago'] = '' if dato['pago'] == 'sin_pago' else dato['pago']
        return pasos

    @api.private
    @api.model
    def _con_chofer(self):
        return True

    @api.private
    @api.model
    def _prioridad(self, paso):
        return motor.orden(paso)

    @api.private
    @api.model
    def _motivo(self, paso):
        return motor.motivo(paso['paso'], paso['detalle']) if motor.es_problema(paso['paso']) else ''

    @api.private
    @api.model
    def _accion_de(self, orden, paso, usuario, en):
        Mis = self.env['dcasa.mis.pedidos']
        if not (es_persona(usuario) or es_gerencia(usuario)):
            return None
        texto, accion = Mis._boton(paso, orden, Mis._permisos(usuario))
        if accion not in ACCIONES_DE_LA_LINEA:
            return None
        if en == 'conversaciones' and accion in DEL_CHOFER and not self.env['dcasa.conversacion']._caja_activa():
            return None
        if accion == 'entrega':
            if orden.state not in CONFIRMADAS:
                return None                 # la cotización se decide en «¿Cómo se entrega?», al lado
            texto = self.env._('Retira en la tienda')
        return {'clave': accion, 'texto': texto}

    @api.private
    @api.model
    def _hacer_la_accion(self, orden, accion, usuario, en, **quien):
        """Vuelve a mirar el paso y hace la acción que la línea ofrece AHORA (si cambió, se dice)."""
        paso = self._pasos_de(orden)[orden.id]
        ofrece = self._accion_de(orden, paso, usuario, en)
        if not ofrece or ofrece['clave'] != accion:
            raise UserError(self.env._('Este pedido cambió mientras lo mirabas. Vuelve a mirar la línea del pedido.'))
        return self.env['dcasa.mis.pedidos']._hacer(orden.sudo(), accion, paso, usuario, **quien)


class ZaCasoPedidoAccion(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def za_pedido_accion(self, caso_id, orden_id, accion, datos=None):
        """El botón de la línea del pedido en la Zona. Devuelve ``{mensaje, avisos}``."""
        usuario = self._za_quien(permitir_agente=False, escribe=True)
        caso = self._za_caso_para(caso_id, abierto=False)
        orden = self._za_orden_del_caso(caso, orden_id)
        return self.env['dcasa.pedido.linea']._hacer_la_accion(orden, accion, usuario, 'zona', datos=datos, caso=caso)


class DcasaConversacionPedidoAccion(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def pedido_accion(self, conversacion_id, orden_id, accion, datos=None, tomar_de=None):
        """El botón de la línea del pedido en Conversaciones, también sin caso de la Zona. Solo la persona de la Zona,
        Gerencia y los administradores. Devuelve ``{mensaje, avisos}``."""
        usuario = self.env.user
        if not self._envio_del_equipo() or (usuario._brian_es_agente() and not es_persona(usuario)):
            raise AccessError(self.env._('Eso lo hacen la persona de la Zona de Ataque y Gerencia.'))
        conv = self._para_panel(conversacion_id)
        orden = self._orden_del_chat(conv, _entero(orden_id, 'orden_id', minimo=1))
        return self.env['dcasa.pedido.linea']._hacer_la_accion(
            orden, accion, usuario, 'conversaciones', datos=datos, conversacion=conv, tomar_de=tomar_de)
