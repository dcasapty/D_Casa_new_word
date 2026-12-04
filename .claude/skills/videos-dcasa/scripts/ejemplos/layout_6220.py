from layout_lib import L, LP, BG, pila, W, H
musica_v3 = "electrónica navideña animada, sintetizadores brillantes, bajo con groove, campanitas y pulso de 120 BPM, limpia y luminosa"
musica_v4 = "pop electrónico navideño cálido, pads suaves, campanitas y palmas, 110 BPM, acogedor y brillante"

_a1 = pila([("m3_h_a", None, 0), ("m3_h_b", None, 6), ("m3_h_c", None, 14)], 285)
_a2 = pila([("m3_beige", None, 0)], 285)
_a3 = pila([("m3_gris", None, 0)], 285)
_a4 = pila([("m3_base", None, 0)], 285)
_a5 = pila([("v1_navidad_c", None, 0), ("v1_cuarto_c", None, 20)], 290)
_a6 = pila([("v1_beige", None, 0), ("v1_o", None, 6), ("m3_gris_oscuro", None, 6), ("m3_etq", None, 40)], 520)
_a7 = pila([("logo", 600, 0), ("cierre_cta", None, 50), ("cierre_web", None, 50), ("cierre_info", None, 50)], 300)

V3 = dict(
    id="V3", musica=musica_v3,
    titulo="Cama Full 6220 · V3 Desde $79.99 (beige y gris oscuro)",
    escenas=[
        dict(id="s1", tipo="gancho", transicion=dict(tipo="corte", dur=0.3), camara="deriva", pausa=0.5,
             habla="[cálido y claro] ¿Una cama Full tapizada por menos de cien dólares? Setenta y nueve noventa y nueve, más ITBMS.",
             pantalla="DESDE $79.99",
             capas=[BG("m6220_fbe_cont", "acercar"),
                    LP(_a1, "m3_h_a", entra=0, anim="desenfoque"), LP(_a1, "m3_h_b", entra=9, anim="golpe"),
                    LP(_a1, "m3_h_c", entra=16, anim="sube")]),
        dict(id="s2", tipo="producto", transicion=dict(tipo="golpe", dur=0.4, color="#FBF6EE"), camara="deriva", pausa=0.2,
             habla="[cálido] Es la Full en beige, con cabecero capitoné.", pantalla="BEIGE",
             capas=[BG("m6220_fbe_cont", "acercar"), LP(_a2, "m3_beige", entra=2, anim="golpe")]),
        dict(id="s3", tipo="producto", transicion=dict(tipo="cortina", dur=0.5, dir="izq", color="#15192B"), camara="deriva", pausa=0.2,
             habla="Y también en gris oscuro, igual de elegante.", pantalla="GRIS OSCURO",
             capas=[BG("m6220_fdg_cont", "acercar"), LP(_a3, "m3_gris", entra=3, anim="golpe")]),
        dict(id="s4", tipo="beneficio", transicion=dict(tipo="persiana", dur=0.5, dir="abajo", color="#FBF6EE"), camara="deriva", pausa=0.2,
             habla="Con base de listones de madera, de diseño moderno y sencillo.", pantalla="LISTONES",
             capas=[BG("m6220_fbe_zoom", "alejar"), LP(_a4, "m3_base", entra=2, anim="desenfoque")]),
        dict(id="s5", tipo="solucion", transicion=dict(tipo="circulo", dur=0.5, color="#FBF6EE"), camara="deriva", pausa=0.2,
             habla="Para que esta Navidad despiertes en un cuarto nuevo.", pantalla="TU CUARTO NUEVO",
             capas=[BG("m6220_fdg_cover", "acercar", 0.30), L("capa_bokeh_lejos", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota"),
                    LP(_a5, "v1_navidad_c", entra=2, anim="desenfoque"), LP(_a5, "v1_cuarto_c", entra=6, anim="golpe"),
                    L("capa_chispas", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")]),
        dict(id="s6", tipo="comparacion", transicion=dict(tipo="empuje", dur=0.5, dir="arriba"), camara="deriva", pausa=0.2,
             habla="Beige o gris oscuro, desde setenta y nueve noventa y nueve, más ITBMS.", pantalla="BEIGE O GRIS OSCURO",
             capas=[BG("bg_arena", "alejar"), LP(_a6, "v1_beige", entra=0, anim="golpe"), LP(_a6, "v1_o", entra=1, anim="escala"),
                    L("lin_o", 0.5, _a6["v1_o"][0], entra=1, anim="barrido"),
                    LP(_a6, "m3_gris_oscuro", entra=2, anim="golpe"), LP(_a6, "m3_etq", entra=4, anim="sube")]),
        dict(id="s7", tipo="cierre", transicion=dict(tipo="zoom", dur=0.5), camara="deriva", pausa=0.9,
             habla="Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web.", pantalla="WHATSAPP",
             capas=[BG("bg_crema", "acercar"), L("guirnalda", 0.5, 0.09, s=0.0, anim="baja"),
                    LP(_a7, "logo", entra=0, anim="escala", bucle="late"), LP(_a7, "cierre_info", entra=3, anim="sube"),
                    LP(_a7, "cierre_cta", entra=7, anim="rebote"), LP(_a7, "cierre_web", entra=11, anim="sube")]),
    ])

_b1 = pila([("m4_f1", None, 0)], 330)
_b2 = pila([("m4_beige", None, 0)], 285)
_b3 = pila([("m4_gris", None, 0)], 285)
_b4 = pila([("m4_desde", None, 0), ("m4_precio", 860, 20), ("v2_itbms", None, 30)], 600)
_b5 = pila([("m4_base", None, 0)], 285)
_b6 = pila([("logo", 600, 0), ("cierre_cta", None, 50), ("cierre_web", None, 50), ("cierre_info", None, 50)], 300)

V4 = dict(
    id="V4", musica=musica_v4,
    titulo="Cama Full 6220 · V4 Sencilla y bonita (beige y gris oscuro)",
    escenas=[
        dict(id="f1", tipo="gancho", transicion=dict(tipo="corte", dur=0.3), camara="acercar", pausa=0.5,
             habla="[cálido y claro] Sencilla, moderna y con cabecero capitoné. Así es tu nueva cama Full.", pantalla="TU NUEVA CAMA",
             capas=[BG("m6220_fbe_cover", "acercar", 0.45), L("capa_bokeh_lejos", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota"),
                    LP(_b1, "m4_f1", entra=0, anim="desenfoque"), L("capa_chispas", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")]),
        dict(id="f2a", tipo="beneficio", transicion=dict(tipo="empuje", dur=0.45, dir="izq"), camara="deriva", pausa=0.4,
             habla="Tapizada en beige,", pantalla="TAPIZADA",
             capas=[BG("m6220_fbe_zoom", "acercar"), LP(_b2, "m4_beige", entra=0, anim="mascara")]),
        dict(id="f2b", tipo="beneficio", transicion=dict(tipo="barrido", dur=0.4, dir="der"), camara="deriva", pausa=0.3,
             habla="o en gris oscuro.", pantalla="GRIS OSCURO",
             capas=[BG("m6220_fdg_zoom", "acercar"), LP(_b3, "m4_gris", entra=0, anim="mascara")]),
        dict(id="f3", tipo="producto", transicion=dict(tipo="glitch", dur=0.35), camara="deriva", pausa=0.3,
             habla="[firme] Desde setenta y nueve noventa y nueve, más ITBMS.", pantalla="DESDE $79.99",
             capas=[BG("bg_foto_oscuro", "acercar"), LP(_b4, "m4_desde", entra=0, anim="desenfoque"),
                    LP(_b4, "m4_precio", entra=1, anim="golpe"), LP(_b4, "v2_itbms", entra=7, anim="fundido"),
                    L("capa_chispas", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota")]),
        dict(id="f4", tipo="beneficio", transicion=dict(tipo="barrido", dur=0.5, dir="izq"), camara="deriva", pausa=0.3,
             habla="Con base de listones de madera, lista para tu cuarto.", pantalla="BASE DE LISTONES",
             capas=[BG("m6220_fbe_cont", "paneo"), LP(_b5, "m4_base", entra=2, anim="mascara")]),
        dict(id="f5", tipo="cierre", transicion=dict(tipo="fundido", dur=0.5), camara="deriva", pausa=0.9,
             habla="Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web.", pantalla="WHATSAPP",
             capas=[BG("bg_foto_cuadros", "acercar"), L("guirnalda", 0.5, 0.09, s=0.0, anim="baja"),
                    L("capa_bokeh_lejos", 0.5, 0.5, s=0.0, anim="fundido", bucle="flota"),
                    LP(_b6, "logo", entra=0, anim="escala", bucle="late"), LP(_b6, "cierre_info", entra=3, anim="sube"),
                    LP(_b6, "cierre_cta", entra=7, anim="rebote"), LP(_b6, "cierre_web", entra=11, anim="sube")]),
    ])
