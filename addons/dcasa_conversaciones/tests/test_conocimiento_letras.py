"""Las letras de cada nota del conocimiento (pedido de Grok, 2026-12-11: «mi nota se corta»): de fábrica son 3000
(decisión del dueño, 2026-12-12; antes 2000), lo que Juan lee de cada entrada y lo que Brian deja escribir; se puede
cambiar en Ajustes de Juan de 2000 a 5000.
Lo que Juan lee y lo que se deja escribir son SIEMPRE la misma cifra (si no, una nota larga se escribiría y Juan la
leería cortada). Los textos son inventados."""
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from ..models.ajustes import CONOCIMIENTO_LETRAS_DE_FABRICA, CONOCIMIENTO_LETRAS_MAXIMO, CONOCIMIENTO_LETRAS_MINIMO
from ..models.conocimiento import MAX_CONTENIDO
from ..models.herramientas_conocimiento import MAX_RESPUESTA
from ..models.herramientas_juan import MAX_CONOCIMIENTO
from .common import JuanCase


@tagged('post_install', '-at_install')
class TestLetrasDelConocimiento(JuanCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['dcasa.conocimiento'].search([]).unlink()   # solo las de la prueba (se deshace al terminar)

    def setUp(self):
        super().setUp()
        self.ajustes = self.env['dcasa.juan.ajustes'].obtener()

    def brian(self, nombre, argumentos=None, usuario=None):
        return self.env['brian.herramientas'].with_user(usuario or self.gerente).ejecutar(
            nombre, argumentos or {}, canal='mcp')

    def error(self, respuesta):
        self.assertFalse(respuesta.get('ok'), respuesta)
        return respuesta['error']

    def juan_lee(self, consulta):
        respuesta = self.env['brian.herramientas'].with_user(self.juan).ejecutar(
            'juan_buscar_conocimiento', {'consulta': consulta}, canal='juan')
        self.assertTrue(respuesta.get('ok'), respuesta)
        return respuesta['datos']['resultados']

    # ------------------------------------------------------------------
    # De fábrica todo sigue igual
    # ------------------------------------------------------------------

    def test_de_fabrica_son_3000(self):
        self.assertEqual((CONOCIMIENTO_LETRAS_DE_FABRICA, MAX_CONOCIMIENTO, MAX_RESPUESTA), (3000, 3000, 3000))
        self.assertEqual(MAX_CONOCIMIENTO, CONOCIMIENTO_LETRAS_DE_FABRICA, 'la constante de Juan y la del ajuste')
        self.assertEqual(self.ajustes.conocimiento_max_letras, 3000)
        self.assertEqual(self.ajustes.conocimiento_letras(), 3000)
        self.assertEqual(CONOCIMIENTO_LETRAS_MINIMO, 2000, 'el piso siguen siendo las 2000 de antes')
        self.assertEqual(CONOCIMIENTO_LETRAS_MAXIMO, MAX_CONTENIDO, 'el tope duro es lo que admite una entrada')

    def test_de_fabrica_el_error_dice_cuanto_es_el_maximo(self):
        error = self.error(self.brian('ensenar_a_juan', {'tema': 'Zzlarga', 'respuesta': 'x' * 3001}))
        self.assertIn('hasta 3000 letras (trae 3001)', error)
        self.assertIn('Parte el tema en dos', error)
        self.assertFalse(self.env['dcasa.conocimiento'].search([('titulo', '=', 'Zzlarga')]))
        self.assertTrue(self.brian('ensenar_a_juan', {'tema': 'Zzjusta', 'respuesta': 'x' * 3000})['ok'])

    def test_de_fabrica_juan_lee_las_primeras_3000(self):
        self.env['dcasa.conocimiento'].create({'titulo': 'Zzcatalogo', 'contenido': 'zzcatalogo ' + 'y' * 3989})
        (resultado,) = self.juan_lee('zzcatalogo')
        self.assertEqual(len(resultado['contenido']), 3000)

    def test_bajarlo_a_2000_vuelve_a_lo_de_antes(self):
        """Quien prefiera las 2000 de siempre las puede poner: el piso no cambió."""
        self.ajustes.conocimiento_max_letras = 2000
        self.assertEqual(self.ajustes.conocimiento_letras(), 2000)
        self.env['dcasa.conocimiento'].create({'titulo': 'Zzcatalogo', 'contenido': 'zzcatalogo ' + 'y' * 2989})
        (resultado,) = self.juan_lee('zzcatalogo')
        self.assertEqual(len(resultado['contenido']), 2000)
        error = self.error(self.brian('ensenar_a_juan', {'tema': 'Zzlarga', 'respuesta': 'x' * 2001}))
        self.assertIn('hasta 2000 letras (trae 2001)', error)

    # ------------------------------------------------------------------
    # Con la cifra puesta
    # ------------------------------------------------------------------

    def test_subida_a_3500_se_escribe_y_juan_lo_lee_entero(self):
        self.ajustes.conocimiento_max_letras = 3500
        texto = 'zzcatalogo ' + 'y' * 3389   # 3400 letras: más de las de fábrica, menos que las puestas
        datos = self.brian('ensenar_a_juan', {'tema': 'Zzcatalogo', 'respuesta': texto})
        self.assertTrue(datos['ok'], datos)
        entrada = self.env['dcasa.conocimiento'].search([('titulo', '=', 'Zzcatalogo')])
        self.assertEqual(len(entrada.contenido), 3400)
        (resultado,) = self.juan_lee('zzcatalogo')
        self.assertEqual(resultado['contenido'], texto, 'Juan lo lee entero: lo escrito y lo leído van juntos')
        # El máximo es el nuevo y el error lo dice.
        error = self.error(self.brian('cambiar_conocimiento', {
            'entrada': str(entrada.id), 'contenido': 'x' * 3501}))
        self.assertIn('hasta 3500 letras (trae 3501)', error)
        self.assertEqual(len(entrada.contenido), 3400, 'no se escribió')
        self.assertTrue(self.brian('cambiar_conocimiento', {
            'entrada': str(entrada.id), 'contenido': 'x' * 3500})['ok'])

    def test_ver_conocimiento_avisa_con_la_cifra_de_verdad(self):
        larga = self.env['dcasa.conocimiento'].create({'titulo': 'Zzlarga', 'contenido': 'x' * 3600})
        fila = self.brian('ver_conocimiento', {'buscar': str(larga.id)})['datos']['entradas'][0]
        self.assertIn('lee solo las primeras 3000', fila['juan_no_lee_todo'])
        self.ajustes.conocimiento_max_letras = 4000
        fila = self.brian('ver_conocimiento', {'buscar': str(larga.id)})['datos']['entradas'][0]
        self.assertNotIn('juan_no_lee_todo', fila, 'ya la lee entera')

    def test_lo_que_ya_estaba_escrito_no_cambia(self):
        corta = self.env['dcasa.conocimiento'].create({'titulo': 'Zzcorta', 'contenido': 'zzcorta hola'})
        self.ajustes.conocimiento_max_letras = 5000
        self.assertEqual(corta.contenido, 'zzcorta hola')
        self.assertEqual(self.juan_lee('zzcorta')[0]['contenido'], 'zzcorta hola')

    # ------------------------------------------------------------------
    # El tope duro
    # ------------------------------------------------------------------

    def test_solo_acepta_de_2000_a_5000(self):
        for malo in (0, -1, 1999, 5001, 100000):
            with self.subTest(malo), self.assertRaisesRegex(ValidationError, '2000 .* 5000'):
                with self.env.cr.savepoint():
                    self.ajustes.conocimiento_max_letras = malo
        self.ajustes.conocimiento_max_letras = 5000
        error = self.error(self.brian('ensenar_a_juan', {'tema': 'Zzlarga', 'respuesta': 'x' * 5001}))
        self.assertIn('hasta 5000 letras (trae 5001)', error)

    def test_aunque_se_salten_la_validacion_con_sql_manda_el_tope(self):
        """Vacío (0) = las de fábrica (3000); por debajo del piso, el piso (2000); por encima del tope, el tope."""
        for valor, esperado in ((0, 3000), (10, 2000), (999999, 5000)):
            self.env.cr.execute('UPDATE dcasa_juan_ajustes SET conocimiento_max_letras = %s WHERE id = %s',
                                [valor, self.ajustes.id])
            self.ajustes.invalidate_recordset(['conocimiento_max_letras'])
            self.assertEqual(self.ajustes.conocimiento_letras(), esperado, valor)

    def test_quien_no_es_gerencia_no_gana_nada_con_el_tope_alto(self):
        """Subir el máximo no abre la herramienta: una vendedora (y Juan) siguen sin poder enseñar."""
        self.ajustes.conocimiento_max_letras = 5000
        for usuario in (self.vendedora, self.juan):
            self.assertFalse(self.brian('ensenar_a_juan', {'tema': 'Zzotra', 'respuesta': 'x'}, usuario).get('ok'))
        self.assertFalse(self.env['dcasa.conocimiento'].search([('titulo', '=', 'Zzotra')]))
