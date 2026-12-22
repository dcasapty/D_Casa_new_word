"""La línea del pedido (Pago → Bodega → Chofer) en Python puro: cómo se pinta cada paso de un pedido (2026-12-22,
diseños 1, 2 y 7 aprobados por la dueña).

El PASO de un pedido (``pago``, ``caja``, ``en_camino``…) lo dice el servidor en un solo lugar:
``dcasa.mis.pedidos._pasos`` (``dcasa_choferes``), el mismo de «Mis pedidos». Aquí solo se traduce a los tres círculos
de la línea, así las dos pantallas no pueden decir cosas distintas."""

HECHO, AHORA, MAL, ESPERA = 'hecho', 'ahora', 'mal', 'espera'
PAGO, BODEGA, CHOFER = 'pago', 'bodega', 'chofer'
LUGAR = {PAGO: 0, BODEGA: 1, CHOFER: 2}

# paso → (cuál de los tres manda, cómo está, lo que se lee debajo). ``{quien}``: el nombre de pila del chofer o lo que
# se sabe del paso. Sin texto: el nombre del paso ya lo dice todo.
PASOS = {
    'pago': (PAGO, AHORA, ''),
    'comprobante': (PAGO, AHORA, 'Falta mandarlo a Caja'),
    'rechazado': (PAGO, MAL, 'Caja lo rechazó'),
    'foto_pedida': (PAGO, AHORA, 'Esperando otra foto'),
    'caja': (PAGO, AHORA, 'Caja lo está revisando'),
    'como': (BODEGA, AHORA, ''),
    'sin_salida': (BODEGA, AHORA, 'Todavía sin salida'),
    'bodega': (BODEGA, AHORA, 'Lo está alistando'),
    'por_mandar': (CHOFER, AHORA, 'Listo para mandar'),
    'confirmar': (CHOFER, AHORA, 'Falta marcar entregado'),
    'esperando_chofer': (CHOFER, AHORA, 'Nadie lo ha tomado'),
    'con_chofer': (CHOFER, AHORA, 'Lo tiene {quien}'),
    'en_camino': (CHOFER, AHORA, 'En camino con {quien}'),
    'reprogramado': (CHOFER, AHORA, '{quien}'),
    'retiro': (CHOFER, AHORA, 'Listo para retirar'),
    'no_estuvo': (CHOFER, MAL, 'No pudo entregarlo'),
    'devuelto': (CHOFER, MAL, 'Se devolvió'),
    'volvio': (CHOFER, MAL, 'Se devolvió a bodega'),
    'entregado': (CHOFER, HECHO, 'Entregado'),
    'cerrado': (PAGO, HECHO, ''),
    # Sin el módulo de los choferes: Bodega ya lo entregó y no se sabe más.
    'salio': (BODEGA, HECHO, 'Salió de bodega'),
}
TERMINADOS = ('entregado', 'cerrado', 'volvio', 'salio')
MAX_TEXTO = 60


def circulos(paso, pago, detalle='', con_chofer=True):
    """``[(cuál, cómo está, texto)]`` de la línea. ``pago``: ``'pagada'``, ``'abono'`` o ``''``. Un pedido sin pagar
    completo nunca pinta el pago como hecho, aunque ya esté con un chofer."""
    manda, como, texto = PASOS[paso]
    pagada = pago == 'pagada'
    if paso == 'como' and not pagada:
        manda = PAGO
    if '{quien}' in texto:
        quien = ' '.join((detalle or '').split())
        quien = quien.split(' ')[0] if paso != 'reprogramado' else quien[:1].upper() + quien[1:]
        texto = texto.format(quien=quien) if quien else {'con_chofer': 'Lo tiene el chofer'}.get(paso, 'En camino')
    cuales = [PAGO] if paso == 'cerrado' else [PAGO, BODEGA, *([CHOFER] if con_chofer else [])]
    salida = []
    for cual in cuales:
        if cual == manda:
            estado = como
        elif cual == PAGO:
            estado = HECHO if pagada else AHORA
        else:
            estado = HECHO if LUGAR[cual] < LUGAR[manda] else ESPERA
        dice = texto if cual == manda else ''
        if cual == PAGO and estado == AHORA and pago == 'abono' and not dice:
            dice = 'Falta completarlo'
        salida.append((cual, estado, dice[:MAX_TEXTO]))
    return salida
