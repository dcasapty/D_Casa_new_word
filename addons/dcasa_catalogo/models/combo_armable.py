"""Combos cama + colchón que se arman en la venta (pedido de la dueña, 2026-10-22).

Antes había que crear un producto «COMBO …» por cada cama con cada colchón. Ahora la vendedora arma el combo en la
cotización: escoge la cama y el sistema le muestra los colchones de su medida con existencia. Cada pieza sigue siendo
su producto (el inventario baja bien y los reportes por producto no cambian).

Decisión de la dueña sobre el precio (por escrito, 2026-10-22): cada colchón, en cada medida (variante), tiene un
**precio en combo** que pone Gerencia. Si el colchón va en la misma venta junto con una cama de su misma medida, se
cobra a ese precio; si no tiene precio en combo, va a su precio normal (no se inventa ninguno). La cama va a su precio
normal.

Cómo se cumple en el servidor (no solo en la pantalla):

* **Qué es cama o colchón y su medida**: ``product.template.dcasa_tipo_combo`` (sugerido por el nombre) y
  ``product.product.dcasa_medida`` (del atributo «Tamaño» de la variante o, si no lo tiene, del nombre). Gerencia los
  corrige; nadie más (``_puede_cambiar_precios`` de dcasa_base).
* **El emparejamiento sale de lo que hay en la venta** (``reglas.emparejar_combos``): cada colchón con una cama de su
  medida, sin pasarse de las camas que hay (un camarote lleva 2 o 3 colchones: ``dcasa_colchones_por_cama``). Quitar o
  cambiar la cama, o subir los colchones de más, deja al colchón sin combo y vuelve solo a su precio normal.
* **El precio en combo es un precio que autorizó Gerencia, no una rebaja de la vendedora**: entra por
  ``_get_display_price`` (el mismo camino del precio de lista) y es el «precio autorizado» del tope de descuento
  (``_dcasa_precio_autorizado``): la vendedora puede rebajar sobre él hasta su tope, como sobre una tarifa. Escribirlo
  a mano en un colchón sin su cama choca con el tope como cualquier rebaja.
* **Se vuelve a calcular en cada cambio de líneas**: ``_dcasa_recalcular_combos`` corre justo antes de medir el tope
  del pedido (``_dcasa_validar_tope_del_pedido``, que dcasa_base llama al crear, cambiar o quitar líneas) y al
  reordenarlas. Si un colchón entra o sale del combo, su precio se vuelve a calcular (un precio puesto a mano en ese
  colchón se pierde: cambió de combo). Lo ya facturado y las ventas bloqueadas no se tocan.
* **La tienda en línea no arma combos de siempre**: su carrito solo toma el **combo de la campaña** (la dueña,
  2026-12-10: «el carrito cobra el combo de la campaña, no el de siempre»). Ver el punto de abajo y
  ``_dcasa_carrito_con_combo_de_campana``.
* Los combos de siempre (tipo «Combo» de Odoo) siguen igual: sus piezas no entran en este emparejamiento.
* **Los combos son inamovibles** (la dueña, 2026-11-16: «no quiero tocar en absoluto los combos… si aplican una
  promoción u oferta, no contempla los combos que tienen descuento»): la cama y el colchón de un combo **con precio en
  combo** se calculan sin las reglas de la campaña del sitio (``dcasa_combo_sin_campana``, que pone
  ``_dcasa_recalcular_combos``, y la bandera ``COMBO_SIN_CAMPANA`` de website_dcasa); las demás reglas de la tarifa
  siguen. El colchón va a su precio en combo aunque tenga precio de campaña, y la cama a su precio de siempre. Al salir
  del combo, cada pieza vuelve a su precio con campaña (la cama también se recalcula al entrar o salir, si con eso
  cambia su precio). Un colchón sin precio en combo, o con uno que ya no es menor que el normal, no hace combo con
  descuento: él y su cama siguen con la campaña. Cuentan todas las camas que ocupa un colchón (una línea de 2 colchones
  con dos camas en dos líneas son dos combos). Si una línea de varias camas tiene colchón solo para algunas, se parte:
  las camas que van solas pasan a su propia línea y toman la campaña (si no se puede partir, el panel y la línea lo
  avisan). El interruptor «La campaña también rebaja los combos» (apagado) lo deshace.
* **El combo de la campaña** (Oferta de Reyes Magos, 2026-12-09: «sí, haz todas las correcciones»): una cama de la
  campaña puede llevar su propio precio de combo, el total cama + colchón que salió en el anuncio, con la lista de
  colchones que entran (``dcasa_campana_combo_precio`` y ``dcasa_campana_combo_colchon_ids``, en la lista de productos
  de la campaña; solo Gerencia). Mientras la regla de la campaña rige para esa cama en la tarifa de la venta (en la
  fecha del precio de la línea), el colchón de la lista que va con ella se cobra a ``total − precio de campaña de la
  cama``: la cama se queda con su precio de campaña y el par suma justo el total del anuncio. Ese precio lo autorizó
  Gerencia (no es rebaja de la vendedora) y en el papel sale como el combo de siempre. Si el colchón no cae entero en
  camas de la oferta, o el precio no sale menor que el del colchón suelto, no hay combo de campaña y todo sigue como
  antes. Al «Empezar de cero» la campaña, se borra con los precios de campaña.
* **El combo de la campaña en el carrito de la tienda** (2026-12-10, la dueña: «el carrito cobra el combo»): en un
  carrito abierto (borrador de la tienda, sin apartado) la cama de la oferta y un colchón de su lista se cobran igual
  que en la cotización (la cama a su precio de campaña y el colchón a ``total − cama``); el combo de siempre NO entra
  en el carrito. Una cama lleva un colchón: si una línea de colchones no cabe entera en las camas libres de la oferta,
  se parte (los que caben, en el combo; los demás, en su propia línea a su precio: ``_dcasa_partir_colchones_web``).
  Se recalcula en cada cambio del carrito (agregar, cantidad, quitar), al poner al día los precios de la campaña (el
  cron, el checkout y el pago) y en ``_recompute_prices``; nunca sale más caro que las piezas sueltas. Un pedido de la
  tienda que ya no es carrito (apartado, pago pendiente, confirmado) se queda como lo aceptó el cliente: no se vuelve
  a emparejar (``_dcasa_precio_combo`` le respeta el precio guardado).
* Las banderas internas de contexto (``SIN_RECALCULAR``, ``SIN_PRECIO_COMBO``, ``QUITANDO``) valen solo con el
  ``INTERNO`` de website_dcasa, que una llamada por RPC no puede fabricar; los campos que pone el sistema
  (``CAMPOS_DEL_SISTEMA``) no se escriben desde afuera.
"""
import math

from odoo import Command, api, fields, models
from odoo.addons.dcasa_base.models.product import _puede_cambiar_precios
from odoo.addons.dcasa_base.models.venta_online import CLAVE_PRECIO, PRECIO_DEL_SISTEMA
from odoo.addons.website_dcasa.models.campana import (
    COMBO_SIN_CAMPANA,
    INTERNO,
    _exigir_precios,
    con_defaults,
    es_interno,
)
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare, float_is_zero

from .. import reglas

MEDIDAS = [(medida, medida) for medida in reglas.TAMANOS]
TIPOS = [('cama', 'Cama'), ('colchon', 'Colchón')]
ATRIBUTOS_DE_MEDIDA = ('tamano', 'medida')
SIN_RECALCULAR = 'dcasa_combo_sin_recalcular'
SIN_PRECIO_COMBO = 'dcasa_combo_sin_precio'
# (INTERNO) quien mide el tope ya dejó los combos al día en este mismo cambio de líneas (dcasa_envios): no se repite.
COMBOS_AL_DIA = 'dcasa_combo_ya_al_dia'
QUITANDO = 'dcasa_combo_quitando'   # (INTERNO, ids) de las líneas que se están quitando: ya no cuentan para emparejar
# Los pone el emparejamiento; escritos desde afuera (pantalla, RPC, Brian) no se guardan.
CAMPOS_DEL_SISTEMA = frozenset({'dcasa_combo_con_precio', 'dcasa_combo_ahorro_unitario', 'dcasa_combo_sin_campana',
                                'dcasa_combo_precio_campana'})
# El combo de la campaña en la cama (lista de productos de la campaña). Solo Gerencia.
CAMPOS_COMBO_CAMPANA = ('dcasa_campana_combo_precio', 'dcasa_campana_combo_colchon_ids')
_TOLERANCIA = 1e-6
# Lo que cambia el emparejamiento y dcasa_base no mide en el tope (el orden de las líneas y la cama preferida).
# (y lo que guarda el propio emparejamiento: si alguien lo escribe a mano, se vuelve a calcular).
CAMPOS_DE_EMPAREJAR = {'sequence', 'dcasa_combo_cama_id', 'dcasa_combo_con_precio', 'dcasa_combo_ahorro_unitario',
                       'dcasa_combo_sin_campana', 'dcasa_combo_precio_campana'}
# Lo que aprobó la dueña (2026-10-23, «si estamos en la misma pagina y si que sea 6.99»): el descuento de cada colchón
# cuando va con una cama de su medida, sacado de los 73 combos del sistema anterior (cama sola + colchón solo − combo).
# Referencia: (precio normal con que se aprobó, precio en combo). Los carga una sola vez la migración 19.0.1.12.0 y solo
# si el colchón sigue a ese precio normal: si cambió, no se adivina (lo pone Gerencia).
PRECIOS_COMBO_APROBADOS = {
    'IM-2002': (96.99, 87.00),     # Colchón Imperial Full: descuento $9.99
    'IM-2001': (81.99, 75.00),     # Colchón Imperial Twin: $6.99
    'DSRSOQ': (184.99, 159.00),    # Colchón Dulces Sueños Queen: $25.99
    'CSOK-10': (243.99, 210.00),   # Colchón First Class King: $33.99
}
MAX_CANTIDAD = 20
MAX_RESULTADOS = 40
MAX_BUSCAR = 300


def _quitando(env):
    """Los ids de las líneas que se están quitando (solo si los puso el código)."""
    valor = env.context.get(QUITANDO)
    if isinstance(valor, tuple) and len(valor) == 2 and valor[0] is INTERNO:
        return valor[1]
    return ()


def _interno(**claves):
    """Contexto con banderas internas: ``_interno(sin_recalcular=True, quitando=ids)``."""
    contexto = {}
    if claves.get('sin_recalcular'):
        contexto[SIN_RECALCULAR] = INTERNO
    if claves.get('sin_precio_combo'):
        contexto[SIN_PRECIO_COMBO] = INTERNO
    if 'quitando' in claves:
        contexto[QUITANDO] = (INTERNO, tuple(claves['quitando']))
    return contexto


def _moneda(moneda, monto):
    return f'{moneda.symbol}{monto:,.2f}' if moneda.position != 'after' else f'{monto:,.2f} {moneda.symbol}'


def _combo_en_papel(linea, ahorro_unitario, campo_importe):
    """Cómo sale en el papel el colchón de un combo (decisión de la dueña, 2026-10-23): a su precio normal y, debajo,
    en su propio renglón, «Descuento combo cama + colchón −$X». No se rebaja ni la cama ni el colchón: el combo es una
    promoción. Por dentro el descuento sigue en la línea del colchón (la factura electrónica de la DGI no acepta líneas
    en negativo), así que aquí solo se reparte lo que ya vale la línea: importe normal − descuento = importe de la
    línea, al centavo. ``ahorro_unitario`` y ``price_unit`` van en la misma base; ``campo_importe`` es el de la columna
    «Importe» (sin o con ITBMS). ``False`` si no hay descuento que mostrar.

    Con un descuento % en la misma línea no se reparte: el papel sale como antes (el precio en combo con su %), porque
    repartido el % de la columna y el renglón del combo ya no cuadran a simple vista."""
    precio = linea.price_unit
    importe = linea[campo_importe]
    moneda = linea.currency_id
    if not ahorro_unitario or ahorro_unitario <= 0 or not precio or precio <= 0 or not moneda or linea.discount:
        return False
    descuento = moneda.round(importe * ahorro_unitario / precio)
    if moneda.compare_amounts(descuento, 0) <= 0:
        return False
    return {'precio': precio + ahorro_unitario, 'importe': importe + descuento, 'descuento': descuento}


def _hay_ids(valor):
    """¿Un valor de Many2many (ids o comandos) trae algún registro?"""
    for orden in valor or ():
        if isinstance(orden, int) or (isinstance(orden, (list, tuple)) and orden and (
                orden[0] in (0, 4) or (orden[0] == 6 and len(orden) > 2 and orden[2]))):
            return True
    return False


def _aviso_gerencia(env):
    return AccessError(env._('Solo Gerencia cambia el precio en combo, la medida, si un producto es cama o colchón y '
                             'cuántos colchones lleva una cama.'))



def _desplazado_por_la_campana(colchon, colchones, pares, reparto, camas):
    """Lo más que deja de ganar por unidad (``gana``: suelto − precio en combo) un colchón con combo de siempre de la
    misma medida que ``colchon`` (el de la campaña) dejó sin cama y que cabría si ``colchon`` la soltara; ``None`` si no
    desplaza a ninguno."""
    capacidad = sum(cama['capacidad'] for cama in camas if cama['medida'] == colchon['medida'])
    ocupado = sum(sum(reparto.get(otro['clave'], {}).values()) for otro in colchones
                  if otro is not colchon and otro['medida'] == colchon['medida'] and otro['con_precio'])
    return max((otro['gana'] for otro in colchones
                if otro is not colchon and not otro.get('campana') and otro['con_precio']
                and otro.get('gana') is not None and otro['medida'] == colchon['medida']
                and otro['clave'] not in pares and otro['cantidad'] <= capacidad - ocupado + 1e-6),
               default=None)

class ProductTemplate(models.Model):
    _inherit = 'product.template'

    dcasa_tipo_combo = fields.Selection(
        TIPOS, string='Para armar combos', compute='_compute_dcasa_tipo_combo', store=True, readonly=False,
        index=True,
        help='Cama o colchón: así sale en «Armar combo» de la cotización. Se sugiere por el nombre del producto; '
             'Gerencia lo corrige. Vacío: no entra en los combos.')
    dcasa_colchones_por_cama = fields.Integer(
        string='Colchones que lleva', default=1,
        help='Cuántos colchones lleva esta cama en un combo: 1; en un camarote, 2 o 3. Si en la venta van más '
             'colchones de los que lleva la cama, los de más van a precio normal.')
    dcasa_campana_combo_colchon_ids = fields.Many2many(
        'product.product', 'dcasa_campana_combo_colchon_rel', 'cama_tmpl_id', 'colchon_id',
        string='Colchones del combo', copy=False, domain=[('dcasa_tipo_combo', '=', 'colchon')],
        help='Los colchones que entran en el combo de la campaña de esta cama (de su misma medida). Con cualquiera de '
             'ellos, cama + colchón se cobran al «Precio del combo». Solo mientras rige la campaña.')
    dcasa_combo_medida = fields.Selection(
        MEDIDAS, string='Medida de la cama', compute='_compute_dcasa_combo_medida',
        help='La medida de todas sus variantes, si es una sola (para escoger los colchones del combo de la campaña).')
    dcasa_campana_combo_precio = fields.Float(
        string='Precio del combo', digits='Product Price', copy=False,
        help='Total de la cama + un colchón de la lista, sin ITBMS, mientras rige la campaña (el del anuncio). La cama '
             'se queda con su precio de campaña y el colchón se cobra a la diferencia. Vacío: sin combo de campaña.')

    @api.depends('name', 'type')
    def _compute_dcasa_tipo_combo(self):
        for plantilla in self:
            if plantilla.type == 'combo':
                plantilla.dcasa_tipo_combo = False
                continue
            # Si el nombre no dice nada, se respeta lo que puso Gerencia.
            plantilla.dcasa_tipo_combo = reglas.tipo_combo_del_nombre(plantilla.name) or plantilla.dcasa_tipo_combo

    @api.depends('product_variant_ids.dcasa_medida')
    def _compute_dcasa_combo_medida(self):
        for plantilla in self:
            medidas = set(plantilla.product_variant_ids.mapped('dcasa_medida'))
            plantilla.dcasa_combo_medida = next(iter(medidas)) if len(medidas) == 1 else False

    @api.constrains('dcasa_colchones_por_cama')
    def _check_dcasa_colchones_por_cama(self):
        for plantilla in self:
            if not 1 <= plantilla.dcasa_colchones_por_cama <= 6:
                raise ValidationError(self.env._('Una cama lleva de 1 a 6 colchones («%s»).', plantilla.display_name))

    @api.constrains('dcasa_campana_combo_precio', 'dcasa_campana_combo_colchon_ids', 'dcasa_campana_precio',
                    'dcasa_tipo_combo', 'dcasa_colchones_por_cama')
    def _check_dcasa_campana_combo(self):
        """El combo de la campaña: cama de un colchón con precio de campaña, colchones de su medida y un total que
        nunca sale más caro que comprar las dos piezas sueltas (ni más barato que la cama sola)."""
        for cama in self:
            precio, colchones = cama.dcasa_campana_combo_precio, cama.dcasa_campana_combo_colchon_ids
            if not precio and not colchones:
                continue
            nombre = cama.display_name
            if not precio or not colchones:
                raise ValidationError(self.env._(
                    'El combo de «%s» lleva el precio del combo y al menos un colchón (o deja los dos vacíos).',
                    nombre))
            if precio < 0:
                raise ValidationError(self.env._('El precio del combo de «%s» no puede ser negativo.', nombre))
            if cama.dcasa_tipo_combo != 'cama' or cama.dcasa_colchones_por_cama != 1:
                raise ValidationError(self.env._(
                    '«%s» no es una cama de un colchón: el combo de la campaña es de una cama con un colchón.', nombre))
            if not cama.dcasa_campana_precio:
                raise ValidationError(self.env._(
                    'El combo de «%s» sale de su precio de campaña: ponle primero el precio de campaña (o quita el '
                    'combo).', nombre))
            medidas = set(cama.sudo().with_context(active_test=False).product_variant_ids.mapped('dcasa_medida'))
            if len(medidas) != 1 or not next(iter(medidas)):
                raise ValidationError(self.env._(
                    'Para el combo de la campaña, «%s» tiene que ser de una sola medida (con la medida puesta).',
                    nombre))
            medida = next(iter(medidas))
            if float_compare(precio, cama.dcasa_campana_precio, precision_digits=2) <= 0:
                raise ValidationError(self.env._(
                    'El precio del combo de «%(cama)s» (%(combo).2f) tiene que ser mayor que su precio de campaña '
                    '(%(campana).2f): incluye el colchón.',
                    cama=nombre, combo=precio, campana=cama.dcasa_campana_precio))
            for colchon in colchones:
                if colchon.dcasa_tipo_combo != 'colchon' or colchon.dcasa_medida != medida:
                    raise ValidationError(self.env._(
                        '«%(colchon)s» no es un colchón %(medida)s: el combo de «%(cama)s» lleva colchones de su misma '
                        'medida.', colchon=colchon.display_name, medida=medida, cama=nombre))
                if float_compare(precio, cama.dcasa_campana_precio + colchon.lst_price, precision_digits=2) >= 0:
                    raise ValidationError(self.env._(
                        'Con «%(colchon)s» el combo de «%(cama)s» (%(combo).2f) no sale más barato que comprar las dos '
                        'piezas sueltas (%(sueltas).2f). Baja el precio del combo o quita ese colchón.',
                        colchon=colchon.display_name, cama=nombre, combo=precio,
                        sueltas=cama.dcasa_campana_precio + colchon.lst_price))

    def _dcasa_descuento_web_excluidos(self, campana):
        # «No aplica… ni colchones» (el dueño, 2026-12-28).
        return super()._dcasa_descuento_web_excluidos(campana) | self.filtered(
            lambda p: p.dcasa_tipo_combo == 'colchon')

    def _dcasa_oferta_de_combo_vigente(self, sitio=None):
        """El combo de la campaña de esta cama, si rige AHORA en el sitio (para la web, Juan y Brian), o ``None``:
        ``{'colchones': variantes, 'precio': total sin ITBMS, 'con_itbms': total con ITBMS}``."""
        self.ensure_one()
        cama = self.sudo()
        if not cama.dcasa_campana_combo_precio or not cama.dcasa_campana_combo_colchon_ids:
            return None
        sitio = sitio or self.env['website'].get_current_website()
        if not sitio or not sitio._dcasa_campana_rebaja_vigente(cama):
            return None
        colchones = cama.dcasa_campana_combo_colchon_ids.filtered(lambda c: c.active and c.sale_ok)
        if not colchones:
            return None
        precio = cama.dcasa_campana_combo_precio
        impuestos = cama.taxes_id._filter_taxes_by_company(sitio.company_id or self.env.company)
        con_itbms = impuestos.compute_all(precio, product=cama)['total_included'] if impuestos else precio
        return {'colchones': colchones, 'precio': precio, 'con_itbms': con_itbms}

    def _dcasa_combo_tarjeta(self):
        # El combo de la campaña, si rige, va antes que el texto del Excel (la web y la tarjeta de /promociones).
        oferta = self._dcasa_oferta_de_combo_vigente()
        if not oferta:
            return super()._dcasa_combo_tarjeta()
        nombres = [c._dcasa_nombre_cliente() for c in oferta['colchones']]
        # «Combo con colchón Dr Dream», como lo escribían los textos del Excel.
        colchon = ' o '.join(n[:1].lower() + n[1:] if n.lower().startswith(('colchón', 'colchon')) else n
                             for n in nombres)
        return {'texto': self.env._('Combo con %s', colchon), 'colchon': colchon, 'precio': oferta['precio'],
                'campana': True}

    @api.model_create_multi
    def create(self, vals_list):
        # Con los ``default_`` del contexto (ver ``con_defaults``): si no, una cama nacería con 6 colchones por cama
        # sin pasar por Gerencia, y absorbería seis colchones al precio en combo.
        if not _puede_cambiar_precios(self.env) and any(
                (con_defaults(self.env, vals, ('dcasa_colchones_por_cama',)).get('dcasa_colchones_por_cama') or 1) != 1
                for vals in vals_list):
            raise _aviso_gerencia(self.env)
        # El combo de la campaña, igual (es un precio).
        if not _puede_cambiar_precios(self.env) and any(
                efectivos.get('dcasa_campana_combo_precio')
                or _hay_ids(efectivos.get('dcasa_campana_combo_colchon_ids'))
                for efectivos in (con_defaults(self.env, vals, CAMPOS_COMBO_CAMPANA) for vals in vals_list)):
            raise _aviso_gerencia(self.env)
        return super().create(vals_list)

    def write(self, vals):
        self._dcasa_exigir_gerencia_combo(vals)
        return super().write(vals)

    def _dcasa_exigir_gerencia_combo(self, vals):
        """Quien no es Gerencia no cambia el tipo ni los colchones por cama. Sí puede guardar el tipo que sugiere el
        nombre (la pantalla lo manda al renombrar un producto, y renombrar sí le toca a la vendedora)."""
        if _puede_cambiar_precios(self.env):
            return
        for plantilla in self:
            if 'dcasa_tipo_combo' in vals:
                nuevo = vals['dcasa_tipo_combo'] or False
                sugerido = reglas.tipo_combo_del_nombre(vals.get('name', plantilla.name)) or False
                if vals.get('type', plantilla.type) == 'combo':
                    sugerido = False
                if nuevo not in ((plantilla.dcasa_tipo_combo or False), sugerido):
                    raise _aviso_gerencia(self.env)
            if 'dcasa_colchones_por_cama' in vals and \
                    (vals['dcasa_colchones_por_cama'] or 1) != plantilla.dcasa_colchones_por_cama:
                raise _aviso_gerencia(self.env)
            if 'dcasa_campana_combo_precio' in vals and float_compare(
                    vals['dcasa_campana_combo_precio'] or 0.0, plantilla.dcasa_campana_combo_precio,
                    precision_digits=2):
                raise _aviso_gerencia(self.env)
            if 'dcasa_campana_combo_colchon_ids' in vals:
                raise _aviso_gerencia(self.env)

    def action_dcasa_precios_combo(self):
        """Botón de la ficha: la lista «Camas y colchones para combos» con las medidas de este producto."""
        self.ensure_one()
        accion = self.env['ir.actions.act_window']._for_xml_id('dcasa_catalogo.accion_precios_combo')
        accion['domain'] = [('product_tmpl_id', '=', self.id)]
        accion['context'] = {'display_default_code': False}
        accion['display_name'] = self.env._('Medidas y precio en combo: %s', self.name)
        return accion


class ProductProduct(models.Model):
    _inherit = 'product.product'

    dcasa_medida = fields.Selection(
        MEDIDAS, string='Medida', compute='_compute_dcasa_medida', store=True, readonly=False, index=True,
        help='Twin, Full, Queen o King. Sale del «Tamaño» de la variante o, si no lo tiene, del nombre (una cama '
             '«Cama king de metal» es King). Con ella el combo junta cada cama con los colchones de su medida. '
             'Vacía: la pone Gerencia.')
    dcasa_precio_combo = fields.Float(
        string='Precio en combo', digits='Product Price', copy=False, aggregator=None,
        help='Precio de este colchón (sin ITBMS) cuando va en la misma venta con una cama de su misma medida. Lo pone '
             'Gerencia; tiene que ser menor que el precio normal. Vacío: el colchón va a su precio normal.')
    dcasa_combo_ahorro = fields.Float(
        string='Ahorro', compute='_compute_dcasa_combo_ahorro', digits='Product Price',
        help='Precio normal menos precio en combo (sin ITBMS).')
    dcasa_combo_aviso = fields.Char(string='Revisar', compute='_compute_dcasa_combo_ahorro')
    dcasa_combo_estado = fields.Selection(
        [('listo', 'Listo'), ('sin_precio', 'Sin precio en combo'), ('sin_medida', 'Falta la medida'),
         ('no_menor', 'El precio en combo ya no es menor')],
        string='Estado del combo', compute='_compute_dcasa_combo_ahorro')

    @api.depends('product_template_attribute_value_ids', 'product_tmpl_id.name', 'product_tmpl_id.dcasa_tipo_combo')
    def _compute_dcasa_medida(self):
        for variante in self:
            variante.dcasa_medida = variante._dcasa_medida_sugerida() or variante.dcasa_medida

    def _dcasa_medida_sugerida(self, nombre=None):
        """La medida del atributo «Tamaño» (o «Medida») de la variante; si no lo tiene, la del nombre."""
        self.ensure_one()
        for valor in self.product_template_attribute_value_ids:
            if reglas.normalizar(valor.attribute_id.name) in ATRIBUTOS_DE_MEDIDA:
                medida = reglas.medida_de_valor(valor.name)
                if medida:
                    return medida
        plantilla = self.product_tmpl_id
        return reglas.medida_del_nombre(nombre or plantilla.name, plantilla.dcasa_tipo_combo)

    @api.depends('dcasa_precio_combo', 'lst_price', 'dcasa_medida', 'dcasa_tipo_combo')
    def _compute_dcasa_combo_ahorro(self):
        for variante in self:
            ahorro, aviso, estado = 0.0, False, 'listo' if variante.dcasa_tipo_combo else False
            if variante.dcasa_tipo_combo and not variante.dcasa_medida:
                aviso, estado = self.env._('Falta la medida'), 'sin_medida'
            elif variante.dcasa_tipo_combo == 'colchon':
                if not variante.dcasa_precio_combo:
                    aviso, estado = self.env._('Sin precio en combo: va a precio normal'), 'sin_precio'
                elif float_compare(variante.dcasa_precio_combo, variante.lst_price, precision_digits=2) >= 0:
                    aviso = self.env._('El precio en combo ya no es menor que el normal: revísalo')
                    estado = 'no_menor'
                else:
                    ahorro = variante.lst_price - variante.dcasa_precio_combo
            variante.dcasa_combo_ahorro = ahorro
            variante.dcasa_combo_aviso = aviso
            variante.dcasa_combo_estado = estado

    @api.constrains('dcasa_precio_combo')
    def _check_dcasa_precio_combo(self):
        for variante in self:
            precio = variante.dcasa_precio_combo
            if not precio:
                continue
            if precio < 0:
                raise ValidationError(self.env._(
                    'El precio en combo tiene que ser mayor que 0 (o vacío: el colchón va a su precio normal).'))
            if variante.dcasa_tipo_combo != 'colchon':
                raise ValidationError(self.env._(
                    '«%s» no está marcado como colchón: solo los colchones llevan precio en combo.',
                    variante.display_name))
            if float_compare(precio, variante.lst_price, precision_digits=2) >= 0:
                raise ValidationError(self.env._(
                    'El precio en combo de «%(producto)s» tiene que ser menor que su precio normal (%(normal)s).',
                    producto=variante.display_name,
                    normal=_moneda(variante.currency_id or self.env.company.currency_id, variante.lst_price)))

    @api.model_create_multi
    def create(self, vals_list):
        # Con los ``default_`` del contexto (ver ``con_defaults``): el precio en combo lo pone Gerencia.
        if not _puede_cambiar_precios(self.env) and any(
                con_defaults(self.env, vals, ('dcasa_precio_combo',)).get('dcasa_precio_combo')
                for vals in vals_list):
            raise _aviso_gerencia(self.env)
        return super().create(vals_list)

    def write(self, vals):
        self._dcasa_exigir_gerencia_combo(vals)
        return super().write(vals)

    def _dcasa_exigir_gerencia_combo(self, vals):
        """El precio en combo y la medida los cambia Gerencia. La medida que sugiere el «Tamaño» o el nombre sí se
        puede guardar (la pantalla la manda al renombrar)."""
        if _puede_cambiar_precios(self.env):
            return
        for variante in self:
            if 'dcasa_precio_combo' in vals and float_compare(
                    vals['dcasa_precio_combo'] or 0.0, variante.dcasa_precio_combo, precision_digits=2):
                raise _aviso_gerencia(self.env)
            if 'dcasa_medida' in vals:
                nueva = vals['dcasa_medida'] or False
                if nueva not in ((variante.dcasa_medida or False), variante._dcasa_medida_sugerida() or False):
                    raise _aviso_gerencia(self.env)

    @api.model
    def _dcasa_cargar_precios_combo_aprobados(self):
        """Pone los precios en combo de ``PRECIOS_COMBO_APROBADOS`` (una vez, desde la migración). ``{código:
        resultado}``: ``cargado``, ``ya_tenia`` (Gerencia ya puso uno: no se pisa), ``no_encontrado``, ``repetido``,
        ``no_es_colchon``, ``sin_medida`` o ``otro_precio`` (el precio normal cambió desde la aprobación)."""
        resultado = {}
        Variante = self.sudo().with_context(active_test=False)
        for codigo, (normal, combo) in PRECIOS_COMBO_APROBADOS.items():
            variantes = Variante.search([('default_code', '=', codigo)])
            if len(variantes) != 1:
                resultado[codigo] = 'repetido' if variantes else 'no_encontrado'
            elif variantes.dcasa_precio_combo:
                resultado[codigo] = 'ya_tenia'
            elif variantes.dcasa_tipo_combo != 'colchon':
                resultado[codigo] = 'no_es_colchon'
            elif not variantes.dcasa_medida:
                resultado[codigo] = 'sin_medida'
            elif float_compare(variantes.lst_price, normal, precision_digits=2):
                resultado[codigo] = 'otro_precio'
            else:
                variantes.dcasa_precio_combo = combo
                resultado[codigo] = 'cargado'
        return resultado

    def _dcasa_combo_precio_normal(self, orden=None, sin_campana=False, fecha=None):
        """Precio normal de la variante para una venta (su tarifa), en la moneda de la venta y sin ITBMS. Con
        ``sin_campana``, el de una pieza de combo (la tarifa sin las reglas de la campaña del sitio). ``fecha``: la de
        la línea; por defecto, ahora (como una línea nueva de una cotización)."""
        self.ensure_one()
        if orden and orden.pricelist_id:
            tarifa = orden.pricelist_id.with_context(**{COMBO_SIN_CAMPANA: INTERNO}) if sin_campana \
                else orden.pricelist_id
            return tarifa._get_product_price(self, 1.0, currency=orden.currency_id, date=fecha or fields.Datetime.now())
        return self.lst_price

    def _dcasa_oferta_de_combo(self, orden, fecha=None):
        """El combo de la campaña de esta cama en una venta, o ``None``: rige si la regla que le toca a la cama en la
        tarifa de la venta, en ``fecha`` (la del precio de la línea; por defecto ahora), es una regla de la campaña.

        ``{'plantilla', 'colchones': ids, 'total', 'cama'}``: el total del combo y el precio de campaña de la cama, en
        la moneda de la venta y sin ITBMS. No se compara «con y sin campaña»: con el interruptor «La campaña también
        rebaja los combos» encendido los dos dan lo mismo y la oferta igual rige."""
        self.ensure_one()
        plantilla = self.product_tmpl_id.sudo()
        if self.dcasa_tipo_combo != 'cama' or not plantilla.dcasa_campana_combo_precio \
                or not plantilla.dcasa_campana_combo_colchon_ids or plantilla.dcasa_colchones_por_cama != 1 \
                or not orden or not orden.pricelist_id:
            return None
        fecha = fecha or fields.Datetime.now()
        tarifa = orden.pricelist_id.with_context(**{COMBO_SIN_CAMPANA: False})
        regla = tarifa._get_product_rule(self, 1.0, currency=orden.currency_id, date=fecha)
        if not regla or not self.env['product.pricelist.item'].sudo().browse(regla).dcasa_campana:
            return None
        compania = orden.company_id or self.env.company
        total = compania.currency_id._convert(
            plantilla.dcasa_campana_combo_precio, orden.currency_id or compania.currency_id, compania, fecha,
            round=False)
        return {'plantilla': plantilla.id, 'colchones': frozenset(plantilla.dcasa_campana_combo_colchon_ids.ids),
                'total': total, 'cama': self._dcasa_combo_precio_normal(orden, fecha=fecha)}

    def _dcasa_combo_colchones(self, todos=False):
        """Los colchones de la medida de esta cama (a la venta); sin ``todos``, solo los que tienen existencia."""
        self.ensure_one()
        if self.dcasa_tipo_combo != 'cama' or not self.dcasa_medida:
            return self.browse()
        colchones = self.search([('dcasa_tipo_combo', '=', 'colchon'), ('dcasa_medida', '=', self.dcasa_medida),
                                 ('sale_ok', '=', True), ('type', '!=', 'combo')])
        if not todos:
            colchones = colchones.filtered(lambda c: not c.is_storable or c.free_qty > 0)
        return colchones


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # ------------------------------------------------------------------
    # Emparejar y recalcular (reglas en el servidor)
    # ------------------------------------------------------------------

    def _dcasa_combos_armables(self):
        """En esta venta se arman combos (los de siempre y los de la campaña): no en un pedido de la tienda en línea
        ni en una venta cancelada. El carrito de la tienda solo toma el combo de la campaña
        (``_dcasa_carrito_con_combo_de_campana``)."""
        self.ensure_one()
        return not self.website_id and self.state != 'cancel'

    def _dcasa_carrito_con_combo_de_campana(self):
        """¿Es un carrito de la tienda en línea que el cliente todavía arma (borrador, sin apartado)? Ahí se cobra el
        combo de la campaña, y solo ese (no el combo de siempre). Un pedido de la tienda que ya no es carrito se queda
        como lo aceptó el cliente (``_dcasa_pedido_web_cerrado``)."""
        self.ensure_one()
        return bool(self.website_id) and self.state == 'draft' and not (
            'dcasa_apartado_vence' in self._fields and self.dcasa_apartado_vence)

    def _dcasa_pedido_web_cerrado(self):
        """Pedido de la tienda que ya no es carrito (apartado, enviado —Odoo lo pasa a «enviado» al procesar un pago
        pendiente—, confirmado o cancelado): sus combos no se vuelven a emparejar ni a recalcular, y «Actualizar
        precios» no toca la cama ni el colchón de un combo de la campaña (``_get_update_prices_lines``). Lo que se cobra
        es lo que el cliente vio al pagar. Un carrito con un pago en curso que Odoo todavía deja en borrador sigue
        siendo carrito, pero el cron de la campaña no lo toca (website_dcasa, ``_dcasa_pago_en_curso``)."""
        self.ensure_one()
        return bool(self.website_id) and not self._dcasa_carrito_con_combo_de_campana()

    @staticmethod
    def _dcasa_clave_linea(linea):
        return linea._origin.id or linea.id

    def _dcasa_emparejar(self, lineas=None, uso=None, precios=None, libres=None, afines=None):
        """``{línea del colchón: (línea de la cama, con_precio)}`` de esta venta (``reglas.emparejar_combos``).

        Solo cuentan las líneas de producto con cantidad: ni secciones, ni anticipos, ni los combos de Odoo y sus
        piezas. ``lineas`` permite medir la venta sin las que se van a quitar (o con una que se está creando).
        ``uso`` (dict que se llena): ``{línea de cama: colchones con descuento de combo que ocupa}``, todas las camas
        que ocupan, no solo la que se muestra. ``precios`` (otro dict que se llena): ``{línea del colchón: precio por
        unidad}`` de los colchones que van en el combo de la campaña (sin ITBMS, en la moneda de la venta).
        ``libres`` (otro): ``{línea de cama: lugares para colchón que le quedan}`` y ``afines`` (otro): ``{línea del
        colchón: [líneas de cama cuya oferta lo incluye, en el orden en que se prueban]}``; los usa el carrito para
        partir una línea de colchones que no cabe entera (``_dcasa_partir_colchones_web``).

        En el carrito de la tienda (``_dcasa_carrito_con_combo_de_campana``) solo cuenta el combo de la campaña: solo
        entran las camas con oferta y los colchones de su lista, y solo quedan los pares con precio de la oferta."""
        self.ensure_one()
        web = not self._dcasa_combos_armables() and self._dcasa_carrito_con_combo_de_campana()
        if not web and not self._dcasa_combos_armables():
            return {}
        lineas = self.order_line if lineas is None else lineas
        candidatas = lineas.filtered(
            lambda ln: not ln.display_type and ln.product_id and not ln.combo_item_id and not ln.is_downpayment
            and ln.product_id.type != 'combo' and ln.product_uom_qty > 0
            and ln.product_id.dcasa_tipo_combo in ('cama', 'colchon') and ln.product_id.dcasa_medida)
        candidatas = candidatas.sorted(lambda ln: (ln.sequence, ln._origin.id or 10 ** 12))
        # Solo si hay campaña viva vale la pena calcular lo que gana y lo que pierde cada pieza (son cálculos de
        # tarifa). Sin campaña, la cama no pierde nada y el precio en combo siempre es menor que el normal.
        hay_campana = self._dcasa_hay_campana()
        if web and not hay_campana:
            return {}   # sin campaña, el carrito no tiene combo ninguno
        por_clave, camas, pierde, ofertas = self._dcasa_emparejar_camas(candidatas, web=web, hay_campana=hay_campana)
        colchones, afines_originales = self._dcasa_emparejar_colchones(
            candidatas, por_clave, ofertas, web=web, hay_campana=hay_campana)
        moneda = self.currency_id or self.company_id.currency_id or self.env.company.currency_id
        precios_claves = {}
        # Cada vuelta solo QUITA (un combo de campaña que no cuadra, un combo que encarece), así que termina.
        for _vuelta in range(2 * len(colchones) + 2):
            uso_claves, detalle, reparto = {}, {}, {}
            pares = reglas.emparejar_combos(camas, colchones, uso=uso_claves, detalle=detalle, reparto=reparto)
            # Primero se deshacen los combos de siempre que encarecen: liberan su cama y el colchón de la campaña que
            # la quería ya no se cae por ellos (revisión adversarial, 2026-12-09).
            if hay_campana and self._dcasa_marcar_combos_que_encarecen(colchones, pierde, detalle, moneda):
                continue
            precios_claves, caidos = self._dcasa_precios_de_campana(
                colchones, pares, uso_claves, reparto, ofertas, moneda, pierde, camas)
            if caidos:
                if web:
                    # En el carrito no hay combo de siempre al que volver: el colchón sale del emparejamiento.
                    fuera = {id(colchon) for colchon in caidos}
                    colchones = [colchon for colchon in colchones if id(colchon) not in fuera]
                else:
                    for colchon in caidos:
                        colchon.update({**colchon['propios'], 'campana': False, 'afines': []})
                continue
            break
        if web:
            # Solo los pares con precio de la oferta: el carrito no muestra «Combo · sin precio en combo».
            pares = {colchon: par for colchon, par in pares.items() if colchon in precios_claves}
        if uso is not None:
            uso.update({por_clave[cama]: ocupa for cama, ocupa in uso_claves.items()})
        if precios is not None:
            precios.update({por_clave[colchon]: precio for colchon, precio in precios_claves.items()})
        self._dcasa_emparejar_lugares(por_clave, camas, pares, reparto, afines_originales, libres, afines)
        return {por_clave[colchon]: (por_clave[cama], con_precio) for colchon, (cama, con_precio) in pares.items()}

    @staticmethod
    def _dcasa_emparejar_lugares(por_clave, camas, pares, reparto, afines_originales, libres, afines):
        """Llena ``libres`` (``{línea de cama: lugares para colchón que le quedan}``) y ``afines`` (``{línea del
        colchón: [líneas de cama cuya oferta lo incluye, la preferida primero]}``) de ``_dcasa_emparejar``."""
        if libres is not None:
            ocupado = {}
            for colchon, camas_usadas in reparto.items():
                if colchon in pares:
                    for cama, unidades in camas_usadas.items():
                        ocupado[cama] = ocupado.get(cama, 0.0) + unidades
            libres.update({por_clave[cama['clave']]: max(cama['capacidad'] - ocupado.get(cama['clave'], 0.0), 0.0)
                           for cama in camas})
        if afines is not None:
            for colchon, (claves_camas, preferida) in afines_originales.items():
                orden = ([preferida] if preferida in claves_camas else []) + \
                    [cama for cama in claves_camas if cama != preferida]
                afines[por_clave[colchon]] = [por_clave[cama] for cama in orden]

    def _dcasa_emparejar_camas(self, candidatas, web, hay_campana):
        """``(por_clave, camas, pierde, ofertas)`` de ``_dcasa_emparejar``: las camas que se emparejan, con su
        capacidad, lo que pierde cada una por unidad al entrar a un combo de siempre y su oferta de combo de la
        campaña (si tiene)."""
        clave = self._dcasa_clave_linea
        por_clave, camas, pierde, ofertas = {}, [], {}, {}
        for linea in candidatas.filtered(lambda ln: ln.product_id.dcasa_tipo_combo == 'cama'):
            producto = linea.product_id
            oferta = linea._dcasa_oferta_de_combo() if hay_campana else None
            if web and not oferta:
                continue   # en el carrito solo cuentan las camas con combo de la campaña
            por_clave[clave(linea)] = linea
            camas.append({'clave': clave(linea), 'medida': producto.dcasa_medida,
                          'capacidad': linea.product_uom_qty * max(producto.dcasa_colchones_por_cama, 1)})
            # Lo que esa cama PIERDE por unidad al entrar al combo: su precio sin campaña menos el de campaña. En el
            # carrito no hay combo de siempre: la cama nunca sale de su campaña.
            pierde[clave(linea)] = linea._dcasa_pierde_por_la_campana() if hay_campana and not web else 0.0
            if oferta and web:
                oferta = linea._dcasa_oferta_con_su_precio(oferta)
            if oferta:
                ofertas[clave(linea)] = oferta
        return por_clave, camas, pierde, ofertas

    def _dcasa_emparejar_colchones(self, candidatas, por_clave, ofertas, web, hay_campana):
        """``(colchones, afines_originales)`` de ``_dcasa_emparejar``: los colchones que se emparejan (con sus reglas)
        y, de los que van al combo de la campaña, ``{clave: ([claves de camas afines], clave de la preferida)}``.
        Agrega a ``por_clave`` cada colchón que entra."""
        clave = self._dcasa_clave_linea
        colchones, afines_originales = [], {}
        for linea in candidatas.filtered(lambda ln: ln.product_id.dcasa_tipo_combo == 'colchon'):
            producto = linea.product_id
            preferida = linea.dcasa_combo_cama_id
            en_su_unidad = linea.product_uom_id == producto.uom_id
            # En el carrito de la tienda no hay combo de siempre (solo el de la campaña).
            con_precio = not web and producto.dcasa_precio_combo > 0 and en_su_unidad
            propios = {
                'con_precio': con_precio,
                # Descuento de verdad: el precio en combo es menor que el normal («Revisar» si ya no lo es).
                'descuento': con_precio and producto.dcasa_combo_estado == 'listo',
                # Lo que GANA el colchón por unidad al entrar al combo: lo que pagaría suelto (con campaña) menos su
                # precio en combo. Puede ser negativo, si la campaña lo deja más barato que el combo.
                'gana': (linea._dcasa_gana_por_el_combo() if (hay_campana and con_precio) else None)}
            colchon = {'clave': clave(linea), 'medida': producto.dcasa_medida, 'cantidad': linea.product_uom_qty,
                       'preferida': clave(preferida) if preferida else None, 'propios': propios, **propios,
                       # Su precio en combo de siempre (por unidad), para que el de la campaña nunca encarezca el par.
                       'propio': linea._dcasa_combo_en_moneda() if con_precio else None}
            # Las camas de la venta cuya oferta de combo de la campaña incluye este colchón: va con ellas primero y,
            # mientras sea combo de campaña, no le quita la campaña a su cama (no cuenta en ``uso``).
            # La oferta tiene que regir también en la fecha del colchón: uno agregado después del fin de la campaña no
            # toma el combo de la campaña aunque la cama sea de antes (I-B; revisión adversarial, 2026-12-09).
            fecha_colchon = linea._get_order_date() if en_su_unidad else None
            afines_colchon = [cama for cama, oferta in ofertas.items() if producto.id in oferta['colchones']
                              and por_clave[cama].product_id._dcasa_oferta_de_combo(self, fecha_colchon)] \
                if en_su_unidad else []
            if afines_colchon:
                colchon.update({'afines': afines_colchon, 'campana': True, 'con_precio': True, 'descuento': False,
                                'gana': None, 'suelto': linea._dcasa_precios_con_y_sin_campana()[0]})
                afines_originales[clave(linea)] = (afines_colchon, clave(preferida) if preferida else None)
            elif web:
                continue   # en el carrito solo cuentan los colchones del combo de la campaña de una cama del carrito
            por_clave[clave(linea)] = linea
            colchones.append(colchon)
        return colchones, afines_originales

    @staticmethod
    def _dcasa_precios_de_campana(colchones, pares, uso_claves, reparto, ofertas, moneda, pierde=None, camas=None):
        """``({colchón: precio por unidad}, [colchones que no cuadran])`` del combo de la campaña.

        Un colchón de la oferta va al precio de la oferta (total − precio de campaña de la cama) solo si TODO él cae en
        camas cuya oferta lo incluye, todas del mismo producto y al mismo precio, que no estén ya en un combo con
        precio en combo, y si ese precio sale mayor que 0, menor que el del colchón suelto y, si el colchón tiene
        precio en combo de siempre, si el par sale más barato que en ese combo (la cama a su precio en combo, que pierde
        ``pierde`` de su campaña salvo con «La campaña también rebaja los combos», y el colchón a su precio en combo),
        y si, al quitarle la cama a otro colchón con combo de siempre, ahorra más de lo que ese otro deja de ganar.
        Si no, no es combo de campaña: vuelve a sus reglas de siempre (su precio en combo, si tiene, o el normal)."""
        precios, caidos = {}, []
        for colchon in colchones:
            if not colchon.get('campana'):
                continue
            par = pares.get(colchon['clave'])
            usadas = reparto.get(colchon['clave'], {})
            datos = {(ofertas[cama]['plantilla'], round(ofertas[cama]['total'], 4), round(ofertas[cama]['cama'], 4))
                     for cama in usadas if cama in ofertas}
            if not par or not par[1] or not usadas or len(datos) != 1 \
                    or any(cama not in colchon['afines'] or cama in uso_claves for cama in usadas):
                caidos.append(colchon)
                continue
            oferta = ofertas[par[0]]
            precio = moneda.round(oferta['total'] - oferta['cama'])
            if moneda.compare_amounts(precio, 0.0) <= 0 or moneda.compare_amounts(precio, colchon['suelto']) >= 0:
                caidos.append(colchon)
                continue
            propio = colchon.get('propio')
            if propio is not None and moneda.compare_amounts(precio, propio + (pierde or {}).get(par[0], 0.0)) >= 0:
                caidos.append(colchon)
                continue
            # Si al tomar la cama deja sin su combo de siempre a otro colchón de la misma medida, el de la campaña
            # vale solo si ahorra más de lo que ese otro deja de ganar (menos lo que la cama pierde en ese combo).
            # Si no, el total de la venta subiría (N6; revisión adversarial, 2026-12-09).
            desplaza = _desplazado_por_la_campana(colchon, colchones, pares, reparto, camas or ())
            if desplaza is not None and moneda.compare_amounts(
                    colchon['suelto'] - precio, desplaza - (pierde or {}).get(par[0], 0.0)) <= 0:
                caidos.append(colchon)
                continue
            precios[colchon['clave']] = precio
        return precios, caidos

    @staticmethod
    def _dcasa_marcar_combos_que_encarecen(colchones, pierde, detalle, moneda):
        """Regla de la dueña (2026-11-16): **se compara el total del par**.

        Si el combo (la cama a su precio normal, sin campaña, y el colchón a su precio en combo) sale igual o más
        barato que comprar las dos piezas sueltas con su precio de campaña, el combo se queda tal cual. Si sale más
        caro, el combo se deshace y cada pieza va a su precio de campaña (o al normal si no está en campaña). Nunca se
        suman los dos descuentos, y un combo deshecho no imprime «descuento combo».

        Visto por par: el combo encarece cuando lo que la cama PIERDE (su campaña) es más que lo que el colchón GANA
        (lo que pagaría suelto menos su precio en combo; negativo si la campaña ya lo dejaba más barato).

        Marca esos colchones sin precio en combo y dice si marcó alguno: deshacer un combo libera su cama, así que
        quien llama vuelve a emparejar y a mirar. Solo se quitan combos (nunca se devuelven), así que termina. El combo
        de la campaña no entra aquí: ahí la cama se queda con su campaña (no pierde nada)."""
        peores = []
        for colchon in colchones:
            if not colchon['con_precio'] or colchon['gana'] is None:
                continue
            gana = colchon['gana'] * colchon['cantidad']
            perdido = sum(unidades * pierde.get(cama, 0.0)
                          for cama, unidades in detalle.get(colchon['clave'], {}).items())
            if moneda.compare_amounts(perdido, gana) > 0:
                peores.append(colchon)
        for colchon in peores:
            colchon['con_precio'] = False
            colchon['descuento'] = False
        return bool(peores)

    def _dcasa_hay_campana(self):
        """¿Hay alguna regla de la campaña del sitio en esta base? Si no, no hay nada que comparar."""
        return bool(self.env['product.pricelist.item'].sudo().search_count([('dcasa_campana', '=', True)], limit=1))

    @staticmethod
    def _dcasa_en_combo(pares, uso, campana=()):
        """Las líneas que van sin campaña: las camas que ocupa un colchón con descuento de combo y esos colchones. Los
        del combo de la campaña (``campana``) no: ahí la cama se queda con su precio de campaña."""
        colchones = {colchon for colchon, (_cama, con_precio) in pares.items()
                     if con_precio and colchon.product_id.dcasa_combo_estado == 'listo' and colchon not in campana}
        return colchones | set(uso)

    @staticmethod
    def _dcasa_camas_de_sobra(cama, ocupa):
        """Cuántas camas de la línea ``cama`` no llevan colchón con descuento de combo (0 si no es una cantidad
        entera)."""
        cantidad = cama.product_uom_qty
        if not float_is_zero(cantidad - round(cantidad), precision_digits=6):
            return 0
        usadas = math.ceil(ocupa / max(cama.product_id.dcasa_colchones_por_cama, 1) - _TOLERANCIA)
        return max(int(round(cantidad)) - usadas, 0)

    def _dcasa_camas_solas_con_campana(self, lineas=None):
        """``{línea de cama: camas de sobra}`` de las líneas de camas con colchón solo para algunas, cuando las de
        sobra tomarían un precio de campaña distinto si fueran en su propia línea."""
        self.ensure_one()
        uso = {}
        self._dcasa_emparejar(lineas, uso=uso)
        resultado = {}
        for cama, ocupa in uso.items():
            sobran = self._dcasa_camas_de_sobra(cama, ocupa)
            if sobran and cama._dcasa_la_campana_cambia_el_precio():
                resultado[cama] = sobran
        return resultado

    def _dcasa_partir_camas(self, lineas):
        """Las camas que van solas en una línea con colchón solo para algunas pasan a su propia línea (toman la
        campaña; las del combo, no). Solo en cotizaciones y si es seguro (``_dcasa_se_puede_partir``). ¿Partió?"""
        self.ensure_one()
        if self.state not in ('draft', 'sent') or self.locked:
            return False
        partio = False
        for cama, sobran in self._dcasa_camas_solas_con_campana(lineas).items():
            if not cama._dcasa_se_puede_partir():
                continue
            # Las dos escrituras van en sudo (revisión adversarial, 2026-11-16). Partir SÍ cambia el total: las camas
            # que quedan solas toman el precio de campaña, que es justamente para lo que se parte. Lo que no puede
            # pasar es que el tope de descuento de la vendedora (dcasa_base/models/sale_order_line.py) mida el pedido
            # ENTRE bajar la cantidad y crear la línea nueva: ahí falta mercancía pero sobra el descuento, y una
            # cotización con un descuento de importe fijo reventaba con «El descuento total pasa del tope», hablando
            # de un descuento que nadie puso. Un tope del programa nunca hace fallar una venta.
            # El tope sí se mide, enterito y con el pedido ya partido: _dcasa_validar_tope_del_pedido (más arriba en
            # este archivo) llama a _dcasa_recalcular_combos ANTES de medir, y esa es la medición que vale.
            interna = cama.with_context(**_interno(sin_recalcular=True))
            sistema = interna.sudo()
            sistema.write({'product_uom_qty': cama.product_uom_qty - sobran})
            # La copia conserva la fecha del precio de la línea (I-B), que la vendedora no puede mandar.
            nueva = sistema.copy({
                'order_id': self.id, 'product_uom_qty': sobran, 'sequence': cama.sequence,
                'dcasa_fecha_precio': cama.dcasa_fecha_precio})
            nueva._dcasa_reponer_precio()
            partio = True
        return partio

    def _dcasa_partir_colchones_web(self, lineas):
        """En el carrito de la tienda, una cama lleva un colchón y los de más van a su precio (la dueña, 2026-12-10):
        si una línea de colchones del combo de la campaña no cabe entera en las camas de la oferta que le quedan libres
        (p. ej. 1 cama y 2 colchones en la misma línea), se parte. Los que caben se quedan en la línea y toman el
        combo; los demás pasan a otra línea del mismo colchón sin combo (la que ya hubiera, o una nueva) a su precio.
        Sin partir, la regla de siempre (``reglas.emparejar_combos``: todo el colchón o nada) dejaba sin combo a los
        dos, y agregar un segundo colchón le quitaba el combo al primero. Partir nunca sube el total: las mismas
        unidades, unas al precio del combo y las demás al precio que ya tenían.

        En todo carrito abierto de la tienda, lo cambie quien lo cambie (el cliente, un empleado que compra en la
        tienda, el cron): una línea con precio a mano no se parte (``_dcasa_se_puede_partir``). Partir lo hace el
        sistema (``sudo``, con el precio del sistema y sin volver a medir el tope a la mitad). ¿Partió?"""
        self.ensure_one()
        if not self._dcasa_carrito_con_combo_de_campana():
            return False
        partio = False
        for _vuelta in range(len(lineas) + 1):
            precios, libres, afines = {}, {}, {}
            self._dcasa_emparejar(lineas, precios=precios, libres=libres, afines=afines)
            corte = None
            for colchon, camas in afines.items():
                cantidad = colchon.product_uom_qty
                if colchon in precios or cantidad <= 1 + _TOLERANCIA \
                        or not float_is_zero(cantidad - round(cantidad), precision_digits=6) \
                        or not colchon._dcasa_se_puede_partir():
                    continue
                # La primera cama de la oferta con lugar, en el orden en que el emparejamiento las prueba.
                libre = next((libres[cama] for cama in camas if libres.get(cama, 0.0) > _TOLERANCIA), 0.0)
                caben = math.floor(libre + _TOLERANCIA)
                if 1 <= caben < round(cantidad):
                    corte = (colchon, caben)
                    break
            if not corte:
                break
            colchon, caben = corte
            resto = round(colchon.product_uom_qty) - caben
            sistema = colchon.with_context(**_interno(sin_recalcular=True)).sudo()
            otra = (lineas - colchon).filtered(
                lambda ln, colchon=colchon, precios=precios: ln.product_id == colchon.product_id
                and ln.product_uom_id == colchon.product_uom_id and ln not in precios and not ln.linked_line_id
                and ln._dcasa_se_puede_partir())[:1]
            sistema.write({'product_uom_qty': caben})
            if otra:
                otra.with_context(**_interno(sin_recalcular=True)).sudo().write(
                    {'product_uom_qty': otra.product_uom_qty + resto})
            else:
                # Con la llave del precio del sistema: la copia lleva el precio de la línea, y sin ella dcasa_base la
                # anotaría como un precio tecleado por el visitante (``dcasa_tocada_por_id``). Nadie lo tecleó.
                nueva = sistema.with_context(**{CLAVE_PRECIO: PRECIO_DEL_SISTEMA}).copy(
                    {'order_id': self.id, 'product_uom_qty': resto, 'sequence': colchon.sequence})
                nueva._dcasa_reponer_precio()
                lineas |= nueva
            partio = True
        return partio

    def _get_update_prices_lines(self):
        """«Actualizar precios» (y todo lo que recalcula la tarifa) en un pedido de la tienda que ya no es carrito: la
        cama y el colchón de un combo de la campaña se quedan como los aceptó el cliente. Solo el colchón congelado y la
        cama a precio de hoy daban una mezcla que nadie vio (revisión del combo en la web, 2026-12-10)."""
        lineas = super()._get_update_prices_lines()
        congeladas = self.env['sale.order.line']
        for orden in self.filtered(lambda o: o.website_id and o._dcasa_pedido_web_cerrado()):
            colchones = orden.order_line.filtered(
                lambda ln: ln.dcasa_combo_cama_id and ln.dcasa_combo_con_precio
                and float_compare(ln.dcasa_combo_precio_campana, 0.0, precision_digits=4) > 0)
            congeladas |= colchones | colchones.dcasa_combo_cama_id
        return lineas - congeladas

    def _dcasa_recalcular_combos(self, sin=None):
        """Deja cada colchón con su cama y su precio al día después de un cambio de líneas.

        Si un colchón entra o sale del precio en combo, su precio se vuelve a calcular (con la tarifa, como al
        escogerlo). La cama y el colchón de un combo con precio en combo quedan marcados ``dcasa_combo_sin_campana``
        (su tarifa, sin la campaña del sitio); si al entrar o salir del combo cambia la regla de tarifa de la cama, su
        precio también se vuelve a calcular (sin campaña de por medio, la cama conserva el precio que tenía). Lo ya
        facturado y las ventas bloqueadas no se tocan. ``sin``: líneas que se van a quitar."""
        if es_interno(self.env, SIN_RECALCULAR):
            return
        vacia = self.env['sale.order.line']
        for orden in self.exists():
            if orden._dcasa_pedido_web_cerrado():
                continue   # lo que el cliente ya aceptó (apartado, pago pendiente, confirmado) no se vuelve a emparejar
            lineas = orden.order_line - (sin or vacia)
            if orden._dcasa_combos_armables() and orden._dcasa_partir_camas(lineas):
                lineas = orden.order_line - (sin or vacia)
            elif not sin and orden._dcasa_partir_colchones_web(lineas):
                lineas = orden.order_line
            uso, precios = {}, {}
            pares = orden._dcasa_emparejar(lineas, uso=uso, precios=precios)
            en_combo = self._dcasa_en_combo(pares, uso, precios)
            for linea in lineas.filtered(lambda ln: not ln.display_type and ln.product_id):
                if linea.qty_invoiced or orden.locked:
                    continue
                cama, con_precio = pares.get(linea, (vacia, False))
                linea.with_context(**_interno(sin_recalcular=True, quitando=(sin or vacia).ids))._dcasa_combo_al_dia(
                    cama, con_precio, linea in en_combo, precios.get(linea, 0.0))

    def _dcasa_combos_ya_al_dia(self):
        """La venta con la marca de que sus combos ya se armaron en este cambio de líneas (dcasa_envios los arma antes
        de revisar la promoción del envío): ``_dcasa_validar_tope_del_pedido`` no los vuelve a armar."""
        return self.with_context(**{COMBOS_AL_DIA: INTERNO})

    def _dcasa_validar_tope_del_pedido(self, antes=None):
        # dcasa_base mide el tope al crear, cambiar o quitar líneas: antes, cada colchón queda con su precio justo
        # (si se quitó la cama, el colchón ya volvió a su precio normal y no se cuenta como rebaja de la vendedora).
        # Una sola vez por cambio: si dcasa_envios ya los puso al día (antes de revisar la promoción del envío), no se
        # repite (revisión del combo en la web, 2026-12-10).
        if not es_interno(self.env, COMBOS_AL_DIA):
            self._dcasa_recalcular_combos()
        return super()._dcasa_validar_tope_del_pedido(antes)

    # --- El carrito de la tienda: el combo de la campaña al día en cada camino que recalcula precios ---------------

    def _recompute_prices(self):
        # La tienda lo llama al cambiar la lista de precios o la posición fiscal (y /shop/payment al rehacer el
        # carrito): los precios salen del emparejamiento, y las marcas del combo quedan al día con ellos.
        resultado = super()._recompute_prices()
        self._dcasa_combo_web_al_dia()
        return resultado

    def _dcasa_campana_al_dia(self, plantillas=None):
        # El cron de la campaña, el checkout (``_check_cart``) y el pago (``_check_cart_is_ready_to_be_paid``): si la
        # campaña empezó o terminó, o Gerencia cambió el combo, el colchón entra o sale del combo y toma su precio.
        resultado = super()._dcasa_campana_al_dia(plantillas)
        self._dcasa_combo_web_al_dia()
        return resultado

    def _dcasa_campana_al_dia_si_hay(self):
        # Aunque ya no quede nada de campaña (Gerencia la empezó de cero), un colchón que estaba en el combo vuelve a su
        # precio antes de cobrar.
        resultado = super()._dcasa_campana_al_dia_si_hay()
        if self and not self._dcasa_campana_hay():
            self._dcasa_combo_web_al_dia()
        return resultado

    def _dcasa_combo_web_al_dia(self):
        """El combo de la campaña de los carritos abiertos de la tienda, al día (y el premio de puntos, si el carrito
        bajó por debajo de él)."""
        for orden in self.exists().filtered(lambda o: o._dcasa_carrito_con_combo_de_campana()):
            total = orden.amount_total
            orden._dcasa_recalcular_combos()
            if hasattr(orden, '_dcasa_limpiar_premios_web') \
                    and orden.currency_id.compare_amounts(orden.amount_total, total):
                orden._dcasa_limpiar_premios_web()

    def _dcasa_ahorro_combos(self):
        """Lo que el cliente ahorra por los combos de esta venta (sin ITBMS, como los precios del papel)."""
        self.ensure_one()
        return sum(linea.dcasa_combo_ahorro for linea in self.order_line if linea.dcasa_combo_con_precio)

    # ------------------------------------------------------------------
    # Panel «Armar combo» (pantalla de la cotización y Brian)
    # ------------------------------------------------------------------

    def action_dcasa_armar_combo(self):
        """Botón «Armar combo» de la cotización: abre el panel encima de la cotización."""
        self.ensure_one()
        self._dcasa_combo_exigir_editable()
        return {
            'type': 'ir.actions.client', 'tag': 'dcasa_armar_combo', 'target': 'new',
            'name': self.env._('Armar combo cama + colchón'),
            'params': {'order_id': self.id},
            'context': {'dialog_size': 'extra-large', 'footer': False},
        }

    def _dcasa_combo_exigir_editable(self):
        self.ensure_one()
        self.check_access('write')
        if self.website_id:
            raise UserError(self.env._('Este pedido es de la tienda en línea: el combo se arma en una cotización.'))
        if self.state not in ('draft', 'sent') or self.locked:
            raise UserError(self.env._(
                '%s ya no es una cotización: los combos se arman antes de confirmar la venta.', self.name))

    def _dcasa_combo_variante(self, producto_id, tipo):
        variante = self.env['product.product'].browse(int(producto_id or 0)).exists()
        if not variante or variante.dcasa_tipo_combo != tipo or not variante.sale_ok:
            raise UserError(self.env._(
                'Ese producto ya no está a la venta como %s. Vuelve a buscarlo.',
                dict(TIPOS).get(tipo, tipo).lower()))
        return variante

    def _dcasa_combo_linea(self, linea_id, tipo):
        linea = self.order_line.filtered(lambda ln: ln.id == int(linea_id or 0))
        if not linea or linea.product_id.dcasa_tipo_combo != tipo:
            raise UserError(self.env._('Esa línea ya no está en la cotización: vuelve a abrir «Armar combo».'))
        return linea

    @staticmethod
    def _dcasa_combo_cantidad(cantidad):
        try:
            cantidad = 1 if cantidad is None or cantidad is False else int(cantidad)
        except (TypeError, ValueError):
            cantidad = 0
        if not 1 <= cantidad <= MAX_CANTIDAD:
            raise UserError(f'La cantidad de combos va de 1 a {MAX_CANTIDAD}.')
        return cantidad

    def _dcasa_combo_producto(self, variante, gerencia=False, sin_campana=None, fecha=None, cama=None):
        """Una cama o un colchón como lo pinta el panel: foto, nombre, medida, precio, disponibles y características.

        ``precio`` es SIEMPRE lo que esa pieza costaría suelta ese día: si hay precio de campaña, ese. Antes las camas
        y los colchones con precio en combo se pintaban sin la campaña, así que durante una oferta el panel le mostraba
        a la vendedora un precio que ese día no se practicaba (la web decía otro) y un «ahorro» que no existía. El
        precio que se va a cobrar lo decide la regla del par (``_dcasa_marcar_combos_que_encarecen``), no esta
        pantalla. ``sin_campana`` y ``fecha``: los de una línea que ya está en la cotización. ``cama``: la cama con que
        se mira un colchón (si su combo de la campaña lo incluye, sale ese precio en combo)."""
        detalle = [texto for texto in (variante.dcasa_medidas, (variante.description_sale or '').strip()) if texto]
        fila = {
            'id': variante.id,
            'nombre': variante.with_context(display_default_code=False).display_name,
            'codigo': variante.default_code or '',
            'medida': variante.dcasa_medida or '',
            'disponibles': variante.free_qty if variante.is_storable else None,
            'caracteristicas': ' · '.join(detalle)[:220],
            'imagen': f'/web/image/product.product/{variante.id}/image_256' if variante.image_128 else '',
            **self._dcasa_combo_precios(variante, sin_campana=sin_campana, fecha=fecha, cama=cama),
        }
        if gerencia and variante.dcasa_combo:
            # Texto del Excel («Combo con colchón $349.99»): solo de referencia para Gerencia, nunca para calcular.
            fila['referencia_excel'] = variante.dcasa_combo
        return fila

    def _dcasa_combo_precios(self, variante, sin_campana=None, fecha=None, cama=None):
        """Los precios de una pieza en esta venta: ``{'precio'}`` (lo que costaría suelta ese día) y, si es colchón,
        ``{'precio_combo', 'ahorro'}`` (con su cama: el combo de la campaña de ``cama`` si lo incluye, marcado
        ``'oferta'``; si no, su precio en combo de siempre) o ``precio_combo`` ``None`` y ahorro 0. El mismo cálculo
        para el panel «Armar combo» de la cotización y para el bloque del combo de la ficha de la tienda
        (models/combo_web.py): el ahorro que ve el cliente en la web es el que ve la vendedora."""
        fila = {'precio': variante._dcasa_combo_precio_normal(self, sin_campana=bool(sin_campana), fecha=fecha)}
        if variante.dcasa_tipo_combo != 'colchon':
            return fila
        compania = self.company_id or self.env.company
        precio_combo = compania.currency_id._convert(
            variante.dcasa_precio_combo, self.currency_id or compania.currency_id, compania,
            self.date_order or fields.Datetime.now())
        oferta = cama._dcasa_oferta_de_combo(self, fecha) if cama else None
        if oferta and variante.id in oferta['colchones']:
            moneda = self.currency_id or compania.currency_id
            de_campana = moneda.round(oferta['total'] - oferta['cama'])
            if de_campana > 0 and float_compare(de_campana, fila['precio'], precision_digits=2) < 0:
                precio_combo = de_campana
                fila['oferta'] = True
        if precio_combo > 0 and float_compare(precio_combo, fila['precio'], precision_digits=2) < 0:
            fila.update({'precio_combo': precio_combo, 'ahorro': fila['precio'] - precio_combo})
        else:
            fila.update({'precio_combo': None, 'ahorro': 0.0})
        return fila

    def _dcasa_combo_linea_panel(self, linea):
        # También aquí el «precio» de referencia es lo que costaría suelta ese día: lo que se cobra va en
        # ``precio_linea``, y un precio de referencia que no se practica es un precio inventado.
        cama = linea.dcasa_combo_cama_id.product_id if linea.dcasa_combo_cama_id else None
        fila = self._dcasa_combo_producto(linea.product_id, fecha=linea._get_order_date(), cama=cama)
        fila.update({
            'linea_id': linea.id,
            'cantidad': linea.product_uom_qty,
            'precio_linea': linea.price_unit,
            'descuento': linea.discount,
            'subtotal': linea.price_subtotal,
            'con_precio': linea.dcasa_combo_con_precio,
            'ahorro_linea': linea.dcasa_combo_ahorro if linea.dcasa_combo_con_precio else 0.0,
        })
        return fila

    def dcasa_combo_panel(self):
        """Lo que muestra el panel: los combos de la cotización, las camas sin colchón y los colchones sueltos."""
        self.ensure_one()
        self.check_access('read')
        pares = self._dcasa_emparejar()
        solas = self._dcasa_camas_solas_con_campana() if self._dcasa_combos_armables() else {}
        por_cama = {}
        for colchon, (cama, _con_precio) in pares.items():
            por_cama.setdefault(cama, self.env['sale.order.line'])
            por_cama[cama] |= colchon
        lineas = self.order_line.filtered(
            lambda ln: not ln.display_type and not ln.combo_item_id and ln.product_id.type != 'combo')
        combos, camas_solas, colchones_sueltos = [], [], []
        for linea in lineas.sorted(lambda ln: (ln.sequence, ln.id)):
            tipo = linea.product_id.dcasa_tipo_combo
            if tipo == 'cama' and linea in por_cama:
                colchones = por_cama[linea].sorted(lambda ln: (ln.sequence, ln.id))
                piezas = linea | colchones
                fila_cama = self._dcasa_combo_linea_panel(linea)
                if linea in solas:
                    fila_cama['aviso'] = linea._dcasa_aviso_camas_solas(solas[linea])
                combos.append({
                    'cama': fila_cama,
                    'colchones': [self._dcasa_combo_linea_panel(c) for c in colchones],
                    'total': sum(piezas.mapped('price_subtotal')),
                    'ahorro': sum(c.dcasa_combo_ahorro for c in colchones if c.dcasa_combo_con_precio),
                })
            elif tipo == 'cama':
                camas_solas.append(self._dcasa_combo_linea_panel(linea))
            elif tipo == 'colchon' and linea not in pares:
                fila = self._dcasa_combo_linea_panel(linea)
                fila['motivo'] = (self.env._('Falta la medida de este colchón: pídele a Gerencia que la ponga.')
                                  if not linea.product_id.dcasa_medida else
                                  self.env._('Va a precio normal: no hay una cama %s libre en esta cotización.',
                                             linea.product_id.dcasa_medida))
                colchones_sueltos.append(fila)
        return {
            'orden': {'id': self.id, 'nombre': self.name, 'cliente': self.partner_id.display_name or '',
                      'moneda_id': self.currency_id.id,
                      'editable': self.state in ('draft', 'sent') and not self.locked and not self.website_id},
            'combos': combos,
            'camas_solas': camas_solas,
            'colchones_sueltos': colchones_sueltos,
            'ahorro_total': self._dcasa_ahorro_combos(),
            'medidas': list(reglas.TAMANOS),
        }

    def dcasa_combo_camas(self, texto='', medida=''):
        """Buscador de camas del panel: por nombre, código o medida («cama king»). Las que tienen existencia
        primero."""
        self.ensure_one()
        self.check_access('read')
        dominio = [('dcasa_tipo_combo', '=', 'cama'), ('sale_ok', '=', True), ('type', '!=', 'combo')]
        if medida in reglas.TAMANOS:
            dominio.append(('dcasa_medida', '=', medida))
        texto = ' '.join(str(texto or '').split())[:80]
        if texto:
            dominio.append(('display_name', 'ilike', texto))
        camas = self.env['product.product'].search(dominio, limit=MAX_BUSCAR)
        gerencia = _puede_cambiar_precios(self.env)
        filas = [self._dcasa_combo_producto(cama, gerencia) for cama in camas]
        filas.sort(key=lambda f: (0 if f['disponibles'] is None or f['disponibles'] > 0 else 1, f['nombre'].lower()))
        return {'camas': filas[:MAX_RESULTADOS], 'hay_mas': len(filas) > MAX_RESULTADOS}

    def dcasa_combo_colchones(self, cama_id, todos=False):
        """Los colchones de la medida de la cama, con existencia (``todos``: también los agotados), con su precio
        normal, su precio en combo y el ahorro. Primero los que tienen precio en combo."""
        self.ensure_one()
        self.check_access('read')
        cama = self._dcasa_combo_variante(cama_id, 'cama')
        gerencia = _puede_cambiar_precios(self.env)
        respuesta = {'cama': self._dcasa_combo_producto(cama, gerencia), 'colchones': [], 'agotados': 0,
                     'falta_medida': not cama.dcasa_medida}
        if not cama.dcasa_medida:
            return respuesta
        con_existencia = cama._dcasa_combo_colchones()
        colchones = cama._dcasa_combo_colchones(todos=True) if todos else con_existencia
        # Los del combo de la campaña de esta cama salen siempre (aunque estén agotados: se venden y se avisa).
        if cama._dcasa_oferta_de_combo(self):
            colchones |= cama.product_tmpl_id.sudo().dcasa_campana_combo_colchon_ids.filtered(
                lambda c: c.sale_ok and c.dcasa_medida == cama.dcasa_medida).with_env(self.env)
        filas = [self._dcasa_combo_producto(colchon, cama=cama) for colchon in colchones]
        filas.sort(key=lambda f: (0 if f.get('oferta') else 1, 0 if f['precio_combo'] else 1,
                                  f['precio_combo'] or f['precio'],
                                  0 if f['imagen'] else 1, f['nombre'].lower()))
        respuesta.update({'colchones': filas[:MAX_RESULTADOS],
                          'agotados': 0 if todos else len(cama._dcasa_combo_colchones(todos=True) - con_existencia)})
        return respuesta

    def dcasa_combo_agregar(self, cama_id=False, colchon_id=False, cantidad=1, cama_linea_id=False):
        """Agrega el combo: la cama y, debajo, el colchón a precio en combo. Con ``cama_linea_id``, solo el colchón
        para una cama que ya está en la cotización (tantos como lleva esa cama)."""
        self._dcasa_combo_exigir_editable()
        colchon = self._dcasa_combo_variante(colchon_id, 'colchon')
        Linea = self.env['sale.order.line']
        if cama_linea_id:
            cama_linea = self._dcasa_combo_linea(cama_linea_id, 'cama')
            cama = cama_linea.product_id
            cantidad = cama_linea.product_uom_qty
            secuencia = cama_linea.sequence
        else:
            cama = self._dcasa_combo_variante(cama_id, 'cama')
            cantidad = self._dcasa_combo_cantidad(cantidad)
            secuencia = max(self.order_line.mapped('sequence') or [0]) + 1
            cama_linea = Linea
        self._dcasa_combo_misma_medida(cama, colchon)
        if not cama_linea:
            cama_linea = Linea.create({'order_id': self.id, 'product_id': cama.id, 'product_uom_qty': cantidad,
                                       'sequence': secuencia})
        Linea.create({'order_id': self.id, 'product_id': colchon.id, 'sequence': secuencia,
                      'product_uom_qty': cantidad * max(cama.dcasa_colchones_por_cama, 1),
                      'dcasa_combo_cama_id': cama_linea.id})
        return self.dcasa_combo_panel()

    def _dcasa_combo_misma_medida(self, cama, colchon):
        if not cama.dcasa_medida:
            raise UserError(self.env._('Falta la medida de «%s»: pídele a Gerencia que la ponga.', cama.display_name))
        if colchon.dcasa_medida != cama.dcasa_medida:
            raise UserError(self.env._(
                'El colchón «%(colchon)s» es %(medida_colchon)s y la cama es %(medida_cama)s: escoge un colchón de la '
                'misma medida.', colchon=colchon.display_name, medida_colchon=colchon.dcasa_medida or '¿?',
                medida_cama=cama.dcasa_medida))

    def dcasa_combo_cambiar(self, cama_linea_id, cama_id=False, colchon_id=False, colchon_linea_id=False):
        """Cambia la cama y/o el colchón de un combo de la cotización. El precio de cada pieza se vuelve a calcular
        (el colchón vuelve a su precio en combo o normal según su nueva cama)."""
        self._dcasa_combo_exigir_editable()
        cama_linea = self._dcasa_combo_linea(cama_linea_id, 'cama')
        colchon_linea = self._dcasa_combo_linea(colchon_linea_id, 'colchon') if colchon_linea_id \
            else cama_linea.dcasa_combo_colchon_ids.sorted('sequence')[:1]
        cama = self._dcasa_combo_variante(cama_id, 'cama') if cama_id else cama_linea.product_id
        colchon = self._dcasa_combo_variante(colchon_id, 'colchon') if colchon_id else colchon_linea.product_id
        if colchon:
            self._dcasa_combo_misma_medida(cama, colchon)
        if cama != cama_linea.product_id:
            cama_linea.write({'product_id': cama.id})
            cama_linea._dcasa_reponer_precio()
        if colchon_linea and colchon != colchon_linea.product_id:
            colchon_linea.write({'product_id': colchon.id, 'dcasa_combo_cama_id': cama_linea.id})
            colchon_linea._dcasa_reponer_precio()
            self._dcasa_recalcular_combos()
        return self.dcasa_combo_panel()

    def dcasa_combo_quitar(self, cama_linea_id, colchon_linea_id=False):
        """Quita el combo: la cama y su colchón (o solo ese colchón, si se dice cuál)."""
        self._dcasa_combo_exigir_editable()
        if colchon_linea_id and not cama_linea_id:
            self._dcasa_combo_linea(colchon_linea_id, 'colchon').unlink()
            return self.dcasa_combo_panel()
        cama_linea = self._dcasa_combo_linea(cama_linea_id, 'cama')
        colchones = self._dcasa_combo_linea(colchon_linea_id, 'colchon') if colchon_linea_id \
            else cama_linea.dcasa_combo_colchon_ids
        (cama_linea | colchones).unlink()
        return self.dcasa_combo_panel()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_combo_cama_id = fields.Many2one(
        'sale.order.line', string='En combo con', ondelete='set null', copy=False, readonly=True,
        index='btree_not_null', help='La cama de esta misma venta con la que va este colchón (la pone el sistema).')
    dcasa_combo_colchon_ids = fields.One2many('sale.order.line', 'dcasa_combo_cama_id', string='Colchones del combo')
    dcasa_combo_con_precio = fields.Boolean(
        string='Con precio en combo', copy=False, readonly=True,
        help='El colchón va con una cama de su medida y lleva el precio en combo que puso Gerencia.')
    dcasa_combo_ahorro_unitario = fields.Float(
        string='Ahorro por unidad', digits='Product Price', copy=False, readonly=True,
        help='Precio normal menos precio en combo de una unidad (sin ITBMS), al momento de armar el combo.')
    dcasa_combo_sin_campana = fields.Boolean(
        string='Combo sin precio de campaña', copy=False, readonly=True,
        help='La cama o el colchón van en un combo con precio en combo: no toman el precio de campaña del sitio (los '
             'combos son inamovibles), salvo que la campaña diga que también rebaja los combos. Lo pone el sistema.')
    dcasa_combo_precio_campana = fields.Float(
        string='Precio en el combo de la campaña', digits='Product Price', copy=False, readonly=True,
        help='El colchón va con una cama de la oferta de combo de la campaña: este es su precio por unidad (sin '
             'ITBMS), el total del combo menos el precio de campaña de la cama. Lo pone el sistema.')
    dcasa_combo_ahorro = fields.Monetary(
        string='Ahorro del combo', compute='_compute_dcasa_combo', currency_field='currency_id')
    dcasa_combo_texto = fields.Char(string='Combo', compute='_compute_dcasa_combo')

    @api.depends('dcasa_combo_cama_id', 'dcasa_combo_colchon_ids', 'dcasa_combo_con_precio',
                 'dcasa_combo_ahorro_unitario', 'product_uom_qty', 'currency_id')
    def _compute_dcasa_combo(self):
        solas_por_orden = {}
        for linea in self:
            ahorro = linea.dcasa_combo_ahorro_unitario * linea.product_uom_qty if linea.dcasa_combo_con_precio else 0.0
            linea.dcasa_combo_ahorro = ahorro
            moneda = linea.currency_id or linea.company_id.currency_id or self.env.company.currency_id
            if linea.dcasa_combo_cama_id:
                if not linea.dcasa_combo_con_precio:
                    linea.dcasa_combo_texto = self.env._('Combo · sin precio en combo')
                elif ahorro > 0:
                    linea.dcasa_combo_texto = self.env._('Combo · ahorras %s', _moneda(moneda, ahorro))
                else:
                    linea.dcasa_combo_texto = self.env._('Combo')
            elif linea.dcasa_combo_colchon_ids or linea.dcasa_combo_sin_campana:
                # Una línea de varias camas con colchón solo para algunas, que no se pudo partir: que se vea.
                orden = linea.order_id
                if orden not in solas_por_orden:
                    solas_por_orden[orden] = orden._dcasa_camas_solas_con_campana() \
                        if orden and orden._dcasa_combos_armables() else {}
                sobran = solas_por_orden[orden].get(linea)
                linea.dcasa_combo_texto = self.env._(
                    'Combo · %(sobran)s cama(s) sin colchón: pásalas a otra línea para el precio de campaña',
                    sobran=sobran) if sobran else self.env._('Combo')
            else:
                linea.dcasa_combo_texto = False

    # --- Precio -----------------------------------------------------------------------

    # Con la fecha del precio de la línea (website_dcasa): si cambia («Poner precios de hoy»), cambia la regla.
    @api.depends('dcasa_combo_sin_campana', 'dcasa_fecha_precio')
    def _compute_pricelist_item_id(self):
        # Una pieza de un combo con precio en combo: la regla de su tarifa sin las de la campaña del sitio. De esta
        # regla salen su precio, su descuento y su precio autorizado (el tope de la vendedora, dcasa_base).
        en_combo = self.filtered('dcasa_combo_sin_campana')
        super(SaleOrderLine, self - en_combo)._compute_pricelist_item_id()
        if en_combo:
            super(SaleOrderLine, en_combo.with_context(**{COMBO_SIN_CAMPANA: INTERNO}))._compute_pricelist_item_id()

    def _dcasa_combo_al_dia(self, cama, con_precio, sin_campana, precio_campana=0.0):
        """Deja esta línea con su cama, su precio en combo y su marca «sin campaña» (``_dcasa_recalcular_combos``, que
        la llama con las banderas internas puestas). ``precio_campana``: el del combo de la campaña (0 si no)."""
        self.ensure_one()
        vals = {}
        if self.dcasa_combo_cama_id != cama:
            vals['dcasa_combo_cama_id'] = cama.id
        if self.dcasa_combo_con_precio != con_precio:
            vals['dcasa_combo_con_precio'] = con_precio
        if float_compare(self.dcasa_combo_precio_campana, precio_campana, precision_digits=4):
            vals['dcasa_combo_precio_campana'] = precio_campana
        precio_antes = regla_antes = None
        if self.dcasa_combo_sin_campana != sin_campana:
            vals['dcasa_combo_sin_campana'] = sin_campana
            if not self.is_downpayment:
                regla_antes = self.pricelist_item_id
                precio_antes = self._get_display_price()
        if vals:
            self.write(vals)
        # Al entrar o salir del combo, la pieza se recalcula si con eso cambia su precio de tarifa (se comparan precios:
        # con una tarifa basada en otra, la regla es la misma y el precio no).
        moneda = self.currency_id or self.order_id.currency_id
        cambio_el_precio = precio_antes is not None and bool(
            moneda.compare_amounts(self._get_display_price(), precio_antes))
        # Un precio que la vendedora negoció a mano NO se pisa porque la cama entre o salga del combo (revisión
        # adversarial, 2026-11-16): el cliente ya tiene esa cotización. Lo del colchón que entra o sale del precio en
        # combo se queda como estaba (es lo documentado desde que existe el combo armado).
        # Entrar o salir del combo de la campaña (o que cambie su precio) es como entrar o salir del precio en combo.
        if (('dcasa_combo_con_precio' in vals or 'dcasa_combo_precio_campana' in vals
             or (cambio_el_precio and not self._dcasa_precio_a_mano()))
                and not self.is_downpayment):
            self._dcasa_reponer_precio()
            if regla_antes is not None and (regla_antes._show_discount() or self.pricelist_item_id._show_discount()):
                self._compute_discount()   # una regla en % de la tarifa sale como descuento
        ahorro = self._dcasa_ahorro_unitario_combo() if con_precio else 0.0
        if float_compare(self.dcasa_combo_ahorro_unitario, ahorro, precision_digits=4):
            self.write({'dcasa_combo_ahorro_unitario': ahorro})

    def _dcasa_sin_campana_si_combo(self):
        """La línea con la bandera de la tarifa sin campaña si es pieza de un combo (para una tarifa basada en otra:
        la regla de la línea calcula su base con la otra tarifa, y esa también va sin campaña)."""
        if self.dcasa_combo_sin_campana and not es_interno(self.env, COMBO_SIN_CAMPANA):
            return self.with_context(**{COMBO_SIN_CAMPANA: INTERNO})
        return self

    def _get_pricelist_price(self):
        linea = self._dcasa_sin_campana_si_combo()
        if linea is self:
            return super()._get_pricelist_price()
        return super(SaleOrderLine, linea)._get_pricelist_price()

    def _get_pricelist_price_before_discount(self):
        linea = self._dcasa_sin_campana_si_combo()
        if linea is self:
            return super()._get_pricelist_price_before_discount()
        return super(SaleOrderLine, linea)._get_pricelist_price_before_discount()

    def _dcasa_la_campana_cambia_el_precio(self):
        """¿El precio de tarifa de esta línea cambia con o sin la campaña del sitio (en su fecha)?"""
        self.ensure_one()
        orden = self.order_id
        if not orden.pricelist_id or not self.product_id:
            return False
        fecha = self._get_order_date()
        con = self.product_id._dcasa_combo_precio_normal(orden, sin_campana=False, fecha=fecha)
        sin = self.product_id._dcasa_combo_precio_normal(orden, sin_campana=True, fecha=fecha)
        return bool((self.currency_id or orden.currency_id).compare_amounts(con, sin))

    def _dcasa_precio_a_mano(self):
        """¿Alguien le puso el precio a mano a esta línea? Odoo guarda en ``technical_price_unit`` el precio que puso
        el sistema: si ya no coinciden, el de la línea lo escribió una persona y no se pisa."""
        self.ensure_one()
        moneda = self.currency_id or self.order_id.currency_id
        # Primero el precio: si está por recalcularse (se acaba de cambiar la cantidad), su cálculo pone también
        # ``technical_price_unit``. Leído al revés, se comparaba la copia vieja con el precio nuevo y la línea parecía
        # «a mano» (el carrito no partía la línea de colchones al agregar el segundo; 2026-12-10).
        precio = self.price_unit
        return bool(moneda.compare_amounts(self.technical_price_unit, precio))

    def _dcasa_se_puede_partir(self):
        """¿Se puede partir esta línea de camas sin riesgo? Sin facturar ni entregar, en la unidad del producto y al
        precio que puso el sistema (un precio a mano no se reparte)."""
        self.ensure_one()
        return bool(not self.display_type and not self.is_downpayment and not self.combo_item_id
                    and not self.qty_invoiced and not self.qty_delivered
                    and self.product_uom_id == self.product_id.uom_id
                    and not self._dcasa_precio_a_mano())

    def _dcasa_aviso_camas_solas(self, sobran):
        return self.env._(
            'Esta línea tiene %(sobran)s cama(s) sin colchón: van sin el precio de campaña. Pásalas a otra línea para '
            'que lo tomen.', sobran=sobran)

    def _dcasa_combo_en_moneda(self):
        """El precio en combo del producto de esta línea, en la moneda de la venta y sin ITBMS (sin mirar si hay cama
        libre). 0 si el producto no tiene precio en combo."""
        self.ensure_one()
        producto = self.product_id
        if not producto or producto.dcasa_precio_combo <= 0:
            return 0.0
        compania = self.company_id or self.order_id.company_id or self.env.company
        moneda = self.currency_id or compania.currency_id
        fecha = (self.order_id and self.order_id.date_order) or fields.Datetime.now()
        return compania.currency_id._convert(producto.dcasa_precio_combo, moneda, compania, fecha, round=False)

    def _dcasa_precios_con_y_sin_campana(self):
        """``(con campaña, sin campaña)`` de esta línea, por unidad, en la moneda de la venta y sin ITBMS.

        Se calculan pidiéndole el precio a la tarifa (``_dcasa_combo_precio_normal``), que vuelve a escoger la regla
        cada vez. NO se usa ``pricelist_item_id``: ese campo se calcula a partir del campo guardado
        ``dcasa_combo_sin_campana`` y no depende del contexto, así que en una línea que ya estaba en un combo
        devolvería siempre el precio sin campaña (revisión adversarial, 2026-11-16)."""
        self.ensure_one()
        orden = self.order_id
        if not orden or not orden.pricelist_id or not self.product_id:
            return 0.0, 0.0
        fecha = self._get_order_date()
        con = self.product_id._dcasa_combo_precio_normal(orden, sin_campana=False, fecha=fecha)
        sin = self.product_id._dcasa_combo_precio_normal(orden, sin_campana=True, fecha=fecha)
        return con, sin

    def _dcasa_pierde_por_la_campana(self):
        """Lo que esta cama PIERDE por unidad al entrar a un combo: su precio de campaña se queda fuera."""
        self.ensure_one()
        con, sin = self._dcasa_precios_con_y_sin_campana()
        return max(sin - con, 0.0)

    def _dcasa_gana_por_el_combo(self):
        """Lo que este colchón GANA por unidad al entrar a un combo: lo que pagaría suelto (con su precio de campaña)
        menos su precio en combo. Negativo si la campaña ya lo dejaba más barato que el combo."""
        self.ensure_one()
        con, _sin = self._dcasa_precios_con_y_sin_campana()
        return con - self._dcasa_combo_en_moneda()

    def _dcasa_oferta_de_combo(self):
        """El combo de la campaña de la cama de esta línea, en su fecha de precio (``_dcasa_oferta_de_combo`` de la
        variante), o ``None``."""
        self.ensure_one()
        if not self.product_id or self.product_uom_id != self.product_id.uom_id:
            return None
        return self.product_id._dcasa_oferta_de_combo(self.order_id, self._get_order_date())

    def _dcasa_oferta_con_su_precio(self, oferta):
        """En el carrito de la tienda, la oferta del combo con el precio que la cama TIENE en su línea (el que ve el
        cliente), no el de campaña de hoy: si Gerencia cambia el precio de campaña con la cama ya en el carrito, el
        colchón se calcula contra lo que se cobra y el par suma el total del combo hasta que el cron o el checkout
        ponen la cama al día (revisión del combo en la web, 2026-12-10). Un precio a mano o con descuento: el de
        campaña, como siempre."""
        self.ensure_one()
        moneda = self.currency_id or self.order_id.currency_id
        if self.discount or self._dcasa_precio_a_mano() or moneda.compare_amounts(self.price_unit, 0.0) <= 0:
            return oferta
        return {**oferta, 'cama': self.price_unit}

    def _dcasa_precio_combo(self):
        """El precio en combo que le toca a esta línea (moneda de la venta, sin ITBMS) o ``None``: es un colchón con
        precio en combo (o de la oferta de combo de la campaña de una cama de la venta), en la venta hay una cama libre
        de su medida y la campaña no lo deja más barato suelto."""
        self.ensure_one()
        producto = self.product_id
        if es_interno(self.env, SIN_PRECIO_COMBO) or not self.order_id or not producto \
                or producto.dcasa_tipo_combo != 'colchon':
            return None
        if self.order_id._dcasa_pedido_web_cerrado():
            # Un pedido de la tienda que ya no es carrito no se vuelve a emparejar: si el colchón se cobró en el combo
            # de la campaña, un «Actualizar precios» lo deja en ese mismo precio (el que vio y aceptó el cliente).
            if self.dcasa_combo_con_precio and self.dcasa_combo_cama_id \
                    and float_compare(self.dcasa_combo_precio_campana, 0.0, precision_digits=4) > 0:
                return self.dcasa_combo_precio_campana
            return None
        quitando = _quitando(self.env)
        lineas = self.order_id.order_line.filtered(lambda ln: ln.id not in quitando)
        if self not in lineas:
            lineas |= self
        propio = producto.dcasa_precio_combo > 0
        if not propio and not any(
                producto in ln.product_id.product_tmpl_id.sudo().dcasa_campana_combo_colchon_ids
                for ln in lineas if ln.product_id.dcasa_tipo_combo == 'cama'):
            return None
        precios = {}
        par = self.order_id._dcasa_emparejar(lineas, precios=precios).get(self)
        if not par or not par[1]:
            return None
        if self in precios:
            return precios[self]
        return self._dcasa_combo_en_moneda() if propio else None

    def _get_display_price(self):
        precio = super()._get_display_price()
        combo = self._dcasa_precio_combo()
        # Si la tarifa ya da un precio menor, se queda el de la tarifa: el combo nunca encarece.
        return combo if combo is not None and combo < precio else precio

    def _dcasa_con_impuestos(self, precio):
        linea = self.with_company(self.company_id)
        return linea.product_id._get_tax_included_unit_price_from_price(
            precio,
            product_taxes=linea.product_id.taxes_id._filter_taxes_by_company(linea.company_id),
            fiscal_position=linea.order_id.fiscal_position_id,
        )

    def _dcasa_precio_autorizado(self):
        """El precio en combo lo autorizó Gerencia: no cuenta como rebaja de la vendedora (sí lo que rebaje encima).

        Y entrar al combo nunca SUBE lo autorizado (revisión adversarial, 2026-11-16): si subiera, una cama rebajada
        al máximo con su precio de campaña pasaría a estar rebajada el doble al armarle el combo, sin aviso ninguno,
        porque las banderas del emparejamiento no vuelven a disparar la medición del tope. Se topa con lo que la
        pieza pagaría suelta ese día."""
        autorizado = super()._dcasa_precio_autorizado()
        if self.dcasa_combo_sin_campana:
            con_campana, _sin = self._dcasa_precios_con_y_sin_campana()
            if con_campana > 0:
                autorizado = min(autorizado, self._dcasa_con_impuestos(con_campana))
        combo = self._dcasa_precio_combo()
        if combo is None:
            return autorizado
        return min(autorizado, self._dcasa_con_impuestos(combo))

    def _dcasa_reponer_precio(self):
        """El precio de la línea como lo calcula Odoo al escoger el producto (tarifa y precio en combo). Con
        ``sale_write_from_compute``: si no, Odoo descarta el ``technical_price_unit`` y la línea queda como «precio a
        mano» (ya no se recalcularía nunca más)."""
        for linea in self:
            linea.with_context(sale_write_from_compute=True, **{CLAVE_PRECIO: PRECIO_DEL_SISTEMA})._reset_price_unit()

    def _dcasa_ahorro_unitario_combo(self):
        """Lo que de verdad ahorra una unidad en el combo, en la misma base que ``price_unit``.

        Se mide contra lo que el cliente pagaría por esa pieza SUELTA ESE DÍA: si hay precio de campaña, ese; si no,
        el normal. Antes se medía contra el precio sin campaña, así que durante una campaña el papel imprimía un
        «precio normal» que ese día no se practicaba y un ahorro mayor que el real (regla de marca: no inventar
        precios; revisión adversarial, 2026-11-16)."""
        self.ensure_one()
        normal = self.with_context(**_interno(sin_precio_combo=True))._get_display_price()
        con_campana, _sin = self._dcasa_precios_con_y_sin_campana()
        if con_campana > 0:
            normal = min(normal, con_campana)
        combo = self._get_display_price()
        return max(self._dcasa_con_impuestos(normal) - self._dcasa_con_impuestos(combo), 0.0)

    # --- Guardar ----------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        # Lo que pone el emparejamiento no se manda desde afuera (lo vuelve a poner al medir el tope, enseguida).
        if not es_interno(self.env, SIN_RECALCULAR):
            vals_list = [{campo: valor for campo, valor in vals.items() if campo not in CAMPOS_DEL_SISTEMA}
                         for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if CAMPOS_DEL_SISTEMA & set(vals) and not es_interno(self.env, SIN_RECALCULAR):
            # Escrito desde afuera (la pantalla, RPC, Brian): no se guarda. Lo pone solo el emparejamiento.
            vals = {campo: valor for campo, valor in vals.items() if campo not in CAMPOS_DEL_SISTEMA}
            if not vals:
                return True
        resultado = super().write(vals)
        # El tope (dcasa_base) ya recalculó los combos si cambió el producto, la cantidad o el precio; el orden de
        # las líneas y la cama preferida no los mide el tope.
        if CAMPOS_DE_EMPAREJAR & set(vals) and not es_interno(self.env, SIN_RECALCULAR):
            self.order_id._dcasa_recalcular_combos()
        return resultado

    def unlink(self):
        # Antes de quitar la cama, su colchón vuelve a su precio normal: así el tope del pedido, que se mide al
        # quitar, ya ve el precio justo.
        ordenes = self.order_id
        if not es_interno(self.env, SIN_RECALCULAR):
            ordenes._dcasa_recalcular_combos(sin=self)
        return super().unlink()

    def _prepare_invoice_line(self, **optional_values):
        valores = super()._prepare_invoice_line(**optional_values)
        if self.display_type:
            return valores
        if self.dcasa_combo_cama_id:
            valores['dcasa_combo_rol'] = 'colchon'
            valores['dcasa_combo_ahorro_unitario'] = self.dcasa_combo_ahorro_unitario \
                if self.dcasa_combo_con_precio else 0.0
        elif self.dcasa_combo_colchon_ids:
            valores['dcasa_combo_rol'] = 'cama'
        return valores

    def _dcasa_texto_combo(self):
        """«Combo cama + colchón» en las dos piezas, para el papel y la página del cliente (lo que se descuenta va en
        su propio renglón: ``_dcasa_combo_en_papel``)."""
        self.ensure_one()
        if not (self.dcasa_combo_cama_id or self.dcasa_combo_colchon_ids):
            return ''
        return self.env._('Combo cama + colchón')

    def _dcasa_combo_web_texto(self):
        """Lo que dice el colchón en el carrito y en el resumen del pago de la tienda cuando va en el combo de la
        campaña: «Combo de la Oferta de Reyes Magos · te ahorras $29.99». El ahorro es el mismo del papel de la
        cotización (``dcasa_combo_ahorro``: contra el colchón suelto ese día, sin ITBMS como los precios de la
        tienda). ``''`` si la línea no va en ese combo."""
        self.ensure_one()
        orden = self.order_id
        if self.display_type or not orden.website_id or not self.dcasa_combo_cama_id \
                or not self.dcasa_combo_con_precio \
                or float_compare(self.dcasa_combo_precio_campana, 0.0, precision_digits=4) <= 0:
            return ''
        nombre = orden.website_id._dcasa_campana_combo_nombre()
        moneda = self.currency_id or orden.currency_id
        ahorro = self.dcasa_combo_ahorro
        if moneda and moneda.compare_amounts(ahorro, 0.0) > 0:
            return self.env._('%(combo)s · te ahorras %(ahorro)s', combo=nombre, ahorro=_moneda(moneda, ahorro))
        return nombre

    def _dcasa_combo_en_papel(self, campo_importe='price_subtotal'):
        """El colchón de un combo en el papel: ``{'precio', 'importe', 'descuento'}`` o ``False`` (ver
        ``_combo_en_papel``)."""
        self.ensure_one()
        if not self._dcasa_combo_al_precio_del_sistema():
            return False
        return _combo_en_papel(self, self.dcasa_combo_ahorro_unitario, campo_importe)

    def _dcasa_combo_al_precio_del_sistema(self):
        """¿Es un colchón en combo que sigue al precio que le puso el sistema? Si la vendedora lo cambió a mano, el
        ahorro guardado ya no dice cuánto se rebajó: el papel no se inventa un «precio normal» y la línea sale tal
        cual."""
        self.ensure_one()
        if self.display_type or not self.dcasa_combo_cama_id or not self.dcasa_combo_con_precio:
            return False
        moneda = self.currency_id or self.order_id.currency_id
        return bool(moneda) and not moneda.compare_amounts(self.technical_price_unit, self.price_unit)

    def _dcasa_etiqueta(self):
        return super()._dcasa_etiqueta() or self._dcasa_texto_combo()

    def action_dcasa_armar_combo(self):
        """Botón «Armar combo» junto a «Agregar un producto» (la lista de líneas lo llama con ``order_id``)."""
        orden = self.env['sale.order'].browse(self.env.context.get('order_id')).exists()
        if not orden:
            raise UserError(self.env._('Guarda la cotización (con su cliente) y vuelve a tocar «Armar combo».'))
        return orden.action_dcasa_armar_combo()


class DcasaCampana(models.Model):
    _inherit = 'dcasa.campana'

    def action_empezar_de_cero(self):
        """También borra el combo de la campaña de cada cama (va con su precio de campaña: sin él no se sostiene)."""
        self.ensure_one()
        _exigir_precios(self.env)
        con_combo = self.env['product.template'].with_context(active_test=False).search([
            '|', ('dcasa_campana_combo_precio', '>', 0), ('dcasa_campana_combo_colchon_ids', '!=', False)])
        con_combo.write({'dcasa_campana_combo_precio': 0.0, 'dcasa_campana_combo_colchon_ids': [Command.clear()]})
        return super().action_empezar_de_cero()


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _dcasa_ahorro_combos(self):
        """Lo que el cliente ahorra por combos en esta factura (sin ITBMS). Solo en facturas, no en notas de
        crédito."""
        self.ensure_one()
        if self.move_type != 'out_invoice':
            return 0.0
        return sum(linea.dcasa_combo_ahorro_unitario * linea.quantity for linea in self.invoice_line_ids
                   if linea.dcasa_combo_rol == 'colchon')


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    dcasa_combo_rol = fields.Selection(
        [('cama', 'Cama del combo'), ('colchon', 'Colchón del combo')], string='Combo', copy=False, readonly=True)
    dcasa_combo_ahorro_unitario = fields.Float(
        string='Ahorro por unidad (combo)', digits='Product Price', copy=False, readonly=True)

    def _dcasa_etiqueta(self):
        etiqueta = super()._dcasa_etiqueta()
        if etiqueta or not self._dcasa_combo_de_su_venta():
            return etiqueta
        return self.env._('Combo cama + colchón')

    def _dcasa_combo_de_su_venta(self):
        """¿Sigue siendo la pieza del combo que vino de la venta? En un borrador de factura alguien puede cambiarle el
        producto a la línea: entonces ya no es del combo (y la marca no lo dice). Una nota de crédito sale tal cual."""
        self.ensure_one()
        venta = self.sudo().sale_line_ids   # quien solo ve facturas también imprime el combo
        return bool(self.dcasa_combo_rol) and self.display_type == 'product' \
            and self.move_id.move_type == 'out_invoice' and len(venta) == 1 and venta.product_id == self.product_id

    def _dcasa_combo_en_papel(self, campo_importe='price_subtotal'):
        """El colchón de un combo en la factura: ``{'precio', 'importe', 'descuento'}`` o ``False`` (ver
        ``_combo_en_papel``). Solo si el precio es el mismo con que se armó en la venta (al precio del sistema): un
        precio cambiado a mano, en la venta o en la factura, sale tal cual."""
        self.ensure_one()
        if self.dcasa_combo_rol != 'colchon' or not self._dcasa_combo_de_su_venta():
            return False
        venta = self.sudo().sale_line_ids
        moneda = self.currency_id
        if not venta._dcasa_combo_al_precio_del_sistema() or moneda.compare_amounts(self.price_unit, venta.price_unit):
            return False
        return _combo_en_papel(self, self.dcasa_combo_ahorro_unitario, campo_importe)
