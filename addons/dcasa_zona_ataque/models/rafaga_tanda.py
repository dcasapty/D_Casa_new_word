"""Una tanda de la ráfaga: hasta 20 clientes seguidos, un toque cada uno (docs/ZONA_DE_ATAQUE.md).

Cada persona tiene una sola tanda abierta a la vez. Termina sola al llegar a los 20 enviados, cuando ella la termina,
o al cambiar el día de Panamá (la lista de «ya vistos» no se arrastra de un día a otro). La tanda lleva la cuenta de
los que se enviaron y de los que se saltó, y esos no vuelven a salir en la misma tanda.
"""
from psycopg2.errors import UniqueViolation

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H

from . import rafaga_reglas as RR


class ZaTanda(models.Model):
    _name = 'dcasa.za.tanda'
    _description = 'Tanda de la ráfaga'
    _order = 'id desc'
    _rec_name = 'inicio'

    usuario_id = fields.Many2one('res.users', 'Persona', required=True, readonly=True, index=True, ondelete='cascade')
    dia = fields.Date('Día (hora de Panamá)', required=True, readonly=True, index=True)
    inicio = fields.Datetime('Empezó', required=True, readonly=True, default=fields.Datetime.now)
    fin = fields.Datetime('Terminó', readonly=True)
    enviados = fields.Integer('Enviados', readonly=True, default=0)
    saltados = fields.Integer('Saltados', readonly=True, default=0)
    caso_ids = fields.Many2many('dcasa.za.caso', 'dcasa_za_tanda_caso_rel', 'tanda_id', 'caso_id', 'Ya vistos',
                                readonly=True)
    abierta = fields.Boolean('Abierta', compute='_compute_abierta', store=True, index=True)

    _una_abierta_por_persona = models.UniqueIndex('(usuario_id) WHERE fin IS NULL',
                                                  'Esa persona ya tiene una tanda abierta.')

    @api.depends('fin')
    def _compute_abierta(self):
        for tanda in self:
            tanda.abierta = not tanda.fin

    @api.private
    @api.model
    def _hoy(self):
        return H.a_local(fields.Datetime.now(), self.env['dcasa.juan.ajustes'].obtener().horario()).date()

    @api.private
    @api.model
    def _abierta_de(self, usuario, crear=False):
        """La tanda abierta de ``usuario`` (la de hoy); las de días anteriores se cierran. Con ``crear``, abre una si no
        hay."""
        Tanda = self.sudo()
        hoy = self._hoy()
        tandas = Tanda.search([('usuario_id', '=', usuario.id), ('fin', '=', False)])
        viejas = tandas.filtered(lambda t: t.dia != hoy)
        viejas._cerrar()
        tanda = (tandas - viejas)[:1]
        if not tanda and crear:
            try:
                with self.env.cr.savepoint():
                    tanda = Tanda.create({'usuario_id': usuario.id, 'dia': hoy})
            except UniqueViolation:   # dos pantallas abrieron la tanda a la vez: es la misma
                tanda = Tanda.search([('usuario_id', '=', usuario.id), ('fin', '=', False)], limit=1)
        return tanda

    def _cerrar(self):
        self.sudo().filtered(lambda t: not t.fin).write({'fin': fields.Datetime.now()})

    def _como_dict(self):
        """Lo que ve la pantalla: cuántos van de los 20."""
        tanda = self.sudo()
        enviados = tanda.enviados if tanda else 0
        return {'id': tanda.id or None, 'enviados': enviados, 'saltados': tanda.saltados if tanda else 0,
                'maximo': RR.CLIENTES_POR_TANDA, 'quedan': max(RR.CLIENTES_POR_TANDA - enviados, 0),
                'terminada': bool(tanda and (tanda.fin or enviados >= RR.CLIENTES_POR_TANDA))}
