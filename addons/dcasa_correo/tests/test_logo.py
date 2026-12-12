"""El logo de los correos de D'CASA (pedido del dueño, 2026-12-12: «los correos llegan sin el logo»).

Lo que se verificó y lo que cuida esta prueba, con las plantillas de verdad (factura, cotización, bienvenida y la
prueba, tal como quedan en la cola de Odoo y como salen hacia Resend):

* el logo es UNA imagen con dirección absoluta, pública y con ``https`` (nunca relativa, ni ``localhost``, ni ``http``);
* es un PNG chico (≤ 200 KB; hoy ~4 KB) y su ruta es de un estático de módulo: el borde (``edge/``) los sirve sin sesión
  ni cookies y los guarda en su caché (``edge/test/correo-logo.test.ts`` lee ``RUTA_LOGO`` de ``correo.py``);
* un correo de Odoo con su capa de siempre (``mail.mail_notification_light``) también sale con el logo absoluto;
* con el ajuste «Logo dentro del correo» (apagado de fábrica) el logo viaja además dentro del correo, y si Resend no lo
  acepta, el correo sale otra vez con el logo enlazado: el logo nunca deja sin factura a un cliente.
"""
import base64
import io
import os
import re
from unittest.mock import patch

from lxml import html
from PIL import Image

from odoo import Command
from odoo.tests import BaseCase, tagged
from odoo.tools import file_open

from ..models.correo import CID_LOGO, P_LOGO_INCRUSTADO, RUTA_LOGO, https_si_es_publica, origen_publico_de_staging
from ..models.resend import NOMBRE_LOGO, SesionResend, incrustar_logo
from .common import CLAVE, PDF, CorreoCase, respuesta

PUBLICA = 'https://dcasapty.com'
URL_LOGO = f'{PUBLICA}{RUTA_LOGO}'
# Lo mismo que ``CACHEABLE_PATTERNS`` de ``edge/src/routing.ts`` para los estáticos de los módulos.
PATRON_ESTATICO_DEL_BORDE = re.compile(r'^/[a-z0-9_]+/static/')


def _logo(arbol):
    (imagen,) = arbol.xpath('//img')
    return imagen


@tagged('post_install', '-at_install')
class TestLogoEnLosCorreosDeVerdad(CorreoCase):

    def setUp(self):
        super().setUp()
        website = self.env['website'].search([('company_id', '=', self.company.id)], limit=1)
        website.domain = PUBLICA
        self.ICP.set_param('web.base.url', PUBLICA)

    def en_la_cola(self, registro, plantilla, tipo):
        """El correo tal como queda en la cola de Odoo (con la capa de D'CASA ya aplicada)."""
        destino = registro if registro._name == 'res.partner' else registro.partner_id
        self.encender()
        self.env['dcasa.correo'].sudo()._postear(registro, self.env.ref(plantilla), destino, tipo=tipo)
        return self.correos_de(registro)[-1]

    def los_correos(self):
        factura = self.factura()
        self.pagar(factura, contexto={'dcasa_sin_correo_auto': True})
        orden = self.env['sale.order'].create({
            'partner_id': self.ana.id,
            'order_line': [Command.create({'product_id': self.mueble.id, 'product_uom_qty': 1})]})
        return {
            'bienvenida': self.en_la_cola(self.ana, 'dcasa_correo.plantilla_bienvenida', 'bienvenida'),
            'factura': self.en_la_cola(factura, 'dcasa_correo.plantilla_factura', 'factura'),
            'cotizacion': self.en_la_cola(orden, 'dcasa_correo.plantilla_cotizacion', 'cotizacion'),
        }

    def test_cada_correo_trae_el_logo_con_direccion_absoluta_publica_y_segura(self):
        for nombre, correo in self.los_correos().items():
            with self.subTest(correo=nombre):
                # Lo que Odoo manda de verdad: el cuerpo que prepara para enviar, no solo el guardado.
                imagen = _logo(html.fromstring(correo._prepare_outgoing_body()))
                self.assertEqual(imagen.get('src'), URL_LOGO)
                self.assertTrue(imagen.get('src').startswith('https://'), 'Nunca http ni una ruta relativa')
                self.assertNotIn('localhost', imagen.get('src'))
                self.assertEqual((imagen.get('width'), imagen.get('height')), ('150', '68'))
                self.assertEqual(imagen.get('alt'), "D'CASA Panamá", 'Sin imágenes se lee el nombre')
                enlace = imagen.getparent()
                self.assertEqual((enlace.tag, enlace.get('href')), ('a', PUBLICA))

    def test_el_logo_es_un_png_chico_servido_como_estatico_de_modulo(self):
        self.assertRegex(RUTA_LOGO, PATRON_ESTATICO_DEL_BORDE)
        self.assertTrue(RUTA_LOGO.endswith('.png'), 'PNG: Gmail no muestra un SVG')
        with file_open(RUTA_LOGO.lstrip('/'), 'rb') as archivo:
            crudo = archivo.read()
        imagen = Image.open(io.BytesIO(crudo))
        self.assertEqual(imagen.format, 'PNG')
        self.assertLessEqual(len(crudo), 200_000, 'Un logo de correo pesa poco')
        self.assertGreaterEqual(imagen.size[0], 300, 'El doble de los 150 px a los que se muestra')

    def test_un_http_guardado_sale_con_https_y_una_local_se_queda_local(self):
        website = self.env['website'].search([('company_id', '=', self.company.id)], limit=1)
        website.domain = 'http://dcasapty.com'
        self.assertEqual(self.env['dcasa.correo']._url_logo(), URL_LOGO)
        self.assertEqual(https_si_es_publica('http://localhost:8069'), 'http://localhost:8069')
        self.assertEqual(https_si_es_publica('http://192.168.1.5:8069'), 'http://192.168.1.5:8069')
        self.assertEqual(https_si_es_publica('https://dcasapty.com'), PUBLICA)

    def test_un_correo_de_odoo_con_su_capa_de_siempre_tambien_sale_con_el_logo_absoluto(self):
        """«Documento»: lo que una persona del equipo escribe en una venta. Usa la capa de Odoo, que pone el logo como
        ``/logo.png?company=…`` (relativo): al salir, Odoo lo completa con ``web.base.url`` (https://dcasapty.com)."""
        with file_open('dcasa_base/static/img/logo.png', 'rb') as archivo:
            self.company.logo = base64.b64encode(archivo.read())
        self.assertFalse(self.company.uses_default_logo)
        orden = self.env['sale.order'].create({
            'partner_id': self.ana.id,
            'order_line': [Command.create({'product_id': self.mueble.id, 'product_uom_qty': 1})]})
        orden.with_user(self.admin).message_post(
            body='Hola, tu pedido está listo.', message_type='comment', subtype_xmlid='mail.mt_comment',
            partner_ids=self.ana.ids, email_layout_xmlid='mail.mail_notification_light')
        (correo,) = self.correos_de(orden)
        imagen = _logo(html.fromstring(correo._prepare_outgoing_body()))
        self.assertEqual(imagen.get('src'), f'{PUBLICA}/logo.png?company={self.company.id}')
        self.assertEqual(imagen.get('alt'), self.company.name)


@tagged('post_install', '-at_install')
class TestLogoEnStaging(CorreoCase):
    """Staging no tiene dominio propio: ``staging.dcasapty.com`` no existe en DNS (verificado el 2026-12-12) y no apunta
    al Worker, así que el correo que sale de staging (la prueba, la de Camila) traía el logo y los enlaces de un sitio
    que no abre. Allí se usa la dirección ``workers.dev`` que el entorno ya da como suya (``TIENDA_AVISO_URL``)."""

    AVISO = 'https://dcasa-staging.dcasapty.workers.dev/__edge/tienda/regenerar'
    WORKERS = 'https://dcasa-staging.dcasapty.workers.dev'

    def setUp(self):
        super().setUp()
        website = self.env['website'].search([('company_id', '=', self.company.id)], limit=1)
        website.domain = 'https://staging.dcasapty.com'
        self.ICP.set_param('web.base.url', 'https://staging.dcasapty.com')

    def entorno(self, entorno, aviso=None):
        variables = {'DCASA_ENTORNO': entorno}
        if aviso is not None:
            variables['TIENDA_AVISO_URL'] = aviso
        return patch.dict(os.environ, variables)

    def test_en_staging_el_logo_y_los_enlaces_usan_la_direccion_que_si_abre(self):
        with self.entorno('staging', self.AVISO):
            correo = self.env['dcasa.correo']
            self.assertEqual(correo._url_logo(), f'{self.WORKERS}{RUTA_LOGO}')
            enlaces = correo._enlaces()
            self.assertEqual((enlaces['base'], enlaces['logo']), (self.WORKERS, f'{self.WORKERS}{RUTA_LOGO}'))
            self.assertTrue(enlaces['cuenta'].startswith(f'{self.WORKERS}/'))
            mensaje = self.env['mail.message'].sudo().create({
                'body': '<p>Prueba</p>', 'subject': 'Correo de prueba', 'model': 'res.partner', 'res_id': self.ana.id})
            arbol = html.fromstring(str(self.env['ir.qweb'].sudo()._render(
                'dcasa_correo.layout_correo', {'message': mensaje, 'record': self.ana, 'company': self.company},
                minimal_qcontext=True)))
            self.assertEqual(_logo(arbol).get('src'), f'{self.WORKERS}{RUTA_LOGO}')

    def test_en_produccion_esa_variable_se_ignora_siempre(self):
        with self.entorno('produccion', self.AVISO):
            self.assertEqual(self.env['dcasa.correo']._url_logo(), f'https://staging.dcasapty.com{RUTA_LOGO}')

    def test_staging_sin_la_variable_o_con_una_mala_queda_como_estaba(self):
        esperado = f'https://staging.dcasapty.com{RUTA_LOGO}'
        for aviso in (None, '', 'http://dcasa-staging.dcasapty.workers.dev/x', 'https://localhost:8069/x',
                      'https://usuario:clave@dcasa-staging.dcasapty.workers.dev/x', 'https://sitio.example.com:99999/x'):
            with self.subTest(aviso=aviso), self.entorno('staging', aviso):
                self.assertEqual(self.env['dcasa.correo']._url_logo(), esperado)

    def test_origen_publico_de_staging(self):
        self.assertEqual(origen_publico_de_staging(self.AVISO), self.WORKERS)
        self.assertEqual(origen_publico_de_staging('https://Staging.Ejemplo.com:8443/a?b=1'),
                         'https://staging.ejemplo.com:8443')
        self.assertEqual(origen_publico_de_staging('https://staging.ejemplo.com:443/'), 'https://staging.ejemplo.com')
        for mala in ('', None, 'dcasa-staging.dcasapty.workers.dev', 'http://staging.ejemplo.com', 'https://10.0.0.5/x',
                     'https://u@staging.ejemplo.com/x', 'https://staging.ejemplo.com:abc/'):
            with self.subTest(mala=mala):
                self.assertEqual(origen_publico_de_staging(mala), '')


@tagged('post_install', '-at_install')
class TestLogoDentroDelCorreo(CorreoCase):
    """El ajuste «Logo dentro del correo»: apagado de fábrica."""

    def setUp(self):
        super().setUp()
        website = self.env['website'].search([('company_id', '=', self.company.id)], limit=1)
        website.domain = PUBLICA
        self.ICP.set_param('web.base.url', PUBLICA)

    def enviar_factura(self):
        """La factura pagada con su PDF, como la arma la cola, esperando en la cola de Odoo."""
        self.encender()
        factura = self.factura()
        self.pagar(factura)
        self.procesar()
        (correo,) = self.correos_de(factura)
        return correo

    def test_de_fabrica_esta_apagado_y_el_logo_solo_va_enlazado(self):
        self.assertFalse(self.env['dcasa.correo']._config()['logo_incrustado'])
        self.assertIsNone(self.env['dcasa.correo']._sesion().logo)
        correo = self.enviar_factura()
        with self.transporte():
            correo.send()
        (llamada,) = self.post.call_args_list
        datos = llamada.kwargs['json']
        self.assertIn(f'src="{URL_LOGO}"', datos['html'])
        self.assertNotIn('cid:', datos['html'])
        self.assertFalse([a for a in datos.get('attachments', []) if a.get('content_id')])

    def test_encendido_el_logo_viaja_dentro_del_correo_y_el_pdf_sigue_ahi(self):
        self.ICP.set_param(P_LOGO_INCRUSTADO, 'True')
        sesion = self.env['dcasa.correo']._sesion()
        url, contenido, cid = sesion.logo
        self.assertEqual((url, cid), (URL_LOGO, CID_LOGO))
        self.assertEqual(Image.open(io.BytesIO(contenido)).format, 'PNG')
        correo = self.enviar_factura()
        with self.transporte():
            correo.send()
        (llamada,) = self.post.call_args_list
        datos = llamada.kwargs['json']
        arbol = html.fromstring(datos['html'])
        self.assertEqual(_logo(arbol).get('src'), f'cid:{CID_LOGO}')
        self.assertEqual(_logo(arbol).get('alt'), "D'CASA Panamá", 'El alt sigue ahí por si no se muestra')
        self.assertNotIn(URL_LOGO, datos['html'])
        (en_linea,) = [a for a in datos['attachments'] if a.get('content_id')]
        self.assertEqual((en_linea['filename'], en_linea['content_id'], en_linea['content_type']),
                         (NOMBRE_LOGO, CID_LOGO, 'image/png'))
        self.assertEqual(base64.b64decode(en_linea['content']), contenido)
        (pdf,) = [a for a in datos['attachments'] if not a.get('content_id')]
        self.assertEqual(base64.b64decode(pdf['content']), PDF[0])

    def test_si_resend_rechaza_el_correo_con_el_logo_dentro_sale_de_nuevo_con_el_logo_enlazado(self):
        self.ICP.set_param(P_LOGO_INCRUSTADO, 'True')
        correo = self.enviar_factura()
        with self.transporte(respuesta(422, {'message': 'content_id no válido'}), respuesta(200)):
            correo.send()
        self.assertEqual(self.post.call_count, 2)
        primero, segundo = (c.kwargs for c in self.post.call_args_list)
        self.assertIn('cid:', primero['json']['html'])
        self.assertIn(f'src="{URL_LOGO}"', segundo['json']['html'])
        self.assertFalse([a for a in segundo['json'].get('attachments', []) if a.get('content_id')])
        self.assertNotEqual(primero['headers']['Idempotency-Key'], segundo['headers']['Idempotency-Key'])
        self.assertFalse(correo.exists(), 'Salió (sale de la cola al enviarse): el cliente recibe su factura igual')

    def test_un_error_temporal_de_resend_no_cambia_el_correo(self):
        """429 y 5xx se reintentan después con el correo como estaba; no se manda otra vez a la carrera."""
        self.ICP.set_param(P_LOGO_INCRUSTADO, 'True')
        correo = self.enviar_factura()
        with self.transporte(respuesta(500, {'message': 'caído'})), self.errores_de_envio():
            correo.send()
        self.assertEqual(self.post.call_count, 1)
        self.assertEqual(correo.state, 'exception')

    def test_sin_el_archivo_del_logo_el_correo_sale_enlazado(self):
        self.ICP.set_param(P_LOGO_INCRUSTADO, 'True')
        with patch('odoo.addons.dcasa_correo.models.correo.file_open', side_effect=FileNotFoundError('sin logo')):
            self.assertIsNone(self.env['dcasa.correo']._sesion().logo)


@tagged('post_install', '-at_install')
class TestIncrustarLogo(BaseCase):
    """``incrustar_logo`` es una función pura: sin base de datos."""

    def test_cambia_solo_la_imagen_del_logo_y_no_toca_lo_demas(self):
        datos = {'html': f'<a href="{PUBLICA}"><img src="{URL_LOGO}" alt="x"/></a><img src="{PUBLICA}/otra.png"/>',
                 'attachments': [{'filename': 'f.pdf', 'content': 'AAAA'}], 'subject': 'Hola'}
        nuevo = incrustar_logo(datos, URL_LOGO, b'PNG', 'cid1')
        self.assertIn('src="cid:cid1"', nuevo['html'])
        self.assertIn(f'src="{PUBLICA}/otra.png"', nuevo['html'])
        self.assertEqual(nuevo['subject'], 'Hola')
        self.assertEqual([a['filename'] for a in nuevo['attachments']], ['f.pdf', NOMBRE_LOGO])
        self.assertIn(URL_LOGO, datos['html'], 'El original no se toca')
        self.assertEqual(len(datos['attachments']), 1)

    def test_sin_el_logo_en_el_html_no_agrega_nada(self):
        datos = {'html': '<p>Hola</p>', 'to': ['a@example.com']}
        self.assertIs(incrustar_logo(datos, URL_LOGO, b'PNG', 'cid1'), datos)
        solo_texto = {'text': 'Hola'}
        self.assertIs(incrustar_logo(solo_texto, URL_LOGO, b'PNG', 'cid1'), solo_texto)
        self.assertIs(incrustar_logo(datos, '', b'PNG', 'cid1'), datos)

    def test_la_sesion_sin_logo_no_incrusta(self):
        sesion = SesionResend(CLAVE, {
            'remitente': 'ventas@dcasapty.com', 'nombre': 'D', 'responder_a': 'info@dcasapty.com',
            'a_clientes': True, 'entorno': 'produccion'})
        self.assertIsNone(sesion.logo)
