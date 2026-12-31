"""Los ajustes de la Zona de Ataque: un solo registro, TODO vacío de fábrica (decisión de la dueña, 2026-12-06).

Aquí no hay cifras de negocio de fábrica: ni descuento, ni comisión, ni topes (la única es la vigencia de las
cotizaciones que arma el agente: 15 días, decisión del dueño del 2026-12-12). Vacío (o 0) quiere decir «sin tope» o
«usa lo de Juan» según el campo (la ayuda de cada uno lo dice). El botón rojo (``pausada``) lo pausan Gerencia y la
persona de la Zona y lo reanuda solo Gerencia: con la Zona pausada, nada de la Zona se envía (ni la persona, ni un
agente, ni Juan en modo Zona, ni lo que estaba programado).

También se pausa SOLA cuando WhatsApp bloquea o limita el número (``_vigilar_bloqueo``, cada pocos minutos): es la misma
pausa del botón rojo, con el motivo escrito, y avisa una sola vez a Gerencia y a la persona de la Zona.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.sale_origen import hoy_en_panama
from odoo.exceptions import AccessError, UserError, ValidationError

from . import reglas as R

_logger = logging.getLogger(__name__)

GRUPO_GERENCIA = 'sales_team.group_sale_manager'
GRUPO_SISTEMA = 'base.group_system'
GRUPO_PERSONA = 'dcasa_zona_ataque.group_za_persona'
GRUPO_AGENTE = 'dcasa_zona_ataque.group_za_agente'
MAX_SENALES_EXTRA = 100
# Tope duro (en código) de los días de vigencia de las cotizaciones que arma el agente de la Zona: el mismo máximo que
# ya tiene el de Juan (``dcasa.juan.ajustes.cotizacion_dias_abierta``, de 0 a 60).
MAX_DIAS_VIGENCIA_COTIZACION = 60
# La cifra de fábrica de esos días (decisión del dueño, 2026-12-12: 15; antes vacío = los días de la empresa). Una base
# que ya existía la recibe con la migración 19.0.1.0.4, solo si todavía estaba vacía.
DIAS_VIGENCIA_COTIZACION_DE_FABRICA = 15
# Por qué se pausa sola la Zona cuando el puente dice que WhatsApp bloqueó o limitó el número.
MOTIVO_BLOQUEO = 'WhatsApp bloqueó o limitó el número'
# Lo único que el botón rojo y el vigilante del bloqueo escriben; nadie más (ni un formulario ni RPC).
CAMPOS_DEL_BOTON_ROJO = frozenset({'pausada', 'pausada_por', 'pausada_en', 'pausada_motivo', 'bloqueo_desde',
                                   'bloqueo_detalle'})


def es_gerencia(usuario):
    return usuario.has_group(GRUPO_GERENCIA) or usuario.has_group(GRUPO_SISTEMA)


def es_persona(usuario):
    """Vacío es «no»: una venta puede no tener vendedora y ``has_group`` sobre un usuario vacío falla."""
    return bool(usuario) and usuario.has_group(GRUPO_PERSONA)


def es_agente(usuario):
    return bool(usuario) and usuario.has_group(GRUPO_AGENTE)


class ZaAjustes(models.Model):
    _name = 'dcasa.za.ajustes'
    _description = 'Ajustes de la Zona de Ataque'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char('Nombre', default='Zona de Ataque', readonly=True)

    # --- El botón rojo --------------------------------------------------------------------------------
    pausada = fields.Boolean(
        'Zona pausada (botón rojo)', readonly=True, tracking=True,
        help='Con la Zona pausada nada de la Zona se envía: ni la persona, ni un agente, ni Juan en modo Zona, ni lo '
             'programado. La pausan Gerencia y la persona de la Zona; la reanuda solo Gerencia.')
    pausada_por = fields.Many2one('res.users', 'La pausó', readonly=True, ondelete='set null')
    pausada_en = fields.Datetime('Pausada desde', readonly=True)
    pausada_motivo = fields.Char(
        'Por qué se pausó', readonly=True,
        help='Vacío cuando la pausó una persona con el botón. Si se pausó sola dice por qué (WhatsApp bloqueó o limitó '
             'el número).')
    bloqueo_desde = fields.Datetime(
        'WhatsApp bloqueado desde', readonly=True,
        help='Desde cuándo el puente dice que WhatsApp bloqueó o limitó el número. Mientras esté puesto, la Zona no se '
             'vuelve a pausar sola ni se vuelve a avisar: un bloqueo es un solo aviso. Se borra cuando el puente deja '
             'de decirlo.')
    bloqueo_detalle = fields.Char('Lo que dijo el puente', readonly=True)

    # --- Lo que decide la dueña (todo vacío de fábrica) ------------------------------------------------
    descuento_max_pct = fields.Float(
        'Descuento máximo de la Zona (%)', tracking=True,
        help='Aparte del tope de las vendedoras. Vacío (0) = la Zona no puede ofrecer descuento (Juan en modo Zona '
             'tampoco). Gerencia lo fija.')
    primeros_por_dia = fields.Integer(
        'Personas nuevas por día', tracking=True,
        help='Cuántas personas que nunca le escribieron a ese número se pueden contactar por día desde la Zona. '
             'Vacío (0) = sin tope (la dueña lo aceptó; lo protege el botón rojo y el «un solo intento»).')
    minutos_entre_primeros = fields.Integer(
        'Minutos entre un primer mensaje y otro', tracking=True,
        help='Vacío (0) = sin espera. Gerencia puede activarlo si ve que el número se resiente.')
    primeros_solo_horario = fields.Boolean(
        'Primeros mensajes solo en horario laboral', tracking=True,
        help='Apagado (de fábrica): la persona escribe a cualquier hora (domingos y feriados incluidos) y, si quiere, '
             'programa el mensaje para el horario laboral. Encendido: lo que salga fuera de horario queda programado '
             'para la apertura.')
    rafaga_por_hora = fields.Integer(
        'Clientes por hora (ráfaga y envío masivo)', tracking=True,
        help='Cuántos clientes por hora salen de la ráfaga (hasta 20 seguidos, un toque cada uno) y del envío masivo '
             'que aprueba la persona (lo que no cabe queda programado para la hora siguiente). No se enciende nada de '
             'eso hasta que pongas aquí el número. Vacío (0) = ráfaga y envío masivo apagados.')
    minutos_vuelta_juan = fields.Integer(
        'Minutos para que vuelva Juan', tracking=True,
        help='Solo con «Juan contesta las respuestas a las plantillas» encendido: cuánto calla Juan después de que '
             'la persona o el agente escribe (cada mensaje lo renueva). Vacío (0) = la pausa de los Ajustes de Juan. '
             'Apagado (de fábrica): Juan no vuelve solo, hasta que lo devuelvan al asistente.')
    horas_seguimiento_1 = fields.Float(
        'Primer seguimiento (horas después)', tracking=True,
        help='Cuántas horas después de nuestro último mensaje se puede hacer el primer seguimiento (y lo hace Juan). '
             'Vacío (0) = 48 horas (2 días).')
    horas_seguimiento_2 = fields.Float(
        'Segundo seguimiento (horas después del primero)', tracking=True,
        help='Cuántas horas después del primero se puede hacer el segundo. Vacío (0) = 72 horas (3 días).')
    dias_vigencia_cotizacion = fields.Integer(
        'Días de vigencia de las cotizaciones de la Zona', default=DIAS_VIGENCIA_COTIZACION_DE_FABRICA, tracking=True,
        help='Cuántos días queda válida una cotización NUEVA que arma el agente de la Zona de Ataque con «cotizar» '
             '(«Válida hasta» = hoy, hora de Panamá, más estos días). Viene en 15 (decisión del dueño, 2026-12-12). '
             '0 = los días que traiga la empresa (Ventas › Ajustes › «Validez de la cotización»). Máximo 60. Solo '
             'cuenta para las que '
             'arma «cotizar»: no cambia las de la tienda, las de las vendedoras, las de Juan ni las de la web, y las '
             'que ya existen conservan su fecha.')
    escribir_sin_esperas = fields.Boolean(
        'Escribir sin esperas ni topes de insistencia', default=True, tracking=True,
        help='Encendido (de fábrica, pedido de la dueña): la PERSONA que escribe puede volverle a escribir a alguien '
             'que no ha contestado cuando quiera, las veces que quiera y lo que quiera (texto, foto, enlace, '
             'cotización, pago o factura), sin esperar las 48 o 72 horas, sin el tope de «ya le escribiste 3 veces» '
             'y sin los «días sin volver a escribirle primero» de los Ajustes de Juan. Un agente de IA NO queda libre: '
             'sigue con sus esperas y topes de siempre. Lo protegen el botón rojo, «No contactar» (que gana siempre), '
             'el equipo, el turno y la guardia de salida. Apágalo si ves que el número se resiente: vuelven las '
             'esperas y los topes de antes también para las personas.')
    asistentes_mcp_libres = fields.Boolean(
        'Los asistentes por MCP escriben sin espera y con sus ofertas', default=True, tracking=True,
        help='Encendido (pedido de Abrinay, 2026-12-31): un asistente de IA conectado por el MCP puede volverle a '
             'escribir a quien no ha contestado sin esperar las horas de abajo, y las ofertas que escribe (envío '
             'gratis, descuento, «solo por hoy») salen completas, con un aviso para confirmarlas. También puede '
             'mandar el enlace de pago aunque falten datos: los pone el cliente. No cambia a las vendedoras, a Juan ni '
             'a Sofía. Siguen iguales el tope de mensajes sin respuesta, «No contactar», las 24 horas de Meta, el '
             'botón rojo, el turno y lo demás que quita la guardia de salida (precios sin respaldo, plazos de entrega, '
             'pagos). Apágalo si el número se resiente o si sale una oferta que no era.')
    juan_contesta_plantillas = fields.Boolean(
        'Juan contesta las respuestas a las plantillas', default=False, tracking=True,
        help='Apagado (de fábrica, decisión de la dueña, 2026-12-17): cuando la Zona le manda una plantilla del '
             'WhatsApp oficial, ese chat queda con la persona de la Zona y Juan NO contesta la respuesta del cliente: '
             'el seguimiento es de persona a persona. La persona puede devolvérselo a Juan caso por caso («Devolver al '
             'asistente»). Lo mismo en el chat del QR: cuando una persona o un agente de IA escribe, Juan calla hasta '
             'que lo devuelvan y el chat queda a nombre de la persona de la Zona (2026-12-18). Encendido: como antes, '
             'Juan contesta primero y vuelve solo tras los «Minutos para que vuelva Juan».')
    agente_contesta_por_su_persona = fields.Boolean(
        'El agente de IA de una persona contesta los chats de esa persona', default=False, tracking=True,
        help='Apagado (de fábrica): cuando un cliente espera a una persona de la Zona, o una persona tiene el chat, '
             'un agente de IA ya no escribe ahí. Encendido (pedido del dueño, 2026-12-26): el agente de IA que es '
             'cuenta de ESA misma persona («unir cuentas de la Zona») sí puede contestarle, a nombre de ella; el chat '
             'sigue siendo de la persona y sigue marcado «espera a una persona» hasta que ella lo atienda. No cambia '
             'nada más: sigue sin tocar los chats de otras personas, y siguen la ventana de 24 horas, «No contactar», '
             'la guardia de precios, la pausa de la Zona y la regla de no confirmar pagos.')
    firma_por_usuario = fields.Boolean(
        'Firmar con el nombre del usuario que atiende el caso', default=True, tracking=True,
        help='Encendido (decisión de la dueña, 2026-12-11): cada mensaje de la Zona lo firma el nombre de pila del '
             'usuario de la Zona que atiende el caso (si alguien lo tiene tomado, esa persona o ese agente de IA; si '
             'no, la persona a quien le tocó por turno). Con varios usuarios los casos se reparten parejo y cada uno '
             'va firmado con el suyo. Apagado: firma la «Firma de la Zona» de abajo (o, vacía, la vendedora '
             'original), como antes. Los asistentes de IA (Claude, Grok, Claude Duet, Stacy…) firman solo el chat '
             'interno: si el nombre sale igual a la firma de uno de ellos, no se usa y firma la «Firma de la Zona».')
    firma_de_la_zona = fields.Char(
        'Firma de la Zona (respaldo)', tracking=True,
        help='El nombre con el que firman los mensajes de la Zona («Soy Hillary de D\'CASA») cuando no hay un usuario '
             'de la Zona que firme (o con «Firmar con el nombre del usuario» apagado). Vacío = firma la vendedora '
             'original del cliente.')
    minutos_turno = fields.Integer(
        'Minutos del candado de turno', default=15, tracking=True,
        help='Quien toma un cliente de la Zona lo tiene este tiempo; cada acción suya lo renueva. Un agente que quiere '
             'un caso ajeno recibe «lo atiende X».')
    dias_sin_escribir_vendedora = fields.Integer(
        'Días sin que la vendedora escriba para pasarlo', tracking=True,
        help='Sofía no pasa a la Zona al cliente que una vendedora está atendiendo. Si la vendedora lleva más de estos '
             'días sin escribirle, sí. Vacío (0) = nunca mientras la vendedora lo tenga.')
    dias_atras_maximo = fields.Integer(
        'No pasar a quien escribió hace más de (días)', tracking=True,
        help='Para que Sofía no pase de golpe a todos los clientes viejos. Vacío (0) = sin límite.')
    senales_extra = fields.Text(
        'Más señales de intención de compra', tracking=True,
        help='Una palabra o frase por línea (sin tildes da igual). Se suman a las de siempre: precio o cotización, '
             'entrega o envío, medidas, fotos o stock y una fecha de compra.')
    peso_valor = fields.Float(
        'Peso del valor en el orden de la cola', default=1.0, tracking=True,
        help='El orden de a quién escribirle mezcla lo cotizado (o el carrito) y el interés. 1.0 y 1.0 de fábrica.')
    peso_interes = fields.Float('Peso del interés en el orden de la cola', default=1.0, tracking=True)

    # ------------------------------------------------------------------
    # Singleton
    # ------------------------------------------------------------------

    @api.private
    def sin_esperas(self, usuario=None):
        """¿Quien escribe va libre de la espera de 48/72 horas, del tope de insistencias sin respuesta y de los «días
        sin volver a escribirle primero» del QR? Solo con «escribir sin esperas ni topes de insistencia» encendido Y si
        quien escribe es una PERSONA (decisión del orquestador, 2026-12-11: la dueña pidió libertad para las personas,
        no para un agente de IA que podría entrar en un bucle): un agente de IA sigue con sus esperas y topes. Quien
        escribe es ``usuario`` o, si no se dice, el del entorno; es la misma pregunta que le hace a la guardia de
        salida (``_za_autor_de``: «agente» o «persona»). Nunca toca los frenos duros: el botón rojo, «No contactar», el
        equipo, «volvió por el oficial», el turno, el doble clic, la guardia de salida ni el bloqueo del número."""
        self.ensure_one()
        if not self.escribir_sin_esperas:
            return False
        return self.env['dcasa.conversacion']._za_autor_de(usuario or self.env.user) == 'persona'

    @api.private
    def asistente_libre(self):
        """¿Escribe un asistente de IA por el MCP con «asistentes_mcp_libres» encendido? Solo quita la espera
        de horas, la revisión de las ofertas y deja que el cliente ponga en el enlace de pago los datos que faltan; el
        tope de insistencias y los demás frenos siguen."""
        self.ensure_one()
        usuario = self.env.user
        # Solo quien trabaja la Zona o es de Gerencia: a una vendedora no se le abre aunque su llamada diga «mcp».
        return self.asistentes_mcp_libres and self.env.context.get('brian_canal') == 'mcp' and (
            es_agente(usuario) or es_persona(usuario) or es_gerencia(usuario))

    @api.private
    def horas_del_seguimiento(self, humanos):
        """Las horas mínimas antes del próximo seguimiento: el primero (después de un mensaje de la persona o el agente)
        y el segundo. Un Ajuste vacío (0) usa 48 y 72 horas (2 y 3 días)."""
        self.ensure_one()
        if humanos <= 1:
            return self.horas_seguimiento_1 or R.HORAS_DEL_PRIMER_SEGUIMIENTO
        return self.horas_seguimiento_2 or R.HORAS_DEL_SEGUNDO_SEGUIMIENTO

    @api.model
    def _za_firma_por_omision(self):
        """Al actualizar: la firma de la Zona queda en «Hillary» si nadie la había puesto (pedido de la dueña,
        2026-12-10: los mensajes salían con el nombre de la vendedora original)."""
        ajustes = self.obtener()
        if not (ajustes.firma_de_la_zona or '').strip():
            ajustes.firma_de_la_zona = 'Hillary'

    @api.private
    @api.model
    def obtener(self):
        """El único registro de ajustes (lo crea vacío si no existe). Privado: no se llama por RPC."""
        ajustes = self.sudo().search([], limit=1)
        return ajustes or self.sudo().create({})

    @api.model_create_multi
    def create(self, vals_list):
        if len(vals_list) > 1 or self.sudo().search_count([]):
            raise UserError(self.env._('Solo hay un registro de ajustes de la Zona de Ataque: edita el que ya existe.'))
        return super().create(vals_list)

    def unlink(self):
        raise UserError(self.env._('Los ajustes de la Zona de Ataque no se borran: se editan.'))

    def write(self, vals):
        # El botón rojo solo cambia por sus botones (quién y cuándo lo pausó queda escrito): ni un formulario ni RPC.
        if CAMPOS_DEL_BOTON_ROJO & set(vals) and not self.env.su:
            raise AccessError(self.env._('El botón rojo se usa con sus botones: «Pausar» o «Reanudar».'))
        return super().write(vals)

    @api.model
    def action_abrir(self):
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': self.env._('Ajustes de la Zona de Ataque'),
                'res_model': self._name, 'res_id': self.obtener().id, 'view_mode': 'form', 'target': 'current'}

    # ------------------------------------------------------------------
    # Validaciones
    # ------------------------------------------------------------------

    @api.constrains('descuento_max_pct', 'primeros_por_dia', 'minutos_entre_primeros', 'rafaga_por_hora',
                    'minutos_vuelta_juan', 'horas_seguimiento_1', 'horas_seguimiento_2', 'dias_sin_escribir_vendedora',
                    'dias_atras_maximo')
    def _check_cifras(self):
        for ajustes in self:
            if not 0 <= ajustes.descuento_max_pct <= 100:
                raise ValidationError(self.env._('El descuento máximo de la Zona va de 0 a 100 %.'))
            for campo in ('primeros_por_dia', 'minutos_entre_primeros', 'rafaga_por_hora', 'minutos_vuelta_juan',
                          'dias_sin_escribir_vendedora', 'dias_atras_maximo'):
                if ajustes[campo] < 0:
                    raise ValidationError(self.env._('Ningún ajuste de la Zona puede ser negativo (0 = vacío).'))
            if ajustes.horas_seguimiento_1 < 0 or ajustes.horas_seguimiento_2 < 0:
                raise ValidationError(self.env._(
                    'Las horas de los seguimientos no pueden ser negativas (0 = las de Juan).'))
            if ajustes.minutos_entre_primeros > 240:
                raise ValidationError(self.env._('Los minutos entre un primer mensaje y otro van de 0 a 240.'))

    @api.constrains('dias_vigencia_cotizacion')
    def _check_dias_vigencia_cotizacion(self):
        for ajustes in self:
            if not 0 <= ajustes.dias_vigencia_cotizacion <= MAX_DIAS_VIGENCIA_COTIZACION:
                raise ValidationError(self.env._(
                    'Los días de vigencia de las cotizaciones de la Zona van de 0 a %s (0 = los de la empresa).',
                    MAX_DIAS_VIGENCIA_COTIZACION))

    @api.constrains('minutos_turno')
    def _check_minutos_turno(self):
        for ajustes in self:
            if not 1 <= ajustes.minutos_turno <= 240:
                raise ValidationError(self.env._('Los minutos del candado de turno van de 1 a 240.'))

    @api.constrains('peso_valor', 'peso_interes')
    def _check_pesos(self):
        for ajustes in self:
            if not R.pesos_validos(ajustes.peso_valor, ajustes.peso_interes):
                raise ValidationError(self.env._(
                    'Los pesos del orden de la cola son números de cero para arriba y no pueden ser los dos cero.'))

    @api.constrains('senales_extra')
    def _check_senales(self):
        for ajustes in self:
            lineas = [linea for linea in (ajustes.senales_extra or '').splitlines() if linea.strip()]
            if len(lineas) > MAX_SENALES_EXTRA or any(len(linea) > 80 for linea in lineas):
                raise ValidationError(self.env._(
                    'Hasta %s señales, de no más de 80 letras cada una (una por línea).', MAX_SENALES_EXTRA))

    # ------------------------------------------------------------------
    # Lo que leen los demás
    # ------------------------------------------------------------------

    @api.private
    def descuento_maximo(self):
        """El descuento máximo de la Zona, o ``None`` si no está autorizada a ofrecer descuento (vacío)."""
        self.ensure_one()
        return self.descuento_max_pct if self.descuento_max_pct else None

    @api.private
    def vigencia_de_la_cotizacion(self):
        """La fecha «válida hasta» de una cotización NUEVA que arma el agente de la Zona: hoy (de Panamá) más los días
        de este ajuste. ``None`` si está vacío (0): entonces no se toca y vale lo de siempre (los días de la empresa).
        El máximo se vuelve a poner aquí aunque alguien lo haya saltado con SQL."""
        self.ensure_one()
        dias = self.dias_vigencia_cotizacion
        if not dias or dias < 0:
            return None
        return hoy_en_panama() + timedelta(days=min(dias, MAX_DIAS_VIGENCIA_COTIZACION))

    @api.private
    @api.model
    def esta_pausada(self):
        return bool(self.obtener().pausada)

    @api.private
    @api.model
    def hay_personas(self):
        """¿Hay alguien trabajando la Zona? (al menos un usuario activo con el rol). Sin personas, Sofía no pasa a nadie
        a la Zona: los clientes se quedan con las vendedoras como siempre."""
        return bool(self.env['res.users'].sudo()._za_personas())

    # ------------------------------------------------------------------
    # El botón rojo
    # ------------------------------------------------------------------

    @api.private
    def _pausar(self, usuario, motivo=None, canal='pantalla', aviso=True):
        """Pausa la Zona (con sudo: quien llama ya comprobó el permiso). Devuelve si cambió.

        ``usuario`` vacío: la pausó el sistema (WhatsApp bloqueó el número), con su ``motivo`` escrito. ``aviso=False``:
        quien llama manda su propio aviso (el del bloqueo dice más que «la pausó fulano»)."""
        self.ensure_one()
        if self.pausada:
            return False
        quien = usuario or self.env['res.users']
        self.sudo().write({'pausada': True, 'pausada_por': quien.id or False, 'pausada_en': fields.Datetime.now(),
                           'pausada_motivo': motivo or False})
        self.env['dcasa.za.evento']._anotar(None, 'pausa', canal, motivo or self.env._('Botón rojo.'), quien)
        if aviso:
            self._avisar_a_gerencia(self.env._(
                '🛑 %(quien)s pausó la Zona de Ataque. Nada de la Zona se envía hasta que Gerencia la reanude.',
                quien=quien.name))
        return True

    @api.private
    def _reanudar(self, usuario, canal='pantalla'):
        self.ensure_one()
        if not self.pausada:
            return False
        self.sudo().write({'pausada': False, 'pausada_por': False, 'pausada_en': False, 'pausada_motivo': False})
        self.env['dcasa.za.evento']._anotar(None, 'reanuda', canal, self.env._('Se reanudó la Zona.'), usuario)
        texto = self.env._('▶️ %s reanudó la Zona de Ataque.', usuario.name)
        if self._whatsapp_sigue_bloqueado():
            # Se puede reanudar con el botón de siempre, pero se dice claro que el número sigue bloqueado; y el
            # vigilante no la vuelve a pausar sola por el mismo bloqueo (la persona ya lo sabe).
            texto += '\n' + self.env._(
                '⚠️ Ojo: WhatsApp sigue bloqueando el número. Aunque la Zona esté reanudada, nada sale hasta que el '
                'puente se reconecte (CRM › Conexiones).')
        self._avisar_a_gerencia(texto)
        return True

    @api.private
    def _avisar_a_gerencia(self, texto):
        """Telegram a Gerencia. Es un extra: nunca hace fallar lo que se estaba haciendo."""
        try:
            with self.env.cr.savepoint():
                Enlace = self.env['brian.telegram.enlace'].sudo()
                gerencia = self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
                for enlace in Enlace.search([('activo', '=', True), ('user_id', 'in', gerencia.ids)], limit=10):
                    Enlace._enviar(enlace.chat_id, texto)
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo avisar a Gerencia por Telegram.', exc_info=True)

    # ------------------------------------------------------------------
    # Si WhatsApp bloquea o limita el número: la Zona se pausa sola
    # ------------------------------------------------------------------

    @api.private
    def _estado_del_qr(self):
        """Lo que dice el puente ahora (``dcasa.conversacion._dcasa_qr_estado``) o ``None`` si no se pudo preguntar."""
        try:
            return self.env['dcasa.conversacion']._dcasa_qr_estado()
        except Exception:   # noqa: BLE001 — sin saber, no se decide nada
            _logger.warning('Zona de Ataque: no se pudo preguntar por el estado del puente.', exc_info=True)
            return None

    @api.private
    def _whatsapp_sigue_bloqueado(self):
        """¿WhatsApp sigue bloqueando el número? Se le pregunta al puente (por el Worker). Si se reanuda la Zona con el
        puente todavía bloqueado, el bloqueo queda anotado para que el vigilante no la vuelva a pausar por lo mismo. Si
        no se puede saber, vale lo último que se vio (``bloqueo_desde``)."""
        self.ensure_one()
        estado = self._estado_del_qr()
        if not estado or not estado['consultado']:
            return bool(self.bloqueo_desde)
        if estado['bloqueado'] and not self.bloqueo_desde:
            self.sudo().write({'bloqueo_desde': fields.Datetime.now(), 'bloqueo_detalle': estado['detalle'] or False})
        elif not estado['bloqueado'] and self.bloqueo_desde:
            self.sudo().write({'bloqueo_desde': False, 'bloqueo_detalle': False})
        return estado['bloqueado']

    @api.private
    def _vigilar_bloqueo(self):
        """Mira si WhatsApp bloqueó o limitó el número y, la PRIMERA vez que lo ve, pausa toda la Zona (la misma pausa
        del botón rojo, con el motivo escrito) y avisa a Gerencia y a la persona de la Zona. Devuelve ``'pausada'``,
        ``'avisada'`` (ya estaba en pausa: solo se avisa) o ``None`` (nada que hacer).

        Un bloqueo es UN evento: mientras el puente lo siga diciendo (``bloqueo_desde``) no se vuelve a pausar ni a
        avisar, así que Gerencia puede reanudar con el botón de siempre sin que la Zona se pause otra vez sola (al
        reanudar se le dice que WhatsApp sigue bloqueado). El evento termina cuando el puente deja de decirlo. Si no se
        pudo preguntar (el Worker no contesta) no se pausa ni se da nada por terminado.
        """
        self.ensure_one()
        if not self.env['dcasa.juan.ajustes'].obtener().qr_seguimiento_activo:
            # Apagado: no hay nada que proteger ni se le pregunta a nadie; un bloqueo viejo ya no dice nada (si lo
            # vuelven a encender y WhatsApp sigue bloqueando, es un aviso nuevo).
            if self.bloqueo_desde:
                self.sudo().write({'bloqueo_desde': False, 'bloqueo_detalle': False})
            return None
        estado = self._estado_del_qr()
        if not estado or not estado['consultado']:
            return None
        if not estado['bloqueado']:
            if self.bloqueo_desde:
                self.sudo().write({'bloqueo_desde': False, 'bloqueo_detalle': False})
                self.sudo().message_post(
                    body=self.env._('WhatsApp ya no bloquea el número según el puente. Si la Zona sigue en pausa, '
                                    'Gerencia la reanuda con el botón.'), subtype_xmlid='mail.mt_note')
            return None
        if self.bloqueo_desde:
            return None
        self.sudo().write({'bloqueo_desde': fields.Datetime.now(), 'bloqueo_detalle': estado['detalle'] or False})
        pausada = self._pausar(None, motivo=MOTIVO_BLOQUEO, canal='sistema', aviso=False)
        self.env['dcasa.za.evento']._anotar(
            None, 'bloqueo', 'sistema', self.env._('WhatsApp bloqueó o limitó el número: %s', estado['detalle'] or '—'),
            self.env['res.users'], datos={'puente': estado['detalle'] or None})
        self._avisar_bloqueo(pausada, estado['detalle'])
        return 'pausada' if pausada else 'avisada'

    @api.private
    def _avisar_bloqueo(self, pausada_ahora, detalle):
        """Avisa del bloqueo a Gerencia y a la persona de la Zona, una sola vez: por Telegram a quien tiene el enlace y
        con una actividad en Odoo a quien no (y una nota en la ficha de Ajustes para todos). Es un extra: nunca hace
        fallar al vigilante."""
        lineas = [
            self.env._('🛑 WhatsApp bloqueó o limitó el número de seguimiento.'),
            self.env._('La Zona de Ataque quedó en pausa: nada se envía ni se programa.') if pausada_ahora
            else self.env._('La Zona ya estaba en pausa y sigue así.'),
            self.env._('Hace falta una persona: revisa el número en CRM › Conexiones (el puente no reintenta solo). '
                       'Cuando WhatsApp lo deje entrar otra vez, Gerencia reanuda la Zona con su botón.')]
        if detalle:
            lineas.append(self.env._('Lo que dijo el puente: %s', detalle))
        texto = '\n'.join(lineas)
        try:
            with self.env.cr.savepoint():
                destinatarios = self.env['dcasa.reparto']._gerencia_que_recibe_avisos() \
                    | self.env['res.users']._za_personas()
                con_telegram = self.env['res.users']
                Enlace = self.env['brian.telegram.enlace'].sudo()
                for enlace in Enlace.search([('activo', '=', True), ('user_id', 'in', destinatarios.ids)], limit=30):
                    try:
                        with self.env.cr.savepoint():
                            if Enlace._enviar(enlace.chat_id, texto):
                                con_telegram |= enlace.user_id
                    except Exception:   # noqa: BLE001 — si Telegram falla, le toca la actividad
                        _logger.warning('Zona de Ataque: no se pudo avisar del bloqueo por Telegram.', exc_info=True)
                self.sudo().message_post(body=texto.replace('\n', '<br/>'), subtype_xmlid='mail.mt_note')
                for usuario in destinatarios - con_telegram:
                    self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                        'mail.mail_activity_data_todo', summary=self.env._('WhatsApp bloqueó o limitó el número'),
                        note=texto.replace('\n', '<br/>'), user_id=usuario.id)
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo avisar del bloqueo de WhatsApp.', exc_info=True)

    @api.model
    def _cron_vigilar_bloqueo(self):
        """Cada pocos minutos (ver el cron): si WhatsApp bloqueó el número, pausa la Zona. Nunca falla."""
        try:
            return self.obtener()._vigilar_bloqueo()
        except Exception:   # noqa: BLE001 — un fallo aquí no puede dejar al cron en rojo cada 5 minutos
            _logger.exception('Zona de Ataque: falló la vigilancia del bloqueo de WhatsApp.')
            return None

    def action_pausar(self):
        """Botón rojo del formulario de ajustes: pausa la Zona (Gerencia o la persona)."""
        if not self.env.su and not (es_gerencia(self.env.user) or es_persona(self.env.user)):
            raise AccessError(self.env._('Solo Gerencia y la persona de la Zona pausan la Zona.'))
        self.ensure_one()
        self._pausar(self.env.user)
        return True

    def action_reanudar(self):
        """Reanudar la Zona: solo Gerencia."""
        if not self.env.su and not es_gerencia(self.env.user):
            raise AccessError(self.env._('Solo Gerencia reanuda la Zona de Ataque.'))
        self.ensure_one()
        self._reanudar(self.env.user)
        return True
