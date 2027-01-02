# Oferta de Reyes Magos 2026: lista de precios e instrucción para Claude en Chrome

Preparado el miércoles 9 de diciembre de 2026 (hora de Panamá). Hasta aquí solo se leyó información: el ERP, la web y el
calendario no se tocaron.

> **CAMBIO DE PLAN (9/12, tarde, decisión de quien lleva el sistema):** los combos de Reyes **NO van como productos
> «COMBO REYES …»**. Fue el error del Día de las Madres: un producto combo amarra la cama a un colchón, hay que
> archivarlo a mano y deja al cliente sin la opción de comprar las piezas sueltas. Regla: **la cama y el colchón se
> venden solos o juntos, siempre con la oferta de la campaña**, y el precio del combo lo pone la herramienta «Campaña del
> sitio», que hoy no lo sabe hacer. Se construye: «colchón del combo» y «precio del combo» por cama en «Elegir productos y
> precios». Chrome borra los 7 combos que alcanzó a crear, no hace el PASO 6 (texto a mano), sí hace el 6B, y las camas
> se activan solas. Los PASOS 5, 6 y 8, la tabla B y la tarea del 7 de enero sobre combos quedan **sin efecto**: se
> dejan abajo como historia.

**De dónde sale cada cifra** (ninguna se inventó):

- **El PDF del jefe** «Campaña Reyes Magos D'Casa», con existencias al 7 de diciembre, más sus «Piezas digitales» de
  7 páginas. Trae el precio regular, el precio de Reyes y el combo de las 12 camas.
- **El calendario de marketing.** Coincide con el PDF en todo:
  - carrusel del 9/12 (`p6cadafcae98d`)
  - carrusel del 12/12 (`p7c4bd99cbba1`), que trae la Queen 805 completa
  - carrusel del 16/12 (`p40bb0f4d3f03`)
  - carrusel del 18/12 (`p4517bc15ca97`)
  - reels del 9/12, 22/12 y 5/1
- **El sistema:** códigos, precio normal, existencia y el «precio en combo» de los colchones.
- **El código de la campaña del sitio:** `website_dcasa/models/campana.py`, más `dcasa_catalogo` para los combos.
- **Las decisiones del 9/12:**
  - Abrinay: los 4 colores de la 6220 a $74.99; los colchones de cada medida; los precios de combo del PDF.
  - La persona que lleva la agencia: que el sistema quede listo según los PDF aunque hoy falten colchones. Si no llegan,
    Caja lo dice y listo.

## 0. Texto para que Gerencia lo apruebe por WhatsApp

Va tal cual (los asteriscos son las negritas de WhatsApp). Dice qué queda automático y qué no, para no prometer de más.

```text
*Campaña Reyes Magos D'CASA · para aprobar*

Si la aprueban, la activamos hoy mismo. Corre *del 9 de diciembre al 6 de enero*, hasta agotar existencias, y *se apaga sola el 6 de enero a las 11:59 p. m.*: el 7 las camas vuelven solas a su precio normal.

*Qué queda automático*
✅ Los 12 modelos de cama del PDF, en todos sus colores, toman solos su precio de Reyes en la web, en las cotizaciones de las vendedoras, en Caja y en Juan (WhatsApp). En la web se ve el precio normal tachado.
✅ En la web el cliente compra y paga la cama en línea al precio de Reyes.
✅ En la tienda nadie pone descuentos a mano: se cotiza, se cobra y se factura.
✅ Los 12 combos quedan en el sistema con su precio fijo de Reyes: la vendedora agrega el «COMBO REYES» y el precio sale solo.

*Qué no es automático*
• Los combos no se apagan solos: el 7 de enero en la mañana los retiramos nosotros.
• Las 2 almohadas de regalo del 15 al 17 de diciembre las agrega la vendedora.
• Reyes no se suma con otros descuentos (servidor público, bolitas del árbol).
• Si un colchón aún no ha llegado, se vende igual y Caja le avisa al cliente.

*Precios + ITBMS: cama normal → cama Reyes · combo con colchón*

👑 *Melchor · King* (colchón First Class King)
• King 6877 (gris claro, beige, verde): $99.99 → *$89.99* · combo *$379.99*
• King N-F12002 (gris, tono arena): $109.99 → *$99.99* · combo *$389.99*
• King 2806 (gris claro, beige, negra): $129.99 → *$114.99* · combo *$409.99*

✨ *Gaspar · Queen* (colchón Dulces Sueños Queen)
• Queen UP004 negra: $109.99 → *$84.99* · combo *$259.99*
• Queen Y0300300 negra: $129.99 → *$109.99* · combo *$279.99*
• Queen 805 (beige, negra, gris claro): $133.99 → *$114.99* · combo *$289.99*

🌟 *Baltasar · Full* (colchón Imperial Full)
• Full 6220 (gris oscuro, beige, rosada, gris claro): $79.99 a $99.99 → *$74.99* · combo *$159.99*
• Full UP004 negra: $99.99 → *$89.99* · combo *$229.99*
• Full 801 (blanca, beige): $145.99 → *$129.99* · combo *$269.99*

⭐ *Niño Jesús · Twin* (colchón Imperial Twin)
• Twin 2201 rosada: $109.99 → *$69.99* · combo *$139.99*
• Twin 801 (blanca, beige): $129.99 → *$89.99* · combo *$154.99*
• Twin Baúl ML-1505 beige: $169.99 → *$139.99* · combo *$199.99*

*Necesitamos su respuesta en 2 puntos*
1️⃣ Con esos colchones, 5 combos salen más caros que comprar cama y colchón por separado: los 3 King, la Full UP004 y la Full 801. Ejemplo: King 6877 $89.99 + colchón First Class $243.99 = $333.98, y el combo cuesta $379.99.
   *A)* Se dejan así.
   *B)* Mismo precio de combo, pero con colchón DR Dream en King y First Class en Full UP004 y 801. Así el combo sí ahorra ($34.99 en la King 6877).
2️⃣ ¿Los combos también se venden y pagan en la web, o se siguen pidiendo por WhatsApp? Las camas sí se pagan en la web.

Respóndannos, por ejemplo: *«Aprobado, 1B, 2 WhatsApp»*.
```

## 1. La lista: a cuánto queda cada cama y cada combo

Todo va sin ITBMS; la columna «con ITBMS» suma el 7 %. Del 9 de diciembre de 2026 al 6 de enero de 2027, hasta agotar
existencias.

| Rey · medida | Cama (códigos del sistema) | Normal | **Reyes** | Reyes con ITBMS | **Combo** | Combo con ITBMS | Colchón del combo |
|---|---|---|---|---|---|---|---|
| Melchor · King | 6877: beige 6877KBE, verde 6877KGR, gris claro 6877KLG | $99.99 | **$89.99** | $96.29 | **$379.99** | $406.59 | First Class King CSOK-10 |
| Melchor · King | N-F12002: gris N-F12002-K-GR, tono arena N-F12002-K-BR | $109.99 | **$99.99** | $106.99 | **$389.99** | $417.29 | First Class King CSOK-10 |
| Melchor · King | 2806: beige, negra, gris claro (LTSC-01-2806-K-BE / -K-BK / -K-LG) | $129.99 | **$114.99** | $123.04 | **$409.99** | $438.69 | First Class King CSOK-10 |
| Gaspar · Queen | UP004 negra 070QBK | $109.99 | **$84.99** | $90.94 | **$259.99** | $278.19 | Dulces Sueños Queen DSRSOQ |
| Gaspar · Queen | Y0300300 negra Y0300300QBK | $129.99 | **$109.99** | $117.69 | **$279.99** | $299.59 | Dulces Sueños Queen DSRSOQ |
| Gaspar · Queen | 805: beige 805QBE, negra 805QBK, gris claro 805QLG | $133.99 | **$114.99** | $123.04 | **$289.99** | $310.29 | Dulces Sueños Queen DSRSOQ |
| Baltasar · Full | 6220: beige 6220FBE, gris oscuro 6220FDG ($79.99); gris claro 6220FLG, rosada 6220FPK ($99.99) | $79.99 / $99.99 | **$74.99** | $80.24 | **$159.99** | $171.19 | Imperial Full IM-2002 |
| Baltasar · Full | UP004 negra 070FBK | $99.99 | **$89.99** | $96.29 | **$229.99** | $246.09 | Imperial Full IM-2002 |
| Baltasar · Full | 801: beige 801FBE, blanca 801FWH | $145.99 | **$129.99** | $139.09 | **$269.99** | $288.89 | Imperial Full IM-2002 |
| Niño Jesús · Twin | 2201 rosada 2201TPK | $109.99 | **$69.99** | $74.89 | **$139.99** | $149.79 | Imperial Twin IM-2001 |
| Niño Jesús · Twin | 801: beige 801-TB, blanca 801-TW | $129.99 | **$89.99** | $96.29 | **$154.99** | $165.84 | Imperial Twin IM-2001 |
| Niño Jesús · Twin | Baúl ML-1505 beige ML-1505TBE | $169.99 | **$139.99** | $149.79 | **$199.99** | $213.99 | Imperial Twin IM-2001 |

Son **24 productos** (cada color es su propio producto en el sistema) y **12 combos**.

**Aviso para Abrinay (no frena nada; el sistema se prepara como dicen los PDF).** Un combo debería salir más barato que
comprar las dos piezas sueltas. Con estos colchones, 5 combos salen más caros:

| Combo | Cama de Reyes + colchón suelto | Combo de Reyes | Diferencia |
|---|---|---|---|
| King 6877 + CSOK-10 | $89.99 + $243.99 = $333.98 | $379.99 | el combo cuesta $46.01 más |
| King N-F12002 + CSOK-10 | $343.98 | $389.99 | $46.01 más |
| King 2806 + CSOK-10 | $358.98 | $409.99 | $51.01 más |
| Full UP004 + IM-2002 | $89.99 + $96.99 = $186.98 | $229.99 | $43.01 más |
| Full 801 + IM-2002 | $226.98 | $269.99 | $43.01 más |

Los otros 7 combos sí ahorran: entre $9.99 y $21.99.

Si un cliente hace la cuenta, verá que le conviene comprar suelto. Para que esos 5 combos ahorren y se mantenga el precio
del PDF, hay un arreglo: cambiar el colchón dentro del combo (un minuto por combo, sin tocar el precio):

- en King, DR Dream DR-1024 ($324.99): el combo ahorra $29.99 en la 2806 y $34.99 en las otras dos;
- en Full UP004 y Full 801, First Class Full ($157.99): el combo ahorra $17.99.

## 2. Instrucción para pegar en Claude en Chrome

Antes de pegarla:

- Entra en https://dcasapty.com/odoo con un usuario de **Gerencia o administrador**. Los demás usuarios no pueden cambiar
  la campaña.
- Ten a mano este documento: Claude te mostrará un resumen y esperará tu «sí».

```text
Hola. Vas a preparar la campaña «Oferta de Reyes Magos» de D'CASA Panamá en su panel de Odoo
(https://dcasapty.com/odoo). Ya estoy dentro con un usuario de Gerencia. Trabaja solo en esta pestaña, paso a paso, y lee
cada pantalla antes de tocar.

QUÉ QUEREMOS
Del 9 de diciembre de 2026 al 6 de enero de 2027, 24 camas bajan a su precio de Reyes, y ese precio tiene que ser el mismo
en la web y en el sistema: las cotizaciones de las vendedoras, Caja, Juan (el asistente de WhatsApp) y Brian. Además, los
12 combos cama + colchón tienen que existir con su precio de Reyes.

CÓMO FUNCIONA (no lo cambies)
- El precio de las camas lo pone la herramienta «Campaña del sitio», que ya existe: crea las reglas de precio, tacha el
  precio normal en la web y, al terminar el 6 de enero, vuelve sola al precio normal.
- Esa herramienta NO rebaja combos: el sistema no deja ponerle precio de campaña a un producto de tipo Combo. Por eso cada
  combo de Reyes es un producto aparte, de tipo Combo, con su precio fijo. Ese producto NO vuelve solo a nada el 6 de
  enero.
- En la web, el texto «También en combo: …» de cada cama sale del campo «Combo (texto del Excel)» de esa cama. La campaña
  tampoco lo cambia: se cambia a mano.
Todos los precios de abajo van SIN ITBMS. La web ya muestra «+ ITBMS» y el carrito suma el 7 %: no cambies nada de eso.

REGLAS
1. Primero haz el PASO 1 (solo mirar, sin guardar nada), muéstrame el resumen y espera mi «sí». Publicar en la web va
   aparte: solo en el PASO 8 y cuando yo te escriba «publica los combos».
2. No cambies el precio normal («Precio de venta») de ninguna cama. No toques productos que no estén en esta instrucción.
   No cambies fotos, nombres ni descripciones de las camas. En las camas solo se escriben dos cosas: el precio de campaña
   (PASO 3) y el texto del combo (PASO 6).
3. Escribe cada precio exacto, al centavo. No uses la acción «Aplicar un descuento de campaña»: con un porcentaje no
   salen los centavos.
4. Si algo no cuadra (un código que no encuentras, un precio normal distinto al de la tabla, un mensaje de error, una
   pantalla distinta a la que te describo), no lo resuelvas a tu manera: para y avísame.
5. No archives ni cambies los combos que ya existen (los dos del Día de las Madres se archivan solo en el PASO 6B). No dupliques un combo que ya
   existe para hacer uno nuevo: sus «opciones de combo» quedarían compartidas y al cambiar el nuevo cambiarías también el
   viejo.
6. No toques el interruptor «La campaña también rebaja los combos»: se queda como está (apagado).
7. Que un colchón tenga 0 en existencia no frena nada: habrá reposición y, si no llega, Caja lo dice. No cambies
   existencias.
8. No escribas a clientes ni a Juan, no confirmes ventas y no toques envíos, puntos, descuentos ni clientes.

PASO 1 — MIRAR (no guardes nada)
a) Menú Sitio web › Configuración › Campaña del sitio. Dime: Nombre, Desde, Hasta, el estado (Apagada / Programada /
   Activa ahora / Terminada) y si el interruptor «La campaña también rebaja los combos» está encendido.
   Si el estado es «Activa ahora» o «Programada» con otra campaña: PARA y avísame.
b) Botón «Elegir productos y precios». Quita el filtro «Publicados en la tienda» y usa el filtro «En la campaña». Dime
   cuántos productos siguen marcados de la campaña anterior y cuáles son. Si no se limpian (PASO 2), al poner las fechas
   de Reyes saldrían rebajados con sus precios viejos.
c) En esa misma lista, busca uno por uno los 24 códigos de la TABLA A (el buscador encuentra por código) y dime si el
   «Precio normal» de cada uno coincide con la tabla.
d) Abre cada una de las 24 camas (Ventas › Productos, búscala por su código) y anota lo que dice hoy el campo «Combo
   (texto del Excel)». Está en la ficha, debajo de «Categoría». Esa anotación sirve para devolver el texto el 7 de enero.
e) Busca en Ventas › Productos los colchones CSOK-10, DSRSOQ, IM-2002 e IM-2001: dime su nombre exacto y su existencia.
f) Abre el producto «COMBO CAMA FULL BEIGE 6220 DÍA DE LAS MADRES» solo para mirar: dime su tipo, su categoría, sus
   impuestos de venta y qué opciones de combo tiene.
Muéstrame todo en un resumen corto y espera mi «sí».

PASO 2 — LIMPIAR LA CAMPAÑA ANTERIOR
Solo si en 1b quedaron productos marcados y la campaña está «Terminada» o «Apagada»: en la ficha «Campaña del sitio»,
botón «Empezar de cero». Desmarca todos los productos y borra sus precios de campaña. Comprueba que el filtro «En la
campaña» quede vacío.

PASO 3 — LAS 24 CAMAS
En «Elegir productos y precios», sin el filtro «Publicados en la tienda», haz esto con cada código de la TABLA A:
activa «En la campaña» y escribe su «Precio de campaña». Revisa que el «Descuento %» de cada una salga mayor que cero. Con
el asa de la izquierda, ordénalas así: King, Queen, Full, Twin.

TABLA A — precio de campaña de cada cama (sin ITBMS)
Código              | Cama                          | Precio normal | Precio de campaña
6877KBE             | King 6877 beige               | 99.99         | 89.99
6877KGR             | King 6877 verde               | 99.99         | 89.99
6877KLG             | King 6877 gris claro          | 99.99         | 89.99
N-F12002-K-GR       | King N-F12002 gris            | 109.99        | 99.99
N-F12002-K-BR       | King N-F12002 tono arena      | 109.99        | 99.99
LTSC-01-2806-K-BE   | King 2806 beige               | 129.99        | 114.99
LTSC-01-2806-K-BK   | King 2806 negra               | 129.99        | 114.99
LTSC-01-2806-K-LG   | King 2806 gris claro          | 129.99        | 114.99
070QBK              | Queen UP004 negra             | 109.99        | 84.99
Y0300300QBK         | Queen Y0300300 negra          | 129.99        | 109.99
805QBE              | Queen 805 beige               | 133.99        | 114.99
805QBK              | Queen 805 negra               | 133.99        | 114.99
805QLG              | Queen 805 gris claro          | 133.99        | 114.99
6220FBE             | Full 6220 beige               | 79.99         | 74.99
6220FDG             | Full 6220 gris oscuro         | 79.99         | 74.99
6220FLG             | Full 6220 gris claro          | 99.99         | 74.99
6220FPK             | Full 6220 rosada              | 99.99         | 74.99
070FBK              | Full UP004 negra              | 99.99         | 89.99
801FBE              | Full 801 beige                | 145.99        | 129.99
801FWH              | Full 801 blanca               | 145.99        | 129.99
2201TPK             | Twin 2201 rosada              | 109.99        | 69.99
801-TB              | Twin 801 beige                | 129.99        | 89.99
801-TW              | Twin 801 blanca               | 129.99        | 89.99
ML-1505TBE          | Twin baúl ML-1505 beige       | 169.99        | 139.99

PASO 4 — NOMBRE Y FRASE (las fechas NO: la campaña la activo yo)
En la ficha «Campaña del sitio»:
- Nombre: Oferta de Reyes Magos
- Frase corta: Los Reyes Magos y el Niño Jesús se acercan ya
Escribe el nombre exacto, sin cambiarle nada: Juan reconoce la oferta por ese nombre. No toques «Desde» ni «Hasta»:
las fechas son las que encienden la campaña. Guarda y dime si sale algún aviso.

PASO 5 — LOS 12 COMBOS DE REYES (productos de precio fijo; todavía sin publicar)
Para cada combo de la TABLA B: Ventas › Productos › Nuevo.
- Nombre: el de la tabla.
- Tipo de producto: Combo.
- Precio de venta: el de la tabla (sin ITBMS).
- Categoría e impuestos de venta: los mismos que viste en el combo del Día de las Madres (PASO 1f).
- Se puede vender: sí. Publicado en el sitio web: todavía NO.
- Foto: si el combo del Día de las Madres tiene una que sirva de modelo, dime; si no, déjalo sin foto y anótalo.
- Opciones de combo: créalas NUEVAS; no escojas ninguna de las que ya existen:
  · una opción de cama, con el nombre «Reyes · Cama <modelo>», que lleve todos los colores de ese modelo (los códigos de
    la tabla), cada uno con precio extra 0;
  · una opción de colchón, con el nombre «Reyes · Colchón <medida>», que lleve el colchón de la tabla con precio extra 0.
    Cada opción de colchón se crea una sola vez y se usa en los 3 combos de su medida («Reyes · Colchón King», «Reyes ·
    Colchón Queen», «Reyes · Colchón Full» y «Reyes · Colchón Twin»).
Guarda cada combo y dime su nombre y su precio.

TABLA B — los 12 combos (sin ITBMS)
Nombre del producto                                  | Camas de la opción de cama                  | Colchón  | Precio
COMBO REYES CAMA KING 6877 + COLCHON KING            | 6877KBE, 6877KGR, 6877KLG                   | CSOK-10  | 379.99
COMBO REYES CAMA KING N-F12002 + COLCHON KING        | N-F12002-K-GR, N-F12002-K-BR                | CSOK-10  | 389.99
COMBO REYES CAMA KING 2806 + COLCHON KING            | LTSC-01-2806-K-BE, -K-BK, -K-LG             | CSOK-10  | 409.99
COMBO REYES CAMA QUEEN UP004 + COLCHON QUEEN         | 070QBK                                      | DSRSOQ   | 259.99
COMBO REYES CAMA QUEEN Y0300300 + COLCHON QUEEN      | Y0300300QBK                                 | DSRSOQ   | 279.99
COMBO REYES CAMA QUEEN 805 + COLCHON QUEEN           | 805QBE, 805QBK, 805QLG                      | DSRSOQ   | 289.99
COMBO REYES CAMA FULL 6220 + COLCHON FULL            | 6220FBE, 6220FDG, 6220FLG, 6220FPK          | IM-2002  | 159.99
COMBO REYES CAMA FULL UP004 + COLCHON FULL           | 070FBK                                      | IM-2002  | 229.99
COMBO REYES CAMA FULL 801 + COLCHON FULL             | 801FBE, 801FWH                              | IM-2002  | 269.99
COMBO REYES CAMA TWIN 2201 + COLCHON TWIN            | 2201TPK                                     | IM-2001  | 139.99
COMBO REYES CAMA TWIN 801 + COLCHON TWIN             | 801-TB, 801-TW                              | IM-2001  | 154.99
COMBO REYES CAMA TWIN BAUL ML-1505 + COLCHON TWIN    | ML-1505TBE                                  | IM-2001  | 199.99

PASO 6 — EL TEXTO DEL COMBO EN LA PÁGINA DE CADA CAMA
En cada una de las 24 camas de la TABLA C, escribe en el campo «Combo (texto del Excel)» exactamente el texto de la tabla:
«colchón» con tilde y el signo $ pegado a la cifra. Ese texto es el que ven el cliente (en la página de la cama y en
/promociones) y Juan.

TABLA C — texto nuevo del campo «Combo (texto del Excel)»
6877KBE, 6877KGR, 6877KLG                       → Combo con colchón $379.99
N-F12002-K-GR, N-F12002-K-BR                    → Combo con colchón $389.99
LTSC-01-2806-K-BE, -K-BK, -K-LG                 → Combo con colchón $409.99
070QBK                                          → Combo con colchón $259.99
Y0300300QBK                                     → Combo con colchón $279.99
805QBE, 805QBK, 805QLG                          → Combo con colchón $289.99
6220FBE, 6220FDG, 6220FLG, 6220FPK              → Combo con colchón $159.99
070FBK                                          → Combo con colchón $229.99
801FBE, 801FWH                                  → Combo con colchón $269.99
2201TPK                                         → Combo con colchón $139.99
801-TB, 801-TW                                  → Combo con colchón $154.99
ML-1505TBE                                      → Combo con colchón $199.99

PASO 6B — ARCHIVAR LOS DOS COMBOS DEL DÍA DE LAS MADRES
Terminaron el 9 de diciembre y sus camas entran en Reyes. En Ventas › Productos busca «DÍA DE LAS MADRES»: tienen que
salir solo «COMBO CAMA FULL BEIGE 6220 DÍA DE LAS MADRES» y «COMBO CAMA FULL DARK GREY 6220 DÍA DE LAS MADRES». Si
alguno está publicado, despublícalo. Archiva esos dos (Acción › Archivar) y ningún otro. No toques sus opciones de combo.

ACTIVAR — LO HAGO YO
Cuando termines el PASO 6, dime «lista para activar» y espera. Yo pongo en la ficha «Campaña del sitio» Desde 09/12/2026
y Hasta 06/01/2027 (hora de Panamá; el último día cuenta entero) y guardo. También puedo escribirte «actívala»: entonces
lo haces tú con esas fechas. El estado tiene que quedar en «Activa ahora». Cuando te diga «activada», sigue con el
PASO 7.

PASO 7 — COMPROBAR
La tienda de la web puede tardar hasta 1 hora en ponerse al día. Si no ves el cambio, espera y vuelve a mirar.
a) https://dcasapty.com/promociones: tienen que salir las 24 camas con el precio de Reyes y el normal tachado.
b) Página de la King 6877 beige: $89.99 + ITBMS, con $99.99 tachado, y debajo «También en combo: Combo con colchón
   $379.99». Página de la Full 6220 rosada: $74.99, antes $99.99. Página de la Twin 2201: $69.99.
c) Carrito: agrega una King 6877 beige. Tiene que salir subtotal $89.99, ITBMS $6.30 y total $96.29. Vacía el carrito sin
   pagar.
d) Ventas › Cotizaciones › Nuevo. Cliente: «D'CASA Panamá» (la propia empresa). No la envíes.
   - Agrega la cama 6220FPK: tiene que salir 74.99.
   - Agrega «COMBO REYES CAMA FULL 6220 + COLCHON FULL». Se abre una ventana para escoger la cama (color) y el colchón:
     escoge cualquiera. El combo tiene que sumar 159.99, con la cama y el colchón debajo.
   Después bórrala (Acción › Eliminar); si no te deja, cancélala.
e) Un producto que NO está en la lista, por ejemplo una Queen 6220, sigue con su precio de siempre.
Dame el resultado de cada punto y, al final, una lista corta: lo que quedó listo, lo que no pudiste hacer, los combos sin
foto y cualquier diferencia que encontraste.

PASO 8 — PUBLICAR LOS COMBOS (solo cuando yo te escriba «publica los combos»)
a) Marca como publicado en el sitio web cada combo de la TABLA B que tenga foto. Los que no tengan foto no se publican.
b) Abre su página en la tienda. Al agregarlo al carrito, la página pide escoger el color de la cama y el colchón; un combo
   nunca entra con un solo clic.
c) Prueba uno sin pagar, el Full 6220: tiene que salir $159.99 + ITBMS $11.20 = $171.19. Vacía el carrito.
d) Dame la lista de los enlaces de cada combo publicado.

PASO 9 — JUAN: NO LO HAGAS TÚ
El conocimiento de Juan lo pone al día Claude por el MCP cuando yo le avise que la campaña está activa. No toques
Conversaciones › Conocimiento del bot.
```

Lo del PASO 9 también lo puede hacer Claude Code por el MCP en un minuto: avísale «ya está activa la campaña».

**Según lo que responda Gerencia, se agrega al final de la instrucción, antes de pegarla:**

- **Si responde 1B** (cambiar el colchón de los 5 combos):

  ```text
  CAMBIO APROBADO POR GERENCIA EN LOS COMBOS (manda sobre la TABLA B; el precio de cada combo no cambia):
  - Los 3 combos King llevan el colchón DR-1024 (DR Dream King) en vez de CSOK-10. La opción se sigue llamando
    «Reyes · Colchón King».
  - «COMBO REYES CAMA FULL UP004 + COLCHON FULL» y «COMBO REYES CAMA FULL 801 + COLCHON FULL» llevan el colchón First
    Class Full (código CLFCCVTR00LBE547510P), en una opción nueva «Reyes · Colchón Full First Class».
  - El combo Full 6220 sigue con IM-2002 («Reyes · Colchón Full»).
  - En el PASO 1e busca también DR-1024 y CLFCCVTR00LBE547510P y dime su nombre exacto y su existencia.
  ```

- **Si responde «2 web»:** cuando el PASO 7 salga bien, se le escribe a Claude «publica los combos» (PASO 8).
- **Si responde «2 WhatsApp»:** no se hace el PASO 8. En la web, cada cama dice «También en combo: Combo con colchón $…
  Pídelo por WhatsApp».

**Lo que hace la instrucción con lo de la compañera:** respeta sus decisiones (colchones, precios, «hasta agotar
existencias», no archivar los combos del Día de las Madres, resumen y «sí» antes de guardar). Le agrega lo que el sistema
exige y ella no podía ver: el camino exacto, «Empezar de cero», cómo se arma un combo sin compartir opciones, el texto del
combo de cada cama y el interruptor que no se toca.

## 3. Lo que falta decidir (Abrinay)

1. **Los 5 combos que salen más caros que comprar suelto** (§1). Hay dos caminos:
   - dejarlos como dicen los PDF;
   - cambiarles el colchón: DR-1024 en King, First Class Full en Full UP004 y 801. El precio no cambia.
2. **Publicar los combos en la web (PASO 8).** ~~Anulado el 9/12: no hay productos de combo; el combo se arma en la
   cotización (§7).~~ Texto anterior: Hoy los combos se piden por WhatsApp. Publicarlos cambia cómo vende la web.
   Lo que hay que saber:
   - técnicamente se puede: la ficha abre la ventana para escoger color y colchón;
   - en esta tienda nunca se ha probado una compra de combo de punta a punta, por eso el PASO 8 la prueba primero;
   - Juan no cotiza productos de tipo Combo: si un cliente lo pide, lo pasa a una vendedora, como siempre;
   - el 7 de enero hay que despublicarlos a mano.
3. **Las 2 almohadas de regalo (15, 16 y 17 de diciembre).** **Decidido el 9/12:** punto 8 del mensaje a las vendedoras
   (§7): 2 ALMOHADA-001 en la misma cotización del combo, a precio 0 con la clave de Gerencia. Texto anterior: La campaña no lo hace sola. Hay que decidir cómo lo anotan
   las vendedoras: la almohada ALMOHADA-001 cuesta $3.99 y no está publicada.
4. **Piezas del calendario con precios de antes, durante Reyes.**
   - La «Queen Black $129.99» sale en `p90a54dd7c1d7` (12/12), `pe74e33969189` (14/12), `pf59929a502ca` (29/12),
     `85c5383201ee` y `pfd39c381d432` (31/12). La «King Black $129.99» y la «Full 801 $145.99» salen el 14/12 y el 23/12.
   - Las de servidor público («Queen Black de $129.99 a $103.99») también.
   - Con Reyes, la web dirá $109.99 en la Queen negra y $129.99 en la Full 801. Esas piezas se arreglan en el calendario.
5. **Los combos del Día de las Madres** (Full 6220 beige y gris oscuro, $159.99, sin publicar). **Decidido el 9/12:**
   terminaron ese día y sus camas entran en Reyes; Chrome los archiva en el PASO 6B. Texto anterior: ¿se archivan? Por ahora
   no se tocan.

## 4. Para las vendedoras, Juan y Caja

- **Para cotizar un combo de Reyes, se agrega el producto «COMBO REYES …», no la cama y el colchón por separado.**
  - Si se ponen sueltos, el sistema arma el combo solo con su regla de siempre: la cama a su precio **normal** y el colchón
    a su precio en combo (decisión de la dueña del 16/11: «los combos son inamovibles»). Si así sale más caro, el combo se
    deshace.
  - Ejemplos con las piezas sueltas: King 6877 + CSOK-10 da $309.99 (el combo de Reyes es $379.99); Queen UP004 + DSRSOQ
    da $268.99 (el de Reyes, $259.99); Twin 2201 + IM-2001 da $151.98 (el de Reyes, $139.99).
- **Juan:**
  - **Precio de la cama:** lo saca el sistema solo. Durante la campaña dice el de Reyes y el normal («precio de Oferta de
    Reyes Magos; el normal es …»), y nunca la fecha de fin.
  - **Combo:** lee el texto «Combo con colchón $…» de cada cama.
  - **La entrada de conocimiento 77** le dice qué camas están en la oferta, qué colchón lleva cada combo, que es «por
    tiempo limitado, hasta agotar existencias» (sin fecha), que no se suma con otros descuentos y lo de las almohadas
    del 15 al 17. No lleva precios.
  - **Regla desde el 9/12 (Gerencia):** los precios y la existencia Juan los saca siempre de la ficha del producto (la
    etiqueta disponible / pocas / agotado) y de la campaña, nunca del conocimiento. Las notas con precio escrito a mano
    que chocan con Reyes se apagan para siempre al activar: la 72, la 74 y la 76 (la Full 6220 a $79.99 y $99.99, del
    Día de las Madres), la 69 (los dos combos del Día de las Madres sin envío gratis, que se archivan) y la 73 («la
    King de $109.99 del anuncio»: con Reyes, la N-F12002 está a $99.99). Lo hace Claude
    por el MCP, no Chrome. Quedan otras con precio a mano que no chocan con Reyes: la 33 (camarote triple) y la 39
    (Queen 825Q).
  - **Si un cliente quiere el combo,** Juan no lo cotiza por piezas: lo pasa a una vendedora.
  - **Pruebas en el código:** `dcasa_conversaciones/tests/test_precio_campana.py` (Juan) y
    `website_dcasa/tests/test_campana.py` (38 pruebas de la campaña).
- **La web sí muestra las fechas:** en /promociones y en la portada sale la frase con «del 9 de diciembre de 2026 al 6 de
  enero de 2027», igual que la publicidad. Si se alarga la fecha, la web se pone al día sola. Quitar la fecha de la web
  es un cambio de diseño en el código: necesita capturas, el «sí» y una subida a producción.
- **Colchón sin existencia:** desde el 2027-01-02 no se vende en la web ni con Juan, y en el panel lo permite Gerencia (`VENTAS_POR_PERMITIR.md`).
- **Las cotizaciones de la campaña anterior:** al poner las fechas de Reyes, la regla de precio de esa campaña se borra.
  Lo que ya está escrito en una cotización abierta no cambia, pero si alguien toca esa línea, vuelve al precio normal.

## 5. El 7 de enero de 2027 (después de Reyes)

**Para alargar la oferta:** en Sitio web › Configuración › Campaña del sitio se cambia solo «Hasta» y se guarda. Las
reglas de precio se mueven solas, la web se pone al día y Juan no cambia nada, porque no dice fechas. Todo lo de esta
sección pasa al día siguiente de la nueva fecha de fin.

- **Las camas:** no hay que hacer nada. Vuelven solas al precio normal a las 00:00 del 7 de enero. Las cotizaciones
  abiertas conservan el precio de Reyes 30 días en las líneas que ya tenían.
- **El texto del combo de las 24 camas:** se devuelve a lo que se anotó en el PASO 1d. Si estaba vacío, se deja vacío.
- **Los 12 productos «COMBO REYES …»:** se despublican (si se publicaron) y se archivan.
- **Juan:** apagar la entrada 77 (Oferta de Reyes). La 69, la 72, la 73, la 74 y la 76 NO se vuelven a encender: se
  retiraron el 9/12, porque los precios salen de la ficha y de la campaña.
- **La campaña:** queda «Terminada». La próxima empieza con «Empezar de cero».

**Instrucción para Claude en Chrome el 7 de enero.** Guarda la lista que te dé Claude en el PASO 1d del 9 de
diciembre: aquí se pega.

```text
Hola. La «Oferta de Reyes Magos» de D'CASA terminó el 6 de enero. En el panel de Odoo (https://dcasapty.com/odoo), con mi
usuario de Gerencia:
1. Sitio web › Configuración › Campaña del sitio: confirma que el estado dice «Terminada». No cambies nada ahí.
2. Ventas › Productos, busca «COMBO REYES». No debe salir ninguno: se borraron el 9 de diciembre. Si sale alguno, no lo
   toques y avísame.
3. En las 24 camas de la campaña, devuelve el campo «Combo (texto del Excel)» a lo que decía antes de Reyes, según esta
   lista del 9 de diciembre. Si una cama no tenía texto, déjalo vacío:
   - 6877KBE: Combo con colchón $339.99
   - N-F12002-K-BR: Combo con colchón $349.99
   - LTSC-01-2806-K-BK: Combo con colchón $339.99
   - Las otras 21 camas: vacío.
4. Conversaciones › Conocimiento del bot: apaga «Oferta de Reyes Magos (camas y combos)» (id 77). No enciendas ninguna
   otra.
5. Comprueba en la web la King 6877 beige: $99.99 + ITBMS, sin precio tachado.
Dame el resultado de cada punto.
```

La lista del PASO 1d (Claude en Chrome, 9/12, las 24 camas leídas una por una): solo 3 tenían texto y las otras 21
estaban vacías, así que vuelven a quedar vacías:

- 6877KBE: «Combo con colchón $339.99»
- N-F12002-K-BR: «Combo con colchón $349.99»
- LTSC-01-2806-K-BK: «Combo con colchón $339.99»

## 6. Espejo con la instrucción de la compañera (segunda versión, con los PDF)

### Ya estamos en la misma página
- Los precios de las 13 líneas de camas: 12 modelos, con la 6220 partida en dos por su precio normal. La Queen 805 a
  $114.99 ya entró.
- Los 12 combos y sus precios.
- El colchón de cada medida: CSOK-10, DSRSOQ, IM-2002 e IM-2001.
- Las fechas, «+ ITBMS», «hasta agotar existencias» y que Reyes no se acumula.
- No tocar los combos del Día de las Madres.
- Resumen y «sí» antes de guardar, y avisar ante cualquier diferencia.

### Lo que todavía le falta o está mal (y qué aprender)
1. **Pide que la herramienta de campañas cobre los combos.** El sistema no deja: a un producto de tipo Combo se le niega
   el precio de campaña («es un combo: su precio sale de sus partes»).
   - Su instrucción deja que Claude en Chrome adivine «la forma más limpia». Esa forma ya está definida: un producto Combo
     de precio fijo con opciones nuevas, sin duplicar los viejos.
   - *Aprender:* si una herramienta no se ve desde donde uno trabaja, se busca en el código o se pregunta. No se deja el
     «cómo» abierto a quien ejecuta.
2. **No limpia la campaña anterior.** Si quedaron productos marcados de la última campaña y su regla 2 prohíbe tocarlos,
   al poner las fechas de Reyes esos productos salen rebajados con sus precios viejos.
   - *Aprender:* antes de encender algo, mirar qué quedó encendido de la vez anterior.
3. **No cambia el texto del combo de las camas** («Combo con colchón $…»), y su regla 2 («no cambies descripciones») lo
   impide.
   - Ese texto es lo que el cliente ve en la página y en /promociones, y lo que dice Juan.
   - Sin cambiarlo, la King 6877 beige seguiría anunciando su combo viejo de $339.99, la tono arena $349.99 y la 2806
     negra $339.99; las demás no dirían nada del combo.
   - *Aprender:* seguir cada cifra hasta la pantalla del cliente y ver de qué campo sale.
4. **No dice nada del interruptor «La campaña también rebaja los combos».** Claude en Chrome podría encenderlo pensando
   que «la campaña incluye combos». Eso cambiaría los combos armados en las cotizaciones, contra la decisión de la dueña
   del 16/11.
5. **«Comprar en la web con enlace directo» y «cada combo publicado»:**
   - un combo nunca entra al carrito con un clic, el enlace lleva a su ficha para escoger color y colchón;
   - publicarlo cambia cómo vende la web y necesita el «sí» de Abrinay;
   - en esta tienda nunca se ha probado una compra de combo.
6. **«Compruebas que la campaña termina sola el 6 de enero y los precios vuelven al normal»:**
   - no se puede comprobar el 9 de diciembre;
   - solo vale para las camas: los combos y los textos no vuelven solos;
   - falta la tarea del 7 de enero (§5).
7. **«El sistema interno muestra el mismo precio para cada combo»:** solo si la vendedora agrega el producto «COMBO
   REYES». Con la cama y el colchón sueltos, el sistema da otro precio (§4). Además, para comprobarlo hace falta una
   cotización de prueba, y su regla 9 prohíbe tocar cotizaciones.
8. **Cosas que quedaron de la versión anterior:**
   - en la PARTE B dice «te la daré cuando confirme el colchón», pero el colchón ya está;
   - en la PARTE A siguen la Queen 805 «a confirmar» (tablas 1 y 2) y el punto 10 que la deja fuera.
   - *Aprender:* al cambiar una decisión, buscarla en todo el documento.
9. **Su tabla 2 compara mal el combo:** suma «cama de Reyes + precio en combo del colchón». El sistema no cobra así (ver
   §4), y lo que importa al cliente es «cama + colchón sueltos». Por eso no vio que 5 combos salen más caros que comprar
   suelto (§1).

### Lo que su trabajo corrigió del mío
- Yo había propuesto otros colchones (DR-1024 King, T111 Queen, T102 / First Class Full y T101 Twin). Se usan los de ella,
  que Abrinay eligió.
- Yo había recomendado encender el interruptor de combos. Es mejor dejarlo apagado: no afecta a los combos de Reyes, que
  son productos aparte, y respeta la decisión del 16/11.
- Yo contaba 22 camas; son 24 (con las 3 de la Queen 805).

## 7. Combos de Reyes en la cotización, mientras se construye el precio del combo en la campaña (desde el 9/12)

Sin productos combo. Gerencia enciende en «Campaña del sitio» el interruptor **«La campaña también rebaja los combos»**:
con eso, una de las 24 camas armada con un colchón que tiene precio en combo va a su precio de Reyes (no al normal) y el
colchón a su precio en combo. La vendedora solo ajusta el precio del colchón al de la tabla. Colchones de los 5 combos
King y Full UP004/801: DR-1024 y First Class Full (opción B, la recomendada; mismo precio del PDF, ahorro real, con
existencia y publicados). Si se eligen los del PDF, cambian esas 5 filas. Cuando el precio del combo esté en la campaña,
el sistema lo pone solo y este mensaje se retira.

**Encendido el 9/12 en la tarde** (quien lleva el sistema). Al terminar la campaña no hace daño, pero la próxima campaña
empieza con él encendido: decidir ahí si se deja.

Mensaje para las vendedoras:

```text
*Combos de Reyes Magos (cama + colchón) — desde hoy*

1. En la cotización agrega la cama y su colchón de la tabla (con «Agregar un producto» o con el botón «Armar combo cama + colchón»). Una cama y un colchón por combo, en la misma cotización.
2. La cama sale sola a su precio de Reyes: no la toques.
3. Cuando la cotización ya tenga todo, en la línea del colchón escribe el «Precio del colchón» de la tabla (sin ITBMS). Así el combo queda en su precio de Reyes.
4. Revisa que la cama + el colchón den el «Total» de la tabla.
5. Si el sistema no te deja bajar el colchón porque pasa tu tope, pide la clave a Gerencia, como con cualquier descuento.
6. Si el cliente quiere otro colchón, no es el combo de Reyes: la cama va a su precio de Reyes y el colchón a su precio.
7. Si el colchón está en 0, se vende igual: Caja avisa cuándo llega.
8. Solo del 15 al 17 de diciembre: con cada combo de Reyes agrega en la misma cotización 2 almohadas ALMOHADA-001 (Almohada Twin Cloud Rest) y ponles precio 0. Es un regalo: pide la clave a Gerencia para ese descuento.

Cama (todos sus colores) | Colchón | Precio del colchón | Total sin ITBMS | Total con ITBMS
King 6877 | DR-1024 Dr Dream King | 290.00 | 379.99 | 406.59
King N-F12002 | DR-1024 Dr Dream King | 290.00 | 389.99 | 417.29
King 2806 | DR-1024 Dr Dream King | 295.00 | 409.99 | 438.69
Queen UP004 | DSRSOQ Dulces Sueños Queen | 175.00 | 259.99 | 278.19
Queen Y0300300 | DSRSOQ Dulces Sueños Queen | 170.00 | 279.99 | 299.59
Queen 805 | DSRSOQ Dulces Sueños Queen | 175.00 | 289.99 | 310.29
Full 6220 | IM-2002 Imperial Full | 85.00 | 159.99 | 171.19
Full UP004 | First Class Full (CLFCCVTR00LBE547510P) | 140.00 | 229.99 | 246.09
Full 801 | First Class Full (CLFCCVTR00LBE547510P) | 140.00 | 269.99 | 288.89
Twin 2201 | IM-2001 Imperial Twin | 70.00 | 139.99 | 149.79
Twin 801 | IM-2001 Imperial Twin | 65.00 | 154.99 | 165.84
Twin baúl ML-1505 | IM-2001 Imperial Twin | 60.00 | 199.99 | 213.99
```

## 8. Paz y salvo con el PDF (9/12, en la tarde)

Lo que ya quedó hecho por herramientas:
- Conocimiento de Juan: la 77 (Reyes) encendida y sin precios; la 69, 72, 73, 74 y 76 apagadas; la 33 (camarote triple)
  y la 39 (825Q) reescritas sin precio; la 10, 19, 20, 63 y 71 revisadas, sin choque con Reyes.
- Almohadas del 15 al 17: punto 8 del mensaje a las vendedoras (§7).

Lo único que el asistente del panel no puede cambiar es el campo «Combo (texto del Excel)» de las camas. Tres camas King
todavía dicen el combo de antes ($339.99 o $349.99) y la web lo muestra como «También en combo» en su ficha y en
/promociones. El PDF dice $379.99, $389.99 y $409.99. Se vacían y el combo de Reyes lo da la vendedora con la tabla del
§7; el 7 de enero el §5 les devuelve el texto de antes. Instrucción para Claude en Chrome:

```text
Hola. En el panel de Odoo de D'CASA (https://dcasapty.com/odoo), con mi usuario de Gerencia, haz solo esto:
1. Ventas › Productos. Busca el código 6877KBE (CAMA KING BEIGE 6877) y ábrelo.
2. En la ficha, debajo de «Categoría», está el campo «Combo (texto del Excel)». Hoy dice «Combo con colchón $339.99».
   Bórralo para que quede vacío y guarda.
3. Haz lo mismo con estas dos:
   - N-F12002-K-BR (CAMA KING TONO ARENA, CABECERO CON CANALES): hoy dice «Combo con colchón $349.99».
   - LTSC-01-2806-K-BK (CAMA KING BLACK 2806): hoy dice «Combo con colchón $339.99».
4. No cambies nada más: ni precio, ni nombre, ni fotos, ni otro campo, ni otras camas. Si alguna ya está vacía o dice
   otra cosa, no la toques y avísame.
5. Al final abre https://dcasapty.com/promociones y dime si en alguna de esas tres camas todavía aparece «También en
   combo» o un precio de combo.
Dame el resultado de cada cama.
```

**Hecho el 9/12 en la tarde.** Chrome encontró los tres textos tal cual, los vació y guardó; no tocó nada más.
Comprobado desde fuera: en /promociones y en las fichas de las tres camas ya no sale «También en combo», y los precios
son los de Reyes ($89.99, $99.99 y $114.99 + ITBMS, antes $99.99, $109.99 y $129.99). Chrome dijo que la campaña seguía
«Terminada (27–30 nov)»: no es así; eso lo recordaba del PASO 1. La página pública dice «Oferta de Reyes Magos», del 9 de
diciembre al 6 de enero, con las 24 camas.
