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
