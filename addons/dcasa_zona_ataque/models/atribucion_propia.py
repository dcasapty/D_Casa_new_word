"""La persona de la Zona cobra su comisión por lo que vende en CUALQUIER lado (decisión de la dueña, 2026-12-21/22:
«3 % venda donde venda»: Zona, Conversaciones o la tienda).

Hasta aquí una venta solo contaba con un mensaje de la Zona antes del pago (``atribucion.py``). Ahora, si no hay ese
mensaje, la venta pagada también cuenta cuando es SUYA:

* ``cotizacion``: la cotización la creó ella, una cuenta unida a ella o un agente de la Zona (``create_uid``), o la armó
  «cotizar» de la Zona (``dcasa_za_armada``);
* ``vendedora``: es la vendedora del pedido cuando se cobra (ponérselo DESPUÉS del pago no cuenta) o, en una factura sin
  pedido, la vendedora de la factura.

Lo demás no cambia: el cliente que solo estuvo en la cola y al que nadie de la Zona le escribió, cotizó ni vendió no
cuenta; la compra del sitio web tampoco (ahí la Zona solo queda como dato cuando le escribió).

* **Una sola vez.** Todo pasa por ``_atribuir_factura``: una factura, una atribución activa (índice único), un asiento.
  El mensaje manda; estos motivos solo se miran si no hay mensaje que valga (o si el caso estaba descartado).
* **Qué porcentaje.** El canal se decide como siempre: ``chat`` solo si la venta se cerró desde un caso de la Zona; lo
  demás es ``tienda`` (``tienda_pct``), porque no pasó por el cierre de la Zona, que es lo que paga ``comision_pct``.
* **Desde cuándo.** Solo pagos completados desde ``dcasa.za.ajustes.venta_propia_desde`` (el momento de la
  actualización). Lo de antes no se acredita: ``_ventas_propias_sin_contar`` solo lo lista.
* Una factura con pedidos de varias vendedoras cuenta completa si uno es suyo (igual que con el mensaje).
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from . import atribucion_reglas as AR
from . import comision_reglas as CR
from .ajustes import es_persona
from .atribucion import MAX_POR_CORRIDA, a_centavos
from .persona_unica import CAMPO
from .resultados import dinero

_logger = logging.getLogger(__name__)

DIAS_DEL_CRON = 30


class ZaAjustesVentaPropia(models.Model):
    _inherit = 'dcasa.za.ajustes'

    venta_propia_desde = fields.Datetime(
        'Cuenta lo que ella vende sin mensaje desde', default=fields.Datetime.now, readonly=True, copy=False,
        help='Desde este momento también cuenta la venta que la persona de la Zona cotizó o de la que es la vendedora, '
             'aunque no le haya escrito al cliente. Lo pone la actualización del sistema y no se cambia a mano: lo '
             'pagado antes no se acredita.')

    def write(self, vals):
        if 'venta_propia_desde' in vals and not self.env.su:
            raise UserError(self.env._('Esa fecha la pone el sistema: la regla solo rige hacia adelante.'))
        return super().write(vals)


class ZaAtribucionPropia(models.Model):
    _inherit = 'dcasa.za.atribucion'

    @api.model
    def _venta_propia_desde(self):
        return self.env['dcasa.za.ajustes'].obtener().venta_propia_desde

    @api.model
    def _usuarios_de_la_zona(self, antes_de=None):
        """También las cuentas unidas a una persona de la Zona aunque no tengan el rol: son ella. Para los mensajes
        (``antes_de``), solo en los pagos desde que rige esta regla."""
        usuarios = super()._usuarios_de_la_zona(antes_de)
        if antes_de:
            desde = self._venta_propia_desde()
            if not desde or antes_de <= desde:
                return usuarios
        unidas = self.env['res.users'].sudo().with_context(active_test=False).search([(CAMPO, '!=', False)])
        return usuarios | unidas.filtered(lambda u: es_persona(u[CAMPO]))

    # ------------------------------------------------------------------
    # ¿Es suya?
    # ------------------------------------------------------------------

    @api.model
    def _venta_propia(self, move, ordenes, dia_de_pago):
        """``(motivo, persona)`` si la venta es de la persona de la Zona y ya regía la regla al cobrarse; si no,
        ``None``."""
        return self._quien_la_vendio(move, ordenes) if self._rige_venta_propia(move, dia_de_pago) else None

    @api.model
    def _rige_venta_propia(self, move, dia_de_pago):
        """Las dos cosas desde esa fecha: el día del pago y el momento en que el sistema lo registró."""
        desde = self._venta_propia_desde()
        return bool(desde) and dia_de_pago >= self._dia_local(desde) and self._momento_del_cobro(move) >= desde

    @api.model
    def _quien_la_vendio(self, move, ordenes):
        """``(motivo, persona)``, sin mirar desde cuándo rige. ``persona`` vacía: la hizo un agente que no está unido a
        nadie (la comisión queda «sin persona»)."""
        zona = self._usuarios_de_la_zona()
        ordenes = ordenes.sudo().sorted('id')
        suya = ordenes.filtered(lambda o: o.create_uid in zona or o.dcasa_za_armada)[:1]
        if suya:
            hallazgo = 'cotizacion', self._persona_entre(suya.create_uid, suya.user_id, suya.dcasa_za_vendio_id,
                                                         suya.dcasa_za_caso_id.persona_id)
        else:
            cobro = self._momento_del_cobro(move)
            vendedoras = [u for o in ordenes for u in (o.dcasa_za_vendio_id, self._quien_era(o, 'user_id', cobro))]
            if not ordenes:
                vendedoras = [self._quien_era(move.sudo(), 'invoice_user_id', cobro)]
            vendedora = next((u for u in vendedoras if u and u in zona), None)
            if not vendedora:
                return None
            hallazgo = 'vendedora', self._persona_entre(vendedora, *ordenes.dcasa_za_caso_id.persona_id)
        return None if self._es_web(move) else hallazgo

    @api.model
    def _persona_entre(self, *usuarios):
        """La primera persona de la Zona entre esos usuarios (cada cuenta o agente cuenta como su principal)."""
        principales = [u.sudo()._za_principal() for u in usuarios if u]
        return next((p for p in principales if es_persona(p)), self.env['res.users'])

    @api.model
    def _quien_era(self, registro, campo, momento):
        """Quién estaba en ``campo`` (un usuario) en ese momento: si lo cambiaron después, el valor de antes."""
        cambio = self.env['mail.tracking.value'].sudo().search([
            ('mail_message_id.model', '=', registro._name), ('mail_message_id.res_id', '=', registro.id),
            ('field_id.name', '=', campo), ('create_date', '>', momento)], order='create_date, id', limit=1)
        return self.env['res.users'].sudo().browse(cambio.old_value_integer or []) if cambio else registro[campo]

    @api.model
    def _caso_de_la_venta_propia(self, move, ordenes, dia_de_pago, limite):
        """``(caso, vía)`` al que se liga: el del cliente, abierto o reciente (30 días), que ya existía al pagar. Sin
        caso también cuenta (vacío)."""
        candidatos = [(caso.id, via, caso.pasado_en) for caso, via in self._casos_candidatos(move, ordenes)
                      if caso.pasado_en < limite and (
                          caso.abierto or self._habria_sido_de_la_zona(caso, dia_de_pago, ordenes)[0])]
        elegido = AR.elegir(candidatos) or (False, False)
        return self.env['dcasa.za.caso'].sudo().browse(elegido[0] or []), elegido[1]

    # ------------------------------------------------------------------
    # El mantenimiento y lo de antes
    # ------------------------------------------------------------------

    @api.model
    def _dominio_de_facturas_propias(self, dominio):
        """El dominio de las facturas de cliente pagadas que podrían ser suyas (``_quien_la_vendio`` decide)."""
        zona = self._usuarios_de_la_zona().ids
        orden = (Domain('create_uid', 'in', zona) | Domain('user_id', 'in', zona)
                 | Domain('dcasa_za_vendio_id', 'in', zona) | Domain('dcasa_za_armada', '=', True))
        return Domain([
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('dcasa_historica', '=', False),
            ('payment_state', 'in', ('paid', 'in_payment'))]) & Domain(dominio) & (
            Domain('invoice_user_id', 'in', zona)
            | Domain('line_ids.sale_line_ids.order_id', 'any', orden))

    @api.model
    def _atribuir_pendientes(self):
        """Además, las ventas suyas que el cobro no alcanzó a atribuir (también sin caso)."""
        hechas = super()._atribuir_pendientes()
        desde = self._venta_propia_desde()
        if not desde:
            return hechas
        activas = self.sudo().search([('estado', '=', 'activa'), ('move_id', '!=', False)]).move_id
        # sudo-contable-ok: solo facturas de cliente (out_invoice); no se devuelven a nadie.
        facturas = self.env['account.move'].sudo().search(self._dominio_de_facturas_propias([
            ('write_date', '>=', max(desde, fields.Datetime.now() - timedelta(days=DIAS_DEL_CRON))),
            ('id', 'not in', activas.ids)]), order='id desc', limit=MAX_POR_CORRIDA)
        for move in facturas:
            try:
                with self.env.cr.savepoint():
                    hechas += 1 if self._atribuir_factura(move, en_vivo=False) else 0
            except Exception:   # noqa: BLE001 — una factura rara no frena a las demás
                _logger.exception('Zona de Ataque: no pude atribuir la venta propia %s', move.id)
        return hechas

    @api.model
    def _ventas_propias_sin_contar(self, desde, hasta):
        """SOLO LECTURA: ``[{…}]`` de las ventas pagadas entre esos días (de Panamá) que habrían contado con esta regla
        y no contaron porque se pagaron antes de que rigiera. ``comision``: lo que serían con las cifras de HOY
        (comisión y bono), con la misma base de siempre. No acredita nada."""
        # Una venta activa ya contó, salvo la de un caso descartado (contó como dato, sin comisión).
        contadas = self.sudo().search([('estado', '=', 'activa'), ('comision_estado', '!=', 'descartado'),
                                       ('move_id', '!=', False)]).move_id
        reglas = self.env['dcasa.za.comision.reglas']._reglas_de()
        # sudo-contable-ok: solo facturas de cliente (out_invoice); quien llama ya exigió Gerencia.
        facturas = self.env['account.move'].sudo().search(
            self._dominio_de_facturas_propias([('id', 'not in', contadas.ids), ('invoice_date', '<=', hasta)]))
        filas = []
        for move in facturas:
            dia = self._dia_de_cobro(move)
            if not desde <= dia <= hasta or self._rige_venta_propia(move, dia) or not self._factura_pagada(move):
                continue
            ordenes = self._ordenes_de(move)
            propia = self._quien_la_vendio(move, ordenes)
            neto = a_centavos(move.amount_untaxed_signed)
            envio = self._envio_que_no_cuenta(move, dia, neto)
            devuelto, devuelto_envio = self._devuelto_y_envio_de(move, neto, envio)
            if not propia or devuelto >= neto:
                continue
            canal = AR.canal_de_compra(es_web=False, cerrada_por_la_zona=self._cerrada_por_la_zona(ordenes))
            cuenta = CR.calcular(max(0, neto - envio - (devuelto - devuelto_envio)), canal, reglas)
            motivo, persona = propia
            filas.append({
                'factura': move.name, 'pedido': ', '.join(ordenes.mapped('name')), 'pagada_el': str(dia),
                'cliente': move.commercial_partner_id.display_name, 'persona': persona.name or None,
                'vendedora': move.invoice_user_id.name or None, 'motivo': AR.NOMBRE_DEL_MOTIVO[motivo],
                'venta': dinero(neto - devuelto), 'comision': dinero(cuenta['zona'] + cuenta['bono'])})
        return sorted(filas, key=lambda f: (f['pagada_el'], f['factura']), reverse=True)
