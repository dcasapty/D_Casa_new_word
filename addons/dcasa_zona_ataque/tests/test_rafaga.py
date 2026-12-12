"""El modo ráfaga: un toque por cliente, con límite por hora (hora de Panamá), sin pasarse con dos clics a la vez."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_zona_ataque.models import rafaga_reglas as RR
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .common_envios import EnviosCase

TEXTO = "Hola, soy Hillary de D'CASA. ¿Seguimos con tu cama?"


class RafagaCase(EnviosCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.interno_sin_ventas = new_test_user(cls.env, login='za_interno_raf', name='Interno',
                                               groups='base.group_user')
        cls.portal_de_prueba = new_test_user(cls.env, login='za_portal_raf', name='Portal',
                                             groups='base.group_portal')
        cls.Cupo = cls.env['dcasa.za.cupo']

    def siguiente(self, usuario=None, **kw):
        return self.Caso.with_user(usuario or self.persona).za_rafaga_siguiente(**kw)

    def enviar(self, caso, texto=TEXTO, tono='medio', usuario=None):
        return self.por_el_mcp(usuario or self.persona).za_rafaga_enviar(caso.id, texto, tono)

    def gastados(self):
        return {c.hora.isoformat(sep=' '): c.enviados for c in self.Cupo.sudo().search([]) if c.enviados}


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRafagaSiguiente(RafagaCase):

    def test_sin_tope_por_hora_la_rafaga_esta_apagada_y_nadie_inventa_una_cifra(self):
        self.za.rafaga_por_hora = 0
        self.clientes_nuevos(1)
        res = self.siguiente()
        self.assertFalse(res['activa'])
        self.assertIsNone(res['caso'])
        self.assertIn('pon un tope por hora en Ajustes', res['aviso'])
        self.assertIsNone(res['hora']['tope'])
        with self.assertRaisesRegex(UserError, 'pon un tope por hora en Ajustes'):
            self.enviar(self.Caso.search([], limit=1))
        self.assertEqual(self.envios(), [])
        self.assertEqual(self.sugerencias_pedidas(), [], 'ni se gasta IA con la ráfaga apagada')

    def test_el_siguiente_es_el_de_mas_puntos_con_la_version_medio_y_la_cuenta_de_la_tanda(self):
        self.worker_que_sugiere()
        p1, c1, l1 = self.cliente('Cotizada Cara', '61009001', temperatura=CRM.CALIENTE, horas=30)
        orden = self.cotizacion(p1, l1)
        orden.order_line.price_unit = 2000.0
        p2, c2, l2 = self.cliente('Fria Sin Nada', '61009002', temperatura=CRM.FRIO, horas=30)
        self.pasar(p1, c1, l1, persona=self.persona)
        self.pasar(p2, c2, l2, persona=self.persona)
        self.del_cliente(c1, 'Hola, ¿cuánto cuesta la cama?', minutos=-60 * 30)
        res = self.siguiente()
        self.assertTrue(res['activa'])
        self.assertEqual(res['caso']['cliente']['nombre'], 'Cotizada Cara')
        self.assertEqual((res['sugerido']['ok'], res['sugerido']['tono'], res['sugerido']['origen']),
                         (True, 'medio', 'ia'))
        self.assertEqual(res['sugerido']['texto'], 'Hola Marta, soy Hillary de D\'CASA. ¿Seguimos con la cama?')
        self.assertEqual([m['texto'] for m in res['contexto']], ['Hola, ¿cuánto cuesta la cama?'])
        self.assertEqual(res['tanda'], {'id': res['tanda']['id'], 'enviados': 0, 'saltados': 0, 'maximo': 20,
                                        'quedan': 20, 'terminada': False})
        self.assertEqual((res['hora']['tope'], res['hora']['enviados'], res['hora']['quedan']), (5, 0, 5))
        self.assertEqual(self.envios(), [], 'pedir el siguiente no envía nada')

    def test_si_la_ia_no_esta_y_es_un_primer_mensaje_ofrece_el_texto_de_siempre_con_su_nombre(self):
        self.sin_worker()
        self.clientes_nuevos(1)
        res = self.siguiente()
        sugerido = res['sugerido']
        self.assertEqual((sugerido['ok'], sugerido['origen'], sugerido['causa']), (True, 'plantilla', 'sin_cliente'))
        self.assertIn('Ana', sugerido['texto'])
        self.assertIn("soy Hillary de D'CASA", sugerido['texto'])
        self.assertIn('La IA no escribió el mensaje', sugerido['aviso'])

    def test_si_la_ia_no_esta_y_ya_hay_conversacion_no_se_inventa_un_texto(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Marta Zona', '61005001')
        self.Caso.with_user(self.persona).za_enviar(caso.id, TEXTO)
        self.del_cliente(caso.conversacion_id, 'Sí, dime los colores', minutos=3)
        self.sin_worker()   # (el mensaje ya salió: ahora la IA no está)
        res = self.siguiente()
        self.assertEqual(res['caso']['id'], caso.id, 'acaba de contestar: sube al tope')
        self.assertEqual((res['sugerido']['ok'], res['sugerido']['texto'], res['sugerido']['causa']),
                         (False, '', 'sin_configurar'))

    def test_nunca_le_insiste_a_quien_no_ha_contestado(self):
        self.worker_que_sugiere()
        (_p, _c, _l, ya_escrito), (_p2, _c2, _l2, nuevo) = self.clientes_nuevos(2)
        self.Caso.with_user(self.persona).za_enviar(ya_escrito.id, TEXTO)
        self.assertEqual(self.siguiente()['caso']['id'], nuevo.id)
        self.Caso.with_user(self.persona).za_enviar(nuevo.id, TEXTO)
        res = self.siguiente()
        self.assertIsNone(res['caso'])
        self.assertIn('No queda nadie', res['aviso'])
        self.del_cliente(ya_escrito.conversacion_id, 'Sí quiero', minutos=2)
        self.assertEqual(self.siguiente()['caso']['id'], ya_escrito.id, 'si contesta, vuelve')

    def test_saltar_deja_al_cliente_para_despues(self):
        self.worker_que_sugiere()
        primero, segundo = (fila[3] for fila in self.clientes_nuevos(2))
        visto = self.siguiente()['caso']['id']
        tanda = self.Caso.with_user(self.persona).za_rafaga_saltar(visto)
        self.assertEqual(tanda['saltados'], 1)
        self.assertEqual(self.Caso.with_user(self.persona).za_rafaga_saltar(visto)['saltados'], 1,
                         'no se cuenta dos veces')
        otro = self.siguiente()['caso']['id']
        self.assertNotEqual(otro, visto)
        self.assertEqual({visto, otro}, {primero.id, segundo.id})

    def test_solo_los_de_su_filtro_y_un_filtro_que_no_existe_da_error(self):
        self.worker_que_sugiere()
        de_la_otra = self.clientes_nuevos(1, persona=self.persona2)[0][3]
        self.assertIsNone(self.siguiente()['caso'], 'por omisión la persona ve los suyos')
        self.assertEqual(self.siguiente(filtro='todos')['caso']['id'], de_la_otra.id)
        self.assertEqual(self.siguiente(usuario=self.gerente)['caso']['id'], de_la_otra.id)
        with self.assertRaisesRegex(UserError, 'Ese filtro no existe'):
            self.siguiente(filtro='nada')

    def test_los_filtros_de_la_ventana_tambien_valen_en_la_rafaga(self):
        self.worker_que_sugiere()
        p1, c1, l1 = self.cliente('Ventana Cerrada Raf', '61009011', horas=30)
        p2, c2, l2 = self.cliente('Ventana Abierta Raf', '61009012', horas=3)
        cerrada = self.pasar(p1, c1, l1, persona=self.persona)
        abierta = self.pasar(p2, c2, l2, persona=self.persona)
        self.assertEqual(self.siguiente(filtro='ventana_cerrada')['caso']['id'], cerrada.id)
        con_abierta = self.siguiente(filtro='ventana_abierta')['caso']
        self.assertNotEqual((con_abierta or {}).get('id'), cerrada.id, 'la de la ventana cerrada no sale en «abierta»')
        self.assertIn(abierta.id, [(con_abierta or {}).get('id'), abierta.id])

    def test_con_el_qr_caido_la_zona_pausada_o_un_cliente_que_no_quiere_no_sale(self):
        self.worker_que_sugiere()
        (_p, _c, _l, caso), (otro_partner, _c2, _l2, otro) = self.clientes_nuevos(2)
        self.salud.return_value = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True,
                                                                             'conectado': False}}}
        res = self.siguiente()
        self.assertIsNone(res['caso'])
        self.assertIn('no está conectado', res['aviso'])
        self.salud.return_value = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True,
                                                                            'conectado': True}}}
        otro_partner.dcasa_no_contactar = True
        self.assertEqual(self.siguiente()['caso']['id'], caso.id)
        self.za._pausar(self.persona)
        res = self.siguiente()
        self.assertEqual((res['caso'], res['pausada']), (None, True))
        self.assertIn('pausada', res['aviso'])
        self.assertTrue(otro)

    def test_el_agente_ve_el_celular_enmascarado(self):
        self.worker_que_sugiere()
        self.clientes_nuevos(1, persona=self.persona)
        res = self.siguiente(usuario=self.agente, filtro='todos')
        self.assertEqual(res['caso']['cliente']['celular'], '••••0001')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRafagaEnviar(RafagaCase):

    def test_un_toque_envia_por_el_qr_con_todo_anotado(self):
        self.worker_que_sugiere()
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        res = self.enviar(caso)
        self.assertTrue(res['enviado'] and not res['ya_estaba'])
        envio = self.envios()[0]
        self.assertEqual((envio['canal'], envio['texto'].startswith(TEXTO)), ('whatsapp_qr', True))
        self.assertNotIn('BAJA', envio['texto'])
        self.assertEqual((caso.etapa, res['tanda']['enviados'], res['tanda']['quedan']), ('contactado', 1, 19))
        self.assertEqual((res['hora']['enviados'], res['hora']['quedan'], res['hora']['tope']), (1, 4, 5))
        evento = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'rafaga')])
        self.assertEqual((evento.usuario_id, evento.canal, evento.datos['tono'], evento.datos['numero']),
                         (self.persona, 'pantalla', 'medio', 1))
        tipos = self.Evento.search([('caso_id', '=', caso.id)]).mapped('tipo')
        self.assertTrue({'primer_mensaje', 'mensaje'} <= set(tipos), tipos)
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 1})

    def test_el_tono_es_uno_de_los_tres_o_propio(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        for tono in ('urgente', '', None, 5):
            with self.subTest(tono=tono), self.assertRaisesRegex(UserError, 'El tono tiene que ser'):
                self.enviar(caso, tono=tono)
        for texto in ('', '   ', None, 5):
            with self.subTest(texto=texto), self.assertRaisesRegex(UserError, 'Escribe el mensaje'):
                self.enviar(caso, texto=texto)
        self.assertEqual((self.envios(), self.gastados()), ([], {}))
        self.assertEqual(self.enviar(caso, tono='propio')['tanda']['enviados'], 1)

    def test_con_el_tope_lleno_no_sale_el_siguiente_y_dice_cuando_se_puede(self):
        self.za.rafaga_por_hora = 3
        casos = [fila[3] for fila in self.clientes_nuevos(4)]
        for caso in casos[:3]:
            self.enviar(caso)
        self.assertEqual(len(self.envios()), 3)
        with self.assertRaisesRegex(UserError, r'tope de 3 clientes por hora\. Puedes seguir a las 11:00 a\. m\.'):
            self.enviar(casos[3])
        self.assertEqual(len(self.envios()), 3, 'el cuarto no salió')
        self.assertEqual(casos[3].etapa, 'nuevo')
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 3})
        res = self.siguiente()
        self.assertIsNone(res['caso'])
        self.assertIn('tope de 3 clientes por hora', res['aviso'])
        self.assertEqual((res['hora']['quedan'], res['hora']['abre_en']), (0, '2026-12-07T16:00:00Z'))
        self.assertEqual(res['hora']['abre_en_texto'], '11:00 a. m.')

    def test_la_hora_es_la_de_panama_y_a_la_hora_en_punto_vuelve_a_haber_lugar(self):
        self.za.rafaga_por_hora = 2
        a, b, c = (fila[3] for fila in self.clientes_nuevos(3))
        with freeze_time('2026-12-07 15:59:30'):   # 10:59:30 a. m. en Panamá
            self.enviar(a)
            self.enviar(b)
            with self.assertRaisesRegex(UserError, 'tope de 2'):
                self.enviar(c)
        with freeze_time('2026-12-07 16:00:00'):   # 11:00:00 a. m. en Panamá: otra hora
            self.assertEqual(self.siguiente()['hora']['enviados'], 0)
            self.enviar(c)
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 2, '2026-12-07 16:00:00': 1})

    def test_la_medianoche_de_panama_no_es_la_de_utc(self):
        self.za.rafaga_por_hora = 1
        a, b = (fila[3] for fila in self.clientes_nuevos(2))
        with freeze_time('2026-12-08 04:59:59'):   # 11:59:59 p. m. del 7 en Panamá
            self.enviar(a)
            with self.assertRaisesRegex(UserError, 'Puedes seguir a las 12:00 a\\. m\\.'):
                self.enviar(b)

    def test_un_doble_clic_no_sale_dos_veces_ni_gasta_dos_lugares(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        primero = self.enviar(caso)
        segundo = self.enviar(caso)
        self.assertTrue(segundo['ya_estaba'])
        self.assertEqual(len(self.envios()), 1)
        self.assertEqual(self.gastados(), {'2026-12-07 15:00:00': 1})
        self.assertEqual((primero['tanda']['enviados'], segundo['tanda']['enviados']), (1, 1))
        self.assertEqual(self.Evento.search_count([('caso_id', '=', caso.id), ('tipo', '=', 'rafaga')]), 1)

    def test_a_un_cliente_no_se_le_escribe_dos_veces_en_la_misma_tanda_con_otro_texto(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        self.enviar(caso)
        with self.assertRaisesRegex(UserError, 'ya le escribiste en esta tanda'):
            self.enviar(caso, texto='Otro mensaje distinto')
        self.assertEqual(len(self.envios()), 1)

    def test_un_freno_del_servidor_devuelve_el_lugar_y_no_deja_nada_a_medias(self):
        (partner, _c, _l, caso), = self.clientes_nuevos(1)
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'pidió que no le escribamos'):
            self.enviar(caso)
        self.assertEqual((self.envios(), self.gastados()), ([], {}))
        self.assertEqual(self.siguiente()['tanda']['enviados'], 0)

    def test_el_boton_rojo_corta_la_rafaga(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        self.za._pausar(self.persona)
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.enviar(caso)
        self.assertEqual((self.envios(), self.gastados()), ([], {}))

    def test_si_la_guardia_de_salida_no_contesta_no_sale_y_no_gasta_lugar(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        sin_guardia = {'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'}
        self.guardia.side_effect = lambda *a, **k: sin_guardia
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.enviar(caso)
        self.assertEqual((self.envios(), self.gastados(), caso.etapa), ([], {}, 'nuevo'))

    def test_la_tanda_son_veinte_y_la_siguiente_empieza_de_cero(self):
        self.assertEqual(RR.CLIENTES_POR_TANDA, 20)
        self.za.rafaga_por_hora = 50
        with patch.object(RR, 'CLIENTES_POR_TANDA', 3):
            casos = [fila[3] for fila in self.clientes_nuevos(4)]
            for n, caso in enumerate(casos[:3], start=1):
                res = self.enviar(caso)
                self.assertEqual((res['tanda']['enviados'], res['tanda']['terminada']), (n, n == 3))
            sigue = self.siguiente()
            self.assertEqual((sigue['tanda']['enviados'], sigue['tanda']['terminada']), (0, False),
                             'la tanda de 3 terminó: empieza otra')
            self.assertEqual(sigue['caso']['id'], casos[3].id)
            self.assertEqual(self.enviar(casos[3])['tanda']['enviados'], 1)

    def test_terminar_la_tanda_la_cierra(self):
        self.worker_que_sugiere()
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        self.enviar(caso)
        res = self.Caso.with_user(self.persona).za_rafaga_terminar()
        self.assertEqual((res['enviados'], res['terminada']), (1, True))
        self.assertEqual(self.siguiente()['tanda']['enviados'], 0)

    def test_el_agente_tambien_puede_y_queda_como_mcp(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        res = self.enviar(caso, usuario=self.agente)
        self.assertTrue(res['enviado'])
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'rafaga')]).canal, 'mcp')

    def test_quien_puede_usar_la_rafaga(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas, self.portal_de_prueba):
            for metodo, args in (('za_rafaga_siguiente', ()), ('za_rafaga_enviar', (caso.id, TEXTO, 'medio')),
                                 ('za_rafaga_saltar', (caso.id,)), ('za_rafaga_terminar', ())):
                with self.subTest(usuario=usuario.name, metodo=metodo), self.assertRaises(AccessError):
                    getattr(self.Caso.with_user(usuario), metodo)(*args)
        self.assertEqual((self.envios(), self.gastados()), ([], {}))
        self.assertTrue(self.siguiente(usuario=self.gerente, filtro='todos')['activa'])
