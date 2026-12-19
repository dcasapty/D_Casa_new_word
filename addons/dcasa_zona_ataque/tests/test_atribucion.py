"""La atribución de ventas a la Zona (docs/ZONA_DE_ATAQUE.md, «Cómo se mide»): 30 días, borde exacto, abonos,
devoluciones, doble atribución en tienda, web por celular y por código, cliente propio contra recorrido completo.

Desde el 2026-12-12 la Zona tiene que haberle escrito al cliente ANTES del pago (``test_regla_del_mensaje.py`` prueba la
regla misma): ``factura()`` deja por omisión ese mensaje; aquí se prueban los 30 días, los abonos, los canales..."""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_contactos.models.res_partner import SIN_DUPLICADOS
from odoo.addons.website_sale.tests.common import MockRequest
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models import atribucion_reglas as AR
from .common import AHORA
from .common_medicion import MedicionCase, dia


def ventas_de(caso):
    return caso.sudo().atribucion_ids.filtered(lambda v: v.estado == 'activa')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLosTreintaDias(MedicionCase):

    def test_pagada_dentro_de_los_30_dias_del_ultimo_mensaje_es_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo()
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(partner, 100.0, cobro=dia(20))
        venta = ventas_de(caso)
        self.assertEqual(len(venta), 1)
        self.assertEqual((venta.persona_id, venta.partner_id, venta.neto_centavos, venta.pagada_el),
                         (self.persona, partner, 10000, dia(20)))
        self.assertEqual((venta.ancla_el, venta.ventana_hasta), (dia(0), dia(30)))
        self.assertEqual((venta.canal_de_compra, venta.via, venta.forma), ('tienda', 'cliente', 'recorrido'))

    def test_borde_exacto_a_los_30_dias_si_y_a_los_31_no(self):
        p30, _c, _l, caso30 = self.caso_nuevo('Treinta', '61100010')
        p31, _c2, _l2, caso31 = self.caso_nuevo('Treinta y uno', '61100011')
        self.zona_escribe_el(caso30, '2026-12-07 15:00:00')
        self.zona_escribe_el(caso31, '2026-12-07 15:00:00')
        self.factura(p30, cobro=dia(30))
        self.factura(p31, cobro=dia(31))
        self.assertEqual(len(ventas_de(caso30)), 1, 'el día 30 todavía cuenta')
        self.assertFalse(ventas_de(caso31), 'el día 31 ya no')

    def test_los_30_dias_se_cuentan_desde_el_mensaje_y_no_desde_la_zona_roja(self):
        """Hasta el 2026-12-11 sin mensajes los 30 días corrían desde el pase a la zona roja (y se le atribuía a la
        Zona lo
        que un cliente compraba solo). Ahora corren desde el último mensaje de la Zona, que hay que haber mandado antes
        del pago: el pase ya no es ancla. (Sin mensaje: ver ``test_regla_del_mensaje.py``.)"""
        p30, _c, _l, caso30 = self.caso_nuevo('Mensaje Treinta', '61100012')
        p31, _c2, _l2, caso31 = self.caso_nuevo('Mensaje Treinta y uno', '61100013')
        self.zona_escribe_el(caso30, '2026-12-09 15:00:00')
        self.zona_escribe_el(caso31, '2026-12-09 15:00:00')
        self.factura(p30, cobro=dia(32), escribio=False)   # 30 días después del mensaje del día 2
        self.factura(p31, cobro=dia(33), escribio=False)
        self.assertEqual(len(ventas_de(caso30)), 1)
        self.assertFalse(ventas_de(caso31))
        self.assertEqual(ventas_de(caso30).ancla_el, dia(2), 'el ancla es el día del mensaje, no el del pase')

    def test_de_fabrica_renueva_el_ultimo_mensaje_aunque_nadie_lo_conteste(self):
        """La regla que decidió la dueña: el último mensaje de la Zona renueva los 30 días, lo haya contestado o no."""
        self.assertFalse(AR.SOLO_RENUEVA_LO_QUE_TUVO_RESPUESTA)
        partner, _c, _l, caso = self.caso_nuevo('De fabrica', '61100035')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.zona_escribe_el(caso, '2026-12-20 15:00:00')   # nadie lo contesta
        self.factura(partner, cobro=dia(40))   # 27 días después del último mensaje
        venta = ventas_de(caso)
        self.assertEqual((len(venta), venta.ancla_el), (1, dia(13)))

    def test_un_mensaje_mas_nuevo_estira_la_ventana(self):
        partner, _c, _l, caso = self.caso_nuevo('Estirada', '61100014')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.zona_escribe_el(caso, '2026-12-20 15:00:00', responde=True)
        self.factura(partner, cobro=dia(40))   # 27 días después del segundo mensaje
        venta = ventas_de(caso)
        self.assertEqual((len(venta), venta.ancla_el), (1, dia(13)))

    @patch.object(AR, 'SOLO_RENUEVA_LO_QUE_TUVO_RESPUESTA', True)   # la regla opcional, apagada de fábrica
    def test_los_recordatorios_que_nadie_contesto_no_estiran_la_ventana(self):
        """B4: escribirle a todos cada pocos días no deja la venta de la Zona para siempre: solo renuevan los
        mensajes que dependieron de una respuesta del cliente."""
        partner, _c, _l, caso = self.caso_nuevo('Recordatorio', '61100031')
        for momento in ('2026-12-07 15:00:00', '2026-12-20 15:00:00', '2027-01-02 15:00:00'):
            self.zona_escribe_el(caso, momento)   # tres mensajes y el cliente nunca contesta
        self.factura(partner, cobro=dia(40))
        self.assertFalse(ventas_de(caso), 'los 30 días siguen contando desde el pase: ningún mensaje los renovó')

    @patch.object(AR, 'SOLO_RENUEVA_LO_QUE_TUVO_RESPUESTA', True)   # la regla opcional, apagada de fábrica
    def test_despues_de_una_respuesta_solo_el_primer_mensaje_que_la_sigue_renueva(self):
        partner, _c, _l, caso = self.caso_nuevo('Despues de responder', '61100034')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00', responde=True)
        self.zona_escribe_el(caso, '2026-12-20 15:00:00')   # le contesta al cliente: renueva (día 13)
        self.zona_escribe_el(caso, '2027-01-02 15:00:00')   # un recordatorio más: ya no (día 26)
        self.factura(partner, cobro=dia(44))   # 31 días después del que sí renovó
        self.assertFalse(ventas_de(caso))

    def test_un_mensaje_que_contesta_al_cliente_si_estira_la_ventana(self):
        partner, _c, _l, caso = self.caso_nuevo('Le contesto', '61100032')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')   # sin respuesta
        self.cliente_escribe_el(caso, '2026-12-19 15:00:00')
        self.zona_escribe_el(caso, '2026-12-20 15:00:00')   # le contesta: depende de lo que él escribió
        self.factura(partner, cobro=dia(40))
        venta = ventas_de(caso)
        self.assertEqual((len(venta), venta.ancla_el), (1, dia(13)))

    def test_el_primer_mensaje_que_el_cliente_contesto_cuenta(self):
        partner, _c, _l, caso = self.caso_nuevo('Contesto el primero', '61100033')
        self.zona_escribe_el(caso, '2026-12-10 15:00:00', responde=True)
        self.factura(partner, cobro=dia(30))
        self.assertEqual(ventas_de(caso).ancla_el, dia(3))

    def test_un_mensaje_que_viene_despues_del_pago_no_estira_nada(self):
        partner, _c, _l, caso = self.caso_nuevo('Tardio', '61100015')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.zona_escribe_el(caso, '2027-01-20 15:00:00')   # después de un pago del día 40
        self.factura(partner, cobro=dia(40))
        self.assertFalse(ventas_de(caso), 'el día 40 está fuera de los 30 días del primer mensaje')

    def test_lo_que_escribe_una_vendedora_por_el_qr_no_estira_la_ventana(self):
        partner, conv, _l, caso = self.caso_nuevo('Entrega', '61100016')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.Mensaje.create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': 'za.entrega.1', 'direccion': 'saliente',
            'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Coordinamos la entrega', 'estado_envio': 'enviado',
            'ts': '2027-01-02 15:00:00', 'usuario_id': self.vendedora.id})
        self.factura(partner, cobro=dia(40))
        self.assertFalse(ventas_de(caso), 'la vendedora que coordina la entrega no es la Zona')

    def test_los_mensajes_de_juan_en_modo_zona_cuentan_como_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo('Juan Zona', '61100017')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.cliente_escribe_el(caso, '2026-12-25 14:00:00', 'Gracias, lo pienso')
        self.Mensaje.create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': 'za.juan.1', 'direccion': 'saliente',
            'autor': 'bot', 'tipo': 'mensaje', 'texto': 'Seguimiento de Juan', 'estado_envio': 'enviado',
            'ts': '2026-12-25 15:00:00'})
        self.factura(partner, cobro=dia(40))   # 15 días después del seguimiento de Juan
        self.assertEqual(len(ventas_de(caso)), 1)

    def test_lo_que_la_persona_contesta_por_el_oficial_tambien_es_de_la_zona(self):
        """Decisión del dueño (2026-12-18): el cliente volvió por el WhatsApp oficial y la persona de la Zona le cerró
        la venta ahí. Si la Zona intervino, la Zona cobra; lo que dice Juan por el oficial no cuenta."""
        partner, conv, _l, caso = self.caso_nuevo('Oficial Zona', '61100031')
        self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': 'za.oficial.juan', 'direccion': 'saliente', 'autor': 'bot',
            'tipo': 'mensaje', 'texto': 'Te paso con una vendedora', 'estado_envio': 'enviado',
            'ts': '2026-12-07 15:00:00'})
        solo_juan, _c2, _l2, caso_juan = self.caso_nuevo('Solo Juan', '61100032')
        self.Mensaje.create({
            'conversacion_id': caso_juan.conversacion_oficial_id.id or _c2.id, 'id_mensaje': 'za.oficial.juan2',
            'direccion': 'saliente', 'autor': 'bot', 'tipo': 'mensaje', 'texto': 'Hola', 'estado_envio': 'enviado',
            'ts': '2026-12-07 15:00:00'})
        self.Mensaje.create({
            'conversacion_id': conv.id, 'id_mensaje': 'za.oficial.persona', 'direccion': 'saliente',
            'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Te paso los datos de Yappy', 'estado_envio': 'enviado',
            'ts': '2026-12-07 16:00:00', 'usuario_id': self.persona.id})
        self.factura(partner, cobro=dia(1), escribio=False)
        self.factura(solo_juan, cobro=dia(1), escribio=False)
        venta = ventas_de(caso)
        self.assertEqual(len(venta), 1)
        self.assertEqual(venta.persona_id, self.persona)
        self.assertFalse(ventas_de(caso_juan), 'Juan por el oficial no es la Zona')

    def test_pagada_antes_del_pase_no_es_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo('Antes', '61100018')
        self.factura(partner, cobro=dia(-1))
        self.assertFalse(ventas_de(caso))

    def test_un_cliente_sin_caso_no_atribuye_nada(self):
        otro = self.Partner.create({'name': 'Sin Caso', 'phone': '+507 6110-0019', 'email': 's@example.com'})
        self.factura(otro, cobro=dia(1))
        self.assertFalse(self.Atribucion.sudo().search([('partner_id', '=', otro.id)]))

    def test_atribuir_dos_veces_la_misma_factura_es_la_misma_venta(self):
        partner, _c, _l, caso = self.caso_nuevo('Idempotente', '61100020')
        factura = self.factura(partner, cobro=dia(1))
        primera = ventas_de(caso)
        self.assertEqual(self.Atribucion._atribuir_factura(factura), primera)
        self.assertEqual(self.Atribucion.sudo().search_count([('move_id', '=', factura.id)]), 1)

    def test_queda_en_la_ruta_y_en_el_libro_y_no_toca_el_caso(self):
        partner, conv, _l, caso = self.caso_nuevo('Ruta Completa', '61100021')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(partner, 100.0, cobro=dia(3))
        hitos = self.Ruta.search([('caso_id', '=', caso.id)]).mapped('hito')
        for esperado in ('llego_juan', 'vencio_ventana', 'entro_zona', 'zona_escribio', 'compro'):
            self.assertIn(esperado, hitos)
        nota = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')])
        self.assertEqual(len(nota), 1)
        self.assertEqual(nota.datos['neto_centavos'], 10000)
        self.assertEqual(self.Evento.search_count([('caso_id', '=', caso.id), ('tipo', '=', 'venta')]), 0,
                         'el evento «venta» es del cierre de la Zona (primer pago de lo que ella cerró)')
        self.assertTrue(caso.abierto, 'cerrar el caso no es de la medición')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAbonosYDevoluciones(MedicionCase):

    def test_un_abono_parcial_no_cuenta_hasta_completar_el_pago(self):
        partner, _c, _l, caso = self.caso_nuevo('Abonos', '61100030')
        factura = self.factura(partner, 100.0, cobro=dia(2), monto=40.0)
        self.assertEqual(factura.payment_state, 'partial')
        self.assertFalse(ventas_de(caso), 'con un abono todavía no es una venta')
        self.pagar(factura, dia(9))
        venta = ventas_de(caso)
        self.assertEqual((len(venta), venta.pagada_el), (1, dia(9)), 'cuenta el día en que se completó el pago')

    def test_un_abono_que_completa_despues_de_los_30_dias_no_cuenta(self):
        partner, _c, _l, caso = self.caso_nuevo('Abonos Tarde', '61100031')
        factura = self.factura(partner, 100.0, cobro=dia(2), monto=40.0)
        self.pagar(factura, dia(35))
        self.assertFalse(ventas_de(caso))

    def test_una_devolucion_total_anula_la_venta(self):
        partner, _c, _l, caso = self.caso_nuevo('Devuelve Todo', '61100032')
        factura = self.factura(partner, 100.0, cobro=dia(2))
        venta = ventas_de(caso)
        self.nota_de_credito(factura, fecha=dia(5))
        self.assertEqual((venta.estado, venta.neto_final_centavos), ('anulada', 0))
        self.assertFalse(ventas_de(caso))

    def test_una_devolucion_parcial_resta_de_lo_vendido(self):
        partner, _c, _l, caso = self.caso_nuevo('Devuelve Parte', '61100033')
        factura = self.factura(partner, 100.0, cobro=dia(2))
        venta = ventas_de(caso)
        self.nota_de_credito(factura, precio=30.0, fecha=dia(5))
        self.assertEqual((venta.estado, venta.devuelto_centavos, venta.neto_final_centavos), ('activa', 3000, 7000))

    def test_la_devolucion_se_pone_al_dia_una_sola_vez(self):
        partner, _c, _l, caso = self.caso_nuevo('Devuelve Una Vez', '61100034')
        factura = self.factura(partner, 100.0, cobro=dia(2))
        self.nota_de_credito(factura, precio=30.0, fecha=dia(5))
        venta = ventas_de(caso)
        self.assertEqual(venta._sincronizar_devoluciones(), 0, 'ya estaba al día: no cambia nada')

    def test_un_pago_revertido_sin_nota_de_credito_anula_la_venta(self):
        partner, _c, _l, caso = self.caso_nuevo('Pago Revertido', '61100035')
        self.factura(partner, 100.0, cobro=dia(2))
        venta = ventas_de(caso)
        with patch.object(type(self.Atribucion), '_factura_pagada', return_value=False):
            self.assertEqual(self.Atribucion._revisar_pagos(), 1)
        self.assertEqual(venta.estado, 'anulada')

    def test_una_venta_devuelta_por_completo_no_la_vuelve_a_atribuir_el_cron(self):
        partner, _c, _l, caso = self.caso_nuevo('Devuelta', '61100038')
        factura = self.factura(partner, 100.0, cobro=dia(2))
        self.nota_de_credito(factura, fecha=dia(3))
        self.Atribucion._cron_medicion()
        self.assertFalse(ventas_de(caso))
        self.assertEqual(self.Atribucion.sudo().search_count([('move_id', '=', factura.id)]), 1)

    def test_la_venta_atribuida_no_se_borra(self):
        partner, _c, _l, caso = self.caso_nuevo('No Se Borra', '61100036')
        self.factura(partner, 100.0, cobro=dia(2))
        with self.assertRaises(UserError):
            ventas_de(caso).unlink()

    def test_el_cron_atribuye_lo_que_el_cobro_no_alcanzo(self):
        partner, _c, _l, caso = self.caso_nuevo('Cron', '61100037')
        with patch.object(type(self.Atribucion), '_atribuir_factura', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque', 'ERROR'):
            factura = self.factura(partner, 100.0, cobro=dia(2))   # el cobro NO falla aunque la medición sí
        self.assertEqual(factura.payment_state, 'paid')
        self.assertFalse(ventas_de(caso))
        self.assertEqual(self.Atribucion._cron_medicion()['atribuidas'], 1)
        self.assertEqual(len(ventas_de(caso)), 1)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElCanalDeCompra(MedicionCase):

    def test_en_la_tienda_la_venta_es_de_la_vendedora_y_tambien_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo('Tienda', '61100040')
        self.factura(partner, 100.0, cobro=dia(2), vendedora=self.vendedora2)
        venta = ventas_de(caso)
        self.assertEqual((venta.canal_de_compra, venta.vendedora_id, venta.persona_id),
                         ('tienda', self.vendedora2, self.persona))
        # La doble atribución: la factura sigue siendo de la vendedora (su bono por meta no se toca).
        self.assertEqual(venta.move_id.invoice_user_id, self.vendedora2)

    def test_si_la_propia_persona_de_la_zona_factura_no_hay_con_quien_dividir(self):
        partner, _c, _l, caso = self.caso_nuevo('Ella Misma', '61100041')
        self.factura(partner, 100.0, cobro=dia(2), vendedora=self.persona)
        self.assertFalse(ventas_de(caso).vendedora_id)

    def test_lo_que_la_zona_cerro_es_del_chat(self):
        partner, _c, _l, caso = self.caso_nuevo('Cierre', '61100042')
        orden = self.pedido(partner, 100.0, date_order='2026-12-07 15:00:00')
        orden.sudo().write({'dcasa_za_caso_id': caso.id})   # como lo marca la cotización de la Zona
        self.factura(partner, 100.0, cobro=dia(30), orden=orden)
        venta = ventas_de(caso)
        self.assertEqual((venta.canal_de_compra, venta.via), ('chat', 'cierre'))
        self.assertEqual(venta.orden_id, orden)
        self.assertEqual(orden.sudo().dcasa_za_atribuida_caso_id, caso, 'queda como dato en la orden')

    def test_la_atribucion_nunca_toca_la_marca_de_cierre_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo('Marca Intacta', '61100043')
        orden = self.pedido(partner, 100.0)
        self.factura(partner, 100.0, cobro=dia(2), orden=orden)
        self.assertEqual(ventas_de(caso).canal_de_compra, 'tienda')
        self.assertFalse(orden.sudo().dcasa_za_caso_id,
                         'esa marca dispara la entrega: una venta de tienda no la lleva')
        self.assertEqual(orden.sudo().dcasa_za_canal_de_compra, 'tienda')

    def _pedido_web(self, partner, **extra):
        orden = self.pedido(partner, 100.0, **extra)
        orden._dcasa_escribir_marca(dcasa_nacio_en_web=True)   # como lo marca el carrito real
        return orden

    def test_por_el_sitio_web_con_el_mismo_celular_es_de_la_zona_como_dato(self):
        partner, _c, _l, caso = self.caso_nuevo('Web Celular', '61100044')
        # La ficha duplicada (un celular, una persona: solo se logra saltando el candado de Contactos).
        comprador = self.Partner.with_context(**{SIN_DUPLICADOS: True}).create(
            {'name': 'M. Web', 'phone': '6110-0044', 'email': 'web44@example.com'})
        orden = self._pedido_web(comprador)
        self.assertTrue(orden.dcasa_venta_online)
        self.la_zona_le_escribio(caso)   # a la ficha del caso le escribió la Zona; compró otra ficha con su celular
        self.factura(comprador, 100.0, cobro=dia(2), orden=orden)
        venta = ventas_de(caso)
        self.assertEqual((venta.canal_de_compra, venta.via), ('web', 'celular'))
        self.assertEqual(orden.sudo().dcasa_za_atribuida_caso_id, caso)
        self.assertFalse(orden.sudo().dcasa_za_caso_id)

    def test_por_el_sitio_web_con_el_codigo_del_enlace_es_de_la_zona(self):
        partner, _c, _l, caso = self.caso_nuevo('Web Codigo', '61100045')
        codigo = self.Caso.with_user(self.persona).za_enlace(caso.id)['codigo']
        comprador = self.Partner.create({'name': 'Otro Nombre', 'phone': '6199-9999', 'email': 'w45@example.com'})
        orden = self._pedido_web(comprador)
        orden._za_escribir_medicion(dcasa_za_codigo=codigo)
        self.la_zona_le_escribio(caso)   # la Zona le mandó el enlace con código: un mensaje suyo
        self.factura(comprador, 100.0, cobro=dia(2), orden=orden)
        venta = ventas_de(caso)
        self.assertEqual((venta.canal_de_compra, venta.via, venta.partner_id), ('web', 'codigo', comprador))

    def test_un_codigo_invalido_no_atribuye_nada(self):
        partner, _c, _l, caso = self.caso_nuevo('Web Falso', '61100046')
        comprador = self.Partner.create({'name': 'Cualquiera', 'phone': '6188-8888', 'email': 'w46@example.com'})
        orden = self._pedido_web(comprador)
        orden._za_escribir_medicion(dcasa_za_codigo='ZAXXXXXXX')   # con la forma de un código pero no es de nadie
        self.factura(comprador, 100.0, cobro=dia(2), orden=orden)
        self.assertFalse(ventas_de(caso))
        self.assertFalse(self.Atribucion.sudo().search([('partner_id', '=', comprador.id)]))
        self.assertFalse(self.Caso._por_codigo('ZAXXXXXXX'))
        self.assertFalse(self.Caso._por_codigo('no es un código'))

    def test_el_codigo_del_enlace_no_se_fabrica_a_mano(self):
        partner, _c, _l, caso = self.caso_nuevo('Sin Fabricar', '61100047')
        codigo = self.Caso.with_user(self.persona).za_enlace(caso.id)['codigo']
        orden = self.pedido(partner, 100.0)
        with self.assertRaises(UserError):
            orden.with_user(self.persona).write({'dcasa_za_codigo': codigo})
        creada = self.env['sale.order'].create({'partner_id': partner.id, 'dcasa_za_codigo': codigo,
                                                'dcasa_za_canal_de_compra': 'web'})
        self.assertFalse(creada.sudo().dcasa_za_codigo, 'al crear se descarta')
        self.assertFalse(creada.sudo().dcasa_za_canal_de_compra)

    def test_el_enlace_da_siempre_el_mismo_codigo_y_es_unico_por_caso(self):
        _p, _c, _l, caso = self.caso_nuevo('Enlace Uno', '61100048')
        _p2, _c2, _l2, caso2 = self.caso_nuevo('Enlace Dos', '61100049')
        a = self.Caso.with_user(self.persona).za_enlace(caso.id)
        self.assertEqual(self.Caso.with_user(self.agente).za_enlace(caso.id)['codigo'], a['codigo'])
        self.assertNotEqual(self.Caso.with_user(self.persona).za_enlace(caso2.id)['codigo'], a['codigo'])
        self.assertEqual(self.Caso._por_codigo(a['codigo'].lower()), caso)
        self.assertTrue(a['ruta'].startswith('/z/ZA'))
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_enlace(caso.id)

    def test_la_comision_web_no_se_toca(self):
        """La venta web queda como un dato: ni comisión de la Zona, ni bono, ni libro; y la de vendedores no cambia."""
        self.cifras(comision=5.0, tienda=3.0, bono=1.0)
        partner, _c, _l, caso = self.caso_nuevo('Web Intacta', '61100050')
        orden = self._pedido_web(partner)
        antes = self.env['dcasa.vend.comision'].sudo().search_count([])
        self.factura(partner, 100.0, cobro=dia(2), orden=orden)
        venta = ventas_de(caso)
        self.assertEqual((venta.canal_de_compra, venta.comision_estado), ('web', 'web'))
        self.assertFalse(self.Libro.search([('atribucion_id', '=', venta.id)]))
        self.assertEqual(self.env['dcasa.vend.comision'].sudo().search_count([]), antes)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestClientePropioContraRecorrido(MedicionCase):

    def test_el_cliente_que_consiguio_la_zona_por_su_cuenta_se_distingue(self):
        partner, caso = self.caso_propio()
        self.factura(partner, 100.0, cobro=dia(2))
        propia = ventas_de(caso)
        self.assertEqual((propia.origen, propia.forma), ('propio', 'por_su_cuenta'))
        otro, _c, _l, caso2 = self.caso_nuevo('Recorrido', '61100060')
        self.factura(otro, 100.0, cobro=dia(2))
        self.assertEqual(ventas_de(caso2).forma, 'recorrido')
        filas = {f['cliente']['id']: f for f in self.Caso.with_user(self.gerente).za_resultados(
            '2026-12-01', '2026-12-31')['ventas']['filas']}
        self.assertEqual(filas[partner.id]['forma'], 'por_su_cuenta')
        self.assertEqual([r['hito'] for r in filas[partner.id]['ruta']], ['entro_zona', 'compro'],
                         'sin pasar por Juan ni por las vendedoras')

    def test_la_ruta_completa_del_recorrido(self):
        partner, _c, _l, caso = self.caso_nuevo('Ruta Larga', '61100061')
        self.zona_escribe_el(caso, '2026-12-07 15:00:00')
        self.factura(partner, 100.0, cobro=dia(2), vendedora=self.vendedora2)
        fila = self.Caso.with_user(self.gerente).za_resultados('2026-12-01', '2026-12-31')['ventas']['filas'][0]
        self.assertEqual([r['hito'] for r in fila['ruta']],
                         ['llego_juan', 'paso_vendedora', 'vencio_ventana', 'entro_zona', 'zona_escribio', 'compro'])
        self.assertEqual(fila['canal'], 'tienda')

    def test_recupera_una_cotizacion_muerta_si_entro_con_una(self):
        partner, _c, _l, caso = self.caso_nuevo('Cotizacion Muerta', '61100062', motivo='cotizacion')
        otro, _c2, _l2, caso2 = self.caso_nuevo('Sin Cotizacion', '61100063')
        self.factura(partner, 100.0, cobro=dia(2))
        self.factura(otro, 100.0, cobro=dia(2))
        self.assertTrue(ventas_de(caso).recupera_cotizacion)
        self.assertFalse(ventas_de(caso2).recupera_cotizacion)

    def test_un_pedido_que_ya_era_cotizacion_antes_del_pase_la_recupera(self):
        partner, _c, _l, caso = self.caso_nuevo('Pedido Viejo', '61100064')
        orden = self.pedido(partner, 100.0)
        with freeze_time('2026-12-01 15:00:00'):
            orden.sudo().write({'client_order_ref': 'vieja'})
        self.env.cr.execute('UPDATE sale_order SET create_date = %s WHERE id = %s', ['2026-12-01 15:00:00', orden.id])
        orden.invalidate_recordset()
        self.factura(partner, 100.0, cobro=dia(2), orden=orden)
        self.assertTrue(ventas_de(caso).recupera_cotizacion)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElGanchoDelCierre(MedicionCase):
    """``_al_cerrarse_la_venta`` lo define la pieza de cierre; la medición lo extiende con ``super()``."""

    def test_el_gancho_marca_la_orden_como_cerrada_por_el_chat_y_la_atribucion_sale_del_pago_completo(self):
        partner, _c, _l, caso = self.caso_nuevo('Gancho', '61100070')
        orden = self.pedido(partner, 100.0)
        orden.sudo().write({'dcasa_za_caso_id': caso.id})
        resultado = caso._al_cerrarse_la_venta(orden)
        self.assertFalse(resultado['ya_estaba'], 'la pieza de cierre sigue haciendo lo suyo')
        self.assertEqual(orden.sudo().dcasa_za_canal_de_compra, 'chat')
        self.assertFalse(ventas_de(caso), 'cerrar no es cobrar: la venta se atribuye cuando se completa el pago')
        self.factura(partner, 100.0, cobro=dia(2), orden=orden)
        venta = ventas_de(caso)
        self.assertEqual((venta.canal_de_compra, venta.via), ('chat', 'cierre'))
        self.assertEqual(self.Ruta.search_count([('caso_id', '=', caso.id), ('hito', '=', 'compro')]), 1,
                         '«Compró» una sola vez por pedido: lo anota el cierre y la medición no lo repite')

    def test_si_la_venta_ya_se_habia_devuelto_el_gancho_no_hace_nada_mas(self):
        partner, _c, _l, caso = self.caso_nuevo('Gancho Dos', '61100071')
        orden = self.pedido(partner, 100.0)
        orden.sudo().write({'dcasa_za_caso_id': caso.id})
        caso._al_cerrarse_la_venta(orden)
        orden._za_escribir_medicion(dcasa_za_canal_de_compra='tienda')
        self.assertTrue(caso._al_cerrarse_la_venta(orden)['ya_estaba'])
        self.assertEqual(orden.sudo().dcasa_za_canal_de_compra, 'tienda', 'no se vuelve a marcar')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElCodigoEnElCarrito(MedicionCase):

    def abrir_carrito(self, codigo):
        """El carrito que abre alguien que llegó a la tienda con ese código en su sesión (``/z/<código>``)."""
        website = self.env.ref('website.default_website')
        with MockRequest(website.env, website=website) as request:
            request.session['dcasa_za_codigo'] = codigo
            return website._create_cart()

    def test_el_carrito_lleva_el_codigo_solo_si_existe(self):
        _p, _c, _l, caso = self.caso_nuevo('Carrito Codigo', '61100080')
        codigo = self.Caso.with_user(self.persona).za_enlace(caso.id)['codigo']
        self.assertEqual(self.abrir_carrito(codigo).sudo().dcasa_za_codigo, codigo)
        self.assertFalse(self.abrir_carrito('ZAXXXXXXX').sudo().dcasa_za_codigo, 'un código inventado no se guarda')
        self.assertFalse(self.abrir_carrito('cualquier cosa').sudo().dcasa_za_codigo)

    def test_sin_el_enlace_el_carrito_no_trae_nada(self):
        website = self.env.ref('website.default_website')
        with MockRequest(website.env, website=website):
            carrito = website._create_cart()
        self.assertFalse(carrito.sudo().dcasa_za_codigo)
        self.assertTrue(carrito.sudo().dcasa_venta_online, 'la marca de la tienda web de siempre no cambia')

    def test_el_codigo_normal_acepta_mayusculas_minusculas_y_espacios(self):
        from odoo.addons.dcasa_zona_ataque.models.resultados_caso import codigo_normal  # noqa: PLC0415
        self.assertEqual(codigo_normal(' za k7m3 q9h '), 'ZAK7M3Q9H')
        for malo in ('', None, 'ZA', 'ZAK7M3Q9', 'ZAK7M3Q9HH', 'XXK7M3Q9H', 'ZA0O1I2L3', 'ZA<script>'):
            self.assertEqual(codigo_normal(malo), '', malo)
