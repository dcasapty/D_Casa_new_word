"""La franja del pedido en la ficha del cliente: Pago → Bodega → Chofer (rediseño de Hillary, aprobado por el dueño el
2026-12-19).

* ``za_franja_pedido(caso_id)`` → ``None`` si el cliente no tiene un comprobante mandado a Caja ni una venta con pago
  confirmado (un cliente que solo preguntó o tiene una cotización no ve la franja). Si no, ``{orden, pago, bodega}``:

  - ``pago``: ``por_validar`` (comprobante en Caja, con cuánto lleva), ``pagado`` (Caja con un pago real o la pasarela
    de la web: ``_za_pago_confirmado``) o ``rechazado`` (con el motivo de Caja). **La Zona nunca valida pagos.**
  - ``bodega``: ``espera`` (sin pago), ``avisada`` (cuándo y si fue automático), ``salio`` (la salida de bodega se
    hizo) o ``por_avisar``.
  - ``chofer``: SIEMPRE viene (los 3 pasos se ven siempre, boceto de Hillary). Sin pago, ``espera`` («espera el
    pago», en gris). Con el pago, lo dice ``_za_franja_chofer``: aquí solo «listo para salir»; ``dcasa_choferes`` lo
    hereda con el estado de la entrega del chofer (con quién va, «Se devolvió», reprogramada…) y sus botones.
  - ``siguiente``: qué hacer ahora, en palabras sencillas (p. ej. con el pago rechazado: «Pídele otro comprobante»).

* ``za_avisar_a_bodega(caso_id, orden_id)`` → deja una nota en la salida de bodega del pedido para que alisten lo
  vendido (a Gerencia y a la jefatura de Inventario) y un asiento en el libro. No toca el inventario ni el pago. Solo
  con el pago confirmado. Se puede repetir («Avisar otra vez»).
* Cuando una venta de la Zona queda pagada (``_al_cerrarse_la_venta``), Bodega se avisa sola, una vez. Un fallo del
  aviso nunca hace fallar el pago.
"""
import logging

from markupsafe import Markup, escape

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

CLAVE_BODEGA = 'bodega_avisada'


def _iso(momento):
    """«2026-12-19T14:03:00Z» (el formato del contrato de la pantalla) o ``None``."""
    return H.a_iso(momento)


class ZaCasoFranjaPedido(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Lo que se lee
    # ------------------------------------------------------------------

    @api.private
    def _za_orden_de_la_franja(self):
        """La venta que la franja sigue: la del último comprobante mandado a Caja o, si no hay, la última venta del
        caso con pago confirmado. Vacío si no hay ninguna."""
        self.ensure_one()
        caso = self.sudo()
        comprobante = self.env['dcasa.za.comprobante'].sudo().search(
            [('caso_id', '=', caso.id)], order='enviado_en desc, id desc', limit=1)
        if comprobante:
            return comprobante.orden_id, comprobante
        ordenes = self.env['sale.order'].sudo().search(
            [('dcasa_za_caso_id', '=', caso.id), ('state', 'in', ('sale', 'done'))], order='date_order desc, id desc',
            limit=10)
        orden = next((o for o in ordenes if caso._za_pago_confirmado(o)), self.env['sale.order'])
        return orden, self.env['dcasa.za.comprobante']

    @api.private
    def _za_bodega_avisada(self, orden):
        """El último asiento de «Bodega avisada» de esta venta (o vacío)."""
        self.ensure_one()
        eventos = self.env['dcasa.za.evento'].sudo().search(
            [('caso_id', '=', self.id), ('tipo', '=', 'nota')], order='cuando desc, id desc', limit=50)
        return next((e for e in eventos if isinstance(e.datos, dict) and e.datos.get(CLAVE_BODEGA) == orden.id),
                    self.env['dcasa.za.evento'])

    @api.private
    def _za_salidas(self, orden):
        return orden.sudo().picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel')

    @api.private
    def _za_cuando_se_pago(self, orden, comprobante):
        """Cuándo quedó pagada (UTC): la hora en que Caja validó el comprobante o la de la transacción en línea."""
        self.ensure_one()
        if comprobante and comprobante.estado == 'validado' and comprobante.resuelto_en:
            return comprobante.resuelto_en
        orden = orden.sudo()
        hechas = orden.transaction_ids.filtered(lambda t: t.state == 'done')
        momentos = [t.last_state_change or t.create_date for t in hechas if t.last_state_change or t.create_date]
        # Un cobro que Caja registró en la factura (sin comprobante de la Zona): cuando lo registró.
        for factura in orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted'):
            momentos += [p.create_date for p in factura._get_reconciled_payments() if p.create_date]
        return max(momentos) if momentos else None

    @api.private
    def _za_franja_chofer(self, orden, pagado, bodega):
        """El paso del chofer de la franja. Sin pago, espera (en gris). Con el pago, «listo para salir»; el módulo de
        los choferes lo hereda con lo que de verdad pasa con la entrega y sus botones (``dcasa_choferes``)."""
        self.ensure_one()
        if not pagado:
            return {'estado': 'espera', 'texto': self.env._('Chofer'), 'detalle': self.env._('espera el pago'),
                    'acciones': [], 'avisos': []}
        return {'estado': 'lista', 'texto': self.env._('Chofer'), 'detalle': self.env._('listo para salir'),
                'acciones': [], 'avisos': []}

    @api.model
    def za_franja_pedido(self, caso_id, orden_id=None):
        """El detalle de los tres pasos (la línea del pedido lo abre al tocarlos). ``orden_id``: ese pedido del
        cliente; sin él, el del último comprobante o la última venta pagada del caso."""
        self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        if orden_id is None:
            orden, comprobante = caso._za_orden_de_la_franja()
        else:
            orden = self._za_orden_del_caso(caso, orden_id)
            comprobante = self.env['dcasa.za.comprobante'].sudo().search(
                [('orden_id', '=', orden.id)], order='id desc', limit=1)
        if not orden:
            return None
        # Lo mismo que dice la línea: un abono todavía no es «Pagado».
        paso = self.env['dcasa.pedido.linea']._pasos_de(orden)[orden.id]
        pagado = paso['pago'] == 'pagada'
        siguiente = ''
        if pagado:
            en_linea = comprobante.estado != 'validado' and bool(
                orden.sudo().transaction_ids.filtered(lambda t: t.state == 'done'))
            pago = {'estado': 'pagado', 'texto': self.env._('Pagado'),
                    'detalle': self.env._('en línea') if en_linea else self.env._('Caja'),
                    'cuando': _iso(caso._za_cuando_se_pago(orden, comprobante))}
        elif comprobante.estado == 'rechazado':
            pago = {'estado': 'rechazado', 'texto': self.env._('Rechazado'),
                    'detalle': comprobante.motivo_rechazo or '', 'cuando': _iso(comprobante.resuelto_en)}
            siguiente = self.env._('Caja lo rechazó: pídele al cliente otro comprobante (o que te diga cómo pagó) y '
                                   'mándalo a Caja otra vez.')
        elif comprobante.estado == 'pendiente':
            pago = {'estado': 'por_validar', 'texto': self.env._('Por validar'), 'detalle': self.env._('en Caja'),
                    'cuando': _iso(comprobante.enviado_en)}
        else:
            pago = {'estado': 'falta', 'detalle': '', 'cuando': None,
                    'texto': self.env._('Solo un abono: falta completarlo') if paso['pago'] == 'abono'
                    else self.env._('Falta el pago')}
        if not pagado:
            bodega = {'estado': 'espera', 'texto': self.env._('Bodega'), 'detalle': self.env._('espera el pago'),
                      'puede_avisar': False}
        else:
            salidas = caso._za_salidas(orden)
            aviso = caso._za_bodega_avisada(orden)
            if salidas and any(p.state == 'done' for p in salidas):
                bodega = {'estado': 'salio', 'texto': self.env._('Salió de bodega')}
            elif aviso:
                bodega = {'estado': 'avisada', 'texto': self.env._('Bodega avisada'),
                          'detalle': self.env._('automático') if aviso.canal == 'sistema'
                          else aviso.usuario_id.name or '',
                          'cuando': _iso(aviso.cuando)}
            else:
                bodega = {'estado': 'por_avisar', 'texto': self.env._('Bodega'),
                          'detalle': self.env._('sin avisar todavía')}
            bodega['puede_avisar'] = bool(salidas) and bodega['estado'] != 'salio'
        # Con un abono, el módulo de los choferes dice qué falta (o con quién va, si Gerencia ya la mandó).
        con_abono = paso['pago'] == 'abono' and self.env['dcasa.pedido.linea']._con_chofer()
        chofer = caso._za_franja_chofer(orden, pagado or con_abono, bodega)
        return {'orden': {'id': orden.id, 'numero': orden.name}, 'pago': pago, 'bodega': bodega, 'chofer': chofer,
                'siguiente': siguiente}

    # ------------------------------------------------------------------
    # Avisar a Bodega
    # ------------------------------------------------------------------

    @api.private
    def _za_quienes_alistan(self):
        """Gerencia y la jefatura de Inventario: los mismos que reciben los avisos de Bodega en las entregas."""
        grupos = [self.env.ref(x, raise_if_not_found=False) for x in
                  ('stock.group_stock_manager', 'dcasa_base.group_gerencia')]
        usuarios = self.env['res.users'].sudo()
        for grupo in filter(None, grupos):
            usuarios |= grupo.sudo().all_user_ids if 'all_user_ids' in grupo._fields else grupo.sudo().user_ids
        return usuarios.filtered(lambda u: u.active and not u.share and not u._is_superuser())

    @api.private
    def _za_avisar_a_bodega(self, orden, usuario=None, automatico=False):
        """La nota en cada salida de bodega del pedido y el asiento en el libro. Devuelve cuántas salidas avisó."""
        self.ensure_one()
        salidas = self._za_salidas(orden).filtered(lambda p: p.state != 'done')
        if not salidas:
            return 0
        lineas = orden.sudo().order_line.filtered(
            lambda linea: linea.product_id and not linea.display_type and linea.product_id.type != 'service')
        productos = ', '.join(f'{linea.product_uom_qty:g} × {linea.product_id.display_name}' for linea in lineas[:6])
        titulo = self.env._('Venta %s pagada: a alistar.', orden.name)
        detalle = self.env._('Lo vendido: %s.', productos) if productos else ''
        destinatarios = self._za_quienes_alistan()
        for salida in salidas:
            salida.sudo().message_post(
                body=Markup('<p>📦 <b>%s</b><br/>%s</p>') % (escape(titulo), escape(detalle)),
                partner_ids=destinatarios.partner_id.ids, subtype_xmlid='mail.mt_note', message_type='comment',
                author_id=(usuario.partner_id.id if usuario and not automatico else
                           self.env.ref('base.partner_root').id))
        self.env['dcasa.za.evento']._anotar(
            self, 'nota', 'sistema' if automatico else 'pantalla',
            self.env._('Bodega avisada para alistar %(orden)s%(como)s.', orden=orden.name,
                       como=self.env._(' (automático)') if automatico else ''),
            self.env['res.users'] if automatico else usuario, datos={CLAVE_BODEGA: orden.id})
        return len(salidas)

    @api.model
    def za_avisar_a_bodega(self, caso_id, orden_id):
        usuario = self._za_quien(permitir_agente=False, escribe=True)
        caso = self._za_caso_para(caso_id, abierto=False)
        if isinstance(orden_id, bool) or not isinstance(orden_id, int):
            raise UserError(self.env._('Esa venta no existe.'))
        orden = self.env['sale.order'].sudo().browse(orden_id).exists()
        if not orden or not caso._za_es_del_cliente(orden):
            raise UserError(self.env._('Esa venta no es de este cliente.'))
        if not caso._za_pago_confirmado(orden):
            raise UserError(self.env._('Bodega se avisa cuando Caja confirma el pago.'))
        if not caso._za_avisar_a_bodega(orden, usuario=usuario):
            raise UserError(self.env._('Esta venta no tiene nada pendiente en bodega.'))
        return self.za_franja_pedido(caso.id, orden.id)

    def _al_cerrarse_la_venta(self, orden):
        resultado = super()._al_cerrarse_la_venta(orden)
        if isinstance(resultado, dict) and resultado.get('ya_estaba'):
            return resultado
        for caso in self:
            try:
                with self.env.cr.savepoint():
                    if not caso._za_bodega_avisada(orden):
                        caso._za_avisar_a_bodega(orden, automatico=True)
            except Exception:   # noqa: BLE001 — el aviso a Bodega nunca hace fallar el pago
                _logger.warning('Zona de Ataque: no se pudo avisar a Bodega de la venta %s.', orden.id, exc_info=True)
        return resultado
