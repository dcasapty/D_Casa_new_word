"""La cola de la Zona separa a los clientes a los que ya se les escribió y esperan respuesta (pedido de la dueña,
2026-12-10): con 1,800 clientes no se puede bajar por la lista pasando una y otra vez por los mismos que ya tienen su
mensaje. «Por escribir» es lo que se trabaja; «Ya les escribimos», lo que espera."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from .common import AHORA, ZaCase
from .test_api import TEXTO


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaColaSeparaLosYaEscritos(ZaCase):

    def setUp(self):
        super().setUp()
        self.gerencia_za = self.Caso.with_user(self.gerente)
        p1, c1, l1 = self.cliente('Nunca Escrito', '61009101', temperatura=CRM.CALIENTE, horas=30)
        p2, c2, l2 = self.cliente('Ya Escrito', '61009102', temperatura=CRM.CALIENTE, horas=30)
        p3, c3, l3 = self.cliente('Ya Contesto', '61009103', temperatura=CRM.FRIO, horas=30)
        self.nuevo, self.escrito, self.contesto = (
            self.pasar(p, c, le, persona=self.persona) for p, c, le in ((p1, c1, l1), (p2, c2, l2), (p3, c3, l3)))
        for caso in (self.escrito, self.contesto):
            self.Caso.with_user(self.persona).za_enviar(caso.id, TEXTO)
        self.del_cliente(self.contesto.conversacion_id, 'Sí, dime', minutos=3)

    def ids(self, filtro):
        return [c['id'] for c in self.gerencia_za.za_cola(filtro)['casos']]

    def test_por_escribir_deja_fuera_a_los_que_esperan_respuesta(self):
        self.assertEqual(set(self.ids('por_escribir')), {self.nuevo.id, self.contesto.id})
        self.assertEqual(self.ids('ya_escritos'), [self.escrito.id])

    def test_el_que_contesto_sube_solo_a_por_escribir_y_a_respondieron(self):
        self.assertIn(self.contesto.id, self.ids('por_escribir'))
        self.assertEqual(self.ids('respondieron'), [self.contesto.id])

    def test_en_todos_siguen_pero_al_final(self):
        orden = self.ids('todos')
        self.assertEqual(orden[0], self.contesto.id, 'el que contestó, primero')
        self.assertEqual(orden[-1], self.escrito.id, 'el que ya tiene su mensaje y espera, al final aunque caliente')
        self.assertEqual(set(orden), {self.nuevo.id, self.escrito.id, self.contesto.id})

    def test_los_conteos_dicen_cuantos_hay_en_cada_uno(self):
        cola = self.gerencia_za.za_cola()
        self.assertEqual((cola['conteos']['por_escribir'], cola['conteos']['ya_escritos'], cola['conteos']['todos']),
                         (2, 1, 3))
        self.assertEqual(cola['filtro'], 'todos', 'Gerencia abre en «Todos»; «Por escribir» sigue en «Más»')
        self.assertEqual(self.gerencia_za.za_cola('por_escribir')['filtro'], 'por_escribir')

    def test_a_los_2_dias_sin_contestar_vuelve_a_por_escribir_para_su_seguimiento(self):
        self.assertEqual(self.ids('ya_escritos'), [self.escrito.id])
        with freeze_time(fields.Datetime.now() + timedelta(hours=49)):
            self.assertIn(self.escrito.id, self.ids('por_escribir'))
            self.assertEqual(self.ids('ya_escritos'), [])

    def test_quien_nunca_tuvo_chat_del_qr_cuenta_como_por_escribir(self):
        self.assertFalse(self.nuevo.sudo().conversacion_id)
        self.assertIn(self.nuevo.id, self.ids('por_escribir'))
