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
| 2 | Avisos **push** con app instalable | **Fuera de esta entrega** (ver «Lo que falta») |
| 3 | Antes de tomar: **zona, km y qué lleva, sin dinero**; dirección y teléfono solo al tomarlo | `_vista_disponible` y `_vista_tomada` (lista blanca en `motor/reglas.py`) |
| 4 | Viaje fallido: **Gerencia decide caso por caso** con una nota | «No estuvo en casa» exige nota; «Volver a ofrecer» lo decide Gerencia o la Zona; el pago no se toca |
| 5 | «Se devolvió»: **solo avisa a Bodega y a Gerencia** (no inventario, no dinero) | `_avisar_devuelta` |
| 6 | Al entregar: **nota y foto opcionales** | `_marcar` |
| 7 | Al cliente solo en «Mi cuenta» al inicio | **No se tocó Mi cuenta** en esta fase |
| 8 | Disponible cuando la **salida de bodega está lista y el pedido pagado completo**; Bodega puede despachar sin chofer; si nadie lo toma, **Bodega recibe aviso** | `_salidas_listas` / `_sincronizar`; el aviso: `_avisar_sin_tomar` (ver «Pedido sin tomar») |

## Cómo funciona

1. **Gerencia da de alta al chofer** (Envíos › Choferes): nombre y celular. Toca **«Dar un PIN nuevo»** y se lo dicta (sale
   un PIN de 6 números, una sola vez). El chofer **no es usuario de Odoo**.
2. El chofer abre `/choferes` en su celular, entra con su **celular + PIN** y **elige su propio PIN**.
3. **Un pedido aparece como disponible** cuando: va a domicilio (el mismo criterio de «envío» del panel de Bodega), su salida
   de bodega está **lista con todo apartado** y el pedido está **pagado completo** (un abono no basta). Lo calcula
   `dcasa.chofer.entrega._sincronizar` con las mismas funciones del panel de Bodega (`dcasa.bodega`): cada 5 minutos por un
   cron y, además, cuando un chofer abre su lista (a lo más una vez por minuto).
4. El chofer ve en su lista **ENT-00042 · zona · km · qué lleva** (productos y cantidades). La lista va **por cercanía y zona**: lo
   más cerca de la tienda primero (los km de cada zona, los mismos que ya ve), con los pedidos de la misma zona juntos; los que no
   tienen km al final, por zona (`motor/reglas.py::clave_de_cercania`). Sirve igual para «Lo que llevas». No agrega ningún dato ni
   precio: solo ordena lo que ya se muestra. Abre el pedido, toca **«Tomar
   este pedido»**. Solo uno lo gana (ver «El candado»).
5. Ya tomado ve el **nombre de pila**, la **dirección**, cómo reconocer el sitio, quién recibe, el **teléfono** (con
   «Llamar»), **«Avisar que llegué»** por WhatsApp, el teléfono de respaldo, la foto de la casa y **Waze / Google Maps**. Es
   la misma ficha del QR del comprobante (`dcasa.ubicacion.entrega._para_el_chofer`): no se duplica nada.
6. Al terminar marca **Entregado**, **No estuvo en casa** o **Se devolvió**, con nota y foto:
   - Entregado: nota y foto opcionales.
   - No estuvo en casa / Se devolvió: la **nota es obligatoria** (mínimo 3 letras: Gerencia y Bodega necesitan saber por qué).
   La foto pasa por el mismo limpiador del QR (`casa.procesar_foto`): sin EXIF ni GPS.
7. Lo que cerró queda en «Lo que cerraste hace poco» (3 días) **sin dirección ni teléfono**: al cerrar, al soltarlo o al
   reasignarlo, el chofer deja de ver esos datos.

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

### Estados

`pendiente` (a domicilio, aún no listo) → `disponible` → `tomada` → `entregada` / `no_estuvo` / `devuelta`. Además
`cancelada` («ya no hace falta»: Bodega despachó sin chofer, o se canceló la salida o la venta). Los pasos permitidos están en
`motor/reglas.py::TRANSICIONES` (probados): nadie entrega lo que no tomó, nada sale de «entregada» ni de «devuelta»; de
«no estuvo» solo se vuelve a «disponible» si Gerencia o la Zona lo ofrece otra vez (cuenta un intento más).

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

## Lo que el chofer nunca ve

Precios, totales, facturas, pagos, **el número de la venta**, la vendedora, conversaciones, correo, cédula, otras direcciones
y su propio **saldo**; tampoco los pedidos de otro chofer. Se garantiza en capas:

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
- **CSRF** en todos los formularios; **sin `<script>`**; CSP con nonce (`default-src 'none'`); `Cache-Control: no-store`,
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
| Escribir estado o chofer por RPC | nadie | nadie | nadie | nadie | nadie |

Las reglas de registro (`security/choferes_security.xml`) replican «solo lo suyo» de las vendedoras. El hash del PIN solo lo
lee un administrador (`groups='base.group_system'`). Los métodos públicos nuevos están en la `LISTA_BLANCA` de
`TestSuperficieRpc` con su motivo.

## Pantallas del panel

- **Envíos › Choferes**: lista y ficha con «Dar un PIN nuevo», «Desbloquear», «Suspender», «Reactivar» y el rastro (chatter).
- **Envíos › Entregas de los choferes**: lista (botón «Actualizar»), ficha con «Asignar a un chofer», «Soltar», «Volver a ofrecer» y
  el libro; filtro «Nadie la tomó (se avisó a Bodega)» y columnas «Disponible desde» y «Se avisó a Bodega el» (opcionales).
- **Envíos › Ajustes de los choferes** (Gerencia y administradores): una sola ficha con los minutos del aviso «pedido sin tomar»
  (20 de fábrica; 0 apaga). Sin botones: es un formulario común y el permiso lo da el ACL; cada cambio queda en el rastro.
- La Guía (`guia.json`) trae «Dar de alta a un chofer y darle su PIN», «Ver, asignar o soltar los pedidos que llevan los choferes» y
  «Elegir cuánto esperar antes de avisar que nadie toma un pedido».

## Para instalarlo (y para replicarlo)

- Módulo `dcasa_choferes` (depende de `dcasa_envios`, `dcasa_ubicacion`, `dcasa_barras`, `dcasa_socios` y `dcasa_zona_ataque`). Está
  en `ODOO_MODULES` de `docker/entrypoint.sh` y en `MODULES` del `Makefile`.
- Hace falta `DCASA_PIN_PEPPER` (ya existe para los socios). **No hay cifras de D'CASA en el código**.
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

**El chofer nunca lo ve**: no es usuario de Odoo, el ACL de la cuenta y de la deuda es de contabilidad y Gerencia
(`account.group_account_user`), y las pantallas de `/choferes` no llevan ningún dato nuevo (probado con centinelas: monto, deuda,
venta y su contacto de pago no aparecen en sus páginas ni por el RPC de Odoo).

**Para volver atrás**: desinstalar `dcasa_choferes_cuentas` (quita la pantalla, el campo «Contacto para pagarle» y la propuesta;
`dcasa_envios` y `dcasa_choferes` quedan como estaban) o sacarlo de `ODOO_MODULES`.

## Lo que falta (anotado, no hecho)

- **Avisos push con app instalable** (decisión 2): el gancho es el momento en que `_crear_de` / `_transicion('disponible', …)`
  deja una entrega disponible, y `_soltar` / `_reofrecer`. Web Push necesita registrar dispositivos **sin usuario de Odoo** (el
  emisor de `mail/models/mail_push.py` los liga a un usuario): ruta propia de registro, `sw.js` en `/choferes/` y VAPID. Mientras
  tanto, la lista se **refresca sola cada minuto**; el respaldo es avisar a mano por WhatsApp.
- **Viajes por lote** y ruta sugerida de paradas (la lista ya va por cercanía y zona; falta armar el viaje y ordenar las paradas).
- ~~«Si nadie lo toma, Bodega recibe aviso»~~: hecho (ver «Pedido sin tomar»), una vez por oferta. A quién le llega quedó decidido (2026-12-11):
  Gerencia y administradores de Inventario, **sin** un grupo de Bodega aparte.
- ~~**Ligar la deuda al chofer** (`dcasa.envio.por.pagar`)~~: hecho en el módulo `dcasa_choferes_cuentas` (ver «Ligar la deuda al
  chofer» abajo): «Pagar al chofer» propone al chofer que entregó y hay una «Cuenta por chofer» para Gerencia y contabilidad. No se
  tocó cuándo nace la deuda ni el monto, y nada se paga solo.
- **Mi cuenta** con «En camino / Entregada / No pudimos entregarla» y el aviso «va en camino» (decisión 7).
- **Brian de lectura** («¿qué pedidos lleva Luis?»): `docs/BRIAN.md`.
- «Dejar» un pedido por el propio chofer y un tope de pedidos a la vez.
- **Una vendedora no asigna.** La dueña dijo que, si el pedido es por la web, lo asigna Gerencia o lo toma el chofer; para los
  demás pedidos hoy asignan Gerencia y la Zona. Falta su palabra de si una vendedora también puede asignar los que no son web.
- La política de privacidad debe decir que el chofer ve el nombre, la dirección y el teléfono del cliente mientras lleva su pedido
  (la redacta la asesoría legal): ver «Texto propuesto para la política de privacidad» abajo.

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

Para la asesoría: (1) el chofer **no** es usuario del sistema y no puede ver nada más que sus pedidos; (2) lo que ve se recorta
en el servidor con una lista de campos permitidos; (3) el código dice «nombre de pila» (la primera palabra del nombre), no el
nombre completo; (4) el número de días de la página del QR es el que ya dice la política hoy, no uno nuevo.

## Pruebas

`addons/dcasa_choferes/tests/` (todo con datos inventados): reglas y lista blanca (`test_reglas`), ficha, PIN y candado (`test_ficha`),
cuándo queda disponible, el candado de dos choferes, cómo sale un viaje, «se devolvió», asignar, el libro y las reglas de registro
(`test_entrega`), el aviso «pedido sin tomar» y sus ajustes (`test_aviso_sin_tomar`), las rutas por HTTP con dos choferes, CSRF, topes y sesión (`test_rutas`), el celular a 390 px con Chrome
(`test_navegador`) y los menús y la Guía (`test_menus_guia`). Además `TestSuperficieRpc` y, en el borde, `edge/test/` (rutas y
registro).

`addons/dcasa_choferes_cuentas/tests/`: la propuesta (entregado con y sin contacto ligado, en camino, «no estuvo», «se devolvió», sin
viaje, contacto archivado, cambiar el chofer, que abrir la ventana no paga y que no cambia monto ni nacimiento de la deuda,
`test_cuentas`); que las sumas de la cuenta coinciden con los pagos, los filtros de fecha y nombre y el agrupar por chofer sin leer la
ficha (`test_cuentas`); quién ve qué (contabilidad y Gerencia sí; vendedoras, Bodega, Zona, portal y público no), que ligar el contacto
no abre la ficha, los menús, la Guía y el chofer por HTTP y por RPC (`test_permisos`).
