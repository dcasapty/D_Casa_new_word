"""Zona de Ataque, contrato C2 (docs/ZONA_DE_ATAQUE.md): el cliente de Odoo hacia ``POST /odoo/revisar`` (la guardia de
salida de Juan, que FALLA CERRADO) y hacia ``POST /odoo/sugerir`` con ``versiones: true`` (tres versiones del mensaje).

El Worker es el doble de siempre (``configurar_worker``: parche de ``requests.request``)."""
import os
from unittest.mock import patch

import requests

from odoo.exceptions import AccessError
from odoo.service.model import call_kw
from odoo.tests import tagged

from .common import TOKEN_WORKER, URL_WORKER, JuanCase, respuesta_http

MODULO = 'odoo.addons.dcasa_conversaciones.models.cliente_worker_revisar'
FALLA_CERRADA = {'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'}
TEXTO = 'Hola Ana, la Milán queen cuesta $499.00 + ITBMS. ¡Es un remate!'
LIMPIO = 'Hola Ana, la Milán queen cuesta $499.00 + ITBMS.'


@tagged('post_install', '-at_install')
class TestRevisarTexto(JuanCase):

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()
        self.Cliente = self.env['dcasa.juan.cliente']
        self.worker.return_value = respuesta_http(
            {'ok': True, 'texto': LIMPIO, 'quitado': ['¡Es un remate!'], 'avisos': ['Quité «remate».']})
        # Los datos reales de D'CASA que viajan siempre en ``datos_ok``: el WhatsApp del sitio (ya con el 507).
        self.empresa = self.env.company
        self.website = self.env['website'].sudo().search([], order='sequence, id', limit=1)
        self.empresa.partner_id.bank_ids.unlink()
        self.empresa.phone = False
        self.website.dcasa_whatsapp_number = '+507 6026-1919'
        self.datos_ok = ['50760261919']

    def pedidos(self):
        return [c for c in self.worker.call_args_list if c.args[1] == f'{URL_WORKER}/odoo/revisar']

    # --- Lo que sí funciona ------------------------------------------------------------------------------------

    def test_devuelve_el_texto_limpio_lo_quitado_y_los_avisos(self):
        r = self.Cliente.revisar_texto(TEXTO, precios_ok=['$499.00'])
        self.assertEqual(r, {'ok': True, 'texto': LIMPIO, 'quitado': ['¡Es un remate!'],
                             'avisos': ['Quité «remate».'], 'causa': None})

    def test_pide_la_revision_con_el_contrato_y_el_token_en_la_cabecera(self):
        self.Cliente.revisar_texto(TEXTO, canal='whatsapp_qr', precios_ok=['$499.00', '$1,234.00'])
        (pedido,) = self.pedidos()
        self.assertEqual(pedido.args[0], 'POST')
        self.assertEqual(pedido.kwargs['json'], {'texto': TEXTO, 'canal': 'whatsapp_qr',
                                                 'precios_ok': ['$499.00', '$1,234.00'], 'datos_ok': self.datos_ok})
        self.assertEqual(pedido.kwargs['headers']['Authorization'], f'Bearer {TOKEN_WORKER}')
        self.assertNotIn(TOKEN_WORKER, str(pedido.kwargs['json']), 'el token nunca viaja en el cuerpo')
        self.assertFalse(pedido.kwargs['allow_redirects'])
        self.assertLessEqual(pedido.kwargs['timeout'][1], 15, 'la revisión no hace esperar')

    def test_por_omision_es_el_canal_del_qr_y_sin_montos_permitidos(self):
        self.Cliente.revisar_texto(TEXTO)
        (pedido,) = self.pedidos()
        self.assertEqual(pedido.kwargs['json'], {'texto': TEXTO, 'canal': 'whatsapp_qr', 'precios_ok': [],
                                                 'datos_ok': self.datos_ok})

    def test_los_montos_permitidos_viajan_como_lista_de_textos(self):
        self.Cliente.revisar_texto(TEXTO, precios_ok={'$2.00', '$1.00'})
        self.Cliente.revisar_texto(TEXTO, precios_ok=('$3.00', None, '  ', 4.5))
        self.Cliente.revisar_texto(TEXTO, precios_ok='$499.00')   # una cadena suelta no es una lista de montos
        self.Cliente.revisar_texto(TEXTO, precios_ok=[f'${n}.00' for n in range(500)])
        enviados = [p.kwargs['json']['precios_ok'] for p in self.pedidos()]
        self.assertEqual(enviados[0], ['$1.00', '$2.00'])
        self.assertEqual(enviados[1], ['$3.00', '4.5'])
        self.assertEqual(enviados[2], [])
        self.assertEqual(len(enviados[3]), 200, 'tope de montos')

    def test_los_extras_de_juan_solo_viajan_si_se_dan(self):
        zona = {'activo': True, 'firma': 'Hillary', 'descuento_max_pct': 5.0, 'puede_confirmar_pagos': False,
                'seguimiento_n': None, 'seguimientos_max': 2, 'urgencia_solo_con_stock': True}
        self.Cliente.revisar_texto(TEXTO, 'whatsapp_qr', ['$499.00'], autor='persona', zona=zona,
                                   precios_producto={'$399.00'}, existencias_ok=[2, 2, True, -1, 'x', 7])
        self.Cliente.revisar_texto(TEXTO, autor='robot', zona='no es un diccionario', existencias_ok='2')
        con_extras, sin_extras = (p.kwargs['json'] for p in self.pedidos())
        self.assertEqual(con_extras, {
            'texto': TEXTO, 'canal': 'whatsapp_qr', 'precios_ok': ['$499.00'], 'datos_ok': self.datos_ok,
            'autor': 'persona', 'zona': zona,
            'precios_producto': ['$399.00'], 'existencias_ok': [2, 7]})
        self.assertEqual(sin_extras, {'texto': TEXTO, 'canal': 'whatsapp_qr', 'precios_ok': [],
                                      'datos_ok': self.datos_ok},
                         'lo que no sirve no viaja: la revisión queda en la más estricta')

    def test_emojis_ok_y_el_modo_avisar_viajan_solo_como_se_dan(self):
        """2026-12-19: ``emojis_ok`` (solo ``True``) y ``modo='avisar'`` (solo con una persona; a un agente, nunca)."""
        self.Cliente.revisar_texto(TEXTO, emojis_ok=True)
        self.Cliente.revisar_texto(TEXTO, emojis_ok='sí', modo='avisar')                 # sin persona: no viaja
        self.Cliente.revisar_texto(TEXTO, autor='agente', modo='avisar')
        self.Cliente.revisar_texto(TEXTO, autor='persona', modo='avisar')
        self.Cliente.revisar_texto(TEXTO, autor='persona', modo='relajado')
        emojis, nada, agente, persona, raro = (p.kwargs['json'] for p in self.pedidos())
        self.assertIs(emojis['emojis_ok'], True)
        self.assertNotIn('modo', emojis)
        for pedido in (nada, agente, raro):
            self.assertNotIn('modo', pedido)
            self.assertNotIn('emojis_ok', pedido)
        self.assertEqual(persona['modo'], 'avisar')

    def test_a_revisar_viene_solo_si_el_worker_lo_trae_y_lo_que_no_se_entiende_no_pasa(self):
        self.worker.return_value = respuesta_http(
            {'ok': True, 'texto': TEXTO, 'quitado': [], 'avisos': ['Salió como lo escribiste…'],
             'a_revisar': ['La cama queda en $399.00.']})
        r = self.Cliente.revisar_texto(TEXTO, autor='persona', modo='avisar')
        self.assertEqual((r['ok'], r['texto'], r['a_revisar']), (True, TEXTO, ['La cama queda en $399.00.']))
        self.worker.return_value = respuesta_http({'ok': True, 'texto': TEXTO, 'a_revisar': 'no es una lista'})
        self.assertEqual(self.Cliente.revisar_texto(TEXTO, autor='persona', modo='avisar'), FALLA_CERRADA)

    def test_la_etiqueta_pocas_viaja_solo_si_odoo_la_respalda(self):
        """«quedan pocas» (pedido de la dueña, 2026-12-10): Odoo declara ``disponibilidad_ok``; otra no viaja."""
        self.Cliente.revisar_texto(TEXTO, disponibilidad_ok=['pocas', 'pocas', 'mucho', 7])
        self.Cliente.revisar_texto(TEXTO, disponibilidad_ok='pocas')
        self.Cliente.revisar_texto(TEXTO)
        con, mal, sin = (p.kwargs['json'] for p in self.pedidos())
        self.assertEqual(con['disponibilidad_ok'], ['pocas'])
        self.assertNotIn('disponibilidad_ok', mal)
        self.assertNotIn('disponibilidad_ok', sin)

    def test_un_texto_vacio_no_tiene_nada_que_revisar_y_no_llama_al_worker(self):
        for vacio in ('', '   \n', None, 12345):
            with self.subTest(vacio=vacio):
                self.assertEqual(self.Cliente.revisar_texto(vacio),
                                 {'ok': True, 'texto': '', 'quitado': [], 'avisos': [], 'causa': None})
        self.assertFalse(self.pedidos())

    def test_quitado_y_avisos_pueden_faltar(self):
        self.worker.return_value = respuesta_http({'ok': True, 'texto': LIMPIO})
        self.assertEqual(self.Cliente.revisar_texto(TEXTO),
                         {'ok': True, 'texto': LIMPIO, 'quitado': [], 'avisos': [], 'causa': None})

    # --- datos_ok: el WhatsApp y la cuenta REALES de D'CASA, sin que quien llama los pase ---------------------------

    def datos_enviados(self):
        self.Cliente.revisar_texto(TEXTO)
        return self.pedidos()[-1].kwargs['json']['datos_ok']

    def test_datos_ok_lleva_el_whatsapp_del_sitio_con_el_507(self):
        self.assertEqual(self.datos_enviados(), ['50760261919'])
        # 8 cifras: se le pone el 507 de Panamá, como al botón del sitio
        self.website.dcasa_whatsapp_number = '6026-1919'
        self.assertEqual(self.datos_enviados(), ['50760261919'])
        self.website.dcasa_whatsapp_number = '+507 6026-1919'

    def test_datos_ok_lleva_el_telefono_de_la_empresa(self):
        self.website.dcasa_whatsapp_number = False
        self.empresa.phone = '+507 6000-0000'
        self.assertEqual(self.datos_enviados(), ['50760000000'])
        self.website.dcasa_whatsapp_number = '+507 6026-1919'
        self.assertEqual(self.datos_enviados(), ['50760261919', '50760000000'], 'el del sitio primero, sin repetir')
        self.empresa.phone = '507 6026 1919'
        self.assertEqual(self.datos_enviados(), ['50760261919'], 'el mismo número escrito distinto no se repite')

    def test_datos_ok_lleva_la_cuenta_bancaria_de_la_empresa_si_esta_cargada(self):
        banco = self.env['res.bank'].create({'name': 'Banco de prueba'})
        self.env['res.partner.bank'].create({
            'partner_id': self.empresa.partner_id.id, 'acc_number': '04-30-01-123456-7', 'bank_id': banco.id})
        self.assertEqual(self.datos_enviados(), ['50760261919', '0430011234567'])

    def test_datos_ok_sin_fuentes_es_una_lista_vacia_y_no_rompe(self):
        self.website.dcasa_whatsapp_number = False
        self.assertEqual(self.datos_enviados(), [])
        r = self.Cliente.revisar_texto(TEXTO)
        self.assertEqual((r['ok'], r['texto']), (True, LIMPIO), 'sin datos de la empresa la revisión sigue')

    def test_datos_ok_ignora_lo_que_no_es_un_telefono_o_una_cuenta(self):
        self.website.dcasa_whatsapp_number = False
        self.empresa.phone = 'sin teléfono'
        self.env['res.partner.bank'].create({'partner_id': self.empresa.partner_id.id, 'acc_number': 'ABC'})
        self.assertEqual(self.datos_enviados(), [])

    def test_datos_ok_nunca_trae_datos_de_clientes(self):
        cliente = self.env['res.partner'].create({'name': 'Ana Cliente', 'phone': '+507 6999-8888'})
        self.env['res.partner'].create({'name': 'Otro Cliente', 'phone': '+507 6111-2222'})
        self.env['res.partner.bank'].create({'partner_id': cliente.id, 'acc_number': '999888777666'})
        enviados = str(self.datos_enviados())
        for ajeno in ('69998888', '61112222', '999888777666'):
            self.assertNotIn(ajeno, enviados)
        self.assertEqual(self.datos_enviados(), ['50760261919'])

    def test_datos_ok_se_lee_con_permisos_de_sistema_aunque_llame_una_vendedora(self):
        vendedora = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Vendedora de prueba', 'login': 'vend_datos_ok', 'email': 'vend_datos_ok@example.com',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('sales_team.group_sale_salesman').id])]})
        self.Cliente.with_user(vendedora).revisar_texto(TEXTO)
        self.assertEqual(self.pedidos()[-1].kwargs['json']['datos_ok'], self.datos_ok)

    def test_si_no_se_pueden_leer_los_datos_de_la_empresa_la_revision_sigue_mas_estricta(self):
        with patch.object(type(self.env['website']), 'search', side_effect=ValueError('roto')):
            self.assertEqual(self.Cliente._datos_de_la_empresa(), [])
        self.assertEqual(self.datos_enviados(), self.datos_ok)

    def test_datos_ok_respeta_el_tope(self):
        for n in range(15):
            self.env['res.partner.bank'].create({
                'partner_id': self.empresa.partner_id.id, 'acc_number': f'1234567{n:02d}'})
        datos = self.datos_enviados()
        self.assertEqual(len(datos), 10, 'tope de datos')
        self.assertEqual(datos[0], '50760261919')

    # --- FALLA CERRADO: nunca deja pasar el texto -------------------------------------------------------------

    def test_sin_el_worker_configurado_no_se_puede_revisar(self):
        with patch.dict(os.environ, {'JUAN_URL': '', 'JUAN_WORKER_TOKEN': ''}):
            self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)
        with patch.dict(os.environ, {'JUAN_URL': URL_WORKER, 'JUAN_WORKER_TOKEN': ''}):
            self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)
        with patch.dict(os.environ, {'JUAN_URL': 'http://juan.example.com', 'JUAN_WORKER_TOKEN': TOKEN_WORKER}):
            self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA, 'solo https')
        self.assertFalse(self.pedidos())

    def test_si_el_worker_no_responde_no_se_envia_y_la_red_se_reintenta_una_vez(self):
        self.worker.side_effect = requests.ConnectionError('sin red')
        with patch(f'{MODULO}.PAUSA_ANTES_DE_REINTENTAR', 0):
            self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)
        self.assertEqual(len(self.pedidos()), 2, 'una vez más por si la red se cortó')
        self.worker.reset_mock()
        self.worker.side_effect = [requests.ConnectionError('se cortó'),
                                   respuesta_http({'ok': True, 'texto': LIMPIO, 'quitado': [], 'avisos': []})]
        with patch(f'{MODULO}.PAUSA_ANTES_DE_REINTENTAR', 0):
            r = self.Cliente.revisar_texto(TEXTO)
        self.assertEqual((r['ok'], r['texto'], r['causa']), (True, LIMPIO, None))

    def test_si_el_worker_tarda_demasiado_no_se_envia_ni_se_reintenta(self):
        self.worker.side_effect = requests.ReadTimeout('tardó')
        self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)
        self.assertEqual(len(self.pedidos()), 1)

    def test_un_error_del_worker_no_deja_pasar_el_texto(self):
        casos = [
            ('500 con su causa', respuesta_http({'ok': False, 'causa': 'no_se_pudo_revisar'}, 500)),
            ('503 sin cuerpo', respuesta_http({}, 503)),
            ('400 con motivo', respuesta_http({'ok': False, 'error': 'canal inválido'}, 400)),
            ('401 sin autorización', respuesta_http({'error': 'no autorizado'}, 401)),
            ('404 de un Worker que aún no tiene la ruta', respuesta_http({'error': 'no existe'}, 404)),
            ('200 pero ok falso', respuesta_http({'ok': False, 'causa': 'no_se_pudo_revisar'})),
            ('500 aunque diga ok', respuesta_http({'ok': True, 'texto': TEXTO}, 500)),
            ('302 redirigido', respuesta_http({'ok': True, 'texto': TEXTO}, 302)),
        ]
        for nombre, respuesta in casos:
            with self.subTest(nombre):
                self.worker.return_value = respuesta
                self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)

    def test_una_respuesta_que_no_se_entiende_no_deja_pasar_el_texto(self):
        casos = [
            ('sin ok', {'texto': LIMPIO}),
            ('ok como texto', {'ok': 'true', 'texto': LIMPIO}),
            ('ok falso', {'ok': False, 'texto': LIMPIO}),
            ('sin texto', {'ok': True}),
            ('texto nulo', {'ok': True, 'texto': None}),
            ('texto que no es texto', {'ok': True, 'texto': 123}),
            ('texto que es lista', {'ok': True, 'texto': [LIMPIO]}),
            ('quitado que no es lista', {'ok': True, 'texto': LIMPIO, 'quitado': 'remate'}),
            ('avisos que no es lista', {'ok': True, 'texto': LIMPIO, 'avisos': {'a': 1}}),
            ('cuerpo vacío', {}),
            ('cuerpo que no es un objeto', ['ok']),
        ]
        for nombre, cuerpo in casos:
            with self.subTest(nombre):
                self.worker.return_value = respuesta_http(cuerpo)
                self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)

    def test_un_cuerpo_que_no_es_json_no_deja_pasar_el_texto(self):
        respuesta = respuesta_http({'ok': True, 'texto': LIMPIO})
        respuesta.json.side_effect = ValueError('no es json')
        self.worker.return_value = respuesta
        self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)

    def test_si_la_guardia_quita_todo_no_hay_nada_que_enviar_y_la_causa_es_la_revision(self):
        # Juan contesta ok con texto vacío cuando se quitó todo: aquí es ok=False (no se envía) con su propia causa.
        self.worker.return_value = respuesta_http(
            {'ok': True, 'texto': '  ', 'quitado': ['¡Remate, corre!'], 'avisos': ['Se quitó todo.']})
        self.assertEqual(self.Cliente.revisar_texto('¡Remate, corre!'),
                         {'ok': False, 'texto': '', 'quitado': ['¡Remate, corre!'], 'avisos': ['Se quitó todo.'],
                          'causa': 'revision'})

    def test_nunca_lanza_aunque_algo_falle_por_dentro(self):
        with patch.object(type(self.Cliente), '_pedir', side_effect=RuntimeError('algo se rompió')):
            self.assertEqual(self.Cliente.revisar_texto(TEXTO), FALLA_CERRADA)

    def test_el_texto_del_cliente_no_se_escribe_en_el_registro(self):
        secreto = 'Mi cédula es 8-123-4567 y mi tarjeta 4111 1111 1111 1111'
        self.worker.return_value = respuesta_http({'ok': False}, 500)
        with self.assertLogs(MODULO, 'WARNING') as registro:
            self.assertEqual(self.Cliente.revisar_texto(secreto), FALLA_CERRADA)
        self.assertNotIn('8-123-4567', '\n'.join(registro.output))
        self.assertNotIn('4111', '\n'.join(registro.output))

    def test_no_se_puede_llamar_por_rpc(self):
        with self.assertRaises(AccessError):
            call_kw(self.Cliente, 'revisar_texto', ['hola'], {})
        with self.assertRaises(AccessError):
            call_kw(self.Cliente, 'sugerir_versiones', [1, 'whatsapp_qr', '5076', []], {})
        self.assertFalse(self.worker.called)


@tagged('post_install', '-at_install')
class TestSugerirVersiones(JuanCase):

    VERSIONES = [{'tono': 'suave', 'texto': 'Hola María, ¿viste la cama que te mostré?'},
                 {'tono': 'medio', 'texto': 'Hola María, soy Hillary de D\'CASA. ¿Seguimos con tu cama queen?'},
                 {'tono': 'directo', 'texto': 'María, la queen que te gustó sigue disponible. ¿La apartamos?'}]

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()
        self.Cliente = self.env['dcasa.juan.cliente']
        self.worker.return_value = respuesta_http({
            'ok': True, 'versiones': self.VERSIONES, 'texto': self.VERSIONES[1]['texto'],
            'avisos': ['Quité un precio sin respaldo.'], 'modelo': 'claude-sonnet-5-5'})
        self.mensajes = [{'autor': 'cliente', 'texto': 'Apártame la cama, vuelvo en 4 días', 'ts': None}]

    def pedir(self, **kw):
        return self.Cliente.sugerir_versiones(7, 'whatsapp_qr', '50761112222', self.mensajes, **kw)

    def pedidos(self):
        return [c for c in self.worker.call_args_list if c.args[1] == f'{URL_WORKER}/odoo/sugerir']

    def test_devuelve_las_tres_versiones(self):
        r = self.pedir(nombre='María', interes='cama queen', etiquetas=['caliente'])
        self.assertEqual({k: r[k] for k in ('ok', 'versiones', 'avisos', 'modelo', 'causa')},
                         {'ok': True, 'versiones': self.VERSIONES, 'avisos': ['Quité un precio sin respaldo.'],
                          'modelo': 'claude-sonnet-5-5', 'causa': None})
        self.assertEqual([v['tono'] for v in r['versiones']], ['suave', 'medio', 'directo'])

    def test_pide_versiones_con_el_mismo_cuerpo_que_sugerir_y_no_envia_nada(self):
        self.pedir(nombre='María', interes='cama queen', etiquetas=['caliente'])
        (pedido,) = self.pedidos()
        self.assertEqual(pedido.args[0], 'POST')
        self.assertEqual(pedido.kwargs['json'], {
            'conversacion_id': 7, 'canal': 'whatsapp_qr', 'id_externo': '50761112222', 'mensajes': self.mensajes,
            'nombre': 'María', 'interes': 'cama queen', 'etiquetas': ['caliente'], 'versiones': True})
        self.assertEqual(pedido.kwargs['headers']['Authorization'], f'Bearer {TOKEN_WORKER}')
        self.assertNotIn(TOKEN_WORKER, str(pedido.kwargs['json']))
        self.assertFalse([c for c in self.worker.call_args_list if c.args[1].endswith('/odoo/enviar')])

    def test_con_zona_las_versiones_siguen_el_modo_zona(self):
        zona = {'activo': True, 'firma': 'Hillary', 'descuento_max_pct': None, 'puede_confirmar_pagos': False,
                'seguimiento_n': 1, 'seguimientos_max': 2, 'urgencia_solo_con_stock': True}
        self.pedir(zona=zona)
        self.pedir(zona='no es un diccionario')
        con, sin = (p.kwargs['json'] for p in self.pedidos())
        self.assertEqual(con['zona'], zona)
        self.assertNotIn('zona', sin)

    def test_primer_mensaje_solo_viaja_cuando_es_el_primero(self):
        """El envío masivo de la Zona pide el primer mensaje más cálido y concreto (2026-12-14); lo demás, igual."""
        self.pedir(primer_mensaje=True)
        self.pedir()
        self.pedir(primer_mensaje='si')
        primero, normal, raro = (p.kwargs['json'] for p in self.pedidos())
        self.assertIs(primero['primer_mensaje'], True)
        self.assertNotIn('primer_mensaje', normal)
        self.assertNotIn('primer_mensaje', raro)

    def test_odoo_espera_al_worker_lo_mismo_que_en_sugerir(self):
        self.pedir()
        (pedido,) = self.pedidos()
        self.assertGreaterEqual(pedido.kwargs['timeout'][1], 50, 'no puede rendirse antes que el Worker (42 s)')

    def test_una_version_sin_tono_o_sin_texto_se_descarta(self):
        self.worker.return_value = respuesta_http({'ok': True, 'modelo': 'm', 'versiones': [
            {'tono': 'suave', 'texto': '  Hola  '}, {'tono': 'medio', 'texto': ''}, {'texto': 'sin tono'},
            {'tono': 'directo'}, 'texto suelto', {'tono': 7, 'texto': 'x'}]})
        r = self.pedir()
        self.assertEqual((r['ok'], r['versiones']), (True, [{'tono': 'suave', 'texto': 'Hola'}]))

    def test_sin_ninguna_version_valida_es_un_error(self):
        self.worker.return_value = respuesta_http({'ok': True, 'versiones': [{'tono': 'suave', 'texto': ' '}]})
        r = self.pedir()
        self.assertEqual((r['ok'], r['causa'], r['versiones']), (False, 'vacio', []))
        self.assertIn('ninguna versión', r['error'])

    def test_un_worker_viejo_que_contesta_un_solo_texto_no_se_hace_pasar_por_tres(self):
        self.worker.return_value = respuesta_http({'ok': True, 'texto': 'Hola', 'avisos': [], 'modelo': 'm'})
        r = self.pedir()
        self.assertEqual((r['ok'], r['causa'], r['versiones']), (False, 'error', []))
        self.assertIn('versiones', r['error'])

    def test_sin_el_worker_configurado(self):
        with patch.dict(os.environ, {'JUAN_URL': '', 'JUAN_WORKER_TOKEN': ''}):
            r = self.pedir()
        self.assertEqual((r['ok'], r['causa'], r['sin_configurar'], r['versiones']),
                         (False, 'sin_configurar', True, []))
        self.assertIn('Falta conectar el bot', r['error'])
        self.assertFalse(self.pedidos())

    def test_cada_causa_del_worker_se_conserva(self):
        casos = {'tardo': 504, 'no_disponible': 502, 'vacio': 502, 'revision': 502, 'sin_clave': 503}
        for causa, estado in casos.items():
            with self.subTest(causa=causa):
                self.worker.return_value = respuesta_http(
                    {'ok': False, 'causa': causa, 'error': 'La IA falló.', 'respaldo_sin_clave': 'ANTHROPIC_API_KEY'},
                    estado)
                r = self.pedir()
                self.assertEqual((r['ok'], r['causa'], r['estado_http'], r['error'], r['respaldo_sin_clave']),
                                 (False, causa, estado, 'La IA falló.', 'ANTHROPIC_API_KEY'))
                self.assertEqual((r['versiones'], r['avisos']), ([], []))

    def test_una_causa_que_no_conocemos_es_un_error_sin_mas(self):
        self.worker.return_value = respuesta_http({'ok': False, 'causa': 'rara', 'error': 'x'}, 500)
        self.assertEqual(self.pedir()['causa'], 'error')
        self.worker.return_value = respuesta_http({}, 502)
        r = self.pedir()
        self.assertEqual((r['ok'], r['causa']), (False, 'error'))

    def test_si_tarda_demasiado_lo_dice_y_no_reintenta_solo(self):
        self.worker.side_effect = requests.ReadTimeout('tardó')
        r = self.pedir()
        self.assertEqual((r['ok'], r['causa']), (False, 'tardo'))
        self.assertEqual(len(self.pedidos()), 1)

    def test_si_la_red_se_corta_una_vez_reintenta_y_llegan_las_versiones(self):
        self.worker.side_effect = [
            requests.ConnectionError('se cortó'),
            respuesta_http({'ok': True, 'versiones': self.VERSIONES, 'avisos': [], 'modelo': 'm'})]
        with patch(f'{MODULO}.PAUSA_ANTES_DE_REINTENTAR', 0):
            r = self.pedir()
        self.assertEqual((r['ok'], len(r['versiones'])), (True, 3))
        self.assertEqual(len(self.pedidos()), 2)

    def test_si_la_red_sigue_cortada_es_sin_conexion(self):
        self.worker.side_effect = requests.ConnectionError('sin red')
        with patch(f'{MODULO}.PAUSA_ANTES_DE_REINTENTAR', 0):
            r = self.pedir()
        self.assertEqual((r['ok'], r['causa'], r['versiones']), (False, 'sin_conexion', []))
        self.assertEqual(len(self.pedidos()), 2)


class TestTextoAjenoNoRompeLosEnlacesDelSitio(JuanCase):
    """Lo que lee un agente tapa los números largos, pero NO los de un enlace del sitio (pedido de la dueña,
    2026-12-10: «cama-full-beige-[número]» llegaba como enlace roto)."""

    def test_el_enlace_del_sitio_queda_entero_y_el_celular_se_tapa(self):
        from ..models.brian_conversaciones import texto_ajeno
        enlace = 'https://dcasapty.com/shop/cama-full-beige-6220-989'
        dicho = texto_ajeno(f'Mira {enlace} o llámame al 6026-1919-123 gracias')
        self.assertIn(enlace, dicho)
        self.assertIn('[número]', dicho)
        self.assertNotIn('6026-1919', dicho)

    def test_otros_enlaces_con_numeros_largos_siguen_tapados(self):
        from ..models.brian_conversaciones import texto_ajeno
        dicho = texto_ajeno('https://wa.me/50761234567 y https://dcasapty.com/shop/mesa-1234-567')
        self.assertNotIn('50761234567', dicho)
        self.assertIn('https://dcasapty.com/shop/mesa-1234-567', dicho)
