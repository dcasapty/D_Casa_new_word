"""Los avisos de la tienda web por Telegram a la gente de la Zona (pedido del dueño, 2026-12-15; interruptores en
``ajustes_avisos.py``).

1. **Compra web pagada que hay que coordinar** (una sola vez por compra, ``dcasa_za_aviso_web_en``).
2. **Entrega web que no sale** después de las horas de los Ajustes (a lo sumo un recordatorio por día de Panamá y por
   compra, ``dcasa_za_recordatorio_entrega_en``; deja de recordar a los ``DIAS_MAX_RECORDATORIO``). Un solo mensaje por
   corrida con la lista.

«Pagada» es la definición única del sistema (``website_dcasa``: transacción cobrada o autorizada, o factura con cobro):
una compra «Web: pago pendiente» no entra. «Salió» es: una salida de bodega hecha, o todas canceladas, o (con
``dcasa_choferes``) una entrega que un chofer ya tomó o cerró. Una compra sin nada que entregar no se coordina.

Privacidad: el aviso lleva lo mínimo para actuar: el nombre de pila (un celular puesto de nombre sale enmascarado), el
número del pedido, el monto y la ciudad con su provincia; nunca el teléfono, el correo ni la dirección exacta (la misma
regla del botón «Coordinar mi entrega por WhatsApp»). El enlace abre el pedido en Odoo, que pide entrar con usuario.

Lo manda un cron aparte (cada 10 minutos y solo en el horario laboral de Juan): nada de esto cuelga de una compra ni de
un pago. Primero se marca y después se manda: si Telegram falla, queda en el registro y no se reintenta en bucle.
"""
import logging
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.fields import Domain

from .mcp_za import nombre_sin_celular

_logger = logging.getLogger(__name__)

ZONA_PANAMA = pytz.timezone('America/Panama')
PARAMETRO_DESDE = 'dcasa_zona_ataque.aviso_compra_web_desde'
# Una compra se avisa hasta estos días después de confirmada (si el cron estuvo parado, no se avisa lo de hace semanas).
DIAS_MAX_COMPRA = 7
# Una entrega que no sale se recuerda, como mucho, durante estos días.
DIAS_MAX_RECORDATORIO = 30
MAX_COMPRAS_POR_CORRIDA = 20
MAX_REVISAR_ENTREGAS = 300
MAX_EN_LA_LISTA = 8
# Una entrega con chofer en estos estados ya salió de la tienda (``dcasa_choferes``; se lee solo si está instalado).
ENTREGA_CHOFER_SALIO = ('tomada', 'entregada', 'no_estuvo', 'devuelta')


def dinero(valor):
    return f'${valor:,.2f}'


class SaleOrderAvisosZona(models.Model):
    _inherit = 'sale.order'

    dcasa_za_aviso_web_en = fields.Datetime(
        'Aviso de compra web a la Zona', readonly=True, copy=False, index='btree_not_null',
        help='Cuándo se le avisó por Telegram a la gente de la Zona de esta compra web pagada (una sola vez).')
    dcasa_za_recordatorio_entrega_en = fields.Datetime(
        'Último recordatorio de entrega a la Zona', readonly=True, copy=False,
        help='El último recordatorio por Telegram de que esta compra web pagada todavía no sale (a lo sumo uno por '
             'día).')

    # ------------------------------------------------------------------
    # Las piezas del aviso
    # ------------------------------------------------------------------

    @api.model
    def _za_dominio_web_pagada(self):
        """Compra de la tienda web, confirmada, con monto y con pago recibido (lo contrario de «Web: pago
        pendiente»)."""
        return Domain([('website_id', '!=', False), ('state', '=', 'sale'), ('amount_total', '>', 0)]) \
            & self._dcasa_dominio_con_pago()

    def _za_hay_que_entregar(self):
        """¿Tiene algo que entregar o retirar? (una compra solo de servicios no se coordina)."""
        self.ensure_one()
        try:
            return bool(self.sudo()._has_deliverable_products())
        except Exception:   # noqa: BLE001 — sin saberlo, se avisa igual
            return True

    def _za_entrega_ya_salio(self):
        """¿Ya salió? Una salida de bodega hecha, todas canceladas, o una entrega con chofer tomada o cerrada."""
        self.ensure_one()
        orden = self.sudo()
        salidas = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        if salidas and (any(p.state == 'done' for p in salidas) or all(p.state == 'cancel' for p in salidas)):
            return True
        if 'dcasa.chofer.entrega' in self.env and self.env['dcasa.chofer.entrega'].sudo().search_count(
                [('order_id', '=', orden.id), ('estado', 'in', ENTREGA_CHOFER_SALIO)], limit=1):
            return True
        return False

    def _za_es_retiro(self):
        self.ensure_one()
        carrier = self.sudo().carrier_id
        return bool(carrier and not carrier._dcasa_es_domicilio())

    def _za_con_flete(self):
        """¿La entrega va hasta una transportista (el flete de ``dcasa_ubicacion``)? Nunca falla."""
        self.ensure_one()
        try:
            return bool(self.sudo()._dcasa_coordinar_con_transportista())
        except Exception:   # noqa: BLE001
            _logger.warning('Zona de Ataque: no se pudo saber si la compra %s lleva flete.', self.id, exc_info=True)
            return False

    def _za_monto_del_flete(self):
        self.ensure_one()
        orden = self.sudo()
        if not hasattr(orden, '_dcasa_flete_linea'):
            return 0.0
        return sum(orden._dcasa_flete_linea().mapped('price_total'))

    def _za_ya_escribio_para_coordinar(self):
        """¿El cliente ya escribió (por cualquier canal de Juan) un mensaje con el número del pedido, como el que
        arma el botón «Coordinar mi entrega por WhatsApp»?"""
        self.ensure_one()
        orden = self.sudo()
        if not orden.name:
            return False
        return bool(self.env['dcasa.mensaje'].sudo().search_count([
            ('direccion', '=', 'entrante'), ('tipo', '=', 'mensaje'), ('texto', 'ilike', orden.name),
            ('ts', '>=', orden.create_date or orden.date_order)], limit=1))

    def _za_nombre_de_pila(self):
        self.ensure_one()
        nombre = nombre_sin_celular(self.sudo().partner_id.name or self.sudo().partner_id.display_name)
        return nombre.split()[0] if nombre.split() else nombre

    def _za_enlace(self):
        self.ensure_one()
        return f'{self.get_base_url()}/odoo/sale.order/{self.id}'

    def _za_caso_del_cliente(self):
        """El caso abierto de la Zona del cliente (o vacío)."""
        self.ensure_one()
        comercial = self.sudo().partner_id.commercial_partner_id
        return self.env['dcasa.za.caso'].sudo().search(
            [('partner_id', 'child_of', comercial.id), ('abierto', '=', True)], order='id desc', limit=1)

    def _za_linea_de_la_entrega(self):
        """Cómo se entrega, en una línea con lo que hay que hacer."""
        self.ensure_one()
        if self._za_es_retiro():
            return self.env._('🏬 Retiro en tienda: coordina el día en que pasa a buscarlo.')
        if self._za_con_flete():
            monto = self._za_monto_del_flete()
            flete = self.env._(' (pagó %s de flete)', dinero(monto)) if monto else ''
            return self.env._('🚚 Va con flete hasta la transportista%s: coordina con Ferguson u otra empresa de '
                              'transporte y avísale al cliente cuándo sale.', flete)
        return self.env._('🏠 Entrega a domicilio: coordina el día y la hora con el cliente.')

    def _za_linea_de_whatsapp(self):
        self.ensure_one()
        if self._za_ya_escribio_para_coordinar():
            return self.env._('💬 Ya escribió para coordinar: busca «%s» en Conversaciones y contéstale.', self.name)
        return self.env._('💬 Todavía no escribió por WhatsApp para coordinar: escríbele tú.')

    def _za_texto_compra_web(self):
        """El aviso de una compra web pagada."""
        self.ensure_one()
        orden = self.sudo()
        destino = orden._dcasa_destino_corto()
        lineas = [
            self.env._('🛒 Compra web pagada: hay que coordinar'),
            self.env._('%(cliente)s pagó el pedido %(pedido)s por %(monto)s%(destino)s.',
                       cliente=orden._za_nombre_de_pila(), pedido=orden.name, monto=dinero(orden.amount_total),
                       destino=self.env._(' · %s', destino) if destino else ''),
            orden._za_linea_de_la_entrega(),
            orden._za_linea_de_whatsapp(),
        ]
        caso = orden._za_caso_del_cliente()
        if caso:
            quien = caso.persona_id.name
            lineas.append(self.env._('🎯 Tiene un caso abierto en la Zona (lo lleva %s).', quien) if quien
                          else self.env._('🎯 Tiene un caso abierto en la Zona.'))
        lineas.append(self.env._('Ábrelo: %s', orden._za_enlace()))
        return '\n'.join(lineas)

    def _za_linea_del_recordatorio(self, ahora):
        """Una línea de la lista de entregas que no salen."""
        self.ensure_one()
        orden = self.sudo()
        horas = max((ahora - orden.date_order).total_seconds() / 3600, 0) if orden.date_order else 0
        hace = self.env._('hace %s días', int(horas // 24)) if horas >= 48 else self.env._('hace %s h', int(horas))
        partes = [orden.name, orden._za_nombre_de_pila(), dinero(orden.amount_total)]
        destino = orden._dcasa_destino_corto()
        if destino:
            partes.append(destino)
        if orden._za_es_retiro():
            partes.append(self.env._('retiro en tienda'))
        elif orden._za_con_flete():
            partes.append(self.env._('con flete a la transportista'))
        if not orden._za_ya_escribio_para_coordinar():
            partes.append(self.env._('no ha escrito'))
        return self.env._('• %(datos)s · compró %(hace)s\n  %(enlace)s', datos=' · '.join(partes), hace=hace,
                          enlace=orden._za_enlace())

    # ------------------------------------------------------------------
    # La corrida
    # ------------------------------------------------------------------

    @api.model
    def _cron_avisos_web_za(self):
        """Cada 10 minutos, solo en el horario laboral de Juan. Nunca falla. Devuelve ``(compras, recordatorios)``."""
        resultado = [0, 0]
        try:
            ahora = fields.Datetime.now()
            horario = self.env['dcasa.juan.ajustes'].obtener().horario()
            if not H.dentro_de_horario(ahora, horario):
                return tuple(resultado)
        except Exception:   # noqa: BLE001
            _logger.warning('Zona de Ataque: no se pudo leer el horario para los avisos de la web.', exc_info=True)
            return tuple(resultado)
        for indice, paso in enumerate((self._za_avisar_compras_web, self._za_recordar_entregas_web)):
            try:
                with self.env.cr.savepoint():
                    resultado[indice] = paso(ahora)
            except Exception:   # noqa: BLE001 — un aviso es un extra
                _logger.warning('Zona de Ataque: falló un aviso de la tienda web.', exc_info=True)
        return tuple(resultado)

    @api.model
    def _za_avisos_desde(self, ahora):
        """Desde cuándo valen los avisos: la primera corrida (se guarda). Lo de antes no avisa: sería un aluvión."""
        Parametro = self.env['ir.config_parameter'].sudo()
        valor = Parametro.get_param(PARAMETRO_DESDE)
        if valor:
            try:
                return fields.Datetime.to_datetime(valor)
            except (ValueError, TypeError):
                pass
        Parametro.set_param(PARAMETRO_DESDE, fields.Datetime.to_string(ahora))
        return ahora

    @api.model
    def _za_mandar_a_la_zona(self, texto):
        """El texto a cada persona de la Zona con Telegram. Devuelve a cuántas les llegó. Nunca falla."""
        personas = self.env['dcasa.za.ajustes'].obtener()._za_personas_con_telegram()
        if not personas:
            return 0
        return self.env['dcasa.za.caso']._za_avisar_a(personas, texto)

    @api.model
    def _za_avisar_compras_web(self, ahora=None):
        """Avisa cada compra web pagada que todavía no se avisó (una vez por compra). Devuelve cuántas avisó."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        if not ajustes.aviso_compra_web or not ajustes._za_personas_con_telegram():
            # Apagado (o nadie con Telegram): el reloj se corre a ahora, así al encenderlo (o al vincular el primer
            # Telegram) no llega de golpe lo de los días de antes.
            self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_DESDE, fields.Datetime.to_string(ahora))
            return 0
        desde = max(self._za_avisos_desde(ahora), ahora - timedelta(days=DIAS_MAX_COMPRA))
        compras = self.sudo().search(
            self._za_dominio_web_pagada()
            & Domain([('dcasa_za_aviso_web_en', '=', False), ('date_order', '>=', desde)]),
            order='date_order, id', limit=MAX_COMPRAS_POR_CORRIDA)
        avisadas = 0
        for orden in compras:
            # Primero se marca: una sola vez por compra aunque Telegram falle.
            orden.write({'dcasa_za_aviso_web_en': ahora})
            if not orden._za_hay_que_entregar():
                continue
            try:
                with self.env.cr.savepoint():
                    if self._za_mandar_a_la_zona(orden._za_texto_compra_web()):
                        avisadas += 1
            except Exception:   # noqa: BLE001
                _logger.warning('Zona de Ataque: no se pudo avisar la compra web %s.', orden.id, exc_info=True)
        return avisadas

    @api.model
    def _za_recordar_entregas_web(self, ahora=None):
        """Un solo mensaje con las compras web pagadas que llevan más de las horas de los Ajustes sin salir (cada una, a
        lo sumo una vez por día de Panamá). Devuelve cuántas recordó."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        if not ajustes.aviso_entrega_atrasada or not ajustes._za_personas_con_telegram():
            return 0
        ahora = ahora or fields.Datetime.now()
        horas = ajustes.horas_entrega_atrasada
        hoy = pytz.utc.localize(ahora).astimezone(ZONA_PANAMA).replace(hour=0, minute=0, second=0, microsecond=0)
        inicio_de_hoy = hoy.astimezone(pytz.utc).replace(tzinfo=None)
        candidatas = self.sudo().search(
            self._za_dominio_web_pagada()
            & Domain([('date_order', '<=', ahora - timedelta(hours=horas)),
                      ('date_order', '>=', ahora - timedelta(days=DIAS_MAX_RECORDATORIO))])
            & (Domain('dcasa_za_recordatorio_entrega_en', '=', False)
               | Domain('dcasa_za_recordatorio_entrega_en', '<', inicio_de_hoy)),
            order='date_order, id', limit=MAX_REVISAR_ENTREGAS)
        atrasadas = candidatas.filtered(lambda o: o._za_hay_que_entregar() and not o._za_entrega_ya_salio())
        if not atrasadas:
            return 0
        atrasadas.write({'dcasa_za_recordatorio_entrega_en': ahora})
        if len(atrasadas) == 1:
            encabezado = self.env._('⏰ Una compra web pagada lleva más de %s h sin salir:', f'{horas:g}')
        else:
            encabezado = self.env._('⏰ %(n)s compras web pagadas llevan más de %(horas)s h sin salir:',
                                    n=len(atrasadas), horas=f'{horas:g}')
        lineas = [orden._za_linea_del_recordatorio(ahora) for orden in atrasadas[:MAX_EN_LA_LISTA]]
        if len(atrasadas) > MAX_EN_LA_LISTA:
            lineas.append(self.env._('… y %s más (Ventas › Pedidos).', len(atrasadas) - MAX_EN_LA_LISTA))
        texto = '\n'.join([
            encabezado, *lineas,
            self.env._('Qué hacer: coordina con el cliente y con Bodega, o deja anotado en el pedido por qué espera. '
                       'Te lo recuerdo una vez al día mientras no salga.')])
        try:
            with self.env.cr.savepoint():
                self._za_mandar_a_la_zona(texto)
        except Exception:   # noqa: BLE001
            _logger.warning('Zona de Ataque: no se pudo mandar el recordatorio de entregas web.', exc_info=True)
        return len(atrasadas)
