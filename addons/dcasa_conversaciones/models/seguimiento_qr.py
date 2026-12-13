"""El WhatsApp de seguimiento (docs/SEGUIMIENTO_QR.md, decisión de la dueña del 2026-12-02).

El WhatsApp oficial solo deja escribir texto libre durante las 24 horas que siguen al último mensaje del cliente. Pasado
eso, un cliente caliente («apártame la cama, vuelvo en 4 o 5 días») se pierde. La dueña decidió seguirlo por un SEGUNDO
número, el del QR (el puente ``puente-wa``), aunque el cliente nunca le haya escrito a ese número («solo el número QR»),
y que ahí contesten Juan y las vendedoras desde Odoo («pueden ambos»).

Escribir primero desde un número que el cliente no conoce es lo que hace que WhatsApp bloquee un número y lo que suena a
acoso. Por eso este archivo pone los frenos en el servidor, para todos los caminos (Sofía, la factura, la ficha):

* se enciende a mano en los Ajustes de Juan y solo con el QR conectado;
* nunca a quien pidió que no le escribamos (``dcasa_no_contactar``, en la ficha: vale en todos los canales);
* un tope de primeros mensajes por día y unos minutos entre uno y otro (lo que no cabe ahora, sale después, programado);
* fuera del horario laboral no sale: se programa para la próxima apertura;
* si no contestó, no se le vuelve a escribir primero en unos días (solo una vez);
* cada primer mensaje queda en un libro que no se edita (``dcasa.primer.contacto``): quién, cuándo, por qué y de dónde
  salió el permiso (Ley 81: escribió antes por el WhatsApp oficial, o compró y es su factura). El libro no se toca
  nunca; para «ya le escribimos» y para el tope del día solo cuenta el asiento cuyo mensaje salió o va a salir
  (``_vigentes``): uno que falló o se canceló no frena nada;
* un primer mensaje PROGRAMADO vuelve a pasar los frenos a la hora de salir (``_despachar_programado``): si el cliente
  pidió que no le escribamos, volvió a escribir por el oficial, ya contestó por este número o su oportunidad se cerró,
  no sale y se le avisa a quien lo programó.

Cuando el cliente contesta, su respuesta entra a la MISMA conversación (llave canal + celular) y Juan la atiende
sabiendo lo que ya se habló por el oficial (``contexto_previo``, unos días, como dato y no como orden).
"""
import re
import time as reloj
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.modules import module as modulo_odoo
from odoo.tools import SQL

from . import celulares
from . import horario as H
from .ajustes import CANALES_CON_CELULAR
from .mensaje import CLAVE_SISTEMA

CANAL_QR = 'whatsapp_qr'
# Canales de Meta: texto libre solo dentro de las 24 horas desde el último mensaje del cliente.
CANALES_CON_VENTANA = frozenset({'whatsapp_cloud', 'messenger', 'instagram'})
VENTANA_24H = timedelta(hours=24)
# Cuánto tiempo Juan recuerda lo que se habló por el oficial.
DIAS_DE_CONTEXTO = 7
MAX_CONTEXTO = 600
MAX_PRIMER_MENSAJE = 1000
# Lo más lejos que se programa un primer mensaje (el panel deja programar hasta 30 días).
MAX_DIAS_PARA_PROGRAMAR = 14

MOTIVOS = [
    ('seguir_qr', 'Seguimiento de Sofía'),
    ('factura', 'Envío de una factura'),
    ('manual', 'Escrito desde la ficha del cliente'),
]
# La frase que llevaba al final el primer mensaje por el QR hasta el 2026-12-10 (la dueña pidió quitarla). YA NO se
# agrega a ningún mensaje. Se conserva solo para reconocer los mensajes viejos que quedaron en el libro
# (``textos_posibles``). La protección sigue intacta: si el cliente escribe «BAJA», «no me escriban» o «no me interesa»
# queda en «No contactar» (``horario.pide_no_contactar``) y no se le vuelve a escribir.
FRASE_DE_BAJA_ANTIGUA = 'Si prefieres que no te escribamos por aquí, responde BAJA.'
# El asiento del libro cuenta mientras su mensaje salió o va a salir. «Fallido», cancelado o borrado: no cuenta.
ESTADOS_QUE_CUENTAN = ('enviado', 'por_enviar', 'programado')
# Para el contador «Primeros mensajes hoy»: solo lo que de verdad salió por el QR (no lo programado ni lo que espera).
ESTADOS_ENVIADO = ('enviado',)
# El asiento que ``_dcasa_iniciar_en_qr`` acaba de anotar viaja en el contexto hasta ``_crear_mensaje_de_odoo``, que lo
# liga a su mensaje en la MISMA confirmación (``enviar_respuesta`` confirma la base antes de llamar al Worker).
CONTEXTO_PRIMER_CONTACTO = 'dcasa_primer_contacto'
# Cada cuánto se le vuelve a preguntar al Worker si el puente está conectado. Una pantalla o una aprobación preguntaban
# dos o tres veces seguidas, con hasta 28 segundos de espera cada una si el Worker no contesta.
SEGUNDOS_DE_SALUD = 60
# En las pruebas no se guarda (cada una simula su Worker); la que prueba esto lo enciende.
SALUD_GUARDADA_EN_PRUEBAS = False
_salud_guardada = {}   # {base: (momento, estado del QR)}
# Cómo dice el Worker (``detalle``) que WhatsApp restringió, limitó o cerró la cuenta: el puente se queda quieto en
# «bloqueado» (cierres 402, 403 y 406) y no reintenta solo. «Limitado» y «restringido» se aceptan por si cambia.
_BLOQUEADO = re.compile(r'^\s*(?:bloquead[oa]|limitad[oa]|restringid[oa]|cuenta cerrada)\b', re.IGNORECASE)


def ventana_abierta(canal, ultimo_mensaje_cliente, ahora):
    """¿Se le puede escribir ahora un texto libre por este canal? (QR y Telegram no tienen ventana)."""
    if canal not in CANALES_CON_VENTANA:
        return True
    return bool(ultimo_mensaje_cliente) and ahora - ultimo_mensaje_cliente < VENTANA_24H


def celular_e164(*candidatos):
    """El primer celular válido entre los candidatos, en el formato del id de WhatsApp (E.164 sin «+»), o ``''``."""
    for candidato in candidatos:
        tipo, valor = celulares.interpretar(candidato or '')
        if tipo == 'pa':
            return f'{celulares.PREFIJO_PANAMA}{valor}'
        if tipo == 'intl':
            return valor
    return ''


def textos_posibles(texto):
    """El texto tal cual y como salía con la frase de baja (los mensajes de antes del 2026-12-10): para reconocer un
    envío reciente igual y no repetirlo. Lo que sale ahora es siempre el texto sin la frase."""
    texto = (texto or '').strip()
    return [texto, f'{texto}\n\n{FRASE_DE_BAJA_ANTIGUA}' if texto else FRASE_DE_BAJA_ANTIGUA]


class DcasaPrimerContacto(models.Model):
    """Libro de las veces que ESCRIBIMOS PRIMERO por el WhatsApp de seguimiento. No se edita ni se borra."""
    _name = 'dcasa.primer.contacto'
    _description = 'Primer mensaje por el WhatsApp de seguimiento'
    _order = 'create_date desc, id desc'

    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    # «restrict»: el libro es el registro de Ley 81; borrar la conversación no puede borrarlo por debajo (SQL).
    conversacion_id = fields.Many2one('dcasa.conversacion', 'Conversación (QR)', required=True, readonly=True,
                                      index=True, ondelete='restrict')
    origen_id = fields.Many2one('dcasa.conversacion', 'Venía de', readonly=True, ondelete='set null',
                                help='La conversación del WhatsApp oficial (u otro canal) de donde viene el cliente.')
    usuario_id = fields.Many2one('res.users', 'Quién', required=True, readonly=True, ondelete='restrict')
    motivo = fields.Selection(MOTIVOS, required=True, readonly=True)
    base_legal = fields.Char('Por qué se le pudo escribir', required=True, readonly=True)
    celular = fields.Char('Celular', required=True, readonly=True)
    texto = fields.Text('Mensaje', readonly=True)
    sale_en = fields.Datetime('Sale', readonly=True, help='Cuándo sale (vacío = salió al momento).')

    def write(self, vals):
        raise UserError(self.env._('El libro de primeros mensajes no se edita.'))

    def unlink(self):
        raise UserError(self.env._('El libro de primeros mensajes no se borra.'))

    def _vigentes(self, estados=ESTADOS_QUE_CUENTAN):
        """Los asientos cuyo mensaje salió o va a salir (enviado, por enviar o programado). El que falló, se canceló o
        no salió NO cuenta para «ya le escribimos» ni para el tope del día (auditoría de Sofía, 2026-12-03: un envío
        fallido dejaba al cliente 30 días sin seguimiento). El libro no se toca: se mira en qué quedó su mensaje, así
        que un «Reintentar» que sí sale vuelve a contar solo. ``estados``: en cuáles tiene que estar el mensaje
        (``ESTADOS_ENVIADO`` para contar solo lo que de verdad salió)."""
        if not self:
            return self
        con_mensaje = set(self.env['dcasa.mensaje'].sudo().search([
            ('dcasa_primer_contacto_id', 'in', self.ids), ('tipo', '=', 'mensaje'),
            ('estado_envio', 'in', list(estados))]).dcasa_primer_contacto_id.ids)
        return self.filtered(lambda asiento: asiento.id in con_mensaje)

    @api.model
    def _enviados_del_dia(self, ajustes=None, ahora=None):
        """Cuántos primeros mensajes SALIERON por el QR hoy (día de Panamá, el del horario de los Ajustes de Juan):
        solo los que están «enviados» (ni los fallidos, ni los programados que todavía no salen, ni los que esperan).
        El día de un asiento es el mismo con el que se cuenta el tope (``sale_en`` o, si salió al momento, cuándo se
        anotó), así «N de M» compara lo mismo. Cuenta todos los motivos (Sofía, la factura, la ficha, la Zona): para
        WhatsApp todos son una persona nueva a la que se le escribe primero."""
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        horario = ajustes.horario()
        hoy = H.a_local(ahora, horario).date()
        zona = H.cargar_zona(horario.zona)
        inicio = H.a_utc(datetime.combine(hoy, time(0, 0), tzinfo=zona))
        fin = H.a_utc(datetime.combine(hoy + timedelta(days=1), time(0, 0), tzinfo=zona))
        asientos = self.sudo().search([
            '|', '&', ('sale_en', '>=', inicio), ('sale_en', '<', fin),
            '&', ('sale_en', '=', False), '&', ('create_date', '>=', inicio), ('create_date', '<', fin)])
        return len(asientos._vigentes(ESTADOS_ENVIADO))


class DcasaMensaje(models.Model):
    _inherit = 'dcasa.mensaje'

    dcasa_primer_contacto_id = fields.Many2one(
        'dcasa.primer.contacto', 'Primer mensaje (libro)', readonly=True, copy=False, index='btree_not_null',
        ondelete='restrict',
        help='El asiento del libro de primeros mensajes al que corresponde este mensaje. Con él se sabe si ese primer '
             'mensaje salió de verdad.')

    def _marcar_enviado_sin_partes(self, id_externo):
        """Si el Worker ya había registrado su eco de este mensaje, el eco es el que queda: se lleva también el asiento
        del libro (si no, un primer mensaje que SÍ salió dejaría de contar)."""
        asiento = self.sudo().dcasa_primer_contacto_id
        mensaje = super()._marcar_enviado_sin_partes(id_externo)
        if asiento and mensaje.exists() and not mensaje.sudo().dcasa_primer_contacto_id:
            mensaje.with_context(**{CLAVE_SISTEMA: True}).sudo().write({'dcasa_primer_contacto_id': asiento.id})
        return mensaje


class DcasaConversacion(models.Model):
    _inherit = 'dcasa.conversacion'

    dcasa_iniciada_por = fields.Selection(
        [('cliente', 'El cliente'), ('equipo', 'Nosotros (seguimiento)')], 'Quién escribió primero',
        default='cliente', readonly=True, copy=False)
    dcasa_viene_de_id = fields.Many2one(
        'dcasa.conversacion', 'Venía de', readonly=True, copy=False, ondelete='set null',
        help='La conversación del WhatsApp oficial (u otro canal) desde la que se pasó a este número.')
    dcasa_contexto_previo = fields.Text('Lo que se habló antes', readonly=True, copy=False)
    dcasa_contexto_hasta = fields.Datetime('Juan lo recuerda hasta', readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Lo que se le manda a Juan
    # ------------------------------------------------------------------

    def _estado_para_worker(self, ajustes=None):
        estado = super()._estado_para_worker(ajustes)
        if self.dcasa_contexto_previo and self.dcasa_contexto_hasta \
                and self.dcasa_contexto_hasta > fields.Datetime.now():
            estado['contexto_previo'] = self.dcasa_contexto_previo[:MAX_CONTEXTO]
        return estado

    # ------------------------------------------------------------------
    # ¿Se puede?
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_qr_disponible(self, ajustes=None):
        """``(True, '')`` si el WhatsApp de seguimiento está encendido y conectado; si no, ``(False, por qué)``."""
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        if not ajustes.qr_seguimiento_activo:
            return False, self.env._('El WhatsApp de seguimiento está apagado (Ajustes de Juan).')
        estado = self._dcasa_qr_estado()
        if estado['bloqueado']:
            return False, self.env._(
                'WhatsApp bloqueó o limitó el número de seguimiento: no sale nada hasta que una persona lo revise '
                '(Conexiones).')
        if not estado['conectado']:
            return False, self.env._('El WhatsApp de seguimiento no está conectado ahora.')
        return True, ''

    @api.model
    def _dcasa_qr_conectado(self):
        """¿El puente del QR está conectado? (ver ``_dcasa_qr_estado``)."""
        return self._dcasa_qr_estado()['conectado']

    @api.model
    def _dcasa_qr_estado(self, timeout=None):
        """Lo que se sabe del puente del QR: ``{'consultado', 'conectado', 'bloqueado', 'detalle'}``.

        Se le pregunta al Worker como mucho una vez cada ``SEGUNDOS_DE_SALUD`` (por proceso): la pantalla de Sofía, la
        revisión y cada aprobación preguntaban una tras otra. Si en ese minuto el puente se cae, el envío queda «por
        enviar» o fallido, y un fallido ya no cuenta en el libro.

        * ``consultado``: el Worker contestó algo sobre este canal. Si no (Worker caído, canal sin configurar) no se
          sabe nada: ``conectado`` y ``bloqueado`` quedan en ``False`` y quien decida algo con eso (pausar la Zona, dar
          por terminado un bloqueo) no debe hacerlo.
        * ``bloqueado``: WhatsApp restringió, limitó o cerró la cuenta (el puente se queda quieto y no reintenta solo).
          El Worker lo dice en ``detalle`` («bloqueado: …», ``juan/src/canales/whatsappQr.ts``) o con ``bloqueado``.

        ``timeout``: un tiempo máximo más corto para quien no es una pantalla (el vigilante del QR de los crons). Un
        «no contestó» obtenido con él NO se guarda: una pantalla que espera 12 s sí habría tenido su respuesta, y no se
        le puede dar por caído un puente que solo tardó más que el vigilante.
        """
        guardar = SEGUNDOS_DE_SALUD > 0 and (not modulo_odoo.current_test or SALUD_GUARDADA_EN_PRUEBAS)
        base, ahora = self.env.cr.dbname, reloj.monotonic()
        guardado = _salud_guardada.get(base) if guardar else None
        if guardado and ahora - guardado[0] < SEGUNDOS_DE_SALUD:
            return dict(guardado[1])
        Cliente = self.env['dcasa.juan.cliente']
        salud = Cliente.salud(timeout=timeout) if timeout else Cliente.salud()
        canal = (salud.get('canales') or {}).get(CANAL_QR) if salud.get('ok') else None
        consultado = isinstance(canal, dict)
        detalle = str(canal.get('detalle') or '')[:300] if consultado else ''
        conectado = consultado and bool(canal.get('conectado'))
        estado = {'consultado': consultado, 'conectado': conectado, 'detalle': detalle,
                  'bloqueado': consultado and not conectado
                  and (canal.get('bloqueado') is True or bool(_BLOQUEADO.match(detalle)))}
        if guardar and (consultado or not timeout):
            _salud_guardada[base] = (ahora, estado)
        return dict(estado)

    @api.model
    def _dcasa_celular_de(self, partner, origen=None):
        """El celular del cliente para el QR: el del chat oficial si viene de ahí; si no, el de su ficha."""
        candidatos = []
        if origen and origen.canal in CANALES_CON_CELULAR:
            candidatos.append(origen.id_externo)
        if 'dcasa_celular' in partner._fields:
            candidatos.append(partner.dcasa_celular)
        candidatos.append(partner.phone)
        if 'mobile' in partner._fields:
            candidatos.append(partner.mobile)
        return celular_e164(*candidatos)

    @api.model
    def _dcasa_conversacion_qr(self, partner, celular=None, crear=False):
        """La conversación del cliente en el WhatsApp de seguimiento (la crea, con SU ficha, si ``crear``)."""
        celular = celular or self._dcasa_celular_de(partner)
        if not celular:
            return self.browse()
        Conversacion = self.sudo()
        conv = Conversacion.search([('canal', '=', CANAL_QR), ('id_externo', '=', celular)], limit=1)
        if conv or not crear:
            return conv
        self._bloquear(CANAL_QR, celular)
        conv = Conversacion.search([('canal', '=', CANAL_QR), ('id_externo', '=', celular)], limit=1)
        if conv:
            return conv
        # La ficha se pone a mano (no por búsqueda del celular): la del cliente que se está siguiendo, aunque otra ficha
        # (una empresa, un familiar) tenga el mismo número.
        return Conversacion.with_context(mail_create_nolog=True, mail_create_nosubscribe=True).create({
            'canal': CANAL_QR, 'id_externo': celular, 'partner_id': partner.id, 'estado': 'bot',
            'dcasa_iniciada_por': 'equipo',
        })

    @api.model
    def _dcasa_ultimo_primer_contacto(self, partner, celular=None, desde=None):
        """El último primer mensaje de seguimiento a este cliente que salió o va a salir (las facturas no cuentan para
        «no insistir»; un envío fallido o cancelado, tampoco). Se busca por su ficha y también por el NÚMERO: la misma
        persona puede tener el chat en una ficha y la oportunidad en otra (el contacto y su empresa)."""
        de_quien = [('partner_id', '=', partner.id)]
        if celular:
            de_quien = ['|', ('celular', '=', celular)] + de_quien
        dominio = [('motivo', '!=', 'factura')] + de_quien
        if desde:
            dominio.append(('create_date', '>', desde))
        return self.env['dcasa.primer.contacto'].sudo().search(dominio)._vigentes()[:1]

    @api.model
    def _dcasa_motivo_para_no_escribir(self, partner, motivo, ajustes=None, ahora=None, origen=None):
        """Por qué NO se le puede escribir primero por el QR a este cliente (``''`` = sí se puede).

        No mira el cupo del día ni el horario: eso no impide, solo programa para después (``_dcasa_cuando_sale``).
        ``origen``: la conversación de donde viene (el oficial). Se mira el MISMO número al que saldría el mensaje.
        """
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        if not partner:
            return self.env._('Falta el cliente.')
        if partner.dcasa_no_contactar:
            return self.env._('%s pidió que no le escribamos.', partner.display_name)
        celular = self._dcasa_celular_de(partner, origen)
        if not celular:
            return self.env._('%s no tiene un celular válido en su ficha.', partner.display_name)
        conv = self._dcasa_conversacion_qr(partner, celular)
        if conv and conv.ultimo_mensaje_cliente:
            return ''   # ya nos escribió a este número: no es un primer mensaje
        dias = ajustes.qr_dias_sin_repetir
        if motivo != 'factura' and dias > 0:   # 0 = sin espera (pedido de la dueña, 2026-12-11)
            ultimo = self._dcasa_ultimo_primer_contacto(partner, celular, ahora - timedelta(days=dias))
            if ultimo:
                return self.env._(
                    'Ya le escribimos por el WhatsApp de seguimiento el %(cuando)s y no ha contestado. Para no '
                    'insistir, no se le vuelve a escribir primero hasta que pasen %(dias)s días.',
                    cuando=H.texto_fecha_hora(ultimo.create_date, ajustes.horario()), dias=dias)
        return ''

    @api.model
    def _dcasa_cuando_sale(self, ajustes=None, ahora=None):
        """Cuándo puede salir el próximo primer mensaje: ``None`` = ahora; si no, la hora (UTC) programada.

        Respeta el horario laboral, el tope del día (lo que no cabe, sale el día siguiente) y los minutos entre uno y
        otro. ``qr_primeros_por_dia`` = 0 es SIN TOPE (docs/ZONA_DE_ATAQUE.md, C4): ningún día se da por lleno, así que
        el tope nunca difiere un mensaje (los minutos entre uno y otro y el horario siguen como estén).
        """
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        horario = ajustes.horario()
        # Solo lo que salió o va a salir: un envío fallido o cancelado no ocupa un turno del día.
        recientes = self.env['dcasa.primer.contacto'].sudo().search(
            [('create_date', '>=', ahora - timedelta(days=MAX_DIAS_PARA_PROGRAMAR + 2))])._vigentes()
        momentos = sorted(c.sale_en or c.create_date for c in recientes)
        espacio = timedelta(minutes=ajustes.qr_minutos_entre_primeros)
        tope = ajustes.qr_primeros_por_dia   # 0 = sin tope
        candidato = H.siguiente_horario_laboral(ahora, horario) or ahora
        for _dia in range(MAX_DIAS_PARA_PROGRAMAR):
            dia = H.a_local(candidato, horario).date()
            del_dia = [m for m in momentos if H.a_local(m, horario).date() == dia]
            if not tope or len(del_dia) < tope:
                # Los minutos entre uno y otro no se reinician a medianoche: cuenta el último hasta ese día, aunque
                # haya salido la noche anterior (el tope sí es por día).
                hasta_ese_dia = [m for m in momentos if H.a_local(m, horario).date() <= dia]
                if hasta_ese_dia:
                    candidato = max(candidato, hasta_ese_dia[-1] + espacio)
                candidato = H.siguiente_horario_laboral(candidato, horario) or candidato
                if H.a_local(candidato, horario).date() == dia:
                    break
                continue   # el espacio lo pasó al día siguiente: se revisa ese día
            # Ese día ya está lleno: la primera hora laboral del día siguiente.
            manana = H.a_utc(datetime.combine(dia + timedelta(days=1), time(0, 0), tzinfo=H.cargar_zona(horario.zona)))
            candidato = H.siguiente_horario_laboral(manana, horario) or manana
        if candidato <= ahora + timedelta(minutes=1):
            return None
        # Hacia arriba y con margen: ``enviar_respuesta`` rechaza una hora a menos de 1 minuto de SU ahora.
        candidato = max(candidato, ahora + timedelta(minutes=2))
        if candidato.second or candidato.microsecond:
            candidato = candidato.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return candidato

    # ------------------------------------------------------------------
    # Escribir primero
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_resumen_para_juan(self, origen, resumen=None):
        """Lo que Juan va a saber de lo que se habló antes: el resumen que le pasen, o el de IA del chat de origen."""
        texto = (resumen or (origen.resumen_ia if origen else '') or '').strip()
        if not texto and origen:
            texto = self.env._('Venía hablando por %(canal)s; su último mensaje: «%(ultimo)s».',
                               canal=dict(self._fields['canal'].selection).get(origen.canal, origen.canal),
                               ultimo=(origen.ultimo_mensaje_texto or '')[:200])
        return ' '.join(texto.split())[:MAX_CONTEXTO]

    @api.model
    def _dcasa_iniciar_en_qr(self, partner, texto, motivo, origen=None, adjuntos=None, resumen=None, tomar_de=None,
                             base_legal=None):
        """Le escribe primero al cliente por el WhatsApp de seguimiento. Devuelve lo mismo que ``enviar_respuesta``
        más ``conversacion_id``. Cualquier freno es un ``UserError`` claro (no se manda nada)."""
        if motivo not in dict(MOTIVOS):
            raise UserError(self.env._('Motivo desconocido.'))
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        disponible, por_que = self._dcasa_qr_disponible(ajustes)
        if not disponible:
            raise UserError(por_que)
        partner = partner.sudo()
        freno = self._dcasa_motivo_para_no_escribir(partner, motivo, ajustes, origen=origen)
        if freno:
            raise UserError(freno)
        texto = (texto or '').strip()
        if len(texto) > MAX_PRIMER_MENSAJE:
            raise UserError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_PRIMER_MENSAJE))
        celular = self._dcasa_celular_de(partner, origen)
        conv = self._dcasa_conversacion_qr(partner, celular, crear=True)
        primer_mensaje = not conv.ultimo_mensaje_cliente
        valores = {}
        if origen and origen != conv:
            valores['dcasa_viene_de_id'] = origen.id
            if not conv.oportunidad_id and origen.oportunidad_id:
                valores['oportunidad_id'] = origen.oportunidad_id.id
        contexto = self._dcasa_resumen_para_juan(origen, resumen) if (origen or resumen) else ''
        if contexto:
            valores.update({'dcasa_contexto_previo': contexto,
                            'dcasa_contexto_hasta': fields.Datetime.now() + timedelta(days=DIAS_DE_CONTEXTO)})
        if valores:
            conv.with_context(**{'tracking_disable': True}).sudo().write(valores)
        cuando, asiento = None, self.env['dcasa.primer.contacto']
        if primer_mensaje:
            self._dcasa_tomar_turno(ajustes)
            cuando = self._dcasa_cuando_sale(ajustes)
            asiento = self.env['dcasa.primer.contacto'].sudo().create({
                'partner_id': partner.id, 'conversacion_id': conv.id, 'origen_id': origen.id if origen else False,
                'usuario_id': self.env.uid, 'motivo': motivo, 'celular': conv.id_externo, 'texto': texto,
                'sale_en': cuando,
                'base_legal': base_legal or self._dcasa_base_legal(partner, origen, motivo),
            })
        ids_adjuntos = [a.id for a in adjuntos] if adjuntos else None
        if adjuntos:
            adjuntos.sudo().write({'res_model': conv._name, 'res_id': conv.id})
        # El asiento viaja con el mensaje: quedan ligados en la misma confirmación (ver ``_crear_mensaje_de_odoo``).
        resultado = self.with_context(**{CONTEXTO_PRIMER_CONTACTO: asiento.id or False}).enviar_respuesta(
            conv.id, texto, ids_adjuntos, programar_para=cuando.isoformat() if cuando else None, tomar_de=tomar_de)
        if origen and origen != conv:
            origen._aviso(self.env._(
                '%(quien)s siguió a este cliente por el WhatsApp de seguimiento.', quien=self.env.user.name))
        conv._aviso(self.env._('%(quien)s le escribió primero por el WhatsApp de seguimiento%(cuando)s.',
                               quien=self.env.user.name,
                               cuando=self.env._(' (sale el %s)', H.texto_fecha_hora(cuando, ajustes.horario()))
                               if cuando else ''))
        resultado['conversacion_id'] = conv.id
        resultado['programado_para'] = H.a_iso(cuando) if cuando else None
        return resultado

    @api.model
    def _dcasa_tomar_turno(self, ajustes):
        """Un primer mensaje a la vez. Dos personas aprobando en el mismo segundo calculaban el mismo turno (cada una
        con su «foto» de la base, sin ver el asiento de la otra) y los dos mensajes salían juntos, sin los minutos
        entre uno y otro. Tocar la fila de los Ajustes hace que la segunda espere a la primera y, cuando esta se
        confirma, choque («could not serialize access»): Odoo repite sola su petición con una foto nueva, donde ya ve
        el asiento y toma el turno siguiente. Se suelta al confirmar (antes de llamar al Worker)."""
        self.env.cr.execute(SQL('UPDATE dcasa_juan_ajustes SET write_date = write_date WHERE id = %s', ajustes.id))

    def _crear_mensaje_de_odoo(self, texto, adjuntos=None, usuario=None, programado_para=None, cita=None):
        """El mensaje de un «escribir primero» queda ligado a su asiento del libro (con eso se sabe después si salió).
        El contexto lo puede mandar cualquiera por RPC: solo vale el asiento de ESTA conversación, anotado por quien
        escribe y que todavía no tiene mensaje."""
        mensaje = super()._crear_mensaje_de_odoo(texto, adjuntos, usuario=usuario, programado_para=programado_para,
                                                 cita=cita)
        asiento_id = self.env.context.get(CONTEXTO_PRIMER_CONTACTO)
        if asiento_id and isinstance(asiento_id, int) and not isinstance(asiento_id, bool):
            asiento = self.env['dcasa.primer.contacto'].sudo().browse(asiento_id).exists()
            if asiento and asiento.conversacion_id == self and asiento.usuario_id.id == self.env.uid \
                    and not self.env['dcasa.mensaje'].sudo().search_count(
                        [('dcasa_primer_contacto_id', '=', asiento.id)], limit=1):
                mensaje.with_context(**{CLAVE_SISTEMA: True}).sudo().write({'dcasa_primer_contacto_id': asiento.id})
        return mensaje

    # ------------------------------------------------------------------
    # El primer mensaje programado, a su hora
    # ------------------------------------------------------------------

    def _dcasa_por_que_ya_no_sale(self, asiento):
        """Por qué un primer mensaje programado ya NO debe salir (``''`` = sale). Entre que se programó (los minutos
        entre uno y otro, el tope del día, fuera del horario) y su hora pudo pasar de todo (auditoría de Sofía,
        2026-12-03: salía aunque el cliente hubiera pedido que no le escribieran, vuelto a escribir o comprado)."""
        self.ensure_one()
        conv = self.sudo()
        if conv.partner_id.dcasa_no_contactar or asiento.partner_id.dcasa_no_contactar:
            return self.env._('el cliente pidió que no le escribamos')
        if asiento.motivo == 'factura':
            return ''   # su factura se le manda igual
        if conv.ultimo_mensaje_cliente:
            return self.env._('el cliente ya escribió por este número: contéstale en este chat')
        origen = asiento.origen_id
        if origen and origen.ultimo_mensaje_cliente and origen.canal in CANALES_CON_VENTANA \
                and origen.ultimo_mensaje_cliente > asiento.create_date \
                and ventana_abierta(origen.canal, origen.ultimo_mensaje_cliente, fields.Datetime.now()):
            return self.env._('volvió a escribir por %s: contéstale por ahí, sin usar el otro número',
                              dict(self._fields['canal'].selection).get(origen.canal, origen.canal))
        if asiento.motivo == 'seguir_qr':
            oportunidad = conv.oportunidad_id or origen.oportunidad_id
            if oportunidad and not (oportunidad.active and oportunidad.won_status == 'pending'):
                return self.env._('su oportunidad ya se cerró')
        return ''

    def _despachar_programado(self, mensaje):
        """Un primer mensaje por el WhatsApp de seguimiento vuelve a pasar los frenos a la hora de salir; si ya no
        debe, queda como nota interna y se le avisa a quien lo programó. Si sale, el mensaje nuevo se lleva el asiento
        del libro."""
        self.ensure_one()
        asiento = mensaje.sudo().dcasa_primer_contacto_id
        if asiento:
            motivo = self._dcasa_por_que_ya_no_sale(asiento)
            if motivo:
                self._programado_ya_no_sale(mensaje, motivo)
                return self.env['dcasa.mensaje']
        nuevo = super()._despachar_programado(mensaje)
        if asiento and nuevo:
            nuevo.with_context(**{CLAVE_SISTEMA: True}).sudo().write({'dcasa_primer_contacto_id': asiento.id})
        return nuevo

    @api.model
    def _dcasa_base_legal(self, partner, origen, motivo):
        """Por qué se le pudo escribir (queda en el libro): de dónde viene el contacto."""
        if motivo == 'factura':
            return self.env._('Es cliente: se le envía su factura.')
        if origen and origen.ultimo_mensaje_cliente:
            return self.env._('Nos escribió por %(canal)s el %(cuando)s.',
                              canal=dict(self._fields['canal'].selection).get(origen.canal, origen.canal),
                              cuando=fields.Date.to_string(origen.ultimo_mensaje_cliente.date()))
        return self.env._('Cliente con ficha en D\'CASA (%s).', partner.display_name)
