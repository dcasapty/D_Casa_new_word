"""«Asignar en bloque» (pedido del dueño, 2026-12-20): cada cliente se queda con su vendedora; los que no tienen van a
la Zona o a la vendedora elegida; lo dudoso no se toca. Primero simula; aplicar lo aprueba una persona."""
import json
from unittest.mock import patch

from odoo.addons.dcasa_sofia.models import bloque as B
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .test_sofia import SofiaCase


@tagged('post_install', '-at_install')
class TestSofiaBloque(SofiaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.elegida = new_test_user(cls.env, login='bloque_elegida', name='Ana Elegida Bloque',
                                    groups='base.group_user,sales_team.group_sale_salesman')
        cls.env['ir.config_parameter'].sudo().set_param(B.PARAM_TRABAJO, '')

    # ------------------------------------------------------------------
    # Ayudas
    # ------------------------------------------------------------------

    def propuesta(self, tipo, lead, conv, partner=None):
        partner = partner or lead.partner_id
        clave = f'llamar:partner:{partner.id}' if tipo == 'llamar' else f'{tipo}:lead:{lead.id}'
        return self.Propuesta.sudo().create({
            'clave': clave, 'tipo': tipo, 'lead_id': lead.id, 'conversacion_id': conv.id, 'partner_id': partner.id,
            'solo_gerencia': tipo in ('asignar', 'sincronizar'), 'titulo': f'{tipo} de prueba',
            'motivo': 'Prueba del bloque.', 'datos': {'antes': lead.user_id.id or False}})

    def cotizacion(self, partner, vendedora):
        return self.env['sale.order'].create({'partner_id': partner.id, 'user_id': vendedora.id})

    def bloque(self, usuario=None, **kw):
        kw.setdefault('destino', self.elegida.name)   # la Zona se prueba aparte (y donde está instalada)
        return self.Sofia.with_user(usuario or self.gerente)._asignar_en_bloque(**kw)

    # ------------------------------------------------------------------
    # Su vendedora
    # ------------------------------------------------------------------

    def test_se_queda_con_la_que_atiende_su_conversacion(self):
        _p, conv, lead = self.cliente('Bloque Chat', '+507 6100-0001', estado='humano', asignada=self.vendedora2)
        propuesta = self.propuesta('sincronizar', lead, conv)
        datos = self.bloque(aplicar=True)
        self.assertEqual(lead.user_id, self.vendedora2)
        self.assertEqual(propuesta.estado, 'aplicada')
        self.assertIn('atiende su conversación', propuesta.resultado)
        self.assertEqual(datos['con_su_vendedora']['por_vendedora'], {self.vendedora2.name: 1})
        self.assertTrue(lead.message_ids.filtered(lambda m: 'Asignar en bloque' in (m.body or '')))

    def test_sin_chat_asignado_se_queda_con_la_de_su_ultima_cotizacion(self):
        partner, conv, lead = self.cliente('Bloque Cotiza', '+507 6100-0002', estado='humano')
        self.cotizacion(partner, self.vendedora2)
        self.cotizacion(partner, self.vendedora)   # la más reciente manda
        propuesta = self.propuesta('asignar', lead, conv)
        self.bloque(aplicar=True)
        self.assertEqual(lead.user_id, self.vendedora)
        self.assertIn('su última cotización', propuesta.resultado)
        self.assertEqual(conv.asignada_a, self.vendedora, 'el chat con una persona y sin nadie queda a su nombre')

    def test_el_chat_que_lleva_juan_no_se_toca(self):
        partner, conv, lead = self.cliente('Bloque Juan', '+507 6100-0003')
        self.cotizacion(partner, self.vendedora)
        self.propuesta('asignar', lead, conv)
        self.bloque(aplicar=True)
        self.assertEqual(lead.user_id, self.vendedora)
        self.assertFalse(conv.asignada_a)

    def test_llamarlo_la_tarea_va_a_la_de_su_oportunidad(self):
        _p, conv, lead = self.cliente('Bloque Llamar', '+507 6100-0004', vendedora=self.vendedora2)
        propuesta = self.propuesta('llamar', lead, conv)
        datos = self.bloque(aplicar=True, tipos=['llamar'])
        tarea = lead.activity_ids
        self.assertEqual(len(tarea), 1)
        self.assertEqual(tarea.user_id, self.vendedora2)
        self.assertEqual(tarea.activity_type_id, self.env.ref('mail.mail_activity_data_call'))
        self.assertEqual(propuesta.estado, 'aplicada')
        self.assertEqual(propuesta.accion, 'tarea')
        self.assertEqual(datos['con_su_vendedora']['total'], 1)

    def test_llamarlo_si_ya_habia_tarea_de_otra_se_le_pasa(self):
        _p, conv, lead = self.cliente('Bloque Llamar Dos', '+507 6100-0005', vendedora=self.vendedora2)
        lead.activity_schedule('mail.mail_activity_data_call', user_id=self.vendedora.id)
        self.propuesta('llamar', lead, conv)
        self.bloque(aplicar=True)
        self.assertEqual(lead.activity_ids.user_id, self.vendedora2)
        self.assertEqual(len(lead.activity_ids), 1, 'no se duplica')

    # ------------------------------------------------------------------
    # Los que no tienen vendedora
    # ------------------------------------------------------------------

    def test_sin_vendedora_va_a_la_vendedora_elegida(self):
        _p, conv, lead = self.cliente('Bloque Huérfano', '+507 6100-0006')
        _p2, conv2, lead2 = self.cliente('Bloque Huérfano Llamar', '+507 6100-0016')
        propuesta = self.propuesta('asignar', lead, conv)
        llamar = self.propuesta('llamar', lead2, conv2)
        datos = self.bloque(aplicar=True, destino='Ana Elegida Bloque')
        self.assertEqual(lead.user_id, self.elegida)
        self.assertEqual(lead2.user_id, self.elegida)
        self.assertEqual(lead2.activity_ids.user_id, self.elegida)
        self.assertEqual((propuesta.estado, llamar.estado), ('aplicada', 'aplicada'))
        self.assertEqual(datos['sin_vendedora'], {'destino': self.elegida.name, 'a_la_zona': 0,
                                                  'a_la_vendedora_elegida': 2})
        # Por su número de usuario también.
        _p3, conv3, lead3 = self.cliente('Bloque Huérfano Tres', '+507 6100-0026')
        self.propuesta('asignar', lead3, conv3)
        self.bloque(aplicar=True, destino=str(self.vendedora2.id))
        self.assertEqual(lead3.user_id, self.vendedora2)

    def test_destino_que_no_sirve_no_hace_nada(self):
        _p, conv, lead = self.cliente('Bloque Nadie', '+507 6100-0007')
        propuesta = self.propuesta('asignar', lead, conv)
        juan = self.env.ref('dcasa_conversaciones.user_juan')
        for destino in ('Persona Que No Existe', str(juan.id), str(self.portal.id)):
            simulado = self.bloque(destino=destino)
            self.assertIn('problema', simulado, destino)
            with self.assertRaises(UserError):
                self.bloque(aplicar=True, destino=destino)
        self.assertFalse(lead.user_id)
        self.assertEqual(propuesta.estado, 'pendiente')

    def test_a_la_zona_sin_zona_instalada_no_hace_nada(self):
        if 'dcasa.za.caso' in self.env:
            self.skipTest('Con la Zona instalada, esto lo prueba dcasa_zona_ataque (test_sofia_bloque_zona).')
        _p, conv, lead = self.cliente('Bloque Zona', '+507 6100-0008')
        propuesta = self.propuesta('asignar', lead, conv)
        self.assertIn('no está instalada', self.bloque(destino='zona')['problema'])
        with self.assertRaises(UserError):
            self.bloque(aplicar=True, destino='zona')
        self.assertEqual(propuesta.estado, 'pendiente')

    # ------------------------------------------------------------------
    # Lo que no se toca
    # ------------------------------------------------------------------

    def test_lo_dudoso_y_el_equipo_no_se_tocan(self):
        partner, conv, lead = self.cliente('Bloque Dudoso', '+507 6100-0009', estado='humano',
                                           asignada=self.vendedora)
        self.cotizacion(partner, self.vendedora2)
        dudosa = self.propuesta('sincronizar', lead, conv)
        _p2, conv2, lead2 = self.cliente('Bloque Equipo', '+507 6100-0010')
        lead2.partner_id = self.vendedora2.partner_id
        del_equipo = self.propuesta('asignar', lead2, conv2, partner=self.vendedora2.partner_id)
        _p3, conv3, lead3 = self.cliente('Bloque Cerrado', '+507 6100-0011', vendedora=self.vendedora)
        cerrada = self.propuesta('llamar', lead3, conv3)
        lead3.action_set_lost()
        datos = self.bloque(aplicar=True, destino=self.elegida.name)
        self.assertEqual([p.estado for p in (dudosa, del_equipo, cerrada)], ['pendiente'] * 3)
        self.assertFalse(lead.user_id)
        self.assertFalse(lead2.user_id)
        sin = datos['no_se_pudo_decidir']
        self.assertEqual(sin['total'], 3)
        self.assertEqual(sin['por_motivo'].get('Dudoso'), 1)
        self.assertIn('Es alguien del equipo, no un cliente.', sin['por_motivo'])
        self.assertIn('La oportunidad ya se cerró.', sin['por_motivo'])
        caso = next(c for c in sin['casos'] if c['propuesta'] == dudosa.id)
        self.assertIn(self.vendedora.name, caso['por_que'])
        self.assertIn(self.vendedora2.name, caso['por_que'])

    def test_con_dudosos_el_dudoso_va_al_destino(self):
        """Pedido del dueño (2026-12-20): con ``dudosos`` el dudoso va a la elegida; el equipo sigue sin tocarse."""
        partner, conv, lead = self.cliente('Bloque Dudoso Va', '+507 6100-0019', estado='humano',
                                           asignada=self.vendedora)
        self.cotizacion(partner, self.vendedora2)
        dudosa = self.propuesta('sincronizar', lead, conv)
        _p2, conv2, lead2 = self.cliente('Bloque Equipo Va', '+507 6100-0020')
        lead2.partner_id = self.vendedora2.partner_id
        del_equipo = self.propuesta('asignar', lead2, conv2, partner=self.vendedora2.partner_id)
        simulado = self.bloque(destino=self.elegida.name, dudosos=True)
        self.assertNotIn('Dudoso', simulado['no_se_pudo_decidir']['por_motivo'])
        self.assertEqual(dudosa.estado, 'pendiente', 'simular no cambia nada')
        self.bloque(aplicar=True, destino=self.elegida.name, dudosos=True)
        self.assertEqual(lead.user_id, self.elegida)
        self.assertEqual(dudosa.estado, 'aplicada')
        self.assertEqual(del_equipo.estado, 'pendiente')

    def test_si_alguien_ya_cambio_la_vendedora_no_se_pisa(self):
        _p, conv, lead = self.cliente('Bloque Pisado', '+507 6100-0012')
        propuesta = self.propuesta('asignar', lead, conv)
        lead.user_id = self.vendedora
        datos = self.bloque(aplicar=True, destino=self.elegida.name)
        self.assertEqual(lead.user_id, self.vendedora)
        self.assertEqual(propuesta.estado, 'pendiente')
        self.assertIn('Alguien ya le cambió la vendedora.', datos['no_se_pudo_decidir']['por_motivo'])

    def test_quien_atiende_su_chat_si_es_ia_o_archivada_no_cuenta(self):
        _p, conv, lead = self.cliente('Bloque Juan Atiende', '+507 6100-0013', estado='humano',
                                      asignada=self.env.ref('dcasa_conversaciones.user_juan'))
        self.propuesta('asignar', lead, conv)
        self.bloque(aplicar=True, destino=self.elegida.name)
        self.assertEqual(lead.user_id, self.elegida)

    # ------------------------------------------------------------------
    # Simular, lotes, permisos
    # ------------------------------------------------------------------

    def test_simular_no_cambia_nada_y_dice_lo_mismo_que_despues_hace(self):
        _p, conv, lead = self.cliente('Bloque Sim', '+507 6100-0014', estado='humano', asignada=self.vendedora2)
        _p2, conv2, lead2 = self.cliente('Bloque Sim Dos', '+507 6100-0015')
        uno = self.propuesta('sincronizar', lead, conv)
        dos = self.propuesta('asignar', lead2, conv2)
        simulado = self.bloque(destino=self.elegida.name)
        self.assertIn('simulacion', simulado['modo'])
        self.assertTrue(simulado['mensaje'].startswith('Haría'))
        self.assertEqual((uno.estado, dos.estado), ('pendiente', 'pendiente'))
        self.assertFalse(lead.user_id or lead2.user_id)
        hecho = self.bloque(aplicar=True, destino=self.elegida.name)
        for clave in ('con_su_vendedora', 'sin_vendedora', 'revisadas'):
            self.assertEqual(simulado[clave], hecho[clave], clave)
        self.assertTrue(hecho['mensaje'].startswith('Hice'))

    def test_por_lotes_lo_que_no_cabe_sigue_en_segundo_plano(self):
        leads = []
        for i in range(5):
            _p, conv, lead = self.cliente(f'Bloque Lote {i}', f'+507 6100-01{i:02d}')
            self.propuesta('asignar', lead, conv)
            leads.append(lead)
        with patch.object(B, 'LOTE', 2):
            limitado = self.bloque(limite=3, destino=self.elegida.name)
            self.assertEqual((limitado['revisadas'], limitado['quedan']), (3, 2))
            datos = self.bloque(aplicar=True, destino=self.elegida.name)
            self.assertEqual((datos['revisadas'], datos['quedan']), (2, 3))
            self.assertIn('en_segundo_plano', datos)
            self.assertEqual(sum(1 for lead in leads if lead.user_id), 2)
            with self.assertRaises(UserError):   # una sola a la vez
                self.bloque(aplicar=True, destino=self.elegida.name)
            # Una propuesta nueva después de aprobar no entra en esta.
            _p, conv, nueva = self.cliente('Bloque Después', '+507 6100-0199')
            self.propuesta('asignar', nueva, conv)
            self.assertTrue(self.Sofia.sudo()._cron_asignar_en_bloque())
        self.assertTrue(all(lead.user_id == self.elegida for lead in leads))
        self.assertFalse(nueva.user_id)
        trabajo = json.loads(self.env['ir.config_parameter'].sudo().get_param(B.PARAM_TRABAJO))
        self.assertTrue(trabajo['terminado'])
        self.assertEqual(trabajo['resumen']['a_la_elegida'], 5)
        self.assertFalse(self.Sofia.sudo()._cron_asignar_en_bloque(), 'terminado: no hace nada')
        self.assertIn('ultimo_trabajo', self.bloque(destino=self.elegida.name))

    def test_una_que_falla_no_frena_a_las_demas(self):
        _p, conv, lead = self.cliente('Bloque Falla', '+507 6100-0020')
        _p2, conv2, lead2 = self.cliente('Bloque Sigue', '+507 6100-0021')
        mala = self.propuesta('asignar', lead, conv)
        buena = self.propuesta('asignar', lead2, conv2)
        original = type(self.Sofia)._bloque_aplicar_una

        def aplicar_una(sofia, d):
            if d['propuesta'] == mala:
                lead.sudo().name = 'a medias'
                raise RuntimeError('boom')
            return original(sofia, d)

        with patch.object(type(self.Sofia), '_bloque_aplicar_una', aplicar_una), \
                mute_logger('odoo.addons.dcasa_sofia.models.bloque'):
            datos = self.bloque(aplicar=True, destino=self.elegida.name)
        self.assertEqual(datos['errores'], 1)
        self.assertEqual((mala.estado, buena.estado), ('pendiente', 'aplicada'))
        self.assertNotEqual(lead.name, 'a medias', 'lo de la que falló se deshizo')

    def test_solo_gerencia_y_el_asistente_de_ia_segun_el_interruptor(self):
        _p, conv, lead = self.cliente('Bloque Permiso', '+507 6100-0022')
        self.propuesta('asignar', lead, conv)
        with self.assertRaises(AccessError):
            self.bloque(self.vendedora)
        with self.assertRaises(AccessError):
            self.bloque(self.vendedora, aplicar=True)
        if 'brian.agentes' in self.env:
            ia = new_test_user(self.env, login='bloque_ia', name='Asistente Bloque',
                               groups='base.group_user,sales_team.group_sale_manager,dcasa_brian.group_agente_ia')
            # Con «Los asistentes de IA de Gerencia pueden aplicar…» apagado (Ajustes de Juan › Sofía): solo simula.
            ajustes = self.env['dcasa.juan.ajustes'].obtener()
            ajustes.sofia_bloque_ia = False
            self.bloque(ia, destino=self.elegida.name)   # simular sí
            with self.assertRaises(AccessError):
                self.bloque(ia, aplicar=True, destino=self.elegida.name)
            self.assertFalse(lead.user_id)
            # Encendido (de fábrica, decisión del dueño del 2026-12-20): el asistente de Gerencia la aplica.
            ajustes.sofia_bloque_ia = True
            self.bloque(ia, aplicar=True, destino=self.elegida.name)
            self.assertEqual(lead.user_id, self.elegida)

    def test_tipos_desconocidos(self):
        with self.assertRaises(UserError):
            self.bloque(tipos=['escribir'])

    def test_la_otra_propuesta_pendiente_del_cliente_pasa_a_su_vendedora(self):
        _p, conv, lead = self.cliente('Bloque Otra', '+507 6100-0023', estado='humano', asignada=self.vendedora2)
        self.propuesta('sincronizar', lead, conv)
        escribir = self.Propuesta.sudo().create({
            'clave': f'escribir:lead:{lead.id}', 'tipo': 'escribir', 'lead_id': lead.id, 'conversacion_id': conv.id,
            'titulo': 'Escríbele', 'resuelta_en': False, 'usuario_id': self.vendedora.id})
        self.bloque(aplicar=True)
        self.assertEqual(escribir.usuario_id, self.vendedora2)
        self.assertEqual(escribir.estado, 'pendiente')
