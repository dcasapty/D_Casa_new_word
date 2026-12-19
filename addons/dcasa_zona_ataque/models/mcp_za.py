"""Los ganchos de la Zona de Ataque para su cara MCP (herramientas de ``herramientas_za*.py``).

Las herramientas del MCP NO duplican lógica: llaman a la API de servidor ``za_*`` (``caso_api.py``) y, para lo que
esa API todavía no tiene, a los métodos privados de este archivo (pasar a una persona, tarea de llamada, resultado del
embudo, las tres versiones de un mensaje). Todo corre con el permiso que ya comprobó la herramienta y deja su asiento
en el libro (``dcasa.za.evento``) con quién (el agente) y por qué canal (``mcp``).

**Quién actúa.** Lo que entra por el MCP es el agente; lo que se toca en la pantalla es la persona. Cuando ``_correr``
(``herramientas_za.py``) corre la herramienta de un agente pone ``dcasa_za_como_agente`` en el contexto, y desde ahí:

* el celular sale enmascarado y los adjuntos sensibles no se ven, aunque el usuario del agente también sea de Gerencia
  o persona de la Zona (``_za_solo_agente``);
* el canal del libro es «mcp» (``_za_canal_de``);
* la guardia de salida sabe que escribe un agente: nunca se presenta como una persona (``revisar_texto``).
"""
import logging
import re
from datetime import date, datetime, time, timedelta

import pytz

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import texto_ajeno
from odoo.exceptions import UserError
from odoo.tools import plaintext2html

from . import reglas as R
from .agentes_za import CLAVE_COMO_AGENTE
from .ajustes import GRUPO_PERSONA

_logger = logging.getLogger(__name__)

ZONA_PANAMA = pytz.timezone('America/Panama')
MAX_NOTA = 300
MAX_GUION = 1500
MAX_PASO = 200
MAX_DIAS_DE_LA_TAREA = 90
ETAPAS_DEL_AGENTE = {'contactado': 'contactado', 'respondio': 'respondio', 'cotizado': 'cotizado',
                     'ganada': 'cerrado', 'perdida': 'perdido'}
GRUPO_DE_JUAN = 'dcasa_conversaciones.group_juan'   # el usuario técnico del asistente: no es una persona
# Un celular escrito en un nombre («+507 6100-9501»): hay clientes que entran con su número de nombre.
_CELULAR_EN_EL_NOMBRE = re.compile(r'\+?\d[\d\s().-]{5,}\d')


def nombre_sin_celular(nombre, largo=60):
    """El nombre de un cliente para una tarea o un aviso: lo que escribió el cliente va como dato (``texto_ajeno``) y un
    celular puesto de nombre sale enmascarado («••••9501»), nunca entero."""
    enmascarado = _CELULAR_EN_EL_NOMBRE.sub(lambda coincide: R.mascara_de_celular(coincide.group()), nombre or '')
    return texto_ajeno(enmascarado, largo) or '(sin nombre)'


def _texto(valor, nombre, maximo, obligatorio=False):
    """Un texto limpio (espacios en uno) y de largo razonable; vacío si no se dio y no es obligatorio."""
    if valor is None or valor == '':
        if obligatorio:
            raise UserError(f'«{nombre}» no puede ir vacío.')
        return ''
    if not isinstance(valor, str):
        raise UserError(f'«{nombre}» tiene que ser texto.')
    limpio = ' '.join(valor.split())
    if obligatorio and not limpio:
        raise UserError(f'«{nombre}» no puede ir vacío.')
    return limpio[:maximo]


def leer_cuando(valor, nombre='cuando'):
    """Una fecha («2026-12-08») o fecha y hora ISO («2026-12-08T09:30:00-05:00») → ``(dia, texto, utc)``.

    Sin zona se entiende hora de Panamá; solo con el día, las 8 de la mañana. El día tiene que ser de hoy en adelante,
    hasta 90 días."""
    if not isinstance(valor, str) or not valor.strip():
        raise UserError(f'«{nombre}» es la fecha (y hora) en que se llama, p. ej. 2026-12-08T09:30:00-05:00.')
    texto = valor.strip().replace('Z', '+00:00')
    try:
        if len(texto) == 10:
            dia, hora = date.fromisoformat(texto), None
        else:
            momento = datetime.fromisoformat(texto)
            momento = ZONA_PANAMA.localize(momento) if momento.tzinfo is None else momento.astimezone(ZONA_PANAMA)
            dia, hora = momento.date(), momento
    except ValueError:
        raise UserError(f'No entendí «{nombre}». Escríbela como 2026-12-08 o 2026-12-08T09:30:00-05:00.') from None
    hoy = datetime.now(ZONA_PANAMA).date()
    if dia < hoy:
        raise UserError(f'«{nombre}» tiene que ser de hoy en adelante.')
    if dia > hoy + timedelta(days=MAX_DIAS_DE_LA_TAREA):
        raise UserError(f'«{nombre}» puede ser como máximo dentro de {MAX_DIAS_DE_LA_TAREA} días.')
    if hora is None:   # solo el día: a las 8 de la mañana de Panamá
        apertura = ZONA_PANAMA.localize(datetime.combine(dia, time(8, 0)))
        return dia, dia.strftime('%d/%m/%Y'), apertura.astimezone(pytz.utc).replace(tzinfo=None)
    return dia, hora.strftime('%d/%m/%Y %H:%M'), hora.astimezone(pytz.utc).replace(tzinfo=None)


class ZaCasoMcp(models.Model):
    # ``mail.activity.mixin``: las tareas (llamar, atender) cuelgan del caso. Las ve quien puede leer el caso (la
    # persona, los agentes y Gerencia): la vendedora que tenía al cliente no se entera de que existe una Zona. Una
    # actividad necesita ``mail.thread`` (los seguidores); no se escribe nada en el hilo y no se manda correo (ver
    # ``_za_actividad``).
    _name = 'dcasa.za.caso'
    _inherit = ['dcasa.za.caso', 'mail.thread', 'mail.activity.mixin']

    @api.model_create_multi
    def create(self, vals_list):
        """Sin la línea de «caso creado» del hilo ni seguimiento de cambios: el libro de la Zona ya lo cuenta todo."""
        return super(ZaCasoMcp, self.with_context(mail_create_nolog=True, mail_notrack=True,
                                                  tracking_disable=True)).create(vals_list)

    @api.model
    def _za_solo_agente(self, usuario):
        """Un agente de IA por el MCP es siempre «solo agente» (celular enmascarado, sin adjuntos sensibles, no pisa el
        turno de una persona), aunque su usuario también sea de Gerencia o persona de la Zona. Lo pide el contexto, que
        solo pone el servidor al correr la herramienta de un agente."""
        return bool(self.env.context.get(CLAVE_COMO_AGENTE)) or super()._za_solo_agente(usuario)

    @api.private
    def _za_actividad(self, tipo, persona, resumen, nota=None, dia=None):
        """Una actividad del caso para la persona (en la lista de «Mis actividades» de Odoo). No manda el correo de
        «te asignaron una actividad»: el aviso va por Telegram. Solo a una persona de verdad: nunca a un agente de IA ni
        al usuario técnico de Juan (nadie los lee)."""
        self.ensure_one()
        if not persona._za_es_persona_real():
            raise UserError(self.env._('Una tarea es para una persona de la Zona, no para un agente de IA ni para el '
                                       'usuario técnico de Juan.'))
        return self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            tipo, date_deadline=dia, summary=resumen[:200], note=plaintext2html(nota) if nota else False,
            user_id=persona.id)

    # ------------------------------------------------------------------
    # Pasar a una persona
    # ------------------------------------------------------------------

    @api.private
    def _za_persona_para_tareas(self):
        """La persona de este caso a quien dejarle una tarea o un aviso: la del caso si es una persona de verdad
        (activa, ni agente de IA ni el usuario técnico de Juan) o, si no, la primera persona de verdad de la Zona; si
        no hay, vacío."""
        self.ensure_one()
        reales = self.persona_id | self.env['res.users']._za_personas()
        return next((persona for persona in (self.persona_id, *reales) if persona._za_es_persona_real()),
                    self.env['res.users'])

    @api.private
    def _za_pasar_a_persona(self, usuario, nota=None):
        """El agente le pasa el caso a la persona de la Zona: queda «espera a una persona» con la nota, avisa por
        Telegram, le deja una tarea y el agente ya no escribe en ese chat hasta que la persona lo tome o lo devuelva.
        Repetirlo no hace nada nuevo. Devuelve ``{ya_estaba, persona}``."""
        self.ensure_one()
        nota = _texto(nota, 'nota', MAX_NOTA)
        if self.espera_persona:
            return {'ya_estaba': True, 'persona': self.espera_persona_a_id}
        self._za_exigir_turno(usuario)   # si otra persona (o agente) lo tiene, «lo atiende X»
        persona = self._za_persona_para_tareas()
        if not persona:
            raise UserError(self.env._(
                'No hay ninguna persona de la Zona activa para recibirlo. Déjalo anotado con '
                'crear_tarea_de_llamada o avísale a Gerencia.'))
        canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
        chat = self.conversacion_id.sudo()
        if chat and chat.estado != 'cerrada':
            chat._poner_en_humano(usuario=persona)   # Juan calla: lo tiene una persona
        # Su WhatsApp oficial también, sin reloj de vuelta a Juan: sale en «Mis conversaciones» de la persona.
        self._za_oficial_con(persona, minutos=0)
        self.sudo().write({'espera_persona': True, 'espera_persona_nota': nota or False,
                           'espera_persona_a_id': persona.id, 'reclamado_por': False, 'reclamado_hasta': False})
        cliente = nombre_sin_celular(self.partner_id.sudo().display_name)
        self.env['dcasa.za.evento']._anotar(
            self, 'traspaso', canal, self.env._('%(quien)s lo pasó a %(persona)s.%(nota)s', quien=usuario.name,
                                                persona=persona.name, nota=f' {nota}' if nota else ''), usuario,
            datos={'a': persona.id, 'nota': nota or None})
        self._za_actividad('mail.mail_activity_data_todo', persona,
                           self.env._('Atender a %s (lo pasó un agente)', cliente), nota)
        if chat:
            chat._aviso(self.env._('El agente de IA %(agente)s pasó la conversación a %(persona)s. Motivo: %(nota)s',
                                   agente=usuario.name, persona=persona.name, nota=nota or '—'))
            chat._notificar_panel('estado')
        self.env['dcasa.conversacion']._za_avisar_a_la_persona(self.env._(
            '🙋 %(cliente)s necesita a una persona (lo pasó el agente %(agente)s).\n%(nota)s\nÁbrelo en CRM › Zona de '
            'Ataque.', cliente=cliente, agente=usuario.name, nota=nota or ''), self)
        return {'ya_estaba': False, 'persona': persona}

    # ------------------------------------------------------------------
    # Tarea de llamada
    # ------------------------------------------------------------------

    @api.private
    def _za_tarea_de_llamada(self, usuario, cuando, guion):
        """Una actividad de llamada para la persona del caso, con el guion. Pedirla dos veces (un reintento) para el
        mismo día y el mismo guion no la duplica. Devuelve ``{actividad, ya_estaba, persona, cuando_texto}``."""
        self.ensure_one()
        guion = _texto(guion, 'guion', MAX_GUION, obligatorio=True)
        dia, texto_cuando, _utc = leer_cuando(cuando)
        persona = self._za_persona_para_tareas()
        if not persona:
            raise UserError(self.env._('No hay ninguna persona de la Zona activa a quien dejarle la tarea. Avísale a '
                                       'Gerencia.'))
        resumen = self.env._('Llamar a %(cliente)s (%(cuando)s)', cliente=nombre_sin_celular(
            self.partner_id.sudo().display_name), cuando=texto_cuando)[:200]
        ya = self.env['mail.activity'].sudo().search([
            ('res_model', '=', self._name), ('res_id', '=', self.id), ('user_id', '=', persona.id),
            ('summary', '=', resumen), ('date_deadline', '=', dia)], limit=1)
        if ya:
            return {'actividad': ya, 'ya_estaba': True, 'persona': persona, 'cuando_texto': texto_cuando}
        actividad = self._za_actividad('mail.mail_activity_data_call', persona, resumen, guion, dia)
        self.env['dcasa.za.evento']._anotar(
            self, 'nota', self.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('%(quien)s dejó una tarea de llamada para %(persona)s: %(cuando)s.', quien=usuario.name,
                       persona=persona.name, cuando=texto_cuando), usuario, datos={'actividad_id': actividad.id})
        return {'actividad': actividad, 'ya_estaba': False, 'persona': persona, 'cuando_texto': texto_cuando}

    # ------------------------------------------------------------------
    # El resultado en el embudo
    # ------------------------------------------------------------------

    @api.private
    def _za_registrar_resultado(self, usuario, etapa=None, motivo=None, siguiente_paso=None, cuando=None):
        """La etapa del embudo (solo hacia adelante; «ganada» solo si hay una venta confirmada ligada al caso;
        «perdida» con motivo, como descartar) y/o el próximo paso. Devuelve lo que cambió."""
        self.ensure_one()
        paso = _texto(siguiente_paso, 'siguiente_paso', MAX_PASO)
        fecha_paso = leer_cuando(cuando, 'cuando')[2] if cuando else None
        if cuando and not paso:
            raise UserError(self.env._('Dime también el «siguiente_paso»: la fecha sola no dice qué hacer.'))
        if etapa is None and not paso:
            raise UserError(self.env._('Dime la «etapa» o el «siguiente_paso» (o los dos).'))
        canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
        cambios = []
        if etapa is not None:
            if etapa not in ETAPAS_DEL_AGENTE:
                raise UserError(self.env._('Esa etapa no existe. Las que hay: %s.', ', '.join(ETAPAS_DEL_AGENTE)))
            if etapa == 'perdida':
                self.env['dcasa.za.caso'].za_descartar(self.id, motivo or '', paso or None)
                cambios.append('perdido')
            elif etapa == 'ganada':
                if not self.sudo().orden_ids.filtered(lambda orden: orden.state == 'sale'):
                    raise UserError(self.env._(
                        'No hay una venta confirmada ligada a este caso, así que no se marca como ganada. La venta '
                        'la cierra la persona de la Zona y solo Caja confirma el pago.'))
                if self._terminar('cerrado', canal, usuario, detalle=self.env._('%s marcó la venta como ganada.',
                                                                                usuario.name), tipo='venta'):
                    cambios.append('cerrado')
            elif self._subir_a(ETAPAS_DEL_AGENTE[etapa], canal, usuario):
                cambios.append(ETAPAS_DEL_AGENTE[etapa])
            else:
                raise UserError(self.env._(
                    'El caso ya está en «%s»: el embudo solo avanza, no retrocede.', dict(R.ETAPAS)[self.etapa]))
        if paso and self.abierto:
            self.sudo().write({'proximo_paso': paso, 'proximo_paso_fecha': fecha_paso or False})
            cambios.append('proximo_paso')
        self.env['dcasa.za.evento']._anotar(
            self, 'resultado', canal, self.env._('%(quien)s registró: %(que)s.', quien=usuario.name, que=', '.join(
                [dict(R.ETAPAS).get(c, c) for c in cambios if c != 'proximo_paso']
                + ([self.env._('próximo paso: %s', paso)] if 'proximo_paso' in cambios else [])) or '—'),
            usuario, datos={'etapa': etapa, 'motivo': motivo, 'siguiente_paso': paso or None})
        self.invalidate_recordset()
        return {'cambios': cambios}

    # ------------------------------------------------------------------
    # Las tres versiones de un mensaje (gasta IA de Juan)
    # ------------------------------------------------------------------

    @api.private
    def _za_sugerir_versiones(self):
        """Suave · medio · directo, redactadas por Juan con las reglas de la Zona (``za_sugerencias``, de la pieza de
        envíos: es el UNICO lugar donde se pide; si cambia de dueño, se cambia aquí). No envía nada y gasta IA de Juan,
        que tiene su propio control de gasto. Devuelve ``{ok, versiones, avisos}`` o ``{ok: False, error,
        reintentar}``."""
        self.ensure_one()
        respuesta = self.env['dcasa.za.caso'].za_sugerencias(self.id)
        if respuesta.get('ok'):
            return {'ok': True, 'versiones': respuesta['versiones'], 'avisos': respuesta.get('avisos') or []}
        return {'ok': False, 'error': respuesta.get('aviso') or self.env._('No llegaron las versiones del mensaje.'),
                'reintentar': bool(respuesta.get('reintentar'))}


class ResUsersMcpZa(models.Model):
    _inherit = 'res.users'

    @api.private
    def _za_es_persona_real(self):
        """¿Es una persona de verdad a quien dejarle una tarea o un aviso? Activa, interna, ni el usuario técnico de
        Juan ni un agente de IA (a menos que además sea persona de la Zona: la misma gente que usa su llave y trabaja
        la pantalla)."""
        persona = self.sudo()
        if len(persona) != 1 or not persona.active or persona.share or persona.has_group(GRUPO_DE_JUAN):
            return False
        return not persona._brian_es_agente() or persona.has_group(GRUPO_PERSONA)


class DcasaConversacionMcpZa(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.private
    @api.model
    def _za_canal_de(self, usuario):
        """Lo que entra por el MCP es el agente (canal «mcp»), aunque su usuario también sea persona de la Zona."""
        if self.env.context.get(CLAVE_COMO_AGENTE):
            return 'mcp'
        return super()._za_canal_de(usuario)


class JuanClienteMcpZa(models.AbstractModel):
    _inherit = 'dcasa.juan.cliente'

    @api.private
    @api.model
    def revisar_texto(self, texto, canal=Q.CANAL_QR, precios_ok=None, *, autor=None, zona=None,
                      precios_producto=None, existencias_ok=None, disponibilidad_ok=None, **extras):
        """La guardia de salida de siempre; lo que escribe un agente de IA por el MCP va con ``autor='agente'``
        (nunca se presenta como una persona) aunque su usuario también sea persona de la Zona o de Gerencia. Los
        demás extras (``emojis_ok``, ``modo``) pasan tal cual; ``modo='avisar'`` solo vale con una persona, así que
        con ``autor='agente'`` el agente sigue en el modo estricto."""
        if self.env.context.get(CLAVE_COMO_AGENTE):
            autor = 'agente'
        return super().revisar_texto(texto, canal, precios_ok, autor=autor, zona=zona,
                                     precios_producto=precios_producto, existencias_ok=existencias_ok,
                                     disponibilidad_ok=disponibilidad_ok, **extras)
