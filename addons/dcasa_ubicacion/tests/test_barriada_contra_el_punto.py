"""El punto exacto contra el envío de la barriada escrita (revisión adversarial del 2026-12-10).

Primero la barriada: Juan suma el envío con el lugar que el cliente ESCRIBIÓ y después le pide la ubicación exacta. La
revisión encontró que (1) cuando llegaba el punto, el envío se quedaba con el precio de la barriada escrita aunque el
punto cayera a 45 km (y así también se ganaba la promoción escribiendo una barriada de otra zona); (2) con un punto de
hoy en otro lugar, después del sí no se pedía la ubicación de ESTA entrega; (3) el mensaje del enlace volvía a
preguntar «¿Te lo sumamos a tu pedido?» con el envío ya sumado; y (7) sin el PDF se perdía el pedido de la ubicación.
Las pruebas del revisor están aquí con nombres propios; los lugares y precios son los del fixture de envíos.

Segunda revisión (sobre aa42087): el clip miraba solo la venta más nueva; «igual» no miraba la promoción que el punto
SÍ gana; con la venta confirmada se le hablaba del costo al cliente y se pasaba a una persona; la nota decía «desde la
página del pedido» con el enlace de Juan; el precio corregido perdía los cargos aparte y el ITBMS."""
import json
from unittest.mock import patch

from odoo.addons.dcasa_conversaciones.tests.test_cotizacion_automatica import PDF_DE_PRUEBA, RENDER
from odoo.tests import tagged

from .common import CERCA
from .test_envio_con_casa_marcada import promocion_de_hoy
from .test_ubicacion_actual import CotizarComoJuan

# Junto a «Amelia Ficticia» (San Miguelito, a 45 km): otro lugar de la tabla, mucho más caro que «Barrio Prueba».
EN_AMELIA = (8.9607, -79.8607)
EN_BARRIO_PRUEBA = (8.9001, -79.8001)     # Panamá Oeste (la promoción de prueba: gratis)
EN_LOS_ENSAYOS = (8.9102, -79.8102)       # Panamá Oeste, más lejos (otro precio)


def envio_de(orden):
    return orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)


@tagged('post_install', '-at_install')
class TestBarriadaContraElPunto(CotizarComoJuan):

    def setUp(self):
        super().setUp()
        self.pdf = self.startPatcher(patch(RENDER, return_value=PDF_DE_PRUEBA))
        Lugar = self.env['dcasa.envio.lugar']
        self.barato = Lugar.search([('name', '=', 'Barrio Prueba')], limit=1)
        self.caro = Lugar.search([('name', '=', 'Amelia Ficticia')], limit=1)

    def total(self, lugar):
        return self.env['dcasa.envio.tarifa'].sudo().cotizar_lugar(lugar)['total']

    def sumar_la_barriada(self, lugar=None, orden=None):
        """El cliente escribe la barriada, Juan le da el precio y, con su sí, lo suma a la cotización."""
        orden = orden or self.cotizacion_de_la_conversacion()
        lugar = lugar or self.barato
        self.assertEqual(self.cotizar(lugar=lugar.name)['estado'], 'precio')
        sumado = self.herramienta('agregar_envio', lugar_id=lugar.id)
        self.assertTrue(sumado['sumado'], sumado)
        return orden, sumado

    def llega_el_punto(self, punto):
        """Lo que hace ``POST /dcasa/juan/v1/ubicacion`` (el clip): guarda el punto, pone al día el envío ya sumado y
        vuelve a cotizar sin lugar."""
        self.ficha._dcasa_poner_ubicacion(*punto, 'whatsapp', confirmada=True)
        cambio = self.conv._dcasa_ubic_envio_al_punto_nuevo(self.ficha)
        return cambio, self.conv._dcasa_ubic_envio_tras_el_punto(self.cotizar(), cambio)

    def pago_abierto(self, orden):
        proveedor = self.env.ref('payment.payment_provider_transfer').sudo()
        proveedor.state = 'test'
        metodo = proveedor.payment_method_ids[:1] or self.env.ref('payment_custom.payment_method_wire_transfer')
        return self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'reference': f'BARR-{orden.id}',
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': self.ficha.id,
            'sale_order_ids': [(6, 0, orden.ids)], 'operation': 'online_redirect'})

    def enlace_de_juan(self):
        self.env['brian.herramientas'].with_context(juan_conversacion_id=self.conv.id)._juan_enlace_de_ubicacion()
        return self.env['dcasa.ubicacion.enlace'].sudo().search([('conversacion_id', '=', self.conv.id)],
                                                                order='id desc', limit=1)

    def lo_que_escribio_juan(self):
        return ' '.join(self.conv.mensaje_ids.filtered(lambda m: m.autor == 'bot').mapped('texto'))

    # --- (1) el clip: el punto exacto manda ---------------------------------------------------------------------

    def test_el_punto_exacto_en_otra_zona_corrige_el_envio(self):
        """Revisor 1: escribe una barriada barata, dice que sí y después comparte su ubicación exacta (a 45 km)."""
        orden, sumado = self.sumar_la_barriada()
        self.assertIn('ubicación exacta', sumado['instruccion'])
        self.assertNotEqual(self.total(self.barato), self.total(self.caro))
        cambio, envio = self.llega_el_punto(EN_AMELIA)
        self.assertEqual(cambio['estado'], 'corregido')
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.caro, 'el envío es el del punto exacto')
        self.assertEqual(envio_de(orden).price_unit, self.total(self.caro), 'con el precio de la calculadora')
        self.assertEqual(len(envio_de(orden)), 1)
        self.assertEqual(envio['frase_para_el_cliente'].split('.')[0] + '.',
                         f'Con tu ubicación exacta el envío queda en {self.precio_de(self.caro)}.')
        self.assertTrue(envio['envio_corregido'])
        self.assertTrue(envio['cotizacion']['envio_ya_sumado'])
        self.assertIn('no le preguntes si se lo sumas', envio['instruccion'])

    def test_la_promocion_sale_del_punto_de_verdad(self):
        """Escribir una barriada de Panamá Oeste (envío gratis) no regala el envío a San Miguelito."""
        promocion_de_hoy(self.env)
        orden = self.cotizacion_de_la_conversacion()
        orden.order_line.price_unit = 250
        self.sumar_la_barriada(orden=orden)
        self.assertTrue(orden.order_line.filtered('dcasa_promocion_envio_id'), 'Barrio Prueba: gratis')
        cambio, _envio = self.llega_el_punto(EN_AMELIA)
        self.assertEqual(cambio['estado'], 'corregido')
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.caro)
        self.assertFalse(orden.order_line.filtered('dcasa_promocion_envio_id'),
                         'la promoción de hoy no aplica en Panamá: se calcula con el punto, no con lo escrito')

    def test_el_mismo_precio_no_cambia_nada(self):
        self.assertEqual(self.total(self.barato), self.total(self.villa), 'en el fixture cuestan lo mismo')
        orden, _sumado = self.sumar_la_barriada()
        cambio, envio = self.llega_el_punto(CERCA)          # cae en «Villa Prueba II»
        self.assertEqual(cambio['estado'], 'igual')
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.barato, 'no se toca')
        self.assertTrue(envio['cotizacion']['envio_ya_sumado'])
        self.assertIn('no le repitas el precio', envio['instruccion'])

    def test_con_un_pago_en_curso_no_se_toca_y_pasa_a_una_vendedora(self):
        orden, _sumado = self.sumar_la_barriada()
        self.pago_abierto(orden)
        antes = envio_de(orden).price_unit
        cambio, envio = self.llega_el_punto(EN_AMELIA)
        self.assertEqual((cambio['estado'], cambio['motivo']), ('sin_cambiar', 'pago'))
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.barato)
        self.assertEqual(envio_de(orden).price_unit, antes)
        nota = orden.message_ids.filtered(lambda m: 'ubicación exacta' in (m.body or ''))
        self.assertTrue(nota, 'nota para la vendedora')
        for texto in ('Amelia Ficticia', 'Barrio Prueba', self.precio_de(self.caro), 'pago en curso'):
            self.assertIn(texto, nota[0].body)
        self.assertEqual(envio['estado'], 'envio_sin_cambiar')
        self.assertIn('pasar_a_vendedora', envio['instruccion'])
        self.assertNotIn('$', json.dumps(envio, ensure_ascii=False), 'sin ningún precio del envío')

    def test_una_venta_confirmada_no_le_quita_el_precio_a_una_consulta_nueva(self):
        """Segunda revisión (3): por el clip, una venta confirmada sin entregar no se toca ni tapa el precio del
        punto."""
        orden, _sumado = self.sumar_la_barriada()
        orden.action_confirm()
        cambio, envio = self.llega_el_punto(EN_AMELIA)
        self.assertIsNone(cambio)
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.barato, 'lo cobrado no se cambia')
        self.assertEqual(envio['estado'], 'precio')
        self.assertIn(self.precio_de(self.caro), envio['frase_para_el_cliente'])

    def test_el_clip_corrige_la_cotizacion_con_envio_aunque_haya_otra_mas_nueva(self):
        """Segunda revisión (1): con otra cotización más nueva sin envío, el clip miraba solo esa y el envío de lo
        escrito se quedaba con su precio. Ahora elige la misma que el enlace de Juan."""
        orden, _sumado = self.sumar_la_barriada()
        nueva = self.cotizacion_de_la_conversacion()
        self.assertNotEqual(nueva, orden)
        self.assertEqual(self.env['brian.herramientas'].sudo()._ubic_cotizacion_con_envio(self.conv), orden)
        cambio, envio = self.llega_el_punto(EN_AMELIA)
        self.assertEqual((cambio['estado'], cambio['orden']), ('corregido', orden.name))
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.caro)
        self.assertEqual(envio['cotizacion']['numero'], orden.name)

    def test_el_mismo_precio_con_la_promocion_del_punto_se_corrige(self):
        """Segunda revisión (2): lo escrito en Panamá (sin promoción) y el punto en Panamá Oeste (gratis hoy) cuestan lo
        mismo en la tabla, pero el punto gana la promoción: no es «igual»."""
        promocion_de_hoy(self.env)
        capital = self.env['dcasa.envio.lugar'].sudo().create({
            'name': 'Barriada de la Capital', 'tipo': 'barrio', 'dist': 'Panamá', 'prov': 'Panamá',
            'corr': 'Santa Prueba', 'km': self.barato.km, 'peaje': False, 'estado': 'ok', 'lat': 9.30, 'lon': -79.40})
        self.env.cr.execute('UPDATE dcasa_envio_lugar SET revisado = true WHERE id = %s', [capital.id])
        capital.invalidate_recordset()
        self.assertEqual(self.total(capital), self.total(self.barato), 'mismo precio en la tabla')
        orden = self.cotizacion_de_la_conversacion()
        orden.order_line.price_unit = 250
        self.assertTrue(orden._dcasa_envio_poner(capital, self.total(capital))['puesto'])
        self.assertFalse(orden.order_line.filtered('dcasa_promocion_envio_id'), 'Panamá: sin promoción')
        cambio, _envio = self.llega_el_punto(EN_BARRIO_PRUEBA)
        self.assertEqual(cambio['estado'], 'corregido')
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.barato)
        self.assertTrue(orden.order_line.filtered('dcasa_promocion_envio_id'), 'la promoción del punto se aplica')

    def test_corregido_y_luego_agregar_envio_deja_una_sola_promocion(self):
        """Segunda revisión: corregido con el punto y después «sí, súmalo»: una sola línea de envío y una promoción."""
        promocion_de_hoy(self.env)
        ensayos = self.env['dcasa.envio.lugar'].search([('name', '=', 'Los Ensayos'), ('tipo', '=', 'corregimiento')],
                                                       limit=1)
        self.assertNotEqual(self.total(self.barato), self.total(ensayos))
        orden = self.cotizacion_de_la_conversacion()
        orden.order_line.price_unit = 250
        self.sumar_la_barriada(orden=orden)
        cambio, _envio = self.llega_el_punto(EN_LOS_ENSAYOS)
        self.assertEqual(cambio['estado'], 'corregido')
        self.herramienta('agregar_envio', lugar_id=ensayos.id)
        promos = orden.order_line.filtered('dcasa_promocion_envio_id')
        self.assertEqual(len(envio_de(orden)), 1)
        self.assertEqual(envio_de(orden).price_unit, self.total(ensayos))
        self.assertEqual(len(promos), 1)
        self.assertEqual(promos.price_unit, -self.total(ensayos))

    def test_el_precio_corregido_por_el_clip_dice_el_itbms_como_cotizar_envio(self):
        """Segunda revisión (5): la frase corregida lleva lo que cotizar_envio dice después del precio."""
        self.patch(type(self.env['sale.order']), '_dcasa_envio_lleva_itbms', lambda _self: True)
        self.sumar_la_barriada()
        _cambio, envio = self.llega_el_punto(EN_AMELIA)
        self.assertEqual(envio['frase_para_el_cliente'].split(' Ya está así')[0],
                         f'Con tu ubicación exacta el envío queda en {self.precio_de(self.caro)}. '
                         'Al envío se le suma el ITBMS.')

    def test_el_precio_corregido_por_el_enlace_dice_el_itbms(self):
        self.patch(type(self.env['sale.order']), '_dcasa_envio_lleva_itbms', lambda _self: True)
        self.sumar_la_barriada()
        self.enlace_de_juan()._confirmar(*EN_AMELIA, 'gps', precision=10)
        self.assertIn(f'el envío queda en {self.precio_de(self.caro)}. Al envío se le suma el ITBMS. Ya está así',
                      self.lo_que_escribio_juan())

    # --- (1) y (3) el enlace (Instagram, Messenger, la API oficial) -------------------------------------------------

    def test_el_enlace_lleva_la_cotizacion_y_corrige_el_envio(self):
        orden, _sumado = self.sumar_la_barriada()
        enlace = self.enlace_de_juan()
        self.assertEqual(enlace.orden_id, orden, 'el enlace lleva la cotización con el envío ya sumado')
        enlace._confirmar(*EN_AMELIA, 'gps', precision=10)
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.caro)
        escrito = self.lo_que_escribio_juan()
        self.assertIn(f'Con tu ubicación exacta el envío queda en {self.precio_de(self.caro)}', escrito)
        self.assertNotIn('¿Te lo sumamos', escrito)

    def test_el_enlace_no_vuelve_a_preguntar_si_se_lo_suma(self):
        """Revisor 2: el envío ya se sumó (dijo que sí) y luego marca la casa con el enlace."""
        self.sumar_la_barriada(lugar=self.villa)
        enlace = self.enlace_de_juan()
        zona = enlace._confirmar(*CERCA, 'gps', precision=10)
        self.assertEqual(zona['lugar'], self.villa)
        texto = enlace._texto_para_la_cliente(zona)
        self.assertNotIn('¿Te lo sumamos', texto, 'ese envío ya estaba sumado: no se le vuelve a preguntar')
        self.assertIn('El envío ya está sumado en tu cotización', texto)
        self.assertNotIn('para el chofer', texto, 'una cotización sin pagar no se le promete al chofer')
        self.assertIn('El envío ya está sumado en tu cotización', self.lo_que_escribio_juan())

    def test_el_enlace_de_la_venta_confirmada_no_habla_del_costo_ni_pasa_a_una_persona(self):
        """Segunda revisión (3): el enlace del aviso al confirmar (o de «Sale hoy») con el punto en otro lugar: lo
        cobrado no se cambia; al equipo, la nota con los dos lugares y precios; al cliente, solo que ya tenemos su
        casa."""
        orden, _sumado = self.sumar_la_barriada()
        orden.action_confirm()
        enlace, _url = self.env['dcasa.ubicacion.enlace']._crear(self.ficha, conversacion=self.conv,
                                                                 creado_por='aviso', orden=orden)
        enlace._confirmar(*EN_AMELIA, 'gps', precision=10)
        escrito = self.lo_que_escribio_juan()
        self.assertIn('Ya tenemos tu casa', escrito)
        self.assertNotIn('costo del envío', escrito)
        self.assertNotEqual(self.conv.estado, 'humano', 'no se pasa a una persona')
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.barato)
        nota = orden.message_ids.filtered(lambda m: 'la venta ya está confirmada' in (m.body or ''))
        self.assertTrue(nota)
        for texto in ('Amelia Ficticia', 'Barrio Prueba', self.precio_de(self.caro)):
            self.assertIn(texto, nota[0].body)

    def test_la_nota_del_enlace_de_juan_no_dice_pagina_del_pedido(self):
        """Segunda revisión (4)."""
        orden, _sumado = self.sumar_la_barriada()
        self.enlace_de_juan()._confirmar(*EN_AMELIA, 'gps', precision=10)
        cuerpos = ' '.join(b or '' for b in orden.message_ids.mapped('body'))
        self.assertNotIn('página del pedido', cuerpos)
        self.assertIn('con el enlace que le mandamos por el chat', cuerpos)

    def test_el_enlace_con_un_pago_en_curso_pasa_a_una_vendedora(self):
        orden, _sumado = self.sumar_la_barriada()
        self.pago_abierto(orden)
        enlace = self.enlace_de_juan()
        enlace._confirmar(*EN_AMELIA, 'gps', precision=10)
        self.assertEqual(envio_de(orden).dcasa_envio_lugar_id, self.barato, 'con un pago en curso no se toca')
        self.assertEqual(self.conv.estado, 'humano', 'la conversación pasa a una vendedora')
        self.assertIn('te lo confirma una vendedora', self.lo_que_escribio_juan())
        self.assertTrue(orden.message_ids.filtered(lambda m: 'ubicación exacta' in (m.body or '')))

    # --- (2) un punto de hoy en otro lugar no es el de esta entrega ---------------------------------------------------

    def test_punto_de_hoy_en_otra_zona_pide_la_ubicacion_de_esta_entrega(self):
        """Revisor 4: compartió su ubicación hoy (en el trabajo, a 45 km) y luego pide el envío a su barriada: se suma
        la barriada y Juan le pide la ubicación exacta de ESA entrega."""
        self.ficha._dcasa_poner_ubicacion(*EN_AMELIA, 'whatsapp')
        _orden, sumado = self.sumar_la_barriada()
        self.assertIn('ubicación exacta', sumado['instruccion'])

    def test_punto_de_hoy_en_el_mismo_lugar_no_la_vuelve_a_pedir(self):
        self.ficha._dcasa_poner_ubicacion(*CERCA, 'whatsapp')
        _orden, sumado = self.sumar_la_barriada(lugar=self.villa)
        self.assertNotIn('ubicación exacta', sumado['instruccion'])

    # --- (7) sin el PDF, la ubicación exacta se pide igual ------------------------------------------------------------

    def test_sin_pdf_igual_pide_la_ubicacion_exacta(self):
        self.pdf.return_value = (b'no es un pdf', 'html')
        _orden, sumado = self.sumar_la_barriada()
        self.assertFalse(sumado['pdf_adjunto'])
        self.assertIn('ubicación exacta', sumado['instruccion'])

    # --- la marca de ``_dcasa_envio_poner`` no se queda pegada ----------------------------------------------------

    def test_la_marca_no_se_queda_pegada(self):
        """Revisor 3: después de ``_dcasa_envio_poner``, «Agregar envío» del panel en la misma petición sigue
        marcando la línea con el lugar del punto."""
        promocion_de_hoy(self.env)
        self.ficha._dcasa_poner_ubicacion(*CERCA, 'whatsapp')
        orden = self.cotizacion_de_la_conversacion()
        orden.order_line.price_unit = 250
        vecina = self.env['dcasa.envio.lugar'].search([('name', '=', 'Villa Prueba')], limit=1)
        self.assertTrue(orden._dcasa_envio_poner(vecina, self.total(vecina))['puesto'])
        orden.set_delivery_line(orden._dcasa_envio_transportista(), 7.0)
        envio = envio_de(orden)
        self.assertEqual(len(envio), 1)
        self.assertEqual(envio.dcasa_envio_lugar_id, self.villa, 'sin la marca, el panel marca con el punto')
        self.assertEqual(len(orden.order_line.filtered('dcasa_promocion_envio_id')), 1)
