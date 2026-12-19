"""Lo que el rediseño de la pantalla (pedido de Hillary, aprobado por el dueño el 2026-12-19) le pide al servidor.

* En cada fila de la cola, ``ultimo_del_cliente``: lo último que escribió el cliente (por el oficial o por el QR), en
  80 caracteres como mucho. Un archivo sale como «📎 nombre» y uno sensible (un comprobante, una cédula) solo como
  «📎 Archivo»: nunca se enseña su nombre ni su contenido. Vacío si el cliente no ha escrito. Y
  ``ultimo_del_cliente_en`` (ISO en UTC): CUÁNDO lo escribió, para el «contestó hace…» de la tarjeta. Solo cuenta lo
  que escribió el cliente, nunca lo que mandamos nosotros ni la hora en que el caso entró a la Zona (auditoría del 19
  dic, E17).
* En ``encabezado`` de la cola, las cifras de arriba: ``esperan`` (la pone ``za_cola``), ``cierran_hoy`` (casos
  abiertos con la ventana de 24 h del oficial abierta que se cierra antes de que termine el día de Panamá) y
  ``cotizado_hoy`` (lo que la Zona cotizó hoy, día de Panamá, sin ITBMS: solo cotizaciones ARMADAS por la Zona,
  ``dcasa_za_armada``, ligadas a un caso y no canceladas; las de una vendedora o de Juan no cuentan, E5).
"""
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H

ZONA_PANAMA = pytz.timezone('America/Panama')

MAX_ULTIMO = 80


def recortar(texto, largo=MAX_ULTIMO):
    texto = ' '.join((texto or '').split())
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + '…'


class ZaCasoRediseno(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_ultimo_del_cliente(self):
        """``{caso.id: (texto, momento)}``: lo último que dijo cada cliente y cuándo. Una búsqueda para todos los casos
        de ``self``."""
        casos = self.sudo()
        chats = casos.conversacion_oficial_id | casos.conversacion_id
        if not chats:
            return {}
        Mensaje = self.env['dcasa.mensaje'].sudo()
        ultimos = dict(Mensaje._read_group(
            [('conversacion_id', 'in', chats.ids), ('direccion', '=', 'entrante'), ('tipo', '=', 'mensaje')],
            ['conversacion_id'], ['id:max']))
        mensajes = {m.conversacion_id.id: m for m in Mensaje.browse(list(ultimos.values()))}
        resultado = {}
        for caso in casos:
            candidatos = [mensajes[c.id] for c in (caso.conversacion_oficial_id, caso.conversacion_id)
                          if c and c.id in mensajes]
            if not candidatos:
                continue
            mensaje = max(candidatos, key=lambda m: (m.ts or fields.Datetime.now(), m.id))
            resultado[caso.id] = (self._za_texto_de_cliente(mensaje), mensaje.ts)
        return resultado

    @api.model
    def _za_texto_de_cliente(self, mensaje):
        if mensaje.texto and mensaje.texto.strip():
            return recortar(mensaje.texto)
        if mensaje.adjunto_ids or mensaje.adjuntos_fallidos:
            if mensaje.tiene_sensible or not mensaje.adjunto_ids:
                return '📎 ' + self.env._('Archivo')
            return recortar('📎 ' + (mensaje.adjunto_ids[0].name or self.env._('Archivo')))
        return ''

    @api.model
    def _za_cifras_del_encabezado(self):
        """``(cierran_hoy, cotizado_hoy)`` de los casos que el usuario ve."""
        ahora = fields.Datetime.now()
        abiertos = self.search([('abierto', '=', True), ('ventana_estado', '=', 'abierta')])
        local = pytz.utc.localize(ahora).astimezone(ZONA_PANAMA)
        inicio = local.replace(hour=0, minute=0, second=0, microsecond=0)
        # La ventana cierra 24 h después de lo último que escribió el cliente: «cierra hoy» si eso cae antes de la
        # medianoche de Panamá (lo que dice la cifra: «ventanas cierran hoy»).
        fin = (inicio + timedelta(days=1)).astimezone(pytz.utc).replace(tzinfo=None)
        cierran = len(abiertos.sudo().filtered(
            lambda c: c.conversacion_oficial_id.ultimo_mensaje_cliente
            and c.conversacion_oficial_id.ultimo_mensaje_cliente + timedelta(hours=24) <= fin))
        ordenes = self.env['sale.order'].sudo().search([
            ('dcasa_za_caso_id', '!=', False), ('dcasa_za_armada', '=', True),
            ('create_date', '>=', inicio.astimezone(pytz.utc).replace(tzinfo=None)), ('state', '!=', 'cancel')])
        return cierran, round(sum(ordenes.mapped('amount_untaxed')), 2)

    @api.model
    def za_cola(self, *args, **kwargs):
        datos = super().za_cola(*args, **kwargs)
        ids = [fila['id'] for fila in datos.get('casos', [])]
        if ids:
            casos = self.browse(ids)
            ultimos = casos._za_ultimo_del_cliente()
            # Sin el mensaje guardado (casos viejos), la hora que cada chat anota de lo último del cliente.
            respaldo = {caso.id: max((m for m in (caso.sudo().conversacion_id.ultimo_mensaje_cliente,
                                                  caso.sudo().conversacion_oficial_id.ultimo_mensaje_cliente) if m),
                                     default=None) for caso in casos}
            for fila in datos['casos']:
                texto, momento = ultimos.get(fila['id'], ('', None))
                momento = momento or respaldo.get(fila['id'])
                fila['ultimo_del_cliente'] = texto
                fila['ultimo_del_cliente_en'] = H.a_iso(momento) if momento else None
        cierran, cotizado = self._za_cifras_del_encabezado()
        datos.setdefault('encabezado', {}).update({'cierran_hoy': cierran, 'cotizado_hoy': cotizado})
        return datos
