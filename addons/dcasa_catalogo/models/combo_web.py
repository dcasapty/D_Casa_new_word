"""El combo de la campaña en la tienda en línea (la dueña, 2026-12-10: «si escogen una cama, en la misma ficha que se
ofrezca en combo con ese colchón; que puedan cambiar el colchón pero que vean que ya no tienen ese descuento, igual
que cuando una vendedora arma la cotización y se ve cuánto ahorra el cliente»).

* **La ficha de la cama**: junto al precio y «Agregar al carrito» sale el combo de la variante elegida (cambia con la
  medida o el color y se esconde si esa variante no tiene combo): la cama + el colchón del combo, el total como lo
  muestra la tienda (+ ITBMS) y «Te ahorras $X» contra las dos piezas sueltas. Los números salen del mismo cálculo que
  el panel «Armar combo» de la cotización (``sale.order._dcasa_combo_precios``) sobre un carrito sin guardar con la
  tarifa del visitante: no hay un número nuevo. Con varios colchones en la lista, el cliente escoge; con «Otro
  colchón», ve cada pieza a su precio y que no ahorra nada (no se le esconde la opción).
* **«Agregar el combo al carrito»** (``/dcasa/carrito/combo``, controllers/combo.py) manda solo ids: el precio lo pone
  el carrito en el servidor (``combo_armable.py``), nunca el navegador. Lo que la tienda no deja agregar (agotado sin
  venta sin existencias, sin publicar) sale sin botón y con WhatsApp.
* La tarjeta de /promociones lleva lo mismo, en corto (views/product_templates.xml).
"""
from odoo import api, models
from odoo.fields import Domain
from odoo.http import request
from odoo.tools.misc import formatLang

MAX_VARIANTES_COMBO = 12      # colores de una cama en la ficha (la cama del combo es de una sola medida)
MAX_OTROS_COLCHONES = 30      # «Otro colchón»: los de su medida publicados, por nombre


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _dcasa_campana_combo_nombre(self):
        """«Combo de la Oferta de Reyes Magos», «Combo del Black Friday»: el nombre del combo de la campaña del sitio
        (el carrito, la ficha, Juan y Andrés dicen el mismo)."""
        return self.env._('Combo %s', self._dcasa_campana_de())


class Campana(models.Model):
    _inherit = 'dcasa.campana'

    @api.model
    def _dcasa_campana_firma(self, ahora=None):
        """Lo que rige, también el combo de la campaña de cada cama con regla vigente
        («plantilla:combo:total:colchones»): si Gerencia cambia o quita un combo a mitad de la campaña, el cron pone al
        día los carritos abiertos con esa cama (el checkout y el pago lo hacen siempre)."""
        firma = super()._dcasa_campana_firma(ahora)
        vigentes = {int(par.split(':')[0]) for par in firma.split(',') if par}
        if not vigentes:
            return firma
        camas = self.env['product.template'].sudo().search(
            [('id', 'in', sorted(vigentes)), ('dcasa_campana_combo_precio', '>', 0)])
        combos = sorted(
            f'{cama.id}:combo:{cama.dcasa_campana_combo_precio:.2f}:'
            + '-'.join(str(i) for i in sorted(cama.dcasa_campana_combo_colchon_ids.ids))
            for cama in camas)
        return ','.join([firma, *combos])


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _dcasa_combo_web_variantes(self, sitio=None, tarifa=None, otros=True):
        """``[datos de _dcasa_combo_web]`` de cada variante de esta cama que tiene combo de la campaña (la ficha pinta
        uno por variante y muestra el de la variante elegida). Vacío si no hay combo."""
        self.ensure_one()
        if not self.sudo().dcasa_campana_combo_precio:
            return []
        sitio = sitio or self.env['website'].get_current_website()
        if not sitio or not self._dcasa_oferta_de_combo_vigente(sitio):
            return []
        datos = []
        comun = {}
        for variante in self.product_variant_ids[:MAX_VARIANTES_COMBO]:
            combo = variante._dcasa_combo_web(sitio, tarifa, otros=otros, _comun=comun)
            if combo:
                datos.append(combo)
        return datos


class ProductProduct(models.Model):
    _inherit = 'product.product'

    @api.model
    def _dcasa_combo_web_carrito(self, sitio, tarifa=None):
        """Un carrito sin guardar con la tarifa y la posición fiscal del visitante: con él se calculan los precios igual
        que en su carrito de verdad (la regla de la campaña de la tarifa, la moneda, la fecha de hoy)."""
        posicion = None
        if request and getattr(request, 'website', None) == sitio:
            tarifa = tarifa or getattr(request, 'pricelist', None)
            posicion = getattr(request, 'fiscal_position', None)
        if not tarifa:
            tarifa = self.env['product.template']._dcasa_campana_tarifas(sitio)[:1]
        valores = {'website_id': sitio.id, 'company_id': (sitio.company_id or self.env.company).id,
                   'partner_id': (sitio.user_id.partner_id or self.env.user.partner_id).id}
        if tarifa:
            valores['pricelist_id'] = tarifa.id
        if posicion:
            valores['fiscal_position_id'] = posicion.id
        return self.env['sale.order'].sudo().new(valores)

    def _dcasa_combo_colchones_que_aplican(self, carrito):
        """Los colchones del combo de la campaña con los que el carrito de la tienda (``carrito``, de
        ``_dcasa_combo_web_carrito``) cobraría el combo con esta cama (variante): el mismo cálculo del carrito
        (``_dcasa_combo_precios`` con la cama). Vacío si ninguno: p. ej. un color que cuesta más y deja el precio de
        campaña de la cama en el total del combo o encima (Juan y Andrés no lo ofrecen ahí; revisión, 2026-12-10)."""
        self.ensure_one()
        cama = self.sudo()
        vigente = cama.product_tmpl_id._dcasa_oferta_de_combo_vigente(carrito.website_id)
        if not vigente or cama.dcasa_tipo_combo != 'cama' or not cama._dcasa_oferta_de_combo(carrito):
            return self.browse()
        aplican = self.browse()
        for colchon in vigente['colchones'].sudo():
            fila = carrito._dcasa_combo_precios(colchon, cama=cama)
            if fila.get('oferta') and fila.get('precio_combo'):
                aplican |= colchon
        return aplican

    def _dcasa_combo_web_agregable(self, sitio):
        """¿La tienda deja agregar esta variante al carrito en un clic, ahora? Las reglas del «Agregar» de un clic
        (``_dcasa_compra_directa`` o ``_dcasa_variante_directa``: nada más que escoger), las de Odoo (publicada, a la
        venta, con precio si el sitio lo exige) y las existencias como las trata la tienda: lo agotado se vende si el
        producto lo permite (D'CASA lo permite: se confirma por WhatsApp)."""
        self.ensure_one()
        plantilla = self.product_tmpl_id
        if not (sitio._dcasa_compra_directa(plantilla) or sitio._dcasa_variante_directa(plantilla, self)):
            return False
        if request and getattr(request, 'website', None):
            permitido = self._is_add_to_cart_allowed()
        else:
            permitido = self.active and self.sale_ok and self.website_published
        return bool(permitido) and not self._is_sold_out()

    def _dcasa_combo_web(self, sitio=None, tarifa=None, otros=True, _comun=None):
        """El combo de la campaña de esta cama (variante) como lo pinta la ficha, o ``None`` si no rige ahora.

        ``{'cama', 'nombre', 'moneda', 'cama_precio', 'colchones': [...], 'otros': [...], 'agregable', 'whatsapp'}``.
        Cada colchón del combo: ``precio`` (suelto, ese día), ``precio_combo`` (el que cobra el carrito con esta cama:
        total − precio de campaña de la cama), ``total`` (cama + colchón en combo), ``separado`` (las dos piezas
        sueltas) y ``ahorro`` (separado − total: el mismo del panel de la cotización). «Otros» son los colchones de su
        medida que no entran en el combo, cada uno a su precio (ahorro 0; ``otros=False`` no los busca: la tarjeta de
        /promociones no los ofrece). Todo sin ITBMS, en la moneda del carrito, como los precios de la tienda
        («+ ITBMS»); cada monto trae también su ``*_texto`` ya escrito por el servidor (el navegador no calcula ni
        escribe montos). Si el sitio mostrara los precios con ITBMS, no hay bloque: sus números no saldrían en la misma
        base que los de la tienda."""
        self.ensure_one()
        cama = self
        if cama.dcasa_tipo_combo != 'cama' or not cama.dcasa_medida:
            return None
        sitio = sitio or self.env['website'].get_current_website()
        if not sitio or sitio.show_line_subtotals_tax_selection != 'tax_excluded':
            return None
        vigente = cama.product_tmpl_id._dcasa_oferta_de_combo_vigente(sitio)
        if not vigente:
            return None
        comun = _comun if _comun is not None else {}
        if 'carrito' not in comun:
            comun['carrito'] = self._dcasa_combo_web_carrito(sitio, tarifa)
        carrito = comun['carrito']
        if not cama.sudo()._dcasa_oferta_de_combo(carrito):
            return None   # la tarifa del visitante no tiene la regla de la campaña: su carrito no cobraría el combo
        moneda = carrito.currency_id

        def texto(monto):
            return formatLang(self.env, monto, currency_obj=moneda)

        fila_cama = carrito._dcasa_combo_precios(cama.sudo())
        cama_precio = moneda.round(fila_cama['precio'])
        publicados = self.env['product.template'].search(Domain.AND([
            sitio._dcasa_dominio_publicado(), [('dcasa_tipo_combo', '=', 'colchon')]]))
        colchones = []
        for colchon in vigente['colchones'].sudo():
            fila = carrito._dcasa_combo_precios(colchon, cama=cama.sudo())
            if not fila.get('oferta') or not fila.get('precio_combo'):
                continue   # con esta cama el combo no sale más barato que las piezas sueltas: no se ofrece
            visible = self.browse(colchon.id) if colchon.product_tmpl_id in publicados else None
            colchones.append(self._dcasa_combo_web_textos(texto, {
                'id': colchon.id,
                'nombre': colchon._dcasa_nombre_cliente(),
                'precio': moneda.round(fila['precio']),
                'precio_combo': moneda.round(fila['precio_combo']),
                'total': cama_precio + moneda.round(fila['precio_combo']),
                'separado': cama_precio + moneda.round(fila['precio']),
                'ahorro': moneda.round(fila['ahorro']),
                'disponibilidad': colchon.product_tmpl_id._dcasa_disponibilidad_ficha(colchon),
                'agregable': bool(visible) and visible._dcasa_combo_web_agregable(sitio),
            }))
        if not colchones:
            return None
        if not otros:
            comun.setdefault('otros', [])
        elif 'otros' not in comun:
            en_combo = vigente['colchones']
            sueltos = self.search([('product_tmpl_id', 'in', publicados.ids), ('dcasa_medida', '=', cama.dcasa_medida),
                                   ('dcasa_tipo_combo', '=', 'colchon'), ('sale_ok', '=', True),
                                   ('type', '!=', 'combo'), ('id', 'not in', en_combo.ids)],
                                  order='name, id', limit=MAX_OTROS_COLCHONES)
            comun['otros'] = [{
                'id': suelto.id,
                'nombre': suelto._dcasa_nombre_cliente(),
                'precio': moneda.round(carrito._dcasa_combo_precios(suelto.sudo())['precio']),
                'agregable': suelto._dcasa_combo_web_agregable(sitio),
            } for suelto in sueltos]
        filas_otros = [self._dcasa_combo_web_textos(texto, {
            **otro, 'total': cama_precio + otro['precio'], 'separado': cama_precio + otro['precio'], 'ahorro': 0.0})
            for otro in comun['otros']]
        nombre = sitio._dcasa_campana_combo_nombre()
        cama_agregable = cama._dcasa_combo_web_agregable(sitio)
        codigo = cama.product_tmpl_id.sudo().dcasa_codigo_publico
        mensaje = self.env._('Hola, me interesa el %(combo)s: %(cama)s con colchón.', combo=nombre,
                             cama=cama._dcasa_nombre_cliente())
        return {
            'cama': cama,
            'cama_nombre': cama._dcasa_nombre_cliente(),
            'cama_precio': cama_precio,
            'cama_precio_texto': texto(cama_precio),
            'cama_agregable': cama_agregable,
            'nombre': nombre,
            'moneda': moneda,
            'colchones': colchones,
            'otros': filas_otros,
            'agregable': cama_agregable and any(c['agregable'] for c in colchones),
            'whatsapp': sitio._dcasa_whatsapp_url(f'{mensaje} (código {codigo})' if codigo else mensaje),
        }

    @staticmethod
    def _dcasa_combo_web_textos(texto, fila):
        """La fila con cada monto también escrito (``precio_texto``, ``total_texto``…), con el formato de la tienda."""
        for campo in ('precio', 'precio_combo', 'total', 'separado', 'ahorro'):
            if campo in fila:
                fila[f'{campo}_texto'] = texto(fila[campo])
        return fila
