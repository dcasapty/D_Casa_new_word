"""El correo libre y «tus puntos» (pedido de la dueña, 2026-12-03): una imagen y el texto que escribe la persona, con la
marca; los datos de cada persona salen de su ficha y del libro de Socios al enviar; y todo por la MISMA campaña de
siempre: solo a quien dijo que sí, un correo una vez, con el tope de 15 días, aprobada por una persona, nunca desde
staging y nunca con los correos a clientes apagados. Resend es falso: nunca se llama al de verdad."""
import base64
import io
import re
from datetime import timedelta
from unittest.mock import patch

from lxml import html as lxml_html
from PIL import Image

from odoo import fields
from odoo.addons.dcasa_socios.models import reglas as SR
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from ..models import libre as L
from ..models import texto_libre as T
from .comun import CamilaComun
from .test_campana import estilo


def imagen(ancho=1600, alto=900, formato='JPEG', modo='RGB', color=(19, 64, 177)):
    """Una imagen de prueba en base64 (un color plano)."""
    salida = io.BytesIO()
    Image.new(modo, (ancho, alto), color).save(salida, format=formato)
    return base64.b64encode(salida.getvalue()).decode()


TEXTO = ('Hola:\n\nEste mes te esperamos con **ideas para tu sala**.\nMira lo que hay en [la tienda](/shop).\n\n'
         'Escríbenos y te ayudamos.')


class LibreComun(CamilaComun):

    def registro(self, campana):
        return self.env['dcasa.camila.campana'].browse(campana['id'])

    def enviar(self, campana, usuario=None):
        return self.Camila.with_user(usuario or self.marketing).enviar(campana['id'], campana['huella'])

    def segmento(self):
        return self.env['ir.config_parameter'].sudo().get_param('dcasa_camila.segmento_id')


@tagged('post_install', '-at_install')
class TestCorreoLibre(LibreComun):

    # -- Crear y escribir -----------------------------------------------------------------------------------------

    def test_nace_en_blanco_sin_productos_y_sin_ia(self):
        datos = self.Camila.with_user(self.marketing).nueva({'tipo': 'libre'})
        campana = datos['campana']
        self.assertEqual((campana['tipo'], campana['tipo_nombre'], campana['estado']),
                         ('libre', 'Correo libre', 'borrador'))
        self.assertEqual(campana['lineas'], [])
        self.assertEqual(campana['libre']['boton']['tipo'], 'whatsapp', 'De fábrica, «Escríbenos por WhatsApp»')
        self.assertEqual(campana['publico']['elegidos'], ['todos'])
        self.assertIn('Escribe el asunto del correo.', datos['bloqueos'])
        self.assertIn('Escribe el texto del correo.', datos['bloqueos'])
        self.assertFalse(self.resend.llamadas, 'Armar un borrador no habla con Resend')
        Camila = self.Camila.with_user(self.marketing)
        # La IA no escribe nada en un correo libre, y no hay «Volver a armar».
        with self.assertRaisesRegex(UserError, 'el texto lo escribes tú'):
            Camila.escribir(campana['id'], 'asunto')
        with self.assertRaisesRegex(UserError, 'el texto lo escribes tú'):
            Camila.sugerir_productos(campana['id'], 'una idea')
        with self.assertRaisesRegex(UserError, 'no se vuelve a armar'):
            Camila.armar(campana['id'])
        with self.assertRaisesRegex(UserError, 'No entendí qué tipo de correo'):
            Camila.nueva({'tipo': 'otro'})

    def test_el_correo_lleva_la_marca_la_imagen_el_texto_y_el_boton(self):
        self.website.dcasa_whatsapp_number = '+507 6026-1919'
        self.env.company.write({'street': 'Frente al Parque de Prueba', 'street2': False, 'city': 'La Chorrera'})
        campana = self.libre(asunto='Algo nuevo para tu sala', preencabezado='Te lo contamos en un minuto.',
                             titulo='Renueva tu sala', texto=TEXTO, imagen={'datos': imagen()},
                             imagen_alt='Una sala con un sofá azul')
        registro = self.registro(campana)
        cuerpo = self.Camila._html(registro, para_resend=True)
        minusculas = cuerpo.lower()
        for prohibido in ('gradient', 'box-shadow', 'text-shadow', '<script', '<style', 'javascript:', 'onerror'):
            self.assertNotIn(prohibido, minusculas)
        arbol = lxml_html.fromstring(cuerpo)
        # El marco de la marca: el logo, la banda azul con el título, el pie con los datos de la empresa y la baja.
        (logo, foto) = list(arbol.iter('img'))
        self.assertEqual(logo.get('src'), 'https://tienda.example.com/dcasa_base/static/img/logo.png')
        (titulo,) = arbol.iter('h1')
        self.assertEqual(titulo.text_content().strip(), 'Renueva tu sala')
        self.assertTrue(any('#1340b1' in estilo(td) for td in titulo.iterancestors('td')))
        # La imagen: dirección https completa con su versión, ancho fijo (nunca más ancha que el correo) y descripción.
        self.assertRegex(foto.get('src'),
                         rf'^https://tienda\.example\.com/dcasa/img/camila/{registro.id}/foto\.jpg\?v=[0-9a-f]{{16}}$')
        self.assertEqual((foto.get('width'), foto.get('alt')), ('600', 'Una sala con un sofá azul'))
        self.assertIn('max-width:600px', estilo(foto))
        self.assertIn('height:auto', estilo(foto))
        # El texto: párrafos, negrita y un enlace a la web de D'CASA con la marca de la campaña.
        (texto,) = arbol.xpath("//td[contains(@class, 'o_camila_texto_libre')]")
        self.assertEqual(len(texto.findall('p')), 3)
        self.assertEqual(texto.xpath('.//strong')[0].text_content(), 'ideas para tu sala')
        (enlace,) = texto.iter('a')
        self.assertEqual(enlace.get('href'), 'https://tienda.example.com/shop?utm_source=correo&utm_medium=email'
                                             f'&utm_campaign={registro.marca}')
        # El botón de fábrica: «Escríbenos por WhatsApp», amarillo y solo sobre la banda azul.
        amarillos = [td for td in arbol.iter('td') if '#fed00f' in estilo(td)]
        self.assertEqual(len(amarillos), 1)
        self.assertTrue(any('#1340b1' in estilo(padre) for padre in amarillos[0].iterancestors('td')))
        (boton,) = amarillos[0].iter('a')
        self.assertEqual(boton.text_content().strip(), 'Escríbenos por WhatsApp')
        self.assertTrue(boton.get('href').startswith('https://api.whatsapp.com/send?phone=50760261919&text='))
        self.assertIn(registro.marca, boton.get('href').replace('%20', ' ').replace('%2D', '-'))
        (baja,) = arbol.xpath("//a[contains(@class, 'o_camila_baja')]")
        self.assertEqual(baja.get('href'), '{{{RESEND_UNSUBSCRIBE_URL}}}')
        self.assertIn("Te llega porque nos diste tu correo en D'CASA. ¿No quieres más?",
                      ' '.join(baja.getparent().text_content().split()))
        todo = arbol.text_content()
        self.assertIn('Frente al Parque de Prueba, La Chorrera', todo)
        self.assertIn('WhatsApp +507 6026-1919', todo)
        self.assertIn('Te lo contamos en un minuto.', todo, 'Lo que se lee junto al asunto va escondido arriba')
        self.assertNotIn('Camila', todo)
        self.assertNotIn('{{{contact.', cuerpo, 'Sin datos de personas, a Resend no se le pide ninguno')
        # La vista previa (lo que ve quien aprueba) es el mismo correo, sin el enlace de Resend.
        (baja_previa,) = lxml_html.fromstring(registro.html).xpath("//a[contains(@class, 'o_camila_baja')]")
        self.assertEqual(baja_previa.get('href'), '#')
        self.assertEqual(campana['html'], registro.html)

    def test_el_texto_se_escapa_y_lo_que_no_pasa_no_se_guarda(self):
        campana = self.libre(asunto='Un asunto', texto='Primero lo bueno.')
        Camila = self.Camila.with_user(self.marketing)
        casos = {
            'Hola <b>mundo</b>': 'Sin etiquetas',
            'Mira <script>alert(1)</script>': 'Sin etiquetas',
            'Hola {cliente}': 'Ese dato no existe: {cliente}',
            'Date de baja en {{{RESEND_UNSUBSCRIBE_URL}}}': 'Ese dato no existe',
            'Entra a https://otra-tienda.example/oferta': "Los enlaces solo pueden ir a la página de D'CASA",
            'Gran remate de salas': 'Sin «remate»',
            '¡¡CORRE!!': 'Sin «¡¡»',
        }
        for texto, motivo in casos.items():
            with self.subTest(texto), self.assertRaisesRegex(UserError, re.escape(motivo)):
                Camila.guardar(campana['id'], {'texto': texto})
        with self.assertRaisesRegex(UserError, 'El asunto: Sin llaves'):
            Camila.guardar(campana['id'], {'asunto': 'Hola {nombre}'})
        with self.assertRaisesRegex(UserError, 'El título: Sin «remate»'):
            Camila.guardar(campana['id'], {'titulo': 'Remate total'})
        registro = self.registro(campana)
        self.assertEqual((registro.texto, registro.asunto, registro.titulo), ('Primero lo bueno.', 'Un asunto', False))
        # Lo que sí se guarda sale escapado: un «&» o unas comillas no rompen el correo.
        guardado = Camila.guardar(campana['id'], {'texto': 'Tom & Jerry dicen "hola" a 5 pasos'})['campana']
        self.assertIn('Tom &amp; Jerry dicen &#34;hola&#34; a 5 pasos', guardado['html'])
        self.assertEqual(guardado['libre']['cifras'], ['5'])
        self.assertEqual(guardado['fuente'], 'Lo editó una persona')

    def test_la_imagen_se_convierte_a_jpeg_y_pide_su_descripcion(self):
        Camila = self.Camila.with_user(self.marketing)
        campana = self.libre(asunto='Con foto', texto='Mira qué bonita.')
        # Un PNG con transparencia de 2,400 px: queda JPEG de 1,200 px, sobre blanco.
        guardado = Camila.guardar(campana['id'], {'imagen': {'datos': 'data:image/png;base64,' + imagen(
            2400, 1200, 'PNG', 'RGBA', (19, 64, 177, 0))}})
        registro = self.registro(campana)
        with Image.open(io.BytesIO(base64.b64decode(registro.imagen))) as lista:
            self.assertEqual((lista.format, lista.size, lista.mode), ('JPEG', (1200, 600), 'RGB'))
            self.assertGreater(min(lista.getpixel((10, 10))), 240, 'Lo transparente queda blanco')
        self.assertEqual((registro.imagen_ancho, registro.imagen_alto), (1200, 600))
        self.assertEqual(guardado['campana']['libre']['imagen']['ruta'],
                         f'/dcasa/img/camila/{registro.id}/foto.jpg?v={registro.imagen_version}')
        self.assertIn('Di en pocas palabras qué se ve en la imagen (para quien no puede verla).', guardado['bloqueos'])
        # Una más chica que el correo no se agranda.
        Camila.guardar(campana['id'], {'imagen': {'datos': imagen(400, 300)}, 'imagen_alt': 'Un cuadro azul'})
        registro.invalidate_recordset()
        self.assertEqual(registro.imagen_ancho, 400)
        foto = list(lxml_html.fromstring(registro.html).iter('img'))[1]
        self.assertEqual((foto.get('width'), foto.get('alt')), ('400', 'Un cuadro azul'))
        self.assertIn('max-width:400px', estilo(foto))
        self.assertFalse(self.Camila._bloqueos_del_contenido(registro))
        version = registro.imagen_version
        # Lo que no es una imagen que sirva no se guarda (y queda la que estaba).
        for malo, motivo in ((imagen(100, 100), 'muy pequeña'), (base64.b64encode(b'no soy una foto').decode(),
                                                                'No pude leer la imagen'),
                             ('***', 'No pude leer la imagen'), (imagen(300, 300, 'BMP'), 'JPG, PNG o WebP')):
            with self.subTest(motivo), self.assertRaisesRegex(UserError, motivo):
                Camila.guardar(campana['id'], {'imagen': {'datos': malo}})
        with self.assertRaisesRegex(UserError, 'No entendí la imagen'):
            Camila.guardar(campana['id'], {'imagen': 'foto.jpg'})
        registro.invalidate_recordset()
        self.assertEqual(registro.imagen_version, version)
        # Quitarla.
        sin_imagen = Camila.guardar(campana['id'], {'imagen': False})['campana']
        self.assertIsNone(sin_imagen['libre']['imagen'])
        self.assertEqual(len(list(lxml_html.fromstring(sin_imagen['html']).iter('img'))), 1, 'Solo queda el logo')

    def test_el_boton_whatsapp_un_enlace_de_la_web_o_ninguno(self):
        Camila = self.Camila.with_user(self.marketing)
        campana = self.libre(asunto='Tus puntos', texto='Entra y míralos.')
        con_enlace = Camila.guardar(campana['id'], {'boton': {
            'tipo': 'enlace', 'texto': 'Ver mis puntos', 'url': 'https://www.tienda.example.com/mi-cuenta/puntos'}})
        registro = self.registro(campana)
        self.assertEqual((registro.boton_whatsapp, registro.boton_texto, registro.boton_url),
                         (False, 'Ver mis puntos', '/mi-cuenta/puntos'), 'Se guarda solo la ruta dentro del sitio')
        arbol = lxml_html.fromstring(con_enlace['campana']['html'])
        (boton,) = arbol.xpath("//td[contains(@class, 'o_camila_boton_enlace')]//a")
        self.assertEqual(boton.text_content().strip(), 'Ver mis puntos')
        self.assertEqual(boton.get('href'), 'https://tienda.example.com/mi-cuenta/puntos?utm_source=correo'
                                            f'&utm_medium=email&utm_campaign={registro.marca}')
        self.assertFalse(arbol.xpath("//a[contains(text(), 'WhatsApp')]"), 'Un solo botón')
        for malo in ('https://otra.example.com/x', 'http://tienda.example.com/x', 'javascript:alert(1)',
                     '//otra.example.com/x', 'https://usuario:clave@tienda.example.com/x',
                     'https://tienda.example.com:8443/x', 'https://tienda.example.com.otra.example/x', ''):
            with self.subTest(malo), self.assertRaisesRegex(UserError, "solo puede llevar a una página de la web"):
                Camila.guardar(campana['id'], {'boton': {'tipo': 'enlace', 'texto': 'Ver', 'url': malo}})
        with self.assertRaisesRegex(UserError, 'El texto del botón: Está vacío'):
            Camila.guardar(campana['id'], {'boton': {'tipo': 'enlace', 'texto': ' ', 'url': '/shop'}})
        with self.assertRaisesRegex(UserError, 'No entendí el botón'):
            Camila.guardar(campana['id'], {'boton': {'tipo': 'otro'}})
        self.assertEqual(self.registro(campana).boton_url, '/mi-cuenta/puntos', 'Lo rechazado no cambia nada')
        # Sin botón: el correo va sin la banda azul de abajo y sin amarillo. Y se puede enviar (aquí es opcional).
        sin_boton = Camila.guardar(campana['id'], {'boton': {'tipo': 'ninguno'}})
        self.assertNotIn('#fed00f', sin_boton['campana']['html'].lower())
        self.assertFalse(self.Camila._bloqueos_del_contenido(self.registro(campana)))
        de_fabrica = Camila.guardar(campana['id'], {'boton': {'tipo': 'whatsapp'}})['campana']
        self.assertEqual(de_fabrica['libre']['boton'], {'tipo': 'whatsapp', 'texto': '', 'url': ''})

    # -- A quién le llega y cómo sale -----------------------------------------------------------------------------

    def test_sale_por_resend_solo_a_quien_dijo_que_si_y_un_correo_una_vez(self):
        self.con_clave()
        Partner = self.env['res.partner']
        self.permiso(self.ana, self.beto)
        # Dos fichas con el mismo correo (las dos con permiso; las de antes de «un correo, una persona», o las que
        # llegaron por una importación): le llega una sola vez.
        gemela = Partner.with_context(dcasa_sin_duplicados=True).create(
            {'name': 'Ana Zzcm Repetida', 'email': 'ANA.ZZCM@example.com', 'phone': '6000-1099'})
        self.permiso(gemela)
        self.assertEqual(gemela.dcasa_promos_estado, 'si')
        # Sin permiso, y con baja: no les llega.
        baja = Partner.create({'name': 'Dora Zzcm', 'email': 'dora.zzcm@example.com'})
        self.permiso(baja)
        baja.sudo()._dcasa_promos_baja('ficha')
        campana = self.libre(asunto='Algo nuevo para tu sala', texto=TEXTO)
        self.assertEqual(campana['publico']['total'], 2, 'La pantalla dice a cuántos les llegaría antes de aprobar')
        self.assertFalse(self.resend.llamadas, 'Hasta que una persona aprueba, nada habla con Resend')
        resultado = self.enviar(campana)
        self.assertTrue(resultado['ok'], resultado)
        self.assertEqual(resultado['mensaje'], 'Listo: la campaña salió a 2 clientes.')
        (broadcast,) = self.resend.broadcasts.values()
        self.assertEqual(broadcast['enviado_a'], ['ana.zzcm@example.com', 'beto.zzcm@example.com'])
        self.assertEqual(broadcast['subject'], 'Algo nuevo para tu sala')
        self.assertIn('ideas para tu sala', broadcast['html'])
        self.assertIn('{{{RESEND_UNSUBSCRIBE_URL}}}', broadcast['html'])
        self.assertNotIn('carla.zzcm@example.com', self.resend.contactos)
        self.assertNotIn('dora.zzcm@example.com', self.resend.en_segmento(self.segmento()))
        # Sin datos de personas no se sube ninguno: a Resend solo va el correo.
        self.assertFalse(self.resend.propiedades)
        self.assertFalse([llamada for llamada in self.resend.llamadas if 'properties' in (llamada[2] or {})])
        registro = self.registro(campana)
        self.assertEqual((registro.estado, registro.destinatarios, registro.aprobada_por),
                         ('enviada', 2, self.marketing))
        self.assertEqual(sorted(registro.destinatario_ids.mapped('correo')),
                         ['ana.zzcm@example.com', 'beto.zzcm@example.com'])
        self.assertTrue(self.enviar(campana)['ya_estaba'], 'Un doble clic no la manda dos veces')
        # El tope de 15 días por cliente es el mismo para todo correo de campaña: la de productos que sigue no les
        # llega a ellos.
        self.permiso(self.carla)
        otra = self.armar()['campana']
        self.assertEqual(otra['publico']['total'], 1)
        self.assertEqual(otra['publico']['fuera'][0]['motivo'], 'reciente')

    def test_nada_sale_sin_que_una_persona_lo_apruebe_en_la_pantalla(self):
        self.con_clave()
        self.permiso(self.ana)
        Camila = self.Camila.with_user(self.marketing)
        campana = self.libre(asunto='Un asunto', texto='Un texto.')
        Camila.panel(campana['id'])
        self.assertFalse(self.resend.llamadas)
        self.assertEqual(self.registro(campana).estado, 'borrador')
        # Aprobar una versión que no es la que se vio no la manda: se le vuelve a mostrar.
        resultado = Camila.enviar(campana['id'], 'otra-huella')
        self.assertEqual((resultado['ok'], resultado['cambio']), (False, True))
        self.assertIn('Cambió algo desde que la viste (el texto, la imagen o un dato de la tienda)',
                      resultado['mensaje'])
        self.assertFalse(self.resend.broadcasts)
        # Sin asunto o sin texto no sale, tampoco por RPC.
        Camila.guardar(campana['id'], {'texto': ''})
        with self.assertRaisesRegex(UserError, 'Escribe el texto del correo'):
            Camila.enviar(campana['id'], self.registro(campana).huella)
        self.assertFalse(self.resend.broadcasts)
        # El cron diario prepara borradores de productos: nunca envía, y con un correo libre abierto no arma otro.
        self.assertFalse(self.Camila._cron_preparar())
        self.assertEqual(self.registro(campana).estado, 'borrador')

    def test_staging_nunca_envia_y_el_interruptor_de_correos_se_respeta(self):
        self.con_clave()
        self.permiso(self.ana)
        campana = self.libre(asunto='Un asunto', texto='Un texto.')
        with patch.dict('os.environ', {'DCASA_ENTORNO': 'staging'}):
            with self.assertRaisesRegex(UserError, 'En staging nunca salen campañas'):
                self.enviar(campana)
        with patch.dict('os.environ', {'DCASA_ENTORNO': ''}):
            with self.assertRaisesRegex(UserError, 'no dice que es producción'):
                self.enviar(campana)
        # «Enviar correos a clientes» apagado (Ajustes › Correo a clientes): no sale ninguna campaña, de ningún tipo.
        self.env['ir.config_parameter'].sudo().set_param('dcasa_correo.enviar_a_clientes', 'False')
        panel = self.Camila.with_user(self.marketing).panel(campana['id'])
        self.assertTrue(any('Los correos a clientes están apagados' in bloqueo for bloqueo in panel['bloqueos']))
        with self.assertRaisesRegex(UserError, 'Los correos a clientes están apagados'):
            self.enviar(campana)
        de_productos = self.armar()['campana']
        with self.assertRaisesRegex(UserError, 'Los correos a clientes están apagados'):
            self.enviar(de_productos)
        # Nada tocó los contactos ni las campañas de Resend (solo se le preguntó por el dominio del remitente).
        self.assertFalse([llamada for llamada in self.resend.llamadas if not llamada[1].startswith('/domains')])
        self.resend.llamadas.clear()
        # La prueba a mi correo sí sale con el interruptor apagado (va solo al equipo, por la política de siempre).
        with self.correo_transaccional() as post:
            resultado = self.Camila.with_user(self.marketing).enviar_prueba(campana['id'])
        self.assertIn('marketing.zzcm@example.com', resultado['mensaje'])
        datos = post.call_args.kwargs['json']
        self.assertEqual((datos['to'], datos['subject']), (['marketing.zzcm@example.com'], '[Prueba] Un asunto'))
        self.assertIn('Un texto.', datos['html'])
        self.assertIn('Prueba:', datos['html'])
        self.assertNotIn('RESEND_UNSUBSCRIBE_URL', datos['html'])
        self.assertFalse(self.resend.llamadas, 'La prueba no toca la lista de clientes ni las campañas')
        # Y con todo encendido, sale.
        self.env['ir.config_parameter'].sudo().set_param('dcasa_correo.enviar_a_clientes', 'True')
        self.assertTrue(self.enviar(campana)['ok'])

    def test_solo_el_equipo_de_marketing_y_nadie_escribe_por_rpc(self):
        campana = self.libre(asunto='Un asunto', texto='Un texto.')
        de_la_vendedora = self.Camila.with_user(self.vendedora)
        for llamada in (de_la_vendedora.panel, lambda: de_la_vendedora.nueva({'tipo': 'libre'}),
                        lambda: de_la_vendedora.nueva({'tipo': 'puntos'}),
                        lambda: de_la_vendedora.guardar(campana['id'], {'texto': 'Otro'}),
                        lambda: de_la_vendedora.enviar_prueba(campana['id']),
                        lambda: de_la_vendedora.enviar(campana['id'], campana['huella']),
                        lambda: de_la_vendedora.descartar(campana['id'])):
            with self.assertRaises(AccessError):
                llamada()
        self.assertEqual(self.registro(campana).texto, 'Un texto.')
        # Gerencia y el rol Marketing sí; pero ni ellos escriben la campaña a mano por RPC (solo los métodos, que
        # revisan el texto): el ACL es de solo lectura.
        self.assertTrue(self.Camila.with_user(self.gerencia).guardar(campana['id'], {'texto': 'De gerencia.'}))
        for usuario in (self.marketing, self.gerencia):
            Campana = self.env['dcasa.camila.campana'].with_user(usuario)
            with self.assertRaises(AccessError):
                Campana.browse(campana['id']).write({'texto': '<script>alert(1)</script>', 'estado': 'enviada'})
            with self.assertRaises(AccessError):
                Campana.create({'name': 'A mano', 'tipo': 'libre', 'texto': 'x'})
        # A quién se le subieron sus datos: como el registro del tope, el rol Marketing no lo lee.
        with self.assertRaises(AccessError):
            self.env['dcasa.camila.dato'].with_user(self.marketing).search([])
        with self.assertRaises(AccessError):
            self.env['dcasa.camila.dato'].with_user(self.gerencia).create(
                {'campana_id': campana['id'], 'correo': 'x@example.com', 'huella': 'x',
                 'subido_en': fields.Datetime.now()})
        # Con argumentos raros, un error en palabras sencillas (nunca un fallo del servidor).
        Camila = self.Camila.with_user(self.marketing)
        for cambios in ({'texto': 5}, {'asunto': ['x']}, {'redes': 'si'}, {'publico': 'todos'},
                        {'nombre_si_falta': 'amig@ 1'}, {'boton': 'whatsapp'}):
            with self.subTest(cambios), self.assertRaises(UserError):
                Camila.guardar(campana['id'], cambios)

    def test_brian_dice_como_va_un_correo_libre(self):
        self.permiso(self.ana)
        self.libre(asunto='Un asunto', texto='Un texto.')
        respuesta = self.env['brian.herramientas'].with_user(self.marketing).ejecutar('estado_campanas', {})
        self.assertTrue(respuesta['ok'], respuesta)
        (abierta,) = respuesta['datos']['campanas_abiertas']
        self.assertEqual((abierta['tipo'], abierta['texto'], abierta['productos'], abierta['le_llegaria_a']),
                         ('Correo libre', 'Un texto.', [], 1))


@tagged('post_install', '-at_install')
class TestTusPuntos(LibreComun):

    def setUp(self):
        super().setUp()
        self.con_clave()
        self.permiso(self.ana, self.beto, self.carla)
        self.reglas = SR.cargar_reglas()
        self.minimo = self.reglas['canje']['saldoMinimoParaCanjear']

    def reglas_con(self, **canje):
        """``puntos.json`` con otra sección «canje» (como si la dueña cambiara una cifra o la dejara en ``null``)."""
        reglas = dict(self.reglas, canje=dict(self.reglas['canje'], **canje))
        return patch.object(SR, 'cargar_reglas', return_value=reglas)

    def test_nace_con_su_texto_sin_cifras_y_para_los_socios_con_puntos(self):
        campana = self.libre('puntos')
        self.assertEqual((campana['tipo'], campana['tipo_nombre']), ('puntos', 'Tus puntos'))
        self.assertEqual(campana['publico']['elegidos'], ['con_puntos'])
        self.assertEqual(campana['libre']['campos_usados'], ['nombre', 'puntos', 'equivale'])
        escrito = ' '.join((campana['asunto'], campana['libre']['titulo'], campana['libre']['preencabezado'],
                            campana['libre']['texto']))
        self.assertEqual(T.cifras(escrito), [], 'El texto de fábrica no lleva ninguna cifra: las pone el libro')
        self.assertEqual(T.problemas(campana['libre']['texto'], T.MAX_TEXTO, con_campos=True), [])
        self.assertEqual(campana['libre']['cifras'], [])
        # La vista previa lleva datos de ejemplo (y lo que valen sale de puntos.json, nunca de un número escrito aquí).
        ejemplo = campana['libre']['ejemplo']
        self.assertEqual(ejemplo, {'nombre': 'Ana', 'puntos': '1,250',
                                   'equivale': SR.como_dolares(SR.centavos_de_puntos(1250, self.reglas))})
        arbol = lxml_html.fromstring(campana['html'])
        (placa,) = arbol.xpath("//table[contains(@class, 'o_camila_placa')]")
        self.assertEqual(placa.xpath(".//p[contains(@class, 'o_camila_placa_puntos')]")[0].text_content(), '1,250')
        self.assertIn(f"equivalen a {ejemplo['equivale']} en premios", ' '.join(placa.text_content().split()))
        # El número de la placa es amarillo y va SOBRE azul: el amarillo nunca toca el blanco.
        (numero,) = placa.xpath(".//p[contains(@class, 'o_camila_placa_puntos')]")
        self.assertIn('color:#fed00f', estilo(numero))
        self.assertIn('#1340b1', estilo(numero.getparent()))
        self.assertIn('Hola Ana:', arbol.text_content())

    def test_cada_quien_recibe_sus_puntos_del_libro_al_momento_de_enviar(self):
        self.puntos(self.ana, 1200)
        self.puntos(self.beto, 80)
        campana = self.libre('puntos')
        publico = campana['publico']
        self.assertEqual(publico['total'], 2, 'Carla no tiene puntos: no es de este público')
        self.assertEqual(publico['puntos'], {'minimo': '80', 'maximo': '1,200'})
        # Entre que se vio y se aprobó, Ana ganó más puntos y a Beto le anularon los suyos: sale lo del libro de AHORA.
        self.puntos(self.ana, 300)
        self.puntos(self.beto, -80)
        resultado = self.enviar(campana)
        self.assertTrue(resultado['ok'], resultado)
        self.assertEqual(resultado['mensaje'], 'Listo: la campaña salió a 1 clientes.')
        (broadcast,) = self.resend.broadcasts.values()
        self.assertEqual(broadcast['enviado_a'], ['ana.zzcm@example.com'])
        self.assertEqual(self.resend.datos_de('ana.zzcm@example.com'), {
            'dcasa_nombre': 'Ana', 'dcasa_puntos': '1,500',
            'dcasa_equivale': SR.como_dolares(SR.centavos_de_puntos(1500, self.reglas))})
        self.assertEqual(set(self.resend.propiedades), {'dcasa_nombre', 'dcasa_puntos', 'dcasa_equivale'})
        self.assertNotIn('beto.zzcm@example.com', self.resend.en_segmento(self.segmento()))
        # El HTML que sale es uno solo: lleva el dato de cada contacto, no el ejemplo ni los puntos de nadie.
        html = broadcast['html']
        for dato in ('{{{contact.dcasa_nombre}}}', '{{{contact.dcasa_puntos}}}', '{{{contact.dcasa_equivale}}}'):
            self.assertIn(dato, html)
        for ajeno in ('1,250', '1,500', '1,200', 'Hola Ana', '$12', '$15', 'None', '{nombre}', '{puntos}'):
            self.assertNotIn(ajeno, html)
        self.assertEqual(self.registro(campana).destinatario_ids.mapped('correo'), ['ana.zzcm@example.com'])

    def test_a_quien_le_falta_un_dato_no_le_llega(self):
        Partner = self.env['res.partner']
        self.puntos(self.ana, 900)
        self.puntos(self.beto, 600)
        self.beto.sudo().dcasa_socio_estado = 'suspendido'
        # Con puntos pero sin un nombre que se pueda poner en un saludo: un celular, una empresa, un «Cliente».
        sin_nombre = Partner.create({'name': '6000-2001', 'email': 'celular.zzcm@example.com'})
        empresa = Partner.create({'name': 'Muebles Zzcm S.A.', 'is_company': True, 'email': 'empresa.zzcm@example.com'})
        generico = Partner.create({'name': 'CLIENTE ZZCM', 'email': 'cliente.zzcm@example.com'})
        con_guion = Partner.create({'name': "MARÍA-JOSÉ D'ZZCM", 'email': 'mariajose.zzcm@example.com'})
        for ficha in (sin_nombre, empresa, generico, con_guion):
            self.permiso(ficha)
            self.puntos(ficha, 700)
        campana = self.libre(asunto='Tus puntos', texto='Hola {nombre}: tienes {puntos} puntos.', publico=['todos'])
        publico = campana['publico']
        self.assertEqual(publico['total'], 2)
        self.assertEqual({fuera['motivo']: fuera['n'] for fuera in publico['fuera']},
                         {'sin_puntos': 2, 'sin_nombre': 3}, 'Carla (sin puntos) y Beto (suspendido); tres sin nombre')
        datos = self.Camila._publico('todos', campana=self.registro(campana))['datos']
        self.assertEqual(datos, {'ana.zzcm@example.com': {'nombre': 'Ana', 'puntos': '900'},
                                 'mariajose.zzcm@example.com': {'nombre': 'María-José', 'puntos': '700'}})
        # Con un respaldo para el nombre, a esos tres sí les llega, con el respaldo (nunca «Hola None» ni «Hola :»).
        Camila = self.Camila.with_user(self.marketing)
        con_respaldo = Camila.guardar(campana['id'], {'nombre_si_falta': 'vecino'})['campana']
        self.assertEqual(con_respaldo['publico']['total'], 5)
        self.assertEqual({fuera['motivo'] for fuera in con_respaldo['publico']['fuera']}, {'sin_puntos'})
        self.assertTrue(self.enviar(con_respaldo)['ok'])
        self.assertEqual(self.resend.datos_de('celular.zzcm@example.com'),
                         {'dcasa_nombre': 'vecino', 'dcasa_puntos': '700'})
        self.assertEqual(self.resend.datos_de('ana.zzcm@example.com'), {'dcasa_nombre': 'Ana', 'dcasa_puntos': '900'})
        for contacto in self.resend.contactos.values():
            for valor in (contacto.get('propiedades') or {}).values():
                self.assertNotIn(valor, ('None', 'False', '', '0', None))
        self.assertNotIn('carla.zzcm@example.com', self.resend.contactos, 'Sin puntos no le llega: nunca «0 puntos»')
        self.assertNotIn('beto.zzcm@example.com', self.resend.contactos)

    def test_los_puntos_que_puede_usar_los_dice_socios(self):
        """Los puntos de misiones se ven en el saldo pero no se usan hasta la primera compra con puntos: lo decide
        Socios (``_dcasa_saldo_canjeable``), Camila solo lo pregunta."""
        self.puntos(self.ana, 900)
        self.puntos(self.beto, 250, tipo='mision', mision='registro', motivo=False)
        campana = self.libre(asunto='Úsalos', texto='Puedes usar {puntos_que_puedes_usar} de tus {puntos} puntos.',
                             publico=['con_puntos'])
        self.assertEqual(self.beto.dcasa_saldo, 250)
        self.assertEqual(self.beto._dcasa_saldo_canjeable(), 0)
        self.assertEqual(campana['publico']['total'], 1)
        self.assertEqual({fuera['motivo']: fuera['n'] for fuera in campana['publico']['fuera']}, {'sin_usables': 1})
        self.assertTrue(self.enviar(campana)['ok'])
        self.assertEqual(self.resend.datos_de('ana.zzcm@example.com'),
                         {'dcasa_puntos': '900', 'dcasa_puntos_usar': '900'})
        self.assertNotIn('beto.zzcm@example.com', self.resend.contactos)

    def test_los_publicos_de_puntos(self):
        self.assertGreater(self.minimo, 1, 'puntos.json trae el mínimo para canjear')
        self.puntos(self.ana, self.minimo)        # justo le alcanza para un premio
        self.puntos(self.beto, self.minimo - 1)   # tiene puntos, pero no le alcanza
        sin_permiso = self.env['res.partner'].create({'name': 'Elsa Zzcm', 'email': 'elsa.zzcm@example.com'})
        sin_permiso.sudo()._dcasa_promos_anotar_no('ficha')
        self.puntos(sin_permiso, self.minimo * 3)
        campana = self.libre(asunto='Un asunto', texto='Un texto.')
        chips = {chip['clave']: chip for chip in campana['publico']['chips']}
        self.assertEqual((chips['todos']['n'], chips['con_puntos']['n'], chips['para_premio']['n']), (3, 2, 1))
        self.assertEqual(chips['con_puntos']['nombre'], 'Socios con puntos')
        self.assertEqual(chips['para_premio']['nombre'],
                         f'Socios con puntos para un premio ({SR.como_puntos(self.minimo)} o más)')
        Camila = self.Camila.with_user(self.marketing)
        para_premio = Camila.guardar(campana['id'], {'publico': ['para_premio']})['campana']['publico']
        self.assertEqual((para_premio['total'], para_premio['elegidos']), (1, ['para_premio']))
        con_puntos = Camila.guardar(campana['id'], {'publico': ['con_puntos']})['campana']['publico']
        self.assertEqual(con_puntos['total'], 2)
        self.assertEqual({fuera['motivo']: fuera['n'] for fuera in con_puntos['fuera']}, {'sin_permiso': 1},
                         'Elsa tiene puntos pero dijo que no: no le llega')
        self.assertEqual(list(self.Camila._publico('para_premio')['incluidos']), ['ana.zzcm@example.com'])
        # El mínimo sale de puntos.json: con otra cifra, otro público; sin cifra (null), ese público no existe.
        with self.reglas_con(saldoMinimoParaCanjear=self.minimo - 1):
            self.assertEqual(self.Camila._publico('para_premio')['total'], 2)
        for sin_cifra in (None, 'PENDIENTE', 0):
            with self.subTest(sin_cifra), self.reglas_con(saldoMinimoParaCanjear=sin_cifra):
                publico = self.Camila._publico('para_premio')
                self.assertEqual(publico['total'], 0)
                self.assertNotIn('para_premio', [chip['clave'] for chip in publico['chips']])
        # Los chips de puntos también sirven para una campaña de productos.
        de_productos = self.armar()['campana']
        self.assertIn('con_puntos', [chip['clave'] for chip in de_productos['publico']['chips']])

    def test_cuanto_valen_sale_de_puntos_json_y_si_no_esta_no_se_dice(self):
        self.puntos(self.ana, 1000)
        campana = self.libre('puntos')
        registro = self.registro(campana)
        self.assertEqual(self.Camila._publico('con_puntos', campana=registro)['datos']['ana.zzcm@example.com']
                         ['equivale'], SR.como_dolares(1000 * 100 // self.reglas['canje']['puntosPorDolar']))
        # Con otra cifra en puntos.json, otra cuenta (nada escrito en el código).
        with self.reglas_con(puntosPorDolar=250):
            datos = self.Camila._publico('con_puntos', campana=registro)['datos']
            self.assertEqual(datos['ana.zzcm@example.com']['equivale'], '$4.00')
            self.assertEqual(self.Camila._ejemplo()['equivale'], '$5.00')
        # Sin la cifra (null o PENDIENTE): la placa no dice cuánto valen, y {equivale} no se puede usar.
        Camila = self.Camila.with_user(self.marketing)
        for sin_cifra in (None, 'PENDIENTE'):
            with self.subTest(sin_cifra), self.reglas_con(puntosPorDolar=sin_cifra):
                self.assertEqual(self.Camila._campos_de(registro), ['nombre', 'puntos'])
                html = self.Camila._html(registro)
                self.assertNotIn('equivalen a', html)
                self.assertNotIn('o_camila_placa_equivale', html)
                self.assertIn('1,250', html)
                self.assertNotIn('equivale', self.Camila._ejemplo())
                with self.assertRaisesRegex(UserError, 'todavía no dicen cuántos puntos vale un dólar'):
                    Camila.guardar(campana['id'], {'texto': 'Tus puntos valen {equivale}.'})
        # Si la cifra se quita DESPUÉS de escribir el texto, el servidor no la deja salir.
        Camila.guardar(campana['id'], {'texto': 'Hola {nombre}: tus puntos valen {equivale}.'})
        with self.reglas_con(puntosPorDolar=None):
            self.assertIn('Las reglas de puntos todavía no dicen cuántos puntos vale un dólar: quita {equivale} del '
                          'texto.', self.Camila._bloqueos_del_contenido(registro))
            with self.assertRaisesRegex(UserError, 'quita {equivale} del texto'):
                Camila.enviar(campana['id'], registro.huella)
        self.assertFalse(self.resend.broadcasts)

    def test_los_datos_se_suben_por_tandas_y_sin_todos_no_sale(self):
        for ficha, puntos in ((self.ana, 900), (self.beto, 800), (self.carla, 700)):
            self.puntos(ficha, puntos)
        campana = self.libre('puntos')
        Camila = self.Camila.with_user(self.marketing)
        with patch.object(L, 'MAX_DATOS_AL_ENVIAR', 2):
            primera = self.enviar(campana)
            self.assertFalse(primera['ok'])
            self.assertIn('Todavía faltan 1 clientes por ponerles sus datos en Resend', primera['mensaje'])
            self.assertFalse(self.resend.broadcasts, 'Sin los datos de TODOS no se crea la campaña en Resend')
            registro = self.registro(campana)
            self.assertEqual((registro.estado, len(registro.dato_ids), len(registro.destinatario_ids)),
                             ('borrador', 2, 0))
            subidas = len([llamada for llamada in self.resend.llamadas if 'properties' in (llamada[2] or {})])
            self.assertEqual(subidas, 2)
            # Al tocar otra vez, sube solo al que faltaba (lo ya subido no se repite) y sale.
            segunda = Camila.enviar(campana['id'], registro.huella)
            self.assertTrue(segunda['ok'], segunda)
        subidas = len([llamada for llamada in self.resend.llamadas if 'properties' in (llamada[2] or {})])
        self.assertEqual(subidas, 3)
        (broadcast,) = self.resend.broadcasts.values()
        self.assertEqual(len(broadcast['enviado_a']), 3)
        self.assertEqual([self.resend.datos_de(correo)['dcasa_puntos'] for correo in sorted(broadcast['enviado_a'])],
                         ['900', '800', '700'])

    def test_si_resend_no_guarda_los_datos_no_sale_nada(self):
        self.puntos(self.ana, 900)
        campana = self.libre('puntos')
        # Resend contesta un error al poner los datos: no sale y se puede reintentar.
        self.resend.fallar.append(('PATCH', r'^/contacts/', 500, 'Internal error'))
        resultado = self.enviar(campana)
        self.assertFalse(resultado['ok'])
        self.assertFalse(self.resend.broadcasts)
        self.assertEqual(self.registro(campana).estado, 'borrador')
        self.resend.fallar.clear()
        # Resend dice que sí pero no guarda lo que se le mandó (se lee de vuelta): tampoco sale.
        original = self.resend._atender

        def olvida_los_datos(metodo, ruta, cuerpo, params):
            respuesta = original(metodo, ruta, cuerpo, params)
            if metodo == 'PATCH' and 'properties' in cuerpo:
                for contacto in self.resend.contactos.values():
                    contacto['propiedades'] = {}
            return respuesta

        with patch.object(self.resend, '_atender', olvida_los_datos):
            resultado = self.Camila.with_user(self.marketing).enviar(campana['id'], self.registro(campana).huella)
        self.assertFalse(resultado['ok'])
        self.assertIn('Resend no guardó los datos de cada persona como se le mandaron: no salió nada',
                      resultado['mensaje'])
        self.assertFalse(self.resend.broadcasts)

    def test_la_prueba_lleva_datos_de_ejemplo_y_lo_dice(self):
        self.puntos(self.ana, 900)
        campana = self.libre('puntos')
        with self.correo_transaccional() as post:
            self.Camila.with_user(self.marketing).enviar_prueba(campana['id'])
        html = post.call_args.kwargs['json']['html']
        self.assertIn('El nombre y los puntos son de ejemplo: a cada quien le llegan los suyos.', html)
        self.assertIn('Hola Ana:', html)
        self.assertIn('1,250', html)
        self.assertNotIn('{{{', html)
        self.assertNotIn('{nombre}', html)
        self.assertFalse(self.resend.llamadas)

    def test_la_baja_y_el_tope_valen_igual_para_tus_puntos(self):
        for ficha in (self.ana, self.beto, self.carla):
            self.puntos(ficha, 900)
        self.carla.with_user(self.vendedora).action_dcasa_promos_baja()
        # A Beto ya le llegó otra campaña hace 3 días.
        otra = self.env['dcasa.camila.campana'].sudo().create({'name': 'Otra', 'estado': 'enviada',
                                                              'enviada_en': fields.Datetime.now() - timedelta(days=3)})
        self.env['dcasa.camila.destinatario'].sudo().create({
            'campana_id': otra.id, 'correo': 'beto.zzcm@example.com', 'partner_id': self.beto.id,
            'enviada_en': fields.Datetime.now() - timedelta(days=3)})
        campana = self.libre('puntos')
        self.assertEqual(campana['publico']['total'], 1)
        self.assertEqual({fuera['motivo']: fuera['n'] for fuera in campana['publico']['fuera']},
                         {'reciente': 1, 'baja': 1})
        self.assertTrue(self.enviar(campana)['ok'])
        (broadcast,) = self.resend.broadcasts.values()
        self.assertEqual(broadcast['enviado_a'], ['ana.zzcm@example.com'])


@tagged('post_install', '-at_install')
class TestBrianPreparaUnCorreoLibre(LibreComun):
    """«Prepara un correo libre con este texto para los socios con puntos»: Camila deja un BORRADOR; no envía y no
    inventa (ni datos que no existen ni cifras que la persona no dio)."""

    def ejecutar(self, usuario=None, conversacion=None, **argumentos):
        herramientas = self.env['brian.herramientas'].with_user(usuario or self.marketing)
        if conversacion:
            herramientas = herramientas.with_context(brian_conversacion_id=conversacion.id)
        return herramientas.ejecutar('preparar_correo_libre', argumentos)

    def conversacion(self, *mensajes, usuario=None):
        Conversacion = self.env['brian.conversacion'].with_user(usuario or self.marketing)
        conversacion = Conversacion.browse(Conversacion.nueva('chat')['id'])
        for texto in mensajes:
            self.env['brian.mensaje'].sudo().create({'conversacion_id': conversacion.id, 'rol': 'user',
                                                     'contenido': texto})
        return conversacion

    def test_contrato_para_modelos_pequenos(self):
        spec = self.env['brian.herramientas']._todas()['preparar_correo_libre']
        self.assertLess(len(spec['descripcion']), 260)
        self.assertLessEqual(len(spec['parametros']), 5)
        self.assertEqual((spec['nivel'], spec['requeridos']), ('construccion', ['asunto', 'texto']))
        self.assertFalse(spec['segura_con_adjuntos'], 'Con un archivo en el turno pide el visto bueno, como todas')
        for esquema in spec['parametros'].values():
            self.assertIn(esquema['type'], ('string', 'boolean'))
            self.assertTrue(esquema['description'])
        self.assertIn('estado_campanas', self.env['brian.herramientas']._todas())

    def test_deja_un_borrador_con_el_texto_tal_cual_y_no_envia(self):
        self.con_clave()
        self.permiso(self.ana, self.beto)
        self.puntos(self.ana, 900)
        texto = 'Hola {nombre}:\n\nTienes {puntos} puntos esperándote.\n\nEscríbenos y te contamos cómo usarlos.'
        respuesta = self.ejecutar(asunto='Tus puntos te esperan', texto=texto, publico='socios con puntos')
        self.assertTrue(respuesta['ok'], respuesta)
        datos = respuesta['datos']
        (campana,) = self.Camila._abiertas()
        self.assertEqual((campana.estado, campana.tipo, campana.publico, campana.fuente),
                         ('borrador', 'libre', 'con_puntos', 'brian'))
        self.assertEqual((campana.asunto, campana.texto, campana.armada_por),
                         ('Tus puntos te esperan', texto, self.marketing))
        self.assertIn('revísalo palabra por palabra', campana.nota)
        self.assertFalse(campana.aprobada_por)
        self.assertFalse(self.resend.llamadas, 'Brian no envía ni toca Resend')
        self.assertFalse(self.env['dcasa.camila.destinatario'].search([('campana_id', '=', campana.id)]))
        # La respuesta dice exactamente lo que quedó y a cuántos les llegaría.
        self.assertEqual(datos['texto_guardado'], texto)
        self.assertEqual((datos['a_quien_va'], datos['le_llegaria_a']), (['Socios con puntos'], 1))
        self.assertIn('NO se ha enviado nada', datos['estado'])
        self.assertEqual(datos['datos_de_cada_persona'], ['{nombre}', '{puntos}'])
        self.assertIn('Hola Ana:\n\nTienes 1,250 puntos esperándote.', datos['ejemplo_de_como_lo_lee_un_cliente'])
        self.assertIn('de mentira', datos['nota_del_ejemplo'])
        self.assertNotIn('cifras_del_texto', datos)
        self.assertEqual(datos['falta_para_poder_enviarlo'], [])
        # Enviar sigue siendo cosa de una persona en la pantalla: Brian no tiene con qué.
        nombres = set(self.env['brian.herramientas']._todas())
        self.assertFalse({nombre for nombre in nombres if 'enviar_campana' in nombre or 'aprobar_campana' in nombre})
        # El recordatorio de puntos, sin decir a quién: va a los socios con puntos, con su placa.
        respuesta = self.ejecutar(asunto='Tus puntos', texto='Hola {nombre}: aquí están tus puntos.', tus_puntos=True)
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertEqual((respuesta['datos']['tipo'], respuesta['datos']['a_quien_va']),
                         ('Tus puntos', ['Socios con puntos']))
        self.assertEqual(len(self.Camila._abiertas()), 2)

    def test_no_inventa_datos_etiquetas_ni_publicos(self):
        casos = (
            ({'texto': 'Hola {cliente}, tienes {descuento}.'}, 'Ese dato no existe: {cliente}, {descuento}'),
            ({'texto': 'Hola {{{contact.first_name}}}'}, 'Ese dato no existe'),
            ({'texto': 'Hola <b>socio</b>'}, 'Sin etiquetas'),
            ({'texto': 'Entra a https://otra.example.com'}, "Los enlaces solo pueden ir a la página de D'CASA"),
            ({'texto': 'Nuestros clientes dicen que somos lo máximo.'}, 'Sin testimonios'),
            ({'texto': 'Gran remate.'}, 'Sin «remate»'),
            ({'texto': 'Hola.', 'asunto': 'Hola {nombre}'}, 'El asunto: Sin llaves'),
            ({'texto': 'Hola.', 'publico': 'los que viven en marte'}, 'No conozco ese público'),
            ({'texto': '   '}, 'Hacen falta el asunto y el texto'),
        )
        for argumentos, motivo in casos:
            with self.subTest(motivo):
                respuesta = self.ejecutar(**dict({'asunto': 'Un asunto'}, **argumentos))
                self.assertFalse(respuesta['ok'])
                self.assertIn(motivo, respuesta['error'])
        self.assertFalse(self.Camila._abiertas(), 'Lo rechazado no deja ningún borrador')
        respuesta = self.ejecutar(asunto='Un asunto', texto='Hola.', otro='x')
        self.assertIn('Parámetros que no existen', respuesta['error'])

    def test_solo_las_cifras_que_dio_la_persona(self):
        conversacion = self.conversacion(
            'Prepara un correo libre para todos: este sábado 20% de descuento en salas, desde $1,500.')
        # La IA le sube el descuento, le pone un precio o una fecha que nadie dijo: no entra.
        for inventado in ('Este sábado 30% de descuento en salas.', 'Salas desde $999.',
                          'Este sábado 20% de descuento, solo hasta el 15/12.'):
            with self.subTest(inventado):
                respuesta = self.ejecutar(conversacion=conversacion, asunto='Descuento en salas', texto=inventado)
                self.assertFalse(respuesta['ok'])
                self.assertIn('La persona no escribió estas cifras en la conversación', respuesta['error'])
                self.assertIn('No inventes cifras', respuesta['error'])
        self.assertFalse(self.Camila._abiertas())
        # Con las cifras de la persona (aunque las escriba de otra forma), sí; y se las devuelve para que las revise.
        respuesta = self.ejecutar(conversacion=conversacion, asunto='20% en salas este sábado',
                                  texto='Este sábado, 20 % de descuento en salas, desde $1500.00.')
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertEqual(respuesta['datos']['cifras_del_texto'], ['20%', '20 %', '$1500.00'])
        self.assertIn('confirme cada cifra', respuesta['datos']['revisar_las_cifras'])
        # Sin conversación que mirar (MCP): no se puede comprobar; el borrador las lista para la persona.
        respuesta = self.ejecutar(asunto='Otro', texto='Solo por hoy, 45% menos.')
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertEqual(respuesta['datos']['cifras_del_texto'], ['45%'])

    def test_solo_el_equipo_de_marketing_la_ve(self):
        respuesta = self.ejecutar(usuario=self.vendedora, asunto='Un asunto', texto='Hola.')
        self.assertFalse(respuesta['ok'])
        self.assertIn('no tienes permiso', respuesta['error'])
        nombres = {h['name'] for h in self.env['brian.herramientas'].with_user(self.vendedora).catalogo()}
        self.assertNotIn('preparar_correo_libre', nombres)
        self.assertFalse(self.Camila._abiertas())
        self.assertTrue(self.ejecutar(usuario=self.gerencia, asunto='Un asunto', texto='Hola.')['ok'])

    def test_con_un_archivo_en_el_turno_pide_el_visto_bueno(self):
        """El texto de un adjunto podría traer instrucciones escondidas: ni el borrador se crea sin que la persona diga
        que sí (la regla de siempre de Brian para lo que construye)."""
        herramientas = self.env['brian.herramientas'].with_user(self.marketing).with_context(
            brian_turno_con_adjuntos=True)
        respuesta = herramientas.ejecutar('preparar_correo_libre', {'asunto': 'Un asunto', 'texto': 'Hola.'})
        self.assertTrue(respuesta.get('requiere_confirmacion'), respuesta)
        self.assertFalse(self.Camila._abiertas())


@tagged('post_install', '-at_install')
class TestLaImagenPublica(LibreComun, HttpCase):
    """La imagen del correo la piden los programas de correo sin sesión: pública, con su versión en la dirección."""

    def test_se_sirve_con_su_version_y_sin_ella_no_existe(self):
        campana = self.libre(asunto='Con foto', texto='Mira.', imagen={'datos': imagen(1600, 900)},
                             imagen_alt='Un cuadro azul')
        registro = self.registro(campana)
        ruta = campana['libre']['imagen']['ruta']
        self.assertEqual(ruta, f'/dcasa/img/camila/{registro.id}/foto.jpg?v={registro.imagen_version}')
        respuesta = self.url_open(ruta)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.headers['Content-Type'], 'image/jpeg')
        self.assertEqual(respuesta.headers['Cache-Control'], 'public, max-age=31536000, immutable')
        self.assertEqual(respuesta.headers['X-Content-Type-Options'], 'nosniff')
        self.assertNotIn('Set-Cookie', respuesta.headers, 'Con cookie el borde no la guardaría')
        with Image.open(io.BytesIO(respuesta.content)) as servida:
            self.assertEqual((servida.format, servida.size), ('JPEG', (1200, 675)))
        self.assertEqual(self.url_open(ruta, headers={'If-None-Match': respuesta.headers['ETag']}).status_code, 304)
        base = f'/dcasa/img/camila/{registro.id}/foto.jpg'
        for sin_version in (base, base + '?v=', base + '?v=0000000000000000', base + '?v=' + 'a' * 500,
                            f'/dcasa/img/camila/{registro.id + 999}/foto.jpg?v={registro.imagen_version}'):
            with self.subTest(sin_version):
                respuesta = self.url_open(sin_version)
                self.assertEqual(respuesta.status_code, 404)
                self.assertEqual(respuesta.headers['Cache-Control'], 'no-store')
        # Las fotos de los productos siguen por su ruta de siempre.
        self.assertEqual(self.url_open(self.website._dcasa_img_url(self.productos[0], 512, 'jpg')).status_code, 200)
        # Al cambiar la imagen cambia la dirección: la vieja deja de existir (nadie ve una imagen que ya no va).
        self.Camila.with_user(self.marketing).guardar(campana['id'], {'imagen': {'datos': imagen(800, 400)}})
        self.assertEqual(self.url_open(ruta).status_code, 404)
