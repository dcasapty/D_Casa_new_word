"""El enlace y el código con que un socio elige su PIN sin que nadie del equipo lo vea (models/acceso.py).

* Camino feliz, vencido, usado dos veces, inventado y reemplazado por uno más nuevo.
* Nada se guarda en claro: en la ficha queda solo el sello; se compara en tiempo constante; nada sale en el registro.
* Cambiar el PIN por cualquier camino mata el pendiente; elegirlo quita el candado.
* «Olvidé mi PIN»: solo al correo VERIFICADO de un socio que ya tenía PIN; nunca dice si el celular existe; un freno
  por ficha y un tope por hora; si los correos a clientes no salen, no se promete ni se crea nada.
* Todo es privado: nada se llama por RPC, ni se escribe el sello a mano.
"""
import logging
import re
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from ..models import reglas as R
from ..models.acceso import CLASE_ACCESO, ORIGEN_CLIENTE
from ..models.correo_marca import CABECERA_CORREO
from .common import SociosCommon

PIN = '482915'
PIN_NUEVO = '739164'
RES_PARTNER = 'odoo.addons.dcasa_socios.models.misiones.ResPartner'


@tagged('post_install', '-at_install')
class TestAccesoPin(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env['res.partner']
        cls.socia = cls.Partner.create({'name': 'Lucía Acceso Pérez', 'phone': '6200-1001',
                                        'email': 'lucia.acceso@example.com'})
        cls.socia._dcasa_asegurar_ficha()

    def setUp(self):
        super().setUp()
        self.socia.write({'dcasa_terminos_version': R.VERSION_TERMINOS,
                          'dcasa_terminos_aceptados_en': fields.Datetime.now() - timedelta(days=400)})
        self.socia._dcasa_guardar_pin(PIN)
        self.ahora = fields.Datetime.now()

    def verificar_correo(self, socio=None):
        socio = socio or self.socia
        socio.write({'dcasa_correo_verificado': socio.email, 'dcasa_correo_verificado_en': fields.Datetime.now()})

    def correos(self, socio=None):
        return self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', (socio or self.socia).id)])

    def notas(self, socio=None):
        return ' '.join((socio or self.socia).message_ids.mapped('body'))

    # ------------------------------------------------------------------
    # El enlace
    # ------------------------------------------------------------------

    def test_enlace_camino_feliz_un_solo_uso_y_quita_el_candado(self):
        for _fallo in range(5):
            self.socia._dcasa_registrar_fallo()
        self.assertTrue(self.socia._dcasa_bloqueada())
        token = self.socia._dcasa_acceso_crear('enlace', 'Vendedora de Prueba')
        ficha = self.Partner._dcasa_acceso_por_enlace(token)
        self.assertEqual(ficha, self.socia)
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token), self.socia, 'Abrirlo no lo gasta')
        ficha._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN_NUEVO))
        self.assertFalse(self.socia._dcasa_pin_correcto(PIN))
        self.assertFalse(self.socia._dcasa_bloqueada(), 'Elegir el PIN quita el candado')
        self.assertEqual(self.socia.dcasa_intentos_fallidos, 0)
        self.assertFalse(self.Partner._dcasa_acceso_por_enlace(token), 'Un solo uso')
        self.assertFalse(self.socia._dcasa_acceso_pendiente())
        self.assertIn('enlace que mandó Vendedora de Prueba', self.notas())
        with self.assertRaisesRegex(UserError, 'ya no sirve'):
            self.socia._dcasa_acceso_elegir_pin('135790', '135790')
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN_NUEVO), 'Lo usado no cambia el PIN otra vez')

    def test_enlace_vencido_inventado_y_reemplazado(self):
        token = self.socia._dcasa_acceso_crear('enlace', ORIGEN_CLIENTE, ahora=self.ahora)
        justo = self.ahora + timedelta(minutes=R.MINUTOS_ENLACE_PIN)
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token, ahora=justo), self.socia)
        self.assertFalse(self.Partner._dcasa_acceso_por_enlace(token, ahora=justo + timedelta(seconds=1)), 'Vencido')
        with self.assertRaisesRegex(UserError, 'ya no sirve'):
            self.socia._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO, ahora=justo + timedelta(minutes=1))
        # Inventados y mal copiados: ninguno sirve y ninguno tumba el enlace bueno.
        secreto = token.split('-', 1)[1]
        otra = self.Partner.create({'name': 'Otra Persona', 'phone': '6200-1002'})
        for malo in (f'{self.socia.id}-{"x" * len(secreto)}', f'{otra.id}-{secreto}', secreto, f'{self.socia.id}-',
                     f'{self.socia.id}-{secreto}x', f'99999999-{secreto}', '', None, 12345, f'{"9" * 30}-{secreto}'):
            with self.subTest(malo=malo):
                self.assertFalse(self.Partner._dcasa_acceso_por_enlace(malo))
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token), self.socia)
        # Uno nuevo mata al anterior.
        nuevo = self.socia._dcasa_acceso_crear('enlace', ORIGEN_CLIENTE)
        self.assertNotEqual(nuevo, token)
        self.assertFalse(self.Partner._dcasa_acceso_por_enlace(token), 'El anterior ya no sirve')
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(nuevo), self.socia)

    def test_cambiar_el_pin_mata_el_enlace_pendiente(self):
        token = self.socia._dcasa_acceso_crear('enlace', ORIGEN_CLIENTE)
        self.socia._dcasa_guardar_pin('864213')   # lo cambió él mismo en /socios/pin, o Gerencia se lo reinició
        self.assertFalse(self.Partner._dcasa_acceso_por_enlace(token))
        self.assertFalse(self.socia._dcasa_acceso_pendiente())

    def test_nada_se_guarda_en_claro_ni_sale_en_el_registro(self):
        with self.assertLogs('odoo', level=logging.DEBUG) as registro:
            logging.getLogger('odoo.addons.dcasa_socios').warning('marca de la prueba')
            token = self.socia._dcasa_acceso_crear('enlace', 'Vendedora de Prueba')
            codigo_de_otra = self.padrino._dcasa_acceso_crear('codigo', 'Gerente de Prueba')
            self.Partner._dcasa_acceso_por_enlace(token)
            self.Partner._dcasa_acceso_por_codigo('6000-0001', '00000000')
            self.Partner._dcasa_acceso_por_enlace(token)._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        secreto = token.split('-', 1)[1]
        salida = '\n'.join(registro.output)
        for dato in (secreto, codigo_de_otra, PIN_NUEVO):
            self.assertNotIn(dato, salida, 'Ni el enlace, ni el código, ni el PIN salen en el registro')
        token = self.socia._dcasa_acceso_crear('enlace', 'Vendedora de Prueba')
        secreto = token.split('-', 1)[1]
        self.env.flush_all()
        for ficha, dato in ((self.socia, secreto), (self.padrino, codigo_de_otra)):
            self.env.cr.execute('SELECT * FROM res_partner WHERE id = %s', [ficha.id])
            fila = ' '.join(str(valor) for valor in self.env.cr.fetchone())
            self.assertNotIn(dato, fila, 'En la ficha queda solo el sello')
            self.assertRegex(ficha.dcasa_acceso_huella, r'^[0-9a-f]{64}$')
        self.assertNotIn(secreto, self.notas())
        self.assertNotIn(codigo_de_otra, ' '.join(self.padrino.message_ids.mapped('body')))
        # El pase de la sesión (que vive en la base) tampoco lleva el enlace: lleva el sello.
        pase = self.socia._dcasa_acceso_pase()
        self.assertEqual(pase, {'id': self.socia.id, 'sello': self.socia.dcasa_acceso_huella})
        self.assertEqual(self.Partner._dcasa_acceso_por_pase(pase), self.socia)
        for malo in ({'id': self.socia.id, 'sello': 'f' * 64}, {'id': self.padrino.id, 'sello': pase['sello']},
                     {'id': str(self.socia.id), 'sello': pase['sello']}, {}, None, 'x'):
            self.assertFalse(self.Partner._dcasa_acceso_por_pase(malo))
        self.socia._dcasa_acceso_crear('enlace', 'Vendedora de Prueba')
        self.assertFalse(self.Partner._dcasa_acceso_por_pase(pase), 'Un enlace nuevo mata también el pase del anterior')

    def test_el_sello_depende_de_la_pimienta_que_vive_fuera_de_la_base(self):
        codigo = self.socia._dcasa_acceso_crear('codigo', 'Gerente de Prueba')
        self.assertEqual(self.Partner._dcasa_acceso_por_codigo('62001001', codigo), self.socia)
        with patch.dict('os.environ', {'DCASA_PIN_PEPPER': 'otra-pimienta'}):
            self.assertFalse(self.socia._dcasa_acceso_coincide('codigo', codigo), 'Sin la pimienta, el sello no cuadra')
        with patch.dict('os.environ', {'DCASA_PIN_PEPPER': ''}):
            self.assertFalse(self.socia._dcasa_acceso_coincide('codigo', codigo))

    # ------------------------------------------------------------------
    # El código
    # ------------------------------------------------------------------

    def test_codigo_camino_feliz_con_el_celular_escrito_de_varias_formas(self):
        codigo = self.socia._dcasa_acceso_crear('codigo', 'Gerente de Prueba', ahora=self.ahora)
        self.assertRegex(codigo, r'^\d{8}$')
        self.assertEqual(R.codigo_pin_fmt(codigo), f'{codigo[:4]} {codigo[4:]}')
        for celular in ('6200-1001', '62001001', '+507 6200 1001', '507-6200-1001'):
            with self.subTest(celular=celular):
                self.assertEqual(self.Partner._dcasa_acceso_por_codigo(celular, f'{codigo[:4]} {codigo[4:]}'),
                                 self.socia)
        vencido = self.ahora + timedelta(minutes=R.MINUTOS_CODIGO_PIN, seconds=1)
        self.assertFalse(self.Partner._dcasa_acceso_por_codigo('6200-1001', codigo, ahora=vencido))
        self.assertFalse(self.Partner._dcasa_acceso_por_enlace(f'{self.socia.id}-{codigo}'),
                         'Un código no es un enlace')
        self.Partner._dcasa_acceso_por_codigo('6200-1001', codigo)._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN_NUEVO))
        self.assertFalse(self.Partner._dcasa_acceso_por_codigo('6200-1001', codigo), 'Un solo uso')
        self.assertIn('código que Gerente de Prueba dio en el mostrador', self.notas())

    def test_cinco_codigos_equivocados_y_el_codigo_muere(self):
        codigo = self.socia._dcasa_acceso_crear('codigo', 'Gerente de Prueba')
        malo = '00000000' if codigo != '00000000' else '11111111'
        for _intento in range(R.INTENTOS_ACCESO - 1):
            self.assertFalse(self.Partner._dcasa_acceso_por_codigo('6200-1001', malo))
        self.assertTrue(self.socia._dcasa_acceso_pendiente(), 'Al cuarto fallo todavía sirve')
        self.assertFalse(self.Partner._dcasa_acceso_por_codigo('6200-1001', malo))
        self.assertFalse(self.socia._dcasa_acceso_pendiente(), 'Al quinto, muere')
        self.assertFalse(self.Partner._dcasa_acceso_por_codigo('6200-1001', codigo), 'Ni el bueno sirve ya')
        self.assertIn('se anuló solo tras 5 intentos', self.notas())
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN), 'Su PIN de siempre sigue igual')
        # Con un celular que no existe o sin código pendiente, nada que contar ni que decir.
        self.assertFalse(self.Partner._dcasa_acceso_por_codigo('6999-9999', codigo))
        self.assertFalse(self.Partner._dcasa_acceso_por_codigo('no es un celular', codigo))

    # ------------------------------------------------------------------
    # Elegir el PIN
    # ------------------------------------------------------------------

    def test_al_elegir_el_pin_valen_las_reglas_del_pin_y_nada_se_gasta_si_falla(self):
        token = self.socia._dcasa_acceso_crear('enlace', ORIGEN_CLIENTE)
        for pin, pin2, dice in (('123456', '123456', 'fácil de adivinar'), ('111111', '111111', 'fácil de adivinar'),
                                ('12345', '12345', '6 números'), ('200100', '200100', 'número de celular'),
                                (PIN_NUEVO, '739165', 'no coinciden')):
            with self.subTest(pin=pin), self.assertRaisesRegex(UserError, dice):
                self.socia._dcasa_acceso_elegir_pin(pin, pin2)
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token), self.socia,
                         'Un PIN mal elegido no gasta el enlace')
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN))

    def test_quien_nunca_entro_acepta_los_terminos_al_elegir_su_pin(self):
        """La vendedora la afilió; el consentimiento lo da la persona al elegir su PIN (nadie la mete por ella)."""
        nueva = self.Partner.create({'name': 'Marta Nueva Ríos', 'phone': '6200-1003'})
        nueva._dcasa_asegurar_ficha()
        self.assertFalse(nueva.dcasa_reclamada)
        token = nueva._dcasa_acceso_crear('enlace', 'Vendedora de Prueba')
        self.assertTrue(nueva._dcasa_acceso_pide_terminos())
        with self.assertRaisesRegex(UserError, 'aceptar los términos'):
            nueva._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        self.Partner._dcasa_acceso_por_enlace(token)._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO, acepta=True)
        self.assertTrue(nueva.dcasa_reclamada)
        self.assertEqual(nueva.dcasa_terminos_version, R.VERSION_TERMINOS)
        self.assertTrue(nueva.dcasa_terminos_aceptados_en)
        nota = ' '.join(nueva.message_ids.mapped('body'))
        self.assertIn('Vendedora de Prueba', nota, 'Queda a nombre de quien le dio el acceso')
        self.assertIn('Aceptó los términos', nota)
        self.assertFalse(self.socia._dcasa_acceso_pide_terminos(), 'A quien ya los aceptó no se le piden otra vez')

    def test_no_se_le_da_acceso_a_una_ficha_suspendida_archivada_o_sin_llave(self):
        suspendida = self.Partner.create({'name': 'Suspendida Prueba', 'phone': '6200-1004'})
        suspendida._dcasa_asegurar_ficha()
        suspendida.dcasa_socio_estado = 'suspendido'
        sin_ficha = self.Partner.create({'name': 'Sin Ficha Prueba', 'phone': '6200-1005'})
        archivada = self.Partner.create({'name': 'Archivada Prueba', 'phone': '6200-1006'})
        archivada._dcasa_asegurar_ficha()
        archivada.active = False
        for ficha, dice in ((suspendida, 'suspendido'), (sin_ficha, 'afílialo'), (archivada, 'archivada')):
            with self.subTest(ficha=ficha.name), self.assertRaisesRegex(UserError, dice):
                ficha._dcasa_acceso_crear('enlace', 'Vendedora de Prueba')
            self.assertFalse(ficha.dcasa_acceso_huella)
        # Y si la suspenden con el enlace ya en la mano, tampoco elige PIN.
        token = self.socia._dcasa_acceso_crear('enlace', ORIGEN_CLIENTE)
        self.socia.dcasa_socio_estado = 'suspendido'
        with self.assertRaisesRegex(UserError, 'suspendida'):
            self.Partner._dcasa_acceso_por_enlace(token)._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN))

    # ------------------------------------------------------------------
    # «Olvidé mi PIN»
    # ------------------------------------------------------------------

    def test_olvide_mi_pin_manda_el_enlace_solo_al_correo_verificado(self):
        self.assertFalse(self.Partner._dcasa_olvide_pin('6200-1001'), 'Correo sin verificar: no sale nada')
        self.assertFalse(self.correos())
        self.assertFalse(self.socia._dcasa_acceso_pendiente())
        self.verificar_correo()
        self.assertTrue(self.Partner._dcasa_olvide_pin('+507 6200-1001'))
        correo = self.correos()
        self.assertEqual(len(correo), 1)
        self.assertIn(CABECERA_CORREO, correo.headers)
        self.assertIn(CLASE_ACCESO, correo.headers)
        self.assertIn('lucia.acceso@example.com', correo.email_to)
        self.assertTrue(correo.auto_delete, 'El enlace es un secreto: no se queda en la cola')
        self.assertEqual(correo.subject, "Elige tu PIN de D'CASA")
        enlace = re.search(r'href="([^"]+/socios/pin/nuevo#[\w-]+)"', correo.body_html).group(1)
        token = enlace.split('#', 1)[1]
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token), self.socia)
        self.assertNotIn('?', enlace, 'El secreto va después del «#»: no viaja en la dirección que ve el servidor')
        self.assertIn('Pidió «Olvidé mi PIN» en la web', self.notas())
        self.Partner._dcasa_acceso_por_enlace(token)._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        self.assertIn('«Olvidé mi PIN» que le llegó a su correo verificado', self.notas())

    def test_el_correo_del_pin_lleva_la_marca_y_no_usa_el_host_de_quien_lo_pide(self):
        self.verificar_correo()
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://dcasapty.example')
        self.Partner._dcasa_olvide_pin('6200-1001')
        cuerpo = self.correos().body_html
        self.assertIn('https://dcasapty.example/socios/pin/nuevo#', cuerpo, 'La dirección sale de la base, no del Host')
        self.assertIn('ELIGE TU PIN'.lower(), cuerpo.lower())
        self.assertIn('Elegir mi PIN', cuerpo)
        self.assertIn('¡Hola, Lucía!', cuerpo)
        self.assertIn('/dcasa_base/static/img/logo_correo.png', cuerpo)
        self.assertIn('#1340B1', cuerpo, 'El azul de la marca')
        self.assertNotIn('#FED00F', cuerpo.upper(), 'Sin amarillo: así nunca toca el blanco')
        self.assertNotIn('gradient', cuerpo.lower())
        self.assertEqual(len(re.findall(r'>\s*Elegir mi PIN\s*</a>', cuerpo)), 1, 'Un solo botón')
        self.assertEqual(cuerpo.count('background-color:#1340B1'), 1, 'Azul con letra blanca, uno solo')
        self.assertIn('te lo va a pedir', cuerpo, 'Tu PIN lo eliges tú: nadie te lo va a pedir')

    def test_el_correo_de_verificar_usa_el_mismo_marco(self):
        self.socia._dcasa_enviar_verificacion_correo('https://dcasapty.com')
        cuerpo = self.correos().body_html
        for trozo in ('/dcasa_base/static/img/logo_correo.png', '#1340B1', 'Confirmar mi correo', 'Confirma tu correo',
                      'https://dcasapty.com/mi-cuenta/correo/'):
            self.assertIn(trozo, cuerpo)
        self.assertNotIn('#FED00F', cuerpo.upper())

    def test_olvide_mi_pin_no_manda_nada_a_quien_no_toca_y_nunca_falla(self):
        self.verificar_correo()
        sin_pin = self.Partner.create({'name': 'Sin Pin Prueba', 'phone': '6200-1007', 'email': 'sin.pin@example.com'})
        sin_pin._dcasa_asegurar_ficha()
        self.verificar_correo(sin_pin)
        sin_correo = self.Partner.create({'name': 'Sin Correo Prueba', 'phone': '6200-1008'})
        sin_correo._dcasa_asegurar_ficha()
        sin_correo._dcasa_guardar_pin(PIN)
        antes = self.env['mail.mail'].search_count([])
        for celular in ('6999-9999', '6200-1007', '6200-1008', '', 'abc', None, 12345, '+1 305 555 1234'):
            with self.subTest(celular=celular):
                self.assertFalse(self.Partner._dcasa_olvide_pin(celular))
        self.socia.dcasa_socio_estado = 'suspendido'
        self.assertFalse(self.Partner._dcasa_olvide_pin('6200-1001'), 'Suspendida: no')
        self.socia.dcasa_socio_estado = 'activo'
        self.assertEqual(self.env['mail.mail'].search_count([]), antes)
        # Una falla por dentro tampoco se le nota a quien pregunta (queda en el registro del servidor).
        with patch(f'{RES_PARTNER}._dcasa_puede_mandar_verificacion', side_effect=RuntimeError('fallo de prueba')), \
                mute_logger('odoo.addons.dcasa_socios.models.acceso'):
            self.assertFalse(self.Partner._dcasa_olvide_pin('6200-1001'))
        self.assertFalse(self.socia._dcasa_acceso_pendiente())

    def test_olvide_mi_pin_tiene_freno_por_ficha_y_tope_por_hora(self):
        self.verificar_correo()
        self.assertTrue(self.Partner._dcasa_olvide_pin('6200-1001', ahora=self.ahora))
        token = re.search(r'/socios/pin/nuevo#([\w-]+)', self.correos().body_html).group(1)
        # Enseguida otra vez: no sale otro correo y el enlace que ya tiene sigue sirviendo.
        pronto = self.ahora + timedelta(minutes=R.MINUTOS_ENTRE_ENLACES - 1)
        self.assertFalse(self.Partner._dcasa_olvide_pin('6200-1001', ahora=pronto))
        self.assertEqual(len(self.correos()), 1)
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token, ahora=pronto), self.socia)
        despues = self.ahora + timedelta(minutes=R.MINUTOS_ENTRE_ENLACES)
        self.assertTrue(self.Partner._dcasa_olvide_pin('6200-1001', ahora=despues))
        self.assertEqual(len(self.correos()), 2)
        self.assertFalse(self.Partner._dcasa_acceso_por_enlace(token, ahora=despues), 'El nuevo mata al anterior')
        # El tope de todo el sitio: con N pedidos en la última hora, el siguiente no sale.
        otra = self.Partner.create({'name': 'Otra Con Pin', 'phone': '6200-1009', 'email': 'otra.pin@example.com'})
        otra._dcasa_asegurar_ficha()
        otra._dcasa_guardar_pin(PIN)
        self.verificar_correo(otra)
        with patch.object(R, 'ENLACES_PIN_POR_HORA', 1), mute_logger('odoo.addons.dcasa_socios.models.acceso'):
            self.assertFalse(self.Partner._dcasa_olvide_pin('6200-1009', ahora=despues))
        self.assertFalse(self.correos(otra))
        self.assertTrue(self.Partner._dcasa_olvide_pin('6200-1009', ahora=despues))

    def test_si_los_correos_a_clientes_no_salen_no_se_promete_ni_se_crea_nada(self):
        self.verificar_correo()
        with patch(f'{RES_PARTNER}._dcasa_puede_mandar_verificacion', return_value=False):
            self.assertFalse(self.Partner._dcasa_correos_a_clientes())
            self.assertFalse(self.Partner._dcasa_olvide_pin('6200-1001'))
            with self.assertRaisesRegex(UserError, 'no están saliendo'):
                self.socia._dcasa_enviar_acceso_correo('Vendedora de Prueba')
        self.assertFalse(self.correos())
        self.assertFalse(self.socia._dcasa_acceso_pendiente())
        self.assertTrue(self.Partner._dcasa_correos_a_clientes(), 'Sin dcasa_correo lo decide Odoo')

    # ------------------------------------------------------------------
    # Nada por RPC, nada a mano
    # ------------------------------------------------------------------

    def test_nada_de_esto_se_llama_por_rpc_ni_se_escribe_a_mano(self):
        gerente = new_test_user(self.env, login='acceso_rpc_gerente', name='Gerente Acceso',
                                groups='base.group_user,sales_team.group_sale_manager')
        admin = new_test_user(self.env, login='acceso_rpc_admin', name='Admin Acceso',
                              groups='base.group_user,base.group_system,base.group_partner_manager')
        portal = new_test_user(self.env, login='acceso_rpc_portal', name='Portal Acceso', groups='base.group_portal')
        llamadas = (
            ('_dcasa_acceso_crear', ['enlace', 'x']), ('_dcasa_acceso_sello', ['enlace', 'x', self.ahora]),
            ('_dcasa_acceso_por_enlace', ['1-x']), ('_dcasa_acceso_por_codigo', ['62001001', '00000000']),
            ('_dcasa_acceso_elegir_pin', [PIN_NUEVO, PIN_NUEVO]), ('_dcasa_acceso_anular', []),
            ('_dcasa_enviar_acceso_correo', ['x']), ('_dcasa_olvide_pin', ['62001001']),
            ('_dcasa_acceso_por_pase', [{}]), ('_dcasa_encolar_correo', ['a', 'b', {}, 'acceso']),
        )
        for usuario in (gerente, portal):
            for metodo, argumentos in llamadas:
                with self.subTest(usuario=usuario.login, metodo=metodo), self.assertRaises(AccessError):
                    call_kw(self.env(user=usuario)['res.partner'], metodo, [self.socia.ids, *argumentos], {})
        for metodo in ('_buscar', '_afiliar', '_dar_acceso', '_desbloquear', '_reenviar_verificacion',
                       '_cambiar_celular', '_tarjeta', '_permisos'):
            with self.subTest(metodo=metodo), self.assertRaises(AccessError):
                call_kw(self.env(user=gerente)['dcasa.socio.atencion'], metodo, [[]], {})
        # Ni el administrador escribe el sello a mano (con él se fabricaría un enlace para cualquier cuenta).
        for usuario in (gerente, admin):
            for campo, valor in (('dcasa_acceso_huella', 'a' * 64), ('dcasa_acceso_vence', '2099-01-01 00:00:00'),
                                 ('dcasa_acceso_tipo', 'enlace'), ('dcasa_acceso_intentos', 0)):
                with self.subTest(usuario=usuario.login, campo=campo), self.assertRaises(AccessError):
                    self.socia.with_user(usuario).write({campo: valor})
        self.assertFalse(self.socia.dcasa_acceso_huella)
