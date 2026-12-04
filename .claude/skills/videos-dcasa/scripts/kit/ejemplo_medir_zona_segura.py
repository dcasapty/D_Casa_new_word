# Mide en el mp4 renderizado que las letras amarillas planas (y la placa de precio) nunca pasen de la zona segura.
# Uso: python3 ejemplo_medir_zona_segura.py video.mp4   (editar ESCENAS con los segundos de cada escena)
import subprocess, sys, numpy as np
W, H = 270, 480
ESCENAS = [("g", 0, 2.6), ("e2", 2.6, 5.2), ("e3", 5.2, 8.0)]   # (id, segundo inicio, segundo fin)
SEGURO_X = (0.055, 0.91)   # 5.5 % a 91 % del ancho
SEGURO_Y = (0.135, 0.76)   # 13.5 % a 76 % del alto
p = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", "fps=10,scale=270:480", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
a = np.frombuffer(p.stdout, dtype=np.uint8).reshape(-1, H, W, 3).astype(int)
y0 = int(0.235 * H)   # debajo del cintillo de marca
for nom, t0, t1 in ESCENAS:
    xs0, xs1, ys0, ys1 = [], [], [], []
    for i in range(int(t0 * 10) + 3, min(int(t1 * 10), len(a))):
        f = a[i]
        m = (f[..., 0] > 235) & (f[..., 1] > 180) & (f[..., 1] < 226) & (f[..., 2] < 70)   # amarillo #FED00F plano
        m[:y0] = False
        ys, xs = np.where(m)
        if len(xs) > 40:
            xs0.append(xs.min() / W); xs1.append(xs.max() / W); ys0.append(ys.min() / H); ys1.append(ys.max() / H)
    if xs0:
        ok = min(xs0) >= SEGURO_X[0] and max(xs1) <= SEGURO_X[1] and min(ys0) >= SEGURO_Y[0] and max(ys1) <= SEGURO_Y[1] + 0.02
        print(f"{nom:8s} x {min(xs0)*100:4.1f}%-{max(xs1)*100:4.1f}%  y {min(ys0)*100:4.1f}%-{max(ys1)*100:4.1f}%  {'OK' if ok else 'REVISAR'}")
