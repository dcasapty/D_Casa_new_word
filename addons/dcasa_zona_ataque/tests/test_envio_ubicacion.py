"""Envío o retiro obligatorio y «🚚 Envío» con la ubicación exacta (aprobados por el dueño el 2026-12-19, puntos 2 y 3).

El caso real (S04143): entrega directa a domicilio en La Chorrera (ni Ferguson ni Uno Express). La zona sola no basta:
el chofer necesita el punto exacto que la clienta compartió.

* Con el interruptor de la Zona encendido (de fábrica), el comprobante no va a Caja sin decir cómo se entrega;
  apagado, no se exige. A domicilio hace falta la zona, el precio del envío Y la ubicación exacta; «Retira en la
  tienda» y «Sucursal de Ferguson» pasan. El enlace de pago ya no depende del envío (2026-12-20): solo pregunta si es
  envío o retiro (``test_enlace_pago.py``).
* Ventas y Juan vienen apagados; encendidos, sus ventas no se confirman sin decir cómo se entregan (un pago en marcha
  nunca se frena).
* «Calcular con su ubicación» da el MISMO envío que Juan para ese punto; «Agregar a la cotización» lo suma y pone esa
  dirección de entrega.
* «Pedir ubicación al cliente» manda el enlace del mapa de Juan por el camino de la Zona y queda pendiente; al marcarlo,
  «📍 Ubicación recibida» y «Calcular con su ubicación» ya sirve. Pegar un enlace de Google Maps o coordenadas también.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import SALUDO, ComprobanteCase

# Junto a «Villa Prueba II» del fixture de envíos (La Chorrera), como en las pruebas de dcasa_ubicacion.
CERCA = (8.9012, -79.8013)


class EntregaCase(ComprobanteCase):

    def setUp(self):
        super().setUp()
        self.retiro = self._metodo_de_retiro()
        # Sin dcasa_barras (el «Es retiro en la tienda» de Bodega), el retiro de prueba es el de este método.
        parche = patch.object(type(self.env['dcasa.za.caso']), '_za_metodo_retiro', return_value=self.retiro)
        parche.start()
        self.addCleanup(parche.stop)
        self.ajustes = self.env['dcasa.za.ajustes'].obtener()

    def _metodo_de_retiro(self):
        Carrier = self.env['delivery.carrier'].sudo()
        if 'dcasa_es_retiro' in Carrier._fields:
            existente = Carrier.search([('dcasa_es_retiro', '=', True)], limit=1)
            if existente:
                return existente
        producto = self.env['product.product'].sudo().create({'name': 'Retiro de prueba', 'type': 'service',
                                                              'list_price': 0, 'sale_ok': False})
        valores = {'name': 'Retiro en tienda (prueba)', 'delivery_type': 'fixed', 'fixed_price': 0,
                   'product_id': producto.id}
        if 'dcasa_es_retiro' in Carrier._fields:
            valores['dcasa_es_retiro'] = True
        return Carrier.create(valores)

    def sin_entrega(self, caso):
        """La cotización de la Zona sin decir cómo se entrega (ni retiro, ni envío)."""
        return self.cotizada(caso, retiro=False)

    def con_envio_escrito(self, caso):
        """La cotización con el envío a «Costa Inventada» (la zona que escribió el cliente), sin su punto."""
        self.con_tarifa_aprobada()
        orden = self.sin_entrega(caso)
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': 'Costa Inventada'},
                                   orden_id=orden.id)
        self.assertTrue(datos['envio']['agregado'], datos['envio'])
        return orden

    def listo_para_caja(self, caso, orden):
        """Confirmada, con el chat del QR abierto y el comprobante del cliente."""
        self.confirmada(orden)
        self.za.za_enviar(caso.id, SALUDO)
        return self.del_cliente_con_comprobante(caso)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnvioORetiroObligatorio(EntregaCase):

    def test_de_fabrica_la_zona_lo_exige_y_ventas_y_juan_no(self):
        self.assertTrue(self.ajustes.envio_obligatorio_zona)
        self.assertFalse(self.ajustes.envio_obligatorio_ventas)
        self.assertFalse(self.ajustes.envio_obligatorio_juan)

    def test_sin_decir_como_se_entrega_no_va_a_caja(self):
        _p, _c, _l, caso = self.caso_de_persona('Nayeli Sin Decir', '61030001')
        orden = self.sin_entrega(caso)
        entrega = self.Caso._za_entrega_como_dict(orden)
        self.assertEqual(entrega['falta'], 'sin_decir')
        mensaje = self.listo_para_caja(caso, orden)
        with self.assertRaisesRegex(UserError, 'di cómo se entrega'):
            self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        self.assertFalse(self.Comprobante.search([('orden_id', '=', orden.id)]))

    def test_con_el_interruptor_apagado_no_se_exige(self):
        self.ajustes.envio_obligatorio_zona = False
        _p, _c, _l, caso = self.caso_de_persona('Nayeli Apagado', '61030002')
        orden = self.sin_entrega(caso)
        self.assertFalse(self.Caso._za_falta_como_se_entrega(orden))
        mensaje = self.listo_para_caja(caso, orden)
        self.assertTrue(self.a_caja(caso, mensaje, orden))

    def test_a_domicilio_la_zona_sola_no_basta(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Domicilio', '61030003')
        orden = self.con_envio_escrito(caso)
        entrega = self.Caso._za_entrega_como_dict(orden)
        self.assertEqual((entrega['opcion'], entrega['falta']), ('domicilio', 'sin_punto'))
        self.assertIn('ubicación exacta', entrega['mensaje'])
        # El enlace de pago ya no depende del envío (el dueño, 2026-12-20): sale, y avisa del punto sin frenar.
        self.completar_datos(partner)
        enlace = self.za.za_enlace_de_pago(caso.id, orden.id)
        self.assertTrue(enlace['listo'], enlace['faltan'])
        self.assertTrue(any('ubicación exacta' in aviso for aviso in enlace['avisos']), enlace['avisos'])
        mensaje = self.listo_para_caja(caso, orden)
        with self.assertRaisesRegex(UserError, 'falta la ubicación exacta'):
            self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        # Con su punto confirmado (lo compartió por el chat), sí.
        partner._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
        self.assertFalse(self.Caso._za_falta_como_se_entrega(orden))
        self.assertTrue(self.a_caja(caso, mensaje, orden))

    def test_un_punto_escrito_a_mano_o_sin_confirmar_no_cuenta(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Aproximada', '61030004')
        orden = self.con_envio_escrito(caso)
        partner._dcasa_poner_ubicacion(*CERCA, 'busqueda', confirmada=False)
        self.assertEqual(self.Caso._za_entrega_como_dict(orden)['falta'], 'sin_punto')

    def test_retira_en_la_tienda_pasa(self):
        _p, _c, _l, caso = self.caso_de_persona('Nayeli Retira', '61030005')
        orden = self.sin_entrega(caso)
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'retiro': True}, orden_id=orden.id)
        self.assertEqual(datos['entrega']['opcion'], 'retiro')
        self.assertFalse(datos['entrega']['mensaje'])
        mensaje = self.listo_para_caja(caso, orden)
        self.assertTrue(self.a_caja(caso, mensaje, orden))

    def test_sucursal_de_ferguson_pasa_y_lleva_su_flete(self):
        ferguson = self.env['delivery.carrier'].sudo()._dcasa_ferguson_crear()
        ferguson.is_published = True
        _p, _c, _l, caso = self.caso_de_persona('Nayeli Ferguson', '61030006')
        orden = self.sin_entrega(caso)
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'ferguson': True}, orden_id=orden.id)
        self.assertTrue(datos['ferguson'])
        self.assertEqual(datos['envio']['estado'], 'ferguson')
        self.assertEqual(orden.carrier_id, ferguson)
        sitio = self.env['website'].sudo().search([], order='id', limit=1)
        flete = orden.order_line.filtered('is_delivery')
        self.assertEqual(flete.price_unit, sitio._dcasa_flete_monto())
        self.assertEqual(datos['entrega']['opcion'], 'ferguson')
        self.assertFalse(self.Caso._za_falta_como_se_entrega(orden))
        # Y si después va a domicilio, el flete a Ferguson sale.
        self.con_tarifa_aprobada()
        datos = self.za.za_cotizar(caso.id, self.lineas(self.cama), envio={'lugar': 'Costa Inventada'},
                                   orden_id=orden.id)
        self.assertTrue(datos['envio']['agregado'], datos['envio'])
        self.assertFalse(orden.carrier_id.dcasa_ferguson)
        self.assertEqual(len(orden.order_line.filtered(lambda ln: ln.is_delivery and ln.price_unit > 0)), 1)

    def test_ventas_apagado_confirma_y_encendido_no(self):
        orden = self.env['sale.order'].create({'partner_id': self.env['res.partner'].create({'name': 'Tienda'}).id,
                                               'order_line': [(0, 0, {'product_id': self.cama.id})]})
        self.assertEqual(orden._dcasa_canal_de_entrega(), 'ventas')
        copia = orden.copy()
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')
        self.ajustes.envio_obligatorio_ventas = True
        with self.assertRaisesRegex(UserError, 'Antes de confirmar, di cómo se entrega'):
            copia.action_confirm()
        copia.carrier_id = self.retiro
        copia.action_confirm()
        self.assertEqual(copia.state, 'sale')

    def test_juan_apagado_confirma_y_encendido_no(self):
        juan = self.env.ref('dcasa_conversaciones.user_juan')
        cliente = self.env['res.partner'].create({'name': 'Cliente de Juan'})
        orden = self.env['sale.order'].with_user(juan).sudo().create({
            'partner_id': cliente.id, 'order_line': [(0, 0, {'product_id': self.cama.id})]})
        orden = self.env['sale.order'].browse(orden.id)
        self.assertEqual(orden._dcasa_canal_de_entrega(), 'juan')
        self.ajustes.envio_obligatorio_juan = True
        with self.assertRaisesRegex(UserError, 'Antes de confirmar'):
            orden.action_confirm()
        self.ajustes.envio_obligatorio_juan = False
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')

    def test_un_pago_en_marcha_nunca_se_frena(self):
        self.ajustes.envio_obligatorio_ventas = True
        orden = self.env['sale.order'].create({'partner_id': self.env['res.partner'].create({'name': 'Paga'}).id,
                                               'order_line': [(0, 0, {'product_id': self.cama.id})]})
        proveedor = self.env['payment.provider'].sudo().with_context(active_test=False).search([], limit=1)
        metodo = self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1)
        if not (proveedor and metodo):
            self.skipTest('Sin una pasarela de pago instalada no hay transacción que simular.')
        self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'reference': f'ZPRUEBA-{orden.id}',
            'state': 'pending', 'sale_order_ids': [(6, 0, orden.ids)]})
        orden.action_confirm()
        self.assertEqual(orden.state, 'sale')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnvioConLaUbicacion(EntregaCase):

    def test_calcular_con_su_ubicacion_es_el_envio_de_juan(self):
        tarifa = self.con_tarifa_aprobada()
        self.assertTrue(tarifa)
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Punto', '61030010')
        with self.assertRaisesRegex(UserError, 'Todavía no tenemos la ubicación exacta'):
            self.za.za_envio_con_ubicacion(caso.id)
        partner._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
        precio = self.za.za_envio_con_ubicacion(caso.id)
        # Lo mismo que cotiza Juan con ese punto: el lugar de la tabla del punto y su tarjeta del motor.
        lugar = partner.dcasa_ubic_lugar_id
        self.assertEqual(lugar.name, 'Villa Prueba II')
        juan = self.env['brian.herramientas'].sudo()._j_envio_tarjeta(lugar)
        self.assertEqual((precio['lugar_id'], precio['envio']), (lugar.id, juan['total']))
        self.assertEqual(precio['ubicacion']['estado'], 'recibida')
        self.assertFalse(precio['puede_agregar'])
        # Con la cotización armada, «Agregar a la cotización» suma ESE envío y pone esa dirección de entrega.
        orden = self.sin_entrega(caso)
        datos = self.za.za_envio_agregar_con_ubicacion(caso.id)
        self.assertTrue(datos['envio']['agregado'], datos['envio'])
        envio = orden.order_line.filtered(lambda ln: ln.dcasa_envio_lugar_id == lugar)
        self.assertEqual(envio.price_unit, juan['total'])
        self.assertEqual(orden.partner_shipping_id, partner)
        self.assertEqual(datos['entrega']['falta'], '')
        self.assertFalse(self.Caso._za_falta_como_se_entrega(orden))
        self.assertEqual(len(self.envios()), 0, 'calcular y agregar no le escriben al cliente')

    def test_pedir_ubicacion_manda_el_enlace_de_juan_y_queda_pendiente(self):
        self.con_tarifa_aprobada()
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Enlace', '61030011')
        self.za.za_enviar(caso.id, SALUDO)
        antes = len(self.envios())
        resultado = self.za.za_pedir_ubicacion(caso.id)
        self.assertFalse(resultado['ya_estaba'])
        salidos = self.envios()[antes:]
        self.assertEqual(len(salidos), 1)
        texto = salidos[0].get('texto') or ''
        self.assertIn('📍 Para llevártelo exacto', texto)
        self.assertIn('/u/', texto)
        self.assertEqual(resultado['ubicacion']['estado'], 'pedida')
        enlace = self.env['dcasa.ubicacion.enlace'].sudo().search([('dcasa_za_caso_id', '=', caso.id)])
        self.assertEqual(len(enlace), 1)
        self.assertFalse(enlace.conversacion_id, 'Juan no le escribe solo al cliente de la Zona')
        self.assertEqual(self.za.za_tarjeta(caso.id)['ubicacion_entrega'], 'pedida')
        # Un doble clic no manda otro enlace.
        self.assertTrue(self.za.za_pedir_ubicacion(caso.id)['ya_estaba'])
        self.assertEqual(len(self.envios()), antes + 1)
        # El cliente marca su casa en la página del enlace: «📍 Ubicación recibida» y ya se calcula con ella.
        enlace._confirmar(*CERCA, 'pin', referencia='Casa 12, portón negro')
        estado = self.za.za_envio_ubicacion(caso.id)
        self.assertEqual(estado['estado'], 'recibida')
        self.assertTrue(estado['enlaces']['google'].startswith('https://www.google.com/maps/'))
        self.assertEqual(self.za.za_tarjeta(caso.id)['ubicacion_entrega'], 'recibida')
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'Ubicación recibida' in (e.detalle or '')))
        self.assertTrue(self.za.za_envio_con_ubicacion(caso.id)['con_precio'])
        self.assertEqual(partner.dcasa_referencia, 'Casa 12, portón negro')

    def test_pedir_ubicacion_respeta_los_frenos_de_la_zona(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Freno', '61030012')
        self.za.za_enviar(caso.id, SALUDO)
        partner.sudo().dcasa_no_contactar = True
        with self.assertRaises(UserError):
            self.za.za_pedir_ubicacion(caso.id)
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_pedir_ubicacion(caso.id)

    def test_pegar_un_enlace_de_google_maps_o_coordenadas(self):
        self.con_tarifa_aprobada()
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Pega', '61030013')
        with self.assertRaisesRegex(UserError, 'no trae el punto'):
            self.za.za_poner_ubicacion(caso.id, 'https://maps.google.com/?q=Super 99')
        r = self.za.za_poner_ubicacion(caso.id, f'https://www.google.com/maps/@{CERCA[0]},{CERCA[1]},17z')
        self.assertEqual(r['ubicacion']['estado'], 'recibida')
        self.assertEqual(partner.dcasa_ubic_origen, 'enlace')
        r = self.za.za_poner_ubicacion(caso.id, f'{CERCA[0]}, {CERCA[1]}')
        self.assertEqual(partner.dcasa_ubic_origen, 'pin')
        self.assertTrue(r['ubicacion']['con_precio'])
        with self.assertRaisesRegex(UserError, 'lejos de donde entregamos'):
            self.za.za_poner_ubicacion(caso.id, '9.6, -82.8')
