#!/bin/bash
# Sube a la galería las piezas de $DCASA_VIDEO_TRABAJO/assets con los enlaces que dio subir_a_galeria.
# uso:  DCASA_VIDEO_TRABAJO=<carpeta> ./subir.sh enlaces.txt      (cada línea:  nombre_de_pieza  enlace_de_subida)
# Cada enlace vale 15 minutos y una sola vez. Imprime la respuesta de cada subida (debe decir "ok":true y el tamaño).
T="${DCASA_VIDEO_TRABAJO:-$PWD/trabajo_video}"
while read -r nombre url; do
  [ -z "$nombre" ] && continue
  f="$T/assets/$nombre.png"; [ -f "$f" ] || f="$T/assets/$nombre.jpg"
  ( r=$(curl -sS -m 90 -T "$f" "$url" 2>&1); echo "$nombre -> ${r:0:170}" ) &
done < "$1"
wait
