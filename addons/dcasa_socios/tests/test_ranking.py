"""Socios › Reportes › Socios por puntos (solo Gerencia): la vista de solo lectura ``dcasa.socio.ranking``.

Cada cifra sale del libro y de las compras al abrir la pantalla: el saldo es el mismo que ``dcasa_saldo`` y siempre
Puntos = Ganados − Usados en premios. Las pruebas no usan cifras de puntos.json: comparan contra el libro.
"""
from datetime import timedelta

import pytz

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import tagged

from ..models.dcasa_compra import TZ_PANAMA
from .common import SociosCommon


def fecha_panama(momento):
    """La fecha que era en La Chorrera en ese momento (Odoo lo guarda en UTC)."""
    return pytz.utc.localize(momento).astimezone(TZ_PANAMA).date()


@tagged('post_install', '-at_install')
class TestSociosRanking(SociosCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Usuarios = cls.env['res.users'].with_context(no_reset_password=True)

        def usuario(login, grupo):
            return Usuarios.create({'name': login.replace('_', ' ').title(), 'login': login, 'group_ids': [
                Command.set([cls.env.ref('base.group_user').id, cls.env.ref(grupo).id])]})

        cls.vendedora = usuario('ranking_vendedora', 'dcasa_base.group_vendedora')
        cls.otra = usuario('ranking_otra', 'dcasa_base.group_vendedora')
        cls.caja = usuario('ranking_caja', 'dcasa_base.group_caja')
        cls.gerencia = usuario('ranking_gerencia', 'dcasa_base.group_gerencia')
        cls.Ranking = cls.env['dcasa.socio.ranking']

    def fila(self, partner):
        self.env.invalidate_all()
        return self.Ranking.search([('partner_id', '=', partner.id)])

    def socio(self, nombre, celular):
        """Una ficha de socio nueva, sin un solo asiento (aunque puntos.json diera bienvenida)."""
        partner = self.env['res.partner'].create({
            'name': nombre, 'phone': celular, 'email': f"{nombre.lower().replace(' ', '.')}@example.com"})
        with self.reglas_con(bienvenida__puntos=0):
            partner._dcasa_asegurar_ficha()
        return partner

    def premio(self, nombre, puntos):
        return self.env['dcasa.premio'].create({'name': nombre, 'puntos': max(1, puntos), 'tipo': 'producto'})

    # ------------------------------------------------------------------
    # Las cifras
    # ------------------------------------------------------------------

    def test_el_saldo_es_el_del_libro_con_compras_premios_y_ajustes(self):
        vieja = self.factura(vendedora=self.vendedora).dcasa_compra_ids
        vieja.registrada_en -= timedelta(days=40)
        nueva = self.factura(precio=300.0, vendedora=self.otra).dcasa_compra_ids
        self.assertTrue(vieja.puntos and nueva.puntos, 'las dos compras dan puntos')
        nueva._anular('Se registró mal', 'test')
        ficha = vieja.partner_id
        self.env['dcasa.ajuste.wizard'].create({
            'partner_id': ficha.id, 'puntos': 3, 'motivo': 'Corrección de prueba'}).action_confirmar()
        # Un premio pedido y cancelado devuelve sus puntos; otro sigue pendiente y cuenta como usado.
        cuarto = ficha.dcasa_saldo // 4
        Canje = self.env['dcasa.canje']
        Canje._pedir(ficha, self.premio('Cojín de prueba', cuarto))._cancelar_por_socio()
        pendiente = Canje._pedir(ficha, self.premio('Llavero de prueba', cuarto))

        fila = self.fila(ficha)
        libro = self.movimientos(ficha)
        self.assertTrue(libro.filtered(lambda m: m.tipo == 'reverso' and m.canje_id), 'el premio cancelado volvió')
        self.assertTrue(libro.filtered(lambda m: m.tipo == 'reverso' and m.compra_id), 'la compra anulada se restó')
        self.assertEqual(fila.saldo, ficha.dcasa_saldo)
        self.assertEqual(fila.saldo, sum(libro.mapped('puntos')))
        self.assertEqual(fila.saldo, fila.ganados - fila.canjeados)
        self.assertEqual(fila.canjeados, pendiente.puntos)
        self.assertEqual(fila.ganados, sum(libro.filtered(lambda m: not m.canje_id).mapped('puntos')))
        bienvenida = sum(libro.filtered(lambda m: m.tipo == 'bienvenida').mapped('puntos'))
        self.assertEqual(fila.ganados, bienvenida + vieja.puntos + 3)
        # La compra anulada no cuenta: ni como compra, ni como la última, ni su vendedora.
        self.assertEqual(fila.compras, 1)
        self.assertEqual(fila.ultima_compra, fecha_panama(vieja.registrada_en))
        self.assertEqual(fila.vendedora_id, self.vendedora)
        self.assertEqual(fila.codigo, ficha.dcasa_socio_codigo)
        self.assertEqual(fila.cliente_desde, fecha_panama(ficha.create_date))

    def test_la_ultima_compra_es_la_mas_reciente_que_no_se_anulo(self):
        vieja = self.factura(vendedora=self.vendedora).dcasa_compra_ids
        vieja.registrada_en -= timedelta(days=40)
        nueva = self.factura(vendedora=self.otra).dcasa_compra_ids
        fila = self.fila(vieja.partner_id)
        self.assertEqual((fila.compras, fila.ultima_compra, fila.vendedora_id),
                         (2, fecha_panama(nueva.registrada_en), self.otra))
        nueva._anular('Factura equivocada', 'test')
        fila = self.fila(vieja.partner_id)
        self.assertEqual((fila.compras, fila.ultima_compra, fila.vendedora_id),
                         (1, fecha_panama(vieja.registrada_en), self.vendedora))
        vieja._anular('Factura equivocada', 'test')
        fila = self.fila(vieja.partner_id)
        self.assertEqual((fila.compras, fila.ultima_compra, fila.vendedora_id.id), (0, False, False))
        self.assertEqual(fila.saldo, vieja.partner_id.dcasa_saldo)

    def test_un_socio_sin_movimientos_sale_en_cero(self):
        nuevo = self.socio('Luis Castillo', '6000-0091')
        self.assertFalse(self.movimientos(nuevo))
        fila = self.fila(nuevo)
        self.assertEqual(len(fila), 1)
        self.assertEqual(fila.id, nuevo.id, 'el id de la fila es el de la ficha')
        self.assertEqual((fila.saldo, fila.ganados, fila.canjeados, fila.compras, fila.invitados), (0, 0, 0, 0, 0))
        self.assertFalse(fila.ultima_compra)
        self.assertFalse(fila.vendedora_id)
        self.assertFalse(fila.reclamada)
        self.assertFalse(fila.reclamo_en)
        self.assertEqual(fila.estado, 'activo')
        # Un contacto que no es socio ni tiene puntos no sale.
        contacto = self.env['res.partner'].create({
            'name': 'Solo Contacto', 'phone': '6000-0092', 'email': 'solo.contacto@example.com'})
        self.assertFalse(self.fila(contacto))

    def test_cuenta_reclamada_invitados_y_estado(self):
        aceptado = fields.Datetime.now() - timedelta(days=3)
        self.padrino.write({'dcasa_terminos_aceptados_en': aceptado})
        self.padrino._dcasa_guardar_pin('482915')
        self.cliente.dcasa_referido_por_id = self.padrino
        fila = self.fila(self.padrino)
        self.assertTrue(fila.reclamada)
        self.assertEqual(fila.reclamo_en, fecha_panama(aceptado))
        self.assertEqual(fila.invitados, 1)
        self.padrino.action_dcasa_suspender()
        self.assertEqual(self.fila(self.padrino).estado, 'suspendido')

    def test_ordena_de_mayor_a_menor_y_suma(self):
        socios = self.env['res.partner']
        for i, puntos in enumerate((40, 300, 7)):
            socio = self.socio(f'Socio Orden {i}', f'6000-007{i}')
            self.env['dcasa.movimiento']._asentar(socio, 'ajuste', puntos, 'test', motivo='Saldo de prueba')
            socios |= socio
        dominio = [('partner_id', 'in', socios.ids)]
        self.assertEqual(self.Ranking.search(dominio).mapped('saldo'), [300, 40, 7])
        self.assertEqual(self.Ranking.search(dominio, order='saldo asc').mapped('saldo'), [7, 40, 300])
        # Se agrupa y se suma: lo que la lista de socios no puede, porque el saldo de la ficha no se guarda.
        self.assertEqual(self.Ranking._read_group(dominio, [], ['saldo:sum']), [(347,)])
        self.assertEqual(self.Ranking.search(dominio + [('saldo', '>', 10)]).mapped('saldo'), [300, 40])

    def test_cada_fila_cuadra_con_su_ficha_y_el_total_es_el_pasivo(self):
        self.cliente.dcasa_referido_por_id = self.padrino
        self.factura(vendedora=self.vendedora)  # paga el referido: puntos al padrino y al invitado
        archivado = self.socio('Socio Archivado', '6000-0093')
        self.env['dcasa.movimiento']._asentar(archivado, 'ajuste', 11, 'test', motivo='Saldo de prueba')
        archivado.active = False
        self.assertNotIn(archivado, self.Ranking.search([]).partner_id, 'la papelera no sale si no se pide')
        self.env.invalidate_all()
        filas = self.Ranking.with_context(active_test=False).search([])
        self.assertIn(archivado, filas.partner_id)
        for fila in filas:
            with self.subTest(socio=fila.partner_id.display_name):
                self.assertEqual(fila.saldo, fila.partner_id.dcasa_saldo)
                self.assertEqual(fila.saldo, fila.ganados - fila.canjeados)
        self.assertEqual(sum(filas.mapped('saldo')), sum(self.env['dcasa.movimiento'].search([]).mapped('puntos')))

    # ------------------------------------------------------------------
    # Quién la ve
    # ------------------------------------------------------------------

    def test_solo_gerencia_la_ve_y_nadie_la_escribe(self):
        self.factura(vendedora=self.vendedora)
        fila = self.fila(self.cliente)
        self.assertEqual(self.Ranking.with_user(self.gerencia).search([('id', '=', fila.id)]), fila)
        # Suma las compras de todas: la vendedora (ni la suya) y Caja no la abren.
        for usuario in (self.vendedora, self.caja):
            with self.subTest(usuario.login):
                with self.assertRaises(AccessError):
                    self.Ranking.with_user(usuario).search([])
                with self.assertRaises(AccessError):
                    fila.with_user(usuario).read(['saldo'])
        with self.assertRaises(AccessError):
            self.Ranking.with_user(self.gerencia).create({'partner_id': self.cliente.id, 'saldo': 1})
        with self.assertRaises(AccessError):
            fila.with_user(self.gerencia).write({'saldo': 999})
        with self.assertRaises(AccessError):
            fila.with_user(self.gerencia).unlink()

    def test_ver_ficha_abre_el_contacto_solo_a_gerencia(self):
        self.factura()
        fila = self.fila(self.cliente)
        accion = self.env.ref('dcasa_socios.action_dcasa_ranking_ver_ficha')
        contexto = {'active_model': fila._name, 'active_id': fila.id, 'active_ids': fila.ids}
        resultado = accion.with_user(self.gerencia).with_context(**contexto).run()
        self.assertEqual((resultado['res_model'], resultado['res_id']), ('res.partner', self.cliente.id))
        with self.assertRaises(AccessError):
            accion.with_user(self.vendedora).with_context(**contexto).run()

    def test_las_pantallas_abren_para_gerencia(self):
        self.factura(vendedora=self.vendedora)
        Ranking = self.Ranking.with_user(self.gerencia)
        vistas = Ranking.get_views([(False, 'list'), (False, 'pivot'), (False, 'graph'), (False, 'search')])
        self.assertIn('Ver ficha', vistas['views']['list']['arch'])
        for filtro in ('con_saldo', 'sin_reclamar', 'sin_compras', 'ultima_compra', 'g_vendedora', 'g_alta',
                       'g_estado'):
            self.assertIn(f'name="{filtro}"', vistas['views']['search']['arch'])
        grupos = Ranking._read_group([], ['vendedora_id', 'cliente_desde:month', 'estado'], ['saldo:sum', '__count'])
        self.assertIn(self.vendedora, [vendedora for vendedora, *_resto in grupos])
        menu = self.env.ref('dcasa_socios.menu_dcasa_socios_ranking')
        self.assertEqual(menu.action, self.env.ref('dcasa_socios.action_dcasa_socios_ranking'))
