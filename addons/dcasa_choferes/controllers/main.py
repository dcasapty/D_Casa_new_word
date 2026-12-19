"""«Mis entregas»: la pantalla móvil de los choferes (``/choferes``, sin usuario de Odoo). Ver docs/CHOFERES.md.

* ``GET /choferes``: entrar con el celular y el PIN. ``POST /choferes/entrar``: lo comprueba (con el mismo texto y el
  mismo tiempo para «no existe», «PIN malo» y «cuenta bloqueada»: no es un buscador de quién es chofer). ``POST
  /choferes/salir``. ``GET|POST /choferes/pin``: elegir el PIN (obligatorio con uno temporal).
* ``GET /choferes/entregas``: los pedidos disponibles (zona, km y qué lleva, sin dinero), los que lleva y lo que cerró
  hace poco. ``GET /choferes/entrega/<código>``: un pedido (disponible: la vista previa con «Tomar»; tomado por él: la
  dirección, el teléfono y las rutas, y los tres botones de «cómo salió»). ``POST …/tomar``, ``POST …/marcar`` y ``POST
  …/dejar`` (devolverlo a «disponible», con un motivo corto). ``GET …/fachada``: la foto de la casa, solo de un
  pedido que
  él lleva.
* **Viajes por lote**: ``POST /choferes/tomar-varios`` toma juntos los pedidos marcados (cada uno con su propio
estado y su
  propio libro) y ``GET /choferes/ruta`` muestra lo que lleva en el orden sugerido de paradas (``motor/ruta.py``),
  con los
  enlaces de Waze y Google Maps que ya trae cada pedido tomado. El tope de pedidos a la vez (Ajustes de los
  choferes; 0 =
  sin tope) lo exige ``dcasa.chofer.entrega._exigir_cupo``.
* **La sesión** guarda el chofer y la «huella» de su PIN (``dcasa_chofer``): si Gerencia cambia el PIN o lo suspende, la
  sesión deja de valer en la siguiente petición. Las sesiones viven en la base (``dcasa_sesiones``).
* **Solo lo permitido**: cada página sale de ``dcasa.chofer.entrega._vista_*``, que recorta a la lista blanca de
  ``motor/reglas.py``. El código del pedido es al azar; uno que no existe y uno ajeno dan la MISMA respuesta (404).
  Todo se lee con ``sudo()`` DESPUÉS de saber quién es el chofer: el chofer no tiene permisos de Odoo.
* Formularios con CSRF; sin ``<script>``; ``Cache-Control: no-store``, ``noindex``, ``Referrer-Policy:
no-referrer`` y una CSP con nonce. Topes por IP (la red /64 en IPv6): 10 intentos de entrada por minuto, 120
peticiones por minuto. La foto pasa por ``casa.procesar_foto`` (sin EXIF), de a dos a la vez, y se guarda en el libro
de la entrega.
"""
import logging
import secrets
import threading
from datetime import timedelta

from odoo import fields, http
from odoo.addons.dcasa_base.red import llave_ip
from odoo.addons.dcasa_envios.controllers.choferes import excede
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.addons.dcasa_ubicacion.motor import casa
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from ..models.entrega import EntregaNoDisponible, TopeDePedidos
from ..motor import reglas

_logger = logging.getLogger(__name__)

RAIZ = '/choferes'
SESSION_CHOFER = 'dcasa_chofer'
SESSION_AVISO = 'dcasa_chofer_aviso'
MAX_POR_MINUTO = 120
MAX_ENTRAR_POR_MINUTO = 10
ESPERA_S = 60
MAX_CUERPO = 4096                                         # un formulario sin foto
MAX_CUERPO_FOTO = casa.MAX_FOTO_BYTES + 256 * 1024      # la foto más lo demás del formulario
MAX_DISPONIBLES = 100
MAX_CERRADAS = 20
REFRESCO_S = 60                                           # la lista se pide sola cada minuto
_FOTOS_A_LA_VEZ = threading.BoundedSemaphore(2)
NO_COINCIDEN = ('Ese celular y ese PIN no coinciden. Después de varios intentos fallidos hay que esperar un rato para '
                'volver a probar. Si olvidaste tu PIN, pídele uno nuevo a la tienda.')
YA_NO_ESTA = 'Ya la tomó otro chofer o ya no hace falta. Mira la lista: puede haber más pedidos.'
CUENTA_INACTIVA = 'Tu cuenta no está activa. Habla con la tienda.'
PIN_TEMPORAL = 'Elige un PIN nuevo: el que te dieron en la tienda era temporal.'
NO_ESTA_LISTO = 'Esto todavía no está listo. Habla con la tienda.'
SIN_MARCAR = 'Marca al menos un pedido para tomarlo. Si quieres uno solo, ábrelo con «Ver este pedido».'
CABECERAS = {
    'Cache-Control': 'no-store',
    'X-Robots-Tag': 'noindex, nofollow',
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
}


def _cabeceras(**extra):
    return list(dict(CABECERAS, **extra).items())


def chofer_en_sesion():
    """El chofer de la sesión (con ``sudo``) o vacío: la ficha tiene que seguir activa, no suspendida, y su PIN no
    haber cambiado desde que entró."""
    Chofer = request.env['dcasa.chofer'].sudo()
    datos = request.session.get(SESSION_CHOFER)
    identificador = datos.get('id') if isinstance(datos, dict) else None
    chofer = Chofer.browse(identificador).exists() if isinstance(identificador, int) \
        and not isinstance(identificador, bool) else Chofer
    if not chofer or not chofer._puede_entrar() or chofer._huella() != datos.get('huella'):
        request.session.pop(SESSION_CHOFER, None)
        return Chofer
    return chofer


def _aviso(texto, tipo='info'):
    request.session[SESSION_AVISO] = {'texto': texto, 'tipo': tipo}


def _pagina(plantilla, valores=None, status=200, refrescar=False):
    """Una página con su CSP (el nonce es de esta respuesta) y sin guardarse en ningún lado."""
    nonce = secrets.token_urlsafe(16)
    valores = dict(valores or {}, nonce=nonce, csrf_token=request.csrf_token(),
                   refrescar=REFRESCO_S if refrescar else 0)
    valores.setdefault('aviso', request.session.pop(SESSION_AVISO, None))
    valores.setdefault('chofer', None)
    html = request.env['ir.qweb']._render(plantilla, valores)
    csp = (f"default-src 'none'; style-src 'nonce-{nonce}'; img-src 'self' data:; font-src 'self'; "
           "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
    return request.make_response(html, status=status, headers=_cabeceras(**{
        'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': csp,
        'Permissions-Policy': 'geolocation=(), camera=(), microphone=()'}))


def _a(ruta):
    return request.redirect(ruta, code=303)


def _limite():
    return excede('chofer:' + llave_ip(request.httprequest.remote_addr), maximo=MAX_POR_MINUTO)


def _tope(chofer=None):
    respuesta = _pagina('dcasa_choferes.chofer_tope', {'chofer': chofer or None}, status=429)
    respuesta.headers['Retry-After'] = str(ESPERA_S)
    return respuesta


def _cuantos_lleva(chofer):
    """Cuántos pedidos tiene tomados el chofer ahora."""
    return request.env['dcasa.chofer.entrega']._lleva_ahora(chofer)


def _no_hay(chofer):
    """Lo mismo para un pedido que no existe y uno que es de otro: nadie descubre números."""
    return _pagina('dcasa_choferes.chofer_no_hay', {'chofer': chofer}, status=404)


class MisEntregas(http.Controller):

    # ------------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------------

    def _iniciar_sesion(self, chofer):
        request.session[SESSION_CHOFER] = {'id': chofer.id, 'huella': chofer._huella()}
        if hasattr(request.session, 'should_rotate'):
            request.session.should_rotate = True

    def _con_sesion(self):
        """``(chofer, None)`` si hay sesión válida y no falta elegir el PIN; si no, ``(None, respuesta)`` (a entrar, o
        a elegir el PIN)."""
        chofer = chofer_en_sesion()
        if not chofer:
            return None, _a(RAIZ)
        if chofer.pin_temporal:
            _aviso(PIN_TEMPORAL)
            return None, _a(RAIZ + '/pin')
        return chofer, None

    def _pedido(self, codigo, chofer, *, mio=False):
        """El pedido de ese código si el chofer puede verlo: uno disponible (la vista previa) o uno que es suyo.
        ``mio``: solo los suyos. Si no, vacío (da el mismo 404 que uno inexistente)."""
        Entrega = request.env['dcasa.chofer.entrega'].sudo()
        if not isinstance(codigo, str) or not 8 <= len(codigo) <= 40:
            return Entrega
        entrega = Entrega.search([('codigo', '=', codigo)], limit=1)
        if not entrega:
            return Entrega
        if entrega.chofer_id == chofer:
            return entrega
        return entrega if (not mio and entrega.estado == 'disponible') else Entrega

    # ------------------------------------------------------------------------
    # Entrar y salir
    # ------------------------------------------------------------------------

    @http.route(RAIZ, type='http', auth='public', methods=['GET'])
    def inicio(self, **_parametros):
        if chofer_en_sesion():
            return _a(RAIZ + '/entregas')
        return _pagina('dcasa_choferes.chofer_entrar')

    @http.route(RAIZ + '/entrar', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO)
    def entrar(self, celular='', pin='', **_parametros):
        if excede('chofer-entrar:' + llave_ip(request.httprequest.remote_addr), maximo=MAX_ENTRAR_POR_MINUTO):
            return _tope()
        Chofer = request.env['dcasa.chofer'].sudo()
        chofer = Chofer._por_celular(celular)
        # Nunca se distingue «ese celular no existe» de «ese PIN está mal», «no tiene PIN» o «está bloqueado»: sería un
        # buscador de quién es chofer de D'CASA. Mismo texto y, con el PIN de mentira, el mismo tiempo.
        if not chofer or not chofer.pin_hash or chofer._bloqueado():
            Chofer._pin_de_mentira()
            return _pagina('dcasa_choferes.chofer_entrar', {'error': NO_COINCIDEN, 'celular': celular[:20]})
        try:
            correcto = chofer._pin_correcto(pin if isinstance(pin, str) else '')
        except R.FaltaConfigurar:
            return _pagina('dcasa_choferes.chofer_entrar', {'error': NO_ESTA_LISTO})
        if not correcto:
            chofer._registrar_fallo()
            return _pagina('dcasa_choferes.chofer_entrar', {'error': NO_COINCIDEN, 'celular': celular[:20]})
        if not chofer._puede_entrar():
            return _pagina('dcasa_choferes.chofer_entrar', {'error': CUENTA_INACTIVA})
        chofer._desbloquear()
        self._iniciar_sesion(chofer)
        if chofer.pin_temporal:
            _aviso(PIN_TEMPORAL)
            return _a(RAIZ + '/pin')
        return _a(RAIZ + '/entregas')

    @http.route(RAIZ + '/salir', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO)
    def salir(self, **_parametros):
        request.session.pop(SESSION_CHOFER, None)
        return _a(RAIZ)

    # ------------------------------------------------------------------------
    # Elegir el PIN
    # ------------------------------------------------------------------------

    @http.route(RAIZ + '/pin', type='http', auth='public', methods=['GET', 'POST'],
                max_content_length=MAX_CUERPO)
    def pin(self, pin_actual='', pin='', pin2='', **_parametros):
        chofer = chofer_en_sesion()
        if not chofer:
            return _a(RAIZ)
        if _limite():
            return _tope(chofer)
        datos = {'chofer': chofer, 'temporal': chofer.pin_temporal}
        if request.httprequest.method != 'POST':
            return _pagina('dcasa_choferes.chofer_pin', datos)
        pin, pin2 = (pin or '').strip(), (pin2 or '').strip()
        if not chofer.pin_temporal:
            if chofer._bloqueado() or not chofer._pin_correcto(pin_actual or ''):
                if not chofer._bloqueado():
                    chofer._registrar_fallo()
                return _pagina('dcasa_choferes.chofer_pin', dict(datos, error='Tu PIN de ahora no coincide.'))
        problema = R.problema_del_pin(pin, chofer.celular or '')
        if problema:
            return _pagina('dcasa_choferes.chofer_pin', dict(datos, error=R.EXPLICACION_PIN[problema]))
        if pin != pin2:
            return _pagina('dcasa_choferes.chofer_pin',
                           dict(datos, error='Los dos PIN no coinciden. Escríbelo otra vez.'))
        try:
            chofer._guardar_pin(pin)
        except R.FaltaConfigurar:
            return _pagina('dcasa_choferes.chofer_pin', dict(datos, error=NO_ESTA_LISTO))
        chofer._rastro('El chofer eligió su PIN.')
        self._iniciar_sesion(chofer)      # la huella cambió con el PIN nuevo: la sesión de ahora sigue valiendo
        _aviso('Listo: tu PIN quedó guardado.', 'ok')
        return _a(RAIZ + '/entregas')

    # ------------------------------------------------------------------------
    # La lista y un pedido
    # ------------------------------------------------------------------------

    @http.route(RAIZ + '/entregas', type='http', auth='public', methods=['GET'])
    def lista(self, **_parametros):
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        Entrega = request.env['dcasa.chofer.entrega'].sudo()
        Entrega._sincronizar_si_hace_falta()
        # El orden lo decide el ajuste «Orden de la lista» (de fábrica: lo más cerca de la tienda primero y la misma
        # zona junta, con la misma zona y los mismos km que ya ve el chofer).
        orden = request.env['dcasa.chofer.ajustes']._orden_lista_vigente()
        disponibles = sorted(Entrega.search([('estado', '=', 'disponible')], order='id', limit=MAX_DISPONIBLES),
                             key=lambda e: e._clave_de_orden(orden))
        mias = sorted(Entrega.search([('chofer_id', '=', chofer.id), ('estado', '=', 'tomada')], order='id'),
                      key=lambda e: e._clave_de_orden(orden))
        desde = fields.Datetime.now() - timedelta(days=reglas.DIAS_HISTORIAL)
        cerradas = Entrega.search([('chofer_id', '=', chofer.id), ('estado', 'in', reglas.CERRADOS_POR_EL_CHOFER),
                                   ('cerrada_el', '>=', desde)], order='cerrada_el desc, id desc', limit=MAX_CERRADAS)
        return _pagina('dcasa_choferes.chofer_lista', {
            'chofer': chofer,
            'disponibles': [e._vista_disponible() for e in disponibles if e.chofer_id != chofer],
            'mias': [e._vista_tomada() for e in mias],
            'cerradas': [e._vista_historial() for e in cerradas],
            'cupo': self._cupo(len(mias)),
        }, refrescar=True)

    def _cupo(self, lleva):
        """Lo que se le dice al chofer del tope de pedidos a la vez: ``tope`` (0 = sin tope), cuántos lleva y si ya
        llegó."""
        tope = request.env['dcasa.chofer.ajustes']._tope_pedidos_vigente()
        tope = tope if reglas.hay_tope(tope) else 0
        return {'tope': tope, 'lleva': lleva, 'lleno': bool(tope) and lleva >= tope,
                'texto': reglas.mensaje_tope(tope, lleva) if tope and lleva >= tope else ''}

    @http.route(RAIZ + '/ruta', type='http', auth='public', methods=['GET'])
    def ruta(self, **_parametros):
        """«Mi ruta»: lo que lleva, en el orden sugerido de paradas (solo sugiere; no agrega ningún dato)."""
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        Entrega = request.env['dcasa.chofer.entrega'].sudo()
        mias = Entrega.search([('chofer_id', '=', chofer.id), ('estado', '=', 'tomada')], order='id')
        return _pagina('dcasa_choferes.chofer_ruta', {
            'chofer': chofer, 'paradas': [e._vista_tomada() for e in mias._ruta_sugerida()]})

    @http.route(RAIZ + '/entrega/<string:codigo>', type='http', auth='public', methods=['GET'])
    def entrega(self, codigo, **_parametros):
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        entrega = self._pedido(codigo, chofer)
        if not entrega:
            return _no_hay(chofer)
        if entrega.chofer_id == chofer and entrega.estado == 'tomada':
            return _pagina('dcasa_choferes.chofer_pedido', {
                'chofer': chofer, 'pedido': entrega._vista_tomada(), 'resultados': reglas.RESULTADOS})
        if entrega.chofer_id == chofer:
            return _pagina('dcasa_choferes.chofer_cerrada', {'chofer': chofer, 'pedido': entrega._vista_historial()})
        lleva = _cuantos_lleva(chofer)
        return _pagina('dcasa_choferes.chofer_previa', {
            'chofer': chofer, 'pedido': entrega._vista_disponible(), 'cupo': self._cupo(lleva)})

    @http.route(RAIZ + '/entrega/<string:codigo>/tomar', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO)
    def tomar(self, codigo, **_parametros):
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        entrega = self._pedido(codigo, chofer)
        if not entrega:
            # La tomó otro chofer, ya no hace falta o el código no existe: la misma respuesta (nadie descubre códigos) y
            # la que más ayuda en la calle: «ya la tomó otro».
            _aviso(YA_NO_ESTA, 'error')
            return _a(RAIZ + '/entregas')
        if entrega.chofer_id == chofer:
            return _a(f'{RAIZ}/entrega/{codigo}')      # ya la tenía: un segundo toque no repite nada
        try:
            entrega._tomar(chofer)
        except (EntregaNoDisponible, TopeDePedidos, AccessError) as error:
            _aviso(error.args[0], 'error')
            return _a(RAIZ + '/entregas')
        _aviso('Listo, es tuya. Abajo ves adónde llevarla.', 'ok')
        return _a(f'{RAIZ}/entrega/{codigo}')

    @http.route(RAIZ + '/tomar-varios', type='http', auth='public', methods=['POST'], max_content_length=MAX_CUERPO)
    def tomar_varios(self, **_parametros):
        """Toma juntos los pedidos marcados en la lista (un viaje por lote). Cada uno es una entrega aparte, con su
        estado y su libro. Si el tope no deja tomarlos todos, no toma ninguno y dice cuántos caben."""
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        codigos = list(dict.fromkeys(c for c in request.httprequest.form.getlist('codigo') if isinstance(c, str)))
        if not codigos:
            _aviso(SIN_MARCAR, 'error')
            return _a(RAIZ + '/entregas')
        Entrega = request.env['dcasa.chofer.entrega'].sudo()
        entregas = Entrega
        for codigo in codigos[:MAX_DISPONIBLES]:
            entrega = self._pedido(codigo, chofer)
            if entrega and entrega.estado == 'disponible':
                entregas |= entrega
        if not entregas:
            _aviso(YA_NO_ESTA, 'error')
            return _a(RAIZ + '/entregas')
        try:
            tomadas, perdidas = entregas._tomar_varias(chofer)
        except (EntregaNoDisponible, TopeDePedidos, AccessError) as error:
            _aviso(error.args[0], 'error')
            return _a(RAIZ + '/entregas')
        texto = 'Listo, es tuyo. Abajo ves adónde llevarlo.' if len(tomadas) == 1 else \
            f'Listo, tomaste {len(tomadas)} pedidos. Abajo está tu ruta, en el orden que te sugerimos.'
        if perdidas:
            texto += (' De los que marcaste, uno ya lo había tomado otro chofer.' if len(perdidas) == 1 else
                      f' De los que marcaste, {len(perdidas)} ya los había tomado otro chofer.')
        _aviso(texto, 'ok')
        return _a(RAIZ + '/ruta' if len(tomadas) > 1 else f'{RAIZ}/entrega/{tomadas.codigo}')

    @http.route(RAIZ + '/entrega/<string:codigo>/dejar', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO)
    def dejar(self, codigo, motivo='', **_parametros):
        """El chofer deja un pedido que había tomado: vuelve a «disponible» para otro, con un motivo en el libro."""
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        # Un pedido que ya no lleva (lo acaba de dejar, lo cerró o es uno disponible) da el aviso de siempre; uno de
        # otro chofer o uno que no existe, el mismo 404.
        entrega = self._pedido(codigo, chofer)
        if not entrega:
            return _no_hay(chofer)
        if entrega.estado != 'tomada' or entrega.chofer_id != chofer:
            _aviso('Ese pedido ya no lo llevas: no se repite nada.', 'info')
            return _a(RAIZ + '/entregas')
        motivo = motivo if isinstance(motivo, str) else ''
        try:
            entrega._dejar(chofer, motivo)
        except EntregaNoDisponible as error:
            _aviso(error.args[0], 'error')
            return _a(RAIZ + '/entregas')
        except UserError as error:      # falta el motivo…
            return self._pedido_con_error(entrega, chofer, error.args[0], resultado='dejar', nota=motivo)
        _aviso('Listo: dejaste el pedido. Ya lo puede tomar otro chofer y tú dejas de ver su dirección.', 'ok')
        return _a(RAIZ + '/entregas')

    @http.route(RAIZ + '/entrega/<string:codigo>/en-camino', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO)
    def en_camino(self, codigo, **_parametros):
        """«Ya voy en camino»: el chofer sale con el pedido (sigue siendo suyo; el cliente y la tienda ven «En
        camino»)."""
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        entrega = self._pedido(codigo, chofer, mio=True)
        if not entrega:
            return _no_hay(chofer)
        try:
            entrega._salir(chofer)
        except EntregaNoDisponible as error:
            _aviso(error.args[0], 'error')
            return _a(RAIZ + '/entregas')
        _aviso('Listo: la tienda y el cliente ven que vas en camino. ¡Buen viaje!', 'ok')
        return _a(RAIZ + '/entrega/' + entrega.codigo)

    @http.route(RAIZ + '/entrega/<string:codigo>/marcar', type='http', auth='public', methods=['POST'],
                max_content_length=MAX_CUERPO_FOTO)
    def marcar(self, codigo, resultado='', nota='', **_parametros):
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        entrega = self._pedido(codigo, chofer, mio=True)
        if not entrega:
            return _no_hay(chofer)
        if entrega.estado != 'tomada':
            _aviso('Ese viaje ya lo marcaste: no se repite nada.', 'info')
            return _a(RAIZ + '/entregas')
        archivo = request.httprequest.files.get('foto')
        foto = archivo.read(casa.MAX_FOTO_BYTES + 1) if archivo and archivo.filename else b''
        if foto and not _FOTOS_A_LA_VEZ.acquire(blocking=False):
            return self._pedido_con_error(
                entrega, chofer, 'Estamos recibiendo otras fotos. Intenta otra vez en unos segundos.',
                resultado=resultado, nota=nota)
        try:
            entrega._marcar(chofer, resultado if isinstance(resultado, str) else '', nota, foto or None)
        except EntregaNoDisponible as error:
            _aviso(error.args[0], 'error')
            return _a(RAIZ + '/entregas')
        except UserError as error:      # la nota que falta, una foto que no sirve…
            return self._pedido_con_error(entrega, chofer, error.args[0], resultado=resultado, nota=nota)
        finally:
            if foto:
                _FOTOS_A_LA_VEZ.release()
        _aviso(f"Listo: quedó anotado como «{reglas.RESULTADOS[resultado]['texto']}».", 'ok')
        return _a(RAIZ + '/entregas')

    def _pedido_con_error(self, entrega, chofer, error, resultado='', nota=''):
        return _pagina('dcasa_choferes.chofer_pedido', {
            'chofer': chofer, 'pedido': entrega._vista_tomada(), 'resultados': reglas.RESULTADOS, 'error': error,
            'abierto': resultado if resultado in reglas.RESULTADOS or resultado == 'dejar' else '',
            'nota': reglas.nota_limpia(nota)})

    @http.route(RAIZ + '/entrega/<string:codigo>/fachada', type='http', auth='public', methods=['GET'])
    def fachada(self, codigo, **_parametros):
        chofer, salida = self._con_sesion()
        if salida or _limite():
            return request.make_response('Not Found', status=404, headers=_cabeceras(**{
                'Content-Type': 'text/plain; charset=utf-8'}))
        entrega = self._pedido(codigo, chofer, mio=True)
        jpeg = entrega._fachada_jpeg() if entrega and entrega.estado == 'tomada' else None
        if not jpeg:
            return request.make_response('Not Found', status=404, headers=_cabeceras(**{
                'Content-Type': 'text/plain; charset=utf-8'}))
        return request.make_response(jpeg, headers=_cabeceras(**{
            'Content-Type': 'image/jpeg', 'Content-Disposition': 'inline; filename="casa.jpg"',
            'Content-Security-Policy': "default-src 'none'; sandbox", 'Cross-Origin-Resource-Policy': 'same-origin'}))
