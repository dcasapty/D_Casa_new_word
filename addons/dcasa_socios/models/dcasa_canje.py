import calendar
import logging
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from . import reglas as R
from .dcasa_compra import TZ_PANAMA
from .seguridad_dinero import APLICANDO_PREMIO, PREMIO_A_CARGO_DE_QUIEN_LLAMA, con_permiso, tiene_permiso

_logger = logging.getLogger(__name__)
# Quién recibe los avisos del programa (los mismos que ajustan puntos): Ventas administrador = Gerencia.
GRUPO_GERENCIA = 'sales_team.group_sale_manager'

ESTADOS_CANJE = [
    ('solicitado', 'Pendiente de entregar'),
    ('entregado', 'Entregado'),
    ('vencido', 'Vencido'),
    ('cancelado', 'Cancelado'),
]


class DcasaPremio(models.Model):
    """El catálogo de premios. Vive en la base (no en puntos.json) porque es
    inventario: Marcial lo cambia con la temporada sin abrir un pull request."""

    _name = 'dcasa.premio'
    _description = 'Premio del programa de socios'
    _order = 'sequence, puntos, id'

    name = fields.Char(string='Premio', required=True)
    descripcion = fields.Char()
    tipo = fields.Selection([('descuento', 'Descuento en una compra'), ('producto', 'Producto')],
                            required=True, default='descuento',
                            help='Un descuento obliga a volver a comprar; un producto se entrega y ya.')
    puntos = fields.Integer(required=True)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    valor = fields.Monetary(help='Lo que el socio cree que recibe (el importe del descuento).')
    costo = fields.Monetary(help='Lo que de verdad le cuesta a D’CASA. Es lo que responde '
                                 '«¿cuánto nos ha costado el programa?».')
    stock_limitado = fields.Boolean(string='Stock limitado')
    stock = fields.Integer(help='Cuántos quedan. En 0 deja de ofrecerse solo.')
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    image_512 = fields.Image(max_width=512, max_height=512)
    product_id = fields.Many2one(
        'product.product', string='Producto que se entrega', ondelete='set null',
        help='Para un premio de producto: qué sale del inventario al entregarlo (informativo).')
    cantidad = fields.Integer(default=1, help='Cuántas unidades del producto entrega el premio.')
    libre = fields.Boolean(
        string='Descuento libre (tienda web)', readonly=True,
        help='El premio técnico del modo «todo» de puntos en el carrito: el socio elige cuántos puntos usa y '
             'el descuento sale de puntos.json (canje.puntosPorDolar). No aparece en el catálogo.')

    _puntos_positivos = models.Constraint('CHECK(puntos > 0)', 'Un premio cuesta más de cero puntos.')
    _importes = models.Constraint('CHECK(valor >= 0 AND costo >= 0 AND stock >= 0)',
                                  'Los importes y el stock no pueden ser negativos.')
    _cantidad_positiva = models.Constraint('CHECK(cantidad > 0)', 'Un premio entrega al menos una unidad.')

    @api.model
    def _crear_ejemplo_almohadas(self, nombre, puntos, codigo_producto, cantidad):
        """Premio de EJEMPLO pedido por la dueña (03/10/2026). Las cifras vienen de premios_data.xml
        (el catálogo vive en datos, no en el código). Se liga al producto ``codigo_producto`` del
        inventario anterior si ya está en la base; si no, el premio se crea sin producto. Gerencia lo
        edita o lo archiva; se crea UNA sola vez (si lo borran, no vuelve en la siguiente actualización).

        Valor y costo no se inventan: salen del precio y del costo del producto; sin producto, 0.
        """
        Param = self.env['ir.config_parameter'].sudo()
        if Param.get_param('dcasa_socios.ejemplo_almohadas_creado'):
            return self.browse()
        producto = self.env['product.product'].sudo().search([('default_code', '=', codigo_producto)], limit=1)
        valores = {
            'name': nombre,
            'descripcion': producto.name or False,  # lo lee el socio: nada de notas internas
            'tipo': 'producto',
            'puntos': puntos,
            'product_id': producto.id,
            'cantidad': cantidad,
            'valor': producto.lst_price * cantidad if producto else 0,
            'costo': producto.standard_price * cantidad if producto else 0,
            'sequence': 20,
        }
        if producto.image_512:
            valores['image_512'] = producto.image_512
        premio = self.sudo().create(valores)
        self.env['ir.model.data'].sudo().create({
            'module': 'dcasa_socios', 'name': 'premio_ejemplo_almohadas', 'model': self._name,
            'res_id': premio.id, 'noupdate': True,
        })
        Param.set_param('dcasa_socios.ejemplo_almohadas_creado', '1')
        return premio

    def _disponible(self):
        self.ensure_one()
        return self.active and (not self.stock_limitado or self.stock > 0)

    def _costo_efectivo(self):
        """Lo que de verdad le cuesta a D'CASA cada vez que se canjea. Un descuento cuesta lo que descuenta (``valor``):
        el ``costo`` de la ficha arranca en 0 y, si nadie lo llena, el programa regalaba el descuento sin que ninguna
        cuenta ni aviso lo notara (revisión adversarial, 2026-12-04). Un producto cuesta su ``costo``."""
        self.ensure_one()
        return max(self.costo, self.valor) if self.tipo == 'descuento' else self.costo

    @api.model
    def _catalogo(self, tipo=None):
        """Los premios que se enseñan al socio (en /socios/premios y en el carrito): disponibles y del catálogo
        que edita Gerencia. El premio técnico del canje libre nunca sale aquí."""
        dominio = [('libre', '=', False)]
        if tipo:
            dominio.append(('tipo', '=', tipo))
        return self.sudo().search(dominio).filtered(lambda p: p._disponible())


class DcasaCanje(models.Model):
    """Un premio pedido. Los puntos salen AL PEDIR, como una reserva: si salieran
    al entregar, con saldo para uno se podrían pedir tres. Si el código vence o se
    cancela, un asiento contrario devuelve los puntos enteros."""

    _name = 'dcasa.canje'
    _description = 'Canje de puntos'
    _order = 'solicitado_en desc, id desc'
    _rec_name = 'codigo'

    codigo = fields.Char(required=True, readonly=True, index=True, copy=False)
    partner_id = fields.Many2one('res.partner', string='Socio', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    premio_id = fields.Many2one('dcasa.premio', required=True, readonly=True, ondelete='restrict')
    # Lo que se le prometió queda congelado aunque el catálogo cambie mañana.
    premio_nombre = fields.Char(string='Nombre del premio', required=True, readonly=True)
    premio_tipo = fields.Selection(related='premio_id.tipo', store=True)
    puntos = fields.Integer(required=True, readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True, default=lambda self: self.env.company.currency_id)
    valor = fields.Monetary(readonly=True)
    costo = fields.Monetary(readonly=True)
    estado = fields.Selection(ESTADOS_CANJE, required=True, readonly=True, default='solicitado', index=True)
    origen = fields.Selection([('app', 'App del socio'), ('web', 'Carrito de la tienda web')],
                              required=True, readonly=True, default='app')
    # index: la lista de canjes se ordena por aquí (_order); sin índice, cada página ordena la tabla entera.
    solicitado_en = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now, index=True)
    expira_en = fields.Datetime(string='Vence', required=True, readonly=True)
    entregado_en = fields.Datetime(readonly=True)
    entregado_por = fields.Char(readonly=True)
    sale_order_id = fields.Many2one('sale.order', string='Cobrado en la venta', readonly=True,
                                    index='btree_not_null')
    cerrado_en = fields.Datetime(readonly=True)
    cerrado_motivo = fields.Char(readonly=True)

    _codigo_unico = models.Constraint('UNIQUE(codigo)', 'Ese código de canje ya existe.')

    # ------------------------------------------------------------------------
    # Pedir
    # ------------------------------------------------------------------------

    @api.model
    def _pedir(self, partner, premio, puntos=None, origen='app'):
        """El socio pide un premio: se reservan los puntos y sale un código.

        ``puntos`` solo se usa con el premio técnico del canje libre (``premio.libre``): es
        cuántos puntos quiere gastar el socio, y el descuento sale de ``canje.puntosPorDolar``.
        """
        reglas = R.cargar_reglas()
        ficha = partner.commercial_partner_id.sudo()
        premio = premio.sudo()
        if premio.libre:
            if not isinstance(puntos, int) or isinstance(puntos, bool) or puntos <= 0:
                raise UserError(self.env._('Escribe cuántos puntos quieres usar.'))
            puntos_del_premio = puntos
            valor = R.centavos_de_puntos(puntos, reglas) / 100.0
        else:
            puntos_del_premio = premio.puntos
            valor = premio.valor
        # Serializa los pedidos del mismo socio: dos toques seguidos en un móvil lento (o la app y
        # el carrito web a la vez) no pueden gastar dos veces el mismo saldo. Un SELECT ... FOR UPDATE
        # no basta: en REPEATABLE READ la segunda transacción obtiene el candado cuando la primera
        # confirma, pero sigue leyendo el saldo de su foto vieja. Escribir la fila (sin cambiar nada)
        # hace que PostgreSQL rechace la segunda por actualización concurrente y Odoo la reintenta
        # con el saldo ya descontado.
        self.env.cr.execute('UPDATE res_partner SET write_date = write_date WHERE id = %s', [ficha.id])
        ficha.invalidate_recordset(['dcasa_saldo'])  # el saldo se lee del libro DESPUÉS del candado
        if ficha.dcasa_socio_estado != 'activo':
            raise UserError(self.env._('Tu cuenta está suspendida. Escríbenos por WhatsApp y lo revisamos.'))
        if not premio._disponible():
            raise UserError(self.env._('Ese premio se agotó o ya no está disponible. Elige otro.'))
        # Solo del catálogo de socios (o el técnico del canje libre): un socio que manda a mano el id de un premio de
        # vendedores lo canjeaba con sus puntos de socio (revisión adversarial, 2026-12-04).
        if not premio.libre and premio not in self.env['dcasa.premio']._catalogo():
            raise UserError(self.env._('Ese premio no está en el catálogo de socios. Elige otro.'))
        # El mínimo de puntos.json evita descuentos en dólares de centavos; los premios de producto
        # los define Gerencia con su propio precio en puntos (decisión de la dueña, 2026-10-03:
        # «el administrador decidirá qué premios… dos almohadas por 400 puntos»).
        minimo = reglas['canje'].get('saldoMinimoParaCanjear')
        es_descuento = premio.libre or premio.tipo == 'descuento'
        if es_descuento and minimo is not None and puntos_del_premio < minimo:
            raise UserError(self.env._('El canje mínimo es de %s puntos.', R.como_puntos(minimo)))
        pendiente = self.sudo().search([('partner_id', '=', ficha.id), ('premio_id', '=', premio.id),
                                        ('estado', '=', 'solicitado')], limit=1)
        if pendiente:
            raise UserError(self.env._(
                'Ya tienes ese premio pedido (código %s). Enséñalo en la tienda antes de que venza.',
                pendiente.codigo))
        self._exigir_puntos_para_pedir(ficha, puntos_del_premio, reglas)

        ahora = fields.Datetime.now()
        for _intento in range(10):
            codigo = R.nuevo_codigo_canje()
            if not self.sudo().search_count([('codigo', '=', codigo)], limit=1):
                break
        canje = self.sudo().create({
            'codigo': codigo,
            'partner_id': ficha.id,
            'premio_id': premio.id,
            'premio_nombre': premio.name if not premio.libre else
            f'{R.como_puntos(puntos_del_premio)} puntos en la tienda web',
            'puntos': puntos_del_premio,
            'valor': valor,
            'costo': valor if premio.libre else premio._costo_efectivo(),
            'origen': origen,
            'solicitado_en': ahora,
            'expira_en': ahora + timedelta(hours=reglas['canje']['vigenciaDelCodigoHoras']),
        })
        self.env['dcasa.movimiento']._asentar(ficha, 'canje', -puntos_del_premio, 'socio', canje_id=canje.id,
                                             motivo=f'Pediste: {canje.premio_nombre}')
        if premio.stock_limitado:
            premio.stock -= 1
        return canje

    # ------------------------------------------------------------------------
    # Lo que respalda un premio pedido (auditoría 2026-12-03)
    # ------------------------------------------------------------------------

    @api.model
    def _exigir_puntos_para_pedir(self, ficha, puntos_del_premio, reglas):
        """Lo que se puede USAR: los puntos de misiones no se canjean hasta la primera compra que dé puntos
        (misiones.py, ``_dcasa_saldo_canjeable``); ``_usable_con`` añade la espera de puntos.json
        (``misiones.candado.diasDeEsperaTrasLaPrimeraCompra``), hoy apagada (null). Sin misiones, es el saldo de
        siempre."""
        saldo = ficha.dcasa_saldo
        canjeable = min(ficha._dcasa_saldo_canjeable(), self._usable_con(ficha, saldo, reglas))
        if canjeable >= puntos_del_premio:
            return
        if saldo < puntos_del_premio:
            raise UserError(self.env._('Te faltan %s puntos para ese premio.',
                                       R.como_puntos(R.faltan_para(canjeable, puntos_del_premio))))
        dias = self._espera_de_misiones(reglas)
        if dias and ficha._dcasa_compras_con_puntos():
            raise UserError(self.env._(
                'Tus puntos de misiones se pueden usar %(dias)s días después de tu primera compra que sume '
                'puntos. Hoy puedes usar %(puntos)s puntos.', dias=dias, puntos=R.como_puntos(canjeable)))
        raise UserError(self.env._(
            'Tus puntos de misiones se pueden usar después de tu primera compra que sume puntos. Hoy puedes '
            'usar %s puntos.', R.como_puntos(canjeable)))

    @api.model
    def _espera_de_misiones(self, reglas=None):
        """Los días que los puntos de misiones esperan DESPUÉS de la primera compra con puntos, o ``None`` si no hay
        espera. La cifra vive solo en puntos.json (``misiones.candado.diasDeEsperaTrasLaPrimeraCompra``) y hoy es
        ``null``: la decide la dueña; aquí no se inventa ninguna."""
        candado = ((reglas or R.cargar_reglas()).get('misiones') or {}).get('candado') or {}
        dias = candado.get('diasDeEsperaTrasLaPrimeraCompra')
        return dias if isinstance(dias, int) and not isinstance(dias, bool) and dias > 0 else None

    @api.model
    def _candado_de_misiones_abierto(self, ficha, reglas=None):
        """¿Puede usar ya sus puntos de misiones? Con una compra activa que le dio puntos y, si hay espera, cuando la
        primera de esas compras ya tiene esos días."""
        compras = ficha._dcasa_compras_con_puntos()
        if not compras:
            return False
        dias = self._espera_de_misiones(reglas)
        if not dias:
            return True
        return min(compras.mapped('registrada_en')) <= fields.Datetime.now() - timedelta(days=dias)

    @api.model
    def _usable_con(self, ficha, saldo, reglas=None):
        """Lo que la ficha podría usar si su saldo fuera ``saldo``: todo, salvo sus puntos de misiones mientras el
        candado siga cerrado. Nunca menos de cero: quien debe puntos no puede usar ninguno."""
        ficha = ficha.commercial_partner_id.sudo()
        return R.saldo_canjeable(saldo, ficha._dcasa_puntos_de_misiones(),
                                 self._candado_de_misiones_abierto(ficha, reglas))

    def _exigir_respaldo(self):
        """Antes de entregar: el premio sigue respaldado por puntos que el socio puede usar. Entre pedirlo y recogerlo
        pueden haberle anulado la compra que le daba esos puntos (o la que le abría los de misiones), o haberlo
        suspendido: entonces no se entrega. Lo normal es que ni llegue aquí: al anular una compra los premios pendientes
        que ya no alcanzan se cancelan solos (``_revisar_respaldo``)."""
        self.ensure_one()
        ficha = self.partner_id.sudo()
        if ficha.dcasa_socio_estado != 'activo':
            raise UserError(self.env._(
                '%(socio)s está suspendido en el programa: mientras lo esté no se le entregan premios (%(codigo)s).',
                socio=ficha.display_name, codigo=self.codigo))
        ficha.invalidate_recordset(['dcasa_saldo'])
        # El saldo ya tiene descontado este premio (se reservó al pedirlo): se mira lo que tendría sin él.
        if self._usable_con(ficha, ficha.dcasa_saldo + self.puntos) < self.puntos:
            raise UserError(self.env._(
                'El premio %(codigo)s ya no se puede entregar: a %(socio)s ya no le alcanzan los puntos que puede '
                'usar (se le anuló una compra, o todavía no tiene una compra que le abra sus puntos de misiones). '
                'Cancela el premio para devolverle sus puntos.', codigo=self.codigo, socio=ficha.display_name))

    @api.model
    def _revisar_respaldo(self, fichas, causa, autor):
        """Después de quitarle puntos a un socio (una compra anulada, una devolución): los premios que tenía PEDIDOS y
        ya no caben en lo que puede usar se cancelan, del más nuevo al más viejo (sus puntos vuelven con el asiento
        contrario de siempre), y se avisa a Gerencia. También se le avisa si quedó debiendo puntos o si ya había
        gastado puntos de misiones y se quedó sin una compra que los respalde: eso no se deshace solo.

        ``causa`` es lo que pasó, para el aviso («se anuló la compra INV/…»). Nunca hace fallar lo que la llamó."""
        for ficha in fichas.sudo():
            try:
                with self.env.cr.savepoint():
                    self._revisar_respaldo_de(ficha, causa, autor)
            except Exception:  # noqa: BLE001 — el programa de puntos nunca frena una factura ni una nota de crédito
                _logger.exception('Socios: no se pudieron revisar los premios pendientes de la ficha %s.', ficha.id)

    @api.model
    def _revisar_respaldo_de(self, ficha, causa, autor):
        pendientes = self.sudo().search([('partner_id', '=', ficha.id), ('estado', '=', 'solicitado')],
                                        order='solicitado_en desc, id desc')
        ficha.invalidate_recordset(['dcasa_saldo'])
        reservado = sum(pendientes.mapped('puntos'))
        usable = self._usable_con(ficha, ficha.dcasa_saldo + reservado)
        cerrados = self.browse()
        for canje in pendientes:
            if reservado <= usable:
                break
            cerrados |= canje
            reservado -= canje.puntos
        if cerrados:
            cerrados._cerrar('cancelado', self.env._(
                'Ya no te alcanzaban los puntos para este premio (se te descontaron puntos de una compra): lo '
                'cancelamos y sus puntos volvieron a tu saldo.'), autor)
        ficha.invalidate_recordset(['dcasa_saldo'])
        libre = ficha.dcasa_saldo + reservado           # lo que tiene sin contar los premios que siguen pedidos
        debe = -libre if libre < 0 else 0
        gastados = 0
        de_misiones = ficha._dcasa_puntos_de_misiones()
        if not debe and de_misiones > 0 and not self._candado_de_misiones_abierto(ficha):
            gastados = max(0, de_misiones - libre)
        if not (cerrados or debe or gastados):
            return
        partes = [self.env._('Socios: a %(socio)s (%(codigo)s) %(causa)s.', socio=ficha.display_name,
                             codigo=ficha.dcasa_socio_codigo or '', causa=causa)]
        if cerrados:
            partes.append(self.env._(
                'Tenía premios pedidos que ya no le alcanzaban (%s): se cancelaron y sus puntos volvieron a su saldo.',
                ', '.join(cerrados.mapped('codigo'))))
        if gastados:
            partes.append(self.env._(
                'Ya había usado %s puntos de misiones y se quedó sin una compra que los respalde: eso no se deshace '
                'solo.', R.como_puntos(gastados)))
        if debe:
            partes.append(self.env._(
                'Quedó debiendo %s puntos (saldo negativo): no puede pedir premios hasta reponerlos con sus compras.',
                R.como_puntos(debe)))
        partes.append(self.env._('Revisa su ficha en Socios.'))
        self._avisar_a_gerencia(ficha, ' '.join(partes))

    @api.model
    def _gerencia_del_programa(self):
        grupo = self.env.ref(GRUPO_GERENCIA, raise_if_not_found=False)
        if not grupo:
            return self.env['res.users']
        return self.env['res.users'].sudo().search([
            ('share', '=', False), ('active', '=', True), ('all_group_ids', 'in', grupo.ids)])

    @api.model
    def _avisar_a_gerencia(self, ficha, texto):
        """Un aviso del programa para Gerencia: queda como nota en la ficha del socio, llega a la bandeja de Odoo de
        cada persona de Gerencia (al tocarlo abre la ficha; el mismo aviso de ``dcasa_base``) y, si hay un canal
        instalado, por Telegram (lo añade ``dcasa_brian``). Nunca falla: si algo se tuerce, queda en el registro."""
        try:
            with self.env.cr.savepoint():
                ficha = ficha.sudo()
                ficha.message_post(body=texto, message_type='comment', subtype_xmlid='mail.mt_note')
                gerencia = self._gerencia_del_programa()
                for usuario in gerencia:
                    ficha._dcasa_avisar(usuario, texto)
                self._avisar_a_gerencia_por_telegram(gerencia, texto)
        except Exception:  # noqa: BLE001 — un aviso nunca hace fallar lo que lo llamó
            _logger.exception('Socios: no se pudo avisar a Gerencia de la ficha %s.', ficha.id)

    @api.model
    def _avisar_a_gerencia_por_telegram(self, usuarios, texto):
        """A quiénes les llegó por Telegram. Sin un canal instalado, a nadie: ``dcasa_brian`` lo manda a los chats
        vinculados de cada persona de Gerencia (igual que las claves de descuento)."""
        return self.env['res.users']

    # ------------------------------------------------------------------------
    # Entregar, vencer, cancelar
    # ------------------------------------------------------------------------

    def _entregar(self, quien, sale_order=None, partner=None):
        for canje in self.sudo():
            if partner and canje.partner_id != partner:
                raise UserError(self.env._(
                    'El premio %s es de otro cliente. Solo lo puede usar quien lo ganó.', canje.codigo))
            if canje.estado != 'solicitado':
                raise UserError(self.env._(
                    'El premio %(codigo)s ya no está pendiente (%(estado)s).',
                    codigo=canje.codigo, estado=dict(ESTADOS_CANJE)[canje.estado]))
            canje._exigir_respaldo()
            canje.write({
                'estado': 'entregado',
                'entregado_en': fields.Datetime.now(),
                'entregado_por': quien,
                'sale_order_id': sale_order.id if sale_order else False,
            })
        return True

    def _exigir_vendedora(self):
        """Los botones de canje escriben con ``sudo()``: el grupo se comprueba antes, en el servidor
        (Odoo expone por RPC todo método público, y el CSV solo da lectura a la vendedora)."""
        if not self.env.su and not self.env.user.has_group('sales_team.group_sale_salesman'):
            raise AccessError(self.env._('Solo el equipo de ventas entrega o cancela premios.'))

    def action_entregar(self):
        """Entrega en el mostrador (premios de producto). Un descuento no se «entrega»: se cobra en una venta (el
        ``action_confirm`` de esa venta lo sella), y el del carrito web se sella con el pago. La pantalla ya solo
        enseña el botón para productos; el servidor lo exige también (por RPC la vendedora lo mandaba sobre cualquier
        canje y dejaba «entregado» un descuento pendiente: el socio perdía sus puntos y su descuento)."""
        self._exigir_vendedora()
        for canje in self.sudo():
            if canje.premio_tipo != 'producto' or canje.origen == 'web':
                raise UserError(self.env._(
                    'El premio %s no se entrega aquí: un descuento se cobra en una venta con «Cobrar premio» y el del '
                    'carrito de la tienda se cobra con el pago.', canje.codigo))
        return self._entregar(self.env.user.login)

    def _aplicar_en_venta(self, order):
        """Mete el premio de descuento en la venta como una línea negativa.

        El importe lo pone el premio, no quien teclea. Con el ITBMS que se suma al precio, la línea
        lleva la base sin impuesto: rebaja la base como un descuento y base + ITBMS = el valor del
        premio (lo que el cliente deja de pagar). Devuelve la línea.
        """
        self.ensure_one()
        canje = self.sudo()
        if canje.estado != 'solicitado':
            raise UserError(self.env._('El premio %s ya no está pendiente.', canje.codigo))
        if canje.premio_tipo == 'producto':
            raise UserError(self.env._('Los premios de producto se entregan desde Socios > Canjes.'))
        if order.order_line.filtered(lambda line: line.dcasa_canje_id == canje):
            raise UserError(self.env._('Ese premio ya está en esta venta.'))
        # El premio nunca puede pasar de lo que se está comprando (revisión adversarial, 2026-11-16). La guarda vivía
        # solo en el camino de la tienda web; en el mostrador, cobrar un premio de $100 sobre una venta de $4.28
        # dejaba el total en NEGATIVO y la venta se confirmaba igual. Aquí cubre los dos caminos.
        total = order._dcasa_total_sin_premios()
        if R.a_centavos(canje.valor) > total:
            raise UserError(self.env._(
                'El premio %(codigo)s vale %(premio)s y esta venta lleva %(venta)s en productos: el premio no puede '
                'ser mayor. Agrega productos o usa un premio más pequeño.',
                codigo=canje.codigo, premio=R.como_dolares(R.a_centavos(canje.valor)), venta=R.como_dolares(total)))
        # Y nunca puede salirle al cliente MÁS CARO que su descuento (la dueña, 2026-11-17). Va aquí, como la guarda
        # del total negativo, porque por aquí pasan los DOS caminos: el carrito web avisa antes de pedir el canje,
        # pero en el mostrador «Cobrar premio» entraba directo y un premio que tiraba la compra por debajo del mínimo
        # de la promoción le hacía pagar el envío entero, sin que nadie se lo dijera (revisión adversarial,
        # 2026-11-17). Aquí el código ya está pedido: no se cobra, pero sigue valiendo para otra venta.
        perdida = order._dcasa_premio_no_conviene(R.a_centavos(canje.valor))
        if perdida:
            raise UserError(self.env._(
                'El premio %(codigo)s hace que la compra baje de lo que pide la promoción del envío: se pagarían '
                '%(envio)s de envío y el premio solo descuenta %(premio)s, así que al cliente le sale más caro. '
                'Agrega algo a la venta o guarda el código para otra compra.',
                codigo=canje.codigo, envio=R.como_dolares(R.a_centavos(perdida)),
                premio=R.como_dolares(R.a_centavos(canje.valor))))
        producto = self.env.ref('dcasa_socios.product_premio_canje').sudo()
        impuestos, base = self._dcasa_impuestos_y_base(canje.valor, order.company_id)
        con_permiso(order, APLICANDO_PREMIO).write({'order_line': [(0, 0, {
            'product_id': producto.id,
            'name': self.env._('Premio %(codigo)s: %(premio)s', codigo=canje.codigo, premio=canje.premio_nombre),
            'product_uom_qty': 1,
            'price_unit': -order.currency_id.round(base),
            'tax_ids': [(6, 0, impuestos.ids)],
            'dcasa_canje_id': canje.id,
        })]})
        return order.order_line.filtered(lambda line: line.dcasa_canje_id == canje)

    @api.model
    def _dcasa_impuestos_y_base(self, valor, compania=None):
        """Los impuestos de la línea del premio y su base sin impuesto, para un premio de ``valor``: la línea rebaja
        la base como un descuento y base + ITBMS = el valor del premio (lo que el cliente deja de pagar).

        Está aparte porque no solo la usa quien crea la línea: Socios también necesita saber CUÁNTO bajaría la compra
        medida (sin ITBMS baja la base; con ITBMS baja el valor entero) antes de poner el premio, para avisarle al
        socio si con eso perdería la promoción del envío. Si las dos cuentas se separaran, el aviso mentiría."""
        producto = self.env.ref('dcasa_socios.product_premio_canje').sudo()
        # ITBMS explícito: el producto puede haberse creado antes de cargar el plan contable.
        impuestos = producto.taxes_id or (compania or self.env.company).account_sale_tax_id
        base = valor if all(impuestos.mapped('price_include')) else \
            impuestos._get_tax_details(valor, 1.0, special_mode='total_included')['total_excluded']
        return impuestos, base

    def _cerrar(self, estado, motivo, autor, desde=('solicitado',)):
        """Cierra los canjes que están en alguno de los estados ``desde`` y devuelve sus puntos
        con un asiento contrario. Repetible: un canje ya cerrado no se toca."""
        Movimiento = self.env['dcasa.movimiento'].sudo()
        cerrados = self.browse()
        for canje in self.sudo().filtered(lambda c: c.estado in desde):
            canje.write({'estado': estado, 'cerrado_en': fields.Datetime.now(), 'cerrado_motivo': motivo})
            asiento = Movimiento.search([('canje_id', '=', canje.id), ('tipo', '=', 'canje')], limit=1)
            if asiento:
                asiento._reversar(motivo, autor)
            if canje.premio_id.stock_limitado:
                canje.premio_id.stock += 1
            cerrados |= canje
        if cerrados and not tiene_permiso(self.env, PREMIO_A_CARGO_DE_QUIEN_LLAMA):
            cerrados._sacar_del_carrito()

    def _sacar_del_carrito(self):
        """Un premio que ya no vale (venció, se canceló, ya no lo respaldan los puntos) sale de los carritos de la
        tienda que todavía lo llevan. Si se quedaba, el cliente pagaba con el descuento puesto y la venta no se
        confirmaba («El premio ya no está pendiente»): su pedido quedaba en borrador con el cobro hecho (revisión
        adversarial, 2026-12-04). Un pedido que ya no es carrito (cancelado, confirmado) conserva su línea."""
        lineas = self.env['sale.order.line'].sudo().search([
            ('dcasa_canje_id', 'in', self.ids), ('order_id.state', '=', 'draft'), ('order_id.website_id', '!=', False)])
        if lineas:
            ordenes = lineas.order_id
            con_permiso(lineas, PREMIO_A_CARGO_DE_QUIEN_LLAMA).unlink()
            # El mismo aviso que enseña el carrito cuando encuentra el premio vencido (``_dcasa_limpiar_premios_web``).
            ordenes.shop_warning = self.env._('El código de tu premio venció o se canceló: lo quitamos del carrito.')

    def _exigir_gerencia(self):
        """Cancelar un premio devuelve puntos y mueve el libro: la pantalla solo le enseña el botón a Gerencia, y el
        servidor lo exige también (por RPC cualquier vendedora cancelaba cualquier canje, también el de un carrito)."""
        usuario = self.env.user
        if not self.env.su and not usuario.has_group(GRUPO_GERENCIA) and not usuario.has_group('base.group_system'):
            raise AccessError(self.env._('Solo Gerencia cancela un premio y devuelve los puntos.'))

    def action_cancelar(self):
        self._exigir_gerencia()
        self._cerrar('cancelado', self.env._('Lo canceló la tienda. Te devolvimos los puntos.'), self.env.user.login)
        return True

    def _cancelar_por_socio(self, motivo='Lo cancelaste tú.'):
        self._cerrar('cancelado', motivo, 'socio')

    def _devolver_por_pedido(self, motivo, autor):
        """El pedido que cobraba estos premios se canceló: el descuento nunca se consumió, así que
        los puntos vuelven (también si el premio ya se había sellado como entregado al confirmar)."""
        # El pedido que se cancela conserva su línea de premio (es su historia): cerrar el canje no la quita.
        con_permiso(self, PREMIO_A_CARGO_DE_QUIEN_LLAMA)._cerrar(
            'cancelado', motivo, autor, desde=('solicitado', 'entregado'))

    @api.model
    def _cron_programa(self):
        """Cada hora: vence los códigos que nadie buscó y felicita a los que cumplen hoy.

        Los pasos son repetibles y corren por separado: si uno falla, el otro se hace igual. El tercero es la red de
        las misiones (misiones.py): paga lo que no se pudo pagar en su momento y nunca lanza.
        """
        pasos = (
            ('vencer los códigos que nadie buscó', self._vencer_codigos),
            ('los regalos de cumpleaños', self._felicitar_a_los_de_hoy),
            ('las misiones pendientes', self.env['res.partner']._dcasa_cron_misiones),
        )
        for nombre, paso in pasos:
            # Cada paso en su propio punto de guardado: si uno falla se deshace solo lo suyo, queda en el registro y
            # los demás corren igual (antes, un fallo al vencer códigos dejaba ese día sin regalos de cumpleaños).
            try:
                with self.env.cr.savepoint():
                    paso()
            except Exception:  # noqa: BLE001 — el reloj sigue con lo demás
                _logger.exception('Socios: el reloj no pudo con %s; los demás pasos siguen.', nombre)

    @api.model
    def _vencer_codigos(self):
        vencidos = self.sudo().search([('estado', '=', 'solicitado'), ('expira_en', '<=', fields.Datetime.now())],
                                      limit=500)
        vencidos._cerrar('vencido', 'Venció el código sin pasar por la tienda. Te devolvimos los puntos.', 'sistema')
        return vencidos

    @api.model
    def _felicitar_a_los_de_hoy(self, ahora=None):
        """Regalo de cumpleaños: una vez por año, y solo a quien ya compró alguna vez. Quien nació un 29 de febrero
        lo recibe el 28 de febrero en los años que no son bisiestos (si no, lo recibiría uno de cada cuatro)."""
        puntos = R.cargar_reglas()['cumpleanos'].get('puntos')
        if not puntos:
            return self.env['res.partner']
        ahora = ahora or fields.Datetime.now()
        local = pytz.utc.localize(ahora).astimezone(TZ_PANAMA)  # el día que es en La Chorrera, no en UTC
        inicio_anio = TZ_PANAMA.localize(datetime.combine(local.date().replace(month=1, day=1), time.min))
        inicio_anio = inicio_anio.astimezone(pytz.utc).replace(tzinfo=None)
        Movimiento = self.env['dcasa.movimiento'].sudo()
        cumplen = [local.strftime('%m-%d')]
        if cumplen[0] == '02-28' and not calendar.isleap(local.year):
            cumplen.append('02-29')
        candidatos = self.env['res.partner'].sudo().search([
            ('dcasa_cumple', 'in', cumplen),
            ('dcasa_socio_estado', '=', 'activo'),
            ('dcasa_socio_codigo', '!=', False),
        ])
        felicitados = self.env['res.partner']
        for socio in candidatos:
            if not socio._dcasa_compras_con_puntos():
                continue
            if Movimiento.search_count([('partner_id', '=', socio.id), ('tipo', '=', 'cumpleanos'),
                                        ('ocurrido_en', '>=', inicio_anio)], limit=1):
                continue
            Movimiento._asentar(socio, 'cumpleanos', puntos, 'sistema',
                                motivo='¡Feliz cumpleaños! Un regalo de parte de D’CASA.')
            felicitados |= socio
        return felicitados
