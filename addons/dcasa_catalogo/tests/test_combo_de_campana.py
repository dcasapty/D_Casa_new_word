"""El combo de la campaña (diagnóstico de Reyes, 2026-12-09): cada cama de la oferta con su total cama + colchón.

Datos inventados. Cama king 400 → 385 en campaña; su combo de la campaña con el colchón king SIN precio en combo (280
normal) es de 600: la cama se queda en 385 y el colchón va a 215.
"""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .test_combos_armables import COMBO_KING, NORMAL_KING, CombosCommon

CAMPANA_CAMA = 385.0
TOTAL = 600.0
COLCHON_EN_OFERTA = TOTAL - CAMPANA_CAMA   # 215


@tagged('post_install', '-at_install', 'combo_campana')
class TestComboDeCampana(CombosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('base.group_user').write({
            'implied_ids': [Command.link(cls.env.ref('product.group_product_pricelist').id)]})
        Campana = cls.env['dcasa.campana']
        Campana._dcasa_tarifa_del_sitio()
        sitio = cls.env.ref('website.default_website')
        cls.tarifa = cls.env['product.template']._dcasa_campana_tarifas(sitio)[:1]
        cls.cliente.property_product_pricelist = cls.tarifa
        cls.campana = Campana.search([('website_id', '=', sitio.id)]) or Campana.create({'website_id': sitio.id})
        hoy = fields.Date.context_today(cls.campana)
        cls.campana.write({'fecha_inicio': hoy - timedelta(days=1), 'fecha_fin': hoy + timedelta(days=1),
                           'dcasa_rebaja_combos': False})
        cls.plantilla_cama = cls.cama_king.product_tmpl_id
        cls.plantilla_cama.write({'dcasa_black_weekend': True, 'dcasa_campana_precio': CAMPANA_CAMA})
        cls.plantilla_cama.with_user(cls.gerencia).write({
            'dcasa_campana_combo_precio': TOTAL, 'dcasa_campana_combo_colchon_ids': [Command.set(cls.colchon_sin.ids)]})

    def precios(self, orden):
        return {linea.product_id: linea.price_unit for linea in orden.order_line}

    # --- El precio ----------------------------------------------------------------------

    def test_la_cama_se_queda_con_su_campana_y_el_colchon_va_a_la_diferencia(self):
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        cama, colchon = self.linea(orden, self.cama_king), self.linea(orden, self.colchon_sin)
        self.assertEqual(cama.price_unit, CAMPANA_CAMA, 'la cama conserva su precio de campaña')
        self.assertEqual(colchon.price_unit, COLCHON_EN_OFERTA, 'el colchón va a total − cama')
        self.assertEqual(orden.amount_untaxed, TOTAL, 'el par suma justo el total del anuncio')
        self.assertTrue(colchon.dcasa_combo_con_precio)
        self.assertEqual(colchon.dcasa_combo_precio_campana, COLCHON_EN_OFERTA)
        self.assertEqual(colchon.dcasa_combo_cama_id, cama)
        self.assertFalse(cama.dcasa_combo_sin_campana, 'la cama no sale de la campaña')
        self.assertFalse(colchon.dcasa_combo_sin_campana)
        self.assertEqual(colchon.dcasa_combo_ahorro_unitario, 280.0 - COLCHON_EN_OFERTA,
                         'el papel muestra el descuento contra el colchón suelto')

    def test_el_orden_de_las_lineas_no_importa(self):
        orden = self.orden(productos=[self.colchon_sin, self.cama_king])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA})

    def test_agregar_el_colchon_despues_y_quitar_la_cama(self):
        orden = self.orden(productos=[self.cama_king])
        self.env['sale.order.line'].with_user(self.vendedora).create(
            {'order_id': orden.id, 'product_id': self.colchon_sin.id, 'product_uom_qty': 1})
        self.assertEqual(self.linea(orden, self.colchon_sin).price_unit, COLCHON_EN_OFERTA)
        self.linea(orden, self.cama_king).with_user(self.vendedora).unlink()
        colchon = self.linea(orden, self.colchon_sin)
        self.assertEqual(colchon.price_unit, 280.0, 'sin la cama, el colchón vuelve a su precio')
        self.assertFalse(colchon.dcasa_combo_con_precio)
        self.assertFalse(colchon.dcasa_combo_precio_campana)

    def test_un_colchon_con_precio_en_combo_tambien_toma_la_oferta(self):
        """El colchón king tiene su precio en combo (260). En la oferta de la cama va a 215 y la cama sigue en 385."""
        self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_colchon_ids = [
            Command.set((self.colchon_sin | self.colchon_king).ids)]
        orden = self.orden(productos=[self.cama_king, self.colchon_king])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_king: COLCHON_EN_OFERTA})
        self.assertFalse(self.linea(orden, self.cama_king).dcasa_combo_sin_campana)

    def test_un_colchon_que_no_esta_en_la_oferta_sigue_con_su_combo_de_siempre(self):
        orden = self.orden(productos=[self.cama_king, self.colchon_king])
        self.assertEqual(self.precios(orden), {self.cama_king: 400.0, self.colchon_king: COMBO_KING},
                         'combo de siempre: la cama sin campaña y el colchón a su precio en combo')

    def test_dos_colchones_para_una_cama_no_hacen_combo(self):
        orden = self.orden(productos=[self.cama_king])
        self.env['sale.order.line'].with_user(self.vendedora).create(
            {'order_id': orden.id, 'product_id': self.colchon_sin.id, 'product_uom_qty': 2})
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: 280.0})

    def test_dos_camas_y_dos_colchones_son_dos_combos(self):
        orden = self.orden(productos=[self.cama_king])
        self.linea(orden, self.cama_king).with_user(self.vendedora).product_uom_qty = 2
        self.env['sale.order.line'].with_user(self.vendedora).create(
            {'order_id': orden.id, 'product_id': self.colchon_sin.id, 'product_uom_qty': 2})
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA})
        self.assertEqual(orden.amount_untaxed, 2 * TOTAL)

    def test_con_el_interruptor_de_combos_encendido_la_oferta_sigue(self):
        self.campana.dcasa_rebaja_combos = True
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA})

    def test_sin_campana_no_hay_combo_de_campana(self):
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=10), 'fecha_fin': hoy - timedelta(days=5)})
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: 400.0, self.colchon_sin: 280.0})
        self.assertFalse(self.linea(orden, self.colchon_sin).dcasa_combo_con_precio)

    def test_el_precio_de_la_oferta_lo_autorizo_gerencia(self):
        """No cuenta como rebaja de la vendedora: puede rebajar sobre él hasta su tope (10 %) y no más."""
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        colchon = self.linea(orden, self.colchon_sin)
        colchon.with_user(self.vendedora).price_unit = 200.0   # 7 % menos que 215: dentro del tope
        self.assertEqual(colchon.price_unit, 200.0)
        with self.assertRaisesRegex(ValidationError, 'rebajar hasta 10'):
            colchon.with_user(self.vendedora).price_unit = 150.0

    # --- Quién lo pone y qué se valida --------------------------------------------------

    def test_solo_gerencia_pone_el_combo_de_la_campana(self):
        with self.assertRaises(AccessError):
            self.plantilla_cama.with_user(self.vendedora).dcasa_campana_combo_precio = 590.0
        with self.assertRaises(AccessError):
            self.plantilla_cama.with_user(self.vendedora).dcasa_campana_combo_colchon_ids = [Command.clear()]
        with self.assertRaises(AccessError):
            self.env['product.template'].with_user(self.vendedora).with_context(
                default_dcasa_campana_combo_precio=500.0).create({'name': 'CAMA DE PRUEBA NUEVA KING'})

    def test_el_total_tiene_que_estar_entre_la_cama_sola_y_las_dos_piezas_sueltas(self):
        Cama = self.plantilla_cama.with_user(self.gerencia)
        with self.assertRaisesRegex(ValidationError, 'mayor que su precio de campaña'):
            Cama.dcasa_campana_combo_precio = CAMPANA_CAMA
        with self.assertRaisesRegex(ValidationError, 'no sale más barato'):
            Cama.dcasa_campana_combo_precio = CAMPANA_CAMA + 280.0

    def test_los_colchones_son_de_la_medida_de_la_cama(self):
        with self.assertRaisesRegex(ValidationError, 'no es un colchón King'):
            self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_colchon_ids = [
                Command.set(self.colchon_queen.ids)]

    def test_va_con_el_precio_de_campana_de_la_cama(self):
        with self.assertRaisesRegex(ValidationError, 'ponle primero el precio de campaña'):
            self.plantilla_cama.with_user(self.gerencia).dcasa_campana_precio = 0.0
        with self.assertRaisesRegex(ValidationError, 'al menos un colchón'):
            self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_colchon_ids = [Command.clear()]

    def test_empezar_de_cero_tambien_lo_borra(self):
        self.campana.with_user(self.gerencia).action_empezar_de_cero()
        self.assertFalse(self.plantilla_cama.dcasa_campana_combo_precio)
        self.assertFalse(self.plantilla_cama.dcasa_campana_combo_colchon_ids)
        self.assertFalse(self.plantilla_cama.dcasa_campana_precio)

    # --- La web y el panel --------------------------------------------------------------

    def test_la_web_muestra_el_combo_de_la_campana(self):
        self.plantilla_cama.dcasa_combo = 'Combo con colchón First Class $699.99'
        tarjeta = self.plantilla_cama._dcasa_combo_tarjeta()
        self.assertEqual(tarjeta['precio'], TOTAL)
        self.assertTrue(tarjeta['campana'])
        self.assertEqual(tarjeta['texto'], 'Combo con colchon de Prueba sin Precio King')
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=10), 'fecha_fin': hoy - timedelta(days=5)})
        tarjeta = self.plantilla_cama._dcasa_combo_tarjeta()
        self.assertEqual(tarjeta['precio'], 699.99, 'sin campaña, el texto del catálogo como siempre')
        self.assertFalse(tarjeta.get('campana'))

    def test_el_panel_muestra_primero_el_colchon_de_la_oferta(self):
        orden = self.orden(productos=[self.mesa])
        filas = orden.with_user(self.vendedora).dcasa_combo_colchones(self.cama_king.id)['colchones']
        self.assertEqual(filas[0]['id'], self.colchon_sin.id)
        self.assertEqual((filas[0]['precio_combo'], filas[0]['oferta']), (COLCHON_EN_OFERTA, True))
        otro = next(f for f in filas if f['id'] == self.colchon_king.id)
        self.assertEqual(otro['precio_combo'], COMBO_KING, 'los demás, con su precio en combo de siempre')

    # --- Cotizaciones con precios de antes de la oferta ---------------------------------

    def _cotizacion_de_antes(self, productos):
        """Una cotización con sus líneas fechadas antes de la campaña (como las de Juan del 8 de diciembre)."""
        orden = self.orden(productos=productos)
        hace = fields.Datetime.now() - timedelta(days=5)
        orden.order_line.sudo().write({'dcasa_fecha_precio': hace})
        orden.order_line._dcasa_reponer_precio()
        orden._dcasa_recalcular_combos()
        return orden

    def test_una_cotizacion_de_antes_avisa_y_baja_a_los_precios_de_hoy(self):
        orden = self._cotizacion_de_antes([self.cama_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: 400.0, self.colchon_sin: 280.0}, 'precios de antes')
        self.assertTrue(orden.dcasa_precios_de_antes)
        orden.with_user(self.vendedora).action_dcasa_precios_de_hoy()
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA})
        self.assertFalse(orden.dcasa_precios_de_antes)
        self.assertIn('Precios de hoy', orden.message_ids[:1].body)

    def test_un_combo_de_los_de_antes_tambien_pasa_a_la_oferta(self):
        """Cama + colchón con su precio en combo de siempre (400 + 260), cotizado antes. Hoy, con el colchón en la
        oferta de la cama, sale 385 + 215."""
        self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_colchon_ids = [
            Command.set((self.colchon_sin | self.colchon_king).ids)]
        orden = self._cotizacion_de_antes([self.cama_king, self.colchon_king])
        self.assertEqual(self.precios(orden), {self.cama_king: 400.0, self.colchon_king: COMBO_KING})
        self.assertTrue(orden.dcasa_precios_de_antes)
        orden.with_user(self.vendedora).action_dcasa_precios_de_hoy()
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_king: COLCHON_EN_OFERTA})

    def test_un_precio_a_mano_no_se_toca(self):
        orden = self._cotizacion_de_antes([self.cama_king, self.mesa])
        self.linea(orden, self.cama_king).with_user(self.vendedora).price_unit = 395.0
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertFalse(orden.dcasa_precios_de_antes, 'el precio negociado a mano no cuenta como «de antes»')

    def test_una_cotizacion_al_dia_no_avisa(self):
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertFalse(orden.dcasa_precios_de_antes)
        with self.assertRaisesRegex(Exception, 'ya tiene los precios de hoy'):
            orden.with_user(self.vendedora).action_dcasa_precios_de_hoy()

    def test_una_cotizacion_del_mismo_dia_antes_de_encender_la_campana_avisa(self):
        """Como las de Juan del 9/12 en la mañana: la campaña se encendió a las 2 p. m. «desde el 9/12», así que en la
        fecha de la línea la tarifa ya da la oferta, pero la línea conserva el precio que puso el sistema entonces."""
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy + timedelta(days=1), 'fecha_fin': hoy + timedelta(days=2)})
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: 400.0, self.colchon_sin: 280.0})
        self.campana.write({'fecha_inicio': hoy - timedelta(days=1)})
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertTrue(orden.dcasa_precios_de_antes)
        orden.with_user(self.vendedora).action_dcasa_precios_de_hoy()
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA})
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertFalse(orden.dcasa_precios_de_antes)

    def test_el_combo_que_gerencia_pone_despues_tambien_avisa(self):
        self.plantilla_cama.with_user(self.gerencia).write({
            'dcasa_campana_combo_precio': 0.0, 'dcasa_campana_combo_colchon_ids': [Command.clear()]})
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: 280.0})
        self.plantilla_cama.with_user(self.gerencia).write({
            'dcasa_campana_combo_precio': TOTAL,
            'dcasa_campana_combo_colchon_ids': [Command.set(self.colchon_sin.ids)]})
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertTrue(orden.dcasa_precios_de_antes)
        orden.with_user(self.vendedora).action_dcasa_precios_de_hoy()
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA})

    def test_dos_colchones_para_una_cama_no_avisan_para_siempre(self):
        orden = self.orden(productos=[self.cama_king])
        self.env['sale.order.line'].with_user(self.vendedora).create(
            {'order_id': orden.id, 'product_id': self.colchon_sin.id, 'product_uom_qty': 2})
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertFalse(orden.dcasa_precios_de_antes, 'hoy tampoco harían combo: no hay nada que bajar')

    def test_si_el_combo_de_siempre_sale_mas_barato_se_queda_ese(self):
        """Como la Queen con el Dulces Sueños: cama 385 + colchón en combo 260 = 645 (con «La campaña también rebaja
        los combos») es menos que un combo de la campaña de 660. El par no sube: se queda el combo de siempre."""
        self.campana.dcasa_rebaja_combos = True
        self.plantilla_cama.with_user(self.gerencia).write({
            'dcasa_campana_combo_precio': 660.0,
            'dcasa_campana_combo_colchon_ids': [Command.set((self.colchon_sin | self.colchon_king).ids)]})
        orden = self.orden(productos=[self.cama_king, self.colchon_king])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_king: COMBO_KING})
        self.assertFalse(self.linea(orden, self.colchon_king).dcasa_combo_precio_campana)
        # Con el colchón sin precio en combo, la oferta sí rige (660 − 385 = 275, menos que 280 suelto).
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: 275.0})

    # --- Revisión adversarial (2026-12-09) ----------------------------------------------

    def test_un_precio_del_sistema_que_no_sale_de_la_tarifa_no_avisa(self):
        """Como el envío que pone el sistema (15 con la tarifa en 0): «precios de hoy» lo dejaba en 0."""
        orden = self.orden(productos=[self.cama_king, self.mesa])
        mesa = self.linea(orden, self.mesa)
        mesa.with_context(sale_write_from_compute=True).sudo().write({'price_unit': 95.0, 'technical_price_unit': 95.0})
        self.assertFalse(mesa._dcasa_precio_a_mano())
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertFalse(orden.dcasa_precios_de_antes)
        if 'is_delivery' in mesa._fields:
            mesa.sudo().is_delivery = True
            self.assertFalse(mesa._dcasa_puede_ir_a_hoy())

    def test_el_orden_de_las_lineas_no_cambia_el_combo_de_la_campana(self):
        """Una cama, el colchón de la oferta y otro con su combo de siempre: la cama va con el de la oferta."""
        for productos in ([self.cama_king, self.colchon_king, self.colchon_sin],
                          [self.cama_king, self.colchon_sin, self.colchon_king]):
            orden = self.orden(productos=productos)
            self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA,
                                                   self.colchon_king: NORMAL_KING})

    def test_el_combo_de_la_campana_no_le_quita_la_cama_a_un_combo_de_siempre_que_sale_mas_barato(self):
        """N6: con un total de 660 el colchón de la oferta ahorra 5 (275 contra 280), y quitarle la cama al colchón king
        le cuesta 40 (300 contra 260) menos los 15 que la cama gana con su campaña. Se queda el combo de siempre:
        400 + 260 + 280 = 940, no 385 + 275 + 300 = 960. Con el total de 600 (ahorra 65) sí gana la oferta."""
        self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_precio = 660.0
        orden = self.orden(productos=[self.cama_king, self.colchon_king, self.colchon_sin])
        self.assertEqual(self.precios(orden), {self.cama_king: 400.0, self.colchon_king: COMBO_KING,
                                               self.colchon_sin: 280.0})
        self.assertEqual(orden.amount_untaxed, 940.0)
        self.plantilla_cama.with_user(self.gerencia).dcasa_campana_combo_precio = TOTAL
        orden = self.orden(productos=[self.cama_king, self.colchon_king, self.colchon_sin])
        self.assertEqual(orden.amount_untaxed, CAMPANA_CAMA + COLCHON_EN_OFERTA + NORMAL_KING)

    def test_un_combo_de_siempre_que_encarece_no_le_quita_la_oferta_al_otro_colchon(self):
        """Dos camas en una línea; el colchón king con un precio en combo que encarece el par (290: gana 10, la cama
        pierde 15). Se deshace ese combo y el colchón de la oferta conserva la suya."""
        self.colchon_king.dcasa_precio_combo = 290.0
        orden = self.orden(productos=[self.cama_king, self.colchon_king, self.colchon_sin])
        self.linea(orden, self.cama_king).with_user(self.vendedora).product_uom_qty = 2
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: COLCHON_EN_OFERTA,
                                               self.colchon_king: NORMAL_KING})
        self.assertEqual(orden.amount_untaxed, 2 * CAMPANA_CAMA + COLCHON_EN_OFERTA + NORMAL_KING)

    def test_el_colchon_que_estaba_con_otra_cama_se_va_con_la_de_la_oferta(self):
        orden = self.orden(productos=[self.cama_var_king, self.colchon_sin])
        self.env['sale.order.line'].with_user(self.vendedora).create(
            {'order_id': orden.id, 'product_id': self.cama_king.id, 'product_uom_qty': 1})
        self.assertEqual(self.linea(orden, self.colchon_sin).price_unit, COLCHON_EN_OFERTA)
        self.assertEqual(self.linea(orden, self.cama_king).price_unit, CAMPANA_CAMA)

    def test_un_colchon_agregado_despues_del_fin_no_toma_el_combo(self):
        """I-B: la cama se cotizó en la campaña y conserva su precio; el colchón que se agrega cuando ya terminó, no."""
        hoy = fields.Date.context_today(self.campana)
        self.campana.write({'fecha_inicio': hoy - timedelta(days=5), 'fecha_fin': hoy - timedelta(days=1)})
        orden = self.orden(productos=[self.cama_king])
        orden.order_line.sudo().write({'dcasa_fecha_precio': fields.Datetime.now() - timedelta(days=3)})
        orden.order_line._dcasa_reponer_precio()
        self.assertEqual(self.linea(orden, self.cama_king).price_unit, CAMPANA_CAMA)
        self.env['sale.order.line'].with_user(self.vendedora).create(
            {'order_id': orden.id, 'product_id': self.colchon_sin.id, 'product_uom_qty': 1})
        self.assertEqual(self.precios(orden), {self.cama_king: CAMPANA_CAMA, self.colchon_sin: 280.0})

    def test_si_gerencia_baja_la_cama_de_un_combo_de_la_campana_no_avisa(self):
        """El par ya suma el total: bajar la cama subiría el colchón. Antes el aviso quedaba pegado."""
        orden = self.orden(productos=[self.cama_king, self.colchon_sin])
        self.plantilla_cama.dcasa_campana_precio = 375.0
        self.assertEqual(self.tarifa._get_product_price(self.cama_king, 1.0), 375.0, 'la regla ya cambió')
        orden.invalidate_recordset(['dcasa_precios_de_antes'])
        self.assertFalse(orden.dcasa_precios_de_antes)
        self.assertEqual(orden.amount_untaxed, TOTAL)

    def test_normal_king_sigue_igual(self):
        self.assertEqual(self.colchon_king.lst_price, NORMAL_KING)
