"""La entrega a domicilio del último pedido de un cliente, SOLO LECTURA, para la gente del panel (pedido de la dueña,
2026-12-11): en el caso de la Zona de Ataque (la pantalla, ``ver_caso`` y ``ficha_del_caso``) y en la venta.

Las palabras son las de Mi cuenta (``motor/entrega_visible.py``): preparando / en camino / entregada / no pudimos
entregarla. **Nunca** el nombre, el teléfono ni la foto del chofer, ni las notas del libro, ni el número o el código de
la entrega: del chofer solo se lee el estado, el intento y cuándo se cerró. Es una lectura con ``sudo`` y una lista
blanca de claves; no cambia nada y un error aquí NUNCA tumba la pantalla (queda una advertencia y se ve como antes).

El módulo de la Zona (del que este depende) trae el gancho ``dcasa.za.caso._za_entrega_visible`` vacío; aquí se llena.
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.fields import Domain

from ..motor import entrega_visible as motor

_logger = logging.getLogger(__name__)

# Cuántas entregas del cliente se miran, a lo más, para encontrar el último pedido (un cliente real no llega ni cerca).
MAX_ENTREGAS_A_MIRAR = 100


class DcasaChoferEntregaVisible(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    @api.model
    def _visible_de_ordenes(self, ordenes):
        """``{orden.id: resumen}`` de las entregas a domicilio de estas ventas (``resumen`` según
        ``motor.entrega_visible.resumir``; las ventas sin entrega que cuente no salen). UNA sola búsqueda para todas.
        Solo lectura, con ``sudo``: quien llama decide quién lo ve."""
        if not ordenes:
            return {}
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()

        def fecha(momento):
            return motor.fecha_corta(H.a_local(momento, horario).date())
        entregas = self.sudo().search(
            [('order_id', 'in', ordenes.ids), ('estado', 'in', list(motor.ESTADOS_QUE_CUENTAN))], order='id')
        por_orden = {}
        for entrega in entregas:
            por_orden.setdefault(entrega.order_id.id, []).append({
                'estado': entrega.estado, 'intento': entrega.intento, 'cerrada_el': entrega.cerrada_el})
        salida = {}
        for orden_id, partes in por_orden.items():
            resumen = motor.resumir(partes, fecha)
            if resumen:
                salida[orden_id] = resumen
        return salida


class SaleOrderEntregaVisible(models.Model):
    _inherit = 'sale.order'

    dcasa_entrega_estado = fields.Selection(
        [(motor.PREPARANDO, 'Preparando'), (motor.EN_CAMINO, 'En camino'), (motor.ENTREGADA, 'Entregada'),
         (motor.NO_PUDIMOS, 'No pudimos entregarla')],
        'Entrega a domicilio (estado)', compute='_compute_dcasa_entrega', readonly=True,
        help='Cómo va la entrega con chofer de esta venta (solo lectura; lo marca el chofer desde «Mis entregas»). '
             'Vacío si la venta no tiene entrega a domicilio con chofer.')
    dcasa_entrega_titulo = fields.Char(
        'Entrega a domicilio', compute='_compute_dcasa_entrega', readonly=True,
        help='Lo mismo que ve el cliente en Mi cuenta: «Preparando tu pedido», «En camino», «Entregada» o «No pudimos '
             'entregarla». Nunca el nombre ni el teléfono del chofer.')

    @api.depends('state')
    def _compute_dcasa_entrega(self):
        resumenes = {}
        try:
            with self.env.cr.savepoint():
                resumenes = self.env['dcasa.chofer.entrega']._visible_de_ordenes(self.filtered('id'))
        except Exception:  # noqa: BLE001 - la venta se ve igual sin el dato de la entrega
            _logger.warning('Venta: no se pudo leer la entrega a domicilio.', exc_info=True)
        for orden in self:
            resumen = resumenes.get(orden.id)
            orden.dcasa_entrega_estado = resumen['estado'] if resumen else False
            titulo = resumen['titulo'] if resumen else ''
            if resumen and resumen.get('como_salio'):
                titulo = f"{titulo} ({resumen['como_salio']})"
            orden.dcasa_entrega_titulo = titulo or False


class ZaCasoEntregaVisible(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_entrega_visible(self):
        """Cómo va la entrega del ÚLTIMO pedido (confirmado, con entrega a domicilio con chofer) del cliente de este
        caso, o ``None`` si no tiene. ``{'pedido', 'estado', 'titulo', 'texto', 'fecha', 'partes', 'como_salio',
        'hay_que_escribir'}``: las palabras de Mi cuenta, el número de la venta y NADA del chofer."""
        self.ensure_one()
        caso = self.sudo()
        if not caso.partner_id:
            return None
        try:
            with self.env.cr.savepoint():
                return caso._za_entrega_visible_leer()
        except Exception:  # noqa: BLE001 - el caso se ve igual sin el dato de la entrega
            _logger.warning('Zona: no se pudo leer la entrega del último pedido del caso %s.', caso.id, exc_info=True)
            return None

    def _za_entrega_visible_leer(self):
        caso = self
        Entrega, Orden = self.env['dcasa.chofer.entrega'].sudo(), self.env['sale.order'].sudo()
        # Las ventas del cliente (o de su oportunidad), como las cotizaciones del caso (``_cotizaciones_abiertas``).
        suyas = Domain('order_id.partner_id', 'child_of', caso.partner_id.commercial_partner_id.ids)
        if caso.lead_id:
            suyas |= Domain('order_id.opportunity_id', '=', caso.lead_id.id)
        dominio = suyas & Domain('order_id.state', 'in', ('sale', 'done')) \
            & Domain('estado', 'in', list(motor.ESTADOS_QUE_CUENTAN))
        entregas = Entrega.search(dominio, order='id desc', limit=MAX_ENTREGAS_A_MIRAR)
        if not entregas:
            return None
        # El último pedido: el más reciente de los que tienen una entrega que cuente.
        ultimo = Orden.search([('id', 'in', entregas.order_id.ids)], order='date_order desc, id desc', limit=1)
        resumen = Entrega._visible_de_ordenes(ultimo).get(ultimo.id)
        if not resumen:
            return None
        return {'pedido': ultimo.name, **resumen}
