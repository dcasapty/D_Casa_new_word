"""Los roles de la Zona de Ataque y quién puede qué: vendedora, persona, agente, Gerencia y administración."""
from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import AHORA, ZaCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPermisos(ZaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.interno = new_test_user(cls.env, login='za_interno', name='Interno', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='za_portal', name='Portal', groups='base.group_portal')
        cls.sistema = new_test_user(cls.env, login='za_sistema', name='Solo Sistema',
                                    groups='base.group_user,base.group_system')

    def test_la_persona_es_vendedora_y_no_lleva_caja(self):
        self.assertTrue(self.persona.has_group('dcasa_base.group_vendedora'))
        self.assertTrue(self.persona.has_group('sales_team.group_sale_salesman'))
        self.assertFalse(self.persona.has_group('dcasa_base.group_caja'), 'solo Caja confirma pagos')
        self.assertFalse(self.persona.has_group('dcasa_base.group_gerencia'))
        self.assertFalse(self.persona.has_group('sales_team.group_sale_manager'))
        self.assertFalse(self.persona.has_group('account.group_account_user'))

    def test_el_agente_no_es_de_ventas_ni_de_caja_ni_de_gerencia(self):
        self.assertTrue(self.agente.has_group('base.group_user'))
        for grupo in ('sales_team.group_sale_salesman', 'dcasa_base.group_caja', 'sales_team.group_sale_manager',
                      'dcasa_zona_ataque.group_za_persona'):
            self.assertFalse(self.agente.has_group(grupo), grupo)

    def test_el_mismo_usuario_puede_tener_los_dos_roles(self):
        doble = new_test_user(self.env, login='za_doble', name='Persona con Claude',
                              groups='base.group_user,dcasa_zona_ataque.group_za_persona,dcasa_zona_ataque.group_za_agente')
        self.assertTrue(doble.has_group('dcasa_zona_ataque.group_za_persona')
                        and doble.has_group('dcasa_zona_ataque.group_za_agente'))

    def test_la_api_es_solo_de_la_zona_y_de_gerencia(self):
        _p, _c, _l, caso = self.cliente_de_la_zona()
        for usuario in (self.vendedora, self.caja, self.interno, self.portal):
            for metodo, args in (('za_cola', ()), ('za_tarjeta', (caso.id,)), ('za_mensajes', (caso.id,)),
                                 ('za_enviar', (caso.id, 'hola')), ('za_tomar', (caso.id,)),
                                 ('za_devolver_al_asistente', (caso.id,)), ('za_descartar', (caso.id, 'otro')),
                                 ('za_estado', ()), ('za_pausar', ()), ('za_reanudar', ()), ('za_latido', ()),
                                 ('za_esfuerzo', ())):
                with self.assertRaises(AccessError, msg=f'{usuario.name}: {metodo}'):
                    getattr(self.Caso.with_user(usuario), metodo)(*args)

    def test_los_modelos_de_la_zona_son_de_solo_lectura_por_rpc(self):
        _p, _c, _l, caso = self.cliente_de_la_zona()
        for usuario in (self.persona, self.agente, self.gerente, self.sistema):
            self.assertTrue(self.Caso.with_user(usuario).search([('id', '=', caso.id)]), usuario.name)
            with self.assertRaises(AccessError, msg=usuario.name):
                caso.with_user(usuario).write({'proximo_paso': 'x'})
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).create({'partner_id': caso.partner_id.id, 'motivo_ingreso': 'propio'})
            with self.assertRaises(AccessError, msg=usuario.name):
                caso.with_user(usuario).unlink()

    def test_vendedora_caja_y_demas_no_leen_nada_de_la_zona(self):
        for usuario in (self.vendedora, self.caja, self.interno, self.portal):
            for modelo in ('dcasa.za.caso', 'dcasa.za.evento', 'dcasa.za.ruta', 'dcasa.za.sesion', 'dcasa.za.ajustes'):
                with self.assertRaises(AccessError, msg=f'{usuario.name}: {modelo}'):
                    self.env[modelo].with_user(usuario).search([])

    def test_el_libro_lo_ve_gerencia_y_la_administracion_pero_no_la_persona(self):
        _p, _c, _l, caso = self.cliente_de_la_zona()
        self.assertTrue(self.Evento.with_user(self.gerente).search([('caso_id', '=', caso.id)]))
        self.assertTrue(self.Evento.with_user(self.sistema).search([('caso_id', '=', caso.id)]))
        self.assertTrue(self.Ruta.with_user(self.gerente).search([('caso_id', '=', caso.id)]))
        for usuario in (self.persona, self.agente):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Evento.with_user(usuario).search([])

    def test_cada_persona_ve_su_esfuerzo_y_gerencia_el_de_todas(self):
        self.env['dcasa.za.sesion']._latido(self.persona)
        self.env['dcasa.za.sesion']._latido(self.persona2)
        self.assertEqual(self.env['dcasa.za.sesion'].with_user(self.persona).search([]).usuario_id, self.persona)
        self.assertEqual(self.env['dcasa.za.sesion'].with_user(self.gerente).search([]).usuario_id,
                         self.persona | self.persona2)

    def test_los_ajustes_los_cambia_solo_gerencia_y_el_boton_rojo_solo_con_sus_botones(self):
        with self.assertRaises(AccessError):
            self.za.with_user(self.persona).write({'descuento_max_pct': 10.0})
        self.za.with_user(self.gerente).write({'descuento_max_pct': 10.0})
        self.assertEqual(self.za.descuento_maximo(), 10.0)
        with self.assertRaises(AccessError):
            self.za.with_user(self.gerente).write({'pausada': True})
        with self.assertRaises(UserError):
            self.env['dcasa.za.ajustes'].with_user(self.gerente).create({})
        with self.assertRaises(UserError):
            self.za.with_user(self.gerente).unlink()

    def test_todo_vacio_de_fabrica_salvo_el_candado_de_turno(self):
        za = self.env['dcasa.za.ajustes'].obtener()
        self.assertEqual((za.pausada, za.descuento_max_pct, za.primeros_por_dia, za.minutos_entre_primeros,
                          za.primeros_solo_horario, za.rafaga_por_hora, za.minutos_vuelta_juan, za.horas_seguimiento_1,
                          za.horas_seguimiento_2, za.dias_sin_escribir_vendedora, za.dias_atras_maximo,
                          za.senales_extra),
                         (False, 0.0, 0, 0, False, 0, 0, 0.0, 0.0, 0, 0, False))
        self.assertEqual((za.minutos_turno, za.peso_valor, za.peso_interes), (15, 1.0, 1.0))
        self.assertIsNone(za.descuento_maximo())

    def test_los_ajustes_se_validan(self):
        for valores in ({'descuento_max_pct': -1.0}, {'descuento_max_pct': 101.0}, {'primeros_por_dia': -1},
                        {'minutos_turno': 0}, {'peso_valor': 0.0, 'peso_interes': 0.0}, {'horas_seguimiento_1': -2.0},
                        {'minutos_entre_primeros': 500}):
            with self.assertRaises((ValidationError, IntegrityError), msg=str(valores)), mute_logger('odoo.sql_db'), \
                    self.cr.savepoint():
                self.za.write(valores)

    def test_el_motivo_de_la_zona_existe_en_el_libro_de_primeros_mensajes(self):
        self.assertIn('zona', dict(self.env['dcasa.primer.contacto']._fields['motivo'].selection))
