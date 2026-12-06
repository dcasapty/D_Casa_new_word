# Kit v2 D'CASA: fuentes de la página web (Anton + Oswald + Inter), colores planos de la casa,
# ventanas con formas para tener la cama siempre al frente, y todo recortado a su caja visible.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit
from kit import *
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
FW = AQUI + "/fuentes/"
ANTON_W = FW + "anton-latin.ttf"
OSWALD_W = FW + "oswald-latin-var.ttf"
INTER_W = FW + "inter-latin-var.ttf"
LOGO_T = AQUI + "/logo_transparente.png"
CREMA = (244, 241, 234)
NAVY = (11, 31, 102)

# colores planos de la casa para el cuerpo del video; el dorado (degradado) queda solo para el cierre
kit.PALETA["blanco_p"] = [(0, (255, 255, 255)), (1, (255, 255, 255))]
kit.PALETA["amarillo_p"] = [(0, AMAR), (1, AMAR)]
kit.PALETA["azul_p"] = [(0, AZUL), (1, AZUL)]
kit.PALETA["dorado"] = [(0, (255, 236, 120)), (0.45, (254, 208, 15)), (1, (238, 156, 0))]


def oswald(size, wght=500):
    f = ImageFont.truetype(OSWALD_W, int(size))
    try:
        f.set_variation_by_axes([wght])
    except Exception:
        pass
    return f


def recortar(img, umbral=8):
    a = img.split()[3].point(lambda v: 255 if v > umbral else 0)
    bb = a.getbbox()
    return img.crop(bb) if bb else img


def sombra_suave(alfa_L, blur=12, alpha=0.48, dy=8):
    s = alfa_L.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * alpha))
    out = Image.new("RGBA", alfa_L.size, (0, 0, 0, 0))
    out.putalpha(s)
    sh = Image.new("RGBA", alfa_L.size, (0, 0, 0, 0))
    sh.paste(out, (0, dy), out)
    return sh


def titulo2(lineas, ancho_px=700, gap=0.10, pad=50):
    """Anton plano. lineas: [(segmentos[(txt,color)], factor_ancho)]; colores: blanco_p, amarillo_p, azul_p, dorado."""
    rend = [kit.linea(seg, ancho_px * fac, font=ANTON_W) for seg, fac in lineas]
    hs = [r[0].height for r in rend]
    g = int(max(hs) * gap)
    Wc = max(r[0].width for r in rend) + 2 * pad
    Hc = sum(hs) + g * (len(rend) - 1) + 2 * pad
    canvas = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    union = Image.new("L", (Wc, Hc), 0)
    y = pad
    for (col, cap), h in zip(rend, hs):
        x = (Wc - col.width) // 2
        canvas.alpha_composite(col, (x, y))
        union.paste(cap, (x, y), cap)
        y += h + g
    out = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    out.alpha_composite(sombra_suave(union, 12, 0.46, 8))
    out.alpha_composite(sombra_suave(union, 3, 0.30, 3))
    out.alpha_composite(canvas)
    return recortar(out)


def pie_osw(txt, size=34, track=9, color=(255, 255, 255), wght=500):
    f = oswald(size, wght)
    m = tracked_mask(txt, f, track, pad=24)
    img = Image.new("RGBA", m.size, color + (0,))
    img.putalpha(m)
    out = Image.new("RGBA", m.size, (0, 0, 0, 0))
    out.alpha_composite(sombra_suave(m, 6, 0.6, 3))
    out.alpha_composite(img)
    return recortar(out)


def placa_osw(txt, fondo=AMAR, color=AZUL, size=40, track=6, wght=600, padx=44, pady=22):
    f = oswald(size, wght)
    m = tinta(tracked_mask(txt, f, track, pad=10))
    w, h = m.width + 2 * padx, m.height + 2 * pady
    pad = 30
    img = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + w, pad + h), radius=h // 2, fill=255)
    img.alpha_composite(sombra_suave(sh, 10, 0.42, 6))
    ImageDraw.Draw(img).rounded_rectangle((pad, pad, pad + w, pad + h), radius=h // 2, fill=fondo + (255,))
    t = Image.new("RGBA", m.size, color + (0,))
    t.putalpha(m)
    img.alpha_composite(t, (pad + padx, pad + pady))
    return recortar(img)


def apilar(piezas, gap=22, pad=20):
    ws = max(p.width for p in piezas)
    hs = sum(p.height for p in piezas) + gap * (len(piezas) - 1)
    out = Image.new("RGBA", (ws + 2 * pad, hs + 2 * pad), (0, 0, 0, 0))
    y = pad
    for p in piezas:
        out.alpha_composite(p, ((out.width - p.width) // 2, y))
        y += p.height + gap
    return recortar(out)


# ---------- ventanas con formas (la cama siempre al frente) ----------
def _forma(forma, w, h, S=3):
    m = Image.new("L", (w * S, h * S), 0)
    d = ImageDraw.Draw(m)
    W2, H2 = w * S, h * S
    if forma == "circulo":
        d.ellipse((0, 0, W2 - 1, H2 - 1), fill=255)
    elif forma == "arco":
        d.pieslice((0, 0, W2 - 1, W2 - 1), 180, 360, fill=255)
        d.rounded_rectangle((0, W2 // 2, W2 - 1, H2 - 1), radius=40 * S, fill=255)
        d.rectangle((0, W2 // 2, W2 - 1, H2 // 2 + W2 // 4), fill=255)
    elif forma == "redondo":
        d.rounded_rectangle((0, 0, W2 - 1, H2 - 1), radius=56 * S, fill=255)
    elif forma == "diagonal":
        k = int(w * 0.12) * S
        d.polygon([(k, 0), (W2 - 1, 0), (W2 - 1 - k, H2 - 1), (0, H2 - 1)], fill=255)
        m = m.filter(ImageFilter.GaussianBlur(10 * S / 3)).point(lambda v: 255 if v > 128 else 0)
    elif forma == "hexagono":
        import math
        cx, cy, r = W2 / 2, H2 / 2, min(W2, H2) / 2
        d.polygon([(cx + r * math.cos(math.radians(60 * i + 30)), cy + r * math.sin(math.radians(60 * i + 30))) for i in range(6)], fill=255)
    return m.resize((w, h), Image.LANCZOS)


def ventana(src, forma, w, h, fx=0.5, fy=0.5, zoom=1.0, borde=12):
    im = Image.open(src).convert("RGB")
    s = max(w / im.width, h / im.height) * zoom
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = int((im.width - w) * fx)
    y = int((im.height - h) * fy)
    im = im.crop((x, y, x + w, y + h))
    inner = _forma(forma, w, h)
    ow, oh = w + 2 * borde, h + 2 * borde
    outer = _forma(forma, ow, oh)
    pad = 36
    out = Image.new("RGBA", (ow + 2 * pad, oh + 2 * pad), (0, 0, 0, 0))
    outer_big = Image.new("L", out.size, 0)
    outer_big.paste(outer, (pad, pad))
    out.alpha_composite(sombra_suave(outer_big, 16, 0.50, 12))
    cr = Image.new("RGBA", (ow, oh), CREMA + (255,))
    cr.putalpha(outer)
    out.alpha_composite(cr, (pad, pad))
    ph = im.convert("RGBA")
    ph.putalpha(inner)
    out.alpha_composite(ph, (pad + borde, pad + borde))
    return out


def componer(ventanas):
    """ventanas: [(img_RGBA, cx_frac, cy_frac)]; devuelve (PNG recortado, cx_frac, cy_frac, tam)."""
    lienzo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for img, cx, cy in ventanas:
        pegar_centro(lienzo, img, cx * W, cy * H)
    a = lienzo.split()[3].point(lambda v: 255 if v > 8 else 0)
    bb = a.getbbox()
    rec = lienzo.crop(bb)
    cxf = (bb[0] + bb[2]) / 2 / W
    cyf = (bb[1] + bb[3]) / 2 / H
    return rec, cxf, cyf, rec.width / W


# ---------- marca y cabecera ----------
def logo_t(alto):
    lg = Image.open(LOGO_T).convert("RGBA")
    return lg.resize((int(lg.width * alto / lg.height), alto), Image.LANCZOS)


def pildora_marca2(tag, alto_logo=62):
    lg = logo_t(alto_logo)
    f = oswald(26, 500)
    tm = tinta(tracked_mask(tag, f, 6, pad=10))
    pw = 24 + lg.width + 24 + tm.width + 32
    ph = 92
    pad = 24
    img = Image.new("RGBA", (pw + 2 * pad, ph + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=ph // 2, fill=(8, 12, 36, 150), outline=(255, 255, 255, 70), width=2)
    img.alpha_composite(lg, (pad + 24, pad + (ph - alto_logo) // 2))
    t = Image.new("RGBA", tm.size, (255, 255, 255, 0))
    t.putalpha(tm)
    img.alpha_composite(t, (pad + 24 + lg.width + 24, pad + (ph - tm.height) // 2))
    return img


def cabecera2(tag, seed=5, cx=0.37):
    lienzo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lienzo.alpha_composite(kit.guirnalda(seed), (0, 0))
    pegar_centro(lienzo, pildora_marca2(tag), cx * W, 0.168 * H)
    a = lienzo.split()[3].point(lambda v: 255 if v > 8 else 0)
    bb = a.getbbox()
    rec = lienzo.crop(bb)
    return rec, (bb[0] + bb[2]) / 2 / W, (bb[1] + bb[3]) / 2 / H, rec.width / W
