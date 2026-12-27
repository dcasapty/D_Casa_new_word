"""Corregir la MISMA cotización cuando el cliente cambia su pedido (decisión del dueño, 2026-12-25).

Antes, si el cliente cambiaba algo («mejor la de 2 plazas»), ``cotizar`` armaba OTRA cotización y la vieja seguía
abierta: el cliente quedaba con dos PDF y el equipo con dos borradores. Ahora ``cotizar`` mira primero las cotizaciones
abiertas que Juan le armó a ese cliente:

* **Idéntica:** nunca se duplica (antes, solo si tenía menos de dos horas). La reciente se manda tal cual; la de más
  de doce horas se rearma con los precios de hoy en la misma orden, pero solo si no sale más cara: subirle el precio
  a un cliente lo decide una persona. La que tocó una persona o ya se está cobrando se manda como está.
* **Distinta y el modelo dijo «corrige»:** se corrige la misma orden. Conserva su número y su enlace; se quitan y se
  ponen las líneas en UN solo guardado (nadie ve la cotización vacía a medias); el envío se queda y su promoción se
  revisa; queda una nota con los productos que llevaba antes.
* **Distinta y el modelo dijo «aparte»:** se arma otra y la anterior queda como está (en una mueblería es normal
  cotizar la sala y el comedor a la vez).
* **Distinta y el modelo no dijo nada:** no se arma nada. Se le devuelven las abiertas y la regla: decidir con lo que
  dijo el cliente o, si no está claro, preguntarle UNA vez. El asistente no adivina.

Lo que nunca se corrige sola (se trata como si no existiera, o se explica por qué si el modelo la nombró):

* la que tiene un pago en curso o empezando, un enlace de pago vigente, una factura, un apartado o un comprobante
  por validar (``_j_cobro_en_marcha``);
* la que tocó una persona: la marca «Lo cambió el equipo», una clave de descuento pendiente, o líneas que ya no son
  las que Juan dejó (``dcasa_juan_huella``);
* la bloqueada, la vencida y la que no armó Juan.

Antes de escribir se bloquea la fila de la orden y se vuelve a mirar el cobro con un cursor nuevo, que sí ve lo que
otro proceso confirmó mientras tanto.
"""
import hashlib
import json
import logging
import threading
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.addons.dcasa_brian.models.registro import BrianError

from . import publico as P
from .sale_origen import PAGOS_EN_CURSO, hoy_en_panama

_logger = logging.getLogger(__name__)

MAX_ABIERTAS = 5
TOPE_NUEVAS_POR_DIA = 5
A_VENDEDORA = 'Una vendedora se la prepara: llama a pasar_a_vendedora y dile al cliente lo que esa herramienta indique.'
PAGO_EMPEZANDO = timedelta(hours=2)        # una transacción en borrador de hace poco: el cliente está en la pasarela
PRECIO_RECIENTE = timedelta(hours=12)      # más vieja que esto: se rearma con los precios de hoy
MAX_PRODUCTOS_EN_LA_NOTA = 12

QUE_HACER_CON_LA_ABIERTA = (
    'Este cliente ya tiene una cotización tuya abierta (abajo). Decide con lo que ÉL dijo: si está CAMBIANDO ese '
    'pedido (otro modelo, otra medida, otra cantidad, quitar o sumar algo a lo mismo), vuelve a llamar a cotizar con '
    '«corrige» y el número de esa cotización: se corrige la misma. Si pidió algo ADEMÁS y quiere las dos, vuelve a '
    'llamar con «aparte»: true. Si no está claro, NO adivines: pregúntale una sola vez «¿Te cambio la cotización que '
    'te mandé o te hago otra aparte?» y espera su respuesta.')


def _dinero(valor):
    return P.precio_texto(valor, mas_itbms=False)


class _SaleMasCara(Exception):
    """Para deshacer el rearmado de una cotización idéntica que, a precios de hoy, saldría más cara."""


class SaleOrderCorregidaPorJuan(models.Model):
    _inherit = 'sale.order'

    dcasa_juan_huella = fields.Char(
        'Huella de lo que armó Juan', copy=False, readonly=True,
        help='Las líneas de producto tal como las dejó Juan. Si ya no coinciden, una persona la cambió y Juan no la '
             'corrige sola.')
    dcasa_juan_corregida_en = fields.Datetime(
        'Corregida por Juan', copy=False, readonly=True,
        help='La última vez que Juan corrigió esta misma cotización porque el cliente cambió su pedido.')


class BrianHerramientasJuanCorregir(models.AbstractModel):
    _inherit = 'brian.herramientas'

    # ------------------------------------------------------------------
    # Qué cotizaciones abiertas hay y cuáles se pueden corregir
    # ------------------------------------------------------------------

    @api.model
    def _j_lineas_de_producto(self, orden):
        """Las líneas de producto (sin secciones, sin el envío ni su promoción)."""
        return orden.order_line.filtered(lambda linea: not linea.display_type and not linea._dcasa_es_envio())

    @api.model
    def _j_huella(self, orden):
        filas = sorted((linea.product_id.id, float(linea.product_uom_qty), round(linea.price_unit, 2),
                        round(linea.discount or 0.0, 2), sorted(linea.tax_ids.ids))
                       for linea in self._j_lineas_de_producto(orden))
        return hashlib.sha256(json.dumps(filas).encode()).hexdigest()[:32]

    @api.model
    def _j_sellar(self, orden):
        """Deja anotado cómo quedó la cotización al salir de las manos de Juan."""
        orden.flush_recordset()
        orden.sudo().write({'dcasa_juan_huella': self._j_huella(orden)})

    @api.model
    def _j_abiertas_de_juan(self, conv):
        """Las cotizaciones abiertas y vigentes que Juan le armó a este cliente, la más nueva primero."""
        return self.env['sale.order'].sudo().search([
            ('partner_id', '=', conv.partner_id.id), ('state', 'in', ('draft', 'sent')), ('locked', '=', False),
            ('create_uid', '=', self.env.uid),
            '|', ('validity_date', '=', False), ('validity_date', '>=', hoy_en_panama())],
            order='id desc', limit=MAX_ABIERTAS)

    @api.model
    def _j_cobro_en_marcha(self, orden):
        """Por qué esta cotización ya se está cobrando (una palabra) o vacío. Es la misma lista que usa la Zona al
        rehacer una cotización (``_za_cobro_encima``), leída sin depender de ese módulo."""
        ahora = fields.Datetime.now()
        if orden.transaction_ids.filtered(lambda t: t.state in PAGOS_EN_CURSO or (
                t.state == 'draft' and t.create_date and t.create_date >= ahora - PAGO_EMPEZANDO)):
            return 'pago'
        # Con un enlace de pago vigente (dcasa_zona_ataque) el cliente puede tener abierta la página con el monto de
        # antes: cambiarle la cotización por debajo dejaría entrar un pago que no cuadra con el total.
        if 'dcasa_enlace_vence' in orden._fields and orden.dcasa_enlace_vence and orden.dcasa_enlace_vence > ahora:
            return 'enlace'
        if orden.order_line.invoice_lines.move_id.filtered(lambda m: m.state != 'cancel'):
            return 'factura'
        if 'dcasa_apartado_vence' in orden._fields and orden.dcasa_apartado_vence:
            return 'apartado'
        if hasattr(orden, '_dcasa_comprobantes_por_validar') and orden._dcasa_comprobantes_por_validar():
            return 'comprobante'
        return ''

    @api.model
    def _j_tocada_por_una_persona(self, orden):
        """¿Alguien del equipo ya metió mano? Lo dice la marca del sistema («Lo cambió el equipo», ``dcasa_base``), una
        clave de descuento pedida a Gerencia que sigue pendiente, o que las líneas ya no son las que dejó Juan (la
        huella). Las cotizaciones de antes de este cambio no tienen huella: ahí cuenta una línea que no creó Juan o que
        lleva descuento."""
        if orden.dcasa_tocada_por_id:
            return True
        if self.env['dcasa.descuento.autorizacion'].sudo().search_count(
                [('order_id', '=', orden.id), ('estado', '=', 'pendiente')], limit=1):
            return True
        if orden.dcasa_juan_huella:
            return orden.dcasa_juan_huella != self._j_huella(orden)
        juan = self.env.uid
        return any(linea.create_uid.id != juan or (linea.discount or 0.0) > 0
                   for linea in self._j_lineas_de_producto(orden))

    @api.model
    def _j_por_que_no_se_corrige(self, orden):
        """``''`` si Juan puede corregir esta cotización; si no, el motivo: ``cobro`` o ``persona``."""
        if orden.state not in ('draft', 'sent') or orden.locked or self._j_cobro_en_marcha(orden):
            return 'cobro'
        if self._j_tocada_por_una_persona(orden):
            return 'persona'
        return ''

    @api.model
    def _j_pares_de(self, orden):
        # Sumadas por producto: el sistema puede partir «2 camas» en dos líneas (combos) y sigue siendo el mismo pedido.
        cantidades = {}
        for linea in self._j_lineas_de_producto(orden):
            cantidades[linea.product_id.id] = cantidades.get(linea.product_id.id, 0.0) + float(linea.product_uom_qty)
        return sorted(cantidades.items())

    @api.model
    def _j_resumen_de_productos(self, orden):
        """«2 × Sofá Roma; 1 × Cama Lía» con los nombres que ve el cliente."""
        partes = []
        for linea in self._j_lineas_de_producto(orden)[:MAX_PRODUCTOS_EN_LA_NOTA]:
            nombre = nombre_para_cliente(
                linea.product_id.with_context(display_default_code=False).display_name or linea.name)
            partes.append(f'{linea.product_uom_qty:g} × {nombre}')
        return '; '.join(partes) or self.env._('sin productos')

    @api.model
    def _j_abiertas_para_el_modelo(self, ordenes):
        return [{'numero': orden.name, 'total_texto': _dinero(orden.amount_total),
                 'productos': self._j_resumen_de_productos(orden)} for orden in ordenes]

    # ------------------------------------------------------------------
    # Corregir la misma orden
    # ------------------------------------------------------------------

    @api.model
    def _j_bloquear(self, orden):
        """Bloquea la fila de la orden y devuelve por qué ya no se corrige, mirado con un cursor nuevo: esta
        transacción trabaja sobre la foto de cuando empezó y no vería un pago, una factura o un comprobante que otro
        proceso confirmó mientras tanto. No lo cierra todo (un pago que se confirma un instante después), pero sí lo
        que ya entró."""
        orden.flush_recordset()
        self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [orden.id])
        orden.invalidate_recordset()
        orden.order_line.invalidate_recordset()
        motivo = self._j_por_que_no_se_corrige(orden)
        if motivo or getattr(threading.current_thread(), 'testing', False):
            return motivo       # en las pruebas todo vive en una sola transacción: un cursor nuevo no vería nada
        try:
            with self.env.registry.cursor() as cr:
                otra = self.with_env(api.Environment(cr, self.env.uid, dict(self.env.context)))
                fresca = otra.env['sale.order'].sudo().browse(orden.id).exists()
                return otra._j_por_que_no_se_corrige(fresca) if fresca else ''
        except Exception:   # noqa: BLE001 — mirar de nuevo es una protección más: si falla, vale lo ya comprobado
            _logger.exception('Juan: no se pudo volver a mirar el cobro de la cotización %s', orden.name)
            return ''

    @api.model
    def _j_rearmar(self, orden, pares):
        """Quita las líneas de producto y pone las nuevas en UN solo guardado. El envío se queda. Su promoción queda
        como la de una cotización de hoy: se quita si la compra ya no llega y vuelve si ahora alcanza. La vigencia se
        renueva sin acortar nunca una fecha que alguien del equipo haya alargado."""
        viejas = self._j_lineas_de_producto(orden)
        # Todas con la secuencia de las de antes: van juntas y antes del envío (que queda una más abajo).
        base = min(viejas.mapped('sequence') or [10])
        valida = orden.validity_date
        orden.sudo().with_context(mail_create_nosubscribe=True).write({'order_line': (
            [(2, linea.id) for linea in viejas]
            + [(0, 0, {'product_id': variante.id, 'product_uom_qty': cantidad, 'sequence': base})
               for variante, cantidad in pares])})
        orden._dcasa_promocion_sincronizar()
        orden._dcasa_promocion_volver_a_ofrecer()
        orden._dcasa_poner_vencimiento()
        if valida and orden.validity_date and orden.validity_date < valida:
            orden.sudo().write({'validity_date': valida})
        orden.flush_recordset()
        orden.invalidate_recordset()

    @api.model
    def _j_corregir_cotizacion(self, conv, orden, pares, por_precio=False):
        """Corrige ``orden`` con ``pares``. Devuelve ``True`` si cambió algo que el cliente ve (productos o total).
        ``por_precio``: las líneas son las mismas y solo se ponen al día los precios (cotización de otro día)."""
        antes, total_antes = self._j_resumen_de_productos(orden), orden.amount_total
        if por_precio:
            # La misma regla que la Zona al rehacer: subirle el precio a un cliente lo decide una persona. Si a
            # precios de hoy sale más cara, se deja como estaba (su PDF sigue diciendo hasta cuándo vale).
            try:
                with self.env.cr.savepoint():
                    self._j_rearmar(orden, pares)
                    if orden.currency_id.compare_amounts(orden.amount_total, total_antes) > 0:
                        raise _SaleMasCara
            except _SaleMasCara:
                self.env.invalidate_all()
                return False
        else:
            self._j_rearmar(orden, pares)
        cambio = not por_precio or orden.currency_id.compare_amounts(total_antes, orden.amount_total) != 0
        if cambio:
            if por_precio:
                texto = self.env._('Juan puso esta cotización a los precios de hoy antes de volver a mandarla (el '
                                   'cliente pidió lo mismo).')
            else:
                texto = self.env._('Juan corrigió esta misma cotización porque el cliente cambió su pedido en el chat '
                                   '(conserva su número y su enlace).')
            orden.sudo().message_post(
                body=Markup('<p>%s</p><p>%s %s (%s %s)</p><p>%s %s (%s %s)</p>') % (
                    escape(texto),
                    escape(self.env._('Antes llevaba:')), escape(antes),
                    escape(self.env._('total')), escape(_dinero(total_antes)),
                    escape(self.env._('Ahora lleva:')), escape(self._j_resumen_de_productos(orden)),
                    escape(self.env._('total')), escape(_dinero(orden.amount_total))),
                subtype_xmlid='mail.mt_note')
            orden.sudo().write({'dcasa_juan_corregida_en': fields.Datetime.now()})
        return cambio

    # ------------------------------------------------------------------
    # Qué hacer con lo que pidió el modelo
    # ------------------------------------------------------------------

    @api.model
    def _j_decidir_cotizacion(self, conv, pares, corrige, aparte):
        """``(orden, accion, rechazo)``. ``accion``: ``reutilizar`` (la idéntica), ``corregir``, ``precio`` (la idéntica
        de otro día: mismas líneas a precios de hoy), ``crear`` u ``None`` cuando hay ``rechazo`` (un «no» con lo que
        el modelo debe hacer)."""
        Orden = self.env['sale.order'].sudo()
        abiertas = self._j_abiertas_de_juan(conv)
        motivos = {orden.id: self._j_por_que_no_se_corrige(orden) for orden in abiertas}
        corregibles = abiertas.filtered(lambda o: not motivos[o.id])
        quiero = sorted((variante.id, float(cantidad)) for variante, cantidad in pares)
        # La idéntica nunca se duplica. Si la tocó una persona o ya se está cobrando, se manda tal cual (sus precios
        # son los que dejó el equipo); si es solo de Juan y no es reciente, se pone a los precios de hoy.
        igual = abiertas.filtered(lambda o: self._j_pares_de(o) == quiero)[:1]
        if igual:
            ultima = max(filter(None, [igual.create_date, igual.dcasa_juan_corregida_en]))
            reciente = ultima >= fields.Datetime.now() - PRECIO_RECIENTE
            return igual, 'reutilizar' if motivos[igual.id] or reciente else 'precio', None
        if corrige:
            numero = ' '.join(str(corrige).split()).upper()[:40]
            nombrada = abiertas.filtered(lambda o: (o.name or '').upper() == numero)[:1]
            if not nombrada:
                return Orden, None, self._j_no_es_esa(numero, corregibles)
            if motivos[nombrada.id] == 'cobro':
                return Orden, None, self._j_no(
                    'se_esta_pagando',
                    f'La cotización {nombrada.name} ya se está pagando, tiene un enlace de pago activo o ya se '
                    'cobró: no se toca. Si el cliente quiere esto además, vuelve a llamar a cotizar con «aparte»: '
                    'true; si quiere cambiar lo que ya pagó, llama a pasar_a_vendedora.')
            if motivos[nombrada.id] == 'persona':
                return Orden, None, self._j_no(
                    'la_ajusto_una_vendedora',
                    f'A la cotización {nombrada.name} la ajustó una persona del equipo (un precio, un descuento o un '
                    'producto): no la cambies tú. Llama a pasar_a_vendedora con lo que el cliente quiere cambiar.')
            return nombrada, 'corregir', None
        if aparte or not corregibles:
            return Orden, 'crear', None
        return Orden, None, self._j_no('hay_abierta', QUE_HACER_CON_LA_ABIERTA,
                                       abiertas=self._j_abiertas_para_el_modelo(corregibles))

    @api.model
    def _j_orden_para_cotizar(self, conv, pares, corrige, aparte):
        """``(orden, reutilizada, corregida, rechazo)``: la cotización que se le manda al cliente (la idéntica, la
        corregida o una nueva), ya sellada; o el «no» que recibe el modelo."""
        if aparte is not None and not isinstance(aparte, bool):
            raise BrianError('«aparte» es true o false.')
        if corrige is not None and not isinstance(corrige, str):
            raise BrianError('«corrige» es el número de la cotización, p. ej. «S01234».')
        corrige = (corrige or '').strip()
        if corrige and aparte:
            raise BrianError('Va «corrige» (cambia la que ya tiene) o «aparte» (quiere otra), no las dos.')
        orden, accion, rechazo = self._j_decidir_cotizacion(conv, pares, corrige, bool(aparte))
        if rechazo:
            return None, False, False, rechazo
        corregida = False
        if accion in ('corregir', 'precio'):
            # Con la fila bloqueada se vuelve a mirar: un pago o un cambio del equipo que entró mientras tanto manda.
            if self._j_bloquear(orden):
                if accion == 'corregir':
                    return None, False, False, self._j_no(
                        'se_esta_pagando', f'La cotización {orden.name} acaba de cambiar (un pago o un ajuste del '
                                           'equipo): no la toco. ' + A_VENDEDORA)
                accion = 'reutilizar'
            else:
                corregida = self._j_corregir_cotizacion(conv, orden, pares, por_precio=accion == 'precio')
        elif accion == 'crear':
            if self._j_cotizaciones_nuevas_hoy(conv) >= TOPE_NUEVAS_POR_DIA:
                return None, False, False, self._j_no(
                    'tope_diario', 'Ya armé varias cotizaciones para este cliente hoy. ' + A_VENDEDORA)
            orden = self._j_crear_cotizacion(conv, pares)
        if accion != 'reutilizar':
            self._j_sellar(orden)      # así quedó al salir de Juan: lo que una persona cambie después se nota
        return orden, accion in ('reutilizar', 'precio'), corregida, None

    @api.model
    def _j_no(self, motivo, mensaje, **extra):
        return {'creada': False, 'motivo': motivo, 'mensaje': mensaje, **extra}

    @api.model
    def _j_no_es_esa(self, numero, corregibles):
        if not corregibles:
            return self._j_no(
                'no_hay_que_corregir',
                f'No encuentro una cotización abierta tuya con el número «{numero}» para este cliente. Si quiere esto, '
                'vuelve a llamar a cotizar con «aparte»: true.')
        return self._j_no(
            'no_es_esa',
            f'No encuentro una cotización abierta tuya con el número «{numero}». Las que sí puedes corregir están '
            'abajo: usa el número exacto en «corrige», o «aparte»: true si quiere otra.',
            abiertas=self._j_abiertas_para_el_modelo(corregibles))
