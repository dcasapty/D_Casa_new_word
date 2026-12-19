"""El aviso al marcar a un usuario como «Persona» y «Agente» de la Zona a la vez (decisión del dueño, 2026-12-19): con
«Agente» el sistema lo trata como robot (le pasó a Hillary el 2026-12-18). No se bloquea: se avisa."""
from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPersonaYAgenteALaVez(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.persona = cls.env.ref('dcasa_zona_ataque.group_za_persona')
        cls.agente = cls.env.ref('dcasa_zona_ataque.group_za_agente')

    def test_solo_avisa_con_los_dos(self):
        usuario = new_test_user(self.env, login='za_doble_uno', groups='base.group_user')
        usuario.group_ids = [Command.link(self.persona.id)]
        self.assertFalse(usuario._za_es_persona_y_agente())
        self.assertIsNone(usuario._onchange_za_persona_y_agente())
        usuario.group_ids = [Command.link(self.agente.id)]
        self.assertTrue(usuario._za_es_persona_y_agente())
        aviso = usuario._onchange_za_persona_y_agente()
        self.assertIn('warning', aviso)
        self.assertIn('Persona', aviso['warning']['message'])
        self.assertIn('Agente', aviso['warning']['message'])

    def test_un_agente_solo_no_avisa(self):
        usuario = new_test_user(self.env, login='za_doble_agente', groups='base.group_user')
        usuario.group_ids = [Command.link(self.agente.id)]
        self.assertFalse(usuario._za_es_persona_y_agente())

    def test_no_bloquea_guardar(self):
        usuario = new_test_user(self.env, login='za_doble_guarda', groups='base.group_user')
        usuario.group_ids = [Command.link(self.persona.id), Command.link(self.agente.id)]
        self.assertTrue(usuario.has_group('dcasa_zona_ataque.group_za_agente'))
        self.assertTrue(usuario.has_group('dcasa_zona_ataque.group_za_persona'))


@tagged('post_install', '-at_install')
class TestCasosSinPersona(TransactionCase):
    """Pedido del dueño (2026-12-19): una lista de los casos abiertos de la Zona que no le tocaron a nadie."""

    def test_el_filtro_existe_y_solo_trae_abiertos_sin_persona(self):
        vista = self.env.ref('dcasa_zona_ataque.vista_za_caso_buscar')
        arbol = self.env['dcasa.za.caso'].get_view(vista.id, 'search')['arch']
        self.assertIn('name="sin_persona"', arbol)
        self.assertIn("('persona_id', '=', False)", arbol)
        self.assertIn("('abierto', '=', True)", arbol)
