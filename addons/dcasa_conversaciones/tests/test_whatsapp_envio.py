"""«Enviar por WhatsApp» desde la factura y la ficha (docs/SEGUIMIENTO_QR.md): el PDF sale por el QR o, si escribió hace
menos de 24 horas, por el oficial; si no hay por dónde, lo dice y no manda nada."""
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .test_seguir_qr import CELULAR, SALUD_QR_CAIDO, SeguirQrCase

PDF = (b'%PDF-1.4 factura de prueba', 'pdf')
RENDER = 'odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf'


@tagged('post_install', '-at_install')
class TestEnviarFacturaPorWhatsapp(SeguirQrCase):

    def setUp(self):
        super().setUp()
        self.factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_date': fields.Date.today(),
            'invoice_user_id': self.vendedora.id,
            'invoice_line_ids': [Command.create({'name': 'Cama Queen', 'quantity': 1, 'price_unit': 100.0})]})
        self.factura.action_post()
        self.Asistente = self.env['dcasa.whatsapp.envio'].with_user(self.vendedora)

    def abrir(self, **contexto):
        contexto.setdefault('default_move_id', self.factura.id)
        return self.Asistente.with_context(**contexto).create({})

    def test_por_el_qr_con_el_pdf_y_queda_en_la_factura(self):
        asistente = self.abrir()
        self.assertEqual((asistente.partner_id, asistente.canal), (self.cliente, 'qr'))
        self.assertIn(self.factura.name, asistente.texto)
        self.assertNotIn('$', asistente.texto)
        with patch(RENDER, return_value=PDF):
            accion = asistente.action_enviar()
        envio = self.envios()[-1]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', CELULAR))
        self.assertEqual(len(envio['adjuntos']), 1)
        self.assertEqual(envio['adjuntos'][0]['tipo'], 'documento')
        self.assertNotIn('BAJA', envio['texto'])   # primer mensaje por ese número
        self.assertEqual(accion['params']['conversacion_id'],
                         self.Conversacion.search([('canal', '=', 'whatsapp_qr')]).id)
        self.assertTrue(self.factura.message_ids.filtered(lambda m: 'WhatsApp de seguimiento' in (m.body or '')))
        libro = self.env['dcasa.primer.contacto'].search([('partner_id', '=', self.cliente.id)])
        self.assertEqual(libro.motivo, 'factura')

    def test_sin_qr_y_con_la_ventana_abierta_sale_por_el_oficial(self):
        self.salud_simulada.return_value = SALUD_QR_CAIDO
        self.conversacion('¿Me mandas la factura?', canal='whatsapp_cloud', id_externo=CELULAR,
                          ts=fields.Datetime.now() - timedelta(hours=1))
        asistente = self.abrir()
        self.assertEqual(asistente.canal, 'oficial')
        with patch(RENDER, return_value=PDF):
            asistente.action_enviar()
        envio = self.envios()[-1]
        self.assertEqual(envio['canal'], 'whatsapp_cloud')
        self.assertEqual(len(envio['adjuntos']), 1)
        self.assertNotIn('BAJA', envio['texto'])
        self.assertFalse(self.env['dcasa.primer.contacto'].search_count([]))

    def test_sin_qr_y_con_la_ventana_cerrada_no_hay_por_donde(self):
        self.salud_simulada.return_value = SALUD_QR_CAIDO
        asistente = self.abrir()
        self.assertFalse(asistente.canal)
        self.assertIn('24 horas', asistente.oficial_motivo)
        with self.assertRaisesRegex(UserError, 'correo'):
            asistente.action_enviar()
        self.assertFalse(self.envios())

    def test_no_contactar_tampoco_por_aqui(self):
        self.cliente.dcasa_no_contactar = True
        asistente = self.abrir()
        self.assertFalse(asistente.qr_ok)
        self.assertIn('no le escribamos', asistente.qr_motivo)

    def test_solo_facturas_publicadas_de_ese_cliente(self):
        otro = self.Partner.create({'name': 'Zzotro Cliente', 'phone': '+507 6333-4444'})
        ajena = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': otro.id, 'invoice_date': fields.Date.today(),
            'invoice_user_id': self.vendedora.id,
            'invoice_line_ids': [Command.create({'name': 'Mesa', 'quantity': 1, 'price_unit': 50.0})]})
        ajena.action_post()
        asistente = self.abrir()
        asistente.move_id = ajena
        with patch(RENDER, return_value=PDF), self.assertRaisesRegex(UserError, 'no es de'):
            asistente.action_enviar()
        borrador = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.cliente.id, 'invoice_user_id': self.vendedora.id,
            'invoice_line_ids': [Command.create({'name': 'Mesa', 'quantity': 1, 'price_unit': 50.0})]})
        asistente.move_id = borrador
        with patch(RENDER, return_value=PDF), self.assertRaisesRegex(UserError, 'publicadas'):
            asistente.action_enviar()
        self.assertFalse(self.envios())

    def test_desde_la_ficha_un_mensaje_sin_factura(self):
        asistente = self.Asistente.with_context(default_partner_id=self.cliente.id).create({})
        self.assertFalse(asistente.move_id)
        with self.assertRaisesRegex(UserError, 'Escribe un mensaje'):
            asistente.action_enviar()
        asistente.texto = 'Hola María, soy Ana de D\'CASA. Ya llegó tu cama.'
        asistente.action_enviar()
        self.assertEqual(self.envios()[-1]['canal'], 'whatsapp_qr')
        self.assertEqual(self.env['dcasa.primer.contacto'].search([]).motivo, 'manual')

    def test_el_mensaje_lleva_el_enlace_de_google_si_la_empresa_lo_puso(self):
        self.assertNotIn('Google', self.abrir().texto)
        self.factura.company_id.dcasa_resena_google_url = 'https://g.page/r/CasaDePrueba/review'
        texto = self.abrir().texto
        self.assertIn('Déjanos tu opinión en Google: https://g.page/r/CasaDePrueba/review', texto)
        self.assertNotIn('punto', texto.lower())

    def test_quien_no_es_del_equipo_de_ventas_no_lo_usa(self):
        with self.assertRaises(AccessError):
            self.env['dcasa.whatsapp.envio'].with_user(self.interno).with_context(
                default_partner_id=self.cliente.id).create({})
