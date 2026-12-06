"""Esfuerzo de cada persona de la Zona: mensajes por día y horas conectada al panel.

Un renglón por persona y por día (hora de Panamá). La pantalla da un latido cada tanto (``za_latido``): el tiempo entre
dos latidos seguidos cuenta como «conectada» solo si no pasó más que ``MAX_SALTO_DE_LATIDO`` (si cerró la pantalla, no).
Lo ve Gerencia y cada persona el suyo; no es un reloj de control: no hay metas del día ni tiempo de respuesta.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H

from . import reglas as R


class ZaSesion(models.Model):
    _name = 'dcasa.za.sesion'
    _description = 'Esfuerzo diario de una persona de la Zona'
    _order = 'dia desc, usuario_id'
    _rec_name = 'dia'

    usuario_id = fields.Many2one('res.users', 'Persona', required=True, readonly=True, index=True, ondelete='cascade')
    dia = fields.Date('Día (hora de Panamá)', required=True, readonly=True, index=True)
    mensajes = fields.Integer('Mensajes enviados', readonly=True, default=0)
    segundos_conectada = fields.Integer('Segundos conectada', readonly=True, default=0)
    horas_conectada = fields.Float('Horas conectada', compute='_compute_horas', digits=(6, 2))
    ultimo_latido = fields.Datetime('Último latido', readonly=True)

    _persona_y_dia = models.Constraint('UNIQUE(usuario_id, dia)', 'Ya hay un renglón de esa persona para ese día.')

    @api.depends('segundos_conectada')
    def _compute_horas(self):
        for sesion in self:
            sesion.horas_conectada = sesion.segundos_conectada / 3600.0

    @api.private
    @api.model
    def _de_hoy(self, usuario):
        """El renglón de hoy (día de Panamá) de ``usuario``; lo crea si no existe (con sudo, a prueba de choques)."""
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        hoy = H.a_local(fields.Datetime.now(), horario).date()
        sesion = self.sudo().search([('usuario_id', '=', usuario.id), ('dia', '=', hoy)], limit=1)
        if sesion:
            return sesion
        self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))', [f'dcasa_za_sesion:{usuario.id}'])
        sesion = self.sudo().search([('usuario_id', '=', usuario.id), ('dia', '=', hoy)], limit=1)
        return sesion or self.sudo().create({'usuario_id': usuario.id, 'dia': hoy})

    @api.private
    @api.model
    def _latido(self, usuario):
        """Un latido de la pantalla de ``usuario``: suma el tiempo desde el anterior si fue reciente."""
        ahora = fields.Datetime.now()
        sesion = self._de_hoy(usuario)
        valores = {'ultimo_latido': ahora}
        anterior = sesion.ultimo_latido
        if anterior and timedelta(0) < ahora - anterior <= timedelta(seconds=R.MAX_SALTO_DE_LATIDO):
            valores['segundos_conectada'] = sesion.segundos_conectada + int((ahora - anterior).total_seconds())
        sesion.write(valores)
        return sesion

    @api.private
    @api.model
    def _mensaje(self, usuario):
        """Un mensaje más enviado hoy por ``usuario`` (con candado de base: dos envíos a la vez no se pisan)."""
        sesion = self._de_hoy(usuario)
        self.env.cr.execute(
            'UPDATE dcasa_za_sesion SET mensajes = COALESCE(mensajes, 0) + 1 WHERE id = %s', [sesion.id])
        sesion.invalidate_recordset(['mensajes'])
        return sesion
