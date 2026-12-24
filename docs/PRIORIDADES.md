# Prioridades vigentes

Puesto al día el **2026-12-15, madrugada** (la entrega de la noche está en producción, `0e734716a5d2`, Estable 6; ver «Estado al 2026-12-15»). Antes, el **2026-12-13, madrugada** (la ronda 2 está en producción, `2aba0cc569cb`; ver «Estado al 2026-12-13»). Antes, el **2026-12-11, noche** (la entrega completa se audita y hoy no se despliega; en producción sigue la entrega grande `8a191d62d7ea`; ver «Estado al 2026-12-11 (noche)»). Antes, el **2026-12-10** (Reyes en producción; en la rama: el combo en la web y Andrés, las variantes en la lista de Productos, Juan pregunta primero la barriada y el envío aparte de la venta; ver «Estado al 2026-12-10»). Antes, el **2026-12-09, noche** (Reyes Magos: combo de la campaña por cama en la rama; ver «Estado al 2026-12-09»). Antes, el **2026-12-04** (ver «Estado al 2026-12-04»). Antes, el **2026-11-22** (Rotación; ver «Estado al 2026-11-22»). Antes, el **2026-11-20** (todo lo nuevo, Yappy directo incluido, está unido en la rama de trabajo, sin desplegar: ver «Estado al 2026-11-20»). Antes, el **2026-11-18** (**todo está en producción**: el Black Friday desde el 16 —Desplegar 77 y Juan 28—, la portada nueva desde el 17 —CI/CD 377, PR #127— y **la segunda entrega completa desde el 18** —CI/CD 380 y Desplegar Juan 29, squash `d2ba8caf`, PR #128—. Ya no queda nada esperando en la rama de trabajo). Es el orden en que se trabaja: cada sesión lo lee al empezar y lo pone al día al
terminar (ver [LEEME_PRIMERO.md](LEEME_PRIMERO.md)). Aquí va **un solo estado**, el de hoy; lo que pasó cada día está en
la bitácora de LEEME_PRIMERO (y lo más viejo en [historico/BITACORA_ANTERIOR.md](historico/BITACORA_ANTERIOR.md)).

Cada cosa nueva pasa por capturas a la dueña, pruebas, staging y, si toca dinero, permisos o Socios, revisión adversarial.
**Desde el 2026-11-13 la dueña no pide su visto bueno para pasar a producción** («Y no esperes mi aprobación para pasar
la producción. Apruébalo y punto.»); la revisión adversarial no se salta (reglas en LEEME_PRIMERO §2).
**Excepción desde el 2026-11-20: todo cambio de diseño se le muestra en capturas antes/después y espera su «sí»** («antes de cualquier cosa o
cambio en el diseño me gustaría verlo antes»; ver LEEME_PRIMERO §2).

## Estado al 2026-12-23 (noche): producción en `d915c4d59d60` (PR #186)

En producción: el arreglo de las facturas de proveedor, el de «Entregas pendientes» y el pago a choferes con cierre semanal
(apagado). Sigue, en este orden: (1) el dueño enciende «El chofer ve lo que se le paga» cuando quiera; (2) las dos facturas
de $15 a Alejandro y Carlos con su agente de Chrome; (3) sus tres reglas del pago (viaje fallido, envío gratis, día de corte
y de pago); (4) una venta con dos viajes de choferes distintos en el cierre semanal; (5) la prueba del WhatsApp interno por QR.

## Estado al 2026-12-23: pago semanal a los choferes (rama `claude/choferes-pago-semanal`, en producción, apagado)

1. Mostrarle al dueño las capturas (`docs/capturas/choferes_pago_*.png`) y esperar su «sí»: es diseño y es dinero.
2. Revisión adversarial antes de producción («Marcar pagada la semana» paga de verdad).
3. Tras desplegar: encender «El chofer ve lo que se le paga» en Envíos › Ajustes de los choferes.
4. Decisiones del dueño que siguen abiertas (hoy son ajustes con el valor de siempre): si un viaje fallido o devuelto se paga,
   cuánto recibe el chofer con envío gratis (hoy nada; pide decisión de la contadora) y el día de corte y de pago.
5. Los envíos entregados antes de encender la cuenta se anotan a mano en contabilidad (decisión del dueño): no hay pantalla.

## Estado al 2026-12-23: arrastrar pagos en «Pagos por validar» (rama `claude/pagos-arrastrar-columnas`, sin desplegar)

1. Mostrarle al dueño las capturas (claro, oscuro y celular) y esperar su «sí»: es un cambio de diseño.
2. Solo se arrastra hacia adelante (a «Validados» o a «Rechazados», con la confirmación de siempre). Ver
   [WHATSAPP_INTERNO.md](WHATSAPP_INTERNO.md), «En el Inicio: lista o columnas».
3. **Pregunta para el dueño y la contadora:** ¿se debe poder devolver un pago ya validado? Hoy no existe esa reversa y no
   se inventó. Hace falta decidir quién, cómo se revierte el dinero (asiento contrario, nunca borrar) y qué pasa con la
   venta, la factura, la entrega, la comisión y los puntos.
4. Sin actualización de la base: no hay campos ni modelos nuevos (solo pantalla y una lectura).
> **23 dic 2026 — Choferes (rama local `choferes-rediseno-tanda-1`, sin desplegar):** rediseño por pestañas (tanda 1) y
> disponibilidad mínima, listos con pruebas. Sigue: enseñar capturas al dueño → CI → staging con su cuenta de chofer → su «sí».
> Después: mostrar el pago por viaje (espera su decisión y la regla), cerrar la entrega en pantalla propia y la ruta completa
> en Google Maps. Ver `docs/CHOFERES.md`.

## Estado al 2026-12-23 (mañana): el paquete de choferes está en producción (`caf9940a924b`, PR #185)

Lo que sigue, en orden: (1) pago al chofer visible y cierre semanal por chofer, con las tres reglas del dueño (viaje
fallido, envío gratis, día de corte); (2) aviso al mover una entrega ya entregada; (3) línea de tiempo de la entrega
para el cliente en Mi cuenta (maqueta primero); (4) prueba del WhatsApp interno por QR.

## Estado al 2026-12-22 (noche): todo lo pendiente está en producción (`ec1c970d0d4d`, PR #184)

1. **Probar el WhatsApp interno:** el dueño escanea el QR con el número interno; pasos en `docs/WHATSAPP_INTERNO.md`. Faltan de él:
   su propio WhatsApp para la primera prueba, quién valida si Jorge no contesta y el número de Bodega.
2. **Decisión del dueño:** dejar o apagar «No cobrar lo agotado» (93 productos figuraban en 0 o menos al subir).
3. **Siguiente ronda (no urgente):** lo anotado en la bitácora del 2026-12-22 noche.
4. Las tres secciones de abajo con fecha 2026-12-22 dicen «sin desplegar»: **ya están en producción**.

## Estado al 2026-12-22: el cliente completa sus datos y paga (rama `enlace-hibrido`, sin desplegar)

Falta: 1) mostrarle al dueño las capturas; 2) CI y el despliegue conjunto; 3) decidir cuándo encender «El cliente puede
completar sus datos» (apagado). «Copiar datos» sale desde el primer día en la Zona. Detalle en
[ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), «El cliente completa sus datos y paga con un solo enlace».

## Estado al 2026-12-22: la línea del pedido y «Mandar a Caja» en Conversaciones (rama `ultima-tanda`, sin desplegar)

Falta: 1) mostrarle al dueño `docs/capturas/linea_pedido_*.png`; 2) CI y el despliegue conjunto; 3) decidir cuándo encender
«Mandar a Caja y Mandar al chofer en Conversaciones» (apagado). Detalle en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), última sección.

## Estado al 2026-12-22: el envío en el chat (rama `envio-avalon`, sin desplegar)

El dueño lo aprobó, apagado para las vendedoras. Falta: 1) mostrarle las capturas `docs/capturas/envio_*.png`; 2) CI y el
despliegue conjunto; 3) su tarifa de Uno Express; 4) decidir cuándo encenderlo a las vendedoras. Detalle en
[ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), última sección.

## Estado al 2026-12-21: relevo — la rama se despliega de noche con el trabajo contable de choferes

En producción `8ffda6f51b96`. La rama `claude/merge-rama-to-main-ty3koz` suma la cola de la Zona sin tope (todos los
casos abiertos) y el enlace de pago para vendedoras (apagado). Lo que falta, en orden: 1) CI de la rama y despliegue
de noche (lo hace otro agente, ver [RELEVO_2026-12-21.md](RELEVO_2026-12-21.md)); 2) decisiones del dueño en el relevo
§7 (venta de la Zona sin mensaje de la vendedora, carritos web a la Zona, ventas web de prueba, pago de Hillary).
Las secciones del 2026-12-20 de abajo ya están en producción.

## Estado al 2026-12-20: Gerencia mueve tarjetas del tablero de entregas (rama `choferes-tablero-gerencia`, sin desplegar)

1. Subirla después de lo que ya va a producción (el dueño pidió no interrumpirlo); actualiza `dcasa_choferes` a 19.0.1.4.0.
2. Que el dueño pruebe arrastrar y «Mover a…» (ver [CHOFERES.md](CHOFERES.md), «Gerencia mueve tarjetas del tablero…»).
3. Pendiente de su decisión: deshacer un «Entregado» (hoy no se puede) y si la Zona también mueve tarjetas.

## Estado al 2026-12-20: la comodidad del chat de la Zona (sin desplegar; el dueño la quiere en producción ya)

El centro y la derecha de la Zona quedaron como Conversaciones (chat a todo el alto, un panel a la derecha que se arrastra, nada
repetido); la izquierda no cambió. Detalle en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md) (última sección) y en la bitácora. Falta:
unirla con la entrega del día, CI y producción de noche; después, mirar con el dueño si «Cerrar venta» debe perder su armador de
cotización (hoy lo conserva para descuentos, combos y envío).

## Estado al 2026-12-20: la etiqueta de venta (rama `claude/etiquetas-venta`, sin desplegar)

La Zona como «Super CRM de ventas» con las 11 etiquetas del dueño, espejo de Conversaciones (ver ZONA_DE_ATAQUE.md,
sección del 2026-12-20). Sigue: mostrarle al dueño las capturas `docs/capturas/etiquetas_venta_*.png` (cambia cómo se
ven las dos pantallas: necesita su «sí»), unirla al despliegue conjunto y pasarla por el CI.

## Estado al 2026-12-19: comprar sin freno (rama `claude/compra-sin-freno`, sin desplegar)

1. Mostrarle al dueño las capturas del checkout (`docs/capturas/compra-sin-freno-*.png`): la nota «¿Ya compraste con
   nosotros?» y el botón «Entrar con Google». Es cambio de diseño: espera su «sí».
2. CI completo y staging; probar en staging una compra sin cuenta con el celular de una ficha de WhatsApp.
3. Decidir con el dueño si se queda «ligar Google sin código por el correo de la ficha» (riesgo en MI_CUENTA_GOOGLE.md).
4. Lo del 17 dic (abajo) sigue vigente.

## Estado al 2026-12-17 (noche): la entrega de la Zona ya está en producción (`01c18e745ce8`)

1. Confirmar que Hillary tiene su Telegram vinculado (sin eso no recibe los avisos al instante).
2. Tomar el bot de Stacy para la Zona, con botones (responder, aprobar, sugerencias, devolver a Juan): el dueño guarda la llave del bot como secreto; avisar a Stacy la fecha antes de cambiar el webhook.
3. Que una respuesta por el chat oficial mueva el caso a «respondió»; botón «Atender» en los avisos de la Zona.
4. Lo que seguía del 15 dic (abajo) sigue vigente.

## Estado al 2026-12-15: la entrega de la noche ya está en producción — este es el orden vigente
**En producción hoy: `0e734716a5d2`** (PR #161, squash `23641e0a`, Desplegar 49460281793, 15 dic ~04:20 UTC; Juan 49461452825).
Es la **Estable 6** ([VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md)). El puente de WhatsApp sigue sin desplegar (sin el sí del
dueño). La rama `claude/wonderful-noether-37qcpa` quedó cerrada con `merge -s ours`. Detalle: LEEME_PRIMERO › bitácora del 2026-12-15.

**El seguimiento sigue PAUSADO** hasta que Meta apruebe el nombre visible «D'CASA Panamá» (enviado, en revisión). Las 6
plantillas ya están «Aprobada» y configuradas en Odoo (retomar_atencion, listo_para_pagar, precio_y_opciones,
retiro_en_tienda, si_lo_tenemos, ya_llego; cotizacion_vigente y seguimiento_interes en pausa). Ajustes de Juan: piloto
encendido, precio 0.085, tope del mes 500, ventas mínimas 3.

1. **Cuando Meta apruebe el nombre:** volver a registrar el número por la Cloud API (de noche) y quitar la pausa del seguimiento.
2. **QR:** salía desconectado desde el 14 dic 3:22 p. m.: volver a vincularlo con el teléfono.
3. **De Gerencia (en pantalla, sin programar):**
   - aprobar la **tarifa de envíos**: mientras siga «en revisión», la compra web a domicilio no se puede pagar (con
     `mida/flete-ferguson`; antes cobraba $5 de flete, el caso S03468); quedan Ferguson, Retiro en tienda o WhatsApp;
   - marcar **«Exige stock y publicado»** en `si_lo_tenemos` y `ya_llego` (Ajustes de Juan › Plantillas);
   - decidir el **tope diario** de plantillas (0 = sin tope) y, si se enciende el **ritmo del QR**, los valores
     (propuesta: 15/hora, 80/día, 45–120 s).
4. **Del dueño (decisiones):** ¿48 h y 3 h para los avisos de Telegram?; ¿las respuestas en vivo de una vendedora en un chat
   abierto se saltan el freno del QR? (recomendado: sí); ¿sí para arreglar y desplegar el puente del QR?; borrar las ramas
   de «Limpieza de ramas (2026-12-15)» desde GitHub (la sesión no puede).
5. **Próxima entrega (programación):** `mida/flete-ferguson` (S03468: domicilio solo con precio de la tabla; Ferguson
   aparte, sin colchones; espera el «sí» de la dueña; LEEME_PRIMERO › bitácora 2026-12-15 noche);
   `mida/telegram-zona` (`787c228`, probado: 2 443 pruebas de la Zona + 97 de la Guía);
   el portal no deja pagar una venta web con flete sin la casilla (el portal no la tiene); «Son: … /100» cortado en la
   factura (viejo); con «Nota de entrega fácil de leer» falta el QR del chofer; la guardia del catálogo de Juan no tiene
   interruptor; Mi cuenta enseña el PDF solo con la cuenta de la tienda; el anuncio de «clic a WhatsApp» falta en el QR,
   Messenger e Instagram ([JUAN.md](JUAN.md) › Qué falta).
6. **Siguen de antes:** lo de «Estado al 2026-12-13» (abajo) que no se tachó aquí: panel por dentro, `muse-ember-1.1`,
   Google Cloud, GA4, PIN de choferes, choferes Parte 2, reloj de `test_ronda8` y `test_brian_ux` **antes del 1 de enero de 2027**.

### Limpieza de ramas (2026-12-15; el dueño dio el sí para las ya unidas, pero la sesión no puede borrar)

Cómo se comprobó: `git merge-base --is-ancestor` contra `origin/main` y la rama de la entrega, y `git merge-tree --write-tree origin/main <rama>`
(si el árbol sale igual al de `main`, todo lo suyo ya está). Se borran desde GitHub › Branches (o
`gh api -X DELETE repos/dcasapty/D_Casa_new_word/git/refs/heads/<rama>` con un token que pueda).

| Rama | SHA | Estado | Propuesta |
|---|---|---|---|
| `mida/flete-web` | `1e7a26c3` | unida (PR #161) | borrar |
| `mida/juan-chat` | `d5bc5cd4` | unida (PR #161) | borrar |
| `mida/juan-guardia` | `092b3fa8` | unida (PR #161) | borrar |
| `mida/pdf-corto` | `4855da8f` | unida (PR #161) | borrar |
| `mida/plantillas-zona` | `017d3145` | unida (PR #161) | borrar |
| `mida/ritmo-qr` | `8da877ac` | unida (PR #161) | borrar |
| `mida/zona-avalon` | `2aec25a2` | unida (PR #161) | borrar |
| `claude/zealous-volta-prem3x` | `6b32c34c` | su árbol ya está en `main` | borrar |
| `claude/sleepy-wozniak-4mv2ao`, `claude/nifty-keller-k8rcmz` | — | sus documentos ya están en `main` | borrar |
| `claude/merge-rama-to-main-ty3koz`, `claude/wizardly-darwin-e3fjur` | — | sus documentos se trajeron el 2026-12-15 (PR de documentos) | borrar cuando ese PR esté en `main` |
| `claude/chat-interno-notas`, `claude/choferes-tanda-2`, `claude/sin-tope-qr`, `claude/upbeat-knuth-ttio4t` | — | viejas (11 dic); el inventario del 12 dic ya las daba por incluidas, pero `merge-tree` hoy da conflictos (la base cambió) | revisar una por una antes de borrar; `upbeat-knuth` trae 4 líneas en `juan/src` que no se comprobaron |
| `mida/telegram-zona` | `787c228` | **sin unir** (próxima entrega) | se queda |
| `claude/wonderful-noether-37qcpa` | — | rama de la entrega del 15 dic | se queda hasta unir el PR de documentos |
| `estable-*`, `main` | — | versiones estables y producción | **NO borrar nunca** |

## Estado al 2026-12-13: la ronda 2 ya está en producción
> **Superado** por la entrega del 15 dic (`0e734716a5d2`, PR #161). Lo que sigue abierto de aquí está en el punto 6 de arriba.
**En producción hoy: `2aba0cc569cb`** (PR #160, Desplegar 49080649417, 13 dic 07:28 UTC; Juan 49081979604). Ya no queda nada esperando en la rama
`claude/merge-rama-to-main-ty3koz` (cerrada con `merge -s ours`). El puente de WhatsApp sigue sin desplegar (número bloqueado). Detalle: LEEME_PRIMERO › bitácora del 2026-12-13.

1. **Mirar el panel por dentro** (alguien del equipo, con su usuario): Inicio, tema oscuro de 6 p. m. a 6 a. m., la Zona, Choferes. El relevo solo pudo revisar las páginas públicas.
2. **Plantillas de la API oficial de Meta** (el seguimiento que no se bloquea como el QR): construirlo en el sistema, todo APAGADO hasta que Meta apruebe las
   plantillas. Requisitos y topes: [RELEVO_RONDA_2.md](RELEVO_RONDA_2.md) §6.2.
3. **Pendientes del dueño** (no los hace Claude): precios de `muse-ember-1.1` en Ajustes de Juan (**Meta apaga el modelo anterior el 16/12 a las 11 a. m.**) y
   proveedor de respaldo; credenciales de Google Cloud (para encender `dcasa_google`); ID de GA4; crear las plantillas en el WhatsApp Manager; PIN de los
   choferes con ficha ya hecha.
4. **Pendientes de programación:** choferes Parte 2 («Contacto para pagarle»); lo que dejó Grok (compra web sin pago hacia la Zona, marcar «ya pagó», aviso
   de ubicación de entrega faltante, prueba de Yappy/tarjeta, mismo conteo en Bodega y «Pendientes de hoy»); consultas de más en las filas sin mensajes;
   BIMI (opcional); limpiar ramas viejas y dejar una versión estable nueva (con el sí del dueño).
5. **Antes del 1 de enero de 2027:** fijar el reloj de `test_ronda8` (`TestTopesDeGasto`) y `test_brian_ux::test_pastillas_de_la_administradora` (fallan al
   cruzar el mes). Ese día empieza también la regla del envío fuera de la comisión ([ENVIO_Y_COMISION.md](ENVIO_Y_COMISION.md)).
6. **Preguntas abiertas al dueño:** ¿otros cierres (Sofía pierde, «No contactar», oportunidad perdida) también anulan cotizaciones?; ¿empresas y deudores
   fuera de las olas?; ¿autoriza el arreglo de rendimiento de las filas sin mensajes?; comprobar que `DCASA_ALERTA_BASE_GB` de producción no pise el aviso de 4 GB.

## Estado al 2026-12-11 (noche): una sola «entrega completa» en auditoría; hoy NO se despliega
> **Superado:** la entrega completa subió el 12 dic (`32076c0b57c2`, PR #159) y la ronda 2 el 13 dic (`2aba0cc569cb`, PR #160).
**En producción hoy: `8a191d62d7ea`** (la entrega grande: PR #158, Desplegar 48734166634, 2026-12-11 07:15 UTC; Juan 48735662383). El puente de WhatsApp sigue
con el despliegue del 2026-12-07 (caja `lite`): el de la noche del 10 al 11 falló y el de ahora no se sube (número bloqueado, según la sesión que sube).
**La candidata:** `0850797` (rama local `cand-t4`; GitHub `claude/merge-rama-to-main-ty3koz`), 51 commits y 183 archivos sobre producción, con **CI/CD 48883377772
verde y staging** (Tests de Odoo 1 h 19 min). Trae choferes completos (viajes por lote, avisos push, cuentas por chofer, Brian, estado en Mi cuenta), los pedidos de
Grok (tanda 3) y la tanda 4 (firma por usuario, seguimiento de Juan con interruptor, cola «vence hoy/mañana», entrega visible, firma «Stacy», «Agregar al carrito»
en Previsualiza tu cuarto). Detalle: LEEME_PRIMERO › bitácora del 2026-12-11.

1. **Auditar la candidata (en curso, informes a las 04:30 UTC del 12 dic; congelamiento 05:00 UTC):** correctitud y seguridad, rendimiento y memoria, calidad de código, repo y docs, y las
   lecciones del repositorio «agents-office» del dueño. Lo claro se arregla con prueba en ramas `au-*`; lo grande queda como hallazgo con `archivo:línea`. Quien une
   las ramas corre la suite completa de lo tocado y un CI nuevo sobre el commit final.
2. **Subir la entrega completa (decisión del dueño, 2026-12-11, ~6:55 p. m.): sábado 12 de diciembre de noche, con la tienda cerrada, si la auditoría la deja lista.** La entrega completa = la
   candidata + la tanda 5 (E, F, G, H) + las plantillas de la API oficial (B, apagadas) + los arreglos de las auditorías, en una rama nueva sobre `0850797` que integra la sesión que sube, con CI completo y
   staging. Si no llega a tiempo, quedan como respaldo los dos CI verdes (`868eb712` y `0850797`). Receta de
   LEEME_PRIMERO §3 y [DESPLIEGUE.md](DESPLIEGUE.md); avisarle la hora antes de lanzar *Desplegar*. **Desplegar Juan después de Odoo** (el Worker cambia: interruptor de
   seguimiento). `-u` de los módulos tocados (la imagen lo hace sola). Después: `/dcasa/salud`, abrir el Inicio, `merge -s ours` a la rama y cancelar el CI que abre el PR.
3. **Justo después de subir (lo decide el dueño, sin código):** (a) **«Seguimientos automáticos de Juan»** viene ENCENDIDO (= como hoy); para que el seguimiento sea solo
   de la Zona, quitarle la marca en Ajustes de Juan; (b) «Firmar con el nombre del usuario que atiende el caso» viene encendido: antes, mirar en Ajustes › Usuarios
   quién tiene el rol de persona de la Zona (su primer nombre es lo que verá el cliente); (c) el peso de «cotización que vence hoy o mañana» (1.0, 0 lo apaga);
   (d) los PIN de los choferes (hay dos fichas hechas) y, si quiere los avisos, las tres claves VAPID del Worker `dcasa` (CHOFERES.md); (e) si entra la tanda 5: «Qué pedidos ven los choferes» (de fábrica, «Solo los
   que manda la Zona o Gerencia»: la lista del chofer deja de ofrecer sola lo pagado y listo), «Orden de la lista» (se recomendó «más antiguo primero»; de fábrica, como hoy), «Horas para cancelar una compra web sin pago»
   (0 = apagado) y el texto del plazo de entrega («máximo 1 o 2 días»).
4. **Lo que se suma a la candidata en la entrega completa:** la **tanda 5** (ramas locales `t5-muse-firmas`, `t5-compras-web`, `t5-web-plazo`, `t5-choferes-zona`; ver bitácora; a las 00:18 UTC del 12 dic E y F tenían sus commits y G y H estaban en curso, con 3 y 1) y las **plantillas
   de la API oficial** (`t4-plantillas-api`; apagadas: solo se encienden cuando Meta apruebe las dos plantillas, y Juan se despliega ANTES de encender el interruptor). Pendientes conocidos
   de pruebas (si la auditoría de calidad ya los arregló, quitar esta línea): la prueba de navegador `TestInicioTableroEnElNavegador` (espera «Chatbot y web» y la plantilla `inicio.xml` dice «Chatbot, web y Zona»; en el CI no corre,
   con Chrome local sí falla) y la prueba `test_puesta_en_marcha_navegador::test_si_la_puesta_falla_la_pantalla_de_trabajo_sigue_sin_aviso` (deja una línea `ERROR`
   en el registro: envolver `self.puesta(...)` en `mute_logger('odoo.http')`).
5. **Antes del 1 de enero de 2027 (05:00 UTC es la medianoche de Panamá):** dos pruebas que solo fallan al cruzar el MES, sin reloj fijo: `test_ronda8` (`TestTopesDeGasto`,
   gasto del mes) y `test_brian_ux::test_pastillas_de_la_administradora` («IA este mes»). Fijarles el reloj con `reloj_fijo()` (`dcasa_brian/tests/common.py`) antes de esa fecha.
6. **Después de subir, limpiar:** las ramas de la lista de abajo (con su «sí»), los *worktrees* de agentes (`.claude/worktrees/`) y las bases `agente_*` locales: el disco
   de la sesión se llenó el 2026-12-11 (545 MB libres con 38 *worktrees*).
7. **Lo que sigue de la lista del dueño (orden anotado el 2026-12-10, sin cambios):** velocidad tras el login (la imagen ya calienta los paquetes; falta medirla en producción
   y evaluar quitar la hoja de impresión y pasar las fuentes a `woff2`); el aviso de la base de 1.08 GB (pedir las 10 tablas más grandes); los +10,000 contactos (duplicados →
   segmentar → invitar por olas pequeñas → medir; nada de spam por el QR); versión estable nueva ([VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md); la Estable 5 es del 2026-11-29);
   el ID de Google Analytics y Search Console; «Mi cuenta» del socio (decisión del 2026-12-11: entrar con Google; el prototipo está sin probar, sin incluir en el repositorio);
   staging que se duerma (`ODOO_DORMIR_TRAS`, hoy vacío: ahorro estimado de unos US$5 al mes, con el riesgo de las páginas sin estilos que motivó dejarlo 24/7).
8. **Siguen esperando al dueño** (detalle en «Lo que falta de la dueña»): la cuenta contable de «envíos por pagar» (la contadora) y si el envío cuenta o no como venta (él
   contestó «No entendí»: hay que explicárselo con números), la regla de los 30 días de la atribución, los combos Queen en la web, la respuesta de Servientrega (se le escribió
   el 2026-12-10), el token de página de Meta (`/webhooks/meta` dice «no dijo cuál es la página», HTTP 400), vincular el Telegram de cada vendedora, y el modo de «Previsualiza tu
   cuarto» en producción (quedó «público»; se le recomendó «Solo administradores» hasta probarla). Anotado a las 6:55 p. m. del 2026-12-11 como pendiente suyo: el orden de la lista del chofer,
   las horas para cancelar una compra web sin pago, la vigencia de las cotizaciones de la Zona, las dos cifras recomendadas (acciones por minuto 60 y letras de las notas de Juan 3000), el
   enlace de las cotizaciones de Juan (apagado), aprobar «posventa por QR» (sin más detalle en las notas), el PIN del chofer, crear las plantillas en Meta, la parte 2 de lo de choferes («Contacto para
   pagarle», solo después de subir) y el QR de seguimiento, que está **bloqueado**.

## Estado al 2026-12-11: sondeo de Conversaciones más liviano (ya en producción con la entrega grande)
> **Superado:** subió con la entrega grande (`8a191d62d7ea`). Falta lo de medir en los registros de un día de tienda.
0. **Sube con la próxima actualización (es rendimiento, no cambia cómo se ve ni qué se puede hacer):** con la pestaña escondida, Conversaciones ya no pide nada al servidor por cada aviso (3 pestañas escondidas: 60 llamadas en 38 s → 0); al volver a verla se pone al día de una vez. Después de subir, contar `refrescar` y `presencia` en los registros de un día de tienda y compararlo con las 22 mil solicitudes (59 %) que motivaron esto. Detalle: CONTEXTO_AGENTICO, incidente 9, «Seguimiento».

## Estado al 2026-12-11: Zona de Ataque sin tope de personas nuevas (Odoo), con contador y pausa automática (ya en producción con la entrega grande)
> **Superado:** la parte de Odoo subió con la entrega grande y el repositorio ya dice `LIMITE_FRIOS_DIA=0` (el dueño lo puso a mano en el panel del puente). El puente NO se ha vuelto a desplegar.
0. **Desplegar la parte de Odoo** (`-u dcasa_zona_ataque,dcasa_conversaciones,dcasa_guia`) junto con el puente en `LIMITE_FRIOS_DIA=0`: contador «Primeros mensajes hoy», pausa sola si WhatsApp bloquea o limita el número, y el aviso de «sigue bloqueado» al reanudar. Con la Zona sin tope, lo que protege el número es el botón rojo, el «un solo intento», «No contactar» y esta pausa automática. Ver [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md) › «Sin tope, contador y pausa automática».
1. Lo de abajo sigue vigente.

## Estado al 2026-12-10: «Previsualiza tu cuarto» construido, probado en carga y apagado en el código (ya en producción desde `a31effb`)
> **Superado:** subió el 2026-12-10 (PR #155) y, tras dos 400 de Muse, con las llaves `image[0]` e `image[1]` (entrega 1). En producción su modo quedó «público»; se le recomendó al dueño «Solo administradores» hasta probarla. El punto 0 de abajo (probar con fotos reales) sigue vigente.
0. **Probar «Previsualiza tu cuarto» con fotos reales antes de abrirlo** (el dueño: «no tirarlo a producción hasta que lo testeemos bien»). Orden en [PREVISUALIZAR_CUARTO.md](PREVISUALIZAR_CUARTO.md) › «Lista para lanzar»: llave de Meta (`META_AI_API_KEY`, con Muse Image habilitado), claves de Turnstile, regla de 1 día del bucket para `visualizador/`; desplegar Juan y Odoo (apagado); **10 fotos de cuartos × 5 camas** en modo «Solo administradores» y entregarle las imágenes; afinar instrucciones y umbrales; su «sí» al texto de privacidad (con el abogado) y a las capturas; recién entonces «Público». Nada de esto se hace sin su «sí». Ya pasó cinco auditorías (seguridad, diseño en el celular, la final, y de nuevo seguridad y dinero, y diseño) y pruebas de carga y de red (2026-12-10), con todo lo hallado arreglado; el diseño (computadora, tablet y celular, con el resultado a dos columnas) está APROBADO por el dueño (2026-12-10); la regla de límite de velocidad en Cloudflare quedó en «no» por ahora; quedan mejoras de diseño grandes para que él elija con capturas. **(La fusión y el despliegue ya se hicieron; el relevo quedó archivado en [historico/RELEVO_PREVISUALIZAR_CUARTO.md](historico/RELEVO_PREVISUALIZAR_CUARTO.md).)**
1. Lo de abajo (velocidad, aviso de 1.03 GB, QR, Zona) sigue vigente.

## Estado al 2026-12-08: velocidad y 1 vCPU en producción (`1413dba87ed5`)
0. **Comprobar la velocidad con datos reales:** en los registros de un día de tienda, que `lista` ya no salga cientos de veces y que `refrescar` traiga filas sueltas; darle a la dueña el antes y el después.
1. **Aviso «la base pesa 1.03 GB»:** ver en `dcasa.reporte_tamanos` qué creció (tablas y adjuntos); sacar a R2 los adjuntos que estén en la base; poner el texto y el umbral (`DCASA_ALERTA_BASE_GB`) de acuerdo con el contenedor actual, con su prueba.
## Estado al 2026-12-10: Reyes en producción y lo que se trae de Baby Caleb
> **Superado:** las cuatro entregas subieron con `a31effb` (PR #155, 2026-12-10); el relevo está archivado en [historico/RELEVO_2026-12-10.md](historico/RELEVO_2026-12-10.md).

Las cuatro entregas (variantes en la lista, barriada primero, envío no es venta y el combo en la web con Andrés) están terminadas, probadas, con sus revisiones adversariales arregladas y empujadas en `claude/upbeat-knuth-ttio4t`; el dueño pidió dejar la unión y el despliegue a la sesión que sube todos los trabajos, y dispensó su «sí» a las capturas («sin espera alguna, pásalo a producción»). Falta: CI completo con staging sobre la punta, producción con respaldo y Desplegar Juan. Después, la contadora escoge la cuenta de envíos por pagar (sin ella, nada cambia).
**En producción desde el 2026-12-10: `4dd49e5a9373`** (PR #154, Desplegar 48458164530, Juan 48460247894). Los 24 combos de las camas están cargados y comprobados contra los PDF; el interruptor «La campaña también rebaja los combos» está apagado. Las cotizaciones viejas se quedan con su precio (decisión de la dueña).
0. **El combo de la campaña en la web (pedido de la dueña, 10/12):** que el carrito cobre el combo de la cama con su colchón, un botón «Agregar el combo al carrito» en la ficha y que Andrés lo ofrezca (y que la tarjeta no corte el precio). Toca lo que se cobra: pruebas, revisión adversarial y capturas con su «sí» antes de subir.
1. **Lo de Baby Caleb que pidió la dueña (solo estos tres; «el resto de cosas no me parecen importantes»):** (a) variantes y cantidades en la lista de Productos; (b) Juan pregunta primero el nombre exacto de la barriada y después la ubicación exacta (si no se puede, el enlace para que el cliente la ponga, como hoy); (c) el envío separado de la venta en la contabilidad (lo cobrado por envío se le paga a motorizados externos: que no infle las ventas y se vea aparte en los balances, no en el tablero). Cada uno con capturas y su «sí»; el (c) además con revisión adversarial y las preguntas de la dueña y la contadora (tarifa al motorizado, envío gratis, comisiones sin el envío, ITBMS del envío, cuenta del pasivo).
   - **(b) en la rama (`d828774`, `1406282`):** primero la barriada y la ubicación exacta después del «sí», y el envío con la casa marcada y la promoción ya no da «El registro no existe». Después de subir, mirar en las primeras conversaciones que Juan pregunte la barriada, dé el precio de la calculadora y pida la ubicación exacta solo después del sí (nada de esto si lo retiran en la tienda). Para la dueña: si el punto exacto cae en otro lugar de la tabla con otro precio, Juan da el precio del punto y pregunta si lo cambia; un punto de hace más de 24 h se confirma antes de cotizar.
   - **Revisión adversarial de (b), arreglada (`aa42087`):** si el punto exacto cae en otro lugar con otro precio que la barriada ya sumada, la cotización se corrige sola («Con tu ubicación exacta el envío queda en $X»); con pago en curso o venta confirmada, nota en la venta y a una vendedora. Pendiente sabido: no manda PDF nuevo al corregir, y pasar a retiro en tienda con el envío ya sumado no lo quita solo.
2. **7 de enero de 2027:** quitar los combos de la campaña de las 24 camas («Empezar de cero» lo hace), apagar la 77. Las camas vuelven solas.

## Estado al 2026-12-09: Oferta de Reyes Magos (9 dic – 6 ene)
0. **HECHO 9/12: campaña activa (9 dic – 6 ene) y Juan al día (77 encendida; 69, 72, 73, 74 y 76 apagadas para siempre).**
   **Lo primero ahora (rama `claude/upbeat-knuth-ttio4t`):** con el «sí» de la dueña a las capturas de `docs/capturas/combo_campana/` (y las de la Zona sin transferencia), CI a staging, producción con respaldo y Desplegar Juan. Después: los 12 combos con `poner_combo_de_campana` (tabla y colchones en la bitácora del 9/12 noche), `poner_precios_de_hoy` en las cotizaciones viejas de Reyes, la 77 con el combo, mensaje a las vendedoras y a Caja (S02746). Decide la dueña: las 3 Queen ya salen más baratas que el PDF por el combo de siempre del Dulces Sueños.
   Lo de antes: vaciar o no los 3 textos viejos de combo de las King. Lo de abajo es historia: **Cargar la campaña con Claude en Chrome** siguiendo [CAMPANA_REYES_2026.md](CAMPANA_REYES_2026.md): 24 camas en «Campaña del sitio», 12 productos «COMBO REYES …» de precio fijo y el texto del combo en cada cama.
0b. **El combo en la web (2026-12-10, rama `worktree-agent-a62b09d70d8bd62db` sobre la de arriba):** el carrito cobra el combo de la campaña (solo ese), la ficha de la cama lo ofrece con «Te ahorras» y el botón «Agregar el combo al carrito», y Andrés tiene la regla 7 y la tarjeta sin el precio cortado. Capturas en `docs/capturas/combo_en_la_web/` (la dueña dispensó el «sí» para este trabajo). Revisión adversarial hecha y sus arreglos en la rama (bitácora del 2026-12-10). **Falta:** unirlo a la rama de arriba (otra sesión) para que suba en el mismo despliegue, con **Desplegar Juan**; queda pendiente la rapidez del carrito al agregar el colchón (OPERACION, «Lo que todavía no hace»). Decide la dueña: si la web también arma el combo de siempre (hoy no: las Queen cuestan menos en la cotización).
1. **Decisiones de Abrinay:** los 5 combos que salen más caros que comprar suelto; publicar o no los combos en la web; las 2 almohadas del 15 al 17 de diciembre; las piezas del calendario con precios viejos.
2. **Juan, al activar la campaña (lo avisa el dueño; por MCP):** encender la 77 sin precios y apagar para siempre la 69, 72, 73, 74 y 76 (precios a mano que chocan con Reyes y los combos del Día de las Madres, que terminaron el 9/12 y Chrome archiva en el PASO 6B). Regla: Juan saca precio y existencia de la ficha y de la campaña, nunca del conocimiento.
3. **7 de enero de 2027:** devolver el texto del combo de las 24 camas, archivar los 12 combos y apagar la 77. Las camas vuelven solas.

## Estado al 2026-12-09 (noche): Brian explica Meta en producción
**En producción desde el 2026-12-09 23:18 UTC: `2ccff80362f9`** (PR #153, Desplegar 48426410838).
0. **Ventas de tienda que no llegan a Meta:** 14 de 17 en 30 días, por falta de la casilla «Anuncios en Meta» en la ficha. Espera la respuesta del abogado (pregunta 2 de META_EVENTOS.md); si basta preguntar de palabra, la vendedora la marca. Nada se cambia en el código sin el «sí» del dueño.
1. **QR del motorizado en toda venta con dirección (salvo «Retiro en tienda»):** propuesta hecha, espera el «sí» del dueño.
2. **Subidas a producción:** cada una deja el sistema caído unos 13 minutos; avisar antes y hacerlas fuera del horario de la tienda.

## Estado al 2026-12-08 (tarde): conocimiento por MCP en producción y recordatorio del píxel
**En producción desde el 2026-12-08 19:01 UTC: `31f767f7f5a5`** (PR #152, Desplegar 48133786389).
0. **Conocimiento de Juan por Brian y el MCP de Gerencia:** listo. Gerencia ve, enseña (crea o actualiza), corrige y apaga entradas; una llamada a `ensenar_a_juan` por tema, hasta 2.000 letras, sin cifras de Socios; un agente de IA solo lee. En el MCP aparece en una sesión nueva o tras reconectar el conector. Lo que el dueño quiera cargar, se carga por ahí.
1. **Píxel de Meta:** el recordatorio está arriba de [META_EVENTOS.md](META_EVENTOS.md): lo que se enciende a mano («Ventas de la web» primero, tras «Probar eventos») y lo que hay que programar (cada punto con el «sí» del dueño, en D'CASA y en la copia de Baby Caleb a la vez). La coincidencia avanzada y la puerta de enlace se quedan encendidas por decisión del dueño.
2. **Tres cambios viejos apartados** (menús ocultos, envío en la pasarela, prueba del código público): esperan el «sí» de la dueña; se recuperan revirtiendo sus «Revert» (ver bitácora).

## Estado al 2026-12-08 (noche): campaña de Reyes Magos en el calendario (borradores; el ERP no se tocó)
Lo técnico de abajo («velocidad y WhatsApp de seguimiento») sigue igual. De la campaña «Oferta de Reyes Magos» (9 dic – 6 ene; detalle en la bitácora):
0. **La dueña revisa y programa las 12 publicaciones** (4 reels, 4 carruseles, 4 posts; proyecto «Reyes Magos 2026»). Están en su fecha y hora sugeridas, **sin programar**: programar y publicar es decisión suya; ninguna sesión llama `programar_publicacion` ni `programar_lo_aprobado` para estas piezas.
1. **Precios de Reyes en el ERP antes del 9 dic:** las piezas dicen «costaba» (precio de hoy en el sistema) y «con la oferta de Reyes Magos te queda en» (precio del PDF). Si el ERP, el sitio, Juan y la caja siguen con el precio de siempre, el cliente que escriba verá otro número. Cargarlos es un cambio de precios: con el «sí» de la dueña.
2. **Publicaciones ya programadas con precios de antes** dentro de la campaña: 14 dic `pe74e33969189`, 23 dic `p1f589fd4d178`, 29 dic `pf59929a502ca`, 31 dic `85c5383201ee` y `pfd39c381d432`. Decide ella si se quedan, se mueven o se cambian.
3. **Datos que faltan:** horario de la tienda después del 23 dic (las piezas de cierre no lo dicen); precio «antes» de los combos (hoy van sin tachado).

## Estado al 2026-12-08: velocidad y WhatsApp de seguimiento
0. **Lentitud arreglada en la rama (incidente 9):** CI a staging, enseñarle a la dueña el antes y el después y producción con su «sí». Después de subir, mirar en los registros que `lista` ya no salga cientos de veces y que `refrescar` traiga filas sueltas.
1. **Capacidad 1 vCPU (PR #151):** la dueña lo une en GitHub; desplegar fuera del horario de la tienda con la imagen ya probada (ver bitácora). Puede ir junto con el punto 0 si sale todo en una imagen.
2. **WhatsApp de seguimiento:** la dueña vincula el teléfono en Conversaciones › Conexiones; comprobar `/salud` de Juan y que llegue un mensaje. Día 1 solo recibir.
3. **Zona de Ataque:** usuario de la persona (rol «Persona de la Zona de Ataque», aparte de gerencia) y completar Puesta en marcha.

## Estado al 2026-12-07: Zona de Ataque construida y PAUSADA a pedido de la dueña (sin producción)
0. **Zona de Ataque EN PRODUCCIÓN (2026-12-07, `2a205520c63b`, PR #148).** El módulo no se instaló solo (faltaba en `ODOO_MODULES`); la dueña lo activa desde Aplicaciones. **Primero:** subir el arreglo `8dd0b58` (lista de arranque + prueba) en la próxima actualización, con su «sí». **Sigue:** conectar el WhatsApp de seguimiento (el QR, `puente-wa`) en producción con el «sí» de la dueña —sin él la Zona no puede escribir—, y que Gerencia complete CRM › Zona de Ataque › Puesta en marcha. Manual de inducción: `docs/manual_zona_de_ataque/Manual_Zona_de_Ataque.pdf`. La regla alternativa de los 30 días sigue apagada.
1. **Retomar la Zona de Ataque (historial):** todo el plan, el orden de lo que falta y lo que NO se debe hacer sin su «sí» está en [RELEVO_ZONA_DE_ATAQUE.md](historico/RELEVO_ZONA_DE_ATAQUE.md). Antes de cualquier producción: cerrar el dinero (C1), los permisos, correr todo junto y mostrarle capturas.

## Estado al 2026-12-06 (noche): Zona de Ataque diseñada con 103 respuestas de la dueña — espera su «sí» para programar
0. **Zona de Ataque (la mesa que sigue y cierra ventas por el QR):** el diseño está en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), arriba con **«Lo que decidió la dueña»** (103 preguntas contestadas por el chat; quiere que se le pregunte **ahí mismo, no en un artefacto**). Falta su **«sí»** para programar. Pide: lo antes posible y **completo**, **todos los clientes desde el inicio**, primero la acción y luego los resultados, **capturas antes de cada producción**. **Segunda ronda de preguntas (misma noche, todo contestado):** pago = comisión y bono por meta configurables y vacíos de fábrica; venta cerrada por la Zona y entregada por una vendedora = se divide con un % que fija ella; la comisión web **no se toca** (la Zona queda como dato); **Juan trabaja en la Zona como piloto automático** con el nombre de la vendedora (contesta solo, hace los 2 seguimientos, programa; vuelve a Juan tras un tiempo propio de la Zona; dice la verdad si le preguntan si es una persona); el MCP se abre para **ver y contestar conversaciones** (agentes de la Zona y de gerencia, estos últimos también en el oficial); aviso al celular por Telegram; masivos: Sofía arma la lista.
   **Lo que cambia lo existente:** el QR pasa a ser **solo de la Zona** (las vendedoras solo mandan facturas y coordinan la entrega de lo que la Zona cerró; Sofía deja de proponerles «Seguir por WhatsApp de seguimiento»), sin tope de personas nuevas (hay que quitar el máximo duro del puente), la vendedora ve el chat congelado y no sabe que existe la Zona, y solo Caja confirma pagos.

## Estado al 2026-12-06: Meta listo para encender (sección de privacidad publicada)
**En producción desde el 2026-12-06 ~00:15 UTC: `ac929c35ab6b`** (PR #146, Desplegar 47585616000). La política ya trae la sección de Meta; el píxel, las ventas y el catálogo siguen **apagados** hasta que la dueña ponga los números.
0. **Encender Meta con la dueña (lo primero, ella tiene el «sí» del abogado y del equipo):** (a) píxel «D'CASA web» en el Administrador de eventos con la Coincidencia avanzada automática APAGADA y su número en Sitio web › Configuración › Meta: píxel y ventas; (b) token de la Conversions API guardado como `META_CAPI_TOKEN` en GitHub (nunca por el chat) y un despliegue para que llegue al servidor; (c) «Probar eventos» + «Enviar evento de prueba» (la primera vez que Odoo habla con el Meta real: puede salir algo que ajustar, ver META_EVENTOS «Sin verificar con Meta»); (d) encender en orden píxel → Ventas de la web → Ventas de la tienda y mirar Sitio web › eCommerce › Eventos enviados a Meta; (e) aparte, el catálogo: encenderlo en Sitio web › Anuncios en Meta › Catálogo para Meta, pegar su dirección en Commerce Manager (Feed programado, USD) y conectar el píxel al catálogo; (f) verificación del negocio y del dominio en Meta. Las cookies no aceptadas restan medición: es esperado.
0b. **Mejoras menores anotadas (auditoría externa del 2026-12-05, la dueña pidió no gastar pruebas en ellas ahora):** título en inglés «Shopping Cart» en el carrito; la ficha OFICINA que abre WhatsApp; reseñas «Hace un año»; una sola foto en DR-1034.

## Estado al 2026-12-04: socios, premios, correos libres y auditorías (rama `claude/merge-rama-to-main-ty3koz`, sin producción)
**En producción desde el 2026-12-04 ~16:50 UTC: `682ccb2175fd`** (PR #145, Desplegar 47376947359, Juan 47380218926; pasó tres revisiones adversariales y sus arreglos). Lo que sigue:
1. **La dueña dijo «pásalo a producción» tras ver las capturas** (2026-12-04). Quedan por verificar en producción con datos reales: «Atender a un socio», «¿Olvidaste tu PIN?»,
   tablero y asistente de premios, catálogo por niveles y ticket; y de antes, «Correo libre» y «Tus puntos» de Camila.
   Con su «sí»: PR `[skip ci]`, squash y Desplegar a producción.
2. **Decisiones de la dueña** (lo construido funciona con lo recomendado; cambiarlo es poco trabajo):
   - Puntos: ¿los de misiones y el bono de quien invita esperan los días de devolución? (hoy no);
     ¿el invitado recibe su bono si quien invitó llegó a su tope? (hoy no); ¿Juan deja de pedir el PIN por WhatsApp?;
     ¿«Entregar» solo para premios de producto?; ¿las misiones son retroactivas? (hoy no).
   - Acceso: quién puede dar acceso (hoy vendedora, Caja y Gerencia; el código para dictar, solo Gerencia); ¿Turnstile
     encendido en producción?; ¿código por WhatsApp para probar que el número es suyo? (pide el puente QR).
   - Premios: los agotados ¿se esconden (hoy) o salen apagados con «Agotado»?; ¿aviso en la cotización de que el cliente
     tiene un descuento pedido?
   - Camila: ¿«correos en cadena» son secuencias automáticas?; tope de 15 días; nombre y puntos guardados en Resend.
   - Sofía: tope de seguimientos, aviso diario «todo al día», 7 días de lo descartado.
3. **WhatsApp del QR (fase B):** el número (lo consigue su jefe), `WA_TOKEN` y `WA_SESION_CLAVE` en Cloudflare (ella, nunca
   por el chat), desplegar el puente y vincular fuera de horario. **El puente nunca se ha probado contra WhatsApp real.**
   Consejos: no usar un chip recién comprado, apagar las respuestas automáticas de WhatsApp Business, pocos por día.
4. **Sin probar contra el servicio real:** Resend (correo libre, «Tus puntos», enlace del PIN, verificación) y Telegram
   (avisos a Gerencia): hacerlo en staging/producción con un correo y un chat de prueba.
5. **Pendientes técnicos chicos:** cuenta regresiva del QR en Conexiones; llave de idempotencia Juan↔puente; pantalla de
   Sofía con los registros que dieron error; límite por IP en `/mi-cuenta/datos/completar` (`edge/`); pasar puntos entre dos
   fichas con un botón; correo «tu PIN cambió»; Mi cuenta leyendo `diasDeEsperaTrasLaPrimeraCompra`; revisar en producción
   si hay cobros sin asiento contable (dejan la factura pagada sin puntos); el enlace de reseñas de Google (lo manda ella).

6. **Videos y Excel de camas (2026-12-04 noche), esperan a la dueña:** (a) ¿en cuánto estaba antes la Full 6220 beige y gris oscuro? (el V3 ya salió sin «antes»); (b) contar las camas que no cuadran con el Excel (6220 Queen gris claro y rosada en 0; 6220 Full, 1002 Full/Queen rosada, 6877 King beige) y cargar las cantidades que falten; (c) subir al sistema las fotos mejores que dejó en el Excel (Marketing › Fotos; hoy cada cama tiene 1) con su «sí»; (d) el registro automático de cambios de precio que se le ofreció (quién, cuándo, de cuánto a cuánto); (e) probar la skill `videos-dcasa` en una sesión nueva.

7. **Videos del sitio web y de los puntos (2026-12-04 noche), esperan a la dueña:** (a) programarlos y publicarlos (están sin programar en el Calendario: `p637e6903c344` 21:30 y `p186f63a01654` 22:15); (b) confirmar que Tarjeta (Tilopay) y Yappy están encendidos en el cobro de **producción** (el video los enseña como opciones; los docs dicen que su estado era incierto); (c) confirmar que los premios de $5 y «Dos almohadas» (400 puntos) siguen vigentes; (d) su visto bueno para borrar el video de prueba «PRUEBA caja de video (borrar)» del Calendario. Si cambia una cifra del programa de puntos o el chat de la tienda, hay que regrabar las tomas (`plataforma/`, ver `references/grabar-la-plataforma.md`).

## Estado al 2026-12-02: WhatsApp de seguimiento, factura por WhatsApp, Sofía y «Socios por puntos» (rama, sin desplegar)
1. **La dueña dio su «sí» a las capturas (2026-12-02)** de WhatsApp QR/factura, reseñas de Google, misiones y «Socios por puntos».
   CI/CD a staging lanzado desde la sesión el 2026-12-03 (run 47046467251, `ca70166`). Después, producción con su «sí».
2. **GitHub:** el repositorio volvió a ser **público** (comprobado el 2026-12-02), así que los secretos de «environments» llegan. En la
   primera corrida a staging, confirmar que el paso «¿Está configurado este entorno?» diga `listo=true` (si no, `desplegar.yml` se salta
   EN VERDE).
3. **El número del QR** (fase B de [SEGUIMIENTO_QR.md](SEGUIMIENTO_QR.md)): arreglos de la auditoría (falta permiso al repo de Baby Caleb),
   `WA_TOKEN`/`WA_SESION_CLAVE` en Cloudflare, desplegar puente y Juan, vincular fuera de horario, encender poco a poco.
4. **Misiones de puntos:** las cifras las pone la dueña en `puntos.json` (hoy `bienvenida.puntos` = 0 a propósito); la bienvenida al
   registrarse se canjea solo después de la primera compra.
5. Página de puntos estilo McDonald's (pestañas por nivel, candado, movimientos por mes): con capturas y su «sí».

## Estado al 2026-12-01: arreglo de Tilopay en producción (`12f7903304ae`, PR #142)

Un pago con tarjeta cobrado en Tilopay no confirmaba el pedido (la cuenta le pone su prefijo a la orden). Arreglado y
desplegado (Desplegar #83, con el repositorio público un rato); S02065 se confirmó sola. Detalle en la bitácora de
LEEME_PRIMERO y en CONTEXTO_AGENTICO (incidente 7). **Pendiente:**
1. **Volver a poner el repositorio privado** (se hizo público para desplegar).
2. **Segunda vuelta de Tilopay** (`30a2ed29` en `claude/nifty-keller-k8rcmz`): CI/CD a staging, PR y Desplegar. Pide el
   repositorio público otra vez (o plan de pago de GitHub).
3. **¿Factura automática al pagar en línea?** Hoy los pagos de Tilopay y Yappy confirman el pedido y registran el cobro,
   pero la factura la hace el equipo («por facturar»); el correo al cliente sale con la factura pagada. Lo decide la
   gerencia con la contadora. **Desde el 2026-12-01 (en la rama)**, si se enciende, el cliente recibe un solo correo
   (el de D'CASA «al pagar») y la entrega solo sale si lleva productos.
2b. **Unir y desplegar el arreglo del «¡Vaya!»** (PR #143 + el cierre de uno solo a la vez, CONTEXTO_AGENTICO
   incidente 8): necesita el «sí» de la gerencia y el repositorio público un rato.
4. Pedirle a Tilopay por escrito de dónde sale el prefijo de la cuenta y si `consult` lo aplica solo (TILOPAY.md §8.4).

## Estado al 2026-11-29 (cierre): desarrollo de D'CASA CERRADO

La gerencia cerró el desarrollo el 2026-11-29: **no hay más despliegues previstos**, el repositorio es **privado** y las actualizaciones automáticas están apagadas (sin `.github/dependabot.yml`).
Producción: `56e4a0b1a0b0` (ubicación exacta incluida; Juan desplegado). **Pendientes anotados (nadie los tiene en marcha):**
1. **Volver a medir los km de la tabla de envíos sin corredores** (se midieron en carro, por corredores; los choferes no los usan). Necesita `envios-dcasa.html` de Gerencia y una clave temporal de Routes API; método en `docs/ENVIOS.md` de Baby Caleb, «Medir el archivo para otro punto de salida». La tarifa ya está **aprobada por Gerencia** (comprobado en el sistema el 2026-11-29) con esos km medidos por corredores: al volver a medir, los precios pueden cambiar y la tarifa vuelve a revisión.
2. **Google en cuenta de pago y límite diario:** la cuenta está en prueba gratis y, si la prueba termina sin activar la cuenta de pago, el mapa deja de funcionar; en prueba Google no deja poner el límite diario de cuota (propuesto 300 por API, para quedar bajo las 10.000 gratis al mes; confirmar la cifra en la página de precios); se pone al activar la cuenta completa. Presupuesto de 20 USD/mes con avisos ya puesto.
3. **`puente-wa`:** su cambio de ubicación compartida (WhatsApp por QR) no se desplegó: ese canal no está configurado en producción (faltan `PUENTE` y `WA_TOKEN`); desplegarlo cuando se configure.
4. **Pruebas en vivo de los canales** con celulares reales (WhatsApp oficial, Instagram, Messenger, Telegram) y con 3 o 4 personas que nunca compraron en línea.
5. Escribir en la base de conocimiento de Juan lo de la ubicación (hoy sabe usar las herramientas, no explica con palabras propias).
6. **Repositorio privado, plan gratis de GitHub:** ignora los secretos de los *environments*; un arreglo urgente en producción pide plan de pago o volver público el repositorio un momento (confirmar en la cuenta).
7. Las dos pruebas visuales rojas de `website_dcasa` (portada a 390 px y texto de ayuda del buscador a 360 px) ya estaban en `main`.

## Estado al 2026-11-29: ubicación exacta de entrega EN PRODUCCIÓN (`56e4a0b1a0b0`, PR #139; Juan desplegado)

- **Hecho el 2026-11-29:** mapa, QR del chofer y avisos en producción; el mapa de Google carga. **Falta:** probar en vivo con el celular (WhatsApp oficial, Instagram, Messenger, Telegram); el puente de WhatsApp por QR (hoy sin configurar en producción); el límite diario de Google; volver a medir los km sin corredores; escribir en la base de conocimiento de Juan lo de la ubicación. Detalle de lo que sigue pendiente, más abajo.

## Estado al 2026-11-27: ubicación exacta de entrega (historial: así estaba antes del despliegue)

- **Fase 1 (aprobada el 2026-11-26): dejar D'CASA al nivel de Baby Caleb en ubicación y envíos.** El cliente marca su casa en un mapa (checkout, «¡Gracias!», página del pedido, enlace por el chat),
  el precio del envío sale del punto, el comprobante y la nota de entrega llevan un QR para el chofer y hay dos avisos encendidos (pedir la ubicación al confirmar y «Sale hoy»). Detalle en
  [UBICACION.md](UBICACION.md); diseño y plan en `superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md` y `superpowers/plans/2026-11-26-ubicacion-dcasa-plan.md`; estado vivo en `superpowers/ESTADO.md`.
- **Falta, en este orden:** (1) capturas antes/después (computadora y celular, datos de prueba) para Gerencia y su «sí» al diseño; (2) las claves de Google (`GOOGLE_MAPS_CLAVE_NAVEGADOR`,
  `GOOGLE_MAPS_CLAVE_SERVIDOR`) en el Worker `dcasa-staging` y luego en `dcasa`, **nunca por el chat**, con la restricción de la del navegador a `dcasapty.com/*`, `www.dcasapty.com/*`,
  `staging.dcasapty.com/*`, `dcasa.dcasapty.workers.dev/*` y `dcasa-staging.dcasapty.workers.dev/*` (**creadas y guardadas como secretos en `dcasa-staging` el 2026-11-27**, con las restricciones revisadas; en `dcasa` de producción aún no; el mapa real **sigue sin probarse** hasta que staging tenga el código y se reinicie). Proyecto de Google «DCASA» con presupuesto de 20 USD/mes y avisos al 50, 90 y 100 %. **Pendiente: el límite diario de 500 por API**: Google no lo deja cambiar durante la prueba gratis; se pone al activar la cuenta completa (decisión de la persona responsable y su jefe, es cuando la tarjeta cobra de verdad); (3) con el «sí» explícito, CI a staging y
  comprar de verdad en staging (mapa con la clave, punto lejano «Fuera de nuestra lista», comprobante y QR); (4) producción por la receta, con el «sí» de Gerencia a las capturas.
- **Pendiente, fuera de este encargo: volver a medir los km de la tabla de envíos sin corredores.** La tabla actual se midió en carro, por corredores (autopistas de peaje), y los choferes de D'CASA no los usan. Necesita el
  archivo `envios-dcasa.html` de Gerencia y una clave temporal de Routes API; el método está en `docs/ENVIOS.md` de Baby Caleb, «Medir el archivo para otro punto de salida». Los enlaces de Waze y Google
  Maps **no** se afirma que eviten peajes: cada chofer activa «Evitar peajes» en su teléfono.
- **Así estaba el 2026-11-27 (ya no):** la tarifa de envíos seguía «en revisión» y el mapa decía «por cotizar». El 2026-11-29 figura **aprobada por Gerencia**.
- **Privacidad:** se guarda el punto exacto de la casa (cambia la regla del issue #25) y la política de privacidad ya lo dice; el modelo de IA no recibe el punto, Google sí.

## Estado al 2026-11-22

- **Nuevo (pedido del jefe, 2026-11-22): «Rotación» del inventario.** Qué productos no se mueven (30, 60, 90, 180 días o más sin vender), cuánto capital hay parado,
  ancla, cobertura, simulación de rebaja y Excel. **EN PRODUCCIÓN desde el 2026-11-23 00:28 UTC (`39ae8f26b178`, PR #131).** Detalle en [ROTACION.md](ROTACION.md). Pendiente de respuesta: los
  cortes (30, 60, 90, 180), el «llegó hace poco» (30 días, con pedidos que tardan 3 a 4 meses) y qué hacer con lo parado (rebaja, combo o dejarlo).
- **Nuevo (2026-11-22, de la dueña): «Movimiento» (comparar periodos).** Lo que más y lo que menos se mueve, comparando dos periodos (7 a 90 días, este mes, el mes pasado o fechas; contra el de justo
  antes, el año pasado o fechas): qué subió, bajó, se enfrió o está quieto, con unidades, pedidos, cuántos días alcanza lo que hay, gráfica, Excel y «Crear campaña con los primeros 8» (Camila),
  para decidir qué anunciar en publicidad y redes. **EN PRODUCCIÓN desde el 2026-11-23 00:28 UTC (`39ae8f26b178`, PR #131), en el mismo lote que Rotación.** Detalle en [MOVIMIENTO.md](MOVIMIENTO.md).
- **Nuevo (pedido del jefe, 2026-11-22): «Margen y rotación» dentro de Rotación.** Cuatro listas que cruzan lo que se vende con lo que deja cada venta (*Estrellas*, *Venden mucho, dejan poco*,
  *Buen margen, se mueven poco*, *Ni se mueven ni dejan margen*); los cortes son la mediana de la propia tienda y la pantalla los escribe; solo Gerencia y administradores (usa el costo). **EN PRODUCCIÓN
  desde el 2026-11-23 00:28 UTC, en el mismo lote** que Rotación y Movimiento (la dueña vio las capturas y dijo «pásalo a staging» y «si pasa staging, pásalo a producción»). Detalle en [ROTACION.md](ROTACION.md) (punto 7).
  **Falta del pedido del jefe:** mejorar las mediciones del Inicio (Dashboard): idea, «Lo más vendido» con su cambio contra los 30 días anteriores y una tarjeta de «parado 90 días o más» que abra Rotación.
- **Lunes 2026-11-23 (de la dueña):** las claves de Tilopay y de Yappy Comercial en Cloudflare (nunca por el chat). (El «sí» de los cierres R9 ya lo dio el 2026-11-23 y viajaron en el mismo lote.) Luego, el informe
  para los jefes de todo lo hecho (con «Forma de pago» y su Excel, y lo más movido y lo más quieto, ya con Rotación).
- **Programa de vendedores: rediseño PENDIENTE de las respuestas de la dueña (no olvidar; ella lo pidió el 2026-11-22).** Su idea: que el cliente que usa un código de vendedor reciba un descuento (para que tenga razón de usarlo),
  un **descuento por vendedor** que Gerencia fija (o ninguno), una **casilla en cada producto** «Entra al programa de vendedores» (si no tiene costo y precio, no entra; solo Gerencia ve el margen que quedaría) y que los productos ya
  con descuento no entren. Preguntas abiertas: (1) ¿tasa completa a los clientes que repiten? (propuesta: un interruptor para Gerencia «tasa completa a clientes que ya compraron: sí/no»); (2) ¿se mantiene el vínculo de 12 meses o solo
  cuenta la venta donde ponen el código?; (3) ¿qué descuento máximo no debe dejar pasar el sistema?; (4) ¿tratar como «con descuento» cualquier línea que ya traiga otro descuento (la promoción la da la caja a mano)? Y: ¿se empieza por la
  cotización de la tienda y el enlace de la web después? **Se construye solo con su «sí» y con capturas antes de producción** (toca dinero y la ficha del producto). El simulador privado («¿Nos conviene?») sirve para decidir. Hoy rige lo de
  [VENDEDORES.md](VENDEDORES.md): el código no da descuento; el canje de externos y el efectivo siguen apagados hasta el dictamen del abogado y la contadora.
- «Operación Sun Tzu» (estrategia frente al competidor, con el plan «Caballo de Troya» por diseñar): documento **privado en Claude Docs**, no va al repositorio.

## Estado al 2026-11-23

- **En producción desde el 2026-11-23 00:28 UTC: `39ae8f26b178`** (PR #131, squash `9e6b76df`, CI/CD #3 de la tanda — run 45078483833, Desplegar a `production` run 45087461624, digest
  `sha256:a86b76f9…e6338`): **Rotación, Movimiento y Margen y rotación** (pantallas nuevas de Inventario, atajo «Rotación» en el Inicio, modo oscuro, Guía y herramientas de Brian
  `rotacion_de_inventario` y `comparar_movimiento`) **y los cierres R9-1 a R9-5 de los permisos del pago en línea** (Tilopay y Yappy siguen apagados). Salud: `{"ok": true, "version": "39ae8f26b178",
  "base_al_dia": true, "humo": "ok"}`. Revisión independiente previa: sin fuga de dinero; cuatro importantes arreglados antes de subir (ver CONTEXTO_AGENTICO).
- Antes: **`f81d669d4ca4`** el 2026-11-21 02:24 UTC (PR #130, squash `d3349ed1`, CI/CD #383, Desplegar #78, digest
  `sha256:706e7954…`): «Forma de pago» en facturas, ventas por día, carrusel configurable, Andrés ampliado, rediseño de la pasarela, legibilidad
  y retoques, que la dueña aprobó. **Tilopay y Yappy directo están instalados y apagados; la comisión web no tiene versión de reglas (solo
  mide).** Antes: `d2ba8caf` (2026-11-18).
- **Falta, en este orden:** (1) ~~llevar a producción los cierres R9-1 a R9-5~~ **hecho el 2026-11-23** (cuentan como requisito cumplido antes de encender cualquier pago). (2) Lo que depende de
  otros: claves de Tilopay y Yappy en Cloudflare (nunca por el chat), el programa de pruebas de Yappy y la compra de ensayo, las respuestas de Yappy y
  Cloudflare (YAPPY.md §15), la política de privacidad (§16), las decisiones **R7-4 (Nómina confirma cobros) y R7-7 (rastro del botón de Caja)**,
  aceptar el límite R8-3 (un cobro suelto del mismo cliente manda el aviso a revisión humana), las cifras de la comisión web y su tratamiento contable.
- **Para los jefes:** el informe de ChatGPT quedó contrastado con el código (CONTEXTO_AGENTICO); hay tablero y un audio/video de 38 minutos con
  voz gratis. **La dueña ya se lo envió a los jefes con la voz gratuita (2026-11-23): la voz profesional queda descartada; no se genera.** **Por comprobar en vivo:** CRM automático y cotizaciones sin vincular,
  111 frente a 93 cotizaciones, margen de octubre y los $44.96 de IA.

## Estado al 2026-11-17

- **Lo último en producción: la segunda entrega completa** (2026-11-18, CI/CD 380 y Desplegar Juan 29,
  `app_version` `d2ba8caff071`, PR #128): Andrés mejor vendedor, notas de voz, micrófono del chat, «Armar
  combo» con los precios de verdad y la regla «un premio nunca sale más caro». Antes, la portada nueva
  (2026-11-17, CI/CD 377, PR #127) y el Black Friday (2026-11-16, Desplegar 77 y Juan 28).
- **Producción funciona desde el 2026-10-13** y **`dcasapty.com` (y `www`) apunta al sistema nuevo desde el
  2026-10-27** (Desplegar 31). Odoo y el borde: **Desplegar 76** (15 nov, PR #122: bandas en azul noche, pie claro, menú sin «Escríbenos», sección de contacto y el carrito en el chat de la tienda; antes, Desplegar 75 (15 nov, PR #121: la portada v3, con secciones compactas, el carrito como ícono, la paleta nueva y la barra del chat de vidrio; antes, Desplegar 74 (15 nov, PR #120: Brian siempre activo de noche, con dos interruptores); antes, Desplegar 73 (14 nov, PR #119: la burbuja de Brian cambia de robot con el scroll); antes,
  Desplegar 72, PR #118: Brian de la tienda, el chat de ventas en la web, y el
  lote 2 de la web: horario, mapa y opiniones; antes, Desplegar 71, PR #117: avisos de Telegram ordenados con la noche sin clientes, lote 1 de
  la web, «Busca con una foto», el robot como ícono de Brian y el horario de la tienda; antes, Desplegar 70, PR #116:
  comentarios de Instagram y Facebook, apagados; antes, Desplegar 69, PR #115: Juan ya no dice «no lo manejamos» de lo que no está publicado; antes, Desplegar 68, PR #113: Juan cotiza envíos con la promoción, reparto justo y Costos de IA con «Pagar»; antes, Desplegar 67, PR #112: el modo oscuro; el 11 nov, Desplegar 66 con
  entregas igual que Bodega y «Más datos», y antes, Desplegar 65 con el Inicio nuevo, el celular al entrar y la caja del chat, y Desplegar 64 con
  los 21 arreglos de la auditoría visual). Juan: **Desplegar
  Juan 27** (15 nov, PR #120: `avisar_cerrado`; Juan 26, 14 nov, PR #118: Brian de la tienda, `POST /tienda/v1/mensaje` y el Durable Object `TiendaSesion`;
  Juan 25, 14 nov, PR #117: `sin_leer` con su motivo, el comprobante solo si es un pago hecho y la foto de la tienda;
  Juan 24, 13 nov, PR #116; Juan 23 trajo «no lo manejamos» y Juan 22 la segunda puerta de Instagram, apagada). La **versión estable 4** es la anterior (Desplegar 63 + Juan 20)
  ([VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md)). El contenedor instala 31 de los 32 módulos de `addons/` (todos
  menos `dcasa_fe_pa`, a propósito); desde Desplegar 72, 32 de 33 (entró `dcasa_brian_tienda`).
- **⚠ Messenger e Instagram NO les llegan a los clientes (descubierto el 2026-11-12):** solo a cuentas con papel en la
  app (la app «D'CASA Juan» no tiene la aprobación de Meta). Ver «Lo que sigue» (punto 00) y JUAN_CANALES §3.
- **Juan atiende WhatsApp (API oficial de Meta), Messenger e Instagram** (estos dos, solo a cuentas con papel en la app: ver arriba), con fotos en los tres, y Telegram. WhatsApp
  desde el 2026-11-02 (el 131070 del 9 y 10 nov se resolvió con «redireccionar conversación» a «D'CASA Juan»);
  Messenger desde el 2026-11-09; Instagram desde el 2026-11-10 (por la página, misma app y llave). El puente de
  WhatsApp por QR (`puente-wa/`) **nunca se desplegó** a producción. Ver [JUAN_CANALES.md](JUAN_CANALES.md).
- **Enlace para choferes:** encendido por la dueña el 2026-11-11 ([ENVIOS.md](ENVIOS.md)).
- **Sofía, la asistente del CRM**, está en producción desde el 2026-11-05 ([SOFIA.md](SOFIA.md)).
- **El correo a clientes (Resend) está encendido** desde el 2026-10-27 ([CORREO.md](CORREO.md)).
- Lo último que entró (noviembre): Valor del inventario y cobrado por forma de pago; medios, Origen y cotizaciones que
  vencen solas en Conversaciones; tres paneles en el Inicio; reparto solo a vendedoras activas; clientes repetidos
  («Es esta persona»); tasa de cierre en el Resumen de Juan; Sofía. Detalle en la bitácora.

## Lo que sigue, en orden

> **El orden de hoy está arriba** («Estado al 2026-12-11 (noche)»). Lo que sigue es el orden del 2026-11-20 y puede estar atrasado: antes de actuar sobre un punto, confirmar su estado en la bitácora de LEEME_PRIMERO y en el documento de su tema.

**0. SUBIR LA RAMA UNIDA (2026-11-20).** Facturas con «Forma de pago» y Exportar, ventas por día, carrusel y Andrés ampliado, Tilopay y
la comisión web están en `claude/merge-rama-to-main-ty3koz` con sus revisiones independientes hechas (la de la comisión, segunda
vuelta en curso). Subir con la receta de LEEME_PRIMERO §3: Tilopay **apagado** y la comisión **sin versión de reglas**.
Después, y solo con lo que va aquí:
- **Tilopay a staging** con las claves de la cuenta de pruebas de Tilopay (`tilopay.com/developers/registro`), cargadas por la
  dueña en Cloudflare (nunca por el chat) con `TILOPAY_ENTORNO=prueba`; una compra de ensayo; pedirle a Soporte de Tilopay que
  registre `https://dcasapty.com/payment/tilopay/webhook`, la vigencia de la página de pago y los datos de `docs/TILOPAY.md` §8.
  **No cobrar de verdad** hasta cerrar la lista de `docs/TILOPAY.md` §9.1.
- **Yappy directo** (cuando la dueña diga que sí a las capturas y pase la revisión): cargar en Cloudflare, en staging, `YAPPY_ID_COMERCIO`,
  `YAPPY_CLAVE_SECRETA` (se ve **una sola vez** en Yappy Comercial; se pega directo, nunca por el chat) y `YAPPY_DOMINIO` (letra por
  letra como se escribió en Yappy Comercial); pedir a `botondepagoyappy@bgeneral.com` el acceso al programa de pruebas y las
  preguntas de `docs/YAPPY.md` §8 (validez del token, `Bearer`, `paymentDate`, reintentos del aviso y su código de respuesta,
  IPs de origen, campo del código de error); una compra de ensayo; conciliar a diario contra el reporte de Yappy Comercial.
  **No cobrar de verdad** hasta cerrar la lista de `docs/YAPPY.md` §7 y §12. La contadora decide el tratamiento de la comisión de
  Yappy (no está modelada). Revisar a Juan cuando se encienda (`docs/YAPPY.md` §11).
- **Comisión web:** Gerencia define porcentaje, tarifa fija, quiénes reciben y las fechas de pago desde Ajustes; la contadora
  documenta el tratamiento (no es salario, sin descuentos de planilla). Decisiones abiertas: limitar el pago por código VEN a vendedores
  externos, y afinar el «caso gris» de Andrés (la vendedora que solo confirma). Ver `docs/COMISION_WEB.md`.
- **Confirmar** que el parámetro `web.json.enabled` no está puesto en producción (la ruta `/json/1/…` del núcleo pide el permiso de
  exportar pero no el límite por modelo).
- **La contadora** revisa el diario bancario «Tilopay» (código `TLP`) y su cuenta, que se crean al desplegar aunque el proveedor siga
  apagado, y decide si un cobro conciliado con el extracto debe contar con el diario del banco en «Forma de pago»
  (`docs/CONTABILIDAD.md`).
- **Plan futuro:** factura de emergencia sin conexión, un solo archivo HTML (issue #129).

**LA PORTADA NUEVA YA ESTÁ EN PRODUCCIÓN** (2026-11-17, ejecución 377 de CI/CD a mano desde `main`, squash
`447d6efe`, PR #127). El hero es un fondo en movimiento: las fotos del catálogo a pantalla completa, en orden al azar,
con fundido y zoom lento, sin mandos ni nombres, y el contraste resuelto en azul de marca (la dueña eligió la opción 5
de cinco). Comprobado en vivo en computadora y en celular. Subió en una rama aparte (`claude/portada-solo`, sacada de
`main`, solo `addons/website_dcasa/`), así que **no arrastró** el resto de la segunda entrega.

**Pendiente que salió de ahí:** el contrato visual del panel de Juan falla a 390 px (`panel-lista-390` 7,7 % y
`panel-conexiones-390` 13,7 % de píxeles distintos). Viene de `main`, no de la portada. Hay que mirar si es un cambio
a propósito al que le faltó regenerar las referencias o una falla de verdad en el celular.

**EL BLACK FRIDAY YA ESTÁ EN PRODUCCIÓN** (2026-11-16, Desplegar 77 y Juan 28; PR #126, squash `a904ec65`,
`app_version` `26b357d3bd51…`). La campaña del sitio desde el panel, los combos inamovibles con la regla del par y el
chat de la web como Andrés. Comprobado: salud sana, portada, `/promociones` en 404 mientras no haya campaña y el chat
diciendo «Hola, soy Andrés». **Falta que el dueño cree la campaña** (los pasos están en `historico/RESUMEN_NOCHE_2026-11-16.md` (antes `RESUMEN_PARA_LA_DUENA.md`, en la raíz) y
en el plan): el Black Friday es el **viernes 27**.

**DECIDIDO (la dueña, 2026-11-17): «avisarle y no dejar canjear».** Era el bloqueante que frenaba la segunda
entrega: un premio de puntos podía tirar la compra por debajo del mínimo de la promoción de envío y hacerle perder el
envío gratis (carrito de $205 sin ITBMS, premio de $10 → la compra queda en $195.65 y paga $45 de envío: gastaba
puntos para pagar más). **Ya está programado, probado y revisado** (ver la bitácora del 2026-11-17 y
[SOCIOS.md](SOCIOS.md)): si lo que pagaría de envío iguala o pasa lo que le descuenta el premio, se le avisa con las
dos cifras y no se canjea; si el premio descuenta más de lo que perdería, se deja pasar porque ahí sí le conviene
(eso lo decidí yo y se le dijo). Cubre el carrito web y el mostrador, y al quitar un premio la promoción del envío se
vuelve a ofrecer.

**La segunda entrega YA ESTÁ EN PRODUCCIÓN** (2026-11-18, CI/CD 380 y Desplegar Juan 29). Lo que dejaron sus
revisiones y sigue abierto, sin bloquear nada:

- *Menores que siguen abiertos:* `/carrito/envio` acepta cualquier `lugar_id` sin que Andrés lo haya cotizado; dos
  `GET` escriben en la base; el mismo canje puede quedar en dos ventas abiertas; y el carrito sigue ofreciéndole al
  socio premios que el servidor va a rechazar (el aviso llega después del clic, no antes).
- *(Los tres «importantes» de esta lista —el total negativo en el mostrador, la guardia del Worker con «ok?» y el
  premio viajando al chat— se arreglaron el 2026-11-17; ver la bitácora.)*

**Ya arreglado el 2026-11-17** (en la rama, sin subir, a la espera de la decisión de arriba):

- La pantalla **«Armar combo»** ya muestra los precios de verdad: `precio` es lo que la pieza cuesta suelta ese día y
  `precio_linea` lo que se cobra en el combo (238 pruebas en verde).
- El **total negativo en el mostrador**: la guarda del premio pasó a `_aplicar_en_venta` (los dos caminos) y
  `action_confirm` tiene una última red.
- La **guardia del Worker**: ya no se salta escribiendo «…ok?» sin abrir la pregunta, ni poniendo una pregunta en medio.
- El **premio de Socios** ya no viaja al chat entre los productos: va en «extras», con el envío.
- **PR de Dependabot #98 unido** (parches de `@ai-sdk/*` y `ai` en `juan/`): CI completo en verde y revisado que los
  cambios de comportamiento del registro tocan APIs que Juan no usa. **No cambia producción hasta el próximo
  «Desplegar Juan».**

Queda del Black Friday, anotado y sin bloquear:

- La web y Juan publican la línea de combo escrita en el Excel («Combo con colchón $649.99»), un texto que nadie
  recalcula y que puede no coincidir con lo que cobra la cotización. Viene de antes.

0000000. **Primero termina el 000000 de abajo (Black Friday). Después, la siguiente ronda que pidió la dueña, con su plan
        escrito en [PLAN_ANDRES_VOZ_PORTADA.md](PLAN_ANDRES_VOZ_PORTADA.md).**
        Andrés como vendedor (carrito siempre a mano en el chat, envío en la cotización, reacción al quitar o vaciar,
        cambiar cantidades conversando, vitrina ordenada), notas de voz para Andrés y Brian sin guardar el audio, y la
        portada (hero en carrusel con camas propias y una sección «de cine» tipo PanaClaw).

000000. **Black Friday (viernes 27 de noviembre) y «Andrés»: listos en la rama, sin subir a producción.** La sesión se
       pausó el 2026-11-16 por el límite de uso. El código está en `cae5e57` (la rama tiene después solo commits de
       documentos). Hecho: la campaña del sitio desde el panel, el chat de la tienda renombrado a Andrés, las pruebas
       nuevas y **tres vueltas de revisión adversarial** sin bloqueantes (el detalle de lo que quedó sin hacer está en el
       plan). Pruebas locales del 2026-11-16 (`dcasa_test_bf4`, con el código de `11f9822`): 827 de 827 en verde. **Para terminar, en orden** (el paso 0 de
       [PLAN_ANDRES_VOZ_PORTADA.md](PLAN_ANDRES_VOZ_PORTADA.md) trae los comandos):
       0. **Antes de nada: los combos son inamovibles** (la dueña, 2026-11-16). En un combo armado cama + colchón, la
          campaña no rebaja nada. Hay que dejar un interruptor para permitirlo, apagado. Es el paso 1 del plan; toca
          dinero, así que lleva revisión adversarial.
       1. Correr otra vez las pruebas locales: `website_dcasa`, `dcasa_tienda_borde`, `dcasa_brian_tienda`,
          `dcasa_conversaciones` (las clases de precios), `dcasa_socios`, `dcasa_abonos` y `dcasa_meta_catalogo`, más
          `cd juan && npm test && npm run typecheck`.
       2. CI con staging en la rama, PR `[skip ci]`, squash, **Desplegar** con `respaldo_previo` y **Desplegar Juan**
          (cambió `juan/src/tienda`).
       3. Confirmar que el chat saluda «Hola, soy Andrés» y que /promociones da 404 mientras no haya campaña.
       4. Avisarle a la dueña y explicarle los pasos del panel (están en el plan). Hay que dejarlo en producción con días de
          margen antes del 27, para que alcance a marcar los productos.
       Preguntas abiertas para ella:
       - **I6.** ¿El precio de campaña vale también en la tienda física, o solo en la web? Hoy vale en todos lados.
       - **Ya decidido:** los combos son intocables, porque son una promoción permanente. La línea del combo sale
         siempre con su precio de siempre (cambio del 2026-11-16, en la rama).

00000. **Portada v3: en producción desde el 2026-11-15, 08:3x UTC** (Desplegar 75, PR #121; aprobada por la dueña con
       capturas: «apruebo todo, despliégalo todo cuanto antes»; comparación <https://claude.ai/artifact/XQti28eQjFLDzT1Z9CpsRH>).
       Secciones que caben en una pantalla, categorías con «N productos», carriles en una fila con flechas, carrito como
       ícono, «Quedan pocas» / «Agotado» con la regla de la ficha, hueso #F6F5F2 y la barra del chat de vidrio. Falta que
       la dueña lo mire en su iPhone. Ideas para ofrecerle: «Lo más buscado» con lo que tiene existencia primero y Black
       Weekend con el carril nuevo (detalle en la bitácora, 2026-11-15 (2)).

0000. **Brian de la tienda y lote 2 de la web: en producción desde el 2026-11-14, 07:46 UTC** (Desplegar 72 y Juan 26;
      la dueña: «vamos a subirlo lo antes posible»). Módulo nuevo `dcasa_brian_tienda` (chat de ventas en la web con el motor de Juan,
      ver [BRIAN_TIENDA.md](BRIAN_TIENDA.md)) y, del lote 2, el horario en Visítanos y el pie (sale de Ajustes de
      Juan), el mapa de Google con permiso de cookies y las opiniones de productos aprobadas por Gerencia. Orden:
      **Juan antes que Odoo** (el Durable Object `TiendaSesion` es la migración v2 del Worker). Falta que la dueña lo
      pruebe en su celular y diga qué le parece. Después:
      - **Antes del 1 de diciembre: «Por pagar a Meta» en el cambio de mes** (revisión adversarial, tercera vuelta):
        lo que Brian de la tienda gasta en Meta después del último pago se pierde si el pago siguiente cae en otro mes
        (el Worker solo da el mes en curso; la pantalla ya dice que la cifra es un mínimo). Arreglo: una foto diaria de
        lo que lleva la tienda en Meta, como `dcasa.juan.costo.dia`, o que el Worker mande también el mes anterior.
        Prueba del revisor guardada en la carpeta de trabajo de la sesión (`pendiente_meta/`): pasarla al módulo.
        Solo importa si Juan usa el modelo de Meta.
      - **Turnstile en el chat de la tienda** antes de anunciarlo en grande (el código ya lo soporta: falta crear la
        llave en Cloudflare y ponerla en el sitio). Sin él, unas pocas redes pueden agotar el tope del día de Brian (no
        el dinero: el tope de 30 USD aguanta).
      - **Comedores:** Brian dice «Comedores no los manejamos» (no hay comedores publicados). Confirmar con la dueña.
      - **Herramientas del Brian del panel** para lo nuevo: `resumen_de_brian_tienda` (gasto, presupuesto y estrellas) y
        opiniones por aprobar.
      - **Tilopay** (la semana del 2026-11-16): pasarela de pago con todos los métodos que tenga activos (Visa,
        Mastercard, «Pase U», Yappy). Odoo no trae proveedor de Tilopay: hay que hacerlo; las claves solo en
        Cloudflare, nunca en el chat.
      - **Search Console:** la dueña pedirá ayuda para dar de alta el sitio (pasos para el jefe).
      - **El mapa:** el borde solo manda `frame-ancestors 'self'` (no `frame-src`), así que el `iframe` de Google no se
        bloquea; comprobarlo en producción con el permiso de cookies aceptado.
      - **«Tu compra lista»** (de la cotización de WhatsApp al carrito con un código o enlace, con lista de deseos):
        borrador de diseño hecho en la sesión del 2026-11-13; esperar el informe de la comparación con Carbone y las
        decisiones de la dueña.
      - **Fotos y medidas de los productos:** las sube Marketing.

00. **Messenger e Instagram para todos los clientes** (la dueña, 2026-11-12, con el diagnóstico de un amigo y de otro
    Claude: los mensajes de clientes reales nunca llegan; solo los de cuentas con papel en la app). Plan:
    - **Messenger:** el único camino es la revisión de la app de Meta (acceso avanzado de `pages_messaging`,
      `pages_manage_metadata`, «Business Asset User Profile Access») con el **negocio verificado**, y la app «En vivo».
      Antes: revisar a qué portafolio pertenece la app (si es el de la agencia Juancito Ads, pasarla al de D'CASA).
    - **Instagram:** probar primero «Instagram API con inicio de sesión de Instagram» con la cuenta propia de D'CASA
      (según Meta, si la app solo sirve la cuenta propia basta el acceso estándar, sin revisión; hay fuentes que dicen
      lo contrario y el amigo de la dueña lo logró así con otro cliente). Pide en Juan una segunda llave (`IG…`, se
      renueva cada 60 días) y la clave secreta de la app de Instagram. Si no alcanza, va en la misma revisión de la app.
      **En producción desde Juan 22, apagada:** falta que el jefe siga JUAN_CANALES §3b y pruebe con una cuenta SIN papel.
    - **Comentarios: en producción desde Desplegar 70 y Juan 24, apagados** (JUAN_CANALES §3c). Los avisos de
      comentarios piden acceso avanzado por las dos puertas (también por inicio de sesión de Instagram): hasta la
      revisión de la app solo llegan los de cuentas con papel. Falta: que el jefe marque `feed` (página) y `comments`
      (Instagram) en la app; que la dueña los encienda y pruebe con su cuenta; pedir `pages_manage_engagement`,
      `pages_read_engagement`, `pages_read_user_content` e `instagram_manage_comments` /
      `instagram_business_manage_comments` en la misma revisión que Messenger.
    - **Paquete para la revisión de Meta** (textos de cada permiso y guion del video): ofrecido a la dueña el
      2026-11-13; base en el borrador de permisos de la sesión y JUAN_CANALES paso 9.
    - **Alternativas investigadas el 2026-11-15** (OpenReply, MCPs de Instagram y otros repos; detalle en la bitácora de
      LEEME_PRIMERO): ninguna quita la revisión de Meta. La única pista es **Zernio**, un proveedor con su propia app de
      Meta (sin verificar para Instagram y Messenger; los mensajes pasarían por un tercero). Espera la decisión de los
      jefes; la prueba barata es conectar una cuenta de Instagram sin papel a una cuenta gratis de Zernio.
0. **Envíos de Juan, reparto justo de chats y Costos de IA con «Pagar»** (2026-11-12): ver la bitácora. (Los colchones
   ya están publicados, 2026-11-13.) Falta de la dueña: revisar en Envíos › Lugares (filtro «Por revisar (Gerencia)») los lugares agregados a mano, para que Juan
   dé su precio; archivar la nota de la promoción de noviembre en el Conocimiento el 1 de diciembre; preguntar a la
   contadora si el envío lleva ITBMS.

000. **Panel renovado (2026-11-11): todo lo aprobado está en producción (Desplegar 64, 65, 66 y 67, este último el
     modo oscuro).** Detalle y citas de la dueña en la bitácora de LEEME_PRIMERO
     (entradas del 2026-11-11 (2) y (3)). Informe de la auditoría: <https://claude.ai/artifact/QN3GPdAtm7nKxQtu9X64MP>.
     - **En producción:** Desplegar 64 (PR #109: 21 arreglos de la auditoría) y **Desplegar 65** (PR #110: el Inicio
       nuevo con accesos del celular en tres tamaños; el Inicio ya no queda en blanco al entrar; el menú del celular
       es una sola lista; «atrás» dentro del chat vuelve a la lista; la caja de responder del celular de 215 a 111 px;
       la lista de chats entera en tableta). **Falta que la dueña lo pruebe en su iPhone** y diga si el blanco
       desapareció del todo.
     - **También en producción, Desplegar 66 (PR #111):** «Entregas pendientes» del Inicio igual que «Bodega» (con el
       renglón de las que esperan pago) y «Más datos» plegable en la cotización.
     - **Modo oscuro gris («estilo Cubase»), opcional por persona:** **en producción, Desplegar 67 (PR #112)**,
       aprobado por la dueña («Si me gusta, apruebo el modo oscuro para producción»). El claro no cambia. Preguntas abiertas para ella en la bitácora (interruptor en el menú del celular, por usuario o por
       navegador, seguir el modo del teléfono).
     - **Más adelante (van con el diseño nuevo o son de Odoo):** gráficas de Odoo en el azul de D'CASA; tablas
       dinámicas en el celular; listas estiradas en 1920 px; títulos de las pantallas propias en la barra del celular;
       la tarjeta «Instale Odoo» y OdooBot; «Manual Payment» (dato: se cambia en Ajustes); en tableta parada
       (768–991 px) el menú sigue siendo el de Odoo (íconos arriba) y el botón de Brian tapa «Enviar» del chat.
     - **Versión estable:** Desplegar 67 es más nuevo que la estable 4. Cuando lleve unos días sin dar guerra, nombrar
       la estable 5 (pedirle el «sí» a la dueña, como la vez pasada).
1. **Camila (mail marketing)** ([CAMILA.md](CAMILA.md)): etapas 1 y 2 **en producción** desde el 2026-11-06 (Desplegar
   52 y 54, con Juan 7). La clave de campañas ya está y Odoo la tomó (Desplegar 53). Nada sale sin que alguien de
   Marketing o Gerencia apruebe la campaña. Falta de la dueña: la primera campaña y confirmar el «Sí, quiero» de dos
   toques. **Etapa 1b** (la lista crece sola: se activa al agregar el correo y se quita con un «no», CAMILA.md §1c):
   **en producción** desde el 2026-11-07 (Desplegar 58 y Juan 9, con dos revisiones adversariales). **«Abrieron» y
   «Tocaron» en 0** (2026-11-07, CAMILA.md §1d): el remitente propio de las campañas y el aviso de Resend están
   **en producción** desde el 2026-11-07 (PR #95, Desplegar 61). La dueña ya agregó y verificó `novedades.dcasapty.com`
   en Resend (registros puestos solos en Cloudflare) con aperturas y clics encendidos en `links`. Falta de la dueña:
   poner `hola@novedades.dcasapty.com` en «Remitente de las campañas» y probar «Enviarme una prueba» (CAMILA.md §6b). Después: cumpleaños, «tu cotización sigue aquí» y la etapa de la página web.
2. **Brian al día** y la **pantalla nueva de Sofía**: **en producción** desde el 2026-11-06 (Desplegar 57; capturas
   aprobadas por la dueña; Brian con revisión adversarial). Sigue para Brian: los topes de dinero (punto 5).
3. **Que el equipo use lo nuevo** (lo hace la dueña con el equipo; ver «Lo que falta de la dueña»): el Reparto
   «Parejo», el Telegram de cada vendedora, «Revisar ahora» de Sofía y los mensajes de Sofía.
4. ~~**Respaldo de la IA de Juan** y plantillas de WhatsApp~~: la dueña (2026-11-07): «no es una prioridad, con que ya
   esté disponible es más que suficiente; ya eso está resuelto y está bien». Queda anotado por si cambia.
5. ~~**Brian: topes de dinero**~~ (issue #26): la dueña (2026-11-07): «ya pusimos los límites».
6. **Conversaciones: seguimiento por persona** (issue #25): lo que quedaba (aprobado por la dueña el 2026-11-07)
   está **en producción** desde el 2026-11-07 (PR #94, Desplegar 60), con la revisión adversarial arreglada; issue #25
   cerrado. Queda de la dueña: si 6 h de atraso máximo le parecen bien (es un ajuste en Ajustes de Juan).
7. **Contabilidad:** el menú raíz propio «Contabilidad» (reportes, bancos, cierre de mes, en un solo lugar). Las
   **facturas del sistema anterior** dejaron de ser una preocupación (la dueña, 2026-11-07: los jefes están bien con los
   números actuales); el importador queda listo por si algún día hace falta.
8. ~~**Messenger e Instagram**~~: conectados (9 y 10 nov, [JUAN_CANALES.md](JUAN_CANALES.md) §3).
9. ~~**Códigos de barras**~~: la dueña (2026-11-07): «ya solucionamos» (issues #9, #10 y #12, [BARRAS.md](BARRAS.md)).
10. **Envíos:** la calculadora (`dcasa_envios`, [ENVIOS.md](ENVIOS.md)) está **en producción** desde el 2026-11-06
    (Desplegar 50). Sigue: que Gerencia cargue el archivo en Envíos › Tarifa y **apruebe la tarifa** (redondeo,
    viático, honorarios y peaje); después, con su «sí», que Juan cotice y la sección de envíos del sitio (cuando haya
    flota propia).
11. **Siguiente etapa de Sofía:** mensajes con IA y plantillas de WhatsApp para después de 24 horas (sus herramientas
    de Brian, de lectura y «Revisar ahora», ya están en producción).
12. **Privacidad (issues #22 y #23):** borrar la oportunidad junto con la conversación y lo que «Eliminar conversación»
    todavía no borra.
13. **Juan: hallazgos** del issue #24: lo aprobado el 2026-11-07 (eco de Messenger e Instagram, nota de voz que pide una
    persona, transcripción después del anti-spam, reintento del turno, carrera del seguimiento y menores) está **en
    producción** desde el 2026-11-07 (Desplegar Juan 10), con la revisión adversarial arreglada. Quedan tres menores que
    no entraron en esa lista (ver el comentario del issue #24, que sigue abierto por ellos).
14. **CRM, fase 2** (issues #15 a #21): se eligen con la dueña.
15. **Cabos técnicos menores** (sin urgencia):
    - que el respaldo previo de staging despierte el sitio antes de pedir el volcado (el despliegue a staging del CI se
      frenó así tres veces; ver CONTEXTO_AGENTICO › Despliegue);
    - por qué Odoo de producción estaba apagado el 2026-10-23 a las 06:38 UTC si debe estar encendido siempre (sin
      confirmar: registros del contenedor de esa hora);
    - encender la portada guardada en el borde en producción (`tienda` sale «falta»: `TIENDA_FEED_TOKEN` y
      `TIENDA_ESTATICA`, [OPERACION.md](OPERACION.md) › Tienda rápida);
    - velocidad: `/web/image` lee el archivo de R2 antes de contestar «no cambió», el ZIP de comprobantes ocupa la CPU
      mientras se arma (pedirlo fuera de horario) y el costo de lo vendido hoy se busca producto por producto;
    - pruebas de humo a mano después de cada despliegue a producción y una revisión de secretos;
    - una pantalla propia abierta desde antes de un despliegue sigue con el JavaScript viejo y puede romperse con los
      datos nuevos (2026-11-06: Camila en el celular de la dueña, «ctx['d'].proxima.ya», tras Desplegar 54; se arregla
      recargando). Que las pantallas propias avisen «Hay una versión nueva: toca para recargar» cuando cambie
      `APP_VERSION`;
    - ~~los PR de Dependabot abiertos (#7, #78 a #81)~~: aplicados y en producción (PR #88, Desplegar 56 y Juan 8,
      2026-11-06); los PR de Dependabot se cierran solos al ver `main` al día;
    - `abrir` de Bodega no exige pago a una entrega en borrador (hoy no hay entregas de venta en borrador);
    - «Rastrear inventario»: la prueba de la Vendedora con el mensaje exacto y el motivo en el historial del movimiento;
    - «Cobrado» suma `amount` y todo cobro entrante (igual que la Caja de hoy); no hay prueba con costo FIFO;
    - Brian sin huecos: descuentos, facturar desde una cotización, margen por producto, recibir compras (fusionar
      contactos: ya los lista con `clientes_repetidos`; fusionar sigue en la pantalla, a propósito).

**Nombres reservados** (2026-11-06, el jefe): **Daniela, Alejandra y Andrés** quedan para futuras herramientas; se
asignan con la dueña cuando toque (Camila ya es la del mail marketing y la web).

**Sin fecha:** la **puerta del equipo `/master` en producción** (issue #27) queda pendiente, sin fecha: la dueña decide
cuándo, cuando el equipo se haya adaptado ([PUERTA_MASTER.md](PUERTA_MASTER.md)).

## Lo que falta de la dueña

Lo que no es programación. Absorbe lo que seguía vigente de la lista vieja
([historico/PENDIENTES_DUENA.md](historico/PENDIENTES_DUENA.md)).

### Para usar lo que ya está

- **Reparto «Parejo»** (Conversaciones › Reparto, Gerencia): mientras esté apagado, Juan no asigna clientes, y la regla
  de «solo vendedoras activas» y «pasar a otra si no contesta» no corre ([JUAN_ODOO.md](JUAN_ODOO.md) › Reparto).
- **El Telegram de cada vendedora** (para los «Te tocó a ti» y el resumen de Sofía).
- **Sofía:** que Gerencia ajuste los mensajes (CRM › Configuración › Sofía) y que las vendedoras toquen «Revisar ahora»
  y guarden los datos de quienes ya contestaron.
- **Valor del inventario:** cargar el costo de los productos que salen «sin costo» y contar los que salen en negativo.
- **Quien cobra tiene el rol Caja** (Ajustes › Usuarios; sin Caja solo Gerencia cobra). Confirmar que ya se hizo.
- **Bodega y compras:** el rol Marketing a quien corresponda, el tiempo de llegada de cada proveedor (en su precio de
  proveedor) y, si se quieren, las alertas de bodega con sus umbrales ([EXISTENCIAS.md](EXISTENCIAS.md)).
- **QR y código público** en la factura y la cotización (vienen apagados: Ajustes › Empresas › Documentos D'CASA;
  aprobar antes las imágenes) y el **QR de la nota de entrega** (lo lee el panel de Bodega; encenderlo si todavía no).
- **Camila** (cuando entre): crear en Resend la clave de campañas con permiso «Full access» y pegarla como secreto
  `RESEND_CAMPANAS_API_KEY` en el panel de Cloudflare del Worker `dcasa` (paso a paso en [CAMILA.md](CAMILA.md) §6;
  nunca en el chat), revisar la política de privacidad (novedades por correo y Resend) y pedirle a las vendedoras que
  marquen la casilla «Novedades por correo» cuando el cliente diga que sí.
- **Camila, para que «Abrieron» y «Tocaron» cuenten** (cuando entre el remitente propio): en Resend, el subdominio
  `novedades.dcasapty.com` verificado (DNS en Cloudflare con la nube gris) y con **Enable tracking metrics** (subdominio
  `links`, aperturas y clics); después, en Marketing › Camila, el «Remitente de las campañas» con un correo de ese
  subdominio. **No** encenderlo en `dcasapty.com` (las facturas). Paso a paso en [CAMILA.md](CAMILA.md) §6b.
- **Guía:** confirmar las listas «En tu puesto lo que más se usa» (`addons/dcasa_guia/data/guia_roles.json`).

### Decisiones

- Las **cifras** de los topes de Brian (puntos por ajuste, monto de una factura, unidades por ajuste) y del tope mensual
  de gasto de IA.
- **Tarifas de envío** (Gerencia): cargar el archivo en Envíos › Tarifa y aprobar la tarifa.
- **Anuncios en Meta** (catálogo, píxel y ventas reportadas): todo apagado hasta que diga; las decisiones están en
  [META_CATALOGO.md](META_CATALOGO.md) y [META_EVENTOS.md](META_EVENTOS.md) («Decisiones de la dueña»).
- **Segundo factor para todos y apagar la cuenta genérica `admin`** (pregunta I4 de la gerencia, sin respuesta).
- **`app.dcasapty.com`** (el sistema anterior) sigue vivo hasta que la dueña diga.
- **El repositorio es público** desde el 2026-10-13: volverlo privado al terminar el lanzamiento, o borrar del historial
  de Git la factura de un cliente que se quitó ese día. Y no subir a `up media/` nada con datos de personas.
- **Limpieza de ramas (necesita su visto bueno; inventario del 2026-12-12, no se borró ninguna):** las ramas `respaldo/…` y `claude/bold-volta-fsqq4c` que estaban aquí ya no existen en GitHub. La lista de lo que hay hoy y qué se propone borrar está en «Limpieza de ramas» más abajo.
- **Buscar en el conocimiento por significado** (opcional, apagado): probarlo en staging antes de encenderlo
  ([JUAN_ODOO.md](JUAN_ODOO.md) › El asistente aprende).
- **Datos del inventario anterior** (lista del 2026-10-12): 23 precios que cambia el inventario, el código XXI070507
  repetido, las bases N-F10018 King y Twin como productos aparte y 11 lecturas dudosas
  ([inventario-anterior-informe.md](inventario-anterior-informe.md)).
- **Con el abogado:** los textos de la factura (garantía, cambios, términos; se editan en Ajustes › Empresas ›
  Documentos D'CASA), la ficha «Apartados» del conocimiento de Juan (inactiva hasta su revisión) y el canje de negocios
  externos del programa de vendedores (apagado, `CLAUDE.md`).

- **Preguntas abiertas de las tandas 2 a 5 (2026-12-11).** Cada una tiene su detalle en el documento del tema (ZONA_DE_ATAQUE.md, CHOFERES.md, JUAN_CANALES.md, PREVISUALIZAR_CUARTO.md):
  - *Seguimiento de Juan y la Zona:* ¿«Seguimientos automáticos de Juan» viene apagado de fábrica? (hoy viene encendido, como antes); ¿el apagado también quita los dos seguimientos del piloto
    de Juan dentro de un caso de la Zona?; entre las 5 y las 24 horas nadie da el seguimiento a quien aún no pasa a la Zona; cuando un agente de IA toma el caso de una persona firma el
    agente («Hillary»), no la persona: ¿está bien?; «ya compró» vale cualquier factura pagada de cuando sea: ¿se limita a 30 días?; ¿los agentes de IA entran al reparto parejo (hoy solo las personas)?
  - *Cifras a medias (todas son ajustes editables, ninguna se inventó):* días de vigencia de las cotizaciones de la Zona (vacío = como hoy; hasta 60) y si se alargan las de Juan (3 días; también
    afecta a la web); acciones por minuto de Brian (30 hoy, tope 120; se recomendó 60) y si las lecturas cuentan aparte; letras de cada nota de Juan (2000 hoy, hasta 5000; se recomendó 3000);
    si «recotizar a precios de hoy» puede subir un precio (hoy solo baja); el enlace de las cotizaciones de Juan al caso (apagado: si se paga, la venta cuenta como de la Zona, con su comisión).
  - *QR:* si el aviso de caída llega a cualquier hora (hoy sí, a los 2 minutos); si la Zona se pausa sola al caerse (hoy no); si un primer mensaje dudoso cuenta como «ya le escribimos»;
    si el aviso llega también a Grok en el chat interno.
  - *Choferes:* tope de pedidos por chofer (hoy sin tope) y si frena a Gerencia y a la Zona; avisar a Gerencia cuando un chofer deja un pedido; ocultar ese pedido a quien lo dejó; ruta por carretera
    (pediría un servicio de mapas); si «En camino» sale desde que el chofer toma el pedido (hoy sí); si el cliente ve «Gerencia lo está revisando» cuando no se pudo entregar; modo noche en Mi cuenta;
    si Brian dice cuánto tarda cada chofer y si se abre la lectura de choferes a los agentes de IA.
  - *Plantillas de la API oficial:* los nombres en Meta (`seguimiento_interes`, `cotizacion_vigente`) y la firma como variable; si Meta las clasifica «Marketing» o «Utilidad»; quién confirma los
    US$0.085 en la tarifa de Meta; si al llegar al tope solo se frena (hoy) o también se apaga el interruptor; una sola plantilla por cliente hasta que conteste.
  - *Previsualiza tu cuarto y las firmas:* «Ir a pagar» va a `/shop/cart` (¿directo a `/shop/checkout`?); contar aparte cuando de verdad se agregó la cama; probar `MUSE_EXTRAS` con la llave real
    antes de encenderlo; si se bloquea también «Duet» suelto o el nombre de la vendedora original cuando coincide con una firma de asistente.
  - *Puente de WhatsApp:* si siguen las salidas del contenedor en `basic`, el siguiente escalón es `standard-1` (4 GiB, mucho más caro); staging en `basic` cuesta unos US$5 más al mes solo si se deja encendido.

### Trámites

- **Factura electrónica de la DGI:** elegir el PAC ([FACTURA_ELECTRONICA.md](FACTURA_ELECTRONICA.md)).
- **Etiquetas de códigos de barras:** pedir el rollo numerado y ensayar los dos lectores ([BARRAS.md](BARRAS.md)).
- **Dominio nuevo:** Google Search Console, Meta y lo impreso (pasos 13 a 15 de
  [historico/TRASLADO_DOMINIO.md](historico/TRASLADO_DOMINIO.md)). Los QR impresos de Socios apuntan a
  `https://dcasapty.com/socios`.
- **Messenger e Instagram:** los pasos en Meta ([JUAN_CANALES.md](JUAN_CANALES.md)); Meta puede pedir la verificación
  del negocio, que tarda días.
- **Nómina:** lo que valida el contador (tasas, riesgo profesional, décimo, cuentas) y las fichas de los colaboradores
  (salario, fecha de ingreso, cédula, seguro social, cuenta) antes de correr la primera planilla en Odoo
  ([NOMINA.md](NOMINA.md)).
- **Equipo:** la jerarquía (departamentos con su gerente) y el rol de cada quien ([EQUIPO.md](EQUIPO.md)); viene de la
  lista del 2026-10-12, confirmar si ya se hizo.
- **Contactos repetidos viejos:** fusionarlos en Socios › Configuración › Posibles duplicados ([CONTACTOS.md](CONTACTOS.md)).

### Limpieza de ramas (inventario del 2026-12-12; ninguna se borró, todo es propuesta)

Cómo se comprobó: `git merge-base --is-ancestor <rama> 0850797` (si es ancestro de la candidata, todo lo suyo viaja con ella), `git cherry` (parches que la candidata no tiene) y
`git merge-tree` contra `origin/main`. Antes de borrar una rama remota, el dueño dice que sí; luego `gh api -X DELETE repos/dcasapty/D_Casa_new_word/git/refs/heads/<rama>`.

**GitHub (12 ramas):**

| Rama | Estado | Propuesta |
|---|---|---|
| `main` | producción (`f5f98dc`) | se queda |
| `claude/merge-rama-to-main-ty3koz` | la candidata (`0850797`); `main` se une por *squash*, por eso siempre va «355 commits adelante» | se queda: es la rama de los CI de entrega |
| `claude/choferes-tanda-2` | ancestro de la candidata; CI 48870210445 verde (respaldo de la candidata) | borrar DESPUÉS de subir la entrega completa |
| `claude/chat-interno-notas` | ancestro de la candidata; su contenido ya está en producción | borrar |
| `claude/sin-tope-qr` | todos sus parches ya están en la candidata y en `main` (`LIMITE_FRIOS_DIA=0`); su despliegue del puente falló | borrar |
| `claude/upbeat-knuth-ttio4t` | ancestro de la candidata; en producción desde `4dd49e5a9373` y `a31effb` | borrar |
| `claude/nifty-keller-k8rcmz`, `claude/sleepy-wozniak-4mv2ao`, `claude/zealous-volta-prem3x` | solo documentos y una línea de `.gitignore`, que nunca llegaron a `main`; ya se trajeron en la rama `au-docs` | borrar cuando `au-docs` esté unida |
| `estable-2026-10-16`, `estable-2026-10-16-2`, `estable-2026-11-29` | versiones estables ([VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md)) | **NO borrar** |

**Locales (67 al escribir esto):** se quedan `main` (la local está atrasada: `87a4a36`, la de GitHub está en `f5f98dc`; avanzarla), `cand-t4`, `claude/merge-rama-to-main-ty3koz` (la local está en `fae3783`, la de GitHub en
`0850797`), `claude/choferes-tanda-2`, las cuatro `au-*` de la auditoría (temporales), y las que **no** están en la candidata: `t4-plantillas-api` (plantillas de la API oficial) y las cuatro `t5-*`
(tanda 5), que se suman a la entrega completa (borrarlas después de subirla). Se pueden borrar (todo su contenido ya está en la candidata o en producción): `analytics`, `choferes-2`, `menu-iconos`, `velocidad`, `zona-libre`, `zona-mejoras`, `fix-entrega-1`, `entrega-3`,
`entrega-3-sin-zona-mejoras`, `socio-mi-cuenta` (sin commits propios), `claude/chat-interno-notas`, `claude/sin-tope-qr`, `t4-chicos`, `t4-cola-entrega`, `t4-seguimiento-zona` y las 39 `worktree-agent-*`
(una de ellas, `worktree-agent-a11f82b3e245a15c0`, trae los tres arreglos de la auditoría de Baby Caleb con otro hash: se comprobó que se deshace limpio sobre la candidata, o sea que ya están). Además,
quitar los *worktrees* que quedan fuera de `.claude/worktrees/` (`/tmp/wt_sintope`, `/tmp/wt_zona` y el de `acceso_antes`) con `git worktree remove`.

### Para la contadora (y la gerencia)

Preguntas abiertas de la auditoría de los reportes (copiadas de
[historico/AUDITORIA_CONTABLE.md](historico/AUDITORIA_CONTABLE.md), donde está el detalle de cada una) y de las
revisiones de octubre. Lo que la gerencia ya respondió está en [DECISIONES_CONTABLES.md](DECISIONES_CONTABLES.md).

- **Las facturas del sistema anterior:** la equivalencia de cuentas y el ensayo de la carga en staging con los archivos
  reales ([MIGRACION.md](MIGRACION.md)).
- **Diarios y formas de cobro:** las cuentas de Visa, Mastercard, American Express, Clave y KrediYa (111.011 a 111.015),
  la forma de pago DGI de KrediYa y Crediviva, las cuentas de Tafi y Crediviva y cómo se cruza lo que deposita la
  financiera, y las comisiones de cada método (Bancos › Reglas de conciliación).
- **Lo que se vio en octubre:** costo de ventas en cero (falta cargar costos, C8), ACH de Banco Nacional en negativo,
  saldos de Punto de venta y Yappy sin traspasar al banco, ITBMS acumulado.
- **C1** activo fijo e intangibles como «corriente»; **C2** anticipos de clientes (la cuenta 2120000 es «por pagar»; la
  gerencia dejó la decisión a la contadora, I5); **C3** préstamos de corto o largo plazo y su actividad en el flujo.
- **C4** cómo se lleva el saldo a favor de ITBMS de un mes a otro; **C5, C20 y C21** el efectivo (¿un movimiento de caja
  por cobro o el saldo directo?) y si lo que está en tránsito suma al dinero en bancos.
- **C7** cómo se hará el cierre anual; **C17 y C18** el presupuesto (la gerencia quiere arrancar 2027 con presupuesto).
- **C9 a C16** (monedas, ITBMS y dinero entre empresas, mapa de cuentas): solo hacen falta cuando haya otra empresa o
  moneda (hoy no hay, K3).
- **Para la gerencia:** si Caja puede seguir quitando un cobro mal aplicado de una factura (hoy sí) y si el contador
  sin Gerencia debe poder anular o hacer notas de crédito (hoy no).

## Issues abiertos (revisados el 2026-11-06: 16)

| Issues | Qué son | Dónde va en la lista |
|---|---|---|
| ~~#9, #10, #12~~ | Lectores y etiquetas de códigos de barras: **cerrados el 2026-11-11** (resueltos, según la dueña) | 8 |
| #15 a #21 | CRM, fase 2: seguimiento de cotizaciones sin respuesta (#16), invitar a la tienda (#17), posventa (#18), Brian y oportunidades (#19), perder oportunidades (#20), cotizaciones fuera de la conversación (#21) | 13 |
| #22, #23 | Privacidad (Ley 81): zona de entrega y borrar la oportunidad con la conversación; lo que «Eliminar conversación» todavía no borra | 11 |
| #24 | Juan: hallazgos que quedaron para después | 12 |
| #25 | Conversaciones: permisos de escritura y seguimiento por persona | 5 |
| ~~#26~~ | Brian: topes de gasto, de archivos y de dinero: **cerrado el 2026-11-11** (límites puestos) | 4 |
| #27 | Puerta del equipo `/master` | Sin fecha |
