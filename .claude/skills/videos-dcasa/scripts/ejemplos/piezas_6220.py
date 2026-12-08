import sys, os
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))   # scripts/ (build_assets, layout_lib)
from build_assets import *   # fuentes, colores, texto(), lineas(), guardar(), render(), etiqueta()
from PIL import ImageFilter, ImageEnhance, ImageOps
import numpy as np


def bg_contenida(nombre, src, blur=36, aclarar=1.0, velo=0.0, feather=140, y_ctr=0.5):
    """La foto entera a lo ancho, sobre su propio fondo borroso (la cama grande, sin recortar)."""
    im = Image.open(SRC + src).convert("RGB")
    base = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))
    base = ImageEnhance.Brightness(base).enhance(aclarar)
    fg = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
    y0 = int(H * y_ctr - fg.height / 2)
    mask = Image.new("L", fg.size, 255)
    arr = np.asarray(mask).astype(np.float32)
    ramp = np.clip(np.arange(fg.height) / feather, 0, 1) * np.clip((fg.height - 1 - np.arange(fg.height)) / feather, 0, 1)
    arr = (arr * ramp[:, None])
    out = base.copy()
    out.paste(fg, (0, y0), Image.fromarray(arr.astype(np.uint8), "L"))
    if velo:
        out = Image.blend(out, Image.new("RGB", out.size, (0, 0, 0)), velo)
    out.save(f"{OUT}/{nombre}.jpg", quality=92)


def bg_recorte(nombre, src, cx=0.5, cy=0.5, alto=1.0, velo=0.0):
    """Recorte 9:16 de la foto: alto = fracción del alto de la foto (menos = más cerca)."""
    im = Image.open(SRC + src).convert("RGB")
    h = im.height * alto
    w = h * 9 / 16
    x0 = min(max(cx * im.width - w / 2, 0), im.width - w)
    y0 = min(max(cy * im.height - h / 2, 0), im.height - h)
    c = im.crop((int(x0), int(y0), int(x0 + w), int(y0 + h))).resize((W, H), Image.LANCZOS)
    if velo:
        c = Image.blend(c, Image.new("RGB", c.size, (0, 0, 0)), velo)
    c.save(f"{OUT}/{nombre}.jpg", quality=92)


def main():
    # fondos (compartidos por los dos videos de las 6220)
    bg_contenida("m6220_fbe_cont", "m_fbe.jpg", blur=36, y_ctr=0.58)
    bg_contenida("m6220_fdg_cont", "m_fdg.jpg", blur=36, aclarar=0.9, y_ctr=0.58)
    bg_recorte("m6220_fbe_cover", "m_fbe.jpg", 0.5, 0.5, 1.0)
    bg_recorte("m6220_fdg_cover", "m_fdg.jpg", 0.5, 0.5, 1.0)
    bg_recorte("m6220_fbe_zoom", "m_fbe.jpg", 0.5, 0.52, 0.72)
    bg_recorte("m6220_fdg_zoom", "m_fdg.jpg", 0.5, 0.52, 0.72)
    # V3 · el precio primero
    guardar(lineas([texto("cama Full desde", DANCE, 560, NOGAL), texto("$79.99", ANTON, 860, TINTA), etiqueta("+ ITBMS · TAPIZADA", 560, color=TINTA, track=9)], gap=0.16), "m3_hook")
    guardar(lineas([texto("BEIGE", ANTON, 560, TINTA), texto("cabecero capitoné", PLAY_B, 640, NOGAL)], gap=0.16), "m3_beige")
    guardar(lineas([texto("GRIS OSCURO", ANTON, 780, BLANCO_C), texto("igual de elegante", PLAY_B, 600, ORO)], gap=0.16), "m3_gris")
    guardar(lineas([texto("LISTONES", ANTON, 680, TINTA), texto("base de madera, moderna y sencilla", PLAY_B, 780, TINTA)], gap=0.18), "m3_base")
    guardar(texto("GRIS OSCURO", ANTON, 860, TINTA), "m3_gris_oscuro")
    guardar(etiqueta("DESDE $79.99 + ITBMS", 700, color=TINTA, track=8), "m3_etq")
    # V4 · sencilla y bonita
    guardar(lineas([texto("así es tu nueva cama", DANCE, 780, BLANCO_C), texto("FULL", ANTON, 720, BLANCO_C), texto("sencilla, moderna y capitoné", PLAY, 700, BLANCO_C)], gap=0.14), "m4_f1")
    guardar(lineas([texto("TAPIZADA", ANTON, 760, TINTA), texto("en beige", DANCE, 360, TINTA)], gap=0.14), "m4_beige")
    guardar(lineas([texto("o en gris oscuro", DANCE, 520, ORO), texto("GRIS OSCURO", ANTON, 780, BLANCO_C)], gap=0.14), "m4_gris")
    guardar(texto("desde", DANCE, 260, ORO), "m4_desde")
    guardar(texto("$79.99", ANTON, 920, BLANCO_C), "m4_precio")
    guardar(lineas([texto("BASE", ANTON, 520, TINTA), texto("de listones de madera", PLAY_B, 700, TINTA)], gap=0.16), "m4_base")
    print("6220 ok")


def main5():
    # V3 · primer cuadro con la cama: el precio entra con la voz (3 piezas)
    guardar(texto("cama Full desde", DANCE, 600, TINTA), "m3_h_a")
    guardar(texto("$79.99", ANTON, 820, TINTA), "m3_h_b")
    guardar(etiqueta("+ ITBMS · TAPIZADA", 520, color=TINTA, track=9), "m3_h_c")
    print("m3_h ok")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "h":
        main5()
    else:
        main()
