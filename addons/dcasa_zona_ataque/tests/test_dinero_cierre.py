"""El cierre de ventas frente a lo que podría torcer el dinero (revisión adversarial de dinero, 2026-12-07).

Cada prueba se escribió primero contra el código anterior (falla) y pasa con el arreglo:

* C1: nadie escribe a mano el estado de pago de una factura, y la Zona solo cierra con un pago REAL (una nota de crédito
  parcial no es un pago).
* A1: ``dcasa_za_caso_id`` y ``dcasa_za_cerrada_en`` solo los escribe el servidor, y la venta tiene que ser del cliente.
* A2: el cierre (que da la entrega) corre ANTES de la atribución y la comisión.
* A3: el tope de la Zona vale también bajando el precio unitario o con una línea negativa.
* M1/M2/M3: caso descartado que paga, entrega que falla (se reintenta) y el vendedor de la factura.
* M6: la Zona no se queda con ventas viejas, pagadas o de otra vendedora.
* M8: los avisos salen DESPUÉS del commit del cobro.
* B1, B2, B5 y los textos de los avisos.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .common import AHORA
from .test_medicion_dinero import DineroCase


class CierreDineroCase(DineroCase):

    def avisos(self, *usuarios):
        """Vincula a esas personas a Telegram; devuelve la lista de lo que SALE (solo después del commit)."""
        return self.telegram(*usuarios)

    def descuento_global(self):
        """El producto «Descuento» (precio 0): así se arma una línea negativa en Ventas."""
        return self.env['product.product'].create({'name': 'DESCUENTO ZONA', 'type': 'service', 'list_price': 0.0,
                                                   'taxes_id': [(6, 0, self.cama.taxes_id.ids)]})

    def pagada_por_caja(self, nombre, celular, **kw):
        _p, caso, orden, factura = self.vender(nombre, celular)
        self.cobra_caja(factura)
        caso.invalidate_recordset()
        return caso, orden, factura

    def comprobante_del_cliente(self, caso, orden, quien=None):
        """El cliente manda su comprobante por el chat y la persona (o ``quien``) lo manda a Caja."""
        mensaje = self.env['dcasa.mensaje'].create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': f'wamid.cmp.{caso.id}.{orden.id}',
            'direccion': 'entrante', 'autor': 'cliente', 'tipo': 'mensaje', 'texto': 'ya pagué',
            'estado_envio': 'recibido', 'ts': fields.Datetime.now(),
            'adjunto_ids': [(0, 0, {'name': 'c.jpg', 'raw': b'\xff\xd8\xff', 'mimetype': 'image/jpeg'})]})
        self.soltar(caso)
        datos = self.Caso.with_user(quien or self.persona).za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        return self.env['dcasa.za.comprobante'].browse(datos['comprobante']['id'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestC1NadieMarcaUnaFacturaPagada(CierreDineroCase):

    def test_ni_la_persona_ni_nadie_escribe_el_estado_de_pago_a_mano(self):
        _p, _caso, _orden, factura = self.vender('Marta C1', '61050001')
        for usuario in (self.persona, self.vendedora, self.caja, self.gerente):
            for valores in ({'payment_state': 'paid'}, {'amount_residual': 0.0}, {'amount_residual_signed': 0.0},
                            {'payment_state': 'paid', 'amount_residual': 0.0, 'amount_residual_signed': 0.0}):
                with self.assertRaises(AccessError, msg=f'{usuario.name} {valores}'), self.env.cr.savepoint():
                    factura.with_user(usuario).write(valores)
        factura.invalidate_recordset()
        self.assertEqual(factura.payment_state, 'not_paid')

    def test_al_crear_una_factura_el_estado_de_pago_que_venga_se_descarta(self):
        # El formulario de factura manda payment_state al guardar: crearla no puede fallar ni nacer «pagada».
        cliente = self.env['res.partner'].create({'name': 'Proveedor C1 Crear'})
        facturador = new_test_user(self.env, login='za_c1_facturador',
                                   groups='base.group_user,account.group_account_invoice,purchase.group_purchase_user')
        for usuario in (facturador,):
            factura = self.env['account.move'].with_user(usuario).create({
                # Factura de proveedor: las de cliente salen solo del pedido (regla de dcasa_base).
                'move_type': 'in_invoice', 'partner_id': cliente.id, 'payment_state': 'paid',
                'amount_residual': 0.0, 'amount_residual_signed': 0.0,
                'invoice_line_ids': [(0, 0, {'name': 'Mueble', 'quantity': 1, 'price_unit': 100.0})]})
            self.assertEqual(factura.payment_state, 'not_paid', usuario.name)
            self.assertEqual(factura.amount_residual, factura.amount_total, usuario.name)

    def test_guardar_otra_vez_una_factura_en_borrador_no_falla_por_el_estado_de_pago(self):
        # El formulario de factura lleva ``payment_state`` con ``force_save``: al volver a guardar un borrador lo
        # manda junto con lo que la persona cambió. No puede fallar (2026-12-23: no se podía guardar una factura de
        # proveedor) ni dejar la factura «pagada».
        proveedor = self.env['res.partner'].create({'name': 'Proveedor C1 Guardar'})
        facturador = new_test_user(self.env, login='za_c1_guarda',
                                   groups='base.group_user,account.group_account_invoice,purchase.group_purchase_user')
        factura = self.env['account.move'].with_user(facturador).create({
            'move_type': 'in_invoice', 'partner_id': proveedor.id,
            'invoice_line_ids': [(0, 0, {'name': 'Envío', 'quantity': 1, 'price_unit': 15.0})]})
        factura.write({'ref': 'S03453', 'payment_state': 'not_paid'})
        self.assertEqual((factura.ref, factura.payment_state), ('S03453', 'not_paid'))
        factura.write({'ref': 'S03453-b', 'payment_state': 'paid', 'amount_residual': 0.0})
        factura.invalidate_recordset()
        self.assertEqual(factura.ref, 'S03453-b', 'lo que la persona cambió sí se guarda')
        self.assertEqual(factura.payment_state, 'not_paid', 'el estado de pago que venga se descarta')
        self.assertEqual(factura.amount_residual, factura.amount_total)

    def test_el_formulario_de_factura_de_proveedor_se_guarda_dos_veces(self):
        proveedor = self.env['res.partner'].create({'name': 'Proveedor C1 Formulario'})
        facturador = new_test_user(self.env, login='za_c1_formulario',
                                   groups='base.group_user,account.group_account_invoice,purchase.group_purchase_user')
        Move = self.env['account.move'].with_user(facturador).with_context(default_move_type='in_invoice')
        with Form(Move) as formulario:
            formulario.partner_id = proveedor
            formulario.invoice_date = fields.Date.today()
            with formulario.invoice_line_ids.new() as linea:
                linea.name = 'Envío del pedido'
                linea.price_unit = 15.0
        factura = formulario.record
        with Form(factura) as formulario:
            formulario.ref = 'S03453'
            with formulario.invoice_line_ids.edit(0) as linea:
                linea.price_unit = 16.0
        self.assertEqual((factura.ref, factura.amount_total, factura.payment_state), ('S03453', 16.0, 'not_paid'))

    def test_el_flujo_normal_de_pagar_sigue_funcionando(self):
        _p, caso, orden, factura = self.vender('Marta Normal', '61050002')
        self.cobra_caja(factura)      # Caja con «Pagar», sin sudo: no lo frena la guarda
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertTrue(orden.dcasa_za_cerrada_en, 'y la venta vuelve al panel de ventas')

    def test_sin_un_pago_real_no_hay_pago_confirmado_ni_cierre_a_mano(self):
        _p, caso, orden, factura = self.vender('Marta Falsa', '61050003')
        factura.sudo().write({'payment_state': 'paid', 'amount_residual': 0.0, 'amount_residual_signed': 0.0})
        self.assertFalse(self.Caso._za_pago_confirmado(orden), 'un estado escrito a mano no es un pago')
        with self.assertRaisesRegex(UserError, 'pago confirmado'):
            self.za.za_cerrar_venta(caso.id, orden.id)
        self.assertFalse(orden.dcasa_za_cerrada_en)

    def test_una_nota_de_credito_parcial_no_cierra_la_venta(self):
        partner, caso, orden, factura = self.vender('Marta Nota', '61050004')
        nota = self.nota_suelta(partner, 100.0)
        self.conciliar(factura, nota)
        self.assertEqual(factura.payment_state, 'partial', 'la nota deja la factura «parcialmente pagada»')
        self.assertFalse(self.Caso._za_pago_confirmado(orden))
        orden.invalidate_recordset()
        caso.invalidate_recordset()
        self.assertFalse(orden.dcasa_za_cerrada_en, 'una nota de crédito no es un pago: nada se cierra')
        self.assertNotEqual(caso.etapa, 'cerrado')
        self.cobra_caja(factura)      # lo que falta, ahora sí con un pago real
        self.assertTrue(orden.dcasa_za_cerrada_en)

    def test_con_un_pago_real_parcial_la_venta_si_se_cierra(self):
        _p, caso, orden, factura = self.vender('Marta Abono', '61050005')
        self.cobra_caja(factura, monto=160.50)   # el primer abono es de al menos la mitad
        self.assertEqual(factura.payment_state, 'partial')
        self.assertTrue(self.Caso._za_pago_confirmado(orden))
        self.assertTrue(orden.dcasa_za_cerrada_en)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestA1LaMarcaDeLaZonaLaPoneElServidor(CierreDineroCase):

    def ajena(self):
        """Una venta de OTRO cliente que la persona misma armó (ella puede escribir en sus ventas)."""
        otro, _conv, _lead, _caso2 = self.caso_de_persona('Cliente Ajeno', '61050010')
        orden = self.env['sale.order'].with_user(self.persona).create({
            'partner_id': otro.id, 'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        return otro, orden

    def test_la_persona_no_escribe_a_mano_el_caso_ni_el_cierre_de_una_venta(self):
        _p, caso, _orden, _factura = self.vender('Marta A1', '61050011')
        _otro, ajena = self.ajena()
        for valores in ({'dcasa_za_caso_id': caso.id}, {'dcasa_za_cerrada_en': fields.Datetime.now()}):
            with self.assertRaises(UserError, msg=str(valores)), self.env.cr.savepoint():
                ajena.with_user(self.persona).write(valores)
        self.assertFalse(ajena.dcasa_za_caso_id)
        # ni al crearla, ni con un valor por omisión del contexto
        nueva = self.env['sale.order'].with_user(self.persona).with_context(default_dcasa_za_caso_id=caso.id).create({
            'partner_id': caso.partner_id.id, 'dcasa_za_caso_id': caso.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        self.assertFalse(nueva.sudo().dcasa_za_caso_id, 'lo que viene de afuera no se guarda')

    def test_el_servidor_si_las_escribe(self):
        _p, caso, orden, _factura = self.vender('Marta Servidor', '61050012')
        self.assertEqual(orden.dcasa_za_caso_id, caso)   # lo puso za_cotizar (sudo)
        orden.sudo().write({'dcasa_za_cerrada_en': fields.Datetime.now()})
        self.assertTrue(orden.dcasa_za_cerrada_en)

    def test_la_venta_tiene_que_ser_del_cliente_del_caso(self):
        _p, caso, _orden, _factura = self.vender('Marta Dueña', '61050013')
        _otro, ajena = self.ajena()
        with self.assertRaisesRegex(UserError, 'no es de'):
            caso._za_marcar_venta(caso, ajena)
        with self.assertRaisesRegex(UserError, 'no es de'):
            caso._al_cerrarse_la_venta(ajena)
        self.assertFalse(ajena.dcasa_za_caso_id)
        self.assertFalse(ajena.dcasa_za_cerrada_en)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestA2ElCierreVaAntesQueLaAtribucion(CierreDineroCase):

    def test_con_un_pago_unico_el_cierre_da_la_entrega_antes_de_atribuir(self):
        _p, caso, _orden, factura = self.vender('Marta A2', '61050020')
        orden_de_los_hechos = []
        cierre = type(caso)._al_cerrarse_la_venta
        atribuir = type(self.Atribucion)._atribuir_factura

        def cierre_anotado(self_, orden):
            orden_de_los_hechos.append('cierre')
            return cierre(self_, orden)

        def atribuir_anotado(self_, move):
            orden_de_los_hechos.append('atribucion')
            return atribuir(self_, move)
        with patch.object(type(caso), '_al_cerrarse_la_venta', cierre_anotado), \
                patch.object(type(self.Atribucion), '_atribuir_factura', atribuir_anotado):
            self.cobra_caja(factura)
        self.assertEqual(orden_de_los_hechos[:2], ['cierre', 'atribucion'])
        self.assertTrue(caso.entrega_id, 'cuando se atribuye, la entrega ya está dada')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestA3ElTopeDeLaZonaTambienVaEnElPrecio(CierreDineroCase):

    def en_ventas(self, caso):
        """La cotización de la Zona, como la ve la persona cuando la abre en Ventas (precio y líneas editables)."""
        orden = self.cotizada(caso)
        return orden.with_user(self.persona), orden

    def test_con_el_tope_vacio_bajar_el_precio_unitario_se_rechaza(self):
        _p, _c, _l, caso = self.caso_de_persona('Marta A3', '61050030')
        self.tope(0)
        como_persona, orden = self.en_ventas(caso)
        linea = como_persona.order_line.filtered(lambda lin: not lin.display_type)[:1]
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            linea.write({'price_unit': linea.price_unit * 0.91})
        self.assertAlmostEqual(orden.order_line[:1].discount, 0.0)

    def test_con_el_tope_vacio_una_linea_negativa_se_rechaza(self):
        _p, _c, _l, caso = self.caso_de_persona('Marta A3b', '61050031')
        self.tope(0)
        como_persona, orden = self.en_ventas(caso)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env['sale.order.line'].with_user(self.persona).create({
                'order_id': orden.id, 'name': 'Ajuste', 'product_id': self.descuento_global().id,
                'product_uom_qty': 1, 'price_unit': -25.0})

    def test_dentro_del_tope_de_la_zona_si_se_puede(self):
        _p, _c, _l, caso = self.caso_de_persona('Marta A3c', '61050032')
        self.tope(10)
        como_persona, orden = self.en_ventas(caso)
        linea = como_persona.order_line.filtered(lambda lin: not lin.display_type)[:1]
        linea.write({'price_unit': round(linea.price_unit * 0.95, 2)})   # 5 %: dentro del 10 % de la Zona
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            linea.write({'price_unit': round(linea.price_unit * 0.85, 2)})   # otro 15 %: ya pasa del 10 %
        descuento = self.descuento_global()
        self.env['sale.order.line'].with_user(self.persona).create({
            'order_id': orden.id, 'name': 'Ajuste', 'product_id': descuento.id, 'product_uom_qty': 1,
            'price_unit': -5.0})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.env['sale.order.line'].with_user(self.persona).create({
                'order_id': orden.id, 'name': 'Ajuste grande', 'product_id': descuento.id,
                'product_uom_qty': 1, 'price_unit': -60.0})

    def test_gerencia_no_pasa_por_el_tope_de_la_zona(self):
        _p, _c, _l, caso = self.caso_de_persona('Marta A3d', '61050033')
        self.tope(0)
        orden = self.cotizada(caso)
        linea = orden.with_user(self.gerente).order_line.filtered(lambda lin: not lin.display_type)[:1]
        linea.write({'price_unit': round(linea.price_unit * 0.8, 2)})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaEntregaYSusAvisos(CierreDineroCase):

    def test_m1_un_caso_descartado_que_paga_igual_devuelve_la_venta_con_su_entrega(self):
        enviados = self.avisos(self.vendedora, self.vendedora2)
        _p, caso, orden, factura = self.vender('Marta Descartada', '61050040')
        caso.sudo()._terminar('perdido', 'pantalla', self.persona, motivo='otro')
        self.cobra_caja(factura)
        orden.invalidate_recordset()
        caso.invalidate_recordset()
        self.assertTrue(orden.dcasa_za_cerrada_en, 'la venta se devuelve al panel aunque el caso estuviera descartado')
        self.assertTrue(caso.entrega_id)
        self.assertEqual(caso.etapa, 'perdido', 'el caso no se «reabre» ni se marca como cerrado por la Zona')
        self.entregar_avisos()
        self.assertTrue([t for _c, t in enviados if 'Te tocó la entrega' in t])
        resultado = caso._al_cerrarse_la_venta(orden)
        self.assertTrue(resultado['ya_estaba'] and resultado['descartado'])

    def test_m2_si_la_entrega_falla_la_venta_no_queda_cerrada_y_se_reintenta(self):
        enviados = self.avisos(self.gerente)
        _p, caso, orden, factura = self.vender('Marta Sin Entrega', '61050041')
        with patch.object(type(caso), '_za_elegir_vendedora', side_effect=RuntimeError('sin reparto')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.cierre_caso', 'ERROR'):
            self.cobra_caja(factura)
        orden.invalidate_recordset()
        caso.invalidate_recordset()
        self.assertFalse(orden.dcasa_za_cerrada_en, 'sin entrega no se da por devuelta')
        self.assertFalse(caso.entrega_id)
        self.assertEqual(caso.etapa, 'cerrado', 'el caso sí se cerró: se vendió')
        self.entregar_avisos()
        avisos = [t for _c, t in enviados if 'ninguna vendedora puede tomar la entrega' in t]
        self.assertEqual(len(avisos), 1, 'Gerencia se entera una vez')
        self.assertIn('Ábrela en Ventas y ponle una vendedora', avisos[0])
        # El reintento (cron) la da cuando ya se puede
        self.assertEqual(self.Caso._cron_reintentar_entregas(), 1)
        orden.invalidate_recordset()
        caso.invalidate_recordset()
        self.assertTrue(orden.dcasa_za_cerrada_en)
        self.assertTrue(caso.entrega_id)
        self.assertEqual(self.Caso._cron_reintentar_entregas(), 0, 'una vez dada, no se repite')
        self.entregar_avisos()
        self.assertEqual(len([1 for _c, t in enviados if 'ninguna vendedora puede tomar la entrega' in t]), 1)

    def test_m2_sin_vendedoras_disponibles_avisa_a_gerencia_y_no_le_toca_a_cualquiera(self):
        """B1: «No disponible» se respeta, y si nadie puede, no le toca a quien sea."""
        enviados = self.avisos(self.gerente)
        for vendedora in self.env['dcasa.reparto']._vendedoras():
            vendedora.sudo().dcasa_disponible = False
        _p, caso, orden, factura = self.vender('Marta Nadie', '61050042')
        self.cobra_caja(factura)
        orden.invalidate_recordset()
        caso.invalidate_recordset()
        self.assertFalse(caso.entrega_id, 'nadie disponible: no se le da a quien esté «fuera»')
        self.assertFalse(orden.dcasa_za_cerrada_en)
        self.entregar_avisos()
        self.assertEqual(len([1 for _c, t in enviados if 'ninguna vendedora puede tomar la entrega' in t]), 1)
        self.vendedora.sudo().dcasa_disponible = True
        self.assertEqual(self.Caso._cron_reintentar_entregas(), 1)
        caso.invalidate_recordset()
        self.assertEqual(caso.entrega_id, self.vendedora)

    def test_b1_la_entrega_ya_asignada_no_se_reutiliza_si_esa_vendedora_no_esta_disponible(self):
        caso1, orden1, _f1 = self.pagada_por_caja('Marta Dos Ventas', '61050043')
        primera = caso1.entrega_id
        self.assertTrue(primera)
        primera.sudo().dcasa_disponible = False
        # Otra venta del mismo caso (ya cerrado): la marca la pone el servidor
        orden2 = self.env['sale.order'].sudo().create({
            'partner_id': caso1.partner_id.id, 'dcasa_za_caso_id': caso1.id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1})]})
        factura2 = self.facturada(self.confirmada(orden2))
        self.cobra_caja(factura2)
        caso1.invalidate_recordset()
        self.assertNotEqual(caso1.entrega_id, primera, 'se la da a otra: la primera está «No disponible»')

    def test_m3_la_factura_pasa_a_la_vendedora_de_la_entrega(self):
        caso, orden, factura = self.pagada_por_caja('Marta Nomina', '61050044')
        factura.invalidate_recordset()
        orden.invalidate_recordset()
        self.assertEqual(orden.user_id, caso.entrega_id)
        self.assertEqual(factura.invoice_user_id, caso.entrega_id, 'la nómina cuenta por el vendedor de la factura')

    def test_m3_una_venta_de_la_web_no_cambia_de_vendedor(self):
        _p, caso, orden, factura = self.vender('Marta Web', '61050045')
        orden.sudo().write({'website_id': self.env['website'].search([], limit=1).id})
        antes = factura.invoice_user_id
        self.cobra_caja(factura)
        factura.invalidate_recordset()
        self.assertEqual(factura.invoice_user_id, antes)

    def test_m6_una_venta_que_ya_tenia_vendedora_no_cambia_de_dueno_al_cerrarse(self):
        partner, _conv, lead, caso = self.caso_de_persona('Marta Ajena', '61050046')
        ajena = self.confirmada(self.cotizacion(partner, lead))   # la hizo ``self.vendedora``
        factura = self.facturada(ajena)
        self.cobra_caja(factura)
        resultado = self.za.za_cerrar_venta(caso.id, ajena.id)
        self.assertTrue(resultado['entrega'])
        ajena.invalidate_recordset()
        factura.invalidate_recordset()
        self.assertEqual(ajena.user_id, self.vendedora, 'la venta de otra vendedora sigue siendo suya')
        self.assertEqual(factura.invoice_user_id, self.vendedora)

    def test_m8_los_avisos_salen_despues_del_commit_y_un_fallo_no_afecta_nada(self):
        enviados = self.avisos(self.persona, self.vendedora, self.vendedora2)
        _p, caso, orden, factura = self.vender('Marta Aviso', '61050047')
        self.cobra_caja(factura)
        self.assertEqual(enviados, [], 'dentro del cobro no sale nada por Telegram (puede tardar)')
        self.assertTrue(orden.dcasa_za_cerrada_en)
        self.entregar_avisos()
        textos = [t for _c, t in enviados]
        self.assertTrue([t for t in textos if 'Te tocó la entrega' in t])
        self.assertTrue([t for t in textos if 'Caja confirmó el pago' in t])

    def test_m8_si_el_telegram_falla_el_cobro_y_el_cierre_ya_estan_hechos(self):
        self.avisos(self.persona, self.vendedora, self.vendedora2)
        _p, caso, orden, factura = self.vender('Marta Telegram', '61050048')
        with patch.object(type(self.env['brian.telegram.enlace']), '_enviar', side_effect=RuntimeError('lento')):
            self.cobra_caja(factura)
            with self.assertLogs('odoo.addons.dcasa_zona_ataque.models.cierre_caso', 'WARNING'):
                self.entregar_avisos()
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertTrue(orden.dcasa_za_cerrada_en)

    def test_textos_la_tarea_de_la_entrega_no_manda_el_correo_automatico(self):
        caso, orden, _f = self.pagada_por_caja('Marta Tarea', '61050049')
        tareas = orden.activity_ids.filtered(lambda a: 'Coordinar la entrega' in a.summary)
        self.assertTrue(tareas)
        mensajes = self.env['mail.message'].sudo().search([
            ('model', '=', 'sale.order'), ('res_id', '=', orden.id), ('body', 'ilike', 'le acaba de asignar')])
        self.assertFalse(mensajes, 'nada de «le acaba de asignar la siguiente actividad»')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestM6LaZonaNoSeQuedaConLoDeOtros(CierreDineroCase):

    def test_una_venta_ya_pagada_de_otra_vendedora_no_se_marca_ni_se_cierra_a_mano(self):
        partner, _conv, lead, caso = self.caso_de_persona('Marta Vieja', '61050050')
        self.za.za_enviar(caso.id, "Buenos días, soy Hillary de D'CASA.")
        vieja = self.confirmada(self.cotizacion(partner, lead))
        factura = self.facturada(vieja)
        # Un pago de ANTES del pase (la regla del 18 dic no lo ve y el desenlace tampoco cierra el caso por él).
        self.cobra_caja_sin_que_la_zona_lo_vea(factura, fecha=fields.Date.today() - timedelta(days=1))
        # Ya pagada y de otra vendedora: ni se manda a Caja ni se «revive» desde la Zona
        with self.assertRaisesRegex(UserError, 'otra vendedora'):
            self.za.za_enviar_pago(caso.id, vieja.id, 'web')
        mensaje = self.env['dcasa.mensaje'].create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': 'wamid.cmp.vieja', 'direccion': 'entrante',
            'autor': 'cliente', 'tipo': 'mensaje', 'texto': 'ya pagué', 'estado_envio': 'recibido',
            'ts': fields.Datetime.now(),
            'adjunto_ids': [(0, 0, {'name': 'c.jpg', 'raw': b'\xff\xd8\xff', 'mimetype': 'image/jpeg'})]})
        with self.assertRaisesRegex(UserError, 'otra vendedora'):
            self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, vieja.id)
        self.assertFalse(vieja.dcasa_za_caso_id)
        self.assertEqual(vieja.user_id, self.vendedora)

    def test_una_cotizacion_abierta_del_cliente_si_se_puede_revivir_sin_cambiarle_la_vendedora(self):
        partner, _conv, lead, caso = self.caso_de_persona('Marta Abierta', '61050051')
        abierta = self.cotizacion(partner, lead)   # borrador de otra vendedora
        resultado = self.za.za_enviar_cotizacion(caso.id, abierta.id)
        self.assertTrue(resultado['enviado'])
        abierta.invalidate_recordset()
        self.assertEqual(abierta.dcasa_za_caso_id, caso)
        self.assertEqual(abierta.user_id, self.vendedora, 'revivirla no le quita la vendedora')

    def test_cerrar_a_mano_exige_que_el_pago_sea_posterior_al_pase(self):
        partner, _conv, lead, caso = self.caso_de_persona('Marta Pago Viejo', '61050052')
        # El cliente ya había pagado una venta suya ANTES de que el caso existiera
        vieja = self.confirmada(self.cotizacion(partner, lead))
        factura = self.facturada(vieja)
        self.cobra_caja_sin_que_la_zona_lo_vea(factura)
        caso.sudo().pasado_en = fields.Datetime.now() + timedelta(days=1)   # el pase fue DESPUÉS de ese pago
        with self.assertRaisesRegex(UserError, 'antes de que'):
            self.za.za_cerrar_venta(caso.id, vieja.id)
        self.assertFalse(vieja.dcasa_za_cerrada_en)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElComprobanteNoLoValidaQuienLoMando(CierreDineroCase):

    def test_b2_quien_lo_manda_a_caja_no_lo_valida_ni_lo_rechaza_aunque_tenga_caja(self):
        _p, caso, orden, _factura = self.vender('Marta Doble', '61050060')
        self.za.za_enviar(caso.id, "Buenos días, soy Hillary de D'CASA.")
        # Quien manda el comprobante es una persona de la Zona que además tiene Caja
        self.persona.sudo().group_ids = [(4, self.env.ref('dcasa_base.group_caja').id)]
        comprobante = self.comprobante_del_cliente(caso, orden)
        for boton in ('action_validar', 'action_rechazar'):
            with self.assertRaisesRegex(AccessError, 'no puede'):
                getattr(comprobante.with_user(self.persona), boton)()
        self.assertEqual(comprobante.estado, 'pendiente')
        # Otra persona de Caja sí
        self.assertEqual(comprobante.with_user(self.caja).action_validar()['res_model'], 'dcasa.za.comprobante.validar')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLosTextosDeLosAvisos(CierreDineroCase):

    def comprobante(self, nombre, celular):
        _p, caso, orden, _factura = self.vender(nombre, celular)
        self.za.za_enviar(caso.id, "Buenos días, soy Hillary de D'CASA.")
        return caso, orden, self.comprobante_del_cliente(caso, orden)

    def test_la_tarea_de_validar_solo_es_para_personas_de_caja(self):
        agente_caja = self.env['res.users'].create({
            'name': 'Agente con Caja', 'login': 'za_agente_caja_tarea',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('dcasa_base.group_caja').id,
                                  self.env.ref('dcasa_brian.group_agente_ia').id])]})
        _caso, orden, _c = self.comprobante('Marta Tarea Caja', '61050070')
        tareas = orden.activity_ids.filtered(lambda a: 'Validar el comprobante' in a.summary)
        self.assertTrue(tareas)
        self.assertNotIn(agente_caja, tareas.user_id, 'un agente de IA no valida comprobantes')
        for usuario in tareas.user_id:
            self.assertFalse(usuario._is_superuser(), 'ni el usuario técnico')
            self.assertFalse(usuario.sudo()._brian_es_agente())
        mensajes = self.env['mail.message'].sudo().search([
            ('model', '=', 'sale.order'), ('res_id', '=', orden.id), ('body', 'ilike', 'le acaba de asignar')])
        self.assertFalse(mensajes, 'sin el correo automático de la tarea')

    def test_el_rechazo_dice_el_motivo_en_minuscula_y_que_le_avise_al_cliente(self):
        enviados = self.avisos(self.persona)
        caso, orden, comprobante = self.comprobante('Marta Rechazo', '61050071')
        accion = comprobante.with_user(self.caja).action_rechazar()
        self.env['dcasa.za.comprobante.rechazar'].with_user(self.caja).with_context(**accion['context']).create(
            {'motivo': 'El monto no coincide con el pedido.'}).action_confirmar()
        textos = [t for _c, t in enviados if 'rechazó el comprobante' in t]
        self.assertEqual(len(textos), 1)
        self.assertIn('Motivo: el monto no coincide con el pedido.', textos[0])
        self.assertNotIn('..', textos[0])
        self.assertIn('Avísale al cliente para que mande otro.', textos[0])
        self.assertIn(orden.name, textos[0])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaFacturaNoSaleDosVeces(CierreDineroCase):

    def test_dos_pulsaciones_seguidas_mandan_una_sola_factura(self):
        _p, caso, orden, factura = self.vender('Marta Factura', '61050080')
        antes = len(self.envios())
        primera = self.za.za_enviar_factura(caso.id, factura.id)
        segunda = self.za.za_enviar_factura(caso.id, factura.id)
        self.assertFalse(primera['ya_estaba'])
        self.assertTrue(segunda['ya_estaba'], 'el segundo clic no manda otro PDF')
        self.assertEqual(len(self.envios()) - antes, 1)
        # una factura distinta sí sale
        orden2 = self.confirmada(self.cotizada(caso))
        factura2 = self.facturada(orden2)
        otra = self.za.za_enviar_factura(caso.id, factura2.id)
        self.assertFalse(otra['ya_estaba'])
        self.assertEqual(len(self.envios()) - antes, 2)
