"""El acceso «Zona de Ataque» del Inicio (dcasa_interfaz), que reemplaza al de Oportunidades.

Pedido de la dueña (2026-12-18): «elimina el botón de oportunidades de todos los usuarios del dashboard del inicio y
reemplázalo solamente para zona de ataque y administrativos». Lo ven la persona de la Zona, Gerencia y los
administradores; ni la vendedora ni un agente de IA.
"""
from odoo.tests import TransactionCase, new_test_user, tagged

GRUPOS_AGENTE_ZONA = 'base.group_user,dcasa_brian.group_agente_ia,dcasa_zona_ataque.group_za_agente'


@tagged('post_install', '-at_install')
class TestAtajoZonaDeAtaque(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.persona = new_test_user(cls.env, login='za_atajo_persona',
                                    groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.gerencia = new_test_user(cls.env, login='za_atajo_gerencia',
                                     groups='base.group_user,sales_team.group_sale_manager')
        cls.admin = new_test_user(cls.env, login='za_atajo_admin', groups='base.group_user,base.group_system')
        cls.vendedora = new_test_user(cls.env, login='za_atajo_vendedora',
                                      groups='base.group_user,dcasa_base.group_vendedora')
        cls.agente = new_test_user(cls.env, login='za_atajo_agente', groups=GRUPOS_AGENTE_ZONA)
        # Un agente de IA aunque tenga además los grupos de la persona y de Gerencia: sigue sin el acceso.
        cls.agente_con_todo = new_test_user(
            cls.env, login='za_atajo_agente_todo',
            groups=GRUPOS_AGENTE_ZONA + ',dcasa_zona_ataque.group_za_persona,sales_team.group_sale_manager')

    def atajos(self, usuario):
        return {a['clave']: a for a in self.env['dcasa.tablero'].with_user(usuario).obtener_datos()['atajos']}

    def test_lo_ven_la_persona_de_la_zona_gerencia_y_los_administradores(self):
        for usuario in (self.persona, self.gerencia, self.admin):
            atajo = self.atajos(usuario).get('zona_ataque')
            self.assertTrue(atajo, usuario.login)
            self.assertEqual(atajo['accion'], 'dcasa_zona_ataque.accion_za_pantalla')
            self.assertEqual(self.env.ref(atajo['accion']).tag, 'dcasa_zona_ataque.pantalla')
            self.assertEqual((atajo['titulo'], atajo['detalle']),
                             ('Zona de Ataque', 'Clientes que esperan tu mensaje'))
            self.assertEqual((atajo['icono'], atajo['icono_svg']), ('fa-shield', 'escudo_espada'))
            self.assertIsNone(atajo['vista'])
            self.assertNotIn('cuenta', atajo, 'sin conteo: el Inicio no calcula la cola')

    def test_no_lo_ven_la_vendedora_ni_un_agente(self):
        for usuario in (self.vendedora, self.agente, self.agente_con_todo):
            self.assertNotIn('zona_ataque', self.atajos(usuario), usuario.login)

    def test_oportunidades_ya_no_sale_para_nadie(self):
        for usuario in (self.persona, self.gerencia, self.admin, self.vendedora, self.agente):
            self.assertNotIn('oportunidades', self.atajos(usuario), usuario.login)
        # El menú del CRM y su acción siguen.
        self.assertTrue(self.env.ref('dcasa_conversaciones.accion_oportunidades_hoy', raise_if_not_found=False))

    def test_la_persona_de_la_zona_lo_ve_aunque_no_tenga_el_panel_completo(self):
        claves = list(self.atajos(self.persona))
        self.assertNotIn('valor_inventario', claves)
        self.assertIn('zona_ataque', claves)

    def test_va_antes_de_los_accesos_de_dinero(self):
        claves = list(self.atajos(self.gerencia))
        for despues in ('valor_inventario', 'resumen_contable'):
            if despues in claves:
                self.assertLess(claves.index('zona_ataque'), claves.index(despues), despues)
