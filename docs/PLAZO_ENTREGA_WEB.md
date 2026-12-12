# El plazo de entrega a domicilio en la compra web (`website_dcasa`)

Decisión de la dueña (11 dic 2026): **el cliente debe saber siempre que su pedido sale en máximo 1 o 2 días, según la
demanda, y que el equipo de ventas lo contactará para coordinar la entrega.** Las vendedoras siguen coordinando con el
chofer por llamada; esto es solo lo que lee el cliente.

## La frase

De fábrica: «Tu pedido sale en máximo 1 o 2 días, según la demanda. Nuestro equipo de ventas te contactará para coordinar la
entrega.» No tiene más cifras que las de la dueña.

Es **un ajuste del sitio**: *Sitio web › Configuración › Ajustes*, bloque «Plazo de entrega a domicilio» (campo
`website.dcasa_plazo_entrega`). Se cambia ahí y cambia en todos los lugares a la vez. **Vacío = no se muestra en ninguna
parte.** (Vive en un campo del sitio y no en un parámetro del sistema porque Odoo borra el parámetro cuando el campo de
texto queda vacío y la frase de fábrica volvería sola: así no se podría apagar.)

## Dónde sale (solo entrega a domicilio de una compra de la tienda web)

| Lugar | Cómo |
|---|---|
| Paso de entrega (`/shop/checkout`) | Una línea con un camión debajo de la opción «Entrega a domicilio». «Retiro en tienda» no la lleva. También sale cuando la tienda vuelve a pedir la lista (`/shop/delivery_methods`). |
| Paso de pago (`/shop/payment`) | Un recuadro «Entrega a domicilio» debajo de la tarjeta de la dirección, antes de elegir cómo pagar. |
| Confirmación (`/shop/confirmation`) | El mismo recuadro, bajo la dirección. |
| Correo de confirmación del pedido | Un bloque en la plantilla «Pedido: confirmación» de Odoo (en negrita azul). **Ese correo es de los automáticos de Odoo y hoy no sale a los clientes** (docs/CORREO.md: «clase odoo», lo decide la dueña): la plantilla queda lista para cuando lo autorice. |
| Mi cuenta (detalle de la compra) | Una línea en la sección «Entrega», mientras la entrega no ha salido (no con «En camino», «Entregada» ni «No pudimos entregarla», ni mientras falte pagar: ahí manda «Cuando termines de pagar…»). |

«A domicilio» = el método de entrega «Entrega a domicilio» de la tienda (`dcasa_por_cotizar`) o cualquier otro método que
no sea un retiro (marcado «Es retiro en la tienda» de Bodega, o con un nombre que empieza por «Retiro»). Sin método de
entrega (carrito sin elegir) y las ventas que no son de la web (mostrador, WhatsApp): no se dice nada.

## Cómo está hecho

- `models/plazo_entrega.py`: el campo, `delivery.carrier._dcasa_es_domicilio()`, `website._dcasa_plazo_texto()` y
  `sale.order._dcasa_plazo_entrega_texto()` (la única fuente de las pantallas, del correo y de Mi cuenta; **nunca lanza un
  error**: el correo lo arma Odoo al confirmar un pago y un fallo aquí no puede tumbarlo).
- `views/plazo_entrega_templates.xml`: dos herencias (`website_sale.delivery_method` y `website_sale.address_on_checkout`,
  la que usan el pago y la confirmación). Solo suman elementos con clases propias (`o_dcasa_plazo*`).
- `static/src/scss/plazo_entrega.scss`: estilos planos del pago (borde de 1 px, fondo azul al 4 %, texto tinta y navy; sin
  amarillo, sin sombras, sin degradados).
- `plazo_en_correo(env)`: agrega el bloque a la plantilla de Odoo (que es `noupdate`), en todos los idiomas, solo si sigue
  como la dejó Odoo; se puede repetir. Corre al instalar (`data/plazo_entrega_data.xml`) y en la migración 19.0.1.19.0, que
  además da el texto de fábrica a los sitios que ya existían.
- Mi cuenta: `dcasa_mi_cuenta/models/mi_cuenta.py::_mc_plazo_entrega` y una línea en la plantilla del detalle.

## Pruebas

`website_dcasa/tests/test_plazo_entrega.py` (el texto, el ajuste y el vacío, domicilio y retiro, las tres páginas por HTTP, la
lista por RPC, el correo renderizado, la migración, la marca y el contraste, y el celular a 360 y 390 px) y
`dcasa_mi_cuenta/tests/test_plazo_entrega.py`.

## Cómo volver atrás

- Apagarlo sin tocar código: dejar vacío el ajuste «Plazo de entrega a domicilio».
- Quitarlo del todo: revertir el commit. El campo queda en la base sin uso (no estorba). El bloque que `plazo_en_correo` puso
  en la plantilla del correo llama a un método que ya no existiría: antes de revertir, quitar ese bloque (la parte entre
  `<t t-set="dcasa_plazo" …>` y `</t>` en *Ajustes › Técnico › Plantillas de correo › Sales: Order Confirmation*).

## Preguntas abiertas para la dueña

1. ¿«Sale en máximo 1 o 2 días» cuenta desde que el cliente paga o desde que hace el pedido? La frase no lo dice (no se agregó nada
   que ella no dijera).
2. ¿Quiere que el plazo salga también en el correo de «pago iniciado» de Odoo o en el correo de la factura de D'CASA? Hoy solo está
   en el correo de confirmación, que además no sale mientras ella no autorice los correos automáticos de Odoo.
