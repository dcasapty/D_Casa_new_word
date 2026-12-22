"""«🚚 Envío» y «🚚 ¿Cómo se entrega?» en Conversaciones (aprobado por la dueña el 2026-12-22): la MISMA herramienta de
la Zona, también con clientes que no tienen caso. Las reglas y los precios son los de ``dcasa.envio.reglas``; aquí solo
está la puerta:

* **Quién.** La persona de la Zona, Gerencia y los administradores, siempre. Las vendedoras de tienda, solo con el
  interruptor «Envío en el chat para las vendedoras» (``dcasa.za.ajustes.envio_vendedoras``, **apagado de fábrica**;
  lo cambian Gerencia y los administradores). Apagado, no ven nada nuevo y el servidor rechaza sus llamadas.
* **Qué chat.** Una vendedora, solo los suyos (los que tiene asignados). El de otra, o el que atiende el asistente, lo
  toma primero con «Atender».
* **Qué cotización.** Del cliente del chat y que quien llama pueda ver y cambiar (las reglas de registro de Ventas).
* **Por dónde sale.** El enlace del mapa, por ``enviar_respuesta``, como cualquier respuesta del panel. No lleva la
  conversación: Juan no le contesta solo al cliente cuando marca su casa; sale la tarjeta en el chat.

``ficha()`` trae ``envio`` (lo de «¿Cómo se entrega?») e ``hilo()`` pone ``ubicacion`` en el mensaje que la tenga."""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import ritmo_qr as RQ
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import _entero
from odoo.exceptions import AccessError, UserError

from .ajustes import es_gerencia, es_persona
from .caja_api import MAX_LUGARES, MAX_TEXTO_LUGAR
from .envio_ubicacion import frase_del_enlace

_logger = logging.getLogger(__name__)

SIN_ENVIO = {'activo': False}


class ZaAjustesEnvioVendedoras(models.Model):
    _inherit = 'dcasa.za.ajustes'

    envio_vendedoras = fields.Boolean(
        'Envío en el chat para las vendedoras', default=False, tracking=True,
        help='Encendido: las vendedoras de tienda ven en Conversaciones «🚚 Envío» (escribir el lugar, pedirle la '
             'ubicación al cliente o pegar su enlace), «¿Cómo se entrega?» y la tarjeta con el precio cuando el '
             'cliente manda su ubicación, en SUS chats. Los precios son los de la tabla de envíos. La persona de la '
             'Zona, Gerencia y los administradores lo tienen siempre. Apagado de fábrica; solo Gerencia y los '
             'administradores lo cambian.')


class DcasaConversacionEnvio(models.Model):
    _inherit = 'dcasa.conversacion'

    # ------------------------------------------------------------------
    # La puerta
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _envio_del_equipo(self):
        """¿Quien llama lo tiene siempre? La persona de la Zona, Gerencia y los administradores."""
        return es_persona(self.env.user) or es_gerencia(self.env.user)

    @api.private
    @api.model
    def _envio_activo(self):
        """¿Quien llama tiene «🚚 Envío» en Conversaciones? Un agente de IA no: usa sus herramientas del MCP."""
        if self._envio_del_equipo():
            return True
        return not self.env.user._brian_es_agente() and bool(self.env['dcasa.za.ajustes'].obtener().envio_vendedoras)

    @api.private
    def _envio_es_su_chat(self):
        self.ensure_one()
        return self._envio_del_equipo() or self.sudo().asignada_a == self.env.user

    @api.private
    @api.model
    def _envio_chat(self, conversacion_id, escritura=False):
        """El chat pedido, si quien llama puede usar «🚚 Envío» en él; si no, un error claro."""
        self._exigir_vendedora()
        if not self._envio_activo():
            raise AccessError(self.env._(
                '«🚚 Envío» en Conversaciones está apagado para las vendedoras. Lo enciende Gerencia en Ajustes de la '
                'Zona de Ataque › «Envío en el chat para las vendedoras».'))
        conv = self._para_panel(conversacion_id, escritura=escritura)
        if not conv._envio_es_su_chat():
            raise AccessError(self.env._('Este chat no es tuyo: tócale «Atender» para tomarlo y vuelve a intentarlo.'))
        if not conv.partner_id:
            raise UserError(self.env._('Esta conversación todavía no tiene un cliente.'))
        return conv

    @api.private
    @api.model
    def _envio_ordenes(self, conv):
        """Las cotizaciones abiertas del cliente, como las ve quien pregunta (sin sudo), con algo adentro."""
        return self._cotizaciones_abiertas(conv).filtered('order_line')

    @api.private
    @api.model
    def _envio_orden(self, conv, orden_id):
        """La cotización ``orden_id`` si es del cliente de este chat y quien llama puede cambiarla."""
        orden = self._orden_del_chat(conv, orden_id)
        try:
            orden.check_access('write')
        except AccessError:
            raise AccessError(self.env._('Esa venta es de otra vendedora: no la puedes cambiar.')) from None
        return orden

    @api.private
    @api.model
    def _envio_reglas(self):
        return self.env['dcasa.envio.reglas'].sudo()

    @api.private
    @api.model
    def _envio_destino(self, conv):
        """La ficha con el punto más reciente: la del cliente o la de entrega de sus cotizaciones (si es suya)."""
        cliente = conv.partner_id.sudo()
        entregas = self._envio_ordenes(conv).sudo().partner_shipping_id.filtered(
            lambda f: f.commercial_partner_id == cliente.commercial_partner_id)
        return self._envio_reglas()._destino(cliente | entregas)

    @api.private
    @api.model
    def _envio_anotar(self, conv, orden, detalle):
        """En el libro de la Zona, como el enlace de pago: quién, cuándo, de qué venta y desde qué chat."""
        self.env['dcasa.za.evento']._anotar(
            None, 'nota', 'pantalla', detalle, self.env.user, cliente=conv.partner_id.sudo(),
            datos={'orden_id': orden.id if orden else None, 'conversacion_id': conv.id, 'desde': 'conversaciones'})

    @api.private
    @api.model
    def _envio_cambiada(self, conv, orden, resultado):
        datos = resultado['orden']
        self._envio_anotar(conv, orden, self.env._('Entrega de %(n)s desde Conversaciones: %(como)s.', n=orden.name,
                           como=' · '.join(p for p in (datos['nombre'], datos['zona'], datos['precio_texto']) if p)))
        return resultado

    # ------------------------------------------------------------------
    # Lo que ve la pantalla
    # ------------------------------------------------------------------

    @api.model
    def ficha(self, conversacion_id):
        """La ficha del chat y ``envio``: lo de «¿Cómo se entrega?» (o ``{activo: False}``: no se pinta nada)."""
        datos = super().ficha(conversacion_id)
        datos['envio'] = SIN_ENVIO
        if self._envio_activo():
            conv = self._para_panel(conversacion_id)
            if conv.partner_id and conv._envio_es_su_chat():
                datos['envio'] = {'activo': True, 'puede': True, **self._envio_reglas()._panel(
                    conv.partner_id.sudo(), self._envio_ordenes(conv))}
        return datos

    @api.model
    def hilo(self, conversacion_id, antes_de_id=None, limite=None):
        """Lo de siempre y, en el mensaje que la tenga, ``ubicacion``: la tarjeta «📍 zona · Envío $X»."""
        extra = {'limite': limite} if limite is not None else {}
        datos = super().hilo(conversacion_id, antes_de_id=antes_de_id, **extra)
        if not self._envio_activo():
            return datos
        conv = self._para_panel(conversacion_id)
        if not conv._envio_es_su_chat():
            return datos
        try:
            tarjetas = self.env['dcasa.envio.tarjeta']._por_mensaje(
                [m['id'] for m in datos['mensajes']], self._envio_ordenes(conv), True,
                self._envio_reglas()._ventas_sin_entregar(conv.partner_id))
            for mensaje in datos['mensajes']:
                if mensaje['id'] in tarjetas:
                    mensaje['ubicacion'] = tarjetas[mensaje['id']]
        except Exception:   # noqa: BLE001 — el chat nunca depende de la tarjeta
            _logger.exception('Envío: no se pudieron poner las tarjetas de la ubicación del chat %s.', conv.id)
        return datos

    @api.model
    def envio_ubicacion(self, conversacion_id):
        """El punto del cliente, sus cotizaciones y si se le pidió la ubicación (lo mismo que ``za_envio_ubicacion``).
        Solo lee."""
        conv = self._envio_chat(conversacion_id)
        return self._envio_ubicacion_como_dict(conv)

    @api.private
    @api.model
    def _envio_ubicacion_como_dict(self, conv):
        Reglas = self._envio_reglas()
        enlace = self.env['dcasa.envio.tarjeta'].sudo().search([
            ('partner_id', 'child_of', conv.partner_id.sudo().commercial_partner_id.id), ('pedida', '=', True)],
            limit=1).enlace_id
        panel = Reglas._panel(conv.partner_id.sudo(), self._envio_ordenes(conv))
        return {**Reglas._ubicacion_como_dict(self._envio_destino(conv), enlace), 'ordenes': panel['ordenes'],
                'casa': panel['casa'], 'puede_agregar': bool(panel['ordenes']), 'entrega': None}

    @api.model
    def envio_buscar(self, conversacion_id, texto, limite=8):
        """Busca el lugar como lo dice el cliente en la calculadora de envíos. Solo lee."""
        self._envio_chat(conversacion_id)
        if not isinstance(texto, str):
            raise UserError(self.env._('Escribe a dónde va el envío.'))
        limite = _entero(limite, 'limite', minimo=1, maximo=MAX_LUGARES)
        return self.env['dcasa.envio.lugar'].sudo().buscar_para_cotizar(texto[:MAX_TEXTO_LUGAR], limite=limite)

    @api.model
    def envio_precio(self, conversacion_id, lugar_id=None):
        """El precio del envío a ``lugar_id`` o, sin él, al punto del cliente («Calcular con su ubicación»), con el
        texto para el cliente. No manda nada."""
        conv = self._envio_chat(conversacion_id)
        Reglas = self._envio_reglas()
        if lugar_id is None:
            lugar_id = Reglas._lugar_del_punto(self._envio_destino(conv)).id
        return {**Reglas._cifras(_entero(lugar_id, 'lugar_id', minimo=1)),
                'puede_agregar': bool(self._envio_ordenes(conv)), 'ubicacion': self._envio_ubicacion_como_dict(conv)}

    # ------------------------------------------------------------------
    # Lo que hacen los botones
    # ------------------------------------------------------------------

    @api.model
    def envio_poner_entrega(self, conversacion_id, orden_id, opcion, lugar_id=None, monto=None, misma_casa=False,
                            con_ubicacion=False):
        """La respuesta a «¿Cómo se entrega?» (``dcasa.envio.reglas._decidir``): a domicilio (``lugar_id`` escrito, la
        ``misma_casa`` de su compra anterior o ``con_ubicacion``: su punto), Ferguson, Uno Express (con ``monto`` si ya
        se sabe) o retiro. No le manda nada al cliente."""
        conv = self._envio_chat(conversacion_id, escritura=True)
        orden = self._envio_orden(conv, orden_id)
        Reglas = self._envio_reglas()
        destino = self._envio_destino(conv)
        if con_ubicacion is True:
            Reglas._lugar_del_punto(destino)     # sin punto, el error dice qué hacer
        else:
            destino = Reglas._punto_de_hoy(destino)
        resultado = Reglas._decidir(
            orden, opcion, ficha=destino, lugar_id=_entero(lugar_id, 'lugar_id', minimo=1, permitir_nulo=True),
            monto=monto, misma_casa=misma_casa is True, forzar=con_ubicacion is True)
        return self._envio_cambiada(conv, orden, resultado)

    @api.model
    def envio_sumar_ubicacion(self, conversacion_id, tarjeta_id, orden_id):
        """«Sumar a la cotización» de la tarjeta del chat. No le manda nada al cliente."""
        conv = self._envio_chat(conversacion_id, escritura=True)
        orden = self._envio_orden(conv, orden_id)
        tarjeta = self.env['dcasa.envio.tarjeta'].sudo().browse(_entero(tarjeta_id, 'tarjeta_id', minimo=1)).exists()
        if not tarjeta or tarjeta.conversacion_id != conv.sudo():
            raise UserError(self.env._('Esa ubicación no es de este chat.'))
        resultado = tarjeta._sumar_a(orden)
        return resultado if resultado['ya_estaba'] else self._envio_cambiada(conv, orden, resultado)

    @api.model
    def envio_pedir_ubicacion(self, conversacion_id, orden_id=None, tomar_de=None):
        """«Pedir ubicación al cliente»: el enlace del mapa de un solo uso (el de Juan) sale como una respuesta del
        panel. Con ``orden_id``, el envío se suma solo a esa cotización cuando el cliente marque su casa en él.
        Devuelve ``{enviado, ya_estaba, mensaje, conversacion, ubicacion}``."""
        conv = self._envio_chat(conversacion_id, escritura=True)
        conv._exigir_confirmacion_para_tomar(self.env.user, tomar_de)
        orden = self._envio_orden(conv, orden_id) if orden_id is not None else None
        Tarjeta = self.env['dcasa.envio.tarjeta']
        destino = self._envio_destino(conv)
        if Tarjeta._reciente(destino):
            return {'enviado': True, 'ya_estaba': True, 'ubicacion': self._envio_ubicacion_como_dict(conv)}
        tarjeta, url = Tarjeta._pedir(destino, self.env.user, orden=orden.sudo() if orden else None,
                                      caso=self._za_caso_del_cliente(conv.partner_id.sudo()))
        enviado = self.with_context(**RQ.con_material()).enviar_respuesta(conv.id, frase_del_enlace(url),
                                                                          tomar_de=tomar_de)
        tarjeta._ligar((enviado.get('mensaje') or {}).get('id'), conv.id)
        self._envio_anotar(conv, orden, self.env._('Le pidió su ubicación con el enlace del mapa desde Conversaciones '
                                                   '(vence en 24 horas).'))
        return {'enviado': bool(enviado.get('enviado')), 'ya_estaba': False, 'mensaje': enviado.get('mensaje'),
                'conversacion': enviado.get('conversacion'), 'ubicacion': self._envio_ubicacion_como_dict(conv)}

    @api.model
    def envio_poner_ubicacion(self, conversacion_id, texto, referencia=None):
        """Guarda como punto del cliente el enlace de Google Maps o Waze (o las coordenadas) que mandó por otro lado. Lo
        confirma quien lo pega."""
        conv = self._envio_chat(conversacion_id, escritura=True)
        zona = self._envio_reglas()._guardar_punto(self._envio_destino(conv), texto, referencia)
        self._envio_anotar(conv, None, self.env._('📍 Puso desde Conversaciones la ubicación del cliente (%s).',
                                                  zona.get('texto') or self.env._('sin lugar de la tabla cerca')))
        return {'ubicacion': self._envio_ubicacion_como_dict(conv)}

    @api.model
    def enviar_cotizacion(self, conversacion_id, orden_id=None, texto=None, tomar_de=None):
        """Como siempre; y, si el total había cambiado por la entrega, el cliente ya tiene el de ahora."""
        resultado = super().enviar_cotizacion(conversacion_id, orden_id=orden_id, texto=texto, tomar_de=tomar_de)
        self._envio_reglas()._ya_se_mando(self.env['sale.order'].browse(resultado['cotizacion']['id']))
        return resultado
