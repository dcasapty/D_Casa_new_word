"""Lo que halló Baby Caleb el 2026-12-30 y también pasaba en D'CASA (docs/MI_CUENTA_GOOGLE.md): nadie entra a la ficha
de otra persona por un correo que nadie comprobó, y nadie se queda afuera al quitar su Google."""
from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import CELULAR, OTRO_SUB, RUTA, SUB, GoogleHttp

VICTIMA = 'duena.del.correo@example.com'
CELULAR_AJENO = '6100-5101'
IP = '203.0.113.7'


@tagged('post_install', '-at_install')
class TestRevisionGoogle(GoogleHttp, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar()
        self.authenticate(None, None)

    def ocupada(self):
        """Alguien se registró en /socios/registro con SU celular y SU PIN, y el correo de otra persona."""
        respuesta = self.post('/socios/registro', nombre='Quien', apellido='Ocupa', celular=CELULAR_AJENO,
                              correo=VICTIMA, pin='482915', pin2='482915', acepta='on')
        self.assertEqual(self.ruta(respuesta), '/mi-cuenta', respuesta.text[:300])
        self.url_open('/web/session/logout')
        ficha = self.env['res.partner'].search([('email_normalized', '=', VICTIMA)])
        self.assertTrue(ficha.dcasa_reclamada)
        return ficha

    # --- El correo que nadie comprobó --------------------------------------------------------------------------------

    def test_no_se_liga_sola_a_una_ficha_con_el_pin_de_otra_persona(self):
        ficha = self.ocupada()
        self.llegar_a_vincular(correo=VICTIMA)
        self.assertFalse(ficha.with_context(active_test=False).user_ids)
        self.assertFalse(ficha._dcasa_correo_esta_verificado())

    def test_el_socio_que_ya_entro_con_su_pin_liga_su_google_aunque_no_haya_comprobado_su_correo(self):
        """Ya probó que la ficha es suya (su PIN): no se le manda a crear una cuenta vacía."""
        ficha = self.ocupada()
        self.post('/socios/entrar', celular=CELULAR_AJENO, pin='482915', origen='mi-cuenta')
        respuesta = self.vuelta(self.parametros(self.a_google()), correo=VICTIMA)
        self.assertEqual(self.ruta(respuesta), '/mi-cuenta', respuesta.text[:300])
        self.assertEqual(self.google._usuario_por_sub(SUB).partner_id, ficha)
        self.assertTrue(ficha._dcasa_correo_esta_verificado())

    def test_el_pin_de_otra_ficha_no_sirve_para_ligar_la_del_correo(self):
        ficha = self.ocupada()
        self.ana._dcasa_guardar_pin('739164')
        self.post('/socios/entrar', celular=CELULAR, pin='739164', origen='mi-cuenta')
        self.llegar_a_vincular(correo=VICTIMA)
        self.assertFalse(ficha.with_context(active_test=False).user_ids)

    def test_con_el_correo_ya_comprobado_el_pin_no_estorba(self):
        self.ana._dcasa_guardar_pin('482915')
        self.assertEqual(self.google._ficha_del_correo_verificado(self.identidad(correo=self.ana.email)), self.ana)

    def test_el_codigo_no_va_por_correo_si_la_ficha_tiene_pin_y_nadie_comprobo_ese_correo(self):
        """Si ocuparon su celular Y su correo, el código a ese correo no prueba nada nuevo: va por WhatsApp."""
        ficha = self.ocupada()
        resultado = self.google._pedir_codigo(CELULAR_AJENO, self.identidad(correo=VICTIMA), IP)
        self.assertEqual((resultado['enviado'], resultado['motivo']), (False, 'sin_canal'))
        self.assertFalse(self.correos_a(ficha, 'código'))
        accion = ficha.action_dcasa_google_codigo()
        self.assertIn('ya tiene un PIN', accion['params']['message'], 'El equipo sabe que hay que preguntar')
        self.assertNotIn('ya tiene un PIN', self.ana.action_dcasa_google_codigo()['params']['message'])
        self.ana._dcasa_guardar_pin('739164')
        self.assertIn('ya tiene un PIN', self.ana.action_dcasa_google_codigo()['params']['message'],
                      'También con el correo comprobado')

    def test_la_duena_del_correo_crea_su_cuenta_aparte(self):
        ficha = self.ocupada()
        self.llegar_a_vincular(correo=VICTIMA)
        aviso = self.post(f'{RUTA}/crear')
        self.assertEqual(aviso.status_code, 200, 'Primero se le avisa: puede ser su propia ficha')
        self.assertIn('Crear una cuenta aparte', aviso.text)
        self.assertIn('entra con tu celular y tu PIN', aviso.text, 'Por correo no le llega ningún código')
        self.assertNotIn('te mandamos un código', aviso.text)
        self.assertNotIn('Quien Ocupa', aviso.text)
        self.assertNotIn('5101', aviso.text)
        self.assertFalse(self.google._usuario_por_sub(SUB))
        respuesta = self.post(f'{RUTA}/crear', aparte='1')
        self.assertEqual(respuesta.status_code, 303, respuesta.text[:300])
        usuario = self.google._usuario_por_sub(SUB)
        self.assertNotEqual(usuario.partner_id, ficha)
        self.assertEqual((usuario.partner_id.email, usuario.login), (VICTIMA, VICTIMA))
        self.assertTrue(usuario.partner_id._dcasa_correo_esta_verificado())
        self.assertFalse(ficha.with_context(active_test=False).user_ids)
        self.assertTrue(ficha.dcasa_reclamada, 'La otra ficha no se toca')
        self.assertTrue(ficha.message_ids.filtered(lambda m: 'cuenta aparte' in (m.body or '')))

    def test_tambien_si_quien_ocupa_el_correo_tiene_usuario_de_la_tienda(self):
        """En «Mis datos» de la tienda cualquiera escribe cualquier correo: tampoco le cierra la puerta a su dueña."""
        ocupa = self.google._crear_cuenta(self.identidad(sub=OTRO_SUB, correo='ocupa@example.com'), IP, '')
        ocupa.partner_id.write({'email': VICTIMA})
        identidad = self.identidad(correo=VICTIMA)
        self.assertFalse(self.google._ficha_del_correo_verificado(identidad))
        with self.assertRaises(UserError):
            self.google._crear_cuenta(identidad, IP, '')
        usuario = self.google._crear_cuenta(identidad, IP, '', aparte=True)
        self.assertNotEqual(usuario, ocupa)

    def test_no_hay_cuenta_aparte_si_el_correo_es_de_verdad_de_alguien(self):
        """Correo comprobado, del equipo, o el usuario con el que esa persona entra: sigue por su ficha."""
        self.usuario_de(self.ana, 'ana.con.cuenta')
        new_test_user(self.env, login='equipo.g', groups='base.group_user', name='Del Equipo', email='eq@example.com')
        suya = self.nueva_ficha('CON SU USUARIO', '6100-5102', 'suya@example.com')
        self.usuario_de(suya, 'suya@example.com')
        for correo in (self.ana.email, 'eq@example.com', 'suya@example.com'):
            with self.subTest(correo=correo), self.assertRaises(UserError):
                self.google._crear_cuenta(self.identidad(correo=correo), IP, '', aparte=True)
        self.assertFalse(self.google._usuario_por_sub(SUB))

    # --- Quitar el Google sin quedarse afuera ------------------------------------------------------------------------

    def test_no_se_quita_el_google_si_no_hay_otra_forma_de_entrar(self):
        self.llegar_a_vincular()
        self.post(f'{RUTA}/crear')
        usuario = self.google._usuario_por_sub(SUB)
        self.assertNotIn('Quitar mi Google', self.url_open('/mi-cuenta/datos').text)
        self.post(f'{RUTA}/quitar')
        usuario.invalidate_recordset()
        self.assertEqual(usuario.oauth_uid, SUB, 'Sigue pudiendo entrar')
        self.assertIn('elige tu PIN', self.url_open('/mi-cuenta/datos').text)
        # Con su PIN, ya puede.
        usuario.partner_id.write({'phone': '6100-5103', 'dcasa_celular': '61005103'})
        usuario.partner_id._dcasa_guardar_pin('482915')
        self.assertIn('Quitar mi Google', self.url_open('/mi-cuenta/datos').text)
        self.post(f'{RUTA}/quitar')
        usuario.invalidate_recordset()
        self.assertFalse(usuario.oauth_uid)

    def test_con_contrasena_se_puede_quitar_y_un_pin_que_no_abre_no_cuenta(self):
        usuario = self.google._ligar(self.ana, self.identidad(), 'correo', IP, '')
        self.ana._dcasa_guardar_pin('482915')
        self.ana.dcasa_socio_estado = 'suspendido'
        with self.assertRaises(UserError):
            self.google._quitar(self.ana, IP, '', solo_usuario=usuario)
        usuario.write({'password': 'Clave-de-prueba-91'})
        self.google._quitar(self.ana, IP, '', solo_usuario=usuario)
        self.assertFalse(usuario.oauth_uid)

    def test_gerencia_si_lo_quita_aunque_no_haya_otra_forma(self):
        """Perdió esa cuenta de Google o se la robaron: Gerencia lo quita y la persona vuelve a ligar con su código."""
        usuario = self.google._ligar(self.ana, self.identidad(), 'correo', IP, '')
        self.google._quitar(self.ana, IP, '', actor=self.env.user)
        self.assertFalse(usuario.oauth_uid)
