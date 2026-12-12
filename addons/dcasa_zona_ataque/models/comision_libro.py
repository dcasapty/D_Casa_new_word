"""El libro de la comisión de la Zona: ``dcasa.za.comision.movimiento``. Lo único que dice cuánto se le debe a cada
persona.

Mismas reglas que el libro de vendedores (``dcasa.vend.movimiento``) y el de Socios: el SALDO ES LA SUMA del libro y no
vive en ningún otro lado (no hay columna de saldo); un asiento no se edita ni se borra; una corrección es OTRO asiento
con la cifra contraria y su motivo. Una devolución resta con un asiento contrario. En CENTAVOS (enteros).

* ``comision``: la comisión de una venta que la Zona cerró por el chat.
* ``tienda``: la comisión de la Zona por una venta en tienda de un cliente a quien le escribió antes de pagar (se suma:
  no se le quita a la vendedora; decisión del dueño, 2026-12-12).
* ``reparto``: YA NO SE ASIENTA (era la parte de la Zona al dividir con una vendedora, antes del 2026-12-12); sigue
en la
  lista para que lo ya escrito se lea.
* ``bono``: el bono por meta de la Zona (sin techo ni umbral).
* ``reverso``: el asiento contrario de una devolución o de una venta que se deshizo (con motivo).
* ``ajuste``: lo que Gerencia corrige a mano (con signo y motivo).
* ``pago``: lo que ya se le pagó a la persona (resta lo que se le debe).

«Devengado» es todo menos los pagos; «pendiente» es el saldo (lo devengado menos lo ya pagado).
"""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

TIPOS = [
    ('comision', 'Comisión'), ('tienda', 'Comisión por venta en tienda'),
    ('reparto', 'Parte de la Zona al dividir (ya no)'), ('bono', 'Bono por meta'),
    ('reverso', 'Reverso'), ('ajuste', 'Ajuste'), ('pago', 'Pago'),
]
COMPONENTES = [('comision', 'Comisión'), ('bono', 'Bono')]
# Lo que se anota solo y lo que escribe una persona con motivo.
CON_MOTIVO = ('reverso', 'ajuste', 'pago')


class ZaComisionMovimiento(models.Model):
    _name = 'dcasa.za.comision.movimiento'
    _description = 'Libro de la comisión de la Zona de Ataque'
    _order = 'ocurrido_en desc, id desc'
    _rec_name = 'motivo'

    usuario_id = fields.Many2one('res.users', 'Persona', required=True, readonly=True, index=True, ondelete='restrict')
    ocurrido_en = fields.Datetime('Fecha', required=True, readonly=True, default=fields.Datetime.now, index=True)
    tipo = fields.Selection(TIPOS, required=True, readonly=True, index=True)
    componente = fields.Selection(
        COMPONENTES, readonly=True, index=True,
        help='De qué parte de la venta sale (la comisión o el bono): así una devolución resta de cada parte lo suyo.')
    centavos = fields.Integer('Centavos', required=True, readonly=True)
    monto = fields.Float('Monto', compute='_compute_monto', digits=(12, 2))
    atribucion_id = fields.Many2one('dcasa.za.atribucion', 'Venta atribuida', readonly=True, index='btree_not_null',
                                    ondelete='restrict')
    caso_id = fields.Many2one('dcasa.za.caso', 'Caso', readonly=True, index='btree_not_null', ondelete='set null')
    de_id = fields.Many2one('dcasa.za.comision.movimiento', 'Corrige a', readonly=True, ondelete='restrict',
                            help='En un reverso: el asiento que corrige (total o en parte).')
    version_id = fields.Many2one('dcasa.za.comision.reglas', 'Cifras con que se calculó', readonly=True,
                                 ondelete='restrict')
    motivo = fields.Char('Motivo', readonly=True)
    autor = fields.Char('Quién lo anotó', required=True, readonly=True,
                        help="El usuario que lo anotó, o 'sistema' para lo automático.")

    _centavos_no_cero = models.Constraint('CHECK(centavos <> 0)', 'Un asiento de cero no dice nada: no se anota.')

    @api.depends('centavos')
    def _compute_monto(self):
        for asiento in self:
            asiento.monto = asiento.centavos / 100.0

    @api.constrains('tipo', 'motivo', 'centavos')
    def _check_asiento(self):
        for asiento in self:
            if asiento.tipo in CON_MOTIVO and not (asiento.motivo or '').strip():
                raise ValidationError(self.env._('Un reverso, un ajuste o un pago lleva motivo.'))
            if asiento.tipo == 'pago' and asiento.centavos > 0:
                raise ValidationError(self.env._('Un pago resta lo que se le debe a la persona.'))
            if asiento.tipo in ('comision', 'tienda', 'reparto', 'bono') and asiento.centavos < 0:
                raise ValidationError(self.env._('Una comisión suma; lo que resta es un reverso.'))

    def write(self, vals):
        raise UserError(self.env._(
            'El libro de la comisión no se edita: una corrección es un asiento contrario con motivo.'))

    def unlink(self):
        raise UserError(self.env._(
            'El libro de la comisión no se borra: una corrección es un asiento contrario con motivo.'))

    @api.private
    @api.model
    def _asentar(self, usuario, tipo, centavos, autor='sistema', **extra):
        """Escribe un asiento (único camino de entrada al libro; con sudo: quien llama ya comprobó el permiso)."""
        return self.sudo().create({'usuario_id': usuario.id, 'tipo': tipo, 'centavos': int(centavos),
                                   'autor': autor, **extra})

    @api.private
    @api.model
    def _saldos(self, usuarios=None, desde=None, hasta=None):
        """``{usuario_id: {devengado, pagado, pendiente}}`` en CENTAVOS, sumando el libro. ``desde``/``hasta``
        (momentos) acotan lo DEVENGADO y lo PAGADO a ese periodo; ``pendiente`` es siempre el saldo de todo el
        libro."""
        dominio = [('usuario_id', 'in', usuarios.ids)] if usuarios is not None else []
        salida = {}
        for usuario, _tipo, suma in self.sudo()._read_group(dominio, ['usuario_id', 'tipo'], ['centavos:sum']):
            fila = salida.setdefault(usuario.id, {'devengado': 0, 'pagado': 0, 'pendiente': 0})
            fila['pendiente'] += suma
        periodo = list(dominio)
        if desde:
            periodo.append(('ocurrido_en', '>=', desde))
        if hasta:
            periodo.append(('ocurrido_en', '<', hasta))
        for usuario, tipo, suma in self.sudo()._read_group(periodo, ['usuario_id', 'tipo'], ['centavos:sum']):
            fila = salida.setdefault(usuario.id, {'devengado': 0, 'pagado': 0, 'pendiente': 0})
            if tipo == 'pago':
                fila['pagado'] += -suma
            else:
                fila['devengado'] += suma
        if usuarios is not None:
            for usuario in usuarios:
                salida.setdefault(usuario.id, {'devengado': 0, 'pagado': 0, 'pendiente': 0})
        return salida
