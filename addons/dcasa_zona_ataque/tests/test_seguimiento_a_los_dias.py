"""El seguimiento a los 2 y 3 días (pedido de la dueña, 2026-12-10): «esperar 30 días es mucho para vender». Si el
cliente no contesta, se le puede escribir otra vez a las 48 horas y, de nuevo, 72 horas después; de ahí no pasa."""
from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA, ZaCase
from .test_api import TEXTO


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElSeguimientoALosDias(ZaCase):

    CON_ESPERA_DE_SEGUIMIENTO = True   # de esta clase ES la espera: aquí corre con las 48 y 72 horas de fábrica

    def setUp(self):
        super().setUp()
        p, c, le = self.cliente('Sigue Dias', '61009301', temperatura=CRM.CALIENTE, horas=30)
        self.caso = self.pasar(p, c, le, persona=self.persona)
        self.za_persona = self.Caso.with_user(self.persona)
        self.za_persona.za_enviar(self.caso.id, TEXTO)

    def estado(self):
        return self.caso.sudo()._estado_de_contacto()[self.caso.id]

    def test_justo_despues_del_primero_toca_esperar_y_dice_hasta_cuando(self):
        se_puede, por_que, cuando = self.estado()
        self.assertFalse(se_puede)
        self.assertIn('Se le puede escribir otra vez', por_que)
        self.assertNotIn('30 días', por_que)
        self.assertEqual(cuando, fields.Datetime.now() + timedelta(hours=48))
        with self.assertRaisesRegex(UserError, 'Espera hasta'):
            self.za_persona.za_enviar(self.caso.id, TEXTO + ' ¿Sigues interesada?')

    def test_a_las_48_horas_se_puede_y_a_las_72_del_primer_seguimiento_el_segundo(self):
        with freeze_time(fields.Datetime.now() + timedelta(hours=49)):
            self.assertEqual(self.estado(), (True, '', False))
            self.za_persona.za_enviar(self.caso.id, 'Hola otra vez, ¿pudiste ver la cotización?')
        with freeze_time(fields.Datetime.now() + timedelta(hours=49 + 60)):
            se_puede, por_que, _cuando = self.estado()
            self.assertFalse(se_puede, 'el segundo seguimiento pide 72 horas, no 48')
            self.assertIn('Se le puede escribir otra vez', por_que)
        with freeze_time(fields.Datetime.now() + timedelta(hours=49 + 73)):
            self.assertEqual(self.estado(), (True, '', False))
            self.za_persona.za_enviar(self.caso.id, 'Última vez que te escribo, ¿te sirve la cotización?')

    def test_despues_del_segundo_seguimiento_no_se_insiste_mas(self):
        with freeze_time(fields.Datetime.now() + timedelta(hours=49)):
            self.za_persona.za_enviar(self.caso.id, 'Hola otra vez, ¿pudiste ver la cotización?')
        with freeze_time(fields.Datetime.now() + timedelta(hours=49 + 73)):
            self.za_persona.za_enviar(self.caso.id, 'Última vez que te escribo, ¿te sirve la cotización?')
        with freeze_time(fields.Datetime.now() + timedelta(hours=49 + 73 + 200)):
            se_puede, por_que, _cuando = self.estado()
            self.assertFalse(se_puede)
            self.assertIn('Ya le escribiste 3 veces', por_que)
            with self.assertRaisesRegex(UserError, 'Ya le escribiste 3 veces'):
                self.za_persona.za_enviar(self.caso.id, 'Una más')

    def test_los_ajustes_de_la_zona_cambian_las_horas(self):
        self.za.horas_seguimiento_1 = 24
        with freeze_time(fields.Datetime.now() + timedelta(hours=25)):
            self.assertEqual(self.estado(), (True, '', False))

    def test_si_contesta_se_puede_escribir_sin_esperar(self):
        self.del_cliente(self.caso.sudo().conversacion_id, 'Sí, dime', minutos=3)
        self.assertEqual(self.estado(), (True, '', False))
