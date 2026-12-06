# Video de gracias del evento del 5 de diciembre (tomas reales: Papá Noel y los juegos artificiales).
# Textos en crema/dorado sobre las tomas oscuras (tema k) y en tinta/nogal sobre el cierre crema (tema c).
import os, sys
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # scripts/
sys.path.insert(0, SK)
os.environ.setdefault("DCASA_VIDEO_TRABAJO", os.path.join(os.getcwd(), "trabajo_video"))
from build_assets import *   # noqa: F401,F403

MAXW = 930
TEMAS = {"c": dict(titulo=TINTA, kicker=NOGAL), "k": dict(titulo=BLANCO_C, kicker=ORO)}


def ajustar(img, maxw=MAXW):
    if img.width <= maxw:
        return img
    k = maxw / img.width
    return img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)


def kicker(txt, t, size=66):
    return ajustar(render(txt, DANCE, size, TEMAS[t]["kicker"]))


def titulo(txt, t, size=112):
    return ajustar(render(txt, ANTON, size, TEMAS[t]["titulo"], track=2))


def con_sombra(img, blur=14, alpha=0.62, dy=5, pad=44):
    """Sombra suave y discreta debajo de las letras para que se lean sobre luces y humo (solo en las tomas oscuras)."""
    base = Image.new("RGBA", (img.width + 2 * pad, img.height + 2 * pad), (0, 0, 0, 0))
    base.alpha_composite(img, (pad, pad))
    sh = sombra_suave(base.getchannel("A"), blur=blur, alpha=alpha, dy=dy)
    sh.alpha_composite(base)
    return sh


def pieza(nombre, items, gap=0.06, sombra=False):
    img = lineas(items, gap=gap)
    if sombra:
        img = con_sombra(img)
    guardar(img, nombre)
    print(f"{nombre:14s} {img.width}x{img.height}")


# 1. «Gracias por compartir con nosotros estos momentos.»
pieza("g1_gracias", [titulo("GRACIAS", "k", 200), kicker("por compartir estos momentos", "k", 84)], gap=0.0, sombra=True)
# 2. «Papá Noel recibió a todos con los brazos abiertos,»
pieza("g2_noel", [kicker("Papá Noel", "k", 120), titulo("BRAZOS ABIERTOS", "k", 120)], gap=0.0, sombra=True)
# 3. «bajo un cielo lleno de luces y de juegos artificiales,»
pieza("g3_cielo", [kicker("bajo un cielo lleno de luces", "k", 78), titulo("JUEGOS ARTIFICIALES", "k", 104)], gap=0.02, sombra=True)
# 4. «frente a nuestra casa, que se vistió de Navidad.»
pieza("g4_casa", [kicker("nuestra casa", "k", 110), titulo("VESTIDA DE NAVIDAD", "k", 112)], gap=0.16, sombra=True)
# 5. «Gracias por cada sonrisa y por ser parte de la familia de casa.»
pieza("g5_familia", [kicker("por ser parte de la", "k", 96), titulo("FAMILIA D'CASA", "k", 150)], gap=0.0, sombra=True)
# 6. cierre: «De casa es tu casa. Escríbenos por WhatsApp, o visítanos en de casa pitiguay punto com.»
pieza("g6_tucasa", [kicker("D'CASA es tu casa", "c", 124)], gap=0.0)
pieza("g6_web", [kicker("o visítanos en", "c", 76), titulo("DCASAPTY.COM", "c", 130)], gap=0.04)

# Tamaños de las piezas que ya están en la galería (sirven para apilar el cierre; no se suben)
for nombre, w, h in [("logo", 844, 359), ("cierre_escribenos", 636, 59), ("cierre_cta", 757, 153)]:
    Image.new("RGBA", (w, h), (0, 0, 0, 0)).save(f"{OUT}/{nombre}.png")
print("listo", OUT)
