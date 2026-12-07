"""La comisión de la Zona: vacía de fábrica, versiones hacia adelante, división con la vendedora, bono sin techo,
asiento contrario por devolución y un error del cálculo que NUNCA rompe el pago."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time
from psycopg2 import IntegrityError

from odoo import fields
from odoo.addons.dcasa_zona_ataque.models import comision_reglas as CR
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .common import AHORA
from .common_medicion import MedicionCase, dia


def la_venta(caso):
    return caso.sudo().atribucion_ids.filtered(lambda v: v.estado == 'activa')


@tagged('post_install', '-at_install')
class TestLasCuentas(TransactionCase):
    """Las reglas puras: centavos enteros, sin base de datos."""

    def test_un_porcentaje_vacio_no_calcula_nada(self):
        for vacio in (None, False, 0, 0.0, ''):
            self.assertEqual(CR.parte(10000, vacio), 0)
        self.assertEqual(CR.parte(0, 5.0), 0)
        self.assertEqual(CR.parte(-100, 5.0), 0)

    def test_el_redondeo_es_siempre_el_mismo(self):
        self.assertEqual(CR.parte(10000, 5.0), 500)
        self.assertEqual(CR.parte(999, 5.0), 50, '49.95 centavos redondea hacia arriba')
        self.assertEqual(CR.parte(10001, 2.5), 250)
        self.assertEqual(CR.parte(10000, 0.01), 1)

    def test_sin_cifras_nada_se_calcula(self):
        cero = {'comision_pct': 0, 'reparto_pct': 0, 'bono_pct': 0, 'dividir_entrega': True}
        for canal in ('chat', 'tienda'):
            self.assertEqual(CR.calcular(10000, canal, True, cero)['resultado'], 'sin-reglas')
            self.assertEqual(CR.calcular(10000, canal, True, {})['resultado'], 'sin-reglas')

    def test_directa_dividida_y_web(self):
        reglas = {'comision_pct': 5.0, 'reparto_pct': 30.0, 'bono_pct': 1.0, 'dividir_entrega': True}
        directa = CR.calcular(20000, 'chat', False, reglas)
        self.assertEqual((directa['zona'], directa['vendedora'], directa['bono'], directa['dividida']),
                         (1000, 0, 200, False), 'sin vendedora: toda la comisión es de la Zona')
        tienda = CR.calcular(20000, 'tienda', True, reglas)
        self.assertEqual((tienda['comision_total'], tienda['zona'], tienda['vendedora'], tienda['dividida']),
                         (1000, 300, 700, True))
        entregada = CR.calcular(20000, 'chat', True, reglas)
        self.assertEqual((entregada['zona'], entregada['vendedora']), (300, 700))
        sin_dividir = CR.calcular(20000, 'chat', True, {**reglas, 'dividir_entrega': False})
        self.assertEqual((sin_dividir['zona'], sin_dividir['vendedora']), (1000, 0))
        web = CR.calcular(20000, 'web', True, reglas)
        self.assertEqual((web['resultado'], web['zona'], web['bono'], web['vendedora']), ('web', 0, 0, 0))

    def test_sin_el_porcentaje_de_reparto_no_se_inventa_la_parte_de_la_zona(self):
        reglas = {'comision_pct': 5.0, 'reparto_pct': 0, 'bono_pct': 1.0}
        tienda = CR.calcular(20000, 'tienda', True, reglas)
        self.assertEqual((tienda['resultado'], tienda['zona'], tienda['vendedora'], tienda['bono']),
                         ('sin-reparto', 0, 0, 200))

    def test_solo_bono_no_necesita_reparto(self):
        tienda = CR.calcular(20000, 'tienda', True, {'bono_pct': 2.0})
        self.assertEqual((tienda['resultado'], tienda['zona'], tienda['bono']), ('calculada', 0, 400))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLasVersiones(MedicionCase):

    def test_de_fabrica_no_hay_cifras_y_nada_falla(self):
        self.assertFalse(self.Reglas.sudo().search([]))
        self.assertFalse(self.Reglas._reglas_de()['hay_cifras'])
        partner, _c, _l, caso = self.caso_nuevo('Sin Cifras', '61200001')
        factura = self.factura(partner, 100.0, cobro=dia(1))
        self.assertEqual(factura.payment_state, 'paid')
        venta = la_venta(caso)
        self.assertEqual(venta.comision_estado, 'sin-reglas')
        self.assertFalse(self.Libro.sudo().search([]), 'sin cifras no se asienta nada')

    def test_cada_cambio_es_una_version_nueva_que_rige_hacia_adelante(self):
        v1 = self.cifras(comision=5.0)
        self.assertEqual((v1.numero, v1.autor), (1, self.gerente.name))
        v2 = self.cifras(comision=10.0, desde=fields.Datetime.now() + timedelta(days=2))
        self.assertEqual(v2.numero, 2)
        self.assertEqual(self.Reglas._reglas_de()['comision_pct'], 5.0, 'la nueva todavía no rige')
        with freeze_time('2026-12-10 15:00:00'):
            self.assertEqual(self.Reglas._reglas_de()['comision_pct'], 10.0)
            self.assertTrue(v2.rige_ahora)
            self.assertFalse(v1.rige_ahora)

    def test_no_se_puede_poner_una_fecha_del_pasado_ni_antes_de_una_programada(self):
        self.cifras(comision=5.0, desde=fields.Datetime.now() + timedelta(days=5))
        with self.assertRaises(UserError):
            self.cifras(comision=6.0, desde=fields.Datetime.now() - timedelta(days=1))
        with self.assertRaises(UserError):
            self.cifras(comision=6.0, desde=fields.Datetime.now() + timedelta(days=1))   # antes de la programada

    def test_las_versiones_no_se_editan_ni_se_borran(self):
        version = self.cifras(comision=5.0)
        with self.assertRaises(UserError):
            version.write({'comision_pct': 9.0})
        with self.assertRaises(UserError):
            version.sudo().unlink()

    def test_solo_gerencia_guarda_cifras(self):
        for usuario in (self.persona, self.vendedora, self.agente):
            with self.assertRaises(AccessError):
                self.Reglas.with_user(usuario).create({'comision_pct': 5.0})
        self.assertTrue(self.Reglas.with_user(self.admin).create({'comision_pct': 5.0}))

    def test_los_porcentajes_van_de_0_a_100(self):
        for malo in (-1.0, 100.5):
            with self.assertRaises(ValidationError):
                self.Reglas.with_user(self.gerente).create({'comision_pct': malo})

    def test_la_venta_usa_las_cifras_de_cuando_se_pago_y_no_las_de_despues(self):
        self.cifras(comision=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Cifras Viejas', '61200002')
        self.factura(partner, 100.0, cobro=dia(1))
        venta = la_venta(caso)
        self.cifras(comision=50.0, desde=fields.Datetime.now() + timedelta(minutes=5))
        with freeze_time('2026-12-08 15:00:00'):
            self.nota_de_credito(venta.move_id, precio=40.0, fecha=dia(2))
        self.assertEqual(venta.calculo['version'], 1)
        # 5 % de $100 = $5.00; con $40 devueltos, 5 % de $60 = $3.00: la devolución usa la versión 1, no la 50 %
        saldo = self.Libro._saldos(self.persona)[self.persona.id]
        self.assertEqual(saldo['pendiente'], 300)


    def test_lo_que_atribuye_el_cron_despues_usa_las_cifras_de_cuando_se_cobro(self):
        self.cifras(comision=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Cron Cifras', '61200003')
        with patch.object(type(self.Atribucion), '_atribuir_factura', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque', 'ERROR'):
            self.factura(partner, 100.0, cobro=dia(1))
        cobro = fields.Datetime.now()
        with freeze_time('2026-12-07 17:00:00'):
            self.cifras(comision=50.0)   # Gerencia sube la cifra DESPUÉS del cobro
            with patch.object(type(self.Atribucion), '_momento_del_cobro', return_value=cobro):
                self.Atribucion._cron_medicion()
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 500,
                         'el 5 % de entonces, no el 50 % de ahora')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaComisionDeUnaVenta(MedicionCase):

    def test_venta_cerrada_directo_por_la_zona_es_toda_la_comision_de_una_vendedora(self):
        """Sin dividir la entrega (Gerencia lo apagó) la Zona se queda con toda la comisión, aunque una vendedora la
        entregue. Con el interruptor encendido se divide: eso lo prueba ``TestPagoUnicoIgualADosPagos``."""
        self.cifras(comision=5.0, reparto=30.0, dividir_entrega=False)
        partner, _c, _l, caso = self.caso_nuevo('Directa', '61200010')
        orden = self.pedido(partner, 200.0)
        orden.sudo().write({'dcasa_za_caso_id': caso.id})
        self.factura(partner, 200.0, cobro=dia(1), orden=orden)
        venta = la_venta(caso)
        self.assertEqual((venta.canal_de_compra, venta.comision_estado), ('chat', 'calculada'))
        self.assertFalse(venta.calculo['resultado']['dividida'])
        asientos = self.Libro.search([('atribucion_id', '=', venta.id)])
        self.assertEqual([(a.tipo, a.centavos, a.usuario_id) for a in asientos], [('comision', 1000, self.persona)])
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 1000)

    def test_el_cliente_que_compra_en_tienda_divide_la_comision_con_la_vendedora(self):
        self.cifras(comision=5.0, reparto=30.0)
        partner, _c, _l, caso = self.caso_nuevo('Dividida', '61200011')
        self.factura(partner, 200.0, cobro=dia(1), vendedora=self.vendedora2)
        venta = la_venta(caso)
        asientos = self.Libro.search([('atribucion_id', '=', venta.id)])
        self.assertEqual([(a.tipo, a.centavos) for a in asientos], [('reparto', 300)], '30 % de $10 = $3.00')
        self.assertEqual(venta.vendedora_parte_centavos, 700, 'lo que se queda ella: cálculo registrado')
        self.assertEqual(venta.calculo['resultado']['dividida'], True)

    def test_la_parte_de_la_vendedora_no_mueve_ningun_libro_de_vendedores(self):
        self.cifras(comision=5.0, reparto=30.0)
        partner, _c, _l, caso = self.caso_nuevo('Sin Doble Pago', '61200012')
        antes = (self.env['dcasa.vend.movimiento'].sudo().search_count([]),
                 self.env['dcasa.vend.comision'].sudo().search_count([]))
        self.factura(partner, 200.0, cobro=dia(1), vendedora=self.vendedora2)
        self.assertEqual((self.env['dcasa.vend.movimiento'].sudo().search_count([]),
                          self.env['dcasa.vend.comision'].sudo().search_count([])), antes)

    def test_la_venta_cerrada_por_la_zona_y_entregada_por_una_vendedora_tambien_se_divide(self):
        self.cifras(comision=5.0, reparto=40.0)
        partner, _c, _l, caso = self.caso_nuevo('Entregada', '61200013')
        caso.sudo().write({'entrega_id': self.vendedora2.id})
        orden = self.pedido(partner, 100.0)
        orden.sudo().write({'dcasa_za_caso_id': caso.id})
        self.factura(partner, 100.0, cobro=dia(1), orden=orden)
        venta = la_venta(caso)
        self.assertEqual((venta.canal_de_compra, venta.vendedora_id), ('chat', self.vendedora2))
        self.assertEqual(self.Libro.search([('atribucion_id', '=', venta.id)]).mapped('centavos'), [200],
                         '40 % de $5.00')

    def test_gerencia_puede_apagar_la_division_de_lo_que_se_entrega(self):
        self.cifras(comision=5.0, reparto=40.0, dividir_entrega=False)
        partner, _c, _l, caso = self.caso_nuevo('Sin Dividir', '61200014')
        caso.sudo().write({'entrega_id': self.vendedora2.id})
        orden = self.pedido(partner, 100.0)
        orden.sudo().write({'dcasa_za_caso_id': caso.id})
        self.factura(partner, 100.0, cobro=dia(1), orden=orden)
        self.assertEqual(self.Libro.search([('atribucion_id', '=', la_venta(caso).id)]).mapped('centavos'), [500])

    def test_sin_el_porcentaje_de_reparto_la_venta_dividida_queda_marcada_y_no_se_inventa(self):
        self.cifras(comision=5.0, bono=1.0)
        partner, _c, _l, caso = self.caso_nuevo('Sin Reparto', '61200015')
        self.factura(partner, 200.0, cobro=dia(1), vendedora=self.vendedora2)
        venta = la_venta(caso)
        self.assertEqual(venta.comision_estado, 'sin-reparto')
        self.assertEqual(self.Libro.search([('atribucion_id', '=', venta.id)]).mapped('tipo'), ['bono'])

    def test_el_bono_no_tiene_techo_ni_umbral(self):
        self.cifras(bono=1.0)
        chica, _c, _l, caso_chica = self.caso_nuevo('Venta Chica', '61200016')
        grande, _c2, _l2, caso_grande = self.caso_nuevo('Venta Grande', '61200017')
        self.factura(chica, 10.0, cobro=dia(1))
        self.factura(grande, 250000.0, cobro=dia(1))
        self.assertEqual(self.Libro.search([('atribucion_id', '=', la_venta(caso_chica).id)]).mapped('centavos'),
                         [10], 'desde el primer dólar: 1 % de $10')
        self.assertEqual(self.Libro.search([('atribucion_id', '=', la_venta(caso_grande).id)]).mapped('centavos'),
                         [250000], 'sin techo: 1 % de $250,000')

    def test_una_devolucion_parcial_resta_con_un_asiento_contrario(self):
        self.cifras(comision=5.0, bono=1.0)
        partner, _c, _l, caso = self.caso_nuevo('Parcial', '61200018')
        factura = self.factura(partner, 200.0, cobro=dia(1))
        venta = la_venta(caso)
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 1000 + 200)
        self.nota_de_credito(factura, precio=50.0, fecha=dia(3))   # devolvió $50 de $200
        asientos = self.Libro.search([('atribucion_id', '=', venta.id)], order='id')
        self.assertEqual([(a.tipo, a.componente, a.centavos) for a in asientos],
                         [('comision', 'comision', 1000), ('bono', 'bono', 200), ('reverso', 'comision', -250),
                          ('reverso', 'bono', -50)])
        self.assertTrue(all(a.motivo for a in asientos.filtered(lambda a: a.tipo == 'reverso')))
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 900,
                         '5 % y 1 % de lo que quedó: $150')
        # Corre otra vez y no asienta nada nuevo
        venta._sincronizar_devoluciones()
        self.assertEqual(self.Libro.search_count([('atribucion_id', '=', venta.id)]), 4)

    def test_una_devolucion_total_deja_el_saldo_en_cero_sin_borrar_nada(self):
        self.cifras(comision=5.0, bono=1.0)
        partner, _c, _l, caso = self.caso_nuevo('Total', '61200019')
        factura = self.factura(partner, 100.0, cobro=dia(1))
        venta = la_venta(caso)
        self.nota_de_credito(factura, fecha=dia(3))
        self.assertEqual(venta.estado, 'anulada')
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id]['pendiente'], 0)
        self.assertEqual(self.Libro.search_count([('atribucion_id', '=', venta.id)]), 4,
                         'dos asientos y sus dos reversos')

    def test_sin_persona_a_quien_acreditar_la_venta_queda_atribuida_y_la_comision_marcada(self):
        self.cifras(comision=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Sin Persona', '61200020')
        caso.sudo().write({'persona_id': False})
        self.factura(partner, 100.0, cobro=dia(1))
        venta = la_venta(caso)
        self.assertEqual((venta.comision_estado, len(venta)), ('sin-persona', 1))
        self.assertFalse(self.Libro.search([('atribucion_id', '=', venta.id)]))

    def test_un_error_del_calculo_no_rompe_el_pago_y_el_cron_lo_reintenta(self):
        self.cifras(comision=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Falla', '61200021')
        with patch.object(type(self.Atribucion), '_calcular_comision', side_effect=RuntimeError('falla de prueba')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque', 'ERROR'):
            factura = self.factura(partner, 100.0, cobro=dia(1))
        self.assertEqual(factura.payment_state, 'paid', 'el pago se hizo')
        venta = la_venta(caso)
        self.assertEqual((len(venta), venta.comision_estado), (1, 'pendiente'), 'la venta sí quedó atribuida')
        self.assertEqual(self.Atribucion._cron_medicion()['calculadas'], 1)
        self.assertEqual((venta.comision_estado, self.Libro._saldos(self.persona)[self.persona.id]['pendiente']),
                         ('calculada', 500))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElLibroDeLaComision(MedicionCase):

    def setUp(self):
        super().setUp()
        self.cifras(comision=5.0)
        self.partner, _c, _l, self.caso = self.caso_nuevo('Libro', '61200030')
        self.factura(self.partner, 200.0, cobro=dia(1))
        self.asiento = self.Libro.search([('usuario_id', '=', self.persona.id)])

    def test_el_saldo_es_la_suma_del_libro_y_no_hay_columna_de_saldo(self):
        self.assertFalse([c for c in self.Libro._fields if 'saldo' in c])
        self.assertEqual(self.Libro._saldos(self.persona)[self.persona.id], {'devengado': 1000, 'pagado': 0,
                                                                             'pendiente': 1000})

    def test_un_asiento_no_se_edita_ni_se_borra(self):
        with self.assertRaises(UserError):
            self.asiento.write({'centavos': 1})
        with self.assertRaises(UserError):
            self.asiento.unlink()

    def test_un_asiento_de_cero_no_se_anota(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.env.cr.savepoint():
            self.Libro._asentar(self.persona, 'ajuste', 0, 'prueba', motivo='nada')

    def test_un_ajuste_a_mano_lleva_motivo_y_signo(self):
        za = self.Caso.with_user(self.gerente)
        saldo = za.za_ajustar_comision(self.persona.id, -2.5, 'Se cobró de más')
        self.assertEqual(saldo['pendiente'], 7.5)
        with self.assertRaises(UserError):
            za.za_ajustar_comision(self.persona.id, 1.0, '   ')
        with self.assertRaises(UserError):
            za.za_ajustar_comision(self.persona.id, 0, 'cero')

    def test_un_pago_resta_lo_que_se_le_debe_y_no_pasa_de_lo_pendiente(self):
        za = self.Caso.with_user(self.gerente)
        saldo = za.za_registrar_pago(self.persona.id, 4.0, 'Quincena de diciembre')
        self.assertEqual((saldo['devengado'], saldo['pagado'], saldo['pendiente']), (10.0, 4.0, 6.0))
        with self.assertRaises(UserError):
            za.za_registrar_pago(self.persona.id, 6.01, 'de más')
        for malo in (0, -1, True, 'diez', float('nan'), 1.005):
            with self.assertRaises(UserError):
                za.za_registrar_pago(self.persona.id, malo, 'nota')
        with self.assertRaises(UserError):
            za.za_registrar_pago(self.persona.id, 1.0, '')

    def test_solo_gerencia_anota_pagos_y_ajustes(self):
        for usuario in (self.persona, self.agente, self.vendedora):
            with self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_registrar_pago(self.persona.id, 1.0, 'x')
            with self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_ajustar_comision(self.persona.id, 1.0, 'x')

    def test_el_pago_a_quien_no_trabaja_en_la_zona_se_niega(self):
        with self.assertRaises(UserError):
            self.Caso.with_user(self.gerente).za_registrar_pago(self.vendedora2.id, 1.0, 'x')
