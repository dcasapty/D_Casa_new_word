"""Cómo le cuenta «Mi cuenta» al cliente dónde va su pedido a domicilio, en Python puro y sin base de datos.

Los estados salen de la pantalla de los choferes (``dcasa_choferes``, docs/CHOFERES.md «Estados»). Aquí NO se importa
nada de ese módulo (puede no estar instalado): solo se traducen sus palabras a las del cliente.

* ``pendiente`` y ``disponible`` → «Preparando tu pedido» (todavía no sale de la tienda).
* ``tomada`` → «En camino» (un chofer ya lo lleva).
* ``entregada`` → «Entregada».
* ``no_estuvo`` y ``devuelta`` → «No pudimos entregarla» (con una frase amable y qué hacer: escribirnos).
* ``cancelada`` («ya no hace falta»: Bodega lo despachó sin chofer o se canceló) no cuenta: la compra se cuenta con lo
  de siempre (la salida de bodega).

**Lo que el cliente nunca ve**: ni el nombre, ni el teléfono, ni la foto del chofer; ni las notas del libro; ni el
número interno de la entrega ni su código. Las funciones de aquí solo reciben el estado, el intento y la fecha de
cierre de cada entrega, y :func:`recortar` deja pasar únicamente las claves de ``CLAVES_ENVIO`` y ``CLAVES_PARTE`` (una
lista blanca, como la de los choferes): lo que no está ahí no sale hacia el cliente aunque alguien lo agregue por
descuido.

Las palabras y las reglas para juntar varias entregas viven UNA sola vez en ``dcasa_base/entrega_palabras.py`` (antes
había una copia aquí y otra en ``dcasa_choferes``); este archivo conserva los nombres de siempre y decide qué claves
salen hacia el cliente: nunca ``como_salio``, que es para la gente del panel.
"""

from odoo.addons.dcasa_base import entrega_palabras as palabras
from odoo.addons.dcasa_base.entrega_palabras import (  # noqa: F401 (los nombres de siempre de este módulo)
    CLAVES_PARTE,
    DEL_CHOFER,
    EN_CAMINO,
    ENTREGADA,
    ESTADOS_QUE_CUENTAN,
    NO_PUDIMOS,
    PREPARANDO,
    TEXTO_OTRA_VEZ,
    TEXTO_VARIAS,
    TEXTOS,
    TITULOS,
    recortar,
    titulo_de,
)

# Lo único que sale hacia la plantilla (el cliente). Todo lo demás se descarta en ``recortar``.
CLAVES_ENVIO = ('estado', 'titulo', 'texto', 'fecha', 'partes', 'hay_que_escribir')


def del_cliente(estado_del_chofer):
    """Lo que entiende el cliente de un estado de ``dcasa_choferes`` (``None`` si ese estado no cuenta)."""
    return palabras.del_chofer(estado_del_chofer)


def resumir(partes, fecha_fmt=str):
    """El estado de la compra a partir de sus entregas a domicilio, o ``None`` si ninguna cuenta (ver
    ``dcasa_base.entrega_palabras.resumir``). ``fecha_fmt`` pone el día de una fecha en palabras del cliente
    («10 dic 2026»)."""
    return palabras.resumir(partes, fecha_fmt, CLAVES_ENVIO)
