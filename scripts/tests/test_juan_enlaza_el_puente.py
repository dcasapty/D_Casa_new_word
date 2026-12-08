"""Juan de producción habla con el puente de WhatsApp (QR) por el service binding PUENTE.

El puente de producción (dcasa-puente-wa) existe desde el 2026-12-07. Sin el binding, el panel de Conexiones
dice «le falta PUENTE» y no hay QR para vincular. Staging todavía no tiene su puente: ahí el binding sigue
apagado (Cloudflare no despliega un enlace a un Worker que no existe)."""
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def sin_comentarios(texto):
    """Quita los comentarios // de un JSONC (las URL con // van entre comillas y se respetan)."""
    salida = []
    for linea in texto.splitlines():
        dentro = False
        corte = len(linea)
        for i, letra in enumerate(linea):
            if letra == '"' and (i == 0 or linea[i - 1] != '\\'):
                dentro = not dentro
            elif not dentro and linea.startswith('//', i):
                corte = i
                break
        salida.append(linea[:corte])
    return re.sub(r',(\s*[\]}])', r'\1', '\n'.join(salida))


def configuracion():
    return json.loads(sin_comentarios((RAIZ / 'juan' / 'wrangler.jsonc').read_text(encoding='utf-8')))


class TestJuanEnlazaElPuente(unittest.TestCase):

    def test_produccion_enlaza_el_puente(self):
        servicios = {s['binding']: s['service'] for s in configuracion()['services']}
        self.assertEqual(servicios.get('PUENTE'), 'dcasa-puente-wa')
        self.assertEqual(servicios.get('DCASA'), 'dcasa')

    def test_staging_no_enlaza_un_puente_que_no_existe(self):
        servicios = {s['binding'] for s in configuracion()['env']['staging']['services']}
        self.assertNotIn('PUENTE', servicios)


if __name__ == '__main__':
    unittest.main()
