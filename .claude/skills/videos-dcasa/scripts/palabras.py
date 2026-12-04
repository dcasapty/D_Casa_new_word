#!/usr/bin/env python3
"""Tiempos REALES de cada palabra de una locución (reconocimiento de voz local con Vosk, gratis y sin enviar nada fuera).

Uso:  python palabras.py locucion.wav carpeta_del_modelo
      (convierte antes:  ffmpeg -i locucion.mp3 -ac 1 -ar 16000 locucion.wav)

Instalación (una vez, en un entorno aparte):
  python3 -m venv ~/.cache/vosk && ~/.cache/vosk/bin/pip install vosk
  curl -O https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip && unzip vosk-model-small-es-0.42.zip

Para qué: comprobar que la escena cambia JUSTO cuando se dice la palabra (los tiempos que da el calendario llegan a ir
0,1 s tarde, y a veces mucho más si hay cifras). Compara con tiempos_locucion del calendario.
"""
import json, sys, wave
from vosk import KaldiRecognizer, Model, SetLogLevel

SetLogLevel(-1)
w = wave.open(sys.argv[1])
assert w.getframerate() == 16000 and w.getnchannels() == 1, "convierte a wav mono de 16 kHz"
r = KaldiRecognizer(Model(sys.argv[2]), 16000)
r.SetWords(True)
res = []
while True:
    d = w.readframes(4000)
    if not d:
        break
    if r.AcceptWaveform(d):
        res.append(json.loads(r.Result()))
res.append(json.loads(r.FinalResult()))
for x in res:
    for p in x.get("result", []):
        print(f'{p["start"]:6.2f}-{p["end"]:6.2f}  {p["word"]}')
