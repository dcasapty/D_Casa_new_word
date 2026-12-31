"""«¿Cómo se entrega?» y la tarjeta de la ubicación en la Zona (aprobado por la dueña, 2026-12-22): las MISMAS reglas de
Conversaciones (``test_envio_conversaciones.py``) por la puerta de la Zona, con su rol, su caso, su turno y su libro."""
from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import SALUDO
from .test_envio_ubicacion import CERCA, EntregaCase

COMPARTIDA = '(el cliente compartió su ubicación de entrega)'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEntregaEnLaZona(EntregaCase):

    def preparar(self, nombre, celular):
        self.con_tarifa_aprobada()
        self.env['delivery.carrier']._dcasa_uno_express_crear()
        partner, _c, _l, caso = self.caso_de_persona(nombre, celular)
        self.za.za_enviar(caso.id, SALUDO)
        return partner, caso, self.sin_entrega(caso)

    def envio_de(self, orden):
        return orden.order_line.filtered('is_delivery')

    def tarjetas(self, caso):
        datos = self.za.za_mensajes(caso.id)
        return {m['id']: m['ubicacion'] for m in datos['qr']['mensajes'] + datos['oficial']['mensajes']
                if 'ubicacion' in m}

    def test_se_contesta_con_un_toque_y_queda_en_el_libro(self):
        _p, caso, orden = self.preparar('Nayeli Entrega', '61040001')
        datos = self.za.za_como_se_entrega(caso.id)
        self.assertTrue(datos['puede'] and datos['uno_express'])
        self.assertEqual((datos['ordenes'][0]['id'], datos['ordenes'][0]['opcion']), (orden.id, ''))
        r = self.za.za_poner_entrega(caso.id, orden.id, 'uno_express')
        self.assertEqual(r['orden']['precio_texto'], 'Tarifa por confirmar')
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'Uno Express' in (e.detalle or '')))
        with self.assertRaisesRegex(UserError, 'Uno Express'):
            self.za.za_enviar_pago(caso.id, orden.id, 'abono')
        self.assertEqual(self.Caso._za_entrega_como_dict(orden)['falta'], 'sin_tarifa', 'tampoco va a Caja sin precio')
        r = self.za.za_poner_entrega(caso.id, orden.id, 'retiro')
        self.assertEqual(self.Caso._za_entrega_como_dict(orden)['opcion'], 'retiro')

    def test_pedida_para_la_cotizacion_se_suma_sola(self):
        _p, caso, orden = self.preparar('Nayeli Sola', '61040002')
        r = self.za.za_pedir_ubicacion(caso.id, orden.id)
        tarjeta = self.env['dcasa.envio.tarjeta'].sudo().search([('orden_id', '=', orden.id)])
        self.assertEqual(self.tarjetas(caso)[r['mensaje']['id']]['estado'], 'esperando')
        tarjeta.enlace_id._confirmar(*CERCA, 'pin', referencia='Casa 12')
        self.assertTrue(self.envio_de(orden).dcasa_envio_lugar_id)
        self.assertTrue(self.tarjetas(caso)[r['mensaje']['id']]['sumada'])
        self.assertEqual(self.za.za_como_se_entrega(caso.id)['ordenes'][0]['falta'], '')

    def test_un_lugar_que_entra_en_a_donde_no_vamos_ya_no_se_paga_a_domicilio(self):
        """La lista puede cambiar con la cotización ya mandada (la persona dueña, 2026-12-30)."""
        _p, caso, orden = self.preparar('Nayeli Lejos', '61040007')
        self.za.za_pedir_ubicacion(caso.id, orden.id)
        self.env['dcasa.envio.tarjeta'].sudo().search([('orden_id', '=', orden.id)]).enlace_id._confirmar(
            *CERCA, 'pin', referencia='Casa 12')
        orden = orden.sudo()
        self.assertEqual(orden._dcasa_no_vamos(), '')
        orden._dcasa_flete_exigir()
        lugar = self.envio_de(orden).dcasa_envio_lugar_id
        regla = self.env['dcasa.envio.no.vamos'].sudo().create({'lugar_id': lugar.id})
        Enlace = self.env['dcasa.enlace.pago']
        self.assertTrue(orden._dcasa_no_vamos())
        self.assertFalse(orden._has_to_be_paid())
        with self.assertRaisesRegex(UserError, 'no llegamos hasta'):
            orden._dcasa_flete_exigir()
        with self.assertRaisesRegex(UserError, 'no vamos'):
            Enlace._url_de_pago(orden)
        self.assertNotIn('cotiza aparte', ' '.join(Enlace._avisos(orden)))
        como = self.env['dcasa.envio.reglas']._orden_como_dict(orden)
        self.assertEqual((como['no_vamos'], como['precio_texto']), (True, 'A esa zona no vamos'))
        # Con el retiro en la tienda se puede seguir; y al quitar el lugar de la lista, también.
        self.za.za_poner_entrega(caso.id, orden.id, 'retiro')
        self.assertEqual(orden._dcasa_no_vamos(), '')
        orden._dcasa_flete_exigir()
        self.za.za_poner_entrega(caso.id, orden.id, 'domicilio')
        self.assertTrue(orden._dcasa_no_vamos())
        regla.active = False
        self.assertEqual(orden._dcasa_no_vamos(), '')

    def test_la_mando_por_su_cuenta_solo_el_boton(self):
        partner, caso, orden = self.preparar('Nayeli Botón', '61040003')
        chat = caso.conversacion_id.sudo()
        Mensaje = self.env['dcasa.mensaje']
        mensaje, _creado = Mensaje._crear_si_no_existe({
            'conversacion_id': chat.id, 'id_mensaje': Mensaje._id_local(), 'direccion': 'entrante', 'autor': 'cliente',
            'texto': COMPARTIDA, 'ts': fields.Datetime.now(), 'origen': 'canal', 'estado_envio': 'recibido'})
        partner.sudo()._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
        chat._dcasa_ubic_avisar_al_equipo(partner.sudo())
        tarjeta = self.tarjetas(caso)[mensaje.id]
        self.assertTrue(tarjeta['con_precio'])
        self.assertFalse(self.envio_de(orden))
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_sumar_ubicacion(caso.id, tarjeta['id'], orden.id)
        self.assertTrue(self.za.za_sumar_ubicacion(caso.id, tarjeta['id'], orden.id)['envio']['agregado'])
        self.assertTrue(self.za.za_sumar_ubicacion(caso.id, tarjeta['id'], orden.id)['ya_estaba'])
        self.assertEqual(len(self.envio_de(orden)), 1)
        # De otro cliente, no.
        _p2, otro, _o2 = self.preparar('Otra Clienta', '61040004')
        with self.assertRaises(UserError):
            self.za.za_sumar_ubicacion(otro.id, tarjeta['id'], orden.id)

    def test_permisos_caso_ajeno_y_venta_confirmada(self):
        _p, caso, orden = self.preparar('Nayeli Permisos', '61040005')
        for llamada in (lambda Z: Z.za_como_se_entrega(caso.id),
                        lambda Z: Z.za_poner_entrega(caso.id, orden.id, 'retiro')):
            with self.assertRaises(AccessError):
                llamada(self.Caso.with_user(self.vendedora))
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.agente).za_poner_entrega(caso.id, orden.id, 'retiro')
        _p2, _otro, ajena = self.preparar('Otra Permisos', '61040006')
        with self.assertRaises(UserError):
            self.za.za_poner_entrega(caso.id, ajena.id, 'retiro')
        self.confirmada(orden)
        with self.assertRaisesRegex(UserError, 'confirmada'):
            self.za.za_poner_entrega(caso.id, orden.id, 'uno_express')

    def test_el_enlace_de_pago_avisa_la_zona_sin_tarifa(self):
        partner, caso, orden = self.preparar('Nayeli Sin Tarifa', '61040007')
        self.completar_datos(partner)
        lugar = self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar']
        self.env.cr.execute('UPDATE dcasa_envio_lugar SET revisado = FALSE WHERE id = %s', [lugar.id])
        lugar.invalidate_recordset()
        partner.sudo()._dcasa_poner_ubicacion(*CERCA, 'whatsapp', confirmada=True)
        self.za.za_poner_entrega(caso.id, orden.id, 'domicilio')
        antes = len(self.envios())
        self.assertIn('se cotiza aparte', self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)['confirmar'])
        self.assertIn('se cotiza aparte', self.za.za_enviar_pago(caso.id, orden.id, 'web')['confirmar'])
        self.assertEqual(len(self.envios()), antes, 'no salió nada')
        self.assertTrue(self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True, confirmado=True)['enviado'])
