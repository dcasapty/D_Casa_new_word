# Línea 1002: «costaba / te queda» (Excel de los jefes → precio de hoy del sistema). Usa la skill videos-dcasa.
import sys, os
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # scripts/
sys.path.insert(0, SK)
from build_assets import *       # texto, lineas, etiqueta, guardar, colores, fuentes
from PIL import ImageFilter, ImageEnhance, ImageOps, ImageDraw
import numpy as np

GRIS_OSC = (74, 66, 58)          # precio viejo sobre claro
GRIS_CLARO = (206, 196, 180)     # precio viejo sobre oscuro
NOGAL_OSC = (104, 66, 32)        # el nogal, más oscuro, para letra a mano sobre fondos de color


def bg_contenida(nombre, src, blur=36, aclarar=1.0, feather=140, y_ctr=0.5, flip=False):
    im = Image.open(SRC + src).convert("RGB")
    if flip:
        im = ImageOps.mirror(im)
    base = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))
    base = ImageEnhance.Brightness(base).enhance(aclarar)
    fg = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
    y0 = int(H * y_ctr - fg.height / 2)
    ramp = np.clip(np.arange(fg.height) / feather, 0, 1) * np.clip((fg.height - 1 - np.arange(fg.height)) / feather, 0, 1)
    arr = (np.full((fg.height, fg.width), 255, np.float32) * ramp[:, None])
    out = base.copy()
    out.paste(fg, (0, y0), Image.fromarray(arr.astype(np.uint8), "L"))
    out.save(f"{OUT}/{nombre}.jpg", quality=92)


def bg_recorte(nombre, src, cx=0.5, cy=0.5, alto=1.0):
    im = Image.open(SRC + src).convert("RGB")
    h = im.height * alto
    w = h * 9 / 16
    x0 = min(max(cx * im.width - w / 2, 0), im.width - w)
    y0 = min(max(cy * im.height - h / 2, 0), im.height - h)
    im.crop((int(x0), int(y0), int(x0 + w), int(y0 + h))).resize((W, H), Image.LANCZOS).save(f"{OUT}/{nombre}.jpg", quality=92)


def tachon_img(w, h, color, grosor=0.05):
    """Línea de tachado inclinada (sube hacia la derecha) del tamaño de la pieza del precio."""
    ss = 4
    lay = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.line((0.0 * w * ss, 0.72 * h * ss, 1.0 * w * ss, 0.34 * h * ss), fill=color + (255,), width=int(h * grosor * ss))
    return lay.resize((w, h), Image.LANCZOS)


def con_tachon(precio, color_linea):
    t = tachon_img(precio.width, precio.height, color_linea)
    out = precio.copy()
    out.alpha_composite(t)
    return out


def fila(items, gap=22):
    h = max(i.height for i in items)
    w = sum(i.width for i in items) + gap * (len(items) - 1)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = 0
    for i in items:
        out.alpha_composite(i, (x, (h - i.height) // 2))
        x += i.width + gap
    return out


def subrayado(ancho, color, grosor=7):
    ss = 4
    h = 36
    lay = Image.new("RGBA", (ancho * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    pts = [(i / 40 * ancho * ss, (h * 0.5 + 6 * np.sin(i / 40 * 3.1416)) * ss) for i in range(41)]
    d.line(pts, fill=color + (255,), width=grosor * ss, joint="curve")
    return lay.resize((ancho, h), Image.LANCZOS)


def fondos():
    # fotos cuadradas de estudio-cuarto (1600×1600) → la cama grande, con pared limpia arriba para el texto
    for n, f, ac, y in (("qbe", "qbe.jpg", 1.0, 0.62), ("qwh", "qwh.jpg", 1.0, 0.62), ("qbk", "qbk.jpg", 0.95, 0.62),
                        ("qpk", "qpk.jpg", 1.0, 0.62), ("fpk", "fpk.jpg", 1.0, 0.67), ("kbk", "kbk.jpg", 0.95, 0.67)):
        bg_contenida(f"m7_{n}_cont", f, aclarar=ac, y_ctr=y)
    bg_contenida("m7_qbe_flip", "qbe.jpg", y_ctr=0.62, flip=True)      # la misma cama, espejada: otro cuadro sin cambiar de cama


def bloque(pref, titulo, viejo, nuevo, oscuro):
    tinta = BLANCO_C if oscuro else TINTA
    acento = ORO if oscuro else NOGAL_OSC
    gviejo = GRIS_CLARO if oscuro else GRIS_OSC
    guardar(texto(titulo, ANTON, 520, tinta), f"{pref}_tit")
    ant = fila([texto("costaba", DANCE, 220, acento), con_tachon(texto(viejo, ANTON, 340, gviejo), tinta)], gap=18)
    guardar(ant, f"{pref}_ant")
    guardar(texto("te queda en", DANCE, 300, acento), f"{pref}_tq")
    guardar(texto(nuevo, ANTON, 680, tinta), f"{pref}_nvo")
    guardar(etiqueta("+ ITBMS", 300, color=tinta, track=9), f"{pref}_itb")


def piezas():
    # s1 · Queen, el precio viejo GRANDE y tachado con línea animada
    guardar(etiqueta("CAMA QUEEN · LÍNEA 1002 · BEIGE", 640, color=TINTA, track=9), "m7_s1_etq")
    guardar(texto("costaba", DANCE, 330, TINTA), "m7_s1_costaba")
    v = texto("$129.99", ANTON, 820, GRIS_OSC)
    guardar(v, "m7_s1_viejo")
    guardar(tachon_img(v.width, v.height, TINTA), "m7_s1_tachon")
    # s2 · te queda en $109.99 (+ ITBMS) · ¡$20 menos!
    guardar(texto("te queda en", DANCE, 360, NOGAL_OSC), "m7_s2_tq")
    guardar(texto("$109.99", ANTON, 740, TINTA), "m7_s2_nvo")
    guardar(etiqueta("+ ITBMS", 320, color=TINTA, track=9), "m7_s2_itb")
    mn = texto("¡$20 menos!", DANCE, 430, NOGAL_OSC)
    guardar(mn, "m7_s2_menos")
    # s3 · Full rosada · s4 · King negra
    bloque("m7_s3", "FULL ROSADA", "$119.99", "$99.99", oscuro=False)
    bloque("m7_s4", "KING NEGRA", "$139.99", "$129.99", oscuro=True)
    # s5-s7 · los colores de la Queen al mismo precio
    guardar(texto("la Queen también en", DANCE, 500, TINTA), "m7_s5_pre")
    guardar(texto("BLANCO", ANTON, 600, TINTA), "m7_s5_col")
    guardar(texto("NEGRO", ANTON, 480, TINTA), "m7_s5_neg")
    guardar(texto("ROSADO", ANTON, 700, TINTA), "m7_s7_col")
    guardar(etiqueta("MISMO PRECIO · $109.99 + ITBMS", 700, color=TINTA, track=8), "m7_s7_etq")
    print("1002 piezas ok")


if __name__ == "__main__":
    fondos()
    piezas()
