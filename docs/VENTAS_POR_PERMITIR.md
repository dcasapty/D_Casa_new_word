# Ventas por permitir (permiso de Gerencia para vender lo que no queda libre)

> **Desde el 2 de enero de 2027 también frena lo que está en cero**, aunque nadie lo tenga apartado (pedido del dueño: se
> estaba facturando lo que estaba en cero y las existencias quedaban en negativo). En el panel decide Gerencia, con esta
> misma ficha. En la tienda web y con Juan no se vende: sale «Agotado», no entra al carrito, Juan no lo cotiza y una
> cotización con algo agotado no abre el pago en línea. A un pedido ya confirmado solo Gerencia le
> suma algo que no queda libre, y queda anotado. Un pedido que ya trae un pago en marcha o hecho no se frena. El campo
> «Vender sin existencias» del producto ya no abre esa puerta. Donde abajo dice «apartado», léase «apartado o en cero».

Aprobado por el dueño el 26 de diciembre de 2026. Código: `addons/dcasa_existencias/models/permiso_venta.py` y
`permiso_despacho.py`; el panel del Inicio, en `addons/dcasa_interfaz` (`ventas_por_permitir.js`, `.xml`, `.scss`); los
ganchos del freno, en `addons/dcasa_catalogo/models/apartados.py`. Pruebas:
`addons/dcasa_existencias/tests/test_permiso_venta.py`.

## Qué es

El sistema no deja vender lo que está apartado para otro pedido («Lo apartado no se vende»). Ese freno **se queda**.
Pero mientras el inventario del sistema no coincida con la bodega, pasa esto: la cama sí está, el sistema dice que no
queda libre y Caja no puede cobrar. Para eso existe el permiso:

1. A la vendedora o a Caja el aviso del freno le ofrece **«Pedir permiso a Gerencia»**. La venta queda esperando y ella
   no toca el inventario. (El botón también está arriba, en el pedido.)
2. A Gerencia le llega el aviso a su bandeja (y a su Telegram, si Brian lo tiene conectado) y le aparece en el Inicio
   el panel **«Ventas por permitir»**, al lado de «Pagos por validar». El panel **solo existe cuando hay algo
   esperando**: sin nada, no ocupa lugar y «Pagos por validar» vuelve a todo el ancho. En el celular va debajo.
3. Cada ficha dice, en letra grande: el producto, cuántas pide, quién vende, para qué pedido está apartado (cliente y
   número) y desde cuándo («apartado hace 12 días»). Dos botones: **«Sí, véndela»** y **«No»**.
4. Si quien confirma el pedido es de Gerencia, no le pide permiso a nadie: el aviso trae «Decidir ahora» y le sale la
   misma ficha ahí mismo.

## Quién puede

| | Pedir permiso | Permitir o negar |
|---|---|---|
| Vendedora, Caja (personas del equipo, en el panel) | Sí | No |
| Gerencia y administradores | No lo necesitan: deciden ahí mismo | Sí |
| Tienda web, Juan, Brian, la Zona, cualquier agente de IA | **No** | **No** |

Para los de la última fila el freno sigue igual de estricto: no ven el botón, no pueden pedir el permiso y el permiso
«por hoy» no les vale. Un agente es un usuario agente (`_brian_es_agente`) o cualquier llamada que venga por Brian,
aunque el usuario sea de Gerencia. Quien no es de Gerencia no puede permitir ni negar, ni por la pantalla ni llamando
al sistema por fuera.

## Qué pasa al contestar

- **«No»**: la venta se queda sin confirmar. No pide motivo; hay una línea opcional que le llega a quien vende.
- **«Sí, véndela»**: la venta se confirma al momento. No pide motivo.
- **«¿Cuántas hay de verdad en bodega?»** (casilla opcional de la misma ficha): si Gerencia escribe un número, primero
  se corrigen las existencias de ese producto con un ajuste de inventario a su nombre, que queda en la **bitácora de
  bodega** («Gerencia contó al permitir una venta»), y luego sale la venta. Todo en un paso: si la venta no se puede
  confirmar por otra razón, tampoco queda el ajuste.
- **«Sí, y no me preguntes más por este producto hoy»**: además, las demás ventas de ese producto que haga el equipo
  en el panel ese día salen sin preguntar. Vence solo al terminar el día (hora de Panamá). Cada venta que sale así
  queda anotada igual: quién vendió y quién dio el permiso del día.

El permiso vale para **ese pedido y esas cantidades**. Si el pedido cambia mientras espera (otra cantidad, otra
línea), al contestar se cierra solo y hay que pedirlo otra vez. Si la venta se anula, se borra o se confirma por otro
lado (un pago en línea), su permiso se cierra solo. Un pedido tiene un solo permiso abierto, y dos personas no pueden
contestar el mismo: la segunda lee «esta venta ya se permitió».

Todo queda anotado y no se edita ni se borra: quién pidió, quién permitió o negó, cuándo, la nota si la hay, producto,
cantidad y de quién era el apartado. Se ve en **Ventas › Ventas por permitir** y en el historial del pedido.

## Qué pasa con las existencias

- **Al permitir** no se mueve nada (salvo que Gerencia haya contado). El otro pedido conserva su apartado. La salida
  del pedido permitido queda «esperando», sin nada apartado.
- **Al entregar**, la salida de un pedido permitido se valida como cualquier otra: lo permitido toma su cantidad pedida
  aunque el sistema no lo tenga apartado (sin pasar de lo que Gerencia permitió; si alguien marcó cantidades a mano, se
  respeta lo marcado). Bodega no tiene que saber nada.
- Mientras queden unidades en el sistema, las existencias bajan y **al otro pedido se le recorta el apartado**
  (ejemplo real de las pruebas: 5 en bodega, 5 apartadas; se entregan 2 con permiso → quedan 3 y al otro pedido le
  quedan 3 apartadas). Cuando se agotan, **quedan en negativo**.
- Lo que quedó sin cuadrar va a **Inventario › Operaciones › Ajustes › Productos por contar** (solo Gerencia): se vendió sin
  unidades libres, se le quitó a otro apartado o quedó en negativo. Un producto sale de la lista cuando Gerencia aplica
  un conteo suyo en Inventario físico, o con «Ya se contó».
- **Costos**: aquí no se toca nada de costos ni de contabilidad. La salida se valora como cualquier otra salida de
  Odoo, con el costo que tenga el producto.

## Qué NO hace

- No quita el freno ni cambia nada en la tienda web: un producto sin unidades libres sigue «Agotado» y no entra al
  carrito, aunque tenga permiso del día.
- No le da permiso a Juan, a Brian, a la Zona ni a ningún agente, y ninguno puede pedirlo en nombre de nadie.
- No anula ni cambia el pedido que tenía el apartado. Si ese apartado es viejo, la ficha lo dice («apartado hace N
  días») para que Gerencia decida qué hacer con él; no hay botón para anular pedidos ajenos.
- No depende de Telegram: el aviso es una ayuda; el panel del Inicio funciona solo.
- No corrige existencias a escondidas: solo si Gerencia escribe lo que contó, y queda en la bitácora.
- La factura suelta (sin pedido) usa el mismo permiso, pero una factura no mueve la bodega: ahí no hay nada que
  entregar ni que contar.

## Lo que hay que saber (trampas)

- Un pedido con un pago en marcha o hecho nunca se frena (regla de siempre) y por eso tampoco pide permiso. Su salida,
  si no hay nada apartado, **no** se valida sola desde Inventario («no puedes validar una transferencia con cantidad
  cero»): sale por el Escáner de bodega, que escribe la cantidad marcada, o poniendo la cantidad a mano.
- Después de entregar lo permitido, la salida del otro pedido puede quedar sin nada apartado: no se valida sola hasta
  que haya existencias (o se cuente). Para eso está «Productos por contar».
- El aviso con botón sale cuando la persona toca un botón del panel («Confirmar» en el pedido) y en **«Sí entró» de
  «Pagos por validar»** (2026-12-27): ahí mismo, en el pago, sale «Pedir permiso a Gerencia» o, si quien valida es de
  Gerencia, «Decidir ahora», que abre la ficha. Cuando Gerencia dice «Sí, véndela» en esa ficha, **el pago se valida
  solo**, con el monto que ya había visto (el servidor vuelve a revisar todo); si dice «No» o cierra, no se registra
  nada. A Caja, después de pedir el permiso, le toca volver a tocar «Sí entró» cuando Gerencia conteste. Un pago nunca
  queda a medias: si el freno para la venta, no hay pago ni comprobante marcado.
- Por WhatsApp interno, Juan, Brian o el MCP el aviso sigue siendo el texto de siempre («Abre el pedido y toca "Pedir
  permiso a Gerencia"»): el botón solo sale si la pantalla lo pide (`dcasa_ofrece_permiso` en el contexto), y eso no
  da permiso de nada.
- El aviso con botón se llama «Aviso» (antes «Advertencia de Odoo»). En el registro del servidor Odoo lo anota como
  error (`RedirectWarning` no es un `UserError`): es ruido, no una falla.
