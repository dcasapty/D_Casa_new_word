"""La app del socio: /socios.

El cliente del QR no tiene correo ni usuario de Odoo, ni lo va a tener: entra con
su celular y un PIN de seis dígitos, de pie en el mostrador. Por eso esta zona no
usa el login de Odoo: la sesión guarda la ficha y la "huella" del PIN (si una
vendedora lo reinicia, las sesiones abiertas dejan de valer).

Cuenta unificada: quien sí tiene usuario de la tienda (portal) es la misma ficha
``res.partner``. Si esa ficha ya es socio (tiene PIN), su sesión de la tienda vale
como sesión del socio; si tiene celular pero todavía no entró al programa, se le
invita a activarlo eligiendo un PIN.
"""

from urllib.parse import quote

from odoo import fields, http
from odoo.addons.dcasa_base import whatsapp
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.tools import consteq

from ..models import bien_escrito
from ..models import reglas as R
from ..models.dcasa_canje import ESTADOS_CANJE
from ..models.ir_http import SESSION_PADRINO

SESSION_SOCIO = 'dcasa_socio'
SESSION_AVISO = 'dcasa_aviso'
# Entre «abrí el enlace (o escribí el código)» y «elegí mi PIN»: la ficha y el SELLO del acceso, nunca el enlace ni el
# código (las sesiones viven en la base). Ver models/acceso.py.
SESSION_PIN_NUEVO = 'dcasa_pin_nuevo'
OLVIDE = '/socios/pin/olvide'
PIN_CODIGO = '/socios/pin/codigo'
PIN_NUEVO = '/socios/pin/nuevo'
TEXTO_OLVIDE = "Hola D'CASA, olvidé mi PIN de Mi cuenta. ¿Me ayudan a cambiarlo?"
TITULOS_PIN = {
    'olvide': '¿Olvidaste tu PIN?',
    'enviado': 'Revisa tu correo',
    'codigo': 'Tengo un código',
    'abrir': 'Elige tu PIN',
    'nuevo': 'Elige tu PIN',
    'no_sirve': 'Ese enlace ya no sirve',
}
# Lo que se contesta SIEMPRE que no se entra: el número no existe, no tiene PIN, el PIN está mal o la cuenta está
# bloqueada. Si el aviso del bloqueo saliera solo para las cuentas de verdad, sería un buscador de quién es cliente
# (auditoría 2026-12-03). Por eso el mismo texto avisa de la espera y de cómo elegir un PIN nuevo.
NO_COINCIDEN = ('Ese número y ese PIN no coinciden. Después de varios intentos fallidos hay que esperar un rato para '
                'volver a probar. Si olvidaste tu PIN, toca «¿Olvidaste tu PIN?» y elige uno nuevo.')
# Y lo que se contesta en el registro SIEMPRE que ese celular ya es de una ficha que no se puede reclamar ahí mismo: ya
# tiene PIN, tiene historia y falta el código de la factura (o está mal), está suspendida o archivada, o el número está
# en más de una ficha. Un solo texto, que dice qué hacer en cada caso sin decir cuál es.
YA_ESTA = ('Ese celular ya está en D’CASA. Si ya tienes tu PIN, entra con él o toca «¿Olvidaste tu PIN?». Si nunca has '
           'entrado, escribe el código de socio que aparece en tu factura. ¿No lo tienes? Pasa por la tienda con tu '
           'celular o escríbenos por WhatsApp: te damos acceso al momento.')
NO_SE_PUDO_CREAR = ('No pudimos crear tu cuenta con esos datos. Si escribiste un correo, déjalo vacío e inténtalo otra '
                    'vez (lo agregas después en Mis datos), o escríbenos por WhatsApp.')
PIN_TEMPORAL = 'Elige un PIN nuevo: el que te dimos en la tienda era temporal.'
MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre',
         'Octubre', 'Noviembre', 'Diciembre']
# A dónde puede volver el socio después de pedir o cancelar un premio (nunca a una URL que mande el cliente).
VOLVER = {'cuenta': '/socios/cuenta', 'premios': '/socios/premios'}


def socio_por_pin():
    """La ficha de la sesión con PIN, o vacío si no hay sesión válida."""
    datos = request.session.get(SESSION_SOCIO) or {}
    Partner = request.env['res.partner'].sudo()
    socio = Partner.browse(datos.get('id')).exists() if datos.get('id') else Partner
    if not socio or not socio.active or socio.dcasa_socio_estado != 'activo' \
            or Partner._dcasa_huella_pin(socio) != datos.get('huella'):
        request.session.pop(SESSION_SOCIO, None)
        return Partner
    return socio


def premio_pedido(premio_id):
    """El premio (con ``sudo()``) que el formulario pide por su número, o vacío. El número lo escribe el cliente: solo
    cifras 0-9 (``isdigit()`` acepta «²» y ``int()`` revienta: error 500)."""
    Premio = request.env['dcasa.premio'].sudo()
    numero = R.entero_ascii(premio_id)
    return Premio.browse(numero).exists() if numero is not None else Premio


class SociosDcasa(http.Controller):

    # ------------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------------

    def _socio_por_pin(self):
        return socio_por_pin()

    def _ficha_de_la_tienda(self):
        """La ficha del usuario de la tienda con sesión (portal), o vacío para el visitante público."""
        usuario = request.env.user
        if not usuario or usuario._is_public():
            return request.env['res.partner'].sudo()
        return usuario.partner_id.commercial_partner_id.sudo()

    def _socio_de_la_tienda(self):
        """Cuenta unificada: la sesión de la tienda vale como sesión del socio si la ficha ya es socio."""
        ficha = self._ficha_de_la_tienda()
        if ficha and ficha.active and ficha.dcasa_reclamada and ficha.dcasa_socio_estado == 'activo':
            return ficha
        return request.env['res.partner'].sudo()

    def _socio(self):
        """La ficha del socio con sesión (por PIN o por la tienda), o vacío."""
        return self._socio_por_pin() or self._socio_de_la_tienda()

    def _falta_elegir_pin(self, socio):
        """¿Entró con un PIN temporal (el que dictaba la tienda) y todavía no eligió el suyo? Con ese PIN no se pide ni
        se cancela un premio: primero elige uno que solo él sepa. La sesión de la tienda en línea no pasa por aquí."""
        return bool(socio.dcasa_pin_temporal and self._socio_por_pin())

    def _a_elegir_pin(self):
        self._avisar(PIN_TEMPORAL)
        return request.redirect('/socios/pin')

    def _iniciar_sesion(self, socio):
        request.session[SESSION_SOCIO] = {'id': socio.id, 'huella': socio._dcasa_huella_pin(socio)}
        if hasattr(request.session, 'should_rotate'):
            request.session.should_rotate = True

    def _avisar(self, texto, tipo='info'):
        request.session[SESSION_AVISO] = {'texto': texto, 'tipo': tipo}

    def _render(self, plantilla, valores=None):
        valores = dict(valores or {})
        valores.setdefault('aviso', request.session.pop(SESSION_AVISO, None))
        valores.setdefault('reglas', R.cargar_reglas())
        valores.setdefault('misiones', R.misiones_activas(valores['reglas']))   # solo las que tienen cifra
        valores.setdefault('fmt_puntos', R.como_puntos)
        valores.setdefault('fmt_dolares', R.como_dolares)
        valores.setdefault('sesion_tienda', bool(self._ficha_de_la_tienda()))
        valores.setdefault('estados_canje', dict(ESTADOS_CANJE))
        return request.render(plantilla, valores)

    def _celular_para_activar(self, ficha):
        """El celular con el que la ficha de la tienda entraría al programa, o ''. Tiene que ser válido
        y no ser ya la llave de otra ficha (un celular, un socio)."""
        celular = ficha.dcasa_celular or R.celular_normal(ficha.phone)
        if not R.celular_valido(celular):
            return ''
        otra = request.env['res.partner']._dcasa_por_celular(celular)
        if otra and otra != ficha:
            return ''
        return celular

    # ------------------------------------------------------------------------
    # Entrar
    # ------------------------------------------------------------------------

    @http.route('/socios', type='http', auth='public', website=True, sitemap=True)
    def inicio(self, **kwargs):
        if self._socio():
            return request.redirect('/socios/cuenta')
        ficha = self._ficha_de_la_tienda()
        if ficha:
            # Usuario de la tienda que todavía no es socio: misma ficha, se activa con un PIN.
            if not ficha.active or ficha.dcasa_socio_estado != 'activo':
                return self._render('dcasa_socios.socios_inicio', {
                    'error': 'Tu cuenta está suspendida. Escríbenos por WhatsApp y lo revisamos.'})
            celular = self._celular_para_activar(ficha)
            if celular:
                return self._render('dcasa_socios.socios_activar', {'ficha': ficha, 'celular': celular,
                                                                    'meses': MESES, 'datos': {}})
            return self._render('dcasa_socios.socios_inicio', {'ficha_sin_celular': ficha})
        return self._render('dcasa_socios.socios_inicio')

    @http.route('/socios/entrar', type='http', auth='public', website=True, methods=['POST'], sitemap=False,
                captcha='socios_entrar')
    def entrar(self, celular='', pin='', **kwargs):
        Partner = request.env['res.partner'].sudo()
        socio = Partner._dcasa_por_celular(celular)
        # Nunca se distingue «ese número no existe» de «ese PIN está mal» ni de «esa cuenta está bloqueada»: sería un
        # buscador de quién es cliente de D'CASA. Mismo texto y, con el PIN de mentira, el mismo tiempo.
        if not socio or not socio.active or not socio.dcasa_reclamada or socio._dcasa_bloqueada():
            Partner._dcasa_pin_de_mentira()
            return self._render('dcasa_socios.socios_inicio', {'error': NO_COINCIDEN, 'celular': celular})
        try:
            correcto = socio._dcasa_pin_correcto(pin)
        except R.FaltaConfigurar:
            return self._render('dcasa_socios.socios_inicio', {'error': 'El programa aún no está listo. '
                                                               'Escríbenos por WhatsApp.'})
        if not correcto:
            socio._dcasa_registrar_fallo()
            return self._render('dcasa_socios.socios_inicio', {'error': NO_COINCIDEN, 'celular': celular})
        if socio.dcasa_socio_estado != 'activo':
            return self._render('dcasa_socios.socios_inicio', {
                'error': 'Tu cuenta está suspendida. Escríbenos por WhatsApp y lo revisamos.'})
        socio._dcasa_desbloquear()
        self._iniciar_sesion(socio)
        if socio.dcasa_pin_temporal:
            self._avisar(PIN_TEMPORAL)
            return request.redirect('/socios/pin')
        return request.redirect('/socios/cuenta')

    @http.route('/socios/salir', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def salir(self, **kwargs):
        request.session.pop(SESSION_SOCIO, None)
        if self._ficha_de_la_tienda():
            # La sesión del socio es la de la tienda: salir es cerrar la sesión de la tienda.
            return request.redirect('/web/session/logout?redirect=/socios')
        return request.redirect('/socios')

    # ------------------------------------------------------------------------
    # Registro (y reclamar una ficha que ya tiene compras)
    # ------------------------------------------------------------------------

    @http.route('/r/<string:codigo>', type='http', auth='public', website=True, sitemap=False)
    def invitacion(self, codigo, **kwargs):
        """El link que comparte el socio."""
        padrino = request.env['res.partner']._dcasa_por_codigo(codigo)
        if padrino:
            request.session[SESSION_PADRINO] = padrino.dcasa_socio_codigo
        return request.redirect('/socios/registro')

    @http.route('/socios/registro', type='http', auth='public', website=True, methods=['GET', 'POST'],
                sitemap=False, captcha='socios_registro')
    def registro(self, **datos):
        padrino_codigo = datos.get('padrino') or request.session.get(SESSION_PADRINO) or ''
        padrino = request.env['res.partner']._dcasa_por_codigo(padrino_codigo)
        valores = {'datos': datos, 'padrino': padrino, 'meses': MESES}
        if request.httprequest.method != 'POST':
            return self._render('dcasa_socios.socios_registro', valores)
        try:
            # Todo o nada: si algo lo rechaza a mitad (p. ej. el candado de fichas únicas de dcasa_contactos, que
            # salta DESPUÉS de crear la ficha), no queda una ficha a medias con ese celular como llave del programa.
            with request.env.cr.savepoint():
                socio = self._registrar(datos, padrino)
        except UserError as error:
            valores['error'] = error.args[0]
            return self._render('dcasa_socios.socios_registro', valores)
        except R.FaltaConfigurar:
            valores['error'] = 'El programa aún no está listo. Escríbenos por WhatsApp.'
            return self._render('dcasa_socios.socios_registro', valores)
        request.session.pop(SESSION_PADRINO, None)
        self._iniciar_sesion(socio)
        self._avisar('¡Listo! Ya eres socio de D’CASA.', 'success')
        return request.redirect('/socios/cuenta')

    def _registrar(self, datos, padrino):
        env = request.env
        Partner = env['res.partner'].sudo()
        if not datos.get('acepta'):
            raise UserError('Para entrar al programa hay que aceptar los términos.')
        nombre = (datos.get('nombre') or '').strip()
        apellido = (datos.get('apellido') or '').strip()
        if not nombre:
            raise UserError('Nos falta tu nombre.')
        celular = R.celular_normal(datos.get('celular'))
        if not R.celular_valido(celular):
            raise UserError('Ese número de celular no parece de Panamá. Son 8 números, como 6026-1919.')
        pin = self._pin_nuevo(datos, celular)
        cumple = self._cumple(datos)
        correo = (datos.get('correo') or '').strip()
        problema, sugerencia = bien_escrito.problema_del_correo(correo) if correo else (None, None)
        if problema == 'dedo':
            raise UserError(f'Ese correo parece mal escrito. ¿Quisiste decir {sugerencia}? Revísalo o déjalo vacío.')
        if problema == 'relleno':
            raise UserError('Si no tienes correo, deja ese campo vacío.')
        if problema:
            raise UserError('Ese correo no parece un correo. Revísalo o déjalo vacío.')
        correo = bien_escrito.correo_limpio(correo) if correo else ''

        ahora = fields.Datetime.now()
        existente = Partner._dcasa_por_celular(celular)
        if not existente:
            # El callejón más común (auditoría 2026-12-03): el cliente que ya está en D'CASA —compró en la tienda, le
            # escribió a Juan— tiene su celular en el teléfono de su ficha, pero no como «celular del programa». Antes,
            # el registro le decía «ya está registrado, entra con tu cuenta» y el login «no coinciden». Si hay UNA sola
            # ficha con ese teléfono, es la suya: la reclama (con el código de la factura si tiene historia).
            del_telefono = Partner._dcasa_fichas_del_telefono(celular)
            if len(del_telefono) == 1 and R.celular_de_mostrador(del_telefono.phone) == celular:
                existente = del_telefono
            elif del_telefono:
                raise UserError(YA_ESTA)   # está en dos fichas, o es de un contacto de otra: se arregla en la tienda
        if existente:
            return self._reclamar(existente, datos, apellido, correo, cumple, pin, celular)

        socio = self._guardar_ficha(Partner.create, {
            'name': f'{nombre} {apellido}'.strip(),
            'dcasa_celular': celular,
            'phone': datos.get('celular'),
            'email': correo or False,
            'dcasa_cumple': cumple or False,
            'dcasa_terminos_version': R.VERSION_TERMINOS,
            'dcasa_terminos_aceptados_en': ahora,
        })
        socio._dcasa_asegurar_ficha(creado_por='qr')
        if padrino:
            socio._dcasa_asignar_padrino(padrino, ahora)
        socio._dcasa_guardar_pin(pin)
        socio._dcasa_dejar_rastro('Se registró en la web (/socios) con su celular y eligió su PIN.')
        # Misión «registrarse» (puntos.json, misiones): después del padrino, porque quien llega invitado gana el bono de
        # invitado y no esta. Nunca hace fallar el registro.
        socio._dcasa_revisar_misiones('socio')
        return socio

    @staticmethod
    def _guardar_ficha(guardar, valores):
        """``guardar(valores)`` (crear o escribir la ficha) en su punto de guardado. Si algo lo rechaza y había un
        correo, casi siempre es que otro contacto ya lo tiene (dcasa_contactos): se guarda igual SIN el correo, para
        que el registro se complete con el mismo camino y la misma respuesta que con un correo libre. Si fuera distinto,
        el registro serviría para averiguar qué correos son de clientes (revisión adversarial, 2026-12-04); la persona
        agrega su correo después en Mi cuenta. Si aun así algo lo rechaza: ``UserError`` con el texto de siempre."""
        intentos = [valores]
        if valores.get('email'):
            intentos.append(dict(valores, email=False))
        for intento in intentos:
            try:
                with request.env.cr.savepoint():
                    return guardar(intento)
            except ValidationError:
                continue
        raise UserError(NO_SE_PUDO_CREAR) from None

    @staticmethod
    def _pin_nuevo(datos, celular):
        pin = (datos.get('pin') or '').strip()
        problema = R.problema_del_pin(pin, celular)
        if problema:
            raise UserError(R.EXPLICACION_PIN[problema])
        if pin != (datos.get('pin2') or '').strip():
            raise UserError('Los dos PIN no coinciden. Escríbelo otra vez.')
        return pin

    @staticmethod
    def _cumple(datos):
        cumple = ''
        if datos.get('cumple_mes') and datos.get('cumple_dia'):
            mes, dia = R.entero_ascii(datos['cumple_mes']), R.entero_ascii(datos['cumple_dia'])
            cumple = f'{mes:02d}-{dia:02d}' if mes is not None and dia is not None else 'x'   # «x»: no existe
        if not R.cumple_valido(cumple):
            raise UserError('Esa fecha de cumpleaños no existe.')
        return cumple

    def _reclamar(self, ficha, datos, apellido, correo, cumple, pin, celular):
        """El celular ya tiene ficha: la persona compró antes (o le escribió a Juan) y sus puntos le esperan.

        Para ponerle PIN a una ficha que tiene algo que cuidar hace falta el código de socio impreso en su factura
        (``_dcasa_reclamar_exige_codigo``: puntos, compras, cualquier asiento de socios o de vendedores, o ser
        vendedor del programa). Si no se puede reclamar aquí, la respuesta es SIEMPRE la misma (``YA_ESTA``)."""
        codigo = R.codigo_normal(datos.get('codigo'))
        # En bytes: con una «ñ» en el texto, ``consteq`` de str lanza TypeError (500 solo si el celular tenía ficha con
        # código: un buscador de quién es cliente). Un código que no es ASCII simplemente no coincide.
        codigo_ok = bool(ficha.dcasa_socio_codigo and codigo) and consteq(codigo.encode(),
                                                                         ficha.dcasa_socio_codigo.encode())
        exige_codigo = ficha._dcasa_reclamar_exige_codigo()
        if (not ficha.active or ficha.dcasa_reclamada or ficha.dcasa_socio_estado != 'activo'
                or (ficha.dcasa_celular and ficha.dcasa_celular != celular) or (exige_codigo and not codigo_ok)):
            raise UserError(YA_ESTA)
        valores = {
            'dcasa_terminos_version': R.VERSION_TERMINOS,
            'dcasa_terminos_aceptados_en': fields.Datetime.now(),
        }
        # Solo se completa lo que falta: la ficha manda.
        if correo and not ficha.email and ficha._dcasa_correo_se_puede_corregir():   # no a la cuenta de un usuario
            valores['email'] = correo
        if cumple and not ficha.dcasa_cumple:
            valores['dcasa_cumple'] = cumple
        if apellido and len((ficha.name or '').split()) < 2:
            valores['name'] = f'{ficha.name} {apellido}'.strip()
        if not ficha.dcasa_celular:
            valores['dcasa_celular'] = celular   # desde hoy entra con este celular: es la llave de su ficha
        self._guardar_ficha(ficha.write, valores)
        ficha._dcasa_asegurar_ficha(creado_por='qr')
        ficha._dcasa_guardar_pin(pin)
        # Quién reclamó la cuenta, cuándo y por dónde queda en la ficha (auditoría 2026-12-03).
        ficha._dcasa_dejar_rastro(
            'Entró por primera vez a su cuenta desde la web (registro en /socios) y eligió su PIN. '
            + ('Dio el código de socio de su factura.' if exige_codigo else
               'La ficha no tenía compras ni puntos: no hizo falta el código de la factura.'))
        ficha._dcasa_revisar_misiones('socio')   # «registrarse» y lo que ya hubiera hecho (nunca falla)
        return ficha

    # ------------------------------------------------------------------------
    # Cuenta unificada: el usuario de la tienda activa el programa en su misma ficha
    # ------------------------------------------------------------------------

    @http.route('/socios/activar', type='http', auth='user', website=True, methods=['POST'], sitemap=False)
    def activar(self, **datos):
        """El usuario de la tienda elige un PIN y acepta los términos: su ficha pasa a ser socio.

        La sesión de la tienda ya prueba quién es, así que no se le pide el código de la factura
        aunque tenga puntos esperando: esos puntos son de esta misma ficha.
        """
        if self._socio():
            return request.redirect('/socios/cuenta')
        ficha = self._ficha_de_la_tienda()
        celular = self._celular_para_activar(ficha) if ficha else ''
        if not celular:
            return request.redirect('/socios')
        valores = {'ficha': ficha, 'celular': celular, 'meses': MESES, 'datos': datos}
        try:
            if not datos.get('acepta'):
                raise UserError('Para entrar al programa hay que aceptar los términos.')
            if ficha.dcasa_socio_estado != 'activo':
                raise UserError('Tu cuenta está suspendida. Escríbenos por WhatsApp y lo revisamos.')
            pin = self._pin_nuevo(datos, celular)
            cumple = self._cumple(datos)
        except UserError as error:
            valores['error'] = error.args[0]
            return self._render('dcasa_socios.socios_activar', valores)
        cambios = {
            'dcasa_terminos_version': R.VERSION_TERMINOS,
            'dcasa_terminos_aceptados_en': fields.Datetime.now(),
        }
        if not ficha.dcasa_celular:
            cambios['dcasa_celular'] = celular
        if cumple and not ficha.dcasa_cumple:
            cambios['dcasa_cumple'] = cumple
        ficha.write(cambios)
        ficha._dcasa_asegurar_ficha(creado_por='tienda')
        try:
            ficha._dcasa_guardar_pin(pin)
        except R.FaltaConfigurar:
            valores['error'] = 'El programa aún no está listo. Escríbenos por WhatsApp.'
            return self._render('dcasa_socios.socios_activar', valores)
        ficha._dcasa_dejar_rastro('Activó sus puntos desde su cuenta de la tienda en línea (con su correo y su '
                                  'contraseña) y eligió su PIN.')
        ficha._dcasa_revisar_misiones('socio')   # «registrarse» y lo que ya hubiera hecho (nunca falla)
        self._avisar('¡Listo! Ya eres socio de D’CASA. Tus compras en la tienda suman puntos aquí.', 'success')
        return request.redirect('/socios/cuenta')

    # ------------------------------------------------------------------------
    # Mi cuenta
    # ------------------------------------------------------------------------

    @http.route('/socios/cuenta', type='http', auth='public', website=True, sitemap=False)
    def cuenta(self, **kwargs):
        socio = self._socio()
        if not socio:
            return request.redirect('/socios')
        if socio.dcasa_pin_temporal:
            return request.redirect('/socios/pin')
        env = request.env
        saldo = socio.dcasa_saldo
        link = f'{request.httprequest.host_url.rstrip("/")}/r/{socio.dcasa_socio_codigo}'
        texto = (f"Te invito a D'CASA Panamá: muebles, colchones y todo para tu casa. Regístrate con mi "
                 f"código {socio.dcasa_socio_codigo} y con tu primera compra ganamos los dos: {link}")
        Canje = env['dcasa.canje'].sudo()
        return self._render('dcasa_socios.socios_cuenta', {
            'socio': socio,
            'saldo': saldo,
            'movimientos': env['dcasa.movimiento'].sudo().search([('partner_id', '=', socio.id)], limit=30),
            'premios': env['dcasa.premio']._catalogo(),
            'canjes': Canje.search([('partner_id', '=', socio.id), ('estado', '=', 'solicitado')]),
            'historial': Canje.search([('partner_id', '=', socio.id), ('estado', '!=', 'solicitado')], limit=10),
            'ahijados': socio.dcasa_ahijado_ids.sudo().filtered('active'),
            'link': link,
            'whatsapp': whatsapp.enlace(None, texto),
            'qr': f'/report/barcode/?barcode_type=QR&value={quote(link, safe="")}&width=220&height=220',
        })

    @http.route('/socios/premios', type='http', auth='public', website=True, sitemap=True)
    def premios(self, **kwargs):
        """El catálogo de premios, público: lo que arma Gerencia en Socios > Premios, por niveles («Hasta N pts»).
        Pedir exige sesión; al visitante no se le enseña ningún saldo."""
        socio = self._socio()
        if socio and self._falta_elegir_pin(socio):   # con el PIN temporal no se ve el saldo ni los códigos
            return self._a_elegir_pin()
        Canje = request.env['dcasa.canje'].sudo()
        # Niveles, candados y la meta salen de un solo sitio (models/premios.py), con lo que el socio puede USAR hoy.
        catalogo = request.env['dcasa.premio']._dcasa_catalogo_por_niveles(socio)
        respuesta = self._render('dcasa_socios.socios_premios', dict(
            catalogo,
            socio=socio,
            saldo=socio.dcasa_saldo if socio else 0,
            # Lo que puede pedir HOY: los puntos de misiones esperan a su primera compra con puntos.
            canjeable=socio._dcasa_saldo_canjeable() if socio else 0,
            canjes=Canje.search([('partner_id', '=', socio.id), ('estado', '=', 'solicitado')],
                                order='expira_en asc, id asc') if socio else Canje,
            historial=Canje.search([('partner_id', '=', socio.id), ('estado', '!=', 'solicitado')], limit=10)
            if socio else Canje,
        ))
        if socio:
            self._pagina_privada(respuesta)
        return respuesta

    @staticmethod
    def _pagina_privada(respuesta):
        """Una página con datos de una persona: ni el navegador ni el borde la guardan, y no se indexa."""
        respuesta.headers['Cache-Control'] = 'no-store'
        respuesta.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return respuesta

    @http.route('/socios/canjear', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def canjear(self, premio_id=None, volver='cuenta', **kwargs):
        socio = self._socio()
        if not socio:
            return request.redirect('/socios')
        if self._falta_elegir_pin(socio):
            return self._a_elegir_pin()
        premio = premio_pedido(premio_id)
        Canje = request.env['dcasa.canje']
        try:
            if not premio:
                raise UserError('Ese premio ya no está disponible. Elige otro.')
            if premio.libre:
                raise UserError('Ese premio no se puede pedir desde aquí.')
            # Dos toques seguidos a «Pedir»: el segundo no pide otro ni enseña un error, lleva al mismo ticket.
            canje = Canje._dcasa_pendiente_de(socio, premio)
            if not canje:
                # Solo lo que se le enseña a un socio: con el número de un premio de vendedores (o de uno agotado) a
                # mano no se pide (revisión adversarial, 2026-12-04).
                if premio not in request.env['dcasa.premio']._catalogo():
                    raise UserError('Ese premio ya no está disponible. Elige otro.')
                canje = Canje._pedir(socio, premio)
        except UserError as error:
            self._avisar(error.args[0], 'danger')
            return request.redirect(VOLVER.get(volver, VOLVER['cuenta']))
        # Al ticket: el código bien grande, qué es y hasta cuándo vale (lo que enseña en el mostrador).
        return request.redirect(canje._dcasa_ticket()['url'])

    @http.route('/socios/canjes/<string:codigo>', type='http', auth='public', website=True, sitemap=False)
    def ticket(self, codigo, **kwargs):
        """El ticket de un premio pedido. Solo lo ve su dueño: el de otra persona responde igual que uno que no
        existe (404), para que nadie pruebe códigos."""
        socio = self._socio()
        if not socio:
            return request.redirect('/socios')
        if self._falta_elegir_pin(socio):   # con el PIN temporal tampoco se ve el código de un premio pedido
            return self._a_elegir_pin()
        canje = request.env['dcasa.canje'].sudo().search([
            ('codigo', '=', R.codigo_normal(codigo)), ('partner_id', '=', socio.id)], limit=1)
        if not canje:
            raise request.not_found()
        return self._pagina_privada(self._render('dcasa_socios.socios_ticket', {
            'socio': socio, 'canje': canje, 'ticket': canje._dcasa_ticket()}))

    @http.route('/socios/canjes/<string:codigo>/cancelar', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def cancelar_canje(self, codigo, volver='cuenta', **kwargs):
        socio = self._socio()
        if not socio:
            return request.redirect('/socios')
        if self._falta_elegir_pin(socio):
            return self._a_elegir_pin()
        canje = request.env['dcasa.canje'].sudo().search([
            ('codigo', '=', R.codigo_normal(codigo)), ('partner_id', '=', socio.id), ('estado', '=', 'solicitado'),
        ], limit=1)
        if canje and canje.origen == 'web':
            self._avisar('Ese premio está en tu carrito de la tienda web: quítalo desde el carrito.', 'danger')
        elif canje:
            canje._cancelar_por_socio()
            self._avisar('Listo: cancelaste el premio y tus puntos volvieron.', 'success')
        return request.redirect(VOLVER.get(volver, VOLVER['cuenta']))

    @http.route('/socios/pin', type='http', auth='public', website=True, methods=['GET', 'POST'], sitemap=False)
    def cambiar_pin(self, **datos):
        socio = self._socio()
        if not socio:
            return request.redirect('/socios')
        if request.httprequest.method != 'POST':
            return self._render('dcasa_socios.socios_pin', {'socio': socio})
        error = None
        if not socio.dcasa_pin_temporal:
            # El PIN actual equivocado cuenta como en el login (antes no contaba: con una sesión abierta se podía
            # probar sin fin). Con el candado puesto, no se prueba.
            if socio._dcasa_bloqueada():
                espera = R.cuanto_queda(socio.dcasa_bloqueado_hasta, fields.Datetime.now())
                error = f'Por seguridad, espera {espera} antes de volver a intentar.'
            elif not socio._dcasa_pin_correcto(datos.get('actual')):
                socio._dcasa_registrar_fallo()
                error = 'Tu PIN actual no es ese.'
        nuevo = (datos.get('nuevo') or '').strip()
        problema = R.problema_del_pin(nuevo, socio.dcasa_celular or '')
        if not error and problema:
            error = R.EXPLICACION_PIN[problema]
        if not error and nuevo != (datos.get('nuevo2') or '').strip():
            error = 'Los dos PIN no coinciden.'
        if error:
            return self._render('dcasa_socios.socios_pin', {'socio': socio, 'error': error})
        socio._dcasa_guardar_pin(nuevo)
        if self._socio_por_pin() or not self._socio_de_la_tienda():
            self._iniciar_sesion(socio)
        self._avisar('Tu PIN nuevo quedó guardado.', 'success')
        return request.redirect('/socios/cuenta')

    # ------------------------------------------------------------------------
    # «Olvidé mi PIN» y «Tengo un código»: el cliente elige un PIN nuevo sin que nadie del equipo lo vea
    # (models/acceso.py). Todas cuelgan de /socios/pin/: el borde les pone el mismo freno de intentos que al login.
    # ------------------------------------------------------------------------

    def _whatsapp_de_ayuda(self):
        """«Escríbenos por WhatsApp» con el mensaje ya escrito, o '' si la empresa no tiene número."""
        numero = R.solo_digitos(request.env.company.sudo()._dcasa_whatsapp())
        if len(numero) == 8:   # número de Panamá sin el código de país
            numero = f'507{numero}'
        return whatsapp.enlace(numero, TEXTO_OLVIDE) if numero else ''

    def _pagina_pin(self, paso, valores=None):
        """Una página de «Olvidé mi PIN» (``paso``: olvide, enviado, codigo, abrir, nuevo o no_sirve). Nunca se guarda
        ni se indexa, y no manda de dónde viene. dcasa_mi_cuenta la pinta con su marco."""
        valores = dict(valores or {}, paso=paso, titulo=TITULOS_PIN[paso])
        valores.setdefault('whatsapp_ayuda', self._whatsapp_de_ayuda())
        valores.setdefault('volver', '/socios')
        return self._sin_guardar(self._render('dcasa_socios.socios_pin_ayuda', valores))

    @staticmethod
    def _sin_guardar(respuesta):
        respuesta.headers['Cache-Control'] = 'no-store'
        respuesta.headers['X-Robots-Tag'] = 'noindex, nofollow'
        respuesta.headers['Referrer-Policy'] = 'no-referrer'
        return respuesta

    @http.route(OLVIDE, type='http', auth='public', website=True, methods=['GET', 'POST'], sitemap=False,
                captcha='socios_olvide')
    def olvide_pin(self, celular='', **kwargs):
        """El cliente escribe su celular y, si su cuenta tiene correo, le llega un enlace para elegir un PIN nuevo.
        La página contesta SIEMPRE lo mismo, exista o no ese celular: no es un buscador de quién es cliente. Si los
        correos a clientes no están saliendo, no se ofrece el correo: se le dice que escriba por WhatsApp."""
        Partner = request.env['res.partner'].sudo()
        correos = Partner._dcasa_correos_a_clientes()
        celular = celular if isinstance(celular, str) else ''
        if request.httprequest.method != 'POST' or not correos:
            return self._pagina_pin('olvide', {'correos': correos})
        normal = R.celular_de_mostrador(celular)
        if not normal:
            return self._pagina_pin('olvide', {
                'correos': correos, 'celular': celular,
                'error': 'Ese número de celular no parece de Panamá. Son 8 números, como 6026-1919.'})
        Partner._dcasa_olvide_pin(normal)
        return self._pagina_pin('enviado', {'celular_fmt': R.celular_fmt(normal), 'minutos': R.MINUTOS_ENLACE_PIN})

    @http.route(PIN_CODIGO, type='http', auth='public', website=True, methods=['GET', 'POST'], sitemap=False,
                captcha='socios_codigo')
    def pin_codigo(self, celular='', codigo='', **kwargs):
        """El código que le dictaron en la tienda, con su celular. Si coincide, pasa a elegir su PIN."""
        valores = {'minutos': R.MINUTOS_CODIGO_PIN}
        if request.httprequest.method != 'POST':
            return self._pagina_pin('codigo', valores)
        ficha = request.env['res.partner'].sudo()._dcasa_acceso_por_codigo(celular, codigo)
        if not ficha:
            request.session.pop(SESSION_PIN_NUEVO, None)
            valores.update(celular=celular if isinstance(celular, str) else '', error=(
                'Ese celular y ese código no coinciden, o el código ya venció. Revisa los números o pide otro en la '
                'tienda.'))
            return self._pagina_pin('codigo', valores)
        request.session[SESSION_PIN_NUEVO] = ficha._dcasa_acceso_pase()
        return request.redirect(PIN_NUEVO)

    @http.route('/socios/pin/abrir', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def pin_abrir(self, enlace='', **kwargs):
        """El enlace del correo o del WhatsApp lleva su secreto DESPUÉS del «#» (así no queda en el registro de ningún
        servidor ni viaja a otros sitios): la página lo lee y lo manda aquí. Si sirve, pasa a elegir su PIN. No se
        gasta al abrirlo (lo abre también el revisor de enlaces del correo): se gasta al guardar el PIN."""
        ficha = request.env['res.partner'].sudo()._dcasa_acceso_por_enlace(enlace)
        if not ficha:
            request.session.pop(SESSION_PIN_NUEVO, None)
            return self._pagina_pin('no_sirve')
        request.session[SESSION_PIN_NUEVO] = ficha._dcasa_acceso_pase()
        return request.redirect(PIN_NUEVO)

    @http.route(PIN_NUEVO, type='http', auth='public', website=True, methods=['GET', 'POST'], sitemap=False)
    def pin_nuevo(self, **datos):
        """«Elige tu PIN»: con el enlace o el código ya comprobados (el pase de la sesión). Al guardarlo se gasta el
        acceso, se quita el candado y entra a su cuenta."""
        Partner = request.env['res.partner'].sudo()
        pase = request.session.get(SESSION_PIN_NUEVO)
        ficha = Partner._dcasa_acceso_por_pase(pase)
        enviado = request.httprequest.method == 'POST'
        if not ficha:
            request.session.pop(SESSION_PIN_NUEVO, None)
            # Sin pase: la página busca el enlace después del «#» y lo manda a /socios/pin/abrir.
            return self._pagina_pin('no_sirve' if enviado else 'abrir')
        valores = {'pide_terminos': ficha._dcasa_acceso_pide_terminos()}
        if not enviado:
            return self._pagina_pin('nuevo', valores)
        try:
            ficha._dcasa_acceso_elegir_pin(datos.get('pin'), datos.get('pin2'), acepta=bool(datos.get('acepta')))
        except UserError as error:
            if not ficha._dcasa_acceso_pendiente():   # se anuló por intentos, o venció mientras escribía
                request.session.pop(SESSION_PIN_NUEVO, None)
                return self._pagina_pin('no_sirve', {'error': error.args[0]})
            valores['error'] = error.args[0]
            return self._pagina_pin('nuevo', valores)
        except R.FaltaConfigurar:
            valores['error'] = 'El programa aún no está listo. Escríbenos por WhatsApp.'
            return self._pagina_pin('nuevo', valores)
        request.session.pop(SESSION_PIN_NUEVO, None)
        self._iniciar_sesion(ficha)
        self._avisar('Tu PIN nuevo quedó guardado. Ya estás en tu cuenta.', 'success')
        return request.redirect('/socios/cuenta')

    @http.route('/socios/terminos', type='http', auth='public', website=True, sitemap=True)
    def terminos(self, **kwargs):
        return self._render('dcasa_socios.socios_terminos')

    # ------------------------------------------------------------------------
    # Puntos en el carrito de la tienda web
    # ------------------------------------------------------------------------

    @http.route('/socios/carrito/usar', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def carrito_usar(self, premio_id=None, puntos=None, **kwargs):
        """«Usar mis puntos» en el carrito: pide el canje y lo aplica a la orden. El que paga es el
        usuario de la tienda con sesión (``request.cart`` es su carrito)."""
        orden = request.cart
        if not orden:
            self._avisar('Tu carrito está vacío.', 'danger')
            return request.redirect('/shop/cart')
        premio = premio_pedido(premio_id)
        cuantos = R.entero_ascii(puntos)
        try:
            canje = orden._dcasa_usar_puntos_web(premio=premio, puntos=cuantos)
        except UserError as error:
            self._avisar(error.args[0], 'danger')
        else:
            self._avisar(f'Listo: {R.como_dolares(R.a_centavos(canje.valor))} de descuento con '
                         f'{R.como_puntos(canje.puntos)} puntos. Si quitas el premio, los puntos vuelven.',
                         'success')
        return request.redirect('/shop/cart')

    @http.route('/socios/carrito/quitar', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def carrito_quitar(self, **kwargs):
        orden = request.cart
        if orden and orden._dcasa_lineas_premio():
            orden._dcasa_quitar_puntos_web()
            self._avisar('Quitaste el premio del carrito: tus puntos volvieron.', 'success')
        return request.redirect('/shop/cart')
