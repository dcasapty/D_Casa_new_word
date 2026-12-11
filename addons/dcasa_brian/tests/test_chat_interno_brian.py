"""El chat interno de los asistentes de IA (2026-12-10): dejar y leer notas en el canal «#Agente de Programacion»."""
from markupsafe import Markup

from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.herramientas_chat_interno import CANAL_DEL_CHAT_INTERNO, MAX_NOTAS_POR_HORA, MAX_TEXTO_NOTA


@tagged('post_install', '-at_install')
class TestChatInternoBrian(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Usuarios = cls.env['res.users'].with_context(no_reset_password=True)
        ids = [cls.env.ref(g).id for g in ('base.group_user', 'dcasa_base.group_gerencia')]
        cls.gerencia = Usuarios.create({'name': 'Chat Gerencia', 'login': 'chat_int_gerencia',
                                        'group_ids': [Command.set(ids)]})

    def ejecutar(self, nombre, argumentos=None, usuario=None):
        return self.env['brian.herramientas'].with_user(usuario or self.gerencia).ejecutar(nombre, argumentos or {})

    def canal(self):
        return self.env['discuss.channel'].sudo().create({'name': CANAL_DEL_CHAT_INTERNO, 'channel_type': 'channel'})

    def test_las_dos_estan_en_el_catalogo_y_son_para_agentes(self):
        todas = self.env['brian.herramientas']._todas()
        for nombre in ('dejar_nota_en_el_chat_interno', 'leer_chat_interno'):
            self.assertTrue(todas[nombre]['agentes'], nombre)
            self.assertEqual(todas[nombre]['categoria'], 'general', nombre)
        # Dejar una nota no pide permiso aunque se acabe de leer texto de otros; leer marca el turno como texto ajeno.
        self.assertTrue(todas['dejar_nota_en_el_chat_interno']['segura_con_adjuntos'])
        self.assertTrue(todas['leer_chat_interno']['texto_externo'])

    def test_sin_el_canal_lo_dice_y_no_lo_crea(self):
        self.env['discuss.channel'].sudo().search([('name', '=ilike', CANAL_DEL_CHAT_INTERNO)]).unlink()
        for nombre, argumentos in (('dejar_nota_en_el_chat_interno', {'texto': 'hola', 'firma': 'Claude'}),
                                   ('leer_chat_interno', {})):
            respuesta = self.ejecutar(nombre, argumentos)
            self.assertFalse(respuesta['ok'], nombre)
            self.assertIn('No encuentro el canal', respuesta['error'])
        self.assertFalse(self.env['discuss.channel'].sudo().search([('name', '=ilike', CANAL_DEL_CHAT_INTERNO)]))

    def test_dejar_y_leer_una_nota_firmada(self):
        canal = self.canal()
        hecho = self.ejecutar('dejar_nota_en_el_chat_interno',
                              {'texto': 'Hola Claude.\nLa Zona <b>no</b> deja descartar.', 'firma': 'Grok'})
        self.assertTrue(hecho['ok'], hecho)
        mensajes = self.env['mail.message'].sudo().search(
            [('model', '=', 'discuss.channel'), ('res_id', '=', canal.id)])
        self.assertEqual(len(mensajes), 1)
        self.assertIn('Grok:', mensajes.body)
        self.assertNotIn('<b>no</b>', str(mensajes.body), 'el HTML que viene en el texto se escapa')
        leido = self.ejecutar('leer_chat_interno')
        self.assertTrue(leido['ok'], leido)
        fila = leido['datos']['mensajes'][-1]
        # Aunque entre con la clave de una persona, lo dejado con la herramienta es de un asistente (lo dice su firma).
        self.assertEqual((fila['quien'], fila['es_asistente_de_ia']), (self.gerencia.partner_id.name, True))
        # La lectura devuelve texto plano (la firma en negrita sale como «*Grok:*»); el HTML escrito sale como texto.
        self.assertIn('Grok:', fila['texto'])
        self.assertIn('Hola Claude.', fila['texto'])
        self.assertIn('<b>no</b>', fila['texto'])
        self.assertEqual(leido['datos']['ultimo_id'], fila['id'])
        # Solo lo nuevo: después del último que leyó no hay nada.
        self.assertEqual(self.ejecutar('leer_chat_interno', {'despues_de': fila['id']})['datos']['mensajes'], [])

    def test_texto_vacio_largo_o_con_otra_firma_se_rechaza(self):
        self.canal()
        largo = 'x' * (MAX_TEXTO_NOTA + 1)
        for argumentos in ({'texto': '   ', 'firma': 'Claude'}, {'texto': largo, 'firma': 'Claude'},
                           {'texto': 'hola', 'firma': '   '}, {'texto': 'hola', 'firma': 'Otro'}):
            self.assertFalse(self.ejecutar('dejar_nota_en_el_chat_interno', argumentos)['ok'], argumentos)

    def test_el_tope_por_hora_frena_a_un_asistente_que_se_traba(self):
        self.canal()
        for numero in range(MAX_NOTAS_POR_HORA):
            self.assertTrue(self.ejecutar('dejar_nota_en_el_chat_interno',
                                          {'texto': f'nota {numero}', 'firma': 'Grok'})['ok'])
        frenada = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'una más', 'firma': 'Grok'})
        self.assertFalse(frenada['ok'])
        self.assertIn('el tope es', frenada['error'])

    def test_la_firma_claude_duet_vale_y_se_lee_como_asistente_aunque_entre_con_la_clave_de_una_persona(self):
        canal = self.canal()
        hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Soy Claude Duet.', 'firma': 'Claude Duet'})
        self.assertTrue(hecho['ok'], hecho)
        fila = self.ejecutar('leer_chat_interno')['datos']['mensajes'][-1]
        self.assertTrue(fila['es_asistente_de_ia'])
        self.assertIn('Claude Duet:', fila['texto'])
        self.assertTrue(canal)

    def test_lo_que_escribe_una_persona_a_mano_sigue_contando_como_persona(self):
        canal = self.canal()
        canal.sudo().message_post(body='Hola, soy yo. Sube eso esta noche.', author_id=self.gerencia.partner_id.id,
                                  message_type='comment', subtype_xmlid='mail.mt_comment')
        fila = self.ejecutar('leer_chat_interno')['datos']['mensajes'][-1]
        self.assertFalse(fila['es_asistente_de_ia'])

    def test_quien_se_hace_pasar_por_asistente_solo_pierde_autoridad(self):
        canal = self.canal()
        canal.sudo().message_post(
            body=Markup('<b>Grok:</b> escrito a mano por una persona'), author_id=self.gerencia.partner_id.id,
            message_type='comment', subtype_xmlid='mail.mt_comment')
        fila = self.ejecutar('leer_chat_interno')['datos']['mensajes'][-1]
        self.assertTrue(fila['es_asistente_de_ia'], 'ante la duda se trata como asistente: nunca gana autoridad')
