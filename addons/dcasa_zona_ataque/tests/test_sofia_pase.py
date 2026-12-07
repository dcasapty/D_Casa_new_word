"""Sofía pasa SOLA a la Zona de Ataque (docs/ZONA_DE_ATAQUE.md): sin mandar nada, con su porqué en el historial."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.tests import tagged

from .common import AHORA, ZaCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSofiaPasaALaZona(ZaCase):

    def historial(self, partner, **dominio):
        return self.Propuesta.sudo().search([('tipo', '=', 'pasar_za'), ('partner_id', '=', partner.id)]
                                            + [(c, '=', v) for c, v in dominio.items()])

    # ------------------------------------------------------------------
    # Cuándo pasa
    # ------------------------------------------------------------------

    def test_pasa_sola_al_caliente_pasadas_24_horas_y_no_manda_nada(self):
        partner, conv, lead = self.cliente('Marta Pase', '61006001', horas=30)
        antes = self.Mensaje.sudo().search_count([])
        self.revisar()
        caso = self.caso_de(partner)
        self.assertTrue(caso, 'Sofía lo pasó a la Zona')
        self.assertEqual((caso.etapa, caso.atiende, caso.ingreso_por, caso.origen, caso.motivo_ingreso),
                         ('nuevo', 'espera', 'sofia', 'sofia', 'caliente'))
        self.assertEqual((caso.lead_id, caso.conversacion_oficial_id, caso.vendedora_origen_id),
                         (lead, conv, self.vendedora), 'de ahí sale la firma «soy Hillary»')
        self.assertEqual(caso.firma, 'Hillary')
        self.assertIn(caso.persona_id, self.persona | self.persona2, 'le tocó a una persona de la Zona por turno')
        self.assertFalse(conv.dcasa_za_caso_id.id != caso.id, 'el chat oficial queda ligado al caso')
        # NO se mandó ningún mensaje por eso
        self.assertFalse(self.envios())
        self.assertEqual(self.Mensaje.sudo().search_count([]), antes)
        self.assertFalse(caso.conversacion_id, 'el chat del QR nace con el primer mensaje')
        # Queda en el historial de Sofía, ya aplicado, con el porqué
        pase = self.historial(partner)
        self.assertEqual((pase.estado, pase.accion, pase.cola, pase.resuelta_por), ('aplicada', 'pasar_za', 'ataque',
                                                                                    self.env['res.users']))
        self.assertIn('Preguntó y no cerró', pase.motivo)
        self.assertFalse(pase.usuario_id, 'lo que es de la Zona no es de una vendedora')
        self.assertFalse(self.propuestas(partner_id=partner.id, tipo='pasar_za'), 'nunca queda pendiente')
        # Libro y ruta
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')]).canal, 'sofia')
        hitos = set(self.Ruta.search([('caso_id', '=', caso.id)]).mapped('hito'))
        self.assertTrue({'llego_juan', 'vencio_ventana', 'entro_zona'} <= hitos, hitos)

    def test_con_la_ventana_abierta_todavia_no(self):
        partner, _conv, _lead = self.cliente('Rita Reciente', '61006002', horas=20)
        self.revisar()
        self.assertFalse(self.caso_de(partner))
        self.assertFalse(self.historial(partner), 'no hay nada que dejar escrito si todavía no toca')

    def test_se_usan_las_24_horas_de_verdad_y_no_las_23_de_los_textos(self):
        partner, _conv, _lead = self.cliente('Rita Veintitres', '61006003', horas=23.5)
        self.revisar()
        self.assertFalse(self.caso_de(partner), 'a las 23 y media todavía se le puede contestar por el oficial')
        otro, _c, _l = self.cliente('Rita Veinticuatro', '61006004', horas=24.5)
        self.revisar()
        self.assertTrue(self.caso_de(otro))

    def test_sin_personas_trabajando_la_zona_todo_sigue_como_siempre(self):
        (self.persona | self.persona2).write({'active': False})
        partner, _conv, _lead = self.cliente('Sin Personas', '61006005', horas=30)
        self.revisar()
        self.assertFalse(self.caso_de(partner))
        self.assertTrue(self.propuestas(partner_id=partner.id, tipo='seguir_qr'),
                        'sin Zona, las vendedoras siguen recibiendo «Seguir por WhatsApp de seguimiento»')

    def test_no_pasa_a_quien_pidio_que_no_lo_contacten(self):
        partner, _conv, _lead = self.cliente('No Molestar', '61006006', horas=30)
        partner.dcasa_no_contactar = True
        self.revisar()
        self.assertFalse(self.caso_de(partner))

    def test_no_pasa_a_un_empleado(self):
        _partner, conv, lead = self.cliente('Empleada Prueba', '61006007', horas=30)
        ficha = self.vendedora2.partner_id   # una ficha del equipo (usuario interno) que escribió por WhatsApp
        self.assertIn(ficha, self.env['res.partner']._dcasa_contactos_del_equipo())
        conv.partner_id = ficha
        lead.partner_id = ficha
        self.revisar()
        self.assertFalse(self.caso_de(ficha))

    def test_no_pasa_si_juan_esta_por_escribirle(self):
        partner, conv, _lead = self.cliente('Juan Va', '61006008', horas=30)
        conv.seguimiento_proximo = conv.ultima_actividad.replace(year=2026, month=12, day=7, hour=16)
        self.revisar()
        self.assertFalse(self.caso_de(partner), 'Juan va a escribirle en las próximas 2 horas: se le deja')

    # ------------------------------------------------------------------
    # La vendedora que lo atiende
    # ------------------------------------------------------------------

    def test_nunca_mientras_una_vendedora_lo_atiende(self):
        partner, conv, _lead = self.cliente('Con Vendedora', '61006009', horas=100, estado='humano', autor='cliente',
                                            asignada=self.vendedora)
        self.escribio_la_vendedora(conv, 72)
        self.revisar()
        self.assertFalse(self.caso_de(partner), 'sin el ajuste de días, mientras ella lo tenga no pasa')

    def test_si_la_vendedora_lleva_mas_dias_de_los_del_ajuste_sin_escribir_si_pasa(self):
        self.za.dias_sin_escribir_vendedora = 2
        partner, conv, _lead = self.cliente('Abandonada', '61006010', horas=100, estado='humano', autor='cliente',
                                            asignada=self.vendedora)
        self.escribio_la_vendedora(conv, 72)   # hace 3 días
        reciente, conv2, _l2 = self.cliente('Atendida Ayer', '61006011', horas=100, estado='humano', autor='cliente',
                                            asignada=self.vendedora)
        self.escribio_la_vendedora(conv2, 20)   # hace menos de un día
        self.revisar()
        self.assertTrue(self.caso_de(partner), 'lleva 3 días sin escribirle: pasa')
        self.assertFalse(self.caso_de(reciente), 'le escribió ayer: lo atiende')

    # ------------------------------------------------------------------
    # Fríos, anuncios, cotizaciones
    # ------------------------------------------------------------------

    def test_un_frio_sin_intencion_se_descarta_con_su_motivo_en_el_historial(self):
        partner, conv, _lead = self.cliente('Frio Sin Nada', '61006012', temperatura=CRM.FRIO, horas=30)
        self.del_cliente(conv, 'Hola buenas tardes', minutos=-1800)
        self.revisar()
        self.assertFalse(self.caso_de(partner))
        descarte = self.historial(partner)
        self.assertEqual((descarte.estado, descarte.accion, descarte.cola), ('descartada', 'descartar_za', 'ataque'))
        self.assertIn('intención de compra', descarte.motivo)
        self.revisar()
        self.assertEqual(len(self.historial(partner)), 1, 'no vuelve a escribir lo mismo cada día')

    def test_un_frio_con_intencion_entra(self):
        partner, conv, _lead = self.cliente('Frio Pregunta', '61006013', temperatura=CRM.FRIO, horas=30)
        self.del_cliente(conv, '¿Cuánto cuesta la cama queen? ¿Hacen envíos?', minutos=-1800)
        self.revisar()
        caso = self.caso_de(partner)
        self.assertEqual(caso.motivo_ingreso, 'intencion')
        self.assertIn('precio', caso.motivo_texto.lower())

    def test_las_senales_que_agrega_la_duena_cuentan(self):
        partner, conv, _lead = self.cliente('Frio Cuotas', '61006014', temperatura=CRM.FRIO, horas=30)
        self.del_cliente(conv, '¿Aceptan tarjeta?', minutos=-1800)
        self.revisar()
        self.assertFalse(self.caso_de(partner))
        # ahora la dueña agrega la señal, y el cliente vuelve a escribir (otro mensaje: se vuelve a mirar)
        self.za.senales_extra = 'aceptan tarjeta'
        self.del_cliente(conv, '¿Aceptan tarjeta?', minutos=-1700)
        self.revisar()
        self.assertTrue(self.caso_de(partner))

    def test_un_cliente_de_anuncios_sin_intencion_se_descarta_aunque_este_caliente(self):
        campana = self.env['utm.campaign'].create({'name': 'Campaña de anuncios Navidad'})
        partner, conv, lead = self.cliente('De Anuncios', '61006015', temperatura=CRM.CALIENTE, horas=30)
        lead.campaign_id = campana
        self.del_cliente(conv, 'Hola', minutos=-1800)
        self.revisar()
        self.assertFalse(self.caso_de(partner))
        self.assertEqual(self.historial(partner).estado, 'descartada')

    def test_con_una_cotizacion_sin_pagar_entra_aunque_sea_frio_y_no_pregunte(self):
        partner, conv, lead = self.cliente('Cotizada Fria', '61006016', temperatura=CRM.FRIO, horas=30)
        self.cotizacion(partner, lead)
        self.revisar()
        self.assertEqual(self.caso_de(partner).motivo_ingreso, 'cotizacion')

    # ------------------------------------------------------------------
    # Una vez
    # ------------------------------------------------------------------

    def test_un_cliente_no_tiene_dos_casos_abiertos(self):
        partner, _conv, _lead = self.cliente('Una Sola Vez', '61006017', horas=30)
        self.revisar()
        self.revisar()
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id)]), 1)
        self.assertEqual(len(self.historial(partner)), 1)

    def test_el_que_ya_paso_por_la_zona_no_vuelve_hasta_que_vuelva_a_escribir(self):
        partner, conv, _lead = self.cliente('Volvio Luego', '61006018', horas=30)
        self.revisar()
        caso = self.caso_de(partner)
        caso._terminar('perdido', motivo='no_le_interesa')
        self.revisar()
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id)]), 1, 'no vuelve solo')
        self.del_cliente(conv, 'Ya lo pensé, ¿me das el precio?', minutos=-1380)   # 23 h: la ventana se abrió
        conv.ultimo_mensaje_cliente = conv.ultimo_mensaje_cliente.replace(day=5)   # y se volvió a cerrar
        self.revisar()
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id)]), 1)

    # ------------------------------------------------------------------
    # La cola «ataque» de Sofía
    # ------------------------------------------------------------------

    def test_llamar_y_seguir_de_un_cliente_de_la_zona_salen_en_la_cola_ataque(self):
        partner, conv, _lead = self.cliente('Cola Ataque', '61006019', horas=30, estado='humano', autor='cliente')
        self.revisar()
        caso = self.caso_de(partner)
        self.assertTrue(caso, 'sin vendedora que lo atienda, pasa')
        propuestas = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuestas.mapped('tipo'), ['seguir_qr'])
        self.assertEqual((propuestas.cola, propuestas.usuario_id.id), ('ataque', False))
        # La vendedora no ve nada de esto; la persona de la Zona, sí
        self.assertFalse([f for f in self.Sofia.with_user(self.vendedora).panel()['propuestas']
                          if f['partner_id'] == partner.id])
        self.assertTrue([f for f in self.Sofia.with_user(self.persona).panel()['propuestas']
                         if f['partner_id'] == partner.id])
        # Y sale con el nombre de la vendedora original, no con el de la persona
        texto = self.Sofia._texto(propuestas, self.persona)
        self.assertIn('Soy Hillary de D', texto)

    def test_lo_demas_que_sofia_le_proponia_a_la_vendedora_de_ese_cliente_ya_no_sale(self):
        partner, conv, lead = self.cliente('Sin Vence', '61006020', horas=30)
        orden = self.cotizacion(partner, lead)
        from datetime import timedelta

        from odoo import fields
        orden.validity_date = fields.Date.today() + timedelta(days=1)
        self.revisar()
        self.assertTrue(self.caso_de(partner))
        self.assertFalse(self.propuestas(partner_id=partner.id, tipo='vence'),
                         'la cotización que vence ya no se la recuerda la vendedora')

    def test_con_la_zona_trabajando_seguir_por_el_qr_ya_no_se_le_propone_a_las_vendedoras(self):
        partner, conv, _lead = self.cliente('De La Vendedora', '61006021', horas=30, estado='humano', autor='cliente',
                                            asignada=self.vendedora)
        self.revisar()
        self.assertFalse(self.caso_de(partner), 'la atiende una vendedora')
        propuestas = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuestas.mapped('tipo'), ['llamar'], 'solo «Llámalo»: el QR es de la Zona')
        self.assertEqual(propuestas.cola, 'ventas')
        self.assertEqual(propuestas.usuario_id, self.vendedora)

    def test_el_resumen_de_telegram_y_revisar_ahora_respetan_la_cola(self):
        partner, _conv, _lead = self.cliente('Telegram Cola', '61006022', horas=30, estado='humano', autor='cliente')
        self.revisar()
        pendientes_de_ventas = self.Propuesta.sudo().search([('estado', '=', 'pendiente'), ('cola', '=', 'ventas')])
        self.assertFalse(pendientes_de_ventas.filtered(lambda p: p.partner_id == partner))
        panel_gerencia = self.Sofia.with_user(self.gerente).panel()
        self.assertFalse([f for f in panel_gerencia['propuestas'] if f['partner_id'] == partner.id],
                         'Gerencia ve la cola de ventas en la pantalla de Sofía; lo de la Zona, en la Zona')

    def test_no_pasa_a_quien_ya_compro(self):
        partner, _conv, _lead = self.cliente('Ya Compro Pase', '61006020', horas=30)
        with patch.object(type(self.env['res.partner']), '_dcasa_conv_ya_compro', return_value=True):
            self.revisar()
        self.assertFalse(self.caso_de(partner), 'quien ya compró es cliente: la Zona no lo persigue')
        self.revisar()
        self.assertTrue(self.caso_de(partner), 'y sin la compra, el mismo cliente sí pasa')
