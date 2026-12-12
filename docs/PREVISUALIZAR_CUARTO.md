# Previsualiza tu cuarto (`dcasa_cuarto`)

> Estado (2026-12-09): **construido y probado, APAGADO y SIN desplegar.** La dueña pidió no abrirlo al público hasta
> probarlo bien («me parece bien crear esta nueva sección y no tirarlo a producción hasta que lo testeemos bien»).
> Falta lo que solo ella puede dar: la llave de Meta, las claves de Turnstile, 10 fotos de cuartos con permiso y su «sí» a
> las capturas. Ver «Lista para lanzar» abajo.

## Qué es

En la tienda, el cliente sube la foto de su cuarto, elige una de nuestras camas **publicadas** y ve cómo quedaría. La
imagen sale con el aviso «Imagen ilustrativa generada con IA. Colores, tamaño y proporciones pueden variar. Confirma las
medidas con nosotros.» y con estos botones: el **principal** (lleno, azul) es **Agregar al carrito** y, ya agregada la cama,
**Ir a pagar** (ver «El botón principal es comprar»); y los **secundarios** (de contorno): **Pedirla por WhatsApp** (mensaje
armado con el nombre, el enlace y «lo vi en Previsualiza tu cuarto»), **Probar otra cama**, **Descargar** y **Compartir**.

El nombre que ve el cliente es **«Previsualiza tu cuarto»** (la dueña descartó «Míralo en tu cuarto» por poco literal).
Vive en una sola constante: `NOMBRE` en `models/cuarto.py`.

Dónde sale (solo con el modo «Público»): una opción en el menú principal y un botón en la ficha de cada cama marcada.
La página es `/previsualiza-tu-cuarto` (con `?producto=<id>` llega con la cama elegida).

## Cómo funciona (de punta a punta)

1. **El navegador** (`static/src/js/cuarto.js`): elegir cama (foto, nombre, precio; buscador y chips Twin/Full/Queen/King),
   tomar o subir la foto (se achica a 1024 px en el teléfono), casilla de consentimiento (18 años, uso de la foto,
   borrado a las 24 h, enlace a `/privacidad`), mensaje de espera y resultado.
2. **Odoo** (`models/cuarto.py`, todo se decide aquí): modo (apagado / solo administradores / público) → producto
   (publicado en este sitio, de una categoría habilitada y con la casilla «apto»; llega como número, nunca como texto) →
   foto (base64, ≤ 1,5 MB, JPEG/PNG/WebP por los bytes, ≥ 320 px; se vuelve a guardar **sin EXIF**) → topes → IA → revisión
   liviana → guardado temporal.
3. **Worker de Juan** (`juan/src/odoo-panel-cuarto.ts`, `POST /odoo/cuarto`): revisa el cuarto con el lector de imágenes
   de Workers AI (un registro cerrado: ¿interior?, ¿gente?, ¿piso?, ¿oscura?, ¿de lado?) y, si sirve, pide la edición a
   **Muse Image** de Meta con instrucciones **fijas** (la foto del cuarto como imagen 1 y la del producto como imagen 2).
   Un cuarto que no sirve **no se manda a Meta**.
4. **Revisión liviana** (`models/guardia.py`, solo Pillow): rechaza «la cama no se puso», «se redibujó el cuarto», «dos
   camas» y «de otro color». Si no pasa: **un segundo intento** (otra petición del navegador, para no pasar del minuto por
   llamada) y, si tampoco, **nunca se muestra** la imagen: sale un mensaje claro con salida.
5. **Guardado temporal** (`models/almacen.py`): con R2, en `visualizador/<clave>/antes|despues` (fuera de los adjuntos de
   Odoo y de las copias de la base); sin R2 (CI, desarrollo), en la tabla. Un cron cada hora borra lo vencido (24 h de
   fábrica, ajustable de 1 a 72).

### Lo que NO es

- **No garantiza la cama al píxel.** Muse Image no tiene máscara ni `input_fidelity` y avisa que puede redibujar lo que
  recibe. Es una ilustración «lo más fiel posible» (la dueña lo aclaró: no tiene que ser idéntica, y funciona con
  fotos de producto en fondo blanco, de otro color o ambientadas). La página lo dice siempre.
- **No toca** el carrito, el pago (Yappy/tarjeta), Mi cuenta, el chat de Andrés, precios, inventario ni lo publicado.

## Extras opcionales para pedirle la imagen a Muse (`MUSE_EXTRAS`, 2026-12-11, apagados de fábrica)

La app de la dueña (Agents-Office, `media/motores-core.mjs`, función `meta`) le pide a Muse tres cosas que nosotros no mandamos:
el tamaño según la proporción de la foto, la fuerza del razonamiento y el formato de salida. Nosotros mandamos un formulario con
**solo** `model`, `prompt`, `n` e `image[0]`, `image[1]` (lo que documenta la guía de Meta) porque un intento con campos de más dio
**400 en producción el 10 dic** sin que se sepa cuál campo fue. Por eso los tres extras son **opcionales, de uno en uno y vienen
apagados**: sin la variable, la petición es idéntica a la de siempre (una prueba lo exige).

**Cómo se prenden.** Variable del Worker de Juan `MUSE_EXTRAS` (tipo *Text*, o JSON si se prefiere, en el panel de Cloudflare como las demás de
`docs/JUAN.md` §5; **no** está en `wrangler.jsonc`, así que un despliegue no la pisa). Acepta una lista
(`size, reasoning_strength=low, output_format`), un arreglo JSON (`["size","output_format"]`) o un objeto JSON
(`{"size": true, "reasoning_strength": "high"}`). Lo que no se entiende (un nombre que no existe, un valor fuera de la lista, un JSON
roto) se **ignora** y deja un aviso en el registro. Para apagarlos: borrar la variable.

| Extra | Qué manda | Detalle |
|---|---|---|
| `size` | `"1365x1024"` etc. | Se lee el ancho y el alto de la foto del cuarto (de su cabecera: JPEG, PNG o WebP; Odoo ya la giró y le quitó el EXIF) y se busca la proporción más cercana de una **tabla fija** (la `SIZE` de Agents-Office: 1:1, 4:5, 3:4, 9:16, 16:9, 4:3, 3:2, 2:3, 21:9). Solo se manda si la foto está a **6 % o menos** de esa proporción; si no se puede leer o no se parece a ninguna, no se manda y sale como hoy. El 6 % es menos de la mitad del 12 % que admite la revisión de Odoo (`guardia.UMBRALES['encuadre']`: una prueba lee ese número), para que la imagen que vuelva no sea rechazada por «cambió el encuadre». |
| `reasoning_strength` | `high` (o `low`) | Con `high` Muse refina en varias pasadas: puede tardar más (ver «Plazo»). Nombrado sin valor vale `high`, como en Agents-Office. |
| `output_format` | `webp` (o `png`, `jpeg`) | Nombrado sin valor vale `webp`. Odoo abre el resultado con Pillow (`guardia.preparar_resultado`) y lo guarda siempre como JPEG, así que el formato que devuelva Muse no cambia lo que ve el cliente. |

**Red de seguridad contra el 400.** Si Muse contesta **400** y se habían mandado extras, el Worker repite **una sola vez sin extras**
(exactamente la petición de siempre). Un 400 no se cobra y es rápido, pero el reloj es el mismo: la repetición usa lo que queda de
`PLAZO_CUARTO_MS` (misma señal de corte; nunca se estira) y se cuenta **una sola llamada cobrada** (la del segundo intento, si sale
bien). Solo el 400 repite: un 429/402 (límite o saldo), un 5xx o una red caída no. Nunca más de una repetición. En el registro del
Worker (sin nada del cliente: ni foto, ni medidas, ni texto) queda:

- `Muse Image contestó 400 con extras (size(4:3), reasoning_strength=high, output_format=webp); se repite una vez sin extras: <lo que dijo Meta>`
  → de aquí sale **cuál campo molesta**: se quita de `MUSE_EXTRAS`.
- `Muse Image contestó 200 en N ms SIN extras (se cayó a lo básico)` o `… con extras (…)`: cuánto tardó (la medición de abajo).
- `no se manda size (…)` / `MUSE_EXTRAS no tiene ningún extra que se entienda …`: lo que no se pudo cumplir.

**Plazo.** El Worker contesta antes de `PLAZO_CUARTO_MS` = 45 s (la revisión del cuarto se come hasta 10 s; Muse tiene el resto, ≈ 35-44 s) y Odoo espera
55 s (`TIMEOUT_CUARTO`). **No se estiró** nada: Odoo, el navegador y el borde no esperan más. Con `reasoning_strength=high` Muse puede
tardar más; si no alcanza, el cliente recibe «ahora no podemos» (la llamada se cuenta como posiblemente cobrada) y hay que apagar ese
extra. Agents-Office le da 300 s a Muse porque su cola es de segundo plano: **aquí no se puede**.

**Qué hay que medir con la llave real en la tienda de prueba** (no se pudo: no hay llave en estas pruebas, y nunca se llama a Meta
desde ellas). Modo «Solo administradores», 10 fotos × 5 camas como en la fase 1, una configuración a la vez:
1. **Vacía** (la de hoy): cuánto tarda Muse (`contestó 200 en N ms` solo sale con extras; sin extras, ver la duración de la petición en el
   registro de Cloudflare), la proporción y el peso de la imagen que devuelve.
2. **`size`**: ¿Muse contesta 400? ¿devuelve la proporción pedida? ¿la imagen sale sin recortar el cuarto y pasa más veces la revisión de Odoo?
3. **`output_format`**: ¿acepta el campo en un formulario `multipart`? (Agents-Office lo manda en JSON.) ¿Pesa menos?
4. **`reasoning_strength=high`**: el `N ms` de cada llamada (mediana y el peor caso); si el peor pasa de unos 30 s, **no se enciende**
   (o se usa `low`). ¿Cambia lo que cobra Meta por imagen? (si cambia, se ajusta «Costo por llamada» en Ajustes antes de abrir.) ¿Mejora
   cuántas pasan la revisión?
5. Cualquier **400**: leer la línea del registro de arriba y quitar solo el extra culpable.
Todo lo que sobreviva se pone en `MUSE_EXTRAS`; lo demás se queda apagado.

## Reglas de seguridad (y quién las cumple)

| Regla | Dónde se cumple | Prueba |
|---|---|---|
| Solo productos publicados, aptos y de categoría habilitada; el producto llega como número | `_producto_elegible` | `test_solo_productos_publicados_…`, `test_el_producto_es_un_numero_…` |
| Ningún texto del cliente llega a la IA | `_dcasa_generar` solo recibe números y la foto; el Worker arma el cuerpo con instrucciones fijas | `test_ningun_texto_del_cliente_llega_a_la_ia` (Odoo) y la del Worker |
| Búsqueda web y terminal de Muse apagadas | `TOOL_ENABLEMENT` en el Worker | `odoo-panel-cuarto.test.ts` |
| Topes por persona (5 sin cuenta / 15 con cuenta), por conexión (30), total del día (300) | `_reservar`, con candado y en su propia transacción | `test_tope_por_…` |
| Tope de gasto del mes (10 USD de fábrica): al llegar **se apaga solo y avisa por Telegram** | `_apagar_por_tope` | `test_al_llegar_al_tope_del_mes_…` |
| Interruptor y modo «solo administradores» | `_activa_para` | `test_nace_apagado_…`, `test_solo_administradores_…` |
| Fotos borradas a las 24 h, sin entrenar con ellas | cron + regla del bucket | `test_las_fotos_se_borran_al_vencer` |
| Las huellas (visitante, conexión, cuenta) no guardan IP ni sesión; se borran al día siguiente | `huella` + `_cron_limpiar` | `test_las_huellas_…` |
| Solo imágenes razonables; lo que no es un cuarto se rechaza | Odoo (bytes, tamaño) + Worker (lector) | `test_la_foto_se_valida_por_los_bytes` |
| Fidelidad (la guardia) | `models/guardia.py` | `test_guardia.py` |
| Las llaves nunca en el navegador ni en el repositorio | `META_AI_API_KEY` es un secreto del Worker | — |
| Bots: Turnstile en `/generar` (si hay claves) | `controllers/main.py`, `static/src/js/cuarto.js` | `test_con_turnstile_sin_token_bueno_…` |
| El borde frena ráfagas por IP (4/min) y no guarda nada de esto | `edge/src/bots.ts` (cubeta `cuarto`), `NEVER_CACHE_PREFIXES` | `edge/test/previsualiza-cuarto.test.ts` |

Los ajustes viven en **Sitio web › Previsualiza tu cuarto** (Gerencia y administradores): modo, categorías habilitadas
(de fábrica solo «Recámaras»; para sumar colchones u otras se agregan ahí y se marcan los productos), proveedor, horas de
guardado, topes, costo por llamada, y «cómo va» (vistas de hoy y del mes, cómo terminaron, gasto del mes, clics en «Agregar al carrito» y
«Pedirla por WhatsApp», productos más vistos). El botón «Marcar las camas publicadas como aptas» marca de una vez las camas ya publicadas.

## Lista para lanzar (en orden; nada se abre al público sin el «sí» de la dueña)

1. **Lo que pone la dueña** (ella pega los secretos en el panel de Cloudflare; yo nunca los pido ni los veo):
   - Secreto `META_AI_API_KEY` del Worker de Juan (la misma llave de Meta que ya usa Juan: debe tener habilitada la API de
     imágenes **Muse Image**; Panamá no está en la lista de países restringidos, pero no está confirmado que esté
     habilitado: se comprueba con la prueba de la fase 1).
   - Claves de **Turnstile** del sitio (Odoo › Sitio web › Ajustes). Sin ellas, la página funciona pero sin protección de
     bots (el borde y los topes siguen).
   - **R2**: confirmar que `dcasa_adjuntos_r2` tiene credenciales y **agregar una regla de vencimiento al bucket para el
     prefijo `visualizador/` de 1 día** (red de seguridad del borrado; el exacto lo hace el cron).
2. **Desplegar Juan** (el endpoint `/odoo/cuarto` es nuevo) **y Odoo** con la receta de siempre (`docs/DESPLIEGUE.md`):
   CI a staging → capturas → «sí» → PR → Desplegar. El módulo nace **apagado**.
3. **Prueba de fotos reales (fase 1, antes de abrir nada).** Con el modo «Solo administradores»: **10 fotos de cuartos
   reales (con permiso de quien las da, sin personas y sin guardarlas en el repositorio) × 5 camas = 50 vistas** (≈ 0,50 USD
   de Muse). Se miden: cuántas pasan la revisión, cuántas necesitan el segundo intento, cuántas se rechazan, y se
   **entregan las 50 imágenes a la dueña para que las mire**. Con eso se afinan las instrucciones del Worker
   (`INSTRUCCIONES_MUSE`) y los umbrales de `guardia.UMBRALES`, y se compara contra otro proveedor si Muse no alcanza
   (`PROVEEDORES` es una lista de un solo elemento a propósito: sumar otro es un cambio chico y probado).
   *Todavía por confirmar con una llave real:* el formato exacto de la respuesta de Muse (el Worker acepta
   `data[0].b64_json` o una dirección) y que `tool_enablement` se respete. Aquí mismo se mide qué extras de `MUSE_EXTRAS` (tamaño,
   razonamiento, formato) conviene prender: ver «Extras opcionales para pedirle la imagen a Muse».
4. **Texto de privacidad**: la dueña (y el abogado) aprueban la sección de abajo; recién ahí se publica en `/privacidad` con
   el ancla `id="previsualiza-tu-cuarto"` (la casilla de la página ya apunta a `/privacidad#previsualiza-tu-cuarto`).
5. **Abrir al público**: Sitio web › Previsualiza tu cuarto › Modo «Público». El menú y los botones aparecen solos.
6. **Apagarlo rápido**: el mismo selector en «Apagado» (también se apaga solo al llegar al tope del mes). Con el módulo
   apagado, la página dice que ahora no está disponible y lleva a WhatsApp.

## Costo (estimado; se confirma en la fase 1)

- **Muse Image:** 0,01 USD por imagen (precio publicado por Meta). Por **1.000 vistas**: ≈ **10 USD** si todas salen al primer
  intento y hasta ≈ **20 USD** si todas necesitan el segundo. El tope del mes (10 USD de fábrica) frena el gasto.
- **Revisión del cuarto (Workers AI):** una lectura por vista; el costo por imagen **no está medido todavía** (la fase 1 lo
  mide; Costos de IA lo muestra aparte, como lo de «Busca con una foto»). No se inventa una cifra.
- **R2:** fotos de unos cientos de KB por 24 h: centavos al mes.
- Una vista **rechazada** (foto que no sirve) no llama a Muse: solo gasta la lectura del cuarto.

## Propuesta de texto para `/privacidad` (NO publicado; necesita el visto bueno de la dueña y del abogado)

> **Previsualiza tu cuarto**
>
> Si usas «Previsualiza tu cuarto», nos compartes una foto de tu habitación. La usamos **solo** para mostrarte cómo se vería
> la cama que elegiste; no la usamos para nada más, no la publicamos y no la vendemos.
>
> - **Quién puede usarlo:** personas de 18 años o más. Por favor, **sube fotos donde no aparezca nadie.**
> - **Qué hacemos con la foto:** para armar la imagen, la enviamos a un proveedor de inteligencia artificial (Meta, con su
>   modelo Muse Image) y la revisamos con un servicio de Cloudflare, el mismo que aloja nuestro sitio. Les pedimos usarla
>   únicamente para esta función. *[El abogado debe confirmar los términos de Meta sobre retención y entrenamiento: hoy
>   Meta documenta que el modo estándar no se usa para entrenar, pero no publica un plazo de retención.]*
> - **Cuánto la guardamos:** tu foto y el resultado se **borran automáticamente a las 24 horas**. Antes de guardarla le
>   quitamos los datos ocultos (ubicación y cámara).
> - **Qué anotamos:** que se hizo una previsualización (la fecha, la cama elegida y si saliste a comprar o a WhatsApp) para
>   cuidar el servicio y contar cuántas se hacen. No anotamos tu nombre ni tu foto. Para poner un límite justo por persona
>   usamos una marca que se borra al día siguiente.
> - **La imagen es una ilustración hecha con IA:** los colores, el tamaño y las proporciones pueden variar. Confirma las
>   medidas con nosotros antes de comprar.
> - **Tus derechos:** puedes pedirnos que borremos lo que tengamos escribiendo a info@dcasapty.com (conforme a la Ley 81 de
>   2019).

## Auditoría independiente (2026-12-09)

Un revisor que no vio la construcción la auditó en frío. Las pruebas pasaban, pero tres hallazgos **altos** las esquivaban porque
simulaban la capa que fallaba. Quedaron arreglados, cada uno con una prueba que falló antes:

1. **Las imágenes de Muse se perdían en silencio:** `_pedir` ignoraba respuestas de más de 256 KB y casi toda imagen pesa más;
   la función habría fallado casi siempre, Meta cobrando sin que Odoo lo anotara (el tope del mes ciego). Ahora esta ruta
   admite hasta 8 MB y una respuesta vacía con 200 cuenta una llamada.
2. **Turnstile no funcionaba:** la página nunca mandaba el token. Ahora la página trae el widget (si hay claves), manda el token
   y el servidor lo exige en `/generar`; `/reintentar` exige la clave de una vista ya verificada. El módulo depende de
   `website_cf_turnstile`.
3. **Bomba de descompresión:** un PNG liso de 280 KB llegaba a ~1 GB de memoria. Ahora se rechaza por tamaño (24 MP) antes de
   abrirlo y el semáforo de «dos a la vez» cubre también la decodificación.

También: sin R2 las fotos **no** caen en la base (solo en pruebas/desarrollo, o con `DCASA_CUARTO_PERMITE_DB=1`); `?producto=²`
ya no da error 500; `/reintentar` acepta cuerpos de a lo más 4 KB.

**Pendiente a propósito (bajo / aceptado):**
- Cambiar la cookie de sesión anula el tope «por persona» (5): el freno real sin cuenta es el de la conexión (30), el total del
  día (300) y el gasto del mes, más Turnstile. Con IPv6 se puede rotar entre redes.
- Un atacante constante puede ocupar los 2 cupos simultáneos del proceso y hacer que otros reciban «ahora no podemos»;
  Turnstile y el borde (4 por minuto por IP) lo encarecen, no lo eliminan.
- Dos `/reintentar` simultáneos con la misma clave pueden hacer una llamada extra a Muse (centavos).
- Si Meta falla con red/5xx no se anota costo (Meta no suele cobrar fallos).
- La foto que sube el cliente puede traer texto escrito: llega a Muse como imagen (no como instrucción nuestra). La revisión
  liviana no detecta texto ni imágenes inapropiadas; el lector de Workers AI las rechaza antes de mandarlas a Meta.
- Gerencia puede leer el registro (con la clave de la vista) y por tanto abrir una foto durante las 24 h.

## Segunda auditoría: diseño en el celular y experiencia (2026-12-09)

La dueña pidió revisar el trabajo y la primera auditoría con foco en el celular. El revisor abrió la página en un Odoo local
a 390, 360 y 320 px (y acostado), recorrió el camino completo con capturas, y encontró tres fallos graves de experiencia
que ninguna prueba veía. Todos arreglados, cada uno con una prueba que falló antes (incluida una prueba en un navegador
de verdad, `tests/test_navegador.py`, que recorre el camino del cliente):

| Hallazgo | Arreglo |
|---|---|
| **La lista de camas eran ~9 pantallas** antes del paso 2 (una cama por fila; el `height="256"` de la imagen ganaba al `aspect-ratio`) | Dos camas por fila en el teléfono, imagen 4:3 con `height: auto`. Elegir una cama cierra la lista y deja «Elegiste X · Cambiar cama»; si llega elegida desde la ficha, la lista llega cerrada. El paso 2 quedó a ~550 px (antes 7.500–9.000) |
| **Los errores salían abajo, tapados por el botón de WhatsApp**, y el de la foto lejos de los botones de foto | Cada mensaje junto a lo que lo causó, la pantalla baja hasta él y le da el foco; si menciona WhatsApp trae el enlace; espacio abajo para el botón flotante |
| **El resultado mostraba primero el «antes»**; el «después» y el aviso de IA, más abajo | «Así quedaría»: primero el «después» (cabe entero, también acostado), el aviso de IA debajo, los botones y al final la foto original pequeña |
| La espera (hasta ~2 min) decía «hasta un minuto», sin cancelar | Dice en qué va («Un intento más…»), «hasta 2 minutos», **Cancelar**, diálogo modal (`inert` en lo de atrás). Si la red se corta tras el primer intento, el siguiente toque retoma esa vista con `/reintentar` sin gastar otra |
| «Compartir» en iPhone terminaba descargando | La imagen se baja antes del toque y `navigator.share` se llama enseguida; si no comparte archivos, comparte el enlace |
| El enlace de privacidad iba a una sección inexistente y, al tocarlo, se perdía la foto | Abre aparte y lleva a «Inteligencia artificial» de /privacidad (la sección propia sigue esperando el sí de la dueña y el abogado) |
| Dos botones llenos (Comprar y WhatsApp), contra la regla de un solo CTA | **WhatsApp es el único botón lleno**; Comprar, Probar otra cama, Descargar y Compartir de a dos por fila |
| «Probar otra cama» volvía a la misma cama y pedía la foto otra vez | Va a la lista con la **misma foto** (`?desde=<clave>`; solo para la misma persona: sesión o cuenta, y mientras no venza) |
| El botón de enviar estaba apagado sin decir por qué; tocarlo antes de que cargue el JS daba error 405 | Siempre se toca y dice qué falta; sin JS el formulario es GET y solo recarga con la cama elegida |
| Si Turnstile fallaba, decía «revisa tu internet» | «No pudimos confirmar que eres tú. Toca el botón otra vez.» (estado `no_verifica`); 60 s para el desafío; el widget con la acción `previsualiza_cuarto` |
| Textos y detalles | HEIC/foto que no abre: «Tómala de nuevo con Tomar una foto…»; `alt=""` en las cartas (el nombre se leía dos veces); el encabezado fijo ya no tapa los títulos (`scroll-margin-top`); el botón de la ficha mide 44 px |

Y de la parte de seguridad que el revisor dejó anotada:
- El Worker corta la imagen de Muse si pasa de 5 MB (en base64 cabe en los 8 MB con que Odoo lee) y no la lee entera si
  anuncia más; desde que Muse contesta 200 todo fallo posterior cuenta la llamada (Meta ya cobró); la descarga no sigue
  redirecciones.
- `/reintentar` después de la medianoche ya no dice «esa foto no la pudimos abrir»: se reconoce con la sal de ayer.
- La sal del día se crea con el cerrojo de «Busca con una foto» tomado (ya no chocan al crearla).
- La prueba de Turnstile que pasaba también con el código viejo: ahora la prueba del navegador comprueba que la página
  manda el token y la acción.

Capturas (base local de prueba, nada real): el antes en `pagina-*.png` / `resultado-*.png` y el después en `despues-*.png`
de la carpeta temporal de la sesión; se rehacen con `ux/despues.js`.

## Pruebas de carga, de red y auditoría final (2026-12-10)

La dueña pidió «haz lo que tú puedas de tu lado» con las pruebas que faltaban, y una última auditoría de todo (experiencia,
responsive, diseño, estructura, vistosidad). Se probó con un Odoo local de un solo proceso (`workers = 0`, como producción)
y una IA falsa que tarda 3 s y dibuja la cama sobre la foto subida. Nada salió a internet ni se gastó.

**La prueba de carga encontró una falla grave que ninguna prueba veía:** en el servidor de verdad **todas** las vistas
terminaban en «Ahora no podemos». La foto se guardaba en otra transacción que no veía la fila de la vista (aún sin
confirmar) y la base la rechazaba por llave foránea. Las pruebas de Odoo corren todo en una sola transacción y lo
escondían. Arreglo: `_dcasa_guardar` abre su propio cursor y la fila de la vista ya está confirmada cuando llega;
`tests/test_transacciones.py` lo reproduce con cursores de verdad.

| Prueba | Resultado |
|---|---|
| 20 personas a la vez | 6 listas y 14 «Hay mucha gente probando ahora mismo» (antes: «Ahora no podemos»); ninguna espera pasa de ~7 s |
| Una persona, 7 seguidas | 5 listas y luego el aviso del límite del día |
| 12 en tandas de 2 | 12 listas |
| Vista y «Busca con una foto» a la vez, sin sal del día | Sin errores; una sola sal |
| 10 a la vez con tope del mes de US$0.03 | Exactamente 3 listas, gasto 0.03, y la herramienta se apagó sola |
| Internet 4G simulado (iPhone 13) | Página lista para usar en ~8.5 s; de tocar el botón al resultado con imágenes, ~5.4 s (IA falsa de 3 s) |
| Internet 3G simulado | Página lista en ~24 s (ver el dato aparte); de tocar al resultado, ~10.6 s |
| Foto de 4000×3000 con rotación | Se achica en el teléfono a 768×1024 (~193 KB) en menos de 1 s y llega derecha |
| Foto HEIC que el teléfono no abre | «Esa foto no la pudimos abrir. Tómala de nuevo con «Tomar una foto»…» |
| Accesibilidad automática (axe-core) en la página, con un aviso y en el resultado | 0 fallas |
| Se corta la red a mitad de la espera | «No pudimos conectarnos…», la capa se quita y el siguiente toque termina |
| Compartir en un navegador que no comparte | Descarga la imagen |

Cupos: 3 vistas a la vez y hasta 3 esperando su turno (máx. 15 s); la espera del navegador es de 90 s (debajo de los 100 s
en que Cloudflare corta).

**Auditoría final.** Arreglado, cada cosa con una prueba que falló antes:

| Hallazgo | Arreglo |
|---|---|
| Con todo el catálogo, el paso 2 quedaba a decenas de pantallas | Se ven 8 camas y «Ver más camas (N)»; buscar mira todas |
| Quien recibía el enlace del resultado veía y bajaba la foto original del cuarto | El «antes» solo lo ve quien lo subió (404 para los demás); el enlace solo lleva la imagen con la cama |
| `/reintentar` repetido (corte de red, Cancelar) podía llamar dos veces a la IA o perder un resultado ya pagado | El segundo intento se toma en la base de una vez (`UPDATE … RETURNING`); si ya terminó, contesta lo que salió; si está en curso, «Todavía estamos terminando tu imagen…» |
| Una página de error del servidor decía «revisa tu internet» | Dice «Ahora no podemos hacerlo…» (la red sí funcionó) |
| Atrás desde el resultado volvía a la lista entera | La dirección guarda la cama elegida; vuelve con «Elegiste X» |
| El botón flotante de WhatsApp tapaba botones y mensajes | No se muestra en estas páginas (ya tienen su WhatsApp) |
| Precios sin «+ ITBMS» y nombres en mayúsculas de inventario | Como en la tienda: nombre del cliente, precio en Oswald azul y «+ ITBMS» |
| Imágenes de las cartas borrosas en pantallas finas y con franjas | `srcset` con la de 512 px y fondo blanco |
| Teléfono acostado: del resultado se veía una franja | La imagen cabe entera en la pantalla |
| Títulos de los pasos en Anton mezclado | Oswald en caja alta; el paso 3 dice «Confirma y mira» |
| Casilla del consentimiento pequeña; texto confuso | Todo el renglón se toca; «Tengo 18 años o más y acepto que mi foto se use solo para esta previsualización…» |
| La clave de la vista podía viajar a otros sitios en el `Referer` | `Referrer-Policy: no-referrer` |
| La página bajaba la foto entera de R2 solo para ver si existía | Lo comprueba sin bajarla (`_puede_reusar`) |

**Quedan para que la dueña decida (diseño, con capturas):** el resultado en computadora a dos columnas, un control
«antes/después» deslizable, una franja de 3 pasos al inicio, la espera con su propia foto, el botón de la ficha debajo del
precio, y si el botón de WhatsApp del resultado dice «Pedirla por WhatsApp» o el de la marca, «Escríbenos por WhatsApp» (el
principal del resultado ya no es WhatsApp: ver «El botón principal es comprar»).

**Dato aparte:** en 3G la página tarda ~24 s en estar lista porque baja ~4.2 MB, igual que `/shop` (4.5 MB): son los
archivos comunes del sitio (JS 2.5 MB, CSS 1.1 MB, traducciones 0.4 MB), medidos en local **sin compresión**; en
producción Cloudflare los comprime. Esta herramienta no suma peso propio que se note.

**Regresión de los módulos vecinos** (`website_dcasa`, `dcasa_buscar_foto`, `dcasa_conversaciones`; 2343 pruebas):
una prueba de `website_dcasa` contaba los menús y fallaba con este módulo instalado, porque «Previsualiza tu cuarto»
existe aunque esté escondido. Arreglada para contar solo los visibles. Las demás que fallaron en esa corrida parcial son
del arranque: tres necesitan `dcasa_tienda_borde`, que no estaba instalado, y la del pago en el celular pasa sola.

**No se pudo probar desde aquí:** Safari/iPhone de verdad (solo hay Chromium; se emuló el iPhone 13) y la IA real (falta la
llave de Meta).

## Auditorías 4 y 5: seguridad y dinero, y diseño (2026-12-10)

La dueña pidió «repite dos auditorías más». Dos revisores en frío, cada uno por su lado: uno de seguridad, privacidad y
dinero (4) y otro de experiencia, responsive y diseño (5, con capturas en 390 px, 360 px, teléfono acostado y computadora).
Lo arreglado lleva una prueba que falló antes.

**Auditoría 4 (seguridad y dinero):**

| Hallazgo | Arreglo |
|---|---|
| El píxel de Meta (si se enciende) podía cargar en estas páginas, con la clave de la foto en la dirección | `/previsualiza-tu-cuarto` entra en la lista de páginas sin píxel (`dcasa_meta_eventos`) |
| Una foto con un lado absurdo (p. ej. 9000 × 400) pasaba y se abría entera en memoria | Tope de 8000 px por lado y 16 MP, mirado en la cabecera ANTES de abrirla; los JPEG se decodifican ya achicados |
| Un EXIF roto en la foto del cliente decía «esa cama no está disponible» | Es «Esa foto no la pudimos abrir» (es de la foto, no del producto) |
| La foto del cuarto de una vista fallida (rechazada, no fiel, error) se quedaba 24 h | Se borra en el momento; solo se guarda si queda un segundo intento por hacer |
| Si la petición ya llevaba mucho (turno, R2 lenta), igual se llamaba a la IA aunque el cliente ya no esperaba | Pasados 30 s no se llama (no se paga lo que nadie vería); un segundo intento tarde queda para el próximo toque |
| Varias vistas en curso cerca del tope del mes podían **apagar la herramienta todo el mes** | El apagado solo cuenta el gasto real; si lo que falta es por las que están en curso, «Hay mucha gente probando ahora mismo» |
| El tope del mes se miraba con datos viejos de la petición | Se mira en una transacción propia, con el cerrojo de los topes, justo antes de llamar |
| El Worker que contesta «costo 0» (no llamó a Muse) igual se cobraba como una llamada | Si el Worker contesta, manda su costo; solo sin respuesta se cuenta una llamada por si acaso |
| El costo por llamada se podía poner en 0 (el tope del mes dejaba de cuidar) | Mínimo US$0.001 en Ajustes y en el código |
| El plazo de la foto se podía subir hasta 72 horas | Techo de 24 horas, como dice el consentimiento |
| Si R2 fallaba a mitad de guardar, podía quedar una foto en R2 sin fila (el cron no la borraba) | Primero la fila, después la subida (fuera de la transacción); si la subida falla, se borra la fila |
| La página del resultado bajaba la imagen de R2 solo para ver si existía | La comprueba sin bajarla |
| Repetir el enlace de «Comprar» o «WhatsApp» inflaba «Cómo va»; apagada, igual contaba | Un clic por vista, botón y navegador; apagada no cuenta y lleva a la tienda |
| Tras «Hay mucha gente», el siguiente toque gastaba una vista nueva | El navegador guarda la vista a medias y la retoma |
| Los registros del borde guardaban la clave de la vista | Se guardan como `/previsualiza-tu-cuarto/resultado/:token` (prueba en `edge/`) |

**Quedan, documentados (no son código de este módulo):**
- **Límite de velocidad en el borde:** el Worker del sitio no tiene una regla de Cloudflare (Rate Limiting) para
  `/previsualiza-tu-cuarto/generar`. Hoy frenan Turnstile, los topes por persona/conexión/día y el del mes. Ponerla es un
  ajuste del panel de Cloudflare: con el «sí» de la dueña.
- **Gasto de la revisión con Workers AI:** lo que cueste revisar la foto del cuarto con Workers AI no entra en el tope del
  mes (es centavos y tiene su propio límite en Cloudflare). Se mira en la fase de fotos reales.
- **El resultado no se revisa por contenido** (desnudos, texto, logos): Muse tiene sus filtros y la guardia mira que la cama
  esté y el cuarto siga igual, pero no hay un filtro propio. Se evalúa con las 50 fotos reales antes de abrirlo.

**Auditoría 5 (diseño):** el resultado ahora muestra el **precio con «+ ITBMS»** debajo del nombre; foco visible en todo
lo que se toca con teclado; buscador y medidas como píldoras; las fotos en dos columnas desde 576 px y «Tomar una foto»
escondido en computadora (no hay cámara de mano); avisos con borde y su ícono; los pasos que faltan dicen «· falta»;
«Prueba con tu cuarto» para quien recibe el enlace; la lista es un grupo de opciones para lectores de pantalla (flechas
para recorrer, Enter para elegir); Escape cancela la espera y lo de atrás no se puede tocar mientras tanto; una foto que el
navegador no puede mostrar se avisa antes de mandarla; el teléfono acostado ve el resultado entero. Siguen para que la
dueña decida con capturas: lo listado en la sección anterior, más el encabezado del sitio en el teléfono acostado y el
modo oscuro.

**Regresión atrapada al tomar las capturas:** el ajuste del teléfono acostado usaba `min(70svh, calc(…))` en el SCSS y
libsass no lo entiende: **todo el sitio** se quedaba sin estilos nuevos («Error de estilo»). Las pruebas no compilaban los
estilos; ahora sí (`test_los_estilos_del_sitio_compilan`, como en «Busca con una foto»). Arreglado con `unquote(...)`.
Nunca llegó a producción.

## Resultado a dos columnas en tablet y computadora (2026-12-10)

La dueña vio las capturas en computadora, tablet y celular y pidió «las dos columnas en computadora y tablet». Desde
768 px de ancho, el resultado va con la imagen a la izquierda (entera en la pantalla al abrir) y a la derecha el título,
la cama, el precio con «+ ITBMS», el aviso de IA, el botón principal y los demás botones, sin bajar; la foto de
«antes» y el aviso de las 24 horas debajo, a la derecha. En el celular no cambió nada. Pruebas en navegador a 1366,
810 y 390 px (`TestResultadoEn*`); las de computadora y tablet fallaban con el diseño anterior. Las capturas usan el
catálogo real en una base local y una cama pegada a mano en un cuarto dibujado (la IA real aún no está conectada).

**Aprobado por la dueña (2026-12-10): «Sí, lo apruebo».** Es el diseño de las páginas en los tres tamaños; no es el
«sí» a desplegar ni a la calidad de la IA, que se ve en la prueba con fotos reales.

## Rutas y piezas

`/previsualiza-tu-cuarto` (GET) · `/generar` (POST, con CSRF y Turnstile) · `/reintentar` (POST, con CSRF; exige ser de la misma persona) · `/resultado/<clave>` ·
`/imagen/<clave>/antes|despues` · `/ir/<clave>/comprar` (POST con CSRF: cuenta el clic y agrega al carrito; el GET de antes lleva a la
ficha) · `/ir/<clave>/whatsapp` (GET: cuenta el clic y redirige). La clave es secreta y
aleatoria (`secrets.token_urlsafe(24)`); sin ella no se ve nada, y vencida (24 h) tampoco.

Modelos: `dcasa.cuarto` (lógica, abstracto), `dcasa.cuarto.uso` (el registro, sin la foto; 90 días), `dcasa.cuarto.imagen`
(la foto temporal), `dcasa.cuarto.ajustes` (la pantalla). Parámetros: `dcasa_cuarto.*` (`modo`, `categorias`, `proveedor`,
`retencion_horas`, `sin_cuenta`, `con_cuenta`, `conexion`, `total_dia`, `tope_mes_usd`, `costo_por_llamada_usd`).

Lecciones de la construcción (las pruebas las encontraron): sumar con SQL sobre una columna que nace `NULL` deja el total en
`NULL` (por eso `costo_usd` nace en 0 y se suma con `COALESCE`: el gasto del mes nunca se contaba); la vista en curso ya
cuenta una llamada en el gasto, no se suma otra al revisar; los topes abren su propia transacción (`registry.cursor()`), así
que las pruebas usan `registry_enter_test_mode()`.

## El botón principal es comprar (2026-12-11)

La dueña aprobó que, cuando sale la imagen, el botón principal sea **comprar** y no «Pedirla por WhatsApp» (la regla de la
marca: el llamado principal de compra es «Agregar al carrito» y luego «Ir a pagar»; WhatsApp vive en el pie y en Andrés).

- **Antes de agregar:** botón lleno azul **«Agregar al carrito»**. Es un formulario (funciona sin JavaScript) que hace POST con CSRF
  a `/previsualiza-tu-cuarto/ir/<clave>/comprar`. Esa ruta **cuenta el toque** (`clics_comprar`, una vez por vista y navegador,
  como siempre) y agrega **una unidad** de la cama al carrito de la tienda con la misma regla del «Agregar» de la portada
  (`/dcasa/carrito/agregar`): `website._dcasa_compra_directa` y `variante._is_add_to_cart_allowed()`. Si la cama tiene **medidas o
  colores por elegir** (o la tienda no deja comprarla así), no agrega nada y **lleva a su ficha** para elegirlos; la página lo avisa
  debajo del botón («Esta cama tiene medidas o colores para elegir…»).
- **Después de agregar:** vuelve a la misma imagen, que dice «Listo: esta cama ya está en tu carrito.» y cambia el botón lleno a
  **«Ir a pagar»** (lleva a `/shop/cart`, donde está el resumen y «Finalizar compra»). Se decide mirando el carrito real (no la
  dirección): también sale así si la cama ya estaba en el carrito.
- **WhatsApp** quedó como botón **secundario** (de contorno), `Pedirla por WhatsApp`, igual que antes en lo demás: mensaje armado y
  conteo `clics_whatsapp`. Solo se abre con GET.
- El GET de `/ir/<clave>/comprar` (el viejo «Comprar ahora») se queda y lleva a la ficha, sin tocar el carrito: un GET nunca cambia
  el carrito.
- `static/src/js/cuarto.js` (`DcasaCuartoAgregar`): al tocar, el botón queda deshabilitado y dice «Agregando…» (un segundo toque no
  suma otra unidad); si se vuelve atrás desde el carrito, regresa a su estado.
- **Pruebas:** `test_controlador.py` (botón lleno único, POST agrega y cuenta, sin CSRF se rechaza, variantes a la ficha, ya no
  elegible, «Ir a pagar» tras agregar) y `test_navegador.py` (`TestAgregarAlCarritoEnElNavegador` y las de tamaño de pantalla, que ahora
  miden el botón principal).

