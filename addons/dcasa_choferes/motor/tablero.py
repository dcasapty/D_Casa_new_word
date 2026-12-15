"""El tablero de entregas (Envíos › Tablero de entregas), en Python puro y sin base de datos.

Pedido del dueño (2026-12-15): «después de mandar un pedido al chofer no hay forma de saber cuántos se mandaron y
cuáles no, cuáles ya tomó un chofer o cuándo un chofer devuelve uno… o cuando un cliente dice que no estará en casa».
El tablero pone cada pedido a domicilio en UNA columna, con su número grande arriba:

* ``por_mandar``: pagado completo y a domicilio, y todavía nadie lo mandó al chofer (sin entrega o «esperando»); también
  el que se reprogramó y ya le llegó el día.
* ``sin_tomar``: mandado (``disponible``), ningún chofer lo ha tomado.
* ``en_camino``: lo lleva un chofer (``tomada``).
* ``reprogramar``: el cliente no estuvo (``no_estuvo``) o se reprogramó para otro día que todavía no llega.
* ``devuelta``: se devolvió y Bodega todavía no dice que lo recibió.
* ``entregada_hoy``: entregado hoy (día de Panamá).

Lo que no cae en ninguna (entregado otro día, devuelto y ya recibido, «ya no hace falta») no sale en el tablero: sigue
en Envíos › Entregas de los choferes, con su libro.
"""
from datetime import date, timedelta

ETAPAS = [
    ('por_mandar', 'Por mandar al chofer'),
    ('sin_tomar', 'Mandado, sin tomar'),
    ('en_camino', 'En camino'),
    ('reprogramar', 'Cliente no estaba / reprogramar'),
    ('devuelta', 'Devuelto: falta recibir en bodega'),
    ('entregada_hoy', 'Entregado hoy'),
]
NOMBRES_ETAPA = dict(ETAPAS)

# Desde qué estados se puede reprogramar una entrega (lo ya cerrado o cancelado, no).
REPROGRAMABLES = ('pendiente', 'disponible', 'tomada', 'no_estuvo')

MOTIVOS = [
    ('no_estara', 'El cliente no estará en casa'),
    ('otro_dia', 'El cliente pidió otro día'),
    ('no_contesto', 'El cliente no contestó'),
    ('otro', 'Otro motivo (escríbelo en la nota)'),
]
NOMBRES_MOTIVO = dict(MOTIVOS)
MAX_FRANJA = 60
# Solo una guarda contra una fecha escrita mal (un año de más): no es una regla del negocio.
MAX_DIAS_ADELANTE = 120
MIN_NOTA_OTRO = 3


def etapa(estado, *, hoy, reprogramada_para=None, recibida=False, cerrada_dia=None):
    """La columna del tablero de una entrega (``estado`` ``None``: un pedido pagado a domicilio que todavía no tiene
    entrega del chofer). ``None`` si no va en el tablero."""
    if estado is None:
        return 'por_mandar'
    if estado == 'pendiente':
        if reprogramada_para and reprogramada_para > hoy:
            return 'reprogramar'
        return 'por_mandar'
    if estado == 'disponible':
        return 'sin_tomar'
    if estado == 'tomada':
        return 'en_camino'
    if estado == 'no_estuvo':
        return 'reprogramar'
    if estado == 'devuelta':
        return None if recibida else 'devuelta'
    if estado == 'entregada':
        return 'entregada_hoy' if cerrada_dia == hoy else None
    return None


def reprogramada_a_futuro(reprogramada_para, hoy):
    """¿Se acordó con el cliente un día que todavía no llega? (Entonces no se le ofrece a los choferes antes.)"""
    return bool(reprogramada_para) and reprogramada_para > hoy


def franja_limpia(texto):
    if not isinstance(texto, str):
        return ''
    return ' '.join(texto.split())[:MAX_FRANJA]


def problema_de_reprogramar(fecha, motivo, hoy, nota=''):
    """Por qué no se puede reprogramar así (``None`` si se puede), en palabras sencillas."""
    if not isinstance(fecha, date):
        return 'Escoge el día que acordaste con el cliente.'
    if fecha < hoy:
        return 'Ese día ya pasó: escoge hoy o un día que venga.'
    if fecha > hoy + timedelta(days=MAX_DIAS_ADELANTE):
        return 'Ese día está muy lejos: revisa la fecha.'
    if motivo not in NOMBRES_MOTIVO:
        return 'Escoge el motivo.'
    if motivo == 'otro' and len(' '.join(str(nota or '').split())) < MIN_NOTA_OTRO:
        return 'Escribe en la nota qué pasó.'
    return None


def para_txt(fecha, franja=''):
    """«Para el 18/12/2026 · de 2 a 5 de la tarde» (vacío sin fecha)."""
    if not isinstance(fecha, date):
        return ''
    texto = f'Para el {fecha.strftime("%d/%m/%Y")}'
    franja = franja_limpia(franja)
    return f'{texto} · {franja}' if franja else texto


def tiempo_txt(segundos):
    """«hace 5 min», «hace 2 h 10 min», «hace 3 días» (nunca negativo; vacío si no se sabe)."""
    if isinstance(segundos, bool) or not isinstance(segundos, (int, float)):
        return ''
    minutos = max(0, int(segundos // 60))
    if minutos < 1:
        return 'hace un momento'
    if minutos < 60:
        return f'hace {minutos} min'
    horas, resto = divmod(minutos, 60)
    if horas < 24:
        return f'hace {horas} h' + (f' {resto} min' if resto else '')
    dias = horas // 24
    return f'hace {dias} día' + ('' if dias == 1 else 's')


def en_alerta(etapa_, segundos, minutos_sin_tomar, para_hoy_o_antes=False):
    """¿La tarjeta va en rojo? «Mandado, sin tomar» pasados los minutos del aviso «pedido sin tomar» (0 lo apaga), y
    «Por mandar» de un pedido reprogramado cuyo día ya llegó (hay que mandarlo hoy)."""
    if etapa_ == 'sin_tomar':
        return (isinstance(minutos_sin_tomar, int) and minutos_sin_tomar > 0 and isinstance(segundos, (int, float))
                and segundos >= minutos_sin_tomar * 60)
    if etapa_ == 'por_mandar':
        return bool(para_hoy_o_antes)
    return False


def nombre_de_pila(nombre):
    nombre = ' '.join(str(nombre or '').split())
    return nombre.split()[0].capitalize() if nombre else ''


def texto_reprogramada_chofer(nombre, numero, para):
    """El texto FIJO del aviso por WhatsApp al chofer que llevaba un pedido que se reprogramó: solo su nombre de pila,
    el número de la entrega y el día. Nunca el cliente, su teléfono, la dirección ni dinero."""
    pila = nombre_de_pila(nombre)
    saludo = f'Hola {pila}' if pila else 'Hola'
    return f'{saludo}, el pedido {numero} se reprogramó ({para.lower()}): ya no lo lleves por ahora.'
