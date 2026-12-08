/**
 * «Puesta en marcha» (CRM › Zona de Ataque › Puesta en marcha): una guía de qué falta llenar o encender para que cada cosa
 * de la Zona funcione, en palabras sencillas y con un botón que lleva al sitio exacto donde se arregla. Solo Gerencia y
 * administración.
 *
 * Es SOLO una guía: lee ``za_puesta_en_marcha`` (el servidor decide el estado de cada cosa) y abre las pantallas de Odoo que
 * ya existen. No enciende, no apaga ni cambia NADA desde aquí. Si el servidor no pudo comprobar algo, lo dice («No pude
 * comprobarlo») y la pantalla sigue.
 *
 * También vive aquí ``ZaAvisoPuesta``: el aviso discreto de la pantalla de trabajo («Te faltan 2 cosas… Ver la lista»), que
 * solo ven Gerencia y administración y solo si hay algo en «falta».
 */
import { Component, onMounted, useEnv, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { haceCuanto, plural } from "./formato";
import { esAccesoNegado, MODELO } from "./store";

/** La acción de Odoo de esta pantalla (la que abre el aviso de la pantalla de trabajo). */
export const ACCION_PUESTA = "dcasa_zona_ataque.accion_za_puesta_en_marcha";

/** Cómo se llama y se dibuja cada estado (el color lo ponen las variables --za-* de la hoja). */
export const ESTADOS = {
    listo: { etiqueta: "Listo", icono: "fa-check-circle" },
    falta: { etiqueta: "Falta", icono: "fa-times-circle" },
    cuidado: { etiqueta: "Con cuidado", icono: "fa-exclamation-triangle" },
    opcional: { etiqueta: "Opcional", icono: "fa-circle-o" },
};

/** Lo que dice el título de un grupo plegado: cuántas cosas piden algo. */
export function resumenDeGrupo(grupo) {
    const cuenta = (estado) => grupo.items.filter((i) => i.estado === estado).length;
    const faltan = cuenta("falta");
    const cuidados = cuenta("cuidado");
    const partes = [];
    if (faltan) {
        partes.push(plural(faltan, "falta", "faltan"));
    }
    if (cuidados) {
        partes.push(plural(cuidados, "con cuidado", "con cuidado"));
    }
    return partes.length ? partes.join(" · ") : "todo listo";
}

export class ZaPuestaEnMarcha extends Component {
    static template = "dcasa_zona_ataque.PuestaEnMarcha";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.estados = ESTADOS;
        this.state = useState({
            cargando: true, comprobando: false, error: "", sinPermiso: false, datos: null,
            // Los grupos que la persona abrió o cerró a mano: lo demás se decide solo (abiertos los que piden algo).
            abiertos: {},
        });
        onMounted(() => this.cargar());
    }

    get datos() {
        return this.state.datos;
    }

    /** El tono de la tarjeta de arriba: lo más grave que haya. */
    get tono() {
        const d = this.datos;
        if (!d) {
            return "listo";
        }
        return d.faltan ? "falta" : d.cuidados ? "cuidado" : "listo";
    }

    get conteos() {
        const c = this.datos?.conteos || {};
        const hay = [];
        if (c.falta) {
            hay.push({ estado: "falta", texto: plural(c.falta, "falta", "faltan") });
        }
        if (c.cuidado) {
            hay.push({ estado: "cuidado", texto: plural(c.cuidado, "con cuidado", "con cuidado") });
        }
        if (c.listo) {
            hay.push({ estado: "listo", texto: plural(c.listo, "lista", "listas") });
        }
        if (c.opcional) {
            hay.push({ estado: "opcional", texto: plural(c.opcional, "opcional", "opcionales") });
        }
        return hay;
    }

    get comprobado() {
        return this.datos?.generado_en ? haceCuanto(this.datos.generado_en) : "";
    }

    async cargar(otraVez = false) {
        const s = this.state;
        s.comprobando = otraVez;
        s.cargando = !s.datos;
        try {
            s.datos = await this.orm.call(MODELO, "za_puesta_en_marcha", []);
            s.error = "";
            s.sinPermiso = false;
        } catch (error) {
            s.sinPermiso = esAccesoNegado(error);
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
            s.comprobando = false;
        }
    }

    comprobar() {
        return this.cargar(true);
    }

    // ------------------------------------------------------------------
    // Grupos plegables
    // ------------------------------------------------------------------

    /** Por omisión se abren los grupos que piden algo; los que ya están listos quedan plegados. */
    abierto(grupo) {
        const elegido = this.state.abiertos[grupo.clave];
        if (elegido !== undefined) {
            return elegido;
        }
        return grupo.items.some((i) => i.estado === "falta" || i.estado === "cuidado");
    }

    alternar(grupo) {
        this.state.abiertos[grupo.clave] = !this.abierto(grupo);
    }

    resumenDe(grupo) {
        return resumenDeGrupo(grupo);
    }

    // ------------------------------------------------------------------
    // El botón de cada cosa: abre el sitio exacto (una acción de Odoo que ya existe). Nada se cambia desde aquí.
    // ------------------------------------------------------------------

    abrir(item) {
        const accion = item.accion;
        if (!accion || !accion.puede) {
            return;
        }
        if (accion.tipo === "accion") {
            this.action.doAction(accion.destino);
        } else if (accion.tipo === "registro") {
            const [modelo, id] = accion.destino.split(":");
            this.action.doAction({
                type: "ir.actions.act_window", res_model: modelo, res_id: Number(id), views: [[false, "form"]],
                target: "current",
            });
        }
    }

    /** ¿Este item tiene algo que abrir? */
    hayBoton(item) {
        return !!item.accion && item.accion.tipo !== "ninguna" && !!item.accion.texto;
    }

    /** Los que piden algo (falta o cuidado) llevan el botón fuerte; los demás, el suave. */
    botonFuerte(item) {
        return item.estado === "falta" || item.estado === "cuidado";
    }
}

/** El aviso discreto de la pantalla de trabajo: solo Gerencia y administración, solo si hay algo en «falta». */
export class ZaAvisoPuesta extends Component {
    static template = "dcasa_zona_ataque.AvisoPuesta";
    static props = ["*"];

    setup() {
        this.za = useState(useEnv().za);
        this.action = useService("action");
    }

    get texto() {
        const n = this.za.puesta?.faltan || 0;
        return n === 1 ? "Te falta 1 cosa para que la Zona funcione del todo." : "Te faltan " + n + " cosas para que la Zona funcione del todo.";
    }

    ver() {
        this.action.doAction(ACCION_PUESTA);
    }

    ocultar() {
        this.za.puestaOculta = true;
    }
}

registry.category("actions").add("dcasa_zona_ataque.puesta_en_marcha", ZaPuestaEnMarcha);
