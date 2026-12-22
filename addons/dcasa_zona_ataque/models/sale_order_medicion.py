"""Lo que la medición de la Zona de Ataque deja en la venta: por dónde compró y el código del enlace de la Zona.

Los dos campos los escribe SOLO el sistema (el carrito de la página, la atribución o el cierre de la Zona) y los lee
solo la Zona y Gerencia: la vendedora no se entera. Nadie los fabrica a mano, ni por RPC, ni con un ``default_*`` del
contexto: el mismo seguro que usa ``dcasa_base`` para el origen de la venta (una llave interna que por JSON nunca
llega)."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from . import atribucion_reglas as AR
from .reglas import GRUPOS_DE_LA_ZONA

# Un objeto, no ``True``: el contexto que llega por RPC es JSON y nunca puede traerlo.
ESCRIBIR_MEDICION = object()
CLAVE_MEDICION = 'dcasa_za_escribir_medicion'
CAMPOS_DE_MEDICION = ('dcasa_za_codigo', 'dcasa_za_canal_de_compra', 'dcasa_za_atribuida_caso_id', 'dcasa_za_vendio_id')


class SaleOrderMedicion(models.Model):
    _inherit = 'sale.order'

    dcasa_za_codigo = fields.Char(
        'Código del enlace de la Zona', readonly=True, copy=False, index='btree_not_null', groups=GRUPOS_DE_LA_ZONA,
        help='El cliente llegó a la tienda web por un enlace con código de la Zona de Ataque. Solo se guarda un código '
             'que existe: uno inventado no atribuye nada. Lo escribe el sistema, nunca a mano.')
    dcasa_za_atribuida_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Venta atribuida al caso (Zona)', readonly=True, copy=False, index='btree_not_null',
        ondelete='set null', groups=GRUPOS_DE_LA_ZONA,
        help='El dato que deja la medición cuando una venta pagada cae dentro de los 30 días de un caso de la Zona '
             '(tienda, chat o sitio web). Es solo un dato: no es la marca de «la cerró la Zona» '
             '(``dcasa_za_caso_id``, que pone el cierre) ni cambia ninguna comisión, ni la del sitio web.')
    dcasa_za_canal_de_compra = fields.Selection(
        AR.CANALES_DE_COMPRA, 'Cómo compró (Zona)', readonly=True, copy=False, groups=GRUPOS_DE_LA_ZONA,
        help='Por dónde se cerró esta venta que la Zona atribuye: el chat, la tienda física o el sitio web. En el '
             'sitio web la comisión web de siempre no cambia: la Zona queda solo como un dato.')

    dcasa_za_vendio_id = fields.Many2one(
        'res.users', 'La vendió (Zona)', readonly=True, copy=False, ondelete='set null', groups=GRUPOS_DE_LA_ZONA,
        help='Quién de la Zona era la vendedora del pedido antes de que el cierre se lo diera a quien coordina la '
             'entrega: la venta sigue contando para esa persona. Lo escribe el sistema, nunca a mano.')

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        if self.env.context.get(CLAVE_MEDICION) is not ESCRIBIR_MEDICION:
            for campo in CAMPOS_DE_MEDICION:
                valores.pop(campo, None)
        return valores

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get(CLAVE_MEDICION) is not ESCRIBIR_MEDICION:
            vals_list = [{k: v for k, v in vals.items() if k not in CAMPOS_DE_MEDICION} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if any(campo in vals for campo in CAMPOS_DE_MEDICION) and self.env.context.get(CLAVE_MEDICION) \
                is not ESCRIBIR_MEDICION:
            raise UserError(self.env._(
                'Cómo compró el cliente y el código del enlace de la Zona los pone el sistema: no se cambian a mano.'))
        return super().write(vals)

    def _za_escribir_medicion(self, **valores):
        """Único camino para escribir esos campos (solo código del sistema)."""
        pendientes = self.filtered(lambda o: any(
            (o[campo].id if o._fields[campo].type == 'many2one' else o[campo]) != valor
            for campo, valor in valores.items()))
        if pendientes:
            pendientes.sudo().with_context(**{CLAVE_MEDICION: ESCRIBIR_MEDICION}).write(valores)
        return pendientes
