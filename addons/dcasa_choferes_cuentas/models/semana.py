"""El cierre semanal de los choferes (decisión del dueño, 23 dic 2026): todo el envío que paga el cliente es del
chofer y se le paga por semana.

``dcasa.chofer.semana`` es una vista de solo lectura (SQL) con **una fila por chofer y por semana**: cuántos envíos
entregó, cuánto está por pagarle, cuánto está por decidir y cuánto ya se le pagó. Suma las mismas filas de «Cuenta por
chofer» (``cuenta.SQL_BASE``), así que los totales de las dos pantallas y lo que el chofer ve en su Historial son la
misma cuenta. La semana es la del viaje (cuando el chofer lo marcó «Entregado»), en la hora de Panamá, y empieza el día
de Envíos › Ajustes de los choferes (lunes de fábrica).

**«Marcar pagada la semana»** paga, uno por uno, los envíos por pagar de ese chofer en esa semana con el flujo de
siempre de «Pagar al chofer» (la misma acción sensible de Brian, ya confirmada por la persona que toca el botón): el
mismo diario, al contacto para pagarle del chofer, una factura y un pago por envío. Nunca dos veces (cada envío tiene su
candado); un envío cuya factura cambió se salta y se dice; sin el contacto del chofer no se paga nada. Solo una persona
de contabilidad o Gerencia: un agente de IA nunca, y esto no es una herramienta de Brian ni del MCP.
"""
from datetime import timedelta

from odoo import api, fields, models, tools
from odoo.addons.dcasa_envios.models.herramientas_por_pagar import MENSAJE_AGENTES
from odoo.addons.dcasa_envios.models.por_pagar import HERRAMIENTA, puede_pagar
from odoo.exceptions import AccessError, UserError

from .cuenta import DEPENDE_DE, SQL_BASE

ESTADOS_SEMANA = [('por_pagar', 'Por pagar'), ('por_decidir', 'Por decidir'),
                  ('pagada_otro', 'Pagado a otro contacto: revisar'), ('pagada', 'Pagada')]
CAMBIO = 'Esto cambió desde que abriste la pantalla: actualízala y vuelve a mirar antes de pagar. No pagué nada.'


class DcasaChoferSemana(models.Model):
    _name = 'dcasa.chofer.semana'
    _description = 'Cierre semanal de un chofer'
    _auto = False
    _order = 'semana desc, chofer_id'
    _rec_name = 'name'
    _depends = DEPENDE_DE

    name = fields.Char('Semana y chofer', compute='_compute_name')
    chofer_id = fields.Many2one('dcasa.chofer', 'Chofer', readonly=True)
    contacto_pago_id = fields.Many2one(related='chofer_id.contacto_pago_id', string='Se le paga a')
    semana = fields.Date('Semana del', readonly=True)
    semana_fin = fields.Date('Hasta el', compute='_compute_semana_fin')
    company_id = fields.Many2one('res.company', 'Empresa', readonly=True)
    currency_id = fields.Many2one('res.currency', 'Moneda', readonly=True)
    viajes = fields.Integer('Entregados', readonly=True, help='Envíos que el chofer marcó «Entregado» esa semana.')
    monto = fields.Monetary('Total de la semana', readonly=True)
    monto_pendiente = fields.Monetary('Por pagarle', readonly=True)
    monto_por_decidir = fields.Monetary('Por decidir', readonly=True,
                                        help='Va en camino, «No estuvo en casa» o «Se devolvió»: no se paga aquí.')
    monto_pagado = fields.Monetary('Ya pagado', readonly=True)
    monto_pagado_otro = fields.Monetary(
        'Pagado a otro contacto', readonly=True,
        help='Se pagó a un contacto distinto del que el chofer tiene ligado: no cuenta como pagado al chofer.')
    estado = fields.Selection(ESTADOS_SEMANA, 'Estado', readonly=True)
    diario = fields.Char('Se paga por', compute='_compute_diario')
    cuenta_ids = fields.One2many('dcasa.chofer.cuenta', compute='_compute_cuenta_ids', string='Envíos de la semana')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS ({SQL_BASE}
                SELECT MIN(id) AS id, chofer_id, semana, company_id, currency_id,
                       SUM(entregado) AS viajes,
                       SUM(monto) AS monto,
                       SUM(monto_pendiente) AS monto_pendiente,
                       SUM(monto_por_decidir) AS monto_por_decidir,
                       SUM(monto_pagado) AS monto_pagado,
                       SUM(monto_pagado_otro) AS monto_pagado_otro,
                       CASE WHEN SUM(monto_pendiente) > 0 THEN 'por_pagar'
                            WHEN SUM(monto_por_decidir) > 0 THEN 'por_decidir'
                            WHEN SUM(monto_pagado_otro) > 0 THEN 'pagada_otro'
                            ELSE 'pagada' END AS estado
                  FROM filas
                 WHERE chofer_id IS NOT NULL
              GROUP BY chofer_id, semana, company_id, currency_id
            )""")

    def _dcasa_exigir_que_se_puede_exportar(self, fields, es_la_lista):
        """El cierre semanal también lo baja a Excel quien trae el permiso de exportar (ver ``cuenta.py``)."""
        if es_la_lista:
            return None
        return super()._dcasa_exigir_que_se_puede_exportar(fields, es_la_lista)

    @api.depends('chofer_id', 'semana')
    def _compute_name(self):
        for fila in self:
            fila.name = self.env._('%(chofer)s · semana del %(dia)s', chofer=fila.chofer_id.name or '',
                                   dia=fila.semana.strftime('%d/%m/%Y') if fila.semana else '')

    @api.depends('semana')
    def _compute_semana_fin(self):
        for fila in self:
            fila.semana_fin = fila.semana + timedelta(days=6) if fila.semana else False

    @api.depends('company_id')
    def _compute_diario(self):
        for fila in self:
            fila.diario = fila.company_id.sudo().dcasa_envio_diario_id.display_name or ''

    def _dominio_de_la_semana(self):
        self.ensure_one()
        return [('chofer_id', '=', self.chofer_id.id), ('semana', '=', self.semana),
                ('company_id', '=', self.company_id.id)]

    @api.depends('chofer_id', 'semana', 'company_id')
    def _compute_cuenta_ids(self):
        Cuenta = self.env['dcasa.chofer.cuenta']
        for fila in self:
            fila.cuenta_ids = Cuenta.search(fila._dominio_de_la_semana())

    def action_ver_envios(self):
        """Los envíos de esta semana y este chofer, uno por uno (la misma lista de «Cuenta por chofer»)."""
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': self.name, 'res_model': 'dcasa.chofer.cuenta',
                'view_mode': 'list,form', 'domain': self._dominio_de_la_semana(),
                'context': {'search_default_por_chofer': 0}}

    def action_pagar_semana(self):
        """«Marcar pagada la semana»: abre la ventana que dice a quién, de qué semana y cuánto, y es esa ventana la que
        paga. El número de esta fila puede pasar a ser de otro chofer u otra semana con la lista abierta (es una
        vista): por eso el botón manda lo que la persona estaba viendo (``visto_*``) y aquí se compara."""
        self.ensure_one()
        self._exigir_quien_paga()
        self.check_access('read')
        visto = self.env.context
        if 'visto_chofer' in visto and (
                visto.get('visto_chofer') != self.chofer_id.id
                or str(visto.get('visto_semana') or '') != fields.Date.to_string(self.semana)
                or self.currency_id.compare_amounts(float(visto.get('visto_monto') or 0), self.monto_pendiente)):
            raise UserError(self.env._(CAMBIO))
        if self.currency_id.compare_amounts(self.monto_pendiente, 0) <= 0:
            raise UserError(self.env._('%s no tiene envíos por pagar en esa semana: no hay nada que pagar.',
                                       self.chofer_id.name))
        ventana = self.env['dcasa.chofer.semana.pago'].create({
            'chofer_id': self.chofer_id.id, 'semana': self.semana, 'company_id': self.company_id.id,
            'monto': self.monto_pendiente})
        return {'type': 'ir.actions.act_window', 'name': self.env._('Marcar pagada la semana'),
                'res_model': ventana._name, 'res_id': ventana.id, 'view_mode': 'form', 'target': 'new'}

    @api.model
    def _exigir_quien_paga(self):
        """Solo una persona de contabilidad o Gerencia; un agente de IA nunca. Antes de leer nada."""
        if not puede_pagar(self.env.user):
            raise AccessError(self.env._('Pagarle la semana al chofer es de contabilidad: lo hacen Gerencia o '
                                         'contabilidad.'))
        if self.env.user._brian_es_agente():
            raise AccessError(MENSAJE_AGENTES)

    def _pagar_semana(self, monto_visto):
        """Paga todos los envíos por pagar de esta fila con el flujo de «Pagar al chofer», si lo que hay por pagar es
        lo que la persona vio (``monto_visto``). Devuelve el aviso."""
        self.ensure_one()
        self._exigir_quien_paga()
        self.check_access('read')
        chofer = self.chofer_id
        filas = self.env['dcasa.chofer.cuenta'].search(
            self._dominio_de_la_semana() + [('situacion', '=', 'pendiente')], order='fecha, id')
        if self.currency_id.compare_amounts(sum(filas.mapped('monto')), monto_visto):
            raise UserError(self.env._(CAMBIO))
        if not filas:
            raise UserError(self.env._('%s no tiene envíos por pagar en esa semana: no hay nada que pagar.',
                                       chofer.name))
        contacto = chofer.sudo().contacto_pago_id.sudo(False)
        if not contacto or not contacto.sudo().active:
            raise UserError(self.env._(
                '%s no tiene «Contacto para pagarle». Ponlo en su ficha (Envíos › Choferes) y vuelve a tocar «Marcar '
                'pagada la semana». No pagué nada.', chofer.name))
        contacto.check_access('read')
        empresa = self.company_id
        faltan = empresa._dcasa_envio_faltan_para_pagar(contacto)
        if faltan:
            raise UserError(empresa._dcasa_envio_texto_faltan(faltan))
        Herramientas = self.env['brian.herramientas']
        pagados, saltados = [], []
        for fila in filas:
            envio = fila.envio_id
            if envio._monto_cambio() is not None:
                saltados.append(self.env._('%s: la factura cambió después del despacho; lo deciden Gerencia y la '
                                           'contadora.', fila.sudo().orden_id.name))
                continue
            respuesta = Herramientas.ejecutar(
                HERRAMIENTA, {'entrega': envio._para_brian(), 'chofer': f'#{contacto.id}'}, canal='chat',
                confirmado=True)
            if respuesta.get('ok') and not respuesta['datos'].get('repetido'):
                pagados.append(fila)
            else:
                motivo = respuesta.get('error') or (respuesta.get('datos') or {}).get('mensaje') or ''
                saltados.append(f'{fila.sudo().orden_id.name}: {motivo}')
        total = sum(fila.monto for fila in pagados)
        mensaje = self.env._(
            'Semana del %(dia)s de %(chofer)s: %(cuantos)s envío(s) pagado(s) a %(contacto)s, B/. %(total).2f en '
            'total.', dia=self.semana.strftime('%d/%m/%Y'), chofer=chofer.name, cuantos=len(pagados),
            contacto=contacto.display_name, total=total)
        if saltados:
            mensaje += ' ' + self.env._('No se pagaron: %s', ' · '.join(saltados))
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'warning' if saltados else 'success', 'message': mensaje, 'sticky': bool(saltados),
            'next': {'type': 'ir.actions.act_window_close'}}}


class DcasaChoferSemanaPago(models.TransientModel):
    """La ventana de «Marcar pagada la semana»: dice a quién, de qué semana y cuánto, y paga solo si eso sigue igual.
    Guarda el chofer, la semana y el monto que la persona vio (no el número de la fila, que es de una vista)."""
    _name = 'dcasa.chofer.semana.pago'
    _description = 'Marcar pagada la semana de un chofer'

    chofer_id = fields.Many2one('dcasa.chofer', 'Chofer', required=True, readonly=True, ondelete='cascade')
    semana = fields.Date('Semana del', required=True, readonly=True)
    semana_fin = fields.Date('Hasta el', compute='_compute_resumen')
    company_id = fields.Many2one('res.company', 'Empresa', required=True, readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    monto = fields.Monetary('Se le paga', readonly=True)
    contacto_pago_id = fields.Many2one(related='chofer_id.contacto_pago_id', string='Se le paga a')
    diario = fields.Char('Se paga por', compute='_compute_resumen')

    @api.depends('semana', 'company_id')
    def _compute_resumen(self):
        for ventana in self:
            ventana.semana_fin = ventana.semana + timedelta(days=6) if ventana.semana else False
            ventana.diario = ventana.company_id.sudo().dcasa_envio_diario_id.display_name or ''

    def action_pagar(self):
        self.ensure_one()
        Semana = self.env['dcasa.chofer.semana']
        Semana._exigir_quien_paga()
        fila = Semana.search([('chofer_id', '=', self.chofer_id.id), ('semana', '=', self.semana),
                              ('company_id', '=', self.company_id.id)], limit=1)
        if not fila:
            raise UserError(self.env._(CAMBIO))
        return fila._pagar_semana(self.monto)
