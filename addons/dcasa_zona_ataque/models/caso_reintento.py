"""Un primer mensaje «fallido» no cuenta como intento (pedido de la dueña, 2026-12-10).

El 10 de diciembre el WhatsApp de seguimiento llegó a su tope de personas nuevas del día y varios primeros mensajes
quedaron «fallidos». Aun así el caso pasó a «Contactado» y la Ráfaga, el Lote y la lista creyeron que ya se le había
escrito. Desde ahora un primer mensaje que no salió deja al caso «Nuevo» (ver ``conversacion._dcasa_iniciar_en_qr``).
Aquí se arreglan los que ya habían quedado así.
"""
from datetime import timedelta

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import horario as H

from . import reglas as R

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

    def _estado_de_seguimiento(self, chat, za, horario, ahora):
        """``(se_puede, por_qué_no, cuándo_sí)`` de un cliente al que ya se le escribió por el QR y no ha contestado: el
        primer seguimiento a las 48 horas (o las de los Ajustes de la Zona), el segundo 72 horas después, y de ahí no
        pasa (la dueña, 2026-12-10: «esperar 30 días es mucho para vender»). Lo mismo que exige el servidor al
        mandar (``_za_exigir_que_no_se_insista``): lo que aquí se dice que se puede, sale."""
        self.ensure_one()
        if za.sin_esperas():   # «Escribir sin esperas…»: a quien mira la tarjeta (una persona) ni los 2 días ni el tope
            return (True, '', False)
        n, humanos, ultimo = chat._za_sin_respuesta()
        if n >= 1 + R.cargar_za()['seguimientos']:
            return (False, self.env._('Ya le escribiste %s veces sin respuesta: descártalo o pásalo a llamada.', n),
                    False)
        horas = 0 if za.asistente_libre() else za.horas_del_seguimiento(humanos)
        desde = ultimo or chat.ultima_actividad
        if horas and desde:
            hasta = desde + timedelta(hours=horas)
            if ahora < hasta:
                return (False, self.env._(
                    'Se le puede escribir otra vez el %s: ya le escribiste hace poco y no ha contestado.',
                    H.texto_fecha_hora(hasta, horario)), hasta)
        return (True, '', False)
