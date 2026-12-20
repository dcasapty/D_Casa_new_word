# Auditoría de la pantalla de la Zona de Ataque (19 dic 2026)

**Qué se revisó.** La pantalla que entró ayer con el PR #174 («Zona: pantalla nueva (rediseño de Hillary)», `d991108c`).
Se comparó con los cuatro bocetos de Hillary: escritorio con las notas 1–8, teléfono, el menú «Resumen» y la «Franja del
pedido» con sus 5 estados. También se comparó con el panel de Conversaciones (`addons/dcasa_conversaciones`), que según el
dueño «funciona muy bien», y con las reglas del servidor que frenan lo que sale. Es **solo una auditoría**: no se tocó
código del producto.

**Cómo se miró.** Se armó una base desechable, `zaudit`, con solo `dcasa_zona_ataque` y `dcasa_choferes` (puerto 8261).
Tiene 7 casos de ensayo creados a mano, con nombres del boceto:

- AUGUSTO CRUZ: cotización y comprobante en Caja *por validar*.
- Erick: la ventana del oficial cierra en menos de 2 h.
- Lissi: ventana abierta.
- ELLIS: ventana cerrada.
- «Rosa Tibia»: comprobante *rechazado* («El monto no cuadra»).
- «Pedro Sin Oficial»: solo QR, libre.
- «Marta Mía»: asignada a Hillary.

Se entró como la usuaria `hillary` (grupo persona de la Zona), con Playwright a 1440 px y a 390 px. **Ninguna cifra de esta
auditoría es del negocio**: son datos de ensayo. Las capturas están en
[capturas/auditoria_zona_19dic/](capturas/auditoria_zona_19dic/).

**Lo que no se pudo ver en local:**

- El WhatsApp de seguimiento (QR) no está conectado en la base de ensayo. Por eso «Enviar» sale deshabilitado con «El
  WhatsApp de seguimiento no está conectado».
- No hay plantillas del oficial cargadas, así que el botón «Plantilla» no aparece.
- No hay ventas pagadas de verdad. Los estados 3a y 4 de la franja se leyeron en el código y en
  `tests/test_franja_pedido.py`, no en pantalla.

> Otro agente está agregando ahora mismo un **«Enlace de pago»** al cierre de venta de la Zona (`models/cierre_api.py`,
> `static/src/pantalla/js/cerrar_venta.js`). Esta auditoría no lo diseña; solo marca dónde se cruza.

Las rutas de esta auditoría son relativas a `addons/dcasa_zona_ataque/`, salvo que digan otro módulo. Las de la pantalla
están en `static/src/pantalla/`.

---

## Lo más grave

1. **Hillary entra y no ve a casi nadie.** Para una persona de la Zona, el filtro de entrada es «Míos»
   (`models/caso_api.py:332`), y queda guardado en el navegador. En la prueba veía 2 de 7 clientes, con «3 esperan
   respuesta» arriba. Si «Míos» tiene 0, ve «Por ahora, todo al día» aunque haya clientes esperando.
2. **Un filtro no se puede quitar.** Tocar el filtro activo no hace nada (`js/store.js:332`). No existe «sin filtro =
   todos», como en Conversaciones. «Todos» quedó escondido en «Más filtros».
3. **«Míos» ni se ve.** La fila corta el quinto botón y esconde la barra de desplazamiento (`scss/pantalla.scss:420` y
   `:1212`). A 1440 px «Míos» queda tapado por «Más filtros». En el teléfono no se ven ni «Calientes» ni «Míos».
4. **«Cotización» solo reenvía la que ya hay.** El botón de la caja manda la cotización abierta del caso y nada más
   (`js/caja_herramientas.js:413-427`). «Cerrar venta» siempre edita la última cotización de la Zona, aunque ya se le
   haya mandado al cliente (`models/cotizacion_api.py:318`). No hay forma de **armar una nueva** ni de **elegir** otra.
5. **La ficha y la caja no son las del boceto.**
   - Hay cinco botones redondos iguales, en vez de «Tomar» y «Cerrar venta» al frente y «⋯» para lo demás.
   - No hay «Datos · Cotizaciones · Historial» ni «Resumen».
   - La caja ocupa cuatro filas; en el teléfono deja unos 130 px de chat.
   - En el teléfono, «Tomar» y «Cerrar venta» están escondidos en «Más».
6. **La Zona está más frenada que Conversaciones.**
   - Lo que escribe a mano una persona en la Zona pasa por la guardia de salida de Juan y por más de diez frenos.
   - Lo que escribe una vendedora en Conversaciones no pasa por la guardia de salida.
   - Sobre los emojis: una persona en la Zona **sí** los conserva hoy. Quien los pierde es un **agente** que escribe por
     las herramientas de Conversaciones (MCP).
   - Detalle en la sección (G).

---

## (A) El boceto de Hillary contra lo que hay

Leyenda: ✅ hecho · 🟡 a medias · ❌ falta o es distinto.

### Escritorio, notas 1–8

| # | Lo que pide Hillary | Lo que hay hoy | Brecha |
|---|---|---|---|
| 1 | **Encabezado: 3 cifras útiles, sin «horas conectada»**: «18 esperan respuesta» (en rojo), «7 ventanas cierran hoy», «$214 cotizado hoy»; la campana y «Pausar la Zona». | ✅ Están las 3 cifras, la campana y el botón rojo (`xml/pantalla.xml:65-79`, `js/encabezado.js`). Las cifras de esfuerzo se pasaron a «Resultados». | 🟡 Las cifras no se pueden tocar; el boceto sugiere que «esperan» lleve a esa lista. 🟡 «esperan respuesta» cambia al escribir en el buscador (bug E4). 🟡 «cotizado hoy» suma cotizaciones que no armó la Zona (bug E5). |
| 2 | **Control segmentado con número grande** (18 ESPERAN · 46 VENTANA · 369 COTIZ. · 116 CALIENTES · 0 MÍOS); el resto en «Más filtros ▾». | 🟡 Son cinco «pastillas» con el número chico al lado (`xml/cola.xml:23-44`), en el orden Esperan, Ventana, Cotiz., Calientes, Míos (`js/formato.js:37`). El quinto botón queda cortado (bug E3). | ❌ No es un segmentado con número grande. ❌ El dueño pide ahora **Míos, Esperan respuesta y Calientes** a la izquierda. ❌ Un filtro no se puede quitar (sección B). |
| 3 | **Columna angosta, tarjeta de 4 líneas**: nombre + temperatura + «contestó hace 1 h» a la derecha; motivo · valor; lo último que dijo (cita gris); la ventana («● Ventana abierta · cierra en 22 h»). | 🟡 La columna mide unos 480 px. La tarjeta tiene esas líneas **y además** «⊘ No por el QR / QR», que a ese ancho cae en una 5.ª línea (`xml/cola.xml:142-153`). «Contestó hace…» va como píldora azul, no a la derecha. La ventana se escribe larga: «Ventana abierta · cierra mañana a las 7:25 a. m. (en 20 h 58 min)». | 🟡 Recortar a 4 líneas, con la ventana corta: «cierra en 21 h», «cierra en 1 h 50 min» en rojo, «cerrada · mandar plantilla». El aviso del QR solo cuando NO se puede. 🟡 «Contestó hace» se calcula mal (bug E17). Un comprobante se ve como «📎 Archivo», no con su nombre: está bien por privacidad, pero hay que explicárselo a Hillary. |
| 4 | **Ficha: «Tomar» y «Cerrar venta» al frente; «Devolver» y «Descartar» en «⋯»**, y un botón 👤 (ficha). Bajo el nombre, la etapa («Contactado») y las etiquetas: «Cotización sin pagar · $80.24 cotizado · Ventana abierta · cierra mañana 8:35 p. m.». | ❌ Hay cinco botones redondos iguales: Tomar, Devolver al asistente, Descartar, Cerrar venta y Mandar al chofer (`xml/detalle.xml:150-188`). Las etiquetas van en una columna aparte, la de la ventana sale cortada y la × de cerrar cae sola en otra fila (captura `escritorio_04_augusto.png`). | ❌ Dejar dos botones grandes (Tomar con contorno, Cerrar venta azul lleno), el 👤 y «⋯» (Devolver al asistente, Descartar, Mandar al chofer). Las etiquetas, en una sola línea bajo el nombre. |
| 5 | **Caja: el botón dice por dónde sale y lo raro va en «+»**. Una fila de chips (⚡ Rápidas · ✨ Sugerir · 📄 Cotización PDF · 🖼 Foto · 🚚 Envío), el texto, y abajo «+» (Adjuntar · Nota interna · Programar) y «Enviar por el oficial ➤». | ❌ Hay cuatro filas antes del texto: «Sugerencias: Suave · Medio · Directo»; «Sale por el QR»; «Respuesta / Nota interna»; «Rápidas · Adjuntar · Foto del catálogo · Cotización PDF · 🚚 Envío». Después vienen el texto y «Enviar · Programar · Sugerir» (`xml/detalle.xml:383-469`, `xml/caja_herramientas.xml:5-57`). | ❌ Juntar todo en una fila de chips y un «+» para Adjuntar, Nota y Programar. ❌ El botón debe decir «Enviar por el oficial» o «Enviar por el QR»; hoy es un rótulo aparte. Los tonos de Sugerir pueden vivir dentro de «Sugerir». |
| 6 | **Barra: Clientes · Resultados · «+ Nuevo cliente»; sin Ráfaga ni Lote mientras estén apagados.** | ✅ Ráfaga y Lote no salen si están apagados. 🟡 Aparece además la pestaña «Entregas» (de `dcasa_choferes`), que no está en el boceto. | Preguntar a Hillary si «Entregas» se queda (sirve para el flujo chofer → bodega). |
| 7 | **Franja del pedido, solo si hay comprobante o pago**: «Pedido S04053 · 💵 Pago: por validar (comprobante mandado a Caja hace 2 min) → 📦 Bodega (se avisa sola al pagar) [Avisar a bodega, apagado] → 🚚 Chofer (sale solo al estar listo) [Mandar al chofer, apagado]». | 🟡 La regla de cuándo sale está bien (`models/franja_pedido.py:70-108`). Pero se ve como una línea de texto plano («Pedido S00001 Pago Por validar en Caja · hace 4 min › Bodega espera el pago»): sin tarjetas, sin íconos, sin el paso Chofer y sin los botones apagados (`xml/franja_pedido.xml`). | Ver «Los 5 estados», más abajo. |
| 8 | **«✨ Resumen ▾» junto al pedido** (se despliega al tocarlo, con «Actualizar»). Y, como en Conversaciones: **palomitas**, **«en vivo»** y la **ficha 👤**. | ❌ No hay «Resumen». ❌ No hay palomitas (enviado, entregado, leído): `js/detalle.js:95-107` solo dice «Por enviar», «No se pudo enviar» o «Sale…». ❌ No hay «● en vivo»: la Zona refresca cada 20 s, no por el bus. ❌ No hay 👤: todo está en «Ver más ▾ (todo sobre este cliente)». Tampoco está «Ver más: Datos · Cotizaciones (S04053 · $80.24 + ITBMS) · Historial». | Conversaciones ya tiene el resumen con IA (`dcasa_conversaciones/models/conversacion_panel_extra.py:298`) y la Zona ya decide si ese resumen es compartido (`models/visibilidad_rpc.py:260`). También tiene las palomitas (`dcasa_conversaciones/static/src/xml/hilo.xml:18-21`). Hay que llevar las dos cosas a la Zona. |
| — | Chat: encabezado «💬 WhatsApp oficial · chat principal · ● en vivo». | 🟡 Si se escribe por el QR, el chat del oficial va arriba y plegado. Su barra fija **tapa** los primeros mensajes; en la captura, «Cliente 7:25 a. m.» queda cortado bajo la barra (`scss/pantalla.scss:941-966`, `position: sticky`). | Bug E11. |

### Versión teléfono

| Lo que pide Hillary | Lo que hay hoy | Brecha |
|---|---|---|
| Lista: las 3 cifras arriba en chips; el segmentado con número grande; tarjetas de 4 líneas; abajo **Lista · Nuevo · Resultados**. | 🟡 Las 3 cifras ocupan dos renglones. Los filtros se desplazan de lado sin barra: «Calientes» y «Míos» no se ven (captura `telefono_01_entrada.png`). Abajo hay **4** botones: Lista, Nuevo, Resultados y Entregas. | Lo mismo que en escritorio (sección B y bug E3). |
| Cliente: ←, el nombre y «Contactado · Caliente»; las etiquetas; **«Tomar» y «Cerrar venta» grandes, y «⋯»** con Devolver y Descartar. | ❌ «Tomar» y «Cerrar venta» **no se ven**: están en la hoja de «Más», junto a la caja (`xml/detalle.xml:147-188`, `scss/pantalla.scss:1247`). La acción principal cuesta dos toques. | Sacarlos arriba, como en el boceto. |
| «Datos · Cotizaciones · Historial» y «Resumen ▾». | ❌ Solo «Ver más ▾ (todo sobre este cliente)». | Lo mismo que la nota 8. |
| La franja **se desliza de lado** (Pago · Bodega · Chofer en tarjetitas). | 🟡 La franja va en 3 renglones de texto. | Ver la franja, más abajo. |
| El chat del oficial en vivo, con palomitas. En la caja: chips **Rápidas · Sugerir · Cotización PDF · Foto · Envío**, «Sale por el WhatsApp oficial», **«+»**, el texto y un **botón redondo ➤**. | ❌ La caja tiene el aviso, «Sugerencias: Suave · Medio · Directo», «Sale por el QR», Respuesta/Nota con los chips cortados, el texto y «Enviar · Programar · Más». El chat queda en **unos 130 px** de 844 (captura `telefono_04_augusto.png`). | Es lo más urgente del teléfono: devolverle el alto al chat. |

### Franja del pedido: los 5 estados

| Estado del boceto | Hoy | Brecha |
|---|---|---|
| **1. Sin compra** (solo preguntó o tiene cotización): no hay franja y la cotización se ve en «Ver más». | ✅ `za_franja_pedido` devuelve `None` (`models/franja_pedido.py:73-76`). | 🟡 La cotización se ve dentro de «Ver más ▾», no en «Ver más: Cotizaciones (S04053 · $80.24 + ITBMS)». |
| **2. Mandó comprobante**: «S04053 · 💵 Por validar (en Caja hace 2 min) → 📦 Bodega (espera el pago) → 🚚 Chofer (espera el pago)», con los dos últimos en gris. | 🟡 Sale «Pago Por validar en Caja · hace 4 min › Bodega espera el pago». **Falta el paso Chofer**: solo se pinta si `za_chofer_estado` ya tiene la venta en su lista (`js/franja_pedido.js:24-31,51-54`). | Pintar siempre los 3 pasos, con Chofer «espera el pago» en gris. |
| **3a. Caja lo validó** (o pagó en la web): «✓ Pagado (Caja · 9:05 a. m.) → ✓ Bodega avisada (automático) [Avisar otra vez] → Chofer (listo para salir) [Mandar al chofer]». | 🟡 Pago y Bodega sí salen, con «Avisar otra vez». **«Mandar al chofer» no está en la franja**: es un botón redondo aparte en la cabeza de la ficha (`dcasa_choferes/static/src/zona/js/mandar_chofer.js:95-102`), y se ve siempre, aunque no haya nada pagado. El pago dice «hace 3 h», no «9:05 a. m.». | Poner «Mandar al chofer» dentro del paso Chofer, solo cuando está listo. Mostrar la hora del pago como hora. |
| **3b. Caja lo rechazó**: «✕ Rechazado ("El monto no cuadra") → Bodega (espera el pago) → Chofer (espera el pago)». | ✅ Sale «Pago Rechazado El monto no cuadra · hace 2 min › Bodega espera el pago», sin Chofer. | Faltan el paso Chofer y el aspecto del boceto. Falta decir qué hacer: «pídele otro comprobante», o el atajo para mandarle otra vez cómo pagar. |
| **4. En camino / entregado**: «✓ Pagado → ✓ Salió de bodega → 🚚 En camino · Carlos [avisar al cliente "sale hoy"]». | ❌ El paso Chofer dice «En camino» **sin el nombre** del chofer y sin el atajo «avisar al cliente "sale hoy"». La herramienta `avisar_que_sale_hoy` existe en el MCP, pero no hay botón en la Zona. | Mostrar el nombre del chofer (sale de `za_chofer_estado`) y un botón «Avisarle que sale hoy». |
| Siempre: «el pago lo confirma Caja o la pasarela; la Zona nunca lo declara». | ✅ Así está en el servidor. | — |

**Además:** la franja se carga **una sola vez**, al abrir la ficha. Si Caja valida o rechaza mientras Hillary la tiene
abierta, la franja no cambia (bug E7).

---

## (B) Los filtros: Zona contra Conversaciones

### Cómo funciona cada uno

| | Conversaciones | Zona |
|---|---|---|
| **Modelo** | Varios filtros **independientes** a la vez: tres botones que se prenden y se apagan (Mías, Esperan respuesta, Con oportunidad) y tres listas en «Más filtros» (canal, estado, etiqueta). Ver `FILTROS_VACIOS` en `dcasa_conversaciones/static/src/js/almacen.js:76-84`. | **Uno solo** a la vez, de entre 13 (`FILTROS` en `js/formato.js:18-32`): 5 a la vista y 8 en «Más filtros». |
| **Tocar el activo** | Lo **apaga** (`dcasa_conversaciones/static/src/xml/lista.xml:57-66`). | **No hace nada**: `elegirFiltro` sale si `clave === this.filtro` (`js/store.js:330-338`). Para salir hay que abrir «Más filtros» y tocar «Todos». |
| **Sin ningún filtro** | Se ven **todas** (dominio vacío, `dcasa_conversaciones/models/conversacion_panel.py:163-182`). | No existe «sin filtro»: el servidor pone uno. Persona de la Zona → **«mios»**; Gerencia → «todos» (`models/caso_api.py:329-332`). |
| **Combinación** | Y lógico: cada filtro prendido agrega una condición. | No combina filtros. Solo el buscador se combina (Y) con el filtro (`models/caso_api.py:337-367`). |
| **Conteos** | Ninguno en los botones. Arriba de la lista, «N conversaciones · Quitar filtros» cuando hay alguno (`lista.xml:99-102`). | Un número en **cada** botón, contado sobre todos los casos abiertos (o sobre lo encontrado, si hay búsqueda), **sin** tener en cuenta el filtro activo (`models/caso_api.py:348-365`). No hay «Quitar filtros». |
| **Qué es «Míos» / «Mías»** | La conversación está asignada a mí (`asignada_a`, `conversacion_panel.py:175-176`). | El caso es mío (`persona_id`) **o** tengo su candado de turno vigente (`models/caso_api.py:349-350`). |
| **Qué es «Esperan respuesta»** | El cliente escribió último, la atiende una persona y es **mía o de nadie**; Gerencia ve todas (`conversacion_panel.py:86-97`). | «Respondieron» (rótulo corto «Esperan»): todos los casos abiertos donde el cliente contestó, **de quien sean** (`models/caso_api.py:354`, `models/caso.py:408-443`). |
| **Lista vacía** | «No hay conversaciones con esos filtros» y **«Quitar filtros»** (`lista.xml:117-121`). | Un texto distinto por filtro y «Ver todos» (`xml/cola.xml:76-84`, `js/cola.js:157-182`). |
| **Recordar el filtro** | No: al recargar vuelve a mostrar todas. | Sí, en el `localStorage` del **navegador**, no del usuario (`dcasa.za.filtro`: `js/store.js:171,336`; `js/almacenamiento.js`). En una computadora compartida, el filtro de una persona le queda puesto a la otra. |
| **Orden** | Las más recientes primero. | «Acaban de contestar» arriba y el resto por puntuación (lo da el servidor). |

### Lo que hay que arreglar, en orden de daño

1. **Un filtro no se puede quitar**, así que Hillary queda encerrada en uno. Tiene que funcionar como en Conversaciones:
   tocar el activo lo apaga.
2. **La persona entra en «Míos»** y ve solo una parte. Con varios filtros a la vez y «ninguno = todos», la entrada
   debería ser **ninguno**: todos los clientes, con los que contestaron arriba (ese ya es el orden del servidor).
3. **«Todos» está escondido** en «Más filtros» y el quinto botón sale cortado: no hay salida a la vista.
4. **No se pueden combinar.** «Míos + Esperan», que es lo primero que mira Hillary, no se puede pedir.
5. **«Esperan» no significa lo mismo** que en Conversaciones, donde es «mías o de nadie». Con filtros combinables se
   resuelve sin tener que decidir: «Esperan» son todos, y «Míos + Esperan» son los míos.
6. **Los números no siguen a la selección.** Con «Míos» prendido, «Esperan 3» cuenta también los de otras personas. Con
   filtros combinables, cada número debe decir **cuántos quedarían** si se prende ese botón además de los que ya están.
7. **El filtro se recuerda por navegador**, no por persona. Hay dos salidas: no recordarlo (como Conversaciones) o
   guardarlo con el id del usuario en la clave.
8. **El orden de los botones.** El dueño pide a la izquierda **Míos · Esperan respuesta · Calientes**; Hillary dibujó
   Esperan · Ventana · Cotiz. · Calientes · Míos. Propuesta: **Míos · Esperan · Calientes · Ventana · Cotiz.** y «Más
   filtros». Hay que confirmarlo con Hillary: es su pantalla.

### Algoritmo propuesto

**Servidor (`za_cola`):**

- `za_cola(filtros=None, …)` acepta una **lista** de claves y las combina con Y lógico.
- Sigue aceptando `filtro` (un texto) para las herramientas del MCP y la ráfaga (`models/herramientas_za.py:229-244`,
  `models/rafaga.py:103-110`), que siempre lo mandan.
- `filtros=[]`, o sin el parámetro, es **todos**, también para la persona. Hay que quitar el `'mios'` por defecto de
  `models/caso_api.py:332`. El MCP no cambia, porque siempre manda su filtro.
- Una clave desconocida sigue siendo error.

**Conteos:**

- Para cada clave *k*: cuántos casos cumplen los filtros prendidos **y además** *k*. Es la misma pasada de hoy
  (`abiertos.filtered`), hecha sobre el conjunto ya filtrado.
- La cifra del encabezado («esperan respuesta») se cuenta **aparte**, sin búsqueda ni filtros. Eso arregla E4.

**Los filtros especiales:**

- «Todos» deja de ser un botón: equivale a no tener ninguno prendido, más «Quitar filtros».
- «Por escribir» y «Ya les escribimos» se quedan en «Más filtros», como el resto.

**Pantalla:**

- `store.filtros` pasa a ser un conjunto; `alternarFiltro(clave)` prende o apaga y recarga la cola.
- Con algún filtro prendido, arriba de la lista: «N clientes · Quitar filtros». La lista vacía también ofrece «Quitar
  filtros».
- Recordarlo con la clave `filtros.<usuario_id>` en `localStorage`, o no recordarlo (decidir con Hillary).
- El segmentado: número grande encima y rótulo chico debajo, en una rejilla de 5 columnas que **siempre** cabe, sin
  desplazamiento de lado. En el teléfono también cabe: 5 × 70 px entran en 390 px.

**Pruebas a poner al día:** `tests/test_pantalla_navegador.py`, `tests/test_pantalla_funciones_navegador.py`,
`tests/test_primeros_hoy_navegador.py`, `tests/test_api.py` y `tests/test_cola_ya_escritos.py`. También el ayudante
`filtro(clave)` de `tests/test_pantalla_comun.py:84-88`.

---

## (C) Herramientas de la caja: Conversaciones contra Zona

| Herramienta | Conversaciones | Zona | Estado |
|---|---|---|---|
| Respuesta / Nota interna | ✅ | ✅ (`xml/caja_herramientas.xml:7-17`) | ✅ Ocupa una fila entera; el boceto la quiere dentro de «+». |
| Mencionar con «@» en la nota | ✅ | ✅ (`za_nota`) | ✅ |
| Citar un mensaje | ✅ | ✅ (por el QR y por el oficial) | ✅ |
| Adjuntar (botón, arrastrar o pegar) | ✅ | ✅ (`za_subir_adjunto`) | ✅ |
| Foto del catálogo | ✅ en un diálogo | ✅ en un panel al lado | ✅ |
| **Mandar una cotización** | ✅ Deja **elegir entre las cotizaciones abiertas del cliente**, cambiar el texto del mensaje, **«Crear otra»** (borrador con productos del catálogo) y «Abrir en Odoo» (`dcasa_conversaciones/static/src/js/cotizacion.js`, `xml/cotizacion.xml:24-120`). | ❌ **Manda solo la abierta del caso**: no deja elegir, no deja cambiar el texto ni ver qué se manda (`js/caja_herramientas.js:413-427`). Si no hay ninguna, sale apagado con «ármala en Cerrar venta». El servidor ya acepta `orden_id` y `texto` (`models/cierre_api.py:219-224`). | ❌ **No sirve para lo que pide el dueño.** |
| Armar una cotización nueva | ✅ «Crear otra» | ❌ «Cerrar venta» siempre edita la **última** cotización de la Zona, sea borrador o ya enviada (`js/cerrar_venta.js:127-129`; servidor, `models/cotizacion_api.py:315-319`). Agregar un producto **cambia la cotización que el cliente ya tiene** y obliga a «Volver a mandar». No hay «Nueva cotización». | ❌ |
| Respuestas rápidas: usar («/» o botón) | ✅ | ✅ Son las mismas (`za_texto_rapida`). | ✅ |
| Respuestas rápidas: **guardar** lo escrito | Se crean en el menú de Conversaciones, solo Gerencia de ventas. | 🟡 «Guardar lo escrito como respuesta rápida» aparece **solo para Gerencia de ventas** (`models/caja_api.py:180,204-216`). Hillary no puede guardar. | 🟡 Lo decide el dueño (ver D4). |
| Sugerir con IA | ✅ Da un borrador. | ✅ Con tonos Suave · Medio · Directo. | ✅ La fila de tonos ocupa alto. |
| Programar | ✅ Con atajos «En 1 hora» y «Mañana 8:00 a. m.» (`xml/caja.xml:108-109`). | 🟡 Fecha y hora, más «Apertura del horario». **No** se programa por el oficial: ahí sale enseguida, mientras la ventana esté abierta. | 🟡 Faltan los atajos. |
| Plantilla del oficial (ventana cerrada) | Vive en otra parte. | ✅ «Plantilla», solo si el servidor la ofrece (`plantilla_oficial`). | ✅ No se pudo ver en local: no hay plantillas cargadas. |
| 🚚 Envío (calculadora) | ❌ | ✅ | ✅ Es un extra de la Zona. |
| **Emojis** | Los escribe la vendedora en el texto: no hay selector, y el servidor no los quita (sección G). | Se escriben en el texto, sin selector. La guardia **los conserva** (sección G). | 🟡 Ninguno de los dos tiene selector de emojis. Agregar uno en la Zona sería ir **mejor** que Conversaciones. |
| Palomitas (enviado, entregado, leído) | ✅ (`dcasa_conversaciones/static/src/xml/hilo.xml:18-21`) | ❌ | ❌ |
| «Reintentar» lo que no salió | ✅ (`hilo.xml:99`, `reintentar_envios_panel`) | ❌ Solo dice «No se pudo enviar» (`js/detalle.js:95-107`). | ❌ |
| Resumen con IA y «Actualizar» | ✅ (`hilo.xml:157-176`, `resumir_conversacion`) | ❌ | ❌ Es la nota 8 del boceto. |
| Ficha del cliente (👤) | ✅ Un panel (`ficha.js`). | 🟡 «Ver más ▾» | 🟡 |
| En vivo (bus) | ✅ | 🟡 Refresca cada 20 s. | 🟡 |
| Tomar / Devolver al asistente | ✅ | ✅ | ✅ Lo que cambia es el orden de los botones. |
| Por dónde sale el mensaje | Cada chat es de un canal. | 🟡 Lo decide el servidor (`models/caso.py:604-620`) y se dice en un rótulo aparte («Sale por el QR»). | 🟡 Debe decirlo el botón: «Enviar por el oficial» o «Enviar por el QR». |

---

## (D) Los peores casos, paso a paso

### D1. Un caso urgente: el cliente acaba de contestar, listo para pagar

**Hoy:**

1. Llega el aviso (notificación y sonido) y Hillary vuelve a la pantalla.
2. Si su filtro guardado es «Míos» y el cliente no es suyo, **no aparece**.
3. Abre «Más filtros», toca «Todos» y lo encuentra arriba.
4. Lo abre y toca «Tomar». En el teléfono son dos toques: «Más» y luego «Tomar».
5. Escribe.

**Dónde se rompe:** el filtro la encierra (sección B); «Míos» no se ve (E3); «Tomar» está escondido en el teléfono (E13);
en el teléfono la caja deja poco chat.

**Arreglo:**

- Filtros combinables, con «ninguno = todos» (P0-1).
- «Esperan» siempre a la vista, con su número.
- Tocar el aviso abre directo la ficha del cliente.
- «Tomar» grande y arriba (P0-3).

### D2. Una cotización nueva desde cero: el cliente ya tiene la S04053 y ahora quiere otra cosa

**Hoy:**

1. Abre «Cerrar venta» y busca el producto.
2. «Agregar» **lo suma a la S04053**, que el cliente ya tiene.
3. Para no mezclar, habría que quitar las líneas viejas una por una.
4. Luego, «Volver a mandar la cotización».

No hay manera de dejar la S04053 como está y armar aparte otra (S04060). Desde la caja, «Cotización PDF» manda la que
haya, sin preguntar.

**Dónde se rompe:**

- `models/cotizacion_api.py:315-319`: sin `orden_id`, toma la última editable.
- `js/cerrar_venta.js:127-129`: «mia» es siempre la última.
- `js/caja_herramientas.js:413-427`: manda sin preguntar.

**Arreglo (P0-4):**

- **En el servidor:** `za_cotizar(..., nueva=True)` crea siempre otra cotización, con las mismas reglas (turno, tope de
  descuento, vigencia).
- **En «Cerrar venta»:** arriba, «Cotización: [S04053 ▾] · + Nueva».
- **En la caja:** el chip «Cotización PDF» abre un selector como el de Conversaciones, con:
  - la lista de cotizaciones abiertas del cliente (de la Zona y de la vendedora), con número, total con ITBMS y estado;
  - el texto del mensaje, que se puede cambiar;
  - «Mandar», que usa `za_enviar_cotizacion(caso, orden_id, texto)` (ya existe);
  - «+ Armar una nueva», que abre «Cerrar venta» en una cotización nueva.
- **Coordinación:** se cruza con el «Enlace de pago» que está haciendo otro agente en los mismos archivos.

### D3. Mandar rápido la foto de un producto

**Hoy:** chip «Foto del catálogo» → se abre un panel al lado → buscar → «Mandar». Funciona bien en escritorio. En el
teléfono, el chip queda cortado al final de la fila («Foto» se ve a medias) y el panel tapa el chat.

**Arreglo (P1):**

- En la fila de chips del boceto, «Foto» va cuarto y se ve entero.
- Que se pueda buscar por código o por nombre.
- «Mandar» sin confirmación extra: ya pasa por la guardia de salida.

### D4. Guardar una respuesta rápida (lo que el dueño llama «plantilla»)

**Hoy:**

1. Hillary escribe el texto y abre «Rápidas».
2. **No** ve «Guardar lo escrito…»: es solo para Gerencia de ventas (`models/caja_api.py:204-216`).
3. Tiene que pedírselo a Gerencia.

**Arreglo (P1, espera el «sí» del dueño):** una de dos.

- (a) La persona de la Zona guarda rápidas **suyas**, que ve solo ella o que salen marcadas «de Hillary».
- (b) Su «Guardar» queda como propuesta, y Gerencia la aprueba.

Ojo: esto no es una plantilla del WhatsApp oficial; esas las aprueba Meta.

### D5. Cambiar entre el WhatsApp oficial y el QR

**Hoy:** no se elige; lo decide el servidor (`models/caso.py:604-620`). Va por el oficial **solo** si se cumplen las tres
condiciones:

- el cliente escribió ahí después del pase,
- hace menos de 24 h,
- y no contestó después por el QR.

Si no, va por el QR.

En la prueba, con el QR desconectado, a Erick **no se le podía escribir por ningún lado**, aunque tenía la ventana del
oficial abierta (22 h). El aviso decía «no se puede escribir por el QR» y no ofrecía el oficial, porque Erick no había
vuelto a escribir por el oficial después del pase.

**Arreglo:**

- **Mínimo, P0:**
  - El botón dice por dónde sale: «Enviar por el oficial» o «Enviar por el QR».
  - Si no se puede por ninguno, dice qué hacer: «El QR está caído: avisa a Gerencia», o «Ventana cerrada: manda una
    plantilla».
- **Después, P1, con «sí» del dueño:** un selector «Oficial | QR» cuando las dos vías se pueden, y que el oficial se pueda
  usar mientras su ventana esté abierta aunque el cliente no haya vuelto a escribir por ahí (G6). La regla del 17 dic
  dice que lo que contesta un cliente de la Zona se queda en la Zona.

### D6. Validar un pago y seguir sus estados

**Hoy:**

1. El cliente manda la foto del pago.
2. Hillary toca «Mandar a Caja» debajo de la foto y elige el pedido y cómo pagó.
3. La franja pasa a «Por validar».
4. Caja valida o rechaza en su pantalla.

**Dónde se rompe:**

- **La franja no se entera** hasta cerrar y volver a abrir la ficha (E7).
- Si hay más de 100 comprobantes en el sistema, los de casos viejos dejan de verse y vuelve a salir «Mandar a Caja» (E6).
- Si se rechaza, dice el motivo pero no qué hacer.

**Arreglo:**

- **P0:**
  - La franja se recarga con el reloj de 20 s, o cuando cambia el comprobante.
  - Los comprobantes se piden **del caso**, no de todo el sistema (`za_comprobantes` con `caso_id`).
- **P1:** en «Rechazado», botones «Pedir otro comprobante» (una rápida) y «Mandar cómo pagar».

La Zona sigue sin validar pagos: esa regla no cambia.

### D7. Mercancía devuelta: del chofer a bodega, o de bodega otra vez al chofer

**Hoy:**

- El chofer marca «Se devolvió» en su app.
- `dcasa_choferes` avisa a Bodega y a Gerencia, con una nota y una tarea en la salida
  (`dcasa_choferes/models/entrega.py:560-596`).
- «Recibido en bodega», «Mandar de nuevo», «Liberar» y «Reprogramar» viven en **Envíos › Entregas de los choferes**
  (`dcasa_choferes/models/tablero.py:323-334`, `dcasa_choferes/models/reprogramar.py:230,293`).
- En la Zona, la franja dice «En camino» y nada más: no muestra «Se devolvió» ni deja hacer nada.
- «Mandar al chofer» está en la cabeza de la ficha aunque no haya nada pagado.

**Arreglo (P1):**

- El paso Chofer de la franja lee el estado de la entrega, incluido «Se devolvió · nota del chofer».
- Para Gerencia, ofrece «Mandar de nuevo» y «Reprogramar», llamando a lo que ya existe en `dcasa_choferes`.
- Para la persona, al menos lo dice y deja abrir la entrega.

Ojo con los textos: el «Devolver» del «⋯» del boceto es **devolver el caso al asistente**, no la mercancía.

### D8. Tomar o devolver un caso

**Hoy:** en escritorio, «Tomar» y «Devolver al asistente» son botones redondos iguales a los demás. En el teléfono, los
dos están en «Más». Al devolver se pide una nota opcional y una confirmación: eso está bien.

**Arreglo (P0-3):** «Tomar» grande; «Devolver al asistente» y «Descartar» dentro de «⋯».

### D9. Ventana cerrada: mandar una plantilla

**Hoy:** el botón «Plantilla» sale solo si el servidor lo ofrece (`js/detalle.js:390-393`). Para eso hacen falta:

- un chat por el oficial,
- que el cliente haya escrito alguna vez,
- que hayan pasado más de 24 h,
- el piloto encendido y al menos una plantilla aprobada.

En el teléfono, el botón está dentro de «Más». La tarjeta de la lista dice «Ventana cerrada desde hace 16 h», no «mandar
plantilla».

**Arreglo (P1):**

- En la tarjeta: «Ventana cerrada · mandar plantilla», como en el boceto, cuando el servidor la ofrece.
- En la ficha: la plantilla como un chip más de la caja cuando la ventana está cerrada y el QR no se puede.

---

## (E) Bugs encontrados

| # | Qué pasa | Dónde | Cómo se reproduce |
|---|---|---|---|
| E1 | Tocar el filtro activo no lo quita. | `js/store.js:330-334` | Tocar otra vez el filtro activo: sigue igual. Medido en la prueba: después de tocar otra vez «Míos», el activo seguía siendo «Míos». |
| E2 | La persona entra en «Míos»; si tiene 0, ve «todo al día» aunque haya clientes esperando. | `models/caso_api.py:329-332`; `js/store.js:171` | Entrar como persona de la Zona. En la prueba: 2 de 7 visibles, con «3 esperan respuesta» arriba. |
| E3 | El 5.º filtro sale cortado o no se ve, y no hay barra de desplazamiento. | `scss/pantalla.scss:420` (`overflow-x: auto; scrollbar-width: none`) y `:1212` | A 1440 px, «Míos» queda tapado por «Más filtros». A 390 px no se ven «Calientes» ni «Míos». |
| E4 | La cifra «N esperan respuesta» del encabezado cambia al buscar: cuenta solo dentro de lo encontrado. | `js/encabezado.js` (`esperan`) y `models/caso_api.py:337-365` | Escribir un nombre en el buscador: la cifra roja baja. |
| E5 | «cotizado hoy» suma cualquier cotización (`sale.order`) creada hoy y ligada a un caso, también las que armó una vendedora o Juan. El comentario dice «de los casos que el usuario ve», pero lee todo con `sudo`. | `models/caso_api_rediseno.py:63-76` | Con cotizaciones de una vendedora ligadas a casos, sale «$375.00 cotizado hoy». Hay que filtrar por `dcasa_za_armada`. |
| E6 | Los comprobantes de un caso se sacan de **los últimos 100 de todo el sistema** y se filtran en el navegador. | `js/detalle.js:547`; `models/cierre_api.py:583-591` (ordenados por `id desc`) | Con más de 100 comprobantes, abrir un caso viejo: no sale su estado bajo la foto y reaparece «Mandar a Caja». |
| E7 | La franja no se pone al día mientras la ficha está abierta. | `js/franja_pedido.js:40-58` (carga solo al montarse); `xml/detalle.xml:197` (se recrea solo si cambia la cantidad de comprobantes) | Abrir AUGUSTO (por validar) y validar el pago en Caja: la franja sigue «Por validar» hasta reabrir la ficha. |
| E8 | El paso Chofer no sale hasta que la venta está en la lista de choferes; no dice el nombre del chofer; «Mandar al chofer» está fuera de la franja y se ve siempre. | `js/franja_pedido.js:24-31,51-54`; `dcasa_choferes/static/src/zona/js/mandar_chofer.js:95-102` | AUGUSTO (por validar): la franja sale sin Chofer y «Mandar al chofer» está en la cabeza de la ficha. |
| E9 | «Cerrar venta» edita la cotización ya mandada; no se puede armar otra. | `js/cerrar_venta.js:127-129`; `models/cotizacion_api.py:315-319` | AUGUSTO tiene la S00001 «Enviada»: agregar un producto lo suma a la S00001. |
| E10 | «Cotización PDF» no deja elegir la cotización ni cambiar el texto. | `js/caja_herramientas.js:413-427` | Con un cliente que tiene dos cotizaciones abiertas, siempre sale la del caso. |
| E11 | La barra fija del chat del oficial tapa los primeros mensajes. | `scss/pantalla.scss:941-966` (`position: sticky`) | Abrir AUGUSTO a 1440 px: «Cliente 7:25 a. m.» queda debajo de la barra. |
| E12 | La cabeza de la ficha está desordenada: las etiquetas van en columna, la de la ventana sale cortada y la × queda sola en otra fila. | `xml/detalle.xml:131-193`; `scss/pantalla.scss:760` | Captura `escritorio_04_augusto.png`. |
| E13 | En el teléfono, «Tomar» y «Cerrar venta» están escondidos en «Más». | `xml/detalle.xml:147-188`; `scss/pantalla.scss:1247-1248` | A 390 px, abrir AUGUSTO. |
| E14 | En el teléfono, la caja se come el alto y el chat queda en unos 130 px. | `xml/detalle.xml:383-469`; `xml/caja_herramientas.xml:5-57` | Captura `telefono_04_augusto.png`. |
| E15 | Con el QR caído, si el cliente no volvió a escribir por el oficial, no se le puede escribir por ningún lado, y la pantalla no dice qué hacer. | `models/caso.py:604-620`; `js/detalle.js:304-308,429-439` | Erick, en la base de ensayo: ventana del oficial abierta y QR desconectado. |
| E16 | Los mensajes de la Zona no tienen palomitas ni «Reintentar». | `js/detalle.js:95-107` | Un mensaje fallido solo dice «No se pudo enviar». |
| E17 | «Contestó hace X» se calcula mal. Usa la última interacción, que es la más reciente de tres horas: la última actividad del chat del QR (que incluye **nuestros** mensajes), el último mensaje del cliente por el oficial y **la hora del pase a la Zona**. Un caso recién pasado dice «Contestó hace un momento» aunque el cliente escribió hace horas. | `models/caso.py:396-403`; `js/cola.js:31-38` | En la prueba, Erick había contestado hace 200 min y salía «Contestó hace 2 min»: era la hora en que se abrió el caso. Hay que usar el último mensaje **del cliente**, por el QR o por el oficial. |
| E18 | A 480 px las tarjetas ocupan 5 líneas: la línea de la ventana y «No por el QR» se parte en dos. | `xml/cola.xml:142-153` | Captura `escritorio_04_augusto.png` (la lista de la izquierda). |

---

## (G) Reglas y frenos: lo que frena a la Zona y no a Conversaciones

El dueño pide que la Zona esté «a la misma altura o mejor que Conversaciones» y que sea «una herramienta y no humo». Esta
sección lista cada freno del servidor que se le aplica a lo que sale **desde la Zona** y no a lo que manda una
**vendedora desde Conversaciones**. Separa tres caminos de salida:

- **Hillary**, desde la pantalla de la Zona.
- **Un agente de IA**, por las herramientas del MCP de la Zona (Stacy, Grok).
- **Una vendedora**, desde el panel de Conversaciones.

### Los emojis, primero (lo que preguntó el dueño)

| Quién escribe y por dónde | ¿Pasa por la guardia de Juan? | ¿Se le quitan los emojis? | Dónde |
|---|---|---|---|
| **Vendedora en Conversaciones** (`enviar_respuesta`) | **No**: el panel manda sin revisar. | **No.** | `dcasa_conversaciones/models/conversacion_panel.py:354+`: no llama a `revisar_texto`. |
| **Hillary en la Zona** (`za_enviar` y lo demás) | **Sí**, siempre, con la llave `zona`. | **No.** Con la llave `zona` la guardia los conserva: `emojisOk: p.zona !== null`. El «visto» (✓ ✔ ✅ ☑) se quita igual. Así lo pidió la dueña el 2026-12-10 (`docs/ZONA_DE_ATAQUE.md:376`). | `juan/src/odoo-panel-revisar.ts:153`; `juan/src/dcasa/salvaguardas.ts:1046-1050`; Odoo arma la llave en `models/conversacion.py:714-727` (`_za_pedir_a_la_guardia`) y en `models/conversacion.py:289-300` (`_za_llave_zona`). |
| **Agente de la Zona por el MCP** (Stacy, Grok, con `herramientas_za*`) | **Sí**, con la llave `zona` y como autor «agente». | **No.** | `models/mcp_za.py:307-315` |
| **Agente por las herramientas de Conversaciones** (`responder_conversacion`, `escribir_al_cliente`) | **Sí**, pero **sin** la llave `zona`. | **Sí, se quitan todos.** | `dcasa_conversaciones/models/brian_conversaciones.py:405-420`: llama a `revisar(texto, conv.canal)` sin `zona`, así que rige la voz de Juan, sin emojis. |
| **«Sugerir» (la varita) y los borradores del lote** | Los escribe la IA. | **Sí:** el Worker pide «Cero emojis». | `juan/src/odoo-panel-sugerir.ts:165`; ver también `docs/ZONA_DE_ATAQUE.md:537-538`. |

**Conclusión:**

- Una **persona** que escribe en la Zona **no** pierde los emojis hoy (en código).
- El mensaje a Steven Saez se mandó desde esta sesión con la herramienta de **Conversaciones** del MCP. Ese camino quita
  los emojis por regla de marca, no por Meta (Meta no los prohíbe). Eso explica lo que vio el dueño.
- **Recomendación:** que la herramienta de Conversaciones conserve los emojis cuando el texto lo escribe una persona o un
  agente a pedido de una persona. Eso se hace pasándole `emojisOk` desde Odoo; no hace falta la llave `zona`, que trae
  las reglas estrictas de la Zona. Y que «Sugerir» de la Zona deje emojis con moderación, si el dueño lo aprueba.
- En ninguna de las dos pantallas hay selector de emojis. En la Zona se puede poner uno (P1), para estar **mejor** que
  Conversaciones.

### Todos los frenos

**Leyenda de la recomendación:**

- **Alinear**: que la Zona funcione como Conversaciones.
- **Mantener**: dejarlo como está, con su motivo.
- **Solo IA**: que aplique solo a los agentes de IA, no a una persona.

| # | Freno | Hillary (Zona) | Agente (MCP de la Zona) | Vendedora (Conversaciones) | Dónde vive | Por qué existe | Recomendación |
|---|---|---|---|---|---|---|---|
| G1 | **Guardia de salida de Juan**: quita precios sin «+ ITBMS», cifras que no estén en la cotización o el catálogo, promesas de entrega o de apartado sin respaldo, «remate», competidores, enlaces de otros dominios, «quedan pocas» sin inventario; corrige el voseo. **Si no se puede revisar, no sale nada.** | Sí | Sí | **No** | `models/conversacion.py:742-781` (`_za_revisar_texto`); `juan/src/dcasa/salvaguardas.ts` (`analizar`, `detectarPromesas` :458, `detectarExistenciasSinRespaldo` :333…) | Reglas de marca y de dinero: no inventar cifras (`docs/ZONA_DE_ATAQUE.md`, «Frenos que reusa»). | **Solo IA en lo grave; aviso para la persona.** A una persona, que la guardia le **avise** antes de enviar («este precio no lleva + ITBMS»), en vez de quitarle oraciones después. Y que, si el Worker se cae, el texto de una persona **salga igual**, como en Conversaciones. Con un agente se mantiene todo, incluido no enviar si no se puede revisar. Necesita el «sí» del dueño: hoy la regla es igual para todos. |
| G2 | Si el Worker de Juan no contesta, **no sale nada** (falla cerrado). | Sí | Sí | No | `models/conversacion.py:759-770` | Que un agente no mande sin revisión. | **Solo IA** (ver G1). Hoy, si se cae el Worker, Hillary no puede escribir nada y una vendedora sí. |
| G3 | **Candado de turno**: si otra persona tiene el caso, «Lo atiende X hasta las 10:15». | Sí | Sí (y una persona siempre le gana el turno a un agente) | Parecido: confirmar para tomar (`_exigir_confirmacion_para_tomar`). | `models/caso_api.py:169-199` | Que dos personas no le escriban a la vez al mismo cliente. | **Mantener.** Pero en la pantalla, «Tomar» debe estar a la vista (P0-3). |
| G4 | **Tope de insistencia**: el primer mensaje y 2 seguimientos sin respuesta; espera de 48 h y 72 h entre uno y otro. | **No**, mientras esté encendido «escribir sin esperas» (así viene de fábrica). | Sí | No | `models/caso_api.py:671-694`; `models/ajustes.py:175-195` | Que un agente no entre en bucle ni quede como spam (2026-12-11). | **Mantener solo para la IA**: ya es así. Revisar que «escribir sin esperas» siga encendido en producción. |
| G5 | **El primer mensaje por el QR**: un solo intento por cliente en 30 días, tope de personas nuevas por día, minutos entre uno y otro, horario. | Sí, en el primer mensaje (`primeros_hoy`). | Sí | Una vendedora responde chats que ya existen y no escribe primero por el QR del seguimiento. | `dcasa_conversaciones/models/seguimiento_qr.py:399+` (`_dcasa_iniciar_en_qr`); `docs/ZONA_DE_ATAQUE.md:368-372` | Cuidar el número del QR para que WhatsApp no lo bloquee. | **Mantener** (protege el número). Que la pantalla diga claro cuándo se va a poder. |
| G6 | **Qué canal se usa**: la Zona escribe por el oficial solo si el cliente escribió ahí después del pase, con la ventana abierta y sin haber contestado después por el QR. Si no, por el QR. No hay forma de elegir. | Sí | Sí | La vendedora escribe en el chat que tiene abierto, sea oficial o QR. | `models/caso.py:604-620` | Que lo que contesta un cliente de la Zona se quede en la Zona (decisión del 2026-12-17). | **Alinear en parte:** un selector «Oficial | QR» cuando las dos vías se pueden, y permitir el oficial con su ventana abierta aunque el cliente no haya vuelto a escribir por ahí. Necesita «sí» del dueño. Mínimo: que el botón diga por dónde sale (P0-5). |
| G7 | **El chat del oficial queda en solo lectura** para la vendedora mientras el cliente está en la Zona. La persona y el agente no escriben desde Conversaciones en un chat de la Zona. | — | — | Bloqueada en esos chats. | `models/conversacion.py:794-815` (`_za_exigir_via_de_la_zona`) | Que no se pisen la vendedora y la Zona. | **Mantener**, a condición de que la Zona tenga **todas** las herramientas que pierde la vendedora (sección C). |
| G8 | Freno «el cliente volvió por el oficial»: por el QR no se le escribe. | Sí | Sí | No | `models/caso.py:654-658` | Lo mismo que G6. | **Mantener**, pero ofreciendo el oficial en el mismo botón (va junto con G6). |
| G9 | **«Ya compró»**: si el cliente ya es cliente, la Zona no le hace seguimiento. | Sí | Sí | No | `models/caso_api.py:537-543` | Que una venta de otro no cuente como mérito de la Zona. | **Mantener para el seguimiento**, pero dejar **contestar** si el cliente escribe (hoy también se frena). Para revisar con el dueño. |
| G10 | **Botón rojo** (pausa) y **«No contactar»**. | Sí | Sí | «No contactar», sí; la pausa es solo de la Zona. | `models/caso.py:635-663` | Seguridad del número y respeto a quien pidió que no le escribamos. | **Mantener.** |
| G11 | **Cotización**: solo se reenvía la abierta, y «Cerrar venta» edita la última. | Sí | El MCP sí puede elegir: `orden_id`, `recotizar_a_precios_de_hoy`. | Elige entre las abiertas y crea otra. | Sección C, E9 y E10 | No es un freno decidido: es un hueco. | **Alinear (P0-4).** |
| G12 | **Precios que puede decir**: solo los de su cotización o apartado y los del catálogo dichos con su ITBMS. | Sí | Sí | No (no hay guardia). | `models/caso.py:665+` (`_precios_permitidos`); `models/precios_texto.py`; `models/caso_precios.py` | No inventar cifras (regla de marca n.º 4). | **Solo IA en lo que quita**; a la persona, avisarle (G1). |
| G13 | **Adjuntos**: los mismos tipos y pesos que Conversaciones (10 MB, 5 por mensaje). Además, no se suben con la Zona en pausa o con «No contactar», y el primer mensaje tiene que llevar texto. | Sí | Sí | Tipos y pesos iguales; sin los demás frenos. | `models/caja_api.py` (`za_subir_adjunto`) | Coherencia con los frenos del caso. | **Mantener**: es igual en lo que importa. |
| G14 | **Respuestas rápidas**: se usan las mismas; **guardar** es solo para Gerencia de ventas. | Sí | — | Igual: las crea Gerencia, en el menú. | `models/caja_api.py:204-216` | Que la lista sea una sola para todo el equipo. | **Decisión del dueño (D4).** Para estar «mejor que Conversaciones»: rápidas personales de la persona. |
| G15 | **«Sugerir» (la varita)**: sin emojis, sin cifras sin herramienta y con las reglas del modo Zona. | Sí | — | Igual: sin emojis. | `juan/src/odoo-panel-sugerir.ts:165` | Voz de la marca. | Mantener sin cifras inventadas. **Emojis: lo decide el dueño** (hoy, cero). |
| G16 | **Firma**: el primer mensaje sale firmado («soy Hillary de D'CASA» o la vendedora de origen) y el saludo lo arma el servidor. | Sí | Sí, a nombre de la persona. | No: la vendedora escribe lo que quiere. | `models/cierre_api.py:78` (`_za_saludo`); `firma_por_usuario` en los ajustes de la Zona | Que el cliente sepa quién le escribe por un número nuevo (el QR). | **Mantener** en el primer mensaje por el QR. Que la pantalla muestre antes de enviar cómo va a salir. |
| G17 | **Por el oficial no se programa** (sale enseguida). | Sí | Sí | En Conversaciones se programa en cualquier chat (sin revisar la ventana al programar). | `xml/detalle.xml:432-435` | Lo programado podría salir con la ventana ya cerrada y fallar. | **Mantener**, y explicarlo en el botón. |
| G18 | **Largo máximo** del texto: 4000 en los dos. | 4000 | 4000 | 4000 | `js/detalle.js:33`; `dcasa_conversaciones/models/conversacion_panel.py:41` | — | Ya está igual. |
| G19 | **Marcadores sin completar** (`[CONFIRMAR…]`, `{{…}}`): no sale. | Sí | Sí | No | `models/conversacion.py:755-758` | Que no salga una plantilla a medias. | **Mantener** para todos; es barato y evita errores. |

**Lo que hay que llevarse de esta tabla:** la Zona tiene **más** frenos que Conversaciones para una persona. Los que de
verdad estorban a Hillary son G1 y G2 (la guardia quita en vez de avisar, y nada sale si el Worker se cae), G6 (el canal
no se elige), G9 (no deja contestar a quien ya compró), G11 (cotización) y G14 (rápidas). Los demás protegen el número o
el dinero y conviene mantenerlos, explicándolos mejor en la pantalla.

---

## (F) Plan por prioridad

**Reglas para todos:**

- `vendor/odoo` no se toca.
- Todo cambio lleva su prueba. Las pruebas de navegador de la Zona que miran filtros y botones se ponen al día en el mismo
  PR: `tests/test_pantalla_*navegador.py`, `tests/test_caja_herramientas_navegador.py`,
  `tests/test_comprobante_navegador.py`.
- Nada de cifras inventadas.
- La marca: azul `#1340B1`; el amarillo solo sobre azul.
- Lo que cambia un comportamiento que la dueña o el dueño ya aprobaron espera su «sí»: D4, D5, G1/G2, G6, G9 y G15.

### P0: para mañana temprano (que Hillary abra y trabaje)

| # | Qué | Archivos y responsable | Tamaño |
|---|---|---|---|
| P0-1 | **Filtros como en Conversaciones.** Varios a la vez; tocar uno lo quita; ninguno = todos, también para la persona. Conteos que siguen a la selección. «N clientes · Quitar filtros» y lista vacía con «Quitar filtros». Orden: **Míos · Esperan · Calientes · Ventana · Cotiz.** y «Más filtros». El `filtro` de texto se sigue aceptando para el MCP y la ráfaga. Arregla E1, E2 y E4. | **Agente A**: `models/caso_api.py` (`za_cola`), `js/store.js`, `js/cola.js`, `xml/cola.xml`, `js/formato.js`, `js/encabezado.js`. Pruebas: `tests/test_api.py`, `tests/test_cola_ya_escritos.py`, `tests/test_pantalla_navegador.py`, `tests/test_pantalla_comun.py`. | M |
| P0-2 | **El segmentado del boceto**: número grande, rótulo chico y 5 columnas que siempre caben, en escritorio y en teléfono. Tarjeta en 4 líneas: la ventana en corto y «No por el QR» solo cuando no se puede. Arregla E3 y E18. | **Agente A**: `scss/pantalla.scss` (el bloque de la cola, líneas ~400-520 y ~1205-1230), `xml/cola.xml`. | S |
| P0-3 | **La cabeza de la ficha del boceto**: «Tomar» (con contorno) y «Cerrar venta» (azul) grandes; el 👤 y «⋯» con Devolver al asistente, Descartar y Mandar al chofer; las etiquetas en una línea bajo el nombre; la × en su sitio. En el teléfono, los dos botones a la vista, fuera de «Más». Arregla E12 y E13. | **Agente B**: `xml/detalle.xml` (la cabeza, 116-195), `js/detalle.js` (lo que decide qué botones salen), `scss/pantalla.scss` (el bloque de la ficha, ~740-800 y ~1240-1260). | M |
| P0-4 | **Cotización: elegir una o armar una nueva.** En el servidor, `za_cotizar(..., nueva=True)` crea otra, con los mismos frenos. En la caja, el chip «Cotización PDF» abre un selector (cotizaciones abiertas del cliente con número, total con ITBMS y estado; el texto se puede cambiar; «Mandar» con `orden_id` y `texto`; «+ Armar una nueva»). En «Cerrar venta», el selector de cotización arriba y «Nueva». Arregla E9, E10 y G11. | **Agente C**: `models/cotizacion_api.py`, `js/caja_herramientas.js`, `xml/caja_herramientas.xml` y un componente nuevo, `js/elegir_cotizacion.js` con su xml. **Coordinar** `js/cerrar_venta.js` y `xml/cerrar_venta.xml` con el agente del «Enlace de pago»: es el mismo archivo, así que uno hace rebase sobre el otro. Pruebas: `tests/test_cotizacion.py`, `tests/test_caja_herramientas*.py`. | M |
| P0-5 | **La caja compacta del boceto**: una fila de chips (Rápidas · Sugerir · Cotización PDF · Foto · Envío), el texto, «+» (Adjuntar · Nota interna · Programar) y el botón «Enviar por el oficial ➤» o «Enviar por el QR ➤». Los tonos, dentro de «Sugerir». Si no se puede por ningún canal, el botón lo dice y explica qué hacer. En el teléfono, un botón redondo ➤. Arregla E14 y lo mínimo de E15 y G6. | **Agente B**, después de P0-3 (es el mismo archivo); o un **agente D** si se reparte: `xml/detalle.xml` (el pie, 383-469), `xml/caja_herramientas.xml`, `scss/caja_herramientas.scss`. | M |
| P0-6 | **La franja viva y correcta**: se recarga con el reloj (`za.tick`); los comprobantes se piden **por caso** (`za_comprobantes(..., caso_id=)`); siempre se ven los 3 pasos, con Chofer «espera el pago» en gris. Arregla E6, E7 y parte de E8. | **Agente E**: `js/franja_pedido.js`, `xml/franja_pedido.xml`, `models/franja_pedido.py`; en `models/cierre_api.py`, **solo** `za_comprobantes` (avisar al agente del «Enlace de pago»); en `js/detalle.js`, solo la función `cargarComprobantes`. | S |
| P0-7 | **Emojis: dar la respuesta al dueño y arreglar el camino que los quita.** Una persona en la Zona ya los conserva. Lo que los quitó fue la herramienta `responder_conversacion` / `escribir_al_cliente` de Conversaciones. Cambio: que conserve los emojis cuando escribe una persona o un agente a pedido de una persona (pasar `emojisOk` sin la llave `zona`). | **Agente G**: `dcasa_conversaciones/models/brian_conversaciones.py:405-420`, `dcasa_conversaciones/models/cliente_worker_revisar.py` (un parámetro nuevo), `juan/src/odoo-panel-revisar.ts` (leer `emojis_ok`). Pruebas del Worker (`cd juan && npm test`) y de `brian_conversaciones`. | S |

### P1: esta semana

- **La franja con el aspecto del boceto** (Agente E; `dcasa_choferes/static/src/zona/*` para sacar el botón de la
  cabeza):
  - tarjetitas con ícono y flechas, que se deslizan de lado en el teléfono;
  - «Mandar al chofer» dentro del paso Chofer, solo cuando está listo, con el nombre del chofer;
  - «Avisarle que sale hoy»;
  - «Se devolvió · nota del chofer»;
  - en «Rechazado», «Pedir otro comprobante».
- **«✨ Resumen ▾»** junto a la franja, con «Actualizar». Reutiliza `resumir_conversacion` de Conversaciones con la regla
  de `models/visibilidad_rpc.py:260`, en un `za_resumen(caso_id, regenerar)` nuevo y en su propio archivo. (Agente F.)
- **«Ver más: Datos · Cotizaciones (S0xxxx · $ + ITBMS) · Historial»** en vez de «Ver más ▾». El 👤 abre «Datos».
  (Agente B.)
- **Palomitas y «Reintentar»** en los mensajes de la Zona, copiando la lógica de
  `dcasa_conversaciones/static/src/js/hilo.js`. (Agente F.)
- **«Contestó hace…»** con el último mensaje del cliente (E17), y **«cotizado hoy»** solo con lo que armó la Zona (E5).
  (Agente A.)
- **La barra fija del oficial**, que no tape mensajes (E11), y el encabezado del chat «WhatsApp oficial · chat principal
  · ● en vivo».
- **Programar** con los atajos de Conversaciones: «En 1 hora» y «Mañana 8:00 a. m.».
- **Ventana cerrada → plantilla**, en la tarjeta y como chip de la caja (D9).
- **Un selector de emojis** en la caja de la Zona, para estar mejor que Conversaciones.
- **Decisiones del dueño, antes de programar:**
  - D4 y G14: ¿Hillary guarda sus propias rápidas?
  - D5 y G6: ¿un selector «Oficial | QR», y escribir por el oficial con su ventana abierta?
  - G1 y G2: ¿la guardia **avisa** a la persona en vez de quitar, y sale igual si el Worker se cae? Con los agentes de IA
    no cambia nada.
  - G9: ¿se puede **contestar** a un cliente que ya compró?
  - G15: ¿emojis en «Sugerir»?

### P2: después

- Que las cifras del encabezado se puedan tocar y lleven a su filtro.
- «En vivo» por el bus, en vez del reloj de 20 s.
- Desde la Zona, para Gerencia: las acciones de una devolución del chofer a bodega (D7), llamando a `dcasa_choferes`.
- La pestaña «Entregas»: confirmar con Hillary si se queda en la barra y en la barra inferior del teléfono.
- La Guía (`dcasa_guia/data/guia.json`): poner al día la entrada de la Zona con los filtros nuevos y la cotización nueva.

### Quién toca qué archivo

- **A** (filtros y cola): `models/caso_api.py` (`za_cola`), `models/caso_api_rediseno.py`, `js/store.js`,
  `js/cola.js` y `xml/cola.xml`, `js/formato.js`, `js/encabezado.js`, y el bloque de la cola en `scss/pantalla.scss`.
- **B** (ficha y caja): `js/detalle.js` y `xml/detalle.xml`, el bloque de la ficha y del pie en `scss/pantalla.scss`,
  `xml/caja_herramientas.xml` y `scss/caja_herramientas.scss`.
- **C** (cotización): `models/cotizacion_api.py`, `js/caja_herramientas.js` (`enviarCotizacion`) y el componente nuevo
  del selector. `cerrar_venta.*` es **compartido** con el agente del «Enlace de pago».
- **E** (franja): `franja_pedido.*`; `za_comprobantes` en `models/cierre_api.py` (compartido); y `cargarComprobantes` en
  `js/detalle.js` (acordarlo con B: es una sola función).
- **G** (emojis por el MCP de Conversaciones): `dcasa_conversaciones/models/brian_conversaciones.py`,
  `dcasa_conversaciones/models/cliente_worker_revisar.py` y `juan/src/odoo-panel-revisar.ts`.
- `scss/pantalla.scss` lo tocan A y B, en bloques distintos: cada uno edita solo su bloque y hace rebase.
