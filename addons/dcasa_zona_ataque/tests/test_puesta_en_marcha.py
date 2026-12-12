"""La puesta en marcha de la Zona (``za_puesta_en_marcha``): una lista de qué falta llenar o encender, solo de lectura.

Se prueba cada cosa en sus estados (listo, falta, cuidado, opcional) con datos de prueba, que la respuesta no trae
secretos, que un chequeo roto no tira la lista y quién puede pedirla (solo Gerencia y administración)."""
import json
import re
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.tests.common import TOKEN_ODOO, TOKEN_WORKER, respuesta_http
from odoo.addons.dcasa_sofia.tests.test_sofia_qr import SALUD_QR, SALUD_QR_CAIDO
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import file_path

from ..models import puesta_en_marcha as PM
from .common import AHORA
from .common_medicion import MedicionCase

# Sin «banco»: D'CASA ya no recibe transferencias (2026-12-09), así que no hace falta una cuenta para el cliente.
CLAVES = ['personas', 'boton_rojo', 'agentes', 'qr', 'tope_dia', 'tope_hora', 'worker', 'vuelta_juan', 'descuento',
          'pagos', 'sofia', 'senales', 'comision', 'telegram']
SALUD_DE_JUAN = {'ok': True, 'version': 'a1b2c3d4e5f6', 'canales': SALUD_QR['canales']}
CUENTA = '0099-TRANSFERENCIA-7788'
TOKEN_DE_TELEGRAM = '123456:token-de-telegram-que-no-se-ve'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPuestaEnMarcha(MedicionCase):

    def setUp(self):
        super().setUp()
        self.worker.side_effect = lambda *a, **k: respuesta_http(SALUD_DE_JUAN)

    def lista(self, usuario=None):
        return self.Caso.with_user(usuario or self.gerente).za_puesta_en_marcha()

    def item(self, clave, usuario=None):
        encontrados = [i for g in self.lista(usuario)['grupos'] for i in g['items'] if i['clave'] == clave]
        self.assertEqual(len(encontrados), 1, clave)
        return encontrados[0]

    def estado(self, clave, usuario=None):
        return self.item(clave, usuario)['estado']

    # ------------------------------------------------------------------
    # Quién y qué forma
    # ------------------------------------------------------------------

    def test_solo_gerencia_y_administracion_la_piden(self):
        for usuario in (self.gerente, self.admin):
            self.assertTrue(self.lista(usuario)['grupos'], usuario.name)
        interno = new_test_user(self.env, login='za_pm_interno', name='Interno', groups='base.group_user')
        doble = new_test_user(self.env, login='za_pm_doble', name='Agente con Gerencia',
                              groups='base.group_user,sales_team.group_sale_manager,dcasa_zona_ataque.group_za_agente')
        for usuario in (self.persona, self.agente, self.vendedora, self.caja, interno, doble):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.lista(usuario)

    def test_la_forma_de_lo_que_devuelve(self):
        datos = self.lista()
        self.assertEqual({'listo', 'resumen', 'faltan', 'cuidados', 'conteos', 'grupos', 'generado_en'}, set(datos))
        claves = [i['clave'] for g in datos['grupos'] for i in g['items']]
        self.assertEqual(sorted(claves), sorted(CLAVES))
        self.assertEqual(len(claves), len(set(claves)), 'sin repetir')
        for grupo in datos['grupos']:
            self.assertTrue(grupo['titulo'] and grupo['items'], grupo['clave'])
            for item in grupo['items']:
                self.assertIn(item['estado'], PM.ESTADOS, item['clave'])
                for llave in ('titulo', 'que_es', 'que_pasa_si_falta'):
                    self.assertTrue(item[llave].strip(), f'{item["clave"]}: {llave}')
                self.assertEqual(set(item['accion']), {'texto', 'tipo', 'destino', 'donde', 'puede'}, item['clave'])
                self.assertIn(item['accion']['tipo'], ('accion', 'registro', 'ninguna'))
        self.assertEqual(sum(datos['conteos'].values()), len(CLAVES))
        self.assertEqual(datos['faltan'], datos['conteos']['falta'])
        self.assertEqual(datos['listo'], datos['faltan'] == 0)

    def test_el_resumen_dice_cuantas_faltan_o_que_todo_esta_listo(self):
        self.assertEqual(self.Caso._pm_resumen(0, 0), 'Todo listo: la Zona tiene lo necesario para funcionar.')
        self.assertEqual(self.Caso._pm_resumen(1, 0), 'Te falta 1 cosa para que todo funcione.')
        self.assertEqual(self.Caso._pm_resumen(3, 2), 'Te faltan 3 cosas para que todo funcione.')
        self.assertEqual(self.Caso._pm_resumen(0, 1), 'Lo necesario está listo. Revisa 1 cosa con cuidado.')
        self.assertEqual(self.Caso._pm_resumen(0, 4), 'Lo necesario está listo. Revisa 4 cosas con cuidado.')
        datos = self.lista()
        self.assertEqual(datos['resumen'], self.Caso._pm_resumen(datos['faltan'], datos['cuidados']))

    def test_las_acciones_apuntan_a_pantallas_que_existen(self):
        for grupo in self.lista(self.admin)['grupos']:
            for item in grupo['items']:
                accion = item['accion']
                if accion['tipo'] == 'accion':
                    self.assertTrue(self.env.ref(accion['destino'], raise_if_not_found=False), item['clave'])
                elif accion['tipo'] == 'registro':
                    modelo, _, ident = accion['destino'].partition(':')
                    self.assertTrue(self.env[modelo].browse(int(ident)).exists(), item['clave'])

    def test_el_boton_dice_si_este_usuario_puede_abrir_el_sitio(self):
        """Gerencia no cambia usuarios (eso es de administración): el botón lo dice en vez de dar un error de acceso."""
        self.assertFalse(self.item('personas', self.gerente)['accion']['puede'])
        self.assertTrue(self.item('personas', self.admin)['accion']['puede'])
        self.assertTrue(self.item('tope_hora', self.gerente)['accion']['puede'], 'los ajustes de la Zona sí')

    # ------------------------------------------------------------------
    # Cada cosa en sus estados
    # ------------------------------------------------------------------

    def test_personas(self):
        self.persona.active = self.persona2.active = False
        self.assertEqual(self.estado('personas'), 'falta')
        self.persona.active = True
        item = self.item('personas')
        self.assertEqual(item['estado'], 'listo')
        self.assertIn('Pamela Zona', item['valor'])

    def test_boton_rojo(self):
        self.assertEqual(self.estado('boton_rojo'), 'listo')
        self.za._pausar(self.persona)
        item = self.item('boton_rojo')
        self.assertEqual(item['estado'], 'cuidado')
        self.assertIn('Pamela Zona', item['valor'])
        self.za._reanudar(self.gerente)
        self.assertEqual(self.estado('boton_rojo'), 'listo')

    def test_agentes(self):
        Ficha = type(self.env['brian.agente.ia'])
        Agentes = type(self.env['brian.agentes'])
        with patch.object(Ficha, '_activos', return_value=[]):
            self.assertEqual(self.estado('agentes'), 'opcional')
        with patch.object(Ficha, '_activos', return_value=[1, 2]), \
                patch.object(Agentes, 'pausados', return_value=False):
            item = self.item('agentes')
            self.assertEqual((item['estado'], item['valor']), ('listo', '2 activos'))
        with patch.object(Ficha, '_activos', return_value=[1]), patch.object(Agentes, 'pausados', return_value=True):
            self.assertEqual(self.estado('agentes'), 'cuidado')

    def test_whatsapp_de_seguimiento(self):
        self.ajustes.qr_seguimiento_activo = False
        apagado = self.item('qr')
        self.assertEqual(apagado['estado'], 'falta')
        self.assertEqual(apagado['accion']['destino'], PM.ACCION_AJUSTES_DE_JUAN)
        self.ajustes.qr_seguimiento_activo = True
        self.salud.return_value = SALUD_QR_CAIDO
        caido = self.item('qr')
        self.assertEqual(caido['estado'], 'falta')
        self.assertEqual(caido['accion']['destino'], PM.ACCION_CONEXIONES)
        self.salud.return_value = SALUD_QR
        self.assertEqual(self.estado('qr'), 'listo')

    def test_tope_de_personas_nuevas_por_dia(self):
        self.za.primeros_por_dia = 0
        sin_tope = self.item('tope_dia')
        self.assertEqual((sin_tope['estado'], sin_tope['valor']), ('cuidado', 'Sin tope'))
        self.assertIn('LIMITE_FRIOS_DIA', sin_tope['detalle'])
        self.assertIn('Confírmalo', sin_tope['detalle'])
        self.za.primeros_por_dia = 10
        self.assertEqual(self.item('tope_dia')['estado'], 'listo')
        self.za.primeros_por_dia = 1
        self.assertEqual(self.item('tope_dia')['valor'], '1 persona nueva por día')
        self.za.primeros_por_dia = PM.PUENTE_FRIOS_POR_DIA_DE_FABRICA + 5
        self.assertEqual(self.item('tope_dia')['estado'], 'cuidado', 'pasa del tope del puente: confírmalo')

    def test_tope_por_hora_de_la_rafaga_y_el_lote(self):
        self.za.rafaga_por_hora = 0
        self.assertEqual(self.estado('tope_hora'), 'falta')
        self.za.rafaga_por_hora = 12
        item = self.item('tope_hora')
        self.assertEqual((item['estado'], item['valor']), ('listo', '12 clientes por hora'))

    def test_descuento_maximo(self):
        self.za.descuento_max_pct = 0
        self.assertEqual(self.estado('descuento'), 'opcional')
        self.za.descuento_max_pct = 7.5
        item = self.item('descuento')
        self.assertEqual((item['estado'], item['valor']), ('listo', 'Hasta 7.5 %'))

    def test_minutos_para_que_vuelva_juan(self):
        self.za.minutos_vuelta_juan = 0
        vacio = self.item('vuelta_juan')
        self.assertEqual(vacio['estado'], 'opcional')
        self.assertIn('pausa de Juan', vacio['valor'])
        self.za.minutos_vuelta_juan = 25
        self.assertEqual(self.item('vuelta_juan')['valor'], '25 minutos')

    def test_juan_en_modo_zona(self):
        listo = self.item('worker')
        self.assertEqual(listo['estado'], 'listo')
        self.assertIn('a1b2c3d', listo['valor'])
        self.assertNotIn('a1b2c3d4e5f6', listo['valor'], 'solo el principio de la versión')
        # Una versión que no habla del WhatsApp de seguimiento: responde, pero hay que desplegar la nueva.
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': True, 'version': 'vieja', 'canales': {}})
        self.assertEqual(self.estado('worker'), 'cuidado')
        # El día que el Worker diga «modo_zona» por sí mismo, se le cree a él.
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': True, 'version': 'x', 'modo_zona': True})
        self.assertEqual(self.estado('worker'), 'listo')
        # No responde, o no acepta la clave: «cuidado», sin romper la pantalla.
        self.worker.side_effect = lambda *a, **k: respuesta_http({'error': 'no autorizado'}, 401)
        self.assertEqual(self.estado('worker'), 'cuidado')
        self.worker.side_effect = OSError('sin red')
        self.assertEqual(self.estado('worker'), 'cuidado')
        self.assertTrue(self.lista()['grupos'])

    def test_juan_sin_direccion_ni_clave_falta(self):
        with patch.dict('os.environ', {'JUAN_URL': '', 'JUAN_WORKER_TOKEN': ''}):
            item = self.item('worker')
        self.assertEqual(item['estado'], 'falta')
        self.assertEqual(item['accion']['tipo'], 'ninguna')

    def test_la_transferencia_ya_no_se_ofrece_ni_pide_cuenta_bancaria(self):
        """D'CASA ya no recibe transferencias (2026-12-09): ni la cuenta de la empresa es algo que «falta», ni la
        transferencia sale entre las formas que se ofrecen, aunque la empresa tenga su cuenta cargada."""
        empresa = self.env.company.partner_id
        empresa.bank_ids.unlink()
        sin_cuenta = self.lista()
        self.env['res.partner.bank'].create({'acc_number': CUENTA, 'partner_id': empresa.id})
        con_cuenta = self.lista()
        for datos in (sin_cuenta, con_cuenta):
            claves = [i['clave'] for g in datos['grupos'] for i in g['items']]
            self.assertNotIn('banco', claves)
            texto = json.dumps(datos, ensure_ascii=False).lower()
            self.assertNotIn('transferencia', texto.replace('transferencias ya no se reciben', ''), 'solo el aviso')
            self.assertNotIn('cuenta bancaria', texto)
            self.assertNotIn('7788', texto)
        self.assertEqual(sin_cuenta['conteos'], con_cuenta['conteos'], 'la cuenta del banco no cambia nada aquí')
        pagos = self.item('pagos')
        self.assertNotIn('Transferencia', pagos['valor'])
        self.assertIn('Transferencias ya no se reciben', pagos['que_es'])
        self.assertNotIn('transferencia', pagos['que_pasa_si_falta'].lower())
        self.assertFalse(hasattr(self.Caso, '_pm_chequeo_banco'))

    def test_formas_de_pago(self):
        Caso = type(self.Caso)
        with patch.object(Caso, '_za_proveedor_en_linea', return_value=self.env['payment.provider']):
            sin_tienda = self.item('pagos')
        self.assertEqual(sin_tienda['estado'], 'opcional')
        self.assertIn('Sitio web', sin_tienda['valor'])
        self.assertNotIn('Yappy', sin_tienda['valor'])
        self.assertEqual(sin_tienda['valor'], 'Sitio web, Abonos')
        con_yappy = self.env['payment.provider'].new({})
        with patch.object(Caso, '_za_proveedor_en_linea', side_effect=lambda c: con_yappy if c == 'yappy' else
                          self.env['payment.provider']):
            item = self.item('pagos')
        self.assertEqual(item['estado'], 'listo')
        self.assertIn('Yappy', item['valor'])
        self.assertNotIn('Tarjeta', item['valor'])

    def test_sofia(self):
        self.ajustes.sofia_manana = False
        self.assertEqual(self.estado('sofia'), 'falta')
        self.ajustes.sofia_manana = True
        cron = self.env.ref('dcasa_sofia.ir_cron_sofia_manana')
        cron.active = False
        apagado = self.item('sofia')
        self.assertEqual(apagado['estado'], 'falta')
        self.assertIn('desactivada', apagado['detalle'])
        cron.active = True
        self.assertEqual(self.estado('sofia'), 'listo')

    def test_senales_de_intencion(self):
        self.za.senales_extra = False
        vacio = self.item('senales')
        self.assertEqual(vacio['estado'], 'opcional')
        self.assertIn('de siempre', vacio['valor'])
        self.za.senales_extra = 'cuántas cuotas\n\naceptan tarjeta'
        propias = self.item('senales')
        self.assertEqual(propias['estado'], 'listo')
        self.assertIn('+ 2 tuyas', propias['valor'])

    def test_comision_sin_cifras_ni_ventas_es_opcional_y_con_ventas_sin_cifras_pide_cuidado(self):
        self.assertEqual(self.item('comision')['estado'], 'opcional')
        partner, _conv, _lead, caso = self.caso_nuevo('Nora Comisión', '61100777')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')   # a la hora del pase: un mensaje anterior no cuenta
        self.factura(partner, 100.0, vendedora=self.vendedora)
        venta = self.Atribucion.search([('caso_id', '=', caso.id)])
        self.assertTrue(venta, 'la venta quedó atribuida a la Zona')
        self.assertEqual(venta.comision_estado, 'sin-reglas')
        item = self.item('comision')
        self.assertEqual(item['estado'], 'cuidado')
        self.assertIn('1 venta', item['detalle'])
        self.cifras(comision=5.0)
        listo = self.item('comision')
        self.assertEqual(listo['estado'], 'listo')
        self.assertIn('Versión', listo['valor'])

    def test_telegram_de_gerencia(self):
        Enlace = self.env['brian.telegram.enlace'].sudo()
        Enlace.search([]).unlink()
        with patch.dict('os.environ', {'TELEGRAM_BOT_TOKEN': ''}):
            self.env['ir.config_parameter'].sudo().set_param('dcasa_brian.telegram_token', '')
            self.assertEqual(self.estado('telegram'), 'falta')
            self.assertEqual(self.item('telegram')['accion']['tipo'], 'ninguna', 'la clave del bot es del despliegue')
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian.telegram_token', TOKEN_DE_TELEGRAM)
        sin_nadie = self.item('telegram')
        self.assertEqual(sin_nadie['estado'], 'falta')
        self.assertEqual(sin_nadie['accion']['destino'], PM.ACCION_TELEGRAM)
        Enlace.create({'user_id': self.gerente.id, 'chat_id': '4242', 'nombre': 'Gema'})
        listo = self.item('telegram')
        self.assertEqual(listo['estado'], 'listo')
        self.assertIn('1 persona de Gerencia', listo['valor'])
        self.env.ref('dcasa_zona_ataque.ir_cron_za_resumen_nocturno').active = False
        self.assertEqual(self.estado('telegram'), 'cuidado')

    # ------------------------------------------------------------------
    # Que no se rompa, que no cambie nada y que no suelte secretos
    # ------------------------------------------------------------------

    def test_un_chequeo_roto_sale_en_cuidado_y_no_tira_la_lista(self):
        with patch.object(type(self.Caso), '_pm_chequeo_pagos', side_effect=RuntimeError('algo se rompió')):
            datos = self.lista()
        pagos = next(i for g in datos['grupos'] for i in g['items'] if i['clave'] == 'pagos')
        self.assertEqual((pagos['estado'], pagos['valor']), ('cuidado', 'No pude comprobarlo'))
        self.assertNotIn('algo se rompió', json.dumps(datos), 'el error técnico no se le enseña a nadie')
        self.assertEqual(sum(len(g['items']) for g in datos['grupos']), len(CLAVES), 'las demás cosas salen igual')

    def test_un_error_de_base_de_datos_en_un_chequeo_tampoco_tira_la_lista(self):
        def roto(self_):
            self_.env.cr.execute('SELECT * FROM tabla_que_no_existe')
        with patch.object(type(self.Caso), '_pm_chequeo_personas', roto), self.assertLogs('odoo.sql_db', 'ERROR'):
            datos = self.lista()
        self.assertEqual(next(i for g in datos['grupos'] for i in g['items'] if i['clave'] == 'personas')['estado'],
                         'cuidado')
        self.assertTrue(self.item('descuento'), 'la transacción sigue sirviendo')

    def test_no_trae_ningun_secreto(self):
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian.telegram_token', TOKEN_DE_TELEGRAM)
        self.env['res.partner.bank'].create({'acc_number': CUENTA, 'partner_id': self.env.company.partner_id.id})
        texto = json.dumps(self.lista(self.admin))
        for secreto in (TOKEN_WORKER, TOKEN_ODOO, TOKEN_DE_TELEGRAM, CUENTA, 'pimienta-de-prueba'):
            self.assertNotIn(secreto, texto, secreto)

    def test_solo_lee_no_cambia_nada(self):
        self.za.rafaga_por_hora = 0
        antes = (self.za.write_date, self.ajustes.write_date, self.Evento.search_count([]),
                 self.env['ir.config_parameter'].sudo().search_count([]))
        self.lista()
        self.lista(self.admin)
        despues = (self.za.write_date, self.ajustes.write_date, self.Evento.search_count([]),
                   self.env['ir.config_parameter'].sudo().search_count([]))
        self.assertEqual(antes, despues)
        self.assertEqual(self.za.rafaga_por_hora, 0, 'no sugiere ni pone ninguna cifra')

    def test_no_sugiere_cifras_de_negocio(self):
        """Ningún texto le dice a la dueña qué número poner: solo dice dónde se pone."""
        datos = json.dumps(self.lista(), ensure_ascii=False)
        for frase in ('te recomendamos', 'recomendamos', 'lo ideal', 'pon entre', 'te sugerimos'):
            self.assertNotIn(frase, datos.lower())

    def test_la_funcion_se_ofrece_a_la_pantalla_y_el_menu_es_solo_de_gerencia(self):
        self.assertIn('za_puesta_en_marcha', self.Caso.with_user(self.gerente).za_estado()['funciones'])
        menu = self.env.ref('dcasa_zona_ataque.menu_za_puesta')
        accion = self.env.ref('dcasa_zona_ataque.accion_za_puesta_en_marcha')
        self.assertEqual((menu.parent_id, menu.action), (self.env.ref('dcasa_zona_ataque.menu_za'), accion))
        self.assertEqual((accion.type, accion.tag), ('ir.actions.client', 'dcasa_zona_ataque.puesta_en_marcha'))
        self.assertEqual(accion.path, 'zona-de-ataque-puesta-en-marcha')
        self.assertNotEqual(accion.path, self.env.ref('dcasa_zona_ataque.accion_za_resultados').path)
        Menu = self.env['ir.ui.menu']
        for usuario in (self.gerente, self.admin):
            self.assertIn(menu.id, Menu.with_user(usuario)._visible_menu_ids(), usuario.name)
        for usuario in (self.persona, self.vendedora, self.agente, self.caja):
            self.assertNotIn(menu.id, Menu.with_user(usuario)._visible_menu_ids(), usuario.name)


PANTALLA = 'dcasa_zona_ataque/static/src/pantalla'
ARCHIVOS = ('js/puesta_en_marcha.js', 'xml/puesta_en_marcha.xml', 'scss/puesta_en_marcha.scss')


def leer(ruta):
    with open(file_path(ruta), encoding='utf-8') as archivo:
        return archivo.read()


@tagged('post_install', '-at_install')
class TestLosArchivosDeLaPuestaEnMarcha(TransactionCase):

    def test_estan_en_el_paquete_del_panel(self):
        rutas = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_backend', {})}
        esperados = {f'/{PANTALLA}/{archivo}' for archivo in ARCHIVOS}
        self.assertTrue(esperados <= rutas, esperados - rutas)

    def test_la_hoja_compila_y_sigue_la_marca(self):
        paquete = self.env['ir.qweb']._get_asset_bundle('web.assets_backend', css=True, js=False)
        paquete.css()
        self.assertEqual(paquete.css_errors, [])
        scss = re.sub(r'//[^\n]*', '', leer(f'{PANTALLA}/scss/puesta_en_marcha.scss'))
        self.assertNotIn('gradient(', scss, 'sistema plano: sin degradados')
        self.assertNotIn('box-shadow', scss, 'sistema plano: sin sombras')
        self.assertNotIn('!important', scss)
        self.assertNotRegex(scss, r'#FED00F|#fed00f|--za-amarillo', 'el amarillo solo va sobre azul y aquí no se usa')
        self.assertNotRegex(scss, r'\b(min|max|clamp)\(', 'libsass no mezcla unidades en min(), max() ni clamp()')
        self.assertNotRegex(scss, r'#[0-9A-Fa-f]{3,8}\b', 'los colores salen de las variables --za-*')
        self.assertIn('prefers-reduced-motion', leer(f'{PANTALLA}/scss/pantalla.scss'), 'las transiciones se apagan')

    def test_la_raiz_baja_con_scroll_y_la_accion_esta_registrada(self):
        plantilla = leer(f'{PANTALLA}/xml/puesta_en_marcha.xml')
        self.assertIn('class="o_action o_za o_za_pm"', plantilla, 'la raíz lleva o_za: así la cubre la regla de scroll')
        js = leer(f'{PANTALLA}/js/puesta_en_marcha.js')
        self.assertRegex(js, r'registry\.category\("actions"\)\.add\("dcasa_zona_ataque\.puesta_en_marcha", '
                             r'ZaPuestaEnMarcha\)')

    def test_la_pantalla_solo_lee_y_abre_acciones(self):
        """Desde esa pantalla no se enciende ni se cambia nada: la única llamada al servidor es la de leer."""
        solo_la_puesta = leer(f'{PANTALLA}/js/puesta_en_marcha.js')
        llamadas = set(re.findall(r'\.call\(MODELO, "(\w+)"', solo_la_puesta))
        self.assertEqual(llamadas, {'za_puesta_en_marcha'})
        for verbo in ('.write(', '.create(', '.unlink(', 'za_pausar', 'za_reanudar', 'rafaga_por_hora'):
            self.assertNotIn(verbo, solo_la_puesta, verbo)
        self.assertIn('doAction', solo_la_puesta)
