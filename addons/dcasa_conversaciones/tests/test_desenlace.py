"""«En qué quedó» en Conversaciones (2026-12-19): ✅ Compró · ❌ Perdido · ⏰ Volver a escribir el… con el mismo
vocabulario de la Zona de Ataque."""
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import new_test_user, tagged

from .test_panel import PanelCase


@tagged('post_install', '-at_install')
class TestDesenlaceEnConversaciones(PanelCase):

    def test_perdido_con_motivo_sale_en_la_fila_y_en_el_filtro(self):
        conv = self.cliente(1)
        with self.assertRaises(UserError):
            self.panel.marcar_desenlace(conv.id, D.PERDIDO, motivo='porque_si')
        fila = self.panel.marcar_desenlace(conv.id, D.PERDIDO, motivo='compro_en_otro_lado')
        self.assertEqual(fila['desenlace']['etiqueta'], '❌ Perdió interés')
        self.assertEqual(fila['desenlace']['motivo_nombre'], 'Compró en otro lado')
        self.assertEqual(fila['desenlace']['ayuda'], D.AYUDA)
        self.assertEqual(self.ids(self.panel.lista({'desenlace': D.PERDIDO})), [conv.id])
        self.assertNotIn(conv.id, self.ids(self.panel.lista({'desenlace': 'sin'})))
        self.assertTrue(conv.mensaje_ids.filtered(lambda m: m.tipo == 'aviso' and 'Perdió interés' in (m.texto or '')))

    def test_volver_a_escribir_la_esconde_hasta_su_dia(self):
        conv, otra = self.cliente(1), self.cliente(2)
        manana = (fields.Datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d')
        fila = self.panel.marcar_desenlace(conv.id, D.VOLVER, fecha=manana)
        self.assertTrue(fila['desenlace']['dormido'])
        self.assertTrue(fila['desenlace']['etiqueta'].startswith('⏰ Volver a escribir el '))
        lista = self.ids(self.panel.lista({}))
        self.assertNotIn(conv.id, lista)
        self.assertIn(otra.id, lista)
        self.assertEqual(self.ids(self.panel.lista({'desenlace': D.VOLVER})), [conv.id])
        self.assertIn(conv.id, self.ids(self.panel.lista({'busqueda': 'Zzcliente 1'})))
        # El cliente escribe: vuelve.
        self.conversacion('¿Siguen teniendo el sofá?', id_externo=conv.id_externo, ts=fields.Datetime.now())
        conv.invalidate_recordset()
        self.assertFalse(conv.desenlace)
        self.assertIn(conv.id, self.ids(self.panel.lista({})))

    def test_compro_a_mano_solo_una_persona_y_con_nota(self):
        conv = self.cliente(1)
        agente = new_test_user(self.env, login='agente_desenlace', name='Agente Desenlace',
                               groups='base.group_user,sales_team.group_sale_manager,dcasa_brian.group_agente_ia')
        self.assertTrue(agente._brian_es_agente())
        with self.assertRaises(AccessError):
            self.Conversacion.with_user(agente).marcar_desenlace(conv.id, D.COMPRO, nota='ya pagó')
        with self.assertRaises(UserError):
            self.panel.marcar_desenlace(conv.id, D.COMPRO)
        fila = self.panel.marcar_desenlace(conv.id, D.COMPRO, nota='Pagó en tienda')
        self.assertEqual((fila['desenlace']['clave'], fila['desenlace']['a_mano']), (D.COMPRO, True))
        self.assertEqual(self.ids(self.panel.lista({'desenlace': D.COMPRO})), [conv.id])
        fila = self.panel.marcar_desenlace(conv.id, 'seguir')
        self.assertIsNone(fila['desenlace']['clave'])

    def test_solo_el_equipo_de_ventas_lo_marca_tambien_por_rpc(self):
        conv = self.cliente(1)
        for usuario in (self.interno, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                call_kw(self.env(user=usuario)['dcasa.conversacion'], 'marcar_desenlace',
                        [conv.id, D.PERDIDO], {'motivo': 'otro'})
        self.assertFalse(conv.desenlace)
        with self.assertRaises(AccessError):
            conv.with_user(self.vendedora).write({'desenlace': D.COMPRO})
