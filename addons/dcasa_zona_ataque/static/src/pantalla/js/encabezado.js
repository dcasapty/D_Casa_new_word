/**
 * Los avisos de arriba de la pantalla. Desde el 2026-12-20 ya no hay encabezado (ni saludo, ni cifras repetidas con los
 * filtros, ni el botón rojo: «Pausar la Zona» vive en Ajustes de la Zona). Con la Zona pausada sale un aviso: la persona
 * no puede reanudar (solo Gerencia), y el aviso se lo dice. Si la pausó sola WhatsApp (bloqueó o limitó el número) el aviso dice por qué, y si
 * Gerencia reanuda con el número todavía bloqueado sale otro aviso que lo dice claro (nada sale hasta que el puente
 * se reconecte).
 */
import { Component, useEnv, useState } from "@odoo/owl";
import { cuando } from "./formato";
import { dolares } from "@dcasa_conversaciones/js/utilidades";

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

export class ZaAvisoDeBloqueo extends Component {
    static template = "dcasa_zona_ataque.AvisoDeBloqueo";
    static props = ["*"];

    setup() {
        this.za = useState(useEnv().za);
    }
}

/** Las cifras de esfuerzo de hoy (mensajes, horas conectada y primeros mensajes por el QR): viven en «Resultados». */
export class ZaCifrasDeHoy extends Component {
    static template = "dcasa_zona_ataque.CifrasDeHoy";
    static props = ["*"];

    setup() {
        this.za = useState(useEnv().za);
    }

    /** Los primeros mensajes que ya salieron hoy por el QR (día de Panamá): solo el número que da el servidor. */
    get primerosHoy() {
        return this.za.estado.primeros_hoy || 0;
    }

    /** El tope de personas nuevas por día de la Zona, o ``null`` si no hay tope (entonces solo se muestra «N»). */
    get primerosTope() {
        return this.za.estado.primeros_por_dia || null;
    }

    /** Ventanas de 24 horas del oficial que se cierran antes de que termine el día (hora de Panamá). */
    get cierranHoy() {
        return this.za.encabezado.cierran_hoy || 0;
    }

    /** «$214» lo cotizado hoy en cotizaciones que armó la Zona, sin ITBMS. */
    get cotizadoHoy() {
        return dolares(this.za.encabezado.cotizado_hoy || 0);
    }

    /** «2.4» (horas con un decimal; «0» si todavía no hay). */
    get horas() {
        const horas = this.za.esfuerzo.horas || 0;
        return horas < 0.05 ? "0" : horas.toFixed(1);
    }
}
