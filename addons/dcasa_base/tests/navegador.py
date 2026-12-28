"""Tocar la base desde una prueba que tiene un navegador abierto, sin pisarse con las peticiones de la página.

**La causa.** Mientras una prueba tiene Chrome abierto (``HttpCase.allow_requests``), Odoo suelta el candado de las
pruebas (``odoo.tests.common._registry_test_lock``) para que las peticiones HTTP puedan abrir su cursor. Ese cursor
(``TestCursor``) usa **la misma conexión** que la prueba, y cada petición toma el candado mientras vive el suyo: entre
ellas van de una en una. Pero el hilo de la prueba no lo toma: si lee o escribe en la base mientras la página todavía
tiene peticiones en curso (fotos, traducciones, RPC), dos consultas corren a la vez en una conexión y una de las dos
revienta al azar con ``psycopg2.ProgrammingError: no results to fetch``.

**La regla.** Con el navegador abierto, el hilo de la prueba no toca la base. Lo que se puede leer antes (ids, URLs,
el usuario) se lee en ``setUpClass`` o antes de abrir; lo que se comprueba al final, después de cerrar. Y lo que de
verdad hace falta a mitad de camino va dentro de :func:`base_quieta`::

    with self._chrome_movil(390) as browser:
        ...                                   # la página hace su pedido
        with base_quieta(self):
            pedido_id, nombre = self._el_pedido()     # valores sueltos, no registros a medio leer
        ...                                   # se sigue con el navegador

**Qué hace.** Toma el mismo candado que las peticiones: espera a que termine la que esté en curso y deja a las nuevas
esperando en la puerta. Al salir manda a la base lo que la prueba dejó pendiente (así no se escribe después, ya sin
candado) y lo suelta. El candado es reentrante: fuera de un navegador, donde la prueba ya lo tiene, no hace nada.

**Cuidados.**

* **Poco tiempo adentro.** Una petición que llega mientras la prueba tiene el candado espera hasta
  ``test_cursor_lock_timeout`` (20 s) y después revienta («Unable to acquire lock for test cursor»). Adentro solo va
  el trabajo con la base: nada de esperas, ni JavaScript del navegador, ni ``url_open`` (esa petición esperaría el
  candado que tiene la propia prueba).
* **Sacar valores, no registros.** Un campo que no se leyó adentro se va a buscar a la base cuando se lea afuera, ya
  sin candado. Adentro se leen los campos que hagan falta y se sacan como valores (``pedido.id``, ``pedido.name``).
* **Lo que escribió la página no está en la memoria de la prueba.** Si la prueba ya había leído ese registro, antes
  de volver a leerlo: ``registro.invalidate_recordset()`` (adentro).
"""
import contextlib

from odoo.tests.common import _registry_test_lock

# Lo que se espera a que terminen las peticiones en curso. Odoo espera lo mismo al cerrar el navegador
# (``release_test_lock``); la más lenta que se ha visto aquí es la primera página, que arma sus recursos.
ESPERA = 60


@contextlib.contextmanager
def base_quieta(caso, espera=ESPERA):
    """Deja al hilo de la prueba ``caso`` usar la base aunque tenga un navegador abierto (ver el módulo).

    Espera hasta ``espera`` segundos a que termine la petición en curso; mientras dura el bloque, las peticiones
    nuevas esperan. Al salir vacía lo pendiente (``flush_all``) y suelta el candado.
    """
    if not _registry_test_lock.acquire(timeout=espera):
        caso.fail(f'La base no quedó libre en {espera} s: una petición de la página sigue en curso y la prueba no '
                  'puede leer ni escribir sin pisarse con ella.')
    try:
        yield
        caso.env.flush_all()
    finally:
        _registry_test_lock.release()
