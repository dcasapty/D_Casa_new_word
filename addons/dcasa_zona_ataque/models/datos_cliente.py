"""«Copiar datos» y «Mandar al cliente»: los datos del pedido en un texto listo para pegar en WhatsApp, para que el
cliente los confirme (pedido del dueño, 2026-12-22).

El texto se arma en UN solo lugar (``dcasa.enlace.pago._texto_para_confirmar``) para la Zona y para Conversaciones. Va
completo, sin tapar: es para el chat del propio cliente, y solo lo recibe quien puede ver ese chat. **Sin saludo**
(corrección del dueño): la conversación ya va andando y el cliente está por pagar. Nunca se manda solo: queda en la
caja de escribir para que la persona lo revise.
"""
from odoo import api, models
from odoo.addons.dcasa_contactos.models import identificacion as I
from odoo.addons.dcasa_socios.models import bien_escrito as B
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.exceptions import UserError

from .pago_cobro import dinero

MAX_LINEAS = 12


class TextoParaConfirmar(models.AbstractModel):
    _inherit = 'dcasa.enlace.pago'

    @api.private
    @api.model
    def _texto_para_confirmar(self, cliente, orden=None):
        """El texto con los datos de ``cliente`` y, si hay, de su cotización. Lo que no está dice «falta»."""
        cliente = cliente.sudo()
        orden = orden.sudo() if orden else self.env['sale.order'].sudo()
        falta = self.env._('falta')
        ficha = cliente if cliente.vat or not cliente.parent_id else cliente.commercial_partner_id
        documento = orden.dcasa_compra_cedula or ficha.vat
        contacto = orden.partner_invoice_id
        correo = contacto.email if contacto.dcasa_correo_de_compra else cliente.email
        nombre = '' if RS.falta_el_nombre(cliente.name) else cliente.name.strip()
        telefono = cliente.phone or orden.partner_shipping_id.phone
        lineas = [
            (self.env._('Nombre'), nombre or falta),
            (I.etiqueta(documento, ficha.dcasa_tipo_id), documento or falta),
            (self.env._('Celular'), B.telefono_para_guardar(telefono) or telefono or falta),
            (self.env._('Correo'), correo or falta),
        ]
        lineas += self._entrega_para_confirmar(orden) if orden else self._direccion_para_confirmar(cliente)
        saluda = RS.primer_nombre(cliente.name)
        que = self.env._('confírmame estos datos para tu pedido, por favor:') if orden \
            else self.env._('confírmame estos datos, por favor:')
        partes = [f'{saluda}, {que}' if saluda else que[:1].upper() + que[1:],
                  '\n'.join(f'{etiqueta}: {valor}' for etiqueta, valor in lineas)]
        if orden:
            partes.append(self._pedido_para_confirmar(orden))
        partes.append(self.env._('¿Está todo bien?'))
        return '\n\n'.join(partes)

    @api.private
    @api.model
    def _direccion_para_confirmar(self, destino):
        falta = self.env._('falta')
        calle = ', '.join(dict.fromkeys(p.strip() for p in (
            destino.street, destino._dcasa_ubic_donde() if destino._dcasa_ubic_punto() else destino.city)
            if p and p.strip()))
        como_llegar = ', '.join(dict.fromkeys(
            p.strip() for p in (destino.street2, destino.dcasa_referencia) if p and p.strip()))
        lineas = [(self.env._('Dirección'), calle or falta), (self.env._('Casa e indicaciones'), como_llegar or falta)]
        recibe = ' · '.join(p for p in (destino.dcasa_recibe, destino.dcasa_tel_respaldo) if p)
        return lineas + ([(self.env._('Recibe'), recibe)] if recibe else [])

    @api.private
    @api.model
    def _entrega_para_confirmar(self, orden):
        como = self.env['dcasa.envio.reglas'].sudo()._orden_como_dict(orden)
        lineas = [(self.env._('Entrega'), como['nombre'] or self.env._('falta'))]
        if como['opcion'] == 'retiro':
            return lineas
        return lineas + self._direccion_para_confirmar(orden.partner_shipping_id or orden.partner_id)

    @api.private
    @api.model
    def _pedido_para_confirmar(self, orden):
        Compra, Envio = self.env['dcasa.compra.enlace'], self.env['dcasa.envio.reglas'].sudo()
        productos = orden.order_line.filtered(lambda ln: not ln.display_type and not ln._dcasa_es_envio())
        lineas = [self.env._('Pedido %s', orden.name)]
        lineas += [f'• {ln.product_uom_qty:g} x {Compra._nombre_de_linea(ln)}: {dinero(ln.price_total)}'
                   for ln in productos[:MAX_LINEAS]]
        if len(productos) > MAX_LINEAS:
            lineas.append(self.env._('• y %s más', len(productos) - MAX_LINEAS))
        como = Envio._orden_como_dict(orden)
        if como['opcion'] != 'retiro':
            precio = Compra._precio_del_envio(orden, como)
            falta = como['falta'] in ('envio', 'tarifa') or not como['opcion']
            lineas.append(self.env._('Envío: %s', self.env._('falta') if falta else precio[:1].lower() + precio[1:]))
        lineas.append(self.env._('Total: %s con ITBMS', dinero(orden.amount_total)) if orden.amount_tax
                      else self.env._('Total: %s', dinero(orden.amount_total)))
        return '\n'.join(lineas)


class ZaCasoDatosDelCliente(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def za_datos_para_confirmar(self, caso_id, orden_id=None):
        """``{texto}`` con los datos del cliente del caso y de su cotización (``orden_id`` o la más reciente sin pagar).
        Solo la persona de la Zona y Gerencia: no manda nada."""
        self._za_quien(permitir_agente=False)
        caso = self._za_caso_para(caso_id, abierto=False)
        if orden_id:
            orden = self._za_orden_del_caso(caso, orden_id)
        else:
            orden = self._za_cotizacion_de_la_zona(caso) or self._za_cotizaciones_del_cliente(caso)[:1]
        return {'texto': self.env['dcasa.enlace.pago']._texto_para_confirmar(caso.sudo().partner_id, orden)}


class ConversacionDatosDelCliente(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def datos_para_confirmar(self, conversacion_id, orden_id=None):
        """Lo mismo para el cliente de ESE chat, con el interruptor «Enlace de pago para las vendedoras»."""
        self._exigir_enlace_pago_encendido()
        conv = self._para_panel(conversacion_id)
        if not conv.partner_id:
            raise UserError(self.env._('Esta conversación todavía no tiene un cliente.'))
        orden = self._orden_del_chat(conv, orden_id) if orden_id else self._ordenes_para_enlace(conv)[:1]
        return {'texto': self.env['dcasa.enlace.pago']._texto_para_confirmar(conv.sudo().partner_id, orden)}
