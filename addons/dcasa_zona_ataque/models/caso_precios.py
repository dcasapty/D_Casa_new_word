"""Los precios REALES del catálogo que un mensaje de la Zona puede decir (pedido de la dueña, 2026-12-10).

La guardia de salida borraba todo precio que no fuera de la cotización o el apartado del caso, incluso el del combo de
Reyes que está en el catálogo. Ahora, además de esos montos, Odoo le declara a la guardia (``precios_ok``) los montos
QUE EL TEXTO DICE CON SU ITBMS y que son un precio vigente del catálogo:

* «$171.19 con ITBMS» pasa si 171.19 es el precio con impuesto de un producto, de su precio de campaña o de su combo de
  campaña (``_dcasa_oferta_de_combo_vigente``);
* «$159.99 + ITBMS» pasa si 159.99 es uno de esos precios sin impuesto.

Siguen bloqueados: un monto que no nombra el ITBMS («te queda en $171.19»), uno que no existe en el catálogo (una cifra
inventada) y todo lo demás de la guardia («remate», promesas, descuentos fuera del tope). La lista que viaja es corta:
solo lo que el texto dice, nunca el catálogo entero.
"""
import re

from odoo import api, models

from . import precios_texto as T

# Los montos que se miran por texto (la guardia lee hasta 200; un mensaje de WhatsApp no dice tantos).
MAX_MONTOS_POR_TEXTO = 20
# Un precio con ITBMS nunca es más de 1.30 veces el de lista (el ITBMS general es 7 %; los especiales, 10 % y 15 %).
TOPE_ITBMS = 1.30


class CasoPrecios(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.model
    def _formato_de_monto(self, valor):
        return f'${valor:,.2f}'

    def _precios_permitidos_en(self, texto):
        """Lo que la guardia deja decir en ``texto``: los montos de la cotización o el apartado del caso (como
        siempre) y los precios del catálogo que ese texto dice con su ITBMS."""
        self.ensure_one()
        montos = set(self._precios_permitidos())
        montos.update(self._montos_del_catalogo_en(texto))
        return sorted(montos)

    @api.model
    def _montos_del_catalogo_en(self, texto):
        """``{'$171.19', …}``: los montos del texto que dicen su ITBMS y existen en el catálogo (vacío si no hay)."""
        pedidos = T.montos_con_su_itbms(texto)
        buscados = [(T.CON, valor) for valor in sorted(pedidos[T.CON])] + \
                   [(T.MAS, valor) for valor in sorted(pedidos[T.MAS])]
        if not buscados:
            return set()
        precios = self._precios_vigentes_del_catalogo([valor for _forma, valor in buscados[:MAX_MONTOS_POR_TEXTO]])
        return {self._formato_de_monto(valor) for forma, valor in buscados[:MAX_MONTOS_POR_TEXTO]
                if valor in precios[forma]}

    @api.model
    def _precios_vigentes_del_catalogo(self, valores):
        """``{'con': {montos con ITBMS}, 'mas': {montos sin ITBMS}}`` de los precios del catálogo que coinciden con
        alguno de ``valores``: el de lista de cada producto que se vende, su precio de campaña y el combo de campaña,
        los dos últimos solo si la campaña rige AHORA. Con ``sudo``: es el catálogo, que la guardia ya puede decir."""
        encontrados = {T.CON: set(), T.MAS: set()}
        if not valores:
            return encontrados
        Plantilla = self.env['product.template'].sudo()
        empresa = self.env.company

        def con_y_sin(plantilla, precio):
            impuestos = plantilla.taxes_id._filter_taxes_by_company(empresa)
            if not impuestos:
                return round(precio, 2), round(precio, 2)
            calculo = impuestos.compute_all(precio, currency=empresa.currency_id, quantity=1.0,
                                            product=plantilla.product_variant_id)
            return round(calculo['total_included'], 2), round(calculo['total_excluded'], 2)

        def anotar(plantilla, precio):
            con, sin = con_y_sin(plantilla, precio)
            for valor in valores:
                if abs(con - valor) < 0.005:
                    encontrados[T.CON].add(valor)
                if abs(sin - valor) < 0.005:
                    encontrados[T.MAS].add(valor)

        # 1) El precio de lista: solo los productos cuyo precio puede dar alguno de estos montos (con o sin ITBMS).
        dominio = ['|'] * (len(valores) - 1)
        for valor in valores:
            dominio += ['&', ('list_price', '>=', valor / TOPE_ITBMS - 0.01), ('list_price', '<=', valor + 0.01)]
        for plantilla in Plantilla.search([('sale_ok', '=', True)] + dominio):
            anotar(plantilla, plantilla.list_price)
        # 2) La campaña y el combo de campaña: pocas camas, y solo cuentan si la campaña rige ahora.
        campanas = Plantilla.search([('sale_ok', '=', True), '|', ('dcasa_campana_precio', '>', 0),
                                     ('dcasa_campana_combo_precio', '>', 0)])
        if campanas:
            sitio = self.env['website'].sudo().get_current_website()
            for plantilla in campanas:
                rebaja = sitio._dcasa_campana_rebaja_vigente(plantilla) if sitio else 0.0
                if rebaja:
                    anotar(plantilla, round(plantilla.list_price + rebaja, 2))
                oferta = plantilla._dcasa_oferta_de_combo_vigente(sitio) if sitio else None
                if oferta:
                    anotar(plantilla, oferta['precio'])
        return encontrados


# «quedan pocas», «pocas unidades» (la frase que frena la guardia de Juan si Odoo no la respalda).
_DICE_POCAS = re.compile(r'\bpoc[oa]s?\b|\bquedan?\b', re.IGNORECASE)


class CasoPocas(models.Model):
    _inherit = 'dcasa.za.caso'

    def _hay_pocas_en_su_pedido(self, texto):
        """¿Dice el texto que quedan pocas y es cierto para algún producto de la cotización o el apartado del caso?
        Solo entonces se le declara «pocas» a la guardia de salida (la etiqueta que da el inventario real, la misma de
        la ficha de la tienda): lo que no es verdad sigue frenado."""
        self.ensure_one()
        if not _DICE_POCAS.search(texto or ''):
            return False
        herramientas = self.env['brian.herramientas']
        plantillas = (self.cotizacion_id | self.apartado_id).sudo().order_line.filtered(
            lambda lin: not lin.display_type).product_id.product_tmpl_id
        return any(herramientas._j_existencias(plantilla) == 'pocas' for plantilla in plantillas)
