"""La pantalla de trabajo de la Zona (``static/src/pantalla``): lo que hace el servidor por ella.

* El menú «CRM › Zona de Ataque» y su acción solo para la persona de la Zona y Gerencia: la vendedora (y Caja, un
  interno, un agente de IA) ni ven el menú.
* ``za_estado`` también dice qué funciones ``za_*`` trae este servidor (la pantalla enciende un botón solo si su método
  existe) y a qué hora sugiere programar un mensaje (la próxima apertura del horario laboral).
* La Guía apunta a la pantalla; los archivos de la pantalla están en el paquete del panel, siguen la marca (plano, sin
  degradados) y no usan lo que el minificador de Odoo estropea.
"""
import json
import re
from datetime import datetime, time

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools import file_path

from ..models import reglas as R
from ..models.caso_pantalla import proxima_apertura
from .common import AHORA, ZaCase

PANTALLA = 'dcasa_zona_ataque/static/src/pantalla'
FUNCIONES_DEL_NUCLEO = {'za_cola', 'za_tarjeta', 'za_mensajes', 'za_enviar', 'za_tomar', 'za_devolver_al_asistente',
                        'za_descartar', 'za_estado', 'za_pausar', 'za_reanudar', 'za_latido', 'za_esfuerzo'}


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return archivo.read()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElMenuYLaAccion(ZaCase):

    def test_el_menu_abre_la_pantalla_y_solo_lo_ven_la_persona_y_gerencia(self):
        menu = self.env.ref('dcasa_zona_ataque.menu_za')
        accion = self.env.ref('dcasa_zona_ataque.accion_za_pantalla')
        self.assertEqual((accion.type, accion.tag), ('ir.actions.client', 'dcasa_zona_ataque.pantalla'))
        self.assertEqual(menu.action, accion, 'CRM › Zona de Ataque abre la pantalla de trabajo')
        Menu = self.env['ir.ui.menu']
        for usuario in (self.persona, self.persona2, self.gerente):
            self.assertIn(menu.id, Menu.with_user(usuario)._visible_menu_ids(), usuario.name)
        for usuario in (self.vendedora, self.vendedora2, self.caja, self.interno, self.agente):
            self.assertNotIn(menu.id, Menu.with_user(usuario)._visible_menu_ids(), usuario.name)

    def test_la_lista_de_casos_sigue_en_configuracion_para_gerencia_con_su_propia_direccion(self):
        casos = self.env.ref('dcasa_zona_ataque.menu_za_casos')
        self.assertEqual(casos.parent_id, self.env.ref('dcasa_zona_ataque.menu_za_config'))
        Menu = self.env['ir.ui.menu']
        self.assertIn(casos.id, Menu.with_user(self.gerente)._visible_menu_ids())
        self.assertNotIn(casos.id, Menu.with_user(self.persona)._visible_menu_ids())
        self.assertNotEqual(self.env.ref('dcasa_zona_ataque.accion_za_casos').path,
                            self.env.ref('dcasa_zona_ataque.accion_za_pantalla').path,
                            'dos acciones no pueden tener la misma dirección')

    def test_la_api_de_la_pantalla_no_se_abre_a_quien_llega_por_la_direccion(self):
        """Aunque la vendedora escriba la dirección de la pantalla, el servidor le niega todo lo que ella pide."""
        for usuario in (self.vendedora, self.caja, self.interno):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_estado()
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_cola()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEstadoDeLaPantalla(ZaCase):

    def test_za_estado_dice_que_funciones_trae_el_servidor(self):
        for usuario in (self.persona, self.gerente):
            datos = self.Caso.with_user(usuario).za_estado()
            funciones = datos['funciones']
            self.assertEqual(funciones, sorted(set(funciones)), 'ordenadas y sin repetir')
            self.assertTrue(FUNCIONES_DEL_NUCLEO <= set(funciones), usuario.name)
            self.assertTrue(all(f.startswith('za_') for f in funciones))

    def test_las_funciones_son_solo_las_publicas(self):
        """Lo privado (``_za_…``) y lo que no se puede llamar por RPC no se ofrece."""
        funciones = set(self.Caso.with_user(self.persona).za_estado()['funciones'])
        self.assertFalse({f for f in funciones if f.startswith('_')})
        for privado in ('_za_quien', '_za_enviar', '_za_funciones_del_servidor', '_za_fila'):
            self.assertNotIn(privado, funciones)
        # ``_za_enviar`` es ``@api.private`` y ``za_enviar`` no: el público sí, el privado no.
        self.assertIn('za_enviar', funciones)

    def test_za_estado_mantiene_lo_del_nucleo(self):
        datos = self.Caso.with_user(self.persona).za_estado()
        for llave in ('pausada', 'pausada_por', 'pausada_en', 'puede_pausar', 'puede_reanudar', 'qr_disponible',
                      'qr_por_que_no', 'minutos_turno', 'descuento_max_pct', 'usuario'):
            self.assertIn(llave, datos)
        self.assertTrue(datos['puede_pausar'])
        self.assertFalse(datos['puede_reanudar'], 'la persona pausa, no reanuda')
        self.assertTrue(self.Caso.with_user(self.gerente).za_estado()['puede_reanudar'])

    def test_za_pausar_y_za_reanudar_tambien_traen_las_llaves_de_la_pantalla(self):
        pausada = self.Caso.with_user(self.persona).za_pausar()
        self.assertTrue(pausada['pausada'])
        self.assertIn('funciones', pausada)
        reanudada = self.Caso.with_user(self.gerente).za_reanudar()
        self.assertFalse(reanudada['pausada'])
        self.assertIn('programar_sugerido', reanudada)

    def test_la_apertura_sugerida_es_futura_y_viene_en_iso_utc(self):
        datos = self.Caso.with_user(self.persona).za_estado()
        sugerido = datos['programar_sugerido']
        self.assertRegex(sugerido, r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
        ahora = datetime.fromisoformat(AHORA)
        self.assertGreater(H.de_iso(sugerido), ahora, 'el servidor pide más de un minuto: la sugerencia no se pasa')
        self.assertIsInstance(datos['horario_texto'], str)
        self.assertTrue(datos['horario_texto'])

    def test_con_un_horario_de_8_a_5_la_sugerencia_es_a_las_8_de_la_manana_de_panama(self):
        self.ajustes.write({'horario_inicio': 8.0, 'horario_fin': 17.0})
        sugerido = H.de_iso(self.Caso.with_user(self.persona).za_estado()['programar_sugerido'])
        # AHORA es lunes 10:00 en Panamá (ya abierto): la próxima apertura es el martes a las 8:00 (13:00 UTC).
        self.assertEqual(sugerido, datetime(2026, 12, 8, 13, 0))


@tagged('post_install', '-at_install')
class TestLaProximaApertura(TransactionCase):
    """``proxima_apertura``: la función pura (sin base de datos ni reloj)."""

    HORARIO = H.Horario(inicio=time(8, 0), fin=time(17, 0))

    def apertura(self, panama, horario=None):
        """La próxima apertura (texto, hora de Panamá) para un «ahora» en hora de Panamá (``AAAA-MM-DD HH:MM``)."""
        horario = horario or self.HORARIO
        ahora = H.a_utc(datetime.fromisoformat(panama).replace(tzinfo=H.cargar_zona(horario.zona)))
        resultado = proxima_apertura(horario, ahora)
        return H.a_local(resultado, horario).strftime('%Y-%m-%d %H:%M') if resultado else None

    def test_con_el_negocio_cerrado_es_la_apertura_de_hoy(self):
        self.assertEqual(self.apertura('2026-12-07 02:00'), '2026-12-07 08:00')   # lunes de madrugada
        self.assertEqual(self.apertura('2026-12-07 07:50'), '2026-12-07 08:00')

    def test_con_el_negocio_abierto_es_la_de_manana(self):
        self.assertEqual(self.apertura('2026-12-07 10:00'), '2026-12-08 08:00')
        self.assertEqual(self.apertura('2026-12-07 18:30'), '2026-12-08 08:00')

    def test_si_falta_menos_de_dos_minutos_para_abrir_ya_no_sirve(self):
        """El servidor pide que sea dentro de más de un minuto: a las 7:59 la de hoy ya no cuenta."""
        self.assertEqual(self.apertura('2026-12-07 07:59'), '2026-12-08 08:00')
        self.assertEqual(self.apertura('2026-12-07 07:57'), '2026-12-07 08:00')

    def test_se_salta_los_dias_que_no_se_trabaja(self):
        sin_domingo = H.Horario(inicio=time(8, 0), fin=time(17, 0), dias=frozenset({1, 2, 3, 4, 5, 6}))
        self.assertEqual(self.apertura('2026-12-12 20:00', sin_domingo), '2026-12-14 08:00')   # sábado → lunes
        solo_lunes = H.Horario(inicio=time(9, 30), fin=time(12, 0), dias=frozenset({1}))
        self.assertEqual(self.apertura('2026-12-08 10:00', solo_lunes), '2026-12-14 09:30')

    def test_sin_dias_de_trabajo_no_hay_sugerencia(self):
        self.assertIsNone(self.apertura('2026-12-07 10:00', H.Horario(dias=frozenset())))

    def test_la_sugerencia_siempre_cae_dentro_de_lo_que_el_servidor_acepta(self):
        """De 1 minuto a 30 días: probado en cada hora del día con un horario cualquiera."""
        for hora in range(24):
            ahora = datetime(2026, 12, 7, hora, 0)
            sugerido = proxima_apertura(self.HORARIO, ahora)
            self.assertGreater((sugerido - ahora).total_seconds(), 60, hora)
            self.assertLess((sugerido - ahora).days, 8, hora)


@tagged('post_install', '-at_install')
class TestLaGuiaYLosArchivos(ZaCase):

    def test_la_guia_apunta_a_la_pantalla_y_la_explica_con_palabras_sencillas(self):
        guia = json.loads(leer('dcasa_guia/data/guia.json'))
        tarea = next(t for t in guia['tareas'] if t['id'] == 'zona-ataque')
        self.assertEqual(self.env.ref(tarea['destino']['menu']), self.env.ref('dcasa_zona_ataque.menu_za'))
        for frase in ('Programar', 'Tomar', 'Devolver al asistente', 'Descartar', 'Pausar', 'Ajustes', 'celular',
                      'Cerrar venta', 'Nuevo cliente', 'Sugerir', 'Ráfaga', 'Lote de hoy', 'Resultados', 'Caja'):
            self.assertIn(frase, tarea['logras'] + tarea['nota'], frase)
        self.assertLessEqual(len(tarea['titulo']), 90)
        self.assertTrue({'programar mensaje', 'devolver al asistente', 'descartar cliente'} <= set(tarea['palabras']))
        # Nada de cifras de dinero ni de impuestos inventadas en lo que se le dice a la gente.
        self.assertNotRegex(tarea['logras'] + tarea['nota'], r'\$\s?\d|\d\s?%')

    def test_los_archivos_de_la_pantalla_estan_en_el_paquete_del_panel(self):
        rutas = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_backend', {})}
        esperados = {f'/{PANTALLA}/{archivo}' for archivo in (
            'js/pantalla.js', 'js/store.js', 'js/detalle.js', 'js/cola.js', 'js/encabezado.js', 'js/funciones.js',
            'js/formato.js', 'js/almacenamiento.js', 'js/sonido.js', 'xml/pantalla.xml', 'xml/cola.xml',
            'xml/detalle.xml', 'scss/pantalla.scss', 'js/franja_pedido.js', 'xml/franja_pedido.xml')}
        self.assertTrue(esperados <= rutas, esperados - rutas)
        self.assertFalse({r for r in rutas if r.endswith('README_pantalla.md')}, 'el README no es parte del panel')

    def test_la_hoja_sigue_la_marca_y_trae_la_regla_fuerte_de_scroll(self):
        crudo = leer(f'{PANTALLA}/scss/pantalla.scss')
        scss = re.sub(r'//[^\n]*', '', crudo)   # sin los comentarios
        self.assertIn('.o_web_client > .o_action_manager > .o_za.o_action {', scss)
        self.assertRegex(scss, r'\.o_za\.o_action \{[^}]*overflow-y:\s*auto')
        # Sistema plano, y los colores NO son de esta hoja: salen de las variables --za-* de comun/za_marca.scss
        for archivo in (f'{PANTALLA}/scss/pantalla.scss', 'dcasa_zona_ataque/static/src/comun/za_marca.scss',
                        'dcasa_zona_ataque/static/src/comun/za_marca.dark.scss'):
            hoja = re.sub(r'//[^\n]*', '', leer(archivo))
            with self.subTest(archivo=archivo):
                self.assertNotIn('gradient(', hoja, 'sistema plano: sin degradados')
                self.assertNotIn('box-shadow', hoja, 'sistema plano: sin sombras')
                self.assertNotIn('!important', hoja)
                # El amarillo de la marca solo aparece detrás de su variable (y siempre sobre azul): nunca suelto.
                self.assertNotRegex(hoja.replace('var(--dc-amarillo, #FED00F)', ''), r'#FED00F|#fed00f')
        self.assertNotRegex(scss, r'#[0-9A-Fa-f]{3,8}\b', 'pantalla.scss no tiene colores sueltos: usa --za-*')

    def test_la_marca_define_la_paleta_clara_y_la_de_noche_con_los_mismos_nombres(self):
        """Las dos pantallas de la Zona leen estas variables: la de noche pisa a la clara, nombre por nombre."""
        clara = leer('dcasa_zona_ataque/static/src/comun/za_marca.scss')
        noche = leer('dcasa_zona_ataque/static/src/comun/za_marca.dark.scss')
        definidas = set(re.findall(r'(--za-[a-z0-9-]+):', clara))
        de_noche = set(re.findall(r'(--za-[a-z0-9-]+):', noche))
        self.assertTrue({'--za-azul', '--za-marino', '--za-relleno', '--za-fondo', '--za-superficie', '--za-linea',
                         '--za-tinta', '--za-tinta-2', '--za-bien', '--za-mal', '--za-falta', '--za-radio',
                         '--za-radio-chico', '--za-aire', '--za-trans', '--za-rojo'} <= definidas)
        self.assertFalse(de_noche - definidas, 'la noche solo pisa variables que existen de día')
        self.assertTrue({'--za-fondo', '--za-superficie', '--za-tinta', '--za-azul', '--za-relleno'} <= de_noche)
        # Todo lo que las demás hojas de la Zona leen de la marca existe de verdad
        for archivo in (f'{PANTALLA}/scss/pantalla.scss', f'{PANTALLA}/scss/pantalla_funciones.scss',
                        'dcasa_zona_ataque/static/src/resultados/scss/resultados.scss'):
            usadas = set(re.findall(r'var\((--za-[a-z0-9-]+)', leer(archivo)))
            with self.subTest(archivo=archivo):
                self.assertFalse(usadas - definidas, f'variables --za-* que no existen: {sorted(usadas - definidas)}')

    def test_la_marca_va_en_el_paquete_claro_y_su_noche_solo_en_el_oscuro(self):
        claro = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_backend', {})}
        oscuro = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_web_dark', {})}
        marca = '/dcasa_zona_ataque/static/src/comun/za_marca.scss'
        noche = '/dcasa_zona_ataque/static/src/comun/za_marca.dark.scss'
        self.assertIn(marca, claro)
        self.assertNotIn(noche, claro, 'la hoja de noche no entra en el paquete claro')
        self.assertIn(noche, oscuro)

    def test_el_javascript_no_usa_lo_que_el_minificador_de_odoo_estropea(self):
        """«Sin plantillas ``…`` anidadas: el minificador de Odoo (rjsmin) se come los espacios de la de adentro»."""
        for archivo in ('pantalla', 'store', 'detalle', 'cola', 'encabezado', 'funciones', 'formato', 'almacenamiento',
                        'sonido'):
            codigo = leer(f'{PANTALLA}/js/{archivo}.js')
            with self.subTest(archivo=archivo):
                self.assertNotRegex(codigo, r'\$\{[^}`]*`', 'plantilla anidada')
                self.assertNotRegex(codigo, r'\bdebugger\b')
                self.assertNotIn('console.log', codigo)

    def test_las_plantillas_no_llaman_a_funciones_globales_que_owl_no_deja(self):
        """Lo que se aprendió en Sofía: ``String(x)`` y compañía dentro de ``t-att-*`` fallan en el navegador."""
        for archivo in ('pantalla', 'cola', 'detalle'):
            xml = leer(f'{PANTALLA}/xml/{archivo}.xml')
            with self.subTest(archivo=archivo):
                self.assertNotRegex(xml, r'\bt-att-[\w-]+="[^"]*\b(String|Number|Object|JSON|Math)\(')
                self.assertNotRegex(xml, r'\bt-(esc|out)="[^"]*\bObject\.')
                self.assertTrue(re.search(r'<templates xml:space="preserve">', xml))

    def test_el_readme_de_la_pantalla_dice_como_enchufar_una_funcion(self):
        texto = leer('dcasa_zona_ataque/static/src/README_pantalla.md')
        for frase in ('dcasa_za_funciones', 'Cómo se enchufa una función nueva', 'estado.funciones', 'ZaStore',
                      'za_mis_resultados', 'Qué recibe cada lugar'):
            self.assertIn(frase, texto)

    def test_los_filtros_y_los_motivos_de_la_pantalla_son_los_del_servidor(self):
        """Si el servidor cambia un filtro o un motivo de descarte, esta prueba avisa que la pantalla se quedó atrás."""
        formato = leer(f'{PANTALLA}/js/formato.js')

        def claves(constante):
            bloque = re.search(r'export const ' + constante + r' = \[(.*?)\n\];', formato, re.S).group(1)
            return re.findall(r'clave: "([a-z_]+)"', bloque)

        # «todos» no es un botón en la pantalla: sin filtros ya se ven todos (como en Conversaciones, 2026-12-19).
        self.assertEqual(sorted(claves('FILTROS')), sorted(set(R.FILTROS_DE_LA_COLA) - {'todos'}),
                         'los filtros de la pantalla')
        self.assertEqual(claves('MOTIVOS_DE_DESCARTE'), [clave for clave, _nombre in R.MOTIVOS_DE_PERDIDA],
                         'los motivos para descartar, en el mismo orden')
        for filtro in claves('FILTROS'):   # cada filtro existe de verdad en el servidor
            self.assertIn(filtro, self.Caso.with_user(self.persona).za_cola(filtro)['conteos'])
