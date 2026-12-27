"""«Sí entró» con lo apartado, en un navegador de verdad (celular y computadora): el aviso trae su botón en el mismo
pago; a Gerencia le abre la ficha y, al decir «Sí, véndela», el pago se valida solo; a Caja le deja la venta esperando.
Con ``ZA_CAPTURAS_DIR`` deja las fotos."""
from odoo.tests import tagged
from odoo.tools import mute_logger

from .test_comprobante_navegador import BandejaCase
from .test_resultados_navegador import con_pantalla

INICIO = '/odoo/action-dcasa_interfaz.action_dcasa_inicio'
HASTA_EL_AVISO = """
const fila = () => [...document.querySelectorAll('.o_dcasa_pago')].find((f) => f.textContent.includes('__CLIENTE__'));
await esperar(fila, 'el pago por validar');
fila().scrollIntoView({ block: 'center' });
fila().querySelector('.o_dcasa_pago_si').click();
(await esperar(() => fila().querySelector('.o_dcasa_pago_registrar'), 'el botón de registrar')).click();
const boton = await esperar(() => fila().querySelector('.o_dcasa_pago_permiso'), 'el botón del aviso del freno');
const aviso = fila().querySelector('.o_dcasa_error').textContent;
if (!aviso.includes('apartados') || !aviso.includes('COLCHON CIERRE DE PRUEBA')) {
    throw new Error('El aviso no dice qué está apartado: ' + aviso);
}
const caja = boton.getBoundingClientRect();
if (caja.height < 44 || caja.right > window.innerWidth + 1) {
    throw new Error('El botón del aviso es chico o se corta');
}
if (document.documentElement.scrollWidth > window.innerWidth + 1) { throw new Error('Se sale de costado'); }
if (boton.textContent.trim() !== '__BOTON__') { throw new Error('El botón dice: ' + boton.textContent); }
fila().scrollIntoView({ block: 'center' });
await pausa(300);
"""


@tagged('post_install', '-at_install')
class TestSiEntroConLoApartadoEnElNavegador(BandejaCase):

    def setUp(self):
        super().setUp()
        if 'dcasa.permiso.venta' not in self.env:
            self.skipTest('dcasa_existencias no está instalado')
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id,
            'pagos_diario_transferencia_id': self.diario.id})
        almacen = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        clientes = self.env.ref('stock.stock_location_customers')
        salida = self.env['stock.picking'].create({
            'picking_type_id': almacen.out_type_id.id, 'location_id': almacen.lot_stock_id.id,
            'location_dest_id': clientes.id,
            'move_ids': [(0, 0, {'product_id': self.colchon.id, 'product_uom_qty': 2,
                                 'location_id': almacen.lot_stock_id.id, 'location_dest_id': clientes.id})]})
        salida.action_confirm()
        salida.action_assign()

    def por_validar(self, nombre, celular):
        """Una cotización (sin confirmar) con el colchón apartado y su comprobante esperando a Caja."""
        _p, _c, _l, caso = self.caso_de_persona(nombre=nombre, celular=celular)
        orden = self.cotizada(caso, self.colchon)
        self.za.za_enviar(caso.id, 'Hola, ¿pudiste ver el colchón?')
        return orden, self.a_caja(caso, self.del_cliente_con_comprobante(caso), orden, 'yappy')

    def navegar(self, *args, **kw):
        # El aviso con botón es un ``RedirectWarning``: Odoo lo anota como error en su registro (no es un fallo).
        with mute_logger('odoo.http'):
            return super().navegar(*args, **kw)

    def guion(self, cliente, boton, resto):
        return HASTA_EL_AVISO.replace('__CLIENTE__', cliente).replace('__BOTON__', boton) + resto

    def test_gerencia_decide_ahi_mismo_y_el_pago_se_valida_solo(self):
        self.gerencia.name = 'Rogelio Batista'
        for numero, (pantalla, ancho, alto, movil) in enumerate((
                ('permiso_pago_gerencia_celular', 390, 844, True),
                ('permiso_pago_gerencia_computadora', 1440, 900, False))):
            with self.subTest(pantalla=pantalla):
                cliente = f'Tomás Rivera Prueba {numero}'
                orden, comprobante = self.por_validar(cliente, f'6102009{numero}')
                with con_pantalla(pantalla, ancho, alto, movil=movil):
                    self.navegar(self.guion(cliente, 'Decidir ahora', """
                        boton.click();
                        const si = await esperar(() => document.querySelector('.modal button[name="action_permitir"]'),
                                                 'la ficha «¿Vendemos lo apartado?»');
                        const ficha = document.querySelector('.modal .o_dcasa_permiso_ficha').textContent;
                        if (!ficha.includes('COLCHON CIERRE DE PRUEBA')) {
                            throw new Error('La ficha no dice el producto');
                        }
                        si.click();
                        await esperar(() => !document.querySelector('.modal .o_dcasa_permiso_ficha'),
                                      'que cierre la ficha');
                        await esperar(() => !fila(), 'que el pago se valide sin tocar «Sí entró» otra vez');
                        if (!document.querySelector('.o_dcasa_inicio')) { throw new Error('Sigue en el Inicio'); }
                    """), login=self.gerencia.login, ruta=INICIO)
                self.env.invalidate_all()
                self.assertEqual((orden.state, comprobante.estado, comprobante.resuelto_por),
                                 ('sale', 'validado', self.gerencia))
                self.assertEqual(comprobante.pago_id.amount, orden.amount_total)
                permiso = self.env['dcasa.permiso.venta'].search([('order_id', '=', orden.id)])
                self.assertEqual((permiso.estado, permiso.decidio_id), ('permitido', self.gerencia))

    def test_caja_pide_permiso_ahi_mismo_y_no_se_registra_nada(self):
        cliente = 'Ana Lucía Vega Prueba'
        orden, comprobante = self.por_validar(cliente, '61020095')
        with con_pantalla('permiso_pago_caja_celular', 390, 844, movil=True):
            self.navegar(self.guion(cliente, 'Pedir permiso a Gerencia', """
                boton.click();
                await esperar(() => [...document.querySelectorAll('.o_notification')].some(
                    (n) => n.textContent.includes('Gerencia ya lo ve')), 'el aviso de que Gerencia ya lo ve');
                if (!document.querySelector('.o_dcasa_inicio') || !fila()) {
                    throw new Error('El pago sigue ahí, por validar, y la persona sigue en el Inicio');
                }
                if (fila().querySelector('.o_dcasa_pago_permiso')) {
                    throw new Error('Ya lo pidió: el botón se quita');
                }
            """), ruta=INICIO)
        self.env.invalidate_all()
        self.assertEqual((orden.state in ('draft', 'sent'), comprobante.estado, bool(comprobante.pago_id)),
                         (True, 'pendiente', False))
        permiso = self.env['dcasa.permiso.venta'].search([('order_id', '=', orden.id)])
        self.assertEqual((permiso.estado, permiso.solicitante_id), ('esperando', self.caja))
