from odoo import api, fields, models
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.exceptions import UserError

from ..models import reglas as R
from ..models.premios import nombre_del_descuento

PASOS = [
    ('que', '¿Qué vas a regalar?'),
    ('cual', 'El premio'),
    ('puntos', 'Los puntos'),
    ('detalles', 'Detalles'),
]


class DcasaPremioWizard(models.TransientModel):
    """«Nuevo premio», guiado: una pregunta a la vez y en palabras sencillas (pedido de la dueña, 2026-12-03).

    1. ¿Qué vas a regalar? Un producto de la tienda o un descuento en su compra.
    2. Cuál producto (el nombre, la foto y el costo se llenan solos) o de cuántos dólares es el descuento.
    3. Cuántos puntos pide: se SUGIEREN con la regla de puntos.json (canje.puntosPorDolar) y se pueden cambiar; la
       pantalla explica cuánto tiene que comprar el cliente para ganarlos y avisa si valen menos de lo que el premio
       le cuesta a D'CASA (avisa, no frena).
    4. Detalles, si hacen falta: pocas unidades, una línea para el cliente, otra foto.

    Solo Gerencia (el CSV limita el asistente a ``sales_team.group_sale_manager``) y el premio se crea con los
    permisos de quien lo arma, sin ``sudo``. Ninguna cifra de puntos vive aquí.
    """

    _name = 'dcasa.premio.wizard'
    _description = 'Nuevo premio (guiado)'

    paso = fields.Selection(PASOS, required=True, default='que')
    tipo = fields.Selection([('producto', 'Un producto de la tienda'), ('descuento', 'Un descuento en su compra')],
                            string='Qué regalas')
    product_id = fields.Many2one('product.product', string='Producto', domain="[('sale_ok', '=', True)]")
    cantidad = fields.Integer(string='Cuántas unidades', default=1)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    descuento = fields.Monetary(string='Dólares de descuento')
    precio_tienda = fields.Monetary(
        string='En la tienda cuesta', compute='_compute_del_producto',
        help='Lo que pagaría el cliente por esas unidades, con el ITBMS del producto.')
    valor = fields.Monetary(string='Lo que vale para el cliente', compute='_compute_valor')
    costo = fields.Monetary(
        string='Lo que le cuesta a D’CASA', compute='_compute_costo', store=True, readonly=False,
        help='Sale del costo del producto (o del descuento, que cuesta lo que descuenta). Corrígelo si no es ese.')
    sin_costo = fields.Boolean(compute='_compute_sin_costo')
    name = fields.Char(string='Nombre del premio', compute='_compute_name', store=True, readonly=False)
    image_512 = fields.Image(string='Foto', max_width=512, max_height=512, compute='_compute_image_512', store=True,
                             readonly=False)
    puntos_sugeridos = fields.Integer(compute='_compute_puntos_sugeridos')
    puntos = fields.Integer(string='Puntos que pide', compute='_compute_puntos', store=True, readonly=False)
    explicacion = fields.Char(compute='_compute_ayudas')
    aviso_costo = fields.Char(compute='_compute_ayudas')
    aviso_minimo = fields.Char(compute='_compute_ayudas')
    equivalencia = fields.Char(compute='_compute_equivalencia')
    descripcion = fields.Char(string='Una línea para el cliente', compute='_compute_descripcion', store=True,
                              readonly=False)
    stock_limitado = fields.Boolean(string='Hay pocas unidades')
    stock = fields.Integer(string='Cuántas hay')

    # ------------------------------------------------------------------------
    # Lo que se llena solo
    # ------------------------------------------------------------------------

    @api.depends('product_id', 'cantidad')
    def _compute_del_producto(self):
        for asistente in self:
            producto = asistente.product_id
            cantidad = max(1, asistente.cantidad or 1)
            if not producto:
                asistente.precio_tienda = 0.0
                continue
            # Lo que pagaría en la tienda: el precio de venta con sus impuestos (el ITBMS se suma al precio).
            impuestos = producto.sudo().taxes_id._filter_taxes_by_company(self.env.company)
            if impuestos:
                total = impuestos.compute_all(producto.lst_price, currency=asistente.currency_id, quantity=cantidad,
                                              product=producto)['total_included']
            else:
                total = producto.lst_price * cantidad
            asistente.precio_tienda = total

    @api.depends('tipo', 'precio_tienda', 'descuento')
    def _compute_valor(self):
        for asistente in self:
            asistente.valor = asistente.precio_tienda if asistente.tipo == 'producto' else asistente.descuento

    @api.depends('tipo', 'product_id', 'cantidad', 'descuento')
    def _compute_costo(self):
        for asistente in self:
            if asistente.tipo == 'producto':
                asistente.costo = asistente.product_id.standard_price * max(1, asistente.cantidad or 1)
            else:
                asistente.costo = asistente.descuento   # un descuento le cuesta a D'CASA lo que descuenta

    @api.depends('tipo', 'product_id', 'costo')
    def _compute_sin_costo(self):
        for asistente in self:
            asistente.sin_costo = bool(asistente.tipo == 'producto' and asistente.product_id and not asistente.costo)

    @api.depends('tipo', 'product_id', 'cantidad', 'descuento')
    def _compute_name(self):
        for asistente in self:
            if asistente.tipo == 'producto':
                producto = asistente.product_id
                nombre = nombre_para_cliente(producto.with_context(display_default_code=False).display_name or '') \
                    if producto else False
                cantidad = max(1, asistente.cantidad or 1)
                asistente.name = f'{cantidad} × {nombre}' if nombre and cantidad > 1 else nombre
            elif asistente.descuento > 0:
                asistente.name = nombre_del_descuento(R.a_centavos(asistente.descuento))
            else:
                asistente.name = False

    @api.depends('tipo', 'product_id')
    def _compute_image_512(self):
        for asistente in self:
            asistente.image_512 = asistente.product_id.image_512 if asistente.tipo == 'producto' else False

    @api.depends('tipo')
    def _compute_descripcion(self):
        # Lo que lee el socio debajo de un descuento: el mismo texto de los descuentos de arranque (premios_data.xml).
        for asistente in self:
            asistente.descripcion = self.env._('Se aplica en tu próxima compra.') \
                if asistente.tipo == 'descuento' else False

    @api.depends('valor')
    def _compute_puntos_sugeridos(self):
        Premio = self.env['dcasa.premio']
        reglas = R.cargar_reglas()
        for asistente in self:
            asistente.puntos_sugeridos = Premio._puntos_sugeridos(R.a_centavos(asistente.valor), reglas)

    @api.depends('valor')
    def _compute_puntos(self):
        # Sugerencia: cambia sola cuando cambia lo que vale el premio; quien arma el premio la puede pisar.
        for asistente in self:
            asistente.puntos = asistente.puntos_sugeridos

    @api.depends('puntos', 'costo', 'tipo')
    def _compute_ayudas(self):
        Premio = self.env['dcasa.premio']
        reglas = R.cargar_reglas()
        for asistente in self:
            asistente.explicacion = Premio._texto_explicacion(asistente.puntos, reglas)
            asistente.aviso_costo = Premio._texto_aviso_costo(asistente.puntos, R.a_centavos(asistente.costo), reglas)
            asistente.aviso_minimo = Premio._texto_aviso_minimo(asistente.tipo, asistente.puntos, reglas)

    @api.depends('tipo')
    def _compute_equivalencia(self):
        """«N puntos = $1 al canjear», con la cifra de puntos.json (nunca escrita aquí)."""
        try:
            por_dolar = R.puntos_por_dolar_al_canjear(R.cargar_reglas())
            texto = self.env._('La regla del programa: %s puntos = $1 al canjear.', R.como_puntos(por_dolar))
        except R.FaltaConfigurar:
            texto = False
        for asistente in self:
            asistente.equivalencia = texto

    # ------------------------------------------------------------------------
    # Los pasos
    # ------------------------------------------------------------------------

    def _seguir(self, paso=None):
        """Vuelve a abrir este mismo asistente en ``paso`` (los datos ya puestos se quedan)."""
        self.ensure_one()
        if paso:
            self.paso = paso
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Nuevo premio'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_elegir_producto(self):
        self.ensure_one()
        self.tipo = 'producto'
        return self._seguir('cual')

    def action_elegir_descuento(self):
        self.ensure_one()
        self.tipo = 'descuento'
        return self._seguir('cual')

    def _revisar_el_premio(self):
        """Lo que hace falta para pasar del paso «cuál»: el producto o los dólares."""
        self.ensure_one()
        if self.tipo == 'producto':
            if not self.product_id:
                raise UserError(self.env._('Elige el producto que vas a regalar.'))
            if self.cantidad < 1:
                raise UserError(self.env._('Un premio entrega al menos una unidad.'))
        elif self.tipo == 'descuento':
            if self.descuento <= 0:
                raise UserError(self.env._('Escribe de cuántos dólares es el descuento.'))
        else:
            raise UserError(self.env._('Primero dinos qué vas a regalar: un producto o un descuento.'))

    def action_siguiente(self):
        self.ensure_one()
        self._revisar_el_premio()
        return self._seguir('puntos')

    def action_detalles(self):
        self.ensure_one()
        self._revisar_el_premio()
        return self._seguir('detalles')

    def action_atras(self):
        self.ensure_one()
        anterior = {'cual': 'que', 'puntos': 'cual', 'detalles': 'puntos'}.get(self.paso, 'que')
        return self._seguir(anterior)

    def action_crear(self):
        """Crea el premio y cierra. Avisa lo del costo en la pantalla, pero no frena: regalar por debajo del costo
        puede ser una promoción a propósito. Lo que sí frena es un premio que nadie podría pedir."""
        self.ensure_one()
        self._revisar_el_premio()
        if self.puntos <= 0:
            raise UserError(self.env._('Escribe cuántos puntos pide el premio (más de cero).'))
        if not (self.name or '').strip():
            raise UserError(self.env._('Ponle un nombre al premio: es lo que lee el cliente.'))
        if self.aviso_minimo:
            raise UserError(self.aviso_minimo)
        if self.stock_limitado and self.stock < 1:
            raise UserError(self.env._('Si hay pocas unidades, escribe cuántas hay (al menos una).'))
        Premio = self.env['dcasa.premio']
        ultimo = Premio.with_context(active_test=False).search(
            [('libre', '=', False), ('para_vendedores', '=', False)], order='sequence desc', limit=1)
        premio = Premio.create({
            'name': self.name.strip(),
            'tipo': self.tipo,
            'puntos': self.puntos,
            'valor': self.valor,
            'costo': self.costo,
            'descripcion': (self.descripcion or '').strip() or False,
            'stock_limitado': self.stock_limitado,
            'stock': self.stock if self.stock_limitado else 0,
            'image_512': self.image_512,
            'product_id': self.product_id.id if self.tipo == 'producto' else False,
            'cantidad': max(1, self.cantidad) if self.tipo == 'producto' else 1,
            'sequence': (ultimo.sequence or 0) + 1,   # al final: Gerencia lo sube arrastrando
        })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': self.env._('Premio creado'),
                'message': self.env._('«%s» ya está en el catálogo de los socios.', premio.name),
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
