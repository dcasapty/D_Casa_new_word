"""La venta atribuida a la Zona de Ataque: ``dcasa.za.atribucion`` (docs/ZONA_DE_ATAQUE.md, «Cómo se mide»).

REGLA DE LA DUEÑA (2026-12-06): una venta es de la Zona si se pagó (completa: los abonos cuentan al completar el pago)
hasta 30 DÍAS después del último mensaje de la Zona o, si nunca le escribió, desde que el cliente cayó en la zona
roja. Las devoluciones y cancelaciones se restan siempre. ``Atribucion._atribuir_factura(factura)`` lo decide cuando
una factura de cliente queda pagada (``account.move._invoice_paid_hook``) y deja la venta con su ruta, su canal y su
comisión.

* UNA fila por factura pagada (la factura es lo que tiene el monto, la fecha de cobro y las devoluciones).
* Canal de compra: ``chat`` (la cerró la Zona), ``tienda`` (la atendió una vendedora: doble atribución, a la vendedora y
  también a la Zona) o ``web`` (la comisión web de siempre NO se toca ni se divide; la Zona queda como un DATO en la
  orden).
* Cómo se sabe que es de este cliente: lo cerró la Zona, el enlace con código de la Zona (solo si el código existe), la
  misma ficha del cliente o el mismo celular.
* ``origen`` y ``forma``: si la Zona lo consiguió por su cuenta o si hizo todo el recorrido (Juan → vendedora → ventana
  perdida → zona roja → compró); el recorrido viene de ``dcasa.za.ruta``.
* La atribución NUNCA hace fallar un cobro: quien la llama la envuelve en un savepoint (ver ``atribucion_move.py``).
"""
import logging
from datetime import datetime, time, timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import UserError

from . import atribucion_reglas as AR
from . import reglas as R
from .ajustes import GRUPO_AGENTE, GRUPO_PERSONA

_logger = logging.getLogger(__name__)

MAX_POR_CORRIDA = 300
DIAS_DE_REVISION = 120


def a_centavos(valor):
    """Dólares → centavos enteros (mitad hacia arriba)."""
    return int(round(abs(valor or 0.0) * 100 + 1e-9))


class ZaAtribucion(models.Model):
    _name = 'dcasa.za.atribucion'
    _description = 'Venta atribuida a la Zona de Ataque'
    _order = 'pagada_el desc, id desc'
    _rec_name = 'name'

    name = fields.Char('Factura', readonly=True)
    move_id = fields.Many2one('account.move', 'Factura de Odoo', readonly=True, index='btree_not_null',
                              ondelete='set null')
    orden_id = fields.Many2one('sale.order', 'Pedido', readonly=True, index='btree_not_null', ondelete='set null')
    caso_id = fields.Many2one('dcasa.za.caso', 'Caso de la Zona', required=True, readonly=True, index=True,
                              ondelete='restrict')
    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    persona_id = fields.Many2one('res.users', 'Persona de la Zona', readonly=True, index='btree_not_null',
                                 ondelete='set null', help='A quien se le acredita (lo que cierra un agente cuenta '
                                                           'para la persona a quien le tocó el cliente).')
    vendedora_id = fields.Many2one(
        'res.users', 'Vendedora', readonly=True, ondelete='set null',
        help='La vendedora que atendió la venta (en tienda) o que la entregó (si la Zona la cerró): con ella se divide '
             'la '
             'comisión. Vacía si nadie más intervino.')
    origen = fields.Selection(R.ORIGENES, 'Cómo llegó el cliente', readonly=True)
    forma = fields.Selection(AR.FORMAS, 'Recorrido', compute='_compute_forma', store=True)
    canal_de_compra = fields.Selection(AR.CANALES_DE_COMPRA, 'Dónde compró', required=True, readonly=True, index=True)
    via = fields.Selection(AR.VIAS, 'Cómo supimos que es suya', readonly=True)
    pagada_el = fields.Date('Pagada el (hora de Panamá)', required=True, readonly=True, index=True)
    ultimo_mensaje_en = fields.Datetime('Último mensaje de la Zona', readonly=True)
    ancla_el = fields.Date('Desde cuándo se cuentan los 30 días', readonly=True)
    ventana_hasta = fields.Date('Valía hasta', readonly=True)
    neto_centavos = fields.Integer('Venta neta (centavos)', readonly=True, help='Sin ITBMS.')
    devuelto_centavos = fields.Integer('Devuelto (centavos)', readonly=True)
    neto_final_centavos = fields.Integer('Neta menos devoluciones (centavos)', compute='_compute_neto_final',
                                         store=True, index=True)
    neto = fields.Float('Venta neta', compute='_compute_montos', digits=(12, 2))
    devuelto = fields.Float('Devuelto', compute='_compute_montos', digits=(12, 2))
    neto_final = fields.Float('Neta menos devoluciones', compute='_compute_montos', digits=(12, 2))
    recupera_cotizacion = fields.Boolean(
        'Recuperó una cotización muerta', readonly=True, index=True,
        help='El cliente entró a la Zona con una cotización sin pagar (abierta o vencida) y terminó pagando, o el '
             'pedido '
             'pagado ya existía como cotización antes de que la Zona lo tomara.')
    estado = fields.Selection([('activa', 'Activa'), ('anulada', 'Anulada')], default='activa', required=True,
                              readonly=True, index=True)
    anulada_en = fields.Datetime(readonly=True)
    anulada_motivo = fields.Char(readonly=True)
    comision_estado = fields.Selection(AR.ESTADOS_DE_COMISION, 'Comisión', default='pendiente', readonly=True,
                                       index=True)
    calculo = fields.Json('Cómo se calculó la comisión', readonly=True,
                          help='Las cifras con que se calculó (la versión que regía al pagarse). Una devolución las '
                               'usa tal cual: lo ya acreditado no se recalcula con cifras nuevas.')
    vendedora_parte_centavos = fields.Integer(
        'Parte de la vendedora (cálculo registrado)', readonly=True,
        help='Solo informa lo que le quedaría a la vendedora al dividir: NO mueve ningún libro de la vendedora.')
    zona_comision_centavos = fields.Integer('Comisión de la Zona (centavos)', compute='_compute_libro')
    zona_bono_centavos = fields.Integer('Bono de la Zona (centavos)', compute='_compute_libro')
    zona_comision = fields.Float('Comisión de la Zona', compute='_compute_libro', digits=(12, 2))
    zona_bono = fields.Float('Bono de la Zona', compute='_compute_libro', digits=(12, 2))
    atribuida_en = fields.Datetime('Atribuida el', default=fields.Datetime.now, readonly=True, index=True)
    cobrada_en = fields.Datetime(
        'Cobro registrado el', readonly=True,
        help='Cuándo registró el sistema el cobro que completó la venta: con esa hora se miran las cifras de la '
             'comisión (las '
             'que regían entonces, nunca las de después).')
    avisada_en = fields.Datetime('Avisada a Gerencia', readonly=True,
                                 help='Cuándo salió el aviso de Telegram de esta venta (una sola vez).')

    # Una factura, una atribución ACTIVA.
    _una_activa_por_factura = models.UniqueIndex(
        "(move_id) WHERE move_id IS NOT NULL AND estado = 'activa'", 'Esa factura ya está atribuida a la Zona.')

    # ------------------------------------------------------------------
    # Calculados
    # ------------------------------------------------------------------

    @api.depends('origen')
    def _compute_forma(self):
        for venta in self:
            venta.forma = AR.forma_de_llegar(venta.origen)

    @api.depends('neto_centavos', 'devuelto_centavos', 'estado')
    def _compute_neto_final(self):
        for venta in self:
            venta.neto_final_centavos = 0 if venta.estado == 'anulada' else max(
                0, venta.neto_centavos - venta.devuelto_centavos)

    @api.depends('neto_centavos', 'devuelto_centavos', 'neto_final_centavos')
    def _compute_montos(self):
        for venta in self:
            venta.neto = venta.neto_centavos / 100.0
            venta.devuelto = venta.devuelto_centavos / 100.0
            venta.neto_final = venta.neto_final_centavos / 100.0

    def _compute_libro(self):
        asientos = self.env['dcasa.za.comision.movimiento'].sudo()
        suma = {}
        if self:
            for atribucion, componente, total in asientos._read_group(
                    [('atribucion_id', 'in', self.ids)], ['atribucion_id', 'componente'], ['centavos:sum']):
                suma[(atribucion.id, componente)] = total
        for venta in self:
            venta.zona_comision_centavos = suma.get((venta.id, 'comision'), 0)
            venta.zona_bono_centavos = suma.get((venta.id, 'bono'), 0)
            venta.zona_comision = venta.zona_comision_centavos / 100.0
            venta.zona_bono = venta.zona_bono_centavos / 100.0

    def unlink(self):
        raise UserError(self.env._('Las ventas atribuidas no se borran: si se deshizo la venta, queda anulada.'))

    # ------------------------------------------------------------------
    # Fechas de Panamá
    # ------------------------------------------------------------------

    @api.model
    def _horario(self):
        return self.env['dcasa.juan.ajustes'].obtener().horario()

    @api.model
    def _dia_local(self, momento):
        """El día (hora de Panamá) de un momento UTC."""
        return H.a_local(momento, self._horario()).date() if momento else False

    @api.model
    def _fin_del_dia(self, dia):
        """El primer instante (UTC) después de ese día de Panamá: todo lo anterior es de ese día o de antes."""
        horario = self._horario()
        return H.a_utc(datetime.combine(dia + timedelta(days=1), time.min, tzinfo=H.cargar_zona(horario.zona)))

    # ------------------------------------------------------------------
    # La factura
    # ------------------------------------------------------------------

    @api.model
    def _lo_conciliado(self, move):
        """``(pagos, notas, otros)``: lo conciliado contra la factura, en la moneda de la empresa, según CON QUIÉN se
        concilió: ``pagos`` = un pago de verdad (``account.payment`` o línea de extracto), ``notas`` = una nota de
        crédito de cliente, ``otros`` = cualquier otro asiento (un descuadre que Caja canceló, por ejemplo)."""
        move = move.sudo()
        lineas = move.line_ids.filtered(lambda linea: linea.account_id.account_type == 'asset_receivable')
        pagos = notas = otros = 0.0
        for parcial in (lineas.matched_debit_ids | lineas.matched_credit_ids):
            contra = parcial.credit_move_id if parcial.debit_move_id in lineas else parcial.debit_move_id
            asiento = contra.move_id
            if asiento == move:
                continue
            if asiento.move_type == 'out_refund':
                notas += parcial.amount
            elif asiento.origin_payment_id or asiento.statement_line_id:
                pagos += parcial.amount
            else:
                otros += parcial.amount
        return pagos, notas, otros

    @api.model
    def _hay_pago_real(self, move):
        """¿La factura está pagada de verdad? No basta lo que diga ``payment_state`` (un campo que alguien con permiso
        sobre su propia factura podría escribir a mano): tiene que haber un pago REAL conciliado (``account.payment`` o
        extracto, no una nota de crédito) y lo conciliado (pagos, notas de crédito y descuadres) tiene que cubrir el
        total, con el saldo de la factura por debajo de su total."""
        move = move.sudo()
        if move.currency_id.compare_amounts(move.amount_residual, move.amount_total) >= 0:
            return False   # a la factura no se le ha pagado nada
        pagos, notas, otros = self._lo_conciliado(move)
        moneda = move.company_currency_id
        return pagos > 0 and moneda.compare_amounts(pagos + notas + otros, abs(move.amount_total_signed)) >= 0

    @api.model
    def _factura_pagada(self, move):
        """Una factura de cliente publicada y pagada por completo con un pago REAL (los abonos cuentan al completar el
        pago); las que se cargaron del sistema anterior no."""
        return (move.move_type == 'out_invoice' and move.state == 'posted' and not move.dcasa_historica
                and move.payment_state in ('paid', 'in_payment') and self._hay_pago_real(move))

    @api.model
    def _dia_de_cobro(self, move):
        """El día (de Panamá, como lo anota Caja) en que la factura quedó pagada completa."""
        dias, _notas = self.env['account.move'].sudo()._dcasa_dias_de_cobro_de(move)
        return dias.get(move.id) or fields.Date.context_today(self)

    @api.model
    def _ordenes_de(self, move):
        return move.sudo().line_ids.sale_line_ids.order_id

    @api.model
    def _es_web(self, move):
        """¿Es una venta del sitio web (la definición única de ``dcasa_base``)? Más de la mitad de la factura (sin
        ITBMS) viene de pedidos online, de los que ninguna vendedora llevó."""
        try:
            return move.sudo()._dcasa_factor_online().get(move.id, 0.0) > 0.5
        except Exception:   # noqa: BLE001 — sin esa medida, la venta se trata como no online
            _logger.exception('Zona de Ataque: no se pudo medir si la factura %s es online.', move.id)
            return False

    # ------------------------------------------------------------------
    # De quién es
    # ------------------------------------------------------------------

    @api.model
    def _celulares_de(self, partners):
        """Los celulares (ocho dígitos de Panamá) de unas fichas."""
        from odoo.addons.dcasa_socios.models import reglas as RS  # noqa: PLC0415 — solo hace falta aquí
        cels = set()
        for partner in partners.sudo():
            movil = partner['mobile'] if 'mobile' in partner._fields else ''
            for valor in (partner.dcasa_celular, partner.phone, movil):
                normal = RS.celular_normal(valor)
                if normal and RS.celular_valido(normal):
                    cels.add(normal)
        return cels

    @api.model
    def _casos_candidatos(self, move, ordenes):
        """``[(caso, via)]``: los casos de la Zona a los que esta venta podría pertenecer, sin mirar todavía la
        ventana de 30 días."""
        Caso = self.env['dcasa.za.caso'].sudo()
        cliente = move.sudo().commercial_partner_id
        vistos = {}

        def sumar(casos, via):
            for caso in casos:
                actual = vistos.get(caso.id)
                if actual is None or AR.PRIORIDAD_DE_LA_VIA[via] < AR.PRIORIDAD_DE_LA_VIA[actual[1]]:
                    vistos[caso.id] = (caso, via)

        # «La cerró la Zona» solo vale si el caso es del MISMO cliente de la venta: la marca del pedido no basta
        # (alguien con permiso sobre su pedido podría ponerle el caso de otro cliente a mano).
        duenos = cliente | ordenes.sudo().partner_id.commercial_partner_id
        sumar(ordenes.sudo().dcasa_za_caso_id.filtered(
            lambda caso: caso.partner_id.commercial_partner_id in duenos), 'cierre')
        codigos = [c for c in ordenes.sudo().mapped('dcasa_za_codigo') if c]
        if codigos:
            sumar(Caso.search([('codigo_enlace', 'in', codigos)]), 'codigo')
        fichas = cliente | cliente.child_ids | move.sudo().partner_id | ordenes.sudo().partner_id
        casos_ficha = Caso.search([('partner_id', 'in', fichas.ids)])
        sumar(casos_ficha, 'cliente')
        cels = self._celulares_de(fichas)
        if cels:
            Partner = self.env['res.partner'].sudo().with_context(active_test=False)
            iguales = Partner.search(['|', ('dcasa_telefono_digitos', 'in', list(cels)),
                                      ('dcasa_celular', 'in', list(cels))])
            sumar(Caso.search([('partner_id', 'in', iguales.ids)]), 'celular')
        return list(vistos.values())

    @api.model
    def _usuarios_de_la_zona(self):
        """Quienes escriben por la Zona: las personas y los agentes (también los que ya se fueron: lo que escribieron
        sigue contando)."""
        grupos = self.env.ref(GRUPO_PERSONA) | self.env.ref(GRUPO_AGENTE)
        Usuario = self.env['res.users'].sudo().with_context(active_test=False)
        return Usuario.search([('all_group_ids', 'in', grupos.ids)])

    @api.model
    def _ultimo_mensaje_de_la_zona(self, caso, antes_de):
        """El último mensaje de la Zona que RENUEVA los 30 días: el que le mandó al cliente por el QR (una persona, un
        agente o Juan en modo Zona) desde el pase y antes de ``antes_de`` (UTC), con la condición de que dependiera de
        una respuesta del cliente (ver ``AR.ultimo_que_renueva``). Lo que escriben las vendedoras (la factura, la
        entrega) no cuenta."""
        chat = caso.conversacion_id.sudo()
        eventos = []
        if chat:
            zona = self._usuarios_de_la_zona() | caso.persona_id
            mensajes = self.env['dcasa.mensaje'].sudo().search([
                ('conversacion_id', '=', chat.id), ('tipo', '=', 'mensaje'), ('ts', '>=', caso.pasado_en),
                ('ts', '<', antes_de), '|',
                '&', ('direccion', '=', 'entrante'), ('autor', '=', 'cliente'),
                '&', '&', ('direccion', '=', 'saliente'), ('estado_envio', '=', 'enviado'),
                '|', ('autor', '=', 'bot'), ('usuario_id', 'in', zona.ids)], order='ts, id')
            eventos = [(m.ts, 'cliente' if m.autor == 'cliente' else 'zona') for m in mensajes]
        # Un caso al que solo se le mandaron plantillas (por el oficial) no tiene chat del QR: igual cuentan.
        eventos += self._plantillas_de_la_zona(caso, antes_de)
        if not eventos:
            return False
        eventos.sort(key=lambda evento: evento[0])
        return AR.ultimo_que_renueva(eventos) or False

    @api.model
    def _plantillas_de_la_zona(self, caso, antes_de):
        """``[(momento, 'zona')]``: las plantillas del WhatsApp oficial que salieron (piloto de la API oficial,
        2026-12-11) desde el pase y antes de ``antes_de``. Van por el chat OFICIAL del caso, no por el del QR, y son
        un mensaje de la Zona como cualquier otro: una venta pagada hasta 30 días después de una plantilla es de la
        Zona (decisión de la dueña, 2026-12-11)."""
        oficial = caso.conversacion_oficial_id.sudo()
        if not oficial:
            return []
        try:
            with self.env.cr.savepoint():
                plantillas = self.env['dcasa.mensaje'].sudo().search([
                    ('conversacion_id', '=', oficial.id), ('plantilla_id', '!=', False),
                    ('estado_envio', '=', 'enviado'), ('ts', '>=', caso.pasado_en), ('ts', '<', antes_de)])
                return [(mensaje.ts, 'zona') for mensaje in plantillas]
        except Exception:   # noqa: BLE001 — un extra: sin él la atribución sigue como antes
            _logger.exception('Zona de Ataque: no se pudieron leer las plantillas del caso %s.', caso.id)
            return []

    @api.model
    def _ventana_de(self, caso, dia_de_pago, ordenes):
        """``(vale, datos)``: ¿esta venta pagada ``dia_de_pago`` cae dentro de los 30 días del caso? ``datos``: el
        último mensaje, el ancla y hasta cuándo valía."""
        caso = caso.sudo()
        dia_pase = self._dia_local(caso.pasado_en)
        ultimo = self._ultimo_mensaje_de_la_zona(caso, self._fin_del_dia(dia_de_pago))
        cerradas = ordenes.sudo().filtered(lambda o: o.dcasa_za_caso_id == caso and o.date_order)
        dia_cierre = max((self._dia_local(o.date_order) for o in cerradas), default=False)
        if dia_cierre and dia_cierre > dia_de_pago:
            dia_cierre = False   # el cierre que viene después del cobro no extiende nada
        vale, ancla, hasta = AR.ventana(dia_de_pago, dia_pase, self._dia_local(ultimo) if ultimo else None, dia_cierre)
        return vale, {'ultimo_mensaje_en': ultimo or False, 'ancla_el': ancla, 'ventana_hasta': hasta}

    @api.model
    def _persona_de(self, caso):
        """A quién se le acredita: a quien le tocó el cliente por turno; si ya no está, a quien le escribió; si no, a
        ninguna (la venta queda atribuida y la comisión, «sin persona»)."""
        caso = caso.sudo()
        if caso.persona_id:
            return caso.persona_id
        evento = self.env['dcasa.za.evento'].sudo().search([
            ('caso_id', '=', caso.id), ('tipo', 'in', ('mensaje', 'primer_mensaje')), ('usuario_id', '!=', False),
            ('usuario_id', 'in', self._usuarios_de_la_zona().ids)], order='id desc', limit=1)
        return evento.usuario_id

    @api.model
    def _vendedora_de(self, caso, move, ordenes, canal, persona):
        """La vendedora con quien se divide: en tienda, la que atendió; en el chat, la que entregó. Nunca la propia
        persona de la Zona (si ella misma facturó, no hay con quién dividir), ni Juan, ni un agente."""
        if canal == 'web':
            return self.env['res.users']
        juan = self.env.ref('dcasa_conversaciones.user_juan', raise_if_not_found=False)
        zona = self._usuarios_de_la_zona() | persona
        candidatas = [caso.sudo().entrega_id] if canal == 'chat' else [move.sudo().invoice_user_id,
                                                                       *ordenes.sudo().mapped('user_id')]
        for usuario in candidatas:
            if usuario and usuario.active and not usuario.share and usuario not in zona and usuario != juan:
                return usuario
        return self.env['res.users']

    # ------------------------------------------------------------------
    # Atribuir
    # ------------------------------------------------------------------

    @api.model
    def _momento_del_cobro(self, move):
        """Cuándo registró el sistema el último cobro de la factura (para la atribución que llega tarde, la que hace
        el cron). Los cobros son los asientos de pago (no las notas de crédito)."""
        parciales = self.env['account.partial.reconcile'].sudo().search(
            ['|', ('debit_move_id.move_id', '=', move.id), ('credit_move_id.move_id', '=', move.id)])
        cobros = parciales.filtered(lambda p: 'entry' in (p.debit_move_id.move_id.move_type,
                                                          p.credit_move_id.move_id.move_type))
        return max(cobros.mapped('create_date'), default=False) or fields.Datetime.now()

    @api.model
    def _atribuir_factura(self, move, en_vivo=True):
        """Atribuye la factura pagada a la Zona si cae dentro de la regla de los 30 días de algún caso. Idempotente.
        Devuelve la atribución (vacía si no es de la Zona). Corre con sudo: quien llama ya la envolvió en un savepoint.
        ``en_vivo``: se atribuye en el momento del cobro (el cron, que llega tarde, lo pone en falso)."""
        move = move.sudo()
        if not self._factura_pagada(move):
            return self.browse()
        existente = self.sudo().search([('move_id', '=', move.id), ('estado', '=', 'activa')], limit=1)
        if existente:
            return existente
        neto = a_centavos(move.amount_untaxed_signed)
        if neto <= 0 or self._devuelto_de(move, neto) >= neto:   # una venta devuelta por completo no es una venta
            return self.browse()
        ordenes = self._ordenes_de(move)
        dia_de_pago = self._dia_de_cobro(move)
        validos = []
        for caso, via in self._casos_candidatos(move, ordenes):
            vale, datos = self._ventana_de(caso, dia_de_pago, ordenes)
            if vale:
                validos.append((caso.id, via, caso.pasado_en, datos))
        elegido = AR.elegir([(c[0], c[1], c[2]) for c in validos])
        if not elegido:
            return self.browse()
        caso = self.env['dcasa.za.caso'].sudo().browse(elegido[0])
        via = elegido[1]
        datos = next(c[3] for c in validos if c[0] == caso.id)
        es_web = self._es_web(move)
        cerrada = bool(ordenes.filtered(lambda o: o.dcasa_za_canal_de_compra == 'chat'
                                        or (o.dcasa_za_caso_id and not o.dcasa_za_canal_de_compra)))
        canal = AR.canal_de_compra(es_web=es_web, cerrada_por_la_zona=cerrada)
        persona = self._persona_de(caso)
        vendedora = self._vendedora_de(caso, move, ordenes, canal, persona)
        # Un cliente propio de la Zona no «recupera» nada: lo que ya estaba cotizado con una vendedora no es una
        # cotización muerta de la Zona.
        recupera = caso.origen != 'propio' and (caso.motivo_ingreso == 'cotizacion' or any(
            o.create_date and o.create_date < caso.pasado_en for o in ordenes))
        atribucion = self.sudo().create({
            'name': move.name, 'move_id': move.id, 'orden_id': ordenes[:1].id or False, 'caso_id': caso.id,
            'partner_id': move.commercial_partner_id.id, 'persona_id': persona.id or False,
            'vendedora_id': vendedora.id or False, 'origen': caso.origen, 'canal_de_compra': canal, 'via': via,
            'pagada_el': dia_de_pago, 'neto_centavos': neto, 'recupera_cotizacion': recupera,
            'cobrada_en': fields.Datetime.now() if en_vivo else self._momento_del_cobro(move),
            'devuelto_centavos': self._devuelto_de(move, neto), **datos})
        atribucion._anotar_la_venta(ordenes, move)
        atribucion._calcular_comision_segura()
        atribucion._pedir_el_aviso()
        return atribucion

    @api.model
    def _devuelto_de(self, move, neto):
        """Lo que las notas de crédito publicadas de la factura ya devolvieron (sin ITBMS), sin pasar de lo vendido.
        Cuentan las notas hechas desde la factura («Revertir») por completo y las notas SUELTAS (sin
        ``reversed_entry_id``) en la proporción en que se conciliaron contra esta factura."""
        move = move.sudo()
        notas = {}
        for nota in move.reversal_move_ids.filtered(lambda n: n.state == 'posted' and n.move_type == 'out_refund'):
            notas[nota.id] = (nota, 1.0)
        lineas = move.line_ids.filtered(lambda linea: linea.account_id.account_type == 'asset_receivable')
        conciliado = {}
        for parcial in (lineas.matched_debit_ids | lineas.matched_credit_ids):
            contra = parcial.credit_move_id if parcial.debit_move_id in lineas else parcial.debit_move_id
            nota = contra.move_id
            if nota.move_type == 'out_refund' and nota.state == 'posted' and nota.id not in notas:
                conciliado[nota] = conciliado.get(nota, 0.0) + parcial.amount
        for nota, monto in conciliado.items():
            total = abs(nota.amount_total_signed)
            notas[nota.id] = (nota, min(1.0, monto / total) if total else 0.0)
        devuelto = sum(a_centavos(nota.amount_untaxed_signed * parte) for nota, parte in notas.values())
        return min(neto, devuelto)

    def _seguro(self, que, hacer):
        """Cada cosa que se anota de una venta va aparte: si una falla (una orden bloqueada, un caso raro), las demás y
        la atribución misma se quedan."""
        try:
            with self.env.cr.savepoint():
                return hacer()
        except Exception:   # noqa: BLE001 — lo que se anota alrededor de la venta nunca la pierde
            _logger.exception('Zona de Ataque: falló «%s» en la venta atribuida %s', que, self.id)
            return None

    def _anotar_la_venta(self, ordenes, move):
        """La ruta del cliente («compró»), el libro de la Zona y el dato en la orden. No cierra el caso: eso lo hacen el
        cierre de la Zona (con el primer pago de lo que ella cerró) y el mantenimiento (al ganarse la oportunidad)."""
        self.ensure_one()
        caso, partner = self.caso_id.sudo(), self.partner_id.sudo()
        persona = self.persona_id
        canal = dict(AR.CANALES_DE_COMPRA)[self.canal_de_compra].lower()
        Ruta = self.env['dcasa.za.ruta'].sudo()

        def la_ruta():
            # Lo que la Zona cerró ya lo anotó el cierre con el primer pago («Compró» una sola vez por pedido); aquí se
            # anota lo que compró por su lado (tienda, sitio web o el mismo cliente por otra vía).
            if not ordenes.filtered(lambda o: o.dcasa_za_caso_id == caso):
                Ruta._anotar(partner, 'compro', None, caso, persona, detalle=move.name, orden=ordenes[:1],
                             canal_de_compra=self.canal_de_compra)

        def el_libro():
            self.env['dcasa.za.evento']._anotar(
                caso, 'nota', 'sistema', self.env._('Venta pagada completa %(factura)s (%(canal)s): $%(monto)s.',
                                                    factura=move.name, canal=canal,
                                                    monto=f'{self.neto_centavos / 100:,.2f}'),
                persona, datos={'atribucion_id': self.id, 'factura': move.name, 'canal': self.canal_de_compra,
                                'via': self.via, 'neto_centavos': self.neto_centavos})

        def el_dato():
            # Solo un DATO en la orden. Nunca ``dcasa_za_caso_id``: esa marca es de «la cerró la Zona» y dispara la
            # entrega.
            ordenes.sudo()._za_escribir_medicion(dcasa_za_atribuida_caso_id=caso.id,
                                                 dcasa_za_canal_de_compra=self.canal_de_compra)
        self._seguro('anotar «Compró» en la ruta', la_ruta)
        self._seguro('anotar la venta en el libro de la Zona', el_libro)
        self._seguro('dejar el dato en la orden', el_dato)

    # ------------------------------------------------------------------
    # Devoluciones y anulaciones: siempre restan
    # ------------------------------------------------------------------

    def _sincronizar_devoluciones(self):
        """Pone al día lo devuelto de cada atribución activa con las notas de crédito publicadas (idempotente). Una
        devolución total la anula; una parcial baja lo vendido y lo que se le acreditó a la Zona. Devuelve cuántas
        cambió."""
        cambiadas = 0
        for venta in self.sudo().filtered(lambda v: v.estado == 'activa' and v.move_id):
            devuelto = self._devuelto_de(venta.move_id, venta.neto_centavos)
            if devuelto == venta.devuelto_centavos:
                continue
            cambiadas += 1
            if devuelto >= venta.neto_centavos:
                venta.write({'devuelto_centavos': devuelto})
                venta._anular(self.env._('Devolución total de la factura %s.', venta.name))
                continue
            venta.write({'devuelto_centavos': devuelto})
            venta._ajustar_comision(self.env._('Devolución parcial de la factura %s.', venta.name))
        return cambiadas

    def _anular(self, motivo):
        """La venta se deshizo (devolución total, factura a borrador o cancelada, pago revertido): deja de contar y se
        le quita a la Zona lo acreditado con asientos contrarios. No se borra nada."""
        for venta in self.sudo().filtered(lambda v: v.estado == 'activa'):
            venta.write({'estado': 'anulada', 'anulada_en': fields.Datetime.now(), 'anulada_motivo': motivo[:200]})
            venta._ajustar_comision(motivo, anulada=True)
            venta.write({'comision_estado': 'anulada'})
            self.env['dcasa.za.evento']._anotar(venta.caso_id, 'nota', 'sistema', self.env._(
                'La venta %(factura)s dejó de contar: %(motivo)s', factura=venta.name, motivo=motivo), None,
                datos={'atribucion_id': venta.id})

    @api.model
    def _revisar_pagos(self):
        """Una venta cuya factura dejó de estar pagada (un pago revertido o desconciliado) sin nota de crédito, o que
        ya no existe, se anula. Es la red que atrapa lo que ningún evento avisó."""
        desde = fields.Datetime.now() - timedelta(days=DIAS_DE_REVISION)
        ventas = self.sudo().search([('estado', '=', 'activa'), ('atribuida_en', '>=', desde)])
        anuladas = 0
        for venta in ventas:
            try:
                with self.env.cr.savepoint():
                    if not venta.move_id:
                        venta._anular(self.env._('La factura ya no existe.'))
                    elif not self._factura_pagada(venta.move_id):
                        venta._anular(self.env._('La factura %s ya no está pagada.', venta.name))
                    else:
                        continue
                    anuladas += 1
            except Exception:   # noqa: BLE001 — una venta rara no frena a las demás
                _logger.exception('Zona de Ataque: no pude revisar la venta atribuida %s', venta.id)
        return anuladas

    # ------------------------------------------------------------------
    # El mantenimiento (cron): lo que ningún evento alcanzó a atribuir
    # ------------------------------------------------------------------

    @api.model
    def _atribuir_pendientes(self):
        """Facturas pagadas de clientes con caso que no quedaron atribuidas (el gancho de pago no corrió o falló).
        Devuelve cuántas atribuyó."""
        Caso = self.env['dcasa.za.caso'].sudo()
        desde = fields.Datetime.now() - timedelta(days=365)
        casos = Caso.search([('pasado_en', '>=', desde)])
        if not casos:
            return 0
        clientes = casos.partner_id.commercial_partner_id
        dia_minimo = self._dia_local(min(casos.mapped('pasado_en')))
        Move = self.env['account.move'].sudo()
        # Con cualquier atribución (también anulada): una devolución total no se vuelve a atribuir sola.
        atribuidas = self.sudo().search([('move_id', '!=', False)]).move_id
        facturas = Move.search([
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
            ('payment_state', 'in', ('paid', 'in_payment')),
            ('commercial_partner_id', 'in', clientes.ids), ('invoice_date', '>=', dia_minimo),
            ('dcasa_historica', '=', False), ('id', 'not in', atribuidas.ids)], order='id', limit=MAX_POR_CORRIDA)
        hechas = 0
        for move in facturas:
            try:
                with self.env.cr.savepoint():
                    hechas += 1 if self._atribuir_factura(move, en_vivo=False) else 0
            except Exception:   # noqa: BLE001 — una factura rara no frena a las demás
                _logger.exception('Zona de Ataque: no pude atribuir la factura %s', move.id)
        return hechas

    @api.model
    def _cron_medicion(self):
        """Cada media hora: atribuye lo que faltó, pone al día devoluciones y pagos revertidos, calcula lo que quedó por
        calcular y manda los avisos de Telegram que faltan. Cada paso por separado: uno que falle no frena a los
        demás."""
        resumen = {}
        pasos = (('atribuidas', self._atribuir_pendientes), ('devoluciones', self._devoluciones_del_periodo),
                 ('anuladas', self._revisar_pagos), ('calculadas', self._calcular_pendientes),
                 ('avisos', self._enviar_avisos_pendientes))
        for nombre, paso in pasos:
            try:
                with self.env.cr.savepoint():
                    resumen[nombre] = paso()
            except Exception:   # noqa: BLE001
                _logger.exception('Zona de Ataque: falló el paso «%s» de la medición.', nombre)
                resumen[nombre] = None
        return resumen

    @api.model
    def _devoluciones_del_periodo(self):
        desde = fields.Datetime.now() - timedelta(days=DIAS_DE_REVISION)
        ventas = self.sudo().search([('estado', '=', 'activa'), ('atribuida_en', '>=', desde)])
        return ventas._sincronizar_devoluciones()
