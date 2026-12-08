"""Las reglas del programa Socios D'CASA, y la aritmética que las aplica.

Traducción a Python de ``compartido/`` del repositorio DCasa-Referidos (Abrinay).
Todo lo de aquí es PURO: entra un número y unas reglas, sale un número. No toca
la base ni lee la hora. Por eso se prueba entero, y por eso la misma función
calcula los puntos en la pantalla de la vendedora y en el asiento que se escribe.

NINGUNA CIFRA ESTÁ ESCRITA AQUÍ. Todas vienen de ``data/puntos.json``, que es la
única fuente y vive en git: cambiar la economía del programa es un commit con
autor y fecha, no un campo que alguien toca en una pantalla.
"""

import json
import re
import secrets
from datetime import timedelta
from fractions import Fraction
from pathlib import Path

PUNTOS_JSON = Path(__file__).resolve().parent.parent / 'data' / 'puntos.json'

# Códigos de socio y de canje: sin ninguna pareja que se confunda al dictarlos
# por teléfono o leerlos en una pantalla rayada (sin O/0, sin I/1/L).
ALFABETO_CODIGO = '23456789ABCDEFGHJKMNPQRSTUVWXYZ'
PREFIJO_CODIGO = 'DCA'
LARGO_CODIGO = 6
LARGO_CODIGO_CANJE = 6
LARGO_PIN = 6
VERSION_TERMINOS = 1

# El candado contra fuerza bruta del PIN: a los 5 fallos, 15 minutos; a los 10, 24 horas.
ESCALONES_CANDADO = ((5, 15), (10, 60 * 24))
# La cuenta de fallos se borra sola si pasan estas horas SIN fallar desde el último fallo y desde que terminó el
# bloqueo (lo que sea más tarde): quien se equivocó hace un mes no arranca hoy con el candado a medio cerrar. Quien
# quiere adivinar un PIN sigue teniendo unos 10 intentos cada dos días.
HORAS_DE_DESCANSO_DEL_CANDADO = 24


class FaltaConfigurar(Exception):
    """La economía está a medio definir: se lanza en vez de devolver cero.

    Un cero se suma sin protestar y deja la compra dando nada, que es el fallo
    silencioso que nadie descubre hasta que un cliente reclama.
    """

    def __init__(self, campo, mensaje):
        super().__init__(mensaje)
        self.campo = campo


def cargar_reglas(ruta=PUNTOS_JSON):
    with open(ruta, encoding='utf-8') as archivo:
        return json.load(archivo)


# ---------------------------------------------------------------------------
# Puntos
# ---------------------------------------------------------------------------

def falta_para_acreditar(reglas):
    falta = []
    a = reglas['acumulacion']
    if a.get('puntosPorDolar') is None:
        falta.append('acumulacion.puntosPorDolar: falta definir cuántos puntos da cada dólar.')
    elif not a['puntosPorDolar'] > 0:
        falta.append('acumulacion.puntosPorDolar tiene que ser mayor que cero.')
    if a.get('baseDeCalculo') not in ('total', 'subtotal'):
        falta.append('acumulacion.baseDeCalculo: falta decidir si los puntos salen del total o del subtotal.')
    return falta


def falta_para_referir(reglas):
    if reglas['referido'].get('puntosAlPadrino') is None:
        return ['referido.puntosAlPadrino: falta definir cuánto gana quien trae a alguien.']
    return []


def base_de_compra(monto_centavos, reglas):
    """Sobre cuánto se calculan los puntos, en centavos enteros de principio a fin."""
    if not isinstance(monto_centavos, int) or isinstance(monto_centavos, bool) or monto_centavos <= 0:
        raise ValueError('El monto de una compra va en centavos enteros y mayores que cero.')
    a = reglas['acumulacion']
    if a['baseDeCalculo'] == 'total':
        return monto_centavos
    if a['baseDeCalculo'] == 'subtotal':
        # Redondeo "mitad hacia arriba" como Math.round de JavaScript.
        return (monto_centavos * 100 * 2 + (100 + a['itbmsPorcentaje'])) // (2 * (100 + a['itbmsPorcentaje']))
    raise FaltaConfigurar('acumulacion.baseDeCalculo', 'Falta decidir si los puntos salen del total o del subtotal.')


def puntos_de_compra(monto_centavos, reglas):
    """Cuántos puntos da una compra. Redondea SIEMPRE hacia abajo."""
    falta = falta_para_acreditar(reglas)
    if falta:
        raise FaltaConfigurar('acumulacion', ' '.join(falta))
    a = reglas['acumulacion']
    minimo = a.get('compraMinimaCentavos')
    if minimo is not None and monto_centavos < minimo:
        return 0
    base = base_de_compra(monto_centavos, reglas)
    # Entero × número puede ser fraccionario (p. ej. 1.5 puntos por dólar): floor explícito.
    puntos = int((base * a['puntosPorDolar']) // 100)
    tope = a.get('puntosMaximosPorCompra')
    if tope is not None and puntos > tope:
        return tope
    return puntos


def saldo(asientos):
    """El saldo es la suma del libro mayor, y nada más."""
    return sum(asiento for asiento in asientos)


def faltan_para(saldo_actual, puntos_del_premio):
    return max(0, puntos_del_premio - saldo_actual)


# ---------------------------------------------------------------------------
# Canje libre (puntos en el carrito web, modo 'todo')
# ---------------------------------------------------------------------------

def puntos_por_dolar_al_canjear(reglas):
    """Cuántos puntos vale un dólar al canjear. Sin la cifra, el canje libre no existe."""
    valor = reglas['canje'].get('puntosPorDolar')
    if valor is None or not valor > 0:
        raise FaltaConfigurar('canje.puntosPorDolar', 'Falta definir cuántos puntos vale un dólar al canjear.')
    return valor


def centavos_de_puntos(puntos, reglas):
    """Cuánto descuento (en centavos) dan unos puntos. Redondea SIEMPRE hacia abajo."""
    if not isinstance(puntos, int) or isinstance(puntos, bool) or puntos <= 0:
        raise ValueError('Los puntos a canjear van en enteros mayores que cero.')
    return puntos * 100 // puntos_por_dolar_al_canjear(reglas)


def puntos_que_caben(centavos, reglas):
    """Cuántos puntos, como máximo, se pueden gastar contra un importe sin pasarse de él."""
    if centavos <= 0:
        return 0
    return centavos * puntos_por_dolar_al_canjear(reglas) // 100


# ---------------------------------------------------------------------------
# Premios: cuántos puntos pedir por un premio y cuánto hay que comprar para ganarlos
# ---------------------------------------------------------------------------

def _hacia_arriba(fraccion):
    """Entero más cercano hacia arriba de una fracción exacta (sin coma flotante)."""
    return -((-fraccion.numerator) // fraccion.denominator)


def puntos_para_centavos(centavos, reglas):
    """Cuántos puntos SUGERIR por un premio que vale ``centavos``: la regla del canje (canje.puntosPorDolar) al
    revés y hacia arriba, para que un premio nunca salga más barato en puntos que lo que vale. Es una sugerencia para
    Gerencia (Socios > Premios), no una cifra del programa: quien arma el premio la puede cambiar."""
    if not isinstance(centavos, int) or isinstance(centavos, bool) or centavos <= 0:
        return 0
    return _hacia_arriba(Fraction(centavos) * Fraction(str(puntos_por_dolar_al_canjear(reglas))) / 100)


def compras_para_ganar(puntos, reglas):
    """Cuánto tiene que comprar un cliente (centavos) para ganar ``puntos`` con sus compras: la regla de acumulación
    (acumulacion.puntosPorDolar) al revés y hacia arriba. ``None`` si esa regla no está definida o no hay puntos."""
    if not isinstance(puntos, int) or isinstance(puntos, bool) or puntos <= 0 or falta_para_acreditar(reglas):
        return None
    return _hacia_arriba(Fraction(puntos) * 100 / Fraction(str(reglas['acumulacion']['puntosPorDolar'])))


# ---------------------------------------------------------------------------
# Misiones (sección «misiones» de puntos.json, versión 6)
# ---------------------------------------------------------------------------

# Las misiones que el código sabe comprobar, en el orden en que se enseñan.
MISIONES = ('registro', 'perfil', 'resena')
# Lo que puede pedir la misión «perfil» (misiones.perfil.campos).
CAMPOS_PERFIL = ('correoVerificado', 'cumpleanos')


def _puntos_validos(valor):
    """Una cifra de puntos usable: entero mayor que cero. ``null``, ``PENDIENTE`` o un cero apagan."""
    return isinstance(valor, int) and not isinstance(valor, bool) and valor > 0


def campos_del_perfil(reglas):
    """Lo que exige la misión «perfil», o ``()`` si la lista falta, está vacía o trae algo que el código no sabe
    comprobar: entonces la misión no se paga (mejor apagada que pagada por algo que nadie revisó)."""
    campos = ((reglas.get('misiones') or {}).get('perfil') or {}).get('campos')
    if not isinstance(campos, list) or not campos or any(c not in CAMPOS_PERFIL for c in campos):
        return ()
    return tuple(dict.fromkeys(campos))


def misiones_activas(reglas):
    """``{misión: puntos}`` de las misiones con cifra, en el orden de ``MISIONES``. Una en ``null`` no existe."""
    seccion = reglas.get('misiones') or {}
    activas = {}
    for clave in MISIONES:
        puntos = (seccion.get(clave) or {}).get('puntos')
        if not _puntos_validos(puntos):
            continue
        if clave == 'perfil' and not campos_del_perfil(reglas):
            continue
        activas[clave] = puntos
    return activas


def saldo_canjeable(saldo_actual, puntos_de_misiones, ya_compro):
    """Lo que el socio puede USAR hoy. Los puntos de misiones se ven en el saldo pero no se canjean hasta su primera
    compra que dio puntos: antes de eso, el saldo menos lo que ganó con misiones (nunca menos de cero)."""
    if ya_compro or puntos_de_misiones <= 0:
        return max(0, saldo_actual)
    return max(0, saldo_actual - puntos_de_misiones)


# Cuánto vale el enlace para verificar el correo. No es una cifra de puntos: es seguridad, como el candado del PIN.
HORAS_ENLACE_CORREO = 48
# Cada cuánto se puede pedir otro enlace (que nadie use el botón para llenarle de correos el buzón a alguien).
MINUTOS_ENTRE_ENLACES = 5

# Cuántas veces por hora puede una cuenta probar a guardar un correo desde Mi cuenta (que nadie la use para averiguar
# qué correos son de otros clientes, ni para mandar correos a direcciones ajenas).
CORREOS_POR_HORA = 5

# «Olvidé mi PIN» y «Atender a un socio» (models/acceso.py). Tampoco son cifras de puntos: son seguridad.
# Cuánto vale el enlace con que el cliente elige un PIN nuevo (le llega por correo o por WhatsApp)…
MINUTOS_ENLACE_PIN = 30
# …y el código que la vendedora le dicta en el mostrador (más corto: el cliente está ahí mismo).
MINUTOS_CODIGO_PIN = 15
LARGO_CODIGO_PIN = 8
# Códigos o celulares equivocados antes de que ese enlace o ese código deje de servir.
INTENTOS_ACCESO = 5
# Correos de «Olvidé mi PIN» por hora en todo el sitio: que nadie gaste con eso el cupo de correos de las facturas.
ENLACES_PIN_POR_HORA = 40


def como_dolares(centavos):
    signo = '-' if centavos < 0 else ''
    enteros, resto = divmod(abs(centavos), 100)
    return f'{signo}${enteros:,}.{resto:02d}'


def como_puntos(puntos):
    return f'{puntos:,}'


def a_centavos(monto):
    """Un importe de Odoo (float con 2 decimales) a centavos enteros sin error de coma flotante."""
    return int(round(round(float(monto), 2) * 100))


# ---------------------------------------------------------------------------
# Códigos
# ---------------------------------------------------------------------------

def nuevo_codigo_socio():
    return PREFIJO_CODIGO + ''.join(secrets.choice(ALFABETO_CODIGO) for _ in range(LARGO_CODIGO))


def nuevo_codigo_canje():
    return ''.join(secrets.choice(ALFABETO_CODIGO) for _ in range(LARGO_CODIGO_CANJE))


def codigo_normal(valor):
    return re.sub(r'[\s-]', '', valor or '').upper()


def es_codigo_valido(codigo):
    return (
        len(codigo) == len(PREFIJO_CODIGO) + LARGO_CODIGO
        and codigo.startswith(PREFIJO_CODIGO)
        and all(c in ALFABETO_CODIGO for c in codigo[len(PREFIJO_CODIGO):])
    )


# ---------------------------------------------------------------------------
# Personas
# ---------------------------------------------------------------------------

def solo_digitos(valor):
    return re.sub(r'\D', '', valor or '')


def entero_ascii(valor):
    """El entero que escribió alguien en un formulario o en una dirección (``'12'``), o ``None`` si no son solo las
    cifras 0-9 (o son demasiadas). Nunca lanza: ``str.isdigit()`` da True para «²» y otros signos, y ``int()``
    revienta con ellos (y con un número de miles de cifras): una página no puede dar 500 por lo que escribe un
    visitante."""
    texto = valor.strip() if isinstance(valor, str) else ''
    return int(texto) if texto.isascii() and texto.isdigit() and len(texto) <= 18 else None


def celular_normal(valor):
    """Los ocho dígitos nacionales: '+507 6026-1919' y '60261919' son la misma persona."""
    digitos = solo_digitos(valor)
    return digitos[-8:] if len(digitos) > 8 else digitos


def celular_fmt(normal):
    """'61234567' → '6123-4567', como se escribe en Panamá."""
    return f'{normal[:4]}-{normal[4:]}' if normal and len(normal) == 8 else (normal or '')


def celular_valido(normal):
    return bool(re.fullmatch(r'[234567]\d{7}', normal or ''))


def celular_de_mostrador(valor):
    """El celular como lo teclea la vendedora («6123-4567», «6123 4567», «+507 6123-4567», «50761234567»,
    «0050761234567») en sus ocho dígitos, o ``''`` si no es un número de Panamá. A diferencia de ``celular_normal``
    no recorta un número largo: uno de otro país no se confunde con uno de aquí."""
    digitos = solo_digitos(valor)
    if digitos.startswith('00'):
        digitos = digitos[2:]
    if len(digitos) == 11 and digitos.startswith('507'):
        digitos = digitos[3:]
    return digitos if celular_valido(digitos) else ''


def nuevo_codigo_pin():
    """El código de un solo uso que la vendedora le dicta al cliente para que elija su PIN: solo números."""
    return ''.join(secrets.choice('0123456789') for _ in range(LARGO_CODIGO_PIN))


def codigo_pin_fmt(codigo):
    """'48219053' → '4821 9053': en dos grupos se dicta sin equivocarse."""
    medio = LARGO_CODIGO_PIN // 2
    return f'{codigo[:medio]} {codigo[medio:]}' if codigo and len(codigo) == LARGO_CODIGO_PIN else (codigo or '')


EXPLICACION_PIN = {
    'largo': f'Tu PIN son {LARGO_PIN} números.',
    'no-son-digitos': 'El PIN son solo números, sin letras ni espacios.',
    'repetidos': 'Ese PIN es muy fácil de adivinar. Usa números distintos.',
    'secuencia': 'Ese PIN es muy fácil de adivinar. Evita los números seguidos.',
    'es-el-telefono': 'No uses parte de tu número de celular: es lo primero que alguien probaría.',
}


def problema_del_pin(pin, celular=''):
    valor = (pin or '').strip()
    if len(valor) != LARGO_PIN:
        return 'largo'
    if not (valor.isascii() and valor.isdigit()):   # «²» pasa isdigit() y revienta int() más abajo
        return 'no-son-digitos'
    if len(set(valor)) == 1:
        return 'repetidos'
    digitos = [int(d) for d in valor]
    if all(i == 0 or d == digitos[i - 1] + 1 for i, d in enumerate(digitos)) or \
       all(i == 0 or d == digitos[i - 1] - 1 for i, d in enumerate(digitos)):
        return 'secuencia'
    for i in range(len(celular) - LARGO_PIN + 1):
        if celular[i:i + LARGO_PIN] == valor:
            return 'es-el-telefono'
    return None


def cumple_valido(valor):
    """'MM-DD' u opcional (vacío). Sin año: no hace falta para felicitar a nadie."""
    v = (valor or '').strip()
    if not v:
        return True
    partes = re.fullmatch(r'(\d{2})-(\d{2})', v)
    if not partes:
        return False
    mes, dia = int(partes[1]), int(partes[2])
    if not 1 <= mes <= 12 or dia < 1:
        return False
    return dia <= (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[mes - 1]


def nombre_publico(nombre, apellido=''):
    """De un tercero solo salen el nombre y la inicial del apellido."""
    nombre = (nombre or '').strip()
    apellido = (apellido or '').strip()
    return f'{nombre} {apellido[0].upper()}.' if apellido else nombre


# ---------------------------------------------------------------------------
# Facturas
# ---------------------------------------------------------------------------

def factura_normal(valor):
    """'F-001234', 'f 001234' y 'F1234' son la misma factura: una factura, una carga."""
    limpia = re.sub(r'[\s\-_./]', '', (valor or '').upper())
    return re.sub(r'^([A-Z]*)0+(?=\d)', r'\1', limpia)


# ---------------------------------------------------------------------------
# Candado del PIN
# ---------------------------------------------------------------------------

def bloqueo_tras(fallos, ahora):
    minutos = 0
    for umbral, duracion in ESCALONES_CANDADO:
        if fallos >= umbral:
            minutos = duracion
    return ahora + timedelta(minutes=minutos) if minutos else None


def sigue_bloqueada(bloqueado_hasta, ahora):
    return bool(bloqueado_hasta) and bloqueado_hasta > ahora


def fallos_que_cuentan(fallos, ultimo_fallo, bloqueado_hasta, ahora):
    """Los fallos que siguen contando. Vuelven a cero si la persona lleva ``HORAS_DE_DESCANSO_DEL_CANDADO`` sin fallar,
    contadas desde su último fallo o desde que terminó el bloqueo (lo más tarde). Sin la hora del último fallo (fichas
    de antes), cuenta desde el fin del bloqueo; si tampoco la hay, no se borra nada."""
    desde = max((momento for momento in (ultimo_fallo, bloqueado_hasta) if momento), default=None)
    if fallos and desde and ahora - desde >= timedelta(hours=HORAS_DE_DESCANSO_DEL_CANDADO):
        return 0
    return fallos or 0


def cuanto_queda(bloqueado_hasta, ahora):
    minutos = -(-int((bloqueado_hasta - ahora).total_seconds()) // 60)
    if minutos <= 1:
        return 'un minuto'
    if minutos < 60:
        return f'{minutos} minutos'
    horas = -(-minutos // 60)
    return 'una hora' if horas == 1 else f'{horas} horas'
