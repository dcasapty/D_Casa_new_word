# Carruseles de producto y videos «antes y después» (campaña web, 14–21 dic 2026)

Lo aprendido haciendo la campaña web (7 videos + 14 carruseles) y el video «Previsualiza tu cuarto». La dueña dijo de los
videos «quedó brutal… 10 de 10»; cada regla de abajo nació de una corrección suya.

## Reglas de fotos y palabras (valen para videos y carruseles)

- **Foto original entera y bien encuadrada. Nunca recortes** (separar el mueble del fondo y pegarlo sobre otro): «no me
  gustaron para nada los recortes… toda la imagen completa pero bien encuadrado». Si el fondo blanco de estudio se
  pierde, se pone la foto entera grande sobre una tarjeta blanca o sobre su mismo color de fondo; no un fondo borroso
  (sale manchado).
- **Productos lado a lado, nunca encimados.** Dos o tres fotos en rejilla dentro de una tarjeta, con su etiqueta debajo.
- **Nada de nombres de proveedor para los colores**: ni «sándalo», ni «peral», ni «abeto», ni «yellow fir». Se dice
  **color madera**, **madera clara**, **madera oscura** (y «roble», «cerezo», «nogal» solo si se ve así en la foto). Si
  el color de la etiqueta del ERP no se parece a la foto, se describe lo que se ve (pasó con un «cerezo» que era claro).
- **Precio siempre «+ ITBMS»**, del ERP del día (`buscar_productos`), escrito en la lámina y en el texto.
- El aviso del calendario «lleva $X, que no está en el catálogo» sale en **todo lo que no es cama**: su catálogo solo
  trae camas. Es un falso positivo si el precio salió del ERP ese día; no se cambia el precio.
- El **20 de diciembre** es Día de Duelo Nacional: ese día no se pone nada con precio ni promoción.

## Carruseles crema / dorado (`scripts/carruseles/`)

Estilo que pide el calendario para carruseles orgánicos: crema, marco dorado fino, Playfair (títulos), Dancing Script
(acento), Oswald (etiquetas), Anton (precios), Inter (cuerpo). 1080×1350 (4:5).

1. `datos.py`: un diccionario `CARR` con cada carrusel (fecha, hora, etiqueta, título en 2 líneas, acento, códigos de
   la portada y láminas `L(kicker, nombre, fotos, precio, detalle, etiquetas)`). Las fotos van en
   `$DCASA_VIDEO_TRABAJO/src/CODIGO.jpg` (las del ERP). Pon tu propio `datos.py` en
   `$DCASA_VIDEO_TRABAJO/carruseles/`, que manda sobre el de ejemplo.
2. `python3 carrusel.py c01 c02 …` → `carruseles/out/cNN/NN.jpg` y una hoja `cNN_hoja.jpg` para mirarla. **Mirar cada
   hoja**: textos que se tocan, fotos chicas, precio pegado a la tarjeta.
   - `txt()` recorta el texto a su tinta: así los espacios entre líneas son reales (el relleno de `render` hacía que
     se encimaran).
   - `tarjeta()` escoge la rejilla que deja las fotos más grandes y ajusta la altura de la tarjeta; una foto con
     escena (fondo no blanco) llena la tarjeta.
   - La última lámina, «CÓMPRALO SIN SALIR DE CASA», es igual en todos: 3 pasos (Búscalo · «Agregar al carrito» y
     luego «Ir a pagar» · Visa/Mastercard, Yappy o paga y retira en la tienda), «¿Dudas con las medidas? Andrés te
     responde a cualquier hora» y el logo. Se sube **una sola vez** («carr · web») y se repite en todos.
3. Subir: `subir_a_galeria` sin url, con título `carr · cNN_MM` (uno por lámina; proyecto «Campaña web ·
   carruseles»), y `python3 subir_laminas.py`. Ese script saca de los registros de la sesión los enlaces aún vigentes
   (15 min), hace `curl -T` y guarda en `carruseles/ids.json` el id de cada lámina (**el id de la galería es el
   `subida_id`**; no hace falta `confirmar_subida`). Se piden en tandas de 10–12 para que no caduquen.
4. `crear_publicacion` (formato carrusel, fecha y hora, título e idea; **sin texto**) →
   `poner_en_publicacion(post_id, archivo_ids=[láminas en orden…, web], modo="reemplazar")` (máx. 10) →
   `ficha_de_textos` una vez para ver el método → `editar_publicacion` con `descripcion`, `hashtags` y
   `forma_gancho: "desliza"`. Cada texto con su gancho y su llamado distintos (dcasapty.com, WhatsApp, Andrés).
5. **No se programa.** La dueña revisa y programa.

## Video «antes y después» con imágenes del calendario (`crear_en_estudio`)

Así se hizo «Previsualiza tu cuarto» (`ejemplos/piezas_cuarto.py`, `ejemplos/layout_cuarto.py`):

1. **El «antes»**: `crear_en_estudio` 9:16, `sin_logo: true`, con un pedido de «FOTO REAL tomada con un celular, sin
   ningún texto ni logo» de un cuarto panameño sencillo (cuarto vacío entre dos mesitas, cama vieja de metal, cuarto
   de muchacha vacío).
2. **El «después»**: otro `crear_en_estudio` con `referencias: [id del cuarto, id de la foto de la cama del ERP]` y
   «EDICIÓN DE FOTO: conserva el cuarto EXACTAMENTE igual… solo agrega / QUITA la cama vieja y pon la cama de la
   imagen 2». Cuesta unos centavos cada imagen.
3. **Trampa: el «después» puede salir en espejo** (la ventana pasa del lado derecho al izquierdo) y entonces el cambio
   no casa. Se mira cada par lado a lado. Si sale en espejo, se pide de nuevo diciendo **dónde queda cada cosa**: «NO es
   espejo: la ventana queda a la DERECHA, la planta abajo a la DERECHA, la puerta a la IZQUIERDA, el resultado tiene que
   poder superponerse píxel a píxel sobre la imagen 1». Voltear la foto a mano no sirve si la cama tiene un lado.
4. En el video, cada «antes → después» es una escena: fondo = «antes» a pantalla completa y, cuando la voz dice la
   palabra, entra el «después» con `entrada: "mascara"` encima, con su etiqueta abajo («CAMA FULL ROSADA 6220 ·
   IMAGEN ILUSTRATIVA GENERADA CON IA», obligatorio).
5. **Grabar la página real en el celular** (`ejemplos/grabar_cuarto.js`, Playwright): la grabación de video de Playwright
   y el screencast salieron borrosos o a saltos. Lo que sirvió fue un **bucle de capturas** (`page.screenshot` en
   jpeg, a la resolución del celular ×2) con su hora, y luego armar el mp4 con ffmpeg respetando esas horas. Se acepta
   el aviso de cookies antes de grabar.
6. Miedos que trabaja el guion (aprobado): «¿y si no te queda? ¿y si no combina?», la foto «se usa solo para esto y se
   borra a las 24 horas» (lo dice la página), «Andrés te responde a cualquier hora», cierre «Pruébalo gratis hoy en de
   casa pitiguay punto com». No se promete nada que la página no diga.
