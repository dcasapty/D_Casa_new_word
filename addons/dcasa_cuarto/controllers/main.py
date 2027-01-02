"""``/previsualiza-tu-cuarto``: elegir una cama, subir la foto del cuarto y ver cómo quedaría (models/cuarto.py).

* ``GET /previsualiza-tu-cuarto[?producto=ID][&desde=CLAVE]``: la página. Con ``producto`` la cama llega elegida (la
  lista queda cerrada, con «Cambiar cama»); con ``desde`` («Probar otra cama») se reusa la foto del cuarto de esa vista,
  si es de la misma persona y no venció. Apagada (o en modo «solo administradores» para quien no es
  del equipo) dice con amabilidad que todavía no está disponible: no es un 404.
* ``POST /previsualiza-tu-cuarto/generar`` (con CSRF, ``consentimiento`` obligatorio) y
  ``/reintentar``: JSON con el estado.
  El cliente solo manda el producto (un número) y su foto; las instrucciones a la IA no salen de este servidor.
* ``GET /previsualiza-tu-cuarto/resultado/<clave>``: el antes y el después, con el aviso de IA y los botones.
* ``GET /previsualiza-tu-cuarto/imagen/<clave>/<antes|despues>``: la imagen, mientras no venza su plazo.
* ``POST /previsualiza-tu-cuarto/ir/<clave>/comprar`` (con CSRF): «Agregar al carrito», el botón principal del
  resultado (decisión de la dueña, 2026-12-11: el principal es comprar, no WhatsApp). Cuenta el toque, agrega la cama al
  carrito de la tienda (la misma regla de «Agregar» de la portada: si hay medidas o colores que elegir, lleva a la
  ficha) y vuelve al resultado, que entonces ofrece «Ir a pagar». El GET de esa ruta (el «Comprar ahora» de antes) se
  queda y lleva a la ficha.
* ``GET /previsualiza-tu-cuarto/ir/<clave>/whatsapp``: cuenta el toque y lleva a WhatsApp (botón secundario).

Todo responde ``Cache-Control: no-store`` y ``X-Robots-Tag: noindex``.
"""

from odoo import http
from odoo.addons.dcasa_buscar_foto.models.buscar_foto import MAX_PETICION
from odoo.http import request

from ..models.cuarto import NOMBRE

RUTA = '/previsualiza-tu-cuarto'
AVISO_IA = ('Imagen ilustrativa generada con IA. Colores, tamaño y proporciones pueden variar. '
            'Confirma las medidas con nosotros.')
MENSAJES = {
    'apagado': 'Esta función todavía no está disponible. Mientras tanto, escríbenos por WhatsApp y te ayudamos.',
    'producto': 'Esa cama no está disponible para previsualizar. Elige otra de la lista.',
    'formato': 'Esa foto no la pudimos abrir. Tómala de nuevo con «Tomar una foto» o elige otra de tu galería.',
    'consentimiento': 'Para continuar, confirma que tienes 18 años o más y aceptas el uso de tu foto.',
    'limite': 'Hoy ya usaste todas tus vistas previas. Vuelve mañana o escríbenos por WhatsApp y te ayudamos.',
    'limite_general': 'Hoy hay mucha gente probando. Inténtalo más tarde o escríbenos por WhatsApp.',
    'no_fiel': 'No logramos una imagen que se vea bien con esta foto. Prueba con otra foto o escríbenos por WhatsApp.',
    'no_ahora': 'Ahora no podemos hacerlo. Inténtalo en un momento o escríbenos por WhatsApp.',
    'ocupado': 'Hay mucha gente probando ahora mismo. Toca el botón otra vez en un minuto.',
    'en_curso': 'Todavía estamos terminando tu imagen. Espera unos segundos y toca el botón otra vez.',
    'no_verifica': 'No pudimos confirmar que eres tú. Toca el botón otra vez.',
    'no_interior': 'Esa foto no parece de un cuarto. Prueba con una foto de tu habitación.',
    'hay_gente': 'Prueba con otra foto donde no salgan personas.',
    'sin_piso': 'Prueba con otra foto donde se vea el piso donde iría la cama.',
    'muy_oscura': 'La foto quedó muy oscura. Prueba con otra con más luz.',
    'de_lado': 'Prueba con una foto tomada de frente a la pared donde iría la cama.',
}
WHATSAPP = "Hola D'CASA, vi la %s en «%s» y quiero pedirla. Aquí está el enlace: %s"


def _json(datos, estado=200):
    respuesta = request.make_json_response(datos, status=estado)
    respuesta.headers['Cache-Control'] = 'no-store'
    respuesta.headers['X-Robots-Tag'] = 'noindex'
    respuesta.headers['Referrer-Policy'] = 'no-referrer'   # la clave de la vista va en la dirección
    return respuesta


def _entero(texto):
    """El número que trae el texto (solo dígitos ASCII), o ``None``: «²».isdigit() es verdadero pero int() falla."""
    return int(texto) if isinstance(texto, str) and texto.isascii() and texto.isdigit() and len(texto) < 12 else None


def _sin_cache(respuesta):
    respuesta.headers['Cache-Control'] = 'no-store'
    respuesta.headers['X-Robots-Tag'] = 'noindex'
    respuesta.headers['Referrer-Policy'] = 'no-referrer'   # la clave de la vista va en la dirección
    return respuesta


def _mensaje(resultado):
    estado = resultado['estado']
    if estado == 'no_sirve':
        return MENSAJES.get(resultado.get('causa'), MENSAJES['no_ahora'])
    if estado == 'limite':
        return MENSAJES['limite'] if resultado.get('tope') == 'persona' else MENSAJES['limite_general']
    return MENSAJES.get(estado, MENSAJES['no_ahora'])


class DcasaCuartoTienda(http.Controller):

    def _verificar_humano(self):
        """Turnstile (captcha invisible de Cloudflare): sin claves no hace nada; con ellas exige el token."""
        if not request.env['dcasa.cuarto']._turnstile_clave_publica():
            return True
        resultado = request.env['ir.http']._verify_turnstile_token(
            request.httprequest.remote_addr, request.params.get('turnstile_captcha'), 'previsualiza_cuarto')
        return resultado == 'is_human'

    def _productos(self):
        website = request.website
        Cuarto = request.env['dcasa.cuarto']
        productos = request.env['product.template'].sudo().search(
            Cuarto._dominio_elegible(website), order='website_sequence, id', limit=200) if Cuarto._categorias() else []
        if not productos:
            return []
        precios = productos._get_sales_prices(website)
        moneda = request.pricelist.currency_id or website.currency_id
        return [{'producto': p, 'precio': precios.get(p.id, {}).get('price_reduce', p.list_price), 'moneda': moneda}
                for p in productos]

    @http.route(RUTA, type='http', auth='public', website=True, methods=['GET'], sitemap=False)
    def pagina(self, producto=None, desde=None, **kwargs):
        Cuarto = request.env['dcasa.cuarto']
        if not Cuarto._activa_para(request.env.user):
            return _sin_cache(request.render('dcasa_cuarto.pagina', {
                'disponible': False, 'nombre': NOMBRE, 'mensaje': MENSAJES['apagado'], 'items': [], 'elegido': 0,
                'aviso': AVISO_IA, 'horas': Cuarto._retencion_horas(), 'whatsapp': request.website._dcasa_whatsapp_url(
                    "Hola D'CASA, quiero ver cómo quedaría una cama en mi cuarto.")}))
        elegido = _entero(producto) or 0
        items = self._productos()
        elegida = next((i for i in items if i['producto'].id == elegido), None)
        desde = desde if Cuarto._puede_reusar(desde, request.env.user, request.session.sid) else None
        return _sin_cache(request.render('dcasa_cuarto.pagina', {
            'disponible': True, 'nombre': NOMBRE, 'mensaje': '', 'items': items, 'elegido': elegido,
            'elegida': elegida, 'desde': desde,
            'aviso': AVISO_IA, 'horas': Cuarto._retencion_horas(), 'turnstile': Cuarto._turnstile_clave_publica(),
            'whatsapp': request.website._dcasa_whatsapp_url(
                "Hola D'CASA, quiero ver cómo quedaría una cama en mi cuarto.")}))

    @http.route(RUTA + '/generar', type='http', auth='public', website=True, methods=['POST'], sitemap=False,
                max_content_length=MAX_PETICION, csrf=True)
    def generar(self, producto=None, foto=None, consentimiento=None, desde=None, **kwargs):
        Cuarto = request.env['dcasa.cuarto']
        if not Cuarto._activa_para(request.env.user):
            return _json({'estado': 'apagado', 'mensaje': MENSAJES['apagado']})
        if consentimiento != '1':
            return _json({'estado': 'consentimiento', 'mensaje': MENSAJES['consentimiento']})
        if not self._verificar_humano():
            return _json({'estado': 'no_verifica', 'mensaje': MENSAJES['no_verifica']})
        producto_id = _entero(producto)
        if not isinstance(foto, str) or not foto:
            # «Probar otra cama»: la foto de la vista anterior de esta misma persona (o nada, y sale «formato»).
            foto = Cuarto._foto_de(desde, request.env.user, request.session.sid)
        resultado = Cuarto._dcasa_generar(
            request.website, request.env.user, request.session.sid, request.httprequest.remote_addr,
            producto_id, foto if isinstance(foto, str) else None)
        return self._responder(resultado)

    @http.route(RUTA + '/reintentar', type='http', auth='public', website=True, methods=['POST'],
                sitemap=False, csrf=True, max_content_length=4096)
    def reintentar(self, clave=None, **kwargs):
        Cuarto = request.env['dcasa.cuarto']
        # Sin Turnstile aquí (solo CSRF): el token es de un solo uso y el reintento exige la clave de una vista que ya
        # pasó Turnstile en /generar y que sea de esta misma persona.
        resultado = Cuarto._dcasa_reintentar(request.website, request.env.user, request.session.sid,
                                             clave if isinstance(clave, str) else None)
        return self._responder(resultado)

    def _responder(self, resultado):
        cuerpo = {'estado': resultado['estado']}
        if resultado.get('token'):
            cuerpo['clave'] = resultado['token']
        if resultado['estado'] not in ('listo', 'reintentar'):
            cuerpo['mensaje'] = _mensaje(resultado)
        return _json(cuerpo)

    def _vista(self, clave):
        Uso = request.env['dcasa.cuarto.uso'].sudo()
        return Uso.search([('token', '=', clave if isinstance(clave, str) else '')], limit=1)

    @http.route(RUTA + '/resultado/<string:clave>', type='http', auth='public', website=True,
                methods=['GET'], sitemap=False)
    def resultado(self, clave, **kwargs):
        Cuarto = request.env['dcasa.cuarto']
        uso = self._vista(clave)
        listo = bool(uso) and uso.resultado == 'listo' and Cuarto._activa_para(request.env.user) and \
            request.env['dcasa.cuarto.imagen']._dcasa_existe(clave, 'despues')   # sin bajarla de R2
        producto = uso.producto_id if listo else None
        precio = moneda = None
        elegible = en_carrito = directo = False
        if producto and Cuarto._producto_elegible(request.website, producto.id):
            elegible = True
            # El precio de hoy, como en la tienda (con «+ ITBMS» en la plantilla): el momento de más ganas de comprar.
            precio = producto._get_sales_prices(request.website).get(producto.id, {}).get(
                'price_reduce', producto.list_price)
            moneda = request.pricelist.currency_id or request.website.currency_id
            # El botón principal es comprar: «Agregar al carrito» y, con la cama ya en el carrito, «Ir a pagar». Se mira
            # el carrito de verdad (no un dato de la dirección): también vale si la agregó antes desde la tienda.
            carrito = request.cart
            en_carrito = bool(carrito) and producto in carrito.order_line.product_id.product_tmpl_id
            directo = request.website._dcasa_compra_directa(producto)
        # La foto de «antes» (el cuarto tal cual, sin la cama) solo la ve quien la subió, no quien recibe el enlace.
        propia = listo and Cuarto._es_de(uso, request.env.user, request.session.sid)
        return _sin_cache(request.render('dcasa_cuarto.resultado', {
            'listo': listo, 'propia': propia, 'precio': precio, 'moneda': moneda,
            'elegible': elegible, 'en_carrito': en_carrito, 'directo': directo,
            'agotado': bool(listo and producto and request.website._dcasa_agotados(producto)),
            'nombre': NOMBRE, 'clave': clave, 'producto': producto, 'aviso': AVISO_IA,
            'horas': Cuarto._retencion_horas(), 'mensaje': MENSAJES['no_ahora'],
            'whatsapp_general': request.website._dcasa_whatsapp_url(
                "Hola D'CASA, quiero ver cómo quedaría una cama en mi cuarto.")}))

    @http.route(RUTA + '/imagen/<string:clave>/<string:tipo>', type='http', auth='public', website=True,
                methods=['GET'], sitemap=False)
    def imagen(self, clave, tipo, descargar=None, **kwargs):
        if tipo not in ('antes', 'despues') or not request.env['dcasa.cuarto']._activa_para(request.env.user):
            raise request.not_found()
        if tipo == 'antes' and not request.env['dcasa.cuarto']._es_de(
                self._vista(clave), request.env.user, request.session.sid):
            raise request.not_found()   # el cuarto sin la cama es de quien lo subió: no viaja con el enlace
        datos = request.env['dcasa.cuarto.imagen']._dcasa_leer(clave, tipo)
        if not datos:
            raise request.not_found()
        cabeceras = [('Content-Type', datos[1]), ('Content-Length', str(len(datos[0]))), ('Cache-Control', 'no-store'),
                     ('X-Robots-Tag', 'noindex'), ('X-Content-Type-Options', 'nosniff'),
                     ('Referrer-Policy', 'no-referrer')]
        if descargar:
            cabeceras.append(('Content-Disposition', 'attachment; filename="mi-cuarto-dcasa.jpg"'))
        return request.make_response(datos[0], headers=cabeceras)

    def _agregar_al_carrito(self, producto):
        """Una unidad de la cama al carrito, igual que «Agregar» de la portada (``/dcasa/carrito/agregar``). Verdadero
        si quedó en el carrito; falso si hay que elegir algo (medida, color, combo, opcionales) o la tienda no deja
        comprarla así (precio cero, sin acceso): quien llama la lleva entonces a la ficha."""
        website = request.website
        producto = producto.with_env(request.env)   # con los permisos de quien compra, no con sudo
        variante = producto.product_variant_id
        if not (variante and website._dcasa_compra_directa(producto) and variante._is_add_to_cart_allowed()) \
                or website._dcasa_agotados(variante):
            return False
        carrito = request.cart or website._create_cart()
        carrito._cart_add(product_id=variante.id, quantity=1)
        return True

    @http.route(RUTA + '/ir/<string:clave>/<string:donde>', type='http', auth='public', website=True,
                methods=['GET', 'POST'], sitemap=False)
    def ir(self, clave, donde, **kwargs):
        # El POST (con CSRF: Odoo lo exige a todo lo que no sea GET) solo vale para «comprar»: cambia el carrito.
        if donde not in ('comprar', 'whatsapp') or (donde == 'whatsapp' and request.httprequest.method != 'GET'):
            raise request.not_found()
        Cuarto = request.env['dcasa.cuarto']
        uso = self._vista(clave)
        if not uso or not uso.producto_id or not Cuarto._producto_elegible(request.website, uso.producto_id.id) \
                or not Cuarto._activa_para(request.env.user):
            return _sin_cache(request.redirect('/shop'))
        producto = uso.producto_id
        campo = 'clics_comprar' if donde == 'comprar' else 'clics_whatsapp'
        # Un clic por vista, botón y navegador: repetir el enlace no infla «Cómo va» (auditoría 4).
        contados = request.session.get('dcasa_cuarto_clics') or []
        marca = f'{uso.id}:{donde}'
        if marca not in contados:
            request.session['dcasa_cuarto_clics'] = (contados + [marca])[-20:]
            request.env.cr.execute(  # noqa: S608 — el nombre de la columna es uno de dos fijos
                f'UPDATE dcasa_cuarto_uso SET {campo} = COALESCE({campo}, 0) + 1 WHERE id = %s', [uso.id])
        enlace = producto.website_url
        if donde == 'comprar':
            if request.httprequest.method == 'POST' and self._agregar_al_carrito(producto):
                # De vuelta a la imagen, que ahora dice que está en el carrito y ofrece «Ir a pagar».
                return _sin_cache(request.redirect(f'{RUTA}/resultado/{uso.token}'))
            return _sin_cache(request.redirect(enlace))   # sin agregar: a la ficha, a elegir medida o color
        absoluto = request.website.get_base_url() + enlace
        texto = WHATSAPP % (producto._dcasa_nombre_cliente(), NOMBRE, absoluto)
        return _sin_cache(request.redirect(request.website._dcasa_whatsapp_url(texto), local=False))


