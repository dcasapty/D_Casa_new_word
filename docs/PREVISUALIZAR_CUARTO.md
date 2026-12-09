# Previsualiza tu cuarto (`dcasa_cuarto`)

> Estado (2026-12-09): **construido y probado, APAGADO y SIN desplegar.** La dueña pidió no abrirlo al público hasta
> probarlo bien («me parece bien crear esta nueva sección y no tirarlo a producción hasta que lo testeemos bien»).
> Falta lo que solo ella puede dar: la llave de Meta, las claves de Turnstile, 10 fotos de cuartos con permiso y su «sí» a
> las capturas. Ver «Lista para lanzar» abajo.

## Qué es

En la tienda, el cliente sube la foto de su cuarto, elige una de nuestras camas **publicadas** y ve cómo quedaría. La
imagen sale con el aviso «Imagen ilustrativa generada con IA. Colores, tamaño y proporciones pueden variar. Confirma las
medidas con nosotros.» y con cinco botones: **Comprar ahora** (la ficha del producto), **Pedirla por WhatsApp** (mensaje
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
guardado, topes, costo por llamada, y «cómo va» (vistas de hoy y del mes, cómo terminaron, gasto del mes, clics en Comprar y
WhatsApp, productos más vistos). El botón «Marcar las camas publicadas como aptas» marca de una vez las camas ya publicadas.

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
   `data[0].b64_json` o una dirección) y que `tool_enablement` se respete.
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
- La primera petición del día puede chocar con «Busca con una foto» al crear la sal diaria (un 500 aislado).

## Rutas y piezas

`/previsualiza-tu-cuarto` (GET) · `/generar`, `/reintentar` (POST, con CSRF y Turnstile) · `/resultado/<clave>` ·
`/imagen/<clave>/antes|despues` · `/ir/<clave>/comprar|whatsapp` (cuenta el clic y redirige). La clave es secreta y
aleatoria (`secrets.token_urlsafe(24)`); sin ella no se ve nada, y vencida (24 h) tampoco.

Modelos: `dcasa.cuarto` (lógica, abstracto), `dcasa.cuarto.uso` (el registro, sin la foto; 90 días), `dcasa.cuarto.imagen`
(la foto temporal), `dcasa.cuarto.ajustes` (la pantalla). Parámetros: `dcasa_cuarto.*` (`modo`, `categorias`, `proveedor`,
`retencion_horas`, `sin_cuenta`, `con_cuenta`, `conexion`, `total_dia`, `tope_mes_usd`, `costo_por_llamada_usd`).

Lecciones de la construcción (las pruebas las encontraron): sumar con SQL sobre una columna que nace `NULL` deja el total en
`NULL` (por eso `costo_usd` nace en 0 y se suma con `COALESCE`: el gasto del mes nunca se contaba); la vista en curso ya
cuenta una llamada en el gasto, no se suma otra al revisar; los topes abren su propia transacción (`registry.cursor()`), así
que las pruebas usan `registry_enter_test_mode()`.
