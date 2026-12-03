"""El enlace para verificar el correo de un socio (misión «completar tus datos») sigue la política de correos, y la web
no promete «te mandamos un enlace» cuando ese correo no va a salir (interruptor apagado o staging).
Auditoría 2026-12-03."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

CORREO = 'odoo.addons.dcasa_correo.models.correo.DcasaCorreo'


@tagged('post_install', '-at_install')
class TestVerificacionDelSocio(TransactionCase):

    def politica(self, clave=True, activo=True, entorno='produccion'):
        return (patch(f'{CORREO}._hay_clave', return_value=clave),
                patch(f'{CORREO}._activo_para_clientes', return_value=activo),
                patch(f'{CORREO}._entorno', return_value=entorno),
                patch(f'{CORREO}._correos_internos', return_value=[]))

    def puede(self, **politica):
        p1, p2, p3, p4 = self.politica(**politica)
        with p1, p2, p3, p4:
            return self.env['res.partner']._dcasa_puede_mandar_verificacion('socia@example.com')

    def test_sale_solo_si_la_politica_lo_deja(self):
        self.assertTrue(self.puede())
        self.assertFalse(self.puede(activo=False), 'Correos a clientes apagados')
        self.assertFalse(self.puede(entorno='staging'), 'Staging no le escribe a clientes')
        self.assertTrue(self.puede(clave=False), 'Sin Resend manda Odoo, como siempre')

    def test_con_el_interruptor_apagado_no_promete_ni_crea_el_correo(self):
        socia = self.env['res.partner'].create({'name': 'Socia Verificacion', 'email': 'socia.verifica@example.com'})
        antes = self.env['mail.mail'].sudo().search_count([])
        p1, p2, p3, p4 = self.politica(activo=False)
        with p1, p2, p3, p4, self.assertRaisesRegex(UserError, 'no podemos mandarte'):
            socia._dcasa_enviar_verificacion_correo('https://dcasapty.com')
        self.assertEqual(self.env['mail.mail'].sudo().search_count([]), antes)
