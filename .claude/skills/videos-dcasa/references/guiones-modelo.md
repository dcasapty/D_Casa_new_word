# Guiones modelo (los que se publicaron o aprobaron)

Cada guion es lo que dice Emma, escena por escena. Se pueden copiar y cambiar el producto, el color y las cifras. **No** copiar una cifra sin comprobarla en el ERP.

## Cómo se dicen las cifras

| En pantalla | Emma dice |
|---|---|
| $79.99 | setenta y nueve noventa y nueve |
| $99.99 | noventa y nueve noventa y nueve |
| $109.99 | ciento nueve noventa y nueve |
| $129.99 | ciento veintinueve noventa y nueve |
| $30 menos | treinta dólares menos |
| + ITBMS | más ITBMS (se deletrea: I-T-B-M-S) |

## Cómo se dicen las marcas y la dirección web

La voz de Emma lee lo que está escrito, no lo que se quiere decir. Se escribe **como suena** en el `habla`; en pantalla va la forma correcta. Lo que la dueña ya corrigió:

| En pantalla | En el `habla` | Por qué |
|---|---|---|
| DCASAPTY.COM | **de casa pitiguay punto com** | «pe te i» sonó «dcasapetei» (2026-12-04, hubo que pagar otra voz). PTY en Panamá es «pitiguay». |
| Yappy | **Yapi** | ella lo dictó así y así suena natural en español |
| D'CASA | **de casa** | el apóstrofo se lee raro |
| ITBMS | **ITBMS** en mayúsculas (la voz lo deletrea) | ya funcionaba |
| PIN | **PIN** | se entiende bien |
| WhatsApp | **WhatsApp** | se entiende bien |
| $79.99 | **setenta y nueve noventa y nueve** | ver abajo |

Si una palabra nueva suena rara (sigla, nombre en inglés, dirección), no se adivina: se escribe fonético, se avisa a la dueña de que esa palabra se cambió y, si ella la oye mal, se corrige el `habla`, se aprueba y se genera otra voz (cuesta lo mismo que la primera). Luego se agrega la fila aquí.

Se escribe la cifra con palabras en el guion: la voz la lee limpia y los tiempos por palabra salen bien. «Más ITBMS» va siempre pegado al precio (no «+7 %»). Para «menos de cien dólares» comprobar con el ITBMS: 79,99 × 1,07 = 85,59, entonces sí.

## Estructura A — «precio primero» (V3 6220, V5 King 2002)

Para líneas nuevas sin precio anterior. Gancho = pregunta con el precio; la cama es el fondo.

| # | Dice Emma | Fondo | Texto en pantalla | Transición |
|---|---|---|---|---|
| s1 | `[cálido y claro]` ¿Una cama Full tapizada por menos de cien dólares? Setenta y nueve noventa y nueve, más ITBMS. | cama contenida con pared libre arriba | «cama Full desde» (a mano, palabra 0) · «$79.99» (golpe, palabra 9) · «+ ITBMS · TAPIZADA» (sube, palabra 16) | corte |
| s2 | `[cálido]` Es la Full en beige, con cabecero capitoné. | foto del color 1 (contenida) | «BEIGE» + «cabecero capitoné» | golpe |
| s3 | Y también en gris oscuro, igual de elegante. | foto del color 2 | «GRIS OSCURO» + «igual de elegante» (crema/dorado) | cortina oscura |
| s4 | Con base de listones de madera, de diseño moderno y sencillo. | zoom a la base | «LISTONES» + «base de madera, moderna y sencilla» | persiana |
| s5 | Para que esta Navidad despiertes en un cuarto nuevo. | cuarto a pantalla completa, oscurecido 0.3 + bokeh + chispas | «esta Navidad» (a mano) + «TU CUARTO NUEVO» | círculo (transición) |
| s6 | Beige o gris oscuro, desde setenta y nueve noventa y nueve, más ITBMS. | crema/arena | «BEIGE» / «o» (con línea) / «GRIS OSCURO» / «DESDE $79.99 + ITBMS» | empuje |
| s7 | Pasa por la tienda en La Chorrera, escríbenos por WhatsApp o compra en nuestra página web. | crema + guirnalda | logo · horario · pastilla +507 6026-1919 · «o compra en nuestra página web» · DCASAPTY.COM | zoom |

`entra: palabra n` cuenta las palabras del texto de la escena sin las emociones entre corchetes, empezando en 0.

## Estructura B — «ambiente primero» (V4 6220, V6 King 2002)

Para el segundo video del día: arranca en el cuarto, luego el producto, luego el precio. El precio también sale con la cama a la vista: nunca un cuadro de precio sin producto.

| # | Dice Emma | Fondo |
|---|---|---|
| f1 | `[cálido y claro]` Sencilla, moderna y con cabecero capitoné. Así es tu nueva cama Full. | cuarto a pantalla completa, oscurecido |
| f2a | Tapizada en beige, | foto del color 1 en zoom |
| f2b | o en gris oscuro. | foto del color 2 en zoom |
| f3 | `[firme]` Desde setenta y nueve noventa y nueve, más ITBMS. | **la cama** (contenida) con «desde / $79.99 / + ITBMS» arriba |
| f4 | Con base de listones de madera, lista para tu cuarto. | contenida, paneo |
| f5 | cierre fijo | cierre |

Las escenas de una o dos palabras (f2a, f2b) duran ~1 s: el título entra en la palabra 0 con `golpe` (con `mascara` no alcanza a leerse).

## Estructura C — «costaba / te queda» (V1 King 6877)

Solo con precio anterior comprobado. Es la que a la dueña más le gustó: «me gusta, costaba tanto y queda en tanto».

| # | Dice Emma | Pantalla |
|---|---|---|
| s1 | `[cálido y claro]` Esta cama King costaba ciento veintinueve noventa y nueve. | «COSTABA» + **$129.99 tachado** con línea que se dibuja (`lin_tachon`) + «cama King» |
| s2 | `[firme, subiendo]` Hoy te queda en noventa y nueve noventa y nueve, más ITBMS. Treinta dólares menos. | «TE QUEDA EN» + **$99.99** grande (golpe) + «+ ITBMS» + «$30 MENOS» (rebote, late) |
| s3 | `[cálido]` Es la King en terciopelo beige, con cabecero de canales verticales. | foto de estudio, texto a un lado de la cabecera |
| s4 | Un terciopelo que da gusto tocar, sobre una base de listones de madera. | detalle de la tela |
| s5 | Para que esta Navidad despiertes en un cuarto nuevo. | cuarto, oscurecido |
| s6 | Y también la tienes en gris claro, al mismo precio. | «BEIGE / o / GRIS CLARO / MISMO PRECIO» |
| s7 | cierre fijo | cierre |

Variante (V2 «Así amaneces»): f1 `[cálido y claro]` ¿Te imaginas amanecer así? En una cama King de terciopelo. → f2a-c «Terciopelo suave, / cabecero de canales verticales / y base de listones de madera.» → f3 «Antes costaba ciento veintinueve noventa y nueve. Hoy, noventa y nueve noventa y nueve.» → f4 «Treinta dólares menos, más ITBMS, para tu cuarto.» → f5 «La tienes en beige y también en gris claro, al mismo precio.» → f6 cierre.

## Estructura D — «una línea con varios modelos» (V7, la línea 1002)

Un video para varias camas de una línea que bajaron de precio. Se agrupa por **precio**, no por color. Se publicó así (costó $0.11 de voz; 28,6 s):

| # | Dice Emma | Fondo | En pantalla |
|---|---|---|---|
| s1 | `[cálido y claro]` Esta cama Queen costaba ciento veintinueve noventa y nueve. | Queen beige contenida | «CAMA QUEEN · LÍNEA 1002 · BEIGE» · «costaba» · **$129.99** grande con la línea de tachado que se dibuja en «nueve» |
| s2 | `[firme, subiendo]` Hoy te queda en ciento nueve noventa y nueve, más ITBMS. Veinte dólares menos. | la misma cama espejada | «te queda en» · **$109.99** (golpe) · «+ ITBMS» · «¡$20 menos!» |
| s3 | La Full rosada, de ciento diecinueve noventa y nueve a noventa y nueve noventa y nueve. | Full rosada | «FULL ROSADA» · «costaba ~~$119.99~~» · «te queda en» · **$99.99** · «+ ITBMS» |
| s4 | Y la King negra, de ciento treinta y nueve noventa y nueve a ciento veintinueve noventa y nueve. | King negra (texto crema) | igual que s3 con $139.99 → $129.99 |
| s5 | La Queen también en blanco, negro | Queen blanca | «la Queen también en» · «BLANCO» · «NEGRO» (cada uno entra con su palabra) |
| s6 | y rosado, al mismo precio. | Queen rosada | «ROSADO» · «MISMO PRECIO · $109.99 + ITBMS» |
| s7 | cierre fijo | cierre | logo, horario, WhatsApp, sitio |

Lecciones de ese video: (1) los colores de una misma cama no llevan una escena cada uno: «negro» solo duraba 0,28 s y se unió a «blanco»; (2) el precio anterior de cada grupo salió de una fuente distinta y se dijo cuál (Queen: precio del sistema de hoy mismo y Excel de los jefes; Full rosada: venta del 3 de diciembre a $119.99; King negra: Excel de los jefes); (3) con precios viejo/nuevo en una misma escena, cada pieza entra con su palabra y se apilan con `pila()`.

## Tono

- Frases cortas; tuteo; sin superlativos ni gritos. «Hoy te queda en…», «Pasa por la tienda…».
- Prohibido: «remate», «¡¡CORRE!!», «última oportunidad», «solo hoy», «imperdible» (no hay datos que lo sostengan).
- Navidad: la frase puente aprobada es «Para que esta Navidad despiertes en un cuarto nuevo».
- Un dato real por escena (cabecero, tela, listones, color), no una lista.
