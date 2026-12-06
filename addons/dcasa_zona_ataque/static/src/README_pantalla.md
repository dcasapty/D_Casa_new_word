# La pantalla de trabajo de la Zona de Ataque (`static/src/pantalla`)

Es **CRM › Zona de Ataque**: una acción cliente OWL (`dcasa_zona_ataque.pantalla`) para quien sigue a los clientes y cierra
ventas, en la computadora y en el celular. Todo lo que cambia algo se decide en el servidor (`dcasa.za.caso.za_*`, ver
`models/caso_api.py`); aquí solo se llama, se muestra lo que contestó y se guarda lo que la persona escribe. **No hay
endpoints propios**: todo es RPC con el servicio `orm`.

> `static/src/resultados/**` es la pantalla de resultados de Gerencia (otra pieza): esta carpeta no la toca.

## Qué hay y dónde

```
static/src/pantalla/
├── js/
│   ├── pantalla.js      ZaPantalla (la acción), ZaBarra, ZaPanelDeFuncion, ZaPestana
│   ├── encabezado.js    ZaEncabezado (marca, cifras del día, sonido), ZaBotonRojo, ZaAvisoDePausa
│   ├── cola.js          ZaCola (tablero, filtros, secciones, «Ver más»), ZaTarjeta
│   ├── detalle.js       ZaDetalle (ficha, chat del QR, contexto del oficial, caja de escribir, tomar/devolver/descartar), ZaMensaje
│   ├── store.js         ZaStore: el estado compartido, el reloj (cola cada 20 s, latido cada minuto) y los avisos
│   ├── funciones.js     el registro de funciones enchufables (ver abajo) y su detección
│   ├── formato.js       ayudas PURAS: «hace 5 min», hora de Panamá del selector, filtros, motivos de descarte
│   ├── almacenamiento.js  localStorage (filtro, sonido) y sessionStorage (el mensaje a medio escribir), siempre en try/catch
│   └── sonido.js        el aviso corto (WebAudio, sin archivos)
├── xml/                 pantalla.xml · cola.xml · detalle.xml  (las plantillas `dcasa_zona_ataque.*`)
└── scss/pantalla.scss   marca D'CASA + celular + modo noche (todo con variables `--dc-*`, ver «Marca y modo noche»)
```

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

Y `CRM › Zona de Ataque` (`menu_za`) apunta a `accion_za_pantalla`; la lista de casos de siempre quedó en
CRM › Configuración › Zona de Ataque › Casos (lista), con su propia dirección (`zona-de-ataque-casos`).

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

`funciones.js` ya conoce estas (con su `lugar`, su ícono y los métodos que esperan; un registro puede cambiar cualquier
campo, p. ej. `metodos: ["za_mi_metodo"]`, o ser una función nueva del todo):

| id | etiqueta | lugar | método que tiene que existir |
|---|---|---|---|
| `resultados` | Resultados | `pestana` | `za_mis_resultados` |
| `cerrar_venta` | Cerrar venta | `caso` | `za_cerrar_venta` |
| `nuevo_cliente` | Nuevo cliente | `barra` | `za_registrar_cliente` |
| `rafaga` | Ráfaga | `barra` | `za_rafaga_siguiente`, `za_rafaga_enviar`, `za_rafaga_saltar`, `za_rafaga_terminar` |
| `lote` | Lote de hoy | `barra` | `za_lote_actual`, `za_lote_armar`, `za_lote_aprobar` |
| `tres_versiones` | Tres versiones | `caja` | `za_sugerencias` |

> Los métodos son los que las otras piezas ya publicaron en el servidor (`cierre_api.py`, `cliente_propio.py`,
> `rafaga.py`, `lote_api.py`, `sugerencias.py`, `resultados_api.py`). **Si una pieza los cambia de nombre, se cambia solo
> `metodos` en su registro** (o en `FUNCIONES_CONOCIDAS`): mientras el servidor no tenga alguno, la función no se ve.

### Qué recibe cada lugar

| `lugar` | Dónde sale | Props del componente |
|---|---|---|
| `pestana` | una pestaña al lado de «Clientes»; ocupa el cuerpo | `volver()` |
| `barra` | un botón en la barra; se abre en un panel (en el celular, a pantalla completa) | `cerrar()`, `alCambiarLaCola()` |
| `caso` | un botón en el detalle de un cliente; se abre dentro del detalle | `caso` (la ficha de `za_tarjeta`), `cerrar()`, `alCambiar()` (vuelve a pedir ficha y chat) |
| `caja` | un botón al lado de «Enviar»; se abre sobre la caja | `caso`, `texto`, `ponerTexto(texto)`, `cerrar()` |

Todos pueden leer el estado con `useState(useEnv().za)` (cola, usuario, `estado`, `esfuerzo`…) y llamar a la API con
`useService("orm")`. Para que la cola se ponga al día después de algo, llamar `za.refrescar()` o `za.cargarCola()`.

## Marca y modo noche

* Azul `#1340B1`; el amarillo `#FED00F` **solo sobre azul** (la franja de arriba, los números de «Respondieron», «Nuevo»);
  Anton para el título (caja alta), Oswald para lo que destaca e Inter para el cuerpo; todo plano, sin degradados.
* El modo noche **no tiene hoja aparte**: `pantalla.scss` define `--za-*` a partir de las variables `--dc-*` del panel
  (`dcasa_interfaz`), que cambian de noche, con el valor de claro de reserva. El botón rojo es el mismo rojo de día y de noche.
* Celular (menos de 1100 px): una cosa a la vez (la lista **o** el cliente), el «atrás» del teléfono cierra el cliente
  (`usarAtrasDelTelefono`, de Conversaciones), tocables de 44 px y sin scroll de lado (las tiras de filtros bajan por
  dentro). Con la Zona pausada, el botón rojo se queda a la vista.
* Accesible: foco visible, `aria-label`s, `aria-pressed` en los filtros, `role="alert"`/`status` en avisos y errores,
  el foco pasa al nombre del cliente al abrirlo en el celular y vuelve a su tarjeta al cerrar.
* El botón flotante de Brian (solo en computadora) no tapa nada: la caja y las listas dejan su hueco.

## Pruebas

* Servidor: `tests/test_pantalla.py` (menú y acción por grupos, `za_estado`, apertura sugerida, Guía, assets).
* Navegador (Chromium): `tests/test_pantalla_navegador.py` (cola, filtros, abrir, enviar, programar, tomar, devolver,
  descartar, botón rojo con los dos roles, estado vacío, celular a 390 px, modo noche, funciones enchufadas, reloj y sonido).
* `scripts/test.sh dcasa_zona_ataque` corre todo el módulo.
