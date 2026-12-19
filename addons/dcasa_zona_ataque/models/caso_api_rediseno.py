"""Lo que el rediseño de la pantalla (pedido de Hillary, aprobado por el dueño el 2026-12-19) le pide al servidor.

* En cada fila de la cola, ``ultimo_del_cliente``: lo último que escribió el cliente (por el oficial o por el QR), en
  80 caracteres como mucho. Un archivo sale como «📎 nombre» y uno sensible (un comprobante, una cédula) solo como
  «📎 Archivo»: nunca se enseña su nombre ni su contenido. Vacío si el cliente no ha escrito.
* En ``encabezado`` de la cola, dos cifras para el encabezado: ``cierran_hoy`` (casos abiertos con la ventana de 24 h del
  oficial abierta que se cierra en menos de 6 horas) y ``cotizado_hoy`` (lo que la Zona cotizó hoy, día de Panamá, sin
  ITBMS, en cotizaciones ligadas a un caso y no canceladas).
"""
from datetime import timedelta

import pytz

from odoo import api, fields, models

ZONA_PANAMA = pytz.timezone('America/Panama')

MAX_ULTIMO = 80
HORAS_PARA_CERRAR_HOY = 6


def recortar(texto, largo=MAX_ULTIMO):
    texto = ' '.join((texto or '').split())
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + '…'


class ZaCasoRediseno(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_ultimo_del_cliente(self):
        """``{caso.id: texto}``: lo último que dijo cada cliente. Una búsqueda para todos los casos de ``self``."""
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
            resultado[caso.id] = self._za_texto_de_cliente(mensaje)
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
        limite = ahora - timedelta(hours=24 - HORAS_PARA_CERRAR_HOY)
        cierran = len(abiertos.sudo().filtered(
            lambda c: c.conversacion_oficial_id.ultimo_mensaje_cliente
            and c.conversacion_oficial_id.ultimo_mensaje_cliente <= limite))
        local = pytz.utc.localize(ahora).astimezone(ZONA_PANAMA)
        inicio = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(pytz.utc).replace(tzinfo=None)
        ordenes = self.env['sale.order'].sudo().search([
            ('dcasa_za_caso_id', '!=', False), ('create_date', '>=', inicio), ('state', '!=', 'cancel')])
        return cierran, round(sum(ordenes.mapped('amount_untaxed')), 2)

    @api.model
    def za_cola(self, *args, **kwargs):
        datos = super().za_cola(*args, **kwargs)
        ids = [fila['id'] for fila in datos.get('casos', [])]
        if ids:
            ultimos = self.browse(ids)._za_ultimo_del_cliente()
            for fila in datos['casos']:
                fila['ultimo_del_cliente'] = ultimos.get(fila['id'], '')
        cierran, cotizado = self._za_cifras_del_encabezado()
        datos['encabezado'] = {'cierran_hoy': cierran, 'cotizado_hoy': cotizado}
        return datos
