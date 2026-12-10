"""La firma de la Zona (pedido de la dueña, 2026-12-10): los mensajes salían firmados por la vendedora original del
cliente (Angel, Yerling, Naylin); en la Zona firma Hillary."""
from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from .common import AHORA, ZaCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaFirmaDeLaZona(ZaCase):

    def caso_de(self, vendedora):
        p, c, le = self.cliente('Firma Prueba', '61009401', temperatura=CRM.CALIENTE, horas=30)
        le.user_id = vendedora
        return self.pasar(p, c, le, persona=self.persona)

    def test_con_la_firma_de_la_zona_firma_ella_y_no_la_vendedora_original(self):
        self.za.firma_de_la_zona = 'Hillary Medina'
        caso = self.caso_de(self.vendedora2)
        self.assertEqual(caso.vendedora_origen_id, self.vendedora2)
        self.assertEqual(caso.firma, 'Hillary')
        self.assertIn('Soy Hillary de D', caso._za_saludo())
        self.assertNotIn('Luisa', caso._za_saludo())

    def test_sin_firma_de_la_zona_firma_la_vendedora_original_como_siempre(self):
        self.za.firma_de_la_zona = False
        caso = self.caso_de(self.vendedora2)
        self.assertEqual(caso.firma, 'Luisa')

    def test_cambiar_la_firma_se_nota_enseguida(self):
        caso = self.caso_de(self.vendedora2)
        self.za.firma_de_la_zona = 'Marta'
        self.assertEqual(caso.firma, 'Marta')
        self.za.firma_de_la_zona = 'Hillary'
        self.env.invalidate_all()   # en producción cada llamada trae su propio caché
        self.assertEqual(caso.firma, 'Hillary')

    def test_la_migracion_pone_hillary_solo_si_nadie_la_puso(self):
        self.za.firma_de_la_zona = False
        self.env['dcasa.za.ajustes']._za_firma_por_omision()
        self.assertEqual(self.za.firma_de_la_zona, 'Hillary')
        self.za.firma_de_la_zona = 'Marta'
        self.env['dcasa.za.ajustes']._za_firma_por_omision()
        self.assertEqual(self.za.firma_de_la_zona, 'Marta', 'lo que alguien puso no se pisa')
