"""«Web: pago pendiente»: una compra de la tienda en línea que quedó confirmada sin que haya entrado dinero
(pedido de la dueña vía su asistente, 2026-12-11; caso real S02866 del 10 de diciembre).

Con «Pago en la tienda» Odoo confirma el pedido SOLO al volver el cliente de la página (``delivery`` confirma las
transacciones ``cash_on_delivery`` pendientes) y reserva el inventario, pero no hay factura ni cobro. Pasaba lo mismo
con un intento de TiloPay que se venció. El tablero lo contaba en «Compraron en la web y aún no se entregan» como si
fuera una compra pagada. Aquí queda UNA definición para todo el sistema:

* **Pago recibido** (la misma regla de Bodega, ``dcasa_barras``): una transacción de la tienda autorizada o hecha, o una
  factura publicada del pedido con cobro (parcial, en proceso o completo: un abono cuenta, como en Bodega).
* **Web: pago pendiente** (``dcasa_web_pago_pendiente``): pedido de la tienda en línea, confirmado, con total mayor que
  cero y SIN pago recibido. Es un campo calculado y buscable: sirve de filtro en cualquier lista y de dominio en el
  tablero.

Lo que hay aquí NO cobra, NO valida y NO registra ningún pago, ni toca la lógica de TiloPay o Yappy (solo la lee):

1. **Separar** (interruptor «Separar las compras web sin pago», encendido de fábrica porque es lo que se pidió): el
   tablero las saca de «Compraron…» y las pone aparte (``dcasa_interfaz``), con su filtro y su lista de «pago
   por validar».
2. **Aviso** cuando la tienda confirma SOLA una compra y no hay dinero: nota en el pedido, tarea de Odoo y Telegram
   (los avisos que ya existen) a Caja y Gerencia; la Zona suma a su gente (``dcasa_zona_ataque``). Si la confirma una
   persona del equipo es decisión suya y no se avisa.
3. **Vencimiento** (``Horas para cancelar una compra web sin pago``; 72 de fábrica desde el 2026-12-12, 0 = apagado):
   con horas, una tarea cada hora cancela el pedido y libera la reserva si pasaron las horas y sigue sin pago, SIN
   factura, SIN comprobante por validar, SIN posible pago, SIN intento de pago vigente y SIN entrega hecha. Deja nota
   en el pedido. Solo vence lo que la TIENDA confirmó sola (``dcasa_web_confirmada_sola``, marca hacia adelante): lo
   que confirmó una persona es decisión suya y nunca se cancela solo.
4. **Posible pago** (``dcasa_web_posible_pago``, solo Caja): un movimiento del banco sin conciliar con el MISMO monto y
   una fecha no anterior a la compra, o un comprobante que la Zona mandó a Caja. Es una pista de lectura para que Caja
   mire y apruebe con las pantallas de siempre; el sistema no concilia ni cobra solo.

Un error de todo esto NUNCA frena una venta ni un pago: lo que escribe va en un savepoint y cada pedido del
vencimiento va en el suyo.
"""
import logging
from datetime import timedelta

import pytz

from odoo import SUPERUSER_ID, api, fields, models
from odoo.fields import Domain

from .pago_web_cifras import HORAS_SIN_PAGO_DE_FABRICA, PARAMETRO_HORAS

_logger = logging.getLogger(__name__)

PARAMETRO_SEPARAR = 'website_dcasa.web_pago_pendiente'
ETIQUETA = 'Web: pago pendiente'
RESUMEN_DEL_AVISO = 'Compra web sin pago: revisa el pago'
ZONA = pytz.timezone('America/Panama')
# Quién ve el posible pago (lo mismo que el comprobante de la Zona): es un dato del banco, no de la vendedora.
GRUPOS_DE_CAJA = 'dcasa_base.group_caja,account.group_account_user,account.group_account_manager,base.group_system'
# Un intento de pago en línea (TiloPay, Yappy) sin terminar sigue «vigente» este rato: es lo que dura el intento de
# TiloPay (``VIDA_DE_UN_INTENTO``, 24 h); pasado, la clienta ya no puede pagar en esa página. Solo se LEE.
VIDA_DE_UN_INTENTO = timedelta(hours=24)
LOTE_DEL_VENCIMIENTO = 100
MAX_POSIBLES = 3


class SaleOrderPagoWeb(models.Model):
    _inherit = 'sale.order'

    dcasa_web_pago_pendiente = fields.Boolean(
        ETIQUETA, compute='_compute_dcasa_web_pago_pendiente', search='_search_dcasa_web_pago_pendiente',
        help='Compra de la tienda en línea que ya está confirmada pero NO tiene pago recibido (ni una transacción '
             'cobrada ni una factura con cobro). No cuenta como compra pagada en el tablero ni en las estadísticas.')
    dcasa_web_confirmada_sola = fields.Boolean(
        'La confirmó la tienda sola', readonly=True, copy=False, index='btree_not_null',
        help='La compra de la tienda en línea la confirmó el sistema solo (el cliente volvió de la página de pago, por '
             'ejemplo con «Pago en la tienda»), no una persona del equipo. Solo esas compras pueden vencer solas '
             'por falta de pago: lo que confirmó una persona es decisión suya y no se cancela solo. Lo marca el '
             'sistema; las compras de antes de este ajuste no lo llevan.')
    dcasa_web_posible_pago = fields.Char(
        'Posible pago', compute='_compute_dcasa_web_posible_pago', groups=GRUPOS_DE_CAJA,
        help='Una pista para Caja, no un pago: un movimiento del banco sin conciliar con el mismo monto de esta '
             'compra y una fecha no anterior a ella, o un comprobante que la Zona de Ataque ya mandó a Caja. '
             'Nadie lo concilia ni lo cobra solo: Caja mira y aprueba con las pantallas de siempre.')

    # ------------------------------------------------------------------
    # Los interruptores
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_separar_web_sin_pago(self):
        """¿Están encendidos el tablero aparte y el aviso? Sí de fábrica (sin parámetro); ``no`` (o ``0``) en el
        parámetro los apaga: todo queda como antes."""
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_SEPARAR)
        if valor in (None, False, ''):
            return True
        return str(valor).strip().lower() not in ('no', '0', 'false')

    @api.model
    def _dcasa_horas_web_sin_pago(self):
        """Horas para cancelar una compra web sin pago. Sin parámetro valen las de fábrica (72); un ``0`` guardado (o
        algo que no se entienda) = apagado."""
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_HORAS)
        if valor in (None, False):
            return HORAS_SIN_PAGO_DE_FABRICA
        try:
            return max(int(valor), 0) if valor != '' else 0
        except (TypeError, ValueError):
            return 0

    # ------------------------------------------------------------------
    # La definición: «pago recibido» y «web: pago pendiente»
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_dominio_con_pago(self):
        """Los pedidos con pago recibido: la transacción cobrada o autorizada, o la factura publicada con cobro.
        ``any!`` lee sin las reglas de acceso de quien mira: la respuesta es la misma para todos (la vendedora, que
        no ve transacciones, también la obtiene; por eso el campo se busca con una consulta hecha como
        superusuario)."""
        return (
            Domain('transaction_ids', 'any!', [('state', 'in', ('authorized', 'done'))])
            | Domain('order_line', 'any!', [('invoice_lines', 'any', [('move_id', 'any', [
                ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                ('payment_state', 'in', ('partial', 'in_payment', 'paid'))])])]))

    @api.model
    def _dcasa_dominio_con_factura(self):
        """Los pedidos con alguna factura viva (borrador o publicada; una cancelada no cuenta)."""
        return Domain('order_line', 'any!', [('invoice_lines', 'any', [('move_id', 'any', [
            ('move_type', 'in', ('out_invoice', 'out_refund')), ('state', '!=', 'cancel')])])])

    @api.model
    def _dcasa_dominio_web_sin_pago(self):
        """Compra de la tienda en línea, confirmada, con total mayor que cero y sin pago recibido."""
        return Domain([('website_id', '!=', False), ('state', '=', 'sale'), ('amount_total', '>', 0)]) \
            & ~self._dcasa_dominio_con_pago()

    @api.depends('website_id', 'state', 'amount_total', 'transaction_ids.state', 'invoice_ids.state',
                 'invoice_ids.payment_state', 'invoice_ids.move_type')
    def _compute_dcasa_web_pago_pendiente(self):
        reales = self.filtered(lambda orden: isinstance(orden.id, int))
        pendientes = set(self.sudo().search(Domain('id', 'in', reales.ids) & self._dcasa_dominio_web_sin_pago()).ids)
        for orden in self:
            orden.dcasa_web_pago_pendiente = orden.id in pendientes

    def _search_dcasa_web_pago_pendiente(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            raise NotImplementedError(self.env._('Solo se puede buscar «%s» con sí o no.', ETIQUETA))
        # Una consulta (subconsulta de SQL) hecha como superusuario: el dominio nombra campos con grupos
        # (``transaction_ids`` es de Facturación) que quien mira quizá no puede leer, y el resultado es el
        # mismo para todos.
        pendientes = self.sudo()._search(self._dcasa_dominio_web_sin_pago())
        quiere = value if operator == '=' else not value
        return [('id', 'in' if quiere else 'not in', pendientes)]

    # ------------------------------------------------------------------
    # Posible pago (solo lectura)
    # ------------------------------------------------------------------

    def _dcasa_dia_de_la_compra(self):
        self.ensure_one()
        if not self.date_order:
            return fields.Date.context_today(self)
        return pytz.utc.localize(self.date_order).astimezone(ZONA).date()

    def _dcasa_posibles_pagos(self):
        """``{id del pedido: [textos]}`` con las pistas de pago de los pedidos que siguen «Web: pago pendiente»: los
        movimientos del banco sin conciliar con el mismo monto (a los centavos) y fecha no anterior al día de la compra,
        y el comprobante que la Zona ya mandó a Caja. Solo lectura: no concilia ni valida nada."""
        pedidos = self.sudo().filtered('dcasa_web_pago_pendiente')
        pistas = {}
        if not pedidos:
            return pistas
        # sudo-contable-ok: solo para Caja y Gerencia: el resultado va a un campo con groups=GRUPOS_DE_CAJA (nadie que
        # venda lo lee) y es una pista, no un pago. No son facturas: no hay out_invoice que filtrar.
        Linea = self.env['account.bank.statement.line'].sudo()
        montos = sorted({round(orden.amount_total, 2) for orden in pedidos})
        lineas = Linea.search([('is_reconciled', '=', False), ('amount', 'in', montos)],
                              order='date desc, id desc', limit=300)
        moneda = self.env.company.currency_id
        for orden in pedidos:
            dia = orden._dcasa_dia_de_la_compra()
            coinciden = lineas.browse([
                linea.id for linea in lineas
                if moneda.compare_amounts(linea.amount, orden.amount_total) == 0 and linea.date >= dia])
            for linea in coinciden[:MAX_POSIBLES]:
                pistas.setdefault(orden.id, []).append(self.env._(
                    'Movimiento %(movimiento)s del %(fecha)s por %(monto)s',
                    movimiento=linea.payment_ref or linea.move_id.name,
                    fecha=linea.date.strftime('%d/%m/%Y'), monto=f'{linea.amount:,.2f}'))
            if len(coinciden) > MAX_POSIBLES:
                pistas[orden.id].append(self.env._('y %s más', len(coinciden) - MAX_POSIBLES))
        if 'dcasa.za.comprobante' in self.env:
            comprobantes = self.env['dcasa.za.comprobante'].sudo().search(
                [('orden_id', 'in', pedidos.ids), ('estado', '=', 'pendiente')])
            for comprobante in comprobantes:
                pistas.setdefault(comprobante.orden_id.id, []).append(self.env._('Comprobante por validar en Caja'))
        return pistas

    @api.depends('amount_total', 'date_order', 'state', 'transaction_ids.state', 'invoice_ids.payment_state')
    def _compute_dcasa_web_posible_pago(self):
        pistas = self._dcasa_posibles_pagos() if self else {}
        for orden in self:
            orden.dcasa_web_posible_pago = ' · '.join(pistas.get(orden.id, [])) or False

    # ------------------------------------------------------------------
    # Aviso cuando la tienda confirma una compra sin dinero
    # ------------------------------------------------------------------

    def _action_confirm(self):
        resultado = super()._action_confirm()
        # Lo pendiente de quien llama (escrituras y precommits) es de quien llama: un savepoint con flush=True correría
        # aquí sus precommits y este «except» se tragaría un error que no es del aviso, dejando la transacción rota
        # (InFailedSqlTransaction). Camila lo vigila: dcasa_camila test_etapa1b TestSegundaRevision (CI del 12 dic).
        self.env.flush_all()
        try:
            with self.env.cr.savepoint(flush=False):
                if self._dcasa_la_confirmo_la_tienda():
                    self.sudo().filtered(lambda o: o.website_id and not o.dcasa_web_confirmada_sola).write(
                        {'dcasa_web_confirmada_sola': True})
                self._dcasa_avisar_web_sin_pago()
        except Exception:   # noqa: BLE001 — un aviso que no sale nunca frena una venta
            _logger.exception('No se pudo avisar de una compra web sin pago.')
        return resultado

    def _dcasa_la_confirmo_la_tienda(self):
        """La confirmó la tienda sola (el cliente volvió de la página de pago) y no una persona del equipo: la misma
        regla de ``_action_confirm`` en ``sale_order.py``."""
        return not (self.env.uid != SUPERUSER_ID and self.env.user.has_group('base.group_user'))

    def _dcasa_avisar_web_sin_pago(self):
        """Nota, tarea y Telegram para Caja y Gerencia (y la Zona) cuando la tienda confirma sola una compra y no hay
        dinero. Una vez por pedido. Devuelve cuántos pedidos avisó."""
        if not self._dcasa_separar_web_sin_pago() or not self._dcasa_la_confirmo_la_tienda():
            return 0
        pedidos = self.sudo().filtered(lambda orden: orden.website_id and orden.dcasa_web_pago_pendiente)
        if not pedidos:
            return 0
        destinos = self._dcasa_destinatarios_pago_web()
        Actividad = self.env['mail.activity'].sudo()
        robot = self.env['res.users'].sudo().browse(SUPERUSER_ID).partner_id
        avisados = 0
        for orden in pedidos:
            if Actividad.search_count([('res_model', '=', 'sale.order'), ('res_id', '=', orden.id),
                                       ('summary', '=', RESUMEN_DEL_AVISO)], limit=1):
                continue
            texto = self.env._(
                '%(etiqueta)s: %(cliente)s compró %(pedido)s por $%(monto)s y todavía no hay pago. Mira si llegó su '
                'pago (banco, Yappy o comprobante) o escríbele; no se entrega hasta que esté pagado. Lo ves en '
                'Ventas › Hoy › Web: pago por validar.', etiqueta=ETIQUETA,
                cliente=orden.partner_id.display_name or '-', pedido=orden.name, monto=f'{orden.amount_total:,.2f}')
            orden.message_post(body=texto, author_id=robot.id, subtype_xmlid='mail.mt_note')
            for usuario in destinos:
                orden.with_context(mail_activity_quick_update=True).activity_schedule(
                    'mail.mail_activity_data_todo', summary=RESUMEN_DEL_AVISO, note=texto, user_id=usuario.id)
            self._dcasa_telegram_despues(destinos, texto)
            avisados += 1
        return avisados

    @api.model
    def _dcasa_destinatarios_pago_web(self):
        """A quién se le avisa: Caja y Gerencia (personas internas y activas; ni el usuario técnico ni los agentes de
        IA). Un gancho: la Zona de Ataque suma a su gente."""
        Usuarios = self.env['res.users'].sudo()
        grupos = [self.env.ref(xmlid, raise_if_not_found=False)
                  for xmlid in ('dcasa_base.group_caja', 'dcasa_base.group_gerencia')]
        personas = Usuarios
        for grupo in filter(None, grupos):
            personas |= Usuarios.search([('share', '=', False), ('active', '=', True),
                                         ('all_group_ids', 'in', grupo.ids)])
        return personas.filtered(
            lambda u: not u._is_superuser() and not (hasattr(u, '_brian_es_agente') and u._brian_es_agente()))

    @api.model
    def _dcasa_telegram_despues(self, usuarios, texto):
        """El mismo aviso por Telegram que usa el resto del sistema (``brian.telegram.enlace``), mandado DESPUÉS del
        commit y con su propia conexión: Telegram puede tardar y no debe retener la confirmación de una compra. Si el
        módulo de Brian no está o nadie tiene Telegram vinculado, no hace nada. Nunca falla. Devuelve a cuántos
        chats."""
        if 'brian.telegram.enlace' not in self.env or not usuarios or not texto:
            return 0
        try:
            chats = self.env['brian.telegram.enlace'].sudo().search(
                [('activo', '=', True), ('user_id', 'in', usuarios.ids)], limit=10).mapped('chat_id')
        except Exception:   # noqa: BLE001
            _logger.warning('Compra web sin pago: no se pudieron buscar los chats de Telegram.', exc_info=True)
            return 0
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
                            _logger.warning('Compra web sin pago: no se pudo avisar por Telegram.', exc_info=True)
            except Exception:   # noqa: BLE001
                _logger.warning('Compra web sin pago: no se pudieron mandar los avisos de Telegram.', exc_info=True)
        self.env.cr.postcommit.add(mandar)
        return len(chats)

    # ------------------------------------------------------------------
    # Vencimiento (apagado de fábrica)
    # ------------------------------------------------------------------

    def _dcasa_web_pago_en_camino(self):
        """¿Hay algo en marcha que pueda traer el dinero? Entonces el vencimiento no cancela. Solo LEE: nunca cierra ni
        valida nada.

        * un intento de pago en línea (TiloPay, Yappy…) sin terminar y todavía vigente (menos de 24 h);
        * lo que ya diga ``_dcasa_apartado_en_pausa`` (hoy, un cobro de Yappy abierto);
        * un comprobante que la Zona mandó a Caja (por validar o ya validado);
        * un posible pago (movimiento del banco con el mismo monto)."""
        self.ensure_one()
        orden = self.sudo()
        desde = fields.Datetime.now() - VIDA_DE_UN_INTENTO
        if orden.transaction_ids.filtered(
                lambda tx: tx.provider_code != 'custom' and tx.state in ('draft', 'pending', 'authorized')
                and tx.create_date and tx.create_date >= desde):
            return True
        if orden._dcasa_apartado_en_pausa():
            return True
        if 'dcasa.za.comprobante' in self.env and self.env['dcasa.za.comprobante'].sudo().search_count(
                [('orden_id', '=', orden.id), ('estado', 'in', ('pendiente', 'validado'))], limit=1):
            return True
        return bool(orden._dcasa_posibles_pagos().get(orden.id))

    @api.model
    def _dcasa_cron_cancelar_web_sin_pago(self):
        """Cada hora: si hay horas puestas (0 = apagado), cancela las compras web sin pago que pasaron esas horas y
        nadie reclamó: libera la reserva y deja una nota. Nunca cancela una con factura, con pago en curso o validado,
        con comprobante, con posible pago ni con entrega hecha. Devuelve cuántas canceló."""
        horas = self._dcasa_horas_web_sin_pago()
        if not horas:
            return 0
        limite = fields.Datetime.now() - timedelta(hours=horas)
        sin_factura = ~self._dcasa_dominio_con_factura()
        candidatas = self.sudo().search(
            self._dcasa_dominio_web_sin_pago() & sin_factura & Domain('date_order', '<=', limite)
            & Domain('dcasa_web_confirmada_sola', '=', True),
            order='date_order, id', limit=LOTE_DEL_VENCIMIENTO)
        robot = self.env['res.users'].sudo().browse(SUPERUSER_ID).partner_id
        canceladas = 0
        for orden in candidatas:
            try:
                with self.env.cr.savepoint():
                    if not orden.dcasa_web_pago_pendiente or orden._dcasa_apartado_reclamado() \
                            or orden._dcasa_web_pago_en_camino():
                        continue
                    orden._action_cancel()
                    orden.message_post(
                        author_id=robot.id, body=self.env._(
                            'Compra web cancelada: pasaron %(horas)s horas sin que llegara el pago (ni factura, ni '
                            'comprobante, ni intento de pago en curso). El inventario volvió a quedar libre. Si el '
                            'cliente paga después, reabre el pedido.', horas=horas),
                        subtype_xmlid='mail.mt_note')
                    canceladas += 1
            except Exception:   # noqa: BLE001 — un pedido con problemas no detiene a los demás
                _logger.exception('No se pudo cancelar la compra web sin pago %s', orden.name)
        if canceladas:
            _logger.info('Compras web sin pago canceladas: %s', canceladas)
        return canceladas
