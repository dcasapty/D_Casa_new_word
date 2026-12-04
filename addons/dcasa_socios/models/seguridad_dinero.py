"""Llaves internas del programa de puntos: lo que el servidor se da permiso a sí mismo, y nadie más.

Varias protecciones de dinero tienen una puerta para el propio sistema: poner la línea de un premio en una venta
(``dcasa.canje._aplicar_en_venta``), quitarle el cobro a una factura que se está devolviendo (``_reverse_moves``), o
quitar la línea de un premio sin que eso lo cancele. Esas puertas se abrían con una llave simple del contexto
(``dcasa_aplicando_premio=True``), y el contexto de una llamada RPC es JSON que escribe quien llama: cualquier
vendedora o cajera mandaba esa llave y se saltaba el tope de descuento, cambiaba el importe del premio (en un pedido ya
confirmado la factura salió en -5,243) o dejaba una factura sin pago y con los puntos puestos (revisión adversarial,
2026-12-04).

Ahora la llave lleva un valor que NO existe en JSON: ``PERMISO`` es un objeto. Solo el código del servidor lo pone
(``con_permiso``) y solo ``tiene_permiso`` lo reconoce (``is``): ``True``, ``1``, ``"1"`` o cualquier cosa que llegue
por RPC no abre nada. Es el mismo recurso de ``dcasa_base.models.enlace_factura``.
"""
from odoo.tools import float_compare

# Un objeto, no ``True``: el contexto que llega por RPC es JSON y nunca puede traerlo.
PERMISO = object()

# El servidor está aplicando un premio a una venta (o es un proceso del sistema): puede escribir la línea del premio.
APLICANDO_PREMIO = 'dcasa_aplicando_premio'
# Odoo está devolviendo la factura («revertir y crear otra») y para eso le quita primero el pago: los puntos los
# deshace la nota de crédito al publicarse, no el aviso de «dejó de estar pagada».
DEVOLVIENDO_FACTURA = 'dcasa_puntos_los_deshace_la_nota'
# Quien llama ya se ocupa del canje y de la línea del premio en el carrito: quitar la línea no cancela el canje, y
# cerrar el canje no vuelve a quitar la línea.
PREMIO_A_CARGO_DE_QUIEN_LLAMA = 'dcasa_premio_a_cargo_de_quien_llama'


def con_permiso(registros, clave):
    """Los mismos registros con la llave interna ``clave`` puesta (solo para código del servidor)."""
    return registros.with_context(**{clave: PERMISO})


def tiene_permiso(env, clave):
    """¿La llave ``clave`` la puso el servidor? Un valor que viene de una llamada RPC nunca lo es."""
    return env.context.get(clave) is PERMISO


def valores_que_cambian(registro, vals, campos):
    """¿Estos ``vals`` cambian de verdad alguno de ``campos`` en ``registro`` (un solo registro)? Volver a escribir lo
    mismo (lo hace la pantalla al guardar) no es un cambio."""
    registro.ensure_one()
    for campo in campos.intersection(vals):
        valor, actual, tipo = vals[campo], registro[campo], registro._fields[campo].type
        if tipo in ('float', 'monetary'):
            if float_compare(valor or 0.0, actual or 0.0, precision_digits=6):
                return True
        elif tipo == 'many2one':
            if (valor or False) != (actual.id or False):
                return True
        elif tipo == 'many2many':
            reemplazo = (isinstance(valor, (list, tuple)) and len(valor) == 1 and len(valor[0]) == 3
                         and valor[0][0] == 6)
            if not reemplazo or set(valor[0][2]) != set(actual.ids):
                return True
        elif valor != actual:
            return True
    return False
