"""Lo que escribe A MANO una persona sale completo por TODOS los caminos (aprobado por la dueña el 2026-12-22): el
primer mensaje, el que insiste, el programado, el WhatsApp oficial, el reintento y el texto que cambia en la cotización,
la foto y la factura. La guardia recibe ``modo='avisar'``: avisa y no quita. Los textos del sistema, la ráfaga y los
agentes de IA siguen con la guardia estricta.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase
from .test_cierre_pagos import PagosCase
from .test_frenos_envio import SALUDO, FrenosCase, texto_n

DUDOSO = 'La cama te queda en $399.00 + ITBMS. Te la entregamos mañana.'
AVISO = 'Salió como lo escribiste, pero lleva una cifra de dinero que no salió del catálogo: confírmalo tú.'


def guardia_de_verdad(texto, *a, modo=None, autor=None, **kw):
    """Como el Worker: en «avisar» deja todo y lo dice; en el modo estricto quita la frase dudosa."""
    if '$399.00' not in texto:
        return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}
    if modo == 'avisar' and autor == 'persona':
        return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [AVISO], 'causa': None,
                'a_revisar': ['La cama te queda en $399.00 + ITBMS.']}
    return {'ok': True, 'texto': texto.replace('La cama te queda en $399.00 + ITBMS. ', ''), 'causa': None,
            'quitado': ['La cama te queda en $399.00 + ITBMS.'], 'avisos': ['Quité una cifra de dinero.']}


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaCajaSaleCompletaPorTodosLosCaminos(FrenosCase):

    def setUp(self):
        super().setUp()
        self.guardia.side_effect = guardia_de_verdad
        self.api = self.Caso.with_user(self.persona)

    def sale_completo(self, resultado, texto=DUDOSO):
        self.assertTrue(resultado['enviado'])
        self.assertIn(texto, self.envios()[-1]['texto'])
        self.assertIn('salió completo', resultado['aviso_guardia'])
        self.assertEqual(self.guardia.call_args.kwargs.get('modo'), 'avisar')

    def test_el_primer_mensaje_por_el_qr(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Primero Completo', '61015001')
        self.sale_completo(self.api.za_enviar(caso.id, DUDOSO))
        self.assertEqual(caso.etapa, 'contactado')

    def test_el_primer_mensaje_programado_guarda_y_manda_el_texto_completo(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Primero Programado', '61015002')
        r = self.api.za_enviar(caso.id, DUDOSO, programar_para=(fields.Datetime.now() + timedelta(hours=2)).isoformat())
        self.assertTrue(r['programado'])
        self.assertIn('salió completo', r['aviso_guardia'])
        self.assertIn(DUDOSO, self.Mensaje.sudo().browse(r['mensaje']['id']).texto)
        llamadas = self.guardia.call_count
        self.despachar_programados()
        self.assertIn(DUDOSO, self.envios()[-1]['texto'])
        self.assertEqual(self.guardia.call_count, llamadas, 'a su hora sale lo guardado, sin otra revisión')

    def test_insistirle_a_quien_no_ha_contestado(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Insiste Completo', '61015003')
        self.assertTrue(self.api.za_enviar(caso.id, SALUDO)['enviado'])
        self.sale_completo(self.api.za_enviar(caso.id, DUDOSO))

    def test_un_programado_en_un_chat_vivo(self):
        _p, _c, _l, caso, _chat = self.conversando('Vivo Programado', '61015004')
        r = self.api.za_enviar(caso.id, DUDOSO, programar_para=(fields.Datetime.now() + timedelta(hours=2)).isoformat())
        self.assertTrue(r['programado'])
        self.assertEqual(self.Mensaje.sudo().browse(r['mensaje']['id']).texto, DUDOSO)

    def test_por_el_whatsapp_oficial(self):
        _p, conv, _l, caso = self.cliente_de_la_zona('Oficial Completo', '61015005')
        self.assertTrue(self.api.za_enviar(caso.id, SALUDO)['enviado'])
        self.del_cliente(conv, 'Hola, ¿cuánto queda?', minutos=1)
        caso.invalidate_recordset()
        self.assertEqual(self.api.za_tarjeta(caso.id)['escribe_por'], 'oficial')
        self.sale_completo(self.api.za_enviar(caso.id, DUDOSO))

    def test_el_reintento_manda_lo_guardado_sin_volver_a_pasar_por_la_guardia(self):
        _p, _c, _l, caso, chat = self.conversando('Reintento Completo', '61015006')
        r = self.api.za_enviar(caso.id, DUDOSO)
        mensaje = self.Mensaje.sudo().browse(r['mensaje']['id'])
        self.env.cr.execute("UPDATE dcasa_mensaje SET estado_envio = 'fallido' WHERE id = %s", [mensaje.id])
        mensaje.invalidate_recordset()
        llamadas = self.guardia.call_count
        self.api.za_reintentar(caso.id, mensaje.id)
        self.assertEqual(self.guardia.call_count, llamadas)
        self.assertEqual(self.envios()[-1]['texto'], DUDOSO)

    def test_el_primero_sin_guardia_tambien_sale(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Primero Sin Guardia', '61015007')
        self.guardia.side_effect = RuntimeError('el Worker se cayó')
        r = self.api.za_enviar(caso.id, SALUDO)
        self.assertTrue(r['enviado'])
        self.assertIn('sin la revisión de la guardia', r['aviso_guardia'])

    def test_los_frenos_del_primer_mensaje_no_cambian(self):
        partner, _c, _l, caso = self.cliente_de_la_zona('Primero Baja', '61015008')
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.api.za_enviar(caso.id, DUDOSO)

    def test_el_primer_mensaje_de_un_agente_sigue_estricto_y_falla_cerrado(self):
        _p, _c, _l, caso = self.cliente_de_la_zona('Primero De Agente', '61015009')
        otro = self.cliente_de_la_zona('Primero De Agente Dos', '61015010')[3]
        Caso = self.por_el_mcp(self.agente)
        r = Caso._za_enviar(caso.id, DUDOSO, None, self.agente)
        self.assertNotIn('$399.00', self.envios()[-1]['texto'])
        self.assertIn('quitó una parte', r['aviso_guardia'])
        self.assertNotIn('modo', self.guardia.call_args.kwargs)
        self.guardia.side_effect = RuntimeError('el Worker se cayó')
        with self.assertRaises(RuntimeError):
            Caso._za_enviar(otro.id, texto_n(2), None, self.agente)

    def test_la_rafaga_de_un_toque_sigue_con_la_guardia_estricta(self):
        """El texto de la ráfaga lo escribe la IA y sale de un toque: no es «escrito a mano»."""
        self.za.with_context(tracking_disable=True).rafaga_por_hora = 10
        _p, _c, _l, caso = self.cliente_de_la_zona('Rafaga Estricta', '61015011')
        with patch.object(type(self.env['dcasa.za.cupo']), '_apartar', return_value=True):
            self.api.za_rafaga_enviar(caso.id, DUDOSO, 'medio')
        self.assertNotIn('modo', self.guardia.call_args.kwargs)
        self.assertNotIn('$399.00', self.envios()[-1]['texto'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElMaterialConTextoPropio(CierreCase):
    """La cotización, la foto y la factura con el mensaje cambiado por la persona; sin cambiarlo, es del sistema."""

    def setUp(self):
        super().setUp()
        self.guardia.side_effect = guardia_de_verdad

    def modo(self):
        return self.guardia.call_args.kwargs.get('modo')

    def test_la_cotizacion(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso, self.cama)
        r = self.za.za_enviar_cotizacion(caso.id, texto=DUDOSO)
        self.assertEqual(self.modo(), 'avisar')
        self.assertIn(DUDOSO, r['mensaje']['texto'])
        self.assertIn('salió completo', r['aviso_guardia'])

    def test_la_cotizacion_con_el_texto_de_siempre_no_es_a_mano(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso, self.cama)
        self.assertIsNone(self.za.za_enviar_cotizacion(caso.id)['aviso_guardia'])
        self.assertIsNone(self.modo())

    def test_la_foto(self):
        _p, _c, _l, caso = self.caso_de_persona()
        with patch.object(type(self.env['dcasa.conversacion']), '_bytes_de_la_foto', return_value=b'\xff\xd8\xff'):
            self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id, texto=DUDOSO)
        self.assertEqual(self.modo(), 'avisar')

    def test_un_agente_con_texto_en_la_cotizacion_sigue_estricto(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso, self.cama)
        self.soltar(caso)
        self.guardia.reset_mock()
        self.por_el_mcp(self.agente).za_enviar_cotizacion(caso.id, texto=DUDOSO)
        self.assertTrue(self.guardia.called)
        self.assertTrue(all('modo' not in c.kwargs for c in self.guardia.call_args_list))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaFacturaConTextoPropio(PagosCase):

    def setUp(self):
        super().setUp()
        self.guardia.side_effect = guardia_de_verdad
        _p, _c, _l, self.caso = self.caso_de_persona()
        self.factura = self.facturada(self.confirmada(self.cotizada(self.caso)))
        self.guardia.reset_mock()

    def modos(self):
        return {c.kwargs.get('modo') for c in self.guardia.call_args_list}

    def test_la_factura_desde_la_zona(self):
        self.za.za_enviar_factura(self.caso.id, self.factura.id, texto=DUDOSO)
        self.assertEqual(self.modos(), {'avisar'}, 'también en la segunda vuelta del primer mensaje')
        self.assertIn(DUDOSO, self.ultimo_envio()['texto'])

    def test_el_asistente_enviar_por_whatsapp_de_la_factura(self):
        envio = self.env['dcasa.whatsapp.envio'].with_user(self.gerencia).with_context(
            active_model='account.move', active_id=self.factura.id).create({'texto': DUDOSO})
        self.assertEqual(envio.canal, 'qr')
        envio.action_enviar()
        self.assertEqual(self.modos(), {'avisar'})
        self.assertIn(DUDOSO, self.ultimo_envio()['texto'])
