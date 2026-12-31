"""Las herramientas MCP del CIERRE de ventas de la Zona de Ataque (``POST /brian/mcp``).

Son la cara MCP de la API del cierre (``cotizacion_api.py``, ``cierre_api.py``, ``comprobante.py``): NO duplican lógica;
cada una llama al método ``_za_*`` que ya tiene su rol, el candado de turno, el botón rojo, el tope de descuento de la
Zona, los frenos del QR, la guardia de salida y el libro, y le pasa la acción de Brian para que quede ligada a cada
asiento. Lo de la Zona (``herramientas_za.py``) dice quién las ve y cómo corren; aquí solo se suman los nombres a esa
lista (``_za_herramientas``) y se anotan en las dos listas de bloqueos de los agentes (``agentes_za.py``):

* ``cotizar`` cae bajo «el precio sale del catálogo» y «el descuento no pasa del tope de la Zona»;
* todas las que cotizan o mandan algo a un cliente caen bajo «el cliente tiene que tener un caso ABIERTO».

Lo que un agente NO tiene (decisión de la dueña, 2026-12-06): ``confirmar_venta`` y ``registrar_pago`` siguen cerrados
siempre, no hay ``cerrar_venta`` (la venta vuelve sola al panel cuando Caja confirma el pago) y el comprobante lo valida
solo Caja: el agente únicamente PROPONE («cuadra» o «no cuadra»). Un comprobante nunca se le muestra: ni su imagen, ni
su texto.

Lo que se le devuelve a un agente (a la persona y a Juan, no): las existencias como etiqueta (disponible, pocas,
agotado), nunca el número libre ni los avisos que lo dicen. Lo demás de la cotización, igual que lo ve la persona.
"""
import re

from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models.brian_conversaciones import texto_ajeno

from .caso_api import _entero
from .cierre_api import FORMAS_DE_PAGO, MAX_COMPROBANTES, MAX_FACTURA_TEXTO
from .cotizacion_api import LIMITE_PRODUCTOS, MAX_LINEAS, MAX_NOTA, NOMBRES_DE_ESTADO
from .herramientas_za import GRUPOS_ZONA, PARAM_CASO

HERRAMIENTAS_DEL_CIERRE = frozenset({
    'buscar_productos_za', 'cotizar', 'quitar_linea_cotizacion_za', 'enviar_cotizacion_por_qr', 'enviar_foto_por_qr',
    'enviar_pago_por_qr', 'enviar_factura_por_qr', 'proponer_comprobante', 'comprobantes_pendientes',
})
# De ellas, las que cotizan o mandan algo a un cliente: el cliente tiene que tener un caso abierto.
HERRAMIENTAS_DEL_CIERRE_CON_CLIENTE = frozenset({
    'cotizar', 'quitar_linea_cotizacion_za', 'enviar_cotizacion_por_qr', 'enviar_foto_por_qr', 'enviar_pago_por_qr',
    'enviar_factura_por_qr', 'proponer_comprobante',
})
POR_OMISION_COMPROBANTES = 50
MAX_VENTAS_EN_EL_CASO = 5
ESTADOS_PARA_MIRAR = ('draft', 'sent', 'sale')
# Las claves de un producto que se le devuelven a un agente: nada de existencias en número, ni la referencia del
# proveedor, ni las miniaturas.
CLAVES_QUE_NO_SE_DAN_DEL_PRODUCTO = frozenset({'existencias', 'unidades_reales', 'referencia', 'miniatura'})
AVISO_DE_PRECIOS = ('Los precios son sin ITBMS: el 7 % se suma en el total. De las existencias solo se dice la '
                    'etiqueta (disponible, pocas o agotado): el número no se da.')

# La misma regla de la pantalla (``caso._za_oficial_para_escribir``): el nombre «_por_qr» es de antes del 2026-12-17.
POR_DONDE_SALE = ('Sale solo por donde toca, igual que en la pantalla: por el WhatsApp OFICIAL si el cliente escribió '
                  'ahí después de entrar a la Zona y su ventana de 24 horas está abierta (aunque el QR esté '
                  'desconectado); si no, por el WhatsApp de seguimiento (el QR). «canal» dice por cuál salió.')

PARAM_ORDEN = {'type': 'integer', 'description': 'El «id» de la cotización o de la venta (el que traen ver_caso y '
                                                 'cotizar).'}
PARAM_TEXTO_DEL_ENVIO = {'type': 'string', 'description': 'Opcional: el mensaje que acompaña lo que se manda (tuteo, '
                                                          'claro, sin inventar precios, plazos ni existencias). Sin '
                                                          'él, sale uno corto de fábrica.'}
PARAM_LINEAS = {
    'type': 'array', 'minItems': 1, 'maxItems': MAX_LINEAS,
    'description': 'La lista COMPLETA de productos que debe quedar en la cotización (lo que había se reemplaza). El '
                   'precio sale del catálogo: no se pone. «descuento_pct» no pasa del tope de la Zona (mira '
                   'pausa_de_la_zona) y por omisión no hay descuento.',
    'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['producto_id'],
        'properties': {
            'producto_id': {'type': 'integer', 'description': 'El «producto_id» de buscar_productos_za (el de la '
                                                              'variante: tamaño o color).'},
            'cantidad': {'type': 'integer', 'description': 'Cuántas unidades, de 1 a 999. Por defecto 1.'},
            'descuento_pct': {'type': 'number', 'description': 'Opcional: descuento en %, dentro del tope de la Zona.'},
            'elecciones': {'type': 'object', 'description': 'Solo en un combo que pide escoger una pieza: '
                                                            '{id del grupo: id del producto}.'},
        }},
}
PARAM_ENVIO = {
    'type': 'object', 'additionalProperties': False,
    'description': 'Opcional: el envío, con la calculadora de envíos. {"lugar": "Villa Lucre"}, {"lugar_id": 5} o '
                   '{"quitar": true}. Si el lugar no está claro, la cotización se guarda igual y te dice qué falta.',
    'properties': {'lugar': {'type': 'string'}, 'lugar_id': {'type': 'integer'}, 'quitar': {'type': 'boolean'}},
}


class BrianHerramientasZonaCierre(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.private
    @api.model
    def _za_herramientas(self):
        """Los nombres de la Zona más los del cierre (los que ve el agente de la Zona y corren «como agente»)."""
        return super()._za_herramientas() | HERRAMIENTAS_DEL_CIERRE

    @api.model
    def _za_para_cerrar(self, caso_id):
        """Lo que piden todas las que cotizan o mandan algo: ``(API de la Zona, quien llama, el caso ABIERTO, la
        acción de Brian)``. El rol se vuelve a mirar aquí (el de la herramienta ya filtró quién la ve) y un agente nunca
        trabaja con un caso que no esté abierto."""
        Caso = self.env['dcasa.za.caso']
        usuario = Caso._za_quien()
        return Caso, usuario, self._za_caso_para_herramienta(caso_id, abierto=True), self._za_accion_de_brian()

    # ------------------------------------------------------------------
    # Lo que se le devuelve a un agente (sin existencias en número)
    # ------------------------------------------------------------------

    @api.model
    def _za_producto_para(self, fila):
        """Un producto de la búsqueda. Para todos, ``id`` pasa a ``plantilla_id`` (para que no se confunda con el
        ``producto_id`` de la variante, que es el que llevan cotizar y enviar_foto_por_qr). Un agente no recibe las
        existencias en número (solo la etiqueta ``disponibilidad``), ni la referencia del proveedor."""
        agente = self._za_es_agente()
        salida = {('plantilla_id' if clave == 'id' else clave): valor for clave, valor in fila.items()
                  if not (agente and clave in CLAVES_QUE_NO_SE_DAN_DEL_PRODUCTO)}
        salida['variantes'] = [{clave: valor for clave, valor in variante.items()
                                if not (agente and clave in CLAVES_QUE_NO_SE_DAN_DEL_PRODUCTO)}
                               for variante in fila.get('variantes') or []]
        return salida

    @api.model
    def _za_cotizacion_para(self, datos):
        """La cotización como se la devuelve ``cotizar`` o ``quitar_linea_cotizacion_za``. A un agente, sin las
        existencias en número: cada línea lleva su etiqueta (``disponibilidad``) y el aviso de «no alcanza» se dice sin
        decir cuántas hay (los avisos de la API traen el número: se cambian por los de aquí)."""
        if not self._za_es_agente():
            return datos
        lineas, no_alcanzan = [], []
        for fila in datos['lineas']:
            libres = fila.get('existencias')
            if libres is not None and not fila.get('es_pieza') and fila['cantidad'] > libres:
                no_alcanzan.append(fila['producto'])
            lineas.append({clave: valor for clave, valor in fila.items()
                           if clave not in CLAVES_QUE_NO_SE_DAN_DEL_PRODUCTO})
        # Un aviso con una cifra (el de las existencias) no pasa; los demás son frases sin números.
        avisos = [aviso for aviso in datos['avisos'] if not re.search(r'\d', aviso)]
        avisos += [f'De «{producto}» pides más de lo que hay libre: confírmalo con una persona antes de prometer '
                   f'entrega.' for producto in no_alcanzan]
        return {**datos, 'lineas': lineas, 'avisos': avisos}

    @api.model
    def _za_comprobante_para(self, fila):
        """Un comprobante como lo ve un agente: lo que hace falta para proponer y nada más (sin imagen, sin adjuntos y
        sin el texto del mensaje del cliente). Solo salen las claves de aquí: lo que se agregue a la ficha no se
        cuela."""
        return {
            'comprobante_id': fila['id'], 'caso_id': fila['caso_id'],
            'cliente': texto_ajeno(fila['cliente']['nombre'], 60) or '(sin nombre)',
            'venta': {'id': fila['orden']['id'], 'numero': fila['orden']['numero'], 'total': fila['orden']['total']},
            'factura': {'id': fila['factura']['id'], 'numero': fila['factura']['numero']} if fila['factura'] else None,
            'monto_esperado': fila['monto_esperado'], 'forma': fila['forma'], 'estado': fila['estado'],
            'estado_nombre': fila['estado_nombre'],
            'motivo_de_rechazo': texto_ajeno(fila['motivo_rechazo'], 200) or None,
            'mandado_en': fila['mandado_en'], 'mandado_por': fila['mandado_por'] or None,
            'resuelto_por': fila['resuelto_por'] or None, 'resuelto_en': fila['resuelto_en'],
            'propuesta': fila['propuesta'], 'propuesta_nota': texto_ajeno(fila['propuesta_nota'], 200) or None,
            'propuesta_por': fila['propuesta_por'] or None,
        }

    @api.model
    def _za_extras_del_caso(self, caso):
        """Lo que ``ver_caso`` suma en el cierre: las ventas y las facturas del cliente que se pueden mandar (los «id»
        que piden ``enviar_pago_por_qr`` y ``enviar_factura_por_qr``)."""
        extras = super()._za_extras_del_caso(caso)
        caso = caso.sudo()
        cliente = caso.partner_id.commercial_partner_id
        Orden = self.env['sale.order'].sudo()
        ordenes = (Orden.search([('partner_id', 'child_of', cliente.id), ('state', 'in', ESTADOS_PARA_MIRAR)],
                                order='id desc', limit=20)
                   | Orden.search([('dcasa_za_caso_id', '=', caso.id), ('state', 'in', ESTADOS_PARA_MIRAR)]))
        # Las que son de otro caso de la Zona no se tocan.
        ordenes = ordenes.filtered(lambda o: not o.dcasa_za_caso_id or o.dcasa_za_caso_id == caso)
        facturas = self.env['account.move'].sudo().search([
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
            ('commercial_partner_id', '=', cliente.id)], order='id desc', limit=MAX_VENTAS_EN_EL_CASO)
        extras['ventas'] = [{
            'id': o.id, 'numero': o.name, 'estado': NOMBRES_DE_ESTADO.get(o.state, o.state),
            'total': round(o.amount_total, 2), 'vence': o.validity_date and o.validity_date.isoformat() or None,
            'es_de_la_zona': bool(o.dcasa_za_caso_id)}
            for o in ordenes.sorted('id', reverse=True)[:MAX_VENTAS_EN_EL_CASO]]
        extras['facturas'] = [{
            'id': f.id, 'numero': f.name, 'total': round(f.amount_total, 2), 'pendiente': round(f.amount_residual, 2),
            'estado_de_pago': f.payment_state} for f in facturas]
        return extras

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------

    @herramienta(
        nombre='buscar_productos_za',
        descripcion='Busca productos para cotizarle a un cliente de la cola: por nombre, código, categoría, tamaño o '
                    'color (también lo que se vende sin estar publicado en la tienda). Cada producto trae su '
                    '«producto_id» (el de la variante; si tiene varias medidas, cada una trae el suyo en «variantes»), '
                    'el precio «+ ITBMS» y la disponibilidad: disponible, pocas o agotado. El número de existencias NO '
                    'se da: dilo así al cliente y nunca inventes uno.',
        parametros={
            'texto': {'type': 'string', 'description': 'Qué busca: «cama queen», «colchón 2 plazas», un código…'},
            'limite': {'type': 'integer', 'description': f'Cuántos, de 1 a 40. Por defecto {LIMITE_PRODUCTOS}.'},
        },
        requeridos=['texto'],
        nivel='lectura', categoria='catalogo', grupos=GRUPOS_ZONA, agentes=True,
        ejemplos=['¿qué camas queen tenemos? → texto="cama queen"', 'el sofá de código SOF-001 → texto="SOF-001"'],
    )
    def _h_buscar_productos_za(self, texto, limite=LIMITE_PRODUCTOS):
        busqueda = self.env['dcasa.za.caso'].za_buscar_productos(texto, limite)
        agente = self._za_es_agente()
        return {
            'encontrados': busqueda['encontrados'], 'mostrados': busqueda['mostrados'],
            'productos': [self._za_producto_para(fila) for fila in busqueda['productos']],
            'aviso': AVISO_DE_PRECIOS if agente else busqueda['aviso'],
            'siguiente': 'Para cotizar: cotizar con el «producto_id» de cada uno (o el de su variante). Para mandar '
                         'sus fotos: enviar_foto_por_qr con ese mismo «producto_id».',
        }

    @herramienta(
        nombre='comprobantes_pendientes',
        descripcion='Los comprobantes de pago que ya se mandaron a Caja y esperan que Caja los valide, de los clientes '
                    'de la cola: de qué venta son, cuánto se espera y si ya hay una propuesta. NUNCA trae la imagen '
                    'del comprobante ni su texto. Solo Caja valida o rechaza; tú puedes proponer con '
                    'proponer_comprobante.',
        parametros={'limite': {'type': 'integer', 'description': f'Cuántos, de 1 a {MAX_COMPROBANTES}. Por defecto '
                                                                 f'{POR_OMISION_COMPROBANTES}.'}},
        nivel='lectura', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True,
        ejemplos=['¿qué pagos están por validar? → sin parámetros'],
    )
    def _h_comprobantes_pendientes(self, limite=POR_OMISION_COMPROBANTES):
        if isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= MAX_COMPROBANTES:
            raise BrianError(f'«limite» va de 1 a {MAX_COMPROBANTES}.')
        filas = self.env['dcasa.za.caso'].za_comprobantes('pendiente', MAX_COMPROBANTES)['comprobantes']
        if self._za_es_agente():   # un agente solo ve los de los clientes de la cola (casos abiertos)
            casos = self.env['dcasa.za.caso'].sudo().browse({fila['caso_id'] for fila in filas})
            abiertos = set(casos.filtered('abierto').ids)
            filas = [fila for fila in filas if fila['caso_id'] in abiertos]
        return {
            'total': len(filas), 'mostrados': min(len(filas), limite),
            'comprobantes': [self._za_comprobante_para(fila) for fila in filas[:limite]],
            'nota': 'Sin imagen ni texto del cliente. Solo Caja valida o rechaza; tú solo propones.',
        }

    # ------------------------------------------------------------------
    # Cotizar
    # ------------------------------------------------------------------

    @herramienta(
        nombre='cotizar',
        descripcion='Arma (o actualiza) la cotización de borrador de un cliente de la cola con productos del catálogo: '
                    'el PRECIO sale del catálogo, nunca se pone a mano, y el descuento no pasa del tope de la Zona '
                    '(pausa_de_la_zona lo dice; sin tope autorizado no hay descuento). «lineas» es la lista COMPLETA '
                    'que debe quedar; cotizar otra vez actualiza la misma cotización. Con «envio» suma el envío de la '
                    'calculadora. Devuelve las líneas con su «linea_id», los totales con ITBMS y los avisos. No la '
                    'manda: para eso, enviar_cotizacion_por_qr.',
        parametros={
            'caso_id': PARAM_CASO, 'lineas': PARAM_LINEAS, 'envio': PARAM_ENVIO,
            'nota': {'type': 'string', 'description': f'Opcional: una nota interna para la persona (hasta {MAX_NOTA} '
                                                      'letras). No la ve el cliente.'},
            'orden_id': {'type': 'integer', 'description': 'Opcional: actualizar ESTA cotización de la Zona en vez de '
                                                           'la última sin confirmar del caso.'},
        },
        requeridos=['caso_id', 'lineas'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        ejemplos=['cotízale una cama queen y un colchón → caso_id=12, lineas=[{producto_id: 77, cantidad: 1}, '
                  '{producto_id: 90, cantidad: 1}]',
                  'con envío a Villa Lucre → envio={"lugar": "Villa Lucre"}'],
    )
    def _h_cotizar(self, caso_id, lineas, envio=None, nota=None, orden_id=None):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        datos = Caso._za_cotizar(caso.id, lineas, envio, nota, orden_id, usuario, brian_accion=accion)
        return {**self._za_cotizacion_para(datos), 'caso_id': caso.id,
                'siguiente': 'Para mandársela al cliente: enviar_cotizacion_por_qr. Para cambiarla, vuelve a cotizar '
                             'con la lista completa o quita una línea con quitar_linea_cotizacion_za.'}

    @herramienta(
        nombre='quitar_linea_cotizacion_za',
        descripcion='Quita una línea de la cotización de la Zona de un cliente de la cola (un combo se quita entero, '
                    'con sus piezas; el envío, con su promoción). El «linea_id» es el que trae cotizar. Solo en '
                    'cotizaciones de borrador o enviadas, que haya armado la Zona para ese cliente.',
        parametros={'caso_id': PARAM_CASO,
                    'linea_id': {'type': 'integer', 'description': 'El «linea_id» de la línea (lo trae cotizar).'},
                    'orden_id': {'type': 'integer', 'description': 'Opcional: la cotización de la que es la línea.'}},
        requeridos=['caso_id', 'linea_id'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        ejemplos=['quítale el colchón → caso_id=12, linea_id=345'],
    )
    def _h_quitar_linea_cotizacion_za(self, caso_id, linea_id, orden_id=None):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        datos = Caso._za_quitar_linea(caso.id, linea_id, orden_id, usuario, brian_accion=accion)
        return {**self._za_cotizacion_para(datos), 'caso_id': caso.id}

    # ------------------------------------------------------------------
    # Mandar por el chat del cliente, el oficial o el QR (con todos los frenos del núcleo)
    # ------------------------------------------------------------------

    @herramienta(
        nombre='enviar_cotizacion_por_qr',
        descripcion='Le manda al cliente de la cola su cotización en PDF. ' + POR_DONDE_SALE + ' Sin '
                    '«orden_id» manda la cotización abierta del caso. Firma con el nombre de la '
                    'vendedora de origen y pasa por todos los frenos: el botón rojo, el turno de otra persona, «No '
                    'contactar», un solo intento por cliente, la guardia de salida y no sale dos veces. La pasa a '
                    '«enviada» y sube el caso a «cotizado».',
        parametros={'caso_id': PARAM_CASO,
                    'orden_id': {'type': 'integer', 'description': 'Opcional: otra cotización del cliente (por '
                                                                   'omisión, la abierta del caso).'},
                    'texto': PARAM_TEXTO_DEL_ENVIO},
        requeridos=['caso_id'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        confirma=True,   # sale por el QR: COMMIT por dentro, sin savepoint (ver ``@herramienta``)
        ejemplos=['mándale la cotización → caso_id=12'],
    )
    def _h_enviar_cotizacion_por_qr(self, caso_id, orden_id=None, texto=None):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        resultado = Caso._za_enviar_cotizacion(caso.id, orden_id, texto, usuario, brian_accion=accion)
        return {**self._za_resultado_del_envio(caso, resultado), 'cotizacion': resultado['orden']}

    @herramienta(
        nombre='enviar_foto_por_qr',
        descripcion='Le manda al cliente de la cola las fotos de un producto publicado en la tienda, con su '
                    'pie: nombre, precio «+ ITBMS», medidas y enlace. ' + POR_DONDE_SALE + ' Pasa por todos los '
                    'frenos y no sale dos veces. Usa el «producto_id» de '
                    'buscar_productos_za (el mismo de cotizar).',
        parametros={'caso_id': PARAM_CASO,
                    'producto_id': {'type': 'integer', 'description': 'El «producto_id» de buscar_productos_za.'},
                    'fotos': {'type': 'array', 'maxItems': 5, 'items': {'type': 'string'},
                              'description': 'Opcional: cuáles fotos; por omisión, la principal («principal»). Hasta '
                                             '5.'},
                    'texto': {'type': 'string', 'description': 'Opcional: tu propio pie de foto. Sin él sale el de '
                                                               'fábrica (con el precio del catálogo).'}},
        requeridos=['caso_id', 'producto_id'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        confirma=True,   # sale por el QR: COMMIT por dentro, sin savepoint (ver ``@herramienta``)
        ejemplos=['mándale la foto de la cama → caso_id=12, producto_id=77'],
    )
    def _h_enviar_foto_por_qr(self, caso_id, producto_id, fotos=None, texto=None):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        # El «producto_id» de las herramientas es el de la variante; las fotos son del producto (su plantilla).
        variante = self.env['product.product'].sudo().browse(_entero(producto_id, 'producto_id', minimo=1)).exists()
        if not variante:
            raise BrianError('Ese producto ya no existe: búscalo otra vez con buscar_productos_za.')
        resultado = Caso._za_enviar_foto_catalogo(
            caso.id, variante.product_tmpl_id.id, fotos, texto, usuario, brian_accion=accion)
        return {**self._za_resultado_del_envio(caso, resultado), 'producto_id': variante.id}

    @herramienta(
        nombre='enviar_pago_por_qr',
        descripcion='Le dice al cliente de la cola cómo pagar su cotización o venta, solo con lo que ya existe en '
                    'el sistema: «web» (enlace de pago: '
                    'paga el total sin iniciar sesión), «tarjeta» o «yappy» (solo si están habilitadas) o «abono» (el '
                    'primer abono de la mitad). Con «web», si faltan datos (nombre, cédula, correo o dirección) los '
                    "pone el cliente en ese mismo enlace. D'CASA ya no recibe transferencias. No "
                    'inventa datos ni montos: si una forma no '
                    'está habilitada, te lo dice. NO confirma ningún pago: el cliente manda su comprobante y lo valida '
                    'Caja. ' + POR_DONDE_SALE,
        parametros={'caso_id': PARAM_CASO, 'orden_id': PARAM_ORDEN,
                    'como': {'type': 'string', 'enum': list(FORMAS_DE_PAGO), 'description': 'La forma de pago.'}},
        requeridos=['caso_id', 'orden_id', 'como'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        confirma=True,   # sale por el QR: COMMIT por dentro, sin savepoint (ver ``@herramienta``)
        ejemplos=['dile cómo pagar en abonos → caso_id=12, orden_id=88, como=abono'],
    )
    def _h_enviar_pago_por_qr(self, caso_id, orden_id, como):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        resultado = Caso._za_enviar_pago(caso.id, orden_id, como, usuario, brian_accion=accion)
        return {**self._za_resultado_del_envio(caso, resultado), 'venta': resultado['orden'], 'como': resultado['como'],
                'completa_el_cliente': resultado.get('completa_cliente') or [],
                'nota_del_pago': 'Cuando el cliente mande su comprobante, una persona se lo pasa a Caja: tú no '
                                 'confirmas pagos.'}

    @herramienta(
        nombre='enviar_factura_por_qr',
        descripcion='Le manda al cliente de la cola su factura ya publicada en PDF. ' + POR_DONDE_SALE + ' La '
                    'factura tiene que ser de ese cliente y estar publicada (el «id» '
                    'sale en las «facturas» de ver_caso). Pasa por todos los frenos y no sale dos veces.',
        parametros={'caso_id': PARAM_CASO,
                    'factura_id': {'type': 'integer', 'description': 'El «id» de la factura (lo trae ver_caso).'},
                    'texto': {'type': 'string', 'description': f'Opcional: el mensaje que la acompaña (hasta '
                                                               f'{MAX_FACTURA_TEXTO} letras). Sin él, el de fábrica.'}},
        requeridos=['caso_id', 'factura_id'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        confirma=True,   # sale por el QR: COMMIT por dentro, sin savepoint (ver ``@herramienta``)
        ejemplos=['mándale la factura → caso_id=12, factura_id=410'],
    )
    def _h_enviar_factura_por_qr(self, caso_id, factura_id, texto=None):
        Caso, usuario, caso, accion = self._za_para_cerrar(caso_id)
        resultado = Caso._za_enviar_factura(caso.id, factura_id, texto, usuario, brian_accion=accion)
        return {**self._za_resultado_del_envio(caso, resultado), 'factura': resultado['factura']}

    # ------------------------------------------------------------------
    # El comprobante: el agente solo propone
    # ------------------------------------------------------------------

    @herramienta(
        nombre='proponer_comprobante',
        descripcion='Propone si un comprobante de pago que está por validar «cuadra» o no con lo esperado, con una '
                    'nota corta para Caja. Es solo una propuesta: NO valida, NO registra el pago y NO se lo manda '
                    'a Caja (eso lo hace una persona y la validación es solo de Caja). Los comprobantes salen en '
                    'comprobantes_pendientes (sin imagen).',
        parametros={'comprobante_id': {'type': 'integer', 'description': 'El «comprobante_id» de '
                                                                         'comprobantes_pendientes.'},
                    'cuadra': {'type': 'boolean', 'description': 'true si cuadra con lo esperado; false si no.'},
                    'nota': {'type': 'string', 'description': f'Opcional: por qué (hasta {MAX_NOTA} letras).'}},
        requeridos=['comprobante_id', 'cuadra'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        ejemplos=['el monto coincide con lo esperado → comprobante_id=9, cuadra=true, nota="Coincide con la factura"'],
    )
    def _h_proponer_comprobante(self, comprobante_id, cuadra, nota=None):
        Caso = self.env['dcasa.za.caso']
        usuario = Caso._za_quien()
        comprobante = self.env['dcasa.za.comprobante'].sudo().browse(
            _entero(comprobante_id, 'comprobante_id', minimo=1)).exists()
        if not comprobante:
            raise BrianError('Ese comprobante ya no existe.')
        self._za_caso_para_herramienta(comprobante.caso_id.id)   # un agente solo propone los de la cola
        resultado = Caso._za_proponer_comprobante(
            comprobante.id, cuadra, nota, usuario, brian_accion=self._za_accion_de_brian())
        return {'mensaje': 'Anotada tu propuesta. Caja es quien valida o rechaza el comprobante: tú no confirmas '
                           'pagos.',
                'comprobante': self._za_comprobante_para(resultado['comprobante'])}


class BrianAgentesZonaCierre(models.AbstractModel):
    """Las herramientas del cierre caen bajo los mismos bloqueos de la Zona (``agentes_za.py``)."""
    _inherit = 'brian.agentes'

    @api.private
    @api.model
    def _za_herramientas_de_cotizacion(self):
        return super()._za_herramientas_de_cotizacion() | {'cotizar'}

    @api.private
    @api.model
    def _za_herramientas_con_cliente(self):
        return super()._za_herramientas_con_cliente() | HERRAMIENTAS_DEL_CIERRE_CON_CLIENTE
