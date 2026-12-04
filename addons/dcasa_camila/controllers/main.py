"""``/novedades/si``: el enlace «¿Te avisamos de lo nuevo? Sí, quiero» del pie de la factura y de la bienvenida.

* **GET** (el enlace del correo) solo muestra la página con la marca y el botón «Sí, quiero»: los filtros de correo
  de algunas empresas abren los enlaces solos para revisarlos, y eso no puede contar como un «sí».
* **POST** (el botón, con el token de la sesión contra CSRF) anota el permiso y muestra «¡Gracias!».
* El enlace va firmado con el secreto de la base (HMAC): sin la firma, vencido o si la ficha ya cambió de correo,
  no sirve. Con baja, no se vuelve a dar de alta (la baja es final).
* Nunca se guarda en el borde ni en el navegador (``no-store``) y no se indexa.
"""
import base64
import hmac

from odoo import http
from odoo.http import request

TITULOS = {
    'confirmar': '¿Te avisamos de lo nuevo?',
    'gracias': '¡Listo, gracias!',
    'ya': 'Ya estás en la lista',
    'baja': 'Te diste de baja',
    'invalido': 'Este enlace ya no sirve',
}


class NovedadesDcasa(http.Controller):

    @http.route('/novedades/si', type='http', auth='public', website=True, methods=['GET', 'POST'], sitemap=False)
    def novedades_si(self, t=None, **_kwargs):
        Camila = request.env['dcasa.camila'].sudo()
        if request.httprequest.method == 'POST':
            estado = Camila._enlace_confirmar(t)
        else:
            estado = Camila._enlace_leer(t)[0]
        website = request.website
        respuesta = request.render('dcasa_camila.pagina_novedades', {
            'estado': estado,
            'titulo': TITULOS[estado],
            'token': t if estado == 'confirmar' else '',
            'whatsapp': website._dcasa_whatsapp_url("Hola D'CASA, quiero saber de lo nuevo."),
        })
        respuesta.headers['Cache-Control'] = 'no-store'
        respuesta.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return respuesta


UN_ANIO = 'public, max-age=31536000, immutable'


def _no_existe():
    return request.make_response('Not Found', status=404, headers=[
        ('Content-Type', 'text/plain'), ('Cache-Control', 'no-store')])


class ImagenDeCampana(http.Controller):
    """``GET /dcasa/img/camila/<campaña>/foto.jpg?v=<versión>``: la imagen de un correo libre de Camila.

    Los programas de correo la piden sin sesión, así que es pública; la versión (la huella del archivo) va en la
    dirección: sin ella o con otra, 404 (nadie recorre las campañas adivinando números, y una imagen cambiada tiene
    otra dirección). Es JPEG siempre (se convirtió al subirla), inmutable por un año, y va bajo ``/dcasa/img/`` con
    ``?v=`` para que el borde la guarde (``edge/src/routing.ts``): cuando sale una campaña la piden muchos a la vez.
    Sin ``website=True`` ni sesión: una respuesta con cookie no se guarda en el borde."""

    @http.route('/dcasa/img/camila/<int:campana_id>/foto.jpg', type='http', auth='public', methods=['GET', 'HEAD'],
                save_session=False)
    def imagen(self, campana_id, v=None, **_kwargs):
        if not 0 < campana_id < 2**31 or not isinstance(v, str) or not v:
            return _no_existe()
        campana = request.env['dcasa.camila.campana'].sudo().browse(campana_id).exists()
        version = (campana.imagen_version or '') if campana else ''
        if not version or not hmac.compare_digest(v.encode('utf-8'), version.encode('utf-8')):
            return _no_existe()
        etag = f'"{version}"'
        cabeceras = [('Cache-Control', UN_ANIO), ('ETag', etag), ('X-Content-Type-Options', 'nosniff')]
        if etag in (request.httprequest.headers.get('If-None-Match') or ''):
            return request.make_response(b'', status=304, headers=cabeceras)
        datos = base64.b64decode(campana.imagen or b'')
        if not datos:
            return _no_existe()
        return request.make_response(datos, headers=[
            ('Content-Type', 'image/jpeg'), ('Content-Length', str(len(datos))), *cabeceras])
