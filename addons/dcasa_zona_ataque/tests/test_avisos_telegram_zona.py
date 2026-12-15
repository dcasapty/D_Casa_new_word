"""Los avisos por Telegram a la gente de la Zona (pedido del dueño, 2026-12-15): compra web pagada que hay que
coordinar, entrega web que no sale y caso caliente sin atender. Nada sale a internet: ``_enviar`` del bot está
simulado."""
import itertools
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.addons.dcasa_conversaciones.models.crm_reglas import CALIENTE, TIBIO
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models import avisos_web as AW
from ..models import caso_caliente as CC
from .common import AHORA
from .comun_agentes_za import AgenteZaCase

CONTADOR = itertools.count(1)


class TelegramSimulado:
    """Vincula el Telegram de cada usuario y anota lo que se «enviaría»: ``[(chat_id, texto)]``."""

    def telegram(self, *usuarios):
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': f'88{n}{usuario.id}'})
        parche = patch.object(type(Enlace), '_enviar', lambda _e, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAvisosDeLaTiendaWeb(TelegramSimulado, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.panama = cls.env['res.country'].search([('code', '=', 'PA')], limit=1)
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Rosa Elena Pérez', 'phone': '+507 6123-4567', 'email': 'rosa@example.com',
            'street': 'Calle 8, casa 45', 'city': 'La Chorrera', 'country_id': cls.panama.id})
        cls.producto = cls.env['product.product'].create({
            'name': 'Cama aviso zona', 'type': 'consu', 'list_price': 450.0, 'taxes_id': [Command.clear()]})
        cls.persona = new_test_user(cls.env, login='aviso_web_persona', name='Pamela Aviso',
                                    groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.persona_sin_telegram = new_test_user(cls.env, login='aviso_web_persona2', name='Pilar Aviso',
                                                 groups='base.group_user,dcasa_zona_ataque.group_za_persona')
        cls.agente = new_test_user(cls.env, login='aviso_web_agente', name='Agente Aviso',
                                   groups='base.group_user,dcasa_zona_ataque.group_za_agente')
        cls.vendedora = new_test_user(cls.env, login='aviso_web_vendedora', name='Vera Aviso',
                                      groups='base.group_user,sales_team.group_sale_salesman')
        cls.gerente = new_test_user(cls.env, login='aviso_web_gerente', name='Gerencia Aviso',
                                    groups='base.group_user,sales_team.group_sale_manager')
        cls.za = cls.env['dcasa.za.ajustes'].obtener()
        cls.Orden = cls.env['sale.order']

    def setUp(self):
        super().setUp()
        # ``create_date`` sale de la hora de la base, que ``freeze_time`` no congela: que siga el mismo reloj.
        reloj = patch('odoo.sql_db.BaseCursor.now', lambda cursor: fields.Datetime.now())
        reloj.start()
        self.addCleanup(reloj.stop)
        self.enviados = self.telegram(self.persona, self.agente, self.vendedora)
        # Los avisos valen desde hace un rato (lo de antes de encenderlos no avisa).
        self.env['ir.config_parameter'].sudo().set_param(
            AW.PARAMETRO_DESDE, fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=1)))

    # ------------------------------------------------------------------
    # Ayudas
    # ------------------------------------------------------------------

    def pedido_web(self, pagado=True):
        orden = self.Orden.create({
            'partner_id': self.cliente.id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': self.producto.id, 'product_uom_qty': 1})]})
        orden.action_confirm()
        if pagado:
            self.pagar(orden)
        return orden

    def pagar(self, orden):
        proveedor = self.env['payment.provider'].search([('code', '=', 'custom')], limit=1)
        metodo = proveedor.payment_method_ids[:1] or self.env['payment.method'].search([], limit=1)
        tx = self.env['payment.transaction'].create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': self.cliente.id,
            'reference': f'PRUEBA-AVZ-{orden.id}-{next(CONTADOR)}', 'sale_order_ids': [Command.set(orden.ids)]})
        # Solo importa que el pago esté hecho (la definición de «pagada» de website_dcasa).
        self.env.cr.execute("UPDATE payment_transaction SET state = 'done' WHERE id = %s", (tx.id,))
        tx.invalidate_recordset(['state'])
        self.Orden.invalidate_model(['dcasa_web_pago_pendiente'])

    def avisar(self, ahora=None):
        return self.Orden._za_avisar_compras_web(ahora or fields.Datetime.now())

    def recordar(self, horas_despues):
        ahora = fields.Datetime.now() + timedelta(hours=horas_despues)
        return self.Orden._za_recordar_entregas_web(ahora)

    def textos(self):
        return [texto for _chat, texto in self.enviados]

    def salio(self, orden):
        salidas = orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        self.assertTrue(salidas, 'la compra tiene salida de bodega')
        self.env.cr.execute("UPDATE stock_picking SET state = 'done' WHERE id IN %s", (tuple(salidas.ids),))
        salidas.invalidate_recordset(['state'])

    # ------------------------------------------------------------------
    # Compra web pagada
    # ------------------------------------------------------------------

    def test_una_compra_pagada_avisa_una_sola_vez_solo_a_la_persona_de_la_zona_con_telegram(self):
        orden = self.pedido_web()
        self.assertEqual(self.avisar(), 1)
        self.assertEqual(len(self.enviados), 1, 'ni al agente ni a la vendedora; la otra persona no tiene Telegram')
        chat, texto = self.enviados[0]
        self.assertEqual(chat, f'881{self.persona.id}')
        self.assertIn('Compra web pagada', texto)
        self.assertIn('Rosa', texto)
        self.assertIn(orden.name, texto)
        self.assertIn('$450.00', texto)
        self.assertIn('La Chorrera', texto)
        self.assertIn(f'/odoo/sale.order/{orden.id}', texto)
        self.assertIn('Todavía no escribió', texto)
        # Lo mínimo: ni apellido, ni teléfono, ni correo, ni la dirección exacta.
        for dato in ('Pérez', '6123', 'rosa@example.com', 'Calle 8', 'casa 45'):
            self.assertNotIn(dato, texto)
        self.assertTrue(orden.dcasa_za_aviso_web_en)
        # Una sola vez por compra.
        self.assertEqual(self.avisar(), 0)
        self.assertEqual(len(self.enviados), 1)

    def test_una_compra_sin_pago_no_avisa_como_pagada(self):
        orden = self.pedido_web(pagado=False)
        self.assertTrue(orden.dcasa_web_pago_pendiente)
        self.assertEqual(self.avisar(), 0)
        self.assertFalse([t for t in self.textos() if 'Compra web pagada' in t])
        # Cuando entra el pago, avisa.
        self.pagar(orden)
        self.assertEqual(self.avisar(), 1)

    def test_con_flete_lo_dice_y_si_ya_escribio_tambien(self):
        orden = self.pedido_web()
        conv = self.env['dcasa.conversacion'].create({'canal': 'telegram', 'id_externo': '7712345'})
        self.env['dcasa.mensaje'].sudo().with_context(**{CLAVE_SISTEMA: True}).create({
            'conversacion_id': conv.id, 'id_mensaje': f'coordinar-{orden.id}', 'direccion': 'entrante',
            'autor': 'cliente', 'tipo': 'mensaje', 'ts': fields.Datetime.now() + timedelta(minutes=1),
            'texto': f"Hola D'CASA, compré por la web el pedido {orden.name} y ya pagué. Quiero coordinar la entrega."})
        with patch.object(type(orden), '_dcasa_coordinar_con_transportista', lambda _o: True):
            self.assertEqual(self.avisar(fields.Datetime.now() + timedelta(minutes=2)), 1)
        texto = self.textos()[0]
        self.assertIn('flete hasta la transportista', texto)
        self.assertIn('Ya escribió para coordinar', texto)

    def test_si_tiene_caso_abierto_en_la_zona_lo_dice(self):
        caso = self.env['dcasa.za.caso'].sudo().create({
            'partner_id': self.cliente.id, 'motivo_ingreso': 'caliente', 'persona_id': self.persona.id})
        self.assertTrue(caso.abierto)
        self.pedido_web()
        self.avisar()
        self.assertIn('caso abierto en la Zona (lo lleva Pamela Aviso)', self.textos()[0])

    def test_apagado_no_avisa_y_al_encenderlo_no_llega_lo_de_antes(self):
        self.za.aviso_compra_web = False
        orden = self.pedido_web()
        self.assertEqual(self.avisar(fields.Datetime.now() + timedelta(minutes=5)), 0)
        self.assertFalse(orden.dcasa_za_aviso_web_en)
        self.za.aviso_compra_web = True
        self.assertEqual(self.avisar(fields.Datetime.now() + timedelta(minutes=10)), 0, 'lo de antes no llega de golpe')
        self.assertFalse(self.enviados)

    def test_si_telegram_falla_no_rompe_nada_y_no_se_repite(self):
        orden = self.pedido_web()
        Enlace = type(self.env['brian.telegram.enlace'])

        def falla(*_args, **_kwargs):
            raise ConnectionError('Telegram no contesta')

        with patch.object(Enlace, '_enviar', falla):
            self.assertEqual(self.avisar(), 0)
        self.assertTrue(orden.dcasa_za_aviso_web_en, 'quedó marcada: no se reintenta en bucle')
        self.assertEqual(orden.state, 'sale', 'la compra sigue igual')
        self.assertEqual(self.avisar(), 0)

    # ------------------------------------------------------------------
    # Entrega web que no sale
    # ------------------------------------------------------------------

    def test_la_entrega_que_no_sale_se_recuerda_una_vez_al_dia_hasta_que_sale(self):
        orden = self.pedido_web()
        self.assertEqual(self.recordar(47), 0, 'antes de las 48 horas de fábrica, nada')
        self.assertEqual(self.recordar(49), 1)
        texto = self.textos()[-1]
        self.assertIn('lleva más de 48 h sin salir', texto)
        self.assertIn(orden.name, texto)
        self.assertIn('Rosa', texto)
        self.assertIn('no ha escrito', texto)
        self.assertIn('una vez al día', texto)
        self.assertNotIn('6123', texto)
        self.assertEqual(self.recordar(50), 0, 'el mismo día, no se repite')
        self.assertEqual(self.recordar(49 + 24), 1, 'al día siguiente, sí')
        self.salio(orden)
        self.assertEqual(self.recordar(49 + 48), 0, 'ya salió: no se recuerda más')

    def test_varias_entregas_van_en_un_solo_mensaje(self):
        primera, segunda = self.pedido_web(), self.pedido_web()
        self.assertEqual(self.recordar(49), 2)
        self.assertEqual(len(self.enviados), 1)
        self.assertIn('2 compras web pagadas', self.textos()[0])
        self.assertIn(primera.name, self.textos()[0])
        self.assertIn(segunda.name, self.textos()[0])

    def test_las_horas_y_el_interruptor_de_la_entrega(self):
        self.pedido_web()
        self.za.horas_entrega_atrasada = 72
        self.assertEqual(self.recordar(49), 0)
        self.assertEqual(self.recordar(73), 1)
        self.za.aviso_entrega_atrasada = False
        self.assertEqual(self.recordar(73 + 24), 0)

    def test_deja_de_recordar_al_mes(self):
        self.pedido_web()
        self.assertEqual(self.recordar(24 * (AW.DIAS_MAX_RECORDATORIO + 1)), 0)

    # ------------------------------------------------------------------
    # Ajustes
    # ------------------------------------------------------------------

    def test_ajustes_de_fabrica_y_solo_gerencia_los_cambia(self):
        za = self.env['dcasa.za.ajustes'].obtener()
        self.assertTrue(za.aviso_compra_web)
        self.assertTrue(za.aviso_entrega_atrasada)
        self.assertTrue(za.aviso_caliente)
        self.assertEqual(za.horas_entrega_atrasada, 48.0)
        self.assertEqual(za.horas_caliente_sin_atender, 3.0)
        with self.assertRaises(AccessError):
            za.with_user(self.persona).write({'aviso_compra_web': False})
        za.with_user(self.gerente).write({'aviso_compra_web': False})
        self.assertFalse(za.aviso_compra_web)
        for malo in (0, -1, 24 * 30 + 1):
            with self.assertRaises(ValidationError):
                za.horas_entrega_atrasada = malo

    def test_solo_personas_de_verdad_con_telegram(self):
        self.assertEqual(self.za._za_personas_con_telegram(), self.persona)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAvisoDeCasoCaliente(TelegramSimulado, AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso = self.caso_de('Marta Caliente', '61009801')
        self.lead.sudo().dcasa_temperatura = CALIENTE
        self.env['ir.config_parameter'].sudo().set_param(
            CC.PARAMETRO_DESDE, fields.Datetime.to_string(fields.Datetime.now() - timedelta(days=1)))
        self.enviados = self.telegram(self.persona)

    def pasan(self, horas):
        ahora = fields.Datetime.now() + timedelta(hours=horas)
        with freeze_time(ahora):
            return self.Caso._za_alertar_calientes(ahora)

    def test_avisa_a_la_persona_una_vez_por_rato_sin_atender(self):
        self.assertEqual(self.pasan(2), 0, 'antes de las 3 horas de fábrica, nada')
        self.assertEqual(self.pasan(4), 1)
        self.assertEqual(len(self.enviados), 1)
        texto = self.enviados[0][1]
        self.assertIn('cliente caliente', texto)
        self.assertIn('Marta Caliente', texto)
        self.assertNotIn('61009801', texto)
        self.assertIn('/odoo/zona-de-ataque', texto)
        self.assertEqual(self.pasan(6), 0, 'sin hacer nada, no se repite')
        # La persona hace algo y lo vuelve a dejar quieto: puede volver a avisar.
        with freeze_time(fields.Datetime.now() + timedelta(hours=7)):
            self.env['dcasa.za.evento']._anotar(self.caso, 'nota', 'pantalla', 'Lo llamé', self.persona)
        self.assertEqual(self.pasan(9), 0)
        self.assertEqual(self.pasan(11), 1)

    def test_un_caso_tibio_no_avisa(self):
        self.lead.sudo().dcasa_temperatura = TIBIO
        self.assertEqual(self.pasan(10), 0)

    def test_apagado_o_con_la_zona_en_pausa_no_avisa(self):
        self.za.aviso_caliente = False
        self.assertEqual(self.pasan(10), 0)
        self.za.aviso_caliente = True
        self.za.sudo().pausada = True
        self.assertEqual(self.pasan(10), 0)
        self.assertFalse(self.enviados)

    def test_lo_que_ya_estaba_atrasado_al_encenderlo_no_avisa(self):
        self.env['ir.config_parameter'].sudo().set_param(CC.PARAMETRO_DESDE, '')
        self.assertEqual(self.pasan(30), 0)
