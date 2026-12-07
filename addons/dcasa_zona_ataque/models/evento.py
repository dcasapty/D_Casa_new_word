"""El libro de la Zona de Ataque: cada cosa que pasa con un cliente de la cola. No se edita ni se borra.

Es la auditoría que ve Gerencia y el embudo de lo que sigue: ingreso, descarte, primer mensaje, respuesta, traspaso,
tomar, devolver, resultado y venta. Dice quién (el usuario), por qué canal (MCP, pantalla, Sofía, Juan o el sistema) y,
si lo hizo un agente, la acción de Brian ligada. Como ``dcasa.movimiento`` y ``dcasa.vend.movimiento``: un error se
corrige con otro asiento, nunca borrando el anterior.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

from . import reglas as R

# La acción de Brian (MCP) que hace lo que se anota viaja en el contexto como un registro, no como un número: por RPC no
# se
# puede fabricar (el JSON no trae registros) y así nadie le pone a un asiento la acción de otro.
CLAVE_ACCION_DE_BRIAN = 'dcasa_za_accion_de_brian'


class ZaEvento(models.Model):
    _name = 'dcasa.za.evento'
    _description = 'Libro de la Zona de Ataque'
    _order = 'id desc'
    _rec_name = 'tipo'

    caso_id = fields.Many2one('dcasa.za.caso', 'Caso', readonly=True, index='btree_not_null', ondelete='restrict')
    partner_id = fields.Many2one('res.partner', 'Cliente', readonly=True, index='btree_not_null', ondelete='restrict')
    tipo = fields.Selection(R.EVENTOS, required=True, readonly=True, index=True)
    canal = fields.Selection(R.CANALES_DE_EVENTO, 'Por dónde', required=True, readonly=True)
    usuario_id = fields.Many2one('res.users', 'Quién', readonly=True, ondelete='restrict')
    detalle = fields.Char('Qué pasó', readonly=True)
    datos = fields.Json('Datos', readonly=True)
    brian_accion_id = fields.Many2one(
        'brian.accion', 'Acción de Brian', readonly=True, ondelete='set null', index='btree_not_null',
        help='La acción de Brian (MCP) que lo hizo, si lo hizo un agente.')
    cuando = fields.Datetime('Cuándo', required=True, readonly=True, default=fields.Datetime.now, index=True)

    def write(self, vals):
        raise UserError(self.env._('El libro de la Zona de Ataque no se edita: se corrige con otro asiento.'))

    def unlink(self):
        raise UserError(self.env._('El libro de la Zona de Ataque no se borra.'))

    @api.private
    @api.model
    def _anotar(self, caso, tipo, canal, detalle=None, usuario=None, datos=None, brian_accion=None, cliente=None):
        """Escribe un asiento (con sudo: lo que se anota ya pasó los permisos). ``usuario``: quién lo hizo (vacío =
        el usuario de esta petición). Devuelve el asiento."""
        usuario = usuario if usuario is not None else self.env.user
        if brian_accion is None:
            de_brian = self.env.context.get(CLAVE_ACCION_DE_BRIAN)
            brian_accion = de_brian if isinstance(de_brian, models.BaseModel) and de_brian._name == 'brian.accion' \
                else None
        return self.sudo().create({
            'caso_id': caso.id if caso else False,
            'partner_id': (cliente or (caso.partner_id if caso else self.env['res.partner'])).id or False,
            'tipo': tipo, 'canal': canal, 'usuario_id': usuario.id if usuario else False,
            'detalle': (detalle or '')[:300] or False, 'datos': datos or False,
            'brian_accion_id': brian_accion.id if brian_accion else False})
