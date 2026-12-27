"""Juan corrige la MISMA cotización cuando el cliente cambia su pedido, arma otra solo si la quiere aparte y, si no está
claro, pregunta (decisión del dueño, 2026-12-25). Lo que se está cobrando o tocó una persona no se corrige sola."""
import re
import threading

from odoo import Command
from odoo.tests import tagged

from .test_cotizacion_automatica import CotizarCase
from .test_envios_juan import EnviosJuanCase


class CorregirCase(CotizarCase):

    def notas(self, orden):
        return ' '.join(re.sub(r'<[^>]+>', ' ', cuerpo or '') for cuerpo in orden.message_ids.mapped('body'))

    def productos(self, orden):
        lineas = orden.order_line.filtered(lambda linea: not linea.display_type and not linea._dcasa_es_envio())
        return sorted((linea.product_id.default_code, linea.product_uom_qty) for linea in lineas)

    def envejecer(self, orden, intervalo):
        self.env.cr.execute("UPDATE sale_order SET create_date = create_date - interval %s WHERE id = %s",
                            [intervalo, orden.id])
        self.env.invalidate_all()


@tagged('post_install', '-at_install')
class TestCorregirLaMisma(CorregirCase):

    def test_el_esquema_declara_corrige_y_aparte_sin_exigirlos(self):
        catalogo = {t['name']: t for t in self.env['brian.herramientas'].with_user(self.juan).catalogo()}
        esquema = catalogo['juan_cotizar']['input_schema']
        self.assertEqual(esquema['properties']['corrige']['type'], 'string')
        self.assertEqual(esquema['properties']['aparte']['type'], 'boolean')
        self.assertEqual(esquema['required'], ['lineas'])

    def test_sin_decir_si_cambia_o_es_aparte_no_arma_nada_y_manda_a_decidir_o_preguntar(self):
        primera = self.cotizar({'codigo': 'ZZ-SOFA', 'cantidad': 2})
        avisos = len(self.avisos_con_pdf())
        datos = self.cotizar({'codigo': 'ZZ-CAMA'})
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'hay_abierta'))
        for palabra in ('«corrige»', '«aparte»', 'pregúntale una sola vez'):
            self.assertIn(palabra, datos['mensaje'])
        (abierta,) = datos['abiertas']
        self.assertEqual(abierta['numero'], primera['cotizacion']['numero'])
        self.assertIn('Zzsofa Gris', abierta['productos'])
        self.assertEqual(abierta['total_texto'], primera['cotizacion']['total_texto'])
        # No se tocó nada ni salió otro PDF.
        (orden,) = self.ordenes()
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 2.0)])
        self.assertEqual(len(self.avisos_con_pdf()), avisos)

    def test_corrige_la_misma_conserva_el_numero_y_deja_escrito_lo_que_llevaba(self):
        primera = self.cotizar({'codigo': 'ZZ-SOFA', 'cantidad': 2})
        numero = primera['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero.lower())
        (orden,) = self.ordenes()
        self.assertTrue(datos['creada'])
        self.assertTrue(datos['corregida'])
        self.assertFalse(datos['reutilizada'])
        self.assertEqual(datos['cotizacion']['numero'], numero)
        self.assertEqual(self.productos(orden), [('ZZ-CAMA', 1.0)])
        self.assertAlmostEqual(orden.amount_untaxed, 349.99)
        self.assertAlmostEqual(datos['cotizacion']['total'], orden.amount_total)
        self.assertTrue(orden.dcasa_juan_corregida_en)
        self.assertEqual(orden.state, 'sent')
        notas = self.notas(orden)
        self.assertIn('Antes llevaba:', notas)
        self.assertIn('2 × Zzsofa Gris', notas)
        self.assertIn('Ahora lleva:', notas)
        self.assertIn('1 × Zzcama Roble Queen', notas)
        self.assertIn('reemplaza', datos['nota'])
        self.assertTrue(datos['documento']['url'])
        self.assertIn('CORRIGIÓ', self.avisos_con_pdf()[-1].texto)

    def test_se_puede_corregir_varias_veces_y_siempre_es_la_misma(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        self.assertTrue(self.cotizar({'codigo': 'ZZ-SOFA', 'cantidad': 3}, corrige=numero)['corregida'])
        self.assertTrue(self.cotizar({'codigo': 'ZZ-MESA'}, {'codigo': 'ZZ-CAMA'}, corrige=numero)['corregida'])
        (orden,) = self.ordenes()
        self.assertEqual(self.productos(orden), [('ZZ-CAMA', 1.0), ('ZZ-MESA', 1.0)])

    def test_aparte_arma_otra_y_la_anterior_queda_como_estaba(self):
        primera = self.cotizar({'codigo': 'ZZ-SOFA'})
        segunda = self.cotizar({'codigo': 'ZZ-MESA'}, aparte=True)
        self.assertTrue(segunda['creada'])
        self.assertFalse(segunda['corregida'])
        self.assertNotEqual(segunda['cotizacion']['numero'], primera['cotizacion']['numero'])
        vieja, nueva = self.ordenes()
        self.assertEqual(self.productos(vieja), [('ZZ-SOFA', 1.0)])
        self.assertEqual(self.productos(nueva), [('ZZ-MESA', 1.0)])
        self.assertFalse(vieja.dcasa_juan_corregida_en)

    def test_con_dos_abiertas_hay_que_decir_cual_se_corrige(self):
        sala = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        comedor = self.cotizar({'codigo': 'ZZ-MESA'}, aparte=True)['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-MESA', 'cantidad': 4})
        self.assertEqual(datos['motivo'], 'hay_abierta')
        self.assertEqual({a['numero'] for a in datos['abiertas']}, {sala, comedor})
        self.assertTrue(self.cotizar({'codigo': 'ZZ-MESA', 'cantidad': 4}, corrige=comedor)['corregida'])
        vieja, nueva = self.ordenes()
        self.assertEqual(self.productos(vieja), [('ZZ-SOFA', 1.0)])
        self.assertEqual(self.productos(nueva), [('ZZ-MESA', 4.0)])

    def test_un_numero_que_no_es_suyo_no_corrige_nada(self):
        self.cotizar({'codigo': 'ZZ-SOFA'})
        otra = self.conversacion(nombre='Otra', id_externo='50769990002')
        ajena = self.cotizar({'codigo': 'ZZ-MESA'}, conv=otra)['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=ajena)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'no_es_esa'))
        self.assertEqual(len(datos['abiertas']), 1)
        self.assertEqual(self.productos(self.ordenes(otra)), [('ZZ-MESA', 1.0)])
        self.assertEqual(self.productos(self.ordenes()), [('ZZ-SOFA', 1.0)])

    def test_corrige_y_aparte_a_la_vez_es_un_error_que_el_modelo_puede_arreglar(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        error = self.error('cotizar', {'lineas': [{'codigo': 'ZZ-CAMA'}], 'corrige': numero, 'aparte': True})
        self.assertIn('no las dos', str(error))

    def test_sin_ninguna_abierta_corrige_explica_y_no_arma(self):
        datos = self.cotizar({'codigo': 'ZZ-SOFA'}, corrige='S99999')
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'no_hay_que_corregir'))
        self.assertFalse(self.ordenes())


@tagged('post_install', '-at_install')
class TestLoQueNoSeCorrigeSola(CorregirCase):

    def test_con_un_pago_en_curso_no_se_toca_y_lo_nuevo_va_aparte(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        proveedor = self.env['payment.provider'].search([('payment_method_ids', '!=', False)], limit=1)
        if not proveedor:
            self.skipTest('No hay un proveedor de pago para crear la transacción.')
        tx = self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': proveedor.payment_method_ids[:1].id,
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id,
            'reference': 'TEST-CORREGIR-1', 'sale_order_ids': [Command.set(orden.ids)]})
        tx._set_pending()
        datos = self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'se_esta_pagando'))
        self.assertIn('«aparte»', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 1.0)])
        # Sin decir nada: la que se está pagando no cuenta como «abierta para corregir»; lo nuevo es otra cotización.
        otra = self.cotizar({'codigo': 'ZZ-CAMA'})
        self.assertTrue(otra['creada'])
        self.assertNotEqual(otra['cotizacion']['numero'], numero)
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 1.0)])

    def test_fuera_de_las_pruebas_vuelve_a_mirar_el_cobro_con_un_cursor_nuevo_y_no_se_cae(self):
        """En producción, después de bloquear la orden se mira el cobro con otro cursor. Aquí ese cursor no ve la orden
        (la prueba no confirma nada en la base): el camino se recorre entero y no frena la corrección."""
        self.cotizar({'codigo': 'ZZ-SOFA'})
        (orden,) = self.ordenes()
        herramientas = self.env['brian.herramientas'].with_user(self.juan)
        hilo = threading.current_thread()
        hilo.testing = False        # solo alrededor de esta llamada: nada más debe creerse fuera de una prueba
        try:
            motivo = herramientas._j_bloquear(orden.sudo())
        finally:
            hilo.testing = True
        self.assertEqual(motivo, '')
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 1.0)])

    def test_con_un_enlace_de_pago_vigente_no_se_toca(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        if 'dcasa_enlace_vence' not in orden._fields:
            self.skipTest('El enlace de pago con vencimiento es de dcasa_zona_ataque.')
        self.env.cr.execute("UPDATE sale_order SET dcasa_enlace_vence = now() at time zone 'utc' + interval '3 hours' "
                            "WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        datos = self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'se_esta_pagando'))
        self.assertIn('enlace de pago', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 1.0)])
        # Vencido el enlace, vuelve a poderse corregir.
        self.env.cr.execute("UPDATE sale_order SET dcasa_enlace_vence = now() at time zone 'utc' - interval '1 hour' "
                            "WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        self.assertTrue(self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero)['corregida'])

    def test_con_una_clave_de_descuento_pendiente_no_se_toca(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.env.cr.execute(
            "INSERT INTO dcasa_descuento_autorizacion (order_id, estado, solicitante_id, tipo, motivo, create_date) "
            "VALUES (%s, 'pendiente', %s, 'porcentaje', 'prueba', now())", [orden.id, self.env.uid])
        self.env.invalidate_all()
        datos = self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero)
        self.assertEqual(datos['motivo'], 'la_ajusto_una_vendedora')
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 1.0)])

    def test_la_que_ajusto_una_persona_no_la_cambia_juan(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        orden.order_line.filtered(lambda linea: linea.product_id.default_code == 'ZZ-SOFA').price_unit = 700.0
        datos = self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'la_ajusto_una_vendedora'))
        self.assertIn('pasar_a_vendedora', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-SOFA', 1.0)])
        self.assertAlmostEqual(orden.amount_untaxed, 700.0)

    def test_la_identica_que_ajusto_una_persona_se_manda_tal_cual_con_su_precio(self):
        self.cotizar({'codigo': 'ZZ-SOFA'})
        (orden,) = self.ordenes()
        orden.order_line.filtered(lambda linea: linea.product_id.default_code == 'ZZ-SOFA').price_unit = 700.0
        self.envejecer(orden, '3 days')
        datos = self.cotizar({'codigo': 'ZZ-SOFA'})
        self.assertTrue(datos['reutilizada'])
        self.assertFalse(datos['corregida'])
        self.assertEqual(self.ordenes(), orden)
        self.assertAlmostEqual(orden.amount_untaxed, 700.0, msg='el precio que dio la vendedora no se pisa')

    def test_la_confirmada_o_la_vencida_no_cuentan_como_abiertas(self):
        self.cotizar({'codigo': 'ZZ-SOFA'})
        (orden,) = self.ordenes()
        self.env.cr.execute("UPDATE sale_order SET validity_date = CURRENT_DATE - 5 WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        nueva = self.cotizar({'codigo': 'ZZ-CAMA'})
        self.assertTrue(nueva['creada'], 'con la anterior vencida no hay nada que corregir: se arma otra')
        self.assertEqual(len(self.ordenes()), 2)


@tagged('post_install', '-at_install')
class TestLaIdenticaALosPreciosDeHoy(CorregirCase):

    def test_la_identica_de_otro_dia_se_rearma_en_la_misma_si_hoy_sale_mas_barata(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        self.sofa.list_price = 700.0
        datos = self.cotizar({'codigo': 'ZZ-SOFA'})
        self.assertEqual(self.ordenes(), orden, 'no se duplica')
        self.assertTrue(datos['reutilizada'])
        self.assertTrue(datos['corregida'], 'cambió el total: el cliente recibe el PDF que reemplaza al anterior')
        self.assertEqual(datos['cotizacion']['numero'], numero)
        self.assertAlmostEqual(orden.amount_untaxed, 700.0)
        self.assertIn('precios de hoy', self.notas(orden))

    def test_si_hoy_sale_mas_cara_se_manda_como_estaba_porque_subir_el_precio_lo_decide_una_persona(self):
        self.cotizar({'codigo': 'ZZ-SOFA'})
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        lineas = orden.order_line.ids
        self.sofa.list_price = 900.0
        datos = self.cotizar({'codigo': 'ZZ-SOFA'})
        self.assertEqual(self.ordenes(), orden)
        self.assertTrue(datos['reutilizada'])
        self.assertFalse(datos['corregida'])
        self.assertAlmostEqual(orden.amount_untaxed, 800.0, msg='la cotización vigente conserva su precio')
        self.assertAlmostEqual(datos['cotizacion']['subtotal'], 800.0)
        self.assertEqual(orden.order_line.ids, lineas, 'el intento se deshizo entero')
        self.assertNotIn('precios de hoy', self.notas(orden))

    def test_corregir_no_acorta_la_fecha_que_alargo_alguien_del_equipo(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.env.cr.execute("UPDATE sale_order SET validity_date = CURRENT_DATE + 40 WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        larga = orden.validity_date
        self.assertTrue(self.cotizar({'codigo': 'ZZ-CAMA'}, corrige=numero)['corregida'])
        self.assertEqual(orden.validity_date, larga)

    def test_si_el_precio_no_cambio_no_deja_nota_ni_dice_corregida(self):
        self.cotizar({'codigo': 'ZZ-SOFA'})
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        datos = self.cotizar({'codigo': 'ZZ-SOFA'})
        self.assertTrue(datos['reutilizada'])
        self.assertFalse(datos['corregida'])
        self.assertNotIn('precios de hoy', self.notas(orden))
        self.assertFalse(orden.dcasa_juan_corregida_en)


@tagged('post_install', '-at_install')
class TestCorregirConElEnvio(EnviosJuanCase):

    def test_el_envio_se_queda_y_su_promocion_se_revisa_con_la_compra_nueva(self):
        numero = self.cotizar({'codigo': 'ZZ-SOFA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.sumar(self.costa)
        self.assertEqual(sorted(orden.order_line.filtered('is_delivery').mapped('price_unit')), [-45.0, 45.0])
        # De $800 a $90: la compra ya no llega al mínimo de la promoción. El envío sigue; la promoción se va.
        datos = self.cotizar({'codigo': 'ZZ-MESA'}, corrige=numero)
        self.assertTrue(datos['corregida'])
        self.assertEqual(datos['cotizacion']['numero'], numero)
        self.assertEqual(orden.order_line.filtered('is_delivery').mapped('price_unit'), [45.0])
        self.assertAlmostEqual(orden.amount_untaxed, 90.0 + 45.0)
        productos = orden.order_line.filtered(lambda linea: not linea.display_type and not linea._dcasa_es_envio())
        self.assertEqual(productos.mapped('product_id.default_code'), ['ZZ-MESA'])
        # De vuelta a una compra grande, con dos productos: la promoción vuelve, como en una cotización de hoy, y los
        # productos quedan juntos antes del envío (el PDF no los mezcla).
        datos = self.cotizar({'codigo': 'ZZ-SOFA'}, {'codigo': 'ZZ-CAMA'}, corrige=numero)
        self.assertTrue(datos['corregida'])
        self.assertEqual(sorted(orden.order_line.filtered('is_delivery').mapped('price_unit')), [-45.0, 45.0])
        self.assertAlmostEqual(orden.amount_untaxed, 800.0 + 349.99)
        en_orden = orden.order_line.sorted(lambda linea: (linea.sequence, linea.id))
        self.assertEqual([linea._dcasa_es_envio() for linea in en_orden], [False, False, True, True])
