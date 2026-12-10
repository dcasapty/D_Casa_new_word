"""La vista pública del catálogo: búsqueda por palabras, etiquetas de existencias y precio «+ ITBMS»."""
from odoo.tests import BaseCase, tagged

from ..models import publico as P


@tagged('post_install', '-at_install')
class TestBusqueda(BaseCase):

    def test_normalizar_quita_acentos_y_mayusculas(self):
        self.assertEqual(P.normalizar('Colchón QUEEN'), 'colchon queen')
        self.assertEqual(P.normalizar(None), '')

    def test_raiz_singulariza(self):
        self.assertEqual(P.raiz('colchones'), 'colchon')
        self.assertEqual(P.raiz('camas'), 'cama')
        self.assertEqual(P.raiz('sofas'), 'sofa')
        self.assertEqual(P.raiz('mesa'), 'mesa')
        self.assertEqual(P.raiz('es'), 'es')

    def test_palabras_ignoran_signos(self):
        self.assertEqual(P.palabras('¿Tienen camas QUEEN?'), ['tienen', 'cama', 'queen'])
        self.assertEqual(P.palabras('SOF-001'), ['sof', '001'])
        self.assertEqual(P.palabras('???'), [])

    def test_puntuar_exige_todas_las_palabras(self):
        self.assertGreater(P.puntuar('cama queen', 'CAMA TAPIZADA GREY', '888Q', 'Camas Queen'), 0)
        self.assertEqual(P.puntuar('cama king', 'CAMA TAPIZADA GREY', '888Q', 'Camas Queen'), 0)
        self.assertEqual(P.puntuar('', 'CAMA', '', ''), 0)

    def test_puntuar_no_distingue_acentos_ni_plural(self):
        self.assertGreater(P.puntuar('colchón queen', 'COLCHON FIRST CLASS', 'LTSC-07', 'Colchones Queen'), 0)
        self.assertGreater(P.puntuar('colchones', 'COLCHON FIRST CLASS', '', ''), 0)

    def test_el_codigo_exacto_gana(self):
        exacto = P.puntuar('SOF-001', 'Sofá gris', 'SOF-001 SOF-001-G', '')
        por_nombre = P.puntuar('sofa', 'Sofá gris', 'SOF-001', '')
        self.assertEqual(exacto, 1000)
        self.assertGreater(exacto, por_nombre)

    def test_el_nombre_pesa_mas_que_las_categorias(self):
        self.assertGreater(P.puntuar('sofa', 'SOFA GRIS', '', ''), P.puntuar('sofa', 'Mesa', '', 'Sofas'))

    def test_los_colores_valen_en_espanol_o_en_ingles(self):
        oscuro = ('CAMA FULL DARK GREY 6220', '6220-DG', 'Camas')
        claro = ('CAMA FULL LIGHT GREY 6220', '6220-LG', 'Camas')
        negra = ('Cama Full Black UP004', 'UP004', 'Camas')

        def encuentra(consulta):
            return {fila[0] for fila in (oscuro, claro, negra) if P.puntuar(consulta, *fila)}

        grises = {oscuro[0], claro[0]}
        self.assertEqual(encuentra('cama full gris'), grises)
        self.assertEqual(encuentra('CAMA FULL GRÍS'), grises, 'sin importar acentos ni mayúsculas')
        self.assertEqual(encuentra('camas grises'), grises, 'también en plural')
        self.assertEqual(encuentra('cama full grey'), grises, 'lo que ya funcionaba sigue igual')
        self.assertEqual(encuentra('gris oscuro'), {oscuro[0]})
        self.assertEqual(encuentra('gris oscura'), {oscuro[0]})
        self.assertEqual(encuentra('gris claro'), {claro[0]})
        self.assertEqual(encuentra('gris ligth'), {claro[0]}, 'la falta de ortografía de las fichas viejas')
        self.assertEqual(encuentra('cama full negra'), {negra[0]})
        self.assertEqual(encuentra('cama negro'), {negra[0]})
        self.assertEqual(encuentra('cama blanca'), set(), 'un color que no hay no trae nada')
        # Y al revés: el cliente escribe en inglés y la ficha está en español.
        self.assertGreater(P.puntuar('sofa grey', 'SOFÁ GRIS', '', ''), 0)
        self.assertGreater(P.puntuar('sofa pink', 'Sofá Rosado', '', ''), 0)
        self.assertGreater(P.puntuar('mesa brown', 'MESA CAFÉ', '', ''), 0)
        self.assertGreater(P.puntuar('cama gris', 'CAMA', '', 'Color: Gray'), 0, 'el color de la variante cuenta')

    def test_un_color_traducido_cuenta_solo_como_palabra_entera(self):
        self.assertEqual(P.puntuar('cortina negra', 'CORTINA BLACKOUT', '', ''), 0)
        self.assertEqual(P.puntuar('perro gris', 'PERRO GREYHOUND', '', ''), 0)
        self.assertGreater(P.puntuar('sofas azules', 'SOFAS BLUES', '', ''), 0, 'el plural del color sí cuenta')
        self.assertGreater(P.puntuar('cortina black', 'CORTINA BLACKOUT', '', ''), 0,
                           'lo que escribe el cliente vale como siempre, también dentro de otra palabra')

    def test_lee_el_precio_que_dice_el_cliente(self):
        self.assertEqual(P.precio_en_texto('la de 79'), (79.0, ''))
        self.assertEqual(P.precio_en_texto('¿todavía tienen la de $74.99?'), (74.99, 'todavia tienen'))
        self.assertEqual(P.precio_en_texto('cama full $ 79,99'), (79.99, 'cama full'))
        self.assertEqual(P.precio_en_texto('cuesta 1,299.50 dólares más ITBMS'), (1299.5, ''))
        self.assertEqual(P.precio_en_texto('la 6220 de 79'), (79.0, '6220'), 'el último número es el precio')
        self.assertEqual(P.precio_en_texto('UP004'), (None, 'UP004'), 'un código no es un precio')
        self.assertEqual(P.precio_en_texto('la de 79', solo_con_signo=True), (None, 'la de 79'))
        self.assertEqual(P.precio_en_texto('la de $79', solo_con_signo=True), (79.0, ''))
        self.assertEqual(P.precio_en_texto(None), (None, ''))

    def test_mismo_precio_a_un_dolar_o_menos(self):
        self.assertTrue(P.mismo_precio(79, 79.99))
        self.assertTrue(P.mismo_precio(78.99, 79.99))
        self.assertFalse(P.mismo_precio(78.98, 79.99))
        self.assertTrue(P.mismo_precio(74.99, 74.99, 79.99), 'el de ahora o el normal')
        self.assertTrue(P.mismo_precio(79.99, 74.99, 79.99))
        self.assertFalse(P.mismo_precio(79.99, 74.99, None))

    def test_limite_seguro(self):
        self.assertEqual(P.limite_seguro(None), P.LIMITE_POR_DEFECTO)
        self.assertEqual(P.limite_seguro('abc'), P.LIMITE_POR_DEFECTO)
        self.assertEqual(P.limite_seguro(0), 1)
        self.assertEqual(P.limite_seguro(100), P.LIMITE_MAXIMO)
        self.assertEqual(P.limite_seguro('3'), 3)


@tagged('post_install', '-at_install')
class TestEtiquetas(BaseCase):

    def test_existencias_son_una_etiqueta_nunca_el_numero(self):
        self.assertEqual(P.etiqueta_existencias(0), 'agotado')
        self.assertEqual(P.etiqueta_existencias(-3), 'agotado')
        self.assertEqual(P.etiqueta_existencias(None), 'agotado')
        self.assertEqual(P.etiqueta_existencias(3), 'pocas')
        self.assertEqual(P.etiqueta_existencias(5), 'pocas')       # el umbral cuenta como «pocas»
        self.assertEqual(P.etiqueta_existencias(6), 'disponible')
        self.assertEqual(P.etiqueta_existencias(500), 'disponible')
        for libres in (0, 1, 7, 99, 1000):
            self.assertIn(P.etiqueta_existencias(libres), P.ETIQUETAS_EXISTENCIAS)

    def test_el_umbral_es_el_de_la_tienda(self):
        self.assertEqual(P.etiqueta_existencias(8, umbral=10), 'pocas')
        self.assertEqual(P.etiqueta_existencias(11, umbral=10), 'disponible')

    def test_sin_inventario_se_muestra_como_la_tienda(self):
        self.assertEqual(P.etiqueta_existencias(0, controla_inventario=False), 'disponible')

    def test_precio_siempre_con_itbms(self):
        self.assertEqual(P.precio_texto(349.99), '$349.99 + ITBMS')
        self.assertEqual(P.precio_texto(1299.5), '$1,299.50 + ITBMS')
        self.assertEqual(P.precio_texto(10, mas_itbms=False), '$10.00')

    def test_recortar(self):
        self.assertEqual(P.recortar('  hola   mundo  '), 'hola mundo')
        self.assertEqual(len(P.recortar('x' * 1000, 50)), 50)
        self.assertTrue(P.recortar('x' * 1000, 50).endswith('…'))
