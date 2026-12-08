/**
 * Lo de arriba de la pantalla: la marca de D'CASA, las cifras de hoy (mensajes y horas conectada), el sonido y el BOTÓN
 * ROJO («Pausar la Zona»), que se ve siempre. Con la Zona pausada sale un aviso: la persona no puede reanudar (solo
 * Gerencia), y el aviso se lo dice.
 */
import { Component, useEnv, useState } from "@odoo/owl";
import { haySonido } from "./sonido";
import { cuando } from "./formato";

export class ZaBotonRojo extends Component {
    static template = "dcasa_zona_ataque.BotonRojo";
    static props = ["*"];

    setup() {
        this.za = useState(useEnv().za);
    }

    get puedePausar() {
        return this.za.estado.puede_pausar !== false;
    }

    get puedeReanudar() {
        return !!this.za.estado.puede_reanudar;
    }
}

export class ZaAvisoDePausa extends Component {
    static template = "dcasa_zona_ataque.AvisoDePausa";
    static props = ["*"];

    setup() {
        this.za = useState(useEnv().za);
    }

    get desde() {
        return this.za.estado.pausada_en ? cuando(this.za.estado.pausada_en) : "";
    }
}

export class ZaEncabezado extends Component {
    static template = "dcasa_zona_ataque.Encabezado";
    static components = { ZaBotonRojo };
    static props = ["*"];

    setup() {
        this.za = useState(useEnv().za);
        this.haySonido = haySonido();
    }

    /** «Hola, Pamela. Esto es lo que más urge.» (el primer nombre de quien mira; sin nombre, solo la segunda frase). */
    get saludo() {
        const nombre = String(this.za.usuario?.nombre || "").trim().split(/\s+/)[0];
        return (nombre ? "Hola, " + nombre + ". " : "") + "Esto es lo que más urge.";
    }

    /** «2.4» (horas con un decimal; «0» si todavía no hay). */
    get horas() {
        const horas = this.za.esfuerzo.horas || 0;
        return horas < 0.05 ? "0" : horas.toFixed(1);
    }
}
