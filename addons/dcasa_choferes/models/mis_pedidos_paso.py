"""En qué paso va cada pedido de «Mis pedidos»: UNA sola función del servidor (``_pasos``) para toda la página.

``_pasos(ordenes)`` → ``{id: {'paso', 'detalle', 'cuando', 'entrega', 'caso', 'pago'}}`` para cientos de pedidos a la
vez: todo lo que hace falta (los pagos, las salidas de bodega, las entregas de los choferes, los comprobantes, las
fotos nuevas del cliente) se busca UNA vez para el lote y después cada pedido se decide en memoria. Nada de una
consulta por cuadro (``tests/test_mis_pedidos.py`` cuenta las consultas con 500 pedidos).

No inventa reglas: el pago es el de Bodega (``dcasa.bodega._pagos_de_pedidos``), «envío o retiro» también (``_como``),
lo que le falta a una salida para ir con un chofer es ``dcasa.chofer.entrega._falta_de_la_salida`` (lo mismo que mira
«Mandar al chofer») y las palabras y quién actúa, ``motor/mis_pedidos.py``.
"""
from collections import defaultdict
from datetime import timedelta

from odoo import api, fields, models

from ..motor import mis_pedidos as motor
from ..motor import tablero as motor_tablero
from .entrega import DIAS_LISTO_EN_BODEGA, por_transportista
from .mandar import RETIRO
from .reprogramar import hoy_panama

CONFIRMADAS = ('sale', 'done')
BORRADORES = ('draft', 'sent')
# Una cédula (la reconoció Juan) o lo que una persona marcó «No es un comprobante».
NO_SON_COMPROBANTE = ('identidad', 'no_comprobante')


class ZaComprobanteOtraFoto(models.Model):
    _inherit = 'dcasa.za.comprobante'

    otra_foto_pedida_en = fields.Datetime(
        'Se pidió otra foto el', readonly=True, copy=False,
        help='Caja lo rechazó y, desde «Mis pedidos», se le pidió al cliente otra foto. Mientras no la mande, el '
             'pedido espera al cliente.')


class DcasaMisPedidosPaso(models.AbstractModel):
    _name = 'dcasa.mis.pedidos'
    _description = 'Mis pedidos: en qué paso va cada venta y qué toca'

    # ------------------------------------------------------------------------
    # Lo que se busca una sola vez para todo el lote
    # ------------------------------------------------------------------------

    @api.private
    @api.model
    def _hechos(self, ordenes):
        """Todo lo que ``_paso_de_la_orden`` necesita, buscado de una vez para ``ordenes`` (con ``sudo``)."""
        Bodega = self.env['dcasa.bodega'].sudo()
        confirmadas = ordenes.filtered(lambda o: o.state in CONFIRMADAS)
        entregas = self.env['dcasa.chofer.entrega'].sudo().search([('order_id', 'in', confirmadas.ids)], order='id')
        # Las salidas y sus movimientos, de una vez: después cada pedido solo mira los suyos en memoria.
        salidas = confirmadas.picking_ids
        salidas.location_dest_id.mapped('usage')
        salidas.move_ids.mapped('state')
        ultimo_comprobante = {}
        for comprobante in self.env['dcasa.za.comprobante'].sudo().search([('orden_id', 'in', ordenes.ids)],
                                                                          order='id'):
            ultimo_comprobante[comprobante.orden_id.id] = comprobante
        listo, listo_desde = self.env['dcasa.chofer.ajustes']._listo_en_bodega_vigente()
        ahora = fields.Datetime.now()
        return {
            'pagos': Bodega._pagos_de_pedidos(confirmadas),
            'flete': Bodega._productos_flete(ordenes.order_line.product_id),
            'entregas': {e.picking_id.id: e for e in entregas},
            'comprobantes': ultimo_comprobante,
            'fotos_nuevas': self._fotos_nuevas(ultimo_comprobante.values()),
            'volvieron': self._salidas_devueltas(entregas.filtered(lambda e: e.estado == 'devuelta').picking_id),
            'listo': listo, 'listo_desde': listo_desde, 'hoy': hoy_panama(self.env),
            'hace_un_mes': ahora - timedelta(days=DIAS_LISTO_EN_BODEGA),
            'exige_entrega': bool(self.env['dcasa.za.ajustes'].obtener().envio_obligatorio('zona')
                                  and self.env['dcasa.za.caso']._za_metodo_retiro()),
        }

    @api.private
    @api.model
    def _fotos_nuevas(self, comprobantes):
        """Los ids de los comprobantes rechazados cuyo cliente ya mandó otra foto (o archivo) después del rechazo."""
        rechazados = [c for c in comprobantes if c.estado == 'rechazado' and c.resuelto_en]
        if not rechazados:
            return set()
        clientes = self.env['res.partner'].sudo().union(*(c.orden_id.partner_id.commercial_partner_id
                                                          for c in rechazados))
        chats = self.env['dcasa.conversacion'].sudo().search([('partner_id.commercial_partner_id', 'in', clientes.ids)])
        ultima = defaultdict(lambda: None)
        for chat, cuando in self.env['dcasa.mensaje'].sudo()._read_group(
                [('conversacion_id', 'in', chats.ids), ('autor', '=', 'cliente'), ('tipo', '=', 'mensaje'),
                 ('adjunto_ids.dcasa_clase', 'not in', NO_SON_COMPROBANTE),
                 ('ts', '>=', min(c.resuelto_en for c in rechazados))],
                ['conversacion_id'], ['ts:max']):
            cliente = chat.partner_id.commercial_partner_id.id
            ultima[cliente] = max(filter(None, (ultima[cliente], cuando)))
        return {c.id for c in rechazados
                if (ultima[c.orden_id.partner_id.commercial_partner_id.id] or c.resuelto_en) > c.resuelto_en}

    @api.private
    @api.model
    def _salidas_devueltas(self, salidas):
        """Los ids de esas salidas cuya mercancía ya volvió al inventario con su devolución hecha."""
        if not salidas:
            return set()
        vueltas = self.env['stock.move'].sudo().search(
            [('origin_returned_move_id', 'in', salidas.move_ids.ids), ('state', '=', 'done')])
        return set(vueltas.origin_returned_move_id.picking_id.ids)

    # ------------------------------------------------------------------------
    # LA función: el paso de cada pedido
    # ------------------------------------------------------------------------

    @api.private
    @api.model
    def _pasos(self, ordenes):
        """``{id: {'paso', 'detalle', 'cuando', 'entrega', 'caso', 'pago'}}``. ``detalle``: el motivo de un problema o
        lo que se sabe del paso; ``cuando`` (UTC): a qué hora se entregó; ``entrega``: la del chofer que manda el paso;
        ``pago``: ``pagada``, ``abono`` o ``sin_pago``, con las reglas de Bodega."""
        ordenes = ordenes.sudo()
        hechos = self._hechos(ordenes)
        salida = {}
        for orden in ordenes:
            clave, datos = self._paso_de_la_orden(orden, hechos)
            salida[orden.id] = {
                'paso': clave, 'detalle': datos.get('detalle') or '', 'cuando': datos.get('cuando') or None,
                'entrega': datos.get('entrega') or self.env['dcasa.chofer.entrega'],
                'caso': orden.dcasa_za_caso_id, 'pago': hechos['pagos'].get(orden.id) or 'sin_pago'}
        return salida

    @api.private
    @api.model
    def _paso_de_la_orden(self, orden, hechos):
        if orden.state in BORRADORES:
            return self._paso_del_borrador(orden, hechos)
        pagada = hechos['pagos'].get(orden.id) == 'pagada'
        salidas = orden.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel'
            and p.location_dest_id.usage == 'customer').sorted('id')
        pasos = [self._paso_de_la_salida(salida, orden, hechos, salidas) for salida in salidas]
        if not pasos:
            por_entregar = any(linea.product_id.type != 'service' and linea.product_uom_qty > linea.qty_delivered
                               for linea in orden.order_line if linea.product_id and not linea.display_type)
            pasos = [('sin_salida', {})] if por_entregar else [('cerrado', {})]
        if pagada:
            return self._el_que_manda(pasos)
        # Sin pagar completo: manda el pago. De la mercancía solo cuenta lo que ya está con un chofer, un problema o que
        # nadie ha dicho cómo se entrega; «Mandar al chofer», Bodega y el retiro esperan el pago.
        pago = self._paso_del_pago(orden, hechos)
        if not any(motor.activo(clave) for clave, _d in pasos) and pasos[0][0] != 'cerrado' \
                and pago[0] in ('pago', 'comprobante'):
            return self._el_que_manda(pasos)          # ya se entregó todo: lo que deba lo lleva Caja, no esta pantalla
        cuentan = [p for p in pasos if motor.es_problema(p[0]) or p[0] in (
            'como', 'esperando_chofer', 'con_chofer', 'en_camino', 'reprogramado')]
        return self._el_que_manda([pago, *cuentan])

    @api.private
    @api.model
    def _el_que_manda(self, pasos):
        clave, datos = motor.mas_urgente(pasos)
        if clave == 'entregado':
            datos = dict(datos, cuando=max((d['cuando'] for c, d in pasos if d.get('cuando')), default=None))
        return clave, datos

    @api.private
    @api.model
    def _paso_del_pago(self, orden, hechos):
        """El pago todavía no está completo: ¿lo tiene Caja, lo rechazó, o falta mandárselo?"""
        comprobante = hechos['comprobantes'].get(orden.id)
        if comprobante and comprobante.estado == 'pendiente':
            return 'caja', {}
        if comprobante and comprobante.estado == 'rechazado':
            if comprobante.id in hechos['fotos_nuevas']:
                return 'comprobante', {}
            if comprobante.otra_foto_pedida_en:
                return 'foto_pedida', {}
            return 'rechazado', {'detalle': comprobante.motivo_rechazo}
        return 'pago', {}

    @api.private
    @api.model
    def _paso_del_borrador(self, orden, hechos):
        """Una cotización que ya es un pedido porque el cliente mandó su comprobante (Caja la confirma al validarlo).
        Caja no recibe un comprobante sin decir cómo se entrega: por eso eso va antes."""
        comprobante = hechos['comprobantes'].get(orden.id)
        pago = self._paso_del_pago(orden, hechos) if comprobante else ('comprobante', {})
        if comprobante and comprobante.estado == 'validado':
            pago = 'caja', {}
        if pago[0] in ('comprobante', 'pago') and hechos['exige_entrega']:
            falta = orden._dcasa_como_se_entrega()['falta']
            if falta:
                return 'como', {'falta': falta}
        return pago

    @api.private
    @api.model
    def _paso_de_la_salida(self, salida, orden, hechos, salidas):
        """El paso de UNA salida de bodega (un pedido con dos salidas tiene dos: manda la más urgente)."""
        entrega = hechos['entregas'].get(salida.id)
        con_el_chofer = self._paso_de_la_entrega(salida, entrega, hechos, salidas) if entrega else None
        return con_el_chofer or self._paso_en_bodega(salida, orden, entrega, hechos)

    @api.private
    @api.model
    def _paso_de_la_entrega(self, salida, entrega, hechos, salidas):
        """Lo que dice la entrega del chofer; ``None`` si todavía no la tiene (o Bodega la cerró sin chofer)."""
        estado = entrega.estado
        nombre = entrega.chofer_id.name
        if estado == 'entregada':
            return 'entregado', {'cuando': entrega.cerrada_el or salida.date_done}
        if estado == 'tomada':
            return ('en_camino' if entrega.en_camino_el else 'con_chofer'), {'detalle': nombre, 'entrega': entrega}
        if estado == 'disponible':
            return 'esperando_chofer', {'entrega': entrega}
        if estado == 'no_estuvo':
            return 'no_estuvo', {'detalle': entrega.ultima_nota, 'entrega': entrega}
        if estado == 'devuelta':
            repuesta = entrega.recibida_en_bodega_el and salidas[-1:] != salida
            if salida.id in hechos['volvieron'] or repuesta:
                return 'volvio', {}
            return 'devuelto', {'detalle': entrega.ultima_nota, 'entrega': entrega}
        if estado == 'pendiente' and entrega.reprogramada_para and entrega.reprogramada_para > hechos['hoy']:
            return 'reprogramado', {'entrega': entrega, 'detalle': motor_tablero.para_txt(
                entrega.reprogramada_para, entrega.reprogramada_franja or '')}
        return None

    @api.private
    @api.model
    def _paso_en_bodega(self, salida, orden, entrega, hechos):
        """Sin chofer todavía: lo que falta (decir cómo se entrega, Bodega, mandarlo) o si ya salió."""
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        Bodega = self.env['dcasa.bodega'].sudo()
        como = Bodega._como(salida, orden, hechos['flete'])
        if como == 'sin_definir' and Entrega._se_puede_mandar_sin_metodo(orden):
            como = 'envio'      # sin método, pero con la casa confirmada en el mapa: igual que «Mandar al chofer»
        transportista = como == 'envio' and por_transportista(salida, orden)
        if como == 'sin_definir' and (salida.state != 'done' or self._validar_no_es_entregar(salida, entrega, hechos)):
            return 'como', {}
        if salida.state == 'done':
            if como != 'envio' or transportista or not self._validar_no_es_entregar(salida, entrega, hechos):
                return 'entregado', {'cuando': salida.date_done}
            abierta = entrega and entrega.estado == 'pendiente'
            if not abierta and salida.date_done and salida.date_done < hechos['hace_un_mes']:
                return 'confirmar', {}
            return 'por_mandar', {'entrega': entrega}
        lista = Bodega._estado(Bodega._movimientos(salida)) == 'lista'
        if como == 'retiro':
            return ('retiro' if lista else 'bodega'), {}
        if transportista:
            return 'bodega', {}
        falta = Entrega._falta_de_la_salida(salida, como, hechos['pagos'].get(orden.id), entrega)
        if falta is None:
            return 'por_mandar', {'entrega': entrega}
        return 'bodega', {'detalle': '' if falta == RETIRO else falta}

    @api.private
    @api.model
    def _validar_no_es_entregar(self, salida, entrega, hechos):
        """¿Esa salida ya validada quiere decir «Listo en bodega» y no «entregado»? Con el ajuste encendido y desde que
        se encendió (lo de antes ya se entregó), o si su entrega del chofer sigue abierta."""
        if entrega and entrega.estado == 'pendiente':
            return True
        desde = hechos['listo_desde']
        return bool(hechos['listo'] and not (desde and salida.date_done and salida.date_done < desde))
