"""Lo que el chofer ve de su pago en su aplicación (decisión del dueño, 23 dic 2026; cambia la del 10 dic, «sin
dinero»).

Solo con «El chofer ve lo que se le paga» encendido (Envíos › Ajustes de los choferes; apagado de fábrica) y con la
cuenta de los envíos por pagar puesta. Sale **una sola cifra: el envío de ese viaje**, la misma que Gerencia ve en el
cierre semanal (``dcasa.envio.por.pagar.monto``). Nunca precios, totales, la venta, la factura ni su contacto de pago.

* Antes de entregar: «Te pagan B/. 15.00» (si la deuda todavía no nació: lo que la factura llevó a los envíos por
  pagar o, sin factura, el envío de la venta sin ITBMS, que es lo mismo que llegará).
* Entregado: «B/. 15.00 · Por pagarte» y, ya pagado a su contacto, «B/. 15.00 · Pagado el 23/12».
* «No estuvo en casa» o «Se devolvió»: «Lo decide la tienda» (sin cifra), salvo que Gerencia encienda que se pagan.
* La venta no cobró envío o salió gratis por promoción: «Sin envío cobrado» (nunca «B/. 0.00»).
* Se cobró envío pero no está en los envíos por pagar (facturado antes de encender la cuenta, o el envío de la venta
  quedó con otro viaje): «Pago por confirmar con la tienda», sin cifra.

Los totales de arriba del Historial salen de ``dcasa.chofer.cuenta`` filtrada por su ficha: la misma vista de Gerencia.
"""
from datetime import datetime

import pytz

from odoo import fields, models
from odoo.addons.dcasa_base import DCASA_TZ
from odoo.addons.dcasa_choferes.motor import reglas
from odoo.addons.dcasa_envios.models.por_pagar import FACTURAS_DE_CLIENTE

FALLIDAS = ('no_estuvo', 'devuelta')


def _dia_mes(momento):
    """«23/12» de un instante de la base (UTC), en la hora de Panamá."""
    return pytz.utc.localize(momento).astimezone(pytz.timezone(DCASA_TZ)).strftime('%d/%m') if momento else ''


def _cifra(monto):
    return f'B/. {monto or 0:,.2f}'


class DcasaChoferEntregaPago(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    def _envio_cobrado(self):
        """``(monto, cobrado)`` cuando todavía no hay envío por pagar de la venta: ``monto`` es lo que llegará a los
        envíos por pagar (las líneas marcadas de la factura o, sin factura, el envío de la venta sin ITBMS) y
        ``cobrado``, si la venta cobró envío aunque no esté ahí."""
        orden = self.sudo().order_id
        PorPagar = self.env['dcasa.envio.por.pagar']
        de_venta = sum(self.env['dcasa.tablero']._lineas_de_venta_de_envio(orden.order_line).mapped('price_subtotal'))
        facturada = any(factura.state == 'posted' and factura.move_type in FACTURAS_DE_CLIENTE
                        for factura in orden.invoice_ids)
        monto = PorPagar._monto_de_la_venta(orden) if facturada else de_venta
        return monto, de_venta > 0

    def _pago_del_viaje(self):
        self.ensure_one()
        ajustes = self.env['dcasa.chofer.ajustes']._pago_vigente()
        entrega = self.sudo()
        if not ajustes['ve'] or entrega.estado == 'cancelada':
            return super()._pago_del_viaje()
        deuda = self.env['dcasa.envio.por.pagar'].sudo().search([('orden_id', '=', entrega.order_id.id)], limit=1)
        if not deuda and not entrega.company_id.dcasa_envio_cuenta_pasivo_id:
            return super()._pago_del_viaje()   # los envíos por pagar están apagados: no hay de dónde decir una cifra
        if entrega.estado in FALLIDAS and not ajustes['fallido']:
            return {'estado': reglas.PAGO_REVISION, 'frase': self.env._('Lo decide la tienda')}
        cerrada = entrega.estado in ('entregada', *FALLIDAS)
        if deuda and deuda.entrega_id != entrega.picking_id:
            # Una venta tiene un solo envío por pagar, ligado a su primera salida: este es otro viaje de la misma venta.
            return {'estado': reglas.PAGO_POR_CONFIRMAR, 'frase': self.env._('Pago por confirmar con la tienda')}
        if deuda:
            monto = reglas.monto_txt(deuda.monto)
            if not cerrada:
                return {'estado': reglas.PAGO_TE_PAGAN, 'monto': monto}
            if deuda.estado != 'pagado':
                return {'estado': reglas.PAGO_POR_PAGARTE, 'monto': monto, 'frase': self.env._('Por pagarte')}
            # La misma regla de la cuenta de Gerencia (``pagado_a_otro``): solo es «a otro» si el chofer tiene un
            # contacto ligado y se le pagó a uno distinto.
            contacto = entrega.chofer_id.contacto_pago_id
            if not contacto or deuda.chofer_id == contacto:
                return {'estado': reglas.PAGO_PAGADO, 'monto': monto,
                        'frase': self.env._('Pagado el %s', _dia_mes(deuda.pagado_el))}
            return {'estado': reglas.PAGO_REVISION, 'monto': monto,
                    'frase': self.env._('Pagado a otro contacto: habla con la tienda')}
        monto, cobrado = entrega._envio_cobrado()
        if monto > 0 and not cerrada:
            return {'estado': reglas.PAGO_TE_PAGAN, 'monto': reglas.monto_txt(monto)}
        if monto > 0 or cobrado:
            return {'estado': reglas.PAGO_POR_CONFIRMAR, 'frase': self.env._('Pago por confirmar con la tienda')}
        return {'estado': reglas.PAGO_SIN_ENVIO, 'frase': self.env._('Sin envío cobrado')}


class DcasaChoferPago(models.Model):
    _inherit = 'dcasa.chofer'

    def _pago_de_la_semana(self):
        """«Esta semana: B/. X por cobrar · B/. Y ya pagado», de la misma vista que mira Gerencia en el cierre semanal
        (``dcasa.chofer.cuenta``), solo las filas de este chofer. Vacío si Gerencia no lo encendió."""
        self.ensure_one()
        ajustes = self.env['dcasa.chofer.ajustes']._pago_vigente()
        if not ajustes['ve']:
            return super()._pago_de_la_semana()
        hoy = datetime.now(pytz.timezone(DCASA_TZ)).date()
        inicio = reglas.inicio_de_semana(hoy, ajustes['empieza'])
        Cuenta = self.env['dcasa.chofer.cuenta'].sudo()
        filas = Cuenta.search([('chofer_id', '=', self.id), ('semana', '=', fields.Date.to_string(inicio))])
        antes = sum(Cuenta.search([('chofer_id', '=', self.id), ('semana', '<', fields.Date.to_string(inicio)),
                                   ('situacion', '=', 'pendiente')]).mapped('monto_pendiente'))
        return {'por_cobrar': _cifra(sum(filas.mapped('monto_pendiente'))),
                'pagado': _cifra(sum(filas.mapped('monto_pagado'))),
                'antes': _cifra(antes) if antes > 0 else '', 'dia_pago': ajustes['dia']}
