#!/bin/bash
# tira.sh <toma.mp4> <cuadros> : tira horizontal de cuadros repartidos en el tiempo
f=$1; n=${2:-8}; d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $f)
ffmpeg -y -loglevel error -i $f -vf "fps=$n/$d,scale=270:-1,tile=${n}x1" -frames:v 1 ${f%.mp4}_tira.jpg && echo "$f dur=$d"
