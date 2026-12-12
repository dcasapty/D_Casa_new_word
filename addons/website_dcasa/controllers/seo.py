"""``/website/info``: la página «Odoo Information» de Odoo no es del público (docs/SEO.md).

Con las vistas ``website.website_info`` y ``website.show_website_info`` activas (lo normal), Odoo publica a cualquiera
la lista de módulos instalados («Nómina», «Conversaciones (bandeja de Juan)», «Socios (puntos y referidos)»…) y la
versión del servidor, y además la mete en ``sitemap.xml`` con el título «Odoo Information». Es información interna sin
ningún valor para un cliente y ruido para Google. El personal con sesión la sigue viendo (se usa para revisar
versiones); quien visita el sitio recibe un 404 como si no existiera, y sale del sitemap.
"""
from odoo import http
from odoo.addons.website.controllers.main import Website
from odoo.http import request


class InformacionDeOdoo(Website):

    @http.route(sitemap=False)
    def website_info(self, **kwargs):
        if not request.env.user._is_internal():
            raise request.not_found()
        return super().website_info(**kwargs)
