"""En qué quedó cada caso de la Zona (decisión del dueño, 2026-12-19; el mismo vocabulario de Conversaciones, en
``dcasa_conversaciones/models/desenlace_reglas.py``).

El caso real que lo pidió (caso 2698): la cliente ya había comprado con una vendedora (pedido NUEVO, confirmado, factura
pagada y entregado) y su caso seguía abierto como «Caliente · Cotización sin pagar» por una cotización VIEJA del
chatbot. Los botones que había («Cerrar venta» y «Descartar») no servían: descartar contaba una venta como pérdida.

* **✅ Compró, solo** (``_za_cerrar_por_compras``): el cliente (su ficha o su empresa) tiene una venta confirmada con
  pago recibido (la definición de la tienda, ``dominio_pago_recibido``) hecha después de que entró a la Zona → el caso
  se cierra con el desenlace «Compró» y queda dicho quién vendió (la vendedora de la venta, la Zona o la tienda web).
  Corre con el cobro (el gancho ``_al_cerrarse_la_venta`` y la atribución), en el mantenimiento de cada 30 minutos (la
  red de seguridad) y una vez al actualizar el módulo para los casos que ya estaban así (la migración 19.0.1.0.5).
  **No cambia la atribución ni las comisiones**: la venta de una vendedora sigue siendo suya y la Zona solo gana lo
  que ya le daban sus reglas (docs/ZONA_DE_ATAQUE.md, «Cómo se mide»). Cerrar el caso no marca el pedido ni reparte la
  entrega.
* **Cotizaciones reemplazadas** (``_za_reemplazar_cotizaciones``): al comprar con OTRA venta, las cotizaciones viejas
  sin pagar que eran parte del caso (las que ya tenía al entrar, las ligadas al caso o a su oportunidad) se cancelan con
  la nota «Reemplazada por S0xxxx (ya compró)» y dejan de contar en lo cotizado. Nunca se tocan una venta confirmada,
  una con pago, factura, apartado o comprobante por validar, la de la tienda en línea, ni las de otros clientes.
* **✅ Compró a mano**: una persona (nunca un agente de IA) con una nota, cuando ya pagó y el sistema no lo ve.
* **❌ Perdido**: es «Descartar» (``za_descartar``) con sus motivos y sus reglas para agentes.
* **⏰ Volver a escribir el…**: el «Próximo paso» del caso (``proximo_paso_fecha``) más ``dormido``: se esconde de la
  cola hasta ese día; vuelve sola ese día (el mantenimiento) o antes, si el cliente escribe.
* **🚚 En entrega / 📦 Entregado**: de las salidas de bodega de la venta con que compró (solo lectura).
"""
import logging

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D
from odoo.addons.dcasa_conversaciones.models.desenlace import MAX_NOTA_DESENLACE, dominio_pago_recibido, entrega_de
from odoo.exceptions import AccessError, ConcurrencyError, UserError
from odoo.fields import Domain
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from . import reglas as R
from .agentes_za import CLAVE_COMO_AGENTE
from .ajustes import es_agente, es_gerencia, es_persona

_logger = logging.getLogger(__name__)

ACCIONES = (D.COMPRO, D.PERDIDO, D.VOLVER, 'seguir')
ESTADOS_DE_COTIZACION = ('draft', 'sent')
# La cola de siempre esconde los casos dormidos («Volver a escribir el…» con su día por llegar); el filtro «volver»
# enseña solo esos. Lo pide ``za_cola`` en el contexto de su búsqueda (ver ``search_fetch``).
CLAVE_DORMIDOS = 'dcasa_za_dormidos'
FILTRO_VOLVER = 'volver'
AYUDA_PARA_AGENTES = ('Si el cliente ya compró, no hagas nada: el caso se cierra solo con el pago. Si no quiere, '
                      'descartar_lead con su motivo. «Compró» a mano solo lo marca una persona.')


class ZaCasoDesenlace(models.Model):
    _inherit = 'dcasa.za.caso'

    desenlace = fields.Selection(
        D.DESENLACES, 'En qué quedó', compute='_compute_desenlace', store=True, index=True,
        help='Compró (cerrado con una venta), Perdido (descartado) o Volver a escribir (escondido hasta su día).')
    dormido = fields.Boolean(
        'Volver a escribir', readonly=True, index=True,
        help='Escondido de la cola hasta «Para cuándo»: vuelve solo ese día o antes, si el cliente escribe.')
    compro_orden_id = fields.Many2one('sale.order', 'Compró con', readonly=True, ondelete='set null',
                                      help='La venta confirmada y con pago recibido con que el cliente compró.')
    vendio_id = fields.Many2one('res.users', 'Quién vendió', readonly=True, ondelete='set null')
    vendio_por = fields.Selection(D.VENDIO_POR, 'Vendió', readonly=True)
    compro_a_mano = fields.Boolean('«Compró» marcado a mano', readonly=True)
    desenlace_por_id = fields.Many2one('res.users', 'Lo marcó', readonly=True, ondelete='set null')
    desenlace_nota = fields.Char('Nota del desenlace', readonly=True)

    @api.depends('etapa', 'dormido')
    def _compute_desenlace(self):
        for caso in self:
            if caso.etapa == 'cerrado':
                caso.desenlace = D.COMPRO
            elif caso.etapa == 'perdido':
                caso.desenlace = D.PERDIDO
            else:
                caso.desenlace = D.VOLVER if caso.dormido else False

    # ------------------------------------------------------------------
    # Lo que ven la pantalla y los agentes
    # ------------------------------------------------------------------

    @api.private
    def _za_desenlace_como_dict(self, usuario=None, ahora=None):
        """En qué quedó, como lo pintan la pantalla y las herramientas. Sin consultas para un caso abierto (la cola
        entera lo pide); la entrega solo se lee de un caso que compró."""
        self.ensure_one()
        caso = self.sudo()
        ahora = ahora or fields.Datetime.now()
        orden = caso.compro_orden_id
        entrega = entrega_de(orden) if caso.desenlace == D.COMPRO and orden else None
        volver_el = caso.proximo_paso_fecha if caso.desenlace == D.VOLVER else False
        usuario = usuario if usuario is not None else self.env.user
        return {
            'clave': caso.desenlace or None,
            'etiqueta': D.etiqueta(caso.desenlace, entrega, volver_el, ahora),
            'entrega': entrega,
            'motivo': caso.motivo_perdida or None if caso.desenlace == D.PERDIDO else None,
            'motivo_nombre': dict(R.MOTIVOS_DE_PERDIDA).get(caso.motivo_perdida, '')
            if caso.desenlace == D.PERDIDO else '',
            'nota': (caso.motivo_perdida_nota if caso.desenlace == D.PERDIDO else caso.desenlace_nota) or '',
            'volver_el': fields.Datetime.to_string(volver_el) if volver_el else None,
            'dormido': D.dormido(caso.desenlace, volver_el, ahora),
            'orden': orden.name if orden else None,
            'vendio': caso.vendio_id.name or '',
            'vendio_por': caso.vendio_por or None,
            'vendio_por_nombre': dict(D.VENDIO_POR).get(caso.vendio_por, ''),
            'a_mano': caso.compro_a_mano,
            'por': caso.desenlace_por_id.name or '',
            'ayuda': D.AYUDA,
            'puede_marcar_compro': bool(usuario) and self._za_puede_marcar_compro(usuario),
        }

    @api.model
    def _za_puede_marcar_compro(self, usuario):
        """Solo una persona (de la Zona o Gerencia) marca «Compró» a mano; nunca un agente de IA ni el MCP."""
        if self.env.context.get(CLAVE_COMO_AGENTE) or self._za_es_agente_de_ia(usuario):
            return False
        return es_persona(usuario) or es_gerencia(usuario)

    def _za_fila(self, contacto, usuario, ordenes=None, lote=None):
        fila = super()._za_fila(contacto, usuario, ordenes=ordenes, lote=lote)
        fila['desenlace'] = self._za_desenlace_como_dict(usuario)
        return fila

    # ------------------------------------------------------------------
    # ✅ Compró, solo: con el pago y en el mantenimiento
    # ------------------------------------------------------------------

    @api.private
    def _za_es_compra_del_caso(self, orden):
        """¿``orden`` es una compra de ESTE cliente hecha después de que entró a la Zona? Confirmada, del mismo cliente
        (su ficha o su empresa), hecha (o pagada) después del pase y con pago recibido de verdad (un cobro real
        conciliado o una transacción autorizada o cobrada: una nota de crédito no es un pago)."""
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        if orden.state not in ('sale', 'done') or not caso._za_es_del_cliente(orden):
            return False
        despues = (orden.date_order and orden.date_order > caso.pasado_en) \
            or caso._za_pagada_despues_del_pase(caso, orden)
        if not despues:
            return False
        return caso._za_pago_confirmado(orden) or bool(
            orden.transaction_ids.filtered(lambda t: t.state in ('authorized', 'done')))

    @api.private
    def _za_cerrar_por_compra(self, orden, canal='sistema'):
        """Cierra el caso porque el cliente compró con ``orden`` (quien llama ya comprobó que es su compra). Deja quién
        vendió y cancela las cotizaciones viejas que la venta reemplazó. No toca el pedido, la vendedora, la atribución
        ni las comisiones. Devuelve ``{'cerrado', 'reemplazadas'}``."""
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        if not caso.abierto:
            return {'cerrado': False, 'reemplazadas': []}
        vendio = caso._za_quien_vendio(orden)
        caso.write({'compro_orden_id': orden.id, 'vendio_id': orden.user_id.id or False, 'vendio_por': vendio,
                    'dormido': False})
        quien = orden.user_id.name or dict(D.VENDIO_POR)[vendio]
        caso._terminar('cerrado', canal, None, tipo='cierre', detalle=self.env._(
            'Compró con %(orden)s (vendió %(quien)s): el caso se cerró solo.', orden=orden.name, quien=quien))
        reemplazadas = caso._za_reemplazar_cotizaciones(orden)
        caso._za_marcar_los_chats(orden)
        return {'cerrado': True, 'reemplazadas': reemplazadas}

    @api.private
    def _za_quien_vendio(self, orden):
        """``web`` · ``zona`` · ``vendedora`` (solo para mostrarlo)."""
        self.ensure_one()
        orden = orden.sudo()
        es_web = bool(orden.website_id) or bool(getattr(orden, 'dcasa_venta_online', False))
        de_la_zona = orden.dcasa_za_caso_id == self or self._za_la_venta_es_de_la_zona(orden)
        return D.quien_vendio(es_web, de_la_zona)

    @api.private
    def _za_marcar_los_chats(self, orden):
        """Los chats del caso (el del QR y el del oficial) también quedan «Compró», como en Conversaciones."""
        self.ensure_one()
        chats = (self.conversacion_id | self.conversacion_oficial_id).sudo()
        if chats:
            chats.filtered(lambda chat: chat.desenlace_orden_id != orden).write({
                'desenlace': D.COMPRO, 'desenlace_orden_id': orden.id, 'desenlace_en': fields.Datetime.now(),
                'desenlace_auto': True, 'desenlace_por_id': False, 'desenlace_motivo': False,
                'desenlace_nota': False, 'volver_el': False})

    def _al_cerrarse_la_venta(self, orden):
        """El cierre con el pago (la Zona lo cerró, o la regla «venta pagada con el caso abierto») también deja el
        desenlace: quién vendió y las cotizaciones viejas reemplazadas. Es un extra: nunca rompe el cierre ni el
        pago."""
        resultado = super()._al_cerrarse_la_venta(orden)
        caso = self.sudo()
        if caso.etapa == 'cerrado' and not caso.compro_orden_id and not resultado.get('ya_estaba'):
            try:
                with self.env.cr.savepoint():
                    caso.write({'compro_orden_id': orden.id, 'vendio_id': orden.sudo().user_id.id or False,
                                'vendio_por': caso._za_quien_vendio(orden), 'dormido': False})
                    caso._za_reemplazar_cotizaciones(orden)
                    caso._za_marcar_los_chats(orden.sudo())
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — el desenlace es un dato: nunca deshace el cierre
                _logger.exception('Zona de Ataque: no pude dejar el desenlace del caso %s', caso.id)
        return resultado

    @api.model
    def _za_cerrar_por_compras(self, casos=None, limite=None):
        """Cierra con «Compró» los casos ABIERTOS (``casos``, o todos) cuyo cliente ya compró después de entrar a la
        Zona: la red de seguridad del cobro y la puesta al día de los que ya estaban así. En lote: una búsqueda de
        ventas para todos los clientes; cada caso en su savepoint. Devuelve ``{'revisados', 'cerrados',
        'cotizaciones_canceladas', 'errores'}`` y lo deja en el registro."""
        Caso = self.sudo()
        casos = (casos.sudo().filtered('abierto') if casos is not None
                 else Caso.search([('abierto', '=', True)], limit=limite))
        cuentas = {'revisados': len(casos), 'cerrados': 0, 'cotizaciones_canceladas': 0, 'errores': 0}
        if not casos:
            return cuentas
        casos.fetch(['partner_id', 'pasado_en'])
        comercial_de = {caso.id: caso.partner_id.commercial_partner_id.id for caso in casos}
        desde = min(casos.mapped('pasado_en'))
        dominio = Domain('state', 'in', ('sale', 'done')) & Domain('date_order', '>=', desde) \
            & Domain('partner_id.commercial_partner_id', 'in', sorted(set(comercial_de.values()))) \
            & dominio_pago_recibido(self.env)
        ordenes = self.env['sale.order'].sudo().search_fetch(
            dominio, ['partner_id', 'date_order', 'user_id', 'name', 'dcasa_za_caso_id', 'state'],
            order='date_order, id')
        por_cliente = {}
        for orden in ordenes:
            por_cliente.setdefault(orden.partner_id.commercial_partner_id.id, []).append(orden)
        self.env.flush_all()
        for caso in casos:
            candidatas = [orden for orden in por_cliente.get(comercial_de[caso.id], ())
                          if orden.date_order > caso.pasado_en]
            if not candidatas:
                continue
            try:
                with self.env.cr.savepoint():
                    orden = next((o for o in candidatas if caso._za_es_compra_del_caso(o)), None)
                    if not orden:
                        continue
                    if orden.dcasa_za_caso_id == caso and not orden.dcasa_za_pago_visto_en:
                        # La venta la cerró la Zona y su gancho no corrió: el camino de siempre (entrega incluida).
                        caso._al_cerrarse_la_venta(orden)
                        cerrado = caso.etapa == 'cerrado'
                        reemplazadas = []
                    else:
                        hecho = caso._za_cerrar_por_compra(orden)
                        cerrado, reemplazadas = hecho['cerrado'], hecho['reemplazadas']
                    cuentas['cerrados'] += 1 if cerrado else 0
                    cuentas['cotizaciones_canceladas'] += len(reemplazadas)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — un caso raro no deja a los demás sin revisar
                cuentas['errores'] += 1
                _logger.exception('Zona de Ataque: no pude cerrar por compra el caso %s', caso.id)
        if cuentas['cerrados'] or cuentas['errores']:
            _logger.info('Zona de Ataque: casos cerrados porque el cliente ya compró: %s', cuentas)
        return cuentas

    # ------------------------------------------------------------------
    # Cotizaciones reemplazadas por la compra
    # ------------------------------------------------------------------

    @api.private
    def _za_cotizaciones_reemplazadas(self, orden):
        """Las cotizaciones abiertas sin pagar que ``orden`` (la compra) reemplazó: del MISMO cliente, parte del caso
        (ya existían cuando entró a la Zona, o ligadas al caso o a su oportunidad), hechas antes que la compra, sin
        pago, factura, apartado ni comprobante por validar, y que no son de la tienda en línea ni de otro caso."""
        self.ensure_one()
        caso, orden = self.sudo(), orden.sudo()
        cliente = caso.partner_id.commercial_partner_id
        if not cliente or orden.partner_id.commercial_partner_id != cliente:
            return self.env['sale.order']
        del_caso = Domain('create_date', '<=', caso.pasado_en) | Domain('dcasa_za_caso_id', '=', caso.id)
        if caso.lead_id:
            del_caso |= Domain('opportunity_id', '=', caso.lead_id.id)
        dominio = (Domain('state', 'in', ESTADOS_DE_COTIZACION) & Domain('locked', '=', False)
                   & Domain('website_id', '=', False) & Domain('id', '!=', orden.id)
                   & Domain('partner_id', 'child_of', cliente.id) & Domain('create_date', '<', orden.create_date)
                   & Domain('dcasa_za_caso_id', 'in', [False, caso.id]) & del_caso)
        cotizaciones = self.env['sale.order'].sudo().search(dominio, order='id')
        return cotizaciones.filtered(lambda cotizacion: not self._za_cobro_encima(cotizacion))

    @api.private
    def _za_reemplazar_cotizaciones(self, orden):
        """Cancela (nunca borra) las cotizaciones que la compra reemplazó, cada una con su nota en el historial y una
        en el libro del caso. Idempotente: una ya cancelada no se vuelve a ver. Devuelve sus números."""
        self.ensure_one()
        env = self.env
        canceladas = []
        for cotizacion in self._za_cotizaciones_reemplazadas(orden):
            try:
                with env.cr.savepoint():
                    cotizacion._action_cancel()
                    texto = env._('Reemplazada por %(orden)s (ya compró). La canceló la Zona de Ataque: no se borró; '
                                  'si el cliente la quiere de nuevo, toca «Establecer como cotización».',
                                  orden=orden.name)
                    cotizacion.message_post(body=Markup('<p>%s</p>') % escape(texto), subtype_xmlid='mail.mt_note')
                canceladas.append(cotizacion.name)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — una cotización rara no impide cerrar el caso
                _logger.exception('Zona de Ataque: no pude cancelar la cotización %s reemplazada por %s',
                                  cotizacion.id, orden.id)
        if canceladas:
            self.invalidate_recordset()
            env['dcasa.za.evento']._anotar(
                self, 'nota', 'sistema', env._('Ya compró con %(orden)s: se cancelaron las cotizaciones viejas sin '
                                               'pagar %(numeros)s.', orden=orden.name, numeros=', '.join(canceladas)),
                env['res.users'], datos={'reemplazadas': canceladas, 'orden': orden.name})
        return canceladas

    # ------------------------------------------------------------------
    # ⏰ Volver a escribir: esconder y despertar
    # ------------------------------------------------------------------

    @api.model
    def _za_despertar_dormidos(self):
        """Los casos cuyo día de «Volver a escribir» ya llegó vuelven a la cola (una escritura para todos)."""
        llegaron = self.sudo().search([('abierto', '=', True), ('dormido', '=', True), '|',
                                       ('proximo_paso_fecha', '=', False),
                                       ('proximo_paso_fecha', '<=', fields.Datetime.now())])
        if llegaron:
            llegaron.write({'dormido': False})
        return len(llegaron)

    @api.private
    def _za_despertar(self, motivo):
        """Este caso vuelve a la cola ahora (el cliente escribió o una persona lo pidió)."""
        self.ensure_one()
        if not self.sudo().dormido:
            return False
        self.sudo().write({'dormido': False})
        self.env['dcasa.za.evento']._anotar(self, 'nota', 'sistema', motivo, self.env['res.users'])
        return True

    @api.model
    def _cron_mantenimiento(self):
        """Antes de lo de siempre: los que ya compraron se cierran solos y los que tocaba volver a escribir vuelven."""
        for que, hacer in (('cerrar por compra', self._za_cerrar_por_compras),
                           ('despertar', self._za_despertar_dormidos)):
            try:
                with self.env.cr.savepoint():
                    hacer()
            except Exception:   # noqa: BLE001 — el mantenimiento de siempre sigue
                _logger.exception('Zona de Ataque: falló «%s» en el mantenimiento', que)
        return super()._cron_mantenimiento()

    def search_fetch(self, domain, field_names=None, offset=0, limit=None, order=None):
        """Solo dentro de ``za_cola`` (lo pide su contexto): la cola de siempre no trae los casos dormidos; el filtro
        «Volver a escribir» trae solo esos."""
        modo = self.env.context.get(CLAVE_DORMIDOS)
        if modo == 'ocultar':
            domain = Domain(domain) & (Domain('dormido', '!=', True) | Domain('proximo_paso_fecha', '=', False)
                                       | Domain('proximo_paso_fecha', '<=', fields.Datetime.now()))
        elif modo == 'solo':
            domain = Domain(domain) & Domain('dormido', '=', True)
        return super().search_fetch(domain, field_names, offset=offset, limit=limit, order=order)

    @api.model
    def za_cola(self, *args, **kwargs):
        """La cola de siempre sin los casos dormidos (salvo al buscar a alguien por nombre o celular) y el filtro
        «volver» (los que quedaron para «Volver a escribir el…»); ``para_volver`` dice cuántos son."""
        argumentos = list(args)
        filtro = kwargs.get('filtro', argumentos[0] if argumentos else None)
        texto = kwargs.get('texto', argumentos[3] if len(argumentos) > 3 else None)
        modo = 'ocultar'
        if filtro == FILTRO_VOLVER:
            modo = 'solo'
            if 'filtro' in kwargs or not argumentos:
                kwargs['filtro'] = 'todos'
            else:
                argumentos[0] = 'todos'
        elif isinstance(texto, str) and texto.strip():
            modo = None
        datos = super(ZaCasoDesenlace, self.with_context(**{CLAVE_DORMIDOS: modo})).za_cola(*argumentos, **kwargs)
        if modo == 'solo':
            datos['filtro'] = FILTRO_VOLVER
        # Aparte de ``conteos`` (que la pantalla compara uno a uno con sus filtros): cuántos esperan su día.
        datos['para_volver'] = self.sudo().search_count([('abierto', '=', True), ('dormido', '=', True)])
        return datos

    # ------------------------------------------------------------------
    # La API de la pantalla: «⋯ › Compró / Perdido / Volver a escribir»
    # ------------------------------------------------------------------

    @api.model
    def za_marcar_desenlace(self, caso_id, desenlace, motivo=None, fecha=None, nota=None):
        """En qué quedó, a mano. ``compro``: solo una persona (nunca un agente de IA) y con nota, cuando ya pagó y el
        sistema no lo ve. ``perdido``: es «Descartar» (``za_descartar``) con su motivo; un agente solo con un motivo
        que dijo el cliente (``MOTIVOS_CLAROS_PARA_DESCARTAR``) y una nota. ``volver``: con ``fecha`` (AAAA-MM-DD):
        el caso se esconde de la cola hasta ese día. ``seguir``: vuelve a la cola ahora. Devuelve ``{caso_id,
        desenlace, resultado}`` (y, con «perdido», lo de ``za_descartar``)."""
        usuario = self._za_quien(escribe=True)
        if desenlace not in ACCIONES:
            raise UserError(self.env._('Eso no es un desenlace. Los que hay: %s.', ', '.join(ACCIONES)))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        nota = ' '.join((nota or '').split())[:MAX_NOTA_DESENLACE]
        agente = bool(self.env.context.get(CLAVE_COMO_AGENTE)) or self._za_es_agente_de_ia(usuario) \
            or (es_agente(usuario) and not es_persona(usuario) and not es_gerencia(usuario))
        canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
        if desenlace == D.PERDIDO:
            if agente and motivo not in R.MOTIVOS_CLAROS_PARA_DESCARTAR:
                raise UserError(self.env._(
                    'Un agente solo marca «Perdido» cuando el cliente lo dijo (%s). Para otro motivo, pídeselo a una '
                    'persona de la Zona.', ', '.join(dict(R.MOTIVOS_DE_PERDIDA)[m]
                                                     for m in R.MOTIVOS_CLAROS_PARA_DESCARTAR)))
            if agente and not nota:
                raise UserError(self.env._('Escribe en la nota lo que dijo el cliente.'))
            respuesta = self.za_descartar(caso_id, motivo, nota or None)
            caso = self._za_caso_para(caso_id, abierto=False)
            return {**respuesta, 'desenlace': caso._za_desenlace_como_dict(usuario)}
        caso = self._za_caso_para(caso_id, bloquear=True)
        dueno = caso.reclamado_por
        if dueno and dueno != usuario and caso.reclamado_hasta and caso.reclamado_hasta > fields.Datetime.now() \
                and not es_gerencia(usuario):
            raise UserError(self.env._('Lo atiende %s: pídeselo o espera a que termine su turno.', dueno.name))
        if desenlace == D.COMPRO:
            if agente or not self._za_puede_marcar_compro(usuario):
                raise AccessError(self.env._('«Compró» a mano solo lo marca una persona. Si ya pagó, se cierra solo '
                                             'cuando entra el pago.'))
            if not nota:
                raise UserError(self.env._('Escribe una nota: cómo sabes que ya compró (por ejemplo, «pagó en tienda '
                                           'con Naylin, factura en camino»).'))
            caso.sudo().write({'compro_a_mano': True, 'desenlace_por_id': usuario.id, 'desenlace_nota': nota,
                               'dormido': False})
            caso._terminar('cerrado', canal, usuario, tipo='cierre', detalle=self.env._(
                '%(quien)s marcó «✅ Compró» a mano: %(nota)s', quien=usuario.name, nota=nota))
            chats = (caso.conversacion_id | caso.conversacion_oficial_id).sudo()
            chats.write({'desenlace': D.COMPRO, 'desenlace_en': fields.Datetime.now(), 'desenlace_auto': False,
                         'desenlace_por_id': usuario.id, 'desenlace_nota': nota, 'desenlace_motivo': False,
                         'volver_el': False})
            resultado = self.env._('Listo: quedó «Compró».')
        elif desenlace == D.VOLVER:
            momento, error = D.leer_fecha_de_volver(fecha, fields.Datetime.now())
            if error:
                raise UserError(error)
            caso.sudo().write({'dormido': True, 'proximo_paso': nota or self.env._('Volver a escribir'),
                               'proximo_paso_fecha': momento, 'reclamado_por': False, 'reclamado_hasta': False})
            dia = D.texto_de_fecha(momento)
            self.env['dcasa.za.evento']._anotar(caso, 'nota', canal, self.env._(
                '%(quien)s lo dejó para volver a escribirle el %(dia)s.', quien=usuario.name, dia=dia), usuario,
                datos={'volver_el': fields.Datetime.to_string(momento), 'nota': nota or None})
            resultado = self.env._('Listo: vuelve a la lista el %s (o antes, si el cliente escribe).', dia)
        else:
            caso._za_despertar(self.env._('%s lo devolvió a la cola.', usuario.name))
            resultado = self.env._('Listo: volvió a la cola.')
        caso.invalidate_recordset()
        return {'caso_id': caso.id, 'desenlace': caso._za_desenlace_como_dict(usuario), 'resultado': resultado}


class DcasaConversacionDesenlaceZona(models.Model):
    _inherit = 'dcasa.conversacion'

    def _despues_de_mensaje(self, mensaje):
        """Si el cliente escribe, su caso dormido («Volver a escribir el…») vuelve a la cola ya."""
        super()._despues_de_mensaje(mensaje)
        if mensaje.autor != 'cliente':
            return
        Caso = self.env['dcasa.za.caso'].sudo()
        dormidos = Caso.search([('abierto', '=', True), ('dormido', '=', True), '|',
                                ('conversacion_id', 'in', self.ids), ('conversacion_oficial_id', 'in', self.ids)])
        for caso in dormidos:
            caso._za_despertar(self.env._('El cliente escribió: volvió a la cola antes de su día.'))


class BrianHerramientasDesenlace(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _za_fila_para_agente(self, fila):
        """El agente ve en qué quedó el caso (sin notas de personas) y qué le toca hacer."""
        salida = super()._za_fila_para_agente(fila)
        desenlace = fila.get('desenlace') or {}
        salida['desenlace'] = {
            'en_que_quedo': desenlace.get('etiqueta') or None,
            'clave': desenlace.get('clave'),
            'motivo': desenlace.get('motivo_nombre') or None,
            'volver_a_escribir_el': desenlace.get('volver_el'),
            'compro_con': desenlace.get('orden'),
            'vendio': desenlace.get('vendio_por_nombre') or None,
            'entrega': desenlace.get('entrega'),
            'que_hacer': AYUDA_PARA_AGENTES,
        }
        return salida
