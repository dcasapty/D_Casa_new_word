"""«Previsualiza tu cuarto»: encendido, producto elegible, foto, topes, gasto del mes, borrado y recorrido completo.

La IA se simula (``_llamar_proveedor``): ninguna prueba toca el Worker ni gasta nada."""
import base64
import io
from datetime import timedelta
from unittest.mock import patch

from PIL import Image, ImageDraw

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models import cuarto as modelo
from ..models.cuarto import DcasaCuarto

CAMA = (120, 70, 30)


def _jpeg(imagen):
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=92)
    return salida.getvalue()


def _cuarto():
    imagen = Image.new('RGB', (640, 480), (200, 205, 210))
    ImageDraw.Draw(imagen).rectangle([0, 340, 640, 480], fill=(150, 120, 90))
    return imagen


def _foto_cuarto_b64():
    return base64.b64encode(_jpeg(_cuarto())).decode()


def _resultado_bueno_b64():
    imagen = _cuarto()
    ImageDraw.Draw(imagen).rectangle([200, 250, 460, 400], fill=CAMA)
    return base64.b64encode(_jpeg(imagen)).decode()


def _foto_producto():
    imagen = Image.new('RGB', (400, 400), (255, 255, 255))
    ImageDraw.Draw(imagen).rectangle([60, 140, 340, 300], fill=CAMA)
    return base64.b64encode(_jpeg(imagen))


@tagged('post_install', '-at_install')
class TestPrevisualizaTuCuarto(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Cuarto = cls.env['dcasa.cuarto']
        cls.Param = cls.env['ir.config_parameter'].sudo()
        cls.website = cls.env.ref('website.default_website')
        cls.publico = cls.env.ref('base.public_user')
        cls.admin = new_test_user(cls.env, login='cuarto_admin', groups='base.group_user,base.group_system')
        cls.gerente = new_test_user(cls.env, login='cuarto_gerente',
                                    groups='base.group_user,dcasa_base.group_gerencia')
        cls.vendedora = new_test_user(cls.env, login='cuarto_vendedora',
                                      groups='base.group_user,sales_team.group_sale_salesman')
        cls.recamaras = cls.env.ref('website_dcasa.public_category_recamaras')
        cls.otra = cls.env['product.public.category'].create({'name': 'Otra categoría de prueba'})
        cls.cama = cls._producto('Cama de prueba', cls.recamaras)
        cls.Uso = cls.env['dcasa.cuarto.uso'].sudo()
        cls.Uso.search([]).unlink()
        cls.Param.set_param('dcasa_cuarto.modo', 'publico')

    def setUp(self):
        super().setUp()
        # La reserva del cupo y las cifras abren su propia transacción (registry.cursor()): en la prueba, dentro de la
        # de la prueba.
        self.registry_enter_test_mode()

    @classmethod
    def _producto(cls, nombre, categoria, publicado=True, apto=True):
        return cls.env['product.template'].sudo().create({
            'name': nombre, 'list_price': 100.0, 'sale_ok': True, 'is_published': publicado,
            'public_categ_ids': [(6, 0, categoria.ids)], 'dcasa_cuarto_apto': apto,
            'image_1920': _foto_producto()})

    def _generar(self, producto=None, foto='bueno', usuario=None, sesion='sesion-1', conexion='203.0.113.7'):
        return self.Cuarto._dcasa_generar(
            self.website, usuario or self.publico, sesion, conexion,
            producto.id if producto else self.cama.id, _foto_cuarto_b64() if foto == 'bueno' else foto)

    def _uso(self, token):
        """La fila de esa vista, leída otra vez (las cifras se anotan con SQL directo en otra transacción)."""
        self.Uso.invalidate_model()
        return self.Uso.search([('token', '=', token)])

    def _ia(self, imagen_b64=None, ok=True, causa=None, costo=0.01):
        def falso(modelo_, cuarto, producto, intento):
            return {'ok': ok, 'causa': causa, 'imagen_base64': imagen_b64 if ok else None, 'costo_usd': costo}
        return patch.object(DcasaCuarto, '_llamar_proveedor', falso)

    # --- el interruptor ------------------------------------------------

    def test_nace_apagado_y_un_valor_raro_tambien_apaga(self):
        self.Param.set_param('dcasa_cuarto.modo', '')
        self.assertEqual(self.Cuarto._modo(), 'apagado')
        self.Param.set_param('dcasa_cuarto.modo', 'si')
        self.assertEqual(self.Cuarto._modo(), 'apagado')
        self.assertFalse(self.Cuarto._activa_para(self.admin))
        self.assertEqual(self._generar()['estado'], 'apagado')

    def test_solo_administradores_deja_pasar_solo_al_equipo(self):
        self.Param.set_param('dcasa_cuarto.modo', 'admins')
        self.assertFalse(self.Cuarto._activa_para(self.publico))
        self.assertFalse(self.Cuarto._activa_para(self.vendedora))
        self.assertTrue(self.Cuarto._activa_para(self.admin))
        self.assertTrue(self.Cuarto._activa_para(self.gerente))
        self.assertFalse(self.Cuarto._publica(), 'En modo administradores no sale en el menú ni en las fichas')
        with self._ia(_resultado_bueno_b64()):
            self.assertEqual(self._generar(usuario=self.publico)['estado'], 'apagado')
            self.assertEqual(self._generar(usuario=self.admin, sesion='a')['estado'], 'listo')

    def test_el_menu_y_el_boton_solo_salen_en_modo_publico(self):
        self.Param.set_param('dcasa_cuarto.modo', 'apagado')
        self.assertFalse(self.website._dcasa_cuarto_boton(self.cama))
        self.Param.set_param('dcasa_cuarto.modo', 'publico')
        self.assertTrue(self.website._dcasa_cuarto_boton(self.cama))
        menu = self.env['website.menu'].sudo().search([('url', '=', '/previsualiza-tu-cuarto')], limit=1)
        self.assertTrue(menu, 'La opción del menú existe')
        self.assertTrue(menu.is_visible)
        self.Param.set_param('dcasa_cuarto.modo', 'apagado')
        menu.invalidate_recordset(['is_visible'])
        self.assertFalse(menu.is_visible)

    # --- el producto -----------------------------------------------------

    def test_solo_productos_publicados_aptos_y_de_categoria_habilitada(self):
        sin_publicar = self._producto('Sin publicar', self.recamaras, publicado=False)
        no_apta = self._producto('No apta', self.recamaras, apto=False)
        otra_categoria = self._producto('Otra categoría', self.otra)
        for producto in (sin_publicar, no_apta, otra_categoria):
            self.assertFalse(self.Cuarto._producto_elegible(self.website, producto.id), producto.name)
            self.assertEqual(self._generar(producto)['estado'], 'producto', producto.name)
        self.assertEqual(self.Cuarto._producto_elegible(self.website, self.cama.id), self.cama)
        self.assertEqual(self.Uso.search_count([]), 0, 'Un producto malo no gasta ni cuenta')

    def test_el_producto_es_un_numero_nunca_un_texto(self):
        for malo in ('1', '1; DROP TABLE', None, True, -3, 0, 1.5, [self.cama.id], {'id': self.cama.id}):
            with self.subTest(malo=malo):
                self.assertFalse(self.Cuarto._producto_elegible(self.website, malo))

    def test_sumar_otra_categoria_es_un_ajuste(self):
        otra_cama = self._producto('Colchón de prueba', self.otra)
        self.assertFalse(self.Cuarto._producto_elegible(self.website, otra_cama.id))
        self.Param.set_param('dcasa_cuarto.categorias', f'{self.recamaras.id},{self.otra.id}')
        self.assertEqual(self.Cuarto._producto_elegible(self.website, otra_cama.id), otra_cama)

    # --- la foto ------------------------------------------------------------

    def test_la_foto_se_valida_por_los_bytes(self):
        for foto in (None, '', 'no es base64!!', base64.b64encode(b'texto cualquiera').decode(),
                     base64.b64encode(b'GIF89a' + b'0' * 100).decode()):
            with self.subTest(foto=str(foto)[:20]):
                self.assertEqual(self._generar(foto=foto)['estado'], 'formato')
        chica = base64.b64encode(_jpeg(Image.new('RGB', (100, 100)))).decode()
        self.assertEqual(self._generar(foto=chica)['estado'], 'formato')

    def test_ningun_texto_del_cliente_llega_a_la_ia(self):
        vistos = []

        def falso(modelo_, cuarto, producto, intento):
            vistos.append((cuarto, producto, intento))
            return {'ok': True, 'causa': None, 'imagen_base64': _resultado_bueno_b64(), 'costo_usd': 0.01}
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso):
            self.assertEqual(self._generar()['estado'], 'listo')
        self.assertEqual(len(vistos), 1)
        cuarto, producto, intento = vistos[0]
        self.assertIsInstance(cuarto, bytes)
        self.assertIsInstance(producto, bytes)
        self.assertEqual(intento, 1)
        # El único dato del cliente que viaja es la foto; el controlador solo pasa números y la foto.
        import inspect
        firma = inspect.signature(DcasaCuarto._dcasa_generar)
        self.assertEqual(list(firma.parameters), ['self', 'website', 'usuario', 'sesion', 'conexion', 'producto_id',
                                                  'foto_base64'])

    def test_la_foto_guardada_no_lleva_metadatos(self):
        exif = Image.Exif()
        exif[0x010F] = 'CamaraSecreta'
        crudo = io.BytesIO()
        _cuarto().save(crudo, 'JPEG', exif=exif)
        with self._ia(_resultado_bueno_b64()):
            resultado = self._generar(foto=base64.b64encode(crudo.getvalue()).decode())
        guardado, _mime = self.env['dcasa.cuarto.imagen']._dcasa_leer(resultado['token'], 'antes')
        self.assertNotIn(b'CamaraSecreta', guardado)

    # --- el recorrido ------------------------------------------------------------

    def test_recorrido_completo_guarda_antes_y_despues(self):
        with self._ia(_resultado_bueno_b64()):
            resultado = self._generar()
        self.assertEqual(resultado['estado'], 'listo')
        token = resultado['token']
        Imagen = self.env['dcasa.cuarto.imagen']
        self.assertTrue(Imagen._dcasa_leer(token, 'antes'))
        self.assertTrue(Imagen._dcasa_leer(token, 'despues'))
        uso = self._uso(token)
        self.assertEqual((uso.resultado, uso.intentos, uso.producto_id), ('listo', 1, self.cama))
        self.assertAlmostEqual(uso.costo_usd, 0.01)

    def test_la_imagen_que_no_pasa_la_revision_se_reintenta_una_vez_y_nunca_se_muestra(self):
        malo = _foto_cuarto_b64()   # igual al cuarto: «no se ve la cama»
        with self._ia(malo):
            primero = self._generar()
            self.assertEqual(primero['estado'], 'reintentar')
            segundo = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(segundo['estado'], 'no_fiel')
        self.assertIsNone(self.env['dcasa.cuarto.imagen']._dcasa_leer(primero['token'], 'despues'))
        uso = self._uso(primero['token'])
        self.assertEqual((uso.resultado, uso.intentos), ('no_fiel', 2))

    def test_el_segundo_intento_es_solo_de_quien_hizo_el_primero(self):
        with self._ia(_foto_cuarto_b64()):
            primero = self._generar()
            ajeno = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'otra-sesion', primero['token'])
        self.assertEqual(ajeno['estado'], 'formato')

    def test_el_segundo_intento_puede_salir_bien(self):
        respuestas = iter([_foto_cuarto_b64(), _resultado_bueno_b64()])

        def falso(modelo_, cuarto, producto, intento):
            return {'ok': True, 'causa': None, 'imagen_base64': next(respuestas), 'costo_usd': 0.01}
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso):
            primero = self._generar()
            segundo = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(segundo['estado'], 'listo')
        self.assertEqual(self._uso(primero['token']).intentos, 2)

    def test_repetir_el_segundo_intento_no_gasta_otra_llamada(self):
        """El navegador repite /reintentar si se cortó la red o la persona canceló: si ya terminó, contesta lo que
        salió (lo ya pagado no se pierde) y nunca llama otra vez a la IA. Auditoría final M1."""
        llamadas = []
        respuestas = iter([_foto_cuarto_b64(), _resultado_bueno_b64()])

        def falso(modelo_, cuarto, producto, intento):
            llamadas.append(intento)
            return {'ok': True, 'causa': None, 'imagen_base64': next(respuestas), 'costo_usd': 0.01}
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso):
            primero = self._generar()
            segundo = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
            otra_vez = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(segundo, {'estado': 'listo', 'token': primero['token']})
        self.assertEqual(otra_vez, {'estado': 'listo', 'token': primero['token']})
        self.assertEqual(llamadas, [1, 2])
        uso = self._uso(primero['token'])
        self.assertEqual(uso.intentos, 2)
        self.assertAlmostEqual(uso.costo_usd, 0.02)

    def test_repetir_un_segundo_intento_que_salio_mal_dice_lo_mismo(self):
        with self._ia(_foto_cuarto_b64()):
            primero = self._generar()
            self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        with patch.object(DcasaCuarto, '_llamar_proveedor', side_effect=AssertionError('no debe llamar')):
            otra_vez = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(otra_vez['estado'], 'no_fiel')

    def test_dos_segundos_intentos_a_la_vez_llaman_una_sola_vez(self):
        """El segundo intento se toma en la base antes de llamar: el otro pedido ve que ya está en curso."""
        with self._ia(_foto_cuarto_b64()):
            primero = self._generar()
        uso = self._uso(primero['token'])
        self.assertTrue(self.Cuarto._tomar_segundo_intento(uso.id))     # el primer pedido lo toma…
        self.assertFalse(self.Cuarto._tomar_segundo_intento(uso.id))    # …y el que llega a la vez, no
        with patch.object(DcasaCuarto, '_llamar_proveedor', side_effect=AssertionError('no debe llamar')):
            mientras = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(mientras['estado'], 'en_curso')

    def test_la_pagina_comprueba_la_foto_sin_bajarla(self):
        with self._ia(_resultado_bueno_b64()):
            token = self._generar()['token']
        Imagen = type(self.env['dcasa.cuarto.imagen'])
        with patch.object(Imagen, '_dcasa_leer', side_effect=AssertionError('no debe bajar la foto')):
            self.assertTrue(self.Cuarto._puede_reusar(token, self.publico, 'sesion-1'))
            self.assertFalse(self.Cuarto._puede_reusar(token, self.publico, 'otra-sesion'))
            self.assertFalse(self.Cuarto._puede_reusar('clave-falsa', self.publico, 'sesion-1'))
            self.assertFalse(self.Cuarto._puede_reusar(None, self.publico, 'sesion-1'))

    def test_el_segundo_intento_despues_de_la_medianoche_sigue_siendo_de_la_misma_persona(self):
        """Una vista de las 11:59 p. m. cuyo segundo intento llega a las 12:00 a. m. no puede decir «esa foto no la
        pudimos abrir»: se reconoce con la sal de ayer."""
        respuestas = iter([_foto_cuarto_b64(), _resultado_bueno_b64()])

        def falso(modelo_, cuarto, producto, intento):
            return {'ok': True, 'causa': None, 'imagen_base64': next(respuestas), 'costo_usd': 0.01}
        BuscarFoto = type(self.env['dcasa.buscar.foto'])
        with patch.object(DcasaCuarto, '_llamar_proveedor', falso):
            primero = self._generar()
            self.assertEqual(primero['estado'], 'reintentar')
            manana = self.env['dcasa.buscar.foto']._dcasa_ahora_local() + timedelta(days=1)
            with patch.object(BuscarFoto, '_dcasa_ahora_local', lambda self_, ahora=None: manana):
                self.env['dcasa.buscar.foto.sal'].sudo().create({'fecha': manana.date(), 'valor': 'f' * 64})
                segundo = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(segundo['estado'], 'listo')

    def test_la_foto_de_una_vista_solo_se_reusa_para_la_misma_persona(self):
        with self._ia(_resultado_bueno_b64()):
            token = self._generar()['token']
        self.assertTrue(self.Cuarto._foto_de(token, self.publico, 'sesion-1'))
        self.assertIsNone(self.Cuarto._foto_de(token, self.publico, 'otra-sesion'))
        self.assertIsNone(self.Cuarto._foto_de('clave-falsa', self.publico, 'sesion-1'))
        self.assertIsNone(self.Cuarto._foto_de(None, self.publico, 'sesion-1'))
        otra = self._producto('Otra cama de prueba', self.recamaras)
        with self._ia(_resultado_bueno_b64()):
            r = self._generar(producto=otra, foto=self.Cuarto._foto_de(token, self.publico, 'sesion-1'))
        self.assertEqual(r['estado'], 'listo')

    def test_con_los_cupos_llenos_se_espera_el_turno_y_luego_se_avisa(self):
        """Prueba de carga del 2026-12-10: con «rechazo al instante», la tercera persona que tocaba ya no podía. Ahora
        espera un rato corto su turno; si nadie lo suelta, sale «hay mucha gente» (no «ahora no podemos»)."""
        import threading
        import time
        tomados = [modelo._SEMAFORO.acquire(blocking=False) for _ in range(modelo.MAX_A_LA_VEZ)]
        self.assertTrue(all(tomados))
        try:
            with patch.object(modelo, 'ESPERA_TURNO_S', 0.3), self._ia(_resultado_bueno_b64()):
                self.assertEqual(self._generar()['estado'], 'ocupado')
                # Si alguien suelta su cupo mientras espera, entra.
                threading.Timer(0.1, modelo._SEMAFORO.release).start()
                inicio = time.monotonic()
                self.assertEqual(self._generar()['estado'], 'listo')
                self.assertLess(time.monotonic() - inicio, 3)
                modelo._SEMAFORO.acquire(blocking=False)   # vuelve a quedar lleno
                # Y no esperan más de MAX_EN_ESPERA: el siguiente se avisa al instante.
                en_espera = [modelo._EN_ESPERA.acquire(blocking=False) for _ in range(modelo.MAX_EN_ESPERA)]
                try:
                    inicio = time.monotonic()
                    self.assertEqual(self._generar()['estado'], 'ocupado')
                    self.assertLess(time.monotonic() - inicio, 0.2)
                finally:
                    for _ in en_espera:
                        modelo._EN_ESPERA.release()
        finally:
            for _ in range(modelo.MAX_A_LA_VEZ):
                modelo._SEMAFORO.release()

    def test_una_foto_que_no_sirve_se_avisa_sin_mostrar_nada(self):
        for causa in modelo.CAUSAS_DEL_CUARTO:
            with self.subTest(causa=causa), self._ia(ok=False, causa=causa, costo=0.01):
                resultado = self._generar(sesion=f's-{causa}', conexion=f'198.51.100.{len(causa)}')
                self.assertEqual((resultado['estado'], resultado['causa']), ('no_sirve', causa))

    def test_si_el_worker_falla_sale_un_mensaje_y_no_se_rompe(self):
        with self._ia(ok=False, causa='tardo', costo=0.0):
            self.assertEqual(self._generar()['estado'], 'no_ahora')
        self.Uso.invalidate_model()
        self.assertEqual(self.Uso.search([], limit=1).resultado, 'falla')

    def test_una_imagen_rota_del_proveedor_no_se_muestra(self):
        with self._ia('###no-es-base64###'):
            self.assertEqual(self._generar()['estado'], 'no_ahora')

    # --- topes ------------------------------------------------------------------------

    def test_tope_por_persona_sin_cuenta(self):
        self.Param.set_param('dcasa_cuarto.sin_cuenta', '2')
        with self._ia(_resultado_bueno_b64()):
            for _ in range(2):
                self.assertEqual(self._generar()['estado'], 'listo')
            tercero = self._generar()
            self.assertEqual((tercero['estado'], tercero['tope']), ('limite', 'persona'))
            otra_persona = self._generar(sesion='sesion-2')
            self.assertEqual(otra_persona['estado'], 'listo')

    def test_con_cuenta_tiene_su_propio_tope(self):
        self.Param.set_param('dcasa_cuarto.sin_cuenta', '1')
        self.Param.set_param('dcasa_cuarto.con_cuenta', '2')
        with self._ia(_resultado_bueno_b64()):
            for _ in range(2):
                self.assertEqual(self._generar(usuario=self.vendedora)['estado'], 'listo')
            self.assertEqual(self._generar(usuario=self.vendedora)['tope'], 'persona')

    def test_tope_por_conexion_y_total_del_dia(self):
        self.Param.set_param('dcasa_cuarto.conexion', '2')
        with self._ia(_resultado_bueno_b64()):
            self.assertEqual(self._generar(sesion='a')['estado'], 'listo')
            self.assertEqual(self._generar(sesion='b')['estado'], 'listo')
            self.assertEqual(self._generar(sesion='c')['tope'], 'conexion')
            self.Param.set_param('dcasa_cuarto.total_dia', '2')
            self.assertEqual(self._generar(sesion='d', conexion='192.0.2.9')['tope'], 'dia')

    def test_un_tope_en_cero_cierra_el_paso(self):
        self.Param.set_param('dcasa_cuarto.sin_cuenta', '0')
        with self._ia(_resultado_bueno_b64()):
            self.assertEqual(self._generar()['tope'], 'persona')

    def test_las_huellas_no_guardan_ip_ni_sesion(self):
        with self._ia(_resultado_bueno_b64()):
            self._generar(sesion='mi-sesion-secreta', conexion='203.0.113.7')
        uso = self._uso(self.Uso.search([], limit=1).token)
        for campo in ('huella_visitante', 'huella_conexion', 'huella_usuario'):
            valor = uso[campo] or ''
            self.assertNotIn('mi-sesion-secreta', valor)
            self.assertNotIn('203.0.113.7', valor)

    # --- el gasto del mes ------------------------------------------------------------------

    def test_al_llegar_al_tope_del_mes_se_apaga_solo_y_avisa(self):
        self.Param.set_param('dcasa_cuarto.tope_mes_usd', '0.02')
        alertas = []
        with self._ia(_resultado_bueno_b64(), costo=0.01), \
                patch.object(type(self.env['dcasa.mantenimiento']), '_alertar',
                             lambda self_, *a, **k: alertas.append(a)):
            self.assertEqual(self._generar(sesion='a')['estado'], 'listo')
            self.assertEqual(self._generar(sesion='b')['estado'], 'listo')
            tercero = self._generar(sesion='c')
        self.assertEqual(tercero['estado'], 'apagado')
        self.assertEqual(self.Cuarto._modo(), 'apagado')
        self.assertTrue(alertas, 'Se avisó al administrador')
        self.assertAlmostEqual(self.Cuarto._gasto_mes(), 0.02, places=4)

    def test_el_gasto_de_otro_mes_no_cuenta(self):
        self.Uso.create({'token': 'viejo', 'costo_usd': 999.0, 'resultado': 'listo',
                         'fecha': fields.Datetime.now() - timedelta(days=45)})
        self.assertLess(self.Cuarto._gasto_mes(), 1.0)

    def test_tope_del_mes_en_cero_no_gasta_nada(self):
        self.Param.set_param('dcasa_cuarto.tope_mes_usd', '0')
        llamadas = []
        with patch.object(DcasaCuarto, '_llamar_proveedor', lambda *a, **k: llamadas.append(1)):
            self.assertEqual(self._generar()['estado'], 'apagado')
        self.assertFalse(llamadas)

    # --- borrado a las 24 horas -------------------------------------------------------------------

    def test_las_fotos_se_borran_al_vencer(self):
        with self._ia(_resultado_bueno_b64()):
            token = self._generar()['token']
        Imagen = self.env['dcasa.cuarto.imagen'].sudo()
        filas = Imagen.search([('uso_id.token', '=', token)])
        self.assertEqual(len(filas), 2)
        limite = fields.Datetime.now() + timedelta(hours=23)
        self.assertTrue(all(fila.vence_en > fields.Datetime.now() for fila in filas))
        self.assertTrue(all(fila.vence_en <= fields.Datetime.now() + timedelta(hours=24, minutes=1) for fila in filas))
        self.assertLessEqual(limite, max(filas.mapped('vence_en')) + timedelta(hours=1))
        filas.write({'vence_en': fields.Datetime.now() - timedelta(minutes=1)})
        self.assertIsNone(self.env['dcasa.cuarto.imagen']._dcasa_leer(token, 'despues'), 'Vencida: ya no se sirve')
        Imagen._cron_borrar_vencidos()
        self.assertFalse(Imagen.search([('uso_id.token', '=', token)]))
        self.assertTrue(self.Uso.search([('token', '=', token)]), 'El registro (sin foto) se queda para las cifras')

    def test_el_plazo_se_ajusta_y_tiene_techo(self):
        self.Param.set_param('dcasa_cuarto.retencion_horas', '6')
        self.assertEqual(self.Cuarto._retencion_horas(), 6)
        self.Param.set_param('dcasa_cuarto.retencion_horas', '5000')
        self.assertEqual(self.Cuarto._retencion_horas(), modelo.MAX_RETENCION_HORAS)
        self.Param.set_param('dcasa_cuarto.retencion_horas', 'x')
        self.assertEqual(self.Cuarto._retencion_horas(), 24)

    def test_las_huellas_viejas_se_limpian(self):
        uso = self.Uso.create({'token': 'huella-vieja', 'huella_visitante': 'abc',
                               'fecha': fields.Datetime.now() - timedelta(hours=30)})
        self.Uso._cron_limpiar()
        self.assertFalse(uso.huella_visitante)

    # --- seguridad ------------------------------------------------------------------------------

    def test_nadie_sin_permiso_toca_el_registro_ni_las_fotos(self):
        for modelo_ in ('dcasa.cuarto.uso', 'dcasa.cuarto.imagen'):
            with self.assertRaises(AccessError):
                self.env[modelo_].with_user(self.vendedora).search([])
            with self.assertRaises(AccessError):
                self.env[modelo_].with_user(self.publico).search([])

    def test_solo_gerencia_y_administradores_cambian_los_ajustes(self):
        for usuario in (self.gerente, self.admin):
            ajustes = self.env['dcasa.cuarto.ajustes'].with_user(usuario).create({})
            ajustes.write({'modo': 'admins'})
            ajustes.execute()
            self.assertEqual(self.Cuarto._modo(), 'admins')
            self.Param.set_param('dcasa_cuarto.modo', 'publico')
        with self.assertRaises(AccessError):
            self.env['dcasa.cuarto.ajustes'].with_user(self.vendedora).create({}).execute()

    # --- la conversación con el Worker ---------------------------------------------------------

    def _worker(self, respuesta):
        vistos = []

        def falso(modelo_, metodo, ruta, datos=None, timeout=None, max_respuesta=None):
            vistos.append((metodo, ruta, datos, timeout))
            return respuesta
        return vistos, patch.object(type(self.env['dcasa.juan.cliente']), '_pedir', falso)

    def test_al_worker_solo_viajan_las_dos_imagenes_y_numeros_fijos(self):
        ok = {'conectado': True, 'estado_http': 200, 'error': None, 'causa': None,
              'cuerpo': {'ok': True, 'imagen_base64': _resultado_bueno_b64(), 'costo_usd': 0.01}}
        vistos, parche = self._worker(ok)
        with parche:
            self.assertEqual(self._generar()['estado'], 'listo')
        metodo, ruta, datos, timeout = vistos[0]
        self.assertEqual((metodo, ruta, timeout), ('POST', '/odoo/cuarto', modelo.TIMEOUT_CUARTO))
        self.assertEqual(sorted(datos), ['costo_por_llamada_usd', 'cuarto', 'intento', 'producto', 'proveedor'])
        self.assertEqual(sorted(datos['cuarto']), ['base64', 'mime'])
        self.assertEqual(datos['proveedor'], 'muse')

    def test_si_el_worker_no_contesta_a_tiempo_se_cuenta_una_llamada_por_si_acaso(self):
        vistos, parche = self._worker({'conectado': False, 'estado_http': None, 'cuerpo': {}, 'causa': 'tardo',
                                       'error': 'El Worker de Juan tardó demasiado.'})
        with parche:
            self.assertEqual(self._generar()['estado'], 'no_ahora')
        self.Uso.invalidate_model()
        self.assertAlmostEqual(self.Uso.search([], limit=1).costo_usd, 0.01)

    def test_una_causa_rara_del_worker_se_vuelve_error(self):
        vistos, parche = self._worker({'conectado': True, 'estado_http': 200, 'error': None, 'causa': None,
                                       'cuerpo': {'ok': False, 'causa': '<script>alert(1)</script>'}})
        with parche:
            resultado = self.Cuarto._llamar_proveedor(b'a', b'b', 1)
        self.assertEqual(resultado['causa'], 'error')

    def test_el_resultado_se_guarda_como_jpeg_sin_metadatos(self):
        imagen = _cuarto()
        ImageDraw.Draw(imagen).rectangle([200, 250, 460, 400], fill=CAMA)
        crudo = io.BytesIO()
        imagen.save(crudo, 'PNG')   # Muse puede devolver PNG
        with self._ia(base64.b64encode(crudo.getvalue()).decode()):
            token = self._generar()['token']
        guardado, mime = self.env['dcasa.cuarto.imagen']._dcasa_leer(token, 'despues')
        self.assertEqual(mime, 'image/jpeg')
        self.assertEqual(Image.open(io.BytesIO(guardado)).format, 'JPEG')

    # --- hallazgos de la auditoría independiente (2026-12-09) -----------------------------------

    def test_una_respuesta_grande_del_worker_no_se_pierde(self):
        """Hallazgo 1: Odoo ignoraba en silencio las respuestas de más de 256 KB (casi toda imagen de Muse)."""
        grande = base64.b64encode(_jpeg(Image.effect_noise((1600, 1200), 90).convert('RGB'))).decode()
        self.assertGreater(len(grande), 300 * 1024)
        cuerpo = f'{{"ok": true, "costo_usd": 0.01, "imagen_base64": "{grande}"}}'.encode()

        class Falsa:
            status_code = 200
            content = cuerpo

            def json(self_):
                import json
                return json.loads(cuerpo)
        ajustes = self.env['dcasa.juan.ajustes']
        with patch.object(type(ajustes), 'url_worker', lambda *a: 'https://juan.example'), \
                patch.object(type(ajustes), 'token_worker', lambda *a: 'token'), \
                patch('requests.request', lambda *a, **k: Falsa()):
            resultado = self.Cuarto._llamar_proveedor(b'a', b'b', 1)
        self.assertTrue(resultado['ok'], resultado)
        self.assertEqual(resultado['imagen_base64'], grande)

    def test_un_200_vacio_del_worker_cuenta_una_llamada(self):
        vistos, parche = self._worker({'conectado': True, 'estado_http': 200, 'error': None, 'causa': None,
                                       'cuerpo': {}})
        with parche:
            resultado = self.Cuarto._llamar_proveedor(b'a', b'b', 1)
        self.assertFalse(resultado['ok'])
        self.assertAlmostEqual(resultado['costo_usd'], 0.01)

    def test_una_imagen_gigante_se_rechaza_antes_de_abrirla_entera(self):
        """Hallazgo 3: un PNG liso de 280 KB que se expande a ~1 GB de memoria."""
        gigante = Image.new('RGB', (9400, 9400), (200, 200, 200))
        crudo = io.BytesIO()
        gigante.save(crudo, 'PNG', optimize=False, compress_level=9)
        del gigante
        self.assertLess(len(crudo.getvalue()), 1536 * 1024)
        class Cargo(BaseException):   # no es una Exception: si se carga, la prueba no puede tragárselo
            pass
        with patch('PIL.Image.Image.load', side_effect=Cargo('no debía cargarla entera')):
            self.assertEqual(self._generar(foto=base64.b64encode(crudo.getvalue()).decode())['estado'], 'formato')

    def test_sin_r2_la_foto_no_cae_en_la_base_en_produccion(self):
        """Hallazgo 4: sin credenciales de R2 la foto se guardaba en la base (y en sus copias de 45 días)."""
        Imagen = self.env['dcasa.cuarto.imagen']
        with patch.object(type(Imagen), '_permite_db', lambda *a: False), \
                patch.object(type(Imagen), '_conf_r2', lambda *a: None):
            with self._ia(_resultado_bueno_b64()):
                self.assertEqual(self._generar()['estado'], 'no_ahora')
        self.assertFalse(Imagen.sudo().search_count([]))

    def test_con_claves_de_turnstile_la_pagina_las_trae_y_el_servidor_las_exige(self):
        """Hallazgo 2: la página nunca mandaba el token; con claves puestas todo fallaba."""
        self.assertEqual(self.Cuarto._turnstile_clave_publica(), '')
        self.Param.set_param('cf.turnstile_site_key', 'clave-publica')
        self.Param.set_param('cf.turnstile_secret_key', 'clave-secreta')
        self.assertEqual(self.Cuarto._turnstile_clave_publica(), 'clave-publica')


    # --- auditoría 4 (seguridad y dinero, 2026-12-10) -------------------------------------------------

    @staticmethod
    def _reloj_que_salta():
        """Un reloj que marca 0 la primera vez y, desde la segunda, 31 s después (Odoo también lo lee: no se acaba)."""
        vueltas = []

        def reloj():
            vueltas.append(1)
            return 0.0 if len(vueltas) == 1 else modelo.MAX_ESPERA_ANTES_DE_LLAMAR_S + 1.0
        return reloj

    def _imagenes_de(self, token):
        return self.env['dcasa.cuarto.imagen'].sudo().search([('uso_id.token', '=', token)]).mapped('tipo')

    def test_una_foto_con_un_lado_absurdo_se_rechaza_sin_reservar_nada(self):
        """Una tira de 9000 × 400 no pasa de los píxeles del tope, pero sí del lado máximo."""
        tira = io.BytesIO()
        Image.new('RGB', (9000, 400), (200, 200, 200)).save(tira, 'PNG')
        with self._ia(_resultado_bueno_b64()):
            self.assertEqual(self._generar(foto=base64.b64encode(tira.getvalue()).decode())['estado'], 'formato')
        self.assertFalse(self.Uso.search_count([]), 'No se reservó (ni se gastó) nada')

    def test_un_exif_roto_es_un_problema_de_la_foto_no_del_producto(self):
        with self._ia(_resultado_bueno_b64()), \
                patch('PIL.ImageOps.exif_transpose', side_effect=ValueError('EXIF corrupto')):
            self.assertEqual(self._generar()['estado'], 'formato')

    def test_si_la_vista_no_sale_la_foto_del_cuarto_se_borra_ya(self):
        for ia, sesion in ((self._ia(ok=False, causa=modelo.CAUSAS_DEL_CUARTO[0]), 'rechazada'),
                           (self._ia(ok=False, causa='error'), 'falla')):
            with self.subTest(sesion), ia:
                resultado = self._generar(sesion=sesion, conexion=f'198.51.100.{len(sesion)}')
                uso = self.Uso.search([('huella_visitante', '!=', False)], order='id desc', limit=1)
                self.assertNotEqual(resultado['estado'], 'listo')
                self.assertFalse(self.env['dcasa.cuarto.imagen'].sudo().search_count([('uso_id', '=', uso.id)]))

    def test_si_no_es_fiel_al_final_la_foto_se_borra_y_si_se_reintenta_se_queda(self):
        with self._ia(_foto_cuarto_b64()):
            primero = self._generar()
            self.assertEqual(primero['estado'], 'reintentar')
            self.assertEqual(self._imagenes_de(primero['token']), ['antes'], 'Para el segundo intento')
            self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertFalse(self._imagenes_de(primero['token']))

    def test_las_vistas_en_curso_hacen_esperar_pero_no_apagan_la_funcion(self):
        self.Param.set_param('dcasa_cuarto.tope_mes_usd', '0.02')
        self.Param.set_param('dcasa_cuarto.costo_por_llamada_usd', '0.01')
        for i in range(2):   # dos vistas de otras personas esperando a la IA (todavía no gastaron)
            self.Uso.create({'token': f'en-curso-{i}', 'resultado': 'reservado', 'fecha': fields.Datetime.now()})
        llamadas = []
        with patch.object(DcasaCuarto, '_llamar_proveedor', lambda *a, **k: llamadas.append(1)):
            self.assertIn(self._generar()['estado'], ('ocupado', 'no_ahora'))
        self.assertFalse(llamadas)
        self.assertEqual(self.Cuarto._modo(), 'publico', 'Un rato de tráfico no la apaga todo el mes')

    def test_si_la_peticion_ya_lleva_mucho_no_se_llama_a_la_ia(self):
        llamadas = []
        reloj = self._reloj_que_salta()
        with patch.object(DcasaCuarto, '_llamar_proveedor', lambda *a, **k: llamadas.append(1)), \
                patch.object(modelo.time, 'monotonic', reloj):
            self.assertEqual(self._generar()['estado'], 'no_ahora')
        self.assertFalse(llamadas, 'Nadie vería la imagen y se pagaría igual')

    def test_un_segundo_intento_tarde_se_guarda_para_el_proximo_toque(self):
        with self._ia(_foto_cuarto_b64()):
            primero = self._generar()
        reloj = self._reloj_que_salta()
        with patch.object(modelo.time, 'monotonic', reloj):
            tarde = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(tarde['estado'], 'ocupado')
        self.assertEqual(self._imagenes_de(primero['token']), ['antes'], 'La foto se queda para retomarla')
        with self._ia(_resultado_bueno_b64()):
            otra = self.Cuarto._dcasa_reintentar(self.website, self.publico, 'sesion-1', primero['token'])
        self.assertEqual(otra['estado'], 'listo')

    def test_un_cuerpo_que_dice_costo_cero_no_se_cobra(self):
        """El Worker contestó y dice que no llamó a Muse (p. ej. la revisión tardó): no se inventa un gasto."""
        _vistos, parche = self._worker({'conectado': False, 'estado_http': 504, 'error': 'tardó', 'causa': 'tardo',
                                        'cuerpo': {'ok': False, 'causa': 'tardo', 'costo_usd': 0}})
        with parche:
            self.assertEqual(self.Cuarto._llamar_proveedor(b'a', b'b', 1)['costo_usd'], 0.0)

    def test_el_costo_por_llamada_no_baja_de_un_minimo(self):
        self.Param.set_param('dcasa_cuarto.costo_por_llamada_usd', '0')
        self.assertEqual(self.Cuarto._costo_por_llamada(), modelo.MIN_COSTO_POR_LLAMADA)

    def test_si_la_subida_a_r2_falla_no_queda_fila_huerfana(self):
        Imagen = self.env['dcasa.cuarto.imagen']

        class R2Roto:
            def put_object(self_, **k):
                raise OSError('R2 no contesta')
        uso = self.Uso.create({'token': 'subida-rota', 'resultado': 'reservado'})
        with patch.object(type(Imagen), '_conf_r2', lambda *a: {'bucket': 'x'}), \
                patch('odoo.addons.dcasa_adjuntos_r2.r2.cliente', lambda conf: R2Roto()), \
                patch.object(type(Imagen), '_dcasa_borrar', lambda recs: recs.unlink()), \
                self.assertRaises(OSError):
            Imagen._dcasa_guardar(uso.id, uso.token, 'antes', b'x', 'image/jpeg', 24)
        self.assertFalse(Imagen.sudo().search_count([('uso_id', '=', uso.id)]))

    def test_la_pagina_del_resultado_no_baja_la_imagen(self):
        with self._ia(_resultado_bueno_b64()):
            token = self._generar()['token']
        Imagen = self.env['dcasa.cuarto.imagen']
        with patch.object(type(Imagen), '_dcasa_leer', side_effect=AssertionError('no debía bajarla')):
            self.assertTrue(Imagen._dcasa_existe(token, 'despues'))
            self.assertFalse(Imagen._dcasa_existe('no-existe', 'despues'))
