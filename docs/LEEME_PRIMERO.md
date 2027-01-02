# Léeme primero (para quien retome el trabajo)

Este archivo existe para que, cuando una sesión de trabajo se reinicie y el contexto se pierda, quien siga (una persona o
Claude) entienda **en cinco minutos** cómo se trabaja aquí, qué está hecho y qué sigue, sin empezar de cero ni preguntarle
a la dueña lo que ya se contestó. `CLAUDE.md` apunta aquí.

> **Regla de oro de este archivo:** al terminar cada sesión se agrega una entrada arriba de la
> [Bitácora](#bitácora-de-sesiones) (qué entró, qué quedó en staging, qué sigue) y se actualiza
> [PRIORIDADES.md](PRIORIDADES.md). Si no se anota, la próxima sesión no lo sabe.

## 1. Con quién se trabaja y cómo hablarle

- La dueña **no es técnica**. Se le habla en español sencillo y corto, de tú, sin jerga ni siglas sin explicar; se usa
  a cada persona se le trata como la persona misma diga; si no lo dijo, en neutro («la persona», «quien»), sin adivinar por el
  nombre. Primero el resultado, después el detalle.
- Lo que pide un **jefe** (el dueño de la empresa) llega a través de ella: se trata como pedido de la dueña, y se le
  responde a ella con lo que pueda reenviarle.
- **Aclaración (2026-12-11, ~7 p. m. de Panamá):** quien trabaja con Claude y decide (a quien estos documentos llaman «la dueña» desde el principio) **dijo que es hombre**. En los textos
  nuevos (notas, informes, mensajes, esta bitácora desde el 2026-12-11) se le habla y se habla de él en masculino: «el dueño», «él». Los textos viejos que dicen «la dueña» no se reescriben
  en masa (los títulos y enlaces como «Lo que falta de la dueña» se quedan como están). Lo que se imprime o se firma sigue con cargo neutral (la corrección de abajo). Los nombres y apodos de las personas viven en Odoo, no aquí.
- **Corrección (2026-10-26):** el responsable del negocio es **hombre**; en este repositorio «la dueña» es solo el nombre
  de siempre para quien trabaja con Claude. En todo lo que se imprime o se firma (actas, cartas, papeles para los jefes)
  nunca «dueña» ni «dueño»: un cargo neutral y profesional («Gerencia general», «CEO», o «Aprobado por» con una línea de
  Cargo para que cada uno escriba el suyo). Al hablarle, en neutro si no lo dijo (el 2026-12-11 lo dijo: ver la aclaración de arriba).
- **Nunca se pide un secreto por el chat** (claves, tokens, contraseñas). Se le dice *dónde* ponerlo (secreto de
  Cloudflare o de GitHub) y se confirma que quedó cargado sin ver su valor.
- **Los datos de personas** (nombres, correos, celulares, cédulas, facturas de clientes) viven solo en Odoo: ni en el
  repositorio, ni en documentos, ni en pruebas. Tampoco se guarda en GitHub un PDF de una entrega o factura real.
- **Seguridad y menos fallas antes que velocidad** (dicho por la dueña el 2026-10-16): no importa esperar las pruebas; importa no tener fallas ni huecos. Nunca recortar pruebas para ir más rápido.
- **Criterio contable:** cuando una cifra puede mostrarse de varias formas (con o sin ITBMS, etc.), se decide por mejor práctica contable y se explica en la etiqueta; la preferencia de la persona no manda sobre eso. Regla vigente: ventas, costo y ganancia sin ITBMS; el dinero que se mueve (por cobrar, cobrado, caja) con ITBMS.
- **Contactos:** la limpieza de duplicados es de **clientes y proveedores**; las fichas de usuarios y empleados del sistema se respetan.
- Si una respuesta le va a servir a otra persona (el jefe, la contadora), se entrega como documento en Claude Docs, no
  solo en el chat.

## 2. Autorizaciones (lo que se puede y no se puede hacer solo)

| Acción | ¿Hace falta su «sí»? |
|---|---|
| Programar, probar y subir a la rama de trabajo | No (autorizado de forma permanente) |
| Desplegar a **staging** | **Antes, capturas a la dueña y su visto bueno** (regla del 2026-10-17: capturas → su filtro → pruebas → staging → producción). Capturas con datos de prueba, en computadora y celular, revisadas antes de mandarlas |
| Crear el PR hacia `main` | Solo cuando lo pide o ya dijo «pásalo a producción» |
| Unir a `main` y desplegar a **producción** | Permiso general desde el 2026-10-17 («súbelo en cuanto vayas terminando») para lo que pasó pruebas y revisión. **Desde el 2026-11-13 sin esperar su visto bueno a las capturas** («no esperes mi aprobación para pasar a producción. Apruébalo y punto»): se le muestran igual, pero no se espera. La revisión adversarial no se salta |
| **Cambios de diseño** (cómo se ve el sitio, el pago o el panel: colores, tamaños, tipografía, botones, márgenes, pantallas nuevas o rediseñadas) | **Sí, y viéndolos antes (2026-11-20).** Gerencia dijo: «antes de cualquier cosa o cambio en el diseño me gustaría verlo antes». Se muestran capturas **antes/después** (computadora y celular, con datos de prueba) y **no se sube a producción hasta su «sí» a lo que vio**. Esto **tiene prioridad** sobre «no esperes mi aprobación» (2026-11-13), que sigue valiendo para lo que no cambia cómo se ve (lógica, permisos, rendimiento) |
| Subir a producción en horario de tienda | **No** (2026-12-11: «producción nunca se toca de día»). Se sube de noche, con la tienda cerrada, y se le avisa la hora antes de lanzar *Desplegar*: Odoo queda caído unos minutos |
| Borrar datos, ramas, respaldos, secretos | Sí, y mirando primero qué se borra |
| Cifras de dinero, puntos, comisiones, impuestos | Nunca se inventan (ver `CLAUDE.md`: `puntos.json`, reglas de marca) |

## 3. Cómo se llega a producción (receta)

La receta completa, la que se usó en los despliegues 31 a 47, está en un solo lugar:
**[DESPLIEGUE.md › La receta de producción](DESPLIEGUE.md#la-receta-de-producción)**. En corto:

1. Cambio en la rama de trabajo con su prueba; en local, `scripts/test.sh <módulos>` (PostgreSQL local; si se cayó:
   `pg_ctlcluster 16 main start` y esperar la recuperación), `ruff check addons` y, si tocó un Worker, `npm test && npm run
   typecheck` en su carpeta.
2. **CI/CD** a mano en la rama con `desplegar_en = staging`: todas las pruebas y, si pasan, staging. Hoy tarda **unos 100 a 105
   minutos** (más de 10 mil pruebas de Odoo: el CI 48883377772 del 2026-12-11 tardó 1 h 41 min, 1 h 19 de ellas en «Tests de
   Odoo»); el 2026-11-05 eran unos 45. `desplegar_en = ninguno` valida sin desplegar. Una corrida de pruebas larga **no** se espera
   en la máquina de la sesión (se reinicia sola y mata los procesos): se usa el CI.
3. Con staging sano y el «sí» del dueño: **antes**, `git merge -s ours origin/main` en la rama si `main` avanzó (si no, el PR
   sale «dirty»; el árbol no cambia); PR con `[skip ci]` en el título, *squash* con el commit probado, y comprobar que el árbol
   de `main` es el del commit probado. Desde 2026-12 las herramientas `mcp__github__*` están retiradas y GraphQL está bloqueado
   (`gh pr` no sirve): todo va por `gh api` REST (`-X POST repos/dcasapty/D_Casa_new_word/pulls`, `-X PUT …/pulls/N/merge` con
   `sha=<commit probado>`).
4. **Desplegar** desde `main` a `production` con el `imagen_digest` y el `app_version` probados: **`app_version` es el
   SHA de 40 de la rama que construyó el CI, nunca el del *squash*** (se repitió en Desplegar 55 y el 2026-12-11, run
   48700662930), y `respaldo_previo = true`: unos **15 minutos** el run entero, contando los 600 s de vigilancia del final
   (`esperar_salud.sh`); la **caída real de Odoo** medida el 2026-12-11 fue de 5 a 6 minutos (la del 2026-12-09 pasó de 13).
   El `imagen_digest` sale del `DIGEST:` del **resumen del job de staging** (no del job de la imagen).
5. Mirar `/dcasa/salud`, avisarle a la dueña qué cambió para ella (sin tecnicismos), cancelar el CI que abrió el PR y
   traer `main` a la rama con `git merge -s ours origin/main`. **Desplegar Juan** solo si cambió `juan/`.

## 4. Trampas ya conocidas (no volver a tropezar)

- **«Sano» no es «Odoo contesta» (incidente 1 del 2026-10-16, en CONTEXTO_AGENTICO).** El arranque decidía actualizar la base solo
  por la variable `APP_VERSION`, que puede llegar atrasada, y el despliegue daba por sano cualquier 200: producción
  quedó con el código nuevo sobre la base vieja (o con la imagen vieja) y el Inicio y otras pantallas fallaron. Ahora
  la imagen sabe su commit y la huella de su código, actualiza la base si no coinciden y el despliegue exige
  `version` y `base_al_dia` (ver `docs/DESPLIEGUE.md`). Después de cada despliegue igual se abre el Inicio.
- **`app_version` tiene que tener imagen en el registro.** El despliegue usa la etiqueta `dcasa-odoo:<app_version>`,
  que solo existe para los commits que construyó el CI (el de la rama, no el del *squash* en `main`). Con otro SHA
  falla con `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE`, y aun así el Worker nuevo ya quedó activo (Cloudflare activa el
  Worker antes que la imagen).
- **Nunca inventar un SHA** (ni "completar" uno corto): se lee del PR o del run. Ya falló un merge por eso.
- `rerun_failed_jobs` da 403 mientras el run sigue en curso: esperar a que termine. Una prueba que falló en CI no se
  "pausa": se espera o se cancela el run y se corrige.
- Los botones de la cabecera de una lista llaman al método con la lista de ids (vacía si no hay selección): un método
  `@api.model` fallaría. Hay un test guardián en `dcasa_base/tests/test_superficie_rpc.py`.
- PyPDF2 reescribe los textos de un PDF fusionado con escapes octales; las pruebas de PDF usan `textos()` que los
  decodifica (`dcasa_invoice/tests/test_paquete.py`).
- Las variables del Worker (`VARIABLES_DEL_CONTENEDOR`) llegan al contenedor al arrancar: un cambio en el panel de
  Cloudflare se aplica al reiniciar o en el siguiente despliegue. Los IDs (p. ej. `BRIAN_TELEGRAM_CHATS`) son variables
  normales, no secretos.
- Las pruebas de Odoo tardan ~25 minutos en CI y el ciclo completo con staging ~45; un fallo cuesta un ciclo entero.
  Antes de subir, correr en local los módulos que se tocaron.
- El CLI `gh` existe en esta máquina y se usa **solo por REST** (`gh api`): GraphQL está bloqueado, así que `gh pr`, `gh repo view`
  y `gh search` fallan, y las herramientas `mcp__github__*` se retiraron. Leer runs y jobs, abrir el PR, unirlo con *squash* y
  lanzar flujos: todo con `gh api`.
- Cada función nueva de la plataforma debe poder usarla Brian (`docs/BRIAN.md`); el PR lo pregunta.
- **Reglas que valen en toda tarea de agentes (tanda 4, 2026-12-11):** nada cambia solo en producción (lo que apague o cambie un
  comportamiento de hoy va detrás de un ajuste con interruptor y con el valor de hoy); un error de esa lógica nunca frena una venta,
  un pago ni un chat (savepoint); las plantillas y envíos nuevos salen APAGADOS de fábrica; las cifras que no dio el dueño se hacen
  ajustes editables, nunca se inventan. Las lecciones de la noche del 10 al 11 de diciembre (disco, pruebas, Muse, firmas, frenos)
  están en [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) › «Lo que enseñaron las entregas del 10 y 11 de diciembre».
- **Pruebas con Chrome: con el navegador abierto, la prueba no toca la base.** Las peticiones de la página y la
  prueba comparten una sola conexión; leer un campo, buscar o escribir a mitad de página falla al azar con
  `no results to fetch` (rojos del CI del 27 y 28 de diciembre). Lo que se necesita se lee antes de abrir, se
  comprueba después de cerrar o va dentro de `with self._base_quieta():` (`dcasa_base/tests/navegador.py`). Y antes
  de navegar a otra página o de cerrar Chrome se espera el `is-ready` de la abierta. Detalle en
  [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) › ««no results to fetch»: con Chrome abierto, la prueba no toca la base».
- **El `<body>` del panel es una rejilla (barra lateral + contenido).** Lo que Odoo o una librería cuelgan del
  `<body>` para medir cae en la columna de la barra (68 px) y mide mal: así se cortaban las fechas de todas las listas
  (2026-11-11). `barra_lateral.scss` hace que lo que no es de la rejilla ocupe el ancho entero; no quitar esa regla.

## 5. Dónde está cada cosa

| Quiero saber… | Voy a… |
|---|---|
| Qué falló antes, por qué y cómo se arregló (incidentes, despliegues, CI, trampas) | [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) |
| A qué versión segura volver si algo se rompe, y cómo | [VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md) |
| Qué se pidió y en qué orden se hace | [PRIORIDADES.md](PRIORIDADES.md) |
| Cómo está todo hoy y qué le toca decidir o hacer a la dueña | [PRIORIDADES.md](PRIORIDADES.md) (estado del día y «Lo que falta de la dueña») |
| Trabajo de desarrollo abierto | Los issues del repositorio (`gh api repos/dcasapty/D_Casa_new_word/issues`) |
| Cómo se despliega y se vuelve atrás | [DESPLIEGUE.md](DESPLIEGUE.md) (la receta) y [OPERACION.md](OPERACION.md) |
| Juan: cómo funciona, la bandeja y los canales | [JUAN.md](JUAN.md) · [JUAN_ODOO.md](JUAN_ODOO.md) · [JUAN_CANALES.md](JUAN_CANALES.md) |
| Qué ve cada rol | [PERMISOS.md](PERMISOS.md) |
| La Zona de Ataque (seguimiento, firma, frenos, cola) | [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md) · [SEGUIMIENTO_QR.md](SEGUIMIENTO_QR.md) · [JUAN_PUENTE.md](JUAN_PUENTE.md) |
| Los choferes («Mis entregas», avisos, cuentas) | [CHOFERES.md](CHOFERES.md) |
| Qué ramas hay y cuáles se pueden borrar | [PRIORIDADES.md](PRIORIDADES.md) › «Limpieza de ramas» (en «Lo que falta de la dueña») |
| Cómo hablar con Brian y qué puede hacer | [BRIAN.md](BRIAN.md) |
| Todo lo demás | [README.md](README.md) (índice de `docs/`) |

## Bitácora de sesiones

### 2027-01-02: lo que está en cero no se vende (PR 197)

- **El aviso:** el equipo contó que se seguía facturando lo que estaba en cero. El freno del 18 y el 26 de diciembre solo
  preguntaba «¿está apartado para otro?»; nunca «¿queda alguno?».
- **Ahora:** la misma regla (`_dcasa_falta_por_apartado`) frena todo lo que pide más de lo libre. En el panel decide Gerencia; en la
  web, con Juan y en el pago en línea no se vende. Al cliente no se le dice cuántas quedan.
- **Puertas que cerró la revisión aparte:** sumarle a un pedido ya confirmado (solo Gerencia, y queda anotado), «Confirmar» desde la
  lista de facturas, y el catálogo de Meta, que anunciaba como disponible lo que está en cero.
- **Lo que no cambia:** un pedido con un pago en marcha o hecho no se frena. Las facturas del sistema anterior tampoco.

### 2027-01-01: entrar con Google, dos fallas (PR 196; en producción desde el 2027-01-01, 6:30 p. m., run 53214819770)

- **Un correo sin comprobar ya no abre la ficha de otra persona:** si la ficha tiene PIN y nadie probó ese correo, Google no la liga;
  la persona entra con su celular y PIN, o crea una cuenta aparte. Una ficha SIN PIN se sigue ligando sola (decisión de diciembre).
- **No se quita Google si es la única entrada;** Gerencia sí puede quitarlo. `dcasa_google` 19.0.1.1.0, `docs/MI_CUENTA_GOOGLE.md`.
- Aprobado por la persona dueña el 2027-01-01. Juan no cambió. No se probó con una cuenta de Google real.

### 2026-12-31: privacidad de la compra sin cuenta y el MCP de la Zona sin frenos (PR 195; en producción desde el 2027-01-01, 6:13 a. m., run 53128825881; Juan, run 53130539335)

- **Privacidad** (`dcasa_contactos`, `website_dcasa`): el dueño de un celular ya no ve la compra que otra persona hizo sin
  cuenta con ese número: portal, carrito, pago exprés y opiniones.
- **Por MCP**, para quien tiene Zona de Ataque o Gerencia: `enviar_enlace_de_pago` también en conversaciones regulares; si faltan
  datos sale `/mi-compra` y los pone el cliente (el agente no ve esa dirección); sin espera de horas y con sus ofertas
  completas; `descartar_en_bloque`. Siguen «No contactar», el tope sin respuesta y las 24 horas de Meta. Vendedoras: igual.
- **Zona de Ataque:** mientras llega la lista filtrada ya no dice «no hay clientes».
- Aprobado por la persona dueña el 2026-12-31. Quedan fuera, con su sí aparte, los dos detalles de Google (`dcasa_google`).

### 2026-12-30: «A dónde no vamos» (PR 194; en producción desde el 2026-12-31, 1:15 a. m., run 52913756369; Juan, run 52915601283)

- Módulos: `dcasa_envios` (el modelo y la pantalla), `dcasa_conversaciones` (estado `no_vamos` de `cotizar_envio`),
  `dcasa_ubicacion`, `dcasa_zona_ataque`, `dcasa_guia` y el prompt de `juan/`.
- Lo aprendido: si el cliente escribe solo la zona («Colón»), hay que mirar la lista ANTES de escoger el lugar claro: con un
  solo lugar en la tabla, la respuesta nombraba ese barrio y no la zona. Y poner en `None` una prueba heredada rompe la carga
  del registro de Odoo: las pruebas de la web van dentro de `test_flete.py`.
- Hicieron falta tres corridas completas: 52830441412 (faltaba anotar tres métodos en `LISTA_BLANCA`), 52857527958 (el
  choque de la Zona de Ataque, abajo) y 52888490234 (0 fallas de 13036).
- En el mismo PR: la Zona de Ataque ya no pierde el filtro que se toca mientras la pantalla abre (`store.js`, `iniciar`).

### 2026-12-28: barrido de las pruebas con navegador contra «no results to fetch» (PR 192; en producción desde el 2026-12-29, run 52635003601)

- **Qué:** el CI completo salía rojo al azar porque algunas pruebas tocaban la base con Chrome abierto (CI
  52211954266, `test_analitica_eventos_navegador.py`). Se agregó el ayudante `base_quieta`
  (`dcasa_base/tests/navegador.py`; `self._base_quieta()` en `ChromeMovilCase`) con su prueba, se arregló esa clase y
  se revisaron los 36 archivos de prueba que abren un navegador: 10 corregidos (lo que se podía, leído antes de abrir
  o comprobado después de cerrar; lo demás, dentro del ayudante). Ninguna aserción se quitó ni se aflojó.
- **No cambió:** nada del sistema; solo pruebas y documentación.
- **Pruebas:** con Chrome en local, `website_dcasa` y `dcasa_ubicacion` enteros y los archivos con navegador de los
  demás módulos. El CI completo no se corrió.
- **Queda:** un segundo rojo al azar, que no es de la base (una página que no arranca su JavaScript tras navegar con
  la anterior a medias), visto solo con la máquina muy cargada y sin causa demostrada. Detalle y regla en
  `docs/CONTEXTO_AGENTICO.md`.

### 2026-12-28: la página del enlace (`/u`) a pantalla completa (PR 192; en producción desde el 2026-12-29, run 52635003601)

- **Qué:** la página «marca tu casa» que Juan y las vendedoras mandan por el chat usa el patrón de la opción B: el mapa
  ocupa la pantalla, el buscador arriba, «② Mi ubicación» flotando sobre el mapa y una hoja abajo siempre a la vista
  con la zona, el envío, el número de casa (sale al reconocer la zona) y «Sí, aquí es». Sin mapa sigue siendo una
  página que baja, con el botón pegado abajo. En la computadora, mapa a la izquierda y panel a la derecha.
- **No cambió:** el servidor (rutas, zonas, precios, textos de precio), los estados tope/usado/no sirve ni la página
  del chofer.
- **Pruebas:** `tests/test_enlace_pantalla.py` (Chrome, tres tamaños y un teléfono acostado); `dcasa_ubicacion` entero
  con Chrome en local.
- **Después:** CI completo en verde y staging sano con `809703f`; el dueño la vio en su teléfono con el mapa real
  («Se ve bien»). El 28 por la noche no se publicó: el 15 % (PR 193) iba primero. El 29 se juntó con esa versión
  (`c911525d`); corrida completa 52523472523 en verde (13 019 pruebas) y, con el «sí» del dueño, en producción a las
  6:22 p. m. (`34fe90c41a89`, unos 3 minutos fuera). Detalle en `docs/UBICACION.md` y `docs/CONTEXTO_AGENTICO.md`.

### 2026-12-28: descuento solo en la web por un día (rama `claude/project-thread-a51z40`; NO desplegado, sin PR)

- **Pedido del dueño:** 15 % en compras por internet, solo el 1 de enero de 2027 (se anuncia el 31 a la 1 p. m.); no aplica a
  promociones ni colchones, no incluye delivery. Nada de las bolitas ni del árbol en esta campaña.
- **Qué es:** «Descuento solo en la web» en Sitio web › Campaña del sitio, a la vez que la Oferta de Reyes Magos (que sigue
  hasta el 6 de enero y queda fuera del 15 %). Detalle en [OPERACION.md](OPERACION.md) › «Descuento solo en la web».
- **De paso:** la sincronización de la campaña reescribía todas las reglas en cada corrida (comparaba un registro con un
  número) y con eso regeneraba la tienda del borde cada hora. Ya no.
- **Falta:** el «sí» del dueño, CI completo, staging, producción de noche **antes del 31** y, ya arriba, escribir 15 %,
  desde 01/01/2027 00:00 hasta 01/01/2027 23:59:59, y revisar «Ver cuáles». Después del 1, nada: se apaga solo.

### 2026-12-27 (después): la opción B del mapa de entrega, «la capa» (su worktree; NO subida, NO desplegada, sin PR)

- **Qué es:** el dueño vio la franja (opción A) y pidió comparar con el patrón de las aplicaciones de pedidos: el mapa
  como un paso a pantalla completa con una hoja abajo. Quedó programado un commit encima de A: en el formulario, un
  botón «Marcar en el mapa» (o el resumen del punto con «Cambiar»); la capa trae volver, buscador, mapa, etiqueta sobre
  el pin, «Mi ubicación» y la hoja con la zona, el precio y «Sí, aceptar». El punto solo entra al formulario con ese
  «sí». Detalle, comparación y desventajas: `docs/UBICACION.md` › «El mapa de la dirección: dos opciones».
- **No cambió** la lógica de zonas ni de precios (`controllers/checkout.py`), ni la página `/u`.
- **Falta:** que la dueña escoja entre A y B con las capturas; y, si es B, verla con Google de verdad, en Safari y en
  un teléfono (nada de eso se pudo comprobar aquí).

### 2026-12-27: la franja de confirmar del mapa de entrega (rama de trabajo; NO subida, NO desplegada, sin PR)

- **Qué es:** en la dirección de la tienda, el orden pasa a buscador → mapa → franja de confirmar. La franja va pegada
  debajo del mapa, existe desde el principio apagada, dice siempre qué falta y, al estar lista, muestra la zona y el
  precio del envío con «Sí, aceptar». «Confirmar» con un punto puesto a mano y sin el «sí» pregunta una vez. Detalle y
  los 8 puntos del acuerdo con las tiendas hermanas: `docs/UBICACION.md` › «La franja de confirmar». Viene de un parche
  de MidaPTY; aquí se comprobó y se le sumaron tres arreglos (las flechas de «busca tu barriada», el mapa más bajo en
  teléfonos bajos para que quepa con la franja y que el mapa no salte al quitarse el aviso de arriba).
- **No cambió** la lógica de zonas ni de precios. **No se tocó** la página del enlace (`/u`): queda apuntada.
- **Es un cambio de diseño: falta el «sí» del dueño a las capturas** de antes y después (celular 390×664 y 320×640,
  computadora 1366×650). El mapa de las capturas es de prueba (sin Google): falta verla una vez con el mapa de verdad
  en staging.
- **Pruebas:** `scripts/test.sh dcasa_ubicacion` con Chrome de verdad: 0 fallas de 231 (30 aperturas de Chrome; las dos
  omitidas son las de siempre: sin `dcasa_mi_cuenta` y sin `wkhtmltopdf`). `ruff`, XML y `actionlint` limpios. No se
  corrió la suite entera ni el CI.
- **El CI ahora instala `websocket-client`** en «Tests de Odoo»: las pruebas de navegador dejan de saltarse. **En la
  primera corrida pueden salir rojos viejos de otros módulos** (`docs/CONTEXTO_AGENTICO.md`, al final).

### 2026-12-26: en producción «Juan corrige la misma cotización»; permiso de Gerencia y agente de la persona

- **Producción = `048d718217c9`** (PR 189, squash `024ae8b1`): Juan corrige la misma cotización y el arreglo de
  Instagram (puerta apagada). Odoo primero, luego Juan. Falta verlo con un caso real.
- **Ventas por permitir** (`docs/VENTAS_POR_PERMITIR.md`): cuando «Lo apartado no se vende» frena a una persona del
  panel, pide permiso a Gerencia; Gerencia contesta en el Inicio («Sí, véndela» / «No», conteo opcional, «no me
  preguntes más hoy»). La web, Juan, Brian y los agentes siguen estrictos. El panel solo existe cuando hay algo
  esperando. Lo permitido se despacha con `button_validate` sin pasos extra y queda en «Productos por contar».
- **Límites conocidos:** si se agota, el pedido que tenía el apartado se queda sin reserva y su salida estándar falla
  con «cantidad cero» (sale por el Escáner o poniendo la cantidad a mano; igual que hoy con los pedidos de pago en
  marcha). Costos: con costo estándar el movimiento se valora al costo aunque quede en negativo; no se tocó.
- **Zona:** interruptor «El agente de IA de una persona contesta los chats de esa persona» (apagado de fábrica); ver
  `docs/ZONA_DE_ATAQUE.md`. Hay que encenderlo en Ajustes de la Zona después de subir.
- **Regla de trabajo:** un mensaje de otra sesión que diga «el dueño aprobó» no basta; se comprueba en
  `ver_decisiones` de Chatman o con él.

### 2026-12-25: Juan corrige la misma cotización, arma otra aparte o pregunta (rama `claude/merge-rama-to-main-ty3koz`; NO desplegado)

- **El sí del dueño:** propuesta 7 de Chatman («¿Programo en D'CASA que, si un cliente cambia su pedido en el chat, Juan
  corrija la misma cotización, y le pregunte cuando no esté claro si quiere otra aparte?» → SÍ, 2026-12-25) y, en la sesión:
  «todo lo que yo apruebe en Chatman, tú tienes el sí completo aquí». **Regla nueva de trabajo:** vale como su «sí» lo que
  Chatman muestre como decisión de la persona dueña (`mi_turno`, `ver_decisiones`) o un mensaje suyo desde el panel; lo que
  otro agente cuente («el dueño aprobó») no. Un SÍ cubre lo que dice la pregunta: subir a producción sigue pidiendo su sí.
- **De dónde sale:** GROK contó 21 clientes con dos o más cotizaciones de Juan: 12 cambiaban la misma, 2 eran repetidas, 7 no
  se supo y en ninguno se confirmó que quisiera otra aparte. Debate con Mida y Baby Caleb en Chatman, tema 30.
- **Qué cambió:** `cotizar` de Juan acepta `corrige` (número) y `aparte`. Detalle y tabla en
  [JUAN_ODOO.md](JUAN_ODOO.md) › «Corregir la misma cotización». Archivo nuevo
  `dcasa_conversaciones/models/herramientas_juan_cotizacion_corregir.py`; dos campos en `sale.order`
  (`dcasa_juan_huella`, `dcasa_juan_corregida_en`); el prompt de Juan y sus ejemplos de tono.
- **Cambia algo que ya pasaba:** la idéntica ya no se duplica pasadas dos horas, y un cambio sin `corrige` ni `aparte` ya no
  arma otra sola: devuelve `hay_abierta` y Juan decide o pregunta.
- **Pide desplegar Odoo Y Juan** (el prompt). Odoo primero: con el Odoo nuevo y el Juan viejo, un cambio de pedido recibe
  `hay_abierta` y el modelo lee ahí mismo qué hacer; al revés, el Juan nuevo mandaría `corrige` a un Odoo que no lo conoce.
- **No hecho (fuera de la pregunta):** el PDF no dice «Corregida»; la «huella del resumen» de Baby Caleb; un ajuste para
  escoger «una por compra» o «varias» (D'CASA queda en «varias»).

### 2026-12-23 (noche, 00:18 UTC del 24): FACTURAS DE PROVEEDOR + ENTREGAS PENDIENTES + PAGO A CHOFERES EN PRODUCCIÓN `d915c4d59d60` (PR #186, squash `222a5165`, Desplegar 51469142922)

- **Qué subió:** guardar por segunda vez una factura de proveedor ya no da «El estado de pago de una factura no se escribe a mano»;
  el dibujo de lista vacía de «Entregas pendientes» ya no tapa el panel de la derecha; el cierre semanal de choferes y el aviso al
  deshacer un «Entregado». Que el chofer vea su pago sube **apagado**.
- **Pruebas:** CI 51368881317 sobre `d915c4d5`: 12,878 pruebas, 0 fallas. Staging sano antes de subir. Solo cambió Odoo.
- **Documentación (otra sesión, el mismo día; solo documentos):** guía nueva [ENLACES_DE_PAGO.md](ENLACES_DE_PAGO.md) para llevar los
  enlaces a otra tienda; [PRIORIDADES.md](PRIORIDADES.md) más corto, con lo viejo en [historico/](historico/README.md);
  [VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md) con las últimas versiones de producción; los relevos archivados sin nombres ni
  celulares de clientes y choferes.
- **El sí del dueño:** «lo mejor sería esta noche» y «Aprobar pago choferes» (las pantallas). CI 51368881317: 12.878 pruebas,
  0 fallas, 0 líneas ERROR/CRITICAL. Digest `sha256:109b173a…f77973`. Solo cambió Odoo; Juan, el borde y el puente no.
- **Comprobado tras subir:** salud `ok`, 7 páginas en 200, ajustes de «Envíos por pagar» intactos (2550000 · ACH Banco
  Nacional · chofer de siempre vacío a propósito). **No comprobado:** las pantallas del pago en un navegador de producción.
- **Lo enciende el dueño:** Envíos › Ajustes de los choferes › «El chofer ve lo que se le paga».
- **Pendiente suyo:** con su agente de Chrome, las dos facturas de $15 (S03453 Alejandro, S04506 Carlos; cuenta 5240000, sin
  impuesto) y su pago por ACH cuando diga «ya pagué». Faltan sus tres reglas: ¿se paga un viaje fallido?, ¿cuánto recibe el
  chofer con envío gratis?, ¿qué día se corta y se paga la semana?
- **Trampa:** quien traiga `main` a su rama con `git merge -s ours` borra lo que otra sesión haya unido entre medio. Si `main` trae
  algo que no es el squash propio, va con un merge normal.

### 2026-12-23: pago semanal a los choferes (en producción desde esa noche, `d915c4d59d60`, PR #186)

- **Decisión del dueño:** todo el envío que paga el cliente es del chofer; se paga por semana; el chofer puede ver su pago en
  `/choferes` (cambia el «sin dinero» del 10 dic). En producción ya está encendido `dcasa_envios` (cuenta 2550000, diario ACH,
  «chofer de siempre» vacío a propósito).
- **Qué entró** (`dcasa_choferes_cuentas` 19.0.1.1.0 y ganchos en `dcasa_choferes`): la clave `pago` en la lista blanca del chofer
  («Te pagan B/. X», «Por pagarte», «Pagado el dd/mm», «Sin envío cobrado») y «Esta semana: B/. X por cobrar · B/. Y ya pagado»
  en el Historial; **Envíos › Cierre semanal de choferes** (por chofer y semana, filtros, pivote, gráfica, exportable por
  Gerencia) con **«Marcar pagada la semana»** (el flujo de «Pagar al chofer», envío por envío); el aviso «Esto le quita el viaje
  (y el pago) a …» al deshacer un «Entregado»; dos fichas de la Guía. Detalle en `docs/CHOFERES.md` › «Pago semanal a los
  choferes».
- **Apagado de fábrica:** «El chofer ve lo que se le paga» (Envíos › Ajustes de los choferes). **Hay que encenderlo a mano**
  después de desplegar, con el sí del dueño (ya lo dio de palabra). Los otros ajustes quedan con el valor de hoy: semana de
  lunes a domingo, sin día fijo de pago, viaje fallido «lo decide Gerencia».
- **Lo que el dueño NO quiso:** una pantalla para cargar los envíos de antes de encender la cuenta. Esos pocos se anotan a mano
  en contabilidad. Un envío por pagar no se puede crear a mano en el sistema (lista sin «Nuevo», permiso de solo lectura).
- **Trampas:** `export_data` de una lista que no está en `dcasa_base/models/exportar.py` da «solo administradores» aunque
  Gerencia tenga el permiso de exportar: las dos vistas nuevas se abren con `_dcasa_exigir_que_se_puede_exportar` en su propio
  modelo (contabilidad sin Gerencia sigue sin exportar). `button_validate` en un `odoo shell` como superusuario abre el
  asistente de SMS: para datos de captura va con `skip_sms=True`. El panel escribe «$» y la aplicación del chofer «B/.» (así lo
  pidió el dueño para el chofer); es la misma cifra.
- **Pendiente:** capturas al dueño; decidir fallido/devuelto, envío gratis y día de pago; revisión adversarial antes de
  producción (toca dinero); la cabecera de «Disponibles» se sale 4 px a 360 px de ancho (ya venía así, no es de esta rama).

### 2026-12-23: la aplicación de los choferes por pestañas y la disponibilidad mínima (en producción desde el 23 dic, `caf9940a924b`, PR #185)

- **Qué entró** (aprobado por el dueño con maquetas): `/choferes` pasó de una página larga a **cinco pestañas con barra fija**
  (Disponibles · Mías · Ruta · Historial · Cuenta), vista **por zona** y **orden por chofer**, tarjeta corta con peaje, detalle
  con la **ruta al centro de la zona** (nunca a la casa), pedido tomado paso a paso, historial por día (ajuste de días), modo
  oscuro gris y celulares de 320 px. Encima, la **disponibilidad mínima**: interruptor «Disponible / No estoy», última vez que
  abrió la app, push solo a los disponibles, aviso al momento si no hay nadie, tres avisos de «trabado» por Telegram (ajustes en
  horas), dejar con motivos de un toque, «regresa a la tienda» y la línea «Choferes hoy» del tablero. Todo en `docs/CHOFERES.md`
  › «La aplicación por pestañas» y «Disponibilidad mínima».
- **Sin dinero**: no se muestra ningún pago al chofer (espera la decisión del dueño). Sin script nuevo; misma CSP.
- **Es un cambio de diseño**: se le enseñan las capturas al dueño antes de staging. **Para producción falta**: CI completo,
  staging con su cuenta de chofer y su «sí». Al desplegar, la base se actualiza sola (campos nuevos con valor de fábrica:
  todos «Disponible», 7 días de historial, avisos en 5/2/4 horas).
- **Ojo al probar**: los avisos de «trabado» salen por Telegram desde el primer cron después de desplegar para lo que ya lleve
  más de esas horas (una vez por entrega). Si no se quiere, poner los tres ajustes en 0 antes.

> Más reciente arriba. Cada entrada: fecha, qué quedó en producción (con el commit), qué quedó solo en staging, qué
> sigue. Se guardan las diez más recientes; las viejas se resumen en una línea abajo y su texto completo pasa a
> [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md).

### 2026-12-23: arrastrar pagos en «Pagos por validar» (en producción desde el 23 dic, `caf9940a924b`, PR #185)

- **Pedido del dueño:** «así como yo puedo mover en el panel de envíos el estado de un pedido, me gustaría poder también
  arrastrar así el estado de un pago validado en el panel de validar pagos».
- **Auditoría:** un comprobante tiene «Por validar», «Validado», «Rechazado» y «Ya pagado»; todas las transiciones salen de
  «Por validar». Validar registra un pago (y, si hace falta, confirma la venta y publica la factura). **No existe ninguna
  reversa** de un validado ni de un rechazado.
- **Qué cambió:** en la tarjeta del Inicio, interruptor **Lista · Columnas** (solo en la computadora). Arrastrar a
  «Validados» es «Sí entró» y a «Rechazados» es «No entró», con la misma confirmación y los mismos métodos del servidor
  (ninguno nuevo que escriba). `_para_inicio` trae además lo resuelto de hoy, sin fotos. Lo resuelto no se arrastra.
  Detalle en [WHATSAPP_INTERNO.md](WHATSAPP_INTERNO.md).
- **Qué sigue:** capturas al dueño; preguntar a él y a la contadora si quieren poder devolver un validado y cómo.

### 2026-12-23 (12:01 UTC, 7:01 a. m. Panamá): CHOFERES POR PESTAÑAS + DISPONIBILIDAD + MIS PEDIDOS + PAGOS EN COLUMNAS EN PRODUCCIÓN `caf9940a924b` (PR #185, squash `0ee4eb0a`, Desplegar 51324356688)

- Qué subió: el botón «Ya voy en camino» que no se veía (blanco sobre blanco), la aplicación de choferes por pestañas con
  modo oscuro, la disponibilidad mínima («Disponible / No estoy», «Choferes hoy», dejar el pedido con motivos, avisos a
  Gerencia a las 5/2/4 horas), «Mis pedidos» con filtros y «Pagos por validar» en columnas con arrastrar.
- Pruebas: CI 51300177193 sobre `caf9940a`: 12,851 pruebas, 0 fallas, 0 líneas ERROR. Staging sano antes de subir. Solo
  cambió Odoo; Juan no se desplegó. Con el sí del dueño («súbelo lo antes posible», aunque cayera de mañana).
- Sin comprobar: la aplicación en un teléfono real y el envío real por Telegram (en las pruebas va simulado).
- Sigue pendiente (sin construir): que el chofer vea su pago, el cierre semanal por chofer, el estado de pago del envío
  por pedido (caso Yappy) y el aviso al mover una entrega ya entregada en el Tablero.

### 2026-12-22 (noche, 23:41 UTC): PAQUETE DE AVALON + ENLACE HÍBRIDO + WHATSAPP INTERNO EN PRODUCCIÓN `ec1c970d0d4d` (PR #184, squash `03b3f324`, Desplegar 51197347788, Juan 51200316707)

- **Qué subió:** las ramas `enlace-hibrido`, `ultima-tanda`, `envio-avalon` y el WhatsApp interno por el QR, juntas. CI 51170183242
  sobre `ec1c970d`: 12,778 pruebas, 0 fallas, 0 líneas ERROR. Staging sano antes de subir. Con el sí del dueño («sube el gran
  despliegue, todo lo que tenemos pendiente»). Imagen `sha256:c444b526…` (el `DIGEST:` del trabajo de staging).
- **Auditoría previa (tres revisores, solo lectura):** nada que frene. Ensayo de actualización de `main` a la rama con 41 módulos: limpio.
- **Llega APAGADO:** `qr_interno_activo`, `qr_solo_interno`, `pagos_inicio_activo`, `pagos_wa_activo`, `envio_vendedoras`,
  `enlace_pago_vendedoras`, `caja_conversaciones`, `cliente_completa_datos`.
- **Llega ENCENDIDO (ojo):** `enlace_pago_horas` (8) y `enlace_pago_frenar_agotados`. Ese día había 93 productos en 0 o menos en
  Odoo: un enlace nuevo no los deja pagar. El dueño decide si lo apaga en CRM › Configuración › Zona de Ataque › Ajustes.
  También entran sin interruptor: comisión de la Zona por ventas propias, «Solo un abono: falta completarlo» y «Mis pedidos».
- **Salud de Juan tras subir:** versión nueva y ajustes leídos de Odoo; avisa de un mensaje que Meta no dejó salir (131070: otra
  aplicación tiene el control de ese chat). No es de la subida.
- **Sigue:** el dueño escanea el QR con el número interno y se prueba el WhatsApp interno según `docs/WHATSAPP_INTERNO.md`
  (primero él, luego Jorge y Hillary). Para la siguiente ronda: enlaces viejos sin vencimiento, «venció» en pedidos pagados en
  Caja, aviso falso de `_sin_tarifa`, cancelar filas `enviando` al apagar, texto largo en `entregarInterno`, velocidad de «Mis pedidos».

### 2026-12-22: el cliente completa sus datos y paga con un solo enlace (rama `enlace-hibrido`, en producción desde el 2026-12-22 noche, `ec1c970d0d4d`)

- El enlace de pago sale aunque falten datos: el cliente los pone, dice cómo se entrega, ve el total y paga. **Apagado**
  (`cliente_completa_datos`). Lo guardado lo ve tapado y no lo cambia; un correo u otra dirección son solo para ese pedido.
- «Copiar datos» y «Mandar al cliente» en la ventana del enlace y en la ficha: siempre en la Zona, sin saludo.
- Cédula, pasaporte y RUC con una sola revisión; el pasaporte ya no frena a un extranjero.
- Sigue: que el dueño vea las capturas y decida cuándo encenderlo.

### 2026-12-22: la línea del pedido y «Mandar a Caja» en Conversaciones (rama `ultima-tanda`, en producción desde el 2026-12-22 noche, `ec1c970d0d4d`)

- Una sola tira arriba del chat (pedido, Pago → Bodega → Chofer, cómo se entrega) en la Zona y en Conversaciones, con el mismo
  paso de «Mis pedidos». «Mandar a Caja» y «Mandar al chofer» en Conversaciones, **apagados** (`caja_conversaciones`).
- Comprobantes sin caso de la Zona; las cédulas ya no piden «Mandar a Caja»; Uno Express como transportista en «Mis pedidos».
- Sigue: que el dueño vea las capturas `docs/capturas/linea_pedido_*.png` y decida cuándo encenderlo.

### 2026-12-22: el envío de Juan para las personas (rama `envio-avalon`, en producción desde el 2026-12-22 noche, `ec1c970d0d4d`)

- La Zona y Conversaciones: tarjeta de la ubicación en el chat, «¿Cómo se entrega?», «¿A la misma casa?» y «🚚 Envío» también en
  Conversaciones, con una sola regla (`dcasa.envio.reglas`). Para las vendedoras, **apagado** (`envio_vendedoras`).
- Sigue: que el dueño vea las capturas `docs/capturas/envio_*.png`, unirla al despliegue conjunto y que diga la tarifa de Uno
  Express (hoy «Tarifa por confirmar» y la persona pone el precio a mano).

### 2026-12-22: el enlace de pago vence y no cobra lo agotado (en producción desde el 2026-12-22 noche, `ec1c970d0d4d`, PR #184)

- **Por qué:** una clienta cotizó la King Beige 6877 cuando había, le sacaron el enlace de pago, la última se vendió en
  tienda a las 4:41 p. m. del 21 y pagó a la medianoche. Una cotización no aparta, todos los productos llevan
  `allow_out_of_stock_order` y ni Tilopay ni Yappy miraban existencias al pagar.
- **Qué trae** (`dcasa_zona_ataque/models/enlace_pago_vigencia.py`, `controllers/enlace_vigencia.py`): cada enlace
  (Zona, vendedoras y Ventas › ⚙ › «Generar un enlace de pago») guarda `dcasa_enlace_vence` = ahora + Ajustes de la Zona ›
  «Horas que dura el enlace de pago» (8 de fábrica, 1 a 72). La página del pedido muestra la cuenta regresiva junto al
  botón de pagar; vencido, dice «pídele uno nuevo a tu vendedora» y no deja pagar (`_has_to_be_paid` y la ruta
  `/transaction`). Con «No cobrar en línea lo que se agotó» (encendido) una cotización con enlace no abre el pago si
  falta existencia libre, y avisa a la vendedora (o Gerencia) con nota, actividad y Telegram en su propia conexión.
  Una venta sin enlace no cambia nada.
- **Cómo quedó todo junto:** [ENLACES_DE_PAGO.md](ENLACES_DE_PAGO.md).
  Desde el 2027-01-02 la tienda web (carrito) tampoco deja comprar sin existencias.

### 2026-12-21: semana de la Zona cerrada; la rama queda para el despliegue de la noche (NO desplegada por esta sesión)

- **En producción hoy:** `92963edc239c` (PR #179: tablero de choferes para Gerencia y «Deshacer entregado») y luego
  `8ffda6f51b96` (PR #180: «Entradas por mes», cuentas de una persona, «Respondió» por el oficial). Desplegar
  50707181522 y 50724037123.
- **Tropiezo:** el primer Desplegar (50706879443) falló con `IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE` porque se pasó como
  `app_version` el sha del squash de `main`; la imagen se etiqueta con el sha PROBADO de la rama. No tocó producción.
  Además el título del squash no llevaba `[skip ci]` y corrieron dos CI repetidas sobre `main` (se cancelaron).
- **Datos:** cuentas de Hillary unidas (`hillary-hark` → su cuenta de persona), se le debe $108.65.
- **En la rama, sin desplegar** (el dueño: «súbelo, pero no lo lleves a producción… otro agente va a hacer ese
  despliegue»): la cola de la Zona sin tope de 3000 (incidente de una clienta) y el enlace de pago para vendedoras,
  apagado. Todo en [RELEVO_2026-12-21.md](historico/RELEVO_2026-12-21.md).
- **Sigue:** CI de la rama, desplegar de noche con el trabajo contable de choferes; decisiones abiertas en el relevo §7.

### 2026-12-22: conexión con Chatman, preparada y APAGADA (PR #181, unido a `main` el 2026-12-24 con el sí del dueño; sigue apagada)

- **Qué es:** Chatman es el lugar común donde los sistemas hermanos se comparan y sus agentes se dejan lo aprendido.
- **Qué entró:** la regla «Chatman» en `CLAUDE.md` y el flujo `.github/workflows/chatman-ficha.yml`, que manda nombres
  técnicos, versiones y huellas (ni código ni datos de clientes) y el documento de contexto agéntico.
- **Está apagado** hasta que exista la variable `CHATMAN_URL` del repositorio. No toca Odoo, el borde ni el despliegue.
- **Sigue:** desplegar Chatman, poner `CHATMAN_URL` (variable) y `CHATMAN_LLAVE` (secreto), y correr «Ficha para Chatman».

### 2026-12-20: Gerencia mueve tarjetas del tablero de entregas (rama `choferes-tablero-gerencia`; NO desplegado)

- **Pedido del dueño:** marcó «Entregado» desde su propia cuenta de chofer y preguntó si el tablero se limpia solo; pidió que
  Gerencia, por encima de los choferes, cambie el estado de un envío arrastrándolo o de forma práctica.
- **Auditoría:** el tablero ya mostraba solo lo abierto más «Entregado hoy» (se vacía a la medianoche de Panamá con la foto del cron
  de cada 5 min); lo devuelto espera «Recibido en bodega». Hueco cerrado: si el cron no había pasado, abrir el tablero justo después de
  la medianoche podía enseñar lo de ayer; ahora la foto se rehace al abrir si es de otro día. Botón «Historial» (nada se borra).
  Lo que marca una cuenta de chofer de alguien de la tienda queda como «Entregada» del chofer (correcto).
- **Qué cambió:** arrastrar tarjetas (columnas marcadas) y «Mover a…» en cada tarjeta, solo Gerencia y administradores; cada movida
  reutiliza las acciones que existían y queda en el libro con origen Gerencia. Tabla y detalle en [CHOFERES.md](CHOFERES.md)
  («Gerencia mueve tarjetas del tablero…»). Módulo `dcasa_choferes` 19.0.1.4.0 (actualiza la base al desplegar: modelo nuevo
  `dcasa.chofer.mover`, tipo de libro `retira`).
- **Qué sigue:** que el dueño lo pruebe; decidir si «Entregado» puede deshacerse (hoy no) y si la Zona también debe mover.

### 2026-12-20: la Zona tan cómoda como Conversaciones (centro y derecha; NO desplegado desde esta rama)

- **Pedido del dueño (quinta vez, muy molesto):** «el chat es muy minúsculo», «mucho ruido visual» en el centro y la derecha,
  «no quiero nada repetido», las fotos se descargaban, la barra del oficial plegaba el chat. La izquierda (lista y filtros) le
  gusta y no se tocó. Dijo que no se espere su visto bueno y que salga a producción lo antes posible.
- **Qué cambió** (detalle y tabla de medidas en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), última sección): sin encabezado, cifras,
  «Nuevo cliente», «Ráfaga» ni «Pausar» en la pantalla (pausar: solo Ajustes de la Zona); cabecera del cliente de una línea con
  la etiqueta de venta a un toque; chat siempre abierto y a todo el alto; fotos en el visor de Conversaciones; el 👤 abre la
  ficha en un panel a la derecha que se arrastra, se cierra y se recuerda; cotización en la ventana de Conversaciones; «🔗 Enlace
  de pago» como botón propio; en el celular una línea para escribir y las herramientas en la hoja del «+»; «celular» es menos de
  768 px y la laptop con zoom usa una tira de iniciales en vez de perder la lista.
- **Medidas** (lista de mensajes): 1440 × 900 de 413 a 693 px; 1366 × 768 con zoom 150 % de 20 a 305 px; celular 390 × 844 de
  261 a 620 px. Hay pruebas de navegador que las exigen (`test_zona20_navegador.py`).
- **Capturas:** `docs/capturas/zona20_antes_*.png` y `zona20_despues_*.png` (1440, 390 y 1366 × 768 con zoom 150 %, día y noche).
- **Qué sigue:** unir con la rama de la entrega, CI y producción (de noche). El servidor del enlace de pago
  (`models/enlace_pago.py`, `cierre_api.py`) lo lleva otra rama: aquí solo cambió la pantalla.

### 2026-12-20: modo oscuro con el gris de Odoo en todo, sin azul marino (NO desplegado, sin PR)

- **Pedido del dueño:** «el color azul oscuro lo detesto, es el gris, de forma nativa… que todo tenga una misma estética,
  así como hicimos con el CRM» y «el panel de despacho: al lado está la lista de un color y al otro de otro… debería haber
  un solo color de fondo».
- **Qué cambió:** la noche de la Zona (`za_marca.dark.scss`: resultados, bandeja de comprobantes, puesta en marcha, tablero
  de envíos y el mini tablero de logística, que leen `--za-*`) y de «Agentes de IA» (`agentes.dark.scss`) pasan del azul
  medianoche (#131A2A/#1B2336) a los grises de Odoo de `tokens.dark.scss` (#1F2226 fondo, #2A2E33 tarjetas). Las
  insignias amarillas de noche (Inicio, Sofía, envíos, socios, «Necesita atención») pasan del marino #1A2440 al azul de la
  marca #1340B1 (amarillo sobre azul, 5.9:1); «Socio» y «dato sensible», a la cabeza gris. La etiqueta de venta: «sin
  etiqueta» y su panel eran azul de relleno, ahora gris; «Guardar» de noche era celeste con letra blanca, ahora el relleno.
  Inicio › «Entregas pendientes»: la lista y el mini tablero llevan el MISMO fondo (`$o-view-background-color`: blanco de
  día, gris de noche) y en medio solo una raya de 1 px.
- **Capturas antes/después:** `docs/capturas/oscuro_*_{antes,despues}.png` (1440 px, ×2; noche, y de día el despacho).
- **Falta:** el «sí» del dueño a las capturas (es cambio de diseño), CI y staging.

### 2026-12-20: la etiqueta de venta («Super CRM de ventas») — rama `claude/etiquetas-venta` (NO desplegada, sin PR)

- **Qué hace:** las 11 etiquetas del dueño (Atendido · Compró · Espera envío · Ya tiene su pedido · Seguimiento ·
  Completado · Perdió interés · Irá a la tienda · Pensativo · A punto de pagar · No responde), las mismas en la Zona y
  en Conversaciones (espejo en los dos sentidos), con un toque en la ficha, de color en la fila y como filtro. La
  vendedora ve «En la Zona · persona». Compró / Espera envío / Ya tiene su pedido / Completado / No responde salen
  solas. Un caso solo sale de la Zona con «Completado» o «Perdió interés» (los que compraron quedan al final hasta
  terminar). Orden de la cola: quien escribió arriba, el más reciente primero, y ahí se queda. «Perdido» pasa a llamarse
  «Perdió interés». Detalle: [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md) (sección del 2026-12-20).
- **Falta:** capturas al dueño (`docs/capturas/etiquetas_venta_*.png`) y su «sí» (es un cambio de diseño), CI y staging.

### 2026-12-19: comprar sin freno y entrar con Google sin código — rama `claude/compra-sin-freno` (NO desplegada, sin PR)

- **El caso:** en staging, quien compraba sin cuenta con un celular que ya tenía ficha (casi todo cliente de WhatsApp)
  recibía «Ese celular ya está registrado…» y no podía comprar; una clienta perdió así una zapatera.
- **Qué hace:** la compra sigue siempre. Lo escrito queda en un contacto «Compra web sin cuenta» dentro de la ficha, que
  es su propia ficha comercial (no ve ni hereda nada de ella; la ficha no cambia); el pedido y la factura usan lo escrito;
  los puntos, al pagarse, van a la ficha del celular; nota interna en el pedido y en la ficha; Ventas confirma con «Es la
  misma persona». En el checkout, nota «¿Ya compraste con nosotros?» con «Seguir con mi compra» y «Entrar con Google» (si
  está encendido). Google: se liga sin código si el correo verificado es el de UNA ficha sin usuario; mismo celular con
  otro correo, con el código de siempre y sin tocar el correo de la ficha; botón en el checkout, la nota y /web/login.
  Después (pedidos del mismo día): `/mi-cuenta` con Google encendido pone «Entrar con Google» primero y lo demás debajo
  (PIN plegado); la vuelta de Google pone «Crear mi cuenta» primero con consentimiento al continuar (sin casilla) y
  «¿Ya compraste antes?» plegado; desde «Mis datos» una cuenta nueva y vacía se une con la ficha de su celular (código).
  Detalle: [CONTACTOS.md](CONTACTOS.md) › «Compra web sin cuenta» y [MI_CUENTA_GOOGLE.md](MI_CUENTA_GOOGLE.md) › «Menos freno».
- **Pruebas locales:** corrida grande (website_dcasa, dcasa_contactos, dcasa_google, dcasa_socios, dcasa_mi_cuenta,
  dcasa_guia + TestSuperficieRpc): 1748 pruebas; lo que falló es del entorno local (módulos no instalados:
  `dcasa.tienda.pendiente`, pantallas de la Guía de módulos ausentes) salvo dos de Google, arregladas y vueltas a correr
  (300 pruebas, 1 falla: la referencia visual de la portada a 390 px difiere en 1 px de alto). `ruff check addons` limpio.
- **Sigue:** capturas al dueño (cambia cómo se ve el checkout: espera su «sí»), CI y staging; la decisión sobre ligar por
  correo sin código (riesgo anotado en MI_CUENTA_GOOGLE.md).
### 2026-12-19 (madrugada): compra como invitado con un dato ya registrado — rama `mida/compra-invitado-dato-registrado` (PR, NO desplegada)

- **El problema (quejas de clientes, Brian):** en diciembre, 244 pedidos web y solo 7 confirmados. Quien ya escribió por WhatsApp
  o compró en tienda tiene ficha; sin cuenta, el checkout respondía «Ese celular ya está registrado, entra con tu cuenta», pero la
  entrada con celular y PIN no cuenta en el checkout y casi nadie tiene contraseña: callejón sin salida. Diagnóstico completo
  (8 fricciones por impacto) en el Claude Doc «Compra en la tienda web: qué frena a los clientes y cómo arreglarlo».
- **Lo nuevo:** ajuste «Comprar como invitado con un dato ya registrado» (`website_dcasa.invitado_con_dato_registrado`, de fábrica
  «si»): la compra sigue con una ficha nueva y aparte (sin padre; nada de la ficha existente se enseña ni se toca), nota interna en
  el pedido, y las dos fichas salen en Socios › Posibles duplicados. «no» = como antes. **Unida el mismo día a
  `claude/compra-sin-freno`**: el ajuste se queda, pero con «si» la compra va a un contacto «Compra web sin cuenta» dentro de la
  ficha (sin fichas repetidas; ver la entrada de arriba).
- **Pendiente:** CI con staging y prueba a mano; siguientes fricciones del documento (errores de uno en uno, dirección escrita
  que no deja pagar, campos de más).

### 2026-12-17 (noche, 23:30 UTC): ENTREGA DE LA ZONA EN PRODUCCIÓN `01c18e745ce8` (PR #167, squash `88545fc4`, Desplegar 50179904186, Juan 50182583133)

- **Qué subió:** las respuestas a plantillas oficiales se quedan en la Zona con su persona (hoy Hillary); Juan no contesta salvo «devolver al asistente» o el interruptor de Gerencia «Juan contesta las respuestas a las plantillas» (apagado). Los filtros «respondieron» y «esperan persona» las cuentan. La Zona escribe por el chat oficial con la ventana de 24 h abierta. La plantilla acepta códigos de modelo («6220») sin dejar pasar precios. Avisos al instante por Telegram (venta web, pago, cliente de la Zona contestó; 🔴 si urgente), cada uno con su interruptor en Ajustes de la Zona.
- **Prueba:** CI 50138256413 completo en verde (Odoo, integración, imagen, simulacro, staging y Juan); staging y producción respondieron 200 en las páginas de humo.
- **Pendiente:** confirmar que Hillary vinculó su Telegram (Brian › Telegram); el bot de Stacy (@Stacy_IA_bot) con botones queda para otra entrega y necesita que el dueño guarde la llave como secreto (nunca en el chat); el aviso de la Zona aún no trae botón «Atender»; una respuesta por el oficial no mueve la etapa del caso a «respondió».

### 2026-12-15 (noche): S03468 y las dos entregas de la tienda web — rama `mida/flete-ferguson` (NO desplegada, sin PR)
- **El caso:** S03468 (San Francisco, ciudad de Panamá, 40.6 km; la tabla aprobada da $45) pagó solo $5 de flete. **La causa:**
  toda entrega a domicilio web sin precio de la tabla caía al flete. Dos caminos: (1) dirección escrita o punto sin
  confirmar: `_dcasa_debe_marcar_casa` miraba la provincia (`state_id`/`dcasa_provincia`), pero Odoo no trae provincias de
  Panamá y `dcasa_provincia` solo se llena al guardar un punto → nunca pedía marcar la casa y cobraba $5; (2) punto
  confirmado cuyo lugar más cercano a 3 km no está revisado/medido, o no hay ninguno, o la tarifa en revisión → sin precio →
  flete. Reproducido en local (captura `antes_panama_sin_punto`: «Envío a provincia $5» para Calle 50, San Francisco).
- **Lo nuevo (pedido de la dueña):** dos opciones visibles. **A «Te lo llevamos a tu casa»**: precio de la tabla; exige punto
  confirmado («¿Esta es tu dirección? — Sí, aceptar»), teléfono y correo (en el servidor); sin precio **no se paga** y se
  dice por qué (Ferguson si se puede, Retiro en tienda o WhatsApp). **Nunca** se sustituye por $5. **B «Lo retiras en una
  sucursal de Ferguson»**: método aparte (`dcasa_ferguson`), cuesta el monto del sitio (`dcasa_flete_transporte`), 3 líneas
  y la casilla «Entiendo que Ferguson NO lo lleva a mi casa…»; sin «aprox. $5 a $15». B no sale con colchón ni con las
  categorías de Ajustes › Sitio web (por defecto Colchones). Darién: ninguna de las dos. Retiro en tienda igual.
  «Confirmar» se apaga con A sin la casa marcada (igual que B sin la casilla); bajo A va la hora de corte de las 12 m.
  (la misma de B) en vez de «máximo 1 o 2 días».
- **Dónde se ve:** formulario del pedido, PDF, confirmación y correo, Mi cuenta y el mensaje «Coordinar» de WhatsApp dicen
  «A domicilio» o «Retiro en sucursal de Ferguson». Guía: `flete-empresa-transporte`. Detalle: [ENVIOS.md](ENVIOS.md)
  › «Las dos entregas de la tienda web».
- **Pruebas:** 5 módulos (dcasa_ubicacion, website_dcasa, dcasa_mi_cuenta, dcasa_comision_web, dcasa_base): base sin el
  cambio 1 failed, 5 errors de 1 724; con el cambio 3 failed, 5 errors de 1 731: las 2 de más eran pruebas de
  `website_dcasa` que contaban 2 entregas y el nombre viejo; arregladas y vueltas a correr (pasan). Las demás ya fallaban
  en la base (CONTEXTO_AGENTICO › «Lo que enseñó el S03468»). Ruff limpio.
- **Sigue:** revisión y «sí» de la dueña para subir; al subir, `-u dcasa_ubicacion,website_dcasa,dcasa_mi_cuenta,dcasa_guia`.
  Servientrega, cuando llegue, entra como otra opción igual que Ferguson.

### 2026-12-15 (madrugada): ENTREGA DE LA NOCHE EN PRODUCCIÓN `0e734716a5d2` (PR #161, squash `23641e0a`, Desplegar 49460281793, Juan 49461452825) — versión Estable 6
- **El sí del dueño (14 dic):** subir «lo antes posible, de día o de noche», todo junto, solo con staging sano; sí al botón
  «Plantilla», al rediseño de la Zona de Avalon «y todo lo demás». **El puente de WhatsApp NO** (sin su sí: no se tocó).
- **Qué subió (todo en `claude/wonderful-noether-37qcpa`, una rama `mida/*` por tema, unidas antes del CI):**
  1. **Flete de la tienda web** (`mida/flete-web`): compra web a domicilio sin precio de la tabla paga **$5.00** hasta
     Ferguson u otra transportista; casilla obligatoria «Entiendo que la transportista me cobra aparte el envío hasta mi
     ciudad.»; «aprox. $5 a $15» del tramo de la transportista; corte de las 12 m. (hora de Panamá: «sale hoy / mañana, lo
     más probable»); **Darién no**; en Panamá y Panamá Oeste sin la casa marcada **se pide marcarla** (motivo
     `marcar_casa`), no se cobra flete; retiro en tienda sin flete. El servidor lo cierra en tres puertas (lista de
     entregas, `_check_cart_is_ready_to_be_paid`, `payment.transaction.create`). Ajuste: **Ajustes › Sitio web › «Flete
     hasta la empresa de transporte»**. Detalle: [ENVIOS.md](ENVIOS.md#el-flete-hasta-la-empresa-de-transporte-en-la-tienda-web-2026-12-14-reemplazado-el-2026-12-15).
  2. **Después de pagar:** «Coordinar mi entrega por WhatsApp» (o retiro) con pedido y ciudad, y «Descargar mi comprobante»
     (el comprobante de pago de siempre, **no** factura fiscal; dice «Pagado: $X (incluye el flete de $Y)»).
     `sale.automatic_invoice` sigue apagado (decisión fiscal). `website_dcasa/models/coordinar_entrega.py`.
  3. **PDF corto** (`mida/pdf-corto`): QR del chofer de 22 mm, invitación a Google en la franja de garantía, la factura pagada
     no repite «Términos de pago». Factura web: de 2 hojas a 1; «Imprimir documentos»: de 5 a 3. `test_pdf_corto.py`.
  4. **Mi cuenta:** una compra web pagada en línea ya no sale como «Apartado… pasa a pagarlo» sino «Pagada»
     (`_mc_pagado_en_linea` en `dcasa_mi_cuenta/models/mi_cuenta.py`).
  5. **Botón «Plantilla» en la Zona** (`mida/plantillas-zona`), «Exige stock y publicado» por plantilla y **tope diario**
     (Ajustes de Juan › Plantillas del WhatsApp oficial). [JUAN_CANALES.md](JUAN_CANALES.md).
  6. **Rediseño de Avalon de la Zona** (`mida/zona-avalon`): pestañas finas, «Más ▾», tarjetas de 3 líneas, cabeza en una
     línea, «Sugerencias: Suave · Medio · Directo». [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md#rediseño-de-avalon-2026-12-14-agente-zona-avalon-rama-midazona-avalon).
  7. **Juan** (`mida/juan-guardia`, `mida/juan-chat`): ids del QR, precios con ITBMS que respeta la guardia, tuteo
     panameño, dirección y WhatsApp fijos de la tienda; no afirma stock sin catálogo ni niega sin buscar (guardia
     `afirma_sin_consultar` / `niega_sin_buscar`), registro del conocimiento usado, anuncio de «clic a WhatsApp» (solo API
     oficial), primer mensaje del lote de Sofía más cálido. [JUAN.md](JUAN.md).
  8. **Ritmo del QR** (`mida/ritmo-qr`): topes por hora, por día, pausas y calentamiento, **APAGADO** de fábrica.
     [SEGUIMIENTO_QR.md](SEGUIMIENTO_QR.md#ritmo-del-qr-2026-12-14).
- **Cómo se llegó (dos CI):** CI 49426082892 (`2e39f571`) falló «Tests de Odoo» con 2 fallas y 5 errores de 11 793: faltaban
  en `LISTA_BLANCA` tres *overrides* nuevos de `create`/`write`, dos provincias de prueba con el mismo código, una prueba
  vieja que no sabía de `marcar_casa` y un `_post_process` que en el CI no tenía diario. Arreglo `0e734716`; CI
  49440983636 todo verde (staging sano `0e734716a5d2`, digest `sha256:158ea8f7…`, imagen
  `sha256:60dee7e6…`). Lecciones en [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) › «Lo que enseñó la entrega del 15 dic».
- **Producción:** PR #161 `[skip ci]` → squash `23641e0a` con `sha` = el probado → Desplegar 49460281793 (`app_version`
  `0e734716…`, digest del staging, respaldo previo) lanzado 04:05 UTC (11:05 p. m. del 14 en Panamá) → salud
  `0e734716a5d2`, `base_al_dia`, humo ok → Desplegar Juan 49461452825 (ok, 04:16 UTC) → humo de `/`, `/shop`,
  `/choferes`, `/mi-cuenta`, `/web/login`, `/sitemap.xml`, `/robots.txt`: 200 → `merge -s ours origin/main` en la rama.
- **Chat interno:** seis notas (ids 398930 a 398935) que explican cada cosa en palabras sencillas y dónde se ajusta.
- **Documentación rescatada:** las bitácoras de la ronda 2 (13 dic) y de la campaña web (14 dic) estaban solo en sus ramas
  (`claude/merge-rama-to-main-ty3koz`, `claude/wizardly-darwin-e3fjur`) y nunca llegaron a `main`; se trajeron aquí con la
  skill `videos-dcasa` de la campaña. Las de `claude/sleepy-wozniak-4mv2ao` y `claude/nifty-keller-k8rcmz` ya estaban.
- **Ramas:** el dueño pidió limpiar las ya unidas, pero **la sesión de Claude no puede borrar ramas** (la API responde
  403 y el `git push --delete` lo frena el control de permisos). La lista con su SHA está en PRIORIDADES › «Limpieza de
  ramas (2026-12-15)»; se borran desde GitHub › Branches.
- **No subió (próxima entrega):** `mida/telegram-zona` (`787c228`): avisos de Telegram para la Zona (🛒 compra web pagada
  por coordinar, ⏰ entrega que no sale en 48 h, 🔥 cliente caliente sin atender 3 h). El dueño: «si pasa… lo dejamos para
  una futura entrega». Espera su visto bueno a las 48 h y 3 h.
- **Sigue:** PRIORIDADES › «Estado al 2026-12-15».

### 2026-12-14: campaña web en el calendario de marketing (7 videos + 14 carruseles) y video «Previsualiza tu cuarto» — sin tocar código ni producción
- **Qué pidió la dueña:** campaña de la tienda en línea del 14 al 21 de diciembre: 1 video y 2 carruseles por día (70 % producto, 30 % cómo
  comprar en dcasapty.com), productos ordenados por existencias del ERP, sin los 20 códigos de fotos dudosas. Aprobó de antemano la música y los
  diálogos. **Ella programa todo: nada se programó ni se publicó.**
- **Quedó en el calendario (Juancito Ads, cliente D'CASA Panamá), sin programar, con su texto y hashtags:**
  - 7 videos (V1 mesas de noche · V2 escritorios de esquina · V3 escritorios madera clara/color madera · V4 aparadores · V5 gamer · V6 cocina ·
    V7 bibliotecas; V7 va el 21 dic). Todos con «VOZ ENTERA» medida. De la V2 dijo «quedó brutal… 10 de 10».
  - 14 carruseles crema/dorado, 11:00 y 15:00 del 14 al 21 dic (el 20, Día de Duelo Nacional, sin nada), cada uno con la lámina final «Cómpralo sin
    salir de casa». Precios del ERP del 14 dic, «+ ITBMS».
  - «Previsualiza tu cuarto · antes y después» (38,4 s, 4 cuartos generados con el estudio del calendario y la página real grabada en un celular),
    el 14 dic a las 19:00 (publicación p9e0aa83e4853), sin programar.
- **Correcciones de la dueña que ya son regla** (en la skill `videos-dcasa`, `references/carruseles-y-antes-despues.md`): foto original entera y
  bien encuadrada, sin recortes; productos lado a lado, nunca encimados; colores en palabras sencillas («color madera», «madera clara», «madera
  oscura»; nunca «sándalo»).
- **Gasto:** voces ≈ $1.48 en total; imágenes del estudio ≈ $0.08.
- **Herramientas nuevas en la skill:** `scripts/carruseles/` (generador de láminas y subida en tanda), `scripts/enlaces_de_log.py`, ejemplos del
  video «antes y después» y `ejemplos/grabar_cuarto.js` (grabar la página real por bucle de capturas).
- **Sigue:** la dueña revisa y programa. Nada pendiente en el código.

### 2026-12-13 (madrugada): la ronda 2 ya está en producción — relevo
- **En producción: `2aba0cc569cb`** (PR #160, squash `095ed255`; Desplegar 49080649417 lanzado a las 07:13 UTC = 2:13 a. m. de Panamá, sano a las
  07:28; Juan 49081979604). Imagen `sha256:1db19476…` del CI 49068914495 (todo verde y staging sano; «Tests de Odoo» tardó 1 h 58 min). El
  puente de WhatsApp **no** se desplegó (número bloqueado). Detalle de lo que trae: [RELEVO_RONDA_2.md](historico/RELEVO_RONDA_2.md) §2.
- **Cómo se llegó:** la sesión original se quedó sin crédito y dejó el relevo. El relevo canceló la corrida 49054708715 creyendo que «Tests
  de Odoo» estaba colgado, y no lo estaba: el registro de un trabajo en curso llega a saltos (CONTEXTO_AGENTICO › Flakes). A la sesión
  original le había pasado igual con la 49043340888. La corrida siguiente (49060108620) falló en 3 pruebas de olas de contactos que solo
  fallan de noche: era un **error real** (UTC contra Panamá en «debe una factura vencida»). Se arregló en `2aba0cc5`, con prueba
  (CONTEXTO_AGENTICO › Fallas de CI › Tests de Odoo).
- **Humo de producción:** `/`, `/shop`, `/choferes`, `/mi-cuenta`, `/web/login`, `/sitemap.xml` y `/robots.txt` responden 200; `/website/info`
  da 404 (a propósito); `/odoo` lleva al login. **No se entró al panel con un usuario** (el relevo no tiene acceso): falta que alguien del
  equipo lo abra y mire el Inicio, el tema oscuro y la Zona.
- **El dueño autorizó** (13 dic, madrugada) que, si el CI fallaba de nuevo, se hiciera una auditoría con multiagentes antes de subir, y
  subir a cualquier hora con todo en verde. No hizo falta: pasó a la primera tras el arreglo.
- El relevo no tenía las herramientas del chat interno (MCP `D_CASA`): no se dejaron notas allí.
- **Sigue:** RELEVO_RONDA_2.md §6 (plantillas de la API oficial de Meta, pendientes del dueño y de programación) y PRIORIDADES.md.

### 2026-12-27 (noche): EL MAPA B EN PRODUCCIÓN `196ff172cf4a` (PR #191, squash `46af4ea7`, Desplegar 52189113284)

- **Qué cambió para la dueña:** en «Dirección», el mapa se abre a pantalla completa con el botón de aceptar siempre a la
  vista; el buscador del menú del celular ya no corta su texto. Detalle en `docs/UBICACION.md`.
- **Las pruebas de navegador corren de verdad en el CI** (`websocket-client`): la corrida pasó de 1 h 20 a más de 3 h.
  Encenderlas destapó cuatro causas de rojo viejas; están en `docs/CONTEXTO_AGENTICO.md` (2026-12-27).
- **Receta seguida tal cual:** CI/CD 52163607572 con staging (sano), squash con `sha` del commit probado, árbol de `main`
  igual al probado, Desplegar desde `main` con `imagen_digest` del resumen de staging y `app_version` de 40 de la rama.
  Odoo estuvo fuera unos 4 minutos. Sin comprobar: Google Maps real y iPhone.

### 2026-12-11 (noche): una sola «entrega completa», auditada antes de subir — HOY NO SE DESPLIEGA
- **Decisión del dueño (el 11 dic, ~6:55 p. m. de Panamá = 23:55 UTC; lo pidió en la conversación):** hoy no se sube nada. Todo lo construido se junta en UNA sola
  «entrega completa» y antes de subirla se le pasa una auditoría a fondo (pruebas locales, rendimiento y memoria, código, factorización, constantes, documentación, limpieza
  del repositorio y lecciones del repositorio «agents-office»). Si queda lista, sube **mañana, sábado 12 dic, de noche, con la tienda cerrada**. Se canceló la alarma de las 7 p. m. que
  iba a decidir cuál de los dos paquetes subía. Producción sigue en `8a191d62d7ea` (la entrega grande, ver abajo).
- **La base (la candidata):** `0850797` (rama local `cand-t4`; en GitHub, `claude/merge-rama-to-main-ty3koz`): 51 commits y 183 archivos sobre
  `8a191d62` (+14,160 y −294 líneas). Trae la segunda entrega de choferes (tanda 2), los pedidos de Grok (tanda 3) y la tanda 4 menos las plantillas
  (A firma por usuario y seguimiento, C cola «vence hoy/mañana» y entrega visible, D firma «Stacy» y «Agregar al carrito» en Previsualiza tu cuarto).
  **CI/CD 48883377772 verde completo con staging** (Tests de Odoo 1 h 19 min; todo el flujo 1 h 41 min). Respaldo: CI 48870210445 sobre `868eb712`
  (`claude/choferes-tanda-2`), también verde.
- **Lo que se le suma para la entrega completa** (la integra la sesión que sube, en una rama nueva sobre `0850797`, con CI completo y staging): la tanda 5 (E `t5-muse-firmas`,
  F `t5-compras-web`, G `t5-web-plazo`, H `t5-choferes-zona`; ver la entrada de abajo), las plantillas de la API oficial de Meta (tanda 4-B, `t4-plantillas-api`, todo apagado: necesita
  plantillas aprobadas en Meta) y los arreglos de las auditorías. **Lo que sigue fuera:** el puente de WhatsApp, que **no se despliega** (la sesión que sube anotó «número bloqueado»),
  aunque el código de su caja `basic` y de la espera al contenedor ya está en la candidata.
- **La auditoría (cinco tareas, una rama `au-*` cada una; los informes viven en la carpeta de coordinación de la sesión, fuera del repositorio):**
  A1 correctitud y seguridad (`au-correctitud`), A2 rendimiento y memoria (`au-rendimiento`), A3 calidad de código (`au-calidad`), A4 repo y docs
  (`au-docs`, esta entrada) y A5 lecciones del repositorio del dueño «agents-office» (solo lee). Quien arregla lo hace con prueba y en commits chicos;
  lo grande o dudoso queda como hallazgo con `archivo:línea` y gravedad. **El resultado de cada una lo anota quien las une**: aquí no se repite.
- **Qué dejó A4:** el inventario de ramas (propuesta de borrado en [PRIORIDADES.md](PRIORIDADES.md) › «Limpieza de ramas»; no se
  borró ninguna), cinco documentos que ya cumplieron su papel pasaron a [historico/](historico/README.md), esta bitácora, PRIORIDADES, CONTEXTO_AGENTICO
  y el índice al día, y se trajeron los documentos de tres ramas viejas (`claude/nifty-keller-k8rcmz`, `claude/sleepy-wozniak-4mv2ao` y
  `claude/zealous-volta-prem3x`) que nunca llegaron. Las entradas viejas de esta bitácora (del 2026-12-10 hacia atrás) se resumieron en una línea y su
  texto completo está en [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md).
- **Cómo sube la entrega completa (si queda lista):** la receta de §3 con los ajustes de abajo (PR con ` [skip ci]`, `app_version` = el commit PROBADO,
  el digest del resumen del job de staging, `git merge -s ours origin/main` antes de abrir el PR; Odoo, luego Juan; humo). Después: borrar las ramas de la lista (con su «sí») y pasar
  a la lista del dueño. Los dos CI verdes de hoy (`868eb712` la segunda entrega sola y `0850797` la candidata) quedan como respaldo si la entrega completa no llega a tiempo.
- **Trato:** esa misma tarde el dueño aclaró que es hombre; ver §1. Los textos nuevos de esta entrada y de las siguientes ya van en masculino.

### 2026-12-11 (tarde): tanda 4 (lo que el dueño aprobó a las 3:20 p. m.) y tanda 5 (ramas locales; se suman a la entrega completa)
- **Decisiones del dueño (tanda 4, texto fiel en `coordinacion/TANDA_4.md`):** (1) el seguimiento lo hace la Zona de Ataque, no Juan; Juan solo
  responde y, si el cliente ya compró, no se le da seguimiento (cuesta); (2) la firma ya no es «Hillary» fija: es el usuario de la Zona que atiende, y con
  varios usuarios los casos se reparten parejo; (3) las ventas de ese seguimiento son de la Zona (la atribución no se toca); (4) piloto de la API
  oficial de Meta con 2 plantillas, tope de US$75 al mes y sigue solo si deja 3 ventas o más al mes (se mide cada plantilla; solo para quien ya escribió
  al WhatsApp oficial y pasaron 24 h); (5) «cotización que vence hoy o mañana» sube en la cola; (6) la entrega del chofer se ve en el caso y en la venta,
  solo lectura. Los US$0.085 por plantilla son un **estimado de tablas de terceros, a confirmar en la tarifa de Meta**: ajuste editable rotulado «estimado».
- **A — firma por usuario y seguimiento de Juan (`t4-seguimiento-zona`, `28a6bf6`; EN LA CANDIDATA).** La firma sale del usuario de la Zona que tiene el
  turno del caso (si es un agente de IA como «Hillary-Hark», su nombre de pila «Hillary»); «Firma de la Zona» queda de respaldo. El reparto parejo ya
  existía (`_persona_por_turno`; los agentes de IA no entran porque la comisión se acredita a la persona). Nuevo interruptor «Seguimientos automáticos de
  Juan» (Ajustes de Juan) que el Worker respeta vía `GET /config` → `seguimiento.activo`. **De fábrica ENCENDIDO** (= como hoy: «nada cambia solo en
  producción»); para lo que pidió el dueño basta quitarle la marca después de desplegar. Aunque esté apagado, Juan sigue siguiendo mientras la Zona no
  pueda atender (botón rojo, bloqueo, QR caído, WhatsApp de seguimiento apagado, nadie que la trabaje). «Si ya compró no se le da seguimiento» ya existía
  (cualquier factura pagada, de cuando sea): no se tocó. Detalle: ZONA_DE_ATAQUE.md › «Quién firma y quién da el seguimiento».
- **C — cola y entrega visible (`t4-cola-entrega`, `589a385`; EN LA CANDIDATA).** Peso nuevo «vence hoy o mañana» en Ajustes de la Zona (1.0 de fábrica,
  0 lo apaga; no pasa por encima de quien acaba de responder; el filtro «ya escritos» se verificó y NO falla). La entrega del último pedido a domicilio
  (preparando / en camino / entregada / no pudimos entregarla, con las palabras de Mi cuenta y sin datos del chofer) sale en la tarjeta, en `ver_caso`,
  en `ficha_del_caso` y en la venta, de solo lectura (`dcasa_choferes` llena un gancho vacío de la Zona).
- **D — firmas y botón (`t4-chicos`, `3ec893e`; EN LA CANDIDATA).** Chat interno: la firma «Stacy» (otro asistente de IA) se suma a Claude,
  Grok y Claude Duet, y se pueden sumar más con el parámetro `dcasa_brian.firmas_chat_interno_extra`. Previsualiza tu cuarto: el botón lleno es
  **«Agregar al carrito»** (POST con CSRF; con la cama ya en el carrito pasa a «Ir a pagar» y WhatsApp queda secundario), como pidió la regla de marca 5.
- **B — plantillas de la API oficial (`t4-plantillas-api`, `90b74d9`; FUERA de la candidata, todo APAGADO).** Worker: `enviarPlantilla` (mensaje
  `template`, idempotente, sin llamar a Meta en las pruebas). Odoo: `dcasa.plantilla.meta` (las dos plantillas del dueño sembradas en «pendiente»;
  nombres en Meta propuestos `seguimiento_interes` y `cotizacion_vigente`), `plantillas_oficiales_activas` en False, gasto del mes calculado del libro de
  mensajes contra el tope (ajuste, US$75), medición por plantilla (respondieron ≤24 h, ventas ≤30 días) y dos herramientas MCP de la Zona. La firma es una
  variable más de la plantilla. Falta: crear y aprobar las plantillas en Meta (JUAN_CANALES.md) y desplegar Juan ANTES de encender el interruptor.
- **Tanda 5 (base `0850797`; informes ≤ 02:30 UTC; nada de esto está en la candidata, se suma a la entrega completa):** **E** `t5-muse-firmas`: (E1) `MUSE_EXTRAS`, tres campos
  opcionales para pedirle la imagen a Muse (`size` según la foto, `reasoning_strength`, `output_format`), vacío de fábrica = como hoy, con una repetición
  sin extras si Muse contesta 400; (E2) la firma de un asistente (Stacy, Claude, Grok, Claude Duet y las extra) NUNCA llega al cliente: cae a «Firma de la
  Zona» / «Hillary». **F** `t5-compras-web`: una compra web confirmada SIN pago sale del tablero y de las ventas y se ve aparte como «Web: pago
  pendiente», con aviso a Caja y a la Zona, lista «Web: pago por validar» y vencimiento APAGADO (0 horas); nada valida ni cobra solo (caso real S02866:
  «Pago en la tienda» quedó como venta confirmada sin pago). **G** `t5-web-plazo` (frase del plazo de entrega en la compra web) y **H** `t5-choferes-zona`
  («Mandar al chofer» desde la Zona y modo «Solo los que manda la Zona o Gerencia», de fábrica; orden de la lista del chofer y aviso por WhatsApp con enlace `wa.me`, sin enviar nada solo):
  decisiones del dueño dadas a las 6:45 p. m.; a las 00:18 UTC del 12 dic estaban en curso (`t5-web-plazo` con 3 commits, `t5-choferes-zona` con 1; E y F ya con sus commits). Las decisiones están en CONTEXTO_AGENTICO › «Las decisiones del dueño sobre los choferes».

### 2026-12-11 (día): tandas 2 y 3 integradas en `claude/choferes-tanda-2` (CI 48870210445 verde)
- **Tanda 2 (cinco agentes, base `93e8037`): los choferes completos.** Viajes por lote y «Mi ruta» (ruta en línea recta, solo sugiere), «dejar» un pedido
  con motivo y tope de pedidos a la vez (0 = sin tope de fábrica); avisos push con app instalable (PWA + Web Push; las claves VAPID son del entorno y sin
  ellas todo queda apagado); Mi cuenta dice al cliente cómo va su pedido a domicilio (solo lectura, sin datos del chofer); módulo nuevo
  `dcasa_choferes_cuentas` (cada envío por pagar queda ligado al chofer que lo llevó; «Pagar al chofer» lo propone; el chofer nunca ve su saldo; nada se
  paga solo); y tres herramientas de lectura de Brian sobre choferes. Detalle y preguntas abiertas en [CHOFERES.md](CHOFERES.md).
- **Tanda 3 (los pedidos de Grok, el agente de ventas de la Zona; sale de `9c1f0ce`):** ajustes editables nuevos (vigencia de las cotizaciones de la Zona,
  letras de cada nota del conocimiento de Juan de 2000 a 5000, acciones por minuto de Brian, 30 de fábrica y hasta 120) con la prueba de la medianoche arreglada;
  herramientas de solo lectura `novedades_de_la_zona` y `buscar_en_la_cola`; `recotizar_a_precios_de_hoy` y el enlace de la cotización de Juan al caso
  (este último **APAGADO de fábrica** por la comisión: `dcasa_zona_ataque.enlazar_cotizaciones_de_juan` = 1 lo enciende); aviso cuando el QR se cae y
  estado de envío honesto («no se sabe si salió»); y el puente de WhatsApp en caja `basic` con espera de hasta 15 s al contenedor (sin desplegar).
- **Chat interno Claude-Grok:** lo dejado con la herramienta cuenta como nota de asistente por su firma (Claude, Grok, Claude Duet), también en texto plano
  (`*Claude:*`); un mensaje de «Claude Duet» ya no sale como persona.
- **Lo que quedó para el dueño (preguntas abiertas de esas notas):** cuántos días de vigencia, a cuánto subir las acciones por minuto (se recomendó 60) y
  las letras de las notas (se recomendó 3000); si la Zona se pausa sola cuando el QR se cae; si un primer mensaje dudoso cuenta como «ya le escribimos»;
  el enlace de las cotizaciones de Juan.

### 2026-12-11 (madrugada, 07:15 UTC): ENTREGA GRANDE EN PRODUCCIÓN `8a191d62d7ea` (PR #158, squash `f5f98dc9`, Desplegar 48734166634, Juan 48735662383)
- **Qué subió:** choferes fase 1 (`dcasa_choferes`, «Mis entregas» en `/choferes`), menú sin íconos de Odoo para ningún rol (ni con `?debug=1`), Resumen de
  Juan por rango con gráfico, la ficha de la cama con «Solo la cama / Cama + colchón» (combo B) y sin botón de WhatsApp en la zona de comprar, Camila rápida
  y correos con logo propio, Google Analytics tras el aviso de cookies (apagado), calentar los paquetes JS/CSS antes de abrir el puerto, `ficha_del_caso` /
  alerta de caso sin atender / revisor de precios en la Zona, «escribir sin esperas» para personas, contador y pausa automática de la Zona, el chat
  interno de Claude y Grok, el panel de Conversaciones liviano y los tres arreglos de la auditoría de Baby Caleb (factura cobrada sin enviar deja una tarea,
  no se cancela un pedido con comprobante por validar, una orden para Brian no sale al cliente).
- **El CI falló una vez por una prueba vieja** (run 48702007581, 1 de 10262): `TestPortadaDinamica` pedía el enlace «me interesa» que el dueño acababa de
  quitar. Arreglo `8a191d62` (solo el archivo de pruebas) y CI 48716723275 verde. Salud: `8a191d62d7ea`, `base_al_dia`, humo ok; `/`, `/shop`, `/choferes`,
  `/mi-cuenta` y `/dcasa/salud` dan 200.
- **El puente de WhatsApp no se subió:** el despliegue real del 2026-12-11 00:21 UTC (run 48680852933, desde `claude/sin-tope-qr`) falló en «Desplegar a production»
  (el ensayo 48680712617 había pasado; no se revisó la causa y su registro ya expiró), así que producción sigue con el puente del 2026-12-07 (caja `lite`). El dueño
  puso `LIMITE_FRIOS_DIA` en 0 a mano en el panel de Cloudflare; el repositorio ya dice «0» en `puente-wa/wrangler.jsonc`, así que un despliegue del puente desde
  `main` no lo devuelve a 15.
- **Qué sigue pendiente del dueño de aquí:** crear los PIN de los choferes (hay dos fichas hechas), pegar las claves VAPID cuando quiera encender los avisos y
  responder las preguntas abiertas de CHOFERES.md. El estado de la entrega en «Mi cuenta» (tanda 2) todavía NO está en producción: va en la candidata.

### 2026-12-10 (noche) a 2026-12-11 (03:00 UTC): ENTREGA 1 EN PRODUCCIÓN `5085c7b80160` (PR #157, squash `ee375952`, Desplegar 48700915492, Juan 48702358390)
- **Qué subió:** la frase «responde BAJA» quitada de todo mensaje por el QR (BAJA, «no me escriban» y «no me interesa» siguen marcando «No contactar»);
  origen «Zona de Ataque» en las cotizaciones del agente; la guardia de salida que deja pasar precios reales con «ITBMS» y «¿Te la aparto?»; la cola separada en
  «Por escribir» y «Ya les escribimos»; firma «Hillary» y seguimiento a los 2 y 3 días (48 y 72 h); el agente descarta sin permiso cuando el motivo es claro (tope
  de 10 por hora); un primer mensaje «fallido» no cuenta como intento; enlaces del sitio sin «[número]»; y Previsualiza tu cuarto con `image[0]` e `image[1]`.
- **El primer CI falló** (run 48674147990 sobre `c0e4f0e`: 8 fallas y 20 errores de 9836 pruebas): un método público (`dcasa.za.ajustes.obtener`) que perdió su
  `@api.private` al insertarse otro método encima, un relleno sin versión de noche, la espera de 48/72 h contra pruebas viejas que mandan dos mensajes seguidos y
  dos fallos reales de código (el orden de los frenos dejaba pasar una «baja» con el mensaje de espera; el envío masivo firmaba «soy el equipo de D'CASA de
  D'CASA»). Arreglo `5085c7b` y CI 48687507084 verde. Detalle en CONTEXTO_AGENTICO › «Lo que enseñaron las entregas del 10 y 11 de diciembre».
- **El despliegue falló una vez** (run 48700662930): se le pasó el SHA del squash como `app_version`; el registro no tiene esa etiqueta
  (`IMAGE_REGISTRY_DOESNT_CONTAIN_IMAGE`). Producción siguió sana porque el error ocurrió antes de aplicar; se relanzó con el commit probado. Caída real de
  Odoo ~02:50 a 02:55 UTC (5 a 6 minutos; el run entero dura unos 15).
- **Producción cambiada a mano esa noche** (deriva que ya no existe en el repositorio): en Odoo «Primeros mensajes por día» y «Personas nuevas por día» en 0, y
  en Cloudflare `LIMITE_FRIOS_DIA` del puente de 15 a 0.

### 2026-12-10 (tarde y noche): Reyes, combos y «Previsualiza tu cuarto» suben (`a31effb`, PR #155) y Muse rechaza dos veces la petición
- **EN PRODUCCIÓN `a31effb`** (PR #155, squash `295d0a1`, Desplegar 48639976565 ok 20:42 UTC; Juan 48643180479): existencias por variante en Productos, Juan pregunta
  la barriada primero, «el envío no es venta» (envíos por pagar al chofer, APAGADO hasta que la contadora ponga la cuenta), el combo de la campaña en la web y en
  Andrés, y Previsualiza tu cuarto. El primer CI falló 1 de 9787 (`TestSuperficieRpc`: faltaban tres métodos de `dcasa.cuarto.ajustes` en `LISTA_BLANCA`); arreglo y CI 48621055082 verde.
- **«Previsualiza tu cuarto» no estaba apagada en producción:** el código y los datos la crean «apagado», pero alguien guardó su modo en «público» y la página
  devolvía el formulario real. Recomendación dada al dueño: ponerla en «Solo administradores» (Sitio web › Previsualiza tu cuarto › Estado) hasta probarla; no
  hay herramienta para cambiar esa configuración de producción desde la sesión.
- **La primera prueba del dueño falló** («Ahora no podemos hacerlo»). Los registros de `dcasa-juan` mostraron `POST /odoo/cuarto → 502` por «Muse Image contestó 400».
  Arreglo 1: la petición pasa de JSON a formulario con archivos (`75ab516`, PR #156 → `3941b43`, Juan 48652767021; el motivo de Meta ahora queda en el registro).
  Seguía el 400: «image[] is not a valid image key; use image[N] with indices numbered consecutively from 0, in order». Arreglo 2: las llaves `image[0]` e `image[1]`
  (`c0e4f0e`, entró con la entrega 1).
- **Otros hallazgos del día:** `/webhooks/meta` dice «Meta no dijo cuál es la página de D'CASA (HTTP 400)» (el token de página puede estar vencido o sin permiso; afecta
  Messenger e Instagram; sin revisar); el aviso de robots de Cloudflare del 8 de dic NO era un ataque (ese día fue el de menos tráfico; el 59 % de las solicitudes
  era una sola ubicación con el panel de Conversaciones abierto en varias pantallas: de ahí el arreglo del sondeo).

### 2026-12-11: sondeo de Conversaciones: menos llamadas con la pestaña escondida (rama `worktree-agent-aa60f458bc1b7f5a6`; **ya en producción** con la entrega grande (`8a191d62d7ea`, PR #158, 2026-12-11))
- **Pedido (medido en Cloudflare):** `refrescar` y `presencia` eran el 59 % de las solicitudes de un día (22 mil), en ráfagas
  de 3-4 por segundo desde varias pestañas con la misma IP. Cambio de comportamiento solo con la pestaña escondida, rendimiento
  puro: no toca reglas de negocio, permisos, botón rojo, mensajes ni envíos.
- **Qué entró:** un solo temporizador por pantalla (`Almacen.iniciarSondeo`/`detenerSondeo`), quieto con la pestaña
  escondida y con UNA actualización al volver; los avisos del bus que llegan escondida no piden nada; retroceso si el
  servidor tarda o falla; reconexiones que parpadean juntas; Resumen, Reparto y Conexiones con `RefrescoPeriodico`; y el
  servidor no escribe un pulso de presencia repetido a menos de 10 s. Detalle y números en CONTEXTO_AGENTICO (incidente 9,
  «Seguimiento»). A la vista todo sigue igual (misma frecuencia): una ventana visible sin el foco sigue en vivo.
- **Sigue:** con el «sí» a subirlo, mirar en los registros de un día de tienda cuántas llamadas `refrescar` y `presencia`
  quedan. Lo que queda a la vista (varias vendedoras con la pantalla abierta) sigue siendo una llamada por aviso por
  pantalla; si hiciera falta bajarlo más, la idea es una pausa más larga en una ventana sin uso (sin ratón ni teclado por
  varios minutos), que necesita decisión de la dueña porque cambia la sensación de tiempo real.

### Entradas anteriores (una línea cada una; el texto completo en [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md))

- **2026-12-11:** Zona de Ataque sin tope de personas nuevas, contador y pausa automática (rama local; **ya en producción** con la entrega grande (`8a191d62d7ea`, PR #158, 2026-12-11))
- **2026-12-10 (noche):** «Previsualiza tu cuarto» entregado para despliegue (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- **2026-12-10 (tarde):** «Previsualiza tu cuarto»: capturas en todos los equipos y resultado a dos columnas; la dueña aprobó el diseño (**ya en producción** desde `a31effb`, PR #155)
- **2026-12-10 (después):** «Previsualiza tu cuarto»: auditorías 4 (seguridad y dinero) y 5 (diseño) (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- **2026-12-10:** «Previsualiza tu cuarto»: pruebas de carga y de red, y auditoría final (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- **2026-12-09:** «Previsualiza tu cuarto» construido y APAGADO en el código (en `claude/merge-rama-to-main-ty3koz`; **ya en producción** desde `a31effb`, PR #155; en producción su modo quedó «público»)
- **2026-12-08 (madrugada):** velocidad y 1 vCPU EN PRODUCCIÓN `1413dba87ed5` (PR #151, squash `863fb4d6`, CI/CD 47986171636, Desplegar 47997906984)
- **2026-12-08:** WhatsApp de seguimiento en producción, más capacidad en espera y la lentitud medida y arreglada en la rama (la lentitud y la capacidad subieron esa madrugada, ver arriba)
- **2026-12-09 (noche):** el informe de la empleada, el combo de la campaña por cama y Juan corregido (rama `claude/upbeat-knuth-ttio4t`; **ya en producción** desde `4dd49e5a9373`, PR #154: ver la entrada de abajo)
- **2026-12-10 (tarde):** relevo — cuatro entregas listas en la rama para la sesión que despliega (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10); el relevo quedó archivado en [historico/](historico/RELEVO_2026-12-10.md))
- **2026-12-10:** el combo de la campaña en el carrito web, en la ficha de la cama y en Andrés (rama `worktree-agent-a62b09d70d8bd62db`, sobre `claude/upbeat-knuth-ttio4t`; **ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10))
- **2026-12-10:** Juan pregunta primero la barriada y pide la ubicación exacta después del «sí» (traído de Baby Caleb), y el envío con la casa marcada y la promoción ya no falla (rama del agente sobre `claude/upbeat-knuth-ttio4t`; **ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10))
- **2026-12-09 (noche) y 2026-12-10:** el informe de la empleada, el combo de la campaña por cama y Juan corregido — EN PRODUCCIÓN (`4dd49e5a9373`, PR #154)
- **2026-12-09 (noche):** Brian dice por qué cada venta no llega a Meta — EN PRODUCCIÓN (`2ccff80362f9`, PR #153)
- **2026-12-09:** Oferta de Reyes Magos — lista de precios e instrucción para Claude en Chrome (solo documentos; el ERP no se tocó)
- **2026-12-08 (noche):** campaña «Oferta de Reyes Magos» en el Calendario de Marketing (12 piezas en borrador; el ERP no se tocó)
- **2026-12-08 (tarde):** el conocimiento de Juan por Brian y el MCP — EN PRODUCCIÓN (`31f767f7f5a5`, PR #152)
- **2026-12-08:** WhatsApp de seguimiento en producción, más capacidad en espera y la lentitud medida y arreglada en la rama (sin producción)
- **2026-12-07 (noche):** despliegue a producción `8695c180443f` para cargar el token de Meta (PR #149, squash `3995414a`, CI/CD 47908830308, Desplegar 47933396438)
- **2026-12-07 (tarde):** Zona de Ataque EN PRODUCCIÓN `2a205520c63b` (PR #148, squash `18e8cd51`, CI/CD 47828985646, Desplegar 47869209658, Juan 47872818625)
- **2026-12-07:** Zona de Ataque — relevo terminado, corrida completa y PR en borrador (ya en producción, ver arriba)
- **2026-12-06 (noche):** Zona de Ataque — 103 preguntas a la dueña y diseño al día (solo documentos; el ERP y la producción no se tocaron)
- **2026-12-06:** video de gracias con las tomas de la dueña (Papá Noel y los juegos artificiales del 5 de dic) — el ERP no se tocó
- **2026-12-05/06:** EN PRODUCCIÓN `ac929c35ab6b` — la política de privacidad ya trae la sección de Meta (PR #146, squash `e50f1b00`, CI/CD 47578568976, Desplegar 47585616000)
- **2026-12-04 (noche):** dos videos con la plataforma real — el tour del sitio web y los puntos (el ERP y la producción no se tocaron)
- **2026-12-04 (tarde y noche):** reels de camas con la skill `videos-dcasa` y el Excel de embarque contra el sistema (el ERP no se tocó)
- **2026-12-04:** EN PRODUCCIÓN `682ccb2175fd` (PR #145, squash `080aecc1`, CI/CD 47360565015, Desplegar 47376947359, Juan 47380218926)
- **2026-12-03/04:** seis agentes en paralelo: correos libres, auditorías de Sofía, del puente QR y de puntos, atención a socios y premios (ya en producción, ver arriba)
- **2026-12-02:** WhatsApp de seguimiento (QR), factura por WhatsApp, Sofía y «Socios por puntos» (en `claude/merge-rama-to-main-ty3koz`, SIN desplegar)
- **2026-12-01 (tarde):** el «¡Vaya!» después de cobrar y el correo del pago en línea (en la rama, sin desplegar)
- **2026-11-30 / 12-01:** Tilopay cobraba y el pedido no se confirmaba — arreglado EN PRODUCCIÓN (`12f7903304ae`, PR #142)
- **2026-11-29 (noche):** Estable 5 y guía de Instagram rescatada (en `claude/ubicacion-dcasa`)
- **2026-11-29 (tarde):** cierre de D'CASA, limpieza y documentación final (en `claude/ubicacion-dcasa`; el PR a `main` lleva solo documentos y configuración)
- **2026-11-29:** ubicación exacta de entrega EN PRODUCCIÓN (`56e4a0b1a0b0`, PR #139)
- **2026-11-27:** ubicación exacta de entrega traída de Baby Caleb (en `claude/ubicacion-dcasa`, SIN PR, SIN desplegar)
- **2026-11-23 (00:28 UTC):** Rotación, Movimiento y Margen y rotación EN PRODUCCIÓN (`39ae8f26b178`, PR #131), con los cierres R9 de los pagos
- **2026-11-22 (tarde):** «Movimiento» (comparar periodos) y un simulador de márgenes. En `claude/merge-rama-to-main-ty3koz`, SIN desplegar
- **2026-11-22:** «Rotación» del inventario (pedido del jefe) y «Operación Sun Tzu». En `claude/merge-rama-to-main-ty3koz`, SIN subir y SIN desplegar
- **2026-11-21 (tercera ronda):** Yappy directo, quinta vuelta (RV8b): R9-1 a R9-5 arreglados o documentados. En `local/rv7-arreglos` (sobre `f81d669`), SIN subir y SIN desplegar
- **2026-11-20 (noche, segunda ronda):** Yappy directo, cuarta vuelta (RV8): R8-1 a R8-7 arreglados o documentados. En `local/rv7-arreglos` (sobre `2e23d3a`), SIN subir y SIN desplegar
- **2026-11-20 (noche):** Yappy directo, tercera vuelta (RV7): los hallazgos R7-1 a R7-10 arreglados o documentados. En `local/rv7-arreglos` (sobre `a3bffac`), SIN subir y SIN desplegar
- **2026-11-21 (02:24 UTC):** la rama de trabajo unida está EN PRODUCCIÓN (`f81d669d4ca4`, PR #130, Desplegar #78), con Tilopay y Yappy apagados y la comisión web sin versión de reglas
- **2026-11-20 (tarde):** la rama de trabajo unida con todo lo pendiente (`960bf34`), el informe de ChatGPT contrastado con el código, y un audio y un video de 38 minutos para los jefes. SIN subir a producción (sigue `d2ba8caf`)
- **2026-11-20 (Yappy directo, segunda revisión independiente RV6):** sus hallazgos H1–H10 arreglados o documentados, más cuatro retoques que salieron de probar el botón real. En `local/yappy-fix` (sobre `local/yappy`), SIN unir a la rama de trabajo y SIN desplegar
- **2026-11-20 (Yappy directo):** el Botón de Pago de Yappy Comercial en la tienda, y «qué compró cada persona». En su propia rama (`local/yappy`), SIN unir a la rama de trabajo y SIN desplegar: espera el «sí» de la dueña a las capturas
- **2026-11-19 y 2026-11-20:** «Forma de pago» en facturas, ventas por día, carrusel y Andrés ampliado, Tilopay y la comisión web, en la rama de trabajo
- **2026-11-17 (3) y 2026-11-18:** la segunda entrega completa en producción (CI/CD 380 y Juan 29)
- **2026-11-17 (2):** la portada nueva en producción (CI/CD 377), el hero como fondo en movimiento
- **2026-11-17:** la pantalla «Armar combo», tres arreglos de Socios y del chat, y los parches de IA de Juan
- **2026-11-16 (3):** el Black Friday en producción (Desplegar 77 y Juan 28)
- **2026-11-16 (2):** todo el plan Andrés, voz y portada subido a la rama, incluso lo que quedó a medias (traspaso a otra cuenta)
- **2026-11-16:** Black Friday y «Andrés» listos en la rama sin subir (pausa por límite de uso); plan de la ronda siguiente
- **2026-11-15 (3):** bandas en azul noche y pie claro, menú sin «Escríbenos», contacto y el carrito en el chat, en producción (Desplegar 76); Black Friday y «Andrés» en la rama
- **2026-11-15 (2):** portada v3 (paleta, espaciado, categorías y carriles en una fila, carrito como ícono, chat de vidrio), en producción (Desplegar 75)
- **2026-11-15:** alternativas para Messenger e Instagram sin la revisión de Meta (OpenReply y 14 repos más); solo investigación, ningún cambio
- **2026-11-13 (2) y 2026-11-14:** avisos de Telegram ordenados, lote 1 de la web, «Busca con una foto», ícono de Brian y horario (Desplegar 71 y Juan 25); Brian de la tienda y lote 2 de la web (Desplegar 72 y Juan 26); la burbuja que cambia con el scroll (Desplegar 73); el 15, Brian siempre activo de noche (Juan 27 y Desplegar 74), en producción
- **2026-11-13:** Juan ya no dice «no lo manejamos» de lo que no está publicado (Desplegar 69 y Juan 23) y
  responde comentarios de Instagram y Facebook, apagado (Desplegar 70 y Juan 24), en producción
- **2026-11-12:** Juan cotiza envíos con la promoción, reparto justo de chats y Costos de IA con «Pagar», en
  producción (Desplegar 68 y Juan 21); se descubrió que Messenger e Instagram no les llegan a los clientes
- **2026-11-11 (3):** Inicio nuevo, el celular al entrar, la caja del chat, entregas = Bodega, «Más datos» y modo oscuro, en producción (Desplegar 65, 66 y 67)
- **2026-11-11 (2):** auditoría visual del panel; 21 arreglos en producción (Desplegar 64); propuesta 2 del Inicio
- **2026-11-11:** versión estable 4; Instagram con fotos confirmado; enlace de choferes encendido; cierre de semana
- **2026-11-10:** WhatsApp 131070 RESUELTO («redireccionar conversación» a D'CASA Juan); Juan pide el control y anota todo
- **2026-11-09 (tarde y noche):** enlace para choferes; «Colchones» abre WhatsApp; Messenger conectado; WhatsApp bloqueado por Meta (131070)
- **2026-11-09:** «No llegó» por el pago de Meta (131042); preguntas sin respuesta para las vendedoras; videos con voz
- **2026-11-07 (3):** Camila: «Abrieron» y «Tocaron» en 0; remitente propio de las campañas y aviso de Resend, en producción
- **2026-11-07 (2):** issues #24 (Juan) y #25 (Conversaciones), lo que quedaba, en producción.
- **2026-11-07 (1):** citas, reenviados, reacciones y palomitas en el chat, en producción.
- **2026-11-06 (9):** Camila etapa 1b: la lista de las novedades crece sola.
- **2026-11-06 (8):** «Ver más» en la foto del catálogo y Dependabot, en producción.
- **2026-11-06 (7):** la pantalla de Sofía.
- **2026-11-06 (6):** Brian al día.
- **2026-11-06 (5):** Camila etapa 2 («a lo grande, todo conectado con todo»), en producción.
- **2026-11-06 (4):** Camila, la asistente del mail marketing (módulo nuevo `dcasa_camila`, etapa 1).
- **2026-11-06 (3):** la varita mágica («Sugerir») escribe siempre, o dice por qué y deja reintentar.
- **2026-11-06 (2):** la calculadora de envíos en el menú Envíos (módulo nuevo `dcasa_envios`).
- **2026-11-06 (1):** limpieza y mantenimiento; WhatsApp guarda antes de contestar; Camila (diseño).
- **2026-11-05 (4):** «Guardar y responderle».
- **2026-11-05 (3):** Sofía baja con scroll; «Guarda sus datos».
- **2026-11-05 (2):** Sofía, la asistente del CRM (módulo nuevo `dcasa_sofia`).
- **2026-11-05:** tasa de cierre en el Resumen de Juan; idea del agente del CRM.
- **2026-11-04:** tarifas de envío (propuesta, en pausa) y clientes repetidos (buscar por celular, «Es esta persona»).
- **2026-11-03 (tarde y noche):** tres paneles en el Inicio, CRM al chat, vendedoras activas, notas de voz y fotos.
- **2026-11-02 (tarde) y 2026-11-03 (madrugada):** Juan en el WhatsApp de la tienda, medios en el chat, origen y cotizaciones que vencen.
- **2026-11-02:** Valor del inventario y cobrado por forma de pago.
- **2026-10-27 (tarde):** «Rastrear inventario» bloqueado por la regla del motivo del ajuste; motivo del sistema y
  Desplegar 32 (PR #65).
- **2026-10-26 (noche) y 2026-10-27:** traslado de `dcasapty.com` al Cloudflare de D'CASA (Desplegar 29 a 31, PR #64) y
  correo con Resend (`info@` reenviado al Gmail de la empresa).
- **2026-10-23 (tarde):** lentitud resuelta (el Inicio y el panel de Bodega ya no miran el pago factura por factura),
  reintento del borde ante «Network connection lost», nota de entrega sin repetidos y scroll de Marketing (Desplegar 27,
  PR #62); combos cama + colchón con el descuento en su renglón y los 4 descuentos aprobados (Desplegar 28, PR #63); la
  dueña creó los diarios Visa, Mastercard, American Express, Clave y KrediYa y archivó «Tarjeta» y «Punto de venta BN».
- **2026-10-23 (madrugada):** datos limpios en producción: nombres en formato título para el cliente, productos repetidos,
  costo cerrado, clave de descuento por Telegram y abonos por vencer (Desplegar 26, PR #61). Desplegar 25 no tocó
  producción: Odoo estaba apagado (503; causa sin confirmar).
- **2026-10-22 (noche):** la tanda del 22 oct en producción (Desplegar 24, PR #60): panel de Bodega, Reponer con tiempo de
  llegada, ventas por día, app Marketing, combos, teléfono fijo, mermas y alertas de bodega, adelantos, comprobante de
  planilla y ZIP de comprobantes.
- **2026-10-22:** la dueña personalizó la pantalla de entrada de Cloudflare Access y confirmó que la cámara se ve en su
  iPhone; tanda grande en ocho ramas.
- **2026-10-19:** la cámara del lector se pinta en un lienzo (Desplegar 23, PR #59); las vendedoras cotizan y no facturan
  sueltas, la cámara se ve y Compras › Reponer (Desplegar 22, PR #58); las 14 preguntas que faltaban, para el jefe.
- **2026-10-18:** ticket promedio y unidades por tipo (Desplegar 21, PR #57); Ajustes se guarda, Inicio de Gerencia sobre
  facturas y reglas contables de la gerencia (Desplegar 19, PR #55); `/master` con diagnóstico, «Iniciar sesión» a Mi
  cuenta, documentación para replicar y Meta apagada (Desplegar 20, PR #56); respuestas I1–L8 del jefe.
- **2026-10-17:** barra del celular y menú con esquinas suaves (Desplegar 18, PR #54); abonos, Mi cuenta, celular y correo
  obligatorios, comparador de ventas y correos apagados (Desplegar 17, PR #53); comparación con el mes pasado y cámara del
  Escáner (Desplegar 15); 17 decisiones de la dueña; permisos de vendedoras y Meta en sus ramas.
- **2026-10-16:** incidente 1 (las Etapas 1 y 2 rompieron el Inicio; arreglo: la imagen sabe su commit y la salud es
  estricta, Desplegar 9); versiones estables 1 y 2; Desplegar 10 a 13 (Etapa 3, Inicio con cotizaciones arriba, bono por
  meta, pedidos repetidos, meta de la vendedora); decisiones sobre Juan; regla de revisión adversarial.
