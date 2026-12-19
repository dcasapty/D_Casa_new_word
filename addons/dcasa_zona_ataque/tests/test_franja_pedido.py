"""La franja del pedido (Pago → Bodega → Chofer), el aviso a Bodega y lo que la cola nueva le pide al servidor
(rediseño de Hillary, aprobado por el dueño el 2026-12-19). La Zona nunca valida pagos: lo dice Caja o la pasarela."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre import CierreDeVentaCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFranjaDelPedido(CierreDeVentaCase):

    def notas_de_bodega(self, orden):
        salidas = orden.sudo().picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        return salidas.message_ids.filtered(lambda m: 'a alistar' in (m.body or ''))

    def test_sin_comprobante_ni_pago_no_hay_franja_ni_se_avisa_a_bodega(self):
        caso, orden, _factura = self.venta_pagada_por_caja(pagar=False)
        self.assertIsNone(self.za.za_franja_pedido(caso.id))
        with self.assertRaises(UserError):
            self.za.za_avisar_a_bodega(caso.id, orden.id)
        self.assertFalse(self.notas_de_bodega(orden))

    def test_al_pagar_se_ve_pagado_y_bodega_se_avisa_sola_una_vez(self):
        caso, orden, _factura = self.venta_pagada_por_caja()
        franja = self.za.za_franja_pedido(caso.id)
        self.assertEqual(franja['orden']['numero'], orden.name)
        self.assertEqual(franja['pago']['estado'], 'pagado')
        self.assertIn(franja['pago']['detalle'], ('por Caja', 'confirmado'))
        self.assertEqual(franja['bodega']['estado'], 'avisada')
        self.assertEqual(franja['bodega']['detalle'], 'automático')
        self.assertEqual(len(self.notas_de_bodega(orden)), 1)
        self.assertIn(self.cama.display_name, self.notas_de_bodega(orden).body)

    def test_avisar_otra_vez_deja_otra_nota_y_su_asiento(self):
        caso, orden, _factura = self.venta_pagada_por_caja()
        franja = self.za.za_avisar_a_bodega(caso.id, orden.id)
        self.assertEqual(franja['bodega']['estado'], 'avisada')
        self.assertEqual(len(self.notas_de_bodega(orden)), 2)
        avisos = self.eventos(caso, 'nota').filtered(
            lambda e: isinstance(e.datos, dict) and e.datos.get('bodega_avisada'))
        self.assertEqual(len(avisos), 2)
        self.assertEqual(set(avisos.mapped('canal')), {'sistema', 'pantalla'})

    def test_un_agente_no_avisa_a_bodega(self):
        caso, orden, _factura = self.venta_pagada_por_caja()
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.agente).za_avisar_a_bodega(caso.id, orden.id)

    def test_una_venta_de_otro_cliente_no_se_avisa(self):
        caso, _orden, _factura = self.venta_pagada_por_caja()
        _c2, otra, _f2 = self.venta_pagada_por_caja('Otro Cliente', '61010999')
        with self.assertRaises(UserError):
            self.za.za_avisar_a_bodega(caso.id, otra.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaColaNueva(CierreDeVentaCase):

    def test_la_fila_trae_lo_ultimo_que_dijo_el_cliente_y_el_encabezado_sus_cifras(self):
        _partner, conv, _lead, caso = self.caso_de_persona()
        self.del_cliente(conv, '¿Me lo pueden enviar a Chiriquí? ' + 'x' * 120)
        cola = self.za.za_cola('todos')
        fila = next(f for f in cola['casos'] if f['id'] == caso.id)
        self.assertTrue(fila['ultimo_del_cliente'].startswith('¿Me lo pueden enviar a Chiriquí?'))
        self.assertLessEqual(len(fila['ultimo_del_cliente']), 80)
        self.assertEqual(set(cola['encabezado']), {'esperan', 'cierran_hoy', 'cotizado_hoy'})

    def test_lo_cotizado_hoy_suma_las_cotizaciones_de_la_zona_sin_itbms(self):
        _partner, _conv, _lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.assertEqual(self.za.za_cola('todos')['encabezado']['cotizado_hoy'], round(orden.amount_untaxed, 2))
