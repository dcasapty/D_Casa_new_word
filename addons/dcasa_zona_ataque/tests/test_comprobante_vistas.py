"""La bandeja de Caja por dentro: las vistas cargan, la acción abre las tarjetas, los permisos siguen donde estaban y la
miniatura del comprobante sale con EXACTAMENTE los mismos permisos que el campo (nada de enlaces públicos).

Quien ve la imagen: Caja, contabilidad y administradores (el campo ``imagen`` tiene esos grupos). La persona de la Zona,
la vendedora, un agente de IA y quien no ha entrado reciben la imagen de relleno de Odoo, nunca el comprobante."""
import ast
import io

from PIL import Image

from odoo.exceptions import AccessError
from odoo.tests import tagged

from ..models.comprobante import _duracion_texto
from .test_comprobante_navegador import MUESTRAS_CORTAS, BandejaCase


@tagged('post_install', '-at_install')
class TestLasVistasDeLaBandeja(BandejaCase):

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(MUESTRAS_CORTAS)
        self.marta = self.comprobantes['Marta Quintero']
        self.yaneth = self.comprobantes['Yaneth Cedeño']

    # ------------------------------------------------------------------ vistas y acción

    def test_las_vistas_cargan_para_caja_y_la_accion_abre_primero_las_tarjetas(self):
        accion = self.env.ref('dcasa_zona_ataque.accion_za_comprobantes')
        self.assertEqual(accion.view_mode, 'kanban,list,form')
        self.assertEqual(ast.literal_eval(accion.context or '{}'), {}, 'sin filtro puesto: se ven las tres columnas')
        Comprobante = self.Comprobante.with_user(self.caja)
        for tipo, clase in (('kanban', 'o_za_cmp_kanban'), ('form', 'o_za_cmp_form'), ('list', 'o_za_cmp_lista'),
                            ('search', 'por_estado')):
            arch = Comprobante.get_view(view_type=tipo)['arch']
            self.assertIn(clase, arch, tipo)
        kanban = Comprobante.get_view(view_type='kanban')['arch']
        self.assertIn('name="imagen"', kanban)
        self.assertIn('/web/image/dcasa.za.comprobante/', kanban)
        for prohibido in ('access_token', 'ir.attachment', 'public'):
            self.assertNotIn(prohibido, kanban, 'la miniatura no usa enlaces públicos ni adjuntos sueltos')
        formulario = Comprobante.get_view(view_type='form')['arch']
        for boton in ('action_validar', 'action_rechazar', 'action_ver_pedido'):
            self.assertIn(f'name="{boton}"', formulario)
        self.assertIn('Solo Caja confirma el pago', formulario)

    def test_quien_no_es_caja_recibe_las_vistas_sin_el_campo_de_la_imagen(self):
        for usuario in (self.persona, self.agente, self.vendedora, self.interno):
            Comprobante = self.Comprobante.with_user(usuario)
            for tipo in ('kanban', 'form'):
                self.assertNotIn('name="imagen"', Comprobante.get_view(view_type=tipo)['arch'], usuario.name)
                self.assertNotIn('name="archivo"', Comprobante.get_view(view_type=tipo)['arch'], usuario.name)

    def test_los_botones_son_los_de_siempre_y_nadie_mas_valida(self):
        for usuario in (self.persona, self.agente, self.vendedora, self.interno):
            for boton in ('action_validar', 'action_rechazar'):
                with self.assertRaises(AccessError, msg=f'{usuario.name} {boton}'):
                    getattr(self.marta.with_user(usuario), boton)()
        self.assertEqual(self.marta.with_user(self.caja).action_validar()['res_model'], 'dcasa.za.comprobante.validar')
        self.assertEqual(self.marta.with_user(self.caja).action_rechazar()['res_model'],
                         'dcasa.za.comprobante.rechazar')

    # ------------------------------------------------------------------ permisos (los mismos de antes)

    def test_solo_caja_lee_la_bandeja_y_la_imagen(self):
        lista = self.Comprobante.with_user(self.caja).web_search_read(
            [], {'partner_id': {}, 'imagen': {}, 'espera_texto': {}, 'estado': {}}, limit=10)['records']
        self.assertEqual(len(lista), 4)
        self.assertTrue(all(fila['imagen'] for fila in lista), 'Caja ve que hay imagen (el tamaño)')
        for usuario in (self.persona, self.agente, self.vendedora, self.interno):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Comprobante.with_user(usuario).web_search_read([], {'partner_id': {}}, limit=10)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.marta.with_user(usuario).read(['imagen'])
            self.assertNotIn('imagen', self.Comprobante.with_user(usuario).fields_get(['imagen']), usuario.name)
        self.assertIn('imagen', self.Comprobante.with_user(self.caja).fields_get(['imagen']))

    def test_ningun_adjunto_del_comprobante_es_publico_ni_tiene_enlace_con_ficha(self):
        adjuntos = self.env['dcasa.za.comprobante'].search([]).sudo().adjunto_ids
        self.assertEqual(len(adjuntos), 4)
        for adjunto in adjuntos:
            self.assertFalse(adjunto.public, 'un adjunto de comprobante nunca es público')
            self.assertFalse(adjunto.access_token, 'ni lleva un token de enlace')
            self.assertTrue(adjunto.dcasa_sensible)

    # ------------------------------------------------------------------ la miniatura (por HTTP, con cada usuario)

    def traer(self, usuario, url):
        self.authenticate(usuario.login if usuario else None, usuario.login if usuario else None)
        return self.url_open(url)

    def test_la_miniatura_solo_se_sirve_a_caja_los_demas_reciben_la_imagen_de_relleno(self):
        original = self.marta.sudo().adjunto_ids[:1].raw
        url = f'/web/image/dcasa.za.comprobante/{self.marta.id}/imagen'
        miniatura = f'{url}/520x520'
        respuesta = self.traer(self.caja, url)
        self.assertEqual((respuesta.status_code, respuesta.content), (200, original), 'Caja recibe el comprobante')
        self.assertNotIn('public', respuesta.headers.get('Cache-Control', ''))
        chica = self.traer(self.caja, miniatura)
        self.assertEqual(chica.status_code, 200)
        ancho, alto = Image.open(io.BytesIO(chica.content)).size
        self.assertLessEqual(max(ancho, alto), 520, 'la miniatura viene reducida')
        self.assertGreater(min(ancho, alto), 100)
        for usuario in (self.persona, self.agente, self.vendedora, self.interno, None):
            nombre = usuario.name if usuario else 'sin entrar'
            for ruta in (url, miniatura):
                otra = self.traer(usuario, ruta)
                self.assertNotEqual(otra.content, original, f'{nombre} recibió el comprobante por {ruta}')
                self.assertNotEqual(otra.content, chica.content, f'{nombre} recibió la miniatura por {ruta}')
                self.assertNotIn('public', otra.headers.get('Cache-Control', ''), nombre)
        # y por el adjunto suelto o con un token inventado, el comprobante tampoco sale para quien no es Caja
        for usuario in (self.agente, None):
            suelto = self.traer(usuario, f'/web/image/{self.marta.sudo().adjunto_ids[:1].id}')
            self.assertNotEqual(suelto.content, original, 'el adjunto no sale por su enlace corto')
            con_token = self.traer(usuario, f'/web/image/{self.marta.sudo().adjunto_ids[:1].id}?access_token=inventado')
            self.assertNotEqual(con_token.content, original, 'un token inventado no abre el comprobante')

    # ------------------------------------------------------------------ las columnas y la espera

    def test_las_columnas_salen_en_orden_aunque_alguna_este_vacia(self):
        Comprobante = self.Comprobante.with_user(self.caja)
        grupos = Comprobante.web_read_group([], ['estado'], ['__count'])['groups']
        self.assertEqual([g['estado'][0] for g in grupos], ['pendiente', 'validado', 'rechazado'])
        self.assertEqual([g['__count'] for g in grupos], [2, 1, 1])
        sin_rechazados = Comprobante.web_read_group([('estado', '!=', 'rechazado')], ['estado'], ['__count'])['groups']
        self.assertEqual([(g['estado'][0], g['__count']) for g in sin_rechazados],
                         [('pendiente', 2), ('validado', 1), ('rechazado', 0)], 'la columna vacía también sale')

    def test_cuanto_lleva_esperando_cada_uno(self):
        self.assertEqual((self.marta.espera_texto, self.marta.espera_larga), ('Lleva 6 min esperando', False))
        self.assertEqual((self.yaneth.espera_texto, self.yaneth.espera_larga),
                         ('Lleva 2 h 15 min esperando', True), 'más de media hora: se pinta en ámbar')
        validado = self.comprobantes['Ixchel Moreno']
        self.assertEqual((validado.espera_texto, validado.espera_larga), ('Se resolvió en 7 min', False))
        for campo in ('espera_texto', 'espera_minutos', 'espera_larga'):
            self.assertFalse(self.Comprobante._fields[campo].store, 'solo para mirar: no se guarda')

    def test_las_duraciones_en_palabras_cortas(self):
        env = self.env
        casos = ((0, 'menos de 1 min'), (1, '1 min'), (59, '59 min'), (60, '1 h'), (61, '1 h 1 min'),
                 (135, '2 h 15 min'), (1439, '23 h 59 min'), (1440, '1 día'), (2900, '2 días'))
        for minutos, esperado in casos:
            self.assertEqual(_duracion_texto(env, minutos), esperado, minutos)
