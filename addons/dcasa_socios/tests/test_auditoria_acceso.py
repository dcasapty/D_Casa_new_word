"""Lo que encontró la auditoría del 2026-12-03 en el acceso a la cuenta del socio, cada hallazgo con su prueba.

1. La cuenta sin PIN de un vendedor del programa (o de cualquier ficha con asientos) se reclamaba solo con el celular.
2. Reclamar una cuenta no dejaba rastro de quién, cuándo ni por dónde.
3. Una vendedora escribía a mano los datos del programa (código, candado, términos, estado, celular).
4. El login y el registro contestaban distinto según el celular fuera o no de un cliente.
6. Cambiar el PIN no contaba los fallos del PIN actual; con el PIN temporal de la tienda se podía canjear.
7. La cuenta de fallos del candado no se borraba nunca.
8. Quien ya era cliente (compró en la tienda, le escribió a Juan) no podía registrarse ni entrar: un callejón.
"""
import os
import re
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.service.model import call_kw
from odoo.tests import HttpCase, tagged

from ..controllers.main import NO_COINCIDEN, YA_ESTA
from ..models import reglas as R
from .common import SociosCommon
from .test_atender import usuario

PIN = '482915'


# ----------------------------------------------------------------------------------------------------------------
# 3. Los datos del programa no se escriben a mano
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestDatosDelProgramaProtegidos(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = usuario(cls.env, 'protege_vendedora', 'dcasa_base.group_vendedora')
        cls.caja = usuario(cls.env, 'protege_caja', 'dcasa_base.group_caja')
        cls.gerencia = usuario(cls.env, 'protege_gerencia', 'dcasa_base.group_gerencia')
        cls.socia = cls.env['res.partner'].create({'name': 'Paula Protegida Ruiz', 'phone': '6400-1001'})
        cls.socia._dcasa_asegurar_ficha()

    def setUp(self):
        super().setUp()
        self.socia.write({'dcasa_terminos_version': 1,
                          'dcasa_terminos_aceptados_en': fields.Datetime.now() - timedelta(days=500)})
        self.socia._dcasa_guardar_pin(PIN)

    def foto(self):
        self.socia.invalidate_recordset()
        ficha = self.socia.sudo()
        return (ficha.dcasa_socio_codigo, ficha.dcasa_socio_estado, ficha.dcasa_celular, ficha.dcasa_cumple,
                ficha.dcasa_terminos_aceptados_en, ficha.dcasa_intentos_fallidos, ficha.dcasa_bloqueado_hasta,
                ficha.dcasa_pin_temporal, ficha.dcasa_creado_por, ficha.dcasa_pin_cambiado_en)

    def test_nadie_del_equipo_escribe_lo_que_es_del_sistema(self):
        for _fallo in range(5):
            self.socia._dcasa_registrar_fallo()
        antes = self.foto()
        ahora = fields.Datetime.to_string(fields.Datetime.now())
        intentos = (
            {'dcasa_socio_codigo': 'DCAHACK22'}, {'dcasa_socio_codigo': False},
            {'dcasa_terminos_aceptados_en': ahora}, {'dcasa_terminos_version': 9},
            {'dcasa_intentos_fallidos': 0}, {'dcasa_bloqueado_hasta': False}, {'dcasa_ultimo_fallo_en': False},
            {'dcasa_pin_temporal': True}, {'dcasa_creado_por': 'otra'}, {'dcasa_pin_cambiado_en': ahora},
            {'dcasa_referido_pagado_en': ahora}, {'dcasa_referido_en': ahora},
            {'name': 'Paula Cambiada', 'dcasa_bloqueado_hasta': False},
        )
        for quien in (self.vendedora, self.caja, self.gerencia):
            for valores in intentos:
                with self.subTest(quien=quien.login, valores=valores), self.assertRaises(AccessError):
                    self.socia.with_user(quien).write(dict(valores))
                with self.subTest(quien=quien.login, valores=valores, por='rpc'), self.assertRaises(AccessError):
                    call_kw(self.env(user=quien)['res.partner'], 'write', [self.socia.ids, dict(valores)], {})
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.socia.name, 'Paula Protegida Ruiz', 'Lo rechazado no deja nada a medias')
        self.assertTrue(self.socia._dcasa_bloqueada(), 'El candado no se quita a mano')

    def test_mover_la_fecha_de_los_terminos_ya_no_le_paga_registrarse_a_quien_ya_era_socio(self):
        """El hueco: con esa fecha movida a hoy, el reloj de misiones le pagaba «registrarse» a una socia de antes."""
        self.env['ir.config_parameter'].sudo().set_param(
            'dcasa_socios.misiones_desde', fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=1)))
        with self.assertRaises(AccessError):
            self.socia.with_user(self.vendedora).write(
                {'dcasa_terminos_aceptados_en': fields.Datetime.to_string(fields.Datetime.now())})
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertFalse(self.env['dcasa.movimiento'].search([('partner_id', '=', self.socia.id),
                                                              ('tipo', '=', 'mision')]))

    def test_el_estado_el_celular_y_el_cumple_ya_puesto_solo_los_cambia_gerencia_y_queda_la_nota(self):
        self.socia.dcasa_cumple = '03-15'
        antes = self.foto()
        for quien in (self.vendedora, self.caja):
            for valores in ({'dcasa_socio_estado': 'suspendido'}, {'dcasa_celular': '6400-1099'},
                            {'dcasa_celular': False}, {'dcasa_cumple': '12-24'}, {'dcasa_cumple': False}):
                with self.subTest(quien=quien.login, valores=valores), self.assertRaisesRegex(AccessError, 'Gerencia'):
                    self.socia.with_user(quien).write(dict(valores))
        self.assertEqual(self.foto(), antes)
        # Lo que la pantalla manda de más (sin cambiar nada) no molesta a nadie.
        self.socia.with_user(self.vendedora).write({
            'dcasa_socio_estado': 'activo', 'dcasa_celular': '6400-1001', 'dcasa_cumple': '03-15', 'comment': 'Nota'})
        self.assertEqual(self.foto(), antes)
        # Gerencia sí, y queda en la ficha quién, qué y de cuál a cuál.
        ficha = self.socia.with_user(self.gerencia)
        ficha.write({'dcasa_socio_estado': 'suspendido'})
        ficha.write({'dcasa_celular': '6400-1002', 'dcasa_cumple': '12-24'})
        self.socia.invalidate_recordset()
        self.assertEqual((self.socia.dcasa_socio_estado, self.socia.dcasa_celular, self.socia.dcasa_cumple),
                         ('suspendido', '64001002', '12-24'))
        notas = self.socia.message_ids.sorted('id')[-3:]
        cuerpo = ' | '.join(notas.mapped('body'))
        self.assertIn('Protege Gerencia cambió «Estado en el programa» de «Activo» a «Suspendido»', cuerpo)
        self.assertIn('de «64001001» a «64001002»', cuerpo)
        self.assertIn('de «03-15» a «12-24»', cuerpo)
        self.assertEqual(notas.author_id, self.gerencia.partner_id)

    def test_suspender_y_reactivar_dejan_su_nota(self):
        self.socia.with_user(self.gerencia).action_dcasa_suspender()
        self.assertEqual(self.socia.dcasa_socio_estado, 'suspendido')
        self.assertIn('de «Activo» a «Suspendido»', self.socia.message_ids.sorted('id')[-1].body)
        self.socia.with_user(self.gerencia).action_dcasa_activar()
        self.assertIn('de «Suspendido» a «Activo»', self.socia.message_ids.sorted('id')[-1].body)

    def test_llenar_un_cumple_vacio_lo_hace_cualquiera_de_ventas(self):
        """Así lo guarda Sofía con los permisos de la vendedora («el cumpleaños solo si falta»)."""
        self.assertFalse(self.socia.dcasa_cumple)
        self.socia.with_user(self.vendedora).write({'dcasa_cumple': '07-04'})
        self.assertEqual(self.socia.dcasa_cumple, '07-04')
        with self.assertRaisesRegex(AccessError, 'Gerencia'):
            self.socia.with_user(self.vendedora).write({'dcasa_cumple': '07-05'})

    def test_un_contacto_nuevo_no_nace_con_datos_del_programa(self):
        Partner = self.env['res.partner'].with_user(self.vendedora)
        ahora = fields.Datetime.to_string(fields.Datetime.now())
        for valores in ({'dcasa_socio_codigo': 'DCAHACK33'}, {'dcasa_terminos_aceptados_en': ahora},
                        {'dcasa_socio_estado': 'suspendido'}, {'dcasa_celular': '6400-1050'},
                        {'dcasa_creado_por': 'qr'}, {'dcasa_intentos_fallidos': 3}):
            with self.subTest(valores=valores), self.assertRaises(AccessError):
                Partner.create({'name': 'Contacto Con Trampa', **valores})
        # Tampoco con un ``default_*`` del contexto, que llega por RPC.
        with self.assertRaises(AccessError):
            Partner.with_context(default_dcasa_socio_codigo='DCAHACK44').create({'name': 'Contacto Con Contexto'})
        self.assertFalse(self.env['res.partner'].search([('name', 'like', 'Contacto Con')]))
        # Lo de siempre sigue igual: un contacto con su teléfono (lo que la pantalla manda de más no molesta).
        nuevo = Partner.create({'name': 'Contacto Normal', 'phone': '6400-1051', 'dcasa_socio_estado': 'activo',
                                'dcasa_cumple': '01-02'})
        self.assertEqual((nuevo.dcasa_socio_estado, nuevo.dcasa_cumple), ('activo', '01-02'))
        self.assertFalse(nuevo.dcasa_socio_codigo or nuevo.dcasa_celular)

    def test_los_caminos_del_programa_siguen_andando_para_la_vendedora(self):
        """Lo que hace el sistema por ella (con sudo): abrir la ficha, el candado del login, poner al padrino."""
        cliente = self.cliente.with_user(self.vendedora)
        cliente.action_dcasa_crear_ficha()
        self.assertTrue(self.cliente.dcasa_socio_codigo)
        self.cliente.with_user(self.vendedora)._dcasa_registrar_fallo()
        self.assertEqual(self.cliente.dcasa_intentos_fallidos, 1)
        otro = self.env['res.partner'].create({'name': 'Invitado Protegido', 'phone': '6400-1060'})
        otro.with_user(self.vendedora).write({'dcasa_referido_por_id': self.padrino.id})
        self.assertEqual(otro.dcasa_referido_por_id, self.padrino)
        self.assertTrue(otro.dcasa_referido_en)


# ----------------------------------------------------------------------------------------------------------------
# 7. El candado: la cuenta de fallos se borra sola con el tiempo
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestElCandadoDescansa(SociosCommon):

    def test_la_regla_pura(self):
        ahora = fields.Datetime.now()
        dia = timedelta(hours=R.HORAS_DE_DESCANSO_DEL_CANDADO)
        self.assertEqual(R.fallos_que_cuentan(5, ahora - timedelta(hours=1), None, ahora), 5)
        self.assertEqual(R.fallos_que_cuentan(5, ahora - dia, None, ahora), 0, 'Un día sin fallar: se borra')
        self.assertEqual(R.fallos_que_cuentan(5, ahora - dia + timedelta(minutes=1), None, ahora), 5)
        # Con el bloqueo de 24 horas, el día de descanso corre desde que el bloqueo TERMINA.
        self.assertEqual(R.fallos_que_cuentan(10, ahora - dia, ahora - timedelta(hours=1), ahora), 10)
        self.assertEqual(R.fallos_que_cuentan(10, ahora - 3 * dia, ahora - dia, ahora), 0)
        self.assertEqual(R.fallos_que_cuentan(0, None, None, ahora), 0)
        self.assertEqual(R.fallos_que_cuentan(7, None, None, ahora), 7, 'Sin fechas (fichas de antes) no se borra nada')
        self.assertEqual(R.fallos_que_cuentan(7, None, ahora - 2 * dia, ahora), 0)

    def test_un_fallo_suelto_un_mes_despues_ya_no_cierra_la_cuenta(self):
        socia = self.padrino
        socia._dcasa_guardar_pin(PIN)
        inicio = fields.Datetime.now() - timedelta(days=40)
        for minuto in range(5):
            socia._dcasa_registrar_fallo(ahora=inicio + timedelta(minutes=minuto))
        self.assertEqual(socia.dcasa_intentos_fallidos, 5)
        self.assertEqual(socia.dcasa_bloqueado_hasta, inicio + timedelta(minutes=4 + 15))
        # Antes: la cuenta seguía en 5 para siempre, y este fallo suelto la volvía a cerrar 15 minutos.
        socia._dcasa_registrar_fallo()
        self.assertEqual(socia.dcasa_intentos_fallidos, 1)
        self.assertFalse(socia.dcasa_bloqueado_hasta)
        self.assertFalse(socia._dcasa_bloqueada())

    def test_quien_insiste_sigue_con_el_candado_cada_vez_mas_largo(self):
        """El descanso no ablanda nada para quien prueba sin parar: 5 → 15 minutos, cada fallo siguiente otros 15, y a
        los 10, 24 horas. Esperar el bloqueo no borra la cuenta: hace falta un día entero sin fallar."""
        socia = self.padrino
        socia._dcasa_guardar_pin(PIN)
        ahora = fields.Datetime.now() - timedelta(days=3)
        for _fallo in range(5):
            socia._dcasa_registrar_fallo(ahora=ahora)
        self.assertEqual(socia.dcasa_bloqueado_hasta, ahora + timedelta(minutes=15))
        ahora += timedelta(minutes=16)   # esperó el bloqueo y vuelve a fallar
        socia._dcasa_registrar_fallo(ahora=ahora)
        self.assertEqual((socia.dcasa_intentos_fallidos, socia.dcasa_bloqueado_hasta),
                         (6, ahora + timedelta(minutes=15)))
        for _fallo in range(4):
            ahora += timedelta(minutes=16)
            socia._dcasa_registrar_fallo(ahora=ahora)
        self.assertEqual((socia.dcasa_intentos_fallidos, socia.dcasa_bloqueado_hasta),
                         (10, ahora + timedelta(hours=24)))
        # Al terminar las 24 horas todavía cuenta (el día de descanso corre desde ahí): otro fallo, otras 24 horas.
        ahora += timedelta(hours=24, minutes=1)
        socia._dcasa_registrar_fallo(ahora=ahora)
        self.assertEqual((socia.dcasa_intentos_fallidos, socia.dcasa_bloqueado_hasta),
                         (11, ahora + timedelta(hours=24)))
        # Entrar bien (o que la tienda la desbloquee) lo borra todo.
        socia._dcasa_desbloquear()
        self.assertEqual((socia.dcasa_intentos_fallidos, socia.dcasa_bloqueado_hasta, socia.dcasa_ultimo_fallo_en),
                         (0, False, False))


# ----------------------------------------------------------------------------------------------------------------
# 1, 2, 4, 6 y 8. En la web, como el navegador
# ----------------------------------------------------------------------------------------------------------------

@tagged('post_install', '-at_install')
class TestAccesoEnLaWeb(HttpCase):

    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.Partner = self.env['res.partner']
        self.authenticate(None, None)

    def post(self, url, **datos):
        pagina = self.url_open('/socios/terminos').text
        datos['csrf_token'] = re.search(r'csrf_token: "([^"]+)"', pagina).group(1)
        return self.url_open(url, data=datos)

    def registrar(self, **extra):
        datos = {'nombre': 'Luis', 'apellido': 'Mora', 'celular': '6500-1001', 'pin': PIN, 'pin2': PIN,
                 'acepta': 'on', **extra}
        return self.post('/socios/registro', **datos)

    @staticmethod
    def aviso(respuesta):
        """El texto del aviso rojo de la página (lo que cambia entre una respuesta y otra)."""
        encontrado = re.search(r'<div[^>]*class="alert alert-danger[^"]*"[^>]*>(.*?)</div>', respuesta.text, re.S)
        return re.sub(r'\s+', ' ', encontrado.group(1)).strip() if encontrado else ''

    def notas(self, ficha):
        ficha.invalidate_recordset()
        return ' | '.join(ficha.message_ids.mapped('body'))

    # --- 1. Con algo que cuidar, hace falta el código de la factura -----------------------------------------------

    def test_la_cuenta_sin_pin_de_un_vendedor_no_se_reclama_solo_con_el_celular(self):
        vendedor = self.Partner.create({'name': 'Víctor Vendedor Soto', 'phone': '6500-1001', 'vat': '8-765-4321'})
        vendedor._dcasa_afiliar_vendedor('externo', None, autor='prueba', acepto_terminos=True)
        self.assertTrue(vendedor.dcasa_vendedor_codigo)
        self.assertEqual(vendedor.dcasa_saldo, 0, 'Sin puntos de socio ni compras: antes se reclamaba sin prueba')
        for codigo in ('', vendedor.dcasa_vendedor_codigo, 'DCA222222'):
            with self.subTest(codigo=codigo):
                respuesta = self.registrar(codigo=codigo)
                self.assertEqual(self.aviso(respuesta), YA_ESTA)
                self.assertNotIn('Ya eres socio', respuesta.text)
                vendedor.invalidate_recordset()
                self.assertFalse(vendedor.dcasa_reclamada, 'Nadie le puso PIN')
        self.assertEqual(self.Partner.search_count([('dcasa_celular', '=', '65001001')]), 1)

    def test_cualquier_asiento_del_libro_pide_el_codigo_aunque_el_saldo_sea_cero(self):
        cliente = self.Partner.create({'name': 'Carla Con Libro', 'phone': '6500-1001'})
        ficha = cliente._dcasa_asegurar_ficha()
        asiento = self.env['dcasa.movimiento']._asentar(ficha, 'ajuste', 300, 'prueba', motivo='Puntos de prueba')
        asiento._reversar('Se deshace la prueba', 'prueba')
        self.assertEqual(ficha.dcasa_saldo, 0)
        self.assertTrue(ficha._dcasa_reclamar_exige_codigo())
        self.assertEqual(self.aviso(self.registrar()), YA_ESTA)
        self.assertFalse(ficha.dcasa_reclamada)
        self.assertIn('Ya eres socio', self.registrar(codigo=ficha.dcasa_socio_codigo).text)
        ficha.invalidate_recordset()
        self.assertTrue(ficha.dcasa_reclamada)

    # --- 2. Reclamar deja rastro ----------------------------------------------------------------------------------

    def test_entrar_por_primera_vez_deja_en_la_ficha_cuando_y_por_donde(self):
        con_historia = self.Partner.create({'name': 'Hilda Con Historia', 'phone': '6500-1001'})
        ficha = con_historia._dcasa_asegurar_ficha()
        self.env['dcasa.movimiento']._asentar(ficha, 'ajuste', 120, 'prueba', motivo='Puntos de prueba')
        self.registrar(codigo=ficha.dcasa_socio_codigo)
        self.assertIn('Entró por primera vez a su cuenta desde la web', self.notas(ficha))
        self.assertIn('Dio el código de socio de su factura', self.notas(ficha))
        self.post('/socios/salir')
        self.registrar(celular='6500-1002')
        nueva = self.Partner.search([('dcasa_celular', '=', '65001002')])
        self.assertIn('Se registró en la web', self.notas(nueva))

    # --- 4. Las respuestas no dicen quién es cliente ---------------------------------------------------------------

    def test_el_registro_contesta_lo_mismo_para_toda_ficha_que_no_se_puede_reclamar_ahi(self):
        con_pin = self.Partner.create({'name': 'Con Pin Uniforme', 'phone': '6500-2001'})
        con_pin._dcasa_asegurar_ficha()
        con_pin._dcasa_guardar_pin(PIN)
        con_compras = self.Partner.create({'name': 'Con Compras Uniforme', 'phone': '6500-2002'})
        ficha = con_compras._dcasa_asegurar_ficha()
        self.env['dcasa.movimiento']._asentar(ficha, 'ajuste', 50, 'prueba', motivo='Puntos de prueba')
        suspendida = self.Partner.create({'name': 'Suspendida Uniforme', 'phone': '6500-2003'})
        suspendida._dcasa_asegurar_ficha()
        suspendida.dcasa_socio_estado = 'suspendido'
        archivada = self.Partner.create({'name': 'Archivada Uniforme', 'phone': '6500-2004'})
        archivada._dcasa_asegurar_ficha()
        archivada.active = False
        duplicada = self.Partner.create({'name': 'Duplicada Uno', 'phone': '6500-2005'})
        self.Partner.with_context(dcasa_sin_duplicados=True).create({'name': 'Duplicada Dos', 'phone': '6500-2005'})
        avisos = set()
        for celular, codigo in (('6500-2001', ''), ('6500-2002', ''), ('6500-2002', 'DCA222222'), ('6500-2003', ''),
                                ('6500-2004', ''), ('6500-2005', '')):
            respuesta = self.registrar(celular=celular, codigo=codigo)
            avisos.add(self.aviso(respuesta))
            for nombre in ('Uniforme', 'Duplicada'):
                self.assertNotIn(nombre, respuesta.text, 'Sin decir de quién es el celular')
        self.assertEqual(avisos, {YA_ESTA}, 'Un solo texto para todas')
        self.assertFalse(duplicada.dcasa_reclamada or ficha.dcasa_reclamada or suspendida.dcasa_reclamada)

    def test_el_login_contesta_lo_mismo_si_no_existe_si_el_pin_esta_mal_o_si_esta_bloqueada(self):
        real = self.Partner.create({'name': 'Real Bloqueada', 'phone': '6500-3001'})
        real._dcasa_asegurar_ficha()
        real._dcasa_guardar_pin(PIN)
        sin_pin = self.Partner.create({'name': 'Real Sin Pin', 'phone': '6500-3002'})
        sin_pin._dcasa_asegurar_ficha()
        avisos = {
            'no existe': self.aviso(self.post('/socios/entrar', celular='6599-9999', pin=PIN)),
            'sin pin': self.aviso(self.post('/socios/entrar', celular='6500-3002', pin=PIN)),
            'pin malo': self.aviso(self.post('/socios/entrar', celular='6500-3001', pin='111222')),
        }
        for _fallo in range(5):
            real._dcasa_registrar_fallo()
        self.assertTrue(real._dcasa_bloqueada())
        avisos['bloqueada, pin bueno'] = self.aviso(self.post('/socios/entrar', celular='6500-3001', pin=PIN))
        avisos['bloqueada, pin malo'] = self.aviso(self.post('/socios/entrar', celular='6500-3001', pin='111222'))
        self.assertEqual(set(avisos.values()), {NO_COINCIDEN}, avisos)
        self.assertIn('esperar un rato', NO_COINCIDEN)
        self.assertIn('¿Olvidaste tu PIN?', NO_COINCIDEN)
        self.assertNotIn(real.dcasa_socio_codigo, self.url_open('/socios/cuenta').text, 'Bloqueada: no entró')

    # --- 6. El PIN temporal y el PIN actual ------------------------------------------------------------------------

    def socio_con_puntos(self, temporal=False):
        socio = self.Partner.create({'name': 'Teo Temporal Vega', 'phone': '6500-4001'})
        socio._dcasa_asegurar_ficha()
        socio.write({'dcasa_terminos_version': 1, 'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        socio._dcasa_guardar_pin(PIN, temporal=temporal)
        self.env['dcasa.movimiento']._asentar(socio, 'ajuste', 5000, 'prueba', motivo='Saldo de prueba')
        return socio

    def test_con_el_pin_temporal_no_se_pide_ni_se_cancela_un_premio(self):
        socio = self.socio_con_puntos(temporal=True)
        premio = self.env.ref('dcasa_socios.premio_desc_10')
        self.post('/socios/entrar', celular='6500-4001', pin=PIN)
        respuesta = self.post('/socios/canjear', premio_id=str(premio.id))
        self.assertIn('/socios/pin', respuesta.url, 'Primero elige un PIN que solo él sepa')
        self.assertIn('era temporal', respuesta.text)
        Canje = self.env['dcasa.canje']
        self.assertFalse(Canje.search([('partner_id', '=', socio.id)]), 'Con el PIN temporal no se canjea')
        self.assertEqual(socio.dcasa_saldo, 5000)
        pendiente = Canje._pedir(socio, premio)
        self.post(f'/socios/canjes/{pendiente.codigo}/cancelar')
        pendiente.invalidate_recordset()
        self.assertEqual(pendiente.estado, 'solicitado', 'Ni se cancela')
        # Con su PIN elegido, sí.
        self.post('/socios/pin', nuevo='739164', nuevo2='739164')
        self.post(f'/socios/canjes/{pendiente.codigo}/cancelar')
        pendiente.invalidate_recordset()
        self.assertEqual(pendiente.estado, 'cancelado')

    def test_el_pin_actual_equivocado_cuenta_y_pone_el_candado(self):
        socio = self.socio_con_puntos()
        self.post('/socios/entrar', celular='6500-4001', pin=PIN)
        for intento in range(1, 6):
            respuesta = self.post('/socios/pin', actual='111222', nuevo='739164', nuevo2='739164')
            self.assertIn('Tu PIN actual no es ese', respuesta.text)
            socio.invalidate_recordset()
            self.assertEqual(socio.dcasa_intentos_fallidos, intento)
        self.assertTrue(socio._dcasa_bloqueada(), 'Cinco fallos: candado, como en el login')
        bloqueado = self.post('/socios/pin', actual=PIN, nuevo='739164', nuevo2='739164')
        self.assertIn('Por seguridad, espera', bloqueado.text)
        self.assertTrue(socio._dcasa_pin_correcto(PIN), 'Con el candado puesto no se cambia, ni con el PIN bueno')

    # --- 8. El callejón: ya es cliente y no tenía «celular del programa» ---------------------------------------------

    def test_quien_le_escribio_a_juan_se_registra_y_queda_en_su_misma_ficha(self):
        de_juan = self.Partner.create({'name': 'WhatsApp 6500-1001', 'phone': '+507 6500-1001',
                                       'dcasa_creado_por': 'juan'})
        self.assertFalse(de_juan.dcasa_celular or de_juan.dcasa_socio_codigo)
        antes = self.Partner.with_context(active_test=False).search_count([])
        respuesta = self.registrar()
        self.assertIn('Ya eres socio', respuesta.text)
        self.assertEqual(self.Partner.with_context(active_test=False).search_count([]), antes, 'Su misma ficha')
        de_juan.invalidate_recordset()
        self.assertEqual(de_juan.dcasa_celular, '65001001', 'Desde hoy entra con ese celular')
        self.assertTrue(de_juan.dcasa_reclamada and de_juan.dcasa_socio_codigo)
        self.assertEqual(de_juan.dcasa_terminos_version, R.VERSION_TERMINOS)
        self.assertIn('no hizo falta el código de la factura', self.notas(de_juan))
        self.post('/socios/salir')
        self.assertIn(de_juan.dcasa_socio_codigo, self.post('/socios/entrar', celular='6500-1001', pin=PIN).text)

    def test_quien_compro_en_la_tienda_se_registra_con_el_codigo_de_su_factura(self):
        cliente = self.Partner.create({'name': 'Marta Mostrador Gil', 'phone': '6500-1001',
                                       'email': 'marta.mostrador@example.com'})
        producto = self.env['product.product'].create(
            {'name': 'Cojín del callejón', 'type': 'consu', 'list_price': 50.0})
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cliente.id,
            'invoice_line_ids': [Command.create({'product_id': producto.id, 'quantity': 1, 'price_unit': 50.0})]})
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create({})._create_payments()
        cliente.invalidate_recordset()
        codigo = cliente.dcasa_socio_codigo
        self.assertTrue(codigo, 'La factura pagada le abrió la ficha y le imprimió su código')
        cliente.sudo().write({'dcasa_celular': False})   # como las fichas de antes: el celular solo en el teléfono
        self.assertEqual(self.aviso(self.registrar()), YA_ESTA,
                         'Sin el código: le dice qué hacer, sin decir de quién es')
        self.assertIn('código de socio que aparece en tu factura', YA_ESTA)
        self.assertIn('Pasa por la tienda', YA_ESTA)
        self.assertIn('Ya eres socio', self.registrar(codigo=codigo.lower()).text)
        cliente.invalidate_recordset()
        self.assertEqual(cliente.dcasa_celular, '65001001')
        self.assertTrue(cliente.dcasa_reclamada)
        self.assertEqual(self.Partner.search_count([('email', '=', 'marta.mostrador@example.com')]), 1)
