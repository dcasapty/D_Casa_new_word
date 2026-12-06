# Videos con las tomas de la dueña (un clip que ella sube)

Cuando la dueña manda un video suyo («edítame este video agradeciendo…», un evento, la tienda, un producto) y no hay gente hablando a cámara. El Calendario trae la receta `editar-video-grabado`, pero es para personas hablando a cámara (cortes por silencios, persona recortada); para tomas **sin habla** se arma un video animado con la capa `video`, igual que los de la plataforma. Ella lo pidió así el 2026-12-06 («utiliza la skill de diseño de videos de D'CASA»). Ejemplo completo: `scripts/ejemplos/piezas_gracias.py` y `layout_gracias.py` (video «Gracias · Inauguración de la Navidad»).

## Pasos

1. **Mirar el clip antes de escribir nada.** `ffprobe` (duración, 1080×1920) y una hoja de cuadros: `ffmpeg -i clip.mov -vf "fps=1,scale=270:-1,tile=5x4" -frames:v 1 hoja.jpg`. Anotar qué se ve y en qué segundo. **Qué evento fue** se confirma con `ver_calendario` del día (publicaciones e ideas), no se inventa.
2. **El audio original se apaga.** En un evento es ruido de gente, música en vivo y petardos: choca con la voz y con la música. La capa `video` va con `sonido: false` (lo que pone `build_json.py`).
3. **Convertir y subir.** `ffmpeg -i clip.mov -an -vf scale=1080:1920,fps=30 -c:v libx264 -crf 19 -pix_fmt yuv420p -movflags +faststart clip.mp4` (un HEVC de celular puede no gustarle al motor; tope 95 MB). `subir_a_galeria` con `titulo` «toma · …» y `proyecto`, luego `curl -T`.
4. **Una frase por toma, y que cada frase caiga con lo que se ve.** Mirar el clip cada 0,5 s y repartir: «cielo y juegos artificiales» sobre los fuegos, «nuestra casa» sobre el frente de la tienda. La primera versión del 2026-12-06 puso cada frase sobre lo que tocaba en orden de tiempo y dos quedaron cambiadas; se vio en la hoja de cuadros del mp4 final.
5. **Orden de trabajo (la voz primero, los cortes después).** `crear_video` con cortes provisionales → `aprobar_video` → `generar_locucion` → `tiempos_locucion` → `editar_escena` con los `desde`/`hasta` definitivos (cambiar solo `capas` no pide voz nueva) → aprobar otra vez → renderizar. `hasta` = inicio + lo que dura la voz + **0,55 s de cola** (`revisar_video` pide ≥ 0,5 s o dice que el clip se queda quieto). El clip no alarga la escena: manda la voz.
6. **Letras.** Anton en crema (`BLANCO_C`) + Dancing Script dorado, arriba (y ≈ 0,2, zona segura, sin tapar la cara), con una **sombra suave horneada** (`con_sombra` del ejemplo) y `oscurecer: 0.3` en la capa de video. El dorado se pierde sobre los fuegos dorados: por eso la sombra y la separación entre las dos líneas (`gap` 0,16 en «nuestra casa / VESTIDA DE NAVIDAD»).
7. **Cierre de marca** con piezas ya subidas (`logo`, `cierre_escribenos`, `cierre_cta` en `galeria_ids.json`) y piezas nuevas para lo que cambia (`g6_tucasa`, `g6_web`). Para apilarlas, `layout_lib.pila` necesita el tamaño local: se crean PNG vacíos del mismo tamaño en `assets/` (no se suben). Sin horario si el video no habla de visitas.
8. **Transición al cierre: `zoom`, no `cortina`.** La `cortina` pasa un paño **azul de marca a pantalla completa** aunque se le pase otro `color`, y rompe «azul y amarillo solo en el logo».
9. **Música:** de la biblioteca (`musicas`); «fiesta electrónica 30 s» (124 BPM) para un video de ~25 s y tono festivo. Efectos: los automáticos.
10. **Medir el mp4 final** (bajar de `ver_video`): `scripts/medir_voz.py locucion.mp3 video.mp4` («VOZ ENTERA») y una hoja de cuadros (`fps=1`) con la zona de las letras ampliada.

## Publicación: crear una nueva, sin programar

**No ligar el video a una publicación que ya salió.** Antes de `crear_video`/`ligar_video` con un `publicacion_id`, mirar `ver_cola` (sección «SALIERON»): al renderizar, el mp4 queda en los medios de esa publicación aunque ya esté publicada, y no hay herramienta para ver ni devolver el video anterior. El 2026-12-06 el video quedó puesto un rato en «La gran final de la Navidad» (ya publicada ese día a las 7:15 p. m.). Se desligó y se creó una publicación nueva (`crear_publicacion`), pero el video anterior de esa ficha no se pudo recuperar sin saber su id. Por defecto: `crear_publicacion` nueva (fecha de hoy, sin programar) y ligar a esa.

## Costo

Solo la voz (≈ $0.09 por 393 caracteres). La música es de la biblioteca (gratis). Cuando la dueña pide el video completo «con toda la voz», eso cuenta como el pedido; se le dice la cifra al entregar.
