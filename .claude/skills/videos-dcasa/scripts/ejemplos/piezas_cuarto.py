import sys, os
os.environ["DCASA_VIDEO_TRABAJO"] = os.getcwd()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from build_assets import *
from PIL import Image, ImageDraw
OSC = (96, 60, 28)

def pildora(lineas_txt, ancho, fondo=(251, 246, 238), alfa=230, color=TINTA):
    ims = [texto(t, OSWALD, w, color, track=3, wght=w2) for (t, w, w2) in lineas_txt]
    inner = lineas(ims, gap=0.35)
    px, py = 34, 22
    W_, H_ = inner.width + 2 * px, inner.height + 2 * py
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, W_ - 1, H_ - 1), radius=min(28, H_ // 2), fill=fondo + (alfa,))
    img.alpha_composite(inner, (px, py))
    return img

def nota(nombre_cama):
    return pildora([(nombre_cama.upper(), 520, 600), ("IMAGEN ILUSTRATIVA GENERADA CON IA", 600, 400)], 0)

P = {
 "k1a": lineas([texto("¿Y SI NO TE QUEDA?", ANTON, 780, TINTA), texto("¿y si no combina con tu cuarto?", PLAY_B, 640, OSC)], gap=0.12),
 "k1b": lineas([texto("ahora lo ves", DANCE, 440, NOGAL), texto("ANTES DE COMPRAR", ANTON, 820, TINTA)], gap=0.06),
 "n6877": nota("Cama King Beige 6877"),
 "kp1": lineas([texto("PREVISUALIZA TU CUARTO", ANTON, 860, TINTA), texto("nuevo en dcasapty.com", DANCE, 520, NOGAL)], gap=0.1),
 "kp2": etiqueta("ELIGE  ·  TOMA LA FOTO  ·  MIRA", 760, color=TINTA, track=6, wght=600),
 "k2a": lineas([texto("¿TU CAMA", ANTON, 520, TINTA), texto("YA ESTÁ VIEJA?", ANTON, 760, TINTA)], gap=0.06),
 "k2b": lineas([texto("mira", DANCE, 260, NOGAL), texto("EL CAMBIO", ANTON, 640, TINTA)], gap=0.02),
 "n2002g": nota("Cama King color gris"),
 "k3a": texto("¿la quieres en otro color?", PLAY_B, 700, OSC),
 "k3b": lineas([texto("PRUEBA OTRA CAMA", ANTON, 800, TINTA), texto("sin salir de casa", DANCE, 480, NOGAL)], gap=0.08),
 "n2002a": nota("Cama King tono arena"),
 "k4": lineas([texto("y para el cuarto de", PLAY_B, 600, OSC), texto("LOS MUCHACHOS", ANTON, 760, TINTA), texto("también", DANCE, 340, NOGAL)], gap=0.08),
 "n6220": nota("Cama Full rosada 6220"),
 "k5a": lineas([texto("TU FOTO ES", ANTON, 520, TINTA), texto("solo para esto", DANCE, 440, NOGAL)], gap=0.02),
 "k5b": lineas([texto("y se borra a las", PLAY_B, 440, OSC), texto("24 HORAS", ANTON, 420, NOGAL)], gap=0.06),
 "k6a": texto("¿DUDAS CON LAS MEDIDAS?", ANTON, 860, TINTA),
 "k6b": lineas([texto("Andrés te responde", PLAY_B, 620, OSC), texto("a cualquier hora", DANCE, 520, NOGAL)], gap=0.1),
 "k6c": cta_pildora(),
 "k6d": lineas([texto("AQUÍ ESTAMOS", ANTON, 700, TINTA), texto("para ti", DANCE, 360, NOGAL)], gap=0.04),
 "kc": lineas([texto("pruébalo gratis en", DANCE, 600, NOGAL), texto("DCASAPTY.COM", ANTON, 700, TINTA),
               etiqueta("MENÚ  ›  PREVISUALIZA TU CUARTO", 640, color=TINTA, track=4, wght=500)], gap=0.22),
}
for k, im in P.items():
    guardar(im, k)
    print(k, im.size)
