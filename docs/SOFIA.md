# Sofía, la asistente del CRM (`dcasa_sofia`)

Pedido de la dueña (2026-11-05): un agente independiente para el CRM, como Brian lo es del administrador. Que reparta,
proponga mensajes y seguimientos según el estado de cada cliente, mantenga el CRM al día y diga las prioridades del día,
**sin dañar el proceso de respuesta de Juan**. Decisiones de la dueña:

* **Propone y una persona aprueba.** Sofía no cambia nada por su cuenta.
* **Con un botón y cada mañana.** «Organizar con Sofía» arriba del tablero (y de la lista) del CRM, y una revisión
  automática media hora después de abrir.
* **Gerencia ve y aprueba todo; cada vendedora lo suyo**, con un resumen por Telegram cada mañana.
* **Campaña de datos** (mismo día): a los tibios y calientes que llegaron por WhatsApp o redes con un emoji, una frase o
  una empresa como nombre, o sin correo, un mensaje profesional que les pide su nombre y apellido y su correo para
  avisarles de promociones, del programa Socios y de los beneficios de cumpleaños.
* **WhatsApp de seguimiento** (2026-12-02): al cliente caliente del WhatsApp oficial que ya pasó las 24 horas (Meta no
  deja contestarle) se le sigue por el **otro número**, el del QR, en vez de solo llamarlo. Ver
  [«Seguir por WhatsApp de seguimiento»](#seguir-por-whatsapp-de-seguimiento-2026-12-02).

## Dónde está

* **CRM › Sofía** (y el botón «Organizar con Sofía» del tablero y de la lista del CRM, que revisa al entrar).
* **CRM › Configuración › Sofía**: «Mensajes de Sofía» (los textos, los cambia Gerencia) e «Historial de Sofía» (qué
  propuso, quién lo aprobó o descartó y qué pasó).
* **Conversaciones › Configuración › Ajustes de Juan**, grupo «Sofía»: revisar cada mañana (sí), resumen por Telegram
  (sí), avisar a Gerencia si Sofía no revisó (90 minutos después de abrir; 0 = no avisar), lo descartado no vuelve en
  (7 días), no volver a pedir sus datos en (30 días). El WhatsApp de seguimiento se enciende en el mismo lugar, en su
  grupo (viene apagado; ahí van también el tope por día y los días sin repetir).

## Cómo se ve y se usa (la pantalla, 2026-11-06)

Pedido de la dueña: «Sofía puede mejorar mucho, sobre todo la interfaz visual». Pensada para la vendedora con el
celular entre clientes y para Gerencia en la computadora. **Solo cambió la interfaz**: lo que Sofía propone, los
permisos y lo que hace cada botón son los mismos de antes (`static/src/`; el servidor no se tocó).

* **Arriba, en azul:** «Revisar ahora» (amarillo), cuándo revisó y quién lo pidió («Revisó hoy a las 2:53 p. m. (la
  pidió Ana)») y cuántas hay de cada prioridad («12 hoy sin falta · 13 hoy · 4 cuando puedas»).
* **Lo urgente primero, por secciones:** «Hoy sin falta» (franja azul con el número en amarillo y tarjetas con borde
  azul), «Hoy» y «Cuando puedas», cada una con su número.
* **Filtro rápido con conteos:** «Qué mirar», por tipo (Contestarle, Cotización vence, Escribirle, Pedir sus datos,
  Guardar sus datos, Llamarlo, WhatsApp de seguimiento, Darle vendedora, Poner su vendedora; solo los que hay) y, para Gerencia, «Para quién»
  (cada vendedora y «Sin vendedora»). Los números se cruzan: con un tipo elegido, cada vendedora dice cuántas de ese
  tipo tiene, y al revés. En la computadora van a la izquierda y se quedan a la vista al bajar; en el celular son una
  tira que se desliza de lado y se queda pegada arriba.
* **La tarjeta, compacta:** el cliente y su canal, la temperatura, qué hacer (con su ícono), el porqué y, para
  Gerencia, para quién es. El mensaje se lee como en el chat (una burbuja) y se cambia con **«Editar»** («Listo» lo
  cierra; si se cambió, dice «lo cambiaste»). La primera acción es la grande (a todo el ancho en el celular) y las
  demás van al lado. «Ver la oportunidad» y «Descartar» van abajo, aparte y discretos (lejos del botón principal).
* **«Descartar» como siempre:** un toque, sin pregunta (nunca tuvo confirmación y no se le agregó; la dueña lo decidió
  así el 2026-11-06: «no quiero, déjalo así»); la tarjeta dice «Descartada…» en su lugar.
* **Al aprobar, la pantalla no salta:** la tarjeta se queda en su lugar y del mismo alto diciendo lo que pasó («Tarea
  creada para Ana.», «Guardado en su ficha.», o en ámbar lo que «ya no hacía falta») durante 2,5 segundos, y después se
  cierra despacio. Nada nuevo queda bajo el dedo. Lo que abre el chat («Abrir el chat…», «Guardar y responderle») se
  va al chat como antes, con su aviso; un error sale en un aviso y la tarjeta se queda.
* **Todo al día:** sin nada pendiente, «Todo al día» y cuándo vuelve a revisar. Si el filtro elegido se quedó vacío,
  «Listo por aquí» con «Ver todo (N)»; el filtro elegido se queda (en 0) para que la tira no salte.
* **Mientras carga:** la forma de las tarjetas. Desde «Organizar con Sofía» se ven primero las que ya había y Sofía
  revisa encima (una franja dice «Sofía está revisando el CRM…»); lo que se resolvió en la pantalla mientras tanto no
  vuelve a aparecer.
* **Baja con la rueda y con el dedo** (la regla fuerte de `.o_action`, como el Inicio; prueba con eventos de verdad).
* Marca: azul `#1340B1`; el amarillo solo sobre azul (avatar, «Revisar ahora», el número de «Hoy sin falta», el conteo
  del filtro elegido y el ícono de «Todo al día»); Anton, Oswald e Inter; plano, sin sombras.

## Qué propone (en este orden; un solo mensaje por cliente por revisión)

| Tipo | Cuándo | Qué se aprueba |
|---|---|---|
| Contestarle | Una vendedora tiene el chat y el cliente le escribió hace más de 1 hora (y menos de 7 días) sin respuesta. También: Juan se lo pasó a una persona hace más de 1 hora y nadie del equipo le ha escrito, aunque la pausa ya venció y el chat volvió a Juan (issue #25: Juan ya no le manda su seguimiento). Descartada en ese caso, no vuelve con cada mensaje nuevo del cliente mientras siga esperando por ese traspaso; vuelve con el siguiente traspaso. | Abrir el chat. |
| Su cotización vence | Cotización sin confirmar (borrador o enviada) que vence hoy o mañana y el cliente tiene chat. | Mensaje de recordatorio (abrir el chat con él, enviarlo ya o crear tarea). |
| Escribirle | Tibio o caliente al que ninguna vendedora le escribió en 24 horas («A quién escribirle hoy»). | Mensaje de seguimiento según su estado: tiene cotización, dijo para cuándo, o le interesó algo. |
| Pedir sus datos | Tibio o caliente cuya ficha no tiene nombre y apellido de verdad o no tiene correo. Si además toca escribirle, va al final del mismo mensaje. | El mensaje que pide los datos. |
| Guarda sus datos | El cliente escribió en el chat (últimos 30 días) su nombre y apellido, su correo o su cumpleaños, y su ficha no los tiene. Ver «Guarda sus datos» abajo. | Revisar (y corregir si hace falta) y «Guardar y responderle» (guarda y abre el chat con el borrador de Juan) o «Solo guardar». |
| Llamarlo | Por WhatsApp oficial, Messenger o Instagram ya pasaron 24 horas desde su último mensaje (Meta no deja escribirle) y tiene celular. Si se puede seguir por el WhatsApp de seguimiento (fila de abajo), se propone eso en su lugar. También, en cualquier canal, cuando ya se le escribió las veces del tope sin que contestara (ver «Sin insistir»): la tarjeta dice por qué. | Crear una tarea de llamada. |
| Seguir por WhatsApp de seguimiento | Venía por el WhatsApp oficial, ya pasaron 24 horas, y además: el WhatsApp de seguimiento está encendido y conectado; está **caliente**, o **tibio con una cotización abierta o un apartado**; se le puede escribir primero (no pidió que no le escribamos, tiene celular, no le escribimos primero por ahí en los últimos 30 días sin que contestara); y queda cupo de primeros mensajes hoy (los calientes primero). Si falta algo, «Llamarlo» como siempre (y dice por qué no por el otro número). | «Seguir por WhatsApp de seguimiento» (le escribe por el número del QR y abre ese chat) o crear una tarea. |
| Darle una vendedora (Gerencia) | Tibia o caliente sin vendedora: a su vendedora de siempre (los días del reparto de Juan) o a quien lleva menos oportunidades abiertas. | Asignar la oportunidad. |
| Poner a su vendedora en la oportunidad (Gerencia) | La vendedora que atiende su chat no es la de la oportunidad. | Asignar la oportunidad. |

Prioridad: «Hoy sin falta» (contestar, cotización que vence hoy, escribirle o seguir por el WhatsApp de seguimiento a un
caliente, repartir un caliente), «Hoy» y «Cuando puedas». La pantalla las ordena así; por tipo muestra hasta 150 (las demás se cuentan y Gerencia lo ve).

### Qué es «sin nombre de verdad»

Reglas fijas (`models/reglas.py`, `falta_el_nombre`): sin nombre o el provisional del canal; solo emojis o símbolos;
con emojis o números; más de 5 palabras (una frase); palabras de frase o de empresa («Dios», «bendiga», «amor»,
«tienda», «S.A.»…, lista corta y prudente: «Jesús», «Luz» o «Paz» son nombres); o un solo nombre (falta el apellido).
El saludo usa el nombre de pila solo si es un nombre: nunca «Hola 🙏».

## Sin insistir (auditoría del 2026-12-03)

Sofía propone y una persona aprueba, pero no debe proponer lo que sería insistir:

* **Tope de mensajes sin respuesta.** Si después del último mensaje del cliente ya se le escribió **2 veces** y no
  contestó, Sofía no propone otro mensaje (ni «Escríbele», ni su cotización que vence, ni pedirle sus datos, ni el
  WhatsApp de seguimiento): propone **«Llámalo»** y dice por qué («Ya se le escribió 2 veces después de su último
  mensaje y no ha contestado: otro mensaje sería insistir»). El 2 no está escrito en Sofía: es el **máximo de
  seguimientos de los Ajustes de Juan** (si ahí está en 0, el de fábrica). Cuentan los seguimientos automáticos que
  Juan sí le mandó y **cada día distinto** en que alguien del equipo le escribió; varios mensajes de una sentada son
  una vez, y contestarle el mismo día que escribió no cuenta. Esto importa sobre todo en el WhatsApp por QR y en
  Telegram, que no tienen las 24 horas de Meta: antes «Escríbele» volvía todos los días.
* **Nada encima del seguimiento de Juan.** Si Juan le mandó su seguimiento automático hace menos de 24 horas, Sofía no
  propone escribirle (lo de la tarde anterior sale al abrir y Sofía revisa media hora después: proponía «Escríbele» a
  los mismos). Al día siguiente lo vuelve a mirar.
* **Lo aprobado hoy no vuelve hoy, pero sí mañana.** Antes eran 20 horas, y lo aprobado por la tarde se saltaba la
  revisión de la mañana siguiente.
* **Al aprobar se mira todo otra vez**: el tope, el seguimiento reciente de Juan y, si el mensaje habla de su
  cotización, que siga sin confirmar. Si ya no aplica, queda «Ya no hacía falta».
* **«Llámalo» no crea la tarea** si el cliente ya pidió que no lo contacten.

## Guarda sus datos (pedido de la dueña, 2026-11-05)

Cuando el cliente contesta lo que se le pidió, al tocar «Revisar ahora» Sofía muestra **una tarjeta con todo** («Guarda
sus datos: Marisol Pérez · marisol@… · cumpleaños 12/03»). La vendedora ve lo que escribió y lo que hoy dice su ficha,
puede corregir o borrar cualquier dato, y toca:

* **«Guardar y responderle»** (pedido de la dueña, 2026-11-05: «se completa la ficha, pero falta las gracias y la
  oportunidad de cierre»): guarda, abre su chat y Juan deja en la caja un borrador según su conversación (el mismo
  «Sugerir» del chat: le da las gracias y sigue con lo que le interesa). **No se envía nada**: la vendedora lo lee, lo
  ajusta y lo envía ella. Solo si se le puede escribir (las 24 horas de Meta, no pidió que no lo contacten); si no,
  la tarjeta ofrece solo guardar. Si no se puede abrir su chat, no se guarda a medias. Si Juan no alcanza a escribir
  el borrador, los datos ya quedaron guardados y el chat abierto: la caja dice por qué, en corto, y ofrece
  **Reintentar** (2026-11-06; ver JUAN_ODOO.md › Sugerir).
* **«Solo guardar»**: guarda y sigue con la siguiente tarjeta.

* **Qué lee** (`reglas.datos_en`, del mensaje más nuevo al más viejo). Siempre: «me llamo …», «mi nombre es …»,
  «nombre: …», un correo bien escrito, y el cumpleaños si el mensaje habla de él («cumplo el 12 de marzo», «mi
  cumpleaños es…», «nací el 12/03/1990»). Solo en sus primeros mensajes después de que alguien le pidió sus datos
  —Sofía, una vendedora o Juan— (hasta 4 mensajes y 48 horas; la gente contesta por partes: «Hola buenas tardes»,
  «Ana Pérez», su correo), también «soy …» o una línea que es solo un nombre y apellido, y una línea que es solo la
  fecha («12/03») si el pedido incluía el día y el mes del cumpleaños (la plantilla «Pedir sus datos» lo pide). Nunca
  un saludo, una frase («Muy amable», «Te aviso»), una dirección, un mueble o un color, una fecha de entrega, el
  cumpleaños de otra persona ni un mensaje con precio.
* **Nuestro formato.** Nombre con mayúscula inicial y las partículas en minúscula («María de los Ángeles Pérez»,
  «O'Neill», «José-Luis»); correo en minúsculas; cumpleaños como lo guarda Socios (`MM-DD`, sin año), elegido en la
  tarjeta con día y mes.
* **Nunca pisa lo bueno.** El nombre solo si el de la ficha no sirve (emoji, frase, empresa, solo un nombre o el
  provisional del canal) y el nuevo es mejor (un nombre solo nunca reemplaza a otro nombre de pila); el de una empresa
  nunca se cambia. El correo solo si falta o está mal escrito. El cumpleaños solo si falta.
* **Nunca duplica.** No crea fichas. Si el correo ya es de otra ficha, no se propone: la tarjeta lo avisa («Gerencia
  las une en Posibles duplicados»). Un correo del equipo de D'CASA nunca se guarda en un cliente.
* **Al aprobar se revisa todo otra vez** (alguien pudo escribirlo a mano o otra ficha pudo quedarse con ese correo).
  Lo que la ficha ya tiene se salta («Ya tenía su correo»); si ya tenía todo, queda «Ya no hacía falta». Un dato mal
  escrito no se guarda: la vendedora lo corrige o lo borra. Se guarda con los permisos de quien aprueba y pasa por las
  reglas de Contactos; en la ficha queda una nota con el antes y el después.
* **No vuelve a pedir lo que ya se pidió.** Si alguien del equipo (o Juan) ya le pidió sus datos en ese chat en los
  días de Ajustes, Sofía no propone pedírselos otra vez: si contestó, propone guardarlos.

## Seguir por WhatsApp de seguimiento (2026-12-02)

Decisión de la dueña: el WhatsApp oficial solo deja escribir texto libre en las 24 horas que siguen al último mensaje
del cliente; pasado eso, un cliente caliente («apártame la cama, vuelvo en 4 o 5 días») se perdía o quedaba en
«Llámalo». Ahora Sofía propone seguirlo por el **segundo número** (el del QR), aunque nunca le haya escrito ahí. Su
respuesta llega a Conversaciones, a un chat nuevo de ese número, y la atienden Juan o la vendedora; Juan sabe de qué se
venía hablando. Los frenos viven en el servidor (`dcasa_conversaciones/models/seguimiento_qr.py`), para todos los
caminos.

* **Cuándo lo propone (en vez de «Llámalo»).** Venía por el WhatsApp oficial (a quien escribió por Messenger o
  Instagram no se le salta a WhatsApp: «Llámalo» como siempre); ya pasaron las 24 horas; el WhatsApp de seguimiento
  está encendido en Ajustes de Juan y conectado (se le pregunta al Worker **una vez por revisión**, y solo si hace
  falta); está caliente, o tibio con una cotización abierta (sin vencer) o un apartado (sin cobrar y sin vencer); y se
  le puede escribir primero. Si algo falla, «Llámalo» exactamente como antes; si el QR está conectado pero a ese
  cliente no se le puede escribir, «Llámalo» dice por qué («ya le escribimos el … y no ha contestado»). El salto al
  otro número se decide con las 24 horas **de verdad**: entre las 23 y las 24 (el margen con que se proponen los
  textos por el oficial) todavía es «Llámalo».
* **Un tope por día.** No propone más primeros mensajes de los que quedan hoy (el tope de Ajustes de Juan, 10 de
  fábrica, menos los que ya salen hoy). Los calientes primero; los que no caben quedan en «Llámalo» con el porqué.
* **El mensaje.** Tres plantillas nuevas (CRM › Configuración › Sofía › Mensajes de Sofía): tiene una cotización,
  tiene un apartado (con `{apartado}`, el número del pedido, y `{vence}`, hasta cuándo se le guarda) o le interesó
  algo. Dicen que es D'CASA, quién le escribe y por qué desde otro número («por el otro número ya no me deja
  contestarte»), sin precios ni montos y sin insistir. Desde el 2026-12-10 ya no lleva la frase «Si prefieres que
  no te escribamos por aquí, responde BAJA.» (la dueña la quitó; quien escriba BAJA igual queda en «No contactar»). No pide sus
  datos: es el primer mensaje por un número que no conoce. «BAJA por favor», «Baja gracias», «BAJA 🙏» o «dame de
  baja» valen igual que «BAJA» (ver SEGUIMIENTO_QR.md).
* **Al aprobar** («Seguir por WhatsApp de seguimiento») se revisa todo otra vez: si volvió a escribir por el oficial
  (ya se le puede contestar por ahí), si pidió que no lo contacten, si el chat es de otra ficha, si la oportunidad se
  cerró o si alguien ya le escribió primero por el QR, queda «Ya no hacía falta» y no sale nada. Si el QR no está
  conectado, sale un aviso y la propuesta sigue pendiente. Como «Enviar ya», la propuesta queda aprobada antes de
  llamar al Worker: un doble clic nunca escribe dos veces. Sale por `_dcasa_iniciar_en_qr`: queda en el libro de
  primeros mensajes (quién, cuándo, por qué y de dónde venía), fuera del horario o pasado el tope sale programado, y se
  abre el chat nuevo del QR. Desde el 2026-12-03 también se revisa **lo que dice el texto**: si habla de su cotización,
  que siga abierta y sin vencer; si habla de su apartado, que siga apartado, sin cobrar y con la misma fecha (si no,
  «Ya no hacía falta»: no se le dice algo que ya no es cierto). Y el cliente que atiende **otra vendedora** que está
  trabajando no se le quita por el otro número: sale el mismo aviso que con «Enviar ya».
* **Si el mensaje no sale** (el número no tiene WhatsApp, el puente llegó a su tope…), la tarjeta lo dice («No salió
  por el WhatsApp de seguimiento: …»), no «se reintenta solo». Ese intento **no cuenta** como «ya le escribimos» ni
  gasta el cupo del día: Sofía lo vuelve a proponer al día siguiente. Un mensaje **programado** vuelve a pasar los
  frenos a su hora (SEGUIMIENTO_QR.md).
* **En la tarjeta**, si el QR no está conectado o a ese cliente ya no se le puede escribir primero, dice por qué y no
  ofrece el botón de enviar (sí «Crear tarea»). Si saldría más tarde (fuera del horario o por el tope), dice cuándo.
* **Sin insistir.** Si el mensaje **salió** por el QR, no se vuelve a proponer en los «Días sin volver a escribirle
  primero» (30 de fábrica). Si se aprobó con «Crear tarea» (lo que la tarjeta aconseja con el QR caído) o el mensaje no
  salió, vuelve al día siguiente; si se **descartó**, a los días de «lo descartado no vuelve en» (7), como las demás.
  Quien acaba de seguirlo por el otro número no recibe además «Llámalo» ese mismo día (ni al revés). En el chat del QR
  que abrimos nosotros y el cliente nunca contestó, Sofía no propone contestar, recordar la cotización ni escribirle:
  sería insistir dos veces. Cuando contesta por ahí, es una conversación como cualquiera. Tampoco lo propone encima del
  seguimiento automático de Juan ni cuando ya se le escribió las veces del tope (ver «Sin insistir»).

## Asignar en bloque (pedido del dueño, 2026-12-20)

Para vaciar de una vez las propuestas de «Darle una vendedora», «Poner a su vendedora en la oportunidad» y «Llamarlo»
(había más de 6 mil pendientes). Se pide a **Brian** (`asignar_vendedora_en_bloque`, también por el MCP); la regla vive
en `models/bloque.py`.

* **Su vendedora de siempre**, en este orden: quien atiende su conversación, la de su última cotización o pedido (no
  cancelado), la de su oportunidad. Solo cuenta una persona del equipo de ventas activa (interna, no archivada, ni del
  portal, ni un asistente de IA, ni Juan). Se queda con ella siempre.
* **Sin vendedora** («huérfanos»): a donde diga quien aprueba con `destino`. De fábrica **la Zona de Ataque**: se le
  abre su caso (`dcasa.za.caso._abrir`, entra «por Gerencia», motivo «Nadie le dio seguimiento»; si ya tenía uno
  abierto, ese) y la oportunidad no cambia de vendedora. O **una vendedora** puntual (su nombre o su número de usuario:
  persona interna activa que no sea un asistente de IA). Si la Zona no está instalada o no tiene a nadie trabajando, o
  el nombre no es de una sola persona, **no se hace nada** y se dice por qué.
* **No se toca** (y se lista con su porqué, hasta 30): oportunidad cerrada o sin oportunidad, ficha de alguien del
  equipo, quien pidió que no lo contacten (al llamarlo o al pasarlo a la Zona), «asignar/sincronizar» a la que alguien
  ya le cambió la vendedora, y lo **dudoso**: su chat y su última cotización dicen dos vendedoras distintas (o, sin
  vendedora en el chat, la cotización y la oportunidad). Que la oportunidad diga otra cosa que el chat no es dudoso: es
  lo que «Poner a su vendedora» corrige.
* **Qué cambia** (con los permisos de quien aprueba): la oportunidad pasa a la vendedora (nota en su historial, sin
  correo de «te asignaron»); lo demás pendiente de esa oportunidad pasa a ella (como «Aprobar»); en «Llamarlo», la
  tarea de llamada queda para ella (si ya había una, se le pasa; si no, se crea). El chat solo si está con una persona
  y nadie lo atiende (o quien lo atendía ya no está); el que lleva Juan no se toca. La propuesta queda aprobada con
  «En bloque: …».
* **Primero simula** (`confirmar=false`, de fábrica): dice lo mismo que hará y no cambia nada. Con `confirmar=true`
  se aplica al momento (el dueño quitó el visto bueno para este reparto el 2026-12-20) y deja el **resumen en el chat
  interno** («#Agente de Programacion»): cuentas y vendedoras, con el nombre de quien la aplicó y sin nombres de
  clientes. Cuando lo que siguió en segundo plano termina, deja ahí mismo el resumen final. Solo Gerencia.
* **Asistentes de IA** (pedido del dueño, 2026-12-20: «Duet necesita todos los permisos para poder asignarlos»):
  «Los asistentes de IA de Gerencia pueden aplicar la asignación en bloque» (Ajustes de Juan › Sofía; parámetro
  `dcasa_sofia.bloque_ia_gerencia`, **encendido de fábrica**; solo lo cambia Gerencia y queda anotado en los ajustes).
  Encendido: un usuario agente de Brian **con Gerencia de ventas** ve la herramienta y la aplica (queda en la bitácora
  de Brian y el resumen del chat interno dice «(asistente de IA)»). Apagado: ni la ve, y Sofía no lo deja aplicar. El
  agente de la Zona (Stacy) no la ve nunca; **Juan, nunca**; con los agentes pausados no aplica nada.
* **Miles**: lotes de 200, cada propuesta en su savepoint (una que falla no frena a las demás), sin consultas por
  cliente (la última cotización de todos en una sola consulta). Al aprobar corre el primer lote; el resto lo sigue el
  cron «Sofía: asignar en bloque» (de a 90 s, confirmando entre lotes), solo con lo que estaba pendiente al aprobar. Una
  sola a la vez; la simulación dice cómo va (`en_segundo_plano` / `ultimo_trabajo`). El progreso vive en el parámetro
  `dcasa_sofia.asignar_bloque_trabajo` (borrarlo detiene lo que falta). Respeta el candado de la revisión de Sofía.

### Los acumulados: los clientes que nadie siguió (`tipos=acumulados`, 2026-12-20)

El dueño: «esos 6000 casos son todos estos meses que se han ido acumulando clientes y que nadie le pudo dar
seguimiento, pero que Hillary sí les está dando». El mismo reparto alcanza a las **oportunidades**, no solo a las
propuestas de Sofía. Se pide aparte (`tipos=acumulados`; nunca entra de fábrica ni mezclado con los otros tipos) y usa
la misma maquinaria (simular primero, lotes de 200, cron, progreso, resumen en el chat interno). La regla vive en
`models/bloque_acumulados.py`.

* **Qué es un acumulado**: una oportunidad abierta (ni ganada, ni perdida, ni archivada) **que nació de una
  conversación** y que nadie sigue: ni quien atiende su chat, ni la vendedora de su última cotización o pedido, ni la
  de la oportunidad son una vendedora de verdad (equipo de ventas, interna, activa; Juan y los asistentes de IA no
  cuentan), y que no está ni estuvo en la Zona de Ataque.
* **Quien tiene vendedora se queda con ella**: no se le cambia nada; solo se cuenta (y por vendedora).
* **No se tocan, contados con su porqué**: ya está en la Zona · ya pasó por la Zona (caso cerrado: no vuelve a entrar)
  · sin ficha de cliente · alguien del equipo · «No contactar» · ya compró (una factura pagada, el «ya compró» de los
  seguimientos de Juan) · sin celular · con movimiento en los últimos N días si se pide `tipos=acumulados:N` ·
  repetidos por celular (un solo caso por cliente: va la oportunidad más nueva; si ese celular ya está en la Zona o
  ya tiene vendedora en otra oportunidad, ninguna).
* **A dónde van** (`destino`): **`zona`** (de fábrica) abre su caso en la cola, «por Gerencia», motivo «Nadie le dio
  seguimiento», y le toca a quien diga el turno de la Zona; la oportunidad no cambia. **Una persona de la Zona**
  (Hillary): el caso se abre a SU nombre y la oportunidad queda con ella. **Una vendedora**: la oportunidad (y el chat
  con una persona que nadie atiende) quedan con ella, sin caso en la Zona.
* **`limite`**: cuántos clientes van al destino como máximo (las oportunidades más nuevas primero); lo demás queda
  para otra vuelta. Sirve para entrar de a tandas (500, luego otras 500) sin inundar la cola.
* **Simular es rápido**: cuenta todo en una pasada con unas pocas consultas (oportunidades, chats, fichas, última
  cotización, facturas pagadas, casos de la Zona), nada por registro; lista una muestra de 10 de los que irían y
  hasta 30 de los que no. Al aplicar, el plan se vuelve a calcular en cada lote: lo que ya entró no se repite.
* **Escribirles después** («enviarles mensajes de forma fácil»): no hay envío masivo nuevo. Ya en la Zona, cada caso
  se trabaja con lo de siempre: `enviar_plantilla_oficial` (plantilla aprobada por Meta; la ventana de 24 horas de un
  cliente viejo está cerrada) con sus frenos — «No contactar», «ya compró», botón rojo, el tope de dinero del mes y,
  para quien nunca escribió al oficial, cotización o carrito abierto y el tope de primeros contactos del día — o
  `escribir_al_cliente` por el WhatsApp de seguimiento con su ritmo. Un asistente de IA de Gerencia puede mandarla a
  un caso que quedó a nombre de la persona de la Zona mientras ella no lo haya tomado (lo prueba
  `dcasa_zona_ataque/tests/test_sofia_bloque_acumulados_zona.py`).

## Lo que no hace (y por qué)

* **No toca el proceso de Juan.** Revisar no escribe en conversaciones ni en oportunidades. No se mete con un cliente que
  está conversando con Juan ahora (escribió hace menos de 2 horas y lo atiende Juan), ni con quien Juan está por
  mandarle su seguimiento automático (en las próximas 2 horas, o ya lo está mandando). Si Juan lo tenía para más
  adelante, la propuesta lo dice: al escribirle una persona, la conversación pasa a ella y ese seguimiento ya no sale
  (como siempre que una vendedora escribe). Repartir asigna la **oportunidad**, nunca el chat.
* **No escribe sola.** «Enviar ya» manda el mensaje por la misma ruta que la pantalla de Conversaciones
  (`enviar_respuesta`), con quien lo aprueba como autora: la conversación pasa a ella y Juan calla, como siempre.
  «Abrir el chat con este mensaje» deja el texto escrito en la caja del chat, sin enviarlo. El texto pasa al chat una
  sola vez (por el almacenamiento de la pestaña, no por la dirección): recargar la página no lo vuelve a poner.
* **Nunca dos veces.** Enviar confirma la base a mitad de la petición (antes de llamar al Worker): la propuesta queda
  aprobada en esa misma confirmación. Un doble clic, otra persona o Odoo repitiendo la petición la encuentran resuelta;
  si fue la misma persona hace un momento, contesta «ya quedó» en vez de un error.
* **No inventa cifras.** Los mensajes de respaldo salen de plantillas (CRM › Configuración › Sofía) con datos que Odoo ya sabe: el
  nombre de pila, lo que le interesó, el número de su cotización y hasta cuándo vale. Una plantilla no acepta claves
  que Sofía no sabe llenar. Sin precios ni cifras del programa Socios: eso lo confirma la vendedora. Si lo que anotó
  Juan («lo que le interesó») o lo que dijo el cliente («para cuándo») trae un monto, no se usa: también un número
  suelto de tres cifras o más («sofá de 599») o con separador de miles («en 1,200»). Y «lo que le interesó» nunca es
  un texto interno: si la oportunidad se llama como la nombra el sistema («Creada por Ana desde la bandeja.»,
  «Consulta», la lista de una cotización) o es una frase larga, el mensaje dice «nuestros muebles».
* **Las plantillas se revisan al guardarlas.** Cada mensaje acepta solo las claves que ahí siempre tienen dato (el
  aviso dice cuáles), escritas tal cual: `{Nombre}`, `{cotización}` o `{ nombre }` no se aceptan, ni una llave suelta.
  Y un mensaje que todavía trae llaves **no se envía** (ni se pasa al chat): la tarjeta pide corregirlo.
* **No escribe a quien pidió que no lo contacten**, ni a empleados, usuarios o la empresa propia. Fuera de las 24 horas
  de Meta no ofrece escribir por ese canal (Meta lo rechazaría): propone llamar o, si se puede, seguir por el WhatsApp
  de seguimiento.
* **El mensaje lo escribe la IA; la plantilla es el respaldo** (pedido de la dueña, 2026-12-07). Cada propuesta con
  mensaje (seguimiento, cotización por vencer, seguir por el WhatsApp de seguimiento) nace con el texto de su plantilla
  y, en poco rato, un cron corto (`dcasa.sofia.propuesta._cron_redactar_con_ia`, de a pocas, con tiempo máximo) lo
  reemplaza por el que redacta Juan (la versión «medio» de `sugerir_versiones`) leyendo los últimos mensajes de ese
  cliente. La tarjeta dice «Escrito por IA» o «Plantilla», y la vendedora puede editarlo o pedir «Redactar de nuevo»
  (`dcasa.sofia.redactar_propuesta`). Si la IA no está, no contesta, el cliente no tiene mensajes que leer, el texto trae
  un `[CONFIRMAR…]` o una llave sin llenar o la guardia de salida no lo deja pasar, queda la plantilla y se anota por qué
  (`ia_nota`): es un respaldo, no un error. La posdata de datos se sigue agregando por código al
  final; «Pedir sus datos» se queda con su plantilla (pide campos exactos). Lo ya redactado no se vuelve a pedir, y
  nada de esto envía nada: el gasto de IA lo cuenta el Worker de Juan (una llamada por propuesta) y la vuelta se detiene
  si Juan está apagado o falla seguido. El chat de un cliente que ya está en la Zona de Ataque no se le pasa a la IA.

## Seguridad

* `dcasa.sofia.propuesta` y `dcasa.sofia.corrida` son de solo lectura por RPC (ACL). Regla de registro: la vendedora
  solo ve las propuestas que son para ella y nunca las de repartir; Gerencia ve todas.
* Los métodos de la pantalla (`panel`, `analizar`, `aplicar`, `descartar`) exigen el grupo de ventas en el servidor,
  leen la propuesta como el usuario (la regla de registro manda), la bloquean antes de resolverla (`FOR UPDATE NOWAIT`)
  y validan cada argumento. Cada acción corre con los permisos de quien la aprueba (sin `sudo`): asignar exige
  Gerencia; guardar sus datos pasa por las reglas de Contactos (sin repetir el correo de otra ficha).
* Antes de hacer algo se revisa otra vez lo mismo que miró la revisión, porque entre la revisión y el clic pasa el día:
  que el cliente no pidió que no lo contacten, que el chat sigue siendo de esa ficha, que no está conversando con Juan
  ni Juan está por escribirle, que nadie del equipo le escribió (escribirle), que la cotización sigue sin confirmar y
  con la misma fecha (su cotización vence), que todavía faltan sus datos (pedirlos), que sigue esperando (contestar),
  que nadie cambió la vendedora y que el chat lo sigue atendiendo ella (repartir), y que a la ficha todavía le faltan
  esos datos y nadie más tiene ese correo (guardar). Si no, la propuesta queda «Ya no hacía falta» y no se hace nada.
* «Pedir sus datos» solo cuenta como pedido (para no repetirlo en 30 días) si el mensaje salió: con «Enviar ya», o con
  «Abrir el chat» y una vendedora escribió después en ese chat. Si alguien descarta «Escribirle», tampoco se le piden
  los datos aparte en esos días.
* Una sola revisión a la vez (candado de la base) y el botón no vuelve a revisar si alguien lo hizo hace menos de un
  minuto. Si dos revisiones se cruzan, la segunda no duplica: lo que ya existe se salta. Una revisión solo reescribe
  lo que cambió de una propuesta pendiente (menos choques con quien la está aprobando) y lo que pasa del tope de la
  pantalla queda pendiente (no se marca «ya no hacía falta»).
* Revisión adversarial (2026-11-05): ningún hueco de permisos; se arreglaron el doble envío, la revisión al aprobar, el
  texto en el chat de un solo uso, el conteo de datos pedidos, montos en los mensajes, contestar a quien ya compró, lo
  descartado que tapaba lo demás y el conteo de avisos de Telegram. Pendiente a propósito: si Gerencia envía una
  propuesta de una vendedora, sale con su nombre y la conversación pasa a Gerencia (como en el chat).

## Cada mañana

El cron «Sofía: revisión del CRM de cada mañana» corre cada 30 minutos y solo hace algo una vez al día: dentro del
horario de Ajustes de Juan, media hora después de abrir. Si «Resumen por Telegram» está encendido, cada vendedora con
Telegram vinculado recibe cuántas cosas tiene y las 5 más urgentes, y Gerencia el resumen (lo de repartir y cuántas
tiene cada vendedora). El aviso nunca hace fallar la revisión.

### Si algo falla (el latido, 2026-12-03)

Para que se pueda distinguir «todo al día» de «Sofía no corrió»:

* **Gerencia recibe su mensaje todas las mañanas**, también sin nada pendiente («Sofía revisó el CRM: todo al día»).
  Si un día no llega, algo pasó.
* **Lo de un solo registro no tumba la revisión.** Si una conversación o una oportunidad trae un dato raro, se anota
  en el registro del servidor, se cuenta, y se sigue con las demás. El resumen de Gerencia lo dice («Sofía no pudo
  revisar 1 registro»).
* **Si la revisión de la mañana falla**, Gerencia recibe un aviso por Telegram («Sofía no revisó el CRM hoy»), una sola
  vez al día, y se reintenta sola cada media hora.
* **Otro cron, «Sofía: ¿revisó el CRM hoy?»**, avisa si pasaron los minutos de Ajustes desde que abrimos (90 de
  fábrica) y no hubo revisión de la mañana. Es otro a propósito: sirve justo cuando el primero está apagado o no llega
  a correr. Con 0 minutos no se avisa.
* En el registro del servidor queda una línea por revisión: cuántas propuestas, cuántas nuevas y cuántos errores.

## Pruebas

`addons/dcasa_sofia/tests/`: reglas puras (`test_reglas.py`), motor, permisos, aprobar cada acción, lo que ya no hace
falta, descartar, la revisión de la mañana y Telegram (`test_sofia.py`), lo que arregló la auditoría del 2026-12-03
(`test_sofia_auditoria.py`: sin insistir, textos seguros, si algo falla y el WhatsApp de seguimiento), el WhatsApp de
seguimiento (`test_sofia_qr.py`:
lo propone en vez de «Llámalo» y cuándo no, el tope del día con los calientes primero, una sola pregunta al Worker,
aprobar escribe por el QR y queda en el libro, el doble clic, «ya no hacía falta», el QR caído, lo descartado y las
plantillas nuevas al actualizar), y en el navegador revisar, descartar y abrir el
chat con el mensaje escrito (`test_sofia_navegador.py`). La pantalla (`test_sofia_pantalla.py`): lo urgente arriba y
en azul, el filtro por tipo y por vendedora con conteos que cuadran, «Todo al día», «Listo por aquí» con «Ver todo»,
que no salte al aprobar o descartar, y el scroll con la rueda (computadora) y con el dedo (celular) mandados por el
protocolo de Chrome, con los filtros a la vista. Asignar en bloque: `test_sofia_bloque.py` (y su herramienta en
`dcasa_brian/tests/test_sofia_bloque_brian.py`; el destino Zona en `dcasa_zona_ataque/tests/test_sofia_bloque_zona.py`;
los acumulados en `test_sofia_bloque_acumulados.py` y `dcasa_zona_ataque/tests/test_sofia_bloque_acumulados_zona.py`).

## Siguientes etapas (ideas, sin hacer)

* Mensajes redactados con IA a partir de la conversación (con tope de gasto propio y sin cifras).
* Plantillas aprobadas de WhatsApp para escribir fuera de las 24 horas (por el oficial; hoy se sigue por el número del
  QR).
* Leer el nombre que el cliente contesta y proponer corregir su ficha.
