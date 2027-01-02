"""Lo que está en cero, en un navegador de verdad (dueño, 2027-01-02): en la tienda dice «Agotado» y no hay botón de
compra; lo que sí hay se compra igual que siempre, sin decir cuántas quedan; y Gerencia lo ve en el Inicio para decidir.
Con ``ZA_CAPTURAS_DIR`` deja las capturas."""
from odoo import Command
from odoo.addons.dcasa_catalogo.tests.existencias import con_existencias
from odoo.addons.dcasa_zona_ataque.tests.test_resultados_navegador import con_pantalla
from odoo.tests import HttpCase, tagged

from .comun import crear_usuario

ESPERAR = """
    const esperar = async (fn, que, intentos = 200) => {
        for (let i = 0; i < intentos; i++) {
            const r = fn();
            if (r) { return r; }
            await new Promise((ok) => setTimeout(ok, 100));
        }
        throw new Error('No apareció: ' + que);
    };
    const seVe = (el) => !!el && el.getClientRects().length > 0;
"""
PANTALLAS = (('celular', 390, 844, True), ('computadora', 1440, 900, False))


@tagged('post_install', '-at_install')
class TestCeroEnElNavegador(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True, 'list_price': 120.0,
                'allow_out_of_stock_order': True, 'taxes_id': [Command.clear()]}
        cls.agotada = cls.env['product.template'].create({**base, 'name': 'MESA DE PRUEBA EN CERO'})
        cls.hay = con_existencias(cls.env['product.template'].create({**base, 'name': 'MESA DE PRUEBA QUE SÍ HAY'}), 12)

    def test_en_la_tienda_lo_agotado_no_tiene_boton(self):
        for nombre, ancho, alto, movil in PANTALLAS:
            with self.subTest(pantalla=nombre), con_pantalla(f'cero_tienda_{nombre}', ancho, alto, movil=movil):
                self.browser_js(self.agotada.website_url, """(async () => {""" + ESPERAR + """
                    await esperar(() => document.querySelector('#o_wsale_cta_wrapper.out_of_stock'), 'sin botón');
                    if (seVe(document.querySelector('#add_to_cart'))) { throw new Error('Se puede comprar'); }
                    const ficha = document.querySelector('#product_details').innerText;
                    if (!/agotado/i.test(ficha)) { throw new Error('No dice «Agotado»: ' + ficha); }
                    if (/stock|notified/i.test(ficha)) { throw new Error('Letrero en inglés: ' + ficha); }
                    console.log('test successful');
                })();""", login=None, timeout=90)

    def test_lo_que_si_hay_se_compra_y_no_dice_cuantas_quedan(self):
        with con_pantalla('cero_tienda_si_hay', 390, 844, movil=True):
            self.browser_js(self.hay.website_url, """(async () => {""" + ESPERAR + """
                await esperar(() => document.querySelector('input[name="add_qty"]')?.dataset.max, 'el tope');
                if (!seVe(document.querySelector('#add_to_cart'))) { throw new Error('Falta el botón'); }
                if (/\\b12\\b/.test(document.querySelector('#product_details').innerText)) {
                    throw new Error('Dice cuántas quedan');
                }
                console.log('test successful');
            })();""", login=None, timeout=90)

    def test_gerencia_la_ve_en_el_inicio_y_decide(self):
        gerencia = crear_usuario(self.env, 'cero_nav_gerencia', 'dcasa_base.group_gerencia')
        vendedora = crear_usuario(self.env, 'cero_nav_vendedora', 'dcasa_base.group_vendedora')
        vendedora.name = 'Vendedora de Prueba'
        cliente = self.env['res.partner'].create({'name': 'CLIENTE DE PRUEBA', 'phone': '+507 6000-0177',
                                                 'email': 'cero@example.com'})
        for nombre, ancho, alto, movil in PANTALLAS:
            orden = self.env['sale.order'].create({
                'partner_id': cliente.id, 'user_id': vendedora.id,
                'order_line': [Command.create({'product_id': self.agotada.product_variant_id.id})]})
            orden.with_user(vendedora).action_dcasa_permiso_apartado()
            with self.subTest(pantalla=nombre), con_pantalla(f'cero_inicio_{nombre}', ancho, alto, movil=movil):
                self.browser_js('/odoo/action-dcasa_interfaz.action_dcasa_inicio', """(async () => {""" + ESPERAR + """
                    const ficha = await esperar(() => document.querySelector('.o_dcasa_vxp_ficha'), 'la ficha');
                    const texto = ficha.textContent.replace(/\\s+/g, ' ');
                    for (const dato of ['MESA DE PRUEBA EN CERO', '0 en bodega', 'Nadie lo tiene apartado']) {
                        if (!texto.includes(dato)) { throw new Error('No dice: ' + dato + ' · ' + texto); }
                    }
                    if (texto.includes('Está apartado para')) { throw new Error('Nadie lo apartó: ' + texto); }
                    ficha.scrollIntoView({block: 'center'});
                    await new Promise((ok) => setTimeout(ok, 500));
                    console.log('test successful');
                })();""", login=gerencia.login, timeout=90)
            self.env['dcasa.permiso.venta'].with_user(gerencia).inicio_permitir(
                self.env['dcasa.permiso.venta'].search([('order_id', '=', orden.id)]).id)
            self.assertEqual(orden.state, 'sale')
