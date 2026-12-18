"""«Mandar al chofer» en la pantalla de la Zona de Ataque: la función que se enchufa al detalle de cada cliente
(``static/src/zona``) y los dos métodos del servidor que la sirven (``za_chofer_estado`` y ``za_mandar_al_chofer``).

El módulo de la Zona no cambia: las funciones de su pantalla se registran en ``dcasa_za_funciones`` y se encienden
solo si el servidor trae sus métodos ``za_*`` (``za_estado().funciones``), así que sin este módulo no hay botón ni
nada roto.

Solo la persona de la Zona y Gerencia (un agente de IA no manda pedidos: es dinero y entregas de verdad). Las ventas que
se miran son las del cliente del caso (o de su oportunidad), igual que la entrega visible; el chofer nunca recibe nada
del cliente por aquí: el aviso de WhatsApp lleva solo el número de la entrega y la zona.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_zona_ataque.models.ajustes import es_gerencia
from odoo.exceptions import UserError
from odoo.fields import Domain

from .mandar import MAX_ORDENES_DEL_CASO, RETIRO, SIN_CHOFER, SIN_DEFINIR, SIN_SALIDA

# «Entregas» de la Zona (plan pago → chofer, 2026-12-18): las ventas de la Zona de los últimos días y su paso.
DIAS_DE_ENTREGAS = 45
MAX_ENTREGAS = 60
# El orden en que se ven: primero lo que pide algo de la Zona o de Caja, al final lo ya entregado.
PASOS = {
    'caja': (10, 'Caja tiene que validar el pago'),
    'pago': (20, 'Falta el pago completo'),
    'como': (30, 'Falta decir si va a domicilio o retira'),
    'bodega': (40, 'Bodega lo está alistando'),
    'por_mandar': (50, 'Pagado y listo: falta mandarlo al chofer'),
    'esperando_chofer': (60, 'Pagado: esperando que un chofer lo tome'),
    'en_camino': (70, 'En camino'),
    'problema': (80, 'El chofer no pudo entregarlo'),
    'retiro': (90, 'Retira en la tienda'),
    'entregado': (100, 'Entregado'),
}

_logger = logging.getLogger(__name__)


class ZaCasoMandarAlChofer(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_ordenes_para_el_chofer(self):
        """Las ventas confirmadas del cliente de este caso (o de su oportunidad), las más recientes primero."""
        self.ensure_one()
        caso = self.sudo()
        suyas = Domain('partner_id', 'child_of', caso.partner_id.commercial_partner_id.ids)
        if caso.lead_id:
            suyas |= Domain('opportunity_id', '=', caso.lead_id.id)
        dominio = suyas & Domain('state', 'in', ('sale', 'done'))
        return self.env['sale.order'].sudo().search(dominio, order='date_order desc, id desc',
                                                    limit=MAX_ORDENES_DEL_CASO)

    @api.private
    def _za_fila_para_el_chofer(self, orden, choferes):
        """Cómo está una venta frente a los choferes: lo que se puede mandar, lo que falta, con quién está y los enlaces
        de WhatsApp. ``None`` si no hay nada que decir (retiro en tienda, o ya salió y nunca tuvo chofer)."""
        Entrega = self.env['dcasa.chofer.entrega']
        revision = Entrega._revisar_orden(orden)
        entregas = Entrega.sudo().search([('order_id', '=', orden.id)], order='id')
        if revision['a_domicilio'] is False and not entregas:
            return None                                     # retiro en tienda: no va con chofer
        if not revision['mandables'] and not entregas and revision['faltas'] == [SIN_SALIDA]:
            return None                                     # nada pendiente y nunca tuvo entrega: ya salió
        faltas = list(revision['faltas'])
        if revision['mandables'] and not choferes:
            faltas.append(SIN_CHOFER)
        vivas = entregas.filtered(lambda e: e.estado in ('disponible', 'tomada'))
        if vivas:
            estado = 'con_chofer' if any(e.estado == 'tomada' for e in vivas) else 'ofrecida'
        elif revision['mandables'] and choferes:
            estado = 'lista'
        else:
            estado = 'espera'
        return {
            'id': orden.id, 'numero': orden.name, 'estado': estado,
            'puede': bool(revision['mandables'] and choferes), 'faltas': faltas,
            'entregas': [Entrega._mandada_como_dict(e) for e in entregas],
            'avisos': Entrega._avisos_whatsapp(vivas, choferes),
        }

    @api.model
    def za_chofer_estado(self, caso_id):
        """Para la función «Mandar al chofer» del detalle del cliente: ``{modo, choferes, ordenes[]}``. Cada venta
        dice si se puede mandar ya (``puede``), qué falta (``faltas``, en palabras sencillas), con quién está y los
        enlaces de WhatsApp. Solo lectura; solo la persona de la Zona y Gerencia."""
        usuario = self._za_quien(permitir_agente=False)
        caso = self._za_caso_para(caso_id, abierto=False)
        Entrega = self.env['dcasa.chofer.entrega']
        choferes = Entrega._choferes_que_cuentan()
        filas = []
        for orden in caso._za_ordenes_para_el_chofer():
            fila = caso.with_user(usuario)._za_fila_para_el_chofer(orden, choferes)
            if fila:
                filas.append(fila)
        return {
            'modo': self.env['dcasa.chofer.ajustes']._modo_ofrecer_vigente(),
            'choferes': len(choferes),
            'ordenes': filas,
        }

    @api.model
    def za_mandar_al_chofer(self, caso_id, orden_id):
        """Manda al chofer una venta de este cliente (lista y con el pago validado). Devuelve ``{mensaje, mandadas,
        ya_estaban, faltas, avisos}``; si falta algo, ``UserError`` con lo que falta en palabras sencillas. Idempotente.
        Solo la persona de la Zona y Gerencia; un error nunca toca la venta, el pago ni el inventario."""
        usuario = self._za_quien(permitir_agente=False, escribe=True)
        caso = self._za_caso_para(caso_id, abierto=False)
        if isinstance(orden_id, bool) or not isinstance(orden_id, int):
            raise UserError(self.env._('Esa venta no existe.'))
        orden = caso._za_ordenes_para_el_chofer().filtered(lambda o: o.id == orden_id)
        if not orden:
            raise UserError(self.env._('Esa venta no es de este cliente o ya no está confirmada.'))
        return self.env['dcasa.chofer.entrega'].with_user(usuario)._mandar_orden(orden, usuario)

    # ------------------------------------------------------------------
    # «Entregas»: en qué paso va cada venta de la Zona
    # ------------------------------------------------------------------

    @api.private
    def _za_paso_de_la_venta(self, orden, comprobante_pendiente):
        """``(paso, detalle)`` de una venta de la Zona: ver ``PASOS``. ``detalle`` dice con quién o qué falta."""
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        if orden.state not in ('sale', 'done'):
            return ('caja', '') if comprobante_pendiente else ('pago', '')
        revision = Entrega._revisar_orden(orden)
        entregas = Entrega.search([('order_id', '=', orden.id)], order='id')
        tomadas = entregas.filtered(lambda e: e.estado == 'tomada')
        if tomadas:
            return 'en_camino', ', '.join(tomadas.chofer_id.mapped('name'))
        if entregas.filtered(lambda e: e.estado == 'disponible'):
            return 'esperando_chofer', ''
        if revision['mandables']:
            return 'por_mandar', ''
        faltas = revision['faltas']
        if faltas == [SIN_SALIDA]:
            # Nada pendiente en bodega: ya salió (con chofer o sin él).
            hechas = entregas.filtered(lambda e: e.estado == 'entregada')
            if entregas and not hechas and entregas[-1:].estado in ('no_estuvo', 'devuelta'):
                return 'problema', entregas[-1:].chofer_id.name or ''
            return 'entregado', ', '.join(hechas.chofer_id.mapped('name'))
        if RETIRO in faltas:
            return 'retiro', ''
        if SIN_DEFINIR in faltas:
            return 'como', ''
        pago = self.env['dcasa.bodega'].sudo()._pagos_de_pedidos(orden)[orden.id]
        if pago != 'pagada':
            return ('caja', '') if comprobante_pendiente else ('pago', 'Hay un abono' if pago == 'abono' else '')
        return 'bodega', ' '.join(f for f in faltas if f not in (SIN_CHOFER,))

    @api.model
    def za_mis_entregas(self):
        """«Entregas» de la pantalla de la Zona: las ventas de la Zona de los últimos ``DIAS_DE_ENTREGAS`` días y en qué
        paso va cada una (Caja, pago, domicilio o retiro, Bodega, chofer, entregado). La persona ve las de sus clientes;
        Gerencia, todas. Solo lectura; sin dinero ni dirección."""
        usuario = self._za_quien(permitir_agente=False)
        desde = fields.Datetime.now() - timedelta(days=DIAS_DE_ENTREGAS)
        dominio = Domain('dcasa_za_caso_id', '!=', False) & Domain('date_order', '>=', desde)
        if not es_gerencia(usuario):
            dominio &= Domain('dcasa_za_caso_id.persona_id', '=', usuario.id)
        Comprobante = self.env['dcasa.za.comprobante'].sudo()
        pendientes = set(Comprobante.search([('estado', '=', 'pendiente')]).orden_id.ids)
        confirmadas = Domain('state', 'in', ('sale', 'done'))
        con_comprobante = Domain('state', 'in', ('draft', 'sent')) & Domain('id', 'in', list(pendientes))
        ordenes = self.env['sale.order'].sudo().search(dominio & (confirmadas | con_comprobante),
                                                       order='date_order desc, id desc', limit=MAX_ENTREGAS)
        filas = []
        for orden in ordenes:
            paso, detalle = self._za_paso_de_la_venta(orden, orden.id in pendientes)
            filas.append({
                'id': orden.id, 'numero': orden.name, 'cliente': orden.partner_id.display_name,
                'caso_id': orden.dcasa_za_caso_id.id, 'paso': paso, 'paso_texto': PASOS[paso][1],
                'detalle': detalle, 'fecha': fields.Date.to_string(orden.date_order.date()),
            })
        filas.sort(key=lambda f: PASOS[f['paso']][0])
        return {'filas': filas, 'dias': DIAS_DE_ENTREGAS}

    @api.model
    def za_marcar_retiro(self, orden_id):
        """Desde «Entregas»: una venta de la Zona ya confirmada que no dice cómo se entrega pasa a «Retira en la
        tienda» (su salida de bodega también). Solo la persona del caso y Gerencia."""
        usuario = self._za_quien(permitir_agente=False, escribe=True)
        if isinstance(orden_id, bool) or not isinstance(orden_id, int):
            raise UserError(self.env._('Esa venta no existe.'))
        orden = self.env['sale.order'].sudo().browse(orden_id).exists()
        if not orden or not orden.dcasa_za_caso_id or (
                not es_gerencia(usuario) and orden.dcasa_za_caso_id.persona_id != usuario):
            raise UserError(self.env._('Esa venta no es de tus clientes de la Zona.'))
        metodo = self._za_metodo_retiro()
        if not metodo:
            raise UserError(self.env._(
                'No hay un método de entrega de «Retiro en tienda». Pídele a Gerencia que marque uno en Inventario › '
                'Configuración › Métodos de entrega («Es retiro en la tienda»).'))
        if self._za_paso_de_la_venta(orden, False)[0] != 'como':
            raise UserError(self.env._('La venta %s ya dice cómo se entrega.', orden.name))
        orden.carrier_id = metodo
        orden.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel') and not p.carrier_id).carrier_id = metodo
        orden.message_post(body=self.env._('%s marcó que el cliente retira en la tienda (Zona de Ataque).',
                                           usuario.name), subtype_xmlid='mail.mt_note')
        return {'ok': True}
