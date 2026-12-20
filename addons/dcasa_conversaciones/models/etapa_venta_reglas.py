"""La etiqueta de venta de cada cliente (pedido del dueño, 2026-12-20: «la Zona como un Super CRM de ventas»). Funciones
PURAS: sin base de datos.

Un solo vocabulario para Conversaciones (``dcasa.conversacion``) y la Zona de Ataque (``dcasa.za.caso``): once
etiquetas que propuso el dueño, sobre todo para que las vendedoras filtren, y que la Zona usa para decidir quién sale
de su lista.

* **Las pone una persona** con un toque (la ficha de Conversaciones, «⋯» de la Zona): todas. «Compró» y «Completado» a
  mano piden una nota cuando el sistema todavía no ve la compra (las mismas reglas de «Compró» a mano del desenlace).
  «Perdió interés» pide el motivo (los de «Perdido»: es el mismo desenlace con otro nombre).
* **Las pone el sistema solo** donde lo sabe: «Compró» con el pago; «Espera envío» con el pago y el envío a domicilio
  sin entregar; «Ya tiene su pedido» cuando el chofer (o una persona) marca «Entregado»; «Completado» con el pago
  completo y la entrega (o el retiro en la tienda), si el ajuste está encendido; «No responde» a los N días sin que el
  cliente conteste a lo último que le mandamos. Lo que puso una persona no lo pisa nada automático, salvo la cadena de
  la compra y la entrega (que solo avanza).
* **Un agente de IA** (MCP: Brian, Stacy, Grok) solo pone las «suaves»: Atendido, Seguimiento, Pensativo, A punto de
  pagar e Irá a la tienda. «Perdió interés» solo por ``descartar_lead`` con un motivo que dijo el cliente.
* **La Zona** solo deja salir a un cliente con «Completado» o «Perdió interés».
"""

ATENDIDO = 'atendido'
COMPRO = 'compro'
ESPERA_ENVIO = 'espera_envio'
YA_TIENE = 'ya_tiene_pedido'
SEGUIMIENTO = 'seguimiento'
COMPLETADO = 'completado'
PERDIO_INTERES = 'perdio_interes'
IRA_A_LA_TIENDA = 'ira_a_la_tienda'
PENSATIVO = 'pensativo'
A_PUNTO_DE_PAGAR = 'a_punto_de_pagar'
NO_RESPONDE = 'no_responde'

# En el orden en que las escribió el dueño (así salen en el menú y en el filtro).
ETAPAS = [
    (ATENDIDO, 'Atendido'),
    (COMPRO, 'Compró'),
    (ESPERA_ENVIO, 'Espera envío'),
    (YA_TIENE, 'Ya tiene su pedido'),
    (SEGUIMIENTO, 'Seguimiento'),
    (COMPLETADO, 'Completado'),
    (PERDIO_INTERES, 'Perdió interés'),
    (IRA_A_LA_TIENDA, 'Irá a la tienda'),
    (PENSATIVO, 'Pensativo'),
    (A_PUNTO_DE_PAGAR, 'A punto de pagar'),
    (NO_RESPONDE, 'No responde'),
]
NOMBRES = dict(ETAPAS)
CLAVES = tuple(NOMBRES)
ICONOS = {
    ATENDIDO: '💬', COMPRO: '✅', ESPERA_ENVIO: '🚚', YA_TIENE: '📦', SEGUIMIENTO: '⏰', COMPLETADO: '🏁',
    PERDIO_INTERES: '❌', IRA_A_LA_TIENDA: '🏬', PENSATIVO: '🤔', A_PUNTO_DE_PAGAR: '💳', NO_RESPONDE: '🔕',
}
# El tono de la etiqueta (la pantalla lo pinta con variables que tienen su versión de noche): azul (en curso), verde
# (compró), ámbar (falta algo nuestro), prioridad (azul con letra amarilla: «A punto de pagar»), rojo y gris.
TONOS = {
    ATENDIDO: 'azul', SEGUIMIENTO: 'azul', PENSATIVO: 'azul', IRA_A_LA_TIENDA: 'azul',
    COMPRO: 'verde', YA_TIENE: 'verde', COMPLETADO: 'verde',
    ESPERA_ENVIO: 'ambar', A_PUNTO_DE_PAGAR: 'prioridad',
    PERDIO_INTERES: 'rojo', NO_RESPONDE: 'gris',
}

# Las que un agente de IA puede poner (nunca cierran nada).
SUAVES = (ATENDIDO, SEGUIMIENTO, PENSATIVO, A_PUNTO_DE_PAGAR, IRA_A_LA_TIENDA)
# Con estas el cliente sale de la Zona.
SALEN_DE_LA_ZONA = (COMPLETADO, PERDIO_INTERES)
# La cadena de la compra y la entrega, en orden: lo automático solo la hace avanzar.
CADENA = (COMPRO, ESPERA_ENVIO, YA_TIENE, COMPLETADO)
# Después de la venta, antes de «Completado»: el cliente sigue en la Zona (si el ajuste lo deja) hasta terminar.
POSTVENTA = (COMPRO, ESPERA_ENVIO, YA_TIENE)
# Las que pide una nota a mano cuando el sistema no ve la compra.
PIDEN_NOTA_SIN_COMPRA = (COMPRO, COMPLETADO)

# «No responde»: a los N días sin que el cliente conteste a lo último que mandamos (ajuste; 0 = apagado).
DIAS_NO_RESPONDE = 3
# Lo más atrás que mira «No responde» (más viejo que esto no es «no responde», es historia).
DIAS_MAXIMOS_NO_RESPONDE = 30
# Cuántos días después de comprar sigue un cliente en la Zona esperando su «Completado» (después, ya no es de la Zona).
DIAS_POSTVENTA_EN_LA_ZONA = 45

AYUDA = ('Toca una etiqueta para ponerla. «Compró», «Espera envío», «Ya tiene su pedido» y «Completado» se ponen '
         'solas con el pago y la entrega.')


def es_valida(clave):
    return clave in NOMBRES


def puede_poner_agente(clave):
    return clave in SUAVES


def etiqueta(clave):
    """«💳 A punto de pagar» (vacío sin etiqueta)."""
    return f'{ICONOS[clave]} {NOMBRES[clave]}' if clave in NOMBRES else ''


def avanza(actual, nueva):
    """¿``nueva`` (de la cadena de la compra) es un paso adelante de ``actual``? Fuera de la cadena, siempre (la compra
    manda sobre cualquier etiqueta de antes)."""
    if nueva not in CADENA:
        return False
    if actual not in CADENA:
        return True
    return CADENA.index(nueva) > CADENA.index(actual)


def etapa_por_venta(pagado_completo, a_domicilio, entregado, completar_solo=True):
    """La etiqueta de una venta pagada, por cómo va su entrega.

    * entregado (o retirado en la tienda) y pagado completo → «Completado» (si ``completar_solo``; si no, «Ya tiene
      su pedido»); entregado sin terminar de pagar → «Ya tiene su pedido»;
    * a domicilio sin entregar → «Espera envío»;
    * retiro en la tienda todavía sin retirar → «Compró».
    """
    if entregado:
        return COMPLETADO if pagado_completo and completar_solo else YA_TIENE
    if a_domicilio:
        return ESPERA_ENVIO
    return COMPRO


def de_desenlace(desenlace):
    """La etiqueta que corresponde a un desenlace viejo (la migración y el espejo): compro → Compró, perdido → Perdió
    interés, volver → Seguimiento."""
    return {'compro': COMPRO, 'perdido': PERDIO_INTERES, 'volver': SEGUIMIENTO}.get(desenlace)


def opciones(agente=False):
    """Lo que ofrece el menú: cada etiqueta con su ícono, su tono y lo que pide (motivo, fecha, nota). Un agente solo ve
    las suaves."""
    salida = []
    for clave, nombre in ETAPAS:
        if agente and clave not in SUAVES:
            continue
        salida.append({'clave': clave, 'nombre': nombre, 'icono': ICONOS[clave], 'tono': TONOS[clave],
                       'pide_motivo': clave == PERDIO_INTERES, 'pide_fecha': clave == SEGUIMIENTO,
                       'pide_nota': clave in PIDEN_NOTA_SIN_COMPRA})
    return salida


def como_dict(clave, auto=False, por='', en=None, fecha=None):
    """La etiqueta como la pintan las dos pantallas (``en`` y ``fecha`` ya en texto ISO o ``None``)."""
    if clave not in NOMBRES:
        return {'clave': None, 'nombre': '', 'icono': '', 'etiqueta': '', 'tono': '', 'auto': False, 'por': '',
                'en': None, 'fecha': None, 'prioridad': False}
    return {'clave': clave, 'nombre': NOMBRES[clave], 'icono': ICONOS[clave], 'etiqueta': etiqueta(clave),
            'tono': TONOS[clave], 'auto': bool(auto), 'por': por or '', 'en': en, 'fecha': fecha,
            'prioridad': clave == A_PUNTO_DE_PAGAR}
