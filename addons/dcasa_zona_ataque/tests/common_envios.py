"""Lo común de las pruebas de los envíos especiales de la Zona (cliente propio, sugerencias, ráfaga, envío masivo,
web)."""
import os
from unittest.mock import patch

from psycopg2.extensions import TRANSACTION_STATUS_INERROR

from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.addons.dcasa_sofia.tests.test_sofia_qr import SALUD_QR_CAIDO  # noqa: F401 — lo usan las pruebas

from .common import ZaCase

VERSIONES = [
    {'tono': 'directo', 'texto': 'Hola Marta, ¿cerramos la cama hoy? Te la aparto ahora mismo.'},
    {'tono': 'suave', 'texto': 'Hola Marta, ¿pudiste ver la cama? Sin apuro.'},
    {'tono': 'medio', 'texto': 'Hola Marta, soy Hillary de D\'CASA. ¿Seguimos con la cama?'},
]
NOMBRES = ('Ana', 'Beto', 'Carla', 'Diego', 'Elena', 'Fabio', 'Gloria', 'Hugo', 'Irene', 'Jorge', 'Karla', 'Luis')
CUERPO_DE_VERSIONES = {'ok': True, 'texto': VERSIONES[2]['texto'], 'versiones': VERSIONES,
                       'avisos': ['Se le quitó una cifra que no era de la cotización.'], 'modelo': 'claude-sonnet-5-5'}


class PeticionReal:
    """Hace que, dentro de la prueba, el COMMIT y el ROLLBACK que el envío por el QR hace de verdad en producción
    (``transaccion.confirmar`` y ``transaccion.deshacer``, que dentro de un test no hacen nada) se porten como los de
    una petición real, sobre la misma transacción de la prueba y con un punto de guardado:

    * ``confirmar`` suelta el punto del último COMMIT: PostgreSQL destruye con él TODOS los savepoints abiertos después
      (justo lo que hace un COMMIT de verdad; un ``with cr.savepoint()`` que lo rodee revienta al salir con «savepoint
      … does not exist»), y abre un punto nuevo;
    * ``deshacer`` vuelve al punto del último COMMIT (lo escrito desde entonces se va, lo anterior se queda) y vacía lo
      pendiente del ORM, como ``cr.rollback()``.

    Úsese con ``with`` y SIN ``assertRaises`` alrededor de lo que se mide (su savepoint se llevaría las escrituras
    «confirmadas»): ``try/except`` y se mira el error y el estado de la base después.
    """

    def __init__(self, caso):
        self.env = caso.env
        self.cr = caso.env.cr
        self.n = 0
        self.punto = None
        self.confirmaciones = 0
        self.deshechos = 0
        self._parches = []

    def _punto_nuevo(self):
        self.n += 1
        self.punto = f'za_peticion_{self.n}'
        self.cr.execute(f'SAVEPOINT "{self.punto}"')

    def confirmar(self, env):
        env.flush_all()
        self.cr.execute(f'RELEASE SAVEPOINT "{self.punto}"')
        self.confirmaciones += 1
        self._punto_nuevo()

    def deshacer(self, env):
        env.cr.clear()
        self.cr.execute(f'ROLLBACK TO SAVEPOINT "{self.punto}"')
        self.deshechos += 1

    def __enter__(self):
        self.env.flush_all()
        self._punto_nuevo()
        self._parches = [patch.object(transaccion, 'confirmar', self.confirmar),
                         patch.object(transaccion, 'deshacer', self.deshacer)]
        for parche in self._parches:
            parche.start()
        return self

    def __exit__(self, tipo, valor, rastro):
        for parche in reversed(self._parches):
            parche.stop()
        try:
            if tipo or self.cr._cnx.info.transaction_status == TRANSACTION_STATUS_INERROR:
                self.cr.execute(f'ROLLBACK TO SAVEPOINT "{self.punto}"')   # (sale de una transacción abortada)
            self.cr.execute(f'RELEASE SAVEPOINT "{self.punto}"')
        except Exception:   # noqa: BLE001 — la prueba ya falló por otra cosa: que se vea ESA
            pass
        return False


class EnviosCase(ZaCase):
    """Un Worker que además sabe sugerir, y ayudas para mirar lo que se le pidió y lo que salió."""

    def peticion_real(self):
        """``with self.peticion_real() as peticion:`` el envío corre con el COMMIT y el ROLLBACK de verdad (ver
        ``PeticionReal``)."""
        return PeticionReal(self)

    def setUp(self):
        super().setUp()
        self.za.rafaga_por_hora = 5

    def worker_que_sugiere(self, cuerpo=None, estado=200):
        """El Worker falso contesta ``/odoo/sugerir`` con ``cuerpo`` (por omisión las tres versiones); lo demás, como
        siempre."""
        cuerpo = CUERPO_DE_VERSIONES if cuerpo is None else cuerpo
        anterior = self.worker.side_effect

        def respuesta(*args, **kwargs):
            if args[1].endswith('/odoo/sugerir'):
                return respuesta_http(cuerpo, estado)
            return anterior(*args, **kwargs)
        self.worker.side_effect = respuesta

    def sugerencias_pedidas(self):
        return [c.kwargs['json'] for c in self.worker.call_args_list if c.args[1].endswith('/odoo/sugerir')]

    def sin_worker(self):
        """Sin dirección del Worker de Juan: «falta conectar el bot»."""
        entorno = patch.dict(os.environ, {'JUAN_URL': ''})
        entorno.start()
        self.addCleanup(entorno.stop)

    def textos_enviados(self):
        return [e['texto'] for e in self.envios()]

    def clientes_nuevos(self, cuantos, persona=None, desde=1):
        """``cuantos`` clientes de la Zona sin ningún mensaje todavía: ``[(partner, conv, lead, caso)]`` (se llaman Ana
        Prueba, Beto Prueba…; el celular es 6110-0001, 6110-0002…)."""
        salida = []
        for n in range(desde, desde + cuantos):
            partner, conv, lead = self.cliente(f'{NOMBRES[(n - 1) % len(NOMBRES)]} Prueba', f'6110{n:04d}', horas=30)
            salida.append((partner, conv, lead, self.pasar(partner, conv, lead, persona=persona or self.persona)))
        return salida
