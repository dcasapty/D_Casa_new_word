"""El WhatsApp interno (docs/WHATSAPP_INTERNO.md, decisión de la dueña del 2026-12-22).

Los clientes se quedan en el WhatsApp oficial y el número del QR pasa a ser INTERNO: solo para escribirles a los
trabajadores. Aquí vive el **directorio**: qué usuario tiene qué número y qué avisos recibe. El número es la identidad
de la persona (con él valida pagos), por eso:

* solo lo ven y lo cambian Gerencia y los administradores, nunca un agente de IA, y cada cambio queda en su historial;
* se compara COMPLETO y ya normalizado (``claves.llave_telefono``), nunca por los últimos dígitos, y solo si lo que
  mandó el puente es un teléfono de verdad: un identificador «…@lid», un grupo o cualquier otra cosa no es de nadie;
* un número es de una sola persona y una persona tiene un solo número.

Todo está APAGADO de fábrica («WhatsApp interno» en Ajustes de Juan). Apagado, un mensaje de cualquier número sigue el
camino de siempre.
"""
import re

from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models.claves import llave_telefono
from odoo.exceptions import AccessError, ValidationError

from .seguimiento_qr import celular_e164

GRUPOS_DEL_DIRECTORIO = 'dcasa_base.group_gerencia,base.group_system'
# Lo que manda el puente de una persona con teléfono: E.164 sin «+» (nunca un número local de 8 dígitos ni un «@lid»).
_E164 = re.compile(r'[1-9]\d{8,14}')
CLAVE_PERSONA = 'dcasa_wa_interno'
# Una respuesta automática del teléfono de alguien contestaría a nuestra ayuda y nosotros a ella, sin fin.
MAX_AYUDAS_POR_HORA = 10


def exigir_gerencia_persona(env):
    """Gerencia o un administrador, y una PERSONA: con el directorio se decide quién valida pagos."""
    if env.su:
        return
    if env.user._brian_es_agente() or not env.user._dcasa_es_gerencia():
        raise AccessError(env._('El WhatsApp interno lo cambian solo Gerencia y los administradores.'))


class WaInterno(models.Model):
    _name = 'dcasa.wa.interno'
    _description = 'Número interno de un trabajador (WhatsApp interno)'
    _inherit = ['mail.thread']
    _order = 'orden, id'
    _rec_name = 'usuario_id'

    usuario_id = fields.Many2one(
        'res.users', 'Trabajador', required=True, index=True, ondelete='restrict', tracking=True,
        domain="[('share', '=', False)]")
    celular = fields.Char(
        'Su WhatsApp', required=True, tracking=True,
        help='El número desde el que esa persona contesta. De Panamá, 8 números; de otro país, con su código. Quien '
             'tenga ese teléfono puede contestar los avisos: revísalo dos veces.')
    llave = fields.Char(compute='_compute_llave', store=True, index=True)
    active = fields.Boolean('Activo', default=True, tracking=True)
    valida_pagos = fields.Boolean(
        'Valida pagos', tracking=True,
        help='Recibe los comprobantes por validar y contesta 1 (entró) o 2 (no entró). Además tiene que poder cobrar '
             '(Caja, Gerencia, contabilidad o administrador): si pierde ese permiso, deja de recibirlos.')
    orden = fields.Integer(
        'Orden', default=10, tracking=True,
        help='A quién se le pregunta primero (el número más bajo). El siguiente es el suplente: le llega si el primero '
             'no contesta.')

    _una_por_persona = models.UniqueIndex(
        '(usuario_id) WHERE active IS TRUE', 'Esa persona ya está en el WhatsApp interno.')
    _un_numero_una_persona = models.UniqueIndex(
        '(llave) WHERE active IS TRUE', 'Ese número ya es de otra persona en el WhatsApp interno.')

    @api.depends('celular')
    def _compute_llave(self):
        for registro in self:
            registro.llave = llave_telefono(celular_e164(registro.celular)) or False

    @api.constrains('celular', 'usuario_id')
    def _check_datos(self):
        for registro in self:
            if not registro.llave:
                raise ValidationError(self.env._(
                    'Escribe un WhatsApp válido: 8 números si es de Panamá, o con el código de su país.'))
            if registro.usuario_id.share or registro.usuario_id._brian_es_agente():
                raise ValidationError(self.env._('El WhatsApp interno es solo para personas del equipo.'))

    @api.model_create_multi
    def create(self, vals_list):
        exigir_gerencia_persona(self.env)
        return super().create(vals_list)

    def write(self, vals):
        exigir_gerencia_persona(self.env)
        return super().write(vals)

    def unlink(self):
        exigir_gerencia_persona(self.env)
        return super().unlink()

    # ------------------------------------------------------------------
    # ¿De quién es este número?
    # ------------------------------------------------------------------

    @api.model
    def _encendido(self):
        return bool(self.env['dcasa.juan.ajustes'].obtener().qr_interno_activo)

    @api.model
    def _de_numero(self, id_externo):
        """La fila del directorio a la que pertenece EXACTAMENTE ese número (como lo manda el puente), o vacía. Solo de
        un usuario activo del equipo."""
        vacio = self.sudo().browse()
        if not isinstance(id_externo, str) or not _E164.fullmatch(id_externo):
            return vacio
        llave = llave_telefono(id_externo)
        if not llave:
            return vacio
        return self.sudo().search([('llave', '=', llave)], limit=1).filtered(lambda f: f._vigente())

    def _vigente(self):
        self.ensure_one()
        usuario = self.usuario_id
        return bool(self.active and usuario.active and not usuario.share and not usuario._brian_es_agente())

    @api.model
    def _de_usuario(self, usuario):
        return self.sudo().search([('usuario_id', '=', usuario.id)], limit=1).filtered(lambda f: f._vigente())

    def _numero_e164(self):
        self.ensure_one()
        return celular_e164(self.celular)

    @api.model
    def _numeros(self):
        """Los números vigentes, como los compara Juan (E.164 sin «+»)."""
        return sorted(fila._numero_e164() for fila in self.sudo().search([]).filtered(lambda f: f._vigente()))

    # ------------------------------------------------------------------
    # Lo que escribe un trabajador
    # ------------------------------------------------------------------

    @api.model
    def _recibir(self, datos):
        """Un mensaje que llegó por el QR. ``{'interno': False}`` = no es de un trabajador (o está apagado): sigue el
        camino de siempre. Si es de uno, se atiende aquí y NUNCA llega a Juan ni abre un chat, un lead o un caso.

        ``datos``: ``id_externo, id_mensaje, texto, tipo, propio, reenviado, ts``. Repetido (el puente reintenta), no
        hace nada: el id del mensaje es único y se anota en la misma transacción que lo que provoca."""
        if not self._encendido():
            return {'interno': False}
        fila = self._de_numero(datos['id_externo'])
        if not fila:
            return {'interno': False}
        if datos.get('propio'):
            return {'interno': True, 'accion': 'propio'}   # lo escribió el teléfono del QR, no el trabajador
        # Lo de una misma persona, de a uno.
        self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))',
                            [f'{CLAVE_PERSONA}:{fila.usuario_id.id}'])
        mensaje = self.env['dcasa.wa.interno.mensaje'].sudo()._anotar_entrante(fila, datos)
        if not mensaje:
            return {'interno': True, 'accion': 'duplicado'}
        return {'interno': True, 'accion': fila._atender(mensaje, datos)}

    def _atender(self, mensaje, datos):
        """Qué se hace con lo que escribió. Punto de extensión: la Zona atiende aquí los pagos por validar."""
        self.ensure_one()
        self._ayudar(self.env._(
            'Hola. Este WhatsApp es para avisos internos de D\'CASA. Ahora no tienes nada por contestar.'))
        return 'ayuda'

    def _responder(self, texto):
        self.ensure_one()
        return self.env['dcasa.wa.interno.mensaje']._poner(self.usuario_id, texto, clase='respuesta')

    def _ayudar(self, texto):
        """Una respuesta que no cambia nada. Con tope por hora (dos teléfonos contestándose solos no paran nunca)."""
        self.ensure_one()
        desde = fields.Datetime.subtract(fields.Datetime.now(), hours=1)
        Mensaje = self.env['dcasa.wa.interno.mensaje'].sudo()
        if Mensaje.search_count([('usuario_id', '=', self.usuario_id.id), ('clase', '=', 'ayuda'),
                                 ('creado_en', '>', desde)]) >= MAX_AYUDAS_POR_HORA:
            return Mensaje
        return Mensaje._poner(self.usuario_id, texto, clase='ayuda')
