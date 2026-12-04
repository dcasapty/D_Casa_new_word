"""Misiones (puntos.json, versión 6; la dueña, 2026-12-02): registrarse, completar los datos y dejar una reseña.

* Las cifras salen SOLO de puntos.json; una misión en null no se paga ni se enseña.
* Cada misión se paga una sola vez por socio (índice único del libro), a un socio con PIN, activo y no suspendido.
* «Registrarse» no se suma con el bono por venir invitado: uno o el otro.
* Los puntos de misiones se ven enseguida pero no se canjean hasta la primera compra que dé puntos.
* «Completar tus datos»: correo VERIFICADO (enlace firmado, de un solo uso, que vence) y cumpleaños. Desde la web solo
  se llena lo vacío; un cambio de correo quita la verificación y no paga dos veces.
* Una falla en las misiones nunca rompe lo que las llamó.
"""
import os
import re
from datetime import timedelta
from unittest.mock import patch

import psycopg2

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

from ..models import reglas as R
from ..models.misiones import CABECERA_CORREO, CLASE_CORREO, PARAM_DESDE
from .common import SociosCommon

PIN = '482915'
MISIONES_ESPERADAS = {'registro': 250, 'perfil': 250, 'resena': 500}


def misiones_de(reglas):
    return reglas['misiones']


@tagged('post_install', '-at_install')
class TestMisionesReglas(TransactionCase):
    """Lo puro: qué misiones están activas y cuánto se puede usar."""

    def test_las_cifras_son_las_de_la_duena_y_viven_en_puntos_json(self):
        reglas = R.cargar_reglas()
        self.assertGreaterEqual(reglas['version'], 6)
        self.assertEqual(R.misiones_activas(reglas), MISIONES_ESPERADAS)
        self.assertEqual(R.campos_del_perfil(reglas), ('correoVerificado', 'cumpleanos'))
        self.assertEqual(reglas['bienvenida']['puntos'], 0, 'La bienvenida sigue en cero: la misión es aparte')

    def test_null_o_pendiente_apaga_la_mision(self):
        reglas = R.cargar_reglas()
        misiones_de(reglas)['registro']['puntos'] = None
        misiones_de(reglas)['resena']['puntos'] = 'PENDIENTE'
        misiones_de(reglas)['perfil']['puntos'] = 0
        self.assertEqual(R.misiones_activas(reglas), {})
        self.assertEqual(R.misiones_activas({}), {}, 'Sin sección no hay misiones')

    def test_un_perfil_sin_campos_o_con_campos_que_nadie_revisa_no_se_paga(self):
        for campos in ([], None, ['correoVerificado', 'telefonoFijo'], 'cumpleanos'):
            reglas = R.cargar_reglas()
            misiones_de(reglas)['perfil']['campos'] = campos
            with self.subTest(campos=campos):
                self.assertNotIn('perfil', R.misiones_activas(reglas))
        reglas = R.cargar_reglas()
        misiones_de(reglas)['perfil']['campos'] = ['cumpleanos']
        self.assertEqual(R.campos_del_perfil(reglas), ('cumpleanos',))

    def test_saldo_canjeable(self):
        self.assertEqual(R.saldo_canjeable(750, 500, ya_compro=False), 250)
        self.assertEqual(R.saldo_canjeable(750, 500, ya_compro=True), 750)
        self.assertEqual(R.saldo_canjeable(300, 500, ya_compro=False), 0, 'Nunca menos de cero')
        self.assertEqual(R.saldo_canjeable(300, 0, ya_compro=False), 300, 'Sin misiones, lo de siempre')


class MisionesCommon(SociosCommon):

    def setUp(self):
        super().setUp()
        self.Mov = self.env['dcasa.movimiento']
        self.Partner = self.env['res.partner']
        self.cinco = self.env.ref('dcasa_socios.premio_desc_5')   # 500 puntos = $5
        self._celular = 63000000

    def nuevo_socio(self, nombre='Rosa Misiones', padrino=None, cumple=False, correo=False, revisar=True):
        """Como el registro de /socios: ficha, padrino (si llegó invitado), términos, PIN y misiones."""
        self._celular += 1
        celular = str(self._celular)
        persona = self.Partner.create({'name': nombre, 'phone': f'{celular[:4]}-{celular[4:]}', 'email': correo})
        ficha = persona._dcasa_asegurar_ficha(creado_por='qr')
        if padrino:
            ficha._dcasa_asignar_padrino(padrino)
        ficha.write({'dcasa_terminos_version': R.VERSION_TERMINOS,
                     'dcasa_terminos_aceptados_en': fields.Datetime.now(), 'dcasa_cumple': cumple})
        ficha._dcasa_guardar_pin(PIN)
        if revisar:
            ficha._dcasa_revisar_misiones('socio')
        return ficha

    def misiones(self, partner, clave=None):
        dominio = [('partner_id', '=', partner.id), ('tipo', '=', 'mision')]
        return self.Mov.search(dominio + ([('mision', '=', clave)] if clave else []))

    def verificar_correo(self, ficha):
        url = ficha._dcasa_correo_enlace('https://dcasapty.com')
        return self.Partner._dcasa_verificar_correo(url.rsplit('/', 1)[1])

    def con_misiones(self, **cambios):
        """Reglas reales con alguna misión cambiada (``registro=None`` la apaga)."""
        reglas = R.cargar_reglas()
        for clave, puntos in cambios.items():
            reglas['misiones'][clave]['puntos'] = puntos
        return patch('odoo.addons.dcasa_socios.models.reglas.cargar_reglas', return_value=reglas)


@tagged('post_install', '-at_install')
class TestMisionRegistro(MisionesCommon):

    def test_registrarse_paga_una_sola_vez(self):
        socio = self.nuevo_socio()
        (asiento,) = self.misiones(socio)
        self.assertEqual((asiento.tipo, asiento.mision, asiento.puntos, asiento.autor),
                         ('mision', 'registro', R.cargar_reglas()['misiones']['registro']['puntos'], 'socio'))
        self.assertEqual(asiento.motivo, 'Misión: registrarte en el programa')
        # Reclamar otra vez, el reloj, otro proceso: nunca dos.
        socio._dcasa_revisar_misiones('socio')
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertEqual(len(self.misiones(socio)), 1)
        self.assertEqual(socio.dcasa_saldo, 250)

    def test_el_libro_no_acepta_dos_veces_la_misma_mision(self):
        socio = self.nuevo_socio()
        with mute_logger('odoo.sql_db'), self.assertRaises(psycopg2.IntegrityError), self.env.cr.savepoint():
            self.Mov._asentar(socio, 'mision', 250, 'test', mision='registro', motivo='otra vez')
        with mute_logger('odoo.sql_db'), self.assertRaises(psycopg2.IntegrityError), self.env.cr.savepoint():
            self.Mov._asentar(socio, 'mision', 250, 'test', motivo='misión sin nombre')
        # Anulada con su asiento contrario, sigue ocupando su lugar: no se vuelve a pagar.
        self.misiones(socio)._reversar('Prueba: se anuló', 'gerente')
        socio._dcasa_revisar_misiones('socio')
        self.assertEqual(len(self.misiones(socio)), 1)
        self.assertEqual(socio.dcasa_saldo, 0)

    def test_quien_llego_invitado_no_la_gana_y_gana_el_bono_de_invitado(self):
        socio = self.nuevo_socio(padrino=self.padrino)
        self.assertEqual(socio.dcasa_referido_por_id, self.padrino)
        self.assertFalse(self.misiones(socio), 'Uno o el otro: con padrino, el bono de invitado')
        self.factura(partner=socio)
        bono = self.movimientos(socio, 'referido')
        self.assertEqual(bono.puntos, R.cargar_reglas()['referido']['puntosAlAhijado'])
        self.assertFalse(self.misiones(socio))
        self.assertEqual([m['estado'] for m in socio._dcasa_misiones() if m['clave'] == 'registro'],
                         ['invitado_hecha'])

    def test_padrino_anotado_despues_cobra_pero_el_invitado_no_suma_los_dos(self):
        socio = self.nuevo_socio()
        self.assertTrue(self.misiones(socio, 'registro'))
        self.assertTrue(socio._dcasa_asignar_padrino(self.padrino), 'Todavía no compraba: el padrino se anota')
        compra = self.factura(partner=socio).dcasa_compra_ids if 'dcasa_compra_ids' in self.env['account.move'] \
            else None
        compra = compra or self.env['dcasa.compra'].search([('partner_id', '=', socio.id)])
        self.assertEqual(self.movimientos(self.padrino, 'referido').puntos,
                         R.cargar_reglas()['referido']['puntosAlPadrino'], 'El padrino cobra lo suyo')
        self.assertFalse(self.movimientos(socio, 'referido'), 'El invitado ya ganó la misión: no recibe el bono')
        self.assertIn('no se suman', compra.notas)

    def test_no_es_retroactiva(self):
        """Quien entró al programa antes de que existieran las misiones no cobra «registrarse»."""
        self.env['ir.config_parameter'].sudo().set_param(
            PARAM_DESDE, fields.Datetime.to_string(fields.Datetime.now() + timedelta(days=1)))
        socio = self.nuevo_socio()
        self.assertFalse(self.misiones(socio))
        self.assertNotIn('registro', [m['clave'] for m in socio._dcasa_misiones()], 'Ni se le enseña')

    def test_sin_pin_no_hay_misiones_y_al_entrar_se_pagan(self):
        cliente = self.Partner.create({'name': 'Luis Sin PIN', 'phone': '6300-9001'})
        ficha = cliente._dcasa_asegurar_ficha()
        ficha.write({'dcasa_terminos_aceptados_en': fields.Datetime.now(), 'dcasa_cumple': '03-15'})
        ficha._dcasa_revisar_misiones('sistema')
        self.assertFalse(self.misiones(ficha), 'Sin PIN no entró al programa')
        ficha._dcasa_guardar_pin(PIN)
        ficha._dcasa_revisar_misiones('socio')
        self.assertEqual(self.misiones(ficha).mapped('mision'), ['registro'])

    def test_suspendido_no_gana_nada_y_al_reactivarlo_el_reloj_paga(self):
        socio = self.nuevo_socio(revisar=False, cumple='05-20', correo='suspendida.mision@example.com')
        socio.write({'dcasa_socio_estado': 'suspendido'})
        socio._dcasa_revisar_misiones('socio')
        self.verificar_correo(socio)
        self.assertFalse(self.misiones(socio))
        socio.write({'dcasa_socio_estado': 'activo'})
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertEqual(sorted(self.misiones(socio).mapped('mision')), ['perfil', 'registro'])

    def test_null_apaga_y_esconde_la_mision(self):
        with self.con_misiones(registro=None):
            socio = self.nuevo_socio()
            self.assertFalse(self.misiones(socio))
            self.assertEqual([m['clave'] for m in socio._dcasa_misiones()], ['perfil', 'resena'])
        with self.con_misiones(registro=None, perfil=None, resena=None):
            self.assertEqual(socio._dcasa_misiones(), [])

    def test_una_falla_en_las_misiones_no_rompe_nada_y_el_reloj_paga_despues(self):
        socio = self.nuevo_socio(revisar=False)
        with patch.object(type(self.Partner), '_dcasa_pagar_misiones', side_effect=RuntimeError('fallo de misiones')), \
                self.assertLogs('odoo.addons.dcasa_socios.models.misiones', 'ERROR'):
            self.assertFalse(socio._dcasa_revisar_misiones('socio'))
        self.assertFalse(self.misiones(socio))
        with patch.object(R, 'cargar_reglas', side_effect=ValueError('puntos.json roto')), \
                self.assertLogs('odoo.addons.dcasa_socios.models.misiones', 'ERROR'):
            self.assertFalse(socio._dcasa_revisar_misiones('socio'))
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertEqual(self.misiones(socio).mapped('mision'), ['registro'])

    def test_el_reloj_del_programa_corre_las_misiones(self):
        socio = self.nuevo_socio(revisar=False)
        self.env['dcasa.canje']._cron_programa()
        self.assertEqual(self.misiones(socio).mapped('mision'), ['registro'])


@tagged('post_install', '-at_install')
class TestMisionesCandado(MisionesCommon):
    """Los puntos de misiones se ven enseguida pero no se canjean hasta la primera compra que dé puntos."""

    def test_no_se_canjean_antes_de_la_primera_compra(self):
        socio = self.nuevo_socio(cumple='07-04', correo='candado.mision@example.com')
        self.verificar_correo(socio)
        self.assertEqual(socio.dcasa_saldo, 500, 'Registrarse + completar datos: se ven en el saldo')
        self.assertEqual(socio._dcasa_saldo_canjeable(), 0)
        self.assertEqual(socio.dcasa_saldo_canjeable, 0)
        with self.assertRaisesRegex(UserError, 'después de tu primera compra'):
            self.env['dcasa.canje']._pedir(socio, self.cinco)
        self.assertEqual(socio.dcasa_saldo, 500, 'No se movió nada')

    def test_una_compra_bajo_el_minimo_no_abre_el_candado(self):
        socio = self.nuevo_socio(cumple='07-04', correo='minimo.mision@example.com')
        self.verificar_correo(socio)
        self.factura(partner=socio, precio=10.0)   # $10.70: no llega a los $20 de compraMinimaCentavos
        self.assertFalse(socio._dcasa_compras_con_puntos())
        with self.assertRaisesRegex(UserError, 'después de tu primera compra'):
            self.env['dcasa.canje']._pedir(socio, self.cinco)

    def test_despues_de_una_compra_con_puntos_si_se_canjean(self):
        socio = self.nuevo_socio(cumple='07-04', correo='abierto.mision@example.com')
        self.verificar_correo(socio)
        self.factura(partner=socio)   # $107: 107 puntos
        self.assertEqual(socio._dcasa_saldo_canjeable(), socio.dcasa_saldo)
        canje = self.env['dcasa.canje']._pedir(socio, self.cinco)
        self.assertEqual(canje.estado, 'solicitado')
        self.assertEqual(socio.dcasa_saldo, 107)

    def test_solo_se_frenan_los_puntos_de_misiones(self):
        socio = self.nuevo_socio()
        self.Mov._asentar(socio, 'ajuste', 600, 'gerente', motivo='Saldo migrado de la app anterior')
        self.assertEqual((socio.dcasa_saldo, socio._dcasa_saldo_canjeable()), (850, 600))
        self.env['dcasa.canje']._pedir(socio, self.cinco)
        self.assertEqual((socio.dcasa_saldo, socio._dcasa_saldo_canjeable()), (350, 100))
        with self.assertRaisesRegex(UserError, 'después de tu primera compra'):
            self.env['dcasa.canje']._pedir(socio, self.cinco.copy({'name': 'Cojín', 'tipo': 'producto', 'puntos': 300}))

    def test_quien_no_tiene_misiones_sigue_como_siempre(self):
        socio = self.nuevo_socio(padrino=self.padrino)
        self.Mov._asentar(socio, 'ajuste', 500, 'gerente', motivo='Saldo de prueba')
        self.assertEqual(socio._dcasa_saldo_canjeable(), 500)
        self.env['dcasa.canje']._pedir(socio, self.cinco)
        self.assertEqual(socio.dcasa_saldo, 0)

    def test_el_carrito_web_tampoco_los_deja_usar(self):
        website = self.env.ref('website.default_website')
        self.producto.product_tmpl_id.write({'is_published': True, 'website_id': False})
        usuario = new_test_user(self.env, login='mision_web', password='mision-web-2026', groups='base.group_portal',
                                name='Rosa Web')
        socia = usuario.partner_id
        socia.write({'phone': '6300-7001', 'email': 'rosa.web@example.com', 'dcasa_cumple': '09-09',
                     'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        socia._dcasa_asegurar_ficha()
        socia._dcasa_guardar_pin(PIN)
        socia._dcasa_revisar_misiones('socio')
        self.verificar_correo(socia)
        self.assertEqual(socia.dcasa_saldo, 500)
        orden = self.env['sale.order'].sudo().create({
            'partner_id': socia.id, 'website_id': website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 2})]})
        valores = orden._dcasa_valores_puntos_web()
        self.assertEqual((valores['dcasa_saldo'], valores['dcasa_canjeable']), (500, 0))
        with self.assertRaisesRegex(UserError, 'después de tu primera compra'):
            orden._dcasa_usar_puntos_web(premio=self.cinco)
        self.assertFalse(orden._dcasa_lineas_premio())
        # Con una compra que dio puntos, el mismo carrito sí.
        self.factura(partner=socia)
        canje = orden._dcasa_usar_puntos_web(premio=self.cinco)
        self.assertEqual(canje.origen, 'web')
        self.assertTrue(orden._dcasa_lineas_premio())

    def test_modo_todo_usa_lo_que_se_puede_usar(self):
        website = self.env.ref('website.default_website')
        self.env['ir.config_parameter'].sudo().set_param('dcasa_socios.puntos_en_carrito', 'todo')
        usuario = new_test_user(self.env, login='mision_todo', password='mision-todo-2026', groups='base.group_portal',
                                name='Rosa Todo')
        socia = usuario.partner_id
        socia.write({'phone': '6300-7002', 'email': 'rosa.todo@example.com',
                     'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        socia._dcasa_asegurar_ficha()
        socia._dcasa_guardar_pin(PIN)
        socia._dcasa_revisar_misiones('socio')
        self.Mov._asentar(socia, 'ajuste', 600, 'gerente', motivo='Saldo de prueba')
        orden = self.env['sale.order'].sudo().create({
            'partner_id': socia.id, 'website_id': website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 2})]})
        self.assertEqual(orden._dcasa_valores_puntos_web()['dcasa_puntos_libres_max'], 600,
                         'Solo los 600 del ajuste: los 250 de la misión esperan a la primera compra')
        with self.assertRaisesRegex(UserError, 'después de tu primera compra'):
            orden._dcasa_usar_puntos_web(puntos=800)


@tagged('post_install', '-at_install')
class TestMisionPerfil(MisionesCommon):

    def test_paga_solo_con_correo_verificado_y_cumpleanos(self):
        socio = self.nuevo_socio(correo='perfil.mision@example.com')
        self.assertEqual(socio._dcasa_perfil_faltan(), ['verificar', 'cumple'])
        self.assertFalse(self.misiones(socio, 'perfil'), 'Un correo sin verificar no cuenta')
        self.assertEqual(self.verificar_correo(socio), socio)
        self.assertTrue(socio._dcasa_correo_esta_verificado())
        self.assertFalse(self.misiones(socio, 'perfil'), 'Falta el cumpleaños')
        socio._dcasa_completar_datos(cumple='11-30')
        socio._dcasa_revisar_misiones('socio')
        (asiento,) = self.misiones(socio, 'perfil')
        self.assertEqual(asiento.puntos, R.cargar_reglas()['misiones']['perfil']['puntos'])
        self.assertEqual(socio._dcasa_perfil_faltan(), [])

    def test_con_cumpleanos_y_sin_correo_tampoco(self):
        socio = self.nuevo_socio(cumple='01-02')
        self.assertEqual(socio._dcasa_perfil_faltan(), ['correo'])
        self.assertFalse(self.misiones(socio, 'perfil'))

    def test_cambiar_el_correo_quita_la_verificacion_y_no_paga_dos_veces(self):
        socio = self.nuevo_socio(cumple='06-06', correo='antes.mision@example.com')
        self.verificar_correo(socio)
        self.assertTrue(self.misiones(socio, 'perfil'))
        socio.write({'email': 'Antes.Mision@example.com'})
        self.assertTrue(socio._dcasa_correo_esta_verificado(), 'El mismo correo en mayúsculas sigue siendo el mismo')
        socio.write({'email': 'despues.mision@example.com'})
        self.assertFalse(socio._dcasa_correo_esta_verificado())
        self.assertFalse(socio.dcasa_correo_verificado_en)
        self.assertEqual(socio._dcasa_perfil_faltan(), ['verificar'])
        self.verificar_correo(socio)
        self.assertTrue(socio._dcasa_correo_esta_verificado())
        self.assertEqual(len(self.misiones(socio, 'perfil')), 1, 'Nunca dos veces')

    def test_el_enlace_sirve_una_sola_vez(self):
        socio = self.nuevo_socio(correo='una.vez@example.com')
        token = socio._dcasa_correo_enlace('https://dcasapty.com').rsplit('/', 1)[1]
        self.assertEqual(self.Partner._dcasa_verificar_correo(token), socio)
        socio.write({'dcasa_correo_verificado': False, 'dcasa_correo_verificado_en': False})  # como el superusuario
        self.assertFalse(self.Partner._dcasa_verificar_correo(token), 'Ya se usó')
        self.assertFalse(socio.dcasa_correo_verificado_en)

    def test_si_el_revisor_del_correo_lo_abrio_primero_la_persona_ve_listo(self):
        socio = self.nuevo_socio(correo='revisor.enlace@example.com', cumple='03-03')
        token = socio._dcasa_correo_enlace('https://dcasapty.com').rsplit('/', 1)[1]
        self.assertEqual(self.Partner._dcasa_verificar_correo(token), socio)   # el revisor de Outlook
        pagadas = len(self.misiones(socio))
        self.assertEqual(self.Partner._dcasa_verificar_correo(token), socio, 'La persona ve «listo»')
        self.assertEqual(len(self.misiones(socio)), pagadas, 'Nada se paga dos veces')
        inventado = f'{socio.id}-{token.split("-")[1]}-otracosa'
        self.assertFalse(self.Partner._dcasa_verificar_correo(inventado), 'Solo ESE enlace, no cualquiera')

    def test_el_reloj_no_se_atasca_con_quien_nunca_completara_el_perfil(self):
        socio = self.nuevo_socio(correo='atascado.perfil@example.com')
        self.verificar_correo(socio)
        candidatos = self.Partner._dcasa_candidatos_misiones(
            fields.Datetime.now() - timedelta(days=1), R.misiones_activas(R.cargar_reglas()))
        self.assertNotIn(socio, candidatos, 'Sin cumpleaños nunca califica: no ocupa lugar en el lote')

    def test_el_enlace_vence(self):
        socio = self.nuevo_socio(correo='vence.mision@example.com')
        token = socio._dcasa_correo_enlace('https://dcasapty.com').rsplit('/', 1)[1]
        tarde = fields.Datetime.now() + timedelta(hours=R.HORAS_ENLACE_CORREO, minutes=1)
        self.assertFalse(self.Partner._dcasa_verificar_correo(token, ahora=tarde))
        self.assertFalse(socio._dcasa_correo_esta_verificado())
        self.assertEqual(self.Partner._dcasa_verificar_correo(token), socio, 'A tiempo, sí')

    def test_un_enlace_nuevo_mata_al_viejo_y_otro_correo_tambien(self):
        socio = self.nuevo_socio(correo='viejo.enlace@example.com')
        viejo = socio._dcasa_correo_enlace('https://dcasapty.com').rsplit('/', 1)[1]
        nuevo = socio._dcasa_correo_enlace('https://dcasapty.com').rsplit('/', 1)[1]
        self.assertFalse(self.Partner._dcasa_verificar_correo(viejo))
        socio.write({'email': 'otro.enlace@example.com'})
        self.assertFalse(self.Partner._dcasa_verificar_correo(nuevo), 'Era para otro correo')

    def test_un_enlace_mal_copiado_o_de_otra_persona_no_sirve(self):
        socio = self.nuevo_socio(correo='bien.enlace@example.com')
        otro = self.nuevo_socio(nombre='Otro Socio', correo='otro.socio@example.com')
        token = socio._dcasa_correo_enlace('https://dcasapty.com').rsplit('/', 1)[1]
        otro._dcasa_correo_enlace('https://dcasapty.com')
        _id, vence, firma = token.split('-', 2)
        otra_firma = firma[:-1] + ('1' if firma.endswith('0') else '0')   # una letra cambiada, siempre distinta
        for malo in ('', 'abc', f'{otro.id}-{vence}-{firma}', f'{socio.id}-{int(vence) + 999}-{firma}',
                     f'{socio.id}-{vence}-{otra_firma}', f'{socio.id}-{vence}', None, 12345):
            with self.subTest(token=malo):
                self.assertFalse(self.Partner._dcasa_verificar_correo(malo))
        self.assertFalse(socio._dcasa_correo_esta_verificado())
        self.assertFalse(otro._dcasa_correo_esta_verificado())

    def test_el_correo_de_verificacion_sale_marcado_y_no_se_repite_enseguida(self):
        socio = self.nuevo_socio(correo='correo.sale@example.com')
        socio._dcasa_enviar_verificacion_correo('https://dcasapty.com')
        correo = self.env['mail.mail'].search([('model', '=', 'res.partner'), ('res_id', '=', socio.id)])
        self.assertEqual(len(correo), 1)
        self.assertIn(CABECERA_CORREO, correo.headers)
        self.assertIn(CLASE_CORREO, correo.headers)
        self.assertIn('correo.sale@example.com', correo.email_to)
        self.assertTrue(correo.auto_delete, 'El enlace es un secreto: no se queda en la cola')
        enlace = re.search(r'https://dcasapty\.com/mi-cuenta/correo/[\w-]+', correo.body_html).group(0)
        with self.assertRaisesRegex(UserError, 'hace un momento'):
            socio._dcasa_enviar_verificacion_correo('https://dcasapty.com')
        self.assertEqual(self.Partner._dcasa_verificar_correo(enlace.rsplit('/', 1)[1]), socio)
        with self.assertRaisesRegex(UserError, 'ya está verificado'):
            socio._dcasa_enviar_verificacion_correo('https://dcasapty.com', ahora=fields.Datetime.now() +
                                                    timedelta(hours=1))

    def test_desde_la_web_solo_se_llena_lo_vacio(self):
        socio = self.nuevo_socio(cumple='02-14', correo='ya.tenia@example.com')
        socio.write({'dcasa_correo_verificado': 'ya.tenia@example.com',
                     'dcasa_correo_verificado_en': fields.Datetime.now()})
        self.assertEqual(socio._dcasa_completar_datos(correo='otro@example.com', cumple='12-24'), {})
        self.assertEqual((socio.email, socio.dcasa_cumple), ('ya.tenia@example.com', '02-14'),
                         'Un correo verificado y un cumpleaños ya puesto no se mueven (cobraría el regalo dos veces)')
        # Un correo que todavía NO está verificado sí se corrige (auditoría 2026-12-03: uno mal escrito no tenía
        # arreglo sin escribir por WhatsApp); el cumpleaños ya puesto, tampoco así.
        sin_verificar = self.nuevo_socio(nombre='Sin Verificar', cumple='02-14', correo='mal.escrito@example.com')
        self.assertEqual(sin_verificar._dcasa_completar_datos(correo='bien.escrito@example.com', cumple='12-24'),
                         {'email': 'bien.escrito@example.com'})
        self.assertEqual((sin_verificar.email, sin_verificar.dcasa_cumple), ('bien.escrito@example.com', '02-14'))
        self.assertEqual(sin_verificar._dcasa_completar_datos(correo='Bien.Escrito@Example.com'), {},
                         'El mismo correo no gasta un intento ni cambia nada')
        vacio = self.nuevo_socio(nombre='Vacío Datos')
        guardado = vacio._dcasa_completar_datos(correo=' Vacio.Datos@Gmail.com ', cumple='12-24')
        self.assertEqual(guardado, {'email': 'vacio.datos@gmail.com', 'dcasa_cumple': '12-24'})
        with self.assertRaisesRegex(UserError, 'no existe'):
            self.nuevo_socio(nombre='Fecha Mala')._dcasa_completar_datos(cumple='02-30')
        with self.assertRaisesRegex(UserError, 'Quisiste decir'):
            self.nuevo_socio(nombre='Correo Mal')._dcasa_completar_datos(correo='luis@gmial.com')

    def test_nadie_escribe_a_mano_que_el_correo_esta_verificado(self):
        socio = self.nuevo_socio(cumple='08-08', correo='a.mano@example.com')
        vendedora = new_test_user(self.env, login='mision_vendedora', name='Vendedora Misiones',
                                  groups='base.group_user,sales_team.group_sale_salesman')
        for campo, valor in (('dcasa_correo_verificado', 'a.mano@example.com'),
                             ('dcasa_correo_verificado_en', fields.Datetime.now())):
            with self.subTest(campo=campo), self.assertRaises(AccessError):
                socio.with_user(vendedora).write({campo: valor})
        self.assertFalse(socio._dcasa_correo_esta_verificado())
        self.assertFalse(self.misiones(socio, 'perfil'))


@tagged('post_install', '-at_install')
class TestMisionesRpc(MisionesCommon):
    """Todo es privado: ni un portal ni una persona del equipo lo llama por /web/dataset/call_kw."""

    def test_los_metodos_de_misiones_no_se_llaman_por_rpc(self):
        socio = self.nuevo_socio(correo='rpc.mision@example.com')
        gerente = new_test_user(self.env, login='mision_rpc_gerente', name='Gerente Misiones',
                                groups='base.group_user,sales_team.group_sale_manager')
        portal = new_test_user(self.env, login='mision_rpc_portal', name='Portal Misiones', groups='base.group_portal')
        llamadas = (
            ('_dcasa_revisar_misiones', ['socio']), ('_dcasa_pagar_misiones', [{}, {}, 'x']),
            ('_dcasa_completar_datos', ['x@example.com', '01-01']), ('_dcasa_saldo_canjeable', []),
            ('_dcasa_enviar_verificacion_correo', ['https://x']), ('_dcasa_correo_enlace', ['https://x']),
            ('_dcasa_verificar_correo', ['1-2-3']), ('_dcasa_misiones', []), ('_dcasa_cron_misiones', []),
        )
        for usuario in (gerente, portal):
            for metodo, argumentos in llamadas:
                with self.subTest(usuario=usuario.login, metodo=metodo), self.assertRaises(AccessError):
                    call_kw(self.env(user=usuario)['res.partner'], metodo, [socio.ids, *argumentos], {})
        self.assertEqual(len(self.misiones(socio)), 1)


@tagged('post_install', '-at_install')
class TestMisionRegistroWeb(HttpCase):
    """El registro de /socios de punta a punta: paga una vez y una falla en las misiones no lo rompe."""

    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.Partner = self.env['res.partner']
        self.authenticate(None, None)

    def registrar(self, celular='6300-8001', **extra):
        pagina = self.url_open('/socios/terminos').text
        datos = {'nombre': 'Marta', 'apellido': 'Registro', 'celular': celular, 'pin': PIN, 'pin2': PIN,
                 'acepta': 'on', 'csrf_token': re.search(r'csrf_token: "([^"]+)"', pagina).group(1), **extra}
        return self.url_open('/socios/registro', data=datos)

    def socio(self, celular='63008001'):
        return self.Partner.search([('dcasa_celular', '=', celular)])

    def asientos(self, socio):
        return self.env['dcasa.movimiento'].search([('partner_id', '=', socio.id), ('tipo', '=', 'mision')])

    def test_registrarse_dos_veces_paga_una(self):
        self.assertIn('Ya eres socio', self.registrar().text)
        socio = self.socio()
        self.assertEqual(self.asientos(socio).mapped('mision'), ['registro'])
        self.url_open('/socios/salir', data={'csrf_token': re.search(
            r'csrf_token: "([^"]+)"', self.url_open('/socios/terminos').text).group(1)})
        self.assertIn('Ese celular ya está en D', self.registrar().text)
        self.assertEqual(len(self.asientos(socio)), 1)

    def test_una_falla_en_las_misiones_no_rompe_el_registro(self):
        with patch.object(type(self.Partner), '_dcasa_pagar_misiones', side_effect=RuntimeError('fallo')), \
                mute_logger('odoo.addons.dcasa_socios.models.misiones'):
            self.assertIn('Ya eres socio', self.registrar(celular='6300-8002').text)
        socio = self.socio('63008002')
        self.assertTrue(socio.dcasa_reclamada, 'La cuenta quedó creada')
        self.assertFalse(self.asientos(socio))
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertEqual(self.asientos(socio).mapped('mision'), ['registro'], 'El reloj la paga después')

    def test_las_reglas_explican_las_misiones_con_las_cifras_de_puntos_json(self):
        terminos = ' '.join(self.url_open('/socios/terminos').text.split())
        self.assertIn('<h2>Misiones</h2>', terminos)
        for clave, puntos in R.misiones_activas(R.cargar_reglas()).items():
            with self.subTest(mision=clave):
                self.assertIn(f'{R.como_puntos(puntos)} puntos', terminos)
        self.assertIn('los dos no se suman', terminos)
        self.assertIn('Las opiniones en Google no dan puntos', terminos)
        self.assertIn('los puedes usar después de tu primera compra que sume puntos', terminos)
        reglas = R.cargar_reglas()
        for clave in reglas['misiones']:
            if not clave.startswith('$'):
                reglas['misiones'][clave]['puntos'] = None
        with patch('odoo.addons.dcasa_socios.models.reglas.cargar_reglas', return_value=reglas):
            self.assertNotIn('<h2>Misiones</h2>', self.url_open('/socios/terminos').text, 'En null no se explican')

