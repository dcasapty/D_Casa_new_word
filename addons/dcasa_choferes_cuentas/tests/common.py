"""Lo común de las pruebas de «Cuentas por chofer»: los choferes y los pedidos de «Mis entregas» (``ChoferesComun``) más
la cuenta, el diario y el chofer de siempre de los envíos por pagar. Todo inventado."""
from odoo.addons.dcasa_choferes.tests.common import ChoferesComun
from odoo.tests import new_test_user

FLETE = 50.0   # el precio de cada renglón del pedido de prueba (``BodegaCommon.venta``): el envío vale esto


class CuentasComun(ChoferesComun):
    """Choferes (Luis con su contacto de pago ligado, Mario sin él), contabilidad, y los tres ajustes de los envíos por
    pagar puestos. Un envío por pagar nace como en producción: el pedido con su línea de flete se factura y se cobra,
    Bodega valida la salida, y la deuda aparece sola."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.contadora = new_test_user(cls.env, login='cont_cuentas', name='Contadora Cuentas',
                                      groups='base.group_user,account.group_account_user')
        Partner = cls.env['res.partner']
        cls.contacto_luis = Partner.create({'name': 'Contacto de Luis Inventado'})
        cls.contacto_mario = Partner.create({'name': 'Contacto de Mario Inventado'})
        cls.de_siempre = Partner.create({'name': 'Chofer de Siempre Inventado'})
        cls.otro_contacto = Partner.create({'name': 'Otro Contacto Inventado'})
        cls.luis.contacto_pago_id = cls.contacto_luis
        cls.cuenta = cls.env['account.account'].create({
            'code': 'ZZ2199', 'name': 'Envíos por pagar al chofer (prueba)', 'account_type': 'liability_current'})
        cls.diario = cls.env['account.journal'].search(
            [('type', '=', 'cash'), ('company_id', '=', cls.env.company.id)], limit=1)
        cls.env.company._dcasa_envio_por_pagar_poner(cls.cuenta, cls.de_siempre, cls.diario)
        cls.PorPagar = cls.env['dcasa.envio.por.pagar']
        cls.Cuenta = cls.env['dcasa.chofer.cuenta']

    # -- armar el caso ------------------------------------------------------------------------------------------

    def despachar(self, salida):
        """Bodega valida la salida (como lo hace su panel: toda la cantidad, sin entrega pendiente)."""
        salida = salida.with_user(self.bodeguero)
        salida.action_assign()
        for movimiento in salida.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
        salida.move_ids.picked = True
        salida.with_context(skip_backorder=True).button_validate()
        self.assertEqual(salida.state, 'done')
        return salida.with_user(self.env.user)

    def envio(self, chofer=None, resultado='entregada', nota=''):
        """Un pedido con envío (la línea de flete, que va a los envíos por pagar). Con ``chofer``: el chofer lo toma
        antes de que Bodega valide la salida (así pasa de verdad: sale de bodega y va en camino) y, si se dice
        ``resultado``, lo marca al final. Sin chofer: Bodega despacha sin chofer. Devuelve ``(pedido, deuda,
        entrega)``."""
        pedido, salida = self.venta(self.cliente_envio, [(self.cama, 1), (self.flete, 1)])
        entrega = self.Entrega
        if chofer:
            entrega = self.disponible(salida)
            entrega._tomar(chofer)
        self.despachar(salida)
        deuda = self.PorPagar.search([('orden_id', '=', pedido.id)])
        self.assertEqual(len(deuda), 1, 'al validar la salida nace la deuda con el chofer')
        self.assertEqual(deuda.monto, FLETE)
        if chofer and resultado:
            entrega._marcar(chofer, resultado, nota)
        return pedido, deuda, entrega

    def ventana(self, deuda, usuario=None):
        """«Pagar al chofer» como la abre contabilidad: la acción de la lista y la ventana que trae."""
        usuario = usuario or self.contadora
        accion = deuda.with_user(usuario).action_abrir_pago()
        self.assertEqual((accion['res_model'], accion['target']), ('dcasa.envio.por.pagar.pago', 'new'))
        return self.env['dcasa.envio.por.pagar.pago'].with_user(usuario).with_context(**accion['context']).create({})
