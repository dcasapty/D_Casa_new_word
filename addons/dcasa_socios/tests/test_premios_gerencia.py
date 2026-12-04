"""Premios fáciles de poner (2026-12-03): el asistente «Nuevo premio», el tablero de Gerencia, «Ofrecer como premio»
desde el producto y «Cobrar premio» en el mostrador.

Ninguna cifra de puntos se escribe a mano aquí: lo esperado se calcula con las reglas de ``puntos.json`` y, para
probar que el código tampoco las lleva escritas, cada prueba cambia la regla y mira que el resultado cambie con ella.
"""
from lxml import etree

from odoo import Command
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import Form, new_test_user, tagged

from ..models import reglas as R
from .common import SociosCommon

# Un PNG de 1 × 1 (la «foto» del producto de prueba).
FOTO = b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='


class PremiosGerenciaCommon(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerente = new_test_user(cls.env, login='premios_gerente', name='Gerencia Premios',
                                    groups='base.group_user,sales_team.group_sale_manager')
        cls.vendedora = new_test_user(cls.env, login='premios_vendedora', name='Vendedora Premios',
                                      groups='base.group_user,sales_team.group_sale_salesman')
        # La cama de SociosCommon: $100 + ITBMS en la tienda; a D'CASA le cuesta $40.
        cls.producto.write({'standard_price': 40.0, 'image_1920': FOTO})
        cls.en_tienda = cls.itbms.compute_all(100.0, quantity=1)['total_included']
        cls.Premio = cls.env['dcasa.premio']

    def asistente(self, usuario=None, **valores):
        return self.env['dcasa.premio.wizard'].with_user(usuario or self.gerente).create(valores)

    def premios_de(self, nombre):
        return self.Premio.with_context(active_test=False).search([('name', '=', nombre)])


@tagged('post_install', '-at_install')
class TestReglasDePremios(SociosCommon):
    """La aritmética pura (reglas.py): sale de puntos.json y redondea a favor de D'CASA."""

    def test_puntos_para_un_valor_salen_de_la_regla_del_canje(self):
        reglas = R.cargar_reglas()
        por_dolar = reglas['canje']['puntosPorDolar']
        self.assertEqual(R.puntos_para_centavos(1500, reglas), 15 * por_dolar)
        # La misma cuenta que al canjear, al revés: esos puntos valen exactamente esos centavos.
        self.assertEqual(R.centavos_de_puntos(R.puntos_para_centavos(1500, reglas), reglas), 1500)
        reglas['canje']['puntosPorDolar'] = 250
        self.assertEqual(R.puntos_para_centavos(1500, reglas), 3750, 'Con otra regla, otra cifra: nada escrito a mano')
        self.assertEqual(R.puntos_para_centavos(1, reglas), 3, 'Hacia arriba: 2.5 puntos no existen')
        self.assertEqual(R.puntos_para_centavos(0, reglas), 0)
        self.assertEqual(R.puntos_para_centavos(-5, reglas), 0)

    def test_sin_la_cifra_del_canje_no_se_sugiere_nada(self):
        reglas = R.cargar_reglas()
        reglas['canje']['puntosPorDolar'] = None
        with self.assertRaises(R.FaltaConfigurar):
            R.puntos_para_centavos(1500, reglas)
        with self.reglas_con(canje__puntosPorDolar=None):
            self.assertEqual(self.env['dcasa.premio']._puntos_sugeridos(1500), 0)

    def test_cuanto_hay_que_comprar_sale_de_la_regla_de_acumulacion(self):
        reglas = R.cargar_reglas()
        por_dolar = reglas['acumulacion']['puntosPorDolar']
        self.assertEqual(R.compras_para_ganar(2500, reglas) * por_dolar, 2500 * 100)
        reglas['acumulacion']['puntosPorDolar'] = 2
        self.assertEqual(R.compras_para_ganar(2500, reglas), 125000, 'Con 2 puntos por dólar hace falta la mitad')
        self.assertEqual(R.compras_para_ganar(1, reglas), 50)
        reglas['acumulacion']['puntosPorDolar'] = 3
        self.assertEqual(R.compras_para_ganar(100, reglas), 3334, 'Hacia arriba: con $33.33 no llega')
        self.assertIsNone(R.compras_para_ganar(0, reglas))
        reglas['acumulacion']['puntosPorDolar'] = None
        self.assertIsNone(R.compras_para_ganar(2500, reglas), 'Sin la regla no se inventa la equivalencia')


@tagged('post_install', '-at_install')
class TestNuevoPremio(PremiosGerenciaCommon):
    """El asistente guiado: qué regalas, cuál, cuántos puntos y (si hace falta) los detalles."""

    # --- Los puntos se sugieren con la regla de puntos.json ---------------------------------------

    def test_un_descuento_sugiere_sus_puntos_y_se_llena_solo(self):
        reglas = R.cargar_reglas()
        asistente = self.asistente(tipo='descuento', descuento=15.0)
        self.assertEqual(asistente.puntos, R.puntos_para_centavos(1500, reglas))
        self.assertEqual(asistente.puntos_sugeridos, asistente.puntos)
        self.assertEqual(asistente.name, '$15 de descuento')
        self.assertEqual((asistente.valor, asistente.costo), (15.0, 15.0), 'Un descuento cuesta lo que descuenta')
        self.assertTrue(asistente.descripcion)
        self.assertFalse(asistente.aviso_costo)
        # Otra regla, otra sugerencia: el 100 no vive en el código.
        with self.reglas_con(canje__puntosPorDolar=250):
            otro = self.asistente(tipo='descuento', descuento=15.0)
            self.assertEqual(otro.puntos, 3750)
            self.assertIn('250 puntos = $1', otro.equivalencia)
        self.assertNotEqual(asistente.puntos, 3750)
        con_centavos = self.asistente(tipo='descuento', descuento=7.5)
        self.assertEqual(con_centavos.name, '$7.50 de descuento')
        self.assertEqual(con_centavos.puntos, R.puntos_para_centavos(750, reglas))

    def test_un_producto_llena_nombre_foto_y_costo_y_sugiere_por_su_precio(self):
        reglas = R.cargar_reglas()
        asistente = self.asistente(tipo='producto', product_id=self.producto.id)
        self.assertEqual(asistente.name, nombre_para_cliente(self.producto.name))
        self.assertNotEqual(asistente.name, self.producto.name, 'El cliente no lo lee en MAYÚSCULAS')
        self.assertEqual(asistente.image_512, self.producto.image_512)
        self.assertTrue(asistente.image_512)
        self.assertEqual(asistente.costo, 40.0)
        self.assertFalse(asistente.sin_costo)
        self.assertAlmostEqual(asistente.precio_tienda, self.en_tienda, msg='El precio con su ITBMS: lo que pagaría')
        self.assertGreater(self.en_tienda, 100.0)
        self.assertEqual(asistente.puntos, R.puntos_para_centavos(R.a_centavos(self.en_tienda), reglas))
        # Dos unidades: todo al doble, y el nombre lo dice.
        asistente.cantidad = 2
        self.assertEqual(asistente.costo, 80.0)
        self.assertEqual(asistente.puntos, R.puntos_para_centavos(R.a_centavos(self.en_tienda * 2), reglas))
        self.assertTrue(asistente.name.startswith('2 × '))
        with self.reglas_con(canje__puntosPorDolar=10):
            otro = self.asistente(tipo='producto', product_id=self.producto.id)
            self.assertEqual(otro.puntos, R.a_centavos(self.en_tienda) // 10, 'Con 10 puntos por dólar')

    def test_la_sugerencia_se_puede_cambiar_y_vuelve_si_cambia_el_premio(self):
        asistente = self.asistente(tipo='descuento', descuento=15.0)
        sugeridos = asistente.puntos
        asistente.puntos = sugeridos + 300
        self.assertEqual(asistente.puntos, sugeridos + 300, 'Quien arma el premio manda')
        self.assertEqual(asistente.puntos_sugeridos, sugeridos, 'La sugerencia sigue a la vista')
        asistente.descuento = 20.0
        self.assertEqual(asistente.puntos, R.puntos_para_centavos(2000, R.cargar_reglas()))

    def test_en_la_pantalla_los_puntos_aparecen_al_escribir_los_dolares(self):
        """Lo que ve Gerencia en el formulario (onchange), no solo al guardar."""
        with Form(self.env['dcasa.premio.wizard'].with_user(self.gerente).with_context(
                default_tipo='descuento', default_paso='cual')) as formulario:
            formulario.descuento = 25.0
            self.assertEqual(formulario.puntos, R.puntos_para_centavos(2500, R.cargar_reglas()))
            self.assertEqual(formulario.name, '$25 de descuento')
            self.assertIn(R.como_puntos(formulario.puntos), formulario.explicacion)

    # --- La explicación y los avisos ---------------------------------------------------------------

    def test_explica_cuanto_tiene_que_comprar_el_cliente(self):
        reglas = R.cargar_reglas()
        asistente = self.asistente(tipo='descuento', descuento=25.0)
        compras = R.como_dolares(R.compras_para_ganar(asistente.puntos, reglas))
        self.assertEqual(asistente.explicacion, f'El cliente lo consigue con {R.como_puntos(asistente.puntos)} puntos, '
                                                f'que equivalen a {compras} de compras.')
        with self.reglas_con(acumulacion__puntosPorDolar=2):
            asistente.invalidate_recordset(['explicacion'])
            self.assertIn(R.como_dolares(asistente.puntos * 100 // 2), asistente.explicacion,
                          'La equivalencia sale de acumulacion.puntosPorDolar')
        with self.reglas_con(acumulacion__puntosPorDolar=None):
            asistente.invalidate_recordset(['explicacion'])
            self.assertNotIn('equivalen', asistente.explicacion, 'Sin la regla no se inventa la equivalencia')

    def test_avisa_si_los_puntos_valen_menos_que_el_costo_pero_no_frena(self):
        reglas = R.cargar_reglas()
        asistente = self.asistente(tipo='producto', product_id=self.producto.id)
        self.assertFalse(asistente.aviso_costo, 'A lo sugerido, los puntos valen más que el costo')
        # Tan pocos puntos que valen menos que los $40 que cuesta la cama.
        pocos = R.puntos_para_centavos(1000, reglas)
        asistente.puntos = pocos
        self.assertIn(R.como_dolares(R.centavos_de_puntos(pocos, reglas)), asistente.aviso_costo)
        self.assertIn('$40.00', asistente.aviso_costo)
        self.assertIn('$30.00', asistente.aviso_costo, 'Dice cuánto pone D’CASA en cada uno')
        asistente.action_crear()
        premio = self.premios_de(asistente.name)
        self.assertEqual((premio.puntos, premio.costo), (pocos, 40.0), 'Avisa, pero deja: puede ser una promoción')
        self.assertEqual(premio.aviso_costo, asistente.aviso_costo, 'La ficha y el tablero avisan lo mismo')
        # El aviso mide con la regla del canje: si los mismos puntos valieran más, no saldría.
        with self.reglas_con(canje__puntosPorDolar=R.puntos_por_dolar_al_canjear(reglas) // 10):
            premio.invalidate_recordset(['aviso_costo'])
            self.assertFalse(premio.aviso_costo)

    def test_un_producto_sin_costo_lo_dice(self):
        self.producto.standard_price = 0.0
        asistente = self.asistente(tipo='producto', product_id=self.producto.id)
        self.assertTrue(asistente.sin_costo)
        self.assertFalse(asistente.aviso_costo, 'Sin costo no hay con qué comparar')

    def test_un_descuento_que_nadie_podria_pedir_si_frena(self):
        """El mínimo del programa (canje.saldoMinimoParaCanjear) ya frena al socio al pedir: el asistente no deja
        crear un descuento muerto."""
        minimo = R.cargar_reglas()['canje']['saldoMinimoParaCanjear']
        asistente = self.asistente(tipo='descuento', descuento=3.0)
        self.assertLess(asistente.puntos, minimo)
        self.assertIn(R.como_puntos(minimo), asistente.aviso_minimo)
        with self.assertRaisesRegex(UserError, 'nadie podría pedirlo'):
            asistente.action_crear()
        self.assertFalse(self.premios_de('$3 de descuento'))
        with self.reglas_con(canje__saldoMinimoParaCanjear=None):
            libre = self.asistente(tipo='descuento', descuento=3.0)
            self.assertFalse(libre.aviso_minimo)
            libre.action_crear()
        self.assertTrue(self.premios_de('$3 de descuento'))
        # Un producto lo decide Gerencia: el mínimo no le aplica (decisión del 2026-10-03).
        barato = self.asistente(tipo='producto', product_id=self.producto.id)
        barato.puntos = minimo - 1
        self.assertFalse(barato.aviso_minimo)

    # --- Los pasos ----------------------------------------------------------------------------------

    def test_una_pregunta_a_la_vez(self):
        asistente = self.asistente()
        self.assertEqual(asistente.paso, 'que')
        accion = asistente.action_elegir_producto()
        self.assertEqual((asistente.paso, asistente.tipo), ('cual', 'producto'))
        self.assertEqual((accion['res_model'], accion['res_id'], accion['target']),
                         ('dcasa.premio.wizard', asistente.id, 'new'), 'Sigue en la misma ventana')
        with self.assertRaisesRegex(UserError, 'Elige el producto'):
            asistente.action_siguiente()
        asistente.product_id = self.producto
        asistente.action_siguiente()
        self.assertEqual(asistente.paso, 'puntos')
        asistente.action_detalles()
        self.assertEqual(asistente.paso, 'detalles')
        asistente.action_atras()
        self.assertEqual(asistente.paso, 'puntos')
        asistente.action_atras()
        asistente.action_atras()
        self.assertEqual(asistente.paso, 'que')
        asistente.action_elegir_descuento()
        self.assertEqual(asistente.tipo, 'descuento')
        with self.assertRaisesRegex(UserError, 'cuántos dólares'):
            asistente.action_siguiente()

    def test_crear_un_premio_de_producto_con_tres_respuestas(self):
        asistente = self.asistente()
        asistente.action_elegir_producto()
        asistente.product_id = self.producto
        asistente.action_siguiente()
        cierre = asistente.action_crear()
        self.assertEqual(cierre['params']['next'], {'type': 'ir.actions.act_window_close'})
        premio = self.premios_de(nombre_para_cliente(self.producto.name))
        self.assertEqual(len(premio), 1)
        self.assertEqual((premio.tipo, premio.product_id, premio.cantidad), ('producto', self.producto, 1))
        self.assertEqual(premio.puntos, asistente.puntos)
        self.assertAlmostEqual(premio.valor, self.en_tienda)
        self.assertEqual(premio.costo, 40.0)
        self.assertTrue(premio.image_512)
        self.assertTrue(premio.active)
        self.assertIn(premio, self.Premio._catalogo('producto'), 'Queda a la vista del socio')
        otros = self.Premio.with_context(active_test=False).search([
            ('libre', '=', False), ('para_vendedores', '=', False), ('id', '!=', premio.id)])
        self.assertGreater(premio.sequence, max(otros.mapped('sequence')), 'Entra al final; se sube arrastrando')
        self.assertEqual(premio.create_uid, self.gerente, 'Lo crea quien lo arma, sin sudo')

    def test_los_detalles_pocas_unidades_y_la_linea_para_el_cliente(self):
        asistente = self.asistente(tipo='descuento', descuento=10.0, stock_limitado=True,
                                   descripcion='Solo este mes.')
        with self.assertRaisesRegex(UserError, 'cuántas hay'):
            asistente.action_crear()
        asistente.stock = 3
        asistente.name = 'Descuento de aniversario'
        asistente.action_crear()
        premio = self.premios_de('Descuento de aniversario')
        self.assertEqual((premio.stock_limitado, premio.stock, premio.descripcion), (True, 3, 'Solo este mes.'))
        self.assertEqual(premio.quedan, 'Quedan 3')
        premio.stock = 0
        self.assertIn('Agotado', premio.quedan)

    def test_sin_puntos_o_sin_nombre_no_se_crea(self):
        asistente = self.asistente(tipo='descuento', descuento=10.0)
        asistente.puntos = 0
        with self.assertRaisesRegex(UserError, 'cuántos puntos'):
            asistente.action_crear()
        asistente.puntos = R.puntos_para_centavos(1000, R.cargar_reglas())
        asistente.name = '  '
        with self.assertRaisesRegex(UserError, 'nombre'):
            asistente.action_crear()

    # --- Permisos: solo Gerencia arma premios -------------------------------------------------------

    def test_la_vendedora_no_arma_ni_toca_premios(self):
        with self.assertRaises(AccessError):
            self.asistente(usuario=self.vendedora, tipo='descuento', descuento=10.0)
        diez = self.env.ref('dcasa_socios.premio_desc_10')
        antes = (diez.puntos, diez.sequence, diez.active)
        cuantos = self.Premio.with_context(active_test=False).search_count([])
        como_vendedora = self.Premio.with_user(self.vendedora)
        with self.assertRaises(AccessError):
            como_vendedora.create({'name': 'Regalo', 'puntos': 900, 'tipo': 'producto'})
        for metodo, argumentos in (('write', [{'puntos': 1}]), ('unlink', []), ('action_archive', []),
                                   ('action_duplicar', []), ('web_resequence', [{}, 'sequence', 0])):
            with self.subTest(metodo=metodo), self.assertRaises(AccessError):
                call_kw(como_vendedora, metodo, [diez.ids, *argumentos], {})
        # Tampoco vuelve a ofrecer uno que Gerencia pausó.
        pausado = self.env.ref('dcasa_socios.premio_desc_25')
        pausado.active = False
        with self.assertRaises(AccessError):
            call_kw(como_vendedora, 'action_unarchive', [pausado.ids], {})
        self.assertFalse(pausado.active)
        self.assertEqual((diez.puntos, diez.sequence, diez.active), antes)
        self.assertEqual(self.Premio.with_context(active_test=False).search_count([]), cuantos)
        self.assertTrue(como_vendedora.browse(diez.id).name, 'Leer sí puede: cobra los premios en el mostrador')
        with self.assertRaises(AccessError):
            self.producto.with_user(self.vendedora).action_dcasa_ofrecer_como_premio()

    # --- El tablero: pausar, volver a ofrecer, duplicar y ordenar -----------------------------------

    def test_pausar_y_volver_a_ofrecer(self):
        diez = self.env.ref('dcasa_socios.premio_desc_10').with_user(self.gerente)
        call_kw(diez, 'action_archive', [diez.ids], {})
        self.assertFalse(diez.active)
        self.assertNotIn(diez, self.Premio._catalogo(), 'Pausado: el socio no lo ve')
        tablero = self.env.ref('dcasa_socios.action_dcasa_premios')
        self.assertIn("'active_test': False", tablero.context, 'El pausado sigue a la vista de Gerencia')
        call_kw(diez, 'action_unarchive', [diez.ids], {})
        self.assertTrue(diez.active)
        self.assertIn(diez, self.Premio._catalogo())

    def test_duplicar_deja_la_copia_pausada(self):
        diez = self.env.ref('dcasa_socios.premio_desc_10').with_user(self.gerente)
        accion = call_kw(diez, 'action_duplicar', [diez.ids], {})
        copia = self.Premio.with_context(active_test=False).browse(accion['res_id'])
        self.assertEqual((accion['res_model'], accion['view_mode']), ('dcasa.premio', 'form'))
        self.assertEqual(copia.name, '$10 de descuento (copia)')
        self.assertEqual((copia.puntos, copia.valor, copia.tipo), (diez.puntos, diez.valor, diez.tipo))
        self.assertFalse(copia.active, 'El cliente no ve dos iguales mientras se ajusta')
        self.assertFalse(copia.para_vendedores)

    def test_ordenar_arrastrando(self):
        cinco = self.env.ref('dcasa_socios.premio_desc_5')
        diez = self.env.ref('dcasa_socios.premio_desc_10')
        (diez | cinco).with_user(self.gerente).web_resequence({}, 'sequence', 0)
        self.assertLess(diez.sequence, cinco.sequence)
        ordenados = self.Premio.search([('id', 'in', (cinco | diez).ids)])
        self.assertEqual(ordenados[0], diez, 'El orden del tablero es el del modelo')

    def test_el_tablero_la_lista_y_la_ficha(self):
        accion = self.env.ref('dcasa_socios.action_dcasa_premios')
        self.assertEqual(accion.view_mode, 'kanban,list,form', 'Tablero primero; la lista sigue')
        vistas = self.Premio.with_user(self.gerente).get_views(
            [(False, 'kanban'), (False, 'list'), (False, 'form'), (False, 'search')])['views']
        tablero = etree.fromstring(vistas['kanban']['arch'])
        self.assertEqual(tablero.get('on_create'), 'dcasa_socios.action_dcasa_premio_nuevo',
                         '«Nuevo» abre el asistente guiado')
        self.assertTrue(tablero.xpath('//field[@name="sequence"][@widget="handle"]'), 'Se ordena arrastrando')
        self.assertTrue(tablero.xpath('//field[@name="image_512"]'), 'Con foto')
        botones = {boton.get('name') for boton in tablero.xpath('//button[@name]')}
        self.assertLessEqual({'action_archive', 'action_unarchive', 'action_duplicar'}, botones)
        cliente = self.env.ref('dcasa_socios.action_dcasa_premios_cliente')
        self.assertEqual((cliente.url, cliente.target), ('/socios/premios', 'new'))
        self.assertIn(str(cliente.id), botones, '«Así lo ve el cliente»')
        self.assertIn('Pausado', vistas['kanban']['arch'])
        lista = etree.fromstring(vistas['list']['arch'])
        self.assertTrue(lista.xpath('//field[@name="sequence"][@widget="handle"]'))
        ficha = vistas['form']['arch']
        for campo in ('explicacion', 'aviso_costo', 'aviso_canje'):
            self.assertIn(f'name="{campo}"', ficha)
        # Los premios de vendedores siguen con sus pantallas, y sus herencias siguen encontrando sus anclas.
        self.assertIn('name="para_vendedores"', ficha)
        self.assertTrue(self.env.ref('dcasa_socios.action_dcasa_premios_vendedores').view_mode.startswith('list'))

    def test_la_ficha_explica_y_avisa_como_el_asistente(self):
        reglas = R.cargar_reglas()
        diez = self.env.ref('dcasa_socios.premio_desc_10')
        self.assertEqual(diez.explicacion, self.Premio._texto_explicacion(diez.puntos, reglas))
        self.assertFalse(diez.aviso_costo)
        self.assertFalse(diez.aviso_canje)
        self.assertEqual(diez.puntos_sugeridos, R.puntos_para_centavos(1000, reglas))
        caro = self.Premio.create({'name': 'Sofá', 'tipo': 'producto', 'puntos': diez.puntos, 'costo': 300.0})
        self.assertIn('$300.00', caro.aviso_costo)
        muerto = self.Premio.create({'name': '$1', 'tipo': 'descuento', 'valor': 1,
                                     'puntos': R.puntos_para_centavos(100, reglas)})
        self.assertIn('nadie podría pedirlo', muerto.aviso_canje)
        self.assertFalse(muerto._se_puede_pedir(reglas))
        # Los premios de vendedores y el técnico del carrito tienen sus propias reglas: aquí no se les explica nada.
        libre = self.env.ref('dcasa_socios.premio_libre_web')
        self.assertFalse(libre.explicacion or libre.aviso_costo or libre.aviso_canje)

    # --- «Ofrecer como premio» desde la ficha del producto -----------------------------------------

    def test_el_boton_del_producto_abre_el_asistente_con_el_producto_puesto(self):
        for origen in (self.producto, self.producto.product_tmpl_id):
            with self.subTest(modelo=origen._name):
                accion = origen.with_user(self.gerente).action_dcasa_ofrecer_como_premio()
                self.assertEqual((accion['res_model'], accion['target']), ('dcasa.premio.wizard', 'new'))
                asistente = self.env['dcasa.premio.wizard'].with_user(self.gerente) \
                    .with_context(**accion['context']).create({})
                self.assertEqual((asistente.tipo, asistente.paso, asistente.product_id),
                                 ('producto', 'cual', self.producto))
                self.assertEqual(asistente.name, nombre_para_cliente(self.producto.name))
                self.assertEqual(asistente.costo, 40.0)
                self.assertGreater(asistente.puntos, 0)

    def test_el_boton_sale_en_la_ficha_del_producto_solo_a_gerencia(self):
        for modelo, vista in (('product.template', 'product.product_template_only_form_view'),
                              ('product.product', 'product.product_normal_form_view')):
            with self.subTest(modelo=modelo):
                identificador = self.env.ref(vista).id
                gerencia = self.env[modelo].with_user(self.gerente).get_view(identificador, 'form')['arch']
                self.assertIn('action_dcasa_ofrecer_como_premio', gerencia)
                vendedora = self.env[modelo].with_user(self.vendedora).get_view(identificador, 'form')['arch']
                self.assertNotIn('action_dcasa_ofrecer_como_premio', vendedora)


@tagged('post_install', '-at_install')
class TestCobrarPremioEnElMostrador(PremiosGerenciaCommon):
    """«Cobrar premio»: la venta ya dice quién es el cliente, así que sus descuentos pedidos salen para elegirlos."""

    def setUp(self):
        super().setUp()
        self.env['dcasa.movimiento']._asentar(self.padrino, 'ajuste', 3000, 'test', motivo='Saldo de prueba')
        self.diez = self.env.ref('dcasa_socios.premio_desc_10')
        self.orden = self.env['sale.order'].create({
            'partner_id': self.padrino.id,
            'user_id': self.vendedora.id,   # su venta: la vendedora solo escribe en las suyas
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1, 'price_unit': 100})],
        })

    def cobrar(self, **valores):
        return self.env['dcasa.cobrar.premio.wizard'].with_user(self.vendedora).new(
            dict(valores, order_id=self.orden.id))

    def test_ensena_los_descuentos_pedidos_del_cliente_y_llena_el_codigo(self):
        sin_nada = self.cobrar()
        self.assertFalse(sin_nada.hay_pendientes)
        canje = self.env['dcasa.canje']._pedir(self.padrino, self.diez)
        self.assertEqual(canje.display_name, f'{canje.codigo} · $10 de descuento', 'El código solo no dice qué es')
        asistente = self.cobrar()
        self.assertTrue(asistente.hay_pendientes)
        self.assertEqual(asistente.partner_id, self.padrino)
        dominio = [('partner_id', '=', asistente.partner_id.id), ('estado', '=', 'solicitado'),
                   ('premio_tipo', '=', 'descuento'), ('origen', '!=', 'web')]
        self.assertEqual(self.env['dcasa.canje'].with_user(self.vendedora).search(dominio), canje,
                         'La vendedora puede leer los pendientes de su cliente')
        asistente.pendiente_id = canje
        asistente._onchange_pendiente_id()
        self.assertEqual(asistente.codigo, canje.codigo)
        self.assertIn('$10 de descuento', asistente.resumen)
        self.assertIn('$10.00', asistente.resumen)
        self.assertFalse(asistente.problema)
        guardado = self.env['dcasa.cobrar.premio.wizard'].with_user(self.vendedora).create({
            'order_id': self.orden.id, 'pendiente_id': canje.id, 'codigo': asistente.codigo})
        guardado.action_confirmar()
        self.assertAlmostEqual(self.orden.amount_total, self.en_tienda - 10.0)

    def test_dice_por_que_un_codigo_no_sirve_antes_de_aplicar(self):
        self.assertIn('no existe', self.cobrar(codigo='ZZZZZZ').problema)
        self.assertFalse(self.cobrar(codigo='').problema)
        # De otro cliente: no se dice de quién ni qué premio es.
        self.cliente._dcasa_asegurar_ficha()
        self.env['dcasa.movimiento']._asentar(self.cliente, 'ajuste', 3000, 'test', motivo='Saldo de prueba')
        ajeno = self.env['dcasa.canje']._pedir(self.cliente, self.diez)
        de_otro = self.cobrar(codigo=ajeno.codigo)
        self.assertIn('otro cliente', de_otro.problema)
        self.assertNotIn(self.cliente.name, de_otro.problema)
        self.assertFalse(de_otro.resumen)
        # Un producto no se cobra en la venta: se entrega desde Canjes.
        cojin = self.Premio.create({'name': 'Cojín', 'tipo': 'producto', 'puntos': 600})
        producto = self.env['dcasa.canje']._pedir(self.padrino, cojin)
        self.assertIn('Entregar', self.cobrar(codigo=producto.codigo).problema)
        # Ya usado o cancelado.
        propio = self.env['dcasa.canje']._pedir(self.padrino, self.diez)
        propio._cancelar_por_socio()
        self.assertIn('ya no está pendiente', self.cobrar(codigo=propio.codigo.lower()).problema)

    def test_entregar_un_producto_desde_la_lista_de_canjes(self):
        """La vendedora entrega sin abrir la ficha, y encuentra el canje por código, nombre o celular."""
        lista = self.env.ref('dcasa_socios.view_dcasa_canje_list').arch_db
        self.assertIn('name="action_entregar"', lista)
        busqueda = etree.fromstring(self.env.ref('dcasa_socios.view_dcasa_canje_search').arch_db)
        campo = busqueda.xpath('//field[@name="codigo"]')[0]
        self.assertIn("('partner_id', 'ilike', self)", campo.get('filter_domain'))
        cojin = self.Premio.create({'name': 'Cojín', 'tipo': 'producto', 'puntos': 600})
        canje = self.env['dcasa.canje']._pedir(self.padrino, cojin)
        Canje = self.env['dcasa.canje'].with_user(self.vendedora)
        for texto in (canje.codigo.lower(), 'Ana P', '6000-0001'):
            with self.subTest(texto=texto):
                self.assertIn(canje, Canje.search(['|', ('codigo', 'ilike', texto), ('partner_id', 'ilike', texto)]))
        call_kw(Canje, 'action_entregar', [canje.ids], {})
        self.assertEqual(canje.estado, 'entregado')
