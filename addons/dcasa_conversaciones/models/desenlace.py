"""En qué quedó cada conversación: ✅ Compró · 🚚 En entrega / 📦 Entregado · ❌ Perdido · ⏰ Volver a escribir el…
(decisión del dueño, 2026-12-19; el vocabulario y las reglas puras están en ``desenlace_reglas.py`` y son los mismos de
la Zona de Ataque).

* **Compró** lo pone el sistema solo (``_desenlace_por_compras``): con el cobro (el gancho de la conciliación, aquí
  abajo) y una vez por hora (el cron), a las conversaciones de un cliente que tiene una venta confirmada con pago
  recibido, si el cliente escribió por esa conversación en los 30 días antes de la venta. Una decisión de una persona
  tomada DESPUÉS de esa venta (por ejemplo «Perdido» por otra cosa) no se pisa. Una persona puede marcarlo a mano con
  una nota (``marcar_desenlace``), nunca un agente de IA.
* **En entrega / Entregado** no se marcan: salen de las salidas de bodega de esa venta (solo lectura).
* **Perdido** (con motivo) y **Volver a escribir el…** los pone una persona. «Volver a escribir» esconde la conversación
  de la lista de siempre hasta ese día (se ve con el filtro «En qué quedó» o buscándola); si el cliente escribe antes,
  vuelve sola. Si el cliente escribe después de «Perdido», el desenlace se quita: volvió.
* Nada de esto toca ventas, pagos, comisiones ni el reparto: solo dice en qué quedó.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ConcurrencyError, UserError
from odoo.fields import Domain
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from . import desenlace_reglas as D

_logger = logging.getLogger(__name__)

MAX_NOTA_DESENLACE = 300
# Lo que el cron mira hacia atrás en cada vuelta (cada hora): dos días bastan para cubrir una vuelta que no corrió.
DIAS_DEL_CRON = 2
ACCIONES = (D.COMPRO, D.PERDIDO, D.VOLVER, 'seguir')


def dominio_pago_recibido(env):
    """Los pedidos con pago recibido: la MISMA definición de la tienda (``sale.order._dcasa_dominio_con_pago`` de
    ``website_dcasa``: una transacción autorizada o cobrada, o una factura de cliente publicada con cobro: abonada, en
    proceso de pago o pagada). Si ese módulo no está, la misma regla escrita aquí."""
    Orden = env['sale.order']
    if hasattr(Orden, '_dcasa_dominio_con_pago'):
        return Orden._dcasa_dominio_con_pago()
    return (
        Domain('transaction_ids', 'any!', [('state', 'in', ('authorized', 'done'))])
        | Domain('order_line', 'any!', [('invoice_lines', 'any', [('move_id', 'any', [
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
            ('payment_state', 'in', ('partial', 'in_payment', 'paid'))])])]))


def entrega_de(orden):
    """``en_entrega`` · ``entregado`` · ``None``: de las salidas de bodega (a clientes) de la venta (solo lectura)."""
    orden = orden.sudo()
    if not orden or 'picking_ids' not in orden._fields:
        return None
    salidas = orden.picking_ids.filtered(lambda salida: salida.picking_type_code == 'outgoing')
    return D.estado_de_entrega(salidas.mapped('state'))


def es_agente_de_ia(usuario):
    """¿Es un agente de IA (un usuario agente de Brian)? Un agente nunca marca «Compró» a mano."""
    metodo = getattr(usuario, '_brian_es_agente', None)
    return bool(metodo and metodo())


class DcasaConversacionDesenlace(models.Model):
    _inherit = 'dcasa.conversacion'

    desenlace = fields.Selection(D.DESENLACES, 'En qué quedó', readonly=True, index=True, copy=False)
    desenlace_motivo = fields.Selection(D.MOTIVOS_DE_PERDIDA, 'Por qué se perdió', readonly=True, copy=False)
    desenlace_nota = fields.Char('Nota del desenlace', readonly=True, copy=False)
    desenlace_en = fields.Datetime('Desenlace desde', readonly=True, copy=False)
    desenlace_por_id = fields.Many2one('res.users', 'Lo marcó', readonly=True, ondelete='set null', copy=False)
    desenlace_auto = fields.Boolean('Lo marcó el sistema', readonly=True, copy=False)
    volver_el = fields.Datetime('Volver a escribir el', readonly=True, copy=False)
    desenlace_orden_id = fields.Many2one(
        'sale.order', 'Venta con que compró', readonly=True, ondelete='set null', copy=False,
        help='La venta confirmada y con pago recibido con que el cliente compró (la pone el sistema solo).')

    # ------------------------------------------------------------------
    # Lo que ve la pantalla
    # ------------------------------------------------------------------

    @api.private
    def _desenlace_como_dict(self, ahora=None):
        """En qué quedó, como lo pinta la pantalla. Sin consultas por fila salvo la entrega de una venta que compró."""
        self.ensure_one()
        ahora = ahora or fields.Datetime.now()
        conv = self.sudo()
        orden = conv.desenlace_orden_id
        entrega = entrega_de(orden) if conv.desenlace == D.COMPRO and orden else None
        return {
            'clave': conv.desenlace or None,
            'etiqueta': D.etiqueta(conv.desenlace, entrega, conv.volver_el, ahora),
            'entrega': entrega,
            'motivo': conv.desenlace_motivo or None,
            'motivo_nombre': dict(D.MOTIVOS_DE_PERDIDA).get(conv.desenlace_motivo, ''),
            'nota': conv.desenlace_nota or '',
            'volver_el': fields.Datetime.to_string(conv.volver_el) if conv.volver_el else None,
            'dormido': D.dormido(conv.desenlace, conv.volver_el, ahora),
            'orden': orden.name if orden else None,
            'a_mano': bool(conv.desenlace and not conv.desenlace_auto),
            'por': conv.desenlace_por_id.name or '',
            'ayuda': D.AYUDA,
        }

    def _resumen_panel(self, sin_leer=None):
        resumen = super()._resumen_panel(sin_leer)
        resumen['desenlace'] = self._desenlace_como_dict()
        return resumen

    @api.model
    def _dominio_panel(self, filtros):
        """El filtro «En qué quedó» (``desenlace``: compro · perdido · volver · sin) y, sin ese filtro ni búsqueda, la
        lista de siempre esconde las que quedaron para «Volver a escribir» un día que todavía no llega."""
        filtros = dict(filtros) if isinstance(filtros, dict) else filtros
        pedido = filtros.pop('desenlace', None) if isinstance(filtros, dict) else None
        dominio = super()._dominio_panel(filtros)
        if pedido:
            if pedido not in (D.COMPRO, D.PERDIDO, D.VOLVER, 'sin'):
                raise UserError(self.env._('Desenlace desconocido: %s.', pedido))
            dominio = dominio + [('desenlace', '=', False if pedido == 'sin' else pedido)]
        elif not (isinstance(filtros, dict) and filtros.get('busqueda')):
            dominio = dominio + ['|', '|', ('desenlace', '!=', D.VOLVER), ('volver_el', '=', False),
                                 ('volver_el', '<=', fields.Datetime.now())]
        return dominio

    # ------------------------------------------------------------------
    # Marcarlo a mano (la pantalla)
    # ------------------------------------------------------------------

    @api.model
    def marcar_desenlace(self, conversacion_id, desenlace, motivo=None, fecha=None, nota=None):
        """En qué quedó, a mano: ``compro`` (solo una persona y con nota: ya pagó y el sistema no lo ve), ``perdido``
        (con motivo), ``volver`` (con ``fecha`` AAAA-MM-DD) o ``seguir`` (quita el desenlace). Devuelve la fila."""
        conv = self._para_panel(conversacion_id, escritura=True)
        usuario = self.env.user
        if desenlace not in ACCIONES:
            raise UserError(self.env._('Eso no es un desenlace. Los que hay: %s.', ', '.join(ACCIONES)))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        nota = ' '.join((nota or '').split())[:MAX_NOTA_DESENLACE]
        ahora = fields.Datetime.now()
        valores = {'desenlace_en': ahora, 'desenlace_por_id': usuario.id, 'desenlace_auto': False,
                   'desenlace_motivo': False, 'desenlace_nota': nota or False, 'volver_el': False,
                   'desenlace_orden_id': False}
        if desenlace == D.COMPRO:
            if es_agente_de_ia(usuario):
                raise AccessError(self.env._('Un agente de IA no marca «Compró» a mano: se marca solo cuando entra el '
                                             'pago, o lo marca una persona.'))
            if not nota:
                raise UserError(self.env._('Escribe una nota: cómo sabes que ya compró (por ejemplo, «pagó en '
                                           'tienda, factura pendiente»).'))
            valores['desenlace'] = D.COMPRO
            texto = self.env._('%(quien)s marcó «✅ Compró» a mano: %(nota)s', quien=usuario.name, nota=nota)
        elif desenlace == D.PERDIDO:
            if motivo not in dict(D.MOTIVOS_DE_PERDIDA):
                raise UserError(self.env._('Elige por qué se perdió: %s.', ', '.join(
                    nombre for _clave, nombre in D.MOTIVOS_DE_PERDIDA)))
            valores.update({'desenlace': D.PERDIDO, 'desenlace_motivo': motivo})
            texto = self.env._('%(quien)s marcó «❌ Perdió interés» (%(motivo)s).', quien=usuario.name,
                               motivo=dict(D.MOTIVOS_DE_PERDIDA)[motivo])
        elif desenlace == D.VOLVER:
            momento, error = D.leer_fecha_de_volver(fecha, ahora)
            if error:
                raise UserError(error)
            valores.update({'desenlace': D.VOLVER, 'volver_el': momento})
            texto = self.env._('%(quien)s la dejó para volver a escribir el %(dia)s.', quien=usuario.name,
                               dia=D.texto_de_fecha(momento))
        else:
            valores.update({'desenlace': False, 'desenlace_en': False, 'desenlace_por_id': False,
                            'desenlace_nota': False})
            texto = self.env._('%s quitó «en qué quedó»: la conversación sigue.', usuario.name)
        conv.sudo().write(valores)
        conv._aviso(texto)
        conv._notificar_panel('estado')
        return conv._resumen_panel()

    # ------------------------------------------------------------------
    # Lo que lo cambia solo
    # ------------------------------------------------------------------

    def _despues_de_mensaje(self, mensaje):
        """Si el cliente escribe, vuelve: «Perdido» y «Volver a escribir» se quitan. Si la vendedora le escribe ya
        llegado el día de «Volver a escribir», también (ya le volvió a escribir)."""
        super()._despues_de_mensaje(mensaje)
        conv = self.sudo()
        if not conv.desenlace or conv.desenlace == D.COMPRO:
            return
        if mensaje.autor == 'cliente' or (mensaje.autor == 'vendedora' and conv.desenlace == D.VOLVER
                                          and conv.volver_el and conv.volver_el <= fields.Datetime.now()):
            conv.write({'desenlace': False, 'desenlace_motivo': False, 'desenlace_nota': False, 'volver_el': False,
                        'desenlace_en': False, 'desenlace_por_id': False, 'desenlace_auto': False})

    @api.model
    def _desenlace_por_compras(self, partners=None, desde=None):
        """Marca «✅ Compró» (solo, sin persona) en las conversaciones de los clientes que tienen una venta confirmada
        con pago recibido desde ``desde`` (si no, los últimos días del cron). Con ``partners``, solo de esos clientes
        (sus empresas). En lote: una búsqueda de ventas, una de conversaciones y una escritura por venta. Idempotente.
        Devuelve cuántas conversaciones marcó."""
        Orden = self.env['sale.order'].sudo()
        desde = desde or fields.Datetime.now() - timedelta(days=DIAS_DEL_CRON)
        dominio = Domain('state', 'in', ('sale', 'done')) & Domain('date_order', '>=', desde) \
            & dominio_pago_recibido(self.env)
        if partners is not None:
            comerciales = partners.sudo().commercial_partner_id
            if not comerciales:
                return 0
            dominio &= Domain('partner_id.commercial_partner_id', 'in', comerciales.ids)
        ordenes = Orden.search_fetch(dominio, ['partner_id', 'date_order'], order='date_order desc, id desc')
        if not ordenes:
            return 0
        ultima = {}
        for orden in ordenes:   # la más reciente de cada cliente (vienen de la más nueva a la más vieja)
            ultima.setdefault(orden.partner_id.commercial_partner_id.id, orden)
        conversaciones = self.sudo().search_fetch(
            [('partner_id.commercial_partner_id', 'in', list(ultima))],
            ['partner_id', 'desenlace', 'desenlace_en', 'desenlace_auto', 'desenlace_orden_id', 'ultima_actividad'])
        por_orden = {}
        for conv in conversaciones:
            orden = ultima.get(conv.partner_id.commercial_partner_id.id)
            if not orden or conv.desenlace_orden_id == orden:
                continue
            # Una decisión de una persona tomada después de esa venta se respeta.
            if conv.desenlace and not conv.desenlace_auto and conv.desenlace_en \
                    and conv.desenlace_en >= orden.date_order:
                continue
            # Solo si el cliente escribió por aquí en los 30 días antes de comprar (la compra es de este episodio).
            if not conv.ultima_actividad or \
                    conv.ultima_actividad < orden.date_order - timedelta(days=D.DIAS_DEL_EPISODIO):
                continue
            por_orden.setdefault(orden, []).append(conv.id)
        ahora = fields.Datetime.now()
        marcadas = 0
        for orden, ids in por_orden.items():
            convs = self.sudo().browse(ids)
            convs.write({'desenlace': D.COMPRO, 'desenlace_orden_id': orden.id, 'desenlace_en': ahora,
                         'desenlace_auto': True, 'desenlace_por_id': False, 'desenlace_motivo': False,
                         'desenlace_nota': False, 'volver_el': False})
            marcadas += len(convs)
        return marcadas

    @api.model
    def _cron_desenlace(self):
        """Cada hora: «Compró» en las conversaciones de quien pagó hace poco (red de seguridad del cobro)."""
        marcadas = self._desenlace_por_compras()
        if marcadas:
            _logger.info('Conversaciones: %s marcadas «Compró» por ventas pagadas.', marcadas)
        return marcadas


class AccountMoveLineDesenlace(models.Model):
    _inherit = 'account.move.line'

    def _reconcile_post_hook(self, data):
        """Al conciliarse un cobro con una factura de cliente: las conversaciones de ese cliente quedan «Compró». Es un
        extra: nunca hace fallar un pago (savepoint)."""
        resultado = super()._reconcile_post_hook(data)
        facturas = self.move_id.filtered(lambda m: m.move_type == 'out_invoice' and m.state == 'posted'
                                         and m.payment_state in ('partial', 'in_payment', 'paid'))
        if facturas:
            try:
                with self.env.cr.savepoint():
                    self.env['dcasa.conversacion']._desenlace_por_compras(
                        facturas.sudo().commercial_partner_id,
                        desde=fields.Datetime.now() - timedelta(days=D.DIAS_DEL_EPISODIO))
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise      # Odoo repite el cobro con una foto nueva de la base
            except Exception:   # noqa: BLE001 — el desenlace nunca frena un cobro
                _logger.exception('Conversaciones: no pude marcar «Compró» al conciliar un cobro.')
        return resultado
