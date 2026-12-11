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
