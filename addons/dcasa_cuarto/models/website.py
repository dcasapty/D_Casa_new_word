from odoo import models


class Website(models.Model):
    _inherit = 'website'

    def _dcasa_cuarto_publica(self):
        """¿Se dibujan la opción del menú y los botones de las fichas? Solo con el modo «Público»."""
        return self.env['dcasa.cuarto']._publica()

    def _dcasa_cuarto_boton(self, producto):
        """¿Lleva este producto el botón? Público, apto, publicado y de una categoría habilitada."""
        if not self.env['dcasa.cuarto']._publica() or not producto:
            return False
        return bool(self.env['dcasa.cuarto']._producto_elegible(self, producto.id))
