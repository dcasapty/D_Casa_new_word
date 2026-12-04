#!/bin/bash
# uso: subir.sh archivo_de_enlaces
cd "$(dirname "$0")"
while read -r nombre url; do
  [ -z "$nombre" ] && continue
  f="assets/$nombre.png"; [ -f "$f" ] || f="assets/$nombre.jpg"
  ( r=$(curl -sS -m 90 -T "$f" "$url" 2>&1); echo "$nombre -> $r" ) &
done < "$1"
wait
