"""«Asignar en bloque», los ACUMULADOS (pedido del dueño, 2026-12-20): las oportunidades abiertas que nadie sigue van
al destino; quien tiene vendedora se queda con ella y lo demás se cuenta con su porqué. Aquí el destino es una
vendedora (la Zona y la persona de la Zona se prueban en ``dcasa_zona_ataque``)."""
import json
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_sofia.models import bloque as B
from odoo.addons.dcasa_sofia.models.ajustes import PARAM_BLOQUE_IA
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .test_sofia import SofiaCase

ACUM = ['acumulados']


@tagged('post_install', '-at_install')
class TestSofiaBloqueAcumulados(SofiaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.elegida = new_test_user(cls.env, login='acum_elegida', name='Ana Elegida Acumulados',
                                    groups='base.group_user,sales_team.group_sale_salesman')
        cls.env['ir.config_parameter'].sudo().set_param(B.PARAM_TRABAJO, '')

    def acum(self, usuario=None, **kw):
        kw.setdefault('destino', self.elegida.name)
        return self.Sofia.with_user(usuario or self.gerente)._asignar_en_bloque(tipos=ACUM, **kw)

    def motivos(self, datos):
        return datos['no_se_pudo_decidir']['por_motivo']

    def huerfano(self, nombre, telefono, **kw):
        return self.cliente(nombre, telefono, **kw)

    # ------------------------------------------------------------------
    # Simular y aplicar
    # ------------------------------------------------------------------

    def test_simular_cuenta_todo_y_no_cambia_nada_y_aplicar_hace_lo_mismo(self):
        base = self.acum()
        _p, _c, suelto = self.huerfano('Acum Suelto', '+507 6300-0001')
        _p2, _c2, con_chat = self.huerfano('Acum Con Chat', '+507 6300-0002', estado='humano',
                                           asignada=self.vendedora2)
        partner3, _c3, callado = self.huerfano('Acum Callado', '+507 6300-0003')
        partner3.dcasa_no_contactar = True
        simulado = self.acum()
        self.assertIn('simulacion', simulado['modo'])
        self.assertTrue(simulado['mensaje'].startswith('Haría (acumulados)'))
        self.assertEqual(simulado['revisadas'], base['revisadas'] + 3, 'total encontrado')
        self.assertEqual(simulado['sin_vendedora']['a_la_vendedora_elegida'],
                         base['sin_vendedora']['a_la_vendedora_elegida'] + 1)
        self.assertEqual(simulado['con_su_vendedora']['por_vendedora'].get(self.vendedora2.name), 1)
        self.assertEqual(self.motivos(simulado).get('Pidió que no lo contacten.'), 1)
        self.assertIn(suelto.id, [m['oportunidad'] for m in simulado['muestra']])
        self.assertFalse(suelto.user_id or con_chat.user_id or callado.user_id, 'simular no cambia nada')
        hecho = self.acum(aplicar=True)
        self.assertTrue(hecho['mensaje'].startswith('Hice (acumulados)'))
        self.assertEqual(suelto.user_id, self.elegida)
        self.assertFalse(con_chat.user_id, 'la que tiene vendedora se queda como está')
        self.assertFalse(callado.user_id)
        for clave in ('revisadas', 'con_su_vendedora', 'sin_vendedora'):
            self.assertEqual(simulado[clave], hecho[clave], clave)
        self.assertTrue(suelto.message_ids.filtered(lambda m: 'acumulados' in (m.body or '')))
        # Ya tiene vendedora: una segunda vuelta no la vuelve a tocar.
        otra = self.acum()
        self.assertEqual(otra['sin_vendedora']['a_la_vendedora_elegida'],
                         base['sin_vendedora']['a_la_vendedora_elegida'])
        self.assertEqual(otra['con_su_vendedora']['por_vendedora'].get(self.elegida.name), 1)

    def test_no_entra_de_fabrica_ni_mezclado_con_los_otros_tipos(self):
        _p, _c, lead = self.huerfano('Acum De Fábrica', '+507 6300-0004')
        self.Sofia.with_user(self.gerente)._asignar_en_bloque(aplicar=True, destino=self.elegida.name)
        self.assertFalse(lead.user_id, 'los tres tipos de Sofía no tocan a los acumulados')
        with self.assertRaises(UserError):
            self.Sofia.with_user(self.gerente)._asignar_en_bloque(tipos=['asignar', 'acumulados'])

    def test_el_chat_con_una_persona_que_nadie_atiende_queda_con_la_elegida(self):
        _p, conv, lead = self.huerfano('Acum Chat Humano', '+507 6300-0005', estado='humano')
        _p2, conv2, _lead2 = self.huerfano('Acum Chat Juan', '+507 6300-0006')
        self.acum(aplicar=True)
        self.assertEqual((lead.user_id, conv.asignada_a), (self.elegida, self.elegida))
        self.assertFalse(conv2.asignada_a, 'el chat que lleva Juan no se toca')

    # ------------------------------------------------------------------
    # Quien tiene vendedora se queda con ella
    # ------------------------------------------------------------------

    def test_con_vendedora_en_el_chat_la_cotizacion_o_la_oportunidad_no_se_toca(self):
        _p, _c, del_chat = self.huerfano('Acum Del Chat', '+507 6300-0010', estado='humano', asignada=self.vendedora)
        partner2, _c2, de_cotizacion = self.huerfano('Acum De Cotización', '+507 6300-0011')
        self.env['sale.order'].create({'partner_id': partner2.id, 'user_id': self.vendedora2.id})
        _p3, _c3, de_oportunidad = self.huerfano('Acum De Oportunidad', '+507 6300-0012', vendedora=self.vendedora2)
        datos = self.acum(aplicar=True)
        self.assertEqual(datos['con_su_vendedora']['por_vendedora'],
                         {self.vendedora2.name: 2, self.vendedora.name: 1})
        self.assertEqual((del_chat.user_id, de_cotizacion.user_id, de_oportunidad.user_id),
                         (self.env['res.users'], self.env['res.users'], self.vendedora2))

    def test_juan_o_un_usuario_archivado_no_cuentan_como_vendedora(self):
        juan = self.env.ref('dcasa_conversaciones.user_juan')
        _p, _c, de_juan = self.huerfano('Acum De Juan', '+507 6300-0013', vendedora=juan)
        vieja = new_test_user(self.env, login='acum_vieja', name='Vieja Vendedora',
                              groups='base.group_user,sales_team.group_sale_salesman')
        _p2, _c2, de_vieja = self.huerfano('Acum De La Que Se Fue', '+507 6300-0014', vendedora=vieja)
        vieja.active = False
        self.acum(aplicar=True)
        self.assertEqual((de_juan.user_id, de_vieja.user_id), (self.elegida, self.elegida))

    # ------------------------------------------------------------------
    # Lo que no se toca, con su porqué
    # ------------------------------------------------------------------

    def test_del_equipo_no_contactar_ya_compro_y_sin_celular(self):
        _p, _c, equipo = self.huerfano('Acum Equipo', '+507 6300-0020')
        equipo.partner_id = self.vendedora2.partner_id
        equipo.dcasa_conversacion_ids.partner_id = self.vendedora2.partner_id
        partner2, _c2, callado = self.huerfano('Acum No Contactar', '+507 6300-0021')
        partner2.dcasa_no_contactar = True
        partner3, _c3, compro = self.huerfano('Acum Ya Compró', '+507 6300-0022')
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': partner3.id, 'invoice_date': fields.Date.today(),
            'invoice_line_ids': [(0, 0, {'product_id': self.producto.id, 'quantity': 1, 'price_unit': 100.0})]})
        factura.action_post()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create(
                {'payment_date': factura.invoice_date})._create_payments()
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        partner4 = self.Partner.create({'name': 'Acum Sin Celular'})
        conv4 = self.Conversacion.create({'canal': 'messenger', 'id_externo': 'psid-acum-4',
                                          'partner_id': partner4.id, 'estado': 'bot'})
        sin_celular = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': 'Messenger: sofá', 'type': 'opportunity', 'partner_id': partner4.id, 'user_id': False})
        conv4.oportunidad_id = sin_celular
        datos = self.acum(aplicar=True)
        for lead in (equipo, callado, compro, sin_celular):
            self.assertFalse(lead.user_id, lead.name)
        motivos = self.motivos(datos)
        for motivo in ('Es alguien del equipo, no un cliente.', 'Pidió que no lo contacten.',
                       'Ya compró (tiene una venta pagada).', 'No tiene celular.'):
            self.assertEqual(motivos.get(motivo), 1, motivo)
        caso = next(c for c in datos['no_se_pudo_decidir']['casos'] if c['oportunidad'] == compro.id)
        self.assertEqual(caso['por_que'], 'Ya compró (tiene una venta pagada).')

    def test_repetidos_por_celular_va_una_sola_la_mas_nueva(self):
        partner, _c, vieja = self.huerfano('Acum Repetido Viejo', '+507 6300-0030')
        # El mismo cliente con otra oportunidad por el WhatsApp oficial (su ficha, sin celular: lo dice su chat).
        otra_ficha = self.Partner.create({'name': 'Acum Repetido Nuevo'})
        conv2 = self.Conversacion.create({'canal': 'whatsapp_cloud', 'id_externo': '50763000030',
                                          'partner_id': otra_ficha.id, 'estado': 'bot'})
        nueva = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': 'WhatsApp (API oficial): cama', 'type': 'opportunity', 'partner_id': otra_ficha.id,
            'user_id': False})
        conv2.oportunidad_id = nueva
        self.assertNotEqual(partner, otra_ficha, 'dos fichas, el mismo celular')
        # Y el celular que ya tiene vendedora en otra oportunidad tampoco entra dos veces.
        partner3, _c3, _con_vendedora = self.huerfano('Acum Con Vendedora', '+507 6300-0031',
                                                      vendedora=self.vendedora)
        conv4 = self.Conversacion.create({'canal': 'whatsapp_cloud', 'id_externo': '50763000031',
                                          'partner_id': partner3.id, 'estado': 'bot'})
        su_otra = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': 'WhatsApp (API oficial): sofá', 'type': 'opportunity', 'partner_id': partner3.id,
            'user_id': False})
        conv4.oportunidad_id = su_otra
        datos = self.acum(aplicar=True)
        self.assertEqual((nueva.user_id, vieja.user_id), (self.elegida, self.env['res.users']))
        self.assertFalse(su_otra.user_id)
        motivos = self.motivos(datos)
        self.assertEqual(motivos.get('Repetido: el mismo celular en otra oportunidad (va una sola).'), 1)
        self.assertEqual(motivos.get('Repetido: ese celular ya tiene vendedora en otra oportunidad.'), 1)

    def test_las_cerradas_y_las_que_no_nacieron_de_una_conversacion_no_son_acumulados(self):
        base = self.acum()['revisadas']
        _p, _c, perdida = self.huerfano('Acum Perdida', '+507 6300-0040')
        perdida.action_set_lost()
        partner = self.Partner.create({'name': 'Acum Sin Chat', 'phone': '+507 6300-0041'})
        sin_chat = self.env['crm.lead'].create({'name': 'A mano', 'type': 'opportunity', 'partner_id': partner.id,
                                                'user_id': False})
        datos = self.acum(aplicar=True)
        self.assertEqual(datos['revisadas'], base)
        self.assertFalse(perdida.user_id or sin_chat.user_id)

    def test_dias_sin_movimiento(self):
        _p, _c, reciente = self.huerfano('Acum Reciente', '+507 6300-0050', horas_sin_escribir=5)
        _p2, conv2, viejo = self.huerfano('Acum Viejo', '+507 6300-0051', horas_sin_escribir=24 * 40)
        simulado = self.acum(dias_sin_movimiento=30)
        self.assertEqual(self.motivos(simulado).get('Tuvo movimiento en los últimos 30 días.'), 1)
        self.acum(aplicar=True, dias_sin_movimiento=30)
        self.assertEqual((viejo.user_id, reciente.user_id), (self.elegida, self.env['res.users']))
        for malo in (0, -3, 'diez', True):
            with self.assertRaises(UserError):
                self.acum(dias_sin_movimiento=malo)

    # ------------------------------------------------------------------
    # Lotes, límite y cron
    # ------------------------------------------------------------------

    def test_por_lotes_lo_que_no_cabe_sigue_en_segundo_plano_y_se_retoma(self):
        leads = [self.huerfano(f'Acum Lote {i}', f'+507 6300-01{i:02d}')[2] for i in range(5)]
        with patch.object(B, 'LOTE', 2):
            limitado = self.acum(limite=3)
            self.assertEqual((limitado['sin_vendedora']['a_la_vendedora_elegida'], limitado['quedan']), (3, 2))
            datos = self.acum(aplicar=True)
            self.assertEqual((datos['sin_vendedora']['a_la_vendedora_elegida'], datos['quedan']), (2, 3))
            self.assertIn('en_segundo_plano', datos)
            self.assertEqual([bool(lead.user_id) for lead in leads], [False, False, False, True, True],
                             'las más nuevas primero')
            with self.assertRaises(UserError):   # una sola a la vez
                self.acum(aplicar=True)
            # Una oportunidad nueva después de aplicar no entra en esta.
            _p, _c, nueva = self.huerfano('Acum Después', '+507 6300-0199')
            # El cron trabaja un lote, lo «interrumpen» y sigue donde quedó.
            self.assertTrue(self.Sofia.sudo()._cron_asignar_en_bloque(segundos=0))
            self.assertEqual(sum(1 for lead in leads if lead.user_id), 2, 'sin tiempo no avanza, pero no pierde nada')
            trabajo = json.loads(self.env['ir.config_parameter'].sudo().get_param(B.PARAM_TRABAJO))
            self.assertEqual((trabajo['tipos'], trabajo['quedan'], trabajo.get('terminado')), (ACUM, 3, None))
            self.assertIn('en_segundo_plano', self.acum())
            self.assertTrue(self.Sofia.sudo()._cron_asignar_en_bloque())
        self.assertTrue(all(lead.user_id == self.elegida for lead in leads))
        self.assertFalse(nueva.user_id)
        trabajo = json.loads(self.env['ir.config_parameter'].sudo().get_param(B.PARAM_TRABAJO))
        self.assertTrue(trabajo['terminado'])
        self.assertEqual(trabajo['resumen']['a_la_elegida'], 5)
        self.assertFalse(self.Sofia.sudo()._cron_asignar_en_bloque(), 'terminado: no hace nada')
        self.assertIn('ultimo_trabajo', self.acum())

    def test_con_limite_van_solo_esos_y_los_demas_quedan(self):
        leads = [self.huerfano(f'Acum Tope {i}', f'+507 6300-02{i:02d}')[2] for i in range(4)]
        with patch.object(B, 'LOTE', 2):
            datos = self.acum(aplicar=True, limite=3)
            self.assertEqual(datos['quedan'], 1)
            self.assertTrue(self.Sofia.sudo()._cron_asignar_en_bloque())
        self.assertEqual([bool(lead.user_id) for lead in leads], [False, True, True, True])
        self.assertTrue(json.loads(self.env['ir.config_parameter'].sudo().get_param(B.PARAM_TRABAJO))['terminado'])

    def test_una_que_falla_no_frena_a_las_demas(self):
        _p, _c, mala = self.huerfano('Acum Falla', '+507 6300-0060')
        _p2, _c2, buena = self.huerfano('Acum Sigue', '+507 6300-0061')
        original = type(self.Sofia)._acum_aplicar_una

        def aplicar_una(sofia, lead_id, ctx):
            if lead_id == mala.id:
                mala.sudo().name = 'a medias'
                raise RuntimeError('boom')
            return original(sofia, lead_id, ctx)

        with patch.object(type(self.Sofia), '_acum_aplicar_una', aplicar_una), \
                mute_logger('odoo.addons.dcasa_sofia.models.bloque_acumulados'):
            datos = self.acum(aplicar=True)
        self.assertEqual(datos['errores'], 1)
        self.assertEqual(buena.user_id, self.elegida)
        self.assertFalse(mala.user_id)
        self.assertNotEqual(mala.name, 'a medias', 'lo de la que falló se deshizo')

    def test_la_simulacion_no_consulta_por_registro(self):
        """Para miles de oportunidades: las consultas no crecen con la cantidad."""
        self.huerfano('Acum Cuenta 0', '+507 6300-0300')
        self.acum()   # calienta cachés
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        self.acum()
        con_una = self.env.cr.sql_log_count - antes
        for i in range(1, 25):
            self.huerfano(f'Acum Cuenta {i}', f'+507 6300-03{i:02d}')
        self.env.flush_all()
        self.env.invalidate_all()
        antes = self.env.cr.sql_log_count
        self.acum()
        self.assertLessEqual(self.env.cr.sql_log_count - antes, con_una + 5)

    # ------------------------------------------------------------------
    # Quién puede
    # ------------------------------------------------------------------

    def test_solo_gerencia_y_el_asistente_de_ia_segun_el_interruptor_y_juan_nunca(self):
        _p, _c, lead = self.huerfano('Acum Permiso', '+507 6300-0070')
        with self.assertRaises(AccessError):
            self.acum(self.vendedora)
        juan = self.env.ref('dcasa_conversaciones.user_juan')
        for aplicar in (False, True):
            with self.assertRaises(AccessError):   # Juan nunca, tampoco con el interruptor encendido
                self.acum(juan, aplicar=aplicar)
        self.assertTrue(self.Sofia._bloque_es_juan(juan))
        with patch.object(type(juan), 'has_group', lambda *a, **k: True), self.assertRaises(AccessError):
            self.acum(juan, aplicar=True)   # ni aunque alguien le diera Gerencia
        if 'brian.agentes' not in self.env:
            return
        ia = new_test_user(self.env, login='acum_ia', name='Asistente Acumulados',
                           groups='base.group_user,sales_team.group_sale_manager,dcasa_brian.group_agente_ia')
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        self.assertTrue(ajustes.sofia_bloque_ia, 'encendido de fábrica (decisión del dueño, 2026-12-20)')
        ajustes.with_user(self.gerente).sofia_bloque_ia = False
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_param(PARAM_BLOQUE_IA), 'False')
        self.acum(ia)   # simular sí
        with self.assertRaises(AccessError):
            self.acum(ia, aplicar=True)
        self.assertFalse(lead.user_id)
        ajustes.with_user(self.gerente).sofia_bloque_ia = True
        self.acum(ia, aplicar=True)
        self.assertEqual(lead.user_id, self.elegida)
        with self.assertRaises(AccessError):   # el interruptor es de Gerencia
            ajustes.with_user(self.vendedora).sofia_bloque_ia = False
