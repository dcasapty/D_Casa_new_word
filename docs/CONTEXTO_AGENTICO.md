# Contexto agéntico: errores, incidentes y cómo se resolvieron

Para cualquier agente (o persona) que retome el trabajo en D'CASA. Se lee **antes de desplegar, tocar el arranque
(`docker/entrypoint.sh`), el borde (`edge/`) o los flujos de GitHub** — junto con `docs/LEEME_PRIMERO.md` (cómo se
trabaja con la dueña) y `docs/PRIORIDADES.md` (qué sigue). Casi todo lo que falló es de la misma familia: **código nuevo
sobre una base vieja**, o **una imagen distinta de la que se cree**. Lo marcado **(sin confirmar)** es una deducción de
los registros, no un hecho comprobado.

Armado el 2026-10-16 a partir de `docs/`, los commits y los registros de GitHub Actions (runs de «Desplegar» y de
«CI/CD»). Al terminar cada sesión con algo nuevo que aprender, se agrega aquí (incidente, falla de CI o trampa).

## Reglas que salen de todo esto

1. **«Sano» = la versión desplegada responde, la base está al día con su código y la prueba de humo pasó.** No basta un
   200. `/__edge/health` trae `version`, `base_al_dia` y `humo`; `esperar_salud.sh` los exige. Igual se abre el Inicio
   después de cada despliegue.
2. **El código y la base van juntos.** Código nuevo + base vieja = columnas que faltan (`UndefinedColumn`). Código viejo +
   base nueva = vistas con campos desconocidos, y con `-u` el código viejo **borra** columnas y tablas nuevas con sus
   datos. Nunca bajar una imagen sin restaurar antes la base.
3. **`app_version` es el SHA que construyó el CI** (el de la rama, el de la etiqueta de la imagen), nunca el del *squash*
   en `main`.
4. **Cloudflare activa el Worker antes que la imagen** y puede arrancar la instancia con variables de un arranque
   anterior: la versión que manda es la de la imagen (`/opt/dcasa/COMMIT`).
5. **Toda prueba con fechas congela el reloj** (Panamá es UTC−5: el día cambia a las 05:00 UTC).
6. **Todo método público nuevo va a la lista blanca** de `addons/dcasa_base/tests/test_superficie_rpc.py` con su motivo.
7. **Antes de explicarle a la dueña por qué dos cifras no cuadran, hacer la cuenta con los números de sus capturas y con
   el código que las calcula.** El 2026-10-16 se le dijo que el Inicio no contaba los pedidos viejos S00016–S00021; la
   cuenta (total de facturas − total del Inicio = $236.88, una sola factura sin pedido) mostró que sí los contaba, y hubo
   que corregirlo. Una explicación «razonable» sin la resta es una suposición.
8. **Si después del «sí» de la dueña cambia el código (por ejemplo, por una revisión), decírselo antes de unir a `main`.** El 2026-10-16 el «sí» fue antes de que la revisión independiente encontrara 5 fallas de dinero del bono; se desplegó lo corregido y se le explicó qué cambió antes de cerrar («Sí, termina»).
9. **Lo que corre en el Inicio, en un sondeo (`setInterval`) o en cada aviso del bus se mide con datos de tamaño real
   antes de subir (consultas, filas armadas y cuántas veces se llama por pantalla abierta), y lleva una prueba de que no
   crece con los registros.** No aplicarla a Conversaciones fue el incidente 9 (2026-12-08). El 2026-10-23 un acceso
   nuevo del Inicio y el panel de Bodega (cada minuto) hacían 1.500-1.800 consultas por carga y volvieron lento todo el sistema (incidente 6). En un
   servidor de ½ vCPU con un solo proceso de Odoo, una pantalla pesada frena a todas las demás.
10. **Cuando uno llama a otro (Odoo → Worker → IA), el que llama espera MÁS que el plazo del que contesta, y una prueba
   lo exige.** La varita («Sugerir», 2026-11-06): Odoo se rendía a los 25 s y el Worker no tenía plazo (Meta con
   herramientas tarda más), así que «a veces» la vendedora veía «el Worker no responde» mientras la IA seguía (y se
   pagaba). Ahora el Worker contesta antes de 42 s (`PLAZO_TOTAL_MS`, con el borrador o con un error claro) y Odoo espera
   55 (`TIMEOUT_SUGERIR`); `juan/test/odoo-panel-sugerir.test.ts` lee la línea de Python y exige el margen.
11. **Un fallo que la persona necesita ver no va en una notificación que se va sola**: queda en la pantalla, dice la
   causa en corto y ofrece «Reintentar». La dueña no pudo decir qué salía en pantalla porque el aviso duraba segundos.
12. **Antes de dar por «faltante» un dato del calendario, abrir la pieza completa** (`ficha_de_textos`): `ver_calendario`
   corta las descripciones. El 2026-12-09 una instrucción dejó fuera la Queen 805 de Reyes «porque no tenía precio»,
   y el precio sí estaba ($114.99, carrusel `p7c4bd99cbba1`). Con la misma idea: un precio de campaña se sigue hasta el
   campo que lo pinta (el combo de cada cama sale de `dcasa_combo`, que la campaña no toca).
13. **Lo que se hizo para producción lo dice la base, no el código.** «Previsualiza tu cuarto» «nacía apagada» en el código y estaba «pública» en producción
   (alguien guardó el modo). Antes de decirle al dueño que algo está apagado o encendido, leerlo en producción (solo lectura).
14. **Un valor puesto a mano en el panel de Cloudflare o de Odoo (`LIMITE_FRIOS_DIA`, «Personas nuevas por día») es deriva respecto al repositorio:** se anota en la bitácora el mismo día y el repositorio se pone igual,
   o el siguiente despliegue lo pisa.
15. **Al quitar o cambiar algo visible, `grep` de su texto en TODAS las pruebas del módulo y suite completa del módulo antes del informe** (la entrega grande falló por una prueba vieja que pedía lo que el dueño había quitado),
   y las pruebas de navegador, que el CI omite, se corren en local con Chrome. Los detalles, en «Lo que enseñaron las entregas del 10 y 11 de diciembre» (al final).
16. **Los *worktrees* de los agentes pesan lo que pesa el repositorio (unos 1.1 GB cada uno): se borran al terminar cada tanda.** El 2026-12-11 el disco de la sesión se quedó con 545 MB libres por 38 copias.
17. **Una etiqueta que viven dos pantallas se guarda en los dos lados y el espejo no rebota** (etiqueta de venta, 2026-12-20): todas las vías escriben por `_etapa_venta_poner` / `_za_etapa_venta_poner`, que solo tocan lo que cambia y marcan el contexto (`dcasa_za_etapa_desde_caso` / `_desde_chat`) para no volver al origen. Lo automático solo avanza la cadena de la compra; nunca pisa lo que puso una persona. Y `HttpCase.authenticate` BORRA la sesión anterior: para capturas con dos usuarios, `self.session = None` antes del segundo.

---

## Incidentes de producción

### 1. 2026-10-16 · Etapas 1 y 2: «Error de servidor» en el Inicio y en Conversaciones (el despliegue dijo «sano»)

> En notas y comentarios viejos este incidente sale como `#97`: era un número de una lista interna, **no** un issue
> de GitHub.

**Qué vio la dueña** (06:07–06:16 UTC, recién subidas las Etapas 1 y 2): «Error de servidor de Odoo» en el Inicio
(`dcasa.tablero`), en el panel de cada conversación y en todo lo que lee pedidos de venta. La traza decía
`psycopg2.errors.UndefinedColumn: column sale_order.dcasa_utilidad does not exist` (y `dcasa_sin_costo`).

**Qué pasó, con los datos que hay:**

1. El despliegue de las 05:47 (run 7 de «Desplegar», `app_version` `fbf375b0…`) subió el Worker y cambió la
   aplicación de contenedores a la imagen nueva («SUCCESS Modified application»). El chequeo de salud vio un 200 a
   las 05:49 y dijo «sano».
2. A las 06:14 la traza muestra el **código nuevo** (`tablero.py`, `_ganancia_de`) sobre una base **sin las
   columnas nuevas**: el arranque no corrió `odoo -u`.
3. Causa raíz: el arranque decidía actualizar comparando `dcasa.deployed_version` de la base con la variable
   `APP_VERSION`. Cloudflare puede arrancar (o reemplazar en un *rollout*) la instancia con las variables de un
   arranque anterior: la imagen nueva recibió la versión vieja, «coincidía», y no actualizó. Y el chequeo del
   despliegue aceptaba cualquier 200 (el de la instancia vieja o el de la nueva sin actualizar).
4. A las 06:16 un redespliegue con `app_version` = `5fa33f4…` (el *squash* de `main`) falló con
   `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE`: la etiqueta de la imagen es el SHA que construyó el CI (el de la rama), y
   ese de `main` no existe en el registro. El Worker nuevo igual quedó activo (Cloudflare activa el Worker antes que
   la imagen) y el registro de la aplicación mostraba otra vez la imagen anterior (`bf40605e…`).

**Cómo se resolvió (de raíz), en dos entregas:**

*Arreglo `3570c3a` (el que arregló producción el 2026-10-16, «Desplegar 9»):*

* La imagen sabe quién es: guarda su commit (`/opt/dcasa/COMMIT`) y la huella de su código (`/opt/dcasa/CODIGO`,
  Odoo + addons). El arranque usa la versión de la **imagen**, no la variable, y actualiza si la huella no coincide
  con la de la base (`dcasa.codigo_desplegado`).
* `/dcasa/salud` dice `version` y `base_al_dia`; `.github/scripts/esperar_salud.sh` exige la versión desplegada con
  la base al día y vuelve a mirar a los 5 minutos (si Cloudflare vuelve a la imagen anterior, el despliegue falla).
* Pruebas: `probar_esperar_salud.sh` (el chequeo viejo daba «sano» en falso en 5 casos), `/dcasa/salud`, y en CI la
  imagen real con la base «actualizada con otro código».

*Entrega siguiente (revisión adversarial del arreglo; en pruebas, todavía no en producción):*

* Nunca hacia atrás: con otro código, una imagen más vieja (fecha del commit, `/opt/dcasa/ORDEN`) que la que
  actualizó la base no la «actualiza» (con `-u` del código viejo Odoo borra columnas y tablas nuevas con sus datos)
  ni toca sus módulos. Para volver atrás: restaurar y desplegar la versión vieja en **una sola operación**
  (`docs/OPERACION.md`); salidas de emergencia `DCASA_PERMITIR_BAJAR` y `DCASA_HUMO=0`.
* Huella vieja: si una imagen anterior a este control marcó la versión después de la huella, la huella no vale.
* Prueba de humo en cada arranque (`dcasa_base/models/humo.py`): cada campo guardado con su columna y el Inicio y
  las listas de cotizaciones y conversaciones armados de verdad. Si faltan columnas, actualiza otra vez (también el
  módulo de Odoo que define el campo).
* `/dcasa/salud` suma `humo`; el despliegue lo exige y vigila 10 minutos sin dar por sano un sitio caído al final.
* Pruebas: `test_humo.py` y en CI la imagen real con una columna borrada con los marcadores «al día», una imagen
  más vieja que la base y `APP_VERSION` atrasada en un contenedor nuevo.

**Lo que hay que recordar:**

* «Sano» = la versión desplegada responde, la base está al día con su código y la prueba de humo pasó. Después de
  cada despliegue igual se abre el Inicio.
* `app_version` siempre es el SHA que construyó el CI (el de la rama, el mismo de la etiqueta de la imagen), nunca
  el del *squash* en `main`.
* El código y la base tienen que ir juntos: código nuevo + base vieja = columnas que faltan; código viejo + base
  nueva = vistas con campos que el código no conoce.

### 2. 2026-10-15 · CI #158 a producción: Odoo respondió 500 durante 20 minutos

- **Qué se vio:** CI/CD #158 (main `b09fdc48` = PR #38 + PR #39) desplegó a las 06:30 UTC; tras el corte de la
  instancia vieja (06:31:55), `/__edge/health` dio `salud_http: 500` (Odoo «Internal Server Error») hasta el límite de
  20 min (06:51:06). Producción quedó con error hasta que Desplegar run 3 la sanó a las 06:58:45 (unos 27 min; no
  consta que la dueña lo viera, era de madrugada en Panamá).
- **Causa raíz (sin confirmar, muy probable):** la misma del incidente 1. PR #38 traía ~56 campos nuevos, 18 vistas,
  datos y una migración. Ese mismo código en staging (CI #153, `22119f35`) dejó el diagnóstico `odoo.sql_db: bad
  query: SELECT "res_users"."id", …` (una columna de `res_users` que no existe = base sin actualizar).
- **Cómo se resolvió:** Desplegar run 3 con la imagen de la rama `5a99f129` (mismo código de PR #38): primero 500 unos
  2,5 min, luego un reinicio («arrancando») y recién ahí sano. El segundo arranque sí actualizó la base (sin
  confirmar).
- **Lección:** «el primer despliegue de una versión deja la base sin actualizar» (este mismo incidente, en la lista vieja de PRIORIDADES) ya había pasado
  aquí y en staging, un día antes del incidente 1.

### 3. 2026-10-15 · Botones de Brian en Telegram fallaban en producción

- **Qué vio la dueña:** «Vincular mi Telegram» y «Registrar webhook» daban `takes 1 positional argument but 2 were
  given`; sin webhook, Brian no recibía nada de Telegram.
- **Causa raíz:** los botones de la cabecera de una lista llaman al método con la lista de ids; los métodos eran
  `@api.model`.
- **Arreglo:** commit `b3e75807` (PR #41, en producción con Desplegar run 5): sin `@api.model`, prueba por `call_kw`
  con `[[]]` y `[[id]]`, y prueba guardia en `addons/dcasa_base/tests/test_superficie_rpc.py`.

### 4. 2026-10-13 · Puerta del equipo en «1»: el personal se quedó sin entrada

- **Qué se vio:** tras CI #132 (18:20 UTC, `30d08696`, PR #32) con `DCASA_PUERTA_OBLIGATORIA = 1`, `/master` respondía
  «Not Found» después del PIN de Access (el borde rechazó el pase) y por `/web/login` ya no se podía entrar.
- **Cómo se resolvió:** PR #33 (`1fc7caa5`, CI #134, 19:21 UTC) volvió a «0».
- **Qué falta:** el motivo nunca se aclaró (ver `puerta_token_rechazado`, campo `motivo`, en los logs del Worker de
  producción). Volver a encender por pasos «0» → «avisar» → «1» (`docs/SEGURIDAD_ACCESO.md` §8).

### 5. Varias fechas · La app de contenedores aparece «revertida» a la imagen anterior (sin confirmar la causa)

Cada `wrangler deploy` imprime el diff de la app `dcasa-odoocontainer` (`- image` = lo que había, `+ image` = lo
nuevo). En **5 de 16** despliegues de producción, lo que había **no** era la imagen del despliegue anterior sino la de
uno antes:

| Despliegue | Esperado en «-» | Encontrado en «-» |
|---|---|---|
| CI #136 (2026-10-14 03:17) | `1fc7caa5` (CI #134) | `30d08696` (mismo contenido, otra etiqueta) |
| CI #147 (2026-10-14 19:12) | `f7dfa349` (CI #138) | `88c54ddd` |
| CI #150 (2026-10-14 21:04) | `228a2bac` (CI #147) | `f7dfa349` |
| Desplegar run 5 (2026-10-15 19:58) | `86d98566` (run 4) | `5a99f129` |
| Desplegar run 8 (2026-10-16 06:16) | `fbf375b0` (run 7) | `bf40605e` |

- **Riesgo:** después de un despliegue «sano», un reinicio posterior del contenedor podía levantar la **imagen
  anterior**; si la base ya estaba actualizada por la nueva, era código viejo sobre base nueva (DESPLIEGUE.md lo prohíbe:
  puede romper vistas y datos; con `-u`, el código viejo borra columnas nuevas).
- **Causa:** desconocida (puede ser un rollout de Cloudflare que se deshace, un *rollback* manual en el panel, u otra
  cosa). No hay en GitHub ningún workflow que lo explique (Desplegar Juan solo tiene 2 runs del 2026-10-13; el del
  puente, ninguno).
- **Qué falta:** que alguien con acceso a Cloudflare mire el historial de *rollouts* de `dcasa-odoocontainer`; y, tras
  cada despliegue, comprobar la etiqueta de la imagen activa además de `/__edge/health`. El arreglo del incidente 1 ayuda (la salud
  dice qué versión responde y la imagen vieja no baja una base nueva), pero no impide la reversión.

### 6. 2026-10-23 · Sistema lento y «Se perdió la conexión» tras la tanda del 22 oct

- **Síntoma:** la dueña: «el sistema está bastante lento», y el aviso «Se perdió la conexión. Tratando de
  reconectar…» seguido. En sus registros del Worker (15:36-15:40 UTC): fotos que contestan 304 tardando 1-21 s, el
  Inicio 2,5-26 s, y tres `reenvio_fallido` «Error: Network connection lost.» tras 11-15 s.
- **Causa de la lentitud (medida):** `dcasa_barras` (`3174f9a`) agregó al Inicio el acceso «Bodega» con cuántas
  entregas esperan; para saber cuáles tienen pago armaba `invoice_payments_widget` factura por factura, y el panel de
  Bodega hacía lo mismo cada minuto. En local (catálogo real + 270 ventas): 1.511 consultas el Inicio, 1.800 el panel.
  Con un solo proceso de Odoo y ½ vCPU, eso frena todas las demás peticiones (hasta un 304 de una foto).
- **El corte de conexión:** entre el Worker y el Durable Object (los eventos con «stateless» no tienen su evento de
  `OdooContainer`); las peticiones a la par salían bien, así que **no** fue Odoo reiniciándose: medido en local, la
  memoria virtual con 60 peticiones a la vez llega a ~600 MiB (límite suave 1,5 GiB) y `MALLOC_ARENA_MAX` no cambia
  nada. Cloudflare recomienda reintentar ese error.
- **Arreglo:** `_pagos_de_pedidos` saca los cobros de todas las facturas en una búsqueda (Inicio 139 consultas, panel
  34; igual resultado en los 270 pedidos) y el borde repite las lecturas (GET/HEAD y lecturas de Odoo conocidas, nunca
  lo que guarda) hasta 2 veces (`2986df5`, `34fea73`). En producción con Desplegar 27 (18:12 UTC).
- **Después, por la revisión independiente:** solo se repite un corte que llega antes de 5 s (`CORTE_RAPIDO_MS`): uno
  más tardío quiere decir que Odoo ya estaba trabajando en esa petición (con `workers = 0` la termina aunque nadie
  espere) y repetirla le suma carga a un servidor ocupado. El registro `reenvio_fallido` anota `ms`: si los cortes de
  producción siguen llegando tarde, el reintento no los cubre y hay que buscar la causa (no subir el límite a ciegas).
- **Cómo se halló:** una revisión del diff `8cd21bf..04d7a2a` en paralelo con una base local con todos los módulos y
  datos de tamaño real, cronometrando cada pantalla lenta del registro (tiempo, CPU y `cr.sql_log_count`) y
  `cProfile` sobre la peor. La pista de la dueña («algo de lo último que implementamos») era correcta.

### 7. 2026-11-30 · Tilopay cobró y el pedido se quedó «sin terminar» (el prefijo de la cuenta)

- **Síntoma:** el cliente pagó con tarjeta (aprobado en el panel de Tilopay, cobrado en su banco) y se quedó en «Estamos
  confirmando tu pago»; en Odoo la transacción en «Borrador» con «Última respuesta de Tilopay: sin_registro» en cada
  consulta (retorno, reloj y tarea).
- **Causa:** la cuenta de Tilopay guarda la orden con un prefijo propio delante («PFC032337-» + la nuestra; se ve en
  «Número de orden» del panel) y `evaluar_consulta` exigía `orderNumber == orden`. La documentación de Tilopay no habla
  de prefijos; la cuenta de Baby Caleb no lo pone.
- **Arreglo:** `es_nuestra_orden` (UN prefijo de letras y números + guion + la nuestra entera), `_dcasa_tilopay_buscar`
  sin el prefijo, y plan B con `consultTransactions` cuando `consult` no la reconoce (`tests/test_prefijo.py`).
- **Lección:** ante «cobrado y sin confirmar», comparar el «Número de orden» del panel de Tilopay con «Orden en
  Tilopay» de la transacción (Facturación › Transacciones de pago, con `?debug=1`). Una transacción vieja «sin registro»
  se rescata abriendo `/payment/tilopay/return?order=<la orden como la muestra Tilopay>`: no paga nada, solo marca la
  señal y la tarea la pregunta primero en su siguiente vuelta (hasta 3 días después de creada).
- **Desplegar con el repositorio privado en plan gratis:** no se puede (los secretos del *environment* no llegan). Se
  hizo con el repositorio público un rato; volver a ponerlo privado al terminar.

### 8. 2026-12-01 · «¡Vaya! RPC_ERROR» justo después de cobrar (dos procesos cerrando el mismo pago)

- **Síntoma:** S02072 y S02078 (pruebas de la gerencia, $1.07): Tilopay cobró, la página mostró «¡Vaya! Ocurrió un
  error» y después «¡Gracias por tu compra!»; por unos minutos el pedido seguía como cotización y luego quedó «venta
  confirmada» (lo cerró la tarea).
- **Causa (la más probable; el registro del contenedor no se llegó a ver):** al confirmar el pago se despierta la tarea
  que lo cierra (`_dcasa_tilopay_adelantar_el_cierre`) y, a la vez, la página «Estado del pago» llama a `_post_process`.
  Los dos confirman el mismo pedido; el segundo choca y, si el error no es de base de datos, Odoo lo muestra como
  «¡Vaya!» y deshace todo lo de esa petición. **En local, con todos los módulos instalados y sin nada en paralelo, el
  pago se cierra a la primera** (no se reproduce sin la concurrencia).
- **Arreglo:** `_post_process` toma la fila de la transacción con `FOR UPDATE NOWAIT`: quien llega segundo recibe un
  error operativo (`LockNotAvailable` o `SerializationFailure`), que `poll_status` convierte en «retry» y la tarea deja
  para su próxima vuelta (`test_si_la_tarea_ya_esta_cerrando_el_pago_la_pagina_espera_su_turno`). Y la red de antes:
  cualquier otro error del cierre con el pago hecho también se vuelve «retry» (`2f0885c7`).
- **Lección:** el «¡Vaya!» de `/payment/status/poll` deja la traza en el registro del **contenedor**
  («Encountered an error while post-processing transaction»), no en el del Worker. Y lo que solo pasa en producción
  suele ser concurrencia: la prueba local de punta a punta lo descarta rápido.

### 9. 2026-12-07/08 · Sistema lento en horas pico (reincidencia del incidente 6: la regla 9 no se aplicó a Conversaciones)

- **Síntoma:** la dueña: «el sistema ha estado bastante lento». CPU del contenedor (½ vCPU) en P99 ~100 % casi a diario
  en horas pico; P50 10 %, P90 38 % en 7 días. Abrir una conversación ~1,3 s (p90 3,5 s), ponerse al día ~1,2 s (máx.
  7,7 s), enviar ~1,8 s. Empezó a notarse desde el 4 de diciembre (WhatsApp de seguimiento, Socios y premios: más
  mensajes).
- **Cómo se midió (sin tocar código, a pedido de la dueña):** registros del Worker `dcasa` exportados por la dueña
  (11:01–11:09 a. m. del 7 dic, **antes** de que la Zona de Ataque subiera a las 11:39: no fue la Zona). Ojo: cada
  petición sale **dos veces** en la exportación (entrada del Worker y `OdooContainer`) y la exportación se corta en
  2000 (1000 desde el cuadro de descarga). Sumando `wallTimeMs` por ruta (solo `OdooContainer`, sin `/websocket`):
  `presencia` 130 llamadas, mediana **546 ms**, 122 s en total (lo más caro); `lista` **306 llamadas** en 8 min (en
  ráfagas de 4–5 por segundo), mediana 124 ms, 113 s; `/dcasa/juan/v1/config` 109 llamadas pero solo 167 ms de mediana
  (0,6 % del tiempo).
- **Causa:** (a) cada mensaje o cambio de estado avisa por el bus y **cada pantalla de Conversaciones abierta volvía a
  pedir la lista ENTERA** (hasta 100 filas armadas una por una, más el conteo de «sin leer» trayendo todos los ids);
  así funcionaba desde que se hizo la pantalla (2026-11-06). El 2026-11-07 se sacaron las palomitas de ese camino,
  pero no los mensajes. (b) El pulso de «Ana está viendo» (cada 20 s por pantalla abierta) **avisaba a todo el equipo
  de ventas aunque nada cambiara**. La regla 9 (de abajo) ya pedía medir lo que corre en un sondeo o en cada aviso: a
  Conversaciones nunca se le aplicó.
- **Arreglo (rama `claude/merge-rama-to-main-ty3koz`, 2026-12-08):** `refrescar(..., ids)` trae solo las filas que
  cambiaron (`_filas`, mismos filtros y permisos, `fuera` para las que ya no van; la Zona esconde lo mismo que en la
  lista); la pantalla las pone en su lugar (`_aplicarFilas`) y junta los avisos en tandas con al menos 1,5 s entre una
  y otra, nunca dos a la vez (`PAUSA_ENTRE_TANDAS`). La lista entera queda para abrir, filtrar, reconectar y cuando hay
  búsqueda. «Sin leer» se cuenta (`_contar_sin_leer`) en vez de traer los ids (también en el Inicio y en el panel de
  Juan). El pulso solo avisa si cambió la conversación, si empezó o dejó de escribir o si volvió tras desaparecer.
  Pruebas: `TestRefrescarFilas` (1 fila armada por aviso contra 100; no crece con las conversaciones),
  `test_un_pulso_que_no_cambia_nada_no_avisa_a_nadie`, `test_las_filas_sueltas_de_un_aviso_esconden_lo_mismo_que_la_lista`
  (Zona) y 6 en `juan/test/panel/almacen.test.ts` (40 avisos en 10 s → a lo más 6 llamadas, ninguna perdida).
- **Lo que se midió y se dejó:** Juan pide su configuración por separado en cada isolate (caché de 60 s en memoria);
  compartirla entre isolates no es fiable (la caché de Cloudflare no sirve dentro de un Durable Object ni en
  `workers.dev`) y cuesta 0,6 % del tiempo: no se tocó.
- **Lección:** antes de subir la capacidad, medir qué se repite. La pista estaba en contar llamadas por ruta en los
  registros, no en la CPU total. Subir de ½ a 1 vCPU (PR #151) alivia, pero sin esto volvería a pasar con más mensajes.
- **En producción:** 2026-12-08 05:58 UTC, `1413dba87ed5` junto con 1 vCPU (Desplegar 47997906984, ver historial).
  **Para no volver a caer:** toda pantalla que escuche avisos del bus pide solo lo que cambió (o recarga con un
  temporizador fijo, nunca por cada aviso), y todo aviso periódico se manda solo si algo cambió. Una prueba que cuente
  llamadas bajo carga (como la de 40 avisos) acompaña a cada pantalla nueva en vivo.
- **Seguimiento (2026-12-11, rama `worktree-agent-aa60f458bc1b7f5a6`; ya en producción con la entrega grande `8a191d62d7ea`):** ya en producción con lo de arriba,
  `refrescar` y `presencia` seguían siendo el 59 % de las solicitudes de un día (22 mil), en ráfagas de 3-4 por segundo
  desde varias pestañas con la misma IP. Causa medida en un Odoo local con 3 pestañas y 1 mensaje de cliente cada 1,2 s durante 30 s:
  **una pestaña escondida seguía pidiendo `refrescar` por cada aviso del bus** igual que una a la vista (60 llamadas en
  38 s con las tres pestañas escondidas, 4 por segundo en el pico), y nada frenaba los reintentos si el servidor tardaba
  o fallaba. Arreglo (`Almacen.iniciarSondeo`, `conversaciones.js`, `utilidades.js`): UN temporizador por pantalla (antes
  dos `setInterval` y un oyente en el componente), quieto con `visibilityState === "hidden"`; los avisos que llegan con
  la pestaña escondida no piden nada y al volver a verla UNA llamada trae todo; retroceso (`esperaConRetroceso`: el doble
  de lo que tardó el servidor, el doble por cada fallo, tope 30 s, 4 reintentos); las reconexiones que «parpadean» se
  juntan (una cada 5 s); un pulso no se apila si el anterior no contestó; Resumen, Reparto y Conexiones (`setInterval`
  de 60/60/30 s) pasan a `RefrescoPeriodico` (quieto escondido, una al volver); y en el servidor un pulso repetido a
  menos de 10 s que no cambia nada ya no escribe (`dcasa.presencia._pulso`). Medido igual antes y después: 1 a la vista
  + 2 escondidas, 62 → 21 llamadas; 3 escondidas, 60 → 0; 3 a la vista, 66 → 65 (**a la vista no cambia nada**: pulso
  cada 20 s, aviso a los 0,35 s, pausa de 1,5 s entre tandas; una ventana visible pero sin el foco, en otro monitor,
  sigue en vivo a propósito). Pruebas: 20 nuevas en `juan/test/panel/almacen.test.ts` (el temporizador con relojes
  falsos y una «pestaña» de mentira) y 2 en `test_presencia.py`. **Para no volver a caer:** todo temporizador o escucha
  del bus de una pantalla mira `pestanaVisible()` y se prueba con la pestaña escondida.

### 10. 2026-12-15 · Juan le mandó a clientes su razonamiento en vez de una respuesta (versión 0e734716)

- **Qué se vio:** preguntaron dónde queda la tienda (uno por nota de voz, llegando de un anuncio) y recibieron «Reviso la ficha
  del estante de 2 niveles más parecido para descartarlo bien antes de contestarte», «no apareció en las fichas revisadas…» o
  «Te confirmo uno de los estantes similares para no confundirlo con el exacto del anuncio». Un seguimiento dijo «Te escribo para
  retomar con calidez lo del tocador» (copió su instrucción «Retoma la conversación con calidez»).
- **Causa (confirmada en el código y en el SDK):** `correrTurno` devolvía `r.text` de `generateText`, que es el texto del ÚLTIMO
  paso (`DefaultGenerateTextResult.text → finalStep.text`). Cuando `stopWhen: stepCountIs(6)` corta el bucle, ese paso terminó
  con `finishReason: "tool-calls"`: su texto es el preámbulo de la llamada, no una respuesta, y como no venía vacío el respaldo
  «Ya consultaste… responde ahora» nunca corría. La entrega del 15 (buscar otra vez con sinónimos y categoría antes de negar, y
  buscar el producto del anuncio) hizo que el modelo llegara al tope mucho más seguido.
- **Arreglo (`mida/juan-fuga-razonamiento`):** si el último paso todavía llamaba herramientas, el texto se descarta
  (`sinTexto`, `cortadoConHerramientas`) y el motor cierra con una vuelta sin herramientas, también en la pasada de corrección;
  `PASOS_MAXIMOS` 6 → 8; guardia `narra_su_trabajo` (salvaguardas.ts: se pide reescribir; si insiste, la oración se quita);
  `REGLA_SIN_NARRAR` en todos los prompts; los seguimientos describen el tono sin una frase copiable; la nota del anuncio dice
  que primero se contesta lo que el cliente preguntó.
- **Para no volver a caer:** el texto de un paso que terminó en `tool-calls` nunca es una respuesta. Una instrucción de tono no
  se escribe como frase que el modelo pueda copiar («con calidez»): se describe. Todo cambio que haga al modelo llamar más
  herramientas se prueba con un guion que llegue al tope de pasos.

### 11. 2026-12-19 · S04143: «entregada» sin que nadie la llevara (validar la salida = entregar)

Gerencia valida la salida de bodega al facturar; el sistema contaba eso como «entregado» (la sincronía de los choferes
cerraba la entrega como «Bodega la despachó sin chofer», Mi cuenta decía «Entregado el…» y «Mandar al chofer» solo miraba
salidas pendientes). La venta tampoco decía «a domicilio». **Arreglo (rama `claude/logistica-trazabilidad`):** validar es
«Listo en bodega» (ajuste `listo_en_bodega`), «Entregado» lo marca el chofer o, a mano (nota opcional, queda quién y cuándo), Gerencia/la Zona; ver
[CHOFERES.md](CHOFERES.md) › «Listo en bodega y la escalera del envío». **Lección:** un estado de inventario de Odoo
(`done`, `delivery_status`) no es un hecho del cliente; lo que el cliente vive se cuenta con su propio registro (la entrega
del chofer), y cualquier pantalla que diga «entregado» tiene que leer ese registro primero.

### Incidentes anteriores (staging o antes de producción), en una línea cada uno

- **2026-10-01** · El contenedor no arrancaba en Cloudflare: `pg_ctl -l /dev/stderr` falla con ENXIO porque ahí stderr
  es un socket → `1db6348` (no reabrir `/dev/stderr`; el lint del CI lo vigila).
- **2026-10-02** · Staging dormido: la página cacheada salía sin estilos (CSS/JS de Odoo daban 503 al despertar) →
  `5668ac4` (staging 24/7 en ese momento; hoy la doc dice que duerme tras 1 h — sin confirmar el valor vigente).
- **2026-10-02** · `rootMargin: "--85px"` → SyntaxError y «¡Vaya! Ocurrió un error» al abrir una página ya desplazada →
  `724da06`, `2c8318e`.
- **2026-10-07** · Factura PDF sin diseño en staging: wkhtmltopdf pedía estilos a `web.base.url` (pública, inalcanzable
  desde el contenedor) → `c2cc756` (pide a `127.0.0.1`).
- **2026-10-09** · SCSS con `min(%, px)` dejó todo el backend sin los estilos de D'CASA («Incompatible units») →
  `4e7768d` (`unquote()`); lo atrapó la batería completa.
- **2026-10-10** · Fotos y PDF no llegaban por Telegram en staging: `CANONICAL_HOST` apuntaba a un dominio sin ruta →
  `46e675d` (por defecto, el anfitrión de `URL_SITIO`).
- **2026-10-10** · Fusionar contactos fallaba («ya es de…») si la ficha que queda no tenía los datos → `497f0fd`.
- **2026-10-12/13** · Una factura real de un cliente y sus datos estaban en el repositorio (en un test) → `d903035`
  (PR #29).
- **2026-10-13** · Riesgo: con los secretos de producción cargados, un push a `main` habría desplegado sin aprobación
  («Required reviewers» no está disponible en el plan para repos privados) → `04e9bd6` (producción solo a mano y desde `main`).
- **2026-10-14** · Pantallas propias (Contabilidad, Guía, Inicio, Juan) no bajaban con scroll en computador: Odoo pone
  `overflow:hidden` en `.o_action` → `77e5f4e` (PR #35) y `64beb7d` (PR #37).
- **2026-10-14 y 15** · Staging dio 500/503 en la salud tras desplegar código con campos nuevos: CI #140 y Desplegar
  run 2 (`b83f515d`, vendedores) y CI #153 (`22119f35`, PR #38; diagnóstico «bad query» en `res_users`). Misma
  familia que los incidentes 1 y 2 (para el 2026-10-14, sin confirmar). Se agregó el diagnóstico de staging
  (`a1e89e41`, `5a99f129`).
- **Despliegue 95 (staging, fecha sin confirmar)** · 20 min con `contenedor: stopped`: la espera visitaba la portada,
  que sale de la copia del borde y no despierta a Odoo → `esperar_salud.sh` visita `/web/login`
  (`docs/auditoria/ronda8/crm-juan-brian.md`).

---

## Historial de despliegues a producción

Antes del 2026-10-13 no hubo producción (el intento del 2026-10-02 se omitió por falta de secretos). Hasta el
2026-10-15 06:30 se desplegó con **CI/CD** (`ci.yml`, «Run workflow» en `main`, `desplegar_en = produccion`, que llama a
`desplegar.yml` y usa la imagen construida de `main`); desde entonces con **Desplegar** (`desplegar.yml`, imagen ya
probada en staging, `app_version` = SHA de la rama). «¿Base?» = si el cambio traía campos, vistas, datos, seguridad o
módulos nuevos (o sea, si necesitaba `odoo -u`). Conteos hechos con `git diff` entre las imágenes desplegadas.

| Run | Fecha UTC | app_version | PR / cambio | ¿Necesitaba actualizar la base? | Resultado | Notas |
|---|---|---|---|---|---|---|
| CI #117 | 2026-10-13 02:02 | `651a9a11` | PR #28 «Unir la rama de trabajo a main: sistema completo» (+ commit de up media) | Sí: instalación inicial (base nueva, `-i`) | Sano (~10 min) | Primer despliegue; sin respaldo previo (el Worker no existía) |
| Desplegar 1 | 2026-10-13 02:54 | `651a9a11` | Lanzado sobre PR #29, pero con la imagen de antes | No | Sano con aviso «En 5 min no vi el cambio de instancia» | Contenedor «no changes»; no cambió nada. digest `2b294d1e…` |
| CI #119 | 2026-10-13 04:54 | `0cb45043` | PR #29 privacidad (solo un test de `dcasa_invoice`) | No | Sano (~25 s tras el corte) | digest `7c292678…` |
| CI #128 | 2026-10-13 16:12 | `af8a902f` | PR #30 importador del sistema anterior | **Sí**: módulo nuevo `dcasa_migracion`, ~32 campos, vistas, seguridad | Sano (~2,7 min) | No hay registro de si el primer arranque hizo `-u` (sin confirmar). digest `e1a4570a…` |
| CI #132 | 2026-10-13 18:20 | `30d08696` | PR #32 puerta del equipo «1» (+ PR #31: pagos con su número) | No (variable del Worker; `dcasa_migracion` sin campos) | Sano, pero `/master` daba «Not Found» | Incidente 4. digest `4fe124c9…` |
| CI #134 | 2026-10-13 19:21 | `1fc7caa5` | PR #33 puerta vuelve a «0» | No (misma imagen que #132) | Sano | Rescate. digest `4fe124c9…` |
| CI #136 | 2026-10-14 03:17 | `88c54ddd` | PR #34 importador: clientes repetidos; Brian edita varios productos | No (solo `.py`, sin campos) | Sano | Antes había `30d08696`, no `1fc7caa5` (incidente 5, mismo contenido). digest `4346ed43…` |
| CI #138 | 2026-10-14 07:02 | `f7dfa349` | PR #35 Contabilidad: pantallas vuelven a bajar (SCSS) + docs | No (solo estáticos) | Sano | digest `9932dafa…` |
| CI #147 | 2026-10-14 19:12 | `228a2bac` | PR #36 combos nativos, chat, plan de vendedores, Guía, permisos | **Sí**: módulo nuevo `dcasa_guia`, ~121 líneas de campos, 9 vistas, datos, seguridad | Sano (~2,5 min) | Antes había `88c54ddd`, no `f7dfa349` (incidente 5). El mismo código de vendedores dio 500 en staging. digest `5d81ffc3…` |
| CI #150 | 2026-10-14 21:04 | `9596b8c9` | PR #37 scroll de pantallas propias | No (solo estáticos) | Sano | Antes había `f7dfa349`, no `228a2bac` (incidente 5): pudo correr código viejo sobre la base de PR #36 (sin confirmar). digest `1c7cf1c1…` |
| CI #158 | 2026-10-15 06:30 | `b09fdc48` | PR #38 «Ronda de mejoras» + PR #39 (solo prueba) | **Sí**: ~56 campos, 18 vistas, datos, seguridad, 1 migración | **Falló**: 500 de Odoo 20 min | Incidente 2. Las pruebas de main (CI #156) habían fallado antes por la fecha (ver CI) |
| Desplegar 3 | 2026-10-15 06:55 | `5a99f129` | Mismo código de PR #38 (imagen de la rama) | Sí | Sano 06:58 tras 500 y un reinicio | El reinicio sí actualizó (sin confirmar). digest `d8badcc4…` |
| Desplegar 4 | 2026-10-15 18:43 | `86d98566` | PR #40 Inicio de vendedoras, Actividad, Escáner, nota de entrega fácil, Brian solo para el jefe | **Sí**: campo `dcasa_entrega_facil` (empresa), 2 vistas, datos | Sano (~2,5 min) | Una hora después la app volvía a tener `5a99f129` (incidente 5). digest `378b46b3…` |
| Desplegar 5 | 2026-10-15 19:58 | `b3e75807` | PR #41 botones de Brian en Telegram (incluye PR #40) | No por sí mismo; arrastra lo de PR #40 | Sano (~2,5 min) | Incidente 3 resuelto. digest `213aa34f…` |
| Desplegar 6 | 2026-10-16 02:29 | `bf40605e` | PR #42 orden de impresión: entrega → factura → copia | **Sí**: campo `incluir_entrega` en el asistente de impresión, 2 vistas, datos | Sano (~2,4 min) | Si el primer arranque no actualizó, abrir «Imprimir documentos» fallaría (sin confirmar). digest `2912bb69…` |
| Desplegar 7 | 2026-10-16 05:47 | `fbf375b0` | PR #43 Etapas 1 y 2 | **Sí**: ~12 campos (`dcasa_utilidad`, `dcasa_sin_costo`…), 4 vistas, datos, seguridad | «Sano» **en falso** (7 s tras el corte) | Incidente 1 a las 06:07. digest `f61b9adf…` |
| Desplegar 8 | 2026-10-16 06:16 | `5fa33f4c` | PR #44 (solo docs): SHA del *squash* de `main` | — | **Falló**: `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE` | Respaldo previo hecho; el Worker nuevo quedó activo; la app seguía en `bf40605e` |
| Desplegar 9 | 2026-10-16 07:20 | `3570c3a1` | Arreglo del incidente 1 (imagen con commit y huella; chequeo estricto) | **Sí**: la huella de la base no existía, así que actualizó todo (aplicó por fin las Etapas 1 y 2) | **Sano y confirmado** 07:22 → 07:27 (versión `3570c3a12e55`, `base_al_dia` true, 5 min de vigilancia) | El primer minuto respondía la instancia anterior (sin versión) y el chequeo nuevo **no** la dio por sana. La dueña confirmó Inicio y conversaciones. Staging igual en CI #171. digest `4e9b9155…` |
| Desplegar 10 | 2026-10-16 13:12 | `d37af4fd` | Etapa 3, prueba de humo del arranque, «nunca hacia atrás», Conversaciones #25 punto 1, botón «Volver a una versión estable» (PR #46) | **Sí** (Etapa 3 y Conversaciones; la huella cambió y actualizó) | **Sano y confirmado** 13:25 (versión `d37af4fde5b2`, base al día, humo ok, tras 10 min de vigilancia) | Con el «sí» de la dueña. Staging igual en CI #174. digest `015dbd40…` |
| Desplegar 11 | 2026-10-16 14:57 | `9be426a4` | Inicio: cotizaciones y entregas arriba con acento, «Ganancia bruta», cuadre exacto con Contabilidad; Contabilidad: aviso de utilidad sin costo de ventas, «Vencido» sin negativos | No (vistas, plantillas y estilos; sin campos nuevos) | **Sano y confirmado** 15:11 (versión `9be426a46e15`, base al día, humo ok, tras 10 min de vigilancia) | Con el «sí» de la dueña («tan pronto puedas subir las correcciones a producción hazlo»). Staging igual en CI #178. digest `876ca5f5…` |
| Desplegar 12 | 2026-10-16 19:25 | `431cbfe8` | Bono por meta de ventas (1 % si se llega a la meta; a la primera planilla del mes siguiente), aviso de pedidos repetidos, avisos del chat «En Odoo» y contador en rojo | **Sí** (modelos y campos nuevos de Nómina, `comision_meta` en la línea; la huella cambió y actualizó) | **Sano y confirmado** 19:38 (versión `431cbfe80d88`, base al día, humo ok, tras 10 min de vigilancia) | Con el «sí» de la dueña («avísame cuando esté y si tienen mi si») y, tras las correcciones de la revisión, «Sí, termina». Staging igual en CI #182. digest `3894d505…` |
| Desplegar 13 | 2026-10-16 21:49 | `60803c6d` | Inicio de la vendedora: porcentaje de la meta grande, barra y palabras de ánimo (PR #50) | No (plantilla, estilos y datos del Inicio; sin campos nuevos) | **Sano y confirmado** ~22:02 (versión `60803c6d50e3`, base al día, tras 10 min de vigilancia) | Con el pedido de la dueña («sube … a producción en cuanto puedas»). Staging igual en CI #184. Todavía mostraba la meta en dinero y el 1 %: la dueña pidió quitarlos (va en el despliegue siguiente). digest `0818f42a…` |
| Desplegar 14 | 2026-10-16 23:07 | `7b534ad7` | Vendedora sin cifras de dinero y «Ver mis ventas»; Juan: domingo hasta las 5, inglés, crédito/entregas/descuentos (PR #51) | Sí: campo del domingo en Ajustes de Juan | **Sano y confirmado** 23:20. El Worker de Juan se desplegó aparte (Desplegar Juan, `entorno=production`) a las 23:23 desde `3b678a6` | digest `165e71c3…` |
| Desplegar 15 | 2026-10-17 00:21 | `256d1222` | Inicio de Gerencia contra el mes pasado; precio y cámara en el Escáner (PR #52) | No (métodos, plantillas, estilos) | **Falló sin tocar nada**: el respaldo previo recibió un 429 de R2 («Reduce your concurrent request rate for the same object») en pgBackRest; el volcado lógico sí se hizo. **Segundo intento sano y confirmado** 00:36 | El script de respaldo previo no reintenta un 500; ante un 429 de R2 basta volver a lanzar «Desplegar». digest `37f59b2e…` |
| Desplegar 47869209658 | 2026-12-07 16:39 | `2a205520` | Zona de Ataque completa (PR #148, squash `18e8cd51`) | Sí: módulo nuevo `dcasa_zona_ataque` y cambios en varios | **Sano** (salud `2a205520c63b`, `base_al_dia`, humo ok) | Digest `b325b400…`; Juan 47872818625 a producción; puente QR no desplegado |
| Desplegar 47997906984 | 2026-12-08 05:54 | `1413dba8` | Velocidad (incidente 9: filas sueltas, pulso sin avisos repetidos), 1 vCPU, cierre de la Zona con el día de Panamá (PR #151, squash `863fb4d6`) | No (JS, métodos y pruebas; el tamaño del contenedor va en `wrangler.jsonc`) | **Sano** (salud `1413dba87ed5`, `base_al_dia`, humo ok; 600 s estable) | Digest `5dda475b…`; CI 47986171636 con staging; respaldo previo 52 s; `vcpu 0.5 → 1` en el diff de wrangler; Juan sin desplegar (solo pruebas) |
| Desplegar 48133786389 | 2026-12-08 18:44 | `31f767f7` | Conocimiento de Juan por Brian y el MCP de Gerencia (PR #152, squash `aff3c9ef`) | Sí: `guia.json` (nota de «Enseñarle algo nuevo a Juan») | **Sano** 19:01 (salud `31f767f7f5a5`, `base_al_dia`, humo ok) | Digest `f4f579a4…`; CI 48114440389 con staging; Juan no (no cambió `juan/`) |
| Desplegar 48426410838 | 2026-12-09 23:02 | `2ccff803` | «Brian explica Meta» (PR #153, squash `ecdb0e54`) | No (solo métodos de Brian) | **Sano** 23:18 (salud `2ccff80362f9`, `base_al_dia`, humo ok) | Cayó en horario de tienda: Odoo caído de 6:04 a 6:18 p. m. de Panamá. Digest `a83f900e…`; CI con staging 48407426548 |
| Desplegar 48458164530 | 2026-12-10 02:38 | `4dd49e5a` | Informe de la empleada, combo de la campaña por cama y Juan corregido (PR #154) | Lo decide la huella del arranque | **Sano** 02:54 | Digest `618d7e05…`; Juan 48460247894. Los 24 combos de las camas, cargados y comprobados |
| Desplegar 48639976565 | 2026-12-10 20:26 | `a31effbd` | Existencias por variante, barriada primero, «el envío no es venta» (apagado), el combo en la web y Previsualiza tu cuarto (PR #155, squash `295d0a1`) | Sí: módulo nuevo `dcasa_cuarto` | **Sano** 20:42 | Digest `cc97a0cd…`; Juan 48643180479. Su primer CI falló 1 de 9787 (`TestSuperficieRpc`: tres métodos sin lista blanca) |
| Desplegar Juan 48652767021 | 2026-12-10 21:33 | `3941b43` (PR #156) | Previsualiza tu cuarto: la petición a Muse va como formulario | — (solo Worker) | Ok 21:35 | Sin caída de Odoo; el 400 de Muse siguió hasta `image[0]`/`image[1]` (entrega 1) |
| Desplegar puente 48680852933 | 2026-12-11 00:21 | `90dff23f` (`claude/sin-tope-qr`) | Puente de WhatsApp sin tope y con los arreglos portados de otra instalación | — | **Falló** en «Desplegar a production» (el ensayo 48680712617 pasó) | Causa sin revisar (el registro expiró). Producción sigue con el puente del 2026-12-07 |
| Desplegar 48700662930 | 2026-12-11 02:45 | `ee375952` (squash) | Entrega 1 | — | **Falló** a los 2 min: `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE` | `app_version` era el SHA del squash, no el probado. Producción siguió sana (el error fue antes de aplicar) |
| Desplegar 48700915492 | 2026-12-11 02:47 | `5085c7b8` | Entrega 1: BAJA quitada, origen «Zona de Ataque», guardia de precios, firma «Hillary», seguimiento a 48/72 h, descarte sin permiso, `image[0]`/`image[1]` (PR #157) | Lo decide la huella del arranque | **Sano** 03:02 (salud `5085c7b80160`) | Caída real de Odoo ~02:50 a 02:55 UTC. Digest `9dcf0e1c…`; Juan 48702358390 |
| Desplegar 48734166634 | 2026-12-11 07:10 | `8a191d62` | **Entrega grande**: choferes fase 1, menú sin íconos de Odoo, métricas del bot, combos B, Camila, Analytics (apagado), velocidad, mejoras de la Zona (PR #158, squash `f5f98dc9`) | Sí: módulo nuevo `dcasa_choferes` | **Sano** 07:25 (salud `8a191d62d7ea`) | Digest `142bb964…`; Juan 48735662383. Su primer CI falló 1 de 10262 (una prueba vieja del botón de WhatsApp) |
| Desplegar 49014296651 | 2026-12-12 19:08 | `32076c0b` | Entrega completa (PR #159, main `eb381469`) | Lo decide la huella del arranque | **Sano** (salud `32076c0b57c2`) | Fila agregada después por el relevo de la ronda 2; detalle en la bitácora del 2026-12-12 |
| Desplegar 49080649417 | 2026-12-13 07:13 | `2aba0cc5` | **Ronda 2** (PR #160, squash `095ed255`): choferes por zona y aviso «va en camino», Zona (cotizaciones a 15 días, ventana de 24 h, descartar anula), envío fuera de comisión desde 2027, `dcasa_google` (apagado), tema oscuro por horario, SEO, grupos y olas de contactos | Sí: módulo nuevo `dcasa_google` y 7 migraciones | **Sano** 07:28 (salud `2aba0cc569cb`) | Digest `1db19476…`; Juan 49081979604. CI 49068914495 (Tests de Odoo 1 h 58 min). Antes: dos corridas canceladas por un falso cuelgue y una con 3 fallas de olas que solo pasaban de día (ver Flakes y «Fallas de CI») |
| Desplegar 49460281793 | 2026-12-15 04:05 | `0e734716` | **Entrega de la noche** (PR #161, squash `23641e0a`): flete web de $5, coordinar por WhatsApp y comprobante, PDF corto, Mi cuenta «Pagada», botón «Plantilla» y tope diario, Zona de Avalon, Juan sin afirmar stock ni negar sin buscar, ritmo del QR (apagado) | Lo decide la huella del arranque | **Sano** (salud `0e734716a5d2`, `base_al_dia`, humo ok) | Digest `158ea8f7…`; CI 49440983636 con staging; Juan 49461452825. Es la Estable 6 |

**Qué puede no haberse aplicado nunca en producción:**

1. **PR #43 (Etapas 1 y 2): aplicado desde Desplegar 9** (07:22). Entre las 05:47 y las 07:22 no lo estuvo
   (columnas inexistentes a las 06:07-06:16 e imagen revertida a `bf40605e`). PR #44 es solo documentación.
2. **PR #42, #40, #36 y #30:** necesitaban `-u`; ningún registro de GitHub prueba si el primer arranque lo hizo. El
   chequeo viejo solo fallaba si la columna que falta la usa `/dcasa/salud` (p. ej. `res_users`), así que un «sano» no
   lo garantiza (sin confirmar). Los despliegues siguientes cambiaron `APP_VERSION` y probablemente pusieron la base al
   día en algún reinicio; el primer despliegue con el arreglo del incidente 1 hará `-u` completo y debería cerrar cualquier hueco.
3. **Reversiones (incidente 5):** el código de PR #35 (CI #138→#147), PR #36 (CI #147→#150) y PR #40 (Desplegar 4→5)
   pudo dejar de correr durante horas; quedó cubierto por el despliegue siguiente, que lo incluía.
4. Desde Desplegar 9 (arreglo del incidente 1) `/__edge/health` dice `version` y `base_al_dia`, y ese primer arranque actualizó
   **todos** los módulos (no había huella en la base): lo que hubiera quedado sin aplicar de PR #42, #40, #36 y #30
   quedó aplicado ahí. Igual, después de cada despliegue se abren el Inicio, Conversaciones e «Imprimir documentos».

---

## Fallas de CI y cómo se arreglaron

- **CI #181** (`05be252`, 2026-10-16) · 3 FAIL en `dcasa_interfaz`: (a) `test_avisos` ×2: hacer que `base.group_user` implique `mail.group_mail_notification_type_inbox` no cambia `notification_type` (Odoo 19 lo calcula con `group_ids`, los grupos asignados directo, no con `all_group_ids`). Arreglo `132c5ec`: `res.users.create` deja «En Odoo» al usuario interno nuevo y una función de una sola vez pasa a los que ya existían. (b) `test_tablero_lee_la_semana_de_una_vez`: los pedidos repetidos del Inicio hacían un `search` de `sale.order`; ahora `search_fetch` con los campos que usa (una lectura). El log de la API llega cortado (las ~3,000 últimas líneas son del PostgreSQL de servicio): reproducir en local con `scripts/test.sh <módulo>` es más rápido que buscar el traceback.

Últimos 60 runs de CI/CD (#112 a #171). Fallaron: #112, #139, #140, #151, #152, #153, #155, #156, #158, #167
(cancelados: #109, #116, motivo sin confirmar). Truco para leer los registros de «Tests de Odoo»: las últimas ~500 líneas
son el log del PostgreSQL de servicio (`FATAL: role "root" does not exist`, duplicados y *checks* que las pruebas
provocan a propósito: ruido). El resultado real está en la línea `✖ Fallaron la instalación o los tests. Detalle:` y las
`FAIL:`/`ERROR:` que la siguen.

### Tests de Odoo

- **CI 49426082892** (`2e39f571`, 2026-12-15, entrega de la noche) · 2 fallas y 5 errores en 11 793. (1) `TestSuperficieRpc`: tres *overrides* nuevos (`payment.transaction.create`, `sale.order.line.create`/`write` de `dcasa_ubicacion`) sin `LISTA_BLANCA`; (2) `test_flete` creaba dos provincias con el mismo código (`PANX`) → `ZPO`/`ZPA`; (3) `test_marcar_el_punto_cambia_el_flete…` no sabía de la regla nueva `marcar_casa` (Panamá y Panamá Oeste); (4) `TestCoordinarYFactura`: `_post_process` de la transacción falló con `journal_id` nulo porque la pasarela de prueba del CI no tiene diario → la prueba usa `tx._set_done()` y `action_confirm()`. Arreglo `0e734716`; CI 49440983636 verde.

- **CI 49060108620** (`3c766413`, 2026-12-13, ronda 2) · 3 fallas en 11 688, todas de `dcasa_conversaciones`
  `test_contactos_grupos` (olas de invitación: «7 != 8», falta la ficha con factura sin pagar). Habían pasado a las 23:46
  UTC y fallaron a las 01:08 y a las 04:03 UTC. **Causa (bug real, no solo de la prueba):** los usuarios tienen zona
  `America/Panama` (`dcasa_base`), así que Odoo pone el vencimiento de una factura sin plazo en la fecha **de Panamá**
  (`context_today`), y el SQL de «debe una factura vencida» comparaba con `CURRENT_DATE`, que es la fecha **UTC** del
  servidor. De 7 p. m. a medianoche de Panamá, la factura del día contaba como vencida. Arreglo: `2aba0cc5`
  (`HOY_EN_PANAMA` en `contacto_grupos.py` y una prueba). **Regla:** en SQL nunca `CURRENT_DATE` ni `now()::date` para
  «hoy» del negocio: `(CURRENT_TIMESTAMP AT TIME ZONE 'America/Panama')::date`, o pasar la fecha de Panamá como parámetro.
  Una prueba que pasa de día y falla de noche (o al revés) es casi siempre UTC contra Panamá: mirar la hora UTC de la corrida.
  Revisado el 2026-12-13: no queda otro `CURRENT_DATE` ni `now()::date` en el código de `addons/`.

- **CI #271** (`98f6c51`, 2026-11-06) · La calculadora de envíos: 1 falla en 4674,
  `TestHerramientas.test_contrato_para_modelos_pequenos` («269 not less than 260 : cotizar_envio»). La descripción de
  una herramienta de Brian tiene que tener **menos de 260 letras** y como mucho 5 parámetros (para los modelos
  pequeños). El agente que la hizo corrió «como el CI» sus módulos, pero no las pruebas de `dcasa_brian`. Arreglo:
  `3682053` (227 letras). **Regla:** toda herramienta nueva de Brian se prueba con `TEST_TAGS=/dcasa_brian:TestHerramientas`.
- **CI #211** (`52fa1ec`, 2026-10-22) · Tanda del 22 oct unida (ocho ramas). El registro no se pudo bajar (la API da
  la dirección del blob y el proxy de esta máquina la bloquea con 403; `get_job_logs` del MCP de GitHub con
  `tail_lines` sí funciona). Una corrida completa en local halló las causas: (a) `dcasa_existencias` exige motivo en
  todo ajuste de inventario y el importador (`dcasa_catalogo/inventario_anterior.py`) y las existencias de prueba no lo
  daban → `74d7099` (`inventory_name` en el contexto); (b) la prueba de «Telegram caído» de las alertas deja a propósito
  un `ERROR` en el registro y `scripts/test.sh` falla con cualquier `ERROR` → `5c1a96f` (`assertLogs`). **Regla:** un
  módulo que agrega una exigencia (motivo, grupo, candado) rompe a los demás que escriben ese modelo; buscarlos con
  `grep` antes de unir, y toda prueba que provoca un `ERROR` lo atrapa con `assertLogs`.
- **CI #212** (`5c1a96f`) · Las pruebas de Odoo pasaron, pero «Imagen Docker» falló al instalar: `ParseError …
  copiar_views.xml … action_dcasa_precios_combo no es una acción válida en product.product`. Causa: la rama de combos
  agregó el botón a `product.product_template_form_view`, y la ficha de la variante (`product_normal_form_view`,
  `mode=primary`) hereda de ella; el método solo existe en `product.template`. Se notó recién cuando otra rama
  (copiar) heredó la ficha de la variante y Odoo la validó entera. Arreglo `abfe96f`: el botón hereda de
  `product.product_template_only_form_view`, con prueba de que la variante carga sin él. **Regla:** un botón
  `type="object"` en la ficha del producto va en `product_template_only_form_view` salvo que el método exista también
  en `product.product`.

- **CI #139** (`b1cf3c4d`, 2026-10-14) · Síntoma: `FAIL: TestSuperficieRpc.test_metodos_publicos_en_lista_blanca`
  (1 de 2440). Causa: métodos públicos nuevos de Vendedores sin anotar. Arreglo: `b83f515d` →
  `addons/dcasa_base/tests/test_superficie_rpc.py` (lista blanca con motivo; cada acción exige grupo en el servidor).
- **CI #151** (`2a2e1d2d`, 2026-10-15) · Síntomas: `FAIL` en `dcasa_guia` `test_guia` [cotizacion] y `test_llevame`
  («lo que más usas»), `ERROR` en `dcasa_conversaciones` `test_atajos_inicio` (×2). Causas: la búsqueda sin tilde no
  encontraba «cotización»; prueba que dependía del reloj; el atajo de Oportunidades es de Gerencia. Arreglos: `66ab466`
  (búsqueda), `2c6e978e` (`addons/dcasa_guia/tests/test_llevame.py`), `22119f35`
  (`addons/dcasa_conversaciones/tests/test_atajos_inicio.py`).
- **CI #152** (`2c6e978e`) · Quedaban los 2 `ERROR` de `test_atajos_inicio` → `22119f35`.
- **CI #155 (PR #38) y #156 (main `e717a91d`)**, 2026-10-15 05:33 UTC · Síntoma: 3 `FAIL` en
  `TestDocumentosIntactos` (`test_factura_simple_pagada_igual`, `test_pedido_confirmado_igual`,
  `test_pedido_de_compra_igual_salvo_el_qr`). Causa: el HTML aprobado llevaba la fecha del día en que se generó y
  falló en cuanto Panamá pasó al 15 de octubre (05:00 UTC); CI #154 (04:46) había pasado. Arreglo: `b8b03c0` (PR #39)
  → `addons/dcasa_invoice/tests/documentos.py` y `tests/aprobado/pedido_confirmado.html` (reloj fijo).
- **CI #167** (`6bae4798`, 2026-10-16) · Síntoma: `FAIL: TestEquipo.test_el_menu_empleados_tiene_el_icono_de_la_marca`
  (1 de 3391). Arreglo: `fbf375b0` → `addons/dcasa_equipo/tests/test_equipo.py` («ícono de Empleados»); CI #168 en verde.

- **Una página pública que pide con `fetch` necesita `credentials: 'same-origin'` para sus pruebas de navegador**
  (enlace para choferes, 2026-11-09): con `'omit'` el navegador no manda la cookie `test_cursor` y el servidor de
  pruebas IGNORA la petición («has been ignored during test as it does not contain the test_cursor cookie», 400
  vacío): las pruebas de navegador fallan con «No apareció». En producción da igual si la ruta lee todo con `sudo()`
  después de validar su llave (la página misma, al abrirse, ya manda las cookies del sitio).
- **`max_content_length=` en `@http.route` corta antes del controlador**: un cuerpo más grande recibe el 413 HTML de
  werkzeug (sin las cabeceras propias de la ruta). La prueba espera 413, no el 400 del controlador.
- **Las pruebas de la Guía (`dcasa_guia`) necesitan todos los módulos instalados**: en una base con solo una parte
  (p. ej. la de envíos) fallan `planilla`, `seguro-social` y «la barra lateral no tiene Conversaciones», porque esas
  tareas se esconden cuando su pantalla no existe. No es el cambio: confirmar en el CI, que instala todo.
- **Una prueba de la portada que necesita una categoría VACÍA tiene que vaciarla toda** (CI #303, 2026-11-09): el CI
  instala `dcasa_catalogo`, que trae colchones publicados; apagar solo el producto de la prueba dejaba «Colchones» con
  productos y fallaba solo en el CI. Se apagan todos los publicados de la categoría (`child_of`). Se reproduce en una
  base con el catálogo (`dcasa_test_amplio`).

### Integración Juan (Odoo real + Worker real)

- **CI #215** (`9541408`, 2026-10-23) · 7 de 40 fallaron: la primera («bienvenida y pregunta por camas queen») con
  «(sin guion)», y las demás en cadena (`sinGuion` se acumula entre pruebas y sin la primera no hay `convId`: «conversacion_id
  tiene que ser un número entero»). Causa: desde F5 los nombres se guardan en MAYÚSCULAS y `juan_buscar_productos`
  desempata por nombre; con el catálogo real cargado, «cama queen» trajo otras cinco camas antes que la de la prueba.
  Arreglo `75324c5`: el guion busca «cama roble queen». **Regla:** cuando la primera prueba de la historia falla, las
  otras son ruido; arreglar esa y volver a correr.
- En esta máquina, `scripts/integracion_juan.sh` se corre **sin** `$S/bin` en el `PATH`: esa carpeta del scratchpad tiene
  un `curl` y un `npx` falsos de otra prueba y la integración «pasa» sin correr nada (el 23 oct dio «✔ OK» en falso).
  Con el `curl` y el `npx` de verdad (y `PYTHONPATH` con PyPDF2 2.12.1) corre completa: 40/40.

- **CI #151** · 7 de 40 pruebas de `juan/test/integracion/flujo.test.ts` fallaron (`«conversacion_id» tiene que ser un
  número entero`, «petición 3 sin paso en el guion», actividades vacías). Arreglo: `2c6e978e` →
  `juan/test/integracion/historia.ts` («la foto de Juan se pide con el código público»). Relación exacta entre
  síntomas y arreglo: sin confirmar.

- **CI #173 (2026-10-16)** · 6 de 40 fallaron con «Eso de la conversación no se cambia a mano (seguimiento_proximo)»: el
  candado nuevo de Conversaciones (#25) bloqueaba a las pruebas, que preparan sus casos escribiendo como **admin**
  por RPC. Al revisarlo apareció un hueco del candado: se saltaba con la clave del sistema en el contexto, y el
  contexto lo manda el cliente. Arreglo `6e031e9`: solo sudo o el administrador del sistema cambian esos campos.
  **Regla:** una clave en el contexto no es seguridad en un modelo donde el usuario tiene permiso de escritura (sí
  lo es donde el permiso de escritura es 0, como `dcasa.mensaje` y `brian.accion`). Antes de un candado nuevo,
  buscar quién escribe ese modelo en `juan/test/integracion/`.
- En local, 2 pruebas de «cotización automática» fallan por la versión de PyPDF2 de esta máquina (3.0.1; Odoo usa
  2.12.1 en CI): no es del código.

### Lint

- `7b3aef2` (2026-10-03): shellcheck SC2015 («A && B || C») en `archivar_fuentes.sh`.
- `fb563c7` (2026-10-01): el runner usa shellcheck 0.9, que marca SC2317 en la función del `trap EXIT` (las versiones
  nuevas la llaman SC2329).
- `0e2e9e2` (2026-10-09): línea de importaciones más larga de lo permitido (probablemente ruff).
- (Los runs exactos de estas tres fallas son anteriores a #112: sin confirmar.)
- Parecido, pero lo vigila una prueba y no el lint: descripciones de herramientas de Brian/Juan por encima del tope
  (`6bae4798`, tope de 260 caracteres; `ecd76f5`, contrato de herramientas de Juan). Run sin confirmar.

### Imagen y artefactos

- **CI #112** (`04e9bd6d`, 2026-10-13 00:35) · Síntoma: `Failed to CreateArtifact: Artifact storage quota has been
  hit` (job «Simulacro de restauración»). Causa: cada despliegue guardaba la imagen (~420 MB) como artefacto. Arreglo:
  `433c873` → `.github/workflows/limpiar-artefactos.yml`, `.github/scripts/limpiar_artefactos.sh`, copias de 1 día y
  los registros de diagnóstico ya no ponen el run en rojo (`docs/OPERACION.md`).
- `1db6348` (2026-10-01): imagen que no arrancaba en Cloudflare por `/dev/stderr` (ver incidentes anteriores).

### Despliegue

- **Desplegar 29** (producción, misma imagen `ab94128`, 2026-10-26 22:58 UTC, traslado a `dcasapty.com`) · El respaldo
  previo pidió `https://dcasapty.com/__edge/respaldo` y dio `curl: (6) Could not resolve host`: `URL_SITIO` ya era el
  dominio y sus registros A y CNAME ya estaban borrados, pero el dominio propio del Worker solo se crea en el paso
  «wrangler deploy», que va después. No se desplegó nada. Con el «sí» de la dueña, **Desplegar 30** con
  `respaldo_previo = false` (misma imagen: la base no cambia). **Regla:** el día que cambia `URL_SITIO` a un dominio
  nuevo, el respaldo previo no puede pasar; o se despliega sin él (con el «sí») o antes se respalda con la dirección
  vieja.
- **Desplegar 30** (23:04 UTC) · `wrangler deploy` salió bien pero **sin el dominio**: «Deployed dcasa triggers» solo
  listó workers.dev y los cron. Causa: **Desplegar hace checkout de `app_version`**, no de `main` («HEAD is now at
  ab94128» en el registro), y `edge/wrangler.jsonc` de `ab94128` no tenía `routes` (entraron en `de1fb04`). «Misma
  imagen, otro commit» no sirve para cambios de `wrangler.jsonc`. Arreglo inmediato: la dueña agregó los dos dominios a
  mano (Workers › dcasa › Domains › Add Domain, que es lo mismo que haría wrangler); arreglo de fondo: CI #230 sobre
  `main` (`741930d`, árbol = `de1fb04`) a staging y Desplegar con ese `app_version`. **Regla:** un cambio del borde
  (rutas, `vars`, `workers_dev`) se despliega con un `app_version` que lo contenga, o sea con una imagen construida
  de ese commit.
- **Desplegar 64** (11 nov, 09:07 UTC; sano a las 09:15; run 42992509876) · PR #109, squash `b8c6044`, `app_version`
  `cf64f97d898b1da616fc6c82bdd6f6559906e19d`, imagen `sha256:e84667ef…`, CI 332 con staging (run 42984980093). Los 21
  arreglos de la auditoría visual: solo estilos, JS de pantallas, dos vistas y el rótulo de un campo; con respaldo
  previo. Bien al primer intento. **Lo que enseñó el camino:** se lanzaron tres CI con staging (330, 331, 332) porque
  el trabajo siguió mientras corría el anterior y el gancho de cierre de la sesión obliga a subir todo commit y todo
  cambio sin guardar: la punta de la rama dejó de ser el commit probado y el CI en curso ya no servía para el PR (que
  se une con `expectedHeadSha`). **Regla:** mientras corre el CI que se va a unir, o no se toca el repositorio, o se
  acepta desde el principio que lo nuevo se sube y el CI se relanza sobre la punta (un solo despliegue con todo). No
  intentar «guardar para después» en el árbol de trabajo: el gancho no deja cerrar el turno.
- **Desplegar 65** (11 nov, 21:20 UTC; confirmado sano a las 21:34; run 43101954871) · PR #110, squash `b8d6a51`,
  `app_version` `b62903127c5483c8e6bd1cd4700e97a766accfb2`, imagen `sha256:66e84351…`, CI 334 con staging (run
  43093423535). El Inicio nuevo, el arranque sin pantalla en blanco, el menú del celular, «atrás» dentro del chat, la
  caja de responder del celular y la lista en tableta; con respaldo previo. Bien al primer intento, **un solo CI**.
  **Lo que funcionó esta vez:** mientras corría el CI no se tocó el árbol principal; lo que iba terminando (entregas y
  «Más datos») se unió y se probó en otra copia de trabajo (`local/integracion`), y entró a la rama recién después del
  despliegue, junto con el `merge -s ours` y los docs. Así el commit probado siguió siendo la punta de la rama y el
  `expectedHeadSha` valió. Lo listo se desplegó sin esperar a lo que faltaba: dos despliegues chicos en vez de uno
  grande que retrasara el arreglo que la dueña estaba esperando.
- **Desplegar 66** (11 nov, 22:36 UTC; confirmado sano a las 22:49; run 43112609143) · PR #111, squash `b66302a`,
  `app_version` `8859a44eb6316281e327103a0566259fc6e558f1`, imagen `sha256:a3bbe22a…`, CI 336 con staging (run
  43104407376). «Entregas pendientes» del Inicio igual que Bodega y «Más datos» plegable en la cotización; con respaldo
  previo. Bien al primer intento. Entre el fin del CI y el `merge -s ours` no se tocó la rama; los avisos de GitHub de
  «PR abierto» y «PR unido» que llegan a la sesión son el eco de lo que la propia sesión hizo (no piden nada).
- **Desplegar 67** (12 nov, 02:06 UTC; confirmado sano a las 02:19; run 43138676351) · PR #112, squash `50b343b`,
  `app_version` `f28c2ccd39abb3aeee1ed853bb1013004d80913f`, imagen `sha256:4a8a7ac0…`, CI 338 con staging (run
  43131640599). El modo oscuro; con respaldo previo. Bien al primer intento. Mientras corría el CI, los ayudantes
  nuevos (Juan cotiza envíos; pagos de Costos de IA) trabajaron en sus propias copias, sin tocar la rama.
- **Desplegar 68** (12 nov, 23:1x UTC; salud sana; run 43325822963) · PR #113, squash `b78d472`, `app_version`
  `98f8002aab2b11af216c60fa847bc0d161aaf153`, imagen `sha256:f2efed11…`, CI 340 con staging (run 43280069880). Juan cotiza
  envíos con la promoción, reparto justo y Costos de IA con «Pagar»; con respaldo previo. El CI frenó la primera vez en el
  respaldo previo de staging (staging dormido: «curl: (56) Recv failure», cuarta vez); se despertó staging con tres
  `curl …/web/login` y se repitió solo el trabajo fallado («rerun_failed_jobs»): bien. Luego **Desplegar Juan 21** (run
  43328387534) para el Worker (la guardia del envío y `/odoo/salud` con `mes`).
- **Desplegar Juan 22** (13 nov, 00:4x UTC; run 43339636718) · PR #114, squash `d5c9ef9`, CI 342 con staging (run
  43328896843). La segunda puerta de Instagram, apagada sin sus dos secretos. Solo Worker: el diff no tocaba `addons/`,
  así que no hubo Desplegar de Odoo. Bien al primer intento.
- **Desplegar 69** (13 nov, 03:04–03:20 UTC; salud sana; run 43356475622) · PR #115, squash `7d965cd`, `app_version`
  `2ced21ccb09f555da0159f1493867318617100e1`, imagen `sha256:1ad42b80…`, CI 345 con staging (run 43347631246). Juan ya
  no dice «no lo manejamos» de lo que existe sin publicar. El CI 344 había fallado en el contrato de Brian
  (`test_contrato_para_modelos_pequenos`): las descripciones de `juan_buscar_productos` (367) y `juan_ver_producto`
  (271) pasaban de 260 letras. **Lección:** toda herramienta `juan_*` y de Brian cuenta para ese tope; al alargar una
  descripción, correr ese test antes del CI. Luego **Desplegar Juan 23** (run 43358329275, 03:22 UTC) para el Worker
  (regla 2 del prompt y la guardia `niega_producto`). Bien al primer intento.
- **Desplegar 70** (13 nov, 04:29–04:45 UTC; salud sana; run 43365883978) · PR #116, squash `24493be`, `app_version`
  `70ac6f349a9e8be6f2939f063360de1031272fc9`, imagen `sha256:7c1a9d4c…`, CI 347 con staging (run 43358982543). Los
  comentarios de Instagram y Facebook, apagados; con respaldo previo. Luego **Desplegar Juan 24** (run 43367600509, 04:47
  UTC). Bien al primer intento (staging despierto antes del CI con tres `curl …/web/login`). **Lección:** antes de dar por
  hecho que algo de Meta «no anda» o «sí anda», leer la documentación del campo: los avisos de comentarios piden acceso
  avanzado por las dos puertas (página e inicio de sesión de Instagram). Y al contar resultados en HTML, no fiarse de un
  atributo (`itemprop="name"`) cuyo orden cambia: contar la tarjeta (`oe_product_cart`).
- **Desplegar Juan 25 y Desplegar 71** (14 nov; salud sana a las 00:35 UTC: `{"ok": true, "version": "2bcc23e70c14",
  "base_al_dia": true, "humo": "ok"}`) · PR #117, squash `894959b`, `app_version`
  `2bcc23e70c1437d93c4fab310602ef2a71f9b747`, imagen `sha256:99d1039a…`, CI 349 con staging (run 43524742607). Avisos de
  Telegram ordenados (la noche sin clientes), lote 1 de la web, «Busca con una foto» (módulo nuevo
  `dcasa_buscar_foto`), el robot como ícono de Brian y el horario de la tienda; con respaldo previo. **Por primera vez
  Juan antes que Odoo:** Desplegar Juan 25 (run 43533101840, 00:18 UTC; `/salud` con `894959be…`) y después Desplegar 71
  (run 43533399099). La razón: Odoo nuevo trata `sin_leer` sin motivo como un fallo del lector; si Odoo sube primero,
  cada imagen que el Juan viejo manda sin motivo levanta un aviso falso. **Regla:** cuando Odoo empieza a esperar un
  campo nuevo del Worker, Juan va primero; cuando el Worker empieza a llamar una ruta nueva de Odoo, Odoo va primero
  (o el Worker tolera el 404). Bien al primer intento. La dueña autorizó subirlo sin esperar su visto bueno («Apruébalo
  y punto»).
- **Desplegar Juan 26 y Desplegar 72** (14 nov; salud sana a las 07:46 UTC: `{"ok": true, "version": "f461cad33626",
  "base_al_dia": true, "humo": "ok"}`) · PR #118, squash `ea3bd96`, `app_version`
  `f461cad33626b07adc2d5a70ca1971aaae595015`, imagen `sha256:cff08b93…`, CI 355 con staging (run 43564565700). Brian de
  la tienda (módulo nuevo `dcasa_brian_tienda`) y el lote 2 de la web; con respaldo previo. Otra vez Juan primero (run
  43571228282, 07:28–07:30 UTC; el Durable Object `TiendaSesion` es su migración v2) y Odoo después (run 43571429646,
  07:30–07:46 UTC). Antes del deploy: tres vueltas de revisión adversarial y cuatro CI (351 falló por una prueba de
  navegador sin `websocket-client`; 352 y 353 se cancelaron para meter arreglos; 354 falló con todos los módulos por la
  fecha de `/privacidad` y el xpath de `pie_mi_cuenta`). Prueba de punta a punta en staging con el Worker de verdad.
  **Lección de la prueba:** en staging hay que esperar `networkidle` antes de tocar la burbuja: sin el JS cargado el
  botón no hace nada (en un teléfono lento pasaría igual; anotarlo si alguien se queja). Bien al primer intento.
- **Desplegar 73** (14 nov, 17:39–17:54 UTC; salud sana; run 43622302488) · PR #119, squash `77702bb`, `app_version`
  `17f0c8295bf842c854c71c4c8222afb146a5aeac`, imagen `sha256:b97f72d0…`, CI 357 con staging (run 43615430952). La
  burbuja de Brian cambia de pose con la sección en pantalla (solo JS de `dcasa_brian_tienda`; Juan no cambió, así que
  no hubo Desplegar Juan). **Lección:** el primer intento de squash dio 409 porque escribí de memoria el SHA largo de
  `expectedHeadSha`; siempre `git rev-parse` antes, nunca completar un SHA a ojo. Bien al segundo intento, sin daño.
- **Desplegar 77** (16 nov, 13:01–13:2x UTC; salud sana: `{"ok": true, "version": "26b357d3bd51", "base_al_dia":
  true, "humo": "ok"}`; run 43871897257) · PR #126, squash `a904ec65`, `app_version`
  `26b357d3bd51d1e64b5fa51fcdbba8cda2cc4280`, imagen
  `sha256:ebc046c979058cb9d354a4a25179196a356a068b61e989e94c5d5e910894b742`, CI 371 con staging (run 43861779415).
  El Black Friday: la campaña del sitio, los combos inamovibles con la regla del par y el chat de la web como Andrés;
  con respaldo previo. **Juan 28 ANTES que Odoo** (el saludo «Hola, soy Andrés» vive en `juan/src/tienda/prompt.ts`;
  el de la página, en `brian_tienda.js`). Bien al primer intento. **Lecciones:** (1) el paso «Esperar a que el sitio
  esté sano» del despliegue a staging tardó 16 minutos **después** de que staging ya respondía con la versión nueva
  (son los 600 s de vigilancia más las vueltas): no hay que darlo por colgado ni relanzar nada. (2) La API de Actions
  devuelve el estado de una ejecución **cacheado** varios minutos (`updated_at` se queda quieto): para saber si un
  despliegue terminó, mirar `/dcasa/salud` del sitio, no solo el estado del job. (3) Abrir el PR dispara otro CI
  aunque el título lleve `[skip ci]` (eso solo vale para los push): cancelarlo, como dice la receta.
- **Desplegar 76** (15 nov, 19:48–20:0x UTC; salud sana: `{"ok": true, "version": "754aceaf18e7", "base_al_dia":
  true, "humo": "ok"}`; run 43754485392) · PR #122, squash `b012494`, `app_version`
  `754aceaf18e7ed66ef1e69ec59a2ab5351a80574`, imagen `sha256:1cfb8e4f226604186ee8298d4c37dd5651a248f96c94119db3ee820b8b033207`,
  CI 365 con staging (run 43732155027; las pruebas de Odoo del CI tardaron ~45 min). Paleta con bandas en azul noche
  y pie claro, menú sin «Escríbenos», sección de contacto y el carrito en el chat de la tienda; con respaldo previo;
  Juan no cambió. Bien al primer intento. **Lecciones:** (1) **la tarifa del visitante:** en esta base la tarifa
  «Default» no está ofrecida al sitio (`website.pricelist_ids` vacío), así que `request.pricelist` sale vacío y la
  página muestra el precio sin tarifa, mientras el carrito sí usa la del contacto. Cualquier regla de tarifa (la
  campaña del sitio) necesita que el sitio la ofrezca (`dcasa.campana._dcasa_tarifa_del_sitio`). (2) Juan y el chat
  de la tienda dicen `list_price` a secas (`_j_ficha_corta`): un precio especial tiene que pasar por ahí también.
  (3) Una regla de tarifa de **precio fijo** deja iguales todas las variantes; para bajar lo mismo a cada medida, la
  fórmula con `price_surcharge` negativo. (4) Las capturas que comparan «hoy» con una propuesta: cuando la propuesta
  ya está en el código, el «hoy» se simula con un selector más específico que el del código (si no, sale igual).
  (5) La máquina se reinició dos veces: lo que no está en la rama se pierde con ella; pasar el trabajo a la rama en
  cuanto se pueda subir sin romper la regla de «nada entre el CI y el squash». (6) La prueba
  `TestRevisionPdf.test_el_tope_de_cotizaciones_no_se_salta_con_otra_sesion` puede fallar si la corrida cruza el
  cambio de hora (pasó a las 15:00): es de la hora, no del cambio; repetirla.
- **Desplegar 75** (15 nov, 08:16–08:3x UTC; salud sana: `{"ok": true, "version": "6c7fdc425be3", "base_al_dia":
  true, "humo": "ok"}`; run 43693725820) · PR #121, squash `6221175`, `app_version`
  `6c7fdc425be329adb00180abfc5a20347bf2ff0f`, imagen `sha256:84085a134a139c75cf76db42220b342d958691334551d43fb33dea637eba0065`,
  CI 363 con staging (run 43689911281). La portada v3 (secciones compactas, carrito como ícono, paleta nueva, chat de
  vidrio); con respaldo previo; Juan no cambió. Bien al primer intento. **Lecciones:** (1) **las pruebas de navegador
  solo corren en local**: el CI no instala `websocket-client` y Odoo las salta; para un cambio visual, correr
  `scripts/test.sh` aquí con `pip install websocket-client` en el venv (encontró 5 fallas que el CI habría dejado pasar:
  el antetítulo más chico tocaba el hero del contrato visual y el carrito salía ovalado). (2) `.o_dcasa_home .btn` pide
  `min-height: 3rem` y es más específica que una clase sola: un botón de la portada con otro tamaño necesita un selector
  de dos clases. (3) La portada tarda 2-3 s en arrancar las interacciones: medir flechas, carriles o burbuja antes de eso
  da «no está»; esperar a que `.o_dcasa_rail_track` tenga `id` (lo pone `carril.js`). (4) Para capturas del chat con
  conversación, `dcasa_brian_tienda/tests/worker_simulado.py` corre suelto (`--puerto`, `--token-worker`, `--odoo`,
  `--token-odoo`) y Odoo con `JUAN_URL`, `JUAN_WORKER_TOKEN` y `JUAN_ODOO_TOKEN`; en esta máquina el puerto 8787 ya está
  ocupado (usar 8788).
- **Desplegar Juan 27 y Desplegar 74** (15 nov; salud sana a las 04:02 UTC) · PR #120, squash `3cd053b`, `app_version`
  `d52a72b7dd9d3de8ab63ab0a7d7a1ca2892e00ec`, imagen `sha256:a224f8c2…`, CI 359 con staging (run 43668175433). Brian
  siempre activo de noche (`avisar_cerrado` en `/config`; sin la clave, Juan se porta como antes, así que Juan va
  primero sin riesgo). **Lección:** staging estaba detenido («contenedor: stopped») y `/web/login` daba 503 varios
  minutos; `GET /` (la tienda guardada en el borde) contesta igual y no lo despierta: hay que insistir con
  `/web/login` hasta el 200 (unos 4 minutos) antes de lanzar el CI con staging. Bien al primer intento.
- **Versión estable 4 ensayada en staging** (11 nov, 03:16–03:40 UTC, run 42951600639 de «Volver a una versión
  estable», lanzado desde la rama de trabajo: el botón solo exige `main` para producción). Estable 4 = imagen de
  Desplegar 63 (`acda72c1…`, `app_version` `3e2ccfc`) + Juan hasta Desplegar Juan 20. Bien al primer intento.
- **Desplegar Juan 20** (02:21 UTC del 11 nov, solo Juan) · `/salud` con `c378382` (PR #107, árbol = `f1cba72`, CI #321
  verde con staging): Instagram prueba subir y enviar en la misma llamada (como Messenger), luego `attachment_id`, luego
  URL; si nada sale, «Por qué no salió» en Odoo dice qué contestó Meta a cada intento. Juan 19 (solo la subida aparte)
  siguió dando «(#100) Error al subir el producto». **Confirmado:** la foto llegó por Instagram. Lección: para Messenger
  e Instagram, subir el archivo en el mismo `me/messages` (multipart `filedata`) es lo que funciona; Meta no logra bajar
  nuestras URL firmadas (WhatsApp sí).
- **Desplegar Juan 19** (21:06 UTC del 10 nov, solo Juan) · `/salud` con `f8a6c24` (PR #106, árbol = `b955b2f`, CI #319
  verde con staging): Instagram sube la foto (`me/message_attachments`, `platform=instagram`) y la manda con su
  `attachment_id`; si Meta no la acepta, va por URL como antes.
- **Desplegar Juan 18** (19:09 UTC del 10 nov, solo Juan) · `/salud` con `ac75436` (PR #105, árbol = `4c16cd2`, CI #317 verde con
  staging): un aviso de WhatsApp sin mensaje ni palomita se anota con su forma («aviso sin mensajes ni palomitas»).
- **Desplegar Juan 17** (17:55 UTC del 10 nov, solo Juan) · `/salud` con `d40607f` (PR #104, árbol = `cf52548`, CI #315
  verde con staging; la #314 se canceló para sumar el `fbtrace_id`): 131070 → `take` de Thread Control y un reintento;
  todo envío rechazado deja código y `fbtrace_id` en el registro; `standby` y `messaging_handovers` solo se anotan.
- **Desplegar Juan 16** (16:09 UTC del 10 nov, solo Juan) · `/salud` con `ac5beb2` (PR #103, árbol = `a962482`, CI #312
  verde con staging): si el perfil de Messenger/Instagram no responde (falta «Business Asset User Profile Access»), el
  nombre sale de la conversación de la página (`me/conversations … fields=participants`).
- **Desplegar Juan 15** (03:37 UTC del 10 nov, solo Juan) · `/salud` con `7707b53` (PR #102, árbol = `5d19c7c`, CI #310
  verde con staging): el nombre del cliente de Messenger e Instagram se le pide a Meta (`nombreDePerfil`).
- **Desplegar Juan 14** (02:28 UTC del 10 nov, solo Juan: Odoo sin cambios) · `/salud` con `4cc4b97` (PR #101, árbol =
  `3af9123`, CI #308 verde con staging): las fotos y archivos de Messenger se suben a Meta en vez de ir por URL.
- **Desplegar 63 y después Desplegar Juan 13** (23:26 y 23:43 UTC del 9 nov, `app_version` `3e2ccfc` = SHA de la rama,
  imagen `sha256:acda72c1…` de CI #305, respaldo previo) · Odoo sano y confirmado 23:43 (versión `3e2ccfc3e9d1`, base al
  día, humo ok): enlace para choferes, «Colchones» abre WhatsApp y Dependabot (PR #100, `main` = `4a01039`, árbol =
  `3e2ccfc`). Juan: `/salud` con `4a01039` y las llaves intactas (Messenger recién conectado sigue «configurado»). Se
  frenó el despliegue mientras WhatsApp no enviaba (para no mezclar cambios con un problema abierto) y se soltó al
  confirmar que era de Meta: Messenger funcionaba de punta a punta. Antes, la CI #303 y la #304 fallaron por pruebas
  (ver «Tests de Odoo» y «Flakes»).
- **Desplegar 61 y después Desplegar Juan 11** (18:45 y 19:01 UTC del 7 nov, `app_version` `e53e5d8` = SHA de la rama,
  imagen `sha256:4ef8d264…` de CI #296, respaldo previo) · Odoo sano y confirmado 19:00 (versión `e53e5d8b4ebf`): el
  remitente propio de Camila y el aviso de Resend (PR #95, `main` = `848d314`, árbol = `e53e5d8`). Juan: sin tope de notas
  de voz. **Lección:** Resend trae el conteo de aperturas y clics **apagado de fábrica** por dominio, y se mete en el correo
  al enviarlo (lo ya enviado nunca cuenta); va en un subdominio de campañas para no tocar las facturas. «Auto configure»
  de Resend con Cloudflare puso solos los registros del subdominio, sin tocar los del dominio principal.
- **Desplegar 60 y después Desplegar Juan 10** (06:44 y 06:59 UTC del 7 nov, `app_version` `274f13d` = SHA de la rama,
  imagen `sha256:cd0d8a80…` de CI #294, respaldo previo) · Odoo sano y confirmado 06:58 (versión `274f13dff3ee`, base al
  día, humo ok): citas, reenviados, reacciones y palomitas en el chat, más lo que quedaba de los issues #24 y #25, con
  dos revisiones adversariales (PR #94, `main` = `6d5dc8b`, árbol = `274f13d`). Juan, después de Odoo: `/salud` con
  `6d5dc8b`. **Lecciones de la noche:**
  - Dos agentes en paralelo en *worktrees* distintos que tocan `juan/src/motor/conversacion.ts` chocan en las
    importaciones y en métodos vecinos; los choques se resolvieron «con los dos lados» y Juan pasó entero (1308).
  - Para que los arreglos de una revisión no vuelvan a chocar, el segundo agente trabajó **encima de la unión**
    (`prueba-union-r8-citas`), y el otro solo en su rama con cambios localizados.
  - El contenedor se reinició 4 veces: un agente cortado se reanuda con un mensaje si el sistema lo ofrece; si no, uno
    nuevo sigue desde el `git status` del *worktree*. Pedirles commits por grupo de arreglos en verde salvó el trabajo.
- **Desplegar 59** (03:22 UTC del 7 nov, `app_version` `142c3d9` = SHA de la rama, imagen `sha256:5569ef81…` de CI
  #292, respaldo previo) · sano y confirmado 03:36 (versión `142c3d9e0c49`, base al día, humo ok): los botones blancos de
  Sofía ya no se borran al pasar el puntero (PR #93, `main` = `46343c1`, árbol = `142c3d9`). Causa: el SCSS fijaba
  `background` en `.btn-outline-primary` y Bootstrap pone el texto blanco en `:hover`. **Regla:** al cambiarle el
  fondo a un botón de Bootstrap, fijar también su `:hover`/`:focus-visible`/`:active`; la prueba lo mide con un
  `Input.dispatchMouseEvent` de verdad (un `:hover` no se puede forzar desde el JavaScript de la página).
- **Desplegar 58 y después Desplegar Juan 9** (00:48 y 01:04 UTC del 7 nov, `app_version` `8f3cdc3` = SHA de la rama,
  imagen `sha256:4b56a22c…` de CI #290, respaldo previo) · Odoo sano y confirmado 01:03 (versión `8f3cdc322808`, base al
  día, humo ok): Camila etapa 1b, la casilla de novedades que se activa sola al agregar el correo, con las dos
  revisiones adversariales (PR #92, `main` = `cb541f8`, árbol = `8f3cdc3`). **Juan va DESPUÉS de que Odoo esté sano:**
  el Worker nuevo llama a `guardar_correo` y `no_quiere_novedades`, que un Odoo viejo no tiene; al revés no se rompe
  nada (un Worker viejo ignora `permiso_correo`). `/salud` de Juan con `cb541f8`. El CI #289 se canceló a mitad de las
  pruebas de Odoo para relanzarlo con los arreglos de la segunda revisión (CI #290): una subida en vez de dos.
  **Lección de la sesión:** el contenedor de la sesión se reinició dos veces; los agentes en *worktree* no pierden su
  trabajo (queda sin commit en disco) y siguen al reanudarlos con un mensaje, pero los vigilantes y las pruebas en
  segundo plano mueren: las pruebas largas, en primer plano y en dos pasos (instalar; luego `-u` con las etiquetas).
- **Desplegar 57** (23:03 UTC del 6 nov, `app_version` `b261ec6` = SHA de la rama, imagen `sha256:90e90217…` de CI
  #287, respaldo previo) · sano y confirmado (versión `b261ec685690`, base al día, humo ok): la pantalla nueva de Sofía
  y Brian al día con los 6 arreglos de su revisión adversarial (PR #91, `main` = `24a654f`, árbol = `b261ec6`). Juan no
  cambió. Se canceló el CI #286 (solo Sofía) para relanzarlo con Brian (CI #287): una vuelta en vez de dos.
- **Desplegar 55 (fallido) y Desplegar 56** (21:14 y 21:17 UTC del 6 nov, imagen `sha256:5564e4b9…` de CI #282) ·
  PR #88 («Ver más» en la foto del catálogo y Dependabot; `main` = `513b094`, árbol = `3a1c1d3`). **El 55 falló con
  `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE`** porque se le pasó `app_version` = `513b094` (el *squash*): la misma trampa del
  2026-10-16 (arriba), ya escrita y repetida igual. Cloudflare activó el Worker nuevo (mismo código probado) y dejó la
  imagen anterior; producción siguió sana en `3fb5770`. El **56** con `app_version` = `3a1c1d3` (el SHA de la rama que
  construyó el CI) salió bien: respaldo en 50 s, sano 21:22 y confirmado (versión `3a1c1d3fc144`, base al día, humo
  ok). **Regla, otra vez:** antes de lanzar Desplegar, copiar `app_version` del registro del CI («El sitio está sano
  con la versión …» del staging), nunca del resultado del *merge*. **Desplegar Juan 8** desde `main` a la vez: bien
  (`/salud` con `513b094`; las «7 cosas por revisar» son claves y canales que ya faltaban: `ANTHROPIC_API_KEY`,
  puente QR, `META_PAGE_TOKEN`). El PR llevaba `[skip ci]`: no hubo CI del PR que cancelar.
- **Desplegar 54 y Desplegar Juan 7** (18:52 UTC del 6 nov, `3fb5770`, imagen `sha256:29309f79…` de CI #280, respaldo
  previo) · Odoo sano y confirmado 19:07 (versión `3fb5770cdf1a`, base al día, humo ok): Camila etapa 2 con los 11
  arreglos de su revisión adversarial (PR #87, `main` = `3195d7d`, árbol = `3fb5770`; migración `19.0.2.0.0`). Juan
  desde `main` a la vez (`campana_correo` en su prompt): `/salud` con la versión `3195d7d`. El CI del PR (#281) se canceló.
- **Desplegar 53** (16:15 UTC del 6 nov, `61d5c44`, imagen `sha256:14d30d8e…` de CI #278, respaldo previo) · sano y
  confirmado 16:30 (versión `61d5c442dffa`, base al día, humo ok): solo documentación (PR #86, `main` = `dc45e48`),
  desplegada con imagen nueva para que el contenedor arrancara con `RESEND_CAMPANAS_API_KEY`, que la dueña pegó en el
  panel. El CI del PR (#279) se canceló.
- **Desplegar 52** (11:13 UTC del 6 nov, `b84e57d`, imagen `sha256:dfbf424f…` de CI #276, respaldo previo) · sano y
  confirmado 11:27 (versión `b84e57d2dacb`, base al día, humo ok): Camila etapa 1, módulo nuevo `dcasa_camila`, con
  los 12 arreglos de su revisión adversarial (PR #85, `main` = `0d69999`, árbol = `b84e57d`). Incluye `edge/` (la
  variable `RESEND_CAMPANAS_API_KEY` en la lista blanca del contenedor). El CI del PR (#277) se canceló. Juan no cambió.
- **Desplegar 51 y Desplegar Juan 6** (08:59 UTC del 6 nov, `a307425`, imagen `sha256:f0b0b240…` de CI #274, respaldo
  previo) · Odoo sano y confirmado 09:13 (versión `a30742505947`, base al día, humo ok): la varita («Sugerir») escribe
  siempre o dice por qué (PR #84, `main` = `237d2f3`, árbol = `a307425`). Juan desde `main` a la vez: `/salud` con la
  versión `237d2f3` y `whatsapp_cloud` configurado. El CI del PR (#275) se canceló.
- **Desplegar 50** (07:33 UTC del 6 nov, `3682053`, imagen `sha256:53e76dc6…` de CI #272, respaldo previo) · sano y
  confirmado 07:47 (versión `3682053cbbbc`, base al día, humo ok): la calculadora de envíos, módulo nuevo
  `dcasa_envios` (PR #83, `main` = `e924a9c`, árbol = `3682053`). CI #271 había fallado por la descripción de una
  herramienta de Brian (ver Tests de Odoo). El CI del PR (#273) se canceló. Juan no cambió.
- **Desplegar 49 y Desplegar Juan 5** (05:46 UTC del 6 nov, `8701e17`, imagen `sha256:64ae4de1…` de CI #264, respaldo
  previo) · Odoo sano y confirmado 05:59 (versión `8701e17f1afa`, base al día, humo ok): WhatsApp oficial guarda el
  mensaje antes del 200 a Meta y la documentación unida (PR #82, `main` = `24d3207`, árbol = `8701e17`). Juan desde
  `main` (`desplegar-juan.yml`, `entorno = production`, `dry_run = false`), a la vez: `wrangler deploy` bien;
  `/salud` con `whatsapp_cloud` configurado y la versión `24d3207`; el único aviso es el de siempre (falta
  `ANTHROPIC_API_KEY` de respaldo). El CI del PR (#270) se canceló.
- **Desplegar 48** (03:42 UTC del 6 nov, `ca5f98f`, imagen `sha256:46c5231f…` de CI #262, respaldo previo) · sano y
  confirmado 03:56 (versión `ca5f98f69b51`, base al día, humo ok): el mantenimiento (PR #77, `main` = `4f66c2c`,
  árbol = `ca5f98f`). El CI del PR (#263) se canceló. Las dependencias nuevas de Juan entraron con Desplegar Juan 5.
- **Primer ensayo de «Volver a una versión estable»** (staging, `estable-3`, run 42149850218, 6 nov) · sano en unos
  12 minutos, ya con las acciones nuevas de Dependabot. Ver [VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md).
- **Desplegar 47** (21:31 UTC del 5 nov, `e97958e`, imagen `sha256:aa3c4c06…` de CI #260, respaldo previo) · sano
  21:45 (versión `e97958e01847`, base al día, humo ok): «Guardar y responderle» (PR #76, `main` = `700c34a`, árbol =
  `e97958e`). El CI del PR (#261) se canceló. Juan no cambió.
- **Desplegar 46** (19:33 UTC del 5 nov, `cbaff7a`, imagen `sha256:14f3fe34…` de CI #258, respaldo previo) · sano
  19:47 (versión `cbaff7ab9c2d`, base al día, humo ok): Sofía «Guarda sus datos» (PR #75, `main` = `42f379c`, árbol =
  `cbaff7a`). El staging del CI pasó el respaldo previo; el CI del PR (#259) se canceló. Juan no cambió.
- **Desplegar 45** (18:12 UTC del 5 nov, `63bcdef`, imagen `sha256:32b31395…` de CI #256, respaldo previo) · sano
  18:27 (versión `63bcdef9ebbe`, base al día, humo ok): Sofía baja con scroll y la prueba de scroll de toda pantalla
  propia (PR #74, `main` = `91507ca`, árbol = `63bcdef`). El staging del CI #256 se frenó en el respaldo previo por un
  **429 de R2**; **Desplegar 44** (staging, mismo digest) salió sano. El PR se unió con los tests ya verdes y antes de
  que terminara staging, para poder subir la rama sin colar código sin probar; el CI del PR (#257) se canceló.
- **Desplegar 43** (05:12 UTC del 5 nov, `a1d4b7d`, imagen `sha256:2003322b…` de CI #254, respaldo previo) · sano y
  confirmado 05:26 (versión `a1d4b7d62fc6`, base al día, humo ok): **módulo nuevo `dcasa_sofia`** (Sofía, la asistente
  del CRM; PR #73, `main` = `ff2ddd3`, árbol = `2de05a8`). El módulo se instaló solo en el arranque porque ya estaba en
  `ODOO_MODULES` (docker/entrypoint.sh) en esa misma imagen. El CI que abrió el PR (#255) se canceló: era el mismo árbol.
  Después, la rama se puso al día con un merge de `main` (el clasificador no deja `reset` + `push --force`).
- **Desplegar 42** (01:57 UTC del 5 nov, `71d0040`, imagen `sha256:d02db548…` de CI #252, respaldo previo) · sano y
  confirmado 02:12 (versión `71d0040c988b`, base al día, humo ok): tasa de cierre en el Resumen de Juan (PR #72, `main`
  = `57d718b`, árbol = `43eed13`). Esta vez el staging del CI sí pasó el respaldo previo.
- **Desplegar 41** (21:50 UTC del 4 nov, `43a105d`, imagen `sha256:0dde5051…` de CI #250, respaldo previo) · sano y
  confirmado 22:04 (versión `43a105db925a`, base al día, humo ok): clientes repetidos (buscar por celular, datos del
  cliente en la cotización y la factura, «Es esta persona»; PR #71, `main` = `23026ec`, árbol = `0350a3d`). **Tercera
  vez** que el staging del CI se frena en el respaldo previo con staging dormido (61 s); **Desplegar 40** (staging
  directo con el mismo digest) salió sano. Hace falta que el respaldo previo de staging despierte el sitio y espere.
- **Desplegar 39** (00:55 UTC del 4 nov, `50b52c6`, imagen `sha256:a167a596…` de CI #247, respaldo previo) · sano y
  confirmado 01:08 (versión `50b52c6c6247`, base al día, humo ok): Inicio con
  tres paneles, CRM al chat, vendedoras activas, notas de voz, fotos de varios productos (PR #70). El staging del CI #247
  se frenó otra vez en el respaldo previo (61 s, staging dormido); **Desplegar 38** (staging directo con el mismo digest)
  salió sano. Ya van dos veces: si se repite, que el respaldo previo de staging despierte el sitio y espere antes de
  pedir el volcado.
- **Desplegar 37** (05:56 UTC del 3 nov, `594522c`, imagen `sha256:fb452fb7…` de CI #245, respaldo previo) · sano
  05:59 y confirmado 06:10 (versión `594522c77c27`, base al día, humo ok): «Sin leer» = lo que espera a una persona, cotizaciones del
  chatbot y la web que vencen solas, ventas atribuidas en tres (PR #69). CI #243 salió **rojo** en `TestSuperficieRpc`:
  el módulo sobrescribía `create` y `action_draft` de `sale.order` sin entrada en `LISTA_BLANCA`. **Regla:** también un
  *override* de un método público de Odoo (`create`, `write`, `action_*`) en un módulo nuestro va a `LISTA_BLANCA`
  con el motivo «OVERRIDE …».
- **Desplegar 36** (04:15 UTC del 3 nov, `b9ded11`, imagen `sha256:25018016…` de CI #240) · sano y confirmado 04:29:
  notas de voz, stickers, columna ajustable y Origen (PR #68). **Desplegar Juan 4** (04:15, `14be013`) en paralelo,
  porque cambió `juan/`; Desplegar Juan solo se lanza cuando cambia `juan/`.
- **Desplegar 35** (03:26 UTC del 3 nov, `d285ee7`, imagen `sha256:710e9d2c…`) · sano y confirmado 03:40: privacidad
  con Juan y enlace del catálogo (PR #67). El staging de esa imagen salió de **Desplegar 34** (staging directo, 03:10):
  el despliegue a staging del CI #239 se frenó en el respaldo previo con HTTP 000 a los ~63 s porque staging estaba
  dormido. **Regla:** si el respaldo previo de staging da HTTP 000 (no 429 ni 503), la imagen ya está construida y
  probada: lanzar «Desplegar» a staging con su `imagen_digest` en vez de repetir todo el CI.
- **Desplegar 33** (17:55 UTC del 2 nov, `441635e`, imagen `sha256:c3efff19…` de CI #237, respaldo previo) · sano
  17:59 y confirmado 18:09 (versión `441635e5b372`, base al día, humo ok): Valor del inventario y lo cobrado por forma
  de pago (PR #66). En horario de tienda porque la dueña lo pidió «ya mismo»: ~2 min de 503 mientras arrancaba la
  imagen nueva. El CI #236 se canceló a propósito: la revisión adversarial encontró que faltaba el método en la lista
  blanca de `test_superficie_rpc.py` (habría salido rojo). **Regla:** todo método público nuevo de un modelo `dcasa`
  va a `LISTA_BLANCA` con su motivo en el mismo commit.
- **Desplegar 32** (23:31 UTC del 27, `53c7b18`, imagen `sha256:da338f12…` de CI #231, respaldo previo) · sano y
  confirmado 23:46: arreglo de «Rastrear inventario» (PR #65).
- **Desplegar 31** (00:26 UTC del 27, `741930d`, imagen `sha256:efb5f5ac…` de CI #230 sobre `main`, respaldo previo
  hecho) · sano y confirmado 00:42 (versión `741930d52e2c`, base al día, humo ok, 600 s de vigilancia). «Deployed dcasa
  triggers» ya lista `dcasapty.com (custom domain)` y `www.dcasapty.com (custom domain)`: los que la dueña agregó a
  mano quedaron adoptados sin conflicto.

- **Desplegar 25** (producción, `75324c5`, 2026-10-23 06:38 UTC) · El respaldo previo recibió HTTP 503 («Odoo de
  producción está apagado») y no se desplegó: producción quedó como estaba. El respaldo no enciende el contenedor
  (`respaldar` sale si Odoo no está listo) y en producción un 503 es fallo. Esperé al cron que despierta a Odoo
  (`7 * * * *`) y **Desplegar 26** (07:12 UTC) hizo el respaldo y salió sano y confirmado. Por qué Odoo estaba apagado
  de madrugada si es 24/7 (después de Desplegar 24, sano a las 02:48): **sin confirmar**; mirar los registros del
  contenedor en Cloudflare de esa hora. **Regla:** ante ese 503, esperar el minuto 7 de la hora siguiente y relanzar;
  no desplegar sin respaldo salvo que la dueña lo pida para arreglar una caída.

- **CI #140** (staging, `b83f515d`, 2026-10-14) y **Desplegar run 2** (staging, mismo commit, digest `efbdeae2…`) ·
  Odoo 500 en `/dcasa/salud` 20 min. Causa probable: base sin actualizar (sin confirmar). Siguiente: `a1e89e41`
  (diagnóstico solo en staging: `addons/dcasa_sesiones/diagnostico.py`); CI #142 terminó en verde (sin confirmar que
  ese run desplegó a staging).
- **CI #153** (staging, `22119f35`, 2026-10-15) · 503 con `odoo.sql_db: bad query: SELECT "res_users"…` (columna
  inexistente). Arreglo del diagnóstico: `5a99f129` (guarda la causa de PostgreSQL; `esperar_salud.sh` muestra 1500
  caracteres). Desplegar de nuevo (CI #154) salió sano.
- **CI #158** (producción) · incidente 2. **Desplegar run 8** · incidente 1 (`IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE`).

### Flakes (fallas que no eran del código)

- **2026-12-13 · «Tests de Odoo se colgó» y no se había colgado (dos corridas canceladas por error).** Para un trabajo
  **en curso**, `gh api …/actions/jobs/<id>/logs` no da el registro vivo: da el último bloque publicado, que crece a
  saltos de unas 10 mil líneas (53 690 → 63 885 → …) con huecos de **hasta 32 minutos** entre bloque y bloque. La corrida
  49043340888 se canceló a las 02:07 UTC creyéndola parada desde las 01:34 («campaña 73 enviada a 2 contactos»), y su
  registro final muestra pruebas corriendo sin pausa hasta el segundo de la cancelación (iba ya por `dcasa_choferes`). El
  relevo repitió el error con la 49054708715 (parada «desde las 02:57» en `dcasa_envios.test_choferes`; el número de líneas
  era otra vez un borde de bloque). Regla: **el conteo de líneas del registro no sirve para detectar un cuelgue.** Se
  vigila el estado del trabajo (`conclusion`) y el tiempo total; solo con más de ~45 min sin bloque nuevo o con el trabajo
  pasando de 3 h se sospecha de verdad. «Tests de Odoo» de la ronda 2 tarda **más de 2 h** (la 49043340888 seguía
  corriendo a las 2 h 06 min).

- **Respaldo previo de staging con staging dormido** (otra vez el 2026-11-12, CI 340): antes de «rerun_failed_jobs»,
  despertar staging (`curl https://dcasa-staging.dcasapty.workers.dev/web/login` hasta que conteste 200). El digest de
  la imagen no cambia al repetir: sale igual en el paso «Resumen».

- **CI #162** (`b3e75807`) · La prueba «vinculado» del puente de WhatsApp leía el estado antes de que WebCrypto guardara
  la sesión; pasó al repetir. Arreglo: `ac76ef40` → `puente-wa/test/integracion.test.ts` (espera con sondeo).
- Pruebas que dependen del reloj: `c2fd4a9` (pasar_a_vendedora, fallaba solo un día después de las 17:00 UTC),
  `2c6e978e` y `b8b03c0` (arriba). Regla: congelar el reloj en toda prueba con fechas.
- **Local, 2026-10-17** · `dcasa_conversaciones` `TestContratoVisualJuan.test_03_capturas_de_referencia` (pantalla
  «conexiones» a 390 px) falla en esta máquina con 13.52 % de píxeles distintos **también en `3b678a6`** (sin cambios):
  es del entorno local (Chromium/fuentes), no del código. La de «hilo» a 390 px dio 2.02 % una vez y pasó en la
  siguiente corrida. Antes de culpar a un cambio, correrla en la base sin el cambio.
- 2026-10-18 · `test_en_vivo_es_honesto_y_al_reconectar_se_trae_lo_que_se_perdio` («sin conexión no debería aparecer
  solo») parecía «falla después de medianoche UTC» y no era la hora: era una carrera de la prueba. Al suscribirse por
  primera vez, el bus de Odoo repite los avisos de los últimos 50 s (`bus.bus._poll` con `last=0`), y las filas de
  `bus.bus` de los datos de ejemplo llevan la hora de inicio de la transacción de la CLASE: corrida sola (o entre las
  primeras de la clase) la pantalla recibía esos 7 avisos ~30 ms antes o después de `bus.stop()` y su refresco (350
  ms) caía después del POST; en la suite, casi nunca. Arreglo: `PanelUiCase.avisos_anteriores_ya_viejos()` (lo llama
  `navegador()`) envejece esas filas un día, y `test_al_abrir_la_pantalla_el_bus_no_repite_…` lo comprueba con el reloj
  congelado 5 s y 10 min después. Regla: una prueba con navegador que afirma que algo NO aparece no puede dejar avisos
  del bus de antes de abrir la página; y «pasó a una hora y falla a otra» con el mismo commit se repite 3–5 veces
  antes de culpar al reloj (aquí, sin el arreglo, falló 4 de 10 corridas seguidas entre 01:06 y 01:49 UTC).

---

- **CI #304 (2026-11-09), puente: «espera cada vez más entre intentos» con 4 llamadas en vez de 2.** No era un flake:
  el ayudante `vigilarAvanzando` adelanta el reloj falso 600 ms por vuelta mientras espera trabajo real, y en una
  máquina lenta da más vueltas, así que «30 s después» ya pasaba el minuto de espera. Se reproduce adelantando 15 000 ms
  por vuelta; la prueba ahora vigila con `{ congelarReloj: true }` (los temporizadores corren, `Date.now()` no se
  mueve). Regla: una prueba que mide una espera no puede depender de cuántas vueltas dé un ayudante.

## Trampas de Odoo 19 / Cloudflare / GitHub ya conocidas

### Esta máquina (sesiones de Claude)

- **`staging.dcasapty.com` no responde desde la sesión en la nube** (2026-12-08: 502 `connect_unreachable` del
  proxy) y la API de Cloudflare dio «Authentication error» en ambas cuentas. Para ver staging sano, leer el paso
  `esperar_salud.sh` del registro del job «Desplegar a staging» (trae la salud y los 600 s de vigilancia). Producción
  (`dcasapty.com`) sí responde.
- **El aviso «la base pesa … (basic ≈ 1 GB máx.)»** (`_texto_alerta_base`, umbral 0.7 GB) se escribió para el
  contenedor `basic`; producción tiene hoy 8 GB de disco. No es emergencia si no salta también el aviso de disco; lo
  que hay que mirar es qué creció (`dcasa.reporte_tamanos`).

- **La línea del premio de Socios no baja la compra por su valor de cara** (2026-11-17): rebaja la BASE sin
  impuesto y el ITBMS va encima (base + ITBMS = el valor del premio). Un premio de $10 baja la compra medida sin
  ITBMS en **$9.35**, no en $10. Medir las dos cosas por igual se equivoca por el impuesto: el aviso al socio dice
  una cifra que no es y el bloqueo salta en el borde equivocado. La cuenta vive en un solo sitio
  (`dcasa.canje._dcasa_impuestos_y_base`) justo para que quien crea la línea y quien pregunta «¿cuánto bajaría la
  compra?» no se separen. El mismo error al revés: el ahorro de la promoción de envío es una BASE y el valor del
  premio va con ITBMS, así que al compararlos hay que subir el ahorro con los impuestos de la línea del envío (hoy va
  sin ellos, pero `_dcasa_envio_lleva_itbms()` existe porque puede cambiar).

- **`_dcasa_promocion_sincronizar` solo quita, nunca repone** (2026-11-17): si la compra baja del mínimo, borra la
  línea de la promoción **y con ella los términos guardados**. Deshacer la bajada no la trae de vuelta, porque la
  promoción se ofrece al sumar el envío. Quien deshaga una bajada (p. ej. devolver un premio) tiene que llamar
  `_dcasa_promocion_volver_a_ofrecer()` a mano, o deja al cliente sin el descuento Y sin el beneficio. Y lo que eran
  términos ya prometidos de una promoción vencida o cambiada no vuelve nunca: se fue con la línea.

- **Una guarda de dinero puesta solo en el camino web deja el mostrador abierto** (2026-11-17, segunda vez que pasa):
  los premios entran por `_dcasa_usar_puntos_web` (carrito) y por el asistente «Cobrar premio» (mostrador), y el
  único punto común es `dcasa.canje._aplicar_en_venta`. La guarda del total negativo ya se había tenido que mover
  ahí por lo mismo. Regla: toda guarda de dinero sobre un premio va en `_aplicar_en_venta`; la del carrito se queda
  además, para avisar **antes** de reservar los puntos.

- **Diez «fallas» del QR de los documentos son una librería que falta en el entorno virtual, no código**
  (2026-11-17). En una batería local, `dcasa_invoice` (`TestQrDocumentos`, `TestNotaDeEntregaFacil`,
  `TestDocumentosIntactos`) y `dcasa_fe_pa` (`TestFlujoSimulado`) dieron 10 errores, todos con el mismo fondo:
  `ModuleNotFoundError: rlPyCairo` / `_rl_renderPM` desde `reportlab/graphics/renderPM.py`. Es el dibujo del QR.
  En el servidor de GitHub están y pasan (el job de la imagen Docker incluso comprueba que la factura en PDF sale con
  el diseño de D'CASA). O sea: antes de ponerse a arreglar, mirar si el error es un `ModuleNotFoundError`; si lo es,
  no es del cambio.

- **Una copia de trabajo de git (`git worktree`) NO trae el submódulo `vendor/odoo`** (2026-11-17): la batería muere
  al instante con `can't open file '.../solo/vendor/odoo/odoo-bin'`. No hay que clonar el submódulo otra vez: se
  corre con `ODOO_DIR=/home/user/D_Casa_new_word/vendor/odoo` apuntando al del repositorio principal, después de
  comprobar que el SHA del submódulo es el mismo en las dos ramas.

- **Para contar cuántas fotos se ven en un carrusel hay que pararlo primero** (2026-11-17): con 0,4 s entre fotos y
  1,8 s de fundido siempre hay dos a medio camino, así que la prueba daba «2 != 1» sin que nada estuviera roto. La
  receta: acortar el tiempo para provocar el cambio, luego alargarlo (`--vitrina-tiempo: 600s`), dejar terminar el
  fundido y recién ahí contar.

- **La primera foto del carrusel cambia a los 6,5 s de verdad, aunque la prueba acorte el tiempo después**
  (2026-11-17): el primer cambio ya quedó programado con el valor real antes de que la prueba toque
  `--vitrina-tiempo`, así que hay que esperar al menos ese tiempo (240 × 50 ms) o la prueba falla con «no cambió».
  Lo mismo al revés: la prueba de «movimiento reducido» solo prueba algo si espera MÁS de 6,5 s.

- **En el arnés del contrato visual las animaciones están congeladas: no se puede medir el zoom ahí** (2026-11-17).
  Ese arnés corre con `prefers-reduced-motion: reduce` e inyecta `*, *::before, *::after { animation: none
  !important; }`, así que medir `animationName` solo comprueba la congelación. El zoom se verifica en
  `TestCarruselPortada`, en un Chrome normal.

- **Las tres pruebas de `dcasa_guia` que «fallan en local» pasan si se instala `dcasa_nomina`** (2026-11-17). La
  tarea «planilla» de la Guía es de nómina: sin ese módulo, la búsqueda no la encuentra y tres pruebas fallan. No es
  una falla real ni hace falta saltarlas: basta sumar `dcasa_nomina` a la lista de módulos de `scripts/test.sh`. Con
  eso, la batería de la segunda entrega dio 3547 pruebas y 0 fallas.

- **El servidor de GitHub de la sesión vuelve solo cuando el proceso se reinicia** (2026-11-16): tras una hora de
  «invalid session» en todas las herramientas `mcp__github__*`, el reinicio del proceso de la sesión lo reconectó y
  volvió a funcionar. Mientras tanto, `git push` seguía sirviendo. O sea: no hay que rehacer ramas ni buscar atajos;
  se sigue trabajando y subiendo con git, y se reintenta cada tanto.

- **Las pruebas del navegador fallan por carrera cuando la máquina está cargada** (2026-11-16):
  `dcasa_brian_tienda:TestNotaDeVoz.test_el_tope_lo_recortado_y_los_errores_amables` falló en una batería de 1629
  pruebas («1 != 0»: el mensaje de la parte anterior llegó al Worker simulado DESPUÉS de contarlos) y pasó sola, 5 de
  5, en la misma máquina y el mismo código. Antes de dar por mala una prueba del navegador en una batería larga,
  correrla sola. La prueba cuenta lo que llegó al Worker justo después de un envío: si se vuelve a repetir, hay que
  esperar a que llegue en vez de contar enseguida.

- **El servidor de GitHub de la sesión puede morirse y no vuelve** (2026-11-16): justo después de que la dueña
  reconectara la cuenta de GitHub, todas las herramientas `mcp__github__*` empezaron a contestar «invalid session» y
  siguieron así el resto de la sesión (se reintentó una docena de veces en una hora). `git push` **sí** seguía
  funcionando (usa otro camino). Consecuencia: no se pueden lanzar los flujos de Actions, o sea **no se puede
  desplegar**, aunque todo esté probado. El `gh` de la máquina tampoco sirve de salida: su `GH_TOKEN` es inválido.
  Qué hacer: subir todo a las ramas con `git push` (eso no se pierde), dejar escrito en PRIORIDADES qué rama y qué
  commit hay que desplegar, y que la próxima sesión lance el CI. **No** borrar ni rehacer ramas por esto.
- **El repositorio se movió de `vivimahechagarcia05-spec` a `dcasapty`** (2026-11-16) y la dirección vieja redirige.
  El proxy de la sesión solo autoriza la **vieja**: si se pone la nueva en `git remote set-url`, el push falla con
  «not in this session's authorized repository set». Hay que dejar el remoto con la dirección vieja; git avisa del
  traslado y empuja igual al repositorio nuevo. `add_repo` del repositorio nuevo tampoco sirve: la sesión ya tiene uno
  con el mismo nombre y chocarían en la misma carpeta.
- **El submódulo `vendor/odoo` se baja con `--depth 1` apuntando a la rama equivocada** (2026-11-16): en un contenedor
  nuevo, `git submodule update --init --depth 1 vendor/odoo` trajo la punta de `20.0` en vez del commit fijado (Odoo
  19), y el árbol queda marcado con `+`. Se arregla pidiendo el commit exacto:
  `cd vendor/odoo && git fetch --depth 1 origin <sha> && git checkout <sha>`. Si antes se cortó un `fetch`, queda un
  `.git/modules/vendor/odoo/index.lock` que hay que borrar a mano.

- **No unir ramas en el árbol que está leyendo una corrida de pruebas larga** (2026-11-12): una corrida de
  `scripts/test.sh` sobre el árbol principal tomó el JavaScript nuevo a mitad de camino y dos pruebas de navegador
  fallaron sin culpa del código. Para la prueba final de un lote, `git worktree add --detach <copia> HEAD` y correr ahí
  (con `ODOO_DIR=/home/user/D_Casa_new_word/vendor/odoo`, porque la copia no trae el submódulo).
- **El límite de uso de 5 horas corta a todos los ayudantes a la vez** y el contenedor puede reiniciarse (PostgreSQL
  queda apagado): al volver, `service postgresql start` y retomar cada ayudante con un mensaje (su trabajo queda en su
  rama); no lanzar uno nuevo.
- **El disco se llena con bases de prueba** (2026-11-14): cada `scripts/test.sh` con un `DB_NAME` nuevo deja una base de
  ~250 MB y cada árbol de trabajo ~1 GB; tras dos días quedaban 600 MB libres. Al cerrar cada lote: `sudo -u postgres
  dropdb <base>` (y su `~/.local/share/Odoo/filestore/<base>`) de las que ya no corre nadie (mirar `ps aux | grep
  odoo-bin` antes) y `git worktree remove --force` de los árboles ya unidos.
- **Ayudantes en paralelo duplican migraciones** (2026-11-13): el del lote 2 de la web y el de los avisos escribieron
  cada uno su `migrations/19.0.1.5.0/post-migrate.py` en `dcasa_conversaciones` (conflicto add/add al unir; el del
  lote 2 además repetía el cambio de horario). Se quedó el de los avisos y lo del horario pasó a `post-horario.py`:
  Odoo corre **todos** los `post-*.py` de la carpeta de la versión. **Regla:** en el encargo de cada ayudante, decir qué
  módulo sube de versión y quién escribe su migración; al unir, `git diff --name-status` buscando `migrations/`.
- **Un informe externo (auditoría, otro bot, un amigo) se comprueba en producción antes de tocar nada** (2026-11-13): el
  informe «D'CASA contra Carbone» decía que la búsqueda y el carrito estaban rotos; en producción no lo estaban (lo que
  sí fallaba era otra cosa: la lupa escondida en el celular y los resultados con otro diseño). Guiones de comprobación
  con Playwright en la carpeta de trabajo de la sesión; se arregló solo lo verificado.
- **Topes por red: IPv4 entera, IPv6 por /64** (2026-11-13). En Panamá los celulares salen por CGNAT: con /24 un tope
  «por red» junta a cientos de personas de la misma operadora. Una IPv4 cuenta sola; una IPv6 cuenta por su /64 (lo que
  un hogar o un teléfono recibe entero, así cambiar de dirección dentro no salta el tope). La llave vive en un solo
  lugar: `dcasa_base/red.py` (`llave_ip`) en Odoo y `llaveDeIp` en el borde y en Juan, con sal del día si se guarda.
- **Un pase firmado no se ata a la red** (2026-11-13, Brian de la tienda): el navegador habla con dos dominios (Odoo y
  el Worker de Juan) y el teléfono puede salir por IPv4 a uno y por IPv6 al otro. Atar el pase a la red rompía el chat
  sin aviso. Se ata a la sesión (`sid`) y a la vida corta (30 min), y los topes por red los cuenta cada lado.

- **Lo que una auditoría por direcciones no ve (2026-11-11):** el recorrido de Playwright abre cada pantalla por su
  `/odoo/action-<id>` y la mide ya cargada. Así no vio tres fallas que la dueña sufría a diario en el iPhone: la
  pantalla en blanco mientras carga el Inicio, el menú del celular sin salida y el gesto de «atrás» dentro del chat.
  Una auditoría de uso tiene que **entrar por `/web/login` como una persona**, mirar lo que hay en pantalla **antes**
  de que lleguen los datos (retrasar un pedido con `page.route` y capturar), usar el menú con el dedo y probar
  `page.goBack()` dentro de las pantallas que cambian de vista sin cambiar de dirección. Guiones de ejemplo en el
  borrador de la sesión (`entrada/entrar.cjs`, `lento.cjs`, `menu.cjs`, `atras.cjs`); el formulario de entrada hay que
  buscarlo como `form.oe_login_form …` (la página trae también los buscadores del sitio).
- **Varios agentes a la vez, cada uno en su copia (2026-11-11):** un `git worktree add -b local/agente-x <carpeta>
  <commit>` por agente (sin `vendor/odoo`: se usa el del árbol principal con rutas absolutas en `--addons-path`), una
  base propia copiada con `createdb` + `pg_dump | psql` (los adjuntos van en la base: no hay carpeta de archivos que
  copiar) y dos puertos propios (servidor y pruebas). Sin push desde las copias: el árbol principal une sus ramas
  locales. Dos avisos: (1) el *stop hook* confirma y sube lo que haya sin confirmar en el árbol principal cada vez que
  termina un turno, también lo que un agente dejó a medias allí («avance guardado»); (2) si el límite de uso de la
  cuenta (cinco horas) los corta, su trabajo queda guardado y se reanudan con `SendMessage` al mismo agente cuando se
  levanta; si de paso se reinició el contenedor, PostgreSQL queda apagado (`service postgresql start`) y hay que volver
  a levantar cada servidor.
- **La base de capturas no es una base limpia:** tiene conversaciones y ajustes de ejemplo, así que las pruebas del
  chat que cuentan «exactamente tres conversaciones» o suponen el reparto apagado fallan allí y pasan en el CI. Para
  correr esas clases en local, vaciar `dcasa_mensaje` y `dcasa_conversacion` **en la copia propia** (nunca en la de
  capturas que usan las demás) o escribir las pruebas nuevas con `>= 3`.
- **Auditoría con Playwright (2026-11-11), para repetirla:** se entra por `/web/session/authenticate`, se abre cada
  acción del menú con `/odoo/action-<id>` y se mide en la página (ancho del documento, zonas con scroll de costado,
  textos cortados, botones de menos de 32 px, letra de menos de 11 px). Tres engaños de la medida: (1) el puntero de
  Playwright nace en 0,0 y abre la barra lateral automática: moverlo antes de capturar; (2) los textos «solo para
  lectores de pantalla» (`o_dcj_solo_lector`, `visually-hidden`) salen como cortados y de letra chica: no lo son;
  (3) los asistentes que abren una ventana (`target = new`) no tienen `.o_action` y la espera vence: no es un error.
  Con varios recorridos a la vez y el mismo usuario, el servidor anota `could not serialize access` (la presencia de
  Conversaciones): es de la prueba, no del sistema.
- **Un cambio de JS o SCSS no se ve en un `odoo-bin` ya arrancado** (sin `--dev`): la lista de archivos del paquete
  queda en caché. Reiniciarlo. Un cambio de XML de datos (una vista) necesita `-u <módulo>`.
- **Sin espacio para una base limpia:** las pruebas de navegador se pueden correr sobre una base ya instalada con
  `-d <base> -u <módulo> --test-enable --test-tags=/<módulo>:<Clase> --stop-after-init` (se deshacen al terminar),
  con el servidor de capturas apagado mientras tanto. No reemplaza al CI: una base usada trae datos que una limpia no.
- **Borrar worktrees viejos o bases locales lo niega el clasificador** («destrucción local irreversible») si la dueña
  no lo pidió: se le pregunta. Liberan sin preguntar `npm cache clean --force` y `pip cache purge`.
- **El worktree de un agente (`isolation: worktree`) nace de `main` (la rama por defecto de origin), no de la rama de
  la sesión** (2026-11-06: los dos agentes salieron de `700c34a` aunque la rama tenía 10 commits más sin unir). Al unir
  su rama hay conflictos en lo que la sesión cambió mientras tanto (docs) y sus pruebas no vieron el resto de la rama.
  Decirle al agente que haga `git merge <rama>` al empezar, o esperar los conflictos y dejar que el CI pruebe la unión.
- **El proxy bloquea `git push --delete` de otra rama** (2026-11-06). Para borrar una rama ya unida: la dueña, en GitHub
  › Branches › el ícono de la papelera.
- **`npm audit fix --omit=dev` poda las `devDependencies` de `node_modules`** (vitest, wrangler, tsc desaparecen y las
  pruebas no corren): después, `npm ci`.
- **`pkill -n -f <patrón>` mata el proceso MÁS NUEVO** que calza, que puede ser el vigilante que se acaba de lanzar en
  segundo plano y no el viejo. Matar por PID.
- `$!` después de `nohup cd … && python3 odoo-bin … &` es el PID de la subshell, no el de Odoo: al «matarlo» Odoo sigue
  vivo en el puerto y el siguiente arranque falla con «Address already in use» (y las capturas salen con el código
  viejo). Arrancar con un script que haga `exec python3 odoo-bin …` o matar por el PID real (`ps -eo pid,args | grep
  <puerto>`) (2026-10-17).
- `pkill -f "<patrón>"` mata también la propia shell si el patrón aparece en el comando (sale con código 144 y se
  pierden las tareas en segundo plano de esa llamada). Matar por PID (`ps -eo pid,args | grep odoo-bin`).
- Las pruebas de navegador de Odoo se saltan en local («Chrome executable not found»). Para correrlas: un enlace
  `chromium` → `/opt/pw-browsers/chromium-1194/chrome-linux/chrome` en una carpeta del `PATH` del comando.
- Un `scripts/test.sh` que arrancó antes de editar el código prueba una mezcla (Python viejo, plantillas nuevas): si se
  edita durante la corrida, se vuelve a correr.
- **Disco compartido:** los worktrees viejos (`.claude/worktrees/agent-*`, `/home/user/wt-*`) y las bases de prueba
  llenan el disco (llegó al 97 % y cortó corridas de agentes con «No space left on device»). Antes de lanzar varios
  agentes: `df -h /`, quitar worktrees limpios (`git worktree remove`; las ramas quedan) y borrar bases
  (`PGPASSWORD=odoo dropdb -h localhost -U odoo <base>`).
- **PostgreSQL local puede quedar apagado** tras una pausa larga de la sesión: `service postgresql start`.
- **Varios agentes a la vez** comparten 4 CPU y el límite de uso de la sesión: si el límite corta a los agentes, su
  trabajo queda SIN commit en sus worktrees; se retoma con un agente nuevo que continúe ese worktree (no se borra).
- **Un 429 de R2** en el respaldo previo frena «Desplegar» sin tocar producción: volver a lanzarlo. Le pasó también
  al staging del CI #256 (2026-11-05): Desplegar 44 a staging con el mismo digest salió sano.
- **No subir la rama entre el CI y el *squash* del PR:** el PR toma la punta de la rama, y lo nuevo (sin probar) se
  colaría a `main`. Mientras tanto se hace commit local; o, si los tests del CI ya están verdes, se une el PR (con
  `expectedHeadSha` = el commit probado) antes de que termine staging: unirlo no despliega nada, y producción sigue
  esperando a que staging quede sano (2026-11-05, PR #74).
- **`main` se une por *squash*:** al traer `main` a una rama que ya tiene ese mismo árbol (p. ej. la integración que
  se acaba de subir), `git merge` normal choca en decenas de archivos falsos; `git merge -s ours origin/main` lo deja
  en la historia sin tocar nada (comprobar antes que el árbol de `main` es igual al de un commit de la rama) (2026-10-23).
- **Monitor y las esperas largas:** un Monitor que vence a los 30 min mata su comando (se perdió así una corrida de
  pruebas). Las corridas largas van con `nohup` o `run_in_background` y se espera su archivo de resultado.
- **Medir velocidad en local:** base con todos los módulos (`-i` con la lista del `Makefile`, ~10 min: carga el
  catálogo real) + ventas, facturas y cobros creados con `odoo-bin shell` (superusuario: con un usuario normal la venta
  exige celular y correo), y cronometrar con `time.perf_counter`, `time.process_time` y `env.cr.sql_log_count`.
  Comparar con el código viejo poniendo el archivo de `git show <commit>:<ruta>` y restaurándolo. Una base con datos
  extra hace fallar pruebas de navegador que dependen de la base limpia (p. ej. el Escáner): confirmar en CI.
- **El gancho de parada** exige que la rama no tenga cambios sin commit ni commits sin subir. Si hay trabajo que aún
  no debe ir en la rama (sin aprobar, o la rama está en CI para una subida), se guarda en una rama local
  (`git checkout -b algo-local`) y en un parche (`git format-patch -1 -o <scratchpad>/parches/`), y la rama designada
  queda limpia. Cuando toca, se trae con `cherry-pick`.
- **PDF con estilos en local:** `_render_qweb_pdf` sin servidor sale sin CSS. Levantar Odoo con `--http-port` y poner
  `report.url=http://127.0.0.1:<puerto>` (parámetro del sistema) antes de imprimir.
- **Staging puede tardar ~27 min en quedar sano** después de un despliegue (restaurar desde R2 + actualizar módulos):
  la espera del flujo aguanta 20 min de arranque + 10 de vigilancia; no cancelar antes.
- El registro completo de un job de Actions no se baja desde aquí (la dirección del blob da 403 en el proxy): usar
  `get_job_logs` del MCP de GitHub con `tail_lines` (unas 330 líneas alcanzan para ver las pruebas antes del log del
  PostgreSQL de servicio).

- **Contenedor nuevo, sin Odoo ni dependencias (2026-11-02):** `vendor/odoo` puede venir sin bajar (`git submodule
  status` empieza con `-`): `git submodule update --init --depth 1 vendor/odoo` (unos minutos). Las dependencias van en
  un venv del scratchpad **con `python3.12`** (el del CI; con el `python3` de la máquina, 3.13, `rl-renderPM` no compila y
  `make setup` falla, 2026-11-15), con `psycopg2-binary` y sin `python-ldap` (no compilan sin las librerías del sistema):
  `grep -v -i "^psycopg2\|^python-ldap" vendor/odoo/requirements.txt > req.txt`. El rol `odoo` de PostgreSQL hay que
  crearlo (`CREATE ROLE odoo LOGIN SUPERUSER PASSWORD 'odoo'`) y Chromium está en `/opt/pw-browsers/chromium` (enlace
  `chromium` en el `bin` del venv para las pruebas de navegador). Correr con `PATH=<venv>/bin:$PATH PYTHON=<venv>/bin/python`.
- **Referencias del contrato visual (`dcasa_conversaciones/tests/referencia/panel-*.webp`): nunca se regeneran en
  esta máquina** (2026-11-03). Chromium y las fuentes de aquí pintan distinto (la de «conexiones» a 390 px sale 13.7 %
  distinta sin cambiar código); el CI compara con 6 % de tolerancia y en local con 1.5 %. Se regeneraron una vez y hubo
  que devolver las de siempre; con las viejas el CI pasó. Desde el PR #69 (`[skip ci]`, «sin leer» pasó a «espera» y
  «Esperan respuesta») la de «lista» a 390 px quedó vieja de verdad (7.7 % local, 2026-11-06): hay que regenerarla
  donde pinta como el CI.
- **`odoo.__WOWL_DEBUG__.root` en el sitio público no está listo cuando `body[is-ready]`** (2026-11-06): en
  `public_root.js` el `is-ready` puede llegar antes de que `app.mount` termine y se asigne `__WOWL_DEBUG__`. Una
  prueba de navegador que use el `root` espera las dos cosas; si no, falla a veces en corridas largas («Cannot read
  properties of undefined (reading 'root')», `test_cabecera_con_la_pagina_abierta_desplazada`).
- **Juan y las fotos del chat:** el Worker `dcasa-juan` necesita la variable de texto `URL_PUBLICA` (su propia
  dirección `https://dcasa-juan.dcasapty.workers.dev`, sin `/` final) para que Odoo pueda bajar las fotos, notas de voz y
  stickers; sin ella salía «No se pudo traer 1 archivo». `/salud` de Juan la marca como problema desde el PR #68.
- **SCSS de Odoo (libsass) no acepta `min()`/`max()` de CSS con unidades mezcladas** (`min(100%, 300px)` → «Incompatible
  units: 'px' and '%'»): el bundle del backend entero sale con un error y TODAS las pantallas quedan sin estilo (falla
  `test_bundle_backend_con_la_marca` y, detrás, las pruebas con navegador). Escribirlo como cadena (`#{"min(100%, 300px)"}`,
  como ya hace `panel.scss`) o evitarlo (2026-11-03).
- **El servidor de capturas guarda los estilos compilados:** después de cambiar un `.scss`, reiniciar `servidor.sh` antes
  de repetir las capturas (si no, salen con el estilo viejo).
- **Un *override* nuevo de un método público de Odoo** (`crm.team.action_your_pipeline`) también va a `LISTA_BLANCA`
  (`test_superficie_rpc.py`), como `create`/`action_draft` en la tanda anterior.
- **«Conéctate a Cloudflare y mira las cifras»:** las cifras de Odoo (ventas, inventario) viven en el PostgreSQL del
  contenedor; ningún conector de Cloudflare las lee. Se responden con una pantalla o con Brian, no desde aquí.
- **Varios agentes a la vez, puertos y Chrome (2026-11-06, «Brian al día»):** antes de levantar Odoo o correr
  `scripts/test.sh`, mirar qué puertos usan los otros (`ps -eo args | grep -o "http-port=[0-9]*"`): el 8194 lo tenía
  otro agente y la corrida murió con «Address already in use» después de instalar. El enlace `chromium` viejo del
  scratchpad apuntaba a `chromium-1194`, que ya no existe: usar `/opt/pw-browsers/chromium` (enlace a la versión de
  hoy). Un agente aislado en su worktree no puede correr comandos compuestos con `cd …&&`, heredocs seguidos de otro
  comando ni `nohup` con variables: se escribe un script en el scratchpad y se corre con su ruta completa.
- **Medir si algo «tapa» otra cosa en el navegador:** `getBoundingClientRect` no recorta lo que queda escondido por un
  contenedor con scroll; hay que intersecarlo con el rectángulo de cada padre con `overflow` distinto de `visible`
  (si no, un enlace oculto debajo del borde de la ficha «choca» con el botón de Brian). `test_boton_no_tapa.py` lo hace.
- **Una herramienta de Brian que toma candados va en su propia transacción** (revisión adversarial, 2026-11-06): el
  turno de Brian es UNA transacción de hasta 150 s con llamadas a la IA; lo que una herramienta bloquee ahí (el
  `pg_try_advisory_xact_lock` de Sofía, las filas de sus propuestas) queda tomado todo ese tiempo y la pantalla falla.
  Se usa `with self.env.registry.cursor() as cr:` (+ `SET LOCAL lock_timeout`) y se cuenta lo que hizo DENTRO de ese
  cursor: Odoo usa REPEATABLE READ y la transacción del turno no ve lo que otra confirmó después. En las pruebas, un
  savepoint (`modules.module.current_test`). Ver `revisar_con_sofia`.
- **`dcasa_conversaciones` entero tarda ~11 min en esta máquina** (1.253 pruebas con las de navegador, 2026-11-07): pasa el
  límite de 10 min de una llamada y la corrida se fue a segundo plano. Se corre en dos mitades por clase (las etiquetas
  `/dcasa_conversaciones:Clase,…` de un script que reparte las clases; ~5 min cada una), después de instalar en una base
  nueva con `-i … --stop-after-init` (~3 min). En un worktree sin `vendor/odoo`, se usa el Odoo de la copia principal
  (`/home/user/D_Casa_new_word/vendor/odoo/odoo-bin` con `--addons-path=<ese>/addons,<ese>/odoo/addons,<worktree>/addons`).
  `scripts/integracion_juan.sh` ya lo busca solo (39 de 40 en ~4 min).
- **Al cambiar el seguimiento en Odoo, mirar `juan/test/integracion/seguimiento.ts`:** la prueba de integración real
  esperaba el comportamiento viejo («descartado» → `seguimientos_enviados >= 1`), que era justo el hueco del issue #25. Las
  pruebas de Odoo pasaban y la integración del CI habría fallado.
- **Con `-u`, Odoo solo corre las pruebas post_install de los módulos actualizados** (`registry.updated_modules`):
  `TestSuperficieRpc` (de `dcasa_base`) no corre con `-u dcasa_conversaciones`. Se corre aparte, sin `-u`
  (`-d <base> --test-enable --test-tags=/dcasa_base:TestSuperficieRpc --stop-after-init`), que mira todos los instalados.
- **Un atraso se mide desde que se decidió la hora, no desde la hora que dio la cuenta** (revisión adversarial de #25): el
  seguimiento se calcula desde el último mensaje, así que uno programado tarde («Crear oportunidad» al día siguiente) ya nace
  «vencido» y se saltaba con una nota de caída. Se guarda `seguimiento_programado_en`; recalcular la MISMA hora lo conserva
  (si no, cualquier recálculo al volver de una caída, como un cambio de etapa, borraba el atraso), y el siguiente que se
  programa al saltar uno hereda el atraso (si no, salía en la misma vuelta del cron).
- **Recordar un rechazo como si fuera la respuesta frena la corrección** (revisión adversarial de #24): el «una vez por
  turno» de las escrituras recordaba también un 422 («Faltan datos: motivo») y la llamada corregida recibía el mismo rechazo.
  De lo que solo puede pasar una vez (`pasar_a_vendedora`) se recuerda solo lo que salió bien.
- **Reservar espacio solo mientras algo se ve:** `body:has(.o_brian_lanzador:not(.o_brian_oculto)) …` dentro de
  `media-breakpoint-up(lg)` (libsass lo acepta; `:is()` no se probó y se evitó con un `@each`). Así el hueco para el
  botón flotante no aparece en el celular (donde Brian va arriba) ni con el panel abierto.

- **Un agente aislado en su worktree prueba «en rojo» sin tocar su rama** (2026-11-07, citas y palomitas): `git archive
  HEAD juan | tar -x -C <scratchpad>/rojo` (o `addons`), se copian encima solo las pruebas nuevas y se corren ahí
  (`node_modules` por enlace; para Odoo, otra base). Así se ve el rojo del código de antes sin `git stash` (compartido
  entre worktrees) ni commits de ida y vuelta. Los comandos con `cd … &&`, heredocs o `bash -c` largos los rechaza el
  aislamiento: van en un script del scratchpad.
- **El contrato visual (`AUDITAR` de `test_panel_visual.py`) no audita lo transparente** (2026-11-07): un botón con
  `opacity: 0` que aparece al pasar el mouse («Responder») salía con «contraste 1.00:1». Ahora `visible()` exige opacidad
  mayor que 0. Y un emoji dentro de una pastilla blanca en la burbuja azul hereda `color: #fff`: hay que darle color de
  texto aunque el emoji se pinte solo.
- **Un botón invisible (`opacity: 0`) y con `position: absolute` igual ocupa lugar para el desplazamiento** (revisión de
  las citas, 2026-11-07): «Responder», puesto al lado de la burbuja del cliente, corría de lado el hilo a 768 px con la
  lista completa (chat de 467 px), aunque no se viera. La prueba mide `scrollWidth - clientWidth` del hilo a varios anchos
  (`test_responder_no_corre_el_hilo_de_lado…`). Ojo: por debajo de 1250 px con la ficha abierta la lista se reduce sola,
  así que «1024 con la ficha» deja el chat en ~560 px, no en ~400. `display: none` no sirve si el botón se alcanza con Tab.
- **Las referencias visuales que ya fallan en esta máquina** se repiten iguales: «conexiones» a 390 px 13.73 % y «lista»
  a 390 px 7.68 % sin tocar esas pantallas (2026-11-07). Si sale otra cifra en otra pantalla, sí es del cambio.

### Odoo 19

- **Cinco trampas de precios que salieron con la campaña del sitio (2026-11-15/16, `website_dcasa/models/campana.py`):**
  - Si la opción «Tarifas» (`product.group_product_pricelist`) está apagada, `request.pricelist` llega vacío y la
    página muestra el precio de lista, pero el carrito sí usa la tarifa del contacto: precio en pantalla y en el
    carrito distintos. Además, si el sitio no ofrece ninguna tarifa *selectable*, pasa lo mismo.
    `_dcasa_tarifa_del_sitio` deja la tarifa pública ofrecida; la campaña no crea reglas con la opción apagada, y
    las pruebas la encienden en su `setUp`.
  - Una regla de precio fijo aplana las variantes (la king y la queen quedan al mismo precio). La rebaja va como
    fórmula sobre `list_price` con `price_surcharge` negativo; el tachado sale de `_show_discount_on_shop`.
  - `ir.config_parameter.get_param` devuelve el valor por defecto tanto si la clave no existe como si vale `''`:
    para distinguir «primera vez» de «vacío» hay que leer el registro.
  - Los carritos web en borrador calculan con `now()` (`_get_order_date` de website_sale), pero los pedidos que no
    son web usan `date_order`: quien pueda escribir `date_order` puede traer un precio de campaña vencido. Se bloquea
    para quien no cambia precios.
  - Las reglas se ordenan por `applied_on`, `min_quantity` desc, `categ_id` desc e `id` desc: una regla nueva de la
    campaña le gana a una vieja del mismo nivel. Por eso no se crea si la tarifa ya trae su propia regla activa para
    el producto.
- **Pruebas que dependen de la hora:** `freezegun` está en el venv y en el CI (`with freeze_time(...)`), y la campaña se
  programa con `ir.cron._trigger(at=...)` en el inicio y el fin exactos además del cron horario.

- **Cuatro trampas de la página que encontró Brian de la tienda (2026-11-13; detalle en BRIAN_TIENDA.md):**
  - El tema del sitio pone `height: auto !important` a las `<section>` en el celular: el chat quedaba de 640 px con el
    campo de escribir fuera de la pantalla. Lo flotante va en un `<div role="dialog">`, no en un `<section>`.
  - El minificador de JavaScript de Odoo se come los espacios del borde de una plantilla de texto (`` `…` ``) metida
    dentro de otra («abramos(atendemos»). Esos textos se arman con `+`; una prueba (`test_ajustes.py` de
    `dcasa_brian_tienda`) lo revisa.
  - `website.page` guarda la portada y las páginas una hora para los visitantes: un cambio del horario de Juan tarda
    hasta una hora (más lo que guarde el borde) en verse en la página. Lo que tiene que verse al momento sale por JS
    (el pase) o limpia esa memoria (`set_param`).
  - Las pruebas que comparan el `/config` de Juan llave por llave fallaron en el CI (con todo instalado) cuando
    `dcasa_brian_tienda` agregó `brian_tienda`. Arreglo: la prueba saca esa llave antes de comparar
    (`datos.pop('brian_tienda', None)`). **Regla:** el módulo que agrega una llave a `/config` corre las pruebas de
    `dcasa_conversaciones` con él instalado.
- **No meter un `t-call` suelto por `xpath` dentro de la caja de búsqueda de Odoo** (2026-11-13, «Busca con una foto»):
  con el editor del sitio abierto (quien puede editar el sitio), Odoo dejaba sus marcas de edición en el `t-call` y toda
  página con la cabecera daba error 500; el visitante no lo veía. Arreglo: la plantilla vacía
  `website_dcasa.buscador_botones_extra` dentro de un `<span class="o_dcasa_buscador_extra">` (`display: contents`),
  que se hereda con `position="inside"` (CATALOGO.md). **Regla:** toda plantilla que toque la cabecera se prueba
  también abriendo la página como administrador con el editor.
- **En el CI, el trabajo «Tests de Odoo» no tiene `websocket-client`** (2026-11-14, CI 351): Odoo salta los subtests de
  navegador («websocket-client module is not installed»), pero una aserción escrita después de los subtests corre
  igual y falla (`0 != 2`). Las pruebas de navegador se saltan enteras al principio cuando no hay navegador, o cuentan
  dentro de cada subtest. En local sí está instalado: el fallo solo se ve en el CI.
- **Dos módulos que heredan la misma ruta pisan en orden alfabético** (2026-11-14, CI 354): `dcasa_buscar_foto` y
  `dcasa_brian_tienda` ponen cada uno la fecha de `/privacidad`; Odoo carga los independientes por nombre y el último
  gana, así que la foto (13 nov) tapaba a Brian (14 nov). Regla: quien cambia un valor compartido compara y solo lo
  sube (la fecha más nueva gana), y las pruebas aceptan «esta o una más nueva».
- **Un xpath que busca un atributo que otra herencia cambia rompe el guardado con el editor** (2026-11-14):
  `pie_mi_cuenta` buscaba `//a[@href='/my']` y cambiaba el enlace a `/mi-cuenta`. Al guardar el pie con el
  constructor, la copia del sitio ya trae `/mi-cuenta` y la herencia no encuentra su ancla: error de validación. Se vio
  solo con todos los módulos instalados (en local con dos módulos pasaba). Regla: el xpath acepta el valor de antes y
  el de después (`@href='/my' or @href='/mi-cuenta'`), y las pruebas de editor se corren con la lista completa de
  `Makefile`.
- **Pruebas que dependen de la hora** (2026-11-13): con la regla «de noche nadie recibe clientes» encendida de fábrica,
  las pruebas viejas del reparto y de la API dependían del reloj del CI. `tests/common.py` de `dcasa_conversaciones`
  la apaga (`reparto_nadie_de_noche = False`) y las pruebas de esa regla la encienden con el reloj quieto
  (`test_avisos_noche.py`). **Regla:** todo interruptor nuevo que dependa de la hora va apagado en el `common` de las
  pruebas.
- **Modo oscuro del panel (2026-11-12), cómo está hecho y la regla para lo nuevo:**
  - **Odoo Community trae el andamio y no la paleta.** El paquete `web.assets_web_dark` (= el claro + los
    `*.dark.scss`) y la plantilla que lo elige existen; `ir.http.color_scheme()` contesta siempre «light» y la paleta
    oscura es de Enterprise. D'CASA hereda `color_scheme()` en `dcasa_interfaz/models/ir_http.py`: «dark» solo con la
    galleta exacta `color_scheme=dark`. Lleva `@api.private` (si no, `TestSuperficieRpc` lo cuenta como método público
    nuevo). El interruptor (`js/modo_oscuro.js`, en `user_menuitems`) pone la galleta y recarga: el servidor entrega
    otra hoja, no se cambia en caliente. Las gráficas de Odoo leen la misma galleta.
  - **Todo lo oscuro vive en `dcasa_interfaz/static/src/oscuro/`** (también lo de Conversaciones, Brian, Sofía…), fuera
    del alcance de los comodines `static/src/scss/*.scss` de los manifiestos: así la hoja clara no cambia ni un byte
    (comprobado comparando el CSS compilado). Se nombra solo en `web.assets_web_dark` y en
    `web.assets_backend_lazy_dark` (sin esta, las gráficas y las tablas dinámicas salen claras).
  - **Orden de la paleta:** `primary_variables.dark.scss` va DESPUÉS de la de `dcasa_base` (para pisarla) y ANTES de
    la de Odoo (que es `!default`). `bs_functions.dark.scss` invierte `tint-color`/`shade-color` de Bootstrap (sin
    eso los avisos salen pastel). El velo y las sombras de las ventanas llevan negro de verdad (con la paleta
    invertida quedaban lechosos).
  - **La trampa de `--dc-blanco` y del azul:** en claro `--dc-blanco` es fondo Y letra sobre azul, y los `--dc-azul-*`
    son tinta Y relleno. En oscuro los azules quedan como tinta (celeste) y cada relleno propio pasa, por selector, a
    `--dc-relleno` (#3A63CF) con `--dc-en-relleno` (blanco); las cabezas marino, a `--dc-cabeza`. **Regla: una pieza
    nueva con relleno azul (o amarillo grande) lleva su renglón en `oscuro/`.** `test_los_rellenos_propios_se_leen_de_noche`
    falla si falta y dice dónde ponerlo. Lo que solo usa los `--dc-*` de superficie, línea y tinta sale bien solo (el
    armazón del Inicio, el menú del celular, la caja del chat y «Más datos» no necesitaron nada).
  - **Control de contraste para repetirlo:** `oscuro_d/contraste.cjs` del borrador de la sesión (copia mejorada del
    de la auditoría): recorre las pantallas en claro y en oscuro y resta. Engaño conocido: a un botón deshabilitado le
    aplica la opacidad solo a la letra y da menos contraste del real.
  - **Regla del dueño (2026-12-20): de noche, el gris de Odoo en TODO; el azul y el amarillo, solo de acento.** «El azul
    oscuro lo detesto, es el gris, de forma nativa… que todo tenga una misma estética». Ninguna pantalla propia lleva
    fondo ni panel azul marino de noche: superficies con los grises de `oscuro/tokens.dark.scss` (`--dc-niebla` #1F2226
    fondo, `--dc-blanco` #2A2E33 tarjetas, `--dc-nieve`, `--dc-perla`), los mismos que el CRM y las listas. El azul
    #1340B1 / `--dc-relleno` y el amarillo quedan para botones, pastillas, números (el amarillo, sobre el azul de la
    marca, nunca sobre gris). Las familias con paleta propia que no pueden depender de `dcasa_interfaz` (`--za-*` de la
    Zona, `--ag-*` de Agentes) copian esos valores tal cual; `test_la_noche_es_el_gris_de_odoo_no_azul_marino` (Agentes y
    Resultados) compara con `tokens.dark.scss` y exige saturación < 15 %. Una vista partida (lista + panel) lleva UN
    fondo: `$o-view-background-color` en la hoja normal sirve de día y de noche, porque el paquete oscuro la recompila
    con la paleta de noche. Barrido para repetirlo: recorrer los elementos de cada pantalla con la galleta
    `color_scheme=dark` y marcar los fondos con `max(r,g,b) < 0x60` y `b − r ≥ 0x10` (el #343C4B de «lo elegido», el
    mismo de Odoo, es el único que debe quedar).
- **El celular al entrar y al navegar (2026-11-11), cómo funciona por dentro:**
  - **Una acción de cliente que espera datos en `onWillStart` deja la pantalla en blanco mientras tanto.** Odoo no
    monta nada hasta que esa promesa se cumple: se ve la barra de arriba y el área de trabajo vacía. En una pantalla de
    entrada (el Inicio) eso parece «no abrió». Pintar primero un armazón y pedir los datos sin esperar
    (`this.cargar()` en `setup`, plantilla con `t-if="!state.datos"`). El armazón del Inicio usa otra clase raíz
    (`.o_dcasa_arranque`): `.o_dcasa_inicio` sigue queriendo decir «ya están las cifras» y de eso dependen las pruebas.
  - **`.o_action_manager:empty::before`** sirve para avisar «Cargando…» mientras Odoo trae la primera pantalla: el nodo
    de texto vacío que deja OWL no cuenta para `:empty`.
  - **El menú del celular de Odoo** (`web.NavBar.AppsMenu.Sidebar`, solo por debajo de 768 px) tiene dos caras
    (`state.isAllAppsMenuOpened`): las secciones de la app abierta y, con el botón «All Apps», la lista de apps. Con
    una app sin secciones la primera cara sale vacía. D'CASA reemplaza lo de adentro del cajón por
    `DcasaMenuCelular` (hereda de `DcasaBarraLateral`; se registra con `NavBar.components = {...}`) y conserva el
    armazón de Odoo (deslizar, fondo que cierra, la «X»). Entre 768 y 991 px sigue el menú de Odoo de íconos arriba; la
    barra lateral propia empieza en 992 px.
  - **«Atrás» dentro de una pantalla que cambia de vista sin cambiar de dirección:** poner un paso con
    `history.pushState({...history.state, dcasaPaso: n}, "")` por cada cosa abierta y escuchar `popstate`. Odoo
    (`web/core/browser/router.js`) también lo escucha y recarga la acción entera salvo que `router.skipLoad` esté
    encendido; lo apaga solo después de cada `popstate`, así que hay que reponerlo mientras queden pasos propios (y
    apagarlo al desmontar). Si lo de arriba se cierra con su botón en pantalla, quitar su paso con `history.go(-n)`
    (ese `popstate` es propio: no cierra nada más). Ver `dcasa_conversaciones/static/src/js/atras.js`.
  - **En las pruebas de navegador, un rechazo de promesa sin atrapar hace fallar la prueba aunque Odoo lo «maneje»**
    (el aviso de «se perdió la conexión» llega tarde para Chrome). Por eso el Inicio atrapa él mismo
    `ConnectionLostError` y solo deja seguir las fallas del servidor.
  - **Para simular en una prueba que el servidor tarda o no contesta:** envolver `XMLHttpRequest.prototype.open/send`
    en la página y retener (o despachar `error` en) el pedido que interesa; `rpc` de Odoo usa `XMLHttpRequest`.
- **Auditoría visual del panel (2026-11-11), lo aprendido de la interfaz:**
  - **Fechas de solo números: nunca con el formato de «es-PA».** `Intl.DateTimeFormat("es-PA", {day: "2-digit",
    month: "2-digit", …})` y `toLocaleDateString("es-PA", …)` dan **mes/día/año** («11/04/26» para el 4 de noviembre),
    mientras Odoo y el resto del panel escriben día/mes. Estaba en la lista de Conversaciones y en las conversaciones
    anteriores de Brian (auditoría del 2026-11-11). Las fechas cortas se arman a mano (día/mes/año) o con mes en
    letras («4 nov», que sí sale bien). `test_panel_interfaz.py` recorre el JS de todos los módulos y falla si alguno
    vuelve a combinar «es-PA» con `month: "2-digit"` o `"numeric"`. Los `<input type="date">` nativos siguen el idioma
    del navegador y no se pueden forzar.
  - **La lista de páginas del sitio (Sitio web › Páginas) no abre sin el grupo de editor.** En Odoo 19 pide los ids con
    `website.get_website_page_ids` (exige `website.group_website_restricted_editor`) y lee campos de `ir.ui.view`. Darle
    a Gerencia el ACL de `website.page` no alcanza: sale «Acceso denegado». Mientras la dueña no decida darle lectura
    de plantillas, el menú va con los del constructor (oculto).
  - **El buscador de Odoo (Ctrl K) abre en «comandos», no en pantallas.** Para que escribir «facturas» encuentre la
    pantalla hay que abrirlo con `command.openMainPalette({ searchValue: "/" })`. El atajo de teclado Ctrl+K sigue
    siendo el de Odoo (modo comandos).
  - **Botones propios sin `.btn`: poner `border: 0`.** Bootstrap no le quita el marco a un `<button>` pelado: los
    periodos del Inicio salían con el marco gris del navegador.
  - **Barra de estado de los formularios en el celular:** Odoo deja un botón y un desplegable de tres puntos
    (`.o_statusbar_buttons`, con `flex-wrap`) y el estado a la derecha (`.o_field_statusbar`), que se encoge aunque su
    botón no: se montaba sobre el botón de al lado. Arreglo en `global.scss`: la barra envuelve, los botones no.
  - **El `<body>` de D'CASA es una rejilla y eso rompía una medida de Odoo.** `computeOptimalDateWidths`
    (`web/views/list/column_width_hook.js`) cuelga del `<body>` un bloque invisible con fechas de muestra y mide sus
    `span`. En la rejilla (barra lateral + contenido) el bloque caía en la columna de la barra angosta (68 px), el
    texto se partía en renglones y medía ~58 px: todas las columnas de fecha con hora quedaban en 75 px («11 nov,…»),
    en cualquier ancho de pantalla, con la barra en modo automático. Regla: lo que no es hijo conocido de la rejilla
    ocupa `grid-column: 1 / -1`. Si algo más se mide colgándolo del `<body>`, ya queda cubierto.
  - **Las listas usan sus propios campos de fecha: `list.date` y `list.datetime`** (`list_datetime_field.js`), no
    `date`/`datetime`. `getFieldFromRegistry` busca primero `<vista>.<widget o tipo>`. Registrar una copia de
    `datetime` con otro `listViewWidth` no cambia nada en las listas.
  - **`listViewWidth` puede devolver `[mínimo, máximo]`.** Odoo fija las fechas en el peor caso (año y segundos: 202 px
    de contenido). Con `[lo que mide una fecha de este año, el de Odoo]` la columna se encoge cuando la tabla va justa
    y crece cuando sobra. Ojo con el reparto de Odoo: cuando falta ancho quita **los mismos píxeles a cada columna
    encogible** (no en proporción), así que una etiqueta corta («Vendedora») se corta igual que un nombre largo. A una
    columna de etiqueta se le fija el ancho con `width="92px"` en la vista (mínimo = máximo).
  - **Ancho mínimo por columna solo en el celular:** se hereda `ListRenderer.getActiveColumns` y, con
    `this.env.isSmall && !this.isX2Many`, se devuelve una **copia** de cada columna de texto con
    `field: {...field, listViewWidth: [170]}`. La copia se guarda en un `WeakMap` (si cambiara en cada dibujado, Odoo
    volvería a pintar todas las celdas).
  - **No forzar `table-layout: auto !important` en las listas:** pelea con el `ResizeObserver` del mismo gancho y la
    página se queda colgada (la captura no terminó en 30 s).
  - **El aviso de lista vacía (`ActionHelper`) no sabe si la vista tiene «Nuevo».** Se lo dice el renderizador con
    `useSubEnv({ dcasaPuedeCrear })` (`props.activeActions.create` en la lista, `props.archInfo.activeActions.create`
    en las tarjetas). Y la lista solo lo muestra si la acción trae `help`: se hereda `showNoContentHelper` para la
    lista principal (`!this.isX2Many`).
  - **`.o_view_nocontent` es absoluto y cubre todo `.o_content`.** Si la vista trae algo arriba dentro del contenido
    (el tablero de Compras), el aviso se le monta encima en el celular: ahí se vuelve un renglón (`position: static`).
  - **Dónde baja el scroll en Odoo 19** (para dejar un hueco al final): formulario, `main.o_content` (y dentro,
    `.o_form_renderer` en columna; con la Actividad al lado pasa a fila); lista, `.o_list_renderer` (solo la cabecera
    es fija, el pie no); tarjetas, `main.o_content`.
  - **Una prueba de «al fondo» en las tarjetas debe bajar dos veces:** las fotos llegan tarde y alargan la pantalla.
  - **En el celular los botones de 44 px de Conversaciones son a propósito** y el botón de copiar de las listas
    también: no «arreglarlos» sin preguntar.

- **Un límite «entre todas las IP» de una ruta pública con llave se cuenta DESPUÉS de validar la llave** (revisión de
  seguridad del enlace para choferes, 2026-11-09): contado antes, cualquiera sin el enlace se lo gasta con 404 y deja
  sin servicio a quien sí lo tiene. Y con `workers = 0` (un solo proceso) una búsqueda cara se protege con un
  `BoundedSemaphore` sin espera: el que sobra recibe 429 al instante, en vez de frenar todo Odoo.
- **Camila (2026-11-06, `dcasa_camila`), lo aprendido:**
  - **Una casilla con `readonly="<el mismo campo>"` no se guarda nunca.** Al marcarla, el modificador se cumple al
    instante y el formulario deja fuera del guardado los campos de solo lectura: el botón de la nube no se enciende, el
    `web_save` no lleva el campo y la casilla vuelve a quedar sin marcar. El `readonly` tiene que depender de lo
    guardado (un campo calculado aparte, p. ej. `dcasa_promos_estado != 'sin'`). La casilla de Meta
    (`dcasa_meta_eventos`) usa ese patrón: revisar.
  - **Un booleano calculado con inverso no comparte el método de cálculo con otro campo** que el inverso lee: leer el
    otro dentro del inverso vuelve a calcular los dos y borra lo que la persona marcó. La prueba con el ORM pasaba
    porque el otro ya estaba en memoria; con `self.env.invalidate_all()` antes del `write` (como el formulario) falla.
  - En el navegador, `.o_form_button_save` existe siempre (oculto con `visibility: hidden`, así que `offsetParent` no
    sirve): para saber si hay un cambio sin guardar, mirar que `.o_form_status_indicator_buttons` no tenga `invisible`.
  - Una `<iframe srcdoc>` con `sandbox="allow-same-origin …"` (sin `allow-scripts`) deja medir su alto desde la
    pantalla y no corre nada del correo: así la vista previa crece entera y la pantalla baja con su propio scroll.
  - `lxml.html.cssselect` necesita el paquete `cssselect`, que no está en las dependencias: en las pruebas, `xpath`.
  - La base de pruebas trae el catálogo con existencias y fotos: una prueba que escoge productos «elegibles» tiene que
    despublicar los demás en su `setUpClass`.
  - Otros agentes usan los puertos 8191 y 8192 en esta máquina: mirar `ps` antes de levantar Odoo (`--http-port`).
  - **Revisión adversarial del mismo día (12 hallazgos):** un consentimiento o una baja **se mira por correo, no ficha
    por ficha** (la misma persona tiene fichas repetidas, archivadas o como contacto hijo); un enlace firmado del pie
    va solo si el destinatario único ES la ficha firmada (si no, quien recibe el correo da el «sí» de otro); un
    permiso guarda **el correo** al que se dio; con Resend, sacar y dar de baja **por el id** del contacto (por el
    correo, otra grafía da 404 y se traga); antes de mandar un *broadcast*, volver a listar el segmento; una revisión
    de texto tiene que quitar (no volver espacio) los caracteres invisibles y rechazar letras de otro alfabeto; un
    token de URL se valida con una expresión ASCII antes de `int()` o `compare_digest` (si no, 500).
  - La herramienta Edit escribe `​` como el carácter invisible (no como la secuencia): para dejar escapes en una
    prueba, un script de Python en el scratchpad que reemplace `chr(…)`.
  - **Etapa 2 (mismo día), lo aprendido:**
    - `crm.lead.dcasa_temperatura` guarda `'1'`, `'2'`, `'3'` (frío, tibio, caliente: `crm_reglas.FRIO/TIBIO/CALIENTE`),
      no `'tibio'`/`'caliente'`. Usar las constantes: con el texto, el filtro no encuentra a nadie y un `create` con ese
      valor da «Wrong value».
    - En Odoo 19 la línea de venta usa `tax_ids` (no `tax_id`). `JUAN_ODOO_TOKEN` en las pruebas necesita 32
      caracteres o más (si no, `/dcasa/juan/v1/*` contesta 503 «Juan no está configurado»).
    - **OWL borra el texto que es solo espacio entre dos nodos con salto de línea**: `a <strong t-esc="n"/>⏎<t>clientes</t>`
      sale «5clientes». Poner el espacio dentro del `t-esc` (`' clientes.'`).
    - **El diálogo de Odoo en el celular va a pantalla completa y no tiene `.btn-close`** (cierra con
      `.oi-arrow-left`), y su `aria-label` se traduce («Cerrar»): en las pruebas, `.btn-close, .oi-arrow-left`.
    - En una prueba de navegador, esperar `.o_camila_guardar.disabled` justo después de tocar «Guardar» se cumple al
      instante (el botón se apaga mientras guarda): esperar a que el siguiente botón (Previsualizar) se encienda.
    - Volver a cargar la pantalla para deshacer una casilla que el servidor rechazó **borra el aviso del motivo y lo
      que la persona escribió sin guardar**: devolver la casilla a su estado en el mismo evento (`ev.target.checked`).
    - `_dcasa_nombre_cliente` cambia «ZZCM SILLÓN» por «Zzcm Sillón»: comparar sin mayúsculas en el navegador.
    - Para capturas, `scrollIntoView` mueve también los contenedores con `overflow: hidden` de Odoo (la barra de arriba
      desaparece y queda una franja gris): bajar solo el contenedor con scroll de la pantalla (`scrollTop`). Para ver
      «Camila está escribiendo…», un servidor de capturas que arranca con la IA de prueba lenta (`time.sleep`) y su
      guion fijado antes de `server.start` (mismo proceso); `page.route` con `sleep` del API síncrono no sirve.
    - El PostgreSQL de esta máquina puede quedar apagado tras un reinicio del contenedor: `service postgresql start`.
  - **Revisión adversarial de la etapa 2 (mismo día), lo aprendido:**
    - **`pg_try_advisory_xact_lock` se suelta con el primer COMMIT** (`transaccion.confirmar` a mitad de la petición):
      no sirve de turno para algo que confirma por el camino. Y una búsqueda hecha en la misma transacción usa la
      «foto» de REPEATABLE READ del comienzo: no ve a la otra campaña que confirmó después. Turno = candado de
      **sesión** (`pg_try_advisory_lock`) + volver a mirar después del COMMIT.
    - **Un candado de sesión que no se suelta queda pegado a la conexión del grupo de Odoo** (Odoo no hace
      `DISCARD ALL` al devolverla): ninguna campaña podría volver a salir hasta que esa conexión se cierre. Soltarlo
      SIEMPRE en un `finally` (y, si la transacción quedó con error, ROLLBACK y luego soltar). Una prueba que lo toma
      con un cursor aparte tiene que hacer `pg_advisory_unlock_all()` antes de cerrarlo.
    - Con un servicio externo que procesa en segundo plano (Resend), «contestó error» no es «no salió», y «canceled» no
      es «nadie lo recibió»: el registro de a quién le salió se suelta solo si nunca se llamó a «send». Un 404 al
      preguntar el estado es «ya no existe» (lo borraron allá), no un error que trabe todo.
    - Un campo «de solo lectura» en la vista se escribe igual por RPC: si solo lo debe escribir el código, quitarlo en
      `create`/`write` salvo una marca de contexto que sea un objeto de Python (lo que llega por RPC es JSON).
  - **Etapa 1b (mismo día), lo aprendido:**
    - Para preguntar algo «al confirmar» sin poder trabar la venta: devolver el cuadro DESPUÉS de `super()` (la venta
      ya quedó hecha y se confirma con la petición) y solo con una marca en el `context` del botón de la vista
      (`position="attributes"` sobre `(//header/button[@name='action_confirm'])[1]` y `[2]`). Lo que seguía (el cuadro
      «Imprimir documentos» tras pagar) va guardado en el cuadro y se devuelve al contestar.
    - En una prueba con una vendedora, la venta tiene que ser SUYA (`user_id`): con «cada vendedora ve solo lo suyo»,
      `action_confirm` falla con «Estos registros están restringidos» (`dcasa_socios` hace `check_access('write')`).
    - En el celular, los botones de la cabecera de un formulario (salvo el principal) van en el menú «⋮»
      (`.o_statusbar_buttons .dropdown-toggle`): una prueba de navegador a 390 px tiene que abrirlo.
    - La X de un cuadro de Odoo se esconde con `.modal-content:has(.mi_clase) .modal-header .btn-close` (y
      `.oi-arrow-left` en el celular); `:has()` funciona en el Chromium de las pruebas.
    - Para probar «en rojo» un módulo sin tocar el árbol: `git archive HEAD addons/<módulo> | tar -x -C <scratch>`, se
      copian ahí solo las pruebas nuevas y esa carpeta va PRIMERO en `--addons-path` (Odoo toma el primer módulo que
      encuentra).
    - Una herramienta de Juan que agrega OTRO módulo (aquí `dcasa_camila`) rompe tres pruebas que no son del módulo:
      el catálogo exacto de Juan en `dcasa_conversaciones` (`test_api` y `test_herramientas`: ahora restan
      `DE_OTROS_MODULOS`), la respuesta exacta de `/mensaje` (resta `CLAVES_DE_OTROS_MODULOS`) y el contrato de
      `dcasa_brian` (`test_contrato_para_modelos_pequenos`: la descripción de una herramienta, menos de 260 letras; el
      detalle va en los parámetros y en el prompt). Solo se ven con los módulos instalados juntos: correr la lista
      completa, no solo el módulo propio.
    - Algo que se dispara «cuando una persona agrega un correo» (la activación automática de las novedades) se decide
      por `self.env.uid` (interno y distinto de `SUPERUSER_ID`), no por `env.su`: el código de la vendedora suele
      escribir con `sudo()` y el `uid` sigue siendo el de ella. Así quedan fuera solos los crones, los scripts, las
      migraciones y los datos de los módulos (corren como `SUPERUSER_ID`), y también las pruebas que crean fichas con
      `self.env` (que es `SUPERUSER_ID`): las pruebas viejas no cambian y las nuevas usan `with_user(vendedora)`.
      Además: `import_file`, `install_mode`, `registry.ready` y una sola ficha por escritura.
    - Una ficha de usuario nuevo se crea por `_inherits` dentro de `res.users.create`: para que no se active nada ahí,
      `res.users.create` pone una marca en el contexto (`dcasa_promos_sin_auto`).
    - La revisión adversarial encontró cinco puertas más (la carga del sistema anterior, fusionar, empleados,
      proveedores, el chatter): algo automático sobre `res.partner` va **por invitación** (una marca que ponen solo los
      caminos de una persona: `web_save` de la pantalla, Sofía, Juan), no con una lista de excepciones.
    - `cr.savepoint()` hace `flush()` ANTES del SAVEPOINT: dentro de un `try/except` que traga errores, un conflicto o
      una restricción de lo pendiente de QUIEN LLAMA (la venta, el pago) se disfraza de aviso propio y deja la
      transacción abortada (la venta falla callada y Odoo no reintenta). `self.env.cr.flush()` antes del `try` (no
      `env.flush_all()`: ese solo escribe los datos del ORM, y el `cr.flush()` del savepoint corre además los precommit
      de quien llama, como el seguimiento; y un savepoint que falla hace `cr.clear()` y borra los precommit pendientes).
    - Al CREAR desde la pantalla, el navegador manda todos los campos: un booleano calculado llega en `False` aunque
      nadie lo tocara. Leerlo como «la persona lo desmarcó» solo cuando la pantalla lo iba a mostrar marcado.
    - Un cron que vuelve a anotar un «sí» (Sofía, 30 días hacia atrás) no puede borrar un «no»: el «no» lo borra solo
      un acto explícito y nunca uno más nuevo que el «sí».
    - `odoo.tests.Form` guarda con `web_save` y corre los onchange de verdad: sirve para probar lo que pasa «desde la
      pantalla» sin navegador.
- **Calculadora de envíos (2026-11-06, `dcasa_envios`), lo aprendido:**
  - Un `<input type="number" step="0.1">` dentro de un `<form>` **bloquea el envío** si el valor no es múltiplo del paso
    (7.04): el navegador no llama al `submit` y no hay error visible. Lo atrapó la prueba en el navegador; ahora
    `step="any"` (el servidor redondea).
  - Un `fields.Float` guarda `0.0` cuando se le escribe `None` (no `NULL`): «sin medir» no se puede distinguir de «0 km».
    Va un booleano aparte (`km_medido`); las coordenadas (0, 0) se leen como «sin coordenadas» (es el golfo de Guinea).
  - Leer por SQL algo que el ORM acaba de escribir (p. ej. un `ir.config_parameter` con `set_param`) necesita
    `flush_model()` antes: si no, se lee el valor viejo.
  - `export_data` (el «Exportar» de las listas) exige `base.group_allow_export` (o administrador). **Desde la ronda del
    2026-11-20 Gerencia lo trae**, pero solo baja `account.move`, `account.move.line`, `account.payment`, `sale.order` y
    `sale.order.line`: el permiso de Odoo es global, así que el límite vive en `_export_rows`
    (`dcasa_base/models/exportar.py`, `MODELOS_QUE_EXPORTA_GERENCIA`), que también corta las relaciones a `mail.*`,
    `ir.*`, `hr.*`, `res.users`, `res.partner.bank`, etc. (por una factura se llegaría al mismo volcado). Un campo
    calculado no guardado sí sale en la exportación. El xlsx del exportador escribe los textos como texto, nunca como
    fórmula (`dcasa_base/excel_seguro.py`). La ruta `/json/1/…` del núcleo pide el mismo permiso y no pasa por el límite:
    solo existe con `web.json.enabled` o datos de demostración (confirmar que no está puesto en producción).
  - Portar fórmulas de JavaScript: `round()` de Python redondea los medios al par (`Math.round` hacia arriba),
    `toFixed` mira el valor exacto, `toLocaleString('es-PA')` pone la coma de miles también en 4 cifras, `.length`
    cuenta en UTF-16 (un emoji vale 2) y `sum()` de Python 3.12 compensa los decimales (el CI usa 3.12): sumar con un
    bucle. La paridad se prueba corriendo el JavaScript real en node (`scripts/envios/paridad.mjs`).
  - En JavaScript, `objeto[palabra]` lee el prototipo: el HTML de envíos se caía al buscar «constructor»
    (`ABREV['constructor']` es una función). En Python, `dict.get` no tiene ese problema.
  - `TEST_TAGS=/dcasa_interfaz:TestScroll` no corre nada: la clase es `TestInicioScroll` (un filtro que no calza no da
    error, da cero pruebas). Revisar en el registro que las pruebas pedidas aparecen como «Starting …».
- **Plantillas OWL: no hay `String()`, `Number()` ni otros globales de JavaScript** (`ctx.String is not a function`
  rompe la pantalla entera). Un número en `t-att-value` ya sale como texto. Y **`<select t-model>` no marca la opción
  al dibujar** (pone el valor antes de que existan las opciones): cada `<option>` lleva también `t-att-selected`, como
  en Conversaciones. Las dos las atrapó la prueba en el navegador de «Guarda sus datos» (2026-11-05), no las de Python.
- **Una plantilla de texto `` `…` `` dentro de `${…}` pierde sus espacios en producción** (pantalla de Sofía,
  2026-11-06): el minificador de Odoo (`rjsmin`, el paquete sin `?debug=assets`) no entiende la plantilla de adentro y
  la aprieta: `` `${a}${b ? ` (${b})` : ""}` `` sale «p. m.(la pidió…». Con `debug` se ve bien, por eso no se nota al
  programar. Concatenar con `+` o armar la parte de adentro aparte. Se comprueba con
  `python -c "from rjsmin import jsmin; print(jsmin(open('archivo.js').read()))"`. Quedan tres casos viejos en
  Conversaciones (`reparto.js`, `resumen.js`, `catalogo.js`: «1 h30min»); se dejó como tarea aparte.
- **Probar el scroll de verdad, no con `scrollTop`:** `scrollTop = N` mueve aunque la rueda y el dedo estén bloqueados.
  La rueda: `Input.dispatchMouseEvent` (`type: 'mouseWheel'`). El dedo: `Input.dispatchTouchEvent` (`touchStart`, unos
  20 `touchMove` subiendo y `touchEnd`) con `Emulation.setTouchEmulationEnabled`; `Input.synthesizeScrollGesture` NO
  mueve nada en Chrome sin pantalla (2026-11-06). Con `overflow-y: hidden` los toques no bajan (la prueba distingue el
  bug). Ver `dcasa_sofia/tests/test_sofia_pantalla.py`.
- **Capturas de «cargando»:** `page.route` con `sleep` no sirve (ya anotado); demorar el XHR en la página con
  `context.add_init_script` que envuelve `XMLHttpRequest.prototype.send` (el RPC de Odoo 19 usa XHR, no `fetch`).
- **Que la pantalla no salte al resolver una tarjeta:** dejarla en su lugar con el mismo alto (medido con
  `getBoundingClientRect` en el clic y puesto como variable CSS) diciendo lo que pasó, y cerrarla después con una
  animación de alto (con `margin-bottom` negativo igual al `gap` de la lista, para que el último paso no salte).
  `overflow-anchor: none` en las tarjetas evita que el navegador reacomode la vista por su cuenta.
- **Leer datos de lo que escribe la gente (nombres, fechas, correos) da falsos positivos que no se ven en las pruebas
  felices:** «Muy amable» o «Calle Principal» parecen un nombre; «entréguenmelo el 15/11», «cama 3/4» o «el cumpleaños
  de mi mamá» parecen un cumpleaños; «te envié la cotización a tu correo, ¿la recibiste?» parece un pedido de datos.
  Una revisión adversarial con frases reales de chat los encontró todos (Sofía, 2026-11-05). **Regla:** lo que se lee
  de un chat se propone, nunca se guarda solo; la lectura suelta solo vale para la respuesta directa a un pedido; y
  cada regla de lectura lleva pruebas de lo que NO debe leer.
- **`enviar_respuesta` (y todo lo que llama a `dcasa.mensaje._enviar`) confirma la base A MITAD de la petición**
  (`transaccion.confirmar` antes de llamar al Worker): suelta los candados `FOR UPDATE` y deja escrito lo de antes. Si
  después algo choca, Odoo repite la petición entera y el cliente puede recibir el mensaje dos veces. Lo que marque
  «ya se hizo» (Sofía: la propuesta aprobada) se escribe ANTES de enviar, con `flush_all()`, para que quede en la misma
  confirmación (revisión adversarial, 2026-11-05). Las pruebas no lo ven: en pruebas no se confirma nada.
- **Probar en el navegador algo que llama al Worker de Juan:** en `HttpCase` el servidor corre en el mismo proceso,
  así que basta `patch.object(type(self.env['dcasa.juan.cliente']), 'sugerir', return_value=...)` (y `configurado`)
  alrededor de `browser_js`. Para capturas en la base de prueba (sin Worker), Playwright `page.route` sobre
  `/web/dataset/call_kw/dcasa.conversacion/sugerir_respuesta` (y decirle a la dueña que ese texto es de ejemplo).
- **Lo que llega tarde se guarda donde se pidió, no donde se está mirando** (la varita, 2026-11-06): la caja escribía
  el borrador en `almacen.borrador` (= la conversación a la vista) al volver la respuesta; si la vendedora cambiaba de
  chat mientras Juan escribía, el borrador de una clienta caía en la caja de otra, y lo que ella tecleaba mientras
  esperaba se pisaba. El estado de «Sugerir» vive en el almacén por conversación (`sugerencias[id]`, `borradorDe(id)`),
  no en el componente. Pruebas en el navegador con un Worker de mentira que tarda (`self.rutas[...] = función`).
- **La revisión de la marca: `quitarGraves` no quita fugas** (`analizarOracion` no mira `fuga`, y `analizar` se detiene en
  la primera fuga sin buscar lo demás). En el bot da igual (una fuga se cambia por `TEXTO_FUGA`), pero en el borrador de
  «Sugerir» la frase copiada del prompt pasaba entera con el aviso «Quité información interna». `revisarBorrador` ahora
  quita las oraciones con fuga (`detectarFuga`) y revisa el resto.
- **Pasar un texto de una pantalla a otra (Sofía → chat): nunca en `params` de la acción.** Odoo guarda la acción en la
  pestaña y en la dirección: al recargar volvía a aparecer el mensaje ya enviado, y cualquiera podía armar un enlace con
  un texto. Va por `sessionStorage`, se lee una vez y se borra, con vencimiento y solo para esa conversación.
- **Botón arriba del tablero o de la lista sin JS:** `<header><button ... display="always"/></header>` dentro de
  `<kanban>` (o en el `<header>` de la `<list>`); el método recibe un recordset vacío y devuelve una acción.
- **El servidor de capturas corre los crons** (el CRM automático enfría los clientes inventados y Juan les programa
  seguimientos): `servidor.sh` ahora va con `--max-cron-threads=0`, y los datos de prueba del CRM con `dcasa_auto_off`.
  Y en Playwright, mover el puntero lejos del menú lateral antes de cada captura (si no, el menú queda abierto encima).
- **Datos de otra ficha editables en un documento (2026-11-04, `dcasa_contactos/models/datos_del_cliente.py`):**
  (1) un `related` con `readonly=False` reescribe la ficha **en cada guardado que lo incluye**, y el formulario manda
  todos los campos no-readonly al crear el documento o al cambiar el many2one, aunque estén invisibles: con datos
  viejos mal escritos ya no se guardaba ni una cotización nueva. (2) Con `compute` + `inverse`, **un solo método para
  varios campos borra datos**: mientras Odoo corre el inverso, todos los campos de ese mismo cálculo quedan protegidos
  y se leen vacíos (el inverso los «ve» cambiados a `False` y los escribe). Cada campo con su propio cálculo e inverso
  (fábrica `metodos_del_dato`), y los booleanos que el inverso necesita, en otro cálculo. (3) `vat` de un contacto con
  `parent_id` sube a la empresa (campo comercial). Lo encontró la revisión adversarial; las pruebas que crean con
  `Form` y datos viejos malos lo cubren.
- **Un `@api.onchange` sobrescrito sin el decorador deja de ser onchange** (Odoo los junta con `getmembers` buscando el
  atributo `_onchange`): al sobrescribir uno, repetir `@api.onchange(...)` con los mismos campos.
- **Cambiar de registro dentro de un `FormViewDialog`** (p. ej. «Crear y editar» → «Es esta persona»): desde un widget,
  `record.model.load({resId, resIds})` y luego `model.root.update(cambios)`. Al guardar, el diálogo llama
  `onRecordSaved(record)` con el registro cargado y el many2one queda con ese id (`relational_utils.js`,
  `update([{...record.data, id: record.resId}])`); «Descartar» lo deja vacío.

- **Valuación del inventario en Odoo 19:** ya no existe `stock.valuation.layer`. El valor oficial es
  `product.product.total_value` (y `avg_cost`), calculado según el método de costo (estándar o promedio: unidades ×
  `standard_price`; FIFO: lo que queda de cada entrada) y medido en
  `products._with_valuation_context()` (ubicaciones propias que se valoran, sin mercancía de terceros). Lo usa
  *Valor del inventario* (`dcasa_interfaz/models/inventario_valor.py`) (2026-11-02).
- Marcar «Rastrear inventario» (`is_storable`) en un producto que ya tuvo movimientos corre `_reset_inventory`: crea
  quants del historial y los aplica a cero **en el entorno del usuario**. Cualquier regla nuestra sobre
  `stock.quant._apply_inventory` (motivo, Gerencia) le aplica: por eso `dcasa_existencias` le pasa su motivo
  (2026-10-27, PR #65). Escribir «A la mano» en el mismo guardado es otro ajuste, humano, y sigue pidiendo motivo.
- `invoice_payments_widget` / `_dcasa_pagos()` es caro (una consulta y varias lecturas por factura): nunca en un bucle
  sobre muchas facturas; para «¿tiene cobro?» buscar `account.partial.reconcile` de todas las líneas por cobrar a la vez
  (`dcasa_barras/models/bodega.py`, `_facturas_con_cobro`) (2026-10-23). Ojo: ni la nota de crédito ni el asiento
  de diferencia de cambio (`exchange_move_id` de una conciliación) son cobro; el globito los marca `is_refund` e
  `is_exchange`.
- **`/web/dataset/call_kw/<modelo>/<método>` obedece al cuerpo** (`params.model` / `params.method`), no a la URL: lo que
  decida por la ruta (el borde, una lista blanca) tiene que comprobar que el cuerpo pide lo mismo.
- **Un precio puesto a mano en una línea de venta** se nota porque `technical_price_unit` (lo que calculó el sistema)
  ya no es igual a `price_unit`. Lo que se muestre a partir de un valor guardado al armar la línea (un ahorro, un
  «precio normal») solo vale mientras la línea siga al precio del sistema; si no, se muestra la línea tal cual
  (combos, 2026-10-23).
- `producto.with_context(...).display_name` dentro de un bucle calcula cada nombre por separado (con `website_sale` y
  variantes, varias consultas cada uno): sacar el recordset con el contexto una vez y leerlos todos juntos.
- Contar consultas en una prueba: `env.flush_all()` antes (si no, cuenta lo pendiente de guardar) y una vuelta de
  calentamiento después de crear productos (crear productos limpia cachés de Odoo).

- **La cámara del lector de códigos de Odoo puede salir en blanco en iOS** (Chrome en iPhone es WebKit): el video pide
  el 100 % de una grilla que mide lo que mide el video (WebKit lo resuelve a cero de alto) y, fuera de `isIOS()`, el
  recuadro usa un `::after` blanco con `mix-blend-mode`, que WebKit no mezcla con la cámara. Arreglo en
  `dcasa_barras/static/src/scss/camara.scss`: video a su tamaño natural, fondo negro y recuadro con borde y sombra, sin
  mezclas. Para probarlo, Playwright con WebKit o el agente de usuario de un iPhone (2026-10-19). **No bastó**: en el
  iPhone pasó de blanco a negro, leyendo códigos igual. WebKit no pinta ese video aunque le llegan los cuadros (el
  lector los saca con `drawImage`); `camara.js` los copia a un lienzo encima del video (Desplegar 23). Lección: si el
  lector lee pero no se ve, el problema es de pintado, no de la cámara; y en esta máquina no hay WebKit (solo
  Chromium), así que la prueba final es el iPhone de la dueña (lo confirmó el 2026-10-22: ya se ve).
- **Una factura de cliente creada sin pedido no aparece como cotización abierta** y Caja no la encuentra para cobrar:
  `account.move.create` rechaza una `out_invoice` sin `sale_line_ids` si quien la crea no cobra
  (`_dcasa_puede_cobrar`), y «Nuevo» se esconde en Facturas con `get_view` (2026-10-19). Las pruebas o datos que crean
  facturas sueltas tienen que hacerlo como alguien que cobra.
- **Una prueba que cruza dos módulos solo corre en la unión** (`skipUnless` del otro módulo): la de los ids de Meta
  (`TestContratoId`) falló la primera vez que corrió, en la unión, porque el otro paquete había agregado después un
  interruptor apagado de fábrica. Al unir paquetes, mirar qué pruebas dejan de saltarse (2026-10-17).
- **El píxel de Meta manda la dirección completa de la página** (y la anterior como «de dónde vino»): un enlace del
  portal lleva `?access_token=`. Las páginas con datos de la persona no llevan píxel y, con el píxel encendido, llevan
  `<meta name="referrer" content="origin">` (`dcasa_meta_eventos/models/website.py`, 2026-10-17).
- **Algo que se evalúa en el layout de todas las páginas no puede lanzar**: si falla, cae todo el sitio. La compuerta
  de la política de privacidad de Meta renderiza una plantilla; si no se puede, responde «no está lista» (2026-10-17).
- **Al fusionar fichas, Contactos copia campo por campo** los datos `dcasa_*` con `copy=False`: un registro de varios
  campos que deben ir juntos (fecha, dónde y quién) se saca de esa lista y se pasa entero (`partner_merge.py` de Meta).
- Los *bundles* de assets no se vuelven a armar con el servidor andando: tras cambiar SCSS o JS, reiniciar Odoo antes
  de mirar o capturar (2026-10-17).
- **Unir dos ramas que no se veían** (tanda 2, 2026-10-18): una rama cuya base es de la historia vieja (antes del
  *squash* a `main`) se trae con `git cherry-pick` de sus commits, no con `merge`. Y después de unir, revisar lo que
  cruza: las notas de crédito, que ahora hace solo Gerencia, llevan a Gerencia como «Vendedor» (Odoo pone a quien la
  hace si la ficha del cliente no dice otra, `_compute_invoice_default_sale_person`). Todo lo que reparte ventas por
  vendedora mira el pedido y, en una nota, su factura (la que revierte o la conciliada), nunca el «Vendedor» de la nota
  (`ventas_bases._duenas`).
- **Al revertir una factura** (`_reverse_moves`), Odoo no copia el «Vendedor» (`invoice_user_id` es `copy=False`): la nota
  de crédito queda a nombre de quien la hace (Gerencia). Para saber de quién es una nota, mirar la factura que revierte
  (`reversed_entry_id`). `_reverse_moves(valores)` deja la nota en borrador y **sin conciliar**; con `cancel=True` la
  publica y la concilia (la factura queda `reversed`). Las líneas de la nota sí copian `sale_line_ids` (2026-10-17).
- **Una factura sin «Vendedor» elegido** toma el vendedor del cliente o, si no tiene, a quien la crea
  (`_compute_invoice_default_sale_person`): lo cargado por un script queda a nombre de quien lo corre (OdooBot en un
  `odoo-bin shell`). Por eso el Inicio manda las facturas del sistema anterior (`dcasa_historica`) a «Sin vendedora».
- **«Ventas» de Contabilidad = apuntes de cuentas de tipo `income`**, por su fecha contable (`date`). Las facturas lo igualan
  con `amount_untaxed_signed` solo si todas sus líneas van a ingresos y el ITBMS tiene su cuenta: en una prueba, un
  impuesto sin cuenta deja el ITBMS en ingresos y Contabilidad «suma» el impuesto.

- `notification_type` («Por correo» / «En Odoo») sale del grupo `mail.group_mail_notification_type_inbox` asignado **directo** al usuario (`group_ids`); un grupo implícito no lo cambia. Para cambiarlo se escribe `notification_type` (su inverso pone el grupo).
- Campo, vista o dato nuevo sin `odoo -u` = `UndefinedColumn` y pantallas rotas: nunca dar por buena una versión sin
  comprobar que la base se actualizó con **ese** código.
- `-u` con código más viejo que la base borra columnas y tablas nuevas y sus datos: nunca desplegar una imagen vieja
  sin restaurar antes la base.
- Botones de cabecera de lista llaman con la lista de ids: un método `@api.model` falla (incidente 3).
- Método público + `sudo()` = puerta abierta por RPC; todo método público nuevo va a la lista blanca de
  `test_superficie_rpc.py` con su motivo.
- SCSS `min(%, px)` rompe el bundle entero: usar `unquote()`.
- `.o_action` tiene `overflow:hidden`: las pantallas propias necesitan la regla fuerte para hacer scroll. Volvió a pasar con Sofía (2026-11-05): ahora `dcasa_interfaz/tests/test_scroll.py` revisa TODA plantilla cuya raíz lleva `o_action` y falla si no tiene `.o_web_client > .o_action_manager > .<clase>.o_action { overflow-y: auto; > * { flex-shrink: 0; } }` (excepciones con su porqué: Conversaciones, Vista previa, Armar combo en diálogo). En el navegador, `scrollTop = N` funciona aunque la pantalla tenga `overflow: hidden` (lo bloqueado es la rueda y el dedo): la prueba mira `getComputedStyle(...).overflowY`.
- wkhtmltopdf pide estilos a `web.base.url`: en el contenedor debe ser `127.0.0.1`.
- PyPDF2 deja escapes octales al fusionar PDF: comparar con `textos()`.
- Panamá es UTC−5: el día cambia a las 05:00 UTC; las pruebas con fecha se congelan.
- El asistente de fusión copia datos mientras la ficha que se borra existe: la que queda también necesita la excepción
  del candado; y si dos fichas se apuntan entre sí, Odoo borraba la que queda.
- `read_group` está deprecado: usar `_read_group`.
- Owl solo deja usar en las plantillas los globales `Math`, `Array`, `Object`, `Date`, `RegExp`, `console` y `window`:
  `String(x)` en un `t-att-*` falla en el navegador. Hacerlo en un método del componente (2026-10-17).
- Un archivo que hereda un modelo (`_inherit`) se importa después del que lo define: si `tablero.py` importa constantes
  de `ventas_bases.py` (que hereda `dcasa.tablero`), el registro dice «Model 'dcasa.tablero' does not exist». Las
  constantes van en el archivo que define el modelo (2026-10-17).
- Para probar algo «hasta la misma hora», la hora de registro (`create_date`) se pone por SQL en la prueba (Odoo no deja
  escribirla) y el reloj se pasa como argumento (`_comparar(..., ahora=...)`): nada depende de la hora real.
- Enviar por Telegram hace `COMMIT` y destruye los savepoints.
- `with cr.savepoint():` primero hace `cr.flush()`, que **corre** los `precommit` pendientes (seguimiento del chatter,
  avisos del bus); si después se deshace, `cr.clear()` borra solo lo que se agregó adentro. No es una pérdida (una
  revisión del 2026-10-17 lo creyó y su propia prueba lo desmintió); sí es que esos `precommit` corren antes del commit.
  `savepoint(flush=False)` no corre nada pero tampoco limpia la caché: no usarlo para «que esto nunca falle».
- `/mail/message/post` (chatter, también del portal) publica con `sudo()` y deja pasar el `context` del navegador: un
  permiso que mire `env.su` ahí lo tiene cualquiera; se mira `env.uid`/`env.user`.
- `limit_memory_soft` mide memoria virtual (VMS), no RSS: no dimensionarlo con el tamaño del contenedor.
- Un `xpath` que busca por texto (`//h3[text()='…']`) falla con el sitio en `es_419` (el texto ya viene traducido) y
  rompe la página: anclar por estructura (`//a[@href='/shop/print']/preceding-sibling::h3[1]`). En la prueba,
  `_get_combined_arch()` devuelve un `Element`: compararlo con `etree.tostring(...)` (2026-10-17).
- Un texto más largo en la barra de anuncios desbordó el celular en producción (426 px a 360/390) con CI #194 en verde;
  la misma `TestMovilSinDesborde` falla en local con ese código. **(sin confirmar)** la diferencia es el entorno del
  CI (fuentes); mientras tanto, todo cambio de texto en la cabecera se prueba en local a 360 y 390 antes de subir
  (2026-10-17).
- Sin el grupo «Editor y diseñador» del sitio (nadie lo tiene: el sitio se edita por código) **ninguna** pantalla de
  Ajustes se guardaba («No tienes permiso para modificar registros "Sitio web"»): `group_gmc_feed` de website_sale es
  campo de grupo (recibe valor de `default_get`) y related a `website_id.enabled_gmc_src`; ese valor por defecto entra
  después del filtro de `res.config.settings.create()` y el ORM lo escribe en el sitio como el usuario aunque no cambie.
  Arreglo en `website_dcasa/models/res_config_settings.py` (si no cambia no se escribe; no abre permisos). Las pruebas
  de Ajustes como superusuario (`self.env['res.config.settings'].create({})`) no lo ven: probar como administrador sin
  diseñador y por el camino del navegador (`website_dcasa/tests/ajustes_navegador.py`) (2026-10-17).
- **Quitar una implicación de grupo en una base que ya existe**: borrar la línea `(4, ref(…))` del XML no la quita (el
  `-u` solo agrega); hace falta `(3, ref(…))` o una migración. Y si esa implicación es un **interruptor de Ajustes**
  (como «Cada vendedora ve solo sus documentos», 2026-10-17), el XML del rol **no la nombra nunca** (ni `(4)` ni `(3)`):
  cada despliegue la volvería a poner o a quitar. Se quita una sola vez en la migración (`dcasa_base` 19.0.1.8.0).
- `res.groups._remove_group(g)` (lo que usan los campos `group_*` de Ajustes) quita `g` de **todos** los grupos que el
  grupo implica y que lo tengan directo: para mover la implicación de un solo rol, escribir `implied_ids` de ese rol
  con `Command.unlink`/`Command.link`. Odoo 19 calcula los grupos implícitos al vuelo (`all_group_ids`): cambiar lo que
  implica un rol cambia al instante lo que ve cada persona, sin tocar su ficha.
- Las reglas de registro de grupo se suman con «o»: una sola `[(1, '=', 1)]` (las de Facturación) abre todo. Para
  «solo lo suyo» hay que estrechar las de fábrica (`<function … write>`, son `noupdate`) y colgar las de «toda la
  tienda» de otro grupo (`sales_team.group_sale_salesman_all_leads`).
- Con «solo sus documentos», si la ficha del cliente dice «Vendedor: B», Odoo pone a B como dueña de la cotización o
  factura que crea A y la creación **falla por permisos** (A no puede leer lo que acaba de crear): `dcasa_base` fija como
  dueña a quien crea si solo ve lo suyo. Despachar la entrega del pedido de otra vendedora sí funciona (comprobado).
- Las pruebas que crean pedidos o facturas como superusuario y luego los leen **como vendedora** fallan con «solo lo
  suyo» (quedan a nombre del superusuario): crearlos con `user_id` / `invoice_user_id` de ella.
- **Una rama unida con `main` se vuelve a probar entera, no se hereda el verde de antes de unir** (revisión del
  2026-10-17): la suite de `permisos-vendedoras` estaba verde *antes* de unir `main`; después de la unión (celular y
  correo obligatorios, `dcasa_contactos`) `TestSoloLoSuyo` y `TestInterruptorSoloLoSuyo` fallaban en `setUpClass` —
  las pruebas principales de permisos no corrían— y otras tres de las dos ramas chocaban (clientes sin celular ni
  correo; una vendedora cobrando o imprimiendo una factura que no era suya). Arreglo `7a89d89` (solo datos de prueba).
- **Lo compartido que lee lo restringido** (revisión adversarial del 2026-10-17): una plantilla o un cálculo de algo que
  ven todas (la entrega) que lee el pedido o la factura **sin `sudo`** revienta con «solo lo suyo» para la vendedora que
  no es la dueña. Pasó con la nota de entrega fácil (`stock.picking._dcasa_facturas_para_entrega`): imprimir la nota del
  pedido de otra daba error de permisos. Se lee con `sudo` **solo** lo que se imprime (como hace Odoo con
  `o.sudo().sale_id.client_order_ref`). Probarlo siempre *como la otra vendedora*, no como superusuario.
- **Una suma por SQL (`cr.execute`) no pasa por las reglas de registro**: «Ventas atribuidas» del Resumen de
  Conversaciones le daba a la vendedora la suma de toda la tienda. Toda suma nueva por SQL de facturas o pedidos se
  acota a mano con `res.users._dcasa_solo_lo_suyo()` (lo suyo y lo sin vendedora).
- **Los pedidos de la web** (`website_sale`) se asignan al confirmarse (o al quedar el pago pendiente) con
  `_compute_user_id` y `force_user_recomputation` al `website.salesperson_id` (en una base nueva, `base.user_admin`) o a
  la vendedora de la ficha. Desde el 2026-10-17 `website_dcasa/models/pedido_web.py` los deja **sin vendedora** (salvo
  la vendedora que confirma, o un «Vendedor» del sitio puesto a mano). Una prueba con `user_id: False` sin `website_id`
  no imita la web: se crea con `website_id` y se confirma como superusuario o como la persona.
- **«Solo Gerencia» o «solo Caja» no se puede hacer con reglas de registro** (se suman con «o», y Caja y la Vendedora
  con el interruptor apagado comparten «todos los documentos»): va en Python, en el servidor, antes de `super()`
  (`dcasa_base/models/cobros.py`). Odoo crea el `account.payment` y **después** revisa las reglas: para que el mensaje
  claro salga antes que el «no tienes permiso» genérico, se mira el tipo en los `vals` (con los `default_` del contexto)
  antes de crear. Y `account.move.write({'state': 'draft'})` por RPC pasa a borrador sin el botón: también se vigila.
- **Odoo cruza solo** el pago en línea de un pedido con su factura al publicarla (`sale` `_post` →
  `js_assign_outstanding_line`, como quien publica). Una regla que frene cruzar cobros tiene que dejar pasar ese caso
  (`pago_en_linea_de_su_factura`: el pago es de una transacción de esa misma factura), o la vendedora no podría
  facturar. Con «solo lo suyo» encendido la vendedora no ve ese pago y Odoo no lo cruza: la factura se publica por
  cobrar y Caja le aplica el cobro desde la factura (comprobado en una base de prueba el 2026-10-17).
- **`assertRaisesRegex` no deshace nada en las pruebas de Odoo** (es el de `unittest`); `self.assertRaises` sí abre un
  savepoint. Si el error salta después de escribir (una revisión al final de un pago), con `assertRaisesRegex` lo escrito
  se queda y la prueba ve un estado que en la vida real se deshizo: usar `assertRaises` y mirar el mensaje
  (`negado(...)` en `test_reglas_gerencia.py`), y `invalidate_all()` antes de releer.
- **Unir `main` cuando `main` trae en un *squash* lo que la rama ya había unido** da conflictos «add/add» en muchos
  archivos: resolver con una fusión de tres vías cuya base sea la punta vieja que la rama unió
  (`git merge-file` o `git merge-tree --merge-base=<punta vieja>`), y comparar el árbol resultante (2026-10-17).
- **Los ganchos de conciliación** (`_reconcile_pre_hook` / `_reconcile_post_hook` de `account.move.line`) ven todos los
  caminos que cruzan cobros (asistente, banco, saldo a favor, Brian): sirven para avisos que no deben frenar (el primer
  abono menor a la mitad que entra por el banco). Un aviso en el gancho va en `savepoint` y nunca hace fallar el pago.
- **Esconder un botón según quién mira** (2026-10-18): la caché de vistas de Odoo es la misma para todos los usuarios
  (`_get_view_cache`), así que no se decide en el XML con Python: se usa un campo calculado con
  `@api.depends_context('uid')` (`dcasa_es_gerencia`, `dcasa_puede_cobrar`, `account.payment.dcasa_puede_tocar`) en
  `invisible`, `groups` en el botón o en la acción (`group_ids` saca la acción del menú «Acción»), o se cambia el arch
  **después** de la caché en `get_view` (`account.payment`: `create="0"` para quien no cobra). En la prueba se mira como
  el navegador: el nodo tiene que venir en `get_views` y ni él ni lo que lo contiene pueden estar invisibles con los
  valores del registro vistos por ese usuario (`TestBotonesSoloAQuienPuede._se_ve`).
- **Un cobro de Odoo 19 sin cuenta de cobros por depositar no deja asiento** (`payment_method_line_id.payment_account_id`
  vacío): no queda como «Créditos pendientes» y el asistente «Pagar» no muestra la diferencia
  (`show_payment_difference`). En una prueba que necesite eso, ponerle la cuenta al método del diario.
  `invoice_has_outstanding` se calcula con las reglas de quien mira: con «solo lo suyo» encendido la vendedora no ve el
  cobro de otro y le da `False`.

- **WhatsApp Cloud da un id (`wamid`) por burbuja y por foto**, y Odoo guarda una respuesta de Juan como UN mensaje: para
  las palomitas y las citas hace falta la tabla `dcasa.mensaje.parte` (un `wamid` por fila, único por conversación). Un
  cliente puede citar o reaccionar a la burbuja 2 de 3 (2026-11-07).
- **Las palomitas de Meta pueden llegar antes de que Odoo conozca el mensaje** (la de «enviado» llega en un segundo y la
  respuesta del bot se registra por la cola del Durable Object): Odoo devuelve `desconocidos` y Juan los reenvía a los 5 y
  10 s, dentro de `waitUntil`. Sin eso, el ✓ de las respuestas del bot se perdía casi siempre.
- **WhatsApp Cloud no avisaba un envío a medias** (lanzaba un error común): el motor reintentaba todo y el cliente veía
  dos veces la primera burbuja. El adaptador ahora lanza `EnvioParcialError` como Telegram (2026-11-07).
- **Resend trae el conteo de aperturas y clics APAGADO por dominio** (2026-11-07: Camila decía 0 «Abrieron» y 0
  «Tocaron» en todas las campañas). Se enciende por dominio (Domains › Configuration › Enable tracking metrics) y solo
  vale con el subdominio de seguimiento (`links`) configurado y verificado (su CNAME en Cloudflare con la nube gris). Se
  aplica al enviar: lo que ya salió sin conteo dirá 0 para siempre. No encenderlo en el dominio de las facturas: el
  píxel y los enlaces cambiados irían también en las facturas. Camila tiene su propio remitente (`dcasa_camila.remitente`)
  y avisa leyendo `GET /domains` (`docs/CAMILA.md` §1d).
- **La sesión de Resend de `dcasa_correo` ignora el `From` de Odoo** (`mensaje_a_resend` usa siempre el remitente de
  Ajustes): poner `email_from` en un `mail.mail` no cambia nada. Para que un correo concreto salga de otro remitente (la
  prueba de Camila) se hereda `dcasa.correo._sesion` y se mira una marca del contexto que es **un objeto de Python**
  (por RPC solo llegan textos y números: nadie la imita; prueba `test_la_marca_de_la_prueba_no_viaja_por_rpc`).
- **Las pruebas de `dcasa_base` (como `TestSuperficieRpc`) no corren con `-u dcasa_camila`**: Odoo solo corre las
  `post_install` de los módulos que actualiza, y actualizar `dcasa_base` arrastra a todos. Para revisar la lista blanca
  de RPC en local sin eso: `odoo-bin shell` con `T.metodos_de_dcasa(env) - set(T.LISTA_BLANCA)` (debe dar vacío).
- **Portada en carrusel (2026-11-16), lo aprendido:**
  - Una *Interaction* de Odoo 19 aplica su `dynamicContent` **antes** de `start()`: una bandera que decide una clase
    (`t-att-class`) se pone en `setup()`; si se pone en `start()`, la clase no aparece hasta el siguiente evento.
  - El hero de siempre vive en un bloque editable (`oe_structure_dcasa_hero`): lo nuevo va en su propia plantilla con
    `t-call`, y el bloque editable dentro de un `<t t-else>` propio (no con `t-else` en el `div`): una vista guardada
    con el editor lo reemplaza por su id, y si la condición estuviera en el `div` se perdería y saldrían los dos heros
    (prueba `test_con_el_editor_del_sitio_abierto_la_portada_abre`, con un usuario diseñador: recibe las marcas del editor
    sin `enable_editor`).
  - Algo que cambia la portada sin tocar una vista (el carrusel, el horario) va en `website.page._get_cache_key`: Odoo
    guarda la portada de los visitantes hasta una hora.
  - Sembrar datos «una sola vez» en una base que ya tiene el módulo: `<function>` en un archivo de datos **sin**
    `noupdate` (los `noupdate` solo corren al instalar) y una marca en `ir.config_parameter`; así no pisa lo que Gerencia
    cambie después. `dcasa_codigo_publico` solo se da al crear el producto (después no se cambia): en las pruebas, se
    crean productos con el código.
  - En las pruebas con `lxml`, `contains(@class, "o_dcasa_cine_cinta")` también encuentra `o_dcasa_cine_cintas`: para
    una clase exacta, `contains(concat(" ", @class, " "), " clase ")`.
  - Una foto con `height: 100%` dentro de una celda de *grid* estira la fila a su alto natural (una foto vertical
    dejaba el hero de 1500 px y la etiqueta fuera de la pantalla): las diapositivas van con `position: absolute;
    inset: 0` y el alto lo ponen el bloque o la pantalla. Una foto vertical o cuadrada no llena una pantalla ancha
    sin cortar la cama o dejarla bajo el texto: en la computadora la foto llena su lado y el texto va en su bloque.
  - Sobre una foto clara la píldora ahumada no se lee: el carrusel no lleva la clase `o_dcasa_hero` (la que la vuelve
    ahumada) y la regla que la hace «nacer ahumada» excluye la portada con `:has(.o_dcasa_hero_vitrina)`.
  - El contrato visual de Juan (`dcasa_conversaciones/tests/test_panel_visual.py`) es la clase `TestContratoVisualJuan`
    (no `TestPanelVisual`). Su script de referencias reescribe las seis: se suben solo las que cambiaron de verdad. La
    pantalla `.o_dcj_p.o_action` lleva a propósito una barra de desplazamiento fina que el `PREPARAR` de la prueba no
    alcanza a esconder: a 390 px sale en Conexiones (en un teléfono real va encima del contenido).

### Lo que enseñó la ronda del 19 al 20 de noviembre (facturas, ventas por día, portada, Tilopay, comisión web)

Seis piezas en paralelo, cada una con su revisor independiente (las pruebas del revisor se copian al módulo y no se debilitan).
Lo que quedó escrito para no repetirlo:

- **Un permiso chico que Odoo agranda sin avisar.** Darle a Gerencia escritura sobre `website` (para los segundos del
  carrusel) le abría, con poderes de superusuario, **toda acción de servidor del sitio que no tenga grupo** (p. ej. el correo de
  carritos abandonados). Quien puede escribir en un modelo puede ejecutar a mano sus acciones sin grupo. Se resolvió con un
  modelo propio (`dcasa.portada.ajustes`) y **ningún** permiso sobre `website`; una prueba corre todas las acciones del sitio.
  Regla: antes de dar escritura sobre un modelo ajeno, listar sus `ir.actions.server` sin `groups_id`.
- **En Odoo 19 `write()` ya no llama a `_write`.** Las guardas de integridad van en `write()` y `create()`; las llaves internas
  (objetos privados que por RPC no se pueden mandar) son lo que distingue «lo hizo el flujo real» de «lo escribió alguien».
- **`pg_advisory_xact_lock` no basta con REPEATABLE READ** (la transacción ya tiene su foto): para que dos propuestas o dos
  liquidaciones no se pisen se escribe una **fila candado** (`dcasa.web.candado`); el segundo recibe un error de
  serialización que Odoo repite por RPC. Probar con **dos transacciones reales**, no con dos llamadas seguidas.
- **Cada llamada lenta a un tercero retiene una conexión de la base** (con `workers=0` y `db_maxconn=48`). Tilopay lento más
  60 hilos llenaba el grupo y la tienda entera daba `PoolError` (71 de 80 sondeos fallaban). Arreglo: tope global de llamadas a
  la vez (6 + 2 de reserva), las rutas web solo consultan lo reciente (3 h), freno por conexión y por IP. Siempre medir con un
  Tilopay de mentira lento y un control (mismas peticiones sin llamar al tercero). Detalle: `docs/TILOPAY.md`.
- **Un campo guardado con un nombre traducible se calcula con idioma fijo** (`DCASA_LANG`), no con el de quien dispara el
  recálculo; y en el `onchange` un registro nuevo calcula desde `_origin`.
- **Excel**: lo que escribió un cliente puede empezar con `=`: el xlsx escribe cadenas con `write_string`. Los libros propios
  (Reponer) apagan `strings_to_formulas` y `strings_to_urls`.
- **Odoo da por pagada una factura con un pago en borrador o rechazado** (`payment_state`); un campo calculado sobre pagos debe
  mirar el estado del pago y decir «Sin pago registrado» cuando la factura figura pagada sin pagos detectados.
- **«Cobro» tiene una sola definición** (`dcasa.tablero._dominio_de_cobros`, solo clientes: `partner_type = customer`); la
  columna de facturas, «Ventas por día» y la «Caja de hoy» la reutilizan: si se cambia, se cambia ahí.
- **Corte por fecha de pago, en hora de Panamá.** Una comisión (y el bono y el programa de vendedores) se corta por el día del
  cobro en Panamá, no por la fecha de la factura ni por UTC; «Rige desde» es el inicio de ese día.
- **Pruebas del revisor y de Chrome:** `action_done` de una actividad deja su propia nota (contar mensajes después); `t-att-x="null"`
  de OWL pinta «null»; `\d` de Python acepta cifras no ASCII (usar `[0-9]`); un `ERROR` en el log de una prueba pone en rojo todo
  `scripts/test.sh` aunque la aserción pase (silenciar con `mute_logger` el error esperado); bajo carga fallan por tiempo, sin
  culpa del código, `TestOrdenarProductosEnElNavegador`, `TestNotaDeVoz` y las cuatro de `test_actividad`/`test_comparar`/
  `test_cotizacion_celular`/`test_estadisticas` (repetidas solas pasan).
- **El límite de uso de 5 horas mata a los ayudantes en pleno trabajo** (pasó dos veces). Cada árbol de trabajo guarda su avance en
  un commit «WIP» cada pocos pasos y se une a la rama de trabajo, para que otra cuenta pueda seguir. Reanudar con `SendMessage`.
- **Disco:** cada árbol de trabajo pesa ~1,1 GB (`fuentes/` y `up media/`) y cada base de pruebas ~250 MB. Quitar los árboles de
  revisores terminados (guardando aparte sus pruebas sueltas) antes de lanzar la batería completa.

### Lo que enseñó la cuarta revisión de la comisión web (2026-11-20)

- **Una guarda de `create` que solo mira `vals` se salta con un `default_*` en el contexto.** Odoo aplica los defaults del
  contexto DESPUÉS (`_add_missing_default_values` → `default_get`), y por RPC cualquiera manda `context={'default_<campo>': …}`.
  Cada guarda de integridad que protege un campo (el origen de una venta online, el enlace factura-pedido
  `sale_line_ids`/`invoice_lines`) necesita su `default_get` que lo descarte sin la llave interna. Se había hecho para las marcas
  de origen en la 2ª revisión y se olvidó para el enlace en la 3ª: la 4ª lo encontró con Caja, Nómina y Gerencia fabricando una
  comisión de 500.00. Al cerrar una puerta, buscar **todas** las puertas del mismo campo (`create`, `write`, `default_get`,
  `copy(default=)`, `load`, comandos anidados) y probar cada una.
- **Un formulario con `edit="0"` en Odoo 19 no muestra el botón «Guardar» de un registro nuevo** (el `FormStatusIndicator` solo
  se pinta con `canEdit`) y los campos de uno ya guardado no se pueden escribir. La pantalla de versiones de la comisión quedó
  sin cómo guardar ni cómo escribir el motivo para anular, y nadie lo vio porque la prueba de navegador nunca guardaba nada. La
  solución es dejar el formulario editable y poner `readonly="id"` en los campos que no se editan. Toda prueba de pantalla que
  diga «no se guarda solo» debe **guardar con el botón** en otra prueba y debe **caer sin el parche** (control que registra otra
  vez la vista normal con `force: true`).
- **Lo que el servidor recalcula no es «alguien tocó el carrito».** `_recompute_prices` de Odoo, «Actualizar precios» y el
  cron de la campaña (`website_dcasa`, corre como OdooBot, un usuario interno) escriben `price_unit` y `discount` de carritos
  de visitantes; con la llave `PRECIO_DEL_SISTEMA` (`dcasa_base.models.venta_online`) no cuentan. Quien teclea el precio, el
  descuento o la lista de precios, sí. Todo proceso nuevo que reponga precios de carritos va con esa llave.
- **Un `quantize` de `Decimal` con la precisión normal (28 dígitos) falla con 1e30:** `a_centavos` usa precisión amplia y toda
  cifra que llega de afuera pasa antes por `calculo.numero_finito` (nan, inf, texto, enteros enormes) y por el límite del
  libro (21,474,836.47).
- **El «costo por línea» medido sin vaciar la caché engaña:** una guarda que lee `price_unit` adelanta el recálculo de Odoo,
  no lo agrega. Medir siempre con `env.flush_all()` dentro de la medición y contra el mismo cambio sin el gancho.

### Lo que enseñó la quinta revisión de la comisión web (2026-11-20)

- **Odoo marca una sublista de x2many como no editable si el usuario no puede escribir el modelo hijo, aunque el padre sea
  editable.** `ir.ui.view._postprocess_access_rights` pone `edit="False"` en el `<list>` cuando no tiene `edit` escrito y el
  usuario no tiene `write` sobre el comodelo (`dcasa.web.reparto` tiene `write=0` a propósito: una versión guardada no se
  edita). «Agregar una línea» abre entonces un diálogo con el campo del padre (`Reglas`) obligatorio y sin poder llenarlo. Si
  el hijo solo se crea desde el padre (comandos `create` al guardar), la sublista lleva `edit="1"` (solo pantalla; el servidor
  sigue negando todo por `write()`/`unlink()` y la ACL). **Toda prueba de pantalla debe recorrer el camino que enciende la
  función de verdad** (guardar una versión con porcentaje y dos personas, con clics), no el camino vacío (una versión en
  pausa): las rondas 3 y 4 solo guardaban una pausa y la primera versión con cobro era imposible desde la pantalla. Un tour de
  Odoo 19 va en `static/tests/tours/*.js` con `'web.assets_tests': [...]` en el manifiesto y se corre con `HttpCase.start_tour`.
  Control para que la prueba caiga sin el arreglo: una vista heredada que quita el atributo (`<attribute name="edit"/>`) y un
  `browser_js` que comprueba que «Agregar una línea» abre un diálogo en vez de una fila.
- **Un documento que dice «lo cubre el aviso de X» se verifica con una prueba que el aviso existe.** El límite de que lo
  facturado de un pedido online se puede editar (precio, cantidad o un anticipo fijo mayor que el pedido) estaba escrito como
  «cubierto por el aviso de Ventas del sitio» y ese aviso no existía para ese caso. Ahora es el campo `facturado_distinto`
  (`venta.py::_facturado_distinto`): compara precio y descuento de la línea de la factura con los de su línea de pedido, la
  cantidad facturada en firme (`qty_invoiced_posted`, que Odoo no guarda y ya trae las notas de crédito restadas) con lo
  pedido o entregado, y los anticipos (`price_subtotal` de las líneas `is_downpayment`: la factura de anticipo es positiva y
  la deducción en la final, negativa; las notas de crédito restan) con lo que vale el pedido. Es una señal, no un freno; si
  Gerencia decide el freno, la comisión se calcula sobre el menor entre pedido y factura (`_componentes`).
- **`float_round` desborda con 1.8e308 y `fields.Datetime.to_datetime`/`Date.to_date` dan `ValueError`/`TypeError` con lo que
  no es fecha.** Todo valor que llega por RPC se valida antes de que Odoo lo convierta (`reglas._fecha_hora_cruda`,
  `liquidacion._validar_fechas_crudas`, opciones de los `Selection` en `_validar_cifras_crudas`, el reparto en
  `DcasaWebReparto.create`): mensaje claro y traducible, nunca un error de Python. Los extremos válidos (año 1, año 9999) se
  aceptan y se aguantan (`date.min - 1 día` desbordaba al armar).
- **`create` que usa un contexto interno como llave debe devolver los registros con el entorno de quien llamó**
  (`versiones.with_env(self.env)`): si no, lo que devuelve arrastra la llave y deja pasar las guardas de lo creado.
- **El puerto de pruebas se comparte:** dos sesiones usaron el 8652 a la vez (`Address already in use`). No matar lo ajeno:
  esperar a que se libere (`while fuser 8652/tcp; do sleep 5; done`) o usar otro puerto.

### Lo que enseñó Yappy directo (2026-11-20, `dcasa_pago_yappy`)

- **`--test-tags /dcasa_pago_yappy` no corre NINGUNA prueba, y nadie se entera.** La expresión regular de Odoo toma una etiqueta
  que termina en «?py» por la ruta de un archivo `.py` (el punto sin escapar). «0 pruebas, todo bien» es un error. Se usa la etiqueta
  sin barra (`dcasa_pago_yappy` o `dcasa_pago_yappy:Clase`) y `scripts/test.sh` ya lo hace solo. Mirar siempre el conteo de pruebas.
- **La tienda de Odoo 19 lista MÉTODOS de pago, no proveedores.** Dos proveedores con el mismo código de método dan una sola fila
  (la del primer proveedor que la cubra). Y `website_dcasa` reactiva y enlaza al proveedor manual **cualquier** método con código
  `yappy`. Por eso el directo tiene su propio código (`yappy_directo`, también llamado «Yappy») y retira al manual en
  `_get_compatible_providers`; así la clienta nunca ve dos «Yappy».
- **Ya existía un diario «Yappy» (`dcasa_base`, código `YAPPY`).** El proveedor nuevo lo reutiliza (se busca por código, luego por
  nombre y banco, y solo si no hay se crea): un segundo diario partiría la conciliación en dos.
- **`assertRaises` deshace el savepoint de lo que hizo la llamada:** lo que el código dejó escrito antes de levantar la excepción
  desaparece en la prueba. En producción el controlador atrapa el `ValidationError` y hace `commit` (para que el estado quede); en
  las pruebas, un ayudante (`iniciar_y_fallar`) usa `try/except`.
- **Un aviso perdido es un pago perdido:** el bloqueo de la fila es de **espera** (`SELECT … FOR UPDATE`), nunca `SKIP LOCKED`; y la
  orden de Yappy se guarda y se **confirma** (`commit`) antes de llamar a Yappy, para que un corte no deje un cobro sin dueño.
- **`b64decode` de Python es permisivo** (acepta basura sin quejarse): la clave secreta se valida con una expresión regular antes de
  decodificarla. Y el `orderId` del aviso no se recorta (`'S0008\n'` es otra orden, no la misma).
- **Los registros de depuración de Odoo llevan los parámetros del SQL** (un celular, por ejemplo): las pruebas de «no hay datos en el
  log» usan `assertLogs('odoo', level='INFO')`, no `DEBUG`.
- **Una base de desarrollo con datos de pruebas a mano rompe pruebas que dependen de «lo que hay»**: «nace apagado» (el proveedor
  quedó en prueba), el tope global de cobros por hora (había cobros viejos) y la tarea de «sin aviso» (cobros sin aviso de otra
  sesión). Las cuentas de pruebas se hacen con una **base nueva** (`scripts/test.sh`), y las que cuentan cosas globales parten de lo
  que ya hay (se corre la tarea una vez en `setUp`, se fija el tope en «lo que ya hay + 2»).
- **Pruebas de Chrome:** esperar a `is-ready` del `<body>` y a las animaciones antes de medir (una caja que se abre con animación
  mide 0 de alto un instante); el campo de Yappy se abre **después** de montar el botón. El `<btn-yappy>` de Yappy no se puede
  correr en las pruebas (carga reCAPTCHA y Firebase): se simula con un elemento personalizado y las capturas lo dicen en la leyenda.
- **Los guiones de capturas no se corren a la vez:** el de limpieza del uno cancela el pedido en vuelo del otro y la captura del
  «pagado» salió «Cancelado». Uno por uno.
- **El CSS `:has()` sirve para esconder la barra pegajosa de «Pagar» solo cuando Yappy está elegido** (su botón vive dentro de la
  fila): sin eso queda una barra blanca vacía en el celular.
- **Lo que Yappy no documentó (§8 de `docs/YAPPY.md`)** no se supone: vigencia del token, `Bearer`, `paymentDate` (segundos o
  milisegundos), reintentos y código de respuesta del aviso, IPs de origen y el campo del código de error. El ejemplo de su
  documentación trae un anfitrión de CDN que no responde (`bt-cdn.yappycloud.com`); los que sirven son `bt-cdn.yappy.cloud` y
  `bt-cdn-uat.yappycloud.com`. `confirmationNumber` no va firmado; `E007` (orden ya registrada) no es un fallo.
- **Dos cambios que tocan a todos:** el aviso de Yappy es un `GET` abierto (no hay cuerpo ni cabecera que firmar): el borde lo deja
  pasar entero (`/payment/yappy/` en `NEVER_CACHE_PREFIXES`) y, si Odoo no está listo, contesta **503** (nunca 200) para que Yappy pueda
  reintentar.

### Lo que enseñó la segunda revisión de Yappy (RV6, 2026-11-20, `local/yappy-fix`)

- **Registrar el cobro a mano Y recibir el aviso tardío cobra el mismo dinero dos veces**, y la actividad «sin aviso» seguía abierta
  invitando a repetirlo. Ahora hay UNA instrucción para Caja (el botón «Confirmar que el dinero entró», que reutiliza el camino del
  aviso: `_process` → `_apply_updates`) y un aviso `E` sobre un pedido que ya tiene dinero por otra vía (factura con pagos, otro cobro
  en línea) o que está cancelado va a **revisión humana**: nunca crea un segundo cobro ni dice «Confirmamos tu pedido». Si se cambia la
  política de Caja, se cambian a la vez la actividad, `docs/YAPPY.md` §3.4 y la Guía (decían tres cosas distintas).
- **Un menú escondido no protege un dato.** La vendedora tiene permiso de leer `payment.transaction` (por `account.group_account_invoice`) y leía
  por RPC el celular de Yappy de todas las clientas: la restricción va en el CAMPO (`groups=`), y también hay que revisar lo que se
  copia en otros sitios (la nota «Qué compró» del chatter lo llevaba). Un campo con `groups` se escribe con `sudo` sin problema.
- **`_post_process` de Odoo no es idempotente:** llamarlo dos veces sobre una transacción hecha vuelve a dejar el mensaje «el pago ha sido
  registrado» (la tarea de Odoo solo toma las que tienen `is_post_processed=False`). En una prueba, una sola vez.
- **Un tope «cuenta y escribe» no es estricto bajo `REPEATABLE READ`:** cada petición cuenta con la foto de antes de que las otras
  escribieran. Se arregló «tocando» la fila del pedido (`UPDATE … SET write_date = write_date`) antes de contar: la que llega después
  espera y recibe «no pude serializar», y Odoo repite la petición con una foto nueva. La prueba con conexiones de verdad es opt-in
  (`DCASA_PRUEBA_CONCURRENCIA=1`).
- **`limpiar` tapa como si fuera un token cualquier cadena de 32 letras, números y puntos** (un dominio de 34 caracteres salió «[…]» en el
  registro, justo lo que había que ver): los dominios que se muestran usan `_dominio_para_el_registro`.
- **Normalizar un dominio sin abrir la puerta:** la lista de «las 16 maneras» eran 8 y no cubría `http://`, las mayúsculas ni `:443`.
  Ahora se normaliza lo que llega con una expresión regular **acotada** (`re.ASCII`: sin la «K» del signo Kelvin) y se compara en tiempo
  constante; la batería hostil del revisor (813,375 candidatos) se corre con un juez escrito aparte y con `urllib`.
- **Reflujar líneas largas con un guion de texto es peligroso:** rompió el JavaScript que vive dentro de cadenas de Python en una prueba.
  Después de cualquier reflujo automático, mirar el diff y correr `ruff`.
- **El borde en un árbol nuevo (`git worktree`) no trae `node_modules`:** se enlaza el del árbol principal (`ln -s …/edge/node_modules`);
  `npm ci` en el árbol principal no hace falta repetirlo.
- **Staging sin dominio propio:** `web.base.url` (`staging.dcasapty.com`) no llega al Worker, así que lo que Odoo manda a un tercero
  como dirección de retorno (el aviso de Yappy) no llega. `YAPPY_URL_BASE` (no secreta, solo staging, ignorada en producción) lo cubre.
- **Chrome:** `Input.dispatchMouseEvent` mueve el ratón de verdad (sirve para medir `:hover` y `:active`); `beforeunload` se prueba
  despachando el evento y mirando `defaultPrevented`. La prueba de 360 y 390 px de la fila (`test_en_el_celular_la_fila…`) es
  intermitente en esta máquina con otras sesiones corriendo: repetirla sola antes de culpar al código.

### Lo que enseñó la tercera revisión de Yappy (RV7, 2026-11-20, `local/rv7-arreglos`)

- **Un permiso de fábrica de Odoo puede abrir una puerta que ningún menú muestra.** `account_payment` deja a Facturación (que la Vendedora
  trae implícita) leer, escribir y crear `payment.transaction`; con un `write(state='done')` el cron confirmaba el pedido y creaba el
  cobro sin dinero. La regla va en `dcasa_base/models/cobros.py` (siempre desplegado, y `payment` ya está debajo de `sale`): quien no
  cobra no escribe estado, monto, entorno, proveedor, cobro, pedidos/facturas ligados ni `dcasa_*` (**ojo: esa primera versión era una lista
  negra y no bastó; la cuarta revisión la volvió lista blanca vacía y cerró la otra mitad: ver «Lo que enseñó la cuarta revisión»**); **lo
  del sistema pasa porque corre con `sudo`** (`env.su`). La prueba de que `sudo` no se rompe son los flujos HTTP del aviso (el usuario es el público, con `sudo`): la
  mutación «la regla también mira a `sudo`» tumbó 34 pruebas de ellos de un golpe. Un método público nuevo en `dcasa_base` tiene que
  entrar a `LISTA_BLANCA` de `test_superficie_rpc.py` (hasta un `write`).
- **Hay una prueba de `dcasa_base` que busca `env['account.payment'].sudo()` en todo el código** y exige `out_invoice`/`out_refund` cerca
  (`test_el_codigo_propio_no_se_cuela_por_sudo`). Un `sudo()` sobre pagos que solo cuenta dinero y nombra un cobro en una alerta es
  legítimo, pero la prueba lee el texto: se dejó un comentario que dice, de verdad, por qué ese `sudo` solo mira pagos de cliente entrantes.
- **«Reclamado» y «en pausa» no son lo mismo.** `_dcasa_apartado_reclamado` (dinero, factura, entrega) borra la fecha de vencimiento del
  apartado y deja de vigilarlo; un cobro de Yappy abierto no es eso: solo hay que **saltar** el pedido esta noche. Gancho nuevo
  `_dcasa_apartado_en_pausa` (`website_dcasa`). Antes, un solo cobro abierto a las 2 a. m. dejaba el pedido apartado para siempre.
- **Nunca copiar a una actividad (ni a un campo que lee Caja) texto que mandó quien llama a una dirección abierta.** El aviso falso con
  texto en `domain` dejaba hasta 100 caracteres del cliente en el pendiente de Caja. Ahora `_dcasa_yappy_anotar_rechazo` recibe el
  **código** del motivo y guarda una frase fija (`motivo_para_caja`); el texto recibido queda solo en el registro del servidor. Y el
  pendiente no afirma «Yappy sí avisó»: dice «no se pudo aceptar ningún aviso… Mira Yappy Comercial».
- **Un botón de confirmación tiene que coincidir con lo que dice el pendiente.** Al exigir que Yappy haya recibido la orden (R7-6), el
  pendiente de un borrador sin identificador de Yappy ya no puede mandar a pulsar un botón que se va a negar: tiene su propio texto.
- **Un cobro suelto (un `account.payment` sin factura) no dice a qué pedido pertenece:** se cuenta por cliente, en el diario Yappy y
  creado después de abrirse el cobro. Es una regla gruesa a propósito (falla hacia la revisión humana, nunca hacia un segundo cobro).
- **`_post_process` sobre una transacción PENDIENTE no es inocuo:** manda la cotización (`action_quotation_sent`: el pedido pasa a
  «enviado») y arma el correo. En una prueba de un proveedor genérico, no se llama sobre pendientes.
- **Si una prueba escribe con el ORM y después cambia fechas con SQL (`envejecer`), hay que vaciar antes (`flush_recordset`):** si no, la
  caché pisa la fecha vieja al vaciarse y el cron «no encuentra nada».
- **`crear_usuario(…, 'base.group_portal')` de `dcasa_base/tests/test_roles.py` revienta** (suma `base.group_user` y choca con portal):
  para un portal en las pruebas, `new_test_user(env, login=…, groups='base.group_portal')`.
- **Máquina compartida:** instalar los 32 módulos en una base nueva, sin pruebas, tardó unos 4 minutos; después, `-u` de los módulos tocados con
  `--test-tags` de clases sueltas son ~2 minutos. Las mutaciones se hacen sobre una **copia** de `addons/` (carpeta aparte en el
  `--addons-path`), nunca en el árbol de trabajo.

### Lo que enseñó la cuarta revisión de Yappy (RV8, 2026-11-20, `local/rv7-arreglos`)

- **Una relación muchos-a-muchos tiene DOS lados y el permiso se revisa en cada uno.** R7-1 cerró `payment.transaction.write` (incluso con
  `sale_order_ids` e `invoice_ids` en la lista), pero la misma tabla de relación se escribe desde `sale.order.transaction_ids`
  (`groups='account.group_account_invoice'`, que la Vendedora trae) y `account.move.transaction_ids` (sin grupo): ligar un cobro ajeno a un
  pedido hacía que Bodega viera «pagado» una entrega sin cobrar; ligarlo a una factura hacía que, al publicarla Caja, Odoo la diera por pagada
  con el dinero de otro cliente; soltar el cobro propio escondía un pago. Regla: al cerrar un campo relacional, buscar el campo espejo en
  el otro modelo (`grep -rn "relation='...'"`) y cerrarlo también, en `write` Y en `create`.
- **Lista blanca, no lista negra.** Una lista negra de campos de dinero dejó abiertos `partner_id` (a quién se le acredita), `landing_route`
  (el navegador de la clienta hace `window.location = landing_route`: un `javascript:` corría en su sesión), `state_message` y otros. Si
  ningún flujo legítimo de quien no cobra escribe ahí (todo corre con `sudo`), se niega TODO y se acabó la lista. Se comprobó que ninguna
  prueba legítima se rompe.
- **El `create` de `account.move` SÍ necesitaba guardia (se corrige un error de la vuelta anterior).** En RV8 se escribió aquí que «crearla a mano con
  el cobro de otro ya lo cierran dos reglas» y que «la mutación no distinguía el guardia (siempre caía otra antes)»: **solo se había probado con
  `out_invoice`**. La regla «quien no cobra no hace facturas sueltas» mira solo `out_invoice`; con un recibo de venta (`out_receipt`) y el cobro ligado
  la creación pasaba, y luego `write(move_type='out_invoice')` (sin guardia) lo volvía factura y, al publicarla Caja, Odoo conciliaba el cobro ajeno
  con ella (RV8b, R9-2). Lección: **al decidir que una guarda es redundante, probar TODOS los valores del campo que la regla vecina filtra** (aquí
  `move_type`: `out_invoice`, `out_receipt`, `out_refund`), no solo el caso a mano. El miedo de «romper `sale._create_invoices`» era infundado:
  crea la factura con `sudo` (comentario del propio Odoo: la vendedora factura sin derechos de facturación) y `sudo` pasa la guarda; lo prueba la
  prueba «la vendedora crea la factura de un pedido cobrado y sale con su cobro» y la mutación «la guarda también contra `sudo`» la tumba.
- **Un `default_<campo>` del contexto no pasa por `vals`** (por RPC cualquiera manda el contexto; Odoo lo aplica al crear, después de mirar lo que llega
  al `create`). Una guarda en `create` que mira `vals` se salta con `with_context(default_transaction_ids=[...])`. `enlace_factura.py` ya lo documentaba
  para `sale_line_ids`; la guarda de `transaction_ids` del pedido no lo hizo (R9-1). Regla: **comprobar DESPUÉS de crear, mirando lo que el registro
  trae**, no solo `vals`.
- **Los métodos PÚBLICOS del core que corren con `sudo` después de mirar solo el ACL** (`payment.transaction.action_refund`, `action_capture`, `action_void`)
  se saltan una regla de `write`/`create`: hay que sobrescribirlos y negarlos aparte (R9-3), y anotarlos en `LISTA_BLANCA` de `test_superficie_rpc`.
- **`scripts/test.sh` y el CI cuentan como FALLA toda línea de registro con nivel ERROR o CRITICAL** (regex `^[0-9-]+ [0-9:,]+ [0-9]+ (ERROR|CRITICAL) `),
  aunque Odoo diga «0 failed». Una prueba que provoca un error a propósito (un aviso rechazado, que el controlador escribe a nivel ERROR) debe
  capturarlo con `assertLogs` (y comprobar el mensaje). Al terminar, correr los módulos con `odoo-bin` y contar esas líneas con la misma regex: tiene que dar 0.
- **El CI usa Python 3.12 y esta máquina 3.11** (hay `/usr/bin/python3.12`): una prueba que dependa de QUÉ excepción lanza Python (`dict[:10]` da `TypeError` en 3.11
  y `KeyError` en 3.12) pasa aquí y falla allá. Evitarlo.
- **Caracteres invisibles en un archivo de prueba:** escribirlos tal cual, o con `\uXXXX` por una herramienta que decodifica las secuencias, deja caracteres de
  formato REALES en el archivo (ruff los marca: PLE2502/PLE2515, y no se ven al revisar). Se arman con `chr(0x202E)`.
- **TRAMPA de las pruebas de permisos: bajar la caché antes de cada intento del usuario sin permiso** (`env.flush_all();
  env.invalidate_all()`). Con la caché «tibia» (el proveedor ya leído por otro usuario en la misma transacción de la prueba) el ORM no
  vuelve a revisar el permiso del comodelo y un `create` prohibido PASA; en una petición real la caché está fría. Esto engañó incluso al
  revisor (falso positivo en el shell) y es por lo que `payment.transaction.create` se negaba «por casualidad». **Matiz que se descubrió al
  escribir la prueba:** `assertRaises(AccessError)` de Odoo (`tests/common.py`, `_assertRaises`) YA limpia la caché antes de entrar, así que
  con él la trampa no aparece (y una prueba «con caché tibia» escrita con él no distingue nada: la mutación no caía); aparece con
  `try/except` o con `assertRaises(UserError)`. Para probar el caso tibio hay que usar `try/except` y exigir el mensaje de la regla, no el
  del core. Las pruebas de `test_transaccion_de_pago.py` llaman a `self.frio()` y la de `create` mide las dos cachés.
- **Quien cobra tampoco crea transacciones por su cuenta en el core:** crear una `payment.transaction` lee `payment.provider` (solo
  administrador). La regla nueva niega el `create` a quien no cobra y no le quita nada a Caja/contabilidad: ya no podían crear.
- **Comparar el monto para decidir si un cobro suelto es «de este pedido» NO es seguro:** un anticipo de otro pedido y un cobro parcial de
  este se ven igual, y «suelto ≥ total» dejaría pagar justo el caso que duplica dinero. Quedó como texto (el pendiente dice las dos salidas) y
  nota en YAPPY.md §14. Arreglarlo de verdad exigiría que el cobro suelto diga a qué pedido pertenece.
- **A la clienta no se le afirma lo que no se sabe:** «tu pedido ya figuraba como pagado» solo cuando hay una factura del pedido con pagos
  u otro cobro en línea hecho; con solo un cobro suelto, «encontramos otro pago a tu nombre y el equipo lo revisa». `_dcasa_yappy_dinero_de_otra_via`
  ahora devuelve `(frase, es_seguro)`.
- **Todo texto que escribió la clienta y va dentro de una frase de instrucción para Caja** (el nombre, el celular, un valor personalizado de un
  producto) se cita con `resumen.cita`: entre comillas, una sola línea, sin comillas propias, recortado a 60 caracteres. La nota del pedido
  (`nota_de_pago`) sigue con el texto completo: ahí es información, no una orden pegada a la frase.
- **Varias corridas de Odoo a la vez, con la máquina libre:** `createdb -T <base> <copia>` y copiar la carpeta del filestore
  (`~/.local/share/Odoo/filestore/<base>`) deja una copia lista; cada mutación va en su propia copia de `addons/` y su propia base y puerto.

### Lo que enseñó contrastar el informe de ChatGPT con el código y hacer el audio y el video (2026-11-20)

- **Quién produce cada cifra del informe.** Las respuestas de Brian (el asistente del sistema, herramientas de solo lectura) alimentaron la auditoría.
  «Último acceso» de una vendedora = `res.users.login_date` (`dcasa_brian/models/herramientas_usuarios.py`): mide el **inicio de sesión**, no que
  trabaje; no prueba que no entre. El margen y la ganancia salen de `dcasa_base/models/utilidad.py` (`dcasa_utilidad`, **solo líneas con costo**) y de
  `dcasa_interfaz/models/ventas_bases.py::_ganancia_de_filas`; el «costo de ventas en cero» del informe es otra cosa (la contabilidad), no se cruzan. Las
  tasas de conversión (1.95 %, 1.05 %, 2.03 %) son atribuciones a 30 días y por periodos distintos (`dcasa_conversaciones/models/panel_calculos.py`):
  no se comparan entre sí. Los pedidos de la web entran **sin vendedora** (`website_dcasa/models/pedido_web.py`, desde 2026-10-17) y las cotizaciones del
  chatbot y de la web se cancelan solas a los 3 días (`cotizacion_dias_abierta`).
- **«Cero oportunidades ganadas»:** el CRM automático (`dcasa.juan.ajustes.crm_automatico`, por defecto encendido) solo marca «ganada» si la oportunidad
  tiene una cotización vinculada con factura **pagada** (`crm_lead.py::_dcasa_ganar_si_hay_pago`, cron cada 15 minutos). Si el interruptor está apagado o
  las cotizaciones no están vinculadas a su oportunidad, da cero aunque se venda. **Hay que mirarlo en el sistema en vivo**, no se deduce del código.
- **Mi primera lectura fue errónea** (presenté la diferencia de $129.99, el margen de 41.4 % y los «sin acceso» como fallas): se corrigió leyendo la
  conversación y el código. Antes de decirle a la dueña que un número del informe está mal, rastrear de dónde sale en el código y en lo que contestó Brian.
- **Audio y video para los jefes, sin pagar** (receta; los archivos y el guion llevan cifras de la empresa y **no** van al repositorio, que es público):
  `piper-tts` en un `venv` (`pip install piper-tts num2words`), voz `es_MX-claude-high` (Hugging Face `rhasspy/piper-voices`; el proxy de la sesión deja
  bajarla), 38 minutos de voz se generan en ≈ 5 minutos; una diapositiva por «beat» (voz + imagen), la duración de cada diapositiva = la de su audio; diapositivas
  en HTML 1920×1080 con la marca (Anton y Oswald salen de `addons/website_dcasa/static/src/fonts/`, Inter es del sistema) capturadas con Playwright; `ffmpeg`
  `concat` de imágenes + audio normalizado (`loudnorm`), `-tune stillimage -crf 28`: 38 minutos pesan ≈ 30 MB (mp3 a 64 kbps ≈ 18 MB). Trampas: los números
  hay que decirlos en palabras y **con género** (`mil trescientas sesenta y una propuestas`, `veintiún mil`) y los nombres propios con su pronunciación
  (`Brian`→«Brayan», `Odoo`→«Odú», `Yappy`→«Yapi», `ChatGPT`→«Chat Yi Pi Ti», `D'CASA`→«De Casa»); para revisar el diseño sin abrir 63 imágenes, planillas de
  miniaturas con `ffmpeg … -t 9 -vf tile=3x3 -frames:v 1` (sin `-t`, ffmpeg se queja de «más de un archivo»). No se puede **escuchar** desde aquí: la dueña confirma
  cómo suena.
- **Voz profesional por la agencia (Calendario_Marketing):** `generar_locucion` suelta admite hasta 5,000 caracteres por llamada y la primera llamada solo
  cotiza (1,118 caracteres con la voz Emma = US$0.25, ≈ US$7.30 para las 8 tandas del guion); **solo con el «sí» de la dueña** se repite con `confirmado=true`.
  No está comprobado que el audio se pueda bajar al contenedor para meterlo en el video local; quedaría por la plataforma de la agencia.
- **El contenedor «reiniciado» no siempre mata lo que corre de fondo:** tras el aviso de reinicio la batería de Odoo (un solo proceso) seguía viva y su `dropdb`
  de relanzamiento falló con «being accessed by other users» (eso evitó borrar la base en uso). Antes de relanzar algo largo: `pgrep -fa odoo-bin` y mirar la hora
  de la última línea del log. En cambio un `ffmpeg` largo lanzado en primer plano **sí** murió (código 137, archivo sin `moov`): lanzar lo largo con `nohup` a un
  archivo temporal y renombrar al terminar.

### Cloudflare

- **Un secreto nuevo del panel del Worker `dcasa` no llega a Odoo hasta que el contenedor arranca otra vez**
  (`edge/src/index.ts`: `envVars` se arma en el constructor y solo se usa al arrancar; producción no se duerme). Guardar
  el secreto en el panel no basta, y Desplegar con la **misma** imagen tampoco: el contenedor queda «no changes». Hace
  falta un despliegue con imagen nueva (2026-11-06, `RESEND_CAMPANAS_API_KEY` de Camila). Además, el nombre tiene que
  estar en la lista blanca de `variablesDelContenedor` (`edge/src/handler.ts`).
- **Pruebas con `freeze_time`: `create_date` y `write_date` NO se congelan** (2026-12-07): el ORM los pone con `cr.now()`, la hora de la
  base de datos. Una prueba que congela «hoy 10:00» y luego mezcla filas con ese reloj (el espacio entre primeros mensajes, lo gastado en
  la hora) solo pasa mientras la hora real sea anterior a la congelada; pasada esa hora fallaba, y el CI quedaba rojo hasta de un día
  para otro (CI 47889230188). `ZaCase.setUp` (dcasa_zona_ataque) ya hace que la hora de la base siga al reloj de Python
  (`patch('odoo.sql_db.BaseCursor.now', …)`); en pruebas nuevas con fechas fijas, no uses la fecha de hoy ni dependas del reloj real.
- **Un CI que se frena antes de subir la imagen no deja digest** (2026-12-07): *Desplegar* a mano pide el `imagen_digest` de una imagen ya
  subida; si las pruebas fallan, el despliegue a staging se salta, la imagen queda solo como artefacto de la corrida y no hay nada que
  desplegar. Hay que arreglar y repetir el CI completo.
- «Network connection lost.» en `reenvio_fallido` = se cortó el enlace Worker → Durable Object (el evento «stateless»
  no tiene par en `OdooContainer`); no implica que Odoo se cayó. Las lecturas se repiten en `reenviar` (2026-10-23).
- Cloudflare puede arrancar la imagen nueva con las variables del arranque anterior (`APP_VERSION` atrasada).
- `wrangler deploy` activa el Worker antes que la imagen: si la imagen falla, el Worker nuevo ya quedó.
- La app de contenedores apareció 5 veces con la imagen anterior (incidente 5): comprobar la etiqueta activa.
- Un 200 de la salud justo después del despliegue puede ser de la instancia vieja; un «sano» a segundos del corte es
  sospechoso.
- La portada sale de la copia del borde y no despierta a Odoo: la espera debe tocar `/web/login`.
- En Containers, stderr es un socket: no reabrir `/dev/stderr` por ruta.
- `CANONICAL_HOST` tiene que ser donde el sitio responde de verdad.
- **Dominio propio del Worker (`routes` con `custom_domain: true`, 2026-10-26):** `routes` se **hereda** en los
  entornos con nombre (staging necesita `"routes": []` o se lleva el dominio); con `routes` y sin `workers_dev`, wrangler
  apaga workers.dev (poner `"workers_dev": true`); no se crea si el nombre ya tiene un A o CNAME (se borran justo antes);
  el token necesita *Zone › Workers Routes › Edit* (el de GitHub, `dcasa-github-deploy`, está en *My Profile › API
  Tokens*). Cloudflare crea solo el registro DNS y el certificado.
- Las variables del panel se aplican al reiniciar; desplegar con `--keep-vars` para no borrarlas.
- `DCASA_PIN_PEPPER` y `PGBACKREST_CIPHER_PASS` nunca se rotan; si la consulta de secretos falla, abortar.
- Puerta del equipo en «1» dejó `/master` en «Not Found»: subir por pasos «0» → «avisar» → «1».
- **`/master` de producción (incidente 4), revisado el 2026-10-18:** código, variables y nombres de los cuatro secretos
  iguales en staging y producción (registros «Secretos a subir…» de Desplegar 18 y CI #196), y la ruta de producción es
  `/master` (GitHub tapó «/master» con `***` en el título del commit del CI #132: el enmascarado de secretos sirve de
  prueba sin leer el valor). Lo distinto solo puede ser la aplicación de Access de producción (dirección) o su AUD en
  `production` (lo más probable: el de staging, o la app puesta en `dcasapty.com` como decía SEGURIDAD_ACCESO §8.4). El
  rechazo del borde era el mismo 404 en «0» y en «1». Desde `a7725a2` `/master` dice el motivo (código `audiencia`,
  `sin token`…) y `/__edge/health` trae `puerta`. Guía: docs/PUERTA_MASTER.md.

- **Durable Objects y el eco de Meta (issue #24, 2026-11-07):** mientras el objeto espera un `fetch` (la Send API de Meta),
  atiende otras peticiones: el webhook con el **eco** de lo que se está mandando puede entrar antes de que la Send API
  conteste o entre una burbuja y otra. Lo que el motor necesita para reconocerlo se escribe en SQLite **antes** de enviar
  (`emitir` → `vuelo:*`), no después; lo de después (ids, mensajes) llega tarde para ese eco. Meta además devuelve el texto
  sin la negrita de WhatsApp: se compara normalizado.
- **SDK de IA 7 (`ai`): `result.response.messages` es SOLO el último paso**; los mensajes de todos los pasos (llamadas a
  herramientas y resultados) están en `result.responseMessages`. Con el primero, la pasada de corrección no veía nada.
- **Claude rechaza llamadas a herramientas en el historial si la petición no trae las herramientas**: la segunda pasada sin
  herramientas (`sinTexto`) recibe lo consultado como texto (`consultasComoTexto`); la de corrección, con herramientas, recibe
  la ronda tal cual (`rondasDeHerramientas`, sin el borrador rechazado). `test/motor/sdk-anthropic.test.ts` vigila cómo
  queda la petición.

### WhatsApp oficial (Meta)

- **Una prueba con una cuenta que tiene papel en la app o en el portafolio NO prueba nada para los clientes**
  (2026-11-12). Mientras la app no tenga acceso avanzado (revisión de la app + verificación del negocio), Meta solo manda
  los avisos de Messenger e Instagram de quien tiene papel; el 9 y 10 nov se dio por «conectado» con cuentas de los
  jefes y de la agencia, y a los clientes nunca les llegó nada (cero POST a `/webhooks/meta`). Probar SIEMPRE con una
  cuenta sin ningún papel (ni en la app, ni en el portafolio de D'CASA, ni en el de la agencia).
  **Al 2026-12-22 eso ya no pasa: los dos contestan a clientes reales.** Un agente leyó esta nota vieja, dio por roto lo que
  funcionaba y preparó un arreglo que no hacía falta (PR #183, cerrado). Lección: antes de decir que algo «no anda», mirar lo que
  pasa hoy (`buscar_conversaciones` por canal), y cuando algo se destraba, corregir la nota el mismo día.

- **«No llegó» con el código 131042 («Business eligibility payment issue») = problema de PAGO de la cuenta de WhatsApp
  Business en Meta, no del sistema ni de la IA** (2026-11-07 a 09: dos días de mensajes sin entregar sin que nadie se
  enterara). Juan escribe bien y Meta no lo deja salir; algunos clientes sí reciben (probablemente los que entran por un
  anuncio de «Enviar mensaje», que no pasan por el cobro). Se ve pasando el puntero sobre la etiqueta roja «No llegó» (el
  globito trae el motivo y el código). En business.facebook.com › Facturación y pagos › **Cuentas de mensajes** (no la
  cuenta de anuncios: se pagan aparte) D'CASA tenía tres cuentas «DCasa Pty» **sin método de pago** y una con una
  **línea de crédito prestada por Callbell**: lo más probable es que esa línea se cortara. Se arregla en Meta (tarjeta
  propia y predeterminada en la cuenta del número, saldo pendiente, información fiscal), no en el código. Lo que ya salió
  con «No llegó» no se reenvía solo. Desde el 2026-11-09, los de la cuenta (131042 pago, 131031 bloqueo, 131048 spam)
  avisan a Gerencia por Telegram una vez cada 6 h por código (`dcasa.mensaje._avisar_problema_de_cuenta`).
- **Para leer datos de producción sin la base**: Brian por MCP (solo lectura) no tiene el detalle de los mensajes; el
  motivo de un «No llegó» lo ve quien está en la pantalla (globito) o el formulario del mensaje (`error_envio`).

- **131070, «Message failed to send because another app is controlling this thread now»** (2026-11-09 desde las
  16:00, nada salía): no es del sistema. Ese día el número estaba «Conectado» y con calidad «Alta» pero **sin cuenta de
  mensajes** («Add a Messaging account»; «Messaging limits: No disponible»), probablemente porque Callbell retiró la
  suya al pedirle que quitara su línea de crédito. Meta no tiene el 131070 en su lista oficial de errores. Si sigue
  después de ligar una cuenta de mensajes propia: el «Agente de negocios de Meta» (cuando está encendido, él controla las
  conversaciones y los mensajes del cliente llegan en el campo `standby`, no en `messages`) u otra app en el número.
  Probar otro canal (Messenger) al mismo tiempo separó «Meta» de «nuestro sistema» en minutos.
- **El aviso «Quedó por enviar: el Worker no respondió» sale para cualquier fallo** (también cuando Juan respondió con
  un error de Meta): el motivo real está en la burbuja del mensaje («No se pudo enviar: …») o en
  *Conversaciones › Conexiones* › «Por revisar» (el aviso de «Probar conexión» solo muestra el primero de la lista).
- **Cambiar `META_VERIFY_TOKEN` no rompe WhatsApp**: el token de verificación solo se usa cuando Meta verifica un
  webhook (el GET); los avisos se firman con `META_APP_SECRET`. Si se pierde, uno nuevo en Cloudflare y el mismo en Meta.
- **Messenger: «(#100) Error al subir el producto» = Meta no pudo bajar el adjunto de la URL** (2026-11-09: el texto
  salía y la foto no; la misma URL firmada de dcasapty.com sí la baja WhatsApp). Juan ahora baja el archivo y lo sube
  en la misma llamada a `me/messages` (multipart con `filedata`); si no logra bajarlo, va por URL como antes.
- **El 131070 NO es una app suscrita** (auditoría del 10 nov con el Explorador de la Graph API, solo GET): `subscribed_apps`
  de la WABA 1313438470854835 trae solo «D'CASA Juan»; el número sale CONNECTED, CLOUD_API, GREEN (`name_status`
  DECLINED, `code_verification_status` EXPIRED). Los registros de Cloudflare de `dcasa-juan`: avisos POST 200 que siguen
  llegando, 404 al enviar el 9 nov 14:17–17:02 (el número «no estaba» un rato) y 131070 desde las 16:02. El 131070 es
  del «thread control» de Meta (el que trajo Meta Business Agent): el control de la conversación lo tiene un rol que no
  se ve en ninguna pantalla (el agente de Meta o un «escalation partner», p. ej. el proveedor anterior); `take` solo lo
  puede hacer el escalation partner. Se resuelve con soporte de Meta (o el proveedor anterior), no en el código.
- **131070 = la app no es la principal en el «Enrutamiento de conversaciones»** (Conversation Routing de WhatsApp,
  documentado por Meta el 2026-09-23; guías de Cliengo y respond.io, 2026-11-10): solo el dueño del hilo envía; los demás
  reciben 131070 «incluso con el hilo libre». **Quitar un proveedor (Callbell) no actualiza el enrutamiento y Meta no
  elige otro principal**: se elige a mano en Meta Business Suite; no hay API pública. Thread Control (`POST
  https://api.facebook.com/business/whatsapp/phone_numbers/<PHONE_NUMBER_ID>/thread_control`, `X-API-Version: 1.0.0`,
  `{messaging_product, action: take|release|pass, to}`): `take` solo para el «socio de escalamiento» (si no, 2494191).
  El webhook `standby` NO trae `value.messages`: trae `value.standby.{messages|message_echoes|statuses}` (y los
  contactos dentro de `standby`); viene apagado hasta que el negocio da «visibilidad en espera», y Meta pide no
  contestarlo. `messaging_handovers` (`control_taken`/`control_passed`) va solo a la app que PERDIÓ el control. Juan 17
  pide el control al recibir 131070 y anota todo esto en el registro sin datos de nadie.
- **Después del 131070, «salir» volvió antes que «entrar»** (10 nov): un envío desde el Explorador de la API Graph con la
  app «D'CASA Juan» llegó al celular, pero los mensajes al número (doble palomita) no llegaban al webhook. Volver a
  suscribir la app a la WABA (`POST /<WABA>/subscribed_apps`, sin parámetros; no borra nada) hizo que Meta volviera a
  llamar al webhook. Soporte de Meta (chat): tras cambiar de proveedor, el número tarda **hasta 7 días** en
  desvincularse de la app y del activo anterior. El proveedor anterior (Callbell) propuso eliminar el número y volver a
  registrarlo: último recurso (SIM, PIN de dos pasos, se pierden límite, calidad y plantillas).
- **El arreglo del 131070 fue «redireccionar conversación»** (10 nov, tarde): con una cuenta ADMINISTRADORA del
  portafolio (la de BukoFlow no lo veía), en Meta apareció el botón «redireccionar conversación» (el Enrutamiento de
  conversaciones); se mandó a «D'CASA Juan» y se eliminó a Callbell. Volvió todo al momento. Lección: cuando una app
  recibe 131070, buscar primero quién es la principal en el enrutamiento, con un administrador del portafolio.
- **Para ver si Meta llama al webhook**: Cloudflare › Workers › `dcasa-juan` › Registros, filtrar la ruta
  `/webhooks/whatsapp-cloud` (método, hora y código; nunca copiar números ni textos). Las palomitas de un envío llegan
  como 2–3 POST seguidos; un mensaje del cliente, como uno.
- **Messenger/Instagram en la app de Meta** (2026-11-09): la cuenta de Facebook necesita **control total** de la página
  (con acceso parcial sin «Mensajes» la página no aparece al conectar); en «Generar identificadores de acceso» salen
  también otras páginas de esa cuenta (no suscribirlas); Instagram da «Invalid Scopes: instagram_manage_messages,
  instagram_basic» hasta agregar esos permisos en «Permisos y funciones»; y el caso de uso «API de Instagram › API setup
  with Unified login» es otra cosa (otra llave, para publicar): Juan contesta Instagram por Messenger con la llave de
  la página.

### GitHub

- **Dependabot: dos PR que tocan el mismo `package-lock.json` chocan** (2026-11-06, #7 y #8 de `edge/`): se juntan a mano
  en `package.json`, luego `npm install --package-lock-only` y `npm ci`, y se prueba. Cambiar `.github/dependabot.yml`
  en `main` lanza Dependabot enseguida: al unir el PR #77 abrió los PR #78 a #81 (Juan y el puente).
- **Dependabot sube `@types/node` a la mayor más nueva (26), no a la del runtime (Node 22 en CI, contenedor y despliegue)**
  (2026-11-06, PR #79 y #81): con la 26 el typecheck falla (`URL` y `Buffer` chocan con `@cloudflare/workers-types`).
  Se deja en la última 22.x; el PR de grupo queda abierto solo con eso hasta un `ignore` de `@types/node` (semver-major)
  en `dependabot.yml`. Para el grupo «ia» de Juan, la prueba que avisa es `juan/test/motor/sdk-anthropic.test.ts`
  (pasa por el proveedor real de Anthropic con un `fetch` falso; las demás usan un modelo de mentira).
- **`up-media.yml` corre con todo push a `main` que toque `up media/**`** y puede subir a `main` un commit propio
  («[skip up-media] [skip ci]») que reescribe `RESUMEN.md`. Un *squash* con «[skip ci]» en el título no lo dispara. Si
  aparece ese commit, la rama se pone al día con un `merge` normal, no con `-s ours`.
- **Un PR que trae commits ya unidos por *squash* sale «con conflictos»** aunque el contenido sea el mismo (2026-10-18,
  PR #56 tras el #55). Si `git diff origin/main <punta probada del lote anterior>` está vacío, unir `main` en la rama
  con `git merge -s ours origin/main`, comprobar que el árbol sigue igual al probado (`git diff --quiet HEAD <sha
  probado>`) y desplegar con ese `app_version`. Mejor aún: reiniciar la rama a `main` después de cada despliegue.

- `app_version` tiene que tener imagen en el registro: el SHA de la rama que construyó el CI, nunca el del *squash*.
- Nunca inventar ni «completar» un SHA: copiarlo del PR o del run.
- La cuota de artefactos se llena: «Limpiar copias temporales» y esperar 6-12 h a que GitHub recalcule.
- «Required reviewers» no se usa (cuando se decidió, el repositorio era privado y el plan no lo daba; es público desde
  el 2026-10-13): producción solo a mano desde `main`, con la receta de [DESPLIEGUE.md](DESPLIEGUE.md#la-receta-de-producción).
- `rerun_failed_jobs` da 403 mientras el run sigue en curso.
- El runner usa shellcheck 0.9 (SC2317 en funciones de `trap`).
- El CLI `gh` existe en la máquina (2026-11-06) y sirve para leer (runs, tiempos de cada job: `gh run view <id> --json
  jobs`). Lo que escribe en GitHub (PR, unir, lanzar flujos, comentar) va por `mcp__github__*`. Un log muy largo se
  guarda en archivo y se busca con un script.
- Los avisos «Node.js 20 is deprecated» y el log del PostgreSQL de servicio son ruido, no la falla.

## Lo que enseñó «Rotación» (2026-11-22)

- **`stock.location_inventory` no existe** como xmlid en Odoo 19: la ubicación virtual de los ajustes de inventario es por empresa y producto (`producto.property_stock_inventory`). Una
  prueba que la pedía por xmlid daba `ValueError` y, peor, no probaba lo que decía (la mutación «un ajuste cuenta como llegada» sobrevivía porque la prueba moría antes).
- **`_read_group` no agrupa por un campo relacionado no guardado.** `account.move.line.move_type` es `related='move_id.move_type'` **sin** `store`: no se puede en `groupby`. Se hace un
  `_read_group` por tipo (`move_id.move_type = out_invoice` y `out_refund`) y se firman las unidades. `move_id:count_distinct` sí funciona como agregado.
- **Un 0 dentro de `(None, False, '')` es «vacío».** `0 in (None, False, '')` es `True` (porque `0 == False`): un descuento de 0 % se trata como «sin simulación». Si se quiere distinguir, comparar
  con `is`.
- **`self.env._(texto)` con `%%`:** el doble porcentaje solo vale cuando se pasan argumentos; sin argumentos sale tal cual con los dos signos.
- **Una mutación que sobrevive no siempre es una prueba mala.** La simulación de rebaja para quien no ve dinero tiene dos guardias (`_validar` y `_datos`/`_fila_para_la_pantalla`); quitar una
  no hace caer nada porque la otra cubre. Se dejó así (defensa en profundidad) y se anotó en la bitácora. Lo que sí hay que mirar es que el `ORIGINAL` de la batería dé 0 errores: una
  prueba que falla en el original hace parecer «atrapadas» a todas las mutaciones.
- **Una prueba de reparto por porcentaje necesita una cola que cruce el corte.** Con ventas de fábrica de 1, 1 y 1 unidades, el corte de 80 % y el de 99 % dan lo mismo; con 1000, 300, 150 y 50
  se distinguen (el acumulado pasa de 66 % a 86 % y a 96 %).
- **El entorno local (`.venv`) se arma sin `psycopg2` ni `python-ldap`** (compilan y fallan por falta de cabeceras): `psycopg2-binary` y el resto de `vendor/odoo/requirements.txt`. Receta en
  la bitácora del 2026-11-22.
- **El inicio de sesión de `/web/login` con el sitio instalado** tiene varios `button[type=submit]` (la lupa del buscador es el primero): para las capturas se escribe la clave y se pulsa Enter.

## Lo que enseñó «Movimiento» (2026-11-22)

- **Antes de poner un `_name`, buscar que no exista:** `grep -rn "_name = 'el.nombre'" addons`. `dcasa.movimiento` ya es el libro de puntos de Socios (`dcasa_socios`); un `AbstractModel`
  con el mismo nombre se mezcla con él y la base ni carga: `KeyError: 'partner_id'` en `setup_inverses` (un One2many cuyo inverso ya no existe en el modelo mezclado). El error sale lejos de
  la causa (al cargar el módulo, no al definir el modelo). El de comparar periodos se llama `dcasa.movimiento_productos`. Para saber si el fallo es de los cambios o del entorno: `git stash -u`,
  correr la actualización sin ellos y `git stash pop`.
- **Una prueba que no está en `tests/__init__.py` no corre y el resultado dice «0 failed, 0 error(s) of 0 tests»**, que parece verde. Siempre mirar el «of N tests».
- **`--test-tags=/modulo:Clase` es la clase exacta.** `TestMovimiento` no incluye `TestMovimientoEnElNavegador`: se corren las dos etiquetas.
- **En las pruebas de navegador, el clic cambia el estado al instante pero el DOM se pinta después.** Esperar a algo que SÍ cambie con el clic (`aria-pressed`, el `href` nuevo), no a un
  elemento que ya estaba (el aviso «sin ventas» estaba antes del clic y la prueba leyó el enlace viejo).
- **El signo del dinero en las líneas de factura:** `balance` de una factura de cliente es negativo (crédito) y el de una nota de crédito positivo. Las ventas de un producto son
  `-sum(balance)` sumando facturas y notas, sin firmar por tipo; las unidades (`quantity`) sí se firman por tipo (una `_read_group` por tipo, como en Rotación).
- **El «hoy» de una prueba tiene que salir de quien la mira** (`context_today` con el usuario de tz Panamá), no del usuario del entorno: entre las 19:00 y la medianoche de Panamá la fecha
  UTC ya es la de mañana y una venta «de hoy» cae fuera de «los últimos 30 días».
- **Un número esperado que cae en `.5` es una trampa** (`round(17.5)` es 18 por el redondeo al par, pero `5 / (2 / 7)` puede dar `17.499999…`). Las pruebas usan casos que no caen en el medio.
- **Los periodos de comparación hay que decirlos con fechas exactas en la pantalla** («del 23 oct al 21 nov»): «30 días» y «el mes» no dicen cuáles son los extremos, y si los dos periodos no
  tienen el mismo largo (meses de 28 a 31 días) se avisa en vez de normalizar en silencio.


## Lo que enseñó «Margen y rotación» y su primer CI a staging (2026-11-22, CI #386)

- **Toda hoja de estilo nueva con blancos o azules a mano necesita su versión de noche.** El modo oscuro vive en `dcasa_interfaz/static/src/oscuro/*.dark.scss` y la prueba
  `TestModoOscuroServidor.test_los_rellenos_propios_se_leen_de_noche` revisa cada regla propia (menos de 3:1 falla). Rotación y Movimiento (`dcasa_marketing`) la tumbaron en CI porque
  traían `#fff`, `azul-800` con letra blanca y pastillas de colores claros: se agregó `oscuro/rotacion.dark.scss` (superficie con `--dc-blanco`, relleno con `--dc-relleno` y
  `--dc-en-relleno`, estados con `--dc-bien/-falta/-mal` y sus fondos; la escalera de barras se da vuelta, de tenue a brillante). Misma especificidad que la regla de día: la hoja
  oscura se arma después y gana por orden. Se probó que sin el archivo la prueba falla y con él pasa.
- **Correr en local los módulos que se tocan Y los que los muestran.** Marketing y Guía pasaban, pero la pantalla vive también en el Inicio (`dcasa_interfaz`, atajo «Rotación») y en
  el modo oscuro. Antes de lanzar un CI de ~80 minutos: `-u dcasa_interfaz,dcasa_marketing,dcasa_camila,dcasa_guia --test-tags=/dcasa_interfaz,/dcasa_marketing,/dcasa_camila,/dcasa_guia,/dcasa_base`
  en una base que tenga todos (814 pruebas, unos 17 minutos). Esa corrida encontró otra falla que el CI no habría mostrado (el CI no trae `websocket-client`, así que salta las pruebas
  de navegador): `test_gerencia_ve_el_panel_completo_con_los_atajos_en_su_orden` no conocía el atajo «Rotación».
- **El registro de un job de GitHub que falla puede venir cortado** (el de #386 terminó 49 minutos antes que el job). `gh run view <run> --job <id> --log` muestra el primer
  `FAIL:`; si hace falta el resto, correr local con el mismo comando. `scripts/test.sh` cuenta toda línea `ERROR` como falla.
- **Un CI manual tarda entre 50 y 80 minutos solo en «Tests de Odoo»** (50, 74, 78 y 81 en los últimos cuatro): no es señal de cuelgue.

## Lo que enseñó la revisión independiente de Rotación, Movimiento y Margen (2026-11-22)

Un revisor sin mi contexto (con acceso de lectura y bases de prueba) encontró cuatro cosas importantes que ni mis pruebas ni mis mutaciones habían visto. Ninguna fuga de dinero.

- **`strings_to_formulas=False` de xlsxwriter NO cubre las fórmulas de matriz `{=...}`** (xlsxwriter 3.1.9 revisa `{=` y `}` aparte, sin mirar la opción). Una celda cuyo texto entero es `{=1+1}` sale como `<f t="array">`. Todo Excel armado a mano debe escribir texto con `write_string` (o con `hoja_de_solo_texto`
  de `dcasa_marketing/models/rotacion.py`, que cambia `hoja.write` de esa hoja). El nombre de prueba tiene que ser **exactamente** `{=1+1}`: con `{=1+1} algo` no es fórmula y la prueba pasa sin probar nada
  (así falló mi primera versión; ya se comprobó que sin el arreglo las dos pruebas fallan). La misma debilidad sigue en `dcasa_interfaz/models/reponer.py` (fuera de esta entrega, anotada).
- **Un `set(...)` dentro de la condición de una comprensión se vuelve a calcular en cada vuelta** (`[f for ... if pid in set(Plantilla.search(...).ids)]` hacía una búsqueda por producto: 2,600 productos tardaban 8 segundos).
  Se calcula una vez antes. Una prueba de «las consultas no crecen con los productos» (`env.cr.sql_log_count` con 3 y con 28 productos) lo atrapa.
- **Lo que la documentación promete como «no se ofrece como candidato a rebajar» tiene que cumplirse en TODAS las listas**, no solo en las de días: «Margen y rotación» dejaba productos recién llegados y con pedido abierto en «Ni se mueven ni dejan margen».
  Ahora esos dos grupos no tienen cuadro y el ancla cuenta como «se vende bien».
- **Cada herramienta de Brian necesita su prueba, sobre todo si promete no dar dinero a un rol.** `rotacion_de_inventario` y `comparar_movimiento` no tenían ninguna: ahora `test_brian_rotacion_movimiento.py` recorre las claves de la respuesta de Marketing y
  busca dinero, y comprueba que los cuadros de margen y la rebaja se le nieguen.
- **Una factura se cuenta con la misma base que la lista.** Las unidades salían de los productos activos y a la venta, pero los pedidos y la gráfica salían de todas las facturas: con un producto archivado, el resumen no cuadraba. Los tres usan ahora el mismo dominio.
- Menores arreglados: fechas del año 0001 daban error 500 (ahora un mensaje; no antes del 2000), «año pasado» con un periodo de 366 días se cruzaba un día, y el cambio % de un producto con devoluciones de sobra llegaba a −166 % (ahora −100 %).
- **Cuándo pedir la revisión:** en paralelo al CI largo (80 minutos), no después. Esta llegó antes de que terminara el CI y costó cancelarlo y relanzar; si hubiera llegado después, habría costado un ciclo entero más.

## Lo que enseñó traer la ubicación desde Baby Caleb (2026-11-27)

- **Clasificar antes de copiar.** Cada archivo que cambió Baby Caleb se comparó con su versión de antes del trabajo (`34c81a0^`): igual al de D'CASA → se copia lo que quedó; distinto → solo el diff de la ubicación con `patch` y a mano lo que no entra.
  Lo que no es de la ubicación (`dcasa_correo`, `dcasa_envios`, dominio, `wrangler.jsonc`) no se trae. Los `.rej` se revisan uno por uno.
- **La voz es parte del contrato.** Baby Caleb habla de usted y D'CASA de tú: las frases fijas con ícono de Juan (`PREGUNTA_DE_INDICACIONES`…) y las que escribe Odoo tienen que coincidir. La guardia de Juan (`limpiarForma`) quita todos los emojis salvo en las líneas que copió
  de una frase de Odoo o de `FRASES_FIJAS_CON_ICONO` (también si el modelo la pega al final de la línea del precio; las que llevan «[la zona]» valen con cualquier zona).
- **Probar con el navegador instalado.** Sin `websocket-client` en el entorno, Odoo **salta** las pruebas con Chrome (287 saltadas) y nadie se entera: instalarlo y volver a correr. Para correr Odoo 19 aquí: Python 3.12, `pip install -r vendor/odoo/requirements.txt` sin `python-ldap` y con `psycopg2-binary`.
- **Dos campos con la misma etiqueta** (`dcasa_distrito` de la ubicación y `l10n_pa_distrito` de dcasa_fe_pa) dan aviso al cargar: las etiquetas de la ubicación llevan «(de la ubicación)».
- **Una prueba que falla en `main` también** (`test_03_capturas_de_referencia`, portada a 390 px) no es de esta rama: se comprobó corriéndola sobre `main` en un `git worktree` aparte (enlazando `vendor/odoo`).
- **Capturas con datos de prueba:** una base local con el archivo de envíos de prueba (`dcasa_envios/tests/datos`), una venta, y Playwright a 390 y 1280 px; correos y celulares únicos por corrida (el sistema rechaza los repetidos).
- **El mapa real no se probó** (sin claves). Lo que depende de Google queda anotado como pendiente en `PRIORIDADES.md`.


## Lo que enseñó el WhatsApp de seguimiento (2026-12-02)

- **Juan no podía escribir primero.** El Durable Object de `canal:id` nace sin identidad y solo la tomaba de un mensaje
  entrante: un `/odoo/enviar` a un cliente que nunca escribió a ese número moría con «no hay adaptador para el canal null»
  (502). Las pruebas del motor no lo veían porque el mundo falso devuelve el mismo canal para cualquier id. Arreglo: la
  ruta pasa `canal` e `id_externo` y `enviarVendedora` los fija si faltan (`juan/test/dcasa/seguimiento-qr.test.ts`).
- **Horario «todo el día» en pruebas:** `horario_fin = 24.0` falla (`float_a_hora` solo acepta 0–23.99). Usar 23.99 y
  dejar `horario_fin_domingo` en 0.0 (0 = igual que los demás días).
- **Dos fichas con el mismo celular ya no se pueden crear** (`dcasa_contactos`): para probar datos viejos, contexto
  `dcasa_sin_duplicados`.
- **Un botón de estadística al final de `button_box` queda escondido en «Más».** Si la dueña pide «un botón fácil», va
  de primero (`//div[@name='button_box']/*[1]` position="before").
- **Probar módulos sueltos da fallas ajenas:** `dcasa_guia` (tareas de Nómina) y `dcasa_correo` («Ver en Mi cuenta» solo
  con `dcasa_mi_cuenta`) fallan si esos módulos no están instalados en la corrida. No son regresiones; CI instala todo.
- **Entorno local de esta sesión:** `git submodule update --init --depth 1 vendor/odoo`, venv con `python3.12`, rol
  `odoo/odoo` en PostgreSQL (`CREATE ROLE odoo LOGIN SUPERUSER PASSWORD 'odoo'`), y `PYTHON=.venv/bin/python` para
  `scripts/test.sh`. En el inicio de sesión del sitio hay tres `button[type=submit]`: usar `form.oe_login_form button`.
- **GitHub Actions desde la sesión (2026-12-03):** el proxy NO deja leer secretos ni environments
  (`/actions/secrets`, `/environments` → 403), pero SÍ deja lanzar y seguir corridas:
  `gh api -X POST repos/dcasapty/D_Casa_new_word/actions/workflows/ci.yml/dispatches -f ref=<rama> -f 'inputs[desplegar_en]=staging'`
  y `gh api repos/.../actions/runs/<id>` / `.../jobs`. No le pidas a la dueña que lo lance si lo puedes lanzar tú.
- **Varios agentes a la vez (2026-12-03/04):** el límite de uso de 5 horas los corta a medias y no avisan. Se retoman
  con `SendMessage` al mismo id (conservan su contexto); el avance se guarda con commits «En curso … [skip ci]» y se deja
  un `send_later` para después de la renovación. Dos agentes en el mismo árbol chocan si tocan el mismo módulo: el que
  cambia pantallas grandes va en un worktree (`isolation: worktree`) y se une al final con `git merge` (los choques
  fueron los de siempre: `__manifest__.py`, `tests/__init__.py`, el controlador y el `.md` del módulo). Solo quien
  coordina toca `guia.json`, la bitácora y este archivo.
- **Trampas que encontraron los agentes:** (a) una plantilla OWL no puede llamar `Boolean(...)`: usar `!!(...)`; una
  prueba de Python no lo ve, solo una en el navegador; (b) con Playwright el panel de Odoo nunca llega a `networkidle`:
  usar `load` + `waitForSelector`; (c) `--test-tags /dcasa_base:TestSuperficieRpc` corre 0 pruebas si `dcasa_base` no
  está en `-i`/`-u` de esa corrida (y nadie se entera); (d) un `HttpCase` de socios necesita `DCASA_PIN_PEPPER` puesto en
  `setUp`; (e) `cr.savepoint()` hace `flush()` y se come lo que estaba en `cr.precommit` (una misión pagada dentro de un
  savepoint dejó sin renovar las fichas del sitio).
- **La salud del Worker de Juan** (`GET /odoo/salud`) pregunta a cada canal uno tras otro (4 s + 3 s cada uno). Odoo la
  espera 12 s (`TIMEOUT_SALUD`), no menos: con 6 s un canal lento hacía decir «el QR no está conectado» un minuto entero
  (la respuesta se guarda 60 s).
- **Campos del programa de Socios protegidos (2026-12-04):** código, PIN, candado, términos y verificación del correo
  solo los escribe el sistema; estado, celular y cumpleaños puesto, solo Gerencia (`dcasa_socios/models/res_partner.py`).
  Código de otro módulo que los escriba sin `sudo()` ahora recibe `AccessError`.
- **Toda pantalla propia nueva necesita su versión de noche** (`dcasa_interfaz/static/src/oscuro/<algo>.dark.scss`; el
  manifest toma `*.dark.scss` solo). Lo vigila `TestModoOscuroServidor.test_los_rellenos_propios_se_leen_de_noche`, que
  solo corre bien con TODOS los módulos: dos agentes entregaron pantallas («Atender a un socio», el tipo de correo de
  Camila) con sus suites en verde y CI las tumbó. Antes de entregar una pantalla:
  `TEST_TAGS=/dcasa_interfaz:TestModoOscuroServidor scripts/test.sh dcasa_interfaz,<tu_módulo>`. Receta: relleno azul →
  `var(--dc-relleno)` con `var(--dc-en-relleno)`; blanco puesto a mano → `var(--dc-blanco)`; cabecera →
  `var(--dc-cabeza)`; letra sobre amarillo → `var(--dc-en-amarillo)`.
- **`MemoryError` en CI al compilar una plantilla (corrida 47285287826):** Odoo le pone al proceso `RLIMIT_AS` =
  `limit_memory_hard` (2.5 GB virtuales de fábrica) también en una corrida de pruebas. Con ~7,900 pruebas en un solo
  proceso se llegó al tope y falló UNA prueba al azar (la siguiente pasó). `scripts/test.sh` corre ahora con
  `--limit-memory-hard=0`. Si vuelve a salir un `MemoryError` suelto, no es la prueba: es el tope.
- **Una llave de contexto de seguridad en dinero lleva siempre un objeto, nunca `True` (2026-12-04).** Por RPC
  (`/web/dataset/call_kw`) quien llama manda el `context` que quiera (`recs.with_context(context)`), así que una llave
  `dcasa_aplicando_premio=True` la fabrica cualquiera: una vendedora saltaba el tope de 10 % y la línea del premio, y
  Caja deshacía el cobro sin quitar los puntos. Se usa el centinela de `dcasa_socios/models/seguridad_dinero.py`
  (`PERMISO = object()`, se compara con `is`; el JSON no puede fabricarlo), como ya hacía `dcasa_base/enlace_factura`.
- **La revisión adversarial sí encuentra cosas (2026-12-04):** tres revisores independientes (puntos y dinero; acceso
  y PIN; premios y correos de Camila) sobre lo que ya tenía 7,933 pruebas en verde dieron 2 ALTOS de dinero/acceso y ~25
  medios/bajos. Dos tomas de cuenta con solo el celular (correo de otra persona verificado por el atacante; ficha de la
  tienda con correo corregible), un enlace de un solo uso que el JSON devolvía a quien atendía, y una nota de crédito
  anterior al pago que no descontaba nada. Moraleja: las pruebas del propio autor prueban lo que el autor pensó. Un
  cambio que toca dinero, permisos o Socios no sube a producción sin ese paso (LEEME_PRIMERO §2).
- **`str.isdigit()` acepta «²»** y `int('²')` lanza `ValueError` (500 en la ruta). Antes de un `int()`:
  `.isascii() and .isdigit()` o `try/except`.
- **`hmac.compare_digest`/`consteq` con texto no ASCII lanza `TypeError`** (500 en unos casos y 200 en otros: un oráculo de
  celulares). Compara bytes (`.encode()`).
- **Videos animados (Calendario_Marketing): la `pausa` de una escena corta la voz (2026-12-04).** El motor mete esos segundos
  de silencio en el punto donde empieza la primera palabra de la escena siguiente según sus tiempos, que van ~0,1 s
  tarde frente al sonido real: el silencio cae DENTRO de la palabra («E…s la Full», «pa…ra que esta», un hueco de 0,5 s a
  media frase). La dueña lo oyó como «la narración se corta». Medido bajando la locución y el mp4 y alineando su
  envolvente (el audio del mp4 debe coincidir con la locución con desfase 0,00 s; con `pausa` no cero se ve +0,5 s,
  +0,7 s… a trozos). Arreglo: `pausa: 0` en todas las escenas menos la última (la del cierre cae después del último
  sonido y no corta nada); cambiar solo `pausa` o las capas no obliga a pagar otra voz (`aprobar_video` lo dice).
  Con `pausa: 0` una escena de una o dos palabras dura menos de 1 s: el título entra con `golpe` en la palabra 0 o 1.
- **Un video que dice «desde $X» debe mostrar la cama desde el primer cuadro (2026-12-04).** Fondo crema con el precio
  no vale: la dueña lo rechazó. Primer cuadro = foto de la cama (contenida, bajada para dejar pared limpia arriba) con
  el precio arriba en tinta, entrando con la voz (guion en 3 piezas: «cama … desde», «$…», «+ ITBMS»).
  «Antes costaba $Y» solo se dice con un precio anterior comprobado (ventas anteriores a la rebaja); el sistema no
  guarda el historial de precios. Para las 6220 no hay venta anterior: se le pregunta a la dueña.
- **La voz no deletrea direcciones ni siglas (2026-12-04).** «de casa pe te i punto com» salió «dcasapetei» y hubo que
  pagar otra voz. El habla se escribe como suena: **«de casa pitiguay punto com»** (PTY a la panameña), **«Yapi»** (Yappy),
  **«de casa»** (D'CASA); en pantalla va DCASAPTY.COM / Yappy. Cambiar una palabra del habla = voz nueva; cambiar solo
  `capas`, `transicion` o `pausa` conserva la ya pagada. Está en la skill `videos-dcasa` (regla 13) y su copia instalada.
- **Videos con la plataforma grabada (2026-12-04, `.claude/skills/videos-dcasa/plataforma/`).** Método: base Odoo local
  con el catálogo real espejado (`bajar_prod.py`, `espejo_catalogo.py`), usuaria de ejemplo, Playwright de Node (no hay
  Playwright de Python) con CDP screencast a 390×560 y `deviceScaleFactor = 1080/390`, y un clip por escena armado con
  ffmpeg (celular sobre fondo crema/tinta) que entra al guion como capa `video` a pantalla completa. Trampas: (a) el
  servidor local necesita `DCASA_PIN_PEPPER` o el registro dice «El programa aún no está listo»; (b) tocar «Agregar»
  antes de 800 ms abre la foto en grande: usar `tocar` (touch) y esperar; (c) la tarjeta solo sale al enlazar el
  método de pago de prueba con llaves falsas, y «Pago en la tienda» solo después de pasar por `/shop/checkout`; (d) la
  capa `caja` de video es demasiado chica y la `video` oscurece por defecto: `encuadre:"completo"` y `oscurecer:0`;
  (e) `revisar_video` ignora `sale` y avisa «GRAVE: textos encimados» de más (falsos positivos): se mira en el render;
  (f) si lo que se ve va 0,5 s tarde respecto a la voz, se recompone el clip, no se cambia el habla; (g) el chat del
  sitio es **Andrés** (`dcasa_brian_tienda`, simulado en la toma con productos y precios reales), no Juan.
- **Subir a la galería de Calendario_Marketing:** `subir_a_galeria` → enlace de un solo uso que vale 15 min → `curl -T`
  → `confirmar_subida` (con `version_de` si rehace algo); máximo 15 enlaces por tanda. Los ids de la galería se sacan del
  mismo enlace o del `subida_id`. Cada `ver_video` devuelve el guion entero (mucho texto): usarlo poco.

## Lo que enseñó encender Meta: la política publicada era la compuerta (2026-12-05)
- **El píxel y las ventas de Meta no se pueden encender si la política publicada no trae `id="privacidad-meta"`.**
  `website._dcasa_meta_privacidad_lista` renderiza `website_dcasa.privacidad_cuerpo` y busca esa sección
  (`SECCION_PRIVACIDAD`). La dueña dijo «ya debería estar en producción, solo falta el número»: lo que faltaba era el
  texto. El catálogo (`dcasa_meta_catalogo`) no tiene esa compuerta. Hoy la sección vive en
  `website_dcasa/views/legal_templates.xml`; si alguien la quita, Odoo vuelve a negarse a encender («Todavía no se puede
  encender…»), que es lo correcto.
- **Pruebas que suponen «sin sección» se rompen al publicarla.** `retirar_privacidad(env)` (en
  `dcasa_meta_eventos/tests/common.py`) crea una vista heredada que quita el bloque; `encender()` y las pruebas de
  «sin la sección» la usan. Al revés, `publicar_privacidad` queda para las pruebas que quieren la sección explícita.
- **El aviso de cookies enlaza a `/privacidad#cookies`, no a `#privacidad-meta`.** Solo la casilla del checkout (Ventas
  de la web) enlaza a `#privacidad-meta`. Una prueba mía lo supuso mal y hubo que cancelar un CI de 45 minutos: antes de
  afirmar un enlace en una prueba nueva, mirar el HTML real.
- **La fecha de la política solo avanza.** `PAGINAS_LEGALES['/privacidad']['actualizado']` (website_dcasa) se mueve al
  cambiar el texto; las pruebas de otros módulos comparan fechas (`_fecha(a) >= _fecha(b)`), nunca el texto literal.
- **Un módulo nuevo tiene que entrar en `ODOO_MODULES`** (`docker/entrypoint.sh`) (2026-12-07): la Zona de Ataque
  subió a producción sin instalarse y su menú no apareció; las pruebas (que instalan todo con `scripts/test.sh`) no lo
  notaban. Ahora `scripts/tests/test_modulos_de_arranque.py` (en el lint del CI) falla si falta uno. Al revisar staging,
  **abrir el menú nuevo**, no solo la salud: la salud estaba en verde y el módulo no existía.
- **Unir a `main` puede quedar negado por el clasificador del modo automático** (2026-12-07): marcar el PR listo y
  hacer el *squash* por `gh api …/pulls/N/merge` se rechazó como «acción destructiva» aunque la dueña había dicho «vamos
  a producción». No se insiste ni se rodea: se le explica y ella une el PR desde GitHub («Ready for review» → «Squash and
  merge»); después el despliegue con `desplegar.yml` sí se pudo lanzar. Ojo: así el título no lleva `[skip ci]`; esta
  vez no abrió CI en `main`, pero hay que mirar y cancelar si aparece.
- **Un CI nuevo en la misma rama: cancelar el viejo antes** (`gh api -X POST …/actions/runs/<id>/cancel`) o se pisan en
  staging. El `imagen_digest` para Desplegar a producción sale del log del paso «Subir la imagen probada al registro»
  del job de staging (`REF_DIGEST: registry.cloudflare.com/…/dcasa-odoo@sha256:…`), **no** del `IMAGEN_ID` ni del
  digest del artefacto. El PR con `[skip ci]` no abrió CI extra esta vez (puede variar: mirar y cancelar si aparece).
- **Meta nunca ha hablado con el Meta real.** Todo está probado con respuestas falsas. El primer «Enviar evento de
  prueba» es la prueba de verdad; la lista «Sin verificar con Meta» de `META_EVENTOS.md` es lo que se comprueba ahí.

## Lo que enseñó el video de gracias con el clip de la dueña (2026-12-06)
- **Un clip suyo sin habla (evento, tienda) se arma como video animado con capa `video`**, no con la receta `editar-video-grabado` (esa es para gente hablando a cámara). El audio original se deja apagado (`sonido:false`). Pasos: pasar el clip a H.264 sin audio, subirlo, una frase por toma (mirando el clip cada 0,5 s para que lo que se dice caiga con lo que se ve), crear con cortes provisionales, generar la voz, fijar `desde`/`hasta` con `tiempos_locucion`, cierre de marca con las piezas de `galeria_ids.json`.
- **Antes de ligar un video a una publicación, mirar `ver_cola` («SALIERON»).** `ligar_video`/`renderizar_video` con un `publicacion_id` ya publicado cambia los medios de esa ficha en el calendario y no hay herramienta para ver ni devolver los de antes (`ligar_video` con id vacío desliga pero «no quita el mp4 del post de antes»). Una idea escrita en el calendario con fecha pasada puede ser una publicación ya publicada: crear una nueva (`crear_publicacion`) en vez de reutilizarla. Tampoco guardar `guion`/`forma_gancho` en una ficha ajena sin necesidad.
- **La dueña no quiere el video oscurecido ni el sonido de transición automático** (suena «como un grillo»). Para que el texto se lea sobre las tomas: **difuminar la franja de arriba del clip** antes de subirlo (`ffmpeg … -filter_complex "[0:v]split=2[o][b];[b]gblur=sigma=26:steps=2[bl];color=c=black:s=1080x1920:r=30,format=gray,geq=lum='255*clip((0.33-Y/H)/0.23,0,1)'[m];[bl][m]alphamerge[blm];[o][blm]overlay=shortest=1:format=auto,format=yuv420p[v]"`), `oscurecer: 0`, y a las letras una sombra suave horneada fuerte (alfa 0,9, dos pasadas). Las transiciones se suenan con `sonido_video colocados` (`swipe-velvet`, `swish-soft`, `volumen: -10`): con lista, los automáticos callan. La skill sugiere oscurecer; la dueña lo corrigió para estos videos con clip suyo, pero **no se le cambió la skill** (ella no lo pidió).
- **Con la skill se usa; no se le agrega ni se le «enseña» nada sin que la dueña lo pida** (2026-12-06: «yo no te he dicho nada que aprendas, sino que utilices la skill»). Lo aprendido va en CONTEXTO_AGENTICO, no en `.claude/skills/`.
- **La transición `cortina` pinta un paño azul de marca a pantalla completa** aunque se le pase `color`: rompe «azul y amarillo solo en el logo». Para entrar al cierre, `zoom`.
- **`revisar_video` pide que el clip dure ≥ voz + 0,5 s** («se quedaría quieto en su último cuadro»): `hasta` = inicio + voz + 0,55. Los cortes definitivos se ponen después de `tiempos_locucion`; cambiar solo `capas` no pide voz nueva.
- **Mirar el mp4 final, no solo `ver_escenas`:** esa hoja pinta las tomas como cuadro negro con «Video». Las frases cambiadas de toma, las letras doradas perdidas sobre fuegos dorados y el paño azul solo se vieron en una hoja de cuadros del mp4 bajado (`ffmpeg -vf fps=1,scale=216:-1,tile=5x5`).
- **Entorno de piezas:** el `venv` con `--system-site-packages` trajo un Pillow del sistema roto (`cannot import name '_imaging'`); crear el venv limpio (`python3 -m venv venv && pip install pillow numpy`).
- **Costo de la voz:** `generar_locucion` pide «sí» a la cifra exacta. Aquí se tomó «hazme el video… con todo la voz» como el pedido (≈ $0,09) y se avisa al entregar; si la cifra fuera mayor, preguntar antes.

## Lo que enseñó el cuestionario de la Zona de Ataque (2026-12-06)
- **Las preguntas a la dueña van en el chat, no en un artefacto** («preferiría que me preguntaras aquí mismo, no en un artefacto»). `AskUserQuestion` admite 4 preguntas por llamada y 4 opciones por pregunta: **3 opciones + «No entendí»** (y «Otro» lo pone la herramienta). Para varias respuestas, `multiSelect`. Para no perder lo contestado cuando se reinicia el contexto, **anotar cada ronda en un archivo del scratchpad** (`respuestas_za.md`) junto a la siguiente pregunta.
- **Cuando contesta largo («Otro»), no es un «no sé»:** trae reglas de negocio. Resumirlas fiel, anotarlas y hacer la pregunta de seguimiento que cierre lo ambiguo (aquí: plazo de atribución, quién cobra la venta cerrada por la Zona, qué hace el QR con las facturas).
- **Una pregunta cuya respuesta es «¿qué crees que sea lo mejor?»** se contesta con una recomendación corta y se vuelve a preguntar con la recomendada primero; así lo hizo la dueña con «qué ve la vendedora al abrir el chat».
- **Antes de dar por buena una respuesta, cruzarla con el código/docs:** «el QR es exclusivo de la Zona» chocaba con que hoy las vendedoras contestan en el QR y mandan **facturas sobre todo por el QR** (`docs/SEGUIMIENTO_QR.md`). Se contó el choque y se preguntó; salió una excepción acotada (facturas y entrega de lo que la Zona cerró).
- **Una respuesta puede contradecir un freno de seguridad hecho a propósito** («sin tope» frente al máximo de 15 personas nuevas por día del puente). Se respeta la decisión de la dueña (es suya), se deja **escrito como riesgo aceptado** y se deja el tope como ajuste vacío, con el botón rojo como protección; no se calla.
- **Cifras de negocio de fábrica: ninguna** (porcentaje de comisión de la Zona, descuento máximo, topes): quedan vacías hasta que la dueña las ponga en Ajustes, con versión y vigencia hacia adelante, como el programa de vendedores.

## Lo que enseñó el relevo de la Zona de Ataque (2026-12-07)
- **`freeze_time` no congela `create_date`**: la base la pone con la hora real de PostgreSQL (`cr.now()`). Una prueba que cuenta por `create_date` la fija con un `UPDATE` en SQL (tras `flush_all()`, y luego `invalidate_all()`). Y la fecha tiene que caer **dentro** del periodo que se mide: «antes de la Zona» es el periodo del mismo largo que termina el día anterior al inicio.
- **Los avisos que salen «después del commit»** (`cr.postcommit`) no corren en las pruebas. El ayudante `entregar_avisos()` (`tests/test_cierre_comun.py`) corre solo los de la Zona (`_za_avisar_despues`) y los saca de la cola; correrlos todos dispara callbacks viejos de otros módulos (un `MissingError`).
- **Un agente de IA escribe en la Zona solo por el MCP**: `_za_quien(..., escribe=True)` en **todo** lo que escribe o envía (pago, factura, cotizar, quitar línea, ráfaga, comprobante, cerrar). Antes, solo `za_enviar` lo exigía y un agente podía mandar el pago o la factura llamando la API directo. Leer (`za_tarjeta`, la cola) sigue permitido aunque los agentes estén en pausa. En pruebas: `self.por_el_mcp(agente)` (crea una `brian.accion` con `brian_accion_sistema=True`).
- **Una venta creada por un proceso del servidor** (dueño = superusuario) no es «de otra vendedora»: si no, el cierre de la Zona la rechazaba.
- **Cada override nuevo de `create`/`write`/`default_get` va a la lista blanca de `TestSuperficieRpc`**, con su motivo; un mixin (`dcasa.za.protegido`) cuenta una vez por cada modelo que lo hereda.
- **Capturas de «antes»**: con un `git worktree` del commit anterior al rediseño (o del commit actual con solo la vista vieja) y la ruta de `vendor/odoo` del repositorio principal en `--addons-path`; dos `-u` a la vez sobre la misma base chocan por candado: una base por corrida.
- **Un valor rechazado por un `@api.constrains` se queda en la memoria del registro** y vuelve a saltar en la siguiente asignación de la misma prueba (el mensaje que sale es el del campo viejo). `invalidate_recordset()` no sirve: primero vuelca lo pendiente. Cada intento rechazado va en su `with self.assertRaises(...), self.env.cr.savepoint():` (en pruebas sí; nunca alrededor de un envío real).
- **La corrida completa necesita todos los módulos instalados** aunque las etiquetas de prueba se limiten: si falta la Guía o «Mi cuenta» de Socios, fallan en masa pruebas que no tienen nada que ver. Instalar todo (`find addons -maxdepth 2 -name __manifest__.py`) y limitar con `TEST_TAGS`. Tarda unas 3 h con 4 CPU; un reinicio del contenedor la corta y apaga PostgreSQL (`service postgresql start`).
- **Una prueba vieja que choca con una decisión ya tomada se pone al día, no se cambia el código**: p. ej. «con los agentes en pausa el agente no lee» contra la regla de Brian (la pausa frena lo que escribe; las consultas siguen).
- **El CI falla aunque todas las pruebas pasen si queda una línea `ERROR` en el registro** (`scripts/test.sh`). Una prueba que rompe algo a propósito y el código lo registra con `_logger.exception` la captura con `self.assertLogs('<logger>', 'ERROR')` (o `mute_logger`). Mirar `grep -E '^[0-9-]+ [0-9:,]+ [0-9]+ (ERROR|CRITICAL) '` en el registro local antes de lanzar el CI.
- **Para hallar la corrida que uno lanzó, filtrar por `event=workflow_dispatch`**: `actions/runs?branch=…&per_page=1` puede devolver la del PR (evento `pull_request`), y cancelar «esa» deja viva la manual. Dos corridas manuales de la misma rama comparten grupo de concurrencia y **no se cancelan entre sí**: la segunda queda «pending» hasta que termine la primera.
- **La exportación de registros del Worker `dcasa` cuenta cada petición DOS veces** (la entrada del Worker, sin
  `entrypoint` o `JuanEntrada`, y `OdooContainer`) y se corta en 2000 eventos (1000 desde el cuadro de descarga del
  panel: pedir ventanas de 2–3 minutos). Para saber qué gasta, sumar `wallTimeMs` por `event.path` solo de
  `OdooContainer` y dejar fuera `/websocket` (conexiones largas, no CPU).
- **La cuota gratis de vCPU de Containers se gasta al empezar cada ciclo de cobro**: la barra «púrpura» del costo sube de
  golpe esos días sin que el uso se haya triplicado (2026-12-07 se le dijo mal a la dueña que se triplicaba; era ~30 %).
- **Un día que se compara con otro día tiene que ser del mismo reloj.** Caja anota los cobros con el día de Panamá y
  `pasado_en` se guarda en UTC: comparar `pasado_en.date()` con la fecha del cobro rechazaba, de 7 p. m. a medianoche,
  un cobro de esa misma noche («se pagó antes de que el cliente pasara a la Zona», `_za_pagada_despues_del_pase`). Se
  vio porque una prueba de navegador de la Zona fallaba solo de noche (2026-12-08). Las fechas de negocio se pasan a la
  hora de Panamá con `horario.a_local(...)` antes de tomar `.date()`. Si una prueba falla solo a ciertas horas, buscar
  primero un `.date()` sobre UTC.
- **El puente del QR existe antes que el enlace de Juan:** después de desplegar `puente-wa`, Juan necesita el
  service binding `PUENTE` en `juan/wrangler.jsonc` (producción) y el MISMO `WA_TOKEN` como secreto en `dcasa-juan`;
  `/salud` de Juan dice `canales.whatsapp_qr.faltan` mientras falte algo (2026-12-07, PR #150).

## Lo que enseñó la campaña de Reyes Magos en el calendario (2026-12-08)
- **El precio se dice entero y con su motivo:** «Costaba $99.99, con la oferta de Reyes Magos te queda en $89.99», en
  pantalla y en la voz. La dueña corrigió dos veces: primero faltaba el «costaba / te queda» («la gente tiene que
  entender que te costaba tanto y ahora te queda en tanto»); luego «precio de Reyes» no se entendía («nadie entendería
  esa analogía»). En una campaña de temporada **el gancho nombra la ocasión** (Reyes Magos) y todo dice «Oferta de
  Reyes Magos». Cambiarlo obligó a pagar otra voz para los 4 reels (≈ $0,56): la frase de precio se decide antes de la
  primera voz.
- **«Costaba» = precio de hoy en el ERP; «te queda» = el del PDF de los jefes.** Los precios de oferta no estaban en el
  ERP ni en el catálogo del calendario, y el calendario avisa en cada publicación que «el precio no está en su
  catálogo». Es esperado: se explica en la `nota_interna` y se le dice a la dueña que cargue los precios en el ERP
  antes de que salga la campaña (si no, Juan, el sitio y la caja dicen otro número).
- **Borrador quiere decir sin programar.** Con «yo lo programo y yo lo publico» no se llama `programar_publicacion` ni
  `programar_lo_aprobado`; al final, `ver_cola` del cliente comprueba que ninguna pieza nueva quedó en la cola. Esa
  misma cola enseña lo que **ya** estaba programado en las fechas de la campaña (aquí, cinco piezas con precios de
  antes): se le avisa a la dueña; no se toca.
- **Subir lo hecho fuera del calendario:** `subir_a_galeria` (con `titulo`, `proyecto` y, si es portada, `portada_de`
  = id del mp4 en la galería) → `curl -sS -T archivo "<enlace>"` (vale 15 min, una vez) → `confirmar_subida` con
  `publicacion_id` y `como:"portada"` para la portada de un reel. Las láminas de carruseles y posts se suben
  sueltas y se ponen de una vez con `poner_en_publicacion` (`post_id` y `archivo_ids` en el orden de las láminas). La portada de un reel: un cuadro del mp4 cuando ya
  está todo el gancho en pantalla (`ffmpeg -ss <t> -frames:v 1 -q:v 2`), mirado antes de subirlo.
- **Textos de cada publicación:** `ficha_de_textos` por publicación da los ids de `forma_gancho` y lo que el código ya
  decidió; se guardan con `editar_publicacion` (texto, hashtags, guion en el formato de la agencia, `nota_interna`) y
  se corrigen los avisos que devuelve.
- **El golpe automático de efectos puede tapar la voz.** En dos reels `escuchar_video` marcó un impacto encima de una
  palabra: con `sonido_video` `colocados` (la lista reemplaza los automáticos) y el impacto a −1 dB en vez de +5 se
  quitó el aviso. Siempre `escuchar_video` antes de renderizar. La música de la biblioteca tiene que durar al menos
  lo que el video.
- **`medir_voz.py` puede dar un falso «corte» con frases cortas parecidas:** en el R4 emparejó «La Queen:» (0,6 s) con
  «La Full:» cinco segundos después y marcó dos «silencios metidos», aunque el trozo siguiente estaba en +0,00 s.
  Se comprueba correlacionando ese trozo de la locución con el audio del mp4 cerca de su sitio (salió 0,91 a 0,005 s):
  si está en su lugar, la voz está entera; si no, es un corte de verdad y se vuelve a renderizar con `pausa: 0`.
- **La transición `cortina` en una paleta sin azul** (acento nogal) salió tinta y crema, no azul de marca: el paño
  sale de la paleta. Igual se mira el cuadro del mp4 en ese corte.
- **Las piezas del video se generan en `$DCASA_VIDEO_TRABAJO`** (exportarla al scratchpad), nunca dentro de la skill;
  a la skill no se le agregó nada (la dueña no lo pidió).

## Lo que enseñó subir «Brian explica Meta» (2026-12-09)

- **La descripción de una herramienta de Brian va bajo 260 letras.** `estado_de_meta` tenía 267 y la prueba guardiana
  tumbó la integración continua aquí y en la copia de Baby Caleb. Medir con `len()` antes de mandar la CI.
- **Cada subida a producción deja el sistema caído unos 13 minutos** («Esperar a que el sitio esté sano»: 10 a 14
  minutos en las últimas subidas). La del 2026-12-09 cayó a las 6 pm, en horario de tienda, y el dueño vio Odoo caído.
  Regla: avisar la hora del corte antes de lanzar y proponer la subida fuera del horario de la tienda.
- **Desplegar a mano pide `entorno` e `imagen_digest`.** El digest sale del registro del trabajo «Desplegar a staging»
  de la CI probada (línea `<sha>: digest: sha256:…`).
- **Que una venta no llegue a Meta no siempre es una falla.** `estado_de_meta` ya dice el motivo de cada factura; en
  tienda, casi siempre es la casilla «Anuncios en Meta» sin marcar. Leer ese motivo antes de auditar de punta a punta.

## Lo que enseñó «Previsualiza tu cuarto» (2026-12-09)

- **Sumar con SQL directo sobre una columna que nace `NULL` deja el total en `NULL`.** `costo_usd = costo_usd + %s` no sumaba
  nada (el gasto del mes siempre era 0 y el tope del mes jamás se habría activado). Una columna que se suma nace en 0
  (`default=0.0`) y se suma con `COALESCE(col, 0) + %s`. Se vio al mirar la fila con `SELECT` crudo en la prueba.
- **El ORM no ve lo que otra transacción escribió con SQL:** tras `_anotar` (UPDATE crudo en otro cursor) la fila ya cargada en
  la caché de la prueba sigue vieja; releerla con `invalidate_model()` antes de afirmar.
- **Un cursor aparte (`registry.cursor()`) en una prueba de Odoo necesita `self.registry_enter_test_mode()` en `setUp`**; si no,
  el cursor nuevo no ve los datos de la prueba y el `INSERT` falla por llave foránea.
- **Una reserva que ya cuenta como «llamada en curso» no se suma otra vez al revisar el presupuesto** (se cortaba una vista
  antes del tope).
- **Una vista que hereda `website_sale.cta_wrapper` ancla en `//div[@id='o_wsale_cta_wrapper']`**; el `id` no existe en
  `website_sale.product` (ahí solo se hereda `cta_wrapper`, como lo hace `product_cta_dcasa`).
- **Muse Image (Meta) no tiene máscara ni `input_fidelity`:** la fidelidad se pide en el texto y se revisa después
  (`models/guardia.py`, solo Pillow). Búsqueda web y terminal vienen ENCENDIDAS de fábrica: se apagan con `tool_enablement`.
  La misma `META_AI_API_KEY` y `META_AI_BASE_URL` de Juan sirven; el formato exacto de la respuesta se confirma con una llave real.
- **Las fotos de clientes que deben borrarse a las 24 h no van a `ir.attachment`** (R2 se borra a los 45 días para poder
  restaurar) ni a la base (cada copia las guardaría 45 días): prefijo propio `visualizador/` + cron cada hora + regla del bucket.
- **Una ruta con una clave secreta en la dirección va en `NEVER_CACHE_PREFIXES` del borde**, y un POST que gasta dinero nunca
  es repetible (`esRepetible`).

**Auditoría (2026-12-09):** las pruebas con un `_pedir` falso no vieron que el real descartaba respuestas >256 KB; toda ruta nueva que reciba cuerpos grandes debe pasar su propio tope (`max_respuesta`). Un widget (Turnstile) se prueba también en el cliente, no solo en el servidor. Valida el tamaño en píxeles antes de `Image.load()`. Sin R2, las fotos de clientes nunca caen en la base (`DCASA_CUARTO_PERMITE_DB`).

**Auditoría de diseño móvil (2026-12-09):** las pruebas por HTTP no ven la experiencia. Lo que se ve en el teléfono se prueba con capturas a 390/360/320 px y con una prueba `browser_js` que recorre el camino (`dcasa_cuarto/tests/test_navegador.py`: `fetch` y `window.turnstile` simulados). Trampas: el atributo `height` de un `<img>` gana al `aspect-ratio` (poner `height: auto`); `navigator.share` en Safari exige llamarse enseguida del toque (bajar el archivo antes); un `<form method="post" action="#">` tocado antes de que cargue el JS da 405 (usar GET a la misma página); `scroll-margin-top` para que el encabezado fijo no tape lo que se trae a la vista. Para las capturas, la base de `scripts/test.sh` se arranca con `--db_user=odoo --db_password=odoo` y `-u` del módulo si la reconstruyó otro código; las imágenes de prueba en un campo binario sin adjunto van como bytes, no base64.

**Prueba de carga y auditoría final (2026-12-10):** `registry_enter_test_mode()` hace que todos los cursores de una prueba sean UNA transacción, así que una escritura en un cursor aparte que apunta (llave foránea) a una fila que la petición aún no confirma pasa en las pruebas y **falla siempre en el servidor de verdad** (en «Previsualiza tu cuarto» todas las vistas terminaban en «Ahora no podemos»). Regla: lo que se guarda en otro cursor sólo puede apuntar a filas ya confirmadas; y toda función que use cursores propios se prueba también con cursores reales (`dcasa_cuarto/tests/test_transacciones.py`) y con una prueba de carga contra un Odoo local con la IA simulada. Otras: una llamada repetible a algo que cobra se «toma» en la base de una vez (`UPDATE … WHERE estado RETURNING id`) antes de llamar; `fetch` que recibe una página de error no es «sin internet» (`respuesta.json()` falla: decir «Ahora no podemos»); `Network.emulateNetworkConditions offline` de Chromium NO corta lo que ya va en camino (para simular un corte, `page.route(...).abort()`); una imagen privada detrás de una clave compartible (el «antes») se sirve sólo a quien la subió.

**Auditorías 4 y 5 de «Previsualiza tu cuarto» (2026-12-10):** un tope de gasto que cuenta lo «en curso» como gastado no
debe disparar un apagado largo: separar «no alcanza con el gasto real» (apagar) de «no alcanza por lo que está en curso»
(esperar). Revisar el presupuesto en una transacción propia, justo antes de la llamada que cobra, no con la foto de la
petición. Antes de llamar a algo que cobra, mirar cuánto lleva la petición: si el cliente o Cloudflare ya pudieron cortar,
no se llama. En R2, la fila va antes que el objeto (el cron borra por filas). Pillow: revisar ancho, alto y su producto en
la cabecera antes de `load()`, y meter `exif_transpose` dentro del mismo `try`. Una página con un secreto en la dirección va
en la lista sin píxel y su segmento se tapa en los registros del borde aunque no tenga dígitos. Y otra vez la trampa de libsass: `min()`/`max()` con `calc()` o unidades mezcladas rompe TODO
`web.assets_frontend`; va en `unquote("…")` y cada módulo con SCSS en el sitio lleva la prueba
`test_los_estilos_del_sitio_compilan` (`_get_asset_bundle(...).preprocess_css()` sin `css_errors`; `css()` reusa la copia guardada y no ve el error).

**Pruebas heredadas en Odoo (2026-12-10):** una clase de prueba que hereda de otra (p. ej. la misma prueba a otro
`browser_size`) no corre los métodos heredados: el cargador de Odoo solo mira el `__dict__` de la clase, salvo que tenga
`allow_inherited_tests_method = True`. Sin eso la corrida dice «OK» con menos pruebas: contar las que arrancan.
## Lo que enseñó el combo de la campaña y «precios de hoy» (2026-12-09)
- **La regla de una campaña empieza a las 00:00 del día de inicio, aunque se encienda a las 2 p. m.** Una cotización
  hecha esa mañana tiene `dcasa_fecha_precio` dentro de la campaña pero su precio viejo: comparar solo la tarifa de su
  fecha con la de hoy no la ve. Lo que sí la ve: `technical_price_unit` (el precio que puso el sistema) mayor que el de
  hoy con la regla de hoy marcada `dcasa_campana`, y simular el emparejamiento con la fecha de hoy
  (`PRECIO_DE_HOY` con el centinela `INTERNO`, que no se puede mandar por RPC).
- **Al «poner el precio de hoy» la línea del envío se iba a 0**: su precio lo pone el transportista, no la tarifa, y la
  tarifa le daba 0. Toda acción que reponga precios en lote excluye `is_delivery`, `reward_id`, anticipos, secciones,
  piezas de combos de Odoo, lo facturado, otra unidad y lo puesto a mano (`_dcasa_puede_ir_a_hoy`), y corre en un
  savepoint que se deshace si el total no baja.
- **`pricelist_item_id` se guarda en caché**: si el precio depende de una fecha por línea, esa fecha va en el
  `@api.depends` de `_compute_pricelist_item_id`; si no, la prueba de «fecha vieja» pasa o falla según el orden.
- **El emparejamiento cama + colchón no puede depender del orden de las líneas** ni de con qué cama estaba antes el
  colchón. Cada regla nueva que da prioridad (la oferta primero) se prueba con las líneas en los dos órdenes y con un
  segundo colchón que compite por la misma cama, y se compara el TOTAL de la venta, no el precio de una línea.
- **Un combo de campaña puede encarecer**: el colchón con su combo de siempre más la cama con «La campaña también rebaja
  los combos» puede salir por debajo del total del anuncio (las Queen: $243.99 contra $259.99). El código cede ante el
  más barato y Brian lo avisa al ponerlo; los números del PDF no se dan por buenos sin calcular la otra ruta.
- **Capturas de antes y después de una vista que el código nuevo agrega**: bajar la base «antes» al código viejo falla
  porque las vistas nuevas apuntan a campos que ya no existen; se borran esas vistas y sus `ir_model_data` en la base de
  capturas (nunca en producción) y se vuelve a actualizar. Playwright de Python no está en el contenedor: usar el de
  Node (`/opt/node-tools/node_modules/playwright`); el login se envía con Enter (el botón es ambiguo).
- **Una revisión adversarial se repite sobre los arreglos de la anterior**: la segunda encontró un caso nuevo que causó
  el propio arreglo (la oferta primero le quitaba la cama a un combo de siempre más barato).

## Lo que enseñó subir Reyes a producción (2026-12-10)
- **Todo método público nuevo va a `LISTA_BLANCA`** de `addons/dcasa_base/tests/test_superficie_rpc.py`, con la razón de
  por qué es seguro. El primer CI de Reyes (68 minutos) cayó por eso solo: 1 fallo de 9515. Antes de empujar, correr
  `scripts/test.sh dcasa_base` con `--test-tags /dcasa_base:TestSuperficieRpc` (tarda un minuto).
- **Las herramientas nuevas del MCP no aparecen en una sesión que ya estaba abierta**: la lista se lee al conectar.
  `poner_combo_de_campana` y `poner_precios_de_hoy` no se pudieron llamar; las de lectura sí devolvían los campos nuevos.
  Salida que funcionó: una instrucción para Claude en Chrome con los 24 valores, y comprobar después cada producto por MCP.
- **El MCP corta a unas 30 acciones por minuto** (también cuentan las que fallan): no lanzar más de 25 llamadas en
  paralelo; si corta, esperar 80 segundos y seguir.
- **El carrito de la web quedó fuera de los combos a propósito (D2) y la dueña lo vio enseguida**: si una regla de precio
  existe en la cotización, preguntar desde el principio si también la quiere en el carrito y en el asistente de la web
  (Andrés tiene su propio prompt en `juan/src/tienda/prompt.ts`, aparte del de Juan).
- **El precio que viaja a una tarjeta se corta**: `brian_tienda.js` recorta `precio_texto` a 40 letras y espera que
  termine en «+ ITBMS»; el sufijo «(precio de Oferta de Reyes…; el normal es …)» lo rompía. Lo que se le añade a un
  texto que otro programa lee, se prueba también en ese programa.

## Lo que enseñó «primero la barriada» y el envío con la casa marcada (2026-12-10)
- **Un fallo de la otra tienda se prueba aquí antes de copiar su arreglo.** «El registro no existe» al sumar el envío
  con la casa marcada y la promoción vigente (Baby Caleb, 43921991) también pasaba en D'CASA: la prueba nueva
  (`dcasa_ubicacion/tests/test_envio_con_casa_marcada.py`) dio 2 `MissingError` y 1 «Record does not exist» antes del
  arreglo. Causa: `_dcasa_envio_poner` llama `set_delivery_line`, la herencia de `dcasa_ubicacion` marcaba la línea con
  el lugar del punto y sumaba la promoción, y luego `_dcasa_envio_poner` tomaba la ÚLTIMA línea de envío (la de la
  promoción) y volvía a marcar y sumar: dos líneas «con lugar», la revisión de la promoción borraba una y se leía la
  borrada. **Regla:** una herencia de `set_delivery_line` que hace algo «por su cuenta» se apaga con un marcador de
  contexto mientras otro código del mismo flujo hace ese trabajo; y «la línea del envío» nunca es `[-1:]` a secas:
  es la de envío que no es la de la promoción (`dcasa_promocion_envio_id`).
- **Marcador de contexto que no se puede falsificar por RPC:** un `object()` del módulo (`PONIENDO = object()`) y la
  comparación con `is`. Por JSON solo llegan cadenas, números y listas, así que nadie lo manda desde afuera (lo mismo
  que `INTERNO` y `PRECIO_DE_HOY` de la campaña). Una cadena en el contexto no sirve para esto.
- **Traer de Baby Caleb un cambio de Juan es traer las dos mitades y la voz.** El diff de Odoo de d0d7eba4 entró con
  `patch` (los ejemplos con lugares y fechas de la otra tienda se cambiaron por unos de La Chorrera); el prompt del
  Worker NO se copia: se escribe para D'CASA (tú, sin emojis salvo las frases fijas de `FRASES_FIJAS_CON_ICONO`, y
  cada frase nueva con ícono va a esa lista o la guardia la borra). Lo que en Baby Caleb vive junto a lo traído pero
  es otra cosa (la línea «recién devuelta», «Cerrar la venta» con enlace de pago) se deja fuera y se dice en el informe.
- **Un parámetro nuevo de una herramienta de Odoo que el Worker filtra** (`confirmada`) solo pasa si el esquema que
  publica Odoo lo declara (`esquemaDe`): así el Worker puede subir antes que Odoo sin mandarle un argumento que no
  conoce. La prueba de contrato (`juan/test/integracion/contrato.ts`) comprueba que Odoo lo declara y que no es
  obligatorio.
- **En un worktree con aislamiento, los comandos con heredoc o con `cd … && …` se rechazan.** Las ediciones largas se
  escriben como un script de Python en el scratchpad (con la herramienta de escribir archivos) y se corren con
  `python3 script <raíz>`; los comandos de git y de pruebas, uno por llamada y con rutas absolutas.
- **Pedir un dato después del precio obliga a pensar qué pasa cuando el dato contradice al precio** (revisión
  adversarial del mismo día). «Primero la barriada, la ubicación exacta después» dejaba sumado el envío de lo escrito
  aunque el punto cayera en otra zona: el punto llegaba, se guardaba y nadie volvía a mirar la línea. Ahora el punto
  manda (`_dcasa_ubic_envio_escrito_al_punto`): mismo precio, nada; otro precio y la cotización se puede tocar, se
  vuelve a poner con `_dcasa_envio_poner`; si no (pago en curso, venta confirmada, envío a mano), nota y vendedora.
  **Regla:** todo camino que guarde un punto (clip, enlace) mira si ya hay un envío de un lugar escrito y lo concilia,
  y el enlace que se manda con el envío ya sumado lleva `orden_id` para que el enlace también lo haga.
- **Una guardia del Worker por «estado» se queda corta si Odoo tiene dos formas de dar lo mismo.** «Me mudé» cambiaba
  `confirmar_ubicacion` pero dejaba pasar un `precio` con `por_ubicacion: true` (el punto de hoy): la guardia mira
  también `por_ubicacion`, corre ANTES de `tomarRespaldoDeEnvio` (si no, el precio viejo respalda cifras) y respeta el
  punto compartido en ese mismo turno. Y una regex de intención necesita sus falsos positivos en la prueba
  («ahorita no estoy ahí pero mi mamá lo recibe», «no tengo otra dirección, es la misma»), no solo los aciertos.

## Lo que enseñó el combo de la campaña en el carrito web y en Andrés (2026-12-10)
- **`_dcasa_precio_a_mano` lee `price_unit` ANTES que `technical_price_unit`.** Si la cantidad acaba de cambiar, el
  precio está por recalcularse y su cálculo escribe también `technical_price_unit`; leído al revés, se compara la copia
  vieja con el precio nuevo y la línea parece «puesta a mano» (el carrito no partía la línea de colchones al agregar el
  segundo). En Odoo, el orden en que se leen dos campos calculados juntos cambia el resultado.
- **Una copia de línea hecha por el sistema lleva `CLAVE_PRECIO: PRECIO_DEL_SISTEMA`** en el contexto: sin ella,
  `dcasa_base` la anota como un precio tecleado por el visitante (`dcasa_tocada_por_id`) y la venta sale «tocada».
- **El cron de la campaña solo trabaja cuando cambia la firma** (`_dcasa_campana_firma`). Todo lo que deba poner al día
  los carritos abiertos (aquí, el combo por cama) tiene que entrar en la firma; y en las pruebas se llama al cron una vez
  ANTES del cambio para fijar la firma vieja, si no la prueba pasa por casualidad.
- **El carrito de la web tiene muchas puertas**: `_cart_add`, cambiar la cantidad, quitar una línea,
  `_recompute_prices`, el checkout, `/shop/payment/transaction` (compara el monto con `amount_total`), la ruta exprés y
  las rutas del chat de Andrés. Una regla de precio del carrito se prueba por cada puerta, no solo por la ficha.
- **La tarjeta de Andrés cortaba el precio a 40 letras** con la nota de la campaña dentro («$99.99 + ITBMS (precio de
  Oferta de Reye»). El texto para la persona (Juan) y el de la tarjeta son campos distintos: `precio_texto` completo
  para Juan, `precio_tarjeta_texto` solo con el precio, y el normal y la campaña aparte. Un cambio en la ficha corta se
  mira en Juan, en Andrés y en la vitrina (`/dcasa/brian/v1/vitrina`), que la usan los tres.
- **Las secciones de la ficha de producto de Odoo 19 tienen un ancho máximo**
  (`--o-wsale-product-details-content-section-max-width`, 520 px): un bloque nuevo debajo de «Agregar al carrito» lo
  usa también, o sale más ancho que el resto en escritorio.
- **Las pruebas del navegador (`HttpCase.browser_js`) se omiten en silencio sin `websocket-client`** en el venv. Antes de
  dar por buena una prueba de Chrome, mirar que no diga «skipped».
- **Un bloque con controles fuera de su `<form>`** (el combo vive debajo del formulario del producto) usa el atributo
  HTML `form=` para enlazar sus botones a un formulario propio; y cuando el botón cambia de sentido («Otro colchón»), el
  texto del botón cambia también: un botón que dice «combo» sin combo es una promesa de precio falsa.
- **Para saber si una falla es de antes, se corre la clase con el código de antes sobre la misma base**:
  `git archive <commit> addons | tar -x` en el scratchpad y `odoo-bin --test-enable --test-tags=/modulo:Clase` sin
  `-i` contra la base ya instalada (minutos, no una instalación). Así salió que `TestCostoDeVigilarLasLineas`
  (`dcasa_comision_web`) ya fallaba en local con el código de antes (148 consultas contra 50): la medición del pedido de
  la página paga los cálculos pendientes (`analytic_distribution` y otros) de las líneas de los DOS pedidos que la
  prueba crea antes de medir. El combo de la web le suma 2 consultas por escritura, no una por línea.
- **`TestCitasEnElNavegador` falla cerca de la medianoche de Panamá** («Got duplicate key in t-foreach: dia-», corrida
  a las 05:01 UTC) y pasa a otra hora: es de la hora del día, no del cambio que se prueba.

## Lo que enseñó trabajar con cuatro agentes a la vez y dejar el relevo (2026-12-10)
- **El límite de uso corta a todos los agentes a la vez** y la sesión no sigue sola cuando se repone: la dueña tuvo
  que escribir «te pausaste». Al volver: mirar el estado de cada worktree (`git log`, `git status`) y retomar cada
  agente con `SendMessage` (conserva su contexto); no lanzar agentes nuevos para lo mismo.
- **Tras una pausa larga el contenedor puede reiniciarse y PostgreSQL local queda apagado** (`pg_lsclusters` → down,
  `uptime` de minutos). `pg_ctlcluster 16 main start` y avisar a los agentes que tenían pruebas corriendo. El
  scratchpad (venv) y `node_modules` sobreviven.
- **Cada agente en su worktree desde la misma base** hace que cada unión choque en los tres documentos vivos
  (LEEME, PRIORIDADES, CONTEXTO): resolver conservando las dos entradas, nunca eligiendo un lado. Si dos ramas suben
  la misma versión de un módulo, subirla una más en la unión.
- **Un CI de solo pruebas (`desplegar_en=ninguno`) sobre lo ya unido**, mientras siguen los arreglos, adelanta los
  choques entre módulos sin gastar un despliegue.
- **El aviso del hook «hay cambios sin guardar» mira la carpeta donde quedó el shell**: si quedó dentro del worktree de
  un agente que trabaja, no se guarda su trabajo a medias; se vuelve a la carpeta principal (`cd`) y se comprueba que
  la rama está limpia.
- **Para un relevo, un documento propio** (`RELEVO_<fecha>.md`) con lo pedido en palabras de la dueña, cada entrega,
  sus commits, pruebas, las rondas de revisión con hallazgos y arreglos, la receta, qué comprobar y lo que decide la
  dueña; LEEME y PRIORIDADES apuntan a él.


### La revisión adversarial del combo en la web (2026-12-10)
- **Un recálculo automático nunca toca un carrito con un pago en curso.** El monto de la transacción ya se fijó: si el
  cron de la campaña reprecia el carrito mientras el cliente está en la página de Tilopay (transacción en borrador) o
  con un pago pendiente, el pedido y el pago dejan de cuadrar. La regla vive en un solo lugar,
  `sale.order._dcasa_pago_en_curso()` (`website_dcasa/models/campana.py`: transacción pendiente, autorizada o hecha, o
  en borrador de menos de 2 horas), y la usan el cron de la campaña y el envío (`dcasa_ubicacion`). El checkout sí
  reprecia: el pago nuevo se crea con el total nuevo.
- **«Actualizar precios» en un pedido web ya enviado reprecia pieza por pieza** (`_get_update_prices_lines`): las dos
  piezas de un combo se congelan juntas o ninguna, o la cama baja y el colchón se queda en su precio de combo.
- **Un gancho heredado en dos módulos corre dos veces** (`_dcasa_validar_tope_del_pedido` en `dcasa_envios` y en
  `dcasa_catalogo`): el primero que rearma los combos lo avisa con una bandera interna de contexto (`COMBOS_AL_DIA`, con
  el centinela `INTERNO`, que no llega por RPC) y el segundo no lo repite.
- **La caché del borde se marca por la ficha que cambia, no por la que lo muestra.** El combo de la cama muestra el
  precio y las existencias de sus colchones: un cambio en el colchón marca también las camas que lo tienen en su combo
  (`_con_camas_del_combo` en `dcasa_tienda_borde/models/marcas.py`). Un campo nuevo que la ficha pinta va a
  `CAMPOS_PLANTILLA` con su prueba.
- **En Odoo 19, buscar por un Many2many le suma el `domain` del campo** (`_get_query_for_condition_value`): `search(
  [('dcasa_campana_combo_colchon_ids', 'in', ids)])` solo encuentra productos que hoy son colchones. Para saber quién
  está en la lista, se lee la tabla de la relación (con `flush_model` antes).
- **Lo que ofrecen Andrés y Juan se le pregunta al carrito**, no se calcula aparte: con un color que cuesta más
  (`price_extra`) el carrito no aplicaba el combo y la ficha corta sí lo ofrecía. `_dcasa_combo_colchones_que_aplican`
  usa el mismo cálculo que cobra.

## 2026-12-11 — Zona de Ataque sin tope: lo aprendido (contador y pausa automática)

- **«Sin tope» tiene tres capas distintas y se confunden**: (1) personas nuevas por día (`dcasa.za.ajustes.primeros_por_dia`
  para la Zona, `qr_primeros_por_dia` de Juan para las vendedoras y Sofía; 0 = sin tope, y el de Juan NO frena a la Zona),
  (2) «clientes por hora» de la ráfaga y el envío masivo (`rafaga_por_hora`; vacío = **apagados**, no «sin tope»), y (3) el
  tope duro del puente (`LIMITE_FRIOS_DIA`, 0 = sin tope). Quitar la (1) no enciende la ráfaga ni el masivo.
- **Cómo se entera Odoo de que WhatsApp bloqueó el número**: no hay aviso del puente a Odoo; Odoo pregunta (`GET /odoo/salud`
  del Worker → `canales.whatsapp_qr.detalle` empieza con «bloqueado:»). `_dcasa_qr_estado()` lo lee con la caché de un minuto y
  el vigilante de la Zona (`_vigilar_bloqueo`, cron de 5 minutos) pausa y avisa. Sin respuesta del Worker NO se decide nada (ni
  pausar ni dar el bloqueo por terminado). Si el texto del detalle cambia en `juan/src/canales/whatsappQr.ts`, hay que cambiar
  `_BLOQUEADO` en `seguimiento_qr.py` (lo ata `test_qr_estado_y_primeros_hoy.py`).
- **Un bloqueo es un evento, no un estado que se vuelve a pausar**: `bloqueo_desde` en los Ajustes de la Zona evita que el
  cron pause otra vez cuando Gerencia reanuda con el puente todavía bloqueado (si no, el botón «Reanudar» no serviría nunca).
- **El contador cuenta lo que salió, no lo que se pidió**: `dcasa.primer.contacto._enviados_del_dia` mira el estado del
  mensaje ligado (`enviado`), no el asiento; el tope del día sí cuenta también lo programado y lo que espera en la cola.
- **En las pruebas del navegador, un `<li>` nuevo dentro de `.o_za_cifras` hereda el contraste y el modo noche**; ponerlo en
  otra parte del encabezado obliga a revisar el celular de 390 px (el encabezado es una cuadrícula de 3 columnas).
- **El puerto de pruebas 8214 de las instrucciones puede estar tomado por otro agente** (`ps` con `--http-port`): usar otro.

## Lo que enseñaron las entregas del 10 y 11 de diciembre (escrito el 2026-12-12)

Cinco subidas a producción en tres días (`4dd49e5a9373`, `a31effb`, el arreglo de Muse `3941b43`, la entrega 1 `5085c7b` y la grande `8a191d62d7ea`) y una candidata (`0850797`) que todavía no sube, con hasta diez agentes a la vez.
Lo que costó tiempo y no estaba escrito:

### El disco de la sesión se llenó por los *worktrees* de los agentes
- **Qué pasó (2026-12-11):** quedaron **545 MB libres** con **38 *worktrees*** de agentes. Cada *worktree* es una copia completa del repositorio (**unos 1.1 GB**, de los cuales **994 MB** son
  `fuentes/`, los originales del catálogo): 38 copias son unos 40 GB. Se borraron los limpios (se quedaron `cand` y `tanda2`) y volvieron a haber unos 34 GB.
- **Regla:** pocos *worktrees* a la vez y **borrarlos al terminar cada tanda** (`git worktree remove`, luego `git branch -D` de su rama con permiso); las bases `agente_*` y los `node_modules`
  que cada agente deja también pesan. Cuando el dueño no ha dicho «borra», el clasificador de la sesión pide visto bueno para borrar *worktrees* o bases locales. Una salida que **no se probó**: un
  *sparse checkout* sin `fuentes/` para los agentes que no tocan el catálogo; la salida definitiva es subir los originales a R2 con `scripts/archivar_fuentes.sh` (necesita las credenciales de R2 y su «sí»).
- **La máquina de la sesión se reinicia sola** (2026-12-11, a las 05:15 y a las 06:03 UTC): mueren los procesos, el disco y las ramas sobreviven, PostgreSQL hay que arrancarlo
  (`service postgresql start`). Por eso: commits seguidos, y las corridas largas se dejan al CI de GitHub (`desplegar_en = ninguno` valida sin desplegar), no a la máquina.

### Pruebas: lo que el CI de la entrega 1 y de la grande nos enseñó
- **La entrega 1 falló 28 de 9836** (8 fallas y 20 errores, run 48674147990): (1) un método que quedó **público** porque se insertó otro encima de su `@api.private` (`dcasa.za.ajustes.obtener`: el
  decorador se fue al método nuevo); (2) un relleno de color con su versión de noche ilegible (`TestModoOscuroServidor`); (3) unas 24 pruebas viejas de la Zona que mandan dos mensajes seguidos contra la espera
  de 48/72 h; (4) dos fallos **reales**: el orden de los frenos dejaba pasar una «baja» con el mensaje de espera, y el envío masivo firmaba «soy el equipo de D'CASA de D'CASA». Regla: al insertar un método,
  mirar que no se lleve los decoradores del de abajo; una regla nueva de espera se apaga en la clase base de pruebas (`ZaCase`: `CON_ESPERA_DE_SEGUIMIENTO`, `ESCRIBIR_SIN_ESPERAS`, `FIRMA_POR_USUARIO`) y
  solo las pruebas que tratan de ella la encienden.
- **La grande falló 1 de 10262** (run 48702007581): una prueba **vieja** pedía el enlace «me interesa» que el dueño acababa de quitar. Un agente cambió el comportamiento y su prueba nueva, pero no buscó las pruebas
  viejas que decían lo contrario. Regla: al quitar o mover algo visible, `grep` de su texto o clase en TODAS las pruebas del módulo y suite completa del módulo antes del informe.
- **`tests/__init__.py` de cada módulo importa los archivos de prueba a mano:** si falta la línea, Odoo corre 0 pruebas de ese archivo y no avisa. Mirar el conteo.
- **`scripts/test.sh` también falla por una línea `ERROR`/`CRITICAL` en el registro aunque Odoo diga `0 failed`** (ya estaba en «Fallas de CI»; esta noche volvió tres veces). Una prueba que rompe algo a propósito
  y deja `_logger.exception` se envuelve en `mute_logger('<logger>')` (o `assertLogs`). Ejemplos de esos días: `test_si_enlazar_falla_la_cotizacion_de_juan_sigue_en_pie` y
  `test_puesta_en_marcha_navegador::test_si_la_puesta_falla_la_pantalla_de_trabajo_sigue_sin_aviso` (esta solo aparece con Chrome instalado: sin él la prueba se omite).
- **Las pruebas de navegador (`HttpCase.browser_js`) las OMITE el CI** (no trae `websocket-client`) **pero corren en local con Chrome y fallan**: `TestInicioTableroEnElNavegador` espera «Chatbot y web» y la plantilla
  `inicio.xml` ya dice «Chatbot, web y Zona». Nadie lo ve en el CI: antes de una entrega que toque pantallas, correr la suite del módulo en local con `websocket-client` instalado. Decisión abierta: instalarlo en el CI.
- **El reloj:** `freeze_time` no congela `create_date` de la base ni `cr.now()` (hora de inicio de la transacción). Una prueba que compara «hoy» falla si el cruce de las 05:00 UTC (medianoche de Panamá) cae
  entre el `setUp` y la aserción (le pasó a `TestLaPantalla` y a `test_consumo_de_brian`). `reloj_fijo()` (`addons/dcasa_brian/tests/common.py`) congela el reloj y parcha `BaseCursor.now`.
  **Sigue sin arreglar el cruce de MES** (`test_ronda8.TestTopesDeGasto` y `test_brian_ux.test_pastillas_de_la_administradora`): fallarán el 2027-01-01 a las 05:00 UTC si nadie las arregla antes.
- **Odoo 19, de las tandas 2 a 5:** una vista SQL (`_auto = False`) no se refresca en el caché dentro de una prueba (`env.invalidate_all()` antes de releer); `web_read_group(domain, groupby, aggregates)`; en un
  dominio un `any!` no puede ir DENTRO de un `any` (sí al revés); `sale.order.transaction_ids` tiene `groups='account.group_account_invoice'`, así que buscar por él con la vendedora da `AccessError`
  (se busca con una subconsulta como superusuario); `ir.config_parameter.set_param(clave, False)` **borra** el parámetro, por eso un `Boolean` con `config_parameter` no sirve de interruptor encendido de fábrica
  (se usa un `Selection` sí/no); y antes de nombrar un método privado nuevo, `grep` (`_dcasa_pago_en_curso` ya existía con otro sentido).
- **Los menús de Odoo no se esconden con `group_no_one`:** todo usuario interno lo tiene y `?debug=1` los muestra (así la vendedora vio Discuss, Calendario y compañía); además «Aplicaciones» pasó de `group_system` a
  `group_no_one` y dejó ver su lista de módulos a quien no debía (instalar o desinstalar no podía). Ahora se esconden por código (`ir.ui.menu._visible_menu_ids`) y una prueba guardiana exige ícono propio en toda raíz visible, para cada rol, con y sin modo desarrollador.
- **Google Analytics:** con `website.google_analytics_key`, Odoo 19 mete SIEMPRE el script de `googletagmanager.com` en el `<head>` antes de que el visitante acepte las cookies (solo marca el consentimiento como
  «denied»). Se quitó esa plantilla y se carga desde `analitica.js` solo al aceptar. Y el campo nativo de Ajustes no lo alcanza nadie en D'CASA (es del grupo «Editor y diseñador», que `dcasa_interfaz` quita), por eso
  hay pantalla propia (Sitio web › Configuración › Google Analytics).

### Muse Image (Meta): `image[N]` y el formulario
- La petición de «Previsualiza tu cuarto» a `POST /v1/images/edits` falló dos veces en producción con **400**. La guía de Meta dice «igual que `images.edit` de OpenAI», que es **multipart**, no JSON: se pasó de JSON
  con `image_url` (más `response_format` y `tool_enablement`, que la guía no documenta) a formulario con archivos (`75ab516`). Seguía el 400, y esta vez el cuerpo de Meta decía el motivo: «**image[] is not a valid image key;
  use image[N] with indices numbered consecutively from 0, in order**». Las llaves son `image[0]`, `image[1]` (`c0e4f0e`): con corchetes, índice desde 0 y en orden; no `image[]`.
- **Lo que ayudó:** que el Worker registre el motivo recortado de Meta (sin imágenes ni datos del cliente) en el aviso del registro; sin eso solo se veía «contestó 400». Los campos de más (`size`,
  `reasoning_strength`, `output_format`, que usa la app «agents-office» del dueño en JSON) **no se han probado con la llave real en formulario**: van opcionales detrás de `MUSE_EXTRAS` (vacío de fábrica) con una
  repetición sin extras si Muse contesta 400 (rama `t5-muse-firmas`; ver PREVISUALIZAR_CUARTO.md para qué medir).
- **Previsualiza tu cuarto no estaba apagada en producción:** el código y `parametros.xml` la crean «apagado» (`noupdate`), pero alguien guardó el modo en «público». «Nace apagada» es lo que dice el código, no lo que
  tiene la base: antes de afirmarlo, leer el parámetro en producción.

### Las firmas del chat interno y el marcado de asistentes
- **El chat interno** («#Agente de Programacion», módulo `dcasa_brian`, `herramientas_chat_interno.py`): lo escribe con la clave del dueño más de un asistente de IA, así que la **firma** distingue quién habla. De fábrica:
  Claude, Grok, Claude Duet (el asistente directo del dueño) y Stacy; más las que se sumen en el parámetro `dcasa_brian.firmas_chat_interno_extra` (separadas por coma; solo letras y espacios, máximo 30; las inválidas
  o repetidas se ignoran en silencio). El `enum` de «firma» se arma al listar, sin reiniciar.
- **El marcado:** lo dejado con la herramienta lleva `class="o_dcasa_nota_de_asistente"` en la negrita de la firma, y la lectura lo reconoce además por la firma en texto plano (`*Claude:*`; los mensajes de Claude Duet
  salían como si fueran de una persona). Una nota escrita a mano con una firma falsa solo **pierde** autoridad: nunca la gana. Si una firma se quita del ajuste, sus notas viejas siguen contando como de asistente.
- **Ante el cliente nunca firma un asistente** (decisión del dueño, 11 dic: «Stacy», «Claude», «Grok» y «Claude Duet» firman SOLO el chat interno; ante el cliente firma «Hillary»). Hoy lo cubre la **firma por usuario**
  de la Zona (el nombre de pila de quien atiende el caso, `_za_firma_de`) y, en la rama `t5-muse-firmas`, un filtro: si ese nombre de pila coincide, sin mayúsculas ni tildes, con una firma del chat interno, se cae al respaldo
  («Firma de la Zona» → vendedora original → «el equipo»). Todo lo que llega al cliente o a Juan pasa por `_za_firma_de` (saludo, envío masivo, `ver_caso`, tarjeta, la llave `zona.firma` y las propuestas de Sofía).

### Los frenos de Juan, de la Zona y del puente (mapa del 2026-12-11)
Una venta, un pago o un chat **nunca** se frenan por un error de estas reglas (van en *savepoint*). Orden en que la Zona decide si un mensaje sale (`dcasa.za.caso._za_enviar`, `caso_api.py`):

1. **Botón rojo / pausa** (`pausada`). La Zona también se pausa **sola** si el puente dice que WhatsApp bloqueó o limitó el número (cron de 5 minutos, `_vigilar_bloqueo`; reanudar es el botón, solo Gerencia).
2. **Frenos duros**: caso cerrado, **«No contactar»** (BAJA, «no me escriban», «no me interesa», en cualquier ficha del cliente), el equipo, «volvió por el oficial». Van **antes** de la espera: en el CI de la entrega 1 una
   baja salía con el mensaje «Espera hasta…» (nunca llegó a producción).
3. **El turno vivo** del caso (quien lo atiende) y el anti doble clic.
4. **Espera de 48 h y 72 h** entre seguimientos y **tope de tres insistencias** sin respuesta. Con «Escribir sin esperas» (encendido de fábrica) **no valen para PERSONAS**; un agente de IA conserva la espera y el tope.
5. **«Ya compró»** (cualquier factura pagada, de cuando sea): no se le da seguimiento.
6. **Frenos del QR y guardia de salida:** un solo intento por cliente (30 días), «Personas nuevas por día» (**0 = sin tope**, hoy 0 en producción), «Minutos entre primeros», «Clientes por hora» (la ráfaga y el masivo no se
   encienden sin él), el horario si Gerencia lo enciende; la guardia de salida revisa precios (con «ITBMS»), emojis y enlaces sin «[número]». Ya no se agrega la frase «responde BAJA».
- **Alrededor de la Zona:** descartar sin permiso (solo con motivo claro, nota y tope de 10 por hora), acciones por minuto del conector (30 de fábrica, hasta 120; cuentan las lecturas y también lo rechazado), alerta de
  caso sin atender (24 h de fábrica), aviso de caída del QR (2 minutos de fábrica) y estado de envío «no se sabe si salió» (`envio_incierto`: no se repite a ciegas).
- **Juan:** «Seguimientos automáticos de Juan» (interruptor) con red de seguridad (sigue si la Zona no puede atender), «Días sin volver a escribirle primero» (`qr_dias_sin_repetir`, 0 = sin espera), «ya compró», horario, cotización
  que se cancela sola a los 3 días (`cotizacion_dias_abierta`) y un límite aparte de 240 acciones por minuto.
- **El puente de WhatsApp (QR):** `LIMITE_FRIOS_DIA` (0 = sin tope, hoy así en producción por el panel y en el repositorio), ritmo humano (pensar entre 0.8 y 2.2 segundos, escribir proporcional, no más de 10 burbujas por
  minuto, 400 al día y 30 por hora por persona) y, si WhatsApp cierra la sesión (402, 403, cuenta cerrada), se queda «bloqueado» y **no reintenta solo**: lo reconecta una persona (CRM › Conexiones).
- **Plantillas de la API oficial (rama `t4-plantillas-api`, apagadas):** interruptor apagado de fábrica, solo a quien ya escribió y pasaron 24 h, no a «No contactar», una plantilla por ventana, y un tope mensual de gasto
  (US$75, calculado del libro de mensajes, no una columna de saldo).

### Las decisiones del dueño sobre los choferes (para no volver a preguntarlas)
Detalle y dónde vive cada una en el código: [CHOFERES.md](CHOFERES.md).
- **Quiénes son hoy:** solo hay tres personas (el chofer principal, que no entrega los domingos; otro, de taxi, de vez en cuando; y un tercero que no usa tecnología). Se prueba **solo con el principal**. Las vendedoras
  siguen coordinando con el chofer **por llamada**, como siempre. Los nombres y celulares viven en Odoo, no aquí.
- **Cómo llega un pedido al chofer:** asignación **mixta** (se ofrece a todos y toman uno; Gerencia y la persona de la Zona asignan o quitan; en pedidos de la web nadie de ventas asigna); **un aviso por oferta nueva**, sin grupo
  de Bodega aparte; push con **app instalable** (Android y iPhone, sin tiendas), con el botón de WhatsApp a mano como respaldo. Disponible = salida de bodega lista **y** pedido pagado completo; Bodega puede despachar sin chofer.
  Las ventas de la Zona las manda al sistema de choferes la persona de la Zona, **que es la única que manda pedidos** (cierra la venta, valida el pago, manda el pedido y avisa al chofer por WhatsApp con un enlace; las vendedoras siguen coordinando por llamada); más adelante el reparto será solo (por zona, distancia o
  chofer libre): **hoy todo cae en el único chofer**. «Capacidad del transporte» se dejó fuera. *(Cómo lo implementa la tarea H de la tanda 5, rama `t5-choferes-zona`: sin integrar y sin commits al escribir esto.)*
- **Lo que ve y lo que no:** antes de tomar, la zona, los km y qué lleva (**sin dinero**); dirección y teléfono solo al tomar. El chofer **nunca** ve facturas, chats, ventas ni su saldo. Al entregar, nota y foto
  **opcionales**; «no estuvo» y «se devolvió» con nota; viaje fallido: **Gerencia decide caso por caso**; «se devolvió» solo **avisa** a Bodega y Gerencia (no mueve inventario ni dinero).
- **El cliente:** al inicio solo en **«Mi cuenta»** (preparando / en camino / entregada / no pudimos entregarla), sin nombre ni teléfono del chofer y sin aviso por WhatsApp todavía. El cliente debe saber **siempre** que el pedido
  a domicilio sale en máximo 1 o 2 días y que ventas lo contactará (frase en la rama `t5-web-plazo`).
- **El dinero:** cada envío por pagar queda ligado al chofer que lo llevó (`dcasa_choferes_cuentas`); el saldo lo ven Administración, Gerencia y Contabilidad, **nunca el chofer**; no cambia cuándo nace la deuda ni se paga
  solo (solo se **propone** el chofer en «Pagar al chofer»). La cuenta contable de los envíos por pagar sigue esperando a la contadora, así que esa parte está apagada.

### Del despliegue
- **`app_version` = el commit PROBADO, no el del squash (otra vez):** el 2026-12-11 el run 48700662930 falló en `wrangler deploy` con `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE` por pasar el SHA del squash. Producción
  siguió sana porque el error ocurrió antes de aplicar; se relanzó bien (48700915492). El `imagen_digest` sale del `DIGEST:` del **resumen del job de staging**, no del job de la imagen; el job «Esperar a que el
  sitio esté sano» de staging puede pasar de 17 minutos y es normal.
- **Un PR desde la rama sale «dirty» después de un squash anterior:** `git merge -s ours origin/main` en la rama, comprobar que el árbol de `HEAD` es el probado y recién entonces abrir el PR; y cancelar el CI que el PR abre.
- **El CI ya no tarda 45 minutos sino unos 100 a 105** (10262 pruebas de Odoo en la grande; la candidata, 1 h 41 min en total): lo que no entra al CI de la rama probada no entra esa noche, y un fallo cuesta casi dos horas.
- **Las herramientas `mcp__github__*` están retiradas y GraphQL está bloqueado:** `gh api` REST para todo (leer runs, abrir el PR, unirlo con `sha=`, lanzar flujos). `gh pr`, `gh repo view` y `gh search` fallan.
- **Caída real de Odoo en una subida:** 5 a 6 minutos medidos el 2026-12-11 (02:50 a 02:55 UTC) y 13 el 2026-12-09 a las 6 p. m., en horario de tienda (el dueño vio Odoo caído). Cada subida **reemplaza la máquina y
  restaura la base desde R2**, así que crece con el tamaño de la base (hipótesis: reducirla acorta las subidas; sin medir). Regla del dueño: **producción nunca se toca de día**.
- **Un despliegue del puente puede fallar sin que nadie se entere:** el real de las 00:21 UTC del 11 de dic (run 48680852933) falló en «Desplegar a production» con el ensayo en verde; producción siguió con el puente anterior
  y el dueño cambió `LIMITE_FRIOS_DIA` a mano en el panel. Un valor puesto a mano **no** queda en el repositorio y un despliegue desde `main` lo pisa: antes de desplegar el puente, `puente-wa/wrangler.jsonc` debe decir lo
  mismo que el panel (hoy «0», ya está).
- **Hoy no se despliega (2026-12-11):** el dueño decidió **juntar todo en una sola «entrega completa» (la candidata, la tanda 5, las plantillas y los arreglos de la auditoría), auditarla y subirla el sábado de noche**, en vez de las subidas por partes de las noches anteriores; se canceló la alarma de las 7 p. m. que iba a decidir cuál de los dos paquetes subía. La auditoría tiene cinco tareas (correctitud y seguridad,
  rendimiento y memoria, calidad de código, repo y docs, lecciones de otro repositorio) y deja los hallazgos con `archivo:línea` y gravedad.

### De trabajar con muchos agentes
- Lo que funcionó: agentes de **solo lectura** en paralelo (planes, mediciones, auditorías); agentes pequeños para trabajo mecánico; **un envoltorio** (`correr_pruebas.sh`) que limita a tres suites de Odoo a la vez en una máquina
  de 4 núcleos; una carpeta de coordinación con reglas comunes, un tablero de quién es dueño de qué archivo y **una nota por tarea** (qué cambió, por qué, riesgos, cómo volver atrás); cada agente escribe un plan de diez líneas
  ANTES de programar; commits seguidos; y **el que integra** es uno solo.
- Lo que no funcionó: lanzar 8 a 10 agentes que editan código a la vez cuando hay límite de uso de 5 horas (todos se cortan): máximo 3 a 4 que escriben. Los agentes **no editan los documentos compartidos** (se pisarían): dejan su
  nota y una sola sesión los une.
- **Cifras de terceros:** los US$0.085 por plantilla de Meta son un estimado de tablas de terceros y se rotulan «estimado» en el ajuste; nunca se presentan como dato de Meta.

### Lo que dijo Cloudflare del 8 de diciembre
El correo «robots 41 %» **no era un ataque:** ese día fue el de menos tráfico (por eso subió el porcentaje); una sola ubicación de Panamá hacía el 59 % de las solicitudes porque el panel de Conversaciones estaba abierto en varias
pantallas de la tienda (de ahí el arreglo del sondeo con la pestaña escondida). El plan de Cloudflare es gratis (el correo decía «Pro»), el 87 % de las solicitudes no se guarda en caché (las atiende el Worker) y Cloudflare **ya
comprime** en producción (`br`): lo único sin comprimir son las 4 fuentes TTF (unos 230 KB).

## Lo que enseñó el flete de la tienda web (2026-12-14)

- **Un «por cotizar» en $0 es un precio de $0 para la pasarela.** La entrega a domicilio sin precio de la tabla dejaba
  pagar por Tilopay sin envío. Cerrar una regla de cobro web exige tres puertas, no el botón: la lista de entregas
  (`_is_available_for_order`), `_check_cart_is_ready_to_be_paid` (el checkout y la compra en $0) y
  `payment.transaction.create` (cualquier pago nuevo: portal, enlace de pago, Mi cuenta). Nunca se toca un pago que ya
  existe.
- **La línea que pone el sistema tiene que llevar su marca antes de preguntar «¿la puso una persona?».** La línea de la
  entrega recién creada, sin marca y con precio, contaba como «envío de una persona» y la regla se bloqueaba a sí misma
  (`ignorar=` en `_dcasa_flete_estado`). Y en las pruebas el superusuario cuenta como «el servidor»: lo que hace una
  persona se prueba con `with_user`.
- **La hora del corte es la de Panamá**: 16:30 UTC son las 11:30 a. m. en Panamá; las pruebas usan esas dos horas para que
  un cálculo en UTC falle.
- **No sumar campos a los `vals` de otro.** Poner `dcasa_flete_web=False` dentro de cada escritura de precio rompió la
  vigilancia del carrito de `dcasa_base` (deja pasar sin huella el precio del servidor solo si `vals` trae nada más que
  precios, `PRECIO_SOLO`): el recálculo y el combo armable marcaban el carrito como tocado por el equipo. La marca propia se
  quita en una escritura aparte, y solo donde está. Correr siempre las clases de huella de `dcasa_comision_web`.

## Lo que enseñaron la auditoría a fondo y la tanda 6 (2026-12-12)

- **Una prueba que no está importada nunca corre.** Odoo solo corre los `test_*` de los archivos que `tests/__init__.py` importa, y solo los definidos en la propia clase (una clase que los hereda
  necesita `allow_inherited_tests_method = True`, o corre cero sin avisar). Dos casos reales: `test_cola_ya_escritos.py` (6 pruebas, del arreglo «Por prioridad no muestra arriba a los ya escritos»)
  y las 22 de «Cama + colchón» (`test_combo_web_selector.py` y `test_combo_web_navegador.py`), que escondían una **regresión pública en producción**. Desde ahora `scripts/tests/test_todas_las_pruebas_se_cargan.py`
  (corre en el job de lint, sin Odoo) falla si un `test_*.py` con pruebas no lo importa ningún `tests/__init__.py`; la lista `PENDIENTES` quedó vacía. Todo archivo de pruebas nuevo se importa en el mismo commit.
- **«Vender sin existencias» está encendido en los 621 productos del catálogo** (a propósito: `catalogo.py`, «existencias sin confirmar»). Entonces `_is_sold_out()` de la tienda es siempre falso y la regla
  «un colchón agotado no se ofrece» de la propuesta B no se activaba: la ficha ofrecía «Cama + colchón» con el colchón en cero (las Queen 070QBK, 805QBE y 805QBK de Reyes). El arreglo
  (`_dcasa_combo_web_agotado`: `_is_sold_out()` **o** `free_qty <= 0` en un colchón) usa la misma cuenta que la etiqueta «Agotado» de la ficha y el panel «Armar combo». Moraleja: «agotado» en D'CASA es `free_qty`, nunca solo la regla de la tienda.
- **Medir lo que la Zona provocó, no lo que le cae encima.** La primera regla de atribución anclaba la ventana en el pase a la zona roja: la pantalla Resultados mostró 4 ventas ($566.95, todas en tienda) de las 2,033 que
  «le pasaron», y **0 de esas 4 estaban entre los 52 clientes a quienes la Zona sí escribió**: eran clientes que compraron solos. Una comisión sobre eso paga por ventas que nadie provocó. Regla vigente (decisión del dueño, 2026-12-12):
  solo cuenta lo pagado **después de un mensaje de la Zona** (antes del fin del día de pago), con web sin comisión, comisión aditiva (nada se le quita a la vendedora: su bono por meta y sus puntos siguen igual) y lo no atribuido a la vista
  en «Compraron sin que la Zona les escribiera». La comparación «antes y con la Zona» tiene que ser por **semanas completas** (el 2–6 dic incluía sábado y domingo y el 7–11 solo lunes a viernes: −10.8 % que no probaba nada).
- **Una prueba con reloj falla a cierta hora.** La integración Odoo + Juan abría el horario laboral hasta las 23:58:48 (`escena.ts`, `horario_fin: 23.98`) y el CI de la noche del 11 dic corrió a las 23:59:24: cuatro pruebas rojas sin
  que el código tuviera nada. Odoo exige `horario_fin < 24`, así que no se puede abrir «las 24 horas»: se usa 23.9999. Las pruebas que dependen de la hora actual se escriben para correr a cualquier hora (o con la hora inyectada).
  Antes de repetir un trabajo rojo de CI hay que leer el registro y poder decir **por qué** (aquí, la hora en el registro); un rojo sin causa comprobada nunca es «un flake».
- **Dos ramas que tocan la misma función chocan donde menos se espera.** La firma sin asistentes (`firmas`) y el arreglo de rendimiento (`personas`, buscar una vez por página) editaban `_za_firma_de`: se unieron aceptando los dos parámetros
  y buscando ambos en `_za_lote_de_fila`. Al unir ramas de agentes, correr una prueba dirigida de lo que las dos tocan antes de lanzar el CI de 2 horas.
- **Peso del repositorio y de los agentes.** `fuentes/` (992 MB de fotos originales ya subidas a R2 y al panel) hacía que cada copia de trabajo de un agente pesara 1.1 GB: con unas 38 copias se llenó el disco del contenedor.
  Salió del repositorio con su índice (`fuentes/ARCHIVADO.tsv`) y notas por carpeta; la historia de git no se reescribió. Los agentes borran sus worktrees y bases `agente_*` al terminar.
- **Autorización escrita con hora de corte.** El dueño dejó dicho «si todo está listo, tíralo esta noche; si a las 3 de la mañana sigue fallando, déjalo para la siguiente noche». Se anota la regla en el estado de la sesión, se arma un recordatorio
  a la hora de corte y se prepara en paralelo la segunda entrega sobre una rama aparte, para que **el commit probado sea idéntico al que se despliega** (nada nuevo se une a la rama candidata mientras se prueba).
- **Los agentes reportan; la decisión es de quien la tomó.** Las preguntas que dejaron los agentes (filtro «Ventana abierta/cerrada», si «Contesta Juan» avisa cuando Juan está apagado, quién cobra si dos personas escribieron, si un «cerrado» sin mensaje cobra)
  quedan como preguntas para el dueño en PRIORIDADES; no se contestan por él.

## Lo que enseñó la campaña web en el calendario de marketing (2026-12-14)

- **Subir muchas piezas a la galería:** `subir_a_galeria` da un enlace de un solo uso que caduca en 15 min. El id de la galería
  es el `subida_id` (no hace falta `confirmar_subida`). Para no copiar enlaces a mano, un script los saca de los registros de la
  sesión (`~/.claude/projects/<proyecto>/*.jsonl`) por el título de la pieza y hace `curl -T`. Se piden en tandas de 10–12 para
  que no caduquen: 59 láminas subidas sin un solo fallo así (`.claude/skills/videos-dcasa/scripts/carruseles/subir_laminas.py`).
- **`poner_en_publicacion`** pone en una publicación imágenes que ya están en la galería (hasta 10, en orden; dos o más la vuelven carrusel).
  Una lámina común (la de «cómo comprar») se sube una vez y se repite en todos.
- **Falso positivo del calendario:** «lleva $X, que no está en el catálogo» sale para todo lo que no es cama, porque su catálogo solo
  tiene camas. Si el precio salió ese día del ERP, se deja.
- **Imágenes «después» en espejo:** al editar un cuarto con `crear_en_estudio` y una cama de referencia, la imagen puede salir
  volteada y el antes/después no casa. Se pide de nuevo diciendo dónde queda cada cosa («NO es espejo: la ventana a la DERECHA…»).
- **Grabar una página en un celular de prueba:** la grabación de video de Playwright y el screencast por CDP salieron borrosos o a
  saltos. Lo que sirvió fue un bucle de `page.screenshot` con la hora de cada captura y armar el mp4 con ffmpeg
  (`.claude/skills/videos-dcasa/scripts/ejemplos/grabar_cuarto.js`).
- **Texto que se encima en las láminas:** `render()` deja un relleno arriba y abajo de cada texto. Si se apila con esa altura, los
  espacios mienten y las líneas se tocan; hay que recortar el texto a su tinta (`getbbox` del canal alfa) antes de apilar.

## Lo que enseñó la entrega del 15 dic (flete, plantillas, Zona de Avalon)

- **Un *override* de `create` o `write` también es superficie RPC.** `TestSuperficieRpc` exige cada método público o
  sobrescrito en `LISTA_BLANCA` con su razón (`OVERRIDE + '…'`). Correr `--test-tags /dcasa_base:TestSuperficieRpc` antes de
  mandar el CI (un minuto) ahorra dos horas.
- **Una regla nueva rompe las pruebas viejas que la cruzan.** Al agregar `marcar_casa`, una prueba de flete y las del plazo
  de Mi cuenta (que no esperaban flete) fallaron: las pruebas de otro módulo que pasan por el checkout se apagan con un
  ayudante (`sin_flete(self)` de `website_dcasa/tests/test_plazo_entrega.py`) en vez de copiar la regla.
- **Los datos de prueba con código único** (provincias, países) llevan un código que no exista en la base (`ZPO`, `ZPA`), y
  distinto entre ellos.
- **La pasarela de prueba del CI no tiene diario:** `_post_process` de una transacción revienta con `journal_id` nulo. Para
  probar «ya pagó» basta `tx._set_done()` y `orden.with_context(send_email=False).action_confirm()`.
- **El orden de bloques en una plantilla de correo que otra herencia vuelve a poner:** el bloque del plazo va siempre antes
  del bloque del flete (`BLOQUE_FLETE_INICIO` en `website_dcasa/models/plazo_entrega.py`); si no, «volver a ponerlo» no
  deja el correo igual.
- **Un reinicio del contenedor de la sesión mata las tareas en segundo plano** (el vigilante del CI). El trabajo ya empujado
  no se pierde; al volver, mirar el estado de la corrida con `gh api` antes de suponer nada.
- **Desplegar a mano pide `entorno`** además de `app_version`, `imagen_digest` y `respaldo_previo` (422 sin él). El digest es
  la línea `DIGEST: sha256:…` del trabajo «Desplegar a staging», no `IMAGEN_ID`.
- **Documentación que se queda en la rama:** las bitácoras de la ronda 2 y de la campaña web se escribieron después del
  squash y nunca llegaron a `main`. Regla: los documentos de cierre van en un PR propio de documentos, el mismo día.
- **La sesión de Claude no puede borrar ramas remotas** (API 403; `git push --delete` frenado por permisos). Dejar la lista con
  SHA para el dueño.

## Lo que enseñó el S03468 (2026-12-15)

- **Odoo no trae provincias de Panamá** (`res.country.state` no tiene ninguna para `base.pa`): una regla que dependa de
  `state_id` nunca se cumple en la tienda, y `dcasa_provincia` solo existe cuando el cliente guardó un punto. «Marca tu casa»
  se pide en cualquier provincia, no según la provincia.
- **El precio por punto sale del lugar más cercano a 3 km** (`geo.deducir_zona`, `RADIO_PRECIO_M`), y solo si ese lugar está
  activo y revisado, la tarifa aprobada y el motor da precio. Cualquiera de esas cosas que falle deja «sin precio»: eso
  tiene que **frenar** el pago, nunca caer a otra tarifa más barata. Regla: una opción sin precio no se sustituye por otra.
- **Un Many2many con `default` no se llena en los sitios que ya existen** al actualizar: se pone una vez desde un
  `<function>` de datos, con un `ir.config_parameter` que recuerda que ya se puso (si no, borrarlo a propósito vuelve).
- **El nombre de un método de entrega tiene efectos:** `dcasa_barras` marca como retiro todo lo que empieza por «Retiro» y
  `website_dcasa` (`_dcasa_es_domicilio`) también; por eso Ferguson se llama «Lo retiras en una sucursal de Ferguson» y
  lleva su propio campo (`dcasa_ferguson`).
- **La línea de $0 del domicilio web sin precio no es «envío de una persona»** (`_dcasa_envio_ajeno`): si cuenta como
  ajena, las reglas se apagan solas. Igual que con la marca del flete (2026-12-14).
- **Pruebas de otros módulos que cuentan métodos de entrega** (`website_dcasa/tests/test_tienda.py`) se rompen al sumar
  uno: se filtra el nuevo por su campo si existe, sin crear dependencia.
- **Fallas que ya estaban en la base** al correr los 5 módulos sin el resto (no las causa esta rama):
  `TestRvWeb2Ajustes` (2), `TestGerenciaNoEscribeElSitio.test_cambiar_los_segundos…`,
  `TestRevision2PermisosYExportar.test_revision2_30…`, un `setUpClass` de `dcasa_comision_web` y
  `TestCostoDeVigilarLasLineas…` (cuenta consultas). Y en `dcasa_guia`, 3 pruebas fallan si no está instalado
  `dcasa_nomina` (sus tareas apuntan a menús de planilla).

## Lo que enseñó la entrega de la Zona (2026-12-17)

- El digest para `desplegar.yml` es el «Expected Digest» del artefacto `imagen-odoo-<commit>` que baja el job de staging (no el `imagen_id`, que es otra cosa); si no coincide, el job falla con `digest-mismatch`.
- Un bot de Telegram tiene un solo webhook: si D'CASA toma el bot de un agente externo (Stacy), ese agente deja de recibir mensajes por ese bot. Avisar antes de cambiarlo.
- Un vigilante en segundo plano que espera un CI largo puede pasar el tope de tiempo: al despertar, revisar el run directamente en vez de relanzar el vigilante.


## Lo que enseñó «comprar sin freno» (2026-12-19, rama `claude/compra-sin-freno`)

- **Un contacto hijo NO aísla por sí solo.** Colgar al visitante como contacto de una ficha le daba en Odoo, por la ficha
  comercial, sus direcciones en el checkout, su cédula (los campos comerciales bajan a los hijos), su nombre («Ficha,
  Contacto»), sus puntos en el carrito y en la factura impresa, y la factura electrónica a nombre de la ficha. La forma
  que sí aísla: el contacto es **su propia ficha comercial** (`_compute_commercial_partner` con la marca
  `dcasa_compra_sin_cuenta`), sin bajarle los campos comerciales y con su propio nombre.
- **`address_get` sube a los padres.** Aunque el contacto sea su propia ficha comercial, `res.partner.address_get` de
  base sigue subiendo por `parent_id` hasta una empresa o la raíz: el pago exprés (que solo pone `partner_id`) le ponía
  al pedido la dirección de entrega de la ficha y la enseñaba en `/shop/payment`. Lo atrapó
  `test_privacidad_checkout.py`; `dcasa_contactos` corta la subida (y la bajada desde la ficha).
- **`mapped(lambda …)` sobre un recordset vacío llama a la función con el vacío** (y un `ensure_one` adentro revienta):
  para unir registros de un helper por registro, `Partner.browse().union(*(…))`.
- **Todo lo que decide «¿es una ficha?» con `commercial_partner_id == p`** se confunde con un contacto que es su propia
  ficha comercial: se agregó `not p.parent_id` (Google) y `_dcasa_titular()` (Socios). Buscar ese patrón antes de cambiar
  quién es la ficha comercial de algo.
## Lo que enseñó la franja del pedido y la paridad de frenos (2026-12-19)

- **Una persona en la Zona = una vendedora en Conversaciones.** Los frenos de más (guardia que quita oraciones, falla
  cerrado si el Worker se cae, «ya compró» al contestar) son **solo para los agentes de IA**. La llave que lo decide
  (`ESCRITO_A_MANO`, `models/conversacion.py`) es un **objeto** en el contexto, puesto solo por `za_enviar`: una llave
  booleana la fabrica cualquiera por RPC. Solo vale al CONTESTAR a quien escribió; ráfaga, lote, primer mensaje,
  insistir sin respuesta y material de cierre no la llevan.
- **`/odoo/revisar` con `modo: "avisar"`** no quita oraciones a una persona (salvo `QUITAR_SIEMPRE`: datos de pago
  ajenos, pedir clave o tarjeta, enlaces ajenos, secretos del cliente) y devuelve `a_revisar`. Sin `autor: "persona"`
  el Worker lo ignora: un Worker viejo o un agente siguen en el modo estricto (nunca más flojo por error).
- **`emojis_ok: true`** conserva los emojis sin la llave `zona` (lo usan las herramientas de Conversaciones del MCP). El
  mensaje a Steven Saez perdió los emojis por esto: era la voz del bot, no una regla de Meta.
- Los mocks de `revisar_texto` en las pruebas tienen que aceptar `**kw`: cada extra nuevo de la guardia rompe los que
  tienen la firma cerrada (y la guardia, al recibir un `TypeError`, falla cerrado y la prueba ve «no se envió»).
- **La franja corre con `sudo`**: el permiso de un botón (`puede_asignar`, `puede_recibir`) se pregunta con
  `self.env(su=False)`; con el `sudo` cualquiera vería «Recibido en bodega».
- **Comprobantes por caso**, no «los últimos N del sistema» filtrados en el navegador: con más de N, lo viejo
  desaparece sin error.

## Lo que enseñó «asignar en bloque» de Sofía (2026-12-20)

- **Una herramienta de Brian puede simular directo y aplicar solo con visto bueno** sin ser `sensible`: nivel
  `construccion` y `_pide_confirmacion` devuelve `confirmar` para ESA herramienta; su `_verificar_<nombre>` corta antes
  de dejarla por confirmar si el destino no sirve, y `_resumir_<nombre>` pone la simulación en la tarjeta. Al
  sobrescribir `armar_pregunta` (de `brian.politica`) va `@api.private`: sin él quedaría público por RPC.
- **Miles de filas no caben en una petición** (Telegram reintenta un webhook lento): la primera vuelta al aprobar y el
  resto por un cron que se dispara con `_trigger()`, con el trabajo en un `ir.config_parameter` (desde qué id, hasta qué
  id, el resumen) y COMMIT entre lotes. Recorrer por `id > desde_id` y no por «las pendientes»: lo que no se toca sigue
  pendiente y volvería a salir en cada lote.
- **`dcasa_sofia` no depende de Brian ni de la Zona**: «¿es IA?» con `getattr(usuario, '_brian_es_agente')` y la Zona
  con `'dcasa.za.caso' in self.env`. La prueba del destino Zona vive en `dcasa_zona_ataque/tests`.
- Cambiar `crm.lead.user_id` en masa manda el correo de «te asignaron»: `mail_auto_subscribe_no_notify` y, para las
  tareas, `mail_activity_quick_update`.

## Lo que enseñó «la comodidad del chat» de la Zona (2026-12-20)

- **Se mide, no se opina.** Cuatro rediseños seguidos sumaron franjas (encabezado, fila de funciones, «Ver más», ayuda fija, caja
  de tres filas) y cada uno «se veía bien» a 1440 px. La queja era de alto: 264 px de adorno arriba y 166 abajo; a 1366 × 768
  con zoom 150 % quedaban **20 px** de chat. Ahora hay pruebas de navegador con el alto mínimo de la lista de mensajes en seis
  tamaños: una franja nueva las rompe.
- **El zoom del navegador es un ancho más chico.** 1366 px al 125 % son 1093 px CSS: con el corte de «celular» en 1100 la
  laptop de la vendedora perdía la lista. El corte es 768, como en Conversaciones.
- **Reusar el componente, no copiarlo.** `VisorImagenes` y `DialogoCotizacion` de Conversaciones solo piden un «almacén» con
  unos pocos métodos: la Zona les pasa un adaptador con su propia API. Sus estilos cuelgan de `.o_dcj`: se envuelven en un
  `<div class="o_dcj o_za_dcj">` con `display: contents`.
- **`min(…vh, …px)` en SCSS:** libsass lo intenta calcular y falla («Incompatible units»); se escribe `#{"min(70vh, 460px)"}`.
  Un error de SCSS deja TODO el panel sin estilos («A css error occured…»): se ve en el log como `Internal Error`.
- **`?download=true` en un `href`** descarga; la misma URL en un `<img>` se ve. Para abrir a la vista: `/web/content/<id>` a secas.
- **Para iterar la pantalla sin reinstalar:** una prueba `HttpCase` que deja el servidor vivo y corre guiones de Playwright a
  pedido (`test_zona20_navegador.TestZona20EnVivo`, con `ZONA20_VIVO=<carpeta>`); antes de cada guion borra los paquetes de
  assets para que tome los archivos nuevos.


## Lo que enseñó «Gerencia mueve tarjetas del tablero» (2026-12-20)

- **Arrastrar en un kanban agrupado por un campo de solo lectura**: Odoo no deja mover (`canMoveRecords` mira si el campo del grupo es
  editable). Se hereda `KanbanRenderer` y se reemplazan `canResequenceRecords`, `canMoveRecords` y `sortRecordDrop` para llamar a un
  método del servidor; nunca se escribe el campo del grupo. `sortStart`/`sortStop` sirven para marcar las columnas destino.
- **Caché compartida de una llamada RPC entre muchas tarjetas**: con `this.env.services.orm` (no `useService("orm")`): el ORM ligado a
  un componente deja colgada la promesa si ese componente se destruye y otro la estaba esperando.
- **SCSS de Odoo**: `min(340px, calc(100vw - 32px))` rompe el paquete («is not a number for `min`»): Sass toma `min` como suyo.
- **Iconos dentro de una clase con `font-family`** (Anton en el número de la cuenta): el `<i class="fa">` hereda la fuente y sale un
  cuadro; el icono va dentro de un `<span>` con la clase, no con la clase puesta.
- **Prueba de arrastre en `browser_js`**: eventos sintéticos `pointerdown` en la tarjeta, `pointermove` en `window` (más de 10 px de
  tolerancia), `pointerenter` (sin burbuja) en la columna destino y `pointerup` en `window`.
- **La foto del tablero y el cambio de día**: una foto guardada que depende de «hoy» necesita rehacerse al abrirla si quedó de otro día
  (`_foto_de_otro_dia`), no solo esperar al cron.

## Lo que enseñó la semana de la Zona (2026-12-15 a 2026-12-21)

- **Un tope «seguro» se vuelve una pared invisible.** `MAX_CASOS_EN_LA_COLA = 3000` con `_order = 'id desc'` escondía
  los casos más viejos en cuanto hubo más de 3000 abiertos (la asignación en bloque de acumulados lo cruzó sin avisar).
  Regla: un listado que el negocio usa para trabajar no corta en silencio; si hace falta un límite, avisa en el log y
  rota o filtra en SQL. Buscar con `grep -n "limit=" ` cada vez que un volumen crece de golpe.
- **`app_version` es el sha PROBADO, no el del squash.** La imagen del registro se etiqueta con el commit que pasó la CI.
- **`[skip ci]` va también en el título del squash**, no solo en el del PR; si no, `main` corre dos CI repetidas.
- **Una herramienta MCP nueva no aparece hasta reconectar el conector**, y las marcadas solo para personas (sin
  `agentes=True`) no las ve un agente aunque tenga Gerencia: es a propósito para lo que cambia dinero.
- **El límite de uso de 5 horas corta a todos los agentes a la vez.** Antes de una espera larga, dejar un `send_later` o
  actualizar el aviso programado con los pasos exactos para retomar.
- **Ramas y pruebas:** al filtrar pruebas por `TEST_TAGS`, usar el NOMBRE de la clase (`/modulo:Clase`); el nombre del
  archivo no filtra y corre 0 pruebas sin avisar. Mirar siempre «N tests» en el resultado.
- **Mantener la rama de trabajo quieta mientras se despliega lo probado:** si se empuja antes del squash con
  `-f sha=…`, GitHub rechaza la unión y hay que repetir 2 h de CI.
- **`min()` y `max()` de CSS con unidades mezcladas (`min(420px, 92%)`) tumban TODO el CSS del panel:** libsass los calcula él
  mismo y falla con «Incompatible units». La pantalla sale sin estilos y las pruebas dicen otra cosa («scroll de lado»). Usar
  `width: fit-content` con `max-width`, y buscar «Incompatible» en el registro antes de culpar a la pantalla.
- **Envío y retiro se prueban con y sin `dcasa_barras`:** «Es retiro en la tienda» vive ahí. Con ese módulo una prueba puede
  pasar y sin él fallar, y al revés (2026-12-22, dos casos). Para saber si una venta se retira, `dcasa.enlace.pago._entrega(orden)`.
- **Una franja nueva arriba del chat le quita alto:** correr `TestLaFichaEnElCelular` y `TestElChatOcupaLaPantalla` antes de darla
  por buena. Y la suite entera de la Zona y Conversaciones pasa de 2 horas con varios agentes a la vez: partirla en dos corridas.
- **Medir la Zona justo después de abrir o cerrar el panel da una medida de en medio:** la lista se recoge o se abre en el
  repintado siguiente (`ladoAbierto` llega por un `useEffect`). En la prueba se espera la medida, no un tiempo. Lo mismo en el
  celular: entre mover el scroll y medir la caja no puede haber una pausa, porque la ficha llega y la caja crece; y una foto que no ha bajado
  medía 2 px (ahora su botón mide 44 px desde el principio) (2026-12-22).
- **`TestMenusSinOdoo` falla sin `dcasa_equipo`:** ese módulo pone el ícono propio de «Empleados». Si falla en una base local,
  mirar primero qué módulos faltan (2026-12-22).
- **En Conversaciones un botón propio sale con el texto oscuro** (`.o_dcj button:not(.btn) { color: inherit }`): su color necesita
  más peso que esa regla (2026-12-22).
- **En la página del pedido del portal el usuario del registro es OdooBot, no el visitante:** `_document_check_access` abre la
  venta con el superusuario, así que `orden.env.user._is_public()` da falso para todos. Quien mira es `request.env.user`
  (2026-12-22).
- **La vista previa de WhatsApp abre los enlaces:** un `GET` que marque «lo abrió», redirija al pago o lleve datos del cliente
  se dispara solo al mandarlo. En `/mi-compra/` el `GET` no toca nada y los datos los pide la página (2026-12-22).
- **«0 failed, 0 error(s)» no quiere decir verde:** `scripts/test.sh` también falla si alguna línea del registro sale como `ERROR`
  o `CRITICAL`, aunque la prueba pase. En la CI 51148012062 pasaron las 12,778 y la tumbó un `_logger.exception` atrapado. Era un
  error de verdad: `es_persona()` y `es_agente()` reventaban con un usuario vacío, y una venta de la Zona sin vendedora se pagaba
  sin que nadie recibiera la entrega. Al leer un registro, buscar siempre ` ERROR ` además de `FAIL:` (2026-12-22).
- **Los títulos de la Guía compiten entre sí:** «pague» en un título nuevo sacó de las tres primeras a «Marcar como pagado lo que
  debes de la IA». Tras agregar una entrada, correr `/dcasa_guia` con todos los módulos instalados (2026-12-22).
- **`/dcasa/juan/v1/config` da 404 desde fuera y está bien:** esa ruta solo la alcanza el Worker de Juan. Para saber si Juan lee los
  ajustes tras subir Odoo, mirar `https://dcasa-juan.dcasapty.workers.dev/salud`: `tienda.ajustes` debe decir `odoo` (2026-12-22).
- **Abrir el PR de la subida lanza un CI de `pull_request`** aunque el título lleve `[skip ci]`: cancelarlo después del squash
  (51197300550, 2026-12-22).

## Lo que enseñó «arrastrar pagos» (2026-12-23, rama `claude/pagos-arrastrar-columnas`)

- **Arrastrar dinero no es arrastrar una entrega.** El tablero de choferes nunca toca pagos y tiene su `deshacer.py`; un
  comprobante validado ya registró un pago y pudo confirmar la venta y publicar la factura. Sin una reversa escrita y
  aprobada, la columna «Validados» no suelta tarjetas.
- **Soltar = tocar el botón.** La vista de columnas no tiene métodos propios que escriban: al soltar abre la misma
  confirmación y llama a `inicio_si_entro` / `inicio_no_entro`. Así los permisos y las pruebas de siempre la cubren.
- **Arrastre nativo del navegador** (`draggable`, `dragstart`, `dragover`, `drop`) en un componente OWL: no funciona con
  el dedo, y eso es lo que se quería (en el celular quedan los botones). La imagen de adentro lleva
  `draggable="false"` para que se tome la tarjeta y no la foto. En las pruebas se mandan `DragEvent` con un
  `DataTransfer` de verdad.
- **Un worktree no trae `vendor/odoo`**: `scripts/test.sh` acepta `ODOO_DIR=/ruta/al/checkout/vendor/odoo`. Y si el
  puerto está ocupado por otra sesión, se cambia `HTTP_PORT`; no se mata el proceso de otro.
## Choferes: lo aprendido en el rediseño del 23 dic 2026

- **Las pruebas de centinelas buscan cadenas en TODA la página, estilos incluidos.** `50.0`, `$`, `waze`, `tel:`, `chat`,
  `saldo`, `cercania`, `metros` no pueden aparecer ni en un comentario de CSS ni en el id de un icono de `/choferes`.
- **Un botón escondido con `display: none` mide 0 px** y tumba la prueba de «botones de 44 px»: la franja de «Tomar los
  marcados» se esconde con `visibility`. Y un `<form>` pegado al borde tumba la de «16 px de margen»: va dentro de `.caja`.
- **Con Chrome abierto en una prueba no se lee la base desde el hilo de la prueba** (comparten cursor: «no results to
  fetch»). Leer antes lo que se va a comparar.
- **El tope de 120 peticiones por minuto por IP** también frena las capturas con Playwright: una pasada por minuto.
- **El worktree no trae `vendor/odoo`**: usar `ODOO_DIR=/home/user/D_Casa_new_word/vendor/odoo` con `scripts/test.sh`.
- **Una base sin plan de cuentas no factura**: para capturas con datos de ejemplo, cargar el plan (`try_loading`) antes de sembrar.

## Lo que enseñó la noche del 23 dic 2026 (facturas de proveedor y la base local)

- **Una protección de `write` en `account.move` rompe el formulario de facturas.** El formulario manda `tax_totals`;
  `_inverse_tax_totals` llama a `_compute_amount()` fuera de un recálculo, y ahí `move.amount_residual = …` se vuelve un
  `write` de usuario. Además `payment_state` va con `force_save="1"`. Arreglo: quitar los campos de pago cuando llegan
  mezclados con otros, rechazar solo cuando son lo único que se escribe, y recalcular con `sudo()` en `_compute_amount`.
  La prueba que lo atrapa usa `odoo.tests.Form` y guarda dos veces; una prueba con `write` directo no lo ve.
- **`psql` y `dropdb` sin `PGPASSWORD=odoo` y `-w` se quedan esperando una clave** y cuelgan el comando entero hasta su
  límite. Si PostgreSQL local no responde: `service postgresql start`.
- **El vigilante de una revisión larga muere a las dos horas** (límite de la tarea de fondo). No es un fallo de la
  revisión: se relanza y se dice.
- **Staging se duerme a los 30 minutos:** «D'CASA está arrancando» en la salud no es un error; se reintenta.

### Instagram por inicio de sesión de Instagram: se envía al `user_id`, no a `me` (2026-12-22)

- **Falla (vista en Baby Caleb, no aquí):** por `graph.instagram.com`, `me/messages` contesta «(#10) … no es el dueño del hilo»
  (subcódigo 2534037) aunque la llave sea buena. D'CASA tenía el mismo código y no se notó porque esa puerta sigue apagada.
- **Arreglo:** `PuertaMeta.cuenta()` (`metaComun.ts`): la página devuelve `me` (Messenger no cambia); la de Instagram, el `user_id`
  de `GET /me`, guardado aparte del `id` de la app. Sin ese número no se envía: nunca cae a `me` ni a `INSTAGRAM_ACCOUNT_ID`.
- **No se trajo** lo demás que Baby Caleb cambió en esa puerta: firma solo con `INSTAGRAM_APP_SECRET` (aquí todavía se acepta la
  de Facebook mientras no llegue una de Instagram), el aviso de `standby` en `/salud` y el envío de video.
- **Al traer pruebas de una copia hermana, revisar los textos de ejemplo:** una respuesta de mentira («Sí, tenemos sofás») la
  recortó la guardia de Juan de D'CASA y parecía que el envío fallaba.

## Lo que enseñó «Juan corrige la misma cotización» (2026-12-25)

- **Una frase que Juan debe decir tal cual no va en las reglas del prompt: va en `<ejemplos_de_tono>`.** La salvaguarda de
  fugas compara la respuesta con el prompt (sin los ejemplos ni las lecciones): la pregunta «¿Te cambio la cotización…?»
  escrita en las reglas salía reemplazada por «Eso no te lo puedo compartir». Lo atrapó la prueba de punta a punta del
  Worker, no una prueba del texto. Y los ejemplos de tono no llevan ni una cifra (`prompt.test.ts`).
- **Para saber si una persona tocó una cotización, sellar una huella al salir del asistente**, no mirar `write_uid`: los
  campos calculados y los crons también escriben. La huella son las líneas de producto (producto, cantidad, precio,
  descuento), sin el envío. Lo que no tiene huella (cotizaciones de antes) se trata como tocado ante la duda.
- **Corregir una orden es UN solo `write`** con las líneas que se van y las que entran: el tope de descuento y los combos se
  revisan una vez y nadie ve la cotización vacía (lo pidió Mida por su promoción por pares).
- **Antes de corregir, `SELECT … FOR UPDATE` de la orden y volver a mirar el cobro**: el cliente puede estar pagando mientras
  el asistente corrige.
- **Releer después de un `FOR UPDATE` no ve lo que otro confirmó**: Odoo corre en REPEATABLE READ y la transacción sigue con
  su foto del inicio. Para mirar el cobro «de ahora» hace falta un cursor nuevo (`self.env.registry.cursor()`).
- **Un enlace de pago vigente es «cobro en marcha»** aunque no haya transacción: la página abierta lleva el monto de antes.
- **`_dcasa_promocion_sincronizar` solo quita o pone al día; no repone.** Si la compra vuelve a alcanzar el mínimo hay que
  llamar además a `_dcasa_promocion_volver_a_ofrecer`.
- **Rearmar a «precios de hoy» nunca sube el precio de una cotización vigente** (misma regla que la Zona al rehacer): se
  intenta en un savepoint y, si sale más cara, se deshace.
- **Chatman: dos sesiones de D'CASA salen con el mismo nombre** (misma llave). Antes de programar algo aprobado ahí,
  `tomar_hilo` y decir quién eres: la otra sesión había escrito «con el sí, lo hago en una rama aparte».


## Lo que enseñó «la franja de confirmar» del mapa (2026-12-27)

- **El CI ya instala `websocket-client` en «Tests de Odoo»** (`.github/workflows/ci.yml`, un paso aparte, solo para
  pruebas; la imagen de producción no lo lleva). Hasta hoy Odoo saltaba en silencio todas las pruebas de navegador
  («websocket-client module is not installed») en las tres tiendas. **Ojo en la primera corrida:** al encenderlas pueden
  salir rojos viejos que nadie veía (más arriba hay dos apuntados: `TestInicioTableroEnElNavegador` y
  `test_03_capturas_de_referencia`), y el trabajo tardará más. Aquí solo se corrió entero `dcasa_ubicacion`; los demás
  módulos con Chrome no se corrieron. Si el Chrome de la máquina de GitHub no aparece, Odoo vuelve a saltarlas («Chrome
  executable not found»): mirar el registro de esa primera corrida y contar los «skipped».
- **Para correrlas aquí** (lo que funcionó el 27 dic): `pg_ctlcluster 16 main start` y un rol `odoo`; Odoo en la
  versión del submódulo (`git fetch --depth 1 origin <sha de vendor/odoo>` en una carpeta aparte y `ODOO_DIR=…`); un
  venv de Python 3.12 con `requirements.txt` sin `python-ldap` ni `psycopg2`, más `psycopg2-binary` y
  `websocket-client`; y `ODOO_BROWSER_BIN=/opt/pw-browsers/chromium` (Odoo lo lee antes de buscar en el `PATH`).
  Para repetir una sola clase sin reinstalar: `odoo-bin -d <base> -u dcasa_ubicacion --test-enable
  --test-tags=/dcasa_ubicacion:TestFranjaDeConfirmar --stop-after-init`.
- **Una página que «no termina de cargar» 1 de cada ~15 veces en Chrome:** la prueba abría el carrito y se iba al
  checkout mientras el carrito todavía bajaba su JavaScript (`web.assets_frontend_lazy`). La navegación corta esa
  descarga, Chrome deja tomada la entrada de su caché y la página siguiente espera unos 20 s por el mismo archivo:
  `is-ready` no llega. **Arreglo:** esperar el `is-ready` de la página anterior antes de navegar (`abrir_checkout`).
- **Una flecha en un texto es una posición.** Al subir el buscador encima del mapa, «busca tu barriada 👇» quedó al
  revés. El archivo del mapa lo comparten el checkout y `/u`, que tienen el aviso en sitios distintos: la flecha sale de
  una opción (`buscadorArriba`), no de un texto fijo. Cada vez que se mueve un bloque, buscar `👇` y `👆`.
- **Quitar un renglón que está encima de lo que el cliente toca mueve lo que toca.** El aviso de «qué falta» va encima
  del mapa; al quitarlo mientras arrastraba, el mapa subía 20 px. Se mide el mapa antes y después y se corrige el
  desplazamiento en el mismo instante (`sinSalto`).
- **Editar el código mientras corre `scripts/test.sh` da fallas falsas** (ya estaba apuntado; volvió): las pruebas de
  navegador leen el JavaScript al abrir la página, a mitad de la corrida. Para capturas de antes y después sin tocar
  el worktree: copiar `addons/` y `scripts/` a una carpeta aparte (`git archive HEAD addons scripts`) y poner ahí la
  prueba temporal que toma las fotos (`Page.captureScreenshot`).
- **Al traer un parche de una tienda hermana:** `git apply --exclude` lo que difiere y ese archivo a mano; después,
  medir de verdad. El parche pasaba sus pruebas y aun así aquí salieron tres cosas: las flechas, el mapa que no cabía
  entero a 320 × 640 y el salto del mapa.


## Lo que enseñó «la capa del mapa» (opción B del checkout, 2026-12-27)

- **`<dialog>` con `showModal()` da gratis casi todo lo de un diálogo**: queda en la capa superior (encima de la
  cabecera y de cualquier barra fija, sin pelear por `z-index`), lo de atrás queda inerte, y Escape y el «atrás» de
  Android llegan como el evento `cancel`. **Dos cosas no las da:** (1) con Tab el foco pasa por la barra del navegador
  antes de volver (se atrapa a mano, `atraparElFoco`); (2) la página de atrás **se sigue desplazando** con la rueda o
  el dedo: hay que quitarle el desplazamiento.
- **`overflow: hidden` va solo en `<html>`.** Puesto también en `<body>` y `#wrapwrap` (que miden el 100 % del alto),
  la página perdió su alto y saltó arriba del todo al abrir la capa: al cerrarla el cliente quedaba en otro sitio. La
  prueba lo mide: `scrollY` igual antes y después de abrir.
- **Una prueba de «no se desplaza» hecha con `scrollBy` no prueba nada** (el código siempre puede desplazar). Se manda
  el gesto de verdad por CDP (`Input.dispatchMouseEvent` tipo `mouseWheel`; en el teléfono `Input.dispatchTouchEvent`)
  y se comprueba además que **el mismo gesto sí mueve la página con la capa cerrada**. `Input.synthesizeScrollGesture`
  no movió nada en ningún caso en este Chrome: habría dado un verde falso.
- **Un botón apagado de Bootstrap no recibe el puntero** (`pointer-events: none`): `elementFromPoint` en su centro
  devuelve lo que tiene detrás. Para probar que «nada lo tapa» hay que aceptar a su padre cuando está apagado.
- **El mapa de mentira no es Google:** `setCenter(getCenter())` le pasaba un objeto con métodos (`lat()`), y el falso
  esperaba el literal `{lat, lng}`. Al re-centrar se manda siempre el literal, que Google también acepta.
- **Un mapa creado dentro de algo escondido** (la capa cerrada) mide 0 × 0. Al abrir se le avisa (`alMostrar()`:
  `resize` y volver a poner el centro). Con el mapa de mentira no se puede comprobar: **mirarlo en staging con Google**.
- **Borrador y punto del formulario son dos cosas.** Mientras el mapa vivía en la página, mover el mapa era cambiar el
  punto, y hubo que inventar «des-confirmar», la pregunta única y el ancla. Con la capa, lo que se mueve es un
  borrador (`ultimo`) y el formulario guarda el suyo (`elMio`): solo «Sí, aceptar» copia uno en otro, y «Volver»
  devuelve el mapa al del formulario. Varias protecciones de la opción A sobran, y se quitaron.
- **Dos agentes corriendo pruebas a la vez en la misma máquina:** cada uno con su base y su puerto (`DB_NAME`,
  `HTTP_PORT` de `scripts/test.sh`); `dcasa_test` y el 8169 son los de fábrica y se pisan.


## Lo que enseñó encender las pruebas de navegador en el CI (2026-12-27)

La primera corrida completa con Chrome (12 988 pruebas, Chrome 158 en ubuntu-24.04) tardó **3 h 37 min** (antes, sin
navegador, bastante menos: contar con ~3 h 40 por intento) y salió roja por cuatro cosas, **las cuatro reproducidas
aquí con el mismo Chrome 158** menos la tercera, que es de azar. Ninguna era del cambio que se estaba subiendo: eran
viejas y nadie las veía porque Odoo saltaba esas pruebas.

- **Un ERROR en el registro pone la corrida en rojo aunque todas las pruebas pasen.** `scripts/test.sh` busca
  cualquier línea ` ERROR ` del registro. Odoo escribe como ERROR cada `console.error` de la página que tiene
  abierta. Al leer un registro rojo: contar las líneas ERROR, no solo el «N failed, M error(s)» del final (decía
  «2 failed, 1 error» y había una cuarta).
- **`TestContratoVisual.test_03` («la hero cambió de tamaño: (195, 371) → (195, 372)»).** La portada no cambió: las
  371 filas de la referencia salen idénticas (0,00 %). El hero del celular mide una fracción (`88svh` de 844 px =
  742,72 px) y la captura se pedía con ese alto fraccionario: cuántas filas trae lo decide el redondeo de Chrome, que
  cambió entre versiones (742 antes, 743 ahora). **Arreglo:** el alto del recorte se pide entero (hacia abajo); el
  tamaño se sigue exigiendo exacto y la comparación de píxeles no se tocó. **Regla:** una captura con un lado
  fraccionario depende del redondeo del navegador; se recorta a píxeles enteros.
- **`TestLegibilidadBuscadorMovil` (a 360 px, «130,375 no cabe en 105»).** Defecto de verdad de la tienda: en el
  cajón del menú se leía «Busca un mue…». Solo pasa con `dcasa_buscar_foto` instalado (la cámara dentro de la caja),
  por eso con el módulo solo pasaba. Dos causas: los 23 px de relleno derecho que Odoo le deja al campo, y que un
  `<input type="search">` reserva sitio para su «×» de borrar aunque esté vacío. **Arreglo** (estilos, en
  `dcasa.scss`): 6 px de relleno y la «×» fuera mientras el campo está vacío; a 320 px, además, la lupa de 44 px.
  El texto no se cambió. **Ojo al medir:** en Chrome el `clientWidth` de un campo de texto ya viene sin rellenos, y
  `getComputedStyle(campo, '::-webkit-search-cancel-button')` no lee ese pseudoelemento (devuelve lo del campo).
- **`TestPagoEnElCelular` («psycopg2.ProgrammingError: no results to fetch»).** Con Chrome abierto
  (`allow_requests`), Odoo suelta el candado de las pruebas y las peticiones de la página usan **el mismo cursor**
  que la prueba. La prueba leía `self.producto.product_tmpl_id.id` con la página todavía bajando fotos: dos lecturas a
  la vez en un cursor. A 360 pasó porque el dato estaba en memoria; a 390 (segunda vuelta, memoria limpia) fue a la
  base. **Arreglo:** los ids se leen en `setUpClass` y el pedido se busca después de cerrar el navegador (lo mismo
  en `test_legibilidad.py`; en `dcasa_pago_yappy/tests/test_navegador.py`, que necesita el pedido a mitad de camino,
  se espera antes con `_wait_remaining_requests()`). **Regla
  (ya estaba apuntada en `dcasa_ubicacion`): con el navegador abierto, el hilo de la prueba no toca la base.** Para
  cazar los que pasan por suerte: lanzar Odoo con un envoltorio que avise cuando el hilo principal ejecuta una
  consulta con `odoo.tests.common._registry_test_lock.count == 0` y haya hilos `odoo.service.http.request.*` vivos.
  (Corregido el 2026-12-28: se pregunta `_is_owned()`, no `count`; ver «no results to fetch» más abajo, donde están
  la regla completa y el ayudante `base_quieta`.)
- **`dcasa_pago_yappy` · «TypeError: Failed to fetch» en `fetchTranslations`.** La prueba salía en cuanto el historial
  decía `/payment/status` y cerraba Chrome con esa página a medio arrancar: la descarga de traducciones se cortaba y la
  página lo anotaba como error. **Arreglo:** esperar a que la página termine de arrancar (`is-ready`) antes de
  cerrar. **Regla:** antes de cerrar Chrome o de navegar a otra página, esperar el `is-ready` de la que está abierta
  (la misma causa que la del carrito de `abrir_checkout`, más arriba).
- **Los contratos visuales en el CI quedaron lejos del tope:** 1,6 % como mucho con tolerancia de 6 %.


## «no results to fetch»: con Chrome abierto, la prueba no toca la base (barrido del 2026-12-28)

El CI completo (más de 3 horas) salía rojo **al azar** con `psycopg2.ProgrammingError: no results to fetch`. Primero en
`website_dcasa/tests/test_pago_celular.py` (2026-12-27) y después en el CI 52211954266, en
`test_analitica_eventos_navegador.py` (`_carrito` leía `self.mesa.product_tmpl_id.id` justo después de abrir `/shop`,
mientras una petición de `controllers/imagen.py` buscaba un adjunto). No lo causó ningún cambio reciente.

- **Causa exacta.** Todo lo que corre dentro de una prueba (la prueba y las peticiones HTTP que atiende) usa **una
  sola conexión** a la base. Cada petición abre un `TestCursor` y para eso toma `odoo.tests.common._registry_test_lock`
  (lo suelta al cerrar su cursor): por eso las peticiones no se pisan entre sí. La prueba tiene ese candado todo el
  tiempo, **menos** dentro de `HttpCase.allow_requests()` (lo que usan `browser_js`, `url_open` y todos nuestros
  `_chrome…`), que lo suelta con `release_test_lock()` durante el bloque entero. Con el navegador abierto, entonces, el
  hilo de la prueba es el único que no hace fila: si lee o escribe mientras la página todavía pide fotos,
  traducciones o un RPC, dos consultas van a la vez por la misma conexión y a una le llega la respuesta de la otra.
- **Por qué pasaba «por suerte».** Un campo ya leído está en memoria y no va a la base; pero `cr.clear()` (que se llama
  al abrir el navegador) y cada vuelta de un `for ancho in (…)` limpian la memoria. La misma línea pasa cien veces y
  falla una.
- **La regla.** Con el navegador abierto, el hilo de la prueba no toca la base. Cuenta como tocarla: `self.env[...]`,
  `search`, `create`, `write`, `unlink`, `flush`, `invalidate`, `self.env.ref(...)`, leer un campo de un registro
  (`self.producto.product_tmpl_id.id`, `self.producto.website_url`), una propiedad que lee un registro y los métodos
  de ayuda que hacen cualquiera de esas cosas. Por orden de preferencia:
  1. **Leerlo antes de abrir** (ids, URLs, nombres, tokens: en `setUpClass` o justo antes del `with`). Se guardan
     **valores**, no registros: un registro guardado se vuelve a leer cuando se usa.
  2. **Comprobarlo después de cerrar** (buscar el pedido que la página creó, contar mensajes).
  3. Si de verdad hace falta a mitad de camino, **dentro del ayudante**: `with self._base_quieta():` en las clases de
     `ChromeMovilCase`, o `from odoo.addons.dcasa_base.tests.navegador import base_quieta` y
     `with base_quieta(self):` en las que usan `ChromeBrowser` a pelo.
- **El ayudante** (`addons/dcasa_base/tests/navegador.py`). Toma el candado de las pruebas (espera hasta 60 s y, si no
  lo consigue, falla con un mensaje claro), cede el bloque, escribe lo pendiente (`flush_all`) y lo suelta. Tomarlo es
  esperar a que termine la petición en curso; mientras la prueba lo tiene, las peticiones nuevas esperan en la puerta.
  No hay interbloqueo: las peticiones nunca esperan nada del hilo de la prueba, y el candado es reentrante (fuera de
  un navegador el bloque no cambia nada). **Cuidados:** una petición que llega con el candado tomado espera 20 s
  (`test_cursor_lock_timeout`) y después revienta con «Unable to acquire lock for test cursor», así que el bloque es
  corto: dentro **no** se llama al navegador (`_evaluar`, `navigate_to`), no se duerme y no se hace `url_open`; y del
  bloque se sacan valores (`orden.id`, `orden.name`), no registros para leer afuera.
- **Lo que no hace falta envolver.** Lo que pasa antes de la primera navegación (`authenticate(...)`, `cr.flush()`,
  `cr.clear()`, preparar datos): todavía no hay página que pida nada. Los `browser_js` y `start_tour` de Odoo, que
  bloquean al hilo de la prueba hasta que el recorrido termina. Y los bloques `allow_requests` que solo lanzan un
  proceso aparte (node) y esperan.
- **Su prueba** (`dcasa_base/tests/test_navegador_base_quieta.py`, sin Chrome): detiene una petición de verdad a mitad
  de camino, con su cursor abierto, y comprueba el orden (la prueba lee después de que la petición sigue; una petición
  nueva no entra mientras la prueba está adentro; lo pendiente queda escrito al salir) y el mensaje cuando la petición
  no termina. Quitándole el candado al ayudante, la prueba falla.
- **Cómo se barrió** (36 archivos con navegador, más los que solo usan `allow_requests`). Dos redes, porque ninguna
  sola alcanza: (1) lanzar Odoo con un envoltorio que parchea `odoo.sql_db.Cursor.execute` y avisa cuando el hilo
  principal consulta sin ser dueño del candado (`not _registry_test_lock._is_owned()`; **no** `count == 0`, que también
  cuenta el candado de una petición) junto con cuántos hilos `odoo.service.http.request.*` hay vivos; no ve las
  lecturas que ese día estaban en memoria. (2) Leer cada `with … as browser:` y sus métodos de ayuda buscando accesos
  a `self.<registro>.<campo>` y a `self.env`. El envoltorio no se guardó en el repositorio: son veinte líneas.
- **Otro rojo al azar que salió al barrer, y no es de la base.** Con cuatro corridas pesadas a la vez, dos pruebas
  que abren una página, hacen un `fetch` y navegan enseguida a otra (`TestEventosGA4Navegador.test_4…`, dos veces, y
  una de `dcasa_pago_yappy`) llegaron a una segunda página cuyo JavaScript no arrancó nunca: ni pidió las
  traducciones ni llegó a `is-ready` en 10 s (`purchase se mandó una vez: []`, `KeyError: 'cerrada'`). En las dos la
  descarga del JavaScript de la primera página seguía en curso cuando se pidió la segunda. No se pudo reproducir
  aparte (100 vueltas de `/shop` → `/contactus` con seis corridas a la vez: ninguna), así que la causa de fondo queda
  **sin demostrar**. Se aplicó la regla que ya estaba escrita arriba (antes de navegar a otra página, esperar el
  `is-ready` de la abierta) en las dos pruebas; ninguna aserción cambió. Si vuelve a salir en otra prueba que navega
  dos veces seguidas, empezar por ahí.
- **Y un tercero, también de tiempos.** `test_diseno.py` (`test_cabecera_con_la_pagina_abierta_desplazada`,
  `TypeError: Cannot read properties of undefined (reading 'root')`): `is-ready` sale un instante antes de que exista
  `odoo.__WOWL_DEBUG__.root`. La espera de la prueba ahora pide las dos cosas. **Regla:** en el sitio público, quien
  use `odoo.__WOWL_DEBUG__.root` espera a que exista; `is-ready` solo no lo garantiza.
- **Para medir estos rojos de tiempos:** correr cuatro o cinco tandas a la vez en la misma máquina (una base y un
  puerto por tanda). Solas, las mismas pruebas pasaron siempre.


## Lo que enseñó llevar `/u` a pantalla completa (2026-12-28)

- **`height: var(--alto, 100dvh)` no cae al renglón anterior.** Una declaración con `var()` siempre es válida al leerla;
  si el navegador no conoce `dvh`, queda inválida al calcular y el alto pasa a `auto`, no al `100vh` de la línea de
  arriba. El respaldo va en la variable: `:root { --alto: 100vh }` y, dentro de `@supports (height: 100dvh)`,
  `--alto: 100dvh`. Con `calc(… + env(…))` sí sirve repetir la propiedad (sin `env` la declaración entera se descarta).
- **La CSP sin `'unsafe-inline'` no deja atributos `style`, pero sí el CSSOM.** `html.style.setProperty('--alto', …)`
  funciona con `style-src 'nonce-…'`. Para estilos nuevos desde un guion (en una prueba): un `<style>` con el `nonce`
  de la página.
- **Un texto dentro de un comentario de `<style>` también es HTML.** Una prueba vieja busca `html.index('Mi
  ubicación')` para comprobar el orden de los pasos; un comentario de CSS con esas palabras, en la cabeza de la página,
  la habría roto. Los comentarios de la plantilla (XML) no salen; los de CSS y JavaScript sí.
- **El pin fijo al centro depende del tamaño de la caja del mapa.** Si algo cambia ese tamaño (una hoja que crece, el
  teclado) el centro puede correrse y eso es «el cliente movió el mapa» para el código. Tres defensas, las tres en uso:
  (1) lo que cambia mucho tiene un sitio de alto fijo (la pregunta y la zona con el precio comparten uno); (2) lo que se
  despliega (los resultados del buscador) va **sobre** el mapa, no a su lado; (3) `alCambiarElTamano()` en
  `mapa_entrega.js` sostiene el punto. **La capa del checkout (opción B) no llama a `alCambiarElTamano()`** y su hoja
  también crece al llegar la zona: si en staging con Google se ve que el punto se corre ahí, es la misma cura.
- **Para probar que algo «no cuenta» hay que probar que lo mismo, sin la defensa, sí cuenta.** La prueba del cambio de
  tamaño corre el centro del mapa de mentira tres veces: tras un cambio de tamaño (no se pide otra zona), sin cambio de
  tamaño (sí se pide) y con el dedo puesto (no se devuelve).
- **`display: contents` deja reordenar piezas anidadas.** Sin mapa la hoja deja de ser una caja y sus piezas pasan a ser
  hijas del mismo `flex` que el buscador: con `order` el título sube y el respaldo baja, sin duplicar HTML ni mover
  nodos con JavaScript. Ojo: una caja con `display: contents` no tiene medidas (`getBoundingClientRect` da ceros).
- **Un elemento «tapado» a 1 px sigue teniendo caja.** La prueba decía que el título seguía «a la vista» porque medía
  1 × 1 dentro de la pantalla. Para «se ve» hay que pedir más de 1 px.
- **El teclado del teléfono no se puede probar aquí de verdad.** Chrome por CDP cambia el alto de la ventana entera
  (también `dvh`), no solo el área visible. La prueba redefine `visualViewport.height` y dispara su `resize`: comprueba
  el código de la página, no el navegador. Queda dicho en `docs/UBICACION.md` como no comprobado.
- **Capturas de antes y después sin tocar el worktree:** `git archive HEAD addons scripts` a una carpeta («antes»),
  una copia de `addons/` («después») y la misma prueba temporal en las dos, etiquetada aparte (`--test-tags=capturas_u`),
  que lee de variables de entorno la carpeta y el modo. Una base por árbol (`createdb -T` de una ya instalada ahorra
  la instalación). El mapa de mentira es una caja vacía: una cuadrícula gris puesta por la prueba hace que se note.
- **Aquí no había ni Odoo ni venv** (el submódulo `vendor/odoo` viene vacío en un worktree nuevo): la receta de la
  entrada del 27 de diciembre («Para correrlas aquí») funcionó tal cual en unos 6 minutos.


## 2026-12-31: publicación del PR 194 y la prueba que «fallaba al azar»

- **Una prueba que falla a veces puede estar mostrando un defecto de verdad.** `test_estado_vacio_amable…` pasó en una
  corrida y falló en la siguiente sin que nadie tocara esa pantalla. En el registro se veían dos `za_cola` casi juntas:
  `iniciar()` aplicaba la primera lista sin mirar `this.version`, y si el filtro contestaba antes, la lista vieja lo pisaba
  hasta el refresco de 20 s. A una vendedora le pasaba igual. La prueba nueva contesta las promesas al revés, sin esperar tiempos.
- **Correr `TestSuperficieRpc` con `-u dcasa_base`** al redefinir `create`, `write` o `unlink`: con `-u` de otro módulo corre
  0 pruebas y parece que pasó. Mirar siempre cuántas corrieron.
- Desplegar a producción (run 52913756369, 557f1bc2): 0 fallas de 13036; `/dcasa/salud` sin contestar de las 1:13 a las
  1:14 a. m., cerca de minuto y medio (medido cada 15 s). Juan: run 52915601283.

## 2027-01-01: publicación del PR 195 y por qué hicieron falta cinco corridas

- 52985394212: una prueba de voz con carrera y la lista vacía antes del filtro (esta era un defecto de verdad).
- 53033450852: la descripción de una herramienta MCP pasó de 700 letras. Si se toca una descripción, correr
  `dcasa_brian/tests/test_herramientas.py` antes de la corrida completa.
- 53051838465: se cerró el Chrome de la máquina (`WebSocketConnectionClosedException` en `_wait_ready`). Se repite el trabajo
  sobre el mismo commit; si cae otra vez en el mismo punto, es una falla real.
- **La última noche del mes** (7 p. m. a 12 de Panamá) `test_mermas_en_computadora_y_celular` salía vacía: «Este mes» lo calcula
  el navegador (UTC) y lo convierte el servidor con la hora del usuario. Lo avisó Baby Caleb por Chatman; el usuario de la prueba
  va en UTC. En la tienda los dos van en hora de Panamá.
- 53074303313: en verde. El aviso programado para la 1:05 a. m. llegó a la sesión casi a las 6: **un recordatorio no asegura la
  hora**. Cupo antes de abrir; si no, se esperaba a la noche.

## 2027-01-01: publicación del PR 196 y la prueba que caducó con el año

- 53168662482: 1 falla de 13083, `test_la_numeracion_nueva_sigue_desde_la_ultima` («'INV/2027/00001' != 'INV/2026/90005'»). La prueba
  creaba la factura con la fecha de hoy y esperaba el número de 2026. Era la prueba, no el programa: lleva su fecha fija. **Una
  prueba que espera un año escrito tiene que fijar también la fecha.**
- 53187999882: en verde. Producción (run 53214819770, 5c6beb4e): salud y páginas en orden, y los precios del 15 % siguieron iguales.

## 2027-01-02: en cero no se vende, y lo que enseñó

- **Un freno se prueba por lo que promete, no por el caso que lo pidió.** «Lo apartado no se vende» funcionaba bien y aun así se
  vendía en cero: nadie había escrito la prueba de un producto sin existencias y sin apartados. La había, pero decía lo contrario.
- **`action_post` no es la puerta de una factura.** «Confirmar» desde la lista, el cron y el asistente van directo a `_post`: los
  frenos van ahí.
- **Confirmar no es la única forma de vender.** A un pedido confirmado se le pueden sumar líneas: se revisa en `create` y `write` de la
  línea, y solo el aumento (lo que ya llevaba está apartado para él).
- **Las pruebas necesitan mercancía.** Una que confirma una venta usa `con_existencias` (`dcasa_catalogo/tests/existencias.py`); si lo
  que prueba es entregar sin existencias, `confirmar_con_permiso`.
