"""Quién ve y quién cambia la medición: la persona de la Zona, los agentes y las vendedoras no leen las ventas atribuidas ni el
libro de la comisión por la puerta del ORM; solo Gerencia y administración leen, y nadie escribe a mano."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestPermisosDeLaMedicion(MedicionCase):

    def setUp(self):
        super().setUp()
        self.cifras(comision=5.0, reparto=50.0)
        self.partner, _c, _l, self.caso = self.caso_nuevo('Permisos', '61000001')
        self.orden = self.pedido(self.partner, 100.0)
        self.factura(self.partner, 100.0, cobro=dia(1), orden=self.orden, vendedora=self.vendedora2)
        self.venta = self.Atribucion.sudo().search([])

    def test_gerencia_y_administracion_leen_y_nadie_escribe(self):
        for usuario in (self.gerente, self.admin):
            self.assertEqual(self.Atribucion.with_user(usuario).search([]), self.venta)
            self.assertTrue(self.Libro.with_user(usuario).search([]))
            self.assertTrue(self.Reglas.with_user(usuario).search([]))
            with self.assertRaises(AccessError):
                self.venta.with_user(usuario).write({'neto_centavos': 1})
            with self.assertRaises(UserError):   # el libro lo frena antes que el permiso
                self.Libro.with_user(usuario).search([]).write({'centavos': 1})
            with self.assertRaises(AccessError):
                self.Atribucion.with_user(usuario).create({'caso_id': self.caso.id})
            with self.assertRaises(UserError):   # no se borra, con ningún permiso
                self.venta.with_user(usuario).unlink()

    def test_la_persona_los_agentes_y_las_vendedoras_no_leen_nada_por_el_orm(self):
        for usuario in (self.persona, self.agente, self.vendedora, self.vendedora2, self.caja, self.interno):
            for modelo in (self.Atribucion, self.Libro, self.Reglas):
                with self.assertRaises(AccessError, msg=f'{usuario.name} / {modelo._name}'):
                    modelo.with_user(usuario).search([])

    def test_los_datos_de_la_orden_no_los_lee_la_vendedora(self):
        orden = self.orden.with_user(self.vendedora)
        for campo in ('dcasa_za_atribuida_caso_id', 'dcasa_za_codigo', 'dcasa_za_canal_de_compra'):
            with self.assertRaises(AccessError, msg=campo):
                orden.read([campo])
        gerencia = self.orden.with_user(self.gerente)
        self.assertEqual(gerencia.dcasa_za_atribuida_caso_id, self.caso)
        self.assertEqual(gerencia.dcasa_za_canal_de_compra, 'tienda')

    def test_nadie_escribe_a_mano_los_datos_de_la_orden(self):
        for usuario in (self.persona, self.gerente, self.admin):
            with self.assertRaises(UserError):
                self.orden.with_user(usuario).write({'dcasa_za_canal_de_compra': 'chat'})
            with self.assertRaises(UserError):
                self.orden.with_user(usuario).write({'dcasa_za_atribuida_caso_id': self.caso.id})

    def test_las_cifras_solo_las_guarda_gerencia_y_el_libro_de_pagos_tambien(self):
        with self.assertRaises(AccessError):
            self.Reglas.with_user(self.persona).create({'comision_pct': 99.0})
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.persona).za_registrar_pago(self.persona.id, 1.0, 'me pago yo')

    def test_el_esfuerzo_y_las_cifras_de_otra_persona_no_se_ven_en_za_mis_resultados(self):
        otra = self.Caso.with_user(self.persona2).za_mis_resultados()
        self.assertEqual((otra['estrellas']['vendido']['monto'], otra['comision']['pendiente']), (0.0, 0.0))


@tagged('post_install', '-at_install')
class TestElEnlaceDeLaZona(HttpCase, MedicionCase):

    def test_el_enlace_lleva_a_la_tienda_y_no_dice_si_el_codigo_existe(self):
        _p, _c, _l, caso = self.caso_nuevo('Enlace Web', '61000002')
        codigo = self.Caso.with_user(self.persona).za_enlace(caso.id)['codigo']
        for texto in (codigo, 'ZAXXXXXXX', 'cualquier-cosa'):
            respuesta = self.url_open(f'/z/{texto}', allow_redirects=False)
            self.assertIn(respuesta.status_code, (301, 302, 303))
            self.assertTrue(respuesta.headers['Location'].endswith('/shop'), respuesta.headers['Location'])
