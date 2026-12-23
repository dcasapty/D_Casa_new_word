"""Quién ve la cuenta por chofer y lo que se le debe, y que el chofer nunca ve su saldo (la dueña, 2026-12-11).

El chofer entra a ``/choferes`` con su celular y un PIN: no es usuario de Odoo. Aquí se prueba que, aunque tenga una
deuda por pagar y un contacto ligado, ni sus pantallas ni el RPC de Odoo le dejan ver el monto, la deuda o el reporte;
que las vendedoras, Bodega, la persona de la Zona y un portal tampoco; que Gerencia y contabilidad sí; y que la ficha
del chofer no se abrió a nadie más por ligar el contacto. Datos inventados.
"""
import re

from odoo.addons.dcasa_choferes.tests.common import PIN
from odoo.addons.dcasa_guia.models import guia as G
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

from .common import FLETE, CuentasComun

LISTA = '/choferes/entregas'
LEEN = ('contadora', 'ger')
NO_LEEN = ('vend', 'vend_solo_suyo', 'bodeguero', 'zona', 'sin_rol', 'portal')


@tagged('post_install', '-at_install')
class TestQuienVeLaCuenta(CuentasComun):

    def test_gerencia_y_contabilidad_leen_la_cuenta_y_la_deuda(self):
        _p, deuda, _e = self.envio(self.luis)
        for nombre in LEEN:
            usuario = getattr(self, nombre)
            with self.subTest(nombre):
                fila = self.Cuenta.with_user(usuario).search([('envio_id', '=', deuda.id)])
                self.assertEqual((fila.monto, fila.chofer_id), (FLETE, self.luis))
                self.assertEqual(self.PorPagar.with_user(usuario).search([('id', '=', deuda.id)]), deuda)

    def test_nadie_mas_lee_la_cuenta_ni_la_deuda(self):
        _p, deuda, _e = self.envio(self.luis)
        publico = self.env.ref('base.public_user')
        for usuario in [getattr(self, nombre) for nombre in NO_LEEN] + [publico]:
            with self.subTest(usuario.login):
                with self.assertRaises(AccessError):
                    self.Cuenta.with_user(usuario).search([])
                with self.assertRaises(AccessError):
                    self.Cuenta.with_user(usuario).browse(deuda.id).monto  # noqa: B018
                with self.assertRaises(AccessError):
                    self.PorPagar.with_user(usuario).search([])
                with self.assertRaises(AccessError):
                    self.env['dcasa.envio.por.pagar.pago'].with_user(usuario).create({'registro_id': deuda.id})

    def test_ni_gerencia_ni_contabilidad_escriben_la_cuenta(self):
        """Es una vista: se lee y nada más."""
        _p, deuda, _e = self.envio(self.luis)
        fila = self.Cuenta.search([('envio_id', '=', deuda.id)])
        for usuario in (self.contadora, self.ger):
            with self.subTest(usuario.login):
                for operacion in ('write', 'create', 'unlink'):
                    self.assertFalse(self.Cuenta.with_user(usuario).has_access(operacion), operacion)
                with self.assertRaises(AccessError):
                    fila.with_user(usuario).write({'monto': 1})

    def test_la_ficha_del_chofer_no_se_abrio_a_contabilidad(self):
        """Ligar el contacto no le da a contabilidad la ficha (celular, PIN): lo ve en la cuenta por su nombre."""
        self.assertFalse(self.env['dcasa.chofer'].with_user(self.contadora).has_access('read'))
        self.assertTrue(self.env['dcasa.chofer'].with_user(self.ger).has_access('write'))

    def test_el_contacto_de_pago_lo_liga_gerencia_y_queda_en_el_rastro(self):
        chofer = self.mario.with_user(self.ger)
        chofer.contacto_pago_id = self.contacto_mario
        self.assertEqual(self.mario.contacto_pago_id, self.contacto_mario)
        self.assertTrue(self.env['dcasa.chofer']._fields['contacto_pago_id'].tracking,
                        'quién y cuándo lo ligó queda en el rastro de la ficha')
        for usuario in (self.zona, self.contadora, self.vend, self.bodeguero):
            with self.subTest(usuario.login), self.assertRaises(AccessError):
                self.mario.with_user(usuario).write({'contacto_pago_id': self.contacto_luis.id})
        self.assertEqual(self.mario.contacto_pago_id, self.contacto_mario)

    def test_ligar_el_contacto_no_cambia_lo_que_se_paga_ni_la_deuda(self):
        _p, deuda, _e = self.envio(self.mario)
        antes = (deuda.monto, deuda.estado, deuda.chofer_id)
        self.mario.contacto_pago_id = self.contacto_mario
        self.assertEqual((deuda.monto, deuda.estado, deuda.chofer_id), antes)
        self.assertEqual(self.ventana(deuda).chofer_id, self.contacto_mario)


@tagged('post_install', '-at_install')
class TestMenusYGuiaDeLaCuenta(CuentasComun):

    def menus_de(self, usuario):
        menus = self.env['ir.ui.menu'].with_user(usuario).load_menus(False)
        return {m['xmlid'] for m in menus.values() if isinstance(m, dict) and m.get('xmlid')}

    def test_el_menu_lo_ven_los_mismos_que_pagan_al_chofer(self):
        cuenta, por_pagar = 'dcasa_choferes_cuentas.menu_envios_cuenta_chofer', 'dcasa_envios.menu_envios_por_pagar'
        for nombre in LEEN:
            with self.subTest(nombre):
                menus = self.menus_de(getattr(self, nombre))
                self.assertIn(cuenta, menus)
                self.assertIn(por_pagar, menus)
        for nombre in ('vend', 'vend_solo_suyo', 'bodeguero', 'zona', 'sin_rol'):
            with self.subTest(nombre):
                self.assertNotIn(cuenta, self.menus_de(getattr(self, nombre)))

    def test_las_pantallas_cargan_para_contabilidad(self):
        for modelo, tipo in (('dcasa.chofer.cuenta', 'list'), ('dcasa.chofer.cuenta', 'form'),
                             ('dcasa.chofer.cuenta', 'search'), ('dcasa.envio.por.pagar.pago', 'form')):
            with self.subTest(modelo=modelo, tipo=tipo):
                vista = self.env[modelo].with_user(self.contadora).get_view(view_type=tipo)
                self.assertIn('<' + tipo, vista['arch'])
        pago = self.env['dcasa.envio.por.pagar.pago'].with_user(self.contadora).get_view(view_type='form')['arch']
        self.assertIn('chofer_aviso', pago)
        ficha = self.env['dcasa.chofer'].with_user(self.ger).get_view(view_type='form')['arch']
        self.assertIn('contacto_pago_id', ficha)

    def test_la_accion_agrupa_por_chofer_y_su_filtro_existe(self):
        accion = self.env.ref('dcasa_choferes_cuentas.accion_chofer_cuenta')
        self.assertIn('search_default_por_chofer', accion.context)
        buscar = self.env['dcasa.chofer.cuenta'].with_user(self.contadora).get_view(view_type='search')['arch']
        for filtro in ('por_chofer', 'por_pagar', 'pagados', 'fecha_viaje', 'fecha_pago'):
            self.assertIn(f'name="{filtro}"', buscar)

    def test_la_guia_explica_la_cuenta_y_el_contacto_sin_montos_ni_fechas(self):
        tareas = {t['id']: t for t in G.cargar_catalogo()['tareas']}
        self.assertEqual(tareas['choferes-cuenta-por-chofer']['destino'],
                         {'menu': 'dcasa_choferes_cuentas.menu_envios_cuenta_chofer'})
        self.assertEqual(tareas['choferes-contacto-de-pago']['destino'],
                         {'menu': 'dcasa_choferes.menu_envios_choferes'})
        for clave in ('choferes-cuenta-por-chofer', 'choferes-contacto-de-pago'):
            texto = ' '.join((tareas[clave]['titulo'], tareas[clave]['logras'], tareas[clave].get('nota', '')))
            self.assertNotIn('$', texto)
            self.assertIsNone(re.search(r'\d', texto), 'ni montos ni fechas en la Guía')
        if 'dcasa.guia' not in self.env:
            self.skipTest('dcasa_guia no está instalado en esta base')
        Guia = self.env['dcasa.guia']
        self.assertIn('choferes-cuenta-por-chofer',
                      {t['id'] for t in Guia.with_user(self.contadora).buscar('cuenta por chofer')})
        self.assertNotIn('choferes-cuenta-por-chofer',
                         {t['id'] for t in Guia.with_user(self.vend).buscar('cuenta por chofer')})
        self.assertNotIn('choferes-contacto-de-pago',
                         {t['id'] for t in Guia.with_user(self.contadora).buscar('contacto para pagarle')},
                         'ligar el contacto es de Gerencia')


@tagged('post_install', '-at_install')
class TestElChoferNoVeSuSaldo(CuentasComun, HttpCase):
    """Desde su teléfono: con una deuda por pagar y su contacto ligado, el chofer no ve ni un monto ni la deuda."""

    def setUp(self):
        super().setUp()
        self.cookies = {}

    def entrar(self, chofer):
        self.opener.cookies.clear()
        token = self.csrf_de(self.url_open('/choferes').text)
        respuesta = self.url_open('/choferes/entrar', data={'csrf_token': token, 'celular': chofer.celular,
                                                            'pin': PIN}, allow_redirects=False)
        self.assertEqual((respuesta.status_code, respuesta.headers['Location']), (303, LISTA))

    def paginas_del_chofer(self, deuda, entrega):
        """Todo lo que el chofer puede abrir: sus cinco pestañas (rediseño del 23 dic 2026: la lista única se partió en
        Disponibles, Mías, Ruta, Historial y Cuenta), el viaje y el PIN."""
        paginas = [self.url_open(ruta, allow_redirects=False) for ruta in (
            '/choferes/disponibles', '/choferes/mias', '/choferes/ruta', '/choferes/historial', '/choferes/cuenta',
            f'/choferes/entrega/{entrega.codigo}', '/choferes/pin')]
        for pagina in paginas:
            self.assertEqual(pagina.status_code, 200, 'las pantallas del chofer sí abren: la prueba mira algo real')
        # El viaje está en «Mías» mientras lo lleva y en «Historial» cuando lo cerró.
        self.assertTrue(entrega.name in paginas[1].text or entrega.name in paginas[3].text)
        return [pagina.text for pagina in paginas]

    def test_sus_pantallas_no_traen_dinero_ni_deuda_ni_su_contacto(self):
        pedido, deuda, entrega = self.envio(self.luis, resultado=None)
        self.entrar(self.luis)
        sentinelas = {
            'el monto': f'{FLETE:.2f}', 'el monto con coma': f'{FLETE:,.2f}', 'la deuda': deuda.name,
            'la venta': pedido.name, 'su contacto de pago': self.contacto_luis.name,
            'envío por pagar': 'por pagar', 'saldo': 'saldo', 'debe': 'Por pagarle',
        }
        for etapa in ('llevando', 'entregado'):
            for texto in self.paginas_del_chofer(deuda, entrega):
                for que, sentinela in sentinelas.items():
                    with self.subTest(etapa=etapa, que=que):
                        self.assertNotIn(sentinela.lower(), texto.lower())
            if etapa == 'llevando':
                entrega._marcar(self.luis, 'entregada')
                self.env.invalidate_all()

    def test_por_rpc_de_odoo_el_chofer_no_llega_a_la_deuda_ni_a_la_cuenta(self):
        _pedido, deuda, entrega = self.envio(self.luis)
        self.entrar(self.luis)
        for modelo, campos in (('dcasa.chofer.cuenta', ['monto', 'monto_pendiente', 'chofer_id']),
                               ('dcasa.envio.por.pagar', ['monto', 'estado', 'name']),
                               ('dcasa.envio.por.pagar.pago', ['monto']),
                               ('dcasa.chofer', ['contacto_pago_id', 'celular'])):
            carga = {'jsonrpc': '2.0', 'method': 'call', 'params': {
                'model': modelo, 'method': 'search_read', 'args': [[]], 'kwargs': {'fields': campos}}}
            with self.subTest(modelo):
                respuesta = self.url_open(f'/web/dataset/call_kw/{modelo}/search_read', json=carga,
                                          allow_redirects=False)
                datos = respuesta.json() if respuesta.headers.get('Content-Type', '').startswith(
                    'application/json') else {'error': respuesta.status_code}
                self.assertIn('error', datos)
                self.assertNotIn('result', datos)
                self.assertNotIn(deuda.name, respuesta.text)
                self.assertNotIn(self.contacto_luis.name, respuesta.text)
        self.assertEqual(entrega.estado, 'entregada')
