"""Registrar a un cliente propio de la Zona: la ficha marcada, el caso «lo consiguió por su cuenta» y sus frenos."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .common_envios import EnviosCase

CELULAR = '6200-1919'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRegistrarClientePropio(EnviosCase):

    def registrar(self, celular=CELULAR, usuario=None, **kw):
        return self.Caso.with_user(usuario or self.persona).za_registrar_cliente(celular, **kw)

    def test_crea_la_ficha_la_marca_y_abre_el_caso_por_su_cuenta(self):
        res = self.registrar(nombre='  Rosa   Gómez ', nota='Me la presentó su cuñada')
        caso = self.Caso.browse(res['caso_id'])
        ficha = caso.partner_id
        self.assertTrue(res['ok'] and res['ficha_nueva'])
        self.assertEqual((ficha.name, ficha.phone, ficha.dcasa_creado_por), ('Rosa Gómez', '+507 6200-1919', 'zona'))
        self.assertTrue(ficha.dcasa_za_cliente_propio)
        self.assertEqual((caso.origen, caso.motivo_ingreso, caso.ingreso_por, caso.etapa),
                         ('propio', 'propio', 'persona', 'nuevo'))
        self.assertEqual((caso.persona_id, caso.motivo_texto, caso.abierto), (self.persona, 'Me la presentó su cuñada',
                                                                              True))
        self.assertFalse(caso.lead_id or caso.conversacion_oficial_id, 'nunca pasó por Juan ni por una vendedora')
        self.assertEqual(res['caso']['id'], caso.id, 'devuelve la tarjeta del caso')

    def test_en_la_ruta_queda_que_lo_consiguio_por_su_cuenta_y_no_el_recorrido(self):
        caso = self.Caso.browse(self.registrar()['caso_id'])
        hitos = self.Ruta.search([('caso_id', '=', caso.id)]).mapped('hito')
        self.assertEqual(sorted(hitos), ['consiguio_propio', 'entro_zona'])
        for hito_del_recorrido in ('llego_juan', 'paso_vendedora', 'vencio_ventana'):
            self.assertNotIn(hito_del_recorrido, hitos)
        propio = self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'consiguio_propio')])
        self.assertEqual((propio.usuario_id, propio.partner_id), (self.persona, caso.partner_id))
        tarjeta = self.Caso.with_user(self.persona).za_tarjeta(caso.id)
        self.assertIn('La Zona lo consiguió por su cuenta', [r['hito_nombre'] for r in tarjeta['ruta']])

    def test_queda_en_el_libro_con_quien_lo_registro(self):
        caso = self.Caso.browse(self.registrar()['caso_id'])
        ingreso = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')])
        self.assertEqual((ingreso.usuario_id, ingreso.canal), (self.persona, 'pantalla'))
        self.assertEqual(ingreso.datos['origen'], 'propio')

    def test_el_celular_se_escribe_de_cualquier_forma_y_la_ficha_no_se_duplica(self):
        existente = self.Partner.create({'name': 'Rosa Vieja', 'phone': '+507 6200-1919'})
        for escrito in ('62001919', '6200-1919', '+507 6200 1919', '507 6200-1919', '00507 62001919'):
            with self.subTest(escrito=escrito):
                res = self.registrar(escrito, nombre='Otro Nombre')
                caso = self.Caso.browse(res['caso_id'])
                self.assertEqual((caso.partner_id, res['ficha_nueva']), (existente, False))
                self.assertEqual(self.Partner.search_count([('phone', 'like', '6200')]), 1)
                self.assertEqual(existente.name, 'Rosa Vieja', 'una ficha que ya existe no se renombra')
                self.assertTrue(existente.dcasa_za_cliente_propio)
                caso.sudo()._terminar('perdido', motivo='otro')   # para registrar la siguiente escritura

    def test_celular_repetido_no_abre_dos_casos_del_mismo_cliente(self):
        primero = self.Caso.browse(self.registrar()['caso_id'])
        with self.assertRaisesRegex(UserError, 'ya está en la cola'):
            self.registrar('+507 62001919')
        with self.assertRaisesRegex(UserError, 'ya está en la cola'):
            self.registrar(CELULAR, usuario=self.persona2)
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', primero.partner_id.id),
                                                        ('abierto', '=', True)]), 1)
        # cerrado el caso, la misma persona puede volver a registrarlo: misma ficha, caso nuevo
        primero.sudo()._terminar('perdido', motivo='no_le_interesa')
        otra_vez = self.Caso.browse(self.registrar()['caso_id'])
        self.assertEqual((otra_vez.partner_id, otra_vez == primero), (primero.partner_id, False))

    def test_un_cliente_que_ya_esta_en_la_cola_por_sofia_no_se_registra_otra_vez(self):
        partner, _conv, _lead, caso = self.cliente_de_la_zona('Marta Zona', '61005001')
        with self.assertRaisesRegex(UserError, 'ya está en la cola'):
            self.registrar('6100-5001')
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id), ('abierto', '=', True)]), 1)
        self.assertEqual(caso.origen, 'sofia')

    def test_un_empleado_no_es_un_cliente(self):
        self.vendedora.partner_id.phone = '+507 6100-2002'
        with self.assertRaisesRegex(UserError, 'alguien del equipo'):
            self.registrar('6100-2002')
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', self.vendedora.partner_id.id)]))

    def test_quien_pidio_que_no_le_escribamos_no_se_registra(self):
        partner = self.Partner.create({'name': 'No Quiere', 'phone': '+507 6100-2003', 'dcasa_no_contactar': True})
        with self.assertRaisesRegex(UserError, 'pidió que no le escribamos'):
            self.registrar('6100-2003')
        self.assertFalse(partner.dcasa_za_cliente_propio)
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', partner.id)]))

    def test_una_ficha_archivada_no_se_registra(self):
        partner = self.Partner.create({'name': 'Archivada', 'phone': '+507 6100-2004'})
        partner.active = False
        with self.assertRaisesRegex(UserError, 'archivada'):
            self.registrar('6100-2004')

    def test_quien_esta_hablando_ahora_con_juan_o_una_vendedora_no_se_registra(self):
        # su ventana de 24 horas está abierta
        partner, _conv, _lead = self.cliente('Activa Ahora', '61002005', horas=2)
        with self.assertRaisesRegex(UserError, 'Juan o con una vendedora'):
            self.registrar('6100-2005')
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', partner.id)]))

    def test_un_celular_mal_escrito_o_vacio_da_un_error_claro(self):
        for celular in ('', '   ', '12345', 'abc', '6026-19', None, 6026, True, 'x' * 60):
            with self.subTest(celular=celular), self.assertRaises(UserError):
                self.registrar(celular)
        for argumentos in ({'nombre': 5}, {'nota': ['a']}):
            with self.subTest(argumentos=argumentos), self.assertRaises(UserError):
                self.registrar(**argumentos)
        self.assertFalse(self.Partner.search([('phone', 'like', '6200')]))

    def test_sin_nombre_la_ficha_lleva_el_nombre_provisional_del_chat(self):
        ficha = self.Caso.browse(self.registrar()['caso_id']).partner_id
        self.assertEqual(ficha.name, 'WhatsApp (QR) +507 6200-1919')

    def test_el_primer_mensaje_sale_por_el_qr_y_el_libro_dice_quien_lo_registro(self):
        caso = self.Caso.browse(self.registrar(nombre='Rosa Gómez')['caso_id'])
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, "Hola Rosa, soy de D'CASA. ¿Te ayudo con tu cama?")
        self.assertTrue(res['enviado'])
        envio = self.envios()[-1]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', '50762001919'))
        asiento = self.env['dcasa.primer.contacto'].search([('partner_id', '=', caso.partner_id.id)])
        self.assertEqual((asiento.motivo, asiento.usuario_id), ('zona', self.persona))
        self.assertIn('registró como cliente propio', asiento.base_legal)
        self.assertIn(self.persona.name, asiento.base_legal)

    def test_gerencia_tambien_registra_y_le_toca_a_alguien_por_turno(self):
        caso = self.Caso.browse(self.registrar(usuario=self.gerente)['caso_id'])
        self.assertEqual((caso.ingreso_por, caso.origen), ('gerencia', 'propio'))
        self.assertIn(caso.persona_id, self.persona | self.persona2)
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')]).usuario_id,
                         self.gerente)

    def test_quien_puede_registrar(self):
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas, self.portal_de_prueba, self.agente):
            with self.subTest(usuario=usuario.name), self.assertRaises(AccessError):
                self.registrar(usuario=usuario)
        self.assertFalse(self.Partner.search([('phone', 'like', '6200')]), 'nadie sin permiso deja una ficha')
        for usuario in (self.persona, self.gerente, self.admin):
            with self.subTest(usuario=usuario.name):
                celular = f'6200-{usuario.id % 10000:04d}'
                self.assertTrue(self.registrar(celular, usuario=usuario)['ok'])

    def test_la_marca_de_la_ficha_la_ven_la_zona_y_gerencia_no_las_vendedoras(self):
        ficha = self.Caso.browse(self.registrar()['caso_id']).partner_id
        for usuario in (self.persona, self.gerente, self.admin):
            self.assertTrue(ficha.with_user(usuario).dcasa_za_cliente_propio, usuario.name)
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas):
            propia = ficha.with_user(usuario)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.assertIsNotNone(propia.dcasa_za_cliente_propio)
            with self.assertRaises(AccessError, msg=usuario.name):
                propia.read(['dcasa_za_cliente_propio'])
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Partner.with_user(usuario).search([('dcasa_za_cliente_propio', '=', True)])
            with self.assertRaises(AccessError, msg=usuario.name):
                propia.write({'dcasa_za_cliente_propio': False})
        self.assertEqual(ficha.with_user(self.vendedora).read(['name'])[0]['name'], ficha.name, 'la ficha sí la ve')

    def test_la_ficha_del_cliente_muestra_la_marca_a_la_zona_y_no_rompe_la_vista_de_la_vendedora(self):
        Partner = self.env['res.partner']
        for usuario in (self.persona, self.gerente):
            vista = Partner.with_user(usuario).get_view(view_type='form')['arch']
            self.assertIn('dcasa_za_cliente_propio', vista, usuario.name)
        for usuario in (self.vendedora, self.caja):
            vista = Partner.with_user(usuario).get_view(view_type='form')['arch']
            self.assertNotIn('dcasa_za_cliente_propio', vista, usuario.name)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.interno_sin_ventas = new_test_user(cls.env, login='za_interno_propio', name='Interno',
                                               groups='base.group_user')
        cls.portal_de_prueba = new_test_user(cls.env, login='za_portal_propio', name='Portal',
                                             groups='base.group_portal')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElClientePropioNoEsDeOtraVendedora(EnviosCase):
    """No se registra como «propio» a quien ya tiene una venta en camino con una vendedora, o ya compró: su venta se le
    atribuiría a la Zona y le daría comisión de más (hallazgo M4)."""

    def ficha(self, nombre='Rosa Vieja'):
        return self.Partner.create({'name': nombre, 'phone': '+507 6200-1919'})

    def cotizacion_de(self, ficha, **valores):
        return self.env['sale.order'].create({
            'partner_id': ficha.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})], **valores})

    def registrar(self, usuario=None, **kw):
        return self.Caso.with_user(usuario or self.persona).za_registrar_cliente(CELULAR, **kw)

    def sin_caso(self, ficha):
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', ficha.id)]))
        self.assertFalse(ficha.dcasa_za_cliente_propio)

    def test_con_una_cotizacion_abierta_de_una_vendedora_la_persona_no_lo_registra(self):
        ficha = self.ficha()
        orden = self.cotizacion_de(ficha)
        with self.assertRaisesRegex(UserError, rf'Rosa Vieja tiene una cotización o un pedido abierto \({orden.name}'):
            self.registrar()
        with self.assertRaisesRegex(UserError, 'pídele a Gerencia que lo registre con su motivo'):
            self.registrar()
        self.sin_caso(ficha)

    def test_gerencia_solo_lo_registra_con_un_motivo_escrito_y_queda_en_el_libro(self):
        ficha = self.ficha()
        orden = self.cotizacion_de(ficha)
        with self.assertRaisesRegex(UserError, 'escribe el motivo'):
            self.registrar(usuario=self.gerente)
        with self.assertRaisesRegex(UserError, 'escribe el motivo'):
            self.registrar(usuario=self.gerente, motivo='   ')
        self.sin_caso(ficha)
        res = self.registrar(usuario=self.gerente, motivo='  Lo conocí en la feria; la cotización era de otra cosa  ')
        caso = self.Caso.browse(res['caso_id'])
        self.assertEqual((caso.partner_id, caso.origen, caso.ingreso_por), (ficha, 'propio', 'gerencia'))
        self.assertTrue(ficha.dcasa_za_cliente_propio)
        nota = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')])
        self.assertIn('Gerencia lo registró como cliente propio aunque', nota.detalle)
        self.assertIn('Lo conocí en la feria; la cotización era de otra cosa', nota.detalle)
        self.assertEqual(nota.datos['motivo'], 'Lo conocí en la feria; la cotización era de otra cosa')
        self.assertIn(orden.name, nota.datos['excepcion'][0])
        self.assertEqual(nota.usuario_id, self.gerente)

    def test_la_persona_no_puede_pasar_por_alto_nada_ni_con_un_motivo(self):
        ficha = self.ficha()
        self.cotizacion_de(ficha)
        with self.assertRaisesRegex(UserError, 'pídele a Gerencia'):
            self.registrar(motivo='Es mío, de verdad')
        self.sin_caso(ficha)

    def test_el_motivo_tiene_que_ser_texto(self):
        with self.assertRaisesRegex(UserError, 'El motivo tiene que ser texto'):
            self.registrar(usuario=self.gerente, motivo=5)

    def test_una_cotizacion_vencida_cancelada_o_en_cero_no_cuenta(self):
        ficha = self.ficha()
        self.cotizacion_de(ficha, validity_date='2026-12-01')   # venció (hoy es 7 de diciembre)
        cancelada = self.cotizacion_de(ficha)
        cancelada.action_cancel()
        res = self.registrar()
        self.assertTrue(res['ok'])
        self.assertTrue(ficha.dcasa_za_cliente_propio)

    def test_un_pedido_confirmado_que_falta_por_facturar_tampoco(self):
        ficha = self.ficha()
        orden = self.cotizacion_de(ficha)
        orden.action_confirm()
        self.assertEqual(orden.invoice_status, 'to invoice')
        with self.assertRaisesRegex(UserError, 'cotización o un pedido abierto'):
            self.registrar()
        self.sin_caso(ficha)

    def test_quien_ya_compro_no_se_registra_con_el_mismo_criterio_de_los_seguimientos_de_juan(self):
        ficha = self.ficha()
        with patch.object(type(ficha), '_dcasa_conv_ya_compro', return_value=True) as ya_compro:
            with self.assertRaisesRegex(UserError, 'ya compró en D.CASA'):
                self.registrar()
            self.assertTrue(ya_compro.called)
            self.sin_caso(ficha)
            self.assertTrue(self.registrar(usuario=self.gerente, motivo='Es de la feria')['ok'])

    def test_una_factura_por_cobrar_cuenta(self):
        ficha = self.ficha()
        try:
            factura = self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': ficha.id,
                'invoice_line_ids': [(0, 0, {'name': 'Cama', 'quantity': 1, 'price_unit': 100.0})]})
            factura.action_post()
        except Exception:   # noqa: BLE001 — sin plan de cuentas de prueba no hay cómo facturar
            self.skipTest('No hay diario de ventas en esta base para facturar.')
        with self.assertRaisesRegex(UserError, 'factura por cobrar'):
            self.registrar()
        self.sin_caso(ficha)

    def test_con_un_chat_activo_con_una_vendedora_no_se_registra(self):
        ficha = self.ficha()
        chat = self.Conversacion.create({
            'canal': 'whatsapp_qr', 'id_externo': '50762001919', 'partner_id': ficha.id, 'estado': 'humano',
            'asignada_a': self.vendedora.id, 'pausada_hasta': fields.Datetime.now() + timedelta(hours=2)})
        with self.assertRaisesRegex(UserError, 'chat activo con una vendedora'):
            self.registrar()
        self.sin_caso(ficha)
        chat.write({'pausada_hasta': fields.Datetime.now() - timedelta(minutes=5)})   # ya le tocaba otra vez a Juan
        self.assertTrue(self.registrar()['ok'])

    def test_un_chat_que_atiende_juan_no_cuenta(self):
        ficha = self.ficha()
        self.Conversacion.create({'canal': 'whatsapp_qr', 'id_externo': '50762001919', 'partner_id': ficha.id,
                                  'estado': 'bot'})
        self.assertTrue(self.registrar()['ok'])

    def test_si_hay_varias_razones_se_dicen_todas_y_una_ficha_limpia_sigue_pasando(self):
        ficha = self.ficha()
        self.cotizacion_de(ficha)
        self.Conversacion.create({
            'canal': 'whatsapp_qr', 'id_externo': '50762001919', 'partner_id': ficha.id, 'estado': 'humano',
            'asignada_a': self.vendedora.id, 'pausada_hasta': fields.Datetime.now() + timedelta(hours=2)})
        with self.assertRaises(UserError) as error:
            self.registrar()
        self.assertIn('cotización o un pedido abierto', str(error.exception))
        self.assertIn('chat activo con una vendedora', str(error.exception))
        limpia = self.Partner.create({'name': 'Limpia Total', 'phone': '+507 6200-2020'})
        self.assertTrue(self.Caso.with_user(self.persona).za_registrar_cliente('6200-2020')['ok'])
        self.assertTrue(limpia.dcasa_za_cliente_propio)
