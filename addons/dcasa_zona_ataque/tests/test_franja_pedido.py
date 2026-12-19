"""La franja del pedido (Pago → Bodega → Chofer), el aviso a Bodega y lo que la cola nueva le pide al servidor
(rediseño de Hillary, aprobado por el dueño el 2026-12-19). La Zona nunca valida pagos: lo dice Caja o la pasarela."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre import CierreDeVentaCase
from .test_comprobante import ComprobanteCase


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
        self.assertIn(franja['pago']['detalle'], ('Caja', 'en línea'))
        self.assertTrue(franja['pago']['cuando'], 'la hora del pago (se muestra como hora, «9:05 a. m.»)')
        # Los 3 pasos siempre: el chofer también, ya sin «espera el pago».
        self.assertNotEqual(franja['chofer']['estado'], 'espera')
        self.assertEqual(franja['siguiente'], '')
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
class TestFranjaConComprobante(ComprobanteCase):
    """Los estados 2 y 3b del boceto: el comprobante en Caja y el rechazado. Los 3 pasos siempre se ven."""

    def rechaza(self, comprobante, motivo):
        accion = comprobante.with_user(self.caja).action_rechazar()
        self.env['dcasa.za.comprobante.rechazar'].with_user(self.caja).with_context(
            **accion['context']).create({'motivo': motivo}).action_confirmar()

    def test_por_validar_los_tres_pasos_y_bodega_y_chofer_esperan_el_pago(self):
        caso, orden, _factura, mensaje = self.preparar()
        self.a_caja(caso, mensaje, orden)
        franja = self.za.za_franja_pedido(caso.id)
        self.assertEqual(franja['orden']['numero'], orden.name)
        self.assertEqual((franja['pago']['estado'], franja['pago']['detalle']), ('por_validar', 'en Caja'))
        self.assertEqual((franja['bodega']['estado'], franja['bodega']['detalle'], franja['bodega']['puede_avisar']),
                         ('espera', 'espera el pago', False))
        self.assertEqual((franja['chofer']['estado'], franja['chofer']['detalle'], franja['chofer']['acciones']),
                         ('espera', 'espera el pago', []), 'el paso del chofer se ve siempre, gris, sin «Mandar»')

    def test_rechazado_dice_el_motivo_y_que_hacer(self):
        caso, orden, _factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden)
        self.rechaza(comprobante, 'El monto no cuadra')
        franja = self.za.za_franja_pedido(caso.id)
        self.assertEqual((franja['pago']['estado'], franja['pago']['detalle']), ('rechazado', 'El monto no cuadra'))
        self.assertEqual(franja['chofer']['estado'], 'espera')
        self.assertIn('otro comprobante', franja['siguiente'])

    def test_los_comprobantes_se_piden_por_caso_no_los_ultimos_del_sistema(self):
        caso, orden, _factura, mensaje = self.preparar()
        mio = self.a_caja(caso, mensaje, orden)
        otro, orden2, _f2, mensaje2 = self.preparar(nombre='Otra Clienta', celular='61010777')
        ajeno = self.a_caja(otro, mensaje2, orden2)
        # Con el tope en 1, la lista general ya no trae el del primer caso (el bug E6); por caso, siempre.
        general = self.za.za_comprobantes('todos', 1)['comprobantes']
        self.assertEqual([c['id'] for c in general], [ajeno.id])
        del_caso = self.za.za_comprobantes('todos', 1, caso.id)['comprobantes']
        self.assertEqual([c['id'] for c in del_caso], [mio.id])
        self.assertEqual([c['id'] for c in self.za.za_comprobantes('todos', 100, caso_id=otro.id)['comprobantes']],
                         [ajeno.id])
        for malo in (True, '5', 0, -1):
            with self.subTest(caso_id=malo), self.assertRaises(UserError):
                self.za.za_comprobantes('todos', 10, malo)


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
