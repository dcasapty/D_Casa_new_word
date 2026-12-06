# Videos con la plataforma de verdad (celular grabado)

Para los videos que enseñan el sitio web, la cuenta de socio, los puntos o el chat (Tour «Tu casa en tu celular» y «Tus puntos»). Todo sale de la plataforma real, en una copia local de prueba: **nunca se graba en producción** (no se tocan ventas, puntos ni socios de verdad). El código vive en `plataforma/` (carpeta hermana de `scripts/`).

## Idea en una frase
Se graba el celular recorriendo las páginas reales → se mete cada toma en un marco de celular sobre fondo crema/tinta → cada escena del video es un **clip a pantalla completa** (1080×1920) con la voz y los títulos encima, como en los demás videos.

## Pasos

1. **Base de grabación** (`plataforma/reconstruir_s0.sh`): copia de una base Odoo local + módulos al día + espejo del catálogo real (`bajar_prod.py` baja los productos de la web pública; `espejo_catalogo.py` los mete). Hace falta `DCASA_PIN_PEPPER` en el entorno del servidor (si no, el registro dice «El programa aún no está listo»). `servidor.sh` levanta Odoo en el puerto 8069. `config_s0.py` apaga el «dormir de noche» del chat y deja el método de pago de tarjeta listo.
2. **Usuaria de ejemplo** (`sembrar_ana.py`, `login_ana.js`): «Ana Rodríguez», correo de ejemplo, dos compras pagadas, direcciones y puntos de verdad calculados por el programa. En los textos del post se dice siempre **«la cuenta que sale en el video es de ejemplo»**.
3. **Instantáneas** (`estado.sh guardar|restaurar <nombre>`): después de cada toma que cambia la base (compra, canje) se restaura para poder repetirla igual.
4. **Tomas** (`tomas.js`, grabador en `lib.js`): Playwright (Node) con viewport 390×560 y `deviceScaleFactor = 1080/390`, grabación por CDP (`Page.startScreencast`), anillo de toque como en una grabación de celular. `node tomas.js T01 T02 …`. Esperar 800 ms antes de tocar «Agregar» (si se toca antes de que cargue, se abre la foto grande), y `tocar` (touch), no `click`.
5. **Chat del sitio** (`chat_mock.js`): el chat de la tienda se llama **Andrés** (no Juan: Juan es el de WhatsApp). En la toma sus respuestas son un guion con **productos y precios reales** del catálogo espejo; hay que decirle a la dueña que las frases del chat en el video son ejemplos.
6. **Componer** (`componer.py`): cada escena = grabación(es) cortada(s) y acelerada(s) a la duración de la escena **+ 0,6 s** de cola, dentro del marco (`PX,PY,PW,PH = 204,540,672,964`), sobre fondo `c` (crema) o `k` (tinta). Salida: `video/clips/<id>.mp4`. Las filas de `A`/`B` son `escena: (fondo, segundos, [(toma, desde, hasta, velocidad)])`.
7. **Piezas de texto** (`piezas_plataforma.py`) y **diseño** (`layout_plataforma.py`, con `VID` de `scripts/layout_lib.py`): títulos arriba (y ≈ 0,205 del lienzo, zona segura), entran con la palabra que se dice. `build_json.py` arma el guion.
8. **Subir** clips y piezas con `plataforma/subir_todo.sh` (un enlace por archivo, máximo 15 por tanda; cada enlace vale 15 min y una sola vez).
9. **Calendario:** igual que el flujo normal (`crear_video` → `revisar_video` → `aprobar_video` → `generar_locucion` → `sonido_video` → `renderizar_video` con `publicacion_id`) y **medir** con `scripts/medir_voz.py` + una hoja de cuadros (`plataforma/hoja.py`, `tira.sh`) para ver que lo que se dice sale en pantalla en ese momento.

## Lo que se aprendió (trampas)

- **Capa `video`:** `encuadre:"completo"` y `oscurecer:0` (si no, el motor la oscurece). La capa `caja` es demasiado chica para un celular: por eso el marco se compone antes con ffmpeg y la capa de video va a pantalla completa.
- **`sale`:** funciona en el render (acepta `{palabra:n}` o `{s: segundos}`) pero `revisar_video` no lo cuenta y avisa «GRAVE: textos encimados» de más; se comprueba en el render, no en el aviso.
- **Sincronía:** si lo que se muestra va 0,5 s tarde respecto a la voz, se corrige **recomponiendo el clip** (mover los puntos de corte en `componer.py`), no cambiando palabras. Cambiar `capas`, `transicion` o `pausa` conserva la voz ya pagada; cambiar el habla obliga a voz nueva.
- **Compras:** «Pago en la tienda» solo aparece si antes se pasó por `/shop/checkout`; la tarjeta aparece al enlazar el método de pago de prueba con llaves falsas; la insignia «Modo de prueba» se esconde con JS en la toma (no se ve en producción).
- **Chips de categoría:** desaparecen al elegir una; la toma del catálogo toca «Recámaras» y baja.
- **Habla:** «de casa pitiguay punto com», «Yapi» (ver `guiones-modelo.md`).
- **Qué se muestra y qué no:** solo funciones que existen y están encendidas (tarjeta, Yappy, pago y retiro en tienda, envío calculado, puntos, premios, misiones). Antes de publicar, confirmar con la dueña que cada método de pago está activo **en producción**.
