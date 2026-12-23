"""«Mis pedidos» en Python puro y sin base de datos: los pasos de un pedido, a quién le toca y qué botón lleva
(diseño de Avalon aprobado el 2026-12-21; docs/CHOFERES.md › «Mis pedidos»).

Un pedido está en UN paso y cada paso está en manos de alguien:

* ``persona``: le toca a quien vendió. El cuadro lleva un botón. Con ``problema``, sale primero, en rojo y con su
  motivo;
* ``otros``: lo tiene Caja, Bodega, el chofer o el cliente. El cuadro solo dice dónde está;
* ``fin``: ya se entregó (o no queda nada por entregar).

El que decide en cuál está cada pedido es el servidor (``models/mis_pedidos_paso.py``), para toda la página de una vez.
"""
from datetime import date, timedelta

PERSONA, OTROS, FIN = 'persona', 'otros', 'fin'

# clave: (orden, en manos de quién, ¿problema?, lo que dice, el botón, la acción del botón)
PASOS = {
    'rechazado': (10, PERSONA, True, 'Caja lo rechazó', 'Pedir otra foto', 'otra_foto'),
    'no_estuvo': (11, PERSONA, True, 'El chofer no pudo entregarlo', 'Volver a mandarlo', 'reofrecer'),
    'devuelto': (12, PERSONA, True, 'Se devolvió', 'Escribirle al cliente', 'chat'),
    'pago': (20, PERSONA, False, 'Falta el pago', 'Mandar a Caja', 'caja'),
    'comprobante': (21, PERSONA, False, 'El cliente mandó su comprobante', 'Mandar a Caja', 'caja'),
    'como': (30, PERSONA, False, 'Falta decir cómo se entrega', 'Elegir entrega', 'entrega'),
    'por_mandar': (40, PERSONA, False, 'Pagado y listo', 'Mandar al chofer', 'chofer'),
    'confirmar': (50, PERSONA, False, 'Salió de bodega hace más de un mes', 'Marcar entregado', 'entregado'),
    'foto_pedida': (60, OTROS, False, 'Esperando otra foto del cliente', '', ''),
    'caja': (61, OTROS, False, 'Caja revisa el pago', '', ''),
    'sin_salida': (62, OTROS, False, 'Bodega todavía no tiene la salida', '', ''),
    'bodega': (63, OTROS, False, 'Bodega lo está alistando', '', ''),
    'esperando_chofer': (64, OTROS, False, 'Esperando que un chofer lo tome', '', ''),
    'con_chofer': (65, OTROS, False, 'Con el chofer', '', ''),
    'en_camino': (66, OTROS, False, 'En camino', '', ''),
    'reprogramado': (67, OTROS, False, 'Reprogramado', '', ''),
    'retiro': (68, OTROS, False, 'Listo para retirar en la tienda', '', ''),
    'entregado': (90, FIN, False, 'Entregado', '', ''),
    'volvio': (91, FIN, False, 'Se devolvió y ya está en bodega', '', ''),
    'cerrado': (92, FIN, False, 'Pagado: no lleva entrega', '', ''),
}
# Lo que hacen la persona de la Zona y Gerencia con o sin caso; a los demás, el botón les abre el chat del cliente.
ACCIONES_DE_LA_ZONA = ('otra_foto', 'caja', 'entrega')
MAX_MOTIVO = 90

DIAS = ('Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo')
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')


def orden(clave):
    return PASOS[clave][0]


def en_manos_de(clave):
    return PASOS[clave][1]


def es_problema(clave):
    return PASOS[clave][2]


def activo(clave):
    return en_manos_de(clave) != FIN


def filtro(clave):
    """``(id, nombre)`` de la ficha de arriba donde cae ese paso. Lo que le toca a la persona se agrupa por SU BOTÓN
    («Mandar a Caja» junta al que falta el pago y al que ya mandó su comprobante); un problema y lo que está en manos
    de otros, por lo que dice el cuadro. El id de un botón lleva ``hacer_`` delante: «Mandar a Caja» (la acción
    ``caja``) no es «Caja revisa el pago» (el paso ``caja``)."""
    _orden, quien, problema, texto, boton, accion = PASOS[clave]
    if quien == PERSONA and not problema:
        return f'hacer_{accion}', boton
    return clave, texto


def filtros(claves):
    """Las fichas con su contador, ``[{'id', 'nombre', 'cuantos'}]``, de los pasos de los pedidos activos (uno por
    pedido): en el orden de la página (lo urgente primero) y solo las que tienen algún pedido."""
    cuenta, primero = {}, {}
    for clave in claves:
        ficha = filtro(clave)
        cuenta[ficha] = cuenta.get(ficha, 0) + 1
        primero[ficha] = min(primero.get(ficha, orden(clave)), orden(clave))
    return [{'id': ficha[0], 'nombre': ficha[1], 'cuantos': cuenta[ficha]}
            for ficha in sorted(cuenta, key=primero.get)]


def mas_urgente(pasos):
    """De los pasos de las salidas (y del pago) de un pedido, el que manda: ``[(clave, datos)]`` → uno. Lo ya terminado
    solo cuenta si no queda nada vivo."""
    vivos = [p for p in pasos if activo(p[0])]
    return min(vivos or pasos, key=lambda p: orden(p[0]))


def motivo(clave, detalle=''):
    """«Caja lo rechazó: no se lee»: el motivo de un problema, corto, en minúscula y sin punto al final."""
    detalle = ' '.join((detalle or '').split()).rstrip('.').strip()
    if not detalle:
        return PASOS[clave][3]
    detalle = detalle[:1].lower() + detalle[1:]
    if len(detalle) > MAX_MOTIVO:
        detalle = detalle[:MAX_MOTIVO - 1].rstrip() + '…'
    return f'{PASOS[clave][3]}: {detalle}'


def hora_txt(momento):
    """«2:40 PM» de un momento que ya está en hora de Panamá."""
    return f'{momento.hour % 12 or 12}:{momento.minute:02d} {"AM" if momento.hour < 12 else "PM"}'


def dia_txt(dia, hoy):
    """El título de un día en «Ver días anteriores»: «Ayer», «Sábado 19 de diciembre» o, de otro año, con el año."""
    if not isinstance(dia, date):
        return ''
    if dia == hoy:
        return 'Hoy'
    if dia == hoy - timedelta(days=1):
        return 'Ayer'
    texto = f'{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}'
    return texto if dia.year == hoy.year else f'{texto} de {dia.year}'
