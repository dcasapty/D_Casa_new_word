"""El texto de un correo libre, sin base de datos: qué se limpia, qué no se deja guardar, los datos de cada persona y
cómo queda en el correo (HTML seguro: cada letra escapada; solo párrafos, negrita y enlaces a la web de D'CASA)."""
from markupsafe import Markup

from odoo.tests import BaseCase, tagged

from ..models import texto_libre as T


def del_sitio(direccion):
    """Como ``dcasa.camila._enlace_del_sitio`` con la web en https://dcasapty.com."""
    if direccion.startswith('/') and not direccion.startswith('//'):
        return 'https://dcasapty.com' + direccion
    return direccion if direccion.startswith('https://dcasapty.com/') else None


@tagged('post_install', '-at_install')
class TestTextoLibre(BaseCase):

    def test_limpiar_conserva_los_parrafos_y_quita_lo_invisible(self):
        self.assertEqual(T.limpiar('Hola  mundo \r\n\r\n\r\n\r\nSegundo\tpárrafo \n línea dos'),
                         'Hola mundo\n\nSegundo párrafo\nlínea dos')
        self.assertEqual(T.limpiar('re\u200bmate'), 'remate', 'El ancho cero se quita: la revisión ve la palabra')
        self.assertEqual(T.limpiar('a\x00b\u202ec'), 'abc')
        self.assertEqual(T.limpiar_linea('Un\ntítulo  largo', 9), 'Un título')

    def test_una_oferta_de_verdad_si_se_puede_escribir(self):
        """Es el texto de una persona que anuncia SU oferta: cifras, descuentos y fechas pasan (no como en lo que
        escribe la IA)."""
        for texto in ('Esta semana, 20% de descuento en salas hasta el 15 de diciembre.',
                      'Colchones desde $199 + ITBMS. Oferta por tiempo limitado.',
                      "Deja tu reseña en D'CASA y gana puntos.",
                      'Trae a tu mamá y que escoja su sala.',
                      'Para ustedes, que ya son de la casa.'):
            with self.subTest(texto):
                self.assertEqual(T.problemas(texto, T.MAX_TEXTO, con_campos=True, enlace=del_sitio), [])

    def test_las_reglas_de_marca_que_no_se_rompen(self):
        casos = {
            'Gran remate de salas': 'Sin «remate».',
            'Rematamos todo': 'Sin «remate».',
            '¡¡Llegó diciembre!!': 'Sin «¡¡» ni signos repetidos.',
            'CORRE a la tienda': 'Sin palabras en mayúsculas (se lee como un grito).',
            'Visítenos este sábado': 'De tú, no de usted.',
            'Le esperamos en la tienda': 'De tú, no de usted.',
            'Nuestros clientes dicen que es lo mejor': 'Sin testimonios ni «nuestros clientes dicen»: no se inventan.',
            'Lee los testimonios': 'Sin testimonios ni «nuestros clientes dicen»: no se inventan.',
            'Gran rеmate': 'Solo letras del español: hay letras de otro alfabeto.',   # la «е» es cirílica
        }
        for texto, esperado in casos.items():
            with self.subTest(texto):
                self.assertIn(esperado, T.problemas(texto, T.MAX_TEXTO, con_campos=True, enlace=del_sitio))
        self.assertEqual(T.problemas('', 70), ['Está vacío.'])
        self.assertEqual(T.problemas('', 70, vacio=True), [])
        self.assertIn('Muy largo: máximo 10 letras.', T.problemas('Un asunto largo', 10))

    def test_no_es_html_ni_admite_etiquetas(self):
        for texto in ('<b>Hola</b>', 'Hola <script>alert(1)</script>', 'a > b', '<img src=x onerror=alert(1)>'):
            with self.subTest(texto):
                self.assertIn('Sin etiquetas < >: es texto sencillo (para negrita, **así**).',
                              T.problemas(texto, T.MAX_TEXTO, con_campos=True, enlace=del_sitio))

    def test_solo_los_datos_que_existen(self):
        self.assertEqual(T.CLAVES, ('nombre', 'puntos', 'equivale', 'puntos_que_puedes_usar'))
        texto = 'Hola {nombre}: tienes {puntos} puntos ({equivale}); puedes usar {puntos_que_puedes_usar}.'
        self.assertEqual(T.problemas(texto, T.MAX_TEXTO, con_campos=True), [])
        self.assertEqual(T.campos_usados(texto), ['nombre', 'puntos', 'equivale', 'puntos_que_puedes_usar'])
        for malo in ('Hola {cliente}', 'Tu {descuento} te espera', 'Hola {Nombre}', 'Hola {nombre',
                     'Hola {{{nombre}}}', 'Date de baja: {{{RESEND_UNSUBSCRIBE_URL}}}', 'Hola {{{contact.email}}}',
                     'Hola {}'):
            with self.subTest(malo):
                (problema,) = [p for p in T.problemas(malo, T.MAX_TEXTO, con_campos=True) if 'no existe' in p]
                self.assertIn('Los que hay: {nombre}, {puntos}, {equivale}, {puntos_que_puedes_usar}.', problema)
        # Fuera del texto (el asunto, el título, el botón) no van datos de la persona: Resend solo los cambia en el
        # cuerpo del correo.
        self.assertEqual(T.problemas('Hola {nombre}', 70),
                         ['Sin llaves { }: los datos de la persona solo van en el texto del correo.'])

    def test_los_enlaces_solo_a_la_web_de_dcasa(self):
        bueno = 'Mira [tus puntos](/mi-cuenta/puntos) o https://dcasapty.com/shop.'
        self.assertEqual(T.problemas(bueno, T.MAX_TEXTO, con_campos=True, enlace=del_sitio), [])
        self.assertEqual(T.enlaces(bueno), ['/mi-cuenta/puntos', 'https://dcasapty.com/shop'])
        for malo in ('Entra a https://otra-tienda.com/oferta', 'Mira [aquí](https://dcasapty.com.evil.com/x)',
                     '[clic](javascript:alert(1))x https://evil.example'):
            with self.subTest(malo):
                self.assertIn("Los enlaces solo pueden ir a la página de D'CASA.",
                              T.problemas(malo, T.MAX_TEXTO, con_campos=True, enlace=del_sitio))
        self.assertEqual(T.problemas('Mira https://dcasapty.com/shop', 70),
                         ['Sin direcciones web aquí: los enlaces van en el texto o en el botón.'])

    def test_las_cifras_del_texto_para_quien_aprueba(self):
        texto = ('Hasta el 15/12: 20% en salas, desde $1,299.50. Tienes {puntos} puntos. Mira '
                 'https://dcasapty.com/p/123')
        self.assertEqual(T.cifras(texto), ['15/12', '20%', '$1,299.50'])
        self.assertEqual(T.cifras('Te esperamos en la tienda.'), [])

    def test_el_html_es_seguro(self):
        valores = {'nombre': 'Ana <b>&', 'puntos': '1,250'}
        parrafos = T.a_html(
            'Hola {nombre}:\n\nTienes **{puntos} puntos** & más.\nMira [la tienda](/shop) o https://dcasapty.com/x.\n'
            '\n\n\nNo es enlace: https://otra.com y [tampoco](https://otra.com/y). {otro} <i>x</i>',
            enlace=del_sitio, valor=valores.get)
        self.assertTrue(all(isinstance(parrafo, Markup) for parrafo in parrafos))
        self.assertEqual(len(parrafos), 3, 'Una línea en blanco (o varias) separa párrafos')
        self.assertEqual(parrafos[0], 'Hola Ana &lt;b&gt;&amp;:', 'El dato de la persona también se escapa')
        self.assertEqual(
            parrafos[1],
            'Tienes <strong>1,250 puntos</strong> &amp; más.<br/>Mira <a href="https://dcasapty.com/shop" '
            'target="_blank" style="color:#1340B1;text-decoration:underline;">la tienda</a> o '
            '<a href="https://dcasapty.com/x" target="_blank" style="color:#1340B1;text-decoration:underline;">'
            'https://dcasapty.com/x</a>.')
        # Lo que no es de la web de D'CASA queda como texto, sin enlace; un dato que no existe y una etiqueta,
        # escapados.
        self.assertNotIn('<a ', parrafos[2])
        self.assertNotIn('<i>', parrafos[2])
        self.assertIn('{otro} &lt;i&gt;x&lt;/i&gt;', parrafos[2])

    def test_el_dato_para_resend_va_tal_cual_y_lo_demas_escapado(self):
        (parrafo,) = T.a_html('Hola {nombre} & {puntos}',
                              valor=lambda campo: Markup('{{{contact.dcasa_%s}}}') % campo)
        self.assertEqual(parrafo, 'Hola {{{contact.dcasa_nombre}}} &amp; {{{contact.dcasa_puntos}}}')

    def test_el_texto_plano_para_brian(self):
        self.assertEqual(T.a_texto('Hola {nombre}: **tus {puntos}** en [la web](/shop).', {'nombre': 'Ana'}.get),
                         'Hola Ana: tus {puntos} en la web.')
