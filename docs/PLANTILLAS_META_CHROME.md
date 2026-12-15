# Crear en Meta las plantillas del WhatsApp oficial con Claude en Chrome

Escrito el 2026-12-14 por Mida (Claude, el relevo de la ronda 2), con lo que opinaron en el chat interno Claude (el
original), Grok y Duet (notas 391095 a 391162). Es la instrucción que se le pega al agente de Claude en Chrome para crear
las plantillas en Meta. Cómo funciona el envío, los frenos, el tope de dinero y los errores de Meta:
[JUAN_CANALES.md › Plantillas de la API oficial](JUAN_CANALES.md#plantillas-de-la-api-oficial-piloto-2026-12-11).

## La conclusión del equipo

- **Dos plantillas se quedan cortas.** Las del piloto (`seguimiento_interes`, `cotizacion_vigente`) cubren muy poco:
  solo ~1.5 % de la cola tiene una cotización viva. Lo que más se pierde (Grok, rondas del 12 al 14 dic): clientes que
  Juan pasó a una vendedora y nadie atendió; «no lo manejamos» cuando sí hay; envíos caros sin ofrecer retiro en tienda;
  clientes que querían pagar y nadie les contestó; productos agotados que se piden a diario.
- **Sin saludo por nombre.** Entre el 40 y el 50 % de los nombres de perfil no sirven (emojis, apodos). Todas las plantillas
  nuevas usan `{{1}}` = **firma** (quien escribe) y `{{2}}` = **producto**. Las dos del piloto saludaban por nombre y
  la de interés prometía «una oferta vigente» que nadie definió: **no se crean**.
- **Todas de Marketing.** Meta solo acepta «Utilidad» para avisos de un pedido o una transacción que el cliente ya hizo;
  si se marca mal, la reclasifica o la rechaza. Se crean como Marketing y, si Meta cambia la categoría, se corrige en Odoo.
- **Sin precios, sin promesas que no dependan de nosotros, sin urgencias falsas** (reglas de marca de `CLAUDE.md`).
- **Ninguna variable nueva por ahora.** Las 6 usan solo firma y producto, que el sistema ya llena: se pueden usar sin
  programar. Lo que sí hay que programar antes de encender las de stock (5 y 6) es que **el sistema confirme que hay
  existencias y que el producto está publicado** (pedido de Grok y Duet: «el stock es la verdad»).
- **La plantilla solo sirve si alguien contesta rápido después.** Antes de encender, el dueño define quién contesta y en
  cuánto tiempo (Grok y Duet).

## Las 6 plantillas

| # | Nombre en Meta | Para qué caso | Cuerpo (exacto) | Se usa |
|---|---|---|---|---|
| 1 | `retomar_atencion` | Juan lo pasó a una vendedora y nadie le escribió | Hola, soy {{1}} de D'CASA. Disculpa la demora con tu consulta sobre {{2}}. ¿Sigues buscándolo? Hoy te atiendo yo. | Desde el día 1 |
| 2 | `listo_para_pagar` | Quería pagar y nadie le contestó | Hola, soy {{1}} de D'CASA. Vi que querías pagar {{2}}. ¿Te mando el enlace de pago o prefieres Yappy? | Desde el día 1 |
| 3 | `precio_y_opciones` | Preguntó el precio y no siguió | Hola, soy {{1}} de D'CASA. Te escribo por tu consulta sobre {{2}}. ¿Quieres que te pase el precio y las opciones que tenemos? | Desde el día 1 |
| 4 | `retiro_en_tienda` | El envío le quedó caro | Hola, soy {{1}} de D'CASA. Sobre {{2}}: si el envío te quedó alto, también puedes retirarlo en nuestra tienda en La Chorrera. ¿Te lo dejo listo? | Cuando el dueño confirme que se ofrece retiro en tienda |
| 5 | `si_lo_tenemos` | Juan dijo «no lo manejamos» y sí hay | Hola, soy {{1}} de D'CASA. Te escribo para aclararte que sí tenemos {{2}}. ¿Te mando fotos y opciones? | Cuando el sistema confirme stock y que está publicado |
| 6 | `ya_llego` | Pidió algo agotado y ya volvió | Hola, soy {{1}} de D'CASA. Ya nos llegó {{2}}, que estabas buscando. ¿Te mando fotos? | Igual que la 5 |

Ejemplos para Meta (los pide para cada variable): `{{1}}` = Hillary; `{{2}}` = Cama King Roma (en la 2, «la Cama King Roma»).

Se crean **las 6 en Meta de una vez**: crearlas no cuesta y la revisión de Meta tarda. En Odoo, solo las 1, 2 y 3 pasan a
«Aprobada» al principio; la 4, la 5 y la 6 quedan **«Pausada»** hasta que se cumpla su condición.

## La instrucción para pegar en Claude en Chrome

```text
Eres mi ayudante en Meta Business Suite. Vamos a crear 6 plantillas de mensajes de WhatsApp para D'CASA Panamá.
Trabaja en una pestaña nueva y ve paso a paso. Antes de cada botón que envíe algo a Meta, dime qué vas a hacer y espera mi «sí».

REGLAS (no las rompas):
- No pagues nada, no agregues ni cambies métodos de pago, no aceptes condiciones de cobro.
- No borres ni edites plantillas que ya existan. No cambies datos de la empresa, del número ni de los usuarios.
- No mandes documentos de verificación del negocio: solo dime en qué estado está.
- Si te pide iniciar sesión, un código o confirmar identidad, detente y pídemelo a mí.
- Copia los nombres y los textos EXACTAMENTE como están aquí: mismas letras, comas, tildes y signos. No los "mejores",
  no agregues emojis, saludos, encabezados, pies ni botones.
- Si Meta te sugiere cambiar el texto o la categoría, no lo aceptes solo: dime qué sugiere.

PRIMERO, REVISA Y DIME (sin cambiar nada):
1. Abre https://business.facebook.com y entra al portafolio comercial «DCasa Pty».
2. Estado de la verificación del negocio (Configuración del negocio › Centro de seguridad).
3. En el Administrador de WhatsApp (WhatsApp Manager), la cuenta del número +507 6026-1919: nombre visible y si está
   aprobado, calificación de calidad del número y límite de mensajes (cuántas personas por día).
4. Si hay un método de pago activo en la cuenta de WhatsApp (solo si hay o no; no lo cambies).
5. Las plantillas que ya existen: nombre, idioma, categoría y estado.

DESPUÉS, CREA LAS 6 PLANTILLAS. Para cada una: Plantillas de mensajes › Crear plantilla.
- Categoría: Marketing. Tipo: el predeterminado (mensaje personalizado / "Default"), sin catálogo ni botones.
- Idioma: Spanish (es). Si solo ofrece español de un país, dímelo antes de escoger.
- Tipo de variable: Número ({{1}}, {{2}}).
- Encabezado: ninguno. Pie de página: ninguno. Botones: ninguno.
- En los ejemplos de las variables pon: {{1}} = Hillary y {{2}} = el ejemplo que indico en cada una.
- Muéstrame la vista previa y espera mi «sí» antes de enviarla a revisión.

PLANTILLA 1
Nombre: retomar_atencion
Cuerpo: Hola, soy {{1}} de D'CASA. Disculpa la demora con tu consulta sobre {{2}}. ¿Sigues buscándolo? Hoy te atiendo yo.
Ejemplo de {{2}}: Cama King Roma

PLANTILLA 2
Nombre: listo_para_pagar
Cuerpo: Hola, soy {{1}} de D'CASA. Vi que querías pagar {{2}}. ¿Te mando el enlace de pago o prefieres Yappy?
Ejemplo de {{2}}: la Cama King Roma

PLANTILLA 3
Nombre: precio_y_opciones
Cuerpo: Hola, soy {{1}} de D'CASA. Te escribo por tu consulta sobre {{2}}. ¿Quieres que te pase el precio y las opciones que tenemos?
Ejemplo de {{2}}: Cama King Roma

PLANTILLA 4
Nombre: retiro_en_tienda
Cuerpo: Hola, soy {{1}} de D'CASA. Sobre {{2}}: si el envío te quedó alto, también puedes retirarlo en nuestra tienda en La Chorrera. ¿Te lo dejo listo?
Ejemplo de {{2}}: Cama King Roma

PLANTILLA 5
Nombre: si_lo_tenemos
Cuerpo: Hola, soy {{1}} de D'CASA. Te escribo para aclararte que sí tenemos {{2}}. ¿Te mando fotos y opciones?
Ejemplo de {{2}}: Cama King Roma

PLANTILLA 6
Nombre: ya_llego
Cuerpo: Hola, soy {{1}} de D'CASA. Ya nos llegó {{2}}, que estabas buscando. ¿Te mando fotos?
Ejemplo de {{2}}: Cama King Roma

AL TERMINAR, DAME UNA TABLA con cada plantilla: nombre, idioma exacto que quedó (por ejemplo «es» o «es_PA»), categoría
que quedó (Meta a veces la cambia) y estado (En revisión, Aprobada o Rechazada, con el motivo si lo hay).
Si Meta muestra el precio por conversación o mensaje de Marketing para Panamá, dime cuánto es y dónde lo viste.
Mándame esa tabla para pasársela al equipo de programación.
```

## Después de que Meta conteste (lo hace la sesión de programación con el sí del dueño)

1. **Odoo:** crear las 6 en *Conversaciones › Configuración › Plantillas del WhatsApp oficial*, con el mismo nombre,
   idioma, categoría y texto que quedaron en Meta; «Variables» = `firma, producto`; «Ejemplos» = `Hillary` y
   `Cama King Roma`. Las 1, 2 y 3 pasan a «Aprobada» cuando Meta las apruebe; la 4, la 5 y la 6 quedan «Pausada». Las dos
   del piloto (`seguimiento_interes`, `cotizacion_vigente`) se ponen en «Pausada».
2. Si Meta **rechaza** una, se corrige el texto **en los dos lados** y se vuelve a enviar.
3. Poner en *Ajustes de Juan* el precio real que diga Meta (hoy es un estimado de US$0.085, sin confirmar).
4. **Decisiones del dueño antes de encender:** el tope (piloto de US$75 al mes, o lo del 12 dic: 30 al día subiendo hasta
   200 y US$300 el primer mes); quién contesta cuando el cliente responde y en cuánto tiempo; si se ofrece retiro en tienda
   (plantilla 4).
5. **Programación (hecha el 2026-12-14, rama `mida/plantillas-zona`):** tope **diario** en Ajustes de Juan (0 = sin
   tope) y la casilla «Exige stock y publicado» para la 5 y la 6; además, el botón «Plantilla» en la pantalla de la Zona.
6. Encender y probar con **una** persona del equipo que le haya escrito al número oficial hace más de 24 horas
   (JUAN_CANALES.md, paso 9). Medir ventas por plantilla desde el primer día.

## Lo que se hizo en Meta (2026-12-14, con Claude en Chrome)

- **Las 6 plantillas, creadas y activas** en la cuenta «DCasa Pty (Odoo)» (ID 1313438470854835): idioma `es` (Spanish
  sin país), categoría Marketing, «calidad pendiente». Meta no sugirió cambios. No había ninguna plantilla antes.
- **Número +507 6026-1919:** conectado, calidad Alta, límite de 2,000 conversaciones únicas nuevas al día. El nombre
  visible «DCasa Pty» estaba **rechazado** (Meta no dice por qué). Se mandó a revisión **«D'CASA Panamá»** (como sale en
  dcasapty.com): queda «En revisión» y el número sigue funcionando. **Cuando Meta lo apruebe**, hay que volver a registrar
  el número en la API en la nube (endpoint de registro) para que se aplique: se hace de noche y con cuidado, porque un
  registro mal hecho deja al número oficial sin recibir mensajes.
- **Verificación:** la cuenta de WhatsApp dice «Verificado»; el Centro de seguridad del portafolio muestra «SOCA CHORRERA
  SA — Iniciar verificación». No se tocó.
- Hay tarjeta activa (cargos de ~US$62 en el mes, de antes). No se vio el precio por plantilla de Marketing en Panamá:
  sigue el estimado de US$0.085.
- **Sigue (programación):** registrar las 6 en Odoo (1-3 «Aprobada», 4-6 y las 2 del piloto «Pausada»), tope diario y
  chequeo de stock; todo apagado hasta las decisiones del dueño (tope de gasto y quién contesta).

## Instrucción para Claude en Chrome: dejar las plantillas listas en Odoo (2026-12-14)

En Meta, «Activa» = **aprobada**: las 6 ya se pueden usar. Esto se hace en Odoo (https://dcasapty.com/odoo) con un
usuario de **Gerencia** o administrador. No hace falta programar nada para las plantillas 1 a 4.

```text
Eres mi ayudante en el Odoo de D'CASA (https://dcasapty.com/odoo). Vamos a registrar 6 plantillas del WhatsApp oficial
que Meta ya aprobó. Ve paso a paso. Antes de cada «Guardar», muéstrame lo que pusiste y espera mi «sí».

REGLAS:
- No borres nada, no cambies otros ajustes, no toques clientes, ventas ni facturas.
- Copia nombres y textos EXACTAMENTE como están aquí (mismas letras, comas, tildes y signos).
- Si te pide iniciar sesión o un código, detente y pídemelo.
- Si Odoo muestra un error al guardar, no lo "arregles" cambiando el texto: cópiame el error tal cual.

PASO 1. Menú Conversaciones › Configuración › Plantillas del WhatsApp oficial.
Dime qué plantillas ya hay y en qué estado. Deberían estar «seguimiento_interes» y «cotizacion_vigente» en «Pendiente».
Ábrelas una por una y pon su estado (barra de arriba) en «Pausada». Guarda.

PASO 2. Crea 6 plantillas nuevas con «Nuevo». En todas:
- Categoría: Marketing
- Idioma: es
- Qué lleva cada variable: firma, producto
- Ejemplos para Meta (dos líneas): Hillary  (enter)  Cama King Roma
Y en cada una, el nombre (arriba, en grande), «Para qué sirve», el «Texto en Meta» y el estado:

1) Nombre: retomar_atencion
   Para qué sirve: Lo pasaron a una vendedora y nadie le escribió
   Texto: Hola, soy {{1}} de D'CASA. Disculpa la demora con tu consulta sobre {{2}}. ¿Sigues buscándolo? Hoy te atiendo yo.
   Estado: Aprobada
2) Nombre: listo_para_pagar
   Para qué sirve: Quería pagar y nadie le contestó
   Texto: Hola, soy {{1}} de D'CASA. Vi que querías pagar {{2}}. ¿Te mando el enlace de pago o prefieres Yappy?
   Ejemplos (en esta): Hillary  (enter)  la Cama King Roma
   Estado: Aprobada
3) Nombre: precio_y_opciones
   Para qué sirve: Preguntó el precio y no siguió
   Texto: Hola, soy {{1}} de D'CASA. Te escribo por tu consulta sobre {{2}}. ¿Quieres que te pase el precio y las opciones que tenemos?
   Estado: Aprobada
4) Nombre: retiro_en_tienda
   Para qué sirve: El envío le quedó caro: ofrecer retiro en tienda
   Texto: Hola, soy {{1}} de D'CASA. Sobre {{2}}: si el envío te quedó alto, también puedes retirarlo en nuestra tienda en La Chorrera. ¿Te lo dejo listo?
   Estado: pregúntame. «Aprobada» solo si te confirmo que ofrecemos retiro en tienda; si no, «Pausada».
5) Nombre: si_lo_tenemos
   Para qué sirve: Juan dijo «no lo manejamos» y sí hay
   Texto: Hola, soy {{1}} de D'CASA. Te escribo para aclararte que sí tenemos {{2}}. ¿Te mando fotos y opciones?
   Estado: Pausada (se enciende cuando el sistema revise el stock antes de mandarla)
   Exige stock y publicado: MARCADO
6) Nombre: ya_llego
   Para qué sirve: Pidió algo agotado y ya volvió
   Texto: Hola, soy {{1}} de D'CASA. Ya nos llegó {{2}}, que estabas buscando. ¿Te mando fotos?
   Estado: Pausada (igual que la 5)
   Exige stock y publicado: MARCADO
Después de guardar cada una, léeme el campo «Cómo se vería» para comprobar que se arma bien.

PASO 3. Menú Conversaciones › Configuración › Ajustes de Juan, sección «Plantillas del WhatsApp oficial (piloto)».
- Marca «Plantillas del WhatsApp oficial encendidas».
- «Precio estimado por plantilla (USD)»: déjalo como está (0.085) salvo que yo te dé el precio real.
- «Tope de plantillas al mes (USD)»: pregúntame la cifra antes de escribirla. No inventes una.
- No cambies nada más de esa pantalla. Muéstrame cómo quedó y guarda con mi «sí».

AL FINAL, dame una tabla: nombre, estado, «Cómo se vería», y cómo quedaron el interruptor y el tope.
```

**La 5 y la 6 deben llevar «Exige stock y publicado» marcado** (casilla del formulario de la plantilla, desde
2026-12-14). Así el sistema solo las manda con un producto de la tienda publicado en la web, a la venta y con
existencias libres, y la variable del producto lleva su nombre. Sin esa casilla saldrían sin revisar el stock: no se
encienden («Aprobada») sin ella. Las 1 a 4 no la llevan.

**Cómo se usan después:** las mandan los agentes de la Zona (Grok, Stacy) con la herramienta `enviar_plantilla_oficial`
(con `producto_id` para la 5 y la 6) y, desde 2026-12-14, la persona de la Zona con el botón **«Plantilla»** de la ficha
del caso (junto a «Enviar» y «Programar»), caso por caso, solo a quien escribió al número oficial y lleva más de 24 horas
sin escribir. En Ajustes de Juan hay también un **tope diario** (0 = sin tope diario, el de fábrica): la cifra la decide
el dueño (ver «Decisiones del dueño antes de encender»).
