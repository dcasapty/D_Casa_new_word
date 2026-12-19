"""Cerrar la venta: cuando Caja confirma el pago, el caso se cierra y la venta VUELVE al panel de ventas, repartida
PAREJO a una vendedora que coordina la entrega por el mismo QR. Un error del cierre nunca rompe un pago."""
from datetime import date, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"


class CierreDeVentaCase(CierreCase):

    def venta_pagada_por_caja(self, nombre='Marta Cierre', celular='61010001', pagar=True, monto=None, con_chat=True,
                              **kw):
        """Un caso con su venta atribuida a la Zona, confirmada y facturada; con ``pagar``, Caja ya cobró."""
        partner, conv, lead, caso = self.caso_de_persona(nombre, celular, **kw)
        orden = self.confirmada(self.cotizada(caso))
        factura = self.facturada(orden)
        if con_chat:
            self.za.za_enviar(caso.id, SALUDO)
        if pagar:
            self.cobra_caja(factura, monto)
        caso.invalidate_recordset()
        return caso, orden, factura

    def estado(self, caso):
        caso.invalidate_recordset()
        return caso.etapa


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAlConfirmarCajaElPago(CierreDeVentaCase):

    def test_el_pago_cierra_el_caso_y_devuelve_la_venta_al_panel_de_ventas(self):
        avisos = self.telegram(self.persona, self.vendedora, self.vendedora2, self.caja)
        caso, orden, factura = self.venta_pagada_por_caja()
        self.assertEqual(caso.etapa, 'cerrado')
        self.assertTrue(caso.cerrado_en)
        self.assertFalse(caso.reclamado_por, 'se suelta el candado de turno')
        self.assertTrue(orden.dcasa_za_cerrada_en, 'la venta ya se devolvió')
        entrega = caso.entrega_id
        self.assertIn(entrega, self.env['dcasa.reparto']._vendedoras(), 'solo una vendedora recibe la entrega')
        self.assertNotIn(entrega, self.persona | self.agente, 'la persona de la Zona no se queda con la logística')
        self.assertEqual(orden.user_id, entrega, 'la venta queda a nombre de quien coordina la entrega')
        # El libro y la ruta del cliente
        self.assertEqual(self.eventos(caso, 'venta').mapped('datos')[0]['orden_id'], orden.id)
        self.assertEqual(len(self.eventos(caso, 'cierre')), 1)
        (asignacion,) = self.eventos(caso, 'asignacion').filtered(lambda e: (e.datos or {}).get('entrega'))
        self.assertEqual(asignacion.usuario_id, entrega)
        compro = self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'compro')])
        self.assertEqual((compro.orden_id, compro.canal_de_compra, compro.usuario_id), (orden, 'chat', self.persona))
        # Los avisos (salen después del commit): «te tocó la entrega» a ella, el cierre a la persona
        self.entregar_avisos()
        para_ella = [t for _chat, t in avisos if 'Te tocó la entrega' in t]
        self.assertEqual(len(para_ella), 1)
        self.assertIn('Marta Cierre', para_ella[0])
        self.assertIn(orden.name, para_ella[0])
        para_la_persona = [t for _chat, t in avisos if 'Caja confirmó el pago' in t]
        self.assertEqual(len(para_la_persona), 1)
        self.assertTrue(orden.activity_ids.filtered(lambda a: a.user_id == entrega and 'entrega' in a.summary))

    def test_la_vendedora_de_la_entrega_escribe_por_el_mismo_qr_y_las_demas_no_lo_ven(self):
        caso, orden, _f = self.venta_pagada_por_caja()
        chat, entrega = caso.conversacion_id, caso.entrega_id
        otras = (self.vendedora | self.vendedora2) - entrega
        self.assertEqual(self.Conversacion.with_user(entrega).search([('id', '=', chat.id)]), chat)
        self.assertEqual(chat.asignada_a, entrega)
        self.assertEqual(chat.estado, 'humano', 'Juan calla mientras ella coordina')
        for otra in otras:
            self.assertFalse(self.Conversacion.with_user(otra).search([('id', '=', chat.id)]), otra.name)
        resultado = self.Conversacion.with_user(entrega).enviar_respuesta(
            chat.id, 'Hola, ¿cuándo te queda bien la entrega?')
        self.assertTrue(resultado['enviado'])
        self.assertEqual(self.envios()[-1]['canal'], 'whatsapp_qr')
        self.assertIn('entrega', self.envios()[-1]['texto'])
        textos = [m.texto or '' for m in self.mensajes_de(chat, entrega)]
        self.assertTrue(any(t.startswith('Buenos días, soy Hillary') for t in textos), 've lo que ya se habló')
        self.assertTrue(chat.mensaje_ids.filtered(lambda m: 'La Zona cerró la venta' in (m.texto or '')))

    def test_el_reparto_es_parejo_y_queda_en_el_libro_del_reparto(self):
        recibieron = []
        for n in range(3):
            caso, orden, _f = self.venta_pagada_por_caja(f'Cliente {n}', f'6102000{n}')
            recibieron.append(caso.entrega_id)
        self.assertEqual(len(set(recibieron)), 3, 'cada vendedora recibió una antes de que se repita ninguna')
        self.assertEqual(set(recibieron), set(self.env['dcasa.reparto']._vendedoras()))
        caso, _o, _f = self.venta_pagada_por_caja('Cliente 3', '61020003')
        self.assertEqual(caso.entrega_id, recibieron[0], 'la cuarta vuelve a quien llevaba más tiempo sin recibir')
        filas = self.env['dcasa.reparto'].search([('regla', '=', 'parejo'), ('conversacion_id', '=',
                                                                             caso.conversacion_id.id)])
        self.assertEqual(filas.usuario_id, caso.entrega_id)

    def test_su_vendedora_de_siempre_gana_como_en_el_reparto_de_hoy(self):
        partner, conv, lead, caso = self.caso_de_persona('Cliente Conocida', '61020010')
        self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': 'za.conocida.1', 'direccion': 'saliente', 'autor': 'vendedora',
            'tipo': 'mensaje', 'texto': 'Hola, soy Luisa', 'estado_envio': 'enviado',
            'usuario_id': self.vendedora2.id, 'ts': fields.Datetime.now() - timedelta(days=2)})
        orden = self.confirmada(self.cotizada(caso))
        self.za.za_enviar(caso.id, SALUDO)
        self.cobra_caja(self.facturada(orden))
        caso.invalidate_recordset()
        self.assertEqual(caso.entrega_id, self.vendedora2, 'ya había atendido a ese cliente hace pocos días')
        self.assertEqual(orden.user_id, self.vendedora2)

    def test_el_gancho_corre_una_sola_vez_por_venta(self):
        avisos = self.telegram(self.vendedora, self.vendedora2, self.caja)
        caso, orden, factura = self.venta_pagada_por_caja(monto=None, pagar=False)
        total = factura.amount_total
        self.cobra_caja(factura, round(total * 0.5, 2))
        self.assertEqual(self.estado(caso), 'cerrado', 'el primer pago confirmado cierra el caso')
        entrega = caso.entrega_id
        self.cobra_caja(factura)   # el resto del pago
        self.assertEqual(caso.entrega_id, entrega)
        self.assertEqual(len(self.eventos(caso, 'venta')), 1)
        self.assertEqual(len(self.eventos(caso, 'cierre')), 1)
        self.assertEqual(self.Ruta.search_count([('caso_id', '=', caso.id), ('hito', '=', 'compro')]), 1)
        self.entregar_avisos()
        self.assertEqual(len([t for _c, t in avisos if 'Te tocó la entrega' in t]), 1)
        # y llamarlo a mano otra vez no hace nada
        self.assertTrue(caso._al_cerrarse_la_venta(orden)['ya_estaba'])

    def test_el_gancho_devuelve_lo_que_paso_para_que_la_medicion_lo_extienda(self):
        caso, orden, _f = self.venta_pagada_por_caja(pagar=False)
        self.assertFalse(orden.dcasa_za_cerrada_en)
        resultado = caso._al_cerrarse_la_venta(orden)
        self.assertEqual((resultado['ya_estaba'], resultado['cerrado'], resultado['orden_id']), (False, True, orden.id))
        self.assertEqual(resultado['entrega'], caso.entrega_id)
        self.assertEqual(set(resultado), {'ya_estaba', 'cerrado', 'descartado', 'orden_id', 'entrega'})
        self.assertFalse(resultado['descartado'])

    def test_una_venta_de_otro_caso_o_de_un_caso_perdido_no_se_cierra(self):
        caso, orden, _f = self.venta_pagada_por_caja(pagar=False)
        otro = self.caso_de_persona('Otra Persona', '61020030')[3]
        with self.assertRaisesRegex(UserError, 'otro caso'):
            otro._al_cerrarse_la_venta(orden)
        perdido = self.caso_de_persona('Perdida Persona', '61020031')[3]
        perdido._terminar('perdido', motivo='otro')
        ajena = self.cotizada(self.caso_de_persona('Tercera Persona', '61020032')[3])
        ajena.dcasa_za_caso_id = False
        # Una venta de otro cliente no se le cierra a nadie (aunque el caso esté descartado: revisión de dinero A1)
        with self.assertRaisesRegex(UserError, 'no es de'):
            perdido._al_cerrarse_la_venta(ajena)

    def test_no_calcula_ni_paga_comisiones(self):
        antes = self.env['dcasa.vend.comision'].search_count([])
        self.venta_pagada_por_caja()
        self.assertEqual(self.env['dcasa.vend.comision'].search_count([]), antes)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnErrorDelCierreNoRompeElPago(CierreDeVentaCase):

    def test_si_el_cierre_falla_el_pago_queda_hecho_y_el_caso_abierto(self):
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        with patch.object(type(caso), '_al_cerrarse_la_venta', side_effect=RuntimeError('algo se rompió')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.cierre_pago', 'ERROR') as registro:
            pagos = self.cobra_caja(factura)
        self.assertTrue(pagos)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual(self.estado(caso), 'cotizado', 'el caso sigue abierto: se cierra a mano')
        self.assertFalse(orden.dcasa_za_cerrada_en)
        self.assertIn('no se pudo cerrar la venta', registro.output[0])

    def test_si_la_entrega_falla_el_caso_queda_cerrado_y_el_pago_hecho(self):
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        with patch.object(type(caso), '_za_elegir_vendedora', side_effect=RuntimeError('sin reparto')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.cierre_caso', 'ERROR'):
            self.cobra_caja(factura)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual(self.estado(caso), 'cerrado')
        self.assertFalse(caso.entrega_id)
        self.assertFalse(orden.dcasa_za_cerrada_en, 'sin entrega no se da por devuelta: un cron la reintenta (M2)')

    def test_un_error_de_aviso_tampoco_rompe_nada(self):
        self.telegram(self.vendedora, self.vendedora2, self.caja)
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        with patch.object(type(self.env['brian.telegram.enlace']), '_enviar', side_effect=RuntimeError('Telegram no')):
            self.cobra_caja(factura)
        self.assertEqual(self.estado(caso), 'cerrado')
        self.assertTrue(caso.entrega_id)

    def test_la_venta_de_otra_vendedora_pagada_con_el_caso_abierto_tambien_es_de_la_zona(self):
        """Regla del dueño (2026-12-18, caso real: la cotización la armó Juan a nombre de un vendedor y Caja cobró
        directo en la factura): si el cliente tiene su caso abierto en la Zona, la venta pagada cuenta para la Zona y
        el caso se cierra solo. La vendedora dueña de la venta la conserva."""
        partner, _conv, lead, caso = self.caso_de_persona()
        ajena = self.confirmada(self.cotizacion(partner, lead))
        duena = ajena.user_id
        self.cobra_caja(self.facturada(ajena))
        self.assertEqual(self.estado(caso), 'cerrado')
        self.assertEqual(ajena.dcasa_za_caso_id, caso)
        self.assertTrue(ajena.dcasa_za_cerrada_en)
        self.assertEqual(ajena.user_id, duena, 'la venta que ya era de otra vendedora sigue siendo suya')
        compro = self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'compro')])
        self.assertEqual(compro.orden_id, ajena)

    def test_sin_caso_abierto_o_pagada_antes_del_pase_no_pasa_por_aqui(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        caso._terminar('perdido', motivo='otro')
        ajena = self.confirmada(self.cotizacion(partner, lead))
        factura = self.facturada(ajena)
        with patch.object(type(caso), '_al_cerrarse_la_venta') as gancho:
            self.cobra_caja(factura)
        self.assertFalse(gancho.called, 'un caso descartado no se queda con la venta')
        self.assertFalse(ajena.dcasa_za_caso_id)
        otro, _c, otro_lead, otro_caso = self.caso_de_persona('Cliente De Antes', '61030010')
        vieja = self.confirmada(self.cotizacion(otro, otro_lead))
        self.cobra_caja(self.facturada(vieja), fecha=fields.Date.today() - timedelta(days=2))
        self.assertEqual(self.estado(otro_caso), 'nuevo', 'un cobro de antes del pase no es mérito de la Zona')
        self.assertFalse(vieja.dcasa_za_caso_id)

    def test_sin_vendedoras_el_caso_se_cierra_y_se_le_avisa_a_gerencia(self):
        avisos = self.telegram(self.gerente)
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        with patch.object(type(self.env['dcasa.reparto']), '_vendedoras', return_value=self.env['res.users']), \
                patch.object(type(self.env['dcasa.reparto']), '_equipo', return_value=self.env['res.users']):
            self.cobra_caja(factura)
        self.assertEqual(self.estado(caso), 'cerrado')
        self.assertFalse(caso.entrega_id)
        self.entregar_avisos()
        self.assertTrue([t for _c, t in avisos if 'ninguna vendedora puede tomar la entrega' in t])
        self.assertEqual(orden.user_id, self.persona, 'la venta se queda como estaba hasta que alguien la asigne')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestVentasQueNoSeTocan(CierreDeVentaCase):

    def test_una_venta_de_la_web_cierra_el_caso_pero_no_cambia_de_duena(self):
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        website = self.env['website'].search([], limit=1)
        orden.website_id = website
        orden.user_id = False
        self.cobra_caja(factura)
        self.assertEqual(self.estado(caso), 'cerrado')
        self.assertFalse(orden.user_id, 'la comisión de la web no se toca: la venta no se le reasigna a nadie')
        self.assertTrue(caso.entrega_id, 'pero alguien coordina la entrega')
        compro = self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'compro')])
        self.assertEqual(compro.canal_de_compra, 'web')

    def test_si_ya_tenia_entrega_otra_venta_del_mismo_cliente_va_con_la_misma_vendedora(self):
        caso, orden, _f = self.venta_pagada_por_caja()
        entrega = caso.entrega_id
        segunda = self.confirmada(self.env['sale.order'].create({
            'partner_id': caso.partner_id.id, 'dcasa_za_caso_id': caso.id,
            'order_line': [(0, 0, {'product_id': self.colchon.id, 'product_uom_qty': 1})]}))
        self.cobra_caja(self.facturada(segunda))
        self.assertEqual(caso.entrega_id, entrega)
        self.assertEqual(segunda.user_id, entrega)
        self.assertEqual(len(self.eventos(caso, 'cierre')), 1, 'el caso ya estaba cerrado')
        self.assertEqual(self.Ruta.search_count([('caso_id', '=', caso.id), ('hito', '=', 'compro')]), 2)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCerrarLaVentaAMano(CierreDeVentaCase):

    def test_devuelve_la_venta_cuando_ya_tiene_un_pago_que_no_paso_por_la_zona(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        ajena = self.confirmada(self.cotizacion(partner, lead))   # la hizo una vendedora: no pasó por la Zona
        with patch.object(type(self.Caso), '_za_caso_abierto_del_cliente', return_value=self.Caso.browse()):
            self.cobra_caja(self.facturada(ajena))   # (como antes de la regla automática: no se enteró)
        self.assertEqual(self.estado(caso), 'nuevo')
        resultado = self.za.za_cerrar_venta(caso.id, ajena.id)
        self.assertEqual((resultado['ya_estaba'], resultado['cerrado']), (False, True))
        self.assertEqual(resultado['entrega']['id'], caso.entrega_id.id)
        self.assertEqual(ajena.dcasa_za_caso_id, caso)
        self.assertEqual(resultado['caso']['etapa'], 'cerrado')
        self.assertTrue(self.za.za_cerrar_venta(caso.id, ajena.id)['ya_estaba'])

    def test_un_cobro_de_esa_misma_noche_en_panama_cuenta_como_despues_del_pase(self):
        """De 7 p. m. a medianoche en Panamá, en UTC ya es el día siguiente. Caja anota el cobro con el día de Panamá:
        comparado con el día UTC del pase, un cobro de esa misma noche salía «de antes del pase» y no se podía
        devolver la venta (2026-12-08: la prueba del navegador fallaba solo de noche)."""
        with freeze_time('2026-12-08 02:00:00'):   # 9:00 p. m. del lunes 7 en Panamá
            partner, _conv, lead, caso = self.caso_de_persona('Cliente De Noche', '61030009')
            ajena = self.confirmada(self.cotizacion(partner, lead))
            self.cobra_caja(self.facturada(ajena), fecha=date(2026, 12, 7))
            self.assertEqual(ajena.dcasa_za_caso_id, caso, 'el cobro de esa noche ya la hizo de la Zona solo')
            self.assertEqual(self.estado(caso), 'cerrado')
            # Un cobro del día anterior (en Panamá) sigue sin ser de la Zona.
            otro, _c, otro_lead, otro_caso = self.caso_de_persona('Cliente De Antes', '61030010')
            vieja = self.confirmada(self.cotizacion(otro, otro_lead))
            self.cobra_caja(self.facturada(vieja), fecha=date(2026, 12, 6))
            with self.assertRaisesRegex(UserError, 'se pagó antes de que el cliente pasara'):
                self.za.za_cerrar_venta(otro_caso.id, vieja.id)

    def test_sin_un_pago_confirmado_no_hay_forma_de_cerrarla(self):
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        with self.assertRaisesRegex(UserError, 'solo Caja lo confirma'):
            self.za.za_cerrar_venta(caso.id, orden.id)
        sin_confirmar = self.cotizada(caso)
        with self.assertRaisesRegex(UserError, 'todavía no está confirmada'):
            self.za.za_cerrar_venta(caso.id, sin_confirmar.id)
        self.assertFalse(orden.dcasa_za_cerrada_en)
        self.assertEqual(self.estado(caso), 'cotizado')

    def test_una_venta_pagada_en_linea_tambien_cuenta(self):
        caso, orden, _f = self.venta_pagada_por_caja(pagar=False)
        self.assertFalse(self.Caso._za_pago_confirmado(orden))
        proveedor = self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        transaccion = self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': caso.partner_id.id,
            'reference': 'ZA-PRUEBA-1', 'sale_order_ids': [(6, 0, orden.ids)], 'state': 'pending'})
        self.assertFalse(self.Caso._za_pago_confirmado(orden), 'un pago pendiente no es un pago confirmado')
        transaccion.state = 'done'
        self.assertTrue(self.Caso._za_pago_confirmado(orden), 'lo dice la transacción hecha, no la Zona')
        self.assertTrue(self.za.za_cerrar_venta(caso.id, orden.id)['cerrado'])

    def test_no_cierra_ventas_ajenas_ni_de_un_caso_descartado(self):
        caso, _o, _f = self.venta_pagada_por_caja()
        otro, _c, otro_lead = self.cliente('Otro Cliente', '61030002')[:3]
        ajena = self.confirmada(self.cotizacion(otro, otro_lead))
        with self.assertRaisesRegex(UserError, 'no es de'):
            self.za.za_cerrar_venta(caso.id, ajena.id)
        perdido = self.caso_de_persona('Perdido Cliente', '61030003')[3]
        perdido._terminar('perdido', motivo='otro')
        with self.assertRaisesRegex(UserError, 'se descartó'):
            self.za.za_cerrar_venta(perdido.id, 1)
        for malo in (0, True, 'x'):
            with self.assertRaises(UserError, msg=repr(malo)):
                self.za.za_cerrar_venta(caso.id, malo)

    def test_quien_puede_devolver_una_venta(self):
        caso, orden, _f = self.venta_pagada_por_caja()
        for usuario in (self.vendedora, self.caja, self.interno, self.portal):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_cerrar_venta(caso.id, orden.id)
        self.assertTrue(self.por_el_mcp(self.agente).za_cerrar_venta(caso.id, orden.id)['ya_estaba'])
        self.assertTrue(self.Caso.with_user(self.gerente).za_cerrar_venta(caso.id, orden.id)['ya_estaba'])
