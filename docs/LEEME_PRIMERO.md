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
- **Corrección (2026-10-26):** el responsable del negocio es **hombre**; en este repositorio «la dueña» es solo el nombre
  de siempre para quien trabaja con Claude. En todo lo que se imprime o se firma (actas, cartas, papeles para los jefes)
  nunca «dueña» ni «dueño»: un cargo neutral y profesional («Gerencia general», «CEO», o «Aprobado por» con una línea de
  Cargo para que cada uno escriba el suyo). Al hablarle, en neutro si no lo dijo.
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
3. Con staging sano y el «sí» de la dueña: **antes**, `git merge -s ours origin/main` en la rama si `main` avanzó (si no, el PR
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
  un pago ni un chat (savepoint); las plantillas y envíos nuevos salen APAGADOS de fábrica; las cifras que no dio la dueña se hacen
  ajustes editables, nunca se inventan. Las lecciones de la noche del 10 al 11 de diciembre (disco, pruebas, Muse, firmas, frenos)
  están en [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) › «Lo que enseñaron las entregas del 10 y 11 de diciembre».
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
| Qué ramas hay y cuáles se pueden borrar | [PRIORIDADES.md](PRIORIDADES.md) › «Limpieza que necesita su visto bueno» |
| Cómo hablar con Brian y qué puede hacer | [BRIAN.md](BRIAN.md) |
| Todo lo demás | [README.md](README.md) (índice de `docs/`) |

## Bitácora de sesiones

> Más reciente arriba. Cada entrada: fecha, qué quedó en producción (con el commit), qué quedó solo en staging, qué
> sigue. Se guardan las diez más recientes; las viejas se resumen en una línea abajo y su texto completo pasa a
> [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md).

### 2026-12-11 (noche): la entrega completa se audita antes de subir — HOY NO SE DESPLIEGA
- **Decisión de la dueña (~00:00 UTC del 12 dic, 7 p. m. de Panamá del 11):** hoy no se sube nada. Todo lo construido se junta en UN solo
  paquete, la «entrega completa», y antes de subirlo se le pasa una auditoría a fondo (pruebas locales, rendimiento, memoria, servidor, código,
  sintaxis, factorización, constantes, documentación y limpieza del repositorio). Si queda listo, sube **mañana, sábado 12 dic, de noche, con la
  tienda cerrada**. Producción sigue en `8a191d62d7ea` (la entrega grande, ver abajo).
- **El paquete (la candidata):** `0850797` (rama local `cand-t4`; en GitHub, `claude/merge-rama-to-main-ty3koz`): 51 commits y 183 archivos sobre
  `8a191d62` (+14,160 y −294 líneas). Trae la segunda entrega de choferes (tanda 2), los pedidos de Grok (tanda 3) y la tanda 4 menos las plantillas
  (A firma por usuario y seguimiento, C cola «vence hoy/mañana» y entrega visible, D firma «Stacy» y «Agregar al carrito» en Previsualiza tu cuarto).
  **CI/CD 48883377772 verde completo con staging** (Tests de Odoo 1 h 19 min; todo el flujo 1 h 41 min). Respaldo: CI 48870210445 sobre `868eb712`
  (`claude/choferes-tanda-2`), también verde.
- **Qué NO está en el paquete:** (a) las plantillas de la API oficial de Meta (tanda 4-B, rama `t4-plantillas-api`, todo apagado, necesita plantillas
  aprobadas en Meta); (b) la tanda 5 (ramas `t5-*`, ver la entrada de abajo); (c) el puente de WhatsApp, que **no se despliega** (la sesión que sube
  anotó «número bloqueado»), aunque el código de su caja `basic` y de la espera al contenedor ya está en la candidata.
- **La auditoría (cinco tareas, una rama `au-*` cada una; los informes viven en la carpeta de coordinación de la sesión, fuera del repositorio):**
  A1 correctitud y seguridad (`au-correctitud`), A2 rendimiento y memoria (`au-rendimiento`), A3 calidad de código (`au-calidad`), A4 repo y docs
  (`au-docs`, esta entrada) y A5 lecciones del repositorio de la dueña «agents-office» (solo lee). Quien arregla lo hace con prueba y en commits chicos;
  lo grande o dudoso queda como hallazgo con `archivo:línea` y gravedad. **El resultado de cada una lo anota quien las une**: aquí no se repite.
- **Qué dejó A4:** el inventario de ramas (propuesta de borrado en [PRIORIDADES.md](PRIORIDADES.md) › «Limpieza que necesita su visto bueno»; no se
  borró ninguna), cinco documentos que ya cumplieron su papel pasaron a [historico/](historico/README.md), esta bitácora, PRIORIDADES, CONTEXTO_AGENTICO
  y el índice al día, y se trajeron a `main` los documentos de tres ramas viejas (`claude/nifty-keller-k8rcmz`, `claude/sleepy-wozniak-4mv2ao` y
  `claude/zealous-volta-prem3x`) que nunca llegaron. Las entradas viejas de esta bitácora (hasta el 2026-12-06) se resumieron en una línea y su texto
  completo está en [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md).
- **Cómo sube la entrega completa (si queda lista):** la receta de §3 con los ajustes de abajo (PR con ` [skip ci]`, `app_version` = el commit PROBADO,
  el digest del resumen del job de staging, `git merge -s ours origin/main` antes de abrir el PR). Después: borrar las ramas de la lista (con su «sí»),
  integrar la tanda 5 y la 4-B en otra entrega (otro CI) y pasar a la lista de la dueña.

### 2026-12-11 (tarde): tanda 4 (lo que la dueña aprobó a las 3:20 p. m.) y tanda 5 (ramas locales, SIN integrar)
- **Decisiones de la dueña (tanda 4, texto fiel en `coordinacion/TANDA_4.md`):** (1) el seguimiento lo hace la Zona de Ataque, no Juan; Juan solo
  responde y, si el cliente ya compró, no se le da seguimiento (cuesta); (2) la firma ya no es «Hillary» fija: es el usuario de la Zona que atiende, y con
  varios usuarios los casos se reparten parejo; (3) las ventas de ese seguimiento son de la Zona (la atribución no se toca); (4) piloto de la API
  oficial de Meta con 2 plantillas, tope de US$75 al mes y sigue solo si deja 3 ventas o más al mes (se mide cada plantilla; solo para quien ya escribió
  al WhatsApp oficial y pasaron 24 h); (5) «cotización que vence hoy o mañana» sube en la cola; (6) la entrega del chofer se ve en el caso y en la venta,
  solo lectura. Los US$0.085 por plantilla son un **estimado de tablas de terceros, a confirmar en la tarifa de Meta**: ajuste editable rotulado «estimado».
- **A — firma por usuario y seguimiento de Juan (`t4-seguimiento-zona`, `28a6bf6`; EN LA CANDIDATA).** La firma sale del usuario de la Zona que tiene el
  turno del caso (si es un agente de IA como «Hillary-Hark», su nombre de pila «Hillary»); «Firma de la Zona» queda de respaldo. El reparto parejo ya
  existía (`_persona_por_turno`; los agentes de IA no entran porque la comisión se acredita a la persona). Nuevo interruptor «Seguimientos automáticos de
  Juan» (Ajustes de Juan) que el Worker respeta vía `GET /config` → `seguimiento.activo`. **De fábrica ENCENDIDO** (= como hoy: «nada cambia solo en
  producción»); para lo que pidió la dueña basta quitarle la marca después de desplegar. Aunque esté apagado, Juan sigue siguiendo mientras la Zona no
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
  `template`, idempotente, sin llamar a Meta en las pruebas). Odoo: `dcasa.plantilla.meta` (las dos plantillas de la dueña sembradas en «pendiente»;
  nombres en Meta propuestos `seguimiento_interes` y `cotizacion_vigente`), `plantillas_oficiales_activas` en False, gasto del mes calculado del libro de
  mensajes contra el tope (ajuste, US$75), medición por plantilla (respondieron ≤24 h, ventas ≤30 días) y dos herramientas MCP de la Zona. La firma es una
  variable más de la plantilla. Falta: crear y aprobar las plantillas en Meta (JUAN_CANALES.md) y desplegar Juan ANTES de encender el interruptor.
- **Tanda 5 (base `0850797`; informes ≤ 02:30 UTC; nada de esto está en la candidata):** **E** `t5-muse-firmas`: (E1) `MUSE_EXTRAS`, tres campos
  opcionales para pedirle la imagen a Muse (`size` según la foto, `reasoning_strength`, `output_format`), vacío de fábrica = como hoy, con una repetición
  sin extras si Muse contesta 400; (E2) la firma de un asistente (Stacy, Claude, Grok, Claude Duet y las extra) NUNCA llega al cliente: cae a «Firma de la
  Zona» / «Hillary». **F** `t5-compras-web`: una compra web confirmada SIN pago sale del tablero y de las ventas y se ve aparte como «Web: pago
  pendiente», con aviso a Caja y a la Zona, lista «Web: pago por validar» y vencimiento APAGADO (0 horas); nada valida ni cobra solo (caso real S02866:
  «Pago en la tienda» quedó como venta confirmada sin pago). **G** `t5-web-plazo` (frase del plazo de entrega en la compra web) y **H** `t5-choferes-zona`
  («Mandar al chofer» desde la Zona y modo «Solo los que manda la Zona o Gerencia»): decisiones de la dueña dadas a las 6:45 p. m.; al escribir esto
  tenían su plan y todavía no commits. Las decisiones están en CONTEXTO_AGENTICO › «Decisiones de la dueña sobre los choferes».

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
- **Lo que quedó para la dueña (preguntas abiertas de esas notas):** cuántos días de vigencia, a cuánto subir las acciones por minuto (se recomendó 60) y
  las letras de las notas (se recomendó 3000); si la Zona se pausa sola cuando el QR se cae; si un primer mensaje dudoso cuenta como «ya le escribimos»;
  el enlace de las cotizaciones de Juan.

### 2026-12-11 (madrugada, 07:15 UTC): ENTREGA GRANDE EN PRODUCCIÓN `8a191d62d7ea` (PR #158, squash `f5f98dc9`, Desplegar 48734166634, Juan 48735662383)
- **Qué subió:** choferes fase 1 (`dcasa_choferes`, «Mis entregas» en `/choferes`), menú sin íconos de Odoo para ningún rol (ni con `?debug=1`), Resumen de
  Juan por rango con gráfico, la ficha de la cama con «Solo la cama / Cama + colchón» (combo B) y sin botón de WhatsApp en la zona de comprar, Camila rápida
  y correos con logo propio, Google Analytics tras el aviso de cookies (apagado), calentar los paquetes JS/CSS antes de abrir el puerto, `ficha_del_caso` /
  alerta de caso sin atender / revisor de precios en la Zona, «escribir sin esperas» para personas, contador y pausa automática de la Zona, el chat
  interno de Claude y Grok, el panel de Conversaciones liviano y los tres arreglos de la auditoría de Baby Caleb (factura cobrada sin enviar deja una tarea,
  no se cancela un pedido con comprobante por validar, una orden para Brian no sale al cliente).
- **El CI falló una vez por una prueba vieja** (run 48702007581, 1 de 10262): `TestPortadaDinamica` pedía el enlace «me interesa» que la dueña acababa de
  quitar. Arreglo `8a191d62` (solo el archivo de pruebas) y CI 48716723275 verde. Salud: `8a191d62d7ea`, `base_al_dia`, humo ok; `/`, `/shop`, `/choferes`,
  `/mi-cuenta` y `/dcasa/salud` dan 200.
- **El puente de WhatsApp no se subió:** el despliegue real del 2026-12-11 00:21 UTC (run 48680852933, desde `claude/sin-tope-qr`) falló en «Desplegar a production»
  (el ensayo 48680712617 había pasado; no se revisó la causa y su registro ya expiró), así que producción sigue con el puente del 2026-12-07 (caja `lite`). La dueña
  puso `LIMITE_FRIOS_DIA` en 0 a mano en el panel de Cloudflare; el repositorio ya dice «0» en `puente-wa/wrangler.jsonc`, así que un despliegue del puente desde
  `main` no lo devuelve a 15.
- **Qué sigue pendiente de la dueña de aquí:** crear los PIN de los choferes (hay dos fichas hechas), pegar las claves VAPID cuando quiera encender los avisos y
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
  devolvía el formulario real. Recomendación dada a la dueña: ponerla en «Solo administradores» (Sitio web › Previsualiza tu cuarto › Estado) hasta probarla; no
  hay herramienta para cambiar esa configuración de producción desde la sesión.
- **La primera prueba de la dueña falló** («Ahora no podemos hacerlo»). Los registros de `dcasa-juan` mostraron `POST /odoo/cuarto → 502` por «Muse Image contestó 400».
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

### 2026-12-11: Zona de Ataque sin tope de personas nuevas, contador y pausa automática (rama local; **ya en producción** con la entrega grande (`8a191d62d7ea`, PR #158, 2026-12-11))
- La dueña quitó el tope diario de personas nuevas del QR («asumimos el riesgo de bloqueo y nosotros controlamos el número»;
  «Primeros mensajes por día» = 300 y «Minutos entre un primer mensaje y otro» = 0 en producción; el puente con
  `LIMITE_FRIOS_DIA=0` lo hizo otra pieza). Parte de Odoo: **0 = sin tope de punta a punta** (prueba de 45 primeros mensajes sin
  uno fallido ni programado), contador **«Primeros mensajes hoy: N»** (o «N de M») junto al botón rojo (`primeros_hoy` en
  `za_estado`/`za_cola`), y **la Zona se pausa sola si WhatsApp bloquea o limita el número** (cron cada 5 min: lee el estado del
  puente por la salud del Worker; avisa una sola vez a Gerencia y a la persona; reanudar sigue siendo el botón, con el aviso de que
  WhatsApp sigue bloqueado). Detalle y topes que NO son de «personas nuevas» (`rafaga_por_hora`, minutos entre mensajes, horario):
  `docs/ZONA_DE_ATAQUE.md › Sin tope, contador y pausa automática`.
- Al desplegar: hace falta `-u dcasa_zona_ataque` (campos nuevos en los Ajustes de la Zona y un cron nuevo) y `-u dcasa_guia`
  (textos de la Guía). Sin cambios en Juan ni en el puente.

### 2026-12-10 (noche): «Previsualiza tu cuarto» entregado para despliegue (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- La dueña pidió dejarlo subido y que la sesión que junta los trabajos de todas las secciones haga la fusión y el
  despliegue. Rama `claude/merge-rama-to-main-ty3koz`, empujada. Todo lo que esa sesión necesita (qué está aprobado,
  qué desplegar, secretos que pone ella, auditorías, problemas y cómo se resolvieron, pruebas) está en
  [RELEVO_PREVISUALIZAR_CUARTO.md](historico/RELEVO_PREVISUALIZAR_CUARTO.md).

### 2026-12-10 (tarde): «Previsualiza tu cuarto»: capturas en todos los equipos y resultado a dos columnas (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- La dueña pidió capturas en computadora, tablets y celulares para aprobar; con ellas pidió **dos columnas en computadora
  y tablet** para el resultado. Hecho, con pruebas en navegador a 1366/810/390 px. Le dijo «no» a poner el límite de
  velocidad en Cloudflare por ahora: no se toca.
- Trampa nueva: Odoo NO corre las pruebas heredadas de otra clase salvo con `allow_inherited_tests_method = True`.
- **La dueña APROBÓ el diseño (computadora, tablet y celular) el 2026-12-10: «Sí, lo apruebo».** Es el «sí» a las
  capturas del diseño, no a desplegar: sigue sin desplegar y lo demás de la lista para lanzar sigue igual.

### 2026-12-10 (después): «Previsualiza tu cuarto»: auditorías 4 (seguridad y dinero) y 5 (diseño) (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- **Pedido de la dueña:** «Repite dos auditorías más». Dos revisores en frío, por separado.
- **Seguridad y dinero (4):** sin píxel de Meta en estas páginas; fotos con un lado absurdo rechazadas antes de abrirlas; EXIF
  roto es «la foto», no «el producto»; la foto de una vista fallida se borra en el momento; no se llama a la IA si la petición
  ya lleva más de 30 s; las vistas en curso ya no pueden apagar la herramienta todo el mes (solo el gasto real); costo mínimo
  por llamada y techo de 24 h; fila antes que el objeto en R2; clics sin inflar; la vista a medias se retoma tras «mucha
  gente»; la clave no queda en los registros del borde. Todo con prueba que falló antes.
- **Diseño (5):** precio con «+ ITBMS» en el resultado, foco visible, píldoras, fotos en dos columnas, avisos más claros,
  «· falta» en los pasos, lista navegable con flechas, Escape cancela. Capturas para la dueña.
- **Quedan para ella:** la regla de límite de velocidad en Cloudflare para `/previsualiza-tu-cuarto/generar`, el filtro de
  contenido del resultado (se evalúa con las fotos reales) y las mejoras grandes de diseño de antes.
- **Regresión atrapada:** un `min(…calc…)` del diseño anterior rompía los estilos de todo el sitio (libsass); arreglado y
  con prueba que compila los estilos. Nunca salió a producción.
- **Sigue sin desplegar.** Detalle en docs/PREVISUALIZAR_CUARTO.md › «Auditorías 4 y 5».

### 2026-12-10: «Previsualiza tu cuarto»: pruebas de carga y de red, y auditoría final (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021))
- **Pedido de la dueña:** «haz lo que tú puedas de tu lado» con las pruebas pendientes y «una última auditoría a todo el
  sistema» de esta herramienta (experiencia, responsive, diseño, estructura, vistosidad).
- **La prueba de carga atrapó una falla grave:** en un servidor de verdad todas las vistas fallaban («Ahora no podemos») por
  una llave foránea entre transacciones que las pruebas de Odoo escondían. Arreglada, con prueba de cursores reales. También
  cupos con espera corta y el aviso «Hay mucha gente probando ahora mismo».
- **Auditoría final:** «Ver más camas», el «antes» privado para quien lo subió, `/reintentar` sin doble gasto, mensajes
  correctos ante páginas de error, atrás vuelve con la cama, sin botón flotante, «+ ITBMS» y nombres como en la tienda, y
  detalles de diseño. Todo con prueba que falló antes. Detalle en docs/PREVISUALIZAR_CUARTO.md › «Pruebas de carga…».
- **Le toca decidir a la dueña (con capturas):** mejoras grandes de diseño (dos columnas en computadora, deslizador
  antes/después, franja de 3 pasos, espera con su foto, botón de la ficha bajo el precio, texto del botón de WhatsApp).
- **Sigue sin desplegar**; lo que falta de ella no cambió (llave de Meta, Turnstile, fotos reales, regla del bucket, privacidad).

### 2026-12-09: «Previsualiza tu cuarto» construido y APAGADO en el código (en `claude/merge-rama-to-main-ty3koz`; **ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10), con el arreglo del formulario de Muse en `3941b43` (PR #156, Juan 48652767021); ojo: en producción su modo quedó en «público», ver la entrada del 2026-12-10 de abajo)

**Auditoría independiente (misma fecha):** un revisor en frío halló 3 fallos altos que las pruebas esquivaban (respuesta de Muse >256 KB descartada y gasto sin anotar; Turnstile nunca enviado desde la página; bomba de descompresión de imágenes) más fotos a la base sin R2 y `?producto=²` con 500. Arreglados con prueba que falló antes (commit f1f8932). Quedan, aceptados y documentados en docs/PREVISUALIZAR_CUARTO.md: tope por persona saltable con cookies, cupos simultáneos ocupables, doble /reintentar, sal diaria con carrera rara, lectura del token por Gerencia. Falta tope de tamaño en el Worker para la descarga de la imagen de Meta.

**Segunda auditoría, diseño en el celular (misma fecha):** a pedido de la dueña («puntualmente al diseño móvil y experiencia de usuario»). Graves: lista de camas de ~9 pantallas, errores tapados por el botón flotante, resultado con el «antes» primero. Arreglado todo lo que encontró (y los pendientes de seguridad que anotó), con 7 pruebas nuevas que fallaban antes, una de ellas en navegador. La dueña decidió: WhatsApp único botón lleno. Detalle en docs/PREVISUALIZAR_CUARTO.md › «Segunda auditoría».


- **Pedido de la dueña:** una función nueva de la tienda: el cliente sube la foto de su cuarto, elige una cama publicada y ve
  cómo quedaría. Aprobó el plan («crear esta nueva sección y no tirarlo a producción hasta que lo testeemos bien») y aclaró que
  la fidelidad es «lo máximo posible», no al píxel. Descartó el nombre «Míralo en tu cuarto»: quedó **«Previsualiza tu cuarto»**
  (una constante, `NOMBRE` en `models/cuarto.py`).
- **Hecho:** módulo `dcasa_cuarto` (apagado de fábrica; modos apagado / solo administradores / público), endpoint `POST /odoo/cuarto`
  del Worker de Juan (Muse Image con instrucciones fijas, revisión del cuarto con Workers AI), freno de ráfagas y «nada en
  caché» en el borde, entrada en La Guía y [PREVISUALIZAR_CUARTO.md](PREVISUALIZAR_CUARTO.md) (checklist de lanzamiento, costo,
  propuesta de privacidad). 43 pruebas de Odoo, 16 del Worker y 3 del borde.
- **Las pruebas atraparon dos fallas reales antes de salir:** el gasto del mes nunca sumaba (columna `NULL` + `costo_usd + x`
  = `NULL`) y el tope del mes saltaba una vista antes (la reserva se contaba dos veces).
- **Falta (solo la dueña lo da):** la llave de Meta con Muse Image en `META_AI_API_KEY`, claves de Turnstile, 10 fotos de cuartos
  con permiso, la regla de 1 día del bucket R2 para `visualizador/`, el «sí» al texto de privacidad (con el abogado) y a las
  capturas. **Nada se publicó**: ni la sección de `/privacidad`, ni staging, ni producción.
- **Sigue pendiente de antes:** el aviso «la base pesa 1.03 GB» (revisar `dcasa.reporte_tamanos`), vincular el teléfono del
  QR, el usuario aparte de la Zona, y el arreglo del reloj de medianoche del QR (commit `9c6df44`, va con la próxima subida).

### 2026-12-08 (madrugada): velocidad y 1 vCPU EN PRODUCCIÓN `1413dba87ed5` (PR #151, squash `863fb4d6`, CI/CD 47986171636, Desplegar 47997906984)
- **Autorización:** la dueña dijo «si pasa staging puedes pasarlo a producción, necesito que mañana a primera hora el sistema ya esté rápido» y «si algo falla corrígelo y continúa hasta que esté en producción».
- **Cómo:** CI completo a staging (todo verde; staging sano y estable 600 s con `1413dba87ed5`). PR #151 unido por squash a `main` (esta vez el clasificador no lo negó); árbol de `main` = commit probado. Desplegar a producción con `imagen_digest` `sha256:5dda475b4e9d9055972658f33c0f22c8792f3daad7ee0cf3469af8d4ecd5c3a5`, `app_version` `1413dba87ed571e8ddac71a55f08cb052d9628cf`, respaldo previo (52 s). El contenedor pasó de `vcpu 0.5` a `vcpu 1` (misma memoria y disco). Juan no se desplegó: solo cambiaron sus pruebas.
- **Verificado:** `/dcasa/salud` → `1413dba87ed5`, `base_al_dia` true, `humo` ok; `/`, `/shop` y `/web/login` en 200. Sin fallas en el camino. **No hubo capturas de staging**: desde esta máquina `staging.dcasapty.com` no responde (502 del proxy); la dueña dio el «sí» condicionado a que pasara staging.
- **Sigue:** mirar en los registros de producción de un día de tienda que `lista` ya no sale cientos de veces y que `refrescar` trae filas sueltas, y darle a la dueña el antes y el después.
- **La cruz roja del CI #429 (mismo commit, antes del #430 verde):** 2 pruebas del WhatsApp de seguimiento fallaron porque corrieron a las 11:56 p. m. de Panamá. Era un error real: los «minutos entre uno y otro» solo miraban los mensajes del mismo día local y se reiniciaban a medianoche. Arreglado en la rama (`_dcasa_cuando_sale` mira el último hasta ese día) con `test_los_minutos_entre_uno_y_otro_cuentan_aunque_cambie_el_dia_a_medianoche` (fallaba antes). **No está en producción** (impacto casi nulo: el QR no escribe fuera del horario); sube en la próxima actualización con su «sí».
- **Aviso de Telegram «la base pesa 1.03 GB (umbral 0.7 GB) … basic ≈ 1 GB máx.»:** llegó la misma noche. No es emergencia: el umbral y el texto son de cuando producción era `basic`; hoy tiene 8 GB de disco y no saltó el aviso de disco. No se pudo saber desde aquí de qué entorno vino (la API de Cloudflare da error de autenticación en esta sesión) ni qué creció. **Sigue:** leer `dcasa.reporte_tamanos` (Ajustes › Técnico › Registros) para ver las tablas y adjuntos más grandes; si hay adjuntos dentro de la base, pasarlos a R2; ajustar el texto y el umbral al contenedor actual (con prueba). No se tocó esa noche para no repetir el CI y atrasar la velocidad.

### 2026-12-08: WhatsApp de seguimiento en producción, más capacidad en espera y la lentitud medida y arreglada en la rama (la lentitud y la capacidad subieron esa madrugada, ver arriba)
### 2026-12-09 (noche): el informe de la empleada, el combo de la campaña por cama y Juan corregido (rama `claude/upbeat-knuth-ttio4t`; **ya en producción** desde `4dd49e5a9373`, PR #154: ver la entrada de abajo)
### 2026-12-10 (tarde): relevo — cuatro entregas listas en la rama para la sesión que despliega (**ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10); el relevo quedó archivado en [historico/](historico/RELEVO_2026-12-10.md))
- **Pedido de la dueña:** «sube esto al repositorio para que Claude en otra sesión continúe y lleve esto al despliegue…
  que todo esté bien especificado, qué fue lo que se hizo, las auditorías… los problemas que tuvimos, cómo los
  resolvimos». Todo está en **[RELEVO_2026-12-10.md](historico/RELEVO_2026-12-10.md)**: qué hace cada entrega, commits, pruebas,
  las cinco rondas de revisión adversarial con sus hallazgos y arreglos, la receta, qué comprobar y lo que decide la
  dueña. Sin unir a `main` ni desplegar.
- **Envío no es venta (`09e0cbb`, `b8367c4`, `c13a137`):** con la cuenta de pasivo que escoja la contadora (Envíos ›
  Ajustes de envíos por pagar; vacía de fábrica = todo como hoy), el envío de la factura va al pasivo y no a ventas;
  un envío por pagar por venta y «Pagar al chofer» (factura del proveedor y pago, una vez por venta, chofer a escoger).
  La línea «Productos · Envíos» del Inicio se quitó (la dueña: «preferiblemente no» en el tablero). Revisión 1: un
  bloqueante (factura de dos ventas = pago doble al chofer) y tres más; revisión 2: la nota de crédito de una factura
  vieja y «Duplicar». Todo arreglado con pruebas.
- **CI 48568121391** (solo pruebas, sobre `a85a8f1`): todo verde. Lo posterior (arreglos de las revisiones) espera el
  CI con staging.
- **Incidentes:** límite de 5 horas a las ~05:00 UTC (los agentes se retomaron con `SendMessage`); el contenedor se
  reinició y PostgreSQL quedó apagado (`pg_ctlcluster 16 main start`).

### 2026-12-10: el combo de la campaña en el carrito web, en la ficha de la cama y en Andrés (rama `worktree-agent-a62b09d70d8bd62db`, sobre `claude/upbeat-knuth-ttio4t`; **ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10))
- **Pedido (la dueña, por el coordinador):** que el carrito de la web cobre el combo de la campaña como la cotización (King 2806 + DR-1024: el total del anuncio + ITBMS, no la suma de las piezas); que la ficha de la cama lo ofrezca junto al precio, con «Te ahorras», deje escoger el colchón y diga que con otro colchón no hay descuento («como cuando una vendedora arma la cotización»); que Andrés tenga la regla del combo y que su tarjeta no corte el precio («$99.99 + ITBMS (precio de Oferta de Reye»). La dueña dispensó su «sí» para este trabajo: commit con pruebas verdes y capturas.
- **Hecho en la rama** (commits `b6b191c` y los de la documentación y Andrés; ver `git log`):
  - `dcasa_catalogo` 19.0.1.14.0: el carrito arma **solo** el combo de la campaña (el combo de siempre no entra a la web), una cama con un colchón, nunca más caro que las piezas sueltas. Se rehace al agregar y cambiar cantidades (los ganchos de línea de `dcasa_base`), al quitar la cama, en `_recompute_prices`, en el checkout y el pago (`_dcasa_campana_al_dia`, así Tilopay y Yappy cobran el total del pedido) y con el cron de la campaña cuando Gerencia cambia o quita un combo (la firma lleva ahora los combos). La línea dice «Combo de la Oferta de Reyes Magos · te ahorras $X». Lo que ya no es carrito (apartado, pago pendiente, confirmado) se queda como lo aceptó el cliente. Ruta `/dcasa/carrito/combo` (cama + colchón de un clic; solo ids, el precio lo pone el servidor). En la ficha, debajo de «Agregar al carrito»: el bloque del combo de la variante elegida con el total + ITBMS, «Por separado», «Te ahorras», el colchón a escoger y «Otro colchón» (el aviso, $0.00 de ahorro y el botón «Agregar la cama y el colchón al carrito»); agotado o con opciones = solo WhatsApp con el motivo; /promociones lleva el mismo botón.
  - `dcasa_conversaciones` 19.0.1.8.0: la ficha corta de Juan trae en campaña `precio_tarjeta_texto` (el precio solo), `precio_normal_texto` y `campana`; Juan sigue con `precio_texto` completo; su combo de campaña se llama como el del carrito.
  - `dcasa_brian_tienda` 19.0.1.1.0 y el Worker (Andrés): la tarjeta muestra el precio sin la nota, el normal tachado y más chico, y la etiqueta de la campaña; la vitrina igual. Regla 7 «Combo de campaña» en el prompt de la tienda (uno de los colchones, el botón de la ficha o dos propuestas con su «sí», otro colchón a su precio, agotado = WhatsApp, nunca calcular el precio ni el ahorro ni dar la fecha de fin).
- **Pruebas:** corrida completa de `dcasa_base`, catálogo, web, Brian tienda, conversaciones, comisión web, Tilopay, Yappy y Socios en base limpia: **4772 pruebas, 23 fallan y 5 dan error, ninguna por este cambio** (las 26 nuevas o tocadas pasan). Las 28: `dcasa_tienda_borde` y `dcasa_marketing` no están en la base local (5); 16 de Socios en `/mi-cuenta`, la referencia visual del héroe a 390 px y el costo de consultas de la comisión web (148 contra 50) fallan igual con el código de antes (`f00de92`); la cabecera de `test_diseno` y 4 casos de `TestCitasEnElNavegador` (corrieron a las 00:01 de Panamá: «duplicate key dia-») pasan al repetirlas. El Worker: `npm test` 2591 pasan y 40 omitidas, `typecheck` limpio; `ruff` limpio. Las pruebas del navegador piden `websocket-client` en el venv (sin él se omiten en silencio).
- **Capturas:** [capturas/combo_en_la_web/](capturas/combo_en_la_web/) (ficha a 1440 y 390, «Otro colchón», carrito, tarjeta de Andrés y /promociones). Las de Andrés simulan la respuesta del Worker; la tarjeta sale de la vitrina real de Odoo.
- **Lo que no hace (escrito en OPERACION):** las Queen con combo de siempre más barato cuestan menos en la cotización que en la web; abrir /shop/cart no recalcula; dos filas del mismo colchón tras partir; sin bloque con precios con ITBMS incluido; Andrés agrega una pieza por propuesta y su carrito chico no dice «Combo».
- **Revisión adversarial (mismo día):** ningún cobro de más; 3 arreglos y 4 detalles, hechos en la rama con su prueba (`dcasa_catalogo/tests/test_combo_web_revision.py`, `dcasa_tienda_borde/tests/test_cambios.py`, `dcasa_conversaciones/tests/test_precio_campana.py`): el cron de la campaña no toca un carrito con un pago en curso (regla única `sale.order._dcasa_pago_en_curso`, la misma del envío); «Actualizar precios» en un pedido web enviado deja juntos la cama y el colchón del combo; la caché del borde se renueva por los campos del combo y por los cambios del colchón; el carrito de un empleado también se parte; el colchón se arma contra el precio de la cama en su línea; los combos se arman una vez por cambio; Andrés y Juan solo ofrecen el combo con las variantes en que el carrito lo cobra. **Quedó pendiente:** guardar el emparejamiento entre cambios y bajar las consultas al agregar un colchón (no se midió después del arreglo). Corrida: 3975 pruebas de `dcasa_base`, catálogo, web, Brian tienda, conversaciones, Tilopay, Yappy, borde, envíos y ubicación: fallan la referencia visual del héroe a 390 px (de antes), la prueba nueva del borde (se arregló después y se repitió) y la nota de voz de Andrés en Chrome (se repitió).
- **Sigue:** unir a `claude/upbeat-knuth-ttio4t` (otra sesión; `dcasa_envios/models/venta.py` y `dcasa_ubicacion/models/delivery.py` cambiaron también en la rama principal) → CI a staging → producción con respaldo → **Desplegar Juan** (la regla 7 y la tarjeta viven en el Worker). Decide la dueña: las Queen y si quiere que la web también arme el combo de siempre.

### 2026-12-10: Juan pregunta primero la barriada y pide la ubicación exacta después del «sí» (traído de Baby Caleb), y el envío con la casa marcada y la promoción ya no falla (rama del agente sobre `claude/upbeat-knuth-ttio4t`; **ya en producción** desde `a31effb` (PR #155, Desplegar 48639976565, 2026-12-10))
- **Pedido:** traer de Baby Caleb que Juan pregunte primero la barriada por texto y dé el costo del envío de una vez
  (de la calculadora, nunca inventado), y la ubicación exacta solo cuando el cliente ya dijo que sí. La dueña: «Puede
  preguntar antes el nombre exacto de la barriada, sí. Y me parece bien la ubicación exacta después. Si no se puede la
  ubicación exacta, dependiendo de por dónde se escribe, el link para que el cliente ponga la ubicación, como ya lo
  tenemos el día de hoy.» Y revisar si aquí también pasa el «El registro no existe» de la otra tienda al sumar el envío
  con la casa marcada y la promoción vigente.
- **El fallo (`1406282`):** sí pasaba en D'CASA (la prueba nueva dio 2 `MissingError` y 1 «Record does not exist» antes
  del arreglo). Arreglo mínimo: `_dcasa_envio_poner` pone el envío con el marcador de contexto `PONIENDO_ENVIO` y la
  herencia de `set_delivery_line` de `dcasa_ubicacion` no marca ni suma la promoción por su cuenta; la línea del envío es
  la de envío que no es la de la promoción. Retiro en tienda y «no recalcular con un pago abierto» siguen igual.
- **Primero la barriada (`d828774`):** sin punto guardado, `cotizar_envio` devuelve `sin_ubicacion` con la orden
  de preguntar la barriada por texto («📍 ¿En qué barriada o sector te lo llevamos?») y cotizar con `lugar=`; la
  ubicación exacta (clip en WhatsApp por QR y Telegram; botón y enlace de un solo uso en la API oficial; enlace en
  Instagram y Messenger) se pide cuando dijo que sí, y `agregar_envio` lo recuerda en su instrucción. Un punto de hace
  más de 24 h no se cotiza sin preguntar (`confirmar_ubicacion` → «¿Te lo llevamos a …, como la vez pasada?» →
  `cotizar_envio(confirmada=true)`); si dice que se mudó, el Worker no deja usar el de antes (`diceQueNoEstaAhi`). La
  frase del precio nombra la zona del cliente, no el lugar de la tabla. Retiro en tienda: nada de envío ni de ubicación.
  No se trajo: «Cerrar la venta» con enlace de pago, la línea «recién devuelta» (segunda parte de d0d7eba4) ni el resto
  de 43921991 (lugar al día, envío al punto, tiempos de Google).
- **Pruebas locales:** Odoo (`dcasa_base`, `dcasa_ubicacion`, `dcasa_envios`, `dcasa_conversaciones`): 0 fallas y 0 errores de 2522 pruebas (algunas subpruebas de navegador del panel, saltadas). Worker de
  Juan: 2606 pasan y 40 saltadas (116 archivos), `tsc` limpio; `ruff check addons` limpio. La integración real
  (`scripts/integracion_juan.sh`, con la prueba de contrato nueva de `confirmada`) no se corrió aquí: la corre el CI.
- **Revisión adversarial (mismo día):** el punto exacto manda sobre la barriada ya sumada (mismo precio, nada; otro
  precio, se corrige sola con la promoción del punto y «Con tu ubicación exacta el envío queda en $X»; con pago en
  curso, venta confirmada o envío puesto a mano, nota en la venta y a una vendedora), el enlace va amarrado a la
  cotización y no pregunta «¿Te lo sumamos?», un punto de hoy en otro lugar ya no evita pedir la ubicación, «me mudé»
  también tapa el precio del punto guardado, `diceQueNoEstaAhi` sin los falsos positivos, regalo y envíos primero la
  barriada en el prompt, y sin PDF igual se pide la ubicación. Sabido y sin tocar: no manda PDF nuevo al corregir, y
  pasar a retiro en tienda no quita el envío ya sumado ([UBICACION.md](UBICACION.md) › `cotizar_envio` sin lugar).
- **Segunda revisión (mismo día):** el clip elige la misma cotización que el enlace (la abierta con envío, no la más
  nueva), «igual» exige también la misma promoción de hoy con el punto, la venta confirmada no le habla del costo al
  cliente ni pasa a una persona (solo la nota), la nota del enlace de Juan ya no dice «página del pedido», la frase
  corregida lleva los cargos y el ITBMS como `cotizar_envio`, y «me mudé» gana a «la misma».
- **Sigue:** unir a `claude/upbeat-knuth-ttio4t`, CI a staging, producción con respaldo y Desplegar Juan (Odoo y Worker
  juntos; el Worker puede ir antes sin riesgo: solo manda `confirmada` si Odoo la declara).

### 2026-12-09 (noche) y 2026-12-10: el informe de la empleada, el combo de la campaña por cama y Juan corregido — EN PRODUCCIÓN (`4dd49e5a9373`, PR #154)
- **Pedido:** verificar el informe de una empleada nueva sobre Reyes ([DIAGNOSTICO_REYES_2026-12-09.md](historico/DIAGNOSTICO_REYES_2026-12-09.md)) y, con el «Sí, haz todas las correcciones y corrige a Juan», arreglarlo todo. Decisiones de la dueña: D1 colchón por combo (King DR-1024; Full UP004/801 First Class Full; Full 6220 IM-2002 o T102; Twin IM-2001 o T101; Queen DSRSOQ, que está en 0 y se vende igual: Caja avisa cuando llegue); D2 los combos se piden por WhatsApp y la web muestra «También en combo»; D3 lo cotizado a precio viejo se cobra al de Reyes (S02746 tiene $5.35 que devuelve o no Caja); D4 la Queen 6220 queda fuera; **transferencia: «Quitarla de todo»**; **abono: también en oferta** (50 % y un mes).
- **En la rama (pruebas locales verdes, dos revisiones adversariales):** combo de la campaña por cama (`dcasa_catalogo` 19.0.1.13.0: «Colchones del combo» y «Precio del combo» en Campaña del sitio › Productos; la cama se queda con su precio de campaña y el colchón va a la diferencia; nunca encarece contra el combo de siempre); aviso «precios de antes» con el botón **Poner precios de hoy** en la cotización (y `poner_precios_de_hoy` de Brian); `poner_combo_de_campana` de Brian (Gerencia, avisa si el combo de siempre ya sale más barato); la ficha de Juan trae `combo_de_campana`; Brian da el precio de campaña; «También en combo» en la ficha web y /promociones; tienda sin transferencia y FAQ con el interior por encomienda (`website_dcasa` 19.0.1.18.1, migración); hoja de abonos sin «no se abona lo que está en oferta» (`dcasa_abonos` 19.0.1.0.1, migración); Juan busca por color en español y por precio (`dcasa_conversaciones`); Worker de Juan: sin notas internas al cliente (conv. 537), sin bucle de «quedas con» (836), tope diario que pasa a una persona (13508) y el combo de campaña. La Zona de Ataque deja de ofrecer transferencia (sin el botón en «Cerrar venta», sin la cuenta bancaria en Puesta en marcha; `dcasa_zona_ataque` 19.0.1.0.1) y el prompt de la Zona de Juan tampoco la nombra. Capturas: `docs/capturas/combo_campana/` y `docs/capturas/zona_sin_transferencia/`. Pruebas locales: 2958 de catálogo, Brian, conversaciones y web (solo fallan las 9 de módulos que no están en la base local: Guía, abonos, `dcasa_tienda_borde`), 1189 de la Zona y 2577 del Worker.
- **En producción, solo datos (por MCP):** conocimiento 7 sin transferencia y 17 con el abono también en oferta.
- **Lo que no hace (escrito en OPERACION):** el total del combo se lee en vivo; una línea de 2 colchones para dos camas no toma el combo; una línea de 2 camas con un colchón no baja con «Poner precios de hoy».
- **Sigue:** «sí» de la dueña → CI a staging → producción con respaldo → Desplegar Juan → poner los 12 combos con `poner_combo_de_campana` (totales sin ITBMS de CAMPANA_REYES_2026; las 3 Queen ya cuestan menos por el combo de siempre: $243.99 contra $259.99 del PDF, decide la dueña) → `poner_precios_de_hoy` en las cotizaciones viejas de Reyes → la 77 con el combo → mensaje a las vendedoras y a Caja (S02746).
- **EN PRODUCCIÓN (10/12):** el primer CI falló en una sola prueba de 9515 (`TestSuperficieRpc`: `action_empezar_de_cero` y `action_dcasa_precios_de_hoy` no estaban en `LISTA_BLANCA`); arreglado en `4dd49e5`. CI 48445793109 verde (staging y Juan staging), imagen `sha256:618d7e054ea347f9eb6ff5434f370a6cba5c7fb668878fb2517f47267ae34547`, PR #154 en squash `f00de92` (árbol igual al probado), Desplegar 48458164530 con respaldo (`/dcasa/salud`: `4dd49e5a9373`, `base_al_dia`, humo ok) y Desplegar Juan 48460247894.
- **Datos después de subir:** la dueña apagó «La campaña también rebaja los combos»; Claude en Chrome cargó los 24 combos de las camas en Campaña del sitio › Productos y se comprobaron uno por uno por MCP (`ver_producto` trae `combo_de_campana`): King 6877 $379.99, N-F12002 $389.99 y 2806 $409.99 con DR-1024; Queen UP004 $259.99, Y0300300 $279.99 y 805 $289.99 con DSRSOQ; Full 6220 $159.99 con IM-2002 o T102; Full UP004 $229.99 y 801 $269.99 con First Class Full; Twin 2201 $139.99, 801 $154.99 y ML-1505 $199.99 con IM-2001 o T101 (sin ITBMS, igual que los dos PDF del jefe). Ningún combo de siempre sale más barato (comprobado con `colchones_para_cama`). La 77 dice ya cómo ofrecer el combo de la campaña. **Las cotizaciones viejas NO se tocan** («se cotizaron en su momento con el precio y se van a mantener así»): la D3 queda sin efecto y no se corre `poner_precios_de_hoy` sobre ellas.
- **Visto después:** el carrito de la web no toma el combo (cobra cama + colchón sueltos) y Andrés decía «combos como tal no los manejamos», con el precio de la tarjeta cortado («$99.99 + ITBMS (precio de Oferta de Reye»). Pedido de la dueña: que el carrito aplique el combo, que la ficha lo sugiera y que Andrés lo sepa. En construcción (ver la entrada siguiente cuando exista).

### 2026-12-09 (noche): Brian dice por qué cada venta no llega a Meta — EN PRODUCCIÓN (`2ccff80362f9`, PR #153)
- **Pedido:** el dueño esperaba ver la compra (Purchase) en Meta a las 4:10 pm; si no aparecía, «auditoría de punta a punta». Dio el «sí» para subir a producción («suelo cuando puedas, a producción»).
- **Hecho:** `estado_de_meta` (lectura, Gerencia o administradores) ahora dice, por cada factura reciente, si se envió y **por qué no** (sin consentimiento, sin productos, etc.), y avisa las facturas web sin pagar. Su descripción quedó bajo 260 letras: con 267 tumbó la integración continua (CI 48400563458, cancelada y relanzada).
- **Producción (receta completa):** CI 48407426548 con staging sobre `2ccff803` (verde) → PR #153 `[skip ci]` → squash `ecdb0e54` con el SHA probado → árbol igual → Desplegar 48426410838 con `imagen_digest` `sha256:a83f900e…` y respaldo previo → CI del PR cancelada → `merge -s ours`. `/dcasa/salud` → `2ccff80362f9`, base al día y humo ok.
- **Lo que mostró en vivo:** en 30 días, 1 venta enviada y 16 no: **14 «sin consentimiento de la persona»** (ventas de tienda de ese día sin la casilla «Anuncios en Meta» de la ficha) y 2 sin productos. No es una falla: es la regla de privacidad. Para que lleguen, la vendedora marca la casilla cuando el cliente dice que sí (pregunta 2 al abogado en META_EVENTOS.md). Con la causa encontrada, la auditoría de punta a punta no se hizo; el dueño avisó después que el evento ya apareció en Meta.
- **Corte:** el sistema estuvo caído de 6:04 a 6:18 pm (hora de Panamá) mientras arrancaba la imagen nueva, en horario de tienda. Las próximas subidas se avisan antes y se proponen fuera del horario de la tienda.

### 2026-12-09: Oferta de Reyes Magos — lista de precios e instrucción para Claude en Chrome (solo documentos; el ERP no se tocó)
- **Pedido:** que la web y el sistema muestren los mismos precios de Reyes (camas y combos con colchón), con una instrucción para que Claude en Chrome prepare la campaña desde la herramienta «Campaña del sitio»; y comparar con la instrucción de una compañera en aprendizaje.
- **Hecho:** [CAMPANA_REYES_2026.md](CAMPANA_REYES_2026.md). Tiene los 24 productos (12 modelos) y los 12 combos del PDF del jefe, que coinciden con el calendario. La instrucción tiene 8 pasos: mirar, Empezar de cero, precios de campaña, fechas, 12 productos Combo de precio fijo, el texto «Combo con colchón $…» de cada cama, comprobar y publicar solo con «publica los combos». También están la tarea del 7 de enero y el espejo con la otra instrucción.
- **Lo que se aprendió:** (1) `ver_calendario` corta los textos: la Queen 805 ($114.99) solo se ve con `ficha_de_textos`. (2) La campaña no puede rebajar un producto de tipo Combo, y en una cotización el combo cama + colchón va con la cama a precio normal (interruptor apagado). Por eso un combo con precio de publicidad solo se logra con un producto Combo de precio fijo. (3) El texto del combo de cada cama (`dcasa_combo`) no lo toca la campaña: hay que cambiarlo a mano y devolverlo. (4) Con los colchones elegidos, 5 combos (King ×3, Full UP004 y Full 801) salen más caros que comprar suelto: es aviso para Abrinay, no frena.
- **Sigue:** pegar la instrucción en Chrome con un usuario de Gerencia. Abrinay decide los 5 combos, publicar o no los combos y las almohadas del 15 al 17. El 7 de enero: devolver los textos y archivar los combos.
- **Juan y el conocimiento (decisión de Gerencia, 9/12):** la fecha de fin es interna; Juan dice «por tiempo limitado, hasta agotar existencias». Los precios y la existencia los saca siempre de la ficha y de la campaña, nunca del conocimiento. La entrada 77 (Reyes) se creó apagada y sin precios. Al activar la campaña se enciende y se apagan para siempre la 72, 74 y 76 (Full 6220 del Día de las Madres) y la **73** («la King de $109.99 del anuncio», que con Reyes chocaría con los $99.99). Los dos combos del Día de las Madres terminaron el 9/12 (dueño): Chrome los archiva (PASO 6B) y se apaga también la 69. PASO 1 de Chrome: campaña anterior «Día de las madres» (27–30/11) terminada y sin productos marcados; los 24 precios normales cuadran; CSOK-10 y DSRSOQ en 0 y sin publicar, IM-2002 con 2 e IM-2001 con 12; el formulario de un producto Combo no muestra impuestos (normal: el ITBMS lo lleva cada pieza). **Cambio de plan (tarde):** sin productos combo (el error del Día de las Madres: amarran cama y colchón y hay que archivarlos). Chrome borró los 7 «COMBO REYES» y las 9 opciones «Reyes ·» que alcanzó a crear, no hizo el PASO 6 y archivó los dos combos del Día de las Madres; las 24 camas quedaron en la campaña con su precio (descuentos de 6,3 % a 36,4 %), nombre y frase puestos, sin fechas: «lista para activar». Comprobado por MCP: no queda ningún «COMBO REYES» ni «DÍA DE LAS MADRES». Propuesto (espera el «sí»): «colchón del combo» y «precio del combo» por cama en la campaña; y para 5 combos del PDF más caros que las piezas sueltas, cambiar el colchón (DR-1024 en King, First Class Full en Full UP004 y 801) o dejarlos al precio de las piezas. **Activada (2:08 p. m., por la persona que lleva el sistema):** Desde 9/12 Hasta 6/1/2027, «Activa ahora»; /promociones ya muestra las 24 camas con su precio de Reyes y el normal tachado (comprobado con curl). Juan: la 77 se encendió sin precios ni colchón por combo (el combo lo cotiza una vendedora hasta que la campaña sepa ponerle precio) y se apagaron para siempre la 69, 72, 73, 74 y 76. Visto de paso: /promociones muestra los 3 textos viejos «Combo con colchón $339.99 / $349.99 / $339.99» de tres King (no cuadran ni con el PDF ni con lo que cobra el sistema), y Brian por MCP (`ver_producto`, `buscar_productos`) da el precio de lista, no el de campaña (Juan y la cotización sí dan el de Reyes). **Combos sin productos (misma tarde):** encendido «La campaña también rebaja los combos» (cama de Reyes + colchón a su precio en combo) y mensaje a las vendedoras con la tabla del precio del colchón para que el combo quede en el precio de Reyes (CAMPANA_REYES_2026 §7, colchones de la opción B). Nada que desplegar para vender. Sigue: construir «colchón del combo» y «precio del combo» por cama en la campaña (rama, pruebas, revisión aparte, capturas y «sí»). **Conocimiento limpio de precios a mano:** la 33 (camarote triple) y la 39 (825Q) quedaron sin precio (la herramienta lo da); revisadas sin choque con Reyes la 10, 19, 20 (servidor público 20 %, no se acumula), 63 (envío gratis) y 71 (bolitas). Almohadas del 15 al 17: punto 8 del mensaje a las vendedoras (ALMOHADA-001, 96 en existencia, a precio 0 con clave de Gerencia). Abierto para el jefe: si un servidor público puede escoger su 20 % sobre el precio normal en vez del de Reyes (la Queen Y0300300 negra le quedaría en $103.99 contra $109.99 de Reyes), y las piezas del calendario con precios de antes (§3.4). Chrome vació el «Combo (texto del Excel)» de 6877KBE, N-F12002-K-BR y LTSC-01-2806-K-BK (comprobado en la web: ninguna cama de Reyes muestra combo). Ojo: un agente de Chrome puede repetir de memoria un estado viejo (dijo «Terminada» con la campaña activa); se comprueba en la web pública, no se le cree. Lección: antes de encender una oferta, buscar en el conocimiento (`ver_conocimiento` con «$») las notas con precio escrito a mano de los productos de la oferta.

### 2026-12-08 (noche): campaña «Oferta de Reyes Magos» en el Calendario de Marketing (12 piezas en borrador; el ERP no se tocó)
- **Qué pidió la dueña:** diseñar la campaña «¡Los Reyes Magos y el Niño Jesús se acercan ya!» (9 dic – 6 ene) de los PDF de los jefes, con buenos ganchos, «que genere ruido, bulla y se convierta en ventas»; mínimo 2 reels, 2 carruseles y 2 posts, fotos reales del sistema, camas variadas, fondos desenfocados, animación y zona segura. Aprobó guiones, voces y costos. **Todo queda como borrador sin programar: «Yo lo programo y yo lo publico… es mi decisión publicar».** No se llamó `programar_publicacion` ni `programar_lo_aprobado`; `ver_cola` confirma que ninguna de las 12 está en la cola.
- **Las 12 publicaciones (proyecto «Reyes Magos 2026» en la galería), con la fecha y hora sugeridas:** C1 lanzamiento, los 4 reyes y sus camas (`p6cadafcae98d`, 9 dic 12:30) · R1 «Llegan los Reyes» King/Queen/Full/Twin (`pe4ac41b4aa94`, 9 dic 19:30) · P1 King por menos de $100 (`pd8cb81ae3c67`, 10 dic 10:00) · C2 King y Queen (`p7c4bd99cbba1`, 12 dic 10:30) · P2 «Tu décimo rinde como oro», aviso de los combos (`p86f7c56ef137`, 14 dic 18:30) · R2 combos + 2 almohadas (`p6ce1e4db837b`, 15 dic 18:00) · C3 combos de Reyes (`p40bb0f4d3f03`, 16 dic 12:30) · P3 hoy cierra la oferta relámpago (`pea733573e667`, 17 dic 10:00) · C4 Full y Twin (`p4517bc15ca97`, 18 dic 18:30) · R3 «El Niño Jesús», Twin (`p451164b0c262`, 22 dic 18:00) · P4 los Reyes se despiden (`pf0defe8e7a1f`, 2 ene 10:00) · R4 «Mañana es Día de Reyes» (`pdb30e5e4ed67`, 5 ene 18:00). Cada una con texto, gancho (`forma_gancho`), hashtags, guion en el formato de la agencia y `nota_interna`; los reels con su portada.
- **Dos correcciones de la dueña, aplicadas en pantalla, voz y textos:** (1) todo precio dice **«costaba $X → te queda en $Y»** («la gente tiene que entender que te costaba tanto y ahora te queda en tanto»); (2) **«precio de Reyes» no se entiende**: se dice **«Oferta de Reyes Magos»** y el gancho nombra a los Reyes Magos («tiene que quedar muy claro que es con este propósito»).
- **Reels:** voz de Emma, música de la biblioteca, efectos colocados a mano. Los cuatro medidos con `medir_voz.py`: voz entera (en el R4 el script marcó un «corte» en «La Queen:» que era un falso parecido con «La Full:»; correlación 0,91 en su sitio). **Costo:** voces ≈ $1,33 en tres rondas (la última, con «Oferta de Reyes Magos», ≈ $0,56) + música $0,06; diseños, renders y portadas, gratis.
- **Esperan a la dueña:** revisar y programar las 12; **cargar los precios de Reyes en el ERP antes del 9 dic** (hoy el ERP tiene los de siempre: el «costaba» de las piezas es el precio actual del sistema y el «te queda» sale del PDF); decidir qué hace con las publicaciones ya programadas que dicen precios de antes (14 dic `pe74e33969189`, 23 dic `p1f589fd4d178`, 29 dic `pf59929a502ca`, 31 dic `85c5383201ee` y `pfd39c381d432`); el horario de la tienda del cierre solo llega al 23 dic; los combos no tienen precio «antes» (se anuncian sin tachado); la Full 6220 cuesta $79,99 en beige y gris oscuro y $99,99 en gris claro y rosada (en el C4 el «costaba» va como rango, $79,99–$99,99); las fotos de la Twin salen del sitio web. El calendario avisa que esos precios no están en su catálogo: es esperado (vienen del PDF).

### 2026-12-08 (tarde): el conocimiento de Juan por Brian y el MCP — EN PRODUCCIÓN (`31f767f7f5a5`, PR #152)
- **Pedido:** «que la herramienta MCP de gerencia o administración pueda añadir y actualizar conocimiento; todo lo del conocimiento vía MCP, así como en Baby Caleb, o a través de Brian».
- **Hecho (traído de la copia de Baby Caleb, donde está en producción desde el 2026-12-04):** `ver_conocimiento` (lectura), `ensenar_a_juan`, `cambiar_conocimiento` y `borrar_conocimiento` (construcción) en `dcasa_conversaciones/models/herramientas_conocimiento.py`. Solo Gerencia de ventas, como quien pide (sin sudo), con nota «por Brian» en el historial de la entrada; Juan lo usa al instante, sin despliegue. `ensenar_a_juan` crea el tema o actualiza el que ya existe (mismo título sin mirar mayúsculas ni acentos) y lo enciende; `borrar_conocimiento` solo apaga (se vuelve a encender). Las automáticas («Dónde estamos», «Socios») no se escriben a mano. Prueba `test_conocimiento_brian.py`, Guía (`juan-conocimiento`) y `BRIAN.md` al día.
- **Revisión antes de subir (un revisor aparte, 2026-12-08):** tres arreglos con su prueba. (1) Juan lee solo las primeras 2.000 letras de cada entrada (`MAX_CONOCIMIENTO`): por Brian no se escribe más y `ver_conocimiento` avisa si una entrada de la pantalla se pasa. (2) Un contenido con cifras del programa Socios (puntos, canjes o referidos con un número al lado) se rechaza: esas cifras salen solas de `puntos.json` (regla 1 de Socios); un teléfono o «puntos de venta» sí pasan. (3) Un agente de IA no enseña, cambia ni quita conocimiento aunque se le abra la herramienta (`brian.agentes`, patrón `ensenar_…`/`…_conocimiento`). Además: al reemplazar un contenido se devuelve el anterior y se avisa si la nota de la entrada dice «PENDIENTE» (Garantía y Compra de fábrica). Quedan como están, por bajos: dos entradas con el mismo tema creadas a la vez y las duplicadas viejas (Brian pide el id).
- **Velocidad revisada:** `/dcasa/salud` → `1413dba87ed5` (velocidad y 1 vCPU), base al día y humo ok; la portada, `/shop` y `/web/login` contestan en 0,5–1,3 s desde la sesión (parecido a Baby Caleb). Los registros de un día de tienda no se pudieron leer desde aquí.
- **Tres cambios viejos de esta rama, apartados (revertidos, no perdidos):** del 2026-12-01, nunca aprobados ni anotados aquí: los menús de Odoo que la tienda no usa ocultos aun en modo desarrollador (`818c4cd8`), sumar el envío en la pasarela con la casa marcada (`e183dc8d`) y una prueba del código público (`46d70690`). Se revirtieron para que esta subida lleve solo el conocimiento; se recuperan revirtiendo sus «Revert» cuando la dueña los apruebe.
- **Autorización:** el dueño pidió «me avisas cuando esté en producción y lista la herramienta de poder añadir al conocimiento vía MCP en D'CASA» y «lo antes posible».
- **Producción (receta completa):** CI 48114440389 con staging sobre `31f767f7` (todo verde; staging sano `31f767f7f5a5`) → PR #152 `[skip ci]` → squash `aff3c9ef` con el SHA probado → árbol igual al probado → Desplegar 48133786389 (`entorno=production`, digest `sha256:f4f579a4…`, `app_version=31f767f7…`, respaldo previo) sano a las 19:01 UTC: `/dcasa/salud` → `31f767f7f5a5`, `base_al_dia`, humo ok; la Guía de producción ya trae la nota nueva de «Enseñarle algo nuevo a Juan». CI del PR cancelado, `merge -s ours` subido. Juan, el borde y el puente no cambiaron (no se despliegan). Las herramientas aparecen en el MCP en una sesión nueva o tras reconectar el conector; para cargar varias cosas, una llamada a `ensenar_a_juan` por tema.
- **Píxel de Meta:** el recordatorio de lo que falta encender a mano y programar quedó arriba de [META_EVENTOS.md](META_EVENTOS.md) (sin programar nada: cada punto necesita el «sí» del dueño). Lo que ya está encendido en Meta (coincidencia avanzada automática y puerta de enlace) se queda así por decisión del dueño.

### 2026-12-08: WhatsApp de seguimiento en producción, más capacidad en espera y la lentitud medida y arreglada en la rama (sin producción)
- **Puente del QR en producción:** `puente-wa` desplegado (prueba en seco 47948224449, despliegue 47949004388); la dueña puso `WA_TOKEN` y `WA_SESION_CLAVE` en el panel de Cloudflare. Juan quedó enlazado al puente (binding `PUENTE`, PR #150, Desplegar Juan 47955149177) y, tras poner ella el mismo `WA_TOKEN` en `dcasa-juan`, `/salud` dice `whatsapp_qr` configurado sin faltantes. **Falta:** que la dueña vincule el teléfono (Conversaciones › Conexiones). Día 1 solo recibir; desde el día 2, pocos contactos nuevos por día.
- **Capacidad:** la dueña eligió 1 vCPU con la misma memoria y disco (4 GiB, 8 GB): mismo costo fijo. PR #151 abierto, **espera su «Squash and merge»** y se despliega fuera del horario de la tienda (unos minutos sin servicio), con la imagen ya probada (`sha256:b63708bf…`, `app_version` `8695c180443f…`).
- **Lentitud (incidente 9 en CONTEXTO_AGENTICO):** la dueña pidió auditar antes de tocar código y revisar si ya había pasado. Con sus registros: la lista de Conversaciones se pedía entera ~300 veces en 8 min (cada aviso, en cada pantalla abierta) y el pulso de «Ana está viendo» avisaba a todo el equipo cada 20 s aunque nada cambiara. Es la reincidencia del incidente 6 (la regla 9 nunca se aplicó a Conversaciones); no fue la Zona (los registros son de antes de que subiera). **Arreglado en la rama, con pruebas que fallaban antes:** la pantalla pide solo las filas que cambiaron, en tandas de al menos 1,5 s; «sin leer» se cuenta; el pulso solo avisa si algo cambió. La configuración de Juan se midió (0,6 % del tiempo) y no se tocó. **Sigue:** CI a staging, mostrarle el antes y el después, y producción con su «sí».
- **De paso, un error real de la Zona:** «Cerrar a mano» rechazaba de 7 p. m. a medianoche un cobro de esa misma noche (comparaba el día de Panamá del cobro con el día UTC del pase). Arreglado con su prueba (`test_un_cobro_de_esa_misma_noche_en_panama_cuenta_como_despues_del_pase`); salió porque una prueba de navegador fallaba solo de noche, también con el código anterior.
- **La dueña preguntó** si un administrador puede trabajar la Zona: sí (ve y hace todo), pero sin el rol de persona no le reparten casos, no le cuentan las ventas y no tiene el tope de descuento; se le recomendó un usuario aparte con solo el rol de persona.

### 2026-12-07 (noche): despliegue a producción `8695c180443f` para cargar el token de Meta (PR #149, squash `3995414a`, CI/CD 47908830308, Desplegar 47933396438)
- **Para qué:** la dueña pegó `META_CAPI_TOKEN` en el panel de Cloudflare del Worker `dcasa` y Odoo seguía diciendo «Falta el token»: el contenedor solo lee los secretos nuevos cuando arranca con una **imagen nueva** (no basta guardar el secreto ni desplegar la misma imagen; ver CONTEXTO_AGENTICO › Cloudflare). La imagen nueva lleva el arreglo del arranque (`dcasa_zona_ataque` en `ODOO_MODULES`, con su prueba), las pruebas de la Zona con el reloj congelado de verdad y el manual de la Zona.
- **Lo que pasó en el camino:** el CI 47889230188 (commit `dab61af`) falló en 8 de 9418 pruebas **solo por el reloj**: las pruebas de la Zona congelan «lunes 2026-12-07 10:00 a. m.» y `create_date` sale de la hora de la base (`cr.now()`), que `freeze_time` no congela; pasaban únicamente antes de las 15:00 UTC de ese día. Se arregló en `ZaCase.setUp` (la hora de la base sigue al reloj de Python) y una cotización «vieja» de prueba se crea antes del caso. Como esa imagen nunca se subió al registro (el CI se frenó), **no había digest que desplegar a mano**: hubo que repetir el CI completo (47908830308, todo verde, imagen `sha256:b63708bf…` en staging) y desplegar esa.
- **Resultado:** `/dcasa/salud` con `version` `8695c180443f`, `base_al_dia: true`, `humo: ok`; Inicio 200. **Falta que la dueña confirme** que Ajustes › Meta dice «Token de Meta: cargado» y que «Enviar evento de prueba» llega a «Probar eventos».
- **Meta, lo ya comprobado:** el píxel `1718550176584103` está puesto en el sitio y Meta recibe los PageView del navegador (Probar eventos). Decidido con la dueña: primero el píxel, luego «Ventas de la web»; «Ventas de la tienda» espera la respuesta del abogado sobre el consentimiento en tienda.

### 2026-12-07 (tarde): Zona de Ataque EN PRODUCCIÓN `2a205520c63b` (PR #148, squash `18e8cd51`, CI/CD 47828985646, Desplegar 47869209658, Juan 47872818625)
- **Autorización:** la dueña revisó staging y dijo «Bueno, vamos a producción».
- **Cómo:** receta de DESPLIEGUE.md. Imagen ya vista en staging (`imagen_digest` `sha256:b325b400cca02437031fb8cca7fd74b8234c1fb840e3db3ec196158769992e3c`, `app_version` `2a205520c63bed4fb4aaf03c60db264cd3011577`, respaldo previo). El árbol de `main` = el de la punta de la rama (`957ac9aa`); del commit probado solo difieren 4 documentos. **La unión del PR la hizo la dueña** en GitHub: a esta sesión el clasificador del modo automático le negó unir a `main` (ver CONTEXTO_AGENTICO). No se abrió CI en `main`.
- **Verificado:** `/dcasa/salud` → `version` `2a205520c63b`, `base_al_dia` true, `humo` ok; `/`, `/shop` y `/web/login` en 200. Juan desplegado a producción (sus pruebas en verde). **No se desplegó** el puente QR (`puente-wa`): en producción ese canal sigue sin configurar, así que la Zona ve su cola pero no puede escribir hasta conectar el WhatsApp de seguimiento (lo dice la pantalla Puesta en marcha).
- **Manual de inducción:** la dueña pidió un PDF con capturas para la persona que opere la Zona: [manual_zona_de_ataque/Manual_Zona_de_Ataque.pdf](manual_zona_de_ataque/Manual_Zona_de_Ataque.pdf) (fuente `manual.html`; capturas con datos de ejemplo hechas con una prueba temporal que no se subió).
- **Falla después de subir:** el menú no apareció. `dcasa_zona_ataque` **no estaba en `ODOO_MODULES`** (`docker/entrypoint.sh`): el código llegó pero el módulo no se instaló (tampoco en staging; nadie lo miró allí). La dueña lo activó ella desde Aplicaciones y confirmó que el menú ya aparece. Arreglo en la rama (`8dd0b58`): el módulo en la lista y `scripts/tests/test_modulos_de_arranque.py` (falla si un módulo propio no se instala al arrancar, salvo `dcasa_fe_pa`). **Ese arreglo no está en producción**: sube en la próxima actualización con su «sí»; mientras tanto, una actualización que no lo lleve no pone al día la Zona (`-u` no la incluye).
- **Sigue:** conectar el WhatsApp de seguimiento en producción (desplegar `puente-wa` con su «sí») y que Gerencia complete Puesta en marcha (personas, tope por hora, descuento, cuenta bancaria, Telegram, comisión). La regla alternativa de los 30 días sigue apagada.

### 2026-12-07: Zona de Ataque — relevo terminado, corrida completa y PR en borrador (ya en producción, ver arriba)
- **Qué se hizo:** los 8 bloques de «Lo que falta» en [RELEVO_ZONA_DE_ATAQUE.md](historico/RELEVO_ZONA_DE_ATAQUE.md): dinero (C1, A1, A3, M6, B2…), núcleo y permisos (un agente de IA solo escribe por el MCP; leer sigue aunque estén en pausa), herramientas de agentes, mensajes escritos por IA, guardia de Juan del lado Odoo, visibilidad por RPC, Puesta en marcha y bandeja de Caja con capturas antes/después (`docs/capturas/zona_de_ataque/`).
- **Pruebas:** corrida completa única con todos los módulos instalados: 4428 pruebas, 2 fallas y 1 error (pruebas que no seguían lo decidido), corregidas y vueltas a correr (0 fallas). `juan/` 2523 pasan, `puente-wa/` 774 pasan. CI 47795280935 con `desplegar_en=ninguno`.
- **Tropiezos:** dos reinicios del contenedor cortaron corridas largas (hubo que levantar PostgreSQL de nuevo); la primera corrida falló en masa por no instalar la Guía y «Mi cuenta» (se instalan todos los módulos y se limitan las etiquetas de prueba).
- **La dueña aprobó las capturas y eligió staging primero** (corrida 47828985646, `desplegar_en=staging`). **Staging quedó arriba y en verde** (Odoo y Juan desplegados; portada, login y salud responden 200). **Espera su «sí» para producción** tras revisar staging; el PR sigue en borrador. La regla alternativa de los 30 días sigue apagada.

### 2026-12-06 (noche): Zona de Ataque — 103 preguntas a la dueña y diseño al día (solo documentos; el ERP y la producción no se tocaron)
- **Qué se hizo:** la dueña contó el contexto (la auditoría de ChatGPT mostró que el cuello de botella es el cierre de ventas sin seguimiento; las vendedoras no dan la milla extra; quiere una o varias personas con «un arsenal» y que se mida con precisión para justificar su pago) y pidió **mínimo 100 preguntas de opción múltiple con «No entendí» siempre**. Se contestaron **103**, por el chat. Quedaron en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md): «Lo que decidió la dueña», el cuerpo ajustado a eso, las 6 decisiones del primer diseño resueltas y los **Pendientes**.
- **Cómo se le pregunta:** primero se publicó un artefacto con las 149 preguntas (https://claude.ai/artifact/DXGon1CPSUxwqkSMWEKJ3K) y **ella pidió que fuera «aquí mismo, no en un artefacto»**: se preguntó con `AskUserQuestion` de a 4 (3 opciones + «No entendí»); cuando contesta largo, se resume fiel y se sigue. El artefacto quedó sin uso (no se borró; no se le pidió).
- **Lo que más cambia el diseño:** el QR es de la Zona; Sofía pasa a la Zona al **1 día** sin respuesta (con filtro de intención configurable) y la vendedora no se entera; la Zona **solo cierra** y devuelve la venta al panel de ventas (reparto parejo; logística de las vendedoras); atribución a **30 días** con ruta completa y doble atribución en tienda; solo Caja confirma pagos; el pago a la Zona **no está decidido** (todo configurable, vacío de fábrica).
- **Segunda ronda (misma noche, pedida por ella: «hazme esas de las que no entendiste»):** se preguntaron los pendientes y quedaron cerrados (ver `docs/ZONA_DE_ATAQUE.md`, «Pendientes»). Lo nuevo más grande: **Juan trabaja en la Zona como piloto automático con el nombre de la vendedora** (modo Zona en `juan/`), y el **MCP se abre para ver y contestar conversaciones** (agentes de la Zona y de gerencia).
- **Esperan a la dueña:** su «sí» para programar.

### 2026-12-06: video de gracias con las tomas de la dueña (Papá Noel y los juegos artificiales del 5 de dic) — el ERP no se tocó
- **Calendario de Marketing, sin programar:** «Gracias · Inauguración de la Navidad» (24,4 s), publicación `p71e79ad6df60` (hoy 20:00; la dueña borró la anterior `p1b9e56d90030` y se creó otra igual, con texto, hashtags y guion). Video `b8853dc3-7753-4125-a66c-887cf13ca072`. Voz de Emma (≈ $0,09, 393 caracteres; se reutilizó en cada versión), música «D'CASA Black Friday — fiesta electrónica 30 s (1)». Se usó la skill `videos-dcasa` tal cual está; **no se le agregó nada** (ver abajo).
- **Cómo:** el clip `.mov` (HEVC, 19 s, 1080×1920) se pasó a H.264 sin audio (el original era ruido de gente y música en vivo) y entró como capa `video` por escenas; letras Anton crema + Dancing dorado; cierre con el logo y las piezas de la galería (`galeria_ids.json`).
- **Primera entrega (v3) y lo que dijo la dueña:** «no me gusta ese sonido de transición» (el automático, que suena como un grillo): más sutil o ninguno; «no me parece bien oscurecer el video» (la skill sugiere `oscurecer` 0,3–0,45 y se aplicó 0,3): se puede difuminar partes para que el texto se lea; «las podemos mejorar». **v4:** sin `oscurecer`; el clip lleva **difuminada solo la franja de arriba** (ffmpeg: copia con `gblur` pegada con una máscara que baja de y 0,10 a 0,33) y las letras llevan una sombra más fuerte; las transiciones suenan con efectos colocados a mano (`swipe-velvet`, `swish-soft`) a -10 dB (≈ -17 a -20 dB bajo la voz, -1 dB sobre la música) en lugar de los automáticos.
- **La dueña pidió que no se aprenda ni se agregue nada a la skill: «yo no te he dicho nada que aprendas, sino que utilices la skill».** Se había agregado un archivo nuevo, dos ejemplos y una fila a `SKILL.md` y se le mandó el `.skill` rehecho: **se devolvió la skill a como estaba** (queda en el historial de git, commit `0564536`). Lo técnico va solo en estas notas y en CONTEXTO_AGENTICO. Regla: con la skill se *usa*; solo se le escribe algo cuando ella lo dice.
- **Error mío, a contar:** se ligó el video a la publicación `pb24112fed72c` («La gran final de la Navidad») **sin mirar que ya había salido ayer a las 7:15 p. m.** (Instagram, Facebook y TikTok). Se desligó y se creó la publicación nueva, pero el video v2 quedó puesto en los medios de esa ficha del calendario (lo publicado en las redes no se tocó) y no se pudo recuperar el video que tenía antes (no hay herramienta para verlo). También se le guardó, y luego se vació, un guion y la «forma de gancho». La dueña dijo que va a eliminar el video del calendario para que se rehaga.
- **Esperan a la dueña:** programar `p71e79ad6df60` (su hora de hoy 20:00 es provisional); confirmar la frase «familia de casa» dicha así; saber qué video llevaba «La gran final» para volver a ponerlo.

### 2026-12-05/06: EN PRODUCCIÓN `ac929c35ab6b` — la política de privacidad ya trae la sección de Meta (PR #146, squash `e50f1b00`, CI/CD 47578568976, Desplegar 47585616000)
- **Qué se pidió:** la dueña dijo que el abogado y el equipo ya aprobaron todo y que el píxel y el catálogo de Meta «ya deberían estar en producción»: solo faltaría poner el número y publicar. Se revisó y **la única pieza que faltaba era la sección «Anuncios y medición con Meta» en la política publicada**: sin ella, `_dcasa_meta_validar` no deja encender el píxel ni las ventas («Todavía no se puede encender…»). El catálogo (`dcasa_meta_catalogo`) nunca tuvo esa compuerta.
- **Qué quedó:** `website_dcasa/views/legal_templates.xml` con el bloque `id="privacidad-meta"` (qué se usa, qué datos, solo si aceptas, a quién y dónde, base legal, cómo retirarlo, conservación) y el párrafo de Cookies ya no dice «no usamos cookies de publicidad»; la fecha de `/privacidad` avanzó al 5 de diciembre de 2026 (`PAGINAS_LEGALES['/privacidad']['actualizado']`; otros módulos solo la avanzan). Nada se enciende solo: píxel, ventas y catálogo siguen apagados (`estado_de_meta`: `clave_de_meta` falta, `es_produccion` true, 304 productos listos para el catálogo, 0 fuera).
- **Pruebas:** las que suponían «sin sección» ahora la retiran a propósito (`retirar_privacidad` en `dcasa_meta_eventos/tests/common.py`); una prueba nueva comprueba que la política real trae la sección y que el píxel se enciende sin publicar nada; la prueba de fecha de Brian compara fechas, no texto (`_fecha`). El primer CI se canceló: una prueba mía suponía que el aviso de cookies enlaza a `#privacidad-meta` (solo la casilla del checkout lo hace; el aviso enlaza a `#cookies`).
- **Verificado en producción:** `/dcasa/salud` → `version` `ac929c35ab6b`, `base_al_dia` true, `humo` ok; `/`, `/shop`, `/contactus` y `/privacidad` en 200; `/privacidad` trae `id="privacidad-meta"`. El PR #146 no abrió CI extra. Se trajo `main` a la rama con `merge -s ours` (mismo árbol `bcd8b1860e60`). Juan no se desplegó (`juan/` no cambió).
- **También en este PR:** los dos videos de la plataforma y la skill `videos-dcasa` (ver la entrada de abajo).
- **Lo que sigue (la dueña, con nosotros, ver META_EVENTOS «Paso a paso»):** crear el píxel «D'CASA web» (Coincidencia avanzada automática APAGADA), pegar su número en Odoo, guardar el token como `META_CAPI_TOKEN` en GitHub (nunca por el chat) y pedir un despliegue, «Enviar evento de prueba», y encender en orden: píxel → Ventas de la web → Ventas de la tienda. El catálogo va aparte (Sitio web › Anuncios en Meta › Catálogo para Meta). **Los módulos de Meta nunca han hablado con el Meta real:** el evento de prueba es la primera vez; esperar que las cookies no aceptadas resten medición.
- **Anotado para después (auditoría externa que la dueña pegó el 2026-12-05):** el título en inglés «Shopping Cart» del carrito, la ficha OFICINA que abre WhatsApp, las reseñas «Hace un año» y una sola foto en DR-1034. Sus tres «graves» no lo eran (agotado se puede comprar por diseño y se confirma por WhatsApp; los métodos de pago existen; «por cotizar» ya existe). La dueña pidió no gastar pruebas en el título.

### 2026-12-04 (noche): dos videos con la plataforma real — el tour del sitio web y los puntos (el ERP y la producción no se tocaron)
- **Calendario de Marketing, sin programar, para hoy:** «Sitio web · Tour “Tu casa en tu celular”» (≈ 42,8 s, publicación `p637e6903c344`, 21:30, música «power electro B») y «Tus puntos» (≈ 38,6 s, publicación `p186f63a01654`, 22:15, música «tráiler bomba navideña»). Voz de Emma, ambos con la voz entera (`medir_voz.py`). Cada uno con su texto, hashtags y la frase «la cuenta que sale en el video es de ejemplo». La dueña los programa.
- **Cómo se grabaron:** en una copia local de prueba con el catálogo real espejado (nada de producción: ni ventas ni puntos ni socios reales). Celular 390×560 grabado con Playwright, usuaria de ejemplo «Ana Rodríguez» con dos compras pagadas, direcciones, puntos, misiones y canje de verdad calculados por el programa. El chat del sitio es **Andrés** (no Juan) y en la toma responde con un guion con productos y precios reales. Todo el código y la receta quedaron en `.claude/skills/videos-dcasa/plataforma/` y `references/grabar-la-plataforma.md`.
- **Pronunciación:** «dcasapetei» salía de «de casa pe te i punto com». Se dice **«de casa pitiguay punto com»** y **«Yapi»**; quedó en la skill (regla 13, tabla en `guiones-modelo.md`), en la copia instalada de la dueña y en un `.skill` nuevo. Costó una voz extra (≈ $0.30).
- **Voces:** ≈ $0.60 en total para los dos (dos generaciones cada uno por la corrección de «pitiguay»).
- **Esperan a la dueña:** confirmar que **Tarjeta (Tilopay) y Yappy están encendidos en el cobro de producción** (el video los muestra como opciones), que los premios de $5 y «Dos almohadas» (400 puntos) siguen vigentes, y que está de acuerdo en que las frases del chat Andrés en el video son ejemplos. Queda un video de prueba «PRUEBA caja de video (borrar)» en el Calendario (se borra con su visto bueno).

### 2026-12-04 (tarde y noche): reels de camas con la skill `videos-dcasa` y el Excel de embarque contra el sistema (el ERP no se tocó)
- **Videos (Calendario de Marketing):** siete reels de camas con voz de Emma, todos como publicación sin programar: Full 6220 (V3, V4; la dueña ya los publicó y dijo «fabulosos, perfectos»), King 6877 (V1, V2), King 2002 (V5, V6) y la línea 1002 «costaba / te queda» (V7, 20:30). Voces ≈ $0.89 en total (estimado).
- **La narración «se cortaba»:** la `pausa` de cada escena metía el silencio dentro de la primera palabra de la escena siguiente. Arreglo: `pausa: 0` salvo la última escena; se comprueba bajando locución y mp4 y corriendo `medir_voz.py`. Detalle en CONTEXTO_AGENTICO.
- **Skill nueva `.claude/skills/videos-dcasa`** (reglas de la dueña, flujo con las herramientas del calendario, scripts de piezas/vista previa/guion/medición y el kit de marca). Se carga sola al abrir una sesión nueva en el repo; léela antes de hacer cualquier video.
- **Excel LTSC09 (6 modelos, 22 variantes, 628 unidades) contra el sistema:** 6220 Queen gris claro (Excel 9) y Queen rosada (1) están en 0; no cuadran las cantidades de 6220 Full gris oscuro (199 / 194), beige (108 / 106) y gris claro (28 / 35), de 1002 Full rosada (25 / 24) y Queen rosada (13 / 14; el total de la 1002 sí cuadra en 88) y de 6877 King beige (4 / 13). Los precios del sistema son menores que los del Excel en toda la 1002 y la 2201 Twin: la dueña dice que están bien (los bajaron los jefes). Cada cama tiene 1 sola foto en el sistema (la 6877 King beige y la 2806 King negra tienen 9). **No se cambió nada en el ERP.**
- **Precios «antes»:** el sistema no guarda el historial. Se comprobaron por ventas anteriores (King 6877: $129.99 el 12 y 15 de nov.; Full rosada 1002: $119.99 el 3 de dic.) o por el Excel de los jefes. De la Full 6220 no hay «antes» (no se vendió antes): se le preguntó a la dueña.

### 2026-12-04: EN PRODUCCIÓN `682ccb2175fd` (PR #145, squash `080aecc1`, CI/CD 47360565015, Desplegar 47376947359, Juan 47380218926)
- **Subió a producción a las ~16:50 UTC** todo lo de 2026-12-02 a 12-04 (entrada siguiente), con la dueña diciendo «pásalo a producción lo
  antes posible» (2026-12-04). Imagen `sha256:7c0fa2f0c0d037f80e3724f229d80671c6a0b773b64167d2ecbefc4d0fa7f32f`, respaldo previo
  hecho, `/dcasa/salud` con `version` `682ccb2175fd`, `base_al_dia: true`, `humo: ok`; inicio, `/socios/premios` y `/mi-cuenta` 200.
  Juan desplegado a production (cambió `juan/`). El PR con `[skip ci]` no abrió otra corrida; `main` y la rama tienen el mismo árbol
  (`e8b14c70`, `git merge -s ours`).
- **Antes de subir pasó la revisión adversarial** (tres revisores independientes: dinero, acceso y PIN, premios y correos) y encontró lo que
  7,933 pruebas en verde no veían: 3 ALTOS (llave de contexto de dinero forjable por RPC; dos tomas de cuenta con solo el celular) y ~25
  medios/bajos, todos arreglados con prueba salvo lo anotado en `docs/SOCIOS.md` («Pendiente de decisión») y `docs/CAMILA.md`.
  Corrida final: Odoo, Juan, borde, puente y simulacro en verde; staging sano con `682ccb2`.
- **Cambia para el mostrador:** dar acceso por WhatsApp o con código es **solo de Gerencia**; vendedora y Caja buscan, afilian, desbloquean y
  dan acceso por el correo verificado del cliente; al dar acceso por mostrador el correo verificado de la cuenta se limpia y sale un aviso.
- **Sigue apagado/pendiente:** el WhatsApp de seguimiento por QR (falta el número, `WA_TOKEN` y `WA_SESION_CLAVE`); correos a clientes solo
  con el interruptor de producción encendido; sin probar contra Resend ni Telegram reales.

### 2026-12-03/04: seis agentes en paralelo: correos libres, auditorías de Sofía, del puente QR y de puntos, atención a socios y premios (ya en producción, ver arriba)
- **Pedido de la dueña:** correos con la marca «de forma súper libre» (una imagen y texto, recordar los puntos, ofertas); auditar a
  Sofía, el WhatsApp del QR («que no se muera») y el sistema de puntos; que al equipo le sea fácil dar acceso, editar puntos e inscribir
  socios, recuperar el PIN (con Resend); que poner premios y descuentos canjeables sea fácil; «trabaja con multi agentes todos en paralelo».
- **Staging tenía lo aprobado el 2026-12-02** (`a696a93`; corrida 47091425203, repetida por una prueba de Camila que dependía
  del segundo exacto, arreglada en `35cd114`). Desde el 2026-12-04 staging tiene TODO lo de esta entrada (`b3ef61d`).
- **Camila (`d481df3`):** «Correo libre» (una imagen y tu texto, con la marca) y «Tus puntos»; Brian los prepara con
  `preparar_correo_libre`. 278 pruebas. Sin probar contra Resend real.
- **Puente QR (`582aac5`):** 20 arreglos de la auditoría hechos desde el documento (no hubo permiso al repo de Baby Caleb): cola que no
  pierde mensajes, apagado ordenado, reintentos con espera y azar, estado «bloqueado», QR a pedido, comprobar que el número tiene
  WhatsApp (422 `sin_whatsapp`), carrera del 515. 763 pruebas. **Nunca probado contra WhatsApp real.** Faltan: cuenta regresiva del QR
  en Conexiones, llave de idempotencia Juan↔puente.
- **Sofía (`8b59341`):** 10 hallazgos arreglados: lo programado vuelve a pasar los frenos a su hora; «No contactar» cancela lo
  programado; BAJA con cortesías; el libro solo cuenta lo que salió; un primer mensaje a la vez; aviso a Gerencia si Sofía no revisó
  (`ir_cron_sofia_latido`, ajuste en minutos). Conversaciones+Sofía 1,819 pruebas y Juan 2,116, en verde.
- **Puntos, arreglos de dinero (`7f984ff`):** cancelar un pedido ya no devuelve el premio si su factura sigue publicada (vuelve con
  la nota de crédito total); la línea del premio no se cambia (ni Gerencia) y vaciarle el canje ya no deja el código reutilizable;
  quitar, cancelar o borrar un pago anula la compra y el referido, y volver a pagar acredita una sola vez; las notas de crédito se
  suman y cancelan los premios pendientes que ya no alcanzan; quien queda debiendo puntos se ve («Deben puntos») y no pide
  premios; sin la cifra de horas, el canje de vendedores queda apagado; el PIN suelto que un cliente le escribe a Juan se tapa
  (Worker) y se retira del historial (Odoo). Juan, Brian, la cotización, la factura y la ficha del chat dicen «puede usar N»
  cuando no es el saldo. 42 pruebas nuevas + 6 de vitest. **Sin hacer:** espera en días para los puntos de misiones
  (`misiones.candado.diasDeEsperaTrasLaPrimeraCompra: null`, decisión de la dueña) y un cobro sin asiento contable que deja
  la factura «pagada» sin puntos (visto en una prueba suelta; revisar los métodos de pago de producción).
- **«Atender a un socio» y PIN (`7f984ff`):** pantalla de mostrador (primera del menú Socios): por celular se ve la ficha y se
  afilia, se da acceso, se desbloquea y se reenvía la verificación; nadie del equipo ve ni elige un PIN (enlace de 30 min por
  WhatsApp del celular de la ficha o al correo verificado; código para dictar, solo Gerencia). «¿Olvidaste tu PIN?» del
  cliente, solo con correo verificado. Correos con la marca (clase `acceso` en `dcasa_correo`). Cerrados: tomar una cuenta
  sin PIN solo con el celular (si tiene historial pide el código de su factura), campos del programa escribibles por
  vendedoras, respuestas que delataban si un número existe, el candado que nunca descansaba, y el callejón del cliente
  viejo que no podía registrarse. 73 pruebas. **Sin hacer:** pasar puntos entre dos fichas con código con un botón; límite
  por IP en `/mi-cuenta/datos/completar` (va en `edge/`); Turnstile sigue apagado.
- **Premios fáciles (`3594593`, unido desde el worktree):** tablero con foto, Pausar, Duplicar y arrastrar; asistente «Nuevo
  premio» en 3 pasos con puntos sugeridos (valor × `canje.puntosPorDolar`) y aviso si cuesta más de lo que valen los puntos;
  «Ofrecer como premio» en el producto; catálogo del cliente por niveles con candado; ticket con el código
  (`/socios/canjes/<código>`, solo su dueño); «Cobrar premio» lista los descuentos pendientes del cliente; movimientos por
  mes en Mi cuenta. Crear, pausar y duplicar comprobados en navegador. 585 pruebas en verde antes de unir; unido, 1,160
  (base + socios + mi cuenta + correo), 0 fallas.
- **Capturas mandadas a la dueña el 2026-12-04** (antes/después de «Atender a un socio», «¿Olvidaste tu PIN?», tablero y
  asistente de premios, catálogo y ticket): **esperan su «sí»**. CI/CD a staging: la corrida 47285287826 (`3d235d7`) dio 2
  fallas de 7,932 (modo oscuro de las pantallas nuevas y un `MemoryError` por el tope de memoria de la corrida); arregladas en
  `b3ef61d`. **Corrida 47294044432: 7,933 pruebas, 0 fallas; staging desplegado con `b3ef61d8a6dc`** (Odoo y Juan, humo ok).
- **Trampa de la sesión:** el límite de uso de 5 horas corta a los agentes a medias. Se retoman con `SendMessage` al mismo id, se
  guarda el avance con commits «En curso … [skip ci]» y se deja un disparador (`send_later`) para después de la renovación.

### 2026-12-02: WhatsApp de seguimiento (QR), factura por WhatsApp, Sofía y «Socios por puntos» (en `claude/merge-rama-to-main-ty3koz`, SIN desplegar)
- **Pedido de la dueña:** pasadas las 24 horas del WhatsApp oficial, seguir a los clientes calientes por el **número del QR** aunque nunca
  le hayan escrito ahí («solo el número QR»); ahí contestan Juan y las vendedoras («pueden ambos»); botón fácil para mandar la **factura por
  WhatsApp** (sobre todo por el QR). Diseño, frenos y fase B en [SEGUIMIENTO_QR.md](SEGUIMIENTO_QR.md).
- **Hecho y probado:** Juan ya puede recibir un «escribir primero» (antes moría con «canal null»; vitest 2,102 en verde); Odoo
  `seguimiento_qr.py` con frenos en el servidor y libro `dcasa.primer.contacto`; asistente «Enviar por WhatsApp» en factura y ficha (27
  pruebas nuevas); Sofía propone «Seguir por WhatsApp de seguimiento» (88 pruebas, 0 fallas); «Socios por puntos» para Gerencia (vista SQL,
  sin columna de saldo; 426 pruebas de socios, 0 fallas). La corrida conjunta de conversaciones+correo+facturas+guía dio 5 fallas que
  dependen de módulos no instalados en esa corrida (Nómina, Mi cuenta), no de este cambio: confirmarlas en CI.
- **Más tarde el mismo día:** reseñas en Google configurables (Documentos D'CASA: enlace y QR; factura de venta y mensaje
  de WhatsApp; SIN puntos, Google lo prohíbe; 224 pruebas de facturas en verde) y **misiones de puntos** con las cifras de la
  dueña en `puntos.json` v6: registrarse 250, completar datos (correo verificado + cumpleaños) 250, reseña en dcasapty.com
  500; no se canjean antes de la primera compra con puntos; invitado = bono de invitado O registro, no los dos; NO
  retroactivo (cuentan desde la instalación). 54 pruebas nuevas; las 12 fallas de website_dcasa en esa corrida son previas
  (módulos no instalados; iguales en `115e734`). Pendientes: Juan y Brian todavía hablan del saldo, no de «puntos que puede usar».
- **Auditoría (2026-12-03, revisor independiente):** 10 hallazgos, los 10 arreglados con prueba (frase de BAJA que se perdía con
  «trabajamos»; Juan ante un «BAJA»; hora programada a menos de 1 minuto; factura que frenaba a Sofía; frenos mirando otro
  número; libro de Ley 81 borrable en cascada; reloj de misiones atascable; correo de verificación prometido con el interruptor
  apagado; enlace gastado por el revisor del correo; «en unos minutos»). Suites: Juan 2,104 en verde; Odoo 2,086 + 1,254 pruebas
  con solo fallas de módulos no instalados en esa corrida (Brian: Guía y abonos; web: tienda), y un `TestSofiaEnElNavegador`
  que falló con dos Odoo corriendo a la vez y pasó solo (vigilarlo en CI).
- **La dueña dio su «sí» a las capturas** (2026-12-02). CI/CD a staging lanzado desde la sesión el 2026-12-03 (run
  47046467251); producción con su «sí». Misiones NO retroactivas mientras no diga lo contrario.
- **Esperando a la dueña:** el número nuevo (lo consigue su jefe); permiso para leer el repo de Baby Caleb (arreglos de la auditoría del
  puente); las cifras de las misiones de puntos (bienvenida al registrarse, completar datos = correo verificado + cumpleaños, reseña una vez
  al publicarse) — van en `puntos.json` en `null` hasta que las diga. El repositorio volvió a ser público: los secretos de «environments» llegan (vigilar que
  staging no se salte en verde).

### 2026-12-01 (tarde): el «¡Vaya!» después de cobrar y el correo del pago en línea (en la rama, sin desplegar)
- **Qué pasó:** tercera prueba (S02078, «Un Consejo», $1.07): cobrado, «¡Vaya! RPC_ERROR», luego «Gracias». El pedido
  quedó «venta confirmada», **por facturar** y sin entrega (es un servicio: así debe ser), y no salió ningún correo. La
  producción seguía en `12f7903304ae`: el PR #143 (la red contra el «¡Vaya!») **no se había unido**.
- **Causa y arreglo:** dos procesos cerrando el mismo pago a la vez (CONTEXTO_AGENTICO, incidente 8). Ahora el cierre
  lo hace uno solo (`FOR UPDATE NOWAIT` en `_post_process`); el otro espera su turno sin error.
- **Correo:** con «Factura automática» (Ventas › Configuración) encendida, el pedido pagado en línea queda facturado y
  pagado (la entrega solo si lleva productos) y al cliente le llega **un solo** correo: el de D'CASA «al pagar».
  Antes, Odoo también mandaba el suyo (`dcasa_correo/models/payment_transaction.py`). **Encenderla sigue siendo decisión
  de la gerencia con la contadora**; hoy `dcasa_fe_pa` (factura electrónica) no está instalado.
- **Pruebas:** con todos los módulos de producción, Tilopay + Yappy + correo: 387 pruebas, 0 fallas.
- **Sigue:** el «sí» para unir y desplegar (PR #143 + esto); volver a poner el repositorio privado.

### 2026-11-30 / 12-01: Tilopay cobraba y el pedido no se confirmaba — arreglado EN PRODUCCIÓN (`12f7903304ae`, PR #142)
- **Qué pasó:** S02065 ($1.07 con tarjeta, prueba de la gerencia): «Aprobada» en el panel de Tilopay y el cliente
  esperando en «Estamos confirmando tu pago»; en Odoo «sin terminar», «Última respuesta: sin_registro». La cuenta de
  Tilopay guarda nuestra orden con **un prefijo de la cuenta y un guion delante** («PFC032337-S02065-2c14921b») y la
  consulta exigía la orden exacta. En Baby Caleb (otra cuenta) no pasó.
- **Arreglo** (el mismo en Baby Caleb): la orden se reconoce con UN prefijo de letras y números delante; el retorno y el
  aviso la buscan también sin él; y si `consult` no la reconoce, se busca en los movimientos de la cuenta
  (`consultTransactions`). Revisión adversarial: nada grave; lo que encontró se corrigió en la «segunda vuelta».
- **En producción el 2026-12-01 ~03:20 UTC:** CI/CD #403 sobre `12f79033` (todo en verde, staging sano), PR #142 (squash
  `05d8b409`, mismo árbol), Desplegar #83 con `sha256:06a1b49b…d9d6f0`. Salud: `{"ok": true, "version": "12f7903304ae",
  "base_al_dia": true, "humo": "ok"}`. **S02065 se confirmó sola** en la siguiente vuelta de la tarea (tras abrir el
  enlace de retorno con su orden prefijada, que solo marca la señal).
- **Cómo se desplegó con el repositorio privado:** el dueño lo puso **público un rato** (el plan gratis ignora los
  secretos de los *environments*). Hay que volver a ponerlo privado.
- **Sigue:** (1) la **segunda vuelta** (`30a2ed29` en `claude/nifty-keller-k8rcmz`, sin CI ni PR): movimientos guardados
  un minuto y una sola descarga a la vez, el reloj de «Estado del pago» también los mira, y de esa lista no se toma un
  «rechazado»; (2) los pagos en línea **no generan la factura**: S02065 y S01780 quedan «por facturar» y el correo «al
  pagar» sale con la factura pagada. «Facturación automática» es decisión de la gerencia con la contadora (factura
  electrónica). Ver PRIORIDADES.

### 2026-11-29 (noche): Estable 5 y guía de Instagram rescatada (en `claude/ubicacion-dcasa`)

**Qué:** la gerencia pidió «crear la última copia más estable y que esté disponible» y dejar solo `main` y las `estable-*`.
- **Estable 5 registrada:** etiqueta `estable-5` en `56e4a0b1a0b0` (la puso la sesión orquestadora). `app_version` `56e4a0b1a0b0082b74336a4bd7aa438309976235` e `imagen_digest` `sha256:979a1599b5f177f0f47b8c7838e1b2dcea024bc016a655b287f4acb33a5a441b` comprobados contra los registros de Desplegar #81 y #82 (runs 46262676679 y 46265371973, ambos en verde). Está en `.github/versiones_estables.json`, en el botón `volver-a-estable.yml` y en `docs/VERSIONES_ESTABLES.md`; `probar_versiones_estables.py` pasa.
- **Sin ensayar:** el botón nunca la desplegó en staging. Con el repositorio privado en plan gratis el botón no puede usar los secretos del entorno (plan de pago o repositorio público un momento).
- **Guía rescatada:** `docs/INSTAGRAM_CON_CHROME.md` (de `claude/focused-galileo-j89010`, `c333b75`), marcada como del 2026-11-17 y no verificada después, con su fila en `docs/README.md`. Solo ese archivo.
- **Ramas:** quedarán `main`, las `estable-*` y `estable-2026-11-29`; nada se borró (lo hace la gerencia al confirmar la lista).

### 2026-11-29 (tarde): cierre de D'CASA, limpieza y documentación final (en `claude/ubicacion-dcasa`; el PR a `main` lleva solo documentos y configuración)

**Qué:** desarrollo de D'CASA **cerrado** por la gerencia («vamos a hacer la limpieza y la documentación final»; el repositorio ahora es **privado**). No hay más despliegues previstos.
- **El código de `main` sigue igual al desplegado:** `main` = `1ac632f1`; su árbol difiere del commit desplegado `56e4a0b1a0b0` solo en `docs/UBICACION.md` (+20 líneas). Producción: `56e4a0b1a0b0`.
- **Dependabot apagado:** se quitó `.github/dependabot.yml`; los PR de Dependabot abiertos los cierra la gerencia. Los comentarios de `ci.yml` y `up-media.yml` que lo mencionan quedan (no se tocaron los flujos).
- **Documentos al día:** esta bitácora, `PRIORIDADES.md` (desarrollo cerrado; pendientes: km sin corredores, Google en cuenta de pago y límite diario, `puente-wa`, pruebas en vivo de los canales),
  `superpowers/ESTADO.md` final, `README.md`, `DESPLIEGUE.md` y `OPERACION.md` (sin Dependabot) y **`REPLICAR.md`** (repositorio privado, clonado con submódulo y `--depth 1`, claves de Google con las
  cinco direcciones incluidas las `workers.dev`, reiniciar tras guardar secretos, punto de salida de los envíos y su medición, comprobar el submódulo y que no queden imágenes ni datos ajenos).
- **Prueba del clon:** clon nuevo con `--depth 1 --recurse-submodules --shallow-submodules`: 83 s, submódulo `vendor/odoo` en `ba91c87ae`, 37 módulos, rutas de la guía existen, pesa 3,7 GB (detalle en `REPLICAR.md §3`).
- **Repositorio privado con el plan gratis de GitHub:** ignora los secretos de los *environments*; corregir algo en producción pide plan de pago de GitHub o volver el repositorio público un momento (confirmar en la cuenta).
- **Ramas (propuesta, no se borró nada):** sobran `claude/ubicacion-dcasa-probada` (mía, por error), y `claude/ubicacion-dcasa` y `claude/great-pascal-aps0z5` una vez unido. Se quedan las `estable-*`. Respaldos de la base sin tocar.
- **Falta (pendientes anotados, sin dueño de código):** ver `PRIORIDADES.md`.

### 2026-11-29: ubicación exacta de entrega EN PRODUCCIÓN (`56e4a0b1a0b0`, PR #139)

**En producción desde el 2026-11-29 12:46 UTC:** `56e4a0b1a0b0` (PR #139, squash `1ac632f1`, CI/CD #400 sobre `56e4a0b`, Desplegar #81 y reinicio #82 con el digest `sha256:979a1599…a441b`). Salud:
`{"ok": true, "version": "56e4a0b1a0b0", "base_al_dia": true, "humo": "ok"}`. **Juan** a producción el mismo día (Desplegar Juan, `1ac632f1`). El mapa de Google **carga en producción** (comprobado con un navegador a 390 px después del reinicio #82).
- **Autorización:** el 2026-11-28 la persona responsable (que aprueba como Gerencia) dio el «sí» al diseño y a pasar a producción. Antes de producción, auditoría de claridad del formulario (UBICACION.md) y revisión adversarial independiente (3 cierres).
- **Lo que enseñó:** las claves de Google guardadas en el Worker **no las lee el contenedor hasta que se reinicia**: aunque el despliegue vino después de guardarlas, la página llegó sin clave; se arregló volviendo a desplegar la misma versión (Desplegar #82). Un fallo de `scripts/test.sh` por un `ERROR` en el log (una prueba que provoca un error a propósito debe silenciar su registro con `mute_logger`).
- **Incidente de seguridad (2026-11-28 21:06 UTC):** el sistema anti-abuso de GitHub (`spamurai`) suspendió la cuenta `dcasapty` y le puso contraseña aleatoria, a la misma hora de un PR unido desde la nube. Soporte #5073229 la reactivó; el registro de actividad **no muestra accesos ajenos** (la exportación no trae IP). Se cambió la contraseña, se activó la verificación en dos pasos y se reconectaron Claude, Cloudflare y Resend. Detalle en CONTEXTO_AGENTICO.
- **Falta:** el puente de WhatsApp por QR (`puente-wa`) **no se desplegó**: en producción ese canal no está configurado (faltan `PUENTE` y `WA_TOKEN`); cuando se configure, desplegar el puente. Probar en vivo con celular WhatsApp oficial, Instagram, Messenger y Telegram. El límite diario de las APIs de Google (500) sigue pendiente (Google no lo deja en la prueba gratis). Volver a medir los km sin corredores (fuera del encargo). El conocimiento de Juan (sus respuestas sobre entregas) no se reescribió.

### 2026-11-27: ubicación exacta de entrega traída de Baby Caleb (en `claude/ubicacion-dcasa`, SIN PR, SIN desplegar)

**Qué entró (solo en la rama):** el módulo `dcasa_ubicacion` y sus cambios asociados, adaptados: el cliente marca su casa en un mapa (checkout, «¡Gracias!», página del pedido, enlace por el chat), el envío sale del punto,
el comprobante lleva un QR para el chofer (`/entrega/…`, con «Ruta sin corredores»), avisos encendidos (pedir la ubicación al confirmar y «Sale hoy»), Juan y Brian con sus herramientas, el borde sin caché en `/u/` y `/entrega/`,
enlaces de WhatsApp `api.whatsapp.com/send`, política de privacidad y Guía. Diseño aprobado el 2026-11-26: [superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md](superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md);
plan: [superpowers/plans/2026-11-26-ubicacion-dcasa-plan.md](superpowers/plans/2026-11-26-ubicacion-dcasa-plan.md); detalle y contrato con Juan: [UBICACION.md](UBICACION.md); capturas: `docs/capturas/ubicacion/`.
- **Decisiones:** se guarda el punto exacto (cambia el issue #25; línea en la política de privacidad; la IA no recibe el punto, Google sí); «chofer», nada de moto; sin corredores (no se afirma que Waze/Google evitan peajes: cada chofer activa «Evitar peajes»);
  los dos avisos encendidos; al marcar la casa se elige sola la entrega a domicilio, «Retiro en tienda» sigue y no pide mapa ni saca QR.
- **No se trajo:** `dcasa_correo`, `docker/negocio.env`, dominios y todo `dcasa_envios` de Baby Caleb (punto de salida propio y límite de km; `dcasa_ubicacion` no los necesita).
- **Probado:** `scripts/test.sh` con todos los módulos y las etiquetas de §5.4 (con `websocket-client` instalado: si no, las pruebas con Chrome se saltan): **3.410 pruebas, 2 fallos, los dos de `website_dcasa` y los dos fallan igual en `main` con todos los módulos instalados
  (no son de esta rama):** `test_03_capturas_de_referencia` (portada a 390 px) y `test_el_texto_de_ayuda_no_se_corta_en_el_cajon` (buscador a 360 px; solo falla con todos los módulos instalados). Todas las pruebas de `dcasa_ubicacion` (incluidas las de navegador) pasan.
  `ruff check addons` limpio; `npm test` y `npm run typecheck` en `edge/` (321), `juan/` (2.091, 40 saltadas de origen) y `puente-wa/` (678); compra de ensayo local a 390 y 1280 px (marcar la casa → «Entrega a domicilio» elegida sola, «Retiro en tienda» sigue).
  Revisión adversarial independiente del cambio: 2 medias y 3 bajas; arregladas las 3 que valían (enlaces «Cómo llegar» de Google/Apple/Waze dejaban el punto en el texto; el checkout recalculaba el envío con un pago abierto; el QR del chofer ahora no puede tumbar una venta ni una factura).
  Quedan anotadas sin arreglar: el enlace corto de Google que no se pudo seguir queda tal cual en el texto (baja) y `GET /u/pedido/<id>` crea un enlace nuevo en cada visita, frenado solo por el tope por IP (baja).
- **No probado:** el mapa real de Google (las claves no existen aún), staging, producción.
- **Falta:** ver `PRIORIDADES.md` («Estado al 2026-11-27»): claves de Google (nunca por el chat; restricción con las cinco direcciones), el «sí» de Gerencia a las capturas, CI a staging (con «sí» explícito) y comprar en staging.
- **Lo que enseñó:** CONTEXTO_AGENTICO › «Lo que enseñó traer la ubicación desde Baby Caleb».

### 2026-11-23 (00:28 UTC): Rotación, Movimiento y Margen y rotación EN PRODUCCIÓN (`39ae8f26b178`, PR #131), con los cierres R9 de los pagos

**En producción desde el 2026-11-23 00:28 UTC:** `39ae8f26b178` (PR #131, squash `9e6b76df`, CI/CD de staging run 45078483833, **Desplegar a `production` run 45087461624**, digest `sha256:a86b76f9…e6338`).
Salud: `{"ok": true, "version": "39ae8f26b178", "base_al_dia": true, "humo": "ok"}`; la portada responde 200 y `/odoo` redirige al ingreso. Juan no cambió (no se desplegó).

- **Qué subió:** las tres pantallas de Inventario (Rotación, Movimiento, Margen y rotación), el atajo «Rotación» del Inicio, sus colores de modo oscuro, la Guía, las herramientas de Brian `rotacion_de_inventario` y `comparar_movimiento`,
  y los **cierres R9-1 a R9-5** de los permisos del pago en línea (Tilopay y Yappy siguen apagados). **Autorizaciones de la dueña ese día:** «pásalo a staging» (viendo las capturas), «si pasa staging, pásalo a producción» y, cuando se le
  preguntó aparte porque el paquete llevaba los R9, «sí, súbelo todo junto».
- **El camino fue tres CI, no uno:** el #386 (commit `0ef2ba4`) falló en `TestModoOscuroServidor.test_los_rellenos_propios_se_leen_de_noche` (las dos pantallas no tenían colores de noche: `dcasa_interfaz/static/src/oscuro/rotacion.dark.scss`);
  una corrida local de 814 pruebas halló además que la prueba del Inicio de Gerencia no conocía el atajo «Rotación». El segundo (45075867605, `e3a3cfe`) se **canceló a propósito** cuando llegó la revisión independiente; el tercero (45078483833, `39ae8f2`) pasó todo
  (Tests de Odoo 74 min) y desplegó a staging sano.
- **Revisión independiente (en paralelo al CI):** sin fuga de dinero; cuatro importantes arreglados y probados antes de subir (Excel con `{=...}`, búsqueda por producto al elegir categoría, nuevos y con pedido abierto fuera de los cuadros de margen, pruebas de las herramientas de Brian) y
  tres menores (año 0001, cruce con «año pasado», porcentaje bajo −100 %); pedidos y gráfica con la misma base que las unidades. Lo que quedó abierto: `dcasa_interfaz/models/reponer.py` tiene la misma debilidad de `{=...}` en su Excel.
- **Lo que enseñó:** CONTEXTO_AGENTICO › «Lo que enseñó «Margen y rotación» y su primer CI a staging» y «Lo que enseñó la revisión independiente de Rotación, Movimiento y Margen».
  Además: **antes de subir, comparar `git diff --stat origin/main HEAD`**: el paquete probado llevaba código que la dueña tenía esperando su «sí» (los R9) y por eso se le preguntó antes de unir.
- **Falta:** que la dueña abra las pantallas en producción y diga si algo se ve raro; las claves de Tilopay y Yappy en Cloudflare (nunca por el chat); lo que quedó de «lo que pidió el jefe»: las mediciones del Inicio (idea: «Lo más vendido» con su cambio y una tarjeta de «parado 90 días o más»).


### 2026-11-22 (tarde): «Movimiento» (comparar periodos) y un simulador de márgenes. En `claude/merge-rama-to-main-ty3koz`, SIN desplegar

La dueña pidió seguir con lo de ver los artículos de mayor y menor movimiento y rotación **por tiempos y comparando periodos**, para hacer campañas de publicidad y de redes más fácil. Detalle en [MOVIMIENTO.md](MOVIMIENTO.md):

- **Pantalla «Movimiento»** (`dcasa_marketing`: `models/movimiento.py`, `static/src/{js,xml,scss}/movimiento.*`, `controllers/movimiento.py`, `views/movimiento_views.xml`): se elige el periodo (7, 15, 30, 60, 90 días, este mes, el mes
  pasado o fechas) y contra qué se compara (el de justo antes, el mismo del año pasado o fechas). Muestra el resumen (unidades, pedidos y productos, ahora y antes; el dinero solo para Gerencia y administradores),
  una gráfica por día o semana y la lista con el estado de cada producto (subió, despertó, igual, bajó, se enfrió, quieto), lo vendido ahora y antes (unidades y pedidos), el cambio %, para cuántos días alcanza lo que hay,
  ancla, agotado y sin foto. «Crear campaña con los primeros 8» (Camila, en `dcasa_camila`), «Ver estos en Productos» y Excel. Entradas: Inventario › Movimiento, el botón «Comparar periodos» de Marketing y un enlace en Rotación.
  Brian: `comparar_movimiento`. Guía: `movimiento-productos`.
- **El modelo se llama `dcasa.movimiento_productos`**: `dcasa.movimiento` ya es el libro de puntos de Socios y chocó (la base no cargaba, `KeyError: 'partner_id'`). Ver CONTEXTO_AGENTICO.
- **Pruebas:** `TestMovimiento` 26 en verde (extremos exactos de los periodos, estados, cambio %, nota de crédito, pedidos, cobertura, listas y orden, resumen, gráfico, permisos, Excel), `TestMovimientoEnElNavegador` 3 en verde
  (390 y 1440 px con Chrome; Gerencia y el rol Marketing sin dinero) y el resto de `dcasa_marketing`, `dcasa_guia`, `dcasa_camila`, `dcasa_brian` y la lista blanca de RPC.
- **Simulador de márgenes** (un artefacto privado, no está en el repositorio): precio, costo, rebaja, programa de vendedores con código, pasarela de pago (Tilopay o Yappy, % que cobra) y comisión del empleado de la web, en cuatro
  pasos; la dueña lo encontró complicado y se simplificó a «¿nos conviene?». Los precios y porcentajes son de ejemplo. No cambia nada en el sistema.
- **«Margen y rotación» en Rotación** (solo Gerencia y administradores; parte del pedido del jefe: «los de mejor rotación o probar SKU que mejoren márgenes»): cuatro botones nuevos (estrellas, venden mucho/dejan poco,
  buen margen/se mueven poco, ni se mueven ni dejan margen) con cortes que son las **medianas de la propia tienda** (la pantalla dice los números), una etiqueta en cada fila y una columna en el Excel. Brian: `grupo=estrella|trafico|oportunidad|revisar`.
  Pruebas: `TestRotacionMargen` y `TestRotacionMargenEnElNavegador` (medianas con filas inventadas, el corte exacto, permisos, Excel, 390 y 1440 px).
- **Capturas y «sí» de la dueña a staging (2026-11-22):** vio las capturas de «Margen y rotación» y dijo «pásalo a staging». El CI #386 (commit `0ef2ba4`, `desplegar_en = staging`) salió en rojo en
  «Tests de Odoo»: `TestModoOscuroServidor.test_los_rellenos_propios_se_leen_de_noche` (Rotación y Movimiento no tenían colores de noche). Arreglo: `dcasa_interfaz/static/src/oscuro/rotacion.dark.scss`
  (con captura en modo oscuro) y, de la corrida local de 814 pruebas, la prueba del Inicio que no conocía el atajo «Rotación». Ver CONTEXTO_AGENTICO › «Lo que enseñó «Margen y rotación»».
- **Falta:** relanzar el CI a staging con el arreglo, verificar staging y avisarle; producción solo con su «sí» después de verlo en staging
  (`-u dcasa_marketing,dcasa_camila,dcasa_interfaz,dcasa_guia`).

### 2026-11-22: «Rotación» del inventario (pedido del jefe) y «Operación Sun Tzu». En `claude/merge-rama-to-main-ty3koz`, SIN subir y SIN desplegar

El jefe pidió (por la dueña) saber qué productos no rotan, en 30, 60, 90 días…, para rebajarlos y recuperar capital de trabajo, enfocarse en lo que mejor rota y en los
productos ancla, y mejorar las mediciones de Marketing y del Inicio. Detalle completo en [ROTACION.md](ROTACION.md):

- **Pantalla «Rotación»** (`dcasa_marketing`: `models/rotacion.py`, `static/src/{js,xml,scss}/rotacion.*`, `controllers/rotacion.py`, `views/rotacion_views.xml`): una barra por grupo de
  **días sin vender** (menos de 30, 30 a 59, 60 a 89, 90 a 179, 180 o más, nunca vendido, llegó hace poco, pedido abierto), los botones «30 / 60 / 90 / 180 días o más sin vender», la lista
  por producto (existencias, última venta, vendidas en 30·60·90 días, cuántos días alcanza, capital parado, precio y margen), **ancla** (los que juntos hacen el 80 % de las unidades de
  90 días), una **simulación de rebaja** (solo una cuenta: cuánto entra, cuánto queda sobre el costo y cuántos quedarían bajo el costo) y **Excel**. El capital es la valuación de «Valor
  del inventario». **El dinero es solo de Gerencia y administradores**; el rol Marketing ve unidades y días. Entradas: Inventario › Rotación, el botón de la pantalla Marketing y un
  acceso en el Inicio (`rotacion`). Brian: `rotacion_de_inventario`. Guía: `rotacion-inventario`.
- **Pruebas** (base nueva con el módulo, Python 3.12): `dcasa_marketing` 67 en verde (27 de Rotación, 3 de navegador a 390 y 1440 px con Chrome, y el resto de siempre); 10 mutaciones de
  Rotación (el dinero a todos, un corte movido, sin pedido abierto, un ajuste como llegada, el 80 % cambiado, el orden, el «bajo el costo», la nota de crédito, el tope de 100…): todas
  caen salvo una a propósito (la simulación tiene dos guardias para quien no ve dinero y se quitó una). `ruff check addons` limpio.
- **Falta, en este orden:** (1) las capturas antes/después con datos de prueba para la dueña (es una **pantalla nueva = cambio de diseño**: su «sí» antes de producción, LEEME §2); (2) lo que
  conteste sobre los cortes (30, 60, 90, 180), el «llegó hace poco» (30 días; los pedidos tardan 3 a 4 meses) y qué hacer con lo parado; (3) CI → staging → producción. No hace falta `-u` de
  otros módulos; sí `-u dcasa_marketing,dcasa_interfaz,dcasa_guia` (vista y acción nuevas, atajo del Inicio y entrada de la Guía).
- **«Operación Sun Tzu»** (estrategia contra el competidor, con el plan «Caballo de Troya» por diseñar): es un documento **privado en Claude Docs, no en el repositorio** (es público y habla de la
  competencia de la empresa). Quien lo retome lo pide a la dueña.
- **Lunes (pendiente de la dueña):** poner las claves de Tilopay y de Yappy Comercial en Cloudflare (**nunca por el chat**), y los cierres R9 a producción (siguen esperando su «sí»).
- **Entorno local:** el `.venv` no existía y el sistema no trae `babel`. Receta que funcionó: `python3.12 -m venv`, `pip install psycopg2-binary` y los requisitos de Odoo **sin** `psycopg2` ni
  `python-ldap` (necesitan compilar), más `docker/requirements-dcasa.txt`, `ruff` y `websocket-client`; PostgreSQL con `pg_ctlcluster 16 main start`. Las pruebas de Chrome corren con el
  `google-chrome` de `/usr/bin`.

### 2026-11-21 (tercera ronda): Yappy directo, quinta vuelta (RV8b): R9-1 a R9-5 arreglados o documentados. En `local/rv7-arreglos` (sobre `f81d669`), SIN subir y SIN desplegar

El revisor RV8b atacó `492fe22`: los 12 hallazgos de la vuelta anterior quedaron cerrados, sin regresiones, **pero el cierre de R8-1 estaba incompleto** (dos puertas más). Detalle y
tabla en [YAPPY.md](YAPPY.md) §14; cada punto con su prueba y su mutación:

- **R9-1:** el `create` del pedido miraba `vals` y no `default_transaction_ids` del contexto (Odoo lo aplica después): la vendedora creaba un pedido con un cobro ajeno y Bodega
  lo veía pagado. Ahora se mira lo que el pedido trae **después de crear**. **R9-2:** crear a mano un recibo (`out_receipt`) con el cobro de otro SÍ se podía (la regla «quien no
  cobra no hace facturas sueltas» solo mira `out_invoice`) y luego `write(move_type='out_invoice')` lo volvía factura: ahora la misma comprobación posterior en `AccountMove.create`
  y una guardia sobre `move_type` (cambiar el tipo de un documento de cliente es de Caja o Gerencia; lo que toque una nota de crédito, de Gerencia). **`sale._create_invoices` crea con
  `sudo` y no se afecta** (la prueba «la vendedora sigue creando la factura de un pedido ya cobrado» sigue en verde). **R9-3:** `action_refund`, `action_capture` y `action_void`
  (core, corren con `sudo` tras mirar solo el ACL) se niegan a quien no cobra. **R9-4:** `resumen.cita` quita los caracteres de formato y de control (`Cf`, `Cc`). **R9-5:** los
  textos que prometían de más, corregidos (incluida la lección de CONTEXTO_AGENTICO que decía que «otras dos reglas» cerraban el `create` de la factura: solo se había probado con
  `out_invoice`).
- **Dos cosas nuevas que costaron corridas de CI** (anotadas en CONTEXTO_AGENTICO): `scripts/test.sh` cuenta como falla toda línea de registro ERROR/CRITICAL aunque Odoo diga «0
  failed» (las pruebas que provocan un error a propósito lo capturan con `assertLogs`), y el CI usa Python 3.12 (no 3.11 como esta máquina).
- **Pruebas** (base nueva con los 32 módulos, `-u` de los módulos tocados): `dcasa_base` 450, `website_dcasa` 499, `dcasa_pago_yappy` 425 (con Chrome), `dcasa_pago_tilopay` 347 y
  `dcasa_guia` 97: **0 rojas, 0 con error y 0 líneas ERROR/CRITICAL** (contadas con la misma expresión regular que `scripts/test.sh` y el CI) en Python 3.11. Las mismas 1,404 pruebas corridas
  también con Python 3.12 (el del CI; entorno propio armado con los requisitos de Odoo): 0 rojas, 0 con error, 0 líneas ERROR. `ruff check addons` limpio. 6 mutaciones de esta vuelta, todas caen. No hace falta `-u` de
  ningún módulo nuevo al desplegar (todo es Python; sin campos ni datos nuevos).

### 2026-11-20 (noche, segunda ronda): Yappy directo, cuarta vuelta (RV8): R8-1 a R8-7 arreglados o documentados. En `local/rv7-arreglos` (sobre `2e23d3a`), SIN subir y SIN desplegar

El revisor independiente RV8 atacó `2e23d3a` y dijo: staging apagado, sí; encender en prueba, sí; cobrar de verdad, todavía no. Sin ninguna regresión (ningún
flujo legítimo de ningún rol dio `AccessError`). Lo que encontró y se hizo (detalle y tabla en [YAPPY.md](YAPPY.md) §14), cada pieza con su prueba y rompiendo el
arreglo a propósito:

- **R8-1 (la importante):** R7-1 había cerrado la transacción pero no **la otra mitad de la misma relación**: la vendedora escribía `sale.order.transaction_ids` y
  `account.move.transaction_ids` y ligaba un cobro ajeno a un pedido (Bodega lo veía pagado y soltaba la mercancía), lo aplicaba a la factura de otro cliente o escondía
  un pago. Ahora `transaction_ids` se niega a quien no cobra en `write` de pedido y factura y en `create` de pedido (`dcasa_base/models/cobros.py`).
  **Incompleto:** el `create` del pedido miraba solo `vals` y el `create` de la factura se había dejado sin guardia con un argumento falso: la vuelta siguiente (RV8b,
  abajo) cerró las dos puertas que faltaban. **R8-2 y R8-6:** la transacción pasa de lista negra a **lista blanca vacía** (quien no cobra no escribe
  NADA ni crea; antes escribía `partner_id`, `landing_route` —un `javascript:` en el navegador de la clienta— y `state_message`; y el `create` solo se negaba por casualidad).
- **R8-3 (solo texto):** cuando el cobro suelto es de OTRO pedido del mismo cliente, el pendiente de Caja dice las dos salidas («confirma ESTE pedido a mano y registra su pago»)
  y a la clienta ya no se le dice «tu pedido ya figuraba como pagado» si no se sabe. **Se valoró comparar el monto y no se hizo** (no distingue un cobro parcial de este pedido
  de un anticipo de otro; YAPPY.md §14). **R8-4:** en el pendiente de 15 minutos, lo que escribió la clienta (nombre, celular, valores personalizados de producto) va entre
  comillas y recortado a 60 caracteres. **R8-5:** aceptable, sin cambio. **R8-7:** textos que prometían de más corregidos (YAPPY.md §3.4 y §14, PERMISOS.md y un texto del pendiente
  con «esta frase» sin ninguna); la trampa de las pruebas de permisos (bajar la caché) está en CONTEXTO_AGENTICO, con un matiz: `assertRaises(AccessError)` de Odoo ya la limpia sola.
- **Pruebas** (base nueva con los 32 módulos, `-u` de los módulos tocados): `dcasa_base` 439, `website_dcasa` 499, `dcasa_pago_yappy` 410 (con las de Chrome), `dcasa_pago_tilopay`
  347, `dcasa_guia` 97 y `dcasa_comision_web` 621 (sin tocarlo) = **1,867, 0 rojas, 0 con error**; `ruff check addons` limpio. 9 mutaciones de esta vuelta, todas caen (y la
  décima, «la regla también contra `sudo`», tumba 35 pruebas de la tienda y del aviso). No hace falta `-u` de ningún módulo nuevo al desplegar.
- **Falta:** otra revisión independiente de estos arreglos, unirlo a la rama de trabajo, y lo de siempre antes de cobrar de verdad (compra de ensayo, respuestas de Yappy,
  política de privacidad, conciliación diaria, decisión R7-7).

### 2026-11-20 (noche): Yappy directo, tercera vuelta (RV7): los hallazgos R7-1 a R7-10 arreglados o documentados. En `local/rv7-arreglos` (sobre `a3bffac`), SIN subir y SIN desplegar

El segundo revisor independiente (RV7, sobre `9154bb2`) dijo: staging apagado, sí; encender en prueba, sí; cobrar de verdad, todavía no. Esto es lo que
se arregló (detalle y tabla en [YAPPY.md](YAPPY.md) §14), cada pieza de dinero o permisos con su prueba **y rompiendo el arreglo a propósito** (la prueba
cae):

- **R7-1 (dinero):** la vendedora (por Facturación) ya no puede escribir el estado, el monto, el entorno, el proveedor, el cobro, los pedidos y facturas
  ligados ni ningún `dcasa_*` de una `payment.transaction`; antes un `write(state='done')` dejaba un pedido pagado sin dinero. Vive en
  `dcasa_base/models/cobros.py` (módulo que ya está en el despliegue, sin dependencias nuevas; sirve a cualquier proveedor); lo del sistema corre con
  `sudo` y no cambia. **R7-2:** gancho `_dcasa_apartado_en_pausa`: el barrido nocturno salta el pedido con un cobro de Yappy abierto **sin borrarle la
  fecha**. **R7-3:** el texto que manda quien llama al aviso ya no llega a la transacción ni al pendiente de Caja (frase fija; el pendiente dice «no se
  pudo aceptar ningún aviso… Mira Yappy Comercial»). **R7-5:** un cobro suelto de Caja en el diario Yappy cuenta como dinero de otra vía (por cliente:
  regla gruesa, falla hacia la revisión). **R7-6:** el botón de Caja exige que Yappy haya recibido la orden (pendiente o con su identificador). **R7-8:**
  la guarda `beforeunload` se quita al cambiar a otro método.
- **Solo documentado:** R7-4 («Administra la nómina» entra por contabilidad: puede confirmar y leer el celular; no se cambió el permiso; YAPPY.md, la
  Guía y PERMISOS.md), R7-9 (qué dominio firma Yappy: supuesto a comprobar en la compra de ensayo, YAPPY.md §8 fila 17; no se aflojó la verificación) y R7-10
  (los textos que no decían lo que pasaba).
- **No se construyó (decisión de la dueña): R7-7**, el rastro del botón de Caja (aviso a Gerencia, filtro «confirmados a mano», motivo, y orden y monto
  en el cuadro de confirmar, que sería un cambio visual): YAPPY.md §14.
- **Pruebas** (base nueva con los 32 módulos, `-u` de los módulos tocados): las 126 de los hallazgos y las que las rodean, en verde; corrida completa de
  `dcasa_base`, `website_dcasa`, `dcasa_pago_tilopay`, `dcasa_pago_yappy`, `dcasa_guia` y `dcasa_comision_web` (1,835 en la primera pasada; las 2 rojas
  eran guardias de `dcasa_base` —la lista blanca de métodos públicos y la búsqueda de `sudo()` sobre pagos— que se arreglaron y se repitieron en verde);
  `ruff check addons` limpio. Mutaciones: 10, todas caen (a propósito). No se tocó `edge/`. **No hace falta `-u` de ningún módulo nuevo** al desplegar
  (`dcasa_base` ya estaba; no hay campos ni datos nuevos; el texto de ayuda de dos campos de Yappy se refresca con `-u dcasa_pago_yappy`).
- **Falta:** una revisión independiente de estos arreglos (la pide la jefa del proyecto), unirlo a la rama de trabajo, y todo lo de siempre antes de cobrar de
  verdad (compra de ensayo, respuestas de Yappy, política de privacidad, conciliación diaria, la decisión de R7-7).

### 2026-11-21 (02:24 UTC): la rama de trabajo unida está EN PRODUCCIÓN (`f81d669d4ca4`, PR #130, Desplegar #78), con Tilopay y Yappy apagados y la comisión web sin versión de reglas

- **Camino (receta de DESPLIEGUE.md):** CI/CD #381 y #382 salieron rojos por dos cosas que no eran del código de negocio y se corrigieron:
  una prueba de fecha de liquidación (un `dict` recortado con `[:10]` da `TypeError` en Python 3.11 —esta máquina— y `KeyError` en
  3.12 —CI e imagen—) y tres pruebas de avisos rechazados de Yappy que provocan a propósito una línea `ERROR` (el CI cuenta como falla
  toda línea `ERROR`/`CRITICAL`, aunque Odoo diga «0 failed»; ahora se capturan con `assertLogs`). **CI/CD #383 sobre `f81d669d4ca4`**:
  7,234 pruebas, 0 fallas, 0 líneas ERROR; borde, Juan, puente, integración, simulacro de restauración e imagen en verde; **staging sano**
  (`version` `f81d669d4ca4`, `base_al_dia` true, 600 s de vigilancia). Se trajo `main` con `merge -s ours` (mismo árbol `9fb0e975bb0b`).
- **PR #130** (squash `d3349ed1`, comprobado: el árbol de `main` = el del commit probado). El primer intento de unirlo lo bloqueó el
  clasificador de permisos hasta que la dueña dijo «sí» (unir y desplegar ahora). **Desplegar #78** a `production` desde `main`:
  `app_version` `f81d669d4ca4229d03fecda204deb5f843ce0fd2`, `imagen_digest` `sha256:706e79546da200b9cf7be5a2772724de4d0a8ae91abb00046d4e9afe75e5d7f3`,
  `respaldo_previo` true; terminó **success** a las 02:24 UTC; `https://dcasapty.com/dcasa/salud` con `version` `f81d669d4ca4`, `base_al_dia`
  true, `humo` ok; `/`, `/shop` y `/contactus` en 200. **No se desplegó Juan** (`juan/` y `puente-wa/` no cambiaron). Se canceló el CI que
  abrió el PR (corre aunque el título diga `[skip ci]`).
- **Qué quedó en producción:** «Forma de pago» en facturas y Exportar para Gerencia, ventas por día, segundos del carrusel configurables,
  Andrés ampliado en escritorio, el rediseño de la pasarela y el lote «legibilidad» (aprobados por la dueña: «Me gustó todo el trabajo»),
  retoques de la web, Tilopay y Yappy directo **instalados y apagados**, la comisión web **sin versión de reglas** (solo mide) y los candados
  de permisos del pago en línea de RV7 y RV8.
- **Revisiones independientes de este tramo:** RV7 y RV8 (Yappy) y RV8b encontraron huecos en los permisos del pago en línea; RV7/RV8 se
  cerraron antes de subir. **RV8b encontró dos puertas más (R9-1 y R9-2)**, ya arregladas en `local/rv7-arreglos` (`cdd25e11`) y en revisión
  RV8c; **no están en producción**. Con los pagos apagados no se explotan, pero **hay que cerrarlas antes de encender cualquier pago**.
- **Sigue:** unir R9 (si RV8c lo aprueba) → CI → staging → producción; luego lo que depende de otros (claves de Tilopay y Yappy en Cloudflare,
  programa de pruebas de Yappy, privacidad, cifras de la comisión web, contadora). La tabla «Historial de despliegues» de CONTEXTO_AGENTICO
  se quedó en Desplegar 15: el historial real vive en esta bitácora.

### 2026-11-20 (tarde): la rama de trabajo unida con todo lo pendiente (`960bf34`), el informe de ChatGPT contrastado con el código, y un audio y un video de 38 minutos para los jefes. SIN subir a producción (sigue `d2ba8caf`)

- **Rama unida y subida a `claude/merge-rama-to-main-ty3koz` (`960bf34`, igual que `origin`; subirla no despliega nada):** «Forma de pago» en facturas,
  ventas por día, retoques de la web, Tilopay (apagado), la comisión web (5 rondas de revisión; última unión `eaf2b33`, sin versión de reglas), el
  rediseño visual de la pasarela, el lote «legibilidad» y **Yappy directo (`4e84bef`, apagado) ya unido**. La dueña vio las capturas antes/después y dijo
  «Me gustó todo el trabajo» (vale como «sí» para la pasarela rediseñada, la legibilidad con el relleno del botón de WhatsApp, ventas por día,
  facturas, Andrés ampliado y las pantallas de comisión) y **eligió el botón gris `dark` de Yappy**; la portada (hero) queda exactamente como hoy.
- **Pruebas:** Workers en verde (borde 319, Juan 1,924 con 40 omitidas, puente-wa 667). La batería completa de Odoo sobre `960bf34` (32 módulos, base
  nueva) y la segunda revisión independiente de Yappy (RV7) estaban en curso al escribir esto: ver la línea «Resultado» de abajo.
- **El informe de ChatGPT** (la auditoría que la dueña hizo preguntándole a Brian): se leyó la conversación entera y se comparó con el código y con lo que
  Brian contestó. Lo aclarado, con el archivo donde vive cada cosa, está en [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) («Lo que enseñó contrastar el
  informe de ChatGPT con el código»). **Sigue abierto, para comprobar con el sistema en vivo:** si el interruptor del CRM automático está encendido y
  cuántas cotizaciones no están vinculadas a su oportunidad (de ahí las «cero ganadas»), 111 frente a 93 cotizaciones, el margen de octubre (34.3 % o
  35.9 %) y si los $44.96 de IA ya están dentro de los $111.93.
- **Para los jefes, sin PDF:** un tablero (Artifact «Data», privado) con las cifras claras, y **un audio y un video de 38 minutos** que narran el informe
  completo y resumen cada cuadro (63 diapositivas con la marca), hechos con una **voz local gratis**. La voz profesional (Emma, ElevenLabs, la de la
  marca) costaría ≈ US$7.30 en total: **descartada el 2026-11-23, la dueña ya envió el video a los jefes con la voz gratuita**. Cómo se hizo y qué trampas tuvo, en CONTEXTO_AGENTICO. Los archivos y el guion
  llevan cifras de la empresa: **no** van al repositorio (es público).
- **Falta, en este orden:** el resultado de la batería y de RV7 (arreglar lo que salga) → subir por la receta (§3): staging con todo apagado, verificar,
  producción (Tilopay y Yappy apagados, comisión web **sin** versión de reglas, `-u dcasa_base,dcasa_comision_web,website_dcasa,dcasa_guia` y los módulos
  de pago). Lo que depende de otros: las claves de Tilopay y Yappy en Cloudflare (**nunca por el chat**), el programa de pruebas de Yappy y la compra de
  ensayo, la política de privacidad (Google/Yappy), las cifras de la comisión web y el tratamiento contable (la voz profesional se descartó el 2026-11-23).
- **Resultado de la batería y de RV7:** (se anota abajo al terminar).

### 2026-11-20 (Yappy directo, segunda revisión independiente RV6): sus hallazgos H1–H10 arreglados o documentados, más cuatro retoques que salieron de probar el botón real. En `local/yappy-fix` (sobre `local/yappy`), SIN unir a la rama de trabajo y SIN desplegar

El revisor independiente atacó `96bbd48` y dijo: unir y subir a staging apagado, sí; encender en prueba, sí con una condición (H1); cobrar de verdad, no
todavía (H2, H3, H5, H6). Todo eso está hecho (detalle y tabla en [YAPPY.md](YAPPY.md) §14), y se sumó lo que salió de probar el componente
**real** de Yappy en Chrome (rama `local/yappy`, ya unida aquí). Cada arreglo con su prueba, y **cada prueba se comprobó rompiendo el arreglo a
propósito** (mutaciones en `scratchpad`).

- **Dinero (H2, H3):** nunca un segundo cobro. Un aviso `E` sobre un pedido que ya tiene dinero por otra vía (cobro a mano de Caja, otro cobro en
  línea) o que está **cancelado** va a revisión humana, con su alerta y un mensaje honesto a la clienta (no «Confirmamos tu pedido»). El
  pendiente «sin aviso» se cierra solo cuando llega el aviso. **Política única para Caja:** abrir Yappy Comercial y, si el dinero entró,
  pulsar **«Confirmar que el dinero entró»** en «Pagos con Yappy» (mismo camino que el aviso, un solo cobro, queda quién y cuándo); **no** registrar el
  cobro a mano. El pendiente, la Guía y YAPPY.md §3.4 dicen lo mismo. El apartado que vence por la noche **salta** (no anula) un pedido con un cobro de
  Yappy abierto de menos de 15 minutos, y **su fecha de vencimiento ya no se borra** (la tercera vuelta, RV7, R7-2: antes sí se borraba).
- **Privacidad (H5):** el celular de Yappy, el id de Yappy y la huella son de Caja y superiores **a nivel de campo**; la nota del pedido ya no lleva
  el celular de Yappy. **H4:** la lista exacta de dominios que carga el botón y un borrador de párrafo **sin aplicar** están en YAPPY.md §16 para que la
  dueña decida; el texto legal no se tocó.
- **Aviso (H6) y staging (H1):** el dominio del aviso se normaliza (`http://`, mayúsculas, `:443`, barras) sin dejar pasar uno ajeno (batería de
  813,375 candidatos: 503 aceptados, 0 ajenos); un aviso rechazado deja en el registro el dominio que llegó y el declarado, y el pendiente ya no dice
  «Yappy no avisó» si sí avisó. `YAPPY_URL_BASE` (staging la fija en `edge/wrangler.jsonc` con `https://dcasa-staging.dcasapty.workers.dev`; Odoo la
  ignora en producción) hace que el aviso llegue a staging: **comprobar con el `curl` de YAPPY.md §7 B** y ver si Yappy acepta esa `ipnUrl`.
- **Topes y botón (H7, H8):** el tope de 5 cobros por pedido es estricto en paralelo; Enter mantenida y varios clics no abren más cobros; pruebas que
  matan las dos mutaciones que sobrevivían (`eventSuccess` a otra página y el host de producción roto en el JavaScript).
- **Retoques del botón real:** el gris `dark` se mantiene oscuro con el ratón encima (contraste 6.48:1 y 5.41:1 al pulsar, antes 2.44:1); en «revisión»
  la pantalla de estado no ofrece «Intentar de nuevo»; con un cobro pendiente de menos de 5 minutos de la propia sesión, `/shop/cart` y `/shop/payment`
  mandan a `/payment/status`; aviso del navegador (`beforeunload`) solo mientras hay un intento vivo.
- **Pruebas (conteos exactos, base nueva con los 32 módulos, `scripts/test.sh`):** 1,730 pruebas (Odoo cuenta subpruebas): `dcasa_pago_yappy` 339,
  `website_dcasa` 496, `dcasa_pago_tilopay` 347, `dcasa_contabilidad` 187, `dcasa_guia` 97, `dcasa_base` 389, `dcasa_comision_web` 379; 0 rojas y 2
  errores de Chrome que pasaron al repetirlas solas (`website_dcasa test_pago_celular`, intermitente con y sin Yappy, y la de «atrás» de Yappy, que
  ahora aguanta el instante en que la página cambia: las 23 de navegador de Yappy en verde). Las de concurrencia real (opt-in): 4 de 4. Borde: **319**
  (317 + 2) y `typecheck` limpios; `ruff check addons` limpio.
- **Falta (no es de código):** compra de ensayo contra el Yappy real y las respuestas por escrito de §15; que la dueña decida la política de privacidad
  (§16); su «sí» a las capturas (cambio visual); conciliar a diario desde el primer cobro y la comisión (contadora); revisar a Juan (§11).

### 2026-11-20 (Yappy directo): el Botón de Pago de Yappy Comercial en la tienda, y «qué compró cada persona». En su propia rama (`local/yappy`), SIN unir a la rama de trabajo y SIN desplegar: espera el «sí» de la dueña a las capturas

**Nada de esto está en producción ni en la rama de trabajo.** Es un módulo nuevo, `dcasa_pago_yappy` (ver [YAPPY.md](YAPPY.md)), hermano
de Tilopay, que cobra con el **Botón de Pago de Yappy Comercial** sin sacar a la clienta de la tienda. Trae un cambio visual (la fila
«Yappy» del pago con su campo de celular y el botón de Yappy, y el bloque «Qué compró» en el pedido), así que por la regla del
2026-11-20 se hicieron capturas antes/después (computadora 1440×900 y celular 390, datos inventados, el botón de Yappy es un
**sustituto** con su aspecto documentado) y **no se une ni se despliega hasta su «sí»**.

- **Qué hace:** la clienta escribe su número de Yappy, toca el botón y aprueba en su app. **Solo el aviso firmado de Yappy** (HMAC-SHA256
  en tiempo constante, y el dominio nuestro comprobado **antes** del hash) paga el pedido; lo que diga el navegador no decide nada. Cada caso
  raro (aviso repetido, `R` tras `E`, pago a un cobro ya cancelado, pedido que cambió de total, entorno distinto) termina en un estado
  explicado y, si entró dinero que no cuadra, en **revisión humana** (nunca se paga solo). Si el aviso no llega, a los 15 minutos
  queda un pendiente para Caja (Yappy no tiene consulta de estado).
- **Nace apagado y sin publicar;** las claves solo en Cloudflare (`YAPPY_ID_COMERCIO` y `YAPPY_CLAVE_SECRETA` secretos; `YAPPY_DOMINIO` y
  `YAPPY_ENTORNO` normales; staging fijado en `prueba`). Cuando se ofrece, **reemplaza al «Yappy» manual** de siempre (la tienda lista
  métodos, no proveedores: método propio `yappy_directo`, también llamado «Yappy»), y el cobro cae en el mismo diario «Yappy».
- **Lo que pidió la dueña, «que el equipo vea con claridad qué compró cada persona»:** un bloque «Pago, entrega y origen» arriba de las
  líneas del pedido; una pantalla «Pagos con Yappy» con la tabla de lo que compró (producto y modelo, cantidad, precio, descuento); una
  nota interna en el pedido al entrar el pago; y un pendiente para Caja con el mismo detalle si el aviso no llega. La orden de Yappy empieza
  con el número del pedido, así que el reporte de Yappy Comercial lleva directo al pedido. Sin canal nuevo ni datos del cliente fuera de Odoo.
- **Pruebas (conteos exactos, `scripts/test.sh` en base nueva):** `dcasa_pago_yappy` **208 pruebas, 0 rojas**, con todos los módulos
  instalados (205 corren siempre; 3 de concurrencia real son opt-in con `DCASA_PRUEBA_CONCURRENCIA=1` y, con la variable, pasan);
  `website_dcasa` 382, `dcasa_pago_tilopay` 241, `dcasa_contabilidad` 145 (en verde; 3 de `website_dcasa` piden `dcasa_tienda_borde`
  y pasan con todos los módulos), `dcasa_guia` 81 y `dcasa_base:TestPermisosVendedora` 9 en verde; borde **317** (299 + 18 nuevas) y
  `typecheck` limpios; `ruff check addons` limpio. Las pruebas encontraron dos cosas reales: el menú de «Pagos con Yappy» lo veía la
  vendedora (lo atrapó una guardia de `dcasa_base`) y el controlador del aviso se tragaba el error de concurrencia de PostgreSQL
  (daba 500 en vez de dejar que Odoo repita la petición).
- **Lo que decidí yo (y va en el informe):** método propio `yappy_directo` y retirar al manual en vez de dos filas «Yappy»; reutilizar el
  diario «Yappy» que ya existía; bloqueo de espera (no `SKIP LOCKED`) para no perder un aviso; guardar la orden de Yappy y confirmarla antes
  de llamar a Yappy; 403 sin motivo para un aviso que no cuadra y 500 para un fallo nuestro; aceptar 16 maneras de escribir nuestro
  dominio (Yappy no documenta cómo lo devuelve) en vez de «sin https ni www ni barra»; los ayudantes de Tilopay copiados, no compartidos.
- **Trampa nueva, importante:** `--test-tags /dcasa_pago_yappy` **no corre ninguna prueba** (la expresión regular de Odoo toma «py» por un
  archivo). `scripts/test.sh` ya lo corrige; mirar siempre el conteo de pruebas (CONTEXTO_AGENTICO).
- **Falta:** el «sí» de la dueña a las capturas; la revisión independiente (es dinero); el acceso al programa de pruebas de Yappy
  (`botondepagoyappy@bgeneral.com`) y las preguntas de [YAPPY.md](YAPPY.md) §8; una compra de ensayo; conciliar a diario contra Yappy Comercial;
  la contadora decide la comisión de Yappy (no está modelada); revisar a Juan al encender (YAPPY.md §11, no se tocó).

### Entradas anteriores (una línea cada una; el texto completo en [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md))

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
