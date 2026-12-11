"""El contacto con que se le paga a cada chofer.

El chofer de la pantalla ``/choferes`` (``dcasa.chofer``) no es un contacto de Odoo (solo tiene celular y PIN), y la
factura del proveedor y el pago de «Pagar al chofer» van a un contacto (``res.partner``). Para poder proponer el chofer
sin adivinar por nombre o por celular, Gerencia liga cada chofer con su contacto, una vez, en su ficha. Sin contacto
ligado no se propone nada.
"""
from odoo import fields, models


class DcasaChoferCuentas(models.Model):
    _inherit = 'dcasa.chofer'

    contacto_pago_id = fields.Many2one(
        'res.partner', 'Contacto para pagarle', ondelete='restrict', tracking=True, copy=False,
        help='El contacto (proveedor) a quien se le hace la factura y el pago de lo que se le debe por sus envíos. Con '
             'él, «Pagar al chofer» propone a este chofer cuando entregó el pedido. Sin contacto no se propone nada.')
