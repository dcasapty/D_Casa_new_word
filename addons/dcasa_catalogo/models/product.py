from odoo import api, fields, models
from odoo.addons.dcasa_base.disponibilidad import AGOTADO, DISPONIBLE, POCAS, etiqueta_existencias
from odoo.fields import Domain
from odoo.http import request

# Lo que lee el cliente en la ficha de la tienda (nunca el número de existencias).
TEXTOS_DISPONIBILIDAD = {DISPONIBLE: 'Disponible', POCAS: 'Quedan pocas', AGOTADO: 'Agotado'}
# Lo mismo para Google (datos estructurados de la ficha, website_dcasa/models/producto.py): la página y el JSON-LD
# tienen que decir lo mismo. «Quedan pocas» es LimitedAvailability; «Agotado», OutOfStock (como dice la ficha).
DISPONIBILIDAD_SCHEMA = {
    DISPONIBLE: 'https://schema.org/InStock',
    POCAS: 'https://schema.org/LimitedAvailability',
    AGOTADO: 'https://schema.org/OutOfStock',
}


def orden_de_variante(variante):
    """Clave para ordenar las variantes como las ordena la tienda: por el orden de sus atributos (Tamaño, Color) y de
    sus valores (Twin, Full, Queen, King), no como Odoo, que las ordena por código."""
    valores = variante.product_template_attribute_value_ids.sorted(
        lambda v: (v.attribute_id.sequence, v.attribute_id.id))
    return tuple(clave for v in valores for clave in (v.product_attribute_value_id.sequence,
                                                       v.product_attribute_value_id.id)) + (variante.id,)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    dcasa_medidas = fields.Char(
        string='Medidas',
        help='Tal como vienen impresas en la foto del proveedor, p. ej. «Ancho × Fondo × Alto: 80 × 40 × 120 cm». '
             'Se muestran en la ficha de la tienda.')
    dcasa_combo = fields.Char(
        string='Precio en combo o el par',
        help='Texto del Excel de precios, p. ej. «Combo con colchón $349.99» o «El par (-10%) $28.78». '
             'Se muestra en la ficha separado del precio.')
    # El «A la mano» de Odoo se calcula al vuelo y por eso la lista de productos no lo puede ordenar, agrupar ni sumar
    # por categoría. Este es el mismo número guardado en el producto: marketing ordena por mayor o menor stock, y
    # combinado con la categoría y el precio, elige qué empujar en una campaña. Se recalcula solo cuando cambia
    # una existencia (entrada, venta, ajuste) y vale 0 si el producto no controla inventario.
    dcasa_stock = fields.Float(
        string='Stock', compute='_compute_dcasa_stock', store=True, digits=(16, 0), aggregator='sum',
        help='Unidades en existencia (bodega y tienda) de todas sus medidas y colores. Se guarda en el producto para '
             'poder ordenar y filtrar la lista. Es el mismo número que «A la mano»; 0 si no controla inventario.')

    # Lista de Productos «Por variante» (aprobado por la dueña): el Stock de la fila suma todas las medidas y colores,
    # y 10 camas pueden ser 9 Queen y 1 King. Con el interruptor «Existencias: Por variante» encendido (dcasa_interfaz,
    # js/variantes_en_lista.js), la fila se abre en una subfila por variante con lo suyo. La pantalla lee este campo
    # solo con el interruptor encendido y para toda la página a la vez: unas pocas consultas, no una por producto.
    # Solo el personal lo lee (``groups``): al cliente nunca se le dice el número de existencias.
    # Brian lo dice con ``ver_existencias_por_variante`` (dcasa_brian).
    dcasa_existencias_variantes = fields.Json(
        string='Existencias por variante', compute='_compute_dcasa_existencias_variantes', groups='base.group_user',
        help='Una fila por variante (medida o color) de los productos que controlan inventario y tienen más de una: '
             'nombre de la variante, código, precio y unidades en existencia (las mismas que suma «Stock»).')

    # Apartado y libre para vender (pedido del dueño, 2026-12-18): un pedido confirmado (con abono o sin él) reserva lo
    # que hay en bodega; «Apartado» es esa reserva y «Libre para vender» lo que queda (Stock − Apartado). Lo que se
    # confirmó sin existencias no se puede reservar y no sale aquí: lo dice «Previsto». No se guardan (cambian con cada
    # reserva) y solo los lee el personal, como el resto de las existencias.
    dcasa_apartado = fields.Float(
        string='Apartado', compute='_compute_dcasa_apartado_libre', digits=(16, 0), groups='base.group_user',
        help='Unidades en bodega o tienda reservadas para pedidos confirmados (apartados, abonos y ventas por '
             'entregar) de todas sus medidas y colores. No se le pueden vender a otro cliente.')
    dcasa_libre = fields.Float(
        string='Libre para vender', compute='_compute_dcasa_apartado_libre', digits=(16, 0), groups='base.group_user',
        help='Stock menos Apartado: lo que de verdad se le puede vender a un cliente nuevo hoy.')

    @api.private
    def _dcasa_stock_y_reservado(self, variantes):
        """``{id de variante: (existencias, reservado)}`` de las ubicaciones internas, de una vez para todas."""
        return {
            producto.id: (cantidad, reservado)
            for producto, cantidad, reservado in self.env['stock.quant'].sudo()._read_group(
                [('product_id', 'in', variantes.ids), ('location_id.usage', '=', 'internal')],
                ['product_id'], ['quantity:sum', 'reserved_quantity:sum'])}

    def _compute_dcasa_apartado_libre(self):
        controlados = self.filtered('is_storable')
        (self - controlados).update({'dcasa_apartado': 0.0, 'dcasa_libre': 0.0})
        if not controlados:
            return
        cuentas = self._dcasa_stock_y_reservado(controlados.with_context(active_test=False).product_variant_ids)
        for plantilla in controlados:
            filas = [cuentas.get(v.id, (0.0, 0.0)) for v in plantilla.product_variant_ids]
            stock = sum(f[0] for f in filas)
            apartado = sum(f[1] for f in filas)
            plantilla.dcasa_apartado = apartado
            plantilla.dcasa_libre = stock - apartado

    @api.depends('is_storable', 'product_variant_ids.active', 'product_variant_ids.stock_quant_ids.quantity',
                 'product_variant_ids.stock_quant_ids.location_id.usage')
    def _compute_dcasa_stock(self):
        controlados = self.filtered('is_storable')
        (self - controlados).dcasa_stock = 0.0
        if not controlados:
            return
        # Sin contexto ni usuario: lo que dice la existencia real, no lo que una pantalla filtró (bodega o ubicación).
        por_variante = {
            producto.id: cantidad
            for producto, cantidad in self.env['stock.quant'].sudo()._read_group(
                [('product_id.product_tmpl_id', 'in', controlados.ids), ('location_id.usage', '=', 'internal')],
                ['product_id'], ['quantity:sum'])}
        for plantilla in controlados:
            plantilla.dcasa_stock = sum(
                por_variante.get(variante.id, 0.0) for variante in plantilla.product_variant_ids)

    # «A la mano» y «Previsto» cambian con el almacén o la ubicación de la pantalla, como en Odoo.
    @api.depends_context('uid', 'allowed_company_ids', 'warehouse_id', 'location')
    def _compute_dcasa_existencias_variantes(self):
        filas = self._dcasa_existencias_por_variante()
        for plantilla in self:
            plantilla.dcasa_existencias_variantes = filas.get(plantilla.id, False)

    def _dcasa_existencias_por_variante(self):
        """``{id de la plantilla: [fila por variante]}`` de las que controlan inventario y tienen dos variantes o más.

        Cada fila: ``id``, ``nombre`` (solo lo que la distingue: «Queen», «King, Negro»), ``codigo``, ``barras``,
        ``precio`` (el de la variante, con el extra de su medida), ``stock`` (lo mismo que suma ``dcasa_stock``: todas
        las bodegas, sin el filtro de la pantalla), ``apartado`` (lo reservado para pedidos confirmados) y ``libre``
        (stock − apartado) y, para quien ve inventario, ``a_la_mano`` y ``previsto`` como las
        columnas de Odoo. Las variantes en el orden de la tienda (``orden_de_variante``: Twin, Full, Queen, King), no
        por código. Todo de una vez para el conjunto: una lectura de existencias y una de cantidades de Odoo, sin
        importar cuántos productos sean.
        """
        con_variantes = self.filtered(lambda p: p.is_storable and p.product_variant_count > 1)
        if not con_variantes:
            return {}
        variantes = con_variantes.product_variant_ids
        cuentas = self._dcasa_stock_y_reservado(variantes)
        # «A la mano» y «Previsto» como los calcula Odoo (con el almacén de la pantalla, si lo hay), de una vez para
        # todas las variantes; solo para quien ve esas columnas (grupo de inventario).
        ve_inventario = self.env.user.has_group('stock.group_stock_user')
        cantidades = {
            fila['id']: fila for fila in variantes.read(['qty_available', 'virtual_available'])
        } if ve_inventario else {}
        resultado = {}
        for plantilla in con_variantes:
            filas = []
            for variante in plantilla.product_variant_ids.sorted(orden_de_variante):
                fila = {
                    'id': variante.id,
                    'nombre': variante.product_template_attribute_value_ids._get_combination_name()
                    or variante.display_name,
                    'codigo': variante.default_code or '',
                    'barras': variante.barcode or '',
                    'precio': variante.lst_price,
                    'stock': cuentas.get(variante.id, (0.0, 0.0))[0],
                    'apartado': cuentas.get(variante.id, (0.0, 0.0))[1],
                }
                fila['libre'] = fila['stock'] - fila['apartado']
                if variante.id in cantidades:
                    fila['a_la_mano'] = cantidades[variante.id]['qty_available']
                    fila['previsto'] = cantidades[variante.id]['virtual_available']
                filas.append(fila)
            resultado[plantilla.id] = filas
        return resultado

    def _dcasa_disponibilidad(self, variante=None):
        """``disponible`` / ``pocas`` / ``agotado`` de este producto (o de una de sus medidas) para el cliente.

        Lo que dicen Juan y la ficha de la tienda: la regla de ``dcasa_base/disponibilidad.py`` con las unidades
        libres (en existencia menos lo reservado) de la medida elegida o, sin medida, de todas; el umbral de «pocas»
        es el del producto (5 si no se cambió). Nunca el número.
        """
        self.ensure_one()
        plantilla = self.sudo()
        if not plantilla.is_storable:
            return etiqueta_existencias(0, controla_inventario=False)
        variantes = variante.sudo() if variante else plantilla.product_variant_ids
        libres = sum(max(v.free_qty, 0.0) for v in variantes)
        return etiqueta_existencias(libres, umbral=plantilla.available_threshold)

    def _dcasa_disponibilidad_ficha(self, variante=None):
        """Lo que pinta la ficha de la tienda: ``{'estado': 'pocas', 'texto': 'Quedan pocas'}``."""
        estado = self._dcasa_disponibilidad(variante or None)
        return {'estado': estado, 'texto': TEXTOS_DISPONIBILIDAD[estado]}

    def _get_additionnal_combination_info(self, product_or_template, quantity, uom, date, website):
        """Al cambiar de medida (y al abrir la ficha) el JavaScript de Odoo pide esta información: lleva la etiqueta
        de la medida elegida y ``disponibilidad.js`` la repinta. Solo en ese pedido de la ficha (el que marca
        ``website_sale_stock``): el catálogo de Meta y Black Weekend usan esta misma función por cada variante y no
        necesitan contar existencias."""
        info = super()._get_additionnal_combination_info(product_or_template, quantity, uom, date, website)
        if website and self.env.context.get('website_sale_stock_get_quantity'):
            variante = product_or_template if product_or_template.is_product_variant else None
            plantilla = variante.product_tmpl_id if variante else product_or_template
            ficha = plantilla._dcasa_disponibilidad_ficha(variante)
            info.update(dcasa_disponibilidad=ficha['estado'], dcasa_disponibilidad_texto=ficha['texto'])
            if info.get('is_storable'):
                # Lo que está en cero no se vende en la web (2027-01-02): con esto el JavaScript de Odoo quita el botón
                # y no deja pedir más de lo que queda. El servidor lo revisa otra vez (``apartados.py``).
                info['allow_out_of_stock_order'] = False
                if variante:
                    info['cart_qty'] = variante.sudo().uom_id._compute_quantity(
                        request.cart._get_cart_qty(variante.id), to_unit=uom) if request else 0.0
        return info


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _dcasa_disponibilidad_schema(self):
        """La disponibilidad de esta variante para Google: la misma regla y las mismas unidades libres que la ficha
        (``_dcasa_disponibilidad``). Solo se publica con el ajuste «Decirle a Google si hay existencias»."""
        self.ensure_one()
        return DISPONIBILIDAD_SCHEMA[self.product_tmpl_id._dcasa_disponibilidad(self)]

    @api.model
    def _search_display_name(self, operator, value):
        """«colchón queen» encuentra el colchón en tamaño Queen: cada palabra puede estar en el
        nombre, la referencia o el tamaño (en Odoo, la frase entera tenía que estar en el nombre)."""
        palabras = value.split() if operator == 'ilike' and isinstance(value, str) else []
        if len(palabras) < 2:
            return super()._search_display_name(operator, value)
        buscar = super()._search_display_name
        return Domain.AND([
            Domain.OR([
                buscar('ilike', palabra),
                [('product_template_attribute_value_ids.name', 'ilike', palabra)],
            ])
            for palabra in palabras
        ])
