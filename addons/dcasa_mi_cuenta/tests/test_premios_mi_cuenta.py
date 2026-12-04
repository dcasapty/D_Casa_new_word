"""Mi cuenta › Puntos después de «premios fáciles de canjear» (2026-12-03): «Mis premios» con el ticket del premio
pedido, los movimientos por mes (↑ Sumados / ↓ Canjeados) y la misma meta que el catálogo. Y que el catálogo, el
ticket y Mis puntos caben en el celular sin moverse de lado."""
from datetime import datetime, timedelta

import pytz

from odoo import fields
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.addons.dcasa_socios.models.premios import fecha_del_ticket
from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.tests import HttpCase, tagged

from ..models.mi_cuenta import MESES_LARGOS
from .common import MiCuentaComun
from .test_movil import ANCHO, MEDIR

PANAMA = pytz.timezone('America/Panama')


class PremiosMiCuentaComun(MiCuentaComun):

    def preparar_premios(self):
        self.preparar()
        self.Premio = self.env['dcasa.premio']
        self.Premio.search([('libre', '=', False)]).write({'active': False})
        self.barato = self.Premio.create({'name': 'Cojín de prueba', 'tipo': 'producto', 'puntos': 300})
        self.caro = self.Premio.create({'name': 'Sillón de prueba', 'tipo': 'producto', 'puntos': 4000})
        self.Movimiento = self.env['dcasa.movimiento']
        self.assertFalse(self.Movimiento.search([('partner_id', '=', self.socia.id)]), 'La socia empieza sin puntos')

    def asentar(self, tipo, puntos, cuando=None, **extra):
        extra.setdefault('motivo', 'Movimiento de prueba')
        if cuando:
            extra['ocurrido_en'] = cuando
        return self.Movimiento._asentar(self.socia, tipo, puntos, 'test', **extra)

    @staticmethod
    def titulo_del_mes(momento):
        local = pytz.utc.localize(momento).astimezone(PANAMA)
        return f'{MESES_LARGOS[local.month - 1].capitalize()} {local.year}'


@tagged('post_install', '-at_install')
class TestPremiosMiCuenta(PremiosMiCuentaComun, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_premios()
        self.authenticate(None, None)

    def test_mis_premios_ensena_el_ticket_arriba(self):
        self.asentar('ajuste', 1000)
        canje = self.env['dcasa.canje']._pedir(self.socia, self.barato)
        self.entrar()
        html = self.url_open('/mi-cuenta/puntos').text
        self.assertIn('id="mc_premios"', html)
        self.assertIn('Mis premios', html)
        self.assertIn(f'<span class="o_dcasa_mc_ticket_codigo">{canje.codigo}</span>', html)
        self.assertIn('Cojín de prueba', html)
        self.assertIn('Recógelo en la tienda.', html)
        self.assertIn(f'Muéstralo en la tienda antes del <strong>{fecha_del_ticket(canje.expira_en)}</strong>', html)
        self.assertIn(f'href="/socios/canjes/{canje.codigo}"', html, 'Lleva al ticket con el código en grande')
        self.assertIn(f'action="/socios/canjes/{canje.codigo}/cancelar"', html)
        self.assertLess(html.index('id="mc_premios"'), html.index('id="mc_saldo"'), 'Lo de la caja, arriba')

    def test_pedir_y_cancelar_desde_mi_cuenta(self):
        self.asentar('ajuste', 1000)
        self.entrar()
        pedido = self.post('/socios/canjear', premio_id=self.barato.id)
        canje = self.env['dcasa.canje'].search([('partner_id', '=', self.socia.id)])
        self.assertEqual(self.ruta(pedido), f'/socios/canjes/{canje.codigo}', 'Después de pedir, su ticket')
        self.assertIn(canje.codigo, pedido.text)
        cancelado = self.post(f'/socios/canjes/{canje.codigo}/cancelar')
        self.assertEqual(self.ruta(cancelado), '/mi-cuenta/puntos')
        self.assertIn('tus puntos volvieron', cancelado.text)
        self.assertNotIn('id="mc_premios"', cancelado.text, 'Ya no tiene premios pedidos')
        self.env.invalidate_all()
        self.assertEqual(self.socia.dcasa_saldo, 1000)

    def test_movimientos_por_mes_con_sumados_y_canjeados(self):
        ahora = fields.Datetime.now()
        este_mes = pytz.utc.localize(ahora).astimezone(PANAMA).replace(day=1, hour=12, minute=0, second=0,
                                                                        microsecond=0)
        mes_pasado = (este_mes - timedelta(days=10)).astimezone(pytz.utc).replace(tzinfo=None)
        self.asentar('compra', 2000, mes_pasado, motivo='Compra MUESTRA-1')
        usado = self.env['dcasa.canje'].sudo().create({
            'codigo': 'MESANT', 'partner_id': self.socia.id, 'premio_id': self.barato.id, 'premio_nombre': 'Cojín',
            'puntos': 300, 'estado': 'entregado', 'solicitado_en': mes_pasado, 'expira_en': mes_pasado})
        self.asentar('canje', -300, mes_pasado + timedelta(hours=1), canje_id=usado.id, motivo='Pediste: Cojín')
        self.asentar('referido', 500, motivo='Primera compra de Nora M.')
        # Este mes pide un premio y lo cancela: sus puntos vuelven y no cuenta como canjeado.
        self.env['dcasa.canje']._pedir(self.socia, self.barato)._cancelar_por_socio()
        self.entrar()
        html = ' '.join(self.url_open('/mi-cuenta/puntos').text.split())
        self.assertIn('>Movimientos</h2>', html)
        self.assertEqual(html.count('<details class="o_dcasa_mc_mes"'), 2)
        self.assertEqual(html.count('<details class="o_dcasa_mc_mes" open="open"'), 1, 'Solo el mes en curso abierto')
        actual, anterior = self.titulo_del_mes(ahora), self.titulo_del_mes(mes_pasado)
        self.assertLess(html.index(actual), html.index(anterior), 'El mes en curso primero')
        self.assertLess(html.index('<details class="o_dcasa_mc_mes" open="open"'), html.index(anterior))
        bloque_actual = html[html.index(actual):html.index(anterior)]
        self.assertIn('Sumados <strong>500</strong>', bloque_actual)
        self.assertIn('Canjeados <strong>0</strong>', bloque_actual, 'Lo cancelado ya está neto')
        self.assertIn('+300', bloque_actual, 'Pero los dos renglones del premio cancelado siguen a la vista')
        self.assertIn('-300', bloque_actual)
        bloque_anterior = html[html.index(anterior):]
        self.assertIn('Sumados <strong>2,000</strong>', bloque_anterior)
        self.assertIn('Canjeados <strong>300</strong>', bloque_anterior)
        self.assertNotIn('Descontados', html, 'Solo sale cuando hay algo descontado')
        self.assertIn(R.como_puntos(self.socia.dcasa_saldo), html)
        self.assertEqual(self.socia.dcasa_saldo, 2000 - 300 + 500, 'El saldo sigue siendo la suma del libro')

    def test_sin_movimientos_lo_dice(self):
        self.entrar()
        html = self.url_open('/mi-cuenta/puntos').text
        self.assertIn('Todavía no hay movimientos', html)
        self.assertNotIn('o_dcasa_mc_mes"', html)

    def test_la_meta_es_la_misma_del_catalogo(self):
        """La barra de «te faltan N para…» la calcula dcasa_socios: Mi cuenta y el catálogo dicen lo mismo."""
        self.asentar('ajuste', 1000)
        meta = self.Premio._dcasa_meta(self.socia._dcasa_saldo_canjeable())
        self.assertEqual(meta['siguiente'], {'premio': 'Sillón de prueba', 'puntos': 4000, 'faltan': 3000,
                                             'porcentaje': 25})
        puntos = self.env['dcasa.mi.cuenta']._mc_puntos(self.socia)
        self.assertEqual(puntos['siguiente'], {'premio': 'Sillón de prueba', 'faltan': '3,000', 'porcentaje': 25})
        self.assertEqual(puntos['alcanza'], meta['alcanza'])
        self.assertEqual(puntos['premios'], 2)
        self.entrar()
        mi_cuenta = ' '.join(self.url_open('/mi-cuenta/puntos').text.split())
        catalogo = ' '.join(self.url_open('/socios/premios').text.split())
        self.assertIn('Te faltan <strong>3,000</strong> puntos para Sillón de prueba.', mi_cuenta)
        self.assertIn('Te faltan <strong>3,000</strong> puntos para <strong>Sillón de prueba</strong>.', catalogo)
        self.assertIn('value="25"', mi_cuenta)
        self.assertIn('value="25"', catalogo)
        # Con puntos de misiones y sin compras con puntos, las dos miden con lo que puede USAR.
        self.asentar('mision', 5000, mision='registro', motivo='Misión: registrarte en el programa')
        self.assertEqual(self.env['dcasa.mi.cuenta']._mc_puntos(self.socia)['siguiente']['faltan'], '3,000')
        self.assertIn('Te faltan <strong>3,000</strong>', self.url_open('/socios/premios').text)


@tagged('post_install', '-at_install')
class TestPremiosEnElCelular(PremiosMiCuentaComun, ChromeMovilCase):
    """A 390 px: el catálogo (con candados y un premio pedido), el ticket y Mis puntos con sus meses."""

    sesion_extra = None

    def setUp(self):
        super().setUp()
        self.preparar_premios()
        self.Premio.create({'name': 'Juego de sábanas de prueba con un nombre bien largo', 'tipo': 'producto',
                            'puntos': 900, 'stock_limitado': True, 'stock': 2, 'descripcion': 'Recógelo en la tienda.'})
        self.Premio.create({'name': 'Descuento de prueba', 'tipo': 'descuento', 'valor': 100,
                            'puntos': 10000 * 100})
        hace_un_mes = datetime.now() - timedelta(days=35)
        self.asentar('compra', 123456, hace_un_mes, motivo='Compra con un número de factura larguísimo FACT/2026/00123')
        self.asentar('ajuste', -50, hace_un_mes, motivo='Corrección de Gerencia')
        self.canje = self.env['dcasa.canje']._pedir(self.socia, self.barato)
        self.sesion_extra = {'id': self.socia.id, 'huella': self.socia._dcasa_huella_pin(self.socia)}

    def authenticate(self, user, password, **kwargs):
        if user is None and self.sesion_extra and 'session_extra' not in kwargs:
            kwargs['session_extra'] = {'dcasa_socio': dict(self.sesion_extra)}
        return super().authenticate(user, password, **kwargs)

    def test_el_catalogo_el_ticket_y_mis_puntos_caben_en_el_celular(self):
        for ruta in ('/socios/premios', f'/socios/canjes/{self.canje.codigo}', '/mi-cuenta/puntos'):
            with self.subTest(ruta=ruta), self._chrome_movil(ANCHO) as browser:
                browser.navigate_to(self.base_url() + ruta, wait_stop=True)
                self.assertTrue(browser._wait_ready(), f'{ruta} no terminó de cargar')
                medida = self._evaluar(browser, MEDIR)
                self.assertGreater(len(medida['anchos']), 1, f'{ruta}: la página se recorrió')
                for y, cliente, desplazable in medida['anchos']:
                    self.assertEqual(cliente, ANCHO, f'{ruta} y={y}: el ancho de la pantalla cambió')
                    self.assertLessEqual(desplazable, cliente + 1,
                                         f'{ruta} y={y}: la página mide {desplazable}px y la pantalla {cliente}px')
                self.assertEqual(medida['h1'], 1, f'{ruta}: un solo h1')
