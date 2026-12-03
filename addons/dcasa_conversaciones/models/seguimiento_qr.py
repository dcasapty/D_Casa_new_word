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
  salió el permiso (Ley 81: escribió antes por el WhatsApp oficial, o compró y es su factura).

Cuando el cliente contesta, su respuesta entra a la MISMA conversación (llave canal + celular) y Juan la atiende
sabiendo lo que ya se habló por el oficial (``contexto_previo``, unos días, como dato y no como orden).
"""
import re
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import celulares
from . import horario as H
from .ajustes import CANALES_CON_CELULAR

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
# Lo que siempre lleva un primer mensaje: quién escribe y cómo dejar de recibir. Si el texto no lo trae, se agrega.
FRASE_DE_BAJA = 'Si prefieres que no te escribamos por aquí, responde BAJA.'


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


# «responde BAJA», «respóndenos baja», «contesta «BAJA»»: así se ve que el texto ya dice cómo dejar de recibir. Una
# palabra suelta no basta («trabajamos», «la cama baja», «bajamos el precio» no son una forma de darse de baja).
_YA_DICE_COMO_DARSE_DE_BAJA = re.compile(r'\b(?:respond|respónd|contest|escrib)\w*\s+[«"\']?baja\b', re.IGNORECASE)


def con_frase_de_baja(texto):
    """El primer mensaje siempre dice cómo dejar de recibir (si la vendedora ya lo escribió, no se repite)."""
    texto = (texto or '').strip()
    if _YA_DICE_COMO_DARSE_DE_BAJA.search(texto):
        return texto
    return f'{texto}\n\n{FRASE_DE_BAJA}' if texto else FRASE_DE_BAJA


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
        salud = self.env['dcasa.juan.cliente'].salud()
        estado = (salud.get('canales') or {}).get(CANAL_QR) if salud.get('ok') else None
        if not isinstance(estado, dict) or not estado.get('conectado'):
            return False, self.env._('El WhatsApp de seguimiento no está conectado ahora.')
        return True, ''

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
    def _dcasa_ultimo_primer_contacto(self, partner):
        """El último primer mensaje de seguimiento a este cliente (las facturas no cuentan para «no insistir»)."""
        return self.env['dcasa.primer.contacto'].sudo().search(
            [('partner_id', '=', partner.id), ('motivo', '!=', 'factura')], limit=1)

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
        if motivo != 'factura':
            ultimo = self._dcasa_ultimo_primer_contacto(partner)
            dias = ajustes.qr_dias_sin_repetir
            if ultimo and ultimo.create_date > ahora - timedelta(days=dias):
                return self.env._(
                    'Ya le escribimos por el WhatsApp de seguimiento el %(cuando)s y no ha contestado. Para no '
                    'insistir, no se le vuelve a escribir primero hasta que pasen %(dias)s días.',
                    cuando=H.texto_fecha_hora(ultimo.create_date, ajustes.horario()), dias=dias)
        return ''

    @api.model
    def _dcasa_cuando_sale(self, ajustes=None, ahora=None):
        """Cuándo puede salir el próximo primer mensaje: ``None`` = ahora; si no, la hora (UTC) programada.

        Respeta el horario laboral, el tope del día (lo que no cabe, sale el día siguiente) y los minutos entre uno y
        otro.
        """
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        horario = ajustes.horario()
        recientes = self.env['dcasa.primer.contacto'].sudo().search(
            [('create_date', '>=', ahora - timedelta(days=MAX_DIAS_PARA_PROGRAMAR + 2))])
        momentos = sorted(c.sale_en or c.create_date for c in recientes)
        espacio = timedelta(minutes=ajustes.qr_minutos_entre_primeros)
        candidato = H.siguiente_horario_laboral(ahora, horario) or ahora
        for _dia in range(MAX_DIAS_PARA_PROGRAMAR):
            dia = H.a_local(candidato, horario).date()
            del_dia = [m for m in momentos if H.a_local(m, horario).date() == dia]
            if len(del_dia) < ajustes.qr_primeros_por_dia:
                if del_dia:
                    candidato = max(candidato, del_dia[-1] + espacio)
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
        cuando = None
        if primer_mensaje:
            texto = con_frase_de_baja(texto)
            cuando = self._dcasa_cuando_sale(ajustes)
            self.env['dcasa.primer.contacto'].sudo().create({
                'partner_id': partner.id, 'conversacion_id': conv.id, 'origen_id': origen.id if origen else False,
                'usuario_id': self.env.uid, 'motivo': motivo, 'celular': conv.id_externo, 'texto': texto,
                'sale_en': cuando,
                'base_legal': base_legal or self._dcasa_base_legal(partner, origen, motivo),
            })
        ids_adjuntos = [a.id for a in adjuntos] if adjuntos else None
        if adjuntos:
            adjuntos.sudo().write({'res_model': conv._name, 'res_id': conv.id})
        resultado = self.enviar_respuesta(
            conv.id, texto, ids_adjuntos, programar_para=cuando.isoformat() if cuando else None, tomar_de=tomar_de)
        if origen and origen != conv:
            origen._aviso(self.env._(
                '%(quien)s siguió a este cliente por el WhatsApp de seguimiento (%(cel)s).',
                quien=self.env.user.name, cel=conv.celular or conv.id_externo))
        conv._aviso(self.env._('%(quien)s le escribió primero por el WhatsApp de seguimiento%(cuando)s.',
                               quien=self.env.user.name,
                               cuando=self.env._(' (sale el %s)', H.texto_fecha_hora(cuando, ajustes.horario()))
                               if cuando else ''))
        resultado['conversacion_id'] = conv.id
        resultado['programado_para'] = H.a_iso(cuando) if cuando else None
        return resultado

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
