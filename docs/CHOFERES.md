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
| 8 | Disponible cuando la **salida de bodega está lista y el pedido pagado completo**; Bodega puede despachar sin chofer | `_salidas_listas` / `_sincronizar` |

## Cómo funciona

1. **Gerencia da de alta al chofer** (Envíos › Choferes): nombre y celular. Toca **«Dar un PIN nuevo»** y se lo dicta (sale
   un PIN de 6 números, una sola vez). El chofer **no es usuario de Odoo**.
2. El chofer abre `/choferes` en su celular, entra con su **celular + PIN** y **elige su propio PIN**.
3. **Un pedido aparece como disponible** cuando: va a domicilio (el mismo criterio de «envío» del panel de Bodega), su salida
   de bodega está **lista con todo apartado** y el pedido está **pagado completo** (un abono no basta). Lo calcula
   `dcasa.chofer.entrega._sincronizar` con las mismas funciones del panel de Bodega (`dcasa.bodega`): cada 5 minutos por un
   cron y, además, cuando un chofer abre su lista (a lo más una vez por minuto).
4. El chofer ve en su lista **ENT-00042 · zona · km · qué lleva** (productos y cantidades). Abre el pedido, toca **«Tomar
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
  el libro. La Guía (`guia.json`) trae «Dar de alta a un chofer y darle su PIN» y «Ver, asignar o soltar los pedidos que llevan los
  choferes».

## Para instalarlo (y para replicarlo)

- Módulo `dcasa_choferes` (depende de `dcasa_envios`, `dcasa_ubicacion`, `dcasa_barras`, `dcasa_socios` y `dcasa_zona_ataque`). Está
  en `ODOO_MODULES` de `docker/entrypoint.sh` y en `MODULES` del `Makefile`.
- Hace falta `DCASA_PIN_PEPPER` (ya existe para los socios). **No hay cifras de D'CASA en el código**.
- Un negocio que no lo quiera no lo agrega a `ODOO_MODULES` (docs/REPLICAR.md §7).
- Después de desplegar: dar de alta a un chofer de prueba, dictarle el PIN, abrir `/choferes` en un celular y comprobar la lista.

## Lo que falta (anotado, no hecho)

- **Avisos push con app instalable** (decisión 2): el gancho es el momento en que `_crear_de` / `_transicion('disponible', …)`
  deja una entrega disponible, y `_soltar` / `_reofrecer`. Web Push necesita registrar dispositivos **sin usuario de Odoo** (el
  emisor de `mail/models/mail_push.py` los liga a un usuario): ruta propia de registro, `sw.js` en `/choferes/` y VAPID. Mientras
  tanto, la lista se **refresca sola cada minuto**; el respaldo es avisar a mano por WhatsApp.
- **Viajes por lote** y orden sugerido de paradas.
- **«Si nadie lo toma, Bodega recibe aviso»** (decisión 8): hoy Bodega ve la lista y puede despachar sin chofer; falta el aviso
  automático «sin tomar hace N minutos» (N configurable por Gerencia, vacío de fábrica).
- **Ligar la deuda al chofer** (`dcasa.envio.por.pagar`): hoy Contabilidad escoge el chofer al pagar. La entrega ya sabe quién la
  llevó y cómo salió; proponerlo en «Pagar al chofer» es una fase con revisión de dinero. No se tocó cuándo nace la deuda.
- **Mi cuenta** con «En camino / Entregada / No pudimos entregarla» y el aviso «va en camino» (decisión 7).
- **Brian de lectura** («¿qué pedidos lleva Luis?»): `docs/BRIAN.md`.
- «Dejar» un pedido por el propio chofer y un tope de pedidos a la vez.
- **Una vendedora no asigna.** La dueña dijo que, si el pedido es por la web, lo asigna Gerencia o lo toma el chofer; para los
  demás pedidos hoy asignan Gerencia y la Zona. Falta su palabra de si una vendedora también puede asignar los que no son web.
- La política de privacidad debe decir que el chofer ve el nombre, la dirección y el teléfono del cliente mientras lleva su pedido
  (la redacta la asesoría legal).

## Pruebas

`addons/dcasa_choferes/tests/` (todo con datos inventados): reglas y lista blanca (`test_reglas`), ficha, PIN y candado (`test_ficha`),
cuándo queda disponible, el candado de dos choferes, cómo sale un viaje, «se devolvió», asignar, el libro y las reglas de registro
(`test_entrega`), las rutas por HTTP con dos choferes, CSRF, topes y sesión (`test_rutas`), el celular a 390 px con Chrome
(`test_navegador`) y los menús y la Guía (`test_menus_guia`). Además `TestSuperficieRpc` y, en el borde, `edge/test/` (rutas y
registro).
