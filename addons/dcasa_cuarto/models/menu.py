"""La opción «Previsualiza tu cuarto» del menú principal: existe siempre, pero solo se ve con el modo «Público».

El menú es un registro de ``website.menu``; ``is_visible`` se calcula, así que con la función apagada (o en modo «solo
administradores») la opción desaparece del menú sin borrar el registro. La página, aun así, no se usa sin permiso.
"""
from odoo import api, models

RUTA = '/previsualiza-tu-cuarto'
NOMBRE_DEL_MENU = 'Previsualiza tu cuarto'
ORDEN_DEL_MENU = 15   # después de «Catálogo» (10), antes de «Socios D'CASA» (20)


class WebsiteMenu(models.Model):
    _inherit = 'website.menu'

    def _compute_visible(self):
        super()._compute_visible()
        if not self.env['dcasa.cuarto']._publica():
            for menu in self.filtered(lambda m: m.url == RUTA):
                menu.is_visible = False

    @api.model
    def _dcasa_cuarto_asegurar_menu(self):
        """Deja la opción en el menú de cada sitio (se puede volver a correr: no duplica)."""
        idiomas = [codigo for codigo, _nombre in self.env['res.lang'].get_installed()]
        for website in self.env['website'].search([]):
            raiz = website.menu_id
            if not raiz or raiz.child_id.filtered(lambda m: m.url == RUTA):
                continue
            menu = self.create({'name': NOMBRE_DEL_MENU, 'url': RUTA, 'sequence': ORDEN_DEL_MENU,
                                'parent_id': raiz.id, 'website_id': website.id})
            menu.update_field_translations('name', dict.fromkeys(idiomas, NOMBRE_DEL_MENU))
