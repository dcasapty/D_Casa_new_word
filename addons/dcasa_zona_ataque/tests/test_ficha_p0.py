"""La ficha y la caja del boceto de Hillary (2026-12-19), del lado del servidor.

* «Armar una nueva»: ``za_cotizar(…, nueva=True)`` crea OTRA cotización y la que el cliente ya tiene no cambia (antes
  «Cerrar venta» siempre editaba la última, aunque ya se le hubiera mandado).
* «Cotización PDF» elige entre TODAS las cotizaciones abiertas del cliente (``za_cotizaciones``) y manda la elegida con
  su texto; el primer mensaje por el QR lleva el saludo con la firma aunque el texto se haya cambiado.
* La persona de la Zona guarda respuestas rápidas como Gerencia (los mismos poderes; un agente de IA no).
* «Reintentar» un mensaje que no salió, con los frenos del caso.
* «✨ Resumen ▾»: el resumen con IA de Conversaciones, con su interruptor; un agente no lo pide.
"""
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import AHORA
from .test_cierre_comun import CierreCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
RESUMEN = 'Pidió precio de la cama y se le mandó la cotización. Preguntó cómo pagar.'


class FichaCase(CierreCase):

    def envios(self):
        return [c.kwargs['json'] for c in self.worker.call_args_list if c.args[1].endswith('/odoo/enviar')]

    def nueva(self, caso, *productos):
        return self.env['sale.order'].browse(self.za.za_cotizar(caso.id, self.lineas(*productos), nueva=True)['id'])

    def vendedora_cotiza(self, partner, lead):
        return self.env['sale.order'].create({
            'partner_id': partner.id, 'opportunity_id': lead.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.colchon.id, 'product_uom_qty': 1})]})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestArmarUnaCotizacionNueva(FichaCase):

    def test_nueva_crea_otra_y_la_que_ya_tiene_el_cliente_no_cambia(self):
        _p, _c, _l, caso = self.caso_de_persona()
        primera = self.cotizada(caso, (self.cama, 2))
        self.za.za_enviar_cotizacion(caso.id)
        self.assertEqual(primera.state, 'sent', 'ya se la mandaron al cliente')
        nueva = self.za.za_cotizar(caso.id, self.lineas(self.colchon), nueva=True)
        self.assertNotEqual(nueva['id'], primera.id)
        self.assertEqual((nueva['estado'], [f['producto_id'] for f in nueva['lineas']]), ('draft', [self.colchon.id]))
        self.assertEqual([(lin.product_id, lin.product_uom_qty) for lin in primera.order_line
                          if not lin._dcasa_es_envio()], [(self.cama, 2.0)], 'la S que ya tiene el cliente sigue igual')
        self.assertEqual(primera.state, 'sent')
        orden = self.env['sale.order'].browse(nueva['id'])
        self.assertEqual((orden.dcasa_za_caso_id, orden.dcasa_za_armada), (caso, True))
        # Después se sigue armando ESA (con su id), sin tocar la primera.
        otra_vez = self.za.za_cotizar(caso.id, self.lineas((self.colchon, 3)), orden_id=nueva['id'])
        self.assertEqual(otra_vez['id'], nueva['id'])
        self.assertEqual(primera.order_line.filtered(lambda lin: not lin._dcasa_es_envio()).product_id, self.cama)

    def test_nueva_no_va_con_orden_id_y_es_si_o_no(self):
        _p, _c, _l, caso = self.caso_de_persona()
        primera = self.cotizada(caso)
        with self.assertRaisesRegex(UserError, 'no lleva'):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), orden_id=primera.id, nueva=True)
        with self.assertRaisesRegex(UserError, 'sí o no'):
            self.za.za_cotizar(caso.id, self.lineas(self.cama), nueva='si')

    def test_nueva_tiene_los_mismos_frenos_turno_y_tope(self):
        _p, _c, _l, caso = self.caso_de_persona()
        with self.assertRaisesRegex(UserError, 'descuento'):
            self.za.za_cotizar(caso.id, self.lineas(self.cama, descuento=10), nueva=True)
        self.za.za_tomar(caso.id)
        with self.assertRaisesRegex(UserError, 'atiende'):
            self.Caso.with_user(self.persona2).za_cotizar(caso.id, self.lineas(self.cama), nueva=True)
        self.assertFalse(self.env['sale.order'].search_count([('dcasa_za_caso_id', '=', caso.id)]))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElegirLaCotizacionQueSeManda(FichaCase):

    def test_lista_todas_las_abiertas_del_cliente_y_ninguna_de_otro_caso(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        de_la_vendedora = self.vendedora_cotiza(partner, lead)
        primera = self.cotizada(caso, (self.cama, 2))
        segunda = self.nueva(caso, self.colchon)
        confirmada = self.nueva(caso, self.cama)
        self.confirmada(confirmada)
        _p2, _c2, _l2, otro = self.caso_de_persona('Otra Cliente', '61010002')
        ajena = self.cotizada(otro)
        datos = self.za.za_cotizaciones(caso.id)['cotizaciones']
        ids = [c['id'] for c in datos]
        self.assertEqual(ids, [segunda.id, primera.id, de_la_vendedora.id], 'la más nueva primero; sin la confirmada')
        self.assertNotIn(ajena.id, ids)
        fila = datos[1]
        self.assertEqual((fila['numero'], fila['estado'], fila['de_la_zona'], fila['editable']),
                         (primera.name, 'draft', True, True))
        self.assertEqual(fila['subtotal_texto'], '$600.00 + ITBMS')
        self.assertEqual(fila['total'], round(primera.amount_total, 2))
        self.assertIn('2 × ', fila['productos'])
        self.assertIn(primera.name, fila['texto'])
        de_ella = datos[2]
        self.assertEqual((de_ella['de_la_zona'], de_ella['editable'], de_ella['vendedora']),
                         (False, False, self.vendedora.name))
        # Una vendedora no entra a la API de la Zona.
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_cotizaciones(caso.id)

    def test_manda_la_elegida_con_su_texto_y_el_saludo_si_es_el_primer_mensaje(self):
        _p, _c, _l, caso = self.caso_de_persona()
        primera = self.cotizada(caso, (self.cama, 2))
        segunda = self.nueva(caso, self.colchon)
        r = self.za.za_enviar_cotizacion(caso.id, orden_id=primera.id, texto='Te paso la de las dos camas.')
        self.assertEqual(r['orden']['id'], primera.id)
        envio = self.envios()[-1]
        self.assertIn('Te paso la de las dos camas.', envio['texto'])
        self.assertIn('Soy Hillary', envio['texto'], 'el primer mensaje por el QR va firmado aunque se cambie el texto')
        self.assertEqual((primera.state, segunda.state), ('sent', 'draft'))
        # La segunda, sin cambiar el texto: el de siempre, ya sin saludo.
        self.za.za_enviar_cotizacion(caso.id, orden_id=segunda.id)
        envio = self.envios()[-1]
        self.assertIn(f'Aquí tienes tu cotización {segunda.name}', envio['texto'])
        self.assertNotIn('Soy Hillary', envio['texto'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaPersonaGuardaRespuestasRapidas(FichaCase):

    def test_la_persona_guarda_una_y_la_ve_todo_el_equipo(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.assertTrue(self.za.za_caja(caso.id)['puede_guardar_rapidas'])
        r = self.za.za_guardar_rapida('pago', 'Puedes pagar por Yappy a @DCASAPTY.', 'Cómo pagar')
        nueva = self.env['dcasa.respuesta.rapida'].browse(r['rapida']['id'])
        self.assertEqual((nueva.atajo, nueva.create_uid), ('/pago', self.persona), 'queda a su nombre')
        self.assertIn(nueva.id, [x['id'] for x in self.env['dcasa.respuesta.rapida'].with_user(self.vendedora).lista()])
        with self.assertRaisesRegex(UserError, 'Ya existe'):
            self.za.za_guardar_rapida('/pago', 'Otra')
        with self.assertRaisesRegex(UserError, 'muy larga'):
            self.za.za_guardar_rapida('/larga', 'x' * 4001)
        # Solo agrega: la persona no cambia ni borra las del equipo.
        with self.assertRaises(AccessError):
            nueva.with_user(self.persona).write({'texto': 'Cambiada'})

    def test_un_agente_de_ia_no_guarda_ni_ve_el_boton(self):
        _p, _c, _l, caso = self.caso_de_persona()
        agente = self.por_el_mcp(self.agente)
        self.assertFalse(agente.za_caja(caso.id)['puede_guardar_rapidas'])
        with self.assertRaises(AccessError):
            agente.za_guardar_rapida('/agente', 'Hola')
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_guardar_rapida('/vendedora', 'Hola')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestReintentarLoQueNoSalio(FichaCase):

    def que_no_salga(self, caso):
        bueno = self.worker.side_effect
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': False, 'error': 'caído'}, 502)
        r = self.za.za_enviar(caso.id, SALUDO)
        self.worker.side_effect = bueno
        mensaje = self.Mensaje.sudo().browse(r['mensaje']['id'])
        self.assertIn(mensaje.estado_envio, ('por_enviar', 'fallido'))
        return mensaje

    def test_reintentar_lo_manda_y_lo_anota(self):
        _p, _c, _l, caso = self.caso_de_persona()
        mensaje = self.que_no_salga(caso)
        antes = len(self.envios())
        r = self.za.za_reintentar(caso.id, mensaje.id)
        self.assertTrue(r['salio'])
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertEqual(len(self.envios()), antes + 1)
        self.assertIn('Reintentó', ' '.join(self.eventos(caso, 'nota').mapped('detalle')))
        with self.assertRaisesRegex(UserError, 'ya salió'):
            self.za.za_reintentar(caso.id, mensaje.id)

    def test_con_los_frenos_del_caso_y_solo_mensajes_del_caso(self):
        partner, _c, _l, caso = self.caso_de_persona()
        mensaje = self.que_no_salga(caso)
        _p2, _c2, _l2, otro = self.caso_de_persona('Otra Cliente', '61010002')
        with self.assertRaisesRegex(UserError, 'no es de este cliente'):
            self.za.za_reintentar(otro.id, mensaje.id)
        self.za.za_pausar()
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.za.za_reintentar(caso.id, mensaje.id)
        self.env['dcasa.za.ajustes'].obtener()._reanudar(self.gerente)
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.za.za_reintentar(caso.id, mensaje.id)
        self.assertNotEqual(mensaje.estado_envio, 'enviado')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElResumenDeLaFicha(FichaCase):

    def setUp(self):
        super().setUp()
        Cliente = type(self.env['dcasa.juan.cliente'])
        self.pedidos = []

        def resumir(registro, conversacion_id, canal, mensajes, nombre=None, etiquetas=None):
            self.pedidos.append(conversacion_id)
            return {'ok': True, 'texto': RESUMEN, 'avisos': []}
        for nombre, valor in (('resumir', resumir), ('configurado', lambda registro: True)):
            parche = patch.object(Cliente, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)

    def test_resume_el_chat_donde_escribio_el_cliente_y_dice_cual(self):
        self.env['dcasa.juan.ajustes'].obtener().sudo().resumen_ia_activo = True
        _p, conv, _l, caso = self.caso_de_persona()
        self.del_cliente(conv, 'Hola, ¿cuánto cuesta la cama queen?')
        self.assertTrue(self.za.za_caja(caso.id)['resumen_ia'])
        r = self.za.za_resumen(caso.id)
        self.assertEqual((r['texto'], r['chat']), (RESUMEN, 'oficial'))
        self.assertEqual(self.pedidos, [conv.id])
        # Gerencia también; con «Actualizar» se pide uno nuevo.
        self.Caso.with_user(self.gerente).za_resumen(caso.id, regenerar=True)
        self.assertEqual(len(self.pedidos), 2)

    def test_apagado_lo_dice_y_un_agente_no_lo_pide(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.env['dcasa.juan.ajustes'].obtener().sudo().resumen_ia_activo = False
        self.assertFalse(self.za.za_caja(caso.id)['resumen_ia'])
        with self.assertRaisesRegex(UserError, 'apagado'):
            self.za.za_resumen(caso.id)
        self.env['dcasa.juan.ajustes'].obtener().sudo().resumen_ia_activo = True
        with self.assertRaises(AccessError):
            self.por_el_mcp(self.agente).za_resumen(caso.id)
        with self.assertRaisesRegex(UserError, 'sí o no'):
            self.za.za_resumen(caso.id, regenerar='si')
        self.assertFalse(self.pedidos)
