"""Paridad con Conversaciones (pedido del dueño, 2026-12-19: «a la misma altura que Conversaciones»; la auditoría, G1,
G2 y G9). Lo que una PERSONA escribe a mano en la caja de la Zona:

* la guardia le AVISA en vez de quitarle oraciones (``modo='avisar'``); el texto sale como lo escribió;
* si la guardia no contesta (el Worker caído), sale igual, como lo de una vendedora en Conversaciones, y queda en el
  libro;
* a un cliente que ya compró se le CONTESTA si escribió (el seguimiento de la Zona sigue frenado).

Un agente de IA sigue con todos los frenos: modo estricto, falla cerrado y «ya compró».
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .test_frenos_envio import SALUDO, FrenosCase, texto_n

SIN_GUARDIA = {'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'}


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaPersonaEscribeComoEnConversaciones(FrenosCase):

    def escribe(self, caso, texto, usuario=None):
        return self.Caso.with_user(usuario or self.persona).za_enviar(caso.id, texto)

    def test_a_la_persona_se_le_pide_avisar_y_no_quitar(self):
        _p, _c, _l, caso, _chat = self.conversando()
        self.escribe(caso, texto_n(2))
        self.assertEqual(self.guardia.call_args.kwargs.get('modo'), 'avisar')
        self.assertEqual(self.guardia.call_args.kwargs.get('autor'), 'persona')

    def test_lo_dudoso_sale_completo_y_se_le_avisa(self):
        _p, _c, _l, caso, _chat = self.conversando()
        texto = 'La cama te queda en $399.00 + ITBMS. ¿Te la aparto?'
        self.guardia.side_effect = lambda t, *a, **k: {
            'ok': True, 'texto': t, 'quitado': [], 'causa': None, 'a_revisar': ['La cama te queda en $399.00 + ITBMS.'],
            'avisos': ['Salió como lo escribiste, pero lleva una cifra de dinero que no salió del catálogo: '
                       'confírmalo tú.']}
        r = self.escribe(caso, texto)
        self.assertTrue(r['enviado'])
        self.assertEqual(self.envios()[-1]['texto'], texto)
        self.assertIn('salió completo', r['aviso_guardia'])
        self.assertIn('$399.00', r['aviso_guardia'])
        nota = self.env['dcasa.za.evento'].sudo().search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')],
                                                         order='id desc', limit=1)
        self.assertEqual(nota.datos['a_revisar'], ['La cama te queda en $399.00 + ITBMS.'])

    def test_si_la_guardia_no_contesta_lo_de_la_persona_sale_igual_y_queda_en_el_libro(self):
        _p, _c, _l, caso, _chat = self.conversando()
        for falla in (lambda *a, **k: SIN_GUARDIA, RuntimeError('el Worker se cayó')):
            with self.subTest(falla=falla):
                self.guardia.side_effect = falla
                texto = texto_n(3) if isinstance(falla, RuntimeError) else texto_n(2)
                r = self.escribe(caso, texto)
                self.assertTrue(r['enviado'])
                self.assertEqual(self.envios()[-1]['texto'], texto)
                self.assertIn('sin la revisión de la guardia', r['aviso_guardia'])
        notas = self.env['dcasa.za.evento'].sudo().search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')])
        self.assertEqual(len(notas.filtered(lambda e: 'Salió sin la revisión' in (e.detalle or ''))), 2)

    def test_sin_guardia_instalada_lo_de_la_persona_tambien_sale(self):
        _p, _c, _l, caso, _chat = self.conversando()
        with patch.object(type(self.env['dcasa.juan.cliente']), 'revisar_texto', None):
            self.assertTrue(self.escribe(caso, texto_n(2))['enviado'])

    def test_lo_que_la_guardia_quita_del_todo_sigue_sin_salir(self):
        """Lo que se quita siempre (dinero y datos del cliente) y no deja nada: no sale, ni a una persona."""
        _p, _c, _l, caso, _chat = self.conversando()
        antes = len(self.envios())
        self.guardia.side_effect = lambda *a, **k: {'ok': False, 'texto': '', 'quitado': ['Paga aquí: https://x.example'],
                                                    'avisos': [], 'causa': 'revision'}
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.escribe(caso, 'Paga aquí: https://x.example')
        self.assertEqual(len(self.envios()), antes)

    def test_los_marcadores_sin_completar_siguen_sin_salir(self):
        _p, _c, _l, caso, _chat = self.conversando()
        self.guardia.side_effect = lambda *a, **k: SIN_GUARDIA
        with self.assertRaisesRegex(UserError, 'Falta completar'):
            self.escribe(caso, 'Te queda en [CONFIRMAR: precio]')

    def test_un_agente_sigue_con_la_guardia_estricta_y_falla_cerrado(self):
        _p, _c, _l, caso, _chat = self.conversando()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)   # suelta el turno
        Caso = self.por_el_mcp(self.agente)
        Caso._za_enviar(caso.id, texto_n(2), None, self.agente)
        self.assertNotIn('modo', self.guardia.call_args.kwargs)
        self.assertEqual(self.guardia.call_args.kwargs['autor'], 'agente')
        self.guardia.side_effect = lambda *a, **k: SIN_GUARDIA
        antes = len(self.envios())
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            Caso._za_enviar(caso.id, texto_n(3), None, self.agente)
        self.assertEqual(len(self.envios()), antes)

    def test_la_llave_a_mano_no_se_fabrica_por_rpc(self):
        """El contexto lo manda quien llama: una llave booleana no vale (solo el objeto que pone ``za_enviar``)."""
        _p, _c, _l, caso, _chat = self.conversando()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        Caso = self.por_el_mcp(self.agente).with_context(dcasa_za_a_mano=True)
        self.guardia.side_effect = lambda *a, **k: SIN_GUARDIA
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            Caso._za_enviar(caso.id, texto_n(2), None, self.agente)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestYaComproSeLeContesta(FrenosCase):

    def ya_compro(self):
        return patch.object(type(self.env['res.partner']), '_dcasa_conv_ya_compro', return_value=True)

    def test_si_el_cliente_escribio_la_persona_le_contesta_aunque_ya_haya_comprado(self):
        _p, _c, _l, caso, _chat = self.conversando()
        with self.ya_compro():
            se_puede, por_que, _cuando = caso._estado_de_contacto()[caso.id]
            self.assertTrue(se_puede, por_que)
            r = self.Caso.with_user(self.persona).za_enviar(caso.id, texto_n(2))
        self.assertTrue(r['enviado'])

    def test_sin_que_el_cliente_escriba_la_zona_no_le_hace_seguimiento(self):
        _partner, _c, _l, caso = self.cliente_de_la_zona('Ya Compro Sin Escribir', '61012591')
        with self.ya_compro():
            se_puede, por_que, _cuando = caso._estado_de_contacto()[caso.id]
            self.assertFalse(se_puede)
            self.assertIn('compr', por_que)
            with self.assertRaisesRegex(UserError, 'compr'):
                self.Caso.with_user(self.persona).za_enviar(caso.id, SALUDO)

    def test_un_agente_no_le_contesta_a_quien_ya_compro(self):
        _p, _c, _l, caso, _chat = self.conversando()
        self.Caso.with_user(self.persona).za_devolver_al_asistente(caso.id)
        antes = len(self.envios())
        with self.ya_compro(), self.assertRaisesRegex(UserError, 'compr'):
            self.por_el_mcp(self.agente)._za_enviar(caso.id, texto_n(2), None, self.agente)
        self.assertEqual(len(self.envios()), antes)
