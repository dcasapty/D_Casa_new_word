"""El arranque instala todos los módulos propios (docker/entrypoint.sh, ODOO_MODULES), salvo los apartados a propósito.

Incidente del 2026-12-07: la Zona de Ataque (``dcasa_zona_ataque``) llegó a producción con su código, pero no estaba en
la lista de módulos del arranque y nadie la instaló: el menú no apareció. Un módulo nuevo que falte en la lista hace
fallar esta prueba."""
import ast
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

# Fuera de la lista a propósito (con su motivo). Agregar aquí solo con una decisión escrita.
APARTADOS = {
    'dcasa_fe_pa': 'factura electrónica: apagada y sin instalar hasta que Gerencia lo decida con la contadora',
}


def modulos_del_arranque():
    texto = (RAIZ / 'docker' / 'entrypoint.sh').read_text(encoding='utf-8')
    hallado = re.search(r'ODOO_MODULES="\$\{ODOO_MODULES:-([^}]*)\}"', texto)
    if not hallado:
        raise AssertionError('No encontré ODOO_MODULES en docker/entrypoint.sh')
    return [m for m in hallado.group(1).split(',') if m]


# Fuera de `make init` a propósito: dependen del contenedor de producción (sesiones en la base, adjuntos en R2 y la
# puerta del equipo). `scripts/test.sh` sin argumentos sí los prueba. Agregar aquí solo con su motivo.
SOLO_EN_PRODUCCION = {
    'dcasa_sesiones': 'sesiones HTTP en PostgreSQL y /dcasa/salud (el contenedor no tiene disco permanente)',
    'dcasa_adjuntos_r2': 'adjuntos en R2 (sin credenciales vuelve a la base)',
    'dcasa_seguridad': 'doble factor, puerta del equipo y avisos de inicio de sesión',
}


def modulos_del_makefile():
    texto = (RAIZ / 'Makefile').read_text(encoding='utf-8')
    hallado = re.search(r'^MODULES \?= (\S+)', texto, re.MULTILINE)
    if not hallado:
        raise AssertionError('No encontré MODULES en el Makefile')
    return [m for m in hallado.group(1).split(',') if m]


def manifiestos():
    datos = {}
    for archivo in sorted((RAIZ / 'addons').glob('*/__manifest__.py')):
        manifiesto = ast.literal_eval(archivo.read_text(encoding='utf-8'))
        if manifiesto.get('installable', True):
            datos[archivo.parent.name] = manifiesto
    return datos


class TestModulosDelArranque(unittest.TestCase):

    def test_todo_modulo_propio_se_instala_al_arrancar(self):
        lista = modulos_del_arranque()
        datos = manifiestos()
        instalados = set(lista)
        pendientes = list(lista)
        while pendientes:   # lo que entra como dependencia también se instala
            for dependencia in datos.get(pendientes.pop(), {}).get('depends', []):
                if dependencia in datos and dependencia not in instalados:
                    instalados.add(dependencia)
                    pendientes.append(dependencia)
        faltan = sorted(set(datos) - instalados - set(APARTADOS))
        self.assertEqual(faltan, [], 'Estos módulos no se instalan al arrancar; agrégalos a ODOO_MODULES en '
                                     'docker/entrypoint.sh (o a APARTADOS con su motivo): ' + ', '.join(faltan))

    def test_make_init_instala_lo_mismo_que_el_arranque_salvo_lo_de_produccion(self):
        """Un módulo nuevo que se olvida en el Makefile no existe en el desarrollo local (`make init`/`make update`):
        el 2026-12-12 faltaba `dcasa_cuarto`, que llegó a producción el 2026-12-10."""
        datos = manifiestos()
        instalados = set(modulos_del_makefile())
        pendientes = list(instalados)
        while pendientes:   # lo que entra como dependencia también se instala
            for dependencia in datos.get(pendientes.pop(), {}).get('depends', []):
                if dependencia in datos and dependencia not in instalados:
                    instalados.add(dependencia)
                    pendientes.append(dependencia)
        faltan = sorted(set(modulos_del_arranque()) - instalados - set(SOLO_EN_PRODUCCION) - set(APARTADOS))
        self.assertEqual(faltan, [], 'Estos módulos están en ODOO_MODULES (docker/entrypoint.sh) pero `make init` no '
                                     'los instala; agrégalos a MODULES en el Makefile (o a SOLO_EN_PRODUCCION con su '
                                     'motivo): ' + ', '.join(faltan))

    def test_make_init_nombra_cada_modulo_del_arranque_sin_depender_de_las_dependencias(self):
        """La prueba de arriba cuenta los módulos que entran solo como dependencia (``dcasa_ubicacion`` y
        ``dcasa_zona_ataque`` entran por ``dcasa_choferes``). Aquí se exige además que el Makefile los NOMBRE: si mañana
        alguien le quita una dependencia a ``dcasa_choferes``, ``make init`` no pierde un módulo en silencio."""
        nombrados = set(modulos_del_makefile())
        faltan = sorted(set(modulos_del_arranque()) - nombrados - set(SOLO_EN_PRODUCCION) - set(APARTADOS))
        self.assertEqual(faltan, [], 'Estos módulos del arranque no están nombrados en MODULES del Makefile: '
                                     + ', '.join(faltan))

    def test_el_makefile_no_nombra_modulos_que_no_existen(self):
        datos = manifiestos()
        desconocidos = [m for m in modulos_del_makefile() if m not in datos and m.startswith('dcasa_')]
        self.assertEqual(desconocidos, [])

    def test_la_lista_no_nombra_modulos_que_no_existen(self):
        datos = manifiestos()
        desconocidos = [m for m in modulos_del_arranque() if m.startswith('dcasa_') and m not in datos]
        self.assertEqual(desconocidos, [])

    def test_lo_apartado_sigue_fuera_de_la_lista(self):
        self.assertFalse(set(APARTADOS) & set(modulos_del_arranque()))


if __name__ == '__main__':
    unittest.main()
