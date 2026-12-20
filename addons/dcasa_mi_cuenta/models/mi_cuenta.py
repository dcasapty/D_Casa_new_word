"""Lecturas de «Mi cuenta» (/mi-cuenta): lo que ve el cliente, en diccionarios listos para la plantilla.

Reglas de esta pantalla (no negociables):

* Solo lee. No escribe nada ni toca asientos, impuestos, cuentas ni pagos: los abonos se siguen registrando con
  «Pagar» en la factura, como siempre.
* Las cifras de pago (pagado, saldo, cada abono, desde cuándo y hasta cuándo) salen SOLO de
  ``account.move._dcasa_estado_abono()`` (dcasa_invoice): una sola fuente de cifras para el papel y para la pantalla.
  Si una compra no tiene factura publicada, no se inventa un saldo.
* Todo se busca con ``sudo()`` y SIEMPRE filtrando por la ficha comercial del cliente (``child_of``): quien llama ya
  comprobó la sesión. Un id de otra persona se trata igual que uno que no existe.
* La fecha prometida de Odoo (``scheduled_date``) nunca se enseña como promesa: solo lo que ya pasó.
* La entrega a domicilio con chofer (``dcasa_choferes``, módulo opcional) se lee solo de las entregas de ESTOS pedidos,
  que ya vienen filtrados por la ficha del cliente: no hay ninguna ruta que reciba el id de una entrega. Del chofer solo
  se lee el estado, el intento y cuándo se cerró; nunca su nombre, su teléfono, su foto ni las notas del libro.
* Métodos privados (``_mc_…``): nada de esto se puede llamar por RPC.
"""
import logging
from datetime import date, datetime, time
from urllib.parse import quote

import pytz

from odoo import models
from odoo.addons.dcasa_base import whatsapp
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.addons.dcasa_invoice.models import lineas as L
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.addons.dcasa_socios.models.dcasa_canje import ESTADOS_CANJE
from odoo.addons.website_dcasa.models.resena import LARGO_MAXIMO as LARGO_OPINION

from ..motor import envio as motor_envio

_logger = logging.getLogger(__name__)

# La entrega del chofer (dcasa_choferes): módulo OPCIONAL. Solo se lee, y solo si está instalado.
MODELO_ENTREGAS = 'dcasa.chofer.entrega'
# «Listo en bodega» (``dcasa_choferes/motor/trazabilidad.py``): los pasos en que la salida ya se validó pero el pedido a
# domicilio todavía no sale con un chofer. Mi cuenta los cuenta como «Lista en bodega» (no como «Entregado»).
TRAZA_LISTA = ('listo_bodega', 'mandado', 'reprogramada')

TZ = pytz.timezone('America/Panama')
MESES = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')
MESES_LARGOS = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
                'noviembre', 'diciembre')

# Lo que el cliente ve de sus pedidos. Nunca 'draft': los carritos de la web y los borradores son del equipo.
ESTADOS_VISIBLES = ('sent', 'sale', 'cancel')
LIMITE = 200

# Misiones (puntos.json, sección «misiones»): cómo se llaman y qué le falta al perfil, en palabras del cliente.
TITULO_MISION = {
    'registro': 'Regístrate en el programa',
    'perfil': 'Completa tus datos',
    'resena': 'Deja una reseña',
}
FALTA_PERFIL = {
    'correo': 'escribir tu correo',
    'verificar': 'verificar tu correo',
    'cumple': 'poner tu cumpleaños',
}

GRUPOS = (
    ('por_pagar', 'Por pagar'),
    ('por_entregar', 'Por entregar o retirar'),
    ('ya', 'Ya las tienes'),
    ('canceladas', 'Canceladas'),
)
CANCELADAS_A_LA_VISTA = 5

TEXTO_SIN_FACTURA = 'Tu factura y tus pagos aparecen aquí cuando se emita.'
TEXTO_COMO = 'Retiro en la tienda o entrega a domicilio: lo coordinamos por WhatsApp.'
# El mueble se entrega pagado completo (decisión de la dueña, 2026-10-17): con saldo, nunca «Listo».
TEXTO_AL_TERMINAR = 'Cuando termines de pagar, te escribimos para coordinar la entrega o el retiro.'
# Cómo ve el cliente en qué quedó su opinión (models/resena.py de website_dcasa).
ESTADO_OPINION = {'pendiente': 'La estamos leyendo', 'aprobada': 'Publicada en la ficha',
                  'rechazada': 'No la publicamos'}


# ---------------------------------------------------------------------------
# Formatos (16 oct 2026, $1,070.50)
# ---------------------------------------------------------------------------

def _a_fecha(valor):
    """date de Panamá a partir de date, datetime de Odoo (UTC sin zona) o «dd/mm/aaaa» (_dcasa_abonos)."""
    if not valor:
        return None
    if isinstance(valor, str):
        try:
            return datetime.strptime(valor, '%d/%m/%Y').date()
        except ValueError:
            return None
    if isinstance(valor, datetime):
        aware = valor if valor.tzinfo else pytz.utc.localize(valor)
        return aware.astimezone(TZ).date()
    return valor


def fecha_corta(valor):
    """«16 oct 2026»."""
    dia = _a_fecha(valor)
    return f'{dia.day} {MESES[dia.month - 1]} {dia.year}' if dia else ''


def dia_mes(valor):
    """«16 oct»."""
    dia = _a_fecha(valor)
    return f'{dia.day} {MESES[dia.month - 1]}' if dia else ''


def monto(valor):
    """«$1,070.50» (y «-$5.00»)."""
    valor = round(float(valor or 0.0), 2)
    signo = '-' if valor < 0 else ''
    return f'{signo}${abs(valor):,.2f}'


def cantidad(valor):
    """«2» en vez de «2.0»; «1.5» si de verdad es fracción."""
    valor = float(valor or 0.0)
    return f'{valor:g}' if valor != int(valor) else str(int(valor))


def hoy_en_panama():
    return datetime.now(TZ).date()


def _orden(valor):
    """Clave de orden común a pedidos (datetime) y facturas (date)."""
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, date):
        return datetime.combine(valor, time.min)
    return datetime.min


def cosas_mas(n):
    if n <= 0:
        return ''
    return 'y 1 cosa más' if n == 1 else f'y {n} cosas más'


def correo_tapado(correo):
    """«lu•••@gmail.com»: quien entra con PIN reconoce su correo sin que se lea entero."""
    if not correo or '@' not in correo:
        return correo or ''
    usuario, _arroba, dominio = correo.partition('@')
    return f'{usuario[:2]}•••@{dominio}'


def cumple_texto(valor):
    """'02-14' → «14 de febrero»."""
    try:
        mes, dia = (int(parte) for parte in (valor or '').split('-'))
        return f'{dia} de {MESES_LARGOS[mes - 1]}'
    except (ValueError, IndexError):
        return ''


class DcasaMiCuenta(models.AbstractModel):
    _name = 'dcasa.mi.cuenta'
    _description = 'Mi cuenta del cliente (solo lecturas para el sitio)'

    # ------------------------------------------------------------------------
    # Qué es de quién (siempre por la ficha comercial)
    # ------------------------------------------------------------------------

    @staticmethod
    def _mc_dominio(ficha):
        """Lo que cuelga de la ficha y es de ella: sin una compra web sin cuenta hecha con su celular o su correo
        (dcasa_contactos, compra_sin_cuenta.py), que es su propia ficha comercial hasta que el equipo confirme que es la
        misma persona (un celular mal escrito le enseñaría a esta persona la compra de otra)."""
        comercial = ficha.commercial_partner_id
        return [('partner_id', 'child_of', comercial.id), ('partner_id.commercial_partner_id', '=', comercial.id)]

    @staticmethod
    def _mc_cancelada_visible(pedido):
        """Una cancelación que el cliente conoce: fue apartado, se confirmó (tuvo entrega) o tuvo factura. Una
        cotización que el equipo descartó por dentro no le dice nada."""
        return bool(pedido.dcasa_apartado_vence or pedido.picking_ids or pedido.invoice_ids)

    def _mc_pedidos(self, ficha):
        Pedido = self.env['sale.order'].sudo()
        if not ficha:
            return Pedido
        pedidos = Pedido.search(self._mc_dominio(ficha) + [('state', 'in', ESTADOS_VISIBLES)],
                                order='date_order desc, id desc', limit=LIMITE)
        return pedidos.filtered(lambda p: p.state != 'cancel' or self._mc_cancelada_visible(p))

    @staticmethod
    def _mc_es_suelta(factura):
        """Factura que no viene de ningún pedido (se hizo directo en Facturación)."""
        return not factura.invoice_line_ids.sale_line_ids

    def _mc_facturas_sueltas(self, ficha):
        Factura = self.env['account.move'].sudo()
        if not ficha:
            return Factura
        facturas = Factura.search(
            self._mc_dominio(ficha) + [('move_type', '=', 'out_invoice'), ('state', '=', 'posted')],
            order='invoice_date desc, id desc', limit=LIMITE)
        return facturas.filtered(self._mc_es_suelta)

    @staticmethod
    def _mc_id_valido(valor):
        return isinstance(valor, int) and 0 < valor < 2**31

    def _mc_pedido(self, ficha, pedido_id):
        """El pedido si es de esta ficha y se le enseña; si no, vacío (la ruta responde 404)."""
        Pedido = self.env['sale.order'].sudo()
        if not ficha or not self._mc_id_valido(pedido_id):
            return Pedido
        pedido = Pedido.search(self._mc_dominio(ficha) + [('id', '=', pedido_id), ('state', 'in', ESTADOS_VISIBLES)],
                               limit=1)
        if pedido.state == 'cancel' and not self._mc_cancelada_visible(pedido):
            return Pedido
        return pedido

    def _mc_factura(self, ficha, factura_id):
        """La factura de cliente publicada si es de esta ficha; si no, vacío."""
        Factura = self.env['account.move'].sudo()
        if not ficha or not self._mc_id_valido(factura_id):
            return Factura
        return Factura.search(self._mc_dominio(ficha) + [
            ('id', '=', factura_id), ('move_type', '=', 'out_invoice'), ('state', '=', 'posted')], limit=1)

    # ------------------------------------------------------------------------
    # Las cosas que compró
    # ------------------------------------------------------------------------

    @staticmethod
    def _mc_nombre(producto, texto=''):
        """El nombre en formato título, como lo lee el cliente (F5: por dentro va en MAYÚSCULAS)."""
        if producto:
            return nombre_para_cliente(producto.with_context(display_default_code=False).display_name)
        return nombre_para_cliente((texto or '').split('\n')[0].strip())

    def _mc_items_pedido(self, pedido):
        """Las líneas que ve el cliente: sin secciones, notas ni anticipos; las piezas de un combo van dentro."""
        items = []
        lineas = pedido.order_line.filtered(
            lambda li: not li.display_type and li.product_id and not li.is_downpayment and not li.combo_item_id)
        for linea in lineas:
            producto = linea.product_id
            piezas = linea.linked_line_ids.filtered('combo_item_id')
            importe = linea.price_total + sum(piezas.mapped('price_total'))
            flete = bool(linea.is_delivery) or L.es_flete(producto)
            items.append({
                'producto': producto,
                'nombre': self._mc_nombre(producto, linea.name),
                'cantidad': cantidad(linea.product_uom_qty),
                'importe': importe,
                'importe_fmt': monto(importe),
                'flete': flete,
                'por_cotizar': flete and not importe,
                'mueble': producto.type != 'service' and not flete and not linea.dcasa_canje_id,
                'piezas': [self._mc_nombre(pieza.product_id, pieza.name) for pieza in piezas],
            })
        return items

    def _mc_items_factura(self, factura):
        items = []
        for linea in factura.invoice_line_ids.filtered(lambda li: li.display_type == 'product'):
            producto = linea.product_id
            flete = L.es_flete(producto)
            items.append({
                'producto': producto,
                'nombre': self._mc_nombre(producto, linea.name),
                'cantidad': cantidad(linea.quantity),
                'importe': linea.price_total,
                'importe_fmt': monto(linea.price_total),
                'flete': flete,
                'por_cotizar': flete and not linea.price_total,
                'mueble': bool(producto) and producto.type != 'service' and not flete,
                'piezas': [],
            })
        return items

    def _mc_foto(self, website, producto):
        """La foto del mueble (256 px) si está publicado en la tienda; si no, False (la plantilla pone un icono)."""
        if not website or not producto:
            return False
        plantilla = producto.product_tmpl_id.sudo()
        if not plantilla.filtered_domain(website._dcasa_dominio_publicado()):
            return False
        return website._dcasa_img_url(producto, 256) or False

    def _mc_principal(self, items, website):
        """(nombre, foto, cuántas cosas más): el mueble de mayor importe y el resto."""
        muebles = [item for item in items if item['mueble']] or [item for item in items if not item['flete']]
        if not muebles:
            return '', False, 0
        principal = max(muebles, key=lambda item: item['importe'])
        return principal['nombre'], self._mc_foto(website, principal['producto']), len(muebles) - 1

    # ------------------------------------------------------------------------
    # Pagos: solo lo que dice _dcasa_estado_abono() de cada factura publicada
    # ------------------------------------------------------------------------

    def _mc_pago(self, facturas):
        """Lo pagado y lo que falta de las facturas publicadas de una compra, o None si no hay ninguna."""
        facturas = facturas.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        if not facturas:
            return None
        moneda = facturas[0].currency_id
        estados = [(factura, factura.with_context(tz=TZ.zone)._dcasa_estado_abono())
                   for factura in facturas.sorted(lambda f: (f.invoice_date or date.min, f.id))]
        total = moneda.round(sum(estado['total'] for _f, estado in estados))
        pagado = moneda.round(sum(estado['pagado'] for _f, estado in estados))
        saldo = moneda.round(sum(estado['saldo'] for _f, estado in estados))
        abonos = []
        for factura, estado in estados:
            for abono in estado['abonos']:
                abonos.append({
                    'fecha': fecha_corta(abono['fecha']),
                    'orden': _a_fecha(abono['fecha']) or date.min,
                    'medio': 'Nota de crédito' if abono['es_reverso'] else (abono['medio'] or 'Pago'),
                    'monto': monto(abono['monto']),
                    'es_reverso': abono['es_reverso'],
                    'factura': factura.name,
                })
        abonos.sort(key=lambda abono: abono['orden'])
        vences = [estado['vence'] for _f, estado in estados if estado['vence']]
        inicios = [estado['inicio'] for _f, estado in estados if estado['inicio']]
        vence = min(vences) if vences else False
        porcentaje = 100 if total <= 0 else max(0, min(100, int(pagado * 100 // total)))
        return {
            'total': total, 'pagado': pagado, 'saldo': saldo,
            'total_fmt': monto(total), 'pagado_fmt': monto(pagado), 'saldo_fmt': monto(saldo),
            'por_pagar': saldo > 0,
            'es_abono': any(estado['es_abono'] for _f, estado in estados),
            'abonos': abonos,
            'inicio': fecha_corta(min(inicios)) if inicios else '',
            'vence': fecha_corta(vence),
            'vence_orden': vence or date.max,
            'vencido': any(estado['vencido'] for _f, estado in estados),
            'porcentaje': porcentaje,
            'facturas': facturas.mapped('name'),
        }

    def _mc_puntos_de(self, ficha, facturas):
        """Puntos que sumaron estas facturas (compras activas del libro), o 0."""
        if not facturas:
            return 0
        compras = self.env['dcasa.compra'].sudo().search([
            ('partner_id', '=', ficha.commercial_partner_id.id), ('move_id', 'in', facturas.ids),
            ('anulada_en', '=', False)])
        return sum(compras.mapped('puntos'))

    # ------------------------------------------------------------------------
    # Entrega: solo hechos, nunca la fecha prevista de Odoo como promesa
    # ------------------------------------------------------------------------

    @staticmethod
    def _mc_entrega(pedido, por_pagar=False):
        """``por_pagar``: la compra todavía tiene saldo. El mueble no se entrega hasta pagarlo completo, así que aunque
        ya esté apartado en la bodega no se anuncia como listo."""
        # La opción escogida en palabras del cliente («A domicilio», «Retiro en sucursal de Ferguson»; website_dcasa y
        # dcasa_ubicacion), no el nombre interno del método.
        transportista = pedido._dcasa_entrega_como() if pedido.carrier_id else ''
        salidas = pedido.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel')
        entrega = {'estado': None, 'texto': '', 'como': transportista or TEXTO_COMO, 'transportista': transportista,
                   'envio': None, 'con_chofer': False}
        if pedido.state != 'sale' or not salidas:
            return entrega
        if all(p.state == 'done' for p in salidas):
            fechas = [p.date_done for p in salidas if p.date_done]
            entrega.update(estado='entregado', fecha=fecha_corta(max(fechas)) if fechas else '',
                           texto=f'Entregado el {fecha_corta(max(fechas))}' if fechas else 'Entregado')
        elif por_pagar:
            entrega.update(estado='al_pagar', texto=TEXTO_AL_TERMINAR)
        elif any(p.state == 'assigned' for p in salidas):
            entrega.update(estado='listo', texto='Listo: te escribimos para coordinar la entrega o el retiro.')
        else:
            entrega.update(estado='preparando', texto='Lo estamos preparando.')
        return entrega

    # --- Entrega a domicilio con chofer (dcasa_choferes, opcional): solo se LEE ---------------------------------

    def _mc_entregas_de(self, pedidos):
        """``{id del pedido: [{'estado', 'intento', 'cerrada_el'}, …]}`` de las entregas a domicilio de estos pedidos
        (las ``cancelada`` y cualquier estado que no cuente no entran). ``pedidos`` ya viene filtrado por la ficha del
        cliente (``_mc_pedidos`` / ``_mc_pedido``): aquí nunca se busca por un id que mande el cliente.

        Defensiva: sin ``dcasa_choferes`` (o si la lectura falla por lo que sea) devuelve ``{}`` y Mi cuenta se ve como
        siempre. Del chofer no se lee nada (ni nombre, ni teléfono, ni foto, ni el libro): solo estado, intento y cuándo
        se cerró."""
        if not pedidos or MODELO_ENTREGAS not in self.env:
            return {}
        por_pedido = {}
        try:
            with self.env.cr.savepoint():
                entregas = self.env[MODELO_ENTREGAS].sudo().search(
                    [('order_id', 'in', pedidos.ids), ('estado', 'in', list(motor_envio.ESTADOS_QUE_CUENTAN))],
                    order='id')
                for entrega in entregas:
                    por_pedido.setdefault(entrega.order_id.id, []).append({
                        'estado': entrega.estado, 'intento': entrega.intento, 'cerrada_el': entrega.cerrada_el})
        except Exception:  # noqa: BLE001 - Mi cuenta se ve igual sin el dato de la entrega
            _logger.warning('Mi cuenta: no se pudo leer la entrega a domicilio.', exc_info=True)
            return {}
        return por_pedido

    def _mc_envio(self, pedido, entrega, por_pagar=False, entregas=None):
        """Dónde va su pedido a domicilio, en palabras del cliente (``motor/envio.py``), o ``None`` si no hay entrega
        con chofer que contar. ``entregas``: lo que ya leyó ``_mc_entregas_de`` para varias compras (si no, se lee
        aquí).

        * Sin salida de bodega que contar (``entrega['estado']`` vacío) no hay nada que decir.
        * «Preparando tu pedido» no se dice mientras le falte pagar (manda «Cuando termines de pagar…») ni si la salida
          ya salió de la tienda sin chofer (Bodega la despachó: la sincronía de los choferes la cierra enseguida)."""
        if entrega['estado'] is None:
            return None
        if entregas is None:
            entregas = self._mc_entregas_de(pedido)
        envio = motor_envio.resumir(entregas.get(pedido.id) or [], fecha_corta)
        if not envio:
            return None
        if envio['estado'] == motor_envio.PREPARANDO and (por_pagar or entrega['estado'] == 'entregado'):
            return None
        return envio

    @staticmethod
    def _mc_entrega_con_envio(entrega, envio):
        """La entrega de siempre, contada con lo que dice el chofer: si él la lleva, está en camino aunque Bodega ya
        haya dado la salida; si la entregó, está entregada; si no pudo, se dice."""
        estado = {motor_envio.PREPARANDO: 'preparando', motor_envio.EN_CAMINO: 'en_camino',
                  motor_envio.ENTREGADA: 'entregado', motor_envio.NO_PUDIMOS: 'no_pudimos'}[envio['estado']]
        entrega.update(
            estado=estado, envio=envio, con_chofer=True, fecha=envio['fecha'],
            texto=envio['titulo'] if envio['estado'] == motor_envio.ENTREGADA else envio['texto'])
        return entrega

    @staticmethod
    def _mc_traza(pedido, entrega):
        """«Listo en bodega» (``dcasa_choferes``, 19 dic 2026): validar la salida no es «Entregado». Si Bodega ya
        validó la salida pero el pedido a domicilio todavía no llegó (``sale.order._dcasa_logistica_cliente``),
        devuelve lo que se le dice al cliente; si no (o sin ese módulo), ``None`` y Mi cuenta cuenta como siempre. Nunca
        falla."""
        if entrega['estado'] != 'entregado' or entrega.get('con_chofer') or pedido.state != 'sale' \
                or not hasattr(pedido, '_dcasa_logistica_cliente'):
            return None
        try:
            with pedido.env.cr.savepoint():
                traza = pedido.sudo()._dcasa_logistica_cliente()
        except Exception:  # noqa: BLE001 - Mi cuenta se ve igual sin la escalera
            _logger.warning('Mi cuenta: no se pudo leer dónde va el envío.', exc_info=True)
            return None
        return traza if traza and traza['clave'] in TRAZA_LISTA else None

    @staticmethod
    def _mc_grupo_de_entrega(entrega):
        """``(grupo, etiqueta, tono)`` de una compra según su entrega, o ``None`` si la entrega no dice nada."""
        estado, envio = entrega['estado'], entrega['envio']
        if estado == 'entregado':
            return 'ya', entrega['texto'], 'ok'
        if estado == 'en_camino':
            return 'por_entregar', envio['titulo'], 'ok'
        if estado == 'listo_bodega':
            return 'por_entregar', entrega['titulo'], 'ok'
        if estado == 'no_pudimos':
            return 'por_entregar', envio['titulo'], 'alerta'
        if estado == 'listo':
            return 'por_entregar', 'Lista para entregar o retirar', 'ok'
        if estado == 'preparando':
            return 'por_entregar', envio['titulo'] if envio else 'La estamos preparando', 'neutro'
        return None

    @staticmethod
    def _mc_pasos(pago, entrega):
        """Compra hecha · Pagada (o «Pagando: te falta $X») · Lista (o «En camino» si lo lleva un chofer) · Entregada.
        Cada paso: hecho, actual o pendiente."""
        pagando = bool(pago and pago['por_pagar'])
        pasos = [
            {'nombre': 'Compra hecha', 'estado': 'hecho'},
            {'nombre': f"Pagando: te falta {pago['saldo_fmt']}" if pagando else 'Pagada',
             'estado': 'hecho' if pago and not pagando else ('actual' if pagando else 'pendiente')},
        ]
        if entrega and entrega['estado']:
            entregado = entrega['estado'] == 'entregado'
            if entrega.get('con_chofer'):
                # Con chofer, el tercer paso es «En camino»: en curso mientras va, hecho si ya llegó o no se pudo.
                en_camino = entrega['estado'] == 'en_camino'
                pasos.append({'nombre': 'En camino',
                              'estado': 'actual' if en_camino else (
                                  'hecho' if entregado or entrega['estado'] == 'no_pudimos' else 'pendiente')})
            else:
                pasos.append({'nombre': 'Lista en bodega' if entrega['estado'] == 'listo_bodega' else 'Lista',
                              'estado': 'hecho' if entrega['estado'] in ('listo', 'listo_bodega', 'entregado')
                              else 'pendiente'})
            pasos.append({'nombre': f"Entregada el {entrega['fecha']}" if entregado and entrega.get('fecha')
                          else 'Entregada', 'estado': 'hecho' if entregado else 'pendiente'})
        if not any(paso['estado'] == 'actual' for paso in pasos):
            siguiente = next((paso for paso in pasos if paso['estado'] == 'pendiente'), None)
            if siguiente:
                siguiente['estado'] = 'actual'
        return pasos

    # ------------------------------------------------------------------------
    # Resumen de una compra (tarjeta de la lista y detalle)
    # ------------------------------------------------------------------------

    def _mc_whatsapp(self, website, texto):
        return website._dcasa_whatsapp_url(texto) if website else '/whatsapp'

    @staticmethod
    def _mc_plazo_entrega(pedido, entrega, por_pagar=False):
        """El plazo de entrega a domicilio de una compra de la tienda web (website_dcasa: el ajuste «Plazo de entrega a
        domicilio», que la dueña puede vaciar), o ``''``. Solo mientras la entrega no ha salido: nunca con «En camino»,
        «Entregada» o «No pudimos entregarla», ni mientras le falte pagar (ahí manda «Cuando termines de pagar…»).
        Nunca falla: si no se puede leer, no se dice nada."""
        if pedido.state != 'sale' or por_pagar or entrega['estado'] not in (None, 'preparando', 'listo'):
            return ''
        return pedido._dcasa_plazo_entrega_texto()

    @staticmethod
    def _mc_pagado_en_linea(pedido):
        """¿El pedido ya está pagado completo en línea (Tilopay, Yappy…) aunque todavía no tenga factura? Una compra
        web pagada no es un apartado: no se le dice «pasa a pagarlo» (2026-12-14). Nunca falla."""
        try:
            pagos = pedido.sudo().transaction_ids.filtered(lambda t: t.state in ('done', 'authorized'))
            if not pagos:
                return False
            moneda = pedido.currency_id
            return moneda.compare_amounts(sum(pagos.mapped('amount')), pedido.amount_total) >= 0
        except Exception:  # noqa: BLE001 - la pantalla de Mi cuenta no se cae por esto
            _logger.warning('No se pudo revisar el pago en línea del pedido.', exc_info=True)
            return False

    def _mc_resumen_pedido(self, pedido, website, tienda=False, entregas=None):
        """Todo lo que la pantalla dice de un pedido. ``tienda``: entró con la cuenta de la tienda (puede bajar PDF).
        ``entregas``: lo que ya leyó ``_mc_entregas_de`` para varios pedidos (si no, se lee aquí)."""
        hoy = hoy_en_panama()
        items = self._mc_items_pedido(pedido)
        mueble, foto, mas = self._mc_principal(items, website)
        facturas = pedido.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice' and f.state == 'posted')
        pago = self._mc_pago(facturas)
        por_pagar = bool(pago and pago['por_pagar'])
        entrega = self._mc_entrega(pedido, por_pagar=por_pagar)
        envio = self._mc_envio(pedido, entrega, por_pagar, entregas)
        if envio:
            entrega = self._mc_entrega_con_envio(entrega, envio)
        # «Listo en bodega» (dcasa_choferes, 19 dic 2026): validar la salida no es «Entregado». Si el módulo de los
        # choferes cuenta dónde va el envío, manda esa cuenta (con palabras del cliente y nada del chofer).
        traza = None if por_pagar else self._mc_traza(pedido, entrega)
        if traza:
            entrega.update(estado='listo_bodega', texto=traza['texto'], titulo=traza['titulo'], fecha='')
        pagado_en_linea = not facturas and self._mc_pagado_en_linea(pedido)
        apartado = (pedido.dcasa_apartado_vence if pedido.state in ('sent', 'sale') and not facturas
                    and not pagado_en_linea else False)
        mensaje = ''
        tono = 'neutro'
        if pedido.state == 'cancel':
            grupo, etiqueta, tono = 'canceladas', 'Cancelada', 'cancelada'
            vence = pedido.dcasa_apartado_vence
            mensaje = (f'Se anuló porque venció el apartado el {dia_mes(vence)}.' if vence and vence < hoy
                       else 'Esta compra se canceló.')
        elif apartado:
            tipo = 'Apartado por página web' if pedido.website_id else 'Apartado'
            grupo, etiqueta, tono = 'por_pagar', f'{tipo} hasta el {dia_mes(apartado)}', 'alerta'
            mensaje = (f'{tipo} hasta el {dia_mes(apartado)}: pasa a pagarlo antes de esa fecha.' if apartado >= hoy
                       else f'Tu apartado venció el {dia_mes(apartado)}. Escríbenos por WhatsApp.')
        elif pedido.state == 'sent':
            grupo, etiqueta = 'por_pagar', 'Cotización'
            mensaje = 'Es una cotización: todavía no es una compra. Para confirmarla, escríbenos por WhatsApp.'
        elif pago and pago['por_pagar']:
            grupo, etiqueta, tono = 'por_pagar', f"Te falta {pago['saldo_fmt']}", 'alerta'
        elif de_entrega := self._mc_grupo_de_entrega(entrega):
            grupo, etiqueta, tono = de_entrega
        elif pago:
            grupo, etiqueta, tono = 'ya', 'Pagada', 'ok'
        elif pagado_en_linea:
            grupo, etiqueta, tono = 'por_entregar', 'Pagada', 'ok'
        else:
            grupo, etiqueta = 'por_entregar', 'Confirmada'
        pasos = self._mc_pasos(pago, entrega) if pedido.state == 'sale' else []
        facturado = pago['total'] if pago else 0.0
        resumen = {
            'tipo': 'pedido',
            'id': pedido.id,
            'nombre': pedido.name,
            'url': f'/mi-cuenta/compras/{pedido.id}',
            'fecha': fecha_corta(pedido.date_order),
            'orden': _orden(pedido.date_order),
            'estado': pedido.state,
            'mueble': mueble or 'Tu compra',
            'foto': foto,
            'mas': cosas_mas(mas),
            'items': items,
            'total_fmt': monto(pedido.amount_total),
            'subtotal_fmt': monto(pedido.amount_untaxed),
            'itbms_fmt': monto(pedido.amount_tax),
            'pago': pago,
            'sin_factura': pedido.state == 'sale' and not pago,
            'texto_sin_factura': TEXTO_SIN_FACTURA,
            'parcial': bool(pago) and pedido.state == 'sale'
                       and pedido.currency_id.compare_amounts(pedido.amount_total, facturado) > 0,
            'entrega': entrega,
            'plazo_entrega': self._mc_plazo_entrega(pedido, entrega, por_pagar),
            'pasos': pasos,
            'grupo': grupo,
            'etiqueta': etiqueta,
            'tono': tono,
            'mensaje': mensaje,
            'apartado': apartado,
            'puntos': R.como_puntos(self._mc_puntos_de(pedido.partner_id, facturas)),
            'whatsapp': self._mc_whatsapp(website, f"Hola D'CASA, tengo una pregunta sobre mi compra {pedido.name}"),
            'whatsapp_factura': self._mc_whatsapp(
                website, f"Hola D'CASA, necesito la factura de mi compra {pedido.name}"),
            # Si no se pudo entregar: escribirnos, con el mensaje ya armado (el número de SU compra, nada del chofer).
            'whatsapp_entrega': self._mc_whatsapp(
                website, f"Hola D'CASA, no pudieron entregar mi compra {pedido.name}. ¿Cómo la coordinamos?")
            if envio and envio['hay_que_escribir'] else '',
            # Compra web ya pagada: «Coordinar mi entrega (o retiro) por WhatsApp» (website_dcasa), hasta entregarla.
            'coordinar': pedido._dcasa_coordinar_entrega()
            if entrega['estado'] != 'entregado' and not (envio and envio['hay_que_escribir']) else {},
            'pdf': '',
            'pdf_facturas': [],
        }
        if tienda:
            self._mc_pdf_tienda(resumen, pedido, facturas)
        return resumen

    @staticmethod
    def _mc_pdf_tienda(resumen, pedido, facturas):
        """Enlaces al PDF de Odoo del portal (el usuario de la tienda ya tiene acceso por las reglas del portal). Nunca
        se crean access_token: solo rutas /my que exigen su sesión."""
        if pedido.state in ('sent', 'sale'):
            resumen['pdf'] = f'/my/orders/{pedido.id}?report_type=pdf&download=true'
        comercial = pedido.partner_id.commercial_partner_id
        resumen['pdf_facturas'] = [
            {'nombre': factura.name, 'url': f'/my/invoices/{factura.id}?report_type=pdf&download=true'}
            for factura in facturas if factura.partner_id.commercial_partner_id == comercial]

    def _mc_resumen_factura(self, factura, website, tienda=False):
        """Una factura publicada que no viene de ningún pedido (se hizo directo en Facturación)."""
        items = self._mc_items_factura(factura)
        mueble, foto, mas = self._mc_principal(items, website)
        pago = self._mc_pago(factura)
        if pago and pago['por_pagar']:
            grupo, etiqueta, tono = 'por_pagar', f"Te falta {pago['saldo_fmt']}", 'alerta'
        else:
            grupo, etiqueta, tono = 'ya', 'Pagada', 'ok'
        return {
            'tipo': 'factura',
            'id': factura.id,
            'nombre': factura.name,
            'url': f'/mi-cuenta/facturas/{factura.id}',
            'fecha': fecha_corta(factura.invoice_date),
            'orden': _orden(factura.invoice_date),
            'estado': 'sale',
            'mueble': mueble or 'Tu compra',
            'foto': foto,
            'mas': cosas_mas(mas),
            'items': items,
            'total_fmt': monto(factura.amount_total),
            'subtotal_fmt': monto(factura.amount_untaxed),
            'itbms_fmt': monto(factura.amount_tax),
            'pago': pago,
            'sin_factura': False,
            'texto_sin_factura': TEXTO_SIN_FACTURA,
            'parcial': False,
            'entrega': None,
            'plazo_entrega': '',
            'pasos': self._mc_pasos(pago, None),
            'grupo': grupo,
            'etiqueta': etiqueta,
            'tono': tono,
            'mensaje': '',
            'apartado': False,
            'puntos': R.como_puntos(self._mc_puntos_de(factura.partner_id, factura)),
            'whatsapp': self._mc_whatsapp(website, f"Hola D'CASA, tengo una pregunta sobre mi factura {factura.name}"),
            'whatsapp_factura': self._mc_whatsapp(website, f"Hola D'CASA, necesito mi factura {factura.name}"),
            'whatsapp_entrega': '',
            'coordinar': {},
            'pdf': '',
            'pdf_facturas': [{'nombre': factura.name,
                              'url': f'/my/invoices/{factura.id}?report_type=pdf&download=true'}] if tienda else [],
        }

    # ------------------------------------------------------------------------
    # Pantallas
    # ------------------------------------------------------------------------

    def _mc_compras(self, ficha, website, tienda=False):
        """{'compras': todas, de la más nueva a la más vieja; 'grupos': [{'clave', 'titulo', 'compras', 'ocultas'}]}.

        Cada compra es un pedido (no borrador) o una factura suelta; las canceladas van al final y solo unas pocas.
        """
        pedidos = self._mc_pedidos(ficha)
        entregas = self._mc_entregas_de(pedidos)   # una sola lectura para todos los pedidos
        compras = [self._mc_resumen_pedido(pedido, website, tienda, entregas) for pedido in pedidos]
        compras += [self._mc_resumen_factura(factura, website, tienda) for factura in self._mc_facturas_sueltas(ficha)]
        compras.sort(key=lambda compra: (compra['orden'], compra['id']), reverse=True)
        grupos = []
        for clave, titulo in GRUPOS:
            del_grupo = [compra for compra in compras if compra['grupo'] == clave]
            ocultas = 0
            if clave == 'canceladas' and len(del_grupo) > CANCELADAS_A_LA_VISTA:
                ocultas = len(del_grupo) - CANCELADAS_A_LA_VISTA
                del_grupo = del_grupo[:CANCELADAS_A_LA_VISTA]
            if del_grupo:
                grupos.append({'clave': clave, 'titulo': titulo, 'compras': del_grupo, 'ocultas': ocultas})
        return {'compras': compras, 'grupos': grupos}

    def _mc_pendiente(self, compras, puntos):
        """Lo primero que ve en el Inicio: la compra con saldo (la que vence antes), un apartado, una entrega en camino
        o que no se pudo hacer, una entrega lista o los premios por recoger. None si no hay nada pendiente."""
        con_saldo = sorted((c for c in compras if c['pago'] and c['pago']['por_pagar']),
                           key=lambda c: (not c['pago']['vencido'], c['pago']['vence_orden'], c['orden']))
        if con_saldo:
            return {'tipo': 'saldo', 'compra': con_saldo[0], 'otras': len(con_saldo) - 1}
        apartados = sorted((c for c in compras if c['apartado']), key=lambda c: c['apartado'])
        if apartados:
            return {'tipo': 'apartado', 'compra': apartados[0], 'otras': len(apartados) - 1}
        # Lo que lleva un chofer o no se pudo entregar: primero lo que pide algo al cliente («No pudimos entregarla»).
        envios = sorted((c for c in compras if c['entrega'] and c['entrega']['estado'] in ('no_pudimos', 'en_camino')),
                        key=lambda c: c['entrega']['estado'] != 'no_pudimos')
        if envios:
            return {'tipo': 'envio', 'compra': envios[0], 'otras': len(envios) - 1}
        listas = [c for c in compras if c['entrega'] and c['entrega']['estado'] in ('listo', 'listo_bodega')]
        if listas:
            return {'tipo': 'entrega', 'compra': listas[0], 'otras': len(listas) - 1}
        if puntos['por_recoger']:
            return {'tipo': 'premios', 'canjes': puntos['por_recoger']}
        return None

    def _mc_inicio(self, ficha, website, base_url, tienda=False):
        compras = self._mc_compras(ficha, website, tienda)['compras']
        puntos = self._mc_puntos(ficha, base_url)
        return {
            'pendiente': self._mc_pendiente(compras, puntos),
            'ultima': next((c for c in compras if c['grupo'] != 'canceladas'), None),
            'puntos': puntos,
            'hay_compras': bool(compras),
            'por_opinar': len(self.env['dcasa.resena']._dcasa_por_resenar(ficha, website=website)),
        }

    def _mc_puntos(self, ficha, base_url=''):
        """Lo que antes enseñaba /socios/cuenta, para el mostrador. Cifras de reglas solo de puntos.json; el saldo es
        la suma del libro (dcasa_saldo)."""
        reglas = R.cargar_reglas()
        ficha = ficha.commercial_partner_id.sudo()
        saldo = ficha.dcasa_saldo
        # Lo que puede USAR hoy: los puntos de misiones se ven en el saldo pero esperan a su primera compra con puntos.
        canjeable = ficha._dcasa_saldo_canjeable()
        es_socio = bool(ficha.active and ficha.dcasa_reclamada and ficha.dcasa_socio_estado == 'activo')
        try:
            equivale = R.como_dolares(R.centavos_de_puntos(saldo, reglas)) if saldo > 0 else ''
        except R.FaltaConfigurar:
            equivale = ''   # sin canje.puntosPorDolar no se dice cuánto valen
        Canje = self.env['dcasa.canje'].sudo()
        estados = dict(ESTADOS_CANJE)
        # «Mis premios»: el mismo ticket que ve al pedir (código, qué es, hasta cuándo y su enlace), de dcasa_socios.
        por_recoger = [canje._dcasa_ticket()
                       for canje in Canje.search([('partner_id', '=', ficha.id), ('estado', '=', 'solicitado')],
                                                 order='expira_en asc, id asc')]
        historial = [{
            'premio': canje.premio_nombre,
            'codigo': canje.codigo,
            'fecha': fecha_corta(canje.solicitado_en),
            'estado': estados.get(canje.estado, canje.estado),
            'entregado': canje.estado == 'entregado',
        } for canje in Canje.search([('partner_id', '=', ficha.id), ('estado', '!=', 'solicitado')], limit=10)]
        # La meta (el siguiente premio y para cuál ya le alcanza) la calcula dcasa_socios: es la misma del catálogo.
        Premio = self.env['dcasa.premio']
        premios = Premio._catalogo().filtered(lambda premio: premio._se_puede_pedir(reglas))
        meta = Premio._dcasa_meta(canjeable, premios)
        siguiente = meta['siguiente']
        # Movimientos por mes, con lo sumado y lo canjeado (ya neto de lo devuelto): también sale del libro.
        meses = [{
            'titulo': f"{MESES_LARGOS[mes['mes'] - 1].capitalize()} {mes['anio']}",
            'abierto': indice == 0,   # el más reciente (el mes en curso, si tuvo movimientos) llega abierto
            'sumados': R.como_puntos(mes['sumados']),
            'canjeados': R.como_puntos(mes['canjeados']),
            'descontados': R.como_puntos(mes['descontados']) if mes['descontados'] else '',
            'movimientos': [{
                'motivo': movimiento['motivo'],
                'fecha': dia_mes(movimiento['dia']),
                'puntos': ('+' if movimiento['puntos'] > 0 else '') + R.como_puntos(movimiento['puntos']),
                'positivo': movimiento['puntos'] > 0,
            } for movimiento in mes['movimientos']],
        } for indice, mes in enumerate(ficha._dcasa_movimientos_por_mes())]
        codigo = ficha.dcasa_socio_codigo or ''
        link = f'{(base_url or "").rstrip("/")}/r/{codigo}' if codigo and es_socio else ''
        texto = (f"Te invito a D'CASA Panamá: muebles, colchones y todo para tu casa. Regístrate con mi código "
                 f"{codigo} y con tu primera compra ganamos los dos: {link}")
        return {
            'es_socio': es_socio,
            'suspendido': ficha.dcasa_socio_estado != 'activo',
            'saldo': saldo,
            'saldo_fmt': R.como_puntos(saldo),
            'canjeable': canjeable,
            'canjeable_fmt': R.como_puntos(canjeable),
            'con_candado': canjeable < saldo,
            'equivale': equivale,
            'codigo': codigo,
            'por_recoger': por_recoger,
            'historial': historial,
            'premios': len(premios),
            'alcanza': meta['alcanza'],
            'siguiente': {'premio': siguiente['premio'], 'faltan': R.como_puntos(siguiente['faltan']),
                          'porcentaje': siguiente['porcentaje']} if siguiente else None,
            'ahijados': [{'nombre': ahijado._dcasa_nombre_publico(), 'compro': bool(ahijado.dcasa_referido_pagado_en)}
                         for ahijado in ficha.dcasa_ahijado_ids.sudo().filtered('active')],
            'meses': meses,
            'link': link,
            'invitar': whatsapp.enlace(None, texto) if link else '',
            'qr': f'/report/barcode/?barcode_type=QR&value={quote(link, safe="")}&width=220&height=220' if link else '',
            'al_padrino': R.como_puntos(reglas['referido']['puntosAlPadrino']),
            'horas': reglas['canje']['vigenciaDelCodigoHoras'],
            'vendedor': bool(ficha.dcasa_vendedor_codigo),
            'misiones': self._mc_misiones(ficha, reglas) if es_socio else None,
        }

    def _mc_misiones(self, ficha, reglas):
        """El bloque «Misiones» de Puntos: cada misión con cifra en puntos.json (las que están en null no salen), su
        estado y qué hacer. Las cifras salen SOLO de puntos.json; el estado, de ``res.partner._dcasa_misiones``."""
        misiones = ficha._dcasa_misiones()
        if not misiones:
            return None
        minimo = reglas['acumulacion'].get('compraMinimaCentavos')
        de_compra = f' (de {R.como_dolares(minimo)} o más)' if minimo else ''
        al_ahijado = reglas['referido'].get('puntosAlAhijado')
        # Reseñas en Google (dcasa_invoice, datos de la empresa): solo un enlace al lado, NUNCA con puntos (Google
        # prohíbe dar algo a cambio de una reseña). Sin el enlace configurado, no sale nada.
        empresa = self.env['website'].sudo().get_current_website().company_id or self.env.company
        google = (empresa.sudo().dcasa_resena_google_url or '').strip()
        lista = []
        for mision in misiones:
            clave, estado = mision['clave'], mision['estado']
            item = {
                'clave': clave,
                'titulo': TITULO_MISION[clave],
                'puntos_fmt': R.como_puntos(mision['puntos']),
                'hecha': estado in ('hecha', 'bloqueada', 'invitado_hecha'),
                'etiqueta': 'Hecha' if estado in ('hecha', 'bloqueada', 'invitado_hecha') else 'Pendiente',
                'texto': '',
                'accion_url': '',
                'accion_texto': '',
                'google_url': google if clave == 'resena' else '',
            }
            if estado == 'bloqueada':
                item['texto'] = 'Se puede usar después de tu primera compra que sume puntos.'
            elif estado == 'hecha':
                item['texto'] = 'Ya están en tu saldo y los puedes usar.'
            elif estado == 'invitado_hecha':
                item['texto'] = 'Llegaste invitado: ya ganaste tu bono por venir invitado, en lugar de este regalo.'
            elif estado == 'invitado':
                item['etiqueta'] = 'Llegaste invitado'
                bono = f'{R.como_puntos(al_ahijado)} puntos' if al_ahijado else 'tu bono'
                item['texto'] = (f'Con tu primera compra ganas {bono} por venir invitado. Es uno o el otro: los dos '
                                 f'regalos no se suman.')
            elif clave == 'registro':
                item['texto'] = 'Los sumamos a tu saldo dentro de la próxima hora.'
            elif clave == 'perfil':
                faltan = [FALTA_PERFIL[f] for f in mision['faltan'] if f in FALTA_PERFIL]
                item['texto'] = (('Te falta ' + ' y '.join(faltan) + '.') if faltan
                                 else 'Los sumamos dentro de la próxima hora.')
                sale_el_correo = ficha._dcasa_puede_mandar_verificacion(ficha.email or 'cliente@example.com')
                if {'correo', 'verificar'}.intersection(mision['faltan']) and not sale_el_correo:
                    # No se le pide lo que hoy no puede hacer: sin correos a clientes (o en staging) no hay enlace.
                    item['texto'] += (' Por ahora no podemos mandar el correo para verificarlo: deja tus datos y '
                                      'vuelve pronto.')
                item['accion_url'], item['accion_texto'] = '/mi-cuenta/datos#completar', 'Completar mis datos'
            elif clave == 'resena':
                item['texto'] = 'Opina de algo que compraste. Ganas los puntos cuando la publicamos (una sola vez).'
                item['accion_url'], item['accion_texto'] = '/mi-cuenta/opiniones', 'Opinar de mis compras'
            lista.append(item)
        return {
            'lista': lista,
            'hechas': sum(1 for item in lista if item['hecha']),
            'total': len(lista),
            # La regla del candado solo se le explica a quien todavía no tiene una compra que le dio puntos.
            'candado': '' if ficha._dcasa_compras_con_puntos() else
            f'Los puntos de misiones se ven en tu saldo enseguida y se pueden usar después de tu primera compra que '
            f'sume puntos{de_compra}.',
        }

    def _mc_datos(self, ficha, persona=None, tienda=False):
        """Mis datos, solo lectura. A quien entra con PIN no se le enseña el correo entero, ni cédula, dirección o
        teléfonos: solo el celular con el que entra."""
        ficha = ficha.commercial_partner_id.sudo()
        persona = (persona or ficha).sudo()
        celular = R.celular_fmt(ficha.dcasa_celular) if ficha.dcasa_celular else ''
        if tienda and not celular:
            celular = persona.phone or ficha.phone or ''
        correo = persona.email or ficha.email or ''
        es_socio = bool(ficha.active and ficha.dcasa_reclamada and ficha.dcasa_socio_estado == 'activo')
        # Completar los datos (misión «perfil»): solo se llena lo VACÍO de la ficha; lo ya puesto no se cambia aquí.
        perfil = next((m for m in ficha._dcasa_misiones() if m['clave'] == 'perfil'), None) if es_socio else None
        falta_correo = not (ficha.email or '').strip()
        verificado = not falta_correo and ficha._dcasa_correo_esta_verificado()
        return {
            # ¿Está saliendo el correo para verificar? Si no (correos apagados, staging), no se le promete un enlace
            # ni se le enseña un botón que no va a servir (dcasa_socios: _dcasa_puede_mandar_verificacion).
            'correos': bool(ficha._dcasa_puede_mandar_verificacion(ficha.email or 'cliente@example.com')),
            # Un correo sin verificar se puede corregir aquí mismo (antes, uno mal escrito solo por WhatsApp). Quien
            # entra con la cuenta de la tienda no: ese correo es con el que entra.
            'corrige_correo': bool(not tienda and not falta_correo and not verificado
                                   and ficha._dcasa_correo_se_puede_corregir()),
            # ¿Puede escribir su correo aquí? No si su ficha es la cuenta de un usuario de la tienda (ese correo es su
            # acceso a la tienda): dcasa_socios no lo cambia desde la web.
            'puede_correo': bool(ficha._dcasa_correo_se_puede_corregir()),
            'nombre': persona.name or ficha.name or '',
            'celular': celular,
            'correo': correo if tienda else correo_tapado(correo),
            'codigo': ficha.dcasa_socio_codigo or '',
            'cumple': cumple_texto(ficha.dcasa_cumple),
            'es_socio': es_socio,
            'tienda': tienda,
            'falta_correo': falta_correo,
            'falta_cumple': not ficha.dcasa_cumple,
            'correo_verificado': verificado,
            # «Gana N puntos» solo mientras la misión está pendiente (y tiene cifra en puntos.json).
            'mision_perfil': R.como_puntos(perfil['puntos']) if perfil and perfil['estado'] == 'pendiente' else '',
            'meses': MESES_LARGOS,
        }

    # ------------------------------------------------------------------------
    # Opiniones (lote 2 de la web): de lo que compró y pagó; Gerencia decide si se publican
    # ------------------------------------------------------------------------

    def _mc_por_opinar(self, ficha, website):
        """Lo que puede opinar: comprado, pagado por completo, a la vista en la tienda y sin opinión todavía."""
        por_opinar = []
        for plantilla in self.env['dcasa.resena']._dcasa_por_resenar(ficha, website=website):
            variante = plantilla.product_variant_id
            por_opinar.append({
                'id': plantilla.id,
                'nombre': self._mc_nombre(variante),
                'foto': self._mc_foto(website, variante),
            })
        return por_opinar

    def _mc_opiniones(self, ficha, website):
        enviadas = [{
            'nombre': self._mc_nombre(resena.product_tmpl_id.product_variant_id),
            'estrellas': resena.estrellas,
            'texto': resena.texto or '',
            'fecha': fecha_corta(resena.create_date),
            'estado': resena.estado,
            'estado_texto': ESTADO_OPINION[resena.estado],
        } for resena in self.env['dcasa.resena']._dcasa_del_cliente(ficha)]
        ficha = ficha.commercial_partner_id.sudo()
        socio = bool(ficha.active and ficha.dcasa_reclamada and ficha.dcasa_socio_estado == 'activo')
        # Misión «dejar una reseña»: se dice solo si tiene cifra, es socio y todavía no la ganó.
        resena = next((m for m in ficha._dcasa_misiones() if m['clave'] == 'resena'), None) if socio else None
        return {'por_opinar': self._mc_por_opinar(ficha, website), 'enviadas': enviadas, 'largo_maximo': LARGO_OPINION,
                'mision_resena': R.como_puntos(resena['puntos']) if resena and resena['estado'] == 'pendiente' else ''}

    @staticmethod
    def _mc_primer_nombre(persona):
        partes = (persona.name or '').split()
        return partes[0].capitalize() if partes and partes[0].isupper() else (partes[0] if partes else '')
