"""Aviso al instante «contestó un cliente de la Zona» (pedido de la dueña, 2026-12-17; ver ``avisos_al_instante.py``).

Cuando entra un mensaje de un cliente en uno de los dos chats de un caso abierto de la Zona (el del QR o el oficial de
donde venía) y el mensaje anterior de ese chat fue NUESTRO (lo escribió la Zona o salió una plantilla), le llega un
Telegram a la persona del caso (o, si no tiene o ya no está activa, a toda la Zona) con el nombre, los últimos cuatro
números del celular, la conversación, el caso y el principio de lo que escribió.

En el chat del QR la Zona ya mandaba «💬 … te contestó por el WhatsApp de seguimiento» con cada mensaje del cliente
(``conversacion.py``): cuando sale este aviso, ese no sale para el mismo mensaje (``aviso_contesto_mensaje_id``), así
la persona no recibe dos.

Sin ruido: como mucho un aviso por caso cada 15 minutos (``aviso_contesto_en``) y solo si antes escribimos nosotros, así
que una ráfaga de mensajes del cliente es un solo aviso y el siguiente llega cuando vuelve a contestar a una respuesta
nuestra. Lleva 🔴 URGENTE si habla de pago, entrega, demora o una queja. Nunca hace fallar la llegada del mensaje.
"""
import re
import unicodedata
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import texto_ajeno

from .avisos_al_instante import en_silencio
from .mcp_za import nombre_sin_celular

ESPERA_ENTRE_AVISOS = timedelta(minutes=15)
LARGO_DEL_TEXTO = 120
# Mientras la Zona anota un mensaje que ya tuvo este aviso: el «te contestó» de siempre no sale otra vez.
CLAVE_YA_AVISADO = 'dcasa_za_contesto_ya_avisado'
# Palabras (sin tildes, en minúscula) que hacen URGENTE el aviso: pago, entrega, demora o queja.
PALABRAS_URGENTES = ('pago', 'pague', 'transferi', 'comprobante', 'yappy', 'entrega', 'cuando llega', 'demora',
                     'nadie', 'reclamo', 'queja')
_URGENTE = re.compile(r'\b(?:' + '|'.join(re.escape(p) for p in PALABRAS_URGENTES) + r')')


def sin_tildes(texto):
    descompuesto = unicodedata.normalize('NFKD', texto or '')
    return ''.join(c for c in descompuesto if not unicodedata.combining(c)).lower()


def es_urgente(texto):
    """¿Habla de pago, entrega, demora o una queja?"""
    return bool(_URGENTE.search(sin_tildes(texto)))


def ultimos_cuatro(*candidatos):
    """«****1234» con los últimos cuatro números del primer celular que tenga al menos cuatro, o ``''``."""
    for candidato in candidatos:
        digitos = re.sub(r'\D', '', candidato or '')
        if len(digitos) >= 4:
            return f'****{digitos[-4:]}'
    return ''


class ZaCasoAvisoContesto(models.Model):
    _inherit = 'dcasa.za.caso'

    aviso_contesto_en = fields.Datetime(
        'Último aviso de «contestó»', readonly=True, copy=False,
        help='Cuándo se le avisó por última vez por Telegram a la persona de la Zona de que el cliente de este caso '
             'contestó. Como mucho un aviso cada 15 minutos por caso.')
    aviso_contesto_mensaje_id = fields.Many2one(
        'dcasa.mensaje', 'Mensaje del último aviso de «contestó»', readonly=True, copy=False, ondelete='set null',
        help='El mensaje del cliente que disparó el último aviso de «contestó» (para no mandar otro por el mismo).')


class DcasaConversacionAvisoContesto(models.Model):
    _inherit = 'dcasa.conversacion'

    def _za_despues_de_mensaje(self, mensaje):
        caso = self.sudo().dcasa_za_caso_id
        if mensaje and caso and caso.aviso_contesto_mensaje_id == mensaje:
            return super(DcasaConversacionAvisoContesto, self.with_context(**{CLAVE_YA_AVISADO: True}))\
                ._za_despues_de_mensaje(mensaje)
        return super()._za_despues_de_mensaje(mensaje)

    def _za_avisar_a_la_persona(self, texto, caso=None):
        if self.env.context.get(CLAVE_YA_AVISADO):
            return 0   # ya le llegó el aviso al instante de este mismo mensaje
        return super()._za_avisar_a_la_persona(texto, caso)


class DcasaMensajeAvisoContesto(models.Model):
    _inherit = 'dcasa.mensaje'

    @api.model
    def _crear_si_no_existe(self, valores):
        mensaje, creado = super()._crear_si_no_existe(valores)
        if creado and valores.get('direccion') == 'entrante' and valores.get('autor') == 'cliente' \
                and valores.get('tipo', 'mensaje') == 'mensaje':
            en_silencio(self.env, 'avisar que contestó un cliente de la Zona', mensaje._za_avisar_que_contesto)
        return mensaje, creado

    def _za_fue_nuestro(self):
        """¿Lo escribimos nosotros? La Zona (una persona o su agente) o una plantilla del WhatsApp oficial; no Juan."""
        self.ensure_one()
        if self.direccion != 'saliente':
            return False
        return self.autor == 'vendedora' or bool('plantilla_id' in self._fields and self.plantilla_id)

    def _za_avisar_que_contesto(self, ahora=None):
        """El aviso a la persona del caso. Devuelve a cuántos chats de Telegram llegó (0 si no tocaba)."""
        self.ensure_one()
        mensaje = self.sudo()
        chat = mensaje.conversacion_id
        caso = chat.dcasa_za_caso_id
        if not caso or not caso.abierto or chat not in (caso.conversacion_id | caso.conversacion_oficial_id):
            return 0
        if not self.env['dcasa.za.ajustes'].obtener().aviso_cliente_contesto:
            return 0
        ahora = ahora or fields.Datetime.now()
        if caso.aviso_contesto_en and caso.aviso_contesto_en > ahora - ESPERA_ENTRE_AVISOS:
            return 0
        anterior = self.sudo().search([
            ('conversacion_id', '=', chat.id), ('id', '!=', mensaje.id), ('tipo', '=', 'mensaje'),
            ('ts', '<=', mensaje.ts), ('estado_envio', '!=', 'fallido')], order='ts desc, id desc', limit=1)
        if not anterior or not anterior._za_fue_nuestro():
            return 0
        persona = caso.persona_id if caso.persona_id.active else self.env['res.users']
        persona = persona or self.env['res.users']._za_personas_para_avisos()
        if not persona:
            return 0
        caso.write({'aviso_contesto_en': ahora, 'aviso_contesto_mensaje_id': mensaje.id})
        # Con el bot de la Zona: por él y con los botones (Responder, Sugerencia, Devolver a Juan, Ver chat) a quien lo
        # vinculó; a los demás (o a todos, sin ese bot), por el de Brian y sin botones, como antes.
        Bot = self.env['dcasa.za.telegram.enlace']
        enviados, resto = Bot._avisar(persona, mensaje._za_texto_contesto(caso, con_botones=True),
                                      Bot._botones_caso(caso) if Bot._hay_bot() else None)
        if resto:
            enviados += chat._avisar_por_telegram(mensaje._za_texto_contesto(caso), usuarios=resto, acciones=True)
        return enviados

    def _za_texto_contesto(self, caso, con_botones=False):
        self.ensure_one()
        chat = self.conversacion_id.sudo()
        cliente = (chat.partner_id or caso.partner_id).sudo()
        nombre = nombre_sin_celular(cliente.display_name or chat.name)
        celular = ultimos_cuatro(cliente.phone, getattr(cliente, 'mobile', ''), chat.id_externo)
        quien = f'{nombre} ({celular})' if celular else nombre
        dijo = texto_ajeno((self.texto or '').replace('\n', ' '), LARGO_DEL_TEXTO) \
            or self.env._('(mandó un archivo, una foto o un audio)')
        texto = self.env._('💬 Contestó %(quien)s · conv. %(conv)s · caso %(caso)s: "%(dijo)s"', quien=quien,
                           conv=chat.id, caso=caso.id, dijo=dijo)
        if es_urgente(self.texto):
            texto = self.env._('🔴 URGENTE · %s', texto)
        if con_botones:
            return texto   # los botones del bot de la Zona dicen qué hacer
        return texto + '\n' + self.env._('Ábrelo en CRM › Zona de Ataque.')
