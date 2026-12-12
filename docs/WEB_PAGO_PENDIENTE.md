# «Web: pago pendiente» (compras de la tienda en línea sin dinero recibido)

Pedido de la dueña (vía su asistente Duet, 2026-12-11), a raíz del caso real **S02866** (10 dic): una compra web con «Pago
en la tienda» quedó «venta confirmada» sin pago, sin factura y con un intento de TiloPay vencido, y el Inicio la contaba en
«Compraron en la web y aún no se entregan» como si fuera una compra pagada.

Código: `addons/website_dcasa/models/pago_web.py` (la definición, el aviso, el vencimiento y el posible pago),
`addons/dcasa_interfaz` (el Inicio y «Vendido» por pedidos confirmados), `addons/dcasa_zona_ataque/models/sale_order.py`
(la Zona recibe el aviso) y `addons/dcasa_brian/models/herramientas_ventas.py` (Brian lo dice en `ver_venta` y
`buscar_ventas`). **No toca la lógica de cobro de TiloPay ni de Yappy y no registra, concilia ni valida ningún pago.**

## Qué es cada cosa

* **Pago recibido** (la misma regla de Bodega, `dcasa_barras`): una transacción de la tienda autorizada o hecha, o una
  factura publicada del pedido con cobro (parcial, en proceso o completo; un abono cuenta, como en Bodega).
* **Web: pago pendiente** (`sale.order.dcasa_web_pago_pendiente`, calculado y buscable): pedido de la tienda en línea
  (`website_id`), **confirmado**, con total mayor que cero y **sin pago recibido**. Un carrito, una cotización enviada
  (apartado), un pedido cancelado o un pedido de mostrador no son «pago pendiente».
* Los intentos de pago que no cobraron (una transacción de «Pago en la tienda» pendiente, un intento de TiloPay vencido o
  cancelado) **no son dinero**: el pedido sigue pendiente.

## Qué cambia (todo detrás de interruptores)

Ajustes › Sitio web › **«Compras web sin pago»**:

| Ajuste | De fábrica | Qué hace |
|---|---|---|
| **Separar las compras web sin pago** (`website_dcasa.web_pago_pendiente`: `si` / `no`) | **Sí** (es lo que se pidió) | El Inicio las saca de «Compraron en la web y aún no se entregan» y las muestra en una tarjeta aparte, **«Web: pago pendiente»**; «Vendido» por pedidos confirmados (Estadísticas › Por día) tampoco las cuenta; y se manda el aviso. **No:** todo como antes. |
| **Horas para cancelar una compra web sin pago** (`website_dcasa.web_sin_pago_horas`) | **72** (decisión del dueño, 2026-12-12; antes 0 = apagado) | Una tarea cada hora cancela la compra y libera la reserva (ver abajo). **0 = apagado** (se guarda a propósito: sin parámetro valen las 72). |

1. **Separar.** El filtro «Web: pago pendiente» sale en la lista de pedidos, la lista **Ventas › Hoy › «Web: pago por
   validar»** (también para la Zona) y una franja en el pedido. Las ventas por facturas (lo cobrado, «Vendido hoy») ya no
   las contaban: no tienen factura.
2. **Aviso.** Cuando la **tienda confirma sola** una compra y no hay dinero, el pedido recibe una nota y una tarea de Odoo
   para Caja, Gerencia y las personas de la Zona (no los agentes de IA) y se manda el aviso por Telegram a quien lo tenga
   vinculado (el mismo `brian.telegram.enlace` de siempre, después del commit y sin retener la venta). Si la confirma una
   persona del equipo es decisión suya y no se avisa. Una sola vez por pedido.
3. **Vencimiento** (a las **72 horas** de fábrica desde el 2026-12-12; con 0 queda apagado). Con horas puestas cancela (`_action_cancel`: se libera la reserva) y deja una nota
   en el pedido, **solo si**: la tienda lo confirmó sola (marca `dcasa_web_confirmada_sola`, hacia adelante: lo de antes y
   lo que confirma una persona no vence solo), pasaron las horas, sigue sin pago y **sin factura** (ni borrador), **sin
   comprobante** de la Zona (por validar o validado), **sin posible pago**, **sin intento de pago en línea vigente** (TiloPay,
   Yappy… sin terminar y de menos de 24 h, lo que dura un intento de TiloPay; un cobro de Yappy abierto ya lo cubre
   `_dcasa_apartado_en_pausa`) y **sin entrega hecha**. Cada pedido va en su savepoint: uno que falle no frena a los demás.
   Al guardar un número, lo que ya pasó esas horas se cancela en la próxima corrida.
4. **Posible pago** (solo Caja: `dcasa_web_posible_pago`). Es una **pista de lectura**: un movimiento del banco **sin
   conciliar** con el **mismo monto** (a los centavos) y fecha **no anterior al día de la compra** (hora de Panamá), o un
   comprobante que la Zona mandó a Caja. Sale en la lista y en el pedido. Caja aprueba con las pantallas de siempre
   (crear la factura, «Registrar pago», Comprobantes de la Zona, Conciliación bancaria); el sistema no cobra ni concilia solo.

## Cómo se prueba a mano

1. Ajustes › Sitio web › «Compras web sin pago»: «Separar» en «Sí» y las horas en 72 (o 0 para apagar el vencimiento).
2. En la tienda, compra con «Pago en la tienda»: el pedido queda confirmado. En el Inicio debe subir «Web: pago pendiente» y
   no «Compraron en la web…»; Caja recibe la tarea y el Telegram; en Ventas › Hoy › «Web: pago por validar» sale el pedido.
3. Pasa el pago de verdad (factura y «Registrar pago»): el pedido sale de «Web: pago pendiente» y entra en «Compraron en la web…».
4. Pon un movimiento del banco del mismo monto: en la lista aparece «Posible pago» (solo Caja).
5. Para el vencimiento: pon pocas horas (p. ej. 1), espera a la tarea «D'CASA: cancelar compras web sin pago» (o córrela a mano en
   Ajustes › Técnico › Acciones planificadas) y mira la nota en el pedido y la reserva liberada. Vuelve a 72 (o a 0 para apagarlo).

## Cómo volver atrás

* Ajustes › «Separar»: **No** (todo como antes) y horas **0** (apagado: hay que guardarlo a propósito; sin parámetro valen las 72). Sin tocar código ni datos.
* Quitar todo: revertir el commit; solo agrega un campo calculado, un campo marca (`dcasa_web_confirmada_sola`), una tarea
  programada y vistas; no cambia datos existentes.

## Límites conocidos

* «Pago recibido» por factura usa el estado de pago de la factura: una nota de crédito aplicada a una factura de un pedido
  sin dinero la dejaría «parcial» y el pedido dejaría de verse pendiente (Bodega y la Zona tienen su propia guarda contra
  esto; aquí se aceptó por ser rarísimo).
* Un cobro de TiloPay o Yappy que llegue **después** de cancelar el pedido lo manejan sus módulos (van a revisión), no esta pieza.
* El «clic» de Caja para el posible pago son las pantallas que ya existen; esta pieza no crea facturas ni concilia sola.

## Cifra de fábrica del 2026-12-12 (decisión del dueño)

* **72 horas** (antes 0 = apagado). Sin parámetro (una base nueva, o una que nadie tocó) valen las 72: la constante es
  `HORAS_SIN_PAGO_DE_FABRICA` (`models/pago_web_cifras.py`) y la pantalla de Ajustes la muestra como valor por defecto.
* **Una base que ya existía:** la migración `19.0.1.20.0` pone `72` solo si el ajuste estaba como venía de fábrica (sin
  parámetro, vacío o en `0`); un número de horas puesto a mano (1, 24, 48…) se respeta. Es idempotente.
* **Un 0 puesto a propósito:** Odoo guarda un entero en cero BORRANDO el parámetro, y sin parámetro valen las 72; por eso
  `ResConfigSettings.set_values` guarda el `0` como `'0'` (apagado de verdad) y nada lo vuelve a encender solo.
* **Qué cancela y qué no** no cambió: solo lo que la tienda confirmó sola, sin pago, sin factura, sin comprobante, sin
  posible pago, sin intento de pago vigente y sin entrega hecha. Cada compra en su savepoint.
* **Volver atrás:** Ajustes › Sitio web › «Horas para cancelar una compra web sin pago» = `0` (guardado).
