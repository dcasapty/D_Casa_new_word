# Socios D'CASA — puntos y referidos (`dcasa_socios`)

El programa que diseñó Abrinay en
[`abrinay1997-stack/DCasa-Referidos`](https://github.com/abrinay1997-stack/DCasa-Referidos),
llevado **dentro de Odoo** para que haya un solo sistema. Se conservaron sus reglas
de negocio y sus defensas antifraude. Lo que aporta Odoo es que las ventas ya no
se teclean dos veces.

> **Vendedores.** Quien vende por su cuenta (empleado o de afuera) tiene un programa aparte, con código
> `VEN…`, puntos propios y una colmena de un solo nivel; ver [VENDEDORES.md](VENDEDORES.md). Convive con
> este: el cliente sigue ganando sus puntos de Socios y el vendedor es la misma ficha.

## Qué se tomó de cada lado

| De DCasa-Referidos (Abrinay) | De la integración con Odoo |
|---|---|
| Economía en [`data/puntos.json`](../addons/dcasa_socios/data/puntos.json), versionada en git (copia literal, versión 2 aprobada el 2026-09-22) | La **factura pagada suma puntos sola** (`_invoice_paid_hook`): no hay "cargar compra" a mano |
| Libro mayor inmutable: el saldo es la suma de asientos, las correcciones son asientos contrarios con motivo | Nota de crédito total / cancelación / factura a borrador → **anula la compra** y deshace el referido; nota parcial → descuenta la parte proporcional |
| Un cliente y un socio son **la misma ficha** (aquí: el contacto de Odoo), con el celular como llave única | El código y los puntos **impresos en la factura** |
| Referido pagado con la **primera compra que da puntos**, nunca al registrarse (la misión de registrarse es aparte y no se suma con el bono de invitado); padrino escrito una sola vez; topes de 50 invitados y 5.000 puntos al mes; un tope nunca hace fallar la venta | Link `/r/CÓDIGO` y `?ref=CÓDIGO` en cualquier página; el carrito web y la cotización proponen el padrino (buscable por código) |
| Canjes con código de 72 h; puntos reservados al pedir; un pendiente por premio; stock; se devuelven al vencer o cancelar | Los premios de descuento se **cobran dentro de la venta** («Cobrar premio»): el importe lo pone el premio y el código se sella al confirmar. En la tienda web, el socio los aplica él mismo en el carrito («Usar mis puntos») y el pedido cancelado los devuelve solo |
| Cumpleaños automático (hora de Panamá, una vez al año, con compra previa) | Reportes con pivotes y gráficos de Odoo: puntos por vendedora, pasivo del programa, canjes por premio |
| App del socio con **celular + PIN** (sin correo), candado 5 fallos → 15 min, 10 → 24 h (la cuenta se borra sola tras un día sin fallar), PIN con pimienta fuera de la base, mensajes que no revelan quién es cliente | Menú **Socios** propio para las vendedoras; ficha del socio como pestaña del contacto |
| Reclamar una ficha con puntos exige el código de la factura (desde el 2026-10-16, también una ficha con compras aunque tenga 0 puntos: ver [Mi cuenta](#mi-cuenta); desde el 2026-12-03, también la de un vendedor del programa y la que tenga cualquier asiento en el libro) | Compra manual solo para facturas del sistema anterior (transición) |
| Términos generados desde las reglas reales (Ley 81 de 2019) | |

## Cómo se usa

**En la tienda:** la vendedora factura como siempre. Cuando la factura queda pagada:
- el cliente suma puntos;
- si es su primera compra y alguien lo invitó, el padrino gana 500 y el cliente 250.

Si el cliente llegó invitado, en la cotización se llena **Invitado por** con el
código `DCA…` o el nombre del padrino.

**El cliente:**
1. Entra a `dcasapty.com/socios` y se registra con su celular y un PIN.
2. Si ya compró, escribe el código de socio impreso en su factura para reclamar sus puntos.
3. Ve su saldo, invita por WhatsApp o con su QR, pide premios y ve su actividad en **Mi cuenta**
   (`/mi-cuenta/puntos`), junto con sus compras y lo que le falta pagar (ver [Mi cuenta](#mi-cuenta)).

**Misiones** (desde el 2026-12-02; ver [Misiones](#misiones)): puntos extra por registrarse, por completar los datos
(correo verificado y cumpleaños) y por dejar una reseña que se publica. Se ven enseguida y se usan después de la primera
compra que sume puntos.

**Premios** (desde el 2026-12-03 son fáciles de poner y de canjear; el paso a paso está en
[Cómo poner un premio](#cómo-poner-un-premio) y [Cómo canjea el cliente](#cómo-canjea-el-cliente)):
- **De descuento:** en la cotización se pulsa **Cobrar premio**; salen los descuentos que ese cliente tiene pedidos
  para elegirlo con un toque (o se escribe el código que enseña).
- **De producto:** se entregan desde *Socios → Canjes*, con el botón **Entregar** de la misma fila.
- **Catálogo público** en `dcasapty.com/socios/premios`: los premios que Gerencia arma en
  *Socios → Configuración → Premios*, en pestañas por nivel («Hasta N pts») y con candado en los que el socio todavía
  no alcanza. «Pedir» crea el canje de siempre (código de 72 h, puntos reservados) y lleva a su **ticket**.
- **Premio de ejemplo** (decisión de la dueña, 03/10/2026): «Dos almohadas» por 400 puntos, de
  producto, ligado a `ALMOHADA001` × 2 si ese producto ya está en la base (si no, sin producto). Se crea
  una sola vez desde `data/premios_data.xml`; Gerencia lo edita o lo pausa y no vuelve a aparecer.
- **El mínimo para canjear** (`canje.saldoMinimoParaCanjear` de `puntos.json`) frena solo los **descuentos**: un
  premio de producto pide los puntos que decida Gerencia (decisión del 2026-10-03). Un descuento que pida menos del
  mínimo no lo podría pedir nadie: el asistente no deja crearlo y el catálogo no lo enseña.

**En la tienda web (puntos en el carrito):**
- Un socio **con cuenta de la tienda** (usuario del portal; la misma ficha `res.partner`, llave =
  celular) ve en el carrito el paso **Usar mis puntos**. Elegir un premio de descuento del catálogo
  pide el canje (reserva los puntos) y lo aplica a la orden como una línea negativa; si lo quita, o si
  el carrito baja del valor del premio, o si el código vence, los puntos vuelven con un asiento contrario.
- Si el pedido se cancela (aun confirmado), el canje se cierra y los puntos vuelven con el motivo
  «Se canceló el pedido …», **salvo que el premio ya se haya cobrado en una factura publicada** (ver
  [Lo que cerró la auditoría del dinero](#lo-que-cerró-la-auditoría-del-dinero-2026-12-03)). La línea del premio no se
  cambia: se usa una vez o se quita.
- **Un premio nunca puede salirle al cliente más caro que su descuento** (la dueña, 2026-11-17). La línea del premio
  baja la compra medida (decisión M6), así que podía tirarla por debajo del mínimo de la **promoción de envío** y
  hacerle perder el envío gratis: carrito de $205 sin ITBMS, premio de $10 → la compra queda en $195.65 (la línea
  rebaja la base sin impuesto, $9.35, no los $10 de su cara), la promoción se borra y paga $45 de envío. **Gastaba
  puntos para pagar más.** Ahora, antes de canjear, se compara lo que pagaría de envío con lo que le descuenta el
  premio: si **iguala o pasa**, se le avisa con las dos cifras y **no se canjea** (sus puntos no se mueven, porque el
  canje ni se pide); si el premio descuenta **más** de lo que perdería, se deja, porque ahí sí sale ganando. La guarda
  vive en `dcasa.canje._aplicar_en_venta`, por donde pasan los dos caminos, así que el **mostrador** («Cobrar premio»)
  también avisa y no cobra; ahí el código ya está pedido y **sigue valiendo** para otra compra.
- Y si el carrito cambia **después** de canjear y el premio pasa a costarle la promoción, los puntos vuelven antes de
  enseñarle o cobrarle el carrito. Al quitar un premio —lo quite el sistema o el socio con «Quitar»— la promoción del
  envío **se vuelve a ofrecer** (`_dcasa_promocion_volver_a_ofrecer`): el sincronizador de envíos solo quita esa
  línea, nunca la repone, así que sin eso el socio quedaba sin puntos **y** pagando el envío. Vuelve con la promoción
  de **hoy**: si terminó entre el canje y la devolución, no vuelve (sumar el envío después de que terminó no la da), y
  si lo que se había perdido eran términos ya prometidos de una promoción vencida o cambiada, esos no vuelven.
- Parámetro `dcasa_socios.puntos_en_carrito` (Ajustes → Ventas → *Socios: puntos en el carrito web*):
  `premios` (por defecto: solo los premios del catálogo) o `todo` (además, el socio elige cuántos puntos
  usar contra cualquier producto; el descuento sale de `canje.puntosPorDolar` en `puntos.json`,
  redondeado hacia abajo al centavo, respetando `saldoMinimoParaCanjear`). Los dos modos están probados.
  **Decisión de la dueña (03/10/2026): el canje es SOLO por premios que define el administrador**, así
  que se queda en `premios`; `todo` existe y está probado, pero no está activo.
- La compra web suma puntos **solo cuando su factura queda pagada**, como cualquier otra, y sobre lo
  que de verdad pagó (ya con el premio descontado).

**Cuenta unificada:**
- El usuario de la tienda entra a **Mi cuenta** (`/mi-cuenta`; su `/my` lleva ahí) y ve su saldo, premios por
  recoger e invitados junto con sus compras. `/socios` reconoce su sesión sin pedir PIN si su ficha ya es socio.
- Si tiene celular de Panamá pero todavía no entró al programa, `/socios` le invita a **activar sus
  puntos** eligiendo un PIN (misma ficha; no se le pide el código de la factura porque la sesión de la
  tienda ya prueba quién es). Si su celular ya es la llave de otra ficha, se le manda a entrar con PIN.
- Quien solo tiene sesión por PIN (sin cuenta de la tienda) ve en el carrito su saldo y cómo usarlo:
  entrar con su cuenta de la tienda o pedir un premio y dictar el código al coordinar el pedido.

## Cuando un cliente no puede entrar

Para el mostrador (**Socios › Atender a un socio**, lo primero del menú; desde el 2026-12-03):

1. Pídele su **celular** y escríbelo arriba (con guion, con espacios o con +507, como te lo dicte). Sale su tarjeta:
   quién es, si está en el programa, si tiene PIN, si está bloqueado, sus puntos y los que puede usar.
2. Si dice «No está en el programa», toca **Afiliar**. Si no sale nadie, escribe su nombre y toca **Crear ficha y afiliar**.
3. Toca **Dar acceso** (o **Restablecer PIN**) y elige **Por correo**: le llega el enlace a su correo verificado. Si no
   tiene correo verificado, pídele a **Gerencia** que se lo dé **Por WhatsApp** (se abre WhatsApp con el mensaje listo para
   su celular; solo toca enviar) o con un código; o que el cliente entre desde su celular a `dcasapty.com/mi-cuenta` y toque
   «¿Olvidaste tu PIN?» (necesita un correo verificado).
4. El cliente abre el enlace en su celular y **elige su PIN él mismo** (vale 30 minutos y sirve una vez). Tú nunca ves
   ni eliges un PIN.
5. Si salió «Bloqueada», toca **Desbloquear**. Para corregir puntos, **Ajustar puntos** (solo Gerencia: dile el nombre,
   cuántos puntos y por qué). Todo queda anotado en la ficha del cliente con tu nombre.

**Y el cliente solo, desde su celular:** en `dcasapty.com/mi-cuenta` toca **«¿Olvidaste tu PIN?»**, escribe su celular y
le llega un enlace a su **correo verificado** para elegir un PIN nuevo. Si no tiene correo verificado, la página se lo
dice sin delatar a nadie («si ese celular tiene un correo verificado…») y le ofrece WhatsApp o pasar por la tienda.

Lo que hay que saber (para Gerencia y para quien programa):

- **Nadie del equipo ve ni elige un PIN.** Sale un enlace (o un código) de un solo uso y con vencimiento; el PIN lo
  elige el cliente. El enlace solo sale hacia lo que ya es suyo: el **WhatsApp de su celular del programa** o su **correo
  verificado**. El **código para dictar** en el mostrador (8 números, 15 minutos) lo genera **solo Gerencia**: con el
  código y el celular cualquiera le pondría PIN a la cuenta de otro. **El WhatsApp también es solo de Gerencia**
  (revisión adversarial, 2026-12-04): el enlace de un solo uso vuelve al navegador de quien atiende para abrir WhatsApp, y
  con él cualquiera del equipo elegiría el PIN de cualquier socio; se exige en el servidor, no solo en la pantalla. Por
  correo el enlace sale del servidor al buzón del cliente y nunca vuelve al navegador.
- **Quién puede:** vendedora, Caja y Gerencia buscan, afilian, desbloquean, reenvían la verificación del correo y dan
  acceso **por correo** (al correo verificado). Solo Gerencia: dar acceso por **WhatsApp** o con **código**, ajustar puntos
  y **«Cambió de número»** (le pone el celular nuevo como llave de su cuenta; queda la nota con el de antes).
- **Dar acceso por el mostrador quita el correo verificado.** Por WhatsApp, por código o al reiniciar el PIN
  (`action_dcasa_reiniciar_pin`) el correo que estuviera verificado deja de estarlo (y su enlace de verificar muere): quien
  reclamó la ficha antes que su dueña y verificó **su** correo no puede retomar la cuenta con «Olvidé mi PIN». A ese
  correo le llega un aviso («Cambió el acceso a tu cuenta», clase `acceso`, mejor esfuerzo: si no sale, el acceso se da
  igual). La persona lo verifica otra vez desde Mi cuenta. Por correo no se quita (el enlace sale a ese correo). En Ajustes › Ventas hay un interruptor, **«Socios: solo Gerencia
  da acceso»**, que deja dar acceso y desbloquear solo a Gerencia.
- **Todo queda anotado** en la ficha del cliente: quién lo afilió, quién le mandó el enlace y por dónde, quién lo
  desbloqueó, y cuándo eligió su PIN (y con el enlace de quién). Nunca el enlace, el código ni el PIN.
- **Dos fichas con el mismo celular:** salen las dos, con «La del programa» marcada. Gerencia las une en *Socios ›
  Configuración › Posibles duplicados*. Si las dos tienen código de socio no se pueden unir: Gerencia pasa los puntos
  con «Ajustar puntos» (los resta en una y los suma en la otra, con el motivo) y suspende la que sobra.
- **El cliente que ya era cliente** (compró en la tienda, le escribió a Juan) y nunca entró: su celular está en el
  teléfono de su ficha. Ya puede registrarse solo en `/socios/registro` y queda en su misma ficha (si tiene compras o
  puntos, con el código de socio de su factura); o en el mostrador, con «Afiliar» y «Dar acceso».
- **Seguridad** (`models/acceso.py`): del enlace y del código se guarda solo un sello (HMAC con la pimienta del PIN),
  nunca el valor; vencen en el servidor (30 y 15 minutos); uno nuevo mata al anterior; cambiar el PIN mata al pendiente;
  cinco códigos equivocados y el código muere. El secreto del enlace va después del «#» de la dirección: no queda en
  el registro de ningún servidor. Elegir el PIN quita el candado.
- **Lo que solo escribe el sistema:** el código de socio, el PIN, el candado, la fecha en que aceptó los términos y la
  verificación del correo no se cambian a mano (ni por la ficha ni por otra vía). El **estado** (suspender/reactivar),
  el **celular del programa** y un **cumpleaños ya puesto** solo los cambia Gerencia, y queda la nota.
- **El candado descansa:** 5 fallos = 15 minutos, 10 = 24 horas, como siempre; pero la cuenta de fallos se borra sola
  si pasa un día entero sin fallar (antes no se borraba nunca). El aviso al fallar es el mismo exista o no el número.
- **Los correos** («Elige tu PIN de D'CASA» y «Confirma tu correo en D'CASA») llevan la marca y salen por Resend con el
  mismo interruptor que las facturas (clases `acceso` y `verificacion` de `dcasa_correo`); apagado o en staging no
  salen, y la web no los promete. El enlace de verificar el correo ya no verifica al abrirse: pide tocar «Confirmar mi
  correo» (los revisores de enlaces del correo lo «verificaban» solos).

## Cómo poner un premio

Lo hace **Gerencia**, en *Socios → Configuración → Premios*. La pantalla es un **tablero**: cada premio es una tarjeta
con su foto, sus puntos, si es un producto o un descuento, cuántos quedan y si está pausado. Los cinco pasos:

1. Toca **Nuevo**. Te pregunta **¿Qué vas a regalar?**: *Un producto de la tienda* o *Un descuento en su compra*.
2. **Producto:** escribe su nombre y elígelo. El nombre, la foto y el costo se llenan solos; dile cuántas unidades
   entrega. **Descuento:** escribe de cuántos dólares es.
3. **¿Cuántos puntos pide?** Ya viene una cifra sugerida (lo que vale el premio, pasado a puntos) y la puedes cambiar.
   Debajo te dice: «El cliente lo consigue con N puntos, que equivalen a $X de compras».
4. Si sale un **Ojo** en rojo, léelo: es que esos puntos valen menos de lo que el premio le cuesta a D'CASA. No te
   frena (puede ser una promoción), solo te avisa cuánto pone D'CASA en cada uno.
5. Toca **Crear premio**. Ya está en el catálogo. Si hay pocas unidades o quieres ponerle una línea para el cliente,
   antes toca **Agregar detalles**.

Después, en el tablero:

- **Pausar** lo quita del catálogo sin borrarlo (queda con la marca «Pausado»); **Volver a ofrecer** lo regresa.
- **Duplicar** hace una copia pausada, para cambiarle algo y ofrecerla.
- **Arrastra** las tarjetas para cambiar el orden en que las ve el cliente dentro de cada pestaña.
- **Así lo ve el cliente** abre el catálogo del sitio en otra pestaña.
- Toca una tarjeta para abrir su ficha y cambiar lo que quieras (ahí salen la misma explicación y el mismo «Ojo»).
- La lista de siempre sigue ahí (el botón de arriba a la derecha), con «Nuevo premio paso a paso».

También puedes empezar **desde el producto**: en su ficha (Inventario o Ventas) está el botón **Ofrecer como premio**,
que abre los mismos pasos con ese producto ya elegido.

**De dónde salen las cifras** (ninguna está escrita en el código):

- Los puntos sugeridos: lo que vale el premio × `canje.puntosPorDolar` de `puntos.json`. Para un producto, «lo que
  vale» es su precio de venta con ITBMS (lo que pagaría el cliente en la tienda).
- «Equivalen a $X de compras»: los puntos ÷ `acumulacion.puntosPorDolar`.
- El «Ojo» del costo compara lo que valen los puntos al canjear con el costo del producto (o con el descuento, que le
  cuesta a D'CASA lo que descuenta). Si el producto no tiene costo cargado, lo dice y no puede avisar.
- Un descuento por debajo de `canje.saldoMinimoParaCanjear` no se puede crear: nadie podría pedirlo.

## Cómo canjea el cliente

1. Entra a `dcasapty.com/socios/premios` (o toca **Ver y pedir premios** en Mi cuenta › Puntos). Arriba ve, en grande,
   los **puntos que puede usar ahora** y una barra con lo que le falta para el siguiente premio.
2. Los premios están en pestañas por nivel: **«Hasta N pts»**. Los niveles se arman solos con los precios de los
   premios que hay (a lo más cuatro pestañas).
3. Los que ya le alcanzan tienen el botón **Pedir**. Los que no, salen apagados, con un **candado** y «Te faltan N».
4. Toca **Pedir** y luego **Sí, pedirlo**. Sale su **ticket**: el código en grande, qué es y «Muéstralo en la tienda
   antes del …» (tiene las horas de `canje.vigenciaDelCodigoHoras`). Si toca dos veces, es el mismo ticket: los puntos
   se descuentan una sola vez.
5. En la tienda enseña el código. Un **producto** se lo entregan; un **descuento** se le cobra en su compra.

Si se arrepiente, en el ticket (o en Mi cuenta › Puntos › **Mis premios**) toca **Cancelar** y sus puntos vuelven.
Si no pasa a tiempo, el código vence y los puntos vuelven solos. El ticket solo lo ve su dueño.

**El candado mira lo que puede usar, no su saldo.** Los puntos de [misiones](#misiones) no se usan antes de la primera
compra que sume puntos: un socio que solo tiene puntos de misiones ve **todo con candado**, aunque su saldo diga otra
cosa. El visitante sin sesión ve el catálogo sin ningún saldo y con «Entra para pedirlo».

**En el mostrador:**

- **Un descuento:** abre la cotización del cliente y toca **Cobrar premio**. Si el cliente tiene descuentos pedidos,
  salen ahí: toca el que va a usar y **Aplicar a la venta**. Si te dicta un código, escríbelo: la pantalla dice de qué
  premio es o por qué no sirve (no existe, es de otro cliente, ya se usó, es un producto).
- **Un producto:** *Socios → Canjes*. Busca por el código, el nombre o el celular del cliente y toca **Entregar** en su
  fila.

## Mi cuenta

El panel del cliente, en **`/mi-cuenta`** (módulo `dcasa_mi_cuenta`, desde el 2026-10-16). Lo pidió la dueña: «que el
cliente pueda ver cuánto le falta» de sus abonos y un panel «sencillo, muy bien organizado, amigable». Móvil primero
(se usa de pie en el mostrador): letra de 17 px, botones de 48 px, barra fija abajo en el celular
(Inicio · Compras · Puntos · Mis datos) y columna a la izquierda en la computadora.

**Quién entra.**
- Con **celular + PIN** (la sesión de Socios; si el PIN es temporal, primero se cambia en `/socios/pin`).
- Con la **cuenta de la tienda** (correo y contraseña; usuario portal): su ficha es la del usuario (la comercial).
- Sin sesión, `/mi-cuenta` es «Entra a tu cuenta»: el mismo formulario de `/socios` (con Turnstile), «Entra con tu
  correo», «Hazte socio», **«¿Olvidaste tu PIN?»** (elige uno nuevo él mismo; ver
  [Cuando un cliente no puede entrar](#cuando-un-cliente-no-puede-entrar)) y «Tengo un código de la tienda». Un PIN
  equivocado se avisa ahí mismo.

**Qué ve.**
- **Inicio:** lo pendiente primero (la compra con saldo: «Te falta $X», «Pagaste $A de $T» con su barra y hasta
  cuándo tiene; o un apartado; o una entrega lista; o los premios por recoger con su código), su última compra con
  la línea de tiempo (Compra hecha · Pagada o «Pagando: te falta $X» · Lista · Entregada), sus puntos en la placa
  azul (saldo, código, cuánto le falta para el premio más barato que aún no alcanza) y WhatsApp.
- **Compras:** pedidos (cotización enviada, confirmados y cancelados; **nunca borradores**: los carritos de la web
  son borradores) y facturas que no vienen de ningún pedido, en grupos: «Por pagar», «Por entregar o retirar»,
  «Ya las tienes» y «Canceladas» (las últimas 5). Cada compra lleva foto del mueble principal (si está publicado en
  la tienda) y «y N cosas más».
- **Detalle de una compra:** cada abono con su fecha, su medio y su monto; total de la factura, pagado y saldo;
  hasta cuándo tiene para terminar de pagar (`dcasa_invoice.abono_dias`, 30 días continuos desde el primer abono); la entrega
  (solo lo que ya pasó: «Entregado el …», «Listo: te escribimos para coordinar…», «Lo estamos preparando»; la fecha
  prevista de Odoo **nunca** se enseña como promesa); lo que compró con su ITBMS; los puntos que le sumó.
  - Un pedido confirmado sin factura publicada dice «Tu factura y tus pagos aparecen aquí cuando se emita»: no se
    inventa un saldo.
  - Apartado: «Apartado hasta el 23 oct: pasa a pagarlo antes de esa fecha». Anulado por el cron: «Se anuló porque
    venció el apartado el 14 oct».
- **Puntos:** lo que antes estaba en `/socios/cuenta`, ordenado para el mostrador: **Mis premios** (lo que tiene
  pedido, con su código en grande, qué es, hasta cuándo vale, «Ver mi código en grande» y «Cancelar») **arriba**, el
  saldo («equivalen a $X» sale de `canje.puntosPorDolar` de `puntos.json`), la meta (la misma barra del catálogo: la
  calcula `dcasa.premio._dcasa_meta` en `dcasa_socios`), invitar (WhatsApp, copiar el enlace, el QR plegado),
  invitados, premios anteriores y **Movimientos**. Si es vendedor, el acceso a su panel.
  - **Movimientos por mes:** cada mes se abre y se cierra (el más reciente llega abierto) y dice **↑ Sumados** y
    **↓ Canjeados**. Un premio cancelado o vencido devuelve sus puntos y no cuenta ni como canjeado ni como sumado
    (sus dos renglones siguen a la vista). Lo que baja el saldo sin ser un premio (una compra anulada, un ajuste) sale
    aparte como **Descontados**, solo cuando lo hay. Todo sale del libro: no se guarda ninguna suma.
- **Mis datos:** nombre, celular, correo (con «Verificado» si ya lo confirmó), código de socio y cumpleaños («Para
  cambiar tus datos escríbenos por WhatsApp»); «Completa tus datos», que **llena lo que está vacío** (correo y
  cumpleaños), deja **corregir un correo que todavía no está verificado** («¿Lo escribiste mal? Corrígelo») y manda el
  enlace para verificarlo (ver [Misiones](#misiones)); cambiar el PIN; con la cuenta de la tienda, cambiar la contraseña
  y sus direcciones; reglas, privacidad y «Salir». Si un correo no se puede guardar, el aviso es siempre el mismo (no
  dice si es de otro cliente) y hay un tope de 5 intentos por hora.

**De dónde salen las cifras.** Solo de `account.move._dcasa_estado_abono()` (`dcasa_invoice`), la misma función que
imprime el papel. Mi cuenta **solo lee**: no toca asientos, impuestos, cuentas ni pagos. Los abonos se siguen
registrando como siempre: la factura completa (con ITBMS) se publica en el primer abono y cada abono es un pago
parcial con «Pagar».

**Privacidad.**
- Todo se lee con permisos de sistema pero **siempre filtrado por la ficha comercial del cliente**. Un pedido o una
  factura de otra persona responde 404, igual que uno que no existe.
- A quien entra con **PIN** no se le enseñan cédula, dirección, teléfonos (solo el celular con que entra), el correo
  entero ni PDF (los PDF traen datos personales): «¿Necesitas tu factura? Escríbenos por WhatsApp» con el número de
  la compra ya escrito.
- Al usuario de la **tienda** sí se le dan los PDF del portal de Odoo (`/my/orders/…`, `/my/invoices/…`), que ya le
  permiten las reglas del portal. Nunca se crean enlaces con `access_token`.
- **Hueco cerrado (2026-10-16):** antes una ficha con 0 puntos se reclamaba en `/socios/registro` sin el código de
  la factura. Con las compras a la vista eso dejaba ver compras ajenas sabiendo un celular. Ahora también se exige el
  código si la ficha tiene una factura de cliente publicada o un pedido que no es borrador
  (`res.partner._dcasa_tiene_compras`); el mensaje pide el código de la factura o escribir por WhatsApp.

**Los caminos viejos llevan aquí.**
- `/socios/cuenta` → `/mi-cuenta/puntos`; `/socios` con sesión → `/mi-cuenta/puntos`.
- Entrar o registrarse en `/socios` → `/mi-cuenta`; guardar el PIN → `/mi-cuenta/datos`; «Salir» → `/mi-cuenta`.
- `/my` y `/my/home` del cliente de la tienda → `/mi-cuenta` (el equipo sigue yendo a su `/my`).
- La cabecera del sitio dice «Mi cuenta» (antes «Inicia sesión») y lleva a `/mi-cuenta` para todos: el borde guarda
  las páginas anónimas, así que el enlace no depende de la sesión. El pie también.
- Las páginas de Odoo que siguen en `/my` (detalle del pedido y de la factura) ya no dicen «Con la tecnología de
  Odoo» y sus botones «secundarios» (que el tema pinta amarillos sobre blanco) son azules.

**Gerencia:**
- Hace ajustes con motivo.
- Anula compras.
- Suspende y reactiva socios.
- Da acceso o restablece el PIN desde **Atender a un socio** (también la vendedora y Caja; ver
  [Cuando un cliente no puede entrar](#cuando-un-cliente-no-puede-entrar)): ya nadie dicta un PIN temporal. Solo
  Gerencia genera el código para dictar y cambia el celular de quien cambió de número.
- Desbloquea cuentas tras muchos intentos fallidos; queda una nota en el chatter con quién lo hizo.
  Todo se exige en el servidor, no solo en la pantalla.
- Arma, pausa, duplica y ordena los premios (*Socios → Configuración → Premios*; ver
  [Cómo poner un premio](#cómo-poner-un-premio)). La vendedora los ve y los cobra, pero no los cambia.
- Registra a mano facturas del sistema anterior.

## Misiones

Pedido de la dueña (2026-12-02; 100 puntos = $1). Las cifras viven **solo** en
[`puntos.json`](../addons/dcasa_socios/data/puntos.json), sección `misiones` (versión 6); el código está en
`addons/dcasa_socios/models/misiones.py`. Una misión en `null` está apagada: no se paga y no se enseña.

| Misión | Puntos | Cuándo se paga |
|---|---|---|
| **Registrarse** | 250 | Al entrar al programa: crear la cuenta en `/socios/registro`, reclamar la ficha (con el código de la factura) o activar los puntos desde la cuenta de la tienda (`/socios/activar`). |
| **Completar tus datos** | 250 | Cuando la ficha tiene **las dos cosas**: el correo **verificado** (abrió el enlace que le llegó) y el cumpleaños. |
| **Dejar una reseña** | 500 | Cuando Gerencia **publica** una opinión suya de un producto en dcasapty.com (Mi cuenta › Tus opiniones), sean las estrellas que sean. No al escribirla ni si no se publica. |

**Las reglas de siempre:**
- **Una sola vez por socio**, nunca dos: lo cuida el propio libro (un índice único por socio y misión). Si Gerencia
  anula una misión con un ajuste contrario, esa misión ya no se vuelve a pagar.
- **Solo a socios:** con PIN (entró al programa), activos y no suspendidos. Si hizo la misión antes de entrar, se le
  paga al entrar; un socio suspendido no gana nada mientras lo esté (al reactivarlo, el reloj le paga lo que tenga hecho).
- **No son retroactivas:** cuenta lo que pasa desde que las misiones llegaron al servidor (se anota solo al
  actualizar el módulo: parámetro `dcasa_socios.misiones_desde`). Quien ya era socio antes no cobra «registrarse», ni
  una reseña que ya estaba publicada; sí puede completar sus datos o publicar una reseña nueva.
- **No se usan antes de la primera compra** (candado contra cuentas abiertas solo para cobrar): los puntos de misiones
  se ven en el saldo enseguida, pero lo que el socio **puede usar** es su saldo menos esos puntos hasta que tenga una
  compra que le dio puntos (una compra de $20 o más, según `acumulacion.compraMinimaCentavos`). Una compra más chica no
  abre el candado. Lo revisan todos los que piden un premio: el catálogo (`/socios/premios`), el carrito web («Usar mis
  puntos», también el modo «todo») y el mínimo para canjear. En Mi cuenta sale «Puntos que puedes usar ahora» cuando
  no es igual al saldo. Los demás puntos (compras, ajustes, saldo migrado) se usan como siempre.
- **Registrarse y venir invitado no se suman (uno o el otro):** quien llegó con el enlace de un socio (tiene padrino)
  no gana «registrarse»: gana el bono de invitado (`referido.puntosAlAhijado`) con su primera compra. Si el padrino se
  anota después de que ya ganó «registrarse» (p. ej. en la cotización de la tienda), con su primera compra el padrino
  cobra lo suyo como siempre, pero el invitado no recibe el bono (queda escrito en la compra).
- `bienvenida.puntos` sigue en 0 por la misma razón de siempre: la misión de registrarse es aparte y tiene su candado.
- Una falla en las misiones **nunca** rompe lo que las llamó (registrarse, publicar una reseña, el reloj): corre aparte,
  queda en el registro del servidor y el reloj del programa (cada hora) paga lo que haya quedado pendiente.

**El correo verificado.** En Mi cuenta › Mis datos, «Completa tus datos» pide solo lo que falta. Al guardar un correo
nuevo (o con «Verificar mi correo») le llega un enlace: **sirve una sola vez, vence a las 48 horas** y deja de servir si
pide otro o si el correo cambia. Abrir el enlace no verifica nada: la página pide tocar **«Confirmar mi correo»**
(desde el 2026-12-03; los revisores de enlaces del correo lo abrían y lo «verificaban» solos). Se puede pedir otro cada 5 minutos. **Cambiar el correo quita la verificación**
(la misión ya pagada no se paga otra vez). Nadie del equipo puede marcar un correo como verificado a mano. El correo sale
con la clase `verificacion` de `dcasa_correo`: con el mismo interruptor que las facturas (si los correos a clientes
están apagados, o en staging, no sale).

**El cumpleaños** se pone desde la web solo si está vacío: uno ya puesto no se cambia ahí (si no, se movería para
cobrar el regalo de cumpleaños dos veces en el año). Para corregirlo, por WhatsApp.

**Reseñas en Google:** al lado de «Deja una reseña», si la empresa configuró su enlace de Google, sale «También puedes
opinar en Google (no da puntos)». Google prohíbe dar algo a cambio de una reseña: solo las de dcasapty.com dan puntos.

**Dónde se ve:**
- **El socio:** en Mi cuenta › Puntos, el bloque «Misiones» bajo la placa azul, con «N de M» y cada misión «Hecha»
  (si todavía no compra: «Se puede usar después de tu primera compra que sume puntos»), «Llegaste invitado» o
  «Pendiente» con su botón (Completar mis datos, Opinar de mis compras). Debajo, la regla del candado, solo a quien
  todavía no compra. En el Inicio, el botón «Misiones: N de M». En el catálogo de premios y en el carrito, «Puedes usar
  N puntos ahora» cuando no es su saldo. Las reglas, en `/socios/terminos`.
- **Gerencia:** en el libro de puntos, el tipo «Misión» con su columna «Misión», el filtro «Misiones» y la agrupación
  por misión. En la ficha del socio (pestaña Socio D'CASA), «Misiones hechas», «Puntos que puede usar» y la fecha en que
  verificó su correo.

## Qué pasa con los puntos si se borra un borrador de factura

Una factura que ya dio puntos se puede borrar, sin archivarla y sin que el borrador quede trabado
(antes salía «Error de validación: otro modelo usa el registro… Compra con puntos»). El camino:

1. En la factura pagada, **Restablecer a borrador**. Ahí mismo los puntos de esa venta se devuelven con un
   asiento contrario («La factura … volvió a borrador») y, si esa compra había pagado un referido, también
   se deshace el bono del padrino y el del invitado.
2. **Eliminar**. La factura desaparece. La compra anulada se queda en *Socios → Compras* (estado Anulada, con
   su número y su motivo, sin factura enlazada): es la historia del programa y no se borra.

Qué queda después:

- **El libro no pierde ni una fila.** El saldo sigue siendo la suma del libro: la compra y su reverso se
  anulan entre sí.
- **El cliente sigue siendo socio** (su ficha y su código se quedan), con los puntos que ya tenía antes.
  Si era un cliente nuevo de prueba, queda en 0 puntos netos; si no lo quieres, archiva el contacto
  (no se borra: su historia está en el libro).
- **El referido puede volver a pagarse.** Al deshacer el bono se suelta el sello del invitado: su siguiente
  compra real que dé puntos vuelve a pagar a su padrino (el padrino sigue siendo el mismo, se escribe una
  sola vez). Un bono deshecho **no gasta** el tope de invitados ni el tope de puntos del mes del padrino.
- **Una devolución parcial también se deshace.** Si la compra ya tenía una nota de crédito parcial (que había
  descontado puntos), al anularla se devuelve también ese descuento; el socio no queda con puntos de menos.
- **Una factura publicada no se puede borrar** (es la protección de Odoo, no cambió). Si hay que deshacerla,
  primero se devuelve a borrador, o se hace una nota de crédito.
- **El pago no se borra con la factura.** Al devolver a borrador, el pago sigue ligado a la factura; al
  eliminarla, queda como un pago sin aplicar al cliente. Odoo te lo avisa en las dos pantallas con un
  aviso de advertencia que se queda hasta que lo cierras («El pago … sigue ligado… Si era de prueba, cancélalo en
  Facturación › Clientes › Pagos» y, al borrar, «…quedó sin aplicar…»), y deja la misma nota en el chatter de
  la factura y de cada pago, así el rastro queda aunque luego se borre el borrador. El aviso nunca cambia ni
  frena el botón: si algo fallara, solo queda escrito en el registro del servidor.
- Si en el momento de borrar todavía había una compra activa (no es lo normal), el borrado la anula con su
  asiento contrario («Se eliminó la factura …») antes de dejarte seguir. Quien no tiene permiso de borrar
  facturas no puede anular puntos por esta puerta.

**Si la misma factura vuelve a quedar pagada** (se corrigió y se volvió a publicar con su pago puesto, o se
desconcilió y se pagó de nuevo; o una factura nueva usa un número que quedó libre), da sus puntos otra vez,
**una sola vez**: nunca hay dos compras activas de la misma factura. No vuelve a dar puntos una factura que se
anuló por una devolución total, ni una que Gerencia anuló a mano, ni una que ya tiene una nota de crédito
publicada; y cargar a mano una factura que ya dio puntos sigue prohibido («una factura, una carga»).

## Lo que cerró la auditoría del dinero (2026-12-03)

Cada punto tiene su prueba en `addons/dcasa_socios/tests/test_auditoria_dinero.py`.

- **Cancelar un pedido ya facturado no devuelve el premio.** Si el premio se cobró en una factura publicada que sigue en
  pie, sus puntos no vuelven al cancelar el pedido (antes volvían y se usaban otra vez). Quien cancela ve el aviso y
  queda una nota en el pedido. Vuelven solos cuando esa factura se devuelve entera con su nota de crédito, en
  cualquier orden (cancelar y luego la nota, o al revés).
- **La línea del premio no se cambia.** Ni el importe, ni la cantidad, ni el descuento, ni el impuesto, ni el
  producto, ni a qué canje apunta; tampoco Gerencia. Un «descuento en todas las líneas» va a los productos y deja el
  premio entero. Al confirmar se comprueba que la línea descuenta lo que vale el canje; si no, la venta no se confirma
  y pide quitar el premio y cobrarlo de nuevo.
- **La factura que deja de estar pagada devuelve sus puntos.** Si se le quita la conciliación al pago, o el pago se
  cancela o se borra, la compra se anula con asientos contrarios (también el referido que pagó). Si vuelve a quedar
  pagada, da sus puntos otra vez, una sola vez. Un pago en borrador no cambia nada: Odoo sigue contando la factura
  como pagada.
- **Las notas de crédito se suman.** Varias notas parciales que juntas devuelven la factura entera la anulan (antes
  la compra seguía activa, con su referido pagado y los puntos de misiones abiertos).
- **Al anular una compra se revisan los premios pedidos** del comprador y de su padrino: los que ya no alcanzan se
  cancelan solos (del más nuevo al más viejo) y sus puntos vuelven. Un premio tampoco se entrega si sus puntos ya no
  lo respaldan, ni a un socio suspendido. Gerencia recibe un aviso (nota en la ficha, su bandeja de Odoo y Telegram
  si lo tiene vinculado) cuando se cancela un premio así, cuando el socio ya había gastado puntos de misiones y se
  quedó sin compra, o cuando quedó debiendo puntos.
- **El saldo puede quedar en negativo («debe puntos»).** Pasa cuando alguien ya gastó puntos que después se le
  quitan (el padrino que canjeó su bono y el invitado devuelve la compra). No se borra nada: no puede pedir premios
  hasta reponerlos con sus compras, y Gerencia lo ve en *Socios › Reportes › Socios por puntos › Deben puntos*.
- **«Puntos que puede usar»** sale, solo cuando no es igual al saldo, en la cotización, en la factura impresa, en
  Brian (`saldo_puntos`, `ver_cliente`) y en Juan (`saldo_puntos`). Las reglas que Juan le explica al cliente ya
  hablan de las misiones, con las cifras de `puntos.json`.
- **El PIN que un cliente le escribe a Juan no queda legible.** El Worker tapa el número suelto cuando responde a
  «¿me das tu PIN?» (sin tocar celulares, pedidos ni montos) y Odoo lo retira del historial cuando la herramienta de
  puntos lo usa.
- **El reloj** corre cada paso por separado (si uno falla, los demás siguen) y a quien nació un 29 de febrero le da
  su regalo el 28 en los años que no son bisiestos.
- **Ninguna cifra a ojo:** sin las horas del código en las reglas, el canje de vendedores queda apagado (antes había
  un 72 escrito en el código).

**Espera de los puntos de misiones (apagada).** `misiones.candado.diasDeEsperaTrasLaPrimeraCompra` (en `puntos.json`) está en `null`: hoy no hay
espera. Es una decisión de la dueña; si pone un número, ya lo respetan quien pide y quien entrega un premio, y falta
que «Puntos que puedes usar» de Mi cuenta lo lea también.

## Lo que cerró la revisión adversarial (2026-12-04)

Cada punto tiene su prueba en `addons/dcasa_socios/tests/test_revision_adversarial_dinero.py`.

- **Las llaves internas ya no viajan por RPC.** `dcasa_aplicando_premio` (poner o tocar la línea de un premio),
  `dcasa_puntos_los_deshace_la_nota` (quitar el pago al «revertir y crear otra») y la de «el que llama ya se ocupa del
  canje» llevan ahora un objeto (`models/seguridad_dinero.py`) que el JSON no puede fabricar. Con un `True` mandado
  por RPC una vendedora saltaba el tope de 10 %, cambiaba el importe del premio (una factura salió en -5,243) o
  dejaba una factura sin pago y con los puntos puestos.
- **Una nota de crédito antes del pago descuenta lo devuelto.** Los puntos salen de lo que el cliente pagó
  (factura de $1,070, nota de $963, paga $107: 107 puntos, no 1,070). Republicar una nota parcial no la descuenta dos veces.
- **Un premio web que ya no vale sale del carrito** (código vencido, premio cancelado porque anularon la compra que lo
  respaldaba) y se revisa también justo antes de cobrar; así nunca se cobra con un descuento que ya no existe.
- **Premios:** un socio no canjea los de vendedores aunque mande el id; un descuento exige un valor mayor que cero y
  su costo es lo que descuenta (el aviso de costo ya no se calla con el costo en 0).
- **Canjes:** «Entregar» solo vale para premios de producto fuera de la tienda web, y «Cancelar» es de Gerencia (la
  pantalla ya lo mostraba así; ahora lo exige también el servidor).
- **Pequeños:** un padrino en 0 puntos no tumba el pago de la factura; la línea del premio en la factura borrador no se
  cambia (las demás líneas, sí); borrar el producto del premio no frena las ventas que no llevan premio.

### Pendiente de decisión

- **Premio de producto ya entregado y la compra devuelta entera.** El saldo queda en negativo y el socio se queda con
  el producto; hoy solo se avisa a Gerencia. Qué hacer (esperar unos días antes de entregar, cobrar la diferencia,
  dejarlo así) depende de `misiones.candado.diasDeEsperaTrasLaPrimeraCompra`, que sigue en `null` en `puntos.json`: lo
  decide la dueña. No se implementó nada.

## Cambiar las reglas

Se edita `addons/dcasa_socios/data/puntos.json`, se sube la `version` y se hace un
PR. Las compras guardan la versión con que se calcularon, así que las viejas
siguen explicando sus puntos. Los valores en `null` o `PENDIENTE` no se rellenan
a ojo: el programa se niega a acreditar hasta que estén decididos.

## Migrar los socios de DCasa-Referidos

Si el Worker de Abrinay ya tiene socios reales en D1:

- **Fichas:** se exportan a partir del celular, el nombre, el padrino y el cumpleaños.
- **Saldos:** se importan como un asiento «Saldo migrado de la app anterior».
- **PIN:** se derivó con la pimienta de ese Worker, así que no se puede verificar
  aquí. Cada socio elige un PIN nuevo con «Dar acceso» en la tienda (Socios › Atender a un socio), o se
  añade una verificación compatible si se comparte esa pimienta.

## Revisión adversarial del acceso (2026-12-04)

Cada punto tiene su prueba en `addons/dcasa_socios/tests/test_revision_adversarial_acceso.py`.

- **Con el celular de otra persona no se toma su cuenta de la tienda.** El correo de una ficha que es un usuario de la
  tienda (ella o uno de sus contactos), o que es el login de un usuario, no se escribe ni se corrige desde la web
  (`_dcasa_es_cuenta_de_usuario`); «Completar mis datos» solo vale con la sesión por PIN del programa, no con la de la
  tienda sola; y el registro no le pone su correo a esa ficha.
- **El registro y «Completar mis datos» no delatan nada.** Un correo que ya es de otro contacto no se guarda, y la
  respuesta es la misma que con un correo libre («Si ese correo es nuevo en D’CASA, te mandamos un enlace…»); el
  registro se completa igual sin el correo. Un código de socio con «ñ» ya no da 500 (se compara en bytes). *Lo que
  queda:* quien tenga sesión puede ver en «Mis datos» si su correo quedó guardado o no; lo frena el tope de 5 intentos
  por hora de cada ficha.
- **Nada de lo que escribe un visitante da 500:** «²», números de miles de cifras o letras donde va un número
  (`reglas.entero_ascii`) en `/socios/pin/abrir`, `/mi-cuenta/correo/…`, `/socios/canjear`, el carrito, el canje de
  vendedores, el cumpleaños del registro y de «Completar mis datos», y un PIN de superíndices.
- Un contacto nuevo ya no nace con el «correo verificado» (solo lo escribe el enlace del correo, con sudo).
- El enlace de verificar el correo sale con la dirección pública del sitio (`_dcasa_base_publica`), nunca con la
  cabecera `Host`.
- `/socios/canjear` solo pide lo que se le enseña al socio (`_catalogo()`): con el número de un premio de vendedores no
  se canjea. `/socios/premios` con el PIN temporal manda a elegir uno (no enseña saldo ni códigos).

### Pendiente de decisión

- **Tope global de «Olvidé mi PIN» (40 por hora, `ENLACES_PIN_POR_HORA`) y freno al corregir el correo.** Hoy ese tope
  solo lo gastan los «Olvidé mi PIN» (no las verificaciones: no se comen el cupo unos a otros), pero 40 fichas falsas con
  su propio correo verificado lo agotan y el «Olvidé mi PIN» real queda mudo una hora (la página dice «enviado»). No hay
  forma limpia de distinguir una ficha falsa de una nueva: hay que decidir una política (por dominio de correo, por
  dirección IP en el borde, o avisar «hay mucha demanda, escríbenos por WhatsApp»). Y corregir un correo sin verificar
  borra el freno de 5 minutos por ficha a propósito (el enlace nuevo sale enseguida); lo acota el tope de 5 intentos por
  hora de cada ficha. No se tocó.
- **Diferencias de tiempo de ~30 ms** entre un celular que existe y uno que no en «Olvidé mi PIN» y en el login: no se
  implementó; un atacante necesita muchas muestras y ya hay captcha en el borde.
- **El candado deja unos 150 intentos de PIN en 30 días** a quien espera a que descanse (5 fallos = 15 minutos, 10 = 24
  horas). Decidir si hay un tope duro mensual o aviso a Gerencia.
- **Quien conoce el celular puede gastar con 5 códigos malos el código de mostrador pendiente** (cinco equivocados y ese
  código muere; Gerencia genera otro). Decidir si el freno debe ser por IP o por ficha y celular juntos.
