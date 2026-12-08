"""«¿Olvidaste tu PIN?», «Tengo un código» y «Elige tu PIN» en Mi cuenta, como el navegador (2026-12-03).

* La entrada ya no manda a WhatsApp: el cliente elige su PIN nuevo él mismo, con un enlace a su correo VERIFICADO.
* La página contesta lo mismo exista o no el celular; si los correos a clientes no salen, no promete ninguno.
* El enlace sirve una vez, no se gasta al abrirlo, quita el candado y deja entrar; su secreto va después del «#».
* Lo que encontró la auditoría en Mis datos: el correo ajeno ya no se delata, hay freno, el enlace de verificación
  pide un toque (no verifica al abrirse) y un correo mal escrito se corrige ahí mismo.
"""
import re
from datetime import timedelta
from unittest.mock import patch

from odoo import fields, http
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import CELULAR, CORREO, PIN, MiCuentaComun

OLVIDE = '/socios/pin/olvide'
CODIGO = '/socios/pin/codigo'
NUEVO = '/socios/pin/nuevo'
ABRIR = '/socios/pin/abrir'
DATOS = '/mi-cuenta/datos'
PIN_NUEVO = '739164'
PUEDE_MANDAR = 'odoo.addons.dcasa_socios.models.misiones.ResPartner._dcasa_puede_mandar_verificacion'


@tagged('post_install', '-at_install')
class TestOlvidePin(MiCuentaComun, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar()
        self.authenticate(None, None)

    def verificar_correo(self):
        # Una socia de siempre: aceptó los términos al registrarse (hace tiempo) y ya verificó su correo.
        self.socia.write({'dcasa_correo_verificado': CORREO, 'dcasa_correo_verificado_en': fields.Datetime.now(),
                          'dcasa_terminos_version': R.VERSION_TERMINOS,
                          'dcasa_terminos_aceptados_en': fields.Datetime.now() - timedelta(days=400)})

    def correos(self):
        return self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', self.socia.id)])

    def enlace(self):
        """El secreto del enlace que le llegó (lo que va después del «#»)."""
        return re.search(r'/socios/pin/nuevo#([\w-]+)', self.correos()[:1].body_html).group(1)

    @staticmethod
    def bloque(respuesta):
        """El cuerpo de la página de ayuda, sin lo que cambia en cada visita (el token del formulario)."""
        cuerpo = re.search(r'<div class="o_dcasa_pin_ayuda.*?</section>\s*</div>', respuesta.text, re.S).group(0)
        return re.sub(r'name="csrf_token" value="[^"]+"', '', cuerpo)

    # --- La entrada y la página ---------------------------------------------------------------------------------

    def test_olvide_mi_pin_con_el_marco_de_mi_cuenta(self):
        respuesta = self.url_open(OLVIDE)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.headers.get('Cache-Control'), 'no-store')
        self.assertEqual(respuesta.headers.get('Referrer-Policy'), 'no-referrer')
        self.assertIn('noindex', respuesta.headers.get('X-Robots-Tag', ''))
        html = respuesta.text
        self.assertIn('o_dcasa_mc', html, 'Con el marco de Mi cuenta')
        self.assertIn('¿Olvidaste tu PIN?', html)
        self.assertIn('Te mandamos un enlace a tu correo', html)
        self.assertIn('data-captcha="socios_olvide"', html, 'El mismo Turnstile que la entrada')
        self.assertIn('Tengo un código de la tienda', html)
        self.assertIn('Escríbenos por WhatsApp', html, 'El CTA de siempre sigue a mano')
        self.assertIn('href="/mi-cuenta"', html)
        rutas = {regla.rule: regla.endpoint for regla in self.env['ir.http'].routing_map().iter_rules()}
        self.assertEqual(rutas[OLVIDE].routing.get('captcha'), 'socios_olvide')
        self.assertEqual(rutas[CODIGO].routing.get('captcha'), 'socios_codigo')
        self.assertIn('no parece de Panamá', self.post(OLVIDE, celular='123').text)

    def test_la_respuesta_es_la_misma_exista_o_no_el_celular(self):
        self.verificar_correo()
        sin_correo = self.env['res.partner'].create({'name': 'SIN CORREO OLVIDO', 'phone': '6100-5001'})
        sin_correo._dcasa_asegurar_ficha()
        sin_correo._dcasa_guardar_pin(PIN)
        Correo = self.env['mail.mail']
        antes = Correo.search_count([('subject', '=', "Elige tu PIN de D'CASA")])
        bloques = {}
        for caso, celular in (('con correo verificado', CELULAR), ('no existe', '6199-9999'),
                              ('sin correo', '6100-5001'), ('sin PIN', '6100-2002')):
            respuesta = self.post(OLVIDE, celular=celular)
            self.assertIn('Si ese celular tiene un correo verificado, ya te mandamos el enlace', respuesta.text)
            self.assertNotIn('ANA MICUENTA', respuesta.text)
            self.assertNotIn(CORREO, respuesta.text, 'Ni el correo, ni tapado')
            bloques[caso] = self.bloque(respuesta).replace(R.celular_fmt(R.celular_normal(celular)), 'CELULAR')
        self.assertEqual(len(set(bloques.values())), 1, 'Palabra por palabra, la misma página')
        self.assertEqual(len(self.correos()), 1, 'El correo solo le sale a quien tiene su correo verificado')
        self.assertEqual(Correo.search_count([('subject', '=', "Elige tu PIN de D'CASA")]), antes + 1)

    def test_sin_correo_verificado_no_sale_nada_y_la_pagina_no_lo_delata(self):
        respuesta = self.post(OLVIDE, celular=CELULAR)
        self.assertIn('ya te mandamos el enlace', respuesta.text)
        self.assertIn('Escríbenos por WhatsApp', respuesta.text)
        self.assertFalse(self.correos(), 'La recuperación del PIN nunca se apoya en un correo sin verificar')
        self.assertFalse(self.socia._dcasa_acceso_pendiente())

    def test_si_los_correos_no_salen_no_se_promete_ninguno(self):
        self.verificar_correo()
        with patch(PUEDE_MANDAR, return_value=False):
            html = self.url_open(OLVIDE).text
            self.assertNotIn('data-captcha="socios_olvide"', html, 'Sin formulario: no hay correo que mandar')
            self.assertNotIn('Te mandamos un enlace', html)
            self.assertIn('Por ahora no podemos mandarte el enlace por correo', html)
            self.assertIn('Escríbenos por WhatsApp', html)
            self.assertIn('api.whatsapp.com/send', html)
            self.assertIn('Tengo un código de la tienda', html)
            respuesta = self.post(OLVIDE, celular=CELULAR)
            self.assertNotIn('ya te mandamos el enlace', respuesta.text)
        self.assertFalse(self.correos())
        self.assertFalse(self.socia._dcasa_acceso_pendiente())

    def test_pedirlo_dos_veces_seguidas_no_manda_dos_correos(self):
        self.verificar_correo()
        self.post(OLVIDE, celular=CELULAR)
        primero = self.enlace()
        segunda = self.post(OLVIDE, celular=CELULAR)
        self.assertIn('ya te mandamos el enlace', segunda.text, 'La misma respuesta')
        self.assertEqual(len(self.correos()), 1, 'Freno: uno cada unos minutos')
        self.assertEqual(self.env['res.partner']._dcasa_acceso_por_enlace(primero), self.socia,
                         'El que ya tiene sigue sirviendo')

    # --- El enlace, de punta a punta -----------------------------------------------------------------------------

    def test_el_enlace_deja_elegir_el_pin_quita_el_candado_y_entra(self):
        self.verificar_correo()
        for _intento in range(5):
            self.entrar(pin='111222')
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_bloqueada())
        self.post(OLVIDE, celular=CELULAR)
        secreto = self.enlace()
        # Sin pase, la página busca el enlace después del «#» (eso no llega al servidor) y lo manda con un POST.
        vacia = self.url_open(NUEVO)
        self.assertIn('id="dcasa_pin_abrir"', vacia.text)
        self.assertIn('window.location.hash', vacia.text)
        self.assertEqual(vacia.headers.get('Cache-Control'), 'no-store')
        self.assertEqual(vacia.headers.get('Referrer-Policy'), 'no-referrer')
        formulario = self.post(ABRIR, enlace=secreto)
        self.assertEqual(self.ruta(formulario), NUEVO)
        self.assertIn('Elige un PIN de 6 números', formulario.text)
        self.assertNotIn(secreto, formulario.text)
        self.assertNotIn('name="acepta"', formulario.text, 'Ya había aceptado los términos')
        self.assertNotIn('ANA MICUENTA', formulario.text)
        # La sesión (que en producción vive en la base) guarda el sello, nunca el enlace.
        sesion = http.root.session_store.get(self.session.sid)
        self.assertEqual(sesion['dcasa_pin_nuevo']['id'], self.socia.id)
        self.assertNotIn(secreto.split('-', 1)[1], repr(dict(sesion)))
        # Abrirlo no lo gasta; un PIN fácil tampoco.
        self.assertIn('fácil de adivinar', self.post(NUEVO, pin='123456', pin2='123456').text)
        dentro = self.post(NUEVO, pin=PIN_NUEVO, pin2=PIN_NUEVO)
        self.assertEqual(self.ruta(dentro), '/mi-cuenta')
        self.assertIn('Tu PIN nuevo quedó guardado', dentro.text)
        self.assertIn('Hola, Ana', dentro.text)
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN_NUEVO))
        self.assertFalse(self.socia._dcasa_bloqueada(), 'Elegir el PIN quita el candado')
        self.assertIn('«Olvidé mi PIN» que le llegó a su correo verificado',
                      ' '.join(self.socia.message_ids.mapped('body')))
        # Un solo uso; el PIN de antes ya no entra y el nuevo sí.
        self.post('/socios/salir')
        self.assertIn('Ese enlace ya no sirve', self.post(ABRIR, enlace=secreto).text)
        self.assertIn('no coinciden', self.entrar(origen='mi-cuenta').text)
        self.assertEqual(self.ruta(self.entrar(pin=PIN_NUEVO, origen='mi-cuenta')), '/mi-cuenta')

    def test_un_enlace_inventado_vencido_o_sin_pase_no_sirve(self):
        self.verificar_correo()
        self.post(OLVIDE, celular=CELULAR)
        secreto = self.enlace()
        for malo in ('', 'abc', f'{self.socia.id}-{"x" * 43}', f'{self.otro.id}-{secreto.split("-", 1)[1]}'):
            with self.subTest(malo=malo):
                respuesta = self.post(ABRIR, enlace=malo)
                self.assertIn('Ese enlace ya no sirve', respuesta.text)
                self.assertIn('Pedir otro enlace', respuesta.text)
        self.assertIn('Ese enlace ya no sirve', self.post(NUEVO, pin=PIN_NUEVO, pin2=PIN_NUEVO).text,
                      'Sin pase no hay PIN')
        self.assertEqual(self.ruta(self.post(ABRIR, enlace=secreto)), NUEVO, 'Los inventados no tumbaron el bueno')
        # Vence mientras escribe: ya no guarda.
        self.socia.sudo().write({'dcasa_acceso_vence': fields.Datetime.now() - timedelta(minutes=1)})
        self.assertIn('Ese enlace ya no sirve', self.post(NUEVO, pin=PIN_NUEVO, pin2=PIN_NUEVO).text)
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN))

    # --- El código que da Gerencia en el mostrador ----------------------------------------------------------------

    def test_el_codigo_de_la_tienda_con_el_celular(self):
        nueva = self.env['res.partner'].create({'name': 'NORA NUEVA CODIGO', 'phone': '6100-6001'})
        nueva._dcasa_asegurar_ficha()   # la afiliaron en la tienda; nunca ha entrado
        codigo = nueva._dcasa_acceso_crear('codigo', 'Gerente de Prueba')
        pagina = self.url_open(CODIGO)
        self.assertIn('Escribe el código que te dieron en la tienda', pagina.text)
        self.assertIn('data-captcha="socios_codigo"', pagina.text)
        errores = set()
        for celular, escrito in (('6100-6001', '00000000' if codigo != '00000000' else '11111111'),
                                 ('6199-9999', codigo), ('6100-1001', codigo)):
            respuesta = self.post(CODIGO, celular=celular, codigo=escrito)
            errores.add(re.search(r'role="alert"[^>]*>(.*?)</div>', respuesta.text, re.S).group(1).strip())
        self.assertEqual(len(errores), 1, 'El mismo aviso: no dice si el celular existe ni si tiene un código')
        self.assertIn('no coinciden, o el código ya venció', errores.pop())
        formulario = self.post(CODIGO, celular='+507 6100 6001', codigo=f'{codigo[:4]} {codigo[4:]}')
        self.assertEqual(self.ruta(formulario), NUEVO)
        self.assertIn('name="acepta"', formulario.text, 'Nunca entró: acepta los términos ella misma')
        self.assertIn('aceptar los términos', self.post(NUEVO, pin=PIN_NUEVO, pin2=PIN_NUEVO).text)
        dentro = self.post(NUEVO, pin=PIN_NUEVO, pin2=PIN_NUEVO, acepta='on')
        self.assertEqual(self.ruta(dentro), '/mi-cuenta')
        nueva.invalidate_recordset()
        self.assertTrue(nueva.dcasa_reclamada)
        self.assertEqual(nueva.dcasa_terminos_version, R.VERSION_TERMINOS)
        notas = ' '.join(nueva.message_ids.mapped('body'))
        self.assertIn('código que Gerente de Prueba dio en el mostrador', notas)
        self.assertIn('Aceptó los términos', notas)

    # --- Mis datos: lo que encontró la auditoría -------------------------------------------------------------------

    def test_un_correo_ajeno_no_se_delata_y_hay_freno(self):
        self.socia.write({'email': False})
        self.env['res.partner'].create({'name': 'DUEÑA DEL CORREO', 'phone': '6100-7001',
                                        'email': 'ya.es.de.otra@example.com'})
        self.entrar()
        ajeno = self.post(f'{DATOS}/completar', correo='ya.es.de.otra@example.com')
        # La respuesta es la misma que con un correo libre (revisión del 2026-12-04): no se guarda y no se delata.
        self.assertIn('Listo: guardamos tus datos.', ajeno.text)
        self.assertIn('Si ese correo es nuevo en D’CASA', ajeno.text)
        self.assertNotIn('No pudimos guardar', ajeno.text)
        self.assertNotIn('otra cuenta', ajeno.text, 'Ya no dice que ese correo es de otro cliente')
        self.assertNotIn('DUEÑA DEL CORREO', ajeno.text)
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia.email)
        for _intento in range(R.CORREOS_POR_HORA - 1):
            self.post(f'{DATOS}/completar', correo='ya.es.de.otra@example.com')
        frenado = self.post(f'{DATOS}/completar', correo='uno.libre.de.verdad@example.com')
        self.assertIn('Ya probaste varias veces', frenado.text)
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia.email, 'Con el freno puesto no se guarda ni uno bueno')
        # El cumpleaños no gasta intentos de correo.
        self.assertIn('Listo: guardamos tus datos.',
                      self.post(f'{DATOS}/completar', cumple_dia='9', cumple_mes='9').text)

    def test_un_correo_sin_verificar_se_corrige_aqui_mismo_y_uno_verificado_no(self):
        self.entrar()
        html = self.url_open(DATOS).text
        self.assertIn('¿Lo escribiste mal? Corrígelo', html)
        self.post(f'{DATOS}/verificar-correo')
        viejo = re.search(r'(/mi-cuenta/correo/[\w-]+)', self.correos()[:1].body_html).group(1)
        respuesta = self.post(f'{DATOS}/completar', correo='Ana.Corregida@Example.com')
        self.assertIn('te mandamos un enlace', respuesta.text, 'El enlace nuevo sale enseguida')
        self.socia.invalidate_recordset()
        self.assertEqual(self.socia.email, 'ana.corregida@example.com')
        self.assertIn('Ese enlace ya no sirve', self.url_open(viejo).text, 'El enlace del correo de antes muere')
        nuevo = re.search(r'(/mi-cuenta/correo/[\w-]+)', self.correos()[:1].body_html).group(1)
        self.assertIn('ana.corregida@example.com', self.correos()[:1].email_to)
        self.post(nuevo)
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_correo_esta_verificado())
        # Ya verificado, no se cambia desde la web.
        html = self.url_open(DATOS).text
        self.assertNotIn('¿Lo escribiste mal? Corrígelo', html)
        self.assertIn('No había nada nuevo que guardar.',
                      self.post(f'{DATOS}/completar', correo='otra@example.com').text)
        self.socia.invalidate_recordset()
        self.assertEqual(self.socia.email, 'ana.corregida@example.com')

    def test_el_enlace_de_verificar_no_verifica_al_abrirse(self):
        self.entrar()
        self.post(f'{DATOS}/verificar-correo')
        enlace = re.search(r'(/mi-cuenta/correo/[\w-]+)', self.correos()[:1].body_html).group(1)
        self.authenticate(None, None)
        for _revisor in range(3):   # el revisor de enlaces del correo lo abre las veces que quiera
            abierto = self.url_open(enlace)
            self.assertIn('Confirmar mi correo', abierto.text)
            self.assertEqual(abierto.headers.get('Referrer-Policy'), 'no-referrer')
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia._dcasa_correo_esta_verificado())
        self.assertIn('¡Listo, gracias!', self.post(enlace).text)
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_correo_esta_verificado())
        self.assertIn('¡Listo, gracias!', self.url_open(enlace).text, 'Ese mismo enlace, ya confirmado, dice «listo»')
        self.assertIn('Ese enlace ya no sirve', self.post('/mi-cuenta/correo/1-2-abc').text)

    def test_si_el_correo_no_sale_la_mision_no_pide_lo_que_no_se_puede(self):
        self.socia.write({'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        self.entrar()
        with patch(PUEDE_MANDAR, return_value=False), mute_logger('odoo.addons.dcasa_socios.models.misiones'):
            datos = self.url_open(DATOS).text
            self.assertNotIn('action="/mi-cuenta/datos/verificar-correo"', datos, 'Sin el botón que no iba a servir')
            self.assertIn('Por ahora no podemos mandarte el correo para verificarlo', datos)
            puntos = self.url_open('/mi-cuenta/puntos').text
            self.assertIn('Por ahora no podemos mandar el correo para verificarlo', puntos)
        self.assertIn('action="/mi-cuenta/datos/verificar-correo"', self.url_open(DATOS).text)
