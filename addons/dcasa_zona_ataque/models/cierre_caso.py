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
Si algo de eso falla (o no hay una vendedora disponible), el caso queda cerrado igual y el pago no se toca; la venta
NO se da por devuelta (``dcasa_za_cerrada_en`` vacía), se le avisa a Gerencia una vez y un cron reintenta la entrega.

Solo un pago REAL cierra (``_za_factura_con_pago_real``) y los avisos de Telegram salen DESPUÉS del commit del cobro
(``_za_avisar_despues``): nada de esto retiene el cobro de Caja.
"""
import logging

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.dcasa_invoice.models.account_move import ANTICIPO_MINIMO
from odoo.exceptions import ConcurrencyError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .ajustes import es_agente, es_persona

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

    def _za_chats_de(self, usuarios):
        """Los chats de Telegram (hasta 10) de esas personas activas."""
        usuarios = usuarios.sudo().filtered('active')
        if not usuarios:
            return []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        return Enlace.search([('activo', '=', True), ('user_id', 'in', usuarios.ids)], limit=10).mapped('chat_id')

    def _za_avisar_a(self, usuarios, texto):
        """Un aviso corto por Telegram a esas personas. Es un extra: nunca falla. Devuelve a cuántas les llegó."""
        if not texto:
            return 0
        Enlace = self.env['brian.telegram.enlace'].sudo()
        enviados = 0
        for chat_id in self._za_chats_de(usuarios):
            try:
                with self.env.cr.savepoint():
                    Enlace._enviar(chat_id, texto)
                    enviados += 1
            except Exception:   # noqa: BLE001
                _logger.warning('Zona de Ataque: no se pudo avisar por Telegram.', exc_info=True)
        return enviados

    def _za_avisar_despues(self, usuarios, texto):
        """Lo mismo, pero SIN retener lo que se está haciendo: los chats se buscan ahora y el aviso se manda DESPUÉS del
        commit, con su propia conexión. Telegram puede tardar hasta unos 35 segundos por persona y, mandado dentro del
        cobro de Caja, dejaba el cobro (y sus candados) esperando. Un fallo de aviso no afecta nada. Devuelve a cuántas
        se les mandará."""
        chats = self._za_chats_de(usuarios) if texto else []
        if not chats:
            return 0
        registro = self.env.registry

        def mandar():
            try:
                with registro.cursor() as cr:
                    Enlace = api.Environment(cr, SUPERUSER_ID, {})['brian.telegram.enlace']
                    for chat_id in chats:
                        try:
                            Enlace._enviar(chat_id, texto)
                        except Exception:   # noqa: BLE001 — un aviso que falla no afecta nada
                            _logger.warning('Zona de Ataque: no se pudo avisar por Telegram.', exc_info=True)
            except Exception:   # noqa: BLE001
                _logger.warning('Zona de Ataque: no se pudieron mandar los avisos de Telegram.', exc_info=True)
        self.env.cr.postcommit.add(mandar)
        return len(chats)

    # ------------------------------------------------------------------
    # ¿Ya hay un pago REAL?
    # ------------------------------------------------------------------

    @api.model
    def _za_factura_con_pago_real(self, factura):
        """¿La factura publicada de cliente tiene un pago REAL conciliado? Es la función COMÚN de la Zona para saber si
        «ya pagó» (la usan el cierre y la medición): el estado de pago que diga la factura no basta (por eso nadie lo
        escribe a mano, y aunque lo escribieran aquí no cuenta). Hace falta (1) que el saldo esté por debajo del total y
        (2) que alguno de los conciliados sea un pago de verdad (``account.payment`` o línea de extracto): una nota de
        crédito, aunque deje la factura «parcialmente pagada», no es un pago."""
        factura = factura.sudo()
        if factura.move_type != 'out_invoice' or factura.state != 'posted':
            return False
        if factura.currency_id.compare_amounts(factura.amount_residual, factura.amount_total) >= 0:
            return False
        pagos, _notas, _otros = self.env['dcasa.za.atribucion']._lo_conciliado(factura)
        return pagos > 0

    @api.model
    def _za_pago_confirmado(self, orden):
        """¿La venta ya tiene un pago que confirmó Caja (o la pasarela de la tienda)? Sí si alguna factura publicada del
        pedido tiene un pago REAL conciliado (abonada o pagada), o si el pedido se pagó en línea (una transacción
        hecha). La Zona nunca lo declara: lo dice el dinero."""
        orden = orden.sudo()
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        if any(f.payment_state in PAGO_CONFIRMADO and self._za_factura_con_pago_real(f) for f in facturas):
            return True
        return bool(orden.transaction_ids.filtered(lambda t: t.state == 'done'))

    def _za_es_del_cliente(self, orden):
        """¿La venta es de ESTE cliente (su ficha o su empresa)? La Zona no se atribuye ni cierra ventas de otros."""
        orden = orden.sudo()
        return orden.partner_id.commercial_partner_id == self.sudo().partner_id.commercial_partner_id

    @api.model
    def _za_caso_abierto_del_cliente(self, orden):
        """El caso ABIERTO de la Zona del cliente de ``orden`` (su ficha o su empresa), el más reciente; vacío si no
        tiene. Para darle a la Zona la venta que el cliente paga mientras la Zona lo atiende."""
        cliente = orden.sudo().partner_id.commercial_partner_id
        if not cliente:
            return self.browse()
        return self.sudo().search([('abierto', '=', True), ('partner_id', 'child_of', cliente.id)],
                                  order='pasado_en desc, id desc', limit=1)

    # ------------------------------------------------------------------
    # EL GANCHO
    # ------------------------------------------------------------------

    def _al_cerrarse_la_venta(self, orden):
        """Cierra el caso porque ``orden`` ya tiene un pago confirmado y la devuelve al panel de ventas.

        Devuelve ``{'ya_estaba', 'cerrado', 'descartado', 'orden_id', 'entrega'}``: ``ya_estaba`` es verdadero si esta
        venta ya se había devuelto antes (entonces NO se hizo nada: quien extiende este método tampoco debe hacer
        nada); ``cerrado`` dice si este llamado cerró el caso (puede haberlo cerrado antes otra venta o el
        mantenimiento); ``descartado`` dice que el caso estaba DESCARTADO cuando se pagó (la venta igual se devuelve al
        panel con su vendedora, pero la medición no le da comisión); ``entrega`` es la vendedora de la entrega
        (``res.users``, vacía si no hubo nadie: entonces la venta NO queda devuelta y un cron lo reintenta). Quien llama
        ya decidió que corresponde (hay un pago REAL) y lo corre dentro de un savepoint: un error aquí nunca hace
        fallar un pago."""
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        descartado = caso.etapa == 'perdido'
        if orden.dcasa_za_cerrada_en:
            return {'ya_estaba': True, 'cerrado': False, 'descartado': descartado, 'orden_id': orden.id,
                    'entrega': caso.entrega_id}
        if orden.dcasa_za_caso_id and orden.dcasa_za_caso_id != caso:
            raise UserError(self.env._('La venta %s es de otro caso de la Zona.', orden.name))
        if not caso._za_es_del_cliente(orden):
            raise UserError(self.env._('La venta %(orden)s no es de %(cliente)s: no se le puede cerrar a ese caso.',
                                       orden=orden.name, cliente=caso.partner_id.display_name))
        primera_vez = not orden.dcasa_za_pago_visto_en
        cerro = False
        if primera_vez:
            ahora = fields.Datetime.now()
            if not orden.dcasa_za_caso_id:
                orden.write({'dcasa_za_caso_id': caso.id})
            if caso.abierto:
                cerro = bool(caso._terminar(
                    'cerrado', 'sistema', None, tipo='cierre',
                    detalle=self.env._('Se cerró la venta %s: Caja confirmó el pago.', orden.name)))
            self.env['dcasa.za.evento']._anotar(
                caso, 'venta', 'sistema',
                self.env._('La venta %s ya tiene su pago confirmado (el caso estaba descartado).', orden.name)
                if descartado else self.env._('La venta %s ya tiene su pago confirmado.', orden.name), None,
                datos={'orden_id': orden.id, 'numero': orden.name, 'cerro_el_caso': cerro, 'descartado': descartado})
            self.env['dcasa.za.ruta']._anotar(
                caso.partner_id, 'compro', ahora, caso, caso.persona_id, detalle=orden.name, orden=orden,
                canal_de_compra='web' if orden.website_id else 'chat')
            orden.write({'dcasa_za_pago_visto_en': ahora})
        entrega = caso._za_dar_la_entrega(orden, primera_vez=primera_vez)
        if entrega:
            orden.write({'dcasa_za_cerrada_en': fields.Datetime.now()})
        return {'ya_estaba': False, 'cerrado': cerro, 'descartado': descartado, 'orden_id': orden.id,
                'entrega': entrega}

    @api.model
    def _cron_reintentar_entregas(self):
        """Cada 15 minutos: las ventas pagadas a las que todavía no se les pudo dar la entrega (falló, o no había a
        quién dársela) se vuelven a intentar. Devuelve cuántas quedaron devueltas al panel de ventas."""
        pendientes = self.env['sale.order'].sudo().search([
            ('dcasa_za_pago_visto_en', '!=', False), ('dcasa_za_cerrada_en', '=', False),
            ('dcasa_za_caso_id', '!=', False), ('state', 'in', ('sale', 'done'))], limit=50)
        devueltas = 0
        for orden in pendientes:
            try:
                with self.env.cr.savepoint():
                    resultado = orden.dcasa_za_caso_id._al_cerrarse_la_venta(orden)
                    devueltas += 1 if resultado['entrega'] and not resultado['ya_estaba'] else 0
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — una venta rara no frena a las demás
                _logger.exception('Zona de Ataque: no se pudo reintentar la entrega de la venta %s', orden.id)
        return devueltas

    # ------------------------------------------------------------------
    # La entrega: la vendedora, el chat y los avisos
    # ------------------------------------------------------------------

    def _za_dar_la_entrega(self, orden, primera_vez=True):
        """Le da la entrega a una vendedora (el reparto parejo de siempre). Nunca falla: si algo se tuerce queda dicho
        en el registro, se le avisa a Gerencia (una sola vez) y la venta se queda sin devolver: un cron la reintenta.
        Devuelve la vendedora (``res.users``, vacía si no hubo)."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                return self._za_dar_la_entrega_a(orden, primera_vez=primera_vez)
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — la entrega no puede deshacer el cierre ni el pago
            _logger.exception('Zona de Ataque: no se pudo dar la entrega de la venta %s', orden.id)
            if primera_vez:
                self._za_avisar_sin_entrega(orden)
            return self.env['res.users']

    def _za_avisar_sin_entrega(self, orden):
        """A Gerencia: la venta ya está pagada y ninguna vendedora puede tomar la entrega (aviso tras el commit)."""
        self.ensure_one()
        self._za_avisar_despues(self.env['dcasa.reparto']._gerencia_que_recibe_avisos(), self.env._(
            '⚠️ La venta %(orden)s de %(cliente)s ya está pagada, pero ninguna vendedora puede tomar la entrega. Ábrela '
            'en Ventas y ponle una vendedora para que coordine con el cliente.', orden=orden.name,
            cliente=self.partner_id.display_name))

    def _za_elegir_vendedora(self, orden):
        """``(vendedora, razón)``: la que ya tiene la entrega de este cliente (``entrega_id``) si sigue disponible o, si
        no, la del reparto PAREJO de siempre: su vendedora de siempre o quien lleva menos hoy. Solo entre las vendedoras
        DISPONIBLES (una marcada «No disponible» o fuera del reparto no recibe nada; si no hay ninguna, vacío y se le
        avisa a Gerencia: no le toca a cualquiera). Con el chat del QR del caso, el reparto lo deja anotado en su libro;
        sin chat, se elige igual con el mismo orden."""
        self.ensure_one()
        Reparto = self.env['dcasa.reparto']
        vacio = self.env['res.users']
        hoy = Reparto._hoy()
        disponibles = Reparto._disponibles(hoy)
        if self.entrega_id and self.entrega_id.active and self.entrega_id in disponibles:
            return self.entrega_id, self.env._('Ya llevaba la entrega de este cliente.')
        if not disponibles:
            return vacio, ''
        chat = self.conversacion_id.sudo()
        if chat:
            decision = chat._repartir_parejo()
            if decision.usuario:
                return decision.usuario, decision.razon
        candidatas = Reparto._con_lugar(disponibles) or disponibles
        elegida = Reparto._ordenar(candidatas, Reparto._cuentas(candidatas, hoy, hoy))[0]
        razon = self.env._('Le tocó a %s: iba parejo con las demás.', elegida.name)
        referencia = chat or self.conversacion_oficial_id.sudo()
        if referencia and Reparto._anotar(referencia, elegida, 'parejo', razon, hoy):
            elegida.dcasa_turno = max(Reparto._equipo(hoy).mapped('dcasa_turno') or [0]) + 1
        return elegida, razon

    def _za_la_venta_es_de_la_zona(self, orden):
        """¿La venta se armó en la Zona (sin vendedora, o a nombre de la persona o de un agente)? Solo a esas se les
        cambia la vendedora al cerrarlas: la venta que ya era de otra vendedora sigue siendo suya."""
        orden = orden.sudo()
        dueno = orden.user_id
        # El usuario técnico (una venta que armó un proceso del servidor) tampoco es «otra vendedora».
        return (not dueno or dueno._is_superuser() or dueno == self.persona_id or es_persona(dueno)
                or es_agente(dueno))

    def _za_dar_la_entrega_a(self, orden, primera_vez=True):
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        vendedora, razon = caso._za_elegir_vendedora(orden)
        cliente = caso.partner_id.display_name
        if not vendedora:
            if primera_vez:
                caso._za_avisar_sin_entrega(orden)
            return self.env['res.users']
        caso.write({'entrega_id': vendedora.id})
        # Una venta online de la web no cambia de dueña (su comisión no se toca) y una venta que ya era de otra
        # vendedora tampoco; las que armó la Zona quedan a nombre de quien coordina la entrega, factura incluida (la
        # meta de nómina cuenta por el vendedor de la factura).
        if not orden.dcasa_venta_online and not orden.website_id and caso._za_la_venta_es_de_la_zona(orden):
            if orden.user_id != vendedora:
                if es_persona(orden.user_id) or es_agente(orden.user_id):
                    # La entrega cambia de manos; la venta sigue siendo de quien la hizo (atribucion_propia.py).
                    orden._za_escribir_medicion(dcasa_za_vendio_id=orden.user_id.id)
                orden.write({'user_id': vendedora.id})
            facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state != 'cancel')
            facturas.filtered(lambda f: f.invoice_user_id != vendedora).write({'invoice_user_id': vendedora.id})
        chat = caso.conversacion_id.sudo()
        if chat:
            chat._poner_en_humano(usuario=vendedora)
            chat._aviso(self.env._(
                'La Zona cerró la venta %(orden)s y Caja confirmó el pago. La entrega la coordina %(quien)s por este '
                'mismo chat.', orden=orden.name, quien=vendedora.name))
            chat.estado_pendiente_de_avisar = True   # el aviso al Worker sale por su cola (no dentro del cobro)
        self.env['dcasa.za.evento']._anotar(
            caso, 'asignacion', 'sistema',
            self.env._('La entrega de %(orden)s le tocó a %(quien)s.', orden=orden.name, quien=vendedora.name),
            vendedora, datos={'entrega': True, 'orden_id': orden.id, 'razon': razon})
        orden.with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=vendedora.id,
            summary=self.env._('Coordinar la entrega de %s', cliente)[:200],
            note=self.env._('La Zona de Ataque cerró esta venta y Caja confirmó el pago. Coordina la entrega con el '
                            'cliente.'))
        caso._za_avisar_despues(vendedora, self.env._(
            '📦 Te tocó la entrega de %(cliente)s (%(orden)s). Caja ya confirmó el pago: coordina con el cliente '
            'cuándo y a dónde. Puedes escribirle por el mismo WhatsApp de seguimiento, solo para la entrega.',
            cliente=cliente, orden=orden.name))
        caso._za_avisar_despues(caso.persona_id or self.env['res.users']._za_personas()[:1], self.env._(
            '💰 Caja confirmó el pago de %(cliente)s (%(orden)s): la venta quedó cerrada y la entrega le tocó a '
            '%(quien)s.', cliente=cliente, orden=orden.name, quien=vendedora.name))
        return vendedora
