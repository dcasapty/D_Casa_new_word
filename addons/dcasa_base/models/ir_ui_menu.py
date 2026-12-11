from odoo import models

from ..menus_de_odoo import menus_de_odoo_vedados


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    def _visible_menu_ids(self, debug=False):
        """Los menús raíz de Odoo (Discuss, Calendario, Aplicaciones…) no salen para quien no los necesita ni en modo
        desarrollador (``MENUS_DE_ODOO``). La pista del problema: ``base.group_no_one`` («Características técnicas») lo
        tiene todo usuario interno y solo se apaga fuera del modo desarrollador; una vendedora con ``?debug=1`` veía
        todos esos íconos (2026-12-11). Aquí el límite no depende de los grupos que haya dejado una actualización."""
        visibles = super()._visible_menu_ids(debug)
        vedados = menus_de_odoo_vedados(self.env)
        if not vedados:
            return visibles
        fuera = set(self.env['ir.ui.menu'].sudo().with_context(active_test=False).search(
            [('id', 'child_of', vedados.ids)]).ids)
        return frozenset(visibles - fuera)
