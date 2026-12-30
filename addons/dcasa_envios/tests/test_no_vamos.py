"""«A dónde no vamos» (la persona dueña, 2026-12-30): lo que Gerencia pone en la lista se queda sin precio en todas
partes, y al archivarlo todo vuelve. Lugares y precios del fixture (inventados)."""
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import EnviosComun


@tagged('post_install', '-at_install')
class TestNoVamos(EnviosComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.importar()
        cls.env['dcasa.envio.tarifa'].search([], limit=1).with_user(cls.gerencia).action_aprobar()
        cls.Regla = cls.env['dcasa.envio.no.vamos'].with_user(cls.gerencia)

    def uno(self, nombre):
        return self.env['dcasa.envio.lugar'].search([('name', '=', nombre)], limit=1)

    def poner(self, nombre, alcance='lugar'):
        return self.Regla.create({'lugar_id': self.uno(nombre).id, 'alcance': alcance})

    def con_precio(self, nombre):
        """Lo que dice la calculadora (el índice en memoria) y lo que dice la ficha: siempre lo mismo."""
        datos = self.env['dcasa.envio.lugar'].buscar_para_cotizar(nombre, limite=200)['resultados']
        tarjeta = next(t for t in datos if t['nombre'] == nombre)
        ficha = self.env['dcasa.envio.tarifa'].cotizar_lugar(self.uno(nombre))
        self.assertEqual(tarjeta['con_precio'], ficha['con_precio'], nombre)
        self.assertEqual(tarjeta['no_vamos'], ficha.get('motivo') == 'no_vamos', nombre)
        return tarjeta['con_precio']

    def test_cada_alcance_cubre_lo_suyo_y_nada_mas(self):
        for alcance, sin, con in (
                ('lugar', ['Costa Inventada'], ['Santa Prueba', 'Juan Ejemplo']),
                ('corregimiento', ['Costa Inventada', 'Santa Prueba'], ['Juan Ejemplo', 'Amelia Ficticia']),
                ('distrito', ['Costa Inventada', 'Juan Ejemplo'], ['Amelia Ficticia', 'Villa Prueba']),
                ('provincia', ['Costa Inventada', 'Juan Ejemplo', 'Amelia Ficticia'], ['Villa Prueba',
                                                                                      'Barrio Simulado'])):
            with self.subTest(alcance=alcance):
                regla = self.poner('Costa Inventada', alcance)
                for nombre in sin:
                    self.assertFalse(self.con_precio(nombre), nombre)
                for nombre in con:
                    self.assertTrue(self.con_precio(nombre), nombre)
                regla.active = False
                for nombre in sin + con:
                    self.assertTrue(self.con_precio(nombre), 'al archivarla, el precio vuelve solo')

    def test_la_ficha_dice_que_no_vamos_y_cuantos_cubre(self):
        regla = self.poner('Costa Inventada', 'provincia')
        self.assertEqual(regla.name, 'Toda la provincia de Panamá')
        self.assertEqual(regla.cuantos, self.env['dcasa.envio.lugar'].search_count([('prov', '=', 'Panamá')]))
        costa = self.uno('Costa Inventada')
        costa.invalidate_recordset()
        self.assertEqual((costa.precio_envio_txt, costa.precio_envio), ('No vamos', 0.0))
        self.assertEqual(costa.estado, 'ok', 'lo que se sabe del camino no se pierde')

    def test_un_lugar_nuevo_en_la_zona_tambien_queda_cubierto(self):
        self.poner('Barrio Simulado', 'distrito')
        self.env['dcasa.envio.lugar'].with_user(self.gerencia).create(
            {'name': 'Residencial Recién Hecho', 'dist': 'Colón', 'tipo': 'barrio', 'km': 91})
        self.assertFalse(self.con_precio('Residencial Recién Hecho'))

    def test_no_se_repite_y_solo_la_llena_gerencia(self):
        self.poner('Costa Inventada', 'distrito')
        with self.assertRaises(ValidationError):
            self.poner('Juan Ejemplo', 'distrito')          # otro lugar del mismo distrito: es la misma regla
        with self.assertRaises(AccessError):
            self.env['dcasa.envio.no.vamos'].with_user(self.vendedora).create({'lugar_id': self.uno('Villa Prueba').id})
        self.assertTrue(self.env['dcasa.envio.no.vamos'].with_user(self.vendedora).search([]), 'el equipo la ve')
        with self.assertRaises(AccessError):
            self.env['dcasa.envio.no.vamos'].with_user(self.portal).search([])

    def test_brian_y_los_choferes_lo_dicen(self):
        self.poner('Costa Inventada')
        datos = self.env['brian.herramientas'].with_user(self.vendedora)._h_cotizar_envio(lugar='Costa Inventada')
        self.assertIn('no vamos', datos['lugares'][0]['precio'])
        chofer = self.env['dcasa.envio.lugar'].sudo()._choferes_buscar('Costa Inventada')['resultados'][0]
        self.assertEqual(chofer['precio'], '')
        self.assertIn('no vamos', chofer['aviso'])
