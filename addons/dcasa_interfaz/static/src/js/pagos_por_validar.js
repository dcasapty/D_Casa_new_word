/**
 * «Pagos por validar» del Inicio: los comprobantes que esperan, con «Sí entró», «No entró» y «Entró otro monto» (docs/WHATSAPP_INTERNO.md).
 *
 * Todo lo decide el servidor (`dcasa.za.comprobante`: quién puede, cuánto falta, qué se registra). «Sí entró» manda el
 * monto que la persona vio: si cambió mientras tanto, el servidor no registra nada y lo dice.
 *
 * **Lista o columnas** (pedido del dueño, 23 dic 2026: «arrastrar el estado de un pago», como en el tablero de envíos).
 * En la computadora se puede ver en columnas («Por validar» · «Validados» · «Rechazados», lo resuelto de hoy) y
 * arrastrar una tarjeta que espera: soltarla en «Validados» es tocar «Sí entró» y en «Rechazados» es tocar «No entró». La tarjeta
 * queda en esa columna pidiendo lo mismo de siempre (confirmar el monto, o el motivo) y nada se registra hasta
 * confirmar; «Volver» la devuelve. No hay nada nuevo en el servidor: son los mismos métodos, con sus mismas reglas.
 * Lo ya validado o rechazado no se arrastra (no existe una reversa del pago: deshacerlo se hace en Odoo). En el celular
 * no hay columnas: la lista y los botones de siempre.
 */
import { Component, onWillUnmount, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";

const CADA_CUANTO = 60000;
const RECUERDO = "dcasa_pagos_vista";
// A qué botón equivale soltar en cada columna.
const AL_SOLTAR = { validado: "si", rechazado: "no" };

/** La vista con que se quedó esta pestaña (si el navegador no deja guardar, la lista). */
function vistaRecordada() {
    try {
        return browser.sessionStorage.getItem(RECUERDO) === "columnas" ? "columnas" : "lista";
    } catch {
        return "lista";
    }
}

export class PagosPorValidar extends Component {
    static template = "dcasa_interfaz.PagosPorValidar";
    static props = { datos: Object, dinero: Function };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.aviso = useService("notification");
        this.ui = useState(useService("ui"));
        // `abierto`: el pago que se está contestando y qué se tocó ("si" y "otro" piden confirmar; "no", el motivo).
        // `soltado`: la columna donde se soltó ese pago (espera su confirmación ahí). `arrastrando` y `sobre`: solo
        // mientras se arrastra. `oferta`: el botón que trae el aviso cuando «Lo apartado no se vende» frena la venta de
        // ese pago («Pedir permiso a Gerencia» o, si quien valida es de Gerencia, «Decidir ahora»).
        this.state = useState({
            datos: this.props.datos, abierto: null, que: "", motivo: "", ocupado: false, error: "", oferta: null,
            vista: vistaRecordada(), soltado: "", arrastrando: null, sobre: "",
        });
        const reloj = browser.setInterval(() => this.refrescar(), CADA_CUANTO);
        onWillUnmount(() => browser.clearInterval(reloj));
    }

    async refrescar() {
        if (this.state.abierto || this.state.ocupado || this.state.arrastrando || document.hidden) {
            return;
        }
        const datos = await this.orm.silent.call("dcasa.za.comprobante", "inicio_pagos", []).catch(() => null);
        if (datos && !this.state.abierto && !this.state.ocupado && !this.state.arrastrando) {
            this.state.datos = datos;
        }
    }

    // ------------------------------------------------------------------
    // Lista o columnas
    // ------------------------------------------------------------------

    /** En el celular siempre la lista (arrastrar con el dedo no es cómodo). */
    get enColumnas() {
        return this.state.vista === "columnas" && !this.ui.isSmall;
    }

    ver(vista) {
        this.volver();
        this.state.vista = vista;
        try {
            browser.sessionStorage.setItem(RECUERDO, vista);
        } catch {
            // Sin permiso para guardar: la vista vale mientras dure la pantalla.
        }
    }

    get columnas() {
        const datos = this.state.datos;
        const soltada = this.state.soltado && datos.filas.find((f) => f.id === this.state.abierto);
        const columna = (clave, nombre, resueltos, pista, nota) => ({
            clave, nombre, pista, nota,
            cantidad: resueltos?.cantidad || 0,
            filas: resueltos?.filas || [],
            soltada: soltada && this.state.soltado === clave ? soltada : null,
        });
        return [
            {
                clave: "pendiente", nombre: "Por validar", cantidad: datos.cantidad, soltada: null,
                filas: soltada ? datos.filas.filter((f) => f.id !== soltada.id) : datos.filas,
            },
            columna("validado", "Validados", datos.validados, "Suelta aquí: sí entró",
                "Lo validado no se devuelve arrastrando: deshacer un pago se hace en Odoo."),
            columna("rechazado", "Rechazados", datos.rechazados, "Suelta aquí: no entró",
                "Un rechazado no vuelve: se manda el comprobante otra vez."),
        ];
    }

    // ------------------------------------------------------------------
    // Arrastrar (solo lo que espera y esta persona puede contestar; el servidor lo vuelve a revisar)
    // ------------------------------------------------------------------

    alTomar(fila, ev) {
        if (!fila.arrastra || this.state.ocupado) {
            ev.preventDefault();
            return;
        }
        this.volver();
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", String(fila.id));
        this.state.arrastrando = fila.id;
    }

    alPasar(columna, ev) {
        if (this.state.arrastrando && AL_SOLTAR[columna.clave]) {
            ev.preventDefault();
            ev.dataTransfer.dropEffect = "move";
            this.state.sobre = columna.clave;
        }
    }

    alSalir(columna, ev) {
        if (this.state.sobre === columna.clave && !ev.currentTarget.contains(ev.relatedTarget)) {
            this.state.sobre = "";
        }
    }

    /** Soltar es tocar el botón de esa columna: abre la misma confirmación; todavía no se registra nada. */
    alSoltar(columna, ev) {
        const fila = this.state.datos.filas.find((f) => f.id === this.state.arrastrando);
        const que = AL_SOLTAR[columna.clave];
        this.alTerminar();
        if (!fila || !que || !fila.arrastra) {
            return;
        }
        ev.preventDefault();
        this.abrir(fila, que);
        this.state.soltado = columna.clave;
    }

    alTerminar() {
        Object.assign(this.state, { arrastrando: null, sobre: "" });
    }

    // ------------------------------------------------------------------
    // Contestar
    // ------------------------------------------------------------------

    abrir(fila, que) {
        Object.assign(this.state, { abierto: fila.id, que, motivo: "", error: "", oferta: null, soltado: "" });
    }

    volver() {
        Object.assign(this.state, { abierto: null, que: "", motivo: "", error: "", oferta: null, soltado: "" });
    }

    siEntro(fila) {
        return this.contestar("inicio_si_entro", [fila.id, fila.monto], `Registraste ${this.props.dinero(fila.monto)} de ${fila.orden}.`);
    }

    otroMonto(fila) {
        return this.contestar("inicio_otro_monto", [fila.id], `El pago de ${fila.orden} queda para resolver en Odoo.`);
    }

    noEntro(fila, motivo) {
        if (motivo.trim().length < 3) {
            this.state.error = "Escribe por qué no entró.";
            return;
        }
        return this.contestar("inicio_no_entro", [fila.id, motivo], `El pago de ${fila.orden} quedó rechazado.`);
    }

    async contestar(metodo, argumentos, listo) {
        if (this.state.ocupado) {
            return;
        }
        Object.assign(this.state, { ocupado: true, error: "", oferta: null });
        try {
            // `dcasa_ofrece_permiso`: si «Lo apartado no se vende» frena la venta, que el aviso traiga su botón (igual
            // que al tocar «Confirmar» en el pedido). No da permiso de nada: solo cambia la forma del aviso.
            const datos = await this.orm.call("dcasa.za.comprobante", metodo, argumentos, {
                context: { dcasa_ofrece_permiso: true },
            });
            this.volver();
            this.state.datos = datos;
            this.aviso.add(listo, { type: "success" });
        } catch (error) {
            // No se registró nada: se dice aquí mismo, al lado del pago.
            const datos = error?.data;
            if (datos?.name === "odoo.exceptions.RedirectWarning" && Array.isArray(datos.arguments)) {
                // El aviso trae un botón: el texto, la acción, cómo se llama el botón y a qué pedido va.
                const [texto, accion, boton, contexto] = datos.arguments;
                Object.assign(this.state, {
                    error: texto,
                    oferta: { accion, boton, contexto: contexto || {}, repetir: { metodo, argumentos, listo } },
                });
            } else {
                this.state.error = datos?.message || "No se pudo guardar. Revisa la conexión y vuelve a intentar.";
            }
        } finally {
            this.state.ocupado = false;
        }
    }

    /**
     * El botón del aviso del freno. Quien no es de Gerencia deja la venta esperando el permiso (y, cuando Gerencia
     * conteste, vuelve a tocar «Sí entró»). A Gerencia se le abre la ficha «¿Vendemos lo apartado?»: al cerrarla se
     * repite sola la validación del pago, con el mismo monto que vio. El servidor vuelve a revisar todo: si dijo «Sí,
     * véndela», el pago se registra; si dijo «No» o cerró, el freno sigue y el pago no se toca.
     */
    async ofrecer() {
        const oferta = this.state.oferta;
        if (!oferta || this.state.ocupado) {
            return;
        }
        Object.assign(this.state, { error: "", oferta: null });
        const { metodo, argumentos, listo } = oferta.repetir;
        await this.action.doAction(oferta.accion, {
            additionalContext: { ...oferta.contexto, dcasa_permiso_sin_recarga: true },
            onClose: () => this.contestar(metodo, argumentos, listo),
        });
    }

    verComprobante(fila) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dcasa.za.comprobante",
            res_id: fila.id,
            views: [[false, "form"]],
        });
    }

    verTodos() {
        return this.action.doAction("dcasa_zona_ataque.accion_za_comprobantes");
    }
}
