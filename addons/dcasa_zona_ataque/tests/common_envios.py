"""Lo común de las pruebas de los envíos especiales de la Zona (cliente propio, sugerencias, ráfaga, envío masivo,
web)."""
import os
from unittest.mock import patch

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


class EnviosCase(ZaCase):
    """Un Worker que además sabe sugerir, y ayudas para mirar lo que se le pidió y lo que salió."""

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
