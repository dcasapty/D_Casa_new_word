"""Reglas PURAS del pase de los clientes de la web que no tienen chat (sin base de datos, sin reloj).

El cliente que dejó su teléfono en el sitio web (un formulario, un carrito o un apartado) y nunca escribió por
WhatsApp no tiene ventana de 24 horas que esperar: su «día sin respuesta» es el día que lleva su carrito, su apartado
o su formulario sin movimiento. Lo demás es la regla de siempre de la Zona (``reglas.decidir_pase``): pasa si tiene
intención de compra (un carrito, un apartado, una cotización o lo que escribió dice que quiere comprar) y se
descarta, con su porqué, si no.
"""
from .reglas import DESCARTAR, ESPERAR, PASAR

# Un día sin movimiento (las 24 horas de verdad, como con el WhatsApp oficial; decisión de la dueña).
HORAS_SIN_MOVIMIENTO = 24
MAX_CANDIDATOS_WEB = 500


def decidir_pase_web(*, horas_sin_movimiento, tiene_apartado, tiene_carrito, tiene_cotizacion, senales,
                     lo_atiende_una_vendedora):
    """``(decisión, motivo_de_ingreso, por_qué)`` de un cliente de la web sin chat.

    * ``ESPERAR``: todavía no pasó un día sin movimiento, o una vendedora lo trae (tiene tareas pendientes).
    * ``PASAR``: con un apartado, un carrito o una cotización sin completar, o con señales de intención de compra en lo
      que escribió (``senales``: ``[(clave, título)]`` como en ``reglas.senales_en``).
    * ``DESCARTAR``: dejó sus datos pero nada dice que quiera comprar."""
    if horas_sin_movimiento < HORAS_SIN_MOVIMIENTO:
        return ESPERAR, '', 'Todavía no pasó un día sin movimiento.'
    if lo_atiende_una_vendedora:
        return ESPERAR, '', 'Una vendedora lo trae en su lista de pendientes.'
    if tiene_apartado:
        return PASAR, 'apartado', 'Dejó un apartado sin completar en el sitio web.'
    if tiene_carrito:
        return PASAR, 'apartado', 'Dejó un carrito sin completar en el sitio web.'
    if tiene_cotizacion:
        return PASAR, 'cotizacion', 'Tiene una cotización sin pagar y dejó su teléfono en el sitio web.'
    if senales:
        return PASAR, 'intencion', ('Lo que escribió en el sitio web muestra intención de compra: '
                                    + ', '.join(titulo.lower() for _clave, titulo in senales) + '.')
    return DESCARTAR, '', ('Dejó sus datos en el sitio web y no mostró intención de compra (ni carrito, ni apartado, '
                           'ni cotización, ni pidió precio, envío, medidas, fotos o dijo cuándo compra).')
