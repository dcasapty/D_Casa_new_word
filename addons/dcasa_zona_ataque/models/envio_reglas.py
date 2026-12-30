"""LAS reglas de «🚚 Envío», en un solo lugar (aprobado por la dueña el 2026-12-22: las personas con la MISMA
herramienta que Juan). Las usan la Zona (``dcasa.za.caso``, ``envio_ubicacion.py`` y ``caja_api.py``) y Conversaciones
(``dcasa.conversacion``, ``envio_conversaciones.py``), igual que ``dcasa.enlace.pago`` con el enlace de pago. Aquí
**no** se mira quién llama ni de quién es el chat: eso lo revisa cada puerta antes.

* Los precios salen SOLO de la tabla y el motor de Juan (``dcasa_envios``), con su promoción. Un lugar sin tarifa no
  suma nada: «Este envío se cotiza aparte». Uno Express no tiene tarifa: el precio lo pone una persona en cada
  cotización.
* Una venta confirmada, pagada, con un pago en curso o con un comprobante que Caja está revisando **nunca se cambia**:
  solo se dice qué es distinto (``_freno``).
* Si la cotización ya se le mandó al cliente y el total cambia, se dice y se ofrece mandarla otra vez.
* Las coordenadas no salen nunca de aquí: solo la zona («Barrio Colón, La Chorrera»).
"""
import logging
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_envios.motor.texto import dinero
from odoo.addons.dcasa_ubicacion.models.enlace import HORAS_PUNTO_DE_ESTE_CHAT
from odoo.addons.dcasa_ubicacion.models.zona import UbicacionInvalida
from odoo.addons.dcasa_ubicacion.motor import enlaces_mapa, geo
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

OPCIONES_DE_ENTREGA = ('domicilio', 'ferguson', 'uno_express', 'retiro')
ESTADOS_ABIERTOS = ('draft', 'sent')
MAX_ORDENES = 10
MAX_MONTO_A_MANO = 1000.0
MAX_TEXTO_UBICACION = 2000
# «8.9012, -79.8013» (lo que copia Google Maps al tocar un punto).
PAR_SUELTO = re.compile(r'^\s*\(?\s*(-?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*\)?\s*$')


def iso(momento):
    return H.a_iso(momento) if momento else None


class SaleOrderEnvioDelChat(models.Model):
    _inherit = 'sale.order'

    dcasa_envio_aparte = fields.Char(
        'Envío que se cotiza aparte', readonly=True, copy=False,
        help='El lugar al que va y que no tiene tarifa en la tabla de envíos: el total no lleva ese envío y el enlace '
             'de pago lo avisa antes de salir. Lo marca el sistema.')
    dcasa_envio_aparte_visto = fields.Boolean(
        'Una persona confirmó cobrar sin ese envío', readonly=True, copy=False,
        help='Mientras no, la cotización no se puede pagar en línea ni firmar: tampoco con un enlace mandado antes.')
    dcasa_envio_total_enviado = fields.Float(
        'Total que tiene el cliente', readonly=True, copy=False, digits=(16, 2),
        help='El total de la cotización que ya se le mandó, si después cambió por la entrega, o el del enlace de pago '
             'que tiene. Se borra al volver a mandarla.')

    def action_quotation_sent(self):
        resultado = super().action_quotation_sent()
        self.env['dcasa.envio.reglas']._ya_se_mando(self)
        return resultado

    def _dcasa_pide_domicilio(self):
        # La Zona puede marcar «se le lleva» antes de escoger el método de entrega.
        return self.env['dcasa.envio.reglas']._opcion(self) == 'domicilio'

    def _dcasa_aparte_por_confirmar(self):
        """¿Va a un lugar sin tarifa y ninguna persona ha confirmado que se cobra sin ese envío? Como Uno Express sin
        precio (``dcasa_ubicacion/models/uno_express.py``): no se paga en línea ni se firma."""
        self.ensure_one()
        orden = self.sudo()
        return bool(orden.state in ESTADOS_ABIERTOS and orden.dcasa_envio_aparte and not orden.dcasa_envio_aparte_visto
                    and orden.env['dcasa.envio.reglas']._sin_tarifa(orden))

    def _has_to_be_paid(self):
        return super()._has_to_be_paid() and not self._dcasa_aparte_por_confirmar()

    def _has_to_be_signed(self):
        return super()._has_to_be_signed() and not self._dcasa_aparte_por_confirmar()

    def _dcasa_flete_exigir(self):
        """Al abrir un pago, también con un enlace que el cliente ya tenía."""
        # A donde no vamos lo dice ``dcasa_ubicacion/models/no_vamos.py``: nadie le va a confirmar un costo.
        if any(orden._dcasa_aparte_por_confirmar() and not orden._dcasa_no_vamos() for orden in self):
            raise UserError(self.env._('Todavía te confirmamos el costo del envío a tu zona. Escríbenos y te pasamos '
                                       'el total para pagar.'))
        return super()._dcasa_flete_exigir()


class EnvioReglas(models.AbstractModel):
    _name = 'dcasa.envio.reglas'
    _description = 'Reglas del envío en el chat (Zona y Conversaciones)'

    # ------------------------------------------------------------------
    # El precio (la tabla y el motor de Juan)
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _cifras(self, lugar_id):
        """El precio del envío a ``lugar_id`` como lo da el motor (``dcasa_envios/motor``), el ITBMS del producto del
        transportista (el mismo de «Agregar envío») y el texto para el cliente. Nada se calcula en la pantalla."""
        if not self.env['dcasa.envio.tarifa'].sudo()._estado_publico()['aprobada']:
            raise UserError(self.env._('La tarifa de envíos todavía no está aprobada por Gerencia: no hay precio de '
                                       'envío todavía.'))
        herramientas = self.env['brian.herramientas'].sudo()
        try:
            tarjeta = herramientas._j_envio_tarjeta(herramientas._j_envio_lugar(lugar_id))
        except BrianError as error:
            raise UserError(str(error)) from None
        lugar = herramientas._j_envio_como_lo_ve(tarjeta)
        datos = {'lugar_id': tarjeta['id'], 'lugar': lugar, 'zona': tarjeta.get('zona') or ''}
        sin_precio = herramientas._j_envio_sin_precio_para_el_cliente(tarjeta)
        if sin_precio:
            return {**datos, 'con_precio': False, 'texto': '',
                    'frase': sin_precio.get('por_que') or sin_precio.get('frase_para_el_cliente') or ''}
        total = tarjeta['total']
        transportista = self.env['sale.order'].sudo()._dcasa_envio_transportista()
        empresa = self.env.company
        impuestos = transportista.product_id.taxes_id._filter_taxes_by_company(empresa) if transportista \
            else self.env['account.tax']
        lleva_itbms = bool(impuestos.flatten_taxes_hierarchy().filtered('amount'))
        con_itbms = total
        if lleva_itbms:
            calculo = impuestos.compute_all(total, currency=empresa.currency_id, quantity=1.0,
                                            product=transportista.product_id)
            con_itbms = round(calculo['total_included'], 2)
        if lleva_itbms:
            texto = self.env._('El envío a %(lugar)s cuesta %(total)s con ITBMS.', lugar=lugar, total=dinero(con_itbms))
        else:
            texto = self.env._('El envío a %(lugar)s cuesta %(total)s.', lugar=lugar, total=dinero(con_itbms))
        return {**datos, 'con_precio': True, 'envio': total, 'envio_texto': tarjeta.get('total_txt') or dinero(total),
                'lleva_itbms': lleva_itbms, 'total_con_itbms': con_itbms, 'total_con_itbms_texto': dinero(con_itbms),
                'desglose': [f"{fila['texto']}: {fila['monto']}" for fila in tarjeta.get('desglose') or []],
                'frase': '', 'texto': texto}

    @api.private
    @api.model
    def _cifras_o_aparte(self, lugar):
        """Las cifras de ``lugar`` (registro), o ``None`` si ese envío se cotiza aparte (sin lugar de la tabla cerca, la
        tarifa en revisión, un lugar sin revisar, archivado o sin precio)."""
        if not lugar:
            return None
        try:
            cifras = self._cifras(lugar.id)
        except UserError:
            return None
        return cifras if cifras['con_precio'] else None

    # ------------------------------------------------------------------
    # Poner la entrega en la cotización (sin revisar si se puede tocar: ver ``_tocable``)
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _poner(self, orden, envio):
        """Cotiza el envío con la calculadora (la misma de Juan: precio de la tarifa y promoción vigente) y lo suma a
        la cotización. ``envio``: ``{'lugar': texto}``, ``{'lugar_id': N}``, ``{'retiro': True}``, ``{'ferguson':
        True}``, ``{'uno_express': True, 'monto': N}`` o ``{'quitar': True}``. Un lugar que no está claro NO es un
        error: se dice qué hace falta y la cotización queda sin envío."""
        herramientas = self.env['brian.herramientas']
        try:
            if envio.get('quitar'):
                orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
                return {'estado': 'quitado', 'agregado': False}
            if envio.get('retiro'):
                # «Retira en la tienda» (plan pago → chofer, 2026-12-18): sin envío y con el método de retiro, así
                # Bodega lo pone en «Para retirar en tienda» y no le cae a un chofer.
                # (La misma regla que usa el enlace de pago: ``dcasa.enlace.pago._poner_retiro``.)
                self.env['dcasa.enlace.pago']._poner_retiro(orden)
                return {'estado': 'retiro', 'agregado': False, 'retiro': True,
                        'frase': self.env._('Retira en la tienda: no lleva envío.')}
            if envio.get('ferguson'):
                return self._poner_ferguson(orden)
            if envio.get('uno_express'):
                return self._poner_uno_express(orden, envio.get('monto'))
            self._pasar_a_domicilio(orden)
            if not self.env['dcasa.envio.tarifa'].sudo()._estado_publico()['aprobada']:
                return {'estado': 'en_revision', 'agregado': False, 'frase': self.env._(
                    'La tarifa de envíos todavía no está aprobada por Gerencia: no hay precio de envío todavía.')}
            if envio.get('lugar_id') is not None:
                tarjeta = herramientas._j_envio_tarjeta(herramientas._j_envio_lugar(envio['lugar_id']))
            else:
                tarjeta = herramientas._j_envio_buscar(envio.get('lugar'))
                if 'estado' in tarjeta:   # no encontrado, varios o dos iguales con otro precio
                    return {'agregado': False, **{k: v for k, v in tarjeta.items() if k != 'instruccion'}}
            sin_precio = herramientas._j_envio_sin_precio_para_el_cliente(tarjeta)
            if sin_precio:
                return {'agregado': False, **{k: v for k, v in sin_precio.items() if k != 'instruccion'}}
            lugar = self.env['dcasa.envio.lugar'].sudo().browse(tarjeta['id'])
            puesto = orden._dcasa_envio_poner(lugar, tarjeta['total'])
            if not puesto['puesto']:
                return {'agregado': False, 'estado': puesto['motivo'],
                        'frase': self._porque_no_se_puso(puesto['motivo'])}
            orden.sudo().filtered('dcasa_envio_aparte').write({'dcasa_envio_aparte': False})
            datos, _orden, _resultado = herramientas._j_envio_con_promocion(
                None, tarjeta, orden=orden, resultado=puesto['resultado'],
                prometido=puesto.get('terminos') if puesto.get('ya_estaba') else None)
            return {'agregado': True, 'estado': 'precio', 'lugar': datos['lugar'],
                    'envio_normal_texto': datos['envio_normal_texto'], 'promocion': datos['promocion'],
                    'frase': datos['frase_para_el_cliente']}
        except BrianError as error:   # los errores de uso de las herramientas de Juan, en español
            raise UserError(str(error)) from None

    @api.private
    @api.model
    def _porque_no_se_puso(self, motivo):
        return {
            'confirmada': self.env._('No se pudo sumar el envío: la venta ya está confirmada.'),
            'ajeno': self.env._('No se cambió: el envío de esta cotización lo puso una persona. Quítalo en la '
                                'cotización y vuelve a tocar aquí.'),
            'sin_transportista': self.env._('No se pudo sumar el envío: falta el método de «Entrega a domicilio» en '
                                            'Inventario › Configuración › Métodos de entrega. Avísale a Gerencia.'),
        }.get(motivo, self.env._('No se pudo sumar el envío (%s).', motivo))

    @api.private
    @api.model
    def _pasar_a_domicilio(self, orden):
        """Antes de sumar el envío a domicilio: si retiraba en la tienda, en Ferguson o iba por Uno Express, ya no."""
        if orden.carrier_id.dcasa_ferguson or orden.carrier_id.dcasa_uno_express:
            # El flete a Ferguson (o lo de Uno Express) sale: si no, el envío de la tabla lo vería «de persona» y no se
            # sumaría.
            orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
            orden.carrier_id = False
        elif self.env['dcasa.enlace.pago']._entrega(orden) == 'retiro':
            orden.carrier_id = False   # ahora va a domicilio: el envío de abajo lo dice

    @api.private
    @api.model
    def _ferguson_no(self, orden):
        """Por qué esta cotización no puede ir por Ferguson, en palabras sencillas, o ``''``."""
        orden = orden.sudo()
        if not orden._dcasa_ferguson_metodo():
            return self.env._(
                'No hay un método de entrega «Lo retiras en una sucursal de Ferguson» publicado. Pídele a Gerencia que '
                'lo revise en Inventario › Configuración › Métodos de entrega.')
        if orden._dcasa_destino_darien():
            return self.env._('A Darién no se envía (ni a domicilio ni por Ferguson): retira en la tienda.')
        sitio = self._sitio(orden)
        lineas = orden.order_line.filtered(
            lambda ln: not ln.display_type and not ln._dcasa_es_envio() and ln.product_id)
        if sitio and sitio.dcasa_ferguson_sin_colchon and any(linea._dcasa_lleva_colchon() for linea in lineas):
            return self.env._('Ferguson no lleva colchones: escoge «Retira en la tienda» o el envío a domicilio.')
        if orden.currency_id.compare_amounts(self._flete_ferguson(orden), 0) <= 0:
            return self.env._('El flete hasta Ferguson está en $0 en Ajustes › Sitio web: pídele a Gerencia que lo '
                              'ponga antes de escoger Ferguson.')
        return ''

    @api.private
    @api.model
    def _sitio(self, orden):
        return orden.website_id or self.env['website'].sudo().search([], order='id', limit=1)

    @api.private
    @api.model
    def _flete_ferguson(self, orden):
        sitio = self._sitio(orden)
        return sitio._dcasa_flete_monto() if sitio else 0.0

    @api.private
    @api.model
    def _poner_ferguson(self, orden):
        """«Sucursal de Ferguson» (2026-12-19): el cliente lo retira en una sucursal de Ferguson. Lo mismo que la opción
        B de la tienda web (``dcasa_ubicacion/models/flete.py``): el método de Ferguson y el flete de la tienda a
        Ferguson del ajuste del sitio; no con colchones (si el sitio lo dice) ni a Darién. Ferguson no lo lleva a la
        casa: eso se le dice al cliente."""
        orden = orden.sudo()
        motivo = self._ferguson_no(orden)
        if motivo:
            raise UserError(motivo)
        monto = self._flete_ferguson(orden)
        orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
        orden.set_delivery_line(orden._dcasa_ferguson_metodo(), monto)
        return {'estado': 'ferguson', 'agregado': True, 'ferguson': True,
                'frase': self.env._('Lo retira en una sucursal de Ferguson: lleva el flete de la tienda a Ferguson '
                                    '(%s). Ferguson NO lo lleva a la casa y le cobra su parte al retirar.',
                                    f'${monto:,.2f}')}

    @api.private
    @api.model
    def _poner_uno_express(self, orden, monto=None):
        """«Uno Express»: sin ``monto`` queda «Tarifa por confirmar» (sin línea de envío: un $0.00 se leería como envío
        gratis); con ``monto``, el precio que puso la persona para ESTA cotización, con su nota."""
        orden = orden.sudo()
        metodo = self.env['delivery.carrier']._dcasa_uno_express_metodo()
        if not metodo:
            raise UserError(self.env._('No hay un método de entrega «Uno Express» activo. Pídele a Gerencia que lo '
                                       'revise en Inventario › Configuración › Métodos de entrega.'))
        if monto is not None:
            if isinstance(monto, bool) or not isinstance(monto, (int, float)) or not 0 < monto <= MAX_MONTO_A_MANO \
                    or orden.currency_id.compare_amounts(monto, 0) <= 0:
                raise UserError(self.env._('El precio de Uno Express es un monto en dólares mayor que $0.00 y hasta '
                                           '%s.', dinero(MAX_MONTO_A_MANO)))
            monto = orden.currency_id.round(monto)
        orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
        if monto is None:
            orden.carrier_id = metodo
            return {'estado': 'uno_express', 'agregado': False, 'uno_express': True, 'frase': self.env._(
                'Va por Uno Express: tarifa por confirmar. El total todavía no lleva ese envío; ponle el precio para '
                'poder sacar el enlace de pago.')}
        orden.set_delivery_line(metodo, monto)
        orden.message_post(body=self.env._('%(quien)s le puso el precio al envío por Uno Express: %(monto)s.',
                                           quien=self.env.user.name, monto=dinero(monto)),
                           subtype_xmlid='mail.mt_note')
        return {'estado': 'uno_express', 'agregado': True, 'uno_express': True,
                'frase': self.env._('Va por Uno Express: %s.', dinero(monto))}

    # ------------------------------------------------------------------
    # ¿Se puede tocar? Y el total que ya tiene el cliente
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _freno(self, orden):
        """Por qué esta venta NO se cambia: ``pagada``, ``confirmada``, ``cerrada``, ``pago`` (un pago en curso),
        ``caja`` (Caja está revisando un comprobante) o ``''``."""
        orden = orden.sudo()
        if self.env['dcasa.za.caso']._za_pago_confirmado(orden):
            return 'pagada'
        if orden.state == 'sale':
            return 'confirmada'
        if orden.state not in ESTADOS_ABIERTOS or orden.locked:
            return 'cerrada'
        if orden._dcasa_pago_en_curso():
            return 'pago'
        if self.env['dcasa.za.comprobante'].sudo().search_count(
                [('orden_id', '=', orden.id), ('estado', '=', 'pendiente')], limit=1):
            return 'caja'
        return ''

    @api.private
    @api.model
    def _texto_del_freno(self, orden, freno):
        if not freno:
            return ''
        porque = {'pagada': self.env._('ya está pagada'), 'confirmada': self.env._('ya está confirmada'),
                  'cerrada': self.env._('está cerrada'), 'pago': self.env._('tiene un pago en curso'),
                  'caja': self.env._('tiene un comprobante que Caja está revisando')}[freno]
        return self.env._('%(n)s %(porque)s: no se cambia.', n=orden.sudo().name, porque=porque)

    @api.private
    @api.model
    def _tocable(self, orden):
        """``orden`` con el candado de la base (dos toques a la vez van uno detrás del otro) y con ``sudo``, o
        ``UserError`` si ya no se cambia."""
        orden = orden.sudo()
        self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [orden.id])
        freno = self._freno(orden)
        if freno:
            raise UserError(self._texto_del_freno(orden, freno))
        return orden

    @api.private
    @api.model
    def _anotar_total(self, orden, antes):
        """Tras un cambio: si ya se le había mandado al cliente y el total es otro, se guarda el que él tiene."""
        orden = orden.sudo()
        if orden.state == 'sent' and not orden.dcasa_envio_total_enviado \
                and orden.currency_id.compare_amounts(antes, orden.amount_total):
            orden.dcasa_envio_total_enviado = antes

    @api.private
    @api.model
    def _ya_se_mando(self, ordenes):
        """Se le volvió a mandar la cotización: el cliente ya tiene el total de ahora."""
        ordenes.sudo().filtered('dcasa_envio_total_enviado').write({'dcasa_envio_total_enviado': 0.0})

    @api.private
    @api.model
    def _tiene_el_enlace(self, orden):
        """Salió un enlace de pago: el cliente tiene el total de ahora, aunque la cotización siga en borrador."""
        orden = orden.sudo()
        if orden.state in ESTADOS_ABIERTOS:
            orden.dcasa_envio_total_enviado = orden.amount_total

    @api.private
    @api.model
    def _confirmar_aparte(self, orden, usuario):
        """Una persona leyó que el envío no va en el total y decidió cobrar así: ya se puede pagar en línea."""
        orden = orden.sudo()
        if not usuario._brian_es_agente() and orden._dcasa_aparte_por_confirmar():
            orden.dcasa_envio_aparte_visto = True
            orden.message_post(body=self.env._(
                '%(quien)s confirmó que se cobra sin el envío a %(donde)s, que se cotiza aparte.', quien=usuario.name,
                donde=orden.dcasa_envio_aparte), subtype_xmlid='mail.mt_note')

    @api.private
    @api.model
    def _total_que_cambio(self, orden):
        """``{antes_texto, ahora_texto}`` si el cliente tiene una cotización con otro total, o ``None``."""
        orden = orden.sudo()
        antes = orden.dcasa_envio_total_enviado
        if orden.state not in ESTADOS_ABIERTOS or not antes \
                or not orden.currency_id.compare_amounts(antes, orden.amount_total):
            return None
        return {'antes_texto': dinero(antes), 'ahora_texto': dinero(orden.amount_total)}

    # ------------------------------------------------------------------
    # «¿Cómo se entrega?»: lo que se ve
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _opcion(self, orden):
        """``domicilio``, ``ferguson``, ``uno_express``, ``retiro`` o ``''`` (nadie lo ha dicho)."""
        orden = orden.sudo()
        if self.env['dcasa.enlace.pago']._entrega(orden) == 'retiro':
            return 'retiro'
        return orden._dcasa_entrega_opcion() or ('domicilio' if orden.dcasa_za_a_domicilio else '')

    @api.private
    @api.model
    def _lineas_de_envio(self, orden):
        return orden.sudo().order_line.filtered(lambda ln: not ln.display_type and ln._dcasa_es_envio())

    @api.private
    @api.model
    def _lugar_sumado(self, orden):
        return self._lineas_de_envio(orden).dcasa_envio_lugar_id[:1]

    @api.private
    @api.model
    def _sin_tarifa(self, orden):
        """Si va a domicilio a un lugar SIN tarifa y ese envío no está cobrado, el nombre de ese lugar; si no, ``''``.
        Un envío con el precio que puso una persona sí está cobrado."""
        orden = orden.sudo()
        if self._opcion(orden) != 'domicilio':
            return ''
        envios = self._lineas_de_envio(orden)
        if any(ln._dcasa_envio_ajeno() and ln.price_unit > 0 for ln in envios):
            return ''
        destino = orden._dcasa_destino_de_entrega()
        if destino and destino._dcasa_ubic_confiable() and not self._cifras_o_aparte(destino.dcasa_ubic_lugar_id):
            return destino._dcasa_ubic_donde() or self.env._('su ubicación')
        return (orden.dcasa_envio_aparte or '') if not envios.dcasa_envio_lugar_id else ''

    @api.private
    @api.model
    def _orden_como_dict(self, orden):
        """Una cotización para «¿Cómo se entrega?»: qué se decidió, cuánto cuesta y si se puede cambiar."""
        orden = orden.sudo()
        opcion = self._opcion(orden)
        envios = self._lineas_de_envio(orden)
        monto = sum(envios.mapped('price_total'))
        cobrado = orden.currency_id.compare_amounts(monto, 0) > 0
        lugar = envios.dcasa_envio_lugar_id[:1]
        nombre = {'domicilio': self.env._('A domicilio'), 'ferguson': self.env._('Sucursal de Ferguson'),
                  'uno_express': self.env._('Uno Express'), 'retiro': self.env._('Retira en la tienda')}.get(opcion, '')
        zona, precio, falta, no_vamos = '', '', '', ''
        if opcion == 'retiro':
            precio = self.env._('Sin envío')
        elif opcion == 'uno_express':
            falta = 'tarifa' if not cobrado else ''
            precio = dinero(monto) if cobrado else self.env._('Tarifa por confirmar')
        elif opcion:
            zona = lugar.display_name or ''
            sin_tarifa = self._sin_tarifa(orden)
            no_vamos = orden.sudo()._dcasa_no_vamos()
            if no_vamos:
                zona, falta, precio = no_vamos, 'aparte', self.env._('A esa zona no vamos')
            elif sin_tarifa:
                zona, falta = sin_tarifa, 'aparte'
                precio = self.env._('Se cotiza aparte')
            elif cobrado:
                precio = dinero(monto)
            elif envios.dcasa_promocion_envio_id:
                precio = self.env._('Gratis por la promoción')
            else:
                falta, precio = 'envio', self.env._('Falta sumar el envío')
        freno = self._freno(orden)
        return {'id': orden.id, 'numero': orden.name, 'estado': orden.state, 'total': round(orden.amount_total, 2),
                'total_texto': dinero(orden.amount_total), 'opcion': opcion, 'nombre': nombre, 'zona': zona,
                'no_vamos': bool(no_vamos), 'precio_texto': precio, 'falta': falta, 'freno': freno,
                'freno_texto': self._texto_del_freno(orden, freno), 'total_cambio': self._total_que_cambio(orden),
                'ferguson_texto': dinero(self._flete_ferguson(orden)), 'ferguson_no': self._ferguson_no(orden)}

    @api.private
    @api.model
    def _casa_de_antes(self, cliente, orden=None):
        """«¿A la misma casa?»: la dirección confirmada en el mapa de la última compra de este cliente, o vacío. No la
        de un regalo («otra casa») ni un punto puesto hoy en el chat (ese ya se ofrece con su tarjeta)."""
        cliente = cliente.sudo().commercial_partner_id
        vacia = self.env['res.partner'].sudo()
        if not cliente:
            return vacia
        hace_poco = fields.Datetime.now() - timedelta(hours=HORAS_PUNTO_DE_ESTE_CHAT)
        compras = self.env['sale.order'].sudo().search(
            [('partner_id', 'child_of', cliente.id), ('state', '=', 'sale'), ('id', '!=', orden.id if orden else 0)],
            order='date_order desc, id desc', limit=MAX_ORDENES)
        for compra in compras:
            casa = compra.partner_shipping_id
            if casa and casa.commercial_partner_id == cliente and not casa.dcasa_otra_casa \
                    and self._opcion(compra) == 'domicilio' and casa._dcasa_ubic_confiable():
                return vacia if casa.dcasa_ubic_fecha and casa.dcasa_ubic_fecha >= hace_poco else casa
        return vacia

    @api.private
    @api.model
    def _casa_como_dict(self, casa):
        if not casa:
            return None
        cifras = self._cifras_o_aparte(casa.dcasa_ubic_lugar_id)
        return {'zona': casa._dcasa_ubic_donde(), 'referencia': casa.dcasa_referencia or '',
                'precio_texto': cifras['total_con_itbms_texto'] if cifras else ''}

    @api.private
    @api.model
    def _panel(self, cliente, ordenes):
        """Todo lo de «¿Cómo se entrega?» de un cliente: sus cotizaciones abiertas, la casa de su compra anterior y si
        hay un enlace del mapa esperándolo."""
        ordenes = ordenes[:MAX_ORDENES]
        return {'ordenes': [self._orden_como_dict(orden) for orden in ordenes],
                'casa': self._casa_como_dict(self._casa_de_antes(cliente)) if ordenes else None,
                'uno_express': bool(self.env['delivery.carrier']._dcasa_uno_express_metodo()),
                'retiro': bool(self.env['dcasa.za.caso']._za_metodo_retiro()),
                'esperando': self.env['dcasa.envio.tarjeta']._esperando(cliente)}

    @api.private
    @api.model
    def _ventas_sin_entregar(self, cliente):
        """La última venta confirmada a domicilio del cliente que todavía no se entrega (o vacío)."""
        cliente = cliente.sudo().commercial_partner_id
        if not cliente:
            return self.env['sale.order']
        ventas = self.env['sale.order'].sudo().search(
            [('partner_id', 'child_of', cliente.id), ('state', '=', 'sale')], order='date_order desc, id desc', limit=3)
        return ventas.filtered(lambda v: self._opcion(v) == 'domicilio' and v.picking_ids.filtered(
            lambda p: p.state not in ('done', 'cancel')))[:1]

    # ------------------------------------------------------------------
    # «¿Cómo se entrega?»: contestarlo
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _decidir(self, orden, opcion, ficha=None, lugar_id=None, monto=None, misma_casa=False, forzar=False):
        """La respuesta a «¿Cómo se entrega?» en ``orden`` (de la puerta: ya revisó quién llama y de quién es). El total
        se pone al día. ``domicilio``: suma el envío a ``lugar_id`` (escrito), a la casa de su compra anterior
        (``misma_casa``) o al punto de ``ficha``; sin nada de eso, queda «A domicilio» y falta el envío. ``forzar``: al
        punto de ``ficha`` aunque la cotización ya tenga otro envío."""
        if opcion not in OPCIONES_DE_ENTREGA:
            raise UserError(self.env._('Las formas de entrega son: a domicilio, sucursal de Ferguson, Uno Express o '
                                       'retira en la tienda.'))
        orden = self._tocable(orden)
        antes = orden.amount_total
        if opcion == 'domicilio':
            envio = self._a_domicilio(orden, ficha, lugar_id, misma_casa, forzar)
        else:
            envio = self._poner(orden, {opcion: True, 'monto': monto})
            orden.write({'dcasa_za_a_domicilio': False, 'dcasa_envio_aparte': False})
        self._anotar_total(orden, antes)
        return {'orden': self._orden_como_dict(orden), 'envio': envio, 'mensaje': self._mensaje(orden, envio)}

    @api.private
    @api.model
    def _a_domicilio(self, orden, ficha, lugar_id, misma_casa, forzar=False):
        if misma_casa:
            ficha = self._casa_de_antes(orden.partner_id, orden)
            if not ficha:
                raise UserError(self.env._('Este cliente ya no tiene una casa confirmada de una compra anterior: '
                                           'escribe el lugar o pídele su ubicación.'))
        self._pasar_a_domicilio(orden)
        if not orden.dcasa_za_a_domicilio:
            orden.dcasa_za_a_domicilio = True
        if lugar_id is None and not misma_casa and not forzar and any(
                ln.dcasa_envio_lugar_id or ln.price_unit > 0 for ln in self._lineas_de_envio(orden)):
            return {'estado': 'ya_estaba', 'agregado': False,    # ya tiene su envío: solo se confirma que es así
                    'frase': self.env._('Va a domicilio: el envío ya está en la cotización.')}
        if lugar_id is None and ficha:
            return self._sumar_el_punto(orden, ficha)
        if lugar_id is None:
            return {'estado': 'falta_envio', 'agregado': False, 'frase': self.env._(
                'Va a domicilio. Falta sumar el envío: escribe el lugar o pídele su ubicación.')}
        envio = self._poner(orden, {'lugar_id': lugar_id})
        if not envio.get('agregado') and envio.get('estado') not in ('ajeno', 'confirmada', 'sin_transportista'):
            lugar = self.env['dcasa.envio.lugar'].sudo().browse(lugar_id).exists()
            self._queda_aparte(orden, lugar.display_name or self.env._('ese lugar'))
        return envio

    @api.private
    @api.model
    def _sumar_el_punto(self, orden, ficha):
        """Suma a ``orden`` (ya tocable) el envío al punto de ``ficha`` y la deja como la dirección de entrega: el
        chofer recibe el punto, Waze y Google Maps. Sin tarifa para ese punto: no suma nada."""
        ficha = ficha.sudo()
        if orden.partner_shipping_id != ficha:
            orden.partner_shipping_id = ficha
        self._pasar_a_domicilio(orden)
        if not orden.dcasa_za_a_domicilio:
            orden.dcasa_za_a_domicilio = True
        lugar = ficha.dcasa_ubic_lugar_id
        if not self._cifras_o_aparte(lugar):
            self._queda_aparte(orden, ficha._dcasa_ubic_donde() or self.env._('su ubicación'))
            if self.env['dcasa.ubicacion'].sudo()._precio(lugar).get('motivo') == 'no_vamos':
                return {'estado': 'no_vamos', 'agregado': False, 'frase': self.env._(
                    'A esa zona no vamos (Envíos › A dónde no vamos). No se sumó nada.')}
            return {'estado': 'aparte', 'agregado': False,
                    'frase': self.env._('Este envío se cotiza aparte: su zona no tiene tarifa. No se sumó nada.')}
        return self._poner(orden, {'lugar_id': lugar.id})

    @api.private
    @api.model
    def _queda_aparte(self, orden, donde):
        """Va a un lugar sin tarifa: el envío que el sistema había sumado para OTRO lugar ya no es el suyo y sale (uno
        que puso una persona se queda)."""
        ya_no_van = self._lineas_de_envio(orden).filtered(lambda ln: ln._dcasa_envio_del_sistema())
        visto = orden.dcasa_envio_aparte_visto and orden.dcasa_envio_aparte == donde and not ya_no_van
        ya_no_van.unlink()
        orden.write({'dcasa_envio_aparte': donde, 'dcasa_envio_aparte_visto': visto, 'dcasa_za_a_domicilio': True})

    @api.private
    @api.model
    def _mensaje(self, orden, envio, con_cambio=True):
        """Lo que se le dice a la persona después de cambiar la entrega. ``con_cambio``: también que el cliente tiene el
        total de antes (la tarjeta del chat no lo repite: lo dice la línea del pedido)."""
        if envio.get('estado') in ('precio', 'ferguson') or (envio.get('uno_express') and envio.get('agregado')):
            monto = sum(self._lineas_de_envio(orden).mapped('price_total'))
            texto = self.env._('Envío de %(monto)s sumado a %(n)s. Total: %(total)s.', monto=dinero(monto),
                               n=orden.name, total=dinero(orden.amount_total)) if monto > 0 else self.env._(
                'Envío sumado a %(n)s con la promoción. Total: %(total)s.', n=orden.name,
                total=dinero(orden.amount_total))
        else:
            texto = envio.get('frase') or envio.get('frase_para_el_cliente') or self.env._('Listo.')
        if orden._dcasa_aparte_por_confirmar():
            texto += ' ' + self.env._('No se puede pagar en línea (tampoco con un enlace de antes) hasta que lo '
                                      'confirmes al mandar el enlace de pago, o le pongas el envío.')
        if con_cambio and self._total_que_cambio(orden):
            texto += ' ' + self.env._('El cliente tiene la cotización con el total de antes: mándasela otra vez.')
        return texto

    # ------------------------------------------------------------------
    # El punto del cliente
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _destino(self, fichas):
        """De las fichas posibles, la del punto más reciente (si alguna lo tiene) o, si ninguna, la primera: ahí se
        guarda lo que mande el cliente."""
        con_punto = fichas.filtered(lambda f: f._dcasa_ubic_punto() is not None)
        if con_punto:
            return con_punto.sorted(lambda f: f.dcasa_ubic_fecha or fields.Datetime.from_string('1970-01-01'),
                                    reverse=True)[:1]
        return fichas[:1]

    @api.private
    @api.model
    def _punto_de_hoy(self, ficha):
        """``ficha`` si su punto es fiable y se puso hace menos de 24 horas (el mismo criterio con que Juan cotiza sin
        volver a preguntar); si no, vacío."""
        limite = fields.Datetime.now() - timedelta(hours=HORAS_PUNTO_DE_ESTE_CHAT)
        return ficha if ficha and ficha._dcasa_ubic_confiable() and ficha.dcasa_ubic_fecha \
            and ficha.dcasa_ubic_fecha >= limite else ficha.browse()

    @api.private
    @api.model
    def _lugar_del_punto(self, destino):
        """El lugar de la tabla del punto de ``destino``, o ``UserError`` con lo que falta, en palabras sencillas."""
        if not destino or destino._dcasa_ubic_punto() is None:
            raise UserError(self.env._(
                'Todavía no tenemos la ubicación exacta de este cliente: toca «Pedir ubicación al cliente» o pega el '
                'enlace de Google Maps que te mandó.'))
        if not destino.dcasa_ubic_lugar_id:
            raise UserError(self.env._(
                'Su ubicación (%s) queda lejos de los lugares de la tabla de envíos: ese envío se cotiza aparte.',
                destino.dcasa_ubic_zona or self.env._('sin zona')))
        return destino.dcasa_ubic_lugar_id

    @api.private
    @api.model
    def _guardar_punto(self, destino, texto, referencia=None):
        """Guarda como punto de entrega de ``destino`` el enlace de Google Maps, Waze o Apple Maps (o las coordenadas
        «8.90, -79.80») que mandó el cliente. Lo confirma quien lo pega. Devuelve la zona."""
        if not isinstance(texto, str) or not texto.strip():
            raise UserError(self.env._('Pega el enlace de Google Maps (o de Waze) o las coordenadas que mandó el '
                                       'cliente.'))
        if referencia is not None and not isinstance(referencia, str):
            raise UserError(self.env._('Las indicaciones tienen que ser texto.'))
        if not destino:
            raise UserError(self.env._('Esta conversación todavía no tiene un cliente.'))
        texto = texto.strip()[:MAX_TEXTO_UBICACION]
        suelto = PAR_SUELTO.match(texto)
        if suelto:
            punto, origen = geo.punto(float(suelto.group(1)), float(suelto.group(2))), 'pin'
        else:
            punto, origen = enlaces_mapa.coordenadas(texto, resolver_cortos=True), 'enlace'
        if not punto:
            raise UserError(self.env._(
                'Ese enlace no trae el punto (puede ser una búsqueda por nombre). Pídele al cliente que comparta su '
                'ubicación o mándale el enlace del mapa con «Pedir ubicación al cliente».'))
        try:
            return destino.sudo()._dcasa_poner_ubicacion(*punto, origen, referencia=(referencia or None),
                                                         confirmada=True)
        except UbicacionInvalida as error:
            raise UserError(str(error.args[0])) from None

    @api.private
    @api.model
    def _ubicacion_como_dict(self, destino, enlace):
        """Lo que el panel «🚚 Envío» muestra del punto del cliente (sin coordenadas sueltas: van dentro de los dos
        botones). ``enlace``: el último que se le pidió (``dcasa.ubicacion.enlace``) o vacío."""
        datos = {'tiene_punto': False, 'confiable': False, 'zona': '', 'origen': '', 'referencia': '', 'recibe': '',
                 'telefono_respaldo': '', 'enlaces': None, 'recibida_el': None, 'pedida': None, 'con_precio': False,
                 'lugar_id': None, 'destino': destino.display_name if destino else ''}
        if destino:
            resumen = destino._dcasa_ubic_resumen()
            datos.update({k: resumen.get(k) for k in ('tiene_punto', 'confiable', 'zona', 'origen', 'referencia',
                                                       'recibe', 'telefono_respaldo')})
            datos['enlaces'] = resumen.get('enlaces')
            if resumen['tiene_punto']:
                datos['recibida_el'] = iso(destino.dcasa_ubic_fecha)
                lugar = destino.dcasa_ubic_lugar_id
                precio = self.env['dcasa.ubicacion'].sudo()._precio(lugar)
                datos.update({'lugar_id': lugar.id or None, 'con_precio': bool(precio['con_precio'])})
        if enlace:
            datos['pedida'] = {'el': iso(enlace.create_date), 'vence': iso(enlace.vence), 'estado': enlace.estado}
        # «📍 Ubicación recibida»: el cliente marcó su punto (con el enlace, o ya lo tenía confiable). «vencida»: no
        # abrió el enlace en 24 horas; no se le escribe solo, la persona lo vuelve a mandar si quiere.
        datos['estado'] = 'recibida' if datos['confiable'] else 'pedida' if enlace and enlace.estado == 'vigente' \
            else 'vencida' if enlace and not enlace.usado_el else 'sin_punto'
        return datos
