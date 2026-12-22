"""El cliente completa lo que falta y paga con un solo enlace (aprobado por el dueño, 2026-12-22): quién puede cambiar
qué, los peores casos y que apagado todo queda como antes."""
import itertools
import json
import os
import re
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.addons.dcasa_envios.controllers.choferes import reiniciar_limite
from odoo.addons.dcasa_ubicacion.models.zona import UbicacionInvalida
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from ..models.compra_cliente import correo_tapado, nombre_tapado, telefono_tapado
from .common import AHORA
from .test_comprobante import SALUDO
from .test_envio_conversaciones import CERCA, EnvioChatCase
from .test_envio_ubicacion import EntregaCase

SALUDOS = re.compile(r'\b(hola|buen[oa]s|saludos|qu[eé] tal|soy|somos|te saluda)\b', re.I)


class CompraCase(EnvioChatCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agente = new_test_user(cls.env, login='cc_agente', name='Agente Compra',
                                   groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        cls.retiro = cls.env['dcasa.za.caso']._za_metodo_retiro()
        if not cls.retiro:
            producto = cls.env['product.product'].create({'name': 'Retiro de prueba', 'type': 'service',
                                                          'list_price': 0, 'sale_ok': False})
            cls.retiro = cls.env['delivery.carrier'].create({
                'name': 'Retiro en tienda (prueba)', 'delivery_type': 'fixed', 'fixed_price': 0,
                'product_id': producto.id})

    def setUp(self):
        super().setUp()
        parche = patch.object(type(self.env['dcasa.za.caso']), '_za_metodo_retiro', return_value=self.retiro)
        parche.start()
        self.addCleanup(parche.stop)
        self.za_ajustes.sudo().write({'enlace_pago_vendedoras': True, 'cliente_completa_datos': True})
        # Cada envío con su propio id: con el mismo, el Worker falso fusiona los mensajes en uno.
        ids = itertools.count(1)
        self.configurar_worker().side_effect = lambda *a, **k: respuesta_http({'ok': True,
            'id_mensaje': f'wamid.cc.{next(ids)}'})

    def vaciar(self, **extra):
        self.cliente.sudo().write({'name': 'Rosa', 'vat': False, 'email': False, 'street': False, 'street2': False,
                                   'city': False, **extra})

    def sacar(self, **kw):
        return self.panel().enlace_de_pago(self.conv.id, self.orden.id, **kw)

    def compra(self):
        """El enlace, como lo usa un visitante sin sesión."""
        r = self.sacar()
        self.assertTrue(r.get('completa_cliente'), r)
        registro = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)], limit=1)
        return registro.with_user(self.env.ref('base.public_user')).sudo()

    def escribe(self, compra, **cuerpo):
        return compra._guardar_datos({'version': compra.version, **cuerpo})

    def completa(self, compra):
        r = self.escribe(compra, nombre='Rosa María Prueba', cedula='8 765 1234', correo='Rosa.Prueba@Gmail.com')
        self.assertTrue(r['ok'], r['errores'])
        r = compra._poner_entrega({'version': compra.version, 'opcion': 'retiro'})
        self.assertTrue(r['ok'], r)
        return compra._como_lo_ve()

    def compra_lista(self):
        self.vaciar()
        compra = self.compra()
        self.completa(compra)
        return compra

    def marcar(self, compra, punto=CERCA, referencia='Casa 24, portón negro'):
        r = compra._poner_entrega({'version': compra.version, 'opcion': 'mapa'})
        self.assertTrue(r['ok'], r)
        mapa = self.env['dcasa.ubicacion.enlace']._del_secreto(r['ir'].rsplit('/', 1)[1])
        mapa.with_env(compra.env)._confirmar(*punto, 'pin', referencia=referencia)
        self.env.invalidate_all()
        return mapa

    def tareas(self):
        return self.env['mail.activity'].sudo().search([('res_model', '=', 'sale.order'),
                                                        ('res_id', '=', self.orden.id)])

    def ultimo_enviado(self):
        return self.Mensaje.search([('conversacion_id', '=', self.conv.id), ('direccion', '=', 'saliente')],
                                   order='id desc', limit=1).texto

    def poner(self, opcion, **extra):
        return self.panel().envio_poner_entrega(self.conv.id, self.orden.id, opcion, **extra)


@tagged('post_install', '-at_install')
class TestCompraDelCliente(CompraCase):

    # --- El interruptor ----------------------------------------------------------------------------------------------

    def test_apagado_de_fabrica_y_todo_como_antes(self):
        self.assertFalse(self.env['dcasa.za.ajustes'].default_get(['cliente_completa_datos'])[
            'cliente_completa_datos'])
        self.vaciar()
        compra = self.compra()
        self.za_ajustes.sudo().cliente_completa_datos = False
        r = self.sacar(enviar=True)
        self.assertEqual((r['listo'], r['enlace'], r['enviado'], r.get('completa_cliente')), (False, None, False, None))
        self.assertEqual(compra._situacion(), 'no_sirve', 'los que ya se mandaron dejan de abrir')
        for quien in (self.vendedora, self.persona_za):
            with self.assertRaises(AccessError):
                self.za_ajustes.with_user(quien).write({'cliente_completa_datos': True})

    def test_con_todo_completo_sale_el_de_siempre(self):
        r = self.sacar(entrega='retiro')
        self.assertTrue(r['listo'], r['faltan'])
        self.assertIn('allow_payment=yes', r['enlace'])
        self.assertFalse(self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)]))

    def test_sin_el_interruptor_de_las_vendedoras_no_hay_nada(self):
        self.vaciar()
        self.za_ajustes.sudo().enlace_pago_vendedoras = False
        with self.assertRaises(AccessError):
            self.sacar()
        with self.assertRaises(AccessError):
            self.panel().datos_para_confirmar(self.conv.id)

    def test_lo_que_no_puede_poner_el_cliente_lo_pide_al_equipo(self):
        self.vaciar(phone='123')
        r = self.sacar()
        self.assertIsNone(r['enlace'])
        self.assertFalse(r.get('completa_cliente'))
        self.assertTrue(any('celular' in f for f in r['faltan']))

    def test_un_agente_de_ia_no_saca_este_enlace(self):
        """Con él podría escribir la cédula del cliente."""
        self.vaciar()
        faltan = self.env['dcasa.enlace.pago']._faltantes(self.orden)
        Compra = self.env['dcasa.compra.enlace']
        self.assertTrue(Compra._sirve_para(self.orden, self.vendedora, faltan))
        self.assertTrue(self.agente._brian_es_agente())
        self.assertFalse(Compra._sirve_para(self.orden, self.agente, faltan))

    # --- El camino feliz ---------------------------------------------------------------------------------------------

    def test_completa_todo_y_paga_el_total(self):
        self.vaciar()
        r = self.sacar(enviar=True)
        self.assertTrue(r['enviado'], r)
        self.assertIn('/mi-compra/', r['enlace'])
        self.assertTrue(self.sacar(enviar=True)['ya_estaba'], 'el mismo enlace no sale dos veces')
        compra = self.compra()
        self.assertEqual(compra._url(), r['enlace'], 'copiarlo y mandarlo dan la misma dirección')
        self.assertFalse(self.orden.require_payment, 'todavía no se puede pagar')
        estado = compra._como_lo_ve()
        self.assertEqual(set(estado['faltan']), {'nombre', 'cedula', 'correo', 'entrega'})
        self.assertFalse(estado['puede_pagar'] or estado['directo'])
        self.assertFalse(compra._pagar({'huella': estado['huella']})['ok'])
        estado = self.completa(compra)
        self.assertTrue(estado['puede_pagar'], estado['faltan'])
        self.assertFalse(estado['directo'], 'acaba de completar: primero revisa')
        self.assertEqual((self.cliente.name, self.cliente.vat, self.cliente.email, self.cliente.dcasa_tipo_id),
                         ('Rosa María Prueba', '8-765-1234', 'rosa.prueba@gmail.com', 'cedula'))
        pago = compra._pagar({'huella': estado['huella']})
        self.assertTrue(pago['ok'], pago)
        self.assertTrue(pago['ir'].startswith(f'/my/orders/{self.orden.id}?access_token='))
        self.assertEqual(self.orden._get_prepayment_required_amount(), self.orden.amount_total)
        self.assertIn('pasó a pagar', compra._avance()['texto'])

    def test_vence_a_las_horas_de_ajustes_y_pagar_no_le_da_mas_tiempo(self):
        """El dueño: «8 horas máximo, y que esto sea ajustable»."""
        self.vaciar()
        compra, inicio = self.compra(), fields.Datetime.now()
        self.assertEqual(compra.vence, inicio + timedelta(hours=8))
        self.completa(compra)
        with freeze_time(inicio + timedelta(hours=7)):
            estado = compra._como_lo_ve()
            self.assertIn(' a las ', estado['vence'])
            self.assertTrue(compra._pagar({'huella': estado['huella']})['ok'])
            self.assertEqual(self.orden.dcasa_enlace_vence, compra.vence, 'tocar «Pagar» no arranca otro reloj')
        with freeze_time(inicio + timedelta(hours=8, minutes=1)):
            self.assertEqual(compra._situacion(), 'no_sirve')
            self.assertTrue(self.orden._dcasa_enlace_vencido(), 'la página de pago tampoco lo deja')

    def test_sacarlo_otra_vez_le_da_las_horas_completas(self):
        self.vaciar()
        self.za_ajustes.sudo().enlace_pago_horas = 3
        compra, inicio = self.compra(), fields.Datetime.now()
        self.assertEqual(compra.vence, inicio + timedelta(hours=3))
        with freeze_time(inicio + timedelta(hours=2)):
            otra = self.compra()
            self.assertEqual((otra, otra.vence), (compra, inicio + timedelta(hours=5)), 'la misma dirección')
        with freeze_time(inicio + timedelta(hours=9)):
            self.assertNotEqual(self.compra(), compra, 'vencido: uno nuevo')

    def test_lo_que_se_agoto_no_pasa_a_pagar_y_avisa_una_vez(self):
        self.vaciar()
        compra = self.compra()
        estado = self.completa(compra)
        producto = self.orden.order_line.filtered(lambda ln: not ln._dcasa_es_envio()).product_id
        actividades = self.orden.activity_ids
        with patch.object(type(self.orden), '_dcasa_enlace_agotados', return_value=[(producto, 1.0, 0.0)]):
            for _vez in range(2):
                r = compra._pagar({'huella': estado['huella']})
                self.assertFalse(r['ok'])
                self.assertIn('se agotó', r['aviso'])
            self.assertEqual(len(self.orden.activity_ids - actividades), 1, 'un aviso, no uno por clic')
            self.assertFalse(self.orden.require_payment)
            self.za_ajustes.sudo().enlace_pago_frenar_agotados = False
            self.assertTrue(compra._pagar({'huella': estado['huella']})['ok'], 'se puede apagar en Ajustes')

    def test_si_el_equipo_lo_completo_mientras_tanto_va_directo_a_pagar(self):
        self.vaciar()
        compra = self.compra()
        self.cliente.sudo().write({'name': 'Rosa María Enlace', 'vat': '8-765-1', 'email': 'rosa.e@gmail.com'})
        self.poner('retiro')
        estado = compra._como_lo_ve()
        self.assertTrue(estado['directo'])
        self.assertTrue(compra._pagar({'huella': estado['huella']})['ok'])

    def test_se_va_a_la_mitad_y_queda_guardado(self):
        self.vaciar()
        compra = self.compra()
        r = self.escribe(compra, nombre='Rosa María Prueba', cedula='8123456', correo='')
        self.assertFalse(r['ok'])
        self.assertIn('guiones', r['errores']['cedula']['mensaje'])
        self.assertIn('correo', r['errores'])
        self.assertEqual(self.cliente.name, 'Rosa María Prueba', 'lo que estaba bien ya quedó')
        visto = self.sacar()
        self.assertFalse(any('nombre y apellidos' in f for f in visto['faltan']))
        self.assertTrue(any('cédula' in f for f in visto['faltan']))
        self.assertIn('empezó', visto['avance']['texto'])

    # --- Quién cambia qué --------------------------------------------------------------------------------------------

    def test_nombre_y_cedula_guardados_no_se_cambian_y_se_ven_tapados(self):
        self.cliente.sudo().email = False
        compra = self.compra()
        estado = compra._como_lo_ve()
        self.assertEqual(estado['datos']['cedula']['valor'], '8-•••-456')
        self.assertFalse(estado['datos']['cedula']['edita'] or estado['datos']['nombre']['edita'])
        self.escribe(compra, nombre='Otra Persona Mala', cedula='8-999-999', correo='rosa@gmail.com',
                   celular='6000-0000', phone='6000-0000')
        self.assertEqual((self.cliente.name, self.cliente.vat), ('Rosa María Enlace', '8-123-456'))
        self.assertNotIn('6000', self.cliente.phone)
        crudo = json.dumps(compra._como_lo_ve(), ensure_ascii=False)
        for privado in ('8-123-456', 'María', 'Enlace', 'rosa@gmail', '6123', 'El Prado', 'portón', 'Casa 12'):
            self.assertNotIn(privado, crudo)

    def test_esto_esta_mal_avisa_una_sola_vez(self):
        self.cliente.sudo().email = False
        compra = self.compra()
        self.assertTrue(compra._esta_mal({'dato': 'cedula'})['ok'])
        self.assertTrue(compra._esta_mal({'dato': 'cedula'})['ok'])
        self.assertFalse(compra._esta_mal({'dato': 'vat'})['ok'])
        self.assertEqual(len(self.tareas()), 1)
        self.assertEqual(self.tareas().user_id, self.vendedora)
        avisos = self.Mensaje.search([('conversacion_id', '=', self.conv.id), ('tipo', '=', 'aviso')])
        self.assertEqual(len(avisos.filtered(lambda m: 'está mal' in m.texto)), 1)
        self.assertEqual(self.cliente.vat, '8-123-456')

    def test_corrige_solo_lo_que_el_mismo_puso(self):
        self.vaciar()
        compra = self.compra()
        self.escribe(compra, nombre='Rosa Marja Prueba', cedula='8-765-4321', correo='rosa.p@gmail.com')
        self.escribe(compra, nombre='Rosa María Prueba', cedula='8-765-4322')
        self.assertEqual((self.cliente.name, self.cliente.vat), ('Rosa María Prueba', '8-765-4322'))
        self.cliente.sudo().vat = '8-765-9999'   # la vendedora la corrigió
        self.escribe(compra, cedula='8-765-4321')
        self.assertEqual(self.cliente.vat, '8-765-9999', 'lo que puso el equipo manda')

    def test_otro_correo_es_solo_para_este_pedido(self):
        self.cliente.sudo().vat = False
        compra = self.compra()
        r = self.escribe(compra, cedula='8-765-4321', correo='contador@mi-empresa.com.pa')
        self.assertTrue(r['ok'], r)
        self.assertEqual(self.cliente.email, 'rosa.enlace@gmail.com')
        contacto = self.orden.partner_invoice_id
        self.assertEqual((contacto.parent_id, contacto.email), (self.cliente, 'contador@mi-empresa.com.pa'))
        self.assertEqual(contacto.complete_name, self.cliente.name, 'la factura dice el nombre del cliente')
        self.assertEqual(contacto.commercial_partner_id.vat, '8-765-4321')
        self.assertEqual(self.cotizacion().partner_invoice_id, self.cliente, 'la próxima venta usa el de siempre')
        self.assertTrue(r['estado']['datos']['correo']['solo_este_pedido'])
        self.escribe(compra, correo='otro@mi-empresa.com.pa')
        self.assertEqual((self.orden.partner_invoice_id, contacto.email), (contacto, 'otro@mi-empresa.com.pa'))
        self.escribe(compra, correo='rosa.enlace@gmail.com')
        self.assertEqual(self.orden.partner_invoice_id, self.cliente, 'vuelve al de su ficha')

    def test_el_correo_con_un_error_de_dedo_se_sugiere_y_uno_raro_pasa(self):
        self.vaciar()
        compra = self.compra()
        error = self.escribe(compra, correo='rosa@gmial.com')['errores']['correo']
        self.assertEqual((error['sugerencia'], error['seguro']), ('rosa@gmail.com', True))
        self.assertFalse(self.cliente.email)
        r = self.escribe(compra, correo='rosa@livr.com', correo_seguro='rosa@livr.com')
        self.assertNotIn('correo', r['errores'])
        self.assertEqual(self.cliente.email, 'rosa@livr.com')
        self.assertFalse(self.cliente._dcasa_faltantes(self.cliente), 'la venta se puede confirmar con ese correo')
        for bueno in ('ventas@muebles.co', 'a@sub.empresa.com.pa', 'rosa@algo.xyz'):
            self.assertNotIn('correo', self.escribe(compra, correo=bueno)['errores'], bueno)
        self.assertIn('correo', self.escribe(compra, correo='no tengo')['errores'])

    def test_pasaporte_y_extranjero(self):
        self.vaciar()
        compra = self.compra()
        error = self.escribe(compra, cedula='AB123456', tipo='cedula')['errores']['cedula']
        self.assertIn('Pasaporte', error['mensaje'])
        self.assertNotIn('cedula', self.escribe(compra, cedula='ab 123456', tipo='pasaporte')['errores'])
        self.assertEqual((self.cliente.vat, self.cliente.dcasa_tipo_id), ('AB123456', 'pasaporte'))
        self.assertEqual(compra._como_lo_ve()['datos']['cedula']['tipo'], 'Pasaporte')
        self.assertNotIn('cedula', self.escribe(compra, cedula='e 8 123456', tipo='cedula')['errores'])
        self.assertEqual(self.cliente.vat, 'E-8-123456')

    def test_una_cedula_guardada_sin_guiones_solo_acepta_los_guiones(self):
        self.cliente.sudo().vat = '8123456'
        compra = self.compra()
        r = self.escribe(compra, cedula='8-999-456')
        self.assertIn('No es la misma', r['errores']['cedula']['mensaje'])
        self.assertEqual(self.cliente.vat, '8123456')
        self.escribe(compra, cedula='8-123-456')
        self.assertEqual(self.cliente.vat, '8-123-456')

    def test_html_en_el_nombre_no_entra(self):
        self.vaciar()
        compra = self.compra()
        for malo in ('<script>alert(1)</script> Rosa', 'Rosa <b>Pérez</b>', 'Rosa Pérez {{7*7}}', 'Rosa =cmd()',
                     'Rosa 123', 'R' * 200 + ' Pérez'):
            self.assertIn('nombre', self.escribe(compra, nombre=malo)['errores'], malo)
        self.assertEqual(self.cliente.name, 'Rosa')
        for bueno in ("María José D'Angelo", 'Ñato Núñez-Pérez', 'José Á. Quirós'):
            self.assertNotIn('nombre', self.escribe(compra, nombre=bueno)['errores'], bueno)

    # --- Los peores casos --------------------------------------------------------------------------------------------

    def test_la_cedula_de_otra_ficha_no_se_une_ni_se_dice_y_la_compra_sigue(self):
        otra = self.Partner.create({'name': 'Pedro Pablo Ajeno', 'vat': '8AV-765-432', 'phone': '6123-9999',
                                    'email': 'pedro.ajeno@gmail.com'})
        self.vaciar()
        compra = self.compra()
        r = self.escribe(compra, nombre='Rosa María Prueba', cedula='8-av-765-432', correo='pedro.ajeno@gmail.com')
        self.assertTrue(r['ok'], r)
        visible = json.dumps(r, ensure_ascii=False)
        self.assertNotIn('Pedro', visible)
        self.assertNotIn('ficha', visible)
        self.assertFalse(self.cliente.vat)
        self.assertFalse(self.cliente.email, 'tampoco se le quita el correo a la otra ficha')
        self.assertEqual(self.orden.partner_invoice_id.email, 'pedro.ajeno@gmail.com')
        self.assertEqual(self.orden.dcasa_compra_cedula, '8AV-765-432')
        self.assertEqual((otra.vat, otra.email), ('8AV-765-432', 'pedro.ajeno@gmail.com'))
        tarea = self.tareas().filtered(lambda t: 'Cédula repetida' in t.summary)
        self.assertIn('Pedro', tarea.note)
        compra._poner_entrega({'version': compra.version, 'opcion': 'retiro'})
        estado = compra._como_lo_ve()
        self.assertTrue(estado['puede_pagar'], estado['faltan'])
        self.assertTrue(compra._pagar({'huella': estado['huella']})['ok'])
        # La factura: a nombre de este cliente, sin la cédula de la otra ficha.
        self.orden.action_confirm()
        factura = self.orden._create_invoices()
        self.assertEqual(factura.commercial_partner_id, self.cliente)
        self.assertFalse(factura.commercial_partner_id.vat)

    def test_paga_otra_persona_y_la_factura_sigue_a_nombre_del_cliente(self):
        compra = self.compra_lista()
        self.assertTrue(compra._pagar({'huella': compra._huella_del_pedido()})['ok'])
        tx = self.pago(self.orden, 'draft')
        tx.partner_id = self.Partner.create({'name': 'Paga Otro Amigo'})
        self.orden.action_confirm()
        self.assertEqual(self.orden._create_invoices().commercial_partner_id, self.cliente)

    def test_la_casa_en_el_mapa_suma_el_envio_antes_de_pagar(self):
        self.vaciar()
        compra = self.compra()
        self.escribe(compra, nombre='Rosa María Prueba', cedula='8-765-1234', correo='rosa.p@gmail.com')
        antes, vieja = self.orden.amount_total, compra._huella_del_pedido()
        mapa = self.marcar(compra)
        self.assertEqual(mapa._url_de_vuelta(), compra._ruta(), 'el mapa vuelve a su compra')
        self.assertEqual(self.orden.partner_shipping_id, self.cliente, 'no tenía dirección: queda en su ficha')
        self.assertGreater(self.orden.amount_total, antes)
        estado = compra._como_lo_ve()
        self.assertTrue(estado['puede_pagar'], estado['faltan'])
        self.assertEqual(estado['entrega']['opcion'], 'domicilio')
        self.assertNotIn('portón', json.dumps(estado, ensure_ascii=False))
        r = compra._pagar({'huella': vieja})
        self.assertTrue(r['cambio'], 'con el total viejo no pasa: primero ve el nuevo')
        self.assertIn(estado['pedido']['total'], r['aviso'])
        self.assertTrue(compra._pagar({'huella': r['estado']['huella']})['ok'])

    def test_otra_direccion_no_pisa_la_que_tenia(self):
        self.cliente.sudo().vat = False
        compra = self.compra()
        self.assertTrue(self.sacar(entrega='domicilio')['completa_cliente'])
        self.escribe(compra, cedula='8-765-1234')
        self.assertIn('Call•••', compra._como_lo_ve()['entrega']['donde'])
        self.marcar(compra)
        casa = self.orden.partner_shipping_id
        self.assertNotEqual(casa, self.cliente)
        self.assertEqual((casa.parent_id, casa.dcasa_otra_casa), (self.cliente, True))
        self.assertEqual((self.cliente.street, self.cliente.street2), ('Calle 5, Barriada El Prado',
                                                                       'Casa 12, portón negro'))
        self.assertFalse(self.cliente._dcasa_ubic_punto())
        self.marcar(compra, referencia='Casa 25')
        self.assertEqual(self.orden.partner_shipping_id, casa, 'la corrige: no se llenan de direcciones')
        self.assertEqual(self.cotizacion().partner_shipping_id, self.cliente, 'la próxima venta usa la de siempre')

    def test_una_zona_sin_tarifa_no_se_paga_hasta_que_una_persona_confirme(self):
        self.vaciar()
        compra = self.compra()
        self.escribe(compra, nombre='Rosa María Prueba', cedula='8-765-1234', correo='rosa.p@gmail.com')
        self.sin_tarifa()
        self.marcar(compra)
        estado = compra._como_lo_ve()
        self.assertTrue(estado['aparte'])
        self.assertFalse(estado['puede_pagar'])
        self.assertFalse(compra._pagar({'huella': estado['huella']})['ok'])
        self.assertTrue(self.tareas().filtered(lambda t: 'precio del envío' in t.summary))
        self.assertFalse(self.orden.dcasa_envio_aparte_visto, 'el cliente no lo puede confirmar')
        self.assertIn('se cotiza aparte', self.sacar()['confirmar'])
        self.assertTrue(self.sacar(enviar=True, confirmado=True)['enlace'])
        self.assertTrue(compra._como_lo_ve()['puede_pagar'])

    def test_un_envio_con_precio_puesto_a_mano_no_cambia_de_direccion_solo(self):
        self.cliente.sudo().vat = False
        self.orden.set_delivery_line(self.env['sale.order'].sudo()._dcasa_envio_transportista(), 35.0)
        compra = self.compra()
        r = compra._poner_entrega({'version': compra.version, 'opcion': 'mapa'})
        self.assertFalse(r['ok'])
        self.assertIn('lo acordaste', r['errores']['entrega']['mensaje'])
        self.assertTrue(self.tareas())

    def test_el_equipo_cambia_la_cotizacion_mientras_la_mira(self):
        compra = self.compra_lista()
        vista = compra._como_lo_ve()
        self.orden.order_line[:1].price_unit = 450.0
        r = compra._pagar({'huella': vista['huella']})
        self.assertFalse(r['ok'])
        self.assertTrue(r['cambio'])
        self.assertNotEqual(r['estado']['pedido']['total'], vista['pedido']['total'])
        self.assertTrue(compra._pagar({'huella': r['estado']['huella']})['ok'])

    def test_nunca_un_pago_parcial(self):
        compra = self.compra_lista()
        self.assertTrue(compra._pagar({'huella': compra._huella_del_pedido()})['ok'])
        viejo = self.orden.amount_total
        self.orden.order_line[:1].price_unit = 450.0   # con la ventana de pago ya abierta
        with self.assertRaisesRegex(ValidationError, 'cambió'), self.env.cr.savepoint():
            tx = self.pago(self.orden, 'draft')
            tx.copy({'amount': viejo, 'reference': 'VIEJO', 'sale_order_ids': [(6, 0, self.orden.ids)]})
        self.env.invalidate_all()
        self.assertTrue(self.pago(self.orden, 'draft'))

    def test_con_un_pago_en_curso_o_pagada_no_se_edita_nada(self):
        compra = self.compra_lista()
        for estado_tx in ('draft', 'pending'):
            tx = self.pago(self.orden, estado_tx)
            self.env.invalidate_all()
            self.assertEqual(compra._situacion(), 'pago')
            r = self.escribe(compra, nombre='Otro Nombre Nuevo')
            self.assertTrue(r['cerrado'])
            self.assertFalse(r['estado']['edita'])
            self.assertEqual(r['estado']['puede_pagar'], estado_tx == 'draft', 'uno en camino no se paga otra vez')
            self.assertTrue(compra._poner_entrega({'version': compra.version, 'opcion': 'retiro'})['cerrado'])
            self.assertEqual(self.cliente.name, 'Rosa María Prueba')
            tx.state = 'cancel'
        self.env.invalidate_all()
        with patch.object(type(self.env['dcasa.za.caso']), '_za_pago_confirmado', return_value=True):
            estado = compra._como_lo_ve()
            self.assertEqual((estado['situacion'], estado['puede_pagar']), ('pagada', False))
            self.assertTrue(self.escribe(compra, nombre='Otro Nombre Nuevo')['cerrado'])

    def test_marcar_la_casa_con_un_pago_en_curso_no_cambia_nada(self):
        compra = self.compra_lista()
        r = compra._poner_entrega({'version': compra.version, 'opcion': 'mapa'})
        mapa = self.env['dcasa.ubicacion.enlace']._del_secreto(r['ir'].rsplit('/', 1)[1])
        total = self.orden.amount_total
        self.pago(self.orden, 'pending')
        self.env.invalidate_all()
        with self.assertRaises(UbicacionInvalida):
            mapa._confirmar(*CERCA, 'pin', referencia='Casa 1')
        self.assertEqual(self.orden.amount_total, total)

    def test_dos_pestanas_a_la_vez(self):
        self.vaciar()
        compra = self.compra()
        vieja = compra.version
        self.escribe(compra, nombre='Rosa María Prueba')
        r = compra._guardar_datos({'version': vieja, 'nombre': 'Rosa Vieja Pestaña'})
        self.assertFalse(r['ok'])
        self.assertIn('otra ventana', r['aviso'])
        self.assertEqual(self.cliente.name, 'Rosa María Prueba')

    def test_cancelado_vencido_o_de_otro_cliente_no_abre(self):
        self.vaciar()
        compra = self.compra()
        Compra = self.env['dcasa.compra.enlace']
        firma = compra._firma_del_enlace()
        self.assertEqual(Compra._del_enlace(compra.id, firma), compra)
        for mala in (firma[:-1] + ('0' if firma[-1] != '0' else '1'), '', None, 'ñ' * 32, firma + 'x'):
            self.assertFalse(Compra._del_enlace(compra.id, mala))
        self.assertFalse(Compra._del_enlace(compra.id + 1, firma))
        self.assertFalse(Compra._del_enlace(2**40, firma))
        self.orden.validity_date = fields.Date.today() - timedelta(days=2)
        self.assertEqual(compra._como_lo_ve(), {'situacion': 'vencida'})
        self.orden.validity_date = False
        compra.vence = fields.Datetime.now() - timedelta(minutes=1)
        self.assertEqual(compra._como_lo_ve(), {'situacion': 'no_sirve'})
        compra.vence = fields.Datetime.now() + timedelta(days=3)
        self.orden.partner_id = self.Partner.create({'name': 'Pedro Pablo Ajeno', 'phone': '6123-9999'})
        self.assertEqual(compra._situacion(), 'no_sirve')
        self.orden.partner_id = self.cliente
        self.assertEqual(compra._situacion(), 'abierto')
        self.orden._action_cancel()
        self.assertEqual(compra._situacion(), 'no_sirve')

    def test_tapados(self):
        self.assertEqual(nombre_tapado('Marta Zona Pérez'), 'Marta Z••• P•••')
        self.assertEqual(correo_tapado('marta@gmail.com'), 'm•••a@gmail.com')
        self.assertEqual(correo_tapado('al@x.com'), 'a•••@x.com')
        self.assertEqual(telefono_tapado('+507 6026-1919'), '+507 ••••-1919')

    # --- «Copiar datos» ----------------------------------------------------------------------------------------------

    def test_el_texto_para_confirmar_va_completo_y_sin_saludo(self):
        self.sacar(entrega='retiro')
        texto = self.panel().datos_para_confirmar(self.conv.id, self.orden.id)['texto']
        self.assertTrue(texto.startswith('Rosa, confírmame estos datos para tu pedido, por favor:'), texto)
        self.assertTrue(texto.endswith('¿Está todo bien?'))
        for trozo in ('Nombre: Rosa María Enlace', 'Cédula: 8-123-456', 'Celular: +507 6123-4567',
                      'Correo: rosa.enlace@gmail.com', 'Entrega: Retira en la tienda', f'Pedido {self.orden.name}',
                      '• 1 x ZZ MESA ENVÍO: $321.00', 'Total: $321.00 con ITBMS'):
            self.assertIn(trozo, texto)
        self.assertNotIn('Dirección', texto, 'si retira, no se pregunta')
        self.assertNotRegex(texto, SALUDOS)

    def test_el_texto_dice_lo_que_falta(self):
        self.vaciar(name='🙂 507')
        texto = self.panel().datos_para_confirmar(self.conv.id)['texto']
        self.assertTrue(texto.startswith('Confírmame estos datos'), 'sin un nombre de verdad, no lo llama')
        for etiqueta in ('Nombre', 'Cédula', 'Correo', 'Entrega', 'Dirección', 'Casa e indicaciones', 'Envío'):
            self.assertIn(f'{etiqueta}: falta', texto)
        self.assertNotRegex(texto, SALUDOS)

    def test_el_texto_a_domicilio_y_con_pasaporte(self):
        self.cliente.sudo().write({'vat': 'AB123456', 'dcasa_tipo_id': 'pasaporte', 'dcasa_recibe': 'Rosa, su mamá'})
        self.poner('domicilio', lugar_id=self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar'].id)
        texto = self.env['dcasa.enlace.pago']._texto_para_confirmar(self.cliente, self.orden)
        for trozo in ('Pasaporte: AB123456', 'Entrega: A domicilio',
                      'Dirección: Calle 5, Barriada El Prado, La Chorrera',
                      'Casa e indicaciones: Casa 12, portón negro', 'Recibe: Rosa, su mamá', 'Envío: $'):
            self.assertIn(trozo, texto)
        self.assertNotIn('falta', texto)

    def test_el_mensaje_que_lleva_el_enlace_no_saluda(self):
        self.sacar(entrega='retiro', enviar=True)
        completo = self.ultimo_enviado()
        self.assertIn('/my/orders/', completo)
        self.vaciar()
        self.assertTrue(self.sacar(enviar=True)['enviado'])
        hibrido = self.ultimo_enviado()
        self.assertIn('/mi-compra/', hibrido)
        for texto in (completo, hibrido):
            self.assertNotRegex(texto, SALUDOS)

    def test_solo_quien_ve_el_chat_recibe_el_texto(self):
        sin_ventas = new_test_user(self.env, login='cc_bodega', name='Bodega Compra', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.panel(sin_ventas).datos_para_confirmar(self.conv.id)
        ajeno = self.Partner.create({'name': 'Pedro Pablo Ajeno', 'phone': '6123-9999'})
        with self.assertRaisesRegex(UserError, 'no es del cliente'):
            self.panel().datos_para_confirmar(self.conv.id, self.cotizacion(ajeno).id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCompraDesdeLaZona(EntregaCase):
    """La misma puerta para la persona de la Zona: el enlace sale por el chat del caso, con sus frenos de siempre."""

    def setUp(self):
        super().setUp()
        self.ajustes.cliente_completa_datos = True

    def preparar(self):
        partner, _conv, _lead, caso = self.caso_de_persona('Nayeli', '61030091')
        partner.sudo().write({'email': False})
        orden = self.sin_entrega(caso)
        self.za.za_enviar(caso.id, SALUDO)   # la conversación ya va andando
        return partner, caso, orden

    def test_sale_por_el_chat_del_caso_sin_saludo_y_el_aviso_le_llega_a_la_persona(self):
        _partner, caso, orden = self.preparar()
        visto = self.za.za_enlace_de_pago(caso.id, orden.id)
        self.assertEqual((visto['listo'], visto['completa_cliente'], visto['enviado']), (False, True, False))
        r = self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)
        self.assertTrue(r['enviado'] or r['programado'], r)
        self.assertEqual(r['enlace'], visto['enlace'])
        texto = self.envios()[-1]['texto']
        self.assertIn(r['enlace'], texto)
        self.assertNotRegex(texto, SALUDOS)
        self.assertEqual(orden.dcasa_za_caso_id, caso, 'el pago cuenta como de la Zona')
        compra = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', orden.id)])
        self.assertTrue(compra._guardar_datos({'version': compra.version, 'nombre': 'Nayeli Zona Prueba'})[
            'estado']['edita'])
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'completó su nombre' in (e.detalle or '')))
        self.assertTrue(compra._esta_mal({'dato': 'cedula'})['ok'])
        self.assertEqual(orden.activity_ids.user_id, self.persona)

    def test_el_texto_para_copiar_es_de_la_persona_no_de_un_agente(self):
        _partner, caso, orden = self.preparar()
        texto = self.za.za_datos_para_confirmar(caso.id, orden.id)['texto']
        self.assertIn(f'Pedido {orden.name}', texto)
        self.assertNotRegex(texto, SALUDOS)
        self.assertEqual(self.za.za_datos_para_confirmar(caso.id)['texto'], texto, 'sin decir cuál, la suya')
        for quien in (self.agente, self.vendedora, self.caja):
            with self.assertRaises(AccessError, msg=quien.name):
                self.Caso.with_user(quien).za_datos_para_confirmar(caso.id, orden.id)

    def test_un_agente_por_el_mcp_no_lo_manda(self):
        _partner, caso, orden = self.preparar()
        self.soltar(caso)
        with self.assertRaises(UserError):
            self.por_el_mcp(self.agente).za_enviar_pago(caso.id, orden.id, 'web')
        self.assertFalse(self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', orden.id)]))


@tagged('post_install', '-at_install')
class TestCompraPorHttp(CompraCase, HttpCase):
    """La página y sus rutas, sin sesión."""

    def setUp(self):
        super().setUp()
        reiniciar_limite()
        self.addCleanup(reiniciar_limite)
        entorno = patch.dict(os.environ, {'GOOGLE_MAPS_API_KEY': '', 'GOOGLE_MAPS_BROWSER_KEY': ''})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.cliente.sudo().write({'email': False, 'vat': '8-234-567'})   # («8-123-456» es el ejemplo de la página)
        self.registro = self.compra()
        self.ruta = self.registro._ruta()
        self.env.flush_all()

    def post(self, accion, cuerpo=None, ruta=None, datos=None):
        return self.url_open(f'{ruta or self.ruta}/{accion}', data=datos if datos is not None else json.dumps(
            cuerpo or {}), headers={'Content-Type': 'application/json'})

    def test_la_pagina_no_lleva_datos_y_va_estricta(self):
        r = self.url_open(self.ruta)
        self.assertEqual(r.status_code, 200)
        for privado in ('Rosa', '8-234-567', 'Enlace', '6123', 'El Prado', self.orden.name, 'access_token'):
            self.assertNotIn(privado, r.text)
        self.assertEqual(r.headers['Cache-Control'], 'no-store')
        self.assertIn('noindex', r.headers['X-Robots-Tag'])
        self.assertIn("frame-ancestors 'none'", r.headers['Content-Security-Policy'])
        self.registro.invalidate_recordset()
        self.assertFalse(self.registro.abierto_el, 'la vista previa de WhatsApp no cuenta como abrirlo')
        estado = self.post('estado')
        self.assertEqual(estado.status_code, 200)
        self.assertNotIn('8-234-567', estado.text)
        self.registro.invalidate_recordset()
        self.assertTrue(self.registro.abierto_el)

    def test_enlace_falso_404_sin_decir_nada(self):
        malo = self.ruta[:-4] + 'zzzz'
        self.assertEqual(self.url_open(malo).status_code, 404)
        r = self.post('datos', {'version': 0, 'correo': 'x@gmail.com'}, ruta=malo)
        self.assertEqual((r.status_code, r.json()), (404, {'estado': {'situacion': 'no_sirve'}}))
        self.assertEqual(self.post('borrar').status_code, 404, 'solo las acciones que hay')

    def test_tope_de_tamano_y_de_ritmo(self):
        self.assertIn(self.post('datos', datos='x' * 5000).status_code, (400, 413))
        self.assertEqual(self.post('datos', datos='[1]').status_code, 400)
        for _n in range(60):
            r = self.post('estado')
        self.assertEqual(r.status_code, 429)
        self.assertIn('Un momento', self.url_open(self.ruta).text)

    def test_completa_y_llega_a_la_pagina_de_pago_sin_sus_datos(self):
        version = self.post('estado').json()['estado']['version']
        r = self.post('datos', {'version': version, 'correo': 'rosa.nueva@gmail.com'}).json()
        self.assertTrue(r['ok'], r)
        r = self.post('entrega', {'version': r['estado']['version'], 'opcion': 'retiro'}).json()
        self.assertTrue(r['ok'], r)
        r = self.post('pagar', {'huella': r['estado']['huella']}).json()
        self.assertTrue(r['ok'], r)
        html = self.url_open(r['ir']).text
        self.assertIn('Pagar tu pedido', html)
        for privado in ('8-234-567', 'rosa.nueva@gmail.com', '6123-4567', 'Barriada El Prado', 'Casa 12'):
            self.assertFalse(re.findall(f'.{{0,120}}{re.escape(privado)}.{{0,40}}', html), privado)

    def test_el_mapa_abre_y_vuelve_a_la_compra(self):
        version = self.post('estado').json()['estado']['version']
        ir = self.post('entrega', {'version': version, 'opcion': 'mapa'}).json()['ir']
        self.assertTrue(ir.startswith('/u/'))
        self.assertIn(self.ruta, self.url_open(ir).text)
        r = self.url_open(f'{ir}/guardar', data=json.dumps({
            'lat': CERCA[0], 'lon': CERCA[1], 'origen': 'pin', 'referencia': 'Casa 24'}),
            headers={'Content-Type': 'application/json'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.post('estado').json()['estado']['entrega']['opcion'], 'domicilio')
