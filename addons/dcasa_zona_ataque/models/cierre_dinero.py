"""Lo que nadie escribe a mano: el estado de pago de una factura y las marcas de la Zona en una venta.

La revisión de dinero (2026-12-07) mostró que quien puede escribir en su PROPIA factura (la regla «Personal
Invoices» de Odoo) podía dejar ``payment_state = 'paid'`` sin ningún pago, y con eso conseguir el cierre, la
atribución y la comisión; y que quien arma una venta podía ponerle a mano ``dcasa_za_caso_id`` (atribuírsela a un
caso ajeno) o ``dcasa_za_cerrada_en``. Ahora:

* ``account.move``: el estado de pago y el saldo (``payment_state``, ``amount_residual``,
  ``amount_residual_signed``) y el pago del que viene un asiento (``origin_payment_id``) solo los escribe el servidor
  (``sudo``): es lo que hace Odoo al conciliar un pago. Quien escribe por la pantalla o por RPC no puede, tenga el
  permiso que tenga.
* ``sale.order``: ``dcasa_za_caso_id``, ``dcasa_za_cerrada_en`` y ``dcasa_za_pago_visto_en`` solo las escribe el
  servidor. Lo que llegue de afuera al crear se descarta; al escribir, se rechaza.

Y aunque alguien lograra escribir el estado por otro camino, la Zona no se fía de él: cierra solo con un pago REAL
(``dcasa.za.caso._za_factura_con_pago_real``).
"""
from odoo import api, models
from odoo.exceptions import AccessError, UserError

CAMPOS_DE_PAGO = frozenset({'payment_state', 'amount_residual', 'amount_residual_signed'})
CAMPOS_DE_PAGO_AL_ESCRIBIR = CAMPOS_DE_PAGO | {'origin_payment_id'}
CAMPOS_DE_LA_VENTA_DE_LA_ZONA = ('dcasa_za_caso_id', 'dcasa_za_cerrada_en', 'dcasa_za_pago_visto_en')


class AccountMovePagoDelServidor(models.Model):
    _inherit = 'account.move'

    def write(self, vals):
        # «Bloquear pago» de Odoo (``action_toggle_block_payment``) escribe ``blocked``/``not_paid``: no da ningún pago.
        solo_bloqueo = set(vals) == {'payment_state'} and vals['payment_state'] in ('blocked', 'not_paid')
        if not self.env.su and not solo_bloqueo and CAMPOS_DE_PAGO_AL_ESCRIBIR & set(vals):
            # Quien manda SOLO el estado de pago (o el pago de origen) lo está escribiendo a mano: se rechaza. Si
            # viene junto con otros cambios es el formulario de factura, que lleva ``payment_state`` con
            # ``force_save`` y lo reenvía al volver a guardar un borrador: se descarta, igual que al crear, y lo
            # demás se guarda (2026-12-23: no se podía guardar dos veces una factura de proveedor).
            if 'origin_payment_id' in vals or not set(vals) - CAMPOS_DE_PAGO:
                raise AccessError(self.env._(
                    'El estado de pago de una factura no se escribe a mano: lo calcula el sistema cuando Caja '
                    'registra el pago.'))
            vals = {campo: valor for campo, valor in vals.items() if campo not in CAMPOS_DE_PAGO}
        return super().write(vals)

    def _compute_amount(self):
        # Odoo llama a este cálculo también «a mano» desde ``_inverse_tax_totals`` (al guardar una factura cuyo
        # formulario manda ``tax_totals``). Fuera de un recálculo los campos no están protegidos, así que cada
        # ``move.amount_residual = …`` se vuelve un ``write`` de la persona y la regla de arriba lo rechazaba: no se
        # podía guardar una factura de proveedor hecha a mano (2026-12-23). El cálculo es del servidor.
        # sudo-contable-ok: solo recalcula totales, saldo y estado de pago desde los apuntes; no recibe valores.
        return super(AccountMovePagoDelServidor, self.sudo())._compute_amount()

    @api.model_create_multi
    def create(self, vals_list):
        # Al crear se descartan (no se rechazan): el formulario de factura manda ``payment_state = 'not_paid'`` al
        # guardar, y una factura nueva no tiene pagos: el sistema calcula el estado y el saldo.
        if not self.env.su:
            vals_list = [{k: v for k, v in vals.items() if k not in CAMPOS_DE_PAGO} for vals in vals_list]
        return super().create(vals_list)


class SaleOrderMarcasDeLaZona(models.Model):
    _inherit = 'sale.order'

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        if not self.env.su:
            for campo in CAMPOS_DE_LA_VENTA_DE_LA_ZONA:
                valores.pop(campo, None)
        return valores

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [{k: v for k, v in vals.items() if k not in CAMPOS_DE_LA_VENTA_DE_LA_ZONA}
                         for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and any(campo in vals for campo in CAMPOS_DE_LA_VENTA_DE_LA_ZONA):
            raise UserError(self.env._(
                'A qué caso de la Zona de Ataque pertenece una venta y cuándo se devolvió al panel de ventas lo pone '
                'el sistema: no se cambia a mano.'))
        return super().write(vals)
