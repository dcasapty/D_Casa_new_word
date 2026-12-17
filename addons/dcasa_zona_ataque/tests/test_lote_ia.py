"""El envío masivo lo redacta LA IA, no una plantilla (pedido de la dueña, 2026-12-07).

Cada renglón nace con el texto de la plantilla (rápido y garantizado) y un cron corto lo reemplaza por el que redacta
Juan en modo Zona leyendo la conversación de ese cliente. La plantilla es el respaldo: sin IA, sin mensajes que leer,
con un texto que no sirve o que la guardia rechaza, queda la plantilla y el renglón dice por qué. La persona ve quién
escribió cada mensaje, puede pedir que la IA lo redacte de nuevo o editarlo, y lo que sale es lo que tenga cada
renglón al aprobar. Nada de esto envía nada antes.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_sofia.models import redaccion as RR
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .common_envios import NOMBRES, VERSIONES
from .test_lote import LoteCase

TEXTO_IA = VERSIONES[2]['texto']   # la versión «medio»


class LoteIaCase(LoteCase):

    def clientes_con_mensajes(self, cuantos, con_mensajes=True):
        """Como ``clientes_nuevos``, pero con lo que el cliente escribió (hace 29 horas) ANTES de pasar a la Zona."""
        salida = []
        for n in range(1, cuantos + 1):
            partner, conv, lead = self.cliente(f'{NOMBRES[(n - 1) % len(NOMBRES)]} Prueba', f'6110{n:04d}', horas=30)
            if con_mensajes:
                self.del_cliente(conv, 'Hola, ¿cuánto cuesta la cama king?', minutos=-60 * 29)
            salida.append((partner, conv, lead, self.pasar(partner, conv, lead, persona=self.persona)))
        return salida

    def armar(self, cuantos, limite=10, con_mensajes=True, con_worker=True):
        self.za.rafaga_por_hora = limite
        self.clientes_con_mensajes(cuantos, con_mensajes)
        if con_worker:
            self.worker_que_sugiere()
        self.arma_sofia()
        return self.lote_de()

    def cron(self):
        return self.Linea.sudo()._cron_redactar_con_ia()

    def textos_de(self, lote):
        return [lin.texto_de for lin in self.lineas(lote)]


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaIaRedactaElLote(LoteIaCase):

    def test_al_armar_la_lista_nace_con_la_plantilla_y_no_se_le_pide_nada_a_la_ia(self):
        lote = self.armar(2)
        for linea in self.lineas(lote):
            self.assertEqual((linea.texto_de, linea.ia_pendiente), ('plantilla', True))
            self.assertFalse(linea.ia_nota)
            self.assertIn("soy Hillary de D'CASA", linea.texto)
        self.assertEqual((self.sugerencias_pedidas(), self.envios()), ([], []))

    def test_el_cron_reemplaza_la_plantilla_por_el_texto_de_la_ia_y_nada_sale(self):
        lote = self.armar(2)
        res = self.cron()
        self.assertEqual((res['ia'], res['respaldo'], res['paro']), (2, 0, ''))
        for linea in self.lineas(lote):
            self.assertEqual((linea.texto_de, linea.texto, linea.ia_pendiente, linea.ia_nota),
                             ('ia', TEXTO_IA, False, False))
            self.assertEqual(linea.ia_modelo, 'claude-sonnet-5-5')
            self.assertEqual(linea._como_dict()['texto'], TEXTO_IA, 'se ve lo que sale, sin frase de baja')
        self.assertEqual(self.estados(lote), ['borrador', 'borrador'], 'redactar no aprueba ni envía nada')
        self.assertEqual((self.envios(), self.mensajes_de_la_zona().ids), ([], []))

    def test_le_pide_a_juan_en_modo_zona_con_los_mensajes_del_cliente_como_dato_y_su_cotizacion(self):
        self.za.rafaga_por_hora = 10
        partner, conv, lead = self.cliente('Marta Cotiza', '61008001', horas=30)
        orden = self.cotizacion(partner, lead)
        self.del_cliente(conv, 'Hola, ¿cuánto cuesta la cama king?', minutos=-60 * 29)
        self.pasar(partner, conv, lead, persona=self.persona)
        self.assertEqual(self.Caso.sudo().search([('partner_id', '=', partner.id)]).etapa, 'nuevo')
        self.worker_que_sugiere()
        self.arma_sofia()
        self.cron()
        pedido, = self.sugerencias_pedidas()
        self.assertTrue(pedido['versiones'])
        self.assertEqual(pedido['zona']['activo'], True)
        self.assertEqual(pedido['zona']['firma'], 'Hillary', 'firma con el nombre de la vendedora original')
        self.assertEqual([(m['autor'], m['texto']) for m in pedido['mensajes']],
                         [('cliente', 'Hola, ¿cuánto cuesta la cama king?')])
        self.assertEqual(pedido['nombre'], 'Marta')
        self.assertIn(orden.name, pedido['interes'], 'le dice de qué cotización se trata')
        self.assertNotIn('$', pedido['interes'], 'nunca precios')
        self.assertEqual(pedido['canal'], Q.CANAL_QR)
        # Es su primer mensaje por el QR: el Worker lo pide cálido y concreto (su nombre, lo que preguntó, una sola
        # pregunta; pedido del equipo, 2026-12-14).
        self.assertIs(pedido['primer_mensaje'], True)

    def test_el_gasto_de_ia_se_cuenta_una_llamada_por_cliente_y_no_se_repite(self):
        lote = self.armar(3)
        self.cron()
        self.assertEqual(len(self.sugerencias_pedidas()), 3)
        self.cron()
        self.cron()
        self.assertEqual(len(self.sugerencias_pedidas()), 3, 'lo ya redactado no se vuelve a pedir')
        self.assertEqual(sum(lin.ia_intentos for lin in lote.linea_ids), 3)

    def test_una_vuelta_son_pocos_y_el_resto_sigue_en_la_siguiente(self):
        lote = self.armar(5)
        with patch.object(RR, 'RENGLONES_POR_CORRIDA', 2):
            self.assertEqual(self.cron()['ia'], 2)
            self.assertEqual(self.cron()['ia'], 2)
            self.assertEqual(self.cron()['ia'], 1)
        self.assertEqual(set(self.textos_de(lote)), {'ia'})

    def test_sin_el_boton_rojo_ni_juan_encendido_no_se_gasta_ia(self):
        lote = self.armar(1)
        self.za._pausar(self.persona)
        self.assertEqual(self.cron()['paro'], 'pausada')
        self.za._reanudar(self.gerente)
        self.ajustes.bot_activo_global = False
        self.assertEqual(self.cron()['paro'], 'apagada')
        self.assertEqual((self.sugerencias_pedidas(), self.textos_de(lote)), ([], ['plantilla']))

    def test_lo_que_ya_se_aprobo_o_la_persona_edito_el_cron_no_lo_toca(self):
        lote = self.armar(2)
        primera, segunda = self.lineas(lote)
        self.api().za_lote_editar(primera.id, 'Hola, este lo escribí yo.')
        segunda.sudo().write({'estado': 'pendiente', 'ia_pendiente': False})   # (aprobada: ya no es del borrador)
        self.cron()
        self.assertEqual(self.textos_de(lote), ['persona', 'plantilla'])
        self.assertEqual(primera.texto, 'Hola, este lo escribí yo.')
        self.assertEqual(self.sugerencias_pedidas(), [], 'ni el editado ni lo ya aprobado se le piden a la IA')
        self.assertEqual(segunda.texto_de, 'plantilla')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSiLaIaNoSirveQuedaLaPlantilla(LoteIaCase):

    def quedo(self, lote, nota, cuantos=1):
        for linea in self.lineas(lote)[:cuantos]:
            self.assertEqual((linea.texto_de, linea.estado), ('plantilla', 'borrador'))
            self.assertIn(nota, linea.ia_nota or '')
            self.assertNotEqual(linea.texto, TEXTO_IA)
            self.assertIn(nota, linea._como_dict()['ia_nota'])
            self.assertEqual(linea._como_dict()['texto_de_nombre'], 'Plantilla de respaldo')

    def test_sin_worker_al_armar_nadie_espera_a_la_ia_y_se_dice_por_que(self):
        self.sin_worker()
        lote = self.armar(1, con_worker=False)
        linea, = self.lineas(lote)
        self.assertFalse(linea.ia_pendiente, 'no tiene sentido esperar a una IA que no está')
        self.quedo(lote, 'todavía no está conectada')
        self.assertEqual(self.cron()['paro'], 'sin_configurar')
        self.assertEqual(lote._redaccion()['por_redactar'], 0)

    def test_un_cliente_sin_mensajes_que_leer_se_queda_con_la_plantilla_sin_gastar_ia(self):
        lote = self.armar(1, con_mensajes=False)
        res = self.cron()
        self.assertEqual((res['ia'], res['respaldo']), (0, 1))
        self.assertEqual(self.sugerencias_pedidas(), [], '``/odoo/sugerir`` exige un mensaje del cliente: no se llama')
        self.quedo(lote, 'no tiene mensajes recientes')
        self.assertFalse(self.lineas(lote).ia_pendiente)

    def test_el_worker_caido_se_reintenta_y_luego_se_queda_la_plantilla(self):
        lote = self.armar(1)
        self.worker_que_sugiere({'ok': False, 'causa': 'no_disponible', 'error': 'caído'}, 502)
        for _vuelta in range(RR.INTENTOS_DEL_CRON):
            self.cron()
        self.quedo(lote, 'no estaba disponible')
        linea, = self.lineas(lote)
        self.assertEqual((linea.ia_intentos, linea.ia_pendiente), (RR.INTENTOS_DEL_CRON, False))
        self.cron()
        self.assertEqual(len(self.sugerencias_pedidas()), RR.INTENTOS_DEL_CRON, 'ya no se gasta más en ese cliente')

    def test_la_ia_sin_clave_detiene_la_vuelta_y_no_cuenta_el_intento(self):
        lote = self.armar(3)
        self.worker_que_sugiere({'ok': False, 'causa': 'sin_clave', 'error': 'sin clave'}, 503)
        res = self.cron()
        self.assertEqual((res['paro'], len(self.sugerencias_pedidas())), ('sin_clave', 1), 'no se sigue gastando')
        self.assertEqual({lin.ia_intentos for lin in lote.linea_ids}, {0})
        self.assertTrue(all(lin.ia_pendiente for lin in lote.linea_ids), 'cuando haya clave se redactan')

    def test_dos_fallos_seguidos_del_worker_detienen_la_vuelta(self):
        lote = self.armar(4)
        self.worker_que_sugiere({'ok': False, 'causa': 'tardo', 'error': 'lento'}, 504)
        res = self.cron()
        self.assertEqual((res['paro'], res['respaldo'], len(self.sugerencias_pedidas())), ('tardo', 2, 2))
        self.assertEqual(sorted(lin.ia_intentos for lin in lote.linea_ids), [0, 0, 1, 1])

    def test_un_texto_que_no_sirve_no_entra_y_la_plantilla_queda(self):
        casos = {
            'algo por confirmar': 'Hola Marta, la entrega es [CONFIRMAR: entrega].',
            'llave sin llenar': 'Hola {nombre}, ¿seguimos con la cama?',
            'demasiado largo': 'Hola Marta. ' * 120,
        }
        for nota, texto in casos.items():
            with self.subTest(nota=nota):
                lote = self.armar(1) if nota == 'algo por confirmar' else self.lote_de()
                linea, = self.lineas(lote)
                linea.sudo().write({'ia_pendiente': True, 'ia_intentos': 0, 'ia_nota': False})
                self.worker_que_sugiere({'ok': True, 'texto': texto, 'versiones': [{'tono': 'medio', 'texto': texto}]})
                self.cron()
                self.quedo(lote, nota)

    def test_si_la_guardia_de_salida_no_lo_deja_pasar_queda_la_plantilla(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        for respuesta in ({'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'},
                          {'ok': True, 'texto': 'Hola Marta.', 'quitado': ['una cifra'], 'avisos': [], 'causa': None}):
            with self.subTest(respuesta=respuesta['causa']):
                linea.sudo().write({'ia_pendiente': True, 'ia_intentos': 0, 'ia_nota': False})
                self.guardia.side_effect = lambda *a, respuesta=respuesta, **k: respuesta
                self.cron()
                self.quedo(lote, 'guardia de salida')

    def test_un_cliente_que_falla_no_frena_a_los_demas_ni_a_la_corrida_de_sofia(self):
        lote = self.armar(3)
        primera = self.lineas(lote)[0]
        original = type(primera)._ia_pedir_texto

        def pedir(linea):
            if linea == primera:
                raise ValueError('un error que nadie esperaba')
            return original(linea)
        with patch.object(type(primera), '_ia_pedir_texto', pedir), self.assertLogs(
                'odoo.addons.dcasa_sofia.models.redaccion', level='ERROR'):
            res = self.cron()
        self.assertEqual((res['ia'], res['omitidos']), (2, 1))
        self.assertEqual(self.textos_de(lote), ['plantilla', 'ia', 'ia'])

    def test_si_la_persona_aprueba_o_quita_mientras_la_ia_escribe_no_se_pisa(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        original = type(linea)._ia_pedir_texto

        def pedir(registro):
            resultado = original(registro)
            registro.sudo().write({'estado': 'quitada'})   # la persona lo quitó mientras la IA escribía
            return resultado
        with patch.object(type(linea), '_ia_pedir_texto', pedir):
            res = self.cron()
        self.assertEqual((res['ia'], res['omitidos'], linea.texto_de, linea.estado), (0, 1, 'plantilla', 'quitada'))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaPersonaRedactaYEdita(LoteIaCase):

    def test_la_vista_previa_dice_quien_escribio_cada_mensaje_y_cuantos_faltan(self):
        lote = self.armar(3)
        self.api().za_lote_editar(self.lineas(lote)[2].id, 'Hola, este lo escribí yo.')
        self.lineas(lote)[0].sudo().write({'texto': TEXTO_IA, 'texto_de': 'ia', 'ia_pendiente': False})
        vista = self.api().za_lote_vista_previa(lote.id)
        self.assertEqual([(f['texto_de'], f['texto_de_nombre'], f['ia_pendiente'], f['editable'])
                          for f in vista['lineas']],
                         [('ia', 'Escrito por IA', False, True), ('plantilla', 'Plantilla de respaldo', True, True),
                          ('persona', 'Lo editaste tú', False, True)])
        self.assertEqual({k: vista['lote']['redaccion'][k] for k in ('por_ia', 'plantilla', 'persona', 'por_redactar')},
                         {'por_ia': 1, 'plantilla': 1, 'persona': 1, 'por_redactar': 1})
        self.assertIn('La IA todavía está escribiendo 1 mensajes', vista['lote']['redaccion']['aviso'])
        self.assertIn('texto de respaldo', vista['lote']['redaccion']['aviso'])
        self.cron()
        self.assertEqual(self.api().za_lote_actual()['lote']['redaccion']['aviso'], '')

    def test_redactar_de_nuevo_cambia_el_texto_y_pasa_por_las_reglas(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        self.cron()
        nuevo = 'Hola Marta, soy Hillary: ¿te muestro otra opción de cama?'
        self.worker_que_sugiere({'ok': True, 'versiones': [{'tono': 'medio', 'texto': nuevo}], 'modelo': 'm2'})
        res = self.api().za_lote_redactar(linea.id)
        self.assertTrue(res['ok'])
        self.assertEqual((res['linea']['texto_de'], linea.texto, linea.ia_modelo), ('ia', nuevo, 'm2'))
        self.assertEqual(len(self.sugerencias_pedidas()), 2, 'una llamada más a la IA, contada')
        evento = self.Evento.search([('caso_id', '=', linea.caso_id.id), ('tipo', '=', 'masivo')], order='id desc',
                                    limit=1)
        self.assertIn('redactara de nuevo', evento.detalle)
        self.assertEqual(self.envios(), [])

    def test_si_la_ia_no_puede_el_texto_no_cambia_y_dice_por_que(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        self.api().za_lote_editar(linea.id, 'Hola, este lo escribí yo.')
        self.worker_que_sugiere({'ok': False, 'causa': 'tardo', 'error': 'lento'}, 504)
        res = self.api().za_lote_redactar(linea.id)
        self.assertEqual((res['ok'], res['causa']), (False, 'tardo'))
        self.assertIn('La IA tardó demasiado', res['aviso'])
        self.assertEqual((linea.texto, linea.texto_de), ('Hola, este lo escribí yo.', 'persona'))
        self.worker_que_sugiere()
        self.assertTrue(self.api().za_lote_redactar(linea.id)['ok'], 'si ella lo pide, reemplaza hasta lo que editó')
        self.assertEqual(linea.texto_de, 'ia')

    def test_redactar_de_nuevo_sin_ia_conectada_o_sin_mensajes_no_inventa_nada(self):
        lote = self.armar(1, con_mensajes=False)
        linea, = self.lineas(lote)
        antes = linea.texto
        res = self.api().za_lote_redactar(linea.id)
        self.assertEqual((res['ok'], res['causa'], linea.texto), (False, 'sin_cliente', antes))
        self.assertEqual(self.sugerencias_pedidas(), [])
        self.ajustes.bot_activo_global = False
        self.assertEqual(self.api().za_lote_redactar(linea.id)['causa'], 'apagada')

    def test_hay_un_tope_de_veces_que_se_le_puede_pedir_a_la_ia_el_mismo_mensaje(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        linea.sudo().ia_intentos = RR.MAX_INTENTOS_POR_MENSAJE
        with self.assertRaisesRegex(UserError, 'muchas veces'):
            self.api().za_lote_redactar(linea.id)

    def test_editar_guarda_lo_que_escribio_la_persona_y_el_cron_no_lo_pisa(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        res = self.api().za_lote_editar(linea.id, '  Hola, soy Hillary.\n\n¿Seguimos con tu cama?  ')
        self.assertEqual((linea.texto, linea.texto_de, linea.ia_pendiente),
                         ('Hola, soy Hillary.\n\n¿Seguimos con tu cama?', 'persona', False))
        self.assertEqual((res['linea']['texto_de_nombre'], res['avisos']), ('Lo editaste tú', []))
        self.assertNotIn('BAJA', res['linea']['texto'], 'ya no se agrega la frase de baja')
        self.cron()
        self.assertEqual((linea.texto_de, self.sugerencias_pedidas()), ('persona', []))
        evento = self.Evento.search([('caso_id', '=', linea.caso_id.id), ('tipo', '=', 'masivo')], order='id desc',
                                    limit=1)
        self.assertIn('editó el mensaje', evento.detalle)

    def test_lo_editado_pasa_por_la_guardia_y_si_le_quita_algo_se_guarda_limpio_y_se_avisa(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        revisados = []

        def guardia(texto, canal='whatsapp_qr', precios_ok=None, **kw):
            revisados.append((texto, kw.get('autor'), (kw.get('zona') or {}).get('activo')))
            return {'ok': True, 'texto': 'Hola, soy Hillary.', 'quitado': ['un precio sin ITBMS'], 'avisos': [],
                    'causa': None}
        self.guardia.side_effect = guardia
        res = self.api().za_lote_editar(linea.id, 'Hola, soy Hillary. La cama sale en 899.')
        self.assertEqual(revisados, [('Hola, soy Hillary. La cama sale en 899.', 'persona', True)])
        self.assertEqual((linea.texto, linea.texto_de), ('Hola, soy Hillary.', 'persona'))
        self.assertIn('La guardia de salida quitó algo', res['avisos'][0])

    def test_lo_editado_que_la_guardia_no_deja_pasar_no_se_guarda(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        antes = linea.texto
        self.guardia.side_effect = lambda *a, **k: {'ok': False, 'texto': '', 'quitado': [], 'avisos': [],
                                                    'causa': 'no_se_pudo_revisar'}
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.api().za_lote_editar(linea.id, 'Hola, soy Hillary.')
        self.assertEqual((linea.texto, linea.texto_de), (antes, 'plantilla'))

    def test_lo_editado_no_puede_traer_confirmar_llaves_vacio_ni_ser_larguisimo(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        for texto, error in (('Hola [CONFIRMAR: entrega]', 'CONFIRMAR'), ('Hola {nombre}', 'llave'), ('   ', 'Escribe'),
                             (5, 'tiene que ser texto'), ('Hola. ' * 400, 'muy largo')):
            with self.subTest(texto=str(texto)[:20]), self.assertRaisesRegex(UserError, error):
                self.api().za_lote_editar(linea.id, texto)
        self.assertEqual(linea.texto_de, 'plantilla')

    def test_despues_de_aprobar_o_quitado_ya_no_se_redacta_ni_se_edita(self):
        lote = self.armar(2)
        primera, segunda = self.lineas(lote)
        self.api().za_lote_quitar(segunda.id)
        for metodo, args in (('za_lote_redactar', ()), ('za_lote_editar', ('Hola.',))):
            with self.subTest(metodo=metodo, que='quitada'), self.assertRaisesRegex(UserError, 'ya no se puede'):
                getattr(self.api(), metodo)(segunda.id, *args)
        self.aprobar(lote)
        for metodo, args in (('za_lote_redactar', ()), ('za_lote_editar', ('Hola.',))):
            with self.subTest(metodo=metodo, que='aprobada'), self.assertRaisesRegex(UserError, 'ya no se puede'):
                getattr(self.api(), metodo)(primera.id, *args)
        with self.assertRaisesRegex(UserError, 'ya no está en la lista'):
            self.api().za_lote_editar(999999, 'Hola.')

    def test_quien_puede_redactar_y_editar(self):
        lote = self.armar(1)
        linea, = self.lineas(lote)
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas, self.portal_de_prueba, self.agente,
                        self.persona2):
            for metodo, args in (('za_lote_redactar', ()), ('za_lote_editar', ('Hola.',))):
                with self.subTest(usuario=usuario.name, metodo=metodo), self.assertRaises(AccessError):
                    getattr(self.api(usuario), metodo)(linea.id, *args)
        self.assertEqual((linea.texto_de, self.sugerencias_pedidas()), ('plantilla', []))
        self.assertTrue(self.api(self.gerente).za_lote_redactar(linea.id)['ok'], 'Gerencia ve todas las listas')
        self.assertEqual(self.api(self.gerente).za_lote_editar(linea.id, 'Hola, soy Hillary.')['linea']['texto_de'],
                         'persona')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAprobarConMezclaDeIaYPlantilla(LoteIaCase):

    def test_sale_lo_que_tenga_cada_renglon_al_aprobar_y_nada_antes(self):
        lote = self.armar(3, con_mensajes=False)
        ana, beto, carla = (self.lineas(lote).filtered(lambda lin, n=n: n in lin.partner_id.name)
                            for n in ('Ana', 'Beto', 'Carla'))
        for linea in ana | beto:   # solo a Ana y a Beto se les puede leer la conversación
            self.del_cliente(linea.caso_id.conversacion_oficial_id, 'Hola, ¿cuánto cuesta la cama king?',
                             minutos=-60 * 29)
        self.cron()
        self.assertEqual([ana.texto_de, beto.texto_de, carla.texto_de], ['ia', 'ia', 'plantilla'])
        self.api().za_lote_editar(beto.id, 'Hola, este lo escribí yo.')
        self.assertEqual((self.envios(), self.mensajes_de_la_zona().ids), ([], []), 'nada sale antes de aprobar')
        res = self.aprobar(lote)
        self.assertEqual((res['enviadas'] + res['programadas'], res['saltadas'], res['faltan']), (3, 0, 0))
        self.assertEqual(ana.primer_contacto_id.texto, TEXTO_IA)
        self.assertEqual(beto.primer_contacto_id.texto, 'Hola, este lo escribí yo.')
        self.assertEqual(carla.primer_contacto_id.texto, carla.texto)
        self.assertIn('soy Hillary de D\'CASA', carla.texto, 'la de respaldo es la plantilla de siempre')
        self.assertEqual(self.textos_de(lote), ['ia', 'persona', 'plantilla'])
        self.assertFalse(any(lin.ia_pendiente for lin in lote.linea_ids), 'al aprobar la IA deja de redactar')
        self.assertEqual(len(self.sugerencias_pedidas()), 2, 'aprobar no le pide nada a la IA')

    def test_el_texto_de_la_ia_pasa_por_la_guardia_otra_vez_al_enviar_como_todo_lo_demas(self):
        lote = self.armar(2)
        self.cron()

        def guardia(texto, canal='whatsapp_qr', precios_ok=None, **kw):
            if 'Marta' in texto:
                return {'ok': False, 'texto': '', 'quitado': ['algo'], 'avisos': [], 'causa': 'revision'}
            return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}
        self.guardia.side_effect = guardia
        res = self.aprobar(lote)
        self.assertEqual(res['saltadas'], 2)
        self.assertEqual(self.mensajes_de_la_zona().ids, [])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAvisosALaPersona(LoteIaCase):

    def telegram(self, *usuarios, falla=False):
        """Vincula Telegram a esos usuarios y lo cambia por uno falso: lo que saldría queda en la lista."""
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': str(n) * 3})

        def enviar(enlace, chat_id, texto, botones=None):
            if falla:
                raise RuntimeError('Telegram caído')
            enviados.append((chat_id, texto))
        parche = patch.object(type(Enlace), '_enviar', enviar)
        parche.start()
        self.addCleanup(parche.stop)
        return enviados

    def test_cuando_sofia_arma_la_lista_la_persona_se_entera_y_nada_sale_hasta_que_apruebe(self):
        enviados = self.telegram(self.persona, self.persona2)
        lote = self.armar(2)
        self.assertEqual(len(enviados), 1, 'solo a la persona de esa lista')
        chat, texto = enviados[0]
        self.assertEqual(chat, '111')
        self.assertEqual(texto, '☀️ Sofía te armó la lista de hoy: 2 clientes nuevos por revisar. Nada sale hasta '
                                'que la apruebes tú. Ábrela en CRM › Zona de Ataque › Envío masivo.')
        self.assertEqual((lote.persona_id, self.envios()), (self.persona, []))

    def test_con_un_solo_cliente_lo_dice_en_singular_y_sin_clientes_no_avisa(self):
        enviados = self.telegram(self.persona)
        self.armar(1)
        self.assertIn('1 cliente nuevo por revisar', enviados[0][1])
        enviados.clear()
        self.arma_sofia()   # nada nuevo que armar: no se vuelve a avisar
        self.assertEqual(enviados, [])

    def test_si_telegram_falla_la_corrida_de_sofia_sigue_y_la_lista_queda_armada(self):
        self.telegram(self.persona, falla=True)
        with self.assertLogs('odoo.addons.dcasa_zona_ataque', level='WARNING'):
            lote = self.armar(2)
        self.assertEqual(len(lote.linea_ids), 2)

    def test_si_el_aviso_mismo_revienta_la_corrida_de_sofia_ni_se_entera(self):
        self.telegram(self.persona)
        with patch.object(type(self.Caso), '_za_avisar_a', side_effect=RuntimeError('boom')), self.assertLogs(
                'odoo.addons.dcasa_zona_ataque.models.lote_sofia', level='WARNING'):
            lote = self.armar(1)
        self.assertEqual(len(lote.linea_ids), 1)

    def test_cuando_sofia_pasa_clientes_a_su_cola_se_lo_dice_una_vez_por_dia(self):
        enviados = self.telegram(self.persona, self.persona2)
        p1, c1, l1 = self.cliente('Marta Pase', '61009101', horas=30)
        p2, c2, l2 = self.cliente('Rita Pase', '61009102', horas=30)
        self.revisar_y_pasar()
        pasos = [(chat, texto) for chat, texto in enviados if 'pasó' in texto]
        self.assertEqual(len(pasos), len({self.caso_de(p1).persona_id, self.caso_de(p2).persona_id}), 'una por persona')
        self.assertTrue(all(texto.startswith('📥 Sofía pasó ') and 'a tu cola de la Zona de Ataque' in texto
                            for _chat, texto in pasos))
        total = sum(int(texto.split('pasó ')[1].split(' ')[0]) for _chat, texto in pasos)
        self.assertEqual(total, 2)
        enviados.clear()
        p3, c3, l3 = self.cliente('Ana Pase', '61009103', horas=30)
        self.revisar_y_pasar()
        self.assertTrue(self.caso_de(p3), 'otro más ese mismo día')
        self.assertEqual([t for _c, t in enviados if 'pasó' in t], [], 'ese día ya se le avisó')
        with freeze_time('2026-12-08 15:00:00'):
            p4, c4, l4 = self.cliente('Luis Pase', '61009104', horas=30)
            self.revisar_y_pasar()
            self.assertTrue(self.caso_de(p4))
        self.assertTrue([t for _c, t in enviados if 'pasó' in t], 'al otro día, otra vez')

    def test_si_no_pasa_a_nadie_no_avisa(self):
        enviados = self.telegram(self.persona, self.persona2)
        self.revisar_y_pasar()
        self.assertEqual(enviados, [])

    def test_si_el_aviso_falla_la_revision_de_sofia_sigue(self):
        self.telegram(self.persona, self.persona2, falla=True)
        p, c, lead = self.cliente('Marta Falla', '61009105', horas=30)
        with self.assertLogs('odoo.addons.dcasa_zona_ataque', level='WARNING'):
            self.revisar_y_pasar()
        self.assertTrue(self.caso_de(p), 'Sofía pasó al cliente aunque Telegram falló')
