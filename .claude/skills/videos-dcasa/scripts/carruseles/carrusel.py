# Carruseles de la campaña web (crema / dorado, Playfair) · 1080×1350 (4:5)
# Uso: python3 carrusel.py [ids...]  → láminas en out/<id>/NN.jpg y hoja en out/<id>_hoja.jpg
import sys, os, json
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL)
import numpy as np
from PIL import Image, ImageDraw
from build_assets import render, ANTON, OSWALD, PLAY, PLAY_B, DANCE, TINTA, NOGAL, CREMA
KIT = SKILL + "/kit/"
INTER = KIT + "fuentes/inter-latin-var.ttf"
# Las fotos (CODIGO.jpg, del ERP) y la salida viven en la carpeta de trabajo, nunca dentro de la skill.
AQ = os.environ.get("DCASA_VIDEO_TRABAJO", "./trabajo_video") + "/carruseles"
SRC = os.environ.get("DCASA_VIDEO_TRABAJO", "./trabajo_video") + "/src/"
sys.path.insert(0, AQ)  # un datos.py propio en la carpeta de trabajo manda sobre el ejemplo
W, H = 1080, 1350
ORO_T = (168, 124, 58)          # dorado legible sobre crema
BLANCO = (255, 255, 255)

from datos import CARR


def txt(s, path, size, color, maxw=940, track=0, wght=None):
    im = render(s, path, size, color, track, wght)
    while im.width > maxw and size > 10:
        size *= 0.95
        im = render(s, path, size, color, track * 0.95, wght)
    bb = im.getchannel("A").getbbox()
    return im.crop((0, bb[1], im.width, bb[3])) if bb else im


def pegar(base, im, cx, y):
    base.alpha_composite(im, (int(cx - im.width / 2), int(y)))
    return y + im.height


def fondo():
    im = Image.new("RGBA", (W, H), CREMA + (255,))
    ImageDraw.Draw(im).rectangle((28, 28, W - 29, H - 29), outline=ORO_T + (150,), width=2)
    return im


def foto(code):
    im = Image.open(SRC + code + ".jpg").convert("RGB")
    a = np.asarray(im).astype(np.float32)
    c = np.concatenate([a[:30, :30].reshape(-1, 3), a[:30, -30:].reshape(-1, 3)]).mean(0)
    if c.min() > 225:            # fondo de estudio casi blanco → blanco puro
        a = np.clip(a * (255.0 / np.maximum(c, 1)), 0, 255)
        return Image.fromarray(a.astype(np.uint8)), (255, 255, 255)
    return im, tuple(int(v) for v in c)


def recorte_util(im, fondo_col):
    """Encuadre: recorta el margen vacío del estudio para que el mueble se vea grande (sin recortar el mueble)."""
    a = np.asarray(im).astype(int)
    d = np.abs(a - np.array(fondo_col)).sum(2) > 40
    ys, xs = np.where(d)
    if len(xs) == 0 or fondo_col != (255, 255, 255):
        return im
    m = 24
    return im.crop((max(0, xs.min() - m), max(0, ys.min() - m), min(im.width, xs.max() + m), min(im.height, ys.max() + m)))


def tarjeta(base, codes, box, etiquetas=None):
    """Tarjeta blanca redondeada con las fotos ORIGINALES (sin recortes ni encimadas), en la rejilla que las deja más grandes."""
    x0, y0, x1, y1 = box
    fotos = [foto(c) for c in codes]
    n = len(codes)
    pad, gap = 36, 24
    lab_h = 92 if etiquetas else 0
    if n == 1 and fotos[0][1] != (255, 255, 255):          # foto con escena: llena la tarjeta
        im, c = fotos[0]
        card = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        mk = Image.new("L", card.size, 0)
        ImageDraw.Draw(mk).rounded_rectangle((0, 0, card.width - 1, card.height - 1), 34, fill=255)
        sc = max(card.width / im.width, card.height / im.height)
        im2 = im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
        ox, oy = (im2.width - card.width) // 2, (im2.height - card.height) // 2
        card.paste(im2.crop((ox, oy, ox + card.width, oy + card.height)), (0, 0), mk)
        base.alpha_composite(card, (x0, y0))
        return y1
    ims = [recorte_util(im, c) for im, c in fotos]
    best = None
    for cols in range(1, n + 1):
        rows = -(-n // cols)
        cw = (x1 - x0 - 2 * pad - gap * (cols - 1)) / cols
        ch = (y1 - y0 - 2 * pad - gap * (rows - 1)) / rows - lab_h
        sc = min(min(cw / im.width, ch / im.height) for im in ims)
        area = sum(im.width * im.height for im in ims) * sc * sc
        if best is None or area > best[0]:
            best = (area, cols, rows, cw, ch)
    _, cols, rows, cw, ch = best
    sizes = [min(cw / im.width, ch / im.height) for im in ims]
    # alto justo de cada fila
    rh = []
    for r in range(rows):
        idx = range(r * cols, min(n, (r + 1) * cols))
        rh.append(max(ims[i].height * sizes[i] for i in idx) + lab_h)
    hneed = int(sum(rh) + gap * (rows - 1) + 2 * pad)
    if hneed < y1 - y0:
        off = (y1 - y0 - hneed) // 2
        y0, y1 = y0 + off, y0 + off + hneed
    card = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    mk = Image.new("L", card.size, 0)
    ImageDraw.Draw(mk).rounded_rectangle((0, 0, card.width - 1, card.height - 1), 34, fill=255)
    card.paste(Image.new("RGBA", card.size, (255, 255, 255, 255)), (0, 0), mk)
    yy = pad
    for r in range(rows):
        idx = list(range(r * cols, min(n, (r + 1) * cols)))
        k = len(idx)
        totw = k * cw + (k - 1) * gap
        xs = pad + (card.width - 2 * pad - totw) / 2
        for j, i in enumerate(idx):
            im = ims[i].resize((int(ims[i].width * sizes[i]), int(ims[i].height * sizes[i])), Image.LANCZOS)
            cx = xs + j * (cw + gap) + cw / 2
            ph = rh[r] - lab_h
            card.paste(im, (int(cx - im.width / 2), int(yy + ph - im.height)))
            if etiquetas:
                l1, l2 = etiquetas[i]
                a = txt(l1, OSWALD, 28, NOGAL, maxw=cw - 10, track=3, wght=500)
                bb = txt(l2, ANTON, 40, TINTA, maxw=cw - 10)
                card.alpha_composite(a, (int(cx - a.width / 2), int(yy + ph + 16)))
                card.alpha_composite(bb, (int(cx - bb.width / 2), int(yy + ph + 16 + a.height + 10)))
        yy += rh[r] + gap
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((x0, y0 + 6, x1, y1 + 6), 34, fill=(120, 90, 50, 28))
    base.alpha_composite(sh)
    base.alpha_composite(card, (x0, y0))
    return y1


def pie(base, n, total):
    d = ImageDraw.Draw(base)
    if n is None:
        d.line((70, H - 92, W - 70, H - 92), fill=ORO_T + (160,), width=2)
        w = txt("DCASAPTY.COM", OSWALD, 26, ORO_T, track=6, wght=500)
        base.alpha_composite(w, (int((W - w.width) / 2), H - 78))
        return
    w = txt("DCASAPTY.COM", OSWALD, 26, ORO_T, track=6, wght=500)
    base.alpha_composite(w, (70, H - 78))
    p = txt(f"{n} / {total}", OSWALD, 26, ORO_T, track=4, wght=500)
    base.alpha_composite(p, (W - 70 - p.width, H - 78))
    d.line((70, H - 92, W - 70, H - 92), fill=ORO_T + (160,), width=2)


def portada(c, total):
    b = fondo()
    y = 92
    y = pegar(b, txt(c["etiqueta"], OSWALD, 32, ORO_T, track=10, wght=500), W / 2, y) + 26
    for l in c["titulo"]:
        y = pegar(b, txt(l, PLAY_B, 92, TINTA), W / 2, y) + 14
    y = pegar(b, txt(c["acento"], DANCE, 64, NOGAL), W / 2, y + 4) + 40
    tarjeta(b, c["portada"], (70, y, W - 70, H - 200))
    pegar(b, txt("desliza  →", PLAY, 40, NOGAL), W / 2, H - 186)
    pie(b, 1, total)
    return b


def lamina(c, s, n, total):
    b = fondo()
    y = 96
    y = pegar(b, txt(s["kicker"], OSWALD, 30, ORO_T, track=8, wght=500), W / 2, y) + 22
    y = pegar(b, txt(s["nombre"], PLAY_B, 70, TINTA), W / 2, y) + 16
    if s.get("detalle"):
        y = pegar(b, txt(s["detalle"], INTER, 32, TINTA, wght=450), W / 2, y) + 8
    y += 26
    bottom = H - 140 if s.get("etiquetas") else H - 300
    y1 = tarjeta(b, s["fotos"], (70, y, W - 70, bottom), s.get("etiquetas"))
    if not s.get("etiquetas"):
        yy = y1 + 50
        p = txt(s["precio"], ANTON, 104, TINTA)
        it = txt("+ ITBMS", OSWALD, 34, ORO_T, track=6, wght=500)
        tot = p.width + 22 + it.width
        x = (W - tot) / 2
        b.alpha_composite(p, (int(x), int(yy)))
        b.alpha_composite(it, (int(x + p.width + 22), int(yy + p.height - it.height - 22)))
    pie(b, n, total)
    return b


def web(total, c):
    b = fondo()
    d = ImageDraw.Draw(b)
    y = 100
    y = pegar(b, txt("CÓMPRALO SIN SALIR DE CASA", OSWALD, 32, ORO_T, track=10, wght=500), W / 2, y) + 26
    y = pegar(b, txt("en dcasapty.com", PLAY_B, 96, TINTA), W / 2, y) + 56
    pasos = [("1", "Búscalo", ["con el buscador, con una foto", "o con los filtros"]),
             ("2", "Agregar al carrito", ["y luego «Ir a pagar»"]),
             ("3", "Paga como prefieras", ["tarjeta Visa o Mastercard, Yappy,", "o paga y retira en la tienda"])]
    for num, t1, t2 in pasos:
        t = txt(t1, PLAY_B, 60, TINTA, maxw=700)
        d.ellipse((130, y - 8, 206, y + 68), outline=ORO_T, width=3)
        nn = txt(num, PLAY_B, 46, ORO_T)
        b.alpha_composite(nn, (int(168 - nn.width / 2), int(y + 30 - nn.height / 2)))
        b.alpha_composite(t, (240, int(y)))
        y += t.height + 16
        for l in t2:
            s2 = txt(l, INTER, 34, TINTA, maxw=740, wght=420)
            b.alpha_composite(s2, (242, int(y)))
            y += s2.height + 12
        y += 34
    d.line((180, y, W - 180, y), fill=ORO_T, width=2)
    y += 44
    y = pegar(b, txt("¿Dudas con las medidas?", PLAY_B, 56, TINTA), W / 2, y) + 18
    y = pegar(b, txt("Andrés te responde a cualquier hora", DANCE, 58, NOGAL), W / 2, y) + 44
    logo = Image.open(KIT + "logo_transparente.png").convert("RGBA")
    lw = 240
    logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    b.alpha_composite(logo, (int((W - lw) / 2), int(y)))
    pie(b, None, total)
    return b


def hacer(cid):
    c = CARR[cid]
    total = len(c["laminas"]) + 2
    os.makedirs(f"{AQ}/out/{cid}", exist_ok=True)
    ims = [portada(c, total)] + [lamina(c, s, i + 2, total) for i, s in enumerate(c["laminas"])] + [web(total, c)]
    for i, im in enumerate(ims):
        im.convert("RGB").save(f"{AQ}/out/{cid}/{i + 1:02d}.jpg", quality=92)
    th = [im.convert("RGB").resize((360, 450)) for im in ims]
    hoja = Image.new("RGB", (360 * len(th) + 10 * (len(th) - 1), 450), "white")
    for i, t in enumerate(th):
        hoja.paste(t, (i * 370, 0))
    hoja.save(f"{AQ}/out/{cid}_hoja.jpg", quality=85)
    return len(ims)


if __name__ == "__main__":
    ids = sys.argv[1:] or list(CARR)
    for cid in ids:
        print(cid, hacer(cid))
