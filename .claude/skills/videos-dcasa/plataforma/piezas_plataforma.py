# Piezas de los videos de la plataforma (A: el sitio web, B: los puntos) con las letras y colores de la dueña.
# Cada pieza = un kicker a mano (Dancing) + un título (Anton) apilados; tema «c» = fondo crema, «k» = fondo tinta.
import os, sys
HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, HOME)
os.environ.setdefault("DCASA_VIDEO_TRABAJO", os.path.join(os.path.dirname(os.path.abspath(__file__)), "video"))
from build_assets import *   # noqa: F401,F403  (font, render, lineas, guardar, cta_pildora, colores…)

MAXW = 930
TEMAS = {"c": dict(titulo=TINTA, kicker=NOGAL, texto=TINTA), "k": dict(titulo=BLANCO_C, kicker=ORO, texto=BLANCO_C)}


def ajustar(img, maxw=MAXW):
    if img.width <= maxw:
        return img
    k = maxw / img.width
    return img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)


def kicker(txt, t, size=66):
    return ajustar(render(txt, DANCE, size, TEMAS[t]["kicker"]))


def titulo(txt, t, size=112):
    return ajustar(render(txt, ANTON, size, TEMAS[t]["titulo"], track=2))


def texto_it(txt, t, size=52):
    return ajustar(render(txt, PLAY, size, TEMAS[t]["texto"]))


def etiq(txt, t, size=40, track=10):
    return ajustar(render(txt, OSWALD, size, TEMAS[t]["kicker"], track=track, wght=500))


def pieza(nombre, items, t, gap=0.06):
    img = lineas(items, gap=gap)
    guardar(img, nombre)
    print(f"{nombre:22s} {img.width}x{img.height}")


def par(nombre, k, tit, t, tsize=112, ksize=66):
    """kicker a mano + título Anton."""
    pieza(nombre, [kicker(k, t, ksize), titulo(tit, t, tsize)], t)


def main():
    # ---- VIDEO A: el sitio web (temas por escena: w1 c, w2 k, w3 c, w4 k, w5 c, w6 k, w7 c, w8 c) ----
    pieza("a1_hook", [titulo("¿TU CASA EN", "c", 112), titulo("TU CELULAR?", "c", 112)], "c", gap=0.04)
    par("a1_url", "entra a", "DCASAPTY.COM", "c", 118, 70)
    par("a2_tit", "explora el", "CATÁLOGO COMPLETO", "k", 104)
    pieza("a2_sub1", [etiq("CAMAS · SALAS", "k", 46, 10), etiq("COLCHONES · ZAPATERAS", "k", 46, 10)], "k", gap=0.35)
    pieza("a2_sub2", [kicker("y agrega al carrito", "k", 62), texto_it("lo que te guste", "k", 60)], "k", gap=0.12)
    pieza("a3_k1", [kicker("¿no sabes", "c", 84), kicker("por dónde empezar?", "c", 84)], "c", gap=0.0)
    par("a3_tit", "chatea con", "ANDRÉS", "c", 150, 74)
    pieza("a3_sub", [kicker("te guía, te sugiere", "c", 66), kicker("y te ayuda a comprar", "c", 66)], "c", gap=0.0)
    pieza("a3_hora", [etiq("A CUALQUIER HORA", "c", 54, 12)], "c")
    par("a4_t1", "con tu celular", "CREA TU CUENTA", "k", 112)
    par("a4_t2", "guarda", "TUS DIRECCIONES", "k", 112)
    par("a4_t3", "y calcula", "TU ENVÍO", "k", 128)
    par("a5_t1", "paga con", "TARJETA", "c", 128)
    par("a5_t2", "o con", "YAPPY", "c", 128)
    par("a5_t3", "o paga y retira", "EN LA TIENDA", "c", 120)
    par("a6_t1", "cada compra te da", "PUNTOS", "k", 130)
    par("a6_t2", "que canjeas por", "PREMIOS", "k", 130)
    par("a6_t3", "y las misiones", "TE DAN MÁS", "k", 124)
    par("a7_t1", "estamos conectados", "PARA DARTE SOPORTE", "c", 100)
    par("a7_t2", "nuestra página", "TAMBIÉN ES TU CASA", "c", 100)

    # ---- VIDEO B: los puntos (p1 c, p2 k, p3 c, p4 k, p5 c, p6 k, p7 c, p8 c) ----
    pieza("b1_dolar", [kicker("cada dólar que pagas", "c", 74), titulo("$1", "c", 190)], "c", gap=0.02)
    pieza("b1_punto", [kicker("cada dólar que pagas", "c", 74), titulo("$1 = 1 PUNTO", "c", 120)], "c", gap=0.04)
    par("b2_t1", "te haces socio", "CON TU CELULAR", "k", 120)
    par("b2_t2", "te haces socio", "Y UN PIN DE 6 NÚMEROS", "k", 100)
    par("b3_t1", "cada compra que pagas", "SUMA PUNTOS", "c", 128)
    pieza("b3_sub", [kicker("y ahí los ves,", "c", 70), kicker("en tu cuenta", "c", 70)], "c", gap=0.0)
    par("b4_t1", "las misiones te dan", "PUNTOS EXTRA", "k", 124)
    par("b4_t2", "misión", "COMPLETA TUS DATOS", "k", 100)
    par("b4_t3", "misión", "DEJA TU RESEÑA", "k", 110)
    par("b5_t1", "se canjean por", "DESCUENTOS", "c", 128)
    pieza("b5_t2", [kicker("con quinientos puntos", "c", 66), titulo("500 PUNTOS = $5", "c", 112)], "c", gap=0.04)
    par("b5_t3", "o por productos, como", "DOS ALMOHADAS", "c", 112)
    par("b6_t1", "pides tu", "PREMIO", "k", 140)
    par("b6_t2", "tu código dura", "72 HORAS", "k", 140)
    par("b6_t3", "o úsalo directo en", "TU CARRITO", "k", 124)
    par("b7_t1", "todo lo ves en", "TU CUENTA", "c", 140)
    pieza("b7_sub", [etiq("SALDO · COMPRAS · PREMIOS", "c", 46, 9)], "c")

    # ---- Cierres de los dos videos ----
    logo = Image.open(HOME + "/kit/logo_transparente.png").convert("RGBA")
    k = 560 / logo.width
    guardar(logo.resize((560, int(logo.height * k)), Image.LANCZOS), "p_logo")
    par("a8_web", "visítanos en", "DCASAPTY.COM", "c", 130, 76)
    par("b8_web", "hazte socio en", "DCASAPTY.COM", "c", 130, 76)
    guardar(cta_pildora(), "p_cta")
    pieza("p_escribenos", [etiq("ESCRÍBENOS POR WHATSAPP", "c", 44, 9)], "c")
    # capas comunes con movimiento suave (las de siempre de la marca; ya están en la galería)
    print("piezas listas en", OUT)


if __name__ == "__main__":
    main()
