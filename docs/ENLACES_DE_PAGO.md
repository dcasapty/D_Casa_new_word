# Enlaces de pago: cómo funcionan y cómo llevarlos a otra tienda

Puesto al día el 2026-12-23. **En producción en D'CASA desde el 2026-12-22 (noche)**, versión `ec1c970d0d4d` (PR #184).
Es la portada del tema: qué hace, qué está encendido y qué se copia. Las reglas al detalle de cada pantalla están en
[ZONA_DE_ATAQUE.md › Enlace de pago](ZONA_DE_ATAQUE.md#enlace-de-pago-2026-12-19) y en
[JUAN_ODOO.md](JUAN_ODOO.md) («La caja de respuesta»). Las pasarelas: [TILOPAY.md](TILOPAY.md) y [YAPPY.md](YAPPY.md).

## En corto

El equipo arma una cotización y saca un enlace. El cliente lo abre **sin iniciar sesión** y paga el **total**.

1. **Vence.** Dura 8 horas de fábrica (de 1 a 72, se cambia en Ajustes). El cliente ve cuánto le queda.
2. **Vencido, no deja pagar.** La página dice que le pida uno nuevo a su vendedora. Sacarlo otra vez le da las horas completas.
3. **No cobra lo agotado.** Antes de abrir el pago revisa la bodega. Si algo ya no alcanza, dice qué producto es, no cobra y
   avisa a la vendedora por Telegram, con una nota y una tarea en la venta. Si la venta no tiene vendedora, avisa a Gerencia.
4. **Nunca es un abono.** Cobra el 100 % de la cotización o no sale.

**Por qué se hizo:** una clienta pagó de noche una cama que se había agotado esa tarde. Una cotización no aparta mercancía y,
al pagar, nadie volvía a mirar las existencias.

## Dónde se saca

| Lugar | Quién | Interruptor |
|---|---|---|
| Zona de Ataque › «🔗 Enlace de pago» | La persona de la Zona y Gerencia | No tiene |
| Conversaciones, el ícono de cadena en la caja de respuesta | Vendedoras; solo sale si el cliente tiene una venta sin pagar que ellas pueden ver | «Enlace de pago para las vendedoras» |
| MCP, `enviar_enlace_de_pago` (conversaciones regulares; a un cliente de la Zona, `enviar_pago_por_qr`) | Gerencia, administración y sus agentes de IA | El mismo de las vendedoras; `enviar_pago_por_qr` no tiene |
| Ventas › una cotización › ⚙ › «Generar un enlace de pago» | Quien puede usar esa ventana de Odoo y ver esa venta | No tiene |

**Por el MCP, el cliente pone lo que falta (Abrinay, 2026-12-31).** Si faltan nombre, cédula, correo, entrega o dirección, `enviar_enlace_de_pago`
y `enviar_pago_por_qr` (`como=web`) mandan `/mi-compra`, aunque «El cliente puede completar sus datos» esté apagado (ese sigue mandando para las
pantallas). Lo apaga `asistentes_mcp_libres`. Al agente **nunca** se le enseña esa dirección (ni al leer el chat después): con ella podría escribir la
cédula por el cliente. Sin celular válido, no sale.

Todos usan el mismo reloj y la misma revisión de existencias. La ventana de Odoo (la última) **no** exige los datos
completos del cliente; las demás, sí.

## Ajustes

Todos en **CRM › Configuración › Zona de Ataque › Ajustes** (modelo `dcasa.za.ajustes`). Los cambian Gerencia y los administradores.

| Ajuste | Campo | De fábrica |
|---|---|---|
| Horas que dura el enlace de pago | `enlace_pago_horas` | **8** (1 a 72) |
| No cobrar en línea lo que se agotó | `enlace_pago_frenar_agotados` | **Encendido** |
| Enlace de pago para las vendedoras | `enlace_pago_vendedoras` | Apagado (en D'CASA lo encendió el dueño el 2026-12-22) |
| El cliente puede completar sus datos | `cliente_completa_datos` | Apagado |

La columna dice el valor **de fábrica**. El que rige hoy se mira en esa pantalla.

## El recorrido

```mermaid
flowchart TD
  A["Cotización lista"] --> B{"¿Datos completos?"}
  B -->|"Sí"| D["Sale el enlace<br/>arranca el reloj"]
  B -->|"No"| C{"¿El cliente puede<br/>completar sus datos?"}
  C -->|"Apagado"| X["Dice qué falta<br/>no sale nada"]
  C -->|"Encendido"| E["/mi-compra: el cliente<br/>pone lo que falta"]
  E --> F
  D --> F{"Al tocar Pagar:<br/>¿sigue vigente?"}
  F -->|"No"| V["«Venció: pide uno nuevo»"]
  F -->|"Sí"| G{"¿Queda cada producto?"}
  G -->|"No"| H["No cobra y avisa<br/>a la vendedora"]
  G -->|"Sí"| I["Pasarela de pago<br/>cobra el total"]
  I --> J["Odoo confirma la venta"]
```

**Datos que se piden** (Zona y Conversaciones): nombre y apellidos, cédula, RUC o pasaporte, correo, celular y dirección
exacta. Si retira en la tienda no se pide la dirección. También pregunta si es envío o retiro. El envío que no esté sumado en
la cotización **no se cobra**: la pantalla lo avisa.

## El código

Todo en `addons/dcasa_zona_ataque/`, salvo donde se dice.

| Pieza | Archivo | Qué hace |
|---|---|---|
| Reglas del enlace | `models/enlace_pago.py` (`dcasa.enlace.pago`) | Datos que faltan, si se puede cobrar, y la dirección del enlace. Las comparten la Zona y Conversaciones |
| Vencimiento y agotados | `models/enlace_pago_vigencia.py` | El reloj (`sale.order.dcasa_enlace_vence`), `_has_to_be_paid`, la revisión de bodega y el aviso |
| La puerta del pago | `controllers/enlace_vigencia.py` | Frena `/my/orders/<id>/transaction` si venció o si algo se agotó |
| Lo que ve el cliente y los ajustes | `views/enlace_vigencia_views.xml`, `static/src/portal/enlace_reloj.js` | Aviso y cuenta regresiva junto al botón de pagar |
| Vendedoras | `models/enlace_pago_vendedoras.py`, `static/src/conversaciones/enlace_pago_chat.*` | El botón en Conversaciones, con sus permisos |
| El cliente completa sus datos | `models/compra_cliente.py`, `controllers/compra.py`, `views/compra_pagina.xml`, `static/src/compra/` | La página `/mi-compra/<id>/<firma>` |
| Cédula, RUC y pasaporte | `addons/dcasa_contactos/models/identificacion.py` | Una sola revisión para el equipo y el cliente |

Decisiones que no conviene cambiar:

- **Decide el servidor, no el navegador.** El reloj de la página solo informa; al pagar se vuelve a revisar todo.
- **Se cuenta lo libre, no lo que hay:** `free_qty` = existencias menos lo apartado para otros pedidos, sumando las líneas del
  mismo producto en su unidad. Una venta ya confirmada no se revisa, porque lo suyo ya está apartado.
- **El aviso de «agotado» usa su propia conexión a la base.** El intento de pago se deshace, pero el aviso tiene que quedar. Sale
  uno cada 2 horas por venta, no uno por clic.
- **Una venta sin enlace no cambia nada.** `dcasa_enlace_vence` vacío significa «como siempre»: la tienda web y las
  cotizaciones por correo siguen igual.
- **Pasar de `/mi-compra` a pagar hereda la hora.** El cliente no puede darse más tiempo.
- **Renovar el reloj pide permiso.** `default_get` de `payment.link.wizard` escribe como sistema, así que antes comprueba que
  quien llama pueda usar la ventana y ver esa venta. Sin eso, `TestSuperficieRpc` falla; ya nos pasó.

## Límites conocidos

- **No aparta mercancía.** Revisa al **abrir** el pago. Si dos clientes pagan a la vez la última unidad, pueden entrar los dos.
- **No detiene un pago que ya empezó.** Solo decide si se abre uno nuevo.
- **El carrito de la tienda web** tampoco deja comprar sin existencias desde el 2027-01-02, y una cotización sin enlace (mandada por correo) se revisa igual.
- **Los enlaces sacados antes del 2026-12-22 no tienen vencimiento.** Sacarlos otra vez se lo pone.
- **Depende de que el inventario esté bien.** Un producto que está en la tienda pero figura en 0 en Odoo no se puede cobrar por
  enlace. El día que se subió había 93 productos en 0 o menos.
- **Una venta confirmada** lleva el total del momento en el enlace. Si le cambian las líneas, hay que sacarlo otra vez.
- **Anotado para la próxima ronda:** el texto «venció» en pedidos que se pagaron en Caja.

## Para llevarlo a otra tienda (Baby Caleb u otra hermana)

> **Todavía no se ha hecho nada en Baby Caleb.** Esto es la guía para cuando el dueño lo pida. No se revisó su repositorio:
> cada «¿lo tiene?» de abajo se comprueba allá primero.

Se puede copiar por partes. La parte 1 resuelve el problema de fondo y es la más chica.

| Parte | Qué da | Qué necesita que ya exista |
|---|---|---|
| **1. Vence y no cobra lo agotado** | El reloj, la página y el freno, también para el enlace que Odoo ya trae en Ventas | `sale`, `payment`, `stock`, un modelo de ajustes, el grupo de Gerencia y una forma de avisar |
| **2. El botón de la Zona o de las vendedoras** | Sacar y mandar el enlace desde el chat | Parte 1, `dcasa_conversaciones`, `dcasa_contactos`, `dcasa_sofia` y las reglas de envío (`models/envio_reglas.py`) |
| **3. El cliente completa sus datos** | La página `/mi-compra` | Partes 1 y 2, `dcasa_ubicacion` (el mapa) y `dcasa_socios` |

**Antes de copiar, comprobar en la otra tienda:**

1. ¿Tiene el módulo `dcasa_zona_ataque`? Si no, la parte 1 va en un módulo pequeño propio y sus dos ajustes, en el modelo de
   ajustes que tenga.
2. ¿Qué pasarela usa, y rechaza un pago que no sea el total?
3. ¿El inventario está al día? Con existencias en 0, el freno impide cobrar. Si no lo está, se instala con el freno
   **apagado** y se enciende después.
4. ¿Tiene avisos por Telegram? `dcasa.za.telegram.enlace` es de la Zona. Sin él quedan la nota y la tarea en la venta.

**Pasos de la parte 1:**

1. Traer `enlace_pago_vigencia.py`, `enlace_vigencia.py`, `enlace_vigencia_views.xml` y `enlace_reloj.js`. Registrarlos en los
   `__init__.py` y en el manifiesto (vista en `data`, el JS en `web.assets_frontend`).
2. Cambiar lo que es de la Zona: el modelo de ajustes (`dcasa.za.ajustes`), la vista que hereda (`vista_za_ajustes_form_entrega`)
   y el aviso por Telegram.
3. Llamar a `_dcasa_marcar_enlace()` en **todo** lugar que saque un enlace. El que se olvide sale sin vencimiento y sin freno.
4. Agregar `payment.link.wizard.default_get` a la lista blanca de `test_superficie_rpc.py`, con su motivo.
5. Traer y adaptar `tests/test_enlace_vigencia.py`. Para las partes 2 y 3: `test_enlace_pago.py`,
   `test_enlace_pago_vendedoras.py`, `test_compra_cliente.py` y `test_compra_cliente_navegador.py`.
6. Agregar la ayuda a `dcasa_guia/data/guia.json`.
7. Probar en la tienda de prueba: sacar un enlace, verlo con cuenta regresiva, bajar las horas a 1 y verlo vencido, y poner un
   producto en 0 para ver el freno y el aviso.

**Lo que se decide por tienda, no se copia:** las horas, si se frena lo agotado, quién saca enlaces, las formas de pago, los
textos con el nombre del negocio y el número de WhatsApp de ayuda. Las llaves de la pasarela son de cada negocio y nunca van en
el repositorio ni en el chat.

**De dónde copiar:** siempre de `main`, no de las ramas viejas. La rama `claude/project-thread-2fa9s4` tiene una versión
anterior del permiso del reloj y no conoce `/mi-compra`.

## Historia

| Fecha | Qué entró | PR |
|---|---|---|
| 2026-12-20 | El enlace de la Zona: cobra el total, sin sesión, con los datos completos | #175 |
| 2026-12-20 | Ya no depende del envío y nunca es un abono | #177 |
| 2026-12-22 (madrugada) | Para las vendedoras en Conversaciones | #182 |
| 2026-12-22 (noche) | Vence, no cobra lo agotado y el cliente puede completar sus datos | #184 |
