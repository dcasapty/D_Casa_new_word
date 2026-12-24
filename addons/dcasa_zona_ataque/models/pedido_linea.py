"""La línea del pedido arriba del chat (2026-12-22, diseños 1, 2 y 7): número y total, Pago → Bodega → Chofer y, a la
derecha, cómo se entrega. UNA sola tira en la Zona y en Conversaciones: es la misma barra de «¿Cómo se entrega?»
(``dcasa.envio.reglas._panel``) con los tres pasos encima; no hay otra franja.

* **En qué paso va** lo dice ``_pasos_de``. Con ``dcasa_choferes`` es ``dcasa.mis.pedidos._pasos``, la misma función
  de «Mis pedidos». Sin ese módulo se sabe lo que dicen el pago, el comprobante y la salida de bodega, y no se pinta
  el chofer.
* **Qué pedidos**: las cotizaciones abiertas con algo adentro y las ventas confirmadas del cliente. Lo terminado sale
  unos días y solo si no hay nada vivo.
* **Un botón, como mucho**: lo que le toca hacer a quien mira con ese pedido (``_accion_de``)."""
from datetime import timedelta

from odoo import api, fields, models

from .linea_reglas import CHOFER, TERMINADOS, circulos

MAX_VENTAS = 6
DIAS_DE_LO_TERMINADO = 7
PRIORIDAD = {'rechazado': 10, 'pago': 20, 'caja': 61, 'bodega': 63}


class PedidoLinea(models.AbstractModel):
    _name = 'dcasa.pedido.linea'
    _description = 'La línea del pedido arriba del chat'

    @api.private
    @api.model
    def _pasos_de(self, ordenes):
        """``{id: {'paso', 'detalle', 'pago', 'cuando'}}``. ``pago``: ``'pagada'``, ``'abono'`` o ``''``."""
        Reglas, Caso = self.env['dcasa.comprobante.reglas'], self.env['dcasa.za.caso']
        ultimo = {}
        for comprobante in self.env['dcasa.za.comprobante'].sudo().search([('orden_id', 'in', ordenes.ids)],
                                                                          order='id'):
            ultimo[comprobante.orden_id.id] = comprobante
        pasos = {}
        for orden in ordenes.sudo():
            comprobante = ultimo.get(orden.id)
            pago = 'pagada' if Reglas._pagado_completo(orden) else 'abono' if Caso._za_pago_confirmado(orden) else ''
            detalle, cuando = '', None
            if pago == 'pagada':
                salidas = Caso._za_salidas(orden)
                hecha = salidas and all(s.state == 'done' for s in salidas)
                paso = 'salio' if hecha else 'bodega'
                cuando = max(salidas.mapped('date_done')) if hecha else None
            elif comprobante and comprobante.estado == 'pendiente':
                paso = 'caja'
            elif comprobante and comprobante.estado == 'rechazado':
                paso, detalle = 'rechazado', comprobante.motivo_rechazo or ''
            else:
                paso = 'pago'
            pasos[orden.id] = {'paso': paso, 'detalle': detalle, 'pago': pago, 'cuando': cuando}
        return pasos

    @api.private
    @api.model
    def _con_chofer(self):
        """¿Se sabe qué pasa con el chofer? (``dcasa_choferes`` dice que sí)."""
        return False

    @api.private
    @api.model
    def _prioridad(self, paso):
        """Cuál sale primero si hay varios: lo que tiene un problema, lo que le toca a la persona, lo demás."""
        return PRIORIDAD.get(paso, 90)

    @api.private
    @api.model
    def _motivo(self, paso):
        """El motivo de un problema, en una frase, o ``''``."""
        return self.env._('Caja lo rechazó: %s', paso['detalle']) if paso['paso'] == 'rechazado' else ''

    @api.private
    @api.model
    def _accion_de(self, orden, paso, usuario, en):
        """``{clave, texto}`` del botón de la línea, o ``None``. ``en``: ``'zona'`` o ``'conversaciones'``. Las
        acciones (mandar al chofer, pedir otra foto…) son de ``dcasa_choferes``."""
        return None

    @api.private
    @api.model
    def _tercero(self, orden):
        """Cómo se llama el tercer paso: el chofer, la transportista o el retiro."""
        metodo = orden.sudo().carrier_id
        if metodo.dcasa_es_retiro:
            return self.env._('Retiro'), 'retiro'
        if metodo.dcasa_ferguson:
            return self.env._('Ferguson'), 'ferguson'
        if metodo.dcasa_uno_express:
            return self.env._('Uno Express'), 'uno_express'
        return self.env._('Chofer'), 'chofer'

    @api.private
    @api.model
    def _linea(self, orden, paso, usuario, en):
        """Lo que se pinta de ``orden``: ``{paso, pago, pasos[], motivo, terminado, accion}``."""
        nombre, icono = self._tercero(orden)
        nombres = {'pago': self.env._('Pago'), 'bodega': self.env._('Bodega'), CHOFER: nombre}
        pasos = [{'clave': cual, 'nombre': nombres[cual], 'icono': icono if cual == CHOFER else cual, 'estado': estado,
                  'texto': texto}
                 for cual, estado, texto in circulos(paso['paso'], paso['pago'], paso['detalle'], self._con_chofer())]
        return {'paso': paso['paso'], 'pago': paso['pago'], 'pasos': pasos, 'motivo': self._motivo(paso),
                'terminado': paso['paso'] in TERMINADOS, 'accion': self._accion_de(orden, paso, usuario, en)}

    @api.private
    @api.model
    def _pedidos(self, cotizaciones, ventas, usuario, en):
        """Los pedidos de la tira, el que manda primero: lo de «¿Cómo se entrega?» de cada uno y su ``linea``."""
        Reglas = self.env['dcasa.envio.reglas'].sudo()
        ordenes = (cotizaciones | ventas[:MAX_VENTAS]).sudo()
        if not ordenes:
            return []
        pasos = self._pasos_de(ordenes)
        vivos = ordenes.filtered(lambda o: pasos[o.id]['paso'] not in TERMINADOS)
        if not vivos:
            limite = fields.Datetime.now() - timedelta(days=DIAS_DE_LO_TERMINADO)
            vivos = ordenes.filtered(lambda o: (pasos[o.id]['cuando'] or o.date_order) >= limite).sorted(
                lambda o: pasos[o.id]['cuando'] or o.date_order, reverse=True)[:1]
        puesto = {orden.id: n for n, orden in enumerate(ordenes)}     # a igual prioridad, el orden de la puerta
        vivos = vivos.sorted(lambda o: (self._prioridad(pasos[o.id]['paso']), puesto[o.id]))
        return [{**Reglas._orden_como_dict(orden), 'linea': self._linea(orden, pasos[orden.id], usuario, en)}
                for orden in vivos]


class ZaCasoPedidoLinea(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_ventas_de_la_linea(self):
        """Las ventas confirmadas del cliente (o de su oportunidad), las más nuevas primero; nunca las de otro caso."""
        self.ensure_one()
        caso = self.sudo()
        suyas = ['|', ('partner_id', 'child_of', caso.partner_id.commercial_partner_id.ids),
                 ('opportunity_id', '=', caso.lead_id.id or -1)]
        return self.env['sale.order'].sudo().search(
            [*suyas, ('state', '=', 'sale'), ('dcasa_za_caso_id', 'in', (False, caso.id))],
            order='date_order desc, id desc', limit=MAX_VENTAS)

    @api.model
    def za_como_se_entrega(self, caso_id):
        """Lo de siempre y ``pedidos``: la línea del pedido (número, total, Pago → Bodega → Chofer y la entrega)."""
        datos = super().za_como_se_entrega(caso_id)
        caso = self._za_caso_para(caso_id, abierto=False)
        cotizaciones = self._za_cotizaciones_del_cliente(caso).filtered('order_line')
        cotizaciones = cotizaciones.filtered(lambda o: o.dcasa_za_caso_id == caso) | cotizaciones
        datos['pedidos'] = self.env['dcasa.pedido.linea']._pedidos(
            cotizaciones, caso._za_ventas_de_la_linea(), self.env.user, 'zona')
        return datos


class DcasaConversacionPedidoLinea(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def ficha(self, conversacion_id):
        """La ficha del chat y, en ``envio.pedidos``, la línea del pedido. La persona de la Zona, Gerencia y los
        administradores ven también las ventas ya confirmadas; una vendedora con su interruptor, sus cotizaciones."""
        datos = super().ficha(conversacion_id)
        if datos['envio'].get('activo'):
            conv = self._para_panel(conversacion_id)
            ventas = self.env['sale.order']
            if self._envio_del_equipo():
                ventas = ventas.search([
                    ('partner_id', 'child_of', conv.partner_id.sudo().commercial_partner_id.id),
                    ('state', '=', 'sale')], order='date_order desc, id desc', limit=MAX_VENTAS)
            datos['envio']['pedidos'] = self.env['dcasa.pedido.linea']._pedidos(
                self._envio_ordenes(conv), ventas, self.env.user, 'conversaciones')
        return datos
