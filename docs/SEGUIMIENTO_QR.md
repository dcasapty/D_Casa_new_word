# WhatsApp de seguimiento (número del QR)

Decisión de la dueña, 2026-12-02. Código: `addons/dcasa_conversaciones/models/seguimiento_qr.py`,
`addons/dcasa_conversaciones/wizard/whatsapp_envio.py`, Sofía (`addons/dcasa_sofia`) y Juan (`juan/src/rutas.ts`,
`juan/src/dcasa/prompt.ts`).

## El problema

El WhatsApp oficial (API de Meta) solo deja escribirle texto libre a un cliente durante las **24 horas** que siguen a
su último mensaje. Pasado eso, solo se puede mandar una plantilla aprobada y pagada. Un cliente caliente («apártame la
cama, vuelvo en 4 o 5 días») se perdía: Sofía solo podía proponer «Llamarlo».

## Lo que decidió la dueña

- **Seguirlo por un segundo número, el del QR** (el puente `puente-wa/`), aunque el cliente nunca le haya escrito a ese
  número («solo el número QR»). No se usan plantillas pagadas.
- En ese número **contestan Juan y las vendedoras** desde Odoo › Conversaciones («pueden ambos»): cuando la vendedora
  escribe, Juan calla el tiempo de la pausa (Ajustes de Juan) y después vuelve a atender.
- La factura se manda **sobre todo por el QR**; por el oficial solo si está disponible (cliente con la ventana abierta).

## Cómo funciona

1. **Sofía** revisa el CRM. Si un cliente caliente (o tibio con cotización o apartado) ya no escribe por el oficial
   hace más de 24 horas, en vez de «Llamarlo» propone **«Seguir por WhatsApp de seguimiento»** con un mensaje listo.
   La vendedora lo revisa y lo aprueba.
2. **Desde la factura o la ficha**, el botón **«Enviar por WhatsApp»** manda el PDF de la factura (o un mensaje).
3. El primer mensaje sale por el QR, en una conversación nueva **con la misma ficha del cliente**. Siempre dice que es
   D'CASA. **Ya no lleva la frase «responde BAJA»** (la dueña la quitó el 2026-12-10, en ningún mensaje); si el cliente
   escribe «BAJA», «no me escriban» o «no me interesa», igual queda en «No contactar» y no se le vuelve a escribir.
4. Cuando el cliente contesta, su respuesta llega a **la misma conversación** (llave: canal + celular) y Juan la atiende
   sabiendo lo que se habló por el oficial (`contexto_previo`, 7 días, como dato y no como orden).

## Los frenos (en el servidor, para todos los caminos)

Escribir primero desde un número que el cliente no conoce es lo que hace que WhatsApp bloquee un número, y lo que suena
a acoso. Por eso:

| Freno | Dónde se cambia |
|---|---|
| Viene **apagado**; solo funciona con el QR conectado | Ajustes de Juan › WhatsApp de seguimiento |
| Nunca a quien pidió que no le escribamos (`No contactar`, vale en todos los canales; «BAJA» lo marca) | La ficha |
| Tope de **personas nuevas por día** (de fábrica 10; **0 = sin tope**, hasta 1000; el puente tiene el suyo, 15 de fábrica, que se cambia aparte: `LIMITE_FRIOS_DIA`, ver `JUAN_PUENTE.md`); lo que no cabe sale al día siguiente | Ajustes de Juan |
| **Minutos entre** un primer mensaje y otro (de fábrica 10) | Ajustes de Juan |
| **Un solo intento**: si no contestó, no se le vuelve a escribir primero en N días (de fábrica 30; las facturas no cuentan) | Ajustes de Juan |
| Fuera del horario laboral el mensaje queda **programado** para la apertura | Horario de Ajustes de Juan |
| Si el puente llega a su tope del día (429 «fríos»; con Odoo sin tope y el puente todavía en 15 también pasa), el mensaje queda **fallido con aviso** y no se reintenta días después | — |
| Si el número **no tiene WhatsApp** (422 «sin_whatsapp» del puente), el mensaje queda **fallido al momento**, sin los 12 reintentos: «Ese número no tiene WhatsApp. Revisa el celular de la ficha o llámalo.» | — |
| **Un primer mensaje a la vez**: dos personas aprobando en el mismo segundo no toman el mismo turno (la segunda repite su petición y toma el siguiente) | — |
| «No insistir» va por la ficha **y por el número**: la misma persona con el chat en una ficha y la oportunidad en otra (el contacto y su empresa) no recibe dos primeros mensajes | — |
| Si **WhatsApp bloquea o limita el número** (el puente se queda quieto en «bloqueado»), Odoo lo ve en la salud del Worker: ya no dice «no está conectado» sino «WhatsApp bloqueó o limitó el número», y la **Zona de Ataque se pausa sola** (una sola vez, con aviso a Gerencia y a la persona de la Zona; ver `ZONA_DE_ATAQUE.md › Sin tope, contador y pausa automática`) | CRM › Conexiones |

### Lo que cambió con la auditoría del 2026-12-03

* **Un primer mensaje programado vuelve a pasar los frenos a su hora.** Entre que se programa (los minutos entre uno y
  otro, el tope del día, fuera del horario) y que sale pueden pasar minutos u horas. Si para entonces el cliente pidió
  que no le escribamos, volvió a escribir por el oficial (ya se le puede contestar por ahí), ya escribió por este
  número o su oportunidad se cerró, **no sale**: queda en el chat como nota interna con su texto y a quien lo programó
  le llega un aviso por Telegram. La factura sí sale aunque haya vuelto a escribir (es su factura), pero nunca a quien
  pidió que no le escribamos.
* **Quien pide que no le escriban se lleva por delante lo programado.** En cuanto se marca «No contactar» por un
  mensaje suyo, se cancelan los mensajes que alguien del equipo le había dejado programados en cualquiera de sus chats.
* **«BAJA» casi nunca viene sola.** También valen «BAJA por favor», «Baja gracias», «BAJA 🙏», «"BAJA"» (la palabra al
  principio y, como mucho, unas cortesías) y «dame de baja», «quiero darme de baja», «den de baja mi número». No valen
  «la cama baja», «bajamos el precio» ni «quiero dar de baja el pedido». Y si lo último que le escribimos traía esa
  palabra sin ser la frase de baja («¿la quieres alta o baja?»), «Baja, por favor» es una respuesta, no un pedido de
  baja. La misma regla está en Juan (`juan/src/dcasa/intencion.ts`).
* **El libro solo cuenta lo que salió.** El libro no se edita ni se borra: cada intento queda. Pero para «ya le
  escribimos» y para el tope del día solo cuenta el asiento cuyo mensaje salió o va a salir (enviado, por enviar o
  programado). Si falló o se canceló, no frena nada; si después se reintenta y sale, vuelve a contar solo. Antes, un
  envío fallido dejaba al cliente 30 días sin seguimiento y gastaba el cupo.
* **La salud del Worker se guarda un minuto.** Una pantalla o una aprobación le preguntaban dos o tres veces seguidas
  si el puente estaba conectado.

Los valores de fábrica (10 por día, 10 minutos, 30 días) son una propuesta prudente, no una cifra de negocio: la dueña los
ajusta en la pantalla.

## Si el QR se cae, y «no se sabe si salió» (2026-12-11)

**Aviso de caída.** Un vigilante (cron de 1 minuto, `dcasa_conversaciones/models/seguimiento_qr_caida.py`) mira lo que
dice el puente (la misma lectura de salud de todo el sistema). Si el QR lleva desconectado **más de 2 minutos** (Ajustes
de Juan › WhatsApp de seguimiento › «Avisar si el WhatsApp de seguimiento se cae»; 0 = no avisar) manda **un solo aviso por
caída** a Gerencia y a las personas de la Zona, por los mismos canales que el aviso de bloqueo: Telegram a quien lo tiene
vinculado con Brian, una tarea en Odoo a quien no, y una nota en los Ajustes de Juan. Dice cuántos mensajes están por
enviar y qué les pasa si la caída se alarga. Al volver manda **otro** (y cierra las tareas). Una caída más corta que el
umbral no avisa nada. Un Worker que no contesta cuenta igual que un QR caído (tampoco salen mensajes). No manda nada a
ningún cliente. Con 0 minutos no avisa, pero **sigue anotando la caída** (`qr_caido_desde`): con «Seguimientos
automáticos de Juan» apagado, Juan retoma el seguimiento mientras el QR esté caído y solo lo sabe por esa marca. (El puente y el Worker de Juan ya avisaban a la dueña por su Telegram a los 10 minutos y cada hora; esto
es lo que faltaba dentro de Odoo, para el equipo.)

**Qué pasa con los mensajes mientras está caído.** La Zona **no se pausa sola** por una caída simple: solo se pausa
cuando WhatsApp **bloquea o limita** el número (`ZONA_DE_ATAQUE.md › pausa automática`). Un primer mensaje nuevo se rechaza
en la puerta («no está conectado»). Lo que ya estaba escrito (un seguimiento en un chat vivo, lo programado que llega a su
hora, lo que se escribió en el último minuto) queda **«por enviar»** y el cron lo reintenta cada 5 minutos, con la misma
llave de envío (no se duplica); a los 12 intentos (~1 hora) queda **«No se pudo enviar»** y hay que tocar «Reintentar».
Propuesta aún sin hacer: pausar la Zona con la lista de pendientes y reanudarla (con esa lista) al volver el QR.

**«No se sabe si salió».** El puente puede mandar el mensaje y que la respuesta no llegue a Odoo (el puente hace fila y
espera turno hasta 90 s para no escribir como robot; Odoo espera 25 s). Cuando el Worker no contesta con claridad (tiempo
agotado, red, 5xx), el mensaje queda con la marca `envio_incierto` y la bandeja lo dice: «Por enviar: se reintenta solo. No
se sabe si ya salió; se confirma al reintentar» o, agotados los intentos, «No se pudo confirmar si salió… míralo en el
teléfono antes de repetirlo». Con un rechazo claro del Worker (400, 401, 403, 404, 422), el tope de personas nuevas o un
número sin WhatsApp no hay duda: «No se pudo enviar». La marca se apaga sola cuando el reintento (misma llave) lo confirma,
o cuando el cliente contesta **por primera vez** el primer mensaje que le escribimos (ahí el primero sí llegó). Las
herramientas `ver_conversacion` y `ver_caso` ahora traen por cada mensaje nuestro `envio` (`enviado`, `por_enviar`,
`programado`, `fallido`) y, si no salió o no se sabe, `envio_nota` y `envio_incierto`.

## Ley 81 (datos personales)

Cada primer mensaje queda en un libro que no se edita ni se borra (`dcasa.primer.contacto`): quién lo mandó, cuándo,
por qué (Sofía, factura o desde la ficha), a qué celular y de dónde salió el permiso («nos escribió por WhatsApp
oficial el …» o «es cliente: se le envía su factura»). Cada mensaje de un primer contacto queda ligado a su asiento:
así se sabe si de verdad salió.

## Arreglo en Juan

Antes, Odoo no podía escribirle primero a nadie por el QR: el objeto de Juan de un cliente que nunca escribió a ese
número nacía sin canal y el envío moría con «no hay adaptador para el canal null» (502). Ahora `/odoo/enviar` le pasa el
canal y el id (`juan/src/rutas.ts`, `enviarVendedora`). Prueba: `juan/test/dcasa/seguimiento-qr.test.ts`.

## Lo que falta para usarlo (fase B)

1. El número nuevo (lo está consiguiendo el jefe de la dueña).
2. ~~Los arreglos de la auditoría del puente QR~~ Hechos (2026-12-03 y 2026-12-10): el puente ya trae lo de la otra instalación del
   mismo código —vincular sin tropiezos, «conectado pero sordo», memoria, envíos dudosos, vigilante paciente—; qué se portó, qué
   no y lo que falta del lado de Juan y Odoo está en [JUAN_PUENTE.md](JUAN_PUENTE.md), apéndice G. Falta probarlo con WhatsApp
   de verdad en staging.
3. Resolver el despliegue con el repositorio privado (GitHub gratis no pasa los secretos de los «environments»).
4. Desplegar Juan y el puente, poner `WA_TOKEN` y `WA_SESION_CLAVE` en Cloudflare (nunca por el chat), vincular el
   teléfono fuera de horario y encender «WhatsApp de seguimiento». La primera semana, pocos por día.
