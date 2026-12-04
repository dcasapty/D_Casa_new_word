"""«Atender a un socio» (models/atencion.py, controllers/atender.py): lo que hace el equipo con el cliente enfrente.

* Quién puede cada cosa: vendedora, Caja y Gerencia; el resto del equipo, el portal y el visitante, nada.
* Afiliar: por el celular escrito de varias formas, al cliente que solo lo tiene en su teléfono (el que le escribió a
  Juan), creando la ficha, y el candado de «un celular, una persona».
* Dar acceso: nadie del equipo ve ni elige un PIN; el enlace va al WhatsApp de su celular o a su correo VERIFICADO; el
  código para dictar, solo Gerencia. Queda en la ficha quién, cuándo y por dónde.
* Desbloquear, reenviar la verificación, cambió de número (Gerencia) y dos fichas con el mismo celular.
"""
import os
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from ..models import reglas as R
from ..models.atencion import PARAM_SOLO_GERENCIA
from .common import SociosCommon

PIN = '482915'
PIN_NUEVO = '739164'


def usuario(env, login, *grupos):
    return env['res.users'].with_context(no_reset_password=True).create({
        'name': login.replace('_', ' ').title(), 'login': login, 'password': login,
        'group_ids': [Command.set([env.ref(grupo).id for grupo in ('base.group_user', *grupos)])],
    })


@tagged('post_install', '-at_install')
class TestAtenderSocio(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env['res.partner']
        cls.vendedora = usuario(cls.env, 'atender_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = usuario(cls.env, 'atender_caja', 'dcasa_base.group_caja')
        cls.gerencia = usuario(cls.env, 'atender_gerencia', 'dcasa_base.group_gerencia')
        cls.bodega = usuario(cls.env, 'atender_bodega')   # del equipo, pero no de Ventas
        cls.portal = new_test_user(cls.env, login='atender_portal', groups='base.group_portal', name='Portal Atender')
        cls.socia = cls.Partner.create({'name': 'Rosa Atender Díaz', 'phone': '6300-2001',
                                        'email': 'rosa.atender@example.com'})
        cls.socia._dcasa_asegurar_ficha()

    def setUp(self):
        super().setUp()
        self.socia.write({'dcasa_terminos_version': R.VERSION_TERMINOS,
                          'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        self.socia._dcasa_guardar_pin(PIN)

    def atencion(self, quien):
        return self.env['dcasa.socio.atencion'].with_user(quien)

    def notas(self, ficha):
        return ficha.message_ids.sorted('id')

    def verificar_correo(self, ficha=None):
        ficha = ficha or self.socia
        ficha.write({'dcasa_correo_verificado': ficha.email, 'dcasa_correo_verificado_en': fields.Datetime.now()})

    # ------------------------------------------------------------------
    # Quién puede
    # ------------------------------------------------------------------

    def test_permisos_por_rol(self):
        esperado = {
            self.vendedora: {'buscar', 'afiliar', 'acceso', 'desbloquear', 'verificar'},
            self.caja: {'buscar', 'afiliar', 'acceso', 'desbloquear', 'verificar'},
            self.gerencia: {'buscar', 'afiliar', 'acceso', 'desbloquear', 'verificar', 'whatsapp', 'codigo', 'ajustar',
                            'celular'},
            self.bodega: set(),
            self.portal: set(),
        }
        for quien, puede in esperado.items():
            with self.subTest(quien=quien.login):
                permisos = self.atencion(quien)._permisos()
                self.assertEqual({accion for accion, si in permisos.items() if si}, puede)

    def test_quien_no_es_de_ventas_no_busca_ni_hace_nada(self):
        antes = (self.socia.dcasa_acceso_huella, len(self.socia.message_ids), self.Partner.search_count([]))
        llamadas = (
            ('_buscar', {'celular': '6300-2001'}), ('_buscar', {'partner_id': self.socia.id}),
            ('_afiliar', {'partner_id': self.cliente.id}), ('_afiliar', {'nombre': 'Nueva X', 'celular': '63002099'}),
            ('_dar_acceso', {'partner_id': self.socia.id, 'canal': 'whatsapp'}),
            ('_dar_acceso', {'partner_id': self.socia.id, 'canal': 'codigo'}),
            ('_desbloquear', {'partner_id': self.socia.id}), ('_reenviar_verificacion', {'partner_id': self.socia.id}),
            ('_cambiar_celular', {'partner_id': self.socia.id, 'celular': '6300-2098'}),
        )
        for quien in (self.bodega, self.portal):
            for metodo, argumentos in llamadas:
                with self.subTest(quien=quien.login, metodo=metodo), self.assertRaises(AccessError):
                    getattr(self.atencion(quien), metodo)(**argumentos)
        self.assertEqual((self.socia.dcasa_acceso_huella, len(self.socia.message_ids), self.Partner.search_count([])),
                         antes)
        self.assertFalse(self.cliente.dcasa_socio_codigo)

    def test_lo_que_es_solo_de_gerencia(self):
        for quien in (self.vendedora, self.caja):
            A = self.atencion(quien)
            with self.subTest(quien=quien.login):
                with self.assertRaisesRegex(AccessError, 'Gerencia'):
                    A._dar_acceso(self.socia.id, 'codigo')
                with self.assertRaisesRegex(AccessError, 'Gerencia'):
                    A._cambiar_celular(self.socia.id, '6300-2098')
                # «Ajustar puntos» sigue siendo el asistente de siempre, con su regla de siempre.
                with self.assertRaises(AccessError):
                    self.socia.with_user(quien).action_dcasa_ajustar()
        self.assertFalse(self.socia.dcasa_acceso_huella)
        self.assertEqual(self.socia.dcasa_celular, '63002001')
        accion = self.socia.with_user(self.gerencia).action_dcasa_ajustar()
        self.assertEqual(accion['res_model'], 'dcasa.ajuste.wizard')

    def test_con_el_interruptor_dar_acceso_y_desbloquear_son_solo_de_gerencia(self):
        self.env['ir.config_parameter'].sudo().set_param(PARAM_SOLO_GERENCIA, 'True')
        for _fallo in range(5):
            self.socia._dcasa_registrar_fallo()
        for quien in (self.vendedora, self.caja):
            A = self.atencion(quien)
            with self.subTest(quien=quien.login):
                self.assertFalse(A._permisos()['acceso'])
                self.assertFalse(A._permisos()['desbloquear'])
                with self.assertRaisesRegex(AccessError, 'Gerencia'):
                    A._dar_acceso(self.socia.id, 'whatsapp')
                with self.assertRaisesRegex(AccessError, 'Gerencia'):
                    A._desbloquear(self.socia.id)
                self.assertTrue(A._buscar(celular='63002001')['ok'], 'Buscar y afiliar siguen siendo de Ventas')
        self.assertTrue(self.socia._dcasa_bloqueada())
        self.assertTrue(self.atencion(self.gerencia)._dar_acceso(self.socia.id, 'whatsapp')['ok'])
        self.atencion(self.gerencia)._desbloquear(self.socia.id)

    # ------------------------------------------------------------------
    # Buscar
    # ------------------------------------------------------------------

    def test_buscar_por_el_celular_escrito_de_cualquier_forma(self):
        self.env['dcasa.movimiento']._asentar(self.socia, 'ajuste', 1250, 'prueba', motivo='Saldo de prueba')
        for escrito in ('6300-2001', '63002001', '6300 2001', '+507 6300-2001', '507 6300 2001', '0050763002001',
                        ' 6300.2001 '):
            with self.subTest(escrito=escrito):
                resultado = self.atencion(self.vendedora)._buscar(celular=escrito)
                self.assertTrue(resultado['ok'])
                self.assertEqual(resultado['celular_fmt'], '6300-2001')
                self.assertEqual([ficha['id'] for ficha in resultado['fichas']], self.socia.ids)
        ficha = resultado['fichas'][0]
        self.assertEqual((ficha['nombre'], ficha['codigo'], ficha['celular_fmt'], ficha['llave']),
                         ('Rosa Atender Díaz', self.socia.dcasa_socio_codigo, '6300-2001', 'esta'))
        self.assertTrue(ficha['en_programa'] and ficha['tiene_pin'])
        self.assertFalse(ficha['bloqueada'] or ficha['suspendido'] or ficha['archivada'])
        self.assertEqual((ficha['puntos'], ficha['puntos_fmt'], ficha['usables']), (1250, '1,250', 1250))
        self.assertEqual((ficha['correo'], ficha['correo_verificado']), ('rosa.atender@example.com', False))
        self.assertEqual(ficha['ultima_compra'], 'Todavía no tiene compras')
        for malo in ('', '123', '6300-200', 'abc', '+1 305 555 1234', None, 63002001):
            with self.subTest(malo=malo):
                resultado = self.atencion(self.vendedora)._buscar(celular=malo)
                self.assertFalse(resultado['ok'])
                self.assertIn('no parece de Panamá', resultado['error'])
        nadie = self.atencion(self.vendedora)._buscar(celular='6399-9999')
        self.assertTrue(nadie['ok'])
        self.assertEqual(nadie['fichas'], [])

    def test_la_tarjeta_dice_como_esta_la_cuenta_y_nunca_trae_secretos(self):
        self.factura(self.socia, precio=100.0)
        for _fallo in range(5):
            self.socia._dcasa_registrar_fallo()
        self.socia._dcasa_acceso_crear('enlace', 'Alguien')
        ficha = self.atencion(self.caja)._buscar(celular='6300-2001')['fichas'][0]
        self.assertTrue(ficha['bloqueada'])
        self.assertIn('minutos', ficha['bloqueada_falta'])
        self.assertEqual(ficha['intentos'], 5)
        self.assertIn('sumó 107 puntos', ficha['ultima_compra'])
        self.assertEqual(ficha['acceso_pendiente']['tipo'], 'enlace')
        aplanado = repr(ficha)
        for secreto in (self.socia.dcasa_acceso_huella, self.socia.sudo().dcasa_pin_hash, PIN):
            self.assertNotIn(secreto, aplanado)
        self.assertNotIn('pin_hash', aplanado)
        self.socia.dcasa_socio_estado = 'suspendido'
        self.assertTrue(self.atencion(self.caja)._buscar(celular='6300-2001')['fichas'][0]['suspendido'])

    def test_dos_fichas_viejas_con_el_mismo_celular_salen_las_dos(self):
        repetida = self.Partner.with_context(dcasa_sin_duplicados=True).create(
            {'name': 'Rosa A. Díaz (repetida)', 'phone': '+507 6300-2001'})
        resultado = self.atencion(self.vendedora)._buscar(celular='6300 2001')
        self.assertEqual([ficha['id'] for ficha in resultado['fichas']], [self.socia.id, repetida.id],
                         'Primero la que tiene el celular como llave del programa')
        self.assertEqual([ficha['llave'] for ficha in resultado['fichas']], ['esta', 'ninguna'])
        # No se le da el celular de una a la otra: a la repetida no se le puede dar acceso, y lo dice.
        self.atencion(self.vendedora)._afiliar(partner_id=repetida.id)
        self.assertTrue(repetida.dcasa_socio_codigo)
        self.assertFalse(repetida.dcasa_celular, 'El celular es la llave de UNA ficha')
        with self.assertRaisesRegex(UserError, 'le falta su celular del programa'):
            self.atencion(self.gerencia)._dar_acceso(repetida.id, 'whatsapp')

    # ------------------------------------------------------------------
    # Afiliar
    # ------------------------------------------------------------------

    def test_afiliar_a_un_cliente_que_ya_existe_deja_la_nota_a_su_nombre(self):
        resultado = self.atencion(self.vendedora)._afiliar(partner_id=self.cliente.id)
        ficha = resultado['fichas'][0]
        self.assertTrue(ficha['en_programa'])
        self.assertFalse(ficha['tiene_pin'], 'Afiliar no le pone PIN a nadie')
        self.assertEqual(self.cliente.dcasa_celular, '60000002')
        self.assertEqual(self.cliente.dcasa_creado_por, 'atender_vendedora')
        self.assertFalse(self.cliente.dcasa_terminos_aceptados_en,
                         'Los términos los acepta la persona, no la vendedora')
        nota = self.notas(self.cliente)[-1]
        self.assertIn('Atender Vendedora la afilió al programa de socios', nota.body)
        self.assertEqual(nota.author_id, self.vendedora.partner_id)
        cuantas = len(self.cliente.message_ids)
        self.atencion(self.vendedora)._afiliar(partner_id=self.cliente.id)   # otra vez: no cambia nada ni anota de más
        self.assertEqual(len(self.cliente.message_ids), cuantas)

    def test_afiliar_en_un_paso_al_cliente_que_solo_tiene_su_celular_en_el_telefono(self):
        """El callejón de la auditoría: le escribió a Juan o compró en la tienda; su ficha tiene el teléfono pero no el
        «celular del programa». Se busca por su celular, sale su ficha y «Afiliar» la deja lista en un paso."""
        de_juan = self.Partner.sudo().create({'name': 'WhatsApp 6300-2010', 'phone': '+507 6300-2010',
                                              'dcasa_creado_por': 'juan'})
        resultado = self.atencion(self.vendedora)._buscar(celular='6300-2010')
        self.assertEqual([ficha['id'] for ficha in resultado['fichas']], de_juan.ids)
        self.assertEqual((resultado['fichas'][0]['en_programa'], resultado['fichas'][0]['llave']), (False, 'ninguna'))
        ficha = self.atencion(self.vendedora)._afiliar(partner_id=de_juan.id)['fichas'][0]
        self.assertEqual((ficha['en_programa'], ficha['llave'], ficha['celular_fmt']), (True, 'esta', '6300-2010'))
        self.assertTrue(self.atencion(self.gerencia)._dar_acceso(de_juan.id, 'whatsapp')['ok'])

    def test_afiliar_creando_la_ficha_con_nombre_y_celular(self):
        antes = self.Partner.search_count([])
        resultado = self.atencion(self.vendedora)._afiliar(nombre='  Nuria   Nueva  Soto ', celular='+507 6300-2020')
        self.assertEqual(self.Partner.search_count([]), antes + 1)
        ficha = resultado['fichas'][0]
        nueva = self.Partner.browse(ficha['id'])
        self.assertEqual(nueva.name.upper(), 'NURIA NUEVA SOTO')
        self.assertEqual((nueva.dcasa_celular, ficha['en_programa'], ficha['tiene_pin']), ('63002020', True, False))
        self.assertTrue(nueva.dcasa_socio_codigo.startswith('DCA'))
        self.assertIn('creó la ficha y la afilió', self.notas(nueva)[-1].body)
        self.assertEqual(self.notas(nueva)[-1].author_id, self.vendedora.partner_id)
        for nombre, celular, dice in (('', '6300-2021', 'nombre y el apellido'), ('Ana', '123', 'no parece de Panamá'),
                                      ('Xy', '6300-2021', 'nombre y el apellido')):
            with self.subTest(nombre=nombre, celular=celular), self.assertRaisesRegex(UserError, dice):
                self.atencion(self.vendedora)._afiliar(nombre=nombre, celular=celular)

    def test_afiliar_no_crea_otra_ficha_si_el_celular_ya_es_de_alguien(self):
        antes = self.Partner.search_count([])
        for celular in ('6300-2001', '+507 6300 2001', '6000-0002'):   # la socia (llave) y un cliente (solo teléfono)
            with self.subTest(celular=celular), self.assertRaisesRegex(UserError, 'ya es de «'):
                self.atencion(self.vendedora)._afiliar(nombre='Intrusa Repetida', celular=celular)
        self.assertEqual(self.Partner.search_count([]), antes, 'Un celular, una persona: no nace otra ficha')

    # ------------------------------------------------------------------
    # Dar acceso / Restablecer PIN
    # ------------------------------------------------------------------

    def test_dar_acceso_por_whatsapp_va_al_celular_de_la_ficha_y_nadie_ve_un_pin(self):
        resultado = self.atencion(self.gerencia)._dar_acceso(self.socia.id, 'whatsapp')
        self.assertEqual((resultado['ok'], resultado['canal'], resultado['minutos']),
                         (True, 'whatsapp', R.MINUTOS_ENLACE_PIN))
        consulta = parse_qs(urlsplit(resultado['url']).query)
        self.assertEqual(consulta['phone'], ['50763002001'], 'Solo al celular del programa de ESA ficha')
        texto = consulta['text'][0]
        self.assertIn('Hola Rosa', texto)
        self.assertIn('no lo compartas con nadie', texto)
        token = re.search(r'/socios/pin/nuevo#([\w-]+)', texto).group(1)
        self.assertEqual(self.Partner._dcasa_acceso_por_enlace(token), self.socia)
        # Nadie del equipo ve ni elige un PIN: no viaja ninguno, y el de la socia sigue siendo el suyo.
        self.assertNotRegex(repr({clave: valor for clave, valor in resultado.items() if clave != 'url'}), r'\b\d{6}\b')
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN))
        self.assertFalse(self.socia.dcasa_pin_temporal)
        nota = self.notas(self.socia)[-1]
        self.assertIn('Atender Gerencia preparó un WhatsApp al 6300-2001', nota.body)
        self.assertEqual(nota.author_id, self.gerencia.partner_id)
        self.assertNotIn(token.split('-', 1)[1], ' '.join(self.socia.message_ids.mapped('body')),
                         'El enlace nunca queda en la ficha')
        self.assertEqual(resultado['ficha']['acceso_pendiente']['tipo'], 'enlace')
        # El cliente elige su PIN; queda a nombre de quien le dio el acceso.
        self.Partner._dcasa_acceso_por_enlace(token)._dcasa_acceso_elegir_pin(PIN_NUEVO, PIN_NUEVO)
        self.assertIn('enlace que mandó Atender Gerencia', self.notas(self.socia)[-1].body)

    def test_dar_acceso_por_correo_solo_al_correo_verificado(self):
        with self.assertRaisesRegex(UserError, 'no está verificado'):
            self.atencion(self.vendedora)._dar_acceso(self.socia.id, 'correo')
        self.assertFalse(self.socia.dcasa_acceso_huella)
        self.assertFalse(self.env['mail.mail'].search([('res_id', '=', self.socia.id), ('model', '=', 'res.partner')]))
        self.verificar_correo()
        resultado = self.atencion(self.vendedora)._dar_acceso(self.socia.id, 'correo')
        self.assertEqual((resultado['ok'], resultado['canal'], resultado['correo']),
                         (True, 'correo', 'rosa.atender@example.com'))
        self.assertNotIn('url', resultado, 'Por correo, quien atiende no ve el enlace')
        self.assertNotIn('/socios/pin/nuevo', repr(resultado))
        correo = self.env['mail.mail'].search([('res_id', '=', self.socia.id), ('model', '=', 'res.partner')])
        self.assertEqual(len(correo), 1)
        self.assertIn('Te lo mandamos desde la tienda', correo.body_html)
        self.assertIn('le mandó a su correo (rosa.atender@example.com)', self.notas(self.socia)[-1].body)
        sin_correo = self.Partner.create({'name': 'Sin Correo Atender', 'phone': '6300-2030'})
        sin_correo._dcasa_asegurar_ficha()
        with self.assertRaisesRegex(UserError, 'no tiene correo'):
            self.atencion(self.vendedora)._dar_acceso(sin_correo.id, 'correo')

    def test_el_codigo_para_dictar_es_solo_de_gerencia_y_queda_a_su_nombre(self):
        resultado = self.atencion(self.gerencia)._dar_acceso(self.socia.id, 'codigo')
        self.assertEqual((resultado['canal'], resultado['minutos']), ('codigo', R.MINUTOS_CODIGO_PIN))
        self.assertRegex(resultado['codigo'], r'^\d{4} \d{4}$')
        self.assertTrue(resultado['donde'].endswith('/socios/pin/codigo'))
        nota = self.notas(self.socia)[-1]
        self.assertIn('Atender Gerencia (Gerencia) generó en el mostrador un código', nota.body)
        self.assertNotIn(resultado['codigo'].replace(' ', ''), nota.body.replace(' ', ''),
                         'El código nunca queda en la ficha')
        self.assertEqual(self.Partner._dcasa_acceso_por_codigo('6300-2001', resultado['codigo']), self.socia)
        with self.assertRaisesRegex(UserError, 'WhatsApp, correo o código'):
            self.atencion(self.gerencia)._dar_acceso(self.socia.id, 'paloma')

    def test_no_se_le_da_acceso_a_quien_no_esta_listo(self):
        self.socia.dcasa_socio_estado = 'suspendido'
        with self.assertRaisesRegex(UserError, 'suspendido'):
            self.atencion(self.gerencia)._dar_acceso(self.socia.id, 'whatsapp')
        with self.assertRaisesRegex(UserError, 'afílialo'):
            self.atencion(self.gerencia)._dar_acceso(self.cliente.id, 'whatsapp')
        for malo in (0, -1, None, 'x', True, 99999999):
            with self.subTest(malo=malo), self.assertRaises(UserError):
                self.atencion(self.gerencia)._dar_acceso(malo, 'whatsapp')
        with self.assertRaisesRegex(UserError, 'no es de un cliente'):
            self.atencion(self.gerencia)._dar_acceso(self.company.partner_id.id, 'whatsapp')

    # ------------------------------------------------------------------
    # Desbloquear, verificar, cambió de número
    # ------------------------------------------------------------------

    def test_desbloquear_quita_el_candado_y_queda_la_nota(self):
        with self.assertRaisesRegex(UserError, 'no está bloqueada'):
            self.atencion(self.vendedora)._desbloquear(self.socia.id)
        for _fallo in range(5):
            self.socia._dcasa_registrar_fallo()
        self.assertTrue(self.socia._dcasa_bloqueada())
        ficha = self.atencion(self.caja)._desbloquear(self.socia.id)['fichas'][0]
        self.assertFalse(ficha['bloqueada'])
        self.assertEqual((self.socia.dcasa_intentos_fallidos, self.socia.dcasa_bloqueado_hasta), (0, False))
        nota = self.notas(self.socia)[-1]
        self.assertIn('desbloqueada por Atender Caja', nota.body)
        self.assertEqual(nota.author_id, self.caja.partner_id)
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN), 'Desbloquear no toca el PIN')

    def test_reenviar_la_verificacion_del_correo(self):
        resultado = self.atencion(self.vendedora)._reenviar_verificacion(self.socia.id)
        self.assertEqual(resultado['correo'], 'rosa.atender@example.com')
        correo = self.env['mail.mail'].search([('res_id', '=', self.socia.id), ('model', '=', 'res.partner')])
        self.assertEqual(len(correo), 1)
        self.assertIn('/mi-cuenta/correo/', correo.body_html)
        self.assertIn('Atender Vendedora le reenvió a su correo', self.notas(self.socia)[-1].body)
        with self.assertRaisesRegex(UserError, 'hace un momento'):
            self.atencion(self.vendedora)._reenviar_verificacion(self.socia.id)
        self.verificar_correo()
        with self.assertRaisesRegex(UserError, 'ya está verificado'):
            self.atencion(self.vendedora)._reenviar_verificacion(self.socia.id)

    def test_gerencia_le_cambia_el_celular_a_quien_cambio_de_numero(self):
        self.socia._dcasa_acceso_crear('enlace', 'Alguien')
        ficha = self.atencion(self.gerencia)._cambiar_celular(self.socia.id, '+507 6300-2040')['fichas'][0]
        self.assertEqual((ficha['celular_fmt'], ficha['llave']), ('6300-2040', 'esta'))
        self.assertEqual(self.socia.dcasa_celular, '63002040')
        self.assertEqual(R.celular_de_mostrador(self.socia.phone), '63002040', 'El teléfono de la ficha cambia con él')
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN), 'Su PIN sigue igual')
        self.assertFalse(self.socia._dcasa_acceso_pendiente(), 'El enlace pendiente se anula')
        nota = self.notas(self.socia)[-1]
        self.assertIn('cambió el celular del programa de 6300-2001 a 6300-2040', nota.body)
        self.assertEqual(nota.author_id, self.gerencia.partner_id)
        self.assertEqual(self.Partner._dcasa_por_celular('6300-2040'), self.socia)
        self.assertFalse(self.Partner._dcasa_por_celular('6300-2001'))
        for celular, dice in (('6300-2040', 'ya es su celular'), ('6000-0001', 'ya es de «'), ('123', 'no parece')):
            with self.subTest(celular=celular), self.assertRaisesRegex(UserError, dice):
                self.atencion(self.gerencia)._cambiar_celular(self.socia.id, celular)
        self.assertEqual(self.socia.dcasa_celular, '63002040')


@tagged('post_install', '-at_install')
class TestAtenderSocioHttp(HttpCase):
    """Las rutas de la pantalla, como las llama el navegador: el permiso se exige en el servidor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = usuario(cls.env, 'atender_http_vendedora', 'dcasa_base.group_vendedora')
        cls.gerencia = usuario(cls.env, 'atender_http_gerencia', 'dcasa_base.group_gerencia')
        cls.bodega = usuario(cls.env, 'atender_http_bodega')
        cls.portal = new_test_user(cls.env, login='atender_http_portal', password='atender_http_portal',
                                   groups='base.group_portal', name='Portal Http')
        cls.socia = cls.env['res.partner'].create({'name': 'Sara Http Mora', 'phone': '6300-3001'})
        cls.socia._dcasa_asegurar_ficha()

    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        patcher.start()
        self.addCleanup(patcher.stop)

    def pedir(self, ruta, **parametros):
        return self.make_jsonrpc_request(f'/dcasa/socios/atender/{ruta}', parametros)

    def test_sin_la_pimienta_del_pin_lo_dice_en_vez_de_fallar(self):
        self.authenticate('atender_http_gerencia', 'atender_http_gerencia')
        with patch.dict(os.environ, {'DCASA_PIN_PEPPER': ''}):
            respuesta = self.pedir('acceso', partner_id=self.socia.id, canal='whatsapp')
        self.assertFalse(respuesta['ok'])
        self.assertIn('DCASA_PIN_PEPPER', respuesta['error'])
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia.sudo().dcasa_acceso_huella)

    def test_la_vendedora_busca_afilia_y_no_recibe_enlaces(self):
        self.authenticate('atender_http_vendedora', 'atender_http_vendedora')
        resultado = self.pedir('buscar', celular='6300 3001')
        self.assertTrue(resultado['ok'])
        self.assertEqual(resultado['fichas'][0]['nombre'], 'Sara Http Mora')
        self.assertTrue(resultado['permisos']['acceso'])
        self.assertFalse(resultado['permisos']['whatsapp'], 'El WhatsApp devuelve el enlace a quien atiende: Gerencia')
        self.assertFalse(resultado['permisos']['codigo'])
        # Lo que no puede vuelve como un aviso en palabras sencillas, y no cambia nada ni devuelve ningún enlace.
        self.socia.sudo()._dcasa_acceso_crear('enlace', 'prueba')
        huella = self.socia.sudo().dcasa_acceso_huella
        for canal in ('whatsapp', 'codigo'):
            with self.subTest(canal=canal):
                negado = self.pedir('acceso', partner_id=self.socia.id, canal=canal)
                self.assertEqual((negado['ok'], negado['causa']), (False, 'sin_permiso'))
                self.assertIn('Gerencia', negado['error'])
                self.assertNotIn('url', negado)
                self.assertNotIn('codigo', negado)
        cambio = self.pedir('celular', partner_id=self.socia.id, celular='6300-3099')
        self.assertEqual((cambio['ok'], cambio['causa']), (False, 'sin_permiso'))
        self.socia.invalidate_recordset()
        self.assertEqual(self.socia.dcasa_celular, '63003001')
        self.assertEqual((self.socia.sudo().dcasa_acceso_tipo, self.socia.sudo().dcasa_acceso_huella),
                         ('enlace', huella), 'Sigue el mismo enlace: la vendedora no generó ninguno')
        nueva = self.pedir('afiliar', nombre='Tina Http Nueva', celular='6300-3002')
        self.assertTrue(nueva['ok'])
        self.assertTrue(nueva['fichas'][0]['en_programa'])
        repetida = self.pedir('afiliar', nombre='Tina Otra Vez', celular='6300-3002')
        self.assertFalse(repetida['ok'])
        self.assertIn('ya es de «', repetida['error'])
        self.assertFalse(self.pedir('desbloquear', partner_id=self.socia.id)['ok'], 'No está bloqueada: lo dice')
        self.assertFalse(self.pedir('verificar', partner_id=self.socia.id)['ok'], 'No tiene correo: lo dice')

    def test_gerencia_da_acceso_por_whatsapp_por_la_ruta(self):
        self.authenticate('atender_http_gerencia', 'atender_http_gerencia')
        self.assertTrue(self.pedir('buscar', celular='6300 3001')['permisos']['whatsapp'])
        acceso = self.pedir('acceso', partner_id=self.socia.id, canal='whatsapp')
        self.assertTrue(acceso['ok'])
        self.assertIn('phone=50763003001', acceso['url'])

    def test_el_resto_del_equipo_y_el_portal_no_pasan(self):
        for login in ('atender_http_bodega', 'atender_http_portal'):
            self.authenticate(login, login)
            for ruta, parametros in (('buscar', {'celular': '6300-3001'}), ('afiliar', {'partner_id': self.socia.id}),
                                     ('acceso', {'partner_id': self.socia.id, 'canal': 'whatsapp'}),
                                     ('desbloquear', {'partner_id': self.socia.id}),
                                     ('verificar', {'partner_id': self.socia.id}),
                                     ('celular', {'partner_id': self.socia.id, 'celular': '6300-3098'})):
                with self.subTest(login=login, ruta=ruta):
                    respuesta = self.pedir(ruta, **parametros)
                    self.assertEqual((respuesta['ok'], respuesta['causa']), (False, 'sin_permiso'))
                    self.assertNotIn('fichas', respuesta, 'Ni siquiera se entera de si el celular existe')
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia.sudo().dcasa_acceso_huella)
        self.assertEqual(self.socia.dcasa_celular, '63003001')

    def test_sin_sesion_no_hay_nada(self):
        self.authenticate(None, None)
        respuesta = self.opener.post(self.base_url() + '/dcasa/socios/atender/buscar',
                                     json={'jsonrpc': '2.0', 'method': 'call', 'params': {'celular': '6300-3001'}})
        self.assertNotIn('Sara Http Mora', respuesta.text)
        self.assertNotIn('"fichas"', respuesta.text)
