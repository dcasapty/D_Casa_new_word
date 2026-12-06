import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit2 import *

# EJEMPLO: cómo se armó el reel modelo (Cama 805 Full Beige). Las fotos salen de la tienda web:
#   https://dcasapty.com/web/image/product.product/<id>/image_1920/  (guárdalas en ./fotos/)
U = "fotos/"
O = "salida/"
os.makedirs(O, exist_ok=True)
F1, F2, F3, F4 = U + "805FBE__0.jpg", U + "805FBE__1.jpg", U + "805FBE__2.jpg", U + "805FBE__3.jpg"
BP, AP = "blanco_p", "amarillo_p"

# fondos nuevos (los demás se reutilizan de r1v8): foto de la galería, desenfocada, con destellos
NUEVOS_BG = {
    "g":   dict(src=F3, fx=0.30, fy=0.5, zoom=1.15, blur=18, oscuro=0.62, seed=31),
    "e3":  dict(src=F4, fx=0.60, fy=0.5, zoom=1.05, blur=16, oscuro=0.64, seed=33),
    "e4":  dict(src=F2, fx=0.50, fy=0.5, zoom=1.00, blur=18, oscuro=0.62, seed=34),
    "e8b": dict(src=F1, fx=0.50, fy=0.4, zoom=1.35, blur=20, oscuro=0.60, seed=38),
    "e2":  dict(src=F1, fx=0.50, fy=0.5, zoom=1.00, blur=18, oscuro=0.62, seed=12),
    "e7":  dict(src=F4, fx=0.20, fy=0.5, zoom=1.20, blur=16, oscuro=0.62, seed=18),
}


def L(*items):
    return [([(t, c)], f) for t, c, f in items]


# letreros: la cabecera ocupa hasta ~.22 de alto, así que cada titular arranca en `top` (>= .24)
LETREROS = {
    "g":   dict(l=[([("LA QUE ", BP), ("MÁS", AP)], 1.0), ([("SE LLEVÓ", BP)], .66)], w=700, top=0.24),
    "e2":  dict(l=[([("LÍNEA ", BP), ("805", AP)], 1.0)], w=640, pie=("FULL · BEIGE", None), top=0.24),
    "e3":  dict(l=L(("CABECERO", BP, 1.0), ("SUAVE", AP, .78)), w=640, top=0.24),
    "e4":  dict(l=L(("TONOS", BP, .80), ("CLAROS", AP, 1.0)), w=620, top=0.24),
    "e5a": dict(l=L(("HOY", BP, .64), ("MISMO", AP, 1.0)), w=600, top=0.24),
    "e5b": dict(l=L(("EN CAJA", AP, .78), ("CABE EN TU CARRO", BP, 1.0)), w=700, cy=0.655),
    "e6":  dict(l=L(("FULL", BP, 1.0)), w=380, top=0.24),
    "e7":  dict(l=L(("A CUOTAS", BP, 1.0), ("CON TAFI", AP, .84)), w=620, pie=("APROBACIÓN FÁCIL", "placa"), top=0.24),
    "e8a": dict(l=L(("NAVIDAD", AP, 1.0)), w=700, top=0.235),
    "e8b": dict(l=L(("CON EL CUARTO", BP, 1.0), ("LISTO", AP, .62)), w=640, top=0.24),
}

# ventanas con la cama al frente, siempre debajo del titular: (forma, foto, w, h, fx, fy, zoom, cx, cy)
VENTANAS = {
    "g":   [("arco", F1, 580, 640, .5, .5, 1.0, .50, .61)],
    "e3":  [("arco", F1, 440, 520, .5, .5, 1.0, .34, .645), ("circulo", F4, 320, 320, .55, .5, 1.0, .72, .535)],
    "e4":  [("diagonal", F2, 680, 480, .5, .5, 1.0, .52, .625), ("circulo", F1, 290, 290, .5, .55, 1.1, .24, .745)],
    "e5a": [("circulo", F3, 520, 520, .35, .5, 1.0, .50, .645)],
    "e7":  [("circulo", F1, 520, 520, .5, .5, 1.1, .50, .63)],
    "e8b": [("redondo", F1, 800, 600, .5, .5, 1.15, .50, .60)],
}

META = {}

if __name__ == "__main__":
    for k, p in NUEVOS_BG.items():
        escena(p["src"], O + f"bg_{k}.jpg", p["fx"], p["fy"], p["zoom"], p["blur"], p["oscuro"], 1, p["seed"], "", [], header=False)
    for k, p in LETREROS.items():
        t = titulo2(p["l"], ancho_px=p["w"])
        pie = p.get("pie")
        if pie:
            if pie[1] == "placa":
                pz = placa_osw(pie[0], fondo=AZUL, color=(255, 255, 255))
            else:
                pz = pie_osw(pie[0], size=36, track=10, wght=600)
            t = apilar([t, pz], gap=26)
        t.save(O + f"h_{k}.png")
        cy = p["cy"] if "cy" in p else p["top"] + t.height / 2 / H
        META[f"h_{k}"] = dict(cx=0.5, cy=round(cy, 4), tam=round(t.width / W, 3), w=t.width, h=t.height,
                              top=round(cy - t.height / 2 / H, 3), bottom=round(cy + t.height / 2 / H, 3))
    for k, items in VENTANAS.items():
        vs = [(ventana(src, forma, w, h, fx, fy, z), cx, cy) for (forma, src, w, h, fx, fy, z, cx, cy) in items]
        rec, cx, cy, tam = componer(vs)
        rec.save(O + f"v_{k}.png")
        META[f"v_{k}"] = dict(cx=round(cx, 4), cy=round(cy, 4), tam=round(tam, 3), w=rec.width, h=rec.height,
                              top=round(cy - rec.height / 2 / H, 3), bottom=round(cy + rec.height / 2 / H, 3))
    # cierre: azul de la casa, con los textos chicos en Oswald (como la página web)
    import numpy as _np
    yy, xx = _np.mgrid[0:H, 0:W]
    d = _np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.40) / (H * 0.62)) ** 2)
    t = _np.clip(d, 0, 1)[..., None]
    arr = (_np.array([30, 86, 214], dtype=_np.float32) * (1 - t) + _np.array([9, 36, 118], dtype=_np.float32) * t)
    base = Image.fromarray(arr.astype(_np.uint8), "RGB")
    foto = cover(Image.open(F3).convert("RGB"), 0.5, 0.5, 1.0).filter(ImageFilter.GaussianBlur(22))
    base = Image.blend(base, foto, 0.10).convert("RGBA")
    base = Image.alpha_composite(base, bokeh(1, 16, alfa=0.55))
    base = Image.alpha_composite(base, chispas(16, 22))
    base.alpha_composite(guirnalda(16), (0, 0))
    pegar_centro(base, pie_osw("LA CHORRERA · FRENTE AL PARQUE LIBERTADORES", size=28, track=3, color=(190, 210, 255), wght=500), W / 2, 0.672 * H)
    pegar_centro(base, pie_osw("DCASAPTY.COM", size=38, track=10, color=AMAR, wght=600), W / 2, 0.710 * H)
    pegar_centro(base, pie_osw("Precios + ITBMS · Sujeto a disponibilidad", size=25, track=1, color=(205, 218, 245), wght=400), W / 2, 0.745 * H)
    base.convert("RGB").save(O + "bg_cierre.jpg", quality=92)
    hd, cx, cy, tam = cabecera2("LA MÁS LLEVADA")
    hd.save(O + "hd.png")
    META["hd"] = dict(cx=round(cx, 4), cy=round(cy, 4), tam=round(tam, 3), w=hd.width, h=hd.height)
    json.dump(META, open(O + "meta.json", "w"), indent=1, ensure_ascii=False)
    for k, v in META.items():
        print(k, v)
