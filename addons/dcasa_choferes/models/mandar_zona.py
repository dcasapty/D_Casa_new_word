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

from odoo import api, models
from odoo.addons.dcasa_zona_ataque.models.ajustes import es_gerencia
from odoo.exceptions import UserError
from odoo.fields import Domain

from .mandar import MAX_ORDENES_DEL_CASO, SIN_CHOFER, SIN_SALIDA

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
    # «Elegir entrega» de «Mis pedidos» (``mis_pedidos.py``): retira en la tienda
    # ------------------------------------------------------------------

    @api.model
    def za_marcar_retiro(self, orden_id):
        """Desde «Mis pedidos»: una venta de la Zona ya confirmada que no dice cómo se entrega pasa a «Retira en la
        tienda» (su salida de bodega también). Solo la persona del caso y Gerencia."""
        usuario = self._za_quien(permitir_agente=False, escribe=True)
        if isinstance(orden_id, bool) or not isinstance(orden_id, int):
            raise UserError(self.env._('Esa venta no existe.'))
        orden = self.env['sale.order'].sudo().browse(orden_id).exists()
        persona = orden.dcasa_za_caso_id.persona_id
        if not orden or not orden.dcasa_za_caso_id or (
                not es_gerencia(usuario) and persona and persona._za_principal() != usuario._za_principal()):
            raise UserError(self.env._('Esa venta no es de tus clientes de la Zona.'))
        return self._za_poner_retiro_en_la_venta(orden, usuario)

    @api.private
    @api.model
    def _za_poner_retiro_en_la_venta(self, orden, usuario):
        """Lo mismo, con o sin caso. Quien llama ya comprobó el rol y que la venta es de ``usuario``."""
        metodo = self._za_metodo_retiro()
        if not metodo:
            raise UserError(self.env._(
                'No hay un método de entrega de «Retiro en tienda». Pídele a Gerencia que marque uno en Inventario › '
                'Configuración › Métodos de entrega («Es retiro en la tienda»).'))
        # Una venta confirmada no pasa por ``dcasa.envio.reglas._tocable`` (solo cotizaciones): aquí no cambia el total,
        # pero igual va con el candado y nunca con un pago en curso.
        self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [orden.id])
        if orden.sudo()._dcasa_pago_en_curso():
            raise UserError(self.env._('La venta %s tiene un pago en curso: no se cambia.', orden.name))
        if self.env['dcasa.mis.pedidos']._pasos(orden)[orden.id]['paso'] != 'como':
            raise UserError(self.env._('La venta %s ya dice cómo se entrega.', orden.name))
        orden.carrier_id = metodo
        orden.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel') and not p.carrier_id).carrier_id = metodo
        orden.message_post(body=self.env._('%s marcó que el cliente retira en la tienda.',
                                           usuario.name), subtype_xmlid='mail.mt_note')
        return {'ok': True}
