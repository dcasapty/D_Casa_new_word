#!/usr/bin/env python3
"""Saca los ids de la galería de los enlaces de subida (el id viene dentro del enlace).

Uso:  python ids_de_enlaces.py enlaces1.txt [enlaces2.txt ...] > ids_<video>.json
      (cada línea de los archivos:  nombre_de_pieza  enlace_de_subida; el mismo formato de subir.sh)
Si una pieza se subió dos veces, vale la última. Mezcla con galeria_ids.json las piezas comunes que reutilices.
"""
import base64, json, sys

ids = {}
for f in sys.argv[1:]:
    for linea in open(f):
        if not linea.strip():
            continue
        nombre, url = linea.split()
        tok = url.rsplit("/", 1)[1].split(".")[0]
        tok += "=" * (-len(tok) % 4)
        ids[nombre] = json.loads(base64.urlsafe_b64decode(tok))["id"]
print(json.dumps(ids, indent=1, ensure_ascii=False))
