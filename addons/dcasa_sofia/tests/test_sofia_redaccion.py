"""La IA redacta los mensajes de las propuestas de Sofía; la plantilla es el respaldo (docs/SOFIA.md).

Una propuesta nace con el texto de su plantilla y un cron corto lo reemplaza por el que redacta Juan leyendo la
conversación de ese cliente. Si la IA no está, no contesta, no hay mensajes del cliente que leer o su texto no sirve, se
queda la plantilla (y dice por qué). Nada de esto envía nada.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.addons.dcasa_sofia.models import redaccion as RR
from odoo.addons.dcasa_sofia.models import reglas as R
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .test_sofia_qr import SofiaQrCase

AHORA = '2026-12-07 15:00:00'   # 10:00 a. m. en Panamá
TEXTO_IA = 'Hola Marta, ¿pudiste ver la cama king que te gustó? Si quieres te la aparto sin compromiso.'
VERSIONES = [
    {'tono': 'directo', 'texto': 'Marta, ¿cerramos la cama hoy?'},
    {'tono': 'suave', 'texto': 'Hola Marta, sin apuro: ¿la viste?'},
    {'tono': 'medio', 'texto': TEXTO_IA},
]
CUERPO = {'ok': True, 'texto': TEXTO_IA, 'versiones': VERSIONES, 'avisos': [], 'modelo': 'claude-sonnet-5-5'}


def guardia_que_deja_pasar(texto, canal='whatsapp_cloud', precios_ok=None, *, autor=None, zona=None, **kw):
    return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}


class RedaccionCase(SofiaQrCase):

    def setUp(self):
        super().setUp()
        self.worker_que_redacta()
        parche = patch.object(type(self.env['dcasa.juan.cliente']), 'revisar_texto',
                              side_effect=guardia_que_deja_pasar)
        self.guardia = parche.start()
        self.addCleanup(parche.stop)

    def worker_que_redacta(self, cuerpo=None, estado=200):
        """El Worker falso contesta ``/odoo/sugerir`` con ``cuerpo`` (por omisión las tres versiones)."""
        cuerpo = CUERPO if cuerpo is None else cuerpo

        def respuesta(metodo, url, *args, **kwargs):
            if url.endswith('/odoo/sugerir'):
                return respuesta_http(cuerpo, estado)
            return respuesta_http({'ok': True, 'id_mensaje': 'wamid.worker.1'})
        self.worker.side_effect = respuesta

    def pedidos_a_la_ia(self):
        return [c.kwargs['json'] for c in self.worker.call_args_list if c.args[1].endswith('/odoo/sugerir')]

    def del_cliente(self, conv, texto='Hola, me interesa la cama king', horas=29):
        ts = (fields.Datetime.now() - timedelta(hours=horas)).replace(microsecond=0)
        return self.Conversacion._registrar_mensaje(self.datos(
            texto, canal=conv.canal, id_externo=conv.id_externo, autor='cliente', ts=ts))

    def propuesta_de(self, partner, conv, lead, tipo='escribir', plantilla='seguimiento_interes', usuario=None,
                     con_mensaje=True, **extra):
        if con_mensaje:
            self.del_cliente(conv)
        valores = {'nombre': 'Marta', 'interes': 'cama king'}
        return self.Propuesta.sudo().create({
            'clave': f'prueba:{tipo}:{conv.id}', 'tipo': tipo, 'usuario_id': (usuario or self.vendedora).id,
            'lead_id': lead.id, 'conversacion_id': conv.id, 'partner_id': partner.id, 'titulo': 'Escribirle',
            'plantilla': plantilla, 'prioridad': 2, 'datos': {'valores': valores}, **extra})

    def cron(self):
        return self.Propuesta.sudo()._cron_redactar_con_ia()


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaIaRedactaLasPropuestas(RedaccionCase):

    def test_nace_con_la_plantilla_y_la_ia_la_reemplaza_con_su_etiqueta(self):
        partner, conv, lead = self.cliente('Marta Pérez', '61007001', horas=5)
        propuesta = self.propuesta_de(partner, conv, lead)
        antes = self.fila(propuesta)
        self.assertEqual((antes['texto_de'], antes['texto_de_nombre']), ('plantilla', 'Plantilla'))
        self.assertIn('Marta', antes['mensaje'])
        self.assertEqual(self.pedidos_a_la_ia(), [], 'al nacer no se le pide nada a la IA')
        res = self.cron()
        self.assertEqual((res['ia'], res['respaldo'], res['paro']), (1, 0, ''))
        fila = self.fila(propuesta)
        self.assertEqual((fila['texto_de'], fila['texto_de_nombre']), ('ia', 'Escrito por IA'))
        self.assertEqual(fila['mensaje'], f'{TEXTO_IA}\n\n— Vendedora', 'la firma la pone el código con quien lo envía')
        self.assertEqual((propuesta.texto_de, propuesta.texto_ia, propuesta.ia_para), ('ia', TEXTO_IA,
                                                                                         'seguimiento_interes'))
        self.assertEqual(self.envios(), [], 'redactar no envía nada')

    def test_la_ia_lee_el_chat_de_ese_cliente_como_dato_y_sin_la_llave_de_la_zona(self):
        partner, conv, lead = self.cliente('Marta Pérez', '61007002', horas=5)
        self.propuesta_de(partner, conv, lead)
        self.cron()
        pedido, = self.pedidos_a_la_ia()
        self.assertTrue(pedido['versiones'])
        self.assertNotIn('zona', pedido, 'es el mensaje de una vendedora, no el de la Zona')
        self.assertEqual([(m['autor'], m['texto']) for m in pedido['mensajes']],
                         [('cliente', 'Hola, me interesa la cama king')])
        self.assertEqual(pedido['nombre'], 'Marta')
        self.assertIn('cama king', pedido['interes'])
        self.assertIn('Vendedora', pedido['interes'], 'le dice quién firma')
        self.assertEqual((pedido['conversacion_id'], pedido['canal']), (conv.id, conv.canal))

    def test_no_se_vuelve_a_redactar_lo_ya_redactado_salvo_redactar_de_nuevo(self):
        partner, conv, lead = self.cliente('Marta Pérez', '61007003', horas=5)
        propuesta = self.propuesta_de(partner, conv, lead)
        self.cron()
        self.assertEqual(self.cron(), {'ia': 0, 'respaldo': 0, 'omitidos': 0, 'paro': ''})
        self.assertEqual(len(self.pedidos_a_la_ia()), 1)
        nuevo = dict(CUERPO, versiones=[{'tono': 'medio', 'texto': 'Hola Marta, ¿seguimos con la cama king?'}])
        self.worker_que_redacta(nuevo)
        res = self.Sofia.with_user(self.vendedora).redactar_propuesta(propuesta.id)
        self.assertTrue(res['ok'])
        self.assertEqual((res['texto_de'], res['texto_de_nombre']), ('ia', 'Escrito por IA'))
        self.assertTrue(res['mensaje'].startswith('Hola Marta, ¿seguimos con la cama king?'))
        self.assertEqual(len(self.pedidos_a_la_ia()), 2)
        self.assertEqual(propuesta.ia_intentos, 2)

    def test_si_la_plantilla_de_la_propuesta_cambia_el_texto_de_la_ia_ya_no_vale(self):
        partner, conv, lead = self.cliente('Marta Pérez', '61007004', horas=5)
        propuesta = self.propuesta_de(partner, conv, lead)
        self.cron()
        propuesta.sudo().write({'plantilla': 'seguimiento_cuando'})   # Sofía la puso al día con otro mensaje
        self.assertEqual((propuesta.ia_para, propuesta.texto_de, propuesta.texto_ia), (False, 'plantilla', False))
        self.assertNotIn(TEXTO_IA, self.fila(propuesta)['mensaje'])
        self.cron()
        self.assertEqual((propuesta.texto_de, propuesta.ia_para), ('ia', 'seguimiento_cuando'))

    def test_la_posdata_de_datos_y_la_frase_de_baja_las_pone_el_codigo_no_la_ia(self):
        partner, conv, lead = self.cliente('Marta Pérez', '61007005', horas=5)
        con_datos = self.propuesta_de(partner, conv, lead, pide_datos=True)
        self.cron()
        posdata = R.rellenar(self.env['dcasa.sofia.plantilla']._textos()['posdata_datos'],
                             {'nombre': 'Marta', 'vendedora': 'Vendedora'})
        self.assertTrue(posdata)
        self.assertEqual(self.fila(con_datos)['mensaje'], f'{TEXTO_IA}\n\n— Vendedora\n\n{posdata}')
        partner2, conv2, lead2 = self.cliente('Rita Pérez', '61007006')
        seguir = self.propuesta_de(partner2, conv2, lead2, tipo='seguir_qr', plantilla='seguir_qr_interes')
        self.cron()
        texto = self.fila(seguir)['mensaje']
        self.assertTrue(texto.endswith(Q.FRASE_DE_BAJA), 'lo que de verdad sale lleva la frase de baja')
        self.assertIn(TEXTO_IA, texto)
        self.assertEqual(texto.count(Q.FRASE_DE_BAJA), 1)

    def test_pedir_datos_se_queda_con_su_plantilla_porque_pide_campos_exactos(self):
        partner, conv, lead = self.cliente('Marta Pérez', '61007007', horas=5)
        propuesta = self.propuesta_de(partner, conv, lead, tipo='pedir_datos', plantilla='pedir_datos')
        self.assertEqual(self.cron(), {'ia': 0, 'respaldo': 0, 'omitidos': 0, 'paro': ''})
        self.assertEqual((propuesta.texto_de, self.pedidos_a_la_ia()), ('plantilla', []))

    def test_si_ya_firma_con_su_nombre_no_se_repite(self):
        self.assertEqual(RR.firmar('Hola, soy Vendedora de D\'CASA.', 'Vendedora'), 'Hola, soy Vendedora de D\'CASA.')
        self.assertEqual(RR.firmar('Hola.', 'Luisa'), 'Hola.\n\n— Luisa')
        self.assertEqual(RR.firmar('Hola.', ''), 'Hola.')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSiLaIaNoSirveQuedaLaPlantilla(RedaccionCase):

    def una(self, **kw):
        partner, conv, lead = self.cliente('Marta Pérez', '61007101', horas=5)
        return self.propuesta_de(partner, conv, lead, **kw)

    def quedo_la_plantilla(self, propuesta, nota):
        self.assertEqual(propuesta.texto_de, 'plantilla')
        self.assertFalse(propuesta.texto_ia)
        self.assertIn(nota, propuesta.ia_nota or '')
        self.assertNotIn(TEXTO_IA, self.fila(propuesta)['mensaje'])
        self.assertIn('Marta', self.fila(propuesta)['mensaje'])

    def test_sin_worker_no_se_gasta_nada_y_queda_la_plantilla(self):
        propuesta = self.una()
        with patch.dict('os.environ', {'JUAN_URL': ''}):
            res = self.cron()
        self.assertEqual((res['paro'], res['ia']), ('sin_configurar', 0))
        self.assertEqual(self.pedidos_a_la_ia(), [])
        self.assertEqual(propuesta.texto_de, 'plantilla')

    def test_con_juan_apagado_no_se_le_pide_nada_a_la_ia(self):
        propuesta = self.una()
        self.ajustes.bot_activo_global = False
        self.assertEqual(self.cron()['paro'], 'apagada')
        self.assertEqual((self.pedidos_a_la_ia(), propuesta.texto_de), ([], 'plantilla'))

    def test_un_cliente_sin_mensajes_que_leer_se_queda_con_la_plantilla_sin_gastar_ia(self):
        propuesta = self.una(con_mensaje=False)
        res = self.cron()
        self.assertEqual((res['ia'], res['respaldo']), (0, 1))
        self.assertEqual(self.pedidos_a_la_ia(), [], '``/odoo/sugerir`` exige un mensaje del cliente: no se pregunta')
        self.quedo_la_plantilla(propuesta, 'no tiene mensajes recientes')
        self.assertEqual(propuesta.ia_para, 'seguimiento_interes', 'no se insiste: no va a mejorar solo')

    def test_el_worker_caido_se_reintenta_y_luego_se_queda_la_plantilla(self):
        propuesta = self.una()
        self.worker_que_redacta({'ok': False, 'causa': 'no_disponible', 'error': 'caído'}, 502)
        for _vuelta in range(RR.INTENTOS_DEL_CRON):
            self.cron()
        self.quedo_la_plantilla(propuesta, 'no estaba disponible')
        self.assertEqual((propuesta.ia_intentos, propuesta.ia_para), (RR.INTENTOS_DEL_CRON, 'seguimiento_interes'))
        self.assertEqual(len(self.pedidos_a_la_ia()), RR.INTENTOS_DEL_CRON)
        self.cron()
        self.assertEqual(len(self.pedidos_a_la_ia()), RR.INTENTOS_DEL_CRON, 'ya no se gasta más en ese mensaje')

    def test_dos_fallos_seguidos_del_worker_detienen_la_vuelta(self):
        propuestas = []
        for n in range(4):
            partner, conv, lead = self.cliente(f'Cliente {n}', f'6100720{n}', horas=5)
            propuestas.append(self.propuesta_de(partner, conv, lead))
        self.worker_que_redacta({'ok': False, 'causa': 'tardo', 'error': 'lento'}, 504)
        res = self.cron()
        self.assertEqual((res['paro'], res['respaldo']), ('tardo', 2))
        self.assertEqual(len(self.pedidos_a_la_ia()), 2, 'no se sigue gastando con la IA caída')

    def test_un_texto_con_confirmar_sin_completar_nunca_entra(self):
        propuesta = self.una()
        malo = dict(CUERPO, versiones=[{'tono': 'medio', 'texto': 'Hola Marta, la entrega es [CONFIRMAR: entrega].'}])
        self.worker_que_redacta(malo)
        self.cron()
        self.quedo_la_plantilla(propuesta, 'algo por confirmar')

    def test_un_texto_con_llaves_sin_llenar_nunca_entra(self):
        propuesta = self.una()
        malo = dict(CUERPO, versiones=[{'tono': 'medio', 'texto': 'Hola {nombre}, ¿seguimos con la cama?'}])
        self.worker_que_redacta(malo)
        self.cron()
        self.quedo_la_plantilla(propuesta, 'llave sin llenar')

    def test_un_texto_demasiado_largo_no_entra(self):
        propuesta = self.una()
        malo = dict(CUERPO, versiones=[{'tono': 'medio', 'texto': 'Hola Marta. ' * 120}])
        self.worker_que_redacta(malo)
        self.cron()
        self.quedo_la_plantilla(propuesta, 'demasiado largo')

    def test_si_la_guardia_de_salida_no_lo_deja_pasar_queda_la_plantilla(self):
        propuesta = self.una()
        for respuesta in ({'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'},
                          {'ok': True, 'texto': 'Hola Marta.', 'quitado': ['una cifra'], 'avisos': [], 'causa': None}):
            with self.subTest(respuesta=respuesta['causa']):
                propuesta.sudo().write({'ia_para': False, 'ia_intentos': 0, 'ia_nota': False})
                self.guardia.side_effect = lambda *a, respuesta=respuesta, **k: respuesta
                self.cron()
                self.quedo_la_plantilla(propuesta, 'guardia de salida')

    def test_si_la_ia_contesta_sin_versiones_queda_la_plantilla(self):
        propuesta = self.una()
        self.worker_que_redacta({'ok': True, 'versiones': []})
        for _vuelta in range(RR.INTENTOS_DEL_CRON):
            self.cron()
        self.quedo_la_plantilla(propuesta, 'La IA no escribió nada')

    def test_un_cliente_que_falla_no_frena_a_los_demas(self):
        primera = self.una()
        partner, conv, lead = self.cliente('Rita Pérez', '61007111', horas=5)
        segunda = self.propuesta_de(partner, conv, lead)
        original = type(primera)._ia_pedir_texto

        def pedir(propuesta):
            if propuesta == primera:
                raise ValueError('un error que nadie esperaba')
            return original(propuesta)
        with patch.object(type(primera), '_ia_pedir_texto', pedir), self.assertLogs(
                'odoo.addons.dcasa_sofia.models.redaccion', level='ERROR'):
            res = self.cron()
        self.assertEqual((res['ia'], res['omitidos']), (1, 1))
        self.assertEqual((primera.texto_de, segunda.texto_de), ('plantilla', 'ia'))

    def test_si_la_resolvieron_mientras_la_ia_escribia_no_se_toca(self):
        propuesta = self.una()
        original = type(propuesta)._ia_pedir_texto

        def pedir(registro):
            resultado = original(registro)
            registro.sudo()._resolver('descartada', 'La descartó alguien.')
            return resultado
        with patch.object(type(propuesta), '_ia_pedir_texto', pedir):
            res = self.cron()
        self.assertEqual((res['ia'], res['omitidos'], propuesta.texto_de), (0, 1, 'plantilla'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRedactarDeNuevoYLoQueSeVe(RedaccionCase):

    def una(self, usuario=None, **kw):
        partner, conv, lead = self.cliente('Marta Pérez', '61007201', horas=5)
        return self.propuesta_de(partner, conv, lead, usuario=usuario, **kw)

    def redactar(self, propuesta, usuario=None):
        return self.Sofia.with_user(usuario or self.vendedora).redactar_propuesta(propuesta.id)

    def test_quien_puede_redactar_de_nuevo(self):
        propuesta = self.una()
        self.assertTrue(self.redactar(propuesta)['ok'])
        self.assertTrue(self.redactar(propuesta, self.gerente)['ok'], 'Gerencia ve todas')
        for usuario in (self.interno, self.portal):
            with self.subTest(usuario=usuario.name), self.assertRaises(AccessError):
                self.redactar(propuesta, usuario)

    def test_la_vendedora_no_redacta_la_propuesta_de_otra(self):
        otra = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Otra Vendedora', 'login': 'otra_vendedora_ia', 'email': 'otra@example.com',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id,
                                  self.env.ref('sales_team.group_sale_salesman').id])]})
        propuesta = self.una()
        with self.assertRaises(AccessError):
            self.redactar(propuesta, otra)
        self.assertEqual(self.pedidos_a_la_ia(), [])

    def test_lo_que_no_lleva_mensaje_o_es_de_la_zona_da_un_error_claro(self):
        partner, conv, lead = self.cliente('Rita Pérez', '61007202', horas=5)
        sin_mensaje = self.propuesta_de(partner, conv, lead, tipo='llamar', plantilla=False)
        with self.assertRaisesRegex(UserError, 'no lleva un mensaje'):
            self.redactar(sin_mensaje)
        partner2, conv2, lead2 = self.cliente('Ana Pérez', '61007203', horas=5)
        de_la_zona = self.propuesta_de(partner2, conv2, lead2, cola='ataque')
        with self.assertRaisesRegex(UserError, 'Zona de Ataque'):
            self.redactar(de_la_zona, self.gerente)
        self.assertEqual(self.pedidos_a_la_ia(), [])

    def test_si_la_ia_no_puede_el_mensaje_no_cambia_y_dice_por_que(self):
        propuesta = self.una()
        self.cron()
        antes = self.fila(propuesta)['mensaje']
        self.worker_que_redacta({'ok': False, 'causa': 'tardo', 'error': 'lento'}, 504)
        res = self.redactar(propuesta)
        self.assertFalse(res['ok'])
        self.assertEqual(res['causa'], 'tardo')
        self.assertIn('La IA tardó demasiado', res['aviso'])
        self.assertEqual((res['mensaje'], res['texto_de']), (antes, 'ia'))

    def test_sin_chat_que_leer_o_con_juan_apagado_no_se_pide_nada(self):
        partner, conv, lead = self.cliente('Rita Pérez', '61007204', horas=5)
        propuesta = self.propuesta_de(partner, conv, lead, con_mensaje=False)
        res = self.redactar(propuesta)
        self.assertEqual((res['ok'], res['causa']), (False, 'sin_cliente'))
        self.assertEqual(self.pedidos_a_la_ia(), [])
        self.ajustes.bot_activo_global = False
        res = self.redactar(propuesta)
        self.assertEqual((res['ok'], res['causa']), (False, 'apagada'))

    def test_hay_un_tope_de_veces_que_se_le_puede_pedir(self):
        propuesta = self.una()
        propuesta.sudo().ia_intentos = RR.MAX_INTENTOS_POR_MENSAJE
        with self.assertRaisesRegex(UserError, 'muchas veces'):
            self.redactar(propuesta)

    def test_ya_resuelta_ya_no_se_redacta(self):
        propuesta = self.una()
        propuesta.sudo()._resolver('descartada', 'La descartó alguien.')
        with self.assertRaises(UserError):
            self.redactar(propuesta)

    def test_el_panel_no_le_habla_al_worker_ni_se_hace_pesado_con_el_texto_de_la_ia(self):
        propuestas = []
        for n in range(6):
            partner, conv, lead = self.cliente(f'Cliente {n}', f'6100730{n}', horas=5)
            propuestas.append(self.propuesta_de(partner, conv, lead))
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        self.Sofia.with_user(self.vendedora).panel()
        consultas_con_plantilla = self.env.cr.sql_log_count - antes
        self.cron()
        self.assertEqual(sum(1 for p in propuestas if p.texto_de == 'ia'), 6)
        self.env.invalidate_all()
        llamadas = self.worker.call_count
        antes = self.env.cr.sql_log_count
        filas = self.Sofia.with_user(self.vendedora).panel()['propuestas']
        consultas_con_ia = self.env.cr.sql_log_count - antes
        self.assertEqual(self.worker.call_count, llamadas, 'la pantalla nunca le habla al Worker')
        self.assertEqual({f['texto_de'] for f in filas}, {'ia'})
        self.assertLessEqual(consultas_con_ia, consultas_con_plantilla + 2 * len(propuestas),
                             'el texto de la IA no suma consultas por propuesta')
