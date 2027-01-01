"""Odoo → Worker ``juan``: la guardia de salida para lo que escribe una persona o un agente, y las tres versiones.

Contrato C2 de docs/ZONA_DE_ATAQUE.md (Bearer ``JUAN_WORKER_TOKEN``, como el resto de ``/odoo/*``):

* ``POST /odoo/revisar``  — corre la guardia de salida de Juan (``analizar`` + ``quitarGraves``) sobre un texto que
  escribió una persona o un agente: sin precios sin «+ ITBMS», sin cifras inventadas, sin promesas, sin «remate».
* ``POST /odoo/sugerir`` con ``versiones: true`` — tres versiones del mensaje (suave · medio · directo).

``revisar_texto`` FALLA CERRADO: si no se puede revisar (el Worker no está configurado, no contesta, contesta un error o
algo que no se entiende), devuelve ``ok=False`` con ``causa='no_se_pudo_revisar'`` y quien llama NO envía. Nunca lanza
una excepción y nunca devuelve el texto original como bueno. Esos textos no se escriben en ningún registro (solo la
causa y el estado HTTP).
"""
import logging
import re
import time

from odoo import api, models

from .cliente_worker_panel import (
    CAUSAS_DEL_WORKER,
    PAUSA_ANTES_DE_REINTENTAR,
    REINTENTAR_SI_FALLO_ANTES_DE,
    TIMEOUT_SUGERIR,
)

_logger = logging.getLogger(__name__)

CAUSA_NO_SE_PUDO_REVISAR = 'no_se_pudo_revisar'
# La revisión es una función pura del Worker (sin IA ni catálogo): contesta en milisegundos. Si no lo hace en este
# plazo, no se envía.
TIMEOUT_REVISAR = (3.05, 12)
MAX_PRECIOS_OK = 200
MAX_LARGO_PRECIO = 40
MAX_AVISOS = 50
MAX_LARGO_AVISO = 500
MAX_VERSIONES = 6
MAX_LARGO_TONO = 20
MAX_EXISTENCIAS_OK = 200
# Las etiquetas de existencias que Odoo puede respaldar (el Worker solo lee «pocas»).
ETIQUETAS_DE_EXISTENCIAS = ('pocas',)
# Los teléfonos y cuentas de D'CASA que la guardia deja decir (``datos_ok``): pocos y cortos (el Worker los lee con el
# mismo tope de 60 letras por dato).
MAX_DATOS_OK = 10
MAX_LARGO_DATO = 60
# La causa con la que la guardia dice «esto no pasa la revisión de la marca» (la misma palabra que ``sugerir``).
CAUSA_REVISION = 'revision'


def _lista_de_textos(valor):
    """Una lista de textos limpios; ``[]`` si no vino; ``None`` si vino pero no es una lista (no se entiende)."""
    if valor is None:
        return []
    if not isinstance(valor, list):
        return None
    return [elemento.strip()[:MAX_LARGO_AVISO] for elemento in valor
            if isinstance(elemento, str) and elemento.strip()][:MAX_AVISOS]


def _montos_como_texto(montos):
    """Una lista de montos como textos cortos (``['$1,234.00']``); lo que no es una lista no respalda ninguno."""
    if isinstance(montos, (set, frozenset)):
        montos = sorted(montos, key=str)
    elif not isinstance(montos, (list, tuple)):
        return []   # nada, o algo que no es una lista de montos (una cadena suelta no lo es)
    return [str(monto).strip()[:MAX_LARGO_PRECIO] for monto in montos
            if monto is not None and str(monto).strip()][:MAX_PRECIOS_OK]


def _dato_de_contacto(valor):
    """Un teléfono o una cuenta de la empresa como lo lee la guardia: solo dígitos (con el 507 de Panamá si son 8, como
    ``website._dcasa_whatsapp_numero``). ``''`` si no trae una cifra de teléfono o cuenta (7 o más dígitos)."""
    if not isinstance(valor, str):
        return ''
    digitos = re.sub(r'\D', '', valor)
    if len(digitos) == 8:
        digitos = f'507{digitos}'
    return digitos if 7 <= len(digitos) <= MAX_LARGO_DATO else ''


def _emojis_y_modo(emojis_ok, modo, autor, ofertas_ok=None):
    """Los dos extras del 2026-12-19: ``emojis_ok`` (solo ``True`` viaja) y ``modo: 'avisar'`` (solo con una persona:
    a un agente nunca se le avisa en vez de quitar). ``ofertas_ok`` (2026-12-31) viaja solo con un agente."""
    extras = {}
    if emojis_ok is True:
        extras['emojis_ok'] = True
    if modo == 'avisar' and autor == 'persona':
        extras['modo'] = 'avisar'
    if ofertas_ok is True and autor == 'agente':
        extras['ofertas_ok'] = True
    return extras


class JuanClienteRevisar(models.AbstractModel):
    _inherit = 'dcasa.juan.cliente'

    # ------------------------------------------------------------------
    # La guardia de salida
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def revisar_texto(self, texto, canal='whatsapp_qr', precios_ok=None, *, autor=None, zona=None,
                      precios_producto=None, existencias_ok=None, disponibilidad_ok=None, emojis_ok=None, modo=None,
                      ofertas_ok=None):
        """Pasa un texto por la guardia de salida de Juan. Devuelve SIEMPRE
        ``{'ok': bool, 'texto': str, 'quitado': [..], 'avisos': [..], 'causa': str|None}``.

        * ``ok=True``: ``texto`` es lo que SÍ puede salir (el Worker le quitó lo grave; ``quitado`` dice qué, ``avisos``
          lo que hay que mirar). Un texto vacío no tiene nada que revisar: ``ok=True`` con ``texto=''``, sin llamar.
        * ``ok=False``: NO se envía; ``texto`` viene vacío (nunca el original).
          ``causa='no_se_pudo_revisar'`` si el Worker no está configurado, no contestó, contestó un error o algo que
          no se entiende. ``causa='revision'`` si la guardia quitó TODO (no queda nada que enviar): ``quitado`` y
          ``avisos`` dicen qué se quitó y por qué.

        ``precios_ok``: los montos que sí se pueden decir (``['$1,234.00']``: los de la cotización o factura de Odoo).
        Sin ellos, el Worker solo deja pasar los del catálogo. Extras opcionales (solo viajan si se dan; sin ellos, la
        revisión más estricta): ``autor`` («persona» puede decir «soy Hillary de D'CASA»; «agente», nunca que es una
        persona), ``zona`` (la llave ``estado['zona']`` del contrato C1: deja pasar un descuento dicho con su porcentaje
        y dentro del tope), ``precios_producto`` (precios de lista: si se dicen sin «+ ITBMS», se les agrega) y
        ``existencias_ok`` (unidades que dijo la herramienta de existencias; solo valen con ``zona``) y
        ``disponibilidad_ok`` (etiquetas de existencias que Odoo respalda, como ``['pocas']``: sin ella, «quedan pocas»
        se quita).

        Desde el 2026-12-19 (paridad con Conversaciones, pedido del dueño): ``emojis_ok=True`` conserva los emojis sin
        la llave ``zona`` (las herramientas de Conversaciones del MCP); ``modo='avisar'`` (SOLO con ``autor='persona'``)
        no le quita oraciones a una persona: el texto sale como lo escribió y lo dudoso vuelve en ``a_revisar`` (y en
        ``avisos``); solo se quita lo que protege el dinero y los datos del cliente. Con un Worker que todavía no sabe
        de estos campos, la revisión sigue estricta (nunca más floja). ``a_revisar`` solo viene si trae algo.

        ``ofertas_ok=True`` (Abrinay, 2026-12-31; SOLO con ``autor='agente'``): la frase cuyo único problema es una
        oferta sin respaldo (envío gratis, descuento, «solo por hoy») sale y vuelve en ``a_revisar``. Lo pide la Zona
        para los asistentes conectados por el MCP; Juan y Sofía no pasan por aquí.
        """
        try:
            return self._revisar_texto(texto, canal, precios_ok, autor, zona, precios_producto, existencias_ok,
                                       disponibilidad_ok, emojis_ok=emojis_ok, modo=modo, ofertas_ok=ofertas_ok)
        except Exception as error:   # una guardia que se cae no deja pasar nada
            _logger.warning('Juan: la revisión de un texto falló por dentro (%s): no se envía.', type(error).__name__)
            return self._revision_fallida()

    @api.model
    def _datos_de_la_empresa(self):
        """Los teléfonos y cuentas REALES de D'CASA que un mensaje sí puede decir (``datos_ok`` de ``/odoo/revisar``):

        * el WhatsApp de ventas del sitio y el teléfono de la empresa (los mismos de ``tienda.datos_tienda``);
        * el número de cada cuenta bancaria ya cargada en la ficha de la empresa (``acc_number``).

        Nada se inventa: sin fuentes, ``[]`` (y la guardia quita cualquier teléfono o cuenta). Nunca sale un dato de un
        cliente: solo la empresa y el sitio. Un fallo al leerlos deja ``[]`` (la guardia queda más estricta).
        """
        try:
            empresa = self.env.company.sudo()
            website = self.env['website'].sudo().search([], order='sequence, id', limit=1)
            crudos = [website.dcasa_whatsapp_number if website else '', empresa.phone]
            crudos += empresa.partner_id.bank_ids.mapped('acc_number')
            datos = []
            for crudo in crudos:
                dato = _dato_de_contacto(crudo)
                if dato and dato not in datos:
                    datos.append(dato)
            return datos[:MAX_DATOS_OK]
        except Exception as error:   # sin datos de la empresa la revisión sigue, solo más estricta
            _logger.warning('Juan: no se pudieron leer los datos de la empresa para la revisión (%s).',
                            type(error).__name__)
            return []

    @api.model
    def _revision_fallida(self, quitado=None, avisos=None, causa=CAUSA_NO_SE_PUDO_REVISAR):
        return {'ok': False, 'texto': '', 'quitado': list(quitado or []), 'avisos': list(avisos or []),
                'causa': causa}

    @api.model
    def _revisar_texto(self, texto, canal, precios_ok, autor, zona, precios_producto, existencias_ok,
                       disponibilidad_ok=None, emojis_ok=None, modo=None, ofertas_ok=None):
        texto = texto if isinstance(texto, str) else ''
        if not texto.strip():
            return {'ok': True, 'texto': '', 'quitado': [], 'avisos': [], 'causa': None}
        datos = {'texto': texto, 'canal': canal if isinstance(canal, str) and canal else 'whatsapp_qr',
                 'precios_ok': _montos_como_texto(precios_ok),
                 # Los datos reales de D'CASA (WhatsApp, cuenta): sin ellos la guardia quita todo teléfono o cuenta.
                 'datos_ok': self._datos_de_la_empresa()}
        if autor in ('persona', 'agente'):
            datos['autor'] = autor
        datos.update(_emojis_y_modo(emojis_ok, modo, autor, ofertas_ok))
        if isinstance(zona, dict):
            datos['zona'] = zona
        if precios_producto is not None:
            datos['precios_producto'] = _montos_como_texto(precios_producto)
        if isinstance(existencias_ok, (list, tuple, set, frozenset)):
            datos['existencias_ok'] = sorted(
                {n for n in existencias_ok if isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 100_000}
            )[:MAX_EXISTENCIAS_OK]
        if isinstance(disponibilidad_ok, (list, tuple, set, frozenset)):
            datos['disponibilidad_ok'] = sorted({e for e in disponibilidad_ok if e in ETIQUETAS_DE_EXISTENCIAS})
        inicio = time.monotonic()
        respuesta = self._pedir('POST', '/odoo/revisar', datos, timeout=TIMEOUT_REVISAR)
        if respuesta['causa'] == 'sin_conexion' and time.monotonic() - inicio < REINTENTAR_SI_FALLO_ANTES_DE:
            # Revisar no escribe nada ni gasta IA: si la red se cortó, se vuelve a intentar una vez.
            time.sleep(PAUSA_ANTES_DE_REINTENTAR)
            respuesta = self._pedir('POST', '/odoo/revisar', datos, timeout=TIMEOUT_REVISAR)
        cuerpo = respuesta['cuerpo']
        if (respuesta['sin_configurar'] or not respuesta['conectado'] or respuesta['error']
                or respuesta['estado_http'] != 200 or cuerpo.get('ok') is not True):
            _logger.warning('Juan: no se pudo revisar un texto (configurado=%s, conectado=%s, http=%s, causa=%s): '
                            'no se envía.', not respuesta['sin_configurar'], respuesta['conectado'],
                            respuesta['estado_http'], respuesta['causa'] or cuerpo.get('causa'))
            return self._revision_fallida()
        limpio = cuerpo.get('texto')
        quitado = _lista_de_textos(cuerpo.get('quitado'))
        avisos = _lista_de_textos(cuerpo.get('avisos'))
        a_revisar = _lista_de_textos(cuerpo.get('a_revisar'))
        if not isinstance(limpio, str) or quitado is None or avisos is None or a_revisar is None:
            _logger.warning('Juan: el Worker contestó algo que no se entiende a /odoo/revisar: no se envía.')
            return self._revision_fallida()
        if not limpio.strip():
            # La guardia lo quitó todo (el Worker contesta ok con texto vacío): no queda nada que enviar.
            return self._revision_fallida(quitado, avisos, causa=CAUSA_REVISION)
        revision = {'ok': True, 'texto': limpio, 'quitado': quitado, 'avisos': avisos, 'causa': None}
        if a_revisar:
            revision['a_revisar'] = a_revisar
        return revision

    # ------------------------------------------------------------------
    # Tres versiones del mensaje
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def sugerir_versiones(self, conversacion_id, canal, id_externo, mensajes, nombre=None, interes=None,
                          etiquetas=None, *, zona=None, primer_mensaje=False):
        """Tres versiones de un mensaje (suave · medio · directo): ``POST /odoo/sugerir`` con ``versiones: true``.

        Devuelve ``{'ok': True, 'versiones': [{'tono', 'texto'}, ...], 'avisos': [..], 'modelo': str, 'causa': None}``
        o, con el mismo estilo de errores que ``sugerir``, ``{'ok': False, 'versiones': [], 'causa', 'error', ...}``
        (``causa``: ``sin_configurar`` · ``sin_conexion`` · ``tardo`` · lo que dijo el Worker · ``error``). No envía
        nada. Cada versión que no traiga ``tono`` y ``texto`` se descarta; sin ninguna válida es un error. ``zona``
        (opcional): la llave ``estado['zona']`` del contrato C1; con ella, las tres versiones siguen el modo Zona.
        ``primer_mensaje`` (2026-12-14): el primer mensaje de seguimiento a ese cliente (el envío masivo de la Zona); el
        Worker lo pide más cálido y concreto (su nombre, lo que preguntó, una sola pregunta).
        """
        datos = {'conversacion_id': conversacion_id, 'canal': canal, 'id_externo': id_externo, 'mensajes': mensajes,
                 'nombre': nombre or '', 'interes': interes or '', 'etiquetas': etiquetas or [], 'versiones': True}
        if isinstance(zona, dict):
            datos['zona'] = zona
        if primer_mensaje is True:
            datos['primer_mensaje'] = True
        inicio = time.monotonic()
        respuesta = self._pedir('POST', '/odoo/sugerir', datos, timeout=TIMEOUT_SUGERIR)
        if respuesta['causa'] == 'sin_conexion' and time.monotonic() - inicio < REINTENTAR_SI_FALLO_ANTES_DE:
            time.sleep(PAUSA_ANTES_DE_REINTENTAR)
            respuesta = self._pedir('POST', '/odoo/sugerir', datos, timeout=TIMEOUT_SUGERIR)
        ms = int((time.monotonic() - inicio) * 1000)
        cuerpo = respuesta['cuerpo']
        error = None
        if respuesta['sin_configurar']:
            causa = 'sin_configurar'
        elif not respuesta['conectado']:
            causa = respuesta['causa'] or 'sin_conexion'
        elif respuesta['error'] or cuerpo.get('ok') is False:
            causa = cuerpo.get('causa') if cuerpo.get('causa') in CAUSAS_DEL_WORKER else 'error'
        else:
            versiones = cuerpo.get('versiones')
            if not isinstance(versiones, list):
                # Un Worker que todavía no sabe de versiones contesta un solo texto: no se inventan tres.
                causa = 'error'
                error = 'El Worker de Juan no devolvió las versiones del mensaje (¿falta desplegar Juan?).'
            else:
                validas = [{'tono': version['tono'].strip()[:MAX_LARGO_TONO], 'texto': version['texto'].strip()}
                           for version in versiones
                           if isinstance(version, dict) and isinstance(version.get('tono'), str)
                           and version['tono'].strip() and isinstance(version.get('texto'), str)
                           and version['texto'].strip()][:MAX_VERSIONES]
                if validas:
                    return {'ok': True, 'versiones': validas, 'avisos': _lista_de_textos(cuerpo.get('avisos')) or [],
                            'modelo': str(cuerpo.get('modelo') or '')[:80], 'causa': None, 'ms': ms,
                            'estado_http': respuesta['estado_http']}
                causa = 'vacio'
                error = 'El Worker de Juan no escribió ninguna versión.'
        return {'ok': False, 'versiones': [], 'avisos': [], 'modelo': '', 'causa': causa, 'ms': ms,
                'estado_http': respuesta['estado_http'],
                'error': error or respuesta['error'] or str(cuerpo.get('error') or '')[:300]
                or 'El Worker no pudo redactar las versiones.',
                'respaldo_sin_clave': str(cuerpo.get('respaldo_sin_clave') or '')[:40],
                'sin_configurar': respuesta['sin_configurar']}
