"""El correo de verificación de un socio (misión «completar tus datos», dcasa_socios) sigue la política de correos:
antes de prometerle «te mandamos un enlace», se mira si de verdad va a salir (apagado o staging: no sale)."""
from odoo import models

from . import politica


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _dcasa_puede_mandar_verificacion(self, correo):
        ok = super()._dcasa_puede_mandar_verificacion(correo)
        servicio = self.env['dcasa.correo'].sudo()
        if not ok or not servicio._hay_clave():
            return ok   # sin Resend manda Odoo, como siempre (desarrollo y pruebas)
        sale, _motivo = politica.puede_salir(
            'verificacion', servicio._activo_para_clientes(), servicio._entorno(), [correo],
            servicio._correos_internos())
        return sale
