# Línea 1002 — «costaba / te queda» (V7). Estructura C + D de la skill videos-dcasa.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # scripts/
from layout_lib import L, LP, BG, pila, W, H

CH = lambda: L("capa_chispas", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")
GUI = lambda: L("guirnalda", 0.5, 0.09, s=0.0, anim="baja")

_s1 = pila([("m7_s1_etq", None, 0), ("m7_s1_costaba", None, 20), ("m7_s1_viejo", None, 6)], 285)
_s2 = pila([("m7_s2_tq", None, 0), ("m7_s2_nvo", None, 8), ("m7_s2_itb", None, 10), ("m7_s2_menos", None, 10)], 290)


def _p(pref):
    return pila([(f"{pref}_tit", None, 0), (f"{pref}_ant", None, 18), (f"{pref}_tq", None, 10), (f"{pref}_nvo", None, 2), (f"{pref}_itb", None, 8)], 285)


_s3, _s4 = _p("m7_s3"), _p("m7_s4")
_s5 = pila([("m7_s5_pre", None, 0), ("m7_s5_col", None, 8), ("m7_s5_neg", None, 10)], 300)
_s7 = pila([("m7_s7_col", None, 0), ("m7_s7_etq", None, 18)], 330)
_s8 = pila([("logo", 600, 0), ("cierre_info", None, 50), ("cierre_cta", None, 50), ("cierre_web", None, 50)], 300)

V7 = dict(
    id="V7", musica="pop electrónico navideño cálido, pads suaves, campanitas y palmas, 100 BPM, acogedor y brillante",
    titulo="Línea 1002 · V7 Costaba / te queda (Queen, Full y King)",
    escenas=[
        dict(id="s1", tipo="gancho", transicion=dict(tipo="corte", dur=0.3), camara="deriva", pausa=0,
             habla="[cálido y claro] Esta cama Queen costaba ciento veintinueve noventa y nueve.", pantalla="",
             capas=[BG("m7_qbe_cont", "acercar"), LP(_s1, "m7_s1_etq", entra=1, anim="sube"),
                    LP(_s1, "m7_s1_costaba", entra=3, anim="desenfoque"), LP(_s1, "m7_s1_viejo", entra=4, anim="golpe"),
                    L("m7_s1_tachon", 0.5, _s1["m7_s1_viejo"][0], entra=8, anim="barrido", ancho=_s1["m7_s1_viejo"][1]), CH()]),
        dict(id="s2", tipo="comparacion", transicion=dict(tipo="golpe", dur=0.4, color="#FBF6EE"), camara="deriva", pausa=0,
             habla="[firme, subiendo] Hoy te queda en ciento nueve noventa y nueve, más ITBMS. Veinte dólares menos.", pantalla="",
             capas=[BG("m7_qbe_flip", "alejar"), LP(_s2, "m7_s2_tq", entra=1, anim="desenfoque"), LP(_s2, "m7_s2_nvo", entra=4, anim="golpe"),
                    LP(_s2, "m7_s2_itb", entra=9, anim="fundido"), LP(_s2, "m7_s2_menos", entra=11, anim="rebote"), CH()]),
        dict(id="s3", tipo="comparacion", transicion=dict(tipo="cortina", dur=0.5, dir="izq", color="#15192B"), camara="deriva", pausa=0,
             habla="La Full rosada, de ciento diecinueve noventa y nueve a noventa y nueve noventa y nueve.", pantalla="",
             capas=[BG("m7_fpk_cont", "acercar"), LP(_s3, "m7_s3_tit", entra=1, anim="golpe"), LP(_s3, "m7_s3_ant", entra=4, anim="desenfoque"),
                    LP(_s3, "m7_s3_tq", entra=9, anim="desenfoque"), LP(_s3, "m7_s3_nvo", entra=10, anim="golpe"), LP(_s3, "m7_s3_itb", entra=15, anim="fundido")]),
        dict(id="s4", tipo="comparacion", transicion=dict(tipo="persiana", dur=0.5, dir="abajo", color="#FBF6EE"), camara="deriva", pausa=0,
             habla="Y la King negra, de ciento treinta y nueve noventa y nueve a ciento veintinueve noventa y nueve.", pantalla="",
             capas=[BG("m7_kbk_cont", "acercar"), LP(_s4, "m7_s4_tit", entra=2, anim="golpe"), LP(_s4, "m7_s4_ant", entra=5, anim="desenfoque"),
                    LP(_s4, "m7_s4_tq", entra=12, anim="desenfoque"), LP(_s4, "m7_s4_nvo", entra=13, anim="golpe"), LP(_s4, "m7_s4_itb", entra=17, anim="fundido")]),
        dict(id="s5", tipo="producto", transicion=dict(tipo="empuje", dur=0.45, dir="izq"), camara="deriva", pausa=0,
             habla="La Queen también en blanco, negro", pantalla="",
             capas=[BG("m7_qwh_cont", "acercar"), LP(_s5, "m7_s5_pre", entra=0, anim="desenfoque"), LP(_s5, "m7_s5_col", entra=4, anim="golpe"), LP(_s5, "m7_s5_neg", entra=5, anim="golpe")]),
        dict(id="s7", tipo="producto", transicion=dict(tipo="persiana", dur=0.4, dir="izq", color="#FBF6EE"), camara="deriva", pausa=0,
             habla="y rosado, al mismo precio.", pantalla="",
             capas=[BG("m7_qpk_cont", "acercar"), LP(_s7, "m7_s7_col", entra=1, anim="golpe"), LP(_s7, "m7_s7_etq", entra=3, anim="sube"), CH()]),
        dict(id="s8", tipo="cierre", transicion=dict(tipo="zoom", dur=0.5), camara="deriva", pausa=0.9,
             habla="Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web.", pantalla="",
             capas=[BG("bg_crema", "acercar"), GUI(), LP(_s8, "logo", entra=0, anim="escala", bucle="late"),
                    LP(_s8, "cierre_info", entra=3, anim="sube"), LP(_s8, "cierre_cta", entra=7, anim="rebote"), LP(_s8, "cierre_web", entra=11, anim="sube")]),
    ])
