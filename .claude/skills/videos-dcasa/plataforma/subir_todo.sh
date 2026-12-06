#!/bin/bash
# subir_todo.sh enlaces.txt : sube piezas (assets/<n>.png|jpg) y clips (clips/<n sin 'clip_'>.mp4) con sus enlaces
cd "$(dirname "$0")"
while read -r nombre url; do
  [ -z "$nombre" ] && continue
  case "$nombre" in
    clip_*) f="clips/${nombre#clip_}.mp4" ;;
    *) f="assets/$nombre.png"; [ -f "$f" ] || f="assets/$nombre.jpg" ;;
  esac
  ( r=$(curl -sS -m 120 -T "$f" "$url" 2>&1); echo "$nombre -> ${r:0:120}" ) &
done < "$1"
wait
