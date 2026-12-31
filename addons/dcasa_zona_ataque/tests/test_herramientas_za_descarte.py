"""``descartar_en_bloque`` (Abrinay, 2026-12-31): los dos pasos, a quién nunca se toca y los topes."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import new_test_user, tagged

from ..models import herramientas_za_descarte as D
from .common import AHORA
from .test_descarte_cotizaciones import DescarteCase

NOMBRE = D.NOMBRE


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestDescartarEnBloque(DescarteCase):

    def setUp(self):
        super().setUp()
        self.casos = self.caso | self.caso2
        for caso in self.casos:
            self.callado(caso, 90)

    def callado(self, caso, dias):
        """El cliente no escribe hace ``dias`` y nadie lo atiende."""
        hace = fields.Datetime.now() - timedelta(days=dias)
        caso.sudo().write({'pasado_en': hace, 'reclamado_por': False, 'reclamado_hasta': False,
                           'espera_persona': False})
        (caso.conversacion_id | caso.conversacion_oficial_id).sudo().write(
            {'ultimo_mensaje_cliente': hace, 'ultimo_mensaje_autor': 'vendedora'})

    def pedir(self, **extra):
        return {'motivo': 'no_le_interesa', 'casos': self.casos.ids, **extra}

    def porques(self, datos):
        return {f['caso_id']: f['por_que'] for f in datos['no_se_tocan']}

    def test_primero_muestra_y_no_cambia_nada_y_luego_descarta(self):
        orden = self.de_la_zona()
        self.callado(self.caso, 90)
        lista = self.bien(self.agente_zona, NOMBRE, self.pedir())
        self.assertFalse(lista['aplicado'])
        self.assertEqual({f['caso_id'] for f in lista['se_descartarian']}, set(self.casos.ids))
        self.assertIn(orden.name, str(lista['se_descartarian']))
        self.assertEqual((orden.state, all(self.casos.mapped('abierto'))), ('draft', True))
        hecho = self.bien(self.agente_zona, NOMBRE, self.pedir(confirmar=True))
        self.assertEqual((hecho['aplicado'], hecho['cuantos'], hecho['no_se_tocan']), (True, 2, []))
        self.assertEqual(self.casos.mapped('etapa'), ['perdido', 'perdido'])
        self.assertEqual(orden.state, 'cancel')
        self.assertEqual(self.libro(self.caso, 'descarte').canal, 'mcp')

    def test_lo_puede_hacer_un_agente_de_gerencia_aunque_haya_leido_mensajes(self):
        datos = self.bien(self.agente_gerencia, NOMBRE, self.pedir(confirmar=True))
        self.assertEqual(datos['cuantos'], 2)
        politica = self.env['brian.politica'].with_user(self.agente_gerencia)
        spec = self.env['brian.herramientas']._todas()[NOMBRE]
        self.assertTrue(politica.sin_permiso_aunque_haya_leido(spec, self.pedir()))
        self.assertFalse(politica.exige_persona(spec, self.pedir()))

    def test_no_contesta_busca_los_callados_pero_descarta_solo_los_nombrados(self):
        self.callado(self.caso2, 10)
        pedido = {'motivo': 'no_contesta', 'dias_sin_contestar': 60}
        lista = self.bien(self.agente_zona, NOMBRE, pedido)
        encontrados = {f['caso_id'] for f in lista['se_descartarian']}
        self.assertIn(self.caso.id, encontrados)
        self.assertNotIn(self.caso2.id, encontrados)
        self.assertIn('casos', self.mal(self.agente_zona, NOMBRE, {**pedido, 'confirmar': True}))
        hecho = self.bien(self.agente_zona, NOMBRE, {**pedido, 'casos': self.casos.ids, 'confirmar': True})
        self.assertEqual([f['caso_id'] for f in hecho['descartados']], self.caso.ids)
        self.assertIn('menos de 60 días', self.porques(hecho)[self.caso2.id])
        self.assertIn('Dejó de contestar', self.caso.motivo_perdida_nota)
        self.assertTrue(self.caso2.abierto)

    def test_a_quien_nunca_se_toca(self):
        self.caso.conversacion_oficial_id.sudo().write({
            'ultimo_mensaje_autor': 'cliente', 'ultimo_mensaje_cliente': fields.Datetime.now()})
        self.caso.sudo().contactado_en = fields.Datetime.now()
        self.caso2.sudo().write({'reclamado_por': self.persona.id,
                                 'reclamado_hasta': fields.Datetime.now() + timedelta(minutes=30)})
        datos = self.bien(self.agente_zona, NOMBRE, self.pedir(casos=[*self.casos.ids, 99999999], confirmar=True))
        porques = self.porques(datos)
        self.assertIn('esperando respuesta', porques[self.caso.id])
        self.assertIn('atendiendo', porques[self.caso2.id])
        self.assertIn('No está abierto', porques[99999999])
        self.assertEqual(datos['cuantos'], 0)
        self.assertTrue(all(self.casos.mapped('abierto')))
        self.callado(self.caso2, 90)
        self.caso2.sudo().espera_persona = True
        datos = self.bien(self.agente_zona, NOMBRE, self.pedir(casos=self.caso2.ids, confirmar=True))
        self.assertIn('esperando a una persona', self.porques(datos)[self.caso2.id])

    def test_a_quien_nadie_le_contesto_no_dejo_de_contestar(self):
        self.caso.sudo().contactado_en = False
        (self.caso.conversacion_id | self.caso.conversacion_oficial_id).sudo().ultimo_mensaje_autor = False
        self.caso.conversacion_oficial_id.sudo().ultimo_mensaje_autor = 'cliente'
        datos = self.bien(self.agente_zona, NOMBRE, {
            'motivo': 'no_contesta', 'dias_sin_contestar': 60, 'casos': self.caso.ids, 'confirmar': True})
        self.assertIn('Nadie le ha contestado', self.porques(datos)[self.caso.id])
        self.assertTrue(self.caso.abierto)

    def test_con_un_pago_en_curso_no_se_toca(self):
        self.pago_en_curso(self.de_la_zona())

    def test_con_un_pago_en_curso_en_la_venta_de_una_vendedora_tampoco(self):
        orden = self.de_la_zona()
        orden.sudo().write({'dcasa_origen': False, 'dcasa_za_caso_id': False})
        self.pago_en_curso(orden)

    def pago_en_curso(self, orden):
        self.callado(self.caso, 90)
        proveedor = self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': self.partner.id,
            'reference': 'ZA-BLOQUE-1', 'sale_order_ids': [(6, 0, orden.ids)], 'state': 'pending'})
        datos = self.bien(self.agente_zona, NOMBRE, self.pedir(confirmar=True))
        self.assertIn('pago', self.porques(datos)[self.caso.id])
        self.assertEqual((self.caso.abierto, orden.state, self.caso2.abierto), (True, 'draft', False))

    def test_los_topes_y_los_datos_que_faltan(self):
        self.assertIn('Máximo', self.mal(self.agente_zona, NOMBRE, self.pedir(casos=list(range(1, 52)))))
        self.assertIn('dias_sin_contestar', self.mal(self.agente_zona, NOMBRE, {'motivo': 'no_contesta'}))
        self.assertIn('casos', self.mal(self.agente_zona, NOMBRE, {'motivo': 'no_le_interesa'}))
        self.assertTrue(self.mal(self.agente_zona, NOMBRE, self.pedir(motivo='duplicado')))
        with patch.object(D, 'MAX_POR_HORA', 1):
            self.assertIn('Tope', self.mal(self.agente_zona, NOMBRE, self.pedir(confirmar=True)))
        self.assertTrue(all(self.casos.mapped('abierto')))

    def test_con_la_zona_pausada_o_sin_permiso_no_se_puede(self):
        suelta = new_test_user(self.env, login='za_bloque_suelta', groups='base.group_user')
        self.assertFalse(self.correr(suelta, NOMBRE, self.pedir(confirmar=True)).get('ok'))
        self.env['dcasa.za.ajustes'].obtener().sudo().pausada = True
        self.assertTrue(self.mal(self.agente_zona, NOMBRE, self.pedir(confirmar=True)))
        self.assertTrue(all(self.casos.mapped('abierto')))
