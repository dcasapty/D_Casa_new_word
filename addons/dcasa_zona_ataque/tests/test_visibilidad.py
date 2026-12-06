"""La vendedora que tenía al cliente no se entera de la Zona: su chat queda congelado y nada de lo posterior se le
ve."""
from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import AHORA, ZaCase

ANTES = 'Hola, quiero una cama queen'
DESPUES_OFICIAL = 'Sigo interesado en la cama'
DESPUES_ZONA = 'Buenos días, soy Hillary de D\'CASA. ¿Pudiste ver la cama?'
RESPUESTA_QR = 'Sí, me interesa por aquí'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElChatCongelado(ZaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerente_admin = new_test_user(
            cls.env, login='za_admin_gerencia', name='Admin Gerencia',
            groups='base.group_user,base.group_system,sales_team.group_sale_manager')

    def preparar(self):
        """Un cliente con un mensaje de antes del pase, el pase, y después: el cliente por el oficial, la Zona por el
        QR y la respuesta del cliente por el QR."""
        partner, conv, lead = self.cliente('Cliente Congelado', '61008001', horas=30)
        self.del_cliente(conv, ANTES, minutos=-1800)
        caso = self.pasar(partner, conv, lead)
        self.Caso.with_user(self.persona).za_enviar(caso.id, DESPUES_ZONA)
        chat = caso.conversacion_id
        self.del_cliente(chat, RESPUESTA_QR, minutos=6)
        self.del_cliente(conv, DESPUES_OFICIAL, minutos=7)
        self.env.invalidate_all()
        return partner, conv, lead, caso, chat

    def textos(self, conv, usuario):
        """Lo que dice cada mensaje que ve ``usuario`` (sin la frase de «BAJA» que el primer mensaje trae al final)."""
        return [m.texto.split('\n\nSi prefieres')[0] for m in self.mensajes_de(conv, usuario)]

    def test_la_vendedora_ve_su_chat_hasta_el_dia_del_pase_y_nada_de_lo_posterior(self):
        _p, conv, _l, _caso, chat = self.preparar()
        self.assertEqual(self.textos(conv, self.vendedora), [ANTES])
        # La persona de la Zona, Gerencia y la administración lo ven todo
        for usuario in (self.persona, self.gerente, self.gerente_admin):
            self.assertEqual(self.textos(conv, usuario), [ANTES, DESPUES_OFICIAL], usuario.name)

    def test_el_chat_del_qr_de_la_zona_la_vendedora_no_lo_ve(self):
        _p, conv, _l, caso, chat = self.preparar()
        self.assertFalse(self.Conversacion.with_user(self.vendedora).search([('id', '=', chat.id)]))
        self.assertFalse(self.Mensaje.with_user(self.vendedora).search([('conversacion_id', '=', chat.id)]))
        with self.assertRaises(AccessError):
            chat.with_user(self.vendedora).read(['estado'])
        for usuario in (self.persona, self.gerente, self.gerente_admin):
            self.assertEqual(self.Conversacion.with_user(usuario).search([('id', '=', chat.id)]), chat, usuario.name)
            self.assertEqual(self.textos(chat, usuario)[-2:], [DESPUES_ZONA, RESPUESTA_QR], usuario.name)

    def test_el_chat_en_la_bandeja_de_la_vendedora_parece_apagado(self):
        _p, conv, _l, _caso, chat = self.preparar()
        hilo = self.Conversacion.with_user(self.vendedora).hilo(conv.id)
        resumen = hilo['conversacion']
        self.assertTrue(resumen['congelada'])
        self.assertEqual((resumen['estado'], resumen['bot_atiende'], resumen['necesita_atencion'], resumen['sin_leer']),
                         ('cerrada', False, False, 0))
        self.assertEqual(resumen['ultimo_mensaje']['texto'], ANTES)
        self.assertEqual([m['texto'] for m in hilo['mensajes'] if m['tipo'] == 'mensaje'], [ANTES])
        self.assertEqual([m['tipo'] for m in hilo['mensajes']], ['mensaje'],
                         'ni siquiera los avisos del sistema de la Zona')
        lista = self.Conversacion.with_user(self.vendedora).lista()
        ids = [c['id'] for c in lista['conversaciones']]
        self.assertIn(conv.id, ids)
        self.assertNotIn(chat.id, ids)
        self.assertEqual(lista['sin_leer_total'], 0)
        # Para la persona de la Zona el mismo chat se ve vivo
        hilo_persona = self.Conversacion.with_user(self.persona).hilo(conv.id)
        self.assertNotIn('congelada', hilo_persona['conversacion'])
        self.assertEqual([m['texto'] for m in hilo_persona['mensajes'] if m['tipo'] == 'mensaje'],
                         [ANTES, DESPUES_OFICIAL])

    def test_el_chat_html_del_formulario_tampoco_lo_deja_ver(self):
        _p, conv, _l, _caso, _chat = self.preparar()
        self.assertNotIn(DESPUES_OFICIAL, conv.with_user(self.vendedora).chat_html)
        self.assertIn(ANTES, conv.with_user(self.vendedora).chat_html)
        self.env.invalidate_all()
        self.assertIn(DESPUES_OFICIAL, conv.with_user(self.persona).chat_html)

    def test_lo_escondido_no_se_copia_a_la_ficha_del_cliente(self):
        partner, _conv, _l, _caso, _chat = self.preparar()
        cuerpos = ' '.join(partner.message_ids.mapped('body'))
        self.assertIn(ANTES, cuerpos)
        for texto in (DESPUES_OFICIAL, DESPUES_ZONA, RESPUESTA_QR):
            self.assertNotIn(texto, cuerpos, 'el chatter de la ficha lo lee cualquier vendedora')

    def test_la_vendedora_no_ve_el_caso_ni_su_marca_en_la_oportunidad(self):
        partner, conv, lead, caso, chat = self.preparar()
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).search([])
        with self.assertRaises(AccessError):
            lead.with_user(self.vendedora).read(['dcasa_za_caso_id'])
        self.assertEqual(lead.with_user(self.persona).dcasa_za_caso_id, caso)
        self.assertNotIn('dcasa_za_caso_id', self.env['sale.order'].with_user(self.vendedora).fields_get())

    def test_ni_las_notas_internas_de_la_zona_las_ve_la_vendedora(self):
        _p, conv, _l, caso, chat = self.preparar()
        nota = self.Mensaje._crear_interno(conv, 'nota', 'Nota de la Zona: ofrécele el combo', self.persona)
        self.assertTrue(nota.dcasa_za_oculto)
        self.assertNotIn('Nota de la Zona', ' '.join(
            self.Mensaje.with_user(self.vendedora).search([('conversacion_id', '=', conv.id)]).mapped('texto')))

    def test_la_vendedora_no_cambia_el_chat_mientras_el_caso_esta_abierto(self):
        _p, conv, _l, caso, chat = self.preparar()
        with self.assertRaises(AccessError):
            conv.with_user(self.vendedora).write({'asignada_a': self.vendedora.id})
        with self.assertRaises(AccessError):
            conv.with_user(self.vendedora).unlink()
        # La persona sí (es de la Zona) y Gerencia también
        conv.with_user(self.gerente).write({'asignada_a': self.gerente.id})

    def test_cerrado_el_caso_el_chat_oficial_vuelve_a_ser_de_la_vendedora_pero_lo_escondido_sigue_escondido(self):
        _p, conv, _l, caso, chat = self.preparar()
        caso._terminar('perdido', motivo='no_le_interesa')
        conv.with_user(self.vendedora).write({'asignada_a': self.vendedora.id})
        self.assertEqual(self.textos(conv, self.vendedora), [ANTES], 'lo de antes sigue sin verse')
        # lo nuevo (ya sin caso abierto) sí se ve
        self.del_cliente(conv, 'Hola de nuevo, ya lo pensé', minutos=30)
        self.assertEqual(self.textos(conv, self.vendedora), [ANTES, 'Hola de nuevo, ya lo pensé'])
        self.assertFalse(self.Conversacion.with_user(self.vendedora).search([('id', '=', chat.id)]),
                         'el chat del QR de la Zona nunca lo ve')

    def test_la_vendedora_de_la_entrega_ve_el_chat_del_qr_para_coordinar(self):
        _p, _conv, _l, caso, chat = self.preparar()
        caso._terminar('cerrado', tipo='venta')
        caso.entrega_id = self.vendedora2
        self.assertEqual(self.textos(chat, self.vendedora2)[-2:], [DESPUES_ZONA, RESPUESTA_QR])
        self.assertFalse(self.textos(chat, self.vendedora))

    def test_la_persona_sale_del_reparto_de_las_vendedoras(self):
        vendedoras = self.env['dcasa.reparto']._vendedoras()
        self.assertIn(self.vendedora, vendedoras)
        self.assertNotIn(self.persona, vendedoras)
        self.assertNotIn(self.agente, vendedoras)

    def test_la_sofia_de_la_vendedora_no_trae_lo_de_la_cola_de_ataque(self):
        partner, conv, _l = self.cliente('De Ataque', '61008002', horas=30, estado='humano', autor='cliente')
        self.revisar()
        ataque = self.Propuesta.sudo().search([('cola', '=', 'ataque'), ('estado', '=', 'pendiente')])
        self.assertTrue(ataque)
        self.assertFalse(self.Propuesta.with_user(self.vendedora).search([('cola', '=', 'ataque')]))
        self.assertTrue(self.Propuesta.with_user(self.persona).search([('cola', '=', 'ataque')]))
        self.assertTrue(self.Propuesta.with_user(self.gerente).search([('cola', '=', 'ataque')]))
