/**
 * La cola de la Zona: el tablero de lo que más urge, los filtros con sus conteos y las tarjetas livianas de cada
 * cliente (primero los que acaban de contestar, luego por puntuación: el orden lo da el servidor y aquí no se cambia).
 */
import { Component, useEnv, useState } from "@odoo/owl";
import { FILTROS, FILTROS_DEL_TABLERO, cuando, dolares, haceCuanto, horaDeTurno, resumenDeCaso, ventanaDe } from "./formato";

const FILTRO = Object.fromEntries(FILTROS.map((f) => [f.clave, f]));

export class ZaTarjeta extends Component {
    static template = "dcasa_zona_ataque.Tarjeta";
    static props = ["caso", "abierta", "nuevo", "maxPuntuacion", "alAbrir", "alDescartar"];

    setup() {
        this.za = useState(useEnv().za);
    }

    get caso() {
        return this.props.caso;
    }

    get resumen() {
        return resumenDeCaso(this.caso);
    }

    /** Lo que lleva sin respuesta: «Contestó hace 5 min» o «Última actividad hace 2 días». */
    get actividad() {
        const caso = this.caso;
        const cuanto = haceCuanto(caso.ultima_interaccion);
        if (!cuanto) {
            return "";
        }
        return caso.espera_respuesta ? "Contestó " + cuanto : "Última actividad " + cuanto;
    }

    get enLaZona() {
        return this.caso.pasado_en ? "En la Zona " + haceCuanto(this.caso.pasado_en) : "";
    }

    get valor() {
        return this.caso.valor > 0 ? dolares(this.caso.valor) : "";
    }

    /** Cuánta de la barra de prioridad llena: la puntuación contra la más alta que se ve. */
    get anchoDeLaBarra() {
        const max = this.props.maxPuntuacion;
        return max > 0 ? Math.max(4, Math.round((this.caso.puntuacion / max) * 100)) : 4;
    }

    get puntuacionTexto() {
        return "Puntuación " + (this.caso.puntuacion || 0).toFixed(2);
    }

    /** De quién es el turno, en una línea corta. */
    get turno() {
        const caso = this.caso;
        if (caso.reclamado_por_mi) {
            return { texto: "Lo tienes tú", icono: "fa-lock", mio: true };
        }
        if (caso.reclamado_por) {
            return { texto: "Lo atiende " + caso.reclamado_por.nombre, icono: "fa-lock", mio: false };
        }
        if (caso.espera_persona) {
            return { texto: "Espera a una persona", icono: "fa-hand-paper-o", mio: false };
        }
        const sin = { espera: "Nadie lo ha tomado", juan: "Lo atiende el asistente (Juan)", agente: "Lo atiende un agente de IA",
            persona: "Su turno venció" };
        return { texto: sin[caso.atiende] || caso.atiende_nombre, icono: "fa-user-o", mio: false };
    }

    /** La ventana de 24 horas del WhatsApp oficial (abierta o cerrada); ``null`` si no tiene chat por el oficial. */
    get ventana() {
        return ventanaDe(this.caso);
    }

    get contacto() {
        const c = this.caso.contacto;
        if (c.se_puede) {
            return { clase: "o_si", icono: "fa-whatsapp", texto: "Se puede escribir por el QR" };
        }
        const cuandoSi = c.cuando_si ? " · podrás " + cuando(c.cuando_si) : "";
        return { clase: "o_no", icono: "fa-ban", texto: "No por el QR: " + (c.por_que_no || "ahora no se puede") + cuandoSi };
    }

    abrir() {
        this.props.alAbrir(this.caso.id);
    }

    /** «Descartar» sin abrir primero el chat: abre la ficha con los motivos a la vista. */
    descartar() {
        this.props.alDescartar(this.caso.id);
    }
}

export class ZaCola extends Component {
    static template = "dcasa_zona_ataque.Cola";
    static components = { ZaTarjeta };
    static props = { alAbrir: Function, alDescartar: Function };

    setup() {
        this.za = useState(useEnv().za);
        // Los cuatro del tablero también se ven como fichas grandes: en la computadora no se repiten en la tira.
        this.filtros = FILTROS.map((f) => ({ ...f, enTablero: FILTROS_DEL_TABLERO.includes(f.clave) }));
    }

    nombreDelFiltro(clave) {
        return (FILTRO[clave] || { nombre: clave }).nombre;
    }

    cuenta(clave) {
        return this.za.conteos[clave] || 0;
    }

    /** Los cuatro números grandes de arriba (lo que más urge), cada uno es un atajo a su filtro. */
    get tablero() {
        return FILTROS_DEL_TABLERO.map((clave) => ({ ...FILTRO[clave], cuantos: this.cuenta(clave) }));
    }

    /** Los que acaban de contestar van arriba y aparte; los demás, por puntuación (el orden ya viene del servidor). */
    get secciones() {
        const casos = this.za.casos;
        const contestaron = casos.filter((c) => c.espera_respuesta);
        const demas = casos.filter((c) => !c.espera_respuesta);
        const salida = [];
        if (contestaron.length) {
            salida.push({ clave: "contestaron", nombre: "Acaban de contestar", urgente: true, casos: contestaron });
        }
        if (demas.length) {
            salida.push({ clave: "demas", nombre: contestaron.length ? "Lo que sigue por prioridad" : "Por prioridad", urgente: false, casos: demas });
        }
        return salida;
    }

    get maxPuntuacion() {
        return this.za.casos.reduce((max, c) => Math.max(max, c.puntuacion || 0), 0);
    }

    /** Lo que dice la lista cuando no hay nadie (amable, y distinto según el filtro). */
    get textoVacio() {
        const clave = this.za.filtro;
        if (clave === "mios") {
            return { titulo: "Por ahora, todo al día", texto: "No tienes clientes esperándote. Buen trabajo. Mira «Todos» o «Libres» por si alguno quedó sin dueño." };
        }
        if (clave === "respondieron") {
            return { titulo: "Aún nadie contesta", texto: "Cuando un cliente conteste, sube aquí solo y te avisamos. Mientras, escríbele a alguien de la lista." };
        }
        if (clave === "por_escribir") {
            return { titulo: "Todo escrito por ahora", texto: "A todos les escribimos y esperan su respuesta. Cuando alguien conteste, sube solo. Mira «Ya les escribimos» para ver quiénes esperan." };
        }
        if (clave === "ya_escritos") {
            return { titulo: "Nadie esperando", texto: "No hay clientes a los que ya les escribimos y estén esperando su respuesta." };
        }
        if (clave && clave !== "todos") {
            return { titulo: "Nada por aquí", texto: "No hay clientes en «" + this.nombreDelFiltro(clave) + "» por ahora. Prueba con «Todos»." };
        }
        return { titulo: "Todo al día", texto: "No hay clientes por seguir. Buen trabajo: tómate un respiro, que cuando llegue alguien te avisamos." };
    }

    esDelFiltro(clave) {
        return this.za.filtro === clave;
    }

    elegir(clave) {
        this.za.elegirFiltro(clave);
    }

    verMas() {
        this.za.verMas();
    }

    reintentar() {
        this.za.cargarCola();
    }

    estaAbierta(caso) {
        return this.za.seleccionadoId === caso.id;
    }

    esNuevo(caso) {
        return !!this.za.nuevos[caso.id];
    }

    get ultimaActualizacion() {
        return this.za.ultimaCarga ? horaDeTurno(new Date(this.za.ultimaCarga).toISOString()) : "";
    }
}
