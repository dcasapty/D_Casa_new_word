"""Las reglas de «Mis entregas» sin base de datos: los estados y sus pasos, la nota de cada resultado, la lista blanca
de lo que ve el chofer y el texto de los kilómetros."""
from datetime import datetime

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

    # -- «Mandar al chofer»: modo, orden de la lista, «llegó hace…», piezas y el aviso (tanda 5, 2026-12-11) -----------

    def test_el_modo_de_fabrica_es_solo_lo_que_manda_la_zona(self):
        self.assertEqual(reglas.MODO_OFRECER_DE_FABRICA, 'zona')
        self.assertEqual({clave for clave, _ in reglas.MODOS_OFRECER}, {'zona', 'todos'})
        self.assertEqual(reglas.modo_ofrecer_vigente('todos'), 'todos')
        self.assertEqual(reglas.modo_ofrecer_vigente('zona'), 'zona')
        for raro in (None, '', 'cualquiera', 5, ['todos'], True):
            self.assertEqual(reglas.modo_ofrecer_vigente(raro), 'zona', 'lo que no sirve vale como el de fábrica')
            self.assertFalse(reglas.modo_ofrecer_valido(raro))

    def test_el_orden_de_fabrica_es_por_cercania_y_un_orden_raro_cuenta_como_de_fabrica(self):
        self.assertEqual(reglas.ORDEN_LISTA_DE_FABRICA, 'cercania')
        self.assertEqual({clave for clave, _ in reglas.ORDENES_LISTA}, {'cercania', 'antiguo', 'lejos'})
        pedidos = [(40, 'Lejana', 1), (3, 'Cercana', 2), (12.5, 'Media', 3)]
        for orden in ('cercania', None, 'rarisimo', 7):
            llaves = [reglas.clave_de_orden(orden, km, zona, None, n) for km, zona, n in pedidos]
            esperado = [reglas.clave_de_cercania(km, zona, n) for km, zona, n in pedidos]
            self.assertEqual(llaves, esperado, f'{orden!r} es el orden de siempre')

    def test_mas_antiguo_primero_y_mas_lejos_primero(self):
        base = datetime(2026, 12, 11, 12, 0)
        pedidos = [  # (km, zona, cuándo llegó, n)
            (3, 'Cercana', datetime(2026, 12, 11, 15, 0), 1), (40, 'Lejana', datetime(2026, 12, 11, 13, 0), 2),
            (12.5, 'Media', base, 3), (None, 'Sin km', datetime(2026, 12, 11, 11, 0), 4),
            (12.5, 'Media', None, 5)]
        antiguo = sorted(pedidos, key=lambda p: reglas.clave_de_orden('antiguo', p[0], p[1], p[2], p[3]))
        self.assertEqual([p[3] for p in antiguo], [4, 3, 2, 1, 5], 'el que llegó primero arriba; sin fecha al final')
        lejos = sorted(pedidos, key=lambda p: reglas.clave_de_orden('lejos', p[0], p[1], p[2], p[3]))
        self.assertEqual([p[3] for p in lejos], [2, 3, 5, 1, 4],
                         'lo más lejos arriba, la misma zona junta, sin km al final')
        mismo_instante = [reglas.clave_de_orden('antiguo', 1, 'a', base, n) for n in (9, 3)]
        self.assertLess(mismo_instante[1], mismo_instante[0],
                        'si llegaron a la vez, por orden de llegada (el desempate)')
        for rara in (True, 'ayer', 5, object()):
            self.assertEqual(reglas.clave_de_orden('antiguo', 1, 'a', rara, 1)[0], 1, 'una fecha rara no revienta')

    def test_llego_hace_en_palabras(self):
        self.assertEqual(reglas.llego_hace(0), 'llegó ahora')
        self.assertEqual(reglas.llego_hace(59), 'llegó ahora')
        self.assertEqual(reglas.llego_hace(60), 'llegó hace 1 min')
        self.assertEqual(reglas.llego_hace(59 * 60), 'llegó hace 59 min')
        self.assertEqual(reglas.llego_hace(3600), 'llegó hace 1 h')
        self.assertEqual(reglas.llego_hace(23 * 3600 + 59), 'llegó hace 23 h')
        self.assertEqual(reglas.llego_hace(24 * 3600), 'llegó hace 1 día')
        self.assertEqual(reglas.llego_hace(3 * 24 * 3600), 'llegó hace 3 días')
        self.assertEqual(reglas.llego_hace(-50), 'llegó ahora', 'un reloj raro no da números negativos')
        for nada in (None, True, 'hace rato', float('nan'), float('inf')):
            self.assertEqual(reglas.llego_hace(nada), '', nada)

    def test_las_piezas_en_palabras(self):
        self.assertEqual(reglas.piezas_txt([2, 1]), '3 piezas')
        self.assertEqual(reglas.piezas_txt([1]), '1 pieza')
        self.assertEqual(reglas.piezas_txt([2.5]), '2,5 piezas')
        self.assertEqual(reglas.piezas_txt([1.0, 2.0]), '3 piezas')
        for nada in ([], None, [0], [-3], [True, None, 'x', float('nan')]):
            self.assertEqual(reglas.piezas_txt(nada), '', nada)

    def test_el_texto_del_aviso_es_fijo_y_no_lleva_nada_del_cliente(self):
        self.assertEqual(reglas.texto_aviso_chofer('Alejandro Flores', ['ENT-00012'], 'Barrio Colón, La Chorrera'),
                         'Hola Alejandro, hay un pedido nuevo en el sistema: ENT-00012, zona Barrio Colón, '
                         'La Chorrera.')
        self.assertEqual(reglas.texto_aviso_chofer('Alejandro Flores', ['ENT-00012', 'ENT-00013'], ''),
                         'Hola Alejandro, hay pedidos nuevos en el sistema: ENT-00012 y ENT-00013.')
        self.assertEqual(reglas.texto_aviso_chofer('A', ['ENT-1', 'ENT-2', 'ENT-3'], 'Z'),
                         'Hola A, hay pedidos nuevos en el sistema: ENT-1, ENT-2 y ENT-3, zona Z.')
        self.assertEqual(reglas.texto_aviso_chofer('', [], None), 'Hola, hay un pedido nuevo en el sistema.')
        self.assertEqual(reglas.texto_aviso_chofer(None, None, 5), 'Hola, hay un pedido nuevo en el sistema.')

    def test_las_claves_nuevas_de_la_lista_no_traen_dinero(self):
        self.assertIn('llego', reglas.CLAVES_DISPONIBLE)
        self.assertIn('piezas', reglas.CLAVES_DISPONIBLE)
        for clave in ('llego', 'piezas'):
            self.assertIn(clave, reglas.CLAVES_TOMADA, 'lo que ve antes de tomar, lo ve también tomado')
            self.assertNotIn(clave, reglas.CLAVES_HISTORIAL)
