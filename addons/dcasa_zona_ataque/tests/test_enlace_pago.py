"""El enlace de pago de la Zona (pedido del dueño, 2026-12-19): solo con los datos completos del cliente (nombre y
apellidos, cédula, correo, dirección exacta y celular), el cliente paga el TOTAL sin iniciar sesión ni firmar, y quien
no es de la Zona no lo saca.

2026-12-20 (el dueño: «creo que no funcionó lo de los links de pago. Tal vez porque no puse una ubicación, pero sí envió
un abono» y «no entiendo por qué el link de pago está relacionado con el envío»): el enlace ya no depende del envío
(solo pregunta si es envío o retiro), cobra siempre el total y nunca cae en un abono; si falta algo, lo dice y no sale
nada (``TestElEnlaceNoDependeDelEnvio`` y ``TestElEnlaceNuncaEsUnAbono``)."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from ..models.enlace_pago import cedula_valida
from .common import AHORA
from .test_cierre_comun import CierreCase
from .test_envio_ubicacion import EntregaCase
from .test_pantalla_funciones_navegador import FuncionesCase


@tagged('post_install', '-at_install')
class TestCedula(CierreCase):

    def test_cedulas_y_ruc_de_panama(self):
        for buena in ('8-123-456', '8 123 456', 'PE-12-345', 'E-8-123456', 'N-19-1234', '155779346-2-2026',
                      '155779346-2-2026 DV7', '1AV-12-345'):
            self.assertTrue(cedula_valida(buena), buena)
        for mala in ('', None, 'N/A', '0', '8123456', 'no tengo', '61234567', '8-123'):
            self.assertFalse(cedula_valida(mala), mala)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnlaceDePago(CierreCase):

    def preparar(self, completo=True, **cambios):
        partner, _conv, _lead, caso = self.caso_de_persona()
        if completo:
            self.completar_datos(partner, **cambios)
        orden = self.cotizada(caso)
        return partner, caso, orden

    def a_domicilio_sin_exigir_entrega(self, orden):
        """Solo los datos del cliente: a domicilio (sin el retiro que pone ``cotizada`` si hay Bodega) y sin el envío o
        retiro obligatorio (que se prueba en ``test_envio_ubicacion``)."""
        orden.sudo().carrier_id = False
        self.env['dcasa.za.ajustes'].obtener().envio_obligatorio_zona = False

    def enlace(self, caso, orden, usuario=None):
        Caso = self.Caso.with_user(usuario) if usuario else self.za
        return Caso.za_enlace_de_pago(caso.id, orden.id)

    def test_sin_cada_dato_dice_cual_falta_y_no_toca_la_venta(self):
        casos = [
            ({'name': 'Marta'}, 'Falta el nombre y apellidos del cliente'),
            ({'name': '🙂🙂'}, 'Falta el nombre y apellidos del cliente'),
            ({'name': 'Marta 6123'}, 'Falta el nombre y apellidos del cliente'),
            ({'vat': False}, 'Falta la cédula del cliente.'),
            ({'vat': 'N/A'}, 'La cédula del cliente está mal escrita'),
            ({'vat': '8123456'}, 'La cédula del cliente está mal escrita'),
            ({'email': False}, 'Falta el correo electrónico del cliente.'),
            ({'email': 'marta@gmial.com'}, '¿quisiste decir marta@gmail.com?'),
            ({'email': 'notiene@gmail.com'}, 'El correo del cliente no sirve'),
            ({'phone': False}, 'Falta el número de celular del cliente.'),
            ({'phone': '123'}, 'El celular del cliente no es válido'),
            ({'street': False}, 'Falta la dirección exacta: la calle o la barriada.'),
            ({'city': False}, 'Falta la ciudad o el distrito de la dirección.'),
            ({'street2': False}, 'Falta el número de casa o cómo llegar'),
        ]
        partner, caso, orden = self.preparar()
        self.a_domicilio_sin_exigir_entrega(orden)
        antes = (orden.require_payment, orden.require_signature, orden.prepayment_percent, orden.access_token)
        completos = {campo: partner[campo] for campo in ('name', 'vat', 'email', 'phone', 'street', 'city', 'street2')}
        for cambio, esperado in casos:
            with self.subTest(cambio=cambio):
                partner.sudo().write({**completos, **cambio})
                resultado = self.enlace(caso, orden)
                self.assertFalse(resultado['listo'])
                self.assertIsNone(resultado['enlace'])
                self.assertEqual(len(resultado['faltan']), 1, resultado['faltan'])
                self.assertIn(esperado, resultado['faltan'][0])
                orden.invalidate_recordset()
                self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent,
                                  orden.access_token), antes, 'con datos incompletos la venta no se toca')

    def test_sin_ningun_dato_los_dice_todos_en_palabras_sencillas(self):
        partner, caso, orden = self.preparar(completo=False)
        partner.sudo().write({'name': 'Marta', 'email': False, 'phone': False})
        self.a_domicilio_sin_exigir_entrega(orden)
        faltan = self.enlace(caso, orden)['faltan']
        self.assertEqual(len(faltan), 7, faltan)   # nombre, cédula, correo, celular y las tres partes de la dirección
        self.assertFalse(any('Traceback' in f or 'Error' in f for f in faltan))

    def test_con_todo_da_el_enlace_para_pagar_el_total_sin_firma_ni_sesion(self):
        _partner, caso, orden = self.preparar()
        resultado = self.enlace(caso, orden)
        self.assertTrue(resultado['listo'])
        self.assertEqual(resultado['faltan'], [])
        orden.invalidate_recordset()
        enlace = resultado['enlace']
        self.assertIn(f'/my/orders/{orden.id}?access_token={orden.access_token}', enlace)
        self.assertTrue(orden.access_token)
        self.assertIn('allow_payment=yes', enlace, 'abre directo la ventana de pago')
        self.assertTrue(enlace.startswith(orden.get_base_url()))
        self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent), (True, False, 1.0))
        self.assertTrue(orden._has_to_be_paid())
        self.assertFalse(orden._has_to_be_signed())
        self.assertEqual(orden._get_prepayment_required_amount(), orden.amount_total, 'paga el TOTAL')
        self.assertEqual(resultado['total'], round(orden.amount_total, 2))
        self.assertEqual(orden.dcasa_za_caso_id, caso, 'el pago queda como pago de la Zona')
        nota = self.eventos(caso, 'nota').filtered(lambda e: 'enlace de pago' in (e.detalle or ''))
        self.assertEqual(nota.datos, {'orden_id': orden.id})

    def test_si_retira_en_la_tienda_no_hace_falta_la_direccion(self):
        _partner, caso, orden = self.preparar(street=False, city=False, street2=False)
        self.a_domicilio_sin_exigir_entrega(orden)
        self.assertEqual(len(self.enlace(caso, orden)['faltan']), 3)
        with patch.object(type(self.Caso), '_za_es_retiro', return_value=True):
            resultado = self.enlace(caso, orden)
        self.assertTrue(resultado['listo'], resultado['faltan'])

    def test_la_direccion_es_la_de_la_entrega(self):
        partner, caso, orden = self.preparar(street=False, city=False, street2=False)
        entrega = self.env['res.partner'].create({
            'name': 'Casa de la mamá', 'type': 'delivery', 'parent_id': partner.id, 'street': 'Barriada Costa Verde',
            'city': 'La Chorrera', 'street2': 'Casa 40, frente al parque'})
        orden.sudo().partner_shipping_id = entrega
        self.assertTrue(self.enlace(caso, orden)['listo'])

    def test_una_venta_confirmada_sin_pago_cobra_su_total_con_el_enlace(self):
        _partner, caso, orden = self.preparar()
        self.confirmada(orden)
        enlace = self.enlace(caso, orden)['enlace']
        self.assertIn(f'payment_amount={orden.amount_total:.2f}', enlace)

    def test_pagada_cancelada_o_vencida_no_da_enlace(self):
        _partner, caso, orden = self.preparar()
        with patch.object(type(self.Caso), '_za_pago_confirmado', return_value=True):
            with self.assertRaisesRegex(UserError, 'ya'):
                self.enlace(caso, orden)
        orden.sudo().validity_date = fields.Date.today() - timedelta(days=1)
        with self.assertRaisesRegex(UserError, 'ya venció'):
            self.enlace(caso, orden)
        orden.sudo().validity_date = fields.Date.today() + timedelta(days=5)
        orden.sudo()._action_cancel()
        with self.assertRaises(UserError):
            self.enlace(caso, orden)

    def test_ya_pagada_por_caja_no_da_otro_enlace(self):
        _partner, caso, orden = self.preparar()
        self.confirmada(orden)
        factura = self.facturada(orden)
        self.cobra_caja_sin_que_la_zona_lo_vea(factura)
        # Con el pago de Caja la venta se cierra sola y el caso también: tampoco hay enlace.
        with self.assertRaisesRegex(UserError, 'pago registrado|cerrado'):
            self.enlace(caso, orden)

    def test_solo_la_zona_y_gerencia_lo_sacan(self):
        _partner, caso, orden = self.preparar()
        for usuario in (self.vendedora, self.caja, self.interno, self.portal):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.enlace(caso, orden, usuario)
        with self.assertRaisesRegex(AccessError, 'solo escribe en la Zona por el MCP'):
            self.enlace(caso, orden, self.agente)
        self.assertTrue(self.enlace(caso, orden, self.gerencia)['listo'])

    def test_el_sitio_y_la_tarjeta_mandan_el_mismo_enlace_validado(self):
        partner, caso, orden = self.preparar(completo=False)
        with self.assertRaisesRegex(UserError, 'Todavía no sale el enlace de pago'):
            self.za.za_enviar_pago(caso.id, orden.id, 'web')
        proveedor = self.env['payment.provider'].search([], limit=1)
        with patch.object(type(self.Caso), '_za_proveedor_en_linea', return_value=proveedor), \
                self.assertRaisesRegex(UserError, 'Falta la cédula del cliente'):
            self.za.za_enviar_pago(caso.id, orden.id, 'tarjeta')
        self.assertFalse(self.envios(), 'con datos incompletos no sale nada')
        self.completar_datos(partner)
        self.za.za_enviar_pago(caso.id, orden.id, 'web')
        texto = self.envios()[-1]['texto']
        self.assertIn('allow_payment=yes', texto)
        self.assertIn('sin crear cuenta', texto)
        orden.invalidate_recordset()
        self.assertTrue(orden._has_to_be_paid())


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEnlaceNoDependeDelEnvio(EntregaCase):
    """Con «Envío o retiro obligatorio» ENCENDIDO (de fábrica) y un método de retiro: el enlace solo pregunta si es
    envío o retiro. La zona, el precio del envío y el punto del mapa no lo frenan (el comprobante a Caja sí)."""

    def test_a_domicilio_con_direccion_y_sin_el_punto_sale_y_cobra_el_total(self):
        """El caso del dueño: «tal vez porque no puse una ubicación»."""
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Sin Punto', '61030071')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        self.assertEqual(self.Caso._za_entrega_como_dict(orden)['falta'], 'sin_punto')
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id)
        self.assertTrue(resultado['listo'], resultado['faltan'])
        self.assertEqual(resultado['faltan'], [])
        self.assertEqual((resultado['entrega'], resultado['retiro'], resultado['falta_entrega']),
                         ('domicilio', False, False))
        self.assertEqual(resultado['cobra'], 'total')
        orden.invalidate_recordset()
        self.assertEqual(resultado['total'], round(orden.amount_total, 2), 'el total CON el envío que ya tenía')
        self.assertEqual(orden._get_prepayment_required_amount(), orden.amount_total)
        self.assertIn('allow_payment=yes', resultado['enlace'])
        self.assertEqual(len(resultado['avisos']), 1, resultado['avisos'])
        self.assertIn('ubicación exacta', resultado['avisos'][0])
        # La otra puerta no cambió: a Caja no va sin el punto.
        self.assertTrue(self.Caso._za_falta_como_se_entrega(orden))

    def test_sin_decir_si_es_envio_o_retiro_lo_pregunta_y_se_contesta_con_un_toque(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Pregunta', '61030072')
        orden = self.sin_entrega(caso)
        self.completar_datos(partner)
        antes = (orden.require_payment, orden.require_signature, orden.prepayment_percent)
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id)
        self.assertFalse(resultado['listo'])
        self.assertIsNone(resultado['enlace'])
        self.assertTrue(resultado['falta_entrega'])
        self.assertEqual(resultado['entrega'], '')
        self.assertEqual(len(resultado['faltan']), 1, resultado['faltan'])
        self.assertIn('Falta decir si es envío o retiro', resultado['faltan'][0])
        self.assertIn('Retira en la tienda', resultado['faltan'][0], 'dice qué hacer')
        orden.invalidate_recordset()
        self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent), antes)
        # «Se le lleva a domicilio»: sale sin zona ni precio del envío, y avisa que el envío no va cobrado.
        total = orden.amount_total
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id, entrega='domicilio')
        self.assertTrue(resultado['listo'], resultado['faltan'])
        self.assertEqual((resultado['entrega'], resultado['falta_entrega']), ('domicilio', False))
        orden.invalidate_recordset()
        self.assertTrue(orden.dcasa_za_a_domicilio)
        self.assertFalse(orden.carrier_id, 'no hizo falta un método de entrega')
        self.assertFalse(orden.order_line.filtered(lambda linea: linea._dcasa_es_envio()), 'ni una línea de envío')
        self.assertEqual(resultado['total'], round(total, 2), 'cobra el total de la cotización tal como está')
        self.assertTrue(any('envío a domicilio NO va incluido' in aviso for aviso in resultado['avisos']),
                        resultado['avisos'])
        # Ya contestado, no lo vuelve a preguntar (p. ej. al mandarlo).
        self.assertTrue(self.za.za_enlace_de_pago(caso.id, orden.id)['listo'])
        self.assertTrue(self.Caso._za_falta_como_se_entrega(orden), 'a Caja sigue sin poder ir así')

    def test_retira_en_la_tienda_con_un_toque_y_sin_direccion(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Retira Enlace', '61030073')
        orden = self.sin_entrega(caso)
        self.completar_datos(partner, street=False, city=False, street2=False)
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id, entrega='retiro')
        self.assertTrue(resultado['listo'], resultado['faltan'])
        self.assertEqual((resultado['entrega'], resultado['retiro']), ('retiro', True))
        self.assertEqual(resultado['avisos'], [])
        orden.invalidate_recordset()
        self.assertEqual(orden.carrier_id, self.retiro)
        self.assertEqual(orden._get_prepayment_required_amount(), orden.amount_total)
        # Y si después dice que mejor se lo llevan: pide la dirección (no es un callejón sin salida).
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id, entrega='domicilio')
        self.assertFalse(resultado['listo'])
        self.assertEqual(len(resultado['faltan']), 3, resultado['faltan'])
        self.assertTrue(all('dirección' in falta or 'casa' in falta for falta in resultado['faltan']))

    def test_si_falta_todo_dice_cada_cosa(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli', '61030074')
        partner.sudo().write({'name': 'Nayeli', 'email': False, 'phone': False})
        orden = self.sin_entrega(caso)
        faltan = self.za.za_enlace_de_pago(caso.id, orden.id)['faltan']
        # nombre, cédula, correo, celular y «¿envío o retiro?» (la dirección solo se pide si es envío)
        self.assertEqual(len(faltan), 5, faltan)
        for trozo in ('nombre y apellidos', 'cédula', 'correo', 'celular', 'envío o retiro'):
            self.assertEqual(len([f for f in faltan if trozo in f]), 1, (trozo, faltan))
        faltan = self.za.za_enlace_de_pago(caso.id, orden.id, entrega='domicilio')['faltan']
        self.assertEqual(len(faltan), 7, faltan)   # ahora, las tres partes de la dirección en vez de la pregunta
        self.assertFalse(self.envios())

    def test_entrega_que_no_existe_se_rechaza(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Rara', '61030075')
        orden = self.sin_entrega(caso)
        for rara in ('ferguson', 'avion', 5):
            with self.assertRaisesRegex(UserError, '«retiro».*«domicilio»'):
                self.za.za_enlace_de_pago(caso.id, orden.id, entrega=rara)
        orden.invalidate_recordset()
        self.assertFalse(orden.dcasa_za_a_domicilio)

    def test_la_marca_de_a_domicilio_no_se_copia(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Copia', '61030076')
        orden = self.sin_entrega(caso)
        self.completar_datos(partner)
        self.za.za_enlace_de_pago(caso.id, orden.id, entrega='domicilio')
        self.assertFalse(orden.sudo().copy().dcasa_za_a_domicilio)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEnlaceNuncaEsUnAbono(EntregaCase):
    """Lo que vio el dueño («sí envió un abono»): el enlace estaba frenado por el envío y lo único que salía era el
    mensaje de «Abonos». Ahora el enlace cobra el total o no sale nada; el abono solo sale si se pide con «abono»."""

    def sin_abonos(self):
        textos = ' '.join((envio.get('texto') or '') for envio in self.envios())
        self.assertNotIn('abono', textos.lower())
        return textos

    def test_con_datos_incompletos_ninguna_forma_manda_nada_ni_cae_en_el_abono(self):
        _partner, _c, _l, caso = self.caso_de_persona('Nayeli Incompleta', '61030081')
        orden = self.con_envio_escrito(caso)
        antes = (orden.require_payment, orden.require_signature, orden.prepayment_percent)
        proveedor = self.env['payment.provider'].search([], limit=1)
        with patch.object(type(self.Caso), '_za_proveedor_en_linea', return_value=proveedor):
            for como in ('web', 'tarjeta', 'yappy'):
                with self.assertRaises(UserError, msg=como) as error:
                    self.za.za_enviar_pago(caso.id, orden.id, como)
                mensaje = str(error.exception)
                self.assertIn('Falta la cédula del cliente', mensaje, como)
                self.assertIn('Falta la dirección exacta', mensaje, como)
                self.assertIn('No se le mandó nada al cliente', mensaje, como)
                self.assertNotIn('abono', mensaje.lower(), como)
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)
        self.assertEqual((resultado['listo'], resultado['enviado'], resultado['enlace']), (False, False, None))
        self.assertFalse(self.envios(), 'no salió nada')
        orden.invalidate_recordset()
        self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent), antes)

    def test_una_forma_apagada_no_manda_a_los_abonos(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Apagada', '61030082')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        for como in ('tarjeta', 'yappy'):
            with self.assertRaises(UserError) as error:
                self.za.za_enviar_pago(caso.id, orden.id, como)
            self.assertIn('no está habilitado', str(error.exception))
            self.assertIn('«Enlace de pago»', str(error.exception))
            self.assertNotIn('abono', str(error.exception).lower())
        self.assertFalse(self.envios())

    def test_enviar_de_una_vez_manda_el_enlace_del_total(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Completa', '61030083')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        resultado = self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)
        self.assertTrue(resultado['listo'], resultado['faltan'])
        self.assertTrue(resultado['enviado'] or resultado['programado'], resultado)
        texto = self.sin_abonos()
        self.assertIn(resultado['enlace'], texto)
        self.assertIn(f'/my/orders/{orden.id}?access_token=', resultado['enlace'])
        orden.invalidate_recordset()
        self.assertEqual((orden.require_payment, orden.require_signature, orden.prepayment_percent), (True, False, 1.0))
        self.assertEqual(orden._get_prepayment_required_amount(), orden.amount_total, 'el TOTAL, con su envío')
        self.assertEqual(resultado['total'], round(orden.amount_total, 2))
        self.assertEqual(orden.dcasa_za_caso_id, caso)

    def test_za_enviar_pago_dice_que_fue_lo_que_salio(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Tipos', '61030084')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        web = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertEqual((web['tipo'], web['total']), ('enlace_total', round(orden.amount_total, 2)))
        self.assertIn('allow_payment=yes', web['enlace'])
        self.sin_abonos()
        # El abono existe, pero solo si se pide: y la respuesta dice que NO es un enlace.
        abono = self.za.za_enviar_pago(caso.id, orden.id, 'abono')
        self.assertEqual((abono['tipo'], abono['enlace']), ('abono', None))
        self.assertIn('abonos', self.envios()[-1]['texto'])
        self.assertNotIn('/my/orders/', self.envios()[-1]['texto'])

    def test_si_la_venta_no_queda_cobrando_el_total_no_sale_el_enlace(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Mitad', '61030085')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        mitad = orden.currency_id.round(orden.amount_total / 2)
        with patch.object(type(self.env['sale.order']), '_get_prepayment_required_amount', return_value=mitad):
            with self.assertRaisesRegex(UserError, 'lista para pagarse completa'):
                self.za.za_enlace_de_pago(caso.id, orden.id)
            with self.assertRaisesRegex(UserError, 'lista para pagarse completa'):
                self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertFalse(self.envios())

    def test_un_anticipo_de_la_empresa_o_de_la_cotizacion_no_se_hereda(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Anticipo', '61030086')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        orden.sudo().company_id.write({'portal_confirmation_pay': True, 'prepayment_percent': 0.5})
        orden.sudo().write({'require_payment': True, 'prepayment_percent': 0.5})
        self.assertLess(orden._get_prepayment_required_amount(), orden.amount_total)
        self.assertTrue(self.za.za_enlace_de_pago(caso.id, orden.id)['listo'])
        orden.invalidate_recordset()
        self.assertEqual(orden.prepayment_percent, 1.0)
        self.assertEqual(orden._get_prepayment_required_amount(), orden.amount_total)

    def test_pagada_cancelada_o_vencida_ni_enlace_ni_mensaje(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Cerrada', '61030087')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        with patch.object(type(self.Caso), '_za_pago_confirmado', return_value=True):
            with self.assertRaisesRegex(UserError, 'ya tiene un pago registrado|no es de la Zona|ya'):
                self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)
        orden.sudo().validity_date = fields.Date.today() - timedelta(days=1)
        for llamada in (lambda: self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True),
                        lambda: self.za.za_enviar_pago(caso.id, orden.id, 'web')):
            with self.assertRaisesRegex(UserError, 'ya venció'):
                llamada()
        orden.sudo().validity_date = fields.Date.today() + timedelta(days=5)
        orden.sudo()._action_cancel()
        with self.assertRaises(UserError):
            self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)
        self.assertFalse(self.envios())


@tagged('post_install', '-at_install')
class TestEnlaceSinSesion(HttpCase):
    """Un visitante SIN sesión abre el enlace y ve la ventana para pagar el total (no lo manda a iniciar sesión)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Rosa Enlace Prueba', 'vat': '8-765-4321', 'email': 'rosa.enlace@example.com',
            'phone': '+507 6555-0101', 'street': 'Calle 3, Barriada Guadalupe', 'street2': 'Casa 7, portón verde',
            'city': 'La Chorrera'})
        producto = cls.env['product.product'].create({
            'name': 'ZAPATERA ENLACE DE PRUEBA', 'type': 'consu', 'list_price': 120.0, 'sale_ok': True})
        cls.orden = cls.env['sale.order'].create({
            'partner_id': cls.cliente.id, 'require_payment': False, 'require_signature': True,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1})]})
        # Envío o retiro obligatorio (2026-12-19): sin decir cómo se entrega no sale el enlace; aquí retira.
        retiro = cls.env['dcasa.za.caso']._za_metodo_retiro()
        if retiro:
            cls.orden.carrier_id = retiro
        # Al menos una forma de pago en línea encendida y publicada (en producción: Tilopay y, si está, Yappy).
        cls.formas = cls.env['payment.provider'].sudo().search(
            [('state', 'in', ('enabled', 'test')), ('is_published', '=', True)])

    def test_el_enlace_abre_la_ventana_de_pago_sin_iniciar_sesion(self):
        Caso = self.env['dcasa.za.caso']
        self.assertEqual(Caso._za_datos_que_faltan(self.orden), [])
        enlace = Caso._za_url_de_pago(self.orden)
        ruta = enlace[len(self.orden.get_base_url()):]
        self.assertTrue(ruta.startswith(f'/my/orders/{self.orden.id}?access_token='))
        respuesta = self.url_open(ruta, allow_redirects=False)
        self.assertEqual(respuesta.status_code, 200, 'sin sesión no lo manda a /web/login')
        html = respuesta.text
        self.assertIn('o_sale_portal_paynow', html, 'el botón para pagar')
        self.assertIn('sale_order_modal_validate', html, 'la ventana de pago (no la de firma)')
        self.assertNotIn('Sign &amp; Pay', html)
        self.assertIn('Pagar tu pedido', html)
        if self.formas:
            self.assertIn('o_payment_radio', html, 'las formas de pago que se ofrecen al público')

    def test_la_pagina_cobra_el_total_y_no_ofrece_un_anticipo(self):
        """Aunque la cotización viniera con un anticipo del 50 %, la página del enlace no ofrece pagar una parte."""
        self.orden.write({'require_payment': True, 'prepayment_percent': 0.5})
        ruta = f'{self.orden.get_portal_url()}&allow_payment=yes'
        self.assertIn('(50.0%)', self.url_open(ruta).text, 'así se ve una cotización que pide un anticipo')
        enlace = self.env['dcasa.za.caso']._za_url_de_pago(self.orden)
        html = self.url_open(enlace[len(self.orden.get_base_url()):]).text
        self.assertNotIn('(50.0%)', html)
        self.assertIn('Total a pagar', html)
        self.assertNotIn('o_sale_portal_use_amount_prepayment', html)
        self.assertNotIn('o_sale_portal_amount_prepayment_button', html)
        self.assertNotIn('amount_selection=down_payment', html)

    def test_sin_el_token_no_entra(self):
        self.env['dcasa.za.caso']._za_url_de_pago(self.orden)
        respuesta = self.url_open(f'/my/orders/{self.orden.id}', allow_redirects=False)
        self.assertIn(respuesta.status_code, (302, 303))
        self.assertNotIn(self.cliente.name, respuesta.text)


@tagged('post_install', '-at_install')
class TestEnlaceEnElNavegador(FuncionesCase):
    """El botón «Enlace de pago» de «Cerrar venta»: dice qué falta o da el enlace para copiar o mandar."""

    def test_sin_datos_completos_dice_que_falta(self):
        caso = self.caso_con_chat('Rosa Enlace')
        # A domicilio (dicho): también pide la dirección.
        self.cotizada(caso).sudo().write({'carrier_id': False, 'dcasa_za_a_domicilio': True})
        self.js("""
            await abrirCierre('Rosa Enlace');
            await clic('.o_za_cv_enlace_boton');
            const faltan = await esperar(() => document.querySelector('.o_za_cv_enlace_faltan'), 'lo que falta');
            for (const frase of ['Falta la cédula del cliente', 'Falta la dirección exacta']) {
                if (!texto(faltan).includes(frase)) {
                    throw new Error('Falta decir: ' + frase + ' · ' + texto(faltan));
                }
            }
            if (!faltan.querySelector('.o_za_cv_enlace_completar')) { throw new Error('Falta «Completar los datos»'); }
            if (document.querySelector('.o_za_cv_enlace_url')) { throw new Error('Sin datos no hay enlace'); }
            sinErrores();
        """)

    def test_con_datos_completos_da_el_enlace_y_lo_manda(self):
        caso = self.caso_con_chat('Rosa Completa')
        caso.partner_id.sudo().write({'vat': '8-321-654', 'street': 'Calle 3, Barriada Guadalupe',
                                      'street2': 'Casa 7, portón verde', 'city': 'La Chorrera'})
        orden = self.cotizada(caso)
        retiro = self.Caso._za_metodo_retiro()   # envío o retiro obligatorio (2026-12-19)
        if retiro:
            orden.sudo().carrier_id = retiro
        self.js("""
            await abrirCierre('Rosa Completa');
            await clic('.o_za_cv_enlace_boton');
            const url = await esperar(() => document.querySelector('.o_za_cv_enlace_url'), 'el enlace');
            if (!url.value.includes('access_token=') || !url.value.includes('allow_payment=yes')) {
                throw new Error('Enlace: ' + url.value);
            }
            if (!texto(document.querySelector('.o_za_cv_enlace_listo')).includes('sin iniciar sesión')) {
                throw new Error('Falta decir que paga sin iniciar sesión');
            }
            await clic('.o_za_cv_enlace_enviar');
            await esperar(() => texto(document.querySelector('.o_za_cv')).includes('Enlace de pago mandado al cliente'),
                'el aviso de enviado');
            sinErrores();
        """)
        orden.invalidate_recordset()
        self.assertTrue(orden._has_to_be_paid())
        self.assertTrue(any('allow_payment=yes' in (envio or {}).get('texto', '') for envio in self.envios_al_worker()))

