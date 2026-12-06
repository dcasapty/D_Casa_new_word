# Reglas de la dueña para los videos (y por qué)

Todo esto salió de lo que dijo, rechazó o aplaudió al ver los videos de la King 6877, la Full 6220 y la King 2002. Cuando una regla parezca exagerada, recuerda que fue una queja real.

## 1. Cómo se ve

### Colores
- Fondos **crema/beige cálido** (`CREMA 247,235,221`, `ARENA 234,220,200`). El `fondo_crema_9x16.jpg` del kit (con líneas navy finas) se usa en **algunas** escenas, no en todas: ella dijo «el fondo que te di es una muestra, puedes usarlo en algunas».
- Texto en **tinta** `TINTA 21,25,43` (casi negro azulado) sobre claro; **crema** `BLANCO_C 251,246,238` sobre oscuro. Acentos: **nogal** `138,92,48` y **dorado** `214,170,96` (destellos de Navidad).
- **Azul `#1340B1` y amarillo `#FED00F` solo en el logo.** «El azul en exceso cansa, igual el amarillo». El amarillo nunca toca el blanco.
- Sistema plano: sin degradados dramáticos ni sombras pesadas.

### El logo
- `kit/logo_transparente.png`, **sin tocar y sin caja blanca detrás** («el logo está horrible con ese fondo blanco alrededor; tienes que usar el PNG»).
- En el cierre va **un poco más pequeño** que en el primer diseño (ancho 600 px) y con el sitio web enfatizado.

### Fotos y producto
- Las camas van **grandes**, de fondo: «pon las camas de fondo… saca del recuadro que deja el producto muy pequeño».
- Dos recetas que funcionan (están en `build_assets.py` / `ejemplos/piezas_*.py`):
  - `bg_contenida`: la foto entera a ancho completo sobre **su propio fondo desenfocado**, bajada (`y_ctr` 0.55–0.66) para dejar pared limpia arriba donde va el texto.
  - `bg_recorte`/`bg_pleno`: recorte 9:16 a pantalla completa, con `zoom` para acercar a un detalle (cabecero, base).
- Con **una sola foto** por cama (lo normal) se hacen tres fondos: contenida, zoom y a pantalla completa; así el video no repite el mismo cuadro.
- Las fotos del Excel de embarque son malas («paupérrimas»): se usan las del sitio o las que la dueña suba. Antes de usar una, mira que tenga al menos 1080 px de ancho.
- Foto clara con texto claro encima se pierde: se oscurece el fondo (`oscurecer` 0.3–0.45) o se hornea un sombreado suave arriba de la foto. Contraste mínimo del texto: 4,5 (3 si la letra es enorme).

### Formas
- **Prohibidas** alrededor del producto: círculos, arcos, triángulos, hexágonos, ventanas, marcos, diagonales recortando la foto. «Detesto totalmente esos círculos, esos triángulos». Se quitaron todas.
- Si el texto no contrasta con el fondo, ella autorizó **una placa o forma animada detrás del texto**, pero solo en ese caso; antes se prueba oscurecer o mover el texto a la pared limpia.
- Las líneas finas (navy o nogal) sí gustan: «líneas, transiciones atractivas». Se hornean en el PNG (la capa `dibujo` del motor sale delgada y mal puesta) y se animan con `barrido`.

### Letras
| Rol | Letra | Para qué |
|---|---|---|
| Título | **Anton**, mayúsculas | la palabra o el precio que manda |
| Acento a mano | **Dancing Script Bold** | «cama Full desde», «esta Navidad», «o» |
| Descripción | **Playfair Display Italic** | «cabecero capitoné», «igual de elegante» |
| Etiqueta | **Oswald** con espacio entre letras | «+ ITBMS · TAPIZADA» |
| Cuerpo | **Inter** | horarios, aviso legal |

Mezclar fue pedido textualmente: «no me gustan en absoluto las fuentes… variar con letras cursivas». Cada escena lleva como mucho tres tamaños y dos tipos.

### Profundidad y movimiento
- **Parallax:** capas flotantes de bokeh (`capa_bokeh_lejos`) y chispas (`capa_chispas`, `capa_chispas_bronce`) con `bucle: flota` sobre la foto; la foto con `movimiento: acercar|alejar|paneo` y `camara: deriva`.
- **Transiciones variadas** entre escenas: `golpe`, `cortina`, `persiana`, `circulo` (la transición, no una forma en pantalla), `empuje`, `barrido`, `zoom`, `fundido`, `glitch`. No repetir la misma dos veces seguidas.
- **Entradas de texto** (`animacion.entrada`): `golpe`, `desenfoque`, `mascara`, `baja`, `sube`, `escala`, `rebote`, `fundido`, `barrido`. Escenas de menos de 1 s: `golpe` en la palabra 0 o 1 (las demás tardan en llegar).
- El texto entra **cuando la voz lo dice** (`entra: {palabra: n}`), no antes.

### Zona segura y proporciones
- Lienzo 1080×1920 (9:16). Zona segura **x 0,055–0,91, y 0,135–0,78**: arriba la barra de la red, abajo la descripción y los botones, a la derecha los iconos.
- Ningún texto ni precio fuera de ahí. La guirnalda y el fondo pueden salirse (son decoración a sangre).
- Textos **sin encimarse**: se apilan con `pila()` desde un `y` inicial, nunca a ojo. Que un precio no caiga sobre la cabecera de la cama ni un título sobre una pata.
- «Si hay un gris oscuro o un azul oscuro y no hay bastante contraste…», se oscurece o se pasa el texto a crema.

## 2. Cómo suena

- **Voz:** Emma (la de la marca) con ElevenLabs v4. Emociones permitidas entre corchetes: `[cálido y claro]` (apertura), `[cálido]`, `[firme]`, `[firme, subiendo]` (cuando sube el tono para el precio nuevo). **Nunca** `[susurrando]`, `[en voz baja]`: bajo la música «no se entiende nada».
- **Sin cortes** (ver SKILL.md §1 y `medir-calidad.md`).
- **Música** de la biblioteca de la marca (`musicas`), no generar nueva si ya hay una que sirve (reutilizar es gratis):
  - Energía y precio: «Camas nuevas — cinematic Christmas trap 40s» (1)/(2), «dark luxe phonk 40s» (1)/(2).
  - Ambiente y cuarto: «Camas nuevas — warm magical Christmas pop 40s» (1)/(2).
  - Otros: «D'CASA camas promo 30 s», «D'CASA lanzamiento web 30 s», «Black Friday — fiesta electrónica 30 s» (más fiesta que cama).
  - Dos videos de una misma pareja no llevan la misma canción (V3 trap (2) / V4 pop (1); V1 trap (1) / V2 pop (2)).
- Efectos automáticos (whoosh en cada transición, pop en cada sello): los dejamos; `escuchar_video` avisa si alguno tapa la voz.
- La voz queda ~23 dB sobre la música; no subir la música.

## 3. Qué se dice (gancho, precio, cierre)

- **Gancho en los primeros 2 s**, con la cama a la vista: una pregunta o un dato fuerte («¿Una cama Full tapizada por menos de cien dólares?», «Esta cama King costaba ciento veintinueve noventa y nueve»).
- **Precio:** siempre «más ITBMS», dicho y escrito. Cifras con palabras en la narración («setenta y nueve noventa y nueve»), con símbolo en pantalla («$79.99 + ITBMS»). Si es útil, «menos de $100 aun con ITBMS» solo cuando es cierto (79,99 × 1,07 = 85,59).
- **Rebaja (costaba / te queda):** estructura de la V1 que le encantó: «Esta cama costaba X» (precio viejo tachado con una línea animada) → «Hoy te queda en Y, más ITBMS» (precio nuevo grande, golpe) → «Z dólares menos». Solo con precio anterior comprobado. Nunca «remate», «¡¡CORRE!!», «oferta imperdible».
- **Descripción:** 1–2 datos reales del producto (cabecero capitoné, terciopelo, canales verticales, base de listones de madera, tapizada) tomados de `ver_producto`. Lo que no se comprobó no se dice (no se afirma que la gris tiene canales si no se vio).
- **Navidad:** «Para que esta Navidad despiertes en un cuarto nuevo» es la frase puente aprobada.
- **Cierre fijo** (piezas `logo`, `cierre_info`, `cierre_cta`, `cierre_web`): «Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web». En pantalla: logo, pastilla **+507 6026-1919** (CTA único: Escríbenos por WhatsApp), «o compra en nuestra página web» + **DCASAPTY.COM** enfatizado, «La Chorrera · frente al Parque Libertadores», horario y «Precios + ITBMS · Sujeto a disponibilidad». El horario especial de diciembre (Lun–Sáb 9–8, Dom 9–7, hasta el 23 de dic.) **cambia por fechas: confírmalo en el calendario antes de reutilizar la pieza**.
- Voz de marca: el pana que sabe de casas, tuteo, nada de lenguaje de vendedor gritón.

## 4. Datos y publicación

- **El calendario trae reglas de marca viejas** (en su «cerebro» y en `ficha_de_textos`: «nunca beige premium, ni tipografías serif…»). La dueña aprobó expresamente lo contrario en estos videos (crema/beige, Playfair en cursiva, Dancing Script): **lo que ella dijo manda sobre esas notas**. Las que sí se respetan de esas notas: nada de «remate» ni «¡¡CORRE!!», un solo signo de exclamación, no nombrar a la competencia, no inventar precios ni escasez, y «Escríbenos por WhatsApp» como único llamado. Y una instrucción del cliente en la ficha: no mencionar la oferta «camas desde $49».

- Precio, existencias y descripción salen del ERP (herramientas `D_CASA`): `buscar_productos`, `ver_producto`, `fotos_que_faltan`. Nada se escribe a ojo.
- El sistema **no guarda el historial de precios**. Para «antes»: ventas anteriores a la rebaja (`movimientos_de_producto` → `ver_venta`), o el precio que dice la dueña / los jefes / su Excel. Si ninguna existe: se pregunta, no se inventa.
- El video se deja **como publicación sin programar** en el día y hora que se acuerden. Dos por día fue el ritmo pedido (empezando por los precios más bajos).
- Texto de la publicación con `ficha_de_textos` (la escribe Claude y se guarda con `editar_publicacion`): gancho, precio + ITBMS, WhatsApp, sitio y la firma «D'CASA es tu casa 💙💛».
