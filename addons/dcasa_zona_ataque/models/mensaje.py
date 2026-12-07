"""Lo que escribe o recibe la Zona queda ESCONDIDO a la vendedora que tenía al cliente.

Cada mensaje nuevo de un chat de la Zona (el del QR, o el oficial de donde venía, desde el día del pase) nace con
``dcasa_za_oculto``. Una regla de registro (``security/za_security.xml``) le quita esos mensajes al equipo de ventas: la
vendedora ve su chat tal como estaba el día del pase y nada de lo posterior (ni lo de la Zona ni lo del cliente).
Gerencia,
la persona de la Zona y los agentes lo ven todo. Tampoco se copian a la ficha del cliente (el chatter lo leería).
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA

from .protegidos import CLAVE_ESCRIBIR_ZONA, ESCRIBIR_ZONA
from .reglas import GRUPOS_DE_LA_ZONA

_logger = logging.getLogger(__name__)


class DcasaMensaje(models.Model):
    _name = 'dcasa.mensaje'
    _inherit = ['dcasa.mensaje', 'dcasa.za.protegido']
    _za_protegidos = ('dcasa_za_oculto', 'dcasa_za_libre')

    dcasa_za_oculto = fields.Boolean(
        'Escondido a las vendedoras', readonly=True, copy=False, index='btree_not_null', groups=GRUPOS_DE_LA_ZONA,
        help='Lo escribió la Zona, o el cliente después del pase: la vendedora que tenía al cliente no lo ve.')

    dcasa_za_libre = fields.Boolean(
        'Texto libre de la Zona', readonly=True, copy=False, groups=GRUPOS_DE_LA_ZONA,
        help='Lo escribió la persona de la Zona o un agente (no es material de cierre: cotización, foto, pago, '
             'factura). Cuenta para el tope de mensajes sin respuesta.')

    def _za_marcar_libre(self):
        """Estos mensajes son texto libre de la Zona (cuentan para el tope de mensajes sin respuesta)."""
        pendientes = self.sudo().filtered(lambda m: not m.dcasa_za_libre)
        if pendientes:
            pendientes.with_context(**{CLAVE_SISTEMA: True}).write({'dcasa_za_libre': True})

    @api.model
    def _crear_si_no_existe(self, valores):
        conv = self.env['dcasa.conversacion'].sudo().browse(valores.get('conversacion_id'))
        caso = conv.dcasa_za_caso_id
        if caso and caso.abierto:
            ts = valores.get('ts') or fields.Datetime.now()
            if conv.dcasa_za_oculta or (conv.dcasa_za_corte and ts >= conv.dcasa_za_corte):
                valores = dict(valores, dcasa_za_oculto=True)
        # (con la llave del sistema: lo que el servidor esconde no lo descarta la guarda de los campos de la Zona)
        mensaje, creado = super(DcasaMensaje, self.with_context(**{CLAVE_ESCRIBIR_ZONA: ESCRIBIR_ZONA}))\
            ._crear_si_no_existe(valores)
        if creado and mensaje.dcasa_za_oculto and not conv.dcasa_za_hay_ocultos:
            conv.write({'dcasa_za_hay_ocultos': True})
        return mensaje, creado

    def _publicar_en_chatter(self):
        """Lo escondido no se copia a la ficha del cliente: ahí lo leería quien no debe."""
        if self.sudo().dcasa_za_oculto:
            return
        return super()._publicar_en_chatter()

    @api.model
    def _cron_reintentar_envios(self):
        """Antes de reintentar lo «por enviar», lo de un chat de la Zona vuelve a pasar los frenos (el botón rojo, «No
        contactar», el caso): si ya no debe salir, queda «fallido» con el porqué y se avisa. Nunca falla por uno."""
        for mensaje in self.sudo().search([
                ('estado_envio', '=', 'por_enviar'), ('tipo', '=', 'mensaje'), ('origen', '=', 'odoo'),
                ('conversacion_id.dcasa_za_caso_id', '!=', False)], limit=200):
            try:
                with self.env.cr.savepoint():
                    mensaje._za_frenar_el_reintento()
            except Exception:   # noqa: BLE001 — un mensaje raro no deja sin revisar a los demás
                _logger.exception('Zona de Ataque: no pude revisar el reintento del mensaje %s', mensaje.id)
        return super()._cron_reintentar_envios()

    def _za_frenar_el_reintento(self):
        self.ensure_one()
        chat = self.conversacion_id.sudo()
        motivo = chat._za_por_que_ya_no_sale(self, reintento=True)
        if not motivo:
            return False
        self.with_context(**{CLAVE_SISTEMA: True}).sudo().write({
            'estado_envio': 'fallido', 'error_envio': motivo[:200]})
        caso = chat.dcasa_za_caso_id
        self.env['dcasa.za.evento']._anotar(caso, 'bloqueo', 'sistema', self.env._(
            'Un mensaje que no había salido ya no se reintenta: %s.', motivo), self.usuario_id or None)
        chat._avisar_por_telegram(
            self.env._('⏸️ Un mensaje que no había salido ya no se manda: %(motivo)s. El cliente no lo recibió.',
                       motivo=motivo), usuarios=self.usuario_id)
        return True

    def _enviar(self):
        """Después de enviar lo que escribió una persona de la Zona por el QR, Juan calla el tiempo PROPIO de la
        Zona: el Worker pausa a Juan los minutos de Ajustes de Juan en cada envío de vendedora (120), así que Odoo le
        dice enseguida el estado y hasta cuándo (``POST /odoo/estado``, ``pausada_hasta``). Nunca hace fallar el
        envío."""
        salieron = super()._enviar()
        chats = self.exists().sudo().filtered(
            lambda m: m.autor == 'vendedora' and m.tipo == 'mensaje' and m.estado_envio == 'enviado').conversacion_id
        for chat in chats:
            if chat._za_chat_qr():
                chat._za_seguro('avisarle al Worker hasta cuándo calla Juan', chat._avisar_estado_al_worker)
        return salieron
