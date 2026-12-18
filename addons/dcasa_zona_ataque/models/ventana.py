"""La ventana de 24 horas del WhatsApp oficial, a la vista de la Zona (tanda 6, 2026-12-12; docs/ZONA_DE_ATAQUE.md,
«La ventana de 24 horas a la vista»).

Meta solo deja contestar con texto libre dentro de las 24 horas de lo último que escribió el cliente por el WhatsApp
oficial. La Zona NO escribe por el oficial (solo por el QR) y no le escribe a un cliente con la ventana abierta (ahí
contesta Juan o la vendedora): lo que faltaba era VERLO, en cada fila de la cola, en la ficha y en las herramientas
MCP, sin abrir el chat. De aquí sale una sola etiqueta (``ventana_24h``) que usan la pantalla y los agentes de IA: la
misma hora, las mismas palabras. Nada se inventa: sale de ``oficial.ultimo_mensaje_cliente + VENTANA_24H`` (la misma
cuenta de ``seguimiento_qr.ventana_abierta`` que usan Sofía y los frenos de envío).

* Arriba, lo PURO (sin base de datos ni reloj): ``ventana_24h`` arma el diccionario.
* Abajo, el modelo: ``_za_ventana_24h`` (una fila, con lo ya buscado de la página: ni una consulta de más por fila) y
  ``_za_plantillas_posibles`` (solo con el ajuste «plantillas oficiales» encendido; apagado de fábrica = ni se
  menciona).

Todo lo nuevo es privado: nada nuevo por RPC.
"""
import math
from datetime import datetime

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import plantilla_meta as PM
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q

from . import reglas as R

ABIERTA = 'abierta'
CERRADA = 'cerrada'
SIN_CHAT_OFICIAL = 'sin_chat_oficial'
ESTADOS = (ABIERTA, CERRADA, SIN_CHAT_OFICIAL)

JUAN = 'juan'
VENDEDORA = 'vendedora'

MINUTOS_POR_DIA = 24 * 60
# Desde cuántas horas «cerrada desde hace…» se dice en días (como el resto de la pantalla: «hace 2 días»).
HORAS_PARA_DECIR_DIAS = 48


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def texto_lo_que_falta(minutos):
    """«en 45 min», «en 2 h», «en 2 h 10 min»: lo que falta para que cierre (siempre con al menos 1 minuto)."""
    if minutos < 60:
        return f'en {minutos} min'
    horas, resto = divmod(minutos, 60)
    return f'en {horas} h' if not resto else f'en {horas} h {resto} min'


def texto_lo_que_paso(minutos):
    """«hace 20 min», «hace 5 h», «hace 3 días»: cuánto lleva cerrada (en horas redondas hacia abajo)."""
    if minutos < 1:
        return 'hace menos de 1 min'
    if minutos < 60:
        return f'hace {minutos} min'
    if minutos < HORAS_PARA_DECIR_DIAS * 60:
        return f'hace {minutos // 60} h'
    return f'hace {minutos // MINUTOS_POR_DIA} días'


def quien_contesta(estado, pausada_hasta, ahora):
    """Quién contesta el chat oficial ahora: ``'juan'``, ``'vendedora'`` o ``None`` (la conversación está cerrada).
    La misma cuenta de ``dcasa.conversacion._controla_bot``: el asistente contesta si el chat es suyo o si la pausa de
    la vendedora ya venció."""
    if estado == 'bot' or (estado == 'humano' and pausada_hasta and pausada_hasta <= ahora):
        return JUAN
    return VENDEDORA if estado == 'humano' else None


def ventana_24h(canal, ultimo_mensaje_cliente, ahora, horario, *, quien=None, se_puede_qr=None, plantilla=False,
                caso_abierto=True, escribio_por_el_qr=False, zona_contesta=False, juan_contesta=True):
    """El estado de la ventana de 24 horas de un cliente, con las palabras de la pantalla y de los agentes.

    ``canal``: el del chat oficial del caso (``None`` si no tiene). ``ultimo_mensaje_cliente``: lo último que escribió
    ahí (UTC ingenuo). ``quien``: ``'juan'``, ``'vendedora'`` o ``None`` (``quien_contesta``). ``se_puede_qr``: si por
    el QR se le puede escribir ahora (``None`` = no se sabe: no se dice; solo se dice con la ventana cerrada).
    ``plantilla``: ya se comprobó que se le puede mandar una plantilla oficial (solo con el ajuste encendido; ``False``
    = ni se menciona). ``escribio_por_el_qr``: lo último que escribió por el QR es de después de lo último que escribió
    por el oficial (con la ventana abierta, por el QR sí se le puede contestar). ``caso_abierto``: ``False`` = el caso
    ya se cerró (no se dice que la Zona espera). ``zona_contesta``: la Zona le puede contestar por el oficial ahora
    (``caso._za_oficial_para_escribir``, 2026-12-17): ya no «espera», se dice que puede contestar por ahí.
    ``juan_contesta``: con ``zona_contesta``, si de verdad contesta Juan (el ajuste «Juan contesta las respuestas a las
    plantillas» encendido o el caso con el asistente); si no, no se dice «Contesta Juan».

    Devuelve ``{estado, cierra_a_las, cierra_en_minutos, etiqueta, nota, texto}``:

    * ``estado``: ``abierta`` · ``cerrada`` · ``sin_chat_oficial`` (no tiene chat por el WhatsApp oficial).
    * ``cierra_a_las`` (ISO en UTC) y ``cierra_en_minutos``: solo con la ventana abierta (``None`` si no).
    * ``etiqueta``: lo que dice la insignia («Ventana abierta · cierra a las 3:40 p. m. (en 2 h 10 min)»).
    * ``nota``: la línea de abajo en la pantalla (quién contesta, o la plantilla); vacía si no hay nada que sumar.
    * ``texto``: todo en una frase, para los agentes (la etiqueta, la nota y si por el QR se le puede escribir)."""
    if not canal or canal not in Q.CANALES_CON_VENTANA:
        return {'estado': SIN_CHAT_OFICIAL, 'cierra_a_las': None, 'cierra_en_minutos': None, 'etiqueta': '',
                'nota': '', 'texto': 'Sin chat por el WhatsApp oficial.'}
    if Q.ventana_abierta(canal, ultimo_mensaje_cliente, ahora):
        cierra = ultimo_mensaje_cliente + Q.VENTANA_24H
        minutos = max(1, math.ceil((cierra - ahora).total_seconds() / 60))
        local, hoy = H.a_local(cierra, horario), H.a_local(ahora, horario)
        cuando = ('mañana a las ' if local.date() != hoy.date() else 'a las ') + H.texto_hora_amable(local.time())
        etiqueta = f'Ventana abierta · cierra {cuando} ({texto_lo_que_falta(minutos)})'
        if escribio_por_el_qr:
            # Escribió también por el QR después: por ahí se le puede contestar.
            nota = 'También escribió por el QR: por ahí se le puede contestar.'
        elif zona_contesta and caso_abierto:
            # 2026-12-18: lo que contesta un cliente de la Zona se queda en la Zona; la persona le contesta por ahí.
            contesta = 'Contesta Juan' if quien == JUAN and juan_contesta else None
            nota = '; '.join(p for p in (contesta, 'puedes contestar por el WhatsApp oficial') if p)
            nota = f'{nota[:1].upper()}{nota[1:]}.'
        else:
            contesta = {JUAN: 'Contesta Juan', VENDEDORA: 'Contesta una vendedora'}.get(quien)
            nota = '; '.join(p for p in (contesta, 'la Zona espera' if caso_abierto else None) if p)
            nota = f'{nota[:1].upper()}{nota[1:]}.' if nota else ''
        return {'estado': ABIERTA, 'cierra_a_las': H.a_iso(cierra), 'cierra_en_minutos': minutos,
                'etiqueta': etiqueta, 'nota': nota, 'texto': f'{etiqueta}. {nota}'.strip()}
    # Cerrada: o ya pasaron las 24 horas, o nunca le escribió al oficial.
    if ultimo_mensaje_cliente:
        minutos = int((ahora - (ultimo_mensaje_cliente + Q.VENTANA_24H)).total_seconds() // 60)
        etiqueta = f'Ventana cerrada desde {texto_lo_que_paso(minutos)}'
    else:
        etiqueta = 'Ventana cerrada: nunca le escribió al WhatsApp oficial'
    nota = 'Se puede mandar una plantilla oficial.' if plantilla else ''
    por_el_qr = {True: 'Se le puede escribir por el QR.', False: 'Por el QR ahora no se le puede escribir.'}.get(
        se_puede_qr, '')
    texto = ' '.join(p for p in (f'{etiqueta}.', por_el_qr, nota) if p)
    return {'estado': CERRADA, 'cierra_a_las': None, 'cierra_en_minutos': None, 'etiqueta': etiqueta, 'nota': nota,
            'texto': texto}


# ---------------------------------------------------------------------------
# El modelo
# ---------------------------------------------------------------------------

class ZaCasoVentana(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_plantillas_posibles(self, memoria=None, ahora=None, ajustes_juan=None):
        """Los casos (``recordset``) a los que HOY se les puede mandar una plantilla oficial, para decirlo en la
        etiqueta (solo informa: el envío es de ``enviar_plantilla_oficial``). Con el ajuste apagado, vacío y sin una
        sola consulta más. Es la lista de frenos del envío, pero en lote: el ajuste encendido y el WhatsApp oficial
        listo, que quepa una más en el tope del mes, que haya una plantilla aprobada y, por caso (sin consultas por
        fila): abierto, la Zona sin pausar, ninguna ficha de «No contactar», del equipo o que ya compró, el chat
        oficial de WhatsApp con la ventana cerrada y mensajes suyos, y ninguna plantilla mandada desde su último
        mensaje."""
        ajustes_juan = ajustes_juan or self.env['dcasa.juan.ajustes'].obtener()
        if not self or not ajustes_juan.plantillas_oficiales_activas:
            return self.browse()
        ahora = ahora or fields.Datetime.now()
        if ajustes_juan._plantillas_motivo_general() or ajustes_juan._plantillas_motivo_del_tope(ahora):
            return self.browse()
        if not self.env['dcasa.plantilla.meta'].sudo().search_count([('estado', '=', 'aprobada')], limit=1):
            return self.browse()
        if self.env['dcasa.za.ajustes'].obtener().pausada:
            return self.browse()
        memoria = {} if memoria is None else memoria
        candidatos = self.sudo().filtered(
            lambda caso: caso.etapa in R.ETAPAS_ABIERTAS and caso.conversacion_oficial_id.canal == PM.CANAL_OFICIAL
            and caso.conversacion_oficial_id.ultimo_mensaje_cliente
            and not Q.ventana_abierta(PM.CANAL_OFICIAL, caso.conversacion_oficial_id.ultimo_mensaje_cliente, ahora)
            and not caso._freno_de_la_ficha(memoria))
        if not candidatos:
            return candidatos
        # Una sola búsqueda: la última plantilla que salió a cada chat. Si salió después de lo último que escribió el
        # cliente, hay que esperar a que conteste.
        ultimas = {chat.id: momento for chat, momento in self.env['dcasa.mensaje'].sudo()._read_group(
            [('conversacion_id', 'in', candidatos.conversacion_oficial_id.ids), ('plantilla_id', '!=', False),
             ('estado_envio', 'in', ('por_enviar', 'enviado'))], ['conversacion_id'], ['ts:max'])}
        return candidatos.filtered(
            lambda caso: ultimas.get(caso.conversacion_oficial_id.id, datetime.min)
            < caso.conversacion_oficial_id.ultimo_mensaje_cliente)

    @api.private
    def _za_ventana_24h(self, lote, se_puede_qr=None):
        """La etiqueta de la ventana de 24 horas de este caso (ver ``ventana_24h``). ``lote``: el de
        ``_za_lote_de_fila`` (la hora, el horario y los casos con plantilla posible, ya buscados para la página: nada
        se busca por fila; lo demás sale de los dos chats, que la página ya leyó). ``se_puede_qr``: si por el QR se le
        puede escribir ahora, ya calculado (``None`` = no se dice)."""
        self.ensure_one()
        caso = self.sudo()
        oficial, chat = caso.conversacion_oficial_id, caso.conversacion_id
        if not oficial:
            return ventana_24h(None, None, lote['ahora'], lote['horario'])
        return ventana_24h(
            oficial.canal, oficial.ultimo_mensaje_cliente, lote['ahora'], lote['horario'],
            quien=quien_contesta(oficial.estado, oficial.pausada_hasta, lote['ahora']), se_puede_qr=se_puede_qr,
            plantilla=caso.id in lote['plantillas_posibles'], caso_abierto=caso.etapa in R.ETAPAS_ABIERTAS,
            escribio_por_el_qr=bool(oficial.ultimo_mensaje_cliente and chat.ultimo_mensaje_cliente
                                    and chat.ultimo_mensaje_cliente >= oficial.ultimo_mensaje_cliente),
            # Sin consultas de más: ``_za_oficial_para_escribir`` solo mira los dos chats, que la página ya leyó.
            zona_contesta=bool(caso._za_oficial_para_escribir(lote['ahora'])),
            juan_contesta=bool(lote['ajustes'].juan_contesta_plantillas) or caso.atiende == 'juan')

    @api.private
    @api.model
    def _za_ventanas_de(self, casos):
        """``{caso.id: ventana_24h}`` de una lista de casos, con una sola búsqueda de lo que no cambia de un caso a
        otro. Para las herramientas que no arman la fila completa (``novedades_de_la_zona``): no saben si por el QR se
        le puede escribir (eso pregunta al Worker), así que no lo dicen."""
        lote = self._za_lote_de_fila(casos)
        return {caso.id: caso._za_ventana_24h(lote) for caso in casos}
