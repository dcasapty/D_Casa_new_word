"""«🚚 Envío» con la ubicación exacta del cliente (aprobado por el dueño el 2026-12-19, punto 3; el caso S04143: entrega
directa a domicilio en La Chorrera, ni Ferguson ni Uno Express, con el punto que la clienta compartió en el chat).

«No es suficiente con la zona. Debería el cliente poder enviar su dirección… ese punto exacto deberíamos nosotros
poderlo convertir en la dirección o en la ruta para el chofer.» Tres caminos, los mismos de Juan (``dcasa_ubicacion``):

* **«Calcular con su ubicación»**: si el cliente ya tiene su punto (lo compartió por el chat, mandó un enlace de Google
  Maps o llenó el enlace del mapa), el precio sale del lugar de la tabla más cercano a ese punto, EXACTAMENTE como lo
  cotiza Juan (``cotizar_envio`` sin lugar → ``_j_cotizar_envio(lugar_id=<lugar del punto>)``) y con el mismo motor
  (``_za_envio_cifras``). «Agregar a la cotización» suma ese envío (con su promoción) y pone esa dirección como la de
  entrega de la cotización: el chofer recibe el punto, Waze y Google Maps.
* **«Pedir ubicación al cliente»**: le manda el MISMO enlace de un solo uso que manda Juan (``/u/<secreto>``, 24 horas:
  marca su casa en el mapa, escribe el número de casa, quién recibe y un teléfono de respaldo, y toca «Sí, aquí es»).
  Sale por el camino normal de la Zona (``_za_mandar``: el WhatsApp oficial con la ventana abierta o el QR, con todos
  sus frenos). El enlace va amarrado al caso (``dcasa_za_caso_id``) y NO a la conversación: así, al marcarlo, Juan no
  le escribe solo al cliente de la Zona; queda en el libro del caso («📍 Ubicación recibida») y en el panel.
* **Pegar un enlace de Google Maps (o Waze) o las coordenadas** que el cliente mandó por otro lado: se guarda como su
  punto, confirmado por quien lo pega (lo mismo que ``poner_ubicacion_de_entrega`` de Brian).

CONTRATO PARA LA PANTALLA
-------------------------
Desde el 2026-12-22 las reglas viven en ``dcasa.envio.reglas`` (``envio_reglas.py``) y son las MISMAS de Conversaciones;
aquí queda la puerta de la Zona (el rol, el caso, el candado de turno, el libro y por dónde sale).

* ``za_envio_ubicacion(caso_id)`` → ``{tiene_punto, confiable, zona, origen, referencia, recibe, telefono_respaldo,
  enlaces{waze, google_maps}, recibida_el, pedida{el, vence, estado}, con_precio, puede_agregar, entrega, estado,
  ordenes[], casa}``. Solo lee.
* ``za_envio_con_ubicacion(caso_id)`` → lo mismo que ``za_envio_precio`` (las cifras del motor) para el lugar del punto,
  más ``ubicacion``. No manda nada.
* ``za_envio_agregar_con_ubicacion(caso_id, orden_id=None)`` → la cotización de la Zona (o ``orden_id``) con ese envío
  sumado y esa dirección de entrega.
* ``za_pedir_ubicacion(caso_id, orden_id=None)`` → lo mismo que ``za_enviar`` más ``ubicacion``: el enlace salió al
  cliente. Con ``orden_id``, al marcar su punto en ese enlace el envío se suma solo a esa cotización.
* ``za_como_se_entrega(caso_id)`` → «🚚 ¿Cómo se entrega?»: ``{ordenes[], casa, esperando, …}``. Solo lee.
* ``za_poner_entrega(caso_id, orden_id, opcion, lugar_id=None, monto=None, misma_casa=False)`` → ``{orden, envio,
  mensaje}``: a domicilio, Ferguson, Uno Express o retiro; el total se pone al día.
* ``za_sumar_ubicacion(caso_id, tarjeta_id, orden_id)`` → lo mismo: «Sumar a la cotización» de la tarjeta del chat.
* ``za_poner_ubicacion(caso_id, texto, referencia=None)`` → ``ubicacion``: el punto del enlace o de las coordenadas.

Las coordenadas no van a ningún modelo de IA ni al libro: solo la zona y los botones (como en ``dcasa_ubicacion``).
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

from .ajustes import es_gerencia, es_persona
from .caso_api import _entero

_logger = logging.getLogger(__name__)


def frase_del_enlace(url):
    """La frase que manda Juan con el enlace (``_juan_enlace_de_ubicacion``): tres pasos con íconos, uno por línea."""
    return (f'📍 Para llevártelo exacto:\n1️⃣ Abre este enlace: {url}\n2️⃣ Toca «Mi ubicación» y permite\n'
            '3️⃣ Escribe el número de casa y toca «Sí, aquí es»')


class UbicacionEnlaceDeLaZona(models.Model):
    _inherit = 'dcasa.ubicacion.enlace'

    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona', readonly=True, ondelete='set null', index='btree_not_null',
        help='Lo pidió la Zona de Ataque desde «🚚 Envío» («Pedir ubicación al cliente»).')

    def _confirmar(self, lat, lon, origen, **opciones):
        zona = super()._confirmar(lat, lon, origen, **opciones)
        enlace = self.sudo()
        if enlace.dcasa_za_caso_id:
            try:
                with self.env.cr.savepoint():
                    caso = enlace.dcasa_za_caso_id
                    usuario = enlace.usuario_id
                    self.env['dcasa.za.evento']._anotar(
                        caso, 'nota', self.env['dcasa.conversacion']._za_canal_de(usuario),
                        self.env._('📍 Ubicación recibida: el cliente marcó su casa en el mapa (%s).',
                                   zona.get('texto') or self.env._('sin lugar de la tabla cerca')), usuario,
                        datos={'enlace_id': enlace.id})
            except Exception:   # noqa: BLE001 — el punto ya quedó; la nota en el libro es un extra
                _logger.exception('Zona: no se pudo anotar la ubicación recibida del enlace %s.', enlace.id)
        return zona


class ZaCasoEnvioConUbicacion(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # A qué dirección va el envío
    # ------------------------------------------------------------------

    @api.private
    def _za_destinos_posibles(self):
        """Las fichas donde puede estar el punto del cliente, en orden: la dirección de entrega de la cotización de la
        Zona, el cliente del caso y los de sus chats (un duplicado de la ficha del chat oficial tiene el punto que
        compartió ahí)."""
        self.ensure_one()
        caso = self.sudo()
        orden = self._za_cotizacion_de_la_zona(caso)
        fichas = self.env['res.partner']
        for ficha in (orden.partner_shipping_id, caso.partner_id, caso.conversacion_oficial_id.partner_id,
                      caso.conversacion_id.partner_id):
            if ficha and ficha not in fichas:
                fichas |= ficha
        return fichas.sudo()

    @api.private
    def _za_destino_del_envio(self):
        """La ficha con el punto más reciente (si alguna lo tiene) o, si ninguna, la primera: ahí se guarda lo que
        mande el cliente."""
        self.ensure_one()
        return self.env['dcasa.envio.reglas']._destino(self._za_destinos_posibles())

    @api.private
    def _za_enlace_pedido(self):
        """El último enlace del mapa que la Zona le pidió a este cliente (o vacío)."""
        self.ensure_one()
        return self.env['dcasa.ubicacion.enlace'].sudo().search([('dcasa_za_caso_id', '=', self.id)], order='id desc',
                                                               limit=1)

    @api.private
    def _za_ubicacion_como_dict(self):
        """Lo que el panel muestra del punto del cliente (sin coordenadas sueltas: van dentro de los dos botones)."""
        self.ensure_one()
        datos = self.env['dcasa.envio.reglas']._ubicacion_como_dict(self._za_destino_del_envio(),
                                                                    self._za_enlace_pedido())
        orden = self._za_cotizacion_de_la_zona(self)
        datos['puede_agregar'] = bool(orden)
        datos['entrega'] = self._za_entrega_como_dict(orden) if orden else None
        datos.update({k: v for k, v in self._za_panel_de_entrega().items() if k in ('ordenes', 'casa')})
        return datos

    @api.private
    def _za_panel_de_entrega(self):
        self.ensure_one()
        caso = self.sudo()
        ordenes = self._za_cotizaciones_del_cliente(caso).filtered('order_line')
        # La de la Zona primero: es la que se escoge sola si el cliente tiene varias.
        ordenes = ordenes.filtered(lambda o: o.dcasa_za_caso_id == caso) | ordenes
        return self.env['dcasa.envio.reglas']._panel(caso.partner_id, ordenes)

    @api.model
    def za_tarjeta(self, caso_id):
        """Lo de siempre y, además, ``ubicacion_entrega``: ``recibida`` (el cliente tiene su punto confiable),
        ``pedida`` (el enlace del mapa espera) o ``''``; el chip «🚚 Envío» lo muestra con 📍."""
        fila = super().za_tarjeta(caso_id)
        caso = self.sudo().browse(fila['id'])
        try:
            destino = caso._za_destino_del_envio()
            enlace = caso._za_enlace_pedido()
            fila['ubicacion_entrega'] = 'recibida' if destino and destino._dcasa_ubic_confiable() \
                else 'pedida' if enlace and enlace.estado == 'vigente' else ''
        except Exception:   # noqa: BLE001 — la ficha nunca depende de esto
            _logger.exception('Zona: no se pudo saber la ubicación de entrega del caso %s.', caso.id)
            fila['ubicacion_entrega'] = ''
        return fila

    # ------------------------------------------------------------------
    # Lo que llama la pantalla
    # ------------------------------------------------------------------

    @api.model
    def za_envio_ubicacion(self, caso_id):
        """El punto del cliente y si se le pidió (ver el contrato arriba). Solo lee."""
        self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        return caso._za_ubicacion_como_dict()

    @api.private
    def _za_lugar_del_punto(self):
        """``(destino, lugar)`` del punto del cliente, o ``UserError`` con lo que falta, en palabras sencillas."""
        self.ensure_one()
        destino = self._za_destino_del_envio()
        return destino, self.env['dcasa.envio.reglas']._lugar_del_punto(destino)

    @api.private
    @api.model
    def _za_para_el_envio(self, caso_id, usuario, orden_id=None):
        """``(caso, orden)`` para cambiar la entrega: el caso abierto, con su candado y el turno de quien llama, y la
        cotización de la Zona o ``orden_id`` (una del cliente que no sea ajena)."""
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario)
        caso._za_exigir_turno(usuario)
        if orden_id is None:
            orden = self._za_cotizacion_de_la_zona(caso)
            if not orden:
                raise UserError(self.env._('Primero arma la cotización en «Cerrar venta» (con al menos un producto): '
                                           'el envío se suma a ella.'))
        else:
            orden = self._za_orden_del_caso(caso, orden_id)
            self._za_exigir_que_no_sea_ajena(caso, orden)
        return caso, orden.with_env(caso.env)

    @api.model
    def za_envio_con_ubicacion(self, caso_id):
        """«Calcular con su ubicación»: el precio del envío al punto del cliente, con el mismo lugar de la tabla y el
        mismo motor que usa Juan para ese punto. No manda nada."""
        self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        _destino, lugar = caso._za_lugar_del_punto()
        cifras = self._za_envio_cifras(caso, lugar.id)
        return {**cifras, 'ubicacion': caso._za_ubicacion_como_dict()}

    @api.model
    def za_envio_agregar_con_ubicacion(self, caso_id, orden_id=None):
        """«Agregar a la cotización» con la ubicación: suma el envío del punto (con su promoción, como «Cerrar venta») y
        pone esa dirección como la de entrega de la cotización. No le manda nada al cliente."""
        usuario = self._za_quien(escribe=True)
        caso, orden = self._za_para_el_envio(caso_id, usuario, orden_id)
        destino, lugar = caso._za_lugar_del_punto()
        Reglas = caso.env['dcasa.envio.reglas']
        orden = Reglas._tocable(orden)
        antes = orden.amount_total
        if orden.partner_shipping_id != destino:
            orden.partner_shipping_id = destino
        resultado = caso._za_poner_envio(orden, {'lugar_id': lugar.id})
        Reglas._anotar_total(orden, antes)
        if resultado.get('agregado'):
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Sumó a %(n)s el envío con la ubicación exacta del cliente (%(zona)s).', n=orden.name,
                           zona=destino.dcasa_ubic_zona or lugar.display_name), usuario,
                datos={'orden_id': orden.id, 'lugar_id': lugar.id})
        caso.invalidate_recordset()
        return caso._za_cotizacion_como_dict(orden, envio=resultado)

    @api.model
    def za_pedir_ubicacion(self, caso_id, orden_id=None):
        """«Pedir ubicación al cliente»: el enlace del mapa de un solo uso (el mismo de Juan) sale por el camino de la
        Zona, con todos sus frenos. Queda pendiente hasta que el cliente lo marque. Con ``orden_id``, el envío se suma
        solo a esa cotización cuando lo marque."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id)
        orden = self._za_orden_del_caso(caso, orden_id) if orden_id is not None else None
        if orden:
            self._za_exigir_que_no_sea_ajena(caso, orden)
        destino = caso._za_destino_del_envio()
        if not destino:
            raise UserError(self.env._('Este caso no tiene ficha de cliente.'))
        Tarjeta = self.env['dcasa.envio.tarjeta']
        if Tarjeta._reciente(destino):
            return {'enviado': True, 'ya_estaba': True, 'ubicacion': caso._za_ubicacion_como_dict()}
        tarjeta, url = Tarjeta._pedir(destino, usuario, orden=orden, caso=caso)
        cuerpo = frase_del_enlace(url)

        def armar_texto(caso_, sigue):
            return cuerpo if sigue else f'{caso_._za_saludo(usuario)}\n{cuerpo}'

        resultado = self._za_mandar(caso_id, armar_texto, usuario, None, None, esencial=(url,))
        tarjeta._ligar((resultado.get('mensaje') or {}).get('id'), resultado.get('conversacion_id'))
        if not resultado.get('ya_estaba'):
            caso = self._za_como(self._za_caso_para(caso_id), usuario)
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Le pidió su ubicación exacta con el enlace del mapa (vence en 24 horas).'), usuario,
                datos={'enlace_id': tarjeta.enlace_id.id})
        return {**resultado, 'ubicacion': self.browse(caso.id)._za_ubicacion_como_dict()}

    @api.model
    def za_poner_ubicacion(self, caso_id, texto, referencia=None):
        """Guarda como punto de entrega el enlace de Google Maps, Waze o Apple Maps (o las coordenadas «8.90, -79.80»)
        que el cliente mandó por otro lado. Lo confirma quien lo pega."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario)
        caso._za_exigir_turno(usuario)
        zona = caso.env['dcasa.envio.reglas']._guardar_punto(caso._za_destino_del_envio(), texto, referencia)
        caso.env['dcasa.za.evento']._anotar(
            caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('📍 Puso la ubicación exacta que mandó el cliente (%s).',
                       zona.get('texto') or self.env._('sin lugar de la tabla cerca')), usuario)
        caso.invalidate_recordset()
        return {'ubicacion': self.browse(caso.id)._za_ubicacion_como_dict()}

    # ------------------------------------------------------------------
    # «🚚 ¿Cómo se entrega?» y la tarjeta de la ubicación (2026-12-22)
    # ------------------------------------------------------------------

    @api.model
    def za_como_se_entrega(self, caso_id):
        """Lo que se ve arriba del chat: las cotizaciones abiertas del cliente y cómo se entrega cada una. Solo lee."""
        usuario = self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        return {**caso._za_panel_de_entrega(),
                'puede': caso.abierto and (es_persona(usuario) or es_gerencia(usuario))}

    @api.model
    def za_poner_entrega(self, caso_id, orden_id, opcion, lugar_id=None, monto=None, misma_casa=False):
        """La respuesta a «¿Cómo se entrega?», con un toque (``dcasa.envio.reglas._decidir``). No le manda nada al
        cliente."""
        usuario = self._za_quien(escribe=True)
        caso, orden = self._za_para_el_envio(caso_id, usuario, _entero(orden_id, 'orden_id', minimo=1))
        Reglas = caso.env['dcasa.envio.reglas']
        resultado = Reglas._decidir(
            orden, opcion, ficha=Reglas._punto_de_hoy(caso._za_destino_del_envio()),
            lugar_id=_entero(lugar_id, 'lugar_id', minimo=1, permitir_nulo=True), monto=monto,
            misma_casa=misma_casa is True)
        caso._za_anotar_entrega(orden, resultado, usuario)
        return resultado

    @api.model
    def za_sumar_ubicacion(self, caso_id, tarjeta_id, orden_id):
        """«Sumar a la cotización» de la tarjeta «📍 zona · Envío $X» del chat. No le manda nada al cliente."""
        usuario = self._za_quien(escribe=True)
        caso, orden = self._za_para_el_envio(caso_id, usuario, _entero(orden_id, 'orden_id', minimo=1))
        tarjeta = caso.env['dcasa.envio.tarjeta'].browse(_entero(tarjeta_id, 'tarjeta_id', minimo=1)).exists()
        chats = caso.conversacion_id | caso.conversacion_oficial_id
        if not tarjeta or tarjeta.conversacion_id not in chats:
            raise UserError(self.env._('Esa ubicación no es del chat de este cliente.'))
        resultado = tarjeta._sumar_a(orden)
        if not resultado['ya_estaba']:
            caso._za_anotar_entrega(orden, resultado, usuario)
        return resultado

    @api.private
    def _za_anotar_entrega(self, orden, resultado, usuario):
        self.env['dcasa.za.evento']._anotar(
            self, 'nota', self.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('Entrega de %(n)s: %(como)s.', n=orden.name,
                       como=' · '.join(p for p in (resultado['orden']['nombre'], resultado['orden']['zona'],
                                                   resultado['orden']['precio_texto']) if p)),
            usuario, datos={'orden_id': orden.id})
        self.invalidate_recordset()

    @api.model
    def za_mensajes(self, caso_id, antes_de_id=None, limite=None):
        """Lo de siempre y, en el mensaje que la tenga, ``ubicacion``: la tarjeta de la ubicación del cliente."""
        extra = {'limite': limite} if limite is not None else {}
        datos = super().za_mensajes(caso_id, antes_de_id=antes_de_id, **extra)
        mensajes = datos['qr']['mensajes'] + datos['oficial']['mensajes']
        try:
            caso = self._za_caso_para(caso_id, abierto=False).sudo()
            usuario = self.env.user
            frenadas = caso._za_ventas_sin_entregar()
            tarjetas = self.env['dcasa.envio.tarjeta']._por_mensaje(
                [m['id'] for m in mensajes], self._za_cotizaciones_del_cliente(caso).filtered('order_line'),
                caso.abierto and (es_persona(usuario) or es_gerencia(usuario)), frenadas)
            for mensaje in mensajes:
                if mensaje['id'] in tarjetas:
                    mensaje['ubicacion'] = tarjetas[mensaje['id']]
        except Exception:   # noqa: BLE001 — el chat nunca depende de la tarjeta
            _logger.exception('Zona: no se pudieron poner las tarjetas de la ubicación del caso %s.', caso_id)
        return datos

    @api.private
    def _za_ventas_sin_entregar(self):
        """La última venta confirmada del cliente que todavía no sale: solo para decir si con su ubicación nueva el
        envío sería otro (nunca se cambia)."""
        self.ensure_one()
        return self.env['dcasa.envio.reglas']._ventas_sin_entregar(self.sudo().partner_id)
