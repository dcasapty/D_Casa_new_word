"""Cotizar desde la Zona: buscar productos con su existencia real, armar la cotización de borrador del caso (con envío y
descuento dentro del tope de la Zona) y quitarle líneas. Lo manda ``cierre_api.py``.

CONTRATO PARA QUIEN HAGA LA PANTALLA O LAS HERRAMIENTAS
-------------------------------------------------------
* ``za_buscar_productos(texto, limite=12)`` → ``{productos[], encontrados, mostrados, aviso}``. Cada producto trae
  ``id`` (la plantilla), ``producto_id`` (la variante, si es una sola; si no, mira ``variantes[]``), ``nombre``,
  ``codigo``, ``precio`` y ``precio_texto`` («$349.99 + ITBMS»: el precio de lista es sin ITBMS), las ``existencias``
  REALES como número (lo libre = en existencia menos lo reservado; ``None`` si no se controla inventario), la
  ``disponibilidad`` en etiqueta, ``foto`` / ``miniatura``, ``publicado`` y ``es_combo``. Busca lo publicado y lo que
  se vende sin estar publicado (la persona puede cotizar un colchón aunque la tienda no lo muestre).
* ``za_cotizar(caso_id, lineas, envio=None, nota=None, orden_id=None)`` → la cotización con sus líneas, totales y
  ``avisos``. ``lineas`` es la lista COMPLETA que debe quedar: ``[{producto_id, cantidad, descuento_pct,
  elecciones}]``. Crea la cotización de borrador del caso o actualiza la que ya armó (la última sin confirmar de este
  caso, o la ``orden_id`` que se diga). El PRECIO nunca se escribe: sale del catálogo. ``descuento_pct`` no puede
  pasar del tope de la Zona (``dcasa.za.ajustes.descuento_max_pct``; vacío = ningún descuento autorizado) y se hace
  cumplir AQUÍ, en el servidor. Los combos son solo los que ya existen (``elecciones`` = ``{id del grupo: id del
  producto}`` si el combo pide escoger una pieza). ``envio``: ``{'lugar': 'Villa Lucre'}``, ``{'lugar_id': N}``,
  ``{'retiro': True}``, ``{'ferguson': True}`` (sucursal de Ferguson, 2026-12-19) o ``{'quitar': True}``; se cotiza
  con la calculadora de envíos (``dcasa_envios``), con su promoción; si el lugar no está claro la cotización se guarda
  igual y ``envio`` dice qué hace falta. ``nota`` queda como nota interna del pedido.
  Con ``nueva=True`` SIEMPRE crea otra cotización (la que el cliente ya tiene no se toca: 2026-12-19, «armar una de
  nuevo»), con los mismos frenos (turno, tope de descuento, vigencia); no va junto con ``orden_id``.
* ``za_quitar_linea(caso_id, linea_id)`` → la cotización sin esa línea (un combo se quita entero, con sus piezas).
* ``za_cotizaciones(caso_id)`` → ``{cotizaciones[]}``: TODAS las cotizaciones abiertas del cliente (las de la Zona y
  las de una vendedora), la más nueva primero, para elegir cuál mandar en PDF. Cada una con ``numero``, ``estado`` y
  su nombre, ``total`` / ``total_texto`` (con ITBMS), ``subtotal_texto`` («$80.24 + ITBMS»), ``vence``, ``de_la_zona``,
  ``editable`` (la armó la Zona y no está confirmada), ``productos`` (un resumen corto) y ``texto`` (el mensaje que
  sale con el PDF si no se cambia). Solo lee.

Todos exigen el rol EN EL SERVIDOR (persona, agente o Gerencia), trabajan solo con casos abiertos de la cola, respetan
el candado de turno y dejan lo que hacen en el libro de la Zona. Los errores son ``UserError`` en español. Los métodos
``_za_*`` los usan las herramientas del MCP con su acción de Brian (``brian_accion``).
"""
import json
import math

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.addons.dcasa_conversaciones.models import publico as P
from odoo.exceptions import UserError
from odoo.fields import Domain

from .caso_api import _entero
from .cotizacion_stock import unidades_libres
from .evento import CLAVE_ACCION_DE_BRIAN

MAX_LINEAS = 20
MAX_CANTIDAD = 999
MAX_VARIANTES = 10
LIMITE_PRODUCTOS = 12
MAX_PRODUCTOS = 40
MAX_NOTA = 300
MAX_TEXTO_BUSQUEDA = 200
CLAVES_DE_LINEA = {'producto_id', 'cantidad', 'descuento_pct', 'elecciones'}
# Lo que alguien podría mandar para ponerle precio a mano a una línea: se rechaza con su razón.
CLAVES_DE_PRECIO = {'precio', 'price', 'price_unit', 'precio_unitario', 'importe', 'monto'}
ESTADOS_EDITABLES = ('draft', 'sent')
MAX_COTIZACIONES_PARA_ELEGIR = 20
NOMBRES_DE_ESTADO = {'draft': 'Borrador', 'sent': 'Enviada', 'sale': 'Venta confirmada', 'done': 'Bloqueada',
                     'cancel': 'Cancelada'}


def _numero(valor, nombre):
    """Un número de verdad (ni booleano, ni NaN): acepta el texto «5» o «5 %» que a veces mandan los modelos."""
    if isinstance(valor, str):
        valor = valor.replace('%', '').replace(',', '.').strip()
        try:
            valor = float(valor)
        except ValueError:
            raise UserError(f'«{nombre}» tiene que ser un número.') from None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or math.isnan(valor) or math.isinf(valor):
        raise UserError(f'«{nombre}» tiene que ser un número.')
    return float(valor)


class ZaCasoCotizacion(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Ayudas
    # ------------------------------------------------------------------

    @api.model
    def _za_como(self, caso, usuario, brian_accion=None):
        """``caso`` con el entorno de quien actúa: sus permisos se miran aquí (con ``sudo``) y él queda como autor; la
        acción de Brian del agente (si la hay) viaja para el libro."""
        contexto = {CLAVE_ACCION_DE_BRIAN: brian_accion} if brian_accion else {}
        return caso.with_user(usuario).sudo().with_context(**contexto)

    @api.model
    def _za_orden_del_caso(self, caso, orden_id, estados=None, de_la_zona=False):
        """La venta ``orden_id`` si es de este caso: del cliente (o de su oportunidad) o ya atribuida a él. Si no, un
        error en español: la Zona no toca ventas de otros clientes. ``de_la_zona``: exige que la haya atribuido ESTE
        caso (las cotizaciones que armó o mandó la Zona)."""
        orden_id = _entero(orden_id, 'orden_id', minimo=1)
        orden = self.env['sale.order'].sudo().browse(orden_id).exists()
        if not orden:
            raise UserError(self.env._('Esa venta ya no existe.'))
        suyo = orden.dcasa_za_caso_id == caso
        if orden.dcasa_za_caso_id and not suyo:
            raise UserError(self.env._('Esa venta es de otro caso de la Zona.'))
        if de_la_zona and not suyo:
            raise UserError(self.env._('Esa cotización no la armó la Zona para este cliente.'))
        if not suyo:
            cliente = caso.partner_id.commercial_partner_id
            del_cliente = orden.partner_id.commercial_partner_id == cliente
            de_la_oportunidad = bool(caso.lead_id) and orden.opportunity_id == caso.lead_id
            if not (del_cliente or de_la_oportunidad):
                raise UserError(self.env._('Esa venta no es de %s.', caso.partner_id.display_name))
        if estados and orden.state not in estados:
            raise UserError(self.env._('Esa venta está «%s»: ya no se puede cambiar así.',
                                       NOMBRES_DE_ESTADO.get(orden.state, orden.state).lower()))
        return orden

    @api.model
    def _za_descuento(self, valor, tope):
        """El descuento de una línea, dentro del tope de la Zona (vacío = ninguno autorizado). El servidor lo hace
        cumplir: ni la pantalla ni un agente lo pasan."""
        porcentaje = round(_numero(0 if valor is None else valor, 'descuento_pct'), 2)
        if not 0 <= porcentaje <= 100:
            raise UserError(self.env._('El descuento va de 0 a 100 %.'))
        if porcentaje <= 0:
            return 0.0
        if tope is None:
            raise UserError(self.env._(
                'La Zona de Ataque no tiene descuento autorizado: Gerencia lo pone en CRM › Configuración › Zona de '
                'Ataque › Ajustes. Mientras esté vacío, no se puede dar descuento.'))
        if porcentaje > tope + 1e-9:
            raise UserError(self.env._(
                'El descuento máximo de la Zona es %(tope)s %%: pediste %(pedido)s %%. Para uno mayor, pídeselo a '
                'Gerencia.', tope=f'{tope:g}', pedido=f'{porcentaje:g}'))
        return porcentaje

    @api.model
    def _za_validar_lineas(self, lineas, tope):
        """``[{variante, cantidad, descuento, elecciones}]`` de lo que se pidió, ya revisado. Nada de precios a mano."""
        if isinstance(lineas, str):   # los modelos chicos a veces mandan la lista como texto JSON
            try:
                lineas = json.loads(lineas)
            except ValueError:
                pass
        if not isinstance(lineas, (list, tuple)) or not 0 < len(lineas) <= MAX_LINEAS:
            raise UserError(self.env._('«lineas» es la lista de 1 a %s productos de la cotización, cada uno con su '
                                       '«producto_id» y su «cantidad».', MAX_LINEAS))
        Producto = self.env['product.product'].sudo()
        pedidas = []
        for linea in lineas:
            if not isinstance(linea, dict):
                raise UserError(self.env._('Cada línea lleva el «producto_id» y la «cantidad».'))
            if CLAVES_DE_PRECIO & set(linea):
                raise UserError(self.env._('El precio sale del catálogo: no se pone a mano. Si hace falta una rebaja, '
                                           'usa «descuento_pct» (dentro del tope de la Zona).'))
            extra = set(linea) - CLAVES_DE_LINEA
            if extra:
                raise UserError(self.env._('La línea trae algo que no entiendo: %s.',
                                           ', '.join(sorted(map(str, extra)))))
            producto_id = _entero(linea.get('producto_id'), 'producto_id', minimo=1)
            cantidad = _entero(linea.get('cantidad', 1), 'cantidad', minimo=1, maximo=MAX_CANTIDAD)
            descuento = self._za_descuento(linea.get('descuento_pct'), tope)
            elecciones = linea.get('elecciones')
            if elecciones is not None:
                if not isinstance(elecciones, dict):
                    raise UserError(self.env._('«elecciones» es {id del grupo del combo: id del producto}.'))
                try:
                    elecciones = {int(k): int(v) for k, v in elecciones.items()}
                except (TypeError, ValueError):
                    raise UserError(self.env._('«elecciones» es {id del grupo del combo: id del producto}.')) from None
            variante = Producto.browse(producto_id).exists()
            if not variante or not variante.active or not variante.sale_ok:
                raise UserError(self.env._('El producto %s no se puede cotizar (no existe o no está a la venta).',
                                           producto_id))
            pedidas.append({'variante': variante, 'cantidad': cantidad, 'descuento': descuento,
                            'elecciones': elecciones})
        return pedidas

    # ------------------------------------------------------------------
    # Buscar productos (con su existencia real)
    # ------------------------------------------------------------------

    @api.model
    def _za_producto_como_dict(self, plantilla, base, website, publicadas):
        herramientas = self.env['brian.herramientas']
        precio, _normal, campana = herramientas._j_precio(plantilla)
        mas_itbms = herramientas._j_mas_itbms(plantilla)
        variantes = plantilla.sudo().product_variant_ids
        foto = herramientas._j_foto(plantilla, base)
        fila = {
            'id': plantilla.id, 'producto_id': variantes.id if len(variantes) == 1 else None,
            'nombre': plantilla.name, 'codigo': plantilla.dcasa_codigo_publico or '',
            'referencia': plantilla.default_code or '', 'precio': round(precio, 2),
            'precio_texto': P.precio_texto(precio, mas_itbms), 'mas_itbms': mas_itbms, 'campana': campana or None,
            'existencias': unidades_libres(plantilla), 'disponibilidad': herramientas._j_existencias(plantilla),
            'medidas': plantilla.dcasa_medidas or '', 'publicado': plantilla in publicadas,
            'es_combo': plantilla.type == 'combo', 'foto': foto,
            'miniatura': website._dcasa_img_url(plantilla, 256) if foto and website else None,
            'variantes': [],
        }
        if len(variantes) > 1:
            rebaja = herramientas._j_rebaja_de_campana(plantilla)
            fila['variantes'] = [{
                'producto_id': v.id, 'nombre': v.with_context(display_default_code=False).display_name,
                'codigo': v.default_code or '', 'precio': round(v.lst_price + rebaja, 2),
                'precio_texto': P.precio_texto(v.lst_price + rebaja, mas_itbms),
                'existencias': unidades_libres(plantilla, v),
                'disponibilidad': herramientas._j_existencias(plantilla, v),
            } for v in variantes[:MAX_VARIANTES]]
        return fila

    @api.model
    def za_buscar_productos(self, texto, limite=LIMITE_PRODUCTOS):
        """Busca productos por nombre, código, categoría, tamaño o color, con precio «+ ITBMS» y existencias reales."""
        self._za_quien()
        return self._za_buscar_productos(texto, limite)

    @api.private
    @api.model
    def _za_buscar_productos(self, texto, limite=LIMITE_PRODUCTOS):
        if not isinstance(texto, str):
            raise UserError(self.env._('Dime qué producto buscas, por ejemplo «cama queen» o su código.'))
        texto = ' '.join(texto.split())[:MAX_TEXTO_BUSQUEDA]
        if not P.palabras(texto):
            raise UserError(self.env._('Dime qué producto buscas, por ejemplo «cama queen» o su código.'))
        limite = _entero(limite, 'limite', minimo=1, maximo=MAX_PRODUCTOS)
        herramientas = self.env['brian.herramientas']
        publicadas = herramientas._j_plantillas_publicadas()
        candidatos = herramientas._j_candidatos(publicadas | herramientas._j_plantillas_sin_publicar())
        encontradas = herramientas._j_puntuados(texto, candidatos)
        base = herramientas._j_base_url()
        website = self.env['website'].sudo().search([], order='sequence, id', limit=1)
        productos = [self._za_producto_como_dict(p, base, website, publicadas) for p in encontradas[:limite]]
        return {'productos': productos, 'encontrados': len(encontradas), 'mostrados': len(productos),
                'aviso': self.env._('Los precios son sin ITBMS: el 7 %% se suma en el total. Las existencias son las '
                                    'libres de verdad (en bodega menos lo reservado).')}

    # ------------------------------------------------------------------
    # La cotización como se la devolvemos a quien la arma
    # ------------------------------------------------------------------

    @api.model
    def _za_metodo_retiro(self):
        """El método de entrega de «Retiro en tienda» (``dcasa_es_retiro``, de Bodega), o vacío si no hay."""
        Carrier = self.env['delivery.carrier'].sudo()
        if 'dcasa_es_retiro' not in Carrier._fields:
            return Carrier
        return Carrier.search([('dcasa_es_retiro', '=', True)], order='sequence, id', limit=1)

    @api.model
    def _za_es_retiro(self, orden):
        metodo = orden.sudo().carrier_id
        return bool(metodo and 'dcasa_es_retiro' in metodo._fields and metodo.dcasa_es_retiro)

    @api.model
    def _za_falta_como_se_entrega(self, orden):
        """¿Falta decir cómo se entrega? (``entrega_obligatoria.py``: retiro, sucursal de Ferguson, o a domicilio con
        su zona, el precio del envío y la ubicación exacta.) Solo con el interruptor de la Zona encendido (de fábrica)
        y si hay un método de retiro (si no, la persona no tendría cómo escogerlo)."""
        return bool(self._za_lo_que_falta_para_entregar(orden))

    @api.model
    def _za_lo_que_falta_para_entregar(self, orden):
        """La frase de lo que falta para decir cómo se entrega una venta de la Zona, o ``''``."""
        return orden.sudo()._dcasa_falta_entrega('zona')

    @api.model
    def _za_entrega_como_dict(self, orden):
        """Cómo se entrega la cotización, para «Cerrar venta» y «🚚 Envío»: ``{opcion, falta, zona, tiene_punto,
        punto_confirmado, zona_del_punto, obligatorio, mensaje}``."""
        orden = orden.sudo()
        datos = orden._dcasa_como_se_entrega()
        mensaje = self._za_lo_que_falta_para_entregar(orden)
        return {**datos, 'obligatorio': self.env['dcasa.za.ajustes'].obtener().envio_obligatorio('zona'),
                'mensaje': mensaje[:1].upper() + mensaje[1:], 'falta': datos['falta'] if mensaje else ''}

    def _za_cotizacion_como_dict(self, orden, avisos=None, envio=None):
        """La cotización con lo que dice el PDF (precios «+ ITBMS», lo mismo que dice Juan) y lo que necesita quien la
        arma: ids, cantidades, descuento y existencias. ``avisos``: lo que hay que mirar; ``envio``: lo que pasó con
        el envío."""
        herramientas = self.env['brian.herramientas']
        orden = orden.sudo()
        datos = herramientas._j_cotizacion_como_dict(orden)
        lineas = orden.order_line.filtered(lambda lin: not lin.display_type and not lin._dcasa_es_envio())
        avisos = list(avisos or [])
        for fila, linea in zip(datos['lineas'], lineas, strict=True):
            plantilla = linea.product_id.product_tmpl_id
            libres = unidades_libres(plantilla, linea.product_id)
            fila.update({'linea_id': linea.id, 'producto_id': linea.product_id.id, 'cantidad': linea.product_uom_qty,
                         'precio_unitario': round(linea.price_unit, 2), 'descuento_pct': linea.discount or 0.0,
                         'subtotal': round(linea.price_subtotal, 2), 'existencias': libres,
                         'es_combo': linea.product_type == 'combo', 'es_pieza': bool(linea.combo_item_id)})
            if libres is not None and not linea.combo_item_id and linea.product_uom_qty > libres:
                avisos.append(self.env._('Pides %(cantidad)s de «%(producto)s» y solo hay %(libres)s libres.',
                                         cantidad=f'{linea.product_uom_qty:g}', producto=fila['producto'],
                                         libres=libres))
        if orden.state == 'sent':
            avisos.append(self.env._('Ya se la mandaste al cliente: si cambia algo, vuelve a mandársela.'))
        return {
            'id': orden.id, 'numero': orden.name, 'estado': orden.state,
            'estado_nombre': NOMBRES_DE_ESTADO.get(orden.state, orden.state), 'moneda': orden.currency_id.symbol or '$',
            'vence': datos['valida_hasta'], 'lineas': datos['lineas'], 'envio_cotizado': datos['envio'],
            'subtotal': datos['subtotal'], 'subtotal_texto': datos['subtotal_texto'], 'itbms': datos['itbms'],
            'itbms_texto': datos['itbms_texto'], 'total': datos['total'], 'total_texto': datos['total_texto'],
            'envio': envio, 'avisos': avisos, 'reenviar': orden.state == 'sent',
            'retiro': self._za_es_retiro(orden), 'hay_retiro': bool(self._za_metodo_retiro()),
            'ferguson': bool(orden.carrier_id.dcasa_ferguson), 'entrega': self._za_entrega_como_dict(orden),
            'descuento_max_pct': self.env['dcasa.za.ajustes'].obtener().descuento_maximo(),
        }

    # ------------------------------------------------------------------
    # Cotizar
    # ------------------------------------------------------------------

    @api.model
    def za_cotizar(self, caso_id, lineas, envio=None, nota=None, orden_id=None, nueva=False):
        """Crea o actualiza la cotización de borrador del caso (ver el contrato arriba). ``nueva``: arma OTRA."""
        usuario = self._za_quien(escribe=True)
        return self._za_cotizar(caso_id, lineas, envio, nota, orden_id, usuario, nueva=nueva)

    @api.private
    @api.model
    def _za_cotizar(self, caso_id, lineas, envio, nota, orden_id, usuario, brian_accion=None, nueva=False):
        """La cotización de verdad (la llaman ``za_cotizar`` y las herramientas del MCP con su acción de Brian). Quien
        llama ya comprobó el rol. Corre con ``sudo``: todos los permisos se miran aquí. ``nueva``: crea otra aunque ya
        haya una abierta (la que tiene el cliente queda como está)."""
        if not isinstance(nueva, bool):
            raise UserError(self.env._('«nueva» es sí o no.'))
        if nueva and orden_id is not None:
            raise UserError(self.env._('Una cotización nueva no lleva «orden_id»: se crea otra.'))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        if envio is not None and not isinstance(envio, dict):
            raise UserError(self.env._('«envio» es {"lugar": "Villa Lucre"}, {"lugar_id": 5}, {"retiro": true}, '
                                       '{"ferguson": true} o {"quitar": true}.'))
        tope = self.env['dcasa.za.ajustes'].obtener().descuento_maximo()
        pedidas = self._za_validar_lineas(lineas, tope)
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario, brian_accion)
        caso._za_exigir_turno(usuario)
        env = caso.env
        Orden = env['sale.order']
        if nueva:
            orden = Orden
        elif orden_id is not None:
            orden = self._za_orden_del_caso(caso, orden_id, estados=ESTADOS_EDITABLES, de_la_zona=True)
        else:
            orden = Orden.search([('dcasa_za_caso_id', '=', caso.id), ('state', 'in', ESTADOS_EDITABLES),
                                  ('locked', '=', False)], order='id desc', limit=1)
        creada = not orden
        if creada:
            persona = caso.persona_id if caso.persona_id.active else env['res.users']
            valores = {
                'partner_id': caso.partner_id.id, 'opportunity_id': caso.lead_id.id or False,
                'user_id': persona.id or False, 'origin': env._('Zona de Ataque'), 'dcasa_za_caso_id': caso.id,
                # Su origen es «Zona de Ataque», no «Vendedora» (``dcasa_interfaz/models/origen.py``).
                'dcasa_za_armada': True}
            # «Días de vigencia de las cotizaciones de la Zona» (Ajustes de la Zona): solo al CREARLA y solo si la dueña
            # puso la cifra; vacío = la vigencia de siempre (la de la empresa). Las que ya existen no se tocan.
            vigencia = env['dcasa.za.ajustes'].obtener().vigencia_de_la_cotizacion()
            if vigencia:
                valores['validity_date'] = vigencia
            orden = Orden.with_context(mail_create_nosubscribe=True).create(valores)
        # La lista completa que dijo quien cotiza: lo que había (menos el envío) se rearma con los precios del catálogo.
        orden.order_line.filtered(lambda lin: not lin._dcasa_es_envio()).unlink()
        for pedida in pedidas:
            orden._dcasa_agregar_producto(pedida['variante'], pedida['cantidad'], elecciones=pedida['elecciones'],
                                          discount=pedida['descuento'])
        resultado_envio = caso._za_poner_envio(orden, envio) if envio else None
        if nota and nota.strip():
            orden.message_post(
                body=Markup('<p>%s</p>') % escape(' '.join(nota.split())[:MAX_NOTA]), subtype_xmlid='mail.mt_note',
                author_id=usuario.partner_id.id)
        canal = env['dcasa.conversacion']._za_canal_de(usuario)
        env['dcasa.za.evento']._anotar(
            caso, 'nota', canal, env._('Armó la cotización %(numero)s con %(n)s producto(s).', numero=orden.name,
                                       n=len(pedidas)), usuario, datos={'orden_id': orden.id, 'creada': creada})
        if orden.amount_total > 0:
            caso._subir_a('cotizado', canal, usuario)
        caso.invalidate_recordset()
        return caso._za_cotizacion_como_dict(orden, envio=resultado_envio)

    # ------------------------------------------------------------------
    # Las cotizaciones abiertas del cliente (para elegir cuál mandar)
    # ------------------------------------------------------------------

    @api.model
    def za_cotizaciones(self, caso_id):
        """Las cotizaciones abiertas del cliente del caso (ver el contrato arriba). Solo lee."""
        self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False).sudo()
        return {'cotizaciones': [self._za_cotizacion_para_elegir(caso, orden)
                                 for orden in self._za_cotizaciones_del_cliente(caso)]}

    @api.private
    @api.model
    def _za_cotizaciones_del_cliente(self, caso):
        """Las cotizaciones sin confirmar del cliente (su ficha o su empresa) o de su oportunidad, más las que ya son
        de este caso; nunca las de otro caso de la Zona. La más nueva primero."""
        caso = caso.sudo()
        cliente = caso.partner_id.commercial_partner_id
        suyas = Domain('partner_id', 'child_of', cliente.ids) | Domain('dcasa_za_caso_id', '=', caso.id)
        if caso.lead_id:
            suyas |= Domain('opportunity_id', '=', caso.lead_id.id)
        dominio = (Domain('state', 'in', ESTADOS_EDITABLES) & suyas
                   & (Domain('dcasa_za_caso_id', '=', False) | Domain('dcasa_za_caso_id', '=', caso.id)))
        return self.env['sale.order'].sudo().search(dominio, order='id desc', limit=MAX_COTIZACIONES_PARA_ELEGIR)

    @api.private
    @api.model
    def _za_cotizacion_para_elegir(self, caso, orden):
        orden = orden.sudo()
        lineas = orden.order_line.filtered(
            lambda lin: not lin.display_type and not lin.combo_item_id and not lin._dcasa_es_envio())
        nombres = [f'{lin.product_uom_qty:g} × {lin.product_id.with_context(display_default_code=False).display_name}'
                   for lin in lineas[:3]]
        if len(lineas) > 3:
            nombres.append(self.env._('y %s más', len(lineas) - 3))
        de_la_zona = orden.dcasa_za_caso_id == caso
        return {
            'id': orden.id, 'numero': orden.name, 'estado': orden.state,
            'estado_nombre': NOMBRES_DE_ESTADO.get(orden.state, orden.state),
            'total': round(orden.amount_total, 2), 'total_texto': P.precio_texto(orden.amount_total, False),
            'subtotal': round(orden.amount_untaxed, 2), 'subtotal_texto': P.precio_texto(orden.amount_untaxed),
            'vence': fields.Date.to_string(orden.validity_date) if orden.validity_date else None,
            'de_la_zona': de_la_zona, 'editable': de_la_zona and not orden.locked,
            'vendedora': orden.user_id.name or '' if not de_la_zona else '',
            'productos': ', '.join(nombres), 'texto': self._za_texto_de_la_cotizacion(orden),
        }

    @api.private
    @api.model
    def _za_texto_de_la_cotizacion(self, orden):
        """El mensaje que acompaña al PDF si quien lo manda no lo cambia (el primer mensaje por el QR lleva además el
        saludo con la firma)."""
        return self.env._('Aquí tienes tu cotización %s. Los precios son más ITBMS.', orden.name)

    def _za_poner_envio(self, orden, envio):
        """Cotiza el envío con la calculadora (la misma de Juan: precio de la tarifa y promoción vigente) y lo suma a
        la cotización. Un lugar que no está claro NO es un error: se dice qué hace falta y la cotización queda sin
        envío."""
        self.ensure_one()
        herramientas = self.env['brian.herramientas']
        try:
            if envio.get('quitar'):
                orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
                return {'estado': 'quitado', 'agregado': False}
            if envio.get('retiro'):
                # «Retira en la tienda» (plan pago → chofer, 2026-12-18): sin envío y con el método de retiro, así
                # Bodega lo pone en «Para retirar en tienda» y no le cae a un chofer.
                metodo = self._za_metodo_retiro()
                if not metodo:
                    raise UserError(self.env._(
                        'No hay un método de entrega de «Retiro en tienda». Pídele a Gerencia que marque uno en '
                        'Inventario › Configuración › Métodos de entrega («Es retiro en la tienda»).'))
                orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
                orden.carrier_id = metodo
                return {'estado': 'retiro', 'agregado': False, 'retiro': True,
                        'frase': self.env._('Retira en la tienda: no lleva envío.')}
            if envio.get('ferguson'):
                return self._za_poner_ferguson(orden)
            self._za_pasar_a_domicilio(orden)
            if not self.env['dcasa.envio.tarifa'].sudo()._estado_publico()['aprobada']:
                return {'estado': 'en_revision', 'agregado': False, 'frase': self.env._(
                    'La tarifa de envíos todavía no está aprobada por Gerencia: no hay precio de envío todavía.')}
            if envio.get('lugar_id') is not None:
                tarjeta = herramientas._j_envio_tarjeta(herramientas._j_envio_lugar(envio['lugar_id']))
            else:
                tarjeta = herramientas._j_envio_buscar(envio.get('lugar'))
                if 'estado' in tarjeta:   # no encontrado, varios o dos iguales con otro precio
                    return {'agregado': False, **{k: v for k, v in tarjeta.items() if k != 'instruccion'}}
            sin_precio = herramientas._j_envio_sin_precio_para_el_cliente(tarjeta)
            if sin_precio:
                return {'agregado': False, **{k: v for k, v in sin_precio.items() if k != 'instruccion'}}
            lugar = self.env['dcasa.envio.lugar'].sudo().browse(tarjeta['id'])
            puesto = orden._dcasa_envio_poner(lugar, tarjeta['total'])
            if not puesto['puesto']:
                return {'agregado': False, 'estado': puesto['motivo'], 'frase': self.env._(
                    'No se pudo sumar el envío (%s).', puesto['motivo'])}
            datos, _orden, _resultado = herramientas._j_envio_con_promocion(
                None, tarjeta, orden=orden, resultado=puesto['resultado'],
                prometido=puesto.get('terminos') if puesto.get('ya_estaba') else None)
            return {'agregado': True, 'estado': 'precio', 'lugar': datos['lugar'],
                    'envio_normal_texto': datos['envio_normal_texto'], 'promocion': datos['promocion'],
                    'frase': datos['frase_para_el_cliente']}
        except BrianError as error:   # los errores de uso de las herramientas de Juan, en español
            raise UserError(str(error)) from None

    def _za_pasar_a_domicilio(self, orden):
        """Antes de sumar el envío a domicilio: si retiraba en la tienda o en Ferguson, ya no."""
        if orden.carrier_id.dcasa_ferguson:
            # El flete a Ferguson sale (si no, el envío de la tabla lo vería «de persona» y no se sumaría).
            orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
            orden.carrier_id = False
        elif self._za_es_retiro(orden):
            orden.carrier_id = False   # ahora va a domicilio: el envío de abajo lo dice

    def _za_poner_ferguson(self, orden):
        """«Sucursal de Ferguson» (2026-12-19): el cliente lo retira en una sucursal de Ferguson. Lo mismo que la opción
        B de la tienda web (``dcasa_ubicacion/models/flete.py``): el método de Ferguson y el flete de la tienda a
        Ferguson del ajuste del sitio; no con colchones (si el sitio lo dice) ni a Darién. Ferguson no lo lleva a la
        casa: eso se le dice al cliente."""
        self.ensure_one()
        orden = orden.sudo()
        metodo = orden._dcasa_ferguson_metodo()
        if not metodo:
            raise UserError(self.env._(
                'No hay un método de entrega «Lo retiras en una sucursal de Ferguson» publicado. Pídele a Gerencia que '
                'lo revise en Inventario › Configuración › Métodos de entrega.'))
        sitio = orden.website_id or self.env['website'].sudo().search([], order='id', limit=1)
        monto = sitio._dcasa_flete_monto() if sitio else 0.0
        if orden._dcasa_destino_darien():
            raise UserError(self.env._('A Darién no se envía (ni a domicilio ni por Ferguson): retira en la tienda.'))
        lineas = orden.order_line.filtered(
            lambda ln: not ln.display_type and not ln._dcasa_es_envio() and ln.product_id)
        if sitio and sitio.dcasa_ferguson_sin_colchon and any(linea._dcasa_lleva_colchon() for linea in lineas):
            raise UserError(self.env._('Ferguson no lleva colchones: escoge «Retira en la tienda» o el envío a '
                                       'domicilio.'))
        if orden.currency_id.compare_amounts(monto, 0) <= 0:
            raise UserError(self.env._('El flete hasta Ferguson está en $0 en Ajustes › Sitio web: pídele a Gerencia '
                                       'que lo ponga antes de escoger Ferguson.'))
        orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
        orden.set_delivery_line(metodo, monto)
        return {'estado': 'ferguson', 'agregado': True, 'ferguson': True,
                'frase': self.env._('Lo retira en una sucursal de Ferguson: lleva el flete de la tienda a Ferguson '
                                    '(%s). Ferguson NO lo lleva a la casa y le cobra su parte al retirar.',
                                    f'${monto:,.2f}')}

    # ------------------------------------------------------------------
    # Quitar una línea
    # ------------------------------------------------------------------

    @api.model
    def za_quitar_linea(self, caso_id, linea_id, orden_id=None):
        """Quita una línea de la cotización del caso (un combo, entero con sus piezas; el envío, con su promoción)."""
        usuario = self._za_quien(escribe=True)
        return self._za_quitar_linea(caso_id, linea_id, orden_id, usuario)

    @api.private
    @api.model
    def _za_quitar_linea(self, caso_id, linea_id, orden_id, usuario, brian_accion=None):
        linea_id = _entero(linea_id, 'linea_id', minimo=1)
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario, brian_accion)
        caso._za_exigir_turno(usuario)
        env = caso.env
        linea = env['sale.order.line'].browse(linea_id).exists()
        if not linea:
            raise UserError(env._('Esa línea ya no existe.'))
        orden = linea.order_id
        if orden_id is not None and _entero(orden_id, 'orden_id', minimo=1) != orden.id:
            raise UserError(env._('Esa línea no es de esa cotización.'))
        orden = self._za_orden_del_caso(caso, orden.id, estados=ESTADOS_EDITABLES, de_la_zona=True)
        if linea.combo_item_id:
            raise UserError(env._('Esa línea es una pieza de un combo: quita el combo entero.'))
        if linea._dcasa_es_envio():
            linea = orden.order_line.filtered(lambda lin: lin._dcasa_es_envio())
        nombre = linea[:1].product_id.display_name or linea[:1].name
        linea.unlink()
        env['dcasa.za.evento']._anotar(
            caso, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
            env._('Quitó «%(producto)s» de la cotización %(numero)s.', producto=nombre, numero=orden.name), usuario,
            datos={'orden_id': orden.id})
        caso.invalidate_recordset()
        return caso._za_cotizacion_como_dict(orden)
