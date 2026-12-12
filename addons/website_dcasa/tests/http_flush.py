"""Una ``HttpCase`` que vacía el ORM antes de cada petición (lo escrito con el ORM tiene que estar en la base antes
de que lo lea la petición). Se importa desde las pruebas; no es una prueba (no está en ``tests/__init__.py``)."""
from odoo.tests import HttpCase


class HttpConFlush(HttpCase):

    def url_open(self, *args, **kwargs):
        self.env.flush_all()
        return super().url_open(*args, **kwargs)
