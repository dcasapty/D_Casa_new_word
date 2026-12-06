"""El comprobante, para la pantalla de trabajo: en qué mensaje del chat llegó.

``dcasa.za.comprobante._como_dict`` no trae la imagen ni el texto del cliente (a propósito). La pantalla de la Zona
necesita saber de QUÉ mensaje es cada comprobante para poner su estado («Por validar», «Validado», «Rechazado») justo
debajo de la foto que mandó el cliente: solo se agrega el id del mensaje, nada sensible.
"""
from odoo import models


class ZaComprobantePantalla(models.Model):
    _inherit = 'dcasa.za.comprobante'

    def _como_dict(self):
        datos = super()._como_dict()
        datos['mensaje_id'] = self.sudo().mensaje_id.id or None
        return datos
