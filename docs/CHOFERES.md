# Mis entregas: la pantalla de los choferes (`dcasa_choferes`)

**Fase 1** (2026-12-11). Una pantalla móvil **solo para choferes**, en `/choferes`: ven los pedidos que ya pueden salir,
toman uno y marcan cómo salió. Sin facturas, sin chats, sin ventas y sin dinero. El plan y las preguntas están en
`plan_choferes.md`; las ocho decisiones de la dueña (2026-12-10) están abajo, con lo que hace el código por cada una.

> **Nada de dinero se mueve desde esta pantalla.** Ni se factura, ni se paga, ni se descuenta inventario. «Se devolvió»
> solo avisa.

## Qué decidió la dueña y dónde está

| # | Decisión | Dónde queda |
|---|---|---|
| 1 | Reparto **mixto**: se ofrece a todos los choferes; **Gerencia** y la **persona de la Zona de Ataque** pueden asignar, soltar o volver a ofrecer. Una vendedora no asigna. | `dcasa.chofer.entrega`: `_asignar`, `_soltar`, `_reofrecer` (`exigir_asignador`) y la ventana «Asignar a un chofer» |
| 2 | Avisos **push** con app instalable (sin Play Store ni App Store) | `/choferes/avisos`, `sw.js` y el manifiesto: ver «Avisos en el celular» |
| 3 | Antes de tomar: **zona, km y qué lleva, sin dinero**; dirección y teléfono solo al tomarlo. **23 dic 2026 (el dueño): el chofer sí puede ver lo que se le paga por el viaje** (solo esa cifra, también antes de tomar), con el ajuste «El chofer ve lo que se le paga», apagado de fábrica | `_vista_disponible` y `_vista_tomada` (lista blanca en `motor/reglas.py`); el pago: ver «Pago semanal a los choferes» |
| 10 | (23 dic 2026, el dueño) **Todo el envío que paga el cliente es del chofer; D'CASA no se queda nada. Se paga por semana.** | `dcasa_choferes_cuentas`: Envíos › Cierre semanal de choferes. Ver «Pago semanal a los choferes» |
| 4 | Viaje fallido: **Gerencia decide caso por caso** con una nota | «No estuvo en casa» exige nota; «Volver a ofrecer» lo decide Gerencia o la Zona; el pago no se toca |
| 5 | «Se devolvió»: **solo avisa a Bodega y a Gerencia** (no inventario, no dinero) | `_avisar_devuelta` |
| 6 | Al entregar: **nota y foto opcionales** | `_marcar` |
| 7 | Al cliente solo en «Mi cuenta» al inicio (sin aviso por WhatsApp todavía). **12 dic 2026 (el dueño): además, un correo corto cuando el pedido va «En camino»**; WhatsApp sigue sin avisarle | `dcasa_mi_cuenta` lo **lee** de `dcasa.chofer.entrega`: ver «Lo que ve el cliente en Mi cuenta»; el correo: ver «Aviso por correo "va en camino"» |
| 8 | Disponible cuando la **salida de bodega está lista y el pedido pagado completo**; Bodega puede despachar sin chofer; si nadie lo toma, **Bodega recibe aviso** | `_salidas_listas` / `_sincronizar`; el aviso: `_avisar_sin_tomar` (ver «Pedido sin tomar») |
| 9 | (11 dic, tanda 5) Solo hay 3 choferes y se prueba con uno. **Los pedidos los manda la Zona** (hoy Hillary): cierra la venta, valida el pago, **manda el pedido al chofer y le avisa por WhatsApp**. El chofer ve en su panel los pedidos pendientes. Más adelante se repartirá solo; hoy todo cae en el único chofer | ajuste «Qué pedidos ven los choferes» (de fábrica: solo los que manda la Zona o Gerencia), botón «Mandar al chofer» y el aviso por WhatsApp: ver «Mandar al chofer» |

## Cómo funciona

1. **Gerencia da de alta al chofer** (Envíos › Choferes): nombre y celular. Toca **«Dar un PIN nuevo»** y se lo dicta (sale
   un PIN de 6 números, una sola vez). El chofer **no es usuario de Odoo**.
2. El chofer abre `/choferes` en su celular, entra con su **celular + PIN** y **elige su propio PIN**.
3. **Un pedido aparece como disponible** cuando: va a domicilio (el mismo criterio de «envío» del panel de Bodega), su salida
   de bodega está **lista con todo apartado** y el pedido está **pagado completo** (un abono no basta). Lo calcula
   `dcasa.chofer.entrega._sincronizar` con las mismas funciones del panel de Bodega (`dcasa.bodega`): cada 5 minutos por un
   cron y, además, cuando un chofer abre su lista (a lo más una vez por minuto).
4. El chofer ve en su lista **ENT-00042 · zona · km · qué lleva** (productos y cantidades). La lista va, **de fábrica desde el 12 dic
   2026 (decisión del dueño), «Por zona; dentro de cada zona, el más antiguo primero»**: los pedidos de la misma zona juntos (así
   puede llevarlos por lote), en cada zona sale arriba el que lleva más tiempo esperando y los que no tienen zona van al final
   (ver «Orden de la lista del chofer»). Sirve igual para «Lo que llevas». No agrega ningún dato ni precio: solo ordena lo que ya
   se muestra. Abre el pedido, toca **«Tomar
   este pedido»**. Solo uno lo gana (ver «El candado»). Si va a llevar varios en el mismo viaje, los marca y toca **«Tomar los
   marcados»**, y ve sus paradas en **«Mi ruta»** (ver «Viajes por lote»); si no puede llevar uno que tomó, lo **deja** con un motivo
   (ver «Dejar un pedido»). Gerencia puede poner un tope de pedidos a la vez (ver «Tope de pedidos a la vez»).
5. Ya tomado ve el **nombre de pila**, la **dirección**, cómo reconocer el sitio, quién recibe, el **teléfono** (con
   «Llamar»), **«Avisar que llegué»** por WhatsApp, el teléfono de respaldo, la foto de la casa y **Waze / Google Maps**. Es
   la misma ficha del QR del comprobante (`dcasa.ubicacion.entrega._para_el_chofer`): no se duplica nada.
6. Al terminar marca **Entregado**, **No estuvo en casa** o **Se devolvió**, con nota y foto:
   - Entregado: nota y foto opcionales.
   - No estuvo en casa / Se devolvió: la **nota es obligatoria** (mínimo 3 letras: Gerencia y Bodega necesitan saber por qué).
   La foto pasa por el mismo limpiador del QR (`casa.procesar_foto`): sin EXIF ni GPS.
7. Lo que cerró queda en su pestaña **«Historial»** (7 días de fábrica; antes «Lo que cerraste hace poco», 3 días) **sin
   dirección ni teléfono**: al cerrar, al soltarlo o al reasignarlo, el chofer deja de ver esos datos.

### La aplicación por pestañas (rediseño, tanda 1, 23 dic 2026)

El dueño pidió rehacer la pantalla del chofer («no sé dónde estoy», «scrolleo demasiado», «ver este pedido muestra lo mismo»). La
página única se partió en **cinco pestañas con una barra fija abajo**, cada una con su título grande y la pestaña de ahora marcada:

| Pestaña | Dirección | Qué trae |
|---|---|---|
| **Disponibles** | `/choferes/disponibles` | Lo que se puede tomar. En **lista** o **por zona**, y en el orden que escoja el chofer. Se actualiza sola cada minuto |
| **Mías** | `/choferes/mias` | Lo que lleva: «En camino» y «Por salir», con Waze, Llamar y «Ya voy» / «Cerrar» a un toque |
| **Ruta** | `/choferes/ruta` | Las paradas en el orden sugerido (como antes) |
| **Historial** | `/choferes/historial` | Lo que cerró, por día y con su hora, y cuántos entregó hoy y en la semana |
| **Cuenta** | `/choferes/cuenta` | Avisos, instalar la app, cambiar el PIN, llamar a la tienda y salir |

- **`/choferes/entregas` sigue funcionando** (es la dirección de la app instalada, de los favoritos y de las redirecciones): ya no
  pinta nada, lleva a «Mías» si el chofer lleva algo y, si no, a «Disponibles». **El aviso push** ahora abre
  `/choferes/disponibles` (`static/src/sw.js`; sin sesión, el servidor lleva a entrar). Un service worker viejo sigue abriendo
  `/choferes`, que también sirve.
- **Los numeritos** de «Disponibles» y «Mías» en la barra cuentan lo disponible y lo que lleva (dos conteos por página; de 100 en
  adelante dice «99+»). Las páginas de «no está» y de «muchos intentos» también llevan la barra (la segunda, sin contar nada).
- **Lista o por zona, y el orden.** Son enlaces (`?vista=lista|zona`, `?orden=tienda|cerca|lejos|antiguo`), sin script. Lo que
  escoge queda en **su ficha** (`dcasa.chofer.vista_lista` y `orden_propio`), así que vale la próxima vez y en sus otros celulares.
  «Sugerido» (`tienda`) es el ajuste «Orden de la lista del chofer» de Gerencia y es el de entrada; «Más cerca», «Más lejos» y «Más
  antiguo» usan las mismas llaves de siempre (`motor/reglas.py::clave_de_orden`). «Por zona» agrupa sin cambiar el orden: cada zona
  sale donde aparece su primer pedido, con su título (barrio · distrito · km · cuántos · peaje) y **«Marcar los N»**
  (`?marcar=<zona>`: solo deja las casillas marcadas; no toma nada).
- **La tarjeta corta** (antes de tomar): zona, km desde la tienda, qué lleva en una o dos líneas, piezas, «llegó hace…», el
  número, la fecha prometida si la hay y **«Pasa por peaje»** si el catálogo de lugares de envío lo dice (`dcasa.envio.lugar.peaje`).
- **Marcar varios.** Cada tarjeta o fila trae su casilla y, al marcar alguna, sale la franja azul con «Marcados: N» y el botón
  amarillo **«Tomar los marcados»**. La cuenta es un contador de CSS y la franja se muestra con `:has()`: **no hay script**. Cada
  toma pasa por la regla de siempre. Si alguno de los marcados ya no estaba, la pantalla **dice cuál**: junto a cada casilla viaja
  el número que el chofer ve (`numero_<código>`) y el servidor repite ese número (solo si tiene forma de `ENT-…`), **sin buscar en
  la base un pedido que el chofer no puede ver**: así un código ajeno y uno inventado siguen dando la misma respuesta. Los que otro
  chofer gana en el mismo instante sí se nombran con su número de verdad (eran disponibles para él).
- **El detalle antes de tomar** ya no repite la tarjeta: todos los productos, **la ruta de la tienda al centro de la zona**
  (Google Maps; el punto es el del catálogo de lugares, `lat`/`lon`, **nunca el de la casa**, y solo si el lugar es un barrio o un
  corregimiento: un edificio o un «lugar conocido» son un punto demasiado preciso, `motor/reglas.py::punto_de_zona`), si pasa por
  peaje y la lista **«Al tomarlo vas a ver»** (nombre, dirección, teléfono, ruta puerta a puerta y foto). Las dos claves nuevas de
  la lista blanca son `peaje` y `ruta_zona` (de la zona, no del cliente).
- **Un pedido tomado**: paso a paso arriba (**Tomado → Salir → Entregar**), la ficha «Adónde» con **Waze / Google Maps / Llamar /
  Ya llegué** pegados a ella, y **un solo botón amarillo en la franja azul**: «Ya voy en camino» y, cuando ya salió, «Cerrar la
  entrega» (baja a «¿Cómo salió?», que sigue siendo los tres desplegables de siempre). **«No puedo llevarlo: dejar el pedido»** va
  aparte, al final, con su motivo y sin tono de castigo («No pasa nada: el pedido vuelve a la lista…»).
- **Historial**: por día («Hoy · miércoles 23», «Ayer…»), con la hora de Panamá y cómo salió; arriba, «Entregados hoy» y «Entregados
  esta semana» (desde el lunes). Los días que se ven son un **ajuste de Gerencia** (Envíos › Ajustes de los choferes, «Días de
  historial que ve el chofer»: 7 de fábrica, de 1 a 31) y a lo más 100 filas. Solo cambia lo que ve el chofer: no se borra nada.
- **Estados vacíos con salida**: «No hay pedidos disponibles ahora: te avisamos por notificación…» con «Ver los que llevas» y
  «Revisar mis avisos»; lo mismo en Mías, Ruta e Historial.
- **Modo claro y oscuro** según el celular (`prefers-color-scheme`): el oscuro es **gris** (no azul marino) y la franja azul con el
  botón amarillo es igual en los dos. El amarillo sigue solo sobre el azul. La barra respeta el borde de abajo del teléfono
  (`viewport-fit=cover` y `env(safe-area-inset-bottom)`); en celulares de 320 px las etiquetas caben con aire y, en pantallas
  bajitas (menos de 620 px de alto), la franja azul se queda en lo justo; con el teclado abierto se esconden la franja y la barra.
- **Dinero: solo lo que se le paga por el viaje, y solo si Gerencia lo enciende** (decisión del dueño, 23 dic 2026; antes,
  «sin dinero»). Con el ajuste apagado (de fábrica) no sale ninguna cifra ni símbolo. Ver «Pago semanal a los choferes».
- **Lo que no cambió**: sesión, CSRF, topes, CSP sin `script-src`, `Permissions-Policy: geolocation=()` (no se pide la ubicación
  del chofer), el mismo 404 para un pedido ajeno y uno inventado, y la lista blanca.
- **No entró en esta tanda** (anotado): cerrar la entrega en pantalla propia; «Abrir toda la ruta en Google
  Maps» con varias paradas; que la lista no se recargue entera cada minuto (pide script); que el aviso abra el pedido concreto.

### Disponibilidad mínima (23 dic 2026)

Aprobada por el dueño con maquetas («más minimalista»): sin horarios, sin «hasta cuándo» y sin lugar preferido. Código:
`models/disponibilidad.py`, la ruta `POST /choferes/disponible` y las plantillas; pruebas en `tests/test_disponibilidad.py`.

- **En la ficha del chofer** (Envíos › Choferes): **«Disponible»** (sí de fábrica: nada cambia al desplegar; Gerencia lo puede mover
  por él), **«Última vez que abrió la aplicación»** (se anota a lo más una vez por minuto, con un `UPDATE` directo y sin llenar
  el rastro) y **«Sin aplicación»** (un chofer sin PIN: Gerencia le asigna y marca por él).
- **En `/choferes`**: un interruptor chico en la cabecera de «Disponibles» y de «Mías», con una palabra: «Disponible» (punto
  verde) o «No estoy» (punto gris). Es un formulario con CSRF, sin script. Apagado, la pantalla dice «No te estamos avisando de
  pedidos nuevos.» y, solo si lleva pedidos, «Llevas N pedido(s): entrégalo o déjalo.» con enlace a «Mías». **«No estoy» no le
  cierra nada**: ve la lista y puede tomar; **al tomar un pedido vuelve solo a «Disponible»** (decisión del dueño) y el aviso
  lo dice («Volviste a «Disponible».»).
- **Avisos push de pedido nuevo: solo a los disponibles** (y con PIN): `dcasa.chofer.push._celulares_para`. **Si entra un
  pedido y no hay NINGÚN chofer disponible, Gerencia se entera al momento** (`_avisar_si_nadie_esta_disponible`, enganchado al
  libro: todo camino a «disponible»). El pedido se queda en la lista igual.
- **Cuenta**: tres renglones (Avisos de pedidos nuevos, Cambiar mi PIN, Llamar a la tienda), «Salir» como enlace discreto y la
  línea «La tienda ve si estás disponible y cuándo abriste la app. No ve dónde estás.» (Instalar la app está en «Avisos».)
- **Dejar el pedido** tiene su pantalla (`GET|POST /choferes/entrega/<código>/dejar`): cinco motivos de un toque (No puedo ir ·
  Carro dañado · No cabe · El cliente pidió otro día · Otro, este con un campo de una línea), un botón y sin tono de castigo. El
  motivo queda en el libro. **Si ya había tocado «Ya voy en camino»** la pantalla dice «Regrésalo a la tienda; Bodega lo
  recibe.» y el pedido **no vuelve a «Disponibles»**: pasa a «esperando» con el tipo `regresa` en el libro y la marca
  `regresa_a_tienda_el`; la sincronía no lo ofrece, en el Tablero sale en **«Devuelto: falta recibir en bodega»** y vuelve a la
  lista cuando Bodega o Gerencia tocan **«Recibido en bodega»** (`_recibir_en_bodega`). No toca inventario ni dinero.
- **Tablero de entregas**: arriba, una línea **«Choferes hoy»** con una ficha por chofer («● Nombre · disponible · lleva N»,
  «· sin app», «· no está»; al pasar el ratón, hace cuánto abrió la aplicación). Si nadie está disponible y hay pedidos
  esperando, empieza con la ficha ámbar **«Nadie disponible · N esperan · Asignar a mano»** (abre las entregas que esperan,
  donde está «Asignar a un chofer»). La arma `dcasa.chofer.choferes_hoy` (solo para quien ve los envíos; los choferes no son
  usuarios de Odoo y nunca la ven).
- **Avisos a Gerencia cuando algo se traba** (Envíos › Ajustes de los choferes, **en horas, 0 = apagado**; de fábrica los que dio
  el dueño): nadie lo toma en **5 h**, lo tomó y no sale en **2 h**, va en camino y no cierra en **4 h**. Cada uno sale **una
  sola vez por entrega** (una marca por motivo, puesta con `UPDATE … WHERE marca IS NULL`); los revisa el cron de cada 5 minutos
  (`_avisar_trabados`). **Por dónde** (`_avisar_a_gerencia`): un mensaje en la salida de bodega con su bandeja (como «pedido sin
  tomar»), el **Telegram de Gerencia** que ya usa el sistema (`sale.order._dcasa_telegram_despues`, el bot de Brian, después del
  commit) y, **si la venta es de la Zona de Ataque** (`dcasa_za_caso_id`), **también el bot de la Zona**
  (`_za_mandar_a_la_zona`). Sin Telegram vinculado queda la bandeja. El texto solo lleva el número de la entrega, la zona y qué
  pasa. **Un aviso que falla nunca rompe la entrega** (savepoint y `try`, con registro en nivel de advertencia).
- **«Mandar al chofer» con un solo chofer con PIN**: se le asigna directo **solo si está «Disponible»**. Si dijo «No estoy», el
  pedido queda en la lista, Gerencia recibe el aviso de «nadie disponible» y **no sale el correo «va en camino»** al cliente.
- **No entró** (a propósito, versión mínima): horarios, «hasta cuándo», días y lugar preferido, «sin señales», motivos de lista
  en «no estuvo» y «se devolvió», «dejar todos», y que «El cliente pidió otro día» pase solo a reprogramar (hoy es un motivo más).

### Viajes por lote y «Mi ruta» (tanda 2, 2026-12-11)

Un chofer puede llevar **varios pedidos en un mismo viaje**. No hay un «viaje» aparte en la base: **el viaje es lo que el chofer
lleva ahora** (sus entregas en estado «tomada»). **Cada pedido sigue con su propio estado y su propio libro**: entregar uno no
cierra los demás, y «no estuvo» o «se devolvió» se marcan pedido por pedido, con su nota.

- **Tomar varios juntos.** En «Pedidos disponibles» (cuando hay más de uno) cada tarjeta trae una casilla «Marcar para tomarlo en
  el mismo viaje» y abajo una barra azul con el botón amarillo **«Tomar los marcados»** (`POST /choferes/tomar-varios`; sin
  JavaScript: es un formulario común con CSRF). Cada pedido pasa por su propia transición `disponible → tomada` con su línea
  «La tomó un chofer» en su libro (con la nota «Tomó N pedidos a la vez.»). Si otro chofer gana alguno entre tanto, los demás se
  toman igual y la pantalla lo dice. Si el tope (más abajo) no deja tomarlos todos, **no toma ninguno** y dice cuántos caben.
  Tomar uno solo con «Tomar este pedido» sigue igual.
- **Mi ruta** (`GET /choferes/ruta`; el botón «Ver mi ruta (N paradas)» sale en la lista cuando lleva dos o más): sus pedidos
  tomados en un **orden sugerido de paradas**, con la zona, qué lleva, la dirección y, por cada parada, los enlaces de **Waze y
  Google Maps que ya existían en la fase 1** (los de `_vista_tomada`; si el pedido no tiene punto en el mapa, el mismo enlace de
  «Buscar la dirección en Google Maps» y el aviso «Llama antes de salir»). No inventa direcciones y no agrega ningún dato nuevo:
  solo ordena. Cada parada abre su pedido para marcar cómo salió.
- **Cómo se ordena** (`motor/ruta.py`, Python puro y probado): sale de la tienda (el mismo punto de Google Maps de la calculadora de
  envíos, `dcasa_envios.motor.tarjeta.TIENDA`) y va a la parada **más cercana**; de ahí, a la más cercana a donde está
  (vecino más cercano), y después se afina el recorrido, desde que sale de la tienda hasta la última parada, quitando cruces
  inútiles (2-opt); **no cuenta el regreso** (lo que importa es llegar a cada cliente cuanto antes). La
  distancia es **en línea recta** entre los puntos de entrega que el cliente ya marcó (la misma fórmula de «Usar mi ubicación»
  de la calculadora): sin servicios de pago ni mapas de terceros, y **la pantalla no muestra esa distancia** (no es la de
  carretera), solo el orden y el texto «es una sugerencia, tú decides». Las paradas **sin punto en el mapa** (casa escrita a mano,
  sin ubicación) no se pueden medir: van al final, por los km de su zona y su nombre (`clave_de_cercania`, lo mismo que ya ve el
  chofer). Sin ningún punto, todo va por cercanía y zona. El mismo conjunto da siempre el mismo orden.
- La lista «Lo que llevas» **no cambia de orden** (sigue por cercanía y zona, los km de cada zona); el orden de paradas está en «Mi ruta».

### «Dejar» un pedido

Un chofer que ya no puede llevar un pedido que tomó lo **deja**: en la página del pedido, **«¿No puedes llevarlo?» → «Dejar este
pedido»**, con un **motivo corto obligatorio** (3 a 200 letras). El pedido vuelve a «disponible» para que lo tome otro chofer (o
Gerencia y la Zona se lo asignen) y el chofer deja de ver su dirección, su teléfono y su foto (`dcasa.chofer.entrega._dejar`,
`POST /choferes/entrega/<código>/dejar`).

- **Pasa por `_soltar`** (el mismo camino del botón «Soltar» del panel, con origen «El chofer»): es una **oferta nueva** como cualquier
  otra. El libro escribe «La soltaron» · «El chofer» con el nombre del chofer y la nota «El chofer lo dejó. Motivo: …». No cuenta como
  un intento nuevo (nadie falló) y no toca inventario ni dinero.
- **Un solo aviso nuevo por oferta**, con las reglas que ya estaban: `_transicion` reinicia `disponible_desde` y vacía
  `sin_tomar_avisada_el`, así que, pasados los N minutos sin que nadie la tome, **se avisa a Bodega una sola vez en esa oferta**
  (y, cuando esté el aviso push de `ch-push`, sale una sola vez por la misma puerta: `_soltar` → `_transicion('disponible')`).
- **Doble toque** (o dejarlo desde dos teléfonos): lo compara y lo cambia un solo `UPDATE` (el candado de siempre); el segundo ve
  «Ese pedido ya no lo llevas» y no repite nada. Solo lo deja quien lo lleva; lo ya cerrado no se deja; si mientras tanto se canceló la
  salida o la venta, queda «ya no hace falta» (no resucita como disponible).
- Un chofer que deja un pedido puede volver a verlo en «disponibles» como cualquiera (no se le oculta).

### Tope de pedidos a la vez

Gerencia (y administradores) ponen en **Envíos › Ajustes de los choferes** cuántos pedidos puede llevar un chofer al mismo tiempo
(los que ha tomado y todavía no cierra). **0 = sin tope, y es lo de fábrica**: la dueña no ha dado una cifra, así que no hay otra
(`motor/reglas.py::TOPE_PEDIDOS_DE_FABRICA`; el máximo que acepta el campo es 50, solo para evitar un número absurdo). Cada cambio
queda en el rastro de la ficha.

- Se exige al **tomar** (`_tomar` y `_tomar_varias` → `_exigir_cupo`), y solo con tope puesto: antes de contar se aparta la ficha del
  chofer con un `UPDATE` que no cambia nada (no con `SELECT … FOR UPDATE`: Odoo corre en REPEATABLE READ y la segunda petición
  contaría con la «foto» de antes; con el `UPDATE`, Postgres le da un «could not serialize access» y Odoo la repite entera), así dos
  toques a la vez o dos teléfonos no pasan el tope. Sin tope no se aparta ni se cuenta nada.
- **Mensaje claro**: «Ya llevas 3 pedidos y lo más que se puede llevar a la vez son 3. Entrega o deja uno para poder tomar otro.»; si
  marcó de más, «Marcaste 3 pedidos, pero solo puedes tomar 2 pedidos más: llevas 0 de 2 a la vez. Marca menos pedidos o deja uno de
  los que llevas.» La lista dice «Llevas 2 de 3 pedidos a la vez» (solo si hay tope), y en el tope ya no ofrece casillas ni el botón
  «Tomar los marcados», y la vista previa no trae «Tomar este pedido» sino el mensaje.
- **Lo que no frena**: lo que **Gerencia o la Zona asignan** (es una decisión de una persona del panel; ver «Preguntas abiertas»), lo ya
  cerrado (entregado, no estuvo, devuelto, cancelado) y lo que lleva otro chofer. Si bajan el tope, al chofer no se le quita nada:
  solo no puede tomar más hasta bajar del tope. Un ajuste que no sirve cuenta como «sin tope» (nunca frena por error).

### «Pedido sin tomar»: el aviso a Bodega

Si un pedido queda **disponible** y **nadie lo toma en N minutos**, el sistema avisa **una sola vez por oferta** a Bodega y a Gerencia. N
sale de **Envíos › Ajustes de los choferes** (Gerencia y administradores): **20 de fábrica y 0 apaga el aviso** (vive en
`motor/reglas.py::MINUTOS_SIN_TOMAR_DE_FABRICA`; máximo un día).

- **Cómo**: el cron de cada 5 minutos (`_cron_sincronizar`) pone al día qué está listo y, si pudo, llama a `_avisar_sin_tomar`. El
  aviso es un **mensaje en la salida de bodega** con su bandeja para Gerencia y la jefatura de Inventario (los mismos que reciben
  «se devolvió») y una línea en el **libro** de la entrega («Nadie la tomó: se avisó a Bodega»). Dice el número del pedido, la zona
  y qué hacer; **nunca** dirección, teléfono, nombre ni dinero. No crea tareas (no deja pendientes viejos si luego lo toman).
- **Sin spam: una vez por OFERTA** (decisión de la dueña, 2026-12-11: «un aviso por cada nueva oferta»). Cada vez que la entrega vuelve a
  «disponible» (quedó lista, **la sueltan**, Gerencia o la Zona **la vuelven a ofrecer** tras un «no estuvo» o deja de estar lista y
  vuelve a estarlo) el contador empieza de cero: `disponible_desde` = ahora y `sin_tomar_avisada_el` queda vacío (lo hace `_transicion`,
  el único camino de cambio de estado). Pasados los N minutos sin que nadie la tome, se avisa otra vez, **una sola vez en esa oferta**.
  El aviso se marca con un `UPDATE … WHERE estado = 'disponible' AND sin_tomar_avisada_el IS NULL`: si un chofer la toma justo en ese
  instante, o dos cron corren a la vez, solo avisa uno. Cada aviso deja su línea en el libro (el historial no se borra).
- **Cuándo cuenta el tiempo**: desde `disponible_desde`, que se pone al quedar disponible y se **reinicia** en cada oferta nueva (no avisa
  «de golpe» por el tiempo que estuvo tomada o esperando mercancía).
- **No avisa** si ya la tomaron, se canceló la salida o la venta, Bodega ya la despachó sin chofer, o el aviso está en 0. Un aviso
  que falla se revierte entero y se reintenta en la siguiente pasada; no frena a los demás ni al cron.
- **Bodega sigue pudiendo despachar sin chofer**: el aviso solo avisa.

### Avisos en el celular (app instalable y push)

Decisión de la dueña (2026-12-11): **un aviso por cada oferta nueva**, sin grupo de Bodega aparte, y sin pasar por Play Store ni App Store.
Código: `models/push.py`, `models/push_ganchos.py`, `controllers/push.py`, `motor/push.py`, `static/src/sw.js`, `static/src/avisos.js` y
los íconos de `static/src/img/`.

- **La app instalable (PWA).** `/choferes` se instala en Android (Chrome: «Instalar aplicación») y en iPhone (Safari: Compartir ›
  «Agregar a pantalla de inicio») y queda con su ícono (azul de la marca, plano; `scripts/generar_iconos_choferes.py` los vuelve a
  hacer). Los pasos están en la propia pantalla **Avisos de pedidos nuevos** (`/choferes/avisos`, desde la pestaña «Cuenta» del
  chofer). Manifiesto: `/choferes/manifest.webmanifest` (`start_url` y `scope` `/choferes`).
- **Quién recibe.** Cada **celular** se registra ligado **a la ficha del chofer** (`dcasa.chofer.push`), no a un usuario de Odoo (el
  Web Push de Odoo, `mail.push.device`, exige uno y el chofer no lo es). El registro (`POST /choferes/avisos/suscribir`) solo lo abre quien
  tiene sesión de chofer, con su CSRF, y lo pide el propio chofer al tocar **Activar avisos** (el navegador le pide permiso). Hasta
  5 celulares por chofer; un teléfono compartido avisa al último que entró. Gerencia ve, en la ficha del chofer, **cuántos** celulares
  tiene con avisos (`Celulares con avisos`), nada más. Solo un administrador puede leer la tabla.
- **Cuándo sale.** Cada vez que una entrega **queda disponible**: nace lista (`_crear_de`), vuelve de «esperando»
  (`_transicion('disponible', …)`), **la sueltan** (`_soltar`) o **la vuelven a ofrecer** (`_reofrecer`). El gancho está en el **libro**
  (`dcasa.chofer.evento._asentar`, heredado en `models/push_ganchos.py`: todo camino a «disponible» lo escribe), así que **`entrega.py`
  no tiene ni una línea de push**. La oferta se anota en una **cola** (`dcasa.chofer.push.cola`) en la **misma transacción** del
  cambio de estado (si se revierte, no hay aviso) y se le toca el despertador al cron; el cron (`cron_choferes_push`, cada 5 minutos
  de respaldo) la vacía. **Un aviso por oferta** a cada celular de cada chofer activo, **menos el que acaba de soltar el pedido**.
  Antes de mandar mira que la entrega siga **disponible** (si ya la tomaron no avisa) y descarta lo que esperó más de 15 minutos.
  El aviso de «pedido sin tomar» (a Bodega) **no** es una oferta y no manda push.
- **Qué dice.** Título «D'CASA · Pedido nuevo» y «Hay un pedido nuevo en <zona>. Ábrelo y tómalo si puedes llevarlo.» (la misma zona que
  el chofer ya ve antes de tomar el pedido; sin zona, «Hay un pedido nuevo.»). **Nunca** nombre, dirección, teléfono, número de venta
  ni dinero (probado con centinelas, descifrando el mensaje como lo haría el celular). Tocar el aviso abre `/choferes`; el
  service worker ignora cualquier otra dirección que venga en el mensaje.
- **Un fallo no frena nada.** Encolar va en un *savepoint* con `try`: si la cola o el despertador fallan, la entrega **queda disponible igual**
  y el libro dice lo mismo. Un celular que falla no frena a los demás. Respuestas del servicio de aviso: 404 o 410 → el celular se
  **olvida**; 400/401/403 → se cuenta un rechazo y a los 3 seguidos se olvida; el resto (429, 5xx, red caída) no castiga.
- **Apagado sin claves.** Sin las tres variables de entorno de abajo (o si no son un par) **no se encola ni se manda nada**, la pantalla
  de Avisos dice que «todavía no están encendidos» y «Disponibles» sigue **refrescándose sola cada minuto**. Nada se rompe.
- **Sin dependencias nuevas.** El cifrado del mensaje y la firma VAPID son los de Odoo (`mail/tools/web_push.py` y `mail/tools/jwt.py`),
  que usan `cryptography` (ya está en la imagen: `requirements.txt` de Odoo). No se agregó `pywebpush` ni nada a
  `docker/requirements-dcasa.txt` ni al `Dockerfile`. Se manda con `Urgency: high` (para que Android no lo retrase) y `TTL` de 10 minutos.
- **Seguridad.** El servidor hace un POST a la dirección que entregó el celular, así que **solo acepta las de los servicios de aviso
  conocidos** (Google FCM, Mozilla, Apple, Windows; https, puerto 443, sin usuario; `motor/push.py::endpoint_valido`) y no sigue
  redirecciones: un chofer no puede apuntar al servidor a una dirección interna. La llave del celular se valida como punto de la curva
  P-256. Tope de registros por minuto. La pantalla de Avisos es la **única** con script (`/choferes/avisos.js`, del mismo sitio,
  `script-src 'self'`; sin script dentro de la página); las demás siguen sin script y con la misma CSP. Una prueba **no puede** mandar
  un push real: `models/push._post` es lo único que toca la red y falla a propósito dentro de una prueba si no se reemplaza.

#### Las claves VAPID: cómo generarlas y dónde ponerlas (sin valores aquí)

Son la identidad con la que D'CASA le habla a los servicios de aviso. **No van en el repositorio ni en la base**: se leen del entorno.

1. **Generarlas** (una sola vez; con el Python donde está Odoo, que ya trae `cryptography`):
   `python3 scripts/generar_claves_push.py`. Imprime `DCASA_VAPID_PUBLIC` y `DCASA_VAPID_PRIVATE`; **no escribe ningún archivo**. Cópialas directo
   a donde van y limpia la pantalla. Nunca por chat, correo ni commit.
   **Sin Python** (lo más fácil para el dueño): abrir `scripts/claves_avisos_choferes.html` en el navegador de la computadora y tocar
   «Crear las claves». Las crea ahí mismo (WebCrypto, mismo formato; no manda nada a ningún lado) y da un botón «Copiar» para cada una.
2. **Las tres variables**: `DCASA_VAPID_PUBLIC` (la clave pública), `DCASA_VAPID_PRIVATE` (la privada) y `DCASA_VAPID_SUBJECT` (un
   `mailto:` con un correo de la tienda, o una dirección `https://` de la tienda: Apple rechaza cualquier otra cosa).
3. **Dónde (producción y staging)**: como **secretos del Worker** en Cloudflare (panel › Workers & Pages › el Worker › Settings › Variables
   and Secrets, o `npx wrangler secret put DCASA_VAPID_PRIVATE`, y lo mismo con las otras dos), igual que `RESEND_CAMPANAS_API_KEY`
   (no pasan por GitHub). Para que lleguen al contenedor, las tres tienen que estar en la lista `VARIABLES_DEL_CONTENEDOR` de
   `edge/src/handler.ts` (y en `Env` de `edge/src/index.ts` y la tabla de `edge/CONTRATO_CONTENEDOR.md`): es un cambio del borde, no de
   este módulo. **En local**: variables de entorno del contenedor (`docker-compose.yml`) o `export` antes de `make run`.
4. **Comprobar**: tras desplegar, un chofer abre `/choferes/avisos` en su celular: si dice «Activar avisos», están encendidos; si dice
   «todavía no están encendidos», faltan variables (el registro de Odoo explica cuál: `los avisos push están apagados (…)`). Al activarlos,
   el celular muestra un aviso local «Avisos activados» (no pasa por el servidor).
5. **No las cambies sin motivo**: con otras claves, los celulares ya registrados dejan de servir. No se pierde nada (el chofer abre
   Avisos y la pantalla los vuelve a registrar sola con la clave nueva), pero hasta que lo haga no le llegan avisos. Cámbialas solo si
   se filtró la privada.

**Límites conocidos (anotados):** en iPhone los avisos solo funcionan con la app instalada y con iOS 16.4 o más nuevo; si el navegador
cambia la suscripción de un celular, el chofer tiene que abrir **Avisos** una vez para que el servidor se entere (las otras pantallas no
llevan script); «Salir» no quita los avisos del celular (los quita «Quitar los avisos de este celular»); el aviso abre la lista, no un pedido
concreto.

### Mandar al chofer (tanda 5, 2026-12-11)

Decisión de la dueña: hoy solo hay tres choferes (Alejandro Flores, Carlos Pinzón —taxi, de vez en cuando— y el papá de
Alejandro, que no usa tecnología); Alejandro no entrega los domingos y se prueba solo con él. Las vendedoras siguen coordinando
con el chofer por llamada. Las ventas de la Zona de Ataque las manda al sistema de choferes la persona de la Zona. Lo de la
«capacidad del transporte» se deja fuera.

**Ajustes** (Envíos › Ajustes de los choferes; solo Gerencia y administradores; cada cambio queda en el rastro de la ficha):

| Ajuste | Valores | De fábrica |
|---|---|---|
| **Qué pedidos ven los choferes** (`modo_ofrecer`) | «Solo los que manda la Zona o Gerencia» · «Todos los listos y pagados» | **Solo los que manda la Zona o Gerencia** (decisión de la dueña) |
| **Con un solo chofer, asignárselo directo** (`mandar_asigna_si_hay_uno`) | sí / no | sí |
| **Orden de la lista del chofer** (`orden_lista`) | «Por zona; dentro de cada zona, el más antiguo primero» · «Por cercanía a la tienda» · «Más antiguo primero» · «Más lejos primero» | **«Por zona; dentro de cada zona, el más antiguo primero»** (desde el 12 dic 2026; antes era por cercanía) |
| **Avisar por correo cuando el pedido va en camino** (`avisar_correo_en_camino`) | sí / no | sí |

**El modo «Solo los que manda…».** Un pedido listo y pagado completo **no aparece solo** en la lista del chofer: ni el cron de cada
5 minutos ni la sincronía que corre cuando un chofer abre su lista lo ofrecen (`_sincronizar_en_serio`). Aparece cuando alguien toca
**«Mandar al chofer»**. Lo que ya estaba «disponible» cuando se cambia el modo **no se retira** (sigue en la lista hasta que lo
tomen), y una entrega que ya se había mandado y vuelve a estar lista se vuelve a ofrecer sola (`mandada_el`). Con «Todos los
listos y pagados» todo funciona como hasta ahora.

**El botón «Mandar al chofer»** está en dos lugares y los dos llaman a lo mismo (`dcasa.chofer.entrega._mandar_orden`, en
`models/mandar.py`; no se duplicó nada de lo que ya existía: la ventana «Asignar a un chofer» sigue igual):

- En la **Zona de Ataque**, dentro del caso del cliente: una función más de la pantalla (`dcasa_za_funciones`, lugar `caso`,
  `static/src/zona/`), registrada **desde `dcasa_choferes`** (el módulo de la Zona no cambia). Lista las ventas confirmadas del
  cliente con su estado (lista para mandar / ya está en la lista de los choferes / ya la lleva un chofer / todavía no se puede
  mandar y por qué) y, si ya se mandó, el enlace de WhatsApp. Los métodos del servidor son `za_chofer_estado` y
  `za_mandar_al_chofer` (solo la persona de la Zona y Gerencia; **un agente de IA no manda pedidos**).
- En la **venta** (botón «Mandar al chofer» en el encabezado, para Gerencia y la persona de la Zona).

**Qué exige** (si falta algo, dice qué con palabras sencillas, sin tecnicismos): la venta confirmada · a domicilio (no retiro en
tienda ni «sin método de entrega») · **pago completo validado** (un abono no basta; el mismo criterio de Bodega, `_pagos_de_pedidos`)
· **salida de bodega lista** con todo apartado · y **al menos un chofer con ficha activa y PIN puesto** (Carlos y el papá todavía
no tienen PIN: no cuentan hasta que Gerencia se lo dé). Nada de esto lo salta el botón: nunca toca pagos, facturas ni inventario.

**Qué hace.** Crea la entrega (o la pasa de «esperando» a «disponible») con su fila en el libro (`ofrece` y `manda`, con quién la
mandó) y una nota interna en la venta. Si hay **un solo chofer** con ficha activa y PIN (y el ajuste lo deja), la asigna a él
(`_asignar`: origen «La Zona de Ataque» o «Gerencia» en el libro); con varios, queda ofrecida a todos y uno la toma (o se la
asigna Gerencia o la Zona con el botón de siempre). **Mandar dos veces no repite nada** (ni filas ni libro). Todo corre en un
savepoint: si algo falla a medias, no queda nada a medias y quien lo toca ve «No pude mandar el pedido… No se cambió nada»,
nunca un error técnico; un error aquí no toca la venta, el pago ni la entrega de nadie.

**El aviso por WhatsApp** es **solo un enlace**: «Avisar a <nombre> por WhatsApp» abre WhatsApp con el celular de la ficha del
chofer y el texto fijo «Hola <nombre>, hay un pedido nuevo en el sistema: <ENT-…>, zona <zona>.» (`reglas.texto_aviso_chofer`).
**No envía nada por sí solo**, y el texto no lleva el cliente, su teléfono, su dirección, el número de la venta ni dinero. El enlace
usa el mismo armador del resto del sistema (`https://api.whatsapp.com/send?phone=…&text=…`, la dirección a la que redirige
`wa.me`; ver `dcasa_base/whatsapp.py`). También hay un botón «Avisar al chofer por WhatsApp» en la ficha de la entrega (si ya la lleva
alguien).

**La lista del chofer** muestra además **«llegó hace…»** (desde que quedó disponible) y las **piezas** («3 piezas»), sin dinero, y
se ordena según «Orden de la lista». **Lo que el chofer ve sigue igual de acotado**: la lista blanca de `motor/reglas.py` solo
agregó `llego` y `piezas`; sigue sin ver facturas, chats, ventas, vendedoras ni saldos (hay una prueba de fugas por HTTP).

### «Entregas» en la Zona y envío o retiro obligatorio (18 dic 2026)

Plan «del pago al chofer» que aprobó el dueño el 18 dic. El ajuste «Qué pedidos ven los choferes» quedó en «Todos los
listos y pagados»: en cuanto Caja valida (o el cliente paga en la web), el pedido cae solo en la lista de los choferes.

- ~~Pestaña «Entregas» de la Zona~~: desde el 22 dic 2026 es la página **«Mis pedidos»** (sección siguiente).
- **Envío o retiro obligatorio**: en «Cerrar venta» hay «Retira en la tienda» al lado de «Cotizar envío»
  (`za_cotizar(envio={'retiro': True})`: quita el envío y pone el método de retiro). Un comprobante no se manda a Caja
  si la venta no tiene envío ni método de entrega. Solo se exige si existe un método marcado «Es retiro en la tienda».
- Caja ya recibía un Telegram por cada comprobante nuevo (`_za_avisar_a_caja`). Pendiente: el recordatorio si pasa 1
  hora sin validar.

### «Mis pedidos»: la página de la persona de la Zona (22 dic 2026)

Diseño de Avalon aprobado el 21 dic (punto 7 del encargo). Página propia (`/odoo/mis-pedidos`, tag `dcasa_choferes.mis_pedidos`)
con su entrada en el menú lateral, entre CRM (la Zona) y Envíos. **Reemplaza a la pestaña «Entregas» de la Zona**, que se quitó
para no tener dos pantallas con lo mismo. Lo que hacía «Entregas» sigue: los mismos pasos, «Retira en la tienda» (ahora dentro de
«Elegir entrega», `za_marcar_retiro`) y con quién va o qué falta (al pasar el puntero por el estado y en la franja del chat). En
el celular, el atajo de la barra de abajo de la Zona se queda y abre la página.

**Cada cuadro** lleva foto, cliente, producto y destino, monto y abajo UNA cosa: un botón si le toca a ella o dónde está si lo
tiene otro. Sin número, barra de pasos, hora ni botón de chat: tocar el cuadro abre el chat (la Zona si el pedido o el cliente
tiene su caso abierto; si no, o si el caso ya se cerró, Conversaciones; si nunca escribió, la venta).

| Paso | Quién actúa | Botón |
|---|---|---|
| **Caja lo rechazó** (en rojo, con el motivo) | la persona | «Pedir otra foto» ᶜ |
| **El chofer no pudo entregarlo** (en rojo) | la persona | «Volver a mandarlo» |
| **Se devolvió** (en rojo) | la persona; Gerencia y Bodega lo reciben | «Escribirle al cliente» (Gerencia: «Recibido en bodega») |
| Falta el pago / el cliente mandó su comprobante | la persona | «Mandar a Caja» ᶜ |
| Falta decir cómo se entrega | la persona | «Elegir entrega» ᶜ |
| Pagado y listo (también lo reprogramado cuyo día llegó) | la persona | «Mandar al chofer» |
| Salió de bodega hace más de un mes y nadie dijo «Entregado» | la persona | «Marcar entregado» |
| Esperando otra foto del cliente | el cliente | — |
| Caja revisa el pago | Caja | — |
| Bodega todavía no tiene la salida / Bodega lo está alistando | Bodega | — |
| Esperando que un chofer lo tome / Con el chofer / En camino | el chofer | — |
| Reprogramado para un día / Listo para retirar en la tienda | el cliente | — |
| Entregado, con su hora | nadie | — |

ᶜ Hoy solo existe con un caso de la Zona abierto: si el pedido no lo tiene, el botón abre el chat del cliente.

- **Qué pedidos entran**: los de sus casos y los que vendió sin caso (ella, otra cuenta suya o su agente de IA los armó o es la
  vendedora). Es pedido una venta confirmada o una cotización cuyo cliente ya mandó su comprobante (un archivo que el asistente
  marcó como sensible, después de la cotización). Lo activo sale completo: **sin tope de días ni de filas**.
- **Entregados**: «Entregados hoy» es el día de Panamá; «Ver días anteriores» trae 30 por vez, agrupados por día; el buscador
  encuentra cualquiera por cliente o número. Nada se borra. Un retiro o Ferguson se entrega al validar la salida; a domicilio,
  cuando el chofer (o alguien a mano) lo dice.
- **Quién la ve**: la persona de la Zona, lo suyo; Gerencia y administradores, lo de todas, con un selector de persona, y pueden
  hacer lo que toca si ella no está. Las vendedoras de tienda, solo con «Las vendedoras de tienda usan «Mis pedidos»» (Envíos ›
  Ajustes de los choferes; **apagado de fábrica**; lo cambian Gerencia y administradores). Un agente de IA, nunca.
- **Por dentro**: `motor/mis_pedidos.py` (los pasos y sus palabras), `models/mis_pedidos_paso.py` (`_pasos`: UNA función para toda
  la página, sin una consulta por cuadro; hay una prueba con 500 pedidos) y `models/mis_pedidos.py` (`panel`, `dias_anteriores`,
  `buscar`, `chat`, `accion`). `accion` vuelve a mirar el paso antes de hacer nada y llama a lo que ya existía.
- Capturas (datos inventados): `docs/capturas/mis_pedidos_*.png`.

**Desde la última tanda (22 dic 2026, rama `ultima-tanda`):**

- **Sin caso de la Zona también se resuelve ahí mismo.** «Pedir otra foto» sale por Conversaciones, «Elegir entrega» pone «Retira
  en la tienda» y «Mandar al chofer» funciona como siempre. «Mandar a Caja» necesita el interruptor `caja_conversaciones`
  (Ajustes de la Zona); apagado, abre el chat como antes.
- **«Elegir entrega» respeta el freno del envío** (`dcasa.envio.reglas._decidir`): con un pago en curso no cambia nada.
- **Uno Express es un transportista**, igual que Ferguson: con lo que sale de bodega queda entregado y el cuadro dice su nombre.
- **Una cédula no pide «Mandar a Caja».** En la ventana de las fotos está «La que escogí no es un comprobante».
- El mismo paso y el mismo botón salen en **la línea del pedido** arriba del chat ([ZONA_DE_ATAQUE.md](ZONA_DE_ATAQUE.md),
  última sección).

**Filtrar por lo que toca hacer y el chat de un caso cerrado (23 dic 2026):**

- **Las fichas de arriba.** En «Activos», una fila de fichas con su contador: «Todos» y una por cada cosa que toca, en el mismo
  orden de la página: los problemas («Caja lo rechazó»…), «Mandar a Caja», «Elegir entrega», «Mandar al chofer», «Marcar
  entregado» y lo que está en manos de otros («Caja revisa el pago», «En camino»…). Solo salen las que tienen algún pedido.
  Tocar una ficha deja solo esos cuadros; tocarla otra vez o tocar «Todos» los muestra todos. Lo escogido se recuerda mientras
  dure la sesión del navegador (`sessionStorage`); si la ficha recordada ya no tiene pedidos, se ven todos. La pestaña «Activos»
  sigue contando todo. En el celular las fichas van en un renglón que se corre con el dedo.
- **Por dentro.** No hay pasos nuevos: cada ficha sale de `motor.PASOS` (`motor.filtro`: lo que le toca a la persona se agrupa
  por su botón, y por eso «Mandar a Caja» junta «Falta el pago» y «El cliente mandó su comprobante»; lo demás, por lo que dice
  el cuadro). El paso no es una columna de la base (lo decide `_pasos` en memoria), así que los contadores no pueden salir de un
  `GROUP BY`: `panel` los cuenta del mismo lote que ya calculó (`filtros`), sin una consulta más (la prueba de los 500 pedidos lo
  mira). Como lo activo llega siempre completo, filtrar es escoger entre los cuadros que ya están en la pantalla (`filtro` de
  cada cuadro); el día que lo activo se pagine, el filtro tiene que pasar al servidor.
- **Un caso cerrado ya no lleva a un chat donde no se puede escribir.** Cuando el cliente ya compró, su caso de la Zona se
  cierra y la pantalla de la Zona dice «Este caso ya está cerrado». Ahora, si el caso está cerrado y quien mira puede abrir un
  chat de ese cliente (sin `sudo`: con sus propios permisos), tocar el cuadro abre ese chat en Conversaciones, donde se le
  contesta si la ventana de 24 horas de WhatsApp sigue abierta. Con el caso abierto todo sigue igual, y sin un chat que pueda
  abrir se abre el caso cerrado como antes.

### Orden de la lista del chofer (12 dic 2026)

Decisión del dueño: la lista del chofer va **«Por zona; dentro de cada zona, el más antiguo primero»** y ese es ahora el valor de
**fábrica** (antes era «Por cercanía»). Agrupa los pedidos por zona para que el chofer haga viajes por lote; en cada zona sale
arriba el pedido que lleva más tiempo esperando (`disponible_desde`, el mismo «llegó hace…» que ya ve) y los pedidos **sin zona van
al final** (también del más antiguo al más nuevo). Las zonas van por **orden alfabético** (sin acentos ni mayúsculas: el dueño no
dijo en qué orden van las zonas entre sí; ver «Preguntas abiertas»). Los empates se desempatan por el orden de llegada. Solo
cambia el orden: no agrega ningún dato (`motor/reglas.py::clave_de_orden`, Python puro y probado).

* **Las otras opciones siguen existiendo**: «Por cercanía a la tienda», «Más antiguo primero» y «Más lejos primero».
* **Migración `19.0.1.1.0`** (`migrations/19.0.1.1.0/post-migrate.py` → `dcasa.chofer.ajustes._pasar_el_orden_a_la_fabrica_nueva`):
  en la base que ya estaba instalada cambia el orden a la fábrica nueva **solo si todavía vale la de antes («Por cercanía») y nadie
  la había cambiado** (sin rastro de cambio de ese campo en la ficha: quien la cambió y volvió a «Por cercanía» lo hizo a
  propósito y se queda como está). Deja una nota en la ficha que explica el cambio y cómo volver al de antes. Se puede volver a
  correr sin repetir nada y nunca hace fallar la actualización.
* **Volver atrás**: en Envíos › Ajustes de los choferes, «Orden de la lista del chofer» → «Por cercanía a la tienda» (sin
  desplegar nada).

### Aviso por correo «va en camino» (12 dic 2026)

Decisión del dueño: además de «Mi cuenta», cuando el pedido pasa al estado que el cliente ve como **«En camino»** (`tomada`) se le
manda un **correo corto** si tiene correo en su ficha. **No se manda nada por WhatsApp.**

* **Cuándo**: cuando la entrega pasa a `tomada`, por cualquier camino: la toma el chofer, la toma en un lote o Gerencia o la Zona se
  la asignan (incluido el «Mandar al chofer» con un solo chofer, que la deja asignada). Cambiar de chofer (`tomada → tomada`) no
  avisa otra vez. El gancho está en el libro (`models/correo_ganchos.py`, igual que el aviso push): `entrega.py` no cambió.
* **Qué dice** (`motor/correo_en_camino.py`, Python puro y probado; las palabras son las de Mi cuenta): asunto «Tu pedido S00042 va
  en camino»; titular «TU PEDIDO VA EN CAMINO»; «Hola Ana: tu pedido S00042 va en camino.»; el estado («En camino»); «Tu pedido ya va
  hacia tu casa. Deja tu celular a la mano por si hace falta ubicarte.» y un consejo («Ve despejando el paso para recibirlo.»); si la
  compra sale en más de una entrega, cuál es («Entrega 1 de 2»). Un solo botón azul, **«Ver mi pedido»** (el pedido en Mi cuenta;
  sin Mi cuenta, la cuenta de socio) y, debajo, «¿Dudas? Escríbenos por WhatsApp» como enlace de texto, como en los otros correos.
  **Nunca** el nombre, el teléfono ni la foto del chofer, ni el código o el número de la entrega, ni dinero (lista blanca `CLAVES`,
  probada con centinelas). La referencia es la de la venta (la misma que el cliente ve en Mi cuenta).
* **Cómo sale (la capa de correo que ya existe, `dcasa_correo`; no hay otra)**: el correo usa el mismo marco que la factura y la
  cotización (`dcasa_correo.layout_correo`: logo, titular, botón y pie; el arreglo del logo de `r2-correos` le llega solo) y la misma
  cola (`dcasa.correo.envio`, tipo «Pedido en camino», clase de política `camino` en `dcasa_correo/models/politica.py`) que se ve en
  Ventas › Configuración › Correos a clientes (enviados). Por eso `dcasa_choferes` ahora **depende de `dcasa_correo`**. El gancho solo
  ESCRIBE una fila (en la misma transacción y en un savepoint); el cron de la cola arma el correo y la cola de Odoo lo manda por
  Resend.
* **Un solo correo por entrega**: la llave de la cola es única (`camino:<entrega>`); el doble toque ni llega al libro (el candado de
  `_transicion`) y, aunque llegara, no duplica. Una vez enviado no se repite aunque la suelten y otro chofer la tome. Si el aviso
  nunca salió (se omitió porque el pedido cambió, o se apagó el interruptor, o faltaba el correo) y la entrega se vuelve a tomar,
  se vuelve a armar. **Tampoco sale un aviso viejo**: si cuando corre la cola la entrega ya no está «tomada» (la entregaron, la
  soltaron, se canceló), queda «No se envió: el pedido cambió».
* **Si el envío falla, la acción del chofer NUNCA falla**: encolar va en un savepoint con `try` (si algo se rompe queda una advertencia
  en el registro y el pedido sigue su curso, con su libro igual); armar el correo se reintenta (hasta 3 veces) y queda «Falló» con su
  motivo; si Resend no responde, lo reintenta la cola de Odoo. Nada de eso toca la entrega, el pago ni el inventario.
* **Interruptores**: el de Envíos › Ajustes de los choferes («Avisar por correo cuando el pedido va en camino», **encendido de
  fábrica**, con rastro) y los de siempre de `dcasa_correo`: sin la clave de Resend, con «Enviar correos a clientes» apagado
  (estado de fábrica) o fuera de producción (**staging nunca le escribe a un cliente**) no se encola ni sale nada. Si se apagan
  después de encolar, el correo no sale («Se apagó…»). Un cliente sin correo bien escrito no recibe nada y no deja ruido.
* **Para ver el correo antes de producción**: en staging este correo no sale a nadie (a propósito). Se puede mirar armado en la venta
  (el mensaje queda en su chatter en producción) o pedir que se agregue un botón «Mandarme un correo de muestra» (ver «Preguntas
  abiertas»).
* **Volver atrás**: apagar la casilla (sin desplegar) o, para quitarlo del todo, revertir el commit (`dcasa_choferes` vuelve a no
  depender de `dcasa_correo`).

### Tablero de entregas (15 dic 2026)

Pedido del dueño: «después de mandar un pedido al chofer no hay forma de saber cuántos se mandaron y cuáles no, cuáles ya tomó un
chofer o cuándo un chofer devuelve uno… o cuando un cliente dice que no estará en casa. Hace falta algo visual y tener todo muy
controlado: esperamos que las ventas en línea pasen a las de la tienda». **Envíos › Tablero de entregas** (el primero del menú
Envíos) pone cada pedido a domicilio en UNA columna, con la cuenta grande de cada columna arriba:

| Columna | Qué hay | Qué se hace desde la tarjeta |
|---|---|---|
| **Por mandar al chofer** | Pedidos **pagados completos a domicilio** con su salida pendiente y **sin entrega del chofer** (nadie los mandó: los de la tienda web que nadie coordinó salen aquí), las entregas «esperando» y lo **reprogramado cuyo día ya llegó** (en rojo: «Hoy toca: mándalo al chofer») | «Mandar al chofer» · «Reprogramar» |
| **Mandado, sin tomar** | `disponible`, con cuánto lleva esperando; **en rojo** pasados los minutos del aviso «pedido sin tomar» (los mismos de Ajustes; 0 lo apaga) | «Reprogramar» |
| **En camino** | `tomada`: qué chofer y desde cuándo | «Reprogramar» |
| **Cliente no estaba / reprogramar** | `no_estuvo` y lo reprogramado para un día que todavía no llega («Para el 18/12/2026 · de 2 a 5») | «Reprogramar» |
| **Devuelto: falta recibir en bodega** | `devuelta` sin «Recibido en bodega» | «Recibido en bodega» |
| **Entregado hoy** | `entregada` con el día de Panamá de hoy | |

Cada tarjeta: el número de la venta, el nombre de pila del cliente, la zona, el método de entrega (por ejemplo Ferguson o el envío
de la tienda: solo su nombre), el chofer, el tiempo en esa columna, la marca **Web** (azul con letra amarilla) o **Tienda**, el monto
de la venta, «Intento 2» si ya hubo otro viaje y «Se avisó a Bodega» si nadie la tomó. **Tocarla abre la entrega con su libro** (si
todavía no tiene entrega, la venta o, para quien no ve ventas, la salida de bodega). Filtros: **Hoy**, **Esta semana** (por el día
acordado si se reprogramó, si no por el día en que llegó a la columna), **Solo web**, **Solo tienda**, **Con chofer**, «Nadie lo toma»
y la búsqueda por pedido, cliente, **chofer** o zona. En el celular las cuentas de arriba van en dos filas y tocarlas lleva a su columna.

**Cómo está hecho (rápido con cientos de pedidos).** El tablero es una **foto** guardada (`dcasa.chofer.tablero`, `models/tablero.py`):
una fila por salida de bodega con su columna (`etapa`, calculada en `motor/tablero.py::etapa`, Python puro y probado) y lo que
muestra la tarjeta. Se pinta con una lectura y las cuentas salen de **un solo GROUP BY** (la franja de arriba las toma de los grupos
que ya cargó el kanban: no pide nada más; `static/src/tablero/`). La foto **no decide nada**: se pone al día sola en cada cambio de
una entrega (gancho en el libro, `models/tablero_ganchos.py`, en un savepoint: **nunca frena el cambio**), al terminar el cron de
cada 5 minutos, al abrir el tablero (a lo más una vez por minuto) y con «Actualizar». Los pedidos sin entrega se buscan con las
mismas cuentas del panel de Bodega (`dominio_pendientes`, `_pagos_de_pedidos`, `_como`). Lo entregado otro día, lo devuelto ya
recibido y lo que «ya no hace falta» salen del tablero (siguen en Envíos › Entregas de los choferes con su libro).

**«Reprogramar»** (en la tarjeta y en la ficha de la entrega; `models/reprogramar.py`, ventana `dcasa.chofer.reprogramar`): para
cuando el cliente **no estará en casa**, **pidió otro día**, **no contestó** u otro motivo (con nota). Se anota el **día acordado**,
una **hora o franja opcional** en palabras de quien atiende y el motivo.

* La entrega vuelve a «esperando» (`pendiente`) por `_transicion` con `tipo='reprograma'`: los pasos `pendiente/disponible/tomada/
  no_estuvo → pendiente` están en `reglas.TRANSICIONES_REPROGRAMAR` y **solo valen con ese tipo** (la sincronía y los demás botones
  siguen sin poder devolver una entrega tomada a «esperando»). Compara y cambia en un solo `UPDATE`; queda la fila «Se reprogramó
  con el cliente» en el libro (quién, cuándo, el día, la franja, el motivo y la nota) y una nota interna en la venta.
* **Si un chofer la llevaba, la suelta** como «Soltar» (deja de ver la dirección, el teléfono y la foto) **pero no se la ofrece a los
  demás** (el cliente no estará): no sale aviso push ni correo. La ventana avisa antes y, al guardar, da un enlace «Avisar a <chofer>
  por WhatsApp» con un texto fijo (su nombre, el número de la entrega y el día; nada del cliente). No envía nada solo.
* Desde «no estuvo en casa» cuenta **un intento más** (como «Volver a ofrecer»); Mi cuenta sigue diciendo «Preparando tu pedido» y
  «Vamos a intentar llevarte tu pedido otra vez».
* **Antes del día acordado no se ofrece a nadie** (ni en el modo «Todos los listos y pagados»). **Ese día** vuelve a «Por mandar»
  en rojo; con el modo de fábrica («Solo los que manda la Zona o Gerencia») se manda con «Mandar al chofer» (`_mandar_entrega`, con el
  mismo libro, el mismo aviso por WhatsApp y la misma asignación al único chofer con PIN); con «Todos…», la sincronía la ofrece sola.
  «Para el <día>» se sigue viendo en la tarjeta hasta que se entrega.
* También se reprograma un pedido pagado que **todavía no tenía entrega** (por ejemplo, un pedido web: se llamó al cliente antes de
  mandarlo): se crea su entrega en «esperando» con el día acordado y su fila en el libro.
* El día no puede ser de antes de hoy (hora de Panamá) ni de más de 120 días adelante (solo una guarda contra un año mal escrito).

**Lo que ya salió de bodega no se cancela solo.** Bodega valida la salida al darle el pedido al chofer. Antes, si después el viaje no
se podía hacer y la entrega se volvía a ofrecer (o ahora se reprograma), la sincronía veía la salida «hecha» y la cerraba como «Bodega la
despachó sin chofer». Ahora, si **un chofer ya la llevó alguna vez** (hay «La tomó un chofer» o «Se la asignaron» en su libro), la salida
hecha no la cierra y el aviso «pedido sin tomar» sigue valiendo. Lo que nunca llevó un chofer sigue como antes.

**«Recibido en bodega»** (tarjeta y ficha; `_recibir_en_bodega`): cuando llega lo devuelto, Gerencia, administradores o la **jefatura
de Inventario** lo marcan (con confirmación): quién y cuándo (`recibida_en_bodega_el`, `recibida_por_id`), con un `UPDATE` que compara
(dos toques, una sola fila) y la fila «Bodega recibió lo devuelto» en el libro. La columna se vacía. **No mueve inventario ni dinero**
(probado comparando movimientos, existencias, asientos y pagos): «se devolvió» solo avisa y Bodega corrige a mano, como siempre.

**Quién lo ve.** Gerencia, administradores, la persona de la Zona y la jefatura de Inventario (ACL de solo lectura; nadie escribe la
foto por RPC). La vendedora y Bodega (Inventario usuario) no lo ven (siguen con «Entregas de los choferes»); **los choferes nunca**
(no son usuarios de Odoo; probado por HTTP con su sesión). Mandar y reprogramar: Gerencia y la Zona (`exigir_asignador`); «Recibido en
bodega»: Gerencia y la jefatura de Inventario.

**Brian.** `resumen_de_choferes` trae además `tablero_ahora` (cuántos hay en cada columna, para quien ve el tablero) y
`devueltos_sin_recibir_en_bodega` («¿cuántos pedidos están sin tomar / en camino / devueltos?»). Solo lee.

**Volver atrás.** Quitar `views/tablero_views.xml` y los archivos de `static/src/tablero/` del manifiesto y `reprogramar, tablero,
tablero_ganchos` de `models/__init__.py` (las columnas nuevas de la entrega se quedan vacías y no estorban).

### Gerencia mueve tarjetas del tablero; qué se ve y por cuánto tiempo (20 dic 2026)

Pedido del dueño (él también tiene cuenta de chofer y marcó «Entregado» desde ahí un pedido que sí se entregó): «¿ese tablero se va
limpiando automáticamente?… gerencia también debería, por encima de los choferes, hacer ajustes respecto a los estados de los envíos…
arrastrarlo de un lugar a otro, cambiarle el estado a un pedido de forma práctica».

**Qué muestra cada columna y hasta cuándo** (auditoría; la foto es `dcasa.chofer.tablero`, la columna la decide `motor/tablero.etapa`):

| Columna | Entra | Sale | ¿Se queda para siempre? |
|---|---|---|---|
| Por mandar al chofer | pagado completo a domicilio sin entrega del chofer (salida pendiente, o validada en los últimos 30 días con «Listo en bodega»), la entrega «esperando» y lo reprogramado cuyo día llegó | al mandarlo, reprogramarlo o marcarlo entregado | Sí mientras nadie actúe: **es lo que hay que hacer** (lo validado sin mandar, a los 30 días) |
| Mandado, sin tomar | `disponible` | cuando un chofer lo toma, se lo asignan, se reprograma o se cancela | Sí mientras nadie lo tome (en rojo pasados los minutos del aviso) |
| En camino | `tomada` (con el chofer o ya en camino) | cuando el chofer lo cierra o Gerencia lo mueve | Sí mientras el chofer lo tenga |
| Cliente no estaba / reprogramar | `no_estuvo`, o «esperando» con un día acordado que no llega | al volver a ofrecerlo o reprogramarlo; lo reprogramado, el día acordado (pasa a «Por mandar») | Sí mientras nadie decida |
| Devuelto: falta recibir en bodega | `devuelta` sin «Recibido en bodega» | con «Recibido en bodega» | Sí hasta que Bodega lo reciba |
| Entregado hoy | `entregada` con `cerrada_el` del día de Panamá | **a la medianoche de Panamá** | No: solo el día |

Lo que **no** sale nunca en el tablero: lo entregado otro día, lo devuelto ya recibido y lo que «ya no hace falta». Antes la limpieza de
«Entregado hoy» dependía de la foto: el cron de cada 5 minutos la rehacía, pero si no había pasado, al abrir el tablero justo después de
la medianoche podía verse lo de ayer un rato. Ahora, al abrir el tablero o el panel de «Entregas pendientes», si la foto tiene algo de
«Entregado hoy» de otro día (o algo reprogramado cuyo día ya llegó), se rehace en ese momento (`_foto_de_otro_dia`). **Nada se borra**: la
entrega y su libro siguen; el botón **«Historial»** (al final de las cuentas, arriba) abre Envíos › Entregas de los choferes con el filtro
**«Historial: cerradas»** (entregadas, «ya no hace falta» y devueltas ya recibidas).

**La cuenta de chofer de alguien de la tienda.** Los choferes no son usuarios de Odoo (celular y PIN): si el dueño se creó su ficha de
chofer y marcó «Entregado» desde `/choferes`, queda como **«Entregada» por el chofer** (origen `chofer`, su ficha de chofer, sin «marcado
a mano»), con la hora del servidor, y el tablero la pone en «Entregado hoy» en el mismo momento (prueba
`TestLaCuentaDeChoferDeLaTienda`). Es correcto: la mercancía se entregó y quien la marcó es esa cuenta de chofer.

**Mover tarjetas (Gerencia y administradores).** En la computadora se **arrastra** la tarjeta a otra columna: mientras se arrastra, las
columnas donde se puede soltar se marcan en azul con lo que va a pasar («Suelta aquí: Mandar al chofer») y las otras se apagan. En el
celular o con el teclado, **«Mover a…»** en cada tarjeta con las mismas opciones (lo imposible sale tachado con su porqué). El tablero
se pone al día solo después de mover (sin recargar la página). A la Zona, a Bodega y a las vendedoras no les sale nada; la pantalla de
los choferes no cambia. Cada movida es una acción que ya existía, pasa por `_transicion` (un `UPDATE` que compara el estado de antes) y
deja su fila en el libro con **origen Gerencia y quién** (`models/tablero_mover.py`, tabla en `motor/tablero.MOVIDAS`):

| Desde \ a | Por mandar | Mandado, sin tomar | En camino | Reprogramar | Devuelto | Entregado hoy |
|---|---|---|---|---|---|---|
| **Por mandar** (sin entrega o esperando) | — | «Mandar al chofer» | mandar y **escoger chofer** | ventana «Reprogramar» | ✗ | «Entregado» a mano (**confirmar**, nota opcional; la salida tiene que estar validada) |
| **Mandado, sin tomar** | **quitar de la lista de los choferes** (`retira`; solo con «Solo los que manda la Zona o Gerencia») | — | **escoger chofer** (`_asignar`) | ventana «Reprogramar» | ✗ | «Entregado» a mano |
| **En camino** | ✗ (soltarlo en «sin tomar» o reprogramarlo) | **soltar** (`_soltar`) | **otro chofer** (`_asignar`) | ventana «Reprogramar» (lo suelta sin ofrecerlo) | «Se devolvió» con **nota obligatoria** (avisa a Bodega y a Gerencia) | «Entregado» a mano |
| **Cliente no estaba** | «Reprogramar» para hoy | **volver a ofrecer** (`_reofrecer`, otro intento) | volver a ofrecer y **escoger chofer** | ventana «Reprogramar» | ✗ | «Entregado» a mano |
| **Reprogramado a otro día** | «Reprogramar» para hoy | «Mandar al chofer» ya | mandar y **escoger chofer** | cambiar el día | ✗ | «Entregado» a mano |
| **Devuelto** | ✗ | ✗ | ✗ | ✗ | — | ✗ (toca «Recibido en bodega»; para llevarlo otra vez hace falta una salida nueva) |
| **Entregado hoy** | ✗ | **deshacer «Entregado»**: vuelve a la lista de los choferes (**nota obligatoria**) | **deshacer «Entregado»**: sigue con **el mismo chofer** (nota obligatoria; no va si se marcó a mano sin chofer) | **deshacer «Entregado»**: «no estuvo en casa» con su chofer (nota obligatoria) | ✗ | — |

* Lo que pide algo antes abre una **ventana chica** (`dcasa.chofer.mover`): el chofer, la nota de la devolución, la confirmación de
  «Entregado» o por qué se deshace un «Entregado». «Reprogramar» abre su ventana de siempre (para hoy, con el motivo que ya tenía).
* El servidor vuelve a mirar **la entrega de verdad** al mover (no la foto): si cambió hace un segundo, decide con lo de ahora.
* Lo imposible no cambia nada y dice por qué (aviso amarillo en la pantalla). «Quitar de la lista de los choferes» no va con «Todos los
  listos y pagados»: la sincronía lo volvería a ofrecer en minutos.
* **Nunca toca inventario, facturas ni pagos.** Solo la entrega, su libro y una nota interna en la venta («Entregado» a mano y «Se
  devolvió», como siempre).
* RPC: `mover_opciones`, `mover`, `action_historial`, `dcasa.chofer.mover.action_mover` y
  `dcasa.chofer.entrega.action_deshacer_entregado` en la lista blanca de la superficie RPC.

**Deshacer «Entregado» (decisión de la dueña, 20 dic 2026: «Gerencia SÍ puede deshacer un "Entregado" marcado por
error»;** `models/deshacer.py`, reglas puras en `motor/tablero.problema_de_deshacer`). Desde «Entregado hoy» en el tablero
(arrastrar o «Mover a…») o con el botón **«Deshacer entregado»** de la ficha de la entrega y de cada fila del «Historial» (lo
entregado otro día ya no está en el tablero), Gerencia o un administrador la devuelve a **«En camino»** (el mismo chofer, como
iba: se conservan «tomada el» y «va en camino desde»), **«Mandado, sin tomar»** (otra vez en la lista de los choferes, como
mandada por quien lo deshizo; les llega el aviso de pedido nuevo) o **«Cliente no estaba / reprogramar»** (`no_estuvo`, con su
chofer). La **nota es obligatoria** (la misma ventana `dcasa.chofer.mover`; desde la ficha se escoge ahí adónde vuelve).

* **El libro no se reescribe.** Pasa por `_transicion` con `tipo='deshace'` (`reglas.TRANSICIONES_DESHACER`: solo esos tres
  pasos y solo con ese tipo) y suma la fila **«Se deshizo la entrega»** con origen Gerencia, quién y la nota; la fila
  «Entregada» se queda. Una nota interna en la venta.
* **Deja de contar como entregado.** `cerrada_el` se limpia (o, a «no estuvo», es la hora de deshacerlo), «marcada a mano
  por» se borra; el tablero saca la tarjeta de «Entregado hoy» en el mismo momento; la escalera de la venta, de la Zona y de
  **Mi cuenta** se cuentan en vivo con la entrega (vuelven a «En camino», «Con el chofer», «Mandado» o «No pudimos
  entregarla»).
* **La etiqueta de venta** («📦 Ya tiene su pedido» o «🏁 Completado») que **puso el sistema** por la entrega, en los chats y
  en el caso de la Zona de esa venta, vuelve a lo que dice la entrega ahora («🚚 Espera envío»; el caso vuelve a la Zona
  como «después de la venta» si está dentro de sus 45 días). La que puso una persona no se toca. Si después se vuelve a
  entregar, la cadena avanza como siempre.
* **El envío del chofer** (`dcasa_envios` › Envíos por pagar y la cuenta del chofer de `dcasa_choferes_cuentas`) se lee en
  vivo: vuelve a «En camino o por decidir» o a «Por pagar» sin chofer propuesto. **Si ya se le pagó** al chofer el envío
  de esa venta (`dcasa.envio.por.pagar` «Pagado»), **no se deshace** (ni un administrador): ese dinero ya salió; el
  mensaje lo dice y manda a contabilidad a corregir el pago primero.
* **También lo impiden** (dicen por qué y no cambian nada; en el tablero, antes de abrir la ventana): que ya no esté
  «Entregada»; «En camino» de lo que se marcó a mano sin chofer; la venta o la salida canceladas; «Mandado, sin tomar» de
  una salida validada que la sincronía cerraría sola («Listo en bodega» apagado y ningún chofer la llevó); y, **para
  Gerencia, lo entregado hace más de 7 días** («Pídeselo a un administrador»; un administrador siempre puede).
* No se le vuelve a mandar al cliente el correo «tu pedido va en camino» (`correo_ganchos.py` salta el tipo `deshace`).
* **Nunca toca inventario, facturas ni pagos del cliente.**
* Pruebas: `tests/test_deshacer.py` (cada destino, nota obligatoria, quién puede, el libro, tablero, escalera, Mi cuenta y
  etiqueta de venta al día, los 7 días, el envío ya pagado, la venta cancelada, que no toca dinero) y
  `tests/test_deshacer_navegador.py` (arrastrar de «Entregado hoy» a «En camino» con la ventana de la nota).
* Pruebas: `tests/test_tablero_mover.py` (cada movida, quién puede, la ventana de tiempo, la cuenta de chofer de la tienda, que no toca
  inventario ni dinero) y `tests/test_tablero_mover_navegador.py` (arrastrar con las columnas marcadas, lo imposible, «Mover a…» a
  1440 y 390 px, la ventana del chofer y que la Zona no mueve). Capturas: `docs/capturas/choferes_tablero_gerencia_*.png`.

### «Listo en bodega» y la escalera del envío (19 dic 2026, caso S04143)

**El caso.** S04143 (pagada por Yappy, cama a domicilio, la casa de la clienta confirmada en el mapa): la nota de entrega
imprimía solo la ciudad y el teléfono; la venta no decía «a domicilio» ni tenía línea de envío, así que nunca llegó a la
lista de los choferes; Gerencia validó la salida al facturar (para que «Entregas pendientes» no se alargue), el sistema la
dio por «entregada» y «Mandar al chofer» decía «no tiene una salida de bodega pendiente». Nadie sabía si el chofer la
había recogido. Lo que aprobó el dueño (puntos 1, 4 y 5 del plan del 19 dic):

| Qué | Cómo | Dónde |
|---|---|---|
| **Validar la salida = «Listo en bodega»**, no «Entregado» | Ajuste `listo_en_bodega` (Envíos › Ajustes de los choferes, **encendido**; apagado = como antes). La sincronía ya no cierra la entrega como «Bodega la despachó sin chofer» cuando la salida está validada; las salidas validadas desde que se encendió (`listo_en_bodega_desde`) y de los últimos 30 días cuentan como listas (en modo «Todos…» se ofrecen solas). Ferguson (`dcasa_ferguson`) sigue como antes: validar es dárselo al transportista | `entrega.py` (`_salidas_listas`, `_salidas_hechas_recientes`, `_listo_en_bodega`, `por_transportista`) |
| **«Mandar al chofer» con la salida validada** | `_revisar_orden` también mira las salidas validadas de los últimos 30 días sin entrega cerrada; lo que se había cerrado al validar se reabre (`cancelada → disponible`, solo con tipo `reabre`). Una venta **sin método de entrega** se manda si su casa está **confirmada** en el mapa (queda en el libro: «no tenía método de entrega: X la mandó a domicilio») | `mandar.py` |
| **«Entregado» lo marca el chofer** | Nuevo botón del chofer **«Ya voy en camino»** (`POST /choferes/entrega/<código>/en-camino`, `_salir`): la entrega sigue `tomada` y se guarda `en_camino_el` (con su fila `en_camino` en el libro). Antes de eso es «Con el chofer» | `logistica.py`, `controllers/main.py`, `chofer_pedido` |
| **«Entregado» a mano** (el chofer no lo marcó) | Botón de la venta «Marcar entregado a mano» (Gerencia y la Zona; nota opcional —con la acción basta, dijo el dueño—; queda siempre quién y cuándo; solo con la salida validada). Paso `→ entregada` solo con tipo `entrega_mano`; queda `entregada_a_mano_por_id` y se ve «Entregado · marcado a mano por X» | `logistica.py` (`_marcar_a_mano`, `dcasa.chofer.entregado.mano`) |
| **La escalera** Pagado → Listo en bodega → Con el chofer (nombre) → En camino → Entregado (+ No estuvo, Se devolvió, Reprogramada) | `motor/trazabilidad.py` (Python puro) y `sale.order._dcasa_logistica()`: arriba del formulario de la venta, en la franja de la Zona («Listo en bodega», «Con el chofer · X» / «En camino · X», «Entregado · marcado a mano por X») y en el panel de «Entregas pendientes» | `logistica.py`, `franja_zona.py` |
| **Quién la ve** | La Zona, Gerencia, administradores y la jefatura de Inventario. **Las vendedoras de la tienda solo con «Las vendedoras de tienda ven y organizan envíos» encendido** (apagado de fábrica; también en Ajustes › Ventas). Encendido, ellas también usan «Mandar al chofer» (origen «Ventas de la tienda» en el libro); «Entregado» a mano sigue siendo de Gerencia y la Zona | `ve_envios`, `puede_mandar` en `entrega.py` |
| **Mi cuenta** | Lo de siempre, pero una salida validada de un pedido a domicilio que todavía no salió con un chofer dice **«Lista en bodega»** («Tu pedido ya está listo en nuestra bodega. Pronto sale hacia tu casa.»), no «Entregado». Nada del chofer. Con el ajuste apagado, como antes | `dcasa_mi_cuenta` (`_mc_traza`, que llama a `sale.order._dcasa_logistica_cliente` si este módulo está) |
| **La nota de entrega** | Bloque «Dónde entregar»: zona, dirección escrita, la del mapa, cómo reconocer el sitio, quién recibe, el teléfono de respaldo y, **solo con el punto confirmado y confiable**, un QR y los enlaces de Google Maps y Waze al punto. Sin punto confiable: **«Sin punto: pídelo al cliente.»** Al lado, el QR de la página del chofer de siempre. La pantalla del chofer muestra además «Según el mapa» | `views/nota_entrega_templates.xml`, `stock.picking._dcasa_nota_direccion` |
| **Inicio › «Entregas pendientes» partido** | Para quien ve los envíos, la cifra abre la lista de siempre a la izquierda y a la derecha un tablero chico (listo en bodega por mandar, mandado sin tomar, con el chofer, en camino, cliente no estaba, devuelto, entregado hoy). El borde se arrastra (como el de la Zona), con el teclado también; el ancho se guarda por persona en el navegador; doble clic lo deja como estaba; a 390 px van una debajo de la otra. En la cabecera del tablero chico, **«Ver tablero completo»** (también tocando su título) abre Envíos › Tablero de entregas (la misma acción del menú) y **«⤢ Ampliar»** le da todo el ancho de la pantalla (y «Volver a la lista») | `logistica_panel.py` (`panel_logistica`, `panel_abrir`), `static/src/logistica/` |

**Nada de esto toca inventario, facturas ni pagos.** `sale.order.delivery_status` de Odoo (que dice «entregado» cuando
la salida está hecha) no se cambió: lo que cuenta la verdad es la escalera. **Volver atrás:** apagar «Validar la salida de
bodega es Listo en bodega» en Envíos › Ajustes de los choferes; o quitar `logistica, logistica_panel` de `models/__init__.py`
y los dos XML del manifiesto.

### Estados

`pendiente` (a domicilio, aún no listo) → `disponible` → `tomada` → `entregada` / `no_estuvo` / `devuelta`. Desde el 19 dic 2026
dos pasos más, cada uno solo con su tipo: `cancelada → disponible` (`reabre`, volver a mandar lo que se cerró al validar la salida) y
`pendiente/disponible/tomada/no_estuvo → entregada` (`entrega_mano`, «Entregado» a mano, nota opcional). Además
`cancelada` («ya no hace falta»: Bodega despachó sin chofer, o se canceló la salida o la venta). Los pasos permitidos están en
`motor/reglas.py::TRANSICIONES` (probados): nadie entrega lo que no tomó, nada sale de «entregada» ni de «devuelta»; de
«no estuvo» solo se vuelve a «disponible» si Gerencia o la Zona lo ofrece otra vez (cuenta un intento más). Desde el 15 dic 2026, además,
«Reprogramar» devuelve a `pendiente` lo que todavía no se entregó (`TRANSICIONES_REPROGRAMAR`, solo con `tipo='reprograma'`).

Una entrega **tomada** no se cierra porque Bodega valide la salida (el chofer ya va en camino). Si se **cancela** la salida o
la venta, queda `cancelada` y el chofer lo ve en su historial como «Ya no hace falta».

### El candado: dos choferes no toman el mismo

Todo cambio de estado pasa por **un solo método** (`_transicion`) que hace un `UPDATE … WHERE estado = <el de antes> AND
chofer_id IS NOT DISTINCT FROM <el de antes>`: compara y cambia en un solo paso en la base. Si dos choferes tocan a la vez,
uno gana y al otro le sale «**Ya la tomó otro chofer**». Marcar dos veces (doble toque) no repite nada. Nadie escribe `estado`
ni `chofer_id` por RPC: el ACL del modelo es **solo de lectura**.

### El libro (`dcasa.chofer.evento`)

Cada cambio escribe una fila con la **hora del servidor**, quién (el chofer o la persona del panel), de qué estado a cuál, la
nota y la foto. **No se edita ni se borra, ni con `sudo()`** (como el libro de puntos). Se ve en la pestaña «Libro de la
entrega». Además la venta recibe una nota interna de cómo salió el viaje (sin dinero).

### «Se devolvió»: solo avisa

Crea, sin fallar nunca el viaje marcado: un **mensaje en la salida de bodega** (con bandeja para Gerencia y la jefatura de
Inventario) y una **tarea** para cada una de esas personas. **No** mueve inventario, **no** crea nota de crédito ni
devolución de Odoo, **no** toca la factura ni el pago (la prueba compara movimientos, existencias, asientos, pagos y saldo de
la factura antes y después). Bodega recibe la mercancía y corrige a mano; Gerencia decide qué pasa con el viaje y con el
pedido. El borrador de devolución y la nota de crédito quedan para una fase posterior **con revisión de dinero**.

## Lo que ve el cliente en Mi cuenta

El cliente ve cómo va su pedido a domicilio en **Mi cuenta** (`/mi-cuenta`: el inicio, «Compras» y el detalle de la compra). Es el
módulo `dcasa_mi_cuenta` el que lo **lee** de `dcasa.chofer.entrega` (solo lectura: este módulo no cambió). Las palabras están en
`dcasa_base/entrega_palabras.py` (Python puro, con pruebas; una sola copia desde el 2026-12-12) y `dcasa_mi_cuenta/motor/envio.py`
solo decide qué claves salen hacia el cliente:

| Estado del chofer | Lo que dice Mi cuenta | Qué hace el cliente |
|---|---|---|
| `pendiente`, `disponible` | **Preparando tu pedido** | nada (si le falta pagar, sigue mandando «Cuando termines de pagar…») |
| `tomada` | **En camino** | nada |
| `entregada` | **Entregada** (con el día) | nada |
| `no_estuvo`, `devuelta` | **No pudimos entregarla**, con una frase amable | escribirnos por WhatsApp (botón con el mensaje ya armado) |
| `cancelada` («ya no hace falta») | no cuenta: la compra se ve como siempre (por la salida de bodega) | |

Reglas:

- **«En camino» manda sobre la salida de bodega.** Bodega valida la salida al darle el pedido al chofer; antes eso hacía decir
  «Entregado». Con una entrega con chofer, solo dice «Entregada» cuando el chofer la marcó.
- **Una venta con dos salidas** (dos entregas) sale con un solo estado (si alguna no se pudo, eso; si no, si alguna va en camino, eso; «Entregada» solo
  cuando llegaron todas) y debajo «Entrega 1 de 2 · …». Si una entrega se volvió a ofrecer tras un «no estuvo» (`intento` mayor que 1), dice «Vamos a
  intentar llevarte tu pedido otra vez», sin fecha.
- **Nunca** el nombre, el teléfono ni la foto del chofer, ni las notas del libro, ni el número o el código de la entrega: del chofer solo se
  lee el estado, el intento y cuándo se cerró, y la plantilla recibe una lista blanca de claves (`CLAVES_ENVIO`). Solo se leen las entregas de
  los pedidos que ya salieron filtrados por la ficha del cliente: **no hay ninguna ruta que reciba el id de una entrega**; el pedido de otro
  cliente responde 404 como uno que no existe (probado, incluso adivinando ids).
- **`dcasa_choferes` es opcional para Mi cuenta**: si el módulo no está instalado, o la lectura falla, Mi cuenta se ve como antes (la lectura va en
  un savepoint y deja una advertencia en el registro).
- Si alguien agrega un estado a `dcasa.chofer.entrega`, una prueba de `dcasa_mi_cuenta` falla hasta que se decida qué le dice al cliente
  (`DEL_CHOFER` en `motor/envio.py`).
- Lo que **no** se hizo (decisión de la dueña): el aviso «va en camino» por WhatsApp. (Desde el 12 dic 2026 el cliente también recibe un
  **correo** cuando el pedido va en camino: ver «Aviso por correo "va en camino"».) Mi cuenta no tiene modo noche propio (el sitio público
  no lo tiene; el modo noche es del panel): usa los mismos estilos planos de siempre.

## Lo que ve la gente del panel: la entrega del último pedido (tanda 4, 2026-12-11)

Pedido de la dueña: «mostrar la entrega del chofer (preparando / en camino / entregada / no estuvo) en el caso de la Zona y en
la venta». **Solo lectura**, con las mismas palabras de Mi cuenta (la tabla de arriba), y **nunca** el nombre, el teléfono ni la
foto del chofer, ni las notas del libro, ni el número o el código de la entrega.

* **`motor/entrega_visible.py`** (Python puro): usa las mismas palabras y reglas que Mi cuenta, que viven UNA sola vez en
  `dcasa_base/entrega_palabras.py` (este módulo no puede depender de Mi cuenta, que es del sitio web; los dos dependen de
  `dcasa_base`), y deja pasar solo una lista blanca de claves (`CLAVES`). Agrega una sola cosa a lo que ve el cliente:
  `como_salio`, el NOMBRE del estado («No estuvo en casa» / «Se devolvió»), para quien atiende al cliente. Una prueba
  (`tests/test_entrega_visible.py`) sigue comparando las dos caras y `dcasa_base/tests/test_entrega_palabras.py` cuida que
  compartan los mismos textos y que al cliente nunca le salga `como_salio`.
* **`models/entrega_visible.py`**: `dcasa.chofer.entrega._visible_de_ordenes(ventas)` (una búsqueda para todas), los campos
  calculados `sale.order.dcasa_entrega_estado` y `dcasa_entrega_titulo` (no se guardan, solo lectura; los lee con `sudo` quien ve
  la venta, aunque no tenga acceso a las entregas) y `dcasa.za.caso._za_entrega_visible()` (el gancho que la Zona trae vacío).
* **En la venta:** una línea «Entrega a domicilio» en el formulario (`views/entrega_visible_views.xml`, dentro del grupo de
  detalles de la venta), solo cuando hay entrega con chofer. «No pudimos entregarla» lleva entre paréntesis cómo salió.
* **En la Zona:** el detalle del caso (fila «Su última entrega»), `ver_caso` y `ficha_del_caso`. Detalle y decisiones en
  `docs/ZONA_DE_ATAQUE.md` › «La cotización que vence y la entrega visible».
* Un error al leerla (savepoint) deja una advertencia en el registro y el caso o la venta se ven como antes.
* **Volver atrás:** quitar `views/entrega_visible_views.xml` del manifiesto y `from . import entrega_visible` de `models/__init__.py`.

## Lo que el chofer nunca ve

Precios, totales, facturas, pagos del cliente, **el número de la venta**, la vendedora, conversaciones, correo, cédula y otras
direcciones; tampoco los pedidos ni el pago de otro chofer. **Desde el 23 dic 2026 (el dueño) sí puede ver lo que se le paga por
cada viaje suyo** (el envío, nada más), si Gerencia enciende el ajuste: es la clave `pago` de la lista blanca, con forma fija
(`reglas.pago_limpio`: estado, monto y frase). Se garantiza en capas:

1. **No es usuario de Odoo**: su sesión (`dcasa_chofer`: la ficha y la «huella» de su PIN) no abre el panel, ni `/my`, ni
   `call_kw` (probado: sigue siendo el usuario público).
2. **Lista blanca**: cada página sale de `_vista_disponible` / `_vista_tomada` / `_vista_historial`, que recortan a las claves de
   `motor/reglas.py` (`CLAVES_DISPONIBLE`, `CLAVES_TOMADA`, `CLAVES_HISTORIAL`). Las pruebas buscan centinelas (precios, total,
   nombre de la venta y de la factura, nombre completo del cliente) en cada respuesta.
3. **Un pedido ajeno y uno inventado dan la misma respuesta** (404 con la misma página). El código del pedido es al azar
   (`token_urlsafe`), no el número de la venta.
4. «Avisar que llegué» sale **sin el número de la venta** en el mensaje.

## Seguridad de la entrada

- **PIN como en `/socios`** (`dcasa_socios`): PBKDF2-SHA256 con una sal por ficha **y la pimienta `DCASA_PIN_PEPPER`**, que
  **no se rota nunca**. El PIN no se guarda en claro (ni en el rastro de la ficha). Campo propio: **no se mezcla con la ficha de
  socio**. Sin la pimienta, dice «Habla con la tienda» (no da 500).
- El mismo mensaje y el mismo tiempo (PIN de mentira) para «no existe», «PIN malo», «sin PIN» y «bloqueado» (no es un buscador
  de choferes). **Candado**: 5 fallos seguidos, 15 minutos; 10, un día; Gerencia desbloquea.
- **PIN temporal**: lo dicta Gerencia; con él el chofer no ve nada hasta elegir el suyo. Cambiar el PIN **cierra las demás
  sesiones** (la huella cambia). **Suspender** corta la sesión en la siguiente petición y suelta lo que llevaba.
- **CSRF** en todos los formularios (también «Ya voy» desde la tarjeta, «Tomar los marcados» y «Salir» en Cuenta); **sin `<script>`** (la vista, el orden y «Marcar los N» son enlaces; la cuenta de marcados es CSS); CSP con nonce (`default-src 'none'`); `Cache-Control: no-store`,
  `noindex`, `Referrer-Policy: no-referrer`; sin estilos en línea. Topes por IP (la red /64 en IPv6): 10 entradas por minuto y 120
  peticiones por minuto; la foto, de a dos a la vez.
- **Borde** (`edge/`): `/choferes` en `NEVER_CACHE_PREFIXES`; `/choferes/entrar` y `/choferes/pin` con el freno «acceso»; el código del
  pedido no va al registro (`/choferes/entrega/:codigo`); `choferes` reservada para que la «entrada» del equipo no la tape.

## Quién puede qué en el panel

| | Gerencia / admin | Persona de la Zona | Caja y jefatura de Inventario | Vendedora y Bodega (Inventario usuario) | Portal |
|---|---|---|---|---|---|
| Envíos › **Choferes** (celular, PIN, suspender) | todo (admin borra) | solo mira | no | no | no |
| Envíos › **Entregas de los choferes** | ve todas | ve todas | ve todas | mira (la vendedora con «solo lo suyo» ve las de sus ventas) | no |
| Asignar, soltar, volver a ofrecer | sí | sí | no | no | no |
| **Mandar al chofer** y el aviso por WhatsApp | sí | sí | no | no | no |
| Ajustes de los choferes (qué pedidos ven, orden de la lista, tope, aviso a Bodega, correo «va en camino») | sí | no | no | no | no |
| Envíos › **Tablero de entregas** | ve | ve | la jefatura de Inventario ve (Caja no) | no | no |
| **Mis pedidos** (su propia página) | lo de todas, con selector | lo suyo | no | la vendedora, lo suyo y solo con el interruptor (apagado) | no |
| **Reprogramar** y «Mandar al chofer» desde el tablero | sí | sí | no | no | no |
| **Recibido en bodega** | sí | no | la jefatura de Inventario sí | no | no |
| Escribir estado o chofer por RPC | nadie | nadie | nadie | nadie | nadie |

Los celulares con avisos (`dcasa.chofer.push`) y la cola de avisos solo los lee un administrador; Gerencia ve cuántos tiene cada chofer.
Las reglas de registro (`security/choferes_security.xml`) replican «solo lo suyo» de las vendedoras. El hash del PIN solo lo
lee un administrador (`groups='base.group_system'`). Los métodos públicos nuevos están en la `LISTA_BLANCA` de
`TestSuperficieRpc` con su motivo.

## Pantallas del panel

- **Envíos › Choferes**: lista y ficha con «Dar un PIN nuevo», «Desbloquear», «Suspender», «Reactivar» y el rastro (chatter).
- **Envíos › Entregas de los choferes**: lista (botón «Actualizar»), ficha con «Asignar a un chofer», «Soltar», «Volver a ofrecer» y
  el libro; filtro «Nadie la tomó (se avisó a Bodega)» y columnas «Disponible desde» y «Se avisó a Bodega el» (opcionales).
- **Envíos › Tablero de entregas** (Gerencia, administradores, la Zona y la jefatura de Inventario): las seis columnas con su cuenta
  grande, filtros y los botones «Mandar al chofer», «Reprogramar» y «Recibido en bodega» (ver «Tablero de entregas»); Gerencia y los
  administradores además arrastran tarjetas o usan «Mover a…», y «Historial» abre lo que ya salió del tablero. La ficha de la
  entrega trae también «Mandar al chofer» (si espera), «Reprogramar» y «Recibido en bodega», y muestra el día acordado.
- **Envíos › Ajustes de los choferes** (Gerencia y administradores): una sola ficha con **qué pedidos ven los choferes** (solo los que
  manda la Zona o Gerencia, de fábrica, o todos los listos y pagados), si con un solo chofer se le asigna directo, el **orden de la
  lista** del chofer («Por zona; dentro de cada zona, el más antiguo primero», de fábrica), los minutos del aviso «pedido sin tomar» (20 de fábrica; 0 apaga), el tope de pedidos a la vez (0 = sin tope, de fábrica), los **días de historial que ve el chofer** (7 de fábrica) y si se avisa por correo al cliente cuando su pedido va en camino (encendido de fábrica). Sin botones: es un formulario común y el
  permiso lo da el ACL; cada cambio queda en el rastro.
- La Guía (`guia.json`) trae «Dar de alta a un chofer y darle su PIN», «Ver, asignar o soltar los pedidos que llevan los choferes»,
  «Mandar un pedido al chofer y avisarle por WhatsApp», «Elegir qué pedidos ven los choferes y en qué orden»,
  «Elegir cuánto esperar antes de avisar que nadie toma un pedido», «Elegir cuántos pedidos puede llevar un chofer a la vez» y
  «Avisar por correo al cliente cuando su pedido va en camino» y «Ver en un solo lugar cómo van las entregas» (el tablero).

## Para instalarlo (y para replicarlo)

- Módulo `dcasa_choferes` (depende de `dcasa_envios`, `dcasa_ubicacion`, `dcasa_barras`, `dcasa_socios`, `dcasa_zona_ataque` y, desde
  la versión `19.0.1.1.0` (12 dic 2026), `dcasa_correo`: el aviso «va en camino» sale por su capa de correo). Está
  en `ODOO_MODULES` de `docker/entrypoint.sh` y en `MODULES` del `Makefile`.
- Hace falta `DCASA_PIN_PEPPER` (ya existe para los socios). Los avisos push piden además `DCASA_VAPID_PUBLIC`, `DCASA_VAPID_PRIVATE` y `DCASA_VAPID_SUBJECT`
  (opcionales: sin ellas quedan apagados; ver «Las claves VAPID»). **No hay cifras de D'CASA en el código**.
- Un negocio que no lo quiera no lo agrega a `ODOO_MODULES` (docs/REPLICAR.md §7).
- Después de desplegar: dar de alta a un chofer de prueba, dictarle el PIN, abrir `/choferes` en un celular y comprobar la lista.

## Ligar la deuda al chofer (`dcasa_choferes_cuentas`)

Pedido de la dueña (2026-12-11): cada envío queda ligado al chofer que lo llevó; el saldo pendiente lo ven Administración, Gerencia
y contabilidad, **nunca** el chofer. Es un módulo puente (depende de `dcasa_envios` y `dcasa_choferes`) para no mezclar la pantalla
del chofer con el dinero. **No cambia** cuándo nace la deuda (`dcasa.envio.por.pagar`, al validar la salida), ni su monto, ni
paga nada solo, ni el aviso de Telegram (que sigue al chofer de siempre).

**El contacto de pago.** El chofer de `/choferes` (`dcasa.chofer`) no es un contacto de Odoo (solo tiene celular y PIN), y la
factura de proveedor y el pago de «Pagar al chofer» van a un contacto (`res.partner`). Por eso Gerencia liga cada chofer con su
contacto **una vez**, en su ficha (Envíos › Choferes › «Contacto para pagarle»; queda en el rastro de la ficha). **No se adivina
por nombre ni por celular**: sin contacto ligado, no se propone a nadie.

**Qué propone «Pagar al chofer».** Al abrir la ventana de una deuda, se mira la entrega del chofer de la **misma salida** que dio
origen a la deuda (`entrega_id`, única por salida):

| El viaje… | Campo «Chofer» | La ventana dice |
|---|---|---|
| salió **Entregado** y el chofer tiene contacto ligado | ese contacto (se puede cambiar) | quién lo llevó y cuándo; «no se paga nada hasta que toques Pagar» |
| salió **Entregado**, sin contacto ligado | el chofer de siempre (como antes) | quién lo llevó y que falta ligar su contacto |
| **va en camino** (tomada) | el chofer de siempre | que todavía va en camino |
| **No estuvo en casa** / **Se devolvió** | el chofer de siempre (como antes): **no se propone nada** | el estado y la **nota del chofer**; «lo decide Gerencia, caso por caso» |
| no hay viaje de chofer (Bodega despachó sin chofer, o es de antes de la pantalla) | el chofer de siempre | nada: todo como antes |

Si la venta tuvo **otro viaje con otro chofer**, la ventana lo avisa («Ojo: esta venta tuvo otro viaje con …»); la propuesta sigue
al viaje de la salida que dio la deuda. Quien paga puede cambiar el chofer siempre.

**Cuenta por chofer** (Envíos › Cuenta por chofer; los mismos que pagan al chofer: contabilidad y Gerencia; el chofer, las
vendedoras, Bodega y la Zona **no** lo ven). Vista de solo lectura (SQL, `dcasa.chofer.cuenta`) con **una fila por envío por
pagar**, agrupada por chofer. Nada se inventa: el monto es el del envío por pagar y el pago es el que hizo «Pagar al chofer».

| Situación | Cuándo | Qué suma |
|---|---|---|
| **Por pagar** | el viaje salió «Entregado», o no hubo viaje de chofer de la pantalla (sale en «Sin chofer de la pantalla», para que el total cuadre con Envíos por pagar) y no se ha pagado | «Por pagarle» |
| **En camino o por decidir** | hay chofer pero el viaje va en camino, «No estuvo en casa», «Se devolvió» o se canceló, y no se ha pagado | «En camino o por decidir» (no se afirma que se le deba) |
| **Pagado** | ya se le pagó | «Ya pagado» (las mismas cifras de los pagos) |

Las tres sumas dan el monto de cada envío. También: «Envíos entregados» (viajes marcados «Entregado»), «Se le pagó a» (el contacto) y
«Pagado a otro contacto» (si contabilidad escogió uno distinto del ligado). Filtros: entregados, por pagarle, en camino o por
decidir, ya pagados, sin chofer de la pantalla, **fecha del viaje** y **fecha del pago** (mes, trimestre o año; o un filtro
propio); agrupa por chofer (de entrada), situación o mes. La fecha del viaje es cuando el chofer lo marcó «Entregado» o, si todavía
no, cuando Bodega lo despachó.

**El chofer no ve esta pantalla**: no es usuario de Odoo y el ACL de la cuenta y de la deuda es de contabilidad y Gerencia
(`account.group_account_user`). Con el ajuste «El chofer ve lo que se le paga» apagado (de fábrica), las pantallas de
`/choferes` no llevan ningún dato de dinero (probado con centinelas: monto, deuda, venta y su contacto de pago no aparecen en
sus páginas ni por el RPC de Odoo). Encendido, ve solo el envío de sus viajes: ver «Pago semanal a los choferes».

**Para volver atrás**: desinstalar `dcasa_choferes_cuentas` (quita la pantalla, el campo «Contacto para pagarle» y la propuesta;
`dcasa_envios` y `dcasa_choferes` quedan como estaban) o sacarlo de `ODOO_MODULES`.

## Pago semanal a los choferes (23 dic 2026)

Decisión del dueño: **todo el envío que paga el cliente es del chofer que lo entregó; D'CASA no se queda nada; se paga por
semana**, y el chofer puede ver su pago en `/choferes`. No hay tarifa nueva: el monto es el del envío por pagar
(`dcasa.envio.por.pagar`, lo que la factura llevó a la cuenta de los envíos, sin ITBMS). Todo vive en `dcasa_choferes_cuentas`.

**Ajustes** (Envíos › Ajustes de los choferes, bloque «Pago semanal a los choferes»; `models/ajustes.py`). Lo que el dueño
todavía no contestó queda como ajuste con el valor que el sistema ya tenía:

| Ajuste | De fábrica | Qué cambia |
|---|---|---|
| El chofer ve lo que se le paga | **apagado** | su aplicación muestra el envío de cada viaje y lo de la semana |
| La semana de pago empieza el | lunes (lunes a domingo) | cómo se agrupa el cierre y qué es «esta semana» para el chofer |
| Día en que se les paga | vacío (sin día fijo) | el chofer lee «Se paga los …»; no paga nada solo |
| Pagar también «No estuvo en casa» y «Se devolvió» | **apagado** (lo decide Gerencia, caso por caso) | encendido, cuentan como por pagar |

Con **envío gratis** por promoción el chofer recibe cero (la promoción anula el envío en la factura y no nace deuda). No es un
ajuste: pagarle algo en ese caso pide una cuenta de gasto, y eso lo decide la contadora.

**Lo que ve el chofer** (`models/pago_chofer.py`; solo con el ajuste encendido y la cuenta de los envíos por pagar puesta):

| Dónde | Qué lee |
|---|---|
| Disponibles y el detalle antes de tomar | «Te pagan **B/. 15.00**». Nunca nombre, dirección ni teléfono del cliente (regla de siempre) |
| Mías y el pedido tomado | «Te pagan **B/. 15.00**» |
| Historial, arriba | «Esta semana: **B/. X** por cobrar · **B/. Y** ya pagado»; si quedó algo de semanas anteriores, también lo dice |
| Historial, cada viaje | «**B/. 15.00** · Por pagarte» o «**B/. 15.00** · Pagado el 23/12» |
| Viaje «No estuvo en casa» o «Se devolvió» | «Lo decide la tienda», sin cifra (salvo el ajuste) |
| La venta no cobró envío, o salió gratis | «Sin envío cobrado» (nunca «B/. 0.00») |
| Se cobró envío pero no está en los envíos por pagar (facturado antes de encender la cuenta, u otro viaje de la misma venta) | «Pago por confirmar con la tienda», sin cifra |
| Se le pagó a un contacto que no es el suyo | «Pagado a otro contacto: habla con la tienda» |

Antes de que nazca la deuda (Bodega no ha validado), la cifra es lo que la factura ya llevó a los envíos por pagar o, sin
factura, el envío de la venta sin ITBMS (`_envio_cobrado`): es lo mismo que llegará. La cifra del chofer y la de Gerencia salen
de la misma fuente; la prueba `TestLosDosLadosVenLoMismo` compara los totales de una semana y cada viaje.

**Cierre semanal** (Envíos › Cierre semanal de choferes; contabilidad y Gerencia; `dcasa.chofer.semana`, vista SQL de solo
lectura). Una fila por chofer y por semana: envíos entregados, por pagarle, por decidir, ya pagado y estado. Suma las mismas
filas de «Cuenta por chofer» (`cuenta.SQL_BASE`). La semana es la del día en que el chofer marcó «Entregado», en la hora de
Panamá. Filtros: por pagar, por decidir, pagadas y semana; agrupa por semana (de entrada), chofer o estado; tiene pivote y
gráfica. **Para exportar a Excel** se usa la exportación de siempre de la lista; el detalle pedido por pedido («Ver envíos», o
Envíos › Cuenta por chofer) trae chofer, pedido, cliente, fecha del viaje, semana, monto, situación, fecha del pago y quién lo
marcó pagado.

**«Marcar pagada la semana»** (`action_pagar_semana`): paga, uno por uno, los envíos «Por pagar» de ese chofer en esa semana con
el flujo de «Pagar al chofer» (la misma acción sensible `pagar_envio_al_chofer`, confirmada por quien toca el botón): mismo
diario, al **contacto para pagarle** del chofer, **una factura de proveedor y un pago por envío**.

* **Antes de pagar, una ventana dice a quién, de qué semana y cuánto** (`dcasa.chofer.semana.pago`). El botón manda lo que la
  persona tenía en pantalla (chofer, semana y monto) y el servidor lo compara dos veces, al abrir la ventana y al pagar: si
  algo cambió (el número de la fila es de una vista y puede pasar a ser de otro chofer, o entró otro envío), **no paga nada**
  y dice «Esto cambió desde que abriste la pantalla…».
* **Nunca dos veces**: cada envío tiene su candado y lo ya pagado no entra. Tocar el botón otra vez no hace nada.
* **Sin contacto para pagarle** o sin diario: no paga nada y dice qué falta.
* Un envío cuya factura cambió después del despacho **se salta** y se nombra en el aviso; los demás se pagan.
* Lo «por decidir» (en camino, fallido) no se paga aquí.
* Cada pago se confirma por separado (como hoy): si uno falla, los anteriores quedan hechos y el aviso dice cuál no.
* **Solo una persona** de contabilidad o Gerencia. Un agente de IA nunca (se comprueba en el servidor y la herramienta de
  Brian ya lo bloquea); **no es una herramienta de Brian ni del MCP**.

**Pagado a otro contacto.** Si contabilidad le pagó el envío a un contacto distinto del que el chofer tiene ligado, **no
cuenta como «Ya pagado» del chofer**: va en la columna «Pagado a otro contacto» (`monto_pagado_otro`), la semana queda en
«Pagado a otro contacto: revisar» (no en «Pagada») y el chofer lo lee igual en su viaje y no lo ve sumado arriba.

**Un envío por pagar no se puede crear a mano**: la lista de Envíos › Envíos por pagar no deja crear y el permiso es de solo
lectura. Lo entregado antes de encender la cuenta (23 dic 2026) se anota a mano en contabilidad, fuera del sistema (decisión
del dueño).

**Mover una entrega ya entregada** (tablero o ficha): la ventana de «Deshacer entregado» dice en rojo **«Esto le quita el
viaje (y el pago) a <chofer>. Queda escrito que lo hiciste tú.»** y la fila del libro lo repite («Le quita el viaje (y el pago)
a …», con quién lo hizo). Solo cuando de verdad pierde el viaje (a «Mandado, sin tomar» o a «Cliente no estaba»): a «En camino»
lo conserva y no se avisa. «(y el pago)» solo se dice si la tienda lleva los envíos por pagar. **Si el envío ya se le pagó, no
se deshace** (regla del 20 dic, `_pagado_al_chofer`): primero lo resuelve contabilidad. La nota de por qué se deshace sigue
siendo obligatoria (decisión del 20 dic). Un error al calcular el pago nunca tumba la pantalla del chofer: sale sin esa línea
y queda en el registro (`_con_pago`).

Pruebas: `dcasa_choferes_cuentas/tests/test_pago_semanal.py`. Capturas: `docs/capturas/choferes_pago_*.png`.

## Lo que falta (anotado, no hecho)

- ~~**Avisos push con app instalable** (decisión 2)~~: hecho (ver «Avisos en el celular»). Falta, anotado: que el aviso lleve a un pedido
  concreto y que todas las pantallas (no solo Avisos) vuelvan a registrar el celular si el navegador cambia la suscripción (exige
  script en más pantallas).
- ~~**Viajes por lote** y ruta sugerida de paradas~~: hecho (ver «Viajes por lote y “Mi ruta”»). Queda por decidir si Gerencia quiere ver en el
  panel el viaje completo de un chofer (hoy se ve pedido por pedido en «Entregas de los choferes», filtrando por chofer), y si la ruta
  debe medirse algún día por carretera (hoy es en línea recta, sin servicios de pago).
- ~~«Si nadie lo toma, Bodega recibe aviso»~~: hecho (ver «Pedido sin tomar»), una vez por oferta. A quién le llega quedó decidido (2026-12-11):
  Gerencia y administradores de Inventario, **sin** un grupo de Bodega aparte.
- ~~**Ligar la deuda al chofer** (`dcasa.envio.por.pagar`)~~: hecho en el módulo `dcasa_choferes_cuentas` (ver «Ligar la deuda al
  chofer» abajo): «Pagar al chofer» propone al chofer que entregó y hay una «Cuenta por chofer» para Gerencia y contabilidad. No se
  tocó cuándo nace la deuda ni el monto, y nada se paga solo.
- ~~**Mi cuenta** con «En camino / Entregada / No pudimos entregarla»~~: hecho (ver «Lo que ve el cliente en Mi cuenta»). El aviso «va en camino»
  por **correo** también está hecho (12 dic 2026: ver «Aviso por correo "va en camino"»); por WhatsApp no (decisión 7: la dueña lo dejó
  para después).
- ~~**Brian de lectura** («¿qué pedidos lleva Luis?»)~~: hecho, solo lectura: `entregas_de_choferes`, `resumen_de_choferes` y `ver_entrega_de_pedido`
  (ver `docs/BRIAN.md`, «Choferes»). Falta, si ella lo pide, cuánto tarda cada chofer y abrirlo a los asistentes de IA externos.
- ~~«Dejar» un pedido por el propio chofer y un tope de pedidos a la vez~~: hecho (ver «Dejar un pedido» y «Tope de pedidos a la vez»).
- **Más adelante, reparto automático** (decisión 9): por zona, distancia o chofer libre. Hoy todo cae en el único chofer con PIN; el reparto
  no está hecho y la «capacidad del transporte» se dejó fuera a propósito.
- **Aviso por WhatsApp desde el sistema**: hoy es un enlace que toca la persona. Que el sistema le escriba solo al chofer (por el QR o por la
  API oficial) queda para cuando la dueña lo pida.
- **Una vendedora no asigna.** La dueña dijo que, si el pedido es por la web, lo asigna Gerencia o lo toma el chofer; para los
  demás pedidos hoy asignan Gerencia y la Zona. Falta su palabra de si una vendedora también puede asignar los que no son web.
- La política de privacidad debe decir que el chofer ve el nombre, la dirección y el teléfono del cliente mientras lleva su pedido
  (la redacta la asesoría legal): ver «Texto propuesto para la política de privacidad» abajo.

## Preguntas abiertas para la dueña (viajes por lote, dejar y tope)

- **¿Cuántos pedidos como tope?** Hoy no hay cifra (0 = sin tope). Cuando la tenga, la pone Gerencia en Envíos › Ajustes de los choferes.
- **¿El tope también vale cuando Gerencia o la Zona asignan?** Hoy no: asignar es una decisión de una persona del panel y puede pasar
  del tope (el chofer, en cambio, no puede tomar más hasta bajar del tope). Si ella quiere que también frene al asignar, es un cambio
  chico (`_asignar` llamaría a `_exigir_cupo`).
- **¿Se le avisa a Gerencia cuando un chofer deja un pedido?** Hoy solo queda en el libro de la entrega (con su motivo) y el pedido se
  vuelve a ofrecer con el aviso de siempre (un solo aviso por oferta). No se avisa aparte para no hacer ruido.
- **¿Se le oculta el pedido al chofer que lo dejó?** Hoy lo ve como cualquier otro disponible (podría arrepentirse y volver a tomarlo).
- **¿La ruta por carretera?** Hoy el orden es en línea recta con los puntos que ya tenemos (sin servicios de pago). Medirlo por
  carretera pediría un servicio de mapas aparte.

## Preguntas abiertas para el dueño (12 dic 2026: orden por zona y correo «va en camino»)

- **¿En qué orden van las zonas entre sí?** Hoy, por orden alfabético (sin acentos). El dueño dijo «por zona; dentro de cada zona, el
  más antiguo primero» y no dijo el orden de las zonas. Alternativa si lo prefiere: que vaya primero la zona del pedido que más lleva
  esperando (es un cambio chico en `clave_de_orden`).
- **¿«En camino» desde que la Zona manda el pedido?** Con un solo chofer, «Mandar al chofer» deja la entrega asignada (`tomada`) y Mi
  cuenta ya dice «En camino»; el correo sale en ese mismo momento, aunque el chofer todavía no haya salido de la tienda. Así lo pidió
  el dueño («cuando el pedido pasa al estado que el cliente ve como En camino»). Si prefiere que el correo salga solo cuando el chofer
  de verdad toma el pedido, hay que separar «asignada» de «en camino» (cambia también Mi cuenta).
- **¿Otro correo si el cliente no estuvo y se vuelve a intentar?** Hoy es **un solo correo por entrega**, aunque se vuelva a ofrecer y
  se tome otra vez después de «No estuvo en casa». Mi cuenta sí dice «Vamos a intentar llevarte tu pedido otra vez».
- **¿Un correo de muestra?** En staging el correo no sale a nadie (a propósito). Un botón «Mandarme un correo de muestra» en Ajustes de los
  choferes (como el «Enviar correo de prueba» de Ajustes › Correo a clientes) dejaría ver cómo queda sin tocar a un cliente. No está
  hecho.

## Preguntas abiertas para el dueño (15 dic 2026: tablero de entregas)

- **¿El tablero como pantalla de inicio?** Hoy es el primero del menú Envíos para Gerencia, la Zona y la jefatura de Inventario; no se
  cambió la pantalla con que abre el sistema cada persona. Si lo quiere de inicio para alguien, es un ajuste de su usuario.
- **¿Bodega (Inventario usuario) también marca «Recibido en bodega»?** Hoy lo marcan Gerencia y la jefatura de Inventario (los mismos que
  reciben el aviso de «se devolvió»). La vendedora tiene el mismo permiso de Inventario que Bodega, por eso no se abrió a ese grupo.
- **¿«Por mandar» también con lo que tiene solo un abono?** Hoy solo sale lo pagado completo (lo que se puede mandar). Con abono
  saldrían muchos apartados que todavía no se despachan.
- **¿Las franjas de hora fijas?** Hoy la hora acordada es texto libre («de 2 a 5 de la tarde»): no hay horario de reparto definido.
- **¿El chofer puede reprogramar desde su celular al marcar «No estuvo»?** Hoy reprograma la persona del panel (después de hablar con el
  cliente); la pantalla del chofer no cambió.
- **¿Se le avisa al cliente el día nuevo?** Hoy no sale nada solo (ni correo ni WhatsApp): queda en el libro y en la venta.

## Texto propuesto para la política de privacidad

Propuesta para que la revise la asesoría legal. **No se editó** la página pública (`/privacidad`, plantilla `privacidad_cuerpo` de
`website_dcasa`): hoy dice que el chofer ve el punto de entrega «en una página de solo lectura que se cierra a los pocos días»
(el QR del comprobante). Con «Mis entregas» hay un segundo camino a los mismos datos, y debe decirse. Lo que dice cada línea es lo
que hace el código hoy (`_vista_disponible`, `_vista_tomada`, `_vista_historial`, probado con centinelas).

**En «Qué datos guardamos»** (agregar al punto de «Cuando compras» o como punto nuevo):

> **Cuando un chofer lleva tu pedido**: además de lo que ya guardamos de tu entrega, queda anotado quién lo llevó, cuándo lo tomó,
> cómo salió (entregado, no estuvo en casa o se devolvió) y la nota o la foto que el chofer deje al cerrar el viaje.

**En «Para qué los usamos»** (reemplaza el punto «Llevarte el pedido a la puerta»):

> Llevarte el pedido a la puerta. Cuando un chofer toma tu pedido, **ve tu nombre de pila, la dirección de entrega y las
> indicaciones para llegar, quién recibe, tu teléfono (y el de respaldo, si nos lo diste) y la foto de la fachada, si la
> compartiste, solo mientras lleva tu pedido**: los usa únicamente para llegar a tu casa, llamarte si hace falta y avisarte que llegó. Antes de que
> un chofer tome tu pedido, los choferes solo ven la zona y qué lleva, sin tu nombre, tu dirección ni tu teléfono. Cuando el chofer
> marca el pedido como entregado, no estuvo en casa o devuelto, o cuando el pedido pasa a otro chofer, deja de ver esos datos. El
> chofer no ve facturas, precios ni pagos, ni tus conversaciones con nosotros. También puede ver el punto de entrega en la
> página de solo lectura del comprobante, que se cierra a los pocos días de entregado el pedido (y nunca dura más de 90 días desde la
> compra).

**En «Con quién los compartimos»** (si la asesoría considera que los choferes son un tercero y no parte del equipo):

> **Choferes que llevan tus pedidos**: ven los datos de entrega descritos arriba, solo del pedido que llevan y solo mientras lo
> llevan. Entran con su celular y un PIN personal, y cada paso del viaje queda anotado con quién y cuándo.

**Si se encienden los avisos al celular** (agregar a «Con quién los compartimos» o a «Qué datos guardamos»):

> **Avisos en el celular de los choferes**: si un chofer activa los avisos, guardamos la dirección técnica de su celular que le da el
> servicio de avisos de su navegador (Google, Apple o Mozilla) para mandarle un aviso cuando hay un pedido nuevo. El aviso solo dice la
> zona («Hay un pedido nuevo en…») y viaja cifrado: no lleva el nombre, la dirección ni el teléfono del cliente, ni dinero. El chofer
> puede quitar los avisos de su celular cuando quiera.

Para la asesoría: (1) el chofer **no** es usuario del sistema y no puede ver nada más que sus pedidos; (2) lo que ve se recorta
en el servidor con una lista de campos permitidos; (3) el código dice «nombre de pila» (la primera palabra del nombre), no el
nombre completo; (4) el número de días de la página del QR es el que ya dice la política hoy, no uno nuevo.

## Pruebas

`addons/dcasa_choferes/tests/` (todo con datos inventados): la disponibilidad (`test_disponibilidad`: la ficha y la última vez,
el interruptor, tomar en «No estoy», el push solo a los disponibles, el aviso de «nadie disponible» por la bandeja, por el
Telegram de Gerencia y por el de la Zona, que un aviso caído no rompe nada, los tres avisos de trabado una sola vez, dejar con
motivos, regresar a la tienda y «Recibido en bodega», mandar al único chofer que no está y la línea «Choferes hoy»), el rediseño por pestañas (`test_rediseno`: las reglas nuevas y la
lista blanca, cada pestaña con su título y sin script, la dirección de siempre, los numeritos, la tarjeta con el peaje, la vista
por zona y el orden por chofer, «Marcar los N», que «Tomar los marcados» dice cuál ya no estaba sin buscar pedidos ajenos, la ruta
al centro de la zona y nunca a la casa, el paso a paso, Mías, el historial por día y su ajuste, Cuenta, los estados vacíos, que
ninguna pantalla trae dinero, que la lista hace las mismas consultas con dos pedidos que con diez y, en Chrome, la barra fija, el
celular de 320 px y el modo oscuro gris), reglas y lista blanca (`test_reglas`), ficha, PIN y candado (`test_ficha`),
cuándo queda disponible, el candado de dos choferes, cómo sale un viaje, «se devolvió», asignar, el libro y las reglas de registro
(`test_entrega`), el aviso «pedido sin tomar» y sus ajustes (`test_aviso_sin_tomar`), la ruta sugerida, el tope y el motivo de dejar un pedido como reglas puras (`test_ruta`), tomar varios juntos, dejar un pedido, el tope y sus
ajustes en el modelo (`test_lotes`) y por HTTP (`test_lotes_rutas`), las rutas por HTTP con dos choferes, CSRF, topes y sesión (`test_rutas`), el celular a 390 px con Chrome
(`test_navegador`), los menús y la Guía (`test_menus_guia`), «Mandar al chofer» (`test_mandar`: el modo de fábrica, que la sincronía no ofrece sola, mandar con uno o dos choferes,
las faltas en palabras sencillas, idempotencia, savepoint, permisos, el aviso por WhatsApp sin datos del cliente, la API de la Zona y la lista del chofer por HTTP con su orden y sin fugas), los avisos push (`test_push`: claves, direcciones aceptadas, una fila por oferta, un aviso a cada
celular solo con la zona y descifrado como lo haría el celular, 404/410, fallos que no frenan nada, rutas y manifiesto) y el service worker
corrido con Node (`test_push_sw`; se salta si no hay Node). El orden por zona y la migración de la fábrica: `test_orden_zona` (zonas y antigüedades mezcladas por HTTP,
las otras opciones, la migración solo si nadie tocó el orden y que nunca falla) y `test_reglas` (la llave, con datos raros). El correo «va en camino»:
`test_correo_en_camino` (con correo, sin correo, doble toque, que falla al encolar, al armar y en Resend, interruptores, un aviso viejo, lo que dice y lo que no
dice, el botón y la política). El tablero: `test_tablero` (cada estado en su columna, los textos y el rojo, lo pagado que nadie
mandó y lo web, que cada cambio mueve la tarjeta al momento, que un fallo del tablero no frena la entrega, mandar desde la tarjeta,
reprogramar desde cada estado con su libro y sin ofrecerlo antes del día, en los dos modos, lo que ya salió de bodega, lo que no se
puede, recibido en bodega sin mover inventario ni dinero, quién ve y quién toca qué, que el chofer no llega por HTTP y la Guía). Además `TestSuperficieRpc` y, en el borde, `edge/test/` (rutas y
registro). Lo que ve el cliente: `addons/dcasa_mi_cuenta/tests/test_envio.py` (las palabras, cada estado, que no sale nada del chofer, que un
cliente no ve la entrega de otro ni adivinando ids, y que sin `dcasa_choferes` Mi cuenta no se cae).

`addons/dcasa_choferes_cuentas/tests/`: la propuesta (entregado con y sin contacto ligado, en camino, «no estuvo», «se devolvió», sin
viaje, contacto archivado, cambiar el chofer, que abrir la ventana no paga y que no cambia monto ni nacimiento de la deuda,
`test_cuentas`); que las sumas de la cuenta coinciden con los pagos, los filtros de fecha y nombre y el agrupar por chofer sin leer la
ficha (`test_cuentas`); quién ve qué (contabilidad y Gerencia sí; vendedoras, Bodega, Zona, portal y público no), que ligar el contacto
no abre la ficha, los menús, la Guía y el chofer por HTTP y por RPC (`test_permisos`).
