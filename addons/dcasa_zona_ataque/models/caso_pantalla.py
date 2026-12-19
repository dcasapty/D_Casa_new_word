"""Lo mínimo que la pantalla de trabajo de la Zona (``static/src/pantalla``) necesita del servidor y que la API del
núcleo no da: ``za_estado`` también dice (a) qué funciones ``za_*`` existen en este servidor y (b) a qué hora sugiere
programar un mensaje.

* ``funciones``: los nombres de los métodos públicos ``za_*`` que este servidor trae. La pantalla enciende un botón
  (Resultados, Cerrar venta, Nuevo cliente, Ráfaga, Lote de hoy, Tres versiones…) SOLO si el método que lo sirve está
  aquí: así una pieza que todavía no existe no rompe nada. No es un método nuevo (sigue siendo ``za_estado``, que ya
  exige el rol), solo unas llaves más en lo que devuelve.
* ``programar_sugerido``: la próxima apertura del horario laboral (ISO, UTC), para el «Programar» del mensaje (la
  persona escribe a cualquier hora, y el cliente lo lee cuando abre el negocio). ``horario_texto``: ese horario en
  palabras.

Y para «Cerrar venta» (segunda vuelta), lo que ``za_tarjeta`` ya devolvía ahora trae más llaves (solo se AGREGAN; nada
cambia de nombre):

* cada línea de ``cotizacion`` / ``apartado`` (y de ``ordenes``) lleva ``linea_id``, ``producto_id``, ``descuento_pct``,
  ``es_combo``, ``es_pieza`` (una pieza de un combo), ``grupo_id`` (el grupo del combo al que pertenece la pieza) y
  ``es_envio``: lo que hace falta para volver a mandar la lista COMPLETA a ``za_cotizar`` y para ``za_quitar_linea``;
* cada orden lleva ``de_la_zona`` (la armó la Zona: solo esas se editan), ``pago_confirmado`` (lo dice el dinero,
  nunca la pantalla), ``cerrada`` (ya volvió al panel de ventas) y sus ``facturas`` publicadas (con su ``estado_pago``);
* ``ordenes``: todas las ventas del cliente que la pantalla puede cobrar o cerrar (las que armó la Zona, la cotización
  abierta, el apartado y las ventas que el cliente pagó después de entrar a la Zona y todavía no volvieron al panel de
  ventas, para «Cerrar venta a mano»), de la más nueva a la más vieja.
"""
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.service.model import get_public_method

MAX_ORDENES = 10        # las ventas de un cliente que se ofrecen para cobrar o cerrar
MAX_LINEAS_DE_ORDEN = 30
MINUTOS_DE_MARGEN = 2   # la apertura sugerida tiene que quedar a más de un minuto (lo que pide el servidor)


def proxima_apertura(horario, ahora):
    """El próximo INICIO del horario laboral (UTC ingenuo) que queda a más de ``MINUTOS_DE_MARGEN`` minutos de
    ``ahora``. Con el negocio cerrado es la apertura de hoy o del próximo día de trabajo; con el negocio abierto, la de
    mañana (programar adentro del horario es poco útil: ya se puede enviar). ``None`` si no hay ningún día activo."""
    if not horario.dias:
        return None
    zona = H.cargar_zona(horario.zona)
    local = H.a_local(ahora, horario)
    minimo = local + timedelta(minutes=MINUTOS_DE_MARGEN)
    for desplazamiento in range(H.DIAS_MAX_BUSQUEDA + 1):
        candidato = datetime.combine(local.date() + timedelta(days=desplazamiento), horario.inicio, tzinfo=zona)
        if H.dia_js(candidato) in horario.dias and candidato >= minimo:
            return H.a_utc(candidato)
    return None


class ZaCasoPantalla(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    @api.model
    def _za_funciones_del_servidor(self):
        """Los métodos públicos ``za_*`` de este servidor (los que se pueden llamar por RPC), ordenados."""
        nombres = []
        for nombre in dir(type(self)):
            if not nombre.startswith('za_'):
                continue
            try:
                get_public_method(self, nombre)
            except (AccessError, AttributeError):   # privado o no es un método: no se ofrece
                continue
            nombres.append(nombre)
        return sorted(nombres)

    @api.private
    @api.model
    def _za_funciones_de_la_pantalla(self):
        """Las del servidor, menos el envío masivo («Lote») cuando está apagado (así la pantalla no muestra ni el botón
        ni el aviso «Lote por aprobar», decisión del dueño, 2026-12-18) y menos la ráfaga sin «Clientes por hora»."""
        nombres = self._za_funciones_del_servidor()
        if hasattr(self, '_za_envio_masivo_encendido') and not self._za_envio_masivo_encendido():
            nombres = [n for n in nombres if not n.startswith('za_lote_')]
        # Sin «Clientes por hora» la ráfaga está apagada: no se ofrece el botón (rediseño de Hillary, punto 11,
        # aprobado por el dueño el 2026-12-19). El servidor la sigue negando con su aviso si alguien la llama.
        if not self.env['dcasa.za.ajustes'].obtener().rafaga_por_hora:
            nombres = [n for n in nombres if not n.startswith('za_rafaga_')]
        return nombres

    @api.model
    def za_estado(self):
        """El botón rojo y, para la pantalla, qué funciones trae este servidor y a qué hora sugiere programar."""
        datos = super().za_estado()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        sugerido = proxima_apertura(horario, fields.Datetime.now())
        datos.update({
            'funciones': self._za_funciones_de_la_pantalla(),
            'programar_sugerido': H.a_iso(sugerido) if sugerido else None,
            'horario_texto': horario.texto(),
        })
        return datos

    # ------------------------------------------------------------------
    # «Cerrar venta»: lo que la ficha del caso tiene que decir de sus ventas
    # ------------------------------------------------------------------

    @api.model
    def _za_orden_como_dict(self, orden, lineas=False):
        """La orden como la dice el núcleo, más lo que la pantalla necesita para cobrarla y cerrarla (ver arriba)."""
        datos = super()._za_orden_como_dict(orden, lineas)
        if not datos:
            return datos
        orden = orden.sudo()
        facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        datos.update({
            'de_la_zona': bool(orden.dcasa_za_caso_id),
            'pago_confirmado': bool(self._za_pago_confirmado(orden)),
            'cerrada': bool(orden.dcasa_za_cerrada_en),
            'facturas': [{'id': f.id, 'numero': f.name or '', 'total': round(f.amount_total, 2),
                          'por_cobrar': round(f.amount_residual, 2), 'estado_pago': f.payment_state}
                         for f in facturas[:MAX_ORDENES]],
        })
        if lineas:
            # Solo en el detalle (no en cada fila de la cola): si retira o si falta decir cómo se entrega.
            entrega = self._za_entrega_como_dict(orden)
            datos.update({'retiro': self._za_es_retiro(orden), 'ferguson': bool(orden.carrier_id.dcasa_ferguson),
                          'como_se_entrega_falta': bool(entrega['mensaje']), 'entrega': entrega})
            visibles = [lin for lin in orden.order_line if not lin.display_type][:MAX_LINEAS_DE_ORDEN]
            for fila, linea in zip(datos['lineas'], visibles, strict=True):
                fila.update({
                    'linea_id': linea.id, 'producto_id': linea.product_id.id, 'descuento_pct': linea.discount or 0.0,
                    'es_combo': linea.product_type == 'combo', 'es_pieza': bool(linea.combo_item_id),
                    'grupo_id': linea.combo_item_id.combo_id.id or None, 'es_envio': bool(linea._dcasa_es_envio()),
                })
        return datos

    @api.model
    def za_tarjeta(self, caso_id):
        """Lo del núcleo y, además, ``ordenes``: las ventas del cliente que la pantalla puede cobrar o cerrar."""
        fila = super().za_tarjeta(caso_id)
        caso = self._za_caso_para(caso_id, abierto=False).sudo()
        ordenes = (caso.orden_ids | caso.cotizacion_id | caso.apartado_id | self._za_ventas_pagadas_sin_cerrar(caso))
        ordenes = ordenes.filtered(lambda orden: orden.state in ('draft', 'sent', 'sale', 'done')).sorted(
            'id', reverse=True)[:MAX_ORDENES]
        fila['ordenes'] = [self._za_orden_como_dict(orden, lineas=True) for orden in ordenes]
        return fila

    @api.model
    def _za_ventas_pagadas_sin_cerrar(self, caso):
        """Las ventas del cliente (o de su oportunidad) confirmadas DESPUÉS de que entró a la Zona, con el pago ya
        confirmado y que todavía no volvieron al panel de ventas: las que se cierran a mano si el pago no pasó por la
        Zona."""
        cliente = caso.partner_id.commercial_partner_id
        suyas = Domain('partner_id', 'child_of', cliente.ids)
        if caso.lead_id:
            suyas |= Domain('opportunity_id', '=', caso.lead_id.id)
        dominio = (Domain('state', 'in', ('sale', 'done')) & Domain('dcasa_za_cerrada_en', '=', False)
                   & Domain('date_order', '>=', caso.pasado_en) & suyas)
        ventas = self.env['sale.order'].sudo().search(dominio, order='id desc', limit=MAX_ORDENES * 3)
        return ventas.filtered(self._za_pago_confirmado)[:MAX_ORDENES]
