"""«🔗 Enlace de pago» para las vendedoras de tienda en «Conversaciones» (decisión de la dueña, 2026-12-21).

Hasta hoy el enlace de pago era solo de la Zona de Ataque (``enlace_pago.py``). La dueña lo abre también a las
vendedoras, en su panel de siempre, detrás de un interruptor **apagado de fábrica**: Ajustes de la Zona de Ataque ›
«Enlace de pago para las vendedoras» (``dcasa.za.ajustes.enlace_pago_vendedoras``). Lo cambian solo Gerencia y los
administradores (los permisos del modelo de ajustes); la persona y el agente de la Zona solo lo leen.

Las reglas son LAS MISMAS que en la Zona (``dcasa.enlace.pago``): los cinco datos del cliente completos, cobra el 100 %
y nunca un abono, pregunta si es envío o retiro y nunca inventa ni rellena un dato. Lo propio de esta puerta:

* el servidor manda: con el interruptor apagado, la llamada se rechaza (no basta con esconder el botón);
* la conversación pasa por los permisos del panel (``_para_panel``) y por la regla del cliente de otra vendedora
  (``_exigir_confirmacion_para_tomar``: el cliente que atiende otra, activa, no se toca sin confirmarlo);
* la venta tiene que ser del cliente del chat (su ficha o su empresa) y la vendedora tiene que poder verla (las reglas
  de registro de Ventas: las suyas y las sin vendedora);
* «Enviar al cliente» sale por el canal del chat por la MISMA ruta que una respuesta normal del panel
  (``enviar_respuesta``: el QR o el WhatsApp oficial, con su ventana de 24 h, el ritmo del QR y el «¿lo tomas tú?» del
  cliente de otra vendedora);
* cada enlace que sale queda en el libro de la Zona (``dcasa.za.evento``, sin caso y con el cliente), como en la Zona;
* NO toca la comisión ni la atribución: la venta no se marca de la Zona (``dcasa_za_caso_id`` queda como estaba), así
  que si el cliente paga con el enlace de una vendedora cuenta como una venta normal de ella.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import ritmo_qr as RQ
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import _entero
from odoo.exceptions import AccessError, UserError

from .cierre_api import ESTADOS_PARA_COBRAR

MAX_ORDENES_DEL_ENLACE = 10
# Dos toques seguidos de «Enviar al cliente» no mandan el mismo enlace dos veces.
REPETIDO_SI_SALIO_HACE = timedelta(minutes=10)


class ZaAjustesEnlacePagoVendedoras(models.Model):
    _inherit = 'dcasa.za.ajustes'

    enlace_pago_vendedoras = fields.Boolean(
        'Enlace de pago para las vendedoras', default=False, tracking=True,
        help='Encendido: las vendedoras de tienda ven «🔗 Enlace de pago» en la caja de respuesta de Conversaciones y '
             'pueden sacarle al cliente de SU chat el enlace para pagar el total de su cotización en línea, sin crear '
             'cuenta. Las reglas son las mismas de la Zona: hacen falta los cinco datos del cliente, cobra el total '
             '(nunca un abono) y pregunta si es envío o retiro. La venta sigue siendo de la vendedora. Apagado de '
             'fábrica; solo Gerencia y los administradores lo cambian.')


class DcasaConversacionEnlacePago(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.private
    @api.model
    def _enlace_pago_encendido(self):
        return bool(self.env['dcasa.za.ajustes'].obtener().enlace_pago_vendedoras)

    @api.private
    @api.model
    def _exigir_enlace_pago_encendido(self):
        if not self._enlace_pago_encendido():
            raise AccessError(self.env._(
                'El enlace de pago desde Conversaciones está apagado. Lo enciende Gerencia en Ajustes de la Zona de '
                'Ataque › «Enlace de pago para las vendedoras».'))

    @api.private
    @api.model
    def _ordenes_para_enlace(self, conv):
        """Las ventas del cliente del chat que se pueden cobrar con el enlace, como las ve quien pregunta (sin sudo: la
        vendedora, las suyas y las sin vendedora): sin pagar, con algo que cobrar, la más reciente primero."""
        partner = conv.partner_id.sudo()
        if not partner:
            return self.env['sale.order']
        ordenes = self.env['sale.order'].search([
            ('partner_id', 'child_of', partner.commercial_partner_id.id), ('state', 'in', ESTADOS_PARA_COBRAR),
            ('amount_total', '>', 0)], order='write_date desc, id desc', limit=MAX_ORDENES_DEL_ENLACE)
        Caso = self.env['dcasa.za.caso']
        return ordenes.filtered(lambda o: not Caso._za_pago_confirmado(o) and not o.sudo().transaction_ids.filtered(
            lambda t: t.state in ('done', 'authorized')))

    @api.private
    @api.model
    def _orden_para_enlace_como_dict(self, orden):
        orden = orden.sudo()
        return {'id': orden.id, 'numero': orden.name, 'estado': orden.state, 'total': round(orden.amount_total, 2)}

    @api.private
    @api.model
    def _orden_del_chat(self, conv, orden_id):
        """La venta ``orden_id`` si es del cliente de ESTE chat y quien llama puede verla; si no, un error claro."""
        orden_id = _entero(orden_id, 'orden_id', minimo=1)
        orden = self.env['sale.order'].browse(orden_id).exists()
        if not orden:
            raise UserError(self.env._('Esa venta ya no existe.'))
        cliente = conv.partner_id.sudo().commercial_partner_id
        if not cliente or orden.sudo().partner_id.commercial_partner_id != cliente:
            raise UserError(self.env._('Esa venta no es del cliente de esta conversación.'))
        try:
            orden.check_access('read')
        except AccessError:
            raise AccessError(self.env._('Esa venta es de otra vendedora: no le puedes sacar el enlace de pago.')) \
                from None
        return orden

    @api.private
    @api.model
    def _anotar_enlace(self, conv, orden, detalle):
        """El mismo libro de la Zona (``dcasa.za.evento``), sin caso: quién, cuándo, de qué venta y desde qué chat."""
        self.env['dcasa.za.evento']._anotar(
            None, 'nota', 'pantalla', detalle, self.env.user, cliente=orden.sudo().partner_id,
            datos={'orden_id': orden.id, 'conversacion_id': conv.id, 'desde': 'conversaciones'})

    @api.private
    @api.model
    def _enlace_ya_salio(self, conv, texto):
        return bool(self.env['dcasa.mensaje'].sudo().search_count([
            ('conversacion_id', '=', conv.id), ('direccion', '=', 'saliente'), ('texto', '=', texto),
            ('estado_envio', '!=', 'fallido'),
            ('create_date', '>=', fields.Datetime.now() - REPETIDO_SI_SALIO_HACE)], limit=1))

    # ------------------------------------------------------------------
    # Lo que usa la pantalla
    # ------------------------------------------------------------------

    @api.model
    def iniciar_panel(self):
        datos = super().iniciar_panel()
        datos['enlace_pago'] = self._enlace_pago_encendido()
        return datos

    @api.model
    def ficha(self, conversacion_id):
        """La ficha del chat y, con el interruptor encendido, las ventas del cliente a las que se les puede sacar el
        enlace (el botón «🔗 Enlace de pago» solo se ve si hay alguna)."""
        datos = super().ficha(conversacion_id)
        if self._enlace_pago_encendido():
            conv = self._para_panel(conversacion_id)
            datos['enlace_pago'] = {'activo': True, 'ordenes': [
                self._orden_para_enlace_como_dict(o) for o in self._ordenes_para_enlace(conv)]}
        else:
            datos['enlace_pago'] = {'activo': False, 'ordenes': []}
        return datos

    @api.model
    def enlace_de_pago(self, conversacion_id, orden_id, entrega=None, enviar=False, tomar_de=None, confirmado=False):
        """«🔗 Enlace de pago» de Conversaciones. La misma forma que ``za_enlace_de_pago`` de la Zona::

            {listo, faltan, enlace, total, orden, partner_id, retiro, entrega, falta_entrega, avisos, cobra,
             enviado, programado, programado_para, ya_estaba, confirmar}

        * ``listo`` falso: ``faltan`` dice, una por una, lo que le falta a la ficha del cliente; no se manda nada ni se
          toca el cobro de la venta. ``falta_entrega``: solo falta contestar «¿envío o retiro?» (``entrega='retiro'`` o
          ``'domicilio'``).
        * ``listo`` verdadero: la venta queda para pagarse COMPLETA en línea y ``enlace`` es lo que se copia o se manda.
        * ``enviar=True``: además sale por el canal del chat, como una respuesta del panel (``enviar_respuesta``; trae
          ``mensaje`` y ``conversacion``).
        * ``confirmar``: va a una zona sin tarifa: no salió nada (tampoco para copiar) y se vuelve a llamar con
          ``confirmado=True`` cuando la persona leyó el aviso.
        * ``tomar_de``: como en ``enviar_respuesta``: el cliente que atiende otra vendedora activa no se toca (ni para
          sacarle el enlace) sin que quien llama lo haya confirmado contra ella (``ClienteDeOtraVendedora``).
        """
        self._exigir_enlace_pago_encendido()
        conv = self._para_panel(conversacion_id, escritura=bool(enviar or entrega))
        # El cliente que atiende otra vendedora (que está trabajando) no se toca sin confirmarlo, como al escribirle.
        conv._exigir_confirmacion_para_tomar(self.env.user, tomar_de)
        orden = self._orden_del_chat(conv, orden_id)
        if orden.state not in ESTADOS_PARA_COBRAR:
            raise UserError(self.env._('La venta %s está cancelada o cerrada: no se le saca enlace de pago.',
                                       orden.name))
        Reglas = self.env['dcasa.enlace.pago']
        Reglas._exigir_cobrable(orden)
        if entrega:
            orden.check_access('write')
            Reglas._decir_entrega(orden, entrega)
            Reglas._exigir_cobrable(orden)   # sin el envío, ¿queda algo que cobrar?
        faltan = Reglas._datos_que_faltan(orden)
        respuesta = {'orden': self._orden_para_enlace_como_dict(orden), **Reglas._respuesta(orden)}
        if faltan:
            # Con «El cliente puede completar sus datos» (compra_cliente.py), el enlace para que los ponga él.
            return self._enlace_que_completa(conv, orden, respuesta, enviar=enviar, confirmado=confirmado is True,
                                             tomar_de=tomar_de) or {
                **respuesta, 'listo': False, 'faltan': faltan, 'enlace': None}
        if confirmado is True:
            self.env['dcasa.envio.reglas']._confirmar_aparte(orden, self.env.user)
        if orden._dcasa_aparte_por_confirmar() or (enviar and confirmado is not True):
            sin_tarifa = Reglas._aviso_sin_tarifa(orden)
            if sin_tarifa:
                return {**respuesta, 'listo': True, 'faltan': [], 'enlace': None, 'confirmar': sin_tarifa}
        if not enviar:
            enlace = Reglas._url_de_pago(orden)
            self._anotar_enlace(conv, orden, self.env._('Sacó el enlace de pago de %s desde Conversaciones.',
                                                        orden.name))
            return {**respuesta, 'listo': True, 'faltan': [], 'enlace': enlace}
        # El mismo texto que manda la Zona con «Enviar al cliente» (``_za_texto_de_pago`` con la forma «web»).
        texto, esencial = self.env['dcasa.za.caso']._za_texto_de_pago(orden, 'web')
        self.env['dcasa.envio.reglas']._tiene_el_enlace(orden)
        if self._enlace_ya_salio(conv, texto):
            return {**respuesta, 'listo': True, 'faltan': [], 'enlace': esencial[0], 'ya_estaba': True}
        enviado = self.with_context(**RQ.con_material()).enviar_respuesta(conv.id, texto, tomar_de=tomar_de)
        orden.sudo().message_post(body=self.env._(
            'Enlace de pago (total) mandado por %(quien)s por %(canal)s, desde Conversaciones.',
            quien=self.env.user.name, canal=conv.canal), subtype_xmlid='mail.mt_note')
        self._anotar_enlace(conv, orden, self.env._('Le mandó el enlace de pago de %s desde Conversaciones.',
                                                    orden.name))
        return {**respuesta, 'listo': True, 'faltan': [], 'enlace': esencial[0],
                'enviado': bool(enviado.get('enviado')), 'programado': bool(enviado.get('programado')),
                'mensaje': enviado.get('mensaje'), 'conversacion': enviado.get('conversacion')}
