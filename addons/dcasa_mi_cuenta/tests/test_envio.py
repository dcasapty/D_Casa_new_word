"""Mi cuenta le cuenta al cliente dónde va su pedido a domicilio (estados de ``dcasa_choferes``, solo lectura).

Lo que se prueba:

* cada estado del chofer con las palabras del cliente («Preparando tu pedido», «En camino», «Entregada», «No pudimos
  entregarla» con qué hacer) y que las compras con saldo o sin chofer se cuentan como siempre;
* que el cliente NUNCA ve el nombre, el teléfono ni las notas del chofer, ni el número de la entrega;
* SEGURIDAD: un cliente no ve la entrega de otro, ni adivinando ids;
* que sin ``dcasa_choferes`` (o si leerlo falla) Mi cuenta se ve igual que antes y no se cae.

Todo con datos inventados. Las pruebas que necesitan ``dcasa_choferes`` se saltan solas si no está instalado.
"""
import re
from datetime import datetime
from unittest.mock import patch
from urllib.parse import unquote

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models.mi_cuenta import TEXTO_AL_TERMINAR, fecha_corta
from ..motor import envio as motor
from .common import CLAVE, MiCuentaComun

MODELO = 'dcasa.chofer.entrega'
CHOFER = 'CHOFER SECRETO INVENTADO'
CELULAR_CHOFER = '6000-4444'
NOTA_LIBRO = 'NOTA INTERNA DEL LIBRO porton azul'
CHOFER_AJENO = 'CHOFER AJENO INVENTADO'
CELULAR_AJENO = '6000-5555'
NOTA_AJENA = 'NOTA AJENA DEL LIBRO'

TITULOS_ESPERADOS = {
    'pendiente': 'Preparando tu pedido', 'disponible': 'Preparando tu pedido', 'tomada': 'En camino',
    'entregada': 'Entregada', 'no_estuvo': 'No pudimos entregarla', 'devuelta': 'No pudimos entregarla',
}


def _parte(estado, intento=1, cerrada_el=None):
    return {'estado': estado, 'intento': intento, 'cerrada_el': cerrada_el}


def _dia(fecha):
    return fecha.strftime('%d/%m/%Y')


@tagged('post_install', '-at_install')
class TestEnvioMotor(TransactionCase):
    """Las palabras y las reglas, sin base de datos."""

    def test_cada_estado_del_chofer_con_las_palabras_del_cliente(self):
        for estado, titulo in TITULOS_ESPERADOS.items():
            with self.subTest(estado=estado):
                envio = motor.resumir([_parte(estado)], _dia)
                self.assertEqual(envio['titulo'], titulo)
                self.assertEqual(envio['hay_que_escribir'], titulo == 'No pudimos entregarla')

    def test_cancelada_y_lo_desconocido_no_cuentan(self):
        self.assertIsNone(motor.resumir([_parte('cancelada')], _dia))
        self.assertIsNone(motor.resumir([_parte('un_estado_nuevo')], _dia))
        self.assertIsNone(motor.resumir([], _dia))
        # Una cancelada junto a una viva: manda la viva, y no sale como «parte».
        envio = motor.resumir([_parte('cancelada'), _parte('tomada')], _dia)
        self.assertEqual(envio['estado'], motor.EN_CAMINO)
        self.assertEqual(envio['partes'], [])

    def test_entregada_dice_el_dia(self):
        cierre = datetime(2026, 12, 10, 15, 0)
        envio = motor.resumir([_parte('entregada', cerrada_el=cierre)], _dia)
        self.assertEqual(envio['titulo'], 'Entregada el 10/12/2026')
        self.assertEqual(envio['fecha'], '10/12/2026')
        sin_dia = motor.resumir([_parte('entregada')], _dia)
        self.assertEqual(sin_dia['titulo'], 'Entregada')
        self.assertEqual(sin_dia['fecha'], '')

    def test_otro_intento_se_dice_sin_prometer_fecha(self):
        envio = motor.resumir([_parte('disponible', intento=2)], _dia)
        self.assertEqual(envio['texto'], motor.TEXTO_OTRA_VEZ)
        self.assertEqual(motor.resumir([_parte('disponible', intento=1)], _dia)['texto'], motor.TEXTOS['preparando'])

    def test_varias_entregas_de_una_compra(self):
        uno, dos = datetime(2026, 12, 9, 12, 0), datetime(2026, 12, 10, 12, 0)
        casos = {
            ('entregada', 'entregada'): 'entregada',
            ('entregada', 'tomada'): 'en_camino',
            ('entregada', 'disponible'): 'preparando',
            ('entregada', 'devuelta'): 'no_pudimos',
            ('tomada', 'no_estuvo'): 'no_pudimos',
        }
        for estados, esperado in casos.items():
            with self.subTest(estados=estados):
                partes = [_parte(estados[0], cerrada_el=uno if estados[0] == 'entregada' else None),
                          _parte(estados[1], cerrada_el=dos if estados[1] == 'entregada' else None)]
                envio = motor.resumir(partes, _dia)
                self.assertEqual(envio['estado'], esperado)
                self.assertEqual([p['nombre'] for p in envio['partes']], ['Entrega 1 de 2', 'Entrega 2 de 2'])
                self.assertIn(motor.TEXTO_VARIAS, envio['texto'])
        todas = motor.resumir([_parte('entregada', cerrada_el=uno), _parte('entregada', cerrada_el=dos)], _dia)
        self.assertEqual(todas['fecha'], '10/12/2026', 'la última en llegar')
        self.assertEqual([p['titulo'] for p in todas['partes']], ['Entregada el 09/12/2026', 'Entregada el 10/12/2026'])

    def test_solo_salen_las_claves_permitidas(self):
        """La lista blanca: aunque alguien le pase más al resumen, hacia la plantilla solo va lo permitido."""
        sucio = dict(_parte('tomada'), chofer='CHOFER', telefono='6000-0000', nota='NOTA', codigo='ABC', name='ENT-1')
        envio = motor.resumir([sucio, dict(sucio, estado='entregada')], _dia)
        self.assertLessEqual(set(envio), set(motor.CLAVES_ENVIO))
        for parte in envio['partes']:
            self.assertLessEqual(set(parte), set(motor.CLAVES_PARTE))
        self.assertNotIn('CHOFER', repr(envio))
        self.assertNotIn('NOTA', repr(envio))
        self.assertEqual(motor.recortar({'a': 1, 'b': 2}, ('a',)), {'a': 1})

    def test_los_textos_no_inventan_cifras_ni_hablan_del_chofer(self):
        textos = [*motor.TEXTOS.values(), *motor.TITULOS.values(), motor.TEXTO_OTRA_VEZ, motor.TEXTO_VARIAS]
        for texto in textos:
            with self.subTest(texto=texto):
                self.assertIsNone(re.search(r'\d|\$', texto), 'Nada de cifras, precios ni fechas prometidas')
                self.assertNotIn('chofer', texto.lower(), 'Al cliente no se le habla del chofer')

    def test_todo_estado_de_los_choferes_tiene_su_decision(self):
        """Si alguien agrega un estado a ``dcasa_choferes``, decide qué le dice al cliente (o que no cuenta)."""
        if MODELO not in self.env:
            self.skipTest('dcasa_choferes no está instalado')
        from odoo.addons.dcasa_choferes.motor import reglas  # noqa: PLC0415 - módulo opcional
        for estado, _nombre in reglas.ESTADOS:
            with self.subTest(estado=estado):
                self.assertTrue(estado in motor.DEL_CHOFER or estado == 'cancelada',
                                f'«{estado}» de los choferes no está decidido para el cliente (motor/envio.py)')
        self.assertEqual(set(motor.DEL_CHOFER), {e for e, _n in reglas.ESTADOS} - {'cancelada'})


@tagged('post_install', '-at_install')
class TestEnvioEnMiCuenta(MiCuentaComun, HttpCase):

    def setUp(self):
        super().setUp()
        if MODELO not in self.env:
            self.skipTest('dcasa_choferes no está instalado')
        self.preparar()
        self.authenticate(None, None)
        self.chofer = self.env['dcasa.chofer'].create({'name': CHOFER, 'celular': CELULAR_CHOFER})
        self.chofer_ajeno = self.env['dcasa.chofer'].create({'name': CHOFER_AJENO, 'celular': CELULAR_AJENO})

    # --- ayudas -------------------------------------------------------------------------------------

    def pagar_completo(self, factura=None, pedido=None):
        factura = factura or self.factura
        self._pagar(factura, factura.amount_residual, self.inicio_abono)

    def despejar_el_inicio(self):
        """Lo que el inicio pone ANTES de una entrega (saldo, apartado) no estorba: la factura suelta se paga y el
        apartado de la socia ya no cuenta."""
        self._pagar(self.suelta, self.suelta.amount_residual, self.inicio_abono)
        self.apartado.dcasa_apartado_vence = False

    def entrega(self, pedido, estado, chofer=None, nota=NOTA_LIBRO, **extra):
        """Una entrega del chofer de ese pedido, en ese estado (escrita directo: las transiciones las prueba
        ``dcasa_choferes``), con una línea en su libro con una nota interna."""
        salida = pedido.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel')[:1]
        self.assertTrue(salida, 'el pedido necesita su salida de bodega')
        entrega = self.env[MODELO].sudo().create({
            'picking_id': salida.id, 'order_id': pedido.id, 'company_id': pedido.company_id.id})
        self.poner(entrega, estado, chofer or self.chofer, **extra)
        self.env['dcasa.chofer.evento']._asentar(
            entrega, 'toma', de='disponible', a='tomada', origen='chofer', chofer=chofer or self.chofer, nota=nota)
        return entrega

    @staticmethod
    def poner(entrega, estado, chofer=None, **extra):
        valores = {'estado': estado}
        if estado in ('tomada', 'entregada', 'no_estuvo', 'devuelta'):
            valores['chofer_id'] = chofer.id
        if estado in ('entregada', 'no_estuvo', 'devuelta', 'cancelada'):
            valores['cerrada_el'] = fields.Datetime.now()
        entrega.sudo().write({**valores, **extra})

    def sacar_la_salida(self, pedido):
        """Bodega valida la salida (como cuando el chofer sale con el pedido)."""
        salidas = pedido.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        for salida in salidas:
            for movimiento in salida.move_ids:
                movimiento.quantity = movimiento.product_uom_qty
                movimiento.picked = True
            salida.button_validate()
        self.assertTrue(all(s.state == 'done' for s in salidas))

    def paginas(self, pedido=None):
        pedido = pedido or self.pedido
        return {ruta: self.url_open(ruta).text for ruta in (
            '/mi-cuenta', '/mi-cuenta/compras', f'/mi-cuenta/compras/{pedido.id}', '/mi-cuenta/puntos',
            '/mi-cuenta/datos')}

    def resumen(self, pedido=None):
        return self.env['dcasa.mi.cuenta']._mc_resumen_pedido(pedido or self.pedido, self.website)

    @staticmethod
    def cuerpo(html):
        """Solo el contenido de Mi cuenta (sin la cabecera del sitio)."""
        return html.split('o_dcasa_mc_cuerpo', 1)[-1].split('<footer', 1)[0]

    # --- Cada estado ----------------------------------------------------------------------------------

    def test_preparando_tu_pedido(self):
        self.pagar_completo()
        self.entrega(self.pedido, 'disponible')
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertIn('Preparando tu pedido', detalle)
        self.assertIn(motor.TEXTOS['preparando'], detalle)
        self.assertNotIn('Listo: te escribimos', detalle, 'con chofer, el aviso lo da el estado del chofer')
        self.assertIn('Preparando tu pedido', self.url_open('/mi-cuenta/compras').text)
        resumen = self.resumen()
        self.assertEqual(resumen['grupo'], 'por_entregar')
        self.assertEqual([p['nombre'] for p in resumen['pasos']], ['Compra hecha', 'Pagada', 'En camino', 'Entregada'])
        self.assertEqual([p['estado'] for p in resumen['pasos']], ['hecho', 'hecho', 'actual', 'pendiente'])

    def test_en_camino_aunque_bodega_ya_dio_la_salida(self):
        """Bodega valida la salida al darle el pedido al chofer: eso no es «Entregado»."""
        self.pagar_completo()
        self.despejar_el_inicio()
        self.sacar_la_salida(self.pedido)
        self.entrega(self.pedido, 'tomada')
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertIn('En camino', detalle)
        self.assertIn(motor.TEXTOS['en_camino'], detalle)
        self.assertNotIn('Entregado el', detalle)
        resumen = self.resumen()
        self.assertEqual(resumen['grupo'], 'por_entregar')
        self.assertEqual(resumen['etiqueta'], 'En camino')
        self.assertEqual([p['estado'] for p in resumen['pasos']], ['hecho', 'hecho', 'actual', 'pendiente'])
        # El inicio lo pone primero, lo pendiente.
        inicio = self.cuerpo(self.url_open('/mi-cuenta').text)
        self.assertIn('Tu entrega', inicio)
        self.assertIn('En camino', inicio)

    def test_entregada(self):
        self.pagar_completo()
        self.sacar_la_salida(self.pedido)
        entrega = self.entrega(self.pedido, 'entregada')
        self.entrar()
        dia = fecha_corta(entrega.cerrada_el)
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertIn(f'Entregada el {dia}', detalle)
        resumen = self.resumen()
        self.assertEqual(resumen['grupo'], 'ya')
        self.assertEqual(resumen['pasos'][-1], {'nombre': f'Entregada el {dia}', 'estado': 'hecho'})

    def test_no_pudimos_entregarla_y_que_hacer(self):
        self.pagar_completo()
        self.despejar_el_inicio()
        entrega = self.entrega(self.pedido, 'no_estuvo')
        self.entrar()
        for estado in ('no_estuvo', 'devuelta'):
            with self.subTest(estado=estado):
                self.poner(entrega, estado, self.chofer)
                detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
                self.assertIn('No pudimos entregarla', detalle)
                self.assertIn('lo resolvemos juntos', detalle, 'una frase amable y qué hacer: escribirnos')
                self.assertIn('Escríbenos por WhatsApp', detalle)
                resumen = self.resumen()
                self.assertEqual(resumen['grupo'], 'por_entregar')
                self.assertEqual(resumen['tono'], 'alerta')
                self.assertTrue(resumen['whatsapp_entrega'])
                self.assertIn(self.pedido.name, unquote(resumen['whatsapp_entrega']))
                inicio = self.cuerpo(self.url_open('/mi-cuenta').text)
                self.assertIn('No pudimos entregarla', inicio)
                self.assertIn('lo resolvemos juntos', inicio)

    def test_otro_intento_tras_un_no_estuvo(self):
        self.pagar_completo()
        self.entrega(self.pedido, 'disponible', intento=2)
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertIn('Preparando tu pedido', detalle)
        self.assertIn(motor.TEXTO_OTRA_VEZ, detalle)

    def test_cancelada_cuenta_como_si_no_hubiera_chofer(self):
        """«Ya no hace falta» (Bodega lo despachó sin chofer): la compra se cuenta con lo de siempre."""
        self.pagar_completo()
        self.entrega(self.pedido, 'cancelada')
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertIn('Listo: te escribimos para coordinar la entrega o el retiro.', detalle)
        for palabra in ('Preparando tu pedido', 'En camino', 'No pudimos entregarla'):
            self.assertNotIn(palabra, detalle)
        self.assertIsNone(self.resumen()['entrega']['envio'])

    def test_con_saldo_no_se_dice_preparando(self):
        """Mientras le falte pagar, manda «Cuando termines de pagar…» (el pedido ni se prepara)."""
        self.entrega(self.pedido, 'pendiente')
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertIn(TEXTO_AL_TERMINAR, detalle)
        self.assertNotIn('Preparando tu pedido', detalle)
        resumen = self.resumen()
        self.assertEqual(resumen['grupo'], 'por_pagar')
        self.assertEqual([p['nombre'] for p in resumen['pasos']][-2:], ['Lista', 'Entregada'])

    def test_si_bodega_ya_valido_la_salida_dice_lista_en_bodega(self):
        """«Listo en bodega» (dcasa_choferes, 19 dic 2026): Bodega validó la salida y ningún chofer la ha llevado: no
        es «Entregado» sino «Lista en bodega»; nada del chofer."""
        self.pagar_completo()
        self.sacar_la_salida(self.pedido)
        self.entrega(self.pedido, 'disponible')
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertNotIn('Preparando tu pedido', detalle)
        self.assertNotIn('Entregado el', detalle)
        self.assertIn('Tu pedido ya está listo en nuestra bodega', detalle)
        self.assertNotIn(CHOFER, detalle)
        resumen = self.resumen()
        self.assertEqual((resumen['grupo'], resumen['etiqueta']), ('por_entregar', 'Lista en bodega'))
        self.assertEqual([p['nombre'] for p in resumen['pasos']][-2:], ['Lista en bodega', 'Entregada'])

    def test_con_listo_en_bodega_apagado_validar_es_entregado(self):
        """Apagado (Envíos › Ajustes de los choferes), como era: la salida validada se cuenta «Entregado»."""
        self.env['dcasa.chofer.ajustes'].sudo().search([]).listo_en_bodega = False
        self.pagar_completo()
        self.sacar_la_salida(self.pedido)
        self.entrega(self.pedido, 'disponible')
        self.entrar()
        detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
        self.assertNotIn('Preparando tu pedido', detalle)
        self.assertIn('Entregado el', detalle)

    def test_la_lista_lee_las_entregas_en_una_sola_consulta(self):
        self.pagar_completo()
        self.entrega(self.pedido, 'tomada')
        Mc = self.env['dcasa.mi.cuenta']
        self.assertGreater(len(Mc._mc_pedidos(self.socia)), 1)
        original, lecturas = type(Mc)._mc_entregas_de, []

        def contar(modelo, pedidos):
            lecturas.append(len(pedidos))
            return original(modelo, pedidos)

        with patch.object(type(Mc), '_mc_entregas_de', contar):
            Mc._mc_compras(self.socia, self.website)
        self.assertEqual(len(lecturas), 1, 'una lectura para todos los pedidos, no una por pedido')
        self.assertGreater(lecturas[0], 1)

    # --- Lo que el cliente nunca ve ---------------------------------------------------------------------

    def test_nada_del_chofer_ni_del_libro_llega_al_cliente(self):
        self.pagar_completo()
        entrega = self.entrega(self.pedido, 'tomada')
        centinelas = ['SECRETO INVENTADO', CHOFER, CELULAR_CHOFER, '60004444', '+507 6000-4444', NOTA_LIBRO,
                      'NOTA INTERNA', entrega.name, entrega.codigo]
        self.entrar()
        for estado in ('tomada', 'entregada', 'no_estuvo', 'devuelta'):
            self.poner(entrega, estado, self.chofer)
            for ruta, html in self.paginas().items():
                for centinela in centinelas:
                    with self.subTest(estado=estado, ruta=ruta, centinela=centinela):
                        self.assertNotIn(centinela, html)
        # Y lo que arma el modelo: solo las claves permitidas, nada del chofer.
        envio = self.resumen()['entrega']['envio']
        self.assertLessEqual(set(envio), set(motor.CLAVES_ENVIO))
        for centinela in centinelas:
            self.assertNotIn(centinela, repr(self.resumen()))
        self.assertNotIn('chofer', repr(self.env['dcasa.mi.cuenta']._mc_entregas_de(self.pedido)).lower())

    # --- Seguridad: lo de otro cliente -------------------------------------------------------------------

    def test_un_cliente_no_ve_la_entrega_de_otro_ni_adivinando_ids(self):
        self.pagar_completo()
        mia = self.entrega(self.pedido, 'tomada')
        # El otro cliente: su pedido pagado completo, su salida y una entrega que no se pudo hacer.
        self._pagar(self.factura_ajena, self.factura_ajena.amount_residual, self.inicio_abono)
        ajena = self.entrega(self.ajeno, 'no_estuvo', self.chofer_ajeno, NOTA_AJENA)
        ajenos = [CHOFER_AJENO, 'AJENO INVENTADO', CELULAR_AJENO, NOTA_AJENA, ajena.name, ajena.codigo,
                  self.ajeno.name, self.otro.name, 'No pudimos entregarla', 'lo resolvemos juntos']
        self.entrar()
        # Sus propias páginas: lo suyo sí, lo del otro nada.
        paginas = self.paginas()
        self.assertIn('En camino', paginas[f'/mi-cuenta/compras/{self.pedido.id}'])
        for ruta, html in paginas.items():
            for ajeno in ajenos:
                with self.subTest(ruta=ruta, ajeno=ajeno):
                    self.assertNotIn(ajeno, html)
        # Pedir el pedido del otro, o adivinar cualquier id, responde 404 y sin una palabra de la entrega ajena.
        suyos = set(self.env['dcasa.mi.cuenta']._mc_pedidos(self.socia).ids)
        otros = [pid for pid in self.env['sale.order'].sudo().search([], order='id desc').ids if pid not in suyos]
        intentos = otros[:60] + [ajena.order_id.id, ajena.picking_id.id, 0, 2 ** 31, 10 ** 12]
        for pid in intentos:
            if pid in suyos:
                continue
            with self.subTest(pedido_id=pid):
                respuesta = self.url_open(f'/mi-cuenta/compras/{pid}')
                self.assertEqual(respuesta.status_code, 404)
                for ajeno in ajenos:
                    self.assertNotIn(ajeno, respuesta.text)
        # No existe ninguna ruta para pedir una entrega por su id (ni la del chofer, ni la del otro).
        for ruta in (f'/mi-cuenta/entregas/{ajena.id}', f'/mi-cuenta/entregas/{mia.id}',
                     f'/mi-cuenta/compras/{ajena.id}/entrega', f'/mi-cuenta/entrega/{ajena.codigo}'):
            with self.subTest(ruta=ruta):
                respuesta = self.url_open(ruta)
                self.assertEqual(respuesta.status_code, 404)
                for ajeno in ajenos:
                    if ajeno not in ruta:   # la página 404 repite la ruta que se pidió: eso no es un dato ajeno
                        self.assertNotIn(ajeno, respuesta.text)
        # La pantalla de los choferes pide la sesión de un chofer: un cliente no entra por ahí a la entrega de nadie.
        respuesta = self.url_open(f'/choferes/entrega/{ajena.codigo}')
        for ajeno in ajenos:
            if ajeno != ajena.codigo:
                self.assertNotIn(ajeno, respuesta.text)

    def test_la_lectura_solo_trae_las_entregas_de_los_pedidos_pedidos(self):
        """El modelo solo lee lo de los pedidos que le pasan (los del cliente, ya filtrados): lo de otro no entra."""
        self.pagar_completo()
        self.entrega(self.pedido, 'tomada')
        self._pagar(self.factura_ajena, self.factura_ajena.amount_residual, self.inicio_abono)
        ajena = self.entrega(self.ajeno, 'no_estuvo', self.chofer_ajeno)
        Mc = self.env['dcasa.mi.cuenta']
        suyas = Mc._mc_entregas_de(Mc._mc_pedidos(self.socia))
        self.assertEqual(set(suyas), {self.pedido.id})
        self.assertNotIn(ajena.order_id.id, suyas)
        for lectura in suyas.values():
            for parte in lectura:
                self.assertEqual(set(parte), {'estado', 'intento', 'cerrada_el'}, 'del chofer no se lee nada más')
        self.assertEqual(Mc._mc_entregas_de(self.env['sale.order']), {})

    def test_el_usuario_de_la_tienda_ve_lo_suyo_y_nada_de_la_socia(self):
        self.pagar_completo()
        self.entrega(self.pedido, 'tomada')   # la de la socia
        usuario = self.usuario_de_la_tienda('mc_tienda_envio')
        suyo = self._pedido(usuario.partner_id, [(self.sofa, 1)])
        suyo.action_confirm()
        suya = suyo._create_invoices()
        suya.action_post()
        self._pagar(suya, suya.amount_residual, self.inicio_abono)
        entrega = self.entrega(suyo, 'entregada', self.chofer_ajeno, NOTA_AJENA)
        self.authenticate(usuario.login, CLAVE)
        detalle = self.url_open(f'/mi-cuenta/compras/{suyo.id}').text
        self.assertIn(f'Entregada el {fecha_corta(entrega.cerrada_el)}', detalle)
        for ruta in ('/mi-cuenta', '/mi-cuenta/compras', f'/mi-cuenta/compras/{suyo.id}'):
            html = self.url_open(ruta).text
            for secreto in (CHOFER_AJENO, NOTA_AJENA, entrega.name, entrega.codigo, CHOFER, NOTA_LIBRO):
                self.assertNotIn(secreto, html)
        self.assertNotIn('En camino', self.url_open('/mi-cuenta/compras').text, 'esa es de la socia')
        respuesta = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}')
        self.assertEqual(respuesta.status_code, 404)
        self.assertNotIn('En camino', respuesta.text)

    # --- Módulo opcional ------------------------------------------------------------------------------

    def test_sin_dcasa_choferes_mi_cuenta_se_ve_como_siempre(self):
        self.pagar_completo()
        self.entrega(self.pedido, 'tomada')
        self.entrar()
        with patch('odoo.addons.dcasa_mi_cuenta.models.mi_cuenta.MODELO_ENTREGAS', 'dcasa.no.esta.instalado'):
            for ruta, html in self.paginas().items():
                self.assertNotIn('En camino', html, ruta)
            detalle = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').text
            self.assertEqual(self.url_open(f'/mi-cuenta/compras/{self.pedido.id}').status_code, 200)
            self.assertIn('Listo: te escribimos para coordinar la entrega o el retiro.', detalle)
            self.assertEqual(self.env['dcasa.mi.cuenta']._mc_entregas_de(self.pedido), {})

    def test_si_leer_la_entrega_falla_mi_cuenta_no_se_cae(self):
        self.pagar_completo()
        self.entrega(self.pedido, 'tomada')
        self.entrar()
        with patch.object(type(self.env[MODELO]), 'search', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_mi_cuenta.models.mi_cuenta', level='WARNING'):
            respuesta = self.url_open(f'/mi-cuenta/compras/{self.pedido.id}')
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn('Listo: te escribimos para coordinar la entrega o el retiro.', respuesta.text)
            self.assertEqual(self.url_open('/mi-cuenta').status_code, 200)
