"""Las reglas de «Mis entregas» sin base de datos: los estados y sus pasos, la nota de cada resultado, la lista blanca
de lo que ve el chofer y el texto de los kilómetros."""
from odoo.tests import BaseCase, tagged

from ..motor import reglas


@tagged('post_install', '-at_install')
class TestReglasDeLosChoferes(BaseCase):

    def test_los_estados_y_sus_pasos(self):
        estados = {clave for clave, _ in reglas.ESTADOS}
        self.assertEqual(estados, {'pendiente', 'disponible', 'tomada', 'entregada', 'no_estuvo', 'devuelta',
                                   'cancelada'})
        for de, a in reglas.TRANSICIONES:
            self.assertIn(de, estados)
            self.assertIn(a, estados)
        # Lo que sí.
        for de, a in (('pendiente', 'disponible'), ('disponible', 'tomada'), ('tomada', 'tomada'),
                      ('tomada', 'disponible'),
                      ('tomada', 'entregada'), ('tomada', 'no_estuvo'), ('tomada', 'devuelta'),
                      ('no_estuvo', 'disponible'), ('disponible', 'cancelada')):
            self.assertTrue(reglas.puede_pasar(de, a), f'{de} → {a}')
        # Lo que no: nadie entrega lo que nadie tomó, nada sale de entregada o devuelta, y no se salta un paso.
        for de, a in (('disponible', 'entregada'), ('disponible', 'devuelta'), ('pendiente', 'tomada'),
                      ('entregada', 'disponible'), ('entregada', 'tomada'), ('devuelta', 'disponible'),
                      ('devuelta', 'tomada'), ('cancelada', 'disponible'), ('no_estuvo', 'tomada'),
                      ('no_estuvo', 'entregada'), ('tomada', 'pendiente')):
            self.assertFalse(reglas.puede_pasar(de, a), f'{de} → {a}')

    def test_las_tres_maneras_de_cerrar_y_su_nota(self):
        self.assertEqual(set(reglas.RESULTADOS), {'entregada', 'no_estuvo', 'devuelta'})
        self.assertIsNone(reglas.problema_de_nota('entregada', ''), 'al entregar, la nota es opcional')
        self.assertIsNone(reglas.problema_de_nota('entregada', 'Lo recibió Rosa'))
        for resultado in ('no_estuvo', 'devuelta'):
            self.assertEqual(reglas.problema_de_nota(resultado, ''), reglas.MENSAJE_NOTA)
            self.assertEqual(reglas.problema_de_nota(resultado, '   \n  '), reglas.MENSAJE_NOTA)
            self.assertEqual(reglas.problema_de_nota(resultado, 'ab'), reglas.MENSAJE_NOTA)
            self.assertIsNone(reglas.problema_de_nota(resultado, 'No contestaron'))
        self.assertIn('qué quieres marcar', reglas.problema_de_nota('perdida', 'nota'))
        self.assertIn('qué quieres marcar', reglas.problema_de_nota(None, 'nota'))

    def test_la_nota_se_limpia(self):
        self.assertEqual(reglas.nota_limpia('  hola \n\n mundo\t!  '), 'hola mundo !')
        self.assertEqual(reglas.nota_limpia('a\x00b\x07c'), 'a b c')
        self.assertEqual(len(reglas.nota_limpia('x' * 2000)), reglas.MAX_NOTA)
        for no_es_texto in (None, 5, b'bytes', ['lista']):
            self.assertEqual(reglas.nota_limpia(no_es_texto), '')

    def test_los_kilometros_en_palabras(self):
        self.assertEqual(reglas.km_txt(12), '12 km')
        self.assertEqual(reglas.km_txt(12.5), '12,5 km')
        self.assertEqual(reglas.km_txt(12.04), '12 km')
        self.assertEqual(reglas.km_txt(0.8), '0,8 km')
        for nada in (0, -3, None, True, 'doce', 0.0, float('nan'), float('inf')):
            self.assertEqual(reglas.km_txt(nada), '', nada)

    def test_el_orden_de_la_lista_es_por_cercania_y_zona(self):
        llave = reglas.clave_de_cercania
        pedidos = [(40, 'Zona Lejana', 1), (3, 'Barrio Cercano', 2), (12.5, 'Barrio Medio', 3),
                   (3, 'Barrio Cercano', 4), (None, 'Sin Kilómetros', 5), (0, 'Árbol Sin Km', 6), (3, 'Atrás', 7)]
        orden = [n for _km, _zona, n in sorted(pedidos, key=lambda p: llave(*p))]
        # Primero lo más cerca de la tienda; con los mismos km, por nombre de zona (sin acentos) y, ya en la misma zona,
        # por orden de llegada; al final lo que no trae km (por zona).
        self.assertEqual(orden, [7, 2, 4, 3, 1, 6, 5])
        # La misma zona queda junta aunque llegaran mezcladas.
        mezcladas = [(3, 'B', 1), (12, 'A', 2), (3, 'B', 3), (12, 'A', 4)]
        self.assertEqual([n for _k, _z, n in sorted(mezcladas, key=lambda p: llave(*p))], [1, 3, 2, 4])
        # Sin zona ni km no revienta (cosas raras que no son número ni texto).
        for km, zona in ((None, None), (float('nan'), 5), (True, ''), ('12', b'x'), (-1, [])):
            self.assertEqual(llave(km, zona)[0], 1, 'sin km usable va al final')
        self.assertLess(llave(0.5, 'a'), llave(1, 'a'))

    def test_la_lista_blanca_no_deja_pasar_dinero_ni_ventas(self):
        permitidas = set(reglas.CLAVES_DISPONIBLE) | set(reglas.CLAVES_TOMADA) | set(reglas.CLAVES_HISTORIAL)
        for prohibida in ('precio', 'total', 'monto', 'saldo', 'factura', 'venta', 'pedido', 'order_id', 'vendedora',
                          'chat', 'correo', 'email', 'cedula', 'amount_total', 'cliente_id', 'partner_id'):
            self.assertNotIn(prohibida, permitidas)
        # La vista previa (antes de tomar) no lleva nada del cliente.
        for privada in ('cliente', 'direccion', 'telefono', 'telefono_tel', 'avisar_llegue', 'referencia', 'recibe',
                        'waze', 'google', 'respaldo', 'foto_casa'):
            self.assertNotIn(privada, reglas.CLAVES_DISPONIBLE)
            self.assertNotIn(privada, reglas.CLAVES_HISTORIAL)
            self.assertIn(privada, reglas.CLAVES_TOMADA)

    def test_recortar_deja_solo_lo_permitido(self):
        datos = {'codigo': 'abc', 'numero': 'ENT-00001', 'zona': 'Aquí', 'precio': '$99', 'telefono': '6000-0000',
                 'order_id': 7}
        self.assertEqual(reglas.recortar(datos, reglas.CLAVES_DISPONIBLE),
                         {'codigo': 'abc', 'numero': 'ENT-00001', 'zona': 'Aquí'})
        self.assertEqual(reglas.recortar({}, reglas.CLAVES_TOMADA), {})
