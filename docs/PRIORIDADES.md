# Prioridades vigentes

Puesto al día el **2026-12-23**. **En producción: `d915c4d59d60`** (PR #186, 23 dic, confirmada a las 7:18 p. m. de Panamá). Es el orden en que se
trabaja: cada sesión lo lee al empezar y lo pone al día al terminar (ver [LEEME_PRIMERO.md](LEEME_PRIMERO.md)). Aquí va el
estado de hoy; lo que pasó cada día está en la bitácora, y los estados viejos, en
[historico/PRIORIDADES_HASTA_2026-12-21.md](historico/PRIORIDADES_HASTA_2026-12-21.md).

Cada cosa nueva pasa por capturas a la dueña, pruebas, staging y, si toca dinero, permisos o Socios, revisión adversarial.
**Desde el 2026-11-13 la dueña no pide su visto bueno para pasar a producción** («Y no esperes mi aprobación para pasar
la producción. Apruébalo y punto.»); la revisión adversarial no se salta (reglas en LEEME_PRIMERO §2).
**Excepción desde el 2026-11-20: todo cambio de diseño se le muestra en capturas antes/después y espera su «sí»** («antes de cualquier cosa o
cambio en el diseño me gustaría verlo antes»; ver LEEME_PRIMERO §2).

## Estado al 2027-01-02: lo que está en cero no se vende (PR 197)

Con el sí de la persona dueña. En el panel decide Gerencia; la web, Juan y el pago en línea, cerrados
(`docs/VENTAS_POR_PERMITIR.md`). Falta que Bodega cuente lo que el sistema tiene en cero y sí está en la tienda: mientras no se
cuente, sale «Agotado» en la web.

## Estado al 2027-01-01, noche: entrar con Google corregido, en producción (PR 196)

Las dos fallas que quedaban de Google ya están publicadas (bitácora del 2027-01-01). Quedan anotados abajo los casos abiertos que no urgen.

## Estado al 2027-01-01: privacidad y MCP de la Zona en producción (PR 195)

Publicado con Juan (bitácora del 2026-12-31). Lo que sigue, cada cosa con su sí: los dos detalles de Google
(`_ficha_del_correo_verificado` y `_quitar`); `enviar_pago_por_qr` en una zona sin tarifa (puede salir sin cobrar el envío); y la
lista cerrada de enlaces para Juan (hoy la guardia solo mira el dominio).

## Estado al 2026-12-30: «A dónde no vamos» (Envíos; PR 194, en producción desde el 2026-12-31)

La lista de lugares y zonas a donde no se entrega, que llena Gerencia; Juan lo dice con educación y la web no deja pagar a
domicilio ahí (`docs/ENVIOS.md` › A dónde no vamos). Publicado con Juan. La lista nace vacía: falta que
Gerencia ponga los lugares (Envíos › A dónde no vamos › Nuevo). Decidido el mismo día: el
enlace de pago se queda como está, el aviso de la 1:00 p. m. no aplica a D'CASA y Yappy lo ve la persona dueña con gerencia.

## Estado al 2026-12-28: las pruebas con navegador ya no tocan la base con Chrome abierto (PR 192; en producción desde el 2026-12-29)

El rojo al azar del CI completo («no results to fetch») tiene causa, regla y ayudante (`base_quieta`,
`docs/CONTEXTO_AGENTICO.md`). Un commit local sobre `dcced52`, solo pruebas y documentación; sin push ni PR. Espera:
(1) el CI completo de la rama (aquí se corrieron con Chrome los módulos tocados, no las 3 horas); (2) vigilar el
segundo rojo al azar, que no es de la base y quedó sin causa demostrada (una página que no arranca tras navegar con
la anterior a medias).

## Estado al 2026-12-28: la página del enlace (`/u`) a pantalla completa (PR 192; en producción desde el 2026-12-29, run 52635003601)

El patrón de la opción B llevado a la página que abren los clientes desde el chat (`docs/UBICACION.md` › «La página del
enlace (`/u`) a pantalla completa»). CI completo y staging en verde con `809703f`; el dueño la vio en su teléfono con el
mapa real. El 29 se juntó con el 15 % ya publicado (`c911525d`). Publicada el 29 a las 6:22 p. m. con
`34fe90c41a89`. Falta que alguien abra un enlace real en un teléfono.

## Estado al 2026-12-27 (noche): el mapa B está EN PRODUCCIÓN `196ff172cf4a`

El dueño escogió la opción B (mapa a pantalla completa con una hoja abajo) y pidió llevarla a producción con staging
sano. PR #191 (squash `46af4ea7`, árbol idéntico al commit probado), CI/CD 52163607572 en verde con Chrome encendido
(«Tests de Odoo» 3 h 08) y staging sano; Desplegar 52189113284 a producción con respaldo previo: sano, base al día y
600 s de vigilancia. **Falta:** verla con el mapa de Google de verdad y en un iPhone (teclado sobre el buscador, botón
«atrás», mapa gris, permiso de ubicación negado): la red de la sesión no llega a la tienda, así que nadie la ha visto
fuera de las pruebas. La página `/u/<token>` de los enlaces de ubicación sigue con el mapa de antes (pregunta abierta
al dueño). Lo de abajo queda como historia.

## Estado al 2026-12-28: 15 % solo en la web para el 1 de enero (en su rama, sin desplegar; TIENE FECHA)

Tiene que estar en producción la noche del 30 de diciembre a más tardar. Espera el «sí» del dueño; después CI, staging,
subir de noche y encenderlo en la pantalla (pasos en la bitácora del 2026-12-28, `docs/LEEME_PRIMERO.md`).

## Estado al 2026-12-27: el mapa de la dirección tiene dos opciones y falta que la dueña escoja

La **opción A** (la franja, abajo) y la **opción B** (la capa a pantalla completa, programada después en su propio
worktree, un commit encima de A) están descritas y comparadas en `docs/UBICACION.md` › «El mapa de la dirección: dos
opciones». Ninguna está subida ni desplegada. Falta: (1) que la dueña vea las capturas de las dos y escoja; (2) con la
escogida, el CI completo, staging **con el mapa de Google de verdad** y un teléfono físico (B no lo tiene comprobado),
y su «sí» para subir.

## Estado al 2026-12-27: la franja de confirmar del mapa (en su rama, sin subir ni desplegar)

Traída de MidaPTY por acuerdo de las tiendas hermanas (`docs/UBICACION.md` › «La franja de confirmar»). Es un **cambio de
diseño**: espera (1) que el dueño vea las capturas de antes y después y diga «sí»; (2) el CI completo de la rama, que
desde este cambio **corre las pruebas de navegador** (pueden salir rojos viejos de otros módulos: se arreglan o se
anotan, no se apagan); (3) staging y su «sí» para subir, de noche. Pendiente aparte: la página del enlace (`/u`) tiene
la zona y el precio debajo del buscador; no se tocó.

## Estado al 2026-12-25: Juan corrige la misma cotización (en la rama de trabajo, sin desplegar)

Programado con el sí del dueño en Chatman (propuesta 7). Espera: (1) el CI completo de la rama; (2) **su sí para subirlo**,
de noche, Odoo primero y Juan después; (3) después de subir, mirar unos días en Conversaciones cuántas veces Juan corrige,
arma aparte o pregunta (los avisos del hilo dicen «CORRIGIÓ»). Queda por decidir con capturas si el PDF dice «Corregida».
En la misma rama viaja el arreglo de Instagram del 24 dic (también pide desplegar Juan).

## Estado al 2026-12-24: ramas auditadas; en la rama de trabajo espera el arreglo de Instagram (sin desplegar)

Auditoría de las 31 ramas (pedido del dueño: «nada puede quedar suelto»): todo lo programado está en `main`, salvo dos cosas.
(1) **Instagram por inicio de sesión envía a `<user_id>/messages`** (venía del PR #183, cerrado sin unir): ya está en la rama
`claude/merge-rama-to-main-ty3koz`, con `tsc` limpio y 2.867 pruebas de Juan en verde. **No está en producción**: sube con la
próxima entrega y pide desplegar Juan. No cambia nada en vivo (D'CASA va por la página; esa puerta está apagada) y no se probó
contra Meta. (2) **El envío de la ficha a Chatman** (PR #181): **unido a `main` el 2026-12-24** con el sí del dueño (squash `d43aedd9`,
solo el flujo, la regla de `CLAUDE.md` y notas; nada que desplegar). Sigue **apagado** hasta que el dueño ponga la variable
`CHATMAN_URL` y el secreto `CHATMAN_LLAVE` en GitHub; hasta entonces `que_me_falta` de Chatman no compara D'CASA con las hermanas. Borrar ramas remotas no se puede desde las sesiones (403):
lo hace el dueño; la lista de las 25 borrables está en la conversación del 24 dic.

## Estado al 2026-12-23 (noche): producción en `d915c4d59d60` (PR #186)

En producción: el arreglo de las facturas de proveedor, el de «Entregas pendientes» y el pago a choferes con cierre semanal
(apagado). Sigue, en este orden: (1) el dueño enciende «El chofer ve lo que se le paga» cuando quiera; (2) las dos facturas
de $15 a Alejandro y Carlos con su agente de Chrome; (3) sus tres reglas del pago (viaje fallido, envío gratis, día de corte
y de pago); (4) una venta con dos viajes de choferes distintos en el cierre semanal; (5) la prueba del WhatsApp interno por QR.

## Estado al 2026-12-23: pago semanal a los choferes (en producción desde el 23 dic por la noche, `d915c4d59d60`, apagado)

1. Encender «El chofer ve lo que se le paga» en Envíos › Ajustes de los choferes: lo hace una persona. Capturas en
   `docs/capturas/choferes_pago_*.png`.
2. Ojo: «Marcar pagada la semana» (Envíos › Cierre semanal de choferes) registra pagos de verdad y no depende de ese ajuste.
3. Decisiones del dueño que siguen abiertas (hoy son ajustes con el valor de siempre): si un viaje fallido o devuelto se paga,
   cuánto recibe el chofer con envío gratis (hoy nada; pide decisión de la contadora) y el día de corte y de pago.
4. Los envíos entregados antes de encender la cuenta se anotan a mano en contabilidad (decisión del dueño): no hay pantalla.

## Estado al 2026-12-23: arrastrar pagos en «Pagos por validar» (en producción desde el 23 dic, `caf9940a924b`)

1. ~~Capturas y «sí» del dueño~~: subió el 23 dic (PR #185).
2. Solo se arrastra hacia adelante (a «Validados» o a «Rechazados», con la confirmación de siempre). Ver
   [WHATSAPP_INTERNO.md](WHATSAPP_INTERNO.md), «En el Inicio: lista o columnas».
3. **Pregunta para el dueño y la contadora:** ¿se debe poder devolver un pago ya validado? Hoy no existe esa reversa y no
   se inventó. Hace falta decidir quién, cómo se revierte el dinero (asiento contrario, nunca borrar) y qué pasa con la
   venta, la factura, la entrega, la comisión y los puntos.
4. Sin actualización de la base: no hay campos ni modelos nuevos (solo pantalla y una lectura).
> **23 dic 2026 — Choferes (en producción desde el 23 dic, `caf9940a924b`):** rediseño por pestañas (tanda 1) y
> disponibilidad mínima, con pruebas.
> El pago por viaje ya subió (arriba). Después: cerrar la entrega en pantalla propia y la ruta completa
> en Google Maps. Ver `docs/CHOFERES.md`.

## Estado al 2026-12-23 (mañana): el paquete de choferes subió (`caf9940a924b`, PR #185)

El pago al chofer, el cierre semanal y el aviso al deshacer una entrega ya subieron (arriba). Sigue: (1) línea de tiempo de la
entrega para el cliente en Mi cuenta (maqueta primero); (2) prueba del WhatsApp interno por QR.

## Estado al 2026-12-22 (noche): todo lo pendiente está en producción (`ec1c970d0d4d`, PR #184)

1. **Probar el WhatsApp interno:** el dueño escanea el QR con el número interno; pasos en `docs/WHATSAPP_INTERNO.md`. Faltan de él:
   su propio WhatsApp para la primera prueba, quién valida si Jorge no contesta y el número de Bodega.
2. **Decisión del dueño:** dejar o apagar «No cobrar lo agotado» (93 productos figuraban en 0 o menos al subir).
3. **Siguiente ronda (no urgente):** lo anotado en la bitácora del 2026-12-22 noche.
4. Lo de las tres secciones de abajo ya está en producción; solo falta decidir cuándo encenderlo.

## Estado al 2026-12-22: el cliente completa sus datos y paga (en producción, apagado)

Falta: decidir cuándo encender «El cliente puede
completar sus datos» (apagado). «Copiar datos» sale desde el primer día en la Zona. Detalle en
[ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), «El cliente completa sus datos y paga con un solo enlace».

## Estado al 2026-12-22: la línea del pedido y «Mandar a Caja» en Conversaciones (en producción, apagado)

Falta: decidir cuándo encender
«Mandar a Caja y Mandar al chofer en Conversaciones» (apagado). Detalle en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), última sección.

## Estado al 2026-12-22: el envío en el chat (en producción, apagado para las vendedoras)

El dueño lo aprobó, apagado para las vendedoras. Falta: 1) su tarifa de Uno Express; 2) decidir cuándo encenderlo a las vendedoras. Detalle en
[ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), última sección.

## Sigue abierto de antes (resumen del 2026-12-23)

Sale de los estados del 17 de noviembre al 21 de diciembre, ya archivados en
[historico/PRIORIDADES_HASTA_2026-12-21.md](historico/PRIORIDADES_HASTA_2026-12-21.md). **No se volvió a comprobar uno por uno:**
antes de trabajar un punto, mirar si ya se hizo.

**Con fecha**
- **1 de enero de 2027:** el envío deja de contar para comisión y meta ([ENVIO_Y_COMISION.md](ENVIO_Y_COMISION.md)). Las dos
  pruebas que fallaban al cambiar de mes ya tienen el reloj fijo.
- **7 de enero de 2027:** quitar los combos de Reyes de las 24 camas y apagar la entrada 77 de Juan
  ([CAMPANA_REYES_2026.md](CAMPANA_REYES_2026.md)).

**Decisiones del dueño**
- Una venta de la Zona a la que la vendedora nunca le escribió, ¿a nombre de quién queda? ¿Los carritos web con nombre y celular
  entran solos a la Zona? ¿Cuáles ventas web fueron de prueba? ¿Cómo se paga a la persona de la Zona?
  ([relevo del 21 dic](historico/RELEVO_2026-12-21.md), §7)
- ¿La Zona también mueve tarjetas del tablero de entregas?
- ¿Se queda ligar Google sin código por el correo de una ficha **sin PIN**? (con PIN ya no, 1 ene 2027; riesgo en [MI_CUENTA_GOOGLE.md](MI_CUENTA_GOOGLE.md))
- Google, lo que dejó abierto la revisión del 1 ene 2027 (ya estaba; nada urgente): quien se registró con contraseña usando el correo
  de otra persona le impide a ella ligar o crear su cuenta (le queda recuperar la contraseña); el enlace «Verificar mi correo» que
  otra persona confirma por error; y la compra sin sesión que va a la otra ficha con el mismo correo.
- Plantillas oficiales: el tope diario y «Exige stock y publicado» en `si_lo_tenemos` y `ya_llego`.
- El ritmo del QR y si las respuestas en vivo se saltan su freno.
- ¿Otros cierres también anulan cotizaciones? ¿Empresas y deudores fuera de las olas de invitación?
- El rediseño del programa de vendedores (cuatro preguntas del 22 de noviembre, en el archivo).
- Socios, premios y Camila: las preguntas del 4 de diciembre, en el archivo.

**Por hacer**
- **Juan y los precios cruzados (23 dic, leído en el código, sin probar):** la guardia `precio_inventado` mira que la cifra exista en
  lo que devolvieron las herramientas, no de qué producto es; el precio real de una cama dicho para otra pasaría. Probarlo con dos
  productos en el mismo turno. Baby Caleb ya lo vivió y contó su arreglo en Chatman (tema 16).
- El bot de la Zona en Telegram: guardar su llave en Cloudflare y conectarlo.
- El WhatsApp de seguimiento (QR) se desconecta seguido: volver a vincularlo y decidir si se sube el arreglo del puente.
- Volver a medir los kilómetros de la tabla de envíos sin corredores.
- «Previsualiza tu cuarto»: probar con fotos reales y revisar quién lo ve en producción.

## Lo que sigue, en orden

> **El orden de hoy está arriba** (los estados de diciembre). Lo que sigue es el orden del 2026-11-20 y puede estar atrasado: antes de actuar sobre un punto, confirmar su estado en la bitácora de LEEME_PRIMERO y en el documento de su tema.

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

00. **RESUELTO para los mensajes (2026-12-22):** Messenger e Instagram ya contestan a clientes reales. De lo que sigue solo queda
    por revisar lo de los **comentarios**. Texto original: **Messenger e Instagram para todos los clientes** (la dueña, 2026-11-12, con el diagnóstico de un amigo y de otro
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
