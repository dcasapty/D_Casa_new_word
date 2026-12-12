/**
 * Tema del panel: claro de día, oscuro de noche (decisión del dueño, 2026-12-12).
 *
 * El servidor decide el tema al armar cada pantalla (`ir.http.color_scheme`, en models/ir_http.py) y entrega ya la hoja
 * de estilos que toca: nada parpadea al cargar ni se cambia en caliente. De fábrica es «Automático»: oscuro entre las
 * horas que pone Gerencia (de fábrica, 6 p. m. a 6 a. m., hora de Panamá) y claro el resto del día. Cada persona puede
 * dejarlo fijo en Claro o en Oscuro desde el menú de su usuario (arriba a la derecha; en el celular, el menú de arriba a
 * la izquierda): se guarda en sus ajustes de usuario de Odoo (`res.users.settings.dcasa_tema`), así vale en todos sus
 * equipos.
 *
 * Nunca se recarga solo: a quien está escribiendo no se le puede mover la pantalla. Pasada la hora de cambio, a quien
 * tiene el panel abierto le sale un aviso discreto con el botón «Cambiar ahora»; si lo ignora, el tema nuevo llega con
 * la siguiente carga de la pantalla.
 *
 * Las gráficas de Odoo, su editor de código y otros adornos leen la galleta `color_scheme` desde JavaScript: la deja el
 * servidor junto con la pantalla. Esta pantalla solo la borra al escoger un tema (era el interruptor de antes, que la
 * ponía a mano: con el cambio por horario apagado sigue mandando en ese navegador; encendido, el servidor la reescribe).
 */
import { markup } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { cookie } from "@web/core/browser/cookie";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";

/** El ajuste de la persona (`res.users.settings`, en models/res_users_settings.py). */
export const AJUSTE = "dcasa_tema";
export const GALLETA = "color_scheme";
export const TEMAS = Object.freeze([
    ["auto", "Tema automático"],
    ["claro", "Tema claro"],
    ["oscuro", "Tema oscuro"],
]);
/** `setTimeout` no admite más de 2^31 ms (24 días): de sobra para las 12 horas más largas posibles. */
const MAXIMO_MS = 2 ** 31 - 1;

export const tema = {
    /** Lo que el servidor dijo al armar esta pantalla: `{esquema, pref, manual, cambia_en_s, cambia_a}`. */
    info() {
        return session.dcasa_tema || {};
    },
    /**
     * Cuál de los tres se ve marcado: el que la persona guardó. Si el cambio por horario está apagado y en este navegador
     * quedó el «Modo oscuro» de antes, puesto a mano, esa pantalla está oscura sin importar la hora y se marca «oscuro».
     */
    actual() {
        if (this.info().manual) {
            return "oscuro";
        }
        const guardado = user.settings?.[AJUSTE];
        return TEMAS.some(([clave]) => clave === guardado) ? guardado : "auto";
    },
    /** Guarda la elección, borra la galleta puesta a mano y recarga: el servidor entrega la hoja de estilos que toca. */
    async poner(valor) {
        if (valor === this.actual() && !this.info().manual) {
            return;
        }
        await user.setUserSettings(AJUSTE, valor);
        cookie.delete(GALLETA);
        this.recargar();
    },
    recargar() {
        browser.location.reload();
    },
    /** Pasó la hora de cambio: un aviso con un botón, sin tocar la pantalla. */
    avisar(notification, info = this.info()) {
        const aOscuro = info.esquema !== "dark";
        const hora = info.cambia_a ? `Ya son las ${info.cambia_a}: ` : "";
        notification.add(
            hora + (aOscuro
                ? "de noche el panel se ve oscuro. ¿Lo cambiamos ahora?"
                : "de día el panel se ve claro. ¿Lo cambiamos ahora?"),
            {
                type: "info",
                autocloseDelay: 30000,
                buttons: [{ name: "Cambiar ahora", primary: true, onClick: () => this.recargar() }],
            }
        );
    },
};

/** El renglón de cada tema en el menú del usuario; el elegido lleva una palomita. */
function renglon(clave, rotulo, secuencia) {
    return () => {
        const elegido = tema.actual() === clave;
        return {
            type: "item",
            id: `dcasa_tema_${clave}`,
            description: markup`<span class="d-flex justify-content-between align-items-center w-100">
                <span>${rotulo}</span>${elegido ? markup`<i class="fa fa-check ms-3" role="img" aria-label="Elegido"/>` : ""}
            </span>`,
            callback: () => tema.poner(clave),
            sequence: secuencia,
        };
    };
}

TEMAS.forEach(([clave, rotulo], i) => {
    registry.category("user_menuitems").add(`dcasa_tema_${clave}`, renglon(clave, rotulo, 55 + i));
});

/** Programa el aviso de la hora de cambio (solo en «Automático» con el cambio por horario encendido). */
export const temaService = {
    dependencies: ["notification"],
    start(env, { notification }) {
        const info = tema.info();
        if (info.cambia_en_s > 0) {
            browser.setTimeout(() => tema.avisar(notification, info), Math.min(info.cambia_en_s * 1000, MAXIMO_MS));
        }
    },
};
registry.category("services").add("dcasa_tema", temaService);
