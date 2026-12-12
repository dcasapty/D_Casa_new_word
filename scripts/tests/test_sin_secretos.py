"""Ninguna llave de verdad vive en el repositorio (escáner de secretos, sin red ni dependencias).

CI no trae un escáner externo (gitleaks y parecidos piden licencia o una acción más que mantener). Esta prueba corre en
el trabajo «Lint» con el mismo ``unittest discover -s scripts/tests`` y recorre SOLO los archivos versionados
(``git ls-files``) buscando llaves con la forma de un proveedor conocido:

  * clave privada PEM (``-----BEGIN ... PRIVATE KEY-----``);
  * Anthropic (``sk-ant-``), OpenAI/xAI y parecidas (``sk-``), AWS (``AKIA``/``ASIA``), GitHub (``ghp_``,
    ``github_pat_``), Slack (``xoxb-``), Meta (``EAA`` de más de 60 caracteres), Instagram (``IGAA``), bot de Telegram,
    Cloudflare (``cfut_``/``cfat_``), Google (``AIza``), Stripe (``sk_live_``) y JWT;
  * una variable llamada ``*_TOKEN``, ``*_SECRET``, ``*_KEY``, ``*_PASSWORD``, ``*_PEPPER``... con un valor largo
    escrito tal cual (``TOKEN = "k3j...``), que es como se cuela una llave pegada «un momento».

No mira números ni entropía: una cédula, el RUC o un celular nunca coinciden. Tampoco mira ``vendor/`` (Odoo),
``up media/`` ni ``fuentes/`` (originales del catálogo), ni binarios.

Qué NO cuenta como llave (todo explicado para que nadie lo ensanche a ciegas):

  1. Un valor que se declara de mentira: dice «prueba», «secreto», «ejemplo», «falso», «inventada», «dummy», «xxxx»,
     «0123456789»... (también si va en base64 y al abrirlo lo dice). Los tests de ``juan/``, ``edge/``, ``puente-wa/`` y
     ``addons/*/tests`` están llenos de esos. Una llave real es azar puro y no trae esas palabras: si algún día se pega
     una llave real en un test, esta prueba la encuentra.
  2. El nombre de un parámetro de Odoo o de una variable de entorno, no su valor
     (``'dcasa_conversaciones.juan_odoo_token'``, ``'RESEND_CAMPANAS_API_KEY'``): todo en minúsculas o todo en
     mayúsculas, sin dígitos.
  3. ``EXCEPCIONES``: lo que no cae en 1 ni en 2, a mano y con su motivo (hoy ninguna hace falta).

Si esta prueba falla, NO la silencies: la llave se considera filtrada. Quítala del archivo, ROTA la llave en su
proveedor (menos ``DCASA_PIN_PEPPER``, que jamás se rota: avisa a Gerencia) y recién entonces vuelve a correrla. El
mensaje de la falla dice solo archivo y línea, nunca el valor, para no repetir la llave en los registros de CI.
"""
import base64
import re
import subprocess
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

CARPETAS_SALTADAS = ('vendor/', 'up media/', 'fuentes/')
NO_SE_LEEN = (
    '.png', '.jpg', '.jpeg', '.webp', '.gif', '.ico', '.svg', '.ttf', '.otf', '.woff', '.woff2', '.pdf', '.xlsx',
    '.xls', '.docx', '.zip', '.gz', '.mp3', '.mp4', '.mov', '.wav', '.ogg', '.po', '.pot', 'package-lock.json',
)
TAMANO_MAXIMO = 3_000_000   # un archivo de texto más grande que esto es un dato, no código ni un documento

# Llaves con la forma de un proveedor: (nombre, marcas, expresión). Una marca es un texto literal que el archivo debe
# contener para que valga la pena aplicar la expresión (lo vuelve unas 20 veces más rápido: son ~3,000 archivos).
PROVEEDORES = (
    ('clave privada PEM', ('PRIVATE KEY',), re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----')),
    ('Anthropic (sk-ant-)', ('sk-ant-',), re.compile(r'\bsk-ant-[A-Za-z0-9_-]{16,}')),
    ('OpenAI/xAI/otros (sk-)', ('sk-',), re.compile(r'\bsk-(?:proj-|live-|svcacct-)?[A-Za-z0-9_-]{20,}')),
    ('AWS (AKIA/ASIA)', ('AKIA', 'ASIA'), re.compile(r'\b(?:AKIA|ASIA)[0-9A-Z]{16}\b')),
    ('GitHub (ghp_, github_pat_)', ('gh', 'github_pat_'),
     re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}')),
    ('Slack (xox)', ('xox',), re.compile(r'\bxox[abpr]-[A-Za-z0-9-]{10,}')),
    ('Meta (EAA)', ('EAA',), re.compile(r'\bEAA[A-Za-z0-9]{60,}')),
    ('Instagram (IGAA)', ('IGAA',), re.compile(r'\bIGAA[A-Za-z0-9_-]{60,}')),
    ('bot de Telegram', (':',), re.compile(r'\b\d{8,10}:[A-Za-z0-9_-]{35}\b')),
    ('Cloudflare (cfut_/cfat_)', ('cfut_', 'cfat_'), re.compile(r'\bcf(?:ut|at)_[A-Za-z0-9]{30,}')),
    ('Google (AIza)', ('AIza',), re.compile(r'\bAIza[0-9A-Za-z_-]{35}\b')),
    ('Stripe (sk_live_)', ('_live_',), re.compile(r'\b[sr]k_live_[A-Za-z0-9]{20,}')),
    ('JWT', ('eyJ',), re.compile(r'\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}')),
)

# Variable con nombre de secreto y un valor largo escrito tal cual: NOMBRE = "valor", NOMBRE: 'valor'.
# El valor solo puede tener letras de llave (nada de ``$``, ``{}``, ``%s``, ``<>``: eso es una variable o plantilla).
NOMBRE_SECRETO = r'[A-Za-z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_?KEY|PEPPER|_KEY)[A-Za-z0-9_]*'
ASIGNACION = re.compile(rf'\b({NOMBRE_SECRETO})\b[ \t]*[:=][ \t]*["\'`]([A-Za-z0-9+/_=.-]{{20,}})["\'`]', re.IGNORECASE)
PISTA_DE_ASIGNACION = ('token', 'secret', 'passw', 'api_key', 'apikey', 'private_key', 'privatekey', 'pepper', '_key')

# 1. Valores que se declaran de mentira. Una llave de verdad es azar y no trae estas palabras.
PALABRAS_DE_MENTIRA = re.compile(
    r'prueba|secret[oa]|ejemplo|example|falso|fals[ae]|inventad[oa]|dummy|fake|placeholder|sample|demo|test|sin[-_]valor|'
    r'tu[-_]|mi[-_]clave|clave[-_]|otra[-_]|x{4,}|0{6,}|1234567|abcdef|ABCDEFG|integracion|token-|llave',
    re.IGNORECASE,
)
# 2. El nombre de un parámetro o de una variable (``dcasa_meta.token_rechazado``, ``RESEND_CAMPANAS_API_KEY``): todo en
#    minúsculas o todo en mayúsculas, sin dígitos. Una llave al azar mezcla las dos y trae dígitos.
ES_UN_NOMBRE = re.compile(r'^(?:[a-z][a-z_]*(?:[.:/-][a-z_]+)*|[A-Z][A-Z_]*)$')

# 3. Excepciones a mano: (ruta, texto que coincide) → motivo. Hoy ninguna: los ejemplos de la documentación y de las
#    pruebas ya caen en 1. Si hace falta una, el motivo va aquí, no en un comentario perdido.
EXCEPCIONES = {}


def archivos_versionados():
    salida = subprocess.run(['git', 'ls-files', '-z'], cwd=RAIZ, capture_output=True, check=True).stdout
    for ruta in salida.decode('utf-8', 'surrogateescape').split('\0'):
        if not ruta or ruta.startswith(CARPETAS_SALTADAS) or ruta.endswith(NO_SE_LEEN):
            continue
        archivo = RAIZ / ruta
        if archivo.is_file() and archivo.stat().st_size <= TAMANO_MAXIMO:
            yield ruta, archivo


def es_de_mentira(valor):
    if PALABRAS_DE_MENTIRA.search(valor) or ES_UN_NOMBRE.match(valor):
        return True
    try:   # un valor en base64 que, al abrirlo, es una frase de mentira («clave-inventada...») también lo es
        abierto = base64.b64decode(valor + '=' * (-len(valor) % 4), validate=True).decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        return False
    return bool(PALABRAS_DE_MENTIRA.search(abierto))


def hallazgos_en(texto, ruta=''):
    """Lista de ``(línea, qué)`` con lo que parece una llave de verdad en ``texto``. Nunca devuelve el valor."""
    encontrados = {}
    for nombre, marcas, expresion in PROVEEDORES:
        if not any(marca in texto for marca in marcas):
            continue
        for coincidencia in expresion.finditer(texto):
            valor = coincidencia.group(0)
            if nombre != 'clave privada PEM' and es_de_mentira(valor):
                continue
            if EXCEPCIONES.get((ruta, valor)):
                continue
            encontrados.setdefault(texto.count('\n', 0, coincidencia.start()) + 1, nombre)
    minusculas = texto.lower()
    if any(pista in minusculas for pista in PISTA_DE_ASIGNACION):
        for numero, linea in enumerate(texto.split('\n'), 1):
            if not any(pista in linea.lower() for pista in PISTA_DE_ASIGNACION):
                continue
            for coincidencia in ASIGNACION.finditer(linea):
                valor = coincidencia.group(2)
                if es_de_mentira(valor) or EXCEPCIONES.get((ruta, valor)):
                    continue
                encontrados.setdefault(numero, f'valor escrito en {coincidencia.group(1)}')
    return sorted(encontrados.items())


class TestSinSecretos(unittest.TestCase):

    def test_ningun_archivo_versionado_trae_una_llave(self):
        try:
            archivos = list(archivos_versionados())
        except (OSError, subprocess.CalledProcessError) as error:
            self.skipTest(f'No hay git para listar los archivos versionados: {error}')
        self.assertGreater(len(archivos), 500, 'El escáner casi no encontró archivos: ¿cambió la raíz del repositorio?')
        problemas = []
        for ruta, archivo in archivos:
            texto = archivo.read_bytes()
            if b'\0' in texto[:4096]:
                continue   # binario
            for linea, que in hallazgos_en(texto.decode('utf-8', 'replace'), ruta):
                problemas.append(f'{ruta}:{linea} ({que})')
        self.assertEqual(problemas, [], (
            'Parece haber una llave de verdad en el repositorio (solo se dice archivo y línea, nunca el valor). '
            'Quítala, rota la llave en su proveedor y vuelve a correr; si es un ejemplo, que diga «prueba». '
            'Hallazgos:\n  ' + '\n  '.join(problemas)))

    def test_el_escaner_si_ve_una_llave_de_verdad(self):
        """Sin esta prueba, un escáner roto daría «0 hallazgos» para siempre. Las llaves se arman aquí en partes para
        que este mismo archivo no las contenga escritas."""
        azar = 'Zx9Qw3Er7Ty1Ui5Op2As8Df4Gh6Jk0Lm'
        casos = {
            'clave privada PEM': '-----BEGIN ' + 'RSA PRIVATE KEY-----',
            'Anthropic (sk-ant-)': 'sk-' + 'ant-api03-' + azar + azar,
            'OpenAI/xAI/otros (sk-)': 'sk-' + 'proj-' + azar,
            'AWS (AKIA/ASIA)': 'AK' + 'IA' + 'Q3W7E9R2T5Y8U1I4',
            'GitHub (ghp_, github_pat_)': 'gh' + 'p_' + azar + 'Ab12',
            'Slack (xox)': 'xo' + 'xb-' + '8302947561-Rt5Yh2Nb7Vc4',
            'Meta (EAA)': 'EA' + 'A' + azar + azar + 'Qw',
            'bot de Telegram': '8302947561' + ':' + azar + 'Abc',
            'JWT': 'ey' + 'J' + 'hbGciOiJIUzI1NiJ9.ey' + 'J' + 'zdWIiOiIxMjM0NTY3ODkwIn0.' + azar,
        }
        for nombre, llave in casos.items():
            with self.subTest(nombre):
                self.assertTrue(hallazgos_en(f'x = 1\nclave = {llave}\n'), f'No vio la llave de {nombre}')
        for linea in (f'DCASA_PIN_{"PEPPER"} = "{azar}{azar}"', f'api_{"key"}: \'{azar}\'', f'ODOO_{"TOKEN"}="{azar}"'):
            with self.subTest(linea):
                self.assertEqual([linea_hallada for linea_hallada, _ in hallazgos_en(linea)], [1])

    def test_lo_que_no_es_una_llave_no_se_marca(self):
        for texto in (
            'TOKEN_WORKER = "token-del-worker-de-prueba-0123456789"',       # valor de mentira, dicho en el valor
            'ANTHROPIC_API_KEY: "sk-ant-clave-de-prueba-0123456789"',      # idem, con forma de Anthropic
            "PARAM_TOKEN_ODOO = 'dcasa_conversaciones.juan_odoo_token'",    # el nombre de un parámetro de Odoo
            'SECRETO = "secreto-de-la-app-0123456789abcdef"',
            'cédula 8-123-456 · RUC 155779346-2-2026 DV7 · celular +507 6026-1919',   # lo que marcaría la entropía
            'TOKEN = os.environ["JUAN_WORKER_TOKEN"]',                      # se lee del entorno: no hay valor escrito
        ):
            with self.subTest(texto):
                self.assertEqual(hallazgos_en(texto), [])

    def test_las_excepciones_siguen_haciendo_falta(self):
        """Una excepción que ya no coincide con nada es basura que algún día tapará una llave de verdad."""
        for (ruta, valor), motivo in EXCEPCIONES.items():
            with self.subTest(ruta):
                self.assertTrue(motivo.strip(), 'Toda excepción lleva su motivo')
                self.assertIn(valor, (RAIZ / ruta).read_text(encoding='utf-8'), 'Ya no coincide con el archivo')


if __name__ == '__main__':
    unittest.main()
