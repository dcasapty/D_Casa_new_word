from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models import reglas as R
from ..models.dcasa_canje import ESTADOS_CANJE


class DcasaCobrarPremioWizard(models.TransientModel):
    """Cobra el código de un premio dentro de una venta.

    El importe lo pone el premio, no quien teclea; y solo lo usa quien lo ganó.
    Se marca entregado al confirmar la venta, en la misma transacción.

    Para el mostrador (2026-12-03): la venta ya dice quién es el cliente, así que el asistente enseña los descuentos
    que ESE cliente tiene pedidos para elegirlo con un toque (sin dictar el código), y al escribir un código dice
    enseguida de qué premio es o por qué no sirve, antes de tocar «Aplicar».
    """

    _name = 'dcasa.cobrar.premio.wizard'
    _description = 'Cobrar premio en una venta'

    order_id = fields.Many2one('sale.order', string='Venta', required=True, readonly=True)
    partner_id = fields.Many2one('res.partner', string='Cliente', compute='_compute_partner_id')
    pendiente_id = fields.Many2one(
        'dcasa.canje', string='Premios que este cliente tiene pedidos',
        domain="[('partner_id', '=', partner_id), ('estado', '=', 'solicitado'), ('premio_tipo', '=', 'descuento'), "
               "('origen', '!=', 'web')]",
        help='Los descuentos que el cliente pidió y todavía no usa. Elige uno y el código se llena solo.')
    hay_pendientes = fields.Boolean(compute='_compute_hay_pendientes')
    codigo = fields.Char(string='Código del premio', required=True)
    canje_id = fields.Many2one('dcasa.canje', compute='_compute_canje_id')
    resumen = fields.Char(compute='_compute_resumen')
    problema = fields.Char(compute='_compute_resumen')

    @api.depends('order_id')
    def _compute_partner_id(self):
        for wizard in self:
            wizard.partner_id = wizard.order_id.partner_id.commercial_partner_id

    @api.depends('partner_id')
    def _compute_hay_pendientes(self):
        Canje = self.env['dcasa.canje'].sudo()
        for wizard in self:
            wizard.hay_pendientes = bool(wizard.partner_id) and bool(Canje.search_count([
                ('partner_id', '=', wizard.partner_id.id), ('estado', '=', 'solicitado'),
                ('premio_tipo', '=', 'descuento'), ('origen', '!=', 'web')], limit=1))

    @api.onchange('pendiente_id')
    def _onchange_pendiente_id(self):
        if self.pendiente_id:
            self.codigo = self.pendiente_id.codigo

    @api.depends('codigo')
    def _compute_canje_id(self):
        for wizard in self:
            codigo = R.codigo_normal(wizard.codigo)
            wizard.canje_id = self.env['dcasa.canje'].sudo().search([('codigo', '=', codigo)], limit=1) \
                if codigo else False

    @api.depends('codigo', 'canje_id', 'partner_id')
    def _compute_resumen(self):
        """Lo que la vendedora lee al escribir el código: de qué premio es, o por qué no se puede cobrar aquí."""
        estados = dict(ESTADOS_CANJE)
        for wizard in self:
            canje = wizard.canje_id.sudo()
            wizard.resumen = wizard.problema = False
            if not R.codigo_normal(wizard.codigo):
                continue
            if not canje:
                wizard.problema = self.env._('Ese código no existe. Revísalo con el cliente.')
            elif canje.partner_id != wizard.partner_id:
                # No se dice de quién es: solo que no es de este cliente.
                wizard.problema = self.env._('Ese premio es de otro cliente. Solo lo puede usar quien lo ganó.')
            elif canje.estado != 'solicitado':
                wizard.problema = self.env._('Ese premio ya no está pendiente (%s).',
                                             estados.get(canje.estado, canje.estado).lower())
            elif canje.premio_tipo == 'producto':
                wizard.problema = self.env._('Ese premio es un producto: se entrega desde Socios > Canjes, con el '
                                             'botón «Entregar».')
            else:
                wizard.resumen = self.env._(
                    '%(premio)s: se le descuentan %(valor)s a esta venta.',
                    premio=canje.premio_nombre, valor=R.como_dolares(R.a_centavos(canje.valor)))

    def action_confirmar(self):
        self.ensure_one()
        canje = self.canje_id
        order = self.order_id
        if not canje:
            raise UserError(self.env._('Ese código no existe. Revísalo.'))
        if canje.partner_id != order.partner_id.commercial_partner_id:
            raise UserError(self.env._('El premio %s es de otro cliente. Solo lo puede usar quien lo ganó.',
                                       canje.codigo))
        canje._aplicar_en_venta(order)
        return {'type': 'ir.actions.act_window_close'}
