import logging
from urllib.parse import urlencode

from odoo import http
from odoo.addons.account.controllers.terms import TermsController
from odoo.addons.dcasa_base.models.codigo_publico import normalizar_codigo_publico
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.addons.dcasa_contactos.models.res_partner import DATOS, SIN_DUPLICADOS
from odoo.addons.website.controllers.main import Website
from odoo.addons.website_dcasa.models.black_weekend import RUTA as RUTA_BLACK_WEEKEND
from odoo.addons.website_dcasa.models.black_weekend import RUTA_PROMOCIONES
from odoo.addons.website_dcasa.models.website import LATITUD, LONGITUD
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.fields import Domain
from odoo.http import request

_logger = logging.getLogger(__name__)

# Ajustes › Sitio web › «Comprar como invitado con un dato ya registrado» ('si' / 'no'; sin parámetro, 'si').
PARAMETRO_INVITADO = 'website_dcasa.invitado_con_dato_registrado'

# Nombre de la tienda en las migas de los datos estructurados (Odoo escribe «All Products»
# en duro, sin traducir). Igual que la miga visible de la ficha.
MIGA_TIENDA = 'Todos los productos'

# Páginas legales: el cuerpo es una plantilla propia (views/legal_templates.xml); título y
# descripción, aquí.
PAGINAS_LEGALES = {
    '/privacidad': {
        'titulo': 'Política de privacidad',
        'descripcion': "Qué datos guarda D'CASA Panamá, para qué los usa, con quién los comparte "
                       '(incluida la inteligencia artificial) y cómo ejercer tus derechos.',
        'actualizado': '5 de diciembre de 2026',  # sección de Meta (píxel y ventas); la fecha solo avanza
        'cuerpo': 'website_dcasa.privacidad_cuerpo',
    },
    '/terminos': {
        'titulo': 'Términos y condiciones',
        'descripcion': "Cómo funcionan los precios, los pedidos y la atención de D'CASA Panamá en este sitio.",
        'actualizado': '1 de octubre de 2026',
        'cuerpo': 'website_dcasa.terminos_cuerpo',
    },
}


class DcasaCheckout(WebsiteSale):
    """Tienda para un cliente de Panamá.

    Dirección sin empresa ni VAT y con Panamá ya elegido; datos estructurados de la ficha sin
    disponibilidad inventada y con las migas en español.
    """

    def _check_cart(self, order_sudo):
        """Antes de pagar, el carrito toma el precio que rige ahora en los productos de la campaña del sitio (Odoo no
        vuelve a calcular líneas que ya estaban: una cama puesta antes del inicio o una corrección de precio de
        Gerencia se cobraría vieja hasta el cron horario)."""
        if order_sudo and order_sudo.state == 'draft':
            order_sudo._dcasa_campana_al_dia_si_hay()
        return super()._check_cart(order_sudo)

    # La disponibilidad del JSON-LD de la ficha ya no se quita aquí: ``ProductProduct._to_markup_data``
    # (models/producto.py) saca la de Odoo (existencias sin confirmar) y solo publica la que la ficha le dice al
    # cliente, y solo si el ajuste «Decirle a Google si hay existencias» está encendido (docs/SEO.md).

    def _prepare_breadcrumb_markup_data(self, base_url, category, product_name):
        datos = super()._prepare_breadcrumb_markup_data(base_url, category, product_name)
        for miga in datos.get('itemListElement', []):
            if miga.get('position') == 1:
                miga['name'] = MIGA_TIENDA
            elif miga.get('item') is None and isinstance(miga.get('name'), str):
                miga['name'] = nombre_para_cliente(miga['name'])   # el producto: igual que su título, no en MAYÚSCULAS
        return datos

    def _prepare_address_form_values(self, *args, **kwargs):
        valores = super()._prepare_address_form_values(*args, **kwargs)
        valores['display_b2b_fields'] = False
        return valores

    def _get_default_country(self, order_sudo=False, **kwargs):
        pais = super()._get_default_country(order_sudo=order_sudo, **kwargs)
        return pais or request.website.company_id.country_id

    def _validate_address_values(self, address_values, partner_sudo, address_type, use_delivery_as_billing,
                                 required_fields, **kwargs):
        """Además de lo de Odoo: el celular bien escrito y el correo sin errores de dedo («¿quisiste decir…?»). Ahí le
        llegan su factura y cómo ver sus puntos (dcasa_contactos, 2026-10-16)."""
        invalidos, faltantes, mensajes = super()._validate_address_values(
            address_values, partner_sudo, address_type, use_delivery_as_billing, required_fields, **kwargs)
        Partner = request.env['res.partner'].sudo()
        errores = Partner._dcasa_errores_de_contacto(address_values.get('phone'), address_values.get('email'))
        for campo, mensaje in errores.items():
            if campo not in invalidos:
                invalidos.add(campo)
                mensajes.append(mensaje)
        # Sin cuenta, un celular, correo o RUC que ya es de una ficha no crea otra (una persona, una ficha) ni cae en
        # la de esa persona (revisión adversarial, 2026-10-17). Se avisa en el formulario, sin decir de quién es; si no,
        # el candado de dcasa_contactos fallaba al crear y «Confirmar» no avanzaba sin decir nada.
        cart = request.cart
        if not partner_sudo and cart and cart._is_anonymous_cart() and not _invitado_con_dato_registrado():
            for campo, etiqueta in (('phone', 'celular'), ('email', 'correo'), ('vat', 'ruc')):
                valor = address_values.get(campo)
                if not valor or campo in invalidos:
                    continue
                ficha = Partner._dcasa_buscar_ficha(**{etiqueta: valor})
                if ficha:
                    invalidos.add(campo)
                    mensajes.append(Partner._dcasa_mensaje_duplicado(etiqueta, valor, ficha))
        return invalidos, faltantes, mensajes

    # Nunca se cuelga la dirección de un visitante sin cuenta de la ficha que ya tenía ese celular, correo o RUC
    # (revisión adversarial, 2026-10-17): le daba en el checkout las direcciones, los teléfonos y los correos de ESA
    # persona (Odoo enseña y deja usar todas las de la ficha comercial), le dejaba editarlas y le ponía la compra en su
    # «Mi cuenta». Un dato escrito en la tienda no prueba quién es la persona. Ver tests/test_privacidad_checkout.py.
    def _create_or_update_address(self, partner_sudo, address_type='billing', use_delivery_as_billing=False,
                                  callback='/my/addresses', required_fields=False, verify_address_values=True,
                                  **form_data):
        """Compra como invitado con un dato ya registrado (2026-12-19, quejas de clientes: «no me deja entrar»).

        Quien escribió por WhatsApp o compró en la tienda ya tiene ficha, casi nunca cuenta con contraseña, y la
        entrada con celular y PIN no cuenta en el checkout: el aviso «ya está registrado, entra con tu cuenta» era un
        callejón sin salida. Con el ajuste «Comprar como invitado con un dato ya registrado» en «Sí», el visitante
        sin cuenta sigue: su dirección va a una ficha NUEVA y aparte (nada de la ficha existente se le enseña ni se le
        entrega) y el pedido lleva una nota para el equipo; las dos fichas salen en Socios › Posibles duplicados para
        unirlas con «Revisar y unir»."""
        orden = request.cart
        repetidos = [] if partner_sudo else _datos_registrados(orden, form_data)
        if not repetidos:
            return super()._create_or_update_address(
                partner_sudo, address_type=address_type, use_delivery_as_billing=use_delivery_as_billing,
                callback=callback, required_fields=required_fields, verify_address_values=verify_address_values,
                **form_data)
        request.update_context(**{SIN_DUPLICADOS: True})
        try:
            partner, respuesta = super()._create_or_update_address(
                partner_sudo, address_type=address_type, use_delivery_as_billing=use_delivery_as_billing,
                callback=callback, required_fields=required_fields, verify_address_values=verify_address_values,
                **form_data)
        finally:
            request.update_context(**{SIN_DUPLICADOS: False})
        if partner and not respuesta.get('invalid_fields'):
            _avisar_dato_registrado(orden, partner, repetidos)
        return partner, respuesta

    def _create_new_address(self, address_values, address_type, use_delivery_as_billing, order_sudo):
        """Lo mismo para el pago exprés: ficha aparte, nunca colgada de la que ya tenía ese dato."""
        repetidos = _datos_registrados(order_sudo, address_values)
        if not repetidos:
            return super()._create_new_address(address_values, address_type, use_delivery_as_billing, order_sudo)
        request.update_context(**{SIN_DUPLICADOS: True})
        try:
            partner = super()._create_new_address(address_values, address_type, use_delivery_as_billing, order_sudo)
        finally:
            request.update_context(**{SIN_DUPLICADOS: False})
        _avisar_dato_registrado(order_sudo, partner, repetidos)
        return partner


def _datos_registrados(orden, valores):
    """Qué datos (``celular``, ``correo``, ``ruc``) de un visitante sin cuenta ya son de una ficha, si el ajuste deja
    seguir; si no (o con cuenta), vacío: entonces manda el aviso de siempre."""
    if not (orden and orden._is_anonymous_cart() and _invitado_con_dato_registrado()):
        return []
    Partner = request.env['res.partner'].sudo()
    return [etiqueta for campo, etiqueta in (('phone', 'celular'), ('email', 'correo'), ('vat', 'ruc'))
            if valores.get(campo) and Partner._dcasa_buscar_ficha(**{etiqueta: valores.get(campo)})]


def _invitado_con_dato_registrado():
    """¿Puede comprar sin cuenta quien escribe un celular, correo o RUC que ya es de una ficha? De fábrica, sí."""
    valor = request.env['ir.config_parameter'].sudo().get_param(PARAMETRO_INVITADO, 'si')
    return valor != 'no'


def _avisar_dato_registrado(order_sudo, partner, repetidos):
    """Nota interna en el pedido (nunca la ve el cliente). Un error aquí no frena la compra."""
    try:
        with request.env.cr.savepoint():
            nombres = ', '.join(DATOS[etiqueta] for etiqueta in repetidos)
            order_sudo.message_post(
                body=request.env._(
                    'Compra como invitado: el cliente escribió un %(datos)s que ya es de otra ficha. Se le creó una '
                    'ficha aparte (%(ficha)s) para no frenar la compra. Revísala en Socios › Posibles duplicados y '
                    'únela con «Revisar y unir» si es la misma persona.', datos=nombres, ficha=partner.display_name),
                message_type='comment', subtype_xmlid='mail.mt_note')
    except Exception:  # noqa: BLE001
        _logger.warning('Tienda: no se pudo dejar la nota de dato registrado en %s.', order_sudo.name, exc_info=True)


def _sitemap_black_weekend(env, rule, qs):
    """/promociones entra al sitemap solo mientras la campaña está activa y tiene productos."""
    website = env['website'].get_current_website()
    if (not qs or qs.lower() in RUTA_PROMOCIONES) and website._dcasa_black_weekend_activo() \
            and env['product.template'].search_count(website._dcasa_bw_dominio(), limit=1):
        yield {'loc': RUTA_PROMOCIONES}


class DcasaTienda(http.Controller):

    @http.route('/dcasa/carrito/agregar', type='http', auth='public', website=True, methods=['POST'],
                sitemap=False)
    def agregar_al_carrito(self, product_template_id=None, product_id=None, **kwargs):
        """«Agregar» de un clic desde la portada.

        Es un formulario normal (sin JavaScript), así funciona en cualquier teléfono.
        Productos con variantes van a su ficha para elegir, salvo que el formulario ya traiga la
        variante (``product_id``, p. ej. el color destacado de Black Weekend) y lo único que se
        elige en ese producto sea esa variante.
        """
        website = request.website
        try:
            producto_id = int(product_template_id or 0)
            variante_id = int(product_id or 0)
        except ValueError:
            return request.redirect('/shop')
        if not 0 < producto_id < 2**31 or not 0 <= variante_id < 2**31:  # fuera del rango de un id
            return request.redirect('/shop')
        # Buscar (no leer) respeta las reglas de acceso: un visitante solo encuentra lo publicado.
        producto = request.env['product.template'].search(Domain.AND([
            website._dcasa_dominio_publicado(), [('id', '=', producto_id)],
        ]), limit=1)
        if not producto:
            return request.redirect('/shop')
        if variante_id:
            variante = request.env['product.product'].search(
                [('id', '=', variante_id), ('product_tmpl_id', '=', producto.id)], limit=1)
            directa = bool(variante) and website._dcasa_variante_directa(producto, variante)
        else:
            variante = producto.product_variant_id
            directa = website._dcasa_compra_directa(producto)
        permitido = bool(variante) and variante._is_add_to_cart_allowed()  # precio cero, acceso a la tienda
        if not (permitido and directa):
            # Hay que elegir algo (variante, combo...) o la tienda no lo deja comprar así: a la ficha.
            return request.redirect(producto.website_url)
        carrito = request.cart or website._create_cart()
        carrito._cart_add(product_id=variante.id, quantity=1)
        return request.redirect('/shop/cart')

    @http.route(['/catalogo', '/tienda'], type='http', auth='public', website=True, sitemap=False)
    def catalogo(self, **kwargs):
        """Direcciones que la gente escribe o comparte («dcasapty.com/catalogo»): llevan al catálogo para siempre (301).
        Lo que traiga después del «?» (una búsqueda, una campaña) se conserva. Solo a /shop: no es una redirección
        abierta."""
        consulta = request.httprequest.query_string.decode('utf-8', 'replace')
        return request.redirect(f'/shop?{consulta}' if consulta else '/shop', code=301, local=True)

    @http.route('/codigo/<string:codigo>', type='http', auth='public', website=True, sitemap=False)
    def producto_por_codigo(self, codigo, **kwargs):
        """Lo que abre el QR de un producto: ``/codigo/DC-K7M4PX`` lleva a su ficha en la tienda.

        Solo productos publicados. Un código que no existe, que se regeneró o de un producto que no está en la
        tienda lleva a la tienda, sin decir cuál de los tres es. Solo redirige a una dirección propia."""
        normal = normalizar_codigo_publico(codigo)
        producto = request.env['product.template'].search(Domain.AND([
            request.website._dcasa_dominio_publicado(), [('dcasa_codigo_publico', '=', normal)],
        ]), limit=1) if normal else None
        return request.redirect(producto.website_url if producto else '/shop', code=302)

    @http.route(RUTA_BLACK_WEEKEND, type='http', auth='public', website=True, sitemap=False)
    def black_weekend_antes(self, **kwargs):
        """La dirección del Black Weekend de octubre (compartida en redes): lleva a la de la campaña."""
        return request.redirect(RUTA_PROMOCIONES, code=301)

    @http.route(RUTA_PROMOCIONES, type='http', auth='public', website=True, sitemap=_sitemap_black_weekend)
    def black_weekend(self, **kwargs):
        """Productos de la campaña del sitio (Black Friday, Black Weekend…). Fuera de sus fechas (o sin productos),
        no existe: 404."""
        website = request.website
        if not website._dcasa_black_weekend_activo():
            raise request.not_found()
        items = website._dcasa_bw_productos()
        if not items:
            raise request.not_found()
        return request.render('website_dcasa.pagina_black_weekend', {
            'items': items,
            'fechas': website._dcasa_bw_fechas(),
            'bw_descripcion': website._dcasa_bw_descripcion(items),
            'bw_json_ld': website._dcasa_bw_json_ld(items),
        })

    @http.route('/visitanos', type='http', auth='public', website=True, sitemap=True)
    def visitanos(self, **kwargs):
        """Página exclusiva de la tienda: dirección, mapa, cómo llegar y contacto."""
        return request.render('website_dcasa.pagina_visitanos', {'latitud': LATITUD, 'longitud': LONGITUD})

    @http.route('/privacidad', type='http', auth='public', website=True, sitemap=True)
    def privacidad(self, **kwargs):
        """Política de privacidad (Ley 81 de 2019), con el uso de inteligencia artificial."""
        return request.render('website_dcasa.pagina_legal', dict(PAGINAS_LEGALES['/privacidad']))

    @http.route('/terminos', type='http', auth='public', website=True, sitemap=True)
    def terminos(self, **kwargs):
        return request.render('website_dcasa.pagina_legal', dict(PAGINAS_LEGALES['/terminos']))

    @http.route('/whatsapp', type='http', auth='public', website=True, sitemap=False)
    def whatsapp(self, texto=None, **kwargs):
        """Enlace estable a WhatsApp para los bloques editables del sitio.

        El editor guarda el HTML tal cual: un ``wa.me/<número>`` escrito en un bloque quedaría
        congelado. ``/whatsapp`` usa siempre el número configurado en el sitio. Solo redirige a
        WhatsApp (``api.whatsapp.com/send``) o a /contactus si no hay número: no es una redirección abierta.
        """
        url = request.website._dcasa_whatsapp_url((texto or '')[:300])
        return request.redirect(url, code=302, local=url.startswith('/'))


class BuscadorDcasa(Website):
    """La búsqueda general de Odoo (``/website/search``: una lista con fotos chiquitas y «Especifique un término de
    búsqueda») lleva al catálogo, que se ve como la tienda: fotos grandes, precio con «+ ITBMS» y el mismo botón de
    agregar. La cabecera ya busca ahí (views/buscador_templates.xml); esto cubre los enlaces viejos. Lo que busca otra
    cosa que productos (``/website/search/<tipo>``) sigue como en Odoo."""

    @http.route()
    def hybrid_list(self, page=1, search='', search_type='all', **kw):
        if search_type in ('all', 'products'):
            termino = (search or '').strip()[:100]
            return request.redirect('/shop?' + urlencode({'search': termino}) if termino else '/shop', code=302)
        return super().hybrid_list(page=page, search=search, search_type=search_type, **kw)


class TerminosDcasa(TermsController):
    """/terms de Odoo es una plantilla con términos inventados (en inglés: «payable within 21 days… interest») y la
    factura y el portal la enlazan. Lleva a los términos reales de D'CASA (/terminos)."""

    @http.route('/terms', type='http', auth='public', website=True, sitemap=False)
    def terms_conditions(self, **kwargs):
        return request.redirect('/terminos', code=301, local=True)
