"""La guardia de salida y los precios con ITBMS de la cotización del caso (2026-12-14).

``_precios_permitidos`` solo dejaba el total, el subtotal y, de cada línea, el precio de lista y el subtotal: la guardia
borraba el total con ITBMS de una línea, el unitario con ITBMS (y descuento) y el ITBMS de la orden, que son precios
legítimos de SU cotización. Y cuando la guardia quitaba algo, quien envió no se enteraba (solo quedaba en el libro):
ahora ``za_enviar`` lo dice en ``aviso_guardia``.

La guardia de aquí es una imitación mínima de la de Juan: borra todo «$1,234.00» que Odoo no le declaró en
``precios_ok``.
"""
import re

from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase

RE_MONTO = re.compile(r'\$\d[\d,]*\.\d{2}')


def guardia_de_precios(texto, canal='whatsapp_qr', precios_ok=None, **_kw):
    """Quita los montos que Odoo no respalda (como hace la guardia del Worker) y dice qué quitó."""
    permitidos = set(precios_ok or [])
    quitado = [m for m in RE_MONTO.findall(texto) if m not in permitidos]
    limpio = texto
    for monto in quitado:
        limpio = limpio.replace(monto, '')
    return {'ok': True, 'texto': ' '.join(limpio.split()), 'quitado': quitado,
            'avisos': ['un precio que no es de su cotización'] if quitado else [], 'causa': None}


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestGuardiaPreciosConItbms(CierreCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Un ITBMS propio (7 %), para no depender de la tasa de la empresa de prueba.
        cls.itbms7 = cls.env['account.tax'].create({
            'name': 'ITBMS 7 % (prueba guardia)', 'amount': 7.0, 'amount_type': 'percent', 'type_tax_use': 'sale',
            'company_id': cls.empresa.id})
        cls.cama.taxes_id = [(6, 0, cls.itbms7.ids)]

    def setUp(self):
        super().setUp()
        self.guardia.side_effect = guardia_de_precios

    def caso_con_cotizacion(self, nombre, celular):
        _p, _c, _l, caso = self.caso_de_persona(nombre, celular)
        self.tope(10.0)
        orden = self.cotizada(caso, (self.cama, 2), descuento=5.0)
        caso.invalidate_recordset()
        self.assertEqual(caso.cotizacion_id, orden)
        return caso, orden, orden.order_line.filtered(lambda lin: not lin.display_type)[:1]

    def test_los_montos_con_itbms_de_la_cotizacion_estan_permitidos(self):
        caso, orden, linea = self.caso_con_cotizacion('Guardia Itbms', '61099001')
        self.assertGreater(orden.amount_tax, 0)
        permitidos = caso._precios_permitidos()
        for valor in (linea.price_total, linea.price_reduce_taxinc, orden.amount_tax,
                      orden.amount_total, orden.amount_untaxed, linea.price_unit, linea.price_subtotal):
            self.assertIn(f'${valor:,.2f}', permitidos)

    def test_el_total_con_itbms_de_la_linea_ya_no_se_borra(self):
        caso, orden, linea = self.caso_con_cotizacion('Guardia Linea', '61099002')
        total_linea = f'${linea.price_total:,.2f}'
        unitario = f'${linea.price_reduce_taxinc:,.2f}'
        itbms = f'${orden.amount_tax:,.2f}'
        texto = f'Las 2 camas te quedan en {total_linea} con ITBMS ({unitario} cada una, ITBMS {itbms}).'
        resultado = self.za.za_enviar(caso.id, texto)
        enviado = self.envios()[-1]['texto']
        for monto in (total_linea, unitario, itbms):
            self.assertIn(monto, enviado)
        self.assertIsNone(resultado['aviso_guardia'], 'no se quitó nada: no hay aviso')

    def test_un_monto_inventado_si_se_borra_y_se_avisa_en_la_respuesta(self):
        caso, _orden, linea = self.caso_con_cotizacion('Guardia Inventa', '61099003')
        total_linea = f'${linea.price_total:,.2f}'
        resultado = self.za.za_enviar(caso.id, f'Te queda en {total_linea} con ITBMS, y la mesa en $777.77.')
        enviado = self.envios()[-1]['texto']
        self.assertIn(total_linea, enviado)
        self.assertNotIn('$777.77', enviado)
        self.assertIn('guardia de salida quitó', resultado['aviso_guardia'])
        self.assertIn('un precio que no es de su cotización', resultado['aviso_guardia'])
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'nota'),
                                            ('detalle', 'ilike', 'guardia de salida quitó')]))
