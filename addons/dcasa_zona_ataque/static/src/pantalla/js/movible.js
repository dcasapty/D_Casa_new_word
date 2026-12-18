/**
 * Las ventanas de la Zona se mueven tomándolas por su cabecera, como las ventanas de Odoo que se abren en Conversaciones
 * (``web/core/dialog``: se arrastran por su barra de título). Sirve para las que se abren encima («Nuevo cliente»,
 * «Ráfaga», «Lote de hoy») y para las que viven pegadas al chat («Cerrar venta», «Sugerir», «Plantilla»): al arrastrar
 * su cabecera se despegan y quedan flotando donde la persona las suelte, y el chat recupera ese espacio. Doble clic en la
 * cabecera la devuelve a su lugar. Al cerrarla y volverla a abrir, sale en su lugar de siempre.
 *
 * Solo en la computadora: en el celular cada ventana ocupa la pantalla entera y no hay a dónde moverla.
 *
 * Se escucha una sola vez en la raíz de la pantalla (delegado): las ventanas no necesitan nada más que su clase de
 * cabecera (``o_za_panel_cabeza`` u ``o_za_funcion_cabeza``), así que ninguna plantilla cambia para moverse.
 */
import { useEffect } from "@odoo/owl";

export const CABEZAS = ".o_za_panel_cabeza, .o_za_funcion_cabeza";
export const VENTANAS = ".o_za_panel_funcion, .o_za_lado, .o_za_funcion_abierta";
/** Lo que se toca dentro de una cabecera sin mover la ventana (la ×, «Volver al chat»...). */
const IGNORAR = "button, a, input, textarea, select, label, summary, [contenteditable]";
/** Lo que hay que mover el puntero para que cuente como arrastrar (un clic no despega nada). */
const UMBRAL = 4;
/** Siempre queda a la vista al menos esto de la ventana, para poder volver a tomarla. */
const BORDE_VISIBLE = 96;
const ESTILOS = [
    "position", "left", "top", "right", "bottom", "width", "height", "max-width", "max-height", "min-width", "transform",
    "margin", "animation", "flex", "z-index",
];

function acotar(valor, minimo, maximo) {
    return Math.min(Math.max(valor, minimo), Math.max(minimo, maximo));
}

/** Pone la ventana en (x, y) sin que se salga de la pantalla. */
function colocar(ventana, x, y) {
    const ancho = ventana.offsetWidth;
    const izquierda = acotar(x, BORDE_VISIBLE - ancho, window.innerWidth - BORDE_VISIBLE);
    // Si cabe entera, no se sale por abajo; si no, al menos su cabecera queda a la vista.
    const alto = ventana.offsetHeight;
    const arriba = acotar(y, 0, alto <= window.innerHeight ? window.innerHeight - alto : window.innerHeight - 48);
    ventana.style.setProperty("left", izquierda + "px");
    ventana.style.setProperty("top", arriba + "px");
}

/** La despega de donde está: queda flotando en el mismo lugar y con el mismo tamaño (como mucho, el 80 % del alto de la ventana). */
function despegar(ventana, rect) {
    const alto = Math.min(rect.height, Math.round(window.innerHeight * 0.8));
    const estilos = {
        position: "fixed", right: "auto", bottom: "auto", width: rect.width + "px", height: alto + "px",
        "max-width": "none", "max-height": "none", "min-width": "0", transform: "none", margin: "0", animation: "none",
        flex: "none", "z-index": "35",
    };
    for (const [nombre, valor] of Object.entries(estilos)) {
        ventana.style.setProperty(nombre, valor);
    }
    ventana.classList.add("o_za_flotante");
    colocar(ventana, rect.left, rect.top);
}

/** La vuelve a su lugar de siempre. */
export function devolver(ventana) {
    ventana.classList.remove("o_za_flotante");
    for (const nombre of ESTILOS) {
        ventana.style.removeProperty(nombre);
    }
}

/**
 * Activa el mover en la raíz ``ref`` de la pantalla. ``activo()`` dice si se puede (solo en la computadora). Devuelve una
 * función que devuelve todas las ventanas a su lugar (p. ej. al pasar al tamaño del celular).
 */
export function usarVentanasMovibles(ref, activo) {
    const devolverTodas = () => ref.el?.querySelectorAll(".o_za_flotante").forEach(devolver);
    useEffect(
        (raiz) => {
            if (!raiz) {
                return;
            }
            let terminar = null;
            const alApretar = (ev) => {
                if ((ev.button !== undefined && ev.button !== 0) || !activo()) {
                    return;
                }
                const cabeza = ev.target.closest?.(CABEZAS);
                if (!cabeza || !raiz.contains(cabeza) || ev.target.closest(IGNORAR)) {
                    return;
                }
                const ventana = cabeza.closest(VENTANAS);
                if (!ventana) {
                    return;
                }
                ev.preventDefault();
                const inicioX = ev.clientX;
                const inicioY = ev.clientY;
                let desde = null;   // dónde estaba la ventana al empezar a arrastrar
                const mover = (e) => {
                    const dx = e.clientX - inicioX;
                    const dy = e.clientY - inicioY;
                    if (!desde) {
                        if (Math.hypot(dx, dy) < UMBRAL) {
                            return;
                        }
                        const rect = ventana.getBoundingClientRect();
                        if (!ventana.classList.contains("o_za_flotante")) {
                            despegar(ventana, rect);
                        }
                        desde = { x: rect.left, y: rect.top };
                        ventana.classList.add("o_za_moviendose");
                        document.body.classList.add("o_za_moviendo_ventana");
                    }
                    colocar(ventana, desde.x + dx, desde.y + dy);
                };
                const soltar = () => terminar?.();
                terminar = () => {
                    document.removeEventListener("pointermove", mover);
                    document.removeEventListener("pointerup", soltar);
                    document.removeEventListener("pointercancel", soltar);
                    ventana.classList.remove("o_za_moviendose");
                    document.body.classList.remove("o_za_moviendo_ventana");
                    terminar = null;
                };
                document.addEventListener("pointermove", mover);
                document.addEventListener("pointerup", soltar);
                document.addEventListener("pointercancel", soltar);
            };
            const alDobleClic = (ev) => {
                const cabeza = ev.target.closest?.(CABEZAS);
                if (!cabeza || ev.target.closest(IGNORAR)) {
                    return;
                }
                const ventana = cabeza.closest(".o_za_flotante");
                if (ventana) {
                    devolver(ventana);
                }
            };
            raiz.addEventListener("pointerdown", alApretar);
            raiz.addEventListener("dblclick", alDobleClic);
            return () => {
                terminar?.();
                raiz.removeEventListener("pointerdown", alApretar);
                raiz.removeEventListener("dblclick", alDobleClic);
            };
        },
        () => [ref.el]
    );
    return devolverTodas;
}
