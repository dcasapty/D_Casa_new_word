"""La Zona como «Super CRM de ventas» (pedido del dueño, 2026-12-20): la etiqueta de venta del caso, espejo de
Conversaciones; quién sale de la Zona (solo «Completado» o «Perdió interés»); el orden de la cola (quien escribió
arriba, el más reciente primero, y ahí se queda); lo que ven las vendedoras («En la Zona · persona») y lo que puede un
agente."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.addons.dcasa_zona_ataque.models.agentes_za import CLAVE_COMO_AGENTE
from odoo.addons.dcasa_zona_ataque.models.etapa_venta import PARAM_POSTVENTA, migrar_casos
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_desenlace import DESPUES, DesenlaceCase


class EtapaCase(DesenlaceCase):

    def chats(self, caso):
        return (caso.conversacion_id | caso.conversacion_oficial_id).sudo()

    def en_la_cola(self, usuario=None, **kw):
        datos = self.Caso.with_user(usuario or self.persona).za_cola(filtros=[], **kw)
        return [fila['id'] for fila in datos['casos']], datos

    def con_la_entrega(self, valor):
        """La cuenta de la entrega (la de los choferes, o la de Conversaciones) fija en ``valor``."""
        Clase = type(self.env['dcasa.conversacion'])
        paso = {'valor': valor}
        parche = patch.object(Clase, '_etapa_venta_de_la_venta', lambda _self, _orden: paso['valor'])
        parche.start()
        self.addCleanup(parche.stop)
        return paso


@tagged('post_install', '-at_install')
class TestElEspejo(EtapaCase):

    def test_lo_que_pone_la_zona_lo_ven_las_vendedoras(self):
        _partner, conv, _lead, caso, _vieja = self.maria()
        respuesta = self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.PENSATIVO)
        self.assertEqual(respuesta['etapa_venta']['clave'], EV.PENSATIVO)
        self.assertEqual(caso.etapa_venta, EV.PENSATIVO)
        self.assertEqual(conv.etapa_venta, EV.PENSATIVO)
        self.assertEqual(conv.etapa_venta_por_id, self.persona)
        fila = conv.with_user(self.vendedora2).sudo()._resumen_panel()
        self.assertEqual(fila['etapa_venta']['clave'], EV.PENSATIVO)
        self.assertEqual(fila['zona']['texto'], 'En la Zona · Pamela Zona')
        self.assertTrue(self.Evento.sudo().search([('caso_id', '=', caso.id), ('detalle', 'ilike', 'Pensativo')]))

    def test_lo_que_pone_una_vendedora_lo_ve_la_zona(self):
        _partner, conv, _lead, caso, _vieja = self.maria()
        # La vendedora solo la ve (el chat de un cliente de la Zona es de solo lectura para ella); Gerencia la pone
        # desde Conversaciones y la Zona la ve.
        with self.assertRaises(AccessError):
            self.env['dcasa.conversacion'].with_user(self.vendedora2).poner_etapa_venta(conv.id, EV.PENSATIVO)
        self.assertTrue(conv.sudo()._resumen_panel()['zona']['abierto'])
        self.env['dcasa.conversacion'].with_user(self.gerencia).poner_etapa_venta(conv.id, EV.A_PUNTO_DE_PAGAR)
        self.assertEqual((caso.etapa_venta, caso.etapa_venta_por_id), (EV.A_PUNTO_DE_PAGAR, self.gerencia))
        ids, datos = self.en_la_cola()
        fila = next(f for f in datos['casos'] if f['id'] == caso.id)
        self.assertTrue(fila['etapa_venta']['prioridad'])
        self.assertEqual(datos['conteos_etapa'].get(EV.A_PUNTO_DE_PAGAR), 1)
        self.assertEqual(self.en_la_cola(etapa_venta=EV.A_PUNTO_DE_PAGAR)[0], [caso.id])
        self.assertEqual(self.en_la_cola(etapa_venta=EV.PENSATIVO)[0], [])
        with self.assertRaises(UserError):
            self.en_la_cola(etapa_venta='inventada')

    def test_perdio_interes_en_conversaciones_descarta_el_caso(self):
        _partner, conv, _lead, caso, _vieja = self.maria()
        self.env['dcasa.conversacion'].with_user(self.gerencia).poner_etapa_venta(
            conv.id, EV.PERDIO_INTERES, motivo='compro_en_otro_lado')
        self.assertEqual((caso.etapa, caso.motivo_perdida, caso.etapa_venta),
                         ('perdido', 'compro_en_otro_lado', EV.PERDIO_INTERES))
        self.assertNotIn(caso.id, self.en_la_cola()[0])

    def test_perdio_interes_en_la_zona_es_descartar_y_lo_ven_las_vendedoras(self):
        _partner, conv, _lead, caso, _vieja = self.maria()
        with self.assertRaises(UserError):
            self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.PERDIO_INTERES)
        self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.PERDIO_INTERES, 'no_le_interesa')
        self.assertEqual((caso.etapa, caso.etapa_venta), ('perdido', EV.PERDIO_INTERES))
        self.assertEqual(conv.etapa_venta, EV.PERDIO_INTERES)
        self.assertNotIn(caso.id, self.en_la_cola()[0])
        # El cliente vuelve a escribir: en Conversaciones la etiqueta se quita (volvió).
        self.del_cliente(conv, '¿Todavía la tienen?')
        conv.invalidate_recordset()
        self.assertFalse(conv.etapa_venta)

    def test_seguimiento_con_dia_lo_esconde_y_otra_etiqueta_lo_despierta(self):
        _partner, _conv, _lead, caso, _vieja = self.maria()
        dia = (fields.Datetime.now() + timedelta(days=4)).strftime('%Y-%m-%d')
        self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.SEGUIMIENTO, None, dia)
        self.assertTrue(caso.dormido)
        self.assertEqual(caso.etapa_venta, EV.SEGUIMIENTO)
        self.assertNotIn(caso.id, self.en_la_cola()[0])
        self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.ATENDIDO)
        self.assertFalse(caso.dormido)
        self.assertIn(caso.id, self.en_la_cola()[0])

    def test_un_caso_nuevo_no_hereda_el_completado_de_otro_episodio(self):
        partner, conv, lead = self.cliente('ROSA EPISODIO', '61077031')
        conv.sudo()._etapa_venta_poner(EV.COMPLETADO, auto=True)
        caso = self.pasar(partner, conv, lead)
        self.assertFalse(caso.etapa_venta)
        self.assertFalse(conv.etapa_venta)
        partner2, conv2, lead2 = self.cliente('ROSA PENSATIVA', '61077032')
        conv2.sudo()._etapa_venta_poner(EV.PENSATIVO, usuario=self.vendedora2)
        caso2 = self.pasar(partner2, conv2, lead2)
        self.assertEqual(caso2.etapa_venta, EV.PENSATIVO)


@tagged('post_install', '-at_install')
class TestSaleDeLaZona(EtapaCase):

    def test_despues_de_comprar_sigue_hasta_completado(self):
        partner, conv, _lead, caso, _vieja = self.maria()
        paso = self.con_la_entrega(EV.ESPERA_ENVIO)
        self.venta_de_la_vendedora(partner)
        self.mantenimiento()
        self.assertEqual(caso.etapa, 'cerrado')
        self.assertEqual((caso.etapa_venta, conv.etapa_venta), (EV.ESPERA_ENVIO, EV.ESPERA_ENVIO))
        ids, datos = self.en_la_cola()
        self.assertIn(caso.id, ids)
        self.assertTrue(next(f for f in datos['casos'] if f['id'] == caso.id)['etapa_venta']['postventa'])
        # En un caso que ya compró solo se mueve la cadena.
        with self.assertRaises(UserError):
            self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.PENSATIVO)
        self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.YA_TIENE)
        self.assertEqual(conv.etapa_venta, EV.YA_TIENE)
        self.assertIn(caso.id, self.en_la_cola()[0])
        # El chofer entregó y está pagado: «Completado» solo, y sale.
        paso['valor'] = EV.COMPLETADO
        self.Caso._za_ventas_entregadas(caso.compro_orden_id)
        self.assertEqual((caso.etapa_venta, conv.etapa_venta), (EV.COMPLETADO, EV.COMPLETADO))
        self.assertNotIn(caso.id, self.en_la_cola()[0])

    def test_la_cadena_del_mantenimiento_y_el_ajuste_que_lo_apaga(self):
        partner, conv, _lead, caso, _vieja = self.maria()
        paso = self.con_la_entrega(EV.COMPRO)
        self.venta_de_la_vendedora(partner)
        self.mantenimiento()
        self.assertEqual(caso.etapa_venta, EV.COMPRO)
        self.assertIn(caso.id, self.en_la_cola()[0])
        # Ya compró: el chat deja de ser de solo lectura y la vendedora mueve la cadena; la Zona la sigue.
        self.assertFalse(conv.sudo()._resumen_panel()['zona']['abierto'])
        self.env['dcasa.conversacion'].with_user(self.gerencia).poner_etapa_venta(conv.id, EV.ESPERA_ENVIO)
        self.assertEqual(caso.etapa_venta, EV.ESPERA_ENVIO)
        self.env['ir.config_parameter'].sudo().set_param(PARAM_POSTVENTA, 'no')
        self.assertNotIn(caso.id, self.en_la_cola()[0])
        self.env['ir.config_parameter'].sudo().set_param(PARAM_POSTVENTA, 'si')
        paso['valor'] = EV.COMPLETADO
        with freeze_time(DESPUES):
            self.assertEqual(self.Caso._za_etapa_venta_cadena(), 1)
        self.assertNotIn(caso.id, self.en_la_cola()[0])

    def test_completado_a_mano_en_un_caso_abierto_pide_nota_y_lo_cierra(self):
        _partner, conv, _lead, caso, _vieja = self.maria()
        with self.assertRaises(UserError):
            self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.COMPLETADO)
        self.Caso.with_user(self.persona).za_poner_etapa_venta(caso.id, EV.COMPLETADO, None, None, 'Pagó en tienda')
        self.assertEqual((caso.etapa, caso.compro_a_mano, caso.etapa_venta), ('cerrado', True, EV.COMPLETADO))
        self.assertEqual((conv.desenlace, conv.etapa_venta), (D.COMPRO, EV.COMPLETADO))
        self.assertNotIn(caso.id, self.en_la_cola()[0])


@tagged('post_install', '-at_install')
class TestElOrdenDeLaCola(EtapaCase):

    def test_quien_escribio_arriba_el_mas_reciente_primero_y_ahi_se_queda(self):
        with freeze_time(AHORA):
            casos = {}
            for n, nombre in enumerate(('ANA', 'BETO', 'CATA', 'DANI')):
                partner, conv, lead = self.cliente(f'{nombre} ORDEN', f'6107710{n}')
                caso = self.pasar(partner, conv, lead, persona=self.persona)
                caso.sudo().write({'pasado_en': fields.Datetime.now() - timedelta(days=1),
                                   'contactado_en': fields.Datetime.now() - timedelta(hours=20)})
                casos[nombre] = (caso, conv)
            ahora = fields.Datetime.now()
            # ANA escribió hace 3 h y espera; DANI hace 1 h y espera; BETO hace 30 min pero ya se le contestó; CATA
            # nunca escribió desde que entró.
            for nombre, horas, autor in (('ANA', 3, 'cliente'), ('DANI', 1, 'cliente'), ('BETO', 0.5, 'vendedora')):
                casos[nombre][1].sudo().write({'ultimo_mensaje_cliente': ahora - timedelta(hours=horas),
                                               'ultimo_mensaje_autor': autor, 'ultima_actividad': ahora})
            ids, datos = self.en_la_cola()
            orden = {caso.id: nombre for nombre, (caso, _c) in casos.items()}
            self.assertEqual([orden[i] for i in ids if i in orden], ['DANI', 'ANA', 'BETO', 'CATA'])
            filas = {f['id']: f for f in datos['casos']}
            beto = casos['BETO'][0]
            self.assertFalse(filas[beto.id]['espera_respuesta'])
            self.assertTrue(filas[beto.id]['escribio_en'])
            self.assertFalse(filas[casos['CATA'][0].id]['escribio_en'])


@tagged('post_install', '-at_install')
class TestAgentesYMigracion(EtapaCase):

    def test_un_agente_solo_pone_las_suaves(self):
        _partner, _conv, _lead, caso, _vieja = self.maria()
        Caso = self.Caso.with_user(self.persona).with_context(**{CLAVE_COMO_AGENTE: True})
        for clave in (EV.COMPRO, EV.COMPLETADO, EV.ESPERA_ENVIO, EV.YA_TIENE, EV.NO_RESPONDE, EV.PERDIO_INTERES):
            with self.subTest(clave=clave), self.assertRaises(AccessError):
                Caso.za_poner_etapa_venta(caso.id, clave, 'no_le_interesa', None, 'dijo que no')
        self.assertEqual(Caso.za_poner_etapa_venta(caso.id, EV.IRA_A_LA_TIENDA)['etapa_venta']['clave'],
                         EV.IRA_A_LA_TIENDA)
        herramientas = self.env['brian.herramientas'].with_user(self.gerencia)
        with self.assertRaises(BrianError):
            herramientas._h_poner_etiqueta_del_caso(caso.id, EV.COMPLETADO)
        fila = herramientas._za_fila_para_agente(self.Caso.with_user(self.gerencia).za_cola(filtros=[])['casos'][0])
        self.assertIn('etiqueta_de_venta', fila)
        self.assertEqual(set(fila['etiqueta_de_venta']['que_puedes_poner']), set(EV.SUAVES))

    def test_la_migracion_de_los_casos(self):
        _partner, _conv, _lead, abierto, _vieja = self.maria()
        partner2, conv2, lead2 = self.cliente('VIEJO CERRADO', '61077041')
        cerrado = self.pasar(partner2, conv2, lead2)
        partner3, conv3, lead3 = self.cliente('VIEJO PERDIDO', '61077042')
        perdido = self.pasar(partner3, conv3, lead3)
        self.env.cr.execute("UPDATE dcasa_za_caso SET etapa = 'cerrado', cerrado_en = %s WHERE id = %s",
                            [fields.Datetime.now() - timedelta(days=200), cerrado.id])
        self.env.cr.execute("UPDATE dcasa_za_caso SET etapa = 'perdido' WHERE id = %s", [perdido.id])
        self.env.cr.execute("UPDATE dcasa_za_caso SET dormido = TRUE WHERE id = %s", [abierto.id])
        self.env.cr.execute('UPDATE dcasa_za_caso SET etapa_venta = NULL')
        self.env.invalidate_all()
        self.assertGreaterEqual(migrar_casos(self.env), 3)
        self.assertEqual(cerrado.etapa_venta, EV.COMPLETADO)
        self.assertEqual(perdido.etapa_venta, EV.PERDIO_INTERES)
        self.assertEqual(abierto.etapa_venta, EV.SEGUIMIENTO)
        self.assertEqual(migrar_casos(self.env), 0)
