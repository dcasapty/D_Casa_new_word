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


def _lista_de_textos(valor):
    """Una lista de textos limpios; ``[]`` si no vino; ``None`` si vino pero no es una lista (no se entiende)."""
    if valor is None:
        return []
    if not isinstance(valor, list):
        return None
    return [elemento.strip()[:MAX_LARGO_AVISO] for elemento in valor
            if isinstance(elemento, str) and elemento.strip()][:MAX_AVISOS]


class JuanClienteRevisar(models.AbstractModel):
    _inherit = 'dcasa.juan.cliente'

    # ------------------------------------------------------------------
    # La guardia de salida
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def revisar_texto(self, texto, canal='whatsapp_qr', precios_ok=None):
        """Pasa un texto por la guardia de salida de Juan. Devuelve SIEMPRE
        ``{'ok': bool, 'texto': str, 'quitado': [..], 'avisos': [..], 'causa': str|None}``.

        * ``ok=True``: ``texto`` es lo que SÍ puede salir (el Worker le quitó lo grave; ``quitado`` dice qué, ``avisos``
          lo que hay que mirar). Un texto vacío no tiene nada que revisar: ``ok=True`` con ``texto=''``, sin llamar.
        * ``ok=False``: NO se envía. ``causa='no_se_pudo_revisar'`` si el Worker no está configurado, no contestó,
          contestó un error o algo que no se entiende; ``texto`` viene vacío (nunca el original). También si la guardia
          quitó todo (no queda nada que enviar): ahí ``quitado`` y ``avisos`` traen qué se quitó.

        ``precios_ok``: los montos que sí se pueden decir (``['$1,234.00']``: los de la cotización o factura de Odoo).
        Sin ellos, el Worker solo deja pasar los del catálogo.
        """
        try:
            return self._revisar_texto(texto, canal, precios_ok)
        except Exception as error:   # una guardia que se cae no deja pasar nada
            _logger.warning('Juan: la revisión de un texto falló por dentro (%s): no se envía.', type(error).__name__)
            return self._revision_fallida()

    @api.model
    def _revision_fallida(self, quitado=None, avisos=None):
        return {'ok': False, 'texto': '', 'quitado': list(quitado or []), 'avisos': list(avisos or []),
                'causa': CAUSA_NO_SE_PUDO_REVISAR}

    @api.model
    def _revisar_texto(self, texto, canal, precios_ok):
        texto = texto if isinstance(texto, str) else ''
        if not texto.strip():
            return {'ok': True, 'texto': '', 'quitado': [], 'avisos': [], 'causa': None}
        if isinstance(precios_ok, (set, frozenset)):
            precios_ok = sorted(precios_ok, key=str)
        elif not isinstance(precios_ok, (list, tuple)):
            precios_ok = ()   # nada, o algo que no es una lista de montos (una cadena suelta no lo es)
        precios = [str(precio).strip()[:MAX_LARGO_PRECIO] for precio in precios_ok
                   if precio is not None and str(precio).strip()][:MAX_PRECIOS_OK]
        datos = {'texto': texto, 'canal': canal if isinstance(canal, str) and canal else 'whatsapp_qr',
                 'precios_ok': precios}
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
        if not isinstance(limpio, str) or quitado is None or avisos is None:
            _logger.warning('Juan: el Worker contestó algo que no se entiende a /odoo/revisar: no se envía.')
            return self._revision_fallida()
        if not limpio.strip():
            # La guardia lo quitó todo: no queda nada que enviar.
            return self._revision_fallida(quitado, avisos)
        return {'ok': True, 'texto': limpio, 'quitado': quitado, 'avisos': avisos, 'causa': None}

    # ------------------------------------------------------------------
    # Tres versiones del mensaje
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def sugerir_versiones(self, conversacion_id, canal, id_externo, mensajes, nombre=None, interes=None,
                          etiquetas=None):
        """Tres versiones de un mensaje (suave · medio · directo): ``POST /odoo/sugerir`` con ``versiones: true``.

        Devuelve ``{'ok': True, 'versiones': [{'tono', 'texto'}, ...], 'avisos': [..], 'modelo': str, 'causa': None}``
        o, con el mismo estilo de errores que ``sugerir``, ``{'ok': False, 'versiones': [], 'causa', 'error', ...}``
        (``causa``: ``sin_configurar`` · ``sin_conexion`` · ``tardo`` · lo que dijo el Worker · ``error``). No envía
        nada. Cada versión que no traiga ``tono`` y ``texto`` se descarta; sin ninguna válida es un error.
        """
        datos = {'conversacion_id': conversacion_id, 'canal': canal, 'id_externo': id_externo, 'mensajes': mensajes,
                 'nombre': nombre or '', 'interes': interes or '', 'etiquetas': etiquetas or [], 'versiones': True}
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
