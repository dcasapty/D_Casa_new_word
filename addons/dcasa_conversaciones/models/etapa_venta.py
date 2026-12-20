"""La etiqueta de venta en Conversaciones (pedido del dueño, 2026-12-20; las reglas puras en ``etapa_venta_reglas.py``).

Una sola etiqueta por conversación (``etapa_venta``), la misma que ve la Zona de Ataque en el caso del cliente
(``dcasa_zona_ataque/models/etapa_venta.py`` la copia en los dos sentidos: lo que pone Hillary lo ven las vendedoras y
al
revés).

* **El desenlace es parte de la etiqueta.** «En qué quedó» (``desenlace.py``) sigue guardando lo que ya guardaba (la
  venta con que compró, el motivo de la pérdida, el día de volver a escribir) y cada cambio suyo se refleja aquí:
  Compró → «Compró» (o el paso de la entrega en que va), Perdido → «Perdió interés», Volver a escribir → «Seguimiento»
  con su fecha. Por eso «Perdió interés» pide el motivo y «Seguimiento» con fecha la esconde hasta ese día.
* **Lo automático** (``_cron_desenlace``, cada hora, y los ganchos del cobro y del chofer): la cadena de la compra
  (Compró → Espera envío → Ya tiene su pedido → Completado) y «No responde». Lo que puso una persona solo lo cambia la
  cadena de la compra, que solo avanza.
* **Ajustes** (parámetros del sistema; los valores de fábrica entre paréntesis): ``dcasa_conversaciones.
  etapa_no_responde_dias`` (3; 0 lo apaga) y ``dcasa_conversaciones.etapa_completado_solo`` («si»; «no» deja «Ya tiene
  su pedido» hasta que una persona ponga «Completado»).
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ConcurrencyError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from . import desenlace_reglas as D
from . import etapa_venta_reglas as EV
from .desenlace import MAX_NOTA_DESENLACE, es_agente_de_ia

_logger = logging.getLogger(__name__)

PARAM_DIAS_NO_RESPONDE = 'dcasa_conversaciones.etapa_no_responde_dias'
PARAM_COMPLETADO_SOLO = 'dcasa_conversaciones.etapa_completado_solo'
# Mientras la etiqueta se pone desde el desenlace (o al revés), el espejo no vuelve a correr.
CLAVE_SIN_ESPEJO = 'dcasa_etapa_venta_sin_espejo'
LIMITE_DEL_CRON = 500
LIMITE_NO_RESPONDE = 2000
QUITAR = 'sin'


def dias_no_responde(env):
    """Los días del ajuste «No responde» (0 = apagado). Un valor que no es un número es el de fábrica."""
    valor = env['ir.config_parameter'].sudo().get_param(PARAM_DIAS_NO_RESPONDE, str(EV.DIAS_NO_RESPONDE))
    try:
        return max(0, int(str(valor).strip()))
    except ValueError:
        return EV.DIAS_NO_RESPONDE


def completado_solo(env):
    return env['ir.config_parameter'].sudo().get_param(PARAM_COMPLETADO_SOLO, 'si') != 'no'


class DcasaConversacionEtapaVenta(models.Model):
    _inherit = 'dcasa.conversacion'

    etapa_venta = fields.Selection(EV.ETAPAS, 'Etiqueta de venta', readonly=True, index=True, copy=False)
    etapa_venta_en = fields.Datetime('Etiqueta desde', readonly=True, copy=False)
    etapa_venta_por_id = fields.Many2one('res.users', 'Puso la etiqueta', readonly=True, ondelete='set null',
                                         copy=False)
    etapa_venta_auto = fields.Boolean('Etiqueta puesta por el sistema', readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Lo que ve la pantalla
    # ------------------------------------------------------------------

    @api.private
    def _etapa_venta_como_dict(self):
        self.ensure_one()
        conv = self.sudo()
        fecha = conv.volver_el if conv.etapa_venta == EV.SEGUIMIENTO and conv.desenlace == D.VOLVER else False
        return EV.como_dict(conv.etapa_venta, conv.etapa_venta_auto, conv.etapa_venta_por_id.name or '',
                            fields.Datetime.to_string(conv.etapa_venta_en) if conv.etapa_venta_en else None,
                            fields.Datetime.to_string(fecha) if fecha else None)

    def _resumen_panel(self, sin_leer=None):
        resumen = super()._resumen_panel(sin_leer)
        resumen['etapa_venta'] = self._etapa_venta_como_dict()
        return resumen

    @api.model
    def iniciar_panel(self):
        datos = super().iniciar_panel()
        datos['etapas_venta'] = {'opciones': EV.opciones(), 'motivos': [
            {'clave': clave, 'nombre': nombre} for clave, nombre in D.MOTIVOS_DE_PERDIDA], 'ayuda': EV.AYUDA}
        return datos

    @api.model
    def _dominio_panel(self, filtros):
        """El filtro «Etiqueta de venta» (``etapa_venta``: una de las once o ``sin``), para las vendedoras."""
        filtros = dict(filtros) if isinstance(filtros, dict) else filtros
        pedido = filtros.pop('etapa_venta', None) if isinstance(filtros, dict) else None
        dominio = super()._dominio_panel(filtros)
        if pedido:
            if pedido != QUITAR and not EV.es_valida(pedido):
                raise UserError(self.env._('Esa etiqueta de venta no existe: %s.', pedido))
            dominio = dominio + [('etapa_venta', '=', False if pedido == QUITAR else pedido)]
        return dominio

    # ------------------------------------------------------------------
    # Ponerla (la pantalla)
    # ------------------------------------------------------------------

    @api.model
    def poner_etapa_venta(self, conversacion_id, etapa, motivo=None, fecha=None, nota=None):
        """La etiqueta de venta, a mano (un toque en la ficha). ``perdio_interes`` pide ``motivo`` (es «Perdido»);
        ``seguimiento`` con ``fecha`` (AAAA-MM-DD) la esconde hasta ese día; ``compro`` y ``completado`` piden una nota
        si el sistema todavía no ve la compra (solo una persona); ``sin`` la quita. Un agente de IA solo pone las
        suaves. Devuelve la fila."""
        conv = self._para_panel(conversacion_id, escritura=True)
        return conv._etapa_venta_a_mano(etapa, motivo=motivo, fecha=fecha, nota=nota, usuario=self.env.user)

    @api.private
    def _etapa_venta_a_mano(self, etapa, motivo=None, fecha=None, nota=None, usuario=None):
        """Lo de ``poner_etapa_venta`` sin pedir la pantalla (el MCP ya revisó sus permisos). Devuelve la fila."""
        self.ensure_one()
        conv = self
        usuario = usuario or self.env.user
        if etapa != QUITAR and not EV.es_valida(etapa):
            raise UserError(self.env._('Esa etiqueta de venta no existe. Las que hay: %s.',
                                       ', '.join(EV.NOMBRES.values())))
        if es_agente_de_ia(usuario) and not EV.puede_poner_agente(etapa):
            raise AccessError(self.env._('Un agente de IA solo pone: %s.', ', '.join(
                EV.NOMBRES[clave] for clave in EV.SUAVES)))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        nota = ' '.join((nota or '').split())[:MAX_NOTA_DESENLACE]
        if etapa == EV.PERDIO_INTERES:
            return self.marcar_desenlace(conv.id, D.PERDIDO, motivo=motivo, nota=nota or None)
        if etapa in EV.PIDEN_NOTA_SIN_COMPRA and conv.sudo().desenlace != D.COMPRO:
            self.marcar_desenlace(conv.id, D.COMPRO, nota=nota or None)
            if etapa == EV.COMPRO:
                return conv._resumen_panel()
        # Una etiqueta de «sigue vivo» quita la pérdida o el día de volver (vuelve a la lista de siempre).
        if conv.sudo().desenlace in (D.PERDIDO, D.VOLVER) or (etapa == QUITAR and conv.sudo().desenlace):
            conv.sudo().with_context(**{CLAVE_SIN_ESPEJO: True}).write({
                'desenlace': False, 'desenlace_motivo': False, 'desenlace_nota': False, 'volver_el': False,
                'desenlace_en': False, 'desenlace_por_id': False, 'desenlace_auto': False,
                'desenlace_orden_id': False})
        texto_dia = ''
        if etapa == EV.SEGUIMIENTO and fecha:
            momento, error = D.leer_fecha_de_volver(fecha, fields.Datetime.now())
            if error:
                raise UserError(error)
            # Es «⏰ Volver a escribir el…»: se esconde de la lista de siempre hasta ese día.
            conv.sudo().with_context(**{CLAVE_SIN_ESPEJO: True}).write({
                'desenlace': D.VOLVER, 'volver_el': momento, 'desenlace_en': fields.Datetime.now(),
                'desenlace_por_id': usuario.id, 'desenlace_auto': False, 'desenlace_nota': nota or False})
            texto_dia = self.env._(' (para el %s)', D.texto_de_fecha(momento))
        conv._etapa_venta_poner(False if etapa == QUITAR else etapa, auto=False, usuario=usuario)
        if etapa == QUITAR:
            texto = self.env._('%s quitó la etiqueta de venta.', usuario.name)
        else:
            texto = self.env._('%(quien)s puso la etiqueta «%(etiqueta)s»%(dia)s.', quien=usuario.name,
                               etiqueta=EV.etiqueta(etapa), dia=texto_dia)
        conv._aviso(texto + (f' {nota}' if nota else ''))
        conv._notificar_panel('estado')
        return conv._resumen_panel()

    # ------------------------------------------------------------------
    # El corazón: escribir la etiqueta (todas las vías pasan por aquí)
    # ------------------------------------------------------------------

    @api.private
    def _etapa_venta_poner(self, etapa, auto=False, usuario=None, notificar=False):
        """Pone ``etapa`` (o la quita con ``False``) en estas conversaciones y avisa al espejo (la Zona). Sin revisar
        permisos: quien llama ya lo hizo. Devuelve las que cambiaron."""
        cambian = self.sudo().filtered(lambda conv: conv.etapa_venta != (etapa or False)
                                       or (etapa and conv.etapa_venta_auto != bool(auto)))
        if not cambian:
            return cambian
        cambian.with_context(**{CLAVE_SIN_ESPEJO: True}).write({
            'etapa_venta': etapa or False, 'etapa_venta_en': fields.Datetime.now() if etapa else False,
            'etapa_venta_auto': bool(etapa and auto),
            'etapa_venta_por_id': usuario.id if etapa and usuario and not auto else False})
        cambian._etapa_venta_al_cambiar()
        if notificar:
            for conv in cambian:
                conv._notificar_panel('estado')
        return cambian

    @api.private
    def _etapa_venta_al_cambiar(self):
        """PUNTO DE EXTENSIÓN: la etiqueta de estas conversaciones cambió (la Zona la copia a sus casos)."""
        return True

    def write(self, vals):
        resultado = super().write(vals)
        if ('desenlace' in vals or 'desenlace_orden_id' in vals) and not self.env.context.get(CLAVE_SIN_ESPEJO):
            try:
                with self.env.cr.savepoint():
                    self._etapa_venta_desde_desenlace(nueva_venta='desenlace_orden_id' in vals)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — la etiqueta es un extra: nunca frena un cobro ni un chat
                _logger.exception('Conversaciones: no pude reflejar el desenlace en la etiqueta de venta.')
        return resultado

    @api.private
    def _etapa_venta_desde_desenlace(self, nueva_venta=False):
        """El espejo del desenlace: Compró (y la entrega) · Perdido → Perdió interés · Volver → Seguimiento. Sin
        desenlace (el cliente volvió, «Sigue abierto»): se quitan las que dependían de él; «Seguimiento» se queda."""
        for conv in self.sudo():
            desenlace = conv.desenlace
            if desenlace == D.COMPRO:
                if conv.desenlace_auto and conv.desenlace_orden_id:
                    nueva = conv._etapa_venta_de_la_venta(conv.desenlace_orden_id)
                    if nueva_venta or EV.avanza(conv.etapa_venta, nueva):
                        conv._etapa_venta_poner(nueva, auto=True)
                elif EV.avanza(conv.etapa_venta, EV.COMPRO) or nueva_venta:
                    conv._etapa_venta_poner(EV.COMPRO, auto=False, usuario=conv.desenlace_por_id)
            elif desenlace in (D.PERDIDO, D.VOLVER):
                conv._etapa_venta_poner(EV.de_desenlace(desenlace), auto=False, usuario=conv.desenlace_por_id)
            elif conv.etapa_venta in EV.CADENA + (EV.PERDIO_INTERES,):
                conv._etapa_venta_poner(False)

    # ------------------------------------------------------------------
    # La cadena de la compra y la entrega
    # ------------------------------------------------------------------

    @api.model
    def _etapa_venta_pagado_completo(self, orden):
        """¿La venta está pagada completa? La regla de Bodega (``dcasa.bodega._pagos_de_pedidos``) si está; si no, sus
        facturas publicadas sin saldo o lo cobrado en la tienda en línea."""
        orden = orden.sudo()
        if 'dcasa.bodega' in self.env:
            return self.env['dcasa.bodega']._pagos_de_pedidos(orden)[orden.id] == 'pagada'
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        if facturas:
            return orden.invoice_status != 'to invoice' and all(
                f.payment_state in ('paid', 'in_payment') for f in facturas)
        cobrado = sum(orden.transaction_ids.filtered(lambda t: t.state in ('authorized', 'done')).mapped('amount'))
        return orden.currency_id.compare_amounts(cobrado, orden.amount_total) >= 0

    @api.model
    def _etapa_venta_de_la_venta(self, orden):
        """PUNTO DE EXTENSIÓN (los choferes lo saben mejor). La etiqueta de una venta pagada por cómo va su entrega,
        con las salidas de bodega: todas validadas = entregado (o retirado); a domicilio si su método de entrega no es
        de retiro en la tienda."""
        orden = orden.sudo()
        salidas = orden.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel') if 'picking_ids' in orden._fields \
            else []
        entregado = not salidas or all(salida.state == 'done' for salida in salidas)
        metodo = orden.carrier_id if 'carrier_id' in orden._fields else False
        a_domicilio = bool(metodo) and not getattr(metodo, 'dcasa_es_retiro', False)
        return EV.etapa_por_venta(self._etapa_venta_pagado_completo(orden), a_domicilio, entregado,
                                  completado_solo(self.env))

    @api.model
    def _etapa_venta_por_ventas(self, ordenes):
        """Pone al día la cadena de las conversaciones que compraron con ``ordenes`` (el chofer entregó, se terminó de
        pagar). Solo avanza. Devuelve cuántas cambió."""
        if not ordenes:
            return 0
        convs = self.sudo().search([('desenlace', '=', D.COMPRO), ('desenlace_orden_id', 'in', ordenes.ids),
                                    ('etapa_venta', 'in', EV.POSTVENTA)])
        return self._etapa_venta_avanzar(convs)

    @api.private
    def _etapa_venta_avanzar(self, convs):
        cambiadas = 0
        por_orden = {}
        for conv in convs:
            por_orden.setdefault(conv.desenlace_orden_id, self.browse())
            por_orden[conv.desenlace_orden_id] |= conv
        for orden, grupo in por_orden.items():
            try:
                with self.env.cr.savepoint():
                    nueva = self._etapa_venta_de_la_venta(orden)
                    adelante = grupo.filtered(lambda conv, n=nueva: EV.avanza(conv.etapa_venta, n))
                    cambiadas += len(adelante._etapa_venta_poner(nueva, auto=True, notificar=True))
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — una venta rara no deja a las demás sin revisar
                _logger.exception('Conversaciones: no pude poner al día la etiqueta de la venta %s', orden.id)
        return cambiadas

    # ------------------------------------------------------------------
    # 🔕 No responde
    # ------------------------------------------------------------------

    @api.model
    def _etapa_venta_no_responde(self, ahora=None):
        """«No responde» a las conversaciones sin etiqueta ni desenlace cuyo último mensaje fue nuestro (de una persona
        o del asistente) hace N días o más (y no más de un mes antes). Nunca pisa una etiqueta. Devuelve cuántas."""
        dias = dias_no_responde(self.env)
        if not dias:
            return 0
        ahora = ahora or fields.Datetime.now()
        convs = self.sudo().search([
            ('etapa_venta', '=', False), ('desenlace', '=', False),
            ('ultimo_mensaje_autor', 'in', ('vendedora', 'bot')),
            ('ultima_actividad', '<=', ahora - timedelta(days=dias)),
            ('ultima_actividad', '>=', ahora - timedelta(days=dias + EV.DIAS_MAXIMOS_NO_RESPONDE))],
            limit=LIMITE_NO_RESPONDE, order='ultima_actividad desc, id')
        return len(convs._etapa_venta_poner(EV.NO_RESPONDE, auto=True))

    def _despues_de_mensaje(self, mensaje):
        """Si el cliente escribe, «No responde» se quita (contestó)."""
        super()._despues_de_mensaje(mensaje)
        conv = self.sudo()
        if mensaje.autor == 'cliente' and conv.etapa_venta == EV.NO_RESPONDE:
            conv._etapa_venta_poner(False)

    @api.model
    def _cron_desenlace(self):
        """Cada hora, después de «Compró»: la cadena de la entrega (solo avanza) y «No responde»."""
        marcadas = super()._cron_desenlace()
        for que, hacer in (('la cadena de la entrega', self._etapa_venta_cron_cadena),
                           ('no responde', self._etapa_venta_no_responde)):
            try:
                with self.env.cr.savepoint():
                    hacer()
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — una parte que falla no frena la otra
                _logger.exception('Conversaciones: falló «%s» de la etiqueta de venta', que)
        return marcadas

    @api.model
    def _etapa_venta_cron_cadena(self):
        convs = self.sudo().search([('desenlace', '=', D.COMPRO), ('desenlace_orden_id', '!=', False),
                                    ('etapa_venta', 'in', EV.POSTVENTA)],
                                   limit=LIMITE_DEL_CRON, order='etapa_venta_en, id')
        return self._etapa_venta_avanzar(convs)


def migrar_desenlaces(env):
    """Las conversaciones que ya tenían un desenlace reciben su etiqueta (la migración 19.0.1.11.0; idempotente: no
    toca una que ya tiene etiqueta). Compró → «Compró» (el cron de cada hora la avanza por la entrega), Perdido →
    «Perdió interés» (el motivo se queda en el desenlace), Volver a escribir → «Seguimiento» (con su día). Nada se
    borra. Devuelve cuántas."""
    env.cr.execute("""
        UPDATE dcasa_conversacion
           SET etapa_venta = CASE desenlace WHEN 'compro' THEN 'compro' WHEN 'perdido' THEN 'perdio_interes'
                                            ELSE 'seguimiento' END,
               etapa_venta_auto = (desenlace = 'compro' AND COALESCE(desenlace_auto, FALSE)),
               etapa_venta_en = COALESCE(desenlace_en, NOW() AT TIME ZONE 'UTC'),
               etapa_venta_por_id = CASE WHEN desenlace = 'compro' AND COALESCE(desenlace_auto, FALSE) THEN NULL
                                         ELSE desenlace_por_id END
         WHERE desenlace IN ('compro', 'perdido', 'volver') AND etapa_venta IS NULL""")
    cuantas = env.cr.rowcount
    env['dcasa.conversacion'].invalidate_model(['etapa_venta', 'etapa_venta_auto', 'etapa_venta_en',
                                                'etapa_venta_por_id'])
    return cuantas
