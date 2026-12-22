"""«Pagos por validar» en el Inicio (docs/WHATSAPP_INTERNO.md): los comprobantes que esperan, con las mismas dos
respuestas de WhatsApp y sin necesitarlo. APAGADO de fábrica. Lo pinta ``dcasa_interfaz``."""
from odoo import api, models
from odoo.exceptions import AccessError, UserError

from .comprobante import FORMAS
from .pago_cobro import dinero

MAX_EN_INICIO = 20


class ZaComprobanteInicio(models.Model):
    _inherit = 'dcasa.za.comprobante'

    @api.model
    def _para_inicio(self):
        """Lo que pinta la tarjeta, o ``None`` si está apagada o quien mira no valida pagos."""
        if not self._pagos_encendidos()[1] or not self._puede_validar(self.env.user):
            return None
        dominio = [('estado', '=', 'pendiente')]
        filas = []
        for comprobante in self.sudo().search(dominio, order='id', limit=MAX_EN_INICIO):
            monto = comprobante._por_cobrar()
            filas.append({
                'id': comprobante.id, 'cliente': comprobante.partner_id.display_name,
                'orden': comprobante.orden_id.name, 'monto': monto,
                'forma': dict(FORMAS).get(comprobante.forma) or '',
                'espera': comprobante.espera_texto, 'espera_larga': comprobante.espera_larga,
                'imagen': any((a.mimetype or '').startswith('image/') for a in comprobante.adjunto_ids),
                'freno': comprobante.wa_freno or '',
                # Revisión de dinero B2: quien lo mandó no lo valida.
                'propio': comprobante.enviado_por == self.env.user})
        return {'cantidad': self.sudo().search_count(dominio), 'filas': filas,
                'motivos': list(self.env['dcasa.za.pago.pregunta']._motivos().values())}

    @api.model
    def _del_inicio(self, comprobante_id):
        if not self._pagos_encendidos()[1]:
            raise UserError(self.env._('«Pagos por validar» está apagado.'))
        if not self._puede_validar(self.env.user):
            raise AccessError(self.env._('Solo Caja valida o rechaza un comprobante.'))
        if not isinstance(comprobante_id, int) or isinstance(comprobante_id, bool):
            raise UserError(self.env._('Ese comprobante ya no existe.'))
        comprobante = self.browse(comprobante_id).exists()
        if not comprobante:
            raise UserError(self.env._('Ese comprobante ya no existe.'))
        comprobante._exigir_caja()
        comprobante._bloquear()
        comprobante._exigir_pendiente()
        return comprobante

    @api.model
    def inicio_pagos(self):
        """La tarjeta otra vez (después de contestar una)."""
        return self._para_inicio()

    @api.model
    def inicio_si_entro(self, comprobante_id, monto):
        """«Sí entró»: registra el monto completo que la persona vio en pantalla."""
        comprobante = self._del_inicio(comprobante_id)
        if not isinstance(monto, (int, float)) or isinstance(monto, bool):
            raise UserError(self.env._('Falta el monto.'))
        if comprobante._ya_pagado():
            raise UserError(self.env._('Ese pedido ya se pagó por otro lado: no hay nada que registrar.'))
        ahora = comprobante._por_cobrar()
        if comprobante.currency_id.compare_amounts(ahora, monto) != 0:
            raise UserError(self.env._('El monto cambió: ahora son %s. Revisa el comprobante y contesta otra vez.',
                                       dinero(ahora)))
        comprobante._cobrar_completo(ahora, 'inicio')
        return self._para_inicio()

    @api.model
    def inicio_no_entro(self, comprobante_id, motivo):
        """«No entró»: lo rechaza con su motivo."""
        comprobante = self._del_inicio(comprobante_id)
        if not isinstance(motivo, str):
            raise UserError(self.env._('Escribe por qué se rechaza el comprobante.'))
        comprobante._rechazar(motivo, 'inicio')
        return self._para_inicio()
