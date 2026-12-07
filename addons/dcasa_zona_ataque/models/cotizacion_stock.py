"""Las existencias REALES de un producto, como número entero, para la persona de la Zona (y para «quedan 2» de Juan).

La misma cuenta que usa la etiqueta que ve el cliente (``product.template._dcasa_disponibilidad``: lo libre = en
existencia menos lo reservado, nunca negativo), pero aquí se devuelve el número. Es un dato interno: solo se le da a
quien trabaja la Zona; al cliente solo llega lo que diga una herramienta de Juan dentro del modo Zona
(``cierre_juan_stock.py``).
"""


def unidades_libres(plantilla, variante=None):
    """Las unidades que se pueden vender ahora (``int``), o ``None`` si el producto no controla inventario (un servicio,
    un combo): entonces no hay número que decir."""
    plantilla = plantilla.sudo()
    if not plantilla.is_storable:
        return None
    variantes = variante.sudo() if variante else plantilla.product_variant_ids
    return int(sum(max(v.free_qty, 0.0) for v in variantes))
