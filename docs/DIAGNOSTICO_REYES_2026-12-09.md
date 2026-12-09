# Diagnóstico del informe «Campaña Reyes Magos: precios y combos no cuadran» (9 de diciembre de 2026)

Es la respuesta al informe que preparó una compañera nueva para Abrinay. Revisé cada punto en el sistema (solo lectura:
fichas, colchones, cotizaciones, conversaciones, la web pública y el código). **No se cambió nada.** Las cotizaciones y
conversaciones van por número; los nombres de clientes quedan en Odoo. Precios sin ITBMS salvo que diga otra cosa.

## En corto

- **Tiene razón en casi todo y sus cuentas están bien hechas.** Los combos no salen solos al precio de la lista, Juan no
  ofrece el combo, los colchones del combo casi no tienen existencia y quedaron cotizaciones abiertas con el precio de
  antes.
- **Se equivoca en una cosa importante: el «catálogo del sistema» en precio normal no es lo que se cobra.** Son las
  herramientas de consulta de Brian (buscar_productos, ver_producto, colchones_para_cama), que muestran el precio de
  lista. Las cotizaciones de vendedoras y de Juan, la web, el carrito y las facturas ya cobran el precio de Reyes.
- **Y en una lectura: los combos de Reyes no se «perdieron».** No se crearon como productos, a propósito: un combo-producto
  ata una cama a un colchón y fue el error del Día de las Madres. El combo de Reyes es cama + colchón en la misma
  cotización. Lo que falta es que el sistema ponga solo el precio de cada combo: hoy lo pone la vendedora a mano con una
  tabla (§7 de `docs/CAMPANA_REYES_2026.md`), y lo que se ve hoy dice que no la están usando.

## Punto por punto

### Camas (su §3.1) — correcto, salvo quién usa el «catálogo»

- Web y fichas: comprobado. Las tres King de muestra dan $89.99, $99.99 y $114.99 + ITBMS; /promociones lista las 24.
- Vendedoras: S02759 ($80.24) y S02766 ($74.89) se confirmaron hoy al precio de Reyes. Las cotizaciones toman la regla
  de la campaña.
- Brian: `ver_producto` 6877KBE dice $99.99 y `colchones_para_cama` 6220FBE dice «precio_cama $79.99». Es un hueco de
  esas herramientas de consulta, no del precio que se cobra. Caja, facturas y reportes salen de la venta, no de ahí.
  Quien le pregunte a Brian un precio, hoy recibe el de lista. Se arregla en el plan (B3).

### Combos (su problema 1) — correcto lo que vio; la explicación es otra

Su tabla 3.2 está bien: lo único automático hoy es «cama de Reyes + precio en combo del colchón de esa medida» (un precio
por medida: Twin $75, Full $87, Queen $159, King $210), y eso no da la lista del jefe. Sus preguntas:

1. **¿Existen los combos de Reyes?** No como productos. Se crearon 7 el 9/12 y se borraron el mismo día por
   decisión: tienen que poder venderse la cama sola, el colchón solo o los dos juntos con la oferta.
2. **¿La campaña web aplica a cotizaciones, Juan, vendedoras y combos?** Sí. Es una regla de la tarifa: la usan la web,
   el carrito, las cotizaciones de vendedoras y de Juan, y la factura. Con el interruptor «La campaña también rebaja los
   combos» (encendido el 9/12 en la tarde) la cama sigue a precio de Reyes dentro de un combo. Lo único que no la ve son
   las consultas de Brian.
3. **¿Precio en combo por cama?** Hoy no. Es lo que falta construir (B1). Mientras tanto, la vendedora escribe el precio
   del colchón de su tabla y el total da exacto.
4. **¿Qué pasó con los combos viejos?** Los dos del Día de las Madres se archivaron el 9/12 cerca de las 2 p. m. Los «King
   $339.99» no eran productos: eran un texto en la ficha de 3 camas, que se vació hoy. No hay cotizaciones abiertas con
   productos combo (S02720, a $171.19, es una zapatera).
5. **¿Comprar el combo en la web?** Hoy no: la tienda en línea no arma combos; el carrito cobra cada pieza por su lado.
   El combo se pide por WhatsApp. Es una decisión (D2).
6. **¿Qué colchón lleva cada combo?** Su pista es correcta y ya la habíamos visto: con los colchones de la regla, 5 combos
   salen **más caros** que comprar suelto (King 6877, N-F12002 y 2806 con First Class King; Full UP004 y 801 con
   Imperial). La propuesta es la que ella intuye: King con Dr Dream semiortopédico DR-1024 y Full UP004/801 con First
   Class semiortopédico Full. Mismo precio de la lista, y así el combo sí ahorra. Falta el «sí» de Abrinay (D1).

### Colchones (su problema 2) — correcto

| Medida | Colchón de la regla | Existencia | Otro de la misma medida con existencia |
|---|---|---|---|
| King | First Class CSOK-10 | 0 | Dr Dream semiortopédico DR-1024: 14 · Flex King semi T112: 8 |
| Queen | Dulces Sueños DSRSOQ | 0 | Flex Queen semi T111: 6 (sin publicar) · Flex Queen ortopédico T119: 1 |
| Full | Imperial IM-2002 | 1 | Flex Full Relax T102: 20 (mismo precio normal, $96.99) · First Class Full: 19 |
| Twin | Imperial IM-2001 | 12 | Flex Twin Relax T101: 22 (mismo precio normal, $81.99) |

- **Si el colchón está en 0, el sistema no bloquea ni avisa:** la vendedora puede cotizar y confirmar (hay colchones en
  −1 y −2). Juan solo ve lo publicado.
- **No hay compra por recibir registrada,** así que el sistema no tiene fecha de reabastecimiento.
- **Juan no ve el Flex Queen solo porque no está publicado.**
- **El único Imperial Full está en una cotización abierta** (S02747), sin apartar.

### Juan y el combo (su problema 3) — correcto, y esta es la causa

- **Comprobado en 13938 (2:54–2:57 p. m.):** la clienta preguntó «¿qué precio es con el colchón?». Juan contestó «en
  colchón full tengo desde $96.99» y cotizó el Flex Full Relax (S02758). No nombró ningún combo.
- **Por qué el Flex:** Juan busca por medida entre lo publicado. El Flex Relax y el Imperial cuestan lo mismo y el Flex
  tiene 20. Juan no tiene ninguna herramienta de combos.
- **La regla «el combo lo confirma una vendedora» está en el conocimiento (entrada 77), pero Juan solo la lee si la
  busca** (`buscar_conocimiento`, 3 resultados). Con «cama con colchón» se fue directo a los productos y no la buscó.
  Una regla así no es confiable en el conocimiento: tiene que venir en la ficha del producto (B2).
- **«Combo del Día de las Madres» a las 12:42:** a esa hora seguían encendidas sus notas (69, 72, 73, 74, 76) y los dos
  combos estaban activos. Se apagaron en la tarde y hoy ninguna entrada encendida lo menciona.

### Precios viejos (su problema 4) — correcto

- **La campaña se activó a las 2:08 p. m. y el anuncio salió en la mañana.** Ese desfase explica todo lo de antes de las
  2:08, incluidas las dos clientas que hablaron de «publicidad engañosa». Lección: primero se activa la campaña y se
  revisa la web, después se publica el anuncio.
- **Si el cliente confirma una cotización vieja, se le cobra el precio viejo.** Odoo guarda el precio de cada línea, y
  el botón «Actualizar precios» solo aparece cuando se cambia la tarifa.
- **Cotizaciones de Juan abiertas hoy con una cama de Reyes a precio de antes (10):** S02719, S02724, S02727, S02733,
  S02736, S02737, S02738, S02740, S02751 y S02753. La única cotización abierta de vendedoras de hoy (S02760) ya tiene la cama a precio de Reyes. Las cotizaciones abiertas de días anteriores con estas camas también siguen a precio normal (B4 las encuentra).
- **Venta pagada y entregada hoy al precio de antes:** S02746 (Full 6220 beige a $79.99, vendedora). No sé si fue antes
  o después de las 2:08.
- **13910 (clienta lista para pagar), comprobado:** 2 camas $160.48 + colchón $106.99 = **$267.47**, y la vendedora le
  dijo **$270.48** (+$3.01). Además le dio «colchón full normal en 99.99», y ningún colchón Full cuesta $99.99 en el
  sistema (el Imperial y el Flex Relax son $96.99). Hay que corregirlo antes de que pague.
- **Cuánto tarda un cambio de precio:** es inmediato. Juan lee el precio en cada pregunta y la web en el momento; la
  página pública puede tardar unos minutos en la caché.
- **No existe un aviso al activar la campaña.** Se puede hacer (B5).

### Otros fallos de Juan (su problema 5)

PENDIENTE: lo está revisando una revisión aparte; se completa aquí.

### Observaciones menores

- La Queen 6220 no está en la lista y no tiene precio de Reyes. Así lo dice el PDF; lo confirma Abrinay (D4).
- Full 6220: en existencia hay 321 (beige 85, gris oscuro 147, gris claro 35, rosada 54). Ella contó 290 «libres», que es lo que queda tras lo apartado. La lista del jefe dice 344. La diferencia es de conteo, no de precio.

## Plan propuesto (nada se hace sin el «sí» de Abrinay)

### Decisiones de Abrinay

- **D1. Colchón de cada combo.**
  - Recomendado: King con DR-1024 y Full UP004/801 con First Class Full.
  - En Full 6220 y Twin, aceptar también el Flex Relax (mismo precio que el Imperial, y sí hay).
  - En Queen, mientras el Dulces Sueños esté en 0: venderlo igual y avisar cuándo llega, o usar el Flex Queen semi T111
    (6, hay que publicarlo).
- **D2. Combos en la web.** Recomendado: por WhatsApp (es el CTA único de la marca). La ficha y /promociones muestran
  solos «También en combo: $X» mientras dure la campaña. La otra opción, que el carrito arme combos, es más trabajo y
  más riesgo.
- **D3. Cotizaciones viejas.** Recomendado: cobrarlas a precio de Reyes, porque el anuncio ya había salido.
  - Se re-cotizan las 10 de arriba y las de días anteriores que salgan.
  - S02746: decidir si se le devuelven los $5.35 de diferencia (con ITBMS).
- **D4. Queen 6220 fuera de la oferta.** Confirmar.

### Hoy, sin programar

1. **13910:** corregir el total antes de que pague y confirmar qué colchón es.
2. **Vendedoras:** reenviarles el mensaje de combos (§7) con una línea más: «el precio sale siempre del sistema, nunca de
   memoria». S02760 y las conversaciones 13907 y 13910 muestran que no lo están usando.
3. **Re-cotizar las cotizaciones viejas** (tras D3), una por una.
4. **Marketing:** ningún anuncio de campaña antes de que la campaña esté activa y revisada en la web.

### Construir

Cada paso con pruebas y con revisión aparte cuando toca dinero. Las capturas y el «sí» van antes de producción.

- **B1. Precio del combo por cama en la campaña.** A cada cama se le ponen el o los colchones de su combo y el total de la
  lista.
  - La cotización, de vendedora o de Juan, da sola el total exacto.
  - Nunca cuesta más que comprar suelto.
  - Se apaga con la campaña.
- **B2. Juan ofrece el combo.**
  - La ficha de la cama trae «Combo de Reyes: cama + colchón X = $Y + ITBMS», y Juan lo cotiza con ese colchón.
  - Si el colchón está en 0, lo dice y pasa a una vendedora.
  - No depende del conocimiento.
- **B3. Brian muestra el precio de campaña** con su etiqueta, igual que la web.
- **B4. Precio viejo a la vista:** una cotización abierta con un producto de campaña a otro precio lo avisa y se actualiza
  con un botón.
- **B5. Aviso a vendedoras al activar una campaña** (opcional).
- **B6. Los fallos de Juan del problema 5** (abajo, con su orden).

**Orden sugerido:** primero lo de «Hoy», después B1 + B2 + B3 juntos, después B4, B5 y B6. Si en B6 hay algo que le llega
mal al cliente, va primero.

**Riesgo:** B1 y B2 tocan cuánto se cobra. Van con pruebas de cada uno de los 12 combos, revisión aparte y una cotización
de prueba en staging antes de producción.
