# WhatsApp interno y pagos por validar

Decisión de la dueña, 2026-12-22: **los clientes se quedan en el WhatsApp oficial** y el número del QR pasa a ser
**interno**, solo para escribirles a los trabajadores. Su primer uso: validar pagos desde el teléfono, sin abrir Odoo.

**Todo viene APAGADO.** Con los interruptores apagados, nada cambia.

## Los interruptores

| Interruptor | Dónde | Qué hace |
|---|---|---|
| «Pagos por validar» en el Inicio (`pagos_inicio_activo`) | Ajustes de la Zona de Ataque | La tarjeta del Inicio, sin WhatsApp |
| WhatsApp interno (`qr_interno_activo`) | Ajustes de Juan | Lo que escribe un trabajador lo atiende el sistema y no Juan; se le pueden mandar avisos |
| Validar pagos por WhatsApp (`pagos_wa_activo`) | Ajustes de la Zona de Ataque | Pregunta por cada comprobante. Necesita el anterior |
| Solo interno (`qr_solo_interno`) | Ajustes de Juan | Por el QR no se le escribe a nadie más |

Los cambian solo Gerencia y los administradores, nunca un agente de IA. En Ajustes de la Zona también se escoge en qué
cuenta entra cada pago: `pagos_diario_yappy_id`, `pagos_diario_transferencia_id` y `pagos_diario_otra_id`.

## Cómo encenderlo, paso a paso

1. **Ajustes de la Zona › Pagos por validar:** escoge en qué cuenta entra un Yappy, una transferencia y un pago que no dice
   cómo fue.
2. Enciende **«Pagos por validar» en el Inicio** y úsalo unos días. Es el mismo camino del dinero que WhatsApp.
3. **Conversaciones › Configuración › WhatsApp interno:** agrega a la persona con su WhatsApp y marca «Valida pagos».
   Revisa el número dos veces: quien tenga ese teléfono registra pagos. Agrega a su suplente debajo.
4. Mira en Conexiones que el QR esté conectado.
5. **Ajustes de Juan:** enciende «WhatsApp interno». Pídele a la persona que escriba «hola» al número del QR: le tiene que
   contestar el sistema, no Juan. (Juan tarda hasta un minuto en enterarse de un cambio.)
6. **Ajustes de la Zona:** enciende «Validar pagos por WhatsApp» y prueba con un comprobante de verdad y poco dinero.
7. **«Solo interno», al final**, cuando ya nadie le escriba a un cliente por el QR. Lee antes «Qué pierde la Zona».

Para apagar todo: apaga «WhatsApp interno». Se cancelan las preguntas abiertas y los avisos que esperaban.

### Qué revisar mientras se prueba

- Cada pago registrado: monto, cuenta, pedido y quién (el comprobante y el pedido dicen «por WhatsApp» o «desde el Inicio»).
- **Conversaciones › Configuración › Mensajes del WhatsApp interno:** todo lo que salió y lo que contestaron.
- Que quien mandó un comprobante no lo pueda validar.
- Con el QR desconectado: la venta sigue igual y el pago se ve en el Inicio.

## Cómo se valida por WhatsApp

Al mandar un comprobante a Caja le llega la foto con el cliente, el pedido, el monto y cómo dijo que pagó.

- **1, entró:** registra el monto completo con «Pagar» de siempre, a nombre de esa persona. Si el pedido no tiene factura,
  antes confirma la venta, crea la factura y la publica, todo junto. Si una regla lo frena (la entrega sin decidir,
  mercancía apartada, un dato del cliente), no queda nada a medias: le dice por qué y sigue por validar en Odoo.
- **2, no entró:** pregunta por qué. **A** no aparece en Yappy, **B** la foto no se lee, **C** otro motivo (y lo escribe).
  Hasta que llega la letra no se rechaza nada, y **0** vuelve a la pregunta. Al rechazar le avisa a quien lo mandó
  (Telegram o una tarea en el pedido).
- **3, entró otro monto:** no registra ni rechaza nada. Queda para resolver en Odoo con «Validar», donde se pone lo que
  entró; se le avisa a quien lo mandó y sigue el siguiente. En el Inicio es el botón «Entró otro monto».
- **Otra cosa** (un audio, una foto, «sí», «1.»): no cambia nada y recuerda qué contestar.
- Deshacer un pago se hace en Odoo.

El comprobante puede venir de la Zona o de Conversaciones, con o sin un caso de la Zona: se valida igual.

## En el Inicio: lista o columnas (arrastrar un pago)

Pedido del dueño (2026-12-23): «así como puedo mover en el panel de envíos el estado de un pedido, arrastrar el estado de
un pago». En la computadora, la tarjeta «Pagos por validar» tiene **Lista · Columnas** (se recuerda mientras dure la
pestaña). En columnas salen **Por validar · Validados · Rechazados** (lo resuelto de hoy, hora de Panamá).

| Arrastrar de «Por validar» a… | Es lo mismo que | Qué pide al soltar |
|---|---|---|
| **Validados** | «Sí entró» (`inicio_si_entro`) | Confirmar «Registrar pago» del monto completo |
| **Rechazados** | «No entró» (`inicio_no_entro`) | El motivo |

- La tarjeta queda en la columna donde se soltó, con borde punteado, hasta confirmar. «Volver» la devuelve y no se registra
  nada. Si una regla lo frena, lo dice ahí mismo.
- **No hay nada nuevo en el servidor que escriba**: son los mismos métodos de los botones, con sus mismas reglas (solo
  quien valida pagos, nunca un agente de IA, nunca quien lo mandó ni el de su propia compra).
- **No se arrastra:** lo que mandaste tú, tu propia compra, lo que «se resuelve en Odoo» y **todo lo ya validado o
  rechazado**. No existe una reversa de un pago validado: deshacerlo se hace en Odoo. Para que algún día se pueda
  «devolver» hay que decidir con el dueño y la contadora quién puede, cómo se revierte el dinero sin borrar (asiento
  contrario) y qué pasa con la venta confirmada, la factura, la entrega, la comisión y los puntos.
- Las tarjetas resueltas no traen la foto; tocarlas abre el comprobante en Odoo.
- En el celular no hay columnas: la lista y los botones de siempre. «Entró otro monto» sigue siendo un botón.

Por qué un «1» nunca es de otro cliente:

- Una pregunta abierta por persona; la siguiente sale después de contestar.
- Una respuesta que llega antes de la pregunta, o en sus primeros 5 segundos, no vale.
- Si una pregunta se cierra sin su respuesta (se pagó por otro lado o pasó al suplente), no recibe otra hasta que escriba
  algo; por eso el mensaje dice «Escríbeme OK». Un teléfono sin señal puede entregar tarde un «1» viejo.
- El motivo va con letras: los mensajes pueden llegar en desorden, y un «1» de motivo se leería como «sí entró».
- El mismo mensaje entregado dos veces cuenta una vez, y el comprobante se bloquea mientras se registra.

### Una transferencia nunca se registra dos veces

Un toque no sabe si lo que falta es otra transferencia o la misma que alguien ya registró. Por eso no pregunta ni registra,
en WhatsApp ni en el Inicio, y el comprobante queda «se resuelve en Odoo» con el motivo (`_por_que_a_mano`) si:

- El pedido tuvo **otro pago o una devolución** desde dos horas antes de la foto: en línea (aunque sea una parte), en Caja,
  suelto del cliente, anulado, o una nota de crédito.
- **Otro comprobante** del pedido ya se validó, uno del mismo cliente se validó por el mismo monto, o es **la misma foto** en
  otro pedido.
- **Lo que falta por cobrar cambió** desde que se mandó.
- El pedido se pagó **en línea** y también hay un comprobante por validar. No se cierra callado: se les avisa una vez a
  quienes validan que el cliente puede haber pagado dos veces y quizás haya que devolverle.

Mientras el cliente está pagando en línea no se pregunta, y un «1» que llegue en ese momento no registra.

Caja lo abre y toca **«Validar»** (si es otro dinero) o **«Ya está registrado: cerrarlo»** (si era el mismo, o ya se devolvió).
Un abono de hace días y el resto hoy sí se registra con un toque.

Nadie valida ni rechaza el comprobante de **su propia compra**, por ningún camino, tampoco en la bandeja.

**Tiempos:** a los 30 minutos sin respuesta, un recordatorio; 30 minutos después, al suplente. Si no hay suplente, sigue
esperando y está en el Inicio. Los avisos salen solo en el horario de Ajustes de Juan. Con el QR caído esperan hasta un día.

**Si el pedido se paga completo en Caja,** el comprobante queda «Ya pagado» solo y la pregunta se cancela.

## «Solo interno»

El candado está en `dcasa.juan.cliente._llamar`, por donde pasa todo lo que Odoo le pide al Worker que mande; Juan tiene el
suyo en `emitir` (`juan/src/motor/conversacion.ts`), su única salida. Caminos cubiertos, con su prueba en
`test_solo_interno_caminos.py`, `test_wa_interno.py` y `juan/test/whatsapp-interno.test.ts`:

- **Conversaciones:** responder, fotos del catálogo, cotizaciones, enlace de pago de las vendedoras, la ficha, Telegram.
- **Primer mensaje:** Sofía, la factura, la ficha del cliente, los clientes de la web.
- **Zona:** mensajes, ráfaga, envío masivo, cotización, fotos, cómo pagar, enlace de pago, factura y pedir la ubicación.
- **Herramientas del MCP y Brian:** `escribir_al_cliente`, `responder_conversacion`, `enviar_…_por_qr` y las de ubicación.
- **Solos:** programados, la fila del ritmo, reintentos, seguimientos de Juan, la ubicación y «hoy te llega».
- **Juan:** respuestas, el pase a una persona, el tope del día y los seguimientos.

**Sin configuración.** Si el Worker acaba de arrancar y Odoo no contesta, Juan no sabe si el QR es solo interno ni quién es
trabajador: no le escribe a nadie por el QR. El puente guarda el mensaje y lo entrega otra vez, y lo que Juan ya tenía lo mira
de nuevo cada 2 minutos.

Lo que alguien escribe a mano desde el teléfono del QR no pasa por el sistema y no se puede frenar.

Quien no es del equipo y escribe al QR recibe una vez al día el enlace al WhatsApp oficial (el del sitio), y su mensaje
queda en Conversaciones y se le pasa a una persona. A quien pidió que no le escriban no se le manda.

### Qué pierde la Zona

- **El primer mensaje y el seguimiento pasadas las 24 horas.** Por el oficial solo queda una plantilla aprobada por Meta
  (con costo) o esperar a que el cliente escriba. Es el cambio grande: la ráfaga y el envío masivo dejan de servir.
- La pantalla muestra el QR como no disponible, con el motivo. Los botones y textos que dicen «por el QR» habría que
  cambiarlos. Dentro de las 24 horas, la Zona sigue escribiendo por el oficial.
- Sofía propone llamar en vez de seguir por WhatsApp.
- Los chats abiertos por el QR quedan para leer. Avísales a esos clientes antes de encenderlo.
- Los seguimientos automáticos de Juan por el oficial vuelven, aunque estén apagados para dárselos a la Zona.

## Seguridad

- El número se compara completo (`claves.llave_telefono`), nunca por el final. Un `…@lid`, un grupo o un estado no es de nadie.
- La foto sigue marcada sensible: va del chat al teléfono de quien valida por una dirección firmada de 15 minutos. No pasa por
  la IA, no queda en la memoria de Juan ni en un registro.
- **Límite conocido, los reenviados:** el puente de hoy no dice si un mensaje es reenviado, así que un «1» que la persona
  *reenvíe* a este número cuenta como escrito por ella. Odoo y Juan ya lo rechazan si llega la marca `reenviado: true`; falta
  que `puente-wa` la mande (no se tocó).
- **Límite conocido, los `@lid`:** si WhatsApp no deja ver el teléfono de un trabajador, no se le reconoce: no puede validar y
  su mensaje sigue el camino de siempre.

## Para quien programa

- `dcasa_conversaciones`: `wa_interno.py` (directorio y entrada), `wa_interno_mensaje.py` (cola; `_poner` es la única puerta
  para escribirle a un trabajador), `wa_solo_interno.py` (interruptores y candado), `POST /dcasa/juan/v1/interno`.
- `dcasa_zona_ataque`: `pago_cobro.py` (el dinero), `pago_wa.py` (preguntas y cron), `pago_inicio.py` (la tarjeta).
- `juan`: Odoo manda los números en `GET /config` (`qr_interno`) solo con el interruptor encendido.
- Capturas: `docs/capturas/wa_interno_*.png`.
