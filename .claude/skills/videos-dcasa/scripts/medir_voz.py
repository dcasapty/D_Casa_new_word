#!/usr/bin/env python3
"""¿La voz del video quedó entera? Compara la locución original con el audio del mp4 renderizado.

Uso:  python medir_voz.py locucion.mp3 video.mp4
Requiere ffmpeg y numpy.

Cómo funciona: parte la locución en trozos de voz (entre silencios), busca dónde suena cada trozo dentro del audio del
video (por la forma de su volumen) y dice el desfase. Si el motor no metió ningún silencio, TODOS los trozos caen con
desfase 0.00 s. Un desfase que cambia de un trozo al siguiente (+0.50, +0.70…) es un silencio metido en medio de la
narración: eso es lo que la dueña oye como «se corta la voz».

Salida: una línea por trozo y el veredicto (código de salida 0 = voz entera, 1 = hay cortes).
"""
import os, subprocess, sys, tempfile, wave
import numpy as np


def a_wav(entrada, salida):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", entrada, "-ac", "1", "-ar", "16000", salida], check=True)


def cargar(p):
    w = wave.open(p)
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return x, w.getframerate()


def envolvente(x, sr, hop=0.01):
    h = int(sr * hop)
    n = len(x) // h
    return 20 * np.log10(np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1) + 1e-12) + 1e-9)


def trozos(el, umbral=-45):
    act = el > umbral
    n, i, out = len(act), 0, []
    while i < n:
        if act[i]:
            j = i
            while j < n and (act[j] or (j + 12 < n and act[j: j + 12].any())):
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return [(a, b) for a, b in out if b - a > 15]


def norm(v):
    v = v - v.mean()
    return v / (v.std() + 1e-9)


def main(loc, vid):
    with tempfile.TemporaryDirectory() as t:
        a_wav(loc, t + "/loc.wav")
        a_wav(vid, t + "/vid.wav")
        xl, sr = cargar(t + "/loc.wav")
        xv, _ = cargar(t + "/vid.wav")
    el, ev = envolvente(xl, sr), envolvente(xv, sr)
    desf, malos, previo = [], 0, 0.0
    for a, b in trozos(el):
        seg = norm(np.clip(el[a:b], -60, 0))
        mejor = None
        for lag in range(max(0, a - 50), min(len(ev) - (b - a), a + 600)):
            c = (seg * norm(np.clip(ev[lag: lag + (b - a)], -60, 0))).mean()
            if mejor is None or c > mejor[0]:
                mejor = (c, lag)
        if mejor is None:
            continue
        d = (mejor[1] - a) / 100
        desf.append(d)
        raro = abs(d - previo) > 0.04      # el desfase cambió: se metió un silencio justo antes de este trozo
        previo = d
        malos += raro
        print(f"voz {a/100:6.2f}-{b/100:6.2f} s -> video {mejor[1]/100:6.2f} s   correlación {mejor[0]:.2f}   desfase {d:+.2f} s"
              + ("   <-- SILENCIO METIDO ANTES DE ESTE TROZO" if raro else ""))
    if malos:
        print(f"\nHAY CORTES: se metieron silencios en {malos} punto(s) de la narración. Pon pausa = 0 en las escenas (menos la última) y vuelve a renderizar.")
        sys.exit(1)
    print("\nVOZ ENTERA: todos los trozos caen con desfase 0.00 s.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(2)
    main(sys.argv[1], sys.argv[2])
