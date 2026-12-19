"""El recordatorio por Telegram de una compra web pagada que no sale (decisión del dueño, 2026-12-19: «me parece bien»).

Una compra de la tienda web, confirmada y con pago recibido (la definición única de ``website_dcasa``), que tiene algo
que entregar o retirar y que, pasadas las horas de los Ajustes (48 de fábrica: el sitio promete «máximo 1 o 2 días»),
todavía no sale. «Salió» es: una salida de bodega hecha, todas canceladas, o (con ``dcasa_choferes``) una entrega que un
chofer ya tomó o cerró.

Para que no sea ruido: un solo mensaje por corrida con la lista, cada compra a lo sumo una vez por día de Panamá
(``dcasa_za_recordatorio_entrega_en``) y durante ``DIAS_MAX_RECORDATORIO`` días; solo en el horario laboral de Juan. Le
llega a la gente de la Zona por el mismo camino que los avisos al instante (``_za_mandar_a_la_zona``). Privacidad: el
número del pedido, el nombre de pila, el monto y la ciudad; nunca el teléfono, el correo ni la dirección. Nunca le
escribe a un cliente y nunca hace fallar el cron.

Viene de la rama ``mida/telegram-zona`` (2026-12-15), traído solo en esta parte: el aviso de cada compra web ya lo da
``avisos_al_instante.py``.
"""
import logging
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from .avisos_al_instante import SOLO_EL_SISTEMA, dinero
from .mcp_za import nombre_sin_celular

_logger = logging.getLogger(__name__)

ZONA_PANAMA = pytz.timezone('America/Panama')
HORAS_ENTREGA_DE_FABRICA = 48.0
MAX_HORAS_ENTREGA = 24.0 * 30
DIAS_MAX_RECORDATORIO = 30
MAX_REVISAR_ENTREGAS = 300
MAX_EN_LA_LISTA = 8
# Una entrega con chofer en estos estados ya salió de la tienda (``dcasa_choferes``; se lee solo si está instalado).
ENTREGA_CHOFER_SALIO = ('tomada', 'entregada', 'no_estuvo', 'devuelta')


class ZaAjustesEntregaAtrasada(models.Model):
    _inherit = 'dcasa.za.ajustes'

    aviso_entrega_atrasada = fields.Boolean(
        'Recordar compras web pagadas que no salen', default=True, tracking=True,
        help='Una compra de la tienda web ya pagada cuya entrega (o retiro) no sale después de las horas de abajo le '
             'llega por Telegram a la gente de la Zona, en una lista, a lo sumo una vez al día por compra y durante '
             '30 días. Encendido de fábrica.')
    horas_entrega_atrasada = fields.Float(
        'Horas para recordar una compra web que no sale', default=HORAS_ENTREGA_DE_FABRICA, tracking=True,
        help='Desde que se confirmó la compra web. 48 de fábrica (el sitio promete «máximo 1 o 2 días» a domicilio).')

    @api.constrains('horas_entrega_atrasada')
    def _check_horas_entrega_atrasada(self):
        for ajustes in self:
            if not 1 <= ajustes.horas_entrega_atrasada <= MAX_HORAS_ENTREGA:
                raise ValidationError(self.env._(
                    'Las horas para recordar una compra web que no sale van de 1 a %s. Para no recordar, apaga la '
                    'casilla.', int(MAX_HORAS_ENTREGA)))


class SaleOrderEntregaAtrasada(models.Model):
    _inherit = 'sale.order'

    dcasa_za_recordatorio_entrega_en = fields.Datetime(
        'Último recordatorio de entrega a la Zona', readonly=True, copy=False, groups=SOLO_EL_SISTEMA,
        help='El último recordatorio por Telegram de que esta compra web pagada todavía no sale (a lo sumo uno por '
             'día).')

    def _za_hay_que_entregar(self):
        """¿Tiene algo que entregar o retirar? (una compra solo de servicios no se coordina)."""
        self.ensure_one()
        try:
            return bool(self.sudo()._has_deliverable_products())
        except Exception:   # noqa: BLE001 — sin saberlo, se recuerda igual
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

    def _za_linea_del_recordatorio(self, ahora):
        """Una línea de la lista: pedido · nombre de pila · monto · ciudad · cómo se entrega · hace cuánto."""
        self.ensure_one()
        orden = self.sudo()
        horas = max((ahora - orden.date_order).total_seconds() / 3600, 0) if orden.date_order else 0
        hace = self.env._('hace %s días', int(horas // 24)) if horas >= 48 else self.env._('hace %s h', int(horas))
        nombre = nombre_sin_celular(orden.partner_id.name or orden.partner_id.display_name or '')
        partes = [orden.name, nombre.split()[0] if nombre.split() else nombre, dinero(orden.amount_total)]
        destino = orden._dcasa_destino_corto()
        if destino:
            partes.append(destino)
        carrier = orden.carrier_id
        if carrier and not carrier._dcasa_es_domicilio():
            partes.append(self.env._('retiro en tienda'))
        elif orden._za_es_ferguson():
            partes.append(self.env._('con flete a la transportista'))
        return self.env._('• %(datos)s · compró %(hace)s', datos=' · '.join(partes), hace=hace)

    @api.model
    def _cron_entregas_web_atrasadas_za(self):
        """Cada hora, solo en el horario laboral de Juan. Nunca falla. Devuelve cuántas recordó."""
        try:
            with self.env.cr.savepoint():
                ahora = fields.Datetime.now()
                horario = self.env['dcasa.juan.ajustes'].obtener().horario()
                if not H.dentro_de_horario(ahora, horario):
                    return 0
                return self._za_recordar_entregas_web(ahora)
        except Exception:   # noqa: BLE001 — el recordatorio es un extra
            _logger.warning('Zona de Ataque: no se pudo revisar las compras web que no salen.', exc_info=True)
            return 0

    @api.model
    def _za_recordar_entregas_web(self, ahora=None):
        """Un solo mensaje con las compras web pagadas que llevan más de las horas de los Ajustes sin salir (cada una, a
        lo sumo una vez por día de Panamá). Devuelve cuántas recordó."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        if not ajustes.aviso_entrega_atrasada:
            return 0
        ahora = ahora or fields.Datetime.now()
        horas = ajustes.horas_entrega_atrasada or HORAS_ENTREGA_DE_FABRICA
        hoy = pytz.utc.localize(ahora).astimezone(ZONA_PANAMA).replace(hour=0, minute=0, second=0, microsecond=0)
        inicio_de_hoy = hoy.astimezone(pytz.utc).replace(tzinfo=None)
        candidatas = self.sudo().search(
            Domain([('website_id', '!=', False), ('state', '=', 'sale'), ('amount_total', '>', 0),
                    ('date_order', '<=', ahora - timedelta(hours=horas)),
                    ('date_order', '>=', ahora - timedelta(days=DIAS_MAX_RECORDATORIO))])
            & self._dcasa_dominio_con_pago()
            & (Domain('dcasa_za_recordatorio_entrega_en', '=', False)
               | Domain('dcasa_za_recordatorio_entrega_en', '<', inicio_de_hoy)),
            order='date_order, id', limit=MAX_REVISAR_ENTREGAS)
        atrasadas = candidatas.filtered(lambda o: o._za_hay_que_entregar() and not o._za_entrega_ya_salio())
        if not atrasadas:
            return 0
        # Primero se marca: una sola vez por día aunque Telegram falle.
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
            _logger.warning('Zona de Ataque: no se pudo mandar el recordatorio de compras web.', exc_info=True)
        return len(atrasadas)
