"""Brian y Camila: «¿cómo van las campañas de correo?», «¿cuántos clientes tienen permiso?», «¿a cuántos les llegaría
la de los quietos?».

``estado_campanas`` es solo lectura, con las mismas cifras de la pantalla Camila (``dcasa.camila``): nada lo calcula la
IA. Es de los mismos grupos que la pantalla (rol Marketing, Gerencia y administradores); el dinero de las ventas que
trajo una campaña, solo para quien ve la ganancia (Gerencia y administradores). Desde la etapa 2 puede haber varias
campañas abiertas y el tope de 15 días es por cliente.

``preparar_correo_libre`` (2026-12-03, pedido de la dueña: «que un agente (Camila) se encargue»): «prepara un correo
libre con este texto para los socios con puntos». Deja un BORRADOR (nunca envía: se aprueba en la pantalla) con el
texto que dio la persona, y no deja que la IA invente:

* el texto pasa por la misma revisión del correo libre (``texto_libre.problemas``): un dato que no existe
  (``{descuento}``) no se guarda, ni una etiqueta, ni un enlace a otra página;
* **las cifras** (precios, porcentajes, fechas) tienen que estar en lo que la persona escribió en esa conversación:
  una cifra que la persona no dio no entra (por MCP no hay conversación que mirar: ahí se devuelven para que la
  persona las revise);
* la respuesta trae exactamente lo que quedó guardado, a quién va, a cuántos les llegaría y quiénes quedan fuera.
"""
import re
import unicodedata

from odoo import models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_marketing.models.marketing import GRUPOS

from . import reglas as R
from . import texto_libre as T

MAX_CAMPANAS = 10
MENSAJES_DE_LA_PERSONA = 12     # cuántos mensajes suyos de la conversación se miran para buscar las cifras
# Cómo le dice la persona al público (y las claves de la pantalla, que también valen).
PUBLICOS = {'todos': 'todos', 'todos con permiso': 'todos', 'con puntos': 'con_puntos',
            'socios con puntos': 'con_puntos', 'para premio': 'para_premio', 'para un premio': 'para_premio'}
_NUMERO = re.compile(r'\d+(?:[.,]\d+)*')


def _numeros(texto):
    """Los números de un texto, sin separadores de miles ni ceros de centavos («$1,500.00» y «1500» son el mismo)."""
    return {re.sub(r'[.,]0+$', '', re.sub(r'[.,](?=\d{3}(?!\d))', '', numero))
            for numero in _NUMERO.findall(texto or '')}


class BrianHerramientasCamila(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre='estado_campanas',
        descripcion='Camila (correo de novedades): las campañas abiertas, a cuántos clientes les llegaría cada una '
                    '(una cada 15 días por cliente), cuántos tienen permiso y los resultados de las enviadas.',
        parametros={
            'cuantas': {'type': 'integer', 'description': f'Cuántas campañas enviadas mostrar (1 a {MAX_CAMPANAS}). '
                                                         'Por defecto 3.'},
        },
        nivel='lectura', categoria='clientes', grupos=(GRUPOS,),
        ejemplos=['¿cómo van las campañas de correo? → estado_campanas',
                  '¿cuántos clientes reciben las novedades? → estado_campanas',
                  'resultados de las últimas 5 campañas → cuantas=5'],
    )
    def _h_estado_campanas(self, cuantas=3):
        Camila = self.env['dcasa.camila']
        Camila._exigir()
        try:
            cuantas = max(1, min(int(cuantas or 3), MAX_CAMPANAS))
        except (TypeError, ValueError):
            cuantas = 3
        panel = Camila.panel()
        abiertas = []
        for campana in Camila._abiertas()[:MAX_CAMPANAS]:
            datos = Camila.panel(campana.id)['campana']
            publico = datos['publico']
            abiertas.append({
                'nombre': datos['nombre'], 'estado': datos['estado_nombre'], 'asunto': datos['asunto'],
                'tipo': datos['tipo_nombre'],
                **({'texto': datos['libre']['texto']} if datos['libre'] else {}),
                'a_quien_va': [chip['nombre'] for chip in publico['chips'] if chip['activo']],
                'le_llegaria_a': publico['total'],
                'quedan_fuera': {fuera['texto']: fuera['n'] for fuera in publico['fuera']},
                'productos': [f"{linea['nombre']} ({linea['precio']}{' + ITBMS' if linea['mas_itbms'] else ''})"
                              for linea in datos['lineas']],
                'precios_del': datos['precios_del'],
            })
        remitente = panel['remitente']
        return {
            'clientes_con_permiso': panel['con_permiso'],
            'clave_de_resend': 'cargada' if panel['hay_clave'] else 'falta (no se puede enviar)',
            # De qué correo salen y, si Resend no lo deja salir o no cuenta aperturas y clics, el aviso de la pantalla.
            'remitente_de_las_campanas': remitente['correo'],
            **({'aviso_de_resend': remitente['aviso']['titulo']} if remitente['aviso'] else {}),
            'ultima_campana': panel['ultima'] or 'todavía no ha salido ninguna',
            'tope': f"a cada cliente le llega como mucho un correo de campaña cada {panel['dias']} días",
            'por_que_no_puede_salir_ahora': panel['bloqueos'],
            'campanas_abiertas': abiertas or 'no hay ninguna abierta',
            'resultados': [{
                'campana': fila['nombre'], 'enviada': fila['fecha'], 'enviados': fila['enviados'],
                'chats_que_llegaron': fila['chats'], 'ventas': fila['ventas'], 'ventas_en_la_web': fila['web'],
                **({'monto_sin_itbms': fila['monto']} if fila['monto'] is not None else {}),
                **({'resend': fila['resend']} if fila['resend'] else {}),
            } for fila in panel['historial'][:cuantas]],
            'como_se_cuenta': 'Chats: los que llegaron con la marca de la campaña en su primer mensaje. Ventas: '
                              'facturas pagadas de esos clientes con el chat en los 30 días antes de la factura (como '
                              'las ventas atribuidas de Conversaciones). Aperturas y clics: los que da Resend (las '
                              'aperturas pueden no ser exactas).',
            'donde': 'Marketing › Camila (ahí se revisa, se edita y se aprueba el envío).',
        }

    # ------------------------------------------------------------------
    # Camila prepara un correo libre (un borrador; nunca envía)
    # ------------------------------------------------------------------

    @herramienta(
        nombre='preparar_correo_libre',
        descripcion='Camila deja un BORRADOR de correo libre (o de «tus puntos») con el texto que dio la persona. '
                    'Nunca envía: se revisa y se aprueba en Marketing › Camila. No agregues cifras ni promesas.',
        parametros={
            'asunto': {'type': 'string', 'description': 'El asunto, con las palabras de la persona (máximo 70 '
                                                        'letras).'},
            'texto': {'type': 'string', 'description': 'El texto TAL CUAL lo dio la persona (línea en blanco = otro '
                                                       'párrafo). Datos de cada cliente: {nombre}, {puntos}, '
                                                       '{equivale}, {puntos_que_puedes_usar}.'},
            'publico': {'type': 'string', 'description': '«todos» (los que dieron permiso), «con_puntos» (socios con '
                                                         'puntos) o «para_premio» (les alcanza para un premio). Por '
                                                         'defecto, todos (con tus_puntos, los de para_premio).'},
            'titulo': {'type': 'string', 'description': 'Título corto dentro del correo (opcional).'},
            'tus_puntos': {'type': 'boolean', 'description': 'true: es el recordatorio de puntos (lleva la placa con '
                                                             'los puntos de cada socio).'},
        },
        requeridos=['asunto', 'texto'],
        nivel='construccion', categoria='clientes', grupos=(GRUPOS,),
        ejemplos=['prepara un correo libre con este texto para los socios con puntos → asunto, texto, '
                  'publico=con_puntos',
                  'recuérdales sus puntos a los socios → tus_puntos=true (va a los de para_premio)'],
    )
    def _h_preparar_correo_libre(self, asunto, texto, publico='', titulo='', tus_puntos=False):
        Camila = self.env['dcasa.camila']
        Camila._exigir()
        if not all(isinstance(valor, str) for valor in (asunto, texto, publico, titulo)):
            raise BrianError('El asunto, el texto, el título y el público van como texto.')
        if not asunto.strip() or not texto.strip():
            raise BrianError('Hacen falta el asunto y el texto, con las palabras de la persona.')
        chips = self._publico_pedido(publico) if publico.strip() else None   # sin decirlo: el de fábrica del tipo
        # Lo que se revisa es lo que se guarda: ya en NFKC (como lo deja ``_nueva_libre``). Si no, «⁵⁰% de descuento»,
        # «$①⓪⓪» o «³¹/₁₂» burlan el control de cifras y se guardan como «50%», «$100» y «31/12» (revisión 2026-12-04).
        asunto, titulo, texto = (unicodedata.normalize('NFKC', valor) for valor in (asunto, titulo, texto))
        self._solo_cifras_de_la_persona(' '.join((asunto, titulo, texto)))
        campana = Camila._nueva_libre('puntos' if tus_puntos is True else 'libre', {
            'asunto': asunto, 'titulo': titulo, 'texto': texto, 'publico': chips}, de_brian=True)
        datos = Camila.panel(campana.id)['campana']
        libre, quienes = datos['libre'], datos['publico']
        ejemplo = libre['ejemplo']
        salida = {
            'borrador': datos['nombre'],
            'estado': 'Borrador: NO se ha enviado nada. Lo aprueba una persona en Marketing › Camila.',
            'tipo': datos['tipo_nombre'],
            'asunto': datos['asunto'],
            **({'titulo': libre['titulo']} if libre['titulo'] else {}),
            'texto_guardado': libre['texto'],
            'a_quien_va': [chip['nombre'] for chip in quienes['chips'] if chip['activo']],
            'le_llegaria_a': quienes['total'],
            'quedan_fuera': {fuera['texto']: fuera['n'] for fuera in quienes['fuera']},
            'falta_para_poder_enviarlo': Camila._bloqueos_del_contenido(campana),
            'que_sigue': 'Abre Marketing › Camila: ahí se le pone la imagen, se mira «Previsualizar», se manda una '
                         'prueba y una persona aprueba el envío. Dile a la persona que revise el texto palabra por '
                         'palabra.',
        }
        if ejemplo:
            salida['datos_de_cada_persona'] = [f'{{{clave}}}' for clave in libre['campos_usados']]
            salida['ejemplo_de_como_lo_lee_un_cliente'] = T.a_texto(libre['texto'], ejemplo.get)
            salida['nota_del_ejemplo'] = ('El nombre y los puntos del ejemplo son de mentira: a cada cliente le llegan '
                                          'los suyos, del libro de Socios al momento de enviar. A quien le falte un '
                                          'dato no le llega.')
        if libre['cifras']:
            salida['cifras_del_texto'] = libre['cifras']
            salida['revisar_las_cifras'] = ('Pídele a la persona que confirme cada cifra antes de aprobar: tú no las '
                                            'puedes comprobar.')
        return salida

    def _publico_pedido(self, publico):
        """Los chips del público que pidió la persona («socios con puntos», «con_puntos, compraron»…)."""
        chips = []
        for parte in (publico or 'todos').split(','):
            clave = R.normal(parte).replace('_', ' ')
            if not clave:
                continue
            chip = PUBLICOS.get(clave) or (clave.replace(' ', '_') if clave.replace(' ', '_') in R.CHIPS_VALIDOS
                                           else None)
            if not chip:
                los_que_hay = ', '.join(clave for clave, _nombre in R.CHIPS)
                raise BrianError(f'No conozco ese público: «{parte.strip()}». Los que hay: {los_que_hay}.')
            chips.append(chip)
        return chips or ['todos']

    def _solo_cifras_de_la_persona(self, texto):
        """Camila no inventa cifras: cada número del correo (un precio, un porcentaje, una fecha) tiene que estar en
        lo que la persona escribió en esta conversación. Sin conversación (MCP) no hay qué mirar: se devuelven para
        que la persona las revise."""
        conversacion_id = self.env.context.get('brian_conversacion_id')
        if not conversacion_id or not T.cifras(texto):
            return
        mensajes = self.env['brian.mensaje'].sudo().search([
            ('conversacion_id', '=', conversacion_id), ('rol', '=', 'user'), ('oculto', '=', False)],
            order='id desc', limit=MENSAJES_DE_LA_PERSONA)
        dichos = _numeros(unicodedata.normalize(
            'NFKC', ' '.join(filter(None, mensajes.mapped('contenido') + mensajes.mapped('datos_adjuntos')))))
        inventadas = [cifra for cifra in T.cifras(texto) if not _numeros(cifra) <= dichos]
        if inventadas:
            raise BrianError(
                f"La persona no escribió estas cifras en la conversación: {', '.join(inventadas)}. No inventes "
                'cifras, precios ni fechas: usa solo las que te dio, o pregúntale cuáles son.')
