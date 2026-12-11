"""Camila rápida (pedido de la dueña, 2026-12-11: «optimizar que no sea tan lento crear los borradores, eliminarlos,
cambiarles el nombre»).

Medido en una copia con 4,000 fichas, 320 productos y 300 campañas: cada clic (guardar, crear, descartar) terminaba
recalculando TODA la pantalla (a quién va, cuántos dijeron que sí, el historial: ~300 ms, 85-95 consultas y 25-45 KB),
y «Nueva campaña» con productos hacía además ~1,300 consultas (la dirección pública del sitio, una vez por producto)
y esperaba a la IA dentro del clic. Ahora:

* ``panel(modo='ligero')`` / ``guardar(ligero)`` / ``nueva(ligero)`` / ``descartar(ligero)``: solo la campaña y su
  fila; NO leen a los clientes. ``panel(modo='publico')``: a quién va, aparte.
* ``nueva(ia_despues)``: el borrador nace al instante con el texto fijo y la IA escribe después
  (``escribir(id, 'pendiente')``), con el mismo plan B de siempre.
* Las reglas de negocio no cambian: lo ligero y lo completo dicen lo mismo, y el servidor sigue exigiendo el grupo.
"""
import json
from unittest.mock import patch

from odoo.addons.dcasa_brian.models import proveedores as P
from odoo.addons.dcasa_correo.models.correo import correo_valido
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .comun import CamilaComun


class RapidoComun(CamilaComun):

    def setUp(self):
        super().setUp()
        self.permiso(self.ana, self.beto)
        self.camila = self.Camila.with_user(self.marketing)

    def campana(self, datos):
        return self.env['dcasa.camila.campana'].browse(datos['campana']['id'])

    def sin_leer_clientes(self):
        """Falla si algo lee a todos los clientes con permiso (lo caro de la pantalla)."""
        return patch.object(type(self.env['res.partner']), '_dcasa_promos_con_permiso',
                            side_effect=AssertionError('El clic ligero no debe leer a los clientes'))


@tagged('post_install', '-at_install')
class TestClicLigero(RapidoComun):

    def test_el_panel_ligero_trae_la_campana_sin_leer_a_los_clientes(self):
        campana = self.camila.armar()['campana']
        with self.sin_leer_clientes():
            ligero = self.camila.panel(campana['id'], 'ligero')
        self.assertTrue(ligero['ligero'])
        self.assertEqual(ligero['campana']['id'], campana['id'])
        self.assertNotIn('publico', ligero['campana'], 'A quién va se pide aparte')
        self.assertEqual(ligero['fila']['id'], campana['id'])
        self.assertEqual(set(ligero), {'ligero', 'campana', 'fila', 'bloqueos'})

    def test_lo_ligero_y_lo_completo_dicen_lo_mismo_de_la_campana(self):
        campana = self.camila.armar()['campana']
        completo = self.camila.panel(campana['id'])
        ligero = self.camila.panel(campana['id'], 'ligero')
        self.assertEqual({k: v for k, v in completo['campana'].items() if k != 'publico'}, ligero['campana'])
        fila = next(f for f in completo['abiertas'] if f['id'] == campana['id'])
        self.assertEqual(fila, ligero['fila'])

    def test_a_quien_va_llega_aparte_y_es_lo_mismo_que_en_el_panel_completo(self):
        campana = self.camila.armar()['campana']
        completo = self.camila.panel(campana['id'])
        aparte = self.camila.panel(campana['id'], 'publico')
        self.assertTrue(aparte['solo_publico'])
        self.assertEqual(aparte['campana_id'], campana['id'])
        self.assertEqual(aparte['publico'], completo['campana']['publico'])
        self.assertEqual((aparte['con_permiso'], aparte['por_camino']),
                         (completo['con_permiso'], completo['por_camino']))
        self.assertEqual(aparte['bloqueos'], completo['bloqueos'])
        self.assertEqual(completo['bloqueos_del_publico'], aparte['bloqueos_del_publico'])

    def test_sin_nadie_con_permiso_el_aviso_del_publico_llega_con_su_parte(self):
        for ficha in (self.ana, self.beto):
            ficha.sudo().write({'dcasa_promos_fecha': False, 'dcasa_promos_correo': False,
                                'dcasa_promos_origen': False})
        campana = self.camila.armar()['campana']
        ligero = self.camila.panel(campana['id'], 'ligero')
        aparte = self.camila.panel(campana['id'], 'publico')
        self.assertTrue(aparte['bloqueos_del_publico'])
        self.assertTrue(all(b in aparte['bloqueos'] for b in ligero['bloqueos']))
        self.assertTrue(all('ningún cliente' in b or 'Nadie de este público' in b
                            for b in aparte['bloqueos_del_publico']))
        self.assertCountEqual(aparte['bloqueos'], ligero['bloqueos'] + aparte['bloqueos_del_publico'])

    def test_un_modo_que_no_existe_o_sin_permiso_no_pasa(self):
        with self.assertRaisesRegex(UserError, 'No entendí'):
            self.camila.panel(False, 'todo')
        for modo in ('ligero', 'publico'):
            with self.assertRaises(AccessError):
                self.Camila.with_user(self.vendedora).panel(False, modo)

    def test_guardar_ligero_renombra_sin_leer_a_los_clientes(self):
        campana = self.camila.armar()['campana']
        with self.sin_leer_clientes():
            ligero = self.camila.guardar(campana['id'], {'asunto': 'Novedades para tu sala'}, True)
        self.assertTrue(ligero['ligero'])
        self.assertEqual(ligero['campana']['asunto'], 'Novedades para tu sala')
        self.assertEqual(ligero['fila']['asunto'], 'Novedades para tu sala')
        self.assertEqual(self.campana(ligero).asunto, 'Novedades para tu sala')
        # Sin «ligero», como siempre: la pantalla entera con a quién va.
        completo = self.camila.guardar(campana['id'], {'asunto': 'Otro asunto para tu sala'})
        self.assertIn('publico', completo['campana'])
        self.assertIn('historial', completo)

    def test_guardar_ligero_sigue_revisando_la_marca_y_el_permiso(self):
        campana = self.camila.armar()['campana']
        with self.assertRaisesRegex(UserError, 'Sin cifras'):
            self.camila.guardar(campana['id'], {'asunto': 'Ahora con 50% menos'}, True)
        with self.assertRaises(AccessError):
            self.Camila.with_user(self.vendedora).guardar(campana['id'], {'asunto': 'Hola sala'}, True)

    def test_los_chips_se_guardan_ligero_y_el_publico_se_pide_aparte(self):
        campana = self.camila.armar()['campana']
        ligero = self.camila.guardar(campana['id'], {'publico': ['compraron']}, True)
        self.assertEqual(self.campana(ligero).publico, 'compraron')
        aparte = self.camila.panel(campana['id'], 'publico')
        self.assertEqual(aparte['publico']['elegidos'], ['compraron'])

    def test_nueva_ligero_deja_el_borrador_y_su_fila_sin_leer_a_los_clientes(self):
        with self.sin_leer_clientes():
            libre = self.camila.nueva({'tipo': 'libre', 'ligero': True})
            puntos = self.camila.nueva({'tipo': 'puntos', 'ligero': True})
        for datos, tipo in ((libre, 'libre'), (puntos, 'puntos')):
            self.assertTrue(datos['ligero'])
            self.assertEqual((datos['campana']['tipo'], datos['fila']['tipo']), (tipo, tipo))
            self.assertEqual(self.campana(datos).estado, 'borrador')

    def test_descartar_ligero_dice_cual_quito_y_el_servidor_sigue_cerrando_la_campana(self):
        uno = self.camila.armar()['campana']
        dos = self.camila.nueva({'tipo': 'libre'})['campana']
        with self.sin_leer_clientes():
            resultado = self.camila.descartar(dos['id'], True)
        self.assertEqual(resultado, {'ligero': True, 'quitada': dos['id']})
        self.assertEqual(self.env['dcasa.camila.campana'].browse(dos['id']).estado, 'cancelada')
        # La que sigue se pide ligera.
        self.assertEqual(self.camila.panel(False, 'ligero')['campana']['id'], uno['id'])
        # Sin «ligero», como siempre: la pantalla entera.
        completo = self.camila.descartar(uno['id'])
        self.assertIn('abiertas', completo)
        self.assertEqual(self.env['dcasa.camila.campana'].browse(uno['id']).estado, 'cancelada')
        with self.assertRaises(AccessError):
            self.Camila.with_user(self.vendedora).descartar(uno['id'], True)

    def test_el_panel_completo_lee_a_los_clientes_una_sola_vez(self):
        original = type(self.env['res.partner'])._dcasa_promos_con_permiso
        llamadas = []

        def contar(modelo, *args, **kwargs):
            llamadas.append(1)
            return original(modelo, *args, **kwargs)

        self.camila.armar()
        with patch.object(type(self.env['res.partner']), '_dcasa_promos_con_permiso', contar):
            self.camila.panel()
        self.assertEqual(len(llamadas), 1)


@tagged('post_install', '-at_install')
class TestLaIADespues(RapidoComun):

    def sin_ia(self):
        """Falla si algo le habla a la IA (el clic no la espera)."""
        return patch.object(type(self.Camila), '_pedir_ia', side_effect=AssertionError('El clic no espera a la IA'))

    def test_el_borrador_nace_al_instante_con_el_texto_fijo_y_sin_llamar_a_la_ia(self):
        with self.sin_ia():
            datos = self.camila.nueva({'tema': 'mezcla', 'ia_despues': True, 'ligero': True})
        campana = datos['campana']
        self.assertTrue(campana['ia_pendiente'])
        self.assertEqual(campana['fuente'], 'Texto fijo')
        self.assertTrue(campana['lineas'])
        self.assertFalse(campana['editable'] and not campana['ia_pendiente'])
        self.assertEqual(P.LLAMADAS, [])

    def test_despues_la_ia_escribe_lo_mismo_que_antes_escribia_al_crear(self):
        datos = self.camila.nueva({'tema': 'mezcla', 'ia_despues': True, 'ligero': True})
        P.fijar_guion([json.dumps({'asunto': 'Para tu sala', 'entrada': 'Lo que tu sala necesita.', 'lineas': {}})])
        resultado = self.camila.escribir(datos['campana']['id'], 'pendiente')
        self.assertTrue(resultado['ok'])
        escrita = resultado['panel']['campana']
        self.assertTrue(resultado['panel']['ligero'])
        self.assertEqual((escrita['asunto'], escrita['entrada']), ('Para tu sala', 'Lo que tu sala necesita.'))
        self.assertFalse(escrita['ia_pendiente'])
        self.assertIn('IA', escrita['fuente'])
        self.assertEqual(len(P.LLAMADAS), 1)

    def test_con_una_idea_la_ia_sugiere_los_productos_despues(self):
        uno, dos = self.productos[3], self.productos[6]
        datos = self.camila.nueva({'tema': 'idea', 'idea': 'Todo para dormir mejor', 'ia_despues': True,
                                   'ligero': True})
        self.assertEqual(P.LLAMADAS, [], 'Al crear no se le pregunta nada a la IA')
        P.fijar_guion([json.dumps({'ids': [dos.id, 999999, uno.id]}),
                       json.dumps({'asunto': 'Para dormir mejor', 'entrada': 'Lo que tu recámara necesita.',
                                   'lineas': {}})])
        escrita = self.camila.escribir(datos['campana']['id'], 'pendiente')['panel']['campana']
        self.assertEqual([linea['producto_id'] for linea in escrita['lineas']], [dos.id, uno.id])
        self.assertEqual((escrita['idea'], escrita['asunto']), ('Todo para dormir mejor', 'Para dormir mejor'))

    def test_si_la_ia_falla_queda_el_texto_fijo_y_la_pantalla_lo_dice(self):
        datos = self.camila.nueva({'tema': 'idea', 'idea': 'Algo para la terraza', 'ia_despues': True,
                                   'ligero': True})
        escrita = self.camila.escribir(datos['campana']['id'], 'pendiente')['panel']['campana']
        self.assertTrue(escrita['lineas'])
        self.assertFalse(escrita['ia_pendiente'], 'No se vuelve a intentar sola')
        self.assertIn('La IA no devolvió', escrita['nota'])
        self.assertEqual(escrita['fuente'], 'Texto fijo')

    def test_lo_que_la_persona_cambia_a_mano_no_lo_pisa_la_ia(self):
        datos = self.camila.nueva({'tema': 'mezcla', 'ia_despues': True, 'ligero': True})
        campana_id = datos['campana']['id']
        self.camila.guardar(campana_id, {'asunto': 'Mi asunto para la sala'}, True)
        self.assertFalse(self.env['dcasa.camila.campana'].browse(campana_id).ia_pendiente)
        self.guion_ia(asunto='El de la IA')
        escrita = self.camila.escribir(campana_id, 'pendiente')['panel']['campana']
        self.assertEqual(escrita['asunto'], 'Mi asunto para la sala')
        self.assertEqual(P.LLAMADAS, [], 'Sin nada pendiente, no se le habla a la IA')

    def test_sin_ia_despues_todo_sigue_como_antes(self):
        self.guion_ia(asunto='Escrito al crear')
        datos = self.camila.nueva({'tema': 'mezcla'})
        self.assertEqual(datos['campana']['asunto'], 'Escrito al crear')
        self.assertFalse(datos['campana']['ia_pendiente'])
        self.assertEqual(len(P.LLAMADAS), 1)

    def test_volver_a_armar_tambien_puede_dejar_la_ia_para_despues(self):
        campana = self.camila.armar()['campana']
        with self.sin_ia():
            datos = self.camila.armar(campana['id'], True, True)
        self.assertTrue(datos['ligero'])
        self.assertTrue(datos['campana']['ia_pendiente'])
        self.guion_ia(asunto='Armada otra vez')
        self.assertEqual(self.camila.escribir(campana['id'], 'pendiente')['panel']['campana']['asunto'],
                         'Armada otra vez')

    def test_pendiente_solo_en_borradores_y_para_el_equipo(self):
        datos = self.camila.nueva({'tema': 'mezcla', 'ia_despues': True, 'ligero': True})
        with self.assertRaises(AccessError):
            self.Camila.with_user(self.vendedora).escribir(datos['campana']['id'], 'pendiente')
        libre = self.camila.nueva({'tipo': 'libre'})['campana']
        with self.assertRaisesRegex(UserError, 'la IA no escribe'):
            self.camila.escribir(libre['id'], 'pendiente')


@tagged('post_install', '-at_install')
class TestMenosConsultas(RapidoComun):

    def test_la_direccion_publica_se_pide_una_vez_y_no_por_producto(self):
        """Medido: ~3 consultas por producto del catálogo (más de mil al armar una campaña)."""
        original = type(self.env['dcasa.correo'])._base
        llamadas = []

        def contar(modelo, *args, **kwargs):
            llamadas.append(1)
            return original(modelo, *args, **kwargs)

        with patch.object(type(self.env['dcasa.correo']), '_base', contar):
            elegibles = self.Camila._elegibles(self.Camila._sitio())
        self.assertGreaterEqual(len(elegibles), 8)
        self.assertEqual(len(llamadas), 1)
        for dato in elegibles.values():
            self.assertTrue(dato['imagen'].startswith('https://tienda.example.com/dcasa/img/product.template/'))

    def test_leer_un_correo_guardado_da_lo_mismo_que_leerlo_de_nuevo(self):
        for texto, esperado in (('Ana.Zzcm@Example.com ', 'ana.zzcm@example.com'), ('sin arroba', None),
                                ('dos@@example.com', None), ('a@b@c.com', None), ('', None), (None, None)):
            self.assertEqual(correo_valido(texto), esperado)
            self.assertEqual(correo_valido(texto), esperado, 'La segunda vez sale de lo guardado')

    def test_un_clic_ligero_usa_menos_de_la_mitad_de_las_consultas_que_la_pantalla_entera(self):
        campana = self.camila.armar()['campana']
        cr = self.env.cr

        def consultas(que):
            self.env.invalidate_all()
            antes = cr.sql_log_count
            que()
            return cr.sql_log_count - antes

        ligero = consultas(lambda: self.camila.guardar(campana['id'], {'asunto': 'Un asunto nuevo para la sala'}, True))
        completo = consultas(lambda: self.camila.guardar(campana['id'], {'asunto': 'Otro asunto para la sala'}))
        self.assertLess(ligero * 2, completo, f'ligero {ligero} consultas, completo {completo}')
