"""La ruta del cliente: los hitos por los que pasó hasta comprar (o no). Un libro que no se edita ni se borra.

«Llegó por Juan → pasó a una vendedora → se venció la ventana de 24 horas → entró a la Zona → la Zona le escribió →
compró.» De aquí sale, más adelante, la medición (atribución, filtro Juan / vendedoras / Zona, «consiguió el cliente
por su
cuenta» contra «hizo todo el recorrido»). Este módulo escribe los hitos que ocurren en la Zona; la medición lee de aquí.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

from . import reglas as R

CANALES_DE_COMPRA = [('chat', 'Por el chat'), ('tienda', 'En la tienda'), ('web', 'Por el sitio web')]


class ZaRuta(models.Model):
    _name = 'dcasa.za.ruta'
    _description = 'Ruta del cliente (hitos)'
    _order = 'cuando, id'
    _rec_name = 'hito'

    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    caso_id = fields.Many2one('dcasa.za.caso', 'Caso', readonly=True, index='btree_not_null', ondelete='restrict')
    hito = fields.Selection(R.HITOS, required=True, readonly=True, index=True)
    cuando = fields.Datetime('Cuándo pasó', required=True, readonly=True, index=True)
    usuario_id = fields.Many2one('res.users', 'Con quién', readonly=True, ondelete='restrict')
    canal_de_compra = fields.Selection(CANALES_DE_COMPRA, 'Dónde compró', readonly=True)
    orden_id = fields.Many2one('sale.order', 'Venta', readonly=True, ondelete='set null', index='btree_not_null')
    detalle = fields.Char('Detalle', readonly=True)

    _hito_unico_por_caso = models.UniqueIndex(
        "(caso_id, hito) WHERE caso_id IS NOT NULL AND hito <> 'compro'", 'Ese hito ya quedó anotado en este caso.')

    def write(self, vals):
        raise UserError(self.env._('La ruta del cliente no se edita.'))

    def unlink(self):
        raise UserError(self.env._('La ruta del cliente no se borra.'))

    @api.private
    @api.model
    def _anotar(self, partner, hito, cuando=None, caso=None, usuario=None, detalle=None, orden=None,
                canal_de_compra=None):
        """Anota un hito (una sola vez por caso, salvo «compró»). Con sudo: lo que se anota ya pasó los permisos.
        Devuelve el asiento (vacío si ya estaba)."""
        Ruta = self.sudo()
        if caso and hito != 'compro' and Ruta.search_count([('caso_id', '=', caso.id), ('hito', '=', hito)], limit=1):
            return Ruta.browse()
        return Ruta.create({
            'partner_id': partner.id, 'caso_id': caso.id if caso else False, 'hito': hito,
            'cuando': cuando or fields.Datetime.now(), 'usuario_id': usuario.id if usuario else False,
            'detalle': (detalle or '')[:200] or False, 'orden_id': orden.id if orden else False,
            'canal_de_compra': canal_de_compra or False})
