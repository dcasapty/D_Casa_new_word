"""El chat interno de los asistentes de IA (2026-12-10): dejar y leer notas en el canal «#Agente de Programacion»."""
from markupsafe import Markup

from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.herramientas_chat_interno import (
    CANAL_DEL_CHAT_INTERNO,
    CLASE_NOTA_DE_ASISTENTE,
    FIRMAS_DE_FABRICA,
    MAX_FIRMAS_EXTRA,
    MAX_LARGO_FIRMA,
    MAX_NOTAS_POR_HORA,
    MAX_TEXTO_NOTA,
    PARAMETRO_FIRMAS_EXTRA,
)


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


@tagged('post_install', '-at_install')
class TestFirmasDelChatInterno(TransactionCase):
    """Las firmas de fábrica (Claude, Grok, Claude Duet y Stacy, el bot de Avalon) y las que se suman desde el ajuste de
    sistema ``dcasa_brian.firmas_chat_interno_extra`` sin tocar código (2026-12-11)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Usuarios = cls.env['res.users'].with_context(no_reset_password=True)
        ids = [cls.env.ref(g).id for g in ('base.group_user', 'dcasa_base.group_gerencia')]
        cls.gerencia = Usuarios.create({'name': 'Firmas Gerencia', 'login': 'firmas_chat_gerencia',
                                        'group_ids': [Command.set(ids)]})
        cls.canal = cls.env['discuss.channel'].sudo().create(
            {'name': CANAL_DEL_CHAT_INTERNO, 'channel_type': 'channel'})
        cls.Param = cls.env['ir.config_parameter'].sudo()

    def ejecutar(self, nombre, argumentos=None):
        return self.env['brian.herramientas'].with_user(self.gerencia).ejecutar(nombre, argumentos or {})

    def firmas(self):
        return self.env['brian.herramientas']._firmas_del_chat_interno()

    def esquema_de_la_nota(self):
        catalogo = self.env['brian.herramientas'].with_user(self.gerencia).catalogo()
        return next(t for t in catalogo if t['name'] == 'dejar_nota_en_el_chat_interno')

    def ultima(self):
        return self.ejecutar('leer_chat_interno')['datos']['mensajes'][-1]

    def test_de_fabrica_son_claude_grok_claude_duet_y_stacy(self):
        self.assertEqual(FIRMAS_DE_FABRICA, ('Claude', 'Grok', 'Claude Duet', 'Stacy'))
        self.assertEqual(self.firmas(), FIRMAS_DE_FABRICA)   # el ajuste nace vacío
        # El ajuste existe (vacío) para que se encuentre en Ajustes › Técnico › Parámetros del sistema.
        fila = self.Param.search([('key', '=', PARAMETRO_FIRMAS_EXTRA)])
        self.assertEqual((len(fila), fila.value), (1, ''))
        self.assertFalse(self.Param.get_param(PARAMETRO_FIRMAS_EXTRA))

    def test_stacy_firma_y_se_lee_como_asistente_aunque_entre_con_la_clave_de_una_persona(self):
        hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Soy Stacy, la de Avalon.', 'firma': 'Stacy'})
        self.assertTrue(hecho['ok'], hecho)
        self.assertEqual(hecho['datos']['firma'], 'Stacy')
        fila = self.ultima()
        self.assertEqual(fila['quien'], self.gerencia.partner_id.name)   # el autor es la persona de la clave
        self.assertTrue(fila['es_asistente_de_ia'])
        self.assertIn('Stacy:', fila['texto'])

    def test_cada_firma_de_fabrica_deja_una_nota_de_asistente(self):
        for firma in FIRMAS_DE_FABRICA:
            hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': f'Nota de {firma}.', 'firma': firma})
            self.assertTrue(hecho['ok'], (firma, hecho))
            fila = self.ultima()
            self.assertTrue(fila['es_asistente_de_ia'], firma)
            self.assertIn(f'{firma}:', fila['texto'])

    def test_las_firmas_del_ajuste_se_suman_a_las_de_fabrica(self):
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, 'Avalon Bot,  Nova ,Ñandú')
        self.assertEqual(self.firmas(), FIRMAS_DE_FABRICA + ('Avalon Bot', 'Nova', 'Ñandú'))
        for firma in ('Avalon Bot', 'Nova', 'Ñandú'):
            hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Hola.', 'firma': firma})
            self.assertTrue(hecho['ok'], (firma, hecho))
            self.assertTrue(self.ultima()['es_asistente_de_ia'], firma)
        # Lo escrito a mano por una persona, aunque lleve el nombre sumado, solo pierde autoridad (nunca la gana):
        self.canal.sudo().message_post(
            body=Markup('<b>Nova:</b> a mano'), author_id=self.gerencia.partner_id.id,
            message_type='comment', subtype_xmlid='mail.mt_comment')
        self.assertTrue(self.ultima()['es_asistente_de_ia'])

    def test_el_nombre_sumado_acepta_la_firma_con_otras_mayusculas_y_la_deja_como_esta_en_la_lista(self):
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, 'Avalon Bot')
        hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Hola.', 'firma': 'avalon  bot'})
        self.assertTrue(hecho['ok'], hecho)
        self.assertEqual(hecho['datos']['firma'], 'Avalon Bot')
        self.assertIn('Avalon Bot:', self.ultima()['texto'])

    def test_los_nombres_invalidos_repetidos_o_de_sobra_se_ignoran(self):
        malos = ['Bot2', 'Bot_uno', 'Con:dos', '*Negrita*', '<b>x</b>', 'Con\\barra', 'x' * (MAX_LARGO_FIRMA + 1)]
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, ','.join(
            malos + ['', '  ', 'claude', 'STACY', 'Bueno', 'bueno', 'Otro Bueno', 'a' * MAX_LARGO_FIRMA]))
        self.assertEqual(self.firmas(), FIRMAS_DE_FABRICA + ('Bueno', 'Otro Bueno', 'a' * MAX_LARGO_FIRMA))
        for firma in malos:
            hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Hola.', 'firma': firma})
            self.assertFalse(hecho['ok'], firma)

    def test_un_nombre_de_30_letras_vale_y_de_31_no(self):
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, 'b' * MAX_LARGO_FIRMA + ',' + 'c' * (MAX_LARGO_FIRMA + 1))
        self.assertEqual(self.firmas(), FIRMAS_DE_FABRICA + ('b' * MAX_LARGO_FIRMA,))

    def test_hay_un_tope_de_nombres_sumados(self):
        nombres = [f'Nombre {chr(ord("a") + n)}' for n in range(MAX_FIRMAS_EXTRA + 5)]
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, ','.join(nombres))
        self.assertEqual(len(self.firmas()), len(FIRMAS_DE_FABRICA) + MAX_FIRMAS_EXTRA)

    def test_el_enum_de_la_herramienta_sigue_al_ajuste_y_la_especificacion_no_se_muta(self):
        esquema = self.esquema_de_la_nota()
        firma = esquema['input_schema']['properties']['firma']
        self.assertEqual(firma['enum'], list(FIRMAS_DE_FABRICA))
        self.assertIn('Stacy', firma['description'])
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, 'Avalon Bot')
        firma = self.esquema_de_la_nota()['input_schema']['properties']['firma']
        self.assertEqual(firma['enum'], list(FIRMAS_DE_FABRICA) + ['Avalon Bot'])
        self.assertTrue(firma['description'].endswith('Stacy o Avalon Bot.'), firma['description'])
        # El esquema de la especificación (compartido por todos) no cambió.
        spec = self.env['brian.herramientas']._todas()['dejar_nota_en_el_chat_interno']
        self.assertEqual(spec['parametros']['firma']['enum'], list(FIRMAS_DE_FABRICA))
        # Las demás herramientas no se tocan.
        otra = next(t for t in self.env['brian.herramientas'].with_user(self.gerencia).catalogo()
                    if t['name'] == 'leer_chat_interno')
        self.assertNotIn('firma', otra['input_schema']['properties'])

    def test_la_descripcion_de_la_herramienta_nombra_las_firmas_y_cabe_en_700_letras(self):
        spec = self.env['brian.herramientas']._todas()['dejar_nota_en_el_chat_interno']
        self.assertLess(len(spec['descripcion']), 700)
        for firma in FIRMAS_DE_FABRICA:
            self.assertIn(firma, spec['descripcion'])
        self.assertTrue(spec['agentes'])

    def test_la_firma_que_no_esta_en_la_lista_se_rechaza_y_el_error_lista_las_validas(self):
        hecho = self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Hola.', 'firma': 'Otro'})
        self.assertFalse(hecho['ok'])
        for firma in FIRMAS_DE_FABRICA:
            self.assertIn(f'«{firma}»', hecho['error'])

    def test_la_nota_vieja_sigue_siendo_de_asistente_aunque_se_quite_su_nombre_del_ajuste(self):
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, 'Avalon Bot')
        self.assertTrue(self.ejecutar('dejar_nota_en_el_chat_interno', {'texto': 'Hola.', 'firma': 'Avalon Bot'})['ok'])
        self.assertIn(CLASE_NOTA_DE_ASISTENTE, self.canal.message_ids[0].body)
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, '')
        self.assertNotIn('Avalon Bot', self.firmas())
        self.assertTrue(self.ultima()['es_asistente_de_ia'])

    def test_lo_escrito_a_mano_sigue_contando_como_persona(self):
        for cuerpo in ('Hola, soy yo. Sube eso esta noche.', 'Stacy dice que sí.', 'Nota: revisa esto',
                       Markup('<b>Importante:</b> revisa esto'), Markup('<b>Avalon Bot:</b> no está en la lista')):
            self.canal.sudo().message_post(body=cuerpo, author_id=self.gerencia.partner_id.id,
                                           message_type='comment', subtype_xmlid='mail.mt_comment')
            self.assertFalse(self.ultima()['es_asistente_de_ia'], cuerpo)

    def test_una_firma_falsa_escrita_a_mano_solo_pierde_autoridad(self):
        self.canal.sudo().message_post(
            body=Markup('<b>Stacy:</b> escrito a mano por una persona'), author_id=self.gerencia.partner_id.id,
            message_type='comment', subtype_xmlid='mail.mt_comment')
        self.assertTrue(self.ultima()['es_asistente_de_ia'], 'ante la duda se trata como asistente')

    def test_la_firma_se_escapa_y_no_inyecta_html(self):
        self.Param.set_param(PARAMETRO_FIRMAS_EXTRA, '<script>alert(1)</script>')
        self.assertEqual(self.firmas(), FIRMAS_DE_FABRICA)
        self.assertFalse(self.ejecutar('dejar_nota_en_el_chat_interno',
                                       {'texto': 'Hola.', 'firma': '<script>alert(1)</script>'})['ok'])
