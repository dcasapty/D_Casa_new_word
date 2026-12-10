"""Los montos que un mensaje de la Zona de Ataque dice CON su ITBMS (piezas puras, sin base de datos).

La guardia de salida de Juan (``/odoo/revisar``) solo deja pasar un monto si Odoo lo declara en ``precios_ok``. Hasta
ahora Odoo declaraba solo los de la cotización o el apartado del caso, y un precio real del catálogo escrito a mano
(«El combo de Reyes te queda en $171.19 con ITBMS») se borraba como si fuera inventado.

Aquí se leen los montos de un texto y cómo dicen su impuesto, con las mismas formas que lee la guardia
(``juan/src/dcasa/salvaguardas.ts``: ``MONTO``, ``CON_ITBMS_DESPUES``, ``ITBMS_DESPUES``):

* ``con``: «$171.19 con ITBMS», «$171.19 (ITBMS incluido)»: el precio con el impuesto ya puesto.
* ``mas``: «$159.99 + ITBMS», «$159.99 más ITBMS»: el precio sin impuesto, con el impuesto aparte.
* ``mas`` también: el precio normal que el catálogo escribe junto al de una campaña, «… $99.99 + ITBMS (precio de
  Oferta de Reyes; el normal es $159.99)» (``herramientas_juan._j_ficha_corta``): sin esa frase, el pie de la foto de
  un producto en campaña perdía toda la línea del precio.
* un monto que no nombra el ITBMS (o dice «sin ITBMS») no es de ninguna de las dos: sigue sin respaldo.

Quién decide si el monto EXISTE en el catálogo es ``caso_precios.py``; este archivo solo lee el texto.
"""
import re

# $499 · $ 1,299.00 · US$ 20 · B/. 15 (lo mismo que ``MONTO`` de la guardia; las formas «20 dólares» no se respaldan:
# lo que no se entiende no sale).
_MONTO = re.compile(r'(?:US\$|U\$S|B/\.?|\$)\s?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:[.,]\d{1,2})?)', re.IGNORECASE)
_CON_ITBMS = re.compile(
    r'^\s*[,:]?\s*(?:\(\s*)?(?:ya\s+)?(?:con|incluye|incluido|incluyendo)\s+(?:el\s+)?ITBMS'
    r'|^\s*(?:\(\s*)?ITBMS\s+incluido', re.IGNORECASE)
_MAS_ITBMS = re.compile(r'^\s*(?:\(\s*)?(?:\+|más|mas)\s*(?:el\s+)?ITBMS', re.IGNORECASE)
# La frase con la que el catálogo pone el precio de lista junto al de la campaña: «el normal es $159.99».
_EL_NORMAL_ES = re.compile(r'\bel\s+normal\s+es\s*$', re.IGNORECASE)
_ANTES = 20
# Cuánto texto después del monto se mira para ver si dice su ITBMS (la guardia mira 24 y 28 letras).
_VENTANA = 28
CON = 'con'
MAS = 'mas'


def parsear_monto(texto):
    """El número de un monto como lo lee la guardia (``parseMonto``): «1,299.00» → 1299.0; «171,19» → 171.19."""
    t = texto.strip()
    if re.fullmatch(r'\d{1,3}(,\d{3})+(\.\d+)?', t):
        t = t.replace(',', '')
    elif re.fullmatch(r'\d{1,3}\.\d{3}', t):
        t = t.replace('.', '')
    else:
        t = t.replace(',', '.')
    return float(t)


def montos_con_su_itbms(texto):
    """``{CON: {montos}, MAS: {montos}}`` de lo que el texto dice con su ITBMS.

    Un monto solo cuenta si TODAS las veces que se dice lleva la misma forma de ITBMS: si el mismo número sale una vez
    «con ITBMS» y otra suelto («… $171.19 con ITBMS … y $171.19 hoy»), la segunda no tiene respaldo y la guardia
    dejaría pasar las dos; por eso ese monto no se declara."""
    formas = {}
    for m in _MONTO.finditer(texto or ''):
        try:
            valor = round(parsear_monto(m.group(1)), 2)
        except ValueError:
            continue
        despues = texto[m.end():m.end() + _VENTANA]
        antes = texto[max(0, m.start() - _ANTES):m.start()]
        forma = CON if _CON_ITBMS.search(despues) else \
            MAS if _MAS_ITBMS.search(despues) or _EL_NORMAL_ES.search(antes) else None
        formas.setdefault(valor, set()).add(forma)
    salida = {CON: set(), MAS: set()}
    for valor, vistas in formas.items():
        if len(vistas) == 1 and (forma := next(iter(vistas))) is not None:
            salida[forma].add(valor)
    return salida
