"""«Días de vigencia de las cotizaciones de la Zona» (pedido de Grok, 2026-12-11, para la campaña de Reyes): hasta hoy
las cotizaciones que arma el agente con «cotizar» salían con la vigencia de la empresa; ahora la dueña puede poner
cuántos días en los Ajustes de la Zona. De fábrica son 15 (decisión del dueño, 2026-12-12; antes vacío = los de la
empresa); 0 = como siempre, y solo cuenta para las que arma «cotizar»."""
from datetime import date, timedelta

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models.sale_origen import hoy_en_panama
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import AHORA
from .comun_agentes_za_cierre import AgenteCierreCase
from .test_cierre_comun import CierreCase

HOY = date(2026, 12, 7)   # AHORA es el lunes 7 de diciembre, 10:00 a. m. en Panamá


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestVigenciaDeLaCotizacionDeLaZona(CierreCase):

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.za.ajustes'].obtener()

    def la_de_siempre(self, partner):
        """La vigencia que le tocaría a una cotización cualquiera de la empresa (la de la tienda, una vendedora)."""
        orden = self.env['sale.order'].with_user(self.vendedora).sudo().create({'partner_id': partner.id})
        return orden.validity_date

    def test_de_fabrica_son_15_dias(self):
        """Decisión del dueño (2026-12-12): una cotización nueva de la Zona dura 15 días sin tocar ningún ajuste."""
        self.assertEqual(self.ajustes.dias_vigencia_cotizacion, 15)
        self.assertEqual(self.ajustes.vigencia_de_la_cotizacion(), HOY + timedelta(days=15))
        self.assertEqual(self.ajustes.vigencia_de_la_cotizacion(), hoy_en_panama() + timedelta(days=15))
        partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.cama, 1))
        self.assertEqual(orden.validity_date, HOY + timedelta(days=15))
        self.assertNotEqual(orden.validity_date, self.la_de_siempre(partner), 'ya no es la de la empresa')

    def test_en_cero_la_vigencia_es_la_de_siempre(self):
        self.ajustes.dias_vigencia_cotizacion = 0
        self.assertIsNone(self.ajustes.vigencia_de_la_cotizacion())
        partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.cama, 1))
        self.assertEqual(orden.validity_date, self.la_de_siempre(partner), 'la vigencia de la empresa, como antes')

    def test_con_la_cifra_puesta_la_cotizacion_nueva_dura_esos_dias(self):
        self.ajustes.dias_vigencia_cotizacion = 25
        partner, _conv, _lead, caso = self.caso_de_persona()
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama))
        orden = self.env['sale.order'].browse(datos['id'])
        self.assertEqual(orden.validity_date, HOY + timedelta(days=25))
        self.assertEqual(datos['vence'], '2027-01-01', 'la respuesta de «cotizar» lo dice')
        self.assertEqual(self.ajustes.vigencia_de_la_cotizacion(), HOY + timedelta(days=25))

    def test_cuenta_desde_hoy_de_panama_no_desde_el_dia_del_servidor(self):
        """A las 9 p. m. de Panamá el servidor (UTC) ya está en el día siguiente: manda la fecha de Panamá."""
        self.ajustes.dias_vigencia_cotizacion = 10
        _p, _c, _l, caso = self.caso_de_persona()
        with freeze_time('2026-12-08 02:30:00'):   # 9:30 p. m. del 7 de diciembre en Panamá
            self.assertEqual(hoy_en_panama(), HOY)
            orden = self.cotizada(caso, (self.cama, 1))
        self.assertEqual(orden.validity_date, HOY + timedelta(days=10))

    def test_cotizar_otra_vez_no_mueve_la_fecha_de_la_que_ya_existe(self):
        self.ajustes.dias_vigencia_cotizacion = 25
        _p, _c, _l, caso = self.caso_de_persona()
        primera = self.za.za_cotizar(caso.id, self.lineas(self.cama))
        self.ajustes.dias_vigencia_cotizacion = 40
        segunda = self.za.za_cotizar(caso.id, self.lineas((self.colchon, 2)))
        self.assertEqual(primera['id'], segunda['id'])
        orden = self.env['sale.order'].browse(segunda['id'])
        self.assertEqual(orden.validity_date, HOY + timedelta(days=25), 'solo cuenta al armarla, no al actualizarla')

    def test_no_cambia_las_cotizaciones_de_las_vendedoras_ni_de_nadie_mas(self):
        partner, _conv, _lead, caso = self.caso_de_persona()
        antes = self.la_de_siempre(partner)
        self.ajustes.dias_vigencia_cotizacion = 25
        self.assertEqual(self.la_de_siempre(partner), antes, 'una cotización de una vendedora sigue como siempre')
        propia = self.cotizada(caso, (self.cama, 1))
        self.assertNotEqual(propia.validity_date, antes)
        # La que ya existía de la tienda para ese cliente no se toca al cotizar.
        _p2, _c2, lead2, caso2 = self.caso_de_persona('Otra Cliente', '61010002')
        ajena = self.cotizacion(_p2, lead2)
        fecha_ajena = ajena.validity_date
        self.cotizada(caso2, (self.colchon, 1))
        self.assertEqual(ajena.validity_date, fecha_ajena)

    def test_quitar_la_cifra_vuelve_a_la_vigencia_de_siempre(self):
        self.ajustes.dias_vigencia_cotizacion = 25
        self.ajustes.dias_vigencia_cotizacion = 0   # «0 = los días de la empresa»
        partner, _conv, _lead, caso = self.caso_de_persona()
        self.assertEqual(self.cotizada(caso, (self.cama, 1)).validity_date, self.la_de_siempre(partner))

    def test_tope_duro_de_60_dias_y_nunca_negativo(self):
        self.ajustes.dias_vigencia_cotizacion = 60
        self.assertEqual(self.ajustes.vigencia_de_la_cotizacion(), HOY + timedelta(days=60))
        for malo in (61, 365, -1):
            with self.subTest(malo), self.assertRaisesRegex(ValidationError, '0 a 60'):
                with self.env.cr.savepoint():
                    self.ajustes.dias_vigencia_cotizacion = malo
        # Aunque alguien lo salte con SQL, la lectura vuelve a poner el tope: nunca más de 60 días.
        self.env.cr.execute('UPDATE dcasa_za_ajustes SET dias_vigencia_cotizacion = 500 WHERE id = %s',
                            [self.ajustes.id])
        self.ajustes.invalidate_recordset(['dias_vigencia_cotizacion'])
        self.assertEqual(self.ajustes.vigencia_de_la_cotizacion(), HOY + timedelta(days=60))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestVigenciaComoAgente(AgenteCierreCase):

    def test_el_agente_cotiza_con_la_vigencia_nueva_sin_ganar_permisos(self):
        """El agente de IA no puede cambiar el ajuste (es de la dueña): solo se beneficia de él al cotizar."""
        self.ajustes.dias_vigencia_cotizacion = 25
        datos = self.bien(self.agente_zona, 'cotizar', {'caso_id': self.caso.id, 'lineas': self.lineas(self.cama)})
        orden = self.env['sale.order'].browse(datos['id'])
        self.assertEqual(orden.validity_date, HOY + timedelta(days=25))
        self.assertEqual(datos['vence'], '2027-01-01')
        with self.assertRaises(AccessError):
            self.ajustes.with_user(self.agente_zona).write({'dias_vigencia_cotizacion': 1})
        self.assertEqual(self.ajustes.dias_vigencia_cotizacion, 25)

    def test_de_fabrica_el_agente_cotiza_a_15_dias(self):
        orden = self.env['sale.order'].browse(
            self.bien(self.agente_zona, 'cotizar', {'caso_id': self.caso.id, 'lineas': self.lineas(self.cama)})['id'])
        self.assertEqual(orden.validity_date, HOY + timedelta(days=15))

    def test_en_cero_el_agente_cotiza_como_siempre(self):
        self.ajustes.dias_vigencia_cotizacion = 0
        orden = self.env['sale.order'].browse(
            self.bien(self.agente_zona, 'cotizar', {'caso_id': self.caso.id, 'lineas': self.lineas(self.cama)})['id'])
        otra = self.env['sale.order'].with_user(self.vendedora).sudo().create({'partner_id': self.partner.id})
        self.assertEqual(orden.validity_date, otra.validity_date)
