/**
 * El borde entre la cola (la lista de clientes) y el cliente abierto se arrastra, como en Conversaciones
 * (``dcasa_conversaciones/static/src/js/lista.js``, «o_dcj_tirador»): la lista se ensancha o se angosta, el ancho queda
 * recordado para esta persona en este navegador (las mismas preferencias de Conversaciones, ``preferencias.js``) y doble
 * clic la deja como estaba. También con el teclado: flechas (de 20 en 20 px), Inicio y Fin.
 *
 * Solo en la computadora: en el celular la pantalla muestra una cosa a la vez y no hay borde que mover.
 */
import { Component, onWillUnmount, useState } from "@odoo/owl";
import { user } from "@web/core/user";
import { guardarPreferencia, leerPreferencia } from "@dcasa_conversaciones/js/preferencias";

export const ANCHO_COLA_MIN = 320;
export const ANCHO_COLA_MAX = 760;
/** El ancho de siempre: la columna angosta del boceto de Hillary (2026-12-19; antes, 480 px). */
export const ANCHO_COLA_NORMAL = 360;
/** El cliente abierto nunca se queda con menos que esto, aunque la persona haya elegido una lista muy ancha. */
export const DETALLE_MIN = 560;
/** Con las flechas del teclado el borde se mueve de a tanto. */
export const PASO_CON_TECLADO = 20;
const PREFERENCIA = "za_ancho_cola";

/** Un ancho válido (entre el mínimo y el máximo); sin número, el de siempre. */
export function acotarAncho(px) {
    const n = Number(px);
    if (!Number.isFinite(n) || n <= 0) {
        return ANCHO_COLA_NORMAL;
    }
    return Math.round(Math.min(ANCHO_COLA_MAX, Math.max(ANCHO_COLA_MIN, n)));
}

/** El ancho que esta persona dejó la última vez (o el de siempre). */
export function anchoRecordado(usuarioId = user.userId) {
    const guardado = Number(leerPreferencia(PREFERENCIA, usuarioId));
    return guardado >= ANCHO_COLA_MIN && guardado <= ANCHO_COLA_MAX ? Math.round(guardado) : ANCHO_COLA_NORMAL;
}

export function recordarAncho(px, usuarioId = user.userId) {
    guardarPreferencia(PREFERENCIA, String(acotarAncho(px)), usuarioId);
}

/**
 * La variable de la hoja de estilos: el ancho elegido, sin dejar al cliente abierto con menos de ``DETALLE_MIN`` px ni a
 * la lista con menos del mínimo si la ventana no da para tanto.
 */
export function estiloDelAncho(px) {
    const w = acotarAncho(px);
    return `--za-col-cola: min(${w}px, max(${ANCHO_COLA_MIN}px, 100% - ${DETALLE_MIN}px));`;
}

/** El estado del ancho que comparte la pantalla con su separador. */
export function usarAnchoDeLaCola() {
    return useState({ ancho: anchoRecordado(), arrastrando: false });
}

/**
 * El separador: una franja de 12 px entre las dos columnas (una línea fina que se pinta de azul al pasar el puntero,
 * al arrastrar o con el foco del teclado). Rol ``separator`` con su valor, su mínimo y su máximo.
 */
export class ZaSeparador extends Component {
    static template = "dcasa_zona_ataque.Separador";
    static props = { estado: Object };

    setup() {
        this.estado = useState(this.props.estado);
        this.anchoMin = ANCHO_COLA_MIN;
        this.anchoMax = ANCHO_COLA_MAX;
        this.terminarArrastre = null;
        onWillUnmount(() => this.terminarArrastre?.());
    }

    /** El ancho que de verdad se ve (lo elegido puede no caber en esta ventana). */
    get anchoVisible() {
        const cola = this.columna();
        return cola ? Math.round(cola.getBoundingClientRect().width) : this.estado.ancho;
    }

    columna() {
        return document.querySelector(".o_za .o_za_col_cola");
    }

    poner(px, guardar = false) {
        this.estado.ancho = acotarAncho(px);
        if (guardar) {
            recordarAncho(this.estado.ancho);
        }
    }

    /** Arrastrar: la lista sigue al puntero y, al soltar, el ancho queda recordado. */
    empezarArrastre(ev) {
        if (ev.button !== undefined && ev.button !== 0) {
            return;
        }
        const cola = this.columna();
        if (!cola) {
            return;
        }
        ev.preventDefault();
        const izquierda = cola.getBoundingClientRect().left;
        try {
            ev.currentTarget.setPointerCapture?.(ev.pointerId);
        } catch {
            /* sin captura del puntero: se escucha en el documento igual */
        }
        this.estado.arrastrando = true;
        document.body.classList.add("o_za_arrastrando_ancho");
        const mover = (e) => this.poner(e.clientX - izquierda);
        const soltar = () => this.terminarArrastre?.();
        this.terminarArrastre = () => {
            document.removeEventListener("pointermove", mover);
            document.removeEventListener("pointerup", soltar);
            document.removeEventListener("pointercancel", soltar);
            document.body.classList.remove("o_za_arrastrando_ancho");
            this.estado.arrastrando = false;
            this.terminarArrastre = null;
            recordarAncho(this.estado.ancho);
        };
        document.addEventListener("pointermove", mover);
        document.addEventListener("pointerup", soltar);
        document.addEventListener("pointercancel", soltar);
    }

    conTeclado(ev) {
        const pasos = { ArrowLeft: -PASO_CON_TECLADO, ArrowRight: PASO_CON_TECLADO };
        if (ev.key in pasos) {
            ev.preventDefault();
            // Desde lo que se ve (si lo elegido no cabe, la flecha igual mueve algo).
            this.poner(Math.min(this.estado.ancho, this.anchoVisible) + pasos[ev.key], true);
        } else if (ev.key === "Home" || ev.key === "End") {
            ev.preventDefault();
            this.poner(ev.key === "Home" ? ANCHO_COLA_MIN : ANCHO_COLA_MAX, true);
        }
    }

    /** Doble clic: el ancho de siempre. */
    restablecer() {
        this.poner(ANCHO_COLA_NORMAL, true);
    }
}

// ----------------------------------------------------------------------------------------------------------------------
// El borde entre el chat y el panel de la derecha (la ficha del cliente, «🚚 Envío», «Foto», «Cerrar venta»): se arrastra
// igual que el de la lista (pedido del dueño, 2026-12-20: «esa línea de derecha a centro también debería ser modular»).
// El panel se ensancha hacia la IZQUIERDA; el ancho queda recordado para la persona y doble clic lo deja como estaba.
// ----------------------------------------------------------------------------------------------------------------------

export const ANCHO_LADO_MIN = 320;
export const ANCHO_LADO_MAX = 640;
export const ANCHO_LADO_NORMAL = 380;
/** El chat nunca se queda con menos que esto por culpa del panel. */
export const CHAT_MIN = 420;
const PREFERENCIA_LADO = "za_ancho_lado";
const PREFERENCIA_FICHA = "za_ficha_abierta";

export function acotarLado(px) {
    const n = Number(px);
    if (!Number.isFinite(n) || n <= 0) {
        return ANCHO_LADO_NORMAL;
    }
    return Math.round(Math.min(ANCHO_LADO_MAX, Math.max(ANCHO_LADO_MIN, n)));
}

export function anchoDelLadoRecordado(usuarioId = user.userId) {
    const guardado = Number(leerPreferencia(PREFERENCIA_LADO, usuarioId));
    return guardado >= ANCHO_LADO_MIN && guardado <= ANCHO_LADO_MAX ? Math.round(guardado) : ANCHO_LADO_NORMAL;
}

/** La variable de la hoja de estilos: el ancho elegido, sin dejar al chat con menos de ``CHAT_MIN`` px. */
export function estiloDelLado(px) {
    return `--za-col-lado: min(${acotarLado(px)}px, max(${ANCHO_LADO_MIN}px, 100% - ${CHAT_MIN}px));`;
}

/** ¿La persona dejó la ficha del cliente abierta? Sin elegir: abierta solo en pantallas amplias (como en Conversaciones). */
export function fichaRecordada(usuarioId = user.userId) {
    const guardado = leerPreferencia(PREFERENCIA_FICHA, usuarioId);
    if (guardado === "1" || guardado === "0") {
        return guardado === "1";
    }
    try {
        return !!window.matchMedia?.("(min-width: 1600px) and (min-height: 800px)")?.matches;
    } catch {
        return false;
    }
}

export function recordarFicha(abierta, usuarioId = user.userId) {
    guardarPreferencia(PREFERENCIA_FICHA, abierta ? "1" : "0", usuarioId);
}

export function usarAnchoDelLado() {
    return useState({ ancho: anchoDelLadoRecordado(), arrastrando: false });
}

export class ZaSeparadorLado extends Component {
    static template = "dcasa_zona_ataque.SeparadorLado";
    static props = { estado: Object };

    setup() {
        this.estado = useState(this.props.estado);
        this.anchoMin = ANCHO_LADO_MIN;
        this.anchoMax = ANCHO_LADO_MAX;
        this.terminarArrastre = null;
        onWillUnmount(() => this.terminarArrastre?.());
    }

    panel() {
        return document.querySelector(".o_za .o_za_detalle > .o_za_lado");
    }

    get anchoVisible() {
        const panel = this.panel();
        return panel ? Math.round(panel.getBoundingClientRect().width) : this.estado.ancho;
    }

    poner(px, guardar = false) {
        this.estado.ancho = acotarLado(px);
        if (guardar) {
            guardarPreferencia(PREFERENCIA_LADO, String(this.estado.ancho), user.userId);
        }
    }

    empezarArrastre(ev) {
        if (ev.button !== undefined && ev.button !== 0) {
            return;
        }
        const panel = this.panel();
        if (!panel) {
            return;
        }
        ev.preventDefault();
        const derecha = panel.getBoundingClientRect().right;
        try {
            ev.currentTarget.setPointerCapture?.(ev.pointerId);
        } catch {
            /* sin captura del puntero: se escucha en el documento igual */
        }
        this.estado.arrastrando = true;
        document.body.classList.add("o_za_arrastrando_ancho");
        const mover = (e) => this.poner(derecha - e.clientX);
        const soltar = () => this.terminarArrastre?.();
        this.terminarArrastre = () => {
            document.removeEventListener("pointermove", mover);
            document.removeEventListener("pointerup", soltar);
            document.removeEventListener("pointercancel", soltar);
            document.body.classList.remove("o_za_arrastrando_ancho");
            this.estado.arrastrando = false;
            this.terminarArrastre = null;
            guardarPreferencia(PREFERENCIA_LADO, String(this.estado.ancho), user.userId);
        };
        document.addEventListener("pointermove", mover);
        document.addEventListener("pointerup", soltar);
        document.addEventListener("pointercancel", soltar);
    }

    /** Con el teclado: la flecha izquierda ensancha el panel (el borde va hacia la izquierda) y la derecha lo angosta. */
    conTeclado(ev) {
        const pasos = { ArrowLeft: PASO_CON_TECLADO, ArrowRight: -PASO_CON_TECLADO };
        if (ev.key in pasos) {
            ev.preventDefault();
            this.poner(Math.min(this.estado.ancho, this.anchoVisible) + pasos[ev.key], true);
        } else if (ev.key === "Home" || ev.key === "End") {
            ev.preventDefault();
            this.poner(ev.key === "Home" ? ANCHO_LADO_MIN : ANCHO_LADO_MAX, true);
        }
    }

    restablecer() {
        this.poner(ANCHO_LADO_NORMAL, true);
    }
}
