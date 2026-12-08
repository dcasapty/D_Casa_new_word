# King 2002 (tono arena y gris): fondos m2002_* y bloques de texto m5_* (V5) y m6_* (V6).
# Mismo método que build_6220.py. No toca nada de los otros videos.
import sys, os
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))   # scripts/ (build_assets, layout_lib)
from build_assets import *          # fuentes, colores, texto(), lineas(), guardar(), render(), etiqueta()
from PIL import ImageFilter, ImageEnhance, ImageOps
import numpy as np


def bg_contenida(nombre, src, blur=36, aclarar=1.0, feather=140, y_ctr=0.5):
    """Foto entera a lo ancho sobre su propio fondo borroso. y_ctr baja o sube la foto (deja aire arriba para el texto)."""
    im = Image.open(SRC + src).convert("RGB")
    base = ImageOps.fit(im, (W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))
    base = ImageEnhance.Brightness(base).enhance(aclarar)
    fg = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
    y0 = int(H * y_ctr - fg.height / 2)
    ramp = np.clip(np.arange(fg.height) / feather, 0, 1) * np.clip((fg.height - 1 - np.arange(fg.height)) / feather, 0, 1)
    arr = (np.full((fg.height, fg.width), 255, np.float32) * ramp[:, None])
    out = base.copy()
    out.paste(fg, (0, y0), Image.fromarray(arr.astype(np.uint8), "L"))
    out.save(f"{OUT}/{nombre}.jpg", quality=92)


def bg_pleno(nombre, src, zoom=1.0, cx=0.5, cy=0.5, scrim=None):
    """Foto 9:16 a pantalla completa (1080x1920). zoom>1 acerca (centro cx,cy). scrim=(factor, y_fin): oscurece suave la parte de arriba
    (factor al tope, vuelve a 1.0 en y_fin como fracción del alto) para que el texto claro se lea sobre ventanas y cortinas."""
    im = Image.open(SRC + src).convert("RGB")
    if zoom != 1.0:
        h = im.height / zoom
        w = h * 9 / 16
        x0 = min(max(cx * im.width - w / 2, 0), im.width - w)
        y0 = min(max(cy * im.height - h / 2, 0), im.height - h)
        im = im.crop((int(x0), int(y0), int(x0 + w), int(y0 + h)))
    im = ImageOps.fit(im, (W, H), Image.LANCZOS)
    if scrim:
        f0, y_fin = scrim[:2]
        y_pl = scrim[2] if len(scrim) > 2 else 0.0      # tramo parejo desde arriba hasta y_pl
        t = np.clip((np.arange(H) - y_pl * H) / ((y_fin - y_pl) * H), 0, 1)
        t = t * t * (3 - 2 * t)                       # suavizado
        k = f0 + (1 - f0) * t
        arr = np.asarray(im).astype(np.float32) * k[:, None, None]
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    im.save(f"{OUT}/{nombre}.jpg", quality=92)


def ancho_a_size(txt, path, ancho, track=0):
    a = render(txt, path, 200, TINTA, track)
    return 200 * ancho / a.width


def anton_size(txt, size, color):
    return render(txt, ANTON, size, color)


def fondos():
    bg_contenida("m2002_arena_cont", "m2002_main.jpg", y_ctr=0.55)          # arena 3/4, entera, con aire arriba
    bg_contenida("m2002_gris_cont", "m2002_x24.jpg", y_ctr=0.55)            # la gris entera
    bg_contenida("m2002_canales", "m2002_x23.jpg", y_ctr=0.60)              # detalle del cabecero, bajado para dejar aire arriba
    bg_pleno("m2002_cuarto_ventana", "m2002_x20.jpg", scrim=(0.66, 0.80, 0.40))
    bg_pleno("m2002_cuarto_plantas", "m2002_x17.jpg", scrim=(0.78, 0.50))
    bg_pleno("m2002_arena_frente", "m2002_x16.jpg", zoom=1.2, cx=0.5, cy=0.54)
    bg_contenida("m2002_cuarto_cuadros", "m2002_x19.jpg", y_ctr=0.58)       # cuarto con cuadros, bajado para dejar la pared limpia arriba


def v5():
    s_arena = ancho_a_size("TONO ARENA", ANTON, 800)
    # s1 · precio primero (clon de m3_hook)
    guardar(lineas([texto("cama King desde", DANCE, 560, NOGAL), texto("$109.99", ANTON, 860, TINTA),
                    etiqueta("+ ITBMS · TONO ARENA Y GRIS", 800, color=TINTA, track=9)], gap=0.16), "m5_hook")
    # s2 · arena
    guardar(lineas([anton_size("TONO ARENA", s_arena, TINTA), texto("cabecero con canales", PLAY_B, 700, NOGAL)], gap=0.18), "m5_arena")
    # s3 · canales (detalle)
    guardar(lineas([texto("CANALES", ANTON, 620, TINTA), texto("que le dan carácter al cuarto", PLAY_B, 780, NOGAL)], gap=0.18), "m5_canales")
    # s4 · gris
    guardar(lineas([texto("GRIS", ANTON, 440, TINTA), texto("con mucho estilo", PLAY_B, 560, NOGAL)], gap=0.18), "m5_gris")
    # s6 · cierre de colores (arena o gris)
    guardar(texto("TONO ARENA", ANTON, 860, TINTA), "m5_s6_arena")
    guardar(anton_size("GRIS", ancho_a_size("TONO ARENA", ANTON, 860) * 1.0, TINTA), "m5_s6_gris")
    guardar(etiqueta("$109.99 + ITBMS", 560, color=TINTA, track=8), "m5_etq")


def v6():
    s_arena = ancho_a_size("TONO ARENA", ANTON, 800)
    guardar(lineas([texto("así luce tu nueva cama", DANCE, 780, BLANCO_C), texto("KING", ANTON, 560, BLANCO_C),
                    texto("en tono arena y en gris", PLAY, 700, BLANCO_C)], gap=0.11), "m6_f1")
    guardar(anton_size("TONO ARENA", s_arena, TINTA), "m6_arena")
    s_cab = ancho_a_size("CON CANALES", ANTON, 820)
    guardar(lineas([anton_size("CABECERO", s_cab, TINTA), anton_size("CON CANALES", s_cab, TINTA)], gap=0.10), "m6_canales")
    guardar(anton_size("GRIS", s_arena * 1.0, TINTA), "m6_gris")
    guardar(texto("desde", DANCE, 260, ORO), "m6_desde")
    guardar(texto("$109.99", ANTON, 860, BLANCO_C), "m6_precio")
    guardar(lineas([texto("PARA TU CUARTO", ANTON, 860, TINTA), texto("esta Navidad", DANCE, 400, NOGAL)], gap=0.14), "m6_cuarto")


def hola():
    """Primer impacto con la cama (pedido de la dueña): la cama de fondo y el precio entra con la voz."""
    bg_contenida("m2002_arena_cont_b", "m2002_main.jpg", y_ctr=0.62)        # arena entera, bajada: aire arriba para el precio
    guardar(texto("cama King desde", DANCE, 560, TINTA), "m5_h_a")
    guardar(texto("$109.99", ANTON, 760, TINTA), "m5_h_b")
    guardar(etiqueta("+ ITBMS · TONO ARENA Y GRIS", 640, color=TINTA, track=9), "m5_h_c")
    guardar(texto("desde", DANCE, 300, TINTA), "m6_h_a")
    guardar(etiqueta("+ ITBMS", 300, color=TINTA, track=9), "m6_h_c")
    print("2002 hola ok")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "hola":
        hola()
    else:
        fondos()
        v5()
        v6()
        print("2002 ok")
