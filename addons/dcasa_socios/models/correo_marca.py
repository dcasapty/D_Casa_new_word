"""Los correos que Socios le manda a un socio (verificar su correo, elegir un PIN nuevo), todos con la marca D'CASA.

Se ven igual que los de dcasa_correo (``layout_correo``: logo arriba, titular en azul, pocas líneas, UN botón azul con
letra blanca, «¿Dudas? Escríbenos por WhatsApp» y un pie corto), pero el marco se dibuja aquí
(``views/correo_templates.xml``, ``correo_marco``): dcasa_correo depende de dcasa_socios, no al revés.

Cada correo sale marcado con su clase en la cabecera ``X-Dcasa-Correo`` (la lee la política de dcasa_correo: mismo
interruptor que las facturas, nunca en staging) y se borra de la cola al enviarse, porque lleva un enlace secreto.

Todos los métodos son privados: nada de esto se llama por RPC.
"""
from email.utils import formataddr

from markupsafe import Markup

from odoo import api, models
from odoo.addons.dcasa_base import whatsapp
from odoo.exceptions import UserError
from odoo.tools import email_normalize

from . import reglas as R

# La marca que lee la política de correos (dcasa_correo/models/politica.py).
CABECERA_CORREO = 'X-Dcasa-Correo'
TEXTO_WHATSAPP = "Hola D'CASA, te escribo por el correo que me mandaron."


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.model
    def _dcasa_base_publica(self):
        """La dirección pública del sitio para los enlaces de un correo o de un WhatsApp: el dominio del sitio web o
        ``web.base.url`` (en producción, la canónica que fija el arranque). NUNCA la cabecera ``Host`` de quien pide la
        página: con ella, cualquiera podría hacer que el enlace de «Olvidé mi PIN» de otra persona apunte a su sitio."""
        publica = self.env.company.sudo()._dcasa_url_publica()
        return (publica or self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')

    @api.model
    def _dcasa_correo_marca(self):
        """Lo que pinta el marco de la marca: logo, WhatsApp y el pie (nombre, dirección y WhatsApp de la empresa)."""
        compania = self.env.company.sudo()
        base = self._dcasa_base_publica()
        numero = (compania._dcasa_whatsapp() or '').strip()
        digitos = R.solo_digitos(numero)
        if len(digitos) == 8:   # número de Panamá sin el código de país
            digitos = f'507{digitos}'
        return {
            'base': base,
            'logo': f'{base}/dcasa_base/static/img/logo_correo.png',   # el chico (300 px) para correos
            'whatsapp': whatsapp.enlace(digitos, TEXTO_WHATSAPP) if digitos else '',
            'pie': {'nombre': compania.name or "D'CASA Panamá", 'direccion': compania._dcasa_direccion_corta(),
                    'whatsapp': numero},
        }

    def _dcasa_primer_nombre(self):
        self.ensure_one()
        nombre = ((self.name or '').split() or [''])[0]
        return nombre[:1].upper() + nombre[1:].lower() if nombre else ''

    def _dcasa_encolar_correo(self, asunto, plantilla, valores, clase):
        """Arma un correo de Socios con el marco de la marca y lo deja en la cola de Odoo para el correo de la ficha.
        Devuelve la dirección a la que va. Lanza ``UserError`` si la ficha no tiene un correo que sirva."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        correo = email_normalize(ficha.email or '')
        if not correo:
            raise UserError(self.env._('Esa ficha no tiene un correo bien escrito.'))
        cuerpo = self.env['ir.qweb']._render(plantilla, dict(
            valores, nombre=ficha._dcasa_primer_nombre(), asunto=asunto, marca=self._dcasa_correo_marca(),
        ), minimal_qcontext=True)
        compania = self.env.company
        self.env['mail.mail'].sudo().create({
            'subject': asunto,
            'body_html': Markup(cuerpo),
            'email_to': formataddr((ficha.name or '', correo)),
            'email_from': compania.email_formatted or compania.email or False,
            'headers': repr({CABECERA_CORREO: clase}),
            'model': 'res.partner',
            'res_id': ficha.id,
            'auto_delete': True,   # el enlace es un secreto: no se queda guardado en la cola
        })
        cron = self.env.ref('mail.ir_cron_mail_scheduler_action', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()
        return correo
