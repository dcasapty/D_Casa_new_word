# King 2002 (tono arena y gris): V5 (precio primero, clon de V3) y V6 (ambiente primero, clon de V4).
from layout_lib import L, LP, BG, pila, W, H

musica_v5 = "electrónica navideña animada, sintetizadores brillantes, bajo con groove, campanitas y pulso de 120 BPM, limpia y luminosa"
musica_v6 = "pop electrónico navideño cálido, pads suaves, campanitas y palmas, 110 BPM, acogedor y brillante"

CH = lambda: L("capa_chispas", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")
CHB = lambda: L("capa_chispas_bronce", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")
BOK = lambda: L("capa_bokeh_lejos", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")
GUI = lambda: L("guirnalda", 0.5, 0.09, s=0.0, anim="baja")

# ---------------------------------------------------------------- V5 · precio primero
_c1 = pila([("m5_h_a", None, 0), ("m5_h_b", None, 4), ("m5_h_c", None, 12)], 290)
_c2 = pila([("m5_arena", None, 0)], 285)
_c3 = pila([("m5_canales", None, 0)], 285)
_c4 = pila([("m5_gris", None, 0)], 285)
_c5 = pila([("v1_navidad_c", None, 0), ("v1_cuarto_c", None, 20)], 290)
_c6 = pila([("m5_s6_arena", None, 0), ("v1_o", None, 6), ("m5_s6_gris", None, 6), ("m5_etq", None, 40)], 520)
_c7 = pila([("logo", 600, 0), ("cierre_cta", None, 50), ("cierre_web", None, 50), ("cierre_info", None, 50)], 300)

V5 = dict(
    id="V5", musica=musica_v5,
    titulo="King 2002 · V5 Desde $109.99 (tono arena y gris)",
    escenas=[
        dict(id="s1", tipo="gancho", transicion=dict(tipo="corte", dur=0.3), camara="deriva", pausa=0.5,
             habla="[cálido y claro] ¿Una cama King desde ciento nueve noventa y nueve, más ITBMS?",
             pantalla="",
             capas=[BG("m2002_arena_cont_b", "acercar"),
                    LP(_c1, "m5_h_a", entra=0, anim="desenfoque"), LP(_c1, "m5_h_b", entra=4, anim="golpe"),
                    LP(_c1, "m5_h_c", entra=10, anim="sube")]),
        dict(id="s2", tipo="producto", transicion=dict(tipo="golpe", dur=0.4, color="#FBF6EE"), camara="deriva", pausa=0.2,
             habla="[cálido] Es la King en tono arena, con cabecero de canales.", pantalla="",
             capas=[BG("m2002_arena_cont", "acercar"), LP(_c2, "m5_arena", entra=4, anim="golpe")]),
        dict(id="s3", tipo="beneficio", transicion=dict(tipo="persiana", dur=0.5, dir="abajo", color="#FBF6EE"), camara="deriva", pausa=0.2,
             habla="Un cabecero con canales que le da carácter al cuarto.", pantalla="",
             capas=[BG("m2002_canales", "acercar"), LP(_c3, "m5_canales", entra=3, anim="desenfoque")]),
        dict(id="s4", tipo="producto", transicion=dict(tipo="cortina", dur=0.5, dir="izq", color="#15192B"), camara="deriva", pausa=0.2,
             habla="Y también en gris.", pantalla="",
             capas=[BG("m2002_gris_cont", "acercar"), LP(_c4, "m5_gris", entra=1, anim="golpe")]),
        dict(id="s5", tipo="solucion", transicion=dict(tipo="circulo", dur=0.5, color="#FBF6EE"), camara="deriva", pausa=0.2,
             habla="Para que esta Navidad despiertes en un cuarto nuevo.", pantalla="",
             capas=[BG("m2002_cuarto_ventana", "acercar", 0.30), BOK(),
                    LP(_c5, "v1_navidad_c", entra=2, anim="desenfoque"), LP(_c5, "v1_cuarto_c", entra=6, anim="golpe"), CH()]),
        dict(id="s6", tipo="comparacion", transicion=dict(tipo="empuje", dur=0.5, dir="arriba"), camara="deriva", pausa=0.2,
             habla="Tono arena o gris, a ciento nueve noventa y nueve, más ITBMS.", pantalla="",
             capas=[BG("bg_arena", "alejar"), LP(_c6, "m5_s6_arena", entra=0, anim="golpe"), LP(_c6, "v1_o", entra=2, anim="escala"),
                    L("lin_o", 0.5, _c6["v1_o"][0], entra=2, anim="barrido"),
                    LP(_c6, "m5_s6_gris", entra=3, anim="golpe"), LP(_c6, "m5_etq", entra=5, anim="sube")]),
        dict(id="s7", tipo="cierre", transicion=dict(tipo="zoom", dur=0.5), camara="deriva", pausa=0.9,
             habla="Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web.", pantalla="",
             capas=[BG("bg_crema", "acercar"), GUI(),
                    LP(_c7, "logo", entra=0, anim="escala", bucle="late"), LP(_c7, "cierre_info", entra=3, anim="sube"),
                    LP(_c7, "cierre_cta", entra=7, anim="rebote"), LP(_c7, "cierre_web", entra=11, anim="sube")]),
    ])

# ---------------------------------------------------------------- V6 · ambiente primero
_d1 = pila([("m6_f1", None, 0)], 268)
_d2 = pila([("m6_arena", None, 0)], 285)
_d3 = pila([("m6_canales", None, 0)], 285)
_d4 = pila([("m6_gris", None, 0)], 285)
_d5 = pila([("m6_h_a", None, 0), ("m5_h_b", None, 4), ("m6_h_c", None, 12)], 290)
_d6 = pila([("m6_cuarto", None, 0)], 285)
_d7 = pila([("logo", 600, 0), ("cierre_cta", None, 50), ("cierre_web", None, 50), ("cierre_info", None, 50)], 300)

V6 = dict(
    id="V6", musica=musica_v6,
    titulo="King 2002 · V6 Así luce en tu cuarto (tono arena y gris)",
    escenas=[
        dict(id="f1", tipo="gancho", transicion=dict(tipo="corte", dur=0.3), camara="acercar", pausa=0.5,
             habla="[cálido y claro] Así luce tu nueva cama King, en tono arena y en gris.", pantalla="",
             capas=[BG("m2002_cuarto_plantas", "acercar", 0.45), BOK(),
                    LP(_d1, "m6_f1", entra=0, anim="desenfoque"), CH()]),
        dict(id="f2a", tipo="producto", transicion=dict(tipo="empuje", dur=0.45, dir="izq"), camara="deriva", pausa=0.4,
             habla="Tono arena,", pantalla="",
             capas=[BG("m2002_arena_frente", "acercar"), LP(_d2, "m6_arena", entra=0, anim="golpe")]),
        dict(id="f2b", tipo="beneficio", transicion=dict(tipo="barrido", dur=0.4, dir="der"), camara="deriva", pausa=0.3,
             habla="con cabecero de canales,", pantalla="",
             capas=[BG("m2002_canales", "acercar"), LP(_d3, "m6_canales", entra=0, anim="mascara")]),
        dict(id="f2c", tipo="producto", transicion=dict(tipo="persiana", dur=0.4, dir="izq", color="#FBF6EE"), camara="deriva", pausa=0.3,
             habla="o gris.", pantalla="",
             capas=[BG("m2002_gris_cont", "acercar"), LP(_d4, "m6_gris", entra=1, anim="golpe")]),
        dict(id="f3", tipo="producto", transicion=dict(tipo="glitch", dur=0.35), camara="deriva", pausa=0.3,
             habla="[firme] Desde ciento nueve noventa y nueve, más ITBMS.", pantalla="",
             capas=[BG("m2002_arena_cont_b", "acercar"), LP(_d5, "m6_h_a", entra=0, anim="desenfoque"),
                    LP(_d5, "m5_h_b", entra=1, anim="golpe"), LP(_d5, "m6_h_c", entra=7, anim="sube")]),
        dict(id="f4", tipo="beneficio", transicion=dict(tipo="barrido", dur=0.5, dir="izq"), camara="deriva", pausa=0.3,
             habla="Para tu cuarto esta Navidad.", pantalla="",
             capas=[BG("m2002_cuarto_cuadros", "paneo"), LP(_d6, "m6_cuarto", entra=0, anim="mascara")]),
        dict(id="f5", tipo="cierre", transicion=dict(tipo="fundido", dur=0.5), camara="deriva", pausa=0.9,
             habla="Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web.", pantalla="",
             capas=[BG("bg_foto_cuadros", "acercar"), GUI(), BOK(),
                    LP(_d7, "logo", entra=0, anim="escala", bucle="late"), LP(_d7, "cierre_info", entra=3, anim="sube"),
                    LP(_d7, "cierre_cta", entra=7, anim="rebote"), LP(_d7, "cierre_web", entra=11, anim="sube")]),
    ])
