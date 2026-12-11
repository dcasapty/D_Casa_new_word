"""Las páginas y rutas de «Previsualiza tu cuarto» por HTTP: lo que ve el cliente, lo que se cuenta y lo que se
niega."""
import base64
import io
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageDraw

from odoo.tests import HttpCase, tagged

from ..models.cuarto import DcasaCuarto

CAMA = (120, 70, 30)


def _cuarto():
    imagen = Image.new('RGB', (640, 480), (200, 205, 210))
    ImageDraw.Draw(imagen).rectangle([0, 340, 640, 480], fill=(150, 120, 90))
    return imagen


def _b64(imagen):
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=92)
    return base64.b64encode(salida.getvalue()).decode()


def _resultado_bueno():
    imagen = _cuarto()
    ImageDraw.Draw(imagen).rectangle([200, 250, 460, 400], fill=CAMA)
    return _b64(imagen)


@tagged('post_install', '-at_install')
class TestPaginasDelCuarto(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Param = cls.env['ir.config_parameter'].sudo()
        cls.website = cls.env.ref('website.default_website')
        categoria = cls.env.ref('website_dcasa.public_category_recamaras')
        producto = Image.new('RGB', (400, 400), (255, 255, 255))
        ImageDraw.Draw(producto).rectangle([60, 140, 340, 300], fill=CAMA)
        cls.cama = cls.env['product.template'].sudo().create({
            'name': 'Cama de prueba HTTP', 'list_price': 321.0, 'sale_ok': True, 'is_published': True,
            'public_categ_ids': [(6, 0, categoria.ids)], 'dcasa_cuarto_apto': True, 'image_1920': _b64(producto)})
        cls.env['dcasa.cuarto.uso'].sudo().search([]).unlink()

    def _modo(self, modo):
        self.Param.set_param('dcasa_cuarto.modo', modo)

    def _vista_lista(self, sesion=None):
        """Una vista terminada, como la deja el recorrido completo (con la IA simulada). Es de este navegador (su
        sesión), salvo que se diga otra: la foto de «antes» solo la ve quien la subió."""
        self._modo('publico')
        if sesion is None:
            self.url_open('/previsualiza-tu-cuarto')   # crea la sesión de este navegador
            sesion = self.opener.cookies.get('session_id')

        def falso(modelo_, cuarto, producto, intento):
            return {'ok': True, 'causa': None, 'imagen_base64': _resultado_bueno(), 'costo_usd': 0.01}
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso):
            return self.env['dcasa.cuarto']._dcasa_generar(
                self.website, self.env.ref('base.public_user'), sesion, '203.0.113.9', self.cama.id,
                _b64(_cuarto()))['token']

    def test_apagado_la_pagina_lo_dice_y_lleva_a_whatsapp(self):
        self._modo('apagado')
        r = self.url_open('/previsualiza-tu-cuarto')
        self.assertEqual(r.status_code, 200)
        self.assertIn('api.whatsapp.com', r.text)
        self.assertNotIn(self.cama.name, r.text)
        self.assertEqual(r.headers.get('Cache-Control'), 'no-store')
        self.assertIn('noindex', r.headers.get('X-Robots-Tag', ''))

    def test_en_modo_administradores_el_publico_ve_el_aviso(self):
        self._modo('admins')
        r = self.url_open('/previsualiza-tu-cuarto')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn(self.cama.name, r.text)

    def test_publico_muestra_las_camas_la_foto_y_el_consentimiento(self):
        self._modo('publico')
        r = self.url_open(f'/previsualiza-tu-cuarto?producto={self.cama.id}')
        self.assertEqual(r.status_code, 200)
        for esperado in ('Previsualiza tu cuarto', self.cama._dcasa_nombre_cliente(), '321', 'Tomar una foto',
                         'Subir de mi galería', '/privacidad', 'Imagen ilustrativa generada con IA',
                         'Que se vea el piso'):
            self.assertIn(esperado, r.text)
        self.assertRegex(r.text, rf'value="{self.cama.id}"[^>]*checked')
        self.assertIn('Se borra a las 24 horas', ' '.join(r.text.split()))

    def test_la_ficha_del_producto_lleva_el_boton_solo_en_modo_publico(self):
        self._modo('apagado')
        self.assertNotIn('/previsualiza-tu-cuarto?producto=', self.url_open(self.cama.website_url).text)
        self._modo('publico')
        self.assertIn(f'/previsualiza-tu-cuarto?producto={self.cama.id}', self.url_open(self.cama.website_url).text)

    def test_el_menu_trae_la_opcion_solo_en_modo_publico(self):
        self._modo('apagado')
        self.assertNotIn('/previsualiza-tu-cuarto', self.url_open('/').text)
        self._modo('publico')
        self.assertIn('/previsualiza-tu-cuarto', self.url_open('/').text)

    def test_generar_sin_csrf_se_rechaza(self):
        self._modo('publico')
        datos = {'producto': self.cama.id, 'foto': _b64(_cuarto()), 'consentimiento': '1'}
        r = self.url_open('/previsualiza-tu-cuarto/generar', data=datos)
        self.assertIn(r.status_code, (400, 403))
        self.assertEqual(self.env['dcasa.cuarto.uso'].sudo().search_count([]), 0)

    def test_el_resultado_muestra_antes_despues_aviso_y_botones(self):
        clave = self._vista_lista()
        r = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}')
        self.assertEqual(r.status_code, 200)
        for esperado in ('Así quedaría', 'Antes', 'Imagen ilustrativa generada con IA', 'Agregar al carrito',
                         'Pedirla por WhatsApp', 'Probar otra cama', 'Descargar', 'Compartir',
                         f'/imagen/{clave}/despues'):
            self.assertIn(esperado, r.text)

    def test_las_imagenes_se_sirven_sin_cache_y_la_descarga_baja_como_archivo(self):
        clave = self._vista_lista()
        for tipo in ('antes', 'despues'):
            r = self.url_open(f'/previsualiza-tu-cuarto/imagen/{clave}/{tipo}')
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers['Content-Type'], 'image/jpeg')
            self.assertEqual(r.headers['Cache-Control'], 'no-store')
            self.assertEqual(Image.open(io.BytesIO(r.content)).format, 'JPEG')
        r = self.url_open(f'/previsualiza-tu-cuarto/imagen/{clave}/despues?descargar=1')
        self.assertIn('attachment', r.headers['Content-Disposition'])

    def test_sin_la_clave_correcta_no_se_ve_nada(self):
        self._vista_lista()
        for ruta in ('/imagen/clave-inventada/antes', '/imagen/clave-inventada/despues', '/imagen/x/otro'):
            self.assertEqual(self.url_open('/previsualiza-tu-cuarto' + ruta).status_code, 404, ruta)
        r = self.url_open('/previsualiza-tu-cuarto/resultado/clave-inventada')
        self.assertEqual(r.status_code, 200)
        self.assertIn('ya no está disponible', r.text)
        self.assertNotIn('Agregar al carrito', r.text)

    def test_apagado_las_imagenes_tampoco_se_sirven(self):
        clave = self._vista_lista()
        self._modo('apagado')
        self.assertEqual(self.url_open(f'/previsualiza-tu-cuarto/imagen/{clave}/despues').status_code, 404)

    def test_comprar_y_whatsapp_cuentan_el_clic_y_van_al_lugar_correcto(self):
        clave = self._vista_lista()
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', allow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(urlparse(r.headers['Location']).path, self.cama.website_url)
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/whatsapp', allow_redirects=False)
        self.assertEqual(r.status_code, 303)
        destino = urlparse(r.headers['Location'])
        self.assertEqual(destino.netloc, 'api.whatsapp.com')
        texto = parse_qs(destino.query)['text'][0]
        self.assertIn(self.cama._dcasa_nombre_cliente(), texto)
        self.assertIn(self.cama.website_url, texto)
        self.assertIn('Previsualiza tu cuarto', texto)
        self.env['dcasa.cuarto.uso'].invalidate_model()
        uso = self.env['dcasa.cuarto.uso'].sudo().search([('token', '=', clave)])
        self.assertEqual((uso.clics_comprar, uso.clics_whatsapp), (1, 1))

    def test_un_clic_con_clave_falsa_va_a_la_tienda_y_no_cuenta(self):
        self._modo('publico')
        r = self.url_open('/previsualiza-tu-cuarto/ir/falsa/comprar', allow_redirects=False)
        self.assertEqual(urlparse(r.headers['Location']).path, '/shop')
        otro = self.url_open('/previsualiza-tu-cuarto/ir/falsa/otro', allow_redirects=False)
        self.assertEqual(otro.status_code, 404)

    def test_la_pagina_con_turnstile_lleva_la_clave_y_sin_el_no(self):
        self._modo('publico')
        self.assertNotIn('data-turnstile', self.url_open('/previsualiza-tu-cuarto').text)
        self.Param.set_param('cf.turnstile_site_key', 'clave-publica')
        self.Param.set_param('cf.turnstile_secret_key', 'clave-secreta')
        self.assertIn('data-turnstile="clave-publica"', self.url_open('/previsualiza-tu-cuarto').text)

    def test_producto_con_digitos_raros_no_da_500(self):
        """Hallazgo 7: «²».isdigit() es verdadero pero int() falla."""
        self._modo('publico')
        self.assertEqual(self.url_open('/previsualiza-tu-cuarto?producto=%C2%B2').status_code, 200)

    def test_con_turnstile_sin_token_bueno_no_se_gasta_nada(self):
        self._modo('publico')
        self.Param.set_param('cf.turnstile_site_key', 'clave-publica')
        self.Param.set_param('cf.turnstile_secret_key', 'clave-secreta')
        pagina = self.url_open('/previsualiza-tu-cuarto').text
        csrf = re.search(r'csrf_token["\']?\s*[:=]\s*["\']([^"\']+)["\']', pagina)
        self.assertTrue(csrf, 'la página trae el token CSRF')
        llamadas = []

        def falso(modelo_, *a, **k):
            llamadas.append(1)
            return {'ok': True, 'causa': None, 'imagen_base64': _resultado_bueno(), 'costo_usd': 0.01}
        datos = {'csrf_token': csrf.group(1), 'producto': self.cama.id, 'foto': _b64(_cuarto()), 'consentimiento': '1'}
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso), \
                patch.object(type(self.env['ir.http']), '_verify_turnstile_token', lambda *a, **k: 'wrong_token'):
            r = self.url_open('/previsualiza-tu-cuarto/generar', data=datos)
            # Dice lo que pasó (no «revisa tu internet»): que no pudimos confirmar que es una persona.
            self.assertEqual(r.json()['estado'], 'no_verifica')
            self.assertIn('confirmar que eres tú', r.json()['mensaje'])
            self.assertFalse(llamadas)
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso), \
                patch.object(type(self.env['ir.http']), '_verify_turnstile_token', lambda *a, **k: 'is_human'):
            datos['turnstile_captcha'] = 'token-bueno'
            self.assertEqual(self.url_open('/previsualiza-tu-cuarto/generar', data=datos).json()['estado'], 'listo')


    # --- el celular (auditoría de diseño y experiencia, 2026-12-09) -----------------------------------------

    def _csrf(self, html):
        return re.search(r'csrf_token["\']?\s*[:=]\s*["\']([^"\']+)["\']', html).group(1)

    def _sid(self):
        return self.opener.cookies.get('session_id')

    def test_con_la_cama_elegida_la_lista_llega_cerrada_y_se_ve_cual(self):
        """En el teléfono la lista entera eran ~9 pantallas antes del paso 2: con la cama elegida, no estorba."""
        self._modo('publico')
        r = self.url_open(f'/previsualiza-tu-cuarto?producto={self.cama.id}')
        self.assertRegex(r.text, r'class="o_dcasa_cuarto_elegida"(?![^>]*hidden)')
        self.assertRegex(r.text, r'class="o_dcasa_cuarto_lista"[^>]*hidden')
        self.assertIn('Cambiar cama', r.text)
        sin = self.url_open('/previsualiza-tu-cuarto').text
        self.assertRegex(sin, r'class="o_dcasa_cuarto_elegida"[^>]*hidden')
        self.assertRegex(sin, r'class="o_dcasa_cuarto_lista"(?![^>]*hidden)')

    def test_el_resultado_pone_primero_el_despues_y_agregar_al_carrito_es_el_unico_boton_lleno(self):
        """La dueña (2026-12-11): el botón principal es comprar («Agregar al carrito»), no WhatsApp, que pasa a ser
        un botón de contorno (secundario). El amarillo no aparece: azul sobre fondo claro."""
        clave = self._vista_lista()
        html = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertLess(html.index(f'/imagen/{clave}/despues'), html.index(f'/imagen/{clave}/antes'))
        self.assertLess(html.index('Imagen ilustrativa generada con IA'), html.index(f'/imagen/{clave}/antes'))
        llenos = re.findall(r'class="btn btn-primary[^"]*"[^>]*>\s*(?:<i[^>]*>\s*)?(?:</i>)?\s*([^<]+)', html)
        self.assertEqual([t.strip() for t in llenos], ['Agregar al carrito'])
        self.assertIn(f'/previsualiza-tu-cuarto?desde={clave}', html)
        # WhatsApp sigue ahí, pero de contorno y después del botón principal; ya no hay «Comprar ahora».
        self.assertRegex(html, r'class="btn btn-outline-primary o_dcasa_cuarto_whatsapp"')
        self.assertLess(html.index('Agregar al carrito'), html.index('Pedirla por WhatsApp'))
        self.assertNotIn('Comprar ahora', html)
        self.assertNotIn('btn-warning', html)
        self.assertNotIn('Ir a pagar', html, 'sin nada en el carrito todavía no se ofrece pagar')

    def _token_de_la_pagina(self, clave):
        html = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        return re.search(r'name="csrf_token" value=[\'"]([^\'"]+)', html).group(1)

    def _lineas_del_carrito(self, producto=None):
        producto = producto or self.cama
        return self.env['sale.order.line'].sudo().search([('product_id.product_tmpl_id', '=', producto.id)])

    def test_agregar_al_carrito_cuenta_el_toque_agrega_la_cama_y_ofrece_ir_a_pagar(self):
        clave = self._vista_lista()
        token = self._token_de_la_pagina(clave)
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', data={'csrf_token': token},
                          allow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(urlparse(r.headers['Location']).path, f'/previsualiza-tu-cuarto/resultado/{clave}')
        self.assertEqual(r.headers['Cache-Control'], 'no-store')
        lineas = self._lineas_del_carrito()
        self.assertEqual(len(lineas), 1)
        self.assertEqual(lineas.product_uom_qty, 1)
        self.assertEqual(lineas.order_id.state, 'draft')
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        Uso.invalidate_model()
        uso = Uso.search([('token', '=', clave)])
        self.assertEqual((uso.clics_comprar, uso.clics_whatsapp), (1, 0))
        # Al volver a la imagen: el botón lleno pasa a «Ir a pagar» (al carrito) y se avisa que ya está agregada.
        html = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        llenos = re.findall(r'class="btn btn-primary[^"]*"[^>]*>\s*(?:<i[^>]*>\s*)?(?:</i>)?\s*([^<]+)', html)
        self.assertEqual([t.strip() for t in llenos], ['Ir a pagar'])
        self.assertIn('href="/shop/cart"', html)
        self.assertIn('Listo: esta cama ya está en tu carrito.', html)
        self.assertNotIn('o_dcasa_cuarto_agregar', html, 'ya agregada: no se ofrece agregarla otra vez')
        self.assertIn('Pedirla por WhatsApp', html)
        self.assertEqual(self.url_open('/shop/cart').status_code, 200)

    def test_agregar_sin_csrf_se_rechaza_y_no_cuenta_ni_agrega(self):
        clave = self._vista_lista()
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', data={'otro': '1'}, allow_redirects=False)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(self._lineas_del_carrito())
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        Uso.invalidate_model()
        self.assertEqual(Uso.search([('token', '=', clave)]).clics_comprar, 0)

    def test_el_get_de_comprar_no_toca_el_carrito(self):
        """El enlace de antes («Comprar ahora») sigue yendo a la ficha; un GET nunca cambia el carrito."""
        clave = self._vista_lista()
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', allow_redirects=False)
        self.assertEqual(urlparse(r.headers['Location']).path, self.cama.website_url)
        self.assertFalse(self._lineas_del_carrito())

    def test_whatsapp_solo_se_abre_con_get(self):
        clave = self._vista_lista()
        token = self._token_de_la_pagina(clave)
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/whatsapp', data={'csrf_token': token},
                          allow_redirects=False)
        self.assertEqual(r.status_code, 404)

    def test_una_cama_con_medidas_o_colores_lleva_a_la_ficha_a_elegir(self):
        color = self.env['product.attribute'].create({
            'name': 'Color prueba cuarto', 'value_ids': [(0, 0, {'name': 'Gris'}), (0, 0, {'name': 'Azul'})]})
        self.cama.sudo().attribute_line_ids = [(0, 0, {'attribute_id': color.id,
                                                       'value_ids': [(6, 0, color.value_ids.ids)]})]
        clave = self._vista_lista()
        html = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertIn('Agregar al carrito', html)
        self.assertIn('medidas o colores para elegir', html)
        token = self._token_de_la_pagina(clave)
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', data={'csrf_token': token},
                          allow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(urlparse(r.headers['Location']).path, self.cama.website_url)
        self.assertFalse(self._lineas_del_carrito(), 'con algo que elegir no se agrega nada: se elige en la ficha')
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        Uso.invalidate_model()
        self.assertEqual(Uso.search([('token', '=', clave)]).clics_comprar, 1, 'el toque se cuenta igual')

    def test_una_cama_sin_variantes_no_muestra_el_aviso_de_elegir(self):
        clave = self._vista_lista()
        html = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertNotIn('medidas o colores para elegir', html)

    def test_agregar_una_cama_que_ya_no_es_elegible_lleva_a_la_tienda_y_no_agrega(self):
        clave = self._vista_lista()
        token = self._token_de_la_pagina(clave)
        self.cama.sudo().is_published = False
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', data={'csrf_token': token},
                          allow_redirects=False)
        self.assertEqual(urlparse(r.headers['Location']).path, '/shop')
        self.assertFalse(self._lineas_del_carrito())
        html = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertNotIn('Agregar al carrito', html, 'si ya no se puede comprar, no se ofrece')

    def test_repetir_agregar_no_infla_los_clics(self):
        clave = self._vista_lista()
        token = self._token_de_la_pagina(clave)
        for _ in range(3):
            self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', data={'csrf_token': token},
                          allow_redirects=False)
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        Uso.invalidate_model()
        self.assertEqual(Uso.search([('token', '=', clave)]).clics_comprar, 1)

    def test_probar_otra_cama_reusa_la_foto_solo_para_la_misma_persona(self):
        self._modo('publico')
        pagina = self.url_open('/previsualiza-tu-cuarto').text   # crea la sesión de este navegador

        def falso(modelo_, cuarto, producto, intento):
            return {'ok': True, 'causa': None, 'imagen_base64': _resultado_bueno(), 'costo_usd': 0.01}
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso):
            clave = self.env['dcasa.cuarto']._dcasa_generar(
                self.website, self.env.ref('base.public_user'), self._sid(), '203.0.113.9', self.cama.id,
                _b64(_cuarto()))['token']
            mia = self.url_open(f'/previsualiza-tu-cuarto?desde={clave}').text
            self.assertIn('Usamos la misma foto de tu cuarto', mia)
            self.assertIn(f'data-desde="{clave}"', mia)
            datos = {'csrf_token': self._csrf(pagina), 'producto': self.cama.id, 'consentimiento': '1',
                     'desde': clave}
            r = self.url_open('/previsualiza-tu-cuarto/generar', data=datos).json()
            self.assertEqual(r['estado'], 'listo')
            self.assertNotEqual(r['clave'], clave)
            # Otra persona (otra sesión) no puede usar la foto ajena aunque tenga la clave.
            self.opener.cookies.clear()
            ajena = self.url_open(f'/previsualiza-tu-cuarto?desde={clave}').text
            self.assertNotIn('Usamos la misma foto de tu cuarto', ajena)
            datos['csrf_token'] = self._csrf(ajena)
            r = self.url_open('/previsualiza-tu-cuarto/generar', data=datos).json()
            self.assertEqual(r['estado'], 'formato')

    def test_el_enlace_de_privacidad_abre_aparte_y_lleva_a_una_seccion_que_existe(self):
        """Tocarlo ya no borra la foto ni la cama elegidas, y la sección existe en /privacidad."""
        self._modo('publico')
        html = self.url_open('/previsualiza-tu-cuarto').text
        enlace = re.search(r'<a href="(/privacidad#[^"]+)"([^>]*)>', html)
        self.assertTrue(enlace)
        self.assertIn('target="_blank"', enlace.group(2))
        ancla = enlace.group(1).split('#')[1]
        self.assertIn(f'id="{ancla}"', self.url_open('/privacidad').text)

    def test_con_los_cupos_llenos_el_mensaje_dice_que_hay_mucha_gente(self):
        self._modo('publico')
        html = self.url_open('/previsualiza-tu-cuarto').text
        datos = {'csrf_token': self._csrf(html), 'producto': self.cama.id, 'foto': _b64(_cuarto()),
                 'consentimiento': '1'}
        with patch.object(DcasaCuarto, '_dcasa_generar', lambda *a, **k: {'estado': 'ocupado'}):
            r = self.url_open('/previsualiza-tu-cuarto/generar', data=datos).json()
        self.assertEqual(r['estado'], 'ocupado')
        self.assertIn('mucha gente', r['mensaje'])


    # --- auditoría final (2026-12-10) -------------------------------------------------------------------------

    def test_la_foto_de_antes_solo_la_ve_quien_la_subio(self):
        """El enlace del resultado se comparte (WhatsApp, familia): viaja la imagen con la cama, nunca el cuarto tal
        cual. Antes, quien recibía el enlace veía y bajaba la foto original."""
        clave = self._vista_lista()
        mia = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertIn(f'/imagen/{clave}/antes', mia)
        self.assertIn(f'/previsualiza-tu-cuarto?desde={clave}', mia)
        self.assertEqual(self.url_open(f'/previsualiza-tu-cuarto/imagen/{clave}/antes').status_code, 200)
        self.opener.cookies.clear()   # otra persona, con el enlace
        ajena = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertIn(f'/imagen/{clave}/despues', ajena)
        self.assertNotIn(f'/imagen/{clave}/antes', ajena)
        self.assertNotIn(f'?desde={clave}', ajena)
        self.assertEqual(self.url_open(f'/previsualiza-tu-cuarto/imagen/{clave}/antes').status_code, 404)
        self.assertEqual(self.url_open(f'/previsualiza-tu-cuarto/imagen/{clave}/despues').status_code, 200)

    def test_la_clave_no_se_filtra_a_otros_sitios(self):
        clave = self._vista_lista()
        for ruta in (f'/resultado/{clave}', f'/imagen/{clave}/despues', ''):
            r = self.url_open('/previsualiza-tu-cuarto' + ruta)
            self.assertEqual(r.headers.get('Referrer-Policy'), 'no-referrer', ruta)

    def test_la_lista_trae_ver_mas_y_el_paso_3_dice_que_hacer(self):
        self._modo('publico')
        html = self.url_open('/previsualiza-tu-cuarto').text
        self.assertIn('o_dcasa_cuarto_ver_mas', html)
        self.assertIn('3. Confirma y mira', html)
        self.assertIn('acepto que mi foto se use solo para esta previsualización', html)

    def test_las_camas_salen_con_el_nombre_y_el_precio_como_en_la_tienda(self):
        """Nombre como lo ve el cliente en la tienda (no en mayúsculas de inventario) y «+ ITBMS» si la tienda lo
        pone (los precios de D'CASA son sin ITBMS)."""
        self._modo('publico')
        gritona = self.cama.copy({'name': 'CAMA GRITONA KING', 'is_published': True, 'dcasa_cuarto_apto': True,
                                  'image_1920': self.cama.image_1920,
                                  'public_categ_ids': [(6, 0, self.cama.public_categ_ids.ids)]})
        Website = type(self.env['website'])
        with patch.object(Website, '_dcasa_mas_itbms', lambda self_, producto: True):
            html = self.url_open(f'/previsualiza-tu-cuarto?producto={gritona.id}').text
        self.assertIn(gritona._dcasa_nombre_cliente(), html)
        self.assertNotIn('CAMA GRITONA KING', html)
        self.assertIn('+ ITBMS', html)


    # --- quinta auditoría: diseño (2026-12-10) ------------------------------------------------------------------

    def test_el_resultado_muestra_el_precio_como_en_la_tienda(self):
        clave = self._vista_lista()
        Website = type(self.env['website'])
        with patch.object(Website, '_dcasa_mas_itbms', lambda self_, producto: True):
            html = ' '.join(self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text.split())
        self.assertIn('o_dcasa_cuarto_resultado_precio', html)
        self.assertRegex(html, r'o_dcasa_cuarto_resultado_precio">.*321\.00.*\+ ITBMS')

    def test_quien_recibe_el_enlace_ve_prueba_con_tu_cuarto(self):
        clave = self._vista_lista()
        self.assertIn('Probar otra cama', self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text)
        self.opener.cookies.clear()
        ajena = self.url_open(f'/previsualiza-tu-cuarto/resultado/{clave}').text
        self.assertIn('Prueba con tu cuarto', ajena)
        self.assertNotIn('Probar otra cama', ajena)

    def test_la_pagina_usa_los_botones_del_sitio_y_la_lista_es_un_grupo(self):
        self._modo('publico')
        html = self.url_open('/previsualiza-tu-cuarto').text
        self.assertIn('Nuevo en D\'CASA', html.replace('&#39;', "'"))
        self.assertNotIn('Catálogo D\'CASA', html.replace('&#39;', "'"))
        self.assertIn('role="radiogroup"', html)
        self.assertRegex(html, r'class="btn btn-outline-primary o_dcasa_cuarto_subir o_dcasa_cuarto_camara"')
        self.assertIn('class="btn btn-outline-primary o_dcasa_cuarto_cambiar"', html)

    def test_repetir_el_enlace_no_infla_los_clics_y_apagada_no_cuenta(self):
        clave = self._vista_lista()
        for _ in range(3):
            self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/comprar', allow_redirects=False)
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        Uso.invalidate_model()
        self.assertEqual(Uso.search([('token', '=', clave)]).clics_comprar, 1)
        self._modo('apagado')
        r = self.url_open(f'/previsualiza-tu-cuarto/ir/{clave}/whatsapp', allow_redirects=False)
        self.assertEqual(urlparse(r.headers['Location']).path, '/shop')
        Uso.invalidate_model()
        self.assertEqual(Uso.search([('token', '=', clave)]).clics_whatsapp, 0)

    def test_los_estilos_del_sitio_compilan(self):
        """Un error de SCSS (``min(70svh, calc(…))``, que libsass no entiende) deja TODO el sitio sin estilos:
        pasó con la auditoría 5 y ninguna otra prueba lo vio."""
        paquete = self.env['ir.qweb']._get_asset_bundle('web.assets_frontend', css=True, js=False)
        paquete.preprocess_css()   # compila siempre (``css()`` reusa la copia guardada, aunque sea la del error)
        self.assertFalse(paquete.css_errors, paquete.css_errors)
