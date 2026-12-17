---
name: videos-dcasa
description: Cómo hacer los videos animados (reels 9:16 con voz de Emma) de D'CASA Panamá en el Calendario de Marketing y que salgan como los de la 6220 y la King 6877 (los que la dueña publicó y aprobó) - voz entera sin cortes, la cama grande desde el primer cuadro, letras mezcladas, nada fuera de la zona segura de Instagram/Facebook/TikTok, sin círculos ni marcos alrededor del producto, precio «desde», «costaba / te queda» solo con precio anterior comprobado, música de la biblioteca, cierre con WhatsApp y dcasapty.com. Úsala SIEMPRE que se vaya a crear, rehacer, corregir, renderizar o revisar un video, reel, historia animada o pieza con locución para D'CASA, o cuando la dueña diga «hazme un video», «reel de esta cama», «precio primero», «la rebaja», «se corta la voz», «la narración», «el gancho», aunque no nombre la skill ni el calendario.
---

# Videos de D'CASA

Esta skill junta lo que la dueña pidió y corrigió durante los videos de la King 6877 (V1, V2), la Full 6220 (V3, V4) y la King 2002 (V5, V6). Los de la 6220 y la 6877 los publicó y dijo que quedaron «fabulosos, perfectos». Cada regla de abajo nació de una queja real; el porqué va al lado para que sepas cuándo se puede flexibilizar (casi nunca) y cuándo no.

Estos documentos se leen según la etapa:

| Cuándo | Léelo |
|---|---|
| Antes de diseñar o escribir nada | `references/reglas-de-la-duena.md` (diseño, letras, colores, formas, gancho, precios, tono) |
| Al armar y subir el video | `references/flujo-paso-a-paso.md` (herramientas del Calendario, el guion JSON, trampas del motor) |
| Antes de decir «listo» | `references/medir-calidad.md` (voz, zona segura, contraste, qué mirar) |
| Para escribir el guion | `references/guiones-modelo.md` (estructuras y frases aprobadas, cómo se dicen las cifras) |
| Si el video enseña el sitio web, la cuenta, los puntos o el chat | `references/grabar-la-plataforma.md` (grabar el celular con la plataforma real, usuaria de ejemplo, componer los clips) |
| Carruseles de producto (crema/dorado) o un video «antes y después» con imágenes del calendario | `references/carruseles-y-antes-despues.md` (fotos enteras sin recortes, colores sin jerga, generador de láminas, subida en tanda, la trampa del espejo) |

## Lo que no se negocia (resumen)

1. **La voz sale entera.** `pausa: 0` en todas las escenas menos la última. El motor mete la pausa dentro de la primera palabra de la escena siguiente («E… s la Full», un hueco de 0,5 s a media frase) porque sus tiempos van ~0,1 s tarde. La dueña lo oyó como «la narración se corta» y «el video está bugueado». Se comprueba con `scripts/medir_voz.py` sobre el mp4 renderizado, no a ojo.
2. **Primer cuadro = la cama.** Si el video dice «cama desde $X» o «esta cama», la cama es el fondo desde el segundo 0 (foto grande, no recuadro) y el precio entra arriba cuando la voz lo dice. Un fondo crema con el precio no vale: ahí no hay producto que vender.
3. **Nada de formas alrededor del producto** (círculos, arcos, triángulos, hexágonos, marcos). No le gustan y lo dijo varias veces. Solo si ella lo pide puntualmente; como mucho una forma en un solo cuadro. Para dar profundidad se usan fotos grandes con su fondo desenfocado, líneas finas, parallax de chispas/bokeh, cámara que se mueve y transiciones.
4. **El producto nunca se ve chico.** Se usa la foto entera a lo ancho (`contener` sobre su propio fondo borroso) o a pantalla completa. Si la foto es un recuadro pequeño en medio de un fondo, está mal.
5. **Ninguna escena dura menos de 1 s** (se comprueba con `tiempos_locucion` antes de renderizar; si pasa, se unen dos escenas: mientras el texto total sea el mismo, la voz se reutiliza).
6. **Todo dentro de la zona segura** (x 5,5 %–91 %, y 13,5 %–78 % del lienzo 1080×1920) y sin textos encimados. Se ve en la vista previa (`scripts/preview.py`) antes de subir nada.
7. **Azul y amarillo solo en el logo**, y el logo es el PNG transparente del kit (nunca dentro de una caja blanca; más pequeño en el cierre). El resto: crema/beige, tinta casi negra, nogal, dorado suave.
8. **Letras mezcladas con función fija:** Anton (títulos, mayúsculas), Dancing Script (acentos a mano), Playfair Display Italic (descripciones), Oswald (etiquetas con espacio), Inter (cuerpo). Un solo tipo de letra en todo el video se ve plano y fue una queja directa.
9. **Sin susurro.** La voz es Emma con `[cálido y claro]`, `[cálido]` o `[firme]`. Los `[susurrando…]` se pierden bajo la música y la dueña lo pidió expresamente.
10. **No inventar contenido.** Ni precios, ni «últimas unidades», ni «envío gratis», ni cuotas, ni que un color tiene un detalle que no se comprobó. «Costaba $Y» solo con un precio anterior comprobado (ventas anteriores a la rebaja en el sistema, o el precio que la dueña/los jefes dicen). Todo número sale del ERP (`buscar_productos`, `ver_producto`). Si falta el dato, se pregunta.
11. **Se deja en el calendario, sin programar ni publicar.** La dueña programa ella. Nunca `programar_publicacion` ni publicar sin que lo pida.
12. **Voz = dinero.** `generar_locucion` cuesta unos $0.06–0.12; la primera llamada solo da la cifra. Se confirma con la dueña (o con su aprobación general de la serie, si la dio y sigue vigente) y se cuenta el gasto al final.
13. **Foto entera, sin recortes ni encimadas, y colores sin jerga** («color madera», «madera clara», «madera oscura»; nunca «sándalo»). Ver `references/carruseles-y-antes-despues.md`.
14. **El habla se escribe como suena.** La voz no deletrea bien las direcciones, las siglas ni las marcas: «de casa pe te i punto com» salió «dcasapetei» y hubo que pagar otra voz. Se escribe **«de casa pitiguay punto com»** (PTY como se dice en Panamá: pi-ti-guay), **«Yapi»** para Yappy y **«de casa»** para D'CASA; en pantalla va la forma correcta (DCASAPTY.COM, Yappy). La tabla completa está en `references/guiones-modelo.md` («Cómo se dicen las marcas y la dirección web»). Cambiar una palabra del habla = voz nueva (se vuelve a pagar), así que lo raro se escribe fonético desde el primer guion y se agrega a esa tabla cuando la dueña corrija otra.

## Flujo corto

1. **Datos:** `buscar_productos` / `ver_producto` (precio sin ITBMS, existencias, fotos). Precio anterior: ver `flujo-paso-a-paso.md` §Precios.
2. **Fotos:** las buenas del producto (estudio y cuarto); no las del Excel viejo. Con una sola foto se hacen tres fondos: contenida, zoom y a pantalla completa.
3. **Guion:** 20–30 s, 6–7 escenas, gancho con la cama, cifras escritas con palabras, cierre fijo. Modelos en `guiones-modelo.md`.
4. **Piezas y diseño:** texto en PNG transparentes con `scripts/build_assets.py` (`texto`, `lineas`, `etiqueta`, `guardar`) y capas con `scripts/layout_lib.py` (`BG`, `L`, `LP`, `pila`). Ejemplos completos en `scripts/ejemplos/`.
5. **Vista previa:** `scripts/preview.py` → mirar la hoja con la zona segura y el contraste. Corregir hasta que ningún texto toque nada.
6. **Subir** las piezas a la galería (`subir_a_galeria` + `curl -T`, `scripts/subir.sh`) y generar el guion con `scripts/build_json.py`.
7. **Calendario:** `crear_video` → `revisar_video` → `aprobar_video` → `generar_locucion` → `sonido_video` (música) → `escuchar_video` → `renderizar_video` (con `publicacion_id`).
8. **Medir:** bajar locución y mp4 y correr `scripts/medir_voz.py`. Debe decir «VOZ ENTERA».
9. **Entregar:** una publicación sin programar con su texto (`ficha_de_textos` + `editar_publicacion`), y a la dueña un mensaje corto en español sencillo: qué quedó, fecha y hora, lo que costó, y lo que necesitas de ella.

## Cómo hablar con la dueña

Dicta por voz, quiere respuestas **cortas y en español sencillo** (tuteo, sin jerga: no «JSON», «render», «capas»; sí «el video», «la voz», «el precio entra cuando lo dices»). Cuenta primero lo que quedó y luego lo que falta. Si algo se cortó, se rompió o costó más, se dice tal cual. Si la pregunta es un dato que solo ella o los jefes saben (un precio anterior), se pregunta una sola vez y se sigue con lo demás.

## Archivos de la skill

```
scripts/
  build_assets.py   fuentes, colores del kit y funciones de piezas (texto, lineas, etiqueta, guardar, fondos, bokeh, chispas, cierre)
  layout_lib.py     BG / L / LP / pila: dónde va cada capa (lienzo 1080×1920)
  preview.py        vista previa con zona segura y contraste
  build_json.py     diseño → guion «escenas v1» (fuerza pantalla "" y pausa 0)
  medir_voz.py      ¿la voz del mp4 está entera? (compara contra la locución)
  palabras.py       tiempos reales de cada palabra (Vosk local, opcional)
  subir.sh          sube las piezas con los enlaces de subir_a_galeria
  ids_de_enlaces.py saca los ids de la galería de esos mismos enlaces
  enlaces_de_log.py saca de los registros de la sesión los enlaces de subida aún vigentes, por nombre de pieza
  carruseles/       carrusel.py (láminas 1080×1350 crema/dorado), datos.py (los 14 de la campaña web), subir_laminas.py
  galeria_ids.json  ids de la galería de D'CASA de las piezas comunes (logo, cierre, guirnalda, fondos, chispas…)
  kit/ fonts/       el kit de la dueña (logo transparente, fondo crema, Anton, Oswald, Inter) y Playfair + Dancing Script
  ejemplos/         los diseños de la 6220 (V3, V4), la King 2002 (V5, V6), la línea 1002 «costaba / te queda» (V7) y «Previsualiza tu cuarto» (antes y después, grabar_cuarto.js) como punto de partida
plataforma/         grabar la plataforma real en un celular de prueba y armar los clips (Tour del sitio web y Puntos): base local, usuaria de ejemplo,
                    tomas (Playwright), chat Andrés simulado, componer.py (marco de celular + fondo), layout, subida. Guía en references/grabar-la-plataforma.md
```

Las piezas se generan en `$DCASA_VIDEO_TRABAJO` (por defecto `./trabajo_video`; dentro van `src/` con las fotos y `assets/` con lo generado). Nada se escribe dentro de la skill.
