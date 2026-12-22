"""«Cédula / Pasaporte / RUC» (2026-12-22): una sola revisión para el equipo y el cliente. Aceptar lo real y raro;
rechazar solo lo que con seguridad no puede ser; sin guiones, nunca adivinar."""
from odoo.tests import BaseCase, Form, TransactionCase, tagged

from ..models import identificacion as I


@tagged('post_install', '-at_install')
class TestIdentificacion(BaseCase):

    def test_las_cedulas_de_todas_las_formas(self):
        for escrito, valor in (
                ('8-123-456', '8-123-456'), ('8-926-1601', '8-926-1601'), ('13-1-1', '13-1-1'),
                ('8 123 456', '8-123-456'), ('8.123.456', '8-123-456'), ('08-123-456', '8-123-456'),
                ('8–123–456', '8-123-456'), (' 8 - 123 - 456 ', '8-123-456'), ('8-888-8888', '8-888-8888'),
                ('E-8-74258', 'E-8-74258'), ('e-8-123456', 'E-8-123456'), ('e 8 123456', 'E-8-123456'),
                ('PE-5-687', 'PE-5-687'), ('pe 12 345', 'PE-12-345'), ('PE-4-123-456', 'PE-4-123-456'),
                ('n-19-473', 'N-19-473'), ('8-AV-12-345', '8AV-12-345'), ('10av-12-345', '10AV-12-345'),
                ('8-PI-1-22', '8PI-1-22'), ('1PI-1234-12345', '1PI-1234-12345')):
            with self.subTest(escrito=escrito):
                datos = I.revisar(escrito)
                self.assertTrue(datos['ok'], datos)
                self.assertEqual((datos['tipo'], datos['valor'], datos['aviso']), ('cedula', valor, None))
                self.assertEqual(I.revisar(escrito, 'cedula')['valor'], valor)

    def test_los_ruc_de_todas_las_generaciones_y_el_dv(self):
        for escrito, valor, dv in (
                ('155986022-2-2019', '155986022-2-2019', ''), ('155779346-2-2026 DV7', '155779346-2-2026', '7'),
                ('155779346-2-2026-DV-07', '155779346-2-2026', '07'), ('26631254-3-2020', '26631254-3-2020', ''),
                ('2588017-1-831938', '2588017-1-831938', ''), ('4789-321-1515 d.v. 85', '4789-321-1515', '85'),
                ('3-NT-3-33', '3-NT-3-33', ''), ('4nt-1-1234', '4-NT-1-1234', '')):
            with self.subTest(escrito=escrito):
                datos = I.revisar(escrito)
                self.assertEqual((datos['ok'], datos['tipo'], datos['valor'], datos['dv']), (True, 'ruc', valor, dv))
        self.assertEqual(I.revisar('8-123-456 DV 90')['tipo'], 'ruc', 'el RUC de una persona es su cédula con DV')
        self.assertEqual(I.revisar('000001-8001', 'ruc')['aviso'], 'rara', 'el RUC viejo de una finca')

    def test_los_pasaportes(self):
        for escrito, valor in (('AB123456', 'AB123456'), ('ab 123456', 'AB123456'), ('123456789', '123456789'),
                               ('C01X00T47', 'C01X00T47'), ('G-1234567', 'G1234567'), ('12DV34', '12DV34')):
            datos = I.revisar(escrito, 'pasaporte')
            self.assertEqual((datos['ok'], datos['tipo'], datos['valor']), (True, 'pasaporte', valor), escrito)
        self.assertEqual(I.revisar('AB123456')['tipo'], 'pasaporte', 'sin decir el tipo también se reconoce')
        self.assertEqual(I.revisar('AB123456', 'cedula')['codigo'], 'parece_pasaporte')
        self.assertEqual(I.revisar('8-123-456', 'pasaporte')['tipo'], 'cedula', 'con esa forma es una cédula')
        for malo in ('no', '1234', '00000', '11111', 'X' * 21, 'AB-CD-EF'):
            self.assertFalse(I.revisar(malo, 'pasaporte')['ok'], malo)

    def test_sin_guiones_no_se_adivina(self):
        for escrito in ('8123456', 'E8123456', 'PE12345', '8-123456', '61234567', '6123-4567', '8AV12345'):
            datos = I.revisar(escrito)
            self.assertEqual((datos['ok'], datos['codigo']), (False, 'sin_guiones'), escrito)

    def test_lo_que_no_puede_ser(self):
        for malo in ('', None, 5, 'N/A', '0', '-', 'no tengo', '0-00-000', '🙂', '8-123-456-789-1'):
            self.assertFalse(I.revisar(malo)['ok'], malo)

    def test_lo_que_ya_se_aceptaba_sigue_valiendo(self):
        for escrito in ('14-123-456', 'ABC-12-345', '8-12345-6', '1234567890-123456789-123456'):
            datos = I.revisar(escrito)
            self.assertTrue(datos['ok'], escrito)
            self.assertEqual(datos['aviso'], 'rara', escrito)

    def test_tapada(self):
        self.assertEqual(I.enmascarada('8-123-456'), '8-•••-456')
        self.assertEqual(I.enmascarada('AB123456'), 'AB•••56')
        for entera in ('8-123-456', 'E-8-123456', 'PE-12-345', '8AV-1-22', '155779346-2-2026', 'AB123456', '1-1-1'):
            self.assertNotIn(entera, I.enmascarada(entera))
            self.assertIn('•••', I.enmascarada(entera))


@tagged('post_install', '-at_install')
class TestIdentificacionEnLaFicha(TransactionCase):

    def test_el_formulario_la_deja_bien_escrita_y_no_bloquea(self):
        ficha = self.env['res.partner'].create({'name': 'Ana Ficha Prueba'})
        with Form(ficha) as formulario:
            formulario.vat = 'e 8 123456'
            self.assertEqual(formulario.vat, 'E-8-123456')
            formulario.vat = '155779346-2-2026 dv7'
            self.assertEqual((formulario.vat, formulario.l10n_pa_dv), ('155779346-2-2026', '7'))
            formulario.dcasa_tipo_id = 'pasaporte'
            formulario.vat = 'ab 123456'
            self.assertEqual(formulario.vat, 'AB123456')
        self.assertEqual((ficha.vat, ficha.dcasa_tipo_id), ('AB123456', 'pasaporte'))
        if hasattr(ficha, '_dcasa_etiqueta_identificacion'):
            self.assertEqual(ficha._dcasa_etiqueta_identificacion(), 'Pasaporte')

    def test_un_correo_raro_confirmado_vale_y_se_olvida_al_cambiarlo(self):
        ficha = self.env['res.partner'].create({'name': 'Ana Correo Raro', 'phone': '+507 6123-9871'})
        ficha.sudo().write({'email': 'ana@livr.com'})
        self.assertEqual(ficha._dcasa_problema_del_correo()[0], 'dedo')
        self.assertIn('correo', ficha._dcasa_faltantes(ficha))
        ficha.dcasa_correo_revisado = True
        self.assertEqual(ficha._dcasa_problema_del_correo(), (None, None))
        self.assertNotIn('correo', ficha._dcasa_faltantes(ficha))
        ficha.email = 'ana@gmail.com'
        self.assertFalse(ficha.dcasa_correo_revisado)
