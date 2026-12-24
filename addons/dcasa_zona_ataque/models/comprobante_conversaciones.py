"""«Mandar a Caja» en Conversaciones (diseños 1 y 5, 2026-12-22): el mismo comprobante y la misma bandeja de Caja que la
Zona, también con clientes que no tienen caso. Las reglas son las de ``dcasa.comprobante.reglas``; aquí solo está la
puerta:

* **Interruptor** ``dcasa.za.ajustes.caja_conversaciones``, **apagado de fábrica**. Es solo de Conversaciones: el
  botón de la Zona no lo mira. También enciende ahí «Mandar al chofer» (``dcasa_choferes``).
* **Quién.** La persona de la Zona, Gerencia y los administradores. Una vendedora no lo ve; un agente de IA, tampoco.
* **Qué.** Un mensaje del cliente de ESE chat y una venta de ese cliente que quien llama puede ver.
* **Si la venta es de un caso de la Zona** (o la persona de la Zona lo manda y el cliente tiene su caso abierto), va
  con su caso, con las mismas reglas. Si no, queda sin caso."""
from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import _entero
from odoo.exceptions import AccessError, UserError

from .ajustes import es_gerencia, es_persona
from .comprobante_reglas import ESTADOS_PARA_COBRAR

MAX_COMPROBANTES_DEL_CHAT = 50
MAX_ORDENES = 10


class ZaAjustesCajaConversaciones(models.Model):
    _inherit = 'dcasa.za.ajustes'

    caja_conversaciones = fields.Boolean(
        '«Mandar a Caja» y «Mandar al chofer» en Conversaciones', default=False, tracking=True,
        help='Encendido: la persona de la Zona, Gerencia y los administradores ven esos dos botones también en '
             'Conversaciones y en «Mis pedidos», con clientes que no tienen un caso de la Zona. Caja lo recibe en '
             '«Comprobantes de la Zona», que dice desde dónde lo mandaron. Las vendedoras no lo ven. La Zona no '
             'cambia: ahí siempre están. Apagado de fábrica; solo Gerencia y los administradores lo cambian.')

    def write(self, vals):
        if 'caja_conversaciones' in vals and not self.env.su and (
                self.env.user._brian_es_agente() or not es_gerencia(self.env.user)):
            raise AccessError(self.env._('Eso lo encienden solo Gerencia y los administradores.'))
        return super().write(vals)


class DcasaConversacionCaja(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.private
    @api.model
    def _caja_activa(self):
        """¿Quien llama tiene «Mandar a Caja» y «Mandar al chofer» en Conversaciones?"""
        usuario = self.env.user
        if not (es_persona(usuario) or es_gerencia(usuario)) or (usuario._brian_es_agente()
                                                                  and not es_persona(usuario)):
            return False
        return bool(self.env['dcasa.za.ajustes'].obtener().caja_conversaciones)

    @api.private
    @api.model
    def _caja_exigir(self):
        if not self._caja_activa():
            raise AccessError(self.env._(
                '«Mandar a Caja» desde Conversaciones está apagado o no es de tu rol. Lo enciende Gerencia en Ajustes '
                'de la Zona de Ataque.'))

    @api.private
    @api.model
    def _caja_mensaje(self, conv, mensaje_id):
        mensaje = self.env['dcasa.mensaje'].search([('id', '=', _entero(mensaje_id, 'mensaje_id', minimo=1)),
                                                    ('conversacion_id', '=', conv.id)])
        if not mensaje:
            raise UserError(self.env._('Ese mensaje no es de este chat.'))
        return mensaje

    @api.private
    @api.model
    def _caja_ordenes(self, conv):
        """Las ventas del cliente que quien pregunta puede ver y que todavía tienen algo por cobrar."""
        cliente = conv.partner_id.sudo().commercial_partner_id
        if not cliente:
            return self.env['sale.order']
        Reglas = self.env['dcasa.comprobante.reglas']
        return self.env['sale.order'].search([
            ('partner_id', 'child_of', cliente.id), ('state', 'in', ESTADOS_PARA_COBRAR), ('amount_total', '>', 0)],
            order='write_date desc, id desc', limit=MAX_ORDENES).filtered(lambda o: not Reglas._pagado_completo(o))

    @api.private
    @api.model
    def _caja_caso(self, conv, orden):
        """El caso de la Zona al que va el comprobante, o vacío."""
        orden = orden.sudo()
        if orden.dcasa_za_caso_id:
            return orden.dcasa_za_caso_id
        return self._za_caso_del_cliente(conv.partner_id.sudo()) if es_persona(self.env.user) \
            else self.env['dcasa.za.caso'].sudo()

    @api.private
    @api.model
    def _caja_mandar(self, conv, mensaje, orden, forma):
        """Lo manda por ``dcasa.comprobante.reglas``. Quien llama ya comprobó el rol, el chat y la venta."""
        usuario = self.env.user
        caso = self._caja_caso(conv, orden)
        if caso:
            Caso = self.env['dcasa.za.caso']
            caso = Caso._za_como(Caso._za_caso_para(caso.id, abierto=False, bloquear=True), usuario)
            if caso.abierto:
                caso._za_exigir_turno(usuario)
        entorno = caso.env if caso else self.sudo().env
        return entorno['dcasa.comprobante.reglas']._mandar(
            orden.with_env(entorno), mensaje.with_env(entorno), conv.with_env(entorno), forma, usuario,
            'conversaciones', caso or None)

    # ------------------------------------------------------------------
    # Lo que usa la pantalla
    # ------------------------------------------------------------------

    @api.model
    def ficha(self, conversacion_id):
        """La ficha del chat y ``caja``: ``{activa, ordenes[], comprobantes{mensaje_id: {estado, …}}}``."""
        datos = super().ficha(conversacion_id)
        datos['caja'] = {'activa': False}
        if self._caja_activa():
            conv = self._para_panel(conversacion_id)
            comprobantes = self.env['dcasa.za.comprobante'].sudo().search(
                [('mensaje_id.conversacion_id', '=', conv.id)], limit=MAX_COMPROBANTES_DEL_CHAT)
            datos['caja'] = {
                'activa': True,
                'ordenes': [self._orden_para_enlace_como_dict(o) for o in self._caja_ordenes(conv)],
                # El más nuevo de cada foto (vienen del más nuevo al más viejo).
                'comprobantes': {c.mensaje_id.id: {'estado': c.estado, 'nombre': c._nombre_del_estado(),
                                                   'orden': c.orden_id.name} for c in comprobantes.sorted('id')}}
        return datos

    @api.model
    def mandar_a_caja(self, conversacion_id, mensaje_id, orden_id, forma=None):
        """«Mandar a Caja» de la foto del comprobante. No confirma ningún pago: lo valida Caja."""
        self._caja_exigir()
        conv = self._para_panel(conversacion_id)
        mensaje = self._caja_mensaje(conv, mensaje_id)
        return self._caja_mandar(conv, mensaje, self._orden_del_chat(conv, orden_id), forma or None)

    @api.model
    def es_comprobante(self, conversacion_id, mensaje_id, es):
        """«No es un comprobante» (una cédula, por ejemplo) o «Sí es un comprobante». De las dos formas queda
        sensible."""
        self._caja_exigir()
        mensaje = self._caja_mensaje(self._para_panel(conversacion_id), mensaje_id)
        return self.env['dcasa.comprobante.reglas']._marcar(mensaje, es is True)
