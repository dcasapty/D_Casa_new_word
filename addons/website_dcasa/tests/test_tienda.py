from lxml import etree

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTiendaConfigurada(TransactionCase):
    """Auditoría de UX: un cliente puede pagar, elegir la entrega y escribir su dirección de Panamá."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref('website.default_website')

    def test_sitio_en_espanol(self):
        espanol = self.env['res.lang']._lang_get('es_419')
        self.assertEqual(self.website.default_lang_id, espanol)
        self.assertEqual(self.website.language_ids, espanol)

    def test_pagos_sin_pasarela(self):
        pagos = self.env['payment.provider'].search([('state', '=', 'enabled'), ('is_published', '=', True)])
        self.assertEqual(set(pagos.mapped('name')), {'Yappy', 'Pago en la tienda'})
        for pago in pagos:
            self.assertIn('WhatsApp', str(pago.with_context(lang='es_419').pending_msg))
        # Cada uno con su propio método: si no, Yappy saldría con el nombre del método de Odoo.
        self.assertEqual(len(pagos.payment_method_ids), 2)
        self.assertEqual(set(pagos.payment_method_ids.mapped('name')), {'Yappy', 'Pago en la tienda'})

    def test_la_transferencia_ya_no_se_ofrece(self):
        """Decisión de la dueña (2026-12-09): ni en una base nueva ni al volver a configurar la tienda (lo que corren la
        instalación y las migraciones) sale la transferencia bancaria; Yappy y el pago en la tienda siguen igual."""
        transferencia = self.env.ref('payment.payment_provider_transfer')
        self.assertEqual(transferencia.state, 'disabled')
        self.assertFalse(transferencia.is_published)
        # Si alguien la encendió (o la base viene de antes), configurar la tienda la vuelve a apagar.
        transferencia.write({'state': 'enabled', 'is_published': True})
        self.website._dcasa_configurar_tienda()
        self.assertEqual((transferencia.state, transferencia.is_published), ('disabled', False))
        self.assertEqual(self.env['website']._dcasa_retirar_pagos(), 0, 'Se puede volver a correr')
        pagos = self.env['payment.provider'].search([('state', '=', 'enabled'), ('is_published', '=', True)])
        self.assertEqual(set(pagos.mapped('name')), {'Yappy', 'Pago en la tienda'})
        self.assertNotIn('transfer', ' '.join(str(p.with_context(lang='es_419').pending_msg) for p in pagos).lower())

    def test_la_migracion_apaga_la_transferencia_y_corrige_la_portada(self):
        """Lo que hace la migración 19.0.1.18.1 en una base con la transferencia encendida y una copia de la portada
        con las preguntas de antes; una copia reescrita a mano no se toca."""
        import importlib.util

        from odoo.tools.misc import file_path
        spec = importlib.util.spec_from_file_location(
            'mig_transferencia', file_path('website_dcasa/migrations/19.0.1.18.1/post-migrate.py'))
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)
        transferencia = self.env.ref('payment.payment_provider_transfer')
        transferencia.write({'state': 'enabled', 'is_published': True})
        yappy_y_tienda = self.env['payment.provider'].search([('state', '=', 'enabled'), ('is_published', '=', True)])
        yappy_y_tienda -= transferencia
        de_antes = ('<p>Hacemos entregas en La Chorrera, Arraiján, Capira, Panamá y Colón; al interior todavía no. '
                    'El costo y la fecha dependen de tu zona: te los confirma una vendedora por WhatsApp.</p>'
                    '<p>Transferencia bancaria, Yappy o en la tienda (efectivo o Yappy). El mueble se entrega cuando '
                    'está pagado completo. Escríbenos y te explicamos la que mejor te sirve.</p>')
        copia = self.env['ir.ui.view'].create({
            'name': 'Copia de la portada', 'type': 'qweb', 'key': 'website_dcasa.prueba_faq_2026_12',
            'website_id': self.website.id,
            'arch_db': f'<t t-name="website_dcasa.prueba_faq_2026_12"><div>{de_antes}</div></t>'})
        a_mano = ('<p>Transferencia bancaria o Yappy, como prefieras: lo escribió la dueña.</p>'
                  '<p>Al interior todavía no.</p>')
        reescrita = self.env['ir.ui.view'].create({
            'name': 'Copia reescrita', 'type': 'qweb', 'key': 'website_dcasa.prueba_faq_a_mano',
            'website_id': self.website.id,
            'arch_db': f'<t t-name="website_dcasa.prueba_faq_a_mano"><div>{a_mano}</div></t>'})
        self.env.flush_all()
        mig.migrate(self.env.cr, '19.0.1.18.0')
        self.env.invalidate_all()
        self.assertEqual((transferencia.state, transferencia.is_published), ('disabled', False))
        self.assertTrue(all(p.state == 'enabled' and p.is_published for p in yappy_y_tienda),
                        'Yappy y el pago en la tienda no se tocan')
        for idioma in ('en_US', 'es_419'):
            arch = copia.with_context(lang=idioma).arch_db
            with self.subTest(idioma=idioma):
                self.assertNotIn('Transferencia', arch)
                self.assertNotIn('todavía no', arch)
                self.assertIn('al interior enviamos por encomienda', arch)
                self.assertIn('Panamá Oeste, Panamá y Colón', arch)
                self.assertIn('Yappy o en la tienda (efectivo o Yappy)', arch)
                self.assertIn(a_mano, reescrita.with_context(lang=idioma).arch_db, 'lo escrito a mano se respeta')
        mig.migrate(self.env.cr, '19.0.1.18.0')
        self.assertEqual(self.env['website']._dcasa_corregir_textos(), 0, 'Se puede volver a correr')

    def test_la_portada_dice_las_formas_de_pago_y_las_entregas_de_hoy(self):
        """Las preguntas frecuentes de la plantilla: sin transferencia y con el interior por encomienda (sin precios
        ni tiempos inventados)."""
        arco = etree.tostring(self.env.ref('website.homepage').with_context(lang='es_419')._get_combined_arch(),
                              encoding='unicode')
        self.assertNotIn('Transferencia', arco)
        self.assertNotIn('al interior todavía no', arco)
        self.assertIn('Yappy o en la tienda (efectivo o Yappy). El mueble se entrega cuando está pagado completo.',
                      arco)
        self.assertIn('Hacemos entregas en Panamá Oeste, Panamá y Colón, y al interior enviamos por encomienda.',
                      arco)

    def test_no_hay_pago_contra_entrega(self):
        """Decisión de la dueña (2026-10-17): el mueble se entrega pagado completo; se paga en la tienda."""
        cod = self.env.ref('delivery.payment_provider_cod')
        mensaje = str(cod.with_context(lang='es_419').pending_msg)
        self.assertEqual(cod.with_context(lang='es_419').name, 'Pago en la tienda')
        self.assertNotIn('al recibir', mensaje)
        self.assertIn('pagado completo', mensaje)

    def test_el_pedido_hecho_agradece_con_tuteo(self):
        """La voz de la marca es de tú: «¡Gracias por tu compra!», no «Gracias por su orden.» de Odoo."""
        vista = self.env.ref('website_sale.confirmation')
        for idioma in ('es_419', 'en_US'):
            arco = etree.tostring(vista.with_context(lang=idioma)._get_combined_arch(), encoding='unicode')
            self.assertIn('¡Gracias por tu compra!', arco)
            self.assertNotIn('Gracias por su orden.', arco)
            self.assertNotIn('Thank you for your order.', arco)

    def test_copias_viejas_de_la_portada_se_corrigen(self):
        vista = self.env['ir.ui.view'].create({
            'name': 'Copia vieja FAQ', 'type': 'qweb', 'key': 'website_dcasa.prueba_faq_vieja',
            'website_id': self.website.id,
            'arch_db': '<t t-name="website_dcasa.prueba_faq_vieja"><div>'
                       '<p>Sí, llegamos a todo el país. Cuéntanos tu zona por WhatsApp y te decimos costo y fecha '
                       'de entrega.</p><p>Transferencia bancaria, Yappy, o pagas al recibir o en la tienda. '
                       'Escríbenos y te explicamos la que mejor te sirve.</p></div></t>',
        })
        self.assertEqual(self.env['website']._dcasa_corregir_textos(), 1)
        arch = vista.with_context(lang='es_419').arch_db
        self.assertNotIn('todo el país', arch)
        self.assertNotIn('al recibir', arch)
        # En una sola vuelta llega al texto de hoy (2026-12-09): sin transferencia y con el interior por encomienda.
        self.assertNotIn('Transferencia', arch)
        self.assertIn('Panamá Oeste, Panamá y Colón, y al interior enviamos por encomienda', arch)
        self.assertIn('Yappy o en la tienda (efectivo o Yappy)', arch)
        self.assertEqual(self.env['website']._dcasa_corregir_textos(), 0, 'Se puede volver a correr')

    def test_no_promete_entregas_a_todo_panama(self):
        """Las entregas son por zona (decisión de la dueña, 2026-10-17; al interior va por encomienda desde el
        2026-12-09): ni la barra de arriba, ni la portada, ni el pie, ni las copias viejas de la portada prometen
        «todo Panamá»."""
        zonas = 'Entregas en Panamá Oeste, Panamá y Colón'
        for xmlid in ('website.layout', 'website.homepage'):
            arco = etree.tostring(self.env.ref(xmlid).with_context(lang='es_419')._get_combined_arch(),
                                  encoding='unicode')
            with self.subTest(vista=xmlid):
                self.assertNotIn('todo Panamá', arco)
                self.assertIn(zonas, arco)
        vista = self.env['ir.ui.view'].create({
            'name': 'Copia vieja portada', 'type': 'qweb', 'key': 'website_dcasa.prueba_portada_vieja',
            'website_id': self.website.id,
            'arch_db': '<t t-name="website_dcasa.prueba_portada_vieja"><div><strong>Entrega a todo Panamá</strong>'
                       '<summary>¿Hacen entregas a todo Panamá?</summary></div></t>',
        })
        self.env['website']._dcasa_corregir_textos()
        arch = vista.with_context(lang='es_419').arch_db
        self.assertNotIn('todo Panamá', arch)
        self.assertIn(f'<strong>{zonas}</strong>', arch)
        self.assertIn('¿A dónde hacen entregas?', arch)

    def test_el_checkout_pregunta_de_tu_por_la_cuenta(self):
        arco = etree.tostring(self.env.ref('website_sale.address').with_context(lang='es_419')._get_combined_arch(),
                              encoding='unicode')
        self.assertIn('¿Ya tienes cuenta?', arco)
        self.assertNotIn('Already have an account?', arco)

    def test_entregas_sin_envio_gratis_inventado(self):
        entregas = self.env['delivery.carrier'].search([('is_published', '=', True)])
        if 'dcasa_ferguson' in entregas._fields:
            # dcasa_ubicacion suma la tercera: «Lo retiras en una sucursal de Ferguson» (su precio es el del sitio).
            self.assertEqual(len(entregas.filtered('dcasa_ferguson')), 1)
            entregas = entregas.filtered(lambda c: not c.dcasa_ferguson)
        self.assertEqual(len(entregas), 2)
        self.assertTrue(all(entregas.mapped('allow_cash_on_delivery')))
        self.assertEqual(entregas.filtered('dcasa_por_cotizar').mapped('name'),
                         ['Entrega a domicilio: te cotizamos por WhatsApp'])
        self.assertFalse(self.env.ref('delivery.free_delivery_carrier').active)

    def test_direccion_de_panama(self):
        self.assertFalse(self.env.ref('base.pa').zip_required)
        self.assertFalse(self.env.ref('website_sale.address_b2b').active)

    def test_se_puede_repetir(self):
        antes = (self.env['payment.provider'].search_count([]), self.env['delivery.carrier'].search_count([]))
        self.website._dcasa_configurar_tienda()
        despues = (self.env['payment.provider'].search_count([]), self.env['delivery.carrier'].search_count([]))
        self.assertEqual(antes, despues)

    def test_whatsapp_valido(self):
        with self.assertRaises(ValidationError):
            self.website.dcasa_whatsapp_number = 'llámame'
        self.website.dcasa_whatsapp_number = '6026-1919'
        self.assertTrue(self.website._dcasa_whatsapp_url().startswith('https://api.whatsapp.com/send?phone=50760261919&'))


@tagged('post_install', '-at_install')
class TestCheckoutEnLaWeb(HttpCase):

    def test_ficha_con_agregar_como_boton_principal_y_sin_boton_de_whatsapp(self):
        """La dueña (2026-12-11): WhatsApp ya no es un botón de la ficha (queda en el pie, en la franja de avisos y en
        Andrés). El botón principal es «Agregar…» y los sellos de confianza van debajo de él."""
        producto = self.env['product.template'].create({'name': 'Mesa prueba', 'list_price': 50, 'is_published': True})
        html = self.url_open(producto.website_url).text
        self.assertNotIn('o_dcasa_wa_producto', html)
        self.assertNotIn('Pregunta por este mueble por WhatsApp', html)
        self.assertEqual(html.count('id="add_to_cart"'), 1)
        self.assertIn('Agregar al carrito', html)
        self.assertLess(html.index('id="add_to_cart"'), html.index('o_dcasa_sellos'),
                        'los sellos de confianza van debajo del botón de comprar')
        self.assertIn('lang="es', html)

    def test_sin_boton_flotante_en_el_carrito(self):
        # Con «Brian de la tienda» (dcasa_brian_tienda) encendido, la burbuja flotante es la suya: aquí se prueba la de
        # WhatsApp, la que sale con Brian apagado o sin ese módulo.
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian_tienda.activo', 'False')
        self.assertIn('o_dcasa_wa_float', self.url_open('/').text)
        self.assertNotIn('o_dcasa_wa_float', self.url_open('/shop/cart').text)
