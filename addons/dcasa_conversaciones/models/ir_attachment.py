from odoo import fields, models


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    dcasa_sensible = fields.Boolean(
        'Sensible (Juan)', copy=False,
        help='Comprobante de pago o documento de identidad que mandó un cliente: lo revisa una vendedora y '
             'no se le muestra a la IA.')
    dcasa_clase = fields.Selection(
        [('comprobante', 'Comprobante de pago'), ('identidad', 'Documento de identidad'),
         ('no_comprobante', 'Sensible, pero no es un comprobante')],
        'Qué es', copy=False, readonly=True,
        help='Lo que Juan vio en la foto al llegar, o lo que dijo después una persona (manda la persona). Una cédula '
             'es tan sensible como un comprobante, pero no se manda a Caja.')

    def _dcasa_puede_ser_comprobante(self):
        """Los que todavía pueden ser un comprobante de pago: fuera, las cédulas y lo que una persona dijo que no es."""
        return self.filtered(lambda a: a.dcasa_clase not in ('identidad', 'no_comprobante'))
