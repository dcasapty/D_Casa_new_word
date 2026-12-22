"""La persona de la Zona cobra por lo que vende en cualquier lado (2026-12-22, ``models/atribucion_propia.py``): cuenta
la venta que cotizó o de la que es la vendedora aunque no haya mensaje, una sola vez, solo desde la fecha en que rige; y
el reporte de las de antes, que no acredita nada."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import AHORA
from .common_medicion import MedicionCase, dia
from .comun_agentes_za import AgenteZaCase


class VentaPropiaCase(MedicionCase):
    """``persona`` es Hillary: ``hark`` es su otra cuenta (sin el rol de la Zona) y ``agente``, su agente de IA."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hark = new_test_user(cls.env, login='za_propia_hark', name='Pamela Zona',
                                 groups='base.group_user,sales_team.group_sale_salesman')
        (cls.hark | cls.agente).sudo().write({'dcasa_za_cuenta_de_id': cls.persona.id})

    def setUp(self):
        super().setUp()
        self.rige('2026-12-07 05:00:00')   # medianoche del 7 en Panamá
        self.cifras(comision=3.0, tienda=3.0)

    def rige(self, desde):
        self.env['dcasa.za.ajustes'].obtener().venta_propia_desde = desde

    def comprador(self, nombre='Cliente de Tienda', celular='61700001'):
        return self.Partner.create({'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}'})

    def cotizacion(self, partner, creo, vendedora=None, precio=100.0, **extra):
        """Un pedido creado por ``creo`` (sin las reglas de permisos: lo que importa es quién quedó escrito)."""
        orden = self.env['sale.order'].with_user(creo).sudo().create({
            'partner_id': partner.id, 'user_id': (vendedora or creo).id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': precio})], **extra})
        self.assertEqual((orden.create_uid, orden.user_id), (creo, vendedora or creo))
        return orden

    def vendida(self, orden, precio=100.0, **kw):
        return self.factura(orden.partner_id, precio, orden=orden, vendedora=orden.user_id, escribio=False, **kw)

    def activas(self, factura):
        return self.Atribucion.sudo().search([('move_id', '=', factura.id), ('estado', '=', 'activa')])

    def libro(self, factura):
        return self.Libro.sudo().search([('atribucion_id.move_id', '=', factura.id)], order='id')

    def cobra(self, factura, motivo, persona=None, centavos=300, canal='tienda'):
        """La factura dio UNA atribución activa y UN asiento, de ``persona``, por ese motivo."""
        venta = self.activas(factura)
        self.assertEqual(len(venta), 1)
        self.assertEqual((venta.motivo, venta.persona_id, venta.canal_de_compra, venta.comision_estado),
                         (motivo, persona or self.persona, canal, 'calculada'))
        self.assertEqual([(a.usuario_id, a.centavos) for a in self.libro(factura)],
                         [(persona or self.persona, centavos)])
        return venta

    def no_cobra(self, factura):
        self.assertFalse(self.activas(factura))
        self.assertFalse(self.libro(factura))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestVentaPropia(VentaPropiaCase):

    def test_un_mensaje_que_no_es_de_nadie_no_le_quita_su_venta(self):
        """Juan en modo Zona le escribió y el caso no tiene persona: la que cotizó o vendió es ella y cobra ella."""
        for numero, (creo, motivo) in enumerate(((self.persona, 'cotizacion'), (self.vendedora, 'vendedora'))):
            with self.subTest(motivo):
                partner, _conv, _lead, caso = self.caso_nuevo('Sin Persona', f'6170003{numero}')
                caso.sudo().persona_id = False
                self.la_zona_le_escribio(caso, autor='bot')
                venta = self.cobra(self.vendida(self.cotizacion(partner, creo, vendedora=self.persona)), motivo)
                self.assertEqual(venta.caso_id, caso)
                self.assertTrue(venta.ultimo_mensaje_en, 'el mensaje sigue siendo el dato')

    def test_el_mensaje_de_una_persona_sigue_mandando(self):
        partner, _conv, _lead, caso = self.caso_nuevo('Con Persona', '61700039')
        caso.sudo().persona_id = self.persona
        self.la_zona_le_escribio(caso, autor='bot')
        venta = self.activas(self.vendida(self.cotizacion(partner, self.persona)))
        self.assertEqual((venta.motivo, venta.persona_id), ('mensaje', self.persona))

    def test_su_cotizacion_sin_mensaje_ni_caso_cuenta(self):
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona))
        venta = self.cobra(factura, 'cotizacion')
        self.assertFalse(venta.caso_id)
        self.assertEqual((venta.forma, venta.recupera_cotizacion, venta.vendedora_id.id),
                         ('por_su_cuenta', False, False))
        self.assertTrue(self.Ruta.sudo().search_count([
            ('partner_id', '=', factura.partner_id.id), ('hito', '=', 'compro')]))
        self.assertIn('Cuenta porque: armó la cotización.', venta._texto_del_aviso())

    def test_su_cotizacion_que_termina_a_nombre_de_una_vendedora_cuenta_a_las_dos(self):
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona, self.vendedora))
        self.assertEqual(self.cobra(factura, 'cotizacion').vendedora_id, self.vendedora)
        self.assertEqual(factura.invoice_user_id, self.vendedora, 'la venta de la vendedora no se toca')

    def test_es_la_vendedora_de_un_pedido_que_armo_otra(self):
        self.cobra(self.vendida(self.cotizacion(self.comprador(), self.vendedora, self.persona)), 'vendedora')

    def test_la_factura_de_mostrador_sin_pedido(self):
        self.cobra(self.factura(self.comprador(), vendedora=self.persona, escribio=False), 'vendedora')

    def test_su_otra_cuenta_y_su_agente_son_ella(self):
        for n, usuario in enumerate((self.hark, self.agente), start=2):
            with self.subTest(usuario=usuario.login):
                orden = self.cotizacion(self.comprador(celular=f'6170000{n}'), usuario, self.vendedora)
                self.cobra(self.vendida(orden), 'cotizacion')
        self.cobra(self.vendida(self.cotizacion(self.comprador(celular='61700009'), self.vendedora, self.hark)),
                   'vendedora')

    def test_la_otra_cuenta_sin_el_rol_tambien_escribe_por_la_zona(self):
        partner, conv, _lead = self.cliente('Escrito Desde Otra', '61700010', horas=5)
        conv.sudo()._crear_mensaje_de_odoo('Hola, ¿pudiste ver la cama?', usuario=self.hark)._enviar()
        caso = self.caso_de(partner)
        self.assertEqual(caso.persona_id, self.persona)
        self.cobra(self.factura(partner, vendedora=self.vendedora, escribio=False), 'mensaje')

    def test_un_agente_sin_unir_queda_sin_persona(self):
        self.agente.sudo().dcasa_za_cuenta_de_id = False
        factura = self.vendida(self.cotizacion(self.comprador(), self.agente, self.vendedora))
        self.assertEqual(self.activas(factura).comision_estado, 'sin-persona')
        self.assertFalse(self.libro(factura))

    def test_mas_de_30_dias_despues_del_ultimo_mensaje(self):
        partner, _conv, _lead, caso = self.caso_nuevo('Tardía Suya', '61700011')
        self.la_zona_le_escribio(caso)
        self.no_cobra(self.factura(partner, cobro=dia(31), vendedora=self.vendedora, escribio=False))
        venta = self.cobra(self.vendida(self.cotizacion(partner, self.persona), cobro=dia(31)), 'cotizacion')
        self.assertEqual(venta.caso_id, caso, 'el caso seguía abierto: queda ligado')

    def test_solo_en_la_cola_sin_que_nadie_haga_nada_no_cuenta(self):
        partner, _conv, _lead, _caso = self.caso_nuevo('Solo En Cola', '61700012')
        factura = self.vendida(self.cotizacion(partner, self.vendedora))
        self.no_cobra(factura)
        self.assertEqual(self.Atribucion.sudo().search([('move_id', '=', factura.id)]).estado, 'sin_mensaje')
        self.no_cobra(self.vendida(self.cotizacion(self.comprador(), self.vendedora)))

    def test_el_mensaje_manda_y_no_paga_dos_veces(self):
        """Todos los caminos a la vez: le escribió, cotizó y es la vendedora. Un solo asiento."""
        partner, _conv, _lead, caso = self.caso_nuevo('Todo Junto', '61700013')
        self.la_zona_le_escribio(caso)
        factura = self.vendida(self.cotizacion(partner, self.persona))
        self.cobra(factura, 'mensaje')
        for _vez in range(2):
            self.Atribucion._atribuir_factura(factura)
            factura._invoice_paid_hook()
            self.Atribucion._cron_medicion()
        self.cobra(factura, 'mensaje')

    def test_dos_personas_cobra_la_del_mensaje(self):
        partner, _conv, _lead, caso = self.caso_nuevo('De Pilar', '61700014', persona=self.persona2)
        self.la_zona_le_escribio(caso, usuario=self.persona2)
        self.cobra(self.vendida(self.cotizacion(partner, self.persona)), 'mensaje', persona=self.persona2)

    def test_dos_cuentas_suyas_en_la_misma_venta(self):
        self.cobra(self.vendida(self.cotizacion(self.comprador(), self.hark, self.persona)), 'cotizacion')

    def test_la_compra_web_no_cuenta(self):
        orden = self.cotizacion(self.comprador(), self.vendedora, self.persona)
        orden._dcasa_escribir_marca(dcasa_nacio_en_web=True)
        self.no_cobra(self.vendida(orden))

    def test_un_caso_descartado_paga_si_la_venta_es_suya(self):
        for n, (creo, estado) in enumerate(((self.vendedora, 'descartado'), (self.persona, 'calculada')), start=1):
            partner, _conv, _lead, caso = self.caso_nuevo('Descartada', f'6170002{n}')
            self.la_zona_le_escribio(caso)
            caso.sudo().write({'etapa': 'perdido', 'motivo_perdida': 'otro', 'perdido_en': fields.Datetime.now()})
            venta = self.activas(self.vendida(self.cotizacion(partner, creo)))
            self.assertEqual((venta.comision_estado, venta.caso_id), (estado, caso))

    def test_chat_paga_el_porcentaje_del_chat_y_lo_demas_el_de_tienda(self):
        self.cifras(comision=5.0, tienda=2.0)
        partner, _conv, _lead, caso = self.caso_nuevo('Cerrada En Zona', '61700015')
        orden = self.cotizacion(partner, self.persona)
        orden.sudo().dcasa_za_caso_id = caso
        self.cobra(self.vendida(orden), 'cotizacion', centavos=500, canal='chat')
        self.cobra(self.vendida(self.cotizacion(self.comprador(), self.persona)), 'cotizacion', centavos=200)

    def test_ponerla_de_vendedora_despues_del_pago_no_cuenta(self):
        orden = self.cotizacion(self.comprador(), self.vendedora)
        with patch.object(type(self.Atribucion), '_atribuir_factura', side_effect=ValueError('falla')), \
                mute_logger('odoo.addons.dcasa_zona_ataque.models.atribucion_move'):
            factura = self.vendida(orden)
        with freeze_time('2026-12-07 18:00:00'):
            orden.with_context(tracking_disable=False).user_id = self.persona
            self.env.flush_all()
            self.env.cr.flush()   # el seguimiento de cambios se escribe antes del commit
            self.assertEqual(self.Atribucion._quien_era(orden, 'user_id', fields.Datetime.now()), self.persona)
            self.Atribucion._atribuir_pendientes()
        self.no_cobra(factura)

    def test_el_cierre_le_da_la_entrega_a_otra_y_la_venta_sigue_siendo_suya(self):
        partner, _conv, _lead, caso = self.caso_nuevo('Con Entrega', '61700016')
        orden = self.cotizacion(partner, self.vendedora2, self.persona)
        with patch.object(type(caso), '_za_elegir_vendedora', lambda _caso, _orden: (self.vendedora, 'prueba')):
            caso._za_dar_la_entrega_a(orden)
        self.assertEqual((orden.user_id, orden.sudo().dcasa_za_vendio_id), (self.vendedora, self.persona))
        self.cobra(self.vendida(orden), 'vendedora')
        with self.assertRaises(UserError):
            orden.sudo().write({'dcasa_za_vendio_id': self.persona2.id})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnaSolaVez(VentaPropiaCase):

    def saldo(self):
        return sum(self.Libro.sudo().search([('usuario_id', '=', self.persona.id)]).mapped('centavos'))

    def test_abonos(self):
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona), pagar=False)
        self.pagar(factura, dia(0), 40.0)
        self.no_cobra(factura)
        self.pagar(factura, dia(1), 60.0)
        self.cobra(factura, 'cotizacion')

    def test_varias_facturas_del_mismo_pedido_suman_el_pedido(self):
        orden = self.cotizacion(self.comprador(), self.persona)
        una, otra = self.vendida(orden, 30.0), self.vendida(orden, 70.0)
        self.cobra(una, 'cotizacion', centavos=90)
        self.cobra(otra, 'cotizacion', centavos=210)
        self.assertEqual(self.saldo(), 300)

    def test_devoluciones(self):
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona))
        self.nota_de_credito(factura, 40.0)
        self.assertEqual([a.centavos for a in self.libro(factura)], [300, -120])
        self.nota_de_credito(factura, 60.0)
        self.assertEqual(self.saldo(), 0)
        self.assertFalse(self.activas(factura))
        self.Atribucion._cron_medicion()
        self.assertEqual(self.saldo(), 0, 'el cron no la vuelve a contar')

    def test_cancelada_y_vuelta_a_facturar(self):
        orden = self.cotizacion(self.comprador(), self.persona)
        mala = self.vendida(orden)
        mala.button_draft()
        self.assertEqual(self.saldo(), 0)
        mala.button_cancel()
        self.cobra(self.vendida(orden), 'cotizacion')
        self.Atribucion._cron_medicion()
        self.assertEqual(self.saldo(), 300)

    def test_a_borrador_y_publicada_otra_vez(self):
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona))
        factura.button_draft()
        self.assertEqual(self.saldo(), 0)
        factura.action_post()
        self.assertIn(factura.payment_state, ('paid', 'in_payment'), 'el pago sigue puesto')
        self.assertEqual(len(self.activas(factura)), 1)
        self.Atribucion._cron_medicion()
        self.assertEqual(self.saldo(), 300)

    def test_dos_a_la_vez_la_base_solo_deja_una(self):
        """Si dos cobros llegaran a atribuir a la vez, el índice único deja una sola activa y el cobro sigue."""
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona))
        vacia = self.Atribucion.browse()
        with patch.object(type(self.Atribucion), 'search', return_value=vacia), \
                mute_logger('odoo.sql_db', 'odoo.addons.dcasa_zona_ataque.models.atribucion_move'):
            self.assertIsNone(factura._za_medir('otra vez', lambda: self.Atribucion._atribuir_factura(factura)))
        self.cobra(factura, 'cotizacion')

    def test_un_error_no_tumba_el_cobro_y_el_cron_lo_recupera(self):
        orden = self.cotizacion(self.comprador(), self.persona)
        with patch.object(type(self.Atribucion), '_quien_la_vendio', side_effect=ValueError('falla')), \
                mute_logger('odoo.addons.dcasa_zona_ataque.models.atribucion_move'):
            factura = self.vendida(orden)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.no_cobra(factura)
        self.Atribucion._cron_medicion()
        self.cobra(factura, 'cotizacion')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestSoloHaciaAdelante(VentaPropiaCase, AgenteZaCase):

    def test_lo_de_antes_no_se_acredita_y_sale_en_el_reporte(self):
        self.rige('2026-12-08 05:00:00')
        vieja = self.vendida(self.cotizacion(self.comprador('Vieja Compra', '61700030'), self.persona, self.vendedora))
        self.nota_de_credito(vieja, 20.0)
        self.vendida(self.cotizacion(self.comprador('De Otra', '61700031'), self.vendedora))
        partner, _conv, _lead, caso = self.caso_nuevo('Ya Contada', '61700032')
        self.la_zona_le_escribio(caso)
        self.vendida(self.cotizacion(partner, self.persona))
        with freeze_time('2026-12-09 15:00:00'):
            # Registrada ya con la regla, pero con fecha de pago de antes: tampoco.
            atrasada = self.vendida(self.cotizacion(self.comprador('Atrasada', '61700033'), self.persona), cobro=dia(0))
            self.Atribucion._cron_medicion()
            self.cobra(self.vendida(self.cotizacion(self.comprador('Nueva', '61700034'), self.persona), cobro=dia(2)),
                       'cotizacion')
            asientos = self.Libro.sudo().search_count([])
            for usuario in (self.gerente, self.agente_gerencia):
                datos = self.bien(usuario, 'ventas_de_la_zona_sin_contar', {'desde': '2026-12-01'})
            self.assertEqual(self.Libro.sudo().search_count([]), asientos)
        self.no_cobra(vieja)
        self.no_cobra(atrasada)
        self.assertEqual({f['factura'] for f in datos['ventas']}, {vieja.name, atrasada.name})
        self.assertEqual(datos['total'], {'ventas': 2, 'vendido': 180.0, 'comision': 5.4})
        self.assertEqual(datos['por_persona'], [
            {'persona': self.persona.name, 'ventas': 2, 'vendido': 180.0, 'comision': 5.4}])
        fila = next(f for f in datos['ventas'] if f['factura'] == vieja.name)
        self.assertEqual((fila['motivo'], fila['venta'], fila['comision'], fila['vendedora']),
                         ('Armó la cotización', 80.0, 2.4, self.vendedora.name))

    def test_una_factura_de_antes_vuelta_a_publicar_no_entra(self):
        self.rige(False)
        factura = self.vendida(self.cotizacion(self.comprador(), self.persona))
        self.rige('2026-12-07 15:30:00')
        with freeze_time('2026-12-07 16:00:00'):
            factura.button_draft()
            factura.action_post()
            self.Atribucion._cron_medicion()
        self.no_cobra(factura)

    def test_sin_fecha_no_rige_y_nadie_la_cambia_a_mano(self):
        self.rige(False)
        self.no_cobra(self.vendida(self.cotizacion(self.comprador(), self.persona)))
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        with self.assertRaises(UserError):
            ajustes.with_user(self.gerente).write({'venta_propia_desde': fields.Datetime.now() - timedelta(days=90)})

    def test_solo_gerencia_ve_el_reporte(self):
        for usuario in (self.persona, self.agente, self.vendedora):
            self.assertFalse(self.correr(usuario, 'ventas_de_la_zona_sin_contar').get('ok'), usuario.login)
        self.assertIn('AAAA-MM-DD', self.mal(self.gerente, 'ventas_de_la_zona_sin_contar', {'desde': 'ayer'}))

    def test_resultados_dice_por_que_cuenta(self):
        self.vendida(self.cotizacion(self.comprador(), self.persona))
        datos = self.Caso.with_user(self.gerente).za_resultados(str(dia(0)), str(dia(0)))
        self.assertEqual([(f['motivo'], f['motivo_nombre'], f['comision_zona'], f['caso_id'])
                          for f in datos['ventas']['filas']], [('cotizacion', 'Armó la cotización', 3.0, False)])
        mias = self.Caso.with_user(self.persona).za_mis_resultados()['ventas']
        self.assertEqual([f['motivo'] for f in mias], ['cotizacion'])
