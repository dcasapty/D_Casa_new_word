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
* ``za_envio_ubicacion(caso_id)`` → ``{tiene_punto, confiable, zona, origen, referencia, recibe, telefono_respaldo,
  enlaces{waze, google_maps}, recibida_el, pedida{el, vence, estado}, con_precio, puede_agregar, entrega}``. Solo lee.
* ``za_envio_con_ubicacion(caso_id)`` → lo mismo que ``za_envio_precio`` (las cifras del motor) para el lugar del punto,
  más ``ubicacion``. No manda nada.
* ``za_envio_agregar_con_ubicacion(caso_id)`` → la cotización de la Zona con ese envío sumado y esa dirección de
  entrega.
* ``za_pedir_ubicacion(caso_id)`` → lo mismo que ``za_enviar`` más ``ubicacion``: el enlace salió al cliente.
* ``za_poner_ubicacion(caso_id, texto, referencia=None)`` → ``ubicacion``: el punto del enlace o de las coordenadas.

Las coordenadas no van a ningún modelo de IA ni al libro: solo la zona y los botones (como en ``dcasa_ubicacion``).
"""
import logging
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_ubicacion.models.zona import UbicacionInvalida
from odoo.addons.dcasa_ubicacion.motor import enlaces_mapa, geo
from odoo.exceptions import UserError

from .caso_api import _iso

_logger = logging.getLogger(__name__)

# «8.9012, -79.8013» (lo que copia Google Maps al tocar un punto).
_PAR_SUELTO = re.compile(r'^\s*\(?\s*(-?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*\)?\s*$')
MAX_TEXTO_UBICACION = 2000
# Un doble clic en «Pedir ubicación» no manda dos enlaces.
SEGUNDOS_SIN_REPETIR = 60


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
        fichas = self._za_destinos_posibles()
        con_punto = fichas.filtered(lambda f: f._dcasa_ubic_punto() is not None)
        if con_punto:
            return con_punto.sorted(lambda f: f.dcasa_ubic_fecha or fields.Datetime.from_string('1970-01-01'),
                                    reverse=True)[:1]
        return fichas[:1]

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
        destino = self._za_destino_del_envio()
        datos = {'tiene_punto': False, 'confiable': False, 'zona': '', 'origen': '', 'referencia': '', 'recibe': '',
                 'telefono_respaldo': '', 'enlaces': None, 'recibida_el': None, 'pedida': None, 'con_precio': False,
                 'lugar_id': None, 'destino': destino.display_name if destino else ''}
        if destino:
            resumen = destino._dcasa_ubic_resumen()
            datos.update({k: resumen.get(k) for k in ('tiene_punto', 'confiable', 'zona', 'origen', 'referencia',
                                                       'recibe', 'telefono_respaldo')})
            datos['enlaces'] = resumen.get('enlaces')
            if resumen['tiene_punto']:
                datos['recibida_el'] = _iso(destino.dcasa_ubic_fecha)
                lugar = destino.dcasa_ubic_lugar_id
                precio = self.env['dcasa.ubicacion'].sudo()._precio(lugar)
                datos.update({'lugar_id': lugar.id or None, 'con_precio': bool(precio['con_precio'])})
        enlace = self._za_enlace_pedido()
        if enlace:
            datos['pedida'] = {'el': _iso(enlace.create_date), 'vence': _iso(enlace.vence), 'estado': enlace.estado}
        orden = self._za_cotizacion_de_la_zona(self)
        datos['puede_agregar'] = bool(orden)
        datos['entrega'] = self._za_entrega_como_dict(orden) if orden else None
        # «📍 Ubicación recibida»: el cliente marcó su punto (con el enlace de la Zona, o ya lo tenía confiable).
        datos['estado'] = 'recibida' if datos['confiable'] else 'pedida' if enlace and enlace.estado == 'vigente' \
            else 'sin_punto'
        return datos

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
        if not destino or destino._dcasa_ubic_punto() is None:
            raise UserError(self.env._(
                'Todavía no tenemos la ubicación exacta de este cliente: toca «Pedir ubicación al cliente» o pega el '
                'enlace de Google Maps que te mandó.'))
        if not destino.dcasa_ubic_lugar_id:
            raise UserError(self.env._(
                'Su ubicación (%s) queda lejos de los lugares de la tabla de envíos: ese envío se cotiza aparte.',
                destino.dcasa_ubic_zona or self.env._('sin zona')))
        return destino, destino.dcasa_ubic_lugar_id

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
    def za_envio_agregar_con_ubicacion(self, caso_id):
        """«Agregar a la cotización» con la ubicación: suma el envío del punto (con su promoción, como «Cerrar venta») y
        pone esa dirección como la de entrega de la cotización. No le manda nada al cliente."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario)
        caso._za_exigir_turno(usuario)
        orden = self._za_cotizacion_de_la_zona(caso).with_env(caso.env)
        if not orden:
            raise UserError(self.env._('Primero arma la cotización en «Cerrar venta» (con al menos un producto): el '
                                       'envío se suma a ella.'))
        destino, lugar = caso._za_lugar_del_punto()
        if orden.sudo().partner_shipping_id != destino:
            orden.sudo().partner_shipping_id = destino
        resultado = caso._za_poner_envio(orden, {'lugar_id': lugar.id})
        if resultado.get('agregado'):
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Sumó a %(n)s el envío con la ubicación exacta del cliente (%(zona)s).', n=orden.name,
                           zona=destino.dcasa_ubic_zona or lugar.display_name), usuario,
                datos={'orden_id': orden.id, 'lugar_id': lugar.id})
        caso.invalidate_recordset()
        return caso._za_cotizacion_como_dict(orden, envio=resultado)

    @api.model
    def za_pedir_ubicacion(self, caso_id):
        """«Pedir ubicación al cliente»: el enlace del mapa de un solo uso (el mismo de Juan) sale por el camino de la
        Zona, con todos sus frenos. Queda pendiente hasta que el cliente lo marque."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id)
        reciente = caso._za_enlace_pedido()
        if reciente and reciente.estado == 'vigente' \
                and reciente.create_date > fields.Datetime.now() - timedelta(seconds=SEGUNDOS_SIN_REPETIR):
            return {'enviado': True, 'ya_estaba': True, 'ubicacion': caso._za_ubicacion_como_dict()}
        destino = caso._za_destino_del_envio()
        if not destino:
            raise UserError(self.env._('Este caso no tiene ficha de cliente.'))
        enlace, url = self.env['dcasa.ubicacion.enlace'].sudo()._crear(destino, creado_por='equipo')
        enlace.write({'dcasa_za_caso_id': caso.id, 'usuario_id': usuario.id})
        cuerpo = frase_del_enlace(url)

        def armar_texto(caso_, sigue):
            return cuerpo if sigue else f'{caso_._za_saludo(usuario)}\n{cuerpo}'

        resultado = self._za_mandar(caso_id, armar_texto, usuario, None, None, esencial=(url,))
        if not resultado.get('ya_estaba'):
            caso = self._za_como(self._za_caso_para(caso_id), usuario)
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Le pidió su ubicación exacta con el enlace del mapa (vence en 24 horas).'), usuario,
                datos={'enlace_id': enlace.id})
        return {**resultado, 'ubicacion': self.browse(caso.id)._za_ubicacion_como_dict()}

    @api.model
    def za_poner_ubicacion(self, caso_id, texto, referencia=None):
        """Guarda como punto de entrega el enlace de Google Maps, Waze o Apple Maps (o las coordenadas «8.90, -79.80»)
        que el cliente mandó por otro lado. Lo confirma quien lo pega."""
        usuario = self._za_quien(escribe=True)
        if not isinstance(texto, str) or not texto.strip():
            raise UserError(self.env._('Pega el enlace de Google Maps (o de Waze) o las coordenadas que mandó el '
                                       'cliente.'))
        if referencia is not None and not isinstance(referencia, str):
            raise UserError(self.env._('Las indicaciones tienen que ser texto.'))
        texto = texto.strip()[:MAX_TEXTO_UBICACION]
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario)
        caso._za_exigir_turno(usuario)
        suelto = _PAR_SUELTO.match(texto)
        if suelto:
            punto, origen = geo.punto(float(suelto.group(1)), float(suelto.group(2))), 'pin'
        else:
            punto, origen = enlaces_mapa.coordenadas(texto, resolver_cortos=True), 'enlace'
        if not punto:
            raise UserError(self.env._(
                'Ese enlace no trae el punto (puede ser una búsqueda por nombre). Pídele al cliente que comparta su '
                'ubicación o mándale el enlace del mapa con «Pedir ubicación al cliente».'))
        destino = caso._za_destino_del_envio()
        try:
            zona = destino.sudo()._dcasa_poner_ubicacion(*punto, origen, referencia=(referencia or None),
                                                         confirmada=True)
        except UbicacionInvalida as error:
            raise UserError(str(error.args[0])) from None
        caso.env['dcasa.za.evento']._anotar(
            caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('📍 Puso la ubicación exacta que mandó el cliente (%s).',
                       zona.get('texto') or self.env._('sin lugar de la tabla cerca')), usuario)
        caso.invalidate_recordset()
        return {'ubicacion': self.browse(caso.id)._za_ubicacion_como_dict()}
