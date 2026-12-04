"""Misiones en Mi cuenta, como el navegador (puntos.json, versión 6; la dueña, 2026-12-02).

* Bajo la placa de puntos, el bloque «Misiones»: «N de M», cada una «Hecha», «Hecha: se puede usar después de tu primera
  compra…» o «Pendiente» con su botón. Solo las que tienen cifra en puntos.json.
* «Puntos que puedes usar ahora» cuando no es el saldo (los de misiones esperan a la primera compra con puntos).
* Mis datos: el formulario solo llena lo VACÍO (correo, cumpleaños); el enlace del correo verifica una sola vez.
* Al lado de «Deja una reseña», un enlace a Google SIN puntos, solo si la empresa lo configuró.
"""
import re
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.tests import HttpCase, tagged

from .common import CORREO, MiCuentaComun

PUNTOS = '/mi-cuenta/puntos'
DATOS = '/mi-cuenta/datos'
GOOGLE = 'https://g.page/r/MisionesDePrueba/review'


@tagged('post_install', '-at_install')
class TestMisionesMiCuenta(MiCuentaComun, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar()
        self.authenticate(None, None)
        self.Mov = self.env['dcasa.movimiento']
        self.env.ref('base.main_company').dcasa_resena_google_url = False

    def entrar_con_registro(self):
        """La socia acaba de entrar al programa (términos aceptados ahora): gana «registrarse»."""
        self.socia.write({'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        self.socia._dcasa_revisar_misiones('socio')
        self.entrar()

    def misiones(self, clave=None):
        dominio = [('partner_id', '=', self.socia.id), ('tipo', '=', 'mision')]
        return self.Mov.search(dominio + ([('mision', '=', clave)] if clave else []))

    def enlace_del_correo(self, ficha):
        correo = self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', ficha.id)],
                                              order='id desc', limit=1)
        self.assertTrue(correo, 'Salió el correo con el enlace')
        return re.search(r'(/mi-cuenta/correo/[\w-]+)', correo.body_html).group(1)

    def confirmar_correo(self, enlace):
        """Abre el enlace y toca «Confirmar mi correo» (abrirlo solo no verifica: lo abren también los revisores de
        enlaces del correo)."""
        pagina = self.url_open(enlace)
        self.assertIn('Confirmar mi correo', pagina.text)
        return self.post(enlace)

    # --- El bloque «Misiones» ------------------------------------------------------------------------

    def test_el_bloque_de_misiones_bajo_la_placa(self):
        self.entrar_con_registro()
        self.assertEqual(self.misiones().mapped('mision'), ['registro'])
        html = self.url_open(PUNTOS).text
        self.assertIn('id="mc_misiones"', html)
        self.assertLess(html.index('id="mc_saldo"'), html.index('id="mc_misiones"'), 'Debajo de la placa de puntos')
        self.assertIn('1 de 3', html)
        self.assertIn('Regístrate en el programa', html)
        self.assertIn('Se puede usar después de tu primera compra que sume puntos.', html)
        self.assertIn('Completa tus datos', html)
        self.assertIn('Te falta verificar tu correo y poner tu cumpleaños.', html)
        self.assertIn('href="/mi-cuenta/datos#completar"', html)
        self.assertIn('Deja una reseña', html)
        self.assertIn('href="/mi-cuenta/opiniones"', html)
        for clave in ('registro', 'perfil', 'resena'):
            self.assertIn(f"+{R.como_puntos(R.cargar_reglas()['misiones'][clave]['puntos'])} puntos", html)
        # Los de misiones esperan a la primera compra con puntos: se dice cuánto se puede usar hoy.
        self.assertIn('Puntos que puedes usar ahora:', html)
        self.assertIn('después de tu primera compra que sume puntos (de $20.00 o más)', html)
        self.assertNotIn('También puedes opinar en Google', html, 'Sin enlace de la empresa, no sale')

    def test_con_una_compra_con_puntos_ya_se_usan(self):
        self.entrar_con_registro()
        self.env['dcasa.compra']._registrar(self.socia, 'F-MISION-0001', 4815, self.env.user, 'prueba')
        html = self.url_open(PUNTOS).text
        self.assertIn('Ya están en tu saldo y los puedes usar.', html)
        self.assertNotIn('Puntos que puedes usar ahora:', html)
        self.assertNotIn('o_dcasa_mc_misiones_candado', html, 'La regla del candado ya no hace falta')

    def test_sin_misiones_hechas_no_se_habla_de_candado(self):
        self.entrar()
        html = self.url_open(PUNTOS).text
        self.assertIn('0 de 2', html, 'Entró antes de que hubiera misiones: «registrarse» no le aplica')
        self.assertNotIn('Regístrate en el programa', html)
        self.assertNotIn('Puntos que puedes usar ahora:', html)

    def test_una_mision_en_null_no_se_ensena(self):
        self.entrar_con_registro()
        reglas = R.cargar_reglas()
        reglas['misiones']['resena']['puntos'] = None
        with patch('odoo.addons.dcasa_socios.models.reglas.cargar_reglas', return_value=reglas):
            html = self.url_open(PUNTOS).text
        self.assertNotIn('Deja una reseña', html)
        self.assertIn('1 de 2', html)

    def test_al_lado_de_la_resena_el_enlace_de_google_sin_puntos(self):
        self.env.ref('base.main_company').dcasa_resena_google_url = GOOGLE
        self.entrar()
        html = self.url_open(PUNTOS).text
        enlace = re.search(rf'<a [^>]*href="{re.escape(GOOGLE)}"[^>]*>También puedes opinar en Google</a>', html)
        self.assertTrue(enlace, 'El enlace de la empresa, tal cual')
        self.assertIn('target="_blank"', enlace.group(0))
        self.assertIn('rel="noopener"', enlace.group(0))
        self.assertIn('(no da puntos)', html)
        self.assertLess(html.index('Deja una reseña'), html.index('También puedes opinar en Google'))

    def test_el_inicio_lleva_a_las_misiones(self):
        self.entrar_con_registro()
        html = self.url_open('/mi-cuenta').text
        self.assertIn('href="/mi-cuenta/puntos#misiones"', html)
        self.assertIn('Puntos que puedes usar ahora:', html)

    def test_opiniones_dice_cuanto_da_la_resena(self):
        self.entrar()
        html = self.url_open('/mi-cuenta/opiniones').text
        self.assertIn(f"ganas <strong>{R.como_puntos(R.cargar_reglas()['misiones']['resena']['puntos'])}</strong> "
                      f"puntos, una sola vez", html)

    # --- Mis datos: solo lo vacío, y el enlace del correo --------------------------------------------

    def test_completar_solo_llena_lo_vacio(self):
        self.entrar()
        html = self.url_open(DATOS).text
        self.assertIn('id="completar"', html)
        self.assertIn('name="cumple_dia"', html)
        self.assertNotIn('id="mc_correo"', html, 'Ya tiene correo: no se pide')
        self.assertIn('todavía no está verificado', html)
        self.assertIn('¿Lo escribiste mal? Corrígelo', html, 'Sin verificar, lo puede corregir (auditoría 2026-12-03)')
        # Ya verificado, el correo no se cambia desde la web.
        self.socia.write({'dcasa_correo_verificado': CORREO, 'dcasa_correo_verificado_en': fields.Datetime.now()})
        respuesta = self.post(f'{DATOS}/completar', correo='otra.persona@example.com', cumple_dia='15', cumple_mes='3')
        self.assertEqual(self.ruta(respuesta), DATOS)
        self.assertIn('Listo: guardamos tus datos.', respuesta.text)
        self.socia.invalidate_recordset()
        self.assertEqual((self.socia.email, self.socia.dcasa_cumple), (CORREO, '03-15'))
        # Un cumpleaños ya puesto no se cambia desde la web (cobraría el regalo dos veces en el año).
        self.assertIn('No había nada nuevo que guardar.',
                      self.post(f'{DATOS}/completar', cumple_dia='24', cumple_mes='12').text)
        self.socia.invalidate_recordset()
        self.assertEqual(self.socia.dcasa_cumple, '03-15')
        self.assertIn('Elige el día y el mes', self.post(f'{DATOS}/completar', cumple_dia='24').text)

    def test_correo_nuevo_enlace_y_mision_de_una_sola_vez(self):
        self.socia.write({'email': False, 'dcasa_cumple': '05-05'})
        self.entrar()
        html = self.url_open(DATOS).text
        self.assertIn('name="correo"', html)
        respuesta = self.post(f'{DATOS}/completar', correo='Ana.Nueva@Example.com')
        self.assertIn('Te mandamos un enlace a tu correo', respuesta.text)
        self.socia.invalidate_recordset()
        self.assertEqual(self.socia.email, 'ana.nueva@example.com')
        self.assertFalse(self.misiones('perfil'), 'Sin verificar no se paga')
        enlace = self.enlace_del_correo(self.socia)
        self.authenticate(None, None)   # se abre desde el correo, quizá en otro teléfono
        # Abrir el enlace NO verifica (auditoría 2026-12-03: el revisor de enlaces del correo lo «verificaba» solo).
        abierto = self.url_open(enlace)
        self.assertIn('Confirmar mi correo', abierto.text)
        self.assertNotIn('¡Listo, gracias!', abierto.text)
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia._dcasa_correo_esta_verificado(), 'Solo abrirlo no verifica nada')
        self.assertFalse(self.misiones('perfil'))
        bien = self.post(enlace)
        self.assertIn('¡Listo, gracias!', bien.text)
        self.assertEqual(self.misiones('perfil').puntos, R.cargar_reglas()['misiones']['perfil']['puntos'])
        # Abrirlo otra vez (casi siempre: el revisor de enlaces del correo lo abrió primero) muestra «listo» y no
        # paga dos veces (auditoría 2026-12-03). Un enlace inventado sigue sin servir.
        otra_vez = self.url_open(enlace)
        self.assertIn('¡Listo, gracias!', otra_vez.text)
        self.assertEqual(len(self.misiones('perfil')), 1)
        self.assertIn('Ese enlace ya no sirve', self.url_open('/mi-cuenta/correo/1-2-abc').text)

    def test_pedir_el_enlace_para_el_correo_que_ya_tiene(self):
        self.entrar()
        respuesta = self.post(f'{DATOS}/verificar-correo')
        self.assertIn('Te mandamos un enlace a tu correo', respuesta.text)
        self.assertIn('hace un momento', self.post(f'{DATOS}/verificar-correo').text, 'No se repite enseguida')
        self.confirmar_correo(self.enlace_del_correo(self.socia))
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_correo_esta_verificado())
        html = self.url_open(DATOS).text
        self.assertIn('Verificado', html)

    def test_sin_sesion_no_se_completa_nada(self):
        respuesta = self.post(f'{DATOS}/completar', correo='intruso@example.com', cumple_dia='1', cumple_mes='1')
        self.assertEqual(self.ruta(respuesta), '/mi-cuenta')
        self.assertEqual(self.ruta(self.post(f'{DATOS}/verificar-correo')), '/mi-cuenta')
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia.dcasa_cumple)
        self.assertFalse(self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', self.socia.id)]))
