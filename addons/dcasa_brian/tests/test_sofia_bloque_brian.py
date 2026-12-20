"""Brian: ``asignar_vendedora_en_bloque`` (2026-12-20). Simular y aplicar corren directo (el dueño quitó el visto
bueno para este reparto) y aplicar deja su resumen en el chat interno; solo Gerencia; el asistente de IA de Gerencia
la ve y la aplica con el interruptor de Sofía encendido (de fábrica), y apagado ni la ve."""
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

    def test_en_el_catalogo_solo_para_gerencia_y_para_su_asistente_segun_el_interruptor(self):
        spec = self.Herramientas._todas()[NOMBRE]
        esquema = self.Herramientas.esquema(spec)
        self.assertEqual(set(esquema['input_schema']['properties']), {'tipos', 'destino', 'limite', 'confirmar',
                                                                       'dudosos', 'dias_sin_movimiento'})
        self.assertEqual(esquema['input_schema']['required'], [])
        self.assertFalse(spec['agentes'], 'no se abre con el decorador: la abre el interruptor de Sofía')
        self.assertLess(len(spec['descripcion']), 260)
        self.assertIn(NOMBRE, self.nombres(self.gerente))
        self.assertNotIn(NOMBRE, self.nombres(self.vendedora))
        if 'dcasa.sofia' not in self.env:
            self.assertNotIn(NOMBRE, self.nombres(self.agente))
            return
        # Encendido de fábrica (decisión del dueño, 2026-12-20): el asistente de IA con Gerencia de ventas la ve; uno
        # sin Gerencia, no.
        sin_gerencia = new_test_user(self.env, login='bloque_b_agente_raso', name='Agente Raso',
                                     groups='base.group_user,dcasa_brian.group_agente_ia')
        self.assertIn(NOMBRE, self.nombres(self.agente))
        self.assertNotIn(NOMBRE, self.nombres(sin_gerencia))
        self.assertIn(NOMBRE, self.env['brian.agentes'].nombres_para_agentes())
        # Apagado (Ajustes de Juan › Sofía): ni la ve ni la corre.
        self.env['dcasa.juan.ajustes'].obtener().with_user(self.gerente).sofia_bloque_ia = False
        self.assertNotIn(NOMBRE, self.nombres(self.agente))
        self.assertNotIn(NOMBRE, self.env['brian.agentes'].nombres_para_agentes())
        respuesta = self.Herramientas.with_user(self.agente).ejecutar(NOMBRE, {'confirmar': True})
        self.assertFalse(respuesta['ok'])
        self.assertIn(NOMBRE, self.nombres(self.gerente), 'a las personas de Gerencia no les cambia nada')

    def test_el_asistente_de_gerencia_la_aplica_y_el_resumen_lleva_su_nombre(self):
        if 'dcasa.sofia.propuesta' not in self.env:
            self.skipTest('Sofía no está instalada.')
        cliente = self.env['res.partner'].create({'name': 'Cliente Del Asistente', 'phone': '6200-1002'})
        lead = self.env['crm.lead'].create({'name': 'Bloque Asistente', 'type': 'opportunity',
                                            'partner_id': cliente.id, 'user_id': False})
        propuesta = self.env['dcasa.sofia.propuesta'].sudo().create({
            'clave': f'asignar:lead:{lead.id}', 'tipo': 'asignar', 'lead_id': lead.id, 'partner_id': cliente.id,
            'solo_gerencia': True, 'titulo': 'Dásela', 'datos': {'antes': False}})
        canal = self.env['discuss.channel'].sudo().search([('name', '=ilike', 'Agente de Programacion')], limit=1) \
            or self.env['discuss.channel'].sudo().create({'name': 'Agente de Programacion'})
        respuesta = self.Herramientas.with_user(self.agente).ejecutar(
            NOMBRE, {'confirmar': True, 'destino': self.vendedora.name})
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertNotIn('requiere_confirmacion', respuesta)
        self.assertEqual((lead.user_id, propuesta.estado), (self.vendedora, 'aplicada'))
        self.assertIn('enviar_plantilla_oficial', respuesta['datos']['siguiente_paso'])
        canal.invalidate_recordset(['message_ids'])
        resumen = canal.message_ids.sorted('id')[-1].body
        self.assertIn(f'aplicada por {self.agente.name} (asistente de IA)', resumen)
        self.assertNotIn('Cliente Del Asistente', resumen)
        accion = self.env['brian.accion'].sudo().search(
            [('herramienta', '=', NOMBRE), ('create_uid', '=', self.agente.id)], order='id desc', limit=1)
        self.assertEqual(accion.estado, 'hecha', 'queda en la bitácora de Brian')
        # Con los agentes pausados no aplica nada.
        self.env['brian.agentes'].with_user(self.gerente).poner_pausa(True)
        pausado = self.Herramientas.with_user(self.agente).ejecutar(NOMBRE, {'confirmar': True})
        self.assertFalse(pausado['ok'])

    def test_acumulados_se_pide_aparte(self):
        if 'dcasa.sofia.propuesta' not in self.env:
            self.skipTest('Sofía no está instalada.')
        Gerente = self.Herramientas.with_user(self.gerente)
        mezclado = Gerente.ejecutar(NOMBRE, {'tipos': 'asignar, acumulados'})
        self.assertFalse(mezclado['ok'])
        self.assertIn('aparte', mezclado['error'])
        simulado = Gerente.ejecutar(NOMBRE, {'tipos': 'acumulados', 'destino': self.vendedora.name,
                                             'dias_sin_movimiento': 30})
        self.assertTrue(simulado['ok'], simulado)
        self.assertIn('acumulados', simulado['datos']['alcance'])
        malo = Gerente.ejecutar(NOMBRE, {'tipos': 'acumulados', 'dias_sin_movimiento': 0})
        self.assertFalse(malo['ok'])

    def test_simular_y_aplicar_corren_directo_y_dejan_resumen(self):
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
        canal = self.env['discuss.channel'].sudo().search([('name', '=ilike', 'Agente de Programacion')], limit=1) \
            or self.env['discuss.channel'].sudo().create({'name': 'Agente de Programacion'})
        antes = len(canal.message_ids)
        respuesta = Gerente.ejecutar(NOMBRE, {'confirmar': 'true', 'destino': self.vendedora.name})
        self.assertTrue(respuesta['ok'], respuesta)
        self.assertNotIn('requiere_confirmacion', respuesta, 'el dueño quitó el visto bueno para este reparto')
        self.assertEqual(lead.user_id, self.vendedora)
        self.assertEqual(propuesta.estado, 'aplicada')
        canal.invalidate_recordset(['message_ids'])
        self.assertEqual(len(canal.message_ids), antes + 1, 'deja el resumen en el chat interno')
        resumen = canal.message_ids.sorted('id')[-1].body
        self.assertIn('Asignación en bloque aplicada', resumen)
        self.assertIn(self.vendedora.name, resumen)
        self.assertNotIn('Cliente Bloque Brian', resumen, 'sin nombres de clientes')

    def test_destino_que_no_sirve_no_cambia_nada(self):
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
