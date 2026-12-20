/**
 * Las funciones que se enchufan a la pantalla (Resultados, Cerrar venta, Nuevo cliente, Ráfaga, Lote de hoy, Tres
 * versiones…). Cada una vive en SU componente y se registra en la categoría ``dcasa_za_funciones``; la pantalla la
 * muestra solo si (1) hay un componente registrado y (2) el servidor trae los métodos ``za_*`` que la sirven
 * (``za_estado().funciones``): así una pieza que todavía no existe no rompe nada ni deja un botón muerto.
 *
 * Cada componente real se registra al final de su propio archivo (``cerrar_venta.js``, ``nuevo_cliente.js``,
 * ``tres_versiones.js``, ``rafaga.js``, ``lote.js`` y ``mis_resultados.js``). Para enchufar una función nueva (ver
 * ``static/src/README_pantalla.md``):
 *
 *     registry.category("dcasa_za_funciones").add("mi_funcion", { Componente: MiFuncion, metodos: ["za_mi_metodo"] });
 *
 * y, si el método del servidor se llama distinto al de abajo, se cambia ``metodos``. Un registro puede cambiar
 * cualquier campo de la función conocida (etiqueta, ícono, lugar, orden) o ser una función nueva del todo.
 *
 * ``lugar`` dice dónde aparece:
 *  - ``pestana``: una pestaña al lado de «Clientes»; su componente ocupa el cuerpo de la pantalla.
 *  - ``barra``: un botón en la barra de arriba; su componente se abre en un panel (en el celular, a pantalla completa).
 *    Con ``mas: true`` el botón va dentro del menú «Más ▾» de la barra (rediseño del 2026-12-14: «Ráfaga» y «Lote de
 *    hoy»); en el celular, igual que las demás, en la barra inferior.
 *  - ``caso``: un botón en el detalle de un cliente; su componente se abre dentro del detalle.
 *  - ``caja``: un botón al lado de «Enviar» (p. ej. «Tres versiones»); su componente se abre sobre la caja de escribir y
 *    puede poner texto en ella con ``props.ponerTexto(texto)``.
 */
import { registry } from "@web/core/registry";

export const CATEGORIA = "dcasa_za_funciones";

/**
 * Lo que la pantalla ya sabe de cada función. ``metodos``: los de ``dcasa.za.caso`` que tienen que existir (los reales de
 * cada pieza: ``cotizacion_api.py``, ``cierre_api.py``, ``cliente_propio.py``, ``sugerencias.py``, ``rafaga.py``,
 * ``lote_api.py`` y ``resultados_api.py``). ``panel`` (solo para ``barra``): cómo se abre; ``modal`` es una ventana corta
 * en el centro, ``ancho`` un panel más ancho a la derecha y, sin nada, el panel de siempre. En el celular todos ocupan
 * toda la pantalla. ``corta`` es el nombre en la barra inferior del celular y ``nav`` el lugar que ocupa en ella (de
 * izquierda a derecha, después de «Lista»; una función nueva sin ``nav`` va al final).
 */
export const FUNCIONES_CONOCIDAS = [
    { id: "resultados", etiqueta: "Resultados", icono: "fa-bar-chart", lugar: "pestana", orden: 10, nav: 4, metodos: ["za_mis_resultados"] },
    {
        id: "cerrar_venta", etiqueta: "Cerrar venta", icono: "fa-check-circle", lugar: "caso", orden: 10,
        metodos: [
            "za_buscar_productos", "za_cotizar", "za_quitar_linea", "za_enviar_cotizacion", "za_enviar_foto_catalogo",
            "za_enviar_pago", "za_enviar_factura", "za_enviar_comprobante_a_caja", "za_comprobantes", "za_cerrar_venta",
        ],
    },
    // «Nuevo cliente» y «Ráfaga» salieron de la pantalla (pedido del dueño, 2026-12-20): ``oculta`` las deja fuera de la
    // barra y del celular. Sus métodos del servidor y sus componentes siguen; quitar ``oculta`` las devuelve.
    { id: "nuevo_cliente", etiqueta: "Nuevo cliente", corta: "Nuevo", icono: "fa-user-plus", lugar: "barra", orden: 10, nav: 2, panel: "modal", oculta: true, metodos: ["za_registrar_cliente"] },
    {
        id: "rafaga", etiqueta: "Ráfaga", icono: "fa-bolt", lugar: "barra", orden: 20, nav: 1, panel: "ancho", mas: true, oculta: true,
        metodos: ["za_rafaga_siguiente", "za_rafaga_enviar", "za_rafaga_saltar", "za_rafaga_terminar"],
    },
    {
        // En el celular la barra de abajo lleva solo Clientes · Resultados · Entregas (dueño, 2026-12-20): el lote se abre
        // desde su aviso arriba de la lista (``o_za_lote_arriba``), por eso ``nav: false``.
        id: "lote", etiqueta: "Lote de hoy", corta: "Lote", icono: "fa-list-ol", lugar: "barra", orden: 30, nav: false, panel: "ancho",
        metodos: [
            "za_lote_actual", "za_lote_armar", "za_lote_vista_previa", "za_lote_quitar", "za_lote_descartar",
            "za_lote_aprobar", "za_lote_resultados",
        ],
    },
    { id: "tres_versiones", etiqueta: "Sugerir", icono: "fa-magic", lugar: "caja", orden: 10, metodos: ["za_sugerencias"] },
];

const LUGARES = ["pestana", "barra", "caso", "caja"];

/**
 * Las funciones que se pueden mostrar ahora: con componente registrado y con todos sus métodos en el servidor.
 * @param {string[]} delServidor los métodos ``za_*`` que el servidor dijo tener
 * @param {object} [registro] la categoría del registro (para las pruebas)
 */
export function funcionesVisibles(delServidor, registro = registry.category(CATEGORIA)) {
    const hay = new Set(delServidor || []);
    const registradas = new Map(registro.getEntries());
    const ids = new Set([...FUNCIONES_CONOCIDAS.map((f) => f.id), ...registradas.keys()]);
    const salida = [];
    for (const id of ids) {
        const conocida = FUNCIONES_CONOCIDAS.find((f) => f.id === id) || {};
        const funcion = { etiqueta: id, icono: "fa-puzzle-piece", lugar: "barra", orden: 100, metodos: [], ...conocida, ...(registradas.get(id) || {}), id };
        if (!funcion.Componente || !LUGARES.includes(funcion.lugar) || funcion.oculta) {
            continue;
        }
        if (funcion.metodos.every((metodo) => hay.has(metodo))) {
            salida.push(funcion);
        }
    }
    return salida.sort((a, b) => a.orden - b.orden || a.etiqueta.localeCompare(b.etiqueta));
}
