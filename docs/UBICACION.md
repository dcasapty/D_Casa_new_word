# Ubicación exacta de entrega (`dcasa_ubicacion`)

Nació en Baby Caleb (2026-11-25, con la idea de Nébula y sus fallas corregidas) y se trajo a D'CASA el 2026-11-26
(diseño aprobado en [superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md](superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md)).
El pedido de origen: que el cliente ponga su ubicación en tiempo real desde el chat, desde la página o por texto, que haya
algo que confirme que la dirección está bien puesta y que el comprobante lleve un QR que abra Waze y Google Maps al chofer.
Mapa: **Google Maps**.

## Cómo quedó en D'CASA (lo que cambia frente a Baby Caleb)

- **Chofer, no motorizado.** D'CASA no trabaja con motorizados: todos los textos dicen «chofer», sin ícono ni palabra de moto.
- **Sin corredores.** Los choferes de D'CASA no usan corredores (autopistas de peaje). **No se afirma** que los enlaces de
  Waze o Google Maps evitan peajes (no se confirmó): cada chofer activa «Evitar peajes» en su teléfono, la página del chofer
  muestra «Ruta sin corredores» y la Guía lo explica. Los km de la tabla de envíos se midieron en carro, por corredores:
  volver a medirlos sin corredores está pendiente (ver `PRIORIDADES.md` y «Medir el archivo para otro punto de salida» en
  `docs/ENVIOS.md` de Baby Caleb).
- **Retiro en tienda.** D'CASA tiene tienda física. Si el cliente marca su casa en el mapa, se elige sola la entrega a
  domicilio (no si hay un pago en curso); «Retiro en tienda» sigue disponible y no pide mapa, ni saca QR, ni recibe los
  avisos de entrega (`models/delivery.py`, `_dcasa_ubic_elegir_domicilio`; `tests/test_retiro_en_tienda.py`).
- **Avisos encendidos:** pedir la ubicación al confirmar una venta a domicilio y «🚚 Sale hoy».
- **Juan sin emojis.** El asistente de D'CASA escribe sin emojis; las líneas que copia tal cual de una frase escrita por Odoo
  (los pasos 1️⃣ 2️⃣ 3️⃣, el 📍) conservan los suyos (`juan/src/dcasa/salvaguardas.ts`, `limpiarForma`).
- **Marca, voz y datos de D'CASA:** azul `#1340B1`, amarillo `#FED00F` (nunca sobre blanco), Anton/Oswald/Inter, tuteo, ITBMS.
- **Lo que no se trajo:** `dcasa_correo` de Baby Caleb, `docker/negocio.env` y todo `dcasa_envios` (punto de salida propio y
  límite de km: `dcasa_ubicacion` no los necesita).
- **Tarifa:** hoy «en revisión»: el mapa dice «por cotizar» hasta que Gerencia la apruebe.
- **Las dos entregas de la web (2026-12-15):** «Te lo llevamos a tu casa» exige la casa marcada y confirmada en el mapa
  («¿Esta es tu dirección?» › «Sí, aceptar»; la dirección escrita no basta) y solo se paga con precio de la tabla para
  ese punto; si no, no sale. «Lo retiras en una sucursal de Ferguson» es otra opción (flete de $5.00, sin colchones).
  El flete nunca reemplaza la entrega a domicilio. Ver [ENVIOS.md](ENVIOS.md#las-dos-entregas-de-la-tienda-web-a-domicilio-o-retiro-en-una-sucursal-de-ferguson-2026-12-15).

## En palabras sencillas

- **En la web**, al poner la dirección de entrega el cliente elige **«Marcar en el mapa»** (con «Usar mi ubicación» o
  moviendo el mapa debajo de un pin fijo, con un buscador de barriadas, PH y lugares conocidos) o **«Escribirla»**. Con el punto, la barriada, el
  corregimiento, el distrito y la provincia se llenan solos con la tabla de la calculadora de envíos y el **precio del
  envío sale solo**. Antes de seguir ve **«¿Es aquí?»** con el mapa de cerca.
- **En el chat, primero la barriada y la ubicación exacta después** (la dueña, 2026-12-10): para saber cuánto cuesta el
  envío, Juan le pregunta al cliente por texto su barriada o sector y le da el precio de la calculadora. Cuando dice que
  sí (lo quiere con ese envío), le pide la ubicación exacta para el chofer, como en cada canal:
  - **WhatsApp y Telegram**: el cliente comparte su ubicación con el clip (📎 › Ubicación). Juan la guarda como su punto
    de entrega (si el envío de su barriada ya está sumado, no le repite el precio).
  - **El punto exacto manda sobre la barriada escrita** (revisión del 2026-12-10): si su punto cae en otro lugar de la
    tabla con otro precio, la cotización se corrige sola y Juan le dice «Con tu ubicación exacta el envío queda en $X»
    (el número de la calculadora; la promoción se vuelve a calcular con el punto de verdad). Si la venta ya tiene un pago
    en curso, ya está confirmada o el envío lo puso una persona, no se toca: queda una nota en la venta con los dos
    lugares y los dos precios, y Juan pasa la conversación a una vendedora. Con el mismo precio no cambia nada.
  - **Un enlace de Google Maps o de Waze** pegado en cualquier chat también sirve: Juan saca el punto del enlace.
  - **Instagram y Messenger** (no comparten ubicación): Juan manda un **enlace de un solo uso**
    (`https://dcasapty.com/u/…`) amarrado a esa conversación. El cliente marca su punto en el mapa y Juan le escribe
    solo con el precio: **no copia ni pega nada**. Si el envío ya está en su cotización, el enlace va amarrado a ella:
    con el mismo precio Juan le dice «🚚 Ya quedó para el chofer: el envío ya está en tu cotización S…» (nunca «¿Te lo
    sumamos?»), con otro precio la corrige como con el clip, y si no se puede tocar, a una vendedora.
- **El comprobante** lleva un **QR para el chofer**: abre una página con **«Abrir en Waze»**, **«Abrir en Google
  Maps»**, la dirección, la referencia, quién recibe, la foto de la casa, «Llamar» y «💬 Avisar que llegué». Sirve
  mientras el pedido no se entregue, se cierra 3 días después de entregado (o al cancelar) y no deja cambiar nada.
  **En el papel (2026-12-14):** el cuadro es compacto (QR de 22 mm como los demás, «Recibe · Si no contesta» en un
  renglón) y la invitación a Google va en la franja de garantía, cambios y términos, no en una fila aparte; una factura
  pagada no repite «Términos de pago». Así una compra web normal sale en **una hoja** (antes la invitación se iba sola
  a una segunda hoja casi en blanco y «Imprimir documentos» daba 5 páginas; ahora 3). Lo cuida
  `dcasa_ubicacion/tests/test_pdf_corto.py` (el PDF real solo donde hay wkhtmltopdf; en el CI, el HTML).
- **El panel y Brian (MCP)**: la venta muestra el punto con sus dos botones; Brian da la ubicación de una venta, crea
  el enlace para mandarlo a mano y guarda un enlace de Google Maps que el cliente mandó por otro lado.

## Cerrar la brecha del envío (2026-11-25, segunda vuelta)

Gerencia (Baby Caleb): «el dolor número uno son los pedidos devueltos». Lo que se agregó:

- **El número de casa y las indicaciones van siempre**, como en PedidosYa: en el checkout (con el mapa o escrita), en la
  página del enlace y en el chat (Juan las pregunta y las guarda con `guardar_indicaciones`; Andrés muestra un campo
  «🏠 Número de casa e indicaciones»).
- **Andrés (chat de la web)**: «Usar mi ubicación actual» ahora es precisa (antes, a propósito, unos 100 m: solo para el
  precio). Si el cliente escribe el número de casa, el punto y las indicaciones se guardan en SU carrito
  (`POST /dcasa/brian/v1/carrito/ubicacion`) y el checkout los trae: solo toca «Sí, aquí es».
- **El link de pago** (la página del pedido) y **«¡Gracias por su compra!»**: si va a domicilio y falta la casa (sin
  punto confiable o sin número de casa), una tarjeta «📍 Marcar mi casa en el mapa» (`/u/pedido/<id>?access_token=…`,
  con el permiso del pedido). Al confirmar, el envío del pedido se recalcula **solo si es un carrito o una cotización
  sin pago en curso (también uno recién abierto que la pasarela tiene en borrador, como Tilopay) y sin un envío que
  puso una persona**; si no, el equipo recibe una nota con el precio de la tabla.
  «Volver a mi pedido» solo sale si llegó desde la página del pedido.
- **El enlace del chat**: el mensaje trae tres pasos (1️⃣ abra, 2️⃣ «Mi ubicación» y permita, 3️⃣ casa y «Sí, aquí es»),
  la vista previa muestra un pin en un mapa y, en WhatsApp de la API oficial, además sale el **botón nativo «Enviar
  ubicación»** (`location_request_message`). Si algo falla, la página ofrece **«Copiar mi ubicación»** y **«Mandarla por
  WhatsApp»** (un enlace de Google Maps que Juan sabe leer).
- **El equipo lo ve en el chat de Odoo**: cuando llega la ubicación, un aviso interno con la zona, la calle, la casa, el
  envío y de dónde salió el punto (sin coordenadas: la ruta está en la ficha y en la venta).
- **Sin mapa no se acepta un GPS impreciso** (más de 100 m: en una computadora el «GPS» sale de la conexión a internet y
  puede errar por kilómetros): «📍 Su teléfono no da la ubicación exacta. Active la ubicación precisa y toque «Mi
  ubicación» en su puerta, o busque su barriada 👇», y no se muestra el precio. Andrés tampoco guarda un GPS impreciso.
- **En el checkout, «Confirmar» cuenta como el «Sí, aquí es»** si el punto es bueno; si falta algo, la página baja al
  bloque, dice qué falta y lleva el foco. El bloque solo sale (y solo se exige) en la dirección de entrega, no en la de
  facturación. «Escribir» no borra un punto confiable guardado, salvo que lo escrito nombre otro distrito o sea otra
  calle (se mudó: el punto viejo ya no es su casa).

| Canal | Ubicación fija | En tiempo real | Botón «Enviar ubicación» | Enlace de Maps o Waze | Enlace de un solo uso |
|---|---|---|---|---|---|
| WhatsApp (API oficial) | Sí | No (Meta no la entrega) | Sí (nativo) | Sí | Sí |
| WhatsApp (QR) | Sí | Sí (el primer punto) | No (sin botones) | Sí | Sí |
| Telegram | Sí | Sí | No | Sí | Sí |
| Instagram / Messenger | No | No | No | Sí | Sí |
| Chat de la web (Andrés) | — | — | «Usar mi ubicación actual» | — | — |

## Lo que vive el cliente en el navegador (2026-11-25, auditoría 2)

- **El aviso de cruce ya no se salta**: si escribió otro distrito (el regalo para la mamá en San Miguelito) y el punto
  cae en otro (tocó «Mi ubicación» en La Chorrera), «Confirmar» baja a la tarjeta con **«📍 Es aquí» / «🏠 Es otra
  casa»** en lugar de «Sí, aquí es». El servidor también lo exige (`dcasa_ubic_cruce_ok`). Bajo «Mi ubicación», «¿Es
  para otra casa? Búsquela 👇». Sin mapa, el aviso dice «busque la barriada», no «mueva el mapa».
- **Un arrastre sin querer no cambia la casa**: en el teléfono el mapa se mueve con dos dedos (`cooperative`; con uno
  baja la página), es más bajo (300 px como mucho) y tras el GPS o una búsqueda la página deja el pin y la tarjeta
  encima de la barra fija de «Confirmar». Si el pin se movió más de 30 m después de un «Sí» o de un GPS bueno,
  «Confirmar» pregunta «👆 Movió el pin. ¿Es aquí?». Cambiar a Satélite no quita el «sí».
- **Sin señal no se traba**: «📶 Sin señal. Toque para reintentar»; «Confirmar» y volver la conexión piden la zona otra
  vez. En `/u`, «Ese punto no sirve» solo cuando de verdad no sirve. Pasado el tope de visitas, las páginas salen con
  su plantilla, «Reintentar» y WhatsApp.
- **Con cuenta, el punto del chat de la tienda llega**: Odoo no pasa por el formulario si ya tiene dirección, así que
  `/shop/checkout` pregunta arriba «¿Le entregamos ahí?» («Sí» abre su dirección con ese punto; «No» lo olvida).
  «Agregar dirección» no lo trae. Andrés ya no promete «al pagar ya estará marcada», y con un GPS impreciso guarda al
  menos la casa que escribió.
- **WhatsApp sin «�»**: todos los enlaces del sistema son `api.whatsapp.com/send` (`dcasa_base/whatsapp.py`: también
  los de abonos, «Enviar por WhatsApp» de la cotización, Mi cuenta y Socios); `wa.me` cambiaba los
  emojis en WhatsApp Web y en Instagram.
- **Sin callejones**: sin permiso de ubicación, lo que falta es buscar la barriada (y una línea de cómo permitirla); si
  la barriada no está en la tabla, «💬 Mándenos su dirección por WhatsApp» con lo que buscó y su casa.
- **La invitada que vuelve atrás** desde «Método de entrega» vuelve a SU dirección (con el punto, la casa y quién
  recibe), no a una vacía.
- **El link de pago**: «Marcar mi casa» va antes de «Aceptar y firmar» / «Pagar»; «Cambiar» es un botón de 48 px.
- **«Escribir»**: la calle se llama «Barriada o calle» (el número va aparte), el número de casa se pide después de la
  ciudad y «Departamento, suite» vacío no sale.
- **El chofer**: con un punto aproximado, «Llamar» arriba como sin punto; de usted y sin «tienda».
- **Lo que encontró la compra en staging (2026-11-26)**: (1) con un punto «Fuera de nuestra lista» (lejos de todos
  los lugares, o sin tabla de lugares) el mapa no llena «Barriada o calle» ni «Ciudad»; «Confirmar» no avanzaba y el
  aviso del navegador quedaba detrás de la barra fija. Ahora la página trae ese campo al centro con el foco. (2) Si
  escribía la calle justo antes de «Confirmar», la página volvía a mirar la zona («⏳ Un momento») y había que tocar
  «Confirmar» otra vez; ahora sigue sola cuando llega la zona. **Sin la tabla de lugares cargada, todo punto sale
  «Fuera de nuestra lista» y el envío «se lo confirmamos»**: se carga en Envíos › Tarifa › «Cargar lugares y tarifa
  desde el archivo» (`docs/ENVIOS.md`).

## Auditoría de claridad del formulario de dirección (2026-11-28)

La persona responsable pidió revisar qué tan intuitivo es llenar la dirección con el mapa y el pin, en especial para quien no
está acostumbrado a comprar en línea. Se recorrió a 390 px como un cliente nuevo (carrito → dirección → «Confirmar» con todo
vacío, sin ubicación, sin número de casa, con correo y celular repetidos, con un punto lejano) y se midió qué decía la página
en cada paso. **Estaba bien:** los avisos de lo que falta («📍 Toca «Mi ubicación»…», «🏠 Escribe tu número de casa») salen
junto al campo, a la vista y con el foco; «Confirmar» cuenta como el «Sí»; la zona y el envío salen solos. **Se arregló:**

| Hallazgo | Arreglo |
|---|---|
| Lo primero que se veía eran dos pestañas («Mapa» y «Escribir») sin decir cuál usar, y la calle y la ciudad más abajo parecían pendientes | Una instrucción de una línea arriba: «Toca «Mi ubicación» y listo: tu calle y tu ciudad se llenan solas. Solo falta tu número de casa.» (se esconde al llegar el «Listo») |
| Después del «Listo» seguían a la vista «Barriada o calle», «Ciudad» y el código postal: no se sabía si había que tocarlas | Con el punto confirmado y la calle y la ciudad llenadas por el mapa, esas filas se esconden y un renglón dice «Tu dirección: Villa Lucre, La Chorrera. Solo falta tu número de casa.» con «Corregir». Nunca esconde un campo vacío ni lo que escribió el cliente, ni en «Escribir» |
| Un correo o celular repetido salía como dos titulares rojos enormes, sin salida | Un aviso legible (16 px, caja con borde rojo oscuro) y dos botones: «Entrar a mi cuenta» (vuelve al pago) y «Escribirnos por WhatsApp». El texto del mensaje no cambia (privacidad: no dice de quién es el dato) |
| Un punto a más de 25 km de cualquier lugar de la tabla decía «no está en Panamá (o está en el mar)», falso para un lugar real lejano | «Ese punto queda lejos de donde entregamos (o está en el mar). Revisa el mapa y marca el lugar de entrega; si es correcto, escríbenos por WhatsApp.» |

**Cómo se garantiza que no vuelva a perderse:** las pruebas de navegador a 390 px (`test_auditoria_cliente.py`) fijan el resumen
y que la calle se esconda con el punto confirmado y se vea sin él; la de modelos fija el texto del punto lejano.
**Pendiente (no se hizo):** unir en un solo aviso el celular y el correo repetidos; probar con personas reales (una prueba
con 3 o 4 personas que nunca compraron en línea es lo que mejor dice si algo sigue confuso).

## De dónde sale cada punto (y qué tan fiable es)

| Origen | Cómo se ve | Fiable |
|---|---|---|
| `gps` | «Ubicación del teléfono (±N m)» | Sí, si la precisión es de 100 m o menos |
| `pin` | «Marcada en el mapa» | Sí |
| `whatsapp` | «Compartida por WhatsApp» (o Telegram) | Sí |
| `enlace` | «De un enlace de Google Maps o Waze» | Sí |
| `busqueda` | «Buscada en el mapa» (una dirección de Google sin mover el pin) | Regular: se le pide confirmar |
| `escrita` | «Escrita a mano» | No: el chofer llama antes |

## Cómo se confirma que está bien puesta

1. **«¿Es aquí?»**: el mapa a nivel de calle con el pin, la zona deducida y el precio. Hasta que el cliente toca «Sí,
   aquí es», el punto no cuenta como confirmado.
2. **Precisión del GPS**: si el teléfono da más de 100 m de error, se le pide mover el mapa hasta su puerta.
3. **Lo escrito contra el punto**: si escribió una barriada o un distrito y el pin cae en otro distrito, se le avisa
   («Su punto está en San Miguelito y escribió Arraiján: ¿cuál es?»).
4. **Dentro de Panamá y de la cobertura**: fuera de Panamá no se acepta; más lejos de lo que se envía («Cotizar aparte
   desde»), se acepta pero el envío se confirma por WhatsApp.
5. **La referencia** («casa verde de portón negro, frente al chino») es obligatoria con el mapa.

## Los avisos de la entrega (2026-11-25, tercera vuelta: `models/avisos.py`)

Criterio: la gente no lee: íconos y pocas palabras, y lo más fácil para el cliente.

- **Al comprar, si su casa no está en el mapa** (escrita a mano, buscada sin mover el pin, GPS de más de 100 m o sin
  punto) y la venta va a domicilio, al confirmarla se le pide **una vez**: el asistente le escribe «🛍️ ¡Gracias por su
  compra! 📍 Para que el chofer llegue directo a su casa, márquela aquí: …» con el enlace de un solo uso ligado a la
  venta. Si no puede escribirle, la vendedora (o el responsable por defecto de Ajustes de Juan) recibe el pendiente
  «📍 Pedirle la ubicación de entrega» y en la venta tiene **«📲 Pedir ubicación por WhatsApp»** (WhatsApp con el
  mismo texto). El pendiente se cierra solo cuando el cliente marca un punto confiable. Nunca hace fallar la venta ni el pago.
- **Con la venta ya confirmada**, el «listo» no habla de precio: «✅ ¡Listo! Ya tenemos su casa: Villa Lucre, San
  Miguelito. 🏠 Casa 24. Su pedido S00042 irá a esa dirección.» Lo cobrado no se cambia: si la tabla da otro envío
  para esa zona, queda una nota en la venta para que el equipo decida.
- **Antes de comprar**, el «listo» del enlace dice el precio de la tabla solo si no hay promoción de envío para esa
  zona; si la promoción ya aplica (con la cotización abierta del chat), no dice cifra («🚚 Su envío tiene promoción:
  ¿le confirmo cuánto le queda?») y Juan la da con su frase; si depende de la compra, dice «(precio normal)» y que hay
  promoción.
- **El día de la entrega**, una persona toca **«🚚 Sale hoy: avisarle»** (en la venta, en la entrega, para varias desde
  Acciones de la lista, o Brian): «🚚 ¡Hoy le llega su pedido S00042 a Villa Lucre! ¿Habrá alguien en casa para
  recibirlo? ✅ Sí / 📍 Cambiar» (sin punto, con el enlace del mapa). Una vez por venta y por día. Juan entiende la
  respuesta: si dice que sí, agradece; si no habrá nadie o quiere otro día u hora, la pasa a una vendedora (la fecha la
  confirma siempre una vendedora); si quiere cambiar el lugar, le manda el enlace, que queda ligado a esa venta, y el
  equipo recibe un pendiente para que el chofer abra otra vez la ruta. Si el mensaje no se pudo enviar (Worker
  caído), se puede volver a avisar ese mismo día.
- **¿Cuándo le escribe sola?** WhatsApp por QR y Telegram, siempre; WhatsApp de la API oficial, Instagram y Messenger,
  solo dentro de las 24 horas desde su último mensaje (fuera de eso Meta pide una plantilla aprobada, que no hay; se
  deja una hora de margen). Además: el canal y el asistente encendidos, el Worker configurado y el cliente sin «No
  contactar». Si no, la persona lo manda por WhatsApp. El mensaje va a nombre del asistente (`autor: "bot"`) y queda «por
  enviar»: sale con el cron que manda lo pendiente (que se adelanta), nunca dentro de la confirmación de la venta (ni
  dentro de la petición de la página del enlace: antes hacía COMMIT a mitad). Los avisos le escriben a quien compró,
  nunca a la persona que recibe un regalo. Cancelar la venta cierra el pendiente «📍 Pedirle la ubicación».
- **Brian / MCP**: `pedir_ubicacion_al_cliente` y `avisar_que_sale_hoy` (dicen qué pasó: por el chat o el enlace de
  WhatsApp para abrir), sin coordenadas.

## La casa: quién recibe, otro teléfono, la foto y «para otra casa» (2026-11-25)

- **Quién recibe y un teléfono de respaldo** (opcionales, chicos, debajo del número de casa) en el checkout y en
  `/u/`; Juan los guarda con `guardar_quien_recibe` solo si el cliente los dice (no los pregunta: más preguntas, más
  fricción); Brian con `poner_quien_recibe`. Los ve el chofer (con «Llamar» y WhatsApp al respaldo), el
  comprobante, la venta y la ficha.
- **La foto de la fachada** (opcional, en `/u/`: cámara o galería). El servidor la abre con PIL, rechaza lo que pase de
  12,6 MP antes de decodificar (una «foto» de 190 KB podía ocupar cientos de MB), la endereza, la deja en 1280 px y
  guarda un JPEG nuevo **sin EXIF ni GPS**; dos a la vez por proceso y cinco por enlace. La ve el chofer por
  `/entrega/<secreto>/fachada` (sin caché, `noindex`, CSP `sandbox`) y el equipo en la ficha («Quitar la foto»).
- **«💬 Avisar que llegué»** en la página del chofer: WhatsApp al cliente con «Hola Rosa, soy el chofer de
  D'CASA. Ya llegué con su pedido S00042 📦». Sin punto, primero «Llamar» y «🔎 Buscar la dirección en Google
  Maps» con lo escrito.
- **«Para otra casa»** (un regalo, la abuela, el trabajo): `enlace_de_ubicacion(para_otra_casa=true)` crea una
  **dirección aparte** («Otra casa de Ana», hija del cliente, **de tipo «otra»** y con `dcasa_otra_casa`) y el punto
  va ahí: su casa no se toca (antes la pisaba y el QR de su venta ya confirmada mandaba al chofer a la casa de la
  mamá). No es de tipo «entrega» a propósito: Odoo la tomaría como la dirección por defecto de toda venta nueva de la
  cliente. Una por regalo pendiente; al marcarla se llama «Otra casa de Ana (Villa Lucre)». Sin botón nativo (mandaría
  la ubicación del teléfono). Durante 24 horas, lo que Juan cotiza sin lugar, el número de casa y quién recibe van a esa
  ficha (`dcasa.conversacion._dcasa_ubic_destino`); un punto nuevo del clip, solo mientras el enlace siga sin usar
  (después, la ubicación que comparte es la suya). El aviso al equipo dice que elijan esa dirección en la venta.

## La ubicación que pide o recibe una persona (2026-12-22)

La Zona y Conversaciones usan este mismo punto, el mismo enlace de un solo uso y la misma tabla. Cuando una persona pide la
ubicación para una cotización, `dcasa.envio.tarjeta` (en `dcasa_zona_ataque`) recuerda cuál; al confirmar el cliente, el envío
se suma solo a esa. Los avisos del chat pasan por el gancho `dcasa.conversacion._dcasa_ubic_avisar_al_equipo`
(`models/enlace.py`), donde la Zona cuelga la tarjeta. «Uno Express» es un método de `models/uno_express.py`, sin publicar y sin
tarifa. Reglas completas en [ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md), última sección.

## Privacidad (cambia una regla de D'CASA)

D'CASA, a propósito, **nunca guardaba la dirección exacta** (issue #25: Juan solo pide el barrio). Con el «sí» de la
persona responsable (2026-11-26) el punto de entrega **sí se guarda**, porque sin él no hay QR para el chofer. Reglas:

- Se guarda solo en la **dirección de entrega** del cliente (`res.partner`) y en la entrega de esa venta
  (`dcasa.ubicacion.entrega`). Nunca en el texto de la conversación, en el registro del servidor ni en lo que ve el
  modelo de IA: el modelo solo recibe la zona («Brisas del Golf, San Miguelito») y el precio. El Worker tapa **todo**
  enlace de mapa con el punto escrito y las coordenadas escritas a mano dentro de Panamá antes del modelo.
- **La auditoría de Brian** (`brian.accion`, no se edita ni se borra): las herramientas de la ubicación van marcadas
  `privado=True` (`dcasa_brian/models/registro.py`): al cerrarse la acción, argumentos, resultado, error y resumen se
  guardan pasados por `tapar` (sin coordenadas —también `!3d…!4d…` de Google y el geohash de Waze—, secretos de `/u/` y
  `/entrega/`, teléfonos ni lo escrito de la casa).
  Mientras espera confirmación los argumentos siguen enteros (con ellos se corre). `ubicacion_de_entrega` no le da al
  modelo los botones de Waze/Maps (llevan el punto) ni la página del chofer: un «abrir» a la venta.
- El enlace de un solo uso vence a las 24 horas y hay uno vivo por pedido; la página del chofer sirve mientras haya
  una salida sin entregar (nunca más de 90 días desde la compra), se cierra a los 3 días de entregada o al cancelar
  (con secreto nuevo) y, cerrada, no revive. Fotos de la casa: cinco por enlace y diez por ficha y día. El punto que
  dio en el chat de la tienda se borra de un carrito abandonado a los 30 días. Los
  secretos del enlace se guardan como huella (SHA-256); el de la entrega, en un campo que solo lee ventas y contabilidad.
- `Referrer-Policy: strict-origin` (Google valida la clave del mapa por el dominio y el secreto del camino nunca sale).
- **La política de privacidad** (`website_dcasa/views/legal_templates.xml`) lo dice: qué se guarda del punto de entrega, para
  qué, que el punto no pasa por la IA (lo que el cliente escribe, como el número de casa, sí) y que lo ve Google (mapa y
  la calle). El modelo de IA no recibe el punto; Google sí.
- **Riesgo aceptado**: los registros de invocación de Cloudflare (Workers Logs, 7 días) guardan la URL de cada visita,
  con el secreto. Solo los ve quien administra la cuenta y los secretos vencen solos; apagarlos dejaría sin cómo investigar
  una caída.

## Las claves de Google

| Nombre (Cloudflare, Workers `dcasa-staging` y después `dcasa`) | Para qué | Límites que se le ponen en Google Cloud |
|---|---|---|
| `GOOGLE_MAPS_CLAVE_NAVEGADOR` | El mapa en el navegador (se ve en la página: es normal) | Sitios: `dcasapty.com/*`, `www.dcasapty.com/*`, `staging.dcasapty.com/*`, `dcasa.dcasapty.workers.dev/*` y `dcasa-staging.dcasapty.workers.dev/*` (staging responde hoy en workers.dev; la guía de Baby Caleb olvidaba las dos últimas) · APIs: Maps JavaScript |
| `GOOGLE_MAPS_CLAVE_SERVIDOR` | La dirección de calle a partir del punto (Geocoding), desde Odoo | APIs: solo Geocoding |

Las claves las crea la persona responsable (con Claude en Chrome) en un proyecto de Google Cloud de D'CASA con facturación,
cuota diaria y alerta de presupuesto, y las guarda solo como secretos del Worker en Cloudflare: **nunca por el chat ni en
el repositorio**. Después de guardarlas hay que desplegar o reiniciar para que el contenedor las lea. **Estado
(2026-11-27): todavía no están creadas; el mapa real queda sin probar.**

El buscador del mapa **no usa Google**: busca en la tabla de lugares de la calculadora (barriadas, PH, lugares
conocidos, como los dice la gente). Google ya no da su buscador viejo a proyectos nuevos y el nuevo (Places API New)
no hace falta; si un día se quiere, se activa aparte.

**Sin claves, todo sigue funcionando**: «Usar mi ubicación» (GPS) y la dirección escrita no las necesitan; la zona y
el precio salen de la tabla de la calculadora, nunca de Google. Sin la clave del navegador no se ve el mapa; sin la del
servidor no se llena la calle.

## Contrato entre Odoo y el Worker de Juan

Lo que el Worker de Juan (`juan/`, `puente-wa/`) le manda a Odoo y lo que recibe. Las coordenadas viajan del canal a
Odoo **sin pasar por el modelo**.

### 1. `POST /dcasa/juan/v1/ubicacion` (nuevo)

Misma autenticación que `/herramienta` (`Authorization: Bearer <JUAN_ODOO_TOKEN>`). Lo llama el Worker cuando entra un
mensaje con ubicación (WhatsApp, Telegram, Messenger) o con un enlace de mapa que ya resolvió a coordenadas.

```json
{"conversacion_id": 123, "lat": 9.0012345, "lon": -79.5123456, "origen": "whatsapp",
 "nombre_lugar": "Super 99 Brisas", "direccion": "Vía Domingo Díaz"}
```

- `origen`: `whatsapp` (también Telegram y Messenger: ubicación compartida en el chat) o `enlace` (un enlace de Google
  Maps, Waze o Apple Maps). `nombre_lugar` y `direccion` (opcionales, hasta 120 y 200 letras) son los que trae WhatsApp
  cuando el cliente elige un lugar en vez de su ubicación actual.
- Respuesta `200`: `{"ok": true, "resultado": {"guardada": true, "zona": "Brisas del Golf · Rufina Alfaro · San
  Miguelito", "envio": {…}}}`. `envio` tiene **la misma forma que el resultado de `cotizar_envio`** (con
  `por_ubicacion: true`): el Worker lo pone como consulta previa de `cotizar_envio` para que el modelo conteste con el
  precio, igual que «Usar mi ubicación» del chat de la tienda.
- `422` `{"ok": false, "error": "…", "motivo": "fuera_de_panama" | "coordenadas"}`: el punto no sirve; el Worker le
  dice al modelo «(la ubicación que mandó no es de Panamá)» y el modelo le pide otra.
- `404`: no existe la conversación. Envíos apagados: `200` con `envio` = la respuesta de apagado.
- Odoo nunca escribe las coordenadas en el registro ni en la auditoría.

### 2. La herramienta `enlace_de_ubicacion` (nueva, la usa el modelo)

Parámetro opcional `para_otra_casa` (booleano); necesita conversación. Devuelve `{"enlace": "https://…/u/<token>",
"vence_en_horas": 24, "frase_para_el_cliente": "…", "instruccion": "…"}` (los tres pasos, uno por línea) y, en el
WhatsApp de la API oficial y si no es para otra casa, `"boton_whatsapp": true`: el Worker manda además el botón nativo
«Enviar ubicación» (`location_request_message`) y el modelo nunca ve esa clave. Cuando el cliente confirma su punto en esa página, **Odoo** le escribe por el mismo canal
(`POST /odoo/enviar` del Worker con `"autor": "bot"`) con la zona y el precio del envío, y deja el punto guardado.
Con `autor: "bot"` el Worker lo manda **como el asistente**: no da la conversación por tomada (sin eso, Juan se callaría
como cuando escribe una vendedora) y lo guarda en la historia como mensaje del asistente, para que el modelo lo vea en el
siguiente turno. Cualquier otro valor (o ninguno) es una vendedora, como siempre.

### 3. `cotizar_envio` sin lugar (primero la barriada; 2026-12-10)

Si el cliente ya tiene un punto de entrega guardado (o, en las últimas 24 horas, el de la otra dirección que marcó por
un enlace de esta conversación), `cotizar_envio()` sin `lugar` ni `lugar_id`:

- **Punto de este chat** (puesto hace menos de 24 h —clip, enlace, la web de hoy— o confirmado en el chat en ese
  tiempo): cotiza con ese punto (`por_ubicacion: true`, `zona_de_entrega` con su barriada y distrito, `geo.donde`). La
  frase nombra **su zona**, no el lugar de la tabla que pone el precio (que puede ser un hospital o una iglesia
  cercanos): `motor_tarjeta.con_destino`; el precio y la promoción no cambian y la guardia del Worker acepta esa zona
  porque va entre los `nombres` del respaldo.
- **Punto de antes** (más de 24 h): `{"estado": "confirmar_ubicacion", "ubicacion_guardada": "Barrio Colón, La
  Chorrera"}`, sin precio ni vendedora. Juan pregunta «¿Te lo llevamos a …, como la vez pasada?» y, con el sí,
  `cotizar_envio(confirmada=true)` (queda en `dcasa.conversacion.dcasa_ubic_confirmada_el/_para_id` 24 h). Si el cliente
  dijo en ese turno que se mudó o pide «mi ubicación actual», el Worker quita `confirmada` y cambia la respuesta por
  `sin_ubicacion` con `motivo: no_esta_ahi` (`sinLaUbicacionDeAntes`). Desde la revisión del 2026-12-10 también cambia
  un precio con el punto guardado (`por_ubicacion: true`, el de hoy o ya confirmado), antes de registrarlo como
  respaldo, salvo que ese punto lo haya compartido en ese mismo turno. `diceQueNoEstaAhi` ya no dispara con «ahorita no
  estoy ahí pero mi mamá lo recibe» ni con «es la misma» / «no tengo otra dirección», y entiende «vivo en otro lado
  ahora», «nos fuimos a vivir a Chorrera», «ahora vivo en Arraiján». Decir que se mudó gana a «la misma» («me mudé,
  pero en la misma barriada»), y «ahora estoy en el trabajo» solo no es mudarse.
- **Sin punto**: `{"estado": "sin_ubicacion"}` (no es un error) con la orden `PRIMERO_LA_BARRIADA`: Juan pregunta por
  texto «📍 ¿En qué barriada o sector te lo llevamos?», cotiza con `lugar=` lo que escriba y la ubicación exacta (clip,
  botón o enlace de este canal) se la pide cuando ya dijo que sí. Si lo retira en la tienda, nada de esto.

`agregar_envio` con un precio que salió de la barriada escrita termina su instrucción con «ya dijo que sí: pídele la
ubicación exacta para el chofer» (`_j_envio_tras_sumar`, `dcasa_ubicacion`), también si el PDF nuevo no salió. No la
pide si ya hay un punto de este chat **en el mismo lugar** que se acaba de sumar; un punto de hoy en otro lugar (otra
casa, otra zona) no cuenta y la pide igual.

**Cuando llega el punto exacto y la cotización ya tiene el envío de un lugar escrito** (revisión del 2026-12-10;
`sale.order._dcasa_ubic_envio_escrito_al_punto`, por el clip en `POST /ubicacion` y por el enlace en `enlace._confirmar`).
El clip y el enlace miran la misma cotización: la abierta más reciente de la conversación que ya tiene envío
(`_ubic_cotizacion_con_envio`), aunque haya otra más nueva sin envío; el enlace de un aviso o de «Sale hoy», su venta.

| Caso | Qué pasa | Lo que ve el modelo / el cliente |
|------|----------|----------------------------------|
| El punto cae en el mismo lugar, o en otro con el mismo precio y la misma promoción de hoy con la compra de ahora | Nada cambia | `envio_ya_sumado`: «ya quedó su ubicación para el chofer», sin repetir el precio |
| Otro precio, u otra promoción (lo escrito no la daba y el punto sí, o al revés), y la cotización se puede tocar (borrador o enviada, sin pago en curso, envío puesto por Juan) | `_dcasa_envio_poner` con el lugar y el precio de su punto; la promoción se recalcula con el punto | `envio_corregido` y la frase «Con tu ubicación exacta el envío queda en $X. [Tarifa $… + peaje $…. Al envío se le suma el ITBMS.] Ya está así en tu cotización S…» (lo de después del precio, como en `cotizar_envio`: `_j_envio_detalle`) |
| Otro precio y no se puede tocar (pago en curso, envío o flete puesto por una persona, o la tabla no da precio para su punto) | La línea no se toca; nota en la venta con los dos lugares y los dos precios | `envio_sin_cambiar`, sin ningún precio, y a una vendedora (el enlace la pasa él mismo) |
| Venta ya confirmada (el enlace del aviso o de «Sale hoy») | La venta no se toca; la nota con los dos lugares y precios | Solo «✅ ¡Listo! Ya tenemos tu casa… Tu pedido S… irá a esa dirección.», sin hablar del costo y sin pasar a una persona. Por el clip, una venta confirmada no cuenta: el precio de su punto sale como en una consulta nueva |

En la venta, la nota del punto dice de dónde vino: «desde la página del pedido» solo con ese enlace; con los del chat,
«con el enlace que le mandamos por el chat».

Se sabe y queda así por ahora: la cotización corregida **no manda un PDF nuevo** (el total está en la cotización y la
vendedora lo reenvía si hace falta), y si el cliente cambia a **retiro en tienda** después de sumado el envío, el envío
no se quita solo (lo quita una vendedora).

### 4. Enlaces de mapa en el texto (lo resuelve el Worker)

Se reconocen: `maps.app.goo.gl/…`, `goo.gl/maps/…`, `google.com/maps/…` (`@lat,lon`, `?q=lat,lon`, `ll=`,
`!3dLAT!4dLON`), `waze.com/ul?ll=lat,lon` y `maps.apple.com/?ll=` o `?q=`. Los cortos se siguen **solo** a hosts de
Google (`maps.app.goo.gl`, `goo.gl`, `maps.google.com`, `www.google.com`, `google.com`), como mucho 3 saltos, 5 s y sin
leer el cuerpo; solo 3 cortos por mensaje se siguen por la red, pero **todos** los que traen el punto escrito se tapan.
Del lado de Odoo (Brian), cada salto se revisa con el mismo analizador que hace la petición (urllib3): https, sin
usuario, sin puerto raro ni «\\». Un enlace sin coordenadas (una búsqueda por nombre) no se adivina.

### 5. `guardar_indicaciones(texto)` y `guardar_quien_recibe(nombre?, telefono?)`

Las usa el modelo; guardan en la ficha de destino de la conversación. Devuelven `{guardado, indicaciones|recibe,
instruccion}`; el Worker las trata como escritura (dos llamadas iguales en un turno van a Odoo una vez).

## Qué mejora frente a Nébula

| Nébula | Aquí |
|---|---|
| Teselas de CARTO sin clave (su propio admin dice que no aguantan una tienda pública) | Google Maps con clave limitada a los sitios |
| Dirección de Nominatim (calle y ciudad); sin distrito, corregimiento ni barriada | Zona de la tabla de la calculadora (la misma que pone el precio) y la calle de Google |
| Sin paso de confirmar; la precisión del GPS no se usa | «¿Es aquí?» obligatorio, precisión ≤ 100 m o mover el pin, aviso si lo escrito no cuadra |
| Un punto fuera de Panamá es solo un aviso | No se acepta |
| Nada para el chat | Ubicación de WhatsApp y Telegram, enlaces de mapa y enlace de un solo uso amarrado a la conversación |
| El QR abre una página **permanente** que deja marcar «entregado» sin iniciar sesión | La página se cierra tras la entrega y no cambia nada |
| El precio de la zona no entra en la cotización | El precio del envío del checkout sale del punto |

## El mapa de la dirección: dos opciones, y la elección es de la dueña (2026-12-27)

Hay dos maneras programadas de marcar la casa en la página de la dirección. **Cuál se queda lo decide la dueña**, con
las capturas de las dos a la vista; ninguna está subida ni desplegada.

| | Opción A: la franja | Opción B: la capa |
|---|---|---|
| Dónde está | commit `ab7eb66` (rama `claude/dreamy-thompson-qfibzd`) | el commit siguiente, en su propio worktree |
| El mapa | dentro del formulario, con la franja de confirmar pegada debajo | un paso a pantalla completa que se abre con «Marcar en el mapa» |
| El punto entra al formulario | al tocar «Sí, aceptar» o, con GPS, al tocar «Confirmar» | **solo** con «Sí, aceptar» dentro de la capa |
| Toques con GPS bueno | «Mi ubicación» → «Confirmar» | «Marcar en el mapa» → «Mi ubicación» → «Sí, aceptar» → «Confirmar» |
| Pruebas | `tests/test_franja.py` (ya no está en B) | `tests/test_capa_mapa.py` |

Las dos usan la misma lógica de zonas, precios y guardado (`controllers/checkout.py` no cambió) y los mismos campos
ocultos. Abajo se describe primero B (lo que hay en este código) y después A (lo que hay en `ab7eb66`).

### Opción B: la capa del mapa

El patrón es el de las aplicaciones de pedidos a domicilio; los colores y las letras son los de D'CASA.

1. **En el formulario ya no hay mapa.** La manera «Mapa» muestra una instrucción y un botón grande **«Marcar en el
   mapa»**. Con un punto (el aceptado, o el que la ficha ya traía) muestra un resumen: la zona, el precio del envío y
   «Cambiar punto».
2. **La capa** es un `<dialog>` abierto con `showModal()` (`.o_dcasa_ubic_capa`): queda por encima de la cabecera de
   la tienda y de la barra fija de «Confirmar», lo de atrás no se puede tocar ni se desplaza, el foco no sale de ella,
   y Escape (o el «atrás» de Android) la cierra. Respeta `env(safe-area-inset-*)` y mide `100dvh`.
3. **Adentro, de arriba abajo:** volver (redondo) + «Marca tu casa»; el buscador de barriadas (su lista se despliega
   sobre el mapa); el mapa en todo lo que queda, con el pin fijo al centro y **encima del pin una etiqueta oscura** con
   lo que el sistema lee («Mueve el mapa», «Viendo tu zona…», o la barriada); «Mi ubicación», redondo, abajo a la
   derecha; y **la hoja** blanca de esquinas redondeadas.
4. **La hoja dice siempre qué falta** (los mismos estados de la franja) y, con la zona, muestra la zona, el precio del
   envío y «Sí, aceptar» (apagado mientras no haya zona). Ahí viven también el aviso de otro distrito («📍 Es aquí» /
   «🏠 Es otra casa») y «📶 Sin señal. Toca para reintentar».
5. **El punto de la capa es un borrador.** Los campos ocultos, la calle y la ciudad solo se escriben al aceptar.
   «Volver» cierra sin aceptar, no pierde lo escrito y, si el formulario ya tenía un punto, el mapa vuelve a ese.
6. **Al aceptar** la capa se cierra y el foco va al número de casa (si falta).
7. **«Confirmar» ya no acepta un punto nuevo.** Solo da por bueno el punto que el formulario ya muestra con su zona y
   su precio (el de la ficha o el del chat). Sin punto dice «📍 Falta tu punto: toca «Marcar en el mapa»» y lleva el
   foco a ese botón. La «pregunta única» de la opción A desapareció: ya no hay un punto movido a mano que «Confirmar»
   pueda tragarse.
8. **En la capa el mapa se mueve con un dedo** (`gestureHandling: "greedy"`): no hay página que bajar. Dentro del
   formulario (opción A) pedía dos dedos en el teléfono. Lo decide la opción `capa` de `mapa_entrega.js` (desde el
   2026-12-28 también la manda `/u`, que ya ocupa la pantalla: más abajo).
9. **Sin mapa de Google** (sin clave, o no cargó) la capa sirve igual: buscador arriba y «Mi ubicación» como botón
   grande con su texto en el sitio del mapa.
10. **En la computadora** (desde 992 px) es un diálogo centrado de dos columnas: el mapa a la izquierda y, a la
    derecha, un panel con volver, título, buscador y la hoja.

**Tres ajustes pedidos por las tiendas hermanas (2026-12-27, con prueba en `tests/test_capa_mapa.py`):**

- **«📍 Es aquí» y «🏠 Es otra casa» van siempre en una fila**, también a 320 px. Antes cada uno pedía 140 px de base
  y en la hoja de 288 px bajaban a dos renglones: el mapa quedaba en una tira de 188 px; ahora mide 246. El texto del
  aviso («Tu punto en el mapa está en… ¿Cuál es el correcto?…») sale de `motor/geo.py`, lo comparten `/u` y el
  asistente, y **no se tocó**: a 320 px ocupa cinco renglones y es lo que más alto le quita al mapa.
- **Cada botón dice qué cambia.** De vuelta en el formulario, el de la tarjeta dice **«Cambiar punto»** (abre el mapa)
  y el del renglón de la dirección **«Corregir calle»** (vuelve a mostrar la calle y la ciudad que llenó el mapa).
  Hacían cosas distintas con nombres que parecían lo mismo; no se quitó ninguno. En el teléfono, «Cambiar punto» baja
  a su propio renglón dentro de la tarjeta y la zona ya no se parte en tres líneas.
- **«Marcar en el mapa» se lee como paso, no como opción.** Con «Mapa» hay dos pastillas: **«Paso 1 de 2»** antes del
  botón y **«Paso 2 de 2»** antes del número de casa (los dos los exige «Confirmar»). Al «Escribir» no hay pasos.

**Pruebas de B** (`tests/test_capa_mapa.py`, en Chrome, a 320×640, 390×664, 390×844 y 1366×650): el botón de aceptar
siempre entero dentro de la pantalla y sin nada encima; la capa tapa la cabecera y «Confirmar»; lo de atrás no se
desplaza con la rueda ni con el dedo (y el mismo gesto sí lo mueve con la capa cerrada); mover a mano no deja aceptar
sin zona ni escribe los campos ocultos; «Volver» no pierde lo escrito ni cambia el punto aceptado; Escape y el foco;
sin mapa; otro distrito; sin señal; y el punto que ya traía una clienta con cuenta.

**Lo que B no tiene comprobado:** el mapa de Google de verdad (se crea con la capa cerrada y se re-mide al abrir con
`alMostrar()`; con el mapa de mentira funciona, con Google hay que verlo en staging), Safari de iPhone, un teléfono
físico y el teclado en pantalla sobre el buscador.

**Desventajas de B frente a A:** dos toques más en el camino feliz; el mapa no se ve hasta que se abre (quien no toca
el botón no sabe que hay mapa); depende de `<dialog>` (Safari 15.4 o más; en uno más viejo cae a una capa fija sin
foco atrapado); y es código nuevo sin rodar, mientras A viene probada de la tienda hermana.

**La página del enlace (`/u`)** recibió este mismo patrón el 2026-12-28, sin capa (esa página **es** solo el mapa: no
hay formulario al que volver). Está descrita en «La página del enlace (`/u`) a pantalla completa», más abajo.

### Opción A: la franja de confirmar (acuerdo de las tiendas hermanas; commit `ab7eb66`)

**Lo que pasaba:** en la página de la dirección, «Sí, aceptar» vivía en una tarjeta debajo del mapa **y** del buscador,
escondida hasta que llegaba la zona. Quien movía el mapa a mano no la veía aparecer (quedaba bajo la barra fija), y
«Confirmar» daba por bueno un punto, una zona y un precio de envío que nadie miró. La tienda hermana MidaPTY lo programó
primero; aquí se trajo y se comprobó contra este código.

**Cómo queda** (`views/checkout_templates.xml`, `static/src/interactions/checkout_ubicacion.js`, `scss/ubicacion.scss`):

1. **Orden:** buscador → mapa → franja de confirmar. El buscador subió encima del mapa.
2. **La franja** (`.o_dcasa_ubic_tarjeta`) va pegada al borde de abajo del mapa, en el mismo marco, **debajo y no
   encima** (no tapa el logo ni los controles de Google). Existe desde que abre la página, apagada
   (`o_dcasa_ubic_sin_punto`).
3. **Dice siempre qué falta:** «📍 Toca «Mi ubicación» o busca tu barriada», «🔍 Acércate más…», «👆 Ahora mueve el mapa
   hasta tu puerta», «Viendo tu zona…». Con la zona lista muestra **la zona y el precio del envío** y se enciende «Sí,
   aceptar».
4. En la franja viven también el aviso de **otro distrito** («📍 Es aquí» / «🏠 Es otra casa») y «📶 Sin señal. Toca para
   reintentar».
5. El renglón vacío del aviso de cruce ya no ocupa sitio.
6. **La página no se mueve mientras se arrastra el mapa.** Al llegar la zona baja lo justo, y solo si el botón quedó
   tapado (`alinear(null, true)`); nunca sube. El aviso de «qué falta» que «Confirmar» pone encima del mapa se quita
   sin que el mapa salte bajo el dedo (`sinSalto`).
7. **«Confirmar» con un punto puesto a mano** (buscó y movió, o arrastró el mapa) y sin el «sí» pregunta **una vez**, en
   la misma franja: «👆 ¿Es aquí? Mira la zona y el envío, y toca «Sí, aceptar»». El segundo «Confirmar» cuenta como el
   «sí». Con la ubicación exacta del teléfono, o con el punto que ya traía, sigue de largo como antes.
8. El mapa y la franja caben juntos entre la cabecera y la barra fija de «Confirmar». Para eso, en un teléfono bajo
   (hasta 760 px de alto) el mapa mide el 31 % del alto de la pantalla (unos 200 px a 640) en vez del 40 %; en los más
   altos y en la computadora mide lo de siempre. Con el aviso de otro distrito (texto largo y dos botones) puede no
   caber todo: ahí manda el botón.

**Las flechas.** El aviso del mapa ahora sale en la franja y el buscador quedó arriba: «busca tu barriada 👇» apuntaba al
revés. `mapa_entrega.js` recibe `buscadorArriba` (el checkout lo manda en `true`) y escribe 👆 / «aquí arriba 👆»; la
página del enlace (`/u`) no lo mandaba y conservaba 👇, porque ahí el aviso iba encima del buscador (desde el
2026-12-28 también lo manda: su buscador quedó arriba). Lo que «Confirmar»
escribe **encima** del mapa («Ahora mueve el mapa hasta tu puerta») lleva 👇. Regla: una flecha se revisa cada vez que
se mueve de sitio el texto o lo que señala.

**No cambió** la lógica de zonas ni de precios: solo dónde y cómo se muestra y se confirma.

**La página del enlace (`/u`) queda como estaba.** Tiene su propio mapa y un solo botón «Sí, aquí es» al final de la
página, apagado hasta que todo esté (con su renglón de «qué falta»). La tarjeta de zona y precio aparece debajo del
buscador, así que al mover el mapa a mano también puede quedar fuera de la vista; pero para llegar al botón hay que
bajar pasando por ella, y no hay un segundo botón que confirme sin verla. Traerle la franja es rehacer su orden, sus
estilos (van dentro de la plantilla) y sus pruebas: **pendiente**, no se hizo aquí. *(Hecho el 2026-12-28 con el
patrón de la opción B: la sección que sigue.)*

**Pruebas de A:** `tests/test_franja.py` (existe en `ab7eb66`; en la opción B lo reemplaza `test_capa_mapa.py`) mide en Chrome, a 320×640, 360×640, 390×664 y 1366×650, por los tres caminos («Mi
ubicación», buscar y mover, mover a mano): el pin y el botón se ven a la vez, el mapa y la franja caben enteros, la
página no se mueve al arrastrar, la pregunta sale una sola vez, lo más alto (aviso de «aproximado» + zona + precio + botón, sin mapa) cabe a 320×640, y las
flechas. **Estas pruebas solo corren con `websocket-client` y un Chrome**; desde hoy el CI lo instala (ver
`docs/CONTEXTO_AGENTICO.md`).

## La página del enlace (`/u`) a pantalla completa (2026-12-28)

La página que abre el cliente desde WhatsApp o Instagram («marca tu casa») usa ahora el patrón de la opción B, que el
dueño aprobó en el carrito. El motivo es el mismo: quien movía el mapa a mano no veía «Sí, aquí es», que quedaba al
final de una página larga (con el mapa, el buscador, la tarjeta, el número de casa y lo opcional encima). **No cambió
nada del servidor**: las rutas, lo que mandan y reciben, las zonas, los precios y los textos de precio son los mismos;
los estados «tope», «usado» y «ya no sirve» y la página del chofer no se tocaron.

**Con mapa (el enlace vigente y la clave de Google):** la página ocupa la pantalla y **no se desplaza**. De arriba
abajo:

1. La franja azul con el nombre de la tienda (más baja que antes).
2. **El buscador** de barriadas. Sus resultados caen sobre el mapa: no lo empujan ni le cambian el tamaño.
3. **El mapa**, en todo lo que queda, con el pin fijo al centro y **encima del pin una etiqueta** con lo que el sistema
   lee: «Mueve el mapa», «Viendo tu zona…» o la barriada. Se mueve con **un dedo** (no hay página que bajar debajo).
4. **«② Mi ubicación» flota sobre el mapa**, abajo a la derecha, **con su nombre a la vista** (en el carrito es un
   botón redondo sin texto). Aquí el mensaje del chat dice «2️⃣ Toca «Mi ubicación» y permite»: el botón tiene que
   leerse igual.
5. **La hoja**, siempre a la vista, pegada abajo. Arriba, un sitio de alto fijo: la pregunta «¿Dónde te entregamos?»
   mientras no hay zona y, con la zona, **la zona y el precio del envío**. Debajo, el paso 3. Y un **pie que nunca se
   desplaza**: el error, la línea de **qué falta** («👆 Mueve el mapa hasta tu puerta», «🔍 Acércate más en el mapa»,
   «🏠 Escribe tu número de casa»…) y **«Sí, aquí es»**, apagado hasta que no falte nada.

**Dónde vive el número de casa (el paso 3 del chat).** En la hoja, entre la zona y el botón. En el teléfono **sale
cuando el sistema reconoce la zona por primera vez** y ya no se esconde: mientras el cliente mueve el mapa, el mapa
tiene todo el sitio; cuando ya hay zona y precio, la hoja crece y muestra «③ Número de casa e indicaciones» con su
campo, y «Sí, aquí es» sigue a la vista debajo. No hay un toque intermedio: los pasos siguen siendo los del mensaje
(abrir, «Mi ubicación», escribir la casa y «Sí, aquí es»). También sale si hay que mandar la dirección por WhatsApp
(sin permiso de ubicación o barriada que no está en la tabla), porque ese mensaje lleva la casa. En la computadora y
sin mapa está desde el principio.

**Lo opcional** (quién recibe, otro teléfono, la foto) va plegado en el teléfono detrás de un renglón, «＋ Quién
recibe, teléfono y foto»; abierto, se desplaza **dentro** de la hoja y el botón no se va. En la computadora va abierto.

**El teclado.** `dvh` no cuenta el teclado del teléfono. La página escucha `visualViewport` y, con el teclado afuera,
toma el alto del área que de verdad se ve: la hoja (el campo y el botón) queda encima del teclado; mientras se escribe
en la hoja, la franja azul y el buscador ceden su sitio. «Listo» en el teclado suelta el campo.

**El punto no se corre cuando el mapa cambia de tamaño.** El pin va al centro de la caja del mapa; si la caja cambia
de tamaño (la hoja crece, sale el teclado) y el mapa conserva su esquina en vez de su centro, la casa marcada cambiaría
sin que nadie tocara nada. `mapa_entrega.js` tiene `alCambiarElTamano()`: vuelve a poner el punto que había y, durante
un momento, un «idle» que traiga otro centro se devuelve a ese punto sin avisar un punto nuevo. Con el dedo en el mapa
no hace nada. La hoja no se monta sobre el mapa (no tapa el logo ni la letra chica de Google) y deja al mapa unos
200 px como mínimo.

**Si «guardar» falla**, el respaldo («Copiar mi ubicación», «Mandarla por WhatsApp») sale en la hoja, justo **encima**
del pie, y el error dice «Mándanos tu ubicación aquí arriba 👆». El botón no se mueve. Sin mapa sigue **debajo** del
botón y el texto dice «aquí abajo 👇», como antes.

**En la computadora (desde 992 px)** y en un teléfono acostado: el mapa grande a la izquierda y un panel de 420 px a
la derecha con el buscador y la hoja. Los botones miden lo que el panel.

**Sin mapa** (sin la clave de Google, o Google no cargó: `body.sin-mapa`) vuelve a ser una página que baja con scroll,
en el mismo orden: el título, el buscador, «② Mi ubicación» como botón grande, «¿Es para otra casa? Búscala arriba 👆»,
la zona y el precio, el número de casa, lo opcional y el botón. El pie va **pegado al borde de abajo** mientras la
página baja, así que «Sí, aquí es» también está siempre a la vista.

**Tres cosas que cambiaron de sitio y por qué:**

- El buscador subió. El aviso del mapa vive en la hoja, debajo: las flechas de «busca tu barriada» ahora apuntan 👆
  (`buscadorArriba`), y «¿Es para otra casa? Búscala» dice «arriba 👆» y solo sale sin mapa.
- El aviso del mapa y la línea de «qué falta» decían casi lo mismo («Ahora mueve el mapa hasta tu puerta» / «Mueve el
  mapa hasta tu puerta»). En la hoja no cabe repetirlo: cuando los dos dicen lo mismo se ve solo «qué falta».
- La página lleva `viewport-fit=cover` y respeta las zonas seguras del iPhone (`env(safe-area-inset-*)`). Solo esta
  página y solo con el enlace vigente; sus estilos van en una plantilla aparte (`marcar_estilos`) que la del chofer no
  carga.

**Pruebas** (`tests/test_enlace_pantalla.py`, en Chrome, a 320 × 640, 390 × 844 y 1366 × 650, y una a 844 × 390):
recién abierta nada se desplaza ni se desborda y el botón está a la vista, apagado, con lo que falta; tras mover el
mapa a mano el botón sigue dentro de la pantalla, y con la zona se ven a la vez el número de casa y el botón; con la
casa se enciende y guarda; el punto no se corre cuando el mapa cambia de tamaño (y el mismo corrimiento sin cambio de
tamaño sí cuenta); con el teclado simulado, el campo y el botón quedan en lo que se ve; si «guardar» falla, el respaldo
sale sin mover el botón; lo buscado cae sobre el mapa y pide moverlo; y sin mapa sirve con el buscador y «Mi
ubicación». Las pruebas que ya había de `/u` (`test_auditoria_cliente`, `test_auditoria_2_cliente`) siguen sin cambios.

**Lo que no está comprobado:** el mapa de Google de verdad (cómo se porta al cambiar de tamaño y dónde quedan sus
controles; aquí se usa un mapa de mentira), Safari de iPhone y un teléfono físico, y **el teclado de verdad** (el de la
prueba es simulado: `visualViewport` se encoge a mano). Hay que verlo en staging en un iPhone y un Android antes de
darlo por bueno. Si el truco del teclado no funcionara en algún navegador, el campo se ve igual (el navegador lo trae
a la vista) y el botón aparece al cerrar el teclado.

**Desventajas:** la hoja crece una vez (al llegar la primera zona) y el mapa se encoge en ese momento; en una pantalla
muy baja (320 × 640 con las barras del navegador) el mapa queda en unos 200 px cuando ya se ve el número de casa; y un
dedo que roza el mapa mueve el punto (la hoja lo dice enseguida: la etiqueta, la zona y el precio cambian).

## Dónde está cada cosa

| Pieza | Archivo |
|---|---|
| Motor (punto, zona, avisos, botones, enlaces de mapa) | `addons/dcasa_ubicacion/motor/geo.py`, `motor/enlaces_mapa.py` |
| Zona, precio y calle de Google | `models/zona.py` (`dcasa.ubicacion`) |
| El punto en la ficha | `models/res_partner.py` |
| Enlace de un solo uso | `models/enlace.py` (`dcasa.ubicacion.enlace`), página `/u/<secreto>` en `controllers/publico.py` y `views/paginas_templates.xml` |
| Entrega y QR del chofer | `models/entrega.py` (`dcasa.ubicacion.entrega`), `views/reporte_templates.xml`, página `/entrega/<secreto>` |
| Precio en el checkout | `models/delivery.py`, `controllers/checkout.py`, `views/checkout_templates.xml`, `static/src/interactions/checkout_ubicacion.js` |
| El mapa (navegador) | `static/src/lib/mapa_entrega.js` |
| Juan y Brian | `models/herramientas.py`, `models/herramientas_casa.py`, `controllers/juan.py`; la auditoría tapada en `dcasa_brian/models/{registro,accion}.py` |
| Quién recibe, teléfono, foto y «Avisar que llegué» | `motor/casa.py`, `models/res_partner.py`, `views/casa_views.xml`, `views/casa_iconos_templates.xml` |
| Pruebas | `tests/` (`test_motor`, `test_modelos`, `test_rutas`, `test_brecha_envio`, `test_avisos`, `test_casa_chofer`, `test_auditoria_datos`, `test_auditoria_cliente` con el checkout por HTTP y el navegador, `test_capa_mapa` con la capa del mapa medida en Chrome, `test_enlace_pantalla` con la página `/u` a pantalla completa) |
| Los avisos de la entrega (pedir el punto al comprar, «🚚 Sale hoy») | `models/avisos.py`, `models/herramientas_avisos.py`, `views/avisos_views.xml`, `data/avisos_data.xml`; la respuesta en `juan/src/dcasa/prompt.ts` |
| Borde | `edge/src/routing.ts` (sin caché, secreto fuera del registro), `edge/src/handler.ts` (las dos claves) |
| Diseño y plan de esta adaptación | [superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md](superpowers/specs/2026-11-26-ubicacion-dcasa-diseno.md), [superpowers/plans/2026-11-26-ubicacion-dcasa-plan.md](superpowers/plans/2026-11-26-ubicacion-dcasa-plan.md) |
