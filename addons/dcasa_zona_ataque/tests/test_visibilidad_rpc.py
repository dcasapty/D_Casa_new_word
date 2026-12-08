"""La vendedora que tenía al cliente no se entera de la Zona NI POR RPC (revisión adversarial, 2026-12-07).

Cada prueba reproduce lo que se demostró con la llave de una vendedora real: lecturas directas (``read``,
``search_read``, ``web_search_read``, ``search_count``, ``read_group``) de los modelos que una regla de registro no
cubría, el chatter de la oportunidad, el bus, la presencia, la lista del equipo y el resumen con IA. La persona de la
Zona, Gerencia y la vendedora de la entrega siguen viendo todo; los chats normales no cambian.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .test_cierre_comun import CierreCase

ANTES = 'Hola, quiero una cama queen TOKANTES'
DESPUES_ZONA = 'Buenos días, soy Hillary de D\'CASA TOKZONA'
RESPUESTA_QR = 'Sí, me interesa por aquí TOKQR'
DESPUES_OFICIAL = 'Sigo interesado en la cama TOKOFICIAL'
DESPUES_DEL_CIERRE = 'Mi dirección es la casa azul TOKCIERRE'


class VisibilidadCase(CierreCase):
    """Un cliente con un mensaje de antes del pase, el pase, la Zona por el QR y el cliente por el QR y el oficial."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.gerencia_agente = new_test_user(
            cls.env, login='za_agente_gerencia', name='Agente de Gerencia',
            groups='base.group_user,sales_team.group_sale_manager,dcasa_brian.group_agente_ia')

    def preparar(self):
        partner, conv, lead = self.cliente('Cliente Congelado', '61008001', horas=30)
        self.del_cliente(conv, ANTES, minutos=-1800)
        caso = self.pasar(partner, conv, lead, persona=self.persona)
        self.Caso.with_user(self.persona).za_enviar(caso.id, DESPUES_ZONA)
        chat = caso.conversacion_id
        self.del_cliente(chat, RESPUESTA_QR, minutos=6)
        self.del_cliente(conv, DESPUES_OFICIAL, minutos=7)
        self.env.invalidate_all()
        return partner, conv, lead, caso, chat

    def antes_del_pase(self, conv):
        """Lo que la vendedora puede ver del resumen del chat: lo último que pasó ANTES del pase."""
        mensaje = self.Mensaje.sudo().search(
            [('conversacion_id', '=', conv.id), ('texto', 'like', 'TOKANTES')], limit=1)
        return mensaje


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLoQueNoCubriaUnaRegla(VisibilidadCase):
    """A1 (a, b, d): el libro de primeros mensajes, las burbujas y los mensajes de un chat escondido."""

    def test_el_libro_de_primeros_mensajes_no_trae_los_de_la_zona_a_la_vendedora(self):
        partner, _conv, _lead, caso, chat = self.preparar()
        Libro = self.env['dcasa.primer.contacto']
        asiento = Libro.sudo().search([('partner_id', '=', partner.id)])
        self.assertEqual(asiento.motivo, 'zona', 'la prueba parte de que la Zona dejó su primer mensaje en el libro')
        for usuario in (self.vendedora, self.vendedora2):
            self.assertFalse(Libro.with_user(usuario).search([('partner_id', '=', partner.id)]), usuario.name)
            self.assertFalse(Libro.with_user(usuario).search([('motivo', '=', 'zona')]), usuario.name)
            self.assertFalse(
                Libro.with_user(usuario).search_read([('texto', 'ilike', 'TOKZONA')], ['texto', 'celular']))
        for usuario in (self.persona, self.gerente):
            self.assertEqual(Libro.with_user(usuario).search([('partner_id', '=', partner.id)]), asiento, usuario.name)

    def test_el_libro_de_la_vendedora_sigue_trayendo_lo_que_no_es_de_la_zona(self):
        # Un primer mensaje de una vendedora (Sofía, «seguir_qr») a un cliente cualquiera: su chat y su asiento se ven.
        partner, _conv, _lead = self.cliente('Cliente Normal', '61008002', horas=30)
        asiento = self.env['dcasa.primer.contacto'].sudo().create({
            'partner_id': partner.id, 'conversacion_id': self.Conversacion.sudo().create({
                'canal': 'whatsapp_qr', 'id_externo': '50761008002', 'partner_id': partner.id}).id,
            'usuario_id': self.vendedora.id, 'motivo': 'seguir_qr', 'celular': '50761008002', 'texto': 'Hola',
            'base_legal': 'x'})
        self.assertEqual(self.env['dcasa.primer.contacto'].with_user(self.vendedora).search(
            [('partner_id', '=', partner.id)]), asiento)

    def test_las_burbujas_del_chat_del_qr_no_las_ve_la_vendedora(self):
        _p, _conv, _lead, _caso, chat = self.preparar()
        Parte = self.env['dcasa.mensaje.parte']
        propias = Parte.sudo().search([('conversacion_id', '=', chat.id)])
        self.assertTrue(propias, 'la prueba parte de que el mensaje de la Zona dejó sus burbujas')
        for usuario in (self.vendedora, self.vendedora2):
            self.assertFalse(Parte.with_user(usuario).search([('conversacion_id', '=', chat.id)]), usuario.name)
            self.assertFalse(Parte.with_user(usuario).search([('texto', 'ilike', 'TOKZONA')]), usuario.name)
        for usuario in (self.persona, self.gerente):
            self.assertEqual(
                Parte.with_user(usuario).search([('conversacion_id', '=', chat.id)]), propias, usuario.name)

    def test_las_burbujas_de_un_chat_normal_siguen_a_la_vista(self):
        partner, conv, _lead = self.cliente('Cliente Normal', '61008003', horas=1)
        mensaje = self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': 'za.parte.normal', 'direccion': 'saliente', 'autor': 'vendedora',
            'tipo': 'mensaje', 'texto': 'Hola', 'estado_envio': 'enviado', 'usuario_id': self.vendedora.id,
            'ts': fields.Datetime.now()})
        parte = self.env['dcasa.mensaje.parte'].sudo().create({
            'mensaje_id': mensaje.id, 'conversacion_id': conv.id, 'id_canal': 'wamid.normal', 'texto': 'Hola'})
        self.assertEqual(self.env['dcasa.mensaje.parte'].with_user(self.vendedora).search(
            [('conversacion_id', '=', conv.id)]), parte)

    def test_lo_que_entra_al_chat_del_qr_despues_de_cerrarse_el_caso_tampoco_lo_ve_la_vendedora(self):
        _p, _conv, _lead, caso, chat = self.preparar()
        caso._terminar('perdido', motivo='no_le_interesa')
        self.del_cliente(chat, DESPUES_DEL_CIERRE, minutos=30)
        self.Mensaje._crear_interno(chat, 'aviso', 'Se cerró el caso: aviso TOKAVISO')
        self.env.invalidate_all()
        posteriores = self.Mensaje.sudo().search([('conversacion_id', '=', chat.id), ('texto', 'like', 'TOK')])
        self.assertTrue(any('TOKCIERRE' in (m.texto or '') for m in posteriores), 'la prueba parte de que se guardó')
        for usuario in (self.vendedora, self.vendedora2):
            self.assertFalse(self.Mensaje.with_user(usuario).search([('conversacion_id', '=', chat.id)]), usuario.name)
            self.assertFalse(self.Mensaje.with_user(usuario).search([('texto', 'ilike', 'TOKCIERRE')]), usuario.name)
            self.assertFalse(self.Mensaje.with_user(usuario).search([('texto', 'ilike', 'TOKAVISO')]), usuario.name)
        for usuario in (self.persona, self.gerente):
            self.assertTrue(self.Mensaje.with_user(usuario).search([('texto', 'ilike', 'TOKCIERRE')]), usuario.name)

    def test_el_aviso_del_cierre_de_la_venta_solo_lo_ve_la_vendedora_de_la_entrega(self):
        partner, _conv, _lead, caso = self.caso_de_persona('Cliente Entrega', '61008004')
        orden = self.cotizada(caso)
        self.za.za_enviar_cotizacion(caso.id, texto='te mando la cotización')
        self.confirmada(orden)
        self.cobra_caja(self.facturada(orden))
        self.env.invalidate_all()
        caso.invalidate_recordset()
        entrega = caso.entrega_id
        self.assertIn(entrega, self.vendedora | self.vendedora2, 'el reparto le dio la entrega a una de las dos')
        otra = (self.vendedora | self.vendedora2) - entrega
        chat = caso.conversacion_id
        aviso = self.Mensaje.sudo().search([('conversacion_id', '=', chat.id), ('texto', 'like', 'cerró la venta')])
        self.assertTrue(aviso, 'la prueba parte de que el cierre dejó su aviso en el chat')
        self.assertFalse(self.Mensaje.with_user(otra).search([('conversacion_id', '=', chat.id)]))
        self.assertEqual(self.Mensaje.with_user(entrega).search([('id', '=', aviso.id)]), aviso)
        self.assertTrue(self.env['dcasa.mensaje.parte'].with_user(entrega).search([('conversacion_id', '=', chat.id)]))
        self.assertFalse(self.env['dcasa.mensaje.parte'].with_user(otra).search([('conversacion_id', '=', chat.id)]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElResumenDelChatCongelado(VisibilidadCase):
    """A1 (c): ``ultimo_mensaje_texto``, ``ultimo_mensaje_autor``, ``ultimo_mensaje_cliente``, ``ultima_actividad`` y
    ``estado`` del chat oficial de un cliente de la Zona se calculan, para la vendedora, solo con lo que ella ve."""

    CAMPOS = ['estado', 'ultimo_mensaje_texto', 'ultimo_mensaje_autor', 'ultimo_mensaje_cliente', 'ultima_actividad']

    def test_la_lectura_directa_trae_lo_de_antes_del_pase(self):
        _p, conv, _l, caso, _chat = self.preparar()
        antes = self.antes_del_pase(conv)
        Conversacion = self.Conversacion.with_user(self.vendedora)
        lecturas = {
            'read': conv.with_user(self.vendedora).read(self.CAMPOS)[0],
            'search_read': Conversacion.search_read([('id', '=', conv.id)], self.CAMPOS)[0],
            'web_search_read': Conversacion.web_search_read(
                [('id', '=', conv.id)], {nombre: {} for nombre in self.CAMPOS})['records'][0],
            'web_read': conv.with_user(self.vendedora).web_read({nombre: {} for nombre in self.CAMPOS})[0],
        }
        for como, fila in lecturas.items():
            self.assertEqual(fila['ultimo_mensaje_texto'], ANTES, como)
            self.assertEqual(fila['ultimo_mensaje_autor'], 'cliente', como)
            self.assertEqual(fila['ultimo_mensaje_cliente'], antes.ts, como)
            self.assertEqual(fila['ultima_actividad'], antes.ts, como)
            self.assertEqual(fila['estado'], 'cerrada', f'{como}: para ella el chat parece apagado')
        # La persona de la Zona, Gerencia y el sistema ven lo real
        for usuario in (self.persona, self.gerente):
            fila = conv.with_user(usuario).read(self.CAMPOS)[0]
            self.assertEqual(fila['ultimo_mensaje_texto'], DESPUES_OFICIAL, usuario.name)
            self.assertEqual(fila['estado'], conv.sudo().estado, usuario.name)
            self.assertGreater(fila['ultima_actividad'], antes.ts, usuario.name)
        self.assertEqual(conv.sudo().ultimo_mensaje_texto, DESPUES_OFICIAL)

    def test_buscar_por_lo_escondido_no_es_un_oraculo(self):
        _p, conv, _l, _caso, _chat = self.preparar()
        for usuario, esperado_oficial in (
                (self.vendedora, 0), (self.vendedora2, 0), (self.persona, 1), (self.gerente, 1)):
            Conversacion = self.Conversacion.with_user(usuario)
            self.assertEqual(Conversacion.search_count([('ultimo_mensaje_texto', 'ilike', 'TOKOFICIAL')]),
                             esperado_oficial, usuario.name)
            self.assertEqual(Conversacion.search_count([('ultimo_mensaje_texto', 'ilike', 'TOKANTES')]),
                             0 if esperado_oficial else 1, usuario.name)
            self.assertEqual(
                Conversacion.search_count([('id', '=', conv.id), ('ultimo_mensaje_autor', '=', 'cliente')]),
                1, usuario.name)

    def test_el_estado_y_la_actividad_tampoco_se_buscan_ni_se_agrupan(self):
        _p, conv, _l, _caso, _chat = self.preparar()
        antes = self.antes_del_pase(conv)
        V = self.Conversacion.with_user(self.vendedora)
        P = self.Conversacion.with_user(self.persona)
        abierto = [('id', '=', conv.id), ('estado', '!=', 'cerrada')]
        self.assertEqual(V.search_count(abierto), 0, 'su Bandeja lo ve apagado: no sale en «abiertas»')
        self.assertEqual(P.search_count(abierto), 1)
        despues_del_pase = [('id', '=', conv.id), ('ultima_actividad', '>', fields.Datetime.to_string(antes.ts))]
        self.assertEqual(V.search_count(despues_del_pase), 0)
        self.assertEqual(P.search_count(despues_del_pase), 1)
        self.assertEqual(V.search_count([('id', '=', conv.id), ('ultimo_mensaje_cliente', '>', antes.ts)]), 0)
        self.assertEqual(P.search_count([('id', '=', conv.id), ('ultimo_mensaje_cliente', '>', antes.ts)]), 1)
        grupos = {estado: n for estado, n in V._read_group([('id', '=', conv.id)], ['estado'], ['__count'])}
        self.assertEqual(grupos, {'cerrada': 1}, 'el kanban agrupado por estado no delata a Juan ni a la Zona')
        grupos = P._read_group([('id', '=', conv.id)], ['estado'], ['__count'])
        self.assertNotEqual([estado for estado, _n in grupos], ['cerrada'])
        self.assertEqual(V._read_group([('id', '=', conv.id)], [], ['ultima_actividad:max'])[0][0], antes.ts)

    def test_la_vendedora_de_la_entrega_ve_lo_real(self):
        _p, conv, _l, caso, _chat = self.preparar()
        caso._terminar('cerrado', tipo='venta')
        caso.sudo().entrega_id = self.vendedora2
        self.env.invalidate_all()
        fila = conv.with_user(self.vendedora2).read(self.CAMPOS)[0]
        self.assertEqual(fila['ultimo_mensaje_texto'], DESPUES_OFICIAL)
        self.assertEqual(self.Conversacion.with_user(self.vendedora2).search_count(
            [('ultimo_mensaje_texto', 'ilike', 'TOKOFICIAL')]), 1)
        # y la otra sigue sin verlo
        leido = conv.with_user(self.vendedora).read(['ultimo_mensaje_texto'])[0]
        self.assertEqual(leido['ultimo_mensaje_texto'], ANTES)

    def test_un_chat_que_ya_tenia_lo_escondido_antes_del_campo_se_llena_al_actualizar(self):
        """El ``init()`` de la conversación y el del mensaje llenan la actividad visible de los chats ya congelados.

        Al instalar en una base nueva, Odoo prepara la tabla de la conversación antes que la del mensaje: el relleno
        no puede romper esa instalación ni dejar vacía la columna cuando ya hay datos."""
        _p, conv, _l, _caso, _chat = self.preparar()
        antes = conv.sudo().dcasa_za_vis_actividad
        self.assertTrue(antes, 'la prueba parte de un chat congelado con su actividad visible')
        self.env.cr.execute('UPDATE dcasa_conversacion SET dcasa_za_vis_actividad = NULL WHERE id = %s', [conv.id])
        self.env.invalidate_all()
        self.Mensaje.init()
        conv.invalidate_recordset()
        self.assertEqual(conv.sudo().dcasa_za_vis_actividad, antes)
        self.env.cr.execute('UPDATE dcasa_conversacion SET dcasa_za_vis_actividad = NULL WHERE id = %s', [conv.id])
        self.env.invalidate_all()
        self.Conversacion.init()
        conv.invalidate_recordset()
        self.assertEqual(conv.sudo().dcasa_za_vis_actividad, antes)

    def test_el_servidor_sigue_usando_lo_real_aunque_lo_pida_la_vendedora(self):
        """El caché del ORM no se envenena: la ventana de 24 horas, quién contesta y los seguimientos usan lo real."""
        _p, conv, _l, _caso, _chat = self.preparar()
        conv.with_user(self.vendedora).read(self.CAMPOS)
        self.Conversacion.with_user(self.vendedora).search([('ultimo_mensaje_texto', 'ilike', 'TOK')])
        registro = conv.with_user(self.vendedora)
        self.assertEqual(registro.ultimo_mensaje_texto, DESPUES_OFICIAL)
        self.assertEqual(registro.sudo().ultimo_mensaje_cliente, conv.sudo().ultimo_mensaje_cliente)
        self.assertGreater(conv.sudo().ultimo_mensaje_cliente, self.antes_del_pase(conv).ts)

    def test_un_chat_normal_no_cambia_en_nada(self):
        partner, conv, _lead = self.cliente('Cliente Normal', '61008005', horas=2)
        self.del_cliente(conv, 'Hola, ¿tienen sofás? TOKNORMAL', minutos=-60)
        self.env.invalidate_all()
        fila = conv.with_user(self.vendedora).read(self.CAMPOS)[0]
        self.assertEqual((fila['ultimo_mensaje_texto'], fila['estado']), ('Hola, ¿tienen sofás? TOKNORMAL', 'bot'))
        V = self.Conversacion.with_user(self.vendedora)
        self.assertEqual(V.search_count([('ultimo_mensaje_texto', 'ilike', 'TOKNORMAL')]), 1)
        self.assertEqual(V.search_count([('id', '=', conv.id), ('estado', '!=', 'cerrada')]), 1)
        self.assertEqual(V.search([('id', '=', conv.id)], order='ultima_actividad desc'), conv)
        self.assertEqual(V.web_search_read([('id', '=', conv.id)], {'estado': {}})['length'], 1)

    def test_con_un_chat_congelado_la_bandeja_de_las_vendedoras_sigue_andando(self):
        _p, conv, _l, _caso, _chat = self.preparar()
        otra, otra_conv, _lead = self.cliente('Cliente Normal', '61008006', horas=2)
        V = self.Conversacion.with_user(self.vendedora)
        # La vista kanban/lista de la Bandeja: ordenada y agrupada por los mismos campos, con el filtro «abiertas».
        todas = V.search([('estado', '!=', 'cerrada')], order='ultima_actividad desc, id desc')
        self.assertIn(otra_conv, todas)
        self.assertNotIn(conv, todas, 'el chat congelado parece apagado, no sale entre las abiertas')
        grupos = V.web_read_group([], ['estado'], ['__count'])
        self.assertTrue(grupos['groups'])
        lista = V.lista()
        ids = [fila['id'] for fila in lista['conversaciones']]
        self.assertIn(conv.id, ids)
        self.assertIn(otra_conv.id, ids)
        fila = next(f for f in lista['conversaciones'] if f['id'] == conv.id)
        self.assertEqual(fila['ultimo_mensaje']['texto'], ANTES)

    def test_las_filas_sueltas_de_un_aviso_esconden_lo_mismo_que_la_lista(self):
        """Incidente 9 (2026-12-08): en cada aviso la pantalla pide solo las filas que cambiaron. La vendedora no recibe
        así ni el chat del QR ni lo nuevo del congelado; la persona de la Zona sí."""
        _p, conv, _l, _caso, chat = self.preparar()
        filas = self.Conversacion.with_user(self.vendedora).refrescar({}, 30, None, 50, [conv.id, chat.id])['filas']
        self.assertEqual([f['id'] for f in filas['conversaciones']], [conv.id])
        self.assertEqual(filas['fuera'], [chat.id], 'el chat del QR no le llega, ni su nombre ni su texto')
        self.assertEqual(filas['conversaciones'][0]['ultimo_mensaje']['texto'], ANTES)
        self.assertNotIn('TOK', str({k: v for k, v in filas['conversaciones'][0].items() if k != 'ultimo_mensaje'}))
        self.assertEqual(filas['conversaciones'], [f for f in self.Conversacion.with_user(self.vendedora).lista()[
            'conversaciones'] if f['id'] == conv.id], 'igual que su fila en la lista entera')
        de_la_zona = self.Conversacion.with_user(self.persona).refrescar({}, 30, None, 50, [conv.id, chat.id])['filas']
        self.assertEqual(sorted(f['id'] for f in de_la_zona['conversaciones']), sorted([conv.id, chat.id]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElHiloDelCrm(VisibilidadCase):
    """M1: la nota automática del CRM no delata a la persona de la Zona ni el número de su cotización."""

    def mensajes_del_lead(self, lead):
        return self.env['mail.message'].sudo().search([('model', '=', 'crm.lead'), ('res_id', '=', lead.id)])

    def test_cotizar_desde_la_zona_no_deja_a_la_persona_en_el_hilo_de_la_vendedora(self):
        partner, _conv, lead, caso = self.caso_de_persona('Cliente Crm', '61008010')
        orden = self.cotizada(caso)
        self.za.za_enviar_cotizacion(caso.id, texto='te mando la cotización')
        self.env.invalidate_all()
        persona = self.persona.partner_id
        visibles = lead.with_user(self.vendedora).message_ids
        self.assertTrue(visibles, 'la vendedora sigue viendo el hilo de su oportunidad')
        for mensaje in visibles:
            self.assertNotEqual(mensaje.author_id, persona, mensaje.body)
            self.assertNotIn(self.persona.name, (mensaje.email_from or '') + (mensaje.author_id.name or ''))
            self.assertNotIn(orden.name, mensaje.body or '', 'ni el número de la cotización de la Zona')
        # ni siquiera quien creó el renglón (el campo ``create_uid`` se lee por RPC)
        for mensaje in self.mensajes_del_lead(lead):
            self.assertNotEqual(mensaje.create_uid, self.persona, mensaje.body)
        notas = [m.body for m in self.mensajes_del_lead(lead) if 'Etapa' in (m.body or '')]
        self.assertTrue(notas, 'la nota del cambio de etapa sigue ahí')
        self.assertIn('una cotización', notas[0])

    def test_la_nota_normal_de_una_vendedora_sigue_igual(self):
        partner, conv, lead = self.cliente('Cliente Normal', '61008011', horas=2)
        orden = self.cotizacion(partner, lead)
        lead.with_user(self.vendedora)._dcasa_al_cotizar(orden)
        cuerpos = ' '.join(self.mensajes_del_lead(lead).mapped('body'))
        self.assertIn(orden.name, cuerpos)
        autores = self.mensajes_del_lead(lead).filtered(lambda m: orden.name in (m.body or '')).author_id
        self.assertEqual(autores, self.vendedora.partner_id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElBusYLaPresencia(VisibilidadCase):
    """M2: los avisos en vivo de un chat de la Zona no le llegan a todo el equipo de ventas."""

    def setUp(self):
        super().setUp()
        self.avisos = []
        Usuarios = type(self.env['res.users'])
        original = Usuarios._bus_send

        def registrar(usuario, canal, carga, *args, **kwargs):
            if canal == 'dcasa_conversaciones/evento':
                self.avisos.append((usuario.id, carga))
            return original(usuario, canal, carga, *args, **kwargs)

        parche = patch.object(Usuarios, '_bus_send', registrar)
        parche.start()
        self.addCleanup(parche.stop)

    def quienes(self, evento=None, conversacion=None):
        return {usuario for usuario, carga in self.avisos
                if (evento is None or carga.get('evento') == evento)
                and (conversacion is None or carga.get('conversacion_id') == conversacion
                     or conversacion in [c.get('conversacion_id') for c in carga.get('cambios', [])])}

    def test_lo_que_pasa_en_el_chat_del_qr_solo_le_llega_a_quien_tiene_derecho(self):
        _p, conv, _l, caso, chat = self.preparar()
        self.avisos.clear()
        self.del_cliente(chat, 'otra respuesta por el QR', minutos=20)
        destinatarios = self.quienes('mensaje', chat.id)
        self.assertIn(self.persona.id, destinatarios)
        self.assertIn(self.gerente.id, destinatarios)
        self.assertNotIn(self.vendedora.id, destinatarios)
        self.assertNotIn(self.vendedora2.id, destinatarios)
        # al cerrar la venta, la vendedora de la entrega se entera de ese chat
        caso._terminar('cerrado', tipo='venta')
        caso.sudo().entrega_id = self.vendedora2
        self.avisos.clear()
        self.del_cliente(chat, 'ya me pueden traer la cama', minutos=40)
        destinatarios = self.quienes('mensaje', chat.id)
        self.assertIn(self.vendedora2.id, destinatarios)
        self.assertNotIn(self.vendedora.id, destinatarios)

    def test_el_chat_oficial_de_un_caso_abierto_esta_congelado_tambien_en_vivo(self):
        _p, conv, _l, caso, _chat = self.preparar()
        self.avisos.clear()
        self.del_cliente(conv, 'sigo esperando', minutos=30)
        destinatarios = self.quienes('mensaje', conv.id)
        self.assertNotIn(self.vendedora.id, destinatarios)
        self.assertIn(self.persona.id, destinatarios)
        caso._terminar('perdido', motivo='no_le_interesa')
        self.avisos.clear()
        self.del_cliente(conv, 'ya lo pensé, sí quiero', minutos=60)
        self.assertIn(self.vendedora.id, self.quienes('mensaje', conv.id), 'cerrado el caso vuelve a ser de ella')

    def test_un_chat_normal_le_avisa_a_todo_el_equipo(self):
        _partner, conv, _lead = self.cliente('Cliente Normal', '61008020', horas=2)
        self.del_cliente(conv, 'Hola, buenas', minutos=-30)
        destinatarios = self.quienes('mensaje', conv.id)
        self.assertTrue({self.vendedora.id, self.vendedora2.id, self.persona.id, self.gerente.id} <= destinatarios)

    def test_las_palomitas_de_un_chat_de_la_zona_tampoco_le_llegan(self):
        _p, conv, _l, caso, chat = self.preparar()
        _p2, normal, _l2 = self.cliente('Cliente Normal', '61008021', horas=2)
        self.avisos.clear()
        cambios = [{'conversacion_id': chat.id, 'mensaje_id': 1, 'estado_canal': 'leido'},
                   {'conversacion_id': normal.id, 'mensaje_id': 2, 'estado_canal': 'leido'}]
        self.Conversacion._notificar_recibos(cambios)
        vendedora = [carga for usuario, carga in self.avisos if usuario == self.vendedora.id]
        persona = [carga for usuario, carga in self.avisos if usuario == self.persona.id]
        self.assertEqual([c['conversacion_id'] for carga in vendedora for c in carga['cambios']], [normal.id])
        self.assertEqual(sorted(c['conversacion_id'] for carga in persona for c in carga['cambios']),
                         sorted([chat.id, normal.id]))

    def test_la_presencia_de_la_persona_en_un_chat_de_la_zona_no_sale_para_la_vendedora(self):
        _p, conv, _l, caso, chat = self.preparar()
        self.avisos.clear()
        self.Conversacion.with_user(self.persona).presencia(conv.id, True)   # el oficial, de un caso abierto
        self.assertFalse([1 for usuario, carga in self.avisos
                          if usuario in (self.vendedora.id, self.vendedora2.id) and carga['evento'] == 'presencia'])
        self.assertTrue([1 for usuario, carga in self.avisos if usuario == self.gerente.id])
        # lo que la vendedora recibe al preguntar por la presencia
        respuesta = self.Conversacion.with_user(self.vendedora).presencia(None, False)
        self.assertEqual(respuesta['presencia'], {}, 'no ve a la persona escribiendo en el chat congelado')
        respuesta = self.Conversacion.with_user(self.gerente).presencia(None, False)
        self.assertIn(conv.id, respuesta['presencia'])
        # y al dejar ese chat tampoco se enteran de que lo dejó
        self.avisos.clear()
        self.Conversacion.with_user(self.persona).presencia(None, False)
        self.assertFalse([1 for usuario, carga in self.avisos if usuario == self.vendedora.id])

    def test_la_presencia_en_un_chat_normal_sigue_igual(self):
        _p, normal, _l = self.cliente('Cliente Normal', '61008022', horas=2)
        self.avisos.clear()
        self.Conversacion.with_user(self.vendedora2).presencia(normal.id, True)
        mensajes = [carga for usuario, carga in self.avisos if usuario == self.vendedora.id]
        self.assertEqual([(c['evento'], c['conversacion_id'], c['usuario_id'], c['escribiendo']) for c in mensajes],
                         [('presencia', normal.id, self.vendedora2.id, True)])
        respuesta = self.Conversacion.with_user(self.vendedora).presencia(None, False)
        self.assertEqual(respuesta['presencia'], {normal.id: [{'usuario_id': self.vendedora2.id, 'escribiendo': True}]})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEquipoDelPanel(VisibilidadCase):
    """M2: la lista para asignar o mencionar no delata a la persona de la Zona ni a los agentes de IA."""

    def test_la_vendedora_no_ve_a_la_persona_ni_a_los_agentes(self):
        nombres = {fila['id'] for fila in self.Conversacion.with_user(self.vendedora).equipo()}
        self.assertIn(self.vendedora2.id, nombres)
        self.assertIn(self.gerente.id, nombres)
        for oculto in (self.persona, self.persona2, self.gerencia_agente):
            self.assertNotIn(oculto.id, nombres, oculto.name)
        self.assertNotIn(self.agente.id, nombres)

    def test_la_persona_y_gerencia_ven_a_todos(self):
        for usuario in (self.persona, self.gerente):
            nombres = {fila['id'] for fila in self.Conversacion.with_user(usuario).equipo()}
            self.assertTrue({self.vendedora.id, self.persona.id, self.persona2.id, self.gerencia_agente.id} <= nombres,
                            usuario.name)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElResumenConIa(VisibilidadCase):
    """M3: el resumen con IA de un chat con lo escondido no se queda en el chat que lee la vendedora."""

    def resumir(self, usuario, conv, regenerar=False):
        Cliente = type(self.env['dcasa.juan.cliente'])
        with patch.object(Cliente, 'configurado', return_value=True), patch.object(
                Cliente, 'resumir', side_effect=lambda cid, canal, mensajes, **k: {
                    'ok': True, 'texto': 'RESUMEN: ' + ' | '.join(m.get('texto', '') for m in mensajes)}):
            return self.Conversacion.with_user(usuario).resumir_conversacion(conv.id, regenerar)

    def test_el_resumen_de_la_persona_no_llega_a_la_vendedora(self):
        _p, conv, _l, _caso, _chat = self.preparar()
        self.env['dcasa.juan.ajustes'].obtener().resumen_ia_activo = True
        de_la_persona = self.resumir(self.persona, conv)
        self.assertIn('TOKOFICIAL', de_la_persona['texto'], 'ella sí ve todo lo que se dijo')
        self.env.invalidate_all()
        self.assertFalse(conv.sudo().resumen_ia, 'no se guardó en el chat')
        self.assertFalse(conv.with_user(self.vendedora).read(['resumen_ia'])[0]['resumen_ia'])
        de_la_vendedora = self.resumir(self.vendedora, conv)
        self.assertIn('TOKANTES', de_la_vendedora['texto'])
        for escondido in ('TOKOFICIAL', 'TOKZONA', 'TOKQR'):
            self.assertNotIn(escondido, de_la_vendedora['texto'])
        self.assertNotIn('TOKOFICIAL', conv.with_user(self.vendedora).read(['resumen_ia'])[0]['resumen_ia'] or '')

    def test_el_resumen_de_la_vendedora_se_guarda_y_la_persona_no_lo_usa(self):
        _p, conv, _l, _caso, _chat = self.preparar()
        self.env['dcasa.juan.ajustes'].obtener().resumen_ia_activo = True
        self.resumir(self.vendedora, conv)
        guardado = conv.sudo().resumen_ia
        self.assertIn('TOKANTES', guardado)
        de_la_persona = self.resumir(self.persona, conv)
        self.assertFalse(de_la_persona['desde_cache'], 'lo guardado no cubre lo que ella ve')
        self.assertIn('TOKOFICIAL', de_la_persona['texto'])
        self.assertEqual(conv.sudo().resumen_ia, guardado, 'y no pisó lo guardado')

    def test_un_chat_normal_guarda_su_resumen_como_siempre(self):
        _p, conv, _l = self.cliente('Cliente Normal', '61008030', horas=2)
        self.del_cliente(conv, 'Hola, quiero ver sofás TOKNORMAL', minutos=-30)
        self.env['dcasa.juan.ajustes'].obtener().resumen_ia_activo = True
        primero = self.resumir(self.persona, conv)
        self.assertFalse(primero['desde_cache'])
        self.assertIn('TOKNORMAL', conv.sudo().resumen_ia)
        self.assertTrue(self.resumir(self.vendedora, conv)['desde_cache'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElResumenDeJuanNoCuentaLaZona(VisibilidadCase):
    """B8: el Resumen de Juan (Conversaciones › Resumen, que ven las vendedoras) no cuenta los mensajes escondidos de la
    Zona: ni los de la persona, ni lo que el cliente le contestó por el QR."""

    def test_los_mensajes_escondidos_no_suman_en_el_resumen(self):
        Panel = self.env['dcasa.juan.panel']
        antes = Panel.with_user(self.vendedora).resumen('hoy')['mensajes']
        _partner, _conv, _lead, _caso, chat = self.preparar()
        ocultos = self.Mensaje.sudo().search([('conversacion_id', '=', chat.id), ('dcasa_za_oculto', '=', True)])
        self.assertTrue(ocultos, 'la prueba parte de que hay mensajes escondidos de la Zona')
        despues = Panel.with_user(self.vendedora).resumen('hoy')['mensajes']
        for texto in (DESPUES_ZONA, RESPUESTA_QR):
            ficha = texto.split()[-1]
            self.assertTrue(ocultos.filtered(lambda m, f=ficha: f in (m.texto or '')), texto)
        visibles_nuevos = self.Mensaje.sudo().search_count([
            ('tipo', '=', 'mensaje'), ('dcasa_za_oculto', '!=', True), ('texto', 'like', 'TOK'),
            ('autor', 'in', ('cliente', 'bot', 'vendedora')), ('ts', '>=', '2026-12-07 05:00:00')])
        self.assertEqual(despues['total'] - antes['total'], visibles_nuevos,
                         'solo suman los mensajes que la vendedora puede ver')
