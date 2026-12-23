"""«Pagos por validar» en el Inicio (docs/WHATSAPP_INTERNO.md): los comprobantes que esperan, con las mismas respuestas
de WhatsApp («Sí entró», «No entró», «Entró otro monto») y sin necesitarlo. APAGADO de fábrica. Lo pinta
``dcasa_interfaz``.

La vista de columnas (pedido del dueño, 23 dic 2026: «arrastrar el estado de un pago») no agrega nada que escriba:
soltar una tarjeta en «Validados» es «Sí entró» y en «Rechazados» es «No entró», con los mismos métodos de aquí. Para
pintarla, la tarjeta trae además lo validado y lo rechazado de HOY (sin imagen ni texto del cliente) y, por cada pago
que espera, si quien mira lo puede arrastrar. Lo ya resuelto no se mueve: no existe una reversa del pago."""
from datetime import datetime, time

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import AccessError, UserError

from .comprobante import FORMAS
from .pago_cobro import dinero

MAX_EN_INICIO = 20
MAX_RESUELTOS = 12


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
            a_mano = comprobante._por_que_a_mano()
            filas.append({
                'id': comprobante.id, 'cliente': comprobante.partner_id.display_name,
                'orden': comprobante.orden_id.name, 'monto': monto,
                'forma': dict(FORMAS).get(comprobante.forma) or '',
                'espera': comprobante.espera_texto, 'espera_larga': comprobante.espera_larga,
                'imagen': any((a.mimetype or '').startswith('image/') for a in comprobante.adjunto_ids),
                'freno': comprobante.wa_freno or a_mano, 'a_mano': bool(a_mano),
                # Revisión de dinero B2: quien lo mandó no lo valida.
                'propio': comprobante.enviado_por == self.env.user,
                'su_compra': comprobante._es_su_compra(self.env.user)})
            # Solo se arrastra lo que también se contesta con un toque (lo vuelve a revisar el servidor al soltar).
            filas[-1]['arrastra'] = not (filas[-1]['propio'] or filas[-1]['su_compra'] or a_mano)
        return {'cantidad': self.sudo().search_count(dominio), 'filas': filas,
                'motivos': list(self.env['dcasa.za.pago.pregunta']._motivos().values()),
                'validados': self._resueltos_de_hoy('validado'), 'rechazados': self._resueltos_de_hoy('rechazado')}

    @api.model
    def _resueltos_de_hoy(self, estado):
        """Las columnas «Validados» y «Rechazados»: lo resuelto hoy (día de Panamá), lo último primero. Solo para
        mirar: sin imagen, sin adjuntos y sin el texto del cliente. Quien llama ya comprobó que valida pagos."""
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        hoy = H.a_local(fields.Datetime.now(), horario)
        desde = H.a_utc(datetime.combine(hoy.date(), time.min, tzinfo=hoy.tzinfo))
        dominio = [('estado', '=', estado), ('resuelto_en', '>=', desde)]
        canales = dict(self._fields['resuelto_canal']._description_selection(self.env))
        filas = []
        for comprobante in self.sudo().search(dominio, order='resuelto_en desc, id desc', limit=MAX_RESUELTOS):
            cuando = H.a_local(comprobante.resuelto_en, horario)
            filas.append({
                'id': comprobante.id, 'cliente': comprobante.partner_id.display_name,
                'orden': comprobante.orden_id.name,
                'monto': comprobante.monto_pagado if estado == 'validado' else comprobante.monto_esperado,
                'forma': dict(FORMAS).get(comprobante.forma) or '',
                'quien': comprobante.resuelto_por.name or '',
                'hora': f"{cuando.hour % 12 or 12}:{cuando.minute:02d} {'a. m.' if cuando.hour < 12 else 'p. m.'}",
                'canal': canales.get(comprobante.resuelto_canal) or '',
                'motivo': comprobante.motivo_rechazo or ''})
        return {'cantidad': self.sudo().search_count(dominio), 'filas': filas}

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
        if comprobante.sudo().a_mano:
            raise UserError(self.env._('Este pago se resuelve en Odoo: %s', comprobante.sudo().wa_freno or ''))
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
        porque = comprobante._por_que_a_mano()
        if porque:
            raise UserError(self.env._('No se registró nada: %s Resuélvelo en Odoo.', porque))
        ahora = comprobante._por_cobrar()
        if comprobante.currency_id.compare_amounts(ahora, monto) != 0:
            raise UserError(self.env._('El monto cambió: ahora son %s. Revisa el comprobante y contesta otra vez.',
                                       dinero(ahora)))
        comprobante._cobrar_completo(ahora, 'inicio')
        return self._para_inicio()

    @api.model
    def inicio_otro_monto(self, comprobante_id):
        """«Entró otro monto»: no registra ni rechaza; queda para resolver en Odoo y se le avisa a quien lo mandó."""
        self._del_inicio(comprobante_id)._entro_otro_monto('inicio')
        return self._para_inicio()

    @api.model
    def inicio_no_entro(self, comprobante_id, motivo):
        """«No entró»: lo rechaza con su motivo."""
        comprobante = self._del_inicio(comprobante_id)
        if not isinstance(motivo, str):
            raise UserError(self.env._('Escribe por qué se rechaza el comprobante.'))
        comprobante._rechazar(motivo, 'inicio')
        return self._para_inicio()
