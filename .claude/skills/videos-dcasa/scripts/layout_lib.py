# Ayudas para ubicar capas en un video de D'CASA (lienzo 1080x1920, centro en fracciones del cuadro).
# L(...)  una imagen en su lugar     LP(P, asset)  una imagen de una pila     BG(...)  el fondo de la escena
# pila(...) apila piezas desde un y inicial (px) y devuelve dónde va cada una (evita que se encimen).
import os
from PIL import Image
TRABAJO = os.environ.get("DCASA_VIDEO_TRABAJO") or os.path.join(os.getcwd(), "trabajo_video")
A = TRABAJO + "/assets/"
W, H = 1080, 1920


def tam_png(nombre):
    if nombre.startswith("foto:"):
        return (W, H)
    ext = ".jpg" if os.path.exists(A + nombre + ".jpg") else ".png"
    im = Image.open(A + nombre + ext)
    return im.size


def L(asset, cx, cy, entra=0, anim="aparece", bucle="ninguno", s=None, ancho=None, sale=None):
    """Una imagen en su lugar exacto (centro cx,cy en fracción del cuadro). entra: palabra n (o s=segundos)."""
    w, h = tam_png(asset)
    if ancho:
        h = int(h * ancho / w)
        w = ancho
    return dict(k="img", asset=asset, cx=cx, cy=cy, w=w, h=h, entra=entra, s=s, anim=anim, bucle=bucle, sale=sale)


def BG(asset, mov="acercar", oscurecer=0.0):
    return dict(k="bg", asset=asset, mov=mov, oscurecer=oscurecer)


def VID(asset, desde=0.0, hasta=None):
    """Un clip de video a sangre (ya armado en 1080x1920: fondo + celular + grabación de pantalla). hasta: segundo del clip donde termina."""
    return dict(k="vid", asset=asset, desde=desde, hasta=hasta)


def D(cx, cy, w, h, formas, entra=0, s=None):
    """Dibujo de líneas sobre una caja de w×h px centrada en cx,cy."""
    return dict(k="dib", cx=cx, cy=cy, w=w, h=h, formas=formas, entra=entra, s=s)


INK = "#15192B"
NOG = "#8A5C30"
CRE = "#FBF6EE"
ORO = "#D6AA60"



def pila(items, y0, gap=20):
    """items: [(asset, ancho|None, gap_antes|None)]. Devuelve {asset: (cy_frac, ancho_px, alto_px)} apilados desde y0 (px)."""
    y = y0
    out = {}
    for asset, ancho, g in items:
        w, h = tam_png(asset)
        if ancho:
            h = int(h * ancho / w)
            w = ancho
        y += (g if g is not None else gap) if out else 0
        out[asset] = ((y + h / 2) / H, w, h)
        y += h
    return out


def LP(P, asset, cx=0.5, **kw):
    cy, w, h = P[asset]
    return L(asset, cx, cy, ancho=w, **kw)
