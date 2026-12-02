"""Misión «dejar una reseña» (puntos.json, versión 6; la dueña, 2026-12-02).

Se paga UNA vez por socio cuando Gerencia PUBLICA una opinión suya de dcasapty.com, sean las estrellas que sean. No al
escribirla, no si no se publica, nunca dos veces aunque publique varias, y nada a un socio suspendido. Una falla de las
misiones nunca frena la publicación. Las reseñas de Google no dan puntos (Google lo prohíbe): ni siquiera viven aquí.
"""
import os
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.addons.dcasa_socios.models.misiones import PARAM_DESDE
from odoo.tests import TransactionCase, tagged

from .test_resenas import ResenasComun


@tagged('post_install', '-at_install')
class TestMisionResena(ResenasComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_resenas()

    def setUp(self):
        super().setUp()
        self.startPatcher(patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'}))
        # Lucía ya es socia (con PIN), pero entró antes de las misiones: aquí solo cuenta la reseña.
        self.lucia._dcasa_asegurar_ficha()
        self.lucia._dcasa_guardar_pin('482915')
        # La mesa se termina de pagar: así tiene dos productos de los que opinar.
        self.pagar(self.a_medias, self.a_medias.amount_residual)
        self.puntos = R.cargar_reglas()['misiones']['resena']['puntos']

    def de_resena(self, partner=None):
        return self.env['dcasa.movimiento'].search([('partner_id', '=', (partner or self.lucia).id),
                                                    ('tipo', '=', 'mision'), ('mision', '=', 'resena')])

    def test_se_paga_al_publicar_no_al_escribir(self):
        resena = self.opinar(estrellas=1, texto='No me gustó el color.')
        self.assertFalse(self.de_resena(), 'Escribirla no paga')
        resena.with_user(self.gerente).action_aprobar()
        (asiento,) = self.de_resena()
        self.assertEqual((asiento.puntos, asiento.autor, asiento.motivo),
                         (self.puntos, self.gerente.login, 'Misión: dejar una reseña'))

    def test_una_sola_vez_aunque_publique_varias(self):
        primera = self.opinar()
        segunda = self.opinar(producto=self.mesa, estrellas=4)
        primera.with_user(self.gerente).action_aprobar()
        segunda.with_user(self.gerente).action_aprobar()
        primera.with_user(self.gerente).action_rechazar()
        primera.with_user(self.gerente).action_aprobar()
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertEqual(len(self.de_resena()), 1)

    def test_no_publicada_no_paga(self):
        resena = self.opinar()
        resena.with_user(self.gerente).action_rechazar()
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertFalse(self.de_resena())

    def test_socio_suspendido_no_gana_nada(self):
        self.lucia.write({'dcasa_socio_estado': 'suspendido'})
        self.opinar().with_user(self.gerente).action_aprobar()
        self.assertFalse(self.de_resena())

    def test_quien_no_entro_al_programa_cobra_al_entrar(self):
        self.lucia.sudo().write({'dcasa_pin_hash': False, 'dcasa_pin_cambiado_en': False})
        self.opinar().with_user(self.gerente).action_aprobar()
        self.assertFalse(self.de_resena(), 'Sin PIN no es socio todavía')
        self.lucia._dcasa_guardar_pin('482915')
        self.lucia._dcasa_revisar_misiones('socio')
        self.assertEqual(len(self.de_resena()), 1)

    def test_una_publicada_antes_de_las_misiones_no_cuenta(self):
        """No es retroactiva: una opinión que ya estaba publicada cuando llegaron las misiones no paga."""
        self.env['ir.config_parameter'].sudo().set_param(
            PARAM_DESDE, fields.Datetime.to_string(fields.Datetime.now() + timedelta(days=1)))
        self.opinar().with_user(self.gerente).action_aprobar()
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertFalse(self.de_resena())
        self.assertNotIn('resena', self.lucia._dcasa_misiones_cumplidas(self.lucia._dcasa_misiones_desde()))

    def test_una_falla_de_las_misiones_no_frena_la_publicacion(self):
        resena = self.opinar()
        Partner = type(self.env['res.partner'])
        with patch.object(Partner, '_dcasa_pagar_misiones', side_effect=RuntimeError('fallo de misiones')), \
                self.assertLogs('odoo.addons.dcasa_socios.models.misiones', 'ERROR'):
            resena.with_user(self.gerente).action_aprobar()
        self.assertEqual(resena.estado, 'aprobada', 'Se publicó igual')
        self.assertFalse(self.de_resena())
        self.env['res.partner']._dcasa_cron_misiones()
        self.assertEqual(len(self.de_resena()), 1, 'El reloj la paga después')

    def test_en_null_no_se_paga(self):
        reglas = R.cargar_reglas()
        reglas['misiones']['resena']['puntos'] = None
        with patch('odoo.addons.dcasa_socios.models.reglas.cargar_reglas', return_value=reglas):
            self.opinar().with_user(self.gerente).action_aprobar()
            self.env['res.partner']._dcasa_cron_misiones()
        self.assertFalse(self.de_resena())
