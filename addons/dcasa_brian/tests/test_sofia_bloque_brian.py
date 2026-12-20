"""Brian: ``asignar_vendedora_en_bloque`` (2026-12-20). Simular corre directo; aplicar queda por confirmar con la
simulación en la tarjeta y lo aprueba una persona; solo Gerencia; ningún asistente de IA la ve."""
from odoo.tests import TransactionCase, new_test_user, tagged

NOMBRE = 'asignar_vendedora_en_bloque'


@tagged('post_install', '-at_install')
class TestSofiaBloqueBrian(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerente = new_test_user(cls.env, login='bloque_b_gerente', name='Gerente Bloque',
                                    groups='base.group_user,sales_team.group_sale_manager')
        cls.vendedora = new_test_user(cls.env, login='bloque_b_vendedora', name='Vendedora Bloque Brian',
                                      groups='base.group_user,sales_team.group_sale_salesman')
        cls.agente = new_test_user(cls.env, login='bloque_b_agente', name='Agente Bloque',
                                   groups='base.group_user,sales_team.group_sale_manager,dcasa_brian.group_agente_ia')
        cls.Herramientas = cls.env['brian.herramientas']

    def nombres(self, usuario):
        return {h['name'] for h in self.Herramientas.with_user(usuario).catalogo()}

    def test_en_el_catalogo_solo_para_gerencia_y_nunca_para_un_agente(self):
        spec = self.Herramientas._todas()[NOMBRE]
        esquema = self.Herramientas.esquema(spec)
        self.assertEqual(set(esquema['input_schema']['properties']), {'tipos', 'destino', 'limite', 'confirmar'})
        self.assertEqual(esquema['input_schema']['required'], [])
        self.assertFalse(spec['agentes'])
        self.assertLess(len(spec['descripcion']), 260)
        self.assertIn(NOMBRE, self.nombres(self.gerente))
        self.assertNotIn(NOMBRE, self.nombres(self.vendedora))
        self.assertNotIn(NOMBRE, self.nombres(self.agente))
        respuesta = self.Herramientas.with_user(self.agente).ejecutar(NOMBRE, {'confirmar': True})
        self.assertFalse(respuesta['ok'])

    def test_simular_corre_directo_y_aplicar_espera_a_una_persona(self):
        if 'dcasa.sofia.propuesta' not in self.env:
            self.skipTest('Sofía no está instalada.')
        Partner = self.env['res.partner']
        cliente = Partner.create({'name': 'Cliente Bloque Brian', 'phone': '6200-1001'})
        lead = self.env['crm.lead'].create({'name': 'Bloque Brian', 'type': 'opportunity', 'partner_id': cliente.id,
                                            'user_id': False})
        self.env['sale.order'].create({'partner_id': cliente.id, 'user_id': self.vendedora.id})
        propuesta = self.env['dcasa.sofia.propuesta'].sudo().create({
            'clave': f'asignar:lead:{lead.id}', 'tipo': 'asignar', 'lead_id': lead.id, 'partner_id': cliente.id,
            'solo_gerencia': True, 'titulo': 'Dásela', 'datos': {'antes': False}})
        Gerente = self.Herramientas.with_user(self.gerente)
        # Aunque el turno haya leído texto de clientes, simular no pide nada.
        simulado = Gerente.with_context(brian_turno_estado={'texto_externo': True}).ejecutar(
            NOMBRE, {'destino': self.vendedora.name})
        self.assertTrue(simulado['ok'], simulado)
        self.assertEqual(simulado['datos']['con_su_vendedora']['por_vendedora'], {self.vendedora.name: 1})
        self.assertEqual(propuesta.estado, 'pendiente')
        respuesta = Gerente.ejecutar(NOMBRE, {'confirmar': 'true', 'destino': self.vendedora.name})
        self.assertTrue(respuesta.get('requiere_confirmacion'), respuesta)
        self.assertIn('Asignar en bloque', respuesta['resumen'])
        self.assertIn(self.vendedora.name, respuesta['resumen'])
        self.assertEqual(propuesta.estado, 'pendiente', 'nada se aplica sin el visto bueno')
        self.assertFalse(lead.user_id)
        hecho = Gerente.confirmar(respuesta['accion_id'])
        self.assertTrue(hecho['ok'], hecho)
        self.assertEqual(lead.user_id, self.vendedora)
        self.assertEqual(propuesta.estado, 'aplicada')

    def test_destino_que_no_sirve_ni_siquiera_queda_por_confirmar(self):
        if 'dcasa.sofia.propuesta' not in self.env:
            self.skipTest('Sofía no está instalada.')
        respuesta = self.Herramientas.with_user(self.gerente).ejecutar(
            NOMBRE, {'confirmar': True, 'destino': 'Nadie Con Este Nombre'})
        self.assertFalse(respuesta['ok'])
        self.assertNotIn('requiere_confirmacion', respuesta)
        self.assertIn('no es una sola persona', respuesta['error'])

    def test_tipos_mal_escritos(self):
        if 'dcasa.sofia.propuesta' not in self.env:
            self.skipTest('Sofía no está instalada.')
        respuesta = self.Herramientas.with_user(self.gerente).ejecutar(NOMBRE, {'tipos': 'escribir'})
        self.assertFalse(respuesta['ok'])
        self.assertIn('Tipos desconocidos', respuesta['error'])
