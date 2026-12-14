"""La IA redacta los mensajes; la plantilla es el respaldo (docs/SOFIA.md, «Quién escribe cada mensaje»).

Lo que Sofía propone a las vendedoras y lo que la Zona de Ataque manda en su envío masivo nace con el texto de la
PLANTILLA (rápido y garantizado). Un segundo paso, un cron corto en tandas pequeñas, lo reemplaza por el que redacta
Juan (``dcasa.juan.cliente.sugerir_versiones``, la versión «medio») leyendo los últimos mensajes de ese cliente. Si la
IA no está, no contesta, el cliente no tiene mensajes que sirvan de contexto, el texto trae un ``[CONFIRMAR…]`` o una
llave sin llenar, es muy largo o no pasa la guardia de salida, se queda la plantilla y se anota por qué: es un
respaldo, no un error.

Este módulo trae lo común (lo usan Sofía aquí y la Zona de Ataque):

* reglas puras (``texto_de_ia_valido``, ``elegir_version``, ``NOTAS_DE_RESPALDO``);
* ``dcasa.sofia.redaccion`` (un modelo abstracto): ``_ia_pedir`` (una llamada al Worker, ya validada),
``_ia_guardia`` (la guardia de salida sobre el texto de la IA) y ``_ia_corrida`` (la vuelta del cron: tiempo máximo,
un fallo no frena a los demás y, si el Worker falla dos veces seguidas, se detiene para no gastar IA en vano).

El gasto de IA lo cuenta el Worker (cada llamada a ``/odoo/sugerir`` queda en su registro de gasto y respeta el
presupuesto mensual de Juan): aquí solo se hacen pocas llamadas, de a una, y se para si Juan está apagado.
"""
import logging
import re
import time

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.addons.dcasa_conversaciones.models.conversacion_panel_extra import AVISOS_DE_SUGERIR
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from . import reglas as R

_logger = logging.getLogger(__name__)

TONO_QUE_SE_USA = 'medio'
# Límites del algoritmo (no son cifras de negocio): una vuelta del cron no se come la petición ni el gasto de IA.
RENGLONES_POR_CORRIDA = 12
SEGUNDOS_PARA_EMPEZAR_OTRO = 60      # el cron de Odoo se corta a los 120 s y una llamada a la IA puede tardar hasta 55
FALLOS_SEGUIDOS_PARA_PARAR = 2
INTENTOS_DEL_CRON = 3                # veces que el cron le pide un mismo mensaje a la IA antes de dejar la plantilla
MAX_INTENTOS_POR_MENSAJE = 8         # con «Redactar de nuevo» a mano también hay un tope
MAX_INTERES = 300                    # lo que el Worker lee de «interés»
_CONFIRMAR = re.compile(r'\[\s*CONFIRMAR', re.IGNORECASE)

# Por qué quedó la plantilla (en palabras sencillas, para la persona que mira).
NOTAS_DE_RESPALDO = {
    'sin_cliente': 'El cliente no tiene mensajes recientes que la IA pueda leer.',
    'sin_configurar': 'La IA todavía no está conectada.',
    'sin_clave': 'A la IA le falta su clave.',
    'apagada': 'Juan está apagado.',
    'tardo': 'La IA tardó demasiado.',
    'no_disponible': 'La IA no estaba disponible.',
    'sin_conexion': 'No se pudo hablar con la IA.',
    'vacio': 'La IA no escribió nada.',
    'revision': 'El texto de la IA no pasó la revisión de la marca.',
    'error': 'La IA no pudo redactarlo.',
    'confirmar': 'La IA dejó algo por confirmar y eso no se manda así.',
    'llaves': 'El texto de la IA traía una llave sin llenar.',
    'largo': 'El texto de la IA salió demasiado largo.',
    'guardia': 'La guardia de salida no dejó pasar el texto de la IA.',
}
# Lo que no mejora con otro intento (se queda la plantilla), lo que sí puede (se reintenta) y lo que para toda la
# vuelta.
CAUSAS_DEFINITIVAS = frozenset({'sin_cliente', 'confirmar', 'llaves', 'largo', 'guardia'})
CAUSAS_QUE_PARAN = frozenset({'sin_configurar', 'sin_clave', 'apagada'})


def nota_de(causa):
    """La frase sencilla de por qué quedó la plantilla."""
    return NOTAS_DE_RESPALDO.get(causa) or NOTAS_DE_RESPALDO['error']


def elegir_version(versiones):
    """El texto de la versión «medio» (o la primera que haya); ``''`` si no hay ninguna."""
    versiones = [v for v in versiones or () if isinstance(v, dict) and isinstance(v.get('texto'), str)]
    elegida = next((v for v in versiones if v.get('tono') == TONO_QUE_SE_USA), versiones[0] if versiones else None)
    return (elegida or {}).get('texto', '').strip()


def texto_de_ia_valido(texto, largo_maximo):
    """``(texto, causa)``: el texto de la IA limpio y sin causa, o ``''`` con la causa por la que no sirve (un
    ``[CONFIRMAR…]`` sin completar, una llave sin llenar, vacío o más largo que ``largo_maximo``)."""
    texto = '\n'.join(linea.rstrip() for linea in (texto or '').strip().splitlines()).strip()
    if not texto:
        return '', 'vacio'
    if _CONFIRMAR.search(texto):
        return '', 'confirmar'
    if R.tiene_llaves(texto):
        return '', 'llaves'
    if len(texto) > largo_maximo:
        return '', 'largo'
    return texto, ''


def firmar(texto, nombre):
    """El texto con el nombre de quien lo envía: si ya dice su nombre (la IA se presentó), tal cual; si no, una línea de
    firma al final («— Hillary»), como la plantilla que dice «soy {vendedora}»."""
    if not nombre or nombre.lower() in (texto or '').lower():
        return texto
    return f'{texto}\n\n— {nombre}'


def interes_corto(*partes):
    """Lo que se le dice a la IA de lo que le interesó al cliente: sus partes unidas y recortadas a lo que el Worker
    lee."""
    return ' · '.join(' '.join(str(p).split()) for p in partes if p and str(p).strip())[:MAX_INTERES]


class SofiaRedaccion(models.AbstractModel):
    _name = 'dcasa.sofia.redaccion'
    _description = 'Ayudas para que la IA redacte los mensajes'

    @api.model
    def _ia_listo(self):
        """``(sí, causa)``: ¿se le puede pedir un texto a la IA ahora? Con Juan apagado (el interruptor general de
        Ajustes) o sin conectar, no se gasta nada."""
        if not self.env['dcasa.juan.cliente'].configurado():
            return False, 'sin_configurar'
        if not self.env['dcasa.juan.ajustes'].obtener().bot_activo_global:
            return False, 'apagada'
        return True, ''

    @api.model
    def _ia_pedir(self, conversacion_id, canal, id_externo, mensajes, nombre, interes, etiquetas, *, zona=None,
                  largo_maximo=1000, primer_mensaje=False):
        """Le pide a Juan el próximo mensaje (la versión «medio») y lo valida. Devuelve ``{ok, texto, causa, modelo,
        avisos}``; sin texto que sirva, ``ok=False`` con la ``causa`` (nunca se inventa un texto). El texto del cliente
        viaja como DATO (la lista ``mensajes``), nunca como instrucción. Sin un mensaje del cliente no se pregunta: el
        Worker lo rechaza y no hay nada a lo que responder. ``primer_mensaje``: el primer mensaje de seguimiento a ese
        cliente (el envío masivo de la Zona): el Worker lo pide más cálido y concreto."""
        malo = {'ok': False, 'texto': '', 'modelo': '', 'avisos': []}
        if not any(m.get('autor') == 'cliente' for m in mensajes or ()):
            return {**malo, 'causa': 'sin_cliente'}
        # La llave solo viaja cuando hace falta: un Odoo o una prueba que no la conoce sigue igual.
        extra = {'primer_mensaje': True} if primer_mensaje else {}
        respuesta = self.env['dcasa.juan.cliente'].sugerir_versiones(
            conversacion_id, canal, id_externo, mensajes, nombre=nombre, interes=interes, etiquetas=etiquetas,
            zona=zona, **extra)
        if not respuesta.get('ok'):
            causa = respuesta.get('causa')
            return {**malo, 'causa': causa if causa in AVISOS_DE_SUGERIR or causa in NOTAS_DE_RESPALDO else 'error'}
        texto, causa = texto_de_ia_valido(elegir_version(respuesta.get('versiones')), largo_maximo)
        if causa:
            return {**malo, 'causa': causa}
        return {'ok': True, 'texto': texto, 'causa': None, 'modelo': str(respuesta.get('modelo') or '')[:80],
                'avisos': [str(a)[:200] for a in (respuesta.get('avisos') or []) if isinstance(a, str)][:5]}

    @api.model
    def _ia_guardia(self, texto, canal, *, precios_ok=None, zona=None, autor='persona', permitir_quitado=False):
        """El texto por la guardia de salida de Juan (``revisar_texto``). Devuelve ``{texto, causa, quitado, avisos}``:
        ``causa`` vacía si pasó. Falla cerrado: si la guardia no contesta o no deja pasar el texto, ``causa='guardia'``.
        Si le quitó algo (un mensaje a medias), el texto de la IA no sirve y se queda la plantilla, salvo con
        ``permitir_quitado`` (lo que escribió una persona: se guarda ya limpio y se le avisa qué se quitó)."""
        revisar = getattr(self.env['dcasa.juan.cliente'], 'revisar_texto', None)
        respuesta = revisar(texto, canal, precios_ok=precios_ok or [], autor=autor, zona=zona) if revisar else None
        if not isinstance(respuesta, dict) or not respuesta.get('ok') or not (respuesta.get('texto') or '').strip():
            return {'texto': '', 'causa': 'guardia', 'quitado': [], 'avisos': []}
        quitado = [str(q)[:200] for q in respuesta.get('quitado') or ()][:10]
        avisos = [str(a)[:200] for a in respuesta.get('avisos') or () if isinstance(a, str)][:5]
        if quitado and not permitir_quitado:
            return {'texto': '', 'causa': 'guardia', 'quitado': quitado, 'avisos': avisos}
        return {'texto': respuesta['texto'].strip(), 'causa': '', 'quitado': quitado, 'avisos': avisos}

    @api.model
    def _ia_corrida(self, registros, procesar):
        """La vuelta del cron: ``procesar(registro)`` para cada uno, de a uno y con tiempo máximo. ``procesar`` devuelve
        ``{'veredicto': 'ia' | 'respaldo' | 'omitido', 'causa': …}``. Un registro que falla no frena a los demás;
        dos fallos seguidos del Worker, o un error que le va a pasar igual a todos (la IA sin conectar o sin clave), la
        detienen. Antes de cada llamada al Worker se confirma lo hecho y la transacción se abre de nuevo (el Worker
        tarda y llama de vuelta a Odoo). Devuelve ``{'ia': n, 'respaldo': n, 'omitidos': n, 'paro': causa}``."""
        cuenta = {'ia': 0, 'respaldo': 0, 'omitidos': 0, 'paro': ''}
        inicio = time.monotonic()
        seguidos = 0
        for registro in registros[:RENGLONES_POR_CORRIDA]:
            if time.monotonic() - inicio > SEGUNDOS_PARA_EMPEZAR_OTRO:
                break
            transaccion.confirmar(self.env)
            try:
                resultado = procesar(registro)
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                transaccion.deshacer(self.env)   # alguien tocó ese mensaje mientras la IA lo redactaba: se deja en paz
                cuenta['omitidos'] += 1
                continue
            except Exception:   # noqa: BLE001 — un mensaje que falla nunca frena a los demás
                transaccion.deshacer(self.env)
                _logger.exception('Redacción con IA: falló %s %s', registro._name, registro.id)
                cuenta['omitidos'] += 1
                seguidos += 1
                if seguidos >= FALLOS_SEGUIDOS_PARA_PARAR:
                    cuenta['paro'] = 'error'
                    break
                continue
            transaccion.confirmar(self.env)
            veredicto, causa = resultado.get('veredicto'), resultado.get('causa') or ''
            if veredicto == 'ia':
                cuenta['ia'] += 1
                seguidos = 0
            elif veredicto == 'respaldo':
                cuenta['respaldo'] += 1
                # Una causa del Worker (no del texto ni del cliente) dos veces seguidas: no se gasta más hoy.
                if causa in CAUSAS_QUE_PARAN:
                    cuenta['paro'] = causa
                    break
                seguidos = seguidos + 1 if causa in ('tardo', 'no_disponible', 'sin_conexion', 'error') else 0
                if seguidos >= FALLOS_SEGUIDOS_PARA_PARAR:
                    cuenta['paro'] = causa
                    break
            else:
                cuenta['omitidos'] += 1
        if cuenta['paro']:
            _logger.warning('Redacción con IA: se detuvo la vuelta (%s); lo que falta queda con su plantilla.',
                            cuenta['paro'])
        return cuenta
