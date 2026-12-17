"""El agente de la Zona y las tres herramientas de conversaciones del MCP (``buscar_conversaciones``,
``ver_conversacion`` y ``responder_conversacion``, de ``dcasa_conversaciones``).

El agente de la Zona (grupo «Agente de Zona de Ataque») las usa, pero MUCHO más limitado que el agente de gerencia:

* **solo la cola de la Zona**: una conversación ligada a un caso ABIERTO. Cualquier otra: «Esa conversación no es de la
  Zona» y no se hace nada (``_brian_conv_permitida``, el punto de extensión que dejó el módulo de conversaciones);
* **por el QR**: del WhatsApp oficial de donde venía el cliente solo se LEE, como contexto (los últimos 7 días,
  igual que ``za_mensajes``); salvo cuando el cliente contestó por ahí y la ventana de 24 horas está abierta
  (2026-12-17): entonces se busca y se contesta por ese chat, con los mismos frenos;
* **responder** no usa el camino general: enruta por ``_za_enviar`` (el botón rojo, el candado de turno, «No contactar»,
  «un solo intento», la guardia de salida con ``autor = agente`` y que no salga dos veces), el mismo de
  ``escribir_al_cliente``;
* con la Zona pausada puede mirar pero no contestar.

El agente de gerencia o administración NO cambia: sigue leyendo y contestando todas las conversaciones, también el
WhatsApp oficial, con los frenos de siempre (ventana de 24 horas, «No contactar», guardia de salida, la pausa de los
agentes y el cliente que atiende una vendedora que está trabajando).

**Dos perfiles en un usuario** (agente de la Zona y además Gerencia o administración): cuando actúa como agente, manda
el más restrictivo, que es el de la Zona. Tener Gerencia no le abre el WhatsApp oficial ni los clientes que Sofía no
pasó.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import (
    BrianHerramientasConversacionesAgentes as Conversaciones,
)

from .agentes_za import CLAVE_COMO_AGENTE, MENSAJE_PAUSA_DE_LA_ZONA, es_agente_de_la_zona
from .caso import CANAL_OFICIAL

MENSAJE_NO_ES_DE_LA_ZONA = 'Esa conversación no es de la Zona.'
MENSAJE_OFICIAL = ('La ventana de 24 horas del WhatsApp oficial de este cliente está cerrada (o no contestó por ahí): '
                   'escríbele por el WhatsApp de seguimiento (el QR) con escribir_al_cliente.')
MENSAJE_SOLO_EL_QR = 'El agente de la Zona solo ve la cola de la Zona: el chat del QR de un cliente que Sofía pasó.'
NOTA_DEL_AGENTE_DE_LA_ZONA = (' Si eres el agente de la Zona de Ataque: solo los clientes de su cola, por el WhatsApp '
                              'de seguimiento (el QR); el WhatsApp oficial solo se lee, como contexto, salvo cuando '
                              'el cliente contestó por ahí y la ventana de 24 horas está abierta.')


def _como_la_de_conversaciones(nombre_del_metodo, agregado=''):
    """El decorador ``@herramienta`` con la MISMA ficha (nombre, parámetros, nivel, grupos, banderas) que la herramienta
    de ``dcasa_conversaciones``: así no se copia nada y las dos se mantienen iguales."""
    ficha = getattr(Conversaciones, nombre_del_metodo)._brian
    return herramienta(
        nombre=ficha['nombre'], descripcion=ficha['descripcion'] + agregado, parametros=ficha['parametros'],
        requeridos=ficha['requeridos'], nivel=ficha['nivel'], categoria=ficha['categoria'], grupos=ficha['grupos'],
        ejemplos=ficha['ejemplos'], segura_con_adjuntos=ficha['segura_con_adjuntos'],
        texto_externo=ficha['texto_externo'], privado=ficha['privado'], agentes=ficha['agentes'],
        confirma=ficha['confirma'])


class BrianHerramientasZonaConversaciones(models.AbstractModel):
    _inherit = 'brian.herramientas'

    # ------------------------------------------------------------------
    # El punto de extensión: qué conversaciones toca el agente de la Zona
    # ------------------------------------------------------------------

    @api.model
    def _brian_conv_permitida(self, usuario, conversacion, accion):
        permiso = super()._brian_conv_permitida(usuario, conversacion, accion)
        if permiso is not True:
            return permiso
        if es_agente_de_la_zona(usuario):
            return self._za_conv_permitida(conversacion, accion)
        if accion == 'responder' and usuario._brian_es_agente() and conversacion.sudo()._za_chat_qr() \
                and self.env['dcasa.za.ajustes'].esta_pausada():
            return MENSAJE_PAUSA_DE_LA_ZONA   # el botón rojo también frena al agente de gerencia en un chat de la Zona
        return True

    @api.model
    def _za_conv_permitida(self, conversacion, accion):
        """Lo que puede hacer el agente de la Zona con esta conversación: ``True`` o el motivo (en español)."""
        conv = conversacion.sudo()
        caso = conv._za_caso_abierto()
        if not caso:
            return MENSAJE_NO_ES_DE_LA_ZONA
        es_el_qr = conv == caso.conversacion_id.sudo() and conv.canal == Q.CANAL_QR
        # El oficial con la ventana abierta (el cliente contestó por ahí): se busca y se contesta como el QR.
        oficial_abierto = conv == caso._za_oficial_para_escribir()
        if accion == 'buscar':
            return True if es_el_qr or oficial_abierto else MENSAJE_SOLO_EL_QR
        if accion == 'ver':
            return True   # el oficial cerrado, solo como contexto (``_b_fila_de_conversacion`` lo dice)
        if accion == 'responder':
            if not (es_el_qr or oficial_abierto):
                return MENSAJE_OFICIAL
            if self.env['dcasa.za.ajustes'].esta_pausada():
                return MENSAJE_PAUSA_DE_LA_ZONA
            return True
        return 'Esa conversación no está abierta para ti.'

    @api.model
    def _b_dominio_de_conversaciones(self, cliente=None, canal=None, estado=None, palabra=None):
        """Al agente de la Zona la búsqueda se le acota a los chats del QR de un caso abierto y a los del WhatsApp
        oficial de un caso abierto con la ventana de 24 horas abierta (si no, miraría las 100 conversaciones más
        recientes de TODOS y casi ninguna sería suya). Lo fino (que el cliente escribió ahí después del pase) lo mira
        ``_za_conv_permitida`` fila por fila."""
        dominio = super()._b_dominio_de_conversaciones(cliente, canal, estado, palabra)
        if es_agente_de_la_zona(self.env.user):
            desde = fields.Datetime.now() - Q.VENTANA_24H
            dominio = list(dominio) + [
                ('dcasa_za_caso_id.abierto', '=', True),
                '|', '&', ('dcasa_za_oculta', '=', True), ('canal', '=', Q.CANAL_QR),
                '&', '&', ('canal', '=', CANAL_OFICIAL), ('dcasa_za_corte', '!=', False),
                ('ultimo_mensaje_cliente', '>', desde)]
        return dominio

    @api.model
    def _b_fila_de_conversacion(self, conv):
        fila = super()._b_fila_de_conversacion(conv)
        if es_agente_de_la_zona(self.env.user):
            caso = conv.sudo()._za_caso_abierto()
            es_el_qr = bool(caso) and conv.sudo() == caso.conversacion_id.sudo()
            # El oficial con la ventana de 24 horas abierta (el cliente contestó por ahí) se contesta aquí mismo.
            oficial_abierto = bool(caso) and conv.sudo() == caso._za_oficial_para_escribir()
            fila.update({'caso_id': caso.id or None,
                         'solo_contexto': bool(caso) and not (es_el_qr or oficial_abierto),
                         'se_puede_responder_aqui': es_el_qr or oficial_abierto})
        return fila

    @api.model
    def _b_fila_de_mensaje(self, mensaje, horario):
        """Del WhatsApp oficial el agente de la Zona ve solo los últimos días (el contexto), como ``za_mensajes``."""
        fila = super()._b_fila_de_mensaje(mensaje, horario)
        if es_agente_de_la_zona(self.env.user):
            conv = mensaje.sudo().conversacion_id
            caso = conv._za_caso_abierto()
            if caso and conv == caso.conversacion_oficial_id.sudo() \
                    and mensaje.ts < fields.Datetime.now() - timedelta(days=Q.DIAS_DE_CONTEXTO):
                fila.update({'texto': None, 'nota': f'Más viejo que el contexto del WhatsApp oficial que ve la Zona '
                                                    f'({Q.DIAS_DE_CONTEXTO} días).'})
                fila.pop('archivos', None)
        return fila

    # ------------------------------------------------------------------
    # Contestar: el agente de la Zona NO usa el camino general
    # ------------------------------------------------------------------

    @_como_la_de_conversaciones('_h_responder_conversacion', NOTA_DEL_AGENTE_DE_LA_ZONA)
    def _h_responder_conversacion(self, conversacion_id, texto, programar_para=None):
        usuario = self.env.user
        if not es_agente_de_la_zona(usuario):
            if usuario._brian_es_agente():
                # El agente de gerencia contesta TODO (también el WhatsApp oficial) con los frenos de siempre; pero en
                # el chat del QR de un caso ABIERTO de la Zona valen los frenos de la Zona, los mismos que el agente de
                # la Zona y que la pantalla: candado de turno, «espera a una persona», botón rojo, «No contactar», la
                # guardia de salida con las reglas de la Zona y el libro. Todo eso vive en ``_za_enviar``.
                conv = self._b_conv(conversacion_id, 'responder', escritura=True)
                caso = conv.sudo()._za_chat_qr()
                if caso:
                    if not isinstance(texto, str):
                        raise BrianError('«texto» tiene que ser texto.')
                    como_agente = self.with_context(**{CLAVE_COMO_AGENTE: True})
                    return como_agente._za_enviar_como_agente(caso, texto, programar_para)
            return super()._h_responder_conversacion(conversacion_id, texto, programar_para)
        # El agente de la Zona: ni siquiera se mira el permiso de la vendedora sobre el chat (no lo tiene); manda
        # ``_brian_conv_permitida`` (su cola, solo el QR, Zona sin pausa) y escribe por ``_za_enviar``.
        if isinstance(conversacion_id, bool) or not isinstance(conversacion_id, int) or conversacion_id < 1:
            raise BrianError('«conversacion_id» es el número de la conversación (búscalo con buscar_conversaciones).')
        conv = self.env['dcasa.conversacion'].sudo().browse(conversacion_id).exists()
        if not conv:
            raise BrianError('Esa conversación no existe.')
        self._brian_conv_exigir(conv, 'responder')
        if not isinstance(texto, str):
            raise BrianError('«texto» tiene que ser texto.')
        # (por el QR, o por el oficial con la ventana abierta: ``_za_enviar`` escoge el chat)
        return self._za_enviar_como_agente(conv._za_caso_abierto(), texto, programar_para)
