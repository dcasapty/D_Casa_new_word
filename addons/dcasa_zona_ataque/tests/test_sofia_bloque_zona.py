"""«Asignar en bloque» de Sofía con destino la Zona (2026-12-20): los clientes sin vendedora entran a la cola de la
Zona (su caso, «por Gerencia»); los que tienen vendedora se quedan con ella. La regla vive en
``dcasa_sofia/models/bloque.py``; aquí solo lo que necesita la Zona instalada."""
from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA, ZaCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSofiaBloqueZona(ZaCase):

    def propuesta(self, tipo, lead, conv):
        return self.Propuesta.sudo().create({
            'clave': f'{tipo}:lead:{lead.id}', 'tipo': tipo, 'lead_id': lead.id, 'conversacion_id': conv.id,
            'partner_id': lead.partner_id.id, 'solo_gerencia': tipo != 'llamar', 'titulo': tipo,
            'datos': {'antes': lead.user_id.id or False}})

    def huerfano(self, nombre, celular):
        partner, conv, lead = self.cliente(nombre, celular, horas=30)
        lead.user_id = False
        return partner, conv, lead

    def test_los_huerfanos_entran_a_la_zona_y_los_demas_se_quedan_con_su_vendedora(self):
        partner, conv, lead = self.huerfano('Bloque Huérfano Zona', '61009001')
        huerfana = self.propuesta('asignar', lead, conv)
        _p2, conv2, lead2 = self.cliente('Bloque Con Vendedora', '61009002', horas=30)
        suya = self.propuesta('llamar', lead2, conv2)
        Sofia = self.Sofia.with_user(self.gerente)
        simulado = Sofia._asignar_en_bloque(destino='zona')
        self.assertNotIn('problema', simulado)
        self.assertEqual(simulado['sin_vendedora']['a_la_zona'], 1)
        self.assertFalse(self.caso_de(partner), 'simular no abre nada')
        datos = Sofia._asignar_en_bloque(aplicar=True)   # la Zona es el destino de fábrica
        caso = self.caso_de(partner)
        self.assertTrue(caso.abierto)
        self.assertEqual((caso.ingreso_por, caso.motivo_ingreso, caso.lead_id, caso.conversacion_oficial_id),
                         ('gerencia', 'sin_seguimiento', lead, conv))
        self.assertEqual((huerfana.estado, huerfana.accion), ('aplicada', 'pasar_za'))
        self.assertIn(f'caso {caso.id}', huerfana.resultado)
        self.assertFalse(lead.user_id, 'la oportunidad no cambia de vendedora')
        self.assertEqual(suya.estado, 'aplicada')
        self.assertEqual(lead2.activity_ids.user_id, self.vendedora)
        self.assertEqual(datos['sin_vendedora']['a_la_zona'], 1)
        self.assertEqual(datos['con_su_vendedora']['total'], 1)
        self.assertFalse(self.envios(), 'no se le escribe a nadie')

    def test_si_ya_tenia_caso_abierto_se_usa_ese(self):
        partner, conv, lead = self.huerfano('Bloque Ya En Zona', '61009003')
        antes = self.pasar(partner, conv, lead)
        propuesta = self.propuesta('asignar', lead, conv)
        self.Sofia.with_user(self.gerente)._asignar_en_bloque(aplicar=True, destino='zona')
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id)]), 1)
        self.assertIn(f'caso {antes.id}', propuesta.resultado)

    def test_a_quien_pidio_que_no_lo_contacten_no_se_pasa(self):
        partner, conv, lead = self.huerfano('Bloque No Contactar', '61009004')
        partner.dcasa_no_contactar = True
        propuesta = self.propuesta('asignar', lead, conv)
        datos = self.Sofia.with_user(self.gerente)._asignar_en_bloque(aplicar=True, destino='zona')
        self.assertFalse(self.caso_de(partner))
        self.assertEqual(propuesta.estado, 'pendiente')
        self.assertEqual(datos['no_se_pudo_decidir']['total'], 1)

    def test_sin_personas_en_la_zona_no_hace_nada(self):
        (self.persona | self.persona2).write({'active': False})
        partner, conv, lead = self.huerfano('Bloque Sin Personas', '61009005')
        propuesta = self.propuesta('asignar', lead, conv)
        Sofia = self.Sofia.with_user(self.gerente)
        self.assertIn('Nadie trabaja la Zona', Sofia._asignar_en_bloque()['problema'])
        with self.assertRaises(UserError):
            Sofia._asignar_en_bloque(aplicar=True)
        self.assertEqual(propuesta.estado, 'pendiente')
        self.assertFalse(self.caso_de(partner))

    def test_o_a_una_vendedora_puntual(self):
        partner, conv, lead = self.huerfano('Bloque A Luisa', '61009006')
        self.propuesta('asignar', lead, conv)
        self.Sofia.with_user(self.gerente)._asignar_en_bloque(aplicar=True, destino=self.vendedora2.name)
        self.assertEqual(lead.user_id, self.vendedora2)
        self.assertFalse(self.caso_de(partner))
