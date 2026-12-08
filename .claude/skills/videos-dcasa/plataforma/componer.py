# Arma el clip de cada escena: fondo liso (crema o tinta) + celular (marco plano) + la grabación de pantalla recortada y acelerada.
# Salida: video/clips/<escena>.mp4 (1080x1920, 30 fps). Uso: python componer.py [escena ...]
import os, sys, subprocess, json
from PIL import Image, ImageDraw
S = os.path.dirname(os.path.abspath(__file__))
TOMAS = S + "/tomas/"; OUT = S + "/video/clips/"; TMP = S + "/video/tmp/"
os.makedirs(OUT, exist_ok=True); os.makedirs(TMP, exist_ok=True)

# geometría del celular dentro del lienzo 1080x1920 (la grabación mide 640x918; el marco llega hasta y=1495, dentro de la zona segura)
PX, PY, PW, PH = 204, 540, 672, 964
BEZ = 12
FONDOS = {"c": ("F7EBDD", (30, 33, 48)), "k": ("15192B", (96, 101, 128))}


def marco(tema):
    f = f"{TMP}marco_{tema}.png"
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = FONDOS[tema][1] + (255,)
    d.rounded_rectangle((PX - BEZ, PY - BEZ, PX + PW + BEZ, PY + PH + BEZ), radius=66, fill=col)
    hueco = Image.new("L", img.size, 0)
    ImageDraw.Draw(hueco).rounded_rectangle((PX, PY, PX + PW, PY + PH), radius=54, fill=255)
    a = img.getchannel("A")
    a = Image.composite(Image.new("L", img.size, 0), a, hueco)
    img.putalpha(a)
    img.save(f)
    return f


def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"ffmpeg falló:\n{cmd}\n{r.stderr[-600:]}")


def clip(nombre, tema, total, segs):
    """segs: [(toma, desde_s, hasta_s, velocidad)]; la salida dura la suma de (hasta-desde)/velocidad y se rellena con el último cuadro hasta `total`."""
    partes = []
    for i, (toma, ss, to, vel) in enumerate(segs):
        p = f"{TMP}{nombre}_{i}.mp4"
        sh(f'ffmpeg -y -loglevel error -ss {ss} -t {to - ss} -i {TOMAS}{toma}.mp4 -vf "setpts=PTS/{vel},fps=30,scale={PW}:{PH}:flags=lanczos,format=yuv420p" -an -c:v libx264 -crf 14 -preset fast {p}')
        partes.append(p)
    lista = f"{TMP}{nombre}_lista.txt"
    open(lista, "w").write("".join(f"file '{p}'\n" for p in partes))
    pant = f"{TMP}{nombre}_pantalla.mp4"
    sh(f"ffmpeg -y -loglevel error -f concat -safe 0 -i {lista} -c copy {pant}")
    dur = float(subprocess.run(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {pant}", shell=True, capture_output=True, text=True).stdout)
    relleno = max(0.0, total - dur)
    fondo = FONDOS[tema][0]
    out = f"{OUT}{nombre}.mp4"
    sh(f'ffmpeg -y -loglevel error -f lavfi -i color=c=0x{fondo}:s=1080x1920:r=30 -i {pant} -i {marco(tema)} '
       f'-filter_complex "[1:v]tpad=stop_mode=clone:stop_duration={relleno:.3f}[v];[0:v][v]overlay={PX}:{PY}:shortest=1[a];[a][2:v]overlay=0:0" '
       f'-t {total:.3f} -c:v libx264 -crf 16 -preset medium -pix_fmt yuv420p -movflags +faststart {out}')
    print(f"{nombre}: pantalla {dur:.2f}s + relleno {relleno:.2f}s = {total:.2f}s")
    return out


# (tema, duración de la escena + 0.6, segmentos)
A = {
    "w1": ("c", 6.06, [("T01", 0.2, 5.2, 0.85)]),
    "w2": ("k", 7.02, [("T02", 0.5, 6.5, 1.5), ("T03", 1.2, 4.9, 1.2)]),
    "w3": ("c", 8.61, [("T04", 0.9, 11.5, 1.25)]),
    "w4": ("k", 5.15, [("T06", 1.0, 3.7, 1.25), ("T07", 0.9, 2.9, 1.4), ("T05", 3.2, 5.0, 1.1)]),
    "w5": ("c", 4.32, [("T08", 1.6, 5.4, 0.9)]),
    "w6": ("k", 5.12, [("T10", 1.0, 2.3, 1.0), ("T11", 1.4, 2.7, 1.0), ("T10", 2.3, 4.5, 0.95)]),
    "w7": ("c", 5.68, [("T16", 3.6, 9.2, 1.0)]),
}
B = {
    "p1": ("c", 4.90, [("T10", 0.3, 2.9, 0.7)]),
    "p2": ("k", 4.18, [("T06", 2.4, 6.4, 1.0)]),
    "p3": ("c", 4.32, [("T14", 0.5, 4.9, 1.0)]),
    "p4": ("k", 4.89, [("T10", 2.3, 5.9, 1.0)]),
    "p5": ("c", 7.35, [("T11", 0.6, 6.3, 0.8)]),
    "p6": ("k", 6.32, [("T12", 0.6, 4.0, 1.2), ("T13", 1.4, 5.6, 1.5)]),
    "p7": ("c", 5.16, [("T09", 0.4, 4.1, 0.8)]),
}
TODAS = {**A, **B}

if __name__ == "__main__":
    quienes = sys.argv[1:] or list(TODAS)
    for q in quienes:
        t, total, segs = TODAS[q]
        clip(q, t, total, segs)
