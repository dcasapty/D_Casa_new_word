"""Los ajustes de la Zona de Ataque: un solo registro, TODO vacío de fábrica (decisión de la dueña, 2026-12-06).

Aquí no hay cifras de negocio de fábrica: ni descuento, ni comisión, ni topes. Vacío (o 0) quiere decir «sin tope» o
«usa lo de Juan» según el campo (la ayuda de cada uno lo dice). El botón rojo (``pausada``) lo pausan Gerencia y la
persona de la Zona y lo reanuda solo Gerencia: con la Zona pausada, nada de la Zona se envía (ni la persona, ni un
agente, ni Juan en modo Zona, ni lo que estaba programado).
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from . import reglas as R

_logger = logging.getLogger(__name__)

GRUPO_GERENCIA = 'sales_team.group_sale_manager'
GRUPO_SISTEMA = 'base.group_system'
GRUPO_PERSONA = 'dcasa_zona_ataque.group_za_persona'
GRUPO_AGENTE = 'dcasa_zona_ataque.group_za_agente'
MAX_SENALES_EXTRA = 100


def es_gerencia(usuario):
    return usuario.has_group(GRUPO_GERENCIA) or usuario.has_group(GRUPO_SISTEMA)


def es_persona(usuario):
    return usuario.has_group(GRUPO_PERSONA)


def es_agente(usuario):
    return usuario.has_group(GRUPO_AGENTE)


class ZaAjustes(models.Model):
    _name = 'dcasa.za.ajustes'
    _description = 'Ajustes de la Zona de Ataque'
    _inherit = ['mail.thread']

    name = fields.Char('Nombre', default='Zona de Ataque', readonly=True)

    # --- El botón rojo --------------------------------------------------------------------------------
    pausada = fields.Boolean(
        'Zona pausada (botón rojo)', readonly=True, tracking=True,
        help='Con la Zona pausada nada de la Zona se envía: ni la persona, ni un agente, ni Juan en modo Zona, ni lo '
             'programado. La pausan Gerencia y la persona de la Zona; la reanuda solo Gerencia.')
    pausada_por = fields.Many2one('res.users', 'La pausó', readonly=True, ondelete='set null')
    pausada_en = fields.Datetime('Pausada desde', readonly=True)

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
        help='Cuánto calla Juan después de que la persona escribe (cada mensaje lo renueva). Vacío (0) = la pausa de '
             'los Ajustes de Juan.')
    horas_seguimiento_1 = fields.Float(
        'Primer seguimiento (horas después)', tracking=True,
        help='Cuántas horas después de nuestro último mensaje se puede hacer el primer seguimiento (y lo hace Juan). '
             'Vacío (0) = 48 horas (2 días).')
    horas_seguimiento_2 = fields.Float(
        'Segundo seguimiento (horas después del primero)', tracking=True,
        help='Cuántas horas después del primero se puede hacer el segundo. Vacío (0) = 72 horas (3 días).')
    firma_de_la_zona = fields.Char(
        'Firma de la Zona', tracking=True,
        help='El nombre con el que firman los mensajes de la Zona («Soy Hillary de D\'CASA»), sin importar quién '
             'era la vendedora del cliente. Vacío = firma la vendedora original del cliente.')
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
        if {'pausada', 'pausada_por', 'pausada_en'} & set(vals) and not self.env.su:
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
    def _pausar(self, usuario, motivo=None, canal='pantalla'):
        """Pausa la Zona (con sudo: quien llama ya comprobó el permiso). Devuelve si cambió."""
        self.ensure_one()
        if self.pausada:
            return False
        self.sudo().write({'pausada': True, 'pausada_por': usuario.id, 'pausada_en': fields.Datetime.now()})
        self.env['dcasa.za.evento']._anotar(None, 'pausa', canal, motivo or self.env._('Botón rojo.'), usuario)
        self._avisar_a_gerencia(self.env._(
            '🛑 %(quien)s pausó la Zona de Ataque. Nada de la Zona se envía hasta que Gerencia la reanude.',
            quien=usuario.name))
        return True

    @api.private
    def _reanudar(self, usuario, canal='pantalla'):
        self.ensure_one()
        if not self.pausada:
            return False
        self.sudo().write({'pausada': False, 'pausada_por': False, 'pausada_en': False})
        self.env['dcasa.za.evento']._anotar(None, 'reanuda', canal, self.env._('Se reanudó la Zona.'), usuario)
        self._avisar_a_gerencia(self.env._('▶️ %s reanudó la Zona de Ataque.', usuario.name))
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
