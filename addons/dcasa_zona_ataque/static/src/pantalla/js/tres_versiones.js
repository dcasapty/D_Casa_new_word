/**
 * «Sugerir»: tres versiones del próximo mensaje para este cliente (Suave · Medio · Directo), escritas por Juan en la voz
 * del modo Zona (``za_sugerencias``). Vive en la caja de escribir: cada versión rellena la caja y ahí se edita; NADA se
 * envía hasta que la persona toca «Enviar».
 *
 * Reglas que cuida:
 *  - Nada inventado: si Juan no contesta, se muestra el aviso del servidor (con «Intentar otra vez» si tiene sentido) y la
 *    caja queda como estaba.
 *  - Lo que la persona ya escribió no se pisa sin preguntar.
 *  - Una sola llamada por apertura: cambiar de versión no vuelve a llamar a Juan.
 *
 * La fila «Sugerencias: Suave · Medio · Directo» de la caja (rediseño del 2026-12-14) abre esta misma función con
 * ``props.tono``: se pide a Juan con ese tono (``za_sugerencias(caso_id, tono=…)``), su versión va directo a la caja y la
 * función se ve compacta (solo «Juan está escribiendo…», el error o la pregunta de si se pisa lo escrito). Tocar otro tono
 * después no vuelve a llamar a Juan: ya están las tres. «Sugerir» la muestra entera.
 */
import { Component, onMounted, onWillUpdateProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { CATEGORIA } from "./funciones";
import { MODELO } from "./store";

/** Los tonos, en el orden en que se muestran (las claves son las de ``za_sugerencias``). */
export const TONOS = [
    { clave: "suave", nombre: "Suave" },
    { clave: "medio", nombre: "Medio" },
    { clave: "directo", nombre: "Directo" },
];

export class ZaTresVersiones extends Component {
    static template = "dcasa_zona_ataque.TresVersiones";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({
            cargando: false, versiones: [], avisos: [], error: "", aviso: "", reintentar: false, elegida: null,
            pendiente: null,
        });
        this.ultimoPuesto = "";
        onMounted(() => this.pedir());
        // Otro tono (o el mismo, otra vez) desde la fila de la caja: se pone sin volver a llamar a Juan.
        onWillUpdateProps((siguientes) => {
            if (siguientes.tono && siguientes.pedidoTono !== this.props.pedidoTono && this.state.versiones.length) {
                this.elegirTono(siguientes.tono);
            }
        });
    }

    /** Vista compacta: se llegó por un tono de la fila «Sugerencias». */
    get compacto() {
        return !!this.props.tono;
    }

    elegirTono(tono) {
        const version = this.chips.find((c) => c.tono === tono);
        if (version) {
            this.elegir(version);
        }
    }

    /** Las versiones que llegaron, con el nombre del tono, en el orden de siempre (un tono raro va al final). */
    get chips() {
        const orden = TONOS.map((t) => t.clave);
        const puestas = this.state.versiones.map((v) => {
            const conocido = TONOS.find((t) => t.clave === v.tono);
            const nombre = conocido ? conocido.nombre : v.tono.charAt(0).toUpperCase() + v.tono.slice(1);
            return { tono: v.tono, nombre, texto: v.texto };
        });
        return puestas.sort((a, b) => {
            const ia = orden.indexOf(a.tono);
            const ib = orden.indexOf(b.tono);
            return (ia < 0 ? orden.length : ia) - (ib < 0 ? orden.length : ib);
        });
    }

    async pedir() {
        const s = this.state;
        if (s.cargando) {
            return;
        }
        s.cargando = true;
        s.error = "";
        s.aviso = "";
        s.pendiente = null;
        try {
            const tono = this.props.tono;
            const r = await this.orm.call(MODELO, "za_sugerencias", [this.props.caso.id], tono ? { tono } : {});
            if (r.ok && r.versiones && r.versiones.length) {
                s.versiones = r.versiones;
                s.avisos = r.avisos || [];
                s.reintentar = false;
                if (this.props.tono) {
                    this.elegirTono(this.props.tono);
                }
            } else {
                s.versiones = [];
                s.aviso = r.aviso || "No llegaron las versiones del mensaje.";
                s.reintentar = r.reintentar !== false;
            }
        } catch (error) {
            s.versiones = [];
            s.error = mensajeDeError(error);
            s.reintentar = true;
        } finally {
            s.cargando = false;
        }
    }

    /** ¿La caja tiene algo que la persona escribió ella (y no es una versión que se puso aquí)? */
    get cajaConTextoPropio() {
        const actual = (this.props.texto || "").trim();
        return !!actual && actual !== this.ultimoPuesto.trim();
    }

    elegir(version) {
        if (this.cajaConTextoPropio) {
            this.state.pendiente = version.tono;
            return;
        }
        this.poner(version);
    }

    poner(version) {
        this.state.pendiente = null;
        this.state.elegida = version.tono;
        this.ultimoPuesto = version.texto;
        this.props.ponerTexto(version.texto, { cerrar: false });
    }

    confirmarReemplazo() {
        const version = this.chips.find((c) => c.tono === this.state.pendiente);
        if (version) {
            this.poner(version);
        }
    }

    cancelarReemplazo() {
        this.state.pendiente = null;
    }

    get nombreDeLaElegida() {
        const version = this.chips.find((c) => c.tono === this.state.elegida);
        return version ? version.nombre : "";
    }

    get nombreDelPendiente() {
        const version = this.chips.find((c) => c.tono === this.state.pendiente);
        return version ? version.nombre : "";
    }
}

registry.category(CATEGORIA).add("tres_versiones", { Componente: ZaTresVersiones });
