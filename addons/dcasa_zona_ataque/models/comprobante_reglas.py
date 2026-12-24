"""LAS reglas de «Mandar a Caja», en un solo lugar (2026-12-22), como ``dcasa.enlace.pago`` y ``dcasa.envio.reglas``.
Las usan la Zona (``cierre_api.py``), Conversaciones (``comprobante_conversaciones.py``) y «Mis pedidos»
(``dcasa_choferes``). Aquí **no** se mira quién llama ni de quién es el chat: eso lo revisa cada puerta antes.

Lo que nunca cambia, venga de donde venga:

* el comprobante queda SENSIBLE desde que se manda: ningún agente de IA lo ve (ni su imagen ni el texto del mensaje);
* no sale sin decir cómo se entrega (``_dcasa_falta_entrega``) ni dos veces por el mismo mensaje (también lo cuida un
  índice de la base);
* una cédula no es un comprobante;
* quien lo manda no lo valida (``comprobante._exigir_caja``) y aquí no se registra ningún pago.

``caso``: si la venta es de un caso de la Zona, queda marcada como suya, igual que siempre. Sin caso, no se marca
nada: de quién es la comisión lo dice quién la vendió (``atribucion_propia.py``)."""
import logging

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA
from odoo.exceptions import UserError

from .comprobante import FORMAS

_logger = logging.getLogger(__name__)

ESTADOS_PARA_COBRAR = ('draft', 'sent', 'sale')


class ComprobanteReglas(models.AbstractModel):
    _name = 'dcasa.comprobante.reglas'
    _description = 'Reglas de mandar un comprobante a Caja'

    @api.private
    @api.model
    def _pagado_completo(self, orden):
        """¿El pedido ya está pagado COMPLETO? Un pago real (no una nota de crédito) que no deja nada por cobrar ni por
        facturar, o el total pagado en línea."""
        orden = orden.sudo()
        moneda = orden.currency_id
        en_linea = sum(orden.transaction_ids.filtered(lambda t: t.state == 'done').mapped('amount'))
        if en_linea and moneda.compare_amounts(en_linea, orden.amount_total) >= 0:
            return True
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        return bool(facturas) and orden.invoice_status != 'to invoice' \
            and moneda.is_zero(sum(facturas.mapped('amount_residual'))) \
            and self.env['dcasa.za.caso']._za_pago_confirmado(orden)

    @api.private
    @api.model
    def _exigir_comprobante(self, mensaje, chats):
        """``mensaje`` es del cliente, de uno de esos chats, con una foto o un archivo que puede ser un comprobante."""
        if not mensaje or mensaje.conversacion_id not in chats or mensaje.autor != 'cliente' \
                or mensaje.tipo != 'mensaje' or not mensaje.adjunto_ids:
            raise UserError(self.env._('Ese no es un mensaje del cliente con un comprobante (una foto o un archivo).'))
        if not mensaje.adjunto_ids._dcasa_puede_ser_comprobante():
            raise UserError(self.env._('Eso no es un comprobante de pago: está marcado como cédula u otro documento. '
                                       'Si sí lo es, tócale «Sí es un comprobante» debajo de la foto.'))

    @api.private
    @api.model
    def _marcar(self, mensaje, es):
        """Una persona dice si la foto es un comprobante. Lo que Caja ya tiene no se cambia desde aquí."""
        if self.env['dcasa.za.comprobante'].sudo().search_count(
                [('mensaje_id', '=', mensaje.id), ('estado', 'in', ('pendiente', 'validado'))], limit=1):
            raise UserError(self.env._('Ese comprobante ya lo tiene Caja.'))
        mensaje._decir_si_es_comprobante(es)
        return {'mensaje_id': mensaje.id, 'es': es}

    @api.private
    @api.model
    def _mandar(self, orden, mensaje, chats, forma, usuario, desde, caso=None):
        """Manda a Caja el comprobante de ``mensaje`` para ``orden``. Devuelve ``{comprobante, ya_estaba}``. Corre con
        ``sudo``, a nombre de ``usuario``; la puerta ya comprobó quién es y que la venta y el chat son de ese
        cliente."""
        env = self.env
        if forma is not None and forma not in dict(FORMAS):
            raise UserError(env._('«forma» es una de estas: %s.', ', '.join(dict(FORMAS))))
        self._exigir_comprobante(mensaje, chats)
        # Dos toques a la vez sobre la misma venta van uno detrás del otro.
        env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [orden.id])
        if orden.state not in ESTADOS_PARA_COBRAR:
            raise UserError(env._('La venta %s está cancelada o cerrada.', orden.name))
        if orden.currency_id.compare_amounts(orden.amount_total, 0) <= 0:
            raise UserError(env._('La venta %s no tiene nada que cobrar.', orden.name))
        if caso:
            caso._za_exigir_que_no_sea_ajena(caso, orden)
        Comprobante = env['dcasa.za.comprobante']
        existente = Comprobante.search([('mensaje_id', '=', mensaje.id), ('estado', '!=', 'rechazado')], limit=1)
        if existente:
            return {'comprobante': existente._como_dict(), 'ya_estaba': True}
        if not caso and self._pagado_completo(orden):
            raise UserError(env._('La venta %s ya está pagada completa: no hay nada que mandar a Caja.', orden.name))
        falta = env['dcasa.za.caso']._za_lo_que_falta_para_entregar(orden)
        if falta:
            # Plan pago → chofer (2026-12-18): sin esto Bodega la deja en «Sin definir» y no le cae a ningún chofer.
            # Desde el 2026-12-19, a domicilio también hace falta la ubicación exacta (``entrega_obligatoria.py``).
            raise UserError(env._('Antes de mandar el comprobante a Caja, %s', falta))
        if caso:
            caso._za_marcar_venta(caso, orden)
        # El comprobante es sensible desde que se manda a Caja: ningún agente lo ve (ni su texto).
        mensaje.adjunto_ids.write({'dcasa_sensible': True})
        mensaje.with_context(**{CLAVE_SISTEMA: True}).write({'tiene_sensible': True})
        comprobante = Comprobante.create({
            'caso_id': caso.id if caso else False, 'orden_id': orden.id, 'mensaje_id': mensaje.id,
            'forma': forma or False, 'adjunto_ids': [(6, 0, mensaje.adjunto_ids.ids)], 'enviado_por': usuario.id,
            'desde': desde})
        factura = comprobante._factura_para_cobrar()
        comprobante.write({
            'factura_id': factura.id or False,
            'monto_esperado': factura.amount_residual if factura else orden.amount_total})
        self._avisar_a_caja(comprobante)
        env['dcasa.za.evento']._anotar(
            caso or None, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
            env._('Mandó a Caja el comprobante de %s.', orden.name) if desde == 'zona'
            else env._('Mandó a Caja el comprobante de %s desde Conversaciones.', orden.name), usuario,
            datos={'comprobante_id': comprobante.id, 'orden_id': orden.id, 'desde': desde},
            cliente=comprobante.partner_id)
        return {'comprobante': comprobante._como_dict(), 'ya_estaba': False}

    @api.private
    @api.model
    def _avisar_a_caja(self, comprobante):
        """Avisa a Caja, con lo mínimo (quién, qué pedido y cuánto; nada del comprobante): por Telegram y, si a nadie le
        llegó, con una tarea en el pedido. Nunca falla."""
        comprobante = comprobante.sudo()
        grupo = self.env.ref('dcasa_base.group_caja')
        # Texto ⚠6: solo personas reales de Caja (ni agentes de IA ni el usuario técnico).
        cajas = self.env['res.users'].sudo().search([('all_group_ids', 'in', grupo.ids), ('share', '=', False)])
        cajas = cajas.filtered(lambda u: not u._is_superuser() and not u._brian_es_agente())
        orden, cliente = comprobante.orden_id, comprobante.partner_id.display_name
        texto = self.env._(
            '💵 Comprobante por validar: %(cliente)s, pedido %(orden)s, esperado $%(monto)s. Ábrelo en Facturación › '
            'Clientes › Comprobantes de la Zona.', cliente=cliente, orden=orden.name,
            monto=f'{comprobante.monto_esperado:,.2f}')
        enviados = self.env['dcasa.za.caso']._za_avisar_a(cajas, texto)
        if enviados:
            return enviados
        try:
            with self.env.cr.savepoint():
                for caja in cajas[:3]:
                    # Texto ⚠7: sin el correo automático «le acaba de asignar la siguiente actividad».
                    orden.with_context(mail_activity_quick_update=True).activity_schedule(
                        'mail.mail_activity_data_todo', user_id=caja.id, summary=self.env._(
                            'Validar el comprobante de %s', cliente)[:200],
                        note=self.env._('Te mandaron un comprobante de pago: míralo en Facturación › Clientes › '
                                        'Comprobantes de la Zona.'))
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Comprobantes: no se pudo dejar la tarea para Caja.', exc_info=True)
        return 0
