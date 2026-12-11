"""Sin tope de personas nuevas de punta a punta en Odoo, y el contador «Primeros mensajes hoy» de la pantalla.

La dueña quitó el tope diario de personas nuevas del WhatsApp de seguimiento («asumimos el riesgo de bloqueo y nosotros
controlamos el número»). Con «Personas nuevas por día» de la Zona vacío (0) y «Primeros mensajes por día» de Juan en
0 o en un número grande, 45 primeros mensajes en un día salen TODOS enseguida: ninguno queda «fallido» por tope ni se
programa para mañana. El contador cuenta solo lo que de verdad salió hoy (día de Panamá) y, si hay tope, dice «N de M».
"""
from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.tests import tagged

from .common import AHORA
from .common_envios import EnviosCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
PRIMEROS = 45   # más que el tope de fábrica de Juan (10), que el del puente (15) y que los 40 de «más de 40 en un día»


class SinTopeCase(EnviosCase):

    def casos_nuevos(self, cuantos, desde=1):
        """``cuantos`` clientes de la Zona sin ningún mensaje todavía (celulares 6120-0001, 6120-0002…)."""
        casos = self.Caso
        for n in range(desde, desde + cuantos):
            partner, conv, lead = self.cliente(f'Zzsintope Cliente {n}', f'6120{n:04d}', horas=30)
            casos |= self.pasar(partner, conv, lead, persona=self.persona)
        return casos

    def escribir_a(self, casos, usuario=None):
        za = self.Caso.with_user(usuario or self.persona)
        return [za.za_enviar(caso.id, SALUDO) for caso in casos]

    def salientes(self, casos):
        return self.Mensaje.sudo().search([
            ('conversacion_id', 'in', casos.sudo().conversacion_id.ids), ('tipo', '=', 'mensaje'),
            ('direccion', '=', 'saliente')])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSinTopeDePuntaAPunta(SinTopeCase):

    def test_45_primeros_mensajes_con_el_tope_en_cero_ninguno_falla_ni_se_programa_para_manana(self):
        self.ajustes.qr_primeros_por_dia = 0           # el de Juan: 0 = sin tope
        self.assertEqual((self.za.primeros_por_dia, self.za.minutos_entre_primeros), (0, 0), 'el de la Zona, vacío')
        casos = self.casos_nuevos(PRIMEROS)
        resultados = self.escribir_a(casos)

        self.assertTrue(all(r['enviado'] and not r['programado'] and not r['programado_para'] for r in resultados),
                        [r for r in resultados if not r['enviado'] or r['programado']][:3])
        mensajes = self.salientes(casos)
        self.assertEqual(len(mensajes), PRIMEROS)
        self.assertEqual(set(mensajes.mapped('estado_envio')), {'enviado'}, 'ninguno fallido ni programado')
        self.assertFalse(any(mensajes.mapped('error_envio')))
        self.assertEqual(len(self.envios()), PRIMEROS, 'los 45 salieron por el Worker')
        libro = self.env['dcasa.primer.contacto'].search([('partner_id', 'in', casos.partner_id.ids)])
        self.assertEqual((len(libro), set(libro.mapped('motivo'))), (PRIMEROS, {'zona'}), 'cada uno quedó en el libro')
        self.assertFalse(any(libro.mapped('sale_en')), 'ninguno sale «después»')
        self.assertEqual(len(libro._vigentes()), PRIMEROS)
        self.assertIsNone(self.Conversacion._za_cuando_sale(), 'el día no se da por lleno: el 46 sale enseguida')
        # El contador de la pantalla
        estado = self.Caso.with_user(self.persona).za_estado()
        self.assertEqual((estado['primeros_hoy'], estado['primeros_por_dia']), (PRIMEROS, None))
        self.assertEqual(self.Caso.with_user(self.persona).za_cola()['estado']['primeros_hoy'], PRIMEROS)

    def test_con_el_tope_de_juan_en_300_como_en_produccion_y_el_de_la_zona_vacio_tampoco_frena_a_la_zona(self):
        self.ajustes.write({'qr_primeros_por_dia': 300, 'qr_minutos_entre_primeros': 0})
        casos = self.casos_nuevos(PRIMEROS)
        resultados = self.escribir_a(casos)
        self.assertTrue(all(r['enviado'] and not r['programado'] for r in resultados))
        self.assertEqual(set(self.salientes(casos).mapped('estado_envio')), {'enviado'})
        # y el tope de Juan (300) sigue siendo el de las vendedoras: con 45 hoy, todavía caben
        self.assertIsNone(self.Conversacion._dcasa_cuando_sale(self.ajustes))
        self.ajustes.qr_primeros_por_dia = 40
        self.assertIsNotNone(self.Conversacion._dcasa_cuando_sale(self.ajustes), 'con 40 y 45 hechos, está lleno')

    def test_con_un_tope_de_la_zona_lo_que_no_cabe_se_programa_y_el_contador_dice_n_de_m(self):
        self.za.primeros_por_dia = 3
        casos = self.casos_nuevos(5)
        resultados = self.escribir_a(casos)
        self.assertEqual([bool(r['enviado']) for r in resultados], [True, True, True, False, False])
        self.assertEqual([bool(r['programado']) for r in resultados], [False, False, False, True, True])
        self.assertEqual(set(self.salientes(casos[:3]).mapped('estado_envio')), {'enviado'})
        self.assertEqual(set(self.salientes(casos[3:]).mapped('estado_envio')), {'programado'})
        estado = self.Caso.with_user(self.persona).za_estado()
        self.assertEqual((estado['primeros_hoy'], estado['primeros_por_dia']), (3, 3), 'lo programado no cuenta hoy')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElContadorDePrimerosHoy(SinTopeCase):

    def test_cuenta_los_enviados_y_no_los_fallidos_ni_los_programados(self):
        casos = self.casos_nuevos(3)
        self.escribir_a(casos[:1])                                    # sale
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': False, 'error': 'puente caído'}, 502)
        self.escribir_a(casos[1:2])                                   # no salió: queda «por enviar»
        self.assertEqual(self.salientes(casos[1:2]).estado_envio, 'por_enviar')
        self.assertEqual(self.Caso.with_user(self.persona).za_estado()['primeros_hoy'], 1)
        # un tercero PROGRAMADO para dentro de dos horas: tampoco cuenta todavía
        self.za.primeros_por_dia = 1
        self.escribir_a(casos[2:3])
        self.assertEqual(self.Caso.with_user(self.persona).za_estado()['primeros_hoy'], 1)
        # el «por enviar» sale en el reintento: ahora sí cuenta
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': True, 'id_mensaje': 'wamid.za.reintento'})
        with freeze_time('2026-12-07 15:30:00'), self.peticion_real():
            self.Mensaje._cron_reintentar_envios()
        self.assertEqual(self.salientes(casos[1:2]).estado_envio, 'enviado')
        self.assertEqual(self.Caso.with_user(self.persona).za_estado()['primeros_hoy'], 2)

    def test_el_dia_es_el_de_panama(self):
        casos = self.casos_nuevos(2)
        self.escribir_a(casos)
        asiento = self.env['dcasa.primer.contacto'].search([('partner_id', '=', casos[0].partner_id.id)])
        # AHORA = lunes 7 de diciembre, 10:00 a. m. en Panamá. Uno se anotó el domingo a las 11:59 p. m. de Panamá.
        self.env.cr.execute('UPDATE dcasa_primer_contacto SET create_date = %s WHERE id = %s',
                            ('2026-12-07 04:59:00', asiento.id))
        asiento.invalidate_recordset()
        self.assertEqual(self.Caso.with_user(self.persona).za_estado()['primeros_hoy'], 1)

    def test_viaja_solo_el_numero_a_la_persona_a_gerencia_y_al_agente(self):
        self.escribir_a(self.casos_nuevos(2))
        for usuario in (self.persona, self.gerente, self.agente):
            with self.subTest(usuario=usuario.name):
                estado = self.Caso.with_user(usuario).za_estado()
                self.assertIs(type(estado['primeros_hoy']), int)
                self.assertEqual(estado['primeros_hoy'], 2)
                self.assertIn('primeros_por_dia', estado)
        cola = self.Caso.with_user(self.persona).za_cola()['estado']
        self.assertEqual((cola['primeros_hoy'], cola['primeros_por_dia']), (2, None))

    def test_con_tope_la_cola_trae_tambien_el_tope_para_que_la_pantalla_diga_n_de_m(self):
        self.za.primeros_por_dia = 40
        self.escribir_a(self.casos_nuevos(2))
        cola = self.Caso.with_user(self.persona).za_cola()['estado']
        self.assertEqual((cola['primeros_hoy'], cola['primeros_por_dia']), (2, 40))
