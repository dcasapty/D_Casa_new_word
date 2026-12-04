"""Revisión adversarial independiente del 2026-12-04 sobre el ACCESO de los clientes a su cuenta de puntos: cada
hallazgo con su prueba.

* Con solo el celular de otra persona no se toma su cuenta de la tienda: el correo de una ficha que es un usuario de la
  tienda no se cambia desde la web, y la sesión de la tienda sola no completa datos (pasos a-d del hallazgo 1).
* El correo que alguien verificó antes que la dueña de la ficha no sobrevive a que la tienda le dé acceso (WhatsApp o
  código del mostrador) ni a que le reinicien el PIN (hallazgo 2).
* El enlace o el código que sirve para elegir un PIN nunca vuelve al navegador de quien atiende si no es Gerencia: el
  canal WhatsApp es solo de Gerencia, exigido en el servidor (hallazgo 3).
* El registro y «Completar mis datos» no sirven para averiguar qué celulares ni qué correos son de clientes (4 y 5).
* Lo que solo escribe el enlace del correo tampoco se escribe al crear un contacto (6).
* Nada de lo que escribe un visitante da error 500: «²», una «ñ» donde va un código, números enormes (10).
* El enlace de verificar el correo sale con la dirección pública del sitio, nunca con la cabecera Host (11).
* Un socio no pide un premio de vendedores con su número (C1) y con el PIN temporal no ve su saldo (C2).
"""
import json
import os
import re
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from odoo import Command, fields
from odoo.addons.mail.models.mail_mail import MailMail
from odoo.addons.website_sale.tests.common import MockRequest
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import mute_logger

from ..controllers.main import YA_ESTA, premio_pedido
from ..models import reglas as R
from ..models.acceso import CLASE_ACCESO
from ..models.correo_marca import CABECERA_CORREO
from .common import SociosCommon

PIN = '482915'
PIN_NUEVO = '739164'
TEXTO_DEL_CORREO = 'Si ese correo es nuevo en D’CASA'


def usuario(env, login, *grupos):
    return env['res.users'].with_context(no_reset_password=True).create({
        'name': login.replace('_', ' ').title(), 'login': login, 'password': login,
        'group_ids': [Command.set([env.ref(grupo).id for grupo in ('base.group_user', *grupos)])],
    })


def verificar(ficha, correo=None):
    ficha.sudo().write({'dcasa_correo_verificado': correo or ficha.email,
                        'dcasa_correo_verificado_en': fields.Datetime.now()})


@tagged('post_install', '-at_install')
class TestRevisionAccesoModelo(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env['res.partner']
        cls.vendedora = usuario(cls.env, 'rev_acceso_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = usuario(cls.env, 'rev_acceso_caja', 'dcasa_base.group_caja')
        cls.gerencia = usuario(cls.env, 'rev_acceso_gerencia', 'dcasa_base.group_gerencia')

    def socia(self, nombre, telefono, correo, con_pin=True):
        socia = self.Partner.create({'name': nombre, 'phone': telefono, 'email': correo})
        socia._dcasa_asegurar_ficha()
        socia.write({'dcasa_terminos_version': R.VERSION_TERMINOS,
                     'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        if con_pin:
            socia._dcasa_guardar_pin(PIN)
        return socia

    def atencion(self, quien):
        return self.env['dcasa.socio.atencion'].with_user(quien)

    def correos(self, ficha):
        return self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', ficha.id)])

    # ------------------------------------------------------------------
    # 1. La cuenta de la tienda de otra persona no se toma con el celular
    # ------------------------------------------------------------------

    def test_01_el_correo_de_la_ficha_de_un_usuario_de_la_tienda_no_se_cambia_desde_la_web(self):
        usuario_tienda = new_test_user(self.env, login='tienda.uno@example.com', groups='base.group_portal',
                                       name='Tienda Uno', email='tienda.uno@example.com')
        ficha = usuario_tienda.partner_id
        ficha.write({'phone': '6910-0001'})
        ficha._dcasa_asegurar_ficha()
        self.assertTrue(ficha._dcasa_es_cuenta_de_usuario())
        self.assertFalse(ficha._dcasa_correo_se_puede_corregir())
        self.assertEqual(ficha._dcasa_completar_datos(correo='atacante.uno@example.com'), {})
        self.assertEqual((ficha.email, usuario_tienda.login), ('tienda.uno@example.com', 'tienda.uno@example.com'))
        # Sin correo en la ficha pero con usuario: tampoco se escribe uno desde la web.
        ficha.write({'email': False})
        self.assertEqual(ficha._dcasa_completar_datos(correo='atacante.dos@example.com'), {})
        self.assertFalse(ficha.email)
        # Una ficha corriente, sin usuario, sigue pudiendo corregir su correo sin verificar.
        normal = self.socia('Sin Usuario', '6910-0002', 'mal.escrito.uno@example.com')
        self.assertFalse(normal._dcasa_es_cuenta_de_usuario())
        self.assertEqual(normal._dcasa_completar_datos(correo='bien.escrito.uno@example.com'),
                         {'email': 'bien.escrito.uno@example.com'})

    def test_01_el_correo_que_es_el_login_de_un_usuario_no_se_cambia(self):
        new_test_user(self.env, login='login.ajeno@example.com', groups='base.group_portal', name='Login Ajeno',
                      email='otro.correo.del.usuario@example.com')
        ficha = self.socia('Misma Direccion', '6910-0003', 'login.ajeno@example.com')
        self.assertTrue(ficha._dcasa_es_cuenta_de_usuario(), 'Su correo es el acceso de un usuario')
        self.assertFalse(ficha._dcasa_correo_se_puede_corregir())
        self.assertEqual(ficha._dcasa_completar_datos(correo='atacante.tres@example.com'), {})
        self.assertEqual(ficha.email, 'login.ajeno@example.com')

    def test_01_el_usuario_de_un_contacto_de_la_empresa_cuenta_para_la_ficha_de_la_empresa(self):
        empresa = self.Partner.create({'name': 'Empresa Con Usuario', 'is_company': True, 'phone': '6910-0004',
                                       'email': 'empresa.con.usuario@example.com'})
        contacto = self.Partner.create({'name': 'Contacto Empresa', 'parent_id': empresa.id,
                                        'email': 'contacto.empresa@example.com'})
        self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Contacto Empresa', 'login': 'contacto.empresa@example.com', 'partner_id': contacto.id,
            'group_ids': [Command.set([self.env.ref('base.group_portal').id])]})
        self.assertTrue(empresa._dcasa_es_cuenta_de_usuario())
        self.assertFalse(empresa._dcasa_correo_se_puede_corregir())

    # ------------------------------------------------------------------
    # 2. El correo verificado de quien reclamó antes no sobrevive al acceso del mostrador
    # ------------------------------------------------------------------

    def test_02_el_acceso_del_mostrador_quita_el_correo_verificado_y_avisa(self):
        for canal, telefono in (('whatsapp', '6920-0001'), ('codigo', '6920-0002')):
            with self.subTest(canal=canal):
                atacante = f'atacante.{canal}@example.com'
                socia = self.socia(f'Victima {canal}', telefono, atacante)
                verificar(socia)
                self.assertTrue(socia._dcasa_correo_esta_verificado())
                secreto = socia._dcasa_correo_enlace('https://dcasapty.com')   # un enlace de verificar pendiente
                self.assertTrue(secreto)
                resultado = self.atencion(self.gerencia)._dar_acceso(socia.id, canal)
                self.assertTrue(resultado['ok'])
                self.assertFalse(socia._dcasa_correo_esta_verificado(), 'El correo de antes ya no es de confianza')
                self.assertFalse(socia.dcasa_correo_verificado_en)
                self.assertFalse(socia.sudo().dcasa_correo_secreto, 'El enlace de verificar pendiente murió')
                self.assertEqual(self.Partner._dcasa_correo_leer_enlace(secreto.rsplit('/', 1)[1])[1], 'no')
                self.assertFalse(resultado['ficha']['correo_verificado'])
                # Al correo que estaba verificado le llega el aviso (sin ningún enlace secreto).
                aviso = self.correos(socia)
                self.assertEqual(len(aviso), 1)
                self.assertIn(atacante, aviso.email_to)
                self.assertIn('Cambió el acceso a tu cuenta', aviso.subject)
                self.assertIn(CLASE_ACCESO, aviso.headers)
                self.assertIn(CABECERA_CORREO, aviso.headers)
                self.assertNotIn('pin/nuevo', aviso.body_html)
                self.assertIn('/mi-cuenta', aviso.body_html)
                # «Olvidé mi PIN» con el correo viejo ya no manda ningún enlace.
                antes = set(self.correos(socia).ids)
                self.assertFalse(self.Partner._dcasa_olvide_pin(telefono))
                nuevos = [correo for correo in self.correos(socia) if correo.id not in antes]
                self.assertFalse(nuevos)

    def test_02_la_historia_completa_el_atacante_no_retoma_la_cuenta(self):
        socia = self.socia('Victima Completa', '6920-0010', 'atacante.historia@example.com')
        verificar(socia)   # el atacante reclamó la ficha antes que su dueña y verificó SU correo
        resultado = self.atencion(self.gerencia)._dar_acceso(socia.id, 'whatsapp')
        texto = parse_qs(urlsplit(resultado['url']).query)['text'][0]
        secreto = re.search(r'/socios/pin/nuevo#([\w-]+)', texto).group(1)
        ficha = self.Partner._dcasa_acceso_por_enlace(secreto)
        self.assertEqual(ficha, socia)
        ficha._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)   # la dueña elige su PIN
        self.assertTrue(socia._dcasa_pin_correcto(PIN_NUEVO))
        antes = set(self.correos(socia).ids)
        self.assertFalse(self.Partner._dcasa_olvide_pin('6920-0010'), 'El correo del atacante ya no sirve')
        self.assertFalse([c for c in self.correos(socia) if c.id not in antes and 'pin/nuevo#' in (c.body_html or '')])

    def test_02_reiniciar_el_pin_por_el_equipo_tambien_quita_el_correo_verificado(self):
        socia = self.socia('Victima Reinicio', '6920-0020', 'atacante.reinicio@example.com')
        verificar(socia)
        socia.with_user(self.gerencia).action_dcasa_reiniciar_pin()
        self.assertTrue(socia.dcasa_pin_temporal)
        self.assertFalse(socia._dcasa_correo_esta_verificado())
        self.assertFalse(self.Partner._dcasa_olvide_pin('6920-0020'))
        self.assertTrue([c for c in self.correos(socia) if 'Cambió el acceso' in c.subject])

    def test_02_por_correo_el_correo_verificado_sigue_siendo_de_confianza(self):
        socia = self.socia('Por Correo', '6920-0030', 'duena.legitima@example.com')
        verificar(socia)
        resultado = self.atencion(self.vendedora)._dar_acceso(socia.id, 'correo')
        self.assertEqual(resultado['correo'], 'duena.legitima@example.com')
        self.assertTrue(socia._dcasa_correo_esta_verificado(), 'El enlace sale a ESE correo: sigue verificado')
        self.assertFalse([c for c in self.correos(socia) if 'Cambió el acceso' in c.subject])

    def test_02_el_aviso_es_de_mejor_esfuerzo_y_nunca_frena_el_acceso(self):
        socia = self.socia('Aviso Falla', '6920-0040', 'aviso.falla@example.com')
        verificar(socia)
        with patch('odoo.addons.dcasa_socios.models.correo_marca.ResPartner._dcasa_encolar_correo',
                   side_effect=RuntimeError('fallo de prueba')), \
                mute_logger('odoo.addons.dcasa_socios.models.acceso'):
            resultado = self.atencion(self.gerencia)._dar_acceso(socia.id, 'codigo')
        self.assertTrue(resultado['ok'], 'Un aviso que no sale no frena el acceso')
        self.assertFalse(socia._dcasa_correo_esta_verificado())
        self.assertTrue(socia._dcasa_acceso_pendiente())

    # ------------------------------------------------------------------
    # 3. El enlace o el código nunca vuelven al navegador de quien no es Gerencia
    # ------------------------------------------------------------------

    def test_03_el_whatsapp_y_el_codigo_son_solo_de_gerencia_en_el_servidor(self):
        socia = self.socia('Solo Gerencia', '6930-0001', 'solo.gerencia@example.com')
        verificar(socia)
        for quien in (self.vendedora, self.caja):
            permisos = self.atencion(quien)._permisos()
            self.assertFalse(permisos['whatsapp'])
            self.assertFalse(permisos['codigo'])
            self.assertTrue(permisos['acceso'], 'Dar acceso por correo sigue siendo de Ventas')
            for canal in ('whatsapp', 'codigo'):
                with self.subTest(quien=quien.login, canal=canal), self.assertRaisesRegex(AccessError, 'Gerencia'):
                    self.atencion(quien)._dar_acceso(socia.id, canal)
            self.assertFalse(socia.sudo().dcasa_acceso_huella, 'No se generó ningún enlace ni código')
            self.assertTrue(socia._dcasa_correo_esta_verificado(), 'Ni se tocó su correo')
        permisos = self.atencion(self.gerencia)._permisos()
        self.assertTrue(permisos['whatsapp'] and permisos['codigo'])

    def test_03_el_json_de_la_vendedora_no_trae_ningun_enlace_ni_codigo_en_ningun_canal(self):
        socia = self.socia('Sin Fugas', '6930-0002', 'sin.fugas@example.com')
        verificar(socia)
        for quien in (self.vendedora, self.caja):
            respuestas = [self.atencion(quien)._buscar(celular='6930-0002'),
                          self.atencion(quien)._dar_acceso(socia.id, 'correo')]
            for respuesta in respuestas:
                with self.subTest(quien=quien.login):
                    for clave in ('url', 'codigo', 'donde', 'donde_corto'):
                        self.assertNotIn(clave, respuesta, 'Ni un enlace ni un código vuelven al navegador')
                    texto = json.dumps(respuesta, default=str)
                    for rastro in ('/socios/pin/nuevo', 'wa.me', 'api.whatsapp.com', '#'):
                        self.assertNotIn(rastro, texto)
        # El enlace salió, pero al buzón del cliente (el servidor lo manda; no vuelve al navegador).
        self.assertTrue([c for c in self.correos(socia) if 'pin/nuevo#' in (c.body_html or '')])

    # ------------------------------------------------------------------
    # 6. Lo que solo escribe el enlace del correo no se escribe al crear un contacto
    # ------------------------------------------------------------------

    def test_06_crear_un_contacto_con_correo_verificado_solo_lo_hace_el_sistema(self):
        ahora = fields.Datetime.now()
        for valores in ({'dcasa_correo_verificado': 'cobra.sin.buzon@example.com'},
                        {'dcasa_correo_verificado_en': ahora},
                        {'dcasa_correo_verificado': 'cobra.sin.buzon@example.com', 'dcasa_correo_verificado_en': ahora},
                        {'dcasa_correo_secreto': 'x'}, {'dcasa_correo_enlace_usado': 'x'}):
            for quien in (self.vendedora, self.gerencia):
                with self.subTest(valores=list(valores), quien=quien.login), self.assertRaises(AccessError):
                    self.Partner.with_user(quien).create(dict({'name': 'Contacto Con Sello'}, **valores))
        nuevo = self.Partner.with_user(self.vendedora).create({'name': 'Contacto Normal', 'phone': '6960-0001'})
        self.assertFalse(nuevo.dcasa_correo_verificado)
        # El sistema (con sudo) sí lo escribe: así lo hace el enlace del correo.
        verificado = self.Partner.sudo().create({'name': 'Verificada Por Enlace', 'email': 'enlace.real@example.com',
                                                 'dcasa_correo_verificado': 'enlace.real@example.com',
                                                 'dcasa_correo_verificado_en': ahora})
        self.assertTrue(verificado._dcasa_correo_esta_verificado())

    # ------------------------------------------------------------------
    # 10. Nada de lo que escribe un visitante da error 500
    # ------------------------------------------------------------------

    def test_10_un_superindice_no_es_un_numero(self):
        for texto in ('²', '²³', '1²', '٣', ' ²', '', None, 5, ['1'], '9' * 19, '9' * 5000, '-1', '1.5', 'x'):
            with self.subTest(texto=texto if not isinstance(texto, str) else texto[:12]):
                self.assertIsNone(R.entero_ascii(texto))
        self.assertEqual(R.entero_ascii(' 12 '), 12)
        self.assertEqual(R.entero_ascii('0007'), 7)
        self.assertEqual(R.problema_del_pin('²³²³²³'), 'no-son-digitos')
        self.assertEqual(R.problema_del_pin('٣٤٥٦٧٨'), 'no-son-digitos')
        self.assertIsNone(R.problema_del_pin('739164'))

    def test_10_los_enlaces_con_superindices_o_numeros_enormes_solo_no_sirven(self):
        socia = self.socia('Enlace Raro', '6990-0001', 'enlace.raro@example.com')
        for token in ('²-' + 'a' * 30, f'{socia.id}²-' + 'a' * 30, '9' * 5000 + '-' + 'a' * 30, f'{socia.id}-ñandú'):
            with self.subTest(token=token[:15]):
                self.assertFalse(self.Partner._dcasa_acceso_por_enlace(token))
        url = socia._dcasa_correo_enlace('https://dcasapty.com')
        id_, vence, firma = url.rsplit('/', 1)[1].split('-', 2)
        malos = ('²-1-x', '1-²-x', f'{id_}-{"9" * 5000}-x', f'{id_}-{vence}-ñandú', f'{id_}-{vence}-{firma[:-1]}ñ')
        for token in malos:
            with self.subTest(token=token[:15]):
                self.assertEqual(self.Partner._dcasa_correo_leer_enlace(token)[1], 'no')
                self.assertFalse(self.Partner._dcasa_verificar_correo(token))
        self.assertEqual(self.Partner._dcasa_correo_leer_enlace(url.rsplit('/', 1)[1])[1], 'sirve', 'El bueno sí sirve')

    def test_10_el_premio_del_formulario_nunca_revienta(self):
        premio = self.env['dcasa.premio'].create({'name': 'Premio Numerado', 'tipo': 'producto', 'puntos': 100})
        with MockRequest(self.env, website=self.env.ref('website.default_website')):
            for texto in ('²', '٣', '9' * 5000, 'x', '', None, '-1'):
                with self.subTest(texto=texto if not isinstance(texto, str) else texto[:12]):
                    self.assertFalse(premio_pedido(texto))
            self.assertEqual(premio_pedido(f' {premio.id} '), premio)
            self.assertFalse(premio_pedido('99999999'), 'Uno que no existe, vacío')


@tagged('post_install', '-at_install')
class TestRevisionAccesoWeb(HttpCase):
    """Las rutas, como las llama el navegador."""

    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.Partner = self.env['res.partner']
        self.Premio = self.env['dcasa.premio']
        self.authenticate(None, None)

    # --- Como el navegador ----------------------------------------------------------------------

    def csrf(self):
        return re.search(r'csrf_token: "([^"]+)"', self.url_open('/socios/terminos').text).group(1)

    def post(self, url, **datos):
        datos['csrf_token'] = self.csrf()
        return self.url_open(url, data=datos)

    @staticmethod
    def ruta(respuesta):
        return '/' + respuesta.url.split('://', 1)[-1].split('/', 1)[-1].split('?')[0].rstrip('/')

    def entrar(self, celular, pin=PIN):
        self.authenticate(None, None)
        return self.post('/socios/entrar', celular=celular, pin=pin)

    def registrar(self, celular, correo='', **extra):
        datos = {'nombre': 'Luis', 'apellido': 'Registro', 'celular': celular, 'pin': PIN, 'pin2': PIN, 'acepta': 'on',
                 'correo': correo}
        datos.update(extra)
        self.authenticate(None, None)
        return self.post('/socios/registro', **datos)

    def socia(self, nombre, telefono, correo=None, con_pin=True, verificada=False):
        socia = self.Partner.create({'name': nombre, 'phone': telefono, 'email': correo or False})
        socia._dcasa_asegurar_ficha()
        socia.write({'dcasa_terminos_version': R.VERSION_TERMINOS,
                     'dcasa_terminos_aceptados_en': fields.Datetime.now() - timedelta(days=400)})
        if con_pin:
            socia._dcasa_guardar_pin(PIN)
        if verificada:
            verificar(socia)
        return socia

    def correos(self, ficha):
        return self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', ficha.id)], order='id desc')

    # ------------------------------------------------------------------
    # 1. Pasos a-d: con el celular de otra persona no se toma su cuenta de la tienda
    # ------------------------------------------------------------------

    def test_01_pasos_a_d_el_celular_no_da_la_cuenta_de_la_tienda_de_otra_persona(self):
        # a) la víctima tiene usuario de la tienda (su login es su correo), su ficha tiene celular y ninguna compra
        victima = new_test_user(self.env, login='victima.tienda@example.com', password='clave-victima-1',
                                groups='base.group_portal', name='Victima Tienda', email='victima.tienda@example.com')
        victima.partner_id.write({'phone': '6900-0001'})
        # b) el atacante se registra con ese celular y reclama la ficha sin pedir código
        respuesta = self.registrar('6900-0001', correo='atacante.real@example.com', nombre='Atacante', apellido='Mora',
                                   pin=PIN_NUEVO, pin2=PIN_NUEVO)
        self.assertEqual(self.ruta(respuesta), '/mi-cuenta')
        victima.partner_id.invalidate_recordset()
        self.assertTrue(victima.partner_id.dcasa_reclamada, 'La reclamó: así era el ataque')
        self.assertEqual(victima.partner_id.email, 'victima.tienda@example.com', 'El registro no le pone su correo')
        # c) con esa sesión, «Completar mis datos» no cambia el correo con el que la víctima entra a la tienda
        respuesta = self.post('/mi-cuenta/datos/completar', correo='atacante.real@example.com')
        self.assertEqual(self.ruta(respuesta), '/mi-cuenta/datos')
        self.assertIn('No había nada nuevo que guardar', respuesta.text)
        victima.invalidate_recordset()
        victima.partner_id.invalidate_recordset()
        self.assertEqual((victima.partner_id.email, victima.email, victima.login),
                         ('victima.tienda@example.com',) * 3)
        # d) «¿Olvidaste tu contraseña?» de la tienda sigue yendo al correo de la víctima, nunca al del atacante
        vistos = []
        original = MailMail.create

        def espia(modelo, vals_list, *args, **kwargs):
            creados = original(modelo, vals_list, *args, **kwargs)
            vistos.extend(f'{m.email_to or ""} {" ".join(m.recipient_ids.mapped("email"))}' for m in creados)
            return creados
        with patch.object(MailMail, 'create', espia):
            self.env['res.users'].sudo().reset_password('victima.tienda@example.com')
        destinos = ' '.join(vistos)
        self.assertIn('victima.tienda@example.com', destinos)
        self.assertNotIn('atacante.real@example.com', destinos)
        self.assertFalse(self.Partner.search([('email', '=', 'atacante.real@example.com')]))

    def test_01_el_registro_tampoco_pone_su_correo_a_la_ficha_de_un_usuario_sin_correo(self):
        sin_correo = new_test_user(self.env, login='sin.correo.ficha@example.com', password='clave-sin-correo-1',
                                   groups='base.group_portal', name='Sin Correo Ficha',
                                   email='sin.correo.ficha@example.com')
        sin_correo.partner_id.write({'phone': '6900-0002', 'email': False})
        self.assertEqual(self.ruta(self.registrar('6900-0002', correo='atacante.dos@example.com')), '/mi-cuenta')
        sin_correo.partner_id.invalidate_recordset()
        self.assertTrue(sin_correo.partner_id.dcasa_reclamada)
        self.assertFalse(sin_correo.partner_id.email, 'La ficha de un usuario no recibe el correo de quien la reclamó')

    def test_01_la_sesion_de_la_tienda_sola_no_completa_datos(self):
        new_test_user(self.env, login='tienda.sola@example.com', password='clave-tienda-1',
                      groups='base.group_portal', name='Tienda Sola', email='tienda.sola@example.com'
                      ).partner_id.write({'phone': '6900-0010'})
        self.authenticate('tienda.sola@example.com', 'clave-tienda-1')
        html = self.url_open('/mi-cuenta/datos').text
        self.assertNotIn('action="/mi-cuenta/datos/completar"', html, 'No se le ofrece lo que no puede hacer')
        respuesta = self.post('/mi-cuenta/datos/completar', correo='otro@example.com', cumple_dia='3', cumple_mes='3')
        self.assertEqual(self.ruta(respuesta), '/mi-cuenta/datos')
        self.assertIn('entra con tu celular y tu PIN', respuesta.text)
        ficha = self.Partner.search([('email', '=', 'tienda.sola@example.com')])
        self.assertEqual((len(ficha), ficha.dcasa_cumple), (1, False))
        self.assertFalse(self.Partner.search([('email', '=', 'otro@example.com')]))

    def test_01_con_el_pin_del_programa_sigue_completando_los_datos(self):
        socia = self.socia('Con Pin Completa', '6900-0020', correo=None)
        self.entrar('6900-0020')
        html = self.url_open('/mi-cuenta/datos').text
        self.assertIn('action="/mi-cuenta/datos/completar"', html)
        self.assertIn('name="correo"', html)
        respuesta = self.post('/mi-cuenta/datos/completar', correo='Completa.Con.Pin@Example.com', cumple_dia='3',
                              cumple_mes='4')
        self.assertIn('Listo: guardamos tus datos.', respuesta.text)
        socia.invalidate_recordset()
        self.assertEqual((socia.email, socia.dcasa_cumple), ('completa.con.pin@example.com', '04-03'))
        self.assertTrue(self.correos(socia), 'Salió el enlace para verificarlo')

    # ------------------------------------------------------------------
    # 4. El código que no es ASCII no hace de buscador de celulares
    # ------------------------------------------------------------------

    def test_04_un_codigo_con_enie_da_el_mismo_texto_que_uno_malo_y_nunca_500(self):
        con_historia = self.socia('Con Historia', '6870-0001', 'con.historia@example.com', con_pin=False)
        self.env['dcasa.movimiento']._asentar(con_historia, 'ajuste', 100, 'test', motivo='Saldo de prueba')
        sin_pin = self.socia('Sin Pin Con Codigo', '6870-0003', 'sin.pin.codigo@example.com', con_pin=False)
        self.assertTrue(con_historia.dcasa_socio_codigo and sin_pin.dcasa_socio_codigo)
        for celular in ('6870-0001', '6870-0003'):
            for codigo in ('ñandú', 'DCA²²²²²²', 'DCAXXXXXX', ''):
                with self.subTest(celular=celular, codigo=codigo):
                    respuesta = self.registrar(celular, codigo=codigo)
                    self.assertEqual(respuesta.status_code, 200)
                    if celular == '6870-0001':   # tiene historia: sin su código no se reclama, sea cual sea el error
                        self.assertIn(YA_ESTA.split('.')[0], respuesta.text)
                        self.assertFalse(con_historia.dcasa_reclamada)
        # El celular que no existe: se registra y llega a Mi cuenta, con un código raro que se ignora (200, no 500).
        respuesta = self.registrar('6870-0002', codigo='ñandú')
        self.assertEqual((respuesta.status_code, self.ruta(respuesta)), (200, '/mi-cuenta'))

    # ------------------------------------------------------------------
    # 5. El correo repetido no se delata: mismo camino y misma respuesta que con uno libre
    # ------------------------------------------------------------------

    def test_05_registro_con_correo_repetido_o_libre_termina_igual(self):
        self.socia('Existente Real', '6800-1001', 'existente.real@example.com')
        repetido = self.registrar('6800-2002', correo='existente.real@example.com')
        libre = self.registrar('6800-2003', correo='libre.de.verdad@example.com')
        self.assertEqual((repetido.status_code, self.ruta(repetido)), (200, '/mi-cuenta'))
        self.assertEqual((libre.status_code, self.ruta(libre)), (200, '/mi-cuenta'))
        self.assertNotIn('No pudimos crear', repetido.text)
        socio_repetido = self.Partner.search([('dcasa_celular', '=', '68002002')])
        socio_libre = self.Partner.search([('dcasa_celular', '=', '68002003')])
        self.assertTrue(socio_repetido.dcasa_reclamada and socio_libre.dcasa_reclamada)
        self.assertFalse(socio_repetido.email, 'El correo de otro contacto no se guarda ni se dice de quién es')
        self.assertEqual(socio_libre.email, 'libre.de.verdad@example.com')
        self.assertEqual(len(self.Partner.search([('email', '=', 'existente.real@example.com')])), 1)

    def test_05_reclamar_una_ficha_con_correo_repetido_tambien_termina_igual(self):
        self.socia('Dueña Del Correo', '6800-3001', 'duena.del.correo@example.com')
        ficha = self.Partner.create({'name': 'Cliente Solo Telefono', 'phone': '6800-3002'})
        respuesta = self.registrar('6800-3002', correo='duena.del.correo@example.com')
        self.assertEqual((respuesta.status_code, self.ruta(respuesta)), (200, '/mi-cuenta'))
        ficha.invalidate_recordset()
        self.assertTrue(ficha.dcasa_reclamada)
        self.assertFalse(ficha.email)

    def test_05_completar_datos_responde_igual_con_un_correo_repetido_o_libre(self):
        self.socia('Dueña Del Correo Dos', '6800-4001', 'duena.dos@example.com')
        con_repetido = self.socia('Prueba Repetido', '6800-4002', correo=None)
        con_libre = self.socia('Prueba Libre', '6800-4003', correo=None)
        textos = {}
        for socia, correo, clave in ((con_repetido, 'duena.dos@example.com', 'repetido'),
                                     (con_libre, 'libre.dos@example.com', 'libre')):
            self.entrar(socia.dcasa_celular)
            respuesta = self.post('/mi-cuenta/datos/completar', correo=correo, cumple_dia='9', cumple_mes='9')
            self.assertEqual((respuesta.status_code, self.ruta(respuesta)), (200, '/mi-cuenta/datos'))
            self.assertIn('Listo: guardamos tus datos.', respuesta.text)
            self.assertIn(TEXTO_DEL_CORREO, respuesta.text)
            self.assertNotIn('No pudimos guardar', respuesta.text)
            textos[clave] = re.search(r'Listo: guardamos tus datos\.[^<]*', respuesta.text).group(0)
        self.assertEqual(textos['repetido'], textos['libre'], 'La respuesta no distingue un correo de otro contacto')
        con_repetido.invalidate_recordset()
        con_libre.invalidate_recordset()
        self.assertFalse(con_repetido.email)
        self.assertEqual(con_libre.email, 'libre.dos@example.com')
        self.assertEqual((con_repetido.dcasa_cumple, con_libre.dcasa_cumple), ('09-09', '09-09'),
                         'Lo demás sí se guarda')
        self.assertTrue(self.correos(con_libre), 'Con el correo libre sale el enlace')
        self.assertFalse(self.correos(con_repetido), 'Con el repetido no sale nada (no hay a dónde)')

    # ------------------------------------------------------------------
    # 10. «²» y números enormes en cada ruta: nunca 500
    # ------------------------------------------------------------------

    def test_10_ninguna_ruta_da_500_con_superindices(self):
        socia = self.socia('Superindice', '6700-0001', 'super.indice@example.com')
        for url, datos in (('/socios/pin/abrir', {'enlace': '²-' + 'a' * 30}),
                           ('/socios/pin/abrir', {'enlace': f'{socia.id}²-' + 'a' * 30}),
                           ('/socios/pin/abrir', {'enlace': '9' * 5000 + '-' + 'a' * 30}),
                           ('/mi-cuenta/correo/²-1-x', None), ('/mi-cuenta/correo/1-²-x', None),
                           ('/mi-cuenta/correo/1-' + '9' * 3000 + '-x', None), ('/mi-cuenta/correo/1-2-ñandú', None)):
            with self.subTest(url=url[:30], datos=datos):
                respuesta = self.post(url, **datos) if datos else self.url_open(url)
                self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.post('/mi-cuenta/correo/²-1-x').status_code, 200)

    def test_10_canjear_completar_y_registrarse_con_superindices(self):
        self.Premio.search([('libre', '=', False)]).write({'active': False})
        socia = self.socia('Superindice Dos', '6700-0002', 'super.indice.dos@example.com')
        self.env['dcasa.movimiento']._asentar(socia, 'ajuste', 500, 'test', motivo='Saldo de prueba')
        self.entrar('6700-0002')
        for premio_id in ('²', '9' * 5000):
            with self.subTest(premio_id=premio_id[:10]):
                respuesta = self.post('/socios/canjear', premio_id=premio_id, volver='premios')
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('Ese premio ya no está disponible', respuesta.text)
        respuesta = self.post('/mi-cuenta/datos/completar', cumple_mes='²', cumple_dia='²')
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('Elige el día y el mes', respuesta.text)
        respuesta = self.post('/mi-cuenta/datos/completar', cumple_mes='1', cumple_dia='9' * 5000)
        self.assertEqual(respuesta.status_code, 200)
        for mes, dia in (('²', '²'), ('x', 'y'), ('1', '²'), ('9' * 5000, '1')):
            with self.subTest(mes=mes[:5], dia=dia[:5]):
                respuesta = self.registrar('6700-0099', cumple_mes=mes, cumple_dia=dia)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('Esa fecha de cumpleaños no existe', respuesta.text)
        self.assertFalse(self.Partner.search([('dcasa_celular', '=', '67000099')]))
        # Un PIN hecho de superíndices tampoco revienta: lo explica.
        respuesta = self.registrar('6700-0098', pin='²³²³²³', pin2='²³²³²³')
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('solo números', respuesta.text)

    # ------------------------------------------------------------------
    # 11. El enlace de verificar el correo sale con la dirección pública del sitio, no con la cabecera Host
    # ------------------------------------------------------------------

    def test_11_el_enlace_de_verificar_sale_con_la_direccion_publica_y_no_con_la_del_pedido(self):
        """El sitio responde en 127.0.0.1:puerto (de donde sale ``host_url``, que sigue a la cabecera ``Host``); la
        dirección pública es otra: el enlace del correo lleva la pública, nunca lo que mande quien pide la página."""
        self.env['ir.config_parameter'].sudo().set_param('web.base.url', 'https://tienda.dcasa-prueba.example')
        socia = self.socia('Host Falso', '6710-0001', 'host.falso@example.com')
        sin_correo = self.socia('Host Falso Dos', '6710-0002', correo=None)
        publica = self.Partner._dcasa_base_publica()
        self.assertNotIn(urlsplit(self.base_url()).netloc, publica, 'La prueba distingue la pública de la del pedido')
        self.entrar('6710-0001')
        self.post('/mi-cuenta/datos/verificar-correo')
        cuerpo = self.correos(socia)[:1].body_html or ''
        enlace = re.search(r'(https?://[^"\s<]*/mi-cuenta/correo/[\w-]+)', cuerpo)
        self.assertTrue(enlace, 'Salió el correo con el enlace')
        self.assertTrue(enlace.group(1).startswith(f'{publica}/mi-cuenta/correo/'), enlace.group(1))
        self.assertNotIn(urlsplit(self.base_url()).netloc, cuerpo)
        # Y con el correo recién escrito en «Completar mis datos».
        self.entrar('6710-0002')
        self.post('/mi-cuenta/datos/completar', correo='host.falso.dos@example.com')
        cuerpo = self.correos(sin_correo)[:1].body_html or ''
        self.assertIn(f'{publica}/mi-cuenta/correo/', cuerpo)
        self.assertNotIn(urlsplit(self.base_url()).netloc, cuerpo)

    # ------------------------------------------------------------------
    # C1. Un socio no canjea un premio de vendedores con su número
    # ------------------------------------------------------------------

    def test_c1_un_premio_de_vendedores_no_se_pide_desde_el_canje_de_socios(self):
        self.Premio.search([('libre', '=', False)]).write({'active': False})
        de_vendedores = self.Premio.create({'name': 'Premio Solo Vendedores', 'tipo': 'producto', 'puntos': 100,
                                            'para_vendedores': True})
        de_socios = self.Premio.create({'name': 'Premio De Socios', 'tipo': 'producto', 'puntos': 100})
        agotado = self.Premio.create({'name': 'Premio Agotado', 'tipo': 'producto', 'puntos': 100,
                                      'stock_limitado': True, 'stock': 0})
        socia = self.socia('Canjea Mal', '6720-0001', 'canjea.mal@example.com')
        self.env['dcasa.movimiento']._asentar(socia, 'ajuste', 1000, 'test', motivo='Saldo de prueba')
        self.entrar('6720-0001')
        for premio in (de_vendedores, agotado):
            with self.subTest(premio=premio.name):
                respuesta = self.post('/socios/canjear', premio_id=premio.id, volver='premios')
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('Ese premio ya no está disponible', respuesta.text)
        self.assertFalse(self.env['dcasa.canje'].search([('partner_id', '=', socia.id)]))
        self.assertEqual(socia.dcasa_saldo, 1000, 'No se gastó ningún punto')
        # El de socios, por el mismo camino, sí se pide y lleva al ticket.
        respuesta = self.post('/socios/canjear', premio_id=de_socios.id, volver='premios')
        self.assertIn('/socios/canjes/', respuesta.url)
        self.assertEqual(len(self.env['dcasa.canje'].search([('partner_id', '=', socia.id)])), 1)

    # ------------------------------------------------------------------
    # C2. Con el PIN temporal no se ve el saldo ni los códigos de los premios pedidos
    # ------------------------------------------------------------------

    def test_c2_con_el_pin_temporal_el_catalogo_no_ensena_saldo_ni_codigos(self):
        self.Premio.search([('libre', '=', False)]).write({'active': False})
        premio = self.Premio.create({'name': 'Premio Visible', 'tipo': 'producto', 'puntos': 100})
        socia = self.socia('Pin Temporal', '6730-0001', 'pin.temporal@example.com')
        self.env['dcasa.movimiento']._asentar(socia, 'ajuste', 4321, 'test', motivo='Saldo de prueba')
        canje = self.env['dcasa.canje']._pedir(socia, premio)
        socia._dcasa_guardar_pin(PIN_NUEVO, temporal=True)
        self.entrar('6730-0001', pin=PIN_NUEVO)
        respuesta = self.url_open('/socios/premios')
        self.assertEqual(self.ruta(respuesta), '/socios/pin', 'Primero elige un PIN que solo él sepa')
        self.assertNotIn(canje.codigo, respuesta.text)
        self.assertNotIn('4,321', respuesta.text)
        # El visitante sin sesión sigue viendo el catálogo público (sin saldo).
        self.authenticate(None, None)
        publico = self.url_open('/socios/premios')
        self.assertEqual(self.ruta(publico), '/socios/premios')
        self.assertIn('Premio Visible', publico.text)
        self.assertNotIn(canje.codigo, publico.text)
        # Con su PIN ya elegido, ve lo suyo.
        socia._dcasa_guardar_pin(PIN)
        self.entrar('6730-0001')
        propio = self.url_open('/socios/premios')
        self.assertEqual(self.ruta(propio), '/socios/premios')
        self.assertIn('Premio Visible', propio.text)
