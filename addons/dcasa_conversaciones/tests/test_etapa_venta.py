"""La etiqueta de venta en Conversaciones (pedido del dueño, 2026-12-20): once etiquetas para que las vendedoras
filtren, espejo del desenlace, la cadena de la compra y la entrega, «No responde» y lo que puede un agente de IA."""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.addons.dcasa_conversaciones.models.etapa_venta import (
    PARAM_COMPLETADO_SOLO,
    PARAM_DIAS_NO_RESPONDE,
    DcasaConversacionEtapaVenta,
    migrar_desenlaces,
)
from odoo.exceptions import AccessError, UserError
from odoo.service.model import call_kw
from odoo.tests import new_test_user, tagged

from .test_panel import PanelCase


@tagged('post_install', '-at_install')
class TestReglasDeLaEtiqueta(PanelCase):

    def test_las_reglas_puras(self):
        self.assertEqual(len(EV.ETAPAS), 11)
        self.assertEqual([n for _c, n in EV.ETAPAS][:3], ['Atendido', 'Compró', 'Espera envío'])
        self.assertEqual(EV.etapa_por_venta(True, True, False), EV.ESPERA_ENVIO)
        self.assertEqual(EV.etapa_por_venta(True, False, False), EV.COMPRO)
        self.assertEqual(EV.etapa_por_venta(True, True, True), EV.COMPLETADO)
        self.assertEqual(EV.etapa_por_venta(True, True, True, completar_solo=False), EV.YA_TIENE)
        self.assertEqual(EV.etapa_por_venta(False, True, True), EV.YA_TIENE)
        self.assertTrue(EV.avanza(EV.PENSATIVO, EV.COMPRO))
        self.assertTrue(EV.avanza(EV.ESPERA_ENVIO, EV.YA_TIENE))
        self.assertFalse(EV.avanza(EV.YA_TIENE, EV.ESPERA_ENVIO))
        self.assertFalse(EV.avanza(EV.COMPRO, EV.PENSATIVO))
        self.assertEqual([EV.de_desenlace(d) for d in (D.COMPRO, D.PERDIDO, D.VOLVER)],
                         [EV.COMPRO, EV.PERDIO_INTERES, EV.SEGUIMIENTO])
        self.assertEqual({o['clave'] for o in EV.opciones(agente=True)}, set(EV.SUAVES))
        self.assertEqual(EV.SALEN_DE_LA_ZONA, (EV.COMPLETADO, EV.PERDIO_INTERES))
        self.assertTrue(EV.como_dict(EV.A_PUNTO_DE_PAGAR)['prioridad'])
        self.assertEqual(EV.etiqueta(EV.PENSATIVO), '🤔 Pensativo')


@tagged('post_install', '-at_install')
class TestEtiquetaAMano(PanelCase):

    def test_un_toque_la_pone_sale_en_la_fila_y_en_el_filtro(self):
        conv, otra = self.cliente(1), self.cliente(2)
        fila = self.panel.poner_etapa_venta(conv.id, EV.PENSATIVO)
        self.assertEqual(fila['etapa_venta']['clave'], EV.PENSATIVO)
        self.assertEqual(fila['etapa_venta']['por'], self.vendedora.name)
        self.assertFalse(fila['etapa_venta']['auto'])
        self.assertEqual(self.ids(self.panel.lista({'etapa_venta': EV.PENSATIVO})), [conv.id])
        self.assertIn(otra.id, self.ids(self.panel.lista({'etapa_venta': 'sin'})))
        self.assertNotIn(conv.id, self.ids(self.panel.lista({'etapa_venta': 'sin'})))
        self.assertTrue(conv.mensaje_ids.filtered(lambda m: m.tipo == 'aviso' and 'Pensativo' in (m.texto or '')))
        with self.assertRaises(UserError):
            self.panel.lista({'etapa_venta': 'inventada'})
        with self.assertRaises(UserError):
            self.panel.poner_etapa_venta(conv.id, 'inventada')
        fila = self.panel.poner_etapa_venta(conv.id, 'sin')
        self.assertIsNone(fila['etapa_venta']['clave'])

    def test_el_panel_trae_las_once_y_los_motivos(self):
        datos = self.panel.iniciar_panel()['etapas_venta']
        self.assertEqual([o['clave'] for o in datos['opciones']], list(EV.CLAVES))
        self.assertEqual({m['clave'] for m in datos['motivos']}, {c for c, _n in D.MOTIVOS_DE_PERDIDA})

    def test_perdio_interes_pide_motivo_es_el_desenlace_y_el_cliente_lo_quita(self):
        conv = self.cliente(1)
        with self.assertRaises(UserError):
            self.panel.poner_etapa_venta(conv.id, EV.PERDIO_INTERES)
        fila = self.panel.poner_etapa_venta(conv.id, EV.PERDIO_INTERES, motivo='no_le_interesa')
        self.assertEqual((fila['etapa_venta']['clave'], fila['desenlace']['clave']), (EV.PERDIO_INTERES, D.PERDIDO))
        self.assertEqual(fila['desenlace']['motivo'], 'no_le_interesa')
        self.conversacion('Hola, ¿todavía la tienen?', id_externo=conv.id_externo, ts=fields.Datetime.now())
        conv.invalidate_recordset()
        self.assertFalse(conv.desenlace)
        self.assertFalse(conv.etapa_venta)

    def test_seguimiento_con_dia_la_esconde_y_sin_dia_no(self):
        conv = self.cliente(1)
        dia = (fields.Datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d')
        fila = self.panel.poner_etapa_venta(conv.id, EV.SEGUIMIENTO, fecha=dia)
        self.assertEqual((fila['etapa_venta']['clave'], fila['desenlace']['clave']), (EV.SEGUIMIENTO, D.VOLVER))
        self.assertTrue(fila['etapa_venta']['fecha'])
        self.assertNotIn(conv.id, self.ids(self.panel.lista({})))
        # Otra etiqueta la despierta (vuelve a la lista de siempre).
        fila = self.panel.poner_etapa_venta(conv.id, EV.A_PUNTO_DE_PAGAR)
        self.assertFalse(fila['desenlace']['clave'])
        self.assertTrue(fila['etapa_venta']['prioridad'])
        self.assertIn(conv.id, self.ids(self.panel.lista({})))
        fila = self.panel.poner_etapa_venta(conv.id, EV.SEGUIMIENTO)
        self.assertEqual(fila['etapa_venta']['clave'], EV.SEGUIMIENTO)
        self.assertIn(conv.id, self.ids(self.panel.lista({})))

    def test_compro_y_completado_a_mano_piden_nota_sin_compra_vista(self):
        conv = self.cliente(1)
        with self.assertRaises(UserError):
            self.panel.poner_etapa_venta(conv.id, EV.COMPLETADO)
        fila = self.panel.poner_etapa_venta(conv.id, EV.COMPLETADO, nota='Pagó y se lo llevó en la tienda')
        self.assertEqual((fila['etapa_venta']['clave'], fila['desenlace']['clave']), (EV.COMPLETADO, D.COMPRO))
        # Ya hay compra: moverla en la cadena no pide nota.
        fila = self.panel.poner_etapa_venta(conv.id, EV.ESPERA_ENVIO)
        self.assertEqual(fila['etapa_venta']['clave'], EV.ESPERA_ENVIO)

    def test_un_agente_de_ia_solo_pone_las_suaves(self):
        conv = self.cliente(1)
        agente = new_test_user(self.env, login='agente_etapa', name='Agente Etapa',
                               groups='base.group_user,sales_team.group_sale_manager,dcasa_brian.group_agente_ia')
        for clave in (EV.COMPRO, EV.COMPLETADO, EV.PERDIO_INTERES, EV.ESPERA_ENVIO, EV.NO_RESPONDE, 'sin'):
            with self.subTest(clave=clave), self.assertRaises(AccessError):
                self.Conversacion.with_user(agente).poner_etapa_venta(conv.id, clave, motivo='no_le_interesa',
                                                                      nota='x')
        fila = self.Conversacion.with_user(agente).poner_etapa_venta(conv.id, EV.ATENDIDO)
        self.assertEqual(fila['etapa_venta']['clave'], EV.ATENDIDO)
        # Y por el MCP: la herramienta ni siquiera acepta las otras.
        herramientas = self.env['brian.herramientas'].with_user(self.gerente)
        with self.assertRaises(BrianError):
            herramientas._h_poner_etiqueta_de_venta(conv.id, EV.COMPRO)
        with self.assertRaises(BrianError):
            herramientas._h_poner_etiqueta_de_venta(conv.id, EV.PENSATIVO, fecha='2030-01-01')
        respuesta = herramientas._h_poner_etiqueta_de_venta(conv.id, EV.IRA_A_LA_TIENDA)
        self.assertEqual(respuesta['etiqueta_de_venta'], 'Irá a la tienda')
        fila = herramientas._b_fila_de_conversacion(conv)
        self.assertEqual(fila['etiqueta_de_venta']['clave'], EV.IRA_A_LA_TIENDA)

    def test_solo_el_equipo_de_ventas_la_pone_tambien_por_rpc(self):
        conv = self.cliente(1)
        for usuario in (self.interno, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                call_kw(self.env(user=usuario)['dcasa.conversacion'], 'poner_etapa_venta', [conv.id, EV.ATENDIDO], {})
        self.assertFalse(conv.etapa_venta)
        with self.assertRaises(AccessError):
            conv.with_user(self.vendedora).write({'etapa_venta': EV.COMPLETADO})


@tagged('post_install', '-at_install')
class TestEtiquetaAutomatica(PanelCase):

    def setUp(self):
        super().setUp()
        producto = self.env['product.product'].create({'name': 'Cama de la etiqueta', 'list_price': 100.0})
        self.orden = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Cliente de la etiqueta'}).id,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1})]})
        self.paso = {'valor': EV.ESPERA_ENVIO}
        Clase = type(self.env['dcasa.conversacion'])
        parche = patch.object(Clase, '_etapa_venta_de_la_venta', lambda _self, _orden: self.paso['valor'])
        parche.start()
        self.addCleanup(parche.stop)

    def compro_solo(self, conv):
        conv.sudo().write({'desenlace': D.COMPRO, 'desenlace_auto': True, 'desenlace_orden_id': self.orden.id,
                           'desenlace_en': fields.Datetime.now()})
        conv.invalidate_recordset()

    def test_la_cadena_de_la_compra_avanza_sola_y_nunca_atras(self):
        conv = self.cliente(1)
        self.panel.poner_etapa_venta(conv.id, EV.PENSATIVO)
        self.compro_solo(conv)   # el pago: la compra manda sobre la etiqueta de la vendedora
        self.assertEqual((conv.etapa_venta, conv.etapa_venta_auto), (EV.ESPERA_ENVIO, True))
        self.paso['valor'] = EV.YA_TIENE
        self.Conversacion._etapa_venta_cron_cadena()
        self.assertEqual(conv.etapa_venta, EV.YA_TIENE)
        self.paso['valor'] = EV.ESPERA_ENVIO       # un dato viejo no la hace retroceder
        self.Conversacion._cron_desenlace()
        self.assertEqual(conv.etapa_venta, EV.YA_TIENE)
        self.paso['valor'] = EV.COMPLETADO
        self.assertEqual(self.Conversacion._etapa_venta_por_ventas(self.orden), 1)
        self.assertEqual(conv.etapa_venta, EV.COMPLETADO)
        self.assertEqual(self.ids(self.panel.lista({'etapa_venta': EV.COMPLETADO})), [conv.id])

    def test_completado_es_un_ajuste(self):
        """La regla de Conversaciones (sin choferes): sin salidas de bodega es entregado; pagado completo → Completado,
        o «Ya tiene su pedido» con el ajuste en «no»."""
        Clase = type(self.env['dcasa.conversacion'])
        with patch.object(Clase, '_etapa_venta_pagado_completo', lambda _self, _orden: True):
            self.assertEqual(DcasaConversacionEtapaVenta._etapa_venta_de_la_venta(self.Conversacion, self.orden),
                             EV.COMPLETADO)
            self.env['ir.config_parameter'].sudo().set_param(PARAM_COMPLETADO_SOLO, 'no')
            self.assertEqual(DcasaConversacionEtapaVenta._etapa_venta_de_la_venta(self.Conversacion, self.orden),
                             EV.YA_TIENE)

    def test_no_responde_a_los_dias_y_se_quita_cuando_contesta(self):
        conv, reciente, marcada = self.cliente(1), self.cliente(2), self.cliente(3)
        hace = fields.Datetime.now()
        for c, dias in ((conv, 4), (reciente, 1), (marcada, 5)):
            c.sudo().write({'ultimo_mensaje_autor': 'vendedora', 'ultima_actividad': hace - timedelta(days=dias)})
        self.panel.poner_etapa_venta(marcada.id, EV.PENSATIVO)
        self.assertEqual(self.Conversacion._etapa_venta_no_responde(), 1)
        self.assertEqual((conv.etapa_venta, conv.etapa_venta_auto), (EV.NO_RESPONDE, True))
        self.assertFalse(reciente.etapa_venta)
        self.assertEqual(marcada.etapa_venta, EV.PENSATIVO)   # lo de una persona no se pisa
        self.conversacion('Perdón, estaba ocupada', id_externo=conv.id_externo, ts=fields.Datetime.now())
        conv.invalidate_recordset()
        self.assertFalse(conv.etapa_venta)

    def test_no_responde_se_apaga_con_cero_dias(self):
        conv = self.cliente(1)
        conv.sudo().write({'ultimo_mensaje_autor': 'bot',
                           'ultima_actividad': fields.Datetime.now() - timedelta(days=10)})
        self.env['ir.config_parameter'].sudo().set_param(PARAM_DIAS_NO_RESPONDE, '0')
        self.assertEqual(self.Conversacion._etapa_venta_no_responde(), 0)
        self.env['ir.config_parameter'].sudo().set_param(PARAM_DIAS_NO_RESPONDE, '15')
        self.assertEqual(self.Conversacion._etapa_venta_no_responde(), 0)
        self.env['ir.config_parameter'].sudo().set_param(PARAM_DIAS_NO_RESPONDE, '7')
        self.assertEqual(self.Conversacion._etapa_venta_no_responde(), 1)

    def test_la_migracion_pasa_los_desenlaces_viejos(self):
        compro, perdido, volver, nada = self.cliente(1), self.cliente(2), self.cliente(3), self.cliente(4)
        quien = self.vendedora.id
        self.env.cr.execute("""UPDATE dcasa_conversacion SET desenlace = v.d, desenlace_auto = v.a,
                                      desenlace_por_id = %s, etapa_venta = NULL
                                 FROM (VALUES (%s, 'compro', TRUE), (%s, 'perdido', FALSE), (%s, 'volver', FALSE))
                                      AS v(id, d, a) WHERE dcasa_conversacion.id = v.id""",
                            [quien, compro.id, perdido.id, volver.id])
        self.env.invalidate_all()
        self.assertEqual(migrar_desenlaces(self.env), 3)
        self.assertEqual((compro.etapa_venta, compro.etapa_venta_auto, compro.etapa_venta_por_id.id),
                         (EV.COMPRO, True, False))
        self.assertEqual((perdido.etapa_venta, perdido.etapa_venta_por_id.id), (EV.PERDIO_INTERES, quien))
        self.assertEqual(volver.etapa_venta, EV.SEGUIMIENTO)
        self.assertFalse(nada.etapa_venta)
        self.assertEqual(perdido.desenlace, D.PERDIDO)   # nada se borra
        self.assertEqual(migrar_desenlaces(self.env), 0)   # idempotente
