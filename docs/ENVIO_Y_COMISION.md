# El envío no cuenta para la comisión ni para la meta (`dcasa_invoice` + sus lectores)

**Decisión del dueño, 12 dic 2026** (con el ejemplo delante): «El envío NO cuenta para la comisión ni para la meta»,
**desde el 1 de enero de 2027** y **no hacia atrás**. Una cama de $400 con $20 de envío hoy cuenta $420 para la
comisión y la meta; desde el 1 de enero de 2027 contará $400. La contadora lo revisará después, así que todo está en un
solo lugar, explicado, con un interruptor y con rastro.

> Esto es distinto de «el envío no es venta» (A8, 10 dic, [CONTABILIDAD.md](CONTABILIDAD.md)): aquel separa el envío en
> los **libros** (cuenta de pasivo, chofer). Este solo cambia **sobre cuánto se calcula una comisión o la meta**. Pueden
> estar los dos encendidos, uno, o ninguno.

## En palabras sencillas

- Hay **una fecha** («desde cuándo el envío no cuenta»). De fábrica es **2027-01-01**. Vive en **Ventas › Configuración
  › Envío y comisión**. La cambian solo Gerencia y los administradores; contabilidad la ve.
- **Antes de esa fecha todo se calcula exactamente como hoy** (con el envío). **Desde esa fecha** una venta cuenta
  **sin el envío**.
- **Vacía = apagado**: el envío sigue contando como siempre. Es el interruptor.
- Qué día se mira: **el día del pago que completó la venta** (una venta con abonos cuenta cuando se completa su pago). Es
  el mismo día que ya usaba cada cálculo para decidir en qué mes cuenta.
- Una **devolución o nota de crédito sigue la regla de la venta que corrige** (el día en que se cobró esa venta, no el
  de la nota). Si no, devolver una venta de $420 restaría $400 y quedarían $20 que nunca se contaron.
- **Lo ya acreditado no se recalcula**: lo que está en un libro (Zona, vendedores, comisión web) o en una planilla se
  queda como está. Cambiar la fecha solo mueve lo que se pague **de mañana en adelante**.
- Cada cambio de fecha **rige desde mañana** (no desde hoy: lo de hoy ya se contó), queda escrito con **quién, cuándo y
  por qué**, y **no se edita ni se borra** (se guarda uno nuevo). Un cambio nunca altera lo que ya pasó.

## Dónde se calcula una comisión o la meta (la tabla completa)

| # | Qué calcula | Con qué base (hoy) | Dónde (código) | ¿Cambia desde la fecha? |
|---|---|---|---|---|
| 1 | **Bono por meta de las vendedoras** (cobrado del mes sin ITBMS ≥ la meta → % de todo lo cobrado) | `amount_untaxed_signed` de las facturas **pagadas completas** de la vendedora, menos sus notas de crédito (con el envío) | `dcasa_nomina/models/meta_ventas.py` (`total_sin_itbms`, `_lo_que_cuenta`, `_calcular`) | **Sí**: cuenta sin el envío |
| 1b | **«Tu meta del mes»** (el porcentaje que ve la vendedora en su Inicio) | La misma cuenta del bono | `meta_ventas.py` (`_para_inicio`), que lee `dcasa_interfaz` (`tablero._meta_del_mes`) | **Sí** (igual que el bono) |
| 2 | **Comisión y bono de la Zona de Ataque** (chat y tienda) | `neto_final_centavos` de la venta atribuida: factura sin ITBMS, con el flete, con las devoluciones restadas | `dcasa_zona_ataque/models/atribucion.py`, `comision_calculo.py`, `comision_reglas.py` | **Sí**: base sin envío (campo nuevo `envio_centavos`) |
| 3 | **Programa de vendedores: comisión directa y patrocinio** (puntos) | `amount_untaxed_signed` de la factura pagada (con el envío), % por escalón | `dcasa_socios/models/vend_comision.py` (`_registrar_desde_factura`, `_devolucion_parcial`) | **Sí**: neto sin envío (campo nuevo `envio_fuera_centavos`) |
| 3b | La **escalera** de comisión (lo vendido en 90 días) y el **techo de costo por venta** | Suman/usan el `neto_centavos` ya guardado de cada comisión | `vend_comision.py` (`_ventas_netas_recientes`), `reglas_vendedores.py` | **Sí, solas**: las comisiones nuevas guardan el neto sin envío |
| 3c | El **freno global** del programa (lo emitido en 30 días contra todo lo vendido) | Suma de todas las facturas del mes (con el envío) | `vend_comision.py` (`_datos_del_freno_global`) | **No** (es un tope de control, no una comisión): ver «Por decidir» |
| 4 | **Comisión del sitio web** | La base se arma con interruptores por versión; ya traía «Envío: No cuenta (recomendado) / Cuenta» | `dcasa_comision_web/models/venta.py` (`_reconciliar`) y `calculo.py` | **Sí**: desde la fecha manda la regla de la empresa aunque una versión diga «Cuenta el envío» |
| — | Dólares vendidos y Resultados de la Zona, el Inicio y el tablero de ventas, el panel de Juan y las campañas, los reportes a Meta, los resúmenes de Brian | Ventas (el envío ya se muestra aparte en el tablero) | varios | **No**: son cifras de venta, no una comisión ni la meta |
| — | **Puntos de los clientes** (Socios, cliente que compra) | Total de la factura | `dcasa_socios/models/account_move.py` | **No**: no es una comisión ni la meta (ver «Por decidir») |

## Qué línea es «envío» (el mismo criterio que ya usa el sistema)

No se inventó un criterio nuevo: es el del tablero y los envíos por pagar (`dcasa.tablero._lineas_de_envio`):

1. la línea que viene de un renglón de envío del pedido (`is_delivery`: el método de entrega, el envío por zona y la
   línea de la **promoción de envío**, que va en negativo), y
2. el producto de **flete** (`lineas.productos_de_flete`: la categoría «Flete y envío», las referencias `DCASA-FLETE` y
   `DCASA-ENTREGA` o el producto de un transportista), el de la línea de factura o el del renglón del pedido.

El **flete hasta la empresa de transporte** de la tienda web (2026-12-14, [ENVIOS.md](ENVIOS.md)) es la línea de la
entrega (`is_delivery`, `DCASA-ENTREGA`): cuenta como envío, no como venta, con la misma regla de fechas.

El «Retiro en tienda» en $0 no suma nada. Un **envío gratis por promoción** (su línea en negativo) deja el envío en cero:
no hay nada que quitar.

Una **nota de crédito** copia las líneas sin el pedido de origen, así que una línea de la nota es envío si su **producto**
es flete o es el mismo producto con que la factura cobró el envío. Una nota **suelta** (sin factura enlazada) usa los
productos de envío de la factura a la que se aplicó. Una línea escrita a mano sin producto cuenta como producto (como ya
hace la comisión web).

## Ejemplos con números

Una cama de **$400** con **$20** de envío (sin ITBMS). Las cifras de comisión salen de `puntos.json` o de Ajustes: aquí
solo se usa la **tasa base de puntos.json** (4 puntos por cada $1 de venta neta) y la **meta y el % del bono que dio el
jefe** (30,000 y 1 %). Nada de esto inventa una cifra.

| Caso | Se pagó | Base que cuenta | Resultado |
|---|---|---|---|
| Venta antes de la fecha | 31 dic 2026 | **$420** | Programa de vendedores: 420 × 4 = **1,680 puntos** |
| Venta desde la fecha | 1 ene 2027 | **$400** | 400 × 4 = **1,600 puntos** |
| Venta sin envío | cualquier día | $400 | **No cambia**: 1,600 puntos antes y después |
| Bono por meta: vende $29,990 con $20 de envío | dic 2026 | $30,010 | Llega a la meta de 30,000: bono 1 % = **$300.10** |
| El mismo caso | ene 2027 | $29,990 | **No llega** a la meta: bono **$0** |
| **Pago parcial**: se paga la mitad ($210) | cualquier día | — | Nadie cobra con un abono: la comisión y la meta cuentan **cuando se completa el pago**, con la regla de **ese** día |
| **Devolución** de la cama completa de una venta de enero | 20 ene 2027 | quita $400 (el envío nunca contó) | Queda en cero, no en +$20 |
| Devolución de **solo el envío ($20)** de una venta de enero | 20 ene 2027 | no quita nada | La comisión no se mueve |
| Devolución de solo el envío de una venta de **diciembre** | ene 2027 | quita $20 (el envío sí contó) | Resta $20 de la base de entonces |
| **Mes que cruza la fecha** (la fecha cae a mitad de mes) | — | lo pagado antes cuenta con envío y lo pagado desde la fecha, sin envío | El bono del mes suma las dos partes; en el bono se ve cuánto envío no contó («Envío que no cuenta») |

### El prorrateo cuando un monto es parcial (y no se pierde ni se inventa un centavo)

Una comisión no se calcula sobre un pago parcial (solo cuando se completa), pero una **devolución parcial** o una nota
suelta aplicada **en parte** sí reparte un monto entre «producto» y «envío». Se hace así (`repartir_sin_envio`):

> parte sin envío = **monto × (subtotal − envío) ÷ subtotal**, redondeada a centavo (mitad hacia arriba);
> parte del envío = **monto − parte sin envío**.

Las dos partes **suman siempre el monto**. Ejemplo: de una venta de $420 con $20 de envío se devuelven $210 (la mitad):
$200 de cama y $10 de envío. Con $100.01 devueltos: $95.25 y $4.76 (suman $100.01).

## Cómo se guardó (para que se explique solo)

- **La regla**: modelo `dcasa.envio.regla` (`dcasa_invoice/models/envio_comision.py`). Una fila por cada decisión:
  `fecha_desde` (vacía = apagado), `rige_desde` (el día siguiente a guardarla), quién, cuándo y el motivo. De fábrica hay
  una fila con `2027-01-01` (`data/envio_regla_data.xml`, `noupdate`). Las filas no se editan ni se borran.
- **A un hecho con fecha D le toca la última fila que ya regía en D**; el envío queda fuera si D es igual o posterior a
  la fecha de esa fila. Por eso, apagar la regla en marzo de 2027 **no** devuelve el envío a enero: enero ya se contó sin
  él. Y volver a encenderla con una fecha vieja solo rige hacia adelante.
- **Cada cálculo guarda lo que usó**: la Zona guarda `envio_centavos` y `devuelto_envio_centavos` en la venta (y cómo se
  armó la base en `calculo['base']`); el programa de vendedores guarda `envio_fuera_centavos` en la comisión; el bono
  guarda `envio_fuera` («Envío que no cuenta»). Un cálculo ya hecho **no se vuelve a mirar** con la regla.
- Los consumidores leen la regla con `dcasa.envio.regla._regla(empresa).fuera(día)` y el envío de una factura con
  `account.move._dcasa_envio_centavos()`; la nota, con `_dcasa_envio_de_nota(factura)`.

## Cómo apagarlo (o cambiarlo)

1. **Ventas › Configuración › Envío y comisión** → **Nuevo**.
2. **Deja «El envío no cuenta desde» vacío** (o pon otra fecha), escribe el motivo y guarda.
3. Rige desde **mañana**. Lo que ya se contó no cambia; lo que se pague de mañana en adelante cuenta con el envío de
   nuevo (si lo dejaste vacío).

Para volver atrás por completo en el código: revertir los commits de la rama `r2-comision` (cada lector es su propio
commit); la fecha de fábrica se puede dejar en vacío sin tocar código.

## Qué debe revisar la contadora

1. **Que la decisión es la que quiere**: el envío **no** cuenta para ninguna comisión ni para la meta, pero **sí** sigue
   siendo parte de la factura y del cobro al cliente.
2. **El mes que cruza la fecha** (diciembre → enero): el bono de un mes puede mezclar ventas con y sin envío.
3. **Lo ya acreditado** (libros de la Zona, de vendedores y de la comisión web, y bonos ya en planilla) **no se
   recalcula**: confirmar que ese es el criterio.
4. **Las devoluciones** siguen la regla de la venta que corrigen (una venta de diciembre devuelta en enero resta con
   envío; una de enero, sin envío).
5. **La comisión del sitio web**: desde la fecha **manda la regla de la empresa** sobre la casilla «Envío» de la versión
   (si alguna versión decía «Cuenta el envío»).
6. **Cómo se trata cada una en la contabilidad** (gasto de marketing al acreditarse, J2): este cambio solo mueve la
   base, no los asientos.

## Por decidir con el dueño

- **El freno global del programa de vendedores** (3c) sigue midiendo contra todo lo vendido **con** envío. Es un tope de
  control: contra una base un poco mayor frena un poco menos. Si el dueño lo quiere sin envío, se hace en otra tanda.
- **Los puntos de los clientes de Socios** se calculan sobre el total de la factura (con ITBMS y envío). No es una comisión
  ni la meta, así que no se tocó.
- **«Dólares vendidos» de la Zona** y los demás números de Resultados siguen siendo la venta completa; solo cambian la
  comisión y el bono.
- **Brian** todavía no tiene una herramienta para leer o cambiar esta fecha (se cambia en la pantalla).

Pruebas: `dcasa_invoice/tests/test_envio_comision.py`, `dcasa_nomina/tests/test_meta_sin_envio.py`,
`dcasa_zona_ataque/tests/test_comision_sin_envio.py`, `dcasa_socios/tests/test_vendedores_sin_envio.py` y
`dcasa_comision_web/tests/test_sin_envio.py`.
