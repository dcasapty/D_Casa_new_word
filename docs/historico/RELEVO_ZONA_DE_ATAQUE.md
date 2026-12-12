# Relevo: cómo otro Claude continúa la Zona de Ataque

> **Archivado el 2026-12-11.** Relevo escrito el 2026-12-07 para que otra sesión siguiera la Zona de Ataque. Ese trabajo se hizo: la Zona está en producción desde el 2026-12-07 y sigue creciendo. Lo vigente: [ZONA_DE_ATAQUE.md](../ZONA_DE_ATAQUE.md) y [PRIORIDADES.md](../PRIORIDADES.md). Se conserva tal cual, como registro; no se edita.

Escrito el 2026-12-07 porque a la dueña se le acaba el límite de uso. Sirve para que **otra sesión de Claude** (otra
cuenta, otro día) siga el trabajo **sin preguntarle nada de lo ya decidido**, y para que quien retome después sepa qué
hizo esa sesión.

## Pégale esto al otro Claude

> Estás continuando la **Zona de Ataque** de D'CASA Panamá (Odoo 19 + Cloudflare). Trabaja en la rama
> `claude/merge-rama-to-main-ty3koz` del repo `dcasapty/D_Casa_new_word` (haz `git fetch` y `git checkout` de esa rama;
> no abras otra). Lee en este orden: `CLAUDE.md`, `docs/RELEVO_ZONA_DE_ATAQUE.md` (este archivo), el final de
> `docs/ZONA_DE_ATAQUE.md` («Estado al pausar»), `docs/LEEME_PRIMERO.md` y `docs/PRIORIDADES.md`. Sigue la lista de
> «Lo que falta» **en ese orden**. Antes de dar algo por hecho, corre sus pruebas. **No despliegues a producción ni a
> staging y no abras el PR como «listo»: solo con el «sí» explícito de la dueña.** Al terminar cada bloque haz commit y
> push a esa misma rama y agrega una línea en «Avance del relevo» al final de este archivo (qué hiciste, qué pasó con las
> pruebas, qué quedó). Responde a la dueña corto, en español sencillo, tuteo.

## Reglas que no se negocian

- `vendor/odoo` no se toca nunca; todo se hereda desde `addons/`. Reglas de marca y de Socios/vendedores en `CLAUDE.md`.
- Nada a producción sin el «sí» de la dueña. Cada cambio de diseño se le muestra con capturas antes/después y espera su «sí».
- A la dueña se le pregunta **en el chat** (opción múltiple, siempre con «No entendí»), no en un artefacto.
- **Una sola cosa sale de lo decidido por ella:** los 30 días de la atribución (ver «Pregunta abierta»). Todo lo demás
  que decidió está en `docs/ZONA_DE_ATAQUE.md`, «Lo que decidió la dueña». No lo reabras.
- Lo que te dé miedo de dinero o de privacidad, se cierra antes que cualquier pantalla bonita.

## Cómo se trabaja y se prueba (ya funciona así)

- PostgreSQL: `service postgresql start`. Bases de prueba con nombre propio y puerto propio por corrida:
  `PYTHON=.venv/bin/python DB_NAME=za_x HTTP_PORT=81xx LOG=/tmp/za_x.log scripts/test.sh dcasa_zona_ataque,dcasa_base`
  (con `TEST_TAGS=/dcasa_zona_ataque,/dcasa_base:TestSuperficieRpc` para acotar). Una base ya instalada se actualiza con
  `odoo-bin -d <base> -u <módulos> --test-enable --test-tags=... --stop-after-init`; **si cambió un campo de otro módulo
  (p. ej. `dcasa_conversaciones`), incluye ese módulo en `-u`**.
- `ruff check addons`; `cd juan && npm test && npm run typecheck` (igual en `edge/` y `puente-wa/`).
- Máquina de 4 CPU: **no corras más de 2–3 corridas de Odoo a la vez**. El CI se lanza con
  `gh api -X POST repos/dcasapty/D_Casa_new_word/actions/workflows/369704115/dispatches -f ref=claude/merge-rama-to-main-ty3koz -f 'inputs[desplegar_en]=ninguno'`
  (en este entorno solo sirve `gh api` REST; `gh pr`/`gh issue` y GraphQL están bloqueados). Los registros de un job:
  `gh api repos/dcasapty/D_Casa_new_word/actions/jobs/<id>/logs`.
- Hay un límite de uso de 5 horas por cuenta: si lanzas muchos agentes a la vez se acaba. Mejor pocos y en orden.

## Trampas ya aprendidas (no las repitas)

- `transaccion.confirmar()` hace un **COMMIT real** fuera de las pruebas y destruye los savepoints abiertos: **nunca**
  envuelvas un envío en `cr.savepoint()`. Las herramientas MCP que envían llevan `confirma=True`. Para probarlo hay
  simuladores (`commit_de_verdad()`, `PeticionReal`, `commit_de_verdad_del_http()`).
- `cr.savepoint()` vacía los cálculos pendientes del ORM; en Odoo eso puede dejar notas de seguimiento (p. ej. «Revisada»
  en facturas). No cuentes mensajes de seguimiento como «notas escritas» en una prueba.
- Los campos `readonly=True` **no** están protegidos en el servidor: el que importa lleva una guarda (la llave-objeto
  `CLAVE_MEDICION is ESCRIBIR_MEDICION` de `sale_order_medicion.py`) y una prueba que recorre todos los `dcasa_za_*`.
- Un agente de IA nunca cuenta como Caja ni como persona de la Zona (`_brian_es_agente()`); las llaves de agentes llevan
  alcance `brian` y una llave global se rechaza.
- Un tope o un error de la Zona **nunca** hace fallar una venta, un cobro ni una factura.

## Lo que está terminado y probado

Núcleo de casos y rol, cierre de venta, entradas y envíos, medición y pantalla de Resultados, pantalla de trabajo
(escritorio y celular), Juan en modo Zona (`juan/`: 2523 pruebas y typecheck en verde), herramientas MCP de la Zona,
pantalla de Agentes de IA rediseñada (misma familia visual), puente de WhatsApp sin tope de personas nuevas,
arreglos de medición (55/55 de sus clases), la prueba de Socios corregida.

## Lo que falta (en este orden)

El detalle de cada ítem está en los anexos `docs/zona_de_ataque_anexos/revision_dinero.md` (dinero) y
`docs/zona_de_ataque_anexos/textos_avisos.md` (textos de avisos, ⚠0–⚠11).

1. **Dinero (cierre de venta).** C1 la persona escribe `payment_state='paid'` en su factura y cobra sin pago real: guarda
   en `account.move.write` (`payment_state`, `amount_residual`, `payment_id`… solo con `env.su`), y el cierre exige pago
   REAL (`dcasa.za.atribucion._hay_pago_real(factura)` ya existe en medición; unifica en una sola función). A1 guardar
   `dcasa_za_caso_id` y `dcasa_za_cerrada_en` de `sale.order` y exigir que el cliente de la orden sea el del caso. A2 el
   cierre corre antes de la atribución (pago único = dos pagos). A3 el tope de descuento mide el precio NETO y las líneas
   negativas. M1 caso descartado que paga: vuelve al panel, sin comisión. M2 `cerrada_en` solo si salió la entrega. M3
   `invoice_user_id` al cerrar. M6 no tocar órdenes ajenas o ya pagadas. M8 Telegram después del commit. B1 respetar «no
   disponible». B2 quien valida un comprobante no es quien lo mandó. B5 combos y descuento. Factura doble por QR
   (`za_enviar_factura` dos veces). Textos ⚠5, ⚠6, ⚠7, ⚠9. Hay un `tests/test_dinero_cierre.py` empezado (puede estar
   a medias).
2. **Núcleo y permisos.** Doce arreglos de la primera revisión: freno de programados (A1), BAJA que alcanza otras fichas
   del mismo cliente (A3), tope de insistencias (A2), idempotencia (M1), reintento de «por enviar» (M3), «QR disponible»
   (M4), pausa de agentes por RPC (M6), compradores (M7), empleados/autor, `[CONFIRMAR`, textos ⚠2/⚠3/⚠4/⚠11; **no**
   implementar el «tope de mensajes por día con `pg_advisory_xact_lock`» (el doc lo decía, no existe: quita esa frase).
   Y de la revisión de permisos: A2 **texto libre por el QR** en la rama `motivo == 'factura'` de
   `_dcasa_iniciar_en_qr` (`dcasa_zona_ataque/models/conversacion.py`): texto fijo de plantilla o por
   `_za_revisar_texto`, respeta pausa/botón rojo, solo la vendedora de la entrega, la persona y Gerencia; M5 campos
   `dcasa_za_*` de `crm.lead`/`res.partner` (hay un mixin `protegidos.py`; faltan las entradas de su `create`/`write`/
   `default_get` en la lista blanca de `TestSuperficieRpc`, que hoy falla); M4 tope de minutos de `za_tomar` para agentes
   (hoy `atender(minutos=10080)` deja a Juan mudo 7 días); B8 el Resumen de Juan cuenta los mensajes ocultos de la Zona.
3. **Herramientas de agentes.** M7 `descartar_lead` y `registrar_resultado(perdida)` siempre «por confirmar» para
   agentes; B2 una llave global en un usuario agente abre toda la API (ya existe `dcasa_brian/models/apikeys.py`:
   revisarlo y completarlo); B5 `buscar_productos`/`ver_producto` fallan para el perfil Zona (solo la etiqueta de
   existencia, nunca cifras, y errores sin nombres de grupos). Alinear `reanudar_agentes` del MCP a solo Gerencia.
4. **Mensajes escritos por la IA** (decisión de la dueña del 2026-12-07: «no son plantillas sino razonamiento de la IA»):
   el lote de la mañana de la Zona y las propuestas regulares de Sofía a las vendedoras. Cada mensaje lo redacta Juan
   (`dcasa.juan.cliente.sugerir_versiones`, versión «medio», con el contexto del cliente); la plantilla queda de
   **respaldo** y marcada («Escrito por IA» / «Plantilla de respaldo»); nace con la plantilla y un cron corto la
   mejora; `za_lote_redactar` y `za_lote_editar` en la vista previa; el texto pasa por la guardia; el costo cuenta en el
   control de gasto de Juan. Con M4 (cliente propio no puede reclamar a un cliente con cotización abierta, compra
   reciente o chat de una vendedora) y ⚠10 (Telegram a la persona cuando Sofía arma la lista).
5. **Lado Odoo de la guardia de Juan.** `/odoo/revisar` (en `juan/`) ahora es estricto con la Zona. Odoo debe mandarle:
   `competidores` y `dominios_permitidos` (campos nuevos de `dcasa.juan.ajustes`, pantalla de Ajustes de Juan, JSON de
   configuración) y `datos_ok` (WhatsApp, teléfono y cuenta bancaria reales de D'CASA, calculados en
   `cliente_worker_revisar.py::_revisar_texto` para todos los que llaman). Prueba de que un mensaje normal de la Zona con
   el WhatsApp de la empresa y un precio de la cotización **no** se queda sin texto. En staging `URL_SITIO` es el host de
   staging: `dcasapty.com` solo pasa si está en `dominios_permitidos`.
6. **Visibilidad por RPC (revisión de permisos).** Código hecho en `addons/dcasa_zona_ataque/models/visibilidad_rpc.py`
   y `security/za_reglas.xml` (reglas de `dcasa.mensaje`, `dcasa.mensaje.parte`, `dcasa.primer.contacto`; el resumen del
   chat congelado, bus, presencia, equipo, `resumen_ia` y la nota del lead). **Falta correr completo** `/dcasa_zona_ataque`,
   `/dcasa_conversaciones` y `TestSuperficieRpc`; la prueba nueva del `init()` (chat con ocultos previos) nunca se
   ejecutó. Mide que la Bandeja de Conversaciones de las vendedoras siga igual de rápida.
7. **Pantalla «Puesta en marcha»** (`/odoo/zona-de-ataque-puesta-en-marcha`, API `za_puesta_en_marcha()`) y **rediseño de
   la bandeja de Caja** (comprobantes): hay avance y pruebas de navegador nuevas; faltan la corrida y las capturas.
8. **Cierre:** UNA corrida completa de todo (módulos `dcasa_zona_ataque`, `dcasa_brian`, `dcasa_conversaciones`,
   `dcasa_sofia`, `dcasa_base:TestSuperficieRpc`, más `/dcasa_contabilidad`, `/dcasa_abonos`, `/dcasa_socios` por la guarda
   de pagos; `npm test` en `juan/` y `puente-wa/`), CI nuevo con `desplegar_en=ninguno`, la documentación (esta, la
   bitácora de `LEEME_PRIMERO`, `PRIORIDADES`, `CONTEXTO_AGENTICO`, `PERMISOS`, `BRIAN`, `SEGUIMIENTO_QR`, `SOFIA`,
   `JUAN`, la Guía `guia.json` en palabras sencillas y las firmas de las herramientas del cuadro de `ZONA_DE_ATAQUE.md`),
   capturas de antes y después de lo nuevo (Agentes de IA, bandeja de Caja, Puesta en marcha) para que la dueña las vea, y
   el PR **en borrador** (revisa si hay plantilla de PR).

## Solo documentar o decidir con la dueña (no son código)

- B1 la vendedora de la entrega ve todo lo oculto de los dos chats (por diseño; conviene acotarlo al QR). B3 el agente de
  gerencia escribe en la Zona sin el candado de turno (la dueña dijo «déjalo como dije»). B4 la persona sin Gerencia no
  ve «Por confirmar» (hoy ninguna herramienta de agente es sensible). B6 el asistente de WhatsApp manual sigue abierto a las
  vendedoras para clientes que **no** son de la Zona. B7 cualquiera que abra `/z/<código>` queda atribuido 30 días. Estos
  se anotan en `CONTEXTO_AGENTICO.md`/`PERMISOS.md`.

## Pregunta abierta para la dueña

Los **30 días de la atribución**: hoy renueva el último mensaje de la Zona, lo conteste o no el cliente (como ella
decidió). La regla alternativa —solo renuevan los mensajes que el cliente contestó, para que nadie se quede con ventas
escribiéndole a todos cada 29 días— está programada y **apagada**: `SOLO_RENUEVA_LO_QUE_TUVO_RESPUESTA` en
`addons/dcasa_zona_ataque/models/atribucion_reglas.py`. No la enciendas sin su «sí».

## Lo que NUNCA se probó

WhatsApp real y el puente real: todo se probó con un Worker simulado. Los ejemplos de mensajes de Juan que se le
mostraron a la dueña eran ilustrativos, no salida real de un modelo (no hay llave de modelo en este entorno). La Zona
**ya no ofrece transferencias** (2026-12-09, «quitarla de todo»): no hace falta cargar la cuenta bancaria de la empresa
para la Zona. Para encender la Zona: puente con `LIMITE_FRIOS_DIA=0` desplegado y, después, `qr_primeros_por_dia=0`; Juan se despliega
**antes** que Odoo; la dueña llena sus ajustes (tope por hora, descuento máximo, comisión, minutos de vuelta a Juan) con la
pantalla «Puesta en marcha». Receta de producción (solo con su «sí»): PR con `[skip ci]` squash, Desplegar con
`imagen_digest` y `app_version`, `respaldo_previo=true`, revisar `/dcasa/salud`, y `git merge -s ours origin/main`.

## Avance del relevo (el otro Claude agrega aquí, una línea por bloque)

- 2026-12-07 · **Bloque 1, dinero**: C1 (el estado de pago no se escribe a mano; «Bloquear pago» de Odoo sí), A1
  (solo se marca una venta del cliente del caso), A3 (el tope de la Zona sobre el precio neto y las líneas negativas),
  M6 (una venta ya pagada de otra vendedora no se manda ni se cierra), B2 (quien mandó el comprobante no lo valida),
  factura sin doble envío en 10 minutos, textos ⚠6/⚠7/⚠9, B8 (el Resumen de Juan no cuenta lo escondido).
  `test_dinero_cierre`: 30 de 30 pasan.
- 2026-12-07 · **Bloques 2–5 (núcleo, permisos, agentes)**: casi todo ya estaba en el código; faltaba que las pruebas lo
  reflejaran. Arreglo nuevo de seguridad: **todo lo que escribe** (pago, factura, cotizar, cerrar, ráfaga…) exige que un
  agente de IA llegue por el MCP; leer sigue permitido aunque los agentes estén en pausa (prueba nueva en
  `test_cierre_pagos`). Sofía puede proponer seguir por el QR; una venta creada por un proceso del servidor no cuenta
  como «de otra vendedora». Lista blanca RPC al día (17 entradas nuevas de la Zona). Corrida completa de
  `/dcasa_zona_ataque` antes de estos arreglos: 1183 pruebas, 26 con falla; tras arreglarlas, las 199 de las clases
  afectadas: 3 fallas (pruebas mal planteadas), corregidas y vueltas a correr: 0 fallas; `TestSuperficieRpc`: 0
  fallas de 5. `juan/`: 2523 pasan (40 saltadas), typecheck bien; `puente-wa/`: 774 pasan. **Pendiente**: bloques 6–8
  (visibilidad completa por RPC, Puesta en marcha y bandeja de Caja con capturas, la corrida completa única, CI, PR en
  borrador).
- 2026-12-07 · **Bloques 6–8 (visibilidad, puesta en marcha, cierre)**: visibilidad por RPC con las pruebas al día (los
  mensajes ocultos se reconocen por su ficha; la vendedora del envío ve todo el chat, B1). Capturas antes/después de la
  bandeja de Caja, el comprobante y los agentes, y de la Puesta en marcha (computadora, celular y noche) en
  `docs/capturas/zona_de_ataque/` (15 imágenes). **Corrida completa única** (todos los módulos instalados; pruebas de
  Zona, Brian, conversaciones, Sofía, contabilidad, abonos, socios y `TestSuperficieRpc`): **4428 pruebas, 2 fallas y 1
  error**, las tres en pruebas que no seguían lo ya decidido (la pausa de agentes deja leer; un agente manda la ráfaga
  por el MCP; un valor rechazado en Ajustes quedaba en memoria). Corregidas y vueltas a correr sus tres clases: 0
  fallas (18 + 21 pruebas). CI nuevo con `desplegar_en=ninguno`: corrida 47795280935. PR en **borrador**. Nada se
  desplegó: producción y staging esperan el «sí» de la dueña tras ver las capturas.
- 2026-12-07 · **CI 47795280935** (todos los módulos, 9417 pruebas): 1 falla y 1 error. Arreglo real: el formulario de
  factura manda el estado de pago al guardar y el candado de C1 rechazaba la factura entera; ahora al **crear** esos
  campos se descartan (al escribir se siguen rechazando). Prueba nueva que fallaba antes y pasa después. La otra era
  una prueba que buscaba «4111» y lo encontró dentro del número de un mensaje (14111). Clases afectadas vueltas a
  correr: 34 pruebas, 0 fallas. CI nuevo lanzado con `desplegar_en=ninguno`.
- 2026-12-07 · **CI 47810522328**: **9418 pruebas, 0 fallas**; el paso se cayó solo porque `scripts/test.sh` también
  rechaza cualquier línea ERROR del registro, y tres pruebas que rompen algo a propósito (el PDF que no se arma, el
  cierre de una venta ajena, un error de base en la Puesta en marcha) la dejaban. Ahora esas pruebas la capturan con
  `assertLogs` (y de paso comprueban que se registra). Las 3 clases: 44 pruebas, 0 fallas, 0 líneas ERROR. CI nuevo
  lanzado con `desplegar_en=ninguno`.
- 2026-12-07 · **La dueña aprobó las capturas** y eligió (en el chat, opción múltiple) **«Tienda de prueba primero»**.
  Se canceló el CI sin despliegue 47827793822 y se lanzó la corrida 47828985646 con `desplegar_en=staging` (mismo
  commit `2a20552`; despliega solo si todas las pruebas pasan). **Producción sigue esperando otro «sí» suyo** después
  de que revise staging; el PR sigue en borrador.
- 2026-12-07 · **Staging arriba:** la corrida 47828985646 terminó en verde (todas las pruebas, incluidas las de Odoo;
  despliegue de Odoo y de Juan a staging exitosos). Comprobado a mano: `/`, `/web/login` y `/web/health` de
  `dcasa-staging.dcasapty.workers.dev` responden 200. **Falta:** que la dueña revise staging y dé su «sí» para producción.
