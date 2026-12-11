"""La herramienta MCP ``recotizar_a_precios_de_hoy``: rehacer UNA cotización abierta del cliente con las mismas
líneas a los
precios de HOY (pedido de la dueña, 2026-12-11, del reporte de Grok: «hay cotizaciones con precio viejo o sin combo que
la Zona no puede rehacer»).

El caso típico: Juan cotizó antes de la oferta de Reyes (cama a su precio de lista y el colchón sin el precio de
combo) y
hoy el catálogo vende ese par más barato. Antes, la Zona solo podía armar una cotización nueva desde cero con
``cotizar``
(la anterior seguía abierta y duplicada) y no podía tocar la de Juan (``cotizar(orden_id=…)`` exige que la haya
armado la
Zona). Ahora:

* La cotización nueva sale con ``cotizar`` (``_za_cotizar``: el turno, el candado, el libro, el caso sube a «Cotizado»):
  los PRECIOS salen del catálogo de hoy (lista, campaña y combo de la campaña), igual que si se armara de cero.
  Sale con el
  origen «Zona de Ataque» (``dcasa_za_armada``, así que NO cae en «Cotizaciones abiertas en tienda») y con la vendedora
  del caso (Hillary) como vendedora.
* Nada de dinero nuevo: sin descuentos (la anterior pudo tenerlos; la nueva va a precio de catálogo y se avisa),
  sin precios
  a mano. Si un producto ya no tiene precio vigente (no se vende o cuesta 0), no se cotiza nada y se dice cuál. Si a
  precios de hoy NO sale más barata que la anterior (el mismo precio, o la campaña ya terminó y sube), tampoco se
  rehace:
  «solo baja precios», igual que «Poner precios de hoy» de las vendedoras. La decisión de subirle el precio a un
  cliente no
  es de un agente.
* La anterior queda CANCELADA (nunca borrada) con una nota que dice cuál la reemplazó, y la nueva lleva la nota de cuál
  rehízo. Solo se rehacen las del chatbot (Juan) y las que armó la Zona; la de una vendedora o la del carrito de la
  tienda
  no se toca. Una con pago en curso, factura, apartado o comprobante por validar tampoco: ya se está cobrando.
* Todo o nada: si algo falla o no corresponde, no queda ni la cotización nueva ni la anterior cancelada.

No manda nada al cliente: para eso, ``enviar_cotizacion_por_qr`` (manda la abierta del caso, que ahora es la nueva).
"""
from markupsafe import Markup, escape

from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import herramienta
from odoo.addons.dcasa_conversaciones.models.sale_origen import PAGOS_EN_CURSO
from odoo.exceptions import UserError

from .cotizacion_api import ESTADOS_EDITABLES, MAX_CANTIDAD
from .herramientas_za import GRUPOS_ZONA, PARAM_CASO
from .herramientas_za_cierre import PARAM_ORDEN

HERRAMIENTAS_DE_RECOTIZAR = frozenset({'recotizar_a_precios_de_hoy'})
# Las que se rehacen: las que armó Juan (el chatbot) y las que armó la Zona. Las de una vendedora y las de la tienda en
# línea no son de la Zona.
ORIGENES_QUE_SE_REHACEN = ('chatbot', 'zona')
# Por qué no se rehizo (la clave que recibe el agente).
YA_TIENE_LOS_DE_HOY = 'ya_esta_a_precios_de_hoy'
SALE_MAS_CARA = 'hoy_sale_mas_cara'
SIN_PRECIO_VIGENTE = 'sin_precio_vigente'


class _NoSeRehace(Exception):
    """La cotización no se rehace por una razón de negocio (no es un error de uso): se deshace lo hecho y se devuelve
    ``resultado`` al agente."""

    def __init__(self, resultado):
        super().__init__(resultado['por_que'])
        self.resultado = resultado


class ZaCasoRecotizar(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Qué se puede rehacer
    # ------------------------------------------------------------------

    def _za_cotizacion_a_rehacer(self, orden_id):
        """La cotización que se va a rehacer (con el entorno de quien actúa), o un ``UserError`` en español: la
        ``orden_id`` o, sin ella, la cotización abierta del caso. Solo las del cliente, abiertas, del chatbot o de la
        Zona, y sin nada de cobro encima."""
        self.ensure_one()
        env = self.env
        if orden_id is None:
            orden = self._cotizaciones_abiertas().get(self.id)
            if not orden:
                raise UserError(env._(
                    'Este cliente no tiene una cotización abierta que rehacer. Si quieres armarle una nueva, usa '
                    '«cotizar».'))
        else:
            orden = self.env['dcasa.za.caso']._za_orden_del_caso(self, orden_id, estados=ESTADOS_EDITABLES)
        orden = orden.sudo()
        if orden.locked:
            raise UserError(env._('La cotización %s está bloqueada: no se puede rehacer.', orden.name))
        if orden.dcasa_origen not in ORIGENES_QUE_SE_REHACEN:
            raise UserError(env._(
                'La cotización %(numero)s no es de Juan ni de la Zona (origen: %(origen)s): la Zona no la rehace. Si '
                'hace falta, arma una nueva con «cotizar» o pídele a quien la armó que la actualice.',
                numero=orden.name, origen=dict(orden._fields['dcasa_origen'].selection).get(orden.dcasa_origen)))
        motivo = self._za_cobro_encima(orden)
        if motivo:
            raise UserError(env._('La cotización %(numero)s ya se está cobrando (%(motivo)s): no se rehace.',
                                  numero=orden.name, motivo=motivo))
        return orden

    @api.model
    def _za_cobro_encima(self, orden):
        """Por qué esta cotización ya se está cobrando (texto corto), o vacío: un pago en curso, una factura que no esté
        cancelada, un apartado o un comprobante por validar. Cancelarla entonces dejaría al cliente pagando algo que ya
        no existe."""
        if orden.transaction_ids.filtered(lambda t: t.state in PAGOS_EN_CURSO):
            return self.env._('tiene un pago en curso')
        if orden.order_line.invoice_lines.move_id.filtered(lambda m: m.state != 'cancel'):
            return self.env._('tiene factura')
        if 'dcasa_apartado_vence' in orden._fields and orden.dcasa_apartado_vence:
            return self.env._('es un apartado')
        if orden._dcasa_comprobantes_por_validar():
            return self.env._('tiene un comprobante de pago por validar en Caja')
        return ''

    @api.model
    def _za_lineas_para_rehacer(self, orden):
        """``(lineas, avisos)``: las líneas de ``orden`` como las pide ``cotizar`` (el producto y la cantidad; un
        combo con
        sus elecciones) y lo que no se copia. El envío y las piezas de un combo no son líneas aparte; el descuento y el
        precio puesto a mano no se copian: la nueva va a precio de catálogo."""
        env = self.env
        lineas, avisos = [], []
        con_descuento = []
        for linea in orden.order_line.filtered(
                lambda lin: not lin.display_type and not lin.combo_item_id and not lin._dcasa_es_envio()):
            producto = linea.product_id
            if not producto.active or not producto.sale_ok:
                raise _NoSeRehace(self._za_no_se_rehace(
                    SIN_PRECIO_VIGENTE, env._('«%s» ya no está a la venta: no tiene precio vigente.',
                                              producto.display_name), orden, productos=[producto.display_name]))
            cantidad = linea.product_uom_qty
            if not float(cantidad).is_integer() or not 1 <= cantidad <= MAX_CANTIDAD:
                raise UserError(env._('La cotización %(numero)s tiene una cantidad que «cotizar» no maneja (%(c)s de '
                                      '«%(producto)s»): armala a mano con «cotizar».', numero=orden.name,
                                      c=f'{cantidad:g}', producto=producto.display_name))
            fila = {'producto_id': producto.id, 'cantidad': int(cantidad)}
            if linea.product_type == 'combo':
                piezas = orden.order_line.filtered(lambda p, base=linea: p.linked_line_id == base and p.combo_item_id)
                fila['elecciones'] = {pieza.combo_item_id.combo_id.id: pieza.product_id.id for pieza in piezas}
            lineas.append(fila)
            if (linea.discount or 0.0) > 0:
                con_descuento.append(producto.display_name)
        if not lineas:
            raise UserError(env._('La cotización %s no tiene productos que rehacer.', orden.name))
        if con_descuento:
            avisos.append(env._('La anterior tenía descuento en %s: la nueva va a precio de catálogo, sin descuento.',
                                ', '.join(con_descuento)))
        return lineas, avisos

    # ------------------------------------------------------------------
    # La cotización nueva
    # ------------------------------------------------------------------

    def _za_nueva_cotizacion_vacia(self):
        """La cotización de borrador del caso, vacía, con lo mismo que le pone ``cotizar`` al crearla (el cliente y su
        oportunidad, la vendedora del caso, el origen «Zona de Ataque»). ``cotizar`` sin ``orden_id`` actualiza la
        última abierta del caso; aquí se crea aparte y se le pasa su número para que nunca pise otra."""
        self.ensure_one()
        env = self.env
        persona = self.persona_id if self.persona_id.active else env['res.users']
        valores = {
            'partner_id': self.partner_id.id, 'opportunity_id': self.lead_id.id or False,
            'user_id': persona.id or False, 'origin': env._('Zona de Ataque'), 'dcasa_za_caso_id': self.id,
            'dcasa_za_armada': True}
        # La vigencia de las cotizaciones de la Zona (Ajustes de la Zona), si la dueña puso la cifra: la misma que
        # ``cotizar`` le pone a una cotización nueva.
        vigencia_de = getattr(env['dcasa.za.ajustes'].obtener(), 'vigencia_de_la_cotizacion', None)
        vigencia = vigencia_de() if vigencia_de else None
        if vigencia:
            valores['validity_date'] = vigencia
        return env['sale.order'].with_context(mail_create_nosubscribe=True).create(valores)

    @api.model
    def _za_total_de_productos(self, orden):
        """Lo que valen los productos de la cotización sin ITBMS ni envío (con las piezas de sus combos)."""
        return sum(orden.order_line.filtered(
            lambda lin: not lin.display_type and not lin._dcasa_es_envio()).mapped('price_subtotal'))

    @api.model
    def _za_lineas_como_dict(self, orden):
        return [{'producto': lin.product_id.display_name or lin.name, 'cantidad': lin.product_uom_qty,
                 'precio_unitario_sin_itbms': round(lin.price_unit, 2),
                 'subtotal_sin_itbms': round(lin.price_subtotal, 2)}
                for lin in orden.order_line.filtered(lambda lin: not lin.display_type and not lin._dcasa_es_envio())]

    @api.model
    def _za_no_se_rehace(self, motivo, por_que, vieja, **extra):
        return {'rehecha': False, 'motivo': motivo, 'por_que': por_que, 'cotizacion_anterior': {
            'id': vieja.id, 'numero': vieja.name, 'estado': vieja.state,
            'total_con_itbms': round(vieja.amount_total, 2), 'lineas': self._za_lineas_como_dict(vieja)}, **extra}

    @api.private
    @api.model
    def _za_recotizar(self, caso_id, orden_id, usuario, brian_accion=None):
        """Rehace la cotización a los precios de hoy (ver el encabezado). Devuelve ``{'rehecha': True,
        'cotizacion_nueva': …}`` o ``{'rehecha': False, 'motivo': …, 'por_que': …}``; lo que es un error de uso es un
        ``UserError``. Corre con ``sudo``: todos los permisos se miran aquí."""
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario, brian_accion)
        caso._za_exigir_turno(usuario)
        env = caso.env
        vieja = caso._za_cotizacion_a_rehacer(orden_id)
        try:
            with env.cr.savepoint():
                lineas, avisos = caso._za_lineas_para_rehacer(vieja)
                envio = caso._za_envio_de(vieja)
                nueva = caso._za_nueva_cotizacion_vacia()
                datos = self._za_cotizar(caso.id, lineas, envio, None, nueva.id, usuario, brian_accion)
                nueva = nueva.sudo()
                caso._za_exigir_que_tenga_precio(nueva, vieja)
                antes, hoy = caso._za_total_de_productos(vieja), caso._za_total_de_productos(nueva)
                moneda = nueva.currency_id or nueva.company_id.currency_id
                if not moneda.compare_amounts(hoy, antes):
                    raise _NoSeRehace(caso._za_no_se_rehace(YA_TIENE_LOS_DE_HOY, env._(
                        '%s ya está a los precios de hoy: no hay nada que rehacer.', vieja.name), vieja))
                if moneda.compare_amounts(hoy, antes) > 0:
                    raise _NoSeRehace(caso._za_no_se_rehace(SALE_MAS_CARA, env._(
                        'A los precios de hoy %(numero)s saldría más cara (productos sin ITBMS: antes %(antes)s, '
                        'hoy %(hoy)s). No se rehace: la anterior sigue como estaba. Subirle el precio a un cliente '
                        'lo decide una persona.', numero=vieja.name, antes=f'{antes:,.2f}', hoy=f'{hoy:,.2f}'), vieja,
                        total_hoy_sin_itbms=round(hoy, 2), total_anterior_sin_itbms=round(antes, 2)))
                if vieja.order_line.filtered(lambda lin: lin._dcasa_es_envio()) and not datos.get('envio_cotizado'):
                    avisos.append(env._('La anterior tenía envío y no se pudo repetir con la calculadora de envíos: '
                                        'agrégalo con «cotizar» (envio).'))
                caso._za_retirar_la_anterior(vieja, nueva, antes, hoy, usuario)
        except _NoSeRehace as no:
            return no.resultado
        caso.invalidate_recordset()
        datos = caso._za_cotizacion_como_dict(nueva, avisos=None, envio=datos.get('envio'))
        return {'rehecha': True, 'cotizacion_nueva': datos, 'avisos_de_la_recotizacion': avisos,
                'cotizacion_anterior': {
                    'id': vieja.id, 'numero': vieja.name, 'estado': vieja.state,
                    'total_con_itbms': round(vieja.amount_total, 2), 'lineas': self._za_lineas_como_dict(vieja)},
                'total_anterior_sin_itbms': round(antes, 2), 'total_hoy_sin_itbms': round(hoy, 2),
                'baja_sin_itbms': round(antes - hoy, 2)}

    def _za_envio_de(self, orden):
        """``{'lugar_id': …}`` si la cotización tenía un envío de la calculadora (para repetirlo con el precio de hoy);
        ``None`` si no lo tenía."""
        lugar = orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).dcasa_envio_lugar_id[:1]
        return {'lugar_id': lugar.id} if lugar and lugar.sudo().active else None

    def _za_exigir_que_tenga_precio(self, nueva, vieja):
        """Todo producto de la cotización nueva tiene que salir con precio de catálogo (más de cero): si no, no hay
        precio
        vigente y no se cotiza."""
        sin_precio = []
        for linea in nueva.order_line.filtered(
                lambda lin: not lin.display_type and not lin.combo_item_id and not lin._dcasa_es_envio()):
            if linea.product_type == 'combo':
                piezas = nueva.order_line.filtered(lambda p, base=linea: p.linked_line_id == base)
                cobra = sum(piezas.mapped('price_subtotal')) > 0
            else:
                cobra = linea.price_unit > 0 and linea.price_subtotal > 0
            if not cobra:
                sin_precio.append(linea.product_id.display_name)
        if sin_precio:
            raise _NoSeRehace(self._za_no_se_rehace(SIN_PRECIO_VIGENTE, self.env._(
                'Estos productos no tienen precio vigente hoy: %s. No se cotiza nada hasta que Gerencia les ponga '
                'precio.', ', '.join(sin_precio)), vieja, productos=sin_precio))

    def _za_retirar_la_anterior(self, vieja, nueva, antes, hoy, usuario):
        """Cancela (nunca borra) la anterior y deja la nota de cuál reemplazó a cuál, en las dos y en el libro del
        caso."""
        env = self.env
        vieja._action_cancel()
        cuerpo_vieja = env._(
            'La Zona de Ataque la rehízo a los precios de hoy: la reemplaza %(nueva)s (productos sin ITBMS: antes '
            '%(antes)s, hoy %(hoy)s). Esta quedó cancelada.', nueva=nueva.name, antes=f'{antes:,.2f}',
            hoy=f'{hoy:,.2f}')
        cuerpo_nueva = env._(
            'Rehecha a los precios de hoy desde %(vieja)s (productos sin ITBMS: antes %(antes)s, hoy %(hoy)s). Sin '
            'descuentos: todos los precios son los del catálogo.', vieja=vieja.name, antes=f'{antes:,.2f}',
            hoy=f'{hoy:,.2f}')
        for orden, cuerpo in ((vieja, cuerpo_vieja), (nueva, cuerpo_nueva)):
            orden.message_post(body=Markup('<p>%s</p>') % escape(cuerpo), subtype_xmlid='mail.mt_note',
                               author_id=usuario.partner_id.id)
        env['dcasa.za.evento']._anotar(
            self, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
            env._('Rehizo la cotización %(vieja)s a los precios de hoy: %(nueva)s (la anterior quedó cancelada).',
                  vieja=vieja.name, nueva=nueva.name), usuario,
            datos={'orden_id': nueva.id, 'anterior_id': vieja.id, 'antes': round(antes, 2), 'hoy': round(hoy, 2)})


class BrianHerramientasZonaRecotizar(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.private
    @api.model
    def _za_herramientas(self):
        """Los nombres de la Zona más el de rehacer una cotización (los que ve el agente de la Zona y corren «como
        agente»)."""
        return super()._za_herramientas() | HERRAMIENTAS_DE_RECOTIZAR

    @herramienta(
        nombre='recotizar_a_precios_de_hoy',
        descripcion='Rehace UNA cotización abierta de un cliente de la cola (la del chatbot o la que armó la Zona) '
                    'con las mismas líneas a los precios de HOY del catálogo (lista, campaña y combo de la campaña), '
                    'como una cotización nueva de la Zona (origen «Zona de Ataque», con la vendedora del caso). La '
                    'anterior queda cancelada con una nota que dice cuál la reemplazó. Sin descuentos ni precios a '
                    'mano: solo precios que el catálogo ya tiene. NO rehace si hoy no sale más barata (mismo precio o '
                    'más cara), si un producto no tiene precio vigente, si es de una vendedora o de la tienda, o si ya '
                    'se está cobrando: en esos casos lo dice y no cambia nada. Sin «orden_id» rehace la cotización '
                    'abierta del caso. No la manda: para eso, enviar_cotizacion_por_qr.',
        parametros={'caso_id': PARAM_CASO,
                    'orden_id': {**PARAM_ORDEN, 'description': 'Opcional: la cotización a rehacer (por omisión, la '
                                                              'abierta del caso). El «id» que traen ver_caso y '
                                                              'ficha_del_caso.'}},
        requeridos=['caso_id'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        ejemplos=['la cotización del caso 12 salió con precio de antes de la oferta → caso_id=12',
                  'rehacer la S02681 del caso 2023 → caso_id=2023, orden_id=<el id de S02681>'],
    )
    def _h_recotizar_a_precios_de_hoy(self, caso_id, orden_id=None):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        resultado = Caso._za_recotizar(caso.id, orden_id, usuario, brian_accion=accion)
        if resultado['rehecha']:
            resultado = {**resultado, 'cotizacion_nueva': self._za_cotizacion_para(resultado['cotizacion_nueva']),
                         'siguiente': 'La nueva está en borrador y todavía no se la mandaste al cliente: '
                                      'enviar_cotizacion_por_qr (manda la abierta del caso, que ahora es la nueva). '
                                      'Dile que la anterior ya no vale y que esta lleva los precios de hoy.'}
        else:
            resultado = {**resultado, 'siguiente': 'No se cambió nada. Si quieres armarle una cotización distinta, '
                                                   'usa cotizar.'}
        return {**resultado, 'caso_id': caso.id}


class BrianAgentesZonaRecotizar(models.AbstractModel):
    """Rehacer una cotización cae bajo los mismos bloqueos de la Zona (``agentes_za.py``): el cliente tiene que tener un
    caso abierto y el precio sale del catálogo."""
    _inherit = 'brian.agentes'

    @api.private
    @api.model
    def _za_herramientas_de_cotizacion(self):
        return super()._za_herramientas_de_cotizacion() | HERRAMIENTAS_DE_RECOTIZAR

    @api.private
    @api.model
    def _za_herramientas_con_cliente(self):
        return super()._za_herramientas_con_cliente() | HERRAMIENTAS_DE_RECOTIZAR
