"""Cerrar la venta: cuando Caja confirma el pago, la Zona cierra el caso y DEVUELVE la venta al panel de ventas.

El flujo real de la tienda (``dcasa_base.models.cobros``): la cotización se confirma, la factura sale del pedido y
**Caja la cobra** con «Pagar». Lo que une los dos mundos es el primer pago confirmado de una factura de un pedido que
la Zona atribuyó a un caso (``dcasa_za_caso_id``): ver ``cierre_pago.py``. Aquí está lo que pasa entonces.

``dcasa.za.caso._al_cerrarse_la_venta(orden)`` es EL GANCHO (contrato con la pieza de medición, que lo extiende con
``_inherit`` y ``super()``; no se sobrescribe después): cierra el caso (etapa «Cerrado»), anota el hito «Compró» en la
ruta del cliente y la venta en el libro y devuelve la venta al panel de ventas con la vendedora de la entrega. Corre
UNA sola vez por venta (``sale.order.dcasa_za_cerrada_en``): si ya había corrido, devuelve ``{'ya_estaba': True}`` y
quien lo extiende no hace nada. Nunca paga ni calcula comisiones: eso es de la medición.

**La entrega** (la logística sigue siendo de las vendedoras): el reparto de siempre
(``dcasa.conversacion._repartir_parejo``) le da la venta, PAREJO, a una vendedora; la venta queda a su nombre (salvo
una venta online de la web, que no se toca: la comisión web es de quien la tiene), el chat del QR se le abre solo a
ella (``entrega_id``: las reglas de visibilidad ya lo respetan) para coordinar la entrega, y se le avisa por Telegram.
Si algo de eso falla, el caso queda cerrado igual y el pago no se toca: la entrega se rescata a mano.
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_invoice.models.account_move import ANTICIPO_MINIMO
from odoo.exceptions import ConcurrencyError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)

# Una factura con alguno de estos estados ya tiene un pago que Caja (o la pasarela) confirmó.
PAGO_CONFIRMADO = ('partial', 'in_payment', 'paid')
ESTADOS_DE_VENTA = ('draft', 'sent', 'sale', 'done')


def _montos_de(orden):
    """Los montos que se pueden decir de un pedido y de sus facturas (los del documento de Odoo)."""
    moneda = orden.currency_id
    valores = [orden.amount_total, orden.amount_untaxed, orden.amount_tax,
               moneda.round(orden.amount_total * ANTICIPO_MINIMO)]
    for linea in orden.order_line.filtered(lambda lin: not lin.display_type):
        valores += [linea.price_unit, linea.price_subtotal]
    for factura in orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state != 'cancel'):
        valores += [factura.amount_total, factura.amount_residual, factura.amount_untaxed,
                    moneda.round(factura.amount_total * ANTICIPO_MINIMO)]
    return {f'${valor:,.2f}' for valor in valores if valor}


class ZaCasoCierre(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Lo que la guardia de salida deja decir
    # ------------------------------------------------------------------

    def _precios_permitidos(self):
        """Además de los de la cotización abierta y el apartado: los de las ventas que la Zona atribuyó a este caso (la
        cotización que armó, el pedido, su factura y el primer abono de la mitad que ya rige), siempre con el formato
        «$1,234.00». Nunca una cifra que no sea de un documento de Odoo."""
        montos = set(super()._precios_permitidos())
        for orden in self.sudo().orden_ids.filtered(lambda o: o.state in ESTADOS_DE_VENTA):
            montos |= _montos_de(orden)
        return sorted(montos)

    # ------------------------------------------------------------------
    # Una etapa que se salta no borra su fecha
    # ------------------------------------------------------------------

    def _subir_a(self, etapa, canal='sistema', usuario=None, detalle=None):
        """El embudo nunca retrocede (``_subir_a`` no hace nada si la etapa ya pasó), pero ``contactado_en`` es lo que
        dice que la Zona YA le escribió al cliente (con él se sabe que el siguiente mensaje no es otro «primer
        mensaje» que el «un solo intento» frenaría). Si el caso ya estaba «Cotizado» (el mantenimiento o
        ``za_cotizar`` lo subió antes de escribirle) o «Respondió», el primer mensaje igual deja su fecha."""
        movido = super()._subir_a(etapa, canal, usuario, detalle)
        if not movido and etapa == 'contactado' and self.etapa in ('respondio', 'cotizado') \
                and not self.sudo().contactado_en:
            self.sudo().write({'contactado_en': fields.Datetime.now()})
        return movido

    # ------------------------------------------------------------------
    # Avisos
    # ------------------------------------------------------------------

    def _za_avisar_a(self, usuarios, texto):
        """Un aviso corto por Telegram a esas personas. Es un extra: nunca falla. Devuelve a cuántas les llegó."""
        usuarios = usuarios.sudo().filtered('active')
        if not usuarios or not texto:
            return 0
        Enlace = self.env['brian.telegram.enlace'].sudo()
        enviados = 0
        for enlace in Enlace.search([('activo', '=', True), ('user_id', 'in', usuarios.ids)], limit=10):
            try:
                with self.env.cr.savepoint():
                    Enlace._enviar(enlace.chat_id, texto)
                    enviados += 1
            except Exception:   # noqa: BLE001
                _logger.warning('Zona de Ataque: no se pudo avisar por Telegram.', exc_info=True)
        return enviados

    # ------------------------------------------------------------------
    # ¿Ya hay un pago confirmado?
    # ------------------------------------------------------------------

    @api.model
    def _za_pago_confirmado(self, orden):
        """¿La venta ya tiene un pago que confirmó Caja (o la pasarela de la tienda)? Sí si alguna factura publicada del
        pedido ya está abonada o pagada, o si el pedido se pagó en línea (una transacción hecha). La Zona nunca lo
        declara: lo dice el dinero."""
        orden = orden.sudo()
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        if any(f.payment_state in PAGO_CONFIRMADO for f in facturas):
            return True
        return bool(orden.transaction_ids.filtered(lambda t: t.state == 'done'))

    # ------------------------------------------------------------------
    # EL GANCHO
    # ------------------------------------------------------------------

    def _al_cerrarse_la_venta(self, orden):
        """Cierra el caso porque ``orden`` ya tiene un pago confirmado y la devuelve al panel de ventas.

        Devuelve ``{'ya_estaba', 'cerrado', 'orden_id', 'entrega'}``: ``ya_estaba`` es verdadero si esta venta ya se
        había devuelto antes (entonces NO se hizo nada: quien extiende este método tampoco debe hacer nada);
        ``cerrado`` dice si este llamado cerró el caso (puede haberlo cerrado antes otra venta o el mantenimiento);
        ``entrega`` es la vendedora de la entrega (``res.users``, vacía si no hubo nadie). Quien llama ya decidió que
        corresponde (hay pago confirmado) y lo corre dentro de un savepoint: un error aquí nunca hace fallar un pago."""
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        if orden.dcasa_za_cerrada_en:
            return {'ya_estaba': True, 'cerrado': False, 'orden_id': orden.id, 'entrega': caso.entrega_id}
        if orden.dcasa_za_caso_id and orden.dcasa_za_caso_id != caso:
            raise UserError(self.env._('La venta %s es de otro caso de la Zona.', orden.name))
        if caso.etapa == 'perdido':
            raise UserError(self.env._('Ese caso se descartó: la venta %s no se le puede cerrar.', orden.name))
        ahora = fields.Datetime.now()
        if not orden.dcasa_za_caso_id:
            orden.write({'dcasa_za_caso_id': caso.id})
        cerro = False
        if caso.abierto:
            cerro = bool(caso._terminar(
                'cerrado', 'sistema', None, tipo='cierre',
                detalle=self.env._('Se cerró la venta %s: Caja confirmó el pago.', orden.name)))
        self.env['dcasa.za.evento']._anotar(
            caso, 'venta', 'sistema', self.env._('La venta %s ya tiene su pago confirmado.', orden.name), None,
            datos={'orden_id': orden.id, 'numero': orden.name, 'cerro_el_caso': cerro})
        self.env['dcasa.za.ruta']._anotar(
            caso.partner_id, 'compro', ahora, caso, caso.persona_id, detalle=orden.name, orden=orden,
            canal_de_compra='web' if orden.website_id else 'chat')
        orden.write({'dcasa_za_cerrada_en': ahora})
        entrega = caso._za_dar_la_entrega(orden)
        return {'ya_estaba': False, 'cerrado': cerro, 'orden_id': orden.id, 'entrega': entrega}

    # ------------------------------------------------------------------
    # La entrega: la vendedora, el chat y los avisos
    # ------------------------------------------------------------------

    def _za_dar_la_entrega(self, orden):
        """Le da la entrega a una vendedora (el reparto parejo de siempre). Nunca falla: si algo se tuerce queda dicho
        en el registro y la venta se queda como está. Devuelve la vendedora (``res.users``, vacía si no hubo)."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                return self._za_dar_la_entrega_a(orden)
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — la entrega no puede deshacer el cierre ni el pago
            _logger.exception('Zona de Ataque: no se pudo dar la entrega de la venta %s', orden.id)
            return self.env['res.users']

    def _za_elegir_vendedora(self, orden):
        """``(vendedora, razón)``: la que ya tiene la entrega de este cliente (``entrega_id``) o, si no hay, la del
        reparto PAREJO de siempre: su vendedora de siempre o quien lleva menos hoy. Con el chat del QR del caso, el
        reparto lo deja anotado en su libro; sin chat, se elige igual con el mismo orden."""
        self.ensure_one()
        Reparto = self.env['dcasa.reparto']
        vacio = self.env['res.users']
        vendedoras = Reparto._vendedoras()
        if self.entrega_id and self.entrega_id.active and self.entrega_id in vendedoras:
            return self.entrega_id, self.env._('Ya llevaba la entrega de este cliente.')
        chat = self.conversacion_id.sudo()
        if chat:
            decision = chat._repartir_parejo()
            if decision.usuario:
                return decision.usuario, decision.razon
        hoy = Reparto._hoy()
        equipo = Reparto._equipo(hoy)
        candidatas = Reparto._disponibles(hoy) or equipo
        if not candidatas:
            return vacio, ''
        candidatas = Reparto._con_lugar(candidatas) or candidatas
        elegida = Reparto._ordenar(candidatas, Reparto._cuentas(candidatas, hoy, hoy))[0]
        razon = self.env._('Le tocó a %s: iba parejo con las demás.', elegida.name)
        referencia = chat or self.conversacion_oficial_id.sudo()
        if referencia and Reparto._anotar(referencia, elegida, 'parejo', razon, hoy):
            elegida.dcasa_turno = max(equipo.mapped('dcasa_turno') or [0]) + 1
        return elegida, razon

    def _za_dar_la_entrega_a(self, orden):
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        vendedora, razon = caso._za_elegir_vendedora(orden)
        cliente = caso.partner_id.display_name
        if not vendedora:
            gerencia = self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
            caso._za_avisar_a(gerencia, self.env._(
                '⚠️ La venta %(orden)s de %(cliente)s ya está pagada, pero no hay una vendedora a quien darle la '
                'entrega. Asígnala a mano.', orden=orden.name, cliente=cliente))
            return self.env['res.users']
        caso.write({'entrega_id': vendedora.id})
        # Una venta online de la web no cambia de dueña (su comisión no se toca); las demás quedan a nombre de quien
        # coordina la entrega.
        if not orden.dcasa_venta_online and not orden.website_id and orden.user_id != vendedora:
            orden.write({'user_id': vendedora.id})
        chat = caso.conversacion_id.sudo()
        if chat:
            chat._poner_en_humano(usuario=vendedora)
            chat._aviso(self.env._(
                'La Zona cerró la venta %(orden)s y Caja confirmó el pago. La entrega la coordina %(quien)s por este '
                'mismo chat.', orden=orden.name, quien=vendedora.name))
            chat._za_seguro('avisarle al Worker de la entrega', chat._avisar_estado_al_worker)
        self.env['dcasa.za.evento']._anotar(
            caso, 'asignacion', 'sistema',
            self.env._('La entrega de %(orden)s le tocó a %(quien)s.', orden=orden.name, quien=vendedora.name),
            vendedora, datos={'entrega': True, 'orden_id': orden.id, 'razon': razon})
        orden.activity_schedule(
            'mail.mail_activity_data_todo', user_id=vendedora.id,
            summary=self.env._('Coordinar la entrega de %s', cliente)[:200],
            note=self.env._('La Zona de Ataque cerró esta venta y Caja confirmó el pago. Coordina la entrega con el '
                            'cliente.'))
        caso._za_avisar_a(vendedora, self.env._(
            '📦 Te tocó la entrega de %(cliente)s (%(orden)s). Caja ya confirmó el pago: coordina con el cliente '
            'cuándo y a dónde. Puedes escribirle por el mismo WhatsApp de seguimiento, solo para la entrega.',
            cliente=cliente, orden=orden.name))
        caso._za_avisar_a(caso.persona_id or self.env['res.users']._za_personas()[:1], self.env._(
            '💰 Caja confirmó el pago de %(cliente)s (%(orden)s): la venta quedó cerrada y la entrega le tocó a '
            '%(quien)s.', cliente=cliente, orden=orden.name, quien=vendedora.name))
        return vendedora
