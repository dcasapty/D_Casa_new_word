"""Proponer el chofer en «Pagar al chofer» (la dueña, 2026-12-11): ligar la deuda al chofer que la llevó.

Hoy contabilidad escoge a mano a quién se le paga el envío. La entrega de ``dcasa_choferes`` ya sabe quién la llevó y
cómo salió; aquí solo se **propone**:

* La entrega que cuenta es la de la salida de bodega que dio origen a la deuda (``entrega_id`` del envío por pagar, que
  es única por salida en ``dcasa.chofer.entrega``).
* **Entregada por un chofer** que tiene su contacto para pagarle ligado (Envíos › Choferes): la ventana «Pagar al
  chofer» abre con ese contacto en «Chofer». Quien paga lo puede cambiar.
* **Entregada, pero el chofer no tiene contacto ligado**: no se adivina por nombre ni por celular; sale el chofer de
  siempre y la ventana dice quién lo llevó.
* **Va en camino** (tomada), **no estuvo en casa** o **se devolvió**: no se propone nada; sale el chofer de siempre,
  como antes, y la ventana muestra el estado del viaje y la nota del chofer. Qué se le paga en un viaje fallido lo
  decide Gerencia caso por caso.
* **Sin viaje de chofer** (Bodega despachó sin chofer, o es de antes de la pantalla de los choferes): todo como antes.

Nunca paga solo, no cambia el monto ni cuándo nace la deuda, y el aviso de Telegram sigue al chofer de siempre. Todo lo
que lee de las entregas lo lee con ``sudo`` (contabilidad no tiene acceso a ``dcasa.chofer.entrega``) y solo para
mostrarlo: el chofer de la pantalla ``/choferes`` no es usuario de Odoo y nunca llega a ver nada de esto.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_choferes.motor import reglas

# Cómo salió el viaje del chofer, en las palabras de la pantalla de los choferes.
ENTREGADA = 'entregada'
FALLIDAS = ('no_estuvo', 'devuelta')
TIPOS_AVISO = [
    ('ninguno', 'Sin viaje de chofer'),
    ('propuesto', 'Chofer propuesto'),
    ('sin_contacto', 'Chofer sin contacto ligado'),
    ('en_camino', 'Va en camino'),
    ('fallida', 'Viaje fallido'),
]


class DcasaEnvioPorPagarChofer(models.Model):
    _inherit = 'dcasa.envio.por.pagar'

    def _entrega_de_chofer(self):
        """La entrega del chofer de la salida que dio origen a esta deuda (vacía si no hay)."""
        self.ensure_one()
        salida = self.sudo().entrega_id
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        return Entrega.search([('picking_id', '=', salida.id)], limit=1) if salida else Entrega

    def _otros_choferes_de_la_venta(self, entrega):
        """Los choferes de OTROS viajes de la misma venta (una venta puede salir en dos viajes con dos choferes)."""
        self.ensure_one()
        otros = self.env['dcasa.chofer.entrega'].sudo().search([
            ('order_id', '=', self.sudo().orden_id.id), ('id', '!=', entrega.id), ('chofer_id', '!=', False),
            ('estado', 'in', ('tomada', ENTREGADA, *FALLIDAS))])
        return otros.chofer_id - entrega.chofer_id

    def _hora_del_viaje(self, momento):
        """«11/12/2026 14:30», en la hora de quien mira."""
        if not momento:
            return ''
        return fields.Datetime.context_timestamp(self, momento).strftime('%d/%m/%Y %H:%M')

    def _propuesta_de_chofer(self):
        """Qué se le dice a quien va a pagar y a quién se propone. ``{'tipo', 'chofer', 'texto'}``: ``chofer`` es el
        contacto (``res.partner``) que se propone, vacío si no se propone nada; ``texto`` ya viene en palabras de la
        pantalla (vacío si no hay nada que decir). No cambia nada en la base."""
        self.ensure_one()
        registro = self.sudo()
        sin_contacto = self.env['res.partner']
        entrega = registro._entrega_de_chofer()
        chofer = entrega.chofer_id
        if not entrega or not chofer:
            return {'tipo': 'ninguno', 'chofer': sin_contacto, 'texto': ''}
        if entrega.estado == 'tomada':
            texto = self.env._('El pedido todavía va en camino: lo lleva %s. Cuando marque «Entregado», aquí se '
                               'propone a quien lo llevó. Si pagas ya, escoge tú a quién.', chofer.name)
            return {'tipo': 'en_camino', 'chofer': sin_contacto, 'texto': texto}
        if entrega.estado in FALLIDAS:
            texto = self.env._(
                'El viaje salió «%(estado)s» (lo llevaba %(chofer)s). No propongo chofer: qué se le paga en un viaje '
                'fallido lo decide Gerencia, caso por caso.', estado=reglas.NOMBRES.get(entrega.estado, entrega.estado),
                chofer=chofer.name)
            if entrega.ultima_nota:
                texto += ' ' + self.env._('Nota del chofer: %s', entrega.ultima_nota)
            return {'tipo': 'fallida', 'chofer': sin_contacto, 'texto': texto}
        if entrega.estado != ENTREGADA:
            return {'tipo': 'ninguno', 'chofer': sin_contacto, 'texto': ''}
        contacto = chofer.contacto_pago_id
        servible = bool(contacto and contacto.active
                        and contacto.company_id in (self.env['res.company'], registro.company_id))
        aparte = ''
        otros = registro._otros_choferes_de_la_venta(entrega)
        if otros:
            aparte = ' ' + self.env._('Ojo: esta venta tuvo otro viaje con %s.', ', '.join(otros.mapped('name')))
        cuando = self._hora_del_viaje(entrega.cerrada_el)
        if servible:
            texto = self.env._(
                'Lo llevó %(chofer)s (entregado el %(cuando)s). Lo puse en «Chofer»: cámbialo si hace falta. No se '
                'paga nada hasta que toques «Pagar».', chofer=chofer.name, cuando=cuando) + aparte
            return {'tipo': 'propuesto', 'chofer': contacto, 'texto': texto}
        texto = self.env._(
            'Lo llevó %(chofer)s (entregado el %(cuando)s), pero su ficha no tiene un contacto para pagarle '
            '(Envíos › Choferes). Escoge a quién pagarle.', chofer=chofer.name, cuando=cuando) + aparte
        return {'tipo': 'sin_contacto', 'chofer': sin_contacto, 'texto': texto}


class DcasaEnvioPorPagarPagoChofer(models.TransientModel):
    _inherit = 'dcasa.envio.por.pagar.pago'

    # Solo cambia de dónde sale el valor de arranque; sigue siendo obligatorio y se puede cambiar.
    chofer_id = fields.Many2one(default=lambda self: self._chofer_para_pagar())
    chofer_aviso = fields.Text('Quién lo llevó', compute='_compute_chofer_aviso')
    chofer_aviso_tipo = fields.Selection(TIPOS_AVISO, compute='_compute_chofer_aviso')

    @api.model
    def _chofer_para_pagar(self):
        """El chofer con que abre la ventana: el que entregó el pedido (si tiene contacto ligado) o, si no se puede
        proponer a nadie, el chofer de siempre, como antes."""
        registro = self.env['dcasa.envio.por.pagar'].sudo().browse(
            self.env.context.get('default_registro_id')).exists()
        if registro:
            propuesta = registro._propuesta_de_chofer()
            if propuesta['chofer']:
                return propuesta['chofer'].sudo(False)
        return self._chofer_de_siempre()

    @api.depends('registro_id')
    def _compute_chofer_aviso(self):
        for ventana in self:
            propuesta = ventana.registro_id._propuesta_de_chofer() if ventana.registro_id else {
                'tipo': 'ninguno', 'texto': ''}
            ventana.chofer_aviso = propuesta['texto'] or False
            ventana.chofer_aviso_tipo = propuesta['tipo']
