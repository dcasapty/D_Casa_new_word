"""El plazo de la entrega a domicilio en la compra web (tanda 5, decisión de la dueña, 2026-12-11).

«El cliente debe saber SIEMPRE que su pedido sale en máximo 1 o 2 días y que el equipo de ventas lo contactará para
coordinar la entrega.» Se prueba:

* el texto de fábrica es la frase de la dueña, sin ninguna otra cifra, y vacío = no se muestra (ajuste del sitio);
* solo con entrega **a domicilio** y solo en una compra de la tienda web (nunca «Retiro en tienda», ni sin método);
* las páginas de verdad (HTTP): el paso de entrega, el pago y la confirmación; y cuando el ajuste está vacío, ninguna;
* el correo de confirmación del pedido (renderizado), en todos los idiomas y sin repetirse;
* que un fallo nunca lanza un error (lo lee el correo que Odoo arma al confirmar un pago);
* el ancho de pantalla de un celular (360 y 390 px: el recuadro se ve entero, sin deslizar de lado);
* la marca: sin amarillo, sin degradados ni sombras y con el contraste de siempre.
"""
import base64
import importlib.util
import os
import re
from pathlib import Path
from unittest.mock import patch

from psycopg2.extras import Json

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from odoo.tools.misc import file_path

from ..models.plazo_entrega import (
    ANCLA_EN_CORREO,
    MARCA_EN_CORREO,
    PLANTILLA_CONFIRMACION,
    PLAZO_DE_FABRICA,
    plazo_en_correo,
)
from .chrome_movil import ChromeMovilCase
from .test_pago_celular import AGREGAR_AL_CARRITO
from .test_pago_contraste import BLANCO, contraste, tokens
from .test_pago_visual import CLAVE, CORREO, PagoVisualComun, PagoVisualDatos

LOGGER = 'odoo.addons.website_dcasa.models.plazo_entrega'
FRASE_MAXIMO = 'máximo 1 o 2 días, según la demanda'
FRASE_EQUIPO = 'Nuestro equipo de ventas te contactará para coordinar la entrega.'
SCSS = Path(__file__).resolve().parent.parent / 'static' / 'src' / 'scss' / 'plazo_entrega.scss'


def sin_flete(prueba):
    """Estas pruebas miran el plazo de una entrega a domicilio SIN flete. Con dcasa_ubicacion instalado, la compra web a
    domicilio sin precio de la tabla lleva el flete y entonces no sale la frase genérica del plazo (2026-12-14): aquí se
    apaga el flete para seguir probando el plazo solo. Sin dcasa_ubicacion no hace nada."""
    pedido = type(prueba.env['sale.order'])
    if hasattr(pedido, '_dcasa_flete_estado'):
        prueba.startPatcher(patch.object(pedido, '_dcasa_flete_estado', return_value=''))


class PlazoDatos:
    """Un sitio con las dos entregas de D'CASA y un mueble que se entrega (producto físico, no servicio)."""

    def setUp(self):
        super().setUp()
        sin_flete(self)

    @classmethod
    def preparar_plazo(cls):
        cls.website = cls.env.ref('website.default_website')
        cls.env['website']._dcasa_entregas()
        Carrier = cls.env['delivery.carrier'].sudo()
        cls.domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], limit=1)
        cls.retiro = Carrier.search([('dcasa_por_cotizar', '=', False), ('is_published', '=', True),
                                     ('delivery_type', '=', 'fixed')], limit=1)
        cls.mueble = cls.env['product.product'].create({
            'name': 'MUEBLE DE PRUEBA DEL PLAZO', 'type': 'consu', 'list_price': 100.0, 'is_published': True,
            'sale_ok': True})
        cls.cliente_orden = cls.env['res.partner'].create({'name': 'CLIENTE DEL PLAZO'})

    def poner_plazo(self, texto):
        self.website.sudo().dcasa_plazo_entrega = texto

    def orden_web(self, carrier=None, web=True, cliente=None):
        orden = self.env['sale.order'].create({
            'partner_id': (cliente or self.cliente_orden).id,
            'website_id': self.website.id if web else False,
            'order_line': [Command.create({'product_id': self.mueble.id, 'product_uom_qty': 1})]})
        if carrier:
            orden._set_delivery_method(carrier)
        return orden


@tagged('post_install', '-at_install')
class TestTextoYAjuste(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()

    def test_hay_domicilio_y_retiro_en_la_tienda(self):
        self.assertTrue(self.domicilio and self.retiro and self.domicilio != self.retiro)

    def test_de_fabrica_es_la_frase_de_la_duena_y_sin_otras_cifras(self):
        self.assertEqual(PLAZO_DE_FABRICA, f'Tu pedido sale en {FRASE_MAXIMO}. {FRASE_EQUIPO}')
        self.assertEqual(self.website._dcasa_plazo_texto(), PLAZO_DE_FABRICA, 'el sitio nace con la frase de fábrica')
        self.assertEqual(re.findall(r'\d+', PLAZO_DE_FABRICA), ['1', '2'], 'no hay más cifras que las de la dueña')
        self.assertNotIn('$', PLAZO_DE_FABRICA)
        self.assertNotRegex(PLAZO_DE_FABRICA, r'(?i)remate|corre|¡¡')
        self.assertIn('te contactará', PLAZO_DE_FABRICA, 'tuteo')

    def test_el_ajuste_se_edita_en_ajustes_del_sitio(self):
        ajustes = self.env['res.config.settings'].create({'website_id': self.website.id})
        self.assertEqual(ajustes.dcasa_plazo_entrega, PLAZO_DE_FABRICA)
        ajustes.dcasa_plazo_entrega = 'Tu mueble sale en 2 días.'
        ajustes.set_values()
        self.assertEqual(self.website.dcasa_plazo_entrega, 'Tu mueble sale en 2 días.')
        self.assertEqual(self.website._dcasa_plazo_texto(), 'Tu mueble sale en 2 días.')

    def test_vacio_se_queda_vacio_y_no_vuelve_la_frase_de_fabrica(self):
        """Vacío = no se muestra. Un parámetro del sistema vacío se borra solo y volvería la frase: por eso es un
        campo del sitio."""
        ajustes = self.env['res.config.settings'].create({'website_id': self.website.id})
        ajustes.dcasa_plazo_entrega = ''
        ajustes.set_values()
        self.env.invalidate_all()
        self.assertFalse(self.website.dcasa_plazo_entrega)
        self.assertEqual(self.website._dcasa_plazo_texto(), '')
        otra = self.env['res.config.settings'].create({'website_id': self.website.id})
        self.assertFalse(otra.dcasa_plazo_entrega, 'al abrir Ajustes otra vez sigue vacío')
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_plazo_entrega_texto(), '')

    def test_solo_espacios_cuenta_como_vacio(self):
        self.poner_plazo('   \n  ')
        self.assertEqual(self.website._dcasa_plazo_texto(), '')
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_plazo_entrega_texto(), '')


@tagged('post_install', '-at_install')
class TestSoloADomicilio(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()

    def test_que_metodos_son_domicilio(self):
        self.assertTrue(self.domicilio._dcasa_es_domicilio())
        self.assertFalse(self.retiro._dcasa_es_domicilio(), '«Retiro en tienda» nunca')
        Carrier = self.env['delivery.carrier'].sudo()
        producto = self.domicilio.product_id
        flete = Carrier.create({'name': 'Flete al interior', 'delivery_type': 'fixed', 'product_id': producto.id})
        otro_retiro = Carrier.create({'name': 'Retiro en bodega', 'delivery_type': 'fixed', 'product_id': producto.id})
        self.assertTrue(flete._dcasa_es_domicilio(), 'otro método que lleva el pedido cuenta como domicilio')
        self.assertFalse(otro_retiro._dcasa_es_domicilio(), 'un nombre que empieza por «Retiro» es retiro')
        if 'dcasa_es_retiro' in Carrier._fields:
            marcado = Carrier.create({'name': 'Pasa a buscarlo', 'delivery_type': 'fixed',
                                      'product_id': producto.id, 'dcasa_es_retiro': True})
            self.assertFalse(marcado._dcasa_es_domicilio(), 'marcado «Es retiro en la tienda» (Bodega)')

    def test_domicilio_dice_el_plazo(self):
        orden = self.orden_web(self.domicilio)
        self.assertEqual(orden._dcasa_plazo_entrega_texto(), PLAZO_DE_FABRICA)

    def test_retiro_en_tienda_no_dice_nada(self):
        self.assertEqual(self.orden_web(self.retiro)._dcasa_plazo_entrega_texto(), '')

    def test_sin_metodo_de_entrega_no_dice_nada(self):
        self.assertFalse(self.orden_web()._dcasa_plazo_entrega_texto())

    def test_una_venta_que_no_es_de_la_web_no_lo_dice(self):
        """Las vendedoras coordinan por llamada: el plazo es de la compra web."""
        self.assertEqual(self.orden_web(self.domicilio, web=False)._dcasa_plazo_entrega_texto(), '')

    def test_usa_el_texto_del_sitio_de_la_orden(self):
        self.poner_plazo('Te lo llevamos pronto.')
        self.assertEqual(self.orden_web(self.domicilio)._dcasa_plazo_entrega_texto(), 'Te lo llevamos pronto.')

    def test_un_fallo_nunca_lanza_un_error(self):
        orden = self.orden_web(self.domicilio)
        with patch.object(type(self.website), '_dcasa_plazo_texto', side_effect=ValueError('prueba')), \
                mute_logger(LOGGER):
            self.assertEqual(orden._dcasa_plazo_entrega_texto(), '')
        with mute_logger(LOGGER):
            self.assertEqual(self.env['sale.order']._dcasa_plazo_entrega_texto(), '', 'sin orden (o varias) tampoco')
            self.assertEqual((orden + self.orden_web(self.domicilio))._dcasa_plazo_entrega_texto(), '')


@tagged('post_install', '-at_install')
class TestCorreoDeConfirmacion(PlazoDatos, TransactionCase):
    """El correo «Pedido: confirmación» de Odoo. (Sale solo cuando la dueña autoriza los correos automáticos de Odoo,
    docs/CORREO.md: aquí se comprueba lo que diría.)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()
        cls.plantilla = cls.env.ref(PLANTILLA_CONFIRMACION)
        cls.cliente = cls.env['res.partner'].create({'name': 'CLIENTE DEL CORREO', 'email': 'plazo.correo@example.com'})

    def cuerpo(self, orden):
        return str(self.plantilla._render_field('body_html', orden.ids)[orden.id])

    def test_la_plantilla_trae_el_bloque_en_todos_los_idiomas(self):
        self.env.cr.execute('SELECT body_html FROM mail_template WHERE id = %s', [self.plantilla.id])
        cuerpos = self.env.cr.fetchone()[0]
        self.assertTrue(cuerpos)
        for idioma, cuerpo in cuerpos.items():
            with self.subTest(idioma=idioma):
                self.assertEqual(cuerpo.count(MARCA_EN_CORREO), 1, 'el bloque está una sola vez')
                self.assertLess(cuerpo.index(MARCA_EN_CORREO), ANCLA_EN_CORREO.search(cuerpo).start(),
                                'va antes de los documentos adicionales')

    def test_con_domicilio_el_correo_dice_el_plazo(self):
        orden = self.orden_web(self.domicilio, cliente=self.cliente)
        cuerpo = self.cuerpo(orden)
        self.assertIn(FRASE_MAXIMO, cuerpo)
        self.assertIn(FRASE_EQUIPO, cuerpo)
        self.assertEqual(cuerpo.count(FRASE_MAXIMO), 1)

    def test_con_retiro_o_sin_texto_el_correo_sale_como_siempre(self):
        retiro = self.orden_web(self.retiro, cliente=self.cliente)
        self.assertNotIn(FRASE_MAXIMO, self.cuerpo(retiro))
        domicilio = self.orden_web(self.domicilio, cliente=self.cliente)
        self.poner_plazo('')
        sin_texto = self.cuerpo(domicilio)
        self.assertNotIn('máximo', sin_texto)
        self.assertNotIn('o_dcasa', sin_texto)
        self.assertIn(domicilio.name, sin_texto, 'el resto del correo sigue ahí')

    def test_el_texto_del_ajuste_va_escapado(self):
        self.poner_plazo('Sale <script>alert(1)</script> pronto')
        cuerpo = self.cuerpo(self.orden_web(self.domicilio, cliente=self.cliente))
        self.assertNotIn('<script>alert(1)</script>', cuerpo)
        self.assertIn('&lt;script&gt;', cuerpo)

    def test_agregar_el_bloque_se_puede_repetir_y_respeta_lo_reescrito(self):
        self.assertFalse(plazo_en_correo(self.env), 'ya estaba: la segunda vez no cambia nada')
        # Una plantilla reescrita a mano (sin el ancla de Odoo) no se toca.
        self.env.cr.execute("UPDATE mail_template SET body_html = %s WHERE id = %s",
                            ['{"en_US": "<p>Hola, escrito a mano</p>"}', self.plantilla.id])
        self.plantilla.invalidate_recordset(['body_html'])
        self.assertFalse(plazo_en_correo(self.env))
        self.env.cr.execute('SELECT body_html FROM mail_template WHERE id = %s', [self.plantilla.id])
        self.assertEqual(self.env.cr.fetchone()[0], {'en_US': '<p>Hola, escrito a mano</p>'})

    def test_el_bloque_vuelve_a_ponerse_igual(self):
        """Quita el bloque a mano y vuelve a ponerlo: queda igual que la primera vez."""
        self.env.cr.execute('SELECT body_html FROM mail_template WHERE id = %s', [self.plantilla.id])
        con_bloque = self.env.cr.fetchone()[0]
        sin_bloque = {idioma: re.sub(r'<t t-set="dcasa_plazo".*?<br/></t>\n\s*', '', cuerpo, flags=re.S)
                      for idioma, cuerpo in con_bloque.items()}
        self.assertNotEqual(sin_bloque, con_bloque)
        self.assertTrue(all(MARCA_EN_CORREO not in c for c in sin_bloque.values()))
        self.env.cr.execute('UPDATE mail_template SET body_html = %s WHERE id = %s',
                            [Json(sin_bloque), self.plantilla.id])
        self.plantilla.invalidate_recordset(['body_html'])
        self.assertEqual(plazo_en_correo(self.env), self.plantilla)
        self.env.cr.execute('SELECT body_html FROM mail_template WHERE id = %s', [self.plantilla.id])
        self.assertEqual(self.env.cr.fetchone()[0], con_bloque)


@tagged('post_install', '-at_install')
class TestMigracion(TransactionCase):

    def test_la_migracion_da_el_texto_de_fabrica_solo_a_los_sitios_sin_estrenar(self):
        spec = importlib.util.spec_from_file_location(
            'mig_plazo', file_path('website_dcasa/migrations/19.0.1.19.0/post-migrate.py'))
        migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migracion)
        sitio = self.env.ref('website.default_website')
        otro = self.env['website'].create({'name': 'Otro sitio de prueba'})
        self.env.cr.execute('UPDATE website SET dcasa_plazo_entrega = NULL WHERE id = %s', [sitio.id])
        self.env.cr.execute("UPDATE website SET dcasa_plazo_entrega = 'Lo que ya escribió Gerencia' WHERE id = %s",
                            [otro.id])
        migracion.migrate(self.env.cr, '19.0.1.18.2')
        self.env.invalidate_all()
        self.assertEqual(sitio.dcasa_plazo_entrega, PLAZO_DE_FABRICA)
        self.assertEqual(otro.dcasa_plazo_entrega, 'Lo que ya escribió Gerencia', 'no pisa un texto ya escrito')


@tagged('post_install', '-at_install')
class TestMarcaYContraste(TransactionCase):

    def test_el_recuadro_cumple_la_marca_y_el_contraste(self):
        c = tokens()
        codigo = SCSS.read_text()
        sin_comentarios = re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', codigo, flags=re.S))
        self.assertNotIn('FED00F', sin_comentarios.upper(), 'el amarillo nunca toca el blanco: aquí no se usa')
        for prohibido in ('gradient', 'box-shadow', 'text-shadow', 'drop-shadow'):
            self.assertNotIn(prohibido, sin_comentarios, 'sistema plano')
        for nombre, texto, fondo in (
                ('tinta sobre el recuadro', c['pago-tinta'], c['pago-suave']),
                ('título navy sobre el recuadro', c['pago-navy'], c['pago-suave']),
                ('tinta sobre blanco (línea del paso de entrega)', c['pago-tinta'], BLANCO)):
            with self.subTest(par=nombre):
                self.assertGreaterEqual(contraste(texto, fondo), 4.5, nombre)
        self.assertGreaterEqual(contraste(c['pago-azul'], c['pago-suave']), 3.0, 'el camión azul sobre el recuadro')


class PlazoEnLaTienda(PlazoDatos, PagoVisualDatos):
    """Mezcla: el cliente del portal del pago y un mueble que se entrega."""

    @classmethod
    def preparar_tienda(cls):
        """Después de ``preparar_pago`` (el cliente del portal): el mueble y las entregas."""
        cls.preparar_plazo()
        cls.env.ref('payment.payment_provider_transfer').sudo().write({'state': 'enabled', 'is_published': True})

    def llenar_el_carrito(self, entrar=True):
        if entrar:
            self.authenticate(CORREO, CLAVE)
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.mueble.product_tmpl_id.id, 'product_id': self.mueble.id, 'quantity': 1})
        orden = self.env['sale.order'].search(
            [('partner_id', '=', self.cliente.id), ('website_id', '=', self.website.id)], order='id desc', limit=1)
        self.assertTrue(orden, 'la tienda armó el carrito')
        return orden

    def elegir_entrega(self, carrier):
        self.env.flush_all()
        self.url_open('/shop/checkout')       # la tienda guarda en la sesión cuál es el pedido actual
        self.make_jsonrpc_request('/shop/set_delivery_method', {'dm_id': carrier.id})
        self.env.invalidate_all()

    def pagar_con_yappy_sin_mirar(self, orden):
        """Como el cliente: elige Yappy y paga (queda pendiente). Después, ``/shop/payment/validate`` lo lleva a la
        confirmación."""
        self.env.flush_all()
        proveedor = self.env['payment.provider'].search([('name', '=', 'Yappy'), ('code', '=', 'custom')], limit=1)
        self.assertTrue(proveedor, 'Yappy lo deja la configuración de la tienda')
        self.make_jsonrpc_request(f'/shop/payment/transaction/{orden.id}', {
            'access_token': orden._portal_ensure_token(), 'provider_id': proveedor.id,
            'payment_method_id': proveedor.payment_method_ids[:1].id, 'token_id': None,
            'flow': 'redirect', 'tokenization_requested': False, 'landing_route': '/shop/payment/validate',
            'is_validation': False})
        transaccion = self.env['payment.transaction'].search(
            [('sale_order_ids', 'in', orden.ids)], order='id desc', limit=1)
        self.env.flush_all()
        respuesta = self.url_open('/payment/custom/process', data={'reference': transaccion.reference},
                                  allow_redirects=False)
        self.assertEqual(respuesta.status_code, 303)
        self.env.invalidate_all()


@tagged('post_install', '-at_install')
class TestEnLasPaginas(PlazoEnLaTienda, PagoVisualComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_tienda()

    def setUp(self):
        super().setUp()
        self.orden = self.llenar_el_carrito()

    @staticmethod
    def _con_clase_aqui(nodo, clase, etiqueta):
        """Los descendientes de ``nodo`` con EXACTAMENTE esa clase (un XPath relativo: ``//`` buscaría en todo el
        documento)."""
        return nodo.xpath(f'.//{etiqueta}[contains(concat(" ", normalize-space(@class), " "), " {clase} ")]')

    def plazos(self, arbol):
        return self._con_clase_aqui(arbol, 'o_dcasa_plazo', 'div')

    def lineas(self, arbol):
        return self._con_clase_aqui(arbol, 'o_dcasa_plazo_linea', 'p')

    # --- El paso de entrega (/shop/checkout) ------------------------------------------------------------------

    def _con_las_dos_entregas_web(self):
        """¿Está dcasa_ubicacion (las dos entregas de la tienda web: a domicilio y Ferguson)?"""
        return 'dcasa_ferguson' in self.env['delivery.carrier']._fields

    def test_el_paso_de_entrega_lo_dice_solo_bajo_entrega_a_domicilio(self):
        _url, _texto, arbol = self.pagina('/shop/checkout')
        opciones = arbol.xpath('//li[@name="o_delivery_method"]')
        self.assertGreaterEqual(len(opciones), 2, 'retiro y domicilio')
        con_plazo = [self.texto(o) for o in opciones if self.lineas(o)]
        sin_plazo = [self.texto(o) for o in opciones if not self.lineas(o)]
        if self._con_las_dos_entregas_web():
            # dcasa_ubicacion: bajo «Te lo llevamos a tu casa» va la hora de corte de las 12 m. en lugar de esta frase
            # (se contradecían); lo prueba dcasa_ubicacion (test_flete). El pago y la confirmación la siguen diciendo.
            self.assertEqual(con_plazo, [])
            self.assertTrue(any('Te lo llevamos a tu casa' in o for o in sin_plazo), sin_plazo)
            self.assertTrue(all(FRASE_MAXIMO not in o for o in sin_plazo))
            return
        self.assertEqual(len(con_plazo), 1, f'solo una opción lo dice: {con_plazo}')
        self.assertIn('Entrega a domicilio', con_plazo[0])
        self.assertIn(FRASE_MAXIMO, con_plazo[0])
        self.assertIn(FRASE_EQUIPO, con_plazo[0])
        self.assertTrue(any('Retiro en tienda' in o for o in sin_plazo), 'el retiro en tienda no lo lleva')
        self.assertTrue(all(FRASE_MAXIMO not in o for o in sin_plazo))

    def test_el_paso_de_entrega_vacio_no_dice_nada(self):
        self.poner_plazo('')
        _url, texto, arbol = self.pagina('/shop/checkout')
        self.assertFalse(self.lineas(arbol))
        self.assertNotIn('máximo 1 o 2', texto)

    def test_la_lista_que_se_pide_por_rpc_tambien_lo_lleva(self):
        """Al cambiar la dirección, la tienda vuelve a pedir la lista de entregas (``/shop/delivery_methods``)."""
        self.env.flush_all()
        self.url_open('/shop/checkout')
        lista = self.make_jsonrpc_request('/shop/delivery_methods', {})
        if self._con_las_dos_entregas_web():
            self.assertIn('Te lo llevamos a tu casa', lista, 'la lista de nuevo, con la opción a domicilio')
            self.assertEqual(lista.count('o_dcasa_plazo_linea'), 0, 'ahí va la hora de corte (dcasa_ubicacion)')
            return
        self.assertIn(FRASE_MAXIMO, lista)
        self.assertEqual(lista.count('o_dcasa_plazo_linea'), 1)

    # --- El pago (/shop/payment) -----------------------------------------------------------------------------

    def test_el_pago_con_domicilio_dice_el_plazo_antes_de_elegir_como_pagar(self):
        self.elegir_entrega(self.domicilio)
        _url, texto, arbol = self.pagina('/shop/payment')
        cajas = self.plazos(arbol)
        self.assertEqual(len(cajas), 1)
        self.assertIn('Entrega a domicilio', self.texto(cajas[0]))
        self.assertIn(PLAZO_DE_FABRICA, self.texto(cajas[0]))
        self.assertLess(texto.index('o_dcasa_plazo'), texto.index('id="o_payment_form"'),
                        'se lee ANTES de la lista de métodos de pago')
        self.assertGreater(texto.index('o_dcasa_plazo'), texto.index('id="address_on_payment"'),
                           'va con la entrega (debajo de la dirección)')
        self.assertTrue(arbol.xpath('//button[@name="o_payment_submit_button"]'), 'el botón de pagar sigue ahí')

    def test_el_pago_con_retiro_en_tienda_no_dice_nada(self):
        self.elegir_entrega(self.retiro)
        self.assertEqual(self.orden.carrier_id, self.retiro)
        _url, texto, arbol = self.pagina('/shop/payment')
        self.assertFalse(self.plazos(arbol))
        self.assertNotIn('máximo 1 o 2', texto)

    def test_el_pago_con_el_ajuste_vacio_no_dice_nada(self):
        self.elegir_entrega(self.domicilio)
        self.poner_plazo(False)
        _url, texto, arbol = self.pagina('/shop/payment')
        self.assertFalse(self.plazos(arbol))
        self.assertNotIn('máximo 1 o 2', texto)

    def test_el_texto_que_cambia_la_duena_es_el_que_se_lee(self):
        self.elegir_entrega(self.domicilio)
        self.poner_plazo('Te lo llevamos en la semana.\nTe escribimos antes.')
        _url, _texto, arbol = self.pagina('/shop/payment')
        caja = self.plazos(arbol)
        self.assertEqual(len(caja), 1)
        self.assertIn('Te lo llevamos en la semana.', self.texto(caja[0]))
        self.assertNotIn('máximo', self.texto(caja[0]))

    # --- La confirmación (/shop/confirmation) ------------------------------------------------------------------

    def pagar_con_yappy(self):
        """Paga con Yappy y vuelve a la confirmación."""
        self.pagar_con_yappy_sin_mirar(self.orden)
        return self.pagina('/shop/payment/validate')

    def test_la_confirmacion_con_domicilio_dice_el_plazo(self):
        self.elegir_entrega(self.domicilio)
        url, _texto, arbol = self.pagar_con_yappy()
        self.assertIn('/shop/confirmation', url)
        cajas = self.plazos(arbol)
        self.assertEqual(len(cajas), 1)
        self.assertIn(FRASE_MAXIMO, self.texto(cajas[0]))
        self.assertIn(FRASE_EQUIPO, self.texto(cajas[0]))
        self.assertTrue(arbol.xpath('//a[contains(@class, "o_dcasa_pago_wa")]'), 'las acciones de siempre siguen ahí')

    def test_la_confirmacion_con_retiro_en_tienda_no_dice_nada(self):
        self.elegir_entrega(self.retiro)
        url, texto, arbol = self.pagar_con_yappy()
        self.assertIn('/shop/confirmation', url)
        self.assertFalse(self.plazos(arbol))
        self.assertNotIn('máximo 1 o 2', texto)

    def test_la_confirmacion_con_el_ajuste_vacio_no_dice_nada(self):
        self.elegir_entrega(self.domicilio)
        self.poner_plazo('')
        _url, texto, arbol = self.pagar_con_yappy()
        self.assertFalse(self.plazos(arbol))
        self.assertNotIn('máximo 1 o 2', texto)


ANCHOS = (360, 390)
PONER_ENTREGA = """
    (async () => {
        await fetch('/shop/checkout');
        const r = await fetch('/shop/set_delivery_method', {method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({jsonrpc: '2.0', method: 'call', id: 1, params: {dm_id: %d}})});
        return (await r.json()).error ? 'error' : 'ok';
    })()
"""
MEDIR_PLAZO = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 100 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        await esperar(600);
        const caja = document.querySelector('.o_dcasa_plazo');
        if (!caja) { return {ausente: true, url: location.href, titulo: document.title}; }
        const r = caja.getBoundingClientRect();
        const texto = caja.querySelector('.o_dcasa_plazo_texto');
        const t = texto.getBoundingClientRect();
        return {ancho: innerWidth, desplazable: document.documentElement.scrollWidth,
                izquierda: r.left, derecha: r.right, alto: r.height, cajaAncho: r.width,
                textoDerecha: t.right, textoAlto: t.height, textoScroll: texto.scrollWidth,
                textoCliente: texto.clientWidth,
                fuente: parseFloat(getComputedStyle(texto).fontSize),
                visible: caja.getClientRects().length > 0 && getComputedStyle(caja).visibility !== 'hidden',
                textoPlano: texto.textContent.replace(/\\s+/g, ' ').trim()};
    })()
"""


@tagged('post_install', '-at_install')
class TestEnElCelular(PlazoEnLaTienda, ChromeMovilCase):
    """Lo que vería una persona con el teléfono: el recuadro del plazo se ve entero, a todo el ancho de la pantalla, con
    letra legible y sin hacer que la página se arrastre de lado."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_pago()
        cls.preparar_tienda()

    def test_el_plazo_se_lee_entero_sin_deslizar_de_lado(self):
        # Los ids se leen antes de abrir Chrome: con el navegador abierto la prueba no toca la base (las peticiones
        # de la página usan su misma conexión; ``dcasa_base/tests/navegador.py``).
        carrito = {'plantilla': self.mueble.product_tmpl_id.id, 'producto': self.mueble.id}
        entrega_id = self.domicilio.id
        for ancho in ANCHOS:
            with self.subTest(ancho=ancho), self._chrome_movil(ancho) as browser:
                self.authenticate(CORREO, CLAVE, browser=browser)
                browser.navigate_to(self.base_url() + '/shop', wait_stop=True)
                self.assertTrue(browser._wait_ready(), '/shop no terminó de cargar')
                self.assertEqual(self._evaluar(browser, AGREGAR_AL_CARRITO % carrito), 'ok')
                # El paso de entrega se pide sin abrirlo (su JavaScript podría elegir otro método después).
                self.assertEqual(self._evaluar(browser, PONER_ENTREGA % entrega_id), 'ok')
                browser.navigate_to(self.base_url() + '/shop/payment', wait_stop=True)
                self.assertTrue(browser._wait_ready(), '/shop/payment no terminó de cargar')
                medida = self._evaluar(browser, MEDIR_PLAZO)
                self.assertFalse(medida.get('ausente'), f'el recuadro del plazo sale en el pago: {medida}')
                self.assertTrue(medida['visible'])
                self.assertIn(FRASE_MAXIMO, medida['textoPlano'])
                self.assertLessEqual(medida['desplazable'], medida['ancho'] + 1,
                                     f'la página no se arrastra de lado: {medida}')
                self.assertGreaterEqual(medida['izquierda'], 0, medida)
                self.assertLessEqual(medida['derecha'], medida['ancho'], medida)
                self.assertGreaterEqual(medida['cajaAncho'], ancho * 0.8,
                                        f'el recuadro ocupa casi todo el ancho: {medida}')
                self.assertLessEqual(medida['textoScroll'], medida['textoCliente'] + 1,
                                     f'el texto no se corta: {medida}')
                self.assertGreaterEqual(medida['fuente'], 14, f'letra legible: {medida}')


VAR_CAPTURAS = 'DCASA_CAPTURAS_PLAZO'
PAGAR_CON_YAPPY = """
    (async () => {
        const r = await fetch('/shop/payment/transaction/%(orden)d', {method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({jsonrpc: '2.0', method: 'call', id: 1, params: {
                access_token: '%(token)s', provider_id: %(proveedor)d, payment_method_id: %(metodo)d, token_id: null,
                flow: 'redirect', tokenization_requested: false, landing_route: '/shop/payment/validate',
                is_validation: false}})});
        const j = await r.json();
        if (j.error || !j.result) { return 'error: ' + JSON.stringify(j.error || j); }
        await fetch('/payment/custom/process', {method: 'POST', redirect: 'manual',
            headers: {'Content-Type': 'application/x-www-form-urlencoded'},
            body: new URLSearchParams({reference: j.result.reference})});
        return 'ok';
    })()
"""


@tagged('post_install', '-at_install')
class TestCapturasDelPlazo(PlazoEnLaTienda, ChromeMovilCase):
    """Las capturas «antes / después» para la dueña (regla: un cambio de cómo se ve el sitio se le muestra antes de
    subirlo). Solo corre si ``DCASA_CAPTURAS_PLAZO`` trae una carpeta; ahí deja un PNG por pantalla y ancho (celular
    390 px y computadora 1366 px), con el ajuste vacío («antes») y con la frase de fábrica («después»). Son datos de
    prueba."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_pago()
        cls.preparar_tienda()

    def _foto(self, browser, destino, nombre):
        medidas = browser._websocket_request('Page.getLayoutMetrics')
        tam = medidas['cssContentSize']
        res = browser._websocket_request('Page.captureScreenshot', params={
            'format': 'png', 'captureBeyondViewport': True,
            'clip': {'x': 0, 'y': 0, 'width': tam['width'], 'height': min(tam['height'], 2600), 'scale': 1}})
        (destino / f'{nombre}.png').write_bytes(base64.b64decode(res['data']))

    def test_capturas(self):
        carpeta = os.environ.get(VAR_CAPTURAS)
        if not carpeta:
            self.skipTest(f'Sin {VAR_CAPTURAS}: las capturas son solo para la dueña')
        destino = Path(carpeta)
        destino.mkdir(parents=True, exist_ok=True)
        proveedor = self.env['payment.provider'].search([('name', '=', 'Yappy'), ('code', '=', 'custom')], limit=1)
        self.assertTrue(proveedor, 'Yappy lo deja la configuración de la tienda')
        # Los ids se leen ahora: después de ``authenticate`` el entorno de la prueba es el de la clienta del portal.
        ids = {'plantilla': self.mueble.product_tmpl_id.id, 'producto': self.mueble.id,
               'proveedor': proveedor.id, 'metodo': proveedor.payment_method_ids[:1].id}
        entrega_id = self.domicilio.id
        # Todo lo del servidor se hace por el navegador (con fetch) o con el ORM fuera de él: dentro del navegador las
        # peticiones de Python chocan con el candado de la prueba.
        for momento, texto in (('antes', ''), ('despues', PLAZO_DE_FABRICA)):
            self.poner_plazo(texto)
            self.env.flush_all()
            for ancho, equipo in ((390, 'celular'), (1366, 'computadora')):
                with self._chrome_movil(ancho) as browser:
                    if equipo == 'computadora':
                        browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                            'width': ancho, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
                        browser._websocket_request('Emulation.setTouchEmulationEnabled', params={'enabled': False})
                    self.authenticate(CORREO, CLAVE, browser=browser)
                    browser.navigate_to(self.base_url() + '/shop', wait_stop=True)
                    self.assertTrue(browser._wait_ready(), '/shop no terminó de cargar')
                    self.assertEqual(self._evaluar(browser, AGREGAR_AL_CARRITO % {
                        'plantilla': ids['plantilla'], 'producto': ids['producto']}), 'ok')
                    self.assertEqual(self._evaluar(browser, PONER_ENTREGA % entrega_id), 'ok')
                    for pantalla, ruta in (('entrega', '/shop/checkout'), ('pago', '/shop/payment')):
                        self._ir_y_fotografiar(browser, destino, ruta, f'{pantalla}-{equipo}-{momento}')
                    with self._base_quieta():      # la página sigue abierta: se lee sin pisarse con sus peticiones
                        orden = self.env['sale.order'].sudo().search(
                            [('partner_id', '=', self.cliente.id), ('website_id', '=', self.website.id)],
                            order='id desc', limit=1)
                        pago = dict(ids, orden=orden.id, token=orden._portal_ensure_token())
                    self.assertEqual(self._evaluar(browser, PAGAR_CON_YAPPY % pago), 'ok')
                    self._ir_y_fotografiar(browser, destino, '/shop/payment/validate',
                                           f'confirmacion-{equipo}-{momento}')

    def _ir_y_fotografiar(self, browser, destino, ruta, nombre):
        browser.navigate_to(self.base_url() + ruta, wait_stop=True)
        self.assertTrue(browser._wait_ready(), f'{ruta} no terminó de cargar')
        self._evaluar(browser, 'new Promise((ok) => setTimeout(ok, 800))')
        self._foto(browser, destino, nombre)
