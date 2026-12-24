"""El comprobante de pago que mandó un cliente de la Zona por el chat (docs/ZONA_DE_ATAQUE.md, «Comprobantes»).

La persona de la Zona NO confirma pagos: cuando el cliente manda el comprobante por el QR, la persona lo manda a Caja
(``za_enviar_comprobante_a_caja``, en ``cierre_api.py``), que lo ve en CRM › Zona de Ataque › Comprobantes (o en
Facturación › Clientes) con la imagen al lado del pedido y el monto esperado, y lo VALIDA (registra el pago con lo que
Caja ya usa) o lo RECHAZA con su motivo. Un agente de IA solo deja su propuesta: «cuadra» o «no cuadra», con una nota.

Reglas (todas en el servidor):

* El adjunto es SENSIBLE: nunca se le devuelve a un agente (ni su imagen ni su texto) y nada de lo que dice se escribe
  en los registros del servidor. La imagen solo la leen Caja, Gerencia y contabilidad (campo con grupos).
* Solo Caja valida o rechaza (``dcasa_base.models.cobros``: Caja, Gerencia, contabilidad y administradores). La
  persona de la Zona y los agentes, no. Un agente nunca, aunque su usuario tuviera Caja.
* Validar usa el asistente «Pagar» de siempre sobre la factura publicada del pedido (``account.payment.register``): el
  primer abono de al menos la mitad, quién cobra y el resto de las reglas del dinero son las de siempre; aquí no se
  inventa ninguna.
* Lo que se escribió no se edita ni se borra a mano: cambia con los botones y las pruebas lo vigilan.
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

# Quién ve la imagen del comprobante (nunca la persona de la Zona ni un agente).
GRUPOS_DE_CAJA = 'dcasa_base.group_caja,account.group_account_user,account.group_account_manager,base.group_system'
# «Ya pagado»: el pedido se pagó por otro lado mientras esperaba (solo con los pagos por WhatsApp o en el Inicio
# encendidos; ver ``pago_wa.py``).
ESTADOS = [('pendiente', 'Por validar'), ('validado', 'Validado'), ('rechazado', 'Rechazado'),
           ('cerrado', 'Ya pagado')]
# Desde dónde lo mandaron a Caja (en Conversaciones, el cliente puede no tener un caso de la Zona).
DESDE = [('zona', 'Zona de Ataque'), ('conversaciones', 'Conversaciones')]
RESUELTO_CANALES = [('odoo', 'Odoo'), ('inicio', 'Inicio'), ('whatsapp', 'WhatsApp'), ('sistema', 'Solo')]
FORMAS = [('yappy', 'Yappy'), ('transferencia', 'Transferencia'), ('otra', 'Otra')]
PROPUESTAS = [('cuadra', 'Cuadra'), ('no_cuadra', 'No cuadra')]
# Solo pinta de ámbar lo que lleva rato esperando en la bandeja (no cambia nada del dinero ni de quién valida).
ESPERA_LARGA_MINUTOS = 30
MAX_MOTIVO = 300
MAX_NOTA = 300
# Lo único que se escribe sin ser el servidor: Odoo guarda el adjunto principal al comentar.
CAMPOS_LIBRES = frozenset({'message_main_attachment_id'})


def es_caja(usuario):
    """¿Puede validar o rechazar? Solo Caja (con Gerencia, contabilidad y administradores, que cobran igual) y NUNCA un
    usuario agente (un agente de IA: ``usuario._brian_es_agente()``), tenga los grupos que tenga, Gerencia incluida: lo
    que entra por el MCP no confirma pagos (decisión de la dueña)."""
    usuario = usuario[:1]
    if not usuario or usuario._brian_es_agente():
        return False
    return bool(usuario._dcasa_puede_cobrar())


def _duracion_texto(env, minutos):
    """``7 min``, ``2 h 15 min``, ``3 días``: lo que dura algo, en palabras cortas."""
    if minutos < 1:
        return env._('menos de 1 min')
    if minutos < 60:
        return env._('%s min', minutos)
    horas, resto = divmod(minutos, 60)
    if horas < 24:
        return env._('%(horas)s h %(minutos)s min', horas=horas, minutos=resto) if resto else env._('%s h', horas)
    dias = horas // 24
    return env._('1 día') if dias == 1 else env._('%s días', dias)


class ZaComprobante(models.Model):
    _name = 'dcasa.za.comprobante'
    _description = 'Comprobante de pago de un cliente'
    _order = 'id desc'
    _rec_name = 'name'

    name = fields.Char('Comprobante', compute='_compute_name', store=True)
    caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona', readonly=True, index=True, ondelete='restrict',
        help='Vacío: se mandó desde Conversaciones y el cliente no tiene un caso en la Zona.')
    desde = fields.Selection(DESDE, 'Lo mandaron desde', required=True, readonly=True, default='zona')
    partner_id = fields.Many2one('res.partner', 'Cliente', compute='_compute_partner_id', store=True, index=True)
    orden_id = fields.Many2one('sale.order', 'Pedido', required=True, readonly=True, index=True, ondelete='restrict')
    factura_id = fields.Many2one(
        'account.move', 'Factura', readonly=True, ondelete='set null', index='btree_not_null',
        help='La factura publicada del pedido a la que Caja le registra el pago (la última sin pagar, si ya hay).')
    mensaje_id = fields.Many2one(
        'dcasa.mensaje', 'Mensaje del cliente', readonly=True, ondelete='set null', index='btree_not_null',
        help='El mensaje del chat donde el cliente mandó el comprobante.')
    adjunto_ids = fields.Many2many(
        'ir.attachment', 'dcasa_za_comprobante_adjunto_rel', 'comprobante_id', 'adjunto_id', 'Archivos', readonly=True,
        groups=GRUPOS_DE_CAJA, help='Lo que mandó el cliente. Sensible: nunca se le devuelve a un agente.')
    imagen = fields.Binary('Imagen del comprobante', compute='_compute_archivo', groups=GRUPOS_DE_CAJA)
    archivo = fields.Binary('Archivo', compute='_compute_archivo', groups=GRUPOS_DE_CAJA)
    archivo_nombre = fields.Char('Nombre del archivo', compute='_compute_archivo', groups=GRUPOS_DE_CAJA)
    currency_id = fields.Many2one(related='orden_id.currency_id')
    monto_esperado = fields.Monetary(
        'Monto esperado', readonly=True,
        help='Lo que falta por cobrar de la factura del pedido (o el total del pedido si todavía no tiene factura), '
             'al mandarlo a Caja. Lo calcula el sistema: nadie lo escribe.')
    forma = fields.Selection(FORMAS, 'Cómo dijo que pagó', readonly=True)
    # ``group_expand``: en la bandeja de tarjetas las columnas salen siempre en este orden (por validar primero).
    estado = fields.Selection(ESTADOS, default='pendiente', required=True, readonly=True, index=True,
                              group_expand='_expandir_estados')
    motivo_rechazo = fields.Char('Por qué se rechazó', readonly=True)
    resuelto_por = fields.Many2one('res.users', 'Lo resolvió', readonly=True, ondelete='set null')
    resuelto_en = fields.Datetime('Resuelto el', readonly=True)
    resuelto_canal = fields.Selection(RESUELTO_CANALES, 'Por dónde lo resolvió', readonly=True)
    pago_id = fields.Many2one('account.payment', 'Pago registrado', readonly=True, ondelete='set null')
    monto_pagado = fields.Monetary('Monto registrado', readonly=True)
    enviado_por = fields.Many2one('res.users', 'Lo mandó a Caja', readonly=True, ondelete='set null')
    enviado_en = fields.Datetime('Mandado a Caja el', readonly=True, default=fields.Datetime.now)
    propuesta = fields.Selection(PROPUESTAS, 'Propuesta del agente', readonly=True)
    propuesta_nota = fields.Char('Nota del agente', readonly=True)
    propuesta_por = fields.Many2one('res.users', 'Quién propuso', readonly=True, ondelete='set null')
    propuesta_en = fields.Datetime('Propuesta el', readonly=True)
    # Solo para mirar en la bandeja (no se guardan): cuánto lleva esperando (o cuánto tardó en resolverse).
    espera_minutos = fields.Integer('Minutos', compute='_compute_espera')
    espera_larga = fields.Boolean('Lleva rato', compute='_compute_espera')
    espera_texto = fields.Char('Espera', compute='_compute_espera')

    # Un mismo mensaje no se manda dos veces a Caja (un rechazado sí se puede volver a mandar).
    _un_mensaje_vigente = models.UniqueIndex(
        "(mensaje_id) WHERE mensaje_id IS NOT NULL AND estado <> 'rechazado'",
        'Ese comprobante ya está en Caja.')

    # ------------------------------------------------------------------
    # Calculados
    # ------------------------------------------------------------------

    @api.model
    def _expandir_estados(self, estados, dominio):
        """Las columnas de la bandeja: las tres de siempre, y «Ya pagado» solo si hay alguno."""
        return [clave for clave, _nombre in ESTADOS if clave != 'cerrado' or clave in estados]

    @api.depends('caso_id.partner_id', 'orden_id.partner_id')
    def _compute_partner_id(self):
        for comprobante in self:
            comprobante.partner_id = comprobante.caso_id.partner_id or comprobante.orden_id.partner_id

    @api.depends('orden_id.name', 'partner_id.name')
    def _compute_name(self):
        for comprobante in self:
            comprobante.name = self.env._('Comprobante de %(cliente)s · %(orden)s',
                                          cliente=comprobante.partner_id.display_name or '',
                                          orden=comprobante.orden_id.name or '')

    @api.depends('estado', 'enviado_en', 'resuelto_en')
    def _compute_espera(self):
        """«Lleva 12 min esperando» (por validar) o «Se resolvió en 7 min» (ya resuelto). Es solo para que la bandeja
        diga cuánto lleva cada uno; no cambia nada."""
        ahora = fields.Datetime.now()
        for comprobante in self:
            pendiente = comprobante.estado == 'pendiente'
            llego = comprobante.enviado_en
            fin = ahora if pendiente or not comprobante.resuelto_en else comprobante.resuelto_en
            minutos = max(0, int((fin - llego).total_seconds() // 60)) if llego else 0
            duracion = _duracion_texto(self.env, minutos)
            comprobante.espera_minutos = minutos
            comprobante.espera_larga = pendiente and minutos >= ESPERA_LARGA_MINUTOS
            comprobante.espera_texto = self.env._('Lleva %s esperando', duracion) if pendiente \
                else self.env._('Se resolvió en %s', duracion)

    @api.depends('adjunto_ids')
    def _compute_archivo(self):
        """La imagen (o el archivo) para Caja: se lee con sudo porque el adjunto cuelga del chat de la Zona, que Caja
        como vendedora no ve; quién lo ve lo decide el grupo del campo."""
        for comprobante in self:
            adjuntos = comprobante.sudo().adjunto_ids
            imagenes = adjuntos.filtered(lambda a: (a.mimetype or '').startswith('image/'))
            primero = (imagenes or adjuntos)[:1]
            comprobante.imagen = imagenes[:1].datas if imagenes else False
            comprobante.archivo = primero.datas if primero else False
            comprobante.archivo_nombre = primero.name if primero else False

    # ------------------------------------------------------------------
    # Nada se edita ni se borra a mano
    # ------------------------------------------------------------------

    def write(self, vals):
        if not self.env.su and set(vals) - CAMPOS_LIBRES:
            raise AccessError(self.env._('El comprobante se resuelve con sus botones: «Validar» o «Rechazar».'))
        return super().write(vals)

    def unlink(self):
        if not self.env.su:
            raise AccessError(self.env._('Los comprobantes no se borran: se validan o se rechazan.'))
        raise UserError(self.env._('Los comprobantes no se borran: se validan o se rechazan.'))

    # ------------------------------------------------------------------
    # Lo que se devuelve (nunca la imagen, ni el texto del mensaje)
    # ------------------------------------------------------------------

    def _como_dict(self):
        """Una fila para la pantalla y para un agente: sin imagen, sin adjuntos y sin el texto del mensaje."""
        self.ensure_one()
        comprobante = self.sudo()
        orden = comprobante.orden_id
        return {
            'id': comprobante.id, 'caso_id': comprobante.caso_id.id or None, 'desde': comprobante.desde,
            'cliente': {'id': comprobante.partner_id.id, 'nombre': comprobante.partner_id.display_name},
            'orden': {'id': orden.id, 'numero': orden.name, 'total': round(orden.amount_total, 2)},
            'factura': {'id': comprobante.factura_id.id, 'numero': comprobante.factura_id.name}
            if comprobante.factura_id else None,
            'monto_esperado': round(comprobante.monto_esperado, 2), 'forma': comprobante.forma or None,
            'estado': comprobante.estado, 'estado_nombre': dict(ESTADOS)[comprobante.estado],
            'motivo_rechazo': comprobante.motivo_rechazo or '',
            'mandado_en': fields.Datetime.to_string(comprobante.enviado_en) if comprobante.enviado_en else None,
            'mandado_por': comprobante.enviado_por.name or '',
            'resuelto_por': comprobante.resuelto_por.name or '',
            'resuelto_en': fields.Datetime.to_string(comprobante.resuelto_en) if comprobante.resuelto_en else None,
            'propuesta': comprobante.propuesta or None, 'propuesta_nota': comprobante.propuesta_nota or '',
            'propuesta_por': comprobante.propuesta_por.name or '',
        }

    @api.private
    def _nombre_del_estado(self):
        """«En Caja», «Validado»… lo que se lee debajo de la foto."""
        self.ensure_one()
        return self.env._('En Caja') if self.estado == 'pendiente' else dict(ESTADOS)[self.estado]

    # ------------------------------------------------------------------
    # Los botones de Caja (abren su asistente; lo que cambia algo lo hace el asistente)
    # ------------------------------------------------------------------

    def _exigir_caja(self):
        if not self.env.su and not es_caja(self.env.user):
            raise AccessError(self.env._(
                'Solo Caja valida o rechaza un comprobante. La Zona de Ataque no confirma pagos: pídele a Caja.'))
        # Revisión de dinero B2: quien lo mandó a Caja no lo valida ni lo rechaza, aunque también tenga Caja.
        if not self.env.su and self.env.user in self.sudo().enviado_por:
            raise AccessError(self.env._(
                'Quien mandó el comprobante a Caja no puede validarlo ni rechazarlo: que lo revise otra persona de '
                'Caja.'))
        if not self.env.su and self._es_su_compra(self.env.user):
            raise AccessError(self.env._('Este pago es de una compra tuya: que lo revise otra persona de Caja.'))

    @api.private
    def _es_su_compra(self, usuario):
        """¿El pedido es de la misma persona (o empresa) que lo está revisando?"""
        suya = usuario.sudo().partner_id.commercial_partner_id
        return bool(suya & self.sudo().orden_id.partner_id.commercial_partner_id)

    def _exigir_pendiente(self):
        self.ensure_one()
        if self.sudo().estado != 'pendiente':
            raise UserError(self.env._('Ese comprobante ya está %s.', dict(ESTADOS)[self.sudo().estado].lower()))

    @api.private
    def _bloquear(self):
        """Uno a la vez: quien llega segundo (otra persona, un doble clic, un WhatsApp repetido) espera al primero y, al
        confirmarse, choca; Odoo repite su petición con una foto nueva, donde ya no está «por validar»."""
        self.ensure_one()
        self.flush_recordset(['estado'])
        self.env.cr.execute('SELECT id FROM dcasa_za_comprobante WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['estado'])

    def action_validar(self):
        """«Validar»: abre el asistente donde Caja pone cómo y cuánto pagó el cliente."""
        self.ensure_one()
        self._exigir_caja()
        self._exigir_pendiente()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Validar el comprobante'),
                'res_model': 'dcasa.za.comprobante.validar', 'view_mode': 'form', 'target': 'new',
                'context': {'default_comprobante_id': self.id}}

    def action_rechazar(self):
        """«Rechazar»: abre el asistente donde Caja escribe por qué."""
        self.ensure_one()
        self._exigir_caja()
        self._exigir_pendiente()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Rechazar el comprobante'),
                'res_model': 'dcasa.za.comprobante.rechazar', 'view_mode': 'form', 'target': 'new',
                'context': {'default_comprobante_id': self.id}}

    def action_ver_pedido(self):
        """Abre el pedido del comprobante (para mirar sus líneas y su factura)."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': self.orden_id.id,
                'view_mode': 'form', 'target': 'current'}

    # ------------------------------------------------------------------
    # Lo que usan los asistentes y la API
    # ------------------------------------------------------------------

    def _factura_para_cobrar(self):
        """La factura publicada del pedido a la que Caja le registra el pago: la que ya tenía el comprobante si todavía
        tiene saldo; si no, la última publicada con saldo. Vacía si el pedido todavía no se factura."""
        self.ensure_one()
        facturas = self.sudo().orden_id.invoice_ids.filtered(
            lambda f: f.move_type == 'out_invoice' and f.state == 'posted'
            and f.currency_id.compare_amounts(f.amount_residual, 0) > 0)
        if self.sudo().factura_id in facturas:
            return self.sudo().factura_id
        return facturas.sorted('id')[-1:]

    @api.private
    def _registrar_el_pago(self, factura, monto, diario, fecha, canal='odoo'):
        """Registra el pago con «Pagar» de siempre, con el usuario que valida y SIN sudo (exige quién cobra y el primer
        abono de la mitad), y deja el comprobante validado. Es el único camino: el asistente, el Inicio y WhatsApp."""
        self.ensure_one()
        asistente = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'amount': monto, 'journal_id': diario.id, 'payment_date': fecha})
        pagos = asistente._create_payments()
        self.sudo().write({
            'estado': 'validado', 'resuelto_por': self.env.uid, 'resuelto_en': fields.Datetime.now(),
            'pago_id': pagos[:1].id or False, 'monto_pagado': monto, 'factura_id': factura.id,
            'resuelto_canal': canal})
        self.sudo()._despues_de_resolver('validado')

    @api.private
    def _rechazar(self, motivo, canal='odoo'):
        """Lo deja rechazado con su motivo. Quien llama ya comprobó quién es y que está por validar."""
        self.ensure_one()
        motivo = ' '.join((motivo or '').split())[:MAX_MOTIVO]
        if len(motivo) < 3:
            raise UserError(self.env._('Escribe por qué se rechaza el comprobante.'))
        self.sudo().write({'estado': 'rechazado', 'motivo_rechazo': motivo, 'resuelto_por': self.env.uid,
                           'resuelto_en': fields.Datetime.now(), 'resuelto_canal': canal})
        self.sudo()._despues_de_resolver('rechazado')

    @api.private
    def _despues_de_resolver(self, estado):
        """Lo que queda dicho cuando Caja valida o rechaza (con sudo: quien llama ya comprobó que es Caja): una nota en
        el pedido, el libro de la Zona y un aviso a la persona. Un aviso que falle nunca deshace lo que hizo Caja."""
        self.ensure_one()
        caso, orden, cliente = self.caso_id.sudo(), self.orden_id.sudo(), self.partner_id.sudo()
        caja = self.env.user
        if estado == 'validado':
            detalle = self.env._('%(caja)s validó el comprobante de %(orden)s y registró el pago.',
                                 caja=caja.name, orden=orden.name)
            aviso = None   # a la persona le llega el aviso del cierre de la venta (ya no hay nada más que decirle)
        else:
            detalle = self.env._('%(caja)s rechazó el comprobante de %(orden)s: %(motivo)s',
                                 caja=caja.name, orden=orden.name, motivo=self.motivo_rechazo or '')
            # Texto ⚠9: el motivo en minúscula y sin punto doble.
            motivo = ' '.join((self.motivo_rechazo or '').split()).rstrip('.').strip()
            motivo = (motivo[:1].lower() + motivo[1:]) if motivo else self.env._('sin motivo escrito')
            aviso = self.env._('⚠️ Caja rechazó el comprobante de %(cliente)s (pedido %(orden)s). Motivo: %(motivo)s. '
                               'Avísale al cliente para que mande otro.', cliente=cliente.display_name,
                               orden=orden.name, motivo=motivo)
        # Desde WhatsApp o el Inicio queda dicho por dónde (por la bandeja, el texto de siempre).
        por_donde = {'whatsapp': self.env._('Lo hizo por WhatsApp.'),
                     'inicio': self.env._('Lo hizo desde el Inicio.')}.get(self.resuelto_canal)
        if por_donde:
            detalle = f'{detalle} {por_donde}'
        try:
            with self.env.cr.savepoint():
                orden.message_post(body=detalle, subtype_xmlid='mail.mt_note')
                self.env['dcasa.za.evento']._anotar(caso or None, 'nota', 'pantalla', detalle, caja,
                                                    datos={'comprobante_id': self.id, 'estado': estado},
                                                    cliente=cliente)
                if aviso and not caso:
                    # Sin caso no hay persona de la Zona a quien avisarle: lo sabe quien lo mandó.
                    self._avisar_a_quien_lo_mando(aviso, self.env['res.users'])
                elif aviso:
                    persona = caso.persona_id or self.env['res.users']._za_personas()[:1]
                    caso._za_avisar_a(persona, aviso)
                    if por_donde:
                        self._avisar_a_quien_lo_mando(aviso, persona)
        except Exception:   # noqa: BLE001 — el aviso es un extra: lo que Caja hizo ya quedó
            _logger.exception('Zona de Ataque: no se pudo dejar dicho lo del comprobante %s', self.id)

    def _avisar_a_quien_lo_mando(self, aviso, ya_avisada, resumen=None):
        """El rechazo (o que entró otro monto) le llega a quien mandó el comprobante: por Telegram o, si no lo tiene, en
        una tarea del pedido."""
        caso, quien = self.env['dcasa.za.caso'], self.enviado_por
        if not quien.active:
            return
        if caso._za_chats_de(quien):
            if quien != ya_avisada:
                caso._za_avisar_despues(quien, aviso)
            return
        self.orden_id.with_context(mail_activity_quick_update=True).activity_schedule(
            'mail.mail_activity_data_todo', user_id=quien.id,
            summary=resumen or self.env._('Comprobante rechazado'), note=aviso)

    @api.private
    def _proponer(self, cuadra, nota, usuario):
        """La propuesta de un agente (o de la persona): «cuadra» o «no cuadra», con una nota. No valida nada ni registra
        ningún pago; Caja decide. Con sudo: quien llama ya comprobó el rol."""
        self.ensure_one()
        if self.sudo().estado != 'pendiente':
            raise UserError(self.env._('Ese comprobante ya está %s: Caja lo resolvió.',
                                       dict(ESTADOS)[self.sudo().estado].lower()))
        self.sudo().write({
            'propuesta': 'cuadra' if cuadra else 'no_cuadra', 'propuesta_nota': nota or False,
            'propuesta_por': usuario.id, 'propuesta_en': fields.Datetime.now()})
