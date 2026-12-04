"""Auditoría del 2026-12-03, lo de Brian: dice lo que el socio PUEDE USAR cuando no es su saldo, y el aviso del programa
de Socios para Gerencia sale por Telegram a sus chats vinculados."""
from unittest.mock import patch

from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestBrianLoQuePuedeUsar(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedor = new_test_user(cls.env, login='brian_pu_vendedor', name='Vendedora Puede Usar',
                                     groups='base.group_user,sales_team.group_sale_salesman')
        cls.gerente = new_test_user(cls.env, login='brian_pu_gerente', name='Gerente Puede Usar',
                                    groups='base.group_user,sales_team.group_sale_manager')
        cls.cliente = cls.env['res.partner'].create({'name': 'Brianzeta Puede Usar', 'phone': '6123-4577',
                                                     'email': 'brianzeta.puede@example.com'})

    def ejecutar(self, usuario, nombre, argumentos=None):
        return self.env['brian.herramientas'].with_user(usuario).ejecutar(nombre, argumentos or {})

    def ok(self, respuesta):
        self.assertTrue(respuesta.get('ok'), respuesta)
        return respuesta['datos']

    def test_saldo_y_ficha_dicen_lo_que_puede_usar_solo_cuando_no_es_el_saldo(self):
        ficha = self.cliente._dcasa_asegurar_ficha()
        Mov = self.env['dcasa.movimiento']
        Mov._asentar(ficha, 'ajuste', 300, 'prueba', motivo='Saldo de prueba')
        datos = self.ok(self.ejecutar(self.vendedor, 'saldo_puntos', {'cliente': ficha.dcasa_socio_codigo}))
        self.assertEqual(datos['puntos'], 300)
        self.assertNotIn('puede_usar', datos)
        Mov._asentar(ficha, 'mision', 250, 'socio', mision='registro', motivo='Misión de prueba')
        datos = self.ok(self.ejecutar(self.vendedor, 'saldo_puntos', {'cliente': ficha.dcasa_socio_codigo}))
        self.assertEqual((datos['puntos'], datos['puede_usar']), (550, 300))
        self.assertIn('primera compra', datos['nota_puntos'])
        socio = self.ok(self.ejecutar(self.vendedor, 'ver_cliente', {'cliente': ficha.dcasa_socio_codigo}))['socio']
        self.assertEqual((socio['puntos'], socio['puede_usar']), (550, 300))

    def test_quien_debe_puntos_no_puede_usar_ninguno(self):
        ficha = self.cliente._dcasa_asegurar_ficha()
        self.env['dcasa.movimiento']._asentar(ficha, 'ajuste', -200, 'prueba', motivo='Bono deshecho de prueba')
        datos = self.ok(self.ejecutar(self.vendedor, 'saldo_puntos', {'cliente': ficha.dcasa_socio_codigo}))
        self.assertEqual((datos['puntos'], datos['puede_usar']), (-200, 0))
        self.assertIn('Debe puntos', datos['nota_puntos'])

    def test_el_aviso_del_programa_sale_por_telegram_a_gerencia(self):
        Enlace = self.env['brian.telegram.enlace'].sudo()
        gerente = self.gerente
        Enlace.create({'user_id': gerente.id, 'chat_id': '777001', 'activo': True})
        enviados = []
        with patch.object(type(Enlace), '_token', return_value='token-de-prueba'), \
                patch.object(type(Enlace), '_enviar', side_effect=lambda chat, texto, botones=None: enviados.append(
                    (chat, texto)) or True):
            quienes = self.env['dcasa.canje']._avisar_a_gerencia_por_telegram(gerente, 'Socios: aviso de prueba.')
        self.assertEqual(quienes, gerente)
        self.assertEqual(enviados, [('777001', 'Socios: aviso de prueba.')])
