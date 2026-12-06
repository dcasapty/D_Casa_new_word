# Flujo paso a paso (Calendario_Marketing + ERP)

Cliente en todas las llamadas: `D'CASA`. Las horas son de Panamá (UTC−5). Las herramientas del calendario sin gasto: `crear_video`, `editar_escena`, `ver_video`, `ver_escenas`, `revisar_video`, `aprobar_video`, `sonido_video`, `escuchar_video`, `renderizar_video`, `listar_videos`, `tiempos_locucion`. Con gasto: `generar_locucion` (≈ $0.06–0.12), `video_listo` (céntimos).

Los scripts se corren desde `scripts/` con `DCASA_VIDEO_TRABAJO=<carpeta de trabajo>` (con `src/` = fotos de origen, `assets/` = lo generado). Usa un entorno de Python con Pillow y numpy (`python -m venv`).

## 0. Antes de empezar
- Lee `reglas-de-la-duena.md` y `guiones-modelo.md`.
- `ver_calendario` del mes: qué publicaciones hay, qué hora tienen, qué horario especial rige (el cierre lo dice) y qué se publicó ya (no repetir el mismo ángulo).
- `musicas`: qué canciones hay.

## 1. Datos del producto (ERP)
1. `buscar_productos` con el código o la línea → precio sin ITBMS, existencias.
2. `ver_producto` → descripción real, medidas, si está en la web, cuántas fotos.
3. Precio anterior (solo si el video habla de rebaja):
   - `movimientos_de_producto` (tipo `venta`) da los números de venta; `ver_venta` muestra a qué precio se vendió. Una venta anterior a la rebaja a un precio más alto lo prueba. Ejemplo real: King 6877 vendida a $129.99 el 12 y 15 de noviembre y a $99.99 desde el 25.
   - El sistema **no guarda el historial de precios** (no sabe quién ni cuándo lo bajó).
   - Lo que dicen la dueña o los jefes (su Excel de embarque) sirve si ella lo da como precio anterior; di de dónde sale en tu mensaje.
   - Una línea nueva sin ventas previas (como la Full 6220) **no tiene «antes»**: se hace «desde $X» y se le pregunta a la dueña.
4. Cuentas: precio con ITBMS = sin ITBMS × 1,07. Diferencia de rebaja = antes − ahora (sin ITBMS).

## 2. Fotos
- Mejores fotos del producto: del sitio, de la galería del calendario o de las que suba la dueña. Se guardan en `$DCASA_VIDEO_TRABAJO/src/`.
- Del sitio público (así se bajaron las de la 6877 y la 1002): `curl -s "https://dcasapty.com/shop?search=<línea>" | grep -o 'href="/shop/[^"]*"' | sort -u` da las páginas; en cada página `grep -o '/web/image/product\.[a-z]*/[0-9]*/image_1920'` da las fotos (`product.product` = la principal, `product.image` = las extra); se bajan con `curl -o foto.jpg https://dcasapty.com<ruta>`. Mira el tamaño antes: las de la 1002 vienen a 1600×1600, buenas para pantalla.
- Una foto cuadrada se usa **contenida** (ancho completo sobre su propio fondo desenfocado); un duplicado del mismo cuadro se evita **espejando** la foto (`flip`) en vez de cambiar de cama.
- Elegir: una de **estudio** (cama completa, pared limpia) para el gancho y las escenas de color; una de **cuarto** (ambiente) para «tu cuarto nuevo»; un **detalle** (cabecero/tela) si existe.
- Con una sola foto: `bg_contenida` + `bg_recorte` con zoom 0.72 + `bg_recorte` completo (ver `ejemplos/piezas_6220.py`).

## 3. Guion
Siete escenas como máximo, 20–30 s. Estructuras y frases aprobadas en `guiones-modelo.md`. Reglas de escritura:
- Emoción solo al inicio de la escena que la necesita: `[cálido y claro]`, `[cálido]`, `[firme]`. Nunca susurro.
- Cifras con palabras; ITBMS en mayúsculas.
- Direcciones web, siglas y marcas **como suenan**: «de casa pitiguay punto com», «Yapi», «de casa» (tabla en `guiones-modelo.md`). La voz las lee tal cual están escritas y cambiar una palabra después cuesta otra voz.
- Cada escena una idea corta; las de una o dos palabras duran menos de 1 s sin pausa, así que sus títulos entran con `golpe` en la palabra 0 o 1.
- El texto de cada escena = lo que dice Emma; `pantalla` siempre `""`.

## 4. Piezas y diseño
1. En un `piezas_<video>.py` (parte de `ejemplos/piezas_6220.py`): fondos (`bg_contenida`, `bg_recorte`), bloques de texto con `texto()` / `lineas()` / `etiqueta()` y `guardar()`. Los títulos de una escena van en **una sola pieza apilada** salvo cuando deben entrar con palabras distintas (entonces una pieza por palabra, p. ej. `m3_h_a/b/c` de la V3).
2. En un `layout_<video>.py` (parte de `ejemplos/layout_6220.py`): para cada escena `BG(fondo, movimiento, oscurecer)` y las piezas con `LP(pila, pieza, entra=palabra, anim=…)`. `pila([...], y0)` apila desde `y0` px y evita encimes.
3. **Vista previa:** `python preview.py ejemplos/layout_X.py V3` → abrir `hoja_V3.jpg`. Revisar cada escena (ver `medir-calidad.md`). El contraste en rojo es «REVISAR».
4. Máximo **8 capas** por escena (incluye fondo, chispas, bokeh, textos).

## 5. Subir a la galería
Por cada pieza nueva (las comunes ya están en `scripts/galeria_ids.json`: `logo`, `cierre_*`, `guirnalda`, `capa_bokeh_lejos`, `capa_chispas*`, `bg_crema`, `bg_arena`, `bg_foto_*`; verifica con `ver_pieza` que sigan ahí):
1. `subir_a_galeria` (cliente, `titulo` «capa · <nombre>», `proyecto` «Capas video <línea>») → devuelve un enlace de un solo uso (15 min) y un `subida_id`.
2. `curl -sS -T archivo.png "<enlace>"` (PUT con el archivo tal cual). Varias a la vez: `scripts/subir.sh` con un archivo `nombre enlace` por línea. Cuida copiar el enlace completo (un error de transcripción deja la pieza sin subir).
3. El `subida_id` es el id de la galería (`archivo` en el guion). `confirmar_subida` es opcional.
4. Anota `nombre → id` en un `ids_<video>.json`: `python scripts/ids_de_enlaces.py enlaces1.txt enlaces2.txt > ids_<video>.json` saca los ids de los mismos archivos de enlaces que usa `subir.sh` (el id va dentro del enlace). Un video de 8 escenas son ~30 piezas: pide los enlaces de a 15 en un solo mensaje y súbelos en seguida (valen 15 minutos). Si cambias una pieza después, súbela de nuevo con otro enlace y vuelve a sacar los ids.

## 6. Crear el video
1. `python build_json.py <layout> <VAR> <ids.json> guion.json` → avisa qué ids faltan.
2. `crear_video` con ese guion (formato 9:16, título «Línea · V# Gancho (colores)»).
3. `ver_escenas` (una imagen con todos los cuadros ya llenos): comprobar que se ven todas las capas; un id mal copiado deja el cuadro vacío sin avisar.
4. `revisar_video`. Avisos que se pueden ignorar (los dejó igual en todos los videos publicados): capas transparentes encimadas (bokeh y chispas sobre texto), «la escena carga todo arriba», guirnalda fuera de la zona segura. Los que sí se corrigen: texto que no cabe, texto tapado, texto fuera de la zona segura.
5. Correcciones con `editar_escena` (varias a la vez con `cambios`, todas o ninguna). Cada edición sube la versión y vuelve a «borrador»: hay que `aprobar_video` otra vez con la versión nueva. Si **no cambió lo que se dice**, la voz ya generada sirve (no se paga otra).

## 7. Voz, música, render
1. `aprobar_video` (versión actual). La aprobación es de la dueña: se hace con su sí, o con la aprobación general que haya dado para esa serie.
2. `generar_locucion` **sin** `confirmado` → devuelve la cifra (417 caracteres ≈ $0.09). Se la dices a la dueña; con su sí (o su aprobación general vigente) se llama otra vez con `confirmado: true`. Tarda 1–2 min; `listar_videos` dice «Con locución».
3. `sonido_video` con `musica_id` (de `musicas`). Opcional `volumen`. Efectos: los automáticos.
4. `escuchar_video` (mide sin oídos): vigilar efectos que tapen la voz y los huecos. No hace falta tocar nada si no avisa de algo grave.
4b. **`tiempos_locucion` antes de renderizar** (gratis): cada escena debe durar **más de 1 s**; una de 0,3 s (en el video de la 1002 «negro» salió de 0,28 s) pasa como un parpadeo. Se arregla **agrupando** las escenas con `editar_escena` (cambiar `habla` de dos escenas contiguas y quitar la sobrante): mientras el texto total que se dice sea el mismo, `aprobar_video` confirma que la voz sirve y no se paga otra. Si hay que cambiar palabras, hay voz nueva.
5. `renderizar_video` con `version` y `publicacion_id` (así el mp4 queda en esa publicación). **Máximo 2 renders a la vez**: lanzar 4 juntos hizo fallar 2 («Falló el render»); se vuelven a lanzar y salen. `listar_videos` muestra «Renderizando» → «Listo».
6. `ver_video` da las direcciones del mp4 y de la locución (caducan en 12 h): bájalas con `curl` y corre `scripts/medir_voz.py locucion.mp3 video.mp4` (ver `medir-calidad.md`).

## 8. La publicación (sin programar)
- Si no existe: `crear_publicacion` (cliente, fecha, hora, formato reel, idea). El aviso «precio no está en el catálogo» del calendario es inofensivo: los precios salen del ERP.
- Texto: `ficha_de_textos` (método del calendario) y se guarda con `editar_publicacion`. Incluir precio + ITBMS, el dato real del producto, WhatsApp y «D'CASA es tu casa 💙💛».
- `ver_cola` debe **no** mostrar la publicación (si aparece, está programada: no debe).

## 9. Entregar
Mensaje corto a la dueña: qué videos quedaron, día y hora de cada uno, gasto de la voz, música elegida, una frase por cada duda (precio que falta, foto débil), y que no se programó ni se publicó nada.

## Trampas del motor (cada una costó tiempo)

| Trampa | Qué pasa | Qué hacer |
|---|---|---|
| `pausa` distinta de 0 | corta la voz dentro de la primera palabra de la escena siguiente | `pausa: 0` salvo la última escena |
| `pantalla` con texto | el motor dibuja un título azul automático encima del tuyo | `pantalla: ""` siempre |
| Capa `dibujo` | líneas finas, empinadas, mal puestas | hornear la línea en un PNG y animar con `barrido` |
| Más de 8 capas | el motor rechaza la escena | juntar piezas en un PNG (`lineas()`) |
| Tiempos de palabra | van ~0,1 s tarde y se descuadran con cifras | anclar el texto a la palabra de ARRIBA (la que lo dispara) y comprobar con `palabras.py` si importa |
| Escena de 1 palabra sin pausa | dura menos de 1 s; el título no alcanza a leerse | título en palabra 0 o 1 con `golpe`; o unir con la escena vecina |
| Id mal copiado | el cuadro sale vacío sin error | `ver_escenas` después de crear |
| Escena de menos de 1 s | parpadea, el título no alcanza a leerse | unirla con la vecina (mismo texto total, la voz se reutiliza) |
| Duración «estimada» | antes de la voz el motor cuenta 2,5 palabras por segundo y se pasa (34,9 s estimados, 28,6 reales) | decidir el ritmo con `tiempos_locucion`, no con el estimado |
| Aviso «precio no está en el catálogo» al guardar el texto | el catálogo del calendario es genérico, no el ERP | ignorarlo si el precio viene del ERP o de la dueña |
| Foto clara + texto claro | no se lee | oscurecer 0.3–0.45 o sombreado horneado arriba |
| Render simultáneo (4) | dos fallan | de a dos |
| Editar `capas` o `pausa` | vuelve a borrador | `aprobar_video` otra vez; la voz se reutiliza si el texto no cambió |
| Enlace de subida | vale 15 min y una vez | subir en seguida, cada pieza con su enlace |
| Dirección web, sigla o marca en el `habla` | la voz las lee mal («pe te i» → «dcasapetei») y cambiar la palabra obliga a pagar otra voz | escribirlas como suenan desde el primer guion: «de casa pitiguay punto com», «Yapi» |
