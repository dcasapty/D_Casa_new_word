# Biblioteca de piezas de los videos de D'CASA (+ las piezas del rediseño King 6877 en main/main2/main3).
# Usa el kit de la dueña (kit/kit.py, kit/kit2.py) + letras mixtas.
# Las piezas que se generan van a <TRABAJO>/assets y las fotos de origen se leen de <TRABAJO>/src, con
# TRABAJO = variable de entorno DCASA_VIDEO_TRABAJO (o ./trabajo_video). Nada se escribe dentro de la skill.
# Roles de letra (iguales en los dos videos):
#   TÍTULO  = Anton (mayúsculas)         ACENTO  = Dancing Script Bold (a mano)
#   TEXTO   = Playfair Display Italic    ETIQUETA = Oswald (mayúsculas espaciadas)
import os, sys, math, random, json
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI + "/kit")
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
import kit, kit2
from kit import W, H, tracked_mask, tinta, pegar_centro, glifo_whatsapp, guirnalda, bokeh, chispas, cover, viñeta
from kit2 import _forma, sombra_suave, recortar, apilar

TRABAJO = os.environ.get("DCASA_VIDEO_TRABAJO") or os.path.join(os.getcwd(), "trabajo_video")
OUT = TRABAJO + "/assets"
SRC = TRABAJO + "/src/"
os.makedirs(OUT, exist_ok=True)
os.makedirs(SRC, exist_ok=True)

ANTON = AQUI + "/kit/fuentes/anton-latin.ttf"
OSWALD = AQUI + "/kit/fuentes/oswald-latin-var.ttf"
PLAY = AQUI + "/fonts/PlayfairDisplay_500Medium_Italic.ttf"
PLAY_B = AQUI + "/fonts/PlayfairDisplay_600SemiBold_Italic.ttf"
DANCE = AQUI + "/fonts/DancingScript_700Bold.ttf"

# colores: neutros de la casa; azul/amarillo SOLO en el logo
CREMA = (247, 235, 221)
ARENA = (234, 220, 200)
TINTA = (21, 25, 43)       # casi negro con un toque azul (texto)
GRIS = (150, 142, 130)     # precio viejo
NOGAL = (138, 92, 48)      # acento cálido (madera)
ORO = (214, 170, 96)       # destellos de Navidad
GRAFITO = (30, 27, 24)
BLANCO_C = (251, 246, 238)


def font(path, size, wght=None):
    f = ImageFont.truetype(path, int(size))
    if wght is not None:
        try:
            f.set_variation_by_axes([wght])
        except Exception:
            pass
    return f


def render(txt, path, size, color, track=0, wght=None):
    f = font(path, size, wght)
    m = tinta(tracked_mask(txt, f, track, pad=20))
    img = Image.new("RGBA", m.size, color + (0,))
    img.putalpha(m)
    return img


def texto(txt, path, ancho, color, track=0, wght=None, tope_alto=None):
    """Escala la letra para que la tinta mida `ancho` px."""
    a = render(txt, path, 200, color, track, wght)
    size = 200 * ancho / a.width
    out = render(txt, path, size, color, track * size / 200, wght)
    return out


def lineas(items, gap=0.18, align="centro"):
    """items: lista de imágenes RGBA; las apila centradas."""
    hs = [i.height for i in items]
    g = int(max(hs) * gap)
    Wc = max(i.width for i in items)
    Hc = sum(hs) + g * (len(items) - 1)
    out = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
    y = 0
    for i in items:
        x = (Wc - i.width) // 2 if align == "centro" else 0
        out.alpha_composite(i, (x, y))
        y += i.height + g
    return out


def guardar(img, nombre):
    img = recortar(img) if img.mode == "RGBA" else img
    p = f"{OUT}/{nombre}.png"
    img.save(p)
    return p


def rotar(img, grados):
    pad = 30
    base = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    base.alpha_composite(img, (pad, pad))
    return recortar(base.rotate(grados, resample=Image.BICUBIC, expand=True))


# ---------- ventanas (la cama siempre al frente) ----------
def ventana(src, forma, w, h, fx=0.5, fy=0.5, zoom=1.0, borde=14, blur=0, oscuro=1.0, sombra=0.30, borde_color=BLANCO_C):
    im = Image.open(SRC + src).convert("RGB")
    s = max(w / im.width, h / im.height) * zoom
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = int((im.width - w) * fx)
    y = int((im.height - h) * fy)
    im = im.crop((x, y, x + w, y + h))
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if oscuro != 1.0:
        im = ImageEnhance.Brightness(im).enhance(oscuro)
    inner = _forma(forma, w, h)
    ow, oh = w + 2 * borde, h + 2 * borde
    outer = _forma(forma, ow, oh)
    pad = 40
    out = Image.new("RGBA", (ow + 2 * pad, oh + 2 * pad), (0, 0, 0, 0))
    big = Image.new("L", out.size, 0)
    big.paste(outer, (pad, pad))
    out.alpha_composite(sombra_suave(big, 18, sombra, 12))
    cr = Image.new("RGBA", (ow, oh), borde_color + (255,))
    cr.putalpha(outer)
    out.alpha_composite(cr, (pad, pad))
    ph = im.convert("RGBA")
    ph.putalpha(inner)
    out.alpha_composite(ph, (pad + borde, pad + borde))
    return recortar(out)


# ---------- fondos ----------
def fondo_crema(nombre, flip=False, tinte=None):
    im = Image.open(AQUI + "/kit/fondo_crema_9x16.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    if flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    if tinte:
        arr = np.asarray(im).astype(np.float32)
        k = np.array(tinte, dtype=np.float32) / np.array([247, 235, 221], dtype=np.float32)
        # solo los claros se tiñen; las líneas (oscuras) se quedan
        lum = arr.mean(axis=2, keepdims=True) / 255
        arr = arr * (1 + (k - 1) * np.clip((lum - 0.5) * 2, 0, 1))
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    im.save(f"{OUT}/{nombre}.jpg", quality=92)
    return im


def fondo_foto(nombre, src, fx=0.5, fy=0.5, zoom=1.0, blur=26, velo=0.55, velo_color=CREMA, oscuro=1.0, tinte_calido=True, bok=0, seed=3, dark=False):
    im = Image.open(SRC + src).convert("RGB")
    im = cover(im, fx, fy, zoom)
    im = im.filter(ImageFilter.GaussianBlur(blur))
    if dark:
        im = ImageEnhance.Brightness(im).enhance(0.32)
        im = ImageEnhance.Color(im).enhance(0.9)
        arr = np.asarray(im).astype(np.float32) * np.array([1.06, 0.98, 0.90], dtype=np.float32)
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        im = viñeta(im, 0.5)
    else:
        veloimg = Image.new("RGB", im.size, velo_color)
        im = Image.blend(im, veloimg, velo)
        if tinte_calido:
            arr = np.asarray(im).astype(np.float32) * np.array([1.02, 1.0, 0.95], dtype=np.float32)
            im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    im = im.convert("RGBA")
    if bok:
        im = Image.alpha_composite(im, bokeh(bok, seed, alfa=0.55 if not dark else 0.8))
    im.convert("RGB").save(f"{OUT}/{nombre}.jpg", quality=92)
    return im


def foto_plena(nombre, src, fx=0.5, fy=0.5, zoom=1.0, brillo=1.0, calido=True, viñ=0.35):
    """Foto de ambiente a pantalla completa, nítida (para el gancho de V2)."""
    im = Image.open(SRC + src).convert("RGB")
    im = cover(im, fx, fy, zoom)
    im = ImageEnhance.Brightness(im).enhance(brillo)
    if calido:
        arr = np.asarray(im).astype(np.float32) * np.array([1.03, 1.0, 0.95], dtype=np.float32)
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    im = viñeta(im, viñ)
    im.save(f"{OUT}/{nombre}.jpg", quality=92)
    return im


def capa_bokeh(nombre, seed, nivel=2, color=(255, 226, 170), n=18, rmin=14, rmax=60, borroso=4, alfa=(40, 110)):
    rnd = random.Random(seed)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        r = rnd.randint(rmin, rmax)
        x = rnd.randint(0, W)
        y = rnd.randint(int(H * 0.05), int(H * 0.9))
        a = rnd.randint(*alfa)
        d.ellipse((x - r, y - r, x + r, y + r), fill=color + (a,))
    lay = lay.filter(ImageFilter.GaussianBlur(borroso))
    lay.save(f"{OUT}/{nombre}.png")
    return lay


def capa_chispas(nombre, seed, n=26, color=(255, 236, 190)):
    rnd = random.Random(seed)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        r = rnd.randint(2, 5)
        x = rnd.randint(0, W)
        y = rnd.randint(int(H * 0.10), int(H * 0.95))
        d.ellipse((x - r, y - r, x + r, y + r), fill=color + (rnd.randint(150, 240),))
    lay = lay.filter(ImageFilter.GaussianBlur(0.8))
    lay.save(f"{OUT}/{nombre}.png")
    return lay


# ---------- piezas de marca ----------
def cta_pildora(num="+507 6026-1919", texto_extra=None, w_obj=None, fondo=TINTA, color=BLANCO_C):
    fn = font(ANTON, 80)
    nm = tinta(tracked_mask(num, fn, 3, pad=10))
    ic = glifo_whatsapp(80, color)
    gap = 28
    cw = ic.width + gap + nm.width
    pw, ph = cw + 130, 150
    pad = 36
    img = Image.new("RGBA", (pw + 2 * pad, ph + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=ph // 2, fill=255)
    img.alpha_composite(sombra_suave(sh, 14, 0.28, 8))
    ImageDraw.Draw(img).rounded_rectangle((pad, pad, pad + pw, pad + ph), radius=ph // 2, fill=fondo + (255,))
    x0 = pad + (pw - cw) // 2
    img.alpha_composite(ic, (x0, pad + (ph - ic.height) // 2))
    tx = Image.new("RGBA", nm.size, color + (0,))
    tx.putalpha(nm)
    img.alpha_composite(tx, (x0 + ic.width + gap, pad + (ph - nm.height) // 2))
    return recortar(img)


def etiqueta(txt, ancho, color=TINTA, track=9, wght=500):
    return texto(txt, OSWALD, ancho, color, track=track, wght=wght)


def main():
    P = {}
    # ---- fondos ----
    fondo_crema("bg_crema")
    fondo_crema("bg_arena", flip=True, tinte=ARENA)
    fondo_foto("bg_foto_cuadros", "kbe_x51.jpg", fx=0.5, fy=0.35, zoom=1.2, blur=30, velo=0.62, bok=2, seed=5)
    fondo_foto("bg_foto_ciudad", "kbe_x53.jpg", fx=0.5, fy=0.4, zoom=1.2, blur=30, velo=0.50, bok=2, seed=8)
    fondo_foto("bg_foto_oscuro", "kbe_x52.jpg", fx=0.5, fy=0.5, zoom=1.3, blur=24, dark=True, bok=3, seed=11)
    foto_plena("bg_plena_cuarto", "kbe_x52.jpg", fx=0.5, fy=0.5, zoom=1.0, brillo=0.92)
    capa_bokeh("capa_bokeh_lejos", 21, n=22, rmin=16, rmax=46, borroso=5)
    capa_bokeh("capa_bokeh_cerca", 22, n=7, rmin=60, rmax=120, borroso=14, alfa=(30, 70))
    capa_chispas("capa_chispas", 33)
    capa_chispas("capa_chispas_bronce", 34, n=22, color=(200, 150, 80))
    g = guirnalda(5)
    g.save(f"{OUT}/guirnalda.png")

    # ---- logo (PNG transparente, sin tocar) ----
    Image.open(AQUI + "/kit/logo_transparente.png").convert("RGBA").save(f"{OUT}/logo.png")

    # ---- V1: la rebaja ----
    guardar(texto("costaba", DANCE, 330, NOGAL, wght=None), "v1_costaba")
    guardar(texto("$129.99", ANTON, 840, GRIS), "v1_precio_viejo")
    guardar(etiqueta("CAMA KING · TERCIOPELO BEIGE", 780, color=TINTA, track=9), "v1_etq_cama")
    guardar(texto("te queda en", DANCE, 470, NOGAL), "v1_tequeda")
    guardar(texto("$99.99", ANTON, 900, TINTA), "v1_precio_nuevo")
    guardar(etiqueta("+ ITBMS", 300, color=TINTA, track=10), "v1_itbms")
    guardar(rotar(texto("¡$30 menos!", DANCE, 700, NOGAL), -5), "v1_treinta")
    # producto
    guardar(texto("KING", ANTON, 520, TINTA), "v1_king")
    guardar(texto("de terciopelo beige", PLAY, 640, NOGAL), "v1_terciopelo")
    guardar(ventana("kbe_x58.jpg", "arco", 560, 600, fx=0.5, fy=0.55, zoom=1.0, borde=14), "v1_ven_hook")
    guardar(ventana("kbe_main_1920.jpg", "arco", 620, 720, fx=0.5, fy=0.55, zoom=1.0, borde=14), "v1_ven_cama")
    guardar(ventana("kbe_x56.jpg", "redondo", 560, 460, fx=0.5, fy=0.55, zoom=1.0, blur=2, oscuro=0.96), "v1_ven_cabecero_atras")
    # detalle
    guardar(ventana("kbe_x55.jpg", "circulo", 560, 560, fx=0.5, fy=0.6, zoom=1.0), "v1_ven_pata")
    guardar(ventana("kbe_x56.jpg", "diagonal", 560, 400, fx=0.5, fy=0.62, zoom=1.0), "v1_ven_cabecero")
    guardar(lineas([texto("un terciopelo que", PLAY, 520, TINTA), texto("da gusto tocar", PLAY_B, 560, NOGAL)], gap=0.22), "v1_gusto")
    guardar(etiqueta("BASE DE LISTONES DE MADERA", 600, color=TINTA, track=7), "v1_etq_base")
    # Navidad / cuarto
    guardar(lineas([texto("TU CUARTO", ANTON, 700, TINTA), texto("NUEVO", ANTON, 460, TINTA)], gap=0.10), "v1_cuarto")
    guardar(texto("esta Navidad", DANCE, 560, NOGAL), "v1_navidad")
    guardar(ventana("kbe_x54.jpg", "redondo", 760, 640, fx=0.5, fy=0.62, zoom=1.0, borde=14), "v1_ven_cuarto")
    # colores
    guardar(texto("BEIGE", ANTON, 700, TINTA), "v1_beige")
    guardar(texto("o", DANCE, 90, NOGAL), "v1_o")
    guardar(texto("GRIS CLARO", ANTON, 860, TINTA), "v1_gris")
    guardar(etiqueta("MISMO PRECIO · $99.99 + ITBMS", 760, color=TINTA, track=8), "v1_etq_mismo")
    guardar(ventana("kbe_x58.jpg", "circulo", 430, 430, fx=0.5, fy=0.5, zoom=1.0), "v1_ven_beige")
    # cierre
    guardar(texto("pasa por la tienda", PLAY, 620, TINTA), "cierre_pasa")
    guardar(etiqueta("LA CHORRERA · FRENTE AL PARQUE LIBERTADORES", 820, color=TINTA, track=4, wght=500), "cierre_lugar")
    guardar(lineas([render("Lun–Sáb 9 AM–8 PM", PLAY_B, 46, NOGAL), render("Dom 9 AM–7 PM · hasta el 23 de dic.", PLAY_B, 46, NOGAL)], gap=0.25), "cierre_horario")
    guardar(apilar([etiqueta("LA CHORRERA · FRENTE AL PARQUE LIBERTADORES", 820, color=TINTA, track=4, wght=500),
                    lineas([render("Lun–Sáb 9 AM–8 PM", PLAY_B, 46, NOGAL), render("Dom 9 AM–7 PM · hasta el 23 de dic.", PLAY_B, 46, NOGAL)], gap=0.25),
                    etiqueta("Precios + ITBMS · Sujeto a disponibilidad", 600, color=GRIS, track=2, wght=400)], gap=40, pad=0), "cierre_info")
    guardar(cta_pildora(), "cierre_cta")
    guardar(etiqueta("Precios + ITBMS · Sujeto a disponibilidad", 600, color=GRIS, track=2, wght=400), "cierre_micro")
    guardar(texto("escríbenos por WhatsApp", PLAY, 640, TINTA), "cierre_escribenos")

    # ---- V2: así amaneces ----
    guardar(texto("así amaneces", DANCE, 860, BLANCO_C), "v2_asi")
    guardar(texto("EN UNA KING", ANTON, 800, BLANCO_C), "v2_enking")
    guardar(texto("de terciopelo", PLAY, 560, BLANCO_C), "v2_terciopelo")
    # lista de tres cosas
    guardar(ventana("kbe_x55.jpg", "circulo", 260, 260, fx=0.5, fy=0.55, zoom=1.0, borde=10), "v2_it1_foto")
    guardar(ventana("kbe_x56.jpg", "circulo", 260, 260, fx=0.5, fy=0.7, zoom=1.0, borde=10), "v2_it2_foto")
    guardar(ventana("kbe_x57.jpg", "circulo", 260, 260, fx=0.5, fy=0.8, zoom=1.0, borde=10), "v2_it3_foto")
    guardar(texto("terciopelo suave", PLAY_B, 440, TINTA), "v2_it1_txt")
    guardar(lineas([texto("cabecero de canales", PLAY_B, 520, TINTA), texto("verticales", PLAY_B, 300, TINTA)], gap=0.1, align="izq"), "v2_it2_txt")
    guardar(lineas([texto("base de listones", PLAY_B, 440, TINTA), texto("de madera", PLAY_B, 300, TINTA)], gap=0.1, align="izq"), "v2_it3_txt")
    def fila(foto, txt, nombre):
        f = Image.open(f"{OUT}/{foto}.png").convert("RGBA")
        t = Image.open(f"{OUT}/{txt}.png").convert("RGBA")
        Wc = 860
        Hc = max(f.height, t.height)
        c = Image.new("RGBA", (Wc, Hc), (0, 0, 0, 0))
        c.alpha_composite(f, (0, (Hc - f.height) // 2))
        c.alpha_composite(t, (int(300 + (Wc - 300 - t.width) / 2), (Hc - t.height) // 2))
        guardar(c, nombre)
    t1 = texto("terciopelo suave", PLAY_B, 520, TINTA)
    t2 = lineas([texto("cabecero de canales", PLAY_B, 540, TINTA), texto("verticales", PLAY_B, 320, TINTA)], gap=0.1)
    t3 = lineas([texto("base de listones", PLAY_B, 480, TINTA), texto("de madera", PLAY_B, 320, TINTA)], gap=0.1)
    for i, tt in enumerate((t1, t2, t3), 1):
        tt.save(f"{OUT}/_t{i}.png")
    fila("v2_it1_foto", "_t1", "v2_fila1")
    fila("v2_it2_foto", "_t2", "v2_fila2")
    fila("v2_it3_foto", "_t3", "v2_fila3")
    guardar(texto("tres cosas que se sienten", DANCE, 700, NOGAL), "v2_tres")
    # precio (oscuro)
    guardar(texto("antes", DANCE, 280, ORO), "v2_antes")
    guardar(texto("$129.99", ANTON, 520, (170, 160, 146)), "v2_precio_viejo")
    guardar(texto("hoy", DANCE, 230, ORO), "v2_hoy")
    guardar(texto("$99.99", ANTON, 920, BLANCO_C), "v2_precio_nuevo")
    guardar(etiqueta("+ ITBMS", 280, color=BLANCO_C, track=10), "v2_itbms")
    # treinta
    guardar(rotar(texto("$30", DANCE, 620, NOGAL), -6), "v2_treinta")
    guardar(texto("MENOS", ANTON, 620, TINTA), "v2_menos")
    guardar(texto("para tu cuarto", PLAY, 520, TINTA), "v2_paratucuarto")
    guardar(ventana("kbe_x58.jpg", "hexagono", 520, 520, fx=0.5, fy=0.5, zoom=1.0), "v2_ven_58")
    # colores
    guardar(ventana("kbe_x58.jpg", "diagonal", 500, 680, fx=0.5, fy=0.45, zoom=1.0), "v2_ven_beige")
    guardar(texto("BEIGE", ANTON, 440, TINTA), "v2_beige")
    guardar(texto("y también", DANCE, 340, NOGAL), "v2_ytambien")
    guardar(texto("GRIS CLARO", ANTON, 440, TINTA), "v2_gris_claro")
    guardar(texto("GRIS", ANTON, 330, TINTA), "v2_gris")
    guardar(texto("CLARO", ANTON, 380, TINTA), "v2_claro")
    guardar(etiqueta("AL MISMO PRECIO", 500, color=TINTA, track=9), "v2_etq_mismo")
    print("listo", len(os.listdir(OUT)), "archivos")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def main2():
    """Ajustes tras el reclamo de la dueña: nada de figuras; camas de fondo; logo más chico; web destacada."""
    guardar(texto("$129.99", ANTON, 800, (92, 84, 74)), "v1_precio_viejo2")
    guardar(texto("esta Navidad", DANCE, 560, BLANCO_C), "v1_navidad_c")
    guardar(lineas([texto("TU CUARTO", ANTON, 700, BLANCO_C), texto("NUEVO", ANTON, 460, BLANCO_C)], gap=0.10), "v1_cuarto_c")
    guardar(lineas([texto("o compra en nuestra página web", DANCE, 640, NOGAL), texto("DCASAPTY.COM", ANTON, 600, TINTA)], gap=0.28), "cierre_web")
    guardar(lineas([texto("TERCIOPELO", ANTON, 780, TINTA), texto("suave", DANCE, 330, NOGAL)], gap=0.16), "v2_c1")
    guardar(lineas([texto("CABECERO", ANTON, 700, TINTA), texto("de canales verticales", PLAY_B, 700, NOGAL)], gap=0.2), "v2_c2")
    guardar(lineas([texto("LISTONES", ANTON, 700, TINTA), texto("base de madera", PLAY_B, 560, NOGAL)], gap=0.2), "v2_c3")
    guardar(texto("BEIGE", ANTON, 440, BLANCO_C), "v2_beige_c")
    guardar(texto("y también", DANCE, 340, ORO), "v2_ytambien_c")
    guardar(texto("GRIS CLARO", ANTON, 440, BLANCO_C), "v2_gris_claro_c")
    guardar(etiqueta("AL MISMO PRECIO", 500, color=BLANCO_C, track=9), "v2_etq_mismo_c")
    print("main2 ok")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "ajustes":
    main2()


def linea_png(w, h, trazos, color, grosor, ss=4):
    """Trazos como puntos (fracciones) sobre un lienzo transparente; extremos redondos."""
    im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for pts in trazos:
        P = [(x * w * ss, y * h * ss) for x, y in pts]
        d.line(P, fill=color + (255,), width=int(grosor * ss), joint="curve")
        r = grosor * ss / 2
        for (x, y) in (P[0], P[-1]):
            d.ellipse((x - r, y - r, x + r, y + r), fill=color + (255,))
    return im.resize((w, h), Image.LANCZOS)


def main3():
    """Las líneas se hornean en PNG (el lienzo «dibujo» del calendario no las deja donde las pido)."""
    import math
    def curva(x0, y0, x1, y1, cx, cy, n=40):
        out = []
        for i in range(n + 1):
            t = i / n
            out.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1))
        return out
    guardar(linea_png(860, 262, [[(0.0, 0.76), (1.0, 0.24)]], TINTA, 13), "lin_tachon_v1")
    guardar(linea_png(560, 170, [[(0.0, 0.76), (1.0, 0.24)]], BLANCO_C, 9), "lin_tachon_v2")
    guardar(linea_png(640, 60, [curva(0.04, 0.25, 0.96, 0.25, 0.5, 1.0)], NOGAL, 8), "lin_subrayado")
    guardar(linea_png(880, 14, [[(0.0, 0.5), (0.40, 0.5)], [(0.60, 0.5), (1.0, 0.5)]], TINTA, 4), "lin_o")
    guardar(linea_png(760, 8, [[(0.0, 0.5), (1.0, 0.5)]], TINTA, 4), "lin_regla")
    # óvalo a mano alrededor del $30: no cierra del todo
    pts = []
    for i in range(0, 372, 6):
        a = math.radians(200 + i)
        pts.append((0.5 + 0.49 * math.cos(a) * (1 + 0.012 * i / 360), 0.5 + 0.46 * math.sin(a) * (1 + 0.012 * i / 360)))
    guardar(linea_png(760, 360, [pts], NOGAL, 6), "lin_ovalo30")
    print("main3 ok")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "lineas":
    main3()
