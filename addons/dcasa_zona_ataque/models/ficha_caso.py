"""Lo que hace falta para la «ficha del caso» en UNA sola consulta (pedido de la dueña, 2026-12-11; la herramienta es
``ficha_del_caso`` de ``herramientas_za_ficha.py``).

Hoy, para saber con quién se está hablando, un agente pide la cola, abre el caso, mira el chat, pregunta si se le puede
escribir y busca su cotización: cinco o seis consultas. Estos métodos juntan lo que falta en un solo recorrido. TODO es
solo lectura y privado (no se llama por RPC); quién lo ve y cómo se neutraliza el texto del cliente lo decide la
herramienta.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain

from . import reglas as R

MAX_COTIZACIONES_EN_LA_FICHA = 3
MAX_LINEAS_POR_COTIZACION = 12


class ZaCasoFicha(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_cotizaciones_de_la_ficha(self):
        """Las cotizaciones ABIERTAS del cliente (borrador o enviada, sin vencer, con monto): las de su oportunidad
        y las suyas, la más reciente primero. Los precios son los de Odoo tal cual (sin ITBMS por línea; el total, con
        ITBMS): aquí no se calcula ni se inventa ninguno."""
        self.ensure_one()
        caso = self.sudo()
        hoy = self.env['dcasa.reparto']._hoy()
        suyas = Domain('partner_id', 'child_of', caso.partner_id.commercial_partner_id.ids)
        if caso.lead_id:
            suyas |= Domain('opportunity_id', 'in', caso.lead_id.ids)
        dominio = Domain('state', 'in', ('draft', 'sent')) & Domain('locked', '=', False) \
            & Domain('amount_total', '>', 0) \
            & (Domain('validity_date', '=', False) | Domain('validity_date', '>=', hoy)) & suyas
        return self.env['sale.order'].sudo().search(dominio, order='id desc', limit=MAX_COTIZACIONES_EN_LA_FICHA)

    @api.private
    def _za_intentos(self):
        """Cuántas veces se le ha escrito sin que conteste: ``{sin_respuesta, de_personas_o_agentes, ultimo_en,
        maximo, primer_mensaje_en}``. Es la misma cuenta que usa el tope de insistencias (``_za_sin_respuesta``): los
        textos libres de la Zona desde que el cliente escribió por última vez; la cotización, las fotos, el pago y la
        factura no cuentan."""
        self.ensure_one()
        caso = self.sudo()
        chat = caso.conversacion_id.sudo()
        n, humanos, ultimo = chat._za_sin_respuesta() if chat else (0, 0, None)
        return {
            'sin_respuesta': n, 'de_personas_o_agentes': humanos, 'ultimo_en': ultimo,
            'maximo': 1 + R.cargar_za()['seguimientos'], 'primer_mensaje_en': caso.contactado_en or None,
        }

    @api.private
    def _za_es_socio(self):
        """¿Es socio del programa? El mismo criterio que la ficha del panel de Conversaciones: ya entró con su PIN y su
        cuenta está activa (con código pero sin PIN todavía es un cliente que no la reclamó)."""
        self.ensure_one()
        ficha = self.sudo().partner_id.commercial_partner_id
        return bool(ficha.dcasa_reclamada and ficha.dcasa_socio_estado == 'activo')

    @api.private
    def _za_ultimos_mensajes(self):
        """``(el último mensaje de cualquiera de sus dos chats, el último que escribió el cliente)``: el del QR (donde
        escribe la Zona) y el del WhatsApp oficial (solo contexto). Sin los programados ni los que fallaron."""
        self.ensure_one()
        caso = self.sudo()
        Mensaje = self.env['dcasa.mensaje'].sudo()
        chats = caso.conversacion_id | caso.conversacion_oficial_id
        if not chats:
            return Mensaje.browse(), Mensaje.browse()
        base = [('conversacion_id', 'in', chats.ids), ('tipo', '=', 'mensaje'),
                ('estado_envio', 'not in', ('programado', 'fallido'))]
        orden = 'ts desc, id desc'
        return (Mensaje.search(base, order=orden, limit=1),
                Mensaje.search(base + [('direccion', '=', 'entrante')], order=orden, limit=1))

    @api.private
    def _za_horas_desde(self, momento, ahora=None):
        """Cuántas horas (con un decimal) pasaron desde ``momento``; ``None`` si no hay momento."""
        if not momento:
            return None
        ahora = ahora or fields.Datetime.now()
        return round(max((ahora - momento) / timedelta(hours=1), 0.0), 1)

    @api.private
    def _za_entrega_visible(self):
        """PUNTO DE EXTENSIÓN. Cómo va la entrega a domicilio del último pedido del cliente (preparando, en camino,
        entregada o no pudimos entregarla), con las palabras de Mi cuenta y sin nada del chofer, o ``None``. Solo
        lectura. De fábrica nada: ``dcasa_choferes`` (que depende de este módulo) lo llena; sin él, el caso se ve
        igual."""
        self.ensure_one()
