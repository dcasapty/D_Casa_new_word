# Contabilidad de D'CASA (`dcasa_contabilidad`)

Construida sobre la contabilidad de Odoo 19 Community (partida doble, plan contable
de Panamá `l10n_pa`, ITBMS). Todo sale de los asientos publicados: no hay cifras
guardadas aparte.

## Qué hay (menú Facturación)

| Menú | Qué hace |
|---|---|
| **Bancos › Conciliación bancaria** | Movimientos del banco sin explicar a la izquierda; a la derecha, las facturas y pagos que los explican (sugeridos por monto, cliente y referencia) o una cuenta para comisiones y cargos. Conciliación parcial, automática (solo lo inequívoco) y «deshacer». Arriba, las **reglas que aplican** al movimiento, con un clic. Una pestaña por banco: Banco, Tarjeta, Yappy, Efectivo. Si hay **cobros o pagos registrados con «Registrar pago» que todavía no tienen su movimiento** en ese diario (típico del efectivo), la lista lleva una segunda pestaña, **«Cobros y pagos sin movimiento»**: cada uno se ve con su factura y su monto y el botón **«Crear el movimiento y cruzar»** registra la entrada o salida en la caja o el banco y la cruza con el cobro. En un banco pide confirmar (si luego importas el extracto, ese movimiento llegaría repetido: lo normal es importar y conciliar desde «Movimientos del extracto»). Si el mes de la fecha del pago ya está cerrado, el movimiento lleva el primer día abierto. |
| **Bancos › Importar extracto** | **CSV** de la banca en línea (Banco General, BAC, Banistmo, Caja de Ahorros, Yappy…), **OFX/QFX** o **CAMT.053**. En CSV reconoce Fecha, Descripción, Monto o Débito/Crédito, Referencia aunque haya filas de título arriba; separador y codificación se detectan; montos `1,234.56`, `1.234,56`, `(45.00)` o `45.00-`. **Vista previa** antes de importar. No duplica lo ya importado (por el identificador del banco en OFX/CAMT), avisa si el saldo final del banco no coincide y concilia solo lo seguro. |
| **Bancos › Reglas de conciliación** | Las reglas de Odoo (`account.reconcile.model`) con motor propio: si la descripción contiene / no contiene / cumple una expresión, el monto está en un rango, el banco o el tercero coinciden → cuenta(s) con monto fijo, porcentaje o tomado del texto; o solo asignar el tercero. «Automático» = se concilia sola al importar. (Reglas con impuestos: fase 2.) |
| **Bancos › Formatos de extracto (CSV)** | Para el CSV de un banco que no se reconoce solo: columnas por nombre o número (varias unidas con «+»), filas de título, coma decimal, codificación Windows, cargos/abonos, signo invertido. Se elige solo al importar en ese banco. |
| **Reportes contables › Resumen contable** | Para la dueña: dinero en cada banco/caja (y cuánto falta conciliar), te deben / debes (con lo vencido), ITBMS del periodo, ventas y utilidad contra el periodo anterior, quién te debe más y alertas. Cada tarjeta lleva a su detalle y **dice de qué fecha es** («al 14 oct» si es un saldo; «del 1 al 14 oct» si es lo que pasó en el periodo). Ver [Cómo leer las fechas](#cómo-leer-las-fechas-saldos-y-movimientos). |
| **Reportes contables** | Estado de resultados, Balance general, **Flujo de efectivo** (método indirecto; cuadra con los bancos), **Por cobrar** y **Por pagar** (antigüedad por tramos a una fecha de corte), Balance de comprobación, Libro mayor, Resumen de ITBMS y Rentabilidad analítica. Atajos de periodo (**Hoy · Esta semana · Esta quincena · Este mes · Mes pasado · Este trimestre · Este año fiscal**, el que está activo se ve resaltado; al escribir una fecha a mano ninguno queda marcado), **comparar con el periodo anterior o el año pasado** (ER, balance y flujo), detalle hasta el asiento, «incluir borradores», exportación a Excel y PDF. |
| **Reportes contables › Presupuestos** | Monto planeado por cuenta contable (y cuenta analítica, opcional) para un periodo (un mes, un trimestre, un año…). Lo **real** sale de los asientos publicados de la cuenta en ese periodo (los borradores y cancelados no cuentan; una nota de crédito resta). Cada línea dice cuánto **queda por ejecutar**, el **% ejecutado** y su **situación**: un gasto se vigila contra un tope («Dentro» / «Te pasaste») y un ingreso contra una meta («En camino» / «Meta cumplida»); con planeado en cero dice «Sin presupuesto» en vez de un 0 %. Los totales separan **ingresos, gastos y resultado** (las cuentas de balance no entran) y una línea por canal que es parte de otra de la misma cuenta no se suma dos veces. «Tiempo transcurrido» sirve para comparar el % ejecutado con lo que ya pasó del periodo. En la lista, filtros por estado y por el **periodo que tocan** (Hoy · Esta semana · Esta quincena · Este mes · Mes pasado · Este trimestre · Este año fiscal). |
| **Cierre de mes** | Lista de chequeo con datos reales (bancos conciliados —movimientos del extracto **y** cobros o pagos registrados que esperan su movimiento, con cuántos y de cuánto—, borradores, ventas por facturar, comprobación y balance que cuadran, cobros vencidos, ITBMS, meses anteriores). Si nada lo impide, la gerencia contable **cierra el mes**: fija la fecha de bloqueo de Odoo (y la de ITBMS si se marca) y nadie puede publicar ni cambiar asientos de ese mes. Reabrir pide motivo y queda en el historial. |
| **Plan contable › cuenta › Actividad en el flujo de efectivo** | Para que el contador ubique una cuenta especial (p. ej. un préstamo de corto plazo → financiamiento). Vacío = según el tipo de cuenta. |
| **Cheques** | Formato «Cheque D'CASA» con el monto en letras en español («Mil Doscientos Cincuenta Dólares con 50/100») y talón con las facturas pagadas. Pago de proveedor → método «Cheque» en el diario Banco → Imprimir cheque. |
| **Reportes contables › Comprobantes en ZIP (respaldo DGI)** | (I6) Todos los comprobantes publicados de un **año fiscal** o un **rango**: facturas y notas de crédito en PDF (el que se envió o uno nuevo), recibos de cobros y abonos, los documentos adjuntos a las facturas y pagos de proveedores y los recibos de los gastos (asientos con adjuntos y reembolsos de la nómina), cada cosa en su carpeta, con `INDICE.csv` (abre en Excel; dice qué documento no tenía adjunto) y `LEEME.txt`. La DGI pide guardarlos **5 años**. Se prepara en segundo plano (acción planificada «preparar los ZIP de comprobantes») de uno en uno, sin cargar todo en memoria; el ZIP se parte en piezas de 40 MB guardadas como adjuntos (en R2) y, si el servidor se reinicia, la pieza a medias se rehace. Llega un aviso a quien lo pidió. Lo piden Gerencia y contabilidad; solo entra lo que esa persona puede ver. |
| **Analítica** | Plan «Canal de venta» con «Tienda física (La Chorrera)» y «Tienda en línea». Se elige en la columna Analítica de cada línea de factura. |

Los reportes solo los ve quien tiene permisos de contabilidad (grupo «Mostrar
funciones de contabilidad: solo lectura» o superior).

## Cómo leer las fechas: saldos y movimientos

Toda la barra de periodo es una sola para los diez reportes. Hay **dos clases de cifra** y la pantalla dice cuál es cada una:

| Clase | Qué es | Qué fecha usa | Ejemplos |
|---|---|---|---|
| **Saldo** (a una fecha) | Cuánto hay o cuánto se debe en ese día | Solo el **«Hasta»** (en esos reportes se llama «Al»). Mover el «Desde» no lo cambia | Dinero en bancos y caja, Te deben, Debes, Vencido, **ITBMS acumulado / Saldo a favor**, Balance general, Por cobrar, Por pagar, saldo final del balance de comprobación y del libro mayor |
| **Movimiento** (de un periodo) | Lo que pasó entre dos fechas | «Desde» y «Hasta» | Ventas, Utilidad, ITBMS del periodo (ventas − compras), Estado de resultados, Flujo de efectivo, movimiento del libro mayor, Analítica |

Por eso **«Dinero en bancos y caja» no cambia con «Este mes»**: es un saldo y «Este mes», «Este trimestre», «Esta quincena», «Esta semana», «Hoy» y «Este año fiscal» terminan todos hoy. Cambia con «Mes pasado» (al último día de ese mes) o al escribir otra fecha «Hasta». **Lo vencido** se mide contra esa misma fecha: una factura que vence el 3 no está vencida «al 30 del mes anterior».

Los atajos (hora de Panamá, `America/Panama`; la del usuario si tiene otra configurada) **terminan hoy**, menos «Mes pasado». Son los mismos en los reportes, en el formulario de Consolidación (elige uno y se llenan el «Desde» y el «Hasta») y como filtros de las listas de Presupuestos y Consolidación, donde muestran lo que **toca** ese periodo (un presupuesto de todo el año sale en «Este mes»; uno que empieza mañana no, porque el atajo termina hoy):

| Atajo | Desde → hasta |
|---|---|
| Hoy | hoy → hoy |
| Esta semana | el lunes (la semana va de lunes a domingo) → hoy |
| Esta quincena | el día 1 (del 1 al 15) o el 16 (del 16 a fin de mes) → hoy |
| Este mes | día 1 → hoy |
| Mes pasado | día 1 → último día del mes pasado |
| Este trimestre | primer día del trimestre del año fiscal → hoy |
| Este año fiscal | primer día del año fiscal → hoy (el cierre fiscal es el de la empresa, 31 de diciembre) |

Para ver el año completo (o una fecha futura) se escribe el «Hasta» a mano; la pantalla avisa que esa fecha todavía no llega. Una fecha «Desde» posterior a «Hasta» se corrige sola en la pantalla y en el servidor da un error claro. «Comparar» compara «Hoy» con ayer, una semana o quincena con los días justo antes (o, si empieza el día 1, con el mismo tramo del mes anterior) y el balance general, que es de una fecha, con la misma fecha un mes antes (o un año antes).

**ITBMS: periodo y acumulado.** La tarjeta «ITBMS por pagar» del Resumen y el reporte **Resumen de ITBMS** muestran las dos cosas, cada una con su fecha: lo **del periodo** (ventas − compras, «del 1 al 14 oct») y el **acumulado «al 14 oct»**, que es el saldo de la cuenta de ITBMS hasta el «Hasta», medido igual que el Balance general (solo asientos publicados): suma los meses anteriores y descuenta lo que ya se pagó. Si lo que se pagó o las compras superan a las ventas, el acumulado es un **«Saldo a favor»** (en verde, con ese nombre; nunca un negativo en «por pagar»). La cuenta o cuentas de ITBMS salen de la configuración de los impuestos de venta y compra (la cuenta de su reparto «de impuesto»); el reporte las lista con su saldo. Las retenciones de ITBMS no se tocan: en el plan instalado no hay cuenta ni impuesto de retención de ITBMS (la única «Retenciones a depositar», 2440000, es de salarios).

«**Todo conciliado**» en la tarjeta del banco —y el paso «Bancos, Yappy, tarjeta y caja conciliados» del Cierre de mes y la guía de cierre de Brian, que usan la misma cuenta (`dcasa.cierre.mes._bancos_por_cruzar`, sobre `_saldos_bancos`)— significa que no queda ningún movimiento del extracto sin conciliar **ni cobro o pago registrado** (en la factura, con «Registrar pago») esperando su movimiento del banco o de la caja: esos cobros y pagos esperan en «Recibos pendientes» / «Pagos pendientes» y no suman al dinero del banco hasta que se cruzan. Cuando hay algo por cruzar, la tarjeta dice cuántos y de cuánto.

**Vencido y a favor.** «Vencido» (en el Resumen, en Por cobrar y en Por pagar) es lo vencido que **de verdad se debe**: el
cobro sin aplicar o la nota de crédito de un cliente baja lo vencido de **ese** cliente, nunca lo de otro. Lo que queda
a favor de clientes (cobros registrados sin escoger su factura, anticipos, notas de crédito) o a tu favor con
proveedores va aparte, con ese nombre. Antes se sumaba todo junto y salía en negativo («Vencido ($1,579.79)» en las
capturas de la dueña del 2026-10-16), y el aviso «Hay cobros vencidos» se escondía aunque hubiera facturas vencidas.
«Te deben» sigue siendo el saldo neto de la cuenta por cobrar (cuadra con el Balance general).

**Utilidad sin costo de ventas.** Si en el periodo hay ventas y el **costo de ventas está en cero**, la mercancía vendida
no descontó su costo en la contabilidad y la «utilidad» sale igual a las ventas (margen 100 %): no es ganancia. La
tarjeta «Utilidad» del Resumen lo dice («Sin costo de ventas: no es ganancia»), el Resumen lo pone en sus alertas y el
Estado de resultados (pantalla, Excel y PDF) y Brian lo avisan. Cómo registrar el costo (valoración del inventario o
asiento de cierre) lo decide la contadora; mientras tanto, la **ganancia bruta** estimada (venta menos costo del
producto, sin restar gastos) está en el Inicio.

**Por qué las ventas del Inicio y las de Contabilidad no son iguales.** El Inicio cuenta **pedidos vendidos**: el pedido
completo, el día de su última factura. Contabilidad cuenta los **apuntes de ingresos** con fecha en el periodo. Se
apartan por dos razones:

- facturas sin pedido o de pedidos que aún no están facturados por completo: Contabilidad las suma, el Inicio no;
- pedidos vendidos en esas fechas con abonos o facturas de otros días, como el **abono de un apartado**: el Inicio cuenta
  el pedido completo el día del saldo, Contabilidad solo lo facturado en esas fechas.

Cuando no cuadran, el Inicio lo dice con la resta exacta y su signo («Contabilidad dice $X sin ITBMS para estas fechas: $Y
más/menos que aquí»), y al tocarlo abre las facturas de esos dos grupos (con la lista de facturas, montos sin ITBMS). Lo
vendido del Inicio más esa diferencia es siempre la cifra de «Ventas» de Contabilidad. En las capturas del 15 y 16 de
octubre de 2026 la diferencia ($221.38 sin ITBMS) era una sola factura sin pedido.

**«Vencido» nunca pasa de lo que el tercero debe.** Si un cliente pagó hoy y el cobro todavía no se aplicó a su factura
vencida, no debe nada: no sale como vencido, y lo que pagó de más sale «a favor». El cierre de mes dice también lo que
queda a favor de clientes.

**«Forma de pago» de la factura** (2026-11-19, `dcasa_interfaz/models/forma_pago.py`): el diario de los pagos aplicados, con la misma
definición de «cobro» del tablero (pagos de clientes en proceso o pagados). **Pregunta abierta para la contadora (no se ha
decidido):** un cobro conciliado directo con una línea del extracto del banco, sin un pago de Odoo de por medio, no cuenta
como forma de pago (tampoco en «Cobrado por forma de pago»). Para que esa factura no se confunda con una sin cobrar, la
columna dice «Sin pago registrado» (pagada, pero sin un pago de Odoo del que sacar el diario; una factura sin cobrar sigue en
blanco). ¿Debe esa factura contar con el diario del banco del extracto?

La auditoría completa (qué se revisó, qué se encontró y qué le preguntamos a la contadora) está en [AUDITORIA_CONTABLE.md](historico/AUDITORIA_CONTABLE.md).

## El envío no es venta: envíos por pagar al chofer (para la contadora)

Pedido de la dueña (2026-12-10): «los envíos los tienen que descontar a nivel contable… solamente lo estamos trabajando
con unos empleados que son externos, pero que no son de casa… hay que pagarles; si no, se inflaría la contabilidad.
Sería bueno poder separarlo y verlo visualmente separado en la contabilidad… preferiblemente no en el dashboard, pero sí
a nivel contable, que lo podamos ver en los balances». Código: `dcasa_envios/models/por_pagar.py` (decisión A8 de
[DECISIONES_CONTABLES.md](DECISIONES_CONTABLES.md)).

La factura del cliente **no cambia** (lleva los productos y el envío, como siempre). Lo que cambia es **a qué cuenta va
la línea del envío**: en vez de ventas, a una cuenta de pasivo, porque esa plata se le debe al chofer externo. Cuando
Bodega despacha (o, si la factura se publica después, al publicarla) queda el **envío por pagar** de esa venta;
pagarlo hace la factura del proveedor al chofer y el pago.

El **flete hasta la empresa de transporte** que paga la compra web sin precio de la tabla (2026-12-14, $5.00 de
fábrica; [ENVIOS.md](ENVIOS.md)) es una línea de envío más (`DCASA-ENTREGA`): con la cuenta puesta va al pasivo y se le
paga al chofer que lleva el pedido hasta Ferguson u otra empresa de transporte. Lo que esa empresa cobra hasta el
destino lo paga el cliente aparte: no pasa por D'CASA.

### Qué se configura (Envíos › Ajustes de envíos por pagar)

Lo cambian Gerencia y contabilidad (`account.group_account_user` o superior; la Vendedora y Caja no, aunque facturen); cada cambio deja una nota en la ficha de la empresa
con quién lo cambió y qué había antes. **Los tres vienen vacíos de fábrica: el número de la cuenta lo escoge la
contadora** (el sistema no trae ni inventa ninguno).

| Ajuste | Qué es | Reglas |
|---|---|---|
| **Cuenta de los envíos por pagar** | Donde queda lo cobrado por envío hasta pagárselo al chofer | Pasivo corriente o no corriente, de la misma empresa; **nunca** la de cuentas por pagar (proveedores), la de un impuesto (la que usa el ITBMS) ni la de anticipos de clientes: el sistema no las acepta |
| **Chofer de siempre** | El contacto al que se le hace la factura si nadie escoge otro | Cualquier contacto; al pagar desde la pantalla se puede escoger otro chofer (D'CASA trabaja con varios) |
| **Diario con que se le paga al chofer** | De dónde sale la plata | Banco o efectivo |

**Mientras la cuenta esté vacía todo sigue como hoy**: el envío de la factura va a ingresos (la cuenta del producto), al
despachar no se prepara nada y Contabilidad no ve nada nuevo. Con la cuenta puesta pero sin chofer o sin diario, el
envío ya va al pasivo y el envío por pagar **aparece igual** en la lista al despachar (la lista dice todo lo que el
balance dice que se debe); el chofer y el diario solo hacen falta para **pagarlo**, y pagar dice cuál falta. El aviso
de Telegram sale solo con los dos puestos.

**No encender la cuenta durante una promoción de envío gratis hasta que la dueña decida** qué se le paga al chofer en
ese caso: con el envío gratis, el cliente no paga envío y al chofer le toca **$0** por esa venta (con una promoción que
solo rebaja, el envío menos la rebaja). Si el chofer igual cobra su viaje, eso es un gasto de D'CASA y no sale de aquí.

**La línea queda marcada.** Cada línea de envío que va a la cuenta queda marcada en el asiento («Envío por pagar al
chofer»). Lo que se le debe, el pago y el cuadre del Inicio salen de esas líneas marcadas, **no del ajuste de hoy**:

- **Cambiar o vaciar la cuenta después** no deja nada varado: lo ya facturado se le paga al chofer contra la cuenta
  donde quedó (la vieja), que queda en cero; lo que se facture después va a la nueva (o a ventas, si se vació).
- La **nota de crédito sigue a la factura que devuelve** («Revertir», o hecha desde la venta sin enlace: las líneas ya
  publicadas de los mismos renglones): el envío vuelve a la cuenta donde quedó, con la marca, aunque hoy el ajuste sea
  otro o esté vacío; el de una factura **de antes** de poner la cuenta vuelve **por ventas**, sin marca (también tras
  «Actualizar impuestos y cuentas»). Solo sin factura a la que seguir manda el ajuste.
- **«Duplicar»** una factura no copia la deuda con el chofer: la copia no es de ninguna venta despachada, así que su
  envío va a su cuenta normal (ventas) y sin marca.
- En el **borrador**, «Actualizar impuestos y cuentas» o cambiar el producto de la línea **no** devuelven el envío a
  ventas; con la cuenta vaciada, «Actualizar impuestos y cuentas» sí lo devuelve (y le quita la marca).
- **Una factura de varias ventas** (Caja selecciona varias y «Crear factura»): cada venta queda con **su** envío; una
  venta sin envío facturada junto a otra que sí lo lleva no queda debiéndole nada al chofer.

### Qué asienta cada paso

P = productos sin ITBMS, E = envío sin ITBMS, I = ITBMS, A = rebaja de la promoción del envío. Los montos salen de cada
factura; aquí no hay cifras.

| Paso | Debe | Haber |
|---|---|---|
| **Factura con envío** (la cuenta puesta) | Cuentas por cobrar del cliente P + E + I | Ventas P · ITBMS por pagar I · **Envíos por pagar E** |
| **Factura con la promoción del envío gratis** | Cuentas por cobrar P + I | Ventas P · ITBMS I. En el pasivo, la línea del envío (haber E) y la de la promoción (debe E) se anulan: queda en cero y al despachar no hay nada que pagar |
| **Promoción que solo rebaja (abono)** | Cuentas por cobrar P + (E − A) + I | Ventas P · ITBMS I · Envíos por pagar E − A (al chofer se le paga lo que pagó el cliente) |
| **Retiro en tienda** (línea de envío en $0) | — | La línea en $0 sigue en ventas, sin monto; al despachar no queda nada por pagar |
| **Bodega valida la entrega** (o se publica la factura de una venta ya despachada) | — | **Ningún asiento**: queda el registro «envío por pagar» de la venta (una sola vez, aunque salga en dos partes) |
| **Se le paga al chofer: la factura del proveedor** | **Envíos por pagar E** (la cuenta donde quedó el envío) | Cuentas por pagar del chofer E (sin impuestos: al chofer no se le cobra ITBMS) |
| **Se le paga al chofer: el pago** (diario escogido) | Cuentas por pagar del chofer E | La cuenta de salida del método de pago del diario. De fábrica los métodos de Banco y Efectivo no tienen una (el sistema no se la pone), así que va a **«Pagos pendientes»** (la del plan de Panamá) y el pago queda «en proceso» hasta cruzarlo con la salida de la caja o del banco (Bancos › Conciliación, pestaña «Cobros y pagos sin movimiento»). La factura del chofer sí queda pagada |
| **Nota de crédito de la venta** (la reversión copia las cuentas) | Ventas P · ITBMS I · **Envíos por pagar E** | Cuentas por cobrar P + E + I |

Con todo pagado, la cuenta de los envíos queda en cero. En el **balance general** aparece en su propia fila del pasivo
corriente (o no corriente, según su tipo) mientras haya algo por pagar; en el **estado de resultados** el envío ya no
entra en ventas.

Lo que hay que saber:

- **ITBMS**: se respeta el impuesto que ya trae cada línea; esto no lo cambia. El producto de la tienda web
  `DCASA-ENTREGA` se crea sin ITBMS; `DCASA-FLETE` (el flete que se escribe en la venta) toma el impuesto de venta que
  la empresa tenga por defecto al instalarse (en una base nueva de prueba, ninguno). El de producción se ve en la ficha
  de cada producto. Si la línea lleva ITBMS, el ITBMS va a su cuenta de impuesto y al pasivo va solo el envío sin ITBMS;
  al chofer se le paga eso. **Pregunta abierta para la contadora:** ¿el envío lleva ITBMS? (ya estaba en
  [ENVIOS.md](ENVIOS.md)).
- **Nota de crédito antes de pagarle al chofer**: si la nota toca el envío, el monto de hoy ya no es el del despacho y
  **no se paga nada** (ni en la pantalla, ni por Telegram, ni por Brian): sale el aviso «La factura cambió después del
  despacho… cuánto se le paga al chofer en ese caso lo deciden Gerencia y la contadora». El registro se queda «Por
  pagar» con el monto del despacho.
- **Nota de crédito después de pagarle**: el pago no se toca; la cuenta de los envíos queda **al debe** por E (en el
  balance, una fila del pasivo en negativo) hasta que Gerencia y la contadora decidan qué se hace (cobrárselo al chofer,
  dejarlo como gasto…). **No hay regla en el sistema: es pregunta abierta.**
- **La factura se publicó después del despacho** (se facturó tarde, o un anticipo antes y la factura final después): al
  despachar no había nada que pagar; al publicar la factura aparece el envío por pagar (y llega el aviso). Si algo
  fallara ahí, Brian lo prepara cuando se le pide pagarlo. Nunca hace fallar la factura.
- **Lo facturado antes de poner la cuenta** no cambia: su envío se queda en ventas y al despacharlo no queda nada por
  pagar desde la cuenta (ese chofer se paga como hasta hoy).
- **Factura hecha a mano, sin venta**, con el producto de flete: sigue yendo a ventas (no hay entrega de la que pagar).
- **Comisiones**: no cambian (ver [Comisiones](#comisiones-y-el-envío-sin-cambios)).

### Pagar: la pantalla, Telegram y Brian

- **Envíos › Envíos por pagar** (Gerencia y contabilidad): la lista con «Por pagar» y «Pagados», agrupable por chofer.
  «Pagar al chofer» abre una ventana para **escoger o confirmar el chofer** (de fábrica, el de siempre) y paga.
  Con el módulo `dcasa_choferes_cuentas`, si el pedido lo entregó un chofer de la pantalla `/choferes` que tiene su
  «Contacto para pagarle» ligado, la ventana **propone** a ese contacto (se puede cambiar; nunca paga solo). Si el viaje
  va en camino, salió «No estuvo en casa» o «Se devolvió», o no hubo viaje de chofer, no propone nada y sale el de
  siempre; en un viaje fallido la ventana muestra el estado y la nota del chofer y **decide Gerencia**. **Envíos ›
  Cuenta por chofer** (los mismos permisos) suma, por chofer y fechas, lo entregado, lo por pagar y lo ya pagado. Ver
  [CHOFERES.md](CHOFERES.md#ligar-la-deuda-al-chofer-dcasa_choferes_cuentas).
- **Telegram**: al despachar le llega a quien puede pagar (y tiene su Telegram vinculado a Brian) la tarjeta con
  «Permitir» y «Rechazar», al chofer de siempre. Sale **después** de guardar la entrega (Telegram no la retiene). Si lo
  llevó otro chofer: «Rechazar» y pagarlo desde la pantalla.
- **Brian**: `pagar_envio_al_chofer` (sensible: una persona la confirma). Ver [Brian](#brian).

Pagarlo lo hace la persona que lo pide, con sus permisos (nunca con sudo sobre la contabilidad), **una sola vez por
venta**; deja una nota en la venta con el chofer, el monto, el diario, la factura y quién pagó. Si dos personas lo pagan
al mismo tiempo, a la segunda le dice que ya se pagó (o que otra persona lo está pagando) y no hace otro pago, también
en la tarjeta de Telegram. Un error del pago **nunca** hace fallar la entrega. Los agentes de IA no pueden pagar ni
cambiar los ajustes.

Límites conocidos (a propósito, sin daño):

- Si lo que preparó la tarjeta se deshace dentro de la misma operación (un error más adelante, en su savepoint), la
  tarjeta de Telegram igual puede llegar; tocar «Permitir» no paga nada: contesta que ya no está pendiente.
- Cada línea de factura de cliente hace unas pocas consultas más (2 a 4) para saber si es un envío por pagar.
- Las tarjetas cuentan para el freno de Brian de acciones por minuto de cada persona (`limite_por_minuto`): si Bodega
  despacha muchas entregas en un minuto, alguna puede quedarse sin tarjeta; el envío por pagar igual queda en la lista
  y se paga desde **Envíos › Envíos por pagar**.

### Inicio

La dueña lo pidió «preferiblemente no en el dashboard»: **el Inicio no cambia** (la cifra de ventas sigue siendo lo
facturado sin ITBMS, como la factura, y no hay una línea aparte de productos y envíos). El «cuadre con Contabilidad» del
Inicio resta las líneas marcadas como envío por pagar, así que no muestra una diferencia que no existe, tampoco después
de cambiar o vaciar la cuenta. Brian (`reporte_del_dia`) sí da `productos_sin_itbms` y `envios_sin_itbms` cuando hubo
envíos.

Capturas (base de prueba, datos inventados, cuenta «EJEMPLO»): `docs/capturas/envios_por_pagar/` (la lista, «Pagar al
chofer» y los ajustes; computadora y celular).

### Comisiones y el envío (sin cambios)

Las comisiones y las metas **no se cambiaron** (cambiarlas necesita el «sí» de la dueña y la escalera de vendedores no se
cambia hacia atrás). Hoy cuentan el subtotal sin ITBMS de la factura (`amount_untaxed_signed`), que **incluye el
envío**: la atribución de la Zona de ataque (`dcasa_zona_ataque/models/atribucion.py`), la comisión de vendedores y su
freno de 30 días (`dcasa_socios/models/vend_comision.py`, `account_move_vend.py`) y la meta de ventas de la nómina
(`dcasa_nomina/models/meta_ventas.py`); también los resultados de la Zona de ataque (`resultados.py`,
`resultados_api.py`). Los puntos de Socios de los clientes usan el total con ITBMS (`dcasa_socios/models/dcasa_compra.py`),
que también lo incluye. La comisión de la tienda web (`dcasa_comision_web`) ya deja el envío afuera. **Pregunta abierta
para la dueña:** ¿deben dejarlo afuera? Si dice que sí, se cambia hacia adelante (la escalera de vendedores no es
retroactiva y lo ya acreditado no se recalcula).

## Usuarios

Odoo Community no limita la cantidad de usuarios: se crean todos los que hagan falta
(Ajustes › Usuarios). El cobro «por usuario» es de Odoo Enterprise/Odoo.sh, que D'CASA
no usa.

## Nómina, consolidación y lo que sigue en desarrollo

- **Nómina y reembolsos en nómina**: ya están construidos en `dcasa_nomina` (menú **Nómina**; guía en
  [docs/NOMINA.md](NOMINA.md)): fichas de colaboradores, planilla quincenal (seguro social, seguro educativo e ISR),
  décimo tercer mes, vacaciones, prima, liquidación y asiento automático. Las tasas de la ley las **valida el
  contador** antes de poder confirmar una planilla.
- **Consolidación**: construida en `dcasa_consolidacion` (Facturación › Reportes contables › Consolidación; guía en
  [docs/CONSOLIDACION.md](CONSOLIDACION.md)): estados financieros de varias empresas con eliminaciones entre ellas.
- **Facturación electrónica DGI (SFEP)**: sigue **en desarrollo** (pantalla «En desarrollo»): exige contrato con un PAC
  autorizado; el envío de cada factura, el CUFE y el QR se integran con la API del PAC elegido
  (`dcasa_fe_pa`, [docs/FACTURA_ELECTRONICA.md](FACTURA_ELECTRONICA.md)).

## Brian

Lectura (grupo de contabilidad): `resumen_contable` («¿cuánto gané este mes?», «¿cuánto ITBMS
debo este mes?» y «¿cuánto ITBMS debo en total?»: da lo del periodo y, aparte, el **acumulado por pagar o saldo a favor** a la fecha final), `antiguedad_saldos` («¿quién me debe?»), `comparar_periodos`, `reporte_contable`
(incluye el flujo de efectivo) y `guia_cierre_mes` (cuenta también los cobros y pagos que esperan su movimiento) y `movimientos_por_conciliar` (movimientos del extracto **y** cobros y pagos sin cruzar, cuántos y de cuánto; solo los muestra). `reporte_contable` con `itbms` trae igual el acumulado y el saldo de cada cuenta de ITBMS. **Sensible** (la gerencia contable confirma
con un clic): `cerrar_mes`.

Envíos por pagar al chofer (`dcasa_envios/models/herramientas_por_pagar.py`, Gerencia y contabilidad: `account.group_account_user`; los
agentes de IA no pagan ni cambian los ajustes):

| Herramienta | Qué hace | Nivel |
|---|---|---|
| `envios_por_pagar(todos?)` | Lo que se le debe a los choferes (venta, entrega, cliente, monto) y su total; con `todos`, también lo ya pagado y a qué chofer | lectura |
| `pagar_envio_al_chofer(entrega, chofer?)` | Factura del proveedor al chofer (el de siempre o el que se diga) contra la cuenta donde quedó el envío y el pago por el diario; una vez por venta. `entrega`: la entrega, la venta o el número de registro de la venta (`#26`, así lo mandan la pantalla y Telegram) | sensible |
| `ver_ajustes_de_envios_por_pagar()` | La cuenta, el chofer de siempre, el diario y si el envío ya va al pasivo | lectura |
| `cambiar_ajustes_de_envios_por_pagar(cuenta?, chofer?, diario?, vaciar?)` | Cambia los ajustes (o los vacía: el envío vuelve a ser venta) | sensible |

## Plan

Brechas con Enterprise, fases siguientes y lo que **requiere contador**:
`docs/auditoria/ronda6/contabilidad-plan.md`.

## Pruebas

`scripts/test.sh dcasa_contabilidad`: el balance de comprobación cuadra, la ecuación
contable del balance general se cumple, el ITBMS (débito − crédito) coincide con las
facturas, la conciliación con factura, parcial, con cuenta de gasto y automática,
la importación de CSV sin duplicados, el presupuesto (real y %), el cheque en letras y
los permisos. Fase 1 (`tests/test_fase1.py`): comparativos (periodos y variaciones), flujo
de efectivo que cuadra con los bancos (también con depreciación y actividad elegida),
antigüedad a fecha de corte que coincide con el saldo contable, resumen, cierre de mes con
bloqueo y reapertura, reglas de conciliación (automática, manual, de tercero) y extractos
CSV con formato, OFX y CAMT sin duplicar.
Auditoría de los reportes (`tests/test_auditoria.py`, con datos de `tests/datos_auditoria.py` y el cálculo independiente en SQL de `tests/oraculo_sql.py`): cada reporte y cada tarjeta se cruza contra los apuntes publicados para un día, la semana, el mes, el año, un periodo que cruza el cierre fiscal y varias fechas de corte; los atajos de fechas se prueban en sus bordes (semana que cruza mes y año, quincena de febrero, año bisiesto, otro cierre fiscal, hora de Panamá contra UTC) y hay una prueba con dos empresas. Cómo repetirlo: `scripts/test.sh dcasa_contabilidad`.
Presupuestos (`tests/test_presupuesto.py`, con `tests/oraculo_presupuesto.py`): lo real de cada línea se cruza contra los apuntes publicados en 9 periodos × 9 tipos de línea (ingreso, gasto, dos canales, banco, préstamo, capital, mobiliario), con cifras a mano (nota de crédito que resta, borradores y cancelados fuera, periodo parcial), planeado en cero, color de ingreso contra gasto, totales sin doble conteo, tiempo transcurrido, dos empresas y los atajos de fechas de la lista en sus fechas borde.
Cierre y conciliación (`tests/test_cierre_conciliacion.py`): el paso de bancos del cierre, la tarjeta del Resumen y la pantalla de Conciliación ven lo mismo (contra un conteo aparte en SQL); un cobro de caja registrado y sin cruzar ya no pasa como «Todo conciliado» y se puede cruzar desde la pantalla (también un pago a proveedor, y con el mes cerrado). La guía de cierre de Brian tiene su prueba en `dcasa_brian/tests/test_herramientas_contabilidad.py`.
Pantallas propias (`tests/test_pantallas.py`): reportes, conciliación y «En desarrollo» comparten la raíz
`.o_dc_conta.o_action`; Odoo pone a todo `.o_action` en columna con `overflow: hidden`, así que sin la regla propia de
`contabilidad.scss` la pantalla no baja y la barra de pestañas se aplasta. La prueba vigila esa regla (se comprobó en un
navegador con una tabla de 2,500 px).
