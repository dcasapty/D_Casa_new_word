# Kit de letras y fondos D'CASA para reels (1080x1920). Fuentes de la marca: Anton + Inter.
import random, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

W, H = 1080, 1920
import os as _os
AQUI = _os.path.dirname(_os.path.abspath(__file__))
ANTON = AQUI + "/fuentes/anton-latin.ttf"
IXB = AQUI + "/fuentes/inter-latin-var.ttf#700"
IBK = AQUI + "/fuentes/inter-latin-var.ttf#700"
IB = AQUI + "/fuentes/inter-latin-var.ttf#600"
LOGO = AQUI + "/logo_transparente.png"  # el logo SIEMPRE transparente y sin tocar
AZUL = (19, 64, 177)
AMAR = (254, 208, 15)

PALETA = {
    "blanco": [(0, (255, 255, 255)), (1, (212, 225, 255))],
    "amarillo": [(0, (255, 236, 120)), (0.45, (254, 208, 15)), (1, (238, 156, 0))],
    "azul": [(0, (44, 96, 218)), (1, (19, 64, 177))],
}


def F(path, size):
    w = None
    if "#" in path:
        path, w = path.split("#")
    f = ImageFont.truetype(path, int(size))
    if w:
        try:
            f.set_variation_by_axes([int(w)])
        except Exception:
            pass
    return f


def degradado(size, stops):
    w, h = size
    col = np.zeros((h, 1, 3), dtype=np.uint8)
    for y in range(h):
        t = y / max(h - 1, 1)
        for i in range(len(stops) - 1):
            a, b = stops[i], stops[i + 1]
            if a[0] <= t <= b[0]:
                u = (t - a[0]) / ((b[0] - a[0]) or 1)
                col[y, 0] = [int(a[1][k] + (b[1][k] - a[1][k]) * u) for k in range(3)]
                break
    return Image.fromarray(np.repeat(col, w, axis=1), "RGB")


def tracked_mask(txt, font, track, pad=30):
    """Máscara L con letra espaciada. Devuelve (mascara, ancho_tinta)."""
    adv = [font.getlength(c) for c in txt]
    tw = int(sum(adv) + track * (len(txt) - 1))
    asc, desc = font.getmetrics()
    m = Image.new("L", (tw + 2 * pad, asc + desc + 2 * pad), 0)
    d = ImageDraw.Draw(m)
    x = pad
    for c, a in zip(txt, adv):
        d.text((x, pad), c, font=font, fill=255)
        x += a + track
    return m


def tinta(m):
    bb = m.getbbox()
    return m.crop(bb) if bb else m


def sombra(mask_rgba_alpha, blur, alpha, dy):
    s = mask_rgba_alpha.filter(ImageFilter.GaussianBlur(blur))
    s = s.point(lambda v: int(v * alpha))
    out = Image.new("RGBA", s.size, (0, 0, 0, 0))
    out.putalpha(s)
    sh = Image.new("RGBA", s.size, (0, 0, 0, 0))
    sh.paste(out, (0, dy), out)
    return sh


def linea(segmentos, ancho_obj, font=ANTON, gap_pal=0.26):
    """segmentos: [(texto, color)]. Escala el tamaño para que la tinta mida ancho_obj.
    Devuelve (RGBA color, máscara L) recortados a la tinta."""
    def armar(size):
        f = F(font, size)
        sp = f.getlength(" ") * (gap_pal / 0.26) * 0.9
        partes = []
        for txt, col in segmentos:
            partes.append((tinta(tracked_mask(txt, f, 0)), col))
        wtot = sum(p[0].width for p in partes) + sp * (len(partes) - 1)
        htot = max(p[0].height for p in partes)
        return partes, sp, wtot, htot
    partes, sp, wtot, htot = armar(200)
    size = 200 * ancho_obj / wtot
    partes, sp, wtot, htot = armar(size)
    wtot = int(wtot) + 1
    cap = Image.new("L", (wtot, htot), 0)
    col_img = Image.new("RGBA", (wtot, htot), (0, 0, 0, 0))
    x = 0
    for m, col in partes:
        y = htot - m.height
        cap.paste(m, (int(x), y))
        g = degradado(m.size, PALETA[col]).convert("RGBA")
        g.putalpha(m)
        col_img.alpha_composite(g, (int(x), y))
        x += m.width + sp
    return col_img, cap


def titulo(lineas, ancho_px=920, gap=0.11, pad=70):
    """lineas: [(segmentos, factor_ancho)]. PNG RGBA con letra Anton, color degradado, sombra suave."""
    rend = [linea(seg, ancho_px * fac) for seg, fac in lineas]
    hs = [r[0].height for r in rend]
    g = int(max(hs) * gap)
    Wc = max(r[0].width for r in rend) + 2 * pad
    Hc = sum(hs) + g * (len(rend) - 1) + 2 * pad
    canvas = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    unionA = Image.new("L", (Wc, Hc), 0)
    y = pad
    for (col, cap), h in zip(rend, hs):
        x = (Wc - col.width) // 2
        canvas.alpha_composite(col, (x, y))
        unionA.paste(cap, (x, y), cap)
        y += h + g
    # contorno oscuro fino + sombra suave
    borde = unionA.filter(ImageFilter.MaxFilter(5))
    borde_img = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    borde_img.putalpha(borde.point(lambda v: int(v * 0.40)))
    out = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    out.alpha_composite(sombra(borde, 20, 0.62, 14))
    out.alpha_composite(sombra(borde, 4, 0.55, 5))
    out.alpha_composite(borde_img)
    out.alpha_composite(canvas)
    return out


def pie_texto(txt, size=34, track=11, color=(255, 255, 255), font=IXB):
    f = F(font, size)
    m = tracked_mask(txt, f, track, pad=24)
    img = Image.new("RGBA", m.size, color + (0,))
    img.putalpha(m)
    sh = sombra(m, 6, 0.75, 3)
    out = Image.new("RGBA", m.size, (0, 0, 0, 0))
    out.alpha_composite(sh)
    out.alpha_composite(img)
    return out


def pegar_centro(base, capa, cx, cy):
    base.alpha_composite(capa, (int(cx - capa.width / 2), int(cy - capa.height / 2)))


def placa_precio(precio="$117.99", suf="+ ITBMS", wmin=0):
    fp = F(ANTON, 150)
    fs = F(IXB, 44)
    pm = tinta(tracked_mask(precio, fp, 0))
    sm = tinta(tracked_mask(suf, fs, 2))
    gap = 26
    cw = pm.width + gap + sm.width
    pw, ph = cw + 150, pm.height + 90
    pad = 70
    img = Image.new("RGBA", (pw + 2 * pad, ph + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=40, fill=255)
    img.alpha_composite(sombra(sh, 18, 0.5, 12))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=40, fill=AMAR + (255,))
    x0 = pad + (pw - cw) // 2
    yb = pad + (ph - pm.height) // 2
    tx = Image.new("RGBA", pm.size, AZUL + (0,))
    tx.putalpha(pm)
    img.alpha_composite(tx, (x0, yb))
    ty = Image.new("RGBA", sm.size, AZUL + (0,))
    ty.putalpha(sm)
    img.alpha_composite(ty, (x0 + pm.width + gap, yb + pm.height - sm.height))
    return img


def glifo_whatsapp(size, color):
    s = size * 4
    im = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(im)
    c = s // 2
    r = int(s * 0.40)
    d.ellipse((c - r, c - r, c + r, c + r), outline=255, width=int(s * 0.09))
    d.polygon([(int(s * 0.14), int(s * 0.92)), (int(s * 0.17), int(s * 0.62)), (int(s * 0.38), int(s * 0.80))], fill=255)
    # auricular
    d.arc((int(s * 0.33), int(s * 0.33), int(s * 0.80), int(s * 0.80)), 190, 280, fill=255, width=int(s * 0.11))
    d.ellipse((int(s * 0.31), int(s * 0.52), int(s * 0.43), int(s * 0.64)), fill=255)
    d.ellipse((int(s * 0.52), int(s * 0.31), int(s * 0.64), int(s * 0.43)), fill=255)
    im = im.resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), color + (0,))
    out.putalpha(im)
    return out


def pildora_cta(num="+507 6026-1919"):
    fn = F(ANTON, 84)
    nm = tinta(tracked_mask(num, fn, 3))
    ic = glifo_whatsapp(84, AZUL)
    gap = 26
    cw = ic.width + gap + nm.width
    pw, ph = cw + 130, 150
    pad = 60
    img = Image.new("RGBA", (pw + 2 * pad, ph + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=ph // 2, fill=255)
    img.alpha_composite(sombra(sh, 16, 0.5, 10))
    ImageDraw.Draw(img).rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=ph // 2, fill=AMAR + (255,))
    x0 = pad + (pw - cw) // 2
    img.alpha_composite(ic, (x0, pad + (ph - ic.height) // 2))
    tx = Image.new("RGBA", nm.size, AZUL + (0,))
    tx.putalpha(nm)
    img.alpha_composite(tx, (x0 + ic.width + gap, pad + (ph - nm.height) // 2))
    return img


# ---------- fondos ----------
def cover(im, fx=0.5, fy=0.5, zoom=1.0):
    s = max(W / im.width, H / im.height) * zoom
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = int((im.width - W) * fx)
    y = int((im.height - H) * fy)
    return im.crop((x, y, x + W, y + H))


def bokeh(nivel, seed, alfa=1.0):
    rnd = random.Random(seed)
    n = {1: 14, 2: 22, 3: 32, 4: 44, 5: 60}[nivel]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    cols = [(255, 214, 140), (255, 236, 200), (255, 255, 255)] + ([(235, 90, 90), (120, 200, 140)] if nivel >= 3 else [])
    for _ in range(n):
        r = rnd.randint(18, 70 if nivel < 4 else 90)
        x = rnd.randint(0, W)
        y = rnd.randint(0, int(H * 0.9))
        a = int(rnd.randint(40, 120 if nivel < 3 else 150) * alfa)
        d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice(cols) + (a,))
    return lay.filter(ImageFilter.GaussianBlur(5))


def nieve(nivel, seed):
    if nivel < 3:
        return None
    rnd = random.Random(seed + 99)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range({3: 40, 4: 90, 5: 160}[nivel]):
        r = rnd.randint(2, 6)
        x = rnd.randint(0, W)
        y = rnd.randint(0, H)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, rnd.randint(110, 230)))
    return lay.filter(ImageFilter.GaussianBlur(1.2))


def chispas(seed, n=26):
    """Puntitos de luz dorada nítidos (como nieve fina de su ejemplo)."""
    rnd = random.Random(seed + 7)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        r = rnd.randint(2, 5)
        x = rnd.randint(0, W)
        y = rnd.randint(int(H * 0.12), int(H * 0.95))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 240, 200, rnd.randint(130, 235)))
    return lay.filter(ImageFilter.GaussianBlur(0.8))


def viñeta(im, fuerza=0.55):
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * 0.48) / (H / 2)) ** 2)
    a = np.clip((d - 0.55) / 0.75, 0, 1) * fuerza
    arr = np.asarray(im.convert("RGB")).astype(np.float32)
    arr *= (1 - a[..., None])
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def resplandor(im, cx=0.78, cy=0.30, r=0.62, fuerza=0.22, color=(255, 186, 104)):
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - cx * W) / (r * W)) ** 2 + ((yy - cy * H) / (r * W)) ** 2)
    a = np.clip(1 - d, 0, 1) ** 1.6 * fuerza
    arr = np.asarray(im.convert("RGB")).astype(np.float32)
    arr += a[..., None] * np.array(color, dtype=np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def degradado_vertical(im, top=0.38, bottom=0.55):
    arr = np.asarray(im.convert("RGB")).astype(np.float32)
    y = np.linspace(0, 1, H)
    a = np.zeros(H, dtype=np.float32)
    a += np.clip((0.24 - y) / 0.24, 0, 1) * top
    a += np.clip((y - 0.62) / 0.38, 0, 1) * bottom
    arr *= (1 - a[:, None, None])
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def guirnalda(seed=5):
    rnd = random.Random(seed)
    Hh = 330
    lay = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    verdes = [(17, 84, 50), (28, 108, 62), (46, 140, 82), (22, 96, 56)]
    def curva(x0, y0, x1, y1, sag):
        pts = []
        for i in range(0, 161):
            t = i / 160
            pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)))
        return pts
    tramos = [curva(W * 0.34, -26, W * 0.70, -26, 150), curva(W * 0.70, -26, W * 1.12, -10, 190)]
    puntos = []
    for pts in tramos:
        for i, (x, y) in enumerate(pts):
            if i % 2 == 0:
                for _ in range(7):
                    ang = math.radians(rnd.uniform(25, 155))
                    L = rnd.uniform(20, 44)
                    d.line((x, y, x + math.cos(ang) * L, y + math.sin(ang) * L), fill=rnd.choice(verdes) + (255,), width=4)
        d.line(pts, fill=(14, 70, 42, 255), width=14)
        puntos.append(pts)
    cols = [(215, 38, 61), (242, 193, 78), (245, 245, 245), (215, 38, 61), (242, 193, 78)]
    k = 0
    for pts in puntos:
        for t in (0.2, 0.42, 0.64, 0.84):
            x, y = pts[int(t * 160)]
            r = rnd.randint(21, 26)
            cy = y + r + 14
            d.line((x, y, x, cy - r), fill=(200, 170, 80, 255), width=3)
            c = cols[k % len(cols)]
            k += 1
            d.ellipse((x - r, cy - r, x + r, cy + r), fill=c + (255,))
            d.ellipse((x - r * 0.55, cy - r * 0.62, x - r * 0.1, cy - r * 0.2), fill=(255, 255, 255, 150))
            d.rectangle((x - 5, cy - r - 6, x + 5, cy - r + 2), fill=(190, 160, 70, 255))
    luces = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(luces)
    for pts in puntos:
        for t in np.linspace(0.06, 0.94, 9):
            x, y = pts[int(t * 160)]
            ld.ellipse((x - 9, y + 4 - 9, x + 9, y + 4 + 9), fill=(255, 226, 140, 255))
    glow = luces.filter(ImageFilter.GaussianBlur(10))
    lay = Image.alpha_composite(lay, glow)
    lay = Image.alpha_composite(lay, luces.filter(ImageFilter.GaussianBlur(1.2)))
    return lay


def pildora_marca(tag, cx=0.39 * W, cy=0.168 * H):
    logo = Image.open(LOGO).convert("RGBA")
    lh = 66
    logo = logo.resize((int(logo.width * lh / logo.height), lh), Image.LANCZOS)
    f = F(IXB, 24)
    tm = tinta(tracked_mask(tag, f, 7))
    pw = 26 + logo.width + 26 + tm.width + 34
    ph = 96
    pad = 30
    img = Image.new("RGBA", (pw + 2 * pad, ph + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=ph // 2, fill=(8, 12, 36, 150), outline=(255, 255, 255, 70), width=2)
    img.alpha_composite(logo, (pad + 26, pad + (ph - lh) // 2))
    t = Image.new("RGBA", tm.size, (255, 255, 255, 0))
    t.putalpha(tm)
    img.alpha_composite(t, (pad + 26 + logo.width + 26, pad + (ph - tm.height) // 2))
    return img


def escena(src, out, fx=0.5, fy=0.5, zoom=1.0, blur=0, oscuro=0.62, nivel=1, seed=1,
           tag="LA MÁS LLEVADA", pies=(), foto_alfa=1.0, header=True):
    """pies: [(texto, y_fraccion)] subtítulos con letra espaciada."""
    im = Image.open(src).convert("RGB")
    im = cover(im, fx, fy, zoom)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    im = ImageEnhance.Brightness(im).enhance(oscuro)
    im = ImageEnhance.Contrast(im).enhance(1.08)
    im = ImageEnhance.Color(im).enhance(1.10)
    arr = np.asarray(im).astype(np.float32) * np.array([1.03, 0.985, 0.93], dtype=np.float32)
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    im = viñeta(im, 0.55)
    im = resplandor(im, 0.78 if seed % 2 else 0.22, 0.30)
    im = degradado_vertical(im)
    im = im.convert("RGBA")
    im = Image.alpha_composite(im, bokeh(nivel, seed))
    nv = nieve(nivel, seed)
    if nv:
        im = Image.alpha_composite(im, nv)
    im = Image.alpha_composite(im, chispas(seed))
    if header:
        im.alpha_composite(guirnalda(seed), (0, 0))
        pegar_centro(im, pildora_marca(tag), 0.39 * W, 0.168 * H)
    for txt, yf in pies:
        pegar_centro(im, pie_texto(txt), W / 2, yf * H)
    im.convert("RGB").save(out, quality=92)


def cierre_bg(src, out, nivel=1, seed=16):
    # azul de marca a pantalla completa, con un velo de la habitación
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.40) / (H * 0.62)) ** 2)
    t = np.clip(d, 0, 1)[..., None]
    c0 = np.array([30, 86, 214], dtype=np.float32)
    c1 = np.array([9, 36, 118], dtype=np.float32)
    arr = (c0 * (1 - t) + c1 * t).astype(np.float32)
    base = Image.fromarray(arr.astype(np.uint8), "RGB")
    foto = cover(Image.open(src).convert("RGB"), 0.5, 0.5, 1.0).filter(ImageFilter.GaussianBlur(22))
    base = Image.blend(base, foto, 0.10).convert("RGBA")
    base = Image.alpha_composite(base, bokeh(nivel, seed, alfa=0.55))
    base = Image.alpha_composite(base, chispas(seed, 22))
    base.alpha_composite(guirnalda(seed), (0, 0))
    pegar_centro(base, pie_texto("LA CHORRERA · FRENTE AL PARQUE LIBERTADORES", size=24, track=3, color=(190, 210, 255)), W / 2, 0.676 * H)
    pegar_centro(base, pie_texto("DCASAPTY.COM", size=36, track=11, color=AMAR, font=IBK), W / 2, 0.713 * H)
    pegar_centro(base, pie_texto("Precios + ITBMS · Sujeto a disponibilidad", size=24, track=1, color=(205, 218, 245), font=IB), W / 2, 0.753 * H)
    base.convert("RGB").save(out, quality=92)


def cabecera(tag, seed=5):
    Hh = 440
    im = Image.new("RGBA", (W, Hh), (0, 0, 0, 0))
    im.alpha_composite(guirnalda(seed).crop((0, 0, W, Hh)), (0, 0))
    pegar_centro(im, pildora_marca(tag), 0.42 * W, 0.168 * H)
    px = im.load()
    for (x, y) in ((0, 0), (W - 1, 0), (0, Hh - 1), (W - 1, Hh - 1)):
        if px[x, y][3] == 0:
            px[x, y] = (255, 255, 255, 3)
    return im
