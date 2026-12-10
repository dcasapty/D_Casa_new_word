"""Un primer mensaje «fallido» no cuenta como intento (pedido de la dueña, 2026-12-10).

El 10 de diciembre el WhatsApp de seguimiento llegó a su tope de personas nuevas del día y varios primeros mensajes
quedaron «fallidos». Aun así el caso pasó a «Contactado» y la Ráfaga, el Lote y la lista creyeron que ya se le había
escrito. Desde ahora un primer mensaje que no salió deja al caso «Nuevo» (ver ``conversacion._dcasa_iniciar_en_qr``).
Aquí se arreglan los que ya habían quedado así.
"""
from odoo import api, models

ESTADOS_QUE_SALEN = ('enviado', 'por_enviar', 'programado')


class CasoReintento(models.Model):
    _inherit = 'dcasa.za.caso'

    def _za_primer_mensaje_no_salio(self):
        """Devuelve al caso a «Nuevo» si en su chat del QR NADA salió ni el cliente escribió, y hay un mensaje
        «fallido». ``True`` si lo devolvió. Un caso que ya subió (Respondió, Cotizado…) no se toca."""
        self.ensure_one()
        caso = self.sudo()
        chat = caso.conversacion_id
        if not caso.abierto or caso.etapa != 'contactado' or not chat or chat.ultimo_mensaje_cliente:
            return False
        Mensaje = self.env['dcasa.mensaje'].sudo()
        base = [('conversacion_id', '=', chat.id), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente')]
        if Mensaje.search_count(base + [('estado_envio', 'in', ESTADOS_QUE_SALEN)]) \
                or not Mensaje.search_count(base + [('estado_envio', '=', 'fallido')]):
            return False
        caso.write({'etapa': 'nuevo', 'contactado_en': False})
        self.env['dcasa.za.evento']._anotar(
            caso, 'nota', 'sistema', self.env._(
                'El primer mensaje por el QR no salió: el caso vuelve a «Nuevo» y se puede escribir otra vez.'),
            self.env.user)
        return True

    @api.model
    def _za_reabrir_primeros_fallidos(self):
        """Al instalar o actualizar: los casos «Contactado» cuyo único mensaje quedó «fallido» vuelven a «Nuevo»."""
        reabiertos = 0
        for caso in self.sudo().search([('abierto', '=', True), ('etapa', '=', 'contactado')]):
            if caso._za_primer_mensaje_no_salio():
                reabiertos += 1
        return reabiertos
