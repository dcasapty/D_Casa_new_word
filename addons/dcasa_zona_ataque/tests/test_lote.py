"""El envío masivo: Sofía arma la lista cada mañana, la persona la ve cliente por cliente y la aprueba ella sola."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .common_envios import EnviosCase

LINEAS_POR_LLAMADA = 'odoo.addons.dcasa_zona_ataque.models.lote_api.LINEAS_POR_LLAMADA'
DIAS = ('dia_domingo', 'dia_lunes', 'dia_martes', 'dia_miercoles', 'dia_jueves', 'dia_viernes', 'dia_sabado')


class LoteCase(EnviosCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Lote = cls.env['dcasa.za.lote']
        cls.Linea = cls.env['dcasa.za.lote.linea']
        cls.Cupo = cls.env['dcasa.za.cupo']
        cls.interno_sin_ventas = new_test_user(cls.env, login='za_interno_lote', name='Interno',
                                               groups='base.group_user')
        cls.portal_de_prueba = new_test_user(cls.env, login='za_portal_lote', name='Portal',
                                             groups='base.group_portal')

    def arma_sofia(self):
        """La corrida de la mañana de Sofía (el gancho que arma las listas)."""
        self.Sofia.sudo()._despues_de_la_manana(None)

    def lote_de(self, persona=None):
        return self.Lote.sudo().search([('persona_id', '=', (persona or self.persona).id)], order='id desc', limit=1)

    def lineas(self, lote):
        return lote.linea_ids.sorted(lambda lin: (lin.secuencia, lin.id))

    def api(self, usuario=None):
        return self.Caso.with_user(usuario or self.persona)

    def aprobar(self, lote, usuario=None):
        return self.api(usuario).za_lote_aprobar(lote.id)

    def estados(self, lote):
        return [lin.estado for lin in self.lineas(lote)]

    def mensajes_de_la_zona(self):
        return self.Mensaje.sudo().search([('autor', '=', 'vendedora'), ('tipo', '=', 'mensaje')])

    def despachar(self, mensaje):
        """Llega la hora de un mensaje programado (lo que hace el cron): sale como uno nuevo."""
        chat = mensaje.conversacion_id
        nuevo = chat._despachar_programado(mensaje)
        if nuevo:
            nuevo._enviar()
        return nuevo


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnvioMasivoApagado(LoteCase):
    """Decisión del dueño (2026-12-18): el «Lote por aprobar» se apaga por completo."""

    def apagar(self):
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.envio_masivo_encendido', '0')

    def test_apagado_sofia_no_arma_nada_y_descarta_lo_que_esperaba(self):
        self.clientes_nuevos(2)
        self.arma_sofia()
        vieja = self.lote_de(self.persona)
        self.assertEqual(vieja.estado, 'borrador')
        self.apagar()
        self.arma_sofia()
        self.assertEqual(vieja.estado, 'descartado', 'la lista que esperaba aprobación se descarta')
        self.assertEqual(set(vieja.linea_ids.mapped('estado')), {'quitada'})
        self.assertEqual(self.Lote.sudo().search_count([('estado', '=', 'borrador')]), 0)
        self.assertEqual(self.envios(), [])

    def test_apagado_la_pantalla_no_lo_muestra_y_no_se_arma_ni_se_aprueba(self):
        self.clientes_nuevos(1)
        self.arma_sofia()
        lote = self.lote_de(self.persona)
        self.assertIn('za_lote_actual', self.api().za_estado()['funciones'])
        self.apagar()
        funciones = self.api().za_estado()['funciones']
        self.assertFalse([f for f in funciones if f.startswith('za_lote_')])
        self.assertIn('za_cerrar_venta', funciones, 'lo demás de la pantalla sigue igual')
        with self.assertRaisesRegex(UserError, 'envío masivo está apagado'):
            self.api().za_lote_armar()
        with self.assertRaisesRegex(UserError, 'envío masivo está apagado'):
            self.aprobar(lote)
        self.assertEqual(self.envios(), [])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSofiaArmaLaLista(LoteCase):

    def test_arma_una_lista_en_borrador_por_persona_con_el_mensaje_de_cada_cliente_y_no_envia_nada(self):
        (_a, _ca, _la, ana), (beto_partner, _cb, lead_beto, beto), (_c, _cc, _lc, carla) = self.clientes_nuevos(3)
        otra = self.clientes_nuevos(1, persona=self.persona2, desde=4)[0][3]
        orden = self.cotizacion(beto_partner, lead_beto)
        orden.order_line.price_unit = 900.0
        self.arma_sofia()
        lote, lote2 = self.lote_de(self.persona), self.lote_de(self.persona2)
        self.assertEqual((lote.estado, lote.origen, lote.fecha, lote.persona_id),
                         ('borrador', 'sofia', fields.Date.to_date('2026-12-07'), self.persona))
        self.assertEqual(self.lineas(lote).caso_id.ids, [beto.id, ana.id, carla.id],
                         'los más importantes primero (Beto cotizó)')
        self.assertEqual(self.lineas(lote2).caso_id, otra)
        self.assertEqual(self.estados(lote), ['borrador'] * 3)
        self.assertEqual((self.envios(), self.mensajes_de_la_zona()), ([], self.Mensaje))
        textos = {lin.caso_id: lin.texto for lin in lote.linea_ids}
        self.assertTrue(textos[beto].startswith("Hola Beto, soy Hillary de D'CASA."), textos[beto])
        self.assertIn(f'la cotización {orden.name} de Cama de Prueba Sofía QR', textos[beto],
                      'el producto con el nombre que ve el cliente (formato título)')
        self.assertTrue(textos[ana].startswith("Hola Ana, soy Hillary de D'CASA."), textos[ana])
        self.assertIn('quedamos pendientes con sofá gris', textos[ana])
        for texto in textos.values():
            self.assertNotIn('{', texto)
            self.assertNotIn('$', texto, 'nunca un precio')
            self.assertNotRegex(texto.lower(), r'remate|corre')

    def test_sin_vendedora_de_origen_firma_del_equipo(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        caso.vendedora_origen_id = False
        self.arma_sofia()
        texto = self.lineas(self.lote_de()).texto
        self.assertIn("soy del equipo de D'CASA", texto)
        self.assertNotIn("D'CASA de D'CASA", texto)

    def test_con_la_firma_de_la_zona_y_sin_vendedora_de_origen_firma_ella(self):
        """Con firma fija en los Ajustes, firma ella aunque el cliente no tenga vendedora (sin firma fija y sin
        vendedora es «del equipo», nunca «soy el equipo de D'CASA de D'CASA»)."""
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        caso.vendedora_origen_id = False
        self.za.firma_de_la_zona = 'Hillary'
        self.arma_sofia()
        texto = self.lineas(self.lote_de()).texto
        self.assertIn("soy Hillary de D'CASA", texto)
        self.assertNotIn('equipo', texto)

    def test_el_cron_de_la_manana_la_arma_y_la_persona_la_ve_pero_nada_se_aprueba_solo(self):
        self.clientes_nuevos(2)
        self.assertTrue(self.Sofia.sudo()._cron_manana())
        lote = self.lote_de()
        self.assertEqual((lote.estado, len(lote.linea_ids), lote.corrida_id.origen), ('borrador', 2, 'manana'))
        self.assertEqual(self.envios(), [])
        self.assertEqual(self.api().za_lote_actual()['lote']['id'], lote.id)

    def test_no_entran_quien_no_quiere_ni_a_quien_ya_se_le_escribio_ni_los_tomados(self):
        (no_quiere, _c1, _l1, c1), (_p2, _c2, _l2, escrito), (_p3, _c3, _l3, espera), (_p4, _c4, _l4, tomado), \
            (_p5, _c5, _l5, bueno) = self.clientes_nuevos(5)
        no_quiere.dcasa_no_contactar = True
        self.Caso.with_user(self.persona).za_enviar(escrito.id, 'Hola, soy Hillary de D\'CASA. ¿Seguimos?')
        espera.sudo().write({'espera_persona': True})
        tomado.sudo().write({'reclamado_por': self.persona2.id, 'reclamado_hasta': fields.Datetime.now()
                             + timedelta(minutes=10)})
        self.arma_sofia()
        self.assertEqual(self.lineas(self.lote_de()).caso_id, bueno)
        self.assertTrue(c1)

    def test_a_quien_ya_se_le_escribio_primero_en_los_ultimos_dias_no_vuelve_a_entrar(self):
        (partner, conv, lead, caso), = self.clientes_nuevos(1)
        self.Caso.with_user(self.persona).za_enviar(caso.id, "Hola, soy Hillary de D'CASA. ¿Seguimos?")
        caso.sudo()._terminar('perdido', motivo='otro')
        nuevo = self.pasar(partner, conv, lead, persona=self.persona)   # Sofía lo vuelve a pasar a la Zona
        self.arma_sofia()
        self.assertFalse(self.Lote.sudo().search([]), 'un solo intento: no se le escribe primero otra vez')
        por_que = nuevo.sudo()._estado_de_contacto()[nuevo.id]
        self.assertFalse(por_que[0])
        self.assertIn('Ya le escribimos', por_que[1])

    def test_con_el_boton_rojo_el_qr_caido_o_sin_personas_no_se_arma_nada(self):
        self.clientes_nuevos(2)
        self.za._pausar(self.persona)
        self.arma_sofia()
        self.assertFalse(self.Lote.sudo().search([]))
        self.za._reanudar(self.gerente)
        self.salud.return_value = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True,
                                                                            'conectado': False}}}
        self.arma_sofia()
        self.assertFalse(self.Lote.sudo().search([]))
        self.salud.return_value = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True,
                                                                            'conectado': True}}}
        (self.persona | self.persona2).write({'active': False})
        self.arma_sofia()
        self.assertFalse(self.Lote.sudo().search([]), 'sin personas trabajando la Zona no se arma nada')

    def test_armar_de_nuevo_no_repite_y_solo_completa_la_lista_en_borrador(self):
        self.clientes_nuevos(2)
        self.arma_sofia()
        lote = self.lote_de()
        self.arma_sofia()
        self.assertEqual((self.Lote.sudo().search_count([]), len(lote.linea_ids)), (1, 2))
        nuevo = self.clientes_nuevos(1, desde=3)[0][3]
        self.arma_sofia()
        self.assertEqual((self.Lote.sudo().search_count([]), len(lote.linea_ids)), (1, 3))
        self.assertEqual((self.lineas(lote)[-1].caso_id, self.lineas(lote)[-1].secuencia), (nuevo, 3))

    def test_a_quien_se_le_quita_hoy_no_vuelve_hoy_pero_si_manana(self):
        self.clientes_nuevos(2)
        self.arma_sofia()
        lote = self.lote_de()
        linea = self.lineas(lote)[0]
        self.api().za_lote_quitar(linea.id)
        self.arma_sofia()
        self.assertEqual(len(self.lineas(lote)), 2, 'no vuelve a entrar hoy')
        with freeze_time('2026-12-08 15:00:00'):
            self.arma_sofia()
            nueva = self.lote_de()
            self.assertNotEqual(nueva, lote)
            self.assertIn(linea.caso_id, nueva.linea_ids.caso_id)

    def test_lo_que_ya_salio_no_se_vuelve_a_poner_en_la_lista(self):
        self.clientes_nuevos(2)
        self.arma_sofia()
        lote = self.lote_de()
        self.aprobar(lote)
        self.arma_sofia()
        self.assertEqual((self.Lote.sudo().search_count([]), len(lote.linea_ids)), (1, 2))

    def test_sin_el_mensaje_de_gerencia_ese_cliente_no_entra(self):
        self.clientes_nuevos(1)
        self.env['dcasa.za.plantilla'].sudo().search([('clave', '=', 'masivo_interes')]).unlink()
        self.arma_sofia()
        self.assertFalse(self.Lote.sudo().search([]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestVistaPreviaYQuitar(LoteCase):

    def armar_siete(self):
        self.clientes_nuevos(7)
        self.arma_sofia()
        return self.lote_de()

    def test_la_vista_previa_trae_el_mensaje_exacto_de_cada_cliente_y_cuando_sale(self):
        lote = self.armar_siete()
        res = self.api().za_lote_vista_previa(lote.id)
        self.assertEqual((res['total'], res['hay_mas'], len(res['lineas'])), (7, False, 7))
        for fila, linea in zip(res['lineas'], self.lineas(lote), strict=True):
            self.assertEqual(fila['cliente']['nombre'], linea.partner_id.display_name)
            self.assertEqual(fila['texto'], linea.texto, 'lo que de verdad sale: tal cual, sin frase de baja')
            self.assertIn(f'Hola {linea.partner_id.name.split()[0]}', fila['texto'])
        self.assertEqual([f['sale_texto'] for f in res['lineas']][0], 'Sale ahora, al aprobar.')
        self.assertEqual([f['sale_en'] for f in res['lineas']][:3],
                         [None, '2026-12-07T15:12:00Z', '2026-12-07T15:24:00Z'])
        self.assertEqual(res['lineas'][5]['sale_en'], '2026-12-07T16:00:00Z')
        self.assertTrue(res['lineas'][1]['sale_texto'].startswith('Sale el lunes 7 de diciembre de 2026, 10:12 a. m.'))
        plan = res['lote']['plan']
        self.assertEqual((plan['salen_ahora'], plan['sin_lugar']), (1, 0))
        self.assertEqual([(h['hora'], h['cantidad']) for h in plan['por_hora']],
                         [('2026-12-07T15:00:00Z', 5), ('2026-12-07T16:00:00Z', 2)])
        self.assertEqual(self.envios(), [])

    def test_la_vista_previa_se_pagina(self):
        lote = self.armar_siete()
        pagina = self.api().za_lote_vista_previa(lote.id, limite=3, offset=2)
        self.assertEqual((len(pagina['lineas']), pagina['hay_mas'], pagina['total']), (3, True, 7))
        for malo in (0, -1, 1000, True, '3'):
            with self.subTest(limite=malo), self.assertRaises(UserError):
                self.api().za_lote_vista_previa(lote.id, limite=malo)
        for malo in (0, 999999, None, True, '1'):
            with self.subTest(lote_id=malo), self.assertRaises(UserError):
                self.api().za_lote_vista_previa(malo)

    def test_quitar_saca_al_cliente_y_se_nota_en_el_libro(self):
        lote = self.armar_siete()
        linea = self.lineas(lote)[1]
        res = self.api().za_lote_quitar(linea.id)
        conteos = res['lote']['conteos']
        self.assertEqual((res['linea']['estado'], conteos['quitada'], conteos['borrador']), ('quitada', 1, 6))
        evento = self.Evento.search([('caso_id', '=', linea.caso_id.id), ('tipo', '=', 'masivo')])
        self.assertEqual((evento.usuario_id, evento.canal, evento.datos['linea_id']),
                         (self.persona, 'pantalla', linea.id))
        self.aprobar(lote)
        self.assertEqual(linea.estado, 'quitada')
        self.assertFalse(self.Mensaje.sudo().search([('conversacion_id', '=', linea.caso_id.conversacion_id.id)]))
        self.assertEqual(linea.caso_id.etapa, 'nuevo')

    def test_lo_que_ya_salio_no_se_quita_ni_se_quita_dos_veces(self):
        lote = self.armar_siete()
        primera, otra = self.lineas(lote)[0], self.lineas(lote)[1]
        self.api().za_lote_quitar(otra.id)
        with self.assertRaisesRegex(UserError, 'ya no se le puede quitar'):
            self.api().za_lote_quitar(otra.id)
        self.aprobar(lote)
        with self.assertRaisesRegex(UserError, 'ya no se le puede quitar'):
            self.api().za_lote_quitar(primera.id)
        for malo in (0, 999999, True, None):
            with self.subTest(linea_id=malo), self.assertRaises(UserError):
                self.api().za_lote_quitar(malo)

    def test_quien_ve_y_quien_quita(self):
        lote = self.armar_siete()
        linea = self.lineas(lote)[0]
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas, self.portal_de_prueba):
            for metodo, args in (('za_lote_actual', ()), ('za_lote_vista_previa', (lote.id,)),
                                 ('za_lote_quitar', (linea.id,)), ('za_lote_aprobar', (lote.id,)),
                                 ('za_lote_descartar', (lote.id,)), ('za_lote_resultados', (lote.id,)),
                                 ('za_lote_armar', ())):
                with self.subTest(usuario=usuario.name, metodo=metodo), self.assertRaises(AccessError):
                    getattr(self.api(usuario), metodo)(*args)
        # el agente y Gerencia leen; el agente no quita
        for usuario in (self.agente, self.gerente, self.admin):
            self.assertEqual(self.api(usuario).za_lote_vista_previa(lote.id)['total'], 7, usuario.name)
        with self.assertRaises(AccessError):
            self.api(self.agente).za_lote_quitar(linea.id)
        with self.assertRaises(AccessError):
            self.api(self.agente).za_lote_armar()
        self.assertEqual(self.api(self.gerente).za_lote_quitar(linea.id)['linea']['estado'], 'quitada')
        # la otra persona no ve la lista de esta
        with self.assertRaisesRegex(AccessError, 'es de Pamela Zona'):
            self.api(self.persona2).za_lote_vista_previa(lote.id)
        self.assertIsNone(self.api(self.persona2).za_lote_actual()['lote'])

    def test_la_lista_actual_dice_si_puede_aprobarla_quien_la_pide(self):
        self.assertIsNone(self.api().za_lote_actual()['lote'])
        self.assertIn('todavía no armó la lista', self.api().za_lote_actual()['aviso'])
        lote = self.armar_siete()
        mia = self.api().za_lote_actual()
        self.assertEqual((mia['lote']['id'], mia['lote']['puede_aprobar'], mia['limite_por_hora']), (lote.id, True, 5))
        self.assertEqual(mia['lote']['conteos'], {'borrador': 7, 'pendiente': 0, 'programada': 0, 'enviada': 0,
                                                  'quitada': 0, 'saltada': 0, 'total': 7})
        de_gerencia = self.api(self.gerente).za_lote_actual()['lote']
        self.assertEqual((de_gerencia['id'], de_gerencia['puede_aprobar']), (lote.id, False))
        self.assertIn('solo la persona de la Zona', de_gerencia['motivo_no_aprobar'])

    def test_se_puede_pedir_a_sofia_que_arme_la_lista_ahora(self):
        self.clientes_nuevos(2)
        self.clientes_nuevos(1, persona=self.persona2, desde=3)
        res = self.api().za_lote_armar()
        self.assertEqual([lote['persona']['id'] for lote in res['lotes']], [self.persona.id])
        self.assertEqual(res['lotes'][0]['origen'], 'persona')
        self.assertFalse(self.lote_de(self.persona2), 'la persona solo arma la suya')
        todas = self.api(self.gerente).za_lote_armar()
        self.assertEqual({lote['persona']['id'] for lote in todas['lotes']}, {self.persona2.id})
        vacio = self.api().za_lote_armar()
        self.assertEqual(vacio['lotes'], [])
        self.assertIn('No hay nadie a quien escribirle', vacio['aviso'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAprobarElLote(LoteCase):

    def armar(self, cuantos, limite=3):
        self.za.rafaga_por_hora = limite
        self.clientes_nuevos(cuantos)
        self.arma_sofia()
        return self.lote_de()

    def test_la_persona_aprueba_el_primero_sale_ya_y_el_resto_queda_programado_con_su_hora(self):
        lote = self.armar(5, limite=3)
        res = self.aprobar(lote)
        self.assertEqual((res['enviadas'], res['programadas'], res['saltadas'], res['faltan'], res['detenido']),
                         (1, 4, 0, 0, ''))
        self.assertEqual(self.estados(lote), ['enviada'] + ['programada'] * 4)
        self.assertEqual([lin.sale_en and lin.sale_en.isoformat(sep=' ') or None for lin in self.lineas(lote)],
                         [None, '2026-12-07 15:20:00', '2026-12-07 15:40:00', '2026-12-07 16:00:00',
                          '2026-12-07 16:20:00'])
        self.assertEqual((lote.estado, lote.aprobado_por), ('aprobado', self.persona))
        self.assertEqual(len(self.envios()), 1, 'solo el primero le habló al Worker')
        self.assertTrue(self.textos_enviados()[0].startswith("Hola Ana, soy Hillary de D'CASA."))
        self.assertNotIn('BAJA', self.textos_enviados()[0])
        programados = self.Mensaje.sudo().search([('estado_envio', '=', 'programado')], order='programado_para')
        self.assertEqual([m.programado_para.isoformat(sep=' ') for m in programados],
                         ['2026-12-07 15:20:00', '2026-12-07 15:40:00', '2026-12-07 16:00:00', '2026-12-07 16:20:00'])
        self.assertEqual({lin.hora_cupo.isoformat(sep=' ') for lin in lote.linea_ids},
                         {'2026-12-07 15:00:00', '2026-12-07 16:00:00'})
        gastados = {c.hora.isoformat(sep=' '): c.enviados for c in self.Cupo.sudo().search([])}
        self.assertEqual(gastados, {'2026-12-07 15:00:00': 3, '2026-12-07 16:00:00': 2})

    def test_cada_cliente_pasa_por_la_ruta_y_el_libro_de_la_zona(self):
        lote = self.armar(2)
        self.aprobar(lote)
        for linea in lote.linea_ids:
            caso = linea.caso_id
            self.assertEqual(caso.etapa, 'contactado')
            tipos = self.Evento.search([('caso_id', '=', caso.id)]).mapped('tipo')
            self.assertTrue({'primer_mensaje', 'masivo'} <= set(tipos), tipos)
            self.assertTrue(linea.primer_contacto_id, 'ligado al libro de primeros mensajes')
            self.assertEqual(linea.primer_contacto_id.motivo, 'zona')
            self.assertEqual(self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'zona_escribio')]).usuario_id,
                             self.persona)
        resumen = self.Evento.search([('caso_id', '=', False), ('tipo', '=', 'masivo')])
        self.assertIn('aprobó el envío masivo (2 clientes)', resumen.detalle)
        self.assertEqual(resumen.usuario_id, self.persona)

    def test_solo_la_persona_aprueba_y_solo_la_suya(self):
        lote = self.armar(2)
        for usuario in (self.agente, self.gerente, self.admin, self.vendedora, self.caja, self.interno_sin_ventas,
                        self.portal_de_prueba):
            with self.subTest(usuario=usuario.name), self.assertRaises(AccessError):
                self.aprobar(lote, usuario)
        with self.assertRaisesRegex(AccessError, 'es de Pamela Zona'):
            self.aprobar(lote, self.persona2)
        self.assertEqual((lote.estado, self.estados(lote), self.envios()), ('borrador', ['borrador'] * 2, []))
        self.aprobar(lote)
        self.assertEqual(lote.estado, 'aprobado')

    def test_sin_tope_por_hora_en_ajustes_no_se_aprueba(self):
        lote = self.armar(2)
        self.za.rafaga_por_hora = 0
        with self.assertRaisesRegex(UserError, 'clientes por hora'):
            self.aprobar(lote)
        self.assertEqual((lote.estado, self.envios()), ('borrador', []))
        self.assertFalse(self.api().za_lote_actual()['lote']['puede_aprobar'])

    def test_con_el_boton_rojo_o_el_qr_caido_no_se_aprueba(self):
        lote = self.armar(2)
        self.za._pausar(self.persona)
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.aprobar(lote)
        self.za._reanudar(self.gerente)
        self.salud.return_value = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True,
                                                                            'conectado': False}}}
        with self.assertRaisesRegex(UserError, 'no está conectado'):
            self.aprobar(lote)
        self.assertEqual((lote.estado, self.envios(), self.estados(lote)), ('borrador', [], ['borrador'] * 2))

    def test_los_programados_vuelven_a_pasar_el_boton_rojo_a_su_hora(self):
        lote = self.armar(3)
        self.aprobar(lote)
        primero, segundo = self.Mensaje.sudo().search([('estado_envio', '=', 'programado')], order='programado_para')
        self.za._pausar(self.persona)
        self.assertFalse(self.despachar(primero), 'con la Zona pausada no sale')
        self.assertEqual(primero.tipo, 'nota', 'queda como nota interna')
        self.assertEqual(len(self.envios()), 1)
        self.za._reanudar(self.gerente)
        self.assertTrue(self.despachar(segundo), 'reanudada, el siguiente sí sale')
        self.assertEqual(len(self.envios()), 2)

    def test_un_freno_salta_al_cliente_con_su_porque_y_los_demas_salen(self):
        lote = self.armar(4, limite=10)
        lineas = self.lineas(lote)
        lineas[0].partner_id.dcasa_no_contactar = True
        self.Caso.with_user(self.persona).za_enviar(lineas[1].caso_id.id, "Hola, soy Hillary de D'CASA. ¿Seguimos?")
        # (dice que tenía una cotización y ya no hay ninguna)
        lineas[2].sudo().write({'plantilla': 'masivo_cotizacion'})
        res = self.aprobar(lote)
        self.assertEqual((res['enviadas'] + res['programadas'], res['saltadas']), (1, 3))
        self.assertEqual(self.estados(lote), ['saltada', 'saltada', 'saltada', 'enviada'])
        self.assertIn('pidió que no le escribamos', lineas[0].motivo_salto)
        self.assertIn('Ya no es un cliente nuevo', lineas[1].motivo_salto)
        self.assertIn('Ya no tiene una cotización abierta', lineas[2].motivo_salto)
        self.assertEqual(res['faltan'], 0)

    def test_la_guardia_de_salida_que_no_deja_un_mensaje_salta_solo_a_ese_cliente(self):
        lote = self.armar(3, limite=10)

        def guardia(texto, canal='whatsapp_qr', precios_ok=None, **kw):
            if 'Hola Beto' in texto:
                return {'ok': False, 'texto': '', 'quitado': ['algo'], 'avisos': [], 'causa': 'revision'}
            return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}
        self.guardia.side_effect = guardia
        res = self.aprobar(lote)
        self.assertEqual(res['saltadas'], 1)
        beto = self.lineas(lote).filtered(lambda lin: 'Beto' in lin.partner_id.name)
        self.assertEqual(beto.estado, 'saltada')
        self.assertIn('La guardia de salida no dejó enviar', beto.motivo_salto)
        self.assertEqual(sorted(self.estados(lote)), ['enviada', 'programada', 'saltada'])

    def test_si_la_guardia_de_salida_no_contesta_no_se_aprueba_ni_se_envia_nada(self):
        lote = self.armar(2)
        sin_guardia = {'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'}
        self.guardia.side_effect = lambda *a, **k: sin_guardia
        with self.assertRaisesRegex(UserError, 'La guardia de salida no contesta'):
            self.aprobar(lote)
        self.assertEqual((lote.estado, self.estados(lote), self.envios()), ('borrador', ['borrador'] * 2, []))

    def test_un_error_de_todos_detiene_la_aprobacion_y_lo_que_falta_sigue_pendiente(self):
        lote = self.armar(3, limite=10)
        llamadas = []

        def guardia(texto, canal='whatsapp_qr', precios_ok=None, **kw):
            llamadas.append(texto)
            if len(llamadas) > 2:   # la sonda y el primer cliente pasan; después la guardia se cae
                return {'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': 'no_se_pudo_revisar'}
            return {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [], 'causa': None}
        self.guardia.side_effect = guardia
        res = self.aprobar(lote)
        self.assertEqual((res['enviadas'], res['saltadas'], res['faltan']), (1, 0, 2))
        self.assertIn('no_se_pudo_revisar', res['detenido'])
        self.assertEqual(sorted(self.estados(lote)), ['enviada', 'pendiente', 'pendiente'])
        self.guardia.side_effect = lambda texto, *a, **k: {'ok': True, 'texto': texto, 'quitado': [], 'avisos': [],
                                                           'causa': None}
        res = self.aprobar(lote)
        self.assertEqual((res['faltan'], res['detenido']), (0, ''))
        self.assertEqual(len(self.mensajes_de_la_zona()), 3, 'cada cliente recibió un solo mensaje')

    def test_la_aprobacion_sigue_por_tandas_y_nadie_recibe_dos_mensajes(self):
        lote = self.armar(5, limite=10)
        with patch(LINEAS_POR_LLAMADA, 2):
            faltan = [self.aprobar(lote)['faltan'], self.aprobar(lote)['faltan'], self.aprobar(lote)['faltan']]
            self.assertEqual(faltan, [3, 1, 0])
            with self.assertRaisesRegex(UserError, 'No queda nadie por enviar'):
                self.aprobar(lote)
        self.assertEqual(lote.estado, 'aprobado')
        self.assertEqual(len(self.mensajes_de_la_zona()), 5)
        self.assertEqual(self.env['dcasa.primer.contacto'].sudo().search_count([('motivo', '=', 'zona')]), 5)
        self.assertEqual(sorted(set(self.estados(lote))), ['enviada', 'programada'])

    def test_aprobar_dos_veces_no_duplica(self):
        lote = self.armar(2)
        self.aprobar(lote)
        with self.assertRaisesRegex(UserError, 'No queda nadie por enviar'):
            self.aprobar(lote)
        self.assertEqual(len(self.mensajes_de_la_zona()), 2)

    def test_lo_que_ya_gasto_la_rafaga_se_descuenta_del_plan(self):
        self.za.rafaga_por_hora = 3
        lote = self.armar(3)
        extra = self.clientes_nuevos(2, desde=10)
        self.Caso.with_user(self.persona).za_rafaga_enviar(extra[0][3].id, 'Hola, ¿seguimos?', 'propio')
        self.Caso.with_user(self.persona).za_rafaga_enviar(extra[1][3].id, 'Hola, ¿seguimos?', 'propio')
        res = self.aprobar(lote)
        self.assertEqual((res['enviadas'], res['programadas']), (0, 3), 'el lugar que queda es a su minuto, no ya')
        self.assertEqual([lin.sale_en.isoformat(sep=' ') for lin in self.lineas(lote)],
                         ['2026-12-07 15:40:00', '2026-12-07 16:00:00', '2026-12-07 16:20:00'])
        self.assertEqual([lin.hora_cupo.isoformat(sep=' ') for lin in self.lineas(lote)],
                         ['2026-12-07 15:00:00', '2026-12-07 16:00:00', '2026-12-07 16:00:00'])
        self.assertEqual({c.hora.isoformat(sep=' '): c.enviados for c in self.Cupo.sudo().search([])},
                         {'2026-12-07 15:00:00': 3, '2026-12-07 16:00:00': 2})

    def test_fuera_del_horario_laboral_lo_que_sale_espera_a_que_abra_la_tienda(self):
        lote = self.armar(3)
        self.ajustes.write({'horario_inicio': 8.0, 'horario_fin': 17.0, 'dia_domingo': False})
        with freeze_time('2026-12-13 23:00:00'):   # domingo 6:00 p. m. en Panamá
            res = self.aprobar(lote)
            self.assertEqual((res['enviadas'], res['programadas']), (0, 3), 'a esa hora nada sale ya')
            self.assertEqual([lin.sale_en.isoformat(sep=' ') for lin in self.lineas(lote)],
                             ['2026-12-14 13:00:00', '2026-12-14 13:20:00', '2026-12-14 13:40:00'])
        self.assertEqual(self.envios(), [])

    def test_descartar_la_lista_deja_sin_enviar_lo_que_falta(self):
        lote = self.armar(3)
        res = self.api().za_lote_descartar(lote.id)
        self.assertEqual((res['quitados'], res['lote']['estado']), (3, 'descartado'))
        self.assertEqual(self.estados(lote), ['quitada'] * 3)
        with self.assertRaisesRegex(UserError, 'ya se descartó'):
            self.api().za_lote_descartar(lote.id)
        with self.assertRaises(UserError):
            self.aprobar(lote)
        self.assertEqual(self.envios(), [])
        self.assertEqual(self.api().za_lote_actual()['lote'], None)

    def test_los_agentes_no_descartan_ni_aprueban(self):
        lote = self.armar(1)
        with self.assertRaises(AccessError):
            self.api(self.agente).za_lote_descartar(lote.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestMedirElLote(LoteCase):

    def test_respuestas_ventas_y_bajas_por_lote(self):
        self.za.rafaga_por_hora = 50
        lote_listo = self.armar_y_enviar_todo(4)
        ana, beto, carla, diego = (lin.caso_id for lin in self.lineas(lote_listo))
        self.del_cliente(ana.conversacion_id, 'Sí, la quiero', minutos=5)
        carla.conversacion_id._marcar_no_contactar('baja')
        self.Ruta._anotar(beto.partner_id, 'compro', fields.Datetime.now() + timedelta(minutes=30), beto, self.persona)
        res = self.api().za_lote_resultados(lote_listo.id)
        totales = res['totales']
        self.assertEqual((totales['clientes'], totales['enviados'], totales['sin_enviar']), (4, 4, 0))
        self.assertEqual((totales['respuestas'], totales['compraron'], totales['ventas'], totales['bajas']),
                         (1, 1, 1, 1))
        self.assertEqual((totales['tasa_respuesta'], totales['tasa_venta'], totales['tasa_baja']), (25.0, 25.0, 25.0))
        por_cliente = {fila['caso_id']: fila for fila in res['lineas']}
        self.assertTrue(por_cliente[ana.id]['respondio'] and por_cliente[ana.id]['respondio_en'])
        self.assertEqual(por_cliente[beto.id]['ventas'], 1)
        self.assertTrue(por_cliente[carla.id]['baja'])
        self.assertEqual((por_cliente[diego.id]['respondio'], por_cliente[diego.id]['ventas'],
                          por_cliente[diego.id]['baja']), (False, 0, False))

    def armar_y_enviar_todo(self, cuantos):
        """Arma la lista, la aprueba y deja salir los programados (lo que haría el cron cada minuto)."""
        self.clientes_nuevos(cuantos)
        self.arma_sofia()
        lote = self.lote_de()
        self.aprobar(lote)
        for mensaje in self.Mensaje.sudo().search([('estado_envio', '=', 'programado')], order='programado_para'):
            self.despachar(mensaje)
        return lote

    def test_el_campo_calculado_de_cada_renglon_lee_el_libro_y_la_ruta(self):
        lote = self.armar_y_enviar_todo(2)
        ana, beto = self.lineas(lote)
        self.Ruta._anotar(ana.partner_id, 'compro', fields.Datetime.now() + timedelta(minutes=5), ana.caso_id,
                          self.persona)
        self.Ruta._anotar(ana.partner_id, 'compro', fields.Datetime.now() + timedelta(minutes=9), ana.caso_id,
                          self.persona)
        (ana | beto).invalidate_recordset()
        self.assertEqual([(lin.salio, lin.ventas, lin.respondio, lin.baja) for lin in (ana, beto)],
                         [(True, 2, False, False), (True, 0, False, False)])

    def test_una_compra_de_antes_del_mensaje_no_cuenta(self):
        (_p, _c, _l, caso), = self.clientes_nuevos(1)
        self.Ruta._anotar(caso.partner_id, 'compro', fields.Datetime.now() - timedelta(days=3), caso, self.persona)
        self.arma_sofia()
        lote = self.lote_de()
        self.aprobar(lote)
        res = self.api().za_lote_resultados(lote.id)
        self.assertEqual((res['totales']['enviados'], res['totales']['ventas']), (1, 0))

    def test_lo_programado_que_todavia_no_salio_no_cuenta_como_enviado(self):
        self.za.rafaga_por_hora = 2
        self.clientes_nuevos(4)
        self.arma_sofia()
        lote = self.lote_de()
        self.aprobar(lote)
        totales = self.api().za_lote_resultados(lote.id)['totales']
        self.assertEqual((totales['enviados'], totales['por_salir'], totales['no_salieron']), (1, 3, 0))
        with freeze_time('2026-12-07 20:00:00'):   # su hora ya pasó y nadie los despachó
            totales = self.api().za_lote_resultados(lote.id)['totales']
            self.assertEqual((totales['por_salir'], totales['no_salieron']), (0, 3))

    def test_sin_nadie_enviado_las_tasas_quedan_vacias(self):
        self.clientes_nuevos(1)
        self.arma_sofia()
        totales = self.api().za_lote_resultados(self.lote_de().id)['totales']
        self.assertEqual((totales['enviados'], totales['tasa_respuesta'], totales['tasa_venta'], totales['tasa_baja']),
                         (0, None, None, None))

    def test_quien_ve_los_resultados(self):
        self.clientes_nuevos(1)
        self.arma_sofia()
        lote = self.lote_de()
        for usuario in (self.persona, self.agente, self.gerente, self.admin):
            self.assertEqual(self.api(usuario).za_lote_resultados(lote.id)['totales']['clientes'], 1, usuario.name)
        with self.assertRaises(AccessError):
            self.api(self.persona2).za_lote_resultados(lote.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPlantillasDelEnvioMasivo(LoteCase):

    def plantilla(self, clave='masivo_interes'):
        return self.env['dcasa.za.plantilla'].sudo().search([('clave', '=', clave)])

    def test_vienen_de_fabrica_sin_precios_ni_cifras_y_con_la_voz_de_dcasa(self):
        plantillas = self.env['dcasa.za.plantilla'].sudo().search([])
        self.assertEqual(sorted(plantillas.mapped('clave')), ['masivo_apartado', 'masivo_cotizacion', 'masivo_interes'])
        for plantilla in plantillas:
            self.assertNotRegex(plantilla.texto, r'\$|\d{3}', plantilla.clave)
            self.assertIn('{nombre}', plantilla.texto)
            self.assertIn('{firma}', plantilla.texto)
            self.assertIn('{producto}', plantilla.texto)

    def test_no_acepta_claves_que_ese_mensaje_no_sabe_llenar_ni_llaves_sueltas_ni_precios_ni_remate(self):
        plantilla = self.plantilla()
        for texto, error in (
                ('Hola {Nombre}', 'No se sabe llenar'), ('Tu cotización {cotizacion}', 'No se sabe llenar'),
                ('Hola {nombre', 'llave'), ('Hola nombre}', 'llave'), ('Cuesta $899', 'precios ni cifras'),
                ('Sale en 1200 dólares', 'precios ni cifras'), ('¡Es un remate!', 'remate'), ('¡Corre!', 'remate'),
                ('x' * 1001, 'muy largo')):
            with self.subTest(texto=texto[:30]), self.assertRaisesRegex(ValidationError, error):
                plantilla.texto = texto
        plantilla.texto = 'Hola {nombre}, soy {firma}: ¿seguimos con {producto}?'
        self.assertEqual(plantilla.texto[:9], 'Hola {nom')

    def test_gerencia_cambia_el_texto_la_persona_solo_lo_lee_y_la_vendedora_ni_eso(self):
        plantilla = self.plantilla()
        plantilla.with_user(self.gerente).write({'texto': 'Hola {nombre}, soy {firma}. ¿Seguimos con {producto}?'})
        with self.assertRaises(AccessError):
            plantilla.with_user(self.persona).write({'texto': 'Hola'})
        with self.assertRaises(AccessError):
            plantilla.with_user(self.persona).unlink()
        with self.assertRaises(AccessError):
            self.env['dcasa.za.plantilla'].with_user(self.gerente).create({'clave': 'masivo_interes', 'texto': 'x'})
        self.assertTrue(plantilla.with_user(self.persona).texto)
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas, self.portal_de_prueba):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.env['dcasa.za.plantilla'].with_user(usuario).search([])

    def test_el_cambio_de_gerencia_llega_a_la_lista_siguiente(self):
        self.plantilla().texto = 'Buen día {nombre}, te escribe {firma} por {producto}.'
        self.clientes_nuevos(1)
        self.arma_sofia()
        self.assertEqual(self.lineas(self.lote_de()).texto,
                         "Buen día Ana, te escribe Hillary de D'CASA por sofá gris.")

    def test_los_modelos_del_envio_masivo_no_se_escriben_por_rpc(self):
        self.clientes_nuevos(1)
        self.arma_sofia()
        lote = self.lote_de()
        for usuario in (self.persona, self.gerente, self.admin):
            with self.assertRaises(AccessError, msg=usuario.name):
                lote.with_user(usuario).write({'estado': 'aprobado'})
            with self.assertRaises(AccessError, msg=usuario.name):
                self.lineas(lote).with_user(usuario).write({'texto': 'Otro texto'})
            with self.assertRaises(AccessError, msg=usuario.name):
                self.env['dcasa.za.lote'].with_user(usuario).create({'fecha': '2026-12-07'})
            with self.assertRaises(AccessError, msg=usuario.name):
                self.env['dcasa.za.cupo'].with_user(usuario).create({'hora': '2026-12-07 15:00:00'})
        for usuario in (self.vendedora, self.caja):
            for modelo in ('dcasa.za.lote', 'dcasa.za.lote.linea', 'dcasa.za.cupo', 'dcasa.za.tanda'):
                with self.assertRaises(AccessError, msg=f'{usuario.name}: {modelo}'):
                    self.env[modelo].with_user(usuario).search([])
