#!/usr/bin/env python3
"""Vista previa local de un video de D'CASA, cuadro por cuadro, con la zona segura marcada.

Uso:  python preview.py <archivo_layout.py> <VARIABLE_DEL_VIDEO> [salida_dir]
      p. ej.  python preview.py ejemplos/layout_6220.py V3

Compone el estado FINAL de cada escena (fondo + capas) tal como las pone el motor y dibuja en rojo la zona segura
(donde NO tapan los botones de Instagram/Facebook/TikTok). Escribe hoja_<VAR>.jpg (todas las escenas en una hoja) y
prev_<VAR>_<escena>.jpg (cada una a tamaño completo) en <TRABAJO>/preview. Imprime el contraste del texto contra el fondo.
Mira SIEMPRE la hoja antes de subir nada: aquí se ven los textos encimados, el precio sobre la cabecera, lo que se sale.
"""
import importlib.util, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from layout_lib import W, H, A, TRABAJO

SEG_X = (0.055, 0.91)     # zona segura horizontal (fracción del ancho)
SEG_Y = (0.135, 0.78)     # zona segura vertical: arriba la barra de la red, abajo descripción y botones


def abrir(nombre):
    ext = ".jpg" if os.path.exists(A + nombre + ".jpg") else ".png"
    return Image.open(A + nombre + ext).convert("RGBA")


def lum(rgb):
    c = rgb / 255.0
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def componer(sc, seguro=True):
    base = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    for c in sc["capas"]:
        if c["k"] == "bg":
            im = abrir(c["asset"]).resize((W, H))
            if c["oscurecer"]:
                im = Image.alpha_composite(im, Image.new("RGBA", (W, H), (0, 0, 0, int(255 * c["oscurecer"]))))
            base = im
        elif c["k"] == "img":
            im = abrir(c["asset"])
            if (im.width, im.height) != (c["w"], c["h"]):
                im = im.resize((c["w"], c["h"]), Image.LANCZOS)
            base.alpha_composite(im, (int(c["cx"] * W - c["w"] / 2), int(c["cy"] * H - c["h"] / 2)))
    if seguro:
        ImageDraw.Draw(base).rectangle((SEG_X[0] * W, SEG_Y[0] * H, SEG_X[1] * W, SEG_Y[1] * H), outline=(255, 0, 90, 255), width=3)
    return base.convert("RGB")


def contraste(sc):
    """Contraste (WCAG) de cada pieza de texto contra lo que tiene debajo. Menos de 4.5 = revisar (3 si es letra enorme)."""
    base = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    out = []
    for c in sc["capas"]:
        if c["k"] == "bg":
            im = abrir(c["asset"]).resize((W, H))
            if c["oscurecer"]:
                im = Image.alpha_composite(im, Image.new("RGBA", (W, H), (0, 0, 0, int(255 * c["oscurecer"]))))
            base = im
        elif c["k"] == "img":
            pieza = abrir(c["asset"])
            if (pieza.width, pieza.height) != (c["w"], c["h"]):
                pieza = pieza.resize((c["w"], c["h"]), Image.LANCZOS)
            x0, y0 = int(c["cx"] * W - c["w"] / 2), int(c["cy"] * H - c["h"] / 2)
            a = np.asarray(pieza)
            if a.shape[2] < 4 or a[..., 3].max() == 0 or c["w"] > 0.95 * W and c["h"] > 0.95 * H:
                if a.shape[2] == 4:
                    base.alpha_composite(pieza, (x0, y0))
                continue      # fondos, bokeh y chispas de pantalla completa no son texto
            if c["asset"].split("_")[0] in ("logo", "guirnalda"):
                base.alpha_composite(pieza, (x0, y0))
                continue      # el logo y la guirnalda son arte de marca, no texto
            mask = a[..., 3] > 200
            if mask.sum() < 50:
                continue
            fondo = np.asarray(base.convert("RGB").crop((max(x0, 0), max(y0, 0), min(x0 + c["w"], W), min(y0 + c["h"], H)))).astype(np.float32)
            m = mask[: fondo.shape[0], : fondo.shape[1]]
            if m.sum() < 50:
                continue
            tinta = a[..., :3][: fondo.shape[0], : fondo.shape[1]][m].mean(0)
            lt = float(lum(tinta))
            lf = lum(fondo[~m]) if (~m).any() else lum(fondo)
            lf_med = float(np.median(lf))
            peor = float(np.percentile(lf, 95 if lt < lf_med else 5))
            r = lambda lb: (max(lt, lb) + 0.05) / (min(lt, lb) + 0.05)
            out.append((c["asset"], round(r(peor), 1), round(r(lf_med), 1)))
            base.alpha_composite(pieza, (x0, y0))
        else:
            continue
    return out


def cargar(path, var):
    spec = importlib.util.spec_from_file_location("layout_video", path)
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    spec.loader.exec_module(m)
    return getattr(m, var)


def hoja(video, salida_dir, cols=4, esc=0.3):
    os.makedirs(salida_dir, exist_ok=True)
    ims = [componer(s) for s in video["escenas"]]
    tw, th = int(W * esc), int(H * esc)
    rows = math.ceil(len(ims) / cols)
    sheet = Image.new("RGB", (cols * (tw + 10) + 10, rows * (th + 30) + 10), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(ims):
        x, y = 10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 30)
        sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y + 20))
        d.text((x, y + 4), f'{video["escenas"][i]["id"]} · {video["escenas"][i].get("habla", "")[:40]}', fill=(255, 255, 255))
        im.save(f"{salida_dir}/prev_{video['id']}_{video['escenas'][i]['id']}.jpg", quality=88)
    sheet.save(f"{salida_dir}/hoja_{video['id']}.jpg", quality=90)
    return f"{salida_dir}/hoja_{video['id']}.jpg"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    v = cargar(sys.argv[1], sys.argv[2])
    salida = sys.argv[3] if len(sys.argv) > 3 else TRABAJO + "/preview"
    print("hoja:", hoja(v, salida))
    for sc in v["escenas"]:
        for asset, peor, med in contraste(sc):
            marca = "  <-- REVISAR" if peor < 3.0 else ""
            print(f'{sc["id"]:5} {asset:22} contraste peor {peor:5}  mediana {med:5}{marca}')
