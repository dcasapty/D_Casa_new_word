# La pantalla de trabajo de la Zona de Ataque (`static/src/pantalla`)

Es **CRM › Zona de Ataque**: una acción cliente OWL (`dcasa_zona_ataque.pantalla`) para quien sigue a los clientes y cierra
ventas, en la computadora y en el celular. Todo lo que cambia algo se decide en el servidor (`dcasa.za.caso.za_*`, ver
`models/caso_api.py`); aquí solo se llama, se muestra lo que contestó y se guarda lo que la persona escribe. **No hay
endpoints propios**: todo es RPC con el servicio `orm`.

> `static/src/resultados/**` es la pantalla de resultados de Gerencia (otra pieza): esta carpeta no la toca.

> **2026-12-20, «la comodidad del chat»** (ver `docs/ZONA_DE_ATAQUE.md`, última sección): ya **no hay encabezado** ni botón
> rojo en esta pantalla; la fila de pestañas (`ZaBarra`) vive sobre la lista (en el celular solo la barra de abajo); el cliente
> abierto es una cabecera de una línea, el chat y la caja; a la derecha hay UN panel (`.o_za_lado`: ficha del 👤, envío, foto
> o «Cerrar venta») con su borde que se arrastra (`ZaSeparadorLado`); las fotos, la cotización y el enlace de pago usan las
> ventanas de Conversaciones (`VisorImagenes`, `DialogoCotizacion`; `js/cotizacion.js`, `js/enlace_pago.js`). «Nuevo cliente» y
> «Ráfaga» llevan `oculta: true` en `funciones.js`. La hoja `scss/zz_comodidad.scss` carga al final y manda sobre las
> anteriores. Lo que abajo describe el encabezado, «Ver más» o «Más ▾» es historia.

## Qué hay y dónde

```
static/src/pantalla/
├── js/
│   ├── pantalla.js      ZaPantalla (la acción), ZaBarra, ZaNavInferior (la barra del celular), ZaChipLote (la etiqueta chica del lote), ZaPanelDeFuncion, ZaPestana
│   ├── encabezado.js    ZaEncabezado (marca, cifras del día —con «Primeros mensajes hoy»—, sonido), ZaBotonRojo, ZaAvisoDePausa, ZaAvisoDeBloqueo
│   ├── cola.js          ZaCola (tablero, filtros, secciones, «Ver más»), ZaTarjeta
│   ├── detalle.js       ZaDetalle (ficha, chat del QR, contexto del oficial, caja de escribir, tomar/devolver/descartar,
│   │                    comprobantes), ZaMensaje, ZaFormularioComprobante
│   ├── store.js         ZaStore: el estado compartido, el reloj (cola cada 20 s, latido cada minuto), el aviso del lote
│   ├── funciones.js     el registro de funciones enchufables (ver abajo) y su detección
│   ├── cerrar_venta.js  «Cerrar venta» (lugar `caso`)            ┐
│   ├── nuevo_cliente.js «Nuevo cliente» (lugar `barra`, modal)   │ las seis funciones: cada una se registra al final
│   ├── tres_versiones.js «Sugerir» (lugar `caja`)                │ de su propio archivo en `dcasa_za_funciones`
│   ├── rafaga.js        «Ráfaga» (lugar `barra`)                 │
│   ├── lote.js          «Lote de hoy» (lugar `barra`)            │
│   ├── mis_resultados.js «Resultados» de la persona (lugar `pestana`) ┘
│   ├── puesta_en_marcha.js  «Puesta en marcha» (acción propia, NO es una función enchufable) y ZaAvisoPuesta
│   ├── formato.js       ayudas PURAS: «hace 5 min», hora de Panamá del selector, filtros, motivos, formas de pago, plural
│   ├── almacenamiento.js  localStorage (filtro, sonido) y sessionStorage (el mensaje a medio escribir), siempre en try/catch
│   └── sonido.js        el aviso corto (WebAudio, sin archivos)
├── xml/                 pantalla · cola · detalle · cerrar_venta · nuevo_cliente · tres_versiones · rafaga · lote ·
│                        mis_resultados · puesta_en_marcha  (las plantillas `dcasa_zona_ataque.*`; la de Gerencia usa `dcasa_zona_ataque.Resultados`)
└── scss/
    ├── pantalla.scss             la pantalla de trabajo: encabezado, cola, detalle, celular (todo con variables `--za-*`)
    ├── pantalla_funciones.scss   lo de las seis funciones (se carga después: el nombre ordena detrás de `pantalla.scss`)
    └── puesta_en_marcha.scss     la guía «Puesta en marcha» y su aviso (después de las dos: `pa` va antes que `pu`)

static/src/comun/
    ├── za_marca.scss        la marca en variables `--za-*` (la clara): la leen esta pantalla y la de Gerencia
    └── za_marca.dark.scss   su noche (azul medianoche suave); solo entra en el paquete oscuro
```

> Los archivos nuevos van **directamente** en `js/`, `xml/` y `scss/`: el manifiesto los toma con `pantalla/js/*.js` (sin
> subcarpetas). La pantalla de Gerencia usa clases `o_zr_*` y sus plantillas no se repiten con las de aquí.

### Cómo se reparte el estado

`ZaPantalla` crea **un** `ZaStore` y lo pone en el entorno (`useSubEnv({ za })`); cada hijo hace
`this.za = useState(useEnv().za)`. El `ZaStore` es una clase simple, sin OWL:

| Qué | Dónde |
|---|---|
| la cola (`casos`, `total`, `hayMas`, `conteos`, `filtro`) | `ZaStore` (`za_cola`) |
| el botón rojo (`estado.pausada`, `puede_pausar`, `puede_reanudar`…) y lo que trae el servidor (`estado.funciones`) | `ZaStore.estado` (`za_estado`) |
| las cifras del día (`esfuerzo`) | `ZaStore` (`za_latido` y `za_esfuerzo`) |
| el cliente abierto (`seleccionadoId`) | `ZaStore`; sus datos (ficha, chat, programados) viven en `ZaDetalle` |
| el mensaje a medio escribir | `ZaDetalle.state.texto` y `sessionStorage` (`ZaStore.leerBorrador/guardarBorrador`) |

`ZaStore.actual` es la pantalla abierta ahora (para las pruebas del navegador y para depurar desde la consola).
`RITMO` (en `store.js`) son los milisegundos del reloj; las pruebas lo acortan.

### El reloj y los avisos

* **Cola**: cada 20 s, solo con la pestaña a la vista (`document.visibilityState`), y al volver a verla. Pide lo mismo que
  se ve (mismo filtro, mismos clientes) con `orm.silent` (sin el círculo de «cargando» de Odoo).
* **Alguien contestó**: el servidor ya ordena primero a los que `espera_respuesta`. Si aparece uno nuevo: notificación,
  sonido corto **solo si** la persona lo dejó encendido (la campana de arriba) **y** ya tocó la pantalla (los navegadores
  no dejan sonar antes), y el número de «Respondieron» en el título de la pestaña: `(3) Zona de Ataque`.
* **Latido** (`za_latido`): uno por minuto, solo con la pestaña a la vista (el servidor cuenta el tiempo entre dos latidos
  seguidos solo si pasan menos de 120 s). Un agente de IA no da latidos. De ahí salen «horas conectada» y «mensajes de hoy».
* Si el sondeo falla, se queda lo que había y la lista dice «No se pudo actualizar» (nada se cae).

### Reglas de la caja de escribir

* El texto **nunca se pierde**: ante un error se queda en la caja; solo se borra cuando el servidor dijo que salió o
  quedó programado. También se guarda en `sessionStorage` por si se recarga la página.
* Los errores del servidor (`UserError`, en español) se muestran **tal cual**.
* El botón se apaga mientras el envío está en camino. **No** se hace ningún truco para evitar el doble clic: el servidor ya
  no manda dos veces el mismo texto (`_za_ya_salio`).
* Con la Zona pausada (botón rojo) o el caso cerrado, la caja no deja enviar ni programar.
* «Programar»: selector de fecha y hora **en hora de Panamá** (UTC-5), por omisión la próxima apertura del horario
  (`za_estado().programar_sugerido`); al servidor llega ISO en UTC (de 1 minuto a 30 días).

## Lo que se agregó en el servidor (`models/caso_pantalla.py`)

Nada nuevo por RPC: `za_estado()` devuelve **tres llaves más**:

* `funciones`: los métodos públicos `za_*` que ese servidor trae (se calculan con `get_public_method`);
* `programar_sugerido`: la próxima apertura del horario laboral (ISO, UTC);
* `horario_texto`: el horario en palabras.

Y para «Cerrar venta» (segunda vuelta) **solo se agregan llaves** a lo que ya devolvía `za_tarjeta` (nada cambia de nombre):
cada línea trae `linea_id`, `producto_id`, `descuento_pct`, `es_combo`, `es_pieza`, `grupo_id` y `es_envio`; cada orden, `de_la_zona`,
`pago_confirmado`, `cerrada` y sus `facturas`; y la ficha trae `ordenes` (las ventas que la pantalla puede cobrar o cerrar). El
comprobante (`za_comprobantes`) trae `mensaje_id`. Todo en `models/caso_pantalla.py` y `models/comprobante_pantalla.py`.

Y `CRM › Zona de Ataque` (`menu_za`) apunta a `accion_za_pantalla`; la lista de casos de siempre quedó en
CRM › Configuración › Zona de Ataque › Casos (lista), con su propia dirección (`zona-de-ataque-casos`).

### La ventana de 24 horas del WhatsApp oficial (tanda 6)

Cada fila de la cola y la ficha traen `ventana_24h` (`{estado, cierra_a_las, cierra_en_minutos, etiqueta, nota, texto}`), que arma
el servidor (`models/ventana.py`, con la hora de Panamá). La pantalla **no calcula nada**: `ventanaDe(caso)` (`formato.js`) solo
escoge la clase (`o_abierta` / `o_cerrada`) y el ícono, y pone espacios que no se parten (`sinCortes`) para que «3:40 p. m.» y
«(en 2 h 10 min)» no se corten por la mitad. `estado === "sin_chat_oficial"` (o sin etiqueta) = ninguna insignia. Se pinta en la
tarjeta (`o_za_ventana`, entre los datos y la línea del QR) y en la ficha (`o_za_ventana_ficha`, entre «lo esencial» y el turno),
con las variables `--za-*` (ya tienen noche; sin amarillo). En el celular la de la ficha se esconde mientras está abierto «Descartar» o «Devolver al asistente» (esos paneles ya llenan la pantalla y la caja de escribir tiene que seguir a la vista: lo vigila `TestElCelularEnElNavegador`). Se refresca con la cola, cada 20 s. Pruebas:
`tests/test_ventana_navegador.py`.

### Filtros de la ventana y «Descartar» en la tarjeta (2026-12-12)

* Los filtros `ventana_abierta` y `ventana_cerrada` (`FILTROS` en `formato.js`, mismas claves que `FILTROS_DE_LA_COLA` del
  servidor) los resuelve el servidor con `ventana_estado` (`models/ventana_filtro.py`); la pantalla solo pinta las dos fichas
  con su conteo. El orden de la cola no cambia.
* Cada tarjeta de la lista trae a su lado un botón «Descartar» (`.o_za_tarjeta_descartar`, hermano de la tarjeta: no puede ir
  dentro porque la tarjeta ya es un botón). Llama a `pantalla.descartarCaso(id)` → `za.abrir(id, { descartar: true })`: abre la
  ficha y `ZaDetalle` despliega los motivos (`state.descartando`) al ver `za.descartarAlAbrir`. El descarte anula las
  cotizaciones abiertas sin pagar del cliente (lo hace el servidor, `za_descartar`).

## Cómo se enchufa una función nueva

Cada función (Resultados, Cerrar venta, Nuevo cliente, Ráfaga, Lote de hoy, Tres versiones…) vive en **su** componente
y se registra en la categoría `dcasa_za_funciones`. La pantalla la muestra **solo si** hay un componente registrado **y**
el servidor trae todos los métodos `za_*` que la sirven (`estado.funciones`). Si el método todavía no existe, la
función no se ve y no pasa nada: no hay botón muerto.

```js
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";

class CerrarVenta extends Component {
    static template = "dcasa_zona_ataque.CerrarVenta";
    static props = ["*"];           // ver «Qué recibe cada lugar»
}
registry.category("dcasa_za_funciones").add("cerrar_venta", { Componente: CerrarVenta });
```

`funciones.js` ya conoce estas (con su `lugar`, su ícono y los métodos REALES que esperan; un registro puede cambiar cualquier
campo, p. ej. `metodos: ["za_mi_metodo"]`, o ser una función nueva del todo). `panel` (solo en `barra`) dice cómo se abre:
`modal` (ventana corta al centro) o `ancho`.

| id | etiqueta | lugar | métodos que tienen que existir en el servidor |
|---|---|---|---|
| `resultados` | Resultados | `pestana` | `za_mis_resultados` |
| `cerrar_venta` | Cerrar venta | `caso` | `za_buscar_productos`, `za_cotizar`, `za_quitar_linea`, `za_enviar_cotizacion`, `za_enviar_foto_catalogo`, `za_enviar_pago`, `za_enviar_factura`, `za_enviar_comprobante_a_caja`, `za_comprobantes`, `za_cerrar_venta` |
| `nuevo_cliente` | Nuevo cliente | `barra` (modal) | `za_registrar_cliente` |
| `rafaga` | Ráfaga | `barra` (ancho, dentro de «Más ▾») | `za_rafaga_siguiente`, `za_rafaga_enviar`, `za_rafaga_saltar`, `za_rafaga_terminar` |
| `lote` | Lote de hoy | `barra` (ancho, dentro de «Más ▾») | `za_lote_actual`, `za_lote_armar`, `za_lote_vista_previa`, `za_lote_quitar`, `za_lote_descartar`, `za_lote_aprobar`, `za_lote_resultados` |
| `tres_versiones` | Sugerir | `caja` | `za_sugerencias` |

> Los métodos son los que las otras piezas publicaron (`cotizacion_api.py`, `cierre_api.py`, `cliente_propio.py`,
> `sugerencias.py`, `rafaga.py`, `lote_api.py`, `resultados_api.py`) y una prueba (`test_pantalla_funciones.py`) revisa que
> **cada uno exista** en `za_estado().funciones`. Si una pieza cambia un nombre, se cambia solo `metodos` en
> `funciones.js`: mientras el servidor no tenga alguno, la función no se ve y no hay botón muerto.

### Qué recibe cada lugar

| `lugar` | Dónde sale | Props del componente |
|---|---|---|
| `pestana` | una pestaña al lado de «Clientes»; ocupa el cuerpo | `volver()` |
| `barra` | un botón en la barra (con `mas: true`, dentro de «Más ▾»); se abre en un panel (en el celular, a pantalla completa) | `cerrar()`, `alCambiarLaCola()` |
| `caso` | un botón redondo en la cabecera del cliente (en el celular, en «Más»); se abre **al lado** del cliente | `caso` (la ficha de `za_tarjeta`), `comprobantes` (los de este cliente, sin imagen), `cerrar()`, `alCambiar()` (vuelve a pedir ficha y chat) |
| `caja` | un botón al lado de «Enviar»; se abre sobre la caja | `caso`, `texto`, `ponerTexto(texto, { cerrar })` (con `cerrar: false` se queda abierta), `cerrar()`, y para «Sugerir» `tono` y `pedidoTono` (la fila «Sugerencias: Suave · Medio · Directo»: pide ese tono y lo pone en la caja, en versión compacta) |

Todos pueden leer el estado con `useState(useEnv().za)` (cola, usuario, `estado`, `esfuerzo`…) y llamar a la API con
`useService("orm")`. Para que la cola se ponga al día después de algo, llamar `za.refrescar()` o `za.cargarCola()`.

## Cómo quedó cada función

Todas llaman a `dcasa.za.caso.za_*` con el servicio `orm`; las cuentas, los topes y los frenos son del servidor y la
pantalla muestra lo que contesta, **con sus mismas palabras**.

### Cerrar venta (`caso`) — `cerrar_venta.js`

Un panel **al lado del chat** (de arriba abajo del cliente; en una pantalla no muy ancha la lista se esconde mientras está
abierto; en el celular ocupa toda la pantalla con «Volver al chat»). De arriba abajo: *Producto* (buscar con precio
«+ ITBMS» y las existencias REALES, agregar con cantidad y, **solo si Gerencia puso un tope**, el descuento; «Foto» si está
publicado) → *Cotización* (la de la Zona viene de la ficha: cambiar cantidad o descuento, quitar, total con ITBMS; la de
una vendedora se ve pero no se toca) → *Envío* (si el lugar no está claro, el servidor dice qué falta y ofrece opciones) →
*Mandar al cliente por el QR* (la cotización, y «Cómo pagar»: web, tarjeta, Yappy, abonos —transferencia ya no, decisión
del 2026-12-09—; una forma que el servidor dice que no está habilitada se apaga con su motivo; las facturas publicadas) →
*Pago y Caja*.

* **La persona NO valida pagos**: **solo Caja** los valida. La pantalla lo dice (arriba y en «Pago y Caja») y no tiene ningún botón de validar.
* **Comprobante**: el mensaje del cliente con una foto o un archivo trae «Mandar a Caja», salvo una cédula (un recuadro debajo de la
  foto: el pedido, si hay varios, y cómo dijo que pagó). El estado («Por validar · lo valida Caja, no tú», «Validado»,
  «Rechazado: motivo») sale de `za_comprobantes` y se pone **debajo de la foto y en el panel, sin repetir la imagen**.
* **Cerrar venta a mano** solo aparece cuando el pago ya está confirmado (Caja o la pasarela) y la venta no volvió al panel de
  ventas; pide confirmar en la pantalla y dice «La venta pasó a ventas; le tocó a <vendedora>».
* Nunca viaja un precio escrito: `za_cotizar` recibe la lista COMPLETA con `producto_id`, `cantidad`, `descuento_pct` y, en un
  combo, sus `elecciones`; el precio sale del catálogo.
* Los datos de la ficha (`za_tarjeta`) traen lo que hace falta (ver «Lo que se agregó en el servidor»).

### Nuevo cliente (`barra`, modal) — `nuevo_cliente.js`

Una ventana corta con el celular, el nombre (si lo sabe) y una nota. El servidor dice por qué NO se puede (es del equipo, pidió
que no le escribamos, ya está en la cola…) y se muestra tal cual. Al registrar, el cliente queda en la cola y se abre su caso.

### Sugerir (`caja`) — `tres_versiones.js`

El botón «Sugerir» de la caja pide una sola vez `za_sugerencias` y muestra tres opciones (Suave · Medio · Directo); cada una
rellena la caja (editable) y se puede cambiar de versión sin volver a pedir. Si ya hay algo escrito por la persona, se pregunta
antes de pisarlo. Si Juan no contesta se muestra el aviso del servidor con «Intentar otra vez» y **no se inventa ningún texto**.
Nada se envía hasta tocar «Enviar».

### Ráfaga (`barra`) — `rafaga.js`

Un cliente a la vez: «7 de 20», quién es, su última frase, el mensaje sugerido (versión Medio, editable; si se cambia sale como
«propio») y **Enviar / Saltar / Terminar** (barra fija abajo en el celular). Sin tope por hora en Ajustes la ráfaga está apagada
(aviso amable con el texto del servidor); con el tope lleno el aviso dice a qué hora se sigue.

### Lote de hoy (`barra`) — `lote.js`

El aviso «Sofía armó el lote de hoy: N clientes» sale arriba de la cola (`ZaStore.bannerLote`, se pone al día cada minuto). El
panel muestra el plan por hora, **el mensaje exacto de cada cliente** y a qué hora sale; se puede quitar a uno, pedirle a Sofía
que la arme, decir «Hoy no» y **aprobar** (solo la persona; Gerencia ve la lista y el motivo). Aprobar y descartar piden
confirmar **en la misma pantalla** (nunca `confirm()`); si el servidor dice que faltan, se vuelve a llamar solo. Luego salen lo
enviado, lo programado (y cuándo) y, en «Resultados», quién contestó, compró o se dio de baja.

### Resultados (`pestana`) — `mis_resultados.js`

Sus tres números estrella, su embudo, sus ventas (un toque abre al cliente), su **comisión en tiempo real** (hoy, este mes,
ganada, pagada y lo que se le debe) y su esfuerzo, en 7, 30 o 90 días. Si Gerencia todavía no puso las cifras de la comisión
dice «Gerencia aún no configura la comisión» (nunca un 0 engañoso) y una tasa que no se puede calcular sale como «—».
Nada de lo que venden las vendedoras. Gerencia que no es persona de la Zona ve dónde están las cifras de todas (la pantalla de
Gerencia, CRM › Zona de Ataque › Resultados, es otra pieza). El menú «Trabajo» abre esta pantalla y «Resultados» (solo
Gerencia) la otra: no chocan.

## Puesta en marcha (CRM › Zona de Ataque › Puesta en marcha)

Una **guía de solo lectura**: qué falta llenar o encender para que cada cosa de la Zona funcione, en palabras sencillas y con un
botón que abre el sitio exacto donde se arregla. Es una acción de cliente propia (`dcasa_zona_ataque.puesta_en_marcha`, dirección
`/odoo/zona-de-ataque-puesta-en-marcha`, menú solo para Gerencia y administración) y NO una función enchufable: no vive en
`dcasa_za_funciones`.

* **Servidor**: `dcasa.za.caso.za_puesta_en_marcha()` (`models/puesta_en_marcha.py`; solo Gerencia y administración, nunca un
  agente). Devuelve `{listo, resumen, faltan, cuidados, conteos, grupos: [{clave, titulo, items: [{clave, titulo, estado, que_es,
  que_pasa_si_falta, valor, detalle, accion: {texto, tipo, destino, donde, puede}}]}]}`. `estado`: `listo` · `falta` ·
  `cuidado` · `opcional`. Cada chequeo va en su propio `try` y savepoint: uno roto sale «cuidado» con «No pude comprobarlo». No
  trae secretos (de la cuenta bancaria, solo los últimos 4 números) ni sugiere cifras de negocio.
* **Pantalla** (`puesta_en_marcha.js` / `.xml` / `.scss`): arriba un resumen amable («Te faltan 3 cosas…» / «Todo listo»),
  grupos plegables (los que piden algo arrancan abiertos) y una tarjeta por cosa con estado en tinte suave (listo verde, falta
  rojo, con cuidado ámbar, opcional gris; el amarillo de la marca no se usa). Cada botón hace `doAction` de una acción de Odoo que
  ya existe (`tipo: "accion"`) o abre la ficha de un registro (`tipo: "registro"`, destino `modelo:id`); `puede` dice si el
  usuario tiene permiso (si no, el botón sale apagado con la frase «pídeselo a un administrador»). **No escribe nada.**
* **Aviso**: `ZaAvisoPuesta` (en la pantalla de trabajo, solo Gerencia y administración y solo con algo en «falta»): una línea
  con «Ver la lista» y una «×» para ocultarlo. El store lo trae UNA vez al abrir (`cargarPuesta`, silencioso: si falla, no hay
  aviso).
* **Cómo se agrega una cosa**: una fila en `GRUPOS` (título, qué es, qué pasa si falta) y un `_pm_chequeo_<clave>` que devuelva
  `paquete(estado, valor, detalle, accion(...))`; su prueba va en `tests/test_puesta_en_marcha.py`.

## Marca y modo noche (rediseño)

La marca vive en **`static/src/comun/za_marca.scss`** (la clara) y **`za_marca.dark.scss`** (la noche): variables CSS `--za-*` en
`:root`. Las dos pantallas de la Zona (esta y la de Gerencia, `static/src/resultados`) las leen, así se ven de la misma familia;
aquí no hay colores sueltos (una prueba lo exige). La hoja de noche solo entra en el paquete oscuro (`web.assets_web_dark`).

**Reglas:** azul `#1340B1` y amarillo `#FED00F` (el amarillo **nunca toca el blanco**: solo la «Z» del sello, que va sobre azul);
Anton (títulos y números grandes), Oswald (subtítulos) e Inter (cuerpo); plano, sin degradados ni sombras; voz de «pana».

**El azul es acento, no superficie.** Fondo hueso `#F6F5F2` (el del sitio web), tarjetas blancas de borde fino (1 px) y esquinas
de 16 px; el azul sólido es solo de los botones primarios y de los chips de identidad (el sello «Z» y las iniciales del cliente).
Lo demás son tintes suaves con texto oscuro (contraste AA): «Contestó hace 18 min» y el filtro activo en azul claro, «Caliente» en
rojo claro, «Tibio» y los avisos en ámbar claro. Los mensajes nuestros del chat son de tinte azul claro, no un bloque azul.
La noche es azul medianoche suave (`#131A2A` de fondo, tarjetas `#1B2336`).

| Grupo | Variables `--za-*` |
|---|---|
| azules | `azul` (tinta de acento), `azul-fuerte`, `marino` (títulos y números), `azul-100` (tinte), `azul-suave` (tinte muy claro), `azul-borde`, `relleno` / `relleno-2` / `en-relleno` (botón primario) |
| amarillo | `amarillo`, `en-amarillo` (solo sobre azul) |
| superficies | `fondo` (hueso), `superficie` (tarjeta), `nieve`, `perla`, `linea` (borde de 1 px), `linea-fuerte` |
| tinta | `tinta`, `tinta-2` (gris azulado: lo secundario, se lee sobre blanco y sobre el hueso), `tinta-3` (solo íconos) |
| estados (tinte suave) | `bien` / `bien-fondo` / `bien-linea`, `mal` / `mal-fondo` / `mal-linea`, `falta` / `falta-fondo` / `falta-linea` (ámbar) |
| botón rojo | `rojo`, `rojo-2`, `en-rojo` (el mismo rojo de día y de noche) |
| forma y ritmo | `radio` (16 px), `radio-chico` (14 px), `radio-pastilla`, `aire` (20 px), `aire-chico` (12 px), `aire-grande` (28 px), `trans` (180 ms), `foco` |
| letras | `f-titulo` (Anton), `f-sub` (Oswald), `f-cuerpo` (Inter) |

* **Encabezado**: claro, con un hilo de azul arriba; el sello «Z», «Zona de Ataque», un saludo («Hola, Pamela. Esto es lo que más
  urge.»), las cifras del día en pastillas, el sonido y el botón rojo (una pastilla sobria, siempre a la vista).
* **Celular** (menos de 1100 px): una cosa a la vez. Encabezado compacto; los contadores y los filtros se deslizan en una fila
  (por dentro, la página no se mueve de lado a 390 ni a 360 px); una **barra inferior redondeada** en la zona del pulgar con
  *Lista · Ráfaga · Nuevo · Lote · Resultados* (solo lo que el servidor tiene; `ZaNavInferior`, con `corta` y `nav` de
  `funciones.js`); con un cliente abierto la caja dice **Enviar · Programar · Más** y «Más» abre una hoja desde abajo con tomar,
  devolver, descartar, cerrar venta y sugerir. «Atrás» del teléfono cierra el cliente. Respeta el área segura (notch y barra de
  abajo), tocables de 44 px o más.
* **Movimiento**: transiciones de 150 a 200 ms (hover, pulsar, abrir y cerrar paneles), esqueletos de carga suaves y todo se apaga
  con `prefers-reduced-motion`. Foco visible y estados vacíos con una frase cálida.
* Accesible: foco visible, `aria-label`s, `aria-pressed` en los filtros, `role="alert"`/`status` en avisos y errores, el foco pasa
  al nombre del cliente al abrirlo en el celular y vuelve a su tarjeta al cerrar.
* El botón flotante de Brian (solo en computadora) no tapa nada: la caja y las listas dejan su hueco.

## Pruebas

* Servidor: `tests/test_pantalla.py` (menú y acción por grupos, `za_estado`, apertura sugerida, Guía, assets, la marca: variables
  claras y de noche con los mismos nombres, sin degradados ni sombras ni amarillo suelto, la noche solo en el paquete oscuro) y
  `tests/test_pantalla_funciones.py` (lo que `za_tarjeta` y el comprobante agregan; que **cada método** de `funciones.js` exista;
  el menú «Trabajo» y «Resultados»; las hojas de estilo compilan; marca, minificador y plantillas de los archivos nuevos).
* Navegador (Chromium, con el Worker de Juan falso): `tests/test_pantalla_navegador.py` (cola, filtros, abrir, enviar, programar,
  tomar, devolver, descartar, botón rojo con los dos roles, estado vacío, celular a 390 px y a 360 px, la barra inferior y «Más»,
  el rediseño —encabezado claro con saludo, azul solo como acento, tintes suaves, transiciones—, modo noche con contraste AA,
  funciones enchufadas, reloj y sonido) y `tests/test_pantalla_funciones_navegador.py` (cada flujo de las seis funciones: Cerrar venta
  con buscar, descuento y tope, envío, QR, comprobante a Caja y cerrar a mano; Nuevo cliente; Sugerir; Ráfaga; Lote de hoy
  y Resultados).
* Las pruebas del navegador **no dependen de la hora a la que se corren**: `FuncionesCase` limpia el cupo por hora
  (`dcasa_za_cupo`), abre el horario laboral todo el día y cobra con la fecha de Panamá (el reloj del servidor es UTC). El lote
  se prueba con 60 por hora (un lugar por minuto: el primero sale ya a cualquier minuto); con 1 por hora el único lugar de la hora
  es el minuto 0, así que ahí lo que importa es que nunca salgan más de 1 y que lo demás quede programado.
* La puesta en marcha: `tests/test_puesta_en_marcha.py` (cada cosa en sus estados, permisos, sin secretos, un chequeo roto,
  la marca de los archivos) y `tests/test_puesta_en_marcha_navegador.py` (se pinta, grupos plegables, cada botón al sitio
  correcto, «Comprobar de nuevo», quien no es de Gerencia, celular a 390 y 360 px, día y noche con contraste AA, el aviso).
* `scripts/test.sh dcasa_zona_ataque` corre todo el módulo.
